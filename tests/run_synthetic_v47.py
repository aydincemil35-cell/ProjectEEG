"""End-to-end test of the v4.7 analysis on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v47.py [--smoke] [--keep]

default   synthetic subject-session files and a v4.7 manifest written as the build writes them: XEnvGraz (10 subjects, 2
          sessions), XEnvHybridGraz (10 subjects, 2 sessions, class blocks of 10: fails O2, evaluated, not in the test
          set), Ma2022 (10 subjects, 2 of its sessions). EEGNet-DANN = tests/fake_dann.FakeDANN, TSMNet =
          tests/fake_partb.FakeTSM. The test uses 3 replicates (the plan's 10 take longer; the count is a setting) with its
          own settings hash. Stage V cannot match v4.1 on synthetic data: --continue-on-difference.
--smoke   main.py --v47 --smoke: stand-in data made from a synthetic BNCI2014_001 checkpoint (8 subjects, 1 epoch,
          2 replicates, every dataset and session).

Checks: report-only refuses a folder without a lock; the run finishes and a second run reloads every unit; every evaluated
subject-session has 6 systems x 3 arms in every replicate; the subject value is the mean over sessions of the mean over
replicates; H1/H2 estimates, p-values (independent sign-flip code) and the fixed sequence are recomputed from V47_arms; the
test set excludes the O2-failing dataset; the system is the equal-weight mean of FBCSP, TSMNet and EEGNet-DANN; TSMNet
diagnostics are present; a NaN Brier score fails the completeness gate; a changed manifest is refused by the lock; report
and zip exist.
"""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SPECS = {"XEnvGraz": (list(range(1, 11)), ["ses-01", "ses-02"], 0.6, "random"),
         "XEnvHybridGraz": (list(range(37, 45)) + [74, 75], ["ses-01", "ses-02"], 0.5, "blocked"),
         "Ma2022": (list(range(1, 11)), ["ses-01", "ses-03"], 0.5, "random")}
N_TR, N_T = 60, 320


def _settings(n_rep=3):
    import v47_settings as v7
    v7.V47["replicates"] = v7.V47["replicates"][:n_rep]
    v7.FROZEN_SETTINGS_HASH = v7.settings_hash()
    v7.FROZEN_PLAN_HASH = v7.plan_hash()


def write_bnci(n_sub=4, n_tr=48):
    from data_io import write_dataset_checkpoint, _format_subject_group_id
    from synthetic_data import make_subject_trials, BNCI_LIKE
    from confirmatory import VERIFY_DATASET
    rng = np.random.default_rng(1)
    Xb, yb, gb = [], [], []
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_tr, BNCI_LIKE, 400)
        p = rng.permutation(n_tr)
        Xb.append(X[p])
        yb.append(y[p])
        gb.extend([_format_subject_group_id(VERIFY_DATASET, s)] * n_tr)
    write_dataset_checkpoint(VERIFY_DATASET, config.CONFIG["DATASETS"][VERIFY_DATASET], BNCI_LIKE, np.concatenate(Xb),
                             np.concatenate(yb).astype(np.int64), np.array(gb))


def write_all():
    import build47
    from synthetic_data import make_subject_trials, CH_POOL
    man = build47.init_manifest()
    man["equivalence"] = {"status": "passed", "max_abs_diff_sd": 0.0, "note": "synthetic test"}
    for i, (ds, (subs, sessions, eff, order)) in enumerate(SPECS.items()):
        rng = np.random.default_rng(4700 + i)
        subjects, ses_info, zs = {}, {}, {}
        for s in subs:
            shift = 0.15 * rng.normal()
            subjects[str(s)] = {"status": "included", "reason": "", "sessions": {}}
            for j, ses in enumerate(sessions):
                X, y = make_subject_trials(rng, N_TR, CH_POOL, N_T, effect=eff, shift=shift)
                if order == "blocked":
                    i0, i1 = np.flatnonzero(y == 0), np.flatnonzero(y == 1)
                    p = np.concatenate([np.concatenate([i0[k:k + 10], i1[k:k + 10]]) for k in range(0, len(i0), 10)])
                else:
                    p = rng.permutation(N_TR)
                X, y = (X[p] * np.float32(1.0 + 0.2 * j)).astype(np.float32), y[p]
                path = build47.subject_file(ds, s, ses)
                build47._save_npz(path, X=X, y=y.astype(np.int64), run=np.ones(N_TR, np.int16), onset=np.arange(N_TR) * 8.0,
                                  ch_names=np.array(CH_POOL))
                z = build47.runs_z(y)
                zs[f"{s}_{ses}"] = float(z)
                subjects[str(s)]["sessions"][ses] = {"status": "usable", "file": build47._rel(path),
                                                     "sha256": build47.L.sha256_file(path), "trials": N_TR,
                                                     "class_counts": [30, 30], "runs_z": float(z),
                                                     "acq_time": f"2025-0{2 - j if ds == 'XEnvGraz' and s == 3 else 1 + j}-01T10:00:00"}
                ses_info.setdefault(ses, {"subjects": [], "n_subjects": 0, "n_trials": 0})
                ses_info[ses]["subjects"].append(s)
                ses_info[ses]["n_subjects"] += 1
                ses_info[ses]["n_trials"] += N_TR
        med = float(np.median(list(zs.values())))
        man["datasets"][ds] = {"dataset": ds, "status": "included", "reason": "meets all rules", "channels": list(CH_POOL),
                               "n_grid_channels": 21, "subjects": subjects, "subjects_included": list(subs),
                               "n_subjects_included": len(subs), "n_subjects_documented": len(subs), "sessions": ses_info,
                               "order": {"O1": True, "O2_median_z": med, "O2_pass": med >= -3.0, "runs_z": zs}}
    write_bnci()
    return build47.write_manifest(man)


