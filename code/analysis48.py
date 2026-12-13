"""
ProjectEEG v4.8 - descriptive analyses (docs/DESCRIPTIVE_PLAN_V48.md, sections 4 and 7). No test, no p-value.

Subject value: the mean over the 3 replicates of the session's contrast (pp = 100 x difference of balanced accuracies),
computed per replicate first. Dataset estimate: the mean over its subjects. Main statistic: the mean of dataset means
(stats.weighted_dataset_mean, conditional 95% interval); beside it DerSimonian-Laird with the HKSJ interval and the 95%
prediction interval (analysis46.re_meta), the subject-weighted mean and the shares of subjects below -2 pp and above +2 pp
(subject values rounded to 1e-9 pp). Small K: K >= 3 everything; K = 2 the conditional statistic and the DerSimonian-Laird
estimate only; K = 1 the dataset values only.
"""
import numpy as np
import pandas as pd

import stats as st
import analysis46
import unit46
from v48_settings import V48

SYSTEM = unit46.SYSTEM
COMPARATOR = unit46.COMPARATOR
MEMBERS = list(unit46.V46["system"]["members"])
MODELS = list(unit46.V46["models"]) + [SYSTEM, COMPARATOR]
TABLE_NAMES = {"session_values": "V48_session_values", "summary": "V48_summary", "datasets": "V48_dataset_values",
               "arms": "V48_arm_means", "sys_vs_comp": "V48_system_vs_comparator", "sensitivity": "V48_sensitivity",
               "locked": "V48_vs_locked", "g1": "V48_G1_by_model", "g2": "V48_G2_clamp_share", "flow": "V48_subject_flow"}


def _round(x):
    return np.round(np.asarray(x, dtype=float), int(V48["round_decimals"]))


# =============================================================================================
# Values (plan 4)
# =============================================================================================
def session_values(arms):
    """Per (Dataset, Subject, Session, Model): every arm's BAcc and Brier and every contrast of CONFIG V48 that its arms
    allow, means over the replicates (contrasts computed per replicate first)."""
    if arms is None or len(arms) == 0:
        return pd.DataFrame()
    d = arms.copy()
    d["Session"] = d["Session"].astype(str)
    idx = ["Dataset", "Subject", "Session", "Model", "Replicate"]
    acc = d.pivot_table(index=idx, columns="Arm", values="BAcc", aggfunc="mean")
    bri = d.pivot_table(index=idx, columns="Arm", values="Brier", aggfunc="mean")
    per = pd.DataFrame(index=acc.index)
    for c, (a, b) in V48["contrasts"].items():
        if a in acc.columns and b in acc.columns:
            per[c] = 100.0 * (acc[a] - acc[b])
    for arm in V48["arms_s2"]:
        if arm in acc.columns:
            per[f"BAcc_{arm}"] = acc[arm]
            per[f"Brier_{arm}"] = bri[arm]
    g = per.reset_index().groupby(["Dataset", "Subject", "Session", "Model"])
    out = g.mean(numeric_only=True).drop(columns=["Replicate"], errors="ignore")
    out["N_Replicates"] = g["Replicate"].nunique()
    return out.reset_index()


def first_sessions(sv, man472):
    """{(dataset, subject): session} for Q1: session 1 of the project datasets; for the v4.7 datasets the rule of v4.7
    (analysis47._first_sessions on the v4.7.2 manifest; first usable session)."""
    import analysis47
    out = {}
    v47 = [d for d in V48["v47"] if d in set(sv["Dataset"])]
    if v47 and man472:
        out.update({(ds, int(s)): ses for (ds, s), ses in analysis47._first_sessions(man472, v47).items()})
    for ds, s in set(zip(sv["Dataset"], sv["Subject"].astype(int))):
        if ds not in V48["v47"]:
            out[(ds, s)] = "1"
    return out


def q1_values(sv, man472):
    first = first_sessions(sv, man472)
    keep = [first.get((ds, int(s))) == ses for ds, s, ses in zip(sv["Dataset"], sv["Subject"], sv["Session"])]
    return sv[keep].copy()


def q3_values(sv):
    return sv[(sv["Session"] == "2") & sv["Dataset"].isin(list(V48["two_session"]))].copy()


