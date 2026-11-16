"""
ProjectEEG v4.6 - one evaluation unit (one pool c dataset x one replicate), docs/CONFIRMATORY_PLAN_V46.md sections 2 and 4.

Per unit:
1. The frozen evaluation of session 1 (dev_evaluation.run_frozen_evaluation): FBCSP, TS-LDA and EEGNet-DANN per fold, the
   population models and the record of every test subject (as v4.5).
2. Per fold, TSMNet on the same training subjects: partb.fit_tsmnet, exactly as release 4.5.5 (frozen implementation).
   Diagnostics of the trained network (plan section 6, item 7): output-layer row norms (M1), nu, first and last loss, and
   the smallest eigenvalue of its SPD matrices over the fold's test subjects (L2).
3. Per test subject: cross_session.subject_probabilities (FBCSP, TS-LDA, EEGNet-DANN and the comparator ensemble, unchanged
   since 4.5.4), partb.tsm_member_probs (TSMNet), and the system = equal-weight mean of FBCSP, TSMNet and EEGNet-DANN.
   The block length of the session-2 calibration block and the runs-test z of the subject's session-2 labels are recorded.
No label of an evaluation trial reaches any function (the split dictionaries do not hold them). The frozen modules are
called, never changed.
"""
import time

import numpy as np
import pandas as pd

from config import CONFIG, M_FBCSP
import evaluation as ev
import cross_session as cs
import partb
from v46_settings import V46

SYSTEM = V46["system"]["name"]
COMPARATOR = V46["comparator"]["name"]
M_TSM = "TSMNet"
ARMS_S2 = tuple(V46["arms"])
ARMS_S1 = tuple(V46["benchmark_arms"])


def _to_numpy(t):
    try:
        return t.detach().cpu().numpy()
    except AttributeError:
        return np.asarray(t)


def tsm_diagnostics(dm, Z_need):
    """Output-layer row norms (M1), nu, loss curve ends, and the eigenvalue check of the SPD matrices (L2)."""
    m = dm.model
    W = None
    try:
        W = _to_numpy(dm.base_state["fc_class.weight"])
    except Exception:
        try:
            W = _to_numpy(m.model.fc_class.weight)
        except Exception:
            W = None
    norms = np.linalg.norm(np.asarray(W, dtype=float).reshape(len(W), -1), axis=1) if W is not None else np.array([np.nan])
    curve = list(getattr(m, "train_loss_curve_", []))
    out = {"Row_Norm_Min": float(np.min(norms)), "Row_Norm_Max": float(np.max(norms)),
           "Nu": (m.nu_value() if hasattr(m, "nu_value") else np.nan), "Epochs": len(curve),
           "Loss_First": curve[0] if curve else np.nan, "Loss_Last": curve[-1] if curve else np.nan,
           "From_Cache": bool(getattr(m, "loaded_from_cache_", False))}
    if Z_need is not None and len(Z_need):
        ev_ = np.linalg.eigvalsh(np.asarray(Z_need, dtype=np.float64))
        eps = float(V46["reeig_eps"])
        out.update({"Min_Eigenvalue": float(np.min(ev_)), "Max_Eigenvalue": float(np.max(ev_)),
                    "N_Eigenvalues_Below_Eps": int(np.sum(ev_ < eps)), "N_Matrices": int(len(Z_need)),
                    "Finite_Matrices": bool(np.all(np.isfinite(Z_need)))})
    else:
        out.update({"Min_Eigenvalue": np.nan, "Max_Eigenvalue": np.nan, "N_Eigenvalues_Below_Eps": 0, "N_Matrices": 0,
                    "Finite_Matrices": True})
    return out


def subject_order_info(y_ext, all2):
    """Block length of the session-2 calibration block and the runs-test z of the session-2 labels (plan 6, item 8)."""
    from order_audit import runs_test
    tune2, _, _, block_end, _, _ = cs.session2_split(y_ext, all2)
    all2 = np.asarray(all2)
    return {"Block_Length_S2": int(block_end - int(np.min(all2)) + 1) if len(all2) else 0,
            "Runs_z_S2": float(runs_test(np.asarray(y_ext)[all2])[2])}


