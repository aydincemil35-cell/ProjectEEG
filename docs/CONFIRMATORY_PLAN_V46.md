# ProjectEEG v4.6: confirmatory plan (frozen 2026-11-15, before any later session of pool c and before any of Ma2022 is downloaded)

This plan is checked by hash at every start of the v4.6 build and analysis (`code/v46_settings.py`, `FROZEN_PLAN_HASH`).
Any change after this date is a declared deviation (section 10). Plain text only: no LaTeX.

## 1. Question

v4.5 (development, releases 4.5.4 and 4.5.5, no test) chose a system and a protocol for a subject who comes back for a
second session:

- **System (user decision, 2026-11-15):** the equal-weight mean of the probabilities of FBCSP, TSMNet and EEGNet-DANN
  ("Ensemble FBCSP+TSMNet+DANN"). TSMNet replaced TS-LDA by the frozen rule of the v4.5 plan, section 9 (4 of 4 rule cells,
  worst lower bound +0.10 pp).
- **Protocol:** Carry_CTTEA. The subject's labelled session-1 trials are carried over; session 2 starts with no new label and
  uses online alignment (CausalTTEA; for TSMNet its causal domain statistics). It was selected by the frozen v4.5 selection
  rule (plan section 7).
- **Development estimates for this system** (v4.5 Part B, N 123, session 2, unadjusted 95% bootstrap intervals):
  - Carry_CTTEA - FT_New (X3b): +0.94 pp [+0.44, +1.46] (subject-weighted); mean of the three dataset means +1.33 pp.
  - Carry_CTTEA - ZS_Static (X2b): +2.08 pp (subject-weighted); mean of the three dataset means +2.89 pp.
  - TSMNet's comparator (TS-LDA) was chosen while Part A was known (disclosed in the Part B addendum), so these estimates are
    probably optimistic.

v4.6 tests this once, on the second session of the pool c datasets:

- **H1 (primary): non-inferiority.** For the system, Carry_CTTEA is not worse than a 20-trial recalibration (FT_New) by
  0.5 pp or more: the mean of dataset means of D1 = Carry_CTTEA - FT_New is above -0.5 pp.
  Practical meaning: a returning user can start session 2 without new labelled trials and lose at most 0.5 pp against a
  20-trial recalibration.
- **H2 (key secondary, tested only if H1 is rejected): superiority.** For the system, Carry_CTTEA beats zero-shot use with a
  static reference: the mean of dataset means of D2 = Carry_CTTEA - ZS_Static is above 0.

Inference is conditional on the pool c datasets, as in v4.4: a rejection means a result on average for the subjects of these
datasets, not for every dataset. The random-effects interval and the prediction interval beside each test describe the spread
between datasets.

## 2. System (frozen as evaluated in v4.5)

- **Population models.** Trained on session 1 of the other subjects of the same dataset (cross-subject cross-validation within
  the dataset), in the 3 replicates of v4.3: replicate 1 = the v4.1 Stage B partition; replicates 2 and 3 = partition seeds
  101 and 202 (`CONFIG["V43"]["replicates"]`). Every subject of the session-1 checkpoint is a training subject in the other
  folds, whether or not its session 2 is usable.
- **FBCSP and EEGNet-DANN:** `dev_evaluation.run_frozen_evaluation` (the frozen v4.1 evaluation) and the v4.5 cross-session
  functions in `cross_session.py` (unchanged since release 4.5.4, file hash 76d07db090). TS-LDA is computed the same way for
  the comparator below.