def by_dataset(v, model, col, datasets, drop=()):
    """{dataset: array of subject values} (finite values; subject-sessions in drop removed from evaluation)."""
    d = v[v["Model"] == model]
    out = {}
    for ds in datasets:
        x = d[d["Dataset"] == ds]
        if drop:
            x = x[[(ds, str(ses), int(s)) not in drop for ses, s in zip(x["Session"], x["Subject"])]]
        a = x[col].astype(float).to_numpy()
        a = a[np.isfinite(a)]
        if len(a):
            out[ds] = a
    return out


def summary(vals):
    """The statistics of plan 4 with the small-K rule."""
    arrays = list(vals.values())
    K = len(arrays)
    r = {"K": K, "N": int(sum(len(a) for a in arrays)), "Datasets": ";".join(vals)}
    nan = float("nan")
    r.update({k: nan for k in ("Estimate_pp", "SE_pp", "CI95_Lo", "CI95_Hi", "RE_pp", "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi",
                               "RE_Tau2", "RE_I2_pct", "RE_PI_Lo", "RE_PI_Hi", "Subject_Weighted_pp", "Share_Below_m2_pct",
                               "Share_Above_p2_pct")})
    if K >= 2:
        wm = st.weighted_dataset_mean(arrays, "dataset")
        r.update({"Estimate_pp": wm["estimate"], "SE_pp": wm["se"], "CI95_Lo": wm["ci_lo"], "CI95_Hi": wm["ci_hi"]})
        re = analysis46.re_meta(arrays)
        r["RE_pp"] = re["RE_pp"]
        if K >= 3:
            r.update({k: re[k] for k in ("RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi", "RE_Tau2", "RE_I2_pct", "RE_PI_Lo", "RE_PI_Hi")})
        r["Subject_Weighted_pp"] = st.weighted_dataset_mean(arrays, "subject")["estimate"]
        x = _round(np.concatenate(arrays))
        h = float(V48["harm_pp"])
        r["Share_Below_m2_pct"] = 100.0 * float(np.mean(x < -h))
        r["Share_Above_p2_pct"] = 100.0 * float(np.mean(x > h))
    r["Small_K"] = "all statistics" if K >= 3 else ("K = 2: no HKSJ interval, no prediction interval" if K == 2 else
                                                   "K = 1: dataset values only")
    return r


def dataset_rows(vals, head):
    return [dict(head, Dataset=ds, N=int(len(a)), Mean_pp=float(np.mean(a)),
                 SD_pp=float(np.std(a, ddof=1)) if len(a) > 1 else float("nan")) for ds, a in vals.items()]


# =============================================================================================
# Tables (plan 7)
# =============================================================================================
APART = "reported apart"


def q_sets():
    """[(question, scope, datasets, contrasts, value set)]: Q1 all, Q2 per group, Q3 all and per group; and the datasets
    evaluated and reported apart (plan 3.2 rule 2 and 3.3: Batista2022, Alawieh2025), first session, never pooled with the
    analysis sets (except sensitivity row S5)."""
    analysed = [d for g in V48["groups"].values() for d in g]
    out = [("Q1", "all", analysed, V48["q1_contrasts"], "q1")]
    for g, ds in V48["groups"].items():
        out.append(("Q2", g, ds, V48["q1_contrasts"], "q1"))
    out.append(("Q1", APART, list(V48["apart"]), V48["q1_contrasts"], "q1"))
    q3 = list(V48["two_session"])
    out.append(("Q3", "all", q3, V48["q3_contrasts"], "q3"))
    for g, ds in V48["q3_groups"].items():
        out.append(("Q3", g, ds, V48["q3_contrasts"], "q3"))
    return out


def summary_tables(v1, v3):
    srows, drows = [], []
    for q, scope, datasets, contrasts, which in q_sets():
        v = v1 if which == "q1" else v3
        for model in MODELS:
            for c in contrasts:
                vals = by_dataset(v, model, c, datasets)
                head = {"Question": q, "Scope": scope, "Model": model, "Contrast": c}
                note = ("two of its three datasets from one lab (XEnvGraz, XEnvHybridGraz): not independent"
                        if scope == "first tested in v4.7" else "")
                srows.append(dict(head, **summary(vals), Note=note))
                if scope in ("all", APART):
                    drows += dataset_rows(vals, head)
    return pd.DataFrame(srows), pd.DataFrame(drows)


