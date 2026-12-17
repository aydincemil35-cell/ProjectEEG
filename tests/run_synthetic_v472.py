"""End-to-end test of the v4.7.2 build and analysis on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v472.py [--smoke] [--keep]

default   synthetic 4.7.1-like data (tests/synthetic_v472.py: XEnvGraz and XEnvHybridGraz sub-37..44 stored x 1e6,
          sub-74/75 in microvolts; one exact and one near-duplicate pair; one 6,000 microvolt trial) and a v4.7 manifest;
          main.py --v472-build (raw check replaced by a stub; tests/test_v472_build.py checks the real one), then main.py
          --v472 with stand-in networks and 3 replicates (own settings hash). Stage V cannot match v4.1 on synthetic data:
          --continue-on-difference. git is replaced by a stand-in (the test must not depend on the folder it runs in).
--smoke   main.py --v472 --smoke: stand-in data from a synthetic BNCI2014_001 checkpoint (R1, R3 and the spike list are
          exercised by the stand-in), 2 replicates, every dataset and session.

Checks: --v472 stops when the amendment is not seen as committed and pushed, and runs with --v472-skip-git-check
(recorded as not verified) or with a pushed commit (recorded); report-only refuses a folder without a lock; the run
finishes and a second run reloads every unit; outputs only in results_v472/ (no V47_ table, no V47_REPORT.md); the
excluded duplicate sessions are not evaluated (and their subjects are, with their other session); every evaluated
subject-session has 6 systems x 3 arms in every replicate with P1_SD; H1/H2 recomputed with independent sign-flip code;
S1/S2 rows remove the right subjects/sessions; G1-G3 tables; a NaN Brier score fails the completeness gate; a changed
manifest is refused by the lock; report sections and zip.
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
import synthetic_v472 as sv  # noqa: E402
from run_synthetic_v47 import independent_signflip, write_bnci, _settings  # noqa: E402


def read(res_dir, name):
    return pd.read_csv(os.path.join(res_dir, "tables", f"{name}.csv"))


def check_outputs(res_dir, man):
    from v47_settings import V47
    arms, subj = read(res_dir, "V472_arms"), read(res_dir, "V472_subjects")
    tests = read(res_dir, "V472_confirmatory_tests")
    systems = set(V47["models"]) | {V47["system"]["name"], V47["comparator"]["name"]}
    n_rep = len(V47["replicates"])
    assert not [f for f in os.listdir(os.path.join(res_dir, "tables")) if f.startswith("V47_")], "v4.7 table names in results_v472"
    for (ds, ses, rep, sub), d in arms.groupby(["Dataset", "Session", "Replicate", "Subject"]):
        assert set(d["Model"]) == systems and len(d) == len(systems) * len(V47["arms"]), (ds, ses, rep, sub)
    assert arms["P1_SD"].notna().all()
    gone = {("XEnvHybridGraz", 40, "ses-01"), ("XEnvHybridGraz", 41, "ses-01"), ("Ma2022", 3, "ses-01"), ("Ma2022", 4, "ses-03")}
    have = set(zip(arms["Dataset"], arms["Subject"].astype(int), arms["Session"]))
    assert not (gone & have), gone & have
    assert {("XEnvHybridGraz", 40, "ses-02"), ("Ma2022", 3, "ses-03"), ("Ma2022", 4, "ses-01")} <= have
    n_ses = sum(len(s) * len(se) for s, se, _, _ in sv.SPECS.values()) - len(gone)
    assert subj["Subject"].count() == n_ses * n_rep and {"Clamp_Share", "G1_Flag", "G2_Flag"} <= set(subj.columns)
    assert man["test_set"] == ["XEnvGraz", "Ma2022"], man["test_set"]
    sysa = arms[arms["Model"] == V47["system"]["name"]]
    piv = sysa.pivot_table(index=["Dataset", "Subject", "Session", "Replicate"], columns="Arm", values="BAcc")
    rows = tests.set_index("Hypothesis")
    for code, (a, b, shift, seed) in {"H1": ("ZS_CTTEA", "FT_New", 0.5, 4701), "H2": ("ZS_CTTEA", "ZS_Static", 0.0, 4702)}.items():
        d = 100 * (piv[a] - piv[b])
        per_sub = d.groupby(level=["Dataset", "Subject", "Session"]).mean().groupby(level=["Dataset", "Subject"]).mean()
        arrays = [per_sub.xs(ds, level="Dataset").to_numpy() for ds in man["test_set"]]
        est = float(np.mean([x.mean() for x in arrays]))
        r = rows.loc[code]
        assert abs(r["Estimate_pp"] - est) < 1e-9 and int(r["N_Subjects"]) == sum(map(len, arrays))
        if code == "H1" or rows.loc["H1", "Decision"] == "rejected":
            t_obs, p = independent_signflip([x + shift for x in arrays], int(r["n_flips"]), seed)
            assert abs(p - float(r["p_one_sided"])) < 1e-12, (code, p, r["p_one_sided"])
        # S1 and S2 (descriptive)
        s = read(res_dir, "V472_sensitivity_S1_S3")
        s = s[s["Hypothesis"] == code].set_index("Analysis")
        drop1 = {("Ma2022", 3), ("Ma2022", 4)}
        a1 = [per_sub.xs(ds, level="Dataset") for ds in man["test_set"]]
        a1 = [x[[(ds, int(k)) not in drop1 for k in x.index]].to_numpy() for ds, x in zip(man["test_set"], a1)]
        s1 = s.loc["S1: without every subject that had a duplicated session"]
        assert abs(s1["Estimate_pp"] - float(np.mean([x.mean() for x in a1]))) < 1e-9 and int(s1["N"]) == sum(map(len, a1))
        d2 = d.drop(index=[k for k in d.index if (k[0], int(k[1]), k[2]) == ("Ma2022", 2, "ses-01")])
        ps2 = d2.groupby(level=["Dataset", "Subject", "Session"]).mean().groupby(level=["Dataset", "Subject"]).mean()
        e2 = float(np.mean([ps2.xs(ds, level="Dataset").mean() for ds in man["test_set"]]))
        assert abs(s.loc["S2: without the subject-sessions holding a trial above 5,000 microvolts", "Estimate_pp"] - e2) < 1e-9
    for t in ("V472_G1_constant_output", "V472_G1_by_model", "V472_G2_clamp_share", "V472_G3_cache", "V472_R1_scale",
              "V472_R3_pairs", "V472_spike_trials", "V472_locked_vs_corrected", "V472_completeness"):
        assert len(read(res_dir, t)), t
    assert read(res_dir, "V472_completeness")["Ok"].all()
    rep = open(os.path.join(res_dir, "reports", "V472_REPORT.md"), encoding="utf-8").read()
    assert not os.path.exists(os.path.join(res_dir, "reports", "V47_REPORT.md"))
    for txt in ("Declared deviation", "889eb67c9420", "## A. Locked 4.7.1", "## B. Data rules", "## C. Sensitivity rows",
                "## D. Run health", "Confirmatory tests", "R3 duplicated recordings", "lower bound"):
        assert txt in rep, txt
    assert "$" not in rep and "tables/V47_" not in rep
    lock = json.load(open(os.path.join(res_dir, "logs", "v472_lock.json"), encoding="utf-8"))
    assert lock["amendment_hash"] == "889eb67c9420" and lock["manifest_hash"] == man["manifest_hash"]
    return {"rows": len(arms), "H1": rows.loc["H1", "Decision"], "H2": rows.loc["H2", "Decision"]}


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    tmp = tempfile.mkdtemp(prefix="projecteeg_v472_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results_v472")
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache_v472"))
    config.ensure_dirs()
    import main as entry
    import build472
    import run472
    base = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--continue-on-difference"]
    if smoke:
        _settings(10)
        write_bnci(n_sub=8, n_tr=60)
        rc = entry.main(base + ["--v472", "--smoke"])
        assert rc == 0, rc
        assert os.path.exists(os.path.join(res_dir, "reports", "V472_REPORT.md"))
        tm = read(res_dir, "V472_timing")
        assert len(tm) == 9 * 2, len(tm)
        m = build472.load_manifest()
        assert m["smoke"] and m["r3"]["excluded"] and m["spikes"]["trials"] and m["r1"]["datasets"]["XEnvGraz"]["rescaled"] > 0
        print(f" smoke: exit 0, report written, 18 units; R3 excluded {m['r3']['excluded']}; spike {m['spikes']['trials'][0]}")
    else:
        _settings(3)
        src = sv.write_v47()
        sv.use_source(src)
        sv.stub_raw_check()
        write_bnci()
        rc_b = entry.main(["--data-dir", data_dir, "--results-dir", res_dir, "--v472-build"])
        assert rc_b == 0, rc_b
        man = build472.load_manifest()
        rc0 = entry.main(base + ["--v472", "--report-only"])
        assert rc0 == 2, f"report-only without a lock must stop (exit {rc0})"
        not_pushed = {"ok": False, "head": "0123abc", "reason": "the last commit is not on a remote branch (not pushed, or not fetched)",
                      "amendment_tracked": True, "amendment_clean": True, "remote_branches": [], "pushed": False}
        run472.git_state = lambda: dict(not_pushed)
        rc_g = entry.main(base + ["--v472"])
        assert rc_g == 2 and not os.path.exists(os.path.join(res_dir, "logs", "v472_lock.json")), rc_g
        pushed = dict(not_pushed, ok=True, reason="", remote_branches=["origin/main"], pushed=True, head="89ab0123")
        run472.git_state = lambda: dict(pushed)
        rc1 = entry.main(base + ["--v472"])
        rc2 = entry.main(base + ["--v472"])
        print(f" exit codes: git not pushed {rc_g}, run {rc1}, resume {rc2}")
        assert rc1 == 0 and rc2 == 0, (rc1, rc2)
        ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
        n_units = 6 * 3
        assert (ul.tail(n_units)["Status"] == "reloaded").all(), ul.tail(n_units)
        checks = check_outputs(res_dir, man)
        rec = json.load(open(os.path.join(res_dir, "logs", "v472_git.json"), encoding="utf-8"))
        assert rec["head"] == "89ab0123" and rec["pushed"] and len(rec.get("later", [])) == 1
        rep = open(os.path.join(res_dir, "reports", "V472_REPORT.md"), encoding="utf-8").read()
        assert "HEAD 89ab0123" in rep and "origin/main" in rep
        rc3 = entry.main(base + ["--v472", "--report-only"])
        assert rc3 == 0, rc3
        import stages
        tables = {k: stages.load_table(n) for k, n in run472.TABLES.items()}
        tables["arms"].loc[tables["arms"].index[5], "Brier"] = np.nan
        ok, comp = run472.completeness(tables, man, {})
        assert not ok
        checks["completeness_catches_nan_brier"] = True
        m = build472.load_manifest()
        m["datasets"]["Ma2022"]["n_subjects_documented"] = 26
        build472.write_manifest(m)
        rc4 = entry.main(base + ["--v472"])
        assert rc4 == 2, rc4
        checks["lock_refuses_changed_manifest"] = True
        # --v472-skip-git-check in a new results folder: runs, recorded as not verified
        res2 = os.path.join(tmp, "results_v472_b")
        build472.write_manifest(dict(m, datasets=dict(m["datasets"], Ma2022=dict(m["datasets"]["Ma2022"], n_subjects_documented=10))))
        run472.git_state = lambda: dict(not_pushed)
        rc5 = entry.main(["--data-dir", data_dir, "--results-dir", res2, "--yes", "--workers", "1", "--continue-on-difference",
                          "--v472", "--v472-skip-git-check"])
        assert rc5 == 0, rc5
        rep2 = open(os.path.join(res2, "reports", "V472_REPORT.md"), encoding="utf-8").read()
        assert "NOT VERIFIED (--v472-skip-git-check)" in rep2
        checks["skip_git_check_recorded"] = True
        # the zip carries the code release (4.8.0-4.9.3 accepted: the v4.7.2 analysis is unchanged in releases 4.8.x and 4.9.x)
        assert any(f.startswith(("ProjectEEG_v4.7.2", "ProjectEEG_v4.8.0", "ProjectEEG_v4.8.1", "ProjectEEG_v4.8.2", "ProjectEEG_v4.9.0", "ProjectEEG_v4.9.1", "ProjectEEG_v4.9.2", "ProjectEEG_v4.9.3")) and f.endswith("_results.zip")
                   for f in os.listdir(tmp)), os.listdir(tmp)
        print(" checks:", checks)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("run_synthetic_v472: passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
