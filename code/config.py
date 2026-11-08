"""
ProjectEEG v4.3 configuration.

Three kinds of settings live here:
  CONFIG   - everything that can change a result. get_config_hash() hashes ALL of its keys, and the
             hash is written into every output table.
  PATHS    - where data, caches and results live (machine-specific, never hashed).
  RUNTIME  - run-time switches that cannot change a result (caching, downloads, number of parallel
             workers, smoke mode flag).

The settings that determine the per-subject scores of the evaluation protocol (PIPELINE_KEYS) have their own hash,
get_pipeline_hash(). v4.2 and v4.3 check that it equals the v4.1 value (FROZEN_V41), so both use the v4.1 pipeline
unchanged. CONFIG["V43"] holds the v4.3 development-study settings (docs/DEVELOPMENT_PLAN.md); they have their own hash,
get_v43_settings_hash(), frozen with the plan.

Values marked [checkpoint] are part of the data-checkpoint file names (see data_io.checkpoint_hash).
Changing them makes the existing checkpoint_*.npz files unusable and would require re-building the
data from MOABB.
"""
import os

# Thread settings must be fixed before numpy / torch are imported anywhere.
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_var] = os.environ.get("PROJECTEEG_THREADS", "4")

import json
import random
import hashlib
import logging
import platform
import subprocess

import numpy as np

VERSION = "4.4"
CODE_RELEASE = "4.4.0"   # release of the code; not part of CONFIG
# v4.3.1 governance (not part of CONFIG, so no result-relevant hash changes). Decided by the user on 2026-10-29, after
# the v4.3.0 run and before the v4.3.1 run.
V431_GOVERNANCE = ("The completed v4.3.1 run governs decisions D1-D4. The v4.3.0 run as it was made (reference/v4.3.0) "
                   "lost 5 Dreyer2023 folds to a probability-range error; it is reported next to v4.3.1 and is not "
                   "used for the decisions.")
logger = logging.getLogger("ProjectEEG")

# =============================================================================================
# Channel grids and fixed lists
# =============================================================================================
PHYSIONET_ANOMALOUS_SUBJECTS = [
    88, 89, 92, 100, 104, 106,
    "PhysionetMI_S088", "PhysionetMI_S089", "PhysionetMI_S092",
    "PhysionetMI_S100", "PhysionetMI_S104", "PhysionetMI_S106",
]
SENSORIMOTOR_21_CHANNELS = [
    "FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6",
    "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
    "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6",
]
SENSORIMOTOR_1005_FALLBACK = ["FCC5h", "FCC3h", "FCC4h", "FCC6h", "CCP5h", "CCP3h", "CCP4h", "CCP6h"]
SENSORIMOTOR_1020_EXTENDED_FALLBACK = ["F3", "Fz", "F4", "P3", "Pz", "P4", "F1", "F2", "P1", "P2", "FT7", "FT8", "TP7", "TP8"]
PHYSIONET_64_CHANNELS = [
    "FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6",
    "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
    "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6",
    "Fp1", "Fpz", "Fp2", "AF7", "AF3", "AFz", "AF4", "AF8",
    "F7", "F5", "F3", "F1", "Fz", "F2", "F4", "F6", "F8",
    "FT7", "FT8", "T7", "T8", "T9", "T10", "TP7", "TP8",
    "P7", "P5", "P3", "P1", "Pz", "P2", "P4", "P6", "P8",
    "PO7", "PO3", "POz", "PO4", "PO8", "O1", "Oz", "O2", "Iz",
]
EXPECTED_SUBJECT_COUNTS = {
    "PhysionetMI": 109, "BNCI2014_001": 9, "Cho2017": 52, "Dreyer2023": 87, "Lee2019_MI": 54,
    "Liu2024": 50, "Shin2017A": 29,
    # held-out candidates (subject counts from the MOABB 1.7.2 metadata, v4.1 table A_heldout_candidates.csv)
    "Weibo2014": 10, "Stieger2021": 62, "Zhou2016": 4, "Schirrmeister2017": 14, "GrosseWentrup2009": 10,
    "Brandl2020": 16, "Chang2025": 28, "Forenzo2023": 25,
}

# =============================================================================================
# Plain labels used in every table, figure and report line
# =============================================================================================
M_FBCSP = "FBCSP"
M_TS = "TS-LDA"
M_DANN = "EEGNet-DANN"
M_ENS2 = "Ensemble FBCSP+DANN"
M_ENS3 = "Ensemble FBCSP+TS+DANN"
PRIMARY_MODELS = [M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3]   # the pre-specified 5-model family
# v4.3 (docs/DEVELOPMENT_PLAN.md, section 3)
M_MASTER = "Master ensemble"
M_SIMPLE = "EEGNet-DANN simplified"
M_FBCSP_GATED = "FBCSP gated"
M_TS_GATED = "TS-LDA gated"

SCEN_CORE5 = "Core-5"            # pre-specified primary set: all datasets except Liu2024 and Shin2017A
SCEN_ALL7 = "All-7"
SCEN_NO_LIU = "All-7 without Liu2024"
SCEN_NO_SHIN = "All-7 without Shin2017A"

