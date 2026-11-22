"""
ProjectEEG v4.7 - tests and descriptive analyses (docs/CONFIRMATORY_PLAN_V47.md sections 4-6).

Per subject, session and replicate: D1 = 100 x (BAcc ZS_CTTEA - BAcc FT_New), D2 = 100 x (BAcc ZS_CTTEA - BAcc ZS_Static)
of the system. Subject value = mean over the replicates within each usable session, then the mean over the subject's
sessions (each session weighs equally); dataset value = mean of its subjects; primary statistic = mean of the dataset means
over the test set (included datasets passing O1 and O2). H1: one-sided sign-flip test (stats.signflip_test, the v4.4 test)
of D1 + 0.5; H2 (only if H1 is rejected): the same test of D2. Everything else is descriptive: 95% intervals (normal
approximation, datasets fixed), random effects (DerSimonian-Laird with the HKSJ interval) and the 95% prediction interval.
"""
import os

import numpy as np
import pandas as pd

import stats as st
from analysis46 import re_meta
from v47_settings import V47

SYSTEM = V47["system"]["name"]
COMPARATOR = V47["comparator"]["name"]
SYSTEMS = list(V47["models"]) + [SYSTEM, COMPARATOR]
ARMS = list(V47["arms"])
TESTS = V47["tests"]
TABLE_NAMES = {"tests": "V47_confirmatory_tests", "test_datasets": "V47_test_datasets", "sensitivity": "V47_sensitivity",
               "arm_means": "V47_arm_means", "contrasts": "V47_contrasts", "by_session": "V47_by_session",
               "harm": "V47_harm", "system_vs_comparator": "V47_system_vs_comparator",
               "development": "V47_development_comparison", "flow": "V47_subject_flow",
               "session_values": "V47_session_values", "subject_values": "V47_subject_values",
               "diagnostics": "V47_tsmnet_diagnostics_summary", "timing_check": "V47_timing_check",
               "secondary": "V47_secondary_family"}


def _round(x):
    return np.round(np.asarray(x, dtype=float), int(V47["round_decimals"]))


def _contrast_cols(t):
    return f"BAcc_{t['minuend']}", f"BAcc_{t['subtrahend']}"


# =============================================================================================
# Session and subject values (plan section 4)
# =============================================================================================
def session_table(arms):
    """Per (Dataset, Subject, Session, Model): BAcc and Brier of every arm and D1, D2 (pp), means over the replicates;
    D1 and D2 are computed per replicate first (the same thing for a mean, recorded per replicate for the counts)."""
    if arms is None or len(arms) == 0:
        return pd.DataFrame()
    d = arms.copy()
    idx = ["Dataset", "Subject", "Session", "Model", "Replicate"]
    acc = d.pivot_table(index=idx, columns="Arm", values="BAcc", aggfunc="mean")
    bri = d.pivot_table(index=idx, columns="Arm", values="Brier", aggfunc="mean")
    per_rep = pd.DataFrame(index=acc.index)
    for code, t in TESTS.items():
        if code not in ("H1", "H2"):
            continue
        a, b = t["minuend"], t["subtrahend"]
        per_rep["D1" if code == "H1" else "D2"] = 100.0 * (acc[a] - acc[b])
    for arm in ARMS:
        per_rep[f"BAcc_{arm}"] = acc[arm] if arm in acc.columns else np.nan
        per_rep[f"Brier_{arm}"] = bri[arm] if arm in bri.columns else np.nan
    g = per_rep.reset_index().groupby(["Dataset", "Subject", "Session", "Model"])
    out = g.mean(numeric_only=True).drop(columns=["Replicate"], errors="ignore")
    out["N_Replicates"] = g["Replicate"].nunique()
    return out.reset_index()


def subject_table(sv_ses):
    """Per (Dataset, Subject, Model): the mean over the subject's sessions (each session weighs equally)."""
    if sv_ses is None or len(sv_ses) == 0:
        return pd.DataFrame()
    cols = [c for c in sv_ses.columns if c in ("D1", "D2") or c.startswith("BAcc_") or c.startswith("Brier_")]
    g = sv_ses.groupby(["Dataset", "Subject", "Model"])
    out = g[cols].mean()
    out["N_Sessions"] = g["Session"].nunique()
    return out.reset_index()


def values_by_dataset(sv, model, col, datasets):
    out = {}
    if sv is None or len(sv) == 0 or col not in sv.columns:
        return out
    d = sv[sv["Model"] == model]
    for ds in datasets:
        x = d.loc[d["Dataset"] == ds, col].astype(float).to_numpy()
        x = x[np.isfinite(x)]
        if len(x):
            out[ds] = x
    return out


