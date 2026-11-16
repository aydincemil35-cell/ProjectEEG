"""End-to-end test of the v4.2 confirmatory flow on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_confirmatory.py [--workers N] [--keep] [--smoke]

Without --smoke the real (frozen) configuration is used: 5 folds, 3 cross-validation replicates, 100,000 sign flips.
Three synthetic 'held-out' datasets are written under candidate names (Weibo2014, Brandl2020, Stieger2021) together
with a complete manifest, as heldout.prepare_heldout would leave them; the other candidates are excluded by the
metadata step (MOABB is not importable here). The verification (V) runs on the synthetic BNCI2014_001 and cannot
match v4.1, so --continue-on-difference is passed. EEGNet-DANN is replaced by tests/fake_dann.FakeDANN.

Checks: the run finishes; a second run reloads every unit; decisions follow the fixed-sequence rule; the estimate
equals the mean of the dataset means of the replicate-averaged Δ; the report and figures exist; the lock holds the
manifest hash.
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
import config  # noqa: E402,F401  (first: fixes the BLAS thread count before numpy is imported, as main.py does)


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


HELDOUT_SYNTH = {"Weibo2014": (10, 60, 560, 0.9), "Brandl2020": (12, 80, 560, 0.5), "Stieger2021": (16, 64, 400, 0.7)}


def write_heldout(data_dir):
    """Synthetic held-out checkpoints + a complete manifest in the format of heldout.py."""
    import numpy as np
    import heldout
    from data_io import write_dataset_checkpoint
    from synthetic_data import make_subject_trials, CH_POOL
    man = {"version": "4.2", "rules": {k: config.CONFIG["HELDOUT"][k] for k in ("min_trials_per_subject", "min_subjects",
                                                                                 "min_grid_channels", "probe_screen")},
           "plan_hash": heldout.plan_hash(), "datasets": {}, "moabb": "synthetic", "mne": "synthetic"}
    for i, (name, (n_sub, n_tr, n_t, eff)) in enumerate(HELDOUT_SYNTH.items()):
        rng = np.random.default_rng(500 + i)
        Xs, ys, gs = [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, n_tr, CH_POOL, n_t, effect=eff, shift=0.15 * rng.normal())
            Xs.append(X)
            ys.append(y)
            gs.extend([f"{name}_S{s:03d}"] * len(y))
        path = write_dataset_checkpoint(name, heldout.ds_cfg_for(name), CH_POOL, np.concatenate(Xs), np.concatenate(ys).astype(np.int64),
                                        np.array(gs), out_dir=os.path.join(data_dir, "checkpoints"))
        man["datasets"][name] = {"dataset": name, "status": "included", "stage": "assembled", "reason": "meets all rules (synthetic)",
                                 "subjects_included": list(range(1, n_sub + 1)), "n_subjects_included": n_sub,
                                 "trials": n_sub * n_tr, "n_grid_channels": 21, "samples": n_t, "window_s": [0.5, 0.5 + n_t / 160.0],
                                 "checkpoint": os.path.basename(path), "checkpoint_sha256": heldout._sha256(path)}
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "heldout_manifest.json"), "w") as fh:
        json.dump(man, fh, indent=2)


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    workers = _arg("--workers", "1")
    tmp = tempfile.mkdtemp(prefix="projecteeg_v42_conf_")
    data_dir = os.path.join(tmp, "data")
    res_dir = os.path.join(tmp, "results")
    import fake_dann
    from synthetic_data import build_synthetic_checkpoints
    fake_dann.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"      # MOABB / pymatreader are not needed for synthetic data
    build_synthetic_checkpoints(os.path.join(data_dir, "checkpoints"), n_sub=int(_arg("--n-sub", "10")))
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    if not smoke:
        write_heldout(data_dir)
    import main as entry
    argv = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", str(workers), "--no-zip",
            "--continue-on-difference", "--v42"] + (["--smoke"] if smoke else [])     # 4.6.0: the default mode is no longer v4.2
    rc = entry.main(argv)
    print(f" first run exit code {rc}")
    rc2 = entry.main(argv)
    print(f" resume run exit code {rc2}")
    checks = check_outputs(res_dir, smoke)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc, rc2, checks


def check_outputs(res_dir, smoke):
    import numpy as np
    import pandas as pd
    out = {}
    t = os.path.join(res_dir, "tables")
    units = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
    out["second_run_all_reloaded"] = bool((units["Status"] == "reloaded").all())
    conf = pd.read_csv(os.path.join(t, "G_confirmatory_tests.csv"))
    outc = pd.read_csv(os.path.join(t, "G_subject_outcomes.csv"))
    raw = pd.read_csv(os.path.join(t, "G_subject_scores_all_replicates.csv"))
    n_rep = len(config.CONFIG["HELDOUT"]["replicates"])
    assert raw.groupby("Dataset")["Replicate"].nunique().eq(n_rep).all()
    # estimate = mean over datasets of the dataset means of the replicate-averaged Δ (recomputed from the raw rows)
    raw["D"] = 100.0 * (raw["Fine_Tuned_BAcc"] - raw["Zero_Shot_BAcc"])
    for _, r in conf.iterrows():
        sub = raw[raw["Model"] == r["Model"]].groupby(["Dataset", "Subject"])["D"].mean().groupby("Dataset").mean()
        assert abs(sub.mean() - r["Estimate_pp"]) < 1e-9, (r["Model"], sub.mean(), r["Estimate_pp"])
    # fixed-sequence rule
    alpha = float(conf["Alpha_one_sided"].iloc[0])
    go = True
    for _, r in conf.sort_values("Order").iterrows():
        if not go:
            assert r["Decision"].startswith("not tested"), r
        elif r["p_one_sided"] <= alpha:
            assert r["Decision"] == "rejected", r
        else:
            assert r["Decision"] == "not rejected", r
            go = False
    out["decisions"] = list(conf["Decision"])
    out["estimates"] = [round(float(v), 3) for v in conf["Estimate_pp"]]
    out["p_one_sided"] = [round(float(v), 5) for v in conf["p_one_sided"]]
    rep = os.path.join(res_dir, "reports", f"ProjectEEG_v{config.VERSION}_confirmatory_report.txt")
    out["report_exists"] = os.path.exists(rep)
    out["report_failed_sections"] = open(rep, encoding="utf-8").read().count("could not be written") if out["report_exists"] else -1
    out["figures"] = sorted(f for f in os.listdir(os.path.join(res_dir, "figures")) if f.endswith(".png"))
    with open(os.path.join(res_dir, "logs", "confirmatory_lock.json")) as fh:
        lock = json.load(fh)
    man_path = os.path.join(res_dir, "heldout_manifest.json") if smoke else os.path.join(os.path.dirname(res_dir), "data", "heldout_manifest.json")
    with open(man_path) as fh:
        man = json.load(fh)
    out["lock_matches_manifest"] = lock["manifest_hash"] == man["manifest_hash"]
    out["included"] = man["included"]
    out["subject_scores_sha"] = __import__("hashlib").sha256(
        raw.drop(columns=["D"]).sort_values(["Dataset", "Replicate", "Model", "Subject"]).to_csv(index=False).encode()).hexdigest()[:16]
    print(" checks:", out)
    return out


if __name__ == "__main__":
    main()
