"""Part B with the REAL torch (python tests/test_partb_torch.py, analysis environment; about 1-3 min on a laptop).
It stops with exit code 1 if torch is missing or a stand-in: these checks cannot be skipped before a Part B run.

1. Spectral functions of symmetric matrices: gradients (torch.autograd.gradcheck, float64) of log, exp, inverse square
   root and the ReEig rectification, also with repeated eigenvalues.
2. The torch domain statistics and features equal the NumPy ones used at inference (partb_spd), float64.
3. TSMNet module: shapes; BiMap columns orthonormal; SPD output; every parameter receives a finite gradient.
4. TSMNetWrapper: fit (1 epoch) with domain-balanced batches; SPD matrices do not depend on the batch (a trial gives the
   same matrix alone or with others); ZS and personalised probabilities; set_state restores the outputs; the weight cache
   returns the same weights; two fits with the same seed and no cache are identical.
5. TSMNet arms with the real network: a later evaluation trial changes no earlier output (partb.tsm_member_probs).
6. EEG-SimpleConv: forward shapes and the frozen fit / fine_tune / predict path (1 epoch); trial-wise features in eval
   mode (batch-independent)."""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402


def need_torch():
    try:
        import torch
    except ImportError:
        print("FAIL: torch is not installed in this environment (use the analysis environment: conda activate base)")
        sys.exit(1)
    if getattr(torch, "STUB", False):
        print("FAIL: torch is a stand-in here; run this test in the analysis environment")
        sys.exit(1)
    return torch


def rand_spd(rng, n, p):
    A = rng.normal(size=(n, p, p))
    return A @ np.swapaxes(A, 1, 2) / p + 0.1 * np.eye(p)


def test_spectral(torch):
    import partb_models as pm
    rng = np.random.default_rng(0)
    for kind in ("log", "exp", "invsqrt", "rect"):
        S = torch.tensor(rand_spd(rng, 2, 4), dtype=torch.float64, requires_grad=True)
        eps = 0.05 if kind == "rect" else 1e-10
        assert torch.autograd.gradcheck(lambda A: pm.sym_fn(A, kind, eps), (S,), eps=1e-6, atol=1e-5), kind
    # repeated eigenvalues: identity plus a rank-one term
    v = rng.normal(size=4)
    S = torch.tensor(np.eye(4) * 2.0 + 0.5 * np.outer(v, v), dtype=torch.float64, requires_grad=True)
    for kind in ("log", "invsqrt"):
        assert torch.autograd.gradcheck(lambda A: pm.sym_fn(A, kind), (S,), eps=1e-6, atol=1e-4), kind
    print("PASS spectral functions (gradcheck)")


def test_stats_equal(torch):
    import partb_models as pm
    import partb_spd as spd
    rng = np.random.default_rng(1)
    Z = rand_spd(rng, 12, 6)
    Gih_t, s2_t, D_t = pm.domain_stats_t(torch.tensor(Z, dtype=torch.float64))
    Gih, s2 = spd.domain_stats(Z)
    assert np.allclose(Gih_t.numpy(), Gih, atol=1e-8) and abs(float(s2_t) - s2) < 1e-8
    f_t = (pm.vec_t(D_t) / torch.sqrt(s2_t + 1e-5)).numpy()
    f = spd.tangent_features(Z, Gih, s2, 1.0)
    assert np.allclose(f_t, f, atol=1e-8)
    print("PASS torch statistics equal the NumPy statistics")


def _data(n_sub=6, n_tr=40, n_t=400):
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(3)
    Xs, ys, gs = [], [], []
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_tr, CH_POOL, n_t, effect=0.7, shift=0.1 * rng.normal())
        Xs.append(X.astype(np.float32))
        ys.append(y)
        gs += [s] * n_tr
    X = np.concatenate(Xs)
    return X - X.mean(axis=1, keepdims=True), np.concatenate(ys), np.array(gs)


