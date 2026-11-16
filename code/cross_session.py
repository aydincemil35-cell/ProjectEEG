"""
ProjectEEG v4.5 - cross-session evaluation of returning users (docs/DEV_PLAN_V45.md, sections 3-5).

The population models are the frozen ones of v4.1-v4.4, trained on session 1 of the training subjects (the recorded
models of dev_evaluation.run_frozen_evaluation). A test subject is then followed into session 2:

  session 2 split    as protocol C: the balanced first 20 trials are the calibration block (unlabelled for the ZS arms,
                     labelled for the arms that say so), the later trials are evaluated, trial by trial, causally
  ZS_Static          population model, session 2 aligned by its static reference (the 20 calibration trials)
  ZS_CTTEA           population model, session 2 aligned by the causal running reference (online_alignment)
  FT_New             the v4.1 personalisation with the 20 new labelled trials, static reference
  Carry              the v4.1 personalisation with the subject's own labelled session-1 trials, each session aligned by
                     its own reference (session 1: the mean covariance of all its trials, in the past; session 2: static)
  Carry_CTTEA        as Carry, session-2 trials aligned by the causal running reference
  Carry_FT_New       as Carry, plus the 20 new labelled calibration trials (aligned by the static session-2 reference)
  session-1 benchmark: ZS_Static, ZS_CTTEA and FT_New on the same subject's session 1 (protocol C split), to size the
                     session loss and the value of labels in a first and a later session

The personalisation hyper-parameters (target_ratio, blend_alpha) are the frozen ones, chosen for 20 calibration trials;
they are NOT re-tuned for the larger carry-over set. The new code only calls the frozen functions (evaluation.py,
models.py, online_alignment.py); it adds no model and changes no frozen file. Tests: tests/test_cross_session.py.
"""
import time

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP, M_TS, M_DANN
import evaluation as ev
import online_alignment as oa
from models import EuclideanAlignment
from v45_settings import V45

MODELS = (M_FBCSP, M_TS, M_DANN)
M_ENS = V45["ensemble"]
ARMS_S2 = tuple(V45["arms"])
ARMS_S1 = tuple(V45["benchmark_arms"])
CHUNK_TS = 240          # trials per tangent-space call (memory only; results do not depend on it)


# =============================================================================================
# Small helpers
# =============================================================================================
def ea_matrix(covs):
    """The Euclidean-alignment matrix R^(-1/2) of a set of covariances (models.EuclideanAlignment)."""
    return EuclideanAlignment().fit_from_covariances(np.asarray(covs)).R_inv_sqrt


def extended_cache(cc1, cc2):
    """Covariance cache of session 1 followed by session 2 (trial i of session 2 has index n1 + i). Only the three
    arrays the cross-session functions read; the per-subject entries of the frozen cache are not needed."""
    return {"broadband_covs": np.concatenate([cc1["broadband_covs"], cc2["broadband_covs"]]),
            "riem_covs_raw": np.concatenate([cc1["riem_covs_raw"], cc2["riem_covs_raw"]]),
            "fbcsp_covs_raw": np.concatenate([cc1["fbcsp_covs_raw"], cc2["fbcsp_covs_raw"]], axis=1)}


def session_shift(covs_s1_all, covs_s2_cal):
    """Descriptive: affine-invariant distance between the session-1 reference (all its trials) and the mean covariance
    of the 20 session-2 calibration trials, sqrt(sum log^2 eig(W1 R2 W1)), on the directions EA keeps."""
    W1 = ea_matrix(covs_s1_all).astype(np.float64)
    R2 = np.mean(np.asarray(covs_s2_cal).astype(np.float64), axis=0)
    e = np.linalg.eigvalsh(W1 @ R2 @ W1)
    e = e[e > 1e-6 * max(float(np.max(e)), 1e-300)]
    return float(np.sqrt(np.sum(np.log(e) ** 2))) if len(e) else np.nan


def ensemble_proba(plist):
    """Equal-weight mean of the probabilities of the member models (no per-subject weights)."""
    return np.mean(np.stack(plist, axis=0), axis=0)


# =============================================================================================
# Classical models with a time-invariant labelled set
# =============================================================================================
def _ts_vectors(cm, cc, idx, W, chunk=CHUNK_TS):
    """Per-band tangent vectors (before the ITSA rescaling) of trials idx aligned by W: one matrix (ch, ch) for all
    trials, or one per trial (len(idx), ch, ch). Returns a list over bands of (len(idx), d_band)."""
    idx = np.asarray(idx)
    W = np.asarray(W)
    fb_raw, rr_raw = cc["fbcsp_covs_raw"], cc["riem_covs_raw"]
    chunks = []
    for s in range(0, len(idx), chunk):
        sl = idx[s:s + chunk]
        if W.ndim == 2:
            fb, rr = oa._align(W, fb_raw[:5, sl]), oa._align(W, rr_raw[sl])
        else:
            Wc = W[s:s + chunk]
            fb, rr = oa._align(Wc[None], fb_raw[:5, sl]), oa._align(Wc, rr_raw[sl])
        chunks.append(oa._ts_band_vectors(cm, fb, rr))
    return [np.concatenate(bands, axis=0) for bands in zip(*chunks)]


