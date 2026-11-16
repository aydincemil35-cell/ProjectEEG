"""
ProjectEEG v4.6 - settings of the confirmatory study on the second session of pool c (docs/CONFIRMATORY_PLAN_V46.md).

They live here, not in config.py: config.py and data_io.py are part of the key of every evaluation unit and of the frozen
core hash (082256fdf884), so they stay byte-identical to release 4.4.0. The settings have their own hash, frozen with the
plan on 2026-11-15 (FROZEN_SETTINGS_HASH) and checked at the start of every v4.6 build and analysis.
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

V46 = {
    # Data (plan section 3.2): the pool c datasets with at least two sessions; session 2 recorded on another day
    "datasets": ["Kumar2024", "Ma2022", "Farabbi2020", "Pan2023", "Pan2025", "Wang2025", "Zhou2020"],
    "session1_from_v44": ["Kumar2024", "Farabbi2020", "Pan2023", "Pan2025", "Wang2025", "Zhou2020"],
    "session1_built": ["Ma2022"],
    # hash of the corrected v4.4 manifest (poolc.manifest_hash; release 4.4.2, Zhou2020 corrected)
    "session1_manifest_hash": "62ba1f926e96",
    "session_labels": ["0", "1"],
    "documented_sessions": {"Kumar2024": 6, "Ma2022": 5, "Farabbi2020": 3, "Pan2023": 2, "Pan2025": 2, "Wang2025": 2,
                            "Zhou2020": 7},
    "positional_sessions": ["Farabbi2020"],
    "different_days": {
        "Kumar2024": "6 sessions on separate days (MOABB docstring at the pinned commit; Zenodo 10.5281/zenodo.10694880)",
        "Ma2022": "5 days, 2-3 days apart (Ma et al. 2022, Scientific Data 9:531)",
        "Farabbi2020": "3 sessions on consecutive days (MOABB docstring; Zenodo 10.5281/zenodo.5882500)",
        "Pan2023": "2 separate days, at most 100 h apart except subject 9 (MOABB docstring; Dataverse 10.7910/DVN/251NOW)",
        "Pan2025": "2 separate days (MOABB docstring; Dataverse 10.7910/DVN/GH74ZG)",
        "Wang2025": "2 days mapped to 2 sessions (MOABB docstring; IEEE TNSRE 33:2834, 2025)",
        "Zhou2020": "7 sessions, about one every 2 days over 2 weeks (MOABB docstring; IEEE DataPort 10.21227/f1c7-7x89)",
    },
    # Rules (plan section 3.4)
    "rules": {"min_subjects": 10, "min_sessions": 2, "min_trials": 60, "min_grid_channels": 11,
              "core_channels": ["C3", "Cz", "C4"], "attempts_per_run": 2, "failed_runs_to_exclude": 2,
              "max_subject_attempts": 4},
    # the v4.4 ranges (CONFIG["V44"]["count_ranges"]); the same documented count holds for every session
    "count_ranges": {"Kumar2024": [72, 88], "Ma2022": [67, 110], "Farabbi2020": [144, 176], "Pan2023": [108, 132],
                     "Pan2025": [135, 225], "Wang2025": [180, 220], "Zhou2020": [90, 150]},
    "duration": {"window_end_s": 4.0, "vary_range_s": 0.5, "min_measured_fraction": 0.5, "min_long_fraction": 0.8,
                 "end_codes": [897, 898], "end_texts": ["trial_end", "trialend", "end_of_trial"]},
    "s1_max_abs_diff_sd": 0.001,
    "trial_count_tolerance": 0.10,
    "max_count_deviations": 0.10,
    "s3_median_tolerance": 0.10,
    "store_check": ["Zhou2020"],
    "keep_until_end": ["Kumar2024", "Zhou2020"],
    # Trial order (plan section 3.5)
    "order_o1": {"Kumar2024": True, "Ma2022": True, "Farabbi2020": True, "Pan2023": True, "Pan2025": True,
                 "Wang2025": True, "Zhou2020": True},
    "order_o2_min_median_z": -3.0,
    # System and evaluation (plan section 2)
    "models": ["FBCSP", "TS-LDA", "EEGNet-DANN", "TSMNet"],
    "system": {"name": "Ensemble FBCSP+TSMNet+DANN", "members": ["FBCSP", "TSMNet", "EEGNet-DANN"]},
    "comparator": {"name": "Ensemble FBCSP+TS+DANN", "members": ["FBCSP", "TS-LDA", "EEGNet-DANN"]},
    "arms": ["ZS_Static", "ZS_CTTEA", "FT_New", "Carry", "Carry_CTTEA", "Carry_FT_New"],
    "benchmark_arms": ["ZS_Static", "ZS_CTTEA", "FT_New"],
    "n_replicates": 3,
    "frozen_files": {"cross_session.py": "76d07db090"},
    # Tests (plan section 5): D = 100 x (BAcc minuend - BAcc subtrahend) of the system; the statistic is the mean of
    # dataset means of D + shift; one-sided sign-flip test (stats.signflip_test), fixed sequence H1 -> H2
    "tests": {
        "H1": {"minuend": "Carry_CTTEA", "subtrahend": "FT_New", "shift_pp": 0.5, "seed": 4601,
               "kind": "non-inferiority, margin 0.5 pp"},
        "H2": {"minuend": "Carry_CTTEA", "subtrahend": "ZS_Static", "shift_pp": 0.0, "seed": 4602, "kind": "superiority"},
        "order": ["H1", "H2"], "alpha_one_sided": 0.025, "n_flips": 100000, "min_datasets": 2,
    },
    "harm_pp": 2.0,
    "round_decimals": 9,
    # development estimates (v4.5 Part B, system, session 2, N 123)
    "development": {"H1": {"subject_weighted": 0.94, "dataset_weighted": 1.33},
                    "H2": {"subject_weighted": 2.08, "dataset_weighted": 2.89}},
    # TSMNet diagnostic used by the completeness gate (plan section 4): smallest eigenvalue >= ratio x ReEig threshold
    "min_eig_ratio": 0.9,
    "reeig_eps": 1e-4,
}

# Frozen with docs/CONFIRMATORY_PLAN_V46.md on 2026-11-15 (checked at the start of every v4.6 build and analysis)
FROZEN_SETTINGS_HASH = "99ca66ec14ad"
FROZEN_PLAN_HASH = "58f94cddb375"


def settings_hash():
    return hashlib.sha256(json.dumps(V46, sort_keys=True).encode()).hexdigest()[:12]


def plan_path():
    return os.path.join(PROJECT_ROOT, "docs", "CONFIRMATORY_PLAN_V46.md")


def plan_hash():
    p = plan_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def frozen_rows():
    """[(name, expected, actual)] of v4.6: plan, settings and the frozen cross-session file."""
    import config
    rows = [("CONFIG V46 (code/v46_settings.py)", FROZEN_SETTINGS_HASH, settings_hash()),
            ("docs/CONFIRMATORY_PLAN_V46.md", FROZEN_PLAN_HASH, plan_hash())]
    have = config.code_file_hashes(list(V46["frozen_files"]))
    for f, h in sorted(V46["frozen_files"].items()):
        rows.append((f"{f} (v4.5 cross-session functions)", h, have.get(f, "missing")))
    return rows


# The core code and config hashes of the locked v4.4.0 run (run45.LOCKED_*; repeated here so that the data environment,
# which has no torch, can check them without importing run45)
LOCKED_CORE_CODE_HASH = "082256fdf884"
LOCKED_CONFIG_HASH = "6327a92b59e8"
CORE_MODULES = ("config.py", "data_io.py", "models.py", "evaluation.py", "stats.py")


def core_code_hash():
    import config
    return hashlib.sha256(json.dumps(config.code_file_hashes(list(CORE_MODULES)), sort_keys=True).encode()).hexdigest()[:12]


def frozen_check():
    """Plan section 2: every frozen file and setting (the rows of run45b.frozen_check, computed without importing torch)
    plus this study's plan, settings and cross_session.py. Returns (all equal, [(name, expected, actual)])."""
    import config
    import v45_settings as vs
    import v45b_settings as vb
    _, rows = config.v44_frozen_check()
    rows = list(rows) + [
        ("CONFIG['V45'] (v4.5 settings, code/v45_settings.py)", vs.FROZEN_SETTINGS_HASH, vs.settings_hash()),
        ("docs/DEV_PLAN_V45.md", vs.FROZEN_PLAN_HASH, vs.plan_hash()),
        ("docs/DEV_PLAN_V45_AMENDMENT_1.md", vs.FROZEN_AMENDMENT_1_HASH, vs.amendment_1_hash()),
        ("AMENDMENT_1 (code/v45_settings.py)", vs.FROZEN_AMENDMENT_1_SETTINGS_HASH, vs.amendment_1_settings_hash()),
        ("core code (config.py, data_io.py, models.py, evaluation.py, stats.py)", LOCKED_CORE_CODE_HASH, core_code_hash()),
        ("config hash (get_config_hash)", LOCKED_CONFIG_HASH, config.get_config_hash())]
    rows += vb.frozen_rows() + frozen_rows()
    return all(a == b for _, a, b in rows), rows