CONFIG = {
    "VERSION": VERSION,
    "SEED": 42,                      # [checkpoint]
    "CPU_THREADS": 4,
    "CHANNEL_MODE": "sensorimotor_21",  # [checkpoint]

    "STAGES": {
        # C-1 repeated cross-validation: replicate 0 is the Stage B run itself (GroupKFold, fold seeds SEED + fold);
        # every further replicate re-draws the subject-to-fold partition and the training seeds.
        "repeated_cv": {
            "datasets": ["PhysionetMI", "Cho2017", "BNCI2014_001"],
            "replicates": [{"partition_seed": 101, "seed_base": 1042}, {"partition_seed": 202, "seed_base": 2042}],
        },
        "ablation_datasets": ["PhysionetMI", "Cho2017", "BNCI2014_001"],
        "extended_curve_datasets": ["Cho2017", "Dreyer2023"],
        "extended_calibration_budgets": [10, 20, 30, 40, 60, 80, 100, 120],
        "extended_fixed_eval_offset": 120,
        "run_physionet_preproc_control": True,
        "physionet_preproc_conditions": ["filter_only", "baseline_only", "ica_only", "autoreject_only", "legacy_full"],
    },

    "CROSS_DATASET": {
        "common_active_tmax": 3.0,
        "pairs": [
            ("PhysionetMI", "Cho2017"),
            ("Cho2017", "PhysionetMI"),
            ("Cho2017", "BNCI2014_001"),
            ("PhysionetMI", "BNCI2014_001"),
            ("Lee2019_MI", "Cho2017"),
            ("PhysionetMI+Cho2017", "BNCI2014_001"),
            ("PhysionetMI+Cho2017", "Lee2019_MI"),
        ],
        # Regime B = the two pairs on which the source-trained deep head failed in v3.5 (fixed before this run)
        "regime_b_pairs": ["PhysionetMI -> Cho2017", "Cho2017 -> PhysionetMI"],
    },

    "DATASETS": {
        "PhysionetMI": {"enabled": True, "moabb_class": "PhysionetMI", "group": "Core-5", "active_tmin": 0.5, "active_tmax": 4.0,
                        "max_sessions": 1, "runs": [4, 8, 12]},
        "BNCI2014_001": {"enabled": True, "moabb_class": "BNCI2014_001", "group": "Core-5", "active_tmin": 0.5, "active_tmax": 4.0, "max_sessions": 1},
        "Cho2017": {"enabled": True, "moabb_class": "Cho2017", "group": "Core-5", "active_tmin": 0.5, "active_tmax": 3.0, "max_sessions": 1},
        "Dreyer2023": {"enabled": True, "moabb_class": "Dreyer2023", "group": "Core-5", "active_tmin": 0.5, "active_tmax": 4.0, "max_sessions": 1},
        "Lee2019_MI": {"enabled": True, "moabb_class": "Lee2019_MI", "group": "Core-5", "active_tmin": 0.5, "active_tmax": 4.0, "max_sessions": 1},
        "Liu2024": {"enabled": True, "moabb_class": "Liu2024", "group": "Extension", "active_tmin": 0.5, "active_tmax": 2.5, "max_sessions": 1,
                    "min_sensorimotor_channels": 14},
        "Shin2017A": {"enabled": True, "moabb_class": "Shin2017A", "group": "Extension", "active_tmin": 0.5, "active_tmax": 4.0, "max_sessions": 3},
        # Held-out candidates (never used by this project; docs/CONFIRMATORY_PLAN.md). Same preprocessing as the
        # development datasets; first session only; window 0.5 s after the start of the MOABB imagery interval to
        # 4.0 s or its end. Only Stieger2021 needs settings: its first session only (the other 6-10 sessions are not
        # downloaded) and the MOABB default interval [0, 3] s.
        **{name: {"enabled": False, "moabb_class": name, "group": "Held-out", "active_tmin": 0.5, "active_tmax": 4.0,
                  "max_sessions": 1}
           for name in ("Weibo2014", "Ma2022", "Zhou2016", "Schirrmeister2017", "GrosseWentrup2009", "Batista2022",
                        "Brandl2020", "Alawieh2025", "Chang2025", "Forenzo2023", "Farabbi2020")},
        "Stieger2021": {"enabled": False, "moabb_class": "Stieger2021", "group": "Held-out", "active_tmin": 0.5, "active_tmax": 3.0,
                        "max_sessions": 1, "init_kwargs": {"interval": [0, 3], "sessions": [1], "fix_bads": True}},
    },

    "DATA": {
        "runs": [4, 8, 12], "target_sfreq": 160.0,  # [checkpoint]
        "tmin": -1.0, "tmax": 4.0, "active_tmin": 0.5, "active_tmax": 4.0,
        "c3_index": 8, "c4_index": 12, "channel_mode": "sensorimotor_21",
    },
    "BANDS": {"mu": (8, 12), "beta": (13, 24), "gamma": (25, 40)},
    "RIEMANN_BAND": (8.0, 30.0),
    "FBCSP_BANDS": [(4.0, 8.0), (8.0, 12.0), (12.0, 16.0), (16.0, 20.0), (20.0, 24.0), (24.0, 30.0), (30.0, 40.0)],
    "TRAINING": {
        "n_splits": 5,
        "cnn_epochs": 10,
        "ft_epochs": 25,
        "lr": 1e-3,
        "ft_lr": 5e-4,
        "batch_size": 64,
        "l2_sp_weight": 0.30,
        "domain_loss_weight": 0.15,
        "proto_align_weight": 0.08,
        "label_smoothing": 0.05,
        "calibration_mode": "fixed_trials",
        "calibration_trials": 20,
        "calibration_ratio": 0.40,
        "max_calib_fraction": 0.45,
        "target_weight_ratio": 0.25,
        "ft_blend_alpha": 0.45,
        "recenter_tau": 4.0,
        "bias_t_threshold": 1.25,
        "eb_t_threshold_fbcsp": 1.85,
        "eb_t_threshold_dann": 1.50,
        "eb_t_threshold_riemann": 1.85,
        "dann_nn_fusion_weight": 0.55,
        "fbcsp_n_components": 4,
        "fbcsp_k": 20,
        "riemann_k": 110,
        "lda_shrinkage": 0.08,
        "bootstrap_resamples": 10000,
        "device": "cpu",
    },
    "ENSEMBLE_WEIGHTS": {"dual_fbcsp": 0.44, "dual_dann": 0.56, "tri_fbcsp": 0.28, "tri_dann": 0.50, "tri_riemann": 0.22},
    "TUNING_GRID": {
        "inner_val_subjects": 15,
        # Seed offset of the inner EEGNet model (trained on the inner-training subjects only, used to tune the
        # adaptation settings and ensemble weights on the inner-validation subjects).
        "inner_seed_offset": 7919,
        "fbcsp_k_grid": [16, 20, 24],
        "riemann_k_grid": [80, 110, 140],
        "lda_shrinkage_grid": [0.05, 0.08, 0.12],
        "target_weight_ratios": [0.18, 0.25, 0.32],
        "ft_blend_alphas": [0.35, 0.45, 0.55],
        "dann_target_ratios": [0.18, 0.25, 0.32],
        "dann_blend_alphas": [0.35, 0.45, 0.55],
    },
    # Component switches. Ablation stages flip some of them temporarily; the values below are the reference system.
    "ABLATION": {
        "use_ea": True,
        "use_car_before_ea": True,
        "use_dual_stream_spectral_ea": True,
        "use_adaptive_ea_shrinkage": False,
        "use_multiscale_cnn": True,
        "use_channel_attention": True,
        "use_class_conditional_proto_loss": True,
        "use_balanced_chrono_split": True,
        "use_l2_sp_ft": True,
        "use_dann_lda_head_fusion": True,
        "use_multiband_riemann": True,
        "use_itsa_norm_rescaling": True,
        "use_band_balanced_ts_select": False,
        "use_symmetric_csp": True,
        "use_relative_band_csp": False,
        "use_empirical_bayes_lda": True,
        "use_loo_confidence_gated_ft": True,
        "use_bias_t_gated_recentering": False,
        "use_recentered_prior_blending": True,
        "use_nested_hyperparam_tuning": True,
        "use_inner_cv_ensemble_weights": True,
        "use_fair_fixed_fold_ensemble_weights": True,
        "use_reliability_modulated_ensemble": False,
        "use_cross_fold_full_donor_pool": True,
        "use_analytical_adaptive_lda": True,
        "use_feature_recentering": True,
    },
    # Statistics. Primary analysis (fixed): DerSimonian-Laird + modified HKSJ per model and scenario,
    # Holm across the 5 models of a scenario; Core-5 is the primary scenario, All-7 is co-reported.
    "STATS": {
        "alpha": 0.05,
        # Smallest effect size of interest (pp) for the secondary interpretation of the B-1 CIs (same 2 pp as the
        # B-2 loss threshold). It does not change the primary decision rule (Holm-adjusted HKSJ p < alpha).
        "sesoi_pp": 2.0,
        "stage_bootstrap_resamples": 5000,
        "lme": {"heteroscedastic": True, "two_level_bootstrap_n": 2000, "seed": 42},
        "null_calibration": {"scenarios": ["Core-5", "All-7"], "models": ["FBCSP", "TS-LDA"],
                             "n_sim": 1000, "n_boot": 200, "seed": 2026},
        "multiplicity": {"scenarios": ["Core-5", "All-7"],
                         "primary_family": ["FBCSP", "TS-LDA", "EEGNet-DANN"],
                         "secondary_family": ["Ensemble FBCSP+DANN", "Ensemble FBCSP+TS+DANN"],
                         "n_sim": 20000, "seed": 4242},
        "moderators": {"scenario": "All-7", "min_subjects": 8},
    },
    # Exploratory variants: computed on the same folds/splits as the primary models, reported in
    # separate tables, never part of the primary family.
    "EXPLORATORY": {
        "rho_gate": {"rho_threshold": 2.0, "kappa": 12.0, "shrinkage": 0.1, "delta_loo_floor": -0.05},
        "loo_tie_rule": "prefer_full",
        "brier_tau": 0.10,
        "brier_invalid_threshold": 0.25,
        "head_gate_cos_threshold": 0.10,
        "head_gate_zs_bacc_floor": 0.52,
    },
    # v4.2 held-out study: eligibility rules (ANALYSIS_PLAN section 6, operationalised in CONFIRMATORY_PLAN section 3)
    "HELDOUT": {
        "min_trials_per_subject": 60,     # left/right trials in the first session (20 calibration + >= 40 evaluation)
        "min_subjects": 10,               # subjects that meet the trial rule
        "min_grid_channels": 12,          # of the 21 sensorimotor grid channels
        "probe_screen": True,             # stop a candidate early if its first subject has < min_trials trials
        # Rule 1 'motor imagery': datasets whose trials are executed movements although MOABB files them as imagery
        "not_imagery": {"Schirrmeister2017": "the trials are executed movements (finger tapping, toe clenching; "
                                             "Schirrmeister et al., 2017, Hum Brain Mapp 38:5391)"},
        # Also consider every other MOABB dataset found by moabb.datasets.utils.dataset_search (imagery, left and right
        # hand, >= min_subjects) that is not a development dataset, a subset or an alias of one
        "search_moabb": True,
        # Cross-validation replicates per held-out dataset; replicate 1 = the Stage B partition and fold seeds, 2 and 3 =
        # the two C-1 partitions of v4.1. The confirmatory outcome of a subject is its Delta averaged over the replicates.
        "replicates": [None, {"partition_seed": 101, "seed_base": 1042}, {"partition_seed": 202, "seed_base": 2042}],
    },
    # v4.2 confirmatory analysis (docs/CONFIRMATORY_PLAN.md section 4)
    "CONFIRMATORY": {
        "hypothesis_order": ["FBCSP", "Ensemble FBCSP+DANN", "TS-LDA", "Ensemble FBCSP+TS+DANN", "EEGNet-DANN"],
        "alpha_one_sided": 0.025,
        "weights": "dataset",
        "n_flips": 100000,
        "flip_seed": 4202,
        "sesoi_pp": 2.0,
    },
    # v4.3 development study (docs/DEVELOPMENT_PLAN.md). Read only by the v4.3 modules (dev_*.py, online_alignment.py,
    # ensemble.py, order_audit.py); models.py / evaluation.py never read it, so the v4.1 pipeline is unchanged.
    "V43": {
        # Pools (plan 2.2). Forenzo2023 joins pool a or b by the event audit (plan 2.3), written to data/v43_pools.json.
        "pool_a": ["Cho2017", "Dreyer2023", "Lee2019_MI", "Weibo2014", "Stieger2021", "Brandl2020", "Yang2025"],
        "pool_b": ["Liu2024", "PhysionetMI", "Shin2017A", "BNCI2014_001"],
        "audited": {"Forenzo2023": "forenzo_event_audit"},
        "former_heldout": ["Weibo2014", "Stieger2021", "Brandl2020", "Forenzo2023", "Yang2025"],
        # Replicates (plan 3): replicate 1 = Stage B partition and fold seeds; 2 and 3 = the v4.1 C-1 partitions
        "replicates": [None, {"partition_seed": 101, "seed_base": 1042}, {"partition_seed": 202, "seed_base": 2042}],
        "replicates_pool_b": 1,
        # Trial-order audit (plan 2.4). O1: does the MOABB 1.7.2 loader (or the file format) reorder the first session?
        "order_o1": {"Cho2017": False, "Brandl2020": False, "Dreyer2023": True, "Lee2019_MI": True, "Weibo2014": True,
                     "Stieger2021": True, "Yang2025": True, "Forenzo2023": True, "PhysionetMI": True,
                     "BNCI2014_001": True, "Liu2024": True, "Shin2017A": True},
        "order_o2_min_median_z": -3.0,
        # Forenzo2023 event audit (plan 2.3)
        "forenzo_audit": {"subject": 1, "task": "MI", "axis": "LR", "min_gap_s": 4.0, "min_fraction": 0.95,
                          "codes": [1, 2]},
        # Protocol C (plan 3.2)
        "protocol_c": {"min_eval_trials": 20, "min_per_class": 5},
        # Master ensemble (plan 3.3)
        "master": {"grid_step": 0.1, "lambda_grid": [0.0, 0.25, 0.5, 1.0], "brier_tau": 0.10,
                   "brier_invalid_threshold": 0.25, "logloss_weight": 0.05},
        # EEGNet-DANN simplified (plan 3.4): CONFIG['ABLATION'] switches during its training
        "simplified_overrides": {"use_multiscale_cnn": False, "use_channel_attention": False,
                                 "use_class_conditional_proto_loss": False},
        "simplified_scope": {"pool": "a", "replicates": [1]},
        # Safety gate (plan 3.5)
        "gate": {"models": ["FBCSP", "TS-LDA"], "threshold": 0.0},
        # Calibration budget (plan 3.6)
        "budget": {"models": ["FBCSP", "TS-LDA"], "budgets": [10, 20, 40], "eval_after_per_class": 20,
                   "min_eval_per_class": 10, "min_eval_total": 40, "pool": "a", "replicates": [1]},
        # Analyses and decisions (plan 4, 5)
        "stats": {"n_flips": 100000, "flip_seed": 4303, "loss_threshold_pp": 2.0, "ni_margin_pp": 0.5,
                  "level": 0.95},
        # D4 rule 3: the systems among which the v4.4 primary model is chosen
        "d4_candidates": ["FBCSP", "TS-LDA", "EEGNet-DANN", "Ensemble FBCSP+DANN", "Ensemble FBCSP+TS+DANN",
                          "Master ensemble"],
    },
    # v4.4 confirmatory study on pool c (docs/CONFIRMATORY_PLAN_V44.md). Read only by poolc.py, confirm44.py and
    # report44.py; the evaluation of a pool c dataset is dev_evaluation.dev_unit, which reads CONFIG["V43"] as frozen.
    "V44": {
        # Data environment (plan 3.1): MOABB pinned to this commit of its develop branch (version string 1.8.0)
        "moabb_commit": "bed9f0fa1b9c4d3f71c7f2ddb22e4e44383211b5",
        "moabb_version": "1.8.0",
        "mne_min": "1.13", "mne_below": "1.14",
        "download_provider": "auto",
        # Data-environment check (plan 3.2)
        "env_check": {"datasets": {"Weibo2014": [1, 2], "Brandl2020": [1, 2]}, "max_abs_diff_sd": 0.001},
        # Candidates (plan 3.3)
        "used": ["Cho2017", "Dreyer2023", "Lee2019_MI", "Liu2024", "PhysionetMI", "Shin2017A", "BNCI2014_001",
                 "Weibo2014", "Stieger2021", "Brandl2020", "Yang2025", "Forenzo2023"],
        "primary": ["Kumar2024", "Ma2022", "Batista2022", "Farabbi2020", "Leeuwis2021", "Pan2023", "Pan2025",
                    "Wang2025", "Zhou2020"],
        "stress": ["Alawieh2025"],
        "declared_exclusions": {
            "Vagaja2023": "40 left/right trials (one run)",
            "MIMED2024": "14-channel headset: 2 grid channels, no C3/Cz/C4",
            "Kodera2023": "9 channels",
            "Shin2022": "channels unnamed (EEG1-EEG16); BCI2000 reader not in MOABB's dependencies",
            "GrosseWentrup2009": "channels numbered 1-128 (0 grid channels, as in v4.2)",
            "Jia2019": "stroke patients; channels unnamed (Ch1-Ch63); left and right trials stored as separate blocks",
            "Wairagkar2018": "3 grid channels (v4.2 probe)",
            "Chang2025": "20 left/right trials per session",
            "GuttmannFlury2025_MI": "40 trials per session",
            "GuttmannFlury2025_ME": "executed movements",
            "HefmiIch2025": "30 trials per session; 20 of 37 participants are patients",
            "Schirrmeister2017": "executed movements",
            "BNCI2022_001": "joystick-controlled drone flight, not discrete cued imagery",
            "Wang2026": "the loader drops trials shorter than 5 s (trial selection related to performance); trial count "
                        "not documented; 0 trials in v4.2",
            "Forenzo2024": "removed from MOABB (continuous pursuit)",
        },
        # Rules (plan 3.4)
        "rules": {"min_subjects": 10, "min_trials": 60, "min_grid_channels": 11, "core_channels": ["C3", "Cz", "C4"],
                  "attempts_per_run": 2, "failed_runs_to_exclude": 2},
        "count_ranges": {"Kumar2024": [72, 88], "Ma2022": [67, 110], "Farabbi2020": [144, 176],
                         "Leeuwis2021": [144, 176], "Pan2023": [108, 132], "Pan2025": [135, 225],
                         "Wang2025": [180, 220], "Zhou2020": [90, 150], "Alawieh2025": [54, 88]},
        "duration": {"window_end_s": 4.0, "vary_range_s": 0.5, "min_measured_fraction": 0.5,
                     "min_long_fraction": 0.8, "end_codes": [897, 898],
                     "end_texts": ["trial_end", "trialend", "end_of_trial"]},
        # Build (plan 3.5): datasets whose raw files serve every subject are deleted after the last subject
        "archive": ["Kumar2024"],
        "gb_per_subject": {"Kumar2024": 0.0, "Ma2022": 0.15, "Batista2022": 0.2, "Farabbi2020": 0.25,
                           "Leeuwis2021": 0.15, "Pan2023": 0.15, "Pan2025": 0.2, "Wang2025": 0.6, "Zhou2020": 1.3,
                           "Alawieh2025": 0.4, "Weibo2014": 0.4, "Brandl2020": 0.7},
        "archive_gb": {"Kumar2024": 12.0},
        # Trial order (plan 3.6): O1 loader review (static), O2 runs test
        "order_o1": {"Kumar2024": True, "Ma2022": True, "Batista2022": True, "Farabbi2020": True, "Leeuwis2021": True,
                     "Pan2023": True, "Pan2025": True, "Wang2025": True, "Zhou2020": True, "Alawieh2025": True},
        "order_o2_min_median_z": -3.0,
        # Evaluation (plan 2): replicates of CONFIG["V43"]["replicates"]
        "replicates_primary": 3, "replicates_stress": 1,
        # Tests (plan 5)
        "tests": {"h1_model": "EEGNet-DANN", "h2_model": "Master ensemble", "alpha_one_sided": 0.025,
                  "n_flips": 100000, "seed_h1": 4404, "seed_h2": 4405, "min_datasets": 2, "sesoi_pp": 2.0},
    },
}
CONFIG["ACTIVE_DATASETS"] = [k for k, v in CONFIG["DATASETS"].items() if v.get("enabled", False)]
# MOABB motor-imagery datasets never used by this project. 'python code/main.py --check-heldout' reports which of them
# the installed MOABB provides (no download). Not part of CONFIG: listing a candidate does not change any result.
HELDOUT_CANDIDATES = ["Weibo2014", "Ma2022", "Stieger2021", "Zhou2016", "Schirrmeister2017", "GrosseWentrup2009",
                      "Batista2022", "Brandl2020", "Alawieh2025", "Chang2025", "Forenzo2023", "Farabbi2020"]