def _arm_sets(v1, v3):
    """(question, values, datasets, arms) of the arm tables: Q1, Q3 and the datasets reported apart (first session)."""
    return (("Q1", v1, [d for g in V48["groups"].values() for d in g], V48["arms_s1"]),
            ("Q3", v3, list(V48["two_session"]), V48["arms_s2"]),
            (f"Q1 {APART}", v1, list(V48["apart"]), V48["arms_s1"]))


def arm_table(v1, v3):
    rows = []
    for q, v, datasets, arms in _arm_sets(v1, v3):
        for model in MODELS:
            for arm in arms:
                for metric in ("BAcc", "Brier"):
                    vals = by_dataset(v, model, f"{metric}_{arm}", datasets)
                    s = summary(vals)
                    rows.append({"Question": q, "Model": model, "Arm": arm, "Metric": metric, "K": s["K"], "N": s["N"],
                                 "Mean_Of_Dataset_Means": float(np.mean([a.mean() for a in vals.values()])) if vals else np.nan,
                                 "CI95_Lo": s["CI95_Lo"], "CI95_Hi": s["CI95_Hi"],
                                 **{f"DS_{ds}": float(a.mean()) for ds, a in vals.items()}})
    return pd.DataFrame(rows)


def system_vs_comparator(v1, v3):
    rows = []
    for q, v, datasets, arms in _arm_sets(v1, v3):
        a = v[v["Model"] == SYSTEM].set_index(["Dataset", "Subject", "Session"])
        b = v[v["Model"] == COMPARATOR].set_index(["Dataset", "Subject", "Session"])
        for arm in arms:
            col = f"BAcc_{arm}"
            if col not in a.columns:
                continue
            d = (100.0 * (a[col] - b[col])).dropna().reset_index()
            d["Model"], d["Diff"] = "diff", d[col]
            vals = by_dataset(d, "diff", "Diff", datasets)
            rows.append(dict({"Question": q, "Arm": arm, "Contrast": "system - comparator (pp)"}, **summary(vals)))
    return pd.DataFrame(rows)


def flags(preflight, arms, health):
    """Subject-session sets of the sensitivity rows: S1 spikes, S2 G1/G1b of the system or a member, S3 clamp share,
    S4 repeated trials (keys: (dataset, session, subject))."""
    out = {"S1": set(), "S2": set(), "S3": set(), "S4": set()}
    if preflight is not None:
        sp, ss = preflight.get("spikes"), preflight.get("subjects")
        kept = set()
        if ss is not None and len(ss):
            use = ss["Usable"].astype(str) == "True" if "Usable" in ss.columns else ss["Excluded_By"].fillna("").astype(str) == ""
            kept = {(r.Dataset, str(r.Session), int(r.Subject)) for r, u in zip(ss.itertuples(), use) if u}
            out["S4"] = {(r.Dataset, str(r.Session), int(r.Subject)) for r, u in zip(ss.itertuples(), use)
                         if u and str(r.R6_Flag) == "True"}
        if sp is not None and len(sp):
            out["S1"] = {(r.Dataset, str(r.Session), int(r.Subject)) for r in sp.itertuples()} & kept if kept else \
                {(r.Dataset, str(r.Session), int(r.Subject)) for r in sp.itertuples()}
    if arms is not None and len(arms) and "P1_SD" in arms.columns:
        a = arms[arms["Model"].isin([SYSTEM] + MEMBERS)]
        a = a[a["P1_SD"].astype(float) < float(V48["g1b_min_sd"])]
        out["S2"] = {(ds, str(ses), int(s)) for ds, ses, s in zip(a["Dataset"], a["Session"], a["Subject"])}
    if health is not None and len(health) and "Clamp_Share" in health.columns:
        h = health[health["Clamp_Share"].astype(float) > float(V48["g2"]["flag_share"])]
        out["S3"] = {(ds, str(ses), int(s)) for ds, ses, s in zip(h["Dataset"], h["Session"], h["Subject"])}
    return out


