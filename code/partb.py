"""
ProjectEEG v4.5 Part B - one evaluation unit (one dataset x one replicate) with the two new models
(docs/DEV_PLAN_V45.md section 9; docs/DEV_PLAN_V45_PART_B.md).

Per unit:
1. The frozen evaluation of session 1 (dev_evaluation.run_frozen_evaluation), as in Part A; its networks come from the
   weight cache of the Part A run when it is there.
2. Per fold, the two new models are trained on the same training subjects:
     EEG-SimpleConv  evaluation.fit_deep_model with the wrapper class replaced (partb_models.SimpleConvWrapper), seed
                     and adaptation settings of the EEGNet-DANN model of the fold;
     TSMNet          partb_models.TSMNetWrapper on the CAR-referenced training trials without EA, seed of the fold, the
                     frozen default adaptation settings.
3. Per test subject: the Part A arms of FBCSP, TS-LDA, EEGNet-DANN and their ensemble (cross_session.subject_probabilities,
   unchanged), the same six session-2 arms and three session-1 arms for the new models, and the two variant ensembles.
   EEG-SimpleConv goes through the same functions as EEGNet-DANN (deep_member_probs; the unit also runs EEGNet-DANN through
   it and records the difference to Part A: it must be 0). TSMNet's "alignment" is its domain normalisation:
     ZS_Static / FT_New   statistics of the 20 calibration trials (FT: their labels for the frozen personalisation)
     ZS_CTTEA             statistics of the calibration trials and evaluation trials 1..t (causal)
     Carry / Carry_CTTEA  session-1 trials with labels, normalised by the statistics of all session-1 trials; session-2
                          trials by the static / causal reference
     Carry_FT_New         session-1 trials (session-1 statistics) and the 20 calibration trials (static statistics)
     session 1            ZS_Static, ZS_CTTEA, FT_New on the protocol C split of session 1, the same way
Tests: tests/test_partb_spd.py (NumPy, causality), tests/test_partb_torch.py (needs torch), tests/run_synthetic_v45b.py.
"""
import time
import contextlib

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP, M_TS, M_DANN, set_global_seed
import evaluation as ev
import online_alignment as oa
import cross_session as cs
import partb_spd as spd
from v45_settings import V45
from v45b_settings import V45B

M_TSM, M_SC = V45B["new_models"]
ARMS_S2 = tuple(V45["arms"])
ARMS_S1 = tuple(V45["benchmark_arms"])


def _pm():
    import partb_models   # looked up at call time (the synthetic tests replace the wrapper classes)
    return partb_models


@contextlib.contextmanager
def wrapper_class(cls):
    """evaluation.fit_deep_model builds models.TorchClassifierWrapper; for EEG-SimpleConv it builds cls instead."""
    import models
    orig = models.TorchClassifierWrapper
    models.TorchClassifierWrapper = cls
    try:
        yield
    finally:
        models.TorchClassifierWrapper = orig


# =============================================================================================
# Training
# =============================================================================================
def fit_simpleconv(rec, y, groups, fold, seed0):
    dm_full = rec.models[(fold, M_DANN)]
    with wrapper_class(_pm().SimpleConvWrapper):
        return ev.fit_deep_model(rec.X_car, rec.cov_cache, y, groups, rec.train_idx[fold], seed0 + fold,
                                 fixed_hp=(dm_full.target_ratio, dm_full.blend_alpha), dual_stream=dm_full.dual_stream)


def fit_tsmnet(X_car, y, groups, train_idx, fold_seed):
    set_global_seed(fold_seed, include_torch=True)
    w = _pm().TSMNetWrapper()
    tr = np.asarray(train_idx)
    w.fit(X_car[tr], np.asarray(y)[tr], groups=np.asarray(groups)[tr])
    t = CONFIG["TRAINING"]
    return ev.DeepModel(w, w.get_state(), t["target_weight_ratio"], t["ft_blend_alpha"], {}, {"n_inner_val": 0},
                        {"outer": list(getattr(w, "train_loss_curve_", []))}, False)