CONFIG["HELDOUT_DATASETS"] = [k for k, v in CONFIG["DATASETS"].items() if v.get("group") == "Held-out"]

# Settings that determine the per-subject scores of the evaluation protocol (models.py / evaluation.py read only these
# sections). Their hash must equal the v4.1 value for the confirmatory run (checked at the start of the run).
PIPELINE_KEYS = ["SEED", "CPU_THREADS", "CHANNEL_MODE", "DATA", "BANDS", "RIEMANN_BAND", "FBCSP_BANDS", "TRAINING",
                 "ENSEMBLE_WEIGHTS", "TUNING_GRID", "ABLATION", "EXPLORATORY"]
FROZEN_V41 = {"pipeline_hash": "d0bfcb768391", "models.py": "4a0e30aa80", "evaluation.py": "caca4f2b24",
              "config_hash_v41": "b59397638526", "analysis_plan_hash": "e25771de750b"}
# Hash (SHA-256, 12 hex, CRLF normalised) of docs/CONFIRMATORY_PLAN.md as frozen on 2026-10-26; checked at the start of
# every v4.2 run (the run stops if the plan file differs).
CONFIRMATORY_PLAN_HASH = "b4f2516e0009"
CONFIRMATORY_SETTINGS_HASH = "d1755fa0c118"   # get_plan_settings_hash() of the frozen CONFIG['HELDOUT'] and ['CONFIRMATORY']
# v4.3: hash of docs/DEVELOPMENT_PLAN.md and of CONFIG['V43'] as frozen on 2026-10-29; checked at the start of every
# v4.3 run (the run stops if either differs).
DEVELOPMENT_PLAN_HASH = "c70cecbf5a04"
V43_SETTINGS_HASH = "0231d8cd75c6"
# v4.3.1: evaluation.py with the probability clip before log_loss (_clip_proba). frozen_pipeline_check() checks the
# file against this hash, and the file with the clip undone (evaluation_hash_without_v431_clip) against the v4.1 hash.
FROZEN_EVAL_V431 = "b62ffe4362"
# v4.4: hash of docs/CONFIRMATORY_PLAN_V44.md and of CONFIG['V44'] as frozen on 2026-10-30 (before any pool c download);
# checked at every start of the v4.4 build and analysis (the run stops if either differs).
CONFIRMATORY_PLAN_V44_HASH = "8d3c7986f04d"
V44_SETTINGS_HASH = "238077c4800b"
# v4.4 evaluates pool c with the v4.3.1 system: these files must equal v4.3.1 (plan section 2).
FROZEN_SYSTEM_V431 = {"ensemble.py": "4f573d21d4", "online_alignment.py": "5ab83f791a", "dev_evaluation.py": "571753563e"}