def _summary(vals, weights="dataset"):
    wm = st.weighted_dataset_mean(list(vals.values()), weights)
    return {"K": wm["k"], "N": wm["n"], "Estimate_pp": wm["estimate"], "SE_pp": wm["se"], "CI95_Lo": wm["ci_lo"],
            "CI95_Hi": wm["ci_hi"], "Datasets": ";".join(vals)}


# =============================================================================================
# Tests (plan section 5)
# =============================================================================================
def test_row(code, vals, run_test, not_tested_reason):
    t = TESTS[code]
    shift = float(t["shift_pp"])
    names = list(vals)
    arrays = [np.asarray(vals[d], float) for d in names]
    dev = V47["development"][code]
    row = {"Hypothesis": code, "Model": SYSTEM, "Contrast": f"{t['minuend']} - {t['subtrahend']} (pp), every session a cold start",
           "Kind": t["kind"], "H0": f"mean of dataset means <= {(-shift if shift else 0.0):+.1f} pp", "Shift_pp": shift,
           "K_Datasets": len(arrays), "N_Subjects": int(sum(len(a) for a in arrays)), "Datasets": ";".join(names),
           "Alpha_one_sided": float(TESTS["alpha_one_sided"]), "n_flips": int(TESTS["n_flips"]), "flip_seed": int(t["seed"]),
           "Development_pp": dev["dataset_weighted"], "Development_CI_Lo": dev["ci"][0], "Development_CI_Hi": dev["ci"][1]}
    if arrays:
        row.update(_summary(dict(zip(names, arrays))))
        row.pop("K", None)
        row.pop("N", None)
        row.update(re_meta(arrays))
        allv = _round(np.concatenate(arrays))
        hp = float(V47["harm_pp"])
        row.update({"Share_Below_Minus2pp": float(np.mean(allv < -hp)), "Share_Above_Plus2pp": float(np.mean(allv > hp)),
                    "Ratio_to_Development": row["Estimate_pp"] / dev["dataset_weighted"]})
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
    hp = float(V47["harm_pp"])
    for code, vals in (("H1", v1), ("H2", v2)):
        for d, a in vals.items():
            ar = _round(a)
            rows.append({"Hypothesis": code, "Dataset": d, "N": int(len(a)), "Mean_pp": float(np.mean(a)),
                         "SD_pp": float(np.std(a, ddof=1)) if len(a) > 1 else np.nan,
                         "Share_Below_Minus2pp": float(np.mean(ar < -hp)), "Share_Above_Plus2pp": float(np.mean(ar > hp))})
    return pd.DataFrame([r1, r2]), pd.DataFrame(rows)


# =============================================================================================
# Descriptive (plan section 6)
# =============================================================================================
def sensitivity(sv, man, test_set):
    """Plan section 6, item 4 (estimates only, no test)."""
    inc = [d for d in V47["datasets"] if d in set((man or {}).get("included", []))] if not (man or {}).get("smoke") \
        else list((man or {}).get("included", []))
    rows = []
    for code, col in (("H1", "D1"), ("H2", "D2")):
        vals = values_by_dataset(sv, SYSTEM, col, inc)

        def _row(label, v, weights="dataset"):
            v = {k: x for k, x in v.items() if len(x)}
            if not v:
                return {"Hypothesis": code, "Analysis": label, "K": 0, "N": 0}
            return {"Hypothesis": code, "Analysis": label, **_summary(v, weights)}
        ts = {d: vals[d] for d in test_set if d in vals}
        rows.append(_row("primary: mean of dataset means (test set)", ts))
        rows.append(_row("subject-weighted mean", ts, "subject"))
        for d in list(ts):
            rows.append(_row(f"without {d}", {k: x for k, x in ts.items() if k != d}))
        rows.append(_row("without Ma2022 (authors' preprocessing)", {k: x for k, x in ts.items() if k != "Ma2022"}))
        split = {}
        for k, x in ts.items():
            if k in V47["subgroups"]:
                d = sv[(sv["Model"] == SYSTEM) & (sv["Dataset"] == k)]
                for grp, (lo, hi) in V47["subgroups"][k].items():
                    xx = d.loc[d["Subject"].astype(int).between(lo, hi), col].astype(float).to_numpy()
                    xx = xx[np.isfinite(xx)]
                    if len(xx):
                        split[f"{k} {grp}"] = xx
            else:
                split[k] = x
        rows.append(_row("Hybrid and Hybrid-online as two datasets", split))
        extra = {d: vals[d] for d in inc if d not in ts and d in vals}
        rows.append(_row("with the datasets failing O2 added" + (f" ({', '.join(extra)})" if extra else " (none)"),
                         {**ts, **extra}))
    return pd.DataFrame(rows)


