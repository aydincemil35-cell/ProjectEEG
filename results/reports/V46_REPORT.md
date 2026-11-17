# ProjectEEG v4.6 - confirmatory test on the second session of pool c

Run 2026-11-17T10:21:36 | code release 4.6.0 | plan 58f94cddb375 | settings 99ca66ec14ad | manifest 08d06e7e53cd | session-1 manifest 62ba1f926e96 | total 260.2 min

Plan: docs/CONFIRMATORY_PLAN_V46.md (frozen 2026-11-15). System: the equal-weight ensemble of FBCSP, TSMNet and EEGNet-DANN (TSMNet frozen as release 4.5.5, with properties M1 and M2 of plan section 2). Protocol: Carry_CTTEA. Differences in percentage points (pp) of balanced accuracy. Inference is conditional on these datasets.

Completeness gate: 68 of 68 checks passed (tables/V46_completeness.csv).

## 1. Confirmatory tests (plan section 5)

- **H1** (non-inferiority, margin 0.5 pp; Carry_CTTEA - FT_New (pp), session 2; H0: mean of dataset means <= -0.5 pp): estimate +1.06 pp, 95% CI [+0.53, +1.60], K 6, N 89, one-sided p 0.00001 -> **rejected**. Random effects +1.01 pp, HKSJ [+0.39, +1.63], prediction interval [+0.34, +1.68]; subjects below -2 pp 8%, above +2 pp 25%. Development (v4.5): +1.33 pp (mean of dataset means), +0.94 pp (subject-weighted).
- **H2** (superiority; Carry_CTTEA - ZS_Static (pp), session 2; H0: mean of dataset means <= +0.0 pp): estimate +1.88 pp, 95% CI [+1.23, +2.52], K 6, N 89, one-sided p 0.00001 -> **rejected**. Random effects +1.73 pp, HKSJ [+0.47, +3.00], prediction interval [-1.23, +4.70]; subjects below -2 pp 3%, above +2 pp 40%. Development (v4.5): +2.89 pp (mean of dataset means), +2.08 pp (subject-weighted).

Per dataset:

| Hypothesis | Dataset | N | Mean_pp | SD_pp | Share_Below_Minus2pp | Share_Above_Plus2pp |
|---|---|---|---|---|---|---|
| H1 | Kumar2024 | 18 | +1.46 | 4.23 | 0.22 | 0.22 |
| H1 | Farabbi2020 | 12 | +0.82 | 1.45 | 0.00 | 0.17 |
| H1 | Pan2023 | 14 | +1.67 | 2.25 | 0.00 | 0.29 |
| H1 | Pan2025 | 10 | +0.58 | 2.09 | 0.00 | 0.20 |
| H1 | Wang2025 | 15 | +0.28 | 2.40 | 0.13 | 0.20 |
| H1 | Zhou2020 | 20 | +1.57 | 2.59 | 0.05 | 0.35 |
| H2 | Kumar2024 | 18 | +2.56 | 4.83 | 0.06 | 0.39 |
| H2 | Farabbi2020 | 12 | +0.44 | 1.15 | 0.00 | 0.08 |
| H2 | Pan2023 | 14 | +2.79 | 2.19 | 0.00 | 0.64 |
| H2 | Pan2025 | 10 | +1.30 | 1.95 | 0.00 | 0.30 |
| H2 | Wang2025 | 15 | +2.02 | 3.83 | 0.13 | 0.47 |
| H2 | Zhou2020 | 20 | +2.15 | 3.93 | 0.00 | 0.45 |

## 2. Datasets and subjects (plan section 3)

