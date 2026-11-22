"""
ProjectEEG v4.7 - one evaluation unit (one dataset x one session x one replicate), docs/CONFIRMATORY_PLAN_V47.md sections
2 and 4.

The session's data of all usable subjects are treated exactly as session 1 in v4.6 (unit46.py, release 4.6.0):
1. The frozen evaluation (dev_evaluation.run_frozen_evaluation): FBCSP, TS-LDA and EEGNet-DANN per fold, the population
   models and the record of every test subject.
2. Per fold, TSMNet on the same training subjects (partb.fit_tsmnet, frozen as release 4.5.5) and its diagnostics
   (unit46.tsm_diagnostics: output-layer row norms, nu, loss, smallest eigenvalue of its SPD matrices).
3. Per test subject: the three arms of v4.6's session-1 path - ZS_Static, ZS_CTTEA and FT_New - for FBCSP, TS-LDA,
   EEGNet-DANN (the calls of cross_session.subject_probabilities when its session-1 trials are the subject's trials) and
   TSMNet (the calls of partb.tsm_member_probs for session 1), the comparator (cross_session's ensemble of FBCSP, TS-LDA and
   EEGNet-DANN) and the system (equal-weight mean of FBCSP, TSMNet and EEGNet-DANN). The calibration block length and the
   runs-test z of the subject's labels are recorded.
The functions below copy those session-1 branches line by line (the frozen files are called, never changed; the session-2
part they also compute is not needed here). tests/test_v47_analysis.py checks on synthetic data that they give exactly the
probabilities of cross_session.subject_probabilities and partb.tsm_member_probs for session 1. No information from another
session of the test subject is used: every session is an independent cold start.
"""
import time

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP, M_TS, M_DANN
import online_alignment as oa
import cross_session as cs
import partb
import partb_spd as spd
import unit46
from v45b_settings import V45B
from v47_settings import V47, replicate

SYSTEM = V47["system"]["name"]
COMPARATOR = V47["comparator"]["name"]
M_TSM = "TSMNet"
ARMS = tuple(V47["arms"])
MODELS3 = (M_FBCSP, M_TS, M_DANN)


def subject_split(rec, y, fold, sub):
    """Protocol C split of the subject's trials, as cross_session.subject_probabilities computes it for session 1."""
    d0 = rec.subj[(fold, M_FBCSP, sub)]
    tune, ev, y_tune = d0["tune_gidx"], d0["eval_gidx"], d0["y_tune"]
    ev_c, block_end, ok, reason = oa.causal_split(tune, ev, y)
    return {"tune": tune, "eval": ev, "y_tune": y_tune, "ev_c": ev_c, "block_end": block_end, "ok": bool(ok), "reason": reason,
            "pos": np.searchsorted(ev, ev_c) if ok else None, "all": np.flatnonzero(rec.groups == sub)}


def classic_deep_probs(rec, cc, X, y, fold, sub, sp):
    """{(model, arm): (T, 2)} of FBCSP, TS-LDA, EEGNet-DANN and the comparator: the 'ok1' branches of
    cross_session.subject_probabilities (release 4.5.4, frozen) with the session's own trials as session 1."""
    probs = {}
    tune1, ev1_c, y_tune1, pos1 = sp["tune"], sp["ev_c"], sp["y_tune"], sp["pos"]
    for name in MODELS3:
        if (fold, name) not in rec.models or (fold, name, sub) not in rec.subj:
            continue
        m = rec.models[(fold, name)]
        d = rec.subj[(fold, name, sub)]
        if name == M_DANN:
            Wr1 = oa.deep_alignments(cc, tune1, ev1_c, m.dual_stream, online=True)
            zs_s1, ft_1 = d["p_zs"][pos1], d["p_ft"][pos1]
            zs_o1, _ = oa.deep_cttea_probas(m, cc, X, tune1, ev1_c, y_tune1, Wr1, with_ft=False)
        else:
            if name == M_FBCSP:
                zs_s1, ft_1 = d["p_zs"][pos1], d["p_ft"][pos1]
            else:
                zs_s1, ft_1 = oa.classical_cttea_probas(m, cc, tune1, ev1_c, y_tune1,
                                                        oa.classical_alignments(cc, tune1, ev1_c, online=False))
            zs_o1, _ = oa.classical_cttea_probas(m, cc, tune1, ev1_c, y_tune1,
                                                 oa.classical_alignments(cc, tune1, ev1_c, online=True), with_ft=False)
        for arm, p in zip(cs.ARMS_S1, (zs_s1, zs_o1, ft_1)):
            probs[(name, arm)] = p
    for arm in cs.ARMS_S1:
        if all((nm, arm) in probs for nm in MODELS3):
            probs[(cs.M_ENS, arm)] = cs.ensemble_proba([probs[(nm, arm)] for nm in MODELS3])
    return probs


