"""
ProjectEEG v4.5 Part B - the two new networks and their wrappers (docs/DEV_PLAN_V45_PART_B.md).

Nothing here changes a frozen file. Both wrappers subclass the frozen models.TorchClassifierWrapper, so the
personalisation after the network (feature standardisation, deep-LDA head fusion, gated recentring, head fine-tuning with
L2-SP, the blend of the recentred prior) is the frozen v4.1 code, unchanged; only the network differs.

EEG-SimpleConv  plain 1-D CNN (El Ouahidi et al. 2024). Same inputs as EEGNet-DANN (each subject aligned by its own EA),
                same training recipe (the frozen _train_loop: domain-adversarial head, prototype loss, label smoothing,
                max-norm), same adaptation settings as the EEGNet-DANN model of the fold. It is a control of the
                architecture: only the network is replaced.
TSMNet          temporal and spatial convolutions, covariance pooling, BiMap (orthonormal columns), ReEig, our
                SPDDSMBN (partb_spd: domain mean by one Karcher step, shared dispersion nu), LogEig, linear head
                (Kobler et al. 2022). Input: the CAR-referenced trials without EA (the normalisation is the network's own
                domain adaptation). Trained with domain-balanced batches (5 subjects x 10 trials) and cross-entropy.
                Its features depend on the domain statistics, so TSMNetWrapper exposes spd_matrices() and features();
                the arms are computed in partb.py. For the frozen fine_tune() the wrapper passes tangent features
                through (a 2-D input is taken as features).
"""
import os
import json
import time
import math
import hashlib

import numpy as np
import torch
import torch.nn as nn
from torch.nn.utils import parametrizations as _param
from sklearn.preprocessing import StandardScaler

from config import CONFIG, RUNTIME, PATHS
import models
from models import TorchClassifierWrapper, AdaptiveLDAClassifier, GRL, MODEL_CACHE_STATS
import partb_spd as spd
from v45b_settings import V45B


def _file_sha(name):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:16]


_PARTB_SHA = _file_sha("partb_models.py") + _file_sha("partb_spd.py")


# =============================================================================================
# Spectral functions of symmetric matrices with a stable backward pass (Daleckii-Krein)
# =============================================================================================
def _spectral(kind, w, eps):
    if kind == "log":
        wc = torch.clamp(w, min=eps)
        return torch.log(wc), 1.0 / wc
    if kind == "exp":
        e = torch.exp(w)
        return e, e
    if kind == "invsqrt":
        wc = torch.clamp(w, min=eps)
        f = wc.rsqrt()
        return f, -0.5 * f / wc
    if kind == "rect":
        return torch.clamp(w, min=eps), (w > eps).to(w.dtype)
    raise ValueError(kind)


class _SymFn(torch.autograd.Function):
    @staticmethod
    def forward(ctx, S, kind, eps):
        w, U = torch.linalg.eigh(S)
        f, df = _spectral(kind, w, eps)
        ctx.save_for_backward(w, U, f, df)
        return (U * f.unsqueeze(-2)) @ U.transpose(-1, -2)

    @staticmethod
    def backward(ctx, G):
        w, U, f, df = ctx.saved_tensors
        Gs = 0.5 * (G + G.transpose(-1, -2))
        M = U.transpose(-1, -2) @ Gs @ U
        dw = w.unsqueeze(-1) - w.unsqueeze(-2)
        dfw = f.unsqueeze(-1) - f.unsqueeze(-2)
        tol = 1e-5 if w.dtype == torch.float32 else 1e-10
        scale = torch.maximum(w.abs().unsqueeze(-1), w.abs().unsqueeze(-2)).clamp_min(1e-30)
        close = dw.abs() <= tol * scale
        L = torch.where(close, 0.5 * (df.unsqueeze(-1) + df.unsqueeze(-2)),
                        dfw / torch.where(close, torch.ones_like(dw), dw))
        return U @ (L * M) @ U.transpose(-1, -2), None, None


def sym(A):
    return 0.5 * (A + A.transpose(-1, -2))


def sym_fn(S, kind, eps=1e-10):
    return _SymFn.apply(sym(S), kind, float(eps))