def classical_fixed_tune(cm, cc, parts, y_tune, eval_gidx, W_eval):
    """ZS and personalised probabilities (T, 2) of a classical model for evaluation trials aligned by W_eval[t]
    (T, ch, ch), when the labelled set is time-invariant: parts = [(trial indices, alignment matrix), ...], each part
    re-expressed under its own matrix; y_tune are the labels in the order of the parts.
    FBCSP features are per trial (one batched call). TS-LDA: the ITSA feature scale at trial t is the mean tangent-
    vector norm over the labelled set and evaluation trials 1..t (as online_alignment, batch 'causal').
    With parts = [(calibration trials, their static matrix)] and a static W_eval this is exactly the v4.1
    personalisation (tests/test_cross_session.py)."""
    eval_gidx = np.asarray(eval_gidx)
    W_eval = np.asarray(W_eval)
    y_tune = np.asarray(y_tune)
    T = len(eval_gidx)
    fb_raw = cc["fbcsp_covs_raw"]
    if cm.name == M_FBCSP:
        Ft = np.concatenate([cm.extractor.transform(oa._align(np.asarray(W), fb_raw[:, np.asarray(idx)]))
                             for idx, W in parts], axis=0)
        Fe = cm.extractor.transform(oa._align(W_eval[None], fb_raw[:, eval_gidx]))
        return oa.classical_from_features(cm, Ft, Fe, y_tune)
    bt = [np.concatenate(v, axis=0) for v in zip(*[_ts_vectors(cm, cc, idx, W) for idx, W in parts])]
    be = _ts_vectors(cm, cc, eval_gidx, W_eval)
    norms = [np.linalg.norm(b, axis=1) for b in be]
    p_zs, p_ft = np.empty((T, 2)), np.empty((T, 2))
    for t in range(T):
        scales = [oa._itsa_scale(bt[b], norms[b][:t + 1]) for b in range(len(be))]
        Xt = np.hstack([bt[b] / scales[b] for b in range(len(be))])
        Xe = np.hstack([be[b][t:t + 1] / scales[b] for b in range(len(be))])
        zs, ft = oa.classical_from_features(cm, Xt, Xe, y_tune)
        p_zs[t], p_ft[t] = zs[0], ft[0]
    return p_zs, p_ft


# =============================================================================================
# EEGNet-DANN with a time-invariant labelled set
# =============================================================================================
def deep_fixed_tune(dm, X_car, parts, y_tune, eval_gidx, W_evals):
    """ZS and personalised probabilities of EEGNet-DANN. The network head is fine-tuned once on the labelled set
    (each part aligned by its own matrix), the deep-feature recentring and LDA adaptation are done once (the set is
    time-invariant), and every evaluation trial t is aligned by W_evals[name][t]. W_evals: {name: (T, ch, ch)}.
    Returns {name: (p_zs, p_ft)}. Same calls as evaluation.deep_subject_probas."""
    eval_gidx = np.asarray(eval_gidx)
    y_tune = np.asarray(y_tune)
    model = dm.model
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    Xt = np.concatenate([np.asarray(W).astype(X_car.dtype, copy=False) @ X_car[np.asarray(idx)] for idx, W in parts], axis=0)
    out = {}
    model.set_state(dm.base_state)
    model.recenter_mode_ = "full"
    raws = {}
    for name, W in W_evals.items():
        Xe = np.asarray(W).astype(X_car.dtype, copy=False) @ X_car[eval_gidx]
        raws[name] = oa._deep_features(model, Xe)
    p_zs = {n: model.predict_proba_from_raw_features(r, use_recentered_prior=False) for n, r in raws.items()}
    model.fine_tune(Xt, y_tune, target_ratio=dm.target_ratio, force_recenter_mode="full")
    a = dm.blend_alpha
    for n, r in raws.items():
        prior = model.predict_proba_from_raw_features(r, use_recentered_prior=True) if use_rec_prior else p_zs[n]
        raw_ft = model.predict_proba_from_raw_features(r, use_recentered_prior=False)
        out[n] = (p_zs[n], (1.0 - a) * prior + a * raw_ft)
    model.set_state(dm.base_state)
    return out


