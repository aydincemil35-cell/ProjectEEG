"""
ProjectEEG v4.3 - one evaluation unit: one dataset x one cross-validation replicate (docs/DEVELOPMENT_PLAN.md, 3).

1. The five v4.1 models: the frozen function evaluation.evaluate_cross_subject is called exactly as v4.1 Stage B
   (replicate 1) or C-1 (replicates 2, 3) called it. While it runs, pass-through wrappers around the functions it calls
   (same arguments, same return values) record what v4.3 needs afterwards: the covariance cache, the fitted models of
   every fold, the inner-validation calibration predictions and each test subject's probabilities. Nothing computed
   by v4.3 runs inside that call, so its rows are the v4.1 rows.
2. Afterwards, on the recorded models (no refitting):
     master ensemble (3.3), safety gate (3.5), protocol C with CausalTTEA (3.2, if the dataset is in the CausalTTEA set
     or reported descriptively), calibration budget (3.6, pool a replicate 1). In protocol C the static arms of FBCSP
     and EEGNet-DANN are the protocol S predictions (per-trial features); TS-LDA's static arm is recomputed with the
     causal set of trials for its feature scale, as its CausalTTEA arm (online_alignment._ts_probas).
3. Last, because it trains networks: EEGNet-DANN simplified (3.4, pool a replicate 1), same fold data and seed as
   the full model, adaptation settings of the full model.
"""
import time
import random
import contextlib

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import f_classif

from config import (CONFIG, M_FBCSP, M_TS, M_DANN, M_MASTER, M_SIMPLE, M_FBCSP_GATED, M_TS_GATED)
import evaluation as ev
from models import AdaptiveLDAClassifier
import online_alignment as oa
import ensemble as ens
from stats import brier_score_binary

EXPERTS = ens.EXPERTS
GATED = {M_FBCSP: M_FBCSP_GATED, M_TS: M_TS_GATED}
WRAPPED = ("prepare_global_covariance_cache", "fit_classical_model", "_tune_lda_head", "fit_deep_model",
           "_tune_deep_head", "classical_subject_probas", "deep_subject_probas")


# =============================================================================================
# Recording the frozen run
# =============================================================================================
def _rng_state():
    st = {"np": np.random.get_state(), "py": random.getstate()}
    try:
        import torch
        st["torch"] = torch.get_rng_state()
    except Exception:
        pass
    return st


def _rng_restore(st):
    np.random.set_state(st["np"])
    random.setstate(st["py"])
    if "torch" in st:
        import torch
        torch.set_rng_state(st["torch"])


