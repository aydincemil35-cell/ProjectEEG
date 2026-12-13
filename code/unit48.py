"""
ProjectEEG v4.8 - evaluation units of the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, sections 2 and 6).

Three kinds of unit, one replicate each:
1. two_session_unit (the eight datasets with a second recording day): the v4.6 unit (unit46.v46_unit, release 4.6.0),
   line by line, with three differences and nothing else: session 1 is read by build48.load_session1 (the imported file;
   the excluded subjects removed) and session 2 by build48.load_session2 (the v4.5 or the v4.6 file through its own
   loader); G1: every arm row also holds P1_SD, the SD over the evaluation trials of the class-1 probability; G2: the
   share of TSMNet's SPD eigenvalues at or below 1e-4 x (1 + 1e-6) per fold (training table) and per test
   subject-session (health table). For the six v4.6 datasets the rows must equal the locked V46_arms.csv (plan 5).
2. cold_unit (the seven single-session datasets): the v4.7.2 unit (unit472.v472_unit), line by line, on session 1 read
   by build48.load_session1, without Reference_Drift (plan 7: not computed).
3. the v4.7 datasets: unit472.v472_unit itself, unchanged (run48 calls it).
The arms, the system, the comparator, the seeds and the probabilities are those of the frozen code: cross_session,
partb, unit46 and unit47 functions are called unchanged. None of G1 and G2 stops a unit.
"""
import time

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP, M_DANN
import evaluation as ev
import cross_session as cs
import partb
import unit46
import unit47
import unit472
from v48_settings import V48

SYSTEM = unit46.SYSTEM
M_TSM = unit46.M_TSM
ARMS_S1 = unit46.ARMS_S1
ARMS_S2 = unit46.ARMS_S2


def replicate(rep_index):
    """Replicate r (0-based): CONFIG['V43']['replicates'][r] (None, then partition seeds 101 and 202), as v4.6 and as
    replicates 1-3 of v4.7.2."""
    return CONFIG["V43"]["replicates"][rep_index]


def clamp_share(Z):
    """G2 (as unit472.clamp_share, with the thresholds of CONFIG V48, which equal V472's)."""
    if Z is None or len(Z) == 0:
        return float("nan"), 0
    g = V48["g2"]
    ev_ = np.linalg.eigvalsh(np.asarray(Z, dtype=np.float64))
    lim = float(g["eps"]) * (1.0 + float(g["rel_tol"]))
    return float(np.mean(ev_ <= lim)), int(ev_.size)


def rows_two(head, fold, sub, probs, info):
    """cross_session.arm_rows plus P1_SD (G1), in arm_rows' row order."""
    out = cs.arm_rows(head, fold, sub, probs, info)
    order = sorted(probs.items(), key=lambda kv: (kv[0][0], kv[0][1], ARMS_S2.index(kv[0][2])))
    assert len(order) == len(out)
    for r, ((sess, model, arm), p) in zip(out, order):
        assert r["Session"] == sess and r["Model"] == model and r["Arm"] == arm
        r["P1_SD"] = unit472.p1_sd(p)
    return out


