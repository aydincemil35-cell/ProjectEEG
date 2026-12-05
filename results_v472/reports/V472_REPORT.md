# ProjectEEG v4.7.2 - corrected confirmatory analysis of v4.7 (declared deviation: amendment 1)

Run 2026-12-04T17:35:52 | code release 4.7.2 | amendment 889eb67c9420 | v4.7.2 settings f41184397fd5 | v4.7 plan b471eb0dbea4 | v4.7 settings cb9eee5b43e5 | manifest 4b01f2cfa16e (from the 4.7.1 manifest ea63b24a9763) | total 699.5 min

**Declared deviation.** `docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md` (SHA-256 889eb67c9420, approved on 2026-12-03, frozen with code release 4.7.2), under section 11 of the v4.7 plan. Two errors in the published data were found after the locked 4.7.1 analysis: the scale of ds007221 (values about 1e6 too large in XEnvGraz and sub-37..73 of XEnvHybridGraz, microvolts in sub-74..84) and duplicated recordings (one XEnvHybridGraz pair, eight Ma2022 pairs). The rules R1-R4 were chosen after the locked results and after descriptive re-analyses of them (amendment section 2). H1 and H2 below are the confirmatory decisions of v4.7, whatever they show; the locked 4.7.1 analysis is reported beside them (section A).

Public commit of the amendment (amendment section 2): HEAD f43b1b031d82ae387f61f53d3cbd4e8f5253ff97; amendment committed and unchanged: True; on remote branch(es): origin/HEAD -> origin/main, origin/main.

## A. Locked 4.7.1 and corrected 4.7.2 (amendment section 5)

| Hypothesis | Dataset | Locked_4.7.1_K_N | Locked_4.7.1_Estimate_pp | Locked_4.7.1_CI | Locked_4.7.1_p | Locked_4.7.1_Decision | Corrected_4.7.2_K_N | Corrected_4.7.2_Estimate_pp | Corrected_4.7.2_CI | Corrected_4.7.2_p | Corrected_4.7.2_Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | test set (mean of dataset means) | 3 / 87 | +0.05 | [-0.35, +0.46] | 0.00526 | rejected | 3 / 87 | +0.00 | [-0.39, +0.39] | 0.00881 | rejected |
| H2 | test set (mean of dataset means) | 3 / 87 | +1.19 | [+0.74, +1.64] | 1/100,001 | rejected | 3 / 87 | +1.08 | [+0.64, +1.52] | 0.00001 | rejected |
| H1 | XEnvGraz | - / 14 | +0.53 |  |  |  | - / 14 | +0.53 |  |  |  |
| H2 | XEnvGraz | - / 14 | +2.01 |  |  |  | - / 14 | +2.01 |  |  |  |
| H1 | XEnvHybridGraz | - / 48 | +0.31 |  |  |  | - / 48 | +0.40 |  |  |  |
| H2 | XEnvHybridGraz | - / 48 | +0.84 |  |  |  | - / 48 | +0.81 |  |  |  |
| H1 | Ma2022 | - / 25 | -0.69 |  |  |  | - / 25 | -0.92 |  |  |  |
| H2 | Ma2022 | - / 25 | +0.73 |  |  |  | - / 25 | +0.42 |  |  |  |

Locked 4.7.1 values as printed in its report (lock: plan b471eb0dbea4, settings cb9eee5b43e5, manifest ea63b24a9763). Per-dataset rows: mean D1 / D2 of the system (pp).

## B. Data rules of the amendment (section 3)

**R1 scale correction** (median trial SD above 1000 -> x 1e-06; ds007221 only). Median trial SD before and after, microvolts after R1 (tables/V472_R1_scale.csv):

| Dataset | Subject_Sessions | Rescaled | Median_SD_Before_Min | Median_SD_Before_Max | Median_SD_After_Min | Median_SD_After_Max |
|---|---|---|---|---|---|---|
| XEnvGraz | 28 | 28 | 7.674e+06 | 3.993e+07 | 7.674 | 39.93 |
| XEnvHybridGraz | 96 | 74 | 6.157 | 4.113e+07 | 2.908 | 41.13 |
| Ma2022 | 124 | 0 | 0.3571 | 8.034 | 0.3571 | 8.034 |

