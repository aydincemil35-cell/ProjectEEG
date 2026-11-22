# ProjectEEG v4.7 - confirmatory test of a zero-label start on unseen datasets

Run 2026-11-21T08:16:41 | code release 4.7.1 | plan b471eb0dbea4 | settings cb9eee5b43e5 | manifest ea63b24a9763 | total 863.2 min

Plan: docs/CONFIRMATORY_PLAN_V47.md (frozen 2026-11-20). System: the equal-weight ensemble of FBCSP, TSMNet and EEGNet-DANN, frozen as release 4.6.0. Every session of an unseen subject is an independent cold start; the subject value is the mean over its sessions of the mean over 10 replicates. Differences in percentage points (pp) of balanced accuracy. Inference is conditional on these datasets; two of them come from one lab.

Loader equivalence (plan 3.4 rule 1): passed, max abs difference 0.000000 SD of the checkpoint (BNCI2014_001 subject 1, 144 trials).

Completeness gate: 200 of 200 checks passed (tables/V47_completeness.csv).

Stage V: equal within 1e-9 (max abs difference 1.1102230246251565e-16).

## 1. Confirmatory tests (plan section 5)

- **H1** (non-inferiority, margin 0.5 pp; ZS_CTTEA - FT_New (pp), every session a cold start; H0: mean of dataset means <= -0.5 pp): estimate +0.05 pp, 95% CI [-0.35, +0.46], K 3, N 87, one-sided p 0.00526 -> **rejected**. Random effects +0.03 pp, HKSJ [-1.56, +1.63], prediction interval [-8.20, +8.27]; subjects below -2 pp 8%, above +2 pp 13%. Development (v4.6 session 1): +0.74 pp [+0.31, +1.17]; ratio 0.07.
- **H2** (superiority; ZS_CTTEA - ZS_Static (pp), every session a cold start; H0: mean of dataset means <= +0.0 pp): estimate +1.19 pp, 95% CI [+0.74, +1.64], K 3, N 87, one-sided p 0.00001 -> **rejected**. Random effects +0.98 pp, HKSJ [-0.40, +2.36], prediction interval [-4.41, +6.37]; subjects below -2 pp 1%, above +2 pp 23%. Development (v4.6 session 1): +1.04 pp [+0.55, +1.53]; ratio 1.14.

| Hypothesis | Dataset | N | Mean_pp | SD_pp | Share_Below_Minus2pp | Share_Above_Plus2pp |
|---|---|---|---|---|---|---|
| H1 | XEnvGraz | 14 | +0.53 | 1.67 | 0% | 14% |
| H1 | XEnvHybridGraz | 48 | +0.31 | 1.86 | 8% | 17% |
| H1 | Ma2022 | 25 | -0.69 | 1.70 | 12% | 4% |
| H2 | XEnvGraz | 14 | +2.01 | 2.19 | 0% | 29% |
| H2 | XEnvHybridGraz | 48 | +0.84 | 1.74 | 2% | 27% |
| H2 | Ma2022 | 25 | +0.73 | 1.31 | 0% | 12% |

## 2. Datasets, sessions and subjects (plan sections 3 and 6, item 9)

| Dataset | Session | Status | In_Test_Set | O2_Median_z | Subjects_Documented | Subjects_Included | Subjects_Built | Subjects_Usable | Subjects_Missing_From_Listing | Evaluated | Block_Length_Median | Runs_z_Median | Reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XEnvGraz | all | included | True | +5.32 | 14 | 14 |  |  |  |  | - | - | meets all rules |
| XEnvGraz | ses-01 |  |  | - |  |  | 14 | 14 | 0 | 14 | 20 | +4.95 |  |
| XEnvGraz | ses-02 |  |  | - |  |  | 14 | 14 | 0 | 14 | 20 | +5.68 |  |
| XEnvHybridGraz | all | included | True | +0.90 | 48 | 48 |  |  |  |  | - | - | meets all rules |
| XEnvHybridGraz | ses-01 |  |  | - |  |  | 48 | 48 | 0 | 48 | 22 | +0.90 |  |
| XEnvHybridGraz | ses-02 |  |  | - |  |  | 48 | 48 | 0 | 48 | 24 | +0.90 |  |
| Ma2022 | all | included | True | +0.22 | 25 | 25 |  |  |  |  | - | - | meets all rules |
| Ma2022 | ses-01 |  |  | - |  |  | 25 | 25 | 0 | 25 | 21 | -0.19 |  |
| Ma2022 | ses-02 |  |  | - |  |  | 25 | 25 | 0 | 25 | 20 | +0.02 |  |
| Ma2022 | ses-03 |  |  | - |  |  | 25 | 25 | 0 | 25 | 21 | +0.60 |  |
| Ma2022 | ses-04 |  |  | - |  |  | 25 | 24 | 0 | 24 | 20 | +0.40 |  |
| Ma2022 | ses-05 |  |  | - |  |  | 25 | 25 | 0 | 25 | 21 | +0.11 |  |

