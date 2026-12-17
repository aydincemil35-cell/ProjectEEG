"""
ProjectEEG code release 4.5.0 (frozen core v4.3.1) - main entry point.

v4.7 (release 4.7.0, docs/CONFIRMATORY_PLAN_V47.md):
    python code/main.py --v47-import FOLDER   copy the BNCI2014_001 checkpoint (equivalence check, Stage V, smoke test)
    python code/main.py --v47 --smoke         the v4.7 analysis on stand-in data (results_smoke/; measures the run time)
    python code/main.py --v47-build           (data environment) loader equivalence, pinned listings, probe, subjects,
                                              usable sessions as npz, manifest data/v47_manifest.json; resumable;
                                              --raw-dir PATH for the downloads (default D:\\ProjectEEG_data\\raw)
    python code/main.py --v47                 the v4.7 confirmatory analysis (analysis environment)

v4.7.2 (release 4.7.2, docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md; outputs in results_v472/, caches in data/cache_v472/):
    python code/main.py --v472-build          (data environment) rules R1-R4 on the locked 4.7.1 data: rescaled copies in
                                              data/v472/, the raw check of three subject-sessions (network), duplicated
                                              recordings, data/v472_manifest.json; resumable; --raw-dir as --v47-build
    python code/main.py --v472 --smoke        the v4.7.2 analysis on stand-in data (results_smoke/v472/)
    python code/main.py --v472                the corrected v4.7 analysis (analysis environment); stops unless the
                                              amendment is committed and pushed (--v472-skip-git-check: recorded as not
                                              verified); --report-only rebuilds the report from the saved tables

v4.8 (release 4.8.0; outputs in results_v48/):
    python code/main.py --v48-inventory FOLDER [--v48-inventory FOLDER ...]
                                              read-only data inventory of every dataset used in v4.1-v4.7 (analysis
                                              environment): files and SHA-256, subjects, trials, channels, trial order,
                                              amplitude per subject-session, flat channels, large trials, covariance rank,
                                              exact and near copies; the given folders are only read; no accuracy

v4.8 (release 4.8.1, docs/DESCRIPTIVE_PLAN_V48.md; outputs in results_v48/, caches in data/cache_v48/):
    python code/main.py --v48-import FOLDER [--v48-import FOLDER ...]
                                              copy the files of the inventory (V48I_files.csv) and the three locked tables
                                              into data/, each checked against its SHA-256; the folders are only read
    python code/main.py --v48 --smoke         the v4.8 analysis on stand-in data (results_smoke/v48/; measures run time)
    python code/main.py --v48                 the descriptive v4.8 analysis (analysis environment): frozen check, inputs,
                                              preflight, Stage V, lock, Stage R, 72 units, completeness gate, reproduction
                                              check, summaries, report; stops unless the plan is committed and pushed
                                              (--v48-skip-git-check: recorded as not verified); --report-only rebuilds
                                              the report from the saved tables

BCI Meeting 2027 leakage and unit-error study (releases 4.9.0-4.9.2, docs/LEAKAGE_PLAN_BCI27.md; outputs in results_bci2027/,
caches in data/cache_bci2027/):
    python code/main.py --bci27-import FOLDER [--bci27-import FOLDER ...]
                                              copy the five session-1 checkpoints (from the v4.8 folder), the v4.7 manifest
                                              and the XEnvHybridGraz 4.7.1 files (from the v4.7 folder) into data/, each
                                              checked against its SHA-256; the folders are only read
    python code/main.py --bci27 --smoke       every code path on the imported data (8 subjects per dataset, one epoch;
                                              results_smoke/bci27/; numbers are not results)
    python code/main.py --bci27               the study: frozen check, inputs, git gate, lock, units (real errors, axis U,
                                              axis L seed 1, axis L seeds 2-3, C2), completeness gate (stops with no summary
                                              when incomplete), summaries, report;
                                              resumes after a stop (same command); --bci27-skip-c2 ends without C2;
                                              --bci27-skip-git-check (recorded as not verified); --report-only rebuilds
                                              the report with the git state and the C2 setting recorded by the run

    python code/main.py --v45-build      (data environment) build session 2 of Lee2019_MI, BNCI2014_001 and Stieger2021 into
                                         data/session2/ with the fail-closed rules S1-S5 of docs/DEV_PLAN_V45.md; resumable;
                                         hours, mostly downloads; writes data/v45_manifest.json
    python code/main.py --smoke          the v4.5 machinery on synthetic stand-in data (8 subjects, 2 folds, 1 epoch,
                                         2 replicates); results_smoke/; numbers mean nothing; measures the time per unit
    python code/main.py                  the v4.5 development study of returning users (docs/DEV_PLAN_V45.md):
                                           check of the frozen system, the plan and the session-2 manifest (SHA-256)
                                           V  verification: the frozen pipeline reproduces v4.1 on this machine
                                           one unit per dataset and replicate (9 units, resumable): frozen evaluation of
                                           session 1, then the six session-2 arms (population, online alignment, carry-over)
                                           statistics, decision rules, choice for v4.6, figures, report, results zip
                                         resumes automatically if interrupted (same command)
    python code/main.py --v45b           v4.5 Part B (docs/DEV_PLAN_V45_PART_B.md): TSMNet and EEG-SimpleConv on the same
                                         session-2 data and arms; needs the finished Part A in the same results
                                         folder (its tables are read, not written); --v45b --smoke on stand-in data
    python code/main.py --report-only    rebuild the analyses, figures and report from the saved tables
    python code/main.py --check-data     only check that the session-1 checkpoints and the session-2 files are in place, and
                                         their SHA-256 (about a minute)
    python code/main.py --v44            the v4.4 confirmatory study and its tools (finished; kept so its report can be rebuilt)
    python code/main.py --v42            the v4.2 confirmatory study (finished; kept so its report can be rebuilt)
    python code/main.py --development    the v4.1 development run (Stages A-R) with this code

Options:
    --continue-on-difference       evaluate even if the verification (V) does not reproduce v4.1 exactly
    --workers N                    parallel worker processes (default: automatic). Results do not depend on N.
    --cache-dir PATH               caches (default: data/cache, or a local folder outside OneDrive)
    --checkpoint-dir PATH          also look for checkpoint_*.npz files in PATH
    --no-model-cache, --no-zip, --results-dir PATH, --data-dir PATH, --fresh, --yes
    --v44-build mode only: --recheck-env (repeat the data-environment check of plan 3.2; 4.4.3), --v44-skip,
                                   --allow-other-moabb
    v4.2 mode only: --skip-heldout NAME[:reason], --accept-build-errors, --prepare-only, --check-heldout
    Development mode only: --stages B,C1,C2,D,E,E4,R, --allow-download, --run-heldout
"""
import os
import sys
import json
import time
import glob
import shutil
import zipfile
import argparse
import logging
import platform
import traceback
from datetime import datetime

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import config  # noqa: E402  (sets thread environment variables before numpy is imported)
import release  # noqa: F401,E402  (sets config.CODE_RELEASE; config.py stays byte-identical to 4.4.0)
from config import CONFIG, PATHS, RUNTIME, VERSION  # noqa: E402

LONG_STAGES = ["B", "C1", "C2", "D", "E", "E4", "R"]


class _Tee:
    def __init__(self, stream, fh):
        self.stream, self.fh = stream, fh

    def write(self, data):
        try:
            self.stream.write(data)
        except Exception:
            pass
        try:
            # progress bars (carriage-return updates of downloads) go to the console only, not into run.log
            if "\r" in data:
                data = "\n".join(seg.split("\r")[-1] for seg in data.split("\n"))
                if not data.strip():
                    return
            self.fh.write(data)
            self.fh.flush()
        except Exception:
            pass

    def flush(self):
        for s in (self.stream, self.fh):
            try:
                s.flush()
            except Exception:
                pass

    def isatty(self):
        return False


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=f"ProjectEEG v{VERSION}", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    p.add_argument("--check-data", action="store_true")
    p.add_argument("--check-heldout", action="store_true")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--fresh", action="store_true")
    p.add_argument("--report-only", action="store_true")
    p.add_argument("--workers", default="auto")
    p.add_argument("--checkpoint-dir", action="append", default=[])
    p.add_argument("--cache-dir", default=None)
    p.add_argument("--allow-download", action="store_true")
    p.add_argument("--run-heldout", action="store_true")
    p.add_argument("--no-model-cache", action="store_true")
    p.add_argument("--no-zip", action="store_true")
    p.add_argument("--stages", default="")
    p.add_argument("--results-dir", default=None)
    p.add_argument("--data-dir", default=None, help="folder that contains checkpoints/ (default: ./data)")
    p.add_argument("--yes", action="store_true", help="do not ask before deleting with --fresh")
    p.add_argument("--delete-locked-results", action="store_true",
                   help="with --fresh: also delete a results folder that holds a lock (release 4.5.4)")
    p.add_argument("--development", action="store_true", help="run the v4.1 development stages instead of the v4.3 study")
    p.add_argument("--prepare-only", action="store_true")
    p.add_argument("--skip-heldout", action="append", default=[])
    p.add_argument("--keep-raw", action="store_true")
    p.add_argument("--accept-build-errors", action="store_true")
    p.add_argument("--continue-on-difference", action="store_true")
    p.add_argument("--v42", action="store_true", help="the v4.2 confirmatory study instead of the v4.3 development study")
    p.add_argument("--forenzo-dir", default=None, help="folder with the Forenzo2023 subject-1 .mat files (audit)")
    p.add_argument("--v43", action="store_true", help="the v4.3 development study (finished; kept so its report can be rebuilt)")
    p.add_argument("--v45-build", action="store_true", help="build session 2 of the three development datasets (data environment, "
                                                         "docs/DEV_PLAN_V45.md section 3)")
    p.add_argument("--v45b", action="store_true", help="v4.5 Part B: TSMNet and EEG-SimpleConv (docs/DEV_PLAN_V45_PART_B.md)")
    p.add_argument("--v44", action="store_true", help="the v4.4 confirmatory analysis on pool c (finished; kept so its report can be rebuilt)")
    p.add_argument("--v44-build", action="store_true", help="build pool c (data environment, plan section 3)")
    p.add_argument("--v44-skip", action="append", default=[], help="NAME[:reason] candidate left out of the build "
                   "(a declared deviation, recorded in the manifest)")
    p.add_argument("--allow-other-moabb", action="store_true", help="build with another MOABB/MNE than the plan requires "
                   "(a declared deviation, recorded in the manifest)")
    p.add_argument("--recheck-env", action="store_true", help="with --v44-build: repeat the data-environment check of "
                   "plan 3.2 even if it is recorded as passed (4.4.3)")
    p.add_argument("--v46-import", action="append", default=[], metavar="FOLDER",
                   help="v4.6: copy the session-1 inputs from an earlier project folder (the v4.4 folder and the v4.5 folder; "
                        "docs/CONFIRMATORY_PLAN_V46.md section 3.3)")
    p.add_argument("--v46-build", action="store_true", help="v4.6: build session 2 of pool c and Ma2022's session 1 (data "
                   "environment, docs/CONFIRMATORY_PLAN_V46.md section 3)")
    p.add_argument("--v46", action="store_true", help="v4.6: the confirmatory analysis (analysis environment)")
    p.add_argument("--v47-import", action="append", default=[], metavar="FOLDER",
                   help="v4.7: copy the BNCI2014_001 checkpoint from an earlier project folder (docs/CONFIRMATORY_PLAN_V47.md "
                        "section 12, item 11)")
    p.add_argument("--v47-build", action="store_true", help="v4.7: build the unseen datasets (data environment, "
                   "docs/CONFIRMATORY_PLAN_V47.md section 3)")
    p.add_argument("--v47", action="store_true", help="v4.7: the confirmatory analysis (analysis environment)")
    p.add_argument("--raw-dir", default=None, help="v4.7 build: folder for the raw downloads (default D:\\ProjectEEG_data\\raw "
                   "on Windows); deleted subject by subject")
    p.add_argument("--v472-build", action="store_true", help="v4.7.2: rules R1-R4 of amendment 1 on the locked 4.7.1 data "
                   "(data environment, docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md section 3)")
    p.add_argument("--v472", action="store_true", help="v4.7.2: the corrected v4.7 analysis (analysis environment)")
    p.add_argument("--v472-skip-git-check", action="store_true", help="v4.7.2: run although the amendment is not seen as "
                   "committed and pushed (recorded in the report as not verified)")
    p.add_argument("--v48-inventory", action="append", default=[], metavar="FOLDER",
                   help="v4.8: read-only data inventory of an earlier project folder (repeatable; the first folder that holds "
                        "a file is the one read, copies elsewhere must be byte-identical)")
    p.add_argument("--v48-import", action="append", default=[], metavar="FOLDER",
                   help="v4.8: copy the inventory's files and the locked tables from an earlier project folder (repeatable; "
                        "read only)")
    p.add_argument("--v48", action="store_true", help="v4.8: the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md)")
    p.add_argument("--bci27-import", action="append", default=[], metavar="FOLDER",
                   help="BCI 2027 study: copy its inputs from these project folders (SHA-256 checked; read only)")
    p.add_argument("--bci27", action="store_true", help="BCI 2027 leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md)")
    p.add_argument("--bci27-skip-c2", action="store_true", help="BCI 2027 study: end without condition C2 (recorded)")
    p.add_argument("--bci27-skip-git-check", action="store_true", help="BCI 2027 study: run although the plan is not seen "
                   "as committed and pushed (recorded as not verified)")
    p.add_argument("--v48-skip-git-check", action="store_true", help="v4.8: run although the plan is not seen as committed "
                   "and pushed (recorded in the report as not verified)")
    return p.parse_args(argv)


def onedrive_paths():
    """4.4.3: the project, data, results and cache folders that lie inside a OneDrive folder."""
    seen = []
    for what, path in (("project", config.PROJECT_ROOT), ("data", PATHS.get("data")), ("results", PATHS.get("results")),
                       ("cache", PATHS.get("cache"))):
        if path and "onedrive" in os.path.abspath(str(path)).lower():
            seen.append((what, os.path.abspath(str(path))))
    return seen


def warn_onedrive():
    """4.4.3: an explicit warning (the run continues) when a project folder is inside OneDrive. OneDrive may keep only
    online copies of files, delete local copies when space is freed, and upload gigabytes during a run. On 2026-11-08
    freeing OneDrive space deleted every local file larger than 300 KB of the project."""
    seen = onedrive_paths()
    RUNTIME["project_in_onedrive"] = bool(seen)
    if not seen:
        return False
    print("!" * 100)
    print(" WARNING: these folders are inside OneDrive:")
    for what, path in seen:
        print(f"   {what:<8} {path}")
    print(" OneDrive can replace local files by online-only copies, delete them when it frees space, and upload gigabytes")
    print(" during a run; on 2026-11-08 freeing OneDrive space deleted the project's local files larger than 300 KB.")
    print(" Move the project to a local folder outside OneDrive (for example C:\\Projeler\\, README 'Installing from")
    print(" scratch'). This run continues.")
    print("!" * 100)
    return True


def _default_cache_root(data_root):
    """data/cache, unless the project is inside a OneDrive folder: then a local folder, so OneDrive does not
    upload gigabytes of cache files while the run is going."""
    if "onedrive" in os.path.abspath(data_root).lower():
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
        return os.path.join(base, "ProjectEEG", "cache"), True
    return os.path.join(data_root, "cache"), False