def test_tsmnet(torch, tmp):
    import config
    from config import RUNTIME
    import partb_models as pm
    import partb_spd as spd
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    RUNTIME["smoke"] = True                         # 1 epoch
    X, y, g = _data()
    net = pm.TSMNetModule(in_channels=X.shape[1])
    W = net.bimap.weight.detach()
    assert W.shape == (40, 20) and torch.allclose(W.T @ W, torch.eye(20), atol=1e-5)
    Z = net.spd(torch.tensor(X[:15]))
    assert Z.shape == (15, 20, 20) and bool((torch.linalg.eigvalsh(Z.detach().double()) > 0).all())
    feats = torch.cat([net.domain_features(Z[:8]), net.domain_features(Z[8:])])
    loss = net.fc_class(feats).sum()
    loss.backward()
    for n, p in net.named_parameters():
        assert p.grad is not None and bool(torch.isfinite(p.grad).all()), n
    print("PASS TSMNet module (shapes, orthonormal BiMap, SPD, gradients)")

    tr = g != 6
    config.set_global_seed(11, include_torch=True)
    w = pm.TSMNetWrapper().fit(X[tr], y[tr], groups=g[tr])
    assert not w.loaded_from_cache_ and len(w.train_loss_curve_) == 1 and np.isfinite(w.train_loss_curve_[0])
    Zt = w.spd_matrices(X[g == 6])
    Z1 = w.spd_matrices(X[g == 6][:3])
    assert np.allclose(Zt[:3], Z1, rtol=1e-5, atol=1e-7), "SPD matrices depend on the batch"
    G, s2 = spd.domain_stats(Zt[:20])
    F = w.features(Zt[20:], G, s2)
    state = w.get_state()
    p0 = w.predict_proba_from_raw_features(F)
    w.fine_tune(w.features(Zt[:20], G, s2), y[g == 6][:20])
    p1 = w.predict_proba_from_raw_features(F)
    assert p0.shape == p1.shape == (20, 2) and np.allclose(p1.sum(1), 1.0) and not np.allclose(p0, p1)
    w.set_state(state)
    assert np.allclose(w.predict_proba_from_raw_features(F), p0)
    config.set_global_seed(11, include_torch=True)
    w2 = pm.TSMNetWrapper().fit(X[tr], y[tr], groups=g[tr])
    assert w2.loaded_from_cache_, "weight cache not used"
    for k, v in w.get_state().items():
        assert torch.equal(v, w2.get_state()[k]), k
    RUNTIME["model_cache"] = False
    config.set_global_seed(11, include_torch=True)
    w3 = pm.TSMNetWrapper().fit(X[tr], y[tr], groups=g[tr])
    for k, v in w.get_state().items():
        assert torch.allclose(v, w3.get_state()[k]), k
    RUNTIME["model_cache"] = True
    print(f"PASS TSMNetWrapper (fit, batch-independent SPD, personalisation, state, cache, determinism; nu {w.nu_value():.3f})")
    return w, X, y, g


def test_tsm_causal(w, X, y, g):
    import partb

    class DM:
        model, base_state, target_ratio, blend_alpha = w, w.get_state(), 0.25, 0.45
    idx = np.flatnonzero(g == 6)
    s1, s2 = idx[:20], idx[20:]

    def bal(ix):
        t = np.concatenate([ix[y[ix] == 0][:5], ix[y[ix] == 1][:5]])
        t.sort()
        return t, ix[ix > t.max()]
    t1, e1 = bal(s1)
    t2, e2 = bal(s2)
    sp = {"tune1": t1, "eval1": e1, "y_tune1": y[t1], "ev1_c": e1, "ok1": True, "pos1": np.arange(len(e1)), "tune2": t2,
          "ev2_c": e2, "ok2": True, "y_t2": y[t2], "all1": s1, "y_all1": y[s1]}
    Z = np.full((len(y), 20, 20), np.nan)
    Z[idx] = w.spd_matrices(X[idx])
    base = partb.tsm_member_probs(DM, Z, sp)
    k = 4
    Xm = X.copy()
    Xm[e2[k]] = X[e2[k]] * 3.0
    Z2 = Z.copy()
    Z2[idx] = w.spd_matrices(Xm[idx])
    alt = partb.tsm_member_probs(DM, Z2, sp)
    for arm in partb.ARMS_S2:
        assert np.array_equal(base[(2, arm)][:k], alt[(2, arm)][:k]), arm
    print("PASS TSMNet arms with the real network: a later trial changes no earlier output")


def test_simpleconv(torch):
    from config import RUNTIME
    import config
    import partb_models as pm
    RUNTIME["smoke"] = True
    X, y, g = _data(n_sub=4, n_tr=30)
    net = pm.SimpleConvModule(in_channels=X.shape[1], num_domains=4)
    c, d, f = net(torch.tensor(X[:5]), 0.5)
    assert c.shape == (5, 2) and d.shape == (5, 4) and f.shape == (5, net.n_out)
    config.set_global_seed(5, include_torch=True)
    w = pm.SimpleConvWrapper(epochs=1).fit(X, y, groups=g)
    raw = w._extract_scaled_features(w._transform_scaler(X[:10]))
    raw1 = w._extract_scaled_features(w._transform_scaler(X[:1]))
    assert np.allclose(raw[:1], raw1, rtol=1e-5, atol=1e-6), "features depend on the batch"
    p0 = w.predict_proba(X[:10])
    w.fine_tune(X[:20], y[:20])
    p1 = w.predict_proba(X[:10])
    assert p0.shape == p1.shape == (10, 2) and np.isfinite(p1).all()
    print("PASS EEG-SimpleConv (shapes, frozen fit / fine_tune / predict path, batch-independent features)")


def main():
    torch = need_torch()
    tmp = tempfile.mkdtemp(prefix="projecteeg_partb_")
    try:
        test_spectral(torch)
        test_stats_equal(torch)
        w, X, y, g = test_tsmnet(torch, tmp)
        test_tsm_causal(w, X, y, g)
        test_simpleconv(torch)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"test_partb_torch: passed (torch {torch.__version__})")


if __name__ == "__main__":
    main()
