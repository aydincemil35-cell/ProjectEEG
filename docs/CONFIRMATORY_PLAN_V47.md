# ProjectEEG v4.7: confirmatory plan (frozen 2026-11-20 with release 4.7.0, before any v4.7 data file is downloaded)

This plan is checked by hash at every start of the v4.7 build and analysis (`code/v47_settings.py`, `FROZEN_PLAN_HASH`).
It becomes binding with the first `--v47-build`. Any change after that is a declared deviation (section 11). Plain text
only: no LaTeX.

## 0. What was looked at before the freeze

- Data documentation only: the ds007221 README, `participants.tsv`, `recordings.tsv`, `CHANGES`, `dataset_description.json`,
  the S3 file listings of sub-01 and sub-37, one `channels.tsv`, and the `events.tsv` of two runs (sub-01 ses-01 graz
  run-01; sub-37 ses-01 hybrid graz run-01: onsets and labels, no EEG values); the authors' code repository (configs and
  `preprocess.py`); the figshare metadata of Ma2022 (versions 1-3, file names, sizes, checksums, licence). No EEG value of
  any v4.7 dataset has been downloaded, read or computed.
- Added on 2026-11-20 while writing the code (metadata only, no EEG value): the S3 listings of sub-01 ses-01, sub-37 ses-01
  and sub-74 ses-01 (file names and sizes), the `recordings.tsv` rows of sub-01 ses-01, sub-04 ses-02, sub-37 ses-01,
  sub-48 ses-01 and sub-74 ses-01/02, the `events.tsv` of sub-74 ses-01 hybridonline graz run-01 (onsets and labels: every
  marker is listed twice), the figshare version 1 file list of sub-001 and sub-002 (names, sizes, MD5), and the MOABB source
  at the pinned commit (`moabb/paradigms/base.py`, `moabb/datasets/preprocessing.py`, `moabb/datasets/ma2022.py`).
- The development estimate (section 1) comes from v4.6 session 1 (pool c), which was test data in v4.4.

## 1. Question

Can a user whom the model has never seen start a session with no labelled trials at all?

- **System (unchanged since v4.6):** the equal-weight mean of the probabilities of FBCSP, TSMNet and EEGNet-DANN
  ("Ensemble FBCSP+TSMNet+DANN"), code as frozen in release 4.6.0.
- **Arms:** ZS_CTTEA (zero labels; causal online Euclidean alignment), FT_New (20 labelled trials of the session),
  ZS_Static (zero labels; static reference). Definitions of the v4.5 plan, section 4, and the Part B addendum, section 3.
- **Development estimates for this system** (v4.6 session 1, pool c, K 6, N 89; descriptive, unadjusted 95% intervals):
  - ZS_CTTEA - FT_New: +0.74 pp [+0.31, +1.17] (mean of dataset means); 6 of 6 dataset means positive.
  - ZS_CTTEA - ZS_Static: +1.04 pp [+0.55, +1.53]; 4 of 6 positive.
  - Session 2 of the same subjects: ZS_CTTEA - FT_New +0.47 pp [-0.02, +0.96].

v4.7 tests this once, on datasets this project has never used:

- **H1 (primary): non-inferiority.** For the system, the mean of dataset means of D1 = ZS_CTTEA - FT_New is above -0.5 pp.
  Practical meaning: a user can skip a 20-trial calibration at the start of a session and lose at most 0.5 pp.
- **H2 (key secondary, tested only if H1 is rejected): superiority.** The mean of dataset means of D2 = ZS_CTTEA - ZS_Static
  is above 0 (the unsupervised online alignment helps).

Inference is conditional on the datasets, as in v4.4 and v4.6. The random-effects interval and the prediction interval
beside each test describe the spread between datasets.

## 2. System and evaluation

- **Frozen files and settings, checked at the start of every v4.7 build and analysis** (the run stops if any differs): every
  row of the v4.6 frozen check (v4.4 frozen system, v4.5 plan, settings and amendment 1, Part B settings, addendum and
  implementation, core code 082256fdf884, config 6327a92b59e8, `cross_session.py` 76d07db090, the v4.6 plan 58f94cddb375
  and settings 99ca66ec14ad), plus `unit46.py` as released in 4.6.0 (its session-1 path is the evaluation used here), this
  plan and `CONFIG V47`.