def setup_runtime(args):
    if args.smoke:
        config.apply_smoke_overrides()
    v472 = bool(getattr(args, "v472", False) or getattr(args, "v472_build", False))
    if v472:
        # release 4.7.2 (amendment 1, G3): its own results folder and new, empty caches
        from v472_settings import V472
        default_results = V472["folders"]["results_smoke" if args.smoke else "results"]
    elif getattr(args, "v48_inventory", None):
        # release 4.8.0: the inventory writes only into its own results folder
        from v48_settings import V48I
        default_results = V48I["folders"]["results_smoke" if args.smoke else "results"]
    elif getattr(args, "bci27", False) or getattr(args, "bci27_import", None):
        # release 4.9.0: the BCI 2027 study has its own results folder and caches (plan section 2)
        from bci27_settings import BCI27
        default_results = BCI27["folders"]["results_smoke" if args.smoke else "results"]
    elif getattr(args, "v48", False) or getattr(args, "v48_import", None):
        # release 4.8.1: the v4.8 analysis has its own results folder and new, empty caches (plan section 2)
        from v48_settings import V48
        default_results = V48["folders"]["results_smoke" if args.smoke else "results"]
    else:
        default_results = "results_smoke" if args.smoke else "results"
    results_root = args.results_dir or os.path.join(config.PROJECT_ROOT, *default_results.split("/"))
    data_root = os.path.abspath(args.data_dir or os.path.join(config.PROJECT_ROOT, "data"))
    cache_root, moved = (os.path.abspath(args.cache_dir), False) if args.cache_dir else _default_cache_root(data_root)
    if v472 and not args.cache_dir:
        cache_root = os.path.join(os.path.dirname(cache_root), V472["folders"]["cache"])
    if (getattr(args, "v48", False) or getattr(args, "v48_import", None)) and not v472 and not args.cache_dir:
        from v48_settings import V48
        cache_root = os.path.join(os.path.dirname(cache_root), V48["folders"]["cache"])
    if (getattr(args, "bci27", False) or getattr(args, "bci27_import", None)) and not args.cache_dir:
        from bci27_settings import BCI27
        cache_root = os.path.join(os.path.dirname(cache_root), BCI27["folders"]["cache"])
    if args.smoke and not args.cache_dir:
        cache_root = os.path.join(cache_root, "smoke")
    config.set_paths(results_root=results_root, data_root=data_root, cache_root=cache_root)
    RUNTIME["cache_outside_onedrive"] = moved
    RUNTIME["keep_raw"] = bool(args.keep_raw)
    if args.smoke:
        # v4.4: the pool c manifest, pools and build state of a smoke test stay inside results_smoke/
        PATHS["v44_manifest"] = os.path.join(results_root, "v44_manifest.json")
        PATHS["v44_pools"] = os.path.join(results_root, "v44_pools.json")
        PATHS["v44_staging"] = os.path.join(results_root, "poolc_build")
        if getattr(args, "v44_build", False):
            PATHS["checkpoints"] = os.path.join(results_root, "poolc_checkpoints")
        # held-out machinery on stand-ins: MOABB's FakeDataset (random signals, no download) goes through the real
        # download/build code; its checkpoint and the manifest stay inside results_smoke/
        config.CONFIG["DATASETS"]["FakeDataset"] = {
            "enabled": False, "moabb_class": "FakeDataset", "group": "Held-out", "active_tmin": 0.5, "active_tmax": 3.0,
            "max_sessions": 1,
            "init_kwargs": {"event_list": ["left_hand", "right_hand"], "n_sessions": 2, "n_runs": 1, "n_subjects": 8,
                            "channels": list(config.SENSORIMOTOR_21_CHANNELS), "sfreq": 128, "duration": 150, "seed": 42}}
        RUNTIME["heldout_candidates_override"] = ["FakeDataset"]
        PATHS["heldout_checkpoints"] = os.path.join(results_root, "heldout_checkpoints")
        PATHS["heldout_manifest"] = os.path.join(results_root, "heldout_manifest.json")
        PATHS["v43_pools"] = os.path.join(results_root, "v43_pools.json")
        RUNTIME["extra_checkpoint_dirs"] = list(RUNTIME.get("extra_checkpoint_dirs", [])) + [PATHS["heldout_checkpoints"]]
    RUNTIME["v47_raw_dir"] = getattr(args, "raw_dir", None)
    RUNTIME["allow_download"] = bool(args.allow_download)
    RUNTIME["model_cache"] = not args.no_model_cache
    RUNTIME["extra_checkpoint_dirs"] = list(RUNTIME.get("extra_checkpoint_dirs", [])) + [os.path.abspath(d) for d in args.checkpoint_dir]
    from parallel import auto_workers
    if str(args.workers).lower() == "auto":
        n, info = auto_workers(threads_per_worker=CONFIG.get("CPU_THREADS", 4))
        RUNTIME["workers"], RUNTIME["workers_info"] = n, info
    else:
        RUNTIME["workers"], RUNTIME["workers_info"] = max(1, int(args.workers)), {"set_by": "--workers"}
    if args.fresh and not args.report_only:
        # results and the two caches; never the held-out download/build state (data/, heldout_build/)
        targets = [PATHS["results"], PATHS["cov_cache"], PATHS["model_cache"]]
        # release 4.5.4 (finding M4): a results folder with a lock holds locked results; --fresh alone does not delete it
        locks = sorted(glob.glob(os.path.join(PATHS["results"], "logs", "*lock*.json")))
        if locks and not args.delete_locked_results:
            print(" STOP: --fresh would delete locked results:\n   " + "\n   ".join(locks) +
                  "\n Use a new results folder (--results-dir) instead. Only if these results are already archived elsewhere, add "
                  "--delete-locked-results.")
            sys.exit(2)
        if not args.yes and sys.stdin.isatty():
            ans = input(" --fresh will delete:\n   " + "\n   ".join(targets) + "\n Continue? [y/N] ").strip().lower()
            if ans not in ("y", "yes"):
                print(" Cancelled.")
                sys.exit(1)
        for t in targets:
            if os.path.isdir(t):
                shutil.rmtree(t, ignore_errors=True)
    config.ensure_dirs()


