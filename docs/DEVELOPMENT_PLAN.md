# ProjectEEG v4.3 - development plan

Written on 2026-10-29, after the v4.2 results and before any v4.3 result.

**How the plan is fixed.**
- Every v4.3 run checks the SHA-256 of this file against the value stored in `code/config.py` and stops if it differs.
- The settings in `CONFIG["V43"]` have their own hash, checked the same way.
- The decisions in section 5 are applied mechanically by the report.

## 1. What v4.3 is for

**What v4.2 showed.**
- **Labels add little.** In v4.2 (5 new datasets, 162 subjects), the labels of 20 calibration trials improved every model by less than 2 pp. The gain ranged from +0.43 pp (FBCSP, not confirmed) to +1.16 pp (TS-LDA, descriptive).
- **The model matters more.** The choice of model changed accuracy far more: by 6.3 pp on average within a dataset.

**The questions v4.3 asks.**
1. **Main question.** Can unlabelled alignment during the session replace, or add to, the 20 calibration labels? The method is causal online Euclidean alignment ("CausalTTEA").
2. **The deployed system.** What does the master ensemble (the system one would deploy) achieve, with and without labels?
3. **Simplification.** Can EEGNet-DANN be simplified without losing accuracy?
4. **Harm (secondary).** Does a calibration safety gate reduce the number of subjects harmed by calibration?

**What kind of evidence this is.**
- v4.3 is a development study on datasets this project has used before.
- Its results are development evidence, not confirmation.
- By the rules of section 5, they fix the system and the single primary hypothesis of the confirmatory v4.4 study on unused datasets.

## 2. Datasets and pools

### 2.1 Eligibility rules from v4.3 on (rules v2)

- **Subjects:** at least 10.
- **Trials:** at least 60 left/right trials in the first session (20 calibration + at least 40 evaluation trials).
- **Channels:** at least 11 of the 21 grid channels, with C3, Cz and C4 all present. Standard 32-channel caps give exactly 11 grid positions, covering both hemispheres.
- **Task:** motor imagery with discrete, cued trials (see 2.3 for Forenzo2023).
- **Population:** healthy adults for the development and reserved pools. Datasets with patients go to the stress stratum.

These rules are never applied to v4.2, whose manifest is final.

### 2.2 Pools

| Pool | Datasets | Use in v4.3 |
|---|---|---|
| (a) development | Cho2017, Dreyer2023, Lee2019_MI, Weibo2014, Stieger2021, Brandl2020, Yang2025; Forenzo2023 if its audit passes (2.3) | all analyses, 3 cross-validation replicates |
| (b) stress stratum | Liu2024 (acute stroke patients, 40 trials), PhysionetMI (45 trials), Shin2017A (9 grid channels, 20 trials per session), BNCI2014_001 (9 subjects); Forenzo2023 if its audit fails | same analyses, replicate 1 only; reported separately, never in the development estimates |
| (c) reserved | Kumar2024 and every other dataset that meets rules v2 and has never been used | not downloaded or evaluated in v4.3 |

**Data.**
- v4.3 uses the existing data files: the v4.1 development checkpoints and the v4.2 held-out checkpoints.
- The SHA-256 of each former held-out file is checked against the v4.2 manifest (`reference/v4.2/heldout_manifest.json`).

**Pool (c) screening.** It is done after v4.3, when the v4.4 plan is written: metadata and a first-subject probe only, with MOABB pinned to a recorded commit.

**Why there is no raw-data rebuild.** The draft plan proposed rebuilding every dataset from the raw files with per-trial metadata.
- **What the loader review found.** For two datasets, the MOABB 1.7.2 loaders store the trials in an order that cannot be turned back into the recording order:
  - **Cho2017.** The GigaDB files keep left-hand and right-hand trials in two separate arrays, and MOABB concatenates all left trials, then all right trials.
  - **Brandl2020.** MOABB cuts the feedback recording into one part per distraction condition and orders the parts by condition number.
