"""
ProjectEEG v4.6 - tests and descriptive analyses (docs/CONFIRMATORY_PLAN_V46.md sections 4-6).

Subject value = mean over the replicates; dataset value = mean of its subjects; primary statistic = mean of the dataset
means over the test set (included datasets passing O1 and O2). H1: one-sided sign-flip test (stats.signflip_test, the v4.4
test) of D1 + 0.5, D1 = Carry_CTTEA - FT_New of the system; H2 (only if H1 is rejected): the same test of D2 =
Carry_CTTEA - ZS_Static. Everything else is descriptive: 95% intervals (normal approximation, datasets fixed), random
effects (DerSimonian-Laird with the HKSJ interval) and the 95% prediction interval.
"""
import numpy as np
import pandas as pd

import stats as st
import analysis45 as a45
from v46_settings import V46

SYSTEM = V46["system"]["name"]
COMPARATOR = V46["comparator"]["name"]
SYSTEMS = list(V46["models"]) + [SYSTEM, COMPARATOR]
TESTS = V46["tests"]
TABLE_NAMES = {"tests": "V46_confirmatory_tests", "test_datasets": "V46_test_datasets", "sensitivity": "V46_sensitivity",
               "arm_means": "V46_arm_means", "contrasts": "V46_contrasts", "system_vs_comparator": "V46_system_vs_comparator",
               "harm": "V46_harm", "development": "V46_development_comparison", "flow": "V46_subject_flow", "subject_values": "V46_subject_values",
               "diagnostics": "V46_tsmnet_diagnostics_summary"}


def _round(x):
    return np.round(np.asarray(x, dtype=float), int(V46["round_decimals"]))


def re_meta(groups):
    """DerSimonian-Laird + modified HKSJ and the 95% prediction interval (as v4.4 / dev_stages._re_meta)."""
    groups = [np.asarray(g, float) for g in groups if len(g)]
    if len(groups) < 2:
        return {"RE_pp": np.nan, "RE_HKSJ_CI_Lo": np.nan, "RE_HKSJ_CI_Hi": np.nan, "RE_Tau2": np.nan, "RE_I2_pct": np.nan,
                "RE_PI_Lo": np.nan, "RE_PI_Hi": np.nan}
    means = [float(np.mean(g)) for g in groups]
    ses = [max(float(np.std(g, ddof=1)) / np.sqrt(len(g)), 1e-4) if len(g) > 1 else 1e-4 for g in groups]
    m = st.dersimonian_laird_meta(means, ses)
    out = {"RE_pp": m["pooled"], "RE_HKSJ_CI_Lo": m["hksj_ci_lo"], "RE_HKSJ_CI_Hi": m["hksj_ci_hi"], "RE_Tau2": m["tau2"],
           "RE_I2_pct": m["I2"], "RE_PI_Lo": np.nan, "RE_PI_Hi": np.nan}
    if len(groups) >= 3:
        out["RE_PI_Lo"], out["RE_PI_Hi"] = st.prediction_interval(m["pooled"], m["se_dl"], m["tau2"], len(groups))
    return out


# =============================================================================================
# Subject values
# =============================================================================================
def subject_table(arms):
    """Per (Dataset, Subject, Model): the X contrasts of the v4.5 plan (pp) and every arm's BAcc and Brier, means over
    the replicates. D1 = X3b, D2 = X2b."""
    if arms is None or len(arms) == 0:
        return pd.DataFrame()
    wide = a45.wide_table(arms)
    con = a45.contrast_values(wide)
    sv = a45.subject_values(con)
    d = arms.copy()
    d["col"] = "S" + d["Session"].astype(int).astype(str) + "_" + d["Arm"].astype(str)
    acc = d.pivot_table(index=["Dataset", "Subject", "Model"], columns="col", values="BAcc", aggfunc="mean")
    bri = d.pivot_table(index=["Dataset", "Subject", "Model"], columns="col", values="Brier", aggfunc="mean")
    acc.columns = [f"BAcc_{c}" for c in acc.columns]
    bri.columns = [f"Brier_{c}" for c in bri.columns]
    out = sv.merge(acc.reset_index(), on=["Dataset", "Subject", "Model"], how="left")
    out = out.merge(bri.reset_index(), on=["Dataset", "Subject", "Model"], how="left")
    out["D1"] = out["X3b"]
    out["D2"] = out["X2b"]
    return out