def setup_logging():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    fh = open(os.path.join(PATHS["logs"], "run.log"), "a", encoding="utf-8")
    sys.stdout = _Tee(sys.stdout, fh)
    sys.stderr = _Tee(sys.stderr, fh)
    logging.basicConfig(filename=os.path.join(PATHS["logs"], "warnings.log"), level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    import warnings
    warnings.filterwarnings("ignore")
    try:
        import mne
        mne.set_log_level("WARNING")
    except Exception:
        pass


def _plan_hash(name="ANALYSIS_PLAN.md"):
    p = os.path.join(config.PROJECT_ROOT, "docs", name)
    if not os.path.exists(p):
        return "missing"
    import hashlib
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def lock_differences(env, lock_name="requirements_analysis_lock.txt"):
    """4.4.3: {package: (lock version, installed version)} for the packages the run records whose version differs from
    the analysis-environment lock file. A difference is reported, not refused: Stage V decides whether the pipeline
    still reproduces v4.1."""
    import re
    path = os.path.join(config.PROJECT_ROOT, lock_name)
    if not os.path.exists(path):
        return {}
    pins = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;#]+)", line.strip())
        if m:
            pins[m.group(1).lower().replace("_", "-")] = m.group(2)
    names = {"sklearn": "scikit-learn"}
    out = {}
    for mod, ver in env.items():
        pin = pins.get(names.get(mod, mod).lower())
        if pin is not None and str(ver) != pin:
            out[names.get(mod, mod)] = (pin, str(ver))
    return out


def write_provenance(ctx):
    env = config.environment_versions()
    lock_diff = lock_differences(env)
    if lock_diff:
        print(" NOTE: package versions differ from requirements_analysis_lock.txt (4.4.3; Stage V checks the results):")
        for pkg, (want, have) in sorted(lock_diff.items()):
            print(f"   {pkg:<14} lock {want:<14} installed {have}")
    prov = {
        "version": VERSION, "started": datetime.now().isoformat(timespec="seconds"), "run_id": ctx.run_id,
        "config_hash": ctx.config_hash, "core_code_hash": ctx.core_code_hash, "code_hash": config.get_code_hash(),
        "analysis_plan_hash": _plan_hash(),
        "confirmatory_plan_hash": _plan_hash("CONFIRMATORY_PLAN.md"), "pipeline_hash": config.get_pipeline_hash(),
        "development_plan_hash": _plan_hash("DEVELOPMENT_PLAN.md"), "v43_settings_hash": config.get_v43_settings_hash(),
        "v44_plan_hash": config.v44_plan_hash(), "v44_settings_hash": config.get_v44_settings_hash(),
        "code_release": config.CODE_RELEASE,
        "code_files": config.code_file_hashes(), "git": config.git_describe(), "environment": env,
        "runtime": {k: v for k, v in RUNTIME.items()}, "paths": PATHS, "argv": sys.argv,
        "cpu_count": os.cpu_count(), "machine": platform.machine(),
        "lock_differences": lock_diff,
    }
    with open(os.path.join(PATHS["logs"], "provenance.json"), "w", encoding="utf-8") as fh:
        json.dump(prov, fh, indent=2, default=str)
    with open(os.path.join(PATHS["logs"], "config_used.json"), "w", encoding="utf-8") as fh:
        json.dump(CONFIG, fh, indent=2, default=str)
    lines = [f"# packages used by this run (ProjectEEG {VERSION}, {prov['started']})"]
    pip_names = {"sklearn": "scikit-learn"}
    for mod, ver in env.items():
        if mod in ("python", "platform"):
            continue
        lines.append(f"{pip_names.get(mod, mod)}=={ver}" if ver != "not installed" else f"# {mod}: not installed")
    with open(os.path.join(PATHS["logs"], "requirements_used.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return prov


class StageTimer:
    def __init__(self):
        self.rows = []
        self.path = os.path.join(PATHS["logs"], "stage_timings.csv")

    def run(self, stage, label, fn, ctx, *args, **kwargs):
        import pandas as pd
        print("\n" + "=" * 100 + f"\n Stage {stage}: {label}   ({datetime.now().strftime('%H:%M:%S')})\n" + "=" * 100)
        t0 = time.perf_counter()
        start = datetime.now().isoformat(timespec="seconds")
        n_units_before = len(ctx.unit_log)
        status, result = "ok", None
        try:
            result = fn(ctx, *args, **kwargs)
        except Exception as e:
            status = f"failed: {type(e).__name__}: {e}"
            ctx.failures[f"Stage {stage}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        secs = time.perf_counter() - t0
        units = ctx.unit_log[n_units_before:]
        self.rows.append({"Stage": stage, "Label": label, "Start": start, "Seconds": round(secs, 1), "Minutes": round(secs / 60.0, 2),
                          "Units_Computed": sum(1 for u in units if u["Status"].startswith("computed")),
                          "Units_Reloaded": sum(1 for u in units if u["Status"] == "reloaded"),
                          "Unit_Compute_Minutes": round(sum(float(u.get("Seconds", 0.0) or 0.0) for u in units) / 60.0, 2),
                          "Status": status})
        pd.DataFrame(self.rows).to_csv(self.path, index=False)
        pd.DataFrame(ctx.unit_log).to_csv(os.path.join(PATHS["logs"], "unit_timings.csv"), index=False)
        print(f" Stage {stage} finished in {secs / 60.0:.1f} min ({status})")
        return result


def print_inventory(inv):
    print(f"\n {'Dataset':<30} {'Status':<8} {'Subjects':>8} {'Expected':>8} {'Trials':>7} {'Ch':>3} {'Samples':>7} {'Eval min':>8}  File")
    print(" " + "-" * 120)
    for r in inv.to_dict("records"):
        if r.get("Status") == "ok":
            print(f" {r['Dataset']:<30} {'ok':<8} {int(r['Loaded_N']):>8} {int(r['Expected_N'] or 0):>8} {int(r['Trials']):>7} "
                  f"{int(r['Channels']):>3} {int(r['Samples']):>7} {int(r.get('Eval_Trials_Min', 0)):>8}  {r['File']}")
        else:
            note = str(r.get("Note", ""))
            note = ("expected file: " + note.split(" was not found")[0]) if " was not found" in note else note[:150]
            print(f" {r['Dataset']:<30} {r.get('Status', '?'):<8} {'-':>8} {int(r['Expected_N'] or 0):>8}  {note}")
    if (inv["Status"] != "ok").any():
        print("\n Folders searched: " + "; ".join([PATHS["checkpoints"]] + RUNTIME.get("extra_checkpoint_dirs", [])))
        print(" Copy the files with: python tools/import_checkpoints.py \"<old ProjectEEG results folder>\"  (see data/checkpoints/README.txt)")


def check_heldout(ctx):
    import pandas as pd
    from data_io import heldout_candidates_report
    from stages import save_table
    rows = heldout_candidates_report(config.HELDOUT_CANDIDATES, CONFIG["ACTIVE_DATASETS"])
    df = pd.DataFrame(rows)
    save_table(df, "A_heldout_candidates", ctx)
    print(f"\n {'Dataset':<20} {'available':<10} {'subjects':>8} {'left/right':>10} {'eligible so far':>16}  classes / note")
    print(" " + "-" * 110)
    for r in rows:
        print(f" {r['Dataset']:<20} {str(r.get('Available')):<10} {str(r.get('Subjects', '-')):>8} {str(r.get('Left_Right', '-')):>10} "
              f"{str(r.get('Eligible_So_Far', '-')):>16}  {r.get('Classes', r.get('Note', ''))}")
    print(f"\n Saved: {os.path.join(PATHS['tables'], 'A_heldout_candidates.csv')} (nothing was downloaded)")
    return df


def zip_results(name):
    """One zip of the whole results folder (to send back), next to the results folder."""
    root = PATHS["results"]
    out = os.path.join(os.path.dirname(root), name)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for d, _, files in os.walk(root):
            for f in files:
                p = os.path.join(d, f)
                if p.endswith(".tmp"):
                    continue
                zf.write(p, os.path.relpath(p, os.path.dirname(root)))
    return out


def main(argv=None):
    args = parse_args(argv)
    setup_runtime(args)
    setup_logging()
    warn_onedrive()
    t_start = time.perf_counter()
    if args.development or args.check_heldout or (args.check_data and args.v42):
        return run_development(args, t_start)
    if args.bci27_import:
        return run_bci27_import(args)
    if args.bci27:
        return run_bci27(args, t_start)
    if args.v48_inventory:
        return run_v48_inventory(args, t_start)
    if args.v48_import:
        return run_v48_import(args)
    if args.v48:
        return run_v48(args, t_start)
    if args.v472_build:
        return run_v472_build(args, t_start)
    if args.v472:
        return run_v472(args, t_start)
    if args.v47_import:
        return run_v47_import(args)
    if args.v47_build:
        return run_v47_build(args, t_start)
    if args.v47:
        return run_v47(args, t_start)
    if args.v46_import:
        return run_v46_import(args)
    if args.v46_build:
        return run_v46_build(args, t_start)
    if args.v46:
        return run_v46(args, t_start)
    if args.v45_build:
        return run_v45_build(args, t_start)
    if args.v44_build:
        return run_v44_build(args, t_start)
    if args.check_data and args.v43:
        return run_v43_check_data()
    if args.check_data and args.v44:
        return run_v44_check_data()
    if args.check_data:
        return run_v45_check_data()
    if args.v42:
        return run_confirmatory(args, t_start)
    if args.v43:
        return run_v43(args, t_start)
    if args.v44:
        return run_v44(args, t_start)
    if args.v45b:
        return run_v45b(args, t_start)
    return run_v45(args, t_start)


def parallel_phase(todo, ctx, timer, workers):
    """Computes the given units in worker processes; failures are recorded for the stage functions."""
    import parallel
    payload = {"config": CONFIG, "paths": dict(PATHS), "runtime": {k: v for k, v in RUNTIME.items() if k != "in_worker"},
               "sys_path": list(sys.path), "init_hook": os.environ.get("PROJECTEEG_WORKER_INIT_HOOK")}
    t0 = time.perf_counter()
    res = parallel.run_units_parallel(todo, workers, payload, ctx.run_id)
    for key, r in res.items():
        if r["status"] != "ok":
            ctx.parallel_failed[key] = (r["error"], bool(r.get("retryable")))
    timer.rows.append({"Stage": "PAR", "Label": f"parallel phase ({workers} workers)", "Start": "",
                       "Seconds": round(time.perf_counter() - t0, 1), "Minutes": round((time.perf_counter() - t0) / 60.0, 2),
                       "Units_Computed": sum(1 for r in res.values() if r["status"] == "ok"), "Units_Reloaded": 0,
                       "Unit_Compute_Minutes": round(sum(r.get("seconds", 0.0) for r in res.values()) / 60.0, 2),
                       "Status": "ok" if all(r["status"] == "ok" for r in res.values()) else
                       f"{sum(1 for r in res.values() if r['status'] != 'ok')} unit(s) failed"})
    return res


def _print_banner(ctx, prov, mode):
    workers = int(RUNTIME["workers"])
    print("=" * 100)
    print(f" ProjectEEG code release {config.CODE_RELEASE} (frozen core {VERSION}) | {mode}")
    if "BCI 2027" in mode:
        import bci27_settings
        plan_h = bci27_settings.plan_hash()
    elif "v4.8" in mode:
        import v48_settings
        plan_h = v48_settings.plan_hash()
    elif "v4.7" in mode:
        import v47_settings
        plan_h = v47_settings.plan_hash()
    elif "v4.6" in mode:
        import v46_settings
        plan_h = v46_settings.plan_hash()
    elif "v4.5" in mode:
        import v45_settings
        plan_h = v45_settings.plan_hash()
    else:
        plan_h = None
    plan_h = plan_h or (prov.get("v44_plan_hash") if "v4.4" in mode else
              (prov.get("development_plan_hash") if mode_is_v43(mode) else prov["confirmatory_plan_hash"]))
    print(f" started {prov['started']} | config {ctx.config_hash} | code {prov['code_hash']} | plan "
          f"{plan_h} | pipeline "
          f"{prov['pipeline_hash']} | git: {prov['git']}")
    print(f" results -> {PATHS['results']}")
    print(f" data    <- {', '.join([PATHS['checkpoints']] + RUNTIME['extra_checkpoint_dirs'])}")
    print(f" caches  -> {PATHS['cache']}" + ("   (outside OneDrive, so OneDrive does not sync the cache files)" if RUNTIME.get("cache_outside_onedrive") else ""))
    wi = RUNTIME.get("workers_info", {})
    mem = wi.get("available_memory_gb")
    print(f" workers : {workers} x {CONFIG.get('CPU_THREADS', 4)} threads" + (
        f"   (automatic: {wi.get('logical_cpus')} logical CPUs, {mem:.1f} GB free memory)" if mem else
        ("   (automatic)" if "logical_cpus" in wi else "   (--workers)")))
    env = prov["environment"]
    print(f" python {env['python']} | numpy {env['numpy']} | scipy {env['scipy']} | sklearn {env['sklearn']} | "
          f"mne {env['mne']} | moabb {env['moabb']} | torch {env['torch']}")
    print("=" * 100)


def mode_is_v43(mode):
    return "v4.3" in mode or "development study" in mode


def _parse_skip(values):
    out = {}
    for v in values or []:
        name, _, reason = str(v).partition(":")
        if name.strip():
            out[name.strip()] = reason.strip() or "declared by the user before the evaluation"
    return out


def _sha_ok(path, expected):
    import heldout
    return os.path.exists(path) and (not expected or heldout._sha256(path) == expected)


def run_confirmatory(args, t_start):
    import pandas as pd
    import stages
    import heldout
    import confirmatory as cf
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("smoke test (stand-in data, 1 epoch; numbers are NOT results)" if args.smoke else
            ("report only" if args.report_only else ("held-out preparation only" if args.prepare_only else "confirmatory held-out study")))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    plan_h = heldout.plan_hash()
    frozen_ok, frozen_rows = config.frozen_pipeline_check()
    print(f" confirmatory plan hash {plan_h} (frozen: {config.CONFIRMATORY_PLAN_HASH}) | "
          + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}" for n, a, b in frozen_rows))
    if not args.smoke and not args.report_only:
        if plan_h != config.CONFIRMATORY_PLAN_HASH:
            print("\n STOP: docs/CONFIRMATORY_PLAN.md differs from the frozen plan. Restore the original file (from the v4.2 zip).")
            return 2
        if not frozen_ok:
            print("\n STOP: the evaluation code or its settings differ from v4.1 (see the line above). The confirmatory run "
                  "must use the unchanged v4.1 pipeline; restore models.py / evaluation.py / config.py from the v4.2 zip.")
            return 2
    man, lock = heldout.load_manifest(), None
    if not args.report_only and not os.environ.get("PROJECTEEG_SKIP_PREFLIGHT"):
        missing = []
        for mod, pkg in (("moabb", "moabb==1.7.2"), ("pymatreader", "pymatreader")):
            try:
                __import__(mod)
            except Exception:
                missing.append(pkg)
        if missing:
            print(f"\n STOP: the held-out download/build needs {', '.join(missing)} (MOABB reads some datasets with "
                  f"pymatreader). Install with:  pip install {' '.join(missing)}   and start the same command again.")
            return 2
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") != "ok":
            print(f"\n STOP: the development checkpoint of {cf.VERIFY_DATASET} is needed for the verification and was not found "
                  f"({row.get('Note', '')[:200]}).\n Move the v4.1 data first: python tools/import_checkpoints.py "
                  "\"..\\ProjectEEG_v4.1\\data\\checkpoints\" --move")
            return 2
        v = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)", cf.stage_v_verification, ctx)
        passed = cf.verification_passed(v)
        if v is not None and len(v):
            r = v.iloc[0]
            print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                  + ("  - expected in the smoke test (8 subjects, 1 epoch cannot reproduce v4.1)" if args.smoke else ""))
        if not passed and not args.smoke and not args.continue_on_difference:
            print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv). Most likely a "
                  "package version changed since v4.1 (compare logs/requirements_used.txt with v4.1). Send results/logs/run.log "
                  "and tables/V_verification.csv. To evaluate anyway: add --continue-on-difference (it is recorded in the report).")
            return 2
        extra = heldout.smoke_standins(["BNCI2014_001", "Cho2017"]) if args.smoke else None
        man = timer.run("H", "held-out datasets: eligibility, download and build",
                        lambda c: heldout.prepare_heldout(_parse_skip(args.skip_heldout), args.accept_build_errors, extra), ctx)
        heldout.print_manifest(man)
        if man is None:
            return 3
        try:
            shutil.copy2(PATHS["heldout_manifest"], os.path.join(PATHS["logs"], "heldout_manifest.json"))
        except Exception:
            pass
        if not man.get("complete"):
            if man.get("stopped"):
                print(f"\n STOPPED: {man['stopped']}.\n The raw data of finished candidates have already been deleted. Free "
                      "more disk space (python tools/clean_heldout_downloads.py --development lists the raw data of the "
                      "development datasets, which v4.2 does not need), or declare that dataset a practical exclusion "
                      "with --skip-heldout \"NAME:download size\", then run the same command again.")
            print("\n The held-out preparation is not finished (see the table above and logs/heldout_build.log). Run the same "
                  "command again to continue; finished subjects are kept. A candidate whose first subject cannot be loaded "
                  "in two runs is excluded automatically as 'build failed'.")
            return 3
        if args.prepare_only:
            print("\n Held-out preparation finished (--prepare-only). Start the evaluation with: python code/main.py")
            return 0
        ok, lock = cf.check_or_write_lock(man, plan_h)
        if not ok:
            print(f"\n STOP: a confirmatory evaluation was already started with manifest {lock.get('manifest_hash')} and plan "
                  f"{lock.get('plan_hash')} ({lock.get('started')}); the current manifest/plan differ. The evaluation runs once.")
            return 2
        for name in man.get("included", []):
            e = man["datasets"][name]
            path = e.get("checkpoint_path") or os.path.join(heldout.heldout_checkpoint_dir(), str(e.get("checkpoint")))
            if not _sha_ok(path, e.get("checkpoint_sha256")):
                print(f"\n STOP: the checkpoint of {name} ({path}) is missing or differs from the manifest.")
                return 2
        units = cf.units_g(man)
        workers = int(RUNTIME["workers"])
        print(f"\n Evaluation: {len(man.get('included', []))} held-out dataset(s) x {len(CONFIG['HELDOUT']['replicates'])} "
              f"replicates = {len(units)} units")
        if workers > 1 and units:
            todo = [u for u in units if not _marker_matches(ctx, u)]
            if todo:
                parallel_phase(todo, ctx, timer, workers)
        timer.run("G", "held-out evaluation", lambda c: cf.stage_g_collect(c, man), ctx)
    else:
        try:
            with open(cf.lock_path(), "r", encoding="utf-8") as fh:
                lock = json.load(fh)
        except Exception:
            lock = None
    res = timer.run("G-stats", "confirmatory analysis (plan section 4) and secondary analyses", lambda c: cf.stage_g_stats(c, man), ctx) or {}
    import figures
    import report_confirmatory
    figs = timer.run("FIG", "figures", lambda c: figures.make_confirmatory_figures(), ctx) or []
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "ctx": ctx, "plan_hash": plan_h, "plan_expected": config.CONFIRMATORY_PLAN_HASH,
            "manifest": man, "lock": lock, "frozen": (frozen_ok, frozen_rows), "total_min": total_min,
            "continued_on_difference": bool(args.continue_on_difference)}
    rep_path = timer.run("REPORT", "report", lambda c: report_confirmatory.write_confirmatory_report(info, timer.rows, figs), ctx)
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{VERSION}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min. Report: {rep_path}")
    conf = stages.load_table("G_confirmatory_tests")
    if len(conf) and "Decision" in conf.columns:
        for _, r in conf.iterrows():
            print(f"   {r['Hypothesis']} {r['Model']:<24} Δ {r['Estimate_pp']:+.2f} pp  one-sided p {r['p_one_sided']:.5f}  -> {r['Decision']}")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see the report and logs/run.log:")
        for k, v in ctx.failures.items():
            print(f"   - {k}: {v}")
    print("=" * 100)
    return 1 if ctx.failures else 0


def run_v43(args, t_start):
    """The v4.3 development study (docs/DEVELOPMENT_PLAN.md)."""
    import stages
    import confirmatory as cf
    import order_audit as oaud
    import dev_stages as dst
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.3 smoke test (3 development datasets + 1 stress dataset, 8 subjects, 1 epoch; numbers are NOT results)"
            if args.smoke else ("v4.3 report only" if args.report_only else "v4.3 development study"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    plan_h, set_h = config.development_plan_hash(), config.get_v43_settings_hash()
    frozen_ok, frozen_rows = config.frozen_pipeline_check()
    print(f" development plan {plan_h} (frozen {config.DEVELOPMENT_PLAN_HASH}) | V43 settings {set_h} (frozen "
          f"{config.V43_SETTINGS_HASH}) | " + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}"
                                                       for n, a, b in frozen_rows))
    if not args.smoke and not args.report_only:
        if plan_h != config.DEVELOPMENT_PLAN_HASH or set_h != config.V43_SETTINGS_HASH:
            print("\n STOP: docs/DEVELOPMENT_PLAN.md or CONFIG['V43'] differs from the frozen plan. Restore the original files "
                  "(from the v4.3 zip).")
            return 2
        if not frozen_ok:
            print("\n STOP: the evaluation code or its settings differ from v4.1 (see the line above). v4.3.1 must use the "
                  "v4.1 pipeline with only the probability clip added; restore models.py / evaluation.py / config.py "
                  "from the v4.3.1 zip.")
            return 2
    v = CONFIG["V43"]
    all_ds = list(dict.fromkeys(v["pool_a"] + v["pool_b"] + list(v.get("audited", {}))))
    pools = None
    if not args.report_only:
        files = timer.run("O-1", "data files and SHA-256 of the former held-out checkpoints",
                          lambda c: _v43_files(c, all_ds), ctx)
        if not oaud.files_ok(files):
            bad = files[~files["Status"].isin(["found", "SHA-256 as in v4.2", "same content, other file name"])] \
                if files is not None and len(files) else None
            print("\n STOP: data files are missing or differ from v4.2:")
            if bad is not None:
                for _, r in bad.iterrows():
                    print(f"   {r['Dataset']}: {r['Status'][:160]}")
            print(" Move the data of v4.2 first: python tools/import_checkpoints.py \"..\\ProjectEEG_v4.2\\data\\checkpoints\" --move")
            return 2
        pools = timer.run("O-2", "audits: Forenzo2023 events and trial order -> pools (fixed once)",
                          lambda c: _v43_pools(c, args.forenzo_dir), ctx)
        if pools is None:
            print("\n STOP: the audits could not be completed (see above). Pool membership must be fixed before any "
                  "evaluation. Run the same command again once the cause is fixed; to audit Forenzo2023 from files you "
                  "already have, add --forenzo-dir \"<folder with Subject01_Session*_LR_MI_R*.mat>\".")
            return 2
        print(f"\n Pools: a = {', '.join(pools['pool_a'])}\n        b = {', '.join(pools['pool_b'])}\n"
              f" CausalTTEA analysis set: {', '.join(pools['cttea_set']) or 'none'} (pool b, descriptive: "
              f"{', '.join(pools['cttea_descriptive']) or 'none'})")
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                      + ("  - expected in the smoke test" if args.smoke else ""))
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv). Most likely "
                      "a package version changed since v4.2 (compare logs/requirements_used.txt). To evaluate anyway: add "
                      "--continue-on-difference (it is recorded in the report).")
                return 2
        units = dst.units_h(pools, dst.size_info(pools["pool_a"] + pools["pool_b"]))
        workers = int(RUNTIME["workers"])
        print(f"\n Evaluation: {len(units)} units (pool a x {len(v['replicates'])} replicates, pool b x "
              f"{v['replicates_pool_b']})")
        if workers > 1 and units:
            todo = [u for u in units if not _marker_matches(ctx, u)]
            print(f" {len(units) - len(todo)} unit(s) finished earlier")
            if todo:
                parallel_phase(todo, ctx, timer, workers)
        timer.run("H", "evaluation units (protocol S, master ensemble, gate, protocol C, budget, simplified network)",
                  lambda c: dst.stage_h_collect(c, pools), ctx)
    else:
        try:
            with open(oaud.pools_path(), "r", encoding="utf-8") as fh:
                pools = json.load(fh)
        except Exception as e:
            print(f"\n STOP: {oaud.pools_path()} cannot be read ({e}); --report-only needs a finished run.")
            return 2
    s_v41 = stages.load_table("H_S_v41_rows")
    timer.run("H-R", "reproduction check against v4.1 / v4.2", lambda c: dst.reproduction_check(c, s_v41), ctx)
    v430 = timer.run("H-C", "v4.3.1: every row of the v4.3.0 run compared with this run",
                     lambda c: dst.compare_with_v430(c, smoke=bool(args.smoke)), ctx)
    timer.run("H-L", "label direction check (calibration lateralisation)", lambda c: dst.lateralisation_table(c, s_v41), ctx)
    con = timer.run("H-S", "analyses (plan section 4)",
                    lambda c: dst.analyses(c, stages.load_table("H_S_subject_scores"), stages.load_table("H_C_subject_scores"),
                                           stages.load_table("H_budget_subject_scores"), pools), ctx)
    dec = timer.run("H-D", "decisions for v4.4 (plan section 5)",
                    lambda c: dst.decisions(c, con if con is not None else stages.load_table("H_contrasts")), ctx)
    import dev_figures
    import dev_report
    figs = timer.run("FIG", "figures", lambda c: dev_figures.make_dev_figures(), ctx) or []
    unit_rows = __import__("pandas").DataFrame(ctx.unit_log)
    cache_stats = {}
    if len(unit_rows) and "EEGNet_Trained" in unit_rows.columns:
        cache_stats = {"trained": int(unit_rows["EEGNet_Trained"].fillna(0).sum()),
                       "hits": int(unit_rows["EEGNet_Reused"].fillna(0).sum())}
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "ctx": ctx, "pools": pools, "plan": (plan_h, config.DEVELOPMENT_PLAN_HASH),
            "settings": (set_h, config.V43_SETTINGS_HASH), "frozen": (frozen_ok, frozen_rows), "total_min": total_min,
            "continued_on_difference": bool(args.continue_on_difference)}
    rep_path = timer.run("REPORT", "report", lambda c: dev_report.write_dev_report(info, timer.rows, figs, cache_stats), ctx)
    try:
        shutil.copy2(oaud.pools_path(), os.path.join(PATHS["logs"], "v43_pools.json"))
    except Exception:
        pass
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min. Report: {rep_path}")
    if v430 is not None and len(v430) and "Status" in v430.columns:
        st_counts = v430["Status"].str.replace(r", plus \d+ new row\(s\)", ", plus new rows", regex=True).value_counts()
        print(" Comparison with the v4.3.0 run (H_v430_comparison.csv): "
              + "; ".join(f"{k}: {int(n)}" for k, n in st_counts.items()))
    old_dec = dst.v430_decisions() if not args.smoke else None
    if dec is not None and len(dec):
        old_out = dict(zip(old_dec["Decision"], old_dec["Outcome"])) if old_dec is not None and len(old_dec) else {}
        print(f" Decisions ({config.V431_GOVERNANCE.split('. ')[0]}):")
        for _, r in dec.iterrows():
            print(f"   {r['Decision']} {r['Question']}: {r['Outcome']}"
                  + (f"   [v4.3.0 as run: {old_out.get(r['Decision'], '-')}]" if old_out else ""))
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see the report and logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    return 1 if ctx.failures else 0