- **TSMNet** exactly as in v4.6, including review properties M1 and M2 (v4.6 plan, section 2). No tuning of any kind.
- **Unit of evaluation:** one dataset x one session x one replicate. The session's data of all subjects of the dataset are
  treated exactly as session 1 in v4.6: population models are trained on that same session of the other subjects
  (cross-subject cross-validation within the dataset, `dev_evaluation.run_frozen_evaluation`; TSMNet per fold as in
  `unit46.py`), and the arms of section 4 are computed on the test subject's data of that session. No information from
  another session of the test subject is used: every session is an independent cold start.
- **Replicates: 10.** Replicate 1 = the default partition and fold seeds (`CONFIG["V43"]["replicates"][0]`); replicates 2
  and 3 = `CONFIG["V43"]["replicates"][1:3]` (partition seeds 101 and 202, seed bases 1042 and 2042); replicates 4 to 10 =
  partition seed 101 x (r - 1) and seed base 1000 x (r - 1) + 42 (303/3042 ... 909/9042).
- **Comparator system (descriptive only):** FBCSP + TS-LDA + EEGNet-DANN, computed in the same units.
- **Stage V.** Before the first evaluation unit, v4.1 Stage B of BNCI2014_001 is recomputed with the weight cache off and must
  equal v4.1; otherwise the run stops.

## 3. Data

### 3.1 Environments

- **Data environment** (`eeg_data`): MOABB pinned to commit `bed9f0fa1b9c4d3f71c7f2ddb22e4e44383211b5` (used only for the
  loader equivalence check, section 3.4, and the secondary family, section 7); MNE >= 1.13 and < 1.14; mne-bids and the
  download tool with their versions recorded in the manifest. The build stops if MOABB is not the pinned commit.
- **Analysis environment** (Anaconda `base`): the environment of the v4.6 run. It reads npz files only.

### 3.2 Datasets (declared; no discovery)

| Dataset (label) | Source, pinned version | Subjects | Sessions | L/R trials per session (documented) |
|---|---|---|---|---|
| XEnvGraz | OpenNeuro ds007221 1.0.3 (DOI 10.18112/openneuro.ds007221.v1.0.3, CC0), sub-01..14, `task-graz` runs | 14 | 2 | 120 (140 with 7 runs: sub-04 ses-02, sub-13 ses-01) |
| XEnvHybridGraz | ds007221 1.0.3, sub-37..84, offline Graz-condition runs (`acq-graz`); online runs not used | 48 (37 Hybrid + 11 Hybrid-online) | 2 | 80 (79: sub-48 ses-01) |
| Ma2022 | figshare 10.6084/m9.figshare.19228725 version 1 (06.08.2022, CC BY 4.0), per-session EDF files with their `events.tsv` | 25 | 5 | 100 recorded, 74-100 retained by the authors |

- **Classes:** left hand and right hand only (ds007221 Graz runs also hold feet and rest trials: dropped).
- **Declared features (no exclusion follows from them):**
  - ds007221: 1000 Hz, nose reference, 50 Hz acquisition notch; the two sessions are two environments (simulated ward,
    shielded lab), order counterbalanced, chronological order not in `recordings.tsv`. The Hybrid sessions also hold
    SSMVEP, video and SSVideo conditions (not used). Both ds007221 datasets come from one lab and one cap: they are not
    independent samples of labs.
  - Ma2022: the authors released band-pass filtered data (0.5-40 Hz) with bad trials removed; the EDF of a session appears
    to hold only the 4 s imagery epochs of its trials, back to back (inferred from file sizes; the probe audit and the MAT
    cross-check test it). Versions 2 and 3 of the figshare record pack the data in password-protected
    archives; version 1 publishes the same files unpacked under CC BY 4.0 and is used as published. Same lab as Yang2025
    (used in v4.2/v4.3).
- **Imagery interval (start = t0):**
  - ds007221: t0 = the `events.tsv` onset of the trial, read as the task onset. Reason: the README describes the authors'
    derivatives as epoched from -2 to 4 s relative to task onset, and the authors' configurations analyse samples 2-6 s of
    those epochs, i.e. 0-4 s after task onset. Not proven from the raw files; declared (section 6, item 8 reports the
    time course).
  - Ma2022: t0 = the onset of the imagery epoch in `events.tsv`.
- **Data preparation (as every earlier checkpoint):** band-pass 1-40 Hz (IIR, as MOABB `LeftRightImagery` at the pinned
  commit) on the continuous run, epochs from t0, resampled to 160 Hz, window 0.5-4.0 s after t0; the 21-channel sensorimotor
  grid (the ones present, in grid order); microvolts; float32; label 1 = right hand. Non-EEG channels stored as EEG in
  ds007221 (HEO, VEO, EKG, EMG, Trigger) are never picked.