def arm_means(sv, test_set, datasets):
    rows = []
    for model in SYSTEMS:
        for arm in ARMS:
            for metric in ("BAcc", "Brier"):
                col = f"{metric}_{arm}"
                scale = 100.0 if metric == "BAcc" else 1.0
                vals = {k: scale * v for k, v in values_by_dataset(sv, model, col, test_set).items()}
                r = {"Model": model, "Arm": arm, "Metric": metric + (" (%)" if metric == "BAcc" else "")}
                if vals:
                    s_ = _summary(vals)
                    r.update({"K": s_["K"], "N": s_["N"], "Mean_of_Dataset_Means": s_["Estimate_pp"],
                              "CI95_Lo": s_["CI95_Lo"], "CI95_Hi": s_["CI95_Hi"]})
                for ds in datasets:
                    x = values_by_dataset(sv, model, col, [ds]).get(ds, np.array([]))
                    r[ds] = scale * float(np.mean(x)) if len(x) else np.nan
                rows.append(r)
    return pd.DataFrame(rows)


def contrast_table(sv, test_set, datasets):
    """D1 and D2 of every system (descriptive for all but the system)."""
    rows = []
    hp = float(V47["harm_pp"])
    for model in [SYSTEM, COMPARATOR] + list(V47["models"]):
        for col, label in (("D1", "ZS_CTTEA - FT_New"), ("D2", "ZS_CTTEA - ZS_Static")):
            vals = values_by_dataset(sv, model, col, test_set)
            r = {"Model": model, "Contrast": col, "Label": label}
            if vals:
                r.update(_summary(vals))
                r.update(re_meta(list(vals.values())))
                allv = _round(np.concatenate(list(vals.values())))
                r.update({"Share_Below_Minus2pp": float(np.mean(allv < -hp)), "Share_Above_Plus2pp": float(np.mean(allv > hp))})
            for ds in datasets:
                x = values_by_dataset(sv, model, col, [ds]).get(ds, np.array([]))
                r[ds] = float(np.mean(x)) if len(x) else np.nan
            rows.append(r)
    return pd.DataFrame(rows)


def _first_sessions(man, datasets):
    """{(dataset, subject): first session} (plan 12, item 14): ses-01, or the session with the earlier acq_time when both of
    the subject's sessions have one."""
    out = {}
    for ds in datasets:
        e = ((man or {}).get("datasets", {}) or {}).get(ds) or {}
        for s, v in (e.get("subjects") or {}).items():
            ses = {k: r for k, r in (v.get("sessions") or {}).items() if r.get("status") == "usable"}
            if not ses:
                continue
            times = {k: r.get("acq_time") for k, r in ses.items()}
            if len(times) >= 2 and all(times.values()):
                out[(ds, int(s))] = min(times, key=lambda k: str(times[k]))
            else:
                out[(ds, int(s))] = sorted(ses)[0]
    return out