def values_by_dataset(sv, model, col, datasets):
    """{dataset: array of subject values} in the order of datasets (subjects with a finite value only)."""
    out = {}
    if sv is None or len(sv) == 0:
        return out
    d = sv[(sv["Model"] == model)]
    for ds in datasets:
        x = d.loc[d["Dataset"] == ds, col].astype(float).to_numpy()
        x = x[np.isfinite(x)]
        if len(x):
            out[ds] = x
    return out


def _summary(vals, weights="dataset"):
    arrays = list(vals.values())
    wm = st.weighted_dataset_mean(arrays, weights)
    r = {"K": wm["k"], "N": wm["n"], "Estimate_pp": wm["estimate"], "SE_pp": wm["se"], "CI95_Lo": wm["ci_lo"],
         "CI95_Hi": wm["ci_hi"], "Datasets": ";".join(vals)}
    return r


# =============================================================================================
# Tests (plan section 5)
# =============================================================================================
def test_row(code, vals, run_test, not_tested_reason):
    t = TESTS[code]
    shift = float(t["shift_pp"])
    names = list(vals)
    arrays = [np.asarray(vals[d], float) for d in names]
    dev = V46["development"][code]
    row = {"Hypothesis": code, "Model": SYSTEM, "Contrast": f"{t['minuend']} - {t['subtrahend']} (pp), session 2",
           "Kind": t["kind"], "H0": f"mean of dataset means <= {(-shift if shift else 0.0):+.1f} pp", "Shift_pp": shift,
           "K_Datasets": len(arrays), "N_Subjects": int(sum(len(a) for a in arrays)), "Datasets": ";".join(names),
           "Alpha_one_sided": float(TESTS["alpha_one_sided"]), "n_flips": int(TESTS["n_flips"]), "flip_seed": int(t["seed"]),
           "Development_Subject_Weighted_pp": dev["subject_weighted"],
           "Development_Dataset_Weighted_pp": dev["dataset_weighted"]}
    if arrays:
        row.update(_summary(dict(zip(names, arrays))))
        row.pop("K", None)
        row.pop("N", None)
        row.update(re_meta(arrays))
        allv = _round(np.concatenate(arrays))
        hp = float(V46["harm_pp"])
        row.update({"Share_Below_Minus2pp": float(np.mean(allv < -hp)), "Share_Above_Plus2pp": float(np.mean(allv > hp)),
                    "Ratio_to_Development_Dataset_Weighted": row["Estimate_pp"] / dev["dataset_weighted"]})
        assert abs(row["Estimate_pp"] - float(np.mean([a.mean() for a in arrays]))) < 1e-9
    else:
        row.update({"Estimate_pp": np.nan, "CI95_Lo": np.nan, "CI95_Hi": np.nan})
    if len(arrays) < int(TESTS["min_datasets"]):
        row.update({"T_shifted": np.nan, "p_one_sided": np.nan,
                    "Decision": f"not tested (fewer than {TESTS['min_datasets']} datasets)"})
    elif not run_test:
        row.update({"T_shifted": np.nan, "p_one_sided": np.nan, "Decision": not_tested_reason})
    else:
        sf = st.signflip_test([a + shift for a in arrays], "dataset", n_flips=int(TESTS["n_flips"]), seed=int(t["seed"]))
        assert abs(sf["T"] - (row["Estimate_pp"] + shift)) < 1e-9
        row.update({"T_shifted": sf["T"], "p_one_sided": sf["p_one_sided"],
                    "Decision": "rejected" if sf["p_one_sided"] <= float(TESTS["alpha_one_sided"]) else "not rejected"})
    return row