### 3.3 Download

- Only the files needed: the Graz-condition runs of the listed subjects and sessions with their sidecars (ds007221, about
  38 GB estimated from the sub-01 and sub-37 listings, not measured for every subject), the 125 per-session EDF files and
  `events.tsv` of Ma2022 (about 0.74 GB), and the Ma2022 MAT file of the probe session (cross-check, section 3.4).
- Every file is checked against the pinned listing (size; MD5 where figshare gives one) before it is read. Files go to
  `D:\ProjectEEG_data\raw` (configurable). One subject at a time; a subject's raw files are deleted after its npz is written.

### 3.4 Rules (applied in this order)

1. **Loader equivalence (before any v4.7 file is downloaded).** The v4.7 raw-to-epochs function, applied to the raw runs that
   MOABB returns for BNCI2014_001 subject 1 (seen data) with MOABB's events and interval, must reproduce that subject's rows
   of the BNCI2014_001 checkpoint within 0.001 SD (maximum absolute difference). Otherwise the build stops.
2. **Release check.** The pinned file listing must contain every needed file; a missing file excludes the subject-session
   (recorded); more than 10% of a dataset's subject-sessions missing stops the build for the dataset.
3. **Probe** (the first subject of each dataset, first session):
   - Channels: at least 11 of the 21 grid channels, including C3, Cz and C4, by the names in the file header (checked
     against `channels.tsv`).
   - Sampling rate as documented (ds007221 1000 Hz; Ma2022 250 Hz). Microvolt scale: the v4.4 check
     (`ensure_microvolt_scale`).
   - Event audit: left- and right-hand codes present; per run the counts of `recordings.tsv` (ds007221) within 10%; onsets
     increasing and at least 4.0 s apart (imagery windows do not overlap).
   - Ma2022 cross-check: the probe session's EDF epochs and the MAT trials of the same session agree (same trial count and
     labels; signal difference within the EDF quantisation, at most 1% of the channel SD).
   - A dataset that fails a probe audit is excluded with the reason. A probe subject that cannot be loaded in 2 attempts
     per run, over 2 runs, excludes the dataset as "build failed" (v4.4 rule).
4. **Per subject-session:**
   - Trial count within 10% of the documentation (ds007221: `recordings.tsv`; Ma2022: range 67-110, as v4.4/v4.6); more
     than 10% of a dataset's subject-sessions outside it stops the build for the dataset.
   - Usable session: at least 60 left/right trials, both classes, and the protocol C minimum (section 4). A subject with
     no usable session is excluded with the reason.
   - Load failures: a subject that cannot be built in 4 attempts stops the build for the dataset (it is not excluded).
5. **Dataset rule.** A dataset is included with at least 10 subjects that have at least one usable session.
6. **Stops.** A rule that stops the build for a dataset records it as stopped, with the reason; the build goes on with the
   next dataset; the exit code is 2. The analysis does not start while any dataset is stopped or pending. A stop is resolved
   only by a declared deviation.

### 3.5 Trial order and the test set

- **O1, loader review** (static, declared): trials are taken in onset order within a run and runs in run order (ds007221:
  run number; Ma2022: one file per session). O1 passes for all three.
- **O2, runs test** on the stored labels of every usable subject-session (Wald-Wolfowitz); a dataset passes if the median z
  over its subject-sessions is at least -3 (as v4.4 and v4.6). Note: the one Hybrid run read before the freeze shows long
  same-class runs; whether the dataset passes is not known.
- **Test set:** the included datasets that pass O1 and O2, computed from the labels in the build, before any evaluation, and
  recorded in the manifest. An included dataset that fails O2 is evaluated and reported descriptively.

### 3.6 Manifest and lock

- `data/v47_manifest.json` records every dataset (status, reason, audits), every subject-session (status, counts, SHA-256 of
  its npz and of its source files), the O2 values, the test set, the pinned versions and listings, the plan hash, the
  settings hash, the MOABB commit and the package versions. Its own hash is recomputed by the analysis; a manifest edited by
  hand is refused.
- The first evaluation writes `results/logs/v47_lock.json` (manifest, plan, settings, frozen hashes, code release, unit
  keys). A later run with any of them different is refused; results are never overwritten.

## 4. Outcomes

- **Split of each session** (protocol C of v4.3, as v4.4-v4.6): the balanced first 20 trials (10 per class) are the
  calibration block; the trials after the block are evaluated one by one, causally. A session needs at least 20 evaluation
  trials and 5 per class after the block; otherwise it is not usable (recorded).