class Recorder:
    """Pass-through wrappers around the frozen evaluation functions. Every wrapper calls the original with the same
    arguments and returns its result unchanged; what it keeps is used only after evaluate_cross_subject returned."""

    def __init__(self, groups, seed0):
        self.groups = np.asarray(groups)
        self.seed0 = int(seed0)
        self.cov_cache = None
        self.X_car = None
        self.models = {}        # (fold, model) -> ClassicalModel / DeepModel
        self.train_idx = {}     # fold -> training trial indices
        self.inner_cal = {}     # (fold, model) -> {inner-validation subject: (ZS probabilities on its calibration trials, labels)}
        self.subj = {}          # (fold, model, subject) -> probabilities and indices of one test subject
        self._key_of = {}
        self._current = None
        self._orig = {}

    def _fold(self, fold_seed):
        return int(fold_seed) - self.seed0

    @contextlib.contextmanager
    def installed(self):
        self._orig = {k: getattr(ev, k) for k in WRAPPED}
        o, rec = self._orig, self

        def prepare_global_covariance_cache(*a, **k):
            out = o["prepare_global_covariance_cache"](*a, **k)
            rec.cov_cache = out
            return out

        def fit_classical_model(name, cov_cache, y, groups, train_idx, fold_seed, *a, **k):
            key = (rec._fold(fold_seed), name)
            prev, rec._current = rec._current, key
            try:
                m = o["fit_classical_model"](name, cov_cache, y, groups, train_idx, fold_seed, *a, **k)
            finally:
                rec._current = prev
            rec.models[key] = m
            rec._key_of[id(m)] = key
            rec.train_idx[key[0]] = np.asarray(train_idx)
            return m

        def _tune_lda_head(name, F_src, y_src, val_feats):
            best, val_preds = o["_tune_lda_head"](name, F_src, y_src, val_feats)
            if val_feats and rec._current is not None:
                # the tuned base head of the inner model (same steps as _tune_lda_head), applied to calibration trials
                scores, pvalues = f_classif(F_src, y_src)
                sel = ev._selector_from_scores(best["k"], scores, pvalues, F_src, y_src)
                sc = StandardScaler().fit(sel.transform(F_src))
                base = AdaptiveLDAClassifier(shrinkage=best["shrinkage"]).fit(sc.transform(sel.transform(F_src)), y_src)
                rec.inner_cal[rec._current] = {s: (base.predict_proba(sc.transform(sel.transform(X_t))), np.asarray(y_t))
                                               for (s, X_t, y_t, _, _) in val_feats}
            return best, val_preds

        def fit_deep_model(X_car, cov_cache, y, groups, train_idx, fold_seed, *a, **k):
            key = (rec._fold(fold_seed), M_DANN)
            rec.X_car = X_car
            prev, rec._current = rec._current, key
            try:
                dm = o["fit_deep_model"](X_car, cov_cache, y, groups, train_idx, fold_seed, *a, **k)
            finally:
                rec._current = prev
            rec.models[key] = dm
            rec._key_of[id(dm)] = key
            rec.train_idx[key[0]] = np.asarray(train_idx)
            return dm

        def _tune_deep_head(inner, X_car, cov_cache, splits, dual_stream):
            out = o["_tune_deep_head"](inner, X_car, cov_cache, splits, dual_stream)
            if splits and rec._current is not None:
                st = _rng_state()
                try:
                    cal = {}
                    for (s, t_g, y_t, _, _) in splits:
                        ea = ev.target_ea(cov_cache, t_g, dual_stream)
                        Xt = ea.transform(X_car[t_g]) if ea is not None else X_car[t_g]
                        raw_t = inner._extract_scaled_features(inner._transform_scaler(Xt))
                        cal[s] = (inner.predict_proba_from_raw_features(raw_t, use_recentered_prior=False), np.asarray(y_t))
                    rec.inner_cal[rec._current] = cal
                finally:
                    _rng_restore(st)
            return out

        def classical_subject_probas(cm, cov_cache, tune_gidx, eval_gidx, y_tune, *a, **k):
            out = o["classical_subject_probas"](cm, cov_cache, tune_gidx, eval_gidx, y_tune, *a, **k)
            key = rec._key_of.get(id(cm))
            if key is not None and not a and not k:
                sub = rec.groups[int(np.asarray(tune_gidx)[0])]
                rec.subj[key + (sub,)] = {"tune_gidx": np.asarray(tune_gidx), "eval_gidx": np.asarray(eval_gidx),
                                          "y_tune": np.asarray(y_tune), "p_zs": out["p_zs"], "p_ft": out["p_ft"],
                                          "p_zs_calib": out["p_zs_calib"], "Xt": out["Xt"]}
            return out

        def deep_subject_probas(dm, cov_cache, X_car, tune_gidx, eval_gidx, y_tune, *a, **k):
            out = o["deep_subject_probas"](dm, cov_cache, X_car, tune_gidx, eval_gidx, y_tune, *a, **k)
            key = rec._key_of.get(id(dm))
            if key is not None and not a and not k:
                sub = rec.groups[int(np.asarray(tune_gidx)[0])]
                rec.subj[key + (sub,)] = {"tune_gidx": np.asarray(tune_gidx), "eval_gidx": np.asarray(eval_gidx),
                                          "y_tune": np.asarray(y_tune), "p_zs": out["p_zs"], "p_ft": out["p_ft"],
                                          "p_zs_calib": out["p_zs_calib"]}
            return out

        wrappers = {"prepare_global_covariance_cache": prepare_global_covariance_cache,
                    "fit_classical_model": fit_classical_model, "_tune_lda_head": _tune_lda_head,
                    "fit_deep_model": fit_deep_model, "_tune_deep_head": _tune_deep_head,
                    "classical_subject_probas": classical_subject_probas, "deep_subject_probas": deep_subject_probas}
        try:
            for k_, f_ in wrappers.items():
                setattr(ev, k_, f_)
            yield self
        finally:
            for k_, f_ in self._orig.items():
                setattr(ev, k_, f_)


