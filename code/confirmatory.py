"""
ProjectEEG v4.2 - the confirmatory held-out study (docs/CONFIRMATORY_PLAN.md).

  V  verification: Stage B of BNCI2014_001 recomputed with this code (EEGNet weight cache off) and compared row by
     row with the v4.1 result shipped in reference/v4.1/. Shows that the frozen pipeline reproduces v4.1 on this
     machine before any held-out dataset is evaluated.
  G  held-out evaluation: every included held-out dataset (data/heldout_manifest.json) is evaluated with the Stage B
     protocol in three cross-validation replicates (replicate 1 = Stage B partition and seeds; 2 and 3 = the two C-1
     partitions of v4.1). One unit per dataset and replicate.
  G-stats: the confirmatory analysis exactly as planned, plus the secondary analyses. Tables G_*.csv.

The functions computing numbers live here; report_confirmatory.py only formats them.
"""
import os
import json
from datetime import datetime

import numpy as np
import pandas as pd

from config import CONFIG, PATHS, RUNTIME, PROJECT_ROOT, PRIMARY_MODELS, SCEN_CORE5, SCEN_ALL7
import stats as st
from stages import Unit, deps_b, run_unit, save_table, read_csv_safe, sesoi_reading

REFERENCE_DIR = os.path.join(PROJECT_ROOT, "reference", "v4.1")
VERIFY_DATASET = "BNCI2014_001"
COMPARE_COLS = ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Swapped_BAcc", "Swapped_SameFold_BAcc", "Zero_Shot_AUC", "Fine_Tuned_AUC",
                "Zero_Shot_Brier", "Fine_Tuned_Brier"]


# =============================================================================================
# Units
# =============================================================================================
def _stage_v_unit(ds_name):
    """Stage B evaluation of one development dataset with the EEGNet weight cache off (every network is trained)."""
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    prev = RUNTIME.get("model_cache", True)
    RUNTIME["model_cache"] = False
    try:
        X, y, groups, ch_names, _ = load_dataset(ds_name)
        res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=True)
    finally:
        RUNTIME["model_cache"] = prev
    return {"subject_scores": res["df"]}


def _stage_g_unit(ds_name, rep_index):
    """One cross-validation replicate of one held-out dataset; same calls as Stage B (replicate 1) and C-1 (2, 3)."""
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    rep = CONFIG["HELDOUT"]["replicates"][rep_index]
    X, y, groups, ch_names, _ = load_dataset(ds_name)
    if rep is None:
        res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=True)
    else:
        res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=False,
                                     partition_seed=rep["partition_seed"], seed_base=rep["seed_base"])
    if not res:
        raise RuntimeError(f"{ds_name}: evaluation returned no results")
    out = {}
    for key, name in (("df", "subject_scores"), ("hyperparams_df", "hyperparams"), ("curves_df", "train_curves")):
        df = res.get(key)
        if df is not None and len(df):
            df = df.copy()
            df.insert(1, "Replicate", rep_index + 1)
            out[name] = df
    summ = pd.DataFrame(res["summary_rows"])
    summ.insert(1, "Replicate", rep_index + 1)
    summ["Eval_Minutes"] = res["timing"]["cv_wall_sec"] / 60.0
    out["summary"] = summ
    return out


def units_v(info=None):
    return [Unit("V", VERIFY_DATASET, _stage_v_unit, deps_b() + [_stage_v_unit], (VERIFY_DATASET,), cost=6.0)]


def _manifest_size(e):
    return float(e.get("trials") or 2000) * float(e.get("n_grid_channels") or 21) * float(e.get("samples") or 560) / 1e6


def units_g(manifest):
    out = []
    n_rep = len(CONFIG["HELDOUT"]["replicates"])
    for name in (manifest or {}).get("included", []):
        e = manifest["datasets"][name]
        for r in range(n_rep):
            out.append(Unit("G", f"{name}_rep{r + 1}", _stage_g_unit, deps_b() + [_stage_g_unit], (name, r),
                            cost=7.2 * _manifest_size(e) + 1.0))
    return out