def two_session_unit(ds_name, rep_index):
    """One two-session dataset x one replicate. Returns {table: DataFrame}: arms, subjects, health, training, timing.
    The loop is unit46.v46_unit's, with the G1 and G2 records added."""
    from dev_evaluation import run_frozen_evaluation
    import build48
    rep = replicate(rep_index)
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    X, y, groups, ch_names = build48.load_session1(ds_name)
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep)
    t_frozen = time.perf_counter() - t0
    X2, y2, groups2, ch2 = build48.load_session2(ds_name)
    if list(ch2) != list(ch_names):
        raise RuntimeError(f"{ds_name}: session-2 channels differ from the session-1 checkpoint")
    X2 = ev.ensure_microvolt_scale(X2)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X2 = X2 - np.mean(X2, axis=1, keepdims=True)
    y2, groups2 = np.asarray(y2), np.asarray(groups2)
    cc2 = ev.prepare_global_covariance_cache(X2, y2, groups2, use_ea=CONFIG["ABLATION"].get("use_ea", True),
                                             dataset_name=f"{ds_name}_session2_v48", ch_names=ch_names)
    n1 = len(y)
    cc = cs.extended_cache(rec.cov_cache, cc2)
    X_ext = np.concatenate([rec.X_car, X2.astype(rec.X_car.dtype, copy=False)])
    y_ext = np.concatenate([y, y2])
    head = {"Dataset": ds_name, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})
    p = int(partb.V45B["tsmnet"]["n_bimap"])
    g2_flag = float(V48["g2"]["flag_share"])
    t1 = time.perf_counter()
    arm_r, subj_r, health_r, train_r = [], [], [], []
    for fold in folds:
        ts = time.perf_counter()
        dm_t = partb.fit_tsmnet(rec.X_car, y, groups, rec.train_idx[fold], seed0 + fold)
        sec_t = time.perf_counter() - ts
        fold_subs = [s for f, s in subjects if f == fold]
        need = np.unique(np.concatenate([np.flatnonzero(rec.groups == s) for s in fold_subs]
                                        + [n1 + np.flatnonzero(groups2 == s) for s in fold_subs]))
        Z = None
        if len(need):
            Z = np.full((len(y_ext), p, p), np.nan)
            Z[need] = dm_t.model.spd_matrices(X_ext[need])
        share_f, n_ev = clamp_share(Z[need] if Z is not None else None)
        train_r.append(dict(head, Fold=int(fold) + 1, Model=M_TSM, Seconds=sec_t, Test_Subjects=len(fold_subs),
                            Target_Ratio=dm_t.target_ratio, Blend_Alpha=dm_t.blend_alpha,
                            **unit46.tsm_diagnostics(dm_t, Z[need] if Z is not None else None),
                            Clamp_Share=share_f, Clamp_Eigenvalues=n_ev, G2_Flag=bool(share_f > g2_flag)))
        for sub in fold_subs:
            all2 = n1 + np.flatnonzero(groups2 == sub)
            row = dict(head, Fold=int(fold) + 1, Subject=sub)
            if len(all2) == 0:
                subj_r.append(dict(row, Included_S1=False, Included_S2=False,
                                   Exclusion_S2="no session-2 trials for this subject (excluded by the build)"))
                continue
            probs, info = cs.subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2)
            subj_r.append(dict(row, **{k: v for k, v in info.items() if not k.startswith("y_eval")},
                               **unit46.subject_order_info(y_ext, all2)))
            for sess, idx in ((1, np.flatnonzero(rec.groups == sub)), (2, all2)):
                share_s, _ = clamp_share(Z[idx] if Z is not None else None)
                health_r.append(dict(head, Fold=int(fold) + 1, Subject=sub, Session=sess, Clamp_Share=share_s,
                                     G2_Flag=bool(share_s > g2_flag)))
            if not probs:
                continue
            sp = partb.subject_split(rec, y_ext, fold, sub, all2)
            for (s, a), pr in partb.tsm_member_probs(dm_t, Z, sp).items():
                probs[(s, M_TSM, a)] = pr
            for sess, arms in ((1, ARMS_S1), (2, ARMS_S2)):
                for arm in arms:
                    members = unit46.V46["system"]["members"]
                    if all((sess, mm, arm) in probs for mm in members):
                        probs[(sess, SYSTEM, arm)] = cs.ensemble_proba([probs[(sess, mm, arm)] for mm in members])
            arm_r.extend(rows_two(head, fold, sub, probs, info))
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, TSMNet_And_Arms_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects), Folds=len(folds), Trials=int(len(y) + len(y2)))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "health": pd.DataFrame(health_r),
            "training": pd.DataFrame(train_r), "timing": timing}