def confirmatory_tests(sv, test_set):
    v1 = values_by_dataset(sv, SYSTEM, "D1", test_set)
    v2 = values_by_dataset(sv, SYSTEM, "D2", test_set)
    r1 = test_row("H1", v1, True, "")
    h1_rej = r1["Decision"] == "rejected"
    r2 = test_row("H2", v2, h1_rej, "not tested (H1 not rejected; estimate descriptive)")
    if not h1_rej:
        assert r2["Decision"].startswith("not tested")
    rows = []
    for code, vals in (("H1", v1), ("H2", v2)):
        for d, a in vals.items():
            ar = _round(a)
            rows.append({"Hypothesis": code, "Dataset": d, "N": int(len(a)), "Mean_pp": float(np.mean(a)),
                         "SD_pp": float(np.std(a, ddof=1)) if len(a) > 1 else np.nan,
                         "Share_Below_Minus2pp": float(np.mean(ar < -V46["harm_pp"])),
                         "Share_Above_Plus2pp": float(np.mean(ar > V46["harm_pp"]))})
    return pd.DataFrame([r1, r2]), pd.DataFrame(rows)


def sensitivity(sv, man, test_set):
    """Plan section 6, item 5 (estimates only, no test)."""
    ds_all = [d for d in V46["datasets"] if d in set((man or {}).get("included", []))] or list(test_set)
    grid = {d: int(((man or {}).get("datasets", {}).get(d, {}) or {}).get("n_grid_channels") or 21) for d in ds_all}
    rows = []
    for code, col in (("H1", "D1"), ("H2", "D2")):
        vals = values_by_dataset(sv, SYSTEM, col, ds_all)

        def _row(label, use, weights="dataset"):
            v = {d: vals[d] for d in use if d in vals}
            if not v:
                return {"Hypothesis": code, "Analysis": label, "K": 0, "N": 0}
            r = _summary(v, weights)
            return {"Hypothesis": code, "Analysis": label, **r}
        ts = [d for d in test_set if d in vals]
        rows.append(_row("primary: mean of dataset means (test set)", ts))
        rows.append(_row("subject-weighted mean", ts, "subject"))
        rows.append(_row("without the datasets with 11 grid channels", [d for d in ts if grid.get(d, 21) > 11]))
        rows.append(_row("without Ma2022 (session 1 new in v4.6)", [d for d in ts if d != "Ma2022"]))
        extra = [d for d in ds_all if d not in ts and d in vals]
        rows.append(_row("with the datasets failing O2 added" + (f" ({', '.join(extra)})" if extra else " (none)"), ts + extra))
        for d in ts:
            rows.append(_row(f"without {d}", [x for x in ts if x != d]))
    return pd.DataFrame(rows)


# =============================================================================================
# Descriptive (plan section 6)
# =============================================================================================
def arm_means(sv, test_set, datasets):
    rows = []
    for model in SYSTEMS:
        d = sv[sv["Model"] == model]
        for sess, arms in ((2, V46["arms"]), (1, V46["benchmark_arms"])):
            for arm in arms:
                for metric in ("BAcc", "Brier"):
                    col = f"{metric}_S{sess}_{arm}"
                    if col not in d.columns:
                        continue
                    scale = 100.0 if metric == "BAcc" else 1.0
                    vals = values_by_dataset(d, model, col, test_set)
                    vals = {k: scale * v for k, v in vals.items()}
                    r = {"Model": model, "Session": sess, "Arm": arm, "Metric": metric + (" (%)" if metric == "BAcc" else "")}
                    if vals:
                        s_ = _summary(vals)
                        r.update({"K": s_["K"], "N": s_["N"], "Mean_of_Dataset_Means": s_["Estimate_pp"],
                                  "CI95_Lo": s_["CI95_Lo"], "CI95_Hi": s_["CI95_Hi"]})
                    for ds in datasets:
                        x = d.loc[d["Dataset"] == ds, col].astype(float).to_numpy()
                        x = x[np.isfinite(x)]
                        r[ds] = scale * float(np.mean(x)) if len(x) else np.nan
                    rows.append(r)
    return pd.DataFrame(rows)


