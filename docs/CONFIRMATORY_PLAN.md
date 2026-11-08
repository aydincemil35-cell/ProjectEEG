# ProjectEEG v4.2 - confirmatory plan

Written on 2026-10-26, after the v4.1 development results were seen and before any held-out dataset was downloaded or evaluated. The code checks the hash of this file at the start of every v4.2 run and stops if it differs from the hash recorded in `code/config.py` (`CONFIRMATORY_PLAN_HASH`). The hash is also written into the held-out manifest, the evaluation lock file and the report. Changes after the evaluation has started are deviations and are reported as such (section 9).

## 1. Purpose

v4.1 was a development run: the seven benchmark datasets had been analysed many times, and the models, adaptation rules and analysis choices were developed while their results were known. Its best-supported finding was a calibration gain for FBCSP: Δ = +1.44 pp in Core-5 (HKSJ 95% CI +0.27 to +2.61, Holm p 0.108) and +1.36 pp in All-7 (Holm p 0.021), positive in all seven datasets. The other four models had smaller gains (+0.37 to +0.78 pp in Core-5), none significant after Holm.

v4.2 tests, once, on motor-imagery datasets this project has never used, whether the labels of 20 calibration trials improve the models over the EA zero-shot model. Nothing about the models or the evaluation is changed for this.

## 2. What is frozen

- Evaluation code and settings: `models.py` (file hash 4a0e30aa80) and `evaluation.py` (caca4f2b24) are byte-identical to v4.1, and the settings that determine the per-subject scores (`config.PIPELINE_KEYS`: seed, threads, channel mode, data, bands, training, ensemble weights, tuning grids, ablation switches, exploratory settings) have the v4.1 hash d0bfcb768391. The held-out rules and test settings of this plan (`CONFIG['HELDOUT']` and `CONFIG['CONFIRMATORY']`) have the hash d1755fa0c118. The run checks all four and stops if one differs.
- Verification before any held-out evaluation (Stage V): Stage B of BNCI2014_001 is recomputed with this code and the EEGNet weight cache switched off, and compared row by row with the v4.1 result (`reference/v4.1/B__BNCI2014_001__subject_scores.csv`). The run stops unless the two are identical (or equal within 1e-9). The only way past a difference is the option `--continue-on-difference`, and the report then states that it was used.
- Protocol per dataset: the Stage B protocol of v4.1. 5-fold cross-validation over subjects with nested inner validation. Calibration: the first 10 trials per class in recording order. Zero-shot (ZS): EA computed from the calibration trials without labels. Fine-tuned (FT): the same model adapted with the calibration labels. Five models: FBCSP, TS-LDA, EEGNet-DANN, Ensemble FBCSP+DANN and Ensemble FBCSP+TS+DANN.
- Preprocessing: as for the development datasets, through the same code (`data_io._moabb_subject_arrays`):
  - MOABB LeftRightImagery, 1-40 Hz IIR band-pass, resampled to 160 Hz;
  - window 0.5 s after the start of the MOABB imagery interval to 4.0 s, or to the end of the interval if it is shorter (Stieger2021: default interval of 3 s, so the window is 0.5-3.0 s);
  - first session only;
  - the 21-channel sensorimotor grid (FC5-FC6, C5-C6, CP5-CP6), or the subset a dataset has;
  - common average reference inside the pipeline;
  - labels: right hand = 1, left hand = 0.

## 3. Held-out datasets: eligibility (ANALYSIS_PLAN section 6, made operational)

Candidates:
- the 12 MOABB classes listed in v4.1 (Weibo2014, Ma2022, Stieger2021, Zhou2016, Schirrmeister2017, GrosseWentrup2009, Batista2022, Brandl2020, Alawieh2025, Chang2025, Forenzo2023, Farabbi2020);
- every other dataset that MOABB's own dataset search finds in the installed version (motor-imagery paradigm, left-hand and right-hand events, at least 10 subjects), unless it is a development dataset, a subset of one, or an alias of one. Name prefix and MOABB dataset code are compared after removing case and punctuation; for example Dreyer2023A and BNCI2014001 count as development datasets.