# =============================================================================================
# Stage V
# =============================================================================================
def stage_v_verification(ctx):
    ref_path = os.path.join(REFERENCE_DIR, f"B__{VERIFY_DATASET}__subject_scores.csv")
    ref = read_csv_safe(ref_path)
    rows = []
    for u in units_v():
        out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        rep = out["subject_scores"]
        if len(ref) == 0 or len(rep) == 0:
            rows.append({"Dataset": u.unit, "Status": "not compared (reference or result missing)", "Reference": ref_path})
            continue
        mg = ref.merge(rep, on=["Dataset", "Model", "Subject"], suffixes=("_v41", "_v42"))
        cols = [c for c in COMPARE_COLS if f"{c}_v41" in mg.columns and f"{c}_v42" in mg.columns]
        diffs = np.nanmax(np.abs(np.column_stack([mg[f"{c}_v41"].to_numpy(float) - mg[f"{c}_v42"].to_numpy(float) for c in cols])), axis=1)
        mx = float(np.nanmax(diffs)) if len(diffs) else np.nan
        same_rows = len(mg) == len(ref) == len(rep)
        status = ("identical" if mx == 0.0 else ("equal within 1e-9" if mx < 1e-9 else "DIFFERENT")) if same_rows else "DIFFERENT (rows)"
        rows.append({"Dataset": u.unit, "Rows_v41": int(len(ref)), "Rows_v42": int(len(rep)), "Rows_Compared": int(len(mg)),
                     "Columns": ";".join(cols), "Max_Abs_Diff": mx, "Rows_Different": int((diffs > 1e-9).sum()),
                     "Status": status, "Reference": os.path.relpath(ref_path, PROJECT_ROOT)})
    df = pd.DataFrame(rows)
    save_table(df, "V_verification", ctx)
    return df


def verification_passed(df):
    return df is not None and len(df) > 0 and all(str(s) in ("identical", "equal within 1e-9") for s in df["Status"])