DATASET_CATALOG = {}
for _ds_k, _ds_v in CONFIG["DATASETS"].items():
    _copy_v = dict(_ds_v)
    _copy_v["subjects"] = list(range(1, EXPECTED_SUBJECT_COUNTS.get(_ds_k, 50) + 1))
    DATASET_CATALOG[_ds_k] = _copy_v

# =============================================================================================
# Paths (never hashed)
# =============================================================================================
CODE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CODE_DIR)
PATHS = {}


def set_paths(results_root=None, data_root=None, cache_root=None):
    data_root = os.path.abspath(data_root or os.path.join(PROJECT_ROOT, "data"))
    results_root = os.path.abspath(results_root or os.path.join(PROJECT_ROOT, "results"))
    cache_root = os.path.abspath(cache_root or os.path.join(data_root, "cache"))
    PATHS.update({
        "data": data_root,
        "checkpoints": os.path.join(data_root, "checkpoints"),
        "cache": cache_root,
        "cov_cache": os.path.join(cache_root, "covariances"),
        "model_cache": os.path.join(cache_root, "models"),
        "results": results_root,
        "tables": os.path.join(results_root, "tables"),
        "subject_tables": os.path.join(results_root, "tables", "subject_level"),
        "figures": os.path.join(results_root, "figures"),
        "reports": os.path.join(results_root, "reports"),
        "logs": os.path.join(results_root, "logs"),
        "markers": os.path.join(results_root, "logs", "stage_markers"),
        "unit_logs": os.path.join(results_root, "logs", "units"),
        # held-out build: per-subject files while a dataset is being built (deleted when its checkpoint is written)
        "heldout_staging": os.path.join(cache_root, "heldout_build"),
        "heldout_manifest": os.path.join(data_root, "heldout_manifest.json"),
        # v4.4 pool c: per-subject files while a dataset is being built, the manifest and the pools (H2 set)
        "v44_staging": os.path.join(cache_root, "poolc_build"),
        "v44_manifest": os.path.join(data_root, "v44_manifest.json"),
        "v44_pools": os.path.join(data_root, "v44_pools.json"),
    })
    return PATHS