| Dataset | Status | In_Test_Set | O2_Median_z | Subjects_Session1 | Subjects_Session2_Built | Evaluated_Session2 | Block_Length_S2_Median | Reason |
|---|---|---|---|---|---|---|---|---|
| Kumar2024 | included | True | +0.23 | 18 | 18 | 18 | 20 | meets all rules |
| Ma2022 | excluded | False | - | <NA> | <NA> | <NA> | - | build failed: the probe subject could not be loaded in 2 runs (2 attempts each); last error: NemarDownloadError: Could not download NEMAR dataset nm000288. <- c |
| Farabbi2020 | included | True | +1.67 | 12 | 12 | 12 | 22 | meets all rules |
| Pan2023 | included | True | +5.23 | 14 | 14 | 14 | 20 | meets all rules |
| Pan2025 | included | True | -0.11 | 10 | 10 | 10 | 21 | meets all rules |
| Wang2025 | included | True | +7.51 | 15 | 15 | 15 | 20 | meets all rules |
| Zhou2020 | included | True | +0.55 | 20 | 20 | 20 | 20 | meets all rules |

## 3. Sensitivity of the H1 and H2 estimates (plan section 6, item 5)

| Hypothesis | Analysis | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|
| H1 | primary: mean of dataset means (test set) | 6 | 89 | +1.06 | +0.53 | +1.60 |
| H1 | subject-weighted mean | 6 | 89 | +1.13 | +0.56 | +1.71 |
| H1 | without the datasets with 11 grid channels | 4 | 59 | +1.02 | +0.42 | +1.63 |
| H1 | without Ma2022 (session 1 new in v4.6) | 6 | 89 | +1.06 | +0.53 | +1.60 |
| H1 | with the datasets failing O2 added (none) | 6 | 89 | +1.06 | +0.53 | +1.60 |
| H1 | without Kumar2024 | 5 | 71 | +0.98 | +0.47 | +1.49 |
| H1 | without Farabbi2020 | 5 | 77 | +1.11 | +0.49 | +1.73 |
| H1 | without Pan2023 | 5 | 75 | +0.94 | +0.35 | +1.54 |
| H1 | without Pan2025 | 5 | 79 | +1.16 | +0.57 | +1.75 |
| H1 | without Wang2025 | 5 | 74 | +1.22 | +0.63 | +1.82 |
| H1 | without Zhou2020 | 5 | 69 | +0.96 | +0.36 | +1.57 |
| H2 | primary: mean of dataset means (test set) | 6 | 89 | +1.88 | +1.23 | +2.52 |
| H2 | subject-weighted mean | 6 | 89 | +1.99 | +1.26 | +2.71 |
| H2 | without the datasets with 11 grid channels | 4 | 59 | +2.06 | +1.29 | +2.84 |
| H2 | without Ma2022 (session 1 new in v4.6) | 6 | 89 | +1.88 | +1.23 | +2.52 |
| H2 | with the datasets failing O2 added (none) | 6 | 89 | +1.88 | +1.23 | +2.52 |
| H2 | without Kumar2024 | 5 | 71 | +1.74 | +1.11 | +2.37 |
| H2 | without Farabbi2020 | 5 | 77 | +2.16 | +1.40 | +2.92 |
| H2 | without Pan2023 | 5 | 75 | +1.69 | +0.96 | +2.43 |
| H2 | without Pan2025 | 5 | 79 | +1.99 | +1.26 | +2.73 |
| H2 | without Wang2025 | 5 | 74 | +1.85 | +1.18 | +2.51 |
| H2 | without Zhou2020 | 5 | 69 | +1.82 | +1.13 | +2.51 |

## 4. Contrasts of the v4.5 plan, system and comparator (descriptive)