- **Per subject, session and replicate:** balanced accuracy of the system on the evaluation trials;
  D1 = 100 x (BAcc ZS_CTTEA - BAcc FT_New); D2 = 100 x (BAcc ZS_CTTEA - BAcc ZS_Static).
- **Subject value:** the mean over the replicates within each usable session, then the mean over the subject's usable
  sessions (each session weighs equally).
- **Dataset estimate:** the mean over its subjects. **Primary statistic:** the mean of the dataset means (equal weights).
- **Completeness gate** (before any test): no unit failed; every usable subject-session has all 6 systems x 3 arms with a
  finite balanced accuracy and Brier score in all 10 replicates; TSMNet's smallest eigenvalue is at least 0.9 x 1e-4 in
  every fold. Otherwise the analysis stops before any test.

## 5. Tests

- **H1.** One-sided sign-flip test of the mean of dataset means of D1 + 0.5: the signs of the shifted subject values are
  flipped at random (100,000 flips, seed 4701), the dataset means and their mean are recomputed, p = (1 + number of flipped
  statistics >= the observed one) / 100,001. H1 is rejected if p <= 0.025 (`stats.signflip_test`, as v4.4 and v4.6).
- **H2.** Only if H1 is rejected (fixed sequence): the same test on D2 (no shift), seed 4702, rejected if p <= 0.025. If H1
  is not rejected, H2 is "not tested" and its estimate is reported descriptively.
- **Too few datasets.** A test needs at least 2 datasets in the test set; otherwise "not tested (fewer than 2 datasets)".
- **Reported with each test:** estimate with 95% interval (normal approximation, conditional on the datasets), K, N, the
  DerSimonian-Laird estimate with the HKSJ 95% interval (q floored at 1, as frozen) and the 95% prediction interval
  (descriptive), the development estimate and the ratio to it, the shares of subjects with D below -2 pp and above +2 pp
  (subject values rounded to 1e-9 pp before counting).

## 6. Descriptive analyses (no further confirmatory claims)

1. **Arms:** BAcc and Brier of every arm for FBCSP, TS-LDA, EEGNet-DANN, TSMNet, the system and the comparator: mean of
   dataset means and per dataset.
2. **By session:** D1 and D2 on the first session only (ses-01 as labelled; chronological where `scans.tsv` gives
   acquisition times) and on each session separately; per environment for ds007221 where the documentation gives it.
3. **Harm:** shares below -2 pp for D1 and D2, pooled and per dataset.
4. **Sensitivity of the H1/H2 estimates:** subject-weighted mean; leave one dataset out; without Ma2022 (authors'
   preprocessing); Hybrid and Hybrid-online as two datasets; with the datasets that fail O2 added.
5. **System against comparator** in every arm (descriptive).
6. **Development comparison:** the v4.7 estimates next to section 1.
7. **TSMNet diagnostics per fold** (as v4.6 section 6, item 7).
8. **Timing check of ds007221:** mu (8-13 Hz) and beta (13-30 Hz) power over C3 and C4 relative to the 1 s before t0,
   averaged over all left/right trials, from -2 to +6 s around t0 (reported, no rule).
9. **Subjects:** per dataset and session, subjects built, usable, evaluated; calibration block length and runs-test z.

## 7. Secondary family (descriptive only; separate command; not needed for the primary report)

Held-out later sessions of seen subjects, built with the pinned MOABB and the v4.6 rules: Yang2025 session 2, Kumar2024
session 3, Zhou2020 session 3, Farabbi2020 session 3. Evaluated as in sections 2 and 4 (each session an independent cold
start, population models from the same session of the other subjects). Reported with intervals, no test. If not run by the
time of the primary report, they are reported as "not run".

## 8. Power (informative; normal approximation)

Assumptions: within-dataset subject SD of D1 for one session with 3 replicates 2.2 pp (3.0 pessimistic); half of that
variance is replicate noise and sessions are independent (v4.6 development data: between-session correlation -0.15, N 89);
between-dataset SD tau 0.5 or 1.0 pp (development estimate 0); K 3 (14, 48, 25 subjects with 2, 2, 5 sessions).

| True D1 | K 3, SD 2.2 | K 3, SD 3.0 | K 2 (no Ma2022), SD 2.2 |
|---|---|---|---|
| 0 | 0.65-0.76 | 0.58-0.65 | 0.57-0.62 |
| +0.37 (0.5 x development) | 0.84-0.97 | 0.79-0.93 | 0.75-0.89 |
| +0.64 (0.86 x development) | 0.93-1.00 | 0.90-0.99 | 0.85-0.97 |