- **TSMNet:** `partb.fit_tsmnet`, `partb.subject_split` and `partb.tsm_member_probs` exactly as evaluated in release 4.5.5
  (implementation hash e7c74de8a475 of `partb_spd.py`, `partb_models.py`, `partb.py`; Part B settings 5cc011fa0923; addendum
  `docs/DEV_PLAN_V45_PART_B.md` 56801611356f). Two properties found by the code review of 2026-11-15 are part of the system
  and are not changed:
  - **M1.** The frozen personalisation (`models.TorchClassifierWrapper.fine_tune`) projects TSMNet's output layer to row norm
    1 after every fine-tuning step, although TSMNet was trained without that constraint (row norms 2.5 to 3.7 in v4.5). It
    touches every personalised TSMNet arm (FT_New, Carry, Carry_CTTEA, Carry_FT_New), not the zero-shot arms.
  - **M2.** In the static arms an evaluation trial is outside the 20 reference trials of its domain statistics; in the causal
    arms trial t is inside its own reference (calibration trials and evaluation trials 1..t). The feature scale therefore
    differs slightly between the two (about 9% in the mean squared norm on synthetic matrices). Part of TSMNet's online gain
    can come from this scale match.
  - The batches of TSMNet's training are drawn as chunks of about 10 trials of one subject shuffled over all subjects (a
    batch can hold two chunks of one subject; the last chunk of a subject can hold up to 13 trials); the addendum's wording
    "5 subjects x 10 trials" is approximate (review finding L4).
- **System:** the equal-weight mean of the three members' probabilities, per arm. No per-subject weights.
- **Comparator system (descriptive only):** the v4.5 Part A ensemble, FBCSP + TS-LDA + EEGNet-DANN, computed in the same units.
- **Frozen files and settings, checked at the start of every v4.6 build and analysis** (the run stops if any differs): the v4.4
  frozen system (pipeline settings d0bfcb768391, `models.py` 4a0e30aa80, `evaluation.py` b62ffe4362, `dev_evaluation.py`,
  `ensemble.py`, `online_alignment.py`, `CONFIG["V43"]`, `CONFIG["V44"]`, the v4.4 plan); the v4.5 plan, settings and
  amendment 1; the Part B settings, addendum and implementation; the core code hash 082256fdf884 (`config.py`, `data_io.py`,
  `models.py`, `evaluation.py`, `stats.py`); the config hash 6327a92b59e8; `cross_session.py` 76d07db090; this plan and
  `CONFIG V46`.
- **Data preparation** as for every earlier checkpoint: MOABB `LeftRightImagery`, 1-40 Hz, resampled to 160 Hz; window
  0.5-4.0 s after the start of the dataset's MOABB imagery interval; the sensorimotor grid of 21 channels (the ones present,
  in grid order); float32; label 1 = right hand. Session 2 is cut to the length of the session-1 data.
- **Stage V.** Before the first evaluation unit, v4.1 Stage B of BNCI2014_001 is recomputed with the weight cache off and must
  equal v4.1; otherwise the run stops.

## 3. Data

### 3.1 Environments

- **Data environment** (`eeg_data`): MOABB pinned to commit `bed9f0fa1b9c4d3f71c7f2ddb22e4e44383211b5` (develop, version
  string 1.8.0), MNE >= 1.13 and < 1.14, as in v4.4 and v4.5. The build stops if the installed MOABB is not this commit.
  The v4.4 data-environment check (Weibo2014, Brandl2020) is not repeated: rule S1 (section 3.4) rebuilds session 1 of every
  subject of six datasets and compares it with the v4.4 checkpoints, which is a stronger check of the same environment.
- **Analysis environment** (Anaconda `base`): the environment of the v4.5 runs (torch 2.14.0+cpu, mne 1.12.1). It reads npz
  files only.

### 3.2 Datasets (declared; no discovery)