def sensitivity(v1, v3, fl):
    analysed = [d for g in V48["groups"].values() for d in g]
    rows = []
    labels = {"S1": "S1 without the subject-sessions with a trial above 5,000 uV",
              "S2": "S2 without the subject-sessions where the system or a member has G1 or G1b",
              "S3": "S3 without the subject-sessions whose TSMNet clamp share is above 90%",
              "S4": "S4 without the subject-sessions with repeated-trial flags"}
    for q, v, datasets, contrasts in (("Q1", v1, analysed, V48["q1_contrasts"]),
                                      ("Q3", v3, list(V48["two_session"]), V48["q3_contrasts"])):
        for c in contrasts:
            def add(label, vals, removed):
                rows.append(dict({"Question": q, "Contrast": c, "Analysis": label, "Removed": removed}, **summary(vals)))
            main = by_dataset(v, SYSTEM, c, datasets)
            add("main", main, "")
            for k in ("S1", "S2", "S3", "S4"):
                present = {(ds, str(ses), int(s)) for ds, ses, s in zip(v["Dataset"], v["Session"], v["Subject"])}
                drop = fl[k] & present
                add(labels[k], by_dataset(v, SYSTEM, c, datasets, drop=drop),
                    "; ".join(f"{d} {ses} sub-{s}" for d, ses, s in sorted(drop)) or "none")
            # S5 and S7 only where they apply: the datasets reported apart have no second session, and Ma2022 is not
            # in the Q3 set (a row equal to 'main' under another name would mislead)
            if q == "Q1":
                add("S5 with Batista2022 and Alawieh2025 added", by_dataset(v, SYSTEM, c, datasets + list(V48["apart"])),
                    "")
            for ds in [d for d in datasets if d in main]:
                add(f"S6 without {ds}", by_dataset(v, SYSTEM, c, [d for d in datasets if d != ds]), ds)
            s7 = [d for d in V48["sensitivity"]["S7_drop"] if d in datasets]
            if s7:
                add("S7 without Ma2022", by_dataset(v, SYSTEM, c, [d for d in datasets if d not in s7]), "; ".join(s7))
    return pd.DataFrame(rows)


def vs_locked(v1, v3, locked):
    """Plan 7 item 7: the v4.8 estimates next to the locked summaries recomputed from the locked rows (v4.6: D1b, D2b of
    the six datasets, 3 replicates; v4.7.2: D1, D2 over all sessions, 10 replicates, sessions averaged per subject) and
    next to the earlier development estimates, named as such."""
    import v46_settings as v46
    import v47_settings as v47
    rows = []
    v46_ds = V48["reproduction"]["v46_datasets"]
    if locked is not None:
        L = locked.get("V46_arms")
        if L is not None and len(L):
            sv = session_values(L.assign(Session=L["Session"].astype(str)))
            s2 = sv[sv["Session"] == "2"]
            for c in ("D1b", "D2b"):
                lk = summary(by_dataset(s2, SYSTEM, c, v46_ds))
                mine = summary(by_dataset(v3, SYSTEM, c, v46_ds))
                rows.append({"Comparison": f"v4.6 locked rows, {c} (six datasets, 3 replicates)", "Locked_pp": lk["Estimate_pp"],
                             "Locked_N": lk["N"], "V48_pp": mine["Estimate_pp"], "V48_N": mine["N"],
                             "Note": "same rows by plan 5; equal by construction"})
        L = locked.get("V472_arms")
        if L is not None and len(L):
            sv = session_values(L)
            subj = sv.groupby(["Dataset", "Subject", "Model"]).mean(numeric_only=True).reset_index()
            subj["Session"] = "all"
            for c in ("D1", "D2"):
                lk = summary(by_dataset(subj, SYSTEM, c, V48["v47"]))
                mine = summary(by_dataset(v1, SYSTEM, c, V48["v47"]))
                rows.append({"Comparison": f"v4.7.2 locked rows, {c} (all sessions, 10 replicates)", "Locked_pp": lk["Estimate_pp"],
                             "Locked_N": lk["N"], "V48_pp": mine["Estimate_pp"], "V48_N": mine["N"],
                             "Note": "v4.8: first session, 3 replicates (different averaging)"})
    dev46 = v46.V46["development"]
    dev47 = v47.V47["development"]
    for c, k in (("D1b", "H1"), ("D2b", "H2")):
        mine = summary(by_dataset(v3, SYSTEM, c, v46_ds))
        rows.append({"Comparison": f"development estimate of v4.6 (v4.5 Part B, session 2, N 123), {c} dataset-weighted",
                     "Locked_pp": dev46[k]["dataset_weighted"], "Locked_N": 123,
                     "V48_pp": mine["Estimate_pp"], "V48_N": mine["N"],
                     "Note": "development estimate, not a test result; v4.8: the six v4.6 datasets"})
    for c, k in (("D1", "H1"), ("D2", "H2")):
        mine = summary(by_dataset(v1, SYSTEM, c, V48["v47"]))
        rows.append({"Comparison": f"development estimate of v4.7 (v4.6 session 1), {c} dataset-weighted",
                     "Locked_pp": dev47[k]["dataset_weighted"], "Locked_N": dev47[k].get("n", np.nan),
                     "V48_pp": mine["Estimate_pp"], "V48_N": mine["N"],
                     "Note": "development estimate, not a test result; v4.8: the v4.7 datasets, first session"})
    return pd.DataFrame(rows)