# =============================================================================================
# Arms of a network that takes EA-aligned trials (EEGNet-DANN, EEG-SimpleConv): Part A's calls
# =============================================================================================
def deep_member_probs(m, cc, X_ext, sp):
    """{(session, arm): (T, 2)} with exactly the calls cross_session.subject_probabilities makes for EEGNet-DANN; the
    session-1 static arm and FT come from evaluation.deep_subject_probas (Part A read them from the record of the
    frozen run, which is the output of the same call)."""
    key = "broadband_covs" if m.dual_stream else "riem_covs_raw"
    tune2, ev2, y_t2 = sp["tune2"], sp["ev2_c"], sp["y_t2"]
    Wst = oa.deep_alignments(cc, tune2, ev2, m.dual_stream, online=False)
    Wrun = oa.deep_alignments(cc, tune2, ev2, m.dual_stream, online=True)
    zs_s, ft_new = oa.deep_cttea_probas(m, cc, X_ext, tune2, ev2, y_t2, Wst)
    zs_o, _ = oa.deep_cttea_probas(m, cc, X_ext, tune2, ev2, y_t2, Wrun, with_ft=False)
    W1 = cs.ea_matrix(cc[key][sp["all1"]])
    c = cs.deep_fixed_tune(m, X_ext, [(sp["all1"], W1)], sp["y_all1"], ev2, {"Carry": Wst, "Carry_CTTEA": Wrun})
    cf = cs.deep_fixed_tune(m, X_ext, [(sp["all1"], W1), (tune2, Wst[0])], np.concatenate([sp["y_all1"], y_t2]), ev2,
                            {"Carry_FT_New": Wst})
    out = dict(zip([(2, a) for a in ARMS_S2], (zs_s, zs_o, ft_new, c["Carry"][1], c["Carry_CTTEA"][1], cf["Carry_FT_New"][1])))
    if sp["ok1"]:
        dp = ev.deep_subject_probas(m, cc, X_ext, sp["tune1"], sp["eval1"], sp["y_tune1"])
        pos1 = sp["pos1"]
        Wr1 = oa.deep_alignments(cc, sp["tune1"], sp["ev1_c"], m.dual_stream, online=True)
        zs_o1, _ = oa.deep_cttea_probas(m, cc, X_ext, sp["tune1"], sp["ev1_c"], sp["y_tune1"], Wr1, with_ft=False)
        out.update(zip([(1, a) for a in ARMS_S1], (dp["p_zs"][pos1], zs_o1, dp["p_ft"][pos1])))
    return out


# =============================================================================================
# TSMNet arms (domain statistics in place of EA)
# =============================================================================================
def tsm_fixed_tune(dm, parts, y_tune, evals):
    """ZS and personalised probabilities of TSMNet, as cross_session.deep_fixed_tune: the head is fine-tuned once on the
    labelled set (each part normalised by its own statistics); every evaluation trial t is normalised by evals[name]'s
    statistics for t. parts: [(Z, Gih, s2)], evals: {name: (Z_eval, Gih (T, p, p), s2 (T,))}. Returns {name: (p_zs, p_ft)}
    (p_ft None without a labelled set)."""
    m = dm.model
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    raws = {n: m.features(Z, G, s) for n, (Z, G, s) in evals.items()}
    m.set_state(dm.base_state)
    m.recenter_mode_ = "full"
    p_zs = {n: m.predict_proba_from_raw_features(r, use_recentered_prior=False) for n, r in raws.items()}
    if not parts:
        return {n: (p, None) for n, p in p_zs.items()}
    Ft = np.concatenate([m.features(Z, G, s) for Z, G, s in parts], axis=0)
    m.fine_tune(Ft, np.asarray(y_tune), target_ratio=dm.target_ratio, force_recenter_mode="full")
    a = dm.blend_alpha
    out = {}
    for n, r in raws.items():
        prior = m.predict_proba_from_raw_features(r, use_recentered_prior=True) if use_rec_prior else p_zs[n]
        raw_ft = m.predict_proba_from_raw_features(r, use_recentered_prior=False)
        out[n] = (p_zs[n], (1.0 - a) * prior + a * raw_ft)
    m.set_state(dm.base_state)
    return out