def domain_stats_t(Z, floor=1e-10):
    """Torch version of partb_spd.domain_stats for one domain (n, p, p), differentiable. Returns (Gih, s2, D) with
    D = logm(Gih Z Gih) of every matrix of the domain."""
    L = sym_fn(Z, "log", floor).mean(dim=0)
    G0h, G0ih = sym_fn(0.5 * L, "exp"), sym_fn(-0.5 * L, "exp")
    T = sym_fn(G0ih @ Z @ G0ih, "log", floor).mean(dim=0)
    G = G0h @ sym_fn(T, "exp") @ G0h
    Gih = sym_fn(G, "invsqrt", floor)
    D = sym_fn(Gih @ Z @ Gih, "log", floor)
    s2 = (D * D).sum(dim=(-1, -2)).mean()
    return Gih, s2, D


def vec_t(D):
    p = D.shape[-1]
    iu = torch.triu_indices(p, p)
    w = torch.where(iu[0] == iu[1], torch.ones(1, dtype=D.dtype), torch.full((1,), math.sqrt(2.0), dtype=D.dtype))
    return D[..., iu[0], iu[1]] * w


# =============================================================================================
# Networks
# =============================================================================================
class TSMNetModule(nn.Module):
    def __init__(self, in_channels, num_classes=2, s=None):
        super().__init__()
        s = dict(V45B["tsmnet"] if s is None else s)
        nt, kt, ns, nb = int(s["n_temporal"]), int(s["temporal_kernel"]), int(s["n_spatial"]), int(s["n_bimap"])
        self.reeig_eps, self.cov_ridge = float(s["reeig_eps"]), float(s["cov_ridge"])
        self.floor, self.var_eps = float(s["eig_floor"]), float(s["var_eps"])
        self.temporal = nn.Conv2d(1, nt, (1, kt), padding=(0, kt // 2), padding_mode="reflect", bias=False)
        self.spatial = nn.Conv2d(nt, ns, (in_channels, 1), bias=False)
        self.bimap = _param.orthogonal(nn.Linear(nb, ns, bias=False))     # weight (ns, nb): orthonormal columns
        self.log_nu = nn.Parameter(torch.zeros(()))
        self.n_out = nb * (nb + 1) // 2
        self.fc_class = nn.Linear(self.n_out, num_classes)

    def nu(self):
        return torch.exp(self.log_nu)

    def spd(self, x):
        """(B, C, T) scaled trials -> (B, nb, nb) SPD matrices before the domain normalisation."""
        h = self.spatial(self.temporal(x.unsqueeze(1))).squeeze(2)          # (B, ns, T)
        h = h - h.mean(dim=-1, keepdim=True)
        C = h @ h.transpose(-1, -2) / max(1, h.shape[-1] - 1)
        ns = C.shape[-1]
        tr = torch.diagonal(C, dim1=-2, dim2=-1).sum(-1) / ns
        C = C + self.cov_ridge * tr[:, None, None] * torch.eye(ns, dtype=C.dtype, device=C.device)
        W = self.bimap.weight
        Z = W.transpose(0, 1) @ C @ W
        return sym_fn(Z, "rect", self.reeig_eps)

    def domain_features(self, Z):
        """Training: features of one domain's matrices normalised by that domain's own statistics."""
        _, s2, D = domain_stats_t(Z, self.floor)
        return vec_t(D) * (self.nu() / torch.sqrt(s2 + self.var_eps))

    def extract_features(self, x):
        if x.dim() == 2:          # tangent features already computed with domain statistics (TSMNetWrapper)
            return x
        raise RuntimeError("TSMNet features need domain statistics: use TSMNetWrapper.spd_matrices() and features()")


class SimpleConvModule(nn.Module):
    """EEG-SimpleConv: embedding convolution, then blocks of two convolutions (BatchNorm, ReLU) and max-pooling with the
    width growing by sqrt(2), global average over time, linear heads. Same interface as models.EEGNetDANN."""

    def __init__(self, in_channels, num_classes=2, num_domains=110, s=None):
        super().__init__()
        s = dict(V45B["simpleconv"] if s is None else s)
        w, k, nb = int(s["width"]), int(s["kernel"]), int(s["n_blocks"])
        self.pool_in = nn.AvgPool1d(int(s["input_pool"])) if int(s["input_pool"]) > 1 else nn.Identity()
        layers = [nn.Conv1d(in_channels, w, k, padding="same", bias=False), nn.BatchNorm1d(w), nn.ReLU()]
        for _ in range(nb):
            w2 = int(round(w * math.sqrt(2.0)))
            layers += [nn.Conv1d(w, w2, k, padding="same", bias=False), nn.BatchNorm1d(w2), nn.ReLU(),
                       nn.Conv1d(w2, w2, k, padding="same", bias=False), nn.BatchNorm1d(w2), nn.ReLU(),
                       nn.MaxPool1d(2)]
            w = w2
        self.body = nn.Sequential(*layers)
        self.n_out = w
        self.fc_class = nn.Linear(w, num_classes)
        self.fc_domain = nn.Linear(w, max(2, num_domains))

    def extract_features(self, x):
        return self.body(self.pool_in(x)).mean(dim=-1)

    def forward(self, x, alpha=0.0):
        f = self.extract_features(x)
        return self.fc_class(f), self.fc_domain(GRL.apply(f, alpha)), f


# =============================================================================================
# Wrappers
# =============================================================================================
def _cache_key(arch, X, y, groups, meta):
    h = hashlib.blake2b(digest_size=20)
    Xc = np.ascontiguousarray(X, dtype=np.float32)
    h.update(arch.encode())
    h.update(repr(Xc.shape).encode())
    h.update(memoryview(Xc).cast("B"))
    h.update(np.ascontiguousarray(y, dtype=np.int64).tobytes())
    h.update(b"none" if groups is None else np.ascontiguousarray(groups, dtype=np.int64).tobytes())
    meta = dict(meta, arch=arch, settings=V45B, training=CONFIG["TRAINING"], ablation=CONFIG["ABLATION"],
                torch=torch.__version__, threads=torch.get_num_threads(), code=_PARTB_SHA,
                smoke=bool(RUNTIME.get("smoke", False)))
    h.update(json.dumps(meta, sort_keys=True, default=str).encode())
    h.update(torch.get_rng_state().numpy().tobytes())
    return h.hexdigest()


class SimpleConvWrapper(TorchClassifierWrapper):
    """The frozen wrapper with EEG-SimpleConv in place of EEGNet-DANN (fit() as models.TorchClassifierWrapper.fit)."""
    ARCH = "simpleconv"

    @staticmethod
    def _weight_cache_path(key):
        return os.path.join(PATHS["model_cache"], f"simpleconv_{key}.pt")

    def _new_net(self, in_channels, num_domains):
        return SimpleConvModule(in_channels=in_channels, num_domains=num_domains).to(self.device)

    def fit(self, X, y, groups=None):
        torch.set_num_threads(CONFIG.get("CPU_THREADS", 4))
        in_channels = X.shape[1]
        self.in_channels_ = int(in_channels)
        self.n_train_trials_ = int(len(X))
        X_scaled = self._fit_transform_scaler(X)
        if groups is not None and self.use_dann:
            self.unique_domains = np.unique(groups)
            self.domain_map = {d: i for i, d in enumerate(self.unique_domains)}
            mapped_groups = np.array([self.domain_map[g] for g in groups], dtype=np.int64)
            num_domains = max(2, len(self.unique_domains))
        else:
            mapped_groups, num_domains = None, 2
        self.n_train_domains_ = int(num_domains)
        use_cache = bool(RUNTIME.get("model_cache", True))
        meta = {"epochs": self.epochs, "lr": self.lr, "batch_size": self.batch_size, "use_dann": bool(self.use_dann),
                "in_channels": int(in_channels), "num_domains": int(num_domains)}
        key = _cache_key(self.ARCH, X, y, mapped_groups, meta) if use_cache else None
        rng_before = torch.get_rng_state() if use_cache else None
        self.model = self._new_net(in_channels, num_domains)
        self.loaded_from_cache_ = False
        if use_cache:
            self._cache_load_started_ = False
            self.loaded_from_cache_ = self._try_load_weights(key)
            if not self.loaded_from_cache_ and self._cache_load_started_:
                torch.set_rng_state(rng_before)
                self.model = self._new_net(in_channels, num_domains)
        if not self.loaded_from_cache_:
            t0 = time.perf_counter()
            curve = self._train_loop(X_scaled, y, mapped_groups, self.epochs, active_lr=self.lr, is_finetune=False)
            self.train_loss_curve_ = [float(v) for v in curve] if curve is not None else []
            self.train_seconds_ = time.perf_counter() - t0
            MODEL_CACHE_STATS["trained"] += 1
            MODEL_CACHE_STATS["seconds_trained"] = MODEL_CACHE_STATS.get("seconds_trained", 0.0) + self.train_seconds_
            if use_cache:
                self._save_weights(key, self.train_seconds_)
        raw = self._extract_scaled_features(X_scaled)
        self._fit_heads(raw, y)
        return self

    def _fit_heads(self, raw, y):
        """As the tail of models.TorchClassifierWrapper.fit: feature scaler, source deep-LDA head, head copy."""
        self.cached_raw_src_feats_ = raw
        self.feat_scaler_ = StandardScaler().fit(raw)
        self.cached_src_feats_ = self.feat_scaler_.transform(raw)
        self.src_feat_lda_ = AdaptiveLDAClassifier(shrinkage=0.10).fit(self.cached_src_feats_, y)
        self.w0_ = self.model.fc_class.weight.detach().clone()
        self.b0_ = self.model.fc_class.bias.detach().clone()
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None
        self.effective_gate_ = 1.0
        self.loo_reliability_ = 0.60


class TSMNetWrapper(SimpleConvWrapper):
    """TSMNet with the frozen personalisation. fit(X, y, groups): X are CAR-referenced trials WITHOUT EA."""
    ARCH = "tsmnet"

    @staticmethod
    def _weight_cache_path(key):
        return os.path.join(PATHS["model_cache"], f"tsmnet_{key}.pt")

    def _new_net(self, in_channels, num_domains=None):
        return TSMNetModule(in_channels=in_channels).to(self.device)

    # a 2-D input is a matrix of tangent features (the frozen fine_tune and predict paths)
    def _transform_scaler(self, X):
        X = np.asarray(X)
        if X.ndim == 2:
            return X.astype(np.float32)
        return super()._transform_scaler(X)

    def _extract_scaled_features(self, X_scaled):
        if np.asarray(X_scaled).ndim == 2:
            return np.asarray(X_scaled, dtype=np.float32)
        raise RuntimeError("TSMNet features need domain statistics: use spd_matrices() and features()")

    def nu_value(self):
        return float(self.model.nu().detach().cpu())

    def spd_matrices(self, X, batch=128):
        """(N, C, T) CAR-referenced trials -> (N, nb, nb) float64, eval mode, no gradient (per trial, batch-independent)."""
        self.model.eval()
        Xs = torch.as_tensor(np.ascontiguousarray(super()._transform_scaler(X), dtype=np.float32))
        out = []
        with torch.inference_mode():
            for i in range(0, Xs.shape[0], batch):
                out.append(self.model.spd(Xs[i:i + batch].to(self.device)).double().cpu().numpy())
        return np.concatenate(out, axis=0)

    def features(self, Z, Gih, s2):
        s = V45B["tsmnet"]
        return spd.tangent_features(Z, Gih, s2, self.nu_value(), var_eps=s["var_eps"], floor=s["eig_floor"])

    def _batches(self, groups, rng):
        s = V45B["tsmnet"]
        k, dpb, kmin = int(s["trials_per_domain"]), int(s["domains_per_batch"]), int(s["min_trials_per_chunk"])
        chunks = []
        for g in np.unique(groups):
            idx = rng.permutation(np.flatnonzero(groups == g))
            parts = [idx[i:i + k] for i in range(0, len(idx), k)]
            if len(parts) > 1 and len(parts[-1]) < kmin:
                parts[-2] = np.concatenate([parts[-2], parts[-1]])
                parts = parts[:-1]
            chunks += [p for p in parts if len(p) >= 2]
        order = rng.permutation(len(chunks))
        chunks = [chunks[i] for i in order]
        return [chunks[i:i + dpb] for i in range(0, len(chunks), dpb)]

    def _train_tsm(self, X_scaled, y, groups, epochs):
        s = V45B["tsmnet"]
        bimap = [p for n, p in self.model.named_parameters() if n.startswith("bimap.")]
        other = [p for n, p in self.model.named_parameters() if not n.startswith("bimap.")]
        opt = torch.optim.Adam([{"params": other, "weight_decay": float(s["weight_decay"])},
                                {"params": bimap, "weight_decay": 0.0}], lr=float(s["lr"]))
        crit = nn.CrossEntropyLoss()
        rng = np.random.RandomState(int(torch.randint(0, 2 ** 31 - 1, (1,)).item()))
        Xt = torch.as_tensor(np.ascontiguousarray(X_scaled, dtype=np.float32))
        yt = torch.as_tensor(np.asarray(y, dtype=np.int64))
        curve = []
        for _ in range(int(epochs)):
            self.model.train()
            tot, nb = 0.0, 0
            for batch in self._batches(groups, rng):
                idx = torch.as_tensor(np.concatenate(batch), dtype=torch.long)
                Z = self.model.spd(Xt[idx].to(self.device))
                feats, start = [], 0
                for ch in batch:
                    feats.append(self.model.domain_features(Z[start:start + len(ch)]))
                    start += len(ch)
                logits = self.model.fc_class(torch.cat(feats, dim=0))
                loss = crit(logits, yt[idx].to(self.device))
                opt.zero_grad()
                loss.backward()
                opt.step()
                tot += float(loss.detach())
                nb += 1
            curve.append(tot / max(1, nb))
        return curve

    def fit(self, X, y, groups=None):
        if groups is None:
            raise ValueError("TSMNet needs the subject of every training trial (one domain per subject)")
        torch.set_num_threads(CONFIG.get("CPU_THREADS", 4))
        y, groups = np.asarray(y), np.asarray(groups)
        self.in_channels_ = int(X.shape[1])
        self.n_train_trials_ = int(len(X))
        X_scaled = self._fit_transform_scaler(X)
        epochs = 1 if RUNTIME.get("smoke", False) else int(V45B["tsmnet"]["epochs"])
        dom = {g: i for i, g in enumerate(np.unique(groups))}
        mapped = np.array([dom[g] for g in groups], dtype=np.int64)
        use_cache = bool(RUNTIME.get("model_cache", True))
        key = _cache_key(self.ARCH, X, y, mapped, {"epochs": epochs, "in_channels": self.in_channels_}) if use_cache else None
        rng_before = torch.get_rng_state() if use_cache else None
        self.model = self._new_net(self.in_channels_)
        self.loaded_from_cache_ = False
        if use_cache:
            self._cache_load_started_ = False
            self.loaded_from_cache_ = self._try_load_weights(key)
            if not self.loaded_from_cache_ and self._cache_load_started_:
                torch.set_rng_state(rng_before)
                self.model = self._new_net(self.in_channels_)
        if not self.loaded_from_cache_:
            t0 = time.perf_counter()
            self.train_loss_curve_ = self._train_tsm(X_scaled, y, mapped, epochs)
            self.train_seconds_ = time.perf_counter() - t0
            MODEL_CACHE_STATS["trained"] += 1
            MODEL_CACHE_STATS["seconds_trained"] = MODEL_CACHE_STATS.get("seconds_trained", 0.0) + self.train_seconds_
            if use_cache:
                self._save_weights(key, self.train_seconds_)
        # features of the training subjects, each normalised by the statistics of all its training trials
        Z = self.spd_matrices(X)
        raw = np.empty((len(X), self.model.n_out))
        for g in np.unique(groups):
            m = groups == g
            G, s2 = spd.domain_stats(Z[m], V45B["tsmnet"]["eig_floor"])
            raw[m] = self.features(Z[m], G, s2)
        self._fit_heads(raw.astype(np.float32), y)
        return self


def is_stub():
    """True when torch is the sandbox stand-in (tests only)."""
    return bool(getattr(torch, "STUB", False))