def run_v44_build(args, t_start):
    """Pool c build in the data environment (docs/CONFIRMATORY_PLAN_V44.md, section 3)."""
    import poolc
    if args.smoke:
        poolc.install_smoke_classes()
    man, code = poolc.prepare_pool_c(skip=_parse_skip(args.v44_skip), allow_other_moabb=bool(args.allow_other_moabb),
                                     recheck_env=bool(args.recheck_env))
    print("\n" + "=" * 100)
    if code == 0:
        print(" Pool c is complete (data/v44_manifest.json)." + ("" if args.smoke else
              " Next, in the ANALYSIS environment (the one of v4.3.1):  python code/main.py"))
    elif code == 1:
        print(" The build is not finished (see above). Run the same command again; finished steps are kept.")
    else:
        print(" The build stopped by a rule of the plan (see above). Send results/logs/poolc_build.log"
              + (" and data/v44_manifest.json." if man is not None else "."))
    print("=" * 100)
    return code


def run_v44_check_data():
    """--check-data: the pool c manifest and its checkpoints, and the BNCI2014_001 checkpoint for Stage V."""
    import confirm44 as c44
    import confirmatory as cf
    from data_io import inventory_row
    ok, rows, man = c44.check_manifest()
    for r in rows:
        print(f"   {str(r.get('Dataset')):<20} {str(r.get('Stratum') or ''):<8} {r.get('Status')}")
    row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
    print(f"   {cf.VERIFY_DATASET:<20} {'Stage V':<8} {row.get('Status')}")
    ok = ok and row.get("Status") == "ok"
    print("\n " + ("ALL DATA FOUND." if ok else "SOMETHING IS MISSING OR DIFFERENT (see above)."))
    return 0 if ok else 2


def run_v44(args, t_start):
    """The v4.4 confirmatory study on pool c (docs/CONFIRMATORY_PLAN_V44.md), analysis environment."""
    import stages
    import confirmatory as cf
    import confirm44 as c44
    import dev_stages as dst
    import report44
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.4 smoke test (stand-in pool c from development datasets, 8 subjects, 1 epoch; numbers are NOT results)"
            if args.smoke else ("v4.4 report only" if args.report_only else "v4.4 confirmatory study on pool c"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    frozen_ok, frozen_rows = config.v44_frozen_check()
    print(" " + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}" for n, a, b in frozen_rows))
    if not args.smoke and not args.report_only and not frozen_ok:
        print("\n STOP: code, settings or plans differ from the frozen versions (see the line above). Restore them from the "
              "v4.4 zip.")
        return 2
    if args.smoke:
        c44.smoke_manifest(["Lee2019_MI", "Cho2017", "Dreyer2023"], ["BNCI2014_001"])
    res = timer.run("M", "pool c manifest and checkpoint SHA-256", lambda c: c44.check_manifest(), ctx)
    m_ok, m_rows, man = res if res is not None else (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {str(r.get('Stratum') or ''):<8} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: the pool c data are not complete or differ from the manifest (see above). Run the build in the data "
              "environment first: python code/main.py --v44-build")
        return 2
    # 4.4.2: a declared correction (plan section 10) is evaluated next to the locked analysis, which stays as it was
    corr = None if args.smoke else c44.correction_info(man)
    ref = None
    if corr is not None:
        ok_c, c_rows, ref = c44.check_correction(man, corr)
        print(" Declared correction (plan section 10):")
        for r in c_rows:
            print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
        if not ok_c:
            print("\n STOP: the manifest differs from the locked build in more than the declared correction (see above).")
            return 2
        if not args.report_only:
            print(f" The locked analysis' tables, report and figures are kept in {c44.archive_locked_results()}")
    pools_file = c44.correction_pools_path() if corr is not None else None
    pools = timer.run("P", "pools, order audit and the H2 set (fixed once)", lambda c: c44.decide_pools(man, c, pools_file), ctx)
    if pools is None:
        print("\n STOP: the pools could not be fixed (see above).")
        return 2
    timer.run("P-T", "pool tables", lambda c: c44.pool_tables(c, man, pools), ctx)
    print(f"\n Primary pool: {', '.join(pools['primary']) or 'none'}\n H2 set: {', '.join(pools['h2_set']) or 'none'}\n"
          f" Stress stratum: {', '.join(pools['stress']) or 'none'}")
    lock = None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                      + ("  - expected in the smoke test" if args.smoke else ""))
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv). Most likely "
                      "a package version changed (compare logs/requirements_used.txt with the v4.3.1 run).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}).")
            return 2
        if corr is None:
            lock_ok, lock = c44.check_or_write_lock(man)
            if not lock_ok:
                print(f"\n STOP: results/logs/v44_lock.json was written for manifest {lock.get('manifest_hash')} / plan "
                      f"{lock.get('plan_hash')}; this run has others. The evaluation of pool c is done once.")
                return 2
        else:
            lock_ok, lock = c44.check_or_write_correction_lock(man, corr, ref)
            if not lock_ok:
                print(f"\n STOP: {lock.get('reason') or 'results/logs/v44_lock_v442.json was written for manifest ' + str(lock.get('manifest_hash'))}"
                      ". The corrected evaluation is done once, on the corrected manifest.")
                return 2
        corrected = tuple(corr["datasets"]) if corr is not None else ()
        units = c44.units_e(pools, dst.size_info(pools["primary"] + pools["stress"]), corrected)
        workers = int(RUNTIME["workers"])
        print(f"\n Evaluation: {len(units)} units (primary x {CONFIG['V44']['replicates_primary']} replicates, stress x "
              f"{CONFIG['V44']['replicates_stress']})")
        if workers > 1 and units:
            todo = [u for u in units if not _marker_matches(ctx, u)]
            print(f" {len(units) - len(todo)} unit(s) finished earlier")
            if todo:
                parallel_phase(todo, ctx, timer, workers)
        timer.run("E", "evaluation units (protocol S, master ensemble, gate, protocol C)",
                  lambda c: c44.stage_e_collect(c, pools, corrected), ctx)
    else:
        lp = c44.correction_lock_path() if corr is not None else c44.lock_path()
        lock = json.load(open(lp, "r", encoding="utf-8")) if os.path.exists(lp) else None
    s_long = stages.load_table("V44_S_subject_scores")
    c_df = stages.load_table("V44_C_subject_scores")
    tests = timer.run("T", "confirmatory tests H1, H2 (plan section 5)", lambda c: c44.confirmatory_tests(c, s_long, c_df, pools), ctx)
    if corr is not None and tests is not None:
        timer.run("T-K", "locked v4.4.0 tests next to the corrected ones (plan section 10)",
                  lambda c: c44.locked_vs_corrected(c, tests, pools, corr, ref), ctx)
    timer.run("T-S", "sensitivity analyses (plan 6.5)", lambda c: c44.sensitivity(c, s_long, c_df, pools), ctx)
    timer.run("T-D", "descriptive analyses (plan 6.1-6.4, 6.8)", lambda c: c44.descriptive(c, s_long, c_df, pools), ctx)
    timer.run("T-C", "development comparison (plan 6.7)", lambda c: c44.development_comparison(c), ctx)
    timer.run("T-L", "label direction (plan 6.6)",
              lambda c: dst.lateralisation_table(c, stages.load_table("V44_S_v41_rows"), table="V44_lateralisation"), ctx)
    figs = timer.run("FIG", "figures", lambda c: report44.make_figures(), ctx) or []
    unit_rows = __import__("pandas").DataFrame(ctx.unit_log)
    cache_stats = {}
    if len(unit_rows) and "EEGNet_Trained" in unit_rows.columns:
        cache_stats = {"trained": int(unit_rows["EEGNet_Trained"].fillna(0).sum()),
                       "hits": int(unit_rows["EEGNet_Reused"].fillna(0).sum())}
    if len(unit_rows) and "Status" in unit_rows.columns:     # 4.4.3: why units were computed rather than reloaded
        cache_stats["unit_rows"] = unit_rows
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "ctx": ctx, "pools": pools, "manifest": man, "lock": lock, "correction": corr,
            "frozen": (frozen_ok, frozen_rows), "total_min": total_min,
            "continued_on_difference": bool(args.continue_on_difference)}
    rep_path = timer.run("REPORT", "report", lambda c: report44.write_report(info, timer.rows, figs, cache_stats), ctx)
    for src in (c44.pools_path(), PATHS["v44_manifest"]) + ((pools_file,) if pools_file else ()):
        try:
            shutil.copy2(src, os.path.join(PATHS["logs"], os.path.basename(src)))
        except Exception:
            pass
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min. Report: {rep_path}")
    if tests is not None and len(tests):
        for _, r in tests.iterrows():
            est = f"{r['Estimate_pp']:+.2f} pp" if r.get("Estimate_pp") == r.get("Estimate_pp") else "-"
            p_ = f", one-sided p {r['p_one_sided']:.5f}" if r.get("p_one_sided") == r.get("p_one_sided") else ""
            print(f"   {r['Hypothesis']} {r['Model']}: {est} (K {int(r['K_Datasets'])}, N {int(r['N_Subjects'])}{p_}) -> {r['Decision']}")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see the report and logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    return 1 if ctx.failures else 0


def run_v45_build(args, t_start):
    """Session 2 of the three development datasets (docs/DEV_PLAN_V45.md section 3), data environment."""
    import session2
    import v45_settings as vs
    frozen = [("docs/DEV_PLAN_V45.md", vs.FROZEN_PLAN_HASH, vs.plan_hash()),
              ("v4.5 settings", vs.FROZEN_SETTINGS_HASH, vs.settings_hash()),
              ("docs/DEV_PLAN_V45_AMENDMENT_1.md", vs.FROZEN_AMENDMENT_1_HASH, vs.amendment_1_hash()),
              ("AMENDMENT_1 settings", vs.FROZEN_AMENDMENT_1_SETTINGS_HASH, vs.amendment_1_settings_hash())]
    print(" " + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}" for n, a, b in frozen))
    if any(a != b for _, a, b in frozen):
        print("\n STOP: the plan, its amendment or the settings differ from the frozen versions (see the line above). "
              "Restore them from the v4.5 zip.")
        return 2
    man, code = session2.prepare_session2()
    print("\n" + "=" * 100)
    if code == 0:
        print(" Session 2 is complete (data/v45_manifest.json). Next, in the ANALYSIS environment:  python code/main.py")
    elif code == 1:
        print(" The build is not finished (see above). Run the same command again; finished subjects are kept.")
    else:
        print(" The build stopped by a rule of the plan (see above). Send results/logs/v45_build.log and data/v45_manifest.json.")
    print("=" * 100)
    return code


def run_v46_import(args):
    """v4.6 plan section 3.3: the corrected v4.4 manifest, the six session-1 checkpoints and the Stage V checkpoint."""
    import build46
    print(f" v4.6 import from: {'; '.join(args.v46_import)}  ->  {PATHS['data']}")
    code, rows = build46.import_inputs(args.v46_import)
    for r in rows:
        print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<40} {r.get('Status')}")
    print("\n " + ("IMPORT COMPLETE. Next (data environment):  python code/main.py --v46-build" if code == 0 else
                   "IMPORT NOT COMPLETE (see the NO lines). Nothing was changed in the source folders."))
    return code


def run_v46_build(args, t_start):
    """v4.6 plan section 3, data environment."""
    import build46
    man, code = build46.prepare_v46()
    print("\n" + "=" * 100)
    if code == 0:
        print(" The v4.6 data are complete (data/v46_manifest.json). Next, in the ANALYSIS environment:  python code/main.py --v46")
    elif code == 1:
        print(" The build is not finished (see above). Run the same command again; finished subjects are kept.")
    else:
        print(" The build stopped by a rule of the plan (see above). Send results/logs/v46_build.log and data/v46_manifest.json.")
    print("=" * 100)
    return code