The pool c datasets of v4.4 with at least two sessions in the MOABB 1.8.0 metadata (user's run, 2026-11-15):

| Dataset | Sessions | Subjects | Session 1 | Session 2 recorded on another day (documentation) |
|---|---|---|---|---|
| Kumar2024 | 6 | 18 | v4.4 checkpoint | yes: 6 sessions on separate days (MOABB docstring at the pinned commit; Zenodo 10.5281/zenodo.10694880) |
| Ma2022 | 5 | 25 | built here (never read before) | yes: 5 days, 2-3 days apart (Ma et al. 2022, Scientific Data 9:531; MOABB docstring) |
| Farabbi2020 | 3 | 12 | v4.4 checkpoint | yes: three sessions on consecutive days (MOABB docstring; Zenodo 10.5281/zenodo.5882500) |
| Pan2023 | 2 | 14 | v4.4 checkpoint | yes: two separate days, at most 100 h apart except subject 9 (MOABB docstring; Harvard Dataverse 10.7910/DVN/251NOW) |
| Pan2025 | 2 | 10 | v4.4 checkpoint | yes: two separate days (MOABB docstring; Harvard Dataverse 10.7910/DVN/GH74ZG) |
| Wang2025 | 2 | 15 | v4.4 checkpoint | yes: two days mapped to two sessions (MOABB docstring; Wang, Yao and Wang 2025, IEEE TNSRE 33:2834) |
| Zhou2020 | 7 | 20 | v4.4 checkpoint (4.4.2 correction) | yes: one session about every 2 days over 2 weeks (MOABB docstring; IEEE DataPort 10.21227/f1c7-7x89) |

- **Out:** Batista2022, Leeuwis2021 and Alawieh2025 (one session in MOABB). No stress stratum.
- **Session 1 of six datasets** is the v4.4 checkpoint recorded in the corrected v4.4 manifest (manifest hash 62ba1f926e96;
  Zhou2020 is the 4.4.2 correction, 20 subjects). Each checkpoint must have the SHA-256 recorded there. The subjects of v4.6
  are the subjects of these checkpoints.
- **Ma2022's session 1** is built here with the v4.4 rules (section 3.4). v4.4 could not download it (NEMAR error), so no
  part of Ma2022 has been read.
- **What is already known.** Session 1 of the six datasets was test data in v4.4; its results are known. Session 1 is used
  here only as training data for the population models and as the carry-over set. The confirmatory outcomes are measured on
  session 2. No value of a session 2 has been saved, computed or looked at for any dataset: the v4.4 build loaded all
  sessions of a subject in one MOABB call and kept only the first.
- **Session 2** is the second session in MOABB's order. Sessions 3-7 are not used.
- **Documented features of session 2** (no exclusion follows from them): Kumar2024 session 2 is the first online session (bar
  task with continuous visual feedback from a transfer-learning decoder; 4 runs x 20 trials). Pan2025 session 2:
  the first 30 trials are training trials, the rest have online feedback. Wang2025: each day has a 120-trial calibration run
  and an 80-trial feedback run (left/right). Farabbi2020: each session has training and online runs in two view conditions.
  Ma2022: the released data are already band-pass filtered (0.5-40 Hz) and bad segments were removed by the authors (74-100
  trials per session). Zhou2020: no feedback.

### 3.3 Inputs from earlier versions (import, before the build)

`python code/main.py --v46-import <v4.4 folder> --v46-import <v4.5 folder>` copies, and checks before it copies:
- `data/v44_manifest.json` of the v4.4 folder: its content must give its stored hash, and the hash must be 62ba1f926e96;
- the session-1 checkpoints of the six datasets, each with the SHA-256 of that manifest;
- the BNCI2014_001 checkpoint for Stage V (its file name carries its settings hash).
Nothing is changed in the source folders.

### 3.4 Rules (applied in this order)

1. **Metadata.** Imagery, left- and right-hand classes, at least 10 subjects, at least two sessions.
2. **Probe** (the first subject of the session-1 checkpoint; for Ma2022 the first subject of MOABB's list).
   - **Channels:** at least 11 of the 21 grid channels with C3, Cz and C4. For the six datasets with a v4.4 checkpoint the
     channels found must be the checkpoint's channels, in its order; otherwise the build stops for the dataset.
   - **Event audit and trial-duration rule** (v4.4 plan 3.4, items 3 and 4, unchanged: F1, the declared count ranges, the
     duration rule) on the probe subject's session 2; for Ma2022 also on its session 1. These datasets document the same
     left/right count in every session, so the v4.4 ranges apply: Kumar2024 72-88, Ma2022 67-110, Farabbi2020 144-176,
     Pan2023 108-132, Pan2025 135-225, Wang2025 180-220, Zhou2020 90-150.
   - A dataset that fails an audit is **excluded** (v4.6 has no stress stratum). The reason is recorded and reported.
   - **Load failures:** a probe subject that cannot be loaded in 2 attempts per run, over 2 runs, excludes the dataset as
     "build failed", as in v4.4.
3. **Per subject** (both sessions are read in one MOABB call):
   - **S1, reproduction of session 1** (six datasets): the first session read now has the checkpoint's trials, labels and
     length, and its signal differs from the checkpoint rows by at most 0.001 SD (maximum absolute difference). A mismatch
     stops the build for the dataset.
   - **Session labels:** MOABB's first two session labels must be "0" and "1" (every one of these loaders), else the build
     stops for the dataset. Farabbi2020 numbers its sessions by folder position: a subject with fewer than its 3 documented
     sessions is excluded ("session order not provable").
   - **S2:** a subject without a second session is excluded with the reason; more than 10% of a dataset's subjects in that
     state stops the build for the dataset.
   - **S3, trial counts** (v4.5 rule with amendment 1): the modal-count test is first applied to session 1. If it passes
     there, a subject whose session-2 count deviates from the modal session-2 count by more than 10% is recorded, and more
     than 10% of subjects deviating stops the build for the dataset. If it fails there (counts vary by design), the median
     session-2 count must lie within 10% of the median session-1 count.
   - **S4:** session 2 must be at least as long as the session-1 data.
   - **Subject rule:** at least 60 left/right trials in session 2 and both classes (for Ma2022 also in session 1, the v4.4
     rule). More than 10% of subjects failing it in session 2 stops the build for the dataset.
   - **Load failures:** a subject that cannot be built in 4 attempts stops the build for the dataset (it is not excluded).
4. **Integrity of Zhou2020** (the defect of v4.4.0): before any subject is read, the NEMAR copy (nm000237) is completed and
   every file of the deposit's `sourcedata_provenance.json` must be present with its size. For every subject: the first two
   session folders must be `session_1` and `session_2`, their run files must be the deposit's (SHA-256 where the provenance
   gives one), and MOABB must have returned epochs from every run of both sessions. A failure stops the build.
5. **Dataset rule.** A dataset is included with at least 10 subjects that pass every subject rule; otherwise it is excluded.
6. **Stops.** A rule that "stops the build for the dataset" records the dataset as stopped, with the reason, and the build
   goes on with the next dataset; the exit code is 2. The analysis does not start while any dataset is stopped or pending.
   A stop is resolved only by a declared deviation.

### 3.5 Trial order and the test set

- **O1, loader review** (static, declared): all seven loaders keep the recording order of trials within a run (v4.4 plan
  3.6). O1 passes for all seven.
- **O2, runs test** on the stored session-2 labels: for each included subject a Wald-Wolfowitz runs test; a dataset passes if
  the median z over its subjects is at least -3 (as v4.4).
- **Test set:** the included datasets that pass O1 and O2. It is computed from the labels only, in the build, before any
  evaluation, and recorded in the manifest. Both H1 and H2 use the test set (both use the causal protocol C of session 2).
  An included dataset that fails O2 is evaluated and reported descriptively.

### 3.6 Build and manifest

- One dataset at a time, one subject at a time. Each subject's epochs go to a staging folder; the files its download created
  are deleted afterwards. Kumar2024 (one archive for all subjects) and Zhou2020 (one NEMAR copy for all subjects) keep their
  files until their last subject. The build stops cleanly when the disk is too full; every step is resumable.
- `data/v46_manifest.json` records every dataset (status, reason, audits, subjects with sessions seen, counts, check values),
  the SHA-256 of every session-2 file and of Ma2022's session-1 checkpoint, the O2 values, the test set, the plan hash, the
  settings hash, the session-1 manifest hash, the MOABB commit and the package versions. Its own hash is recomputed by the
  analysis; a manifest edited by hand is refused.

### 3.7 Lock

The first evaluation writes `results/logs/v46_lock.json`: manifest hash, plan hash, settings hash, the frozen hashes of
section 2, the code release and every unit key. A later run (a resume) with any of them different is refused; results are
never overwritten (use a new results folder).

## 4. Outcomes

- **Split of session 2** (protocol C of v4.3, as v4.5): the balanced first 20 trials (10 per class) are the calibration block;
  the trials after the block are evaluated one by one, causally (no later trial enters the alignment, the feature scale or the
  decision of trial t). A subject needs at least 20 evaluation trials and 5 per class after the block; a subject without
  them is not evaluated (recorded).
- **Arms** (definitions of the v4.5 plan, section 4, and the Part B addendum, section 3): ZS_Static, ZS_CTTEA, FT_New, Carry,
  Carry_CTTEA, Carry_FT_New on session 2; ZS_Static, ZS_CTTEA, FT_New on the protocol C split of session 1 (benchmark).
- **Per subject and replicate:** balanced accuracy of the system on the session-2 evaluation trials.
  - D1 = 100 x (BAcc Carry_CTTEA - BAcc FT_New);
  - D2 = 100 x (BAcc Carry_CTTEA - BAcc ZS_Static).
- **Per subject:** the mean over the replicates (every evaluated subject is evaluated in all 3; the completeness gate below
  enforces it).
- **Dataset estimate:** the mean over its subjects. **Primary statistic:** the mean of the dataset means (equal weights).
- **Completeness gate** (before any test): no unit failed; in every replicate every subject of the session-1 checkpoint is a
  test subject; every subject with a usable session 2 has all 6 systems x 6 session-2 arms (and, with a usable session 1,
  6 x 3 session-1 arms) with a finite balanced accuracy and a finite Brier score; every such subject is evaluated in all 3
  replicates; TSMNet's smallest eigenvalue (section 6, item 7) is at least 0.9 x 1e-4 in every fold. Otherwise the analysis
  stops before any test.

## 5. Tests

- **H1.** One-sided sign-flip test of the mean of dataset means of D1 + 0.5: the signs of the shifted subject values are
  flipped at random (100,000 flips, seed 4601), the dataset means and their mean are recomputed, p = (1 + number of flipped
  statistics >= the observed one) / 100,001. H1 is rejected if p <= 0.025. This is the test of v4.4 (`stats.signflip_test`)
  applied to D1 + 0.5.
- **H2.** Tested only if H1 is rejected (fixed sequence): the same test on D2 (no shift), seed 4602, rejected if p <= 0.025.
  If H1 is not rejected, H2 is "not tested" and its estimate is reported descriptively.
- **Too few datasets.** A test needs at least 2 datasets in the test set; otherwise it is "not tested (fewer than 2
  datasets)".