def run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep):
    """evaluate_cross_subject exactly as v4.1 Stage B (rep None) or C-1 / v4.2 G replicates 2-3; plus the record."""
    seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
    rec = Recorder(groups, seed0)
    with rec.installed():
        if rep is None:
            res = ev.evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=True)
        else:
            res = ev.evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=False,
                                            partition_seed=rep["partition_seed"], seed_base=rep["seed_base"])
    if not res:
        raise RuntimeError(f"{ds_name}: evaluation returned no results")
    if rec.cov_cache is None or rec.X_car is None or not rec.subj:
        raise RuntimeError(f"{ds_name}: the record of the frozen evaluation is incomplete")
    return res, rec


# =============================================================================================
# Rows
# =============================================================================================
def _bacc(y, p):
    return float(balanced_accuracy_score(y, np.argmax(p, axis=1)))


def _brier(y, p):
    return float(brier_score_binary(np.asarray(p)[:, 1], np.asarray(y)))


def s_row(head, model, sub, fold, y_eval, p_zs, p_ft, y_tune, p_cal=None, extra=None):
    row = dict(head)
    row.update({"Model": model, "Subject": sub, "Fold": int(fold) + 1, "Calib_Trials": int(len(y_tune)),
                "Eval_Trials": int(len(y_eval)), "Zero_Shot_BAcc": _bacc(y_eval, p_zs), "Fine_Tuned_BAcc": _bacc(y_eval, p_ft),
                "Zero_Shot_AUC": ev._auc(y_eval, p_zs), "Fine_Tuned_AUC": ev._auc(y_eval, p_ft),
                "Zero_Shot_Brier": _brier(y_eval, p_zs), "Fine_Tuned_Brier": _brier(y_eval, p_ft),
                "ZS_Calib_BAcc": (_bacc(y_tune, p_cal) if p_cal is not None and len(np.unique(y_tune)) == 2 else np.nan)})
    if extra:
        row.update(extra)
    return row


# =============================================================================================
# Master ensemble, gate, protocol C, budget, simplified network
# =============================================================================================
def master_fits(rec, folds):
    """Per fold: master-ensemble weights from the inner-validation subjects (ensemble.fit_master_weights)."""
    fits = {}
    for fold in folds:
        if not all((fold, e) in rec.models for e in EXPERTS):
            continue
        vp = {e: rec.models[(fold, e)].val_preds or {} for e in EXPERTS}
        cal = {e: rec.inner_cal.get((fold, e), {}) for e in EXPERTS}
        common = set(vp[EXPERTS[0]])
        for e in EXPERTS:
            common &= set(vp[e]) & set(cal[e])
        inner = []
        for s in sorted(common, key=lambda v: (str(type(v)), v)):
            y_e = np.asarray(vp[M_FBCSP][s][2])
            assert all(len(vp[e][s][2]) == len(y_e) for e in EXPERTS), "inner-validation splits differ between experts"
            inner.append({"subject": s, "y_e": y_e, "zs": {e: vp[e][s][0] for e in EXPERTS},
                          "ft": {e: vp[e][s][1] for e in EXPERTS}, "p_cal": {e: cal[e][s][0] for e in EXPERTS},
                          "y_t": cal[M_FBCSP][s][1]})
        fits[fold] = ens.fit_master_weights(inner)
    return fits


def gate_choice(cm, d, threshold):
    """Leave-one-out over the calibration trials: balanced accuracy of the full personalisation fitted on the other
    trials, against the ZS balanced accuracy on the calibration trials (plan 3.5)."""
    Xt, y_t = d["Xt"], d["y_tune"]
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    n = len(y_t)
    pred = np.empty(n, dtype=int)
    for i in range(n):
        m = np.ones(n, dtype=bool)
        m[i] = False
        p = ev.full_adaptation_proba(cm.lda, cm.train_feats, cm.y_train, Xt[m], y_t[m], Xt[i:i + 1],
                                     cm.target_ratio, cm.blend_alpha, use_rec_prior)
        pred[i] = int(np.argmax(p[0]))
    loo = float(balanced_accuracy_score(y_t, pred)) if len(np.unique(y_t)) == 2 else np.nan
    zs_cal = _bacc(y_t, d["p_zs_calib"]) if len(np.unique(y_t)) == 2 else np.nan
    use_ft = bool(np.isfinite(loo) and np.isfinite(zs_cal) and (loo - zs_cal) >= float(threshold))
    return use_ft, loo, zs_cal