def tsm_member_probs(dm, Z, sp):
    """{(session, arm): (T, 2)} of TSMNet. Z: SPD matrices indexed by global trial index (both sessions)."""
    fl = V45B["tsmnet"]["eig_floor"]
    tune2, ev2 = sp["tune2"], sp["ev2_c"]
    Ze = Z[ev2]
    st2 = spd.static_stats(Z[tune2], len(ev2), fl)
    run2 = spd.running_stats(Z[tune2], Ze, fl)
    g2, s2 = spd.domain_stats(Z[tune2], fl)
    g1, s1 = spd.domain_stats(Z[sp["all1"]], fl)
    new = tsm_fixed_tune(dm, [(Z[tune2], g2, s2)], sp["y_t2"], {"s": (Ze,) + st2, "r": (Ze,) + run2})
    car = tsm_fixed_tune(dm, [(Z[sp["all1"]], g1, s1)], sp["y_all1"], {"s": (Ze,) + st2, "r": (Ze,) + run2})
    cf = tsm_fixed_tune(dm, [(Z[sp["all1"]], g1, s1), (Z[tune2], g2, s2)], np.concatenate([sp["y_all1"], sp["y_t2"]]),
                        {"s": (Ze,) + st2})
    out = dict(zip([(2, a) for a in ARMS_S2], (new["s"][0], new["r"][0], new["s"][1], car["s"][1], car["r"][1], cf["s"][1])))
    if sp["ok1"]:
        tune1, ev1 = sp["tune1"], sp["ev1_c"]
        Z1e = Z[ev1]
        g, s = spd.domain_stats(Z[tune1], fl)
        b = tsm_fixed_tune(dm, [(Z[tune1], g, s)], sp["y_tune1"],
                           {"s": (Z1e,) + spd.static_stats(Z[tune1], len(ev1), fl), "r": (Z1e,) + spd.running_stats(Z[tune1], Z1e, fl)})
        out.update(zip([(1, a) for a in ARMS_S1], (b["s"][0], b["r"][0], b["s"][1])))
    return out


# =============================================================================================
# One test subject
# =============================================================================================
def subject_split(rec, y_ext, fold, sub, all2):
    """The protocol C splits of both sessions, as cross_session.subject_probabilities computes them."""
    d0 = rec.subj[(fold, M_FBCSP, sub)]
    tune1, eval1, y_tune1 = d0["tune_gidx"], d0["eval_gidx"], d0["y_tune"]
    ev1_c, _, ok1, _ = oa.causal_split(tune1, eval1, y_ext)
    tune2, _, ev2_c, _, ok2, _ = cs.session2_split(y_ext, all2)
    all1 = np.flatnonzero(rec.groups == sub)
    return {"tune1": tune1, "eval1": eval1, "y_tune1": y_tune1, "ev1_c": ev1_c, "ok1": bool(ok1),
            "pos1": np.searchsorted(eval1, ev1_c) if ok1 else None, "tune2": tune2, "ev2_c": ev2_c, "ok2": bool(ok2),
            "y_t2": y_ext[tune2], "all1": all1, "y_all1": y_ext[all1]}


def _max_diff(pa, pb):
    keys = sorted(set(pa) | set(pb))
    if any(k not in pa or k not in pb for k in keys):
        return np.inf
    return float(max(np.max(np.abs(np.asarray(pa[k]) - np.asarray(pb[k]))) for k in keys)) if keys else 0.0