Reading: the term tau^2/K does not shrink with sessions or replicates. A rejection rests on three datasets, two of them
from one lab.

## 9. Reported regardless of outcome

The manifest with every dataset, subject and session and its status and reason; the loader equivalence check, the audits,
Stage V, the completeness gate, both tests with their estimates, all descriptive tables and the secondary family (or "not
run"). Small and negative results are reported in the same way as positive ones.

## 10. Run steps

1. Smoke test (analysis environment): `python code/main.py --v47 --smoke` (stand-in data from imported checkpoints; writes
   only into `results_smoke/`; also measures run time).
2. Build (data environment): `python code/main.py --v47-build` (loader equivalence first; resumable).
3. Analysis (analysis environment): `python code/main.py --v47`: frozen hashes, manifest, Stage V, lock, units (datasets x
   sessions x 10 replicates), completeness gate, tests, descriptive analyses, report and results zip.
4. Secondary family (optional, later): `--v47-secondary-build`, then `--v47-secondary`.

## 11. Deviations

- No change to sections 3-5 after the freeze.
- Technical fixes (downloads, file handling, messages) that cannot change an included dataset's numbers are allowed and
  logged in `docs/CHANGELOG.md` with their reason, before the lock if they touch data preparation.
- Any other change, including the resolution of a stop, is reported as a declared deviation next to the result it could
  affect.

## 12. Implementation details fixed at the freeze (release 4.7.0)

Sections 1-11 are the plan as drafted. This section fixes the details the code needs and the draft leaves open. Each is
decided before any v4.7 data file is read.

1. **Raw-to-epochs function** (`code/loaders47.py`, `raw_to_epochs`; the same for every dataset and for the equivalence
   check). It repeats MOABB `LeftRightImagery` at the pinned commit step by step with MNE: of the raw's annotations only
   those whose description starts with "bad" or equals "edge boundary" are kept (what MOABB's `SetRawAnnotations` keeps;
   they split the filter and reject epochs as in MOABB); `raw.filter(1, 40, method="iir", picks="data")` (MNE's default IIR,
   zero phase); `mne.Epochs` from interval start to interval end after the event (baseline none, projections off,
   `reject_by_annotation=True`, `event_repeated="drop"`), the grid channels in grid order; `epochs.resample(160)` with MNE's
   defaults, keeping at most round(end x 160) - round(start x 160) + 1 samples (MOABB `_ResampleInWindow`); x 1e6
   (microvolts); then the window of `data_io._moabb_subject_arrays` (samples round(0.5 x 160) to round(4.0 x 160) after
   the interval start); float32; label 1 = right hand.
2. **Intervals.** ds007221: 0 to 4.0 s after the `events.tsv` onset. Ma2022: 0 to 4 - 1/250 s, the 1000 stored samples of a
   trial, as MOABB's Ma2022 loader (an end of 4.0 s would take one sample of the next trial and drop the last trial).
   BNCI2014_001 (equivalence check only): MOABB's events and interval.
3. **ds007221 reading.** `mne.io.read_raw_brainvision` of each needed run (preloaded); HEO, VEO, EKG, EMG and Trigger are
   set to type misc. Events from the run's `events.tsv` (column `sample` plus the raw's first sample; label from
   `trial_type`, left_hand / right_hand; feet and rest dropped). Rows that repeat a row exactly (same sample and label) are
   collapsed to one and their number is recorded (the Hybrid-online `events.tsv` read before the freeze lists every marker
   twice). Needed runs = the `recordings.tsv` rows of the subject-session with task graz (sub-01..14) or acquisition graz
   (sub-37..84, task hybrid or hybridonline); acquisition grazonline is not used. Trials are taken run by run in run
   number order, in onset order within a run.
4. **Documented counts.** ds007221: a run's documented left/right count = its `recordings.tsv` trial_count x (number of
   left/right event types) / (number of its event types), e.g. 40 x 2/4 = 20 for a Graz run; a subject-session's documented
   count = the sum over its needed runs. The probe's per-run audit compares a run's events (all its classes, after
   collapsing duplicates) with its trial_count. "Within 10%" means |found - documented| <= 0.10 x documented. Ma2022: 67 to
   110 left/right trials per session, inclusive.
