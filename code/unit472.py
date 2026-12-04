"""
ProjectEEG v4.7.2 - one evaluation unit (one dataset x one session x one replicate) on the corrected data
(docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, sections 4 and 5).

The unit is the v4.7 unit (unit47.v47_unit, release 4.7.1) with three differences, and nothing else:
1. the session is read from the v4.7.2 files (build472.load_session: data/v472/, data/v472_manifest.json);
2. G1: every row of the arms table also holds P1_SD, the SD over the evaluation trials of the predicted probability of class 1
   (right hand), and the subject row holds the smallest P1_SD of the subject-session and the flag (below 1e-6);
3. G2: the share of TSMNet's SPD eigenvalues at or below 1e-4 x (1 + 1e-6), per fold (training table) and per test
   subject-session (subject table), flagged above 90%; and G3: whether the fold's EEGNet-DANN came from the weight cache.
The arms, the system, the comparator, the seeds and the probabilities are those of unit47: its functions subject_split,
classic_deep_probs, tsm_probs, order_info and rows are called unchanged (tests/test_v472_analysis.py checks that the
BAcc and Brier rows equal unit47's on the same data). None of G1-G3 stops a unit.
"""
import time

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP, M_DANN
import online_alignment as oa
import cross_session as cs
import partb
import unit46
import unit47
from v45b_settings import V45B
from v47_settings import V47, replicate
from v472_settings import V472

SYSTEM = unit47.SYSTEM
M_TSM = unit47.M_TSM
ARMS = unit47.ARMS


def p1_sd(p):
    """G1: SD over the trials of the class-1 probability."""
    p = np.asarray(p, dtype=np.float64)
    p1 = p[:, 1] if p.ndim == 2 else p
    return float(np.std(p1)) if len(p1) else float("nan")


def clamp_share(Z):
    """G2: share of the eigenvalues of the SPD matrices Z at or below eps x (1 + rel_tol). With float32 matrices only
    eigenvalues that sit exactly at the floor are counted reliably; partly clamped matrices are undercounted (a lower bound)."""
    if Z is None or len(Z) == 0:
        return float("nan"), 0
    g = V472["g2"]
    ev_ = np.linalg.eigvalsh(np.asarray(Z, dtype=np.float64))
    lim = float(g["eps"]) * (1.0 + float(g["rel_tol"]))
    return float(np.mean(ev_ <= lim)), int(ev_.size)


def rows(head, fold, sub, probs, y_eval):
    """unit47.rows plus P1_SD (G1), in unit47's row order."""
    out = unit47.rows(head, fold, sub, probs, y_eval)
    order = sorted(probs.items(), key=lambda kv: (kv[0][0], ARMS.index(kv[0][1])))
    assert len(order) == len(out)
    for r, ((model, arm), p) in zip(out, order):
        assert r["Model"] == model and r["Arm"] == arm
        r["P1_SD"] = p1_sd(p)
    return out


def _from_cache(m):
    for obj in (m, getattr(m, "model", None)):
        if obj is not None and hasattr(obj, "loaded_from_cache_"):
            return bool(getattr(obj, "loaded_from_cache_"))
    return False


def v472_unit(ds_name, ses, rep_index):
    """One dataset x one session x one replicate on the v4.7.2 files. Returns {table: DataFrame}: arms, subjects,
    training (TSMNet diagnostics), timing. The loop is unit47.v47_unit's, line by line, with the G1-G3 records added."""
    from dev_evaluation import run_frozen_evaluation
    import build472
    rep = replicate(rep_index)
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    X, y, groups, ch_names = build472.load_session(ds_name, ses)
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, f"{ds_name}_{ses}", ch_names, rep)
    t_frozen = time.perf_counter() - t0
    cc = rec.cov_cache
    head = {"Dataset": ds_name, "Session": ses, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})
    p = int(V45B["tsmnet"]["n_bimap"])
    g1_min, g2_flag = float(V472["g1"]["min_sd"]), float(V472["g2"]["flag_share"])
    t1 = time.perf_counter()
    arm_r, subj_r, train_r = [], [], []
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
                            DANN_From_Cache=_from_cache(rec.models.get((fold, M_DANN)))))
        for sub in fold_subs:
            sp = unit47.subject_split(rec, y, fold, sub)
            info = {"N": int(len(sp["all"])), "Included": sp["ok"], "Exclusion": sp["reason"], "Eval": int(len(sp["ev_c"]))}
            if sp["ok"]:
                info["Reference_Drift"] = oa.reference_drift(cc["riem_covs_raw"][sp["tune"]], cc["riem_covs_raw"][sp["ev_c"]])
            share_s, _ = clamp_share(Z[np.flatnonzero(rec.groups == sub)] if Z is not None else None)
            srow = dict(head, Fold=int(fold) + 1, Subject=sub, **info, **unit47.order_info(y, sp), Clamp_Share=share_s,
                        G2_Flag=bool(share_s > g2_flag))
            subj_r.append(srow)
            if not sp["ok"]:
                continue
            probs = unit47.classic_deep_probs(rec, cc, rec.X_car, y, fold, sub, sp)
            for arm, pr in unit47.tsm_probs(dm_t, Z, sp).items():
                probs[(M_TSM, arm)] = pr
            for arm in ARMS:
                members = V47["system"]["members"]
                if all((mm, arm) in probs for mm in members):
                    probs[(SYSTEM, arm)] = cs.ensemble_proba([probs[(mm, arm)] for mm in members])
            rr = rows(head, fold, sub, probs, y[sp["ev_c"]])
            arm_r.extend(rr)
            low = min((r["P1_SD"] for r in rr), default=float("nan"))
            srow.update({"G1_Min_P1_SD": low, "G1_Flag": bool(np.isfinite(low) and low < g1_min),
                         "G1_Constant": ";".join(f"{r['Model']}/{r['Arm']}" for r in rr if r["P1_SD"] < g1_min)})
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, TSMNet_And_Arms_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects), Folds=len(folds), Trials=int(len(y)))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "training": pd.DataFrame(train_r), "timing": timing}
