"""
ProjectEEG v4.5 - settings of the cross-session development study (docs/DEV_PLAN_V45.md).

They live here, not in config.py, on purpose: config.py and data_io.py are part of the key of every finished evaluation
unit, and they stay byte-identical to release 4.4.0 so that the frozen system and its hashes are exactly the ones of
v4.3.1 and v4.4. The settings have their own hash (settings_hash), recorded with every run.
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

V45 = {
    # session 2 of three development datasets already used (session 1 is the checkpoint of v4.1-v4.4)
    "datasets": ["Lee2019_MI", "BNCI2014_001", "Stieger2021"],
    "session_index": 1,                      # 0 = session 1 (existing checkpoints), 1 = session 2 (built here)
    "min_trials_session2": 60,               # left/right trials, as the session-1 rule of v4.2/v4.4
    "trial_count_tolerance": 0.10,           # per subject, against the dataset's modal session-2 count
    "max_count_deviations": 0.10,            # share of subjects that may deviate before the build stops
    "env_check": {"subjects": [1, 2], "max_abs_diff_sd": 0.001},
    # evaluation
    "models": ["FBCSP", "TS-LDA", "EEGNet-DANN"],
    "ensemble": "Ensemble FBCSP+TS+DANN",    # equal-weight mean of the three probabilities (no per-subject weights)
    "arms": ["ZS_Static", "ZS_CTTEA", "FT_New", "Carry", "Carry_CTTEA", "Carry_FT_New"],
    "benchmark_arms": ["ZS_Static", "ZS_CTTEA", "FT_New"],      # the same arms on session 1, for the loss and the label value
    "replicates": "CONFIG['V43']['replicates']",                   # the three partitions of v4.3
    # statistics (development: unadjusted 95% intervals, no test and no alpha)
    "level": 0.95,
    "n_boot": 10000,
    "boot_seed": 4501,
    "ni_margin_pp": 0.5,
    "harm_pp": 2.0,
    "primary_models": ["Ensemble FBCSP+TS+DANN", "EEGNet-DANN", "TS-LDA"],
    "label_budget_new": {"ZS_Static": 0, "ZS_CTTEA": 0, "FT_New": 20, "Carry": 0, "Carry_CTTEA": 0, "Carry_FT_New": 20},
}


# Frozen with docs/DEV_PLAN_V45.md before the first session-2 download (checked at the start of every run and in tests/test_frozen.py)
FROZEN_SETTINGS_HASH = "5d0f96f47ce0"
FROZEN_PLAN_HASH = "36e8cd48db94"


# Amendment 1 (declared deviation, approved by the user on 2026-11-14; docs/DEV_PLAN_V45_AMENDMENT_1.md): rule S3 for a
# dataset whose session-1 checkpoint fails the modal-count test (Stieger2021). It is kept outside V45 so that the frozen
# settings hash above stays the one of the plan; the amendment file and these values have their own hashes.
AMENDMENT_1 = {
    "s3_session1_reference": "checkpoint",   # the modal-count test is first applied to the session-1 checkpoint
    "s3_median_tolerance": 0.10,             # if it fails there: median session-2 count within 10% of the median session-1 count
}
FROZEN_AMENDMENT_1_HASH = "c3efaea074e8"
FROZEN_AMENDMENT_1_SETTINGS_HASH = "0b9ea4e1250f"


def settings_hash():
    return hashlib.sha256(json.dumps(V45, sort_keys=True).encode()).hexdigest()[:12]


def amendment_1_settings_hash():
    return hashlib.sha256(json.dumps(AMENDMENT_1, sort_keys=True).encode()).hexdigest()[:12]


def amendment_1_path():
    return os.path.join(PROJECT_ROOT, "docs", "DEV_PLAN_V45_AMENDMENT_1.md")


def amendment_1_hash():
    p = amendment_1_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def amendments():
    """{'1': {'file', 'hash', 'settings_hash'}} - written into the manifest, the lock and the report."""
    return {"1": {"file": "docs/DEV_PLAN_V45_AMENDMENT_1.md", "hash": amendment_1_hash(),
                  "settings_hash": amendment_1_settings_hash(), "approved": "2026-11-14",
                  "subject": "rule S3 for datasets with variable trial counts"}}


def plan_path():
    return os.path.join(PROJECT_ROOT, "docs", "DEV_PLAN_V45.md")


def plan_hash():
    p = plan_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]
