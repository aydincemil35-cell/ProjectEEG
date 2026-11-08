# ProjectEEG v4.4 - methods

## v4.4 confirmatory study on pool c (`docs/CONFIRMATORY_PLAN_V44.md`)

**Build (data environment, `poolc.py`, `--v44-build`).**
- **Environment.** MOABB at commit bed9f0f (develop, 2026-10-29) and MNE ≥ 1.13 and < 1.14. The commit is read from pip's install record: a git install, or GitHub's archive of the commit.
- **Data-environment check.** Subjects 1 and 2 of Weibo2014 and Brandl2020 are rebuilt with the same functions as every checkpoint (`data_io._moabb_subject_arrays`) and compared with the v4.2 checkpoint rows of those subjects. They must be identical, or equal in shape, labels and channel order with the largest difference at most 0.001 × the SD of the reference data.
- **Discovery.** The declared candidates, MOABB's `dataset_search(paradigm="imagery", events=["left_hand", "right_hand"], has_all_events=True, min_subjects=10)` minus the 12 datasets used and their aliases, and the declared exclusions (recorded in the manifest, no download).
- **Probe (first subject).**
  - **Channels:** EEG channel names of the raw data; the rule is at least 11 of the 21 grid channels, with C3, Cz and C4.
  - **Trials:** at least 60 left/right epochs in session 1.
  - **Event audit:** on the raw class events of session 1 (annotations, or the stim channel): no two class events at the same onset, and the count in the declared range.
  - **Trial-duration rule:** a duration is measured from annotation durations that vary by more than 0.5 s, or from the next end-of-trial marker (BioSig 897/898, "trial_end") before the next class event. If at least half of the trials have one, at least 80% must last until the interval start + 4.0 s.
  - **Stratum.** A primary candidate that fails an audit goes to the stress stratum.
- **Build.** Subject by subject into a staging folder.
  - **Raw-file deletion.** The files a subject's download created (snapshot of the MNE data folders before and after) are deleted after the subject; for Kumar2024, a single archive, after the last subject.
  - **Rules:** subject rule ≥ 60 trials and both classes; dataset rule ≥ 10 subjects.
  - **Output:** the checkpoint in `data/checkpoints` with its SHA-256 in `data/v44_manifest.json`.
  - **Failures:** a first subject that cannot be loaded in 2 runs × 2 attempts excludes the candidate ("build failed").