**R1 check** (three subject-sessions rebuilt from the raw files, OpenNeuro ds007221 1.0.3 through https://s3.amazonaws.com/openneuro.org/ds007221/; tolerance 0.001 SD): **passed**.

| Dataset | Subject | Session | Factor | Expected_Factor | Trials | Max_Abs_Diff_SD | Diag_vs_4.7.1_File_SD | Files | Bytes | Sizes_Equal_Listing | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| XEnvGraz | 1 | ses-01 | 1e-06 | 1e-06 | 120 | 0.00e+00 | 0 | 30 | 554951482 | True | passed |
| XEnvHybridGraz | 37 | ses-01 | 1e-06 | 1e-06 | 80 | 0.00e+00 | 0 | 10 | 239972541 | True | passed |
| XEnvHybridGraz | 74 | ses-01 | 1 | 1 | 80 | 0.00e+00 | 0 | 10 | 181196616 | True | passed |

**R2 scale gate** (0.1-500.0 microvolts per subject-session, largest / smallest <= 50 per dataset):

| Dataset | Subject_Sessions | Min_uV | Max_uV | Ratio | Expected_Range | Expected_Ratio | Passed |
|---|---|---|---|---|---|---|---|
| Ma2022 | 124 | 0.357 | 8.03 | 22.5 | [0.36, 8.0] | 22.5 | True |
| XEnvGraz | 28 | 7.67 | 39.9 | 5.2 | [7.7, 39.9] | 5.2 | True |
| XEnvHybridGraz | 96 | 2.91 | 41.1 | 14.1 | [2.9, 41.1] | 14.1 | True |

**R3 duplicated recordings** (trial correlation above 0.99; m = matching trials of the shorter subject-session; both subject-sessions of a duplicate pair are not usable): 9 pair(s), 18 subject-sessions excluded; same pairs as expected in the amendment: True.

| Source | A | B | Trials_A | Trials_B | m | Shorter | Max_r | Band |
|---|---|---|---|---|---|---|---|---|
| ds007221 | XEnvHybridGraz 60 ses-01 | XEnvHybridGraz 61 ses-01 | 80 | 80 | 80 | 80 | 1.000000 | duplicate |
| figshare | Ma2022 8 ses-05 | Ma2022 9 ses-02 | 100 | 100 | 100 | 100 | 0.999992 | duplicate |
| figshare | Ma2022 15 ses-02 | Ma2022 15 ses-04 | 95 | 95 | 95 | 95 | 1.000000 | duplicate |
| figshare | Ma2022 15 ses-05 | Ma2022 17 ses-03 | 98 | 98 | 98 | 98 | 1.000000 | duplicate |
| figshare | Ma2022 16 ses-01 | Ma2022 17 ses-04 | 100 | 100 | 100 | 100 | 1.000000 | duplicate |
| figshare | Ma2022 16 ses-02 | Ma2022 18 ses-04 | 100 | 100 | 100 | 100 | 1.000000 | duplicate |
| figshare | Ma2022 16 ses-03 | Ma2022 18 ses-05 | 100 | 100 | 100 | 100 | 1.000000 | duplicate |
| figshare | Ma2022 16 ses-04 | Ma2022 19 ses-02 | 95 | 95 | 95 | 95 | 1.000000 | duplicate |
| figshare | Ma2022 20 ses-02 | Ma2022 20 ses-03 | 100 | 100 | 100 | 100 | 1.000000 | duplicate |

Subject-sessions: 230 of 248 usable (expected 230 of 248); subjects {'XEnvGraz': 14, 'XEnvHybridGraz': 48, 'Ma2022': 25} (expected {'XEnvGraz': 14, 'XEnvHybridGraz': 48, 'Ma2022': 25}). Test set: XEnvGraz, XEnvHybridGraz, Ma2022.

**R4 dead channels** (channel SD below 0.0001 x the session's median channel SD): none; smallest ratio 0.0054 (Ma2022 sub-012 ses-04 Cz; expected about 0.0054).

**Trials above 5000 microvolts** (kept; no trial is removed; same trials as listed in the amendment: True):

| Dataset | Subject | Session | Trial | Max_Abs_uV |
|---|---|---|---|---|
| XEnvHybridGraz | 39 | ses-01 | 40 | 13,253 |
| XEnvHybridGraz | 52 | ses-01 | 78 | 8,300 |
| Ma2022 | 2 | ses-01 | 0 | 78,901 |
| Ma2022 | 2 | ses-02 | 78 | 88,049 |
| Ma2022 | 12 | ses-04 | 59 | 78,357 |

## C. Sensitivity rows S1-S3 (descriptive; amendment section 5)

Removed from evaluation only (training unchanged). The p values use the plan's test, seeds and margin but are descriptive, not decisions.

| Hypothesis | Analysis | K | N | Estimate_pp | CI95_Lo | CI95_Hi | p_one_sided_descriptive | Removed |
|---|---|---|---|---|---|---|---|---|
| H1 | primary (all evaluated subject-sessions; for reference) | 3 | 87 | +0.00 | -0.39 | +0.39 | 0.00881 | - |
| H1 | S1: without every subject that had a duplicated session | 3 | 77 | -0.08 | -0.51 | +0.35 | 0.04085 | Ma2022 8; Ma2022 9; Ma2022 15; Ma2022 16; Ma2022 17; Ma2022 18; Ma2022 19; Ma2022 20; XEnvHybridGraz 60; XEnvHybridGraz 61 |
| H1 | S2: without the subject-sessions holding a trial above 5,000 microvolts | 3 | 87 | +0.04 | -0.33 | +0.40 | 0.00287 | Ma2022 2 ses-01; Ma2022 2 ses-02; Ma2022 12 ses-04; XEnvHybridGraz 39 ses-01; XEnvHybridGraz 52 ses-01 |
| H1 | S3: without the subject-sessions flagged by G1 (constant output) |  |  | - | - | - | - | none flagged: not computed |
| H2 | primary (all evaluated subject-sessions; for reference) | 3 | 87 | +1.08 | +0.64 | +1.52 | 0.00001 | - |
| H2 | S1: without every subject that had a duplicated session | 3 | 77 | +1.02 | +0.60 | +1.45 | 0.00001 | Ma2022 8; Ma2022 9; Ma2022 15; Ma2022 16; Ma2022 17; Ma2022 18; Ma2022 19; Ma2022 20; XEnvHybridGraz 60; XEnvHybridGraz 61 |
| H2 | S2: without the subject-sessions holding a trial above 5,000 microvolts | 3 | 87 | +1.09 | +0.65 | +1.53 | 0.00001 | Ma2022 2 ses-01; Ma2022 2 ses-02; Ma2022 12 ses-04; XEnvHybridGraz 39 ses-01; XEnvHybridGraz 52 ses-01 |
| H2 | S3: without the subject-sessions flagged by G1 (constant output) |  |  | - | - | - | - | none flagged: not computed |

## D. Run health G1-G3 (no rule; amendment section 4)

**G1 constant output** (SD over the evaluation trials of the class-1 probability below 1e-06; per subject-session and replicate, any of the 6 systems x 3 arms):

| Dataset | Session | Subject_Session_Replicates | Flagged | Flagged_Subjects | Smallest_P1_SD |
|---|---|---|---|---|---|
| Ma2022 | ses-01 | 240 | 0 |  | 0.000244 |
| Ma2022 | ses-02 | 200 | 0 |  | 0.0219 |
| Ma2022 | ses-03 | 220 | 0 |  | 0.0264 |
| Ma2022 | ses-04 | 200 | 0 |  | 0.0277 |
| Ma2022 | ses-05 | 220 | 0 |  | 0.0255 |
| XEnvGraz | ses-01 | 140 | 0 |  | 0.0427 |
| XEnvGraz | ses-02 | 140 | 0 |  | 0.045 |
| XEnvHybridGraz | ses-01 | 460 | 0 |  | 0.0352 |
| XEnvHybridGraz | ses-02 | 480 | 0 |  | 0.0384 |

| Model | Arm | Rows | Rows_Below_1e-6 | Smallest_P1_SD | Median_P1_SD |
|---|---|---|---|---|---|
| EEGNet-DANN | FT_New | 2300 | 0 | 0.000244 | 0.0811 |
| EEGNet-DANN | ZS_CTTEA | 2300 | 0 | 0.00195 | 0.068 |
| EEGNet-DANN | ZS_Static | 2300 | 0 | 0.000251 | 0.0806 |
| Ensemble FBCSP+TS+DANN | FT_New | 2300 | 0 | 0.00585 | 0.121 |
| Ensemble FBCSP+TS+DANN | ZS_CTTEA | 2300 | 0 | 0.00355 | 0.117 |
| Ensemble FBCSP+TS+DANN | ZS_Static | 2300 | 0 | 0.00358 | 0.117 |
| Ensemble FBCSP+TSMNet+DANN | FT_New | 2300 | 0 | 0.0285 | 0.12 |
| Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | 2300 | 0 | 0.0323 | 0.124 |
| Ensemble FBCSP+TSMNet+DANN | ZS_Static | 2300 | 0 | 0.0267 | 0.129 |
| FBCSP | FT_New | 2300 | 0 | 0.0117 | 0.161 |
| FBCSP | ZS_CTTEA | 2300 | 0 | 0.0111 | 0.154 |
| FBCSP | ZS_Static | 2300 | 0 | 0.0113 | 0.155 |
| TS-LDA | FT_New | 2300 | 0 | 0.000556 | 0.192 |
| TS-LDA | ZS_CTTEA | 2300 | 0 | 0.000952 | 0.194 |
| TS-LDA | ZS_Static | 2300 | 0 | 0.000641 | 0.189 |
| TSMNet | FT_New | 2300 | 0 | 0.0427 | 0.22 |
| TSMNet | ZS_CTTEA | 2300 | 0 | 0.0845 | 0.247 |
| TSMNet | ZS_Static | 2300 | 0 | 0.0464 | 0.255 |

**G2 ReEig clamp share** of TSMNet (eigenvalues at or below 0.0001 x (1 + 1e-06); flagged above 90%). TSMNet's SPD matrices are float32: eigenvalues held at the floor scatter by about 6e-8 x the largest eigenvalue of the matrix, so a matrix with all eigenvalues at the floor is counted fully, but partly clamped matrices are undercounted. Read the shares as a lower bound.

| Dataset | Session | Folds | Fold_Share_Median | Fold_Share_Max | Folds_Flagged | Test_Subject_Session_Replicates | Subject_Share_Max | Subject_Sessions_Flagged |
|---|---|---|---|---|---|---|---|---|
| Ma2022 | ses-01 | 50 | 34.8% | 57.7% | 0 | 240 | 75.9% | 0 |
| Ma2022 | ses-02 | 50 | 45.4% | 67.1% | 0 | 200 | 81.2% | 0 |
| Ma2022 | ses-03 | 50 | 4.3% | 20.7% | 0 | 220 | 53.0% | 0 |
| Ma2022 | ses-04 | 50 | 60.6% | 77.8% | 0 | 200 | 93.7% | 6 |
| Ma2022 | ses-05 | 50 | 16.1% | 38.0% | 0 | 220 | 53.8% | 0 |
| XEnvGraz | ses-01 | 50 | 0.0% | 0.0% | 0 | 140 | 0.0% | 0 |
| XEnvGraz | ses-02 | 50 | 0.0% | 0.0% | 0 | 140 | 0.0% | 0 |
| XEnvHybridGraz | ses-01 | 50 | 0.0% | 0.0% | 0 | 460 | 0.0% | 0 |
| XEnvHybridGraz | ses-02 | 50 | 0.0% | 0.0% | 0 | 480 | 0.0% | 0 |

**G3 new caches.** Outputs in results_v472/, caches in data/cache_v472/ (models and covariances). Folds whose networks were loaded from the cache (for example after a restart):

| Dataset | Session | Folds | TSMNet_From_Cache | EEGNet_DANN_From_Cache |
|---|---|---|---|---|
| Ma2022 | ses-01 | 50 | 0 | 0 |
| Ma2022 | ses-02 | 50 | 0 | 0 |
| Ma2022 | ses-03 | 50 | 0 | 0 |
| Ma2022 | ses-04 | 50 | 0 | 0 |
| Ma2022 | ses-05 | 50 | 0 | 0 |
| XEnvGraz | ses-01 | 50 | 0 | 0 |
| XEnvGraz | ses-02 | 50 | 0 | 0 |
| XEnvHybridGraz | ses-01 | 50 | 0 | 0 |
| XEnvHybridGraz | ses-02 | 50 | 0 | 0 |

**Reference_Drift** (tables/V472_subjects.csv; plan section 6, item 9) is reported as computed. It is known to be distorted by the common-average null direction in float32 and is not interpreted.

## The v4.7 analysis on the corrected data (plan sections 4-9; report47 of release 4.7.1)

Plan: docs/CONFIRMATORY_PLAN_V47.md (frozen 2026-11-20). System: the equal-weight ensemble of FBCSP, TSMNet and EEGNet-DANN, frozen as release 4.6.0. Every session of an unseen subject is an independent cold start; the subject value is the mean over its sessions of the mean over 10 replicates. Differences in percentage points (pp) of balanced accuracy. Inference is conditional on these datasets; two of them come from one lab.

Loader equivalence (plan 3.4 rule 1): passed, max abs difference 0.000000 SD of the checkpoint (BNCI2014_001 subject 1, 144 trials).

Completeness gate: 200 of 200 checks passed (tables/V472_completeness.csv).

Stage V: equal within 1e-9 (max abs difference 1.1102230246251565e-16).

## 1. Confirmatory tests (plan section 5)

- **H1** (non-inferiority, margin 0.5 pp; ZS_CTTEA - FT_New (pp), every session a cold start; H0: mean of dataset means <= -0.5 pp): estimate +0.00 pp, 95% CI [-0.39, +0.39], K 3, N 87, one-sided p 0.00881 -> **rejected**. Random effects -0.01 pp, HKSJ [-2.06, +2.03], prediction interval [-11.28, +11.25]; subjects below -2 pp 6%, above +2 pp 10%. Development (v4.6 session 1): +0.74 pp [+0.31, +1.17]; ratio 0.00.
- **H2** (superiority; ZS_CTTEA - ZS_Static (pp), every session a cold start; H0: mean of dataset means <= +0.0 pp): estimate +1.08 pp, 95% CI [+0.64, +1.52], K 3, N 87, one-sided p 0.00001 -> **rejected**. Random effects +0.89 pp, HKSJ [-0.87, +2.65], prediction interval [-6.29, +8.06]; subjects below -2 pp 1%, above +2 pp 16%. Development (v4.6 session 1): +1.04 pp [+0.55, +1.53]; ratio 1.04.

| Hypothesis | Dataset | N | Mean_pp | SD_pp | Share_Below_Minus2pp | Share_Above_Plus2pp |
|---|---|---|---|---|---|---|
| H1 | XEnvGraz | 14 | +0.53 | 1.67 | 0% | 14% |
| H1 | XEnvHybridGraz | 48 | +0.40 | 1.73 | 4% | 15% |
| H1 | Ma2022 | 25 | -0.92 | 1.54 | 12% | 0% |
| H2 | XEnvGraz | 14 | +2.01 | 2.19 | 0% | 29% |
| H2 | XEnvHybridGraz | 48 | +0.81 | 1.64 | 2% | 19% |
| H2 | Ma2022 | 25 | +0.42 | 1.21 | 0% | 4% |

## 2. Datasets, sessions and subjects (plan sections 3 and 6, item 9)

| Dataset | Session | Status | In_Test_Set | O2_Median_z | Subjects_Documented | Subjects_Included | Subjects_Built | Subjects_Usable | Subjects_Missing_From_Listing | Evaluated | Block_Length_Median | Runs_z_Median | Reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XEnvGraz | all | included | True | +5.32 | 14 | 14 |  |  |  |  | - | - | meets all rules (v4.7.2: R1-R4 applied) |
| XEnvGraz | ses-01 |  |  | - |  |  | 14 | 14 | 0 | 14 | 20 | +4.95 |  |
| XEnvGraz | ses-02 |  |  | - |  |  | 14 | 14 | 0 | 14 | 20 | +5.68 |  |
| XEnvHybridGraz | all | included | True | +0.90 | 48 | 48 |  |  |  |  | - | - | meets all rules (v4.7.2: R1-R4 applied) |
| XEnvHybridGraz | ses-01 |  |  | - |  |  | 48 | 46 | 0 | 46 | 22 | +0.79 |  |
| XEnvHybridGraz | ses-02 |  |  | - |  |  | 48 | 48 | 0 | 48 | 24 | +0.90 |  |
| Ma2022 | all | included | True | +0.25 | 25 | 25 |  |  |  |  | - | - | meets all rules (v4.7.2: R1-R4 applied) |
| Ma2022 | ses-01 |  |  | - |  |  | 25 | 24 | 0 | 24 | 21 | -0.14 |  |
| Ma2022 | ses-02 |  |  | - |  |  | 25 | 20 | 0 | 20 | 20 | +0.06 |  |
| Ma2022 | ses-03 |  |  | - |  |  | 25 | 22 | 0 | 22 | 21 | +0.58 |  |
| Ma2022 | ses-04 |  |  | - |  |  | 25 | 20 | 0 | 20 | 20 | +0.40 |  |
| Ma2022 | ses-05 |  |  | - |  |  | 25 | 22 | 0 | 22 | 21 | +0.19 |  |

## 3. Sensitivity of the H1 and H2 estimates (plan section 6, item 4)

| Hypothesis | Analysis | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|
| H1 | primary: mean of dataset means (test set) | 3 | 87 | +0.00 | -0.39 | +0.39 |
| H1 | subject-weighted mean | 3 | 87 | +0.04 | -0.31 | +0.39 |
| H1 | without XEnvGraz | 2 | 73 | -0.26 | -0.65 | +0.13 |
| H1 | without XEnvHybridGraz | 2 | 39 | -0.19 | -0.72 | +0.34 |
| H1 | without Ma2022 | 2 | 62 | +0.46 | -0.04 | +0.96 |
| H1 | without Ma2022 (authors' preprocessing) | 2 | 62 | +0.46 | -0.04 | +0.96 |
| H1 | Hybrid and Hybrid-online as two datasets | 4 | 87 | +0.11 | -0.31 | +0.53 |
| H1 | with the datasets failing O2 added (none) | 3 | 87 | +0.00 | -0.39 | +0.39 |
| H2 | primary: mean of dataset means (test set) | 3 | 87 | +1.08 | +0.64 | +1.52 |
| H2 | subject-weighted mean | 3 | 87 | +0.89 | +0.54 | +1.23 |
| H2 | without XEnvGraz | 2 | 73 | +0.61 | +0.28 | +0.95 |
| H2 | without XEnvHybridGraz | 2 | 39 | +1.21 | +0.59 | +1.83 |
| H2 | without Ma2022 | 2 | 62 | +1.41 | +0.79 | +2.03 |
| H2 | without Ma2022 (authors' preprocessing) | 2 | 62 | +1.41 | +0.79 | +2.03 |
| H2 | Hybrid and Hybrid-online as two datasets | 4 | 87 | +1.03 | +0.63 | +1.44 |
| H2 | with the datasets failing O2 added (none) | 3 | 87 | +1.08 | +0.64 | +1.52 |

## 4. By session (plan section 6, item 2)

| Contrast | Analysis | Dataset | Session | K | N | Estimate_pp | SD_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|---|---|---|
| D1 | first session only (test set) | all | first | 3 | 87 | -0.01 | - | -0.49 | +0.47 |
| D1 | each session | XEnvGraz | ses-01 |  | 14 | +0.14 | 1.53 | - | - |
| D1 | each session | XEnvGraz | ses-02 |  | 14 | +0.92 | 2.74 | - | - |
| D1 | each session | XEnvHybridGraz | ses-01 |  | 46 | +0.62 | 2.80 | - | - |
| D1 | each session | XEnvHybridGraz | ses-02 |  | 48 | +0.19 | 2.35 | - | - |
| D1 | each session | Ma2022 | ses-01 |  | 24 | -0.96 | 2.31 | - | - |
| D1 | each session | Ma2022 | ses-02 |  | 20 | -1.39 | 3.48 | - | - |
| D1 | each session | Ma2022 | ses-03 |  | 22 | -0.41 | 2.09 | - | - |
| D1 | each session | Ma2022 | ses-04 |  | 20 | -2.38 | 2.66 | - | - |
| D1 | each session | Ma2022 | ses-05 |  | 22 | -0.30 | 2.15 | - | - |
| D1 | per environment | ds007221 | not given by the documentation (no environment column in scans.tsv or recordings.tsv) |  |  | - | - | - | - |
| D2 | first session only (test set) | all | first | 3 | 87 | +1.09 | - | +0.58 | +1.61 |
| D2 | each session | XEnvGraz | ses-01 |  | 14 | +1.78 | 2.49 | - | - |
| D2 | each session | XEnvGraz | ses-02 |  | 14 | +2.24 | 2.67 | - | - |
| D2 | each session | XEnvHybridGraz | ses-01 |  | 46 | +1.12 | 2.51 | - | - |
| D2 | each session | XEnvHybridGraz | ses-02 |  | 48 | +0.56 | 2.05 | - | - |
| D2 | each session | Ma2022 | ses-01 |  | 24 | +0.41 | 1.08 | - | - |
| D2 | each session | Ma2022 | ses-02 |  | 20 | +0.15 | 1.78 | - | - |
| D2 | each session | Ma2022 | ses-03 |  | 22 | +0.27 | 1.20 | - | - |
| D2 | each session | Ma2022 | ses-04 |  | 20 | +0.06 | 2.10 | - | - |
| D2 | each session | Ma2022 | ses-05 |  | 22 | +0.78 | 2.04 | - | - |
| D2 | per environment | ds007221 | not given by the documentation (no environment column in scans.tsv or recordings.tsv) |  |  | - | - | - | - |

## 5. D1 and D2 of every system (descriptive)

| Model | Contrast | Label | K | N | Estimate_pp | CI95_Lo | CI95_Hi | RE_HKSJ_CI_Lo | RE_HKSJ_CI_Hi | Share_Below_Minus2pp |
|---|---|---|---|---|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | +0.00 | -0.39 | +0.39 | -2.06 | +2.03 | 6% |
| Ensemble FBCSP+TSMNet+DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +1.08 | +0.64 | +1.52 | -0.87 | +2.65 | 1% |
| Ensemble FBCSP+TS+DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.12 | -0.54 | +0.31 | -1.12 | +0.84 | 11% |
| Ensemble FBCSP+TS+DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +1.12 | +0.56 | +1.69 | -0.96 | +2.63 | 1% |
| FBCSP | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.07 | -0.48 | +0.34 | -0.88 | +0.60 | 11% |
| FBCSP | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.98 | +0.36 | +1.59 | -1.90 | +3.21 | 2% |
| TS-LDA | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.41 | -0.82 | +0.00 | -1.79 | +0.78 | 21% |
| TS-LDA | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.79 | +0.38 | +1.20 | -1.38 | +2.74 | 5% |
| EEGNet-DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.34 | -0.61 | -0.08 | -0.77 | +0.23 | 10% |
| EEGNet-DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.31 | +0.10 | +0.53 | -0.50 | +1.05 | 1% |
| TSMNet | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.19 | -0.49 | +0.10 | -1.66 | +1.29 | 3% |
| TSMNet | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.79 | +0.52 | +1.05 | -0.18 | +1.69 | 0% |

## 6. Absolute balanced accuracy (%), mean of dataset means over the test set (descriptive)

| Model | ZS_Static | ZS_CTTEA | FT_New |
|---|---|---|---|
| EEGNet-DANN | 57.69 | 58.00 | 58.34 |
| Ensemble FBCSP+TS+DANN | 62.91 | 64.04 | 64.15 |
| Ensemble FBCSP+TSMNet+DANN | 63.65 | 64.73 | 64.73 |
| FBCSP | 61.23 | 62.20 | 62.27 |
| TS-LDA | 62.14 | 62.93 | 63.34 |
| TSMNet | 62.63 | 63.41 | 63.61 |

## 7. Harm: share of subjects below -2 pp (plan section 6, item 3)

| Model | Contrast | Dataset | N | Share_Below_Minus2pp | Share_Above_Plus2pp |
|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | D1 | pooled (test set) | 87 | 6% | 10% |
| Ensemble FBCSP+TSMNet+DANN | D1 | XEnvGraz | 14 | 0% | 14% |
| Ensemble FBCSP+TSMNet+DANN | D1 | XEnvHybridGraz | 48 | 4% | 15% |
| Ensemble FBCSP+TSMNet+DANN | D1 | Ma2022 | 25 | 12% | 0% |
| Ensemble FBCSP+TSMNet+DANN | D2 | pooled (test set) | 87 | 1% | 16% |
| Ensemble FBCSP+TSMNet+DANN | D2 | XEnvGraz | 14 | 0% | 29% |
| Ensemble FBCSP+TSMNet+DANN | D2 | XEnvHybridGraz | 48 | 2% | 19% |
| Ensemble FBCSP+TSMNet+DANN | D2 | Ma2022 | 25 | 0% | 4% |
| Ensemble FBCSP+TS+DANN | D1 | pooled (test set) | 87 | 11% | 11% |
| Ensemble FBCSP+TS+DANN | D1 | XEnvGraz | 14 | 7% | 14% |
| Ensemble FBCSP+TS+DANN | D1 | XEnvHybridGraz | 48 | 12% | 15% |
| Ensemble FBCSP+TS+DANN | D1 | Ma2022 | 25 | 12% | 4% |
| Ensemble FBCSP+TS+DANN | D2 | pooled (test set) | 87 | 1% | 21% |
| Ensemble FBCSP+TS+DANN | D2 | XEnvGraz | 14 | 0% | 36% |
| Ensemble FBCSP+TS+DANN | D2 | XEnvHybridGraz | 48 | 2% | 21% |
| Ensemble FBCSP+TS+DANN | D2 | Ma2022 | 25 | 0% | 12% |

## 8. System minus comparator (FBCSP+TS-LDA+DANN), per arm (descriptive)

| Arm | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|
| ZS_Static | 3 | 87 | +0.74 | +0.19 | +1.29 |
| ZS_CTTEA | 3 | 87 | +0.70 | +0.07 | +1.33 |
| FT_New | 3 | 87 | +0.58 | -0.15 | +1.30 |

## 9. Development comparison (plan section 6, item 6)

| Hypothesis | Development_pp (v4.6 session 1) | Development_CI_Lo | Development_CI_Hi | v4.7_Estimate_pp | v4.7_CI95_Lo | v4.7_CI95_Hi | Ratio_to_Development |
|---|---|---|---|---|---|---|---|
| H1 | +0.74 | +0.31 | +1.17 | +0.00 | -0.39 | +0.39 | 0.00 |
| H2 | +1.04 | +0.55 | +1.53 | +1.08 | +0.64 | +1.52 | 1.04 |
| H1 (v4.6 session 2, for comparison) | +0.47 | -0.02 | +0.96 | - | - | - | - |

## 10. TSMNet diagnostics per dataset and session (M1 row norms, L2 eigenvalues)

| Dataset | Session | Folds | Row_Norm_Min | Row_Norm_Max | Nu_Min | Nu_Max | Loss_First_Median | Loss_Last_Median | Min_Eigenvalue | Eigenvalues_Below_1e-4 | Networks_From_Cache |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Ma2022 | ses-01 | 50 | 1.708 | 2.194 | 1.861 | 2.380 | 0.693 | 0.588 | 9.99e-05 | 84504 | 0 |
| Ma2022 | ses-02 | 50 | 1.645 | 2.150 | 1.580 | 2.109 | 0.693 | 0.586 | 9.99e-05 | 89274 | 0 |
| Ma2022 | ses-03 | 50 | 1.747 | 2.174 | 2.001 | 2.296 | 0.693 | 0.594 | 9.99e-05 | 16620 | 0 |
| Ma2022 | ses-04 | 50 | 1.480 | 2.295 | 1.428 | 2.052 | 0.691 | 0.584 | 9.99e-05 | 111078 | 0 |
| Ma2022 | ses-05 | 50 | 1.935 | 2.384 | 1.915 | 2.204 | 0.690 | 0.556 | 9.99e-05 | 47838 | 0 |
| XEnvGraz | ses-01 | 50 | 2.614 | 2.992 | 1.905 | 2.095 | 0.687 | 0.416 | 0.00148 | 0 | 0 |
| XEnvGraz | ses-02 | 50 | 2.610 | 3.102 | 1.792 | 2.002 | 0.684 | 0.400 | 0.000935 | 0 | 0 |
| XEnvHybridGraz | ses-01 | 50 | 3.029 | 3.322 | 2.336 | 2.705 | 0.673 | 0.429 | 0.00138 | 0 | 0 |
| XEnvHybridGraz | ses-02 | 50 | 2.978 | 3.402 | 2.252 | 2.686 | 0.672 | 0.449 | 0.0019 | 0 | 0 |

## 11. Timing check of ds007221 (plan section 6, item 8; dB relative to -1 to 0 s, mean over subject-sessions)

| Dataset | Band | Channel | -1.88s | -1.38s | -0.88s | -0.38s | +0.12s | +0.62s | +1.12s | +1.62s | +2.12s | +2.62s | +3.12s | +3.62s | +4.12s | +4.62s | +5.12s | +5.62s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XEnvGraz | beta | C3 | +1.0 | +0.1 | +0.4 | -0.2 | -0.7 | -0.6 | -0.4 | -0.8 | -0.8 | -0.9 | -0.9 | -1.0 | -0.6 | +0.2 | +0.6 | +0.7 |
| XEnvGraz | beta | C4 | +1.2 | +0.1 | +0.4 | -0.2 | -0.6 | -0.4 | -0.3 | -0.7 | -0.8 | -0.9 | -0.9 | -1.0 | -0.6 | +0.2 | +0.6 | +0.6 |
| XEnvGraz | mu | C3 | +0.2 | +0.1 | +0.2 | -0.1 | -0.5 | -1.3 | -1.2 | -1.4 | -1.1 | -1.0 | -1.1 | -1.0 | -0.3 | +0.2 | +0.5 | +0.4 |
| XEnvGraz | mu | C4 | +0.3 | +0.1 | +0.2 | -0.1 | -0.4 | -1.2 | -1.0 | -1.1 | -0.9 | -0.8 | -0.9 | -0.9 | -0.2 | +0.1 | +0.4 | +0.3 |
| XEnvHybridGraz | beta | C3 | -0.4 | -0.0 | -0.1 | -0.3 | -0.6 | -0.6 | -1.0 | -1.0 | -1.1 | -1.1 | -1.3 | -1.2 | -0.9 | -0.4 | +0.1 | +0.2 |
| XEnvHybridGraz | beta | C4 | -0.5 | +0.0 | -0.1 | -0.3 | -0.6 | -0.6 | -1.0 | -1.0 | -1.1 | -1.2 | -1.3 | -1.2 | -0.9 | -0.4 | +0.0 | +0.0 |
| XEnvHybridGraz | mu | C3 | -0.0 | +0.2 | -0.1 | -0.2 | -0.4 | -1.2 | -1.2 | -1.3 | -1.2 | -1.1 | -1.2 | -1.2 | -0.8 | -0.2 | +0.3 | +0.4 |
| XEnvHybridGraz | mu | C4 | +0.0 | +0.3 | -0.1 | -0.2 | -0.4 | -1.1 | -1.2 | -1.2 | -1.2 | -1.1 | -1.1 | -1.2 | -0.9 | -0.3 | +0.2 | +0.4 |

Full time course: tables/V472_timing_check.csv. Reported, no rule.

## 12. Secondary family (plan section 7)

| Dataset | Session | Status |
|---|---|---|
| Yang2025 | 2 | not run (plan section 7; command in a later release) |
| Kumar2024 | 3 | not run (plan section 7; command in a later release) |
| Zhou2020 | 3 | not run (plan section 7; command in a later release) |
| Farabbi2020 | 3 | not run (plan section 7; command in a later release) |

## 13. Timing

| Stage | Label | Minutes | Units_Computed | Units_Reloaded | Status |
|---|---|---|---|---|---|
| M | v4.7.2 manifest and SHA-256 | 0.1 | 0 | 0 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 3.9 | 1 | 0 | ok |
| E | v4.7.2 units (frozen evaluation, TSMNet, three arms, G1-G3) | 695.0 | 90 | 0 | ok |
| T | tests, sensitivity S1-S3, G1-G3, descriptive tables | 0.0 | 0 | 0 | ok |