# =============================================================================================
# One test subject
# =============================================================================================
def session2_split(y_ext, all2):
    """Protocol C split of the session-2 trials of one subject (global indices in the extended arrays)."""
    all2 = np.asarray(all2)
    _, _, _, _, tune2, eval2 = ev.split_subject_trials(np.zeros(len(all2)), np.asarray(y_ext)[all2], idx_sub=all2)
    ev_c, block_end, ok, reason = oa.causal_split(tune2, eval2, y_ext)
    return tune2, eval2, ev_c, block_end, ok, reason


def subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2):
    """All probabilities of one test subject, or (None, info) if the subject cannot be evaluated.
    Returns (probs, info): probs[(session, model, arm)] -> (T, 2) for the three models, info -> split and drift data."""
    d0 = rec.subj[(fold, M_FBCSP, sub)]
    tune1, eval1, y_tune1 = d0["tune_gidx"], d0["eval_gidx"], d0["y_tune"]
    ev1_c, _, ok1, reason1 = oa.causal_split(tune1, eval1, y_ext)
    tune2, eval2, ev2_c, _, ok2, reason2 = session2_split(y_ext, all2)
    all1 = np.flatnonzero(rec.groups == sub)
    info = {"N_S1": int(len(all1)), "N_S2": int(len(all2)), "Included_S1": bool(ok1), "Included_S2": bool(ok2),
            "Exclusion_S1": reason1, "Exclusion_S2": reason2, "Eval_S1": int(len(ev1_c)), "Eval_S2": int(len(ev2_c)),
            "y_eval_S1": y_ext[ev1_c], "y_eval_S2": y_ext[ev2_c]}
    if not ok2:
        return None, info
    y_t2 = y_ext[tune2]
    y_all1 = y_ext[all1]
    riem = cc["riem_covs_raw"]
    info["Reference_Drift_S2"] = oa.reference_drift(riem[tune2], riem[ev2_c])
    info["Session_Shift"] = session_shift(riem[all1], riem[tune2])
    if ok1:
        info["Reference_Drift_S1"] = oa.reference_drift(riem[tune1], riem[ev1_c])
    probs = {}
    pos1 = np.searchsorted(eval1, ev1_c) if ok1 else None
    for name in MODELS:
        if (fold, name) not in rec.models or (fold, name, sub) not in rec.subj:
            continue
        m = rec.models[(fold, name)]
        d = rec.subj[(fold, name, sub)]
        if name == M_DANN:
            key = "broadband_covs" if m.dual_stream else "riem_covs_raw"
            Wst = oa.deep_alignments(cc, tune2, ev2_c, m.dual_stream, online=False)
            Wrun = oa.deep_alignments(cc, tune2, ev2_c, m.dual_stream, online=True)
            zs_s, ft_new = oa.deep_cttea_probas(m, cc, X_ext, tune2, ev2_c, y_t2, Wst)
            zs_o, _ = oa.deep_cttea_probas(m, cc, X_ext, tune2, ev2_c, y_t2, Wrun, with_ft=False)
            W1 = ea_matrix(cc[key][all1])
            W2 = Wst[0]
            c = deep_fixed_tune(m, X_ext, [(all1, W1)], y_all1, ev2_c, {"Carry": Wst, "Carry_CTTEA": Wrun})
            cf = deep_fixed_tune(m, X_ext, [(all1, W1), (tune2, W2)], np.concatenate([y_all1, y_t2]), ev2_c, {"Carry_FT_New": Wst})
            carry, carry_c, carry_f = c["Carry"][1], c["Carry_CTTEA"][1], cf["Carry_FT_New"][1]
            if ok1:
                Ws1 = oa.deep_alignments(cc, tune1, ev1_c, m.dual_stream, online=False)
                Wr1 = oa.deep_alignments(cc, tune1, ev1_c, m.dual_stream, online=True)
                zs_s1, ft_1 = d["p_zs"][pos1], d["p_ft"][pos1]
                zs_o1, _ = oa.deep_cttea_probas(m, cc, X_ext, tune1, ev1_c, y_tune1, Wr1, with_ft=False)
        else:
            Wst = oa.classical_alignments(cc, tune2, ev2_c, online=False)
            Wrun = oa.classical_alignments(cc, tune2, ev2_c, online=True)
            zs_s, ft_new = oa.classical_cttea_probas(m, cc, tune2, ev2_c, y_t2, Wst)
            zs_o, _ = oa.classical_cttea_probas(m, cc, tune2, ev2_c, y_t2, Wrun, with_ft=False)
            W1 = ea_matrix(riem[all1])
            W2 = Wst[0]
            carry = classical_fixed_tune(m, cc, [(all1, W1)], y_all1, ev2_c, Wst)[1]
            carry_c = classical_fixed_tune(m, cc, [(all1, W1)], y_all1, ev2_c, Wrun)[1]
            carry_f = classical_fixed_tune(m, cc, [(all1, W1), (tune2, W2)], np.concatenate([y_all1, y_t2]), ev2_c, Wst)[1]
            if ok1:
                if name == M_FBCSP:      # per-trial features: the protocol S predictions
                    zs_s1, ft_1 = d["p_zs"][pos1], d["p_ft"][pos1]
                else:                    # TS-LDA: causal set of trials for the feature scale
                    zs_s1, ft_1 = oa.classical_cttea_probas(m, cc, tune1, ev1_c, y_tune1,
                                                            oa.classical_alignments(cc, tune1, ev1_c, online=False))
                zs_o1, _ = oa.classical_cttea_probas(m, cc, tune1, ev1_c, y_tune1,
                                                     oa.classical_alignments(cc, tune1, ev1_c, online=True), with_ft=False)
        for arm, p in zip(ARMS_S2, (zs_s, zs_o, ft_new, carry, carry_c, carry_f)):
            probs[(2, name, arm)] = p
        if ok1:
            for arm, p in zip(ARMS_S1, (zs_s1, zs_o1, ft_1)):
                probs[(1, name, arm)] = p
    for sess, arms in ((1, ARMS_S1), (2, ARMS_S2)):
        for arm in arms:
            if all((sess, nm, arm) in probs for nm in MODELS):
                probs[(sess, M_ENS, arm)] = ensemble_proba([probs[(sess, nm, arm)] for nm in MODELS])
    return probs, info