**Evaluation (analysis environment, `confirm44.py`, default run).**
1. The v4.1 pipeline, the v4.3.1 system files and both plans are checked by hash. The manifest must be complete, and every included checkpoint must have its SHA-256.
2. **H2 set.** O1 (loader review, declared) and O2 (Wald-Wolfowitz runs test on each subject's stored labels, median z ≥ -3). It is written once to `data/v44_pools.json`.
3. Stage V: v4.1 Stage B of BNCI2014_001 recomputed with the weight cache off must equal v4.1.
4. **Lock** (`results/logs/v44_lock.json`): manifest, plan and settings hashes. A later run with others is refused.
5. **Units.** `dev_evaluation.dev_unit(dataset, replicate, pool, protocol C, False, False)`:
   - primary pool (`Pool = c`) × 3 replicates, with protocol C for the H2 set;
   - stress stratum (`Pool = s`) × 1 replicate.
6. **Outcomes.**
   - **H1:** per subject, the replicate mean of 100 × (FT − ZS) of EEGNet-DANN.
   - **H2:** the replicate mean of 100 × (ZS-CausalTTEA − ZS-static) of the master ensemble, over the replicates in which the subject is included in protocol C.
   - **Statistic:** the mean of the dataset means.
   - **Test:** a one-sided sign-flip test (100,000 flips; seeds 4404 and 4405), α 0.025. H2 only after H1 is rejected.
   - **Interval:** a 95% CI conditional on the datasets (normal approximation).
7. **Sensitivity and descriptive analyses.**
   - **Sensitivity:** subject-weighted mean; without the 11-grid-channel datasets; leave one dataset out.
   - **Descriptive:** the v4.3 analyses (S1, S2, S4, C1-C5, absolute accuracy, random effects with HKSJ and prediction intervals) for pools c and s; the label-direction check; and pool c next to the v4.3.1 pool a estimates.

## v4.3 development study (`docs/DEVELOPMENT_PLAN.md`)

**Datasets and pools.**
- **(a) development:** Cho2017, Dreyer2023, Lee2019_MI and the five former held-out datasets; 3 cross-validation replicates.
- **(b) stress:** Liu2024, PhysionetMI, Shin2017A, BNCI2014_001; replicate 1.
- **Forenzo2023:** pool a or b by its event audit.
- **Data files:** the v4.1/v4.2 checkpoints. The SHA-256 of the former held-out files is checked against the v4.2 manifest.

**Stage O (before any evaluation).**
- **O1 (loader review)** and **O2 (runs test).** O2 is the Wald-Wolfowitz runs test of the stored class sequence of every subject; a dataset passes if its median z is at least -3. O1 and O2 together decide which datasets have a usable trial order (the CausalTTEA analysis set).
- **The Forenzo2023 event audit** (F1: one target code per event; F2: at least 95% of the events have no other event within 4.0 s).
- **The pools** are written once to `data/v43_pools.json`.

**Stage H, one unit per dataset and replicate.**
- **Protocol S, the five v4.1 models.** The frozen `evaluation.evaluate_cross_subject`, called as in v4.1 Stage B (replicate 1) or C-1 (replicates 2, 3). Its rows are compared with `reference/v4.1` and `reference/v4.2` (reproduction check).
- **v4.3.1: comparison with the v4.3.0 run (stage H-C).**
  - Every row of the v4.3.0 run (`reference/v4.3.0`) is compared with the new run, per table, dataset, replicate and model. Both sides are read with exact float parsing.
  - The tables compared are S rows of the five v4.1 models, the new S rows, protocol C, budget, master weights and gate decisions.
  - Each block is "identical", "identical, plus N new row(s)", "DIFFERENT" or "ROWS MISSING in v4.3.1". The result is written to `H_v430_comparison.csv`.
- **Master ensemble.**
  - **Experts:** FBCSP, TS-LDA and EEGNet-DANN.
  - **ZS weights:** a simplex grid with step 0.1, chosen on the inner-validation subjects' ZS predictions.
  - **FT weights:** (1 − λ) × population FT weights + λ × subject weights from the Brier scores of the experts' ZS predictions on the subject's calibration trials (τ 0.10, invalid above 0.25).
  - **λ:** chosen from {0, 0.25, 0.5, 1} on the inner-validation subjects, with leave-one-subject-out for the population weights.
  - **Score:** balanced accuracy − 0.05 × log-loss.
- **Safety gate (FBCSP, TS-LDA).** Use FT if the leave-one-out balanced accuracy of the full personalisation over the 20 calibration trials is at least the ZS balanced accuracy on them.
- **Protocol C (datasets with a usable order).**
  - **Split.** The calibration trials are those of protocol S; the evaluation trials are those after the last calibration trial.
  - **Arms.** {static EA, CausalTTEA} × {ZS, FT}.
  - **CausalTTEA.** Trial t is aligned with R_t^(-1/2), where R_t is the mean covariance of the calibration trials and of evaluation trials 1..t. It is computed with the v4.1 alignment function, with the 8-30 Hz covariances for the classical models and broadband for EEGNet-DANN (dual stream).
  - **FT under CausalTTEA.**
    - Classical models: the calibration trials are re-expressed under R_t and the v4.1 personalisation is redone per trial.
    - EEGNet-DANN: the head is fine-tuned once under the static reference, and the deep-feature recentring and LDA adaptation are redone per trial.
  - **TS-LDA feature scale.** The v4.1 ITSA rescaling divides by the mean tangent-vector norm over the trials passed together. In protocol C, in both arms, it uses the calibration trials (under the current reference) and evaluation trials 1..t (each as computed when it was classified).
  - **Settings.** All settings come from the static inner validation.
- **Calibration budget (pool a, replicate 1).** FBCSP and TS-LDA with 10, 20 and 40 calibration trials (the first n/2 of each class), all scored on the trials after the first 20 of each class.
- **EEGNet-DANN simplified (pool a, replicate 1).**
  - **Architecture:** one temporal convolution (8 × 63), without the squeeze-and-excitation block and without the prototype loss.
  - **Training:** the same fold data and seed as the full model, and its adaptation settings.

**Analyses.**
- **Unit and estimate.** The unit is the replicate-averaged subject value. The estimate is the mean of the dataset means, with a 95% CI conditional on the datasets.
- **Tests.** Two-sided sign-flip p (100,000 flips); DerSimonian-Laird with the modified HKSJ interval; a 95% prediction interval; the shares of subjects gaining or losing more than 2 pp.
- **Contrasts.** S1-S5 and C1-C5 (plan section 4).
- **Decisions.** D1-D4, applied as written in plan section 5.

## Earlier stages (v4.1 development run and v4.2)

What each stage computes. Names used in tables and figures: FBCSP, TS-LDA, EEGNet-DANN, Ensemble FBCSP+DANN, Ensemble FBCSP+TS+DANN (the five primary models). The analysis plan (what is primary, secondary, exploratory, and what was decided when) is `docs/ANALYSIS_PLAN.md`.

## Data

Seven left/right-hand motor-imagery datasets: PhysionetMI, BNCI2014_001, Cho2017, Dreyer2023, Lee2019_MI, Liu2024, Shin2017A. Same preprocessing for all (MOABB-style 1-40 Hz IIR band-pass, no ICA, no Autoreject, no baseline correction), 160 Hz, the 21-channel sensorimotor grid FC5-FC6 / C5-C6 / CP5-CP6 (or the subset a dataset has), one session per subject (three for Shin2017A). The window starts 0.5 s after the cue. Data are read from the v3.4/v3.5 checkpoint files; nothing is re-preprocessed unless `--allow-download` is given. Stage A lists, from the file headers and labels only, what is available (subjects, trials, channels, samples, missing subject IDs, subjects with fewer than 20 calibration trials, fewest evaluation trials).

Core-5 = all datasets except Liu2024 and Shin2017A (the primary set since v3.4); All-7 = all seven.

## Protocol for one dataset (Stage B)

- 5-fold cross-validation over subjects (GroupKFold); a test subject never contributes to training.
- Calibration trials: the first 10 per class of a subject in recording order (at most 45% of its trials); evaluation trials: all remaining trials.
- Zero-shot (ZS): the fold model applied to the evaluation trials, with Euclidean alignment (EA) computed from the subject's calibration trials, unlabelled. No label of the subject is used.
- Fine-tuned (FT): the same model adapted with the labelled calibration trials: feature recentring with the class-balanced calibration mean, analytical LDA update (empirical-Bayes shrinkage of the class means, LOO confidence gate), blend with the recentred zero-shot prior; for EEGNet-DANN, head fine-tuning with L2-SP plus the same adaptation of a deep-feature LDA head. Unchanged since v3.5.
- Δ = FT − ZS (balanced accuracy, pp): the value of the calibration labels on top of unsupervised alignment. U = FT − swapped accuracy, where 'swapped' applies other subjects' calibrations to this subject (a check that the gain is subject-specific).
- Ensembles average the probabilities of their members with weights chosen in the inner validation.
- Per subject also: ROC-AUC and Brier score of ZS and FT, zero-shot accuracy on the calibration trials, and the mu (8-12 Hz) and beta (12-24 Hz) lateralisation contrast on the calibration trials (10·log10 power at C3 minus C4, left-hand minus right-hand trials; from the non-aligned CAR covariances).

### Inner validation (changed in v4.1)

Per fold, up to 15 training subjects (at most one fifth, drawn with the fold seed) are inner-validation subjects. The FBCSP filters, the tangent-space reference and an inner EEGNet-DANN (seed = fold seed + 7919) are trained on the remaining inner-training subjects only. Each inner-validation subject is aligned with its own calibration trials and scored on its own evaluation trials, exactly like a test subject. On these scores: number of selected features and LDA shrinkage (zero-shot score), adaptation weight and blending weight (fine-tuned score), ensemble weights (fine-tuned probabilities); score = balanced accuracy − 0.05 × log-loss, grids unchanged since v3.5. The outer models are then trained on all training subjects with the chosen settings. Up to v4.0 the inner-validation subjects were also training subjects of the extractors and of the EEGNet-DANN, and were aligned with all of their trials.

## Primary analysis (Stage B-1)

Per model and scenario, the per-dataset mean Δ and its SE (SD/√n) are pooled with a DerSimonian-Laird random-effects model; CI and p use the modified Hartung-Knapp-Sidik-Jonkman adjustment (variance multiplier at least 1, t with k−1 df). Holm over the 5 models of a scenario. Core-5 primary, All-7 co-reported, twelve leave-one-dataset-out scenarios and one PhysionetMI-without-anomalous-subjects scenario for robustness.

Secondary reading: the 95% prediction interval (pooled ± t(k−2) · √(τ² + SE²), Higgins et al. 2009) for the true Δ of a new dataset, and the HKSJ CI read against a smallest effect of interest of 2 pp (gain of at least 2 pp / gain smaller than 2 pp / equivalence / inconclusive / loss ...).

## Sensitivity, secondary and exploratory analyses

- B-2, loss audit: share of subjects whose accuracy drops by more than 2 pp, against an exact null conditional on the observed changes (each evaluation trial whose prediction differs between ZS and FT is a gain or a loss with probability 1/2).
- B-3, subject-level model: Δ_ij = β + u_i + e_ij with a random dataset effect and one residual variance per dataset, REML, Satterthwaite df from the expected information of the variance parameters (v4.2; v4.1 used the observed information, which fell below 1 with 5-7 datasets and was clipped to 1); type-I error checked by simulating the fitted design with β = 0, with τ² at its REML estimate and at the upper end of its 95% Q-profile interval.
- B-4, multiplicity: correlation-aware step-down minP over the same five tests; serial gatekeeping (FBCSP, TS-LDA, EEGNet-DANN first) as post-hoc sensitivity only.
- B-5, secondary metrics: the B-1 pooling applied to ΔAUC (pp) and ΔBrier (×100). AUC does not depend on the decision threshold.
- B-6, moderators (exploratory): within-dataset Spearman correlation of Δ with zero-shot calibration-trial accuracy and with the mu lateralisation contrast, Fisher z, DL + HKSJ over datasets. The covariates use no evaluation trial, so they share no measurement noise with Δ.
- EEGNet training diagnostic: mean training loss per epoch (outer and inner networks), last/first ratio and decrease over the last three epochs.

## Stage C

- C-1, repeated cross-validation: PhysionetMI, Cho2017, BNCI2014_001 evaluated two more times with the full Stage B pipeline (all five models, nested inner validation), each with a new random subject-to-fold partition and new fold seeds. Replicate 0 is Stage B. Reported: SD of the dataset-mean Δ across replicates and its ratio to the B-1 SE (the B-1 SE contains subject sampling only, not training-set and seed variability).
- C-2, baselines and ablations on the same three datasets and the Stage B folds: target-only models trained on the calibration trials alone; intercept-only and offset-only adaptation; component ablations (without EA, recentring, empirical-Bayes shrinkage, LOO gate; EEGNet variants without multi-scale/SE, GRL domain loss, prototype loss, dual-stream EA or LDA head fusion). The references are the Stage B models (checked subject by subject in `C2_reference_check.csv`). Ablated models keep every other setting of their reference, including its adaptation settings. Pooled CIs resample subjects within each dataset.
- C-3 (exploratory): variants computed inside Stage B on identical folds and splits: TS-LDA intercept-only; the TS-LDA rho-gate proposed for v3.6; a per-subject choice between full and intercept-only adaptation by leave-one-out Brier score on the calibration trials; the three-model ensemble with per-subject weights from the zero-shot Brier score on the calibration trials.

## Stage D

Cho2017 and Dreyer2023, Stage B folds and models: for each subject the evaluation trials are fixed (all trials after the first 60 per class); calibration uses the first 10, 20, 30, 40, 60, 80, 100 or 120 trials (balanced). Compared: transfer + adaptation (FBCSP, TS-LDA, EEGNet-DANN), FBCSP intercept-only, and target-only FBCSP+LDA and EA+TS+logistic regression trained on the calibration trials alone. Paired differences with subject bootstrap CIs.

## Stage E

Seven source → target pairs. Source models are trained on all subjects of the source dataset(s) on the channels common to source and target (2.5 s window), with the same nested inner validation on the source subjects. Each target subject is calibrated and evaluated as in Stage B. Controls: logit-centred zero-shot DANN; single-scale EEGNet without GRL (adaptation settings of the DANN); an LDA on frozen DANN features fitted on the calibration trials; a within-subject 5-fold probe on the frozen features (uses about 80% of the subject's trials; an upper reference). E-2 counts each target subject once and pools target datasets with HKSJ. E-3 splits the pairs into regime B (PhysionetMI → Cho2017 and Cho2017 → PhysionetMI, where the source deep head failed in v3.5) and regime A, and evaluates exploratory calibration-trial gating rules.

## Stage E-4 (preprocessing control)

PhysionetMI as source under five preprocessing conditions (filter only; + baseline; + ICA; + Autoreject; legacy FIR + ICA + Autoreject + baseline) transferred to Cho2017 and BNCI2014_001. One source model per condition; descriptive. Autoreject and the legacy pipeline drop some source trials (Stage A shows how many).

## Stage R

BNCI2014_001 is evaluated again with the EEGNet weight cache off (every network retrained, in a separate worker process when --workers > 1) and compared row by row with Stage B.

## Stage F (not run by default)

Held-out datasets evaluated once with the unchanged protocol (`--run-heldout`; needs their data). The confirmatory use of Stage F is planned for v4.2 (ANALYSIS_PLAN section 6). `--check-heldout` lists which candidate datasets the installed MOABB provides, from metadata only.

## Reproducibility and computation

- `CONFIG` is hashed (all keys) and the hash is written into every table and the report; the analysis-plan hash is in the report and `provenance.json`.
- Fixed seeds; folds and inner splits are deterministic; every unit seeds itself, so results do not depend on the order of the units or on the number of worker processes (`--workers`). Each worker uses the same number of threads (4) as a sequential run. Checked on synthetic data: sequential and 3-worker runs give bitwise identical tables.
- Identical EEGNet trainings within a run are computed once (key = input data, labels, domains, settings, code, torch version, thread count and RNG state); the RNG state after training is restored on reuse. Covariance caches are keyed by a hash of the full EEG array.
- Stage R (see above); `code/verify_reproducibility.py` is an optional stand-alone version.

## v4.2: confirmatory held-out study (docs/CONFIRMATORY_PLAN.md)

### Stage V - verification
BNCI2014_001 is evaluated with the Stage B protocol of this code, with the EEGNet weight cache off. Every subject-model row is compared with the v4.1 result (`reference/v4.1/`). The run continues only if they are identical (or equal within 1e-9).

### Stage H - held-out datasets (code/heldout.py)

**Candidates.** The 12 MOABB classes listed in v4.1, plus every further dataset found by MOABB's `dataset_search` (imagery paradigm, left-hand and right-hand events, at least 10 subjects). Development datasets, their subsets and their aliases are left out; the comparison uses the name prefix and the MOABB code.

**Steps.**
1. Metadata: the class is available, has left/right classes, at least 10 subjects, has never been used, and is motor imagery. Schirrmeister2017 fails the last rule: its trials are executed movements.
2. Practical exclusions declared with `--skip-heldout`.
3. Probe of the first subject that loads:
   - at least 12 of the 21 grid channel names;
   - at least 60 left/right trials in the first session, otherwise the candidate stops here.
4. Build of every subject with `data_io._moabb_subject_arrays`. This is the development preprocessing: MOABB LeftRightImagery with a 1-40 Hz IIR filter, 160 Hz, first session, window 0.5 s to 4.0 s (or to the end of the MOABB interval), and channels in grid order.
5. Subjects with at least 60 trials are included, and a dataset is included with at least 10 such subjects.

**Outputs.** One checkpoint per included dataset, in the same format as the development checkpoints, and `data/heldout_manifest.json`. The manifest records, for every candidate, its status, reason, included and excluded subjects, channels, window and the checkpoint SHA-256.

**Practical handling.** Each subject's downloaded files are deleted after its epochs are saved. Shared files are deleted when the dataset is finished. Network errors are retried, and a subject that fails 4 times is excluded as 'build failed'.

### Stage G - evaluation
Every included dataset is evaluated with the v4.1 Stage B protocol in three cross-validation replicates:
- replicate 1: the Stage B partition and fold seeds;
- replicates 2 and 3: partition seeds 101 and 202 and seed bases 1042 and 2042 (the v4.1 C-1 replicates).

The outcome of a subject is Δ = FT − ZS balanced accuracy averaged over the three replicates.

### G-stats - the planned analysis
- **Primary.** Fixed sequence FBCSP, Ensemble FBCSP+DANN, TS-LDA, Ensemble FBCSP+TS+DANN, EEGNet-DANN. Each step is a one-sided sign-flip randomisation test, at α = 0.025, of T = mean over datasets of the dataset-mean Δ:
  - 100,000 random sign vectors, seed 4202 + position in the sequence;
  - p = (1 + #{T* ≥ T}) / (B + 1);
  - estimate with a conditional 95% CI, T ± 1.96 √(Σ_k s_k²/n_k) / K.
- **Secondary.**
  - the subject-weighted test;
  - DerSimonian-Laird with HKSJ over the held-out datasets, with a prediction interval for K ≥ 3;
  - replicate 1 alone;
  - ΔAUC, ΔBrier and U;
  - the share of subjects losing or gaining more than 2 pp;
  - comparison with the v4.1 development estimates;
  - a descriptive random-effects analysis of development and held-out datasets together.
