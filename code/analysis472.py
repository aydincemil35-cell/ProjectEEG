"""
ProjectEEG v4.7.2 - tests and descriptive analyses on the corrected data (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md,
section 5; docs/CONFIRMATORY_PLAN_V47.md sections 4-6 unchanged).

The tests, intervals and descriptive tables are those of analysis47.run_analysis (release 4.7.1), called unchanged on the
v4.7.2 units and manifest; their decisions are the confirmatory decisions of v4.7. Added here:
- S1-S3 (descriptive): the H1 and H2 estimates without (S1) every subject that had a duplicated session (from the R3 pairs
  of the manifest), (S2) the subject-sessions that hold a trial above 5,000 microvolts, (S3) the subject-sessions flagged by
  G1 (only if there are any). Removed from evaluation only: a subject's value is the mean over its remaining sessions. The
  sign-flip p printed with them (same test, seeds and margin) is descriptive, not a decision.
- G1 (constant output), G2 (ReEig clamp share), G3 (networks loaded from the new caches): tables, no rule.
- the data rules R1-R4 as recorded in data/v472_manifest.json, and the locked 4.7.1 results beside the 4.7.2 ones.
"""
import numpy as np
import pandas as pd

import stats as st
import analysis47 as an47
from v47_settings import V47
from v472_settings import V472

SYSTEM = an47.SYSTEM
TESTS = V47["tests"]
TABLE_NAMES = {k: v.replace("V47_", "V472_", 1) for k, v in an47.TABLE_NAMES.items()}
TABLE_NAMES.update({"s_rows": "V472_sensitivity_S1_S3", "g1": "V472_G1_constant_output", "g1_models": "V472_G1_by_model",
                    "g2": "V472_G2_clamp_share", "g3": "V472_G3_cache", "locked_vs_corrected": "V472_locked_vs_corrected",
                    "r1": "V472_R1_scale", "raw_check": "V472_R1_raw_check", "r2": "V472_R2_scale_gate",
                    "r3": "V472_R3_pairs", "spikes": "V472_spike_trials"})


def _set(rows):
    return {tuple(x) for x in rows}


def s1_subjects(man):
    """(dataset, subject) of every subject with a session in an R3 pair."""
    out = set()
    for p in ((man or {}).get("r3") or {}).get("pairs", []):
        if p.get("band") == "duplicate":
            out.add((p["a"][0], int(p["a"][1])))
            out.add((p["b"][0], int(p["b"][1])))
    return out


def s2_sessions(man):
    return {(k[0], int(k[1]), k[2]) for k in (((man or {}).get("spikes") or {}).get("subject_sessions") or [])}


def s3_sessions(subjects):
    if subjects is None or len(subjects) == 0 or "G1_Flag" not in subjects.columns:
        return set()
    f = subjects[subjects["G1_Flag"].fillna(False).astype(bool)]
    return {(d, int(s), ses) for d, s, ses in zip(f["Dataset"], f["Subject"], f["Session"])}


def _values(sv_ses, test_set, col, drop_subjects=(), drop_sessions=()):
    d = sv_ses
    if len(d) and (drop_subjects or drop_sessions):
        ks = set(drop_subjects)
        kss = set(drop_sessions)
        keep = [((ds, int(s)) not in ks) and ((ds, int(s), ses) not in kss)
                for ds, s, ses in zip(d["Dataset"], d["Subject"], d["Session"])]
        d = d[np.asarray(keep, dtype=bool)]
    sv = an47.subject_table(d)
    return an47.values_by_dataset(sv, SYSTEM, col, test_set)


def s_row(code, label, vals, removed):
    t = TESTS[code]
    shift = float(t["shift_pp"])
    row = {"Hypothesis": code, "Analysis": label, "Removed": removed}
    vals = {k: v for k, v in vals.items() if len(v)}
    if not vals:
        return dict(row, K=0, N=0)
    row.update(an47._summary(vals))
    if len(vals) >= int(TESTS["min_datasets"]):
        sf = st.signflip_test([v + shift for v in vals.values()], "dataset", n_flips=int(TESTS["n_flips"]), seed=int(t["seed"]))
        row["p_one_sided_descriptive"] = sf["p_one_sided"]
    for ds, v in vals.items():
        row[f"N_{ds}"] = int(len(v))
        row[f"Mean_{ds}"] = float(np.mean(v))
    return row


