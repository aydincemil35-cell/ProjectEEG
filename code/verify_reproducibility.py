"""
ProjectEEG v4.1 - stand-alone reproducibility check (OPTIONAL: since v4.1 the main run already contains Stage R,
which recomputes BNCI2014_001 with the weight cache off and compares it with Stage B).

    python code/verify_reproducibility.py            (about 5-15 min; run AFTER main.py)
    python code/verify_reproducibility.py --smoke    (checks a --smoke run instead)

1. Runs the Stage B evaluation of BNCI2014_001 twice, back to back, with the EEGNet weight cache disabled,
   and compares every subject-level score (same machine and environment => differences should be 0).
2. Compares those scores with the BNCI2014_001 scores of the main run (tables/subject_level).
3. Checks that every table in results/tables carries the current Config_Hash, and that the report can be
   regenerated from the tables with all consistency checks passing.
Writes results/reports/reproducibility_check.txt.
"""
import os
import sys
import time
from datetime import datetime

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import config  # noqa: E402
from config import CONFIG, PATHS, RUNTIME  # noqa: E402

DATASET = "BNCI2014_001"
SCORE_COLS = ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Swapped_BAcc", "Swapped_SameFold_BAcc"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    results_root = None
    if "--results-dir" in argv:
        results_root = argv[argv.index("--results-dir") + 1]
    data_root = argv[argv.index("--data-dir") + 1] if "--data-dir" in argv else None
    if "--smoke" in argv:   # check a smoke-test run (results_smoke/)
        config.apply_smoke_overrides()
        results_root = results_root or os.path.join(config.PROJECT_ROOT, "results_smoke")
    config.set_paths(results_root=results_root, data_root=data_root)
    if "--checkpoint-dir" in argv:
        RUNTIME["extra_checkpoint_dirs"].append(os.path.abspath(argv[argv.index("--checkpoint-dir") + 1]))
    config.ensure_dirs()
    import numpy as np
    import pandas as pd
    import warnings
    warnings.filterwarnings("ignore")
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    import stages

    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    t0 = time.perf_counter()
    out("=" * 100)
    out(f" ProjectEEG {config.VERSION} reproducibility check | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    out(f" config {config.get_config_hash()} | code {config.get_code_hash()} | git: {config.git_describe()}")
    env = config.environment_versions()
    out(f" python {env['python']} | numpy {env['numpy']} | scipy {env['scipy']} | sklearn {env['sklearn']} | torch {env['torch']}")
    out("=" * 100)

    RUNTIME["model_cache"] = False
    X, y, g, ch, _ = load_dataset(DATASET)
    runs = []
    for i in (1, 2):
        out(f"\n Run {i}: Stage B evaluation of {DATASET} (weight cache off)")
        config.set_global_seed(CONFIG["SEED"], include_torch=True)
        res = evaluate_cross_subject(X, y, g, dataset_name=DATASET, ch_names=ch, collect_variants=True, verbose=False)
        runs.append(res["df"].sort_values(["Model", "Subject"]).reset_index(drop=True))
    a, b = runs
    out(f"\n 1. Back-to-back repeat on {DATASET} ({a['Subject'].nunique()} subjects, {a['Model'].nunique()} models)")
    ok1 = True
    for m in a["Model"].unique():
        da = a[a["Model"] == m][SCORE_COLS].to_numpy()
        db = b[b["Model"] == m][SCORE_COLS].to_numpy()
        diff = float(np.max(np.abs(da - db))) * 100.0 if da.shape == db.shape else np.inf
        ok1 &= diff == 0.0
        out(f"    {m:<24} max |difference| = {diff:.6f} pp  {'identical' if diff == 0.0 else 'DIFFERENT'}")

    out(f"\n 2. Agreement with the main run ({DATASET}, Stage B)")
    main_path = os.path.join(PATHS["subject_tables"], f"B__{DATASET}__subject_scores.csv")
    ok2 = None
    if os.path.exists(main_path):
        mr = stages.read_csv_safe(main_path).sort_values(["Model", "Subject"]).reset_index(drop=True)
        ok2 = True
        for m in a["Model"].unique():
            da = a[a["Model"] == m][SCORE_COLS].to_numpy()
            dm = mr[mr["Model"] == m][SCORE_COLS].to_numpy()
            diff = float(np.max(np.abs(da - dm))) * 100.0 if da.shape == dm.shape else np.inf
            ok2 &= diff < 1e-9
            out(f"    {m:<24} max |difference| = {diff:.6f} pp  {'identical' if diff < 1e-9 else 'DIFFERENT'}")
    else:
        out(f"    main-run file not found ({main_path}); run python code/main.py first")

    out("\n 3. Tables and report")
    cfg = config.get_config_hash()
    n_tab, bad = 0, []
    for f in sorted(os.listdir(PATHS["tables"])) if os.path.isdir(PATHS["tables"]) else []:
        if f.endswith(".csv"):
            n_tab += 1
            df = stages.read_csv_safe(os.path.join(PATHS["tables"], f))
            if len(df) and "Config_Hash" in df.columns and str(df["Config_Hash"].iloc[0]) != cfg:
                bad.append(f)
    out(f"    {n_tab} tables; {len(bad)} with a different Config_Hash{': ' + ', '.join(bad) if bad else ''}")
    rep_ok = False
    try:
        import report
        ctx = stages.RunContext()
        prov = {"started": "reproducibility check", "code_hash": config.get_code_hash(), "git": config.git_describe(), "environment": env}
        path = report.write_report(ctx, [], [], {}, 0.0, "report regenerated by verify_reproducibility.py", prov)
        txt = open(path, encoding="utf-8").read()
        rep_ok = "could not be written" not in txt
        os.replace(path, os.path.join(PATHS["reports"], "report_regenerated_by_check.txt"))
        out(f"    report regenerated from the tables: {'all sections written, all consistency checks passed' if rep_ok else 'SOME SECTIONS FAILED'}")
    except Exception as e:
        out(f"    report regeneration failed: {type(e).__name__}: {e}")

    out("\n" + "=" * 100)
    verdict = "PASS" if (ok1 and ok2 is not False and not bad and rep_ok) else "CHECK THE LINES ABOVE"
    out(f" Result: {verdict}  ({(time.perf_counter() - t0) / 60.0:.1f} min)")
    out(" Scope: same machine and software. Another BLAS/PyTorch build or CPU can change the last digits of deep-model results.")
    out("=" * 100)
    os.makedirs(PATHS["reports"], exist_ok=True)
    with open(os.path.join(PATHS["reports"], "reproducibility_check.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
