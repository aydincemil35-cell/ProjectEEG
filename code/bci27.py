"""
ProjectEEG release 4.9.0 - the computing part of the leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md): data,
injections, the derived covariance cache, training, zero-shot predictions and the four kinds of unit.

Every function and class defined in this module enters the key of every unit of the study (run_bci27.deps), so a change
here makes every unit count as unfinished. The orchestration (unit list, lock, git gate, import) is in run_bci27.py and
the summaries and the report in analysis_bci27.py; changing those does not invalidate a finished unit.

No function here uses a label of a test subject: the zero-shot functions take the trials only (plan 4).
"""
import os
import time

import numpy as np
import pandas as pd

from config import CONFIG, PATHS, RUNTIME, M_FBCSP, M_TS
from bci27_settings import BCI27, MODELS

M_EEG = MODELS["EEGNet"]
M_TSM = MODELS["TSMNet"]
CLASSICAL = (M_FBCSP, M_TS)
NETWORKS = (M_EEG, M_TSM)
ALL_MODELS = (M_FBCSP, M_TS, M_EEG, M_TSM)
ROW_COLUMNS = ["Axis", "Set", "Condition", "EA", "Model", "Seed", "Replicate", "Fold", "Subject", "Role", "N_Trials",
               "BAcc", "Brier", "P1_SD", "BAcc_Copied", "BAcc_Rest", "Clamp_Share", "Min_Eigenvalue", "Corrupted_Subject",
               "Group"]
TRAIN_COLUMNS = ["Axis", "Set", "Condition", "EA", "Model", "Seed", "Replicate", "Fold", "Target", "N_Train_Subjects",
                 "N_Train_Trials", "Seconds", "From_Weight_Cache"]


def smoke():
    return bool(RUNTIME.get("smoke"))


# =============================================================================================
# Data (plan 3)
# =============================================================================================
_SHA_OK = {}


def _sha_checked(path, want):
    """True when the file at path has the SHA-256 want (checked once per path, size and time stamp in a process)."""
    import build48
    st = os.stat(path)
    key = (os.path.abspath(path), int(st.st_size), int(st.st_mtime))
    if key not in _SHA_OK:
        _SHA_OK[key] = build48.sha256_file(path)
    return _SHA_OK[key] == want


def _car(X):
    from data_io import ensure_microvolt_scale
    X = ensure_microvolt_scale(X)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X = X - np.mean(X, axis=1, keepdims=True)
    return np.asarray(X, dtype=np.float32)


def load_checkpoint_set(ds, excluded):
    """(X_car, y, int groups, ch_names) of session 1 of ds from its imported checkpoint (SHA-256 of CONFIG BCI27), without
    the subjects in excluded."""
    from data_io import load_dataset
    X, y, groups, ch, info = load_dataset(ds)
    src = info.get("source_file")
    want = BCI27["checkpoints"][ds]["sha256"]
    if not src or not os.path.exists(src) or not _sha_checked(src, want):
        raise RuntimeError(f"{ds}: the session-1 file read ({src}) is not the imported checkpoint (SHA-256 {want[:12]})")
    groups = np.asarray(groups, dtype=np.int64)
    keep = ~np.isin(groups, np.asarray(list(excluded), dtype=np.int64))
    return _car(np.asarray(X)[keep]), np.asarray(y)[keep].astype(np.int64), groups[keep], list(ch)