def read(res_dir, name):
    return pd.read_csv(os.path.join(res_dir, "tables", f"{name}.csv"))


def independent_signflip(arrays, n_flips, seed, chunk=4000):
    """Written apart from stats.signflip_test: the same random draws (numpy default_rng, the same chunking)."""
    K = len(arrays)
    x = np.concatenate(arrays)
    w = np.concatenate([np.full(len(a), 1.0 / (K * len(a))) for a in arrays])
    t_obs = float(np.dot(w, x))
    rng = np.random.default_rng(seed)
    ge, done = 0, 0
    tol = 1e-12 * max(1.0, float(np.sum(np.abs(w * x))))
    while done < n_flips:
        m = min(chunk, n_flips - done)
        s = rng.integers(0, 2, size=(m, len(x)), dtype=np.int8).astype(np.float64) * 2.0 - 1.0
        ge += int(np.sum(s @ (w * x) >= t_obs - tol))
        done += m
    return t_obs, (1.0 + ge) / (n_flips + 1.0)


def check_outputs(res_dir, man):
    from v47_settings import V47
    arms, subj = read(res_dir, "V47_arms"), read(res_dir, "V47_subjects")
    tests = read(res_dir, "V47_confirmatory_tests")
    systems = set(V47["models"]) | {V47["system"]["name"], V47["comparator"]["name"]}
    n_rep = len(V47["replicates"])
    assert set(arms["Dataset"]) == set(SPECS) and sorted(arms["Replicate"].unique()) == list(range(1, n_rep + 1))
    for (ds, ses, rep, sub), d in arms.groupby(["Dataset", "Session", "Replicate", "Subject"]):
        assert set(d["Model"]) == systems and len(d) == len(systems) * len(V47["arms"]), (ds, ses, rep, sub)
    inc = subj[subj["Included"] == True]  # noqa: E712
    assert len(arms) == len(inc) * len(systems) * len(V47["arms"])
    assert len(inc) == sum(len(s) * len(se) for s, se, _, _ in SPECS.values()) * n_rep
    assert {"Block_Length", "Runs_z", "Reference_Drift"} <= set(subj.columns)
    assert man["test_set"] == ["XEnvGraz", "Ma2022"], man["test_set"]
    sysa = arms[arms["Model"] == V47["system"]["name"]]
    piv = sysa.pivot_table(index=["Dataset", "Subject", "Session", "Replicate"], columns="Arm", values="BAcc")
    rows = tests.set_index("Hypothesis")
    for code, (a, b, shift, seed) in {"H1": ("ZS_CTTEA", "FT_New", 0.5, 4701), "H2": ("ZS_CTTEA", "ZS_Static", 0.0, 4702)}.items():
        d = 100 * (piv[a] - piv[b])
        per_ses = d.groupby(level=["Dataset", "Subject", "Session"]).mean()
        per_sub = per_ses.groupby(level=["Dataset", "Subject"]).mean()
        arrays = [per_sub.xs(ds, level="Dataset").to_numpy() for ds in man["test_set"]]
        est = float(np.mean([x.mean() for x in arrays]))
        r = rows.loc[code]
        assert abs(r["Estimate_pp"] - est) < 1e-9 and int(r["K_Datasets"]) == 2 and int(r["N_Subjects"]) == sum(map(len, arrays))
        if code == "H1" or rows.loc["H1", "Decision"] == "rejected":
            t_obs, p = independent_signflip([x + shift for x in arrays], int(r["n_flips"]), seed)
            assert abs(t_obs - (est + shift)) < 1e-9 and abs(p - float(r["p_one_sided"])) < 1e-12, (code, p, r["p_one_sided"])
            assert r["Decision"] == ("rejected" if p <= 0.025 else "not rejected")
        else:
            assert str(r["Decision"]).startswith("not tested"), r["Decision"]
    harm = read(res_dir, "V47_harm")
    assert len(harm) and set(harm["Dataset"]) >= {"pooled (test set)", "XEnvHybridGraz"}
    bys = read(res_dir, "V47_by_session")
    first = bys[(bys["Analysis"] == "first session only (test set)") & (bys["Contrast"] == "D1")].iloc[0]
    assert int(first["K"]) == 2 and int(first["N"]) == 20, first
    diag = read(res_dir, "V47_tsmnet_diagnostics")
    assert len(diag) and np.isfinite(diag["Min_Eigenvalue"]).all() and (diag["Model"] == "TSMNet").all()
    comp = read(res_dir, "V47_completeness")
    assert comp["Ok"].all(), comp[~comp["Ok"]]
    sens = read(res_dir, "V47_sensitivity")
    assert "with the datasets failing O2 added (XEnvHybridGraz)" in set(sens["Analysis"])
    sec = read(res_dir, "V47_secondary_family")
    assert len(sec) == 4 and sec["Status"].str.startswith("not run").all()
    rep = open(os.path.join(res_dir, "reports", "V47_REPORT.md"), encoding="utf-8").read()
    assert "Confirmatory tests" in rep and "H1" in rep and "$" not in rep and "Secondary family" in rep
    return {"rows": len(arms), "H1": rows.loc["H1", "Decision"], "H2": rows.loc["H2", "Decision"]}