def g1_table(arms):
    if arms is None or len(arms) == 0 or "P1_SD" not in arms.columns:
        return pd.DataFrame()
    a = arms.copy()
    a["P1_SD"] = a["P1_SD"].astype(float)
    g = a.groupby(["Model", "Arm"])
    out = g.agg(Rows=("P1_SD", "size"), G1_Rows=("P1_SD", lambda x: int((x < float(V48["g1_min_sd"])).sum())),
                G1b_Rows=("P1_SD", lambda x: int((x < float(V48["g1b_min_sd"])).sum())), Min_P1_SD=("P1_SD", "min"))
    return out.reset_index()


def g2_table(health):
    if health is None or len(health) == 0 or "Clamp_Share" not in health.columns:
        return pd.DataFrame()
    h = health.copy()
    h["Clamp_Share"] = h["Clamp_Share"].astype(float)
    lim = float(V48["g2"]["flag_share"])
    g = h.groupby(["Dataset", "Session"])
    out = g.agg(Subject_Sessions_x_Replicates=("Clamp_Share", "size"), Median_Share=("Clamp_Share", "median"),
                Max_Share=("Clamp_Share", "max"), Above_50pct=("Clamp_Share", lambda x: int((x > 0.5).sum())),
                Above_90pct=("Clamp_Share", lambda x: int((x > lim).sum())))
    return out.reset_index()


def flow_table(preflight, arms):
    rows = []
    ss = (preflight or {}).get("subjects")
    ev_n = {}
    if arms is not None and len(arms):
        for (ds, ses), d in arms.groupby(["Dataset", "Session"]):
            ev_n[(ds, str(ses))] = int(d["Subject"].nunique())
    if ss is not None and len(ss):
        for (ds, ses), d in ss.groupby(["Dataset", "Session"], sort=False):
            eb = d["Excluded_By"].fillna("").astype(str)
            use = d["Usable"].astype(str) == "True" if "Usable" in d.columns else eb == ""
            exc = d[eb != ""]
            no1 = d[(eb == "") & ~use]
            text = [f"sub-{int(r.Subject)} {r.Excluded_By} ({r.Reason})" for r in exc.itertuples()] + \
                   [f"sub-{int(r.Subject)} (session 1 excluded)" for r in no1.itertuples()]
            rows.append({"Dataset": ds, "Session": str(ses), "Decision": d["Dataset_Decision"].iloc[0],
                         "Decision_Reason": str(d["Dataset_Reason"].fillna("").iloc[0]) if "Dataset_Reason" in d.columns else "",
                         "Available": int(len(d)), "Usable": int(use.sum()),
                         "Evaluated": ev_n.get((ds, str(ses)), 0),
                         "Excluded": "; ".join(text)[:2000],
                         "Calibration_Trials_Median": float(d["Calibration_Trials"].median()),
                         "Block_Length_Median": float(d["Block_Length"].median()) if "Block_Length" in d.columns else np.nan,
                         "Runs_z_Median": float(d["Runs_z"].median())})
    else:
        for (ds, ses), n in ev_n.items():
            rows.append({"Dataset": ds, "Session": ses, "Evaluated": n})
    return pd.DataFrame(rows)


def run_analysis(tables, man472, preflight=None, locked=None, smoke_run=False):
    arms, health = tables.get("arms"), tables.get("health")
    sv = session_values(arms)
    if len(sv) == 0:
        return {"session_values": sv}
    v1, v3 = q1_values(sv, man472), q3_values(sv)
    s, d = summary_tables(v1, v3)
    res = {"session_values": sv, "summary": s, "datasets": d, "arms": arm_table(v1, v3),
           "sys_vs_comp": system_vs_comparator(v1, v3), "g1": g1_table(arms), "g2": g2_table(health),
           "flow": flow_table(preflight, arms)}
    res["sensitivity"] = sensitivity(v1, v3, flags(preflight, arms, health))
    res["locked"] = vs_locked(v1, v3, None if smoke_run else locked)
    return res
