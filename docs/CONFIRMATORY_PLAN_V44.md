# ProjectEEG v4.4: confirmatory plan (frozen 2026-10-30, before any pool c data are downloaded)

This plan is checked by hash at every start of the v4.4 code (`config.CONFIRMATORY_PLAN_V44_HASH`). Any change after this date is a declared deviation (section 10).

## 1. Question

v4.3 (development pools, code release 4.3.1, which governs) chose the deployed system and one primary hypothesis by fixed rules (D1–D4):
- **D1:** online alignment during the session (CausalTTEA) is part of the system (HKSJ lower bound of C2 +0.11 pp).
- **D2:** the full EEGNet-DANN is kept.
- **D3:** the safety gate is kept, as a secondary component.
- **D4:** the primary hypothesis is "the 20 calibration labels improve EEGNet-DANN" (S1 prediction-interval lower bound +0.07 pp, the highest of the systems).

v4.4 tests this once, on motor-imagery datasets this project has never used (pool c):

- **H1 (primary).** For EEGNet-DANN under protocol S (the v4.1 split), fine-tuning on the 20 calibration trials raises balanced accuracy compared with zero-shot use: Δ = FT − ZS > 0.
- **H2 (key secondary, tested only if H1 is rejected).** For the master ensemble under protocol C (strict causal split), zero-shot use with CausalTTEA beats static zero-shot use: C2 = ZS-CausalTTEA − ZS-static > 0, on the pool c datasets that pass the order audit (H2 set).

Inference is conditional on the pool c datasets: a rejection means a gain on average for the subjects of these datasets, not for every dataset.

## 2. System (unchanged from v4.3.1)

- **Code.** Every evaluation unit calls `dev_evaluation.dev_unit`, the v4.3.1 unit function, with protocol C on and without the budget and the simplified network.
- **Files that must equal v4.3.1, checked at start.**
  - `models.py` (4a0e30aa80).
  - `evaluation.py` (b62ffe4362; with the probability clip undone, the v4.1 hash caca4f2b24).
  - `ensemble.py` (4f573d21d4), `online_alignment.py`, `dev_evaluation.py`.
  - The pipeline settings (d0bfcb768391) and `CONFIG["V43"]` (0231d8cd75c6).
- **Replicates.** 3 cross-validation replicates with the v4.3 seeds:
  - replicate 1: the v4.1 Stage B partition;
  - replicates 2 and 3: partition seeds 101 and 202.
- **Data preparation** as for every earlier checkpoint:
  - MOABB `LeftRightImagery`, 1–40 Hz, resampled to 160 Hz;
  - window 0.5–4.0 s after the start of the dataset's MOABB imagery interval;
  - the sensorimotor grid of 21 channels (the ones present);
  - first session only;
  - label 1 = right hand.
- **Calibration trials:** the first 10 trials of each class.
- **Stage V.** Before any pool c evaluation, v4.1 Stage B of BNCI2014_001 is recomputed with the weight cache off and must equal v4.1. If it does not, the run stops.

## 3. Data

### 3.1 Two environments

- **Data environment.** It builds the pool c checkpoints. MOABB is pinned to commit `bed9f0fa1b9c4d3f71c7f2ddb22e4e44383211b5` (develop, 2026-10-29, version string 1.8.0; there is no release after 1.7.2). It uses MNE ≥ 1.13 and < 1.14, as that commit requires. The installed commit and all versions are recorded in the manifest. The build stops if the installed MOABB is not this commit.
- **Analysis environment.** The v4.3.1 environment, unchanged. It reads the checkpoints (npz) only.

### 3.2 Data-environment check (before any pool c download)

- **What is rebuilt.** The data environment rebuilds subjects 1 and 2 of Weibo2014 and of Brandl2020 with the build code of section 3.5. It compares them with the same subjects in the v4.2 checkpoints.
- **Pass:** for every subject, identical arrays; or equal shape, labels and channel order with a largest absolute difference of at most 0.001 × the standard deviation of that subject's v4.2 data (numerical noise of a newer MNE).
- **Fail:** the build stops before any pool c download, and the comparison table is reported.

### 3.3 Candidates