def run_v46(args, t_start):
    """v4.6 confirmatory analysis (docs/CONFIRMATORY_PLAN_V46.md sections 4-9), analysis environment."""
    import stages
    import confirmatory as cf
    import build46
    import run46
    import report46
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.6 smoke test (stand-in session 2, 8 subjects, 1 epoch; numbers are NOT results)" if args.smoke else
            ("v4.6 report only" if args.report_only else "v4.6 confirmatory analysis"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    frozen_ok, frozen_rows = run46.frozen_check()
    for n, a, b in frozen_rows:
        print(f"   {n}: {b}{' (as frozen)' if a == b else ' (FROZEN: ' + a + ')'}")
    if not args.smoke and not frozen_ok:
        print("\n STOP: code, settings or plan differ from the frozen versions (see above). Restore them from the release zip.")
        return 2
    if args.smoke:
        build46.smoke_session2()
    m_ok, m_rows, man = timer.run("M", "session-1 inputs, v4.6 manifest and SHA-256", lambda c: build46.check_manifest(), ctx) \
        or (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: the v4.6 data are not complete or differ from the manifest (see above).")
        return 2
    print(f" test set (plan 3.5): {', '.join(man.get('test_set', [])) or 'none'}; evaluated: {', '.join(run46.datasets_to_run(man))}")
    tables = None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})")
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}); run --v46-import "
                  "with the v4.5 folder.")
            return 2
        lock_ok, lock, notes = run46.check_or_write_lock(man, ctx)
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok and not args.smoke:
            print("\n STOP: results/logs/v46_lock.json was written for other data, plan or code (see the [lock] lines). The "
                  "results in this folder are locked: use a new results folder instead of overwriting them.")
            return 2
        n_units = len(run46.datasets_to_run(man)) * len(CONFIG["V43"]["replicates"])
        print(f"\n v4.6: {n_units} units (datasets x replicates); 1 worker (the units train networks)")
        tables = timer.run("E", "v4.6 units (frozen evaluation, TSMNet, all arms)", lambda c: run46.stage_collect(c, man), ctx)
    else:
        # release 4.6.0 (review of 4.5.5, L8): report-only mode checks the frozen files and the lock, never writes the lock
        lock_ok, lock, notes = run46.check_or_write_lock(man, ctx, write=False)
        for n_ in notes:
            print(f" [lock] {n_}")
        if (not lock_ok or not frozen_ok) and not args.smoke:
            print("\n STOP: --report-only needs the lock of this results folder and the frozen code (see above).")
            return 2
        tables = {k: stages.load_table(n) for k, n in run46.TABLES.items()}
    comp_ok, comp = run46.completeness(tables, man, ctx.failures, smoke=bool(args.smoke))
    stages.save_table(comp, "V46_completeness", ctx)
    print(f" completeness gate: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed)")
    if not comp_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} rep {r['Replicate']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:
            print("\n STOP: incomplete (plan section 4); no test is computed. Send results/logs/run.log.")
            tables = None
    res = timer.run("T", "tests, sensitivity, descriptive tables", lambda c: run46.analyse(c, tables, man), ctx) \
        if tables is not None and len(tables.get("arms", [])) else None
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "manifest": man, "total_min": total_min, "smoke": bool(args.smoke), "completeness": comp,
            "failures": dict(ctx.failures)}
    rep_path = timer.run("REPORT", "report", lambda c: report46.write_report(info, timer.rows, res), ctx) if res else None
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min." + (f" Report: {rep_path}" if rep_path else ""))
    if res is not None and len(res.get("tests", [])):
        for _, r in res["tests"].iterrows():
            p = r.get("p_one_sided")
            print(f"   {r['Hypothesis']}: estimate {r.get('Estimate_pp', float('nan')):+.2f} pp, K {r['K_Datasets']}, N {r['N_Subjects']}, "
                  f"p {('%.5f' % p) if p == p and p is not None else '-'} -> {r['Decision']}")
    if args.smoke and res is not None:
        tm = stages.load_table("V46_timing")
        if tm is not None and len(tm):
            per_subject = float((tm["Frozen_Evaluation_Min"] + tm["TSMNet_And_Arms_Min"]).sum() / max(tm["Subjects"].sum(), 1))
            print(f"   smoke: {per_subject:.2f} min per subject and replicate with 1 epoch and 2 folds (the real run trains "
                  "longer; not a projection)")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    if not args.smoke and not comp_ok:
        return 2
    return 1 if ctx.failures else 0


def run_v47_import(args):
    """v4.7 plan section 12, item 11: the BNCI2014_001 checkpoint (equivalence check, Stage V, smoke test)."""
    import build47
    print(f" v4.7 import from: {'; '.join(args.v47_import)}  ->  {PATHS['checkpoints']}")
    code, rows = build47.import_inputs(args.v47_import)
    for r in rows:
        print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<20} {r.get('Status')}")
    print("\n " + ("IMPORT COMPLETE. Next: the smoke test (analysis environment)  python code/main.py --v47 --smoke" if code == 0 else
                   "IMPORT NOT COMPLETE (see the NO lines). Nothing was changed in the source folders."))
    return code


def run_v47_build(args, t_start):
    """v4.7 plan section 3, data environment."""
    import build47
    man, code = build47.prepare_v47()
    print("\n" + "=" * 100)
    if code == 0:
        print(" The v4.7 data are complete (data/v47_manifest.json). Next, in the ANALYSIS environment:  python code/main.py --v47")
    elif code == 1:
        print(" The build is not finished (see above). Run the same command again; finished subjects are kept.")
    else:
        print(" The build stopped by a rule of the plan (see above). Send results/logs/v47_build.log and data/v47_manifest.json.")
    print("=" * 100)
    return code


def run_v47(args, t_start):
    """v4.7 confirmatory analysis (docs/CONFIRMATORY_PLAN_V47.md sections 2, 4-9), analysis environment."""
    import stages
    import confirmatory as cf
    import build47
    import run47
    import report47
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.7 smoke test (stand-in data, 8 subjects, 1 epoch, 2 replicates; numbers are NOT results)" if args.smoke else
            ("v4.7 report only" if args.report_only else "v4.7 confirmatory analysis"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    frozen_ok, frozen_rows = run47.frozen_check()
    for n, a, b in frozen_rows:
        print(f"   {n}: {b}{' (as frozen)' if a == b else ' (FROZEN: ' + a + ')'}")
    if not args.smoke and not frozen_ok:
        print("\n STOP: code, settings or plan differ from the frozen versions (see above). Restore them from the release zip.")
        return 2
    if args.smoke:
        if build47.checkpoint_path() is None:
            print("\n STOP: the smoke test needs the BNCI2014_001 checkpoint: run  python code/main.py --v47-import "
                  "<v4.6 folder>  first.")
            return 2
        build47.smoke_data()
    m_ok, m_rows, man = timer.run("M", "v4.7 manifest, equivalence check and SHA-256", lambda c: build47.check_manifest(), ctx) \
        or (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: the v4.7 data are not complete or differ from the manifest (see above).")
        return 2
    print(f" test set (plan 3.5): {', '.join(man.get('test_set', [])) or 'none'}; evaluated: "
          f"{', '.join(f'{d} {s}' for d, s in run47.unit_list(man))}")
    tables, stage_v = None, None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                stage_v = f"{r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                print(f" verification: {stage_v}")
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}); run "
                  "--v47-import with the v4.6 folder.")
            return 2
        lock_ok, lock, notes = run47.check_or_write_lock(man, ctx)
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok and not args.smoke:
            print("\n STOP: results/logs/v47_lock.json was written for other data, plan or code (see the [lock] lines). The "
                  "results in this folder are locked: use a new results folder instead of overwriting them.")
            return 2
        n_units = len(run47.units_v47(man))
        print(f"\n v4.7: {n_units} units (datasets x sessions x replicates); 1 worker (the units train networks)")
        tables = timer.run("E", "v4.7 units (frozen evaluation, TSMNet, three arms)", lambda c: run47.stage_collect(c, man), ctx)
    else:
        lock_ok, lock, notes = run47.check_or_write_lock(man, ctx, write=False)
        for n_ in notes:
            print(f" [lock] {n_}")
        if (not lock_ok or not frozen_ok) and not args.smoke:
            print("\n STOP: --report-only needs the lock of this results folder and the frozen code (see above).")
            return 2
        tables = {k: stages.load_table(n) for k, n in run47.TABLES.items()}
    comp_ok, comp = run47.completeness(tables, man, ctx.failures, smoke=bool(args.smoke))
    stages.save_table(comp, "V47_completeness", ctx)
    print(f" completeness gate: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed)")
    if not comp_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} {r['Session']} rep {r['Replicate']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:
            print("\n STOP: incomplete (plan section 4); no test is computed. Send results/logs/run.log.")
            tables = None
    res = timer.run("T", "tests, sensitivity, descriptive tables", lambda c: run47.analyse(c, tables, man), ctx) \
        if tables is not None and len(tables.get("arms", [])) else None
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "manifest": man, "total_min": total_min, "smoke": bool(args.smoke), "completeness": comp,
            "failures": dict(ctx.failures), "stage_v": stage_v, "n_replicates": run47.n_reps(man)}
    rep_path = timer.run("REPORT", "report", lambda c: report47.write_report(info, timer.rows, res), ctx) if res else None
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min." + (f" Report: {rep_path}" if rep_path else ""))
    if res is not None and len(res.get("tests", [])):
        for _, r in res["tests"].iterrows():
            p = r.get("p_one_sided")
            print(f"   {r['Hypothesis']}: estimate {r.get('Estimate_pp', float('nan')):+.2f} pp, K {r['K_Datasets']}, N {r['N_Subjects']}, "
                  f"p {('%.5f' % p) if p == p and p is not None else '-'} -> {r['Decision']}")
    if args.smoke and res is not None:
        tm = stages.load_table("V47_timing")
        if tm is not None and len(tm):
            tot = float((tm["Frozen_Evaluation_Min"] + tm["TSMNet_And_Arms_Min"]).sum())
            n_sub = max(int(tm["Subjects"].sum()), 1)
            print(f"   smoke: {tot:.1f} min for {len(tm)} units, {tot / n_sub:.2f} min per subject-session and replicate with 1 "
                  "epoch and 2 folds (the real run trains longer and has 10 replicates; not a projection)")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    if not args.smoke and not comp_ok:
        return 2
    return 1 if ctx.failures else 0


def run_v48_inventory(args, t_start):
    """v4.8 read-only data inventory (release 4.8.0), analysis environment. The given folders are only read."""
    import inventory48
    from v48_settings import V48I
    if args.smoke:
        print(" --v48-inventory has no smoke mode (tests/test_v48_inventory.py runs it on synthetic folders).")
        return 2
    code = inventory48.run_inventory(args.v48_inventory)
    zip_path = None
    if not args.no_zip:
        zip_path = zip_results(V48I["folders"]["zip"])
    print("\n" + "=" * 100)
    if code == 0:
        print(" Inventory complete: results_v48/reports/V48I_REPORT.md")
    elif code == 1:
        print(" Inventory written, but something was not found (see 'missing' above and the report). Run again with the "
              "folder that holds it.")
    else:
        print(" STOP: an integrity check failed (see above); nothing was measured. Send the zip.")
    if zip_path:
        print(f" Send this file: {zip_path}")
    print(f" {(time.perf_counter() - t_start) / 60.0:.1f} min")
    print("=" * 100)
    return code


def run_v48_import(args):
    """v4.8 plan section 9, step 2: the inventory's files and the locked tables, each checked against its SHA-256."""
    import build48
    print(f" v4.8 import from: {'; '.join(args.v48_import)}  ->  {PATHS['data']}")
    code, rows = build48.import_inputs(args.v48_import)
    for r in rows:
        print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<48} {r.get('Status')}")
    print("\n " + ("IMPORT COMPLETE. Next: the smoke test (analysis environment)  python code/main.py --v48 --smoke" if code == 0
                   else "IMPORT NOT COMPLETE (see the NO lines). Nothing was changed in the source folders."))
    return code