5. **Ma2022 reading.** The EDF is read by the project's own reader (`loaders47.read_edf`: EDF header, digital-to-physical
   scaling per channel, the "EDF Annotations" signal ignored), so that blank calibration fields of an unused channel do not
   stop the reading; a grid channel without valid calibration makes the session not usable (recorded). An "EDGE boundary"
   annotation is placed at every trial onset after the first, as MOABB's Ma2022 loader does, so the filter does not cross
   the joins between stored trials. Label from `trial_type` (left_hand / right_hand, or left / right), else from `value`
   (1 = left hand, 2 = right hand, the authors' sidecar; a numeric `trial_type` is read the same way); the onset from
   `onset`, else `sample` / 250. Trial k starts at sample round(onset_k x 250) if every trial
   window lies inside the file without overlap; otherwise, if the file holds exactly 1000 samples per event, trial k is the
   k-th stored 4 s window in onset order (recorded as "consecutive windows"); otherwise the event audit fails.
6. **MAT cross-check** (probe session of Ma2022). The data array is the only numeric 3-D array of the MAT file with one
   axis of the trial count, one of 1000 samples and one of the EDF's channel count; the labels are the only numeric vector of
   the trial count with two distinct values, read as 1/2 or 0/1 = left/right. Pass: same trial count, labels equal, and for
   every grid channel max |EDF - MAT| <= 0.01 x SD of the MAT channel, both in microvolts (MAT values with a median SD below
   1e-2 are read as volts); the EDF quantisation step is recorded. Not found, ambiguous or different: the probe audit fails.
7. **Channels.** The dataset's channels are the grid channels of the probe subject's first session (names normalised by
   `data_io.normalize_channel_name`); every grid channel of the header must be listed in `channels.tsv` (ds007221: the
   run's; Ma2022: `task-motorimagery_channels.tsv`). A later subject-session without one of the dataset's channels is not
   usable (recorded). The sampling rate must equal the documented one exactly. A channel, sampling-rate or event problem
   in a session other than the probe's makes that session not usable (recorded); at the probe it excludes the dataset
   (section 3.4, item 3).
8. **Event audit details.** "Onsets increasing and at least 4.0 s apart" is checked on consecutive events of a run (all its
   classes, after collapsing duplicates; Ma2022 on the EDF timeline) with a tolerance of half a sample.
9. **Protocol C minimum in the build** (`build47.protocol_c_check`): computed from the stored labels exactly as
   `evaluation.split_subject_trials` and `online_alignment.causal_split` (a test checks that both give the same result).
   The analysis records the same split for every subject-session.
10. **Pinned listings and downloads.** ds007221: the file list of snapshot 1.0.3 from the OpenNeuro API; Ma2022: the file
    list of version 1 from the figshare API. Each listing is saved under `data/v47_listings/` and its SHA-256 is recorded in
    the manifest; a later build must find the same listing. Files are fetched with Python's `urllib` from the listing's URL
    and accepted only if the size equals the listing's (Ma2022: also the MD5 of the listing; ds007221: also the MD5 of the
    server's ETag where the ETag is a plain MD5). A size that differs from the listing is accepted only when the server's
    Content-Length and plain-MD5 ETag both confirm the file; this is recorded per file (the OpenNeuro API sizes are known
    to differ from the server's at times). A refused or interrupted file counts as a load failure of the subject.
11. **Order of work.** `--v47-import` (copies the BNCI2014_001 checkpoint for the equivalence check, Stage V and the smoke
    test from an earlier project folder; hash-checked) comes before the smoke test and the build. Subjects are built in
    ascending subject number; the probe subject is the first subject whose first session is in the listing.
12. **Stored data.** One npz per usable subject-session under `data/v47/<dataset>/` (X, y, run, onset, channel names), with
    its SHA-256 and the SHA-256 of its source files in the manifest. A session's data in a unit are the usable
    subject-sessions of that session, in ascending subject number.
13. **Timing check** (section 6, item 8): computed in the build, before the raw files are deleted, for every usable
    ds007221 subject-session: C3 and C4 band-passed (MNE IIR as item 1) to 8-13 and 13-30 Hz, epochs -2 to +6 s around t0
    (left/right trials), power averaged over trials in 0.25 s bins, in dB relative to the mean of -1 to 0 s. Stored in one
    file per dataset with its SHA-256 in the manifest.
14. **First session** (section 6, item 2): ses-01, or the session with the earlier `acq_time` in `scans.tsv` when both
    sessions of the subject have one.
15. **Secondary family** (section 7): implemented in a later release (a technical addition, section 11; it cannot change a
    primary number); until then the report states "not run".
