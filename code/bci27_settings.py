"""
ProjectEEG release 4.9.0 - settings of the leakage and unit-error study for the BCI Meeting 2027 abstract
(docs/LEAKAGE_PLAN_BCI27.md). Frozen with the plan before any result of the study is computed. Like v48_settings.py this
module imports neither torch nor MNE.
"""
import os
import json
import hashlib

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

BCI27 = {
    "version": "4.9.0",
    "plan_file": "docs/LEAKAGE_PLAN_BCI27.md",
    # plan 3: injection pool, in this order (dataset position = index in this list)
    "pool": ["Dreyer2023", "Lee2019_MI", "Stieger2021", "Forenzo2023"],
    "excluded": {"Dreyer2023": [13, 14, 41], "Forenzo2023": [10], "Stieger2021": [33], "Lee2019_MI": []},
    "n": {"Dreyer2023": 84, "Lee2019_MI": 54, "Stieger2021": 59, "Forenzo2023": 24},
    # the session-1 checkpoints of the v4.8 inventory (data/v48/v48_import.json of the v4.8 folder, read 14.12.2026)
    "checkpoints": {
        "Dreyer2023": {"file": "data/checkpoints/checkpoint_v3_4_Dreyer2023_sensorimotor_21_6f3f7ab06c.npz",
                       "sha256": "ad96cdfe0f4392792816d5cdb5c81a71af3f1ee21e05026e371967dc8ec0de48"},
        "Lee2019_MI": {"file": "data/checkpoints/checkpoint_v3_4_Lee2019_MI_sensorimotor_21_6fb6ab8ae7.npz",
                       "sha256": "cb57ace8efe958561d716590afb4f9f3c4c83acb42cf7f1d10adf81c97943052"},
        "Stieger2021": {"file": "data/checkpoints/checkpoint_v3_4_Stieger2021_sensorimotor_21_1eef1a0b71.npz",
                        "sha256": "1cc13b88726f80aee25786f1b4ad216209ecd81b0cce9d72b2b77d9058a5b589"},
        "Forenzo2023": {"file": "data/checkpoints/checkpoint_v3_4_Forenzo2023_sensorimotor_21_a0f48f7039.npz",
                        "sha256": "71e71fc911e5993ecd7c6847836c281bf06e617541ce23dbf8ecdc3df52ce2b4"},
        "Liu2024": {"file": "data/checkpoints/checkpoint_v3_1_Liu2024_sensorimotor_21_74c4d35cd0.npz",
                    "sha256": "6be626ed3903e0553f82ef0b5ae3a60b150a7f1f6c9475805f3906415d382203"},
    },
    # plan 3: the 4.7.1 files of XEnvHybridGraz (manifest of release 4.7.1)
    "v47": {"manifest": "data/v47_manifest.json", "manifest_hash": "ea63b24a9763", "dataset": "XEnvHybridGraz",
            "sessions": {"ses-01": 48, "ses-02": 48}},
    # plan 5
    "copy_id_offset": 900000,
    "c3_fraction": 0.25,
    "seed_l": 270000, "seed_c2": 271000, "extra_seed_steps": [100000, 200000], "seed_targets_per_dataset": 5,
    # plan 6
    "n_folds": 5, "replicates": 3,
    "seed_u_part": 272000, "seed_u_train": 273000, "seed_u1": 274000,
    "factors": {"U1": 1e6, "U2": 1e6, "U3": 1e3, "REV": 1e-6},
    "u_conditions": {"networks": ["C0", "U1", "U2"], "classical": ["C0", "U1", "U2", "U3", "REV"]},
    # plan 7
    "real": {
        "leak_sets": {
            "XEnvHybridGraz ses-01": {"source": "v47", "session": "ses-01", "pairs": [[60, 61]], "excluded": []},
            "Dreyer2023": {"source": "checkpoint", "dataset": "Dreyer2023", "pairs": [[13, 14]], "excluded": [41]},
            "Liu2024": {"source": "checkpoint", "dataset": "Liu2024", "pairs": [[4, 5], [11, 15], [47, 49]],
                        "excluded": []},
        },
        "unit_set": {"name": "XEnvHybridGraz ses-02", "source": "v47", "session": "ses-02",
                     "groups": {"x1e6": [37, 73], "microvolt": [74, 84]}},
        "n": {"XEnvHybridGraz ses-01": 48, "Dreyer2023": 86, "Liu2024": 50, "XEnvHybridGraz ses-02": 48},
        "seed_r_part": 275000, "seed_r_train": 276000, "seed_r_loso": 277000,
    },
    # plan 8
    "g1b_min_sd": 1e-3, "g2_flag_share": 0.9,
    "shares": {"XEnvHybridGraz ses-01": [2, 48], "Dreyer2023": [2, 87], "Liu2024": [6, 50],
               "XEnvHybridGraz ses-02": [11, 48]},
    # plan 9
    "fallback": {"effect_pp": 1.0, "collapse_pp": 2.0},
    # smoke test (plan 10): subjects per dataset are limited by config.apply_smoke_overrides (8); LOSO targets and folds
    "smoke": {"loso_targets": 2, "n_folds": 2, "replicates": 1, "seed_targets_per_dataset": 1},
    "folders": {"results": "results_bci2027", "results_smoke": "results_smoke/bci27", "cache": "cache_bci2027",
                "data": "bci27"},
}

MODELS = {"FBCSP": "FBCSP", "TS-LDA": "TS-LDA", "EEGNet": "EEGNet-noDANN", "TSMNet": "TSMNet"}

# Frozen with code release 4.9.0 (2026-12-14): the plan approved by the user on 2026-12-14 and these settings
FROZEN_PLAN_HASH = "c77712e92720"
FROZEN_BCI27_SETTINGS_HASH = "8b6e1aadb433"
# release-4.8.2 modules that this study calls and that no earlier frozen row covers (sha256 of the file, 10 hex, line
# endings normalised, as config.code_file_hashes)
FROZEN_FILES = {"build48.py": "b555a94e8e"}


def settings_hash():
    return hashlib.sha256(json.dumps(BCI27, sort_keys=True).encode()).hexdigest()[:12]


def plan_path():
    return os.path.join(PROJECT_ROOT, *BCI27["plan_file"].split("/"))


def plan_hash():
    p = plan_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def frozen_rows():
    import config
    rows = [(BCI27["plan_file"], FROZEN_PLAN_HASH, plan_hash()),
            ("CONFIG BCI27 (code/bci27_settings.py)", FROZEN_BCI27_SETTINGS_HASH, settings_hash())]
    have = config.code_file_hashes(list(FROZEN_FILES))
    for f, h in sorted(FROZEN_FILES.items()):
        rows.append((f"{f} (as released in 4.8.2)", h, have.get(f, "missing")))
    return rows


def frozen_check():
    """Every row of the v4.8 frozen check plus frozen_rows(). Returns (all equal, [(name, expected, actual)])."""
    import v48_settings as v8
    _, rows = v8.frozen_check()
    rows = list(rows) + frozen_rows()
    return all(a == b for _, a, b in rows), rows
