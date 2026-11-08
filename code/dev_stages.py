"""
ProjectEEG v4.3 - stages of the development study (docs/DEVELOPMENT_PLAN.md).

  O    data checks and audits (order_audit.py): files, SHA-256 of the former held-out files, Forenzo2023 events,
       trial order -> data/v43_pools.json (fixed once); tables H_files, H_pools, H_order_audit, H_forenzo_audit
  V    verification: v4.1 Stage B of BNCI2014_001 recomputed with the weight cache off (confirmatory.py, as in v4.2)
  H    evaluation units, one per dataset and replicate (dev_evaluation.dev_unit); tables H_S_*, H_C_*, H_budget_*, ...
  H-R  reproduction check: the rows of the five v4.1 models against reference/v4.1 (Stage B, C-1) and reference/v4.2
  H-C  (v4.3.1) every row of the v4.3.0 run (reference/v4.3.0) against this run: identical, plus the rows v4.3.0 lost
  H-S  analyses (plan section 4) and the decisions D1-D4 (plan section 5); tables H_contrasts, H_decisions, ...

The functions computing numbers live here; dev_report.py only formats them.
"""
import os
import inspect

import numpy as np
import pandas as pd

from config import (CONFIG, PATHS, PROJECT_ROOT, M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3, M_MASTER, M_SIMPLE,
                    M_FBCSP_GATED, M_TS_GATED, PRIMARY_MODELS)
import stats as st
from stages import Unit, deps_b, run_unit, save_table, read_csv_safe, load_table, _vol

REF_V41 = os.path.join(PROJECT_ROOT, "reference", "v4.1")
REF_V42 = os.path.join(PROJECT_ROOT, "reference", "v4.2")
COMPARE_COLS = ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Swapped_BAcc", "Swapped_SameFold_BAcc", "Zero_Shot_AUC",
                "Fine_Tuned_AUC", "Zero_Shot_Brier", "Fine_Tuned_Brier"]
S_MODELS = PRIMARY_MODELS + [M_MASTER, M_SIMPLE, M_FBCSP_GATED, M_TS_GATED]
C_MODELS = [M_FBCSP, M_TS, M_DANN, M_MASTER]
UNIT_TABLES = ["s_v41", "s_new", "c", "budget", "master_weights", "master_subject_weights", "gate", "backbone",
               "hyperparams", "timing"]
TABLE_NAMES = {"s_v41": "H_S_v41_rows", "s_new": "H_S_new_rows", "c": "H_C_subject_scores",
               "budget": "H_budget_subject_scores", "master_weights": "H_master_weights",
               "master_subject_weights": "H_master_subject_weights", "gate": "H_gate_decisions",
               "backbone": "H_backbone_folds", "hyperparams": "H_fold_hyperparameters", "timing": "H_unit_timing"}


