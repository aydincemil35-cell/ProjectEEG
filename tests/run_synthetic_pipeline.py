"""End-to-end test of the development stages (main.py --development; the v4.1 pipeline) on synthetic data
(no real EEG, no torch needed). The v4.2 confirmatory flow is tested by tests/run_synthetic_confirmatory.py.

    python tests/run_synthetic_pipeline.py [--keep] [--default-config] [--workers N] [--n-sub N]

--default-config runs the real (non-smoke) configuration (5 folds, all stages and datasets) on the small
synthetic data; without it the --smoke configuration is used. --workers N (default 1) runs the long stages in N
worker processes.

EEGNet-DANN is replaced by tests/fake_dann.FakeDANN (a deterministic classical stand-in), so this checks
orchestration, nested inner validation, parallel execution, resume logic, statistics, figures and report
generation, not deep-learning accuracy. Checks at the end:
  * second run reloads every unit (no recomputation);
  * C-2 references equal the Stage B models subject by subject (C2_reference_check);
  * Stage R reproduces Stage B exactly (R_reproducibility);
  * every table carries the current Config_Hash.
"""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402,F401  (first: fixes the BLAS thread count before numpy is imported, as main.py does)


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    keep = "--keep" in sys.argv
    workers = _arg("--workers", "1")
    tmp = tempfile.mkdtemp(prefix="projecteeg_v42_dev_test_")
    data_dir = os.path.join(tmp, "data")
    res_dir = os.path.join(tmp, "results")
    import fake_dann
    from synthetic_data import build_synthetic_checkpoints
    fake_dann.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    files = build_synthetic_checkpoints(os.path.join(data_dir, "checkpoints"), n_sub=int(_arg("--n-sub", "10")))
    print(f" synthetic checkpoints: {len(files)} files in {data_dir}")
    import main as entry
    argv = ["--development", "--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", str(workers), "--no-zip"]
    if "--default-config" not in sys.argv:
        argv = ["--smoke"] + argv
    rc = entry.main(argv)
    print(f" first run exit code {rc}")
    rc2 = entry.main(argv)   # second run must reload every unit from its marker
    print(f" resume run exit code {rc2}")
    checks = check_outputs(res_dir)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc, rc2, checks


def check_outputs(res_dir):
    import pandas as pd
    import config
    out = {}
    t = os.path.join(res_dir, "tables")
    units = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
    out["second_run_all_reloaded"] = bool((units["Status"] == "reloaded").all())
    p = os.path.join(t, "C2_reference_check.csv")
    if os.path.exists(p) and os.path.getsize(p) > 1:
        c2 = pd.read_csv(p)
        out["c2_reference_max_diff"] = float(c2["Max_Abs_Diff_pp"].max())
    p = os.path.join(t, "R_reproducibility.csv")
    if os.path.exists(p) and os.path.getsize(p) > 1:
        r = pd.read_csv(p)
        out["r_status"] = ";".join(r["Status"].astype(str))
    hashes = set()
    for f in os.listdir(t):
        if f.endswith(".csv") and os.path.getsize(os.path.join(t, f)) > 1:
            df = pd.read_csv(os.path.join(t, f))
            if "Config_Hash" in df.columns:
                hashes |= set(df["Config_Hash"].astype(str))
    out["config_hashes"] = sorted(hashes)
    out["report_exists"] = os.path.exists(os.path.join(res_dir, "reports", f"ProjectEEG_v{config.VERSION}_report.txt"))
    print(" checks:", out)
    return out


if __name__ == "__main__":
    main()