def by_session(sv_ses, man, test_set, datasets):
    """Plan section 6, item 2: D1 and D2 of the system on the first session only, on each session separately, and per
    environment where the documentation gives it."""
    rows = []
    if sv_ses is None or len(sv_ses) == 0:
        return pd.DataFrame()
    d = sv_ses[sv_ses["Model"] == SYSTEM].copy()
    first = _first_sessions(man, datasets)
    d["Is_First"] = [first.get((ds, int(s))) == ses for ds, s, ses in zip(d["Dataset"], d["Subject"], d["Session"])]
    for col in ("D1", "D2"):
        f = d[d["Is_First"]]
        vals = {ds: f.loc[f["Dataset"] == ds, col].astype(float).to_numpy() for ds in test_set if (f["Dataset"] == ds).any()}
        r = {"Contrast": col, "Analysis": "first session only (test set)", "Dataset": "all", "Session": "first"}
        if vals:
            r.update(_summary(vals))
        rows.append(r)
        for ds in datasets:
            for ses in sorted(d.loc[d["Dataset"] == ds, "Session"].unique()):
                x = d.loc[(d["Dataset"] == ds) & (d["Session"] == ses), col].astype(float).to_numpy()
                x = x[np.isfinite(x)]
                rows.append({"Contrast": col, "Analysis": "each session", "Dataset": ds, "Session": ses, "N": int(len(x)),
                             "Estimate_pp": float(np.mean(x)) if len(x) else np.nan,
                             "SD_pp": float(np.std(x, ddof=1)) if len(x) > 1 else np.nan})
        env_rows = 0
        for ds in datasets:
            e = ((man or {}).get("datasets", {}) or {}).get(ds) or {}
            env = {}
            for s, v in (e.get("subjects") or {}).items():
                for ses, r_ in (v.get("sessions") or {}).items():
                    k = next((k for k in r_ if k.startswith("scans_") and "env" in k.lower()), None)
                    if k and r_.get(k):
                        env[(int(s), ses)] = str(r_[k])
            if not env:
                continue
            dd = d[d["Dataset"] == ds]
            labs = [env.get((int(s), ses)) for s, ses in zip(dd["Subject"], dd["Session"])]
            dd = dd.assign(Environment=labs).dropna(subset=["Environment"])
            for envv, g in dd.groupby("Environment"):
                x = g[col].astype(float).to_numpy()
                rows.append({"Contrast": col, "Analysis": "per environment", "Dataset": ds, "Session": envv, "N": int(len(x)),
                             "Estimate_pp": float(np.mean(x)), "SD_pp": float(np.std(x, ddof=1)) if len(x) > 1 else np.nan})
                env_rows += 1
        if env_rows == 0:
            rows.append({"Contrast": col, "Analysis": "per environment", "Dataset": "ds007221",
                         "Session": "not given by the documentation (no environment column in scans.tsv or recordings.tsv)"})
    return pd.DataFrame(rows)


def harm_table(sv, test_set, datasets):
    hp = float(V47["harm_pp"])
    rows = []
    for model in (SYSTEM, COMPARATOR):
        d = sv[sv["Model"] == model]
        for code in ("D1", "D2"):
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
    for arm in ARMS:
        col = f"BAcc_{arm}"
        if col not in a.columns or col not in b.columns:
            continue
        diff = (100.0 * (a[col] - b[col])).dropna().reset_index()
        vals = {ds: diff.loc[diff["Dataset"] == ds, col].to_numpy(float) for ds in test_set if (diff["Dataset"] == ds).any()}
        r = {"Arm": arm, "Contrast": f"{SYSTEM} - {COMPARATOR} (pp)"}
        if vals:
            r.update(_summary(vals))
            r.update(re_meta(list(vals.values())))
        rows.append(r)
    return pd.DataFrame(rows)


def development_table(tests):
    rows = []
    for _, r in tests.iterrows():
        dev = V47["development"][r["Hypothesis"]]
        rows.append({"Hypothesis": r["Hypothesis"], "Contrast": r["Contrast"],
                     "Development_pp (v4.6 session 1)": dev["dataset_weighted"], "Development_CI_Lo": dev["ci"][0],
                     "Development_CI_Hi": dev["ci"][1], "v4.7_Estimate_pp": r.get("Estimate_pp"),
                     "v4.7_CI95_Lo": r.get("CI95_Lo"), "v4.7_CI95_Hi": r.get("CI95_Hi"),
                     "Ratio_to_Development": r.get("Ratio_to_Development")})
    d2 = V47["development"]["H1_session2"]
    rows.append({"Hypothesis": "H1 (v4.6 session 2, for comparison)", "Contrast": "ZS_CTTEA - FT_New (pp)",
                 "Development_pp (v4.6 session 1)": d2["dataset_weighted"], "Development_CI_Lo": d2["ci"][0],
                 "Development_CI_Hi": d2["ci"][1]})
    return pd.DataFrame(rows)


