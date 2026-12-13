"""
ProjectEEG v4.8 - settings of the read-only data inventory (release 4.8.0).

v4.8 is a descriptive re-analysis of the data the project used in v4.1-v4.7. Before its plan is written and frozen, this
inventory reads every file the project holds for those datasets and records what the data are: files and SHA-256, subjects,
trials, classes, channels, window, trial order, amplitude and unit per subject-session, flat channels, large trials,
covariance rank, exact copies and near copies (inside a dataset and across datasets). It computes no accuracy and trains
no model. Nothing here is a decision: the plan names its rules after reading the inventory.

The measures and thresholds that v4.7.2 (amendment 1) already defined are taken from v472_settings.V472 unchanged, so the
same subject-session is judged the same way in both. The v4.7 datasets are read from the v4.7.2 files (data/v472), not
from the 4.7.1 files. The candidate list below is declared before any file is read; files found that are not on it are
reported too. Like v472_settings.py this module imports neither torch nor MNE.

Release 4.8.1 adds CONFIG V48 below: the settings of the descriptive v4.8 analysis (docs/DESCRIPTIVE_PLAN_V48.md), frozen
with the plan before any v4.8 unit is computed. V48I (the inventory of release 4.8.0) is unchanged and keeps its hash.
"""
import os
import json
import hashlib

from v472_settings import V472
from v47_settings import V47

V48I = {
    "version": "4.8.0",
    "stage": "inventory",
    # session 1 of every dataset used in v4.1-v4.7 (status group = where it was first used; the plan may regroup)
    "candidates": {
        "Dreyer2023": "development v4.1-v4.3", "Weibo2014": "development v4.1-v4.3",
        "Brandl2020": "development v4.1-v4.3", "Forenzo2023": "development v4.1-v4.3",
        "Yang2025": "development v4.1-v4.3", "Lee2019_MI": "development v4.1-v4.3, v4.5",
        "Stieger2021": "development v4.1-v4.3, v4.5", "BNCI2014_001": "development v4.1-v4.3, v4.5",
        "Cho2017": "development v4.1-v4.3", "Liu2024": "development v4.1-v4.3",
        "PhysionetMI": "development v4.1-v4.3", "Shin2017A": "development v4.1-v4.3",
        "Kumar2024": "used in v4.4", "Batista2022": "used in v4.4", "Farabbi2020": "used in v4.4",
        "Leeuwis2021": "used in v4.4", "Pan2023": "used in v4.4", "Pan2025": "used in v4.4", "Wang2025": "used in v4.4",
        "Zhou2020": "used in v4.4", "Alawieh2025": "used in v4.4 (stress set)",
        "XEnvGraz": "confirmatory v4.7", "XEnvHybridGraz": "confirmatory v4.7", "Ma2022": "confirmatory v4.7",
    },
    # where each kind of file lives inside a project folder (read only; nothing is copied or written there)
    "sources": {
        "session1_dir": "data/checkpoints",
        "physionet_file": "checkpoint_v3_4_PhysionetMI_moabb_filteronly_sensorimotor_21.npz",
        "v44_manifest": "data/v44_manifest.json",
        "v45_manifest": "data/v45_manifest.json", "v45_dir": "data/session2",
        "v46_manifest": "data/v46_manifest.json", "v46_dir": "data/session2_v46",
        "v472_manifest": "data/v472_manifest.json",
        "v47_datasets": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"],
    },
    "sfreq": 160.0,
    "grid_channels": 21,
    # the v4.7 data rules (V47["rules"]), shown as reference columns only
    "v47_rules": {k: V47["rules"][k] for k in ("min_subjects", "min_trials", "min_grid_channels", "core_channels")},
    "o2_min_median_z": float(V47["order_o2_min_median_z"]),
    "calibration_trials": 20,
    # amplitude and unit (v4.7.2 R2: median trial SD per subject-session, microvolts; largest/smallest per dataset-session)
    "r2": dict(V472["r2"]),
    # flat channel (v4.7.2 R4: channel SD / median channel SD of the subject-session)
    "r4_min_ratio": float(V472["r4"]["min_ratio"]),
    # large trials: absolute (v4.7.2 list, microvolts) and relative to the subject-session's median trial peak
    "spike_uV": float(V472["spike_uV"]),
    "spike_peak_ratio": 10.0,
    # covariance of the subject-session (mean of trace-normalised trial covariances, float64): eigenvalues below
    # rank_tol x the largest count as missing rank (an average reference removes one dimension)
    "rank_tol": 1e-6,
    # near copies: trial-level correlation as v4.7.2 R3 (every trial as channels x samples, mean removed, unit norm;
    # r above r_min = a match; m >= duplicate_fraction x the shorter session's trials = 'duplicate', else 'partial')
    "near": {"r_min": float(V472["r3"]["r_min"]), "duplicate_fraction": float(V472["r3"]["duplicate_fraction"]),
             "block": 512},
    # across datasets: the same measure on a common grid (C3, Cz, C4; the first 2.5 s), every pair of trials from two
    # different datasets
    "cross": {"channels": ["C3", "Cz", "C4"], "samples": 400, "r_min": float(V472["r3"]["r_min"]), "block": 256},
    "folders": {"results": "results_v48", "results_smoke": "results_smoke/v48", "zip": "ProjectEEG_v4.8.0_inventory.zip"},
}