def check_system_mean():
    """The system is the equal-weight mean of FBCSP, TSMNet and EEGNet-DANN: recomputed from a fresh unit's probabilities."""
    import unit47
    import cross_session as cs
    calls = []
    orig = cs.ensemble_proba

    def spy(plist):
        out = orig(plist)
        calls.append((len(plist), np.allclose(out, np.mean(np.stack(plist), axis=0))))
        return out
    cs.ensemble_proba = spy
    try:
        res = unit47.v47_unit("Ma2022", "ses-03", 1)
    finally:
        cs.ensemble_proba = orig
    assert calls and all(n == 3 and ok for n, ok in calls), calls[:3]
    return len(res["arms"])


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    tmp = tempfile.mkdtemp(prefix="projecteeg_v47_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    config.ensure_dirs()
    import main as entry
    import build47
    base = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--continue-on-difference"]
    if smoke:
        _settings(10)
        write_bnci(n_sub=8, n_tr=60)
        rc = entry.main(base + ["--v47", "--smoke"])
        assert rc == 0, rc
        assert os.path.exists(os.path.join(res_dir, "reports", "V47_REPORT.md"))
        tm = read(res_dir, "V47_timing")
        assert len(tm) == 9 * 2, len(tm)
        print(" smoke: exit 0, report written, 18 units (9 dataset-sessions x 2 replicates)")
    else:
        _settings(3)
        man = write_all()
        rc0 = entry.main(base + ["--v47", "--report-only"])
        assert rc0 == 2, f"report-only without a lock must stop (exit {rc0})"
        rc1 = entry.main(base + ["--v47"])
        rc2 = entry.main(base + ["--v47"])
        print(f" exit codes {rc1}, {rc2}")
        assert rc1 == 0 and rc2 == 0, (rc1, rc2)
        ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
        n_units = 6 * 3
        assert (ul.tail(n_units)["Status"] == "reloaded").all(), ul.tail(n_units)
        checks = check_outputs(res_dir, man)
        rc3 = entry.main(base + ["--v47", "--report-only"])
        assert rc3 == 0, rc3
        checks["system_mean_rows"] = check_system_mean()
        import run47
        import stages
        tables = {k: stages.load_table(n) for k, n in run47.TABLES.items()}
        tables["arms"].loc[tables["arms"].index[5], "Brier"] = np.nan
        ok, comp = run47.completeness(tables, man, {})
        assert not ok and not comp.loc[comp["Check"].str.contains("non-finite"), "Ok"].all()
        checks["completeness_catches_nan_brier"] = True
        m = build47.load_manifest()
        m["datasets"]["Ma2022"]["n_subjects_documented"] = 25
        build47.write_manifest(m)
        rc4 = entry.main(base + ["--v47"])
        assert rc4 == 2, rc4
        checks["lock_refuses_changed_manifest"] = True
        assert any(f.startswith("ProjectEEG_v") and f.endswith("_results.zip") for f in os.listdir(tmp))
        print(" checks:", checks)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("run_synthetic_v47: passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