def ensure_dirs():
    for key, path in PATHS.items():
        if key not in ("data", "cache", "heldout_staging", "heldout_manifest", "v42_manifest", "v43_pools",
                       "v44_staging", "v44_manifest", "v44_pools") \
                and not str(path).endswith(".json"):
            os.makedirs(path, exist_ok=True)


set_paths()

RUNTIME = {
    "model_cache": True,         # reuse trained EEGNet weights when inputs, seed state and code are identical
    "allow_download": False,     # never download/re-preprocess raw EEG unless asked (--allow-download)
    "extra_checkpoint_dirs": [p for p in os.environ.get("PROJECTEEG_EXTRA_DATA_DIRS", "").split(os.pathsep) if p],
    "smoke": False,
    "max_subjects_per_dataset": None,
    "workers": 1,               # parallel worker processes for the long stages (results do not depend on it)
    "in_worker": False,         # True inside a worker process
    "keep_raw": False,          # held-out build: keep the downloaded MOABB files (default: delete each subject's files
                                # once its epochs are saved)
}


def apply_smoke_overrides():
    """Small, fast configuration that still runs every code path (used by --smoke)."""
    RUNTIME["smoke"] = True
    RUNTIME["max_subjects_per_dataset"] = 8
    CONFIG["TRAINING"].update({"n_splits": 2, "cnn_epochs": 1, "ft_epochs": 2, "bootstrap_resamples": 500})
    CONFIG["STAGES"].update({
        "repeated_cv": {"datasets": ["BNCI2014_001"], "replicates": [{"partition_seed": 101, "seed_base": 1042}]},
        "ablation_datasets": ["BNCI2014_001"],
        "extended_curve_datasets": ["Dreyer2023"],
        "extended_calibration_budgets": [10, 20],
    })
    CONFIG["CROSS_DATASET"]["pairs"] = [("PhysionetMI", "Cho2017"), ("Cho2017", "PhysionetMI"), ("PhysionetMI+Cho2017", "BNCI2014_001")]
    CONFIG["STATS"]["stage_bootstrap_resamples"] = 300
    CONFIG["STATS"]["lme"]["two_level_bootstrap_n"] = 200
    CONFIG["STATS"]["null_calibration"].update({"n_sim": 30, "n_boot": 20})
    CONFIG["STATS"]["multiplicity"]["n_sim"] = 2000
    # held-out machinery on stand-in data (MOABB FakeDataset + two development datasets); numbers are meaningless
    CONFIG["HELDOUT"].update({"min_trials_per_subject": 20, "min_subjects": 2,
                              "replicates": [None, {"partition_seed": 101, "seed_base": 1042}]})
    CONFIG["CONFIRMATORY"]["n_flips"] = 2000
    # v4.3 on 3 development datasets (8 subjects, 2 replicates) and one stress dataset; numbers are meaningless
    CONFIG["V43"].update({"pool_a": ["Lee2019_MI", "Cho2017", "Dreyer2023"], "pool_b": ["BNCI2014_001"], "audited": {},
                          "replicates": [None, {"partition_seed": 101, "seed_base": 1042}]})
    CONFIG["V43"]["stats"]["n_flips"] = 2000
    # v4.4 on stand-in pool c data (see poolc.smoke_standins); numbers are meaningless
    CONFIG["V44"]["rules"].update({"min_subjects": 2, "min_trials": 20})
    CONFIG["V44"]["tests"]["n_flips"] = 2000
    CONFIG["V44"]["replicates_primary"] = 2
    CONFIG["V44"]["order_o1"].update(CONFIG["V43"]["order_o1"])     # the stand-ins are development datasets