def settings_hash():
    return hashlib.sha256(json.dumps(V48I, sort_keys=True).encode()).hexdigest()[:12]


# =============================================================================================
# CONFIG V48: the descriptive v4.8 analysis (release 4.8.1; docs/DESCRIPTIVE_PLAN_V48.md)
# =============================================================================================
CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)

V48 = {
    "version": "4.8.1",
    "plan_file": "docs/DESCRIPTIVE_PLAN_V48.md",
    # plan 3.1: the files read by the 4.8.0 inventory (settings e22f0b2a3306) and that inventory's file table
    "inventory": {"settings_hash": "e22f0b2a3306", "files_table": "results_v48/tables/V48I_files.csv",
                  "files_table_sha256": "3bb8ee51d84d6ec5647c706069d02ebdbd112a4176d42fde92551a431ca5a826"},
    # source manifests (stored hash = recomputed hash = this value; the project's own hash functions)
    "manifests": {"v44": {"file": "data/v44_manifest.json", "hash": "62ba1f926e96"},
                  "v45": {"file": "data/v45_manifest.json", "hash": "e996a207cb41"},
                  "v46": {"file": "data/v46_manifest.json", "hash": "08d06e7e53cd"},
                  "v472": {"file": "data/v472_manifest.json", "hash": "4b01f2cfa16e"}},
    # plan 5: the locked tables of the reproduction check and of the Part B comparison (SHA-256 of the files in the user's
    # v4.6, v4.7 and v4.5 folders, read 12.12.2026)
    "locked_tables": {
        "V46_arms": {"file": "results/tables/V46_arms.csv",
                     "sha256": "d2d7a92e9d70c55c59705f5ea3c37e4687f41cb485cd972468e8984d17c46a86"},
        "V472_arms": {"file": "results_v472/tables/V472_arms.csv",
                      "sha256": "8f703d224d412bc52acfa25e40213aa076e1b3a3ed3715a616a7cb18551c2a40"},
        # plan 5, last item: v4.5 Part B, compared where it holds the same quantity, reported only (no stop)
        "V45B_arms": {"file": "results/tables/V45B_arms.csv",
                      "sha256": "e36650772ff2778e9273695b2ef4bcf3b9de8746555acff030e3d7259b169e10"}},
    # the inventory's file kinds that are imported (plan 3.1; rows whose status is 'ok', i.e. not a copy)
    "import_kinds": ["session1", "session2 v45", "session2 v46", "v4.7.2"],
    # plan 1 and 3.4: groups of first use (Q2) and the analysis units
    "groups": {
        "development": ["Dreyer2023", "Weibo2014", "Brandl2020", "Forenzo2023", "Lee2019_MI", "Stieger2021"],
        "first tested in v4.4": ["Kumar2024", "Farabbi2020", "Leeuwis2021", "Pan2023", "Pan2025", "Wang2025", "Zhou2020"],
        "first tested in v4.7": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"],
    },
    "apart": {"Batista2022": "O2 (median runs z below -3)", "Alawieh2025": "stress set of the v4.4 plan (by design)"},
    "two_session": {"Lee2019_MI": "v45", "Stieger2021": "v45", "Kumar2024": "v46", "Farabbi2020": "v46",
                    "Pan2023": "v46", "Pan2025": "v46", "Wang2025": "v46", "Zhou2020": "v46"},
    "cold": ["Dreyer2023", "Weibo2014", "Brandl2020", "Forenzo2023", "Leeuwis2021", "Batista2022", "Alawieh2025"],
    "v47": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"],
    "q3_groups": {"development of the protocol": ["Lee2019_MI", "Stieger2021"],
                  "v4.6 data": ["Kumar2024", "Farabbi2020", "Pan2023", "Pan2025", "Wang2025", "Zhou2020"]},
    # plan 2 and 4
    "replicates": 3,
    "arms_s1": ["ZS_Static", "ZS_CTTEA", "FT_New"],
    "arms_s2": ["ZS_Static", "ZS_CTTEA", "FT_New", "Carry", "Carry_CTTEA", "Carry_FT_New"],
    "contrasts": {"D1": ["ZS_CTTEA", "FT_New"], "D2": ["ZS_CTTEA", "ZS_Static"], "D3": ["FT_New", "ZS_Static"],
                  "D1b": ["Carry_CTTEA", "FT_New"], "D2b": ["Carry_CTTEA", "ZS_Static"]},
    "q1_contrasts": ["D1", "D2", "D3"],
    "q3_contrasts": ["D1b", "D2b"],
    "harm_pp": 2.0,
    "round_decimals": 9,
    # plan 3.2: rules on stored data only, applied in this order
    "rules": {"min_trials": 60, "min_grid_channels": 11, "core_channels": ["C3", "Cz", "C4"], "min_subjects": 10,
              "o2_min_median_z": -3.0,
              "r2": {"min_median_sd": 0.1, "max_median_sd": 500.0, "max_ratio": 50.0},
              "r3_r_min": 0.99, "r4_min_ratio": 1e-4, "r5_rank_tol": 1e-6, "r6_r_min": 0.99, "r6_exact_r": 0.9999,
              "spike_uV": 5000.0, "block": 512},
    # plan 3.3: what the preflight must find (any other result stops the run before the lock)
    "expected": {
        "not_analysed": ["BNCI2014_001", "Cho2017", "Liu2024", "PhysionetMI", "Shin2017A", "Yang2025"],
        "apart_o2": ["Batista2022"],
        "excluded": [["Dreyer2023", "1", 13, "R3"], ["Dreyer2023", "1", 14, "R3"], ["Dreyer2023", "1", 41, "R5"],
                     ["Forenzo2023", "1", 10, "R2"], ["Stieger2021", "1", 33, "R6"]],
        "r6_flags": [["Dreyer2023", "1", 29]],
        "spike_trials": [["Dreyer2023", "1", 4, 15], ["Dreyer2023", "1", 4, 16], ["Dreyer2023", "1", 4, 24],
                         ["Dreyer2023", "1", 4, 99], ["Dreyer2023", "1", 4, 197], ["Dreyer2023", "1", 9, 63],
                         ["Leeuwis2021", "1", 3, 82], ["Leeuwis2021", "1", 10, 131], ["Wang2025", "1", 2, 120],
                         ["Wang2025", "2", 2, 140], ["Zhou2020", "2", 5, 106], ["Zhou2020", "2", 19, 20],
                         ["Zhou2020", "2", 19, 21], ["Zhou2020", "2", 19, 60], ["XEnvHybridGraz", "ses-01", 39, 40],
                         ["XEnvHybridGraz", "ses-01", 52, 78], ["Ma2022", "ses-01", 2, 0], ["Ma2022", "ses-02", 2, 78],
                         ["Ma2022", "ses-04", 12, 59]],
        # plan 3.5: spike trials inside a calibration block (first 10 trials of each class)
        "spike_in_calibration": [["Dreyer2023", "1", 4, 15], ["Dreyer2023", "1", 4, 16], ["Ma2022", "ses-01", 2, 0]],
        # evaluated subjects per dataset-session (plan 3.4; v4.7: the usable subject-sessions of v4.7.2)
        "n": {"Dreyer2023|1": 84, "Weibo2014|1": 10, "Brandl2020|1": 16, "Forenzo2023|1": 24,
              "Lee2019_MI|1": 54, "Lee2019_MI|2": 54, "Stieger2021|1": 59, "Stieger2021|2": 59,
              "Kumar2024|1": 18, "Kumar2024|2": 18, "Farabbi2020|1": 12, "Farabbi2020|2": 12, "Leeuwis2021|1": 55,
              "Pan2023|1": 14, "Pan2023|2": 14, "Pan2025|1": 10, "Pan2025|2": 10, "Wang2025|1": 15, "Wang2025|2": 15,
              "Zhou2020|1": 20, "Zhou2020|2": 20, "Batista2022|1": 20, "Alawieh2025|1": 27,
              "XEnvGraz|ses-01": 14, "XEnvGraz|ses-02": 14, "XEnvHybridGraz|ses-01": 46, "XEnvHybridGraz|ses-02": 48,
              "Ma2022|ses-01": 24, "Ma2022|ses-02": 20, "Ma2022|ses-03": 22, "Ma2022|ses-04": 20, "Ma2022|ses-05": 22},
        # Q1, v4.7 datasets: subjects whose first session is not ses-01 (analysis47._first_sessions on the v4.7.2
        # manifest 4b01f2cfa16e; checked 12.12.2026)
        "q1_later_sessions": [["Ma2022", 16, "ses-05"], ["XEnvHybridGraz", 60, "ses-02"], ["XEnvHybridGraz", 61, "ses-02"],
                              ["XEnvHybridGraz", 74, "ses-02"], ["XEnvHybridGraz", 75, "ses-02"],
                              ["XEnvHybridGraz", 76, "ses-02"], ["XEnvHybridGraz", 77, "ses-02"],
                              ["XEnvHybridGraz", 78, "ses-02"]],
        # plan 3.3: inherited from the v4.7.2 manifest (not re-detected): the subject-sessions excluded by amendment 1 R3
        "v472_r3_inherited": [["XEnvHybridGraz", 60, "ses-01"], ["XEnvHybridGraz", 61, "ses-01"], ["Ma2022", 8, "ses-05"],
                              ["Ma2022", 9, "ses-02"], ["Ma2022", 15, "ses-02"], ["Ma2022", 15, "ses-04"],
                              ["Ma2022", 15, "ses-05"], ["Ma2022", 16, "ses-01"], ["Ma2022", 16, "ses-02"],
                              ["Ma2022", 16, "ses-03"], ["Ma2022", 16, "ses-04"], ["Ma2022", 17, "ses-03"],
                              ["Ma2022", 17, "ses-04"], ["Ma2022", 18, "ses-04"], ["Ma2022", 18, "ses-05"],
                              ["Ma2022", 19, "ses-02"], ["Ma2022", 20, "ses-02"], ["Ma2022", 20, "ses-03"]],
        # Q1: subjects per dataset with their first session (plan 3.4)
        "q1_n": {"Dreyer2023": 84, "Weibo2014": 10, "Brandl2020": 16, "Forenzo2023": 24, "Lee2019_MI": 54,
                 "Stieger2021": 59, "Kumar2024": 18, "Farabbi2020": 12, "Leeuwis2021": 55, "Pan2023": 14, "Pan2025": 10,
                 "Wang2025": 15, "Zhou2020": 20, "XEnvGraz": 14, "XEnvHybridGraz": 48, "Ma2022": 25},
    },
    # plan 5: reproduction (row level, every model, arm, subject, session and replicate)
    "reproduction": {"tolerance": 1e-9, "v46_datasets": ["Kumar2024", "Farabbi2020", "Pan2023", "Pan2025", "Wang2025",
                                                        "Zhou2020"],
                     "stage_r": [["Pan2025", None, 1], ["XEnvGraz", "ses-01", 1]]},
    # plan 6: run health
    "g1_min_sd": 1e-6, "g1b_min_sd": 1e-3, "g2": {"eps": 1e-4, "rel_tol": 1e-6, "flag_share": 0.9},
    "completeness_min_eigenvalue": 0.9e-4,
    # plan 7, item 6
    "sensitivity": {"S7_drop": ["Ma2022"]},
    "folders": {"results": "results_v48", "results_smoke": "results_smoke/v48", "cache": "cache_v48", "data": "v48"},
}