- **Reported with each test:** the estimate with its 95% confidence interval (normal approximation, conditional on the
  datasets, as v4.4), K, N, the random-effects estimate (DerSimonian-Laird) with the HKSJ 95% interval and the 95% prediction
  interval (descriptive), the development estimate and the ratio of the estimate to it, the shares of subjects with D below
  -2 pp and above +2 pp. Subject values are rounded to 1e-9 pp before these shares are counted (v4.5 finding R2).

## 6. Descriptive analyses (no further confirmatory claims)

1. **Arms.** Balanced accuracy and Brier score of every arm for FBCSP, TS-LDA, EEGNet-DANN, TSMNet, the system and the
   comparator system: mean of dataset means and per dataset.
2. **Contrasts** X1, X1s1, X2a, X2b, X2c, X3a, X3b, X4a, X4b, X5L, X5Lo, X6a, X6b and X6 of the v4.5 plan (section 5), for the
   system and the comparator system: mean of dataset means with its 95% interval, HKSJ interval, prediction interval, per
   dataset.
3. **Harm.** For D1 and D2 and for each contrast of item 2: the share of subjects losing more than 2 pp, pooled and per
   dataset.
4. **System against comparator.** System minus comparator system in every session-2 arm, mean of dataset means with its 95%
   interval (descriptive; no test).