def protocol_c_rows(rec, y, head, fold, sub, fit, master_ft_w):
    """The 2 x 2 arms of protocol C for one subject (FBCSP, TS-LDA, EEGNet-DANN, master ensemble)."""
    d0 = rec.subj[(fold, M_FBCSP, sub)]
    tune, ev_s, y_tune = d0["tune_gidx"], d0["eval_gidx"], d0["y_tune"]
    ev_c, block_end, ok, reason = oa.causal_split(tune, ev_s, y)
    first = int(np.flatnonzero(rec.groups == sub)[0])
    base = dict(head)
    base.update({"Subject": sub, "Fold": int(fold) + 1, "Calib_Trials": int(len(tune)), "Block_Length": block_end - first + 1,
                 "Eval_Trials_S": int(len(ev_s)), "Eval_Trials_C": int(len(ev_c)), "Included": bool(ok), "Exclusion": reason})
    if not ok:
        return [dict(base, Model=m) for m in EXPERTS + (M_MASTER,)]
    pos = np.searchsorted(ev_s, ev_c)
    assert np.array_equal(ev_s[pos], ev_c)
    y_c = y[ev_c]
    cc = rec.cov_cache
    drift = oa.reference_drift(cc["riem_covs_raw"][tune], cc["riem_covs_raw"][ev_c])
    W_cls = oa.classical_alignments(cc, tune, ev_c, online=True)
    arms = {}
    for name in (M_FBCSP, M_TS):
        if (fold, name) not in rec.models or (fold, name, sub) not in rec.subj:
            continue
        d = rec.subj[(fold, name, sub)]
        cm = rec.models[(fold, name)]
        zs_o, ft_o = oa.classical_cttea_probas(cm, cc, tune, ev_c, y_tune, W_cls)
        if name == M_FBCSP:       # per-trial features: the static arms are the protocol S predictions
            zs_s, ft_s = d["p_zs"][pos], d["p_ft"][pos]
        else:                     # TS-LDA: causal set of trials for the feature scale (online_alignment._ts_probas)
            zs_s, ft_s = oa.classical_cttea_probas(cm, cc, tune, ev_c, y_tune, oa.classical_alignments(cc, tune, ev_c, online=False))
        arms[name] = (zs_s, ft_s, zs_o, ft_o)
    if (fold, M_DANN) in rec.models and (fold, M_DANN, sub) in rec.subj:
        dm = rec.models[(fold, M_DANN)]
        d = rec.subj[(fold, M_DANN, sub)]
        W_d = oa.deep_alignments(cc, tune, ev_c, dm.dual_stream, online=True)
        zs_o, ft_o = oa.deep_cttea_probas(dm, cc, rec.X_car, tune, ev_c, y_tune, W_d)
        arms[M_DANN] = (d["p_zs"][pos], d["p_ft"][pos], zs_o, ft_o)
    if fit is not None and master_ft_w is not None and all(e in arms for e in EXPERTS):
        arms[M_MASTER] = tuple(ens.mix(fit["w_zs"] if k % 2 == 0 else master_ft_w, [arms[e][k] for e in EXPERTS])
                               for k in range(4))
    rows = []
    for m, (zs_s, ft_s, zs_o, ft_o) in arms.items():
        r = dict(base, Model=m, Reference_Drift=drift)
        for lab, p in (("ZS_Static", zs_s), ("FT_Static", ft_s), ("ZS_CTTEA", zs_o), ("FT_CTTEA", ft_o)):
            r[f"BAcc_{lab}"] = _bacc(y_c, p)
            r[f"Brier_{lab}"] = _brier(y_c, p)
        rows.append(r)
    return rows


