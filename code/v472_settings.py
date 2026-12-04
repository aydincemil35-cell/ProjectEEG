"""
ProjectEEG v4.7.2 - settings of the corrected v4.7 analysis (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, a declared deviation
from docs/CONFIRMATORY_PLAN_V47.md under its section 11).

The v4.7 plan and settings (v47_settings.py, hash cb9eee5b43e5) are unchanged and still checked. This module adds the
amendment's data rules R1-R4, the run-health diagnostics G1-G3, the sensitivity rows S1-S3 and the folders of v4.7.2. Its
own hash and the amendment's hash are frozen below and checked at the start of every v4.7.2 build and analysis. Like
v47_settings.py it imports neither torch nor MNE (the data environment runs the same check).
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

V472 = {
    "version": "4.7.2",
    "amendment_file": "docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md",
    # the locked 4.7.1 analysis (amendment section 1): its data are the input of R1
    "source": {"manifest_hash": "ea63b24a9763", "plan_hash": "b471eb0dbea4", "settings_hash": "cb9eee5b43e5",
               "code_release": "4.7.1"},
    # v4.7 modules that v4.7.2 calls; they must stay as released in 4.7.1 (sha256 of the file, 10 hex, line endings
    # normalised, as config.code_file_hashes)
    "frozen_files_471": {"unit47.py": "3c7a8ec59d", "build47.py": "20504f6038", "loaders47.py": "b5fca9dd43",
                         "analysis47.py": "be9439fe20", "run47.py": "6d206fdea6", "report47.py": "932bd691b1"},
    # folders (amendment sections 4 G3 and 6); relative to the project folder (results) or to data/ (the rest)
    "folders": {"results": "results_v472", "results_smoke": "results_smoke/v472", "data": "v472",
                "manifest": "v472_manifest.json", "cache": "cache_v472", "smoke_data": "v472_smoke_data",
                "rawcheck": "v472_rawcheck"},
    # R1 scale correction (ds007221 only). Median trial SD = median over trials of (mean over channels of the SD over samples)
    "r1": {"datasets": ["XEnvGraz", "XEnvHybridGraz"], "threshold": 1000.0, "factor": 1e-6},
    # R1 check: three subject-sessions rebuilt from the raw files with the 4.7.1 loader and the R1 factor
    "raw_check": {"subject_sessions": [["XEnvGraz", 1, "ses-01", 1e-6], ["XEnvHybridGraz", 37, "ses-01", 1e-6],
                                       ["XEnvHybridGraz", 74, "ses-01", 1.0]],
                  "max_abs_diff_sd": 0.001,
                  "unsigned_base": "https://s3.amazonaws.com/openneuro.org/ds007221/"},
    # R2 scale gate (after R1), in microvolts
    "r2": {"min_median_sd": 0.1, "max_median_sd": 500.0, "max_ratio": 50.0},
    # R3 duplicated recordings: trial-level scan per source; correlation of trials (channels x samples, mean removed, unit
    # norm) above r_min; m >= fraction x the shorter session's trials -> both not usable; 1 <= m < that -> stop
    "r3": {"r_min": 0.99, "duplicate_fraction": 0.5,
           "sources": {"ds007221": ["XEnvGraz", "XEnvHybridGraz"], "figshare": ["Ma2022"]}},
    # R4 dead channels: channel SD over the session below min_ratio x the session's median channel SD -> stop
    "r4": {"min_ratio": 1e-4},
    # trials above this absolute value (microvolts, after R1) are listed (no trial is removed); sensitivity row S2
    "spike_uV": 5000.0,
    # G1 constant output: SD over the evaluation trials of the class-1 probability below min_sd -> flagged (S3)
    "g1": {"min_sd": 1e-6},
    # G2 ReEig clamp rate of TSMNet: share of eigenvalues <= eps x (1 + rel_tol); flagged above flag_share
    "g2": {"eps": 1e-4, "rel_tol": 1e-6, "flag_share": 0.9},
    # Expected from the stored 4.7.1 data (scan of 03.12.2026); reported beside what the build finds, no rule
    "expected": {
        "r2_range": {"XEnvGraz": [7.7, 39.9], "XEnvHybridGraz": [2.9, 41.1], "Ma2022": [0.36, 8.0]},
        "r2_ratio": {"XEnvGraz": 5.2, "XEnvHybridGraz": 14.1, "Ma2022": 22.5},
        "r3_pairs": [["XEnvHybridGraz", 60, "ses-01", "XEnvHybridGraz", 61, "ses-01"],
                     ["Ma2022", 8, "ses-05", "Ma2022", 9, "ses-02"],
                     ["Ma2022", 15, "ses-02", "Ma2022", 15, "ses-04"],
                     ["Ma2022", 15, "ses-05", "Ma2022", 17, "ses-03"],
                     ["Ma2022", 16, "ses-01", "Ma2022", 17, "ses-04"],
                     ["Ma2022", 16, "ses-02", "Ma2022", 18, "ses-04"],
                     ["Ma2022", 16, "ses-03", "Ma2022", 18, "ses-05"],
                     ["Ma2022", 16, "ses-04", "Ma2022", 19, "ses-02"],
                     ["Ma2022", 20, "ses-02", "Ma2022", 20, "ses-03"]],
        "s1_subjects": {"XEnvHybridGraz": [60, 61], "Ma2022": [8, 9, 15, 16, 17, 18, 19, 20]},
        "subject_sessions_before": 248, "subject_sessions_after": 230,
        "n_subjects": {"XEnvGraz": 14, "XEnvHybridGraz": 48, "Ma2022": 25},
        "spike_trials": [["Ma2022", 2, "ses-01", 0], ["Ma2022", 2, "ses-02", 78], ["Ma2022", 12, "ses-04", 59],
                         ["XEnvHybridGraz", 39, "ses-01", 40], ["XEnvHybridGraz", 52, "ses-01", 78]],
        "r4_min_ratio": 0.0054,
    },
    # The locked 4.7.1 analysis as printed in its report (results/reports/V47_REPORT.md of release 4.7.1), for the
    # side-by-side table (amendment section 5)
    "locked_471": {
        "lock": {"plan": "b471eb0dbea4", "settings": "cb9eee5b43e5", "manifest": "ea63b24a9763", "code_release": "4.7.1",
                 "run": "2026-11-21"},
        "H1": {"estimate": 0.05, "ci": [-0.35, 0.46], "p": "0.00526", "decision": "rejected", "K": 3, "N": 87},
        "H2": {"estimate": 1.19, "ci": [0.74, 1.64], "p": "1/100,001", "decision": "rejected", "K": 3, "N": 87},
        "per_dataset": {"XEnvGraz": {"N": 14, "D1": 0.53, "D2": 2.01}, "XEnvHybridGraz": {"N": 48, "D1": 0.31, "D2": 0.84},
                        "Ma2022": {"N": 25, "D1": -0.69, "D2": 0.73}},
    },
}

# Frozen with code release 4.7.2 (2026-12-03): the amendment approved by the user on 2026-12-03 and these settings
FROZEN_AMENDMENT_HASH = "889eb67c9420"
FROZEN_V472_SETTINGS_HASH = "f41184397fd5"


def settings_hash():
    return hashlib.sha256(json.dumps(V472, sort_keys=True).encode()).hexdigest()[:12]


def amendment_path():
    return os.path.join(PROJECT_ROOT, *V472["amendment_file"].split("/"))


def amendment_hash():
    p = amendment_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def frozen_rows():
    """[(name, expected, actual)] added by v4.7.2: the amendment, these settings and the 4.7.1 modules it calls."""
    import config
    rows = [("docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md", FROZEN_AMENDMENT_HASH, amendment_hash()),
            ("V472 settings (code/v472_settings.py)", FROZEN_V472_SETTINGS_HASH, settings_hash())]
    have = config.code_file_hashes(list(V472["frozen_files_471"]))
    for f, h in sorted(V472["frozen_files_471"].items()):
        rows.append((f"{f} (release 4.7.1)", h, have.get(f, "missing")))
    return rows


def frozen_check():
    """Every row of the v4.7 frozen check (v4.6 rows, v4.7 plan, v4.7 settings, unit46.py) plus frozen_rows().
    Returns (all equal, [(name, expected, actual)])."""
    import v47_settings as v7
    _, rows = v7.frozen_check()
    rows = list(rows) + frozen_rows()
    return all(a == b for _, a, b in rows), rows