5. **Sensitivity of the H1 and H2 estimates:** subject-weighted mean; leave one dataset out; without the datasets with only 11
   grid channels; without Ma2022 (the only dataset whose session 1 is new); with the datasets that fail O2 added.
6. **Development comparison.** The pool c estimates of D1 and D2 next to the v4.5 estimates (section 1).
7. **TSMNet diagnostics, per fold:** the row norms of the trained output layer (M1), nu, the first and last training loss,
   and the smallest eigenvalue of TSMNet's SPD matrices over the fold's test subjects with the number below 1e-4 (review
   finding L2; the completeness gate uses it).
8. **Subjects.** Per dataset: subjects in session 1, with a usable session 2, evaluated; block length of the calibration
   block and the runs-test z of each subject's session-2 labels (v4.5 review finding L6).

## 7. Power (informative)

**Assumptions.**
- Datasets and subjects of section 3.2 (K 7, N 114) if all are included.
- Within-dataset SD of the subject values from v4.5 Part B: 2.95 pp for D1, 3.60 pp for D2.
- True mean effect: the development estimate (subject-weighted) shrunk to 0.86 (the median kept from development to
  confirmation in earlier versions) or 0.5; between-dataset SD tau 0.5 or 1.0 pp.
- The test of section 5 (subject-level sign flips, datasets fixed); normal approximation, checked by Monte Carlo
  (300 simulated data sets per cell with 4,000 flips; agreement within 0.04).