- **Discovery.** The declared candidates below, plus every dataset that MOABB's `dataset_search` returns at the pinned commit with:
  - paradigm imagery;
  - both `left_hand` and `right_hand` events;
  - at least 10 subjects.

  The 12 datasets already used (Cho2017, Dreyer2023, Lee2019_MI, Liu2024, PhysionetMI, Shin2017A, BNCI2014_001, Weibo2014, Stieger2021, Brandl2020, Yang2025, Forenzo2023), their subsets and their aliases are removed.
- **Declared primary candidates (9):** Kumar2024, Ma2022, Batista2022, Farabbi2020, Leeuwis2021, Pan2023, Pan2025, Wang2025, Zhou2020.
  - Zhou2020 was excluded in v4.2 for generic channel names. The pinned MOABB names its channels from the authors' documentation (readme and `MI_dataset.py` of the original deposit), which is the condition stated in the v4.3 decisions.
- **Declared stress candidate (descriptive only):** Alawieh2025. It has 25 able-bodied participants and 2 with spinal cord injury, in a spinal-stimulation study.
- **Declared exclusions (no download):**

| Dataset | Reason |
|---|---|
| Vagaja2023 | 40 left/right trials (one run) |
| MIMED2024 | 14-channel headset: 2 grid channels, no C3/Cz/C4 |
| Kodera2023 | 9 channels |
| Shin2022 | channels unnamed (EEG1–EEG16); BCI2000 reader not in MOABB's dependencies |
| GrosseWentrup2009 | channels numbered 1–128 (0 grid channels, as in v4.2) |
| Jia2019 | stroke patients; channels unnamed (Ch1–Ch63); left and right trials stored as separate blocks |
| Wairagkar2018 | 3 grid channels (v4.2 probe) |
| Chang2025 | 20 left/right trials per session |
| GuttmannFlury2025_MI | 40 trials per session |
| GuttmannFlury2025_ME | executed movements |
| HefmiIch2025 | 30 trials per session; 20 of 37 participants are patients |
| Schirrmeister2017 | executed movements |
| BNCI2022_001 | joystick-controlled drone flight, not discrete cued imagery |
| Wang2026 | the loader drops trials shorter than 5 s (trial selection related to performance); trial count not documented; 0 trials in v4.2 |
| Forenzo2024 | removed from MOABB (continuous pursuit) |

Any other dataset found by the discovery is probed under the same rules.

### 3.4 Rules (rules v2 plus the v4.3 additions, applied in this order)