def v46_unit(ds_name, rep_index):
    """One dataset x one replicate. Returns {table: DataFrame}: arms, subjects, training (TSMNet diagnostics), timing."""
    from data_io import load_dataset
    from dev_evaluation import run_frozen_evaluation
    import build46
    rep = CONFIG["V43"]["replicates"][rep_index]
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    X, y, groups, ch_names, info1 = load_dataset(ds_name)
    build46.session1_file_check(ds_name, info1.get("source_file"))
    y, groups = np.asarray(y), np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep)
    t_frozen = time.perf_counter() - t0
    X2, y2, groups2, ch2 = build46.load_session2(ds_name)
    if list(ch2) != list(ch_names):
        raise RuntimeError(f"{ds_name}: session-2 channels differ from the session-1 checkpoint")
    X2 = ev.ensure_microvolt_scale(X2)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X2 = X2 - np.mean(X2, axis=1, keepdims=True)
    y2, groups2 = np.asarray(y2), np.asarray(groups2)
    cc2 = ev.prepare_global_covariance_cache(X2, y2, groups2, use_ea=CONFIG["ABLATION"].get("use_ea", True),
                                             dataset_name=f"{ds_name}_session2_v46", ch_names=ch_names)
    n1 = len(y)
    cc = cs.extended_cache(rec.cov_cache, cc2)
    X_ext = np.concatenate([rec.X_car, X2.astype(rec.X_car.dtype, copy=False)])
    y_ext = np.concatenate([y, y2])
    head = {"Dataset": ds_name, "Replicate": rep_index + 1}
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], str(t[1])))
    folds = sorted({f for f, _ in subjects})
    p = int(partb.V45B["tsmnet"]["n_bimap"])
    t1 = time.perf_counter()
    arm_r, subj_r, train_r = [], [], []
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
        train_r.append(dict(head, Fold=int(fold) + 1, Model=M_TSM, Seconds=sec_t, Test_Subjects=len(fold_subs),
                            Target_Ratio=dm_t.target_ratio, Blend_Alpha=dm_t.blend_alpha,
                            **tsm_diagnostics(dm_t, Z[need] if Z is not None else None)))
        for sub in fold_subs:
            all2 = n1 + np.flatnonzero(groups2 == sub)
            row = dict(head, Fold=int(fold) + 1, Subject=sub)
            if len(all2) == 0:
                subj_r.append(dict(row, Included_S1=False, Included_S2=False,
                                   Exclusion_S2="no session-2 trials for this subject (excluded by the build)"))
                continue
            probs, info = cs.subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2)
            subj_r.append(dict(row, **{k: v for k, v in info.items() if not k.startswith("y_eval")},
                               **subject_order_info(y_ext, all2)))
            if not probs:
                continue
            sp = partb.subject_split(rec, y_ext, fold, sub, all2)
            for (s, a), pr in partb.tsm_member_probs(dm_t, Z, sp).items():
                probs[(s, M_TSM, a)] = pr
            for sess, arms in ((1, ARMS_S1), (2, ARMS_S2)):
                for arm in arms:
                    members = V46["system"]["members"]
                    if all((sess, mm, arm) in probs for mm in members):
                        probs[(sess, SYSTEM, arm)] = cs.ensemble_proba([probs[(sess, mm, arm)] for mm in members])
            arm_r.extend(cs.arm_rows(head, fold, sub, probs, info))
    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, TSMNet_And_Arms_Min=(time.perf_counter() - t1) / 60.0,
                                Subjects=len(subjects), Folds=len(folds))])
    return {"arms": pd.DataFrame(arm_r), "subjects": pd.DataFrame(subj_r), "training": pd.DataFrame(train_r), "timing": timing}