| Model | Contrast | K | N | Estimate_pp | CI95_Lo | CI95_Hi | RE_HKSJ_CI_Lo | RE_HKSJ_CI_Hi | Share_Below_Minus2pp |
|---|---|---|---|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | X1 | 6 | 89 | +1.28 | +0.81 | +1.75 | +0.23 | +2.11 | 0.01 |
| Ensemble FBCSP+TSMNet+DANN | X1s1 | 6 | 89 | +1.04 | +0.55 | +1.53 | -0.04 | +1.85 | 0.07 |
| Ensemble FBCSP+TSMNet+DANN | X2a | 6 | 89 | +0.55 | +0.23 | +0.88 | -0.00 | +1.06 | 0.02 |
| Ensemble FBCSP+TSMNet+DANN | X2b | 6 | 89 | +1.88 | +1.23 | +2.52 | +0.47 | +3.00 | 0.03 |
| Ensemble FBCSP+TSMNet+DANN | X2c | 6 | 89 | +0.59 | +0.26 | +0.93 | -0.03 | +1.12 | 0.01 |
| Ensemble FBCSP+TSMNet+DANN | X3a | 6 | 89 | -0.26 | -0.55 | +0.04 | -1.03 | +0.52 | 0.16 |
| Ensemble FBCSP+TSMNet+DANN | X3b | 6 | 89 | +1.06 | +0.53 | +1.60 | +0.39 | +1.63 | 0.08 |
| Ensemble FBCSP+TSMNet+DANN | X4a | 6 | 89 | +0.11 | -0.02 | +0.24 | -0.03 | +0.22 | 0.00 |
| Ensemble FBCSP+TSMNet+DANN | X4b | 6 | 89 | -0.15 | -0.42 | +0.13 | -0.94 | +0.62 | 0.10 |
| Ensemble FBCSP+TSMNet+DANN | X5L | 6 | 89 | -0.12 | -1.87 | +1.62 | -2.38 | +1.56 | 0.34 |
| Ensemble FBCSP+TSMNet+DANN | X5Lo | 6 | 89 | -0.37 | -2.00 | +1.27 | -2.45 | +1.34 | 0.36 |
| Ensemble FBCSP+TSMNet+DANN | X6a | 6 | 89 | +0.30 | -0.04 | +0.65 | -0.35 | +0.99 | 0.06 |
| Ensemble FBCSP+TSMNet+DANN | X6b | 6 | 89 | +0.81 | +0.44 | +1.19 | +0.12 | +1.50 | 0.06 |
| Ensemble FBCSP+TSMNet+DANN | X6 | 6 | 89 | +0.51 | +0.04 | +0.97 | +0.05 | +1.10 | 0.09 |
| Ensemble FBCSP+TS+DANN | X1 | 6 | 89 | +1.23 | +0.73 | +1.74 | +0.35 | +1.65 | 0.02 |
| Ensemble FBCSP+TS+DANN | X1s1 | 6 | 89 | +0.81 | +0.26 | +1.36 | -0.09 | +1.12 | 0.10 |
| Ensemble FBCSP+TS+DANN | X2a | 6 | 89 | +0.73 | +0.26 | +1.19 | +0.09 | +1.20 | 0.04 |
| Ensemble FBCSP+TS+DANN | X2b | 6 | 89 | +1.90 | +1.13 | +2.67 | +0.64 | +2.50 | 0.07 |
| Ensemble FBCSP+TS+DANN | X2c | 6 | 89 | +0.67 | +0.19 | +1.14 | +0.04 | +1.34 | 0.06 |
| Ensemble FBCSP+TS+DANN | X3a | 6 | 89 | -0.46 | -0.92 | +0.00 | -1.82 | +1.07 | 0.25 |
| Ensemble FBCSP+TS+DANN | X3b | 6 | 89 | +0.72 | +0.08 | +1.35 | -0.64 | +2.00 | 0.19 |
| Ensemble FBCSP+TS+DANN | X4a | 6 | 89 | +0.16 | -0.01 | +0.34 | -0.13 | +0.44 | 0.01 |
| Ensemble FBCSP+TS+DANN | X4b | 6 | 89 | -0.30 | -0.67 | +0.08 | -1.51 | +1.02 | 0.15 |
| Ensemble FBCSP+TS+DANN | X5L | 6 | 89 | +0.19 | -1.76 | +2.14 | -1.77 | +2.54 | 0.34 |
| Ensemble FBCSP+TS+DANN | X5Lo | 6 | 89 | -0.24 | -2.19 | +1.72 | -2.03 | +2.14 | 0.38 |
| Ensemble FBCSP+TS+DANN | X6a | 6 | 89 | +0.83 | +0.24 | +1.41 | +0.07 | +1.37 | 0.08 |
| Ensemble FBCSP+TS+DANN | X6b | 6 | 89 | +1.18 | +0.64 | +1.72 | -0.16 | +2.11 | 0.09 |
| Ensemble FBCSP+TS+DANN | X6 | 6 | 89 | +0.36 | -0.36 | +1.07 | -0.38 | +1.17 | 0.25 |

