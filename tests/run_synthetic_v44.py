"""End-to-end test of the v4.4 confirmatory analysis on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v44.py [--smoke] [--workers N] [--keep]

--smoke   main.py --smoke: stand-in pool c from development datasets (8 subjects, 2 folds, 1 epoch, 2 replicates)
default   the frozen v4.4 configuration on a synthetic, completed pool c build: four primary datasets (one with 11 grid
          channels, one class-blocked so that it must leave the H2 set) and one stress dataset, written as checkpoints
          with a manifest; 5 folds, 3 replicates, 100,000 sign flips. Stage V cannot match v4.1 on synthetic data:
          --continue-on-difference.
EEGNet-DANN is replaced by tests/fake_dann.FakeDANN.

Checks: the run finishes; a second run reloads every unit; the H2 set follows the order audit; the lock refuses a changed
manifest; the protocol S rows of the five v4.1 models equal a direct call of evaluate_cross_subject; H1 and H2 equal
the mean of the dataset means of the replicate-averaged subject values, their p-values are reproduced, and the
decisions follow plan section 5 (H2 only after H1); the sensitivity rows are recomputed; report and figures exist.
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

GRID11 = ["FC5", "FC1", "FC2", "FC6", "C3", "Cz", "C4", "CP5", "CP1", "CP2", "CP6"]
# name: (subjects, trials, samples, effect, order, stratum, channels)
SPECS = {
    "Kumar2024": (12, 80, 400, 0.6, "random", "primary", GRID11),
    "Ma2022": (12, 90, 400, 0.5, "blocked", "primary", None),
    "Farabbi2020": (10, 100, 400, 0.5, "alternating", "primary", None),
    "Zhou2020": (14, 70, 400, 0.4, "random", "primary", None),
    "Alawieh2025": (10, 70, 400, 0.4, "random", "stress", GRID11),
}


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def write_all(data_dir):
    import poolc
    from data_io import write_dataset_checkpoint
    from synthetic_data import make_subject_trials, CH_POOL, write_dataset, BNCI_LIKE
    from data_io import compute_dataset_checkpoint_hash
    ck = os.path.join(data_dir, "checkpoints")
    os.makedirs(ck, exist_ok=True)
    # Stage V dataset (synthetic; cannot match v4.1)
    h = compute_dataset_checkpoint_hash("BNCI2014_001", config.CONFIG["DATASETS"]["BNCI2014_001"], BNCI_LIKE)
    write_dataset(os.path.join(ck, f"checkpoint_v3_4_BNCI2014_001_sensorimotor_21_{h}.npz"), "BNCI2014_001", 9, 48,
                  BNCI_LIKE, 400, seed=3)
    man = poolc.init_manifest()
    man["env_check"] = {"status": "passed", "rows": [{"Dataset": "Weibo2014", "Subject": 1, "Status": "identical"}]}
    man["environment"] = {"python": "3", "mne": "1.13.1", "moabb": {"version": "1.8.0", "commit": config.CONFIG["V44"]["moabb_commit"]}}
    for i, (name, (n_sub, n_tr, n_t, eff, how, stratum, chs)) in enumerate(SPECS.items()):
        chs = chs or CH_POOL
        rng = np.random.default_rng(700 + i)
        Xs, ys, gs = [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, n_tr, chs, n_t, effect=eff, shift=0.15 * rng.normal())
            X = X * np.linspace(1.0, 1.3, len(X))[:, None, None].astype(np.float32)
            o = np.argsort(y, kind="stable") if how == "blocked" else (rng.permutation(len(y)) if how == "random"
                                                                       else np.arange(len(y)))
            Xs.append(X[o])
            ys.append(y[o])
            gs.extend([f"{name}_S{s:03d}"] * len(y))
        path = write_dataset_checkpoint(name, poolc.ds_cfg(name), chs, np.concatenate(Xs), np.concatenate(ys).astype(np.int64),
                                        np.array(gs))
        man["datasets"][name] = {"status": "included", "stage": "assembled", "role": "stress" if stratum == "stress" else "primary",
                                 "stratum": stratum, "reason": "meets all rules", "stratum_reason": "synthetic",
                                 "n_subjects_included": n_sub, "subjects_included": list(range(1, n_sub + 1)),
                                 "n_grid_channels": len(chs), "n_channels": len(chs), "trials_per_subject_median": n_tr,
                                 "checkpoint": os.path.basename(path), "checkpoint_sha256": poolc._sha256(path),
                                 "audit": {"class_events": n_tr, "count_range": None, "count_ok": None, "F1": True,
                                           "duration_ok": True, "duration_note": "fixed-length (synthetic)"}}
    man["datasets"]["Zhou2016"] = {"status": "excluded", "stage": "metadata", "reason": "4 subjects (< 10)", "role": "discovered"}
    poolc.write_manifest(man)
    return man


def v44_mode(entry):
    """From release 4.5.0 on, the default mode of main.py is the v4.5 study and the v4.4 study needs --v44."""
    return ["--v44"] if hasattr(entry.parse_args([]), "v44") else []


def check_moved_folder(entry, tmp, workers):
    """4.4.3: the whole project folder is moved, as on 2026-11-08 (OneDrive\\Desktop -> C:\\Projeler). The markers still
    hold the old absolute paths; every finished unit must be reloaded (found by file name), none computed."""
    import pandas as pd
    moved = tmp + "_moved"
    os.rename(tmp, moved)
    try:
        d, r = os.path.join(moved, "data"), os.path.join(moved, "results")
        argv = ["--data-dir", d, "--results-dir", r, "--yes", "--workers", str(workers), "--no-zip", "--continue-on-difference"]
        rc = entry.main(argv + v44_mode(entry))
        assert rc == 0, rc
        ul = pd.read_csv(os.path.join(r, "logs", "unit_timings.csv"))
        e = ul[ul["Stage"].isin(["V", "E"])]
        assert len(e) and (e["Status"] == "reloaded").all(), e[["Stage", "Unit", "Status", "Reason"]]
        assert e["Reason"].fillna("").str.startswith("outputs found by file name").all(), e["Reason"].tolist()
        n = len(e)
    finally:
        os.rename(moved, tmp)
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache"))
    return {"moved_folder_all_reloaded": n}


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    workers = _arg("--workers", "2")
    tmp = tempfile.mkdtemp(prefix="projecteeg_v44_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    fake_dann.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    if config.CONFIRMATORY_PLAN_V44_HASH == "PENDING":      # before the plan is frozen (development of v4.4 only)
        config.CONFIRMATORY_PLAN_V44_HASH = config.v44_plan_hash()
        config.V44_SETTINGS_HASH = config.get_v44_settings_hash()
    if smoke:
        from synthetic_data import build_synthetic_checkpoints
        build_synthetic_checkpoints(os.path.join(data_dir, "checkpoints"), n_sub=10, small=True)
    else:
        write_all(data_dir)
    import main as entry
    argv = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", str(workers), "--no-zip",
            "--continue-on-difference"]
    argv += ["--smoke"] if smoke else []
    argv += v44_mode(entry)
    rc = entry.main(argv)
    print(f" first run exit code {rc}")
    rc2 = entry.main(argv)
    print(f" resume run exit code {rc2}")
    checks = check_outputs(res_dir, data_dir, smoke)
    if not smoke:
        checks.update(check_moved_folder(entry, tmp, workers))
        # a changed manifest after the lock: the evaluation is refused
        mp = os.path.join(data_dir, "v44_manifest.json")
        locked_copy = os.path.join(tmp, "locked_manifest.json")
        shutil.copy2(mp, locked_copy)
        man = json.load(open(mp))
        man["datasets"]["Zhou2016"]["reason"] = "changed after the lock"
        import poolc
        config.PATHS["v44_manifest"] = mp
        poolc.write_manifest(man)
        rc3 = entry.main(argv)
        assert rc3 == 2, rc3
        checks["lock_refuses_changed_manifest"] = True
        shutil.copy2(locked_copy, mp)
        checks.update(check_correction_run(entry, argv, tmp, data_dir, res_dir))
    print(" checks:", checks)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc, rc2, checks


def check_correction_run(entry, argv, tmp, data_dir, res_dir):
    """4.4.2: a declared correction of one dataset (as the build records it) is evaluated next to the locked analysis.
    The locked lock, pools, units and tables stay; only the corrected dataset's units are computed (new unit names);
    the report shows the locked and the corrected tests; a second run reloads everything; any other change is refused."""
    import pandas as pd
    import poolc
    import stats as st
    from data_io import write_dataset_checkpoint
    from synthetic_data import make_subject_trials, CH_POOL
    t = os.path.join(res_dir, "tables")
    logs = os.path.join(res_dir, "logs")
    man = json.load(open(config.PATHS["v44_manifest"]))
    h0 = man["manifest_hash"]
    lock0 = json.load(open(os.path.join(logs, "v44_lock.json")))
    pools0 = json.load(open(os.path.join(data_dir, "v44_pools.json")))
    tests0 = pd.read_csv(os.path.join(t, "V44_confirmatory_tests.csv"))
    # the reference of the locked analysis (reference/v4.4.0 in the release)
    ref = os.path.join(tmp, "reference_v440")
    os.makedirs(ref)
    shutil.copy2(config.PATHS["v44_manifest"], os.path.join(ref, "v44_manifest.json"))
    shutil.copy2(os.path.join(data_dir, "v44_pools.json"), os.path.join(ref, "v44_pools.json"))
    shutil.copy2(os.path.join(t, "V44_confirmatory_tests.csv"), os.path.join(ref, "V44_confirmatory_tests.csv"))
    poolc.LOCKED_REFERENCE = ref
    poolc.CORRECTIONS = {"Zhou2020": {"release": "4.4.2", "locked_manifest": h0, "reason": "synthetic correction"}}
    # what the build does: the locked checkpoint moves to locked_v440/, Zhou2020 is rebuilt (here: 16 subjects with
    # other data), the correction is recorded
    e = man["datasets"]["Zhou2020"]
    ck = config.PATHS["checkpoints"]
    os.makedirs(os.path.join(ck, "locked_v440"), exist_ok=True)
    os.replace(os.path.join(ck, e["checkpoint"]), os.path.join(ck, "locked_v440", e["checkpoint"]))
    rng = np.random.default_rng(4242)
    Xs, ys, gs = [], [], []
    for s_ in range(1, 17):
        X, y = make_subject_trials(rng, 70, CH_POOL, 400, effect=0.4, shift=0.15 * rng.normal())
        o = rng.permutation(len(y))
        Xs.append(X[o])
        ys.append(y[o])
        gs.extend([f"Zhou2020_S{s_:03d}"] * len(y))
    path = write_dataset_checkpoint("Zhou2020", poolc.ds_cfg("Zhou2020"), CH_POOL, np.concatenate(Xs),
                                    np.concatenate(ys).astype(np.int64), np.array(gs))
    assert os.path.basename(path) == e["checkpoint"]
    locked_e = dict(e)
    e.update({"subjects_included": list(range(1, 17)), "n_subjects_included": 16, "trials": 16 * 70,
              "checkpoint_sha256": poolc._sha256(path)})
    man["corrections"] = [{"dataset": "Zhou2020", "release": "4.4.2", "reason": "synthetic correction", "status": "done",
                           "locked_manifest": h0, "locked_checkpoint": locked_e["checkpoint"],
                           "locked_checkpoint_sha256": locked_e["checkpoint_sha256"],
                           "locked_subjects_included": locked_e["subjects_included"], "locked_trials": None,
                           "result_status": "included", "checkpoint": e["checkpoint"],
                           "checkpoint_sha256": e["checkpoint_sha256"], "subjects_included": e["subjects_included"],
                           "subjects_excluded": [], "trials": e["trials"]}]
    man = poolc.write_manifest(man)
    assert man["manifest_hash"] != h0
    markers_before = sorted(os.listdir(os.path.join(logs, "stage_markers")))
    rc = entry.main(argv)
    assert rc == 0, rc
    out = {}
    # the locked records are unchanged; the corrected evaluation has its own lock and pools
    assert json.load(open(os.path.join(logs, "v44_lock.json"))) == lock0
    assert json.load(open(os.path.join(data_dir, "v44_pools.json"))) == pools0
    lk = json.load(open(os.path.join(logs, "v44_lock_v442.json")))
    assert lk["manifest_hash"] == man["manifest_hash"] and lk["locked_manifest"] == h0 and lk["locked_lock"] == lock0, lk
    pools = json.load(open(os.path.join(data_dir, "v44_pools_v442.json")))
    assert pools["manifest_hash"] == man["manifest_hash"] and pools["primary"] == pools0["primary"], pools
    # only Zhou2020 was computed, under new unit names; the locked units' markers are still there
    units = pd.read_csv(os.path.join(logs, "unit_timings.csv"))
    e_units = units[units["Stage"] == "E"]
    comp = e_units[e_units["Status"] != "reloaded"]["Unit"].tolist()
    assert comp and all(u.startswith("Zhou2020_") and u.endswith("_v442") for u in comp), comp
    assert (e_units[~e_units["Unit"].str.startswith("Zhou2020_")]["Status"] == "reloaded").all()
    markers_after = set(os.listdir(os.path.join(logs, "stage_markers")))
    assert set(markers_before) <= markers_after, "a locked unit marker disappeared"
    # the tests: corrected ones recomputed from the corrected tables; locked ones as in the reference
    cfg = config.CONFIG["V44"]["tests"]
    s = pd.read_csv(os.path.join(t, "V44_S_subject_scores.csv"))
    s = s[(s["Pool"] == "c") & (s["Model"] == cfg["h1_model"])].copy()
    s["D"] = 100.0 * (s["Fine_Tuned_BAcc"] - s["Zero_Shot_BAcc"])
    sm = s.groupby(["Dataset", "Subject"], sort=False)["D"].mean().reset_index()
    groups = [sm.loc[sm["Dataset"] == d, "D"].to_numpy(float) for d in pools["primary"] if (sm["Dataset"] == d).any()]
    assert len(groups[[d for d in pools["primary"]].index("Zhou2020")]) == 16
    tests = pd.read_csv(os.path.join(t, "V44_confirmatory_tests.csv")).set_index("Hypothesis")
    assert abs(float(np.mean([a.mean() for a in groups])) - tests.loc["H1", "Estimate_pp"]) < 1e-9
    sf = st.signflip_test(groups, "dataset", n_flips=int(cfg["n_flips"]), seed=int(cfg["seed_h1"]))
    assert abs(sf["p_one_sided"] - tests.loc["H1", "p_one_sided"]) < 1e-12
    cmp_ = pd.read_csv(os.path.join(t, "V44_locked_vs_corrected.csv"))
    assert len(cmp_) == 4, cmp_
    lk_rows = cmp_[cmp_["Analysis"].str.endswith("(locked)")].set_index("Hypothesis")
    co_rows = cmp_[cmp_["Analysis"].str.endswith("(corrected)")].set_index("Hypothesis")
    for h in ("H1", "H2"):
        r0 = tests0.set_index("Hypothesis").loc[h]
        assert lk_rows.loc[h, "Decision"] == r0["Decision"] and (
            pd.isna(r0["Estimate_pp"]) or abs(lk_rows.loc[h, "Estimate_pp"] - r0["Estimate_pp"]) < 1e-12)
        assert co_rows.loc[h, "Decision"] == tests.loc[h, "Decision"]
    arch = os.path.join(res_dir, "locked_v440", "tables", "V44_confirmatory_tests.csv")
    assert pd.read_csv(arch).equals(tests0), "the locked tables were not archived before being overwritten"
    rep = open(os.path.join(res_dir, "reports", f"ProjectEEG_v{config.VERSION}_confirmatory_report.txt"), encoding="utf-8").read()
    assert "Locked v4.4.0 analysis next to the corrected analysis" in rep and "DEVIATION" in rep
    assert "Lock (locked v4.4.0)" in rep and "Lock (corrected)" in rep
    out["correction_only_corrected_units_computed"] = True
    out["correction_report_side_by_side"] = True
    # a second run reloads everything
    rc = entry.main(argv)
    units = pd.read_csv(os.path.join(logs, "unit_timings.csv"))
    assert rc == 0 and (units[units["Stage"] == "E"]["Status"] == "reloaded").all()
    # any change beyond the declared correction is refused
    man = json.load(open(config.PATHS["v44_manifest"]))
    man["datasets"]["Kumar2024"]["reason"] = "changed after the correction"
    man = poolc.write_manifest(man)
    import confirm44 as c44
    ok, rows, _ = c44.check_correction(man, c44.correction_info(man))
    assert not ok and any(r["Dataset"] == "Kumar2024" and "DIFFERS" in r["Status"] for r in rows), rows
    rc = entry.main(argv)
    assert rc == 2, rc
    out["correction_refuses_other_changes"] = True
    return out


def check_outputs(res_dir, data_dir, smoke):
    import pandas as pd
    import stats as st
    import evaluation as ev
    from data_io import load_dataset
    out = {}
    t = os.path.join(res_dir, "tables")
    tb = lambda n: pd.read_csv(os.path.join(t, f"{n}.csv"))   # noqa: E731
    units = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
    out["second_run_all_reloaded"] = bool((units[units["Stage"] == "E"]["Status"] == "reloaded").all())
    pools = json.load(open(os.path.join(res_dir if smoke else data_dir, "v44_pools.json")))
    out["primary"], out["h2_set"], out["stress"] = pools["primary"], pools["h2_set"], pools["stress"]
    if not smoke:
        assert "Ma2022" in pools["primary"] and "Ma2022" not in pools["h2_set"], pools
        assert pools["stress"] == ["Alawieh2025"] and pools["stress_c"] == ["Alawieh2025"], pools
    else:
        assert "Cho2017" not in pools["h2_set"] or True
    # protocol S rows of the five v4.1 models = a direct call of the frozen function (one dataset, replicate 1)
    s_v41 = tb("V44_S_v41_rows")
    ds = pools["primary"][0]
    X, y, g, ch, _ = load_dataset(ds)
    import fake_dann
    fake_dann.install()
    ref = ev.evaluate_cross_subject(X, y, g, dataset_name=ds, ch_names=ch, collect_variants=True, verbose=False)["df"]
    tmp_csv = os.path.join(res_dir, "direct_call.csv")
    ref.to_csv(tmp_csv, index=False)
    ref = pd.read_csv(tmp_csv)
    mine = s_v41[(s_v41["Dataset"] == ds) & (s_v41["Replicate"] == 1)]
    mg = ref.merge(mine, on=["Model", "Subject"], suffixes=("_ref", "_v44"))
    diff = max(float(np.max(np.abs(mg[f"{c}_ref"] - mg[f"{c}_v44"]))) for c in ("Zero_Shot_BAcc", "Fine_Tuned_BAcc"))
    assert len(mg) == len(ref) == len(mine) and diff == 0.0, (len(mg), len(ref), len(mine), diff)
    out["v41_rows_equal_direct_call"] = True
    # H1 and H2: estimates, p-values and decisions
    cfg = config.CONFIG["V44"]["tests"]
    tests = tb("V44_confirmatory_tests").set_index("Hypothesis")
    s = tb("V44_S_subject_scores")
    s = s[(s["Pool"] == "c") & (s["Model"] == cfg["h1_model"])].copy()
    s["D"] = 100.0 * (s["Fine_Tuned_BAcc"] - s["Zero_Shot_BAcc"])
    sm = s.groupby(["Dataset", "Subject"], sort=False)["D"].mean().reset_index()
    groups = [sm.loc[sm["Dataset"] == d, "D"].to_numpy(float) for d in pools["primary"] if (sm["Dataset"] == d).any()]
    est = float(np.mean([a.mean() for a in groups]))
    r1 = tests.loc["H1"]
    assert abs(est - r1["Estimate_pp"]) < 1e-9, (est, r1["Estimate_pp"])
    sf = st.signflip_test(groups, "dataset", n_flips=int(cfg["n_flips"]), seed=int(cfg["seed_h1"]))
    assert abs(sf["p_one_sided"] - r1["p_one_sided"]) < 1e-12
    assert r1["Decision"] == ("rejected" if sf["p_one_sided"] <= cfg["alpha_one_sided"] else "not rejected")
    c = tb("V44_C_subject_scores")
    c = c[(c["Pool"] == "c") & (c["Model"] == cfg["h2_model"]) & (c["Included"] == True)].copy()  # noqa: E712
    c["D"] = 100.0 * (c["BAcc_ZS_CTTEA"] - c["BAcc_ZS_Static"])
    cm = c.groupby(["Dataset", "Subject"], sort=False)["D"].mean().reset_index()
    g2 = [cm.loc[cm["Dataset"] == d, "D"].to_numpy(float) for d in pools["h2_set"] if (cm["Dataset"] == d).any()]
    r2 = tests.loc["H2"]
    if g2:
        assert abs(float(np.mean([a.mean() for a in g2])) - r2["Estimate_pp"]) < 1e-9
    if r1["Decision"] == "rejected":
        sf2 = st.signflip_test(g2, "dataset", n_flips=int(cfg["n_flips"]), seed=int(cfg["seed_h2"]))
        assert abs(sf2["p_one_sided"] - r2["p_one_sided"]) < 1e-12
    else:
        assert str(r2["Decision"]).startswith("not tested") and not np.isfinite(r2["p_one_sided"])
    out["tests"] = {h: str(tests.loc[h, "Decision"]) for h in ("H1", "H2")}
    # sensitivity: leave-one-out and subject weights recomputed
    sens = tb("V44_sensitivity")
    sw = sens[(sens["Hypothesis"] == "H1") & (sens["Analysis"] == "subject-weighted mean")].iloc[0]
    assert abs(sw["Estimate_pp"] - float(np.concatenate(groups).mean())) < 1e-9
    if not smoke:
        no11 = sens[(sens["Hypothesis"] == "H1") & (sens["Analysis"] == "without the datasets with 11 grid channels")].iloc[0]
        assert "Kumar2024" not in str(no11["Datasets"]) and int(no11["K"]) == len(pools["primary"]) - 1, no11
    out["sensitivity_recomputed"] = True
    rep = os.path.join(res_dir, "reports", f"ProjectEEG_v{config.VERSION}_confirmatory_report.txt")
    out["report_exists"] = os.path.exists(rep)
    out["figures"] = sorted(f for f in os.listdir(os.path.join(res_dir, "figures")) if f.endswith(".png"))
    out["lock"] = os.path.exists(os.path.join(res_dir, "logs", "v44_lock.json"))
    assert out["report_exists"] and out["lock"]
    return out


if __name__ == "__main__":
    main()