def budget_rows(rec, y, head, fold, sub):
    b = CONFIG["V43"]["budget"]
    sub_gidx = np.flatnonzero(rec.groups == sub)
    y_s = y[sub_gidx]
    i0, i1 = np.flatnonzero(y_s == 0), np.flatnonzero(y_s == 1)
    k = int(b["eval_after_per_class"])
    n0, n1 = len(i0) - k, len(i1) - k
    if min(n0, n1) < int(b["min_eval_per_class"]) or n0 + n1 < int(b["min_eval_total"]):
        return [dict(head, Subject=sub, Fold=int(fold) + 1, Included=False,
                     Exclusion=f"{max(n0, 0)}/{max(n1, 0)} trials per class after the first {k} of each class")]
    ev_local = np.sort(np.concatenate([i0[k:], i1[k:]]))
    rows = []
    for budget in b["budgets"]:
        npc = int(budget) // 2
        tu_local = np.sort(np.concatenate([i0[:npc], i1[:npc]]))
        for name in b["models"]:
            if (fold, name) not in rec.models:
                continue
            cp = ev.classical_subject_probas(rec.models[(fold, name)], rec.cov_cache, sub_gidx[tu_local], sub_gidx[ev_local],
                                             y_s[tu_local])
            y_e = y_s[ev_local]
            rows.append(dict(head, Model=name, Subject=sub, Fold=int(fold) + 1, Budget=int(budget), Included=True,
                             Exclusion="", Calib_Trials=int(len(tu_local)), Eval_Trials=int(len(ev_local)),
                             Zero_Shot_BAcc=_bacc(y_e, cp["p_zs"]), Fine_Tuned_BAcc=_bacc(y_e, cp["p_ft"])))
    return rows


def _n_params(dm):
    try:
        return int(sum(p.numel() for p in dm.model.model.parameters()))
    except Exception:
        return np.nan