def tsm_probs(dm, Z, sp):
    """{arm: (T, 2)} of TSMNet: the session-1 branch of partb.tsm_member_probs (release 4.5.5, frozen)."""
    fl = V45B["tsmnet"]["eig_floor"]
    tune1, ev1 = sp["tune"], sp["ev_c"]
    Z1e = Z[ev1]
    g, s = spd.domain_stats(Z[tune1], fl)
    b = partb.tsm_fixed_tune(dm, [(Z[tune1], g, s)], sp["y_tune"],
                             {"s": (Z1e,) + spd.static_stats(Z[tune1], len(ev1), fl), "r": (Z1e,) + spd.running_stats(Z[tune1], Z1e, fl)})
    return dict(zip(cs.ARMS_S1, (b["s"][0], b["r"][0], b["s"][1])))


def order_info(y, sp):
    from order_audit import runs_test
    all_ = np.asarray(sp["all"])
    return {"Block_Length": int(sp["block_end"] - int(np.min(all_)) + 1) if len(all_) else 0,
            "Runs_z": float(runs_test(np.asarray(y)[all_])[2])}


def rows(head, fold, sub, probs, y_eval):
    from dev_evaluation import _bacc, _brier
    out = []
    for (model, arm), p in sorted(probs.items(), key=lambda kv: (kv[0][0], ARMS.index(kv[0][1]))):
        out.append(dict(head, Fold=int(fold) + 1, Subject=sub, Model=model, Arm=arm, N_Eval=int(len(y_eval)),
                        N_New_Labels=int(V47["new_labels"][arm]), BAcc=_bacc(y_eval, p), Brier=_brier(y_eval, p)))
    return out


def v47_unit(ds_name, ses, rep_index):
    """One dataset x one session x one replicate. Returns {table: DataFrame}: arms, subjects, training (TSMNet
    diagnostics), timing."""
    from dev_evaluation import run_frozen_evaluation
    import build47
    rep = replicate(rep_index)
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    X, y, groups, ch_names = build47.load_session(ds_name, ses)
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, f"{ds_name}_{ses}", ch_names, rep)
    t_frozen = time.perf_counter() - t0
    cc = rec.cov_cache
    head = {"Dataset": ds_name, "Session": ses, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})
    p = int(V45B["tsmnet"]["n_bimap"])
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
        train_r.append(dict(head, Fold=int(fold) + 1, Model=M_TSM, Seconds=sec_t, Test_Subjects=len(fold_subs),
                            Target_Ratio=dm_t.target_ratio, Blend_Alpha=dm_t.blend_alpha,
                            **unit46.tsm_diagnostics(dm_t, Z[need] if Z is not None else None)))
        for sub in fold_subs:
            sp = subject_split(rec, y, fold, sub)
            info = {"N": int(len(sp["all"])), "Included": sp["ok"], "Exclusion": sp["reason"], "Eval": int(len(sp["ev_c"]))}
            if sp["ok"]:
                info["Reference_Drift"] = oa.reference_drift(cc["riem_covs_raw"][sp["tune"]], cc["riem_covs_raw"][sp["ev_c"]])
            subj_r.append(dict(head, Fold=int(fold) + 1, Subject=sub, **info, **order_info(y, sp)))
            if not sp["ok"]:
                continue
            probs = classic_deep_probs(rec, cc, rec.X_car, y, fold, sub, sp)
            for arm, pr in tsm_probs(dm_t, Z, sp).items():
                probs[(M_TSM, arm)] = pr
            for arm in ARMS:
                members = V47["system"]["members"]
                if all((mm, arm) in probs for mm in members):
                    probs[(SYSTEM, arm)] = cs.ensemble_proba([probs[(mm, arm)] for mm in members])
            arm_r.extend(rows(head, fold, sub, probs, y[sp["ev_c"]]))
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, TSMNet_And_Arms_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects), Folds=len(folds), Trials=int(len(y)))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "training": pd.DataFrame(train_r), "timing": timing}