def sensitivity_s(sv_ses, subjects, man):
    test_set = list((man or {}).get("test_set", []))
    s1, s2, s3 = s1_subjects(man), s2_sessions(man), s3_sessions(subjects)
    rows = []
    for code, col in (("H1", "D1"), ("H2", "D2")):
        rows.append(s_row(code, "primary (all evaluated subject-sessions; for reference)", _values(sv_ses, test_set, col), "-"))
        rows.append(s_row(code, "S1: without every subject that had a duplicated session",
                          _values(sv_ses, test_set, col, drop_subjects=s1),
                          "; ".join(f"{d} {s}" for d, s in sorted(s1)) or "none"))
        rows.append(s_row(code, "S2: without the subject-sessions holding a trial above 5,000 microvolts",
                          _values(sv_ses, test_set, col, drop_sessions=s2),
                          "; ".join(f"{d} {s} {ses}" for d, s, ses in sorted(s2)) or "none"))
        if s3:
            rows.append(s_row(code, "S3: without the subject-sessions flagged by G1 (constant output)",
                              _values(sv_ses, test_set, col, drop_sessions=s3),
                              "; ".join(f"{d} {s} {ses}" for d, s, ses in sorted(s3))))
        else:
            rows.append({"Hypothesis": code, "Analysis": "S3: without the subject-sessions flagged by G1 (constant output)",
                         "Removed": "none flagged: not computed"})
    return pd.DataFrame(rows)


def g1_tables(arms, subjects):
    lim = float(V472["g1"]["min_sd"])
    t1 = pd.DataFrame()
    if subjects is not None and len(subjects) and "G1_Flag" in subjects.columns:
        s = subjects[subjects["Included"].astype(bool)].copy()
        s["G1_Flag"] = s["G1_Flag"].fillna(False).astype(bool)
        g = s.groupby(["Dataset", "Session"])
        t1 = pd.DataFrame({"Subject_Session_Replicates": g.size(), "Flagged": g["G1_Flag"].sum(),
                           "Smallest_P1_SD": g["G1_Min_P1_SD"].min()}).reset_index()
        fl = s[s["G1_Flag"]]
        t1["Flagged_Subjects"] = [", ".join(str(int(x)) for x in sorted(fl.loc[(fl["Dataset"] == d) & (fl["Session"] == ss),
                                                                                "Subject"].unique()))
                                  for d, ss in zip(t1["Dataset"], t1["Session"])]
    t2 = pd.DataFrame()
    if arms is not None and len(arms) and "P1_SD" in arms.columns:
        g = arms.groupby(["Model", "Arm"])
        t2 = pd.DataFrame({"Rows": g.size(), "Rows_Below_1e-6": g["P1_SD"].apply(lambda x: int((x.astype(float) < lim).sum())),
                           "Smallest_P1_SD": g["P1_SD"].min(), "Median_P1_SD": g["P1_SD"].median()}).reset_index()
    return t1, t2


def g2_table(training, subjects):
    if training is None or len(training) == 0 or "Clamp_Share" not in training.columns:
        return pd.DataFrame()
    g = training.groupby(["Dataset", "Session"])
    out = pd.DataFrame({"Folds": g.size(), "Fold_Share_Median": g["Clamp_Share"].median(),
                        "Fold_Share_Max": g["Clamp_Share"].max(),
                        "Folds_Flagged": g["G2_Flag"].apply(lambda x: int(x.astype(bool).sum()))}).reset_index()
    if subjects is not None and len(subjects) and "Clamp_Share" in subjects.columns:
        sg = subjects.groupby(["Dataset", "Session"])
        sub = pd.DataFrame({"Test_Subject_Session_Replicates": sg.size(), "Subject_Share_Max": sg["Clamp_Share"].max(),
                            "Subject_Sessions_Flagged": sg["G2_Flag"].apply(lambda x: int(x.astype(bool).sum()))}).reset_index()
        out = out.merge(sub, on=["Dataset", "Session"], how="left")
    return out


def g3_table(training):
    if training is None or len(training) == 0:
        return pd.DataFrame()
    g = training.groupby(["Dataset", "Session"])
    out = pd.DataFrame({"Folds": g.size(), "TSMNet_From_Cache": g["From_Cache"].apply(lambda x: int(x.astype(bool).sum()))}).reset_index()
    if "DANN_From_Cache" in training.columns:
        out["EEGNet_DANN_From_Cache"] = g["DANN_From_Cache"].apply(lambda x: int(x.astype(bool).sum())).to_numpy()
    return out