# =============================================================================================
# Stage G: collect the replicate outputs
# =============================================================================================
def stage_g_collect(ctx, manifest):
    subj, summ, hp, cur, failed = [], [], [], [], []
    for u in units_g(manifest):
        print(f"\n [Stage G] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"G / {u.unit}"] = f"{type(e).__name__}: {e}"
            failed.append(u.unit)
            import traceback
            traceback.print_exc()
            continue
        subj.append(out["subject_scores"])
        summ.append(out["summary"])
        for lst, k in ((hp, "hyperparams"), (cur, "train_curves")):
            if k in out and len(out[k]):
                lst.append(out[k])
    cat = (lambda L: pd.concat(L, ignore_index=True) if L else pd.DataFrame())
    df = cat(subj)
    save_table(df, "G_subject_scores_all_replicates", ctx)
    save_table(cat(summ), "G_replicate_summaries", ctx)
    save_table(cat(hp), "G_fold_hyperparameters", ctx)
    save_table(cat(cur), "G_eegnet_training_curves", ctx)
    return df, failed


# =============================================================================================
# Stage G-stats: the confirmatory analysis
# =============================================================================================
def subject_outcomes(df):
    """Replicate-averaged outcomes per dataset, model and subject (the confirmatory unit of analysis)."""
    d = df.copy()
    d["Delta_pp"] = 100.0 * (d["Fine_Tuned_BAcc"] - d["Zero_Shot_BAcc"])
    d["Delta_AUC_pp"] = 100.0 * (d["Fine_Tuned_AUC"] - d["Zero_Shot_AUC"])
    d["Delta_Brier_x100"] = 100.0 * (d["Fine_Tuned_Brier"] - d["Zero_Shot_Brier"])
    d["U_pp"] = 100.0 * (d["Fine_Tuned_BAcc"] - d["Swapped_BAcc"])
    agg = d.groupby(["Dataset", "Model", "Subject"], sort=False).agg(
        N_Replicates=("Replicate", "nunique"), ZS_BAcc=("Zero_Shot_BAcc", "mean"), FT_BAcc=("Fine_Tuned_BAcc", "mean"),
        Delta_pp=("Delta_pp", "mean"), Delta_pp_SD_Replicates=("Delta_pp", "std"), Delta_AUC_pp=("Delta_AUC_pp", "mean"),
        Delta_Brier_x100=("Delta_Brier_x100", "mean"), U_pp=("U_pp", "mean"), Eval_Trials=("Eval_Trials", "first"),
        Calib_Trials=("Calib_Trials", "first")).reset_index()
    agg["ZS_BAcc"] *= 100.0
    agg["FT_BAcc"] *= 100.0
    return agg


def _groups(outc, model, col="Delta_pp", datasets=None):
    sub = outc[outc["Model"] == model]
    names = list(dict.fromkeys(sub["Dataset"])) if datasets is None else [d for d in datasets if d in set(sub["Dataset"])]
    return names, [sub[sub["Dataset"] == n][col].to_numpy(dtype=np.float64) for n in names]


def _re_meta(groups):
    if len(groups) < 2:
        return {}
    means = [float(np.mean(g)) for g in groups]
    ses = [max(float(np.std(g, ddof=1)) / np.sqrt(len(g)), 1e-4) for g in groups]
    m = st.dersimonian_laird_meta(means, ses)
    out = {"RE_Delta_pp": m["pooled"], "RE_HKSJ_CI_Lo": m["hksj_ci_lo"], "RE_HKSJ_CI_Hi": m["hksj_ci_hi"],
           "RE_HKSJ_p_two_sided": m["hksj_p_val"], "RE_Tau2": m["tau2"], "RE_I2_pct": m["I2"]}
    if len(groups) >= 3:
        lo, hi = st.prediction_interval(m["pooled"], m["se_dl"], m["tau2"], len(groups))
        out.update({"RE_PI_Lo": lo, "RE_PI_Hi": hi})
    return out


def dataset_summary(outc, raw):
    rows = []
    d = raw.copy()
    d["Delta_pp"] = 100.0 * (d["Fine_Tuned_BAcc"] - d["Zero_Shot_BAcc"])
    rep_means = d.groupby(["Dataset", "Model", "Replicate"])["Delta_pp"].mean().unstack("Replicate")
    for (ds, model), g in outc.groupby(["Dataset", "Model"], sort=False):
        x = g["Delta_pp"].to_numpy(float)
        rm = rep_means.loc[(ds, model)] if (ds, model) in rep_means.index else pd.Series(dtype=float)
        row = {"Dataset": ds, "Model": model, "N_Subjects": int(len(g)), "ZS_BAcc_Mean": float(g["ZS_BAcc"].mean()),
               "FT_BAcc_Mean": float(g["FT_BAcc"].mean()), "Delta_Mean_pp": float(x.mean()),
               "Delta_SD": float(x.std(ddof=1)) if len(x) > 1 else np.nan,
               "Delta_SE": float(x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else np.nan,
               "Delta_AUC_Mean_pp": float(g["Delta_AUC_pp"].mean()), "Delta_Brier_x100": float(g["Delta_Brier_x100"].mean()),
               "U_Mean_pp": float(g["U_pp"].mean()), "N_Improved": int(np.sum(x > 0)), "N_Declined": int(np.sum(x < 0)),
               "Loss_GT_2pp_Pct": float(np.mean(x < -2.0) * 100.0), "Eval_Trials_Median": float(g["Eval_Trials"].median()),
               "Between_Replicate_SD": float(rm.std(ddof=1)) if len(rm) > 1 else np.nan}
        for r, v in rm.items():
            row[f"Delta_Rep{int(r)}_pp"] = float(v)
        rows.append(row)
    return pd.DataFrame(rows)


def confirmatory_tests(outc):
    """The pre-specified family: fixed sequence over CONFIRMATORY['hypothesis_order'], one-sided sign-flip tests of
    the equal-dataset-weight mean of the replicate-averaged Δ, alpha one-sided 0.025."""
    cfg = CONFIG["CONFIRMATORY"]
    alpha = float(cfg["alpha_one_sided"])
    rows = []
    for i, model in enumerate(cfg["hypothesis_order"]):
        names, groups = _groups(outc, model)
        wm = st.weighted_dataset_mean(groups, weights=cfg["weights"])
        sf = st.signflip_test(groups, weights=cfg["weights"], n_flips=int(cfg["n_flips"]), seed=int(cfg["flip_seed"]) + i)
        rows.append({"Order": i + 1, "Hypothesis": f"H{i + 1}", "Model": model, "K_Datasets": len(groups),
                     "Datasets": ";".join(names), "N_Subjects": int(sum(len(g) for g in groups)),
                     "Estimate_pp": wm["estimate"], "SE_pp": wm["se"], "CI95_Lo": wm["ci_lo"], "CI95_Hi": wm["ci_hi"],
                     "p_one_sided": sf["p_one_sided"], "p_two_sided": sf["p_two_sided"], "n_flips": sf["n_flips"],
                     "flip_seed": sf["seed"], "Alpha_one_sided": alpha,
                     "SESOI_Reading": sesoi_reading(wm["ci_lo"], wm["ci_hi"], float(cfg["sesoi_pp"]))})
    df = pd.DataFrame(rows)
    if len(df):
        df["Decision"] = st.fixed_sequence(df["p_one_sided"].tolist(), alpha)
        # consistency checks: estimate equals the mean of the dataset means; decisions follow the rule
        for _, r in df.iterrows():
            _, groups = _groups(outc, r["Model"])
            if groups:
                assert abs(r["Estimate_pp"] - float(np.mean([g.mean() for g in groups]))) < 1e-9 or cfg["weights"] != "dataset"
        first_fail = next((i for i, dec in enumerate(df["Decision"]) if dec != "rejected"), None)
        if first_fail is not None:
            assert all(dec.startswith("not tested") for dec in df["Decision"].iloc[first_fail + 1:])
    return df


def secondary_analyses(outc, raw):
    cfg = CONFIG["CONFIRMATORY"]
    rows = []
    d1 = raw[raw["Replicate"] == 1].copy()
    d1["Delta_pp"] = 100.0 * (d1["Fine_Tuned_BAcc"] - d1["Zero_Shot_BAcc"])
    for i, model in enumerate(PRIMARY_MODELS):
        names, groups = _groups(outc, model)
        if not groups:
            continue
        row = {"Model": model, "K_Datasets": len(groups), "N_Subjects": int(sum(len(g) for g in groups))}
        sw = st.weighted_dataset_mean(groups, weights="subject")
        sfs = st.signflip_test(groups, weights="subject", n_flips=int(cfg["n_flips"]), seed=int(cfg["flip_seed"]) + 100 + i)
        row.update({"SubjW_Estimate_pp": sw["estimate"], "SubjW_CI_Lo": sw["ci_lo"], "SubjW_CI_Hi": sw["ci_hi"],
                    "SubjW_p_one_sided": sfs["p_one_sided"]})
        row.update(_re_meta(groups))
        # replicate 1 only (the exact Stage B protocol)
        g1 = [d1[(d1["Model"] == model) & (d1["Dataset"] == n)]["Delta_pp"].to_numpy(float) for n in names]
        g1 = [g for g in g1 if len(g)]
        if g1:
            w1 = st.weighted_dataset_mean(g1, weights="dataset")
            s1 = st.signflip_test(g1, weights="dataset", n_flips=int(cfg["n_flips"]), seed=int(cfg["flip_seed"]) + 200 + i)
            row.update({"Rep1_Estimate_pp": w1["estimate"], "Rep1_CI_Lo": w1["ci_lo"], "Rep1_CI_Hi": w1["ci_hi"],
                        "Rep1_p_one_sided": s1["p_one_sided"]})
        # threshold-free and probabilistic metrics, subject-specificity control
        for col, tag in (("Delta_AUC_pp", "AUC"), ("Delta_Brier_x100", "Brier"), ("U_pp", "U")):
            _, gg = _groups(outc, model, col)
            w = st.weighted_dataset_mean(gg, weights="dataset")
            alt = st.signflip_test(gg, weights="dataset", n_flips=int(cfg["n_flips"]), seed=int(cfg["flip_seed"]) + 300 + 10 * i + len(tag))
            row.update({f"{tag}_Estimate": w["estimate"], f"{tag}_CI_Lo": w["ci_lo"], f"{tag}_CI_Hi": w["ci_hi"],
                        f"{tag}_p_two_sided": alt["p_two_sided"]})
        allx = np.concatenate(groups)
        row.update({"Loss_GT_2pp_Pct": float(np.mean(allx < -2.0) * 100.0), "Gain_GT_2pp_Pct": float(np.mean(allx > 2.0) * 100.0)})
        rows.append(row)
    return pd.DataFrame(rows)


def development_comparison(conf, sec):
    """Held-out estimates next to the v4.1 development estimates (B-1, reference/v4.1/B1_meta_analysis.csv)."""
    b1 = read_csv_safe(os.path.join(REFERENCE_DIR, "B1_meta_analysis.csv"))
    rows = []
    for _, r in conf.iterrows():
        row = {"Model": r["Model"], "HeldOut_Estimate_pp": r["Estimate_pp"], "HeldOut_CI_Lo": r["CI95_Lo"], "HeldOut_CI_Hi": r["CI95_Hi"]}
        s = sec[sec["Model"] == r["Model"]]
        if len(s) and "RE_Delta_pp" in s.columns:
            row.update({"HeldOut_RE_pp": float(s["RE_Delta_pp"].iloc[0]), "HeldOut_RE_CI_Lo": float(s["RE_HKSJ_CI_Lo"].iloc[0]),
                        "HeldOut_RE_CI_Hi": float(s["RE_HKSJ_CI_Hi"].iloc[0])})
        for scen, tag in ((SCEN_CORE5, "Dev_Core5"), (SCEN_ALL7, "Dev_All7")):
            b = b1[(b1["Scenario"] == scen) & (b1["Model"] == r["Model"])] if len(b1) else b1
            if len(b):
                b = b.iloc[0]
                row.update({f"{tag}_pp": float(b["Meta_Delta_pp"]), f"{tag}_CI_Lo": float(b["HKSJ_CI_Lo"]),
                            f"{tag}_CI_Hi": float(b["HKSJ_CI_Hi"]), f"{tag}_PI_Lo": float(b.get("PI_Lo", np.nan)),
                            f"{tag}_PI_Hi": float(b.get("PI_Hi", np.nan))})
        if "Dev_Core5_pp" in row:
            row["HeldOut_Minus_Dev_Core5_pp"] = row["HeldOut_Estimate_pp"] - row["Dev_Core5_pp"]
            pl, ph = row.get("Dev_Core5_PI_Lo", np.nan), row.get("Dev_Core5_PI_Hi", np.nan)
            row["HeldOut_Within_Dev_Core5_PI"] = bool(pl <= row["HeldOut_Estimate_pp"] <= ph) if np.isfinite(pl) and np.isfinite(ph) else None
        rows.append(row)
    return pd.DataFrame(rows)


def combined_meta(ds_sum):
    """Descriptive: the 7 development datasets (v4.1) and the held-out datasets in one DL + HKSJ meta-analysis."""
    dev = read_csv_safe(os.path.join(REFERENCE_DIR, "B_master_summary.csv"))
    rows = []
    for model in PRIMARY_MODELS:
        eff, ses, names = [], [], []
        for src, df in (("dev", dev), ("held-out", ds_sum)):
            if len(df) == 0:
                continue
            for _, r in df[df["Model"] == model].iterrows():
                n = max(int(r["N_Subjects"]), 1)
                eff.append(float(r["Delta_Mean_pp"]))
                ses.append(max(float(r["Delta_SD"]) / np.sqrt(n), 1e-4))
                names.append(f"{r['Dataset']} ({src})")
        if len(eff) >= 2:
            m = st.dersimonian_laird_meta(eff, ses)
            row = {"Model": model, "k_Datasets": len(eff), "Datasets": ";".join(names), "Pooled_pp": m["pooled"],
                   "HKSJ_CI_Lo": m["hksj_ci_lo"], "HKSJ_CI_Hi": m["hksj_ci_hi"], "HKSJ_p": m["hksj_p_val"], "Tau2": m["tau2"], "I2_pct": m["I2"]}
            if len(eff) >= 3:
                row["PI_Lo"], row["PI_Hi"] = st.prediction_interval(m["pooled"], m["se_dl"], m["tau2"], len(eff))
            rows.append(row)
    return pd.DataFrame(rows)


def stage_g_stats(ctx, manifest, raw=None):
    raw = raw if raw is not None else read_csv_safe(os.path.join(PATHS["tables"], "G_subject_scores_all_replicates.csv"))
    if not (manifest or {}).get("included"):
        save_table(pd.DataFrame([{"Status": "K = 0: no held-out dataset met the eligibility rules, so no test was done "
                                            "(plan section 7)"}]), "G_confirmatory_tests", ctx)
        return {"complete": False}
    if raw is None or len(raw) == 0:
        save_table(pd.DataFrame([{"Status": "no evaluation results yet (Stage G did not finish)"}]), "G_confirmatory_tests", ctx)
        return {}
    n_rep = len(CONFIG["HELDOUT"]["replicates"])
    included = list((manifest or {}).get("included", []))
    complete = (set(raw["Dataset"]) == set(included) and
                all(raw[raw["Dataset"] == ds]["Replicate"].nunique() == n_rep for ds in included))
    outc = subject_outcomes(raw)
    save_table(outc, "G_subject_outcomes", ctx)
    ds_sum = dataset_summary(outc, raw)
    save_table(ds_sum, "G_dataset_summary", ctx)
    if not complete:
        print(" [G] not every included dataset has all replicates: the confirmatory tests are NOT computed")
        save_table(pd.DataFrame([{"Status": "incomplete: not every included dataset has all replicates; the planned "
                                            "analysis was not run"}]), "G_confirmatory_tests", ctx)
        return {"complete": False}
    conf = confirmatory_tests(outc)
    save_table(conf, "G_confirmatory_tests", ctx)
    sec = secondary_analyses(outc, raw)
    save_table(sec, "G_secondary_analyses", ctx)
    comp = development_comparison(conf, sec)
    save_table(comp, "G_development_comparison", ctx)
    comb = combined_meta(ds_sum)
    save_table(comb, "G_combined_development_heldout", ctx)
    return {"complete": True, "conf": conf, "sec": sec, "comp": comp, "comb": comb, "ds_sum": ds_sum}


# =============================================================================================
# Lock: the evaluation is done once, on one manifest
# =============================================================================================
def lock_path():
    return os.path.join(PATHS["logs"], "confirmatory_lock.json")


def check_or_write_lock(manifest, plan_hash_value):
    """First evaluation: writes the lock (manifest hash, plan hash, time). Later runs (resume after an interruption)
    must have the same manifest and plan; otherwise the evaluation is refused."""
    p = lock_path()
    cur = {"manifest_hash": manifest.get("manifest_hash"), "plan_hash": plan_hash_value}
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            lock = json.load(fh)
        if lock.get("manifest_hash") != cur["manifest_hash"] or lock.get("plan_hash") != cur["plan_hash"]:
            return False, lock
        return True, lock
    lock = {**cur, "started": datetime.now().isoformat(timespec="seconds"), "included": manifest.get("included", [])}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2)
    return True, lock