1. **Metadata.** Imagery, left- and right-hand classes, at least 10 subjects, never used.
2. **Probe** (the first subject of MOABB's subject list).
   - **Channels:** at least 11 of the 21 grid channels, with C3, Cz and C4.
   - **Trials:** at least 60 left/right trials in session 1.
   - **Load failures:** a subject that cannot be loaded in 2 attempts per run, over 2 runs, counts as "build failed", as in v4.2.1.
3. **Event audit** (probe subject, session 1).
   - **F1:** no two class events share an onset.
   - **Count:** the number of left/right trials must lie in the declared range:

| Dataset | Documented session-1 left/right trials | Accepted range |
|---|---|---|
| Kumar2024 | 80 (4 runs × 20) | 72–88 (±10%) |
| Ma2022 | 74–100 (after the authors' segment rejection) | 67–110 |
| Batista2022 | not documented | count not checked |
| Farabbi2020 | 160 (4 runs × 40) | 144–176 |
| Leeuwis2021 | 160 (4 runs × 40) | 144–176 |
| Pan2023 | 120 | 108–132 |
| Pan2025 | about 180, documented as variable | 135–225 (±25%) |
| Wang2025 | 200 (120 calibration + 80 feedback) | 180–220 |
| Zhou2020 | about 120 (about 6 runs × 20) | 90–150 (±25%) |
| Alawieh2025 | 60–80 (3–4 runs × 20) | 54–88 |
| others | not documented | count not checked |

   A dataset that fails the event audit goes to the stress stratum.

4. **Trial-duration rule.** For the probe subject's session-1 class events, a trial's duration is measured as:
   - the class events' own annotation durations, when these vary (range above 0.5 s). Constant durations are a cue display time, not a trial length; else
   - the time from the class event to the next end-of-trial marker before the next class event in the same run: BioSig 897 (hit) or 898 (miss), or a description containing "trial_end", "trialend" or "end_of_trial".

   **The rule:**
   - If at least half of the class events have a measured duration, at least 80% of them must last until the end of the analysis window (interval start + 4.0 s). Otherwise the dataset goes to the stress stratum.
   - If fewer than half have one, the trials are treated as fixed-length, as documented. The measurement is reported for every candidate.
5. **Build, subject rule and dataset rule.**
   - **Subject rule:** a subject is included with at least 60 left/right trials in session 1 and both classes present.
   - **Dataset rule:** a dataset is included with at least 10 included subjects.
6. **Population.** Healthy adults for the primary pool. Alawieh2025 goes to the stress stratum.

### 3.5 Build

- **Order.** Candidates are built one at a time: primary candidates in the declared order, then discovered ones, then stress candidates.
- **Per subject.** Each subject's epochs are saved to a staging folder. The files that this subject's download created are then deleted; for Kumar2024, a single archive for all subjects, they are deleted after its last subject.
- **Disk.** The build stops cleanly when the free disk space is below the next step's need. Every step is resumable.
- **Download provider.** MOABB's `auto` provider: NEMAR's byte-identical copy of the original files when the dataset has one, otherwise the original host.
- **Manifest.** `data/v44_manifest.json` records every candidate (status, reason, numbers, audits), the SHA-256 of each checkpoint, the MOABB commit and the package versions.

### 3.6 Trial order and the H2 set

- **O1, loader review** (static, declared). All candidates keep the recording order of trials within a run. Batista2022 orders its runs by condition name; its conditions were separate runs, so no trials are regrouped across runs. O1 passes for all candidates.
- **O2, runs test.** For each included subject's label sequence, a Wald-Wolfowitz runs test. A dataset passes if the median z over its subjects is at least −3.
- **H2 set.** The primary datasets that pass O1 and O2. It is computed from the labels only, before any evaluation, and written once to `data/v44_pools.json`.
- **Protocol C** is run for the H2 set and for stress datasets that pass O2.

### 3.7 Lock

The first evaluation writes `results/logs/v44_lock.json`, holding the manifest hash and the plan hash. A later run (a resume) must have the same manifest and plan, or it is refused.

## 4. Outcomes

- **Per subject and replicate:**
  - **H1:** Δ = 100 × (FT − ZS balanced accuracy) of EEGNet-DANN, protocol S.
  - **H2:** C2 = 100 × (ZS-CausalTTEA − ZS-static balanced accuracy) of the master ensemble, protocol C. It is computed for subjects included in protocol C (at least 20 evaluation trials after the calibration block, at least 5 per class).
- **Per subject:** the mean over the replicates in which the subject has a value.
- **Dataset estimate:** the mean over its subjects.
- **Primary statistic:** the mean of the dataset means (equal dataset weights).

## 5. Tests

- **H1.** A one-sided sign-flip test of the mean of dataset means: the signs of the subject outcomes are flipped at random (100,000 flips, seed 4404), and the dataset means and their mean are recomputed. H1 is rejected if p ≤ 0.025.
- **H2.** Tested only if H1 is rejected (fixed sequence): the same test on the H2 set (seed 4405), rejected if p ≤ 0.025. If H1 is not rejected, H2 is "not tested", and its estimate is reported descriptively.
- **Too few datasets.** A test needs at least 2 datasets; with fewer it is "not tested (fewer than 2 datasets)".
- **Reported with each test:**
  - the estimate with its 95% confidence interval (normal approximation, conditional on the datasets, as in v4.2);
  - K, N;
  - the reading against the smallest effect of interest of 2 pp (as in v4.2).

## 6. Descriptive and secondary analyses (no further confirmatory claims)

1. **S1 for all systems:**
   - FBCSP, TS-LDA, EEGNet-DANN;
   - Ensemble FBCSP+DANN, Ensemble FBCSP+TS+DANN;
   - Master ensemble, FBCSP gated, TS-LDA gated.

   Each with the mean of dataset means, random effects (HKSJ interval, I², prediction interval), and the shares of subjects gaining or losing more than 2 pp.
2. **C1–C5** for FBCSP, TS-LDA, EEGNet-DANN and the master ensemble on the H2 set:
   - C1 = FT-static − ZS-static;
   - C2 = ZS-CausalTTEA − ZS-static;
   - C3 = FT-CausalTTEA − ZS-CausalTTEA;
   - C4 = ZS-CausalTTEA − FT-static;
   - C5 = FT-CausalTTEA − FT-static.
3. **The deployed system's absolute accuracy.**
   - Master ensemble ZS and FT (protocol S).
   - ZS-static, FT-static, ZS-CausalTTEA and FT-CausalTTEA (protocol C).
4. **Harm.** The share of subjects losing more than 2 pp, with and without the safety gate (FBCSP, TS-LDA).
5. **Sensitivity analyses for the H1 and H2 estimates:**
   - subject-weighted mean;
   - without the datasets with only 11 grid channels;
   - leave one dataset out.
6. **Label-direction check.** The calibration mu and beta lateralisation contrast per dataset. It is reported only.
7. **Development comparison.** The pool c estimates next to the v4.3.1 pool a estimates (S1 EEGNet-DANN +0.63 pp, C2 master ensemble +0.97 pp).
8. **Stress stratum.** Alawieh2025, and pool c datasets sent there by the event audit or the duration rule. They get items 1–4 with 1 replicate, descriptive only.

## 7. Power (informative; the design lever is K, so every eligible dataset is admitted)

**Assumptions.**
- **Effects.** The pool a development estimates shrunk to 50% or 70%. v4.1 → v4.2 kept 24–118% of development estimates, with a median of 86%; 70% is the planning value, 50% the pessimistic one.
- **SDs** (per subject, within dataset): 1.8 pp for EEGNet-DANN S1 and 2.8 pp for master C2, the upper middle of the pool a datasets.
- **Approximation:** normal, one-sided α 0.025.

| Hypothesis | Effect | All 9 qualify (N 189) | 6 qualify (N 138) | 4 qualify (N 112) |
|---|---|---|---|---|
| H1 EEGNet-DANN S1 | ×0.5 = 0.31 pp | 0.57 | 0.48 | 0.38 |
| H1 EEGNet-DANN S1 | ×0.7 = 0.44 pp | 0.85 | 0.76 | 0.64 |
| H2 master C2, unconditional | ×0.5 = 0.48 pp | 0.57 | 0.47 | 0.38 |
| H2 master C2, unconditional | ×0.7 = 0.68 pp | 0.84 | 0.75 | 0.64 |
| H1 and H2 both rejected (fixed sequence, independent tests) | ×0.7 | 0.72 | 0.57 | 0.41 |

**Reading.**
- **H1.** It has good power only if pool c keeps about 70% of the development effect.
- **A non-rejection.** It will often leave the question open rather than show no effect. The 95% interval and the 2 pp reading are reported for that reason.

## 8. Reported regardless of outcome

- The manifest: every candidate with its status and reason.
- The audits, Stage V, and both tests with their estimates.
- All descriptive tables and the sensitivity analyses.

Small and negative results are reported in the same way as positive ones.

## 9. Run steps

1. **Data environment:** `python code/main.py --v44-build`. It runs the environment check, the data-environment check, discovery, then probe, audits, build and manifest for each candidate. It is resumable.
2. **Analysis environment:** `python code/main.py`. It runs, in order:
   - the plan and code hashes;
   - the manifest and checkpoint SHA-256;
   - the H2 set (written once);
   - Stage V;
   - the lock;
   - the evaluation units;
   - the tests, the descriptive analyses, the report and the results zip.

## 10. Deviations

- **No change to the rules or tests after the freeze.** The rules of section 3, the outcomes of section 4 and the tests of section 5 are not changed after this date.
- **Technical fixes** (downloads, file handling) that cannot change an included dataset's numbers are allowed. Each is logged in `docs/CHANGELOG.md` with its reason, and before the lock if it touches data preparation.
- **Any other change** is reported as a deviation next to the result it could affect.