# =============================================================================================
# The unit
# =============================================================================================
def v45b_unit(ds_name, rep_index):
    """One dataset x one replicate. Returns {table: DataFrame}: arms (all eight systems), subjects, check (EEGNet-DANN
    through deep_member_probs against Part A), training (the new networks of every fold), timing."""
    from data_io import load_dataset
    from dev_evaluation import run_frozen_evaluation
    import session2
    rep = CONFIG["V43"]["replicates"][rep_index]
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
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
    cc = cs.extended_cache(rec.cov_cache, cc2)
    X_ext = np.concatenate([rec.X_car, X2.astype(rec.X_car.dtype, copy=False)])
    y_ext = np.concatenate([y, y2])
    head = {"Dataset": ds_name, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})

    t1 = time.perf_counter()
    arm_r, subj_r, check_r, train_r = [], [], [], []
    for fold in folds:
        if (fold, M_DANN) not in rec.models:
            raise RuntimeError(f"{ds_name} fold {fold + 1}: no EEGNet-DANN model in the frozen record")
        ts = time.perf_counter()
        dm_s = fit_simpleconv(rec, y, groups, fold, seed0)
        sec_s = time.perf_counter() - ts
        ts = time.perf_counter()
        dm_t = fit_tsmnet(rec.X_car, y, groups, rec.train_idx[fold], seed0 + fold)
        sec_t = time.perf_counter() - ts
        for name, dm, sec in ((M_SC, dm_s, sec_s), (M_TSM, dm_t, sec_t)):
            curve = list(getattr(dm.model, "train_loss_curve_", []))
            train_r.append(dict(head, Fold=fold + 1, Model=name, Seconds=sec,
                                From_Cache=bool(getattr(dm.model, "loaded_from_cache_", False)),
                                Epochs=len(curve), Loss_First=curve[0] if curve else np.nan, Loss_Last=curve[-1] if curve else np.nan,
                                Nu=(dm.model.nu_value() if hasattr(dm.model, "nu_value") else np.nan),
                                Target_Ratio=dm.target_ratio, Blend_Alpha=dm.blend_alpha))
        fold_subs = [s for f, s in subjects if f == fold]
        need = np.unique(np.concatenate([np.flatnonzero(rec.groups == s) for s in fold_subs]
                                        + [n1 + np.flatnonzero(groups2 == s) for s in fold_subs]))
        Z = None
        if len(need):
            p = int(V45B["tsmnet"]["n_bimap"])
            Z = np.full((len(y_ext), p, p), np.nan)
            Z[need] = dm_t.model.spd_matrices(X_ext[need])
        for sub in fold_subs:
            all2 = n1 + np.flatnonzero(groups2 == sub)
            row = dict(head, Fold=int(fold) + 1, Subject=sub)
            if len(all2) == 0:
                subj_r.append(dict(row, Included_S1=False, Included_S2=False, Exclusion_S2="no session-2 trials for this subject"))
                continue
            probs, info = cs.subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2)
            subj_r.append(dict(row, **{k: v for k, v in info.items() if not k.startswith("y_eval")}))
            if not probs:
                continue
            sp = subject_split(rec, y_ext, fold, sub, all2)
            mine_dann = deep_member_probs(rec.models[(fold, M_DANN)], cc, X_ext, sp)
            check_r.append(dict(row, Max_Abs_Diff_DANN=_max_diff(mine_dann, {(s, a): p for (s, mdl, a), p in probs.items()
                                                                            if mdl == M_DANN})))
            for (s, a), p in deep_member_probs(dm_s, cc, X_ext, sp).items():
                probs[(s, M_SC, a)] = p
            for (s, a), p in tsm_member_probs(dm_t, Z, sp).items():
                probs[(s, M_TSM, a)] = p
            for ens_name, members in V45B["variant_ensembles"].items():
                for sess, arms in ((1, ARMS_S1), (2, ARMS_S2)):
                    for arm in arms:
                        if all((sess, mm, arm) in probs for mm in members):
                            probs[(sess, ens_name, arm)] = cs.ensemble_proba([probs[(sess, mm, arm)] for mm in members])
            arm_r.extend(cs.arm_rows(head, fold, sub, probs, info))
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, Part_B_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "check": pd.DataFrame(check_r),
            "training": pd.DataFrame(train_r), "timing": timing}