def contrast_table(sv, test_set, datasets):
    codes = [c[0] for c in a45.CONTRASTS] + list(a45.COMPOSITE)
    labels = {c[0]: c[1] for c in a45.CONTRASTS}
    labels.update({k: v[0] for k, v in a45.COMPOSITE.items()})
    rows = []
    hp = float(V46["harm_pp"])
    for model in (SYSTEM, COMPARATOR) + tuple(V46["models"]):
        for code in codes:
            vals = values_by_dataset(sv, model, code, test_set)
            r = {"Model": model, "Contrast": code, "Label": labels.get(code, code)}
            if vals:
                r.update(_summary(vals))
                r.update(re_meta(list(vals.values())))
                allv = _round(np.concatenate(list(vals.values())))
                r.update({"Share_Below_Minus2pp": float(np.mean(allv < -hp)), "Share_Above_Plus2pp": float(np.mean(allv > hp))})
            d = sv[sv["Model"] == model]
            for ds in datasets:
                x = d.loc[d["Dataset"] == ds, code].astype(float).to_numpy() if code in d.columns else np.array([])
                x = x[np.isfinite(x)]
                r[ds] = float(np.mean(x)) if len(x) else np.nan
            rows.append(r)
    return pd.DataFrame(rows)


def harm_table(sv, test_set, datasets):
    """Plan section 6, item 3: share of subjects losing more than 2 pp, pooled over the test set and per dataset, for
    D1, D2 and every contrast, system and comparator (values rounded to 1e-9 pp first)."""
    codes = ["D1", "D2"] + [c[0] for c in a45.CONTRASTS] + list(a45.COMPOSITE)
    hp = float(V46["harm_pp"])
    rows = []
    for model in (SYSTEM, COMPARATOR):
        d = sv[sv["Model"] == model]
        for code in codes:
            if code not in d.columns:
                continue
            for ds in ["pooled (test set)"] + list(datasets):
                x = d.loc[d["Dataset"].isin(test_set) if ds.startswith("pooled") else d["Dataset"] == ds, code]
                x = _round(x.astype(float).to_numpy())
                x = x[np.isfinite(x)]
                rows.append({"Model": model, "Contrast": code, "Dataset": ds, "N": int(len(x)),
                             "Share_Below_Minus2pp": float(np.mean(x < -hp)) if len(x) else np.nan,
                             "Share_Above_Plus2pp": float(np.mean(x > hp)) if len(x) else np.nan})
    return pd.DataFrame(rows)


def system_vs_comparator(sv, test_set):
    rows = []
    a = sv[sv["Model"] == SYSTEM].set_index(["Dataset", "Subject"])
    b = sv[sv["Model"] == COMPARATOR].set_index(["Dataset", "Subject"])
    for sess, arms in ((2, V46["arms"]), (1, V46["benchmark_arms"])):
        for arm in arms:
            col = f"BAcc_S{sess}_{arm}"
            if col not in a.columns or col not in b.columns:
                continue
            diff = (100.0 * (a[col] - b[col])).dropna().reset_index()
            vals = {ds: diff.loc[diff["Dataset"] == ds, col].to_numpy(float) for ds in test_set if (diff["Dataset"] == ds).any()}
            r = {"Session": sess, "Arm": arm, "Contrast": f"{SYSTEM} - {COMPARATOR} (pp)"}
            if vals:
                r.update(_summary(vals))
                r.update(re_meta(list(vals.values())))
            rows.append(r)
    return pd.DataFrame(rows)


def development_table(tests):
    rows = []
    for _, r in tests.iterrows():
        dev = V46["development"][r["Hypothesis"]]
        rows.append({"Hypothesis": r["Hypothesis"], "Contrast": r["Contrast"],
                     "v4.5_Subject_Weighted_pp": dev["subject_weighted"], "v4.5_Dataset_Weighted_pp": dev["dataset_weighted"],
                     "v4.6_Estimate_pp": r.get("Estimate_pp"), "v4.6_CI95_Lo": r.get("CI95_Lo"), "v4.6_CI95_Hi": r.get("CI95_Hi"),
                     "Ratio_to_Dataset_Weighted": r.get("Ratio_to_Development_Dataset_Weighted")})
    return pd.DataFrame(rows)