# =============================================================================================
# Seeds, hashes, provenance
# =============================================================================================
def set_global_seed(seed=None, include_torch=True):
    seed = CONFIG["SEED"] if seed is None else seed
    random.seed(seed)
    np.random.seed(seed)
    if include_torch:
        try:
            import torch
            torch.manual_seed(seed)
            torch.set_num_threads(CONFIG.get("CPU_THREADS", 4))
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(seed)
        except ImportError:
            pass


def get_config_hash():
    """SHA-256 (12 hex) over ALL keys of CONFIG."""
    return hashlib.sha256(json.dumps(CONFIG, sort_keys=True, default=str).encode()).hexdigest()[:12]


def get_pipeline_hash():
    """SHA-256 (12 hex) over the CONFIG sections that determine the per-subject scores (PIPELINE_KEYS)."""
    sub = {k: CONFIG[k] for k in PIPELINE_KEYS}
    return hashlib.sha256(json.dumps(sub, sort_keys=True, default=str).encode()).hexdigest()[:12]


def get_plan_settings_hash():
    """SHA-256 (12 hex) over the held-out rules and the confirmatory test settings (CONFIG HELDOUT and CONFIRMATORY)."""
    sub = {k: CONFIG[k] for k in ("HELDOUT", "CONFIRMATORY")}
    return hashlib.sha256(json.dumps(sub, sort_keys=True, default=str).encode()).hexdigest()[:12]


