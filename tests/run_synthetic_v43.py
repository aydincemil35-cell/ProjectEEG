"""End-to-end test of the v4.3 development study on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v43.py [--smoke] [--workers N] [--keep]

--smoke   main.py --smoke: 3 development datasets + BNCI2014_001 (8 subjects, 2 folds, 1 epoch, 2 replicates)
default   the frozen v4.3 configuration: all 12 datasets of pools a and b written as synthetic checkpoints (the five
          former held-out datasets with a v4.2-style manifest and their SHA-256), 5 folds, 3 replicates, 100,000 sign
          flips; the Forenzo2023 audit reads synthetic run files given with --forenzo-dir (pymatreader is replaced by an
          .npz reader). The verification (V) cannot match v4.1 on synthetic data: --continue-on-difference.
EEGNet-DANN is replaced by tests/fake_dann.FakeDANN. Cho2017 is written class-blocked (all left, then all right), as
its MOABB loader stores it, so the order audit must exclude it from the CausalTTEA set.

Checks: the run finishes; a second run reloads every unit; the pools and the CausalTTEA set follow the audit rules; the
protocol S rows of the five v4.1 models equal a direct call of evaluate_cross_subject; the estimates equal the mean of
the dataset means of the replicate-averaged subject values; the decisions follow plan section 5; report and figures
exist.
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
import config  # noqa: E402,F401

import numpy as np  # noqa: E402

# name: (subjects, trials per subject, samples, effect, class order)
SPECS = {
    "Cho2017": (20, 60, 400, 0.6, "blocked"), "Dreyer2023": (20, 100, 400, 0.5, "alternating"),
    "Lee2019_MI": (16, 60, 400, 0.6, "alternating"), "Weibo2014": (10, 80, 400, 0.6, "random"),
    "Stieger2021": (20, 70, 400, 0.4, "random"), "Brandl2020": (12, 80, 400, 0.5, "alternating"),
    "Yang2025": (20, 80, 400, 0.4, "random"), "Forenzo2023": (10, 74, 400, 0.3, "random"),
    "Liu2024": (10, 40, 320, 0.3, "alternating"), "PhysionetMI": (12, 44, 400, 0.5, "alternating"),
    "Shin2017A": (10, 60, 400, 0.5, "alternating"), "BNCI2014_001": (9, 72, 400, 0.6, "alternating"),
}
FORMER = ["Weibo2014", "Stieger2021", "Brandl2020", "Yang2025", "Forenzo2023"]


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def _order(rng, y, how):
    if how == "blocked":
        return np.argsort(y, kind="stable")
    if how == "random":
        return rng.permutation(len(y))
    return np.arange(len(y))


def write_all(data_dir):
    import heldout
    from data_io import write_dataset_checkpoint, _physionet_variant_filename
    from synthetic_data import make_subject_trials, CH_POOL
    ck = os.path.join(data_dir, "checkpoints")
    os.makedirs(ck, exist_ok=True)
    man = {"version": "4.2", "datasets": {}}
    for i, (name, (n_sub, n_tr, n_t, eff, how)) in enumerate(SPECS.items()):
        rng = np.random.default_rng(900 + i)
        Xs, ys, gs = [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, n_tr, CH_POOL, n_t, effect=eff, shift=0.15 * rng.normal())
            X = X * np.linspace(1.0, 1.3, len(X))[:, None, None].astype(np.float32)     # slow drift in the session
            o = _order(rng, y, how)
            Xs.append(X[o])
            ys.append(y[o])
            gs.extend([f"{name}_S{s:03d}"] * len(y))
        X, y, g = np.concatenate(Xs), np.concatenate(ys).astype(np.int64), np.array(gs)
        if name == "PhysionetMI":
            path = os.path.join(ck, _physionet_variant_filename("filter_only"))
            np.savez(path, X=X, y=y, groups=g, ch_names=np.array(CH_POOL))
        else:
            path = write_dataset_checkpoint(name, heldout.ds_cfg_for(name), CH_POOL, X, y, g, out_dir=ck)
        if name in FORMER:
            man["datasets"][name] = {"status": "included", "checkpoint": os.path.basename(path),
                                     "checkpoint_sha256": heldout._sha256(path)}
    with open(os.path.join(data_dir, "v42_manifest_synthetic.json"), "w") as fh:
        json.dump(man, fh, indent=2)
    # Forenzo2023 subject 1, first session: 3 run files (synthetic event tables; read by the .npz stand-in reader)
    fz = os.path.join(data_dir, "forenzo_subject01")
    os.makedirs(fz, exist_ok=True)
    rng = np.random.default_rng(5)
    for r in range(1, 4):
        n_ev = 25
        lat = np.cumsum(rng.uniform(4.5, 9.0, size=n_ev)) * 1000.0
        with open(os.path.join(fz, f"Subject01_Session1_LR_MI_R{r:02d}.mat"), "wb") as fh:   # keep the .mat name
            np.savez(fh, latency=lat, duration=rng.uniform(2.0, 6.0, size=n_ev) * 1000.0,
                     targets=rng.integers(1, 3, size=n_ev), n_samples=int(lat[-1] + 8000), fs=1000.0)
    with open(os.path.join(fz, "Subject01_Session2_LR_MI_R01.mat"), "wb") as fh:
        fh.write(b"not read")
    return man


def npz_forenzo_reader(path):
    with open(path, "rb") as fh:
        d = np.load(fh)
        return {"fs": float(d["fs"]), "n_samples": int(d["n_samples"]), "targets": [int(t) for t in d["targets"]],
                "latency": [float(v) for v in d["latency"]], "duration": [float(v) for v in d["duration"]], "type": []}


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    workers = _arg("--workers", "2")
    tmp = tempfile.mkdtemp(prefix="projecteeg_v43_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    fake_dann.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    write_all(data_dir)
    config.PATHS["v42_manifest"] = os.path.join(data_dir, "v42_manifest_synthetic.json")
    import order_audit
    order_audit.read_forenzo_run = npz_forenzo_reader
    if config.DEVELOPMENT_PLAN_HASH == "PENDING":       # before the plan is frozen (development of v4.3 only)
        config.DEVELOPMENT_PLAN_HASH = config.development_plan_hash()
        config.V43_SETTINGS_HASH = config.get_v43_settings_hash()
    import main as entry
    argv = ["--v43", "--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", str(workers), "--no-zip",
            "--continue-on-difference", "--forenzo-dir", os.path.join(data_dir, "forenzo_subject01")]
    argv += ["--smoke"] if smoke else []
    rc = entry.main(argv)
    print(f" first run exit code {rc}")
    rc2 = entry.main(argv)
    print(f" resume run exit code {rc2}")
    checks = check_outputs(res_dir, data_dir, smoke)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc, rc2, checks


def check_outputs(res_dir, data_dir, smoke):
    import pandas as pd
    import evaluation as ev
    from data_io import load_dataset
    out = {}
    t = os.path.join(res_dir, "tables")
    tb = lambda n: pd.read_csv(os.path.join(t, f"{n}.csv"))   # noqa: E731
    units = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
    out["second_run_all_reloaded"] = bool((units[units["Stage"] == "H"]["Status"] == "reloaded").all())
    pools = json.load(open(os.path.join(res_dir if smoke else data_dir, "v43_pools.json")))
    out["pool_a"], out["cttea_set"] = pools["pool_a"], pools["cttea_set"]
    assert "Cho2017" not in pools["cttea_set"], "class-blocked Cho2017 must not be in the CausalTTEA set"
    oa_t = tb("H_order_audit")
    cho = oa_t[oa_t["Dataset"] == "Cho2017"].iloc[0]
    assert cho["Median_Runs_z"] < -3 and not bool(cho["O2_Classes_Interleaved"]), cho
    if not smoke:
        assert "Forenzo2023" in pools["pool_a"], pools
        assert "Brandl2020" not in pools["cttea_set"]          # O1
        files = tb("H_files")
        assert (files[files["Former_Heldout"]]["Status"] == "SHA-256 as in v4.2").all(), files
    # protocol S rows of the five v4.1 models = a direct call of the frozen function (one dataset, replicate 1)
    s_v41 = tb("H_S_v41_rows")
    ds = "Lee2019_MI"
    X, y, g, ch, _ = load_dataset(ds)
    import fake_dann
    fake_dann.install()
    ref = ev.evaluate_cross_subject(X, y, g, dataset_name=ds, ch_names=ch, collect_variants=True, verbose=False)["df"]
    tmp_csv = os.path.join(res_dir, "direct_call.csv")           # same CSV round trip as the saved tables
    ref.to_csv(tmp_csv, index=False)
    ref = pd.read_csv(tmp_csv)
    mine = s_v41[(s_v41["Dataset"] == ds) & (s_v41["Replicate"] == 1)]
    mg = ref.merge(mine, on=["Model", "Subject"], suffixes=("_ref", "_v43"))
    diff = max(float(np.max(np.abs(mg[f"{c}_ref"] - mg[f"{c}_v43"]))) for c in ("Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Swapped_BAcc"))
    assert len(mg) == len(ref) == len(mine) and diff == 0.0, (len(mg), len(ref), len(mine), diff)
    out["v41_rows_equal_direct_call"] = True
    # estimates = mean of dataset means of the replicate-averaged subject values
    con = tb("H_contrasts")
    s = tb("H_S_subject_scores")
    s["D"] = 100.0 * (s["Fine_Tuned_BAcc"] - s["Zero_Shot_BAcc"])
    for _, r in con[(con["Contrast"] == "S1")].iterrows():
        sub = s[(s["Pool"] == r["Pool"]) & (s["Model"] == r["Model"])]
        est = sub.groupby(["Dataset", "Subject"])["D"].mean().groupby("Dataset").mean().mean()
        assert abs(est - r["Estimate_pp"]) < 1e-9, (r["Model"], est, r["Estimate_pp"])
    c = tb("H_C_subject_scores")
    c = c[c["Included"] == True]  # noqa: E712
    for _, r in con[(con["Contrast"] == "C2")].iterrows():
        sub = c[(c["Pool"] == r["Pool"]) & (c["Model"] == r["Model"])].copy()
        sub["D"] = 100.0 * (sub["BAcc_ZS_CTTEA"] - sub["BAcc_ZS_Static"])
        est = sub.groupby(["Dataset", "Subject"])["D"].mean().groupby("Dataset").mean().mean()
        assert abs(est - r["Estimate_pp"]) < 1e-9, (r["Model"], est, r["Estimate_pp"])
    out["estimates_recomputed"] = True
    # decisions follow the rules
    dec = tb("H_decisions").set_index("Decision")
    c2 = con[(con["Pool"] == "a") & (con["Contrast"] == "C2") & (con["Model"] == "Master ensemble")]
    if len(c2) and np.isfinite(c2.iloc[0].get("RE_HKSJ_CI_Lo", np.nan)):
        r = c2.iloc[0]
        expect = bool(r["RE_HKSJ_CI_Lo"] > 0 and r["Share_Loss_GT_2pp"] < r["Share_Gain_GT_2pp"])
        assert bool(dec.loc["D1", "Holds"]) == expect
    out["decisions"] = {k: str(v) for k, v in dec["Outcome"].items()}
    rep = os.path.join(res_dir, "reports", f"ProjectEEG_v{config.VERSION}_development_report.txt")
    out["report_exists"] = os.path.exists(rep)
    out["figures"] = sorted(f for f in os.listdir(os.path.join(res_dir, "figures")) if f.endswith(".png"))
    out["reproduction_statuses"] = sorted(set(tb("H_reproduction_check")["Status"]))
    print(" checks:", out)
    return out


if __name__ == "__main__":
    main()