# Frozen with code release 4.8.1 (2026-12-12): the plan approved by the user on 2026-12-11 and these settings
FROZEN_PLAN_HASH = "3a6e6665bafa"
FROZEN_V48_SETTINGS_HASH = "2ee95f23738d"
# modules of earlier releases that v4.8 calls; they must stay as released (sha256 of the file, 10 hex, line endings
# normalised, as config.code_file_hashes)
FROZEN_FILES = {"unit472.py": "42886511bc", "build472.py": "b23be9046c", "session2.py": "f578986ff3",
                "build46.py": "edb1a088e3", "analysis46.py": "513ca12c8a", "inventory48.py": "eccab00cbf"}


def v48_settings_hash():
    return hashlib.sha256(json.dumps(V48, sort_keys=True).encode()).hexdigest()[:12]


def plan_path():
    return os.path.join(PROJECT_ROOT, *V48["plan_file"].split("/"))


def plan_hash():
    p = plan_path()
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def frozen_rows():
    """[(name, expected, actual)] added by v4.8: the plan, CONFIG V48 and the earlier modules it calls."""
    import config
    rows = [(V48["plan_file"], FROZEN_PLAN_HASH, plan_hash()),
            ("CONFIG V48 (code/v48_settings.py)", FROZEN_V48_SETTINGS_HASH, v48_settings_hash())]
    have = config.code_file_hashes(list(FROZEN_FILES))
    for f, h in sorted(FROZEN_FILES.items()):
        rows.append((f"{f} (as released)", h, have.get(f, "missing")))
    return rows


def frozen_check():
    """Every row of the v4.7.2 frozen check plus frozen_rows(). Returns (all equal, [(name, expected, actual)])."""
    import v472_settings as v72
    _, rows = v72.frozen_check()
    rows = list(rows) + frozen_rows()
    return all(a == b for _, a, b in rows), rows


def analysed_datasets():
    return [d for g in V48["groups"].values() for d in g]


def unit_datasets():
    """Datasets with units: the analysis sets and the two reported apart."""
    return analysed_datasets() + list(V48["apart"])


def group_of(ds):
    for g, members in V48["groups"].items():
        if ds in members:
            return g
    return "reported apart" if ds in V48["apart"] else "not analysed"
