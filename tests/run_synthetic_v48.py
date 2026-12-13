"""End-to-end test of the v4.8 descriptive analysis on synthetic project folders (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v48.py [--smoke] [--keep]

default   four synthetic earlier project folders (tests/synthetic_v48.py: v4.4, v4.5, v4.6, v4.7 layouts with known data
          problems), 'locked' tables computed with the earlier releases' own units (unit46, unit472), the real 4.8.0
          inventory on these folders, then main.py --v48-import and main.py --v48 with stand-in networks
          (tests/fake_dann, tests/fake_partb) and 3 replicates. CONFIG V48 is pointed at the synthetic datasets and its hash
          re-frozen in the test. Stage V cannot match v4.1 on synthetic data: --continue-on-difference. git is replaced by a
          stand-in (the test must not depend on the folder it runs in).
--smoke   main.py --v48 --smoke on synthetic session-1 checkpoints (8 subjects): stand-in session 2 and v4.7 data, one
          replicate, every kind of unit.

Checks: the import copies only files whose SHA-256 is the inventory's (a byte-identical copy is not imported twice),
writes its record only when complete and changes nothing in the source folders; --v48 stops without the import, when the
plan is not seen as committed and pushed, and when the preflight differs from the plan's lists (no lock in each case);
report-only refuses a folder without a lock; the preflight finds every planted problem and nothing else; Stage R and the
full reproduction check equal the rows of the earlier units (unit46 for the two-session unit, unit472 for the v4.7 data);
a second run reloads every unit; excluded subject-sessions are not evaluated; every evaluated subject-session has the six
systems x every arm of its session in every replicate with P1_SD; Q1 (first session; v4.7 rule), Q2 groups, Q3 and the
sensitivity rows are recomputed independently from V48_arms; the small-K rule; Part B is reported without a stop; the
completeness gate catches a NaN Brier score; the lock refuses changed settings; a Stage R difference stops the run before
any other unit and --v48-skip-git-check is recorded as not verified; report sections and the zip of release 4.8.1.
"""
import os
import sys
import json
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import synthetic_v48 as S  # noqa: E402

NOT_PUSHED = {"ok": False, "head": "0123abc", "reason": "the last commit is not on a remote branch (not pushed, or not fetched)",
              "plan_tracked": True, "plan_clean": True, "remote_branches": [], "pushed": False, "uncommitted": []}
PUSHED = dict(NOT_PUSHED, ok=True, reason="", remote_branches=["origin/main"], pushed=True, head="89ab0123")


def read(res_dir, name):
    return pd.read_csv(os.path.join(res_dir, "tables", f"{name}.csv"))


def run_inventory(base, folders):
    """The 4.8.0 inventory on the synthetic folders (candidates of the test); returns the folder that holds its table."""
    import copy
    import inventory48
    import v48_settings as v8
    inv_root = os.path.join(base, "ProjectEEG_v4.8_inventory")
    config.set_paths(results_root=os.path.join(inv_root, "results_v48"), data_root=os.path.join(inv_root, "_data"),
                     cache_root=os.path.join(inv_root, "_cache"))
    old = copy.deepcopy(v8.V48I)
    v8.V48I["candidates"] = dict(S.INVENTORY_CANDIDATES)
    v8.V48I["sources"]["v47_datasets"] = ["XEnvGraz"]
    try:
        code = inventory48.run_inventory(folders)
    finally:
        v8.V48I.clear()
        v8.V48I.update(old)
    assert code == 0, f"inventory exit {code}"
    files = pd.read_csv(os.path.join(inv_root, "results_v48", "tables", "V48I_files.csv"), dtype=str, keep_default_na=False)
    assert (files["status"].str.startswith("ok (copy")).sum() == 1, files[["kind", "dataset", "folder", "status"]]
    return inv_root, os.path.join(inv_root, "results_v48", "tables", "V48I_files.csv")