## 5. Absolute balanced accuracy (%), session 2, mean of dataset means (descriptive)

| Model | ZS_Static | ZS_CTTEA | FT_New | Carry | Carry_CTTEA | Carry_FT_New |
|---|---|---|---|---|---|---|
| EEGNet-DANN | 58.90 | 59.12 | 59.40 | 59.25 | 59.29 | 59.26 |
| Ensemble FBCSP+TS+DANN | 64.55 | 65.78 | 65.73 | 65.28 | 66.45 | 65.44 |
| Ensemble FBCSP+TSMNet+DANN | 65.57 | 66.86 | 66.38 | 66.13 | 67.45 | 66.24 |
| FBCSP | 62.74 | 63.51 | 64.18 | 63.65 | 64.58 | 63.78 |
| TS-LDA | 63.44 | 64.33 | 64.42 | 64.17 | 64.87 | 64.31 |
| TSMNet | 64.38 | 65.29 | 65.33 | 65.00 | 65.81 | 65.20 |

## 6. System minus comparator (FBCSP+TS-LDA+DANN), per arm (descriptive)

| Session | Arm | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|
| 2 | ZS_Static | 6 | 89 | +1.02 | +0.35 | +1.70 |
| 2 | ZS_CTTEA | 6 | 89 | +1.07 | +0.40 | +1.75 |
| 2 | FT_New | 6 | 89 | +0.65 | -0.09 | +1.39 |
| 2 | Carry | 6 | 89 | +0.85 | +0.18 | +1.52 |
| 2 | Carry_CTTEA | 6 | 89 | +1.00 | +0.33 | +1.68 |
| 2 | Carry_FT_New | 6 | 89 | +0.80 | +0.14 | +1.46 |
| 1 | ZS_Static | 6 | 89 | +0.71 | +0.05 | +1.38 |
| 1 | ZS_CTTEA | 6 | 89 | +0.94 | +0.20 | +1.68 |
| 1 | FT_New | 6 | 89 | +0.19 | -0.41 | +0.79 |

## 7. TSMNet diagnostics per dataset (M1 row norms, L2 eigenvalues)

| Dataset | Folds | Row_Norm_Min | Row_Norm_Max | Nu_Min | Nu_Max | Loss_First_Median | Loss_Last_Median | Min_Eigenvalue | Eigenvalues_Below_1e-4 | Networks_From_Cache |
|---|---|---|---|---|---|---|---|---|---|---|
| Farabbi2020 | 15 | 1.646 | 1.809 | 1.891 | 2.022 | 0.694 | 0.629 | 0.0001 | 108 | 0 |
| Kumar2024 | 15 | 1.958 | 2.329 | 1.578 | 1.644 | 0.683 | 0.520 | 0.00174 | 0 | 0 |
| Pan2023 | 15 | 2.697 | 3.052 | 1.896 | 2.055 | 0.687 | 0.412 | 0.00239 | 0 | 0 |
| Pan2025 | 15 | 2.755 | 3.128 | 1.750 | 1.838 | 0.668 | 0.370 | 0.00129 | 0 | 0 |
| Wang2025 | 15 | 3.006 | 3.477 | 2.304 | 2.500 | 0.680 | 0.406 | 0.00136 | 0 | 0 |
| Zhou2020 | 15 | 2.553 | 2.935 | 2.159 | 2.383 | 0.687 | 0.494 | 0.000866 | 0 | 0 |

## 8. Timing

| Stage | Label | Minutes | Units_Computed | Units_Reloaded | Status |
|---|---|---|---|---|---|
| M | session-1 inputs, v4.6 manifest and SHA-256 | 0.1 | 0 | 0 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 3.8 | 1 | 0 | ok |
| E | v4.6 units (frozen evaluation, TSMNet, all arms) | 256.0 | 18 | 0 | ok |
| T | tests, sensitivity, descriptive tables | 0.0 | 0 | 0 | ok |