def get_v43_settings_hash():
    """SHA-256 (12 hex) over the v4.3 development-study settings (CONFIG['V43'])."""
    return hashlib.sha256(json.dumps(CONFIG["V43"], sort_keys=True, default=str).encode()).hexdigest()[:12]


def file_hash12(path):
    """SHA-256 (12 hex, CRLF normalised) of a text file, or 'missing'."""
    if not os.path.exists(path):
        return "missing"
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def development_plan_hash():
    return file_hash12(os.path.join(PROJECT_ROOT, "docs", "DEVELOPMENT_PLAN.md"))


def get_v44_settings_hash():
    """SHA-256 (12 hex) over the v4.4 settings (CONFIG['V44'])."""
    return hashlib.sha256(json.dumps(CONFIG["V44"], sort_keys=True, default=str).encode()).hexdigest()[:12]


def v44_plan_hash():
    return file_hash12(os.path.join(PROJECT_ROOT, "docs", "CONFIRMATORY_PLAN_V44.md"))


def v44_frozen_check():
    """Plan section 2 and the freeze: the v4.1 pipeline (frozen_pipeline_check), the v4.3.1 system files, the v4.3
    settings and plan, and the v4.4 plan and settings. Returns (all_equal, rows of (name, expected, actual))."""
    ok, rows = frozen_pipeline_check()
    files = code_file_hashes(sorted(FROZEN_SYSTEM_V431))
    rows = list(rows) + [(f"{f} (v4.3.1 system)", h, files.get(f, "missing")) for f, h in sorted(FROZEN_SYSTEM_V431.items())]
    rows += [("CONFIG['V43'] (v4.3 system settings)", V43_SETTINGS_HASH, get_v43_settings_hash()),
             ("docs/CONFIRMATORY_PLAN_V44.md", CONFIRMATORY_PLAN_V44_HASH, v44_plan_hash()),
             ("CONFIG['V44']", V44_SETTINGS_HASH, get_v44_settings_hash())]
    return all(a == b for _, a, b in rows), rows