def locked_vs_corrected(tests, test_ds):
    L = V472["locked_471"]
    rows = []
    t = tests.set_index("Hypothesis") if tests is not None and len(tests) else pd.DataFrame()
    for code in ("H1", "H2"):
        lk = L[code]
        r = t.loc[code] if code in t.index else {}
        p = r.get("p_one_sided") if len(t) else None
        rows.append({"Hypothesis": code, "Dataset": "test set (mean of dataset means)",
                     "Locked_4.7.1_K_N": f"{lk['K']} / {lk['N']}", "Locked_4.7.1_Estimate_pp": lk["estimate"],
                     "Locked_4.7.1_CI": f"[{lk['ci'][0]:+.2f}, {lk['ci'][1]:+.2f}]", "Locked_4.7.1_p": lk["p"],
                     "Locked_4.7.1_Decision": lk["decision"],
                     "Corrected_4.7.2_K_N": f"{r.get('K_Datasets', '-')} / {r.get('N_Subjects', '-')}" if len(t) else "-",
                     "Corrected_4.7.2_Estimate_pp": r.get("Estimate_pp") if len(t) else np.nan,
                     "Corrected_4.7.2_CI": (f"[{r.get('CI95_Lo'):+.2f}, {r.get('CI95_Hi'):+.2f}]"
                                            if len(t) and pd.notna(r.get("CI95_Lo")) else "-"),
                     "Corrected_4.7.2_p": (f"{p:.5f}" if p is not None and pd.notna(p) else "-"),
                     "Corrected_4.7.2_Decision": r.get("Decision") if len(t) else "-"})
    td = test_ds.set_index(["Hypothesis", "Dataset"]) if test_ds is not None and len(test_ds) else pd.DataFrame()
    for ds, v in L["per_dataset"].items():
        for code, col in (("H1", "D1"), ("H2", "D2")):
            have = td.loc[(code, ds)] if len(td) and (code, ds) in td.index else None
            rows.append({"Hypothesis": code, "Dataset": ds, "Locked_4.7.1_K_N": f"- / {v['N']}",
                         "Locked_4.7.1_Estimate_pp": v[col],
                         "Corrected_4.7.2_K_N": f"- / {int(have['N'])}" if have is not None else "-",
                         "Corrected_4.7.2_Estimate_pp": float(have["Mean_pp"]) if have is not None else np.nan})
    return pd.DataFrame(rows)


def data_tables(man):
    man = man or {}
    r1 = pd.DataFrame([{"Dataset": ds, "Subject_Sessions": d.get("subject_sessions"), "Rescaled": d.get("rescaled"),
                        "Median_SD_Before_Min": (d.get("median_sd_before") or [np.nan, np.nan])[0],
                        "Median_SD_Before_Max": (d.get("median_sd_before") or [np.nan, np.nan])[1],
                        "Median_SD_After_Min": (d.get("median_sd_after") or [np.nan, np.nan])[0],
                        "Median_SD_After_Max": (d.get("median_sd_after") or [np.nan, np.nan])[1]}
                       for ds, d in ((man.get("r1") or {}).get("datasets") or {}).items()])
    rc = man.get("raw_check") or {}
    raw = pd.DataFrame([{"Dataset": it.get("dataset"), "Subject": it.get("subject"), "Session": it.get("session"),
                         "Factor": it.get("factor"), "Expected_Factor": it.get("expected_factor"), "Trials": it.get("trials"),
                         "Max_Abs_Diff_SD": it.get("max_abs_diff_sd"), "Diag_vs_4.7.1_File_SD": it.get("diag_vs_471_file_sd"),
                         "Files": len(it.get("files") or []),
                         "Bytes": int(sum(f.get("bytes", 0) for f in (it.get("files") or []))),
                         "Sizes_Equal_Listing": all(not f.get("size_differs") for f in (it.get("files") or [])),
                         "Status": it.get("status"), "Reason": it.get("reason", "")} for it in rc.get("items", [])])
    r2 = pd.DataFrame([dict(Dataset=ds, Subject_Sessions=d.get("subject_sessions"), Min_uV=d.get("min"), Max_uV=d.get("max"),
                            Ratio=d.get("ratio"), Expected_Range=str(d.get("expected_range")),
                            Expected_Ratio=d.get("expected_ratio"), Passed=d.get("passed"))
                       for ds, d in ((man.get("r2") or {}).get("datasets") or {}).items()])
    r3 = pd.DataFrame([{"Source": p.get("source"), "A": " ".join(str(x) for x in p["a"]), "B": " ".join(str(x) for x in p["b"]),
                        "Trials_A": p["trials_a"], "Trials_B": p["trials_b"], "m": p["m"], "Shorter": p["shorter_trials"],
                        "Max_r": p["max_r"], "Band": p["band"]} for p in ((man.get("r3") or {}).get("pairs") or [])])
    sp = pd.DataFrame([{"Dataset": s["dataset"], "Subject": s["subject"], "Session": s["session"], "Trial": s["trial"],
                        "Max_Abs_uV": s["max_abs_uV"]} for s in ((man.get("spikes") or {}).get("trials") or [])])
    return {"r1": r1, "raw_check": raw, "r2": r2, "r3": r3, "spikes": sp}


def run_analysis(arms, subjects, man, training=None):
    res = an47.run_analysis(arms, subjects, man, training)
    res["s_rows"] = sensitivity_s(res["session_values"], subjects, man)
    res["g1"], res["g1_models"] = g1_tables(arms, subjects)
    res["g2"] = g2_table(training, subjects)
    res["g3"] = g3_table(training)
    res["locked_vs_corrected"] = locked_vs_corrected(res["tests"], res["test_datasets"])
    res.update(data_tables(man))
    return res