- **The other datasets.** Their loaders do not reorder trials (MOABB's `get_data` keeps the order of sessions and runs given by the loader; its disk cache is off by default).
- **Conclusion.** A rebuild (about 300 GB of downloads) would add no order information, so v4.3 audits the stored order instead (2.4).

### 2.3 Forenzo2023 event audit (decides pool (a) or (b))

**Why.** MOABB's metadata describes 3 motor-imagery runs of 5 trials per session. The v4.2 checkpoint, however, has 72-75 left/right epochs in each subject's first session.

**What the dataset says.** The dataset description (KiltHub 23677098) says:
- every entry of a run's `event` structure is the start of one trial (latency and duration);
- `targets` holds one target code per trial.

So about 25 short cursor-control trials per run would be consistent with the checkpoint.

**The audit.** Before any evaluation, subject 1 is downloaded (Subject01.zip, 3.4 GB; deleted afterwards). Its first-session left/right MI run files are then read. Two rules:
- **F1, labels.** In every run file, the number of target codes equals the number of events, and every code is 1 or 2. MOABB pairs event i with the i-th target.
- **F2, windows.** At least 95% of the events have no other event within 4.0 s after them, so every analysis window (0.5-4.0 s) holds a single trial.

Trial durations are reported as well (descriptive).

**Decision.**
- If F1 and F2 both hold, Forenzo2023 joins pool (a); otherwise it joins pool (b).
- If the audit cannot be run, the run stops, because pool membership must be fixed before any evaluation.
- The result goes to `data/v43_pools.json` and is not changed afterwards.

**Label direction (found while writing this plan).** The dataset description gives target 1 = right and 2 = left. MOABB 1.7.2 (and its development branch on 2026-10-28) maps target 1 to left_hand. The v4.2 data agree with a swap:
- Forenzo2023 is the only dataset whose mean calibration mu lateralisation is negative (-0.46 dB);
- every other dataset is between +0.08 and +1.55 dB.

Every v4.3 accuracy measure is unchanged by swapping the two labels of a whole dataset, so v4.3 keeps the labels as stored. The report states the swap, and the lateralisation of Forenzo2023 is shown with its sign reversed.

### 2.4 Trial-order audit (decides the CausalTTEA analysis set)

CausalTTEA needs the evaluation trials in recording order, with the classes interleaved. Otherwise the running reference would follow the class of the recent trials, and labels would leak into the alignment.

**The two checks.**
- **O1, loader review** (MOABB 1.7.2, table below): neither the loader nor the file format reorders the trials of the first session.
- **O2, mechanical check:** for every subject, the Wald-Wolfowitz runs test on the stored class sequence of the first session gives a z value. The dataset passes if the median z over its subjects is at least -3.

**Result.**
- The CausalTTEA analysis set is the datasets of pool (a) that pass O1 and O2. Pool (b) datasets that pass are reported descriptively.
- The set and the per-subject statistics are written to `data/v43_pools.json` before any evaluation.

| Dataset | Stored order of the first session (MOABB 1.7.2 loader) | O1 |
|---|---|---|
| Cho2017 | all left-hand trials, then all right-hand trials (GigaDB format) | no |
| Brandl2020 | calibration run, then the feedback trials grouped by distraction condition (condition-number order, not time) | no |
| Dreyer2023 | runs in file order | yes |
| Lee2019_MI | training run, then test run | yes |
| Weibo2014 | trial order of the original file | yes |
| Stieger2021 | trial order of the session file | yes |
| Yang2025 | one continuous recording per session | yes |
| Forenzo2023 | run files in run-number order | yes |
| PhysionetMI | runs 4, 8, 12 | yes |
| BNCI2014_001 | runs in order | yes |
| Liu2024 | trial order of the original file | yes |
| Shin2017A | sessions in order, trial order of the original file | yes |

## 3. Evaluation

**What is reused unchanged.**
- The v4.1 pipeline fits every model: `models.py` and `evaluation.py` are byte-identical to v4.1, and their hashes are checked.
- Within-dataset, subject-wise 5-fold cross-validation with nested inner validation.
- **The five v4.1 models are produced by the frozen function.** Their rows come from the v4.1 function `evaluate_cross_subject` itself. v4.3 only records the fitted models and predictions it produces, through pass-through wrappers, and computes everything new afterwards.

**Replicates.**
- Replicate 1 is the Stage B partition, with fold seeds 42 + fold.
- Replicates 2 and 3 use partition seeds 101 and 202, with seed bases 1042 and 2042 (the v4.1 C-1 partitions).
- Pool (a) gets 3 replicates; pool (b) gets replicate 1.
- A subject's outcome is the mean over its replicates.

### 3.1 Protocol S (the v4.1 split; all datasets)

**Split.** Calibration = the first 10 trials of each class; evaluation = all other trials.

**Arms.** ZS and FT, with static Euclidean alignment from the calibration trials.

**Models.**
- FBCSP, TS-LDA, EEGNet-DANN, Ensemble FBCSP+DANN and Ensemble FBCSP+TS+DANN, as in v4.1;
- the master ensemble (3.3);
- EEGNet-DANN simplified (3.4);
- FBCSP gated and TS-LDA gated (3.5).

**Reproduction check.** The rows of the five v4.1 models must be identical wherever v4.1 or v4.2 computed the same dataset and replicate:
- v4.1 Stage B (replicate 1);
- v4.1 C-1 (replicates 2 and 3);
- v4.2 Stage G.

### 3.2 Protocol C (strict causal split; CausalTTEA analysis set)

**Split.**
- **Order.** The stored order, as audited in 2.4.
- **Calibration block.** The same 20 calibration trials as protocol S. The block runs from the first trial to the last calibration trial.
- **Evaluation.** Every trial after the block. Trials inside the block that were not chosen for calibration are not used.
- **Subjects.** A subject is analysed if it has at least 20 evaluation trials after the block, with at least 5 of each class.

**A transductive step in v4.1 (found while building v4.3).**
- **What it is.** The v4.1 tangent-space features of TS-LDA (ITSA rescaling in `models.FastLogEuclidTangentSpace`) divide each band's tangent vectors by their mean norm over all the trials passed together.
- **What v4.1 passes.** For a test subject, that is the calibration trials and all evaluation trials. So the v4.1 and v4.2 TS-LDA results (ZS and FT alike) use one scale per band estimated from the subject's unlabelled evaluation trials.
- **Who is affected.** FBCSP and EEGNet-DANN features are computed per trial, so they are not affected.
- **What protocol C does.** It uses the causal version for TS-LDA, in both of its arms. At evaluation trial t the scale comes from:
  - the calibration trials, under the current reference;
  - evaluation trials 1 to t, each as computed when it was classified.

**Arms per model.** {static EA, CausalTTEA} × {ZS, FT}.
- **Static EA.** The reference is the mean covariance of the 20 calibration trials, as in v4.1.
  - For FBCSP and EEGNet-DANN, these arms are the protocol S predictions of the trials after the block.
  - For TS-LDA, they are recomputed with the causal set of trials for the feature scale.
- **CausalTTEA.** Evaluation trial t is aligned with R_t, the mean covariance of the 20 calibration trials and of evaluation trials 1 to t. Trial t is included; no label and no later trial is used. R_t is computed with the v4.1 alignment function, so it equals the static reference when t = 0.
- **Covariance types.** As in v4.1's static alignment:
  - the classical models use the 8-30 Hz covariance reference for every FBCSP band and for the tangent-space covariances;
  - EEGNet-DANN uses the broadband covariance reference.

**FT under CausalTTEA.**
- **FBCSP and TS-LDA.** At every trial t, the calibration trials are re-expressed under R_t and the v4.1 personalisation is redone: recentring, analytic LDA adaptation, and blend with the recentred prior.
- **EEGNet-DANN.** The network head is fine-tuned once, under the static reference. The deep-feature LDA head (recentring and analytic adaptation) is redone at every trial, from the calibration trials re-expressed under R_t.

**What is not tuned on CausalTTEA.** All settings (target ratio, blend weight, ensemble weights) come from the static inner validation.

**Models.** FBCSP, TS-LDA, EEGNet-DANN, and the master ensemble with the weights of protocol S.

**Leakage tests** (`tests/test_online_alignment.py`).
- Changing evaluation trial t + k leaves every output for trials up to t identical.
- Permuting the calibration labels leaves every ZS output identical.
- With the reference held at R_0, the code reproduces the v4.1 static probabilities. For TS-LDA this holds with the v4.1 set of trials for the feature scale.

### 3.3 Master ensemble

**Experts.** FBCSP, TS-LDA and EEGNet-DANN, each with its own FT settings.

**ZS weights (population weights; no label of the test subject).**
- Chosen per fold, on the inner-validation subjects, from their ZS predictions.
- Grid: step 0.1 on the simplex (66 points).
- Score: balanced accuracy − 0.05 × log-loss (the v3.5 inner score), averaged over the inner-validation subjects.
- A tie goes to the first grid point.

**FT weights.** w = (1 − λ) × population FT weights + λ × subject weights.
- **Population FT weights.** The same grid, applied to the inner FT predictions.
- **Subject weights.** A softmax of the Brier scores of each expert's ZS predictions on the subject's 20 calibration trials (τ = 0.10; an expert above 0.25 gets weight 0), as in v4.1 C-3.
- **λ.** Chosen from {0, 0.25, 0.5, 1} per fold, on the inner-validation subjects, by the same score; a tie goes to the smaller λ.
- **Leave-one-out for λ.** For each inner-validation subject, the population weights are re-chosen without that subject. Without this, λ = 0 would be favoured by in-sample selection.
- **Too few inner-validation subjects.** If fewer than 3 of them have predictions of all three experts (e.g. BNCI2014_001, with 2 per fold), equal weights and λ = 0 are used. Such folds are counted in the report.

### 3.4 EEGNet-DANN simplified

- **Architecture.**
  - A single-scale temporal convolution (8 filters, kernel 63), without the squeeze-and-excitation block and without the prototype loss.
  - DANN, dual-stream alignment and the LDA-head fusion are unchanged.
  - It has fewer components, not fewer operations: the single 8 × 63 convolution costs more than the 4 × 31 + 4 × 63 of the full model.
- **Training.** The same fold training data and seed as the full model. The adaptation settings are taken from the full model; there is no inner model.
- **Scope.** Replicate 1 of pool (a) only, because of the computing cost.
- **Also reported:** the outer training time and the number of parameters of both networks (descriptive).

### 3.5 Safety gate (secondary)

- **Models.** FBCSP and TS-LDA.
- **Rule.** For each subject, the full personalisation is scored by leave-one-out over the 20 calibration trials.
  - FT is used if its leave-one-out balanced accuracy is at least the ZS balanced accuracy on the calibration trials.
  - Otherwise ZS is used.
  - The threshold is 0 and fixed.

### 3.6 Calibration budget (reduced Stage D)

- **Models and budgets.** FBCSP and TS-LDA, with 10, 20 and 40 calibration trials (the first n/2 of each class). They use the replicate-1 models.
- **Evaluation trials.** Always the trials after the first 20 of each class, so every budget is scored on the same trials.
- **Subjects.** Those with at least 10 such trials of each class and at least 40 in total.
- **Arms and scope.** ZS and FT; pool (a), replicate 1.

## 4. Analyses (development evidence)

**Method.**
- **Estimate.** The unit is the subject outcome averaged over replicates. The estimate is the mean of the dataset means (equal dataset weights), with a 95% CI conditional on the datasets.
- **p-value.** Two-sided sign-flip p (100,000 flips; seed 4303 plus a fixed offset derived from the contrast's name), labelled as development evidence. No multiplicity correction is claimed.
- **Random effects.** DerSimonian-Laird with the modified HKSJ interval (K − 1 df) and a 95% prediction interval (t with K − 2 df).

**Contrasts (pool (a); the same tables for pool (b), separately).**

| Code | Contrast | Protocol |
|---|---|---|
| S1 | FT − ZS for every model (label value) | S |
| S2 | absolute ZS and FT of every model; master FT − FT of each single model | S |
| S3 | simplified − full EEGNet-DANN, for ZS and for FT (non-inferiority margin 0.5 pp) | S, replicate 1 |
| S4 | gated FT − FT; share of subjects with FT − ZS below −2 pp, with and without the gate | S |
| S5 | FT − ZS at 10, 20 and 40 calibration trials | budget |
| C1 | FT static − ZS static | C |
| C2 | ZS CausalTTEA − ZS static (value of unlabelled online alignment) | C |
| C3 | FT CausalTTEA − ZS CausalTTEA | C |
| C4 | ZS CausalTTEA − FT static (can unlabelled alignment replace the labels? margin 0.5 pp) | C |
| C5 | FT CausalTTEA − FT static | C |

**Also reported:**
- for every contrast, the shares of subjects who gain and who lose more than 2 pp;
- the λ chosen per fold, and the ensemble weights;
- the reproduction check.

## 5. Decisions for v4.4 (applied mechanically by the report)

- **D1. CausalTTEA in the v4.4 system.** Adopted if, for the master ensemble on the CausalTTEA analysis set:
  - (a) the lower bound of the HKSJ 95% CI of the random-effects estimate of C2 is above 0; and
  - (b) in C2, the share of subjects losing more than 2 pp is smaller than the share gaining more than 2 pp.
- **D2. Simplified EEGNet-DANN.** Adopted if, in S3, the 95% CI lower bound of the dataset-mean difference (simplified − full) is above −0.5 pp for both ZS and FT.
- **D3. Safety gate.** Kept as a secondary component if both hold:
  - it lowers the share of subjects losing more than 2 pp, for both FBCSP and TS-LDA;
  - the 95% CI lower bound of gated FT − FT is above −0.5 pp for both.
- **D4. The single primary hypothesis of v4.4.** The first rule that applies:
  1. If D1 holds and the 95% prediction interval of C4 (master ensemble) lies above −0.5 pp: "ZS with CausalTTEA is at most 0.5 pp worse than FT with static alignment" (non-inferiority, one-sided α = 0.025).
  2. Otherwise, if the 95% prediction interval of S1 for the master ensemble lies above 0: "the 20 calibration labels improve the master ensemble" (superiority).
  3. Otherwise: S1 of the model whose prediction interval has the highest lower bound, among FBCSP, TS-LDA, EEGNet-DANN, the two v4.1 ensembles and the master ensemble.
- **Scope of these decisions.**
  - They use pool (a) only; pool (c) stays untouched.
  - The v4.4 plan will compute power from the development estimate shrunk towards 0, because v4.2 showed that development estimates overstate held-out effects.

## 6. What v4.3 does not do

- No statement about datasets in general, and no confirmatory test.
- Stages C-1, C-2, C-3, E and E-4 are not run; Stage D only as in 3.6.
- v4.2 is not re-analysed.

## 7. Practical

**Command.** `python code/main.py`. The run is resumable.

**Order of work.**
1. The data checks: files present, SHA-256 of the former held-out files, frozen code and settings.
2. The audits (2.3, 2.4); they write `data/v43_pools.json`.
3. Stage V: the v4.1 pipeline still reproduces BNCI2014_001 on this machine with the weight cache off.
4. The evaluation units, one per dataset and replicate.
5. The reproduction check (3.1).
6. The analyses, decisions, figures, report and results zip.

**Outputs.**
- Tables `H_*.csv`.
- The report `reports/ProjectEEG_v4.3_development_report.txt`.
- `ProjectEEG_v4.3_results.zip`, to send back.