| True mean | tau | H1 (D1 > -0.5) | H2 (D2 > 0), unconditional |
|---|---|---|---|
| 0.86 x development (D1 +0.81, D2 +1.79 pp) | 0.5 | 0.98 | 0.99 |
| 0.86 x development | 1.0 | 0.94 | 0.98 |
| 0.5 x development (D1 +0.47, D2 +1.04 pp) | 0.5 | 0.88 | 0.80 |
| 0.5 x development | 1.0 | 0.78 | 0.73 |

**Reading.**
- The test is conditional on the datasets; with large between-dataset spread a rejection can rest on a few datasets. The
  HKSJ and prediction intervals are reported for that reason.
- **Correction to the design note of 2026-11-15** (`claude/ProjectEEG_v4.6_DESIGN_PLAN.md`, written before this plan): its
  power table assumed a dataset-level sign-flip test (128 sign patterns with K 7). This plan uses the v4.4 test, as the design
  note states in its analysis rule; the table above replaces the earlier one.
- In the fixed sequence the chance of rejecting H2 is at most the chance of rejecting H1.

## 8. Reported regardless of outcome

- The manifest: every dataset with its status and reason; every excluded subject with its reason.
- The import checks, the audits, the integrity checks, Stage V, the completeness gate, both tests with their estimates.
- All descriptive tables and the sensitivity analyses.
- Small and negative results are reported in the same way as positive ones.

## 9. Run steps

1. **Import** (analysis environment): `python code/main.py --v46-import <v4.4 folder> --v46-import <v4.5 folder>`.
2. **Smoke test** (analysis environment, optional before the build): `python code/main.py --v46 --smoke`. It uses stand-in
   session-2 data made from the imported session-1 checkpoints (8 subjects, 1 epoch), writes only into `results_smoke/`, and
   its numbers are not results.
3. **Build** (data environment): `python code/main.py --v46-build`. Resumable.
4. **Analysis** (analysis environment): `python code/main.py --v46`. In order: frozen hashes; session-1 inputs and the v4.6
   manifest with every SHA-256; Stage V; the lock; the evaluation units (7 datasets x 3 replicates); the completeness gate;
   the tests; the descriptive analyses; the report and the results zip.

## 10. Deviations

- **No change to the rules, outcomes or tests after the freeze.** Sections 3-5 are not changed after this date.
- **Technical fixes** (downloads, file handling, messages) that cannot change an included dataset's numbers are allowed. Each
  is logged in `docs/CHANGELOG.md` with its reason, and before the lock if it touches data preparation.
- **Any other change**, including the resolution of a stop (section 3.4, item 6), is reported as a deviation next to the result
  it could affect.