def evaluation_hash_without_v431_clip(text=None):
    """Hash (10 hex, as code_file_hashes) of evaluation.py with the v4.3.1 clip undone: the _clip_proba function, the
    clip line in _composite and the three _clip_proba(...) wrappers around log_loss inputs are removed. Equal to the
    v4.1 hash exactly when the clip is the only change to the v4.1 file."""
    import re
    if text is None:
        path = os.path.join(CODE_DIR, "evaluation.py")
        if not os.path.exists(path):
            return "missing"
        with open(path, "rb") as fh:
            text = fh.read().replace(b"\r\n", b"\n").decode("utf-8")
    text = re.sub(r"def _clip_proba\(proba\):\n.*?\n\n\n(?=def _composite\()", "", text, count=1, flags=re.S)
    text = text.replace("    proba = _clip_proba(proba)\n", "", 1)
    text = text.replace("_clip_proba(ft_p)", "ft_p").replace("_clip_proba(p)", "p")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def frozen_pipeline_check():
    """Compares the evaluation code and settings with v4.1, and the held-out rules / test settings with the values
    frozen with the confirmatory plan. evaluation.py (v4.3.1) is checked twice: the file itself against FROZEN_EVAL_V431,
    and the file with the probability clip undone against the v4.1 hash. Returns (all_equal, rows of (name, expected,
    actual))."""
    files = code_file_hashes(["models.py", "evaluation.py"])
    rows = [("pipeline settings (PIPELINE_KEYS)", FROZEN_V41["pipeline_hash"], get_pipeline_hash())]
    rows += [("models.py", FROZEN_V41["models.py"], files.get("models.py", "missing"))]
    rows += [("evaluation.py (4.3.1, probability clip)", FROZEN_EVAL_V431, files.get("evaluation.py", "missing"))]
    rows += [("evaluation.py without the 4.3.1 clip", FROZEN_V41["evaluation.py"], evaluation_hash_without_v431_clip())]
    rows += [("held-out rules + test settings", CONFIRMATORY_SETTINGS_HASH, get_plan_settings_hash())]
    return all(a == b for _, a, b in rows), rows


compute_config_hash = get_config_hash  # name used in older modules


def code_file_hashes(names=None):
    names = names or sorted(f for f in os.listdir(CODE_DIR) if f.endswith(".py"))
    out = {}
    for fname in names:
        path = os.path.join(CODE_DIR, fname)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                out[fname] = hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:10]
    return out


def get_code_hash(names=None):
    return hashlib.sha256(json.dumps(code_file_hashes(names), sort_keys=True).encode()).hexdigest()[:12]


def git_describe():
    """Read-only: reports the current commit if the project is a git repository. Never commits or tags."""
    try:
        out = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=PROJECT_ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        if out.returncode == 0:
            return out.stdout.decode().strip()
    except Exception:
        pass
    return "not a git repository"


def environment_versions():
    vers = {"python": platform.python_version(), "platform": platform.platform(), "numpy": np.__version__}
    for mod in ("scipy", "sklearn", "pandas", "mne", "moabb", "torch", "matplotlib"):
        try:
            vers[mod] = __import__(mod).__version__
        except Exception:
            vers[mod] = "not installed"
    return vers