def flow_table(subjects, man, test_set):
    rows = []
    for ds in V46["datasets"] if not (man or {}).get("smoke") else list((man or {}).get("datasets", {})):
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        s = subjects[subjects["Dataset"] == ds] if subjects is not None and len(subjects) else pd.DataFrame()
        r = {"Dataset": ds, "Status": e.get("status"), "Reason": e.get("reason", ""), "In_Test_Set": ds in test_set,
             "O2_Median_z": (e.get("order") or {}).get("O2_median_z"), "Subjects_Session1": e.get("n_subjects_s1"),
             "Subjects_Session2_Built": e.get("n_subjects_s2"), "Excluded_By_Build": len(e.get("excluded_subjects") or {})}
        if len(s):
            r1 = s[s["Replicate"] == s["Replicate"].min()]
            inc = r1[r1["Included_S2"].astype(bool)] if "Included_S2" in r1 else r1.iloc[0:0]
            r.update({"Test_Subjects": int(r1["Subject"].nunique()), "Evaluated_Session2": int(inc["Subject"].nunique()),
                      "Evaluated_Session1_Benchmark": int((inc["Included_S1"].astype(bool)).sum()) if "Included_S1" in inc else 0,
                      "Eval_Trials_S2_Median": float(inc["Eval_S2"].median()) if "Eval_S2" in inc and len(inc) else np.nan,
                      "Block_Length_S2_Median": float(inc["Block_Length_S2"].median()) if "Block_Length_S2" in inc and len(inc) else np.nan,
                      "Runs_z_S2_Median": float(inc["Runs_z_S2"].median()) if "Runs_z_S2" in inc and len(inc) else np.nan})
        rows.append(r)
    df = pd.DataFrame(rows)
    for c in ("Subjects_Session1", "Subjects_Session2_Built", "Test_Subjects", "Evaluated_Session2", "Evaluated_Session1_Benchmark"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df


def diagnostics_summary(training):
    if training is None or len(training) == 0:
        return pd.DataFrame()
    g = training.groupby("Dataset")
    return pd.DataFrame({"Folds": g.size(), "Row_Norm_Min": g["Row_Norm_Min"].min(), "Row_Norm_Max": g["Row_Norm_Max"].max(),
                         "Nu_Min": g["Nu"].min(), "Nu_Max": g["Nu"].max(), "Loss_First_Median": g["Loss_First"].median(),
                         "Loss_Last_Median": g["Loss_Last"].median(), "Min_Eigenvalue": g["Min_Eigenvalue"].min(),
                         "Eigenvalues_Below_1e-4": g["N_Eigenvalues_Below_Eps"].sum(),
                         "Networks_From_Cache": g["From_Cache"].sum()}).reset_index()


def run_analysis(arms, subjects, man, training=None):
    sv = subject_table(arms)
    test_set = list((man or {}).get("test_set", []))
    evaluated = [d for d in (V46["datasets"] if not (man or {}).get("smoke") else list((man or {}).get("datasets", {})))
                 if sv is not None and len(sv) and (sv["Dataset"] == d).any()]
    tests, test_ds = confirmatory_tests(sv, test_set)
    return {"tests": tests, "test_datasets": test_ds, "sensitivity": sensitivity(sv, man, test_set),
            "arm_means": arm_means(sv, test_set, evaluated), "contrasts": contrast_table(sv, test_set, evaluated),
            "system_vs_comparator": system_vs_comparator(sv, test_set), "harm": harm_table(sv, test_set, evaluated),
            "development": development_table(tests),
            "flow": flow_table(subjects, man, test_set), "subject_values": sv, "diagnostics": diagnostics_summary(training)}