def system_values(arms, contrast, sessions):
    """{dataset: subject values} of the system: per subject-session the mean over replicates of 100 x (a - b)."""
    import v48_settings as v8
    from v46_settings import V46
    a, b = v8.V48["contrasts"][contrast]
    s = arms[arms["Model"] == V46["system"]["name"]].copy()
    s["Session"] = s["Session"].astype(str)
    piv = s.pivot_table(index=["Dataset", "Subject", "Session", "Replicate"], columns="Arm", values="BAcc")
    d = (100.0 * (piv[a] - piv[b])).groupby(level=["Dataset", "Subject", "Session"]).mean()
    out = {}
    for (ds, sub, ses), v in d.items():
        if sessions(ds, int(sub), ses):
            out.setdefault(ds, []).append(float(v))
    return {k: np.array(v) for k, v in out.items()}


def check_outputs(res_dir, locked_rows):
    import v48_settings as v8
    from v46_settings import V46
    V = v8.V48
    arms, subj = read(res_dir, "V48_arms"), read(res_dir, "V48_subjects")
    arms["Session"] = arms["Session"].astype(str)
    systems = set(V46["models"]) | {V46["system"]["name"], V46["comparator"]["name"]}
    # evaluated subject-sessions: excluded ones are not, flagged ones are
    have = set(zip(arms["Dataset"], arms["Session"], arms["Subject"].astype(int)))
    gone = {(d, s, int(n)) for d, s, n, _ in V["expected"]["excluded"]} | {("XEnvGraz", "ses-01", 6), ("Lee2019_MI", "2", 6)}
    assert not (gone & have), gone & have
    assert {("Dreyer2023", "1", 4), ("Dreyer2023", "1", 1), ("Lee2019_MI", "2", 2), ("Batista2022", "1", 1)} <= have
    assert not set(arms["Dataset"]) & {"BNCI2014_001", "Yang2025"}
    n = {f"{d}|{s}": g["Subject"].nunique() for (d, s), g in arms.groupby(["Dataset", "Session"])}
    assert n == V["expected"]["n"], n
    for (ds, ses, rep, sub), d in arms.groupby(["Dataset", "Session", "Replicate", "Subject"]):
        want = V["arms_s2"] if ses == "2" else V["arms_s1"]
        assert set(d["Model"]) == systems and len(d) == len(systems) * len(want) and set(d["Arm"]) == set(want), (ds, ses, rep, sub)
    assert sorted(arms["Replicate"].unique()) == [1, 2, 3]
    assert arms["P1_SD"].notna().all() and np.isfinite(arms["BAcc"]).all() and np.isfinite(arms["Brier"]).all()
    assert {"Clamp_Share", "G2_Flag"} <= set(read(res_dir, "V48_health").columns)
    cold = subj[subj["Dataset"] == "Dreyer2023"]
    assert {"G1_Min_P1_SD", "G1_Flag", "Runs_z"} <= set(subj.columns) and cold["G1_Min_P1_SD"].notna().all()
    assert {"Clamp_Share", "G2_Flag", "Min_Eigenvalue"} <= set(read(res_dir, "V48_tsmnet_diagnostics").columns)
    # the two-session unit's rows of Pan2025 and the v4.7.2 unit's rows equal the earlier units' rows
    for ds, ses, lk, keys in (("Pan2025", None, locked_rows["v46"], ["Dataset", "Replicate", "Subject", "Session", "Model", "Arm"]),
                              ("XEnvGraz", "all", locked_rows["v472"], ["Dataset", "Session", "Replicate", "Subject", "Model", "Arm"])):
        a = arms[arms["Dataset"] == ds].copy()
        b = lk.copy()
        for k in keys:
            a[k], b[k] = a[k].astype(str), b[k].astype(str)
        m = a.merge(b, on=keys, suffixes=("", "_l"))
        assert len(m) == len(a) == len(b), (ds, len(m), len(a), len(b))
        assert np.max(np.abs(m["BAcc"] - m["BAcc_l"])) <= 1e-12 and np.max(np.abs(m["Brier"] - m["Brier_l"])) <= 1e-12
    for t in ("V48_stage_r", "V48_reproduction"):
        assert read(res_dir, t)["Ok"].all(), t
    # Q1 recomputed: first session (session 1; v4.7: ses-01 or the earlier usable session)
    first = {("XEnvGraz", 3): "ses-02", ("XEnvGraz", 6): "ses-02"}

    def is_first(ds, sub, ses):
        if ds in V["v47"]:
            return ses == first.get((ds, sub), "ses-01")
        return ses == "1"
    summ = read(res_dir, "V48_summary")
    analysed = [d for g in V["groups"].values() for d in g]
    for c in V["q1_contrasts"]:
        vals = system_values(arms, c, is_first)
        assert sorted(vals) == sorted(set(analysed) | {"Batista2022", "Alawieh2025"}), sorted(vals)
        assert {k: len(v) for k, v in vals.items() if k in analysed} == V["expected"]["q1_n"]
        r = summ[(summ["Question"] == "Q1") & (summ["Scope"] == "all") & (summ["Model"] == V46["system"]["name"])
                 & (summ["Contrast"] == c)].iloc[0]
        est = float(np.mean([vals[d].mean() for d in analysed]))
        x = np.round(np.concatenate([vals[d] for d in analysed]), 9)
        assert abs(r["Estimate_pp"] - est) < 1e-9 and int(r["N"]) == len(x) and int(r["K"]) == 4, (c, r["Estimate_pp"], est)
        assert abs(r["Share_Below_m2_pct"] - 100.0 * np.mean(x < -2.0)) < 1e-9
        assert abs(r["Subject_Weighted_pp"] - float(np.mean(x))) < 1e-6
        assert np.isfinite(r["RE_PI_Lo"]) and np.isfinite(r["RE_HKSJ_CI_Lo"]) and r["Small_K"] == "all statistics"
        # Q2: development K = 2 (no HKSJ, no PI), the other groups K = 1 (dataset values only)
        q2 = summ[(summ["Question"] == "Q2") & (summ["Model"] == V46["system"]["name"]) & (summ["Contrast"] == c)].set_index("Scope")
        dv = q2.loc["development"]
        assert int(dv["K"]) == 2 and np.isfinite(dv["Estimate_pp"]) and np.isfinite(dv["RE_pp"])
        assert np.isnan(dv["RE_HKSJ_CI_Lo"]) and np.isnan(dv["RE_PI_Lo"])
        assert abs(dv["Estimate_pp"] - float(np.mean([vals[d].mean() for d in ("Dreyer2023", "Lee2019_MI")]))) < 1e-9
        for g in ("first tested in v4.4", "first tested in v4.7"):
            assert int(q2.loc[g, "K"]) == 1 and np.isnan(q2.loc[g, "Estimate_pp"]), g
    # Q3: session 2 of the two-session datasets, K = 2
    for c in V["q3_contrasts"]:
        vals = system_values(arms, c, lambda ds, sub, ses: ses == "2")
        r = summ[(summ["Question"] == "Q3") & (summ["Scope"] == "all") & (summ["Model"] == V46["system"]["name"])
                 & (summ["Contrast"] == c)].iloc[0]
        assert abs(r["Estimate_pp"] - float(np.mean([v.mean() for v in vals.values()]))) < 1e-9 and int(r["K"]) == 2
        assert np.isnan(r["RE_PI_Lo"]) and r["Small_K"].startswith("K = 2")
    # sensitivity rows: S1 (spikes), S4 (repeated trials), S5 (apart added), S6 (one dataset left out)
    sens = read(res_dir, "V48_sensitivity")
    vals = system_values(arms, "D1", is_first)
    q = sens[(sens["Question"] == "Q1") & (sens["Contrast"] == "D1")].set_index("Analysis")

    def est_without(drop):
        out = []
        for d in analysed:
            v = vals[d]
            if d == "Dreyer2023":
                subs = sorted(arms[(arms["Dataset"] == d)]["Subject"].astype(int).unique())
                v = np.array([x for s, x in zip(subs, v) if s not in drop])
            out.append(v.mean())
        return float(np.mean(out))
    s1 = q.loc["S1 without the subject-sessions with a trial above 5,000 uV"]
    assert s1["Removed"] == "Dreyer2023 1 sub-1" and abs(s1["Estimate_pp"] - est_without({1})) < 1e-9, s1["Removed"]
    s4 = q.loc["S4 without the subject-sessions with repeated-trial flags"]
    assert s4["Removed"] == "Dreyer2023 1 sub-4" and abs(s4["Estimate_pp"] - est_without({4})) < 1e-9
    s5 = q.loc["S5 with Batista2022 and Alawieh2025 added"]
    assert int(s5["K"]) == 6 and abs(s5["Estimate_pp"] - float(np.mean([v.mean() for v in vals.values()]))) < 1e-9
    assert int(q.loc["S6 without Pan2025", "K"]) == 3
    q3 = sens[(sens["Question"] == "Q3") & (sens["Contrast"] == "D1b")].set_index("Analysis")
    assert q3.loc["S1 without the subject-sessions with a trial above 5,000 uV", "Removed"] == "Lee2019_MI 2 sub-2"
    # 4.8.2: S5 only for Q1, S7 only where Ma2022 is in the set (no row equal to 'main' under another name)
    assert "S5 with Batista2022 and Alawieh2025 added" not in q3.index and "S7 without Ma2022" not in q3.index
    assert ("S7 without Ma2022" in q.index) == ("Ma2022" in analysed)
    # 4.8.2: the datasets reported apart (plan 3.2, 3.3): own summary (K = 2) and dataset rows, never in the main means
    apart = ["Batista2022", "Alawieh2025"]
    for c in V["q1_contrasts"]:
        va = system_values(arms, c, is_first)
        ra = summ[(summ["Question"] == "Q1") & (summ["Scope"] == "reported apart") & (summ["Model"] == V46["system"]["name"])
                  & (summ["Contrast"] == c)].iloc[0]
        assert int(ra["K"]) == 2 and ra["Datasets"] == ";".join(apart) and int(ra["N"]) == sum(len(va[d]) for d in apart)
        assert abs(ra["Estimate_pp"] - float(np.mean([va[d].mean() for d in apart]))) < 1e-9 and np.isnan(ra["RE_PI_Lo"])
    dv = read(res_dir, "V48_dataset_values")
    da = dv[(dv["Scope"] == "reported apart") & (dv["Model"] == V46["system"]["name"]) & (dv["Contrast"] == "D1")]
    assert sorted(da["Dataset"]) == sorted(apart) and not set(apart) & set(dv[dv["Scope"] == "all"]["Dataset"])
    for d in apart:
        assert abs(float(da[da["Dataset"] == d]["Mean_pp"].iloc[0]) - vals[d].mean()) < 1e-9
    am = read(res_dir, "V48_arm_means")
    assert (am["Question"] == "Q1 reported apart").sum() == len(systems) * len(V["arms_s1"]) * 2
    assert not any(f"DS_{d}" in am.columns and am[am["Question"] == "Q1"][f"DS_{d}"].notna().any() for d in apart)
    svc = read(res_dir, "V48_system_vs_comparator")
    assert (svc["Question"] == "Q1 reported apart").sum() == len(V["arms_s1"])
    # 4.8.2: Reference_Drift / Session_Shift are not reported (plan 7): not in V48_subjects.csv
    subj = read(res_dir, "V48_subjects")
    assert len(subj) and not [c for c in subj.columns if c.startswith(("Reference_Drift", "Session_Shift"))], list(subj.columns)
    # Part B: reported, no stop; Stieger2021 not comparable
    pb = read(res_dir, "V48_partb_comparison").set_index("Check")
    lee = pb.loc["v4.5 Part B Lee2019_MI (reported, no stop)"]
    lb = locked_rows["v46"]
    n6 = int(((lb["Subject"] == 6) & lb["Model"].isin(systems)).sum())       # Lee2019_MI sub-6 excluded here (R6)
    assert int(lee["Missing"]) == n6 > 0 and int(lee["Extra"]) == 0 and not bool(lee["Ok"]) and lee["Max_Abs_Diff_BAcc"] > 0
    assert "not comparable" in pb.loc["v4.5 Part B Stieger2021", "Note"]
    # preflight tables
    pre = read(res_dir, "V48_preflight_check")
    assert pre["Ok"].all() and len(pre) >= 9
    dec = read(res_dir, "V48_preflight_datasets").drop_duplicates("Dataset").set_index("Dataset")["Decision"].to_dict()
    assert dec == {"Dreyer2023": "analysed", "Yang2025": "not analysed", "Lee2019_MI": "analysed",
                   "BNCI2014_001": "not analysed", "Batista2022": "apart (O2)", "Pan2025": "analysed",
                   "Alawieh2025": "apart (design)", "XEnvGraz": "analysed"}, dec
    flow = read(res_dir, "V48_subject_flow")
    assert int(flow[(flow["Dataset"] == "Dreyer2023")]["Evaluated"].iloc[0]) == 6
    f2 = flow[(flow["Dataset"] == "Lee2019_MI") & (flow["Session"].astype(str) == "2")].iloc[0]
    assert int(f2["Usable"]) == int(f2["Evaluated"]) == 5 and "sub-6 (session 1 excluded)" in f2["Excluded"], f2.to_dict()
    lk = read(res_dir, "V48_vs_locked")
    assert lk["Comparison"].str.contains("development estimate").sum() == 4
    assert lk["V48_N"].notna().all() and (lk["V48_N"] > 0).all(), lk[["Comparison", "V48_N"]]
    for t in ("V48_session_values", "V48_dataset_values", "V48_arm_means", "V48_system_vs_comparator", "V48_G1_by_model",
              "V48_G2_clamp_share", "V48_completeness", "V48_spike_trials", "V48_preflight_pairs", "V48_timing"):
        assert len(read(res_dir, t)), t
    assert read(res_dir, "V48_completeness")["Ok"].all()
    rep = open(os.path.join(res_dir, "reports", "V48_REPORT.md"), encoding="utf-8").read()
    for txt in ("## A. Checks", "## B. Reproduction", "## C. Q1 and Q2", "## D. Q3", "## E. Members", "## F. Q4",
                "## G. Per dataset", "## H. Arms", "## I. Next to the locked", "## J. Run health", "## K. Subjects",
                "## L. Limitations", "Preflight (plan 3.3): as expected", "HEAD 89ab0123", "v4.5 Part B",
                "evaluation, not on training", "reported apart", "BAcc (%)", "uncommitted files under code/docs/tests",
                "tables/V48_subjects.csv leaves them out"):
        assert txt in rep, txt
    h = rep.split("## H. Arms")[1].split("## I.")[0]
    assert all(f"| {m} |" in h for m in systems), [m for m in systems if f"| {m} |" not in h]
    assert "Reference_Drift and session_shift are not computed" not in rep
    banner = open(os.path.join(res_dir, "logs", "run.log"), encoding="utf-8", errors="replace").read()
    assert f"plan {v8.plan_hash()} | pipeline" in banner, "banner without the v4.8 plan hash"
    assert "$" not in rep and "SMOKE" not in rep
    lock = json.load(open(os.path.join(res_dir, "logs", "v48_lock.json"), encoding="utf-8"))
    assert lock["plan_hash"] == v8.plan_hash() and lock["v48_settings_hash"] == v8.v48_settings_hash()
    assert lock["preflight"] and len(lock["unit_keys"]) == 21
    return {"rows": len(arms), "subject_sessions": len(have)}


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    tmp = tempfile.mkdtemp(prefix="projecteeg_v48_")
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    import main as entry
    import run48
    import v48_settings as v8
    if smoke:
        data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results_smoke_v48")
        config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache_v48"))
        config.ensure_dirs()
        rng = np.random.default_rng(5)
        for ds in ("Dreyer2023", "Lee2019_MI", "Pan2025"):        # as after --v48-import: data/checkpoints
            S.write_checkpoint(tmp, ds, {s: S._subject(rng) for s in range(1, 11)})
        S.write_bnci_to(tmp, n_sub=8, n_tr=60)
        rc = entry.main(["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--v48", "--smoke"])
        assert rc == 0, rc
        rep = open(os.path.join(res_dir, "reports", "V48_REPORT.md"), encoding="utf-8").read()
        assert "SMOKE TEST" in rep and "## C. Q1 and Q2" in rep
        tm = read(res_dir, "V48_timing")
        assert len(tm) == 1 + 2 + 2, len(tm)
        arms = read(res_dir, "V48_arms")
        assert set(arms["Dataset"]) == {"Dreyer2023", "Lee2019_MI", "Pan2025", "XEnvGraz"}, set(arms["Dataset"])
        assert "P1_SD" in arms.columns and arms["P1_SD"].notna().all()
        assert any(f.startswith(f"ProjectEEG_v{config.CODE_RELEASE}_smoke_results") for f in os.listdir(tmp)), os.listdir(tmp)
        print(f" smoke: exit 0, report written, {len(tm)} units")
    else:
        F, facts = S.build_folders(tmp)
        folders = list(F.values())
        locked, locked_rows = S.write_locked(tmp, F)
        inv_root, inv_table = run_inventory(tmp, folders)
        S.patch_settings(facts, S.sha(inv_table), locked)
        sources = folders + [inv_root]
        before = S.tree_hashes(sources)
        data_dir, res_dir = os.path.join(tmp, "run", "data"), os.path.join(tmp, "run", "results_v48")
        base = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--continue-on-difference"]
        checks = {}
        import build48
        # --v48 before the import: stops at the inputs
        run48.git_state = lambda: dict(PUSHED)
        assert entry.main(base + ["--v48"]) == 2
        assert not os.path.exists(os.path.join(res_dir, "logs", "v48_lock.json"))
        # import without the v4.7 folder: not complete, no record
        imp = ["--data-dir", data_dir, "--results-dir", res_dir]
        partial = [a for f in sources if not f.endswith("ProjectEEG_v4.7") for a in ("--v48-import", f)]
        assert entry.main(imp + partial) == 2 and not os.path.exists(build48.record_path())
        full = [a for f in sources for a in ("--v48-import", f)]
        assert entry.main(imp + full) == 0
        rec = build48.load_record()
        assert len(rec["files"]) == 7 + 1 + 1 + 11, len(rec["files"])
        assert entry.main(imp + full) == 0          # again: everything already in place
        assert S.tree_hashes(sources) == before, "the import changed a source folder"
        checks["import_read_only_and_fail_closed"] = True
        # report-only without a lock; plan not pushed
        assert entry.main(base + ["--v48", "--report-only"]) == 2
        run48.git_state = lambda: dict(NOT_PUSHED)
        assert entry.main(base + ["--v48"]) == 2 and not os.path.exists(os.path.join(res_dir, "logs", "v48_lock.json"))
        run48.git_state = lambda: dict(PUSHED)
        # the preflight differs from the plan's lists: stop before the lock
        v8.V48["expected"]["r6_flags"] = []
        S.refreeze()
        assert entry.main(base + ["--v48"]) == 2 and not os.path.exists(os.path.join(res_dir, "logs", "v48_lock.json"))
        pre = read(res_dir, "V48_preflight_check").set_index("Item")
        assert not bool(pre.loc["repeated-trial flags (R6, kept)", "Ok"]) and int(pre["Ok"].sum()) == len(pre) - 1
        v8.V48["expected"]["r6_flags"] = [["Dreyer2023", "1", 4]]
        S.refreeze()
        checks["preflight_stops"] = True
        rc1 = entry.main(base + ["--v48"])
        rc2 = entry.main(base + ["--v48"])
        print(f" exit codes: run {rc1}, resume {rc2}")
        assert rc1 == 0 and rc2 == 0, (rc1, rc2)
        ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
        assert (ul.tail(21)["Status"] == "reloaded").all(), ul.tail(21)
        checks.update(check_outputs(res_dir, locked_rows))
        shutil.copyfile(os.path.join(res_dir, "reports", "V48_REPORT.md"), os.path.join(tmp, "V48_REPORT_full_run.md"))
        assert entry.main(base + ["--v48", "--report-only"]) == 0
        rep_ro = open(os.path.join(res_dir, "reports", "V48_REPORT.md"), encoding="utf-8").read()
        assert "as recorded by the run" in rep_ro and "Stage R: v4.6 Pan2025 replicate 1" in rep_ro, \
            "report-only lost Stage V or Stage R"
        import stages
        tables = {k: stages.load_table(n) for k, n in run48.TABLES.items()}
        tables["arms"].loc[tables["arms"].index[7], "Brier"] = np.nan
        ok, _ = run48.completeness(tables, {})
        assert not ok
        checks["completeness_catches_nan_brier"] = True
        # changed settings (re-frozen): the lock refuses
        v8.V48["harm_pp"] = 3.0
        S.refreeze()
        assert entry.main(base + ["--v48"]) == 2
        v8.V48["harm_pp"] = 2.0
        S.refreeze()
        checks["lock_refuses_changed_settings"] = True
        # new results folder, plan not pushed, --v48-skip-git-check; a locked row differs: Stage R stops before the rest
        res2 = os.path.join(tmp, "run", "results_v48_b")
        run48.git_state = lambda: dict(NOT_PUSHED)
        real = run48.locked_tables

        def changed():
            t = real()
            i = t["V46_arms"].index[(t["V46_arms"]["Dataset"] == "Pan2025") & (t["V46_arms"]["Replicate"] == 1)][0]
            t["V46_arms"].loc[i, "BAcc"] += 0.01
            return t
        run48.locked_tables = changed
        rc5 = entry.main(["--data-dir", data_dir, "--results-dir", res2, "--yes", "--workers", "1", "--continue-on-difference",
                          "--v48", "--v48-skip-git-check"])
        run48.locked_tables = real
        assert rc5 == 2, rc5
        sr = read(res2, "V48_stage_r").set_index("Check")
        assert not bool(sr.loc["Stage R: v4.6 Pan2025 replicate 1", "Ok"]) and bool(sr.loc["Stage R: v4.7.2 XEnvGraz ses-01 replicate 1", "Ok"])
        ul2 = pd.read_csv(os.path.join(res2, "logs", "unit_timings.csv"))
        assert len(ul2[ul2["Stage"] == "V48"]) == 2, ul2
        rep2 = open(os.path.join(res2, "reports", "V48_REPORT.md"), encoding="utf-8").read()
        assert "NOT VERIFIED (--v48-skip-git-check)" in rep2 and "No summaries" in rep2
        assert "**The run STOPPED:** Stage R does not reproduce the locked rows" in rep2
        checks["stage_r_stops_and_skip_git_recorded"] = True
        assert any(f.startswith(f"ProjectEEG_v{config.CODE_RELEASE}_results") for f in os.listdir(os.path.join(tmp, "run"))), \
            os.listdir(os.path.join(tmp, "run"))
        print(" checks:", checks)
    print(f" outputs in {tmp}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("run_synthetic_v48: passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