## 3. Sensitivity of the H1 and H2 estimates (plan section 6, item 4)

| Hypothesis | Analysis | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|
| H1 | primary: mean of dataset means (test set) | 3 | 87 | +0.05 | -0.35 | +0.46 |
| H1 | subject-weighted mean | 3 | 87 | +0.06 | -0.32 | +0.43 |
| H1 | without XEnvGraz | 2 | 73 | -0.19 | -0.61 | +0.24 |
| H1 | without XEnvHybridGraz | 2 | 39 | -0.08 | -0.63 | +0.47 |
| H1 | without Ma2022 | 2 | 62 | +0.42 | -0.09 | +0.93 |
| H1 | without Ma2022 (authors' preprocessing) | 2 | 62 | +0.42 | -0.09 | +0.93 |
| H1 | Hybrid and Hybrid-online as two datasets | 4 | 87 | +0.14 | -0.27 | +0.55 |
| H1 | with the datasets failing O2 added (none) | 3 | 87 | +0.05 | -0.35 | +0.46 |
| H2 | primary: mean of dataset means (test set) | 3 | 87 | +1.19 | +0.74 | +1.64 |
| H2 | subject-weighted mean | 3 | 87 | +0.99 | +0.63 | +1.35 |
| H2 | without XEnvGraz | 2 | 73 | +0.78 | +0.43 | +1.14 |
| H2 | without XEnvHybridGraz | 2 | 39 | +1.37 | +0.74 | +2.00 |
| H2 | without Ma2022 | 2 | 62 | +1.42 | +0.80 | +2.05 |
| H2 | without Ma2022 (authors' preprocessing) | 2 | 62 | +1.42 | +0.80 | +2.05 |
| H2 | Hybrid and Hybrid-online as two datasets | 4 | 87 | +1.12 | +0.72 | +1.52 |
| H2 | with the datasets failing O2 added (none) | 3 | 87 | +1.19 | +0.74 | +1.64 |

## 4. By session (plan section 6, item 2)

| Contrast | Analysis | Dataset | Session | K | N | Estimate_pp | SD_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|---|---|---|
| D1 | first session only (test set) | all | first | 3 | 87 | -0.13 | - | -0.72 | +0.45 |
| D1 | each session | XEnvGraz | ses-01 |  | 14 | +0.14 | 1.53 | - | - |
| D1 | each session | XEnvGraz | ses-02 |  | 14 | +0.92 | 2.74 | - | - |
| D1 | each session | XEnvHybridGraz | ses-01 |  | 48 | +0.51 | 2.91 | - | - |
| D1 | each session | XEnvHybridGraz | ses-02 |  | 48 | +0.12 | 2.58 | - | - |
| D1 | each session | Ma2022 | ses-01 |  | 25 | -1.17 | 3.39 | - | - |
| D1 | each session | Ma2022 | ses-02 |  | 25 | -1.55 | 3.82 | - | - |
| D1 | each session | Ma2022 | ses-03 |  | 25 | -0.36 | 2.39 | - | - |
| D1 | each session | Ma2022 | ses-04 |  | 24 | -0.16 | 3.61 | - | - |
| D1 | each session | Ma2022 | ses-05 |  | 25 | -0.12 | 2.95 | - | - |
| D1 | per environment | ds007221 | not given by the documentation (no environment column in scans.tsv or recordings.tsv) |  |  | - | - | - | - |
| D2 | first session only (test set) | all | first | 3 | 87 | +1.04 | - | +0.51 | +1.58 |
| D2 | each session | XEnvGraz | ses-01 |  | 14 | +1.78 | 2.49 | - | - |
| D2 | each session | XEnvGraz | ses-02 |  | 14 | +2.24 | 2.67 | - | - |
| D2 | each session | XEnvHybridGraz | ses-01 |  | 48 | +1.03 | 2.50 | - | - |
| D2 | each session | XEnvHybridGraz | ses-02 |  | 48 | +0.64 | 2.36 | - | - |
| D2 | each session | Ma2022 | ses-01 |  | 25 | +0.25 | 1.48 | - | - |
| D2 | each session | Ma2022 | ses-02 |  | 25 | -0.08 | 0.93 | - | - |
| D2 | each session | Ma2022 | ses-03 |  | 25 | +0.71 | 1.71 | - | - |
| D2 | each session | Ma2022 | ses-04 |  | 24 | +1.36 | 2.70 | - | - |
| D2 | each session | Ma2022 | ses-05 |  | 25 | +1.44 | 2.96 | - | - |
| D2 | per environment | ds007221 | not given by the documentation (no environment column in scans.tsv or recordings.tsv) |  |  | - | - | - | - |

## 5. D1 and D2 of every system (descriptive)

| Model | Contrast | Label | K | N | Estimate_pp | CI95_Lo | CI95_Hi | RE_HKSJ_CI_Lo | RE_HKSJ_CI_Hi | Share_Below_Minus2pp |
|---|---|---|---|---|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | +0.05 | -0.35 | +0.46 | -1.56 | +1.63 | 8% |
| Ensemble FBCSP+TSMNet+DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +1.19 | +0.74 | +1.64 | -0.40 | +2.36 | 1% |
| Ensemble FBCSP+TS+DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.12 | -0.53 | +0.28 | -1.01 | +0.60 | 15% |
| Ensemble FBCSP+TS+DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +1.24 | +0.68 | +1.80 | -0.34 | +2.10 | 1% |
| FBCSP | D1 | ZS_CTTEA - FT_New | 3 | 87 | +0.07 | -0.34 | +0.49 | -1.06 | +1.19 | 9% |
| FBCSP | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +1.17 | +0.55 | +1.78 | -1.03 | +2.62 | 2% |
| TS-LDA | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.43 | -0.87 | +0.00 | -1.72 | +0.69 | 22% |
| TS-LDA | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.90 | +0.49 | +1.30 | -0.91 | +2.39 | 3% |
| EEGNet-DANN | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.25 | -0.51 | +0.01 | -1.37 | +0.94 | 13% |
| EEGNet-DANN | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.45 | +0.23 | +0.67 | -0.02 | +0.90 | 1% |
| TSMNet | D1 | ZS_CTTEA - FT_New | 3 | 87 | -0.29 | -0.60 | +0.03 | -1.45 | +0.91 | 3% |
| TSMNet | D2 | ZS_CTTEA - ZS_Static | 3 | 87 | +0.65 | +0.40 | +0.90 | -0.63 | +1.85 | 0% |

## 6. Absolute balanced accuracy (%), mean of dataset means over the test set (descriptive)

| Model | ZS_Static | ZS_CTTEA | FT_New |
|---|---|---|---|
| EEGNet-DANN | 57.37 | 57.82 | 58.07 |
| Ensemble FBCSP+TS+DANN | 62.84 | 64.08 | 64.20 |
| Ensemble FBCSP+TSMNet+DANN | 63.60 | 64.79 | 64.74 |
| FBCSP | 61.12 | 62.29 | 62.22 |
| TS-LDA | 62.08 | 62.98 | 63.41 |
| TSMNet | 60.71 | 61.36 | 61.64 |

## 7. Harm: share of subjects below -2 pp (plan section 6, item 3)

| Model | Contrast | Dataset | N | Share_Below_Minus2pp | Share_Above_Plus2pp |
|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | D1 | pooled (test set) | 87 | 8% | 13% |
| Ensemble FBCSP+TSMNet+DANN | D1 | XEnvGraz | 14 | 0% | 14% |
| Ensemble FBCSP+TSMNet+DANN | D1 | XEnvHybridGraz | 48 | 8% | 17% |
| Ensemble FBCSP+TSMNet+DANN | D1 | Ma2022 | 25 | 12% | 4% |
| Ensemble FBCSP+TSMNet+DANN | D2 | pooled (test set) | 87 | 1% | 23% |
| Ensemble FBCSP+TSMNet+DANN | D2 | XEnvGraz | 14 | 0% | 29% |
| Ensemble FBCSP+TSMNet+DANN | D2 | XEnvHybridGraz | 48 | 2% | 27% |
| Ensemble FBCSP+TSMNet+DANN | D2 | Ma2022 | 25 | 0% | 12% |
| Ensemble FBCSP+TS+DANN | D1 | pooled (test set) | 87 | 15% | 14% |
| Ensemble FBCSP+TS+DANN | D1 | XEnvGraz | 14 | 7% | 14% |
| Ensemble FBCSP+TS+DANN | D1 | XEnvHybridGraz | 48 | 17% | 19% |
| Ensemble FBCSP+TS+DANN | D1 | Ma2022 | 25 | 16% | 4% |
| Ensemble FBCSP+TS+DANN | D2 | pooled (test set) | 87 | 1% | 22% |
| Ensemble FBCSP+TS+DANN | D2 | XEnvGraz | 14 | 0% | 43% |
| Ensemble FBCSP+TS+DANN | D2 | XEnvHybridGraz | 48 | 2% | 23% |
| Ensemble FBCSP+TS+DANN | D2 | Ma2022 | 25 | 0% | 8% |

## 8. System minus comparator (FBCSP+TS-LDA+DANN), per arm (descriptive)

| Arm | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|
| ZS_Static | 3 | 87 | +0.77 | +0.19 | +1.35 |
| ZS_CTTEA | 3 | 87 | +0.72 | +0.02 | +1.41 |
| FT_New | 3 | 87 | +0.54 | -0.24 | +1.33 |

## 9. Development comparison (plan section 6, item 6)

| Hypothesis | Development_pp (v4.6 session 1) | Development_CI_Lo | Development_CI_Hi | v4.7_Estimate_pp | v4.7_CI95_Lo | v4.7_CI95_Hi | Ratio_to_Development |
|---|---|---|---|---|---|---|---|
| H1 | +0.74 | +0.31 | +1.17 | +0.05 | -0.35 | +0.46 | 0.07 |
| H2 | +1.04 | +0.55 | +1.53 | +1.19 | +0.74 | +1.64 | 1.14 |
| H1 (v4.6 session 2, for comparison) | +0.47 | -0.02 | +0.96 | - | - | - | - |

## 10. TSMNet diagnostics per dataset and session (M1 row norms, L2 eigenvalues)

| Dataset | Session | Folds | Row_Norm_Min | Row_Norm_Max | Nu_Min | Nu_Max | Loss_First_Median | Loss_Last_Median | Min_Eigenvalue | Eigenvalues_Below_1e-4 | Networks_From_Cache |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Ma2022 | ses-01 | 50 | 1.721 | 2.300 | 1.838 | 2.440 | 0.693 | 0.583 | 9.99e-05 | 86390 | 0 |
| Ma2022 | ses-02 | 50 | 1.859 | 2.393 | 1.695 | 2.381 | 0.690 | 0.568 | 9.98e-05 | 105776 | 0 |
| Ma2022 | ses-03 | 50 | 1.906 | 2.297 | 2.164 | 2.434 | 0.692 | 0.584 | 9.99e-05 | 15726 | 0 |
| Ma2022 | ses-04 | 50 | 1.746 | 2.441 | 1.644 | 2.244 | 0.690 | 0.570 | 9.99e-05 | 122145 | 0 |
| Ma2022 | ses-05 | 50 | 2.096 | 2.467 | 2.049 | 2.441 | 0.689 | 0.550 | 9.99e-05 | 47186 | 0 |
| XEnvGraz | ses-01 | 50 | 2.614 | 2.992 | 1.905 | 2.095 | 0.687 | 0.416 | 0.00148 | 0 | 0 |
| XEnvGraz | ses-02 | 50 | 2.610 | 3.102 | 1.792 | 2.002 | 0.684 | 0.400 | 0.000934 | 0 | 0 |
| XEnvHybridGraz | ses-01 | 50 | 2.906 | 3.239 | 2.535 | 3.034 | 0.683 | 0.505 | 0.0001 | 90037 | 0 |
| XEnvHybridGraz | ses-02 | 50 | 2.886 | 3.283 | 2.348 | 2.774 | 0.680 | 0.510 | 0.0001 | 90501 | 0 |

## 11. Timing check of ds007221 (plan section 6, item 8; dB relative to -1 to 0 s, mean over subject-sessions)

| Dataset | Band | Channel | -1.88s | -1.38s | -0.88s | -0.38s | +0.12s | +0.62s | +1.12s | +1.62s | +2.12s | +2.62s | +3.12s | +3.62s | +4.12s | +4.62s | +5.12s | +5.62s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XEnvGraz | beta | C3 | +1.0 | +0.1 | +0.4 | -0.2 | -0.7 | -0.6 | -0.4 | -0.8 | -0.8 | -0.9 | -0.9 | -1.0 | -0.6 | +0.2 | +0.6 | +0.7 |
| XEnvGraz | beta | C4 | +1.2 | +0.1 | +0.4 | -0.2 | -0.6 | -0.4 | -0.3 | -0.7 | -0.8 | -0.9 | -0.9 | -1.0 | -0.6 | +0.2 | +0.6 | +0.6 |
| XEnvGraz | mu | C3 | +0.2 | +0.1 | +0.2 | -0.1 | -0.5 | -1.3 | -1.2 | -1.4 | -1.1 | -1.0 | -1.1 | -1.0 | -0.3 | +0.2 | +0.5 | +0.4 |
| XEnvGraz | mu | C4 | +0.3 | +0.1 | +0.2 | -0.1 | -0.4 | -1.2 | -1.0 | -1.1 | -0.9 | -0.8 | -0.9 | -0.9 | -0.2 | +0.1 | +0.4 | +0.3 |
| XEnvHybridGraz | beta | C3 | -0.4 | -0.0 | -0.1 | -0.3 | -0.6 | -0.6 | -1.0 | -1.0 | -1.1 | -1.1 | -1.2 | -1.2 | -0.9 | -0.4 | +0.1 | +0.2 |
| XEnvHybridGraz | beta | C4 | -0.5 | +0.0 | -0.1 | -0.3 | -0.6 | -0.6 | -1.0 | -1.0 | -1.1 | -1.1 | -1.3 | -1.2 | -0.9 | -0.4 | +0.0 | +0.0 |
| XEnvHybridGraz | mu | C3 | -0.0 | +0.1 | -0.1 | -0.2 | -0.4 | -1.2 | -1.2 | -1.2 | -1.2 | -1.1 | -1.1 | -1.2 | -0.8 | -0.2 | +0.3 | +0.4 |
| XEnvHybridGraz | mu | C4 | +0.0 | +0.3 | -0.0 | -0.2 | -0.4 | -1.1 | -1.2 | -1.1 | -1.2 | -1.1 | -1.1 | -1.2 | -0.8 | -0.3 | +0.2 | +0.4 |

Full time course: tables/V47_timing_check.csv. Reported, no rule.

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
| M | v4.7 manifest, equivalence check and SHA-256 | 0.1 | 0 | 0 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 3.8 | 1 | 0 | ok |
| E | v4.7 units (frozen evaluation, TSMNet, three arms) | 858.9 | 90 | 0 | ok |
| T | tests, sensitivity, descriptive tables | 0.0 | 0 | 0 | ok |