# =============================================================================================
# The unit
# =============================================================================================
def dev_unit(ds_name, rep_index, pool, run_c, run_simplified, run_budget):
    from data_io import load_dataset
    v = CONFIG["V43"]
    rep = v["replicates"][rep_index]
    X, y, groups, ch_names, _ = load_dataset(ds_name)
    y = np.asarray(y)
    groups = np.asarray(groups)
    t0 = time.perf_counter()
    res, rec = run_frozen_evaluation(X, y, groups, ds_name, ch_names, rep)
    t_frozen = time.perf_counter() - t0
    head = {"Dataset": ds_name, "Pool": pool, "Replicate": rep_index + 1}

    s_v41 = res["df"].copy()
    s_v41.insert(1, "Pool", pool)
    s_v41.insert(2, "Replicate", rep_index + 1)
    hp = res["hyperparams_df"].copy()
    if len(hp):
        hp.insert(1, "Replicate", rep_index + 1)

    folds = sorted({k[0] for k in rec.models})
    fits = master_fits(rec, folds)
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == M_FBCSP}, key=lambda t: (t[0], t[1]))
    thr = float(v["gate"]["threshold"])
    s_new, gate, wsub, c_rows, b_rows = [], [], [], [], []
    t1 = time.perf_counter()
    for fold, sub in subjects:
        d0 = rec.subj[(fold, M_FBCSP, sub)]
        y_eval, y_tune = y[d0["eval_gidx"]], d0["y_tune"]
        # master ensemble
        fit = fits.get(fold)
        w_ft = None
        if fit is not None and all((fold, e, sub) in rec.subj for e in EXPERTS):
            ds_ = {e: rec.subj[(fold, e, sub)] for e in EXPERTS}
            w_ft, w_sub, brier = ens.subject_ft_weights(fit, {e: ds_[e]["p_zs_calib"] for e in EXPERTS}, y_tune)
            p_zs = ens.mix(fit["w_zs"], [ds_[e]["p_zs"] for e in EXPERTS])
            p_ft = ens.mix(w_ft, [ds_[e]["p_ft"] for e in EXPERTS])
            p_cal = ens.mix(fit["w_zs"], [ds_[e]["p_zs_calib"] for e in EXPERTS])
            s_new.append(s_row(head, M_MASTER, sub, fold, y_eval, p_zs, p_ft, y_tune, p_cal))
            wsub.append(dict(head, Subject=sub, Fold=fold + 1, Lambda=fit["lambda"],
                             **{f"Brier_{e}": brier[e] for e in EXPERTS},
                             **{f"W_Subject_{e}": w for e, w in zip(EXPERTS, w_sub)},
                             **{f"W_FT_{e}": w for e, w in zip(EXPERTS, w_ft)}))
        # safety gate
        for name in v["gate"]["models"]:
            if (fold, name, sub) not in rec.subj:
                continue
            d = rec.subj[(fold, name, sub)]
            use_ft, loo, zs_cal = gate_choice(rec.models[(fold, name)], d, thr)
            s_new.append(s_row(head, GATED[name], sub, fold, y_eval, d["p_zs"], d["p_ft"] if use_ft else d["p_zs"],
                               y_tune, d["p_zs_calib"]))
            gate.append(dict(head, Model=name, Subject=sub, Fold=fold + 1, LOO_FT_Calib_BAcc=loo, ZS_Calib_BAcc=zs_cal,
                             Uses_FT=use_ft))
        if run_c:
            c_rows.extend(protocol_c_rows(rec, y, head, fold, sub, fit, w_ft))
        if run_budget:
            b_rows.extend(budget_rows(rec, y, head, fold, sub))
    t_extra = time.perf_counter() - t1

    mw = []
    for fold, fit in fits.items():
        row = dict(head, Fold=fold + 1, N_Inner_Subjects=fit["n_inner"], Fallback_Equal_Weights=fit["fallback"],
                   Lambda=fit["lambda"])
        row.update({f"W_ZS_{e}": w for e, w in zip(EXPERTS, fit["w_zs"])})
        row.update({f"W_FT_Population_{e}": w for e, w in zip(EXPERTS, fit["w_ft_pop"])})
        row.update({f"Inner_Score_Lambda_{lam:g}": s for lam, s in fit["lambda_scores"].items()})
        mw.append(row)

    backbone = []
    t2 = time.perf_counter()
    if run_simplified:
        over = dict(v["simplified_overrides"])
        for fold in folds:
            if (fold, M_DANN) not in rec.models:
                continue
            dm_full = rec.models[(fold, M_DANN)]
            seed0 = CONFIG["SEED"] if rep is None else rep["seed_base"]
            dm_s = ev.fit_deep_model(rec.X_car, rec.cov_cache, y, groups, rec.train_idx[fold], seed0 + fold,
                                     fixed_hp=(dm_full.target_ratio, dm_full.blend_alpha), overrides=over)
            backbone.append(dict(head, Fold=fold + 1,
                                 Train_Seconds_Full=float(getattr(dm_full.model, "train_seconds_", np.nan)),
                                 Train_Seconds_Simplified=float(getattr(dm_s.model, "train_seconds_", np.nan)),
                                 Params_Full=_n_params(dm_full), Params_Simplified=_n_params(dm_s),
                                 Full_From_Cache=bool(getattr(dm_full.model, "loaded_from_cache_", False)),
                                 Simplified_From_Cache=bool(getattr(dm_s.model, "loaded_from_cache_", False))))
            for (f_, sub) in subjects:
                if f_ != fold or (fold, M_DANN, sub) not in rec.subj:
                    continue
                d = rec.subj[(fold, M_DANN, sub)]
                dp = ev.deep_subject_probas(dm_s, rec.cov_cache, rec.X_car, d["tune_gidx"], d["eval_gidx"], d["y_tune"])
                s_new.append(s_row(head, M_SIMPLE, sub, fold, y[d["eval_gidx"]], dp["p_zs"], dp["p_ft"], d["y_tune"],
                                   dp["p_zs_calib"]))
    t_simple = time.perf_counter() - t2

    timing = pd.DataFrame([dict(head, Frozen_Evaluation_Min=t_frozen / 60.0, Extras_Min=t_extra / 60.0,
                                Simplified_Min=t_simple / 60.0, Subjects=len(subjects),
                                Protocol_C=bool(run_c), Simplified=bool(run_simplified), Budget=bool(run_budget))])
    return {"s_v41": s_v41, "s_new": pd.DataFrame(s_new), "c": pd.DataFrame(c_rows), "budget": pd.DataFrame(b_rows),
            "master_weights": pd.DataFrame(mw), "master_subject_weights": pd.DataFrame(wsub), "gate": pd.DataFrame(gate),
            "backbone": pd.DataFrame(backbone), "hyperparams": hp, "timing": timing}