# =============================================================================================
# Rows and the unit
# =============================================================================================
def _scores(y, p):
    from dev_evaluation import _bacc, _brier
    return _bacc(y, p), _brier(y, p)


def arm_rows(head, fold, sub, probs, info):
    rows = []
    for (sess, model, arm), p in sorted(probs.items(), key=lambda kv: (kv[0][0], kv[0][1], ARMS_S2.index(kv[0][2]))):
        y = info["y_eval_S1"] if sess == 1 else info["y_eval_S2"]
        bacc, brier = _scores(y, p)
        rows.append(dict(head, Fold=int(fold) + 1, Subject=sub, Session=sess, Model=model, Arm=arm, N_Eval=int(len(y)),
                         N_Carry_Labels=(info["N_S1"] if arm.startswith("Carry") else 0),
                         N_New_Labels=int(V45["label_budget_new"][arm]), BAcc=bacc, Brier=brier))
    return rows


def v45_unit(ds_name, rep_index):
    """One dataset x one replicate: the frozen evaluation on session 1 (recorded), then every test subject followed
    into session 2. Returns {table: DataFrame}."""
    from data_io import load_dataset
    from dev_evaluation import run_frozen_evaluation
    import session2
    rep = CONFIG["V43"]["replicates"][rep_index]
    X, y, groups, ch_names, _ = load_dataset(ds_name)
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep)
    t_frozen = time.perf_counter() - t0
    X2, y2, groups2, ch2 = session2.load_session2(ds_name)
    if list(ch2) != list(ch_names):
        raise RuntimeError(f"{ds_name}: session-2 channels differ from the session-1 checkpoint")
    X2 = ev.ensure_microvolt_scale(X2)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X2 = X2 - np.mean(X2, axis=1, keepdims=True)
    y2, groups2 = np.asarray(y2), np.asarray(groups2)
    cc2 = ev.prepare_global_covariance_cache(X2, y2, groups2, use_ea=CONFIG["ABLATION"].get("use_ea", True),
                                             dataset_name=f"{ds_name}_session2", ch_names=ch_names)
    n1 = len(y)
    cc = extended_cache(rec.cov_cache, cc2)
    X_ext = np.concatenate([rec.X_car, X2.astype(rec.X_car.dtype, copy=False)])
    y_ext = np.concatenate([y, y2])
    head = {"Dataset": ds_name, "Replicate": rep_index + 1}
    t1 = time.perf_counter()
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    arm_r, subj_r = [], []
    for fold, sub in subjects:
        all2 = n1 + np.flatnonzero(groups2 == sub)
        row = dict(head, Fold=int(fold) + 1, Subject=sub)
        if len(all2) == 0:
            subj_r.append(dict(row, Included_S1=False, Included_S2=False, Exclusion_S2="no session-2 trials for this subject"))
            continue
        probs, info = subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2)
        subj_r.append(dict(row, **{k: v for k, v in info.items() if not k.startswith("y_eval")}))
        if probs:
            arm_r.extend(arm_rows(head, fold, sub, probs, info))
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0,
                                Cross_Session_Min=(time.perf_counter() - t1) / 60.0, Subjects=len(subjects))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "timing": timing}
