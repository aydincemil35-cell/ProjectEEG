"""End-to-end test of the v4.6 analysis on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v46.py [--smoke] [--keep]

default   synthetic session-1 checkpoints of the seven datasets (small), a v4.4-style manifest, session-2 files and a v4.6
          manifest written as the build writes them: four datasets included (Zhou2020 fails O2, so it is evaluated but not
          in the test set), three excluded. EEGNet-DANN = tests/fake_dann.FakeDANN, TSMNet = tests/fake_partb.FakeTSM.
          Stage V cannot match v4.1 on synthetic data: --continue-on-difference.
--smoke   main.py --v46 --smoke: stand-in session 2 made from the session-1 checkpoints (8 subjects, 1 epoch, 2 replicates).

Checks: the run finishes and a second run reloads every unit; every evaluated subject has 6 systems x 6 session-2 arms and
6 x 3 session-1 arms; the system is the equal-weight mean of FBCSP, TSMNet and EEGNet-DANN (recomputed for one unit); the
H1/H2 estimates, p-values (independent sign-flip code) and the fixed sequence are recomputed; the test set excludes the
O2-failing dataset; TSMNet diagnostics are present; report-only refuses a folder without a lock; a changed manifest is
refused by the lock; a NaN Brier score fails the completeness gate; report and zip exist.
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

# name: (subjects, trials per session, effect); four included, three excluded in the v4.6 manifest
SPECS = {"Kumar2024": (10, 60, 0.6), "Ma2022": (11, 60, 0.5), "Farabbi2020": (10, 60, 0.5), "Pan2023": (10, 60, 0.6),
         "Pan2025": (10, 60, 0.5), "Wang2025": (10, 60, 0.5), "Zhou2020": (10, 60, 0.4)}
INCLUDED = ["Kumar2024", "Ma2022", "Pan2023", "Zhou2020"]
N_T = 320


def write_all(data_dir):
    import poolc
    import build46
    import v46_settings as v6
    from data_io import write_dataset_checkpoint, _format_subject_group_id
    from synthetic_data import make_subject_trials, CH_POOL, BNCI_LIKE
    from confirmatory import VERIFY_DATASET
    os.makedirs(os.path.join(data_dir, "checkpoints"), exist_ok=True)
    man44 = {"version": "4.4", "datasets": {"Ma2022": {"status": "excluded", "stage": "probe", "reason": "NemarDownloadError"}}}
    man46 = build46.init_manifest()
    for i, (name, (n_sub, n_tr, eff)) in enumerate(SPECS.items()):
        rng = np.random.default_rng(4600 + i)
        X1, y1, g1, X2, y2, g2 = [], [], [], [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, 2 * n_tr, CH_POOL, N_T, effect=eff, shift=0.15 * rng.normal())
            perm = rng.permutation(2 * n_tr)
            X, y = X[perm], y[perm]
            a, b = slice(0, n_tr), slice(n_tr, 2 * n_tr)
            X1.append(X[a])
            y1.append(y[a])
            X2.append((X[b] * np.linspace(1.2, 1.6, n_tr)[:, None, None]).astype(np.float32))
            if name == "Zhou2020":       # Zhou2020: session 2 in class blocks of 10 trials (fails O2, still evaluable)
                yb_ = y[b]
                i0, i1 = np.flatnonzero(yb_ == 0), np.flatnonzero(yb_ == 1)
                order = np.concatenate([np.concatenate([i0[k:k + 10], i1[k:k + 10]])
                                        for k in range(0, max(len(i0), len(i1)), 10)]).astype(int)
                X2[-1], yb_ = X2[-1][order], yb_[order]
                y2.append(yb_)
            else:
                y2.append(y[b])
            g1.extend([_format_subject_group_id(name, s)] * n_tr)
            g2.extend([_format_subject_group_id(name, s)] * n_tr)
        p1 = write_dataset_checkpoint(name, poolc.ds_cfg(name), CH_POOL, np.concatenate(X1), np.concatenate(y1).astype(np.int64),
                                      np.array(g1))
        if name != "Ma2022":
            man44["datasets"][name] = {"status": "included", "stratum": "primary", "reason": "meets all rules",
                                       "subjects_included": list(range(1, n_sub + 1)), "checkpoint": os.path.basename(p1),
                                       "checkpoint_sha256": poolc._sha256(p1)}
        if name not in INCLUDED:
            man46["datasets"][name] = {"dataset": name, "status": "excluded", "stage": "assemble",
                                       "reason": "synthetic test: excluded"}
            continue
        os.makedirs(build46.data_dir(), exist_ok=True)
        p2 = build46.final_file(name)
        y2c = np.concatenate(y2).astype(np.int64)
        np.savez(p2, X=np.concatenate(X2), y=y2c, groups=np.array(g2), ch_names=np.array(CH_POOL))
        zs = {str(s): build46._runs_z(y2[s - 1]) for s in range(1, n_sub + 1)}
        med = float(np.median(list(zs.values())))
        man46["datasets"][name] = {"dataset": name, "status": "included", "n_subjects_s1": n_sub, "n_subjects_s2": n_sub,
                                   "n_trials_s2": int(len(y2c)), "n_grid_channels": 21, "file": os.path.basename(p2),
                                   "file_sha256": poolc._sha256(p2), "ch_names": list(CH_POOL),
                                   "order": {"O1": True, "O2_median_z": med, "O2_pass": med >= -3.0, "runs_z": zs}}
        if name == "Ma2022":
            man46["datasets"][name].update({"session1_checkpoint": os.path.basename(p1),
                                            "session1_checkpoint_sha256": poolc._sha256(p1)})
    rng = np.random.default_rng(1)
    Xb, yb, gb = [], [], []
    for s in range(1, 5):
        X, y = make_subject_trials(rng, 48, BNCI_LIKE, 400)
        Xb.append(X)
        yb.append(y)
        gb.extend([_format_subject_group_id(VERIFY_DATASET, s)] * 48)
    write_dataset_checkpoint(VERIFY_DATASET, config.CONFIG["DATASETS"][VERIFY_DATASET], BNCI_LIKE, np.concatenate(Xb),
                             np.concatenate(yb).astype(np.int64), np.array(gb))
    man44["manifest_hash"] = poolc.manifest_hash(man44)
    with open(os.path.join(data_dir, "v44_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man44, fh)
    v6.V46["session1_manifest_hash"] = man44["manifest_hash"]       # the synthetic v4.4 manifest has its own hash
    v6.FROZEN_SETTINGS_HASH = v6.settings_hash()
    v6.FROZEN_PLAN_HASH = v6.plan_hash()
    man46.update({"settings_hash": v6.settings_hash(), "plan_hash": v6.plan_hash(),
                  "session1_manifest_hash": man44["manifest_hash"]})
    return build46.write_manifest(man46)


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
    from v46_settings import V46
    arms, subj = read(res_dir, "V46_arms"), read(res_dir, "V46_subjects")
    tests = read(res_dir, "V46_confirmatory_tests")
    systems = set(V46["models"]) | {V46["system"]["name"], V46["comparator"]["name"]}
    assert set(arms["Dataset"]) == set(INCLUDED), set(arms["Dataset"])
    for (ds, rep, sub), d in arms[arms["Session"] == 2].groupby(["Dataset", "Replicate", "Subject"]):
        assert set(d["Model"]) == systems and len(d) == len(systems) * len(V46["arms"]), (ds, rep, sub)
    inc = subj[subj["Included_S2"] == True]  # noqa: E712
    assert len(arms[arms["Session"] == 2]) == len(inc) * len(systems) * len(V46["arms"])
    assert {"Block_Length_S2", "Runs_z_S2"} <= set(subj.columns)
    # test set: Zhou2020 fails O2 (class-blocked), so it is evaluated but not tested
    assert man["test_set"] == ["Kumar2024", "Ma2022", "Pan2023"], man["test_set"]
    piv = arms[arms["Session"] == 2].pivot_table(index=["Dataset", "Replicate", "Subject", "Model"], columns="Arm", values="BAcc")
    sm = piv.groupby(["Dataset", "Subject", "Model"]).mean()
    sysm = sm.xs(V46["system"]["name"], level="Model")
    rows = tests.set_index("Hypothesis")
    for code, (a, b, shift, seed) in {"H1": ("Carry_CTTEA", "FT_New", 0.5, 4601), "H2": ("Carry_CTTEA", "ZS_Static", 0.0, 4602)}.items():
        v = 100 * (sysm[a] - sysm[b]).dropna()
        arrays = [v.xs(ds, level="Dataset").to_numpy() for ds in man["test_set"]]
        est = float(np.mean([x.mean() for x in arrays]))
        r = rows.loc[code]
        assert abs(r["Estimate_pp"] - est) < 1e-9 and int(r["K_Datasets"]) == 3 and int(r["N_Subjects"]) == sum(map(len, arrays))
        if code == "H1" or rows.loc["H1", "Decision"] == "rejected":
            t_obs, p = independent_signflip([x + shift for x in arrays], int(r["n_flips"]), seed)
            assert abs(t_obs - (est + shift)) < 1e-9 and abs(p - float(r["p_one_sided"])) < 1e-12, (code, p, r["p_one_sided"])
            assert r["Decision"] == ("rejected" if p <= 0.025 else "not rejected")
        else:
            assert str(r["Decision"]).startswith("not tested"), r["Decision"]
    harm = read(res_dir, "V46_harm")
    assert len(harm) and set(harm["Dataset"]) >= {"pooled (test set)", "Zhou2020"}
    diag = read(res_dir, "V46_tsmnet_diagnostics")
    assert len(diag) and np.isfinite(diag["Min_Eigenvalue"]).all() and (diag["Model"] == "TSMNet").all()
    comp = read(res_dir, "V46_completeness")
    assert comp["Ok"].all(), comp[~comp["Ok"]]
    rep = open(os.path.join(res_dir, "reports", "V46_REPORT.md"), encoding="utf-8").read()
    assert "Confirmatory tests" in rep and "H1" in rep and "$" not in rep
    return {"rows": len(arms), "H1": rows.loc["H1", "Decision"], "H2": rows.loc["H2", "Decision"]}


def check_system_mean(res_dir):
    """The system is the equal-weight mean of FBCSP, TSMNet and EEGNet-DANN: recomputed from a fresh unit's probabilities."""
    import unit46
    import cross_session as cs
    calls = []
    orig = cs.ensemble_proba

    def spy(plist):
        out = orig(plist)
        calls.append((len(plist), np.allclose(out, np.mean(np.stack(plist), axis=0))))
        return out
    cs.ensemble_proba = spy
    try:
        res = unit46.v46_unit("Pan2023", 1)
    finally:
        cs.ensemble_proba = orig
    assert calls and all(n == 3 and ok for n, ok in calls), calls[:3]
    return len(res["arms"])


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    tmp = tempfile.mkdtemp(prefix="projecteeg_v46_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    man = write_all(data_dir)
    import main as entry
    import build46
    base = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--continue-on-difference"]
    if smoke:
        rc = entry.main(base + ["--v46", "--smoke"])
        assert rc == 0, rc
        assert os.path.exists(os.path.join(res_dir, "reports", "V46_REPORT.md"))
        print(" smoke: exit 0, report written")
    else:
        rc0 = entry.main(base + ["--v46", "--report-only"])
        assert rc0 == 2, f"report-only without a lock must stop (exit {rc0})"
        rc1 = entry.main(base + ["--v46"])
        rc2 = entry.main(base + ["--v46"])
        print(f" exit codes {rc1}, {rc2}")
        assert rc1 == 0 and rc2 == 0, (rc1, rc2)
        ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
        n_units = len(INCLUDED) * 3
        assert (ul.tail(n_units)["Status"] == "reloaded").all(), ul.tail(n_units)
        checks = check_outputs(res_dir, man)
        rc3 = entry.main(base + ["--v46", "--report-only"])
        assert rc3 == 0, rc3
        checks["system_mean_rows"] = check_system_mean(res_dir)
        # completeness gate: a NaN Brier score fails it
        import run46
        import stages
        tables = {k: stages.load_table(n) for k, n in run46.TABLES.items()}
        tables["arms"].loc[tables["arms"].index[5], "Brier"] = np.nan
        ok, comp = run46.completeness(tables, man, {})
        assert not ok and not comp.loc[comp["Check"].str.contains("non-finite"), "Ok"].all()
        checks["completeness_catches_nan_brier"] = True
        # the lock refuses a changed manifest
        m = build46.load_manifest()
        m["datasets"]["Pan2023"]["n_trials_s2"] = 1
        build46.write_manifest(m)
        rc4 = entry.main(base + ["--v46"])
        assert rc4 == 2, rc4
        checks["lock_refuses_changed_manifest"] = True
        assert any(f.startswith("ProjectEEG_v") and f.endswith("_results.zip") for f in os.listdir(tmp))
        print(" checks:", checks)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("run_synthetic_v46: passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
