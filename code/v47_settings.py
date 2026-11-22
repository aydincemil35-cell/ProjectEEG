"""
ProjectEEG v4.7 - settings of the confirmatory study on unseen datasets (docs/CONFIRMATORY_PLAN_V47.md).

They live here, not in config.py: config.py and data_io.py are part of the key of every evaluation unit and of the frozen
core hash (082256fdf884), so they stay byte-identical to release 4.4.0. The settings have their own hash, frozen with the
plan on 2026-11-20 (FROZEN_SETTINGS_HASH) and checked at the start of every v4.7 build and analysis. This module imports
neither torch nor MNE, so the data environment can run the frozen check.
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)


def _replicates():
    """Plan section 2: replicate 1 = default partition and fold seeds; 2-3 = CONFIG['V43']['replicates'][1:3]; 4-10 =
    partition seed 101 x (r - 1), seed base 1000 x (r - 1) + 42."""
    out = [None]
    for r in range(2, 11):
        out.append({"partition_seed": 101 * (r - 1), "seed_base": 1000 * (r - 1) + 42})
    return out


V47 = {
    # Data (plan section 3.2)
    "datasets": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"],
    "source": {"XEnvGraz": "ds007221", "XEnvHybridGraz": "ds007221", "Ma2022": "figshare"},
    "subjects": {"XEnvGraz": list(range(1, 15)), "XEnvHybridGraz": list(range(37, 85)), "Ma2022": list(range(1, 26))},
    "sessions": {"XEnvGraz": ["ses-01", "ses-02"], "XEnvHybridGraz": ["ses-01", "ses-02"],
                 "Ma2022": ["ses-01", "ses-02", "ses-03", "ses-04", "ses-05"]},
    # sensitivity (plan 6, item 4): the two groups inside XEnvHybridGraz
    "subgroups": {"XEnvHybridGraz": {"Hybrid": [37, 73], "Hybrid-online": [74, 84]}},
    "ds007221": {"dataset": "ds007221", "tag": "1.0.3", "doi": "10.18112/openneuro.ds007221.v1.0.3", "licence": "CC0",
                 "api": "https://openneuro.org/crn/graphql",
                 "runs": {"XEnvGraz": {"task": ["graz"], "acq": [None]},
                          "XEnvHybridGraz": {"task": ["hybrid", "hybridonline"], "acq": ["graz"]}},
                 "top_files": ["dataset_description.json", "participants.tsv", "recordings.tsv", "README.md", "CHANGES"],
                 "non_eeg_channels": ["HEO", "VEO", "EKG", "EMG", "Trigger"]},
    "figshare": {"article": 19228725, "version": 1, "doi": "10.6084/m9.figshare.19228725.v1", "licence": "CC BY 4.0",
                 "api": "https://api.figshare.com/v2/articles/19228725/versions/1",
                 "file_stem": "sub-{sub:03d}_{ses}_task_motorimagery", "channels_file": "task-motorimagery_channels.tsv",
                 "probe_mat": True},
    "sfreq": {"XEnvGraz": 1000.0, "XEnvHybridGraz": 1000.0, "Ma2022": 250.0},
    # imagery interval after t0 (plan 12, item 2): ds007221 0-4 s; Ma2022 the 1000 stored samples
    "interval": {"XEnvGraz": [0.0, 4.0], "XEnvHybridGraz": [0.0, 4.0], "Ma2022": [0.0, 4.0 - 1.0 / 250.0]},
    "edge_boundaries": {"XEnvGraz": False, "XEnvHybridGraz": False, "Ma2022": True},
    "classes": {"left_hand": 0, "right_hand": 1},
    # Data preparation (plan 3.2 and 12, item 1)
    "prep": {"l_freq": 1.0, "h_freq": 40.0, "method": "iir", "target_sfreq": 160.0, "window": [0.5, 4.0], "unit_factor": 1e6},
    # Rules (plan 3.4)
    "rules": {"min_subjects": 10, "min_trials": 60, "min_grid_channels": 11, "core_channels": ["C3", "Cz", "C4"],
              "attempts_per_run": 2, "failed_runs_to_exclude": 2, "max_subject_attempts": 4,
              "count_tolerance": 0.10, "max_count_deviations": 0.10, "max_missing_fraction": 0.10,
              "min_onset_gap_s": 4.0},
    "count_ranges": {"Ma2022": [67, 110]},
    "equivalence": {"dataset": "BNCI2014_001", "subject": 1, "max_abs_diff_sd": 0.001},
    "mat_crosscheck": {"max_diff_sd_fraction": 0.01, "samples": 1000},
    "erd": {"bands": {"mu": [8.0, 13.0], "beta": [13.0, 30.0]}, "channels": ["C3", "C4"], "tmin": -2.0, "tmax": 6.0,
            "baseline": [-1.0, 0.0], "bin_s": 0.25},
    # Trial order (plan 3.5)
    "order_o1": {"XEnvGraz": True, "XEnvHybridGraz": True, "Ma2022": True},
    "order_o2_min_median_z": -3.0,
    # System and evaluation (plan section 2)
    "models": ["FBCSP", "TS-LDA", "EEGNet-DANN", "TSMNet"],
    "system": {"name": "Ensemble FBCSP+TSMNet+DANN", "members": ["FBCSP", "TSMNet", "EEGNet-DANN"]},
    "comparator": {"name": "Ensemble FBCSP+TS+DANN", "members": ["FBCSP", "TS-LDA", "EEGNet-DANN"]},
    "arms": ["ZS_Static", "ZS_CTTEA", "FT_New"],
    "new_labels": {"ZS_Static": 0, "ZS_CTTEA": 0, "FT_New": 20},
    "replicates": _replicates(),
    "frozen_files": {"unit46.py": "d720f57f75"},
    # Tests (plan section 5): D = 100 x (BAcc minuend - BAcc subtrahend) of the system; mean of dataset means of D + shift;
    # one-sided sign-flip test (stats.signflip_test), fixed sequence H1 -> H2
    "tests": {
        "H1": {"minuend": "ZS_CTTEA", "subtrahend": "FT_New", "shift_pp": 0.5, "seed": 4701,
               "kind": "non-inferiority, margin 0.5 pp"},
        "H2": {"minuend": "ZS_CTTEA", "subtrahend": "ZS_Static", "shift_pp": 0.0, "seed": 4702, "kind": "superiority"},
        "order": ["H1", "H2"], "alpha_one_sided": 0.025, "n_flips": 100000, "min_datasets": 2,
    },
    "harm_pp": 2.0,
    "round_decimals": 9,
    # development estimates (plan section 1: v4.6 session 1, pool c, K 6, N 89; mean of dataset means)
    "development": {"H1": {"dataset_weighted": 0.74, "ci": [0.31, 1.17]},
                    "H2": {"dataset_weighted": 1.04, "ci": [0.55, 1.53]},
                    "H1_session2": {"dataset_weighted": 0.47, "ci": [-0.02, 0.96]}},
    # TSMNet diagnostic used by the completeness gate (plan section 4)
    "min_eig_ratio": 0.9,
    "reeig_eps": 1e-4,
    # Secondary family (plan section 7; a later release)
    "secondary": {"Yang2025": 2, "Kumar2024": 3, "Zhou2020": 3, "Farabbi2020": 3},
}

# Frozen with docs/CONFIRMATORY_PLAN_V47.md on 2026-11-20 (checked at the start of every v4.7 build and analysis)
FROZEN_SETTINGS_HASH = "cb9eee5b43e5"
FROZEN_PLAN_HASH = "b471eb0dbea4"


def settings_hash():
    return hashlib.sha256(json.dumps(V47, sort_keys=True).encode()).hexdigest()[:12]


def plan_path():
    return os.path.join(PROJECT_ROOT, "docs", "CONFIRMATORY_PLAN_V47.md")


def plan_hash():
    p = plan_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def replicate(r):
    """The r-th replicate (0-based), as run_frozen_evaluation takes it (None = the default partition and fold seeds)."""
    return V47["replicates"][r]


def n_replicates(smoke=False):
    return 2 if smoke else len(V47["replicates"])


def frozen_rows():
    """[(name, expected, actual)] of v4.7: plan, settings and unit46.py as released in 4.6.0."""
    import config
    rows = [("CONFIG V47 (code/v47_settings.py)", FROZEN_SETTINGS_HASH, settings_hash()),
            ("docs/CONFIRMATORY_PLAN_V47.md", FROZEN_PLAN_HASH, plan_hash())]
    have = config.code_file_hashes(list(V47["frozen_files"]))
    for f, h in sorted(V47["frozen_files"].items()):
        rows.append((f"{f} (v4.6 unit, session-1 path; release 4.6.0)", h, have.get(f, "missing")))
    return rows


def frozen_check():
    """Plan section 2: every row of the v4.6 frozen check (torch-free) plus this plan, these settings and unit46.py.
    Returns (all equal, [(name, expected, actual)])."""
    import v46_settings as v6
    _, rows = v6.frozen_check()
    rows = list(rows) + frozen_rows()
    return all(a == b for _, a, b in rows), rows