def v47_manifest():
    import json
    p = os.path.join(PATHS["data"], *BCI27["v47"]["manifest"].split("/")[1:])
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def v47_files(session, man=None):
    """[(subject, path, sha256)] of the usable 4.7.1 subject-sessions of XEnvHybridGraz in session, ascending subject."""
    man = man or v47_manifest()
    e = (man.get("datasets") or {}).get(BCI27["v47"]["dataset"]) or {}
    out = []
    for s, v in sorted((e.get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
        r = (v.get("sessions") or {}).get(session) or {}
        if r.get("status") == "usable":
            out.append((int(s), os.path.join(PATHS["data"], *str(r["file"]).split("/")), r.get("sha256")))
    return out


def load_v47_set(session, corrected, keep_subjects=None):
    """(X_car, y, int groups, ch_names) of XEnvHybridGraz in session from the 4.7.1 files (SHA-256 of the manifest);
    corrected=True applies rule R1 of v4.7.2 to every subject-session (build472.r1_factor / rescale) before the
    microvolt check and CAR. keep_subjects: only these subjects (smoke test)."""
    import build472
    ds = BCI27["v47"]["dataset"]
    Xs, ys, gs, ch = [], [], [], None
    for s, p, sha in v47_files(session):
        if keep_subjects is not None and s not in keep_subjects:
            continue
        if not os.path.exists(p) or not _sha_checked(p, sha):
            raise RuntimeError(f"{ds} {session} subject {s}: the 4.7.1 file is missing or differs from the manifest")
        with np.load(p, allow_pickle=True) as z:
            X = np.asarray(z["X"], dtype=np.float32)
            y = np.asarray(z["y"], dtype=np.int64)
            c = [str(x) for x in z["ch_names"].tolist()]
        if corrected:
            X = build472.rescale(X, build472.r1_factor(ds, build472.median_trial_sd(X)))
        if ch is None:
            ch = c
        elif c != ch:
            raise RuntimeError(f"{ds} {session} subject {s}: channels differ from the session's first subject")
        Xs.append(X)
        ys.append(y)
        gs.append(np.full(len(y), s, dtype=np.int64))
    if not Xs:
        raise RuntimeError(f"{ds} {session}: no usable subject-session")
    t = min(x.shape[2] for x in Xs)
    return _car(np.concatenate([x[:, :, :t] for x in Xs])), np.concatenate(ys), np.concatenate(gs), ch


def covariance_cache(name, X_car, y, groups, ch):
    """The frozen covariance cache of the clean data, EA on (evaluation.prepare_global_covariance_cache; its band
    covariances are written once to data/cache_bci2027/covariances and reloaded afterwards)."""
    import evaluation as ev
    return ev.prepare_global_covariance_cache(X_car, y, groups, use_ea=True, dataset_name=name, ch_names=ch)


# =============================================================================================
# Derived covariance cache (plan 4): copies and factors reuse the band covariances of the clean data
# =============================================================================================
def derive_cache(base, rows, scale, groups, use_ea=True):
    """The cache that evaluation.prepare_global_covariance_cache would return for the trials X[rows] * scale with the
    subjects groups: band covariances of the source rows times scale^2, then its EA / multi-band / log-Euclidean part,
    line for line as the frozen function computes it."""
    from evaluation import build_multiband_riemann_covs
    from models import EuclideanAlignment, FastRegularizedCovariances, batch_spd_logm
    rows = np.asarray(rows, dtype=np.int64)
    groups = np.asarray(groups)
    s2 = np.asarray(scale, dtype=np.float64) ** 2
    if s2.ndim == 0:
        s2 = np.full(len(rows), float(s2))
    if len(s2) != len(rows) or len(groups) != len(rows):
        raise ValueError("derive_cache: rows, scale and groups must have the same length")
    broadband_covs = np.asarray(base["broadband_covs"])[rows]
    fbcsp_covs_raw = np.asarray(base["fbcsp_covs_raw"])[:, rows]
    riem_covs_raw = np.asarray(base["riem_covs_raw"])[rows]
    sc = np.flatnonzero(s2 != 1.0)
    if len(sc):
        f = s2[sc]
        broadband_covs[sc] = (broadband_covs[sc].astype(np.float64) * f[:, None, None]).astype(broadband_covs.dtype)
        fbcsp_covs_raw[:, sc] = (fbcsp_covs_raw[:, sc].astype(np.float64) * f[None, :, None, None]).astype(fbcsp_covs_raw.dtype)
        riem_covs_raw[sc] = (riem_covs_raw[sc].astype(np.float64) * f[:, None, None]).astype(riem_covs_raw.dtype)
    n_ch = broadband_covs.shape[-1]
    # from here: evaluation.prepare_global_covariance_cache, after the band covariances are loaded
    dual_stream = CONFIG["ABLATION"].get("use_dual_stream_spectral_ea", True)
    full_subject_ea_cov = {}
    full_subject_ea_ts = {}
    eye_ch = np.eye(n_ch, dtype=np.float32)
    for s in np.unique(groups):
        m_s = (groups == s)
        if use_ea:
            ea_c = EuclideanAlignment().fit_from_covariances(riem_covs_raw[m_s])
            full_subject_ea_cov[s] = ea_c.R_inv_sqrt
            if dual_stream:
                ea_t = EuclideanAlignment().fit_from_covariances(broadband_covs[m_s])
                full_subject_ea_ts[s] = ea_t.R_inv_sqrt
            else:
                full_subject_ea_ts[s] = ea_c.R_inv_sqrt
        else:
            full_subject_ea_cov[s] = eye_ch
            full_subject_ea_ts[s] = eye_ch
    fbcsp_covs_train_ea = np.empty_like(fbcsp_covs_raw)
    riem_covs_train_ea = np.empty_like(riem_covs_raw)
    for s, W in full_subject_ea_cov.items():
        m = (groups == s)
        WT = W.T
        fbcsp_covs_train_ea[:, m] = (W @ fbcsp_covs_raw[:, m]) @ WT
        riem_covs_train_ea[m] = (W @ riem_covs_raw[m]) @ WT
    riem_multiband_train_ea = build_multiband_riemann_covs(fbcsp_covs_train_ea, riem_covs_train_ea)
    cov_reg_step = FastRegularizedCovariances(shrinkage=0.1, eps=1e-3)
    riem_reg_train_ea = cov_reg_step.transform(riem_multiband_train_ea)
    riem_log_train_ea = batch_spd_logm(riem_reg_train_ea)
    return {"broadband_covs": broadband_covs, "fbcsp_covs_raw": fbcsp_covs_raw, "riem_covs_raw": riem_covs_raw,
            "full_subject_ea_cov": full_subject_ea_cov, "full_subject_ea_ts": full_subject_ea_ts,
            "fbcsp_covs_train_ea": fbcsp_covs_train_ea, "riem_log_train_ea": riem_log_train_ea}


def scaled(X, scale):
    """X * scale per trial (float32; X itself when every factor is 1)."""
    scale = np.asarray(scale, dtype=np.float64)
    if np.all(scale == 1.0):
        return X
    return np.asarray(X, dtype=np.float32) * scale.astype(np.float32)[:, None, None]


def broadband_aligned(X, cc, groups):
    """TSMNet 'EA on' (plan 4): the trials of every subject multiplied by the EA matrix of all its trials' broadband
    covariance (the subject's whole session: training subjects as in training, a test subject as zero-shot)."""
    from models import EuclideanAlignment
    out = np.empty_like(X)
    groups = np.asarray(groups)
    for s in np.unique(groups):
        m = groups == s
        W = EuclideanAlignment().fit_from_covariances(np.asarray(cc["broadband_covs"])[m]).R_inv_sqrt
        out[m] = (W @ X[m]).astype(X.dtype)
    return out


# =============================================================================================
# Training and zero-shot prediction (plan 4)
# =============================================================================================
def train(model, X_in, cc, y, groups, train_idx, seed, use_ea):
    import evaluation as ev
    if model in CLASSICAL:
        return ev.fit_classical_model(model, cc, y, groups, train_idx, seed, tune=True, use_ea=use_ea)
    if model == M_EEG:
        return ev.fit_deep_model(X_in, cc, y, groups, train_idx, seed, use_dann=False, tune=False)
    if model == M_TSM:
        import partb
        return partb.fit_tsmnet(X_in, y, groups, train_idx, seed)
    raise ValueError(model)


def zs_classical(cm, cc, idx):
    """Zero-shot probabilities of one subject: the frozen feature path with all its trials (EA of all trials)."""
    import evaluation as ev
    _, Fe, _ = ev.classical_target_features(cm.name, cm.extractor, cc, idx, idx, use_ea=cm.use_ea)
    return cm.lda.predict_proba(cm.scaler.transform(cm.selector.transform(Fe)))


def zs_eegnet(dm, cc, X_in, idx, use_ea):
    """Zero-shot probabilities of one subject as evaluation.deep_subject_probas computes p_zs, the EA matrix from all its
    trials (none with EA off)."""
    from models import EuclideanAlignment
    key = "broadband_covs" if dm.dual_stream else "riem_covs_raw"
    ea = EuclideanAlignment().fit_from_covariances(np.asarray(cc[key])[np.asarray(idx)]) if use_ea else None
    Xe = ea.transform(X_in[idx]) if ea is not None else X_in[idx]
    m = dm.model
    m.set_state(dm.base_state)
    m.recenter_mode_ = "full"
    raw = m._extract_scaled_features(m._transform_scaler(Xe))
    return m.predict_proba_from_raw_features(raw, use_recentered_prior=False)


def zs_tsmnet(dm, X_in, idx):
    """Zero-shot probabilities of one subject as partb.tsm_fixed_tune without a labelled set: domain statistics of all
    its trials. Returns (probabilities, clamped-eigenvalue share G2, smallest eigenvalue)."""
    import partb_spd as spd
    import unit472
    from v45b_settings import V45B
    m = dm.model
    Z = m.spd_matrices(X_in[idx])
    g, s = spd.domain_stats(Z, V45B["tsmnet"]["eig_floor"])
    raw = m.features(Z, g, s)
    m.set_state(dm.base_state)
    m.recenter_mode_ = "full"
    p = m.predict_proba_from_raw_features(raw, use_recentered_prior=False)
    share, _ = unit472.clamp_share(Z)
    return p, share, float(np.min(np.linalg.eigvalsh(np.asarray(Z, dtype=np.float64))))


def predict(model, fitted, X_in, cc, idx, use_ea):
    """(probabilities, clamp share, smallest eigenvalue) of one test subject; the last two NaN for other models."""
    if model in CLASSICAL:
        return zs_classical(fitted, cc, idx), np.nan, np.nan
    if model == M_EEG:
        return zs_eegnet(fitted, cc, X_in, idx, use_ea), np.nan, np.nan
    return zs_tsmnet(fitted, X_in, idx)


def scores(y, p):
    """BAcc, Brier score, P1_SD (plan 8)."""
    from sklearn.metrics import balanced_accuracy_score
    import stats as st
    import unit472
    p = np.asarray(p, dtype=np.float64)
    y = np.asarray(y)
    if len(np.unique(y)) < 2:
        bacc = float(np.mean(np.argmax(p, axis=1) == y))
    else:
        bacc = float(balanced_accuracy_score(y, np.argmax(p, axis=1)))
    return bacc, st.brier_score_binary(p[:, 1], y), unit472.p1_sd(p)


def _bacc_part(y, p, pos):
    if pos is None or len(pos) == 0:
        return np.nan
    return scores(np.asarray(y)[pos], np.asarray(p)[pos])[0]


def _row(head, model, sub, y_sub, p, clamp=np.nan, mineig=np.nan, copied_pos=None, rest_pos=None, **extra):
    b, br, sd = scores(y_sub, p)
    r = dict(head)
    r.update({"Model": model, "Subject": int(sub), "N_Trials": int(len(y_sub)), "BAcc": b, "Brier": br, "P1_SD": sd,
              "BAcc_Copied": _bacc_part(y_sub, p, copied_pos), "BAcc_Rest": _bacc_part(y_sub, p, rest_pos),
              "Clamp_Share": clamp, "Min_Eigenvalue": mineig})
    r.update(extra)
    return r


def _train_row(head, model, fitted, secs, groups, train_idx, target=np.nan):
    m = getattr(fitted, "model", None)
    return dict(head, Model=model, Target=target, N_Train_Subjects=int(len(np.unique(np.asarray(groups)[train_idx]))),
                N_Train_Trials=int(len(train_idx)), Seconds=round(float(secs), 2),
                From_Weight_Cache=bool(getattr(m, "loaded_from_cache_", False)) if m is not None else np.nan)


def _frames(rows, trains):
    return {"rows": pd.DataFrame(rows, columns=ROW_COLUMNS) if rows else pd.DataFrame(columns=ROW_COLUMNS),
            "training": pd.DataFrame(trains, columns=TRAIN_COLUMNS) if trains else pd.DataFrame(columns=TRAIN_COLUMNS)}


def evaluate(head, models, X_by_model, cc, y, groups, train_idx, test_subjects, seed, use_ea, rows, trains,
             target=np.nan, parts=None, extra_of=None):
    """Trains every model once on train_idx and predicts every test subject on its own (zero-shot). X_by_model: the input
    trials of each network (EEGNet: CAR trials; TSMNet: CAR trials, or EA-aligned for TSMNet 'EA on'). parts: {subject:
    (copied positions, other positions)} for the C3 diagnostic. extra_of: {subject: dict} added to its rows."""
    groups = np.asarray(groups)
    for model in models:
        X_in = X_by_model.get(model)
        t0 = time.perf_counter()
        fitted = train(model, X_in, cc, y, groups, train_idx, seed, use_ea)
        trains.append(_train_row(head, model, fitted, time.perf_counter() - t0, groups, train_idx, target))
        for sub in test_subjects:
            idx = np.flatnonzero(groups == sub)
            p, clamp, mineig = predict(model, fitted, X_in, cc, idx, use_ea)
            cp, rp = (parts or {}).get(sub, (None, None))
            rows.append(_row(head, model, sub, y[idx], p, clamp, mineig, cp, rp, **((extra_of or {}).get(sub, {}))))
        del fitted


# =============================================================================================
# Pool data (plan 3), with a one-entry memory so consecutive units of a dataset read it once
# =============================================================================================
_PREP = {}


def prepared(key, loader):
    if key not in _PREP:
        _PREP.clear()
        _PREP[key] = loader()
    return _PREP[key]


def pool_data(ds):
    def load():
        X, y, g, ch = load_checkpoint_set(ds, BCI27["excluded"][ds])
        return {"X": X, "y": y, "groups": g, "ch": ch, "cc": covariance_cache(ds, X, y, g, ch)}
    return prepared(("pool", ds), load)


def subjects_of(groups):
    return [int(s) for s in np.unique(np.asarray(groups))]


def c3_positions(y_sub):
    """Plan 5, C3: from each class the first k = floor(0.25 n / 2) trials in recording order -> (copied, other)
    positions within the subject's trials."""
    y_sub = np.asarray(y_sub)
    k = int(np.floor(float(BCI27["c3_fraction"]) * len(y_sub) / 2.0))
    copied = np.sort(np.concatenate([np.flatnonzero(y_sub == c)[:k] for c in np.unique(y_sub)]))
    other = np.setdiff1d(np.arange(len(y_sub)), copied)
    return copied, other


def c2_labels(y_sub, seed):
    """Plan 5, C2: in each class floor(n_class / 2) trials, drawn with RandomState(seed), get the other label."""
    y_sub = np.asarray(y_sub).copy()
    rng = np.random.RandomState(int(seed))
    out = y_sub.copy()
    classes = np.unique(y_sub)
    if len(classes) != 2:
        return out
    for c in classes:
        pos = np.flatnonzero(y_sub == c)
        flip = rng.choice(pos, size=len(pos) // 2, replace=False)
        out[flip] = classes[classes != c][0]
    return out


def l_seed(ds, target, seed_step):
    subs = subjects_of(pool_data(ds)["groups"])
    return int(BCI27["seed_l"]) + 1000 * BCI27["pool"].index(ds) + subs.index(int(target)) + int(seed_step)


# =============================================================================================
# Units
# =============================================================================================
def l_unit(ds, target, seed_step, conditions):
    """Axis L (plan 5): LOSO of one target with the given conditions; seed_step 0 = seed 1 (every model), else the
    networks only. Returns {'rows', 'training'}."""
    P = pool_data(ds)
    X, y, g, base = P["X"], P["y"], P["groups"], P["cc"]
    target = int(target)
    seed = l_seed(ds, target, seed_step)
    seed_no = 1 + list([0] + list(BCI27["extra_seed_steps"])).index(int(seed_step))
    models = ALL_MODELS if seed_step == 0 else NETWORKS
    tgt = np.flatnonzero(g == target)
    other = np.flatnonzero(g != target)
    N = len(y)
    copied_pos, rest_pos = c3_positions(y[tgt])
    copy_id = int(BCI27["copy_id_offset"]) + target
    rows, trains = [], []
    for cond in conditions:
        head = {"Axis": "L", "Set": ds, "Condition": cond, "EA": "natural", "Seed": seed_no, "Replicate": np.nan,
                "Fold": np.nan, "Role": "target", "Corrupted_Subject": np.nan, "Group": ""}
        if cond == "C0":
            X_c, y_c, g_c, cc, train_idx = X, y, g, base, other
        else:
            pos = copied_pos if cond == "C3" else np.arange(len(tgt))
            src = tgt[pos]
            y_copy = c2_labels(y[tgt], int(BCI27["seed_c2"]) + subjects_of(g).index(target))[pos] if cond == "C2" else y[src]
            X_c = np.concatenate([X, X[src]], axis=0)
            y_c = np.concatenate([y, y_copy])
            g_c = np.concatenate([g, np.full(len(src), copy_id, dtype=g.dtype)])
            cc = derive_cache(base, np.concatenate([np.arange(N), src]), np.ones(N + len(src)), g_c, use_ea=True)
            train_idx = np.concatenate([other, np.arange(N, N + len(src))])
        evaluate(head, models, {M_EEG: X_c, M_TSM: X_c}, cc, y_c, g_c, train_idx, [target], seed, True, rows, trains,
                 target=target, parts={target: (copied_pos, rest_pos)})
        del X_c, cc
    return _frames(rows, trains)


def u_folds(groups, rep):
    import evaluation as ev
    n_folds = int(BCI27["smoke"]["n_folds"]) if smoke() else int(BCI27["n_folds"])
    return ev.fold_partition(groups, n_folds, int(BCI27["seed_u_part"]) + int(rep))


def u1_subject(train_subjects, rep, fold):
    subs = sorted(int(s) for s in train_subjects)
    return subs[np.random.RandomState(int(BCI27["seed_u1"]) + 100 * int(rep) + int(fold)).randint(len(subs))]


def u_scale(cond, groups, train_idx, test_idx, u1_sub):
    """Per-trial factor of a condition of axis U (plan 6)."""
    f = BCI27["factors"]
    s = np.ones(len(groups), dtype=np.float64)
    if cond == "U1":
        s[np.asarray(groups) == u1_sub] = float(f["U1"])
    elif cond == "U2":
        s[np.asarray(train_idx)] = float(f["U2"])
    elif cond == "U3":
        s[:] = float(f["U3"])
    elif cond == "REV":
        s[np.asarray(test_idx)] = float(f["REV"])
    elif cond != "C0":
        raise ValueError(cond)
    return s


def u_unit(ds, rep, fold):
    """Axis U (plan 6): one fold of one replicate; every condition with EA on and off, each model on its conditions."""
    P = pool_data(ds)
    X, y, g, base = P["X"], P["y"], P["groups"], P["cc"]
    tr, te = u_folds(g, rep)[int(fold)]
    seed = int(BCI27["seed_u_train"]) + 100 * int(rep) + int(fold)
    u1 = u1_subject(np.unique(g[tr]), rep, fold)
    test_subjects = subjects_of(g[te])
    rows, trains = [], []
    conds = BCI27["u_conditions"]
    for cond in conds["classical"]:
        scale = u_scale(cond, g, tr, te, u1)
        X_s = scaled(X, scale) if cond in conds["networks"] else None
        for ea in (True, False):
            cc = derive_cache(base, np.arange(len(y)), scale, g, use_ea=ea)
            models = list(CLASSICAL) + (list(NETWORKS) if cond in conds["networks"] else [])
            X_by = {}
            if X_s is not None:
                X_by = {M_EEG: X_s, M_TSM: broadband_aligned(X_s, cc, g) if ea else X_s}
            head = {"Axis": "U", "Set": ds, "Condition": cond, "EA": "on" if ea else "off", "Seed": np.nan,
                    "Replicate": int(rep) + 1, "Fold": int(fold) + 1,
                    "Role": "spillover" if cond == "U1" else ("clean" if cond == "C0" else "direct"),
                    "Corrupted_Subject": u1 if cond == "U1" else np.nan, "Group": ""}
            evaluate(head, models, X_by, cc, y, g, tr, test_subjects, seed, ea, rows, trains)
            del cc, X_by
        del X_s
    return _frames(rows, trains)


# ---------------------------------------------------------------------------------------------
# Real errors (plan 7)
# ---------------------------------------------------------------------------------------------
def smoke_keep(session, pairs):
    """Smoke test: the first 4 and the last 2 subjects of the session plus the members of the pairs."""
    subs = [s for s, _, _ in v47_files(session)]
    return set(subs[:4]) | set(subs[-2:]) | {int(x) for p in pairs for x in p}


def real_data(name, state):
    """Prepared data of a real-errors set: leakage sets in state 'kept'; the unit set in state 'raw' or 'corrected'."""
    R = BCI27["real"]
    if name in R["leak_sets"]:
        spec = R["leak_sets"][name]

        def load():
            if spec["source"] == "v47":
                keep = smoke_keep(spec["session"], spec["pairs"]) if smoke() else None
                X, y, g, ch = load_v47_set(spec["session"], corrected=True, keep_subjects=keep)
            else:
                X, y, g, ch = load_checkpoint_set(spec["dataset"], spec["excluded"])
            return {"X": X, "y": y, "groups": g, "ch": ch,
                    "cc": covariance_cache(name.replace(" ", "_") + "_kept", X, y, g, ch)}
        return prepared(("real", name, "kept"), load)
    spec = R["unit_set"]
    if name != spec["name"] or state not in ("raw", "corrected"):
        raise ValueError(f"{name} {state}")

    def load_u():
        keep = smoke_keep(spec["session"], []) if smoke() else None
        X, y, g, ch = load_v47_set(spec["session"], corrected=(state == "corrected"), keep_subjects=keep)
        return {"X": X, "y": y, "groups": g, "ch": ch,
                "cc": covariance_cache(name.replace(" ", "_") + "_" + state, X, y, g, ch)}
    return prepared(("real", name, state), load_u)


def pair_members(name):
    return sorted({int(x) for p in BCI27["real"]["leak_sets"][name]["pairs"] for x in p})


def partners(name, target):
    return sorted({int(x) for p in BCI27["real"]["leak_sets"][name]["pairs"] if int(target) in [int(v) for v in p]
                   for x in p if int(x) != int(target)})


def rl_unit(name, target):
    """Real errors (i): LOSO of a copied subject with its partner in training ('in') and removed ('out')."""
    P = real_data(name, "kept")
    X, y, g, cc = P["X"], P["y"], P["groups"], P["cc"]
    target = int(target)
    seed = int(BCI27["real"]["seed_r_loso"]) + target
    rows, trains = [], []
    for state in ("in", "out"):
        drop = [target] + (partners(name, target) if state == "out" else [])
        train_idx = np.flatnonzero(~np.isin(g, drop))
        head = {"Axis": "RL", "Set": name, "Condition": state, "EA": "natural", "Seed": 1, "Replicate": np.nan,
                "Fold": np.nan, "Role": "target", "Corrupted_Subject": np.nan, "Group": ""}
        evaluate(head, ALL_MODELS, {M_EEG: X, M_TSM: X}, cc, y, g, train_idx, [target], seed, True, rows, trains,
                 target=target)
    return _frames(rows, trains)


def unit_group(name, sub):
    for label, (lo, hi) in BCI27["real"]["unit_set"]["groups"].items():
        if int(lo) <= int(sub) <= int(hi):
            return label
    return "other"


def ru_unit(name, state, rep, fold):
    """Real errors (ii): 5-fold CV of a set in one state ('kept' / 'removed' for a leakage set, 'raw' / 'corrected' for
    the unit set), one replicate and fold. The partition is that of the subjects of the state."""
    import evaluation as ev
    R = BCI27["real"]
    is_unit = name == R["unit_set"]["name"]
    P = real_data(name, state if is_unit else "kept")
    X, y, g, cc = P["X"], P["y"], P["groups"], P["cc"]
    rows_state = np.flatnonzero(~np.isin(g, pair_members(name))) if (not is_unit and state == "removed") \
        else np.arange(len(y))
    n_folds = int(BCI27["smoke"]["n_folds"]) if smoke() else int(BCI27["n_folds"])
    tr_l, te_l = ev.fold_partition(g[rows_state], n_folds, int(R["seed_r_part"]) + int(rep))[int(fold)]
    tr, te = rows_state[tr_l], rows_state[te_l]
    seed = int(R["seed_r_train"]) + 100 * int(rep) + int(fold)
    test_subjects = subjects_of(g[te])
    head = {"Axis": "RU", "Set": name, "Condition": state, "EA": "natural", "Seed": np.nan, "Replicate": int(rep) + 1,
            "Fold": int(fold) + 1, "Role": "test", "Corrupted_Subject": np.nan, "Group": ""}
    extra = {s: {"Group": unit_group(name, s) if is_unit else ("pair" if s in pair_members(name) else "")}
             for s in test_subjects}
    rows, trains = [], []
    evaluate(head, ALL_MODELS, {M_EEG: X, M_TSM: X}, cc, y, g, tr, test_subjects, seed, True, rows, trains,
             extra_of=extra)
    return _frames(rows, trains)