def run_v48(args, t_start):
    """v4.8: the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, sections 2-9), analysis environment."""
    import stages
    import confirmatory as cf
    import build47
    import build472
    import build48
    import run48
    import report48
    import preflight48
    import v48_settings as v8
    from v48_settings import V48
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.8 smoke test (stand-in data, 1 epoch, 1 replicate; numbers are NOT results)" if args.smoke else
            ("v4.8 report only" if args.report_only else "v4.8 descriptive analysis"))
    _print_banner(ctx, prov, mode)
    print(f" plan {v8.plan_hash()} | CONFIG V48 {v8.v48_settings_hash()}")
    timer = StageTimer()
    frozen_ok, frozen_rows = run48.frozen_check()
    for n, a, b in frozen_rows:
        print(f"   {n}: {b}{' (as frozen)' if a == b else ' (FROZEN: ' + a + ')'}")
    info = {"mode": mode, "prov": prov, "smoke": bool(args.smoke), "frozen_rows": frozen_rows,
            "code_release": config.CODE_RELEASE}

    def stop(msg):
        info["stop"] = msg
        print(f"\n STOP: {msg}")

    def finish(code, res=None):
        info["total_min"] = (time.perf_counter() - t_start) / 60.0
        info["failures"] = dict(ctx.failures)
        rep = report48.write_report(info, timer.rows, res)
        zip_path = None
        if not args.no_zip:
            try:
                zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
            except Exception as e:
                print(f" [warn] could not write the results zip: {e}")
        print("\n" + "=" * 100)
        print(f" Finished in {info['total_min']:.1f} min (exit code {code}). Report: {rep}")
        if args.smoke:
            tm = stages.load_table("V48_timing")
            if tm is not None and len(tm):
                tot = float((tm["Frozen_Evaluation_Min"] + tm["TSMNet_And_Arms_Min"]).sum())
                print(f"   smoke: {tot:.1f} min for {len(tm)} units (8 subjects, 2 folds, 1 epoch, 1 replicate; the real run "
                      "has 72 units with every subject, 3 replicates and full training)")
        if zip_path:
            print(f" Send back this file: {zip_path}")
        if ctx.failures:
            print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
            for k, v_ in ctx.failures.items():
                print(f"   - {k}: {v_}")
        print("=" * 100)
        return code

    if not args.smoke and not frozen_ok:
        stop("code, settings or plan differ from the frozen versions (see above). Restore them from the release zip.")
        return finish(2)
    # inputs (plan 3.1)
    rec = None
    if args.smoke:
        if build47.checkpoint_path() is None:
            stop("the smoke test needs the BNCI2014_001 checkpoint: run --v48-import first.")
            return finish(2)
        import session2
        import build46
        session2.smoke_session2([d for d in run48.SMOKE["two_session"] if V48_source(d) == "v45"])
        build46.smoke_session2([d for d in run48.SMOKE["two_session"] if V48_source(d) == "v46"])
        build472.smoke_data()
        _, code_b = build472.prepare_v472()
        if code_b != 0:
            stop(f"the v4.7.2 build on the stand-in data ended with exit code {code_b} (see above).")
            return finish(2)
        info["inputs"] = "stand-in data (smoke test)"
    else:
        ok_in, in_rows, rec = timer.run("I", "inputs: import record, SHA-256 of every file, manifests, locked tables",
                                        lambda c: build48.check_inputs(), ctx) or (False, [], None)
        for r in in_rows:
            print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<40} {r.get('Status')}")
        info["inputs"] = ("every file as imported (SHA-256), manifests and locked tables as frozen" if ok_in else
                          "; ".join(f"{r['Item']}: {r['Status']}" for r in in_rows if not r.get("Ok")))
        if not ok_in:
            stop("the inputs are not complete or differ from the import (see above). Run --v48-import first.")
            return finish(2)
    man472 = build472.load_manifest()
    # public commit of the plan (plan section 9)
    if args.smoke:
        git = {"smoke": True}
    elif args.report_only:
        git = None
        if os.path.exists(run48.git_record_path()):
            with open(run48.git_record_path(), "r", encoding="utf-8") as fh:
                git = json.load(fh)
    else:
        gs = run48.git_state()
        print(f" plan commit: HEAD {gs.get('head') or '-'}; " + ("committed and pushed" if gs["ok"] else gs["reason"]))
        if not gs["ok"] and not os.path.exists(run48.lock_path()):
            if not args.v48_skip_git_check:
                stop("plan section 9 - the plan and the code are committed and pushed to the public repository before "
                      f"the v4.8 analysis starts ({gs['reason']}). Commit and push them, then run again. If git cannot be "
                      "used here, --v48-skip-git-check runs anyway and the report says the commit was not verified.")
                return finish(2)
            gs = dict(gs, skipped=True)
            print(" WARNING: --v48-skip-git-check: the public commit of the plan is NOT verified (recorded).")
        git = run48.record_git(gs)
    info["git"] = git
    # preflight (plan 3.3)
    pf = None
    if args.report_only:
        pf = {"subjects": stages.load_table("V48_preflight_subjects"), "spikes": stages.load_table("V48_spike_trials"),
              "check": stages.load_table("V48_preflight_check")}
        pf["ok"] = bool(pf["check"] is not None and len(pf["check"]) and pf["check"]["Ok"].astype(str).isin(["True"]).all())
    elif not args.smoke:
        pf = timer.run("P", "preflight: rules 1-7 recomputed on the imported files", lambda c: preflight48.run_preflight(rec), ctx)
        if pf is None:
            return finish(2)
        preflight48.save(pf, ctx)
        for _, r in pf["check"].iterrows():
            print(f"   {'ok ' if r['Ok'] else 'NO '} {r['Item']}" + ("" if r["Ok"] else f": expected {r['Expected']} | found {r['Found']}"))
        if not pf["ok"]:
            info["preflight"] = pf
            stop("the preflight does not find the lists of the plan (section 3.3; see the NO lines and "
                  "tables/V48_preflight_check.csv). Resolved only by a declared deviation.")
            return finish(2)
    info["preflight"] = pf
    if args.report_only:
        lock_ok, lock, notes = run48.check_or_write_lock(rec, man472, ctx, None, write=False)
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok or not frozen_ok:
            stop("--report-only needs the lock of this results folder and the frozen code (see above).")
            return finish(2)
        tables = {k: stages.load_table(n) for k, n in run48.TABLES.items()}
        for k in ("arms", "health"):
            if tables.get(k) is not None and len(tables[k]) and "Session" in tables[k].columns:
                tables[k]["Session"] = tables[k]["Session"].astype(str)
        sj = tables.get("subjects")
        info["drift_in_subjects"] = bool(sj is not None and any(c in sj.columns for c in run48.NOT_REPORTED))
        # Stage V and Stage R as the run recorded them (plan 8: reported regardless of outcome)
        vv = stages.load_table("V_verification")
        if vv is not None and len(vv):
            info["stage_v"] = (f"{vv.iloc[0].get('Status')} (max abs difference {vv.iloc[0].get('Max_Abs_Diff')}; "
                               "as recorded by the run)")
        info["stage_r"] = stages.load_table("V48_stage_r")
    else:
        # Stage V (plan 2)
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                info["stage_v"] = f"{r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                print(f" verification: {info['stage_v']}")
            if not passed and not args.smoke and not args.continue_on_difference:
                stop("this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv).")
                return finish(2)
        elif not args.smoke:
            stop(f"the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}).")
            return finish(2)
        lock_ok, lock, notes = run48.check_or_write_lock(rec, man472, ctx, run48.preflight_digest((pf or {}).get("check")))
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok and not args.smoke:
            stop("results_v48/logs/v48_lock.json was written for other inputs, plan or code (see the [lock] lines). "
                  "The results in this folder are locked: use a new results folder instead of overwriting them.")
            return finish(2)
        # Stage R (plan 5): one unit of each reproduction first
        locked = None if args.smoke else run48.locked_tables()
        if not args.smoke:
            names = run48.stage_r_names(man472)
            tr = timer.run("R", "Stage R: Pan2025 replicate 1 and XEnvGraz ses-01 replicate 1 against the locked rows",
                           lambda c: run48.stage_collect(c, man472, only=set(names)), ctx)
            ok_r, df_r = run48.reproduction(tr["arms"], locked, scope=[tuple(x) for x in V48["reproduction"]["stage_r"]]) \
                if tr is not None and len(tr.get("arms", [])) else (False, None)
            info["stage_r"] = df_r
            if df_r is not None:
                stages.save_table(df_r, "V48_stage_r", ctx)
                for _, r in df_r.iterrows():
                    print(f"   {'ok ' if r['Ok'] else 'NO '} {r['Check']}: {r['Found_Rows']} of {r['Locked_Rows']} rows, max diff "
                          f"BAcc {r['Max_Abs_Diff_BAcc']:.2e}, Brier {r['Max_Abs_Diff_Brier']:.2e}")
            if not ok_r:
                stop("Stage R does not reproduce the locked rows (plan 5; tables/V48_stage_r.csv). No other unit is "
                      "computed.")
                return finish(2)
        n_units = len(run48.units_v48(man472))
        print(f"\n v4.8: {n_units} units; 1 worker (the units train networks)")
        tables = timer.run("E", "v4.8 units (frozen evaluation, TSMNet, arms, G1, G2)",
                           lambda c: run48.stage_collect(c, man472), ctx)
        if tables is None:
            return finish(2)
    locked = None if args.smoke else run48.locked_tables()
    comp_ok, comp = run48.completeness(tables, ctx.failures, smoke_run=bool(args.smoke))
    stages.save_table(comp, "V48_completeness", ctx)
    info["completeness"] = comp
    print(f" completeness gate: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed)")
    if not comp_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} {r['Session']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:
            stop("incomplete (plan section 6); no summary is computed. Send results_v48/logs/run.log.")
            return finish(2)
    if not args.smoke:
        ok_rep, df_rep = run48.reproduction(tables["arms"], locked)
        stages.save_table(df_rep, "V48_reproduction", ctx)
        info["reproduction"] = df_rep
        for _, r in df_rep.iterrows():
            print(f"   {'ok ' if r['Ok'] else 'NO '} {r['Check']}: {r['Found_Rows']} of {r['Locked_Rows']} rows, max diff "
                  f"BAcc {r['Max_Abs_Diff_BAcc']:.2e}, Brier {r['Max_Abs_Diff_Brier']:.2e}")
        if not ok_rep:
            stop("the reproduction check failed (plan 5; tables/V48_reproduction.csv); no summary is computed.")
            return finish(2)
        pb = run48.partb_comparison(tables["arms"], locked)
        stages.save_table(pb, "V48_partb_comparison", ctx)
        info["partb"] = pb
    res = timer.run("S", "summaries (Q1-Q4, members, arms, sensitivity, health, subjects)",
                    lambda c: run48.analyse(c, tables, man472, pf, locked), ctx)
    code = 0 if not ctx.failures else 1
    return finish(code, res)


def V48_source(ds):
    from v48_settings import V48
    return V48["two_session"].get(ds)


def run_v472_build(args, t_start):
    """v4.7.2 build (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md section 3), data environment."""
    import build472
    if args.smoke:
        print(" --v472-build has no smoke mode: the smoke test (python code/main.py --v472 --smoke) builds its own stand-in data.")
        return 2
    man, code = build472.prepare_v472()
    print("\n" + "=" * 100)
    if code == 0:
        print(" The v4.7.2 data are complete (data/v472_manifest.json). Next, in the ANALYSIS environment: the smoke test "
              "python code/main.py --v472 --smoke ; then commit and push the amendment and code; then python code/main.py --v472")
    elif code == 1:
        print(" Not finished (see above): run the same command again. Send results_v472/logs/v472_build.log if it repeats.")
    else:
        print(" The build stopped (see above). Send results_v472/logs/v472_build.log and data/v472_manifest.json.")
    print(f" {(time.perf_counter() - t_start) / 60.0:.1f} min")
    print("=" * 100)
    return code


def run_v472(args, t_start):
    """v4.7.2: the corrected v4.7 analysis (amendment 1, sections 4-6), analysis environment."""
    import stages
    import confirmatory as cf
    import build47
    import build472
    import run472
    import report472
    import v472_settings as v72
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.7.2 smoke test (stand-in data, 1 epoch, 2 replicates; numbers are NOT results)" if args.smoke else
            ("v4.7.2 report only" if args.report_only else "v4.7.2 corrected v4.7 analysis (amendment 1, declared deviation)"))
    _print_banner(ctx, prov, mode)
    print(f" amendment {v72.amendment_hash()} | v4.7.2 settings {v72.settings_hash()}")
    timer = StageTimer()
    frozen_ok, frozen_rows = run472.frozen_check()
    for n, a, b in frozen_rows:
        print(f"   {n}: {b}{' (as frozen)' if a == b else ' (FROZEN: ' + a + ')'}")
    if not args.smoke and not frozen_ok:
        print("\n STOP: code, settings, plan or amendment differ from the frozen versions (see above). Restore them from the "
              "release zip.")
        return 2
    if args.smoke:
        if build47.checkpoint_path() is None:
            print("\n STOP: the smoke test needs the BNCI2014_001 checkpoint: run  python code/main.py --v47-import "
                  "<v4.6 folder>  first.")
            return 2
        build472.smoke_data()
        _, code_b = build472.prepare_v472()
        if code_b != 0:
            print(f"\n STOP: the v4.7.2 build on the stand-in data ended with exit code {code_b} (see above).")
            return 2
    m_ok, m_rows, man = timer.run("M", "v4.7.2 manifest and SHA-256", lambda c: build472.check_manifest(), ctx) \
        or (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: the v4.7.2 data are not complete or differ from the manifest (see above). Run --v472-build first "
              "(data environment).")
        return 2
    print(f" test set (plan 3.5 on the corrected data): {', '.join(man.get('test_set', [])) or 'none'}; evaluated: "
          f"{', '.join(f'{d} {s}' for d, s in run472.unit_list(man))}")
    if args.smoke:
        git = {"smoke": True}
    elif args.report_only:
        git = None
        if os.path.exists(run472.git_record_path()):
            with open(run472.git_record_path(), "r", encoding="utf-8") as fh:
                git = json.load(fh)
    else:
        gs = run472.git_state()
        print(f" amendment commit: HEAD {gs.get('head') or '-'}; " + ("committed and pushed" if gs["ok"] else gs["reason"]))
        if not gs["ok"] and not os.path.exists(run472.lock_path()):
            if not args.v472_skip_git_check:
                print("\n STOP: amendment section 2 - the amendment is committed and pushed to the public repository before "
                      "the v4.7.2 analysis starts. Commit and push it (and the code), then run again. If git cannot be "
                      "used here, --v472-skip-git-check runs anyway and the report says the commit was not verified.")
                return 2
            gs = dict(gs, skipped=True)
            print(" WARNING: --v472-skip-git-check: the public commit of the amendment is NOT verified (recorded).")
        git = run472.record_git(gs)
    tables, stage_v = None, None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)",
                             cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                stage_v = f"{r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                print(f" verification: {stage_v}")
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}); run "
                  "--v47-import with the v4.6 folder.")
            return 2
        lock_ok, lock, notes = run472.check_or_write_lock(man, ctx)
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok and not args.smoke:
            print("\n STOP: results_v472/logs/v472_lock.json was written for other data, amendment, plan or code (see the "
                  "[lock] lines). The results in this folder are locked: use a new results folder instead of overwriting them.")
            return 2
        n_units = len(run472.units_v472(man))
        print(f"\n v4.7.2: {n_units} units (datasets x sessions x replicates); 1 worker (the units train networks)")
        tables = timer.run("E", "v4.7.2 units (frozen evaluation, TSMNet, three arms, G1-G3)",
                           lambda c: run472.stage_collect(c, man), ctx)
    else:
        lock_ok, lock, notes = run472.check_or_write_lock(man, ctx, write=False)
        for n_ in notes:
            print(f" [lock] {n_}")
        if (not lock_ok or not frozen_ok) and not args.smoke:
            print("\n STOP: --report-only needs the lock of this results folder and the frozen code (see above).")
            return 2
        tables = {k: stages.load_table(n) for k, n in run472.TABLES.items()}
    comp_ok, comp = run472.completeness(tables, man, ctx.failures, smoke=bool(args.smoke))
    stages.save_table(comp, "V472_completeness", ctx)
    print(f" completeness gate: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed)")
    if not comp_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} {r['Session']} rep {r['Replicate']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:
            print("\n STOP: incomplete (plan section 4); no test is computed. Send results_v472/logs/run.log.")
            tables = None
    res = timer.run("T", "tests, sensitivity S1-S3, G1-G3, descriptive tables", lambda c: run472.analyse(c, tables, man), ctx) \
        if tables is not None and len(tables.get("arms", [])) else None
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "manifest": man, "total_min": total_min, "smoke": bool(args.smoke), "completeness": comp,
            "failures": dict(ctx.failures), "stage_v": stage_v, "n_replicates": run472.n_reps(man), "git": git}
    rep_path = timer.run("REPORT", "report", lambda c: report472.write_report(info, timer.rows, res), ctx) if res else None
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min." + (f" Report: {rep_path}" if rep_path else ""))
    if res is not None and len(res.get("tests", [])):
        for _, r in res["tests"].iterrows():
            p = r.get("p_one_sided")
            print(f"   {r['Hypothesis']}: estimate {r.get('Estimate_pp', float('nan')):+.2f} pp, K {r['K_Datasets']}, N {r['N_Subjects']}, "
                  f"p {('%.5f' % p) if p == p and p is not None else '-'} -> {r['Decision']}")
    if args.smoke and res is not None:
        tm = stages.load_table("V472_timing")
        if tm is not None and len(tm):
            tot = float((tm["Frozen_Evaluation_Min"] + tm["TSMNet_And_Arms_Min"]).sum())
            print(f"   smoke: {tot:.1f} min for {len(tm)} units (1 epoch; the real run trains longer and has 10 replicates)")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    if not args.smoke and not comp_ok:
        return 2
    return 1 if ctx.failures else 0


def run_v45_check_data():
    """--check-data: the three session-1 checkpoints and the session-2 manifest with its files."""
    import session2
    from data_io import inventory_row
    from v45_settings import V45
    ok = True
    for ds in V45["datasets"]:
        row = inventory_row(ds, config.EXPECTED_SUBJECT_COUNTS.get(ds))
        print(f"   {ds:<20} session 1  {row.get('Status')}")
        ok = ok and row.get("Status") == "ok"
    m_ok, rows, man = session2.check_manifest()
    for r in rows:
        print(f"   {str(r.get('Dataset')):<20} session 2  {r.get('Status')}")
    ok = ok and m_ok
    print("\n " + ("ALL DATA FOUND." if ok else "SOMETHING IS MISSING OR DIFFERENT (see above)."))
    return 0 if ok else 2