def flow_table(subjects, man, test_set):
    """Plan section 6, item 9: per dataset and session, subjects built, usable, evaluated; block length; runs-test z."""
    rows = []
    names = V47["datasets"] if not (man or {}).get("smoke") else list((man or {}).get("datasets", {}))
    for ds in names:
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        subs = e.get("subjects") or {}
        rows.append({"Dataset": ds, "Session": "all", "Status": e.get("status"), "Reason": e.get("reason", ""),
                     "In_Test_Set": ds in test_set, "O2_Median_z": (e.get("order") or {}).get("O2_median_z"),
                     "Subjects_Documented": e.get("n_subjects_documented"), "Subjects_Included": e.get("n_subjects_included")})
        for ses in V47["sessions"].get(ds, []):
            recs = [(v.get("sessions") or {}).get(ses) or {} for v in subs.values()]
            built = sum(1 for r in recs if r.get("status") in ("usable", "not usable"))
            usable = sum(1 for r in recs if r.get("status") == "usable")
            missing = sum(1 for r in recs if r.get("status") == "missing")
            r = {"Dataset": ds, "Session": ses, "Subjects_Built": built, "Subjects_Usable": usable,
                 "Subjects_Missing_From_Listing": missing}
            s = subjects[(subjects["Dataset"] == ds) & (subjects["Session"] == ses)] if subjects is not None and len(subjects) else pd.DataFrame()
            if len(s):
                s1 = s[s["Replicate"] == s["Replicate"].min()]
                inc = s1[s1["Included"].astype(bool)]
                r.update({"Evaluated": int(inc["Subject"].nunique()),
                          "Eval_Trials_Median": float(inc["Eval"].median()) if len(inc) else np.nan,
                          "Block_Length_Median": float(inc["Block_Length"].median()) if len(inc) else np.nan,
                          "Runs_z_Median": float(inc["Runs_z"].median()) if len(inc) else np.nan})
            rows.append(r)
    df = pd.DataFrame(rows)
    for c in ("Subjects_Documented", "Subjects_Included", "Subjects_Built", "Subjects_Usable", "Subjects_Missing_From_Listing",
              "Evaluated"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df


def diagnostics_summary(training):
    if training is None or len(training) == 0:
        return pd.DataFrame()
    g = training.groupby(["Dataset", "Session"])
    return pd.DataFrame({"Folds": g.size(), "Row_Norm_Min": g["Row_Norm_Min"].min(), "Row_Norm_Max": g["Row_Norm_Max"].max(),
                         "Nu_Min": g["Nu"].min(), "Nu_Max": g["Nu"].max(), "Loss_First_Median": g["Loss_First"].median(),
                         "Loss_Last_Median": g["Loss_Last"].median(), "Min_Eigenvalue": g["Min_Eigenvalue"].min(),
                         "Eigenvalues_Below_1e-4": g["N_Eigenvalues_Below_Eps"].sum(),
                         "Networks_From_Cache": g["From_Cache"].sum()}).reset_index()


def timing_check(man):
    """Plan section 6, item 8: mean dB over the subject-sessions per dataset, band, channel and 0.25 s bin."""
    import build47
    rows = []
    for ds, e in ((man or {}).get("datasets", {}) or {}).items():
        if not e.get("erd_file"):
            continue
        p = os.path.join(build47._root(), *str(e["erd_file"]).split("/"))
        if not os.path.exists(p):
            continue
        with np.load(p, allow_pickle=True) as z:
            E, t = np.asarray(z["erd_db"]), np.asarray(z["times"])
            bands = [str(b) for b in z["bands"].tolist()]
            chs = [str(c) for c in z["channels"].tolist()]
        for bi, b in enumerate(bands):
            for ci, c in enumerate(chs):
                for ti, tt in enumerate(t):
                    x = E[:, bi, ci, ti]
                    x = x[np.isfinite(x)]
                    rows.append({"Dataset": ds, "Band": b, "Channel": c, "Time_s": float(tt), "N": int(len(x)),
                                 "Mean_dB": float(np.mean(x)) if len(x) else np.nan,
                                 "SD_dB": float(np.std(x, ddof=1)) if len(x) > 1 else np.nan})
    return pd.DataFrame(rows)


def secondary_table():
    return pd.DataFrame([{"Dataset": ds, "Session": s, "Status": "not run (plan section 7; command in a later release)"}
                         for ds, s in V47["secondary"].items()])


def run_analysis(arms, subjects, man, training=None):
    sv_ses = session_table(arms)
    sv = subject_table(sv_ses)
    test_set = list((man or {}).get("test_set", []))
    names = V47["datasets"] if not (man or {}).get("smoke") else list((man or {}).get("datasets", {}))
    evaluated = [d for d in names if sv is not None and len(sv) and (sv["Dataset"] == d).any()]
    tests, test_ds = confirmatory_tests(sv, test_set)
    return {"tests": tests, "test_datasets": test_ds, "sensitivity": sensitivity(sv, man, test_set),
            "arm_means": arm_means(sv, test_set, evaluated), "contrasts": contrast_table(sv, test_set, evaluated),
            "by_session": by_session(sv_ses, man, test_set, evaluated), "harm": harm_table(sv, test_set, evaluated),
            "system_vs_comparator": system_vs_comparator(sv, test_set), "development": development_table(tests),
            "flow": flow_table(subjects, man, test_set), "session_values": sv_ses, "subject_values": sv,
            "diagnostics": diagnostics_summary(training), "timing_check": timing_check(man), "secondary": secondary_table()}