# =============================================================================================
# Units
# =============================================================================================
def deps_h():
    import dev_evaluation
    import online_alignment
    import ensemble
    import evaluation as ev
    out = deps_b() + [ev.full_adaptation_proba, ev.target_ea, ev._auc, ev._selector_from_scores]
    for mod in (dev_evaluation, online_alignment, ensemble):
        for _, obj in sorted(vars(mod).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == mod.__name__:
                out.append(obj)
    return out


def unit_plan(pools):
    """[(dataset, replicate index, pool, protocol C, simplified network, budget)] in a fixed order."""
    v = CONFIG["V43"]
    simp, bud = v["simplified_scope"], v["budget"]
    plan = []
    for pool, names, n_rep in (("a", pools["pool_a"], len(v["replicates"])), ("b", pools["pool_b"], int(v["replicates_pool_b"]))):
        for ds in names:
            run_c = ds in pools.get("cttea_set", []) or ds in pools.get("cttea_descriptive", [])
            for r in range(n_rep):
                rs = pool == simp["pool"] and (r + 1) in simp["replicates"]
                rb = pool == bud["pool"] and (r + 1) in bud["replicates"]
                plan.append((ds, r, pool, bool(run_c), bool(rs), bool(rb)))
    return plan


def unit_name(ds, r, pool, run_c):
    return f"{ds}_rep{r + 1}_pool{pool}{'_C' if run_c else ''}"


def units_h(pools, info=None):
    from dev_evaluation import dev_unit
    deps = deps_h()
    out = []
    for ds, r, pool, run_c, rs, rb in unit_plan(pools):
        cost = _vol(info, ds) * (7.2 + (3.6 if rs else 0.0) + (2.0 if run_c else 0.0)) + 1.0
        after = [("H", unit_name(ds, 0, pool, run_c))] if r > 0 else []
        out.append(Unit("H", unit_name(ds, r, pool, run_c), dev_unit, deps, (ds, r, pool, run_c, rs, rb), after=after,
                        cost=cost))
    return out


def size_info(datasets):
    """{dataset: (trials, channels, samples)} from the checkpoint headers (unit ordering and timing only)."""
    from data_io import inventory_row
    out = {}
    for ds in datasets:
        try:
            r = inventory_row(ds)
            if r.get("Status") == "ok":
                out[ds] = (r["Trials"], r["Channels"], r["Samples"])
        except Exception:
            pass
    return out


def stage_h_collect(ctx, pools):
    parts = {k: [] for k in UNIT_TABLES}
    failed = []
    for u in units_h(pools):
        print(f"\n [Stage H] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"H / {u.unit}"] = f"{type(e).__name__}: {e}"
            failed.append(u.unit)
            import traceback
            traceback.print_exc()
            continue
        for k in UNIT_TABLES:
            df = out.get(k)
            if df is not None and len(df):
                parts[k].append(df)
    tables = {}
    for k in UNIT_TABLES:
        df = pd.concat(parts[k], ignore_index=True) if parts[k] else pd.DataFrame()
        save_table(df, TABLE_NAMES[k], ctx)
        tables[k] = df
    s_long = s_long_table(tables["s_v41"], tables["s_new"])
    save_table(s_long, "H_S_subject_scores", ctx)
    return tables, failed


def s_long_table(s_v41, s_new):
    """All protocol S rows (the five v4.1 models and the v4.3 models) with the common columns."""
    cols = ["Dataset", "Pool", "Replicate", "Model", "Subject", "Fold", "Calib_Trials", "Eval_Trials", "Zero_Shot_BAcc",
            "Fine_Tuned_BAcc", "Zero_Shot_AUC", "Fine_Tuned_AUC", "Zero_Shot_Brier", "Fine_Tuned_Brier", "ZS_Calib_BAcc"]
    parts = [d[[c for c in cols if c in d.columns]] for d in (s_v41, s_new) if d is not None and len(d)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)


# =============================================================================================
# Reproduction check (plan 3.1)
# =============================================================================================
def _references():
    out = []
    b = read_csv_safe(os.path.join(REF_V41, "B_subject_scores_all.csv"))
    if len(b):
        b = b.copy()
        b["Replicate"] = 1
        out.append(("v4.1 Stage B", b))
    c1 = read_csv_safe(os.path.join(REF_V41, "C1_repeated_cv_subject_scores.csv"))
    if len(c1):
        c1 = c1.copy()
        c1["Replicate"] = c1["Replicate"].astype(int) + 1     # C-1 replicate 1 = partition 101 = v4.3 replicate 2
        out.append(("v4.1 C-1", c1))
    g = read_csv_safe(os.path.join(REF_V42, "G_subject_scores_all_replicates.csv"))
    if len(g):
        out.append(("v4.2 Stage G", g.copy()))
    return out


def reproduction_check(ctx, s_v41):
    rows = []
    if s_v41 is None or len(s_v41) == 0:
        df = pd.DataFrame([{"Status": "no protocol S rows"}])
        save_table(df, "H_reproduction_check", ctx)
        return df
    ours = s_v41.copy()
    covered = set()
    key = ["Dataset", "Replicate", "Model", "Subject"]
    for src, ref in _references():
        for (ds, rep), r_df in ref.groupby(["Dataset", "Replicate"]):
            o_df = ours[(ours["Dataset"] == ds) & (ours["Replicate"] == rep)]
            if len(o_df) == 0:
                continue
            covered.add((ds, int(rep)))
            mg = r_df.merge(o_df, on=key, suffixes=("_ref", "_v43"))
            cols = [c for c in COMPARE_COLS if f"{c}_ref" in mg.columns and f"{c}_v43" in mg.columns]
            if len(mg) and cols:
                diffs = np.nanmax(np.abs(np.column_stack([mg[f"{c}_ref"].to_numpy(float) - mg[f"{c}_v43"].to_numpy(float)
                                                          for c in cols])), axis=1)
                mx = float(np.nanmax(diffs))
                n_diff = int((diffs > 1e-9).sum())
            else:
                mx, n_diff = np.nan, 0
            same_rows = len(mg) == len(r_df) == len(o_df)
            status = (("identical" if mx == 0.0 else ("equal within 1e-9" if mx < 1e-9 else "DIFFERENT"))
                      if same_rows else "DIFFERENT (rows)")
            rows.append({"Source": src, "Dataset": ds, "Replicate": int(rep), "Rows_Reference": int(len(r_df)),
                         "Rows_v43": int(len(o_df)), "Rows_Compared": int(len(mg)), "Max_Abs_Diff": mx,
                         "Rows_Different": n_diff, "Status": status})
    for (ds, rep), o_df in ours.groupby(["Dataset", "Replicate"]):
        if (ds, int(rep)) not in covered:
            rows.append({"Source": "none", "Dataset": ds, "Replicate": int(rep), "Rows_Reference": 0,
                         "Rows_v43": int(len(o_df)), "Rows_Compared": 0, "Max_Abs_Diff": np.nan, "Rows_Different": 0,
                         "Status": "no reference (computed for the first time)"})
    df = pd.DataFrame(rows).sort_values(["Dataset", "Replicate", "Source"]).reset_index(drop=True)
    save_table(df, "H_reproduction_check", ctx)
    return df


def reproduction_ok(df):
    if df is None or len(df) == 0 or "Status" not in df.columns:
        return False
    compared = df[df["Source"] != "none"]
    return len(compared) > 0 and all(s in ("identical", "equal within 1e-9") for s in compared["Status"])


# =============================================================================================
# v4.3.1: comparison with the v4.3.0 run as it was made (reference/v4.3.0)
# =============================================================================================
REF_V430 = os.path.join(PROJECT_ROOT, "reference", "v4.3.0")
V430_TABLES = [  # (table in this run, file in reference/v4.3.0, key columns, value columns)
    ("H_S_v41_rows", "H_S_v41_rows", ["Dataset", "Replicate", "Model", "Subject"], COMPARE_COLS),
    ("H_S_new_rows", "H_S_new_rows", ["Dataset", "Replicate", "Model", "Subject"],
     ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Zero_Shot_AUC", "Fine_Tuned_AUC", "Zero_Shot_Brier", "Fine_Tuned_Brier"]),
    ("H_C_subject_scores", "H_C_subject_scores", ["Dataset", "Replicate", "Model", "Subject"],
     ["Included", "Reference_Drift"] + [f"{m}_{a}" for m in ("BAcc", "Brier") for a in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA")]),
    ("H_budget_subject_scores", "H_budget_subject_scores", ["Dataset", "Replicate", "Model", "Subject", "Budget"],
     ["Included", "Zero_Shot_BAcc", "Fine_Tuned_BAcc"]),
    ("H_master_weights", "H_master_weights", ["Dataset", "Replicate", "Fold"],
     [f"W_{k}_{e}" for k in ("ZS", "FT_Population") for e in ("FBCSP", "TS-LDA", "EEGNet-DANN")]
     + ["Lambda", "Fallback_Equal_Weights"] + [f"Inner_Score_Lambda_{v}" for v in ("0", "0.25", "0.5", "1")]),
    ("H_gate_decisions", "H_gate_decisions", ["Dataset", "Replicate", "Model", "Subject"],
     ["LOO_FT_Calib_BAcc", "ZS_Calib_BAcc", "Uses_FT"]),
]


def _read_exact(path):
    """read_csv with exact float parsing (the default parser can be off by one ulp), so a value written by to_csv
    compares exactly with the value it was written from."""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return pd.DataFrame()
    return pd.read_csv(path, float_precision="round_trip")


def compare_with_v430(ctx, smoke=False):
    """Every row of the v4.3.0 run must be identical in v4.3.1; rows that only v4.3.1 has are listed (expected: the
    Dreyer2023 folds of replicates 2 and 3 that v4.3.0 lost to the probability error). One row per table, dataset,
    replicate and model (or fold table)."""
    rows = []
    for name, ref_name, keys, vals in V430_TABLES:
        if smoke:
            rows.append({"Table": name, "Status": "not compared (smoke test)"})
            continue
        ref = _read_exact(os.path.join(REF_V430, f"{ref_name}.csv"))
        now = _read_exact(os.path.join(PATHS["tables"], f"{name}.csv"))
        if len(ref) == 0 or len(now) == 0:
            rows.append({"Table": name, "Status": "not compared (table missing)"})
            continue
        cols = [c for c in vals if c in ref.columns and c in now.columns]
        grp = ["Dataset", "Replicate"] + (["Model"] if "Model" in keys else [])
        mg = ref[keys + cols].merge(now[keys + cols], on=keys, how="outer", suffixes=("_v430", "_v431"), indicator=True)
        for g, x in mg.groupby(grp, sort=True, dropna=False):   # excluded budget rows have no Model / Budget
            both = x[x["_merge"] == "both"]
            if len(both) and cols:
                d = np.column_stack([both[f"{c}_v430"].to_numpy(float) - both[f"{c}_v431"].to_numpy(float) for c in cols])
                d = np.where(np.isnan(both[[f"{c}_v430" for c in cols]].to_numpy(float))
                             & np.isnan(both[[f"{c}_v431" for c in cols]].to_numpy(float)), 0.0, d)
                mx = float(np.nanmax(np.abs(d))) if np.isfinite(d).any() else 0.0
                if np.isnan(d).any():
                    mx = float("inf")
            else:
                mx = 0.0
            only_new = int((x["_merge"] == "right_only").sum())
            only_old = int((x["_merge"] == "left_only").sum())
            if only_old:
                status = "ROWS MISSING in v4.3.1"
            elif mx > 0.0:
                status = "DIFFERENT"
            else:
                status = "identical" + (f", plus {only_new} new row(s)" if only_new else "")
            row = {"Table": name, "Dataset": g[0], "Replicate": int(g[1]), "Model": g[2] if len(g) > 2 and isinstance(g[2], str) else "",
                   "Rows_v430": int(len(both) + only_old), "Rows_v431": int(len(both) + only_new), "Rows_Compared": int(len(both)),
                   "New_Rows_v431": only_new, "Missing_Rows_v431": only_old, "Max_Abs_Diff": mx, "Status": status}
            rows.append(row)
    df = pd.DataFrame(rows)
    save_table(df, "H_v430_comparison", ctx)
    return df


def v430_decisions():
    return read_csv_safe(os.path.join(REF_V430, "H_decisions.csv"))


# =============================================================================================
# Statistics helpers
# =============================================================================================
def _re_meta(groups):
    """DerSimonian-Laird + modified HKSJ and the prediction interval (as v4.2 confirmatory._re_meta)."""
    if len(groups) < 2:
        return {}
    means = [float(np.mean(g)) for g in groups]
    ses = [max(float(np.std(g, ddof=1)) / np.sqrt(len(g)), 1e-4) if len(g) > 1 else 1e-4 for g in groups]
    m = st.dersimonian_laird_meta(means, ses)
    out = {"RE_pp": m["pooled"], "RE_HKSJ_CI_Lo": m["hksj_ci_lo"], "RE_HKSJ_CI_Hi": m["hksj_ci_hi"],
           "RE_HKSJ_p_two_sided": m["hksj_p_val"], "RE_Tau2": m["tau2"], "RE_I2_pct": m["I2"]}
    if len(groups) >= 3:
        lo, hi = st.prediction_interval(m["pooled"], m["se_dl"], m["tau2"], len(groups))
        out.update({"RE_PI_Lo": lo, "RE_PI_Hi": hi})
    return out


def summarize_values(values_by_dataset, seed_offset=0):
    """Estimate (mean of dataset means) with 95% CI, two-sided sign-flip p, random effects, and subject shares."""
    sc = CONFIG["V43"]["stats"]
    names = [d for d, v in values_by_dataset.items() if len(v)]
    arrays = [np.asarray(values_by_dataset[d], dtype=np.float64) for d in names]
    if not arrays:
        return {"K": 0, "N": 0}
    wm = st.weighted_dataset_mean(arrays, "dataset")
    sf = st.signflip_test(arrays, "dataset", n_flips=int(sc["n_flips"]), seed=int(sc["flip_seed"]) + int(seed_offset))
    allv = np.concatenate(arrays)
    thr = float(sc["loss_threshold_pp"])
    out = {"K": int(len(arrays)), "N": int(len(allv)), "Datasets": ";".join(names), "Estimate_pp": wm["estimate"],
           "CI_Lo": wm["ci_lo"], "CI_Hi": wm["ci_hi"], "SE": wm["se"], "p_two_sided": sf["p_two_sided"],
           "Share_Gain_GT_2pp": float(np.mean(allv > thr)), "Share_Loss_GT_2pp": float(np.mean(allv < -thr)),
           "N_Gain_GT_2pp": int(np.sum(allv > thr)), "N_Loss_GT_2pp": int(np.sum(allv < -thr))}
    out.update(_re_meta(arrays))
    return out


def _by_dataset(df, col, datasets=None):
    names = list(dict.fromkeys(df["Dataset"])) if datasets is None else [d for d in datasets if d in set(df["Dataset"])]
    return {d: df.loc[df["Dataset"] == d, col].to_numpy(float) for d in names}


def subject_means(df, cols, by=("Pool", "Dataset", "Model", "Subject")):
    """Replicate-averaged subject values (the unit of analysis)."""
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=list(by) + list(cols) + ["N_Replicates"])
    g = df.groupby(list(by), sort=False)
    out = g[list(cols)].mean().reset_index()
    out["N_Replicates"] = g["Replicate"].nunique().to_numpy()
    return out


# =============================================================================================
# Analyses (plan section 4)
# =============================================================================================
def _seed_offset(*parts):
    """Stable seed offset of one contrast (independent of which other contrasts are computed)."""
    import hashlib
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:6], 16) % 100000


def _contrast_row(pool, code, model, label, vals, extra=None, seed_offset=None):
    row = {"Pool": pool, "Contrast": code, "Model": model, "Quantity": label}
    row.update(summarize_values(vals, _seed_offset(pool, code, model, label)))
    if extra:
        row.update(extra)
    return row


def analyses(ctx, s_long, c_df, b_df, pools, pool_sets=None, c_sets=None, prefix="H"):
    """Plan section 4 (v4.3). v4.4 calls it with its own pools (pool_sets / c_sets: ((pool code, datasets), ...)) and
    table prefix; with the defaults it is the v4.3 analysis unchanged."""
    sc = CONFIG["V43"]["stats"]
    margin = float(sc["ni_margin_pp"])
    contrasts, per_ds, absolute = [], [], []
    if pool_sets is None:
        pool_sets = (("a", pools["pool_a"]), ("b", pools["pool_b"]))
    if c_sets is None:
        c_sets = (("a", pools.get("cttea_set", [])), ("b", pools.get("cttea_descriptive", [])))

    # ---- protocol S --------------------------------------------------------------------------------------------
    s = s_long.copy()
    if len(s):
        s["Delta_pp"] = 100.0 * (s["Fine_Tuned_BAcc"] - s["Zero_Shot_BAcc"])
        s["ZS_pct"] = 100.0 * s["Zero_Shot_BAcc"]
        s["FT_pct"] = 100.0 * s["Fine_Tuned_BAcc"]
    subj_s = subject_means(s, ["ZS_pct", "FT_pct", "Delta_pp"])
    save_table(subj_s, f"{prefix}_S_subject_outcomes", ctx)
    for pool, dsets in pool_sets:
        sp = subj_s[subj_s["Pool"] == pool]
        for model in S_MODELS:
            sm = sp[sp["Model"] == model]
            if len(sm) == 0:
                continue
            contrasts.append(_contrast_row(pool, "S1", model, "FT - ZS (pp)", _by_dataset(sm, "Delta_pp", dsets)))
            for col, lab in (("ZS_pct", "ZS accuracy (%)"), ("FT_pct", "FT accuracy (%)")):
                vals = _by_dataset(sm, col, dsets)
                wm = st.weighted_dataset_mean([v for v in vals.values() if len(v)], "dataset")
                absolute.append({"Pool": pool, "Model": model, "Quantity": lab, "K": wm["k"], "N": wm["n"],
                                 "Mean_of_Dataset_Means": wm["estimate"], "CI_Lo": wm["ci_lo"], "CI_Hi": wm["ci_hi"]})
            for d in dsets:
                x = sm[sm["Dataset"] == d]
                if len(x):
                    per_ds.append({"Pool": pool, "Contrast": "S1", "Model": model, "Dataset": d, "N": int(len(x)),
                                   "ZS_pct": float(x["ZS_pct"].mean()), "FT_pct": float(x["FT_pct"].mean()),
                                   "Mean_pp": float(x["Delta_pp"].mean()),
                                   "SD_pp": float(x["Delta_pp"].std(ddof=1)) if len(x) > 1 else np.nan,
                                   "Share_Loss_GT_2pp": float(np.mean(x["Delta_pp"] < -float(sc["loss_threshold_pp"])))})
        # S2: master FT - each single model FT (subjects present in both)
        mst = sp[sp["Model"] == M_MASTER][["Dataset", "Subject", "FT_pct"]]
        for model in (M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3):
            ot = sp[sp["Model"] == model][["Dataset", "Subject", "FT_pct"]]
            mg = mst.merge(ot, on=["Dataset", "Subject"], suffixes=("_m", "_o"))
            if len(mg):
                mg["D"] = mg["FT_pct_m"] - mg["FT_pct_o"]
                contrasts.append(_contrast_row(pool, "S2", f"{M_MASTER} vs {model}", "FT master - FT model (pp)",
                                               _by_dataset(mg, "D", dsets)))
        # S3: simplified - full EEGNet-DANN, replicate 1 only
        s1 = s[(s["Pool"] == pool) & (s["Replicate"] == 1)] if len(s) else s
        if len(s1):
            full = s1[s1["Model"] == M_DANN][["Dataset", "Subject", "ZS_pct", "FT_pct"]]
            simp = s1[s1["Model"] == M_SIMPLE][["Dataset", "Subject", "ZS_pct", "FT_pct"]]
            mg = simp.merge(full, on=["Dataset", "Subject"], suffixes=("_s", "_f"))
            if len(mg):
                for arm in ("ZS", "FT"):
                    mg[f"D_{arm}"] = mg[f"{arm}_pct_s"] - mg[f"{arm}_pct_f"]
                    row = _contrast_row(pool, "S3", f"{M_SIMPLE} vs {M_DANN}", f"{arm}: simplified - full (pp)",
                                        _by_dataset(mg, f"D_{arm}", dsets))
                    row["NI_Margin_pp"] = -margin
                    row["NI_Holds"] = bool(np.isfinite(row.get("CI_Lo", np.nan)) and row["CI_Lo"] > -margin)
                    contrasts.append(row)
        # S4: gated FT - FT and the loss shares
        for base, gated in ((M_FBCSP, M_FBCSP_GATED), (M_TS, M_TS_GATED)):
            b_ = sp[sp["Model"] == base][["Dataset", "Subject", "FT_pct", "Delta_pp"]]
            g_ = sp[sp["Model"] == gated][["Dataset", "Subject", "FT_pct", "Delta_pp"]]
            mg = g_.merge(b_, on=["Dataset", "Subject"], suffixes=("_g", "_b"))
            if len(mg):
                mg["D"] = mg["FT_pct_g"] - mg["FT_pct_b"]
                thr = float(sc["loss_threshold_pp"])
                row = _contrast_row(pool, "S4", f"{gated} vs {base}", "FT gated - FT (pp)", _by_dataset(mg, "D", dsets))
                row["Loss_Share_Without_Gate"] = float(np.mean(mg["Delta_pp_b"] < -thr))
                row["Loss_Share_With_Gate"] = float(np.mean(mg["Delta_pp_g"] < -thr))
                row["Gate_Lowers_Loss_Share"] = bool(row["Loss_Share_With_Gate"] < row["Loss_Share_Without_Gate"])
                contrasts.append(row)

    # ---- calibration budget (S5) -------------------------------------------------------------------------------
    if b_df is not None and len(b_df) and "Included" in b_df.columns:
        bb = b_df[b_df["Included"] == True].copy()  # noqa: E712
        if len(bb):
            bb["Delta_pp"] = 100.0 * (bb["Fine_Tuned_BAcc"] - bb["Zero_Shot_BAcc"])
            bb["ZS_pct"] = 100.0 * bb["Zero_Shot_BAcc"]
            bb["FT_pct"] = 100.0 * bb["Fine_Tuned_BAcc"]
            subj_b = subject_means(bb, ["ZS_pct", "FT_pct", "Delta_pp"], by=("Pool", "Dataset", "Model", "Budget", "Subject"))
            save_table(subj_b, f"{prefix}_budget_subject_outcomes", ctx)
            for (pool, model, budget), g in subj_b.groupby(["Pool", "Model", "Budget"], sort=False):
                row = _contrast_row(pool, "S5", model, f"FT - ZS (pp) at {int(budget)} calibration trials",
                                    _by_dataset(g, "Delta_pp"), extra={"Budget": int(budget)})
                row["ZS_pct"] = float(np.mean([g[g["Dataset"] == d]["ZS_pct"].mean() for d in g["Dataset"].unique()]))
                row["FT_pct"] = float(np.mean([g[g["Dataset"] == d]["FT_pct"].mean() for d in g["Dataset"].unique()]))
                contrasts.append(row)

    # ---- protocol C --------------------------------------------------------------------------------------------
    if c_df is not None and len(c_df) and "Included" in c_df.columns:
        cc = c_df[(c_df["Included"] == True) & c_df["BAcc_ZS_Static"].notna()].copy()  # noqa: E712
        for arm in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA"):
            cc[f"{arm}_pct"] = 100.0 * cc[f"BAcc_{arm}"]
        subj_c = subject_means(cc, [f"{a}_pct" for a in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA")])
        defs = [("C1", "FT static - ZS static (pp)", "FT_Static", "ZS_Static"),
                ("C2", "ZS CausalTTEA - ZS static (pp)", "ZS_CTTEA", "ZS_Static"),
                ("C3", "FT CausalTTEA - ZS CausalTTEA (pp)", "FT_CTTEA", "ZS_CTTEA"),
                ("C4", "ZS CausalTTEA - FT static (pp)", "ZS_CTTEA", "FT_Static"),
                ("C5", "FT CausalTTEA - FT static (pp)", "FT_CTTEA", "FT_Static")]
        for code, _, a, b in defs:
            subj_c[code] = subj_c[f"{a}_pct"] - subj_c[f"{b}_pct"]
        save_table(subj_c, f"{prefix}_C_subject_outcomes", ctx)
        for pool, sets in c_sets:
            cp = subj_c[subj_c["Pool"] == pool]
            for model in C_MODELS:
                cm = cp[cp["Model"] == model]
                if len(cm) == 0:
                    continue
                for code, lab, _, _ in defs:
                    row = _contrast_row(pool, code, model, lab, _by_dataset(cm, code, sets))
                    if code == "C4":
                        row["NI_Margin_pp"] = -margin
                        row["NI_Holds"] = bool(np.isfinite(row.get("CI_Lo", np.nan)) and row["CI_Lo"] > -margin)
                    contrasts.append(row)
                    for d in sets:
                        x = cm[cm["Dataset"] == d]
                        if len(x):
                            per_ds.append({"Pool": pool, "Contrast": code, "Model": model, "Dataset": d, "N": int(len(x)),
                                           "Mean_pp": float(x[code].mean()),
                                           "SD_pp": float(x[code].std(ddof=1)) if len(x) > 1 else np.nan,
                                           "Share_Loss_GT_2pp": float(np.mean(x[code] < -float(sc["loss_threshold_pp"]))),
                                           "Share_Gain_GT_2pp": float(np.mean(x[code] > float(sc["loss_threshold_pp"])))})
            for model in C_MODELS:
                cm = cp[cp["Model"] == model]
                for arm in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA"):
                    vals = _by_dataset(cm, f"{arm}_pct", sets)
                    arrs = [v for v in vals.values() if len(v)]
                    if arrs:
                        wm = st.weighted_dataset_mean(arrs, "dataset")
                        absolute.append({"Pool": pool, "Model": model, "Quantity": f"protocol C {arm} accuracy (%)",
                                         "K": wm["k"], "N": wm["n"], "Mean_of_Dataset_Means": wm["estimate"],
                                         "CI_Lo": wm["ci_lo"], "CI_Hi": wm["ci_hi"]})
    con = pd.DataFrame(contrasts)
    save_table(con, f"{prefix}_contrasts", ctx)
    save_table(pd.DataFrame(per_ds), f"{prefix}_contrasts_by_dataset", ctx)
    save_table(pd.DataFrame(absolute), f"{prefix}_absolute_accuracy", ctx)
    return con


# =============================================================================================
# Decisions (plan section 5)
# =============================================================================================
def _get(con, pool, code, model, quantity=None):
    if con is None or len(con) == 0:
        return None
    m = (con["Pool"] == pool) & (con["Contrast"] == code) & (con["Model"] == model)
    if quantity is not None:
        m &= con["Quantity"].astype(str).str.startswith(quantity)
    sub = con[m]
    return sub.iloc[0] if len(sub) else None


def _fin(x):
    try:
        return bool(np.isfinite(float(x)))
    except Exception:
        return False


def _rule1_reason(d1, c4, margin):
    if not d1:
        return "D1 does not hold"
    if c4 is None or not _fin(c4.get("RE_PI_Lo")):
        return "no C4 prediction interval"
    return f"C4 prediction interval lower bound {float(c4['RE_PI_Lo']):+.2f} pp <= -{margin:.1f}"


def decisions(ctx, con):
    sc = CONFIG["V43"]["stats"]
    margin = float(sc["ni_margin_pp"])
    rows = []
    # D1
    c2 = _get(con, "a", "C2", M_MASTER)
    if c2 is None or not _fin(c2.get("RE_HKSJ_CI_Lo")):
        d1, d1_txt = False, "not computable (fewer than 2 datasets in the CausalTTEA analysis set)"
    else:
        a_ = float(c2["RE_HKSJ_CI_Lo"]) > 0.0
        b_ = float(c2["Share_Loss_GT_2pp"]) < float(c2["Share_Gain_GT_2pp"])
        d1 = bool(a_ and b_)
        d1_txt = (f"(a) HKSJ CI lower bound {float(c2['RE_HKSJ_CI_Lo']):+.2f} pp {'>' if a_ else '<='} 0; (b) losing > 2 pp "
                  f"{100 * float(c2['Share_Loss_GT_2pp']):.1f}% vs gaining > 2 pp {100 * float(c2['Share_Gain_GT_2pp']):.1f}%"
                  f" ({'smaller' if b_ else 'not smaller'})")
    rows.append({"Decision": "D1", "Question": "CausalTTEA in the v4.4 system", "Criterion_Values": d1_txt, "Holds": d1,
                 "Outcome": "adopt CausalTTEA" if d1 else "do not adopt CausalTTEA"})
    # D2
    zs = _get(con, "a", "S3", f"{M_SIMPLE} vs {M_DANN}", "ZS")
    ft = _get(con, "a", "S3", f"{M_SIMPLE} vs {M_DANN}", "FT")
    if zs is None or ft is None:
        d2, d2_txt = False, "not computable (no simplified-network results)"
    else:
        d2 = bool(float(zs["CI_Lo"]) > -margin and float(ft["CI_Lo"]) > -margin)
        d2_txt = (f"CI lower bounds ZS {float(zs['CI_Lo']):+.2f} pp, FT {float(ft['CI_Lo']):+.2f} pp (margin -{margin:.1f} pp)")
    rows.append({"Decision": "D2", "Question": "simplified EEGNet-DANN", "Criterion_Values": d2_txt, "Holds": d2,
                 "Outcome": "adopt the simplified network" if d2 else "keep the full network"})
    # D3
    parts, ok = [], True
    for base, gated in ((M_FBCSP, M_FBCSP_GATED), (M_TS, M_TS_GATED)):
        r = _get(con, "a", "S4", f"{gated} vs {base}")
        if r is None:
            ok = False
            parts.append(f"{base}: not computable")
            continue
        lower = bool(r["Gate_Lowers_Loss_Share"])
        ci_ok = bool(float(r["CI_Lo"]) > -margin)
        ok = ok and lower and ci_ok
        parts.append(f"{base}: loss share {100 * float(r['Loss_Share_Without_Gate']):.1f}% -> "
                     f"{100 * float(r['Loss_Share_With_Gate']):.1f}%, CI lower bound of gated FT - FT {float(r['CI_Lo']):+.2f} pp")
    rows.append({"Decision": "D3", "Question": "safety gate (secondary component)", "Criterion_Values": "; ".join(parts),
                 "Holds": bool(ok), "Outcome": "keep the gate" if ok else "do not keep the gate"})
    # D4
    c4 = _get(con, "a", "C4", M_MASTER)
    s1m = _get(con, "a", "S1", M_MASTER)
    if d1 and c4 is not None and _fin(c4.get("RE_PI_Lo")) and float(c4["RE_PI_Lo"]) > -margin:
        rule, hyp = 1, ("ZS with CausalTTEA is at most 0.5 pp worse than FT with static alignment (master ensemble; "
                        "non-inferiority, one-sided alpha 0.025)")
        txt = f"D1 holds; prediction interval of C4 lower bound {float(c4['RE_PI_Lo']):+.2f} pp > -{margin:.1f}"
    elif s1m is not None and _fin(s1m.get("RE_PI_Lo")) and float(s1m["RE_PI_Lo"]) > 0.0:
        rule, hyp = 2, "the 20 calibration labels improve the master ensemble (superiority)"
        txt = f"rule 1 does not apply ({_rule1_reason(d1, c4, margin)}); S1 master prediction interval lower bound " \
              f"{float(s1m['RE_PI_Lo']):+.2f} pp > 0"
    else:
        cands = []
        for m in CONFIG["V43"]["d4_candidates"]:
            r = _get(con, "a", "S1", m)
            if r is not None and _fin(r.get("RE_PI_Lo")):
                cands.append((float(r["RE_PI_Lo"]), m))
        if cands:
            lo, best = max(cands, key=lambda t: t[0])
            rule, hyp = 3, f"the 20 calibration labels improve {best} (superiority)"
            s1_txt = (f"{float(s1m['RE_PI_Lo']):+.2f} pp" if s1m is not None and _fin(s1m.get("RE_PI_Lo")) else "not computable")
            txt = (f"rule 1 does not apply ({_rule1_reason(d1, c4, margin)}); rule 2 does not apply (S1 master prediction "
                   f"interval lower bound {s1_txt}); highest S1 prediction-interval lower bound: {best} ({lo:+.2f} pp)")
        else:
            rule, hyp, txt = 0, "not computable", "no S1 prediction interval (fewer than 3 datasets)"
    rows.append({"Decision": "D4", "Question": "single primary hypothesis of v4.4", "Criterion_Values": txt,
                 "Holds": rule > 0, "Outcome": hyp, "Rule": rule})
    df = pd.DataFrame(rows)
    save_table(df, "H_decisions", ctx)
    return df


# =============================================================================================
# Data checks for the report
# =============================================================================================
def lateralisation_table(ctx, s_v41, table="H_lateralisation"):
    """Calibration mu/beta lateralisation by dataset (replicate 1, FBCSP rows; one value per subject). Positive = the
    expected contralateral desynchronisation; a negative dataset mean suggests swapped labels (plan 2.3)."""
    if s_v41 is None or len(s_v41) == 0 or "Mu_Lat_dB_Calib" not in s_v41.columns:
        return pd.DataFrame()
    d = s_v41[(s_v41["Replicate"] == 1) & (s_v41["Model"] == M_FBCSP)]
    rows = []
    for (pool, ds), g in d.groupby(["Pool", "Dataset"], sort=False):
        mu, be = g["Mu_Lat_dB_Calib"].to_numpy(float), g["Beta_Lat_dB_Calib"].to_numpy(float)
        rows.append({"Pool": pool, "Dataset": ds, "N": int(len(g)), "Mu_Lat_dB_Mean": float(np.nanmean(mu)) if len(mu) else np.nan,
                     "Mu_Lat_dB_Median": float(np.nanmedian(mu)) if len(mu) else np.nan,
                     "Mu_Lat_Share_Positive": float(np.nanmean(mu > 0)) if len(mu) else np.nan,
                     "Beta_Lat_dB_Mean": float(np.nanmean(be)) if len(be) else np.nan,
                     "Label_Note": ("MOABB maps target 1 to left_hand; the dataset description gives 1 = right (plan 2.3)"
                                    if ds == "Forenzo2023" else "")})
    df = pd.DataFrame(rows)
    save_table(df, table, ctx)
    return df