ANALYSIS_PLAN section 6 defines eligibility over the whole installed MOABB, so the v4.1 list alone would not be complete. Installed MOABB: 1.7.2, the version of the v4.1 run; it is not changed for v4.2.

The steps below are applied by the code (`code/heldout.py`) in this order. They use metadata, channel names, trial counts and the task described in a dataset's publication only, never a classification result.

1. **Metadata.**
   - The class must exist in the installed MOABB and have left-hand and right-hand classes.
   - MOABB must list at least 10 subjects.
   - The dataset must never have been used by this project.
   - The task must be motor imagery. Schirrmeister2017 (the High-Gamma Dataset) is excluded here because its trials are executed movements (finger tapping, toe clenching), not imagined ones (Schirrmeister et al., 2017, Human Brain Mapping 38:5391), although MOABB files it under its imagery paradigm. For datasets found by the search, the MOABB paradigm label is taken as given.
2. **Declared practical exclusions.** Only before the evaluation, with a stated reason (`--skip-heldout NAME:reason`), for example download size. They are recorded in the manifest.
3. **Probe.** The first subject that loads is downloaded and checked in two ways:
   - **Channels.** At least 12 of the 21 grid channel names must be among its EEG channels, after name normalisation.
   - **Trial screen.** The subject must have at least 60 left/right trials in its first session after epoching. If it has fewer, the candidate is excluded without downloading the other subjects. This shortcut is declared here because these protocols fix the number of trials per session. MOABB already drops trials shorter than the imagery interval; for Stieger2021 that is cursor-control trials shorter than 3 s.
4. **Build.** Every subject is preprocessed as in section 2. A subject whose files cannot be downloaded or read after 4 attempts (over at least 2 runs) is excluded as "build failed" and listed.
5. **Subject and dataset rules.** A subject is included if it has at least 60 left/right trials in its first session (20 calibration trials plus at least 40 evaluation trials). A dataset is included if at least 10 subjects qualify.

The result is written to `data/heldout_manifest.json`. For every candidate it records status, reason, included and excluded subjects with trial counts, channels, window and the SHA-256 of the checkpoint file. The evaluation starts only when every candidate is either included or excluded. At that moment the manifest hash is written into a lock file, and a later run with a different manifest or plan is refused.

Expected outcome, from metadata and documentation. It is not binding; the mechanical result decides.
- Excluded at the metadata step:
  - Ma2022, Batista2022, Alawieh2025, Farabbi2020: not in MOABB 1.7.2;
  - Zhou2016: 4 subjects;
  - Schirrmeister2017: executed movements.
- Expected to fail later checks:
  - GrosseWentrup2009 probably fails the channel rule, because MOABB labels its 128 channels with numbers;
  - Chang2025 probably fails the trial screen (about 30 trials per session over 3 classes);
  - Forenzo2023 probably fails the trial screen (continuous-pursuit runs).
- Expected to qualify: Weibo2014 (10 subjects), Brandl2020 (16) and Stieger2021 (62). That gives K = 3 datasets and about 88 subjects.

Approximate download:
- Stieger2021, first sessions: about 39 GB (62 files of about 0.6 GB);
- Brandl2020: about 11 GB;
- Weibo2014: about 3-4 GB;
- probes of the other candidates: about 1 GB each.

That is about 55 GB in total. Each subject's downloaded files are deleted once its epochs are saved, unless `--keep-raw` is given.

## 4. Hypotheses, test and decision rule

**Outcome per subject.** Δ_i is FT − ZS balanced accuracy in percentage points, on the subject's evaluation trials, averaged over three cross-validation replicates:
- replicate 1 uses the Stage B partition and fold seeds;
- replicates 2 and 3 use partition seeds 101 and 202 with seed bases 1042 and 2042, the C-1 replicates of v4.1.

**Estimand.** θ is the mean over the K included datasets of the dataset-mean Δ. Every dataset has weight 1/K, and the datasets are taken as fixed (conditional inference).

**Family and order.** The hypotheses form a fixed sequence, each tested at one-sided α = 0.025:

| Order | Model | Development standardised effect (Core-5 Δ / pooled within-dataset SD) |
|---|---|---|
| H1 | FBCSP | 0.33 |
| H2 | Ensemble FBCSP+DANN | 0.24 |
| H3 | TS-LDA | 0.18 |
| H4 | Ensemble FBCSP+TS+DANN | 0.13 |
| H5 | EEGNet-DANN | 0.11 |

The order follows the v4.1 standardised effect in the primary development scenario (Core-5).

**Hypotheses.** For each model j: H0_j: θ_j ≤ 0 against H1_j: θ_j > 0.

**Test.** Subject-level sign-flip randomisation test of T = (1/K) Σ_k mean_k(Δ):
- reference distribution: 100,000 random sign vectors, one independent ±1 per subject;
- random-number seed 4202 + (j − 1);
- one-sided p = (1 + #{T* ≥ T}) / (100,000 + 1).

The test is exact for the null hypothesis that every subject's Δ is symmetric about 0. It is conservative for the weaker null "θ ≤ 0", because the flip variance includes the squared subject effects. It needs no normality assumption and no estimate of the between-dataset variance.

**Decision.** H_j is rejected if all earlier hypotheses were rejected and p_j ≤ 0.025. Testing stops at the first hypothesis that is not rejected; later hypotheses are reported as "not tested". This controls the family-wise error rate at 0.025 one-sided, which is equivalent to 0.05 two-sided.

**Estimate.** θ̂ is reported with a 95% CI of θ̂ ± 1.96 · SE, where SE = √(Σ_k s_k² / n_k) / K (normal approximation, conditional on the datasets). It is also read against the smallest effect of interest of 2 pp, as in v4.1.

**What a rejection means.** On average over these K datasets, the labels of the 20 calibration trials improve the model's balanced accuracy for their subjects (and for the subject populations those datasets sample). It does not mean the gain holds in every dataset or recording setup. How far the result carries over to new datasets is estimated by the random-effects analysis (section 6). With the expected K = 3 (2 to 4 are possible) that analysis is expected to be imprecise.

## 5. Why this test: power, from the v4.1 estimates

The power simulation script is `docs/power_simulation.py` and its output is `docs/power_simulation.csv`. It uses 5,000 replications per cell, τ² = 0.25 (v4.1 DerSimonian-Laird estimate for FBCSP in Core-5: 0.31; All-7: 0.19), and one-sided α = 0.025. The sign-flip rows use the normal approximation of the flip distribution.

| Design | True θ (pp) | Within-dataset SD (pp) | Random effects, HKSJ | Sign-flip, dataset weights (primary) | Sign-flip, subject weights |
|---|---|---|---|---|---|
| K = 3 (10, 16, 62 subjects; expected) | 1.4 | 3 / 4 | 0.30 / 0.15 | 0.86 / 0.67 | 0.94 / 0.84 |
| K = 3 | 1.0 | 3 / 4 | 0.12 / 0.05 | 0.62 / 0.43 | 0.78 / 0.61 |
| K = 3 | 0.7 | 3 / 4 | 0.05 / 0.02 | 0.39 / 0.25 | 0.55 / 0.39 |
| K = 3 | 0.0 | 3 / 4 | 0.00 / 0.00 | 0.05 / 0.04 | 0.10 / 0.07 |
| K = 4 (+ Chang2025, 28) | 1.4 | 3 / 4 | 0.63 / 0.44 | 0.95 / 0.82 | 0.98 / 0.92 |
| K = 4 | 1.0 | 3 / 4 | 0.36 / 0.22 | 0.77 / 0.56 | 0.86 / 0.70 |
| K = 2 (without Stieger2021) | 1.4 | 3 / 4 | 0.00 / 0.00 | 0.58 / 0.39 | 0.60 / 0.41 |
| K = 2 | 1.0 | 3 / 4 | 0.00 / 0.00 | 0.37 / 0.22 | 0.38 / 0.24 |

Reading:
- **The random-effects test has almost no power.** With 2-4 held-out datasets and K − 1 degrees of freedom, the development test (DerSimonian-Laird with HKSJ) has power of 0.0-0.6 even at the development effect. It stays the generalisation estimate (secondary), not the decision rule.
- **Dataset weights instead of subject weights.** Equal dataset weights keep the estimand of the whole project (a mean over datasets) and stop the 62-subject dataset from carrying about 70% of the weight, which would make a "replication across datasets" mostly a replication in one dataset. With K = 3 they cost about 0.1-0.2 power. The subject-weighted test is reported as secondary.
- **Expected power is below the 1.4 pp rows.** FBCSP was chosen as the largest of five development effects, so its true effect is probably smaller than 1.4 pp. For FBCSP, the within-dataset SDs in v4.1 were 2.2-3.2 pp for datasets with at least 140 trials per subject; the expected held-out datasets have 160-500. The realistic power for H1 is therefore about 0.4-0.85. This is moderate, and a non-rejection would not show that there is no gain.
- **Stieger2021 matters.** Without it (K = 2), power drops by about 0.2-0.3.
- **Behaviour when the population mean is 0.** If the mean over all datasets is 0 but datasets vary (τ² = 0.25), the conditional test rejects in 4-5% of replications with dataset weights and 7-10% with subject weights. This happens because the realised mean over the K datasets can be above 0, which is the price of the conditional question.
- **The two tests answer different questions.** Applied to the v4.1 development data, the conditional test gives p < 0.005 for all five models, whereas the random-effects test gives p = 0.02-0.27.
- **Why average three replicates.** In v4.1 C-1, the between-replicate SD of the dataset-mean Δ was 0.2 to 1.2 times the subject-sampling SE. Averaging three replicates reduces this partition and seed noise, so the result depends less on one random partition.

## 6. Secondary analyses (descriptive; none is a confirmatory claim)

For all five models:
- the subject-weighted sign-flip test;
- random effects over the held-out datasets (DerSimonian-Laird with HKSJ, K − 1 df), with a 95% prediction interval if K ≥ 3;
- replicate 1 only (the exact Stage B protocol);
- ΔAUC and ΔBrier (×100) with two-sided sign-flip p;
- U = FT − swapped accuracy (subject-specificity check);
- percentage of subjects with Δ < −2 pp and with Δ > +2 pp;
- per-dataset results and between-replicate SD;
- held-out against development: the v4.1 Core-5 and All-7 estimates, and whether the held-out estimate lies inside the v4.1 Core-5 prediction interval;
- one random-effects analysis of the seven development datasets together with the held-out datasets (descriptive only, because the development datasets were used for development).

## 7. Reporting rules

- The result is reported whatever it is. The plain-language statements in the report are chosen by the decision rule and cannot contradict the tables.
- No hypothesis outside section 4 is tested as confirmatory. Every analysis not listed in sections 4 and 6 is labelled exploratory.
- If no dataset qualifies (K = 0), no test is done and this is reported.
- If an evaluation unit fails, the confirmatory tests are not computed until every unit has finished; the run is resumable.

## 8. One evaluation

- The held-out evaluation runs once.
- The manifest and this plan are fixed by the lock file written when the evaluation starts.
- Resuming an interrupted run with the same manifest and plan continues the same evaluation.

## 9. Deviations

Any change to this plan, the manifest rules or the frozen pipeline after the evaluation has started is listed in `docs/CHANGELOG.md` and in the report, with the date and the reason.

## 10. Correction to v4.1 made with this plan (secondary analysis only)

**What was wrong.** In v4.1 Stage B-3, the subject-level REML model, the Satterthwaite degrees of freedom were computed from the observed information of the variance parameters. With 5-7 datasets and a flat REML likelihood this gave df < 1, which the code clipped to 1. This affected FBCSP and Ensemble FBCSP+DANN in Core-5 and several All-7 rows, and produced very wide LME CIs.

**The fix.** v4.2 uses the expected (Fisher) information. For FBCSP in Core-5 this gives df = 2.97 and an LME CI of +0.33 to +2.48, close to HKSJ. The observed-information df is still reported.

**What it does not change.** B-1, the primary analysis, and every other table are unaffected. The corrected v4.1 B-3 tables are in `reference/v4.1/`. The null calibration still shows that the LME is anti-conservative at the REML τ² estimate with 5 datasets (type-I error about 0.08), so HKSJ remains the development method.
