"""
ProjectEEG v4.5 Part B - settings of the two new model arms (docs/DEV_PLAN_V45.md section 9 and the addendum
docs/DEV_PLAN_V45_PART_B.md).

Kept outside config.py and v45_settings.py on purpose: config.py, data_io.py and the v4.5 settings are part of the key of
the locked Part A units and stay byte-identical. These settings have their own hash. The addendum records the hash of
the implementation files (implementation_hash below); this file records the hash of the addendum.
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

V45B = {
    "new_models": ["TSMNet", "EEG-SimpleConv"],
    # a new model is a candidate to replace one member of the three-model ensemble (plan section 9)
    "replaces": {"TSMNet": "TS-LDA", "EEG-SimpleConv": "EEGNet-DANN"},
    "descriptive_pairs": [["TSMNet", "EEGNet-DANN"]],          # printed, not a rule (addendum section 1)
    "variant_ensembles": {
        "Ensemble FBCSP+TSMNet+DANN": ["FBCSP", "TSMNet", "EEGNet-DANN"],
        "Ensemble FBCSP+TS+SimpleConv": ["FBCSP", "TS-LDA", "EEG-SimpleConv"],
    },
    # rule of plan section 9: absolute balanced accuracy of ZS and FT not worse than the replaced member by more than
    # the margin (lower bound of new - replaced >= -margin), subject level, in both sessions
    "rule_arms": ["ZS_Static", "FT_New"],
    "rule_sessions": [1, 2],
    "ni_margin_pp": 0.5,
    # TSMNet (Kobler et al. 2022, Table 4), with the adaptations stated in the addendum
    "tsmnet": {
        "n_temporal": 4,
        "temporal_kernel": 17,          # 25 samples at 250 Hz in the paper = 100 ms; 17 samples at 160 Hz = 106 ms
        "n_spatial": 40,
        "n_bimap": 20,
        "reeig_eps": 1e-4,
        "cov_ridge": 1e-4,               # added to the 40x40 covariance, times its mean eigenvalue
        "eig_floor": 1e-10,              # floor of the eigenvalues inside log / inverse square root
        "var_eps": 1e-5,
        "epochs": 20,
        "lr": 1e-3,
        "weight_decay": 1e-4,            # not on the BiMap matrix (orthogonal parametrisation)
        "domains_per_batch": 5,
        "trials_per_domain": 10,
        "min_trials_per_chunk": 4,
        "target_ratio": "CONFIG['TRAINING']['target_weight_ratio']",   # personalisation settings: the frozen defaults
        "blend_alpha": "CONFIG['TRAINING']['ft_blend_alpha']",
    },
    # EEG-SimpleConv (El Ouahidi et al. 2024), cross-subject variant; trained with the EEGNet-DANN recipe of the frozen
    # wrapper (only the network changes) and the adaptation settings of the EEGNet-DANN model of the same fold
    "simpleconv": {
        "input_pool": 2,                 # 160 Hz -> 80 Hz by average pooling (the paper resamples to 50-80 Hz)
        "width": 64,
        "kernel": 8,
        "n_blocks": 2,                   # 1 embedding + 2 x 2 convolutions; width x sqrt(2) and max-pool 2 per block
    },
}

# Frozen with the addendum (checked at the start of every real Part B run and in tests/test_partb_spd.py)
FROZEN_SETTINGS_HASH = "5cc011fa0923"
FROZEN_ADDENDUM_HASH = "56801611356f"
IMPLEMENTATION_FILES = ["partb_spd.py", "partb_models.py", "partb.py"]


def settings_hash():
    return hashlib.sha256(json.dumps(V45B, sort_keys=True).encode()).hexdigest()[:12]


def _norm_hash(path):
    if not os.path.exists(path):
        return "missing"
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def implementation_hash():
    """SHA-256 (12 hex) over the implementation files, line endings normalised; written into the addendum."""
    parts = {f: _norm_hash(os.path.join(CODE_DIR, f)) for f in IMPLEMENTATION_FILES}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]


def addendum_path():
    return os.path.join(PROJECT_ROOT, "docs", "DEV_PLAN_V45_PART_B.md")


def addendum_hash():
    h = _norm_hash(addendum_path())
    return h if h == "missing" else h[:12]


def addendum_implementation_hash():
    """The implementation hash the addendum states (line 'Implementation hash: <12 hex>')."""
    p = addendum_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip().lower().startswith("implementation hash:"):
                return line.split(":", 1)[1].strip().strip("`").strip()
    return "not stated"


def frozen_rows():
    """[(name, expected, actual)] of Part B, added to the Part A frozen check."""
    return [("CONFIG V45B (code/v45b_settings.py)", FROZEN_SETTINGS_HASH, settings_hash()),
            ("docs/DEV_PLAN_V45_PART_B.md", FROZEN_ADDENDUM_HASH, addendum_hash()),
            ("implementation (partb_spd.py, partb_models.py, partb.py), as the addendum states",
             addendum_implementation_hash(), implementation_hash())]