def run_v45(args, t_start):
    """The v4.5 cross-session study (docs/DEV_PLAN_V45.md), analysis environment."""
    import stages
    import confirmatory as cf
    import session2
    import run45
    import report45
    import pandas as pd
    from v45_settings import V45
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.5 smoke test (stand-in session 2 made from session 1, 8 subjects, 1 epoch; numbers are NOT results)" if args.smoke else
            ("v4.5 report only" if args.report_only else "v4.5 cross-session study (returning users)"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    frozen_ok, frozen_rows = run45.frozen_check()
    print(" " + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}" for n, a, b in frozen_rows))
    if not args.smoke and not args.report_only and not frozen_ok:
        print("\n STOP: code, settings or plans differ from the frozen versions (see the line above). Restore them from the v4.5 zip.")
        return 2
    if args.smoke:
        session2.smoke_session2()
    m_ok, m_rows, man = timer.run("M", "session-2 manifest and SHA-256", lambda c: session2.check_manifest(), ctx) or (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: session 2 is not complete or differs from the manifest (see above). Run the build in the DATA environment "
              "first: python code/main.py --v45-build")
        return 2
    tables = None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)", cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})"
                      + ("  - expected in the smoke test" if args.smoke else ""))
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv). Most likely a package "
                      "version changed (compare logs/requirements_used.txt with the v4.3.1 run).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}).")
            return 2
        lock_ok, lock, lock_notes = run45.check_or_write_lock(man, ctx)
        for n_ in lock_notes:
            print(f" [lock] {n_}")
        if not lock_ok:
            print(f"\n STOP: results/logs/v45_lock.json was written for manifest {lock.get('manifest_hash')} / plan {lock.get('plan_hash')} / "
                  f"settings {lock.get('settings_hash')} / amendments {sorted((lock.get('amendments') or {}).keys())} / core code "
                  f"{lock.get('core_code_hash', 'not recorded')}; this run differs (see the [lock] lines). The results in this folder are "
                  "locked: use a new results folder (--results-dir) instead of overwriting them.")
            return 2
        import dev_stages as dst
        units = run45.units_v45(man, dst.size_info(V45["datasets"]))
        workers = int(RUNTIME["workers"])
        print(f"\n Evaluation: {len(units)} units ({len(V45['datasets'])} datasets x {len(CONFIG['V43']['replicates'])} replicates)")
        if workers > 1 and units:
            todo = [u for u in units if not _marker_matches(ctx, u)]
            print(f" {len(units) - len(todo)} unit(s) finished earlier")
            if todo:
                parallel_phase(todo, ctx, timer, workers)
        tables = timer.run("E", "evaluation units (session 1 benchmark, session 2 arms, carry-over)", lambda c: run45.stage_collect(c, man), ctx)
    else:
        tables = {k: stages.load_table(n) for k, n in run45.TABLES.items()}
    # release 4.5.4 (finding H1): no contrast, decision or selection from an incomplete set of units
    comp_ok, comp = run45.completeness(tables, man, ctx.failures)
    stages.save_table(comp, "V45_completeness", ctx)
    print(f" completeness: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed; "
          "tables/V45_completeness.csv)")
    if not comp_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} rep {r['Replicate']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        print("\n STOP: the evaluation is incomplete, so no contrast, decision or selection is computed (plan section 5: every "
              "subject is a test subject in every replicate). Run the same command again: finished units are reloaded and the "
              "missing ones recomputed. Send results/logs/run.log if it stops again.")
        tables = None
    res = timer.run("T", "contrasts, decisions and selection (plan sections 5-7)", lambda c: run45.analyse(c, tables), ctx) \
        if tables is not None and len(tables.get("arms", [])) else None
    figs = timer.run("FIG", "figures", lambda c: report45.make_figures({**res, "subjects": tables["subjects"]}), ctx) if res else []
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "manifest": man, "total_min": total_min, "smoke": bool(args.smoke), "completeness": comp}
    rep_path = timer.run("REPORT", "report", lambda c: report45.write_report(info, timer.rows, figs or [], res), ctx) if res else None
    zip_path = None
    if not args.no_zip:
        try:
            shutil.copy2(session2.manifest_path(), os.path.join(PATHS["logs"], "v45_manifest.json"))
        except Exception:
            pass
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min." + (f" Report: {rep_path}" if rep_path else ""))
    if res and len(res.get("decisions", [])):
        d = res["decisions"]
        for _, r in d[d["Model"] == V45["ensemble"]].iterrows():
            print(f"   {r['Rule']} {r['Supported']:<12} {r['Detail']}  - {r['Claim']}")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see the report and logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    if not comp_ok:
        return 2
    return 1 if ctx.failures else 0


def run_v45b(args, t_start):
    """v4.5 Part B (docs/DEV_PLAN_V45.md section 9, docs/DEV_PLAN_V45_PART_B.md), analysis environment."""
    import stages
    import confirmatory as cf
    import session2
    import run45b
    import report45b
    from v45_settings import V45
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = ("v4.5 Part B smoke test (stand-in session 2, 8 subjects, 1 epoch; numbers are NOT results)" if args.smoke else
            ("v4.5 Part B report only" if args.report_only else "v4.5 Part B: TSMNet and EEG-SimpleConv"))
    _print_banner(ctx, prov, mode)
    timer = StageTimer()
    frozen_ok, frozen_rows = run45b.frozen_check()
    print(" " + "; ".join(f"{n}: {b}{' (as frozen)' if a == b else ' (frozen: ' + a + ')'}" for n, a, b in frozen_rows))
    if not args.smoke and not args.report_only and not frozen_ok:
        print("\n STOP: code, settings, plan or addendum differ from the frozen versions (see the line above). Restore them from "
              "the release zip.")
        return 2
    if args.smoke:
        session2.smoke_session2()
    m_ok, m_rows, man = timer.run("M", "session-2 manifest and SHA-256", lambda c: session2.check_manifest(), ctx) or (False, [], None)
    for r in m_rows:
        print(f"   {str(r.get('Dataset')):<20} {r.get('Status')}")
    if not m_ok:
        print("\n STOP: session 2 is not complete or differs from the manifest (see above).")
        return 2
    if not args.smoke and not os.path.exists(os.path.join(PATHS["logs"], "v45_lock.json")):
        print("\n STOP: Part B runs after Part A in the same results folder (results/logs/v45_lock.json not found).")
        return 2
    tables = None
    if not args.report_only:
        from data_io import inventory_row
        row = inventory_row(cf.VERIFY_DATASET, config.EXPECTED_SUBJECT_COUNTS.get(cf.VERIFY_DATASET))
        if row.get("Status") == "ok":
            vres = timer.run("V", f"verification: v4.1 Stage B of {cf.VERIFY_DATASET} recomputed (weight cache off)", cf.stage_v_verification, ctx)
            passed = cf.verification_passed(vres)
            if vres is not None and len(vres):
                r = vres.iloc[0]
                print(f" verification: {r.get('Status')} (max abs difference {r.get('Max_Abs_Diff')})")
            if not passed and not args.smoke and not args.continue_on_difference:
                print("\n STOP: this machine does not reproduce the v4.1 result exactly (tables/V_verification.csv).")
                return 2
        elif not args.smoke:
            print(f"\n STOP: the {cf.VERIFY_DATASET} checkpoint for Stage V was not found ({row.get('Note', '')}).")
            return 2
        lock_ok, lock, notes = run45b.check_or_write_lock(man, ctx)
        for n_ in notes:
            print(f" [lock] {n_}")
        if not lock_ok and not args.smoke:
            print("\n STOP: results/logs/v45b_lock.json was written by other Part B code or data (see the [lock] lines). The "
                  "results in this folder are locked: use a new results folder instead of overwriting them.")
            return 2
        print(f"\n Part B: {len(V45['datasets']) * len(CONFIG['V43']['replicates'])} units (datasets x replicates); "
              "1 worker (the units train networks)")
        tables = timer.run("E", "Part B units (new networks, all arms)", lambda c: run45b.stage_collect(c, man), ctx)
    else:
        tables = {k: stages.load_table(n) for k, n in run45b.TABLES.items()}
    comp_ok, comp = run45b.completeness(tables, man, ctx.failures)
    stages.save_table(comp, "V45B_completeness", ctx)
    print(f" completeness: {'complete' if comp_ok else 'INCOMPLETE'} ({int(comp['Ok'].sum())} of {len(comp)} checks passed)")
    agr_ok, agr = run45b.agreement_with_part_a(tables["arms"], smoke=bool(args.smoke)) if tables and len(tables.get("arms", [])) \
        else (False, None)
    if agr is not None:
        stages.save_table(agr, "V45B_agreement_part_a", ctx)
        print(f" agreement with the locked Part A table: {'equal' if agr_ok else 'DIFFERENT'} (tables/V45B_agreement_part_a.csv)")
    if not comp_ok or not agr_ok:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   {r['Dataset']} rep {r['Replicate']}: {r['Check']} - expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:
            print("\n STOP: incomplete, or the Part A systems are not reproduced; no comparison is computed. Send results/logs/run.log.")
            tables = None
    res = timer.run("T", "replacement rule, ensembles, contrasts", lambda c: run45b.analyse(c, tables), ctx) \
        if tables is not None and len(tables.get("arms", [])) else None
    total_min = (time.perf_counter() - t_start) / 60.0
    info = {"mode": mode, "prov": prov, "manifest": man, "total_min": total_min, "smoke": bool(args.smoke), "completeness": comp,
            "agreement": agr, "training": tables.get("training") if tables else None}
    rep_path = timer.run("REPORT", "report", lambda c: report45b.write_report(info, timer.rows, res), ctx) if res else None
    zip_path = None
    if not args.no_zip:
        try:
            zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_partB_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")
    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min." + (f" Report: {rep_path}" if rep_path else ""))
    if res is not None and len(res.get("rule_summary", [])):
        for _, r in res["rule_summary"].iterrows():
            print(f"   {r['New']} in place of {r['Replaces']}: {r['Verdict']} ({r['Rule_Rows_Passed']} of {r['Rule_Rows']} rule rows; "
                  f"worst lower bound {r['Worst_Lower_Bound_pp']:+.2f} pp)")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
        for k, v_ in ctx.failures.items():
            print(f"   - {k}: {v_}")
    print("=" * 100)
    if not args.smoke and (not comp_ok or not agr_ok):
        return 2
    return 1 if ctx.failures else 0


def run_v43_check_data():
    """--check-data: every dataset of the v4.3 pools is in place; the former held-out files have their v4.2 SHA-256."""
    import order_audit as oaud
    v = CONFIG["V43"]
    names = list(dict.fromkeys(v["pool_a"] + v["pool_b"] + list(v.get("audited", {}))))
    print(f" Checking {len(names)} datasets in: {', '.join([PATHS['checkpoints']] + RUNTIME['extra_checkpoint_dirs'])}")
    df = oaud.check_files(names)
    for _, r in df.iterrows():
        print(f"   {r['Dataset']:<14} {r['Status'][:110]}")
    ok = oaud.files_ok(df)
    print("\n " + ("ALL DATA FOUND." if ok else "SOMETHING IS MISSING OR DIFFERENT (see above). Move the v4.2 data with: "
                   "python tools/import_checkpoints.py \"..\\ProjectEEG_v4.2\\data\\checkpoints\" --move"))
    return 0 if ok else 2


def _v43_files(ctx, datasets):
    import order_audit as oaud
    from stages import save_table
    df = oaud.check_files(datasets)
    save_table(df, "H_files", ctx)
    for _, r in df.iterrows():
        print(f"   {r['Dataset']:<14} {r['Status'][:100]}")
    return df


def _v43_pools(ctx, forenzo_dir):
    import order_audit as oaud
    from stages import save_table
    try:
        rec = oaud.decide_pools(forenzo_dir)
    except oaud.AuditError as e:
        print(f"\n [audit] {e}")
        ctx.failures["O-2 audits"] = str(e)
        return None
    pools_t, order_t, fz_t = oaud.pool_tables(rec)
    save_table(pools_t, "H_pools", ctx)
    save_table(order_t, "H_order_audit", ctx)
    save_table(fz_t, "H_forenzo_audit", ctx)
    subj = oaud.subject_order_table()
    if len(subj):
        save_table(subj, "H_order_audit_subjects", ctx)
    return rec


def run_development(args, t_start):

    import numpy as np  # noqa: F401
    import pandas as pd
    import stages
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    prov = write_provenance(ctx)
    mode = "development stages: " + ("smoke test (8 subjects/dataset, 1 epoch; numbers are NOT results)" if args.smoke else (
        "report only" if args.report_only else ("check data" if args.check_data else (
            "check held-out candidates" if args.check_heldout else "full run"))))
    workers = int(RUNTIME["workers"])
    print("=" * 100)
    print(f" ProjectEEG {VERSION} | {mode}")
    print(f" started {prov['started']} | config {ctx.config_hash} | code {prov['code_hash']} | analysis plan {prov['analysis_plan_hash']} | git: {prov['git']}")
    print(f" results -> {PATHS['results']}")
    print(f" data    <- {', '.join([PATHS['checkpoints']] + RUNTIME['extra_checkpoint_dirs'])}")
    print(f" caches  -> {PATHS['cache']}" + ("   (outside OneDrive, so OneDrive does not sync the cache files)" if RUNTIME.get("cache_outside_onedrive") else ""))
    wi = RUNTIME.get("workers_info", {})
    mem = wi.get("available_memory_gb")
    print(f" workers : {workers} x {CONFIG.get('CPU_THREADS', 4)} threads" + (
        f"   (automatic: {wi.get('logical_cpus')} logical CPUs, {mem:.1f} GB free memory)" if mem else
        ("   (automatic)" if "logical_cpus" in wi else "   (--workers)")))
    env = prov["environment"]
    print(f" python {env['python']} | numpy {env['numpy']} | scipy {env['scipy']} | sklearn {env['sklearn']} | "
          f"mne {env['mne']} | moabb {env['moabb']} | torch {env['torch']}")
    print("=" * 100)

    timer = StageTimer()
    if args.check_heldout:
        timer.run("A-H", "held-out candidates (MOABB metadata only)", check_heldout, ctx)
        return 0
    if not args.report_only:
        inv = timer.run("A", "data inventory (file headers)", stages.stage_a_inventory, ctx)
        if inv is None:
            return 2
        print_inventory(inv)
        bench = inv[inv["Role"] == "benchmark"]
        missing = bench[bench["Status"] != "ok"]
        if args.check_data:
            ctrl_missing = inv[(inv["Role"] != "benchmark") & (inv["Status"] != "ok")]
            print("\n " + ("ALL BENCHMARK DATA FOUND." if len(missing) == 0 else f"MISSING: {', '.join(missing['Dataset'])}"))
            if len(ctrl_missing):
                print(f" Preprocessing-control files missing (Stage E-4 will skip them): {', '.join(ctrl_missing['Dataset'])}")
            return 0 if len(missing) == 0 else 2
        if len(missing):
            print(f"\n Stopping: benchmark data missing for {', '.join(missing['Dataset'])}. Run with --check-data for details.")
            return 2

        wanted = [s.strip().upper().replace("-", "") for s in args.stages.split(",") if s.strip()]
        run_stage = (lambda s: (not wanted) or (s in wanted) or (s in ("C1", "C2") and "C" in wanted))
        info = stages.size_info_from_inventory(inv)
        if workers > 1:
            units = []
            for st_name, builder in stages.UNIT_BUILDERS.items():
                if st_name == "F" and not args.run_heldout:
                    continue
                if st_name == "E4" and not CONFIG["STAGES"].get("run_physionet_preproc_control", True):
                    continue
                if st_name == "F" or run_stage(st_name):
                    units.extend(builder(info))
            todo = [u for u in units if not _marker_matches(ctx, u)]
            print(f"\n {len(units)} units in the selected stages, {len(units) - len(todo)} already finished earlier.")
            if todo:
                parallel_phase(todo, ctx, timer, workers)
        if run_stage("B"):
            timer.run("B", "within-dataset benchmark (7 datasets x 5 models)", stages.stage_b_benchmark, ctx)
        if run_stage("C1"):
            timer.run("C-1", "repeated cross-validation", stages.stage_c1_repeated_cv, ctx)
        if run_stage("C2"):
            timer.run("C-2", "baselines and component ablations", stages.stage_c2_ablation, ctx)
        if run_stage("D"):
            timer.run("D", "calibration-budget curve", stages.stage_d_curve, ctx)
        if run_stage("E"):
            timer.run("E", "cross-dataset transfer", stages.stage_e_cross_dataset, ctx)
        if run_stage("E4") and CONFIG["STAGES"].get("run_physionet_preproc_control", True):
            timer.run("E-4", "PhysionetMI preprocessing control", stages.stage_e4_preprocessing, ctx)
        if run_stage("R"):
            timer.run("R", "reproducibility check (weight cache off)", lambda c: stages.stage_r_reproducibility(c, stages.load_table("B_subject_scores_all")), ctx)
        if args.run_heldout:
            timer.run("F", "held-out datasets", stages.stage_f_heldout, ctx)

    # Statistics stages (cheap) always rebuild from the saved tables
    df_subj, master, df_var = stages.load_stage_b()
    if len(master):
        b1 = timer.run("B-1", "meta-analysis (primary)", stages.stage_b1_meta, ctx, master, df_subj)
        timer.run("B-2", "loss audit", stages.stage_b2_loss_audit, ctx, df_subj)
        timer.run("B-3", "subject-level model + null calibration", stages.stage_b3_lme, ctx, df_subj, b1)
        timer.run("B-4", "multiplicity sensitivity", stages.stage_b4_multiplicity, ctx, df_subj, master, b1)
        timer.run("B-5", "secondary metrics (AUC, Brier)", stages.stage_b5_secondary, ctx, master)
        timer.run("B-6", "moderators (exploratory)", stages.stage_b6_moderators, ctx, df_subj)
        timer.run("C-3", "exploratory adaptation variants", stages.stage_c3_variants, ctx, df_var)
        c1 = stages.load_table("C1_repeated_cv_subject_scores")
        if len(c1):
            timer.run("C-1s", "repeated cross-validation summary", stages.summarize_repeated_cv, ctx, df_subj, c1)
        c2s = stages.load_table("C2_ablation_subject_scores")
        if len(c2s):
            timer.run("C-2s", "C-2 references = Stage B models (check)", stages.check_c2_references, ctx, c2s, df_subj)

    unit_rows = pd.DataFrame(ctx.unit_log)
    cache_stats = {}
    if len(unit_rows) and "EEGNet_Trained" in unit_rows.columns:
        cache_stats = {"trained": int(unit_rows["EEGNet_Trained"].fillna(0).sum()), "hits": int(unit_rows["EEGNet_Reused"].fillna(0).sum()),
                       "seconds_saved": float(unit_rows["EEGNet_Seconds_Saved"].fillna(0).sum()),
                       "seconds_trained": float(unit_rows["EEGNet_Train_Seconds"].fillna(0).sum())}

    import figures
    import report
    figs = timer.run("FIG", "figures", lambda c: figures.make_all_figures(), ctx) or []
    total_min = (time.perf_counter() - t_start) / 60.0
    rep_path = timer.run("REPORT", "report", lambda c: report.write_report(c, timer.rows, figs, cache_stats, total_min, mode, prov), ctx)

    zip_path = None
    if not args.no_zip and not args.check_data:
        try:
            zip_path = zip_results(f"ProjectEEG_v{VERSION}_development_{'smoke_' if args.smoke else ''}results.zip")
        except Exception as e:
            print(f" [warn] could not write the results zip: {e}")

    print("\n" + "=" * 100)
    print(f" Finished in {total_min:.1f} min. Report: {rep_path}")
    if cache_stats:
        print(f" EEGNet trainings: {cache_stats.get('trained', 0)} computed, {cache_stats.get('hits', 0)} identical ones reused "
              f"(~{cache_stats.get('seconds_saved', 0.0) / 60.0:.0f} min saved)")
    if zip_path:
        print(f" Send back this file: {zip_path}")
    if ctx.failures:
        print(f" {len(ctx.failures)} unit(s) failed; see the report and logs/run.log:")
        for k, v in ctx.failures.items():
            print(f"   - {k}: {v}")
    print("=" * 100)
    return 1 if ctx.failures else 0