def cold_unit(ds_name, rep_index):
    """One single-session dataset x one replicate (session 1 as a cold start). Returns {table: DataFrame}: arms, subjects,
    health, training, timing. The loop is unit472.v472_unit's (without Reference_Drift)."""
    from dev_evaluation import run_frozen_evaluation
    import build48
    rep = replicate(rep_index)
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    X, y, groups, ch_names = build48.load_session1(ds_name)
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep)
    t_frozen = time.perf_counter() - t0
    cc = rec.cov_cache
    head = {"Dataset": ds_name, "Session": 1, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})
    p = int(partb.V45B["tsmnet"]["n_bimap"])
    g1_min, g2_flag = float(V48["g1_min_sd"]), float(V48["g2"]["flag_share"])
    t1 = time.perf_counter()
    arm_r, subj_r, health_r, train_r = [], [], [], []
    for fold in folds:
        ts = time.perf_counter()
        dm_t = partb.fit_tsmnet(rec.X_car, y, groups, rec.train_idx[fold], seed0 + fold)
        sec_t = time.perf_counter() - ts
        fold_subs = [s for f, s in subjects if f == fold]
        need = np.unique(np.concatenate([np.flatnonzero(rec.groups == s) for s in fold_subs])) if fold_subs else np.array([], int)
        Z = None
        if len(need):
            Z = np.full((len(y), p, p), np.nan)
            Z[need] = dm_t.model.spd_matrices(rec.X_car[need])
        share_f, n_ev = clamp_share(Z[need] if Z is not None else None)
        train_r.append(dict(head, Fold=int(fold) + 1, Model=M_TSM, Seconds=sec_t, Test_Subjects=len(fold_subs),
                            Target_Ratio=dm_t.target_ratio, Blend_Alpha=dm_t.blend_alpha,
                            **unit46.tsm_diagnostics(dm_t, Z[need] if Z is not None else None),
                            Clamp_Share=share_f, Clamp_Eigenvalues=n_ev, G2_Flag=bool(share_f > g2_flag),
                            DANN_From_Cache=unit472._from_cache(rec.models.get((fold, M_DANN)))))
        for sub in fold_subs:
            sp = unit47.subject_split(rec, y, fold, sub)
            info = {"N": int(len(sp["all"])), "Included": sp["ok"], "Exclusion": sp["reason"], "Eval": int(len(sp["ev_c"]))}
            share_s, _ = clamp_share(Z[np.flatnonzero(rec.groups == sub)] if Z is not None else None)
            srow = dict(head, Fold=int(fold) + 1, Subject=sub, **info, **unit47.order_info(y, sp), Clamp_Share=share_s,
                        G2_Flag=bool(share_s > g2_flag))
            subj_r.append(srow)
            health_r.append(dict(head, Fold=int(fold) + 1, Subject=sub, Clamp_Share=share_s, G2_Flag=bool(share_s > g2_flag)))
            if not sp["ok"]:
                continue
            probs = unit47.classic_deep_probs(rec, cc, rec.X_car, y, fold, sub, sp)
            for arm, pr in unit47.tsm_probs(dm_t, Z, sp).items():
                probs[(M_TSM, arm)] = pr
            for arm in unit47.ARMS:
                members = unit47.V47["system"]["members"]
                if all((mm, arm) in probs for mm in members):
                    probs[(SYSTEM, arm)] = cs.ensemble_proba([probs[(mm, arm)] for mm in members])
            rr = unit472.rows(head, fold, sub, probs, y[sp["ev_c"]])
            arm_r.extend(rr)
            low = min((r["P1_SD"] for r in rr), default=float("nan"))
            srow.update({"G1_Min_P1_SD": low, "G1_Flag": bool(np.isfinite(low) and low < g1_min),
                         "G1_Constant": ";".join(f"{r['Model']}/{r['Arm']}" for r in rr if r["P1_SD"] < g1_min)})
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, TSMNet_And_Arms_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects), Folds=len(folds), Trials=int(len(y)))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "health": pd.DataFrame(health_r),
            "training": pd.DataFrame(train_r), "timing": timing}