def run_bci27_import(args):
    """BCI 2027 study, plan section 10: its inputs, each checked against its SHA-256; the source folders are only read."""
    import run_bci27
    print(f" BCI 2027 import from: {'; '.join(args.bci27_import)}  ->  {PATHS['data']}")
    code, rows = run_bci27.import_inputs(args.bci27_import)
    for r in rows:
        print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<62} {r.get('Status')}")
    print("\n " + ("IMPORT COMPLETE. Next: python code/main.py --bci27 --smoke" if code == 0 else
                   "IMPORT NOT COMPLETE (see the NO lines). Nothing was changed in the source folders."))
    return code


def run_bci27(args, t_start):
    """BCI 2027 leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md), analysis environment."""
    import pandas as pd
    import stages
    import run_bci27 as rb
    import analysis_bci27 as an
    import bci27_settings as bs
    import tempfile
    config.set_global_seed(CONFIG["SEED"], include_torch=True)
    ctx = stages.RunContext(fresh=False)
    # release 4.9.3 (M1): a results folder that already has a lock holds a started or finished study. Until every gate
    # (frozen, inputs, git, lock) has passed, nothing of it is written: the provenance of this call is held in a
    # temporary folder, and a stop writes reports/BCI27_STOP_REPORT.md only (no report, record, timing, table or zip).
    locked = os.path.exists(rb.lock_path())
    held = {"dir": None, "released": not locked}
    if locked:
        held["dir"] = tempfile.mkdtemp(prefix="bci27_provenance_")
        logs_dir = PATHS["logs"]
        PATHS["logs"] = held["dir"]
        try:
            prov = write_provenance(ctx)
        finally:
            PATHS["logs"] = logs_dir
    else:
        prov = write_provenance(ctx)

    def release_provenance():
        """M1: the held provenance goes into logs/ once every gate has passed (prov['paths'] is PATHS again). On a
        locked folder --report-only keeps the run's provenance and writes logs/provenance_report_only.json instead."""
        if held["released"]:
            return
        held["released"] = True
        try:
            if args.report_only:
                with open(os.path.join(PATHS["logs"], "provenance_report_only.json"), "w", encoding="utf-8") as fh:
                    json.dump(prov, fh, indent=2, default=str)
            else:
                with open(os.path.join(PATHS["logs"], "provenance.json"), "w", encoding="utf-8") as fh:
                    json.dump(prov, fh, indent=2, default=str)
                for n_ in ("config_used.json", "requirements_used.txt"):
                    shutil.copyfile(os.path.join(held["dir"], n_), os.path.join(PATHS["logs"], n_))
        finally:
            shutil.rmtree(held["dir"], ignore_errors=True)
            held["dir"] = None

    mode = ("BCI 2027 study, smoke test (8 subjects per dataset, 1 epoch; numbers are NOT results)" if args.smoke else
            ("BCI 2027 study, report only" if args.report_only else "BCI 2027 leakage and unit-error study"))
    _print_banner(ctx, prov, mode)
    print(f" plan {bs.plan_hash()} | CONFIG BCI27 {bs.settings_hash()}")
    timer = StageTimer()
    frozen_ok, frozen_rows = rb.frozen_check()
    n_eq = sum(1 for _, a, b in frozen_rows if a == b)
    print(f" frozen check: {n_eq} of {len(frozen_rows)} rows as frozen")
    for n, a, b in frozen_rows:
        if a != b:
            print(f"   DIFFERS: {n}: {b} (frozen: {a})")
    info = {"mode": mode, "smoke": bool(args.smoke), "frozen_rows": frozen_rows, "code_release": config.CODE_RELEASE}

    def finish(code, res=None):
        info["failures"] = dict(ctx.failures)
        zip_path = None
        if not held["released"]:
            # M1: a stop before every gate passed, in a folder that already had a lock
            shutil.rmtree(held["dir"], ignore_errors=True)
            held["dir"] = None
            rep = an.write_stop_report(info)
        else:
            rep = an.write_report(info, res, timer.rows)
            if not args.no_zip and not args.report_only:
                try:
                    zip_path = zip_results(f"ProjectEEG_v{config.CODE_RELEASE}_bci27_{'smoke_' if args.smoke else ''}results.zip")
                except Exception as e:
                    print(f" [warn] could not write the results zip: {e}")
        print("\n" + "=" * 100)
        print(f" Finished in {(time.perf_counter() - t_start) / 60.0:.1f} min (exit code {code}). Report: {rep}")
        if zip_path:
            print(f" Send back this file: {zip_path}")
        if ctx.failures:
            print(f" {len(ctx.failures)} part(s) failed; see logs/run.log:")
            for k, v_ in ctx.failures.items():
                print(f"   - {k}: {v_}")
        print("=" * 100)
        return code

    def stop(msg):
        info["stop"] = msg
        print(f"\n STOP: {msg}")

    if not frozen_ok and not args.smoke:      # the smoke settings change CONFIG, so its frozen rows differ (as v4.8)
        stop("code, settings or plan differ from the frozen versions (see above). Restore them from the release zip.")
        return finish(2)
    ok_in, in_rows, rec = rb.check_inputs()
    for r in in_rows:
        print(f"   {'ok ' if r.get('Ok') else 'NO '} {str(r.get('Item')):<40} {r.get('Status')}")
    info["inputs"] = ("every file as imported (SHA-256)" if ok_in else
                      "; ".join(f"{r['Item']}: {r['Status']}" for r in in_rows if not r.get("Ok")))
    if not ok_in:
        stop("the inputs are not complete or differ from the import (see above). Run --bci27-import first.")
        return finish(2)
    # git gate (plan 10)
    git_pending = None
    if args.smoke:
        info["git_text"] = "not checked (smoke test)"
    elif args.report_only:
        # release 4.9.2: the state the run recorded (HEAD, or NOT verified with the reason), not a fixed text; release
        # 4.9.3 (M2): with the later runs of the folder, and beside it the state at this --report-only (read-only git
        # queries; logs/bci27_git.json is not written)
        info["git_text"] = rb.git_text(rb.load_git_record()) + " (as recorded by the run, logs/bci27_git.json)"
        info["git_now_text"] = rb.live_git_text() + " (read-only check at this --report-only; not recorded)"
        print(f" git now: {info['git_now_text']}")
    else:
        gs = rb.git_state()
        print(f" plan commit: HEAD {gs.get('head') or '-'}; " + ("committed and pushed" if gs["ok"] else gs["reason"]))
        if not gs["ok"] and not os.path.exists(rb.lock_path()):
            if not args.bci27_skip_git_check:
                stop("plan section 10 - the plan and the code are committed and pushed before the study starts ("
                     f"{gs['reason']}). Commit and push them, then run again; or --bci27-skip-git-check (recorded).")
                return finish(2)
            gs = dict(gs, skipped=True)
            print(" WARNING: --bci27-skip-git-check: the public commit of the plan is NOT verified (recorded).")
        # release 4.9.3 (M1): recorded in logs/bci27_git.json only after the lock check has passed
        git_pending = gs
        info["git_text"] = "this call: " + rb.git_text(gs) + " (not recorded yet)"
    subs = rb.pool_subjects()
    targets = rb.real_targets()
    full_list = rb.units(subs, with_c2=True, targets=targets)
    # C2 (plan 5): a unit run takes it from its command line; --report-only from the record of the last unit run of
    # this results folder (release 4.9.2), the command line only when there is no record
    skip_c2 = bool(args.bci27_skip_c2)
    c2_src = ""
    if args.report_only:
        run_rec = rb.load_run_record()
        if run_rec is not None:
            if skip_c2 != run_rec["skip_c2"]:
                print(f" NOTE: --bci27-skip-c2 {'given' if skip_c2 else 'not given'}, but the last run "
                      f"{'did not compute' if run_rec['skip_c2'] else 'computed'} C2: the run record decides "
                      "(logs/bci27_run.json).")
            skip_c2 = run_rec["skip_c2"]
            c2_src = " (as recorded by the last run, logs/bci27_run.json)"
        else:
            c2_src = " (no run record; from the command line)"
    unit_list = rb.units(subs, with_c2=not skip_c2, targets=targets)
    info["c2_text"] = ("not run (--bci27-skip-c2)" if skip_c2 else "run (last block)") + c2_src
    print(f" units: {len(unit_list)} ({sum(1 for u in unit_list if u.unit.startswith(('RL_', 'RU_')))}"
          f" real errors, {sum(1 for u in unit_list if u.unit.startswith('U_'))} axis U, "
          f"{sum(1 for u in unit_list if u.unit.startswith('L_'))} axis L, {sum(1 for u in unit_list if u.unit.startswith('C2_'))} C2)"
          + ("" if args.report_only else "; 1 worker (the units train networks; --workers is not used)"))
    lock_ok, _, notes = rb.check_or_write_lock(rec, ctx, full_list, write=not args.report_only)
    for n_ in notes:
        print(f" [lock] {n_}")
    info["lock_text"] = "as written by the first run of this folder" if lock_ok else "; ".join(notes)
    if not lock_ok and not args.smoke:
        stop("results_bci2027/logs/bci27_lock.json was written for other inputs, plan or code (see the [lock] lines). "
             "Use a new results folder instead of overwriting locked results.")
        return finish(2)
    # every gate passed (release 4.9.3, M1): only now the provenance of this call and its git state are written
    release_provenance()
    if git_pending is not None:
        g = rb.record_git(git_pending)
        info["git_text"] = rb.git_text(g)
    if args.report_only:
        tables = {k: stages.load_table(n) for k, n in rb.TABLES.items()}
    else:
        rb.write_run_record(skip_c2)        # release 4.9.2: read back by --report-only
        tables = timer.run("U", f"{len(unit_list)} units", lambda c: rb.collect(c, unit_list), ctx)
        if tables is None:
            return finish(2)
    ok_c, comp = rb.completeness(tables, ctx.failures, unit_list, subs, smoke_run=bool(args.smoke), targets=targets)
    info["completeness"] = comp
    stages.save_table(comp, "BCI27_completeness", ctx)
    print(f" completeness gate: {'passed' if ok_c else 'NOT passed (see tables/BCI27_completeness.csv)'} "
          f"({int(comp['Ok'].sum())} of {len(comp)} checks)")
    if not ok_c:
        for _, r in comp[~comp["Ok"]].iterrows():
            print(f"   NO  {r['Check']}: expected {r['Expected']}, found {r['Found']}")
        if not args.smoke:      # plan 10: fail closed, no summary and no fallback decision on incomplete results
            stop("incomplete (plan section 10); no summary and no fallback decision are computed. Run the same command "
                 "again to compute missing units; if it stays incomplete, send results_bci2027/logs/run.log.")
            info["removed_stale"] = an.remove_stale_tables()     # release 4.9.2: no stale summary beside this report
            if info["removed_stale"]:
                print(f" deleted the summary tables of an earlier complete state: {', '.join(info['removed_stale'])}")
            return finish(2)
    res = an.run_analysis(tables)
    for k, name in an.TABLE_NAMES.items():
        if isinstance(res.get(k), pd.DataFrame):
            stages.save_table(res[k], name, ctx)
    print(f" fallback rule: {res['decision']}")
    return finish(0 if ok_c else 1, res)


def _marker_matches(ctx, u):
    """True if this unit already has a valid marker (finished in an earlier run)."""
    import stages
    try:
        state, _, _, _ = stages.marker_state(ctx, u.stage, u.unit, list(u.deps) + [u.fn])
        return state == "match"
    except Exception:
        return False


if __name__ == "__main__":
    sys.exit(main())
