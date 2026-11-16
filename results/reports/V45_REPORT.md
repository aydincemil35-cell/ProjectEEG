# ProjectEEG v4.5 - returning users (development study)

Run 2026-11-14T17:26:13 | code release 4.5.4 | settings 5d0f96f47ce0 | plan 36e8cd48db94 | session-2 manifest e996a207cb41 | total 176.6 min

Development evidence only: no test, no alpha; every interval is an unadjusted 95% bootstrap interval, subjects resampled within dataset (docs/DEV_PLAN_V45.md section 6). Differences are in percentage points (pp) of balanced accuracy.

## Declared deviations from the plan

- Amendment 1 (docs/DEV_PLAN_V45_AMENDMENT_1.md, hash c3efaea074e8, settings 0b9ea4e1250f, approved 2026-11-14; matches this code): rule S3 for datasets with variable trial counts. Written after the session-2 build stopped by rule S3 and after the trial counts were seen; before any session-2 classification result and before the lock.
- Rule S3 per dataset:
  - BNCI2014_001: S3 test modal - session-1 checkpoint: 0 of 9 subjects off its modal count 144; 0 subjects off the modal session-2 count 144 (recorded)
  - Lee2019_MI: S3 test modal - session-1 checkpoint: 0 of 54 subjects off its modal count 100; 0 subjects off the modal session-2 count 100 (recorded)
  - Stieger2021: S3 test median (amendment 1) - session-1 checkpoint: 41 of 60 subjects off its modal count 123; median session-2 count 124.5 against 126 in session 1 (-1.2%); 40 subjects off the modal session-2 count 125 (recorded)

Completeness (release 4.5.4): 30 of 30 checks passed - every unit finished, every subject of the session-1 checkpoint is a test subject in every replicate, and every usable subject has all system x arm values (tables/V45_completeness.csv).

## 1. Subjects

| Dataset | Test_Subjects | Session2_Usable | Session1_Usable | Both_Usable | Median_N_S1 | Median_N_S2 | Median_Eval_S1 | Median_Eval_S2 |
|---|---|---|---|---|---|---|---|---|
| Lee2019_MI | 54 | 54 | 54 | 54 | 100.00 | 100.00 | 77.00 | 77.00 |
| BNCI2014_001 | 9 | 9 | 9 | 9 | 144.00 | 144.00 | 123.00 | 123.00 |
| Stieger2021 | 60 | 60 | 60 | 60 | 126.00 | 124.50 | 104.50 | 103.00 |

## 2. Decision rules (plan section 7)

**Ensemble FBCSP+TS+DANN**

| Rule | Claim | Supported | Detail |
|---|---|---|---|
| D1 | online alignment helps in session 2 (lower bound of ZS CausalTTEA - ZS static > 0) | supported | +1.13 pp [+0.66, +1.63], N 123 |
| D2 | carry-over with online alignment beats using no own data (lower bound of Carry_CTTEA - ZS static > 0) | supported | +1.80 pp [+1.21, +2.39], N 123 |
| D3a | Carry_CTTEA is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry_CTTEA - FT new >= -0.5) | supported | +0.64 pp [+0.12, +1.18], N 123 |
| D3b | Carry is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry - FT new >= -0.5) | not supported | -0.63 pp [-1.08, -0.21], N 123 |
| D4 | the value of 20 labels differs between session 2 and session 1 (interval of the difference excludes 0) | not supported | +0.20 pp [-0.29, +0.71], N 123 |
| D5 | the online-alignment gain depends on the reference drift (Spearman interval excludes 0) | not supported | rho +0.03 [-0.15, +0.20], N 123 |
| D6 | share of the session loss recovered by online alignment is defined (loss > 0) | undetermined | loss -1.61 pp [-3.22, -0.03]: the ratio is not reported |

**EEGNet-DANN**

| Rule | Claim | Supported | Detail |
|---|---|---|---|
| D1 | online alignment helps in session 2 (lower bound of ZS CausalTTEA - ZS static > 0) | supported | +0.46 pp [+0.11, +0.83], N 123 |
| D2 | carry-over with online alignment beats using no own data (lower bound of Carry_CTTEA - ZS static > 0) | supported | +1.16 pp [+0.73, +1.60], N 123 |
| D3a | Carry_CTTEA is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry_CTTEA - FT new >= -0.5) | supported | +0.20 pp [-0.21, +0.63], N 123 |
| D3b | Carry is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry - FT new >= -0.5) | not supported | -0.40 pp [-0.73, -0.07], N 123 |
| D4 | the value of 20 labels differs between session 2 and session 1 (interval of the difference excludes 0) | not supported | +0.24 pp [-0.28, +0.76], N 123 |
| D5 | the online-alignment gain depends on the reference drift (Spearman interval excludes 0) | not supported | rho +0.10 [-0.07, +0.27], N 123 |
| D6 | share of the session loss recovered by online alignment is defined (loss > 0) | undetermined | loss -1.09 pp [-2.52, +0.35]: the ratio is not reported |

**TS-LDA**

| Rule | Claim | Supported | Detail |
|---|---|---|---|
| D1 | online alignment helps in session 2 (lower bound of ZS CausalTTEA - ZS static > 0) | supported | +1.34 pp [+0.86, +1.84], N 123 |
| D2 | carry-over with online alignment beats using no own data (lower bound of Carry_CTTEA - ZS static > 0) | supported | +1.68 pp [+1.09, +2.29], N 123 |
| D3a | Carry_CTTEA is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry_CTTEA - FT new >= -0.5) | supported | +0.33 pp [-0.25, +0.92], N 123 |
| D3b | Carry is not worse than 20 new labels by more than 0.5 pp (lower bound of Carry - FT new >= -0.5) | not supported | -0.88 pp [-1.47, -0.32], N 123 |
| D4 | the value of 20 labels differs between session 2 and session 1 (interval of the difference excludes 0) | not supported | +0.41 pp [-0.21, +1.04], N 123 |
| D5 | the online-alignment gain depends on the reference drift (Spearman interval excludes 0) | not supported | rho -0.08 [-0.26, +0.11], N 123 |
| D6 | share of the session loss recovered by online alignment is defined (loss > 0) | undetermined | loss -1.58 pp [-3.22, +0.07]: the ratio is not reported |

## 3. Contrasts, primary system and others (pp)

**Ensemble FBCSP+TS+DANN**

| Code | Contrast | N | Mean [95% interval] | Dataset-weighted [95% interval] | Share below -2 pp |
|---|---|---|---|---|---|
| X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +1.13 [+0.66, +1.63] | +1.39 [+0.70, +2.17] | 6% |
| X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +1.50 [+0.99, +2.05] | +1.15 [+0.65, +1.71] | 6% |
| X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.53 [+0.09, +0.98] | +1.21 [+0.46, +2.00] | 7% |
| X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +1.80 [+1.21, +2.39] | +2.85 [+1.68, +4.17] | 7% |
| X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.67 [+0.30, +1.07] | +1.46 [+0.77, +2.26] | 5% |
| X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.63 [-1.08, -0.21] | -0.54 [-1.06, -0.04] | 20% |
| X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.64 [+0.12, +1.18] | +1.10 [+0.42, +1.89] | 15% |
| X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.25 [+0.11, +0.38] | +0.26 [+0.11, +0.43] | 1% |
| X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | -0.39 [-0.77, -0.02] | -0.28 [-0.70, +0.14] | 17% |
| X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.61 [-3.22, -0.03] | -0.62 [-2.01, +0.75] | 46% |
| X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -1.25 [-2.76, +0.22] | -0.85 [-2.15, +0.45] | 41% |
| X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.97 [+0.56, +1.43] | +1.02 [+0.48, +1.53] | 7% |
| X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +1.17 [+0.73, +1.65] | +1.75 [+0.91, +2.77] | 4% |
| X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.20 [-0.29, +0.71] | +0.74 [-0.01, +1.64] | 19% |

**EEGNet-DANN**

| Code | Contrast | N | Mean [95% interval] | Dataset-weighted [95% interval] | Share below -2 pp |
|---|---|---|---|---|---|
| X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +0.46 [+0.11, +0.83] | +0.49 [+0.11, +0.89] | 4% |
| X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +0.63 [+0.20, +1.11] | +0.59 [+0.22, +0.97] | 8% |
| X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.56 [+0.27, +0.86] | +0.99 [+0.37, +1.72] | 4% |
| X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +1.16 [+0.73, +1.60] | +1.60 [+0.92, +2.27] | 9% |
| X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.70 [+0.40, +1.00] | +1.11 [+0.51, +1.75] | 4% |
| X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.40 [-0.73, -0.07] | +0.00 [-0.33, +0.35] | 15% |
| X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.20 [-0.21, +0.63] | +0.61 [+0.24, +0.99] | 15% |
| X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.14 [+0.03, +0.26] | +0.17 [+0.02, +0.31] | 0% |
| X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | -0.25 [-0.54, +0.02] | +0.18 [-0.14, +0.51] | 12% |
| X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.09 [-2.52, +0.35] | -1.10 [-2.33, +0.14] | 49% |
| X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -0.92 [-2.30, +0.47] | -1.01 [-2.23, +0.22] | 47% |
| X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.72 [+0.36, +1.11] | +1.24 [+0.71, +1.83] | 10% |
| X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +0.96 [+0.58, +1.37] | +0.99 [+0.35, +1.64] | 5% |
| X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.24 [-0.28, +0.76] | -0.25 [-1.20, +0.63] | 18% |

**TS-LDA**

| Code | Contrast | N | Mean [95% interval] | Dataset-weighted [95% interval] | Share below -2 pp |
|---|---|---|---|---|---|
| X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +1.34 [+0.86, +1.84] | +1.52 [+0.91, +2.18] | 5% |
| X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +1.59 [+1.01, +2.24] | +1.36 [+0.82, +1.95] | 8% |
| X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.48 [+0.06, +0.89] | +1.10 [+0.40, +1.78] | 11% |
| X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +1.68 [+1.09, +2.29] | +2.41 [+1.35, +3.50] | 11% |
| X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.35 [-0.09, +0.77] | +0.89 [+0.21, +1.55] | 11% |
| X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.88 [-1.47, -0.32] | -0.74 [-1.33, -0.18] | 24% |
| X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.33 [-0.25, +0.92] | +0.57 [-0.19, +1.43] | 19% |
| X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.40 [+0.19, +0.62] | +0.36 [+0.15, +0.59] | 2% |
| X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | -0.47 [-0.90, -0.07] | -0.37 [-0.85, +0.08] | 18% |
| X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.58 [-3.22, +0.07] | -0.86 [-2.15, +0.48] | 41% |
| X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -1.32 [-2.93, +0.33] | -1.01 [-2.33, +0.36] | 46% |
| X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.94 [+0.55, +1.37] | +1.23 [+0.67, +1.77] | 7% |
| X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +1.35 [+0.84, +1.88] | +1.84 [+1.00, +2.82] | 8% |
| X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.41 [-0.21, +1.04] | +0.61 [-0.40, +1.72] | 21% |

## 4. Session loss and the share recovered by online alignment

| System | N | Loss, ZS static (pp) | Recovery by online alignment (pp) | Recovered share |
|---|---|---|---|---|
| FBCSP | 123 | -1.57 [-3.22, +0.06] | +0.78 | not reported (loss interval not above 0; undefined in 97.0% of resamples) |
| TS-LDA | 123 | -1.58 [-3.22, +0.07] | +1.34 | not reported (loss interval not above 0; undefined in 96.8% of resamples) |
| EEGNet-DANN | 123 | -1.09 [-2.52, +0.35] | +0.46 | not reported (loss interval not above 0; undefined in 92.8% of resamples) |
| Ensemble FBCSP+TS+DANN | 123 | -1.61 [-3.22, -0.03] | +1.13 | not reported (loss interval not above 0; undefined in 97.7% of resamples) |

## 5. Mean balanced accuracy of every arm (%)

**Ensemble FBCSP+TS+DANN**

| Session | Arm | N | Balanced accuracy (%) [95% interval] | Brier |
|---|---|---|---|---|
| 1 | FT_New | 123 | 73.17 [70.71, 75.61] | 0.1789 |
| 1 | ZS_CTTEA | 123 | 73.69 [71.33, 76.09] | 0.1789 |
| 1 | ZS_Static | 123 | 72.19 [69.75, 74.66] | 0.1841 |
| 2 | Carry | 123 | 74.34 [71.91, 76.76] | 0.1732 |
| 2 | Carry_CTTEA | 123 | 75.61 [73.17, 78.03] | 0.1692 |
| 2 | Carry_FT_New | 123 | 74.59 [72.16, 76.99] | 0.1722 |
| 2 | FT_New | 123 | 74.98 [72.61, 77.32] | 0.1709 |
| 2 | ZS_CTTEA | 123 | 74.94 [72.56, 77.28] | 0.1733 |
| 2 | ZS_Static | 123 | 73.81 [71.46, 76.18] | 0.1771 |

**EEGNet-DANN**

| Session | Arm | N | Balanced accuracy (%) [95% interval] | Brier |
|---|---|---|---|---|
| 1 | FT_New | 123 | 72.03 [69.73, 74.26] | 0.1849 |
| 1 | ZS_CTTEA | 123 | 71.94 [69.59, 74.24] | 0.1834 |
| 1 | ZS_Static | 123 | 71.31 [69.02, 73.56] | 0.1884 |
| 2 | Carry | 123 | 72.96 [70.77, 75.13] | 0.1800 |
| 2 | Carry_CTTEA | 123 | 73.56 [71.34, 75.74] | 0.1766 |
| 2 | Carry_FT_New | 123 | 73.10 [70.91, 75.27] | 0.1795 |
| 2 | FT_New | 123 | 73.35 [71.14, 75.52] | 0.1790 |
| 2 | ZS_CTTEA | 123 | 72.86 [70.67, 75.03] | 0.1797 |
| 2 | ZS_Static | 123 | 72.40 [70.26, 74.53] | 0.1832 |

**TS-LDA**

| Session | Arm | N | Balanced accuracy (%) [95% interval] | Brier |
|---|---|---|---|---|
| 1 | FT_New | 123 | 69.54 [67.09, 72.00] | 0.1947 |
| 1 | ZS_CTTEA | 123 | 70.19 [67.79, 72.62] | 0.1934 |
| 1 | ZS_Static | 123 | 68.60 [66.12, 71.07] | 0.2002 |
| 2 | Carry | 123 | 70.65 [68.19, 73.12] | 0.1889 |
| 2 | Carry_CTTEA | 123 | 71.85 [69.27, 74.44] | 0.1826 |
| 2 | Carry_FT_New | 123 | 71.05 [68.56, 73.53] | 0.1873 |
| 2 | FT_New | 123 | 71.53 [69.07, 73.99] | 0.1856 |
| 2 | ZS_CTTEA | 123 | 71.51 [69.01, 74.00] | 0.1868 |
| 2 | ZS_Static | 123 | 70.17 [67.71, 72.64] | 0.1923 |

## 6. Moderators (Spearman after ranking within dataset)

| System | Code | Question | N | rho [95% interval] |
|---|---|---|---|---|
| TS-LDA | X7a | online-alignment gain in session 2 vs reference drift in session 2 | 123 | -0.08 [-0.26, +0.11] |
| TS-LDA | X7b | online-alignment gain in session 1 vs reference drift in session 1 | 123 | +0.07 [-0.13, +0.25] |
| TS-LDA | X7c | carry-over + online gain vs session-to-session shift of the reference | 123 | +0.13 [-0.05, +0.30] |
| TS-LDA | X7d | session loss vs session-to-session shift of the reference | 123 | -0.12 [-0.29, +0.06] |
| EEGNet-DANN | X7a | online-alignment gain in session 2 vs reference drift in session 2 | 123 | +0.10 [-0.07, +0.27] |
| EEGNet-DANN | X7b | online-alignment gain in session 1 vs reference drift in session 1 | 123 | -0.01 [-0.19, +0.18] |
| EEGNet-DANN | X7c | carry-over + online gain vs session-to-session shift of the reference | 123 | -0.12 [-0.28, +0.05] |
| EEGNet-DANN | X7d | session loss vs session-to-session shift of the reference | 123 | -0.20 [-0.37, -0.02] |
| Ensemble FBCSP+TS+DANN | X7a | online-alignment gain in session 2 vs reference drift in session 2 | 123 | +0.03 [-0.15, +0.20] |
| Ensemble FBCSP+TS+DANN | X7b | online-alignment gain in session 1 vs reference drift in session 1 | 123 | +0.15 [-0.03, +0.33] |
| Ensemble FBCSP+TS+DANN | X7c | carry-over + online gain vs session-to-session shift of the reference | 123 | +0.10 [-0.07, +0.27] |
| Ensemble FBCSP+TS+DANN | X7d | session loss vs session-to-session shift of the reference | 123 | -0.13 [-0.30, +0.04] |

## 7. Choice for the v4.6 protocol (plan section 7, session 2)

**Ensemble FBCSP+TS+DANN**: selected arm **Carry_CTTEA** (best by mean: Carry_CTTEA).

| Arm | Mean (%) | Difference to best (pp) [95% interval] | Within margin | New labels |
|---|---|---|---|---|
| Carry_CTTEA | 75.61 | best | yes | 0 |
| FT_New | 74.98 | -0.64 [-1.18, -0.12] | no | 20 |
| ZS_CTTEA | 74.94 | -0.67 [-1.07, -0.30] | no | 0 |
| Carry_FT_New | 74.59 | -1.02 [-1.51, -0.58] | no | 20 |
| Carry | 74.34 | -1.27 [-1.77, -0.80] | no | 0 |
| ZS_Static | 73.81 | -1.80 [-2.39, -1.21] | no | 0 |

**EEGNet-DANN**: selected arm **Carry_CTTEA** (best by mean: Carry_CTTEA).

| Arm | Mean (%) | Difference to best (pp) [95% interval] | Within margin | New labels |
|---|---|---|---|---|
| Carry_CTTEA | 73.56 | best | yes | 0 |
| FT_New | 73.35 | -0.20 [-0.63, +0.21] | no | 20 |
| Carry_FT_New | 73.10 | -0.46 [-0.81, -0.12] | no | 20 |
| Carry | 72.96 | -0.60 [-0.94, -0.27] | no | 0 |
| ZS_CTTEA | 72.86 | -0.70 [-1.00, -0.40] | no | 0 |
| ZS_Static | 72.40 | -1.16 [-1.60, -0.73] | no | 0 |

**TS-LDA**: selected arm **Carry_CTTEA** (best by mean: Carry_CTTEA).

| Arm | Mean (%) | Difference to best (pp) [95% interval] | Within margin | New labels |
|---|---|---|---|---|
| Carry_CTTEA | 71.85 | best | yes | 0 |
| FT_New | 71.53 | -0.33 [-0.92, +0.25] | no | 20 |
| ZS_CTTEA | 71.51 | -0.35 [-0.77, +0.09] | no | 0 |
| Carry_FT_New | 71.05 | -0.80 [-1.31, -0.31] | no | 20 |
| Carry | 70.65 | -1.20 [-1.74, -0.70] | no | 0 |
| ZS_Static | 70.17 | -1.68 [-2.29, -1.09] | no | 0 |

## 8. Timing

| Stage | Label | Minutes | Status |
|---|---|---|---|
| M | session-2 manifest and SHA-256 | 0.01 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 3.49 | ok |
| E | evaluation units (session 1 benchmark, session 2 arms, carry-over) | 172.77 | ok |
| T | contrasts, decisions and selection (plan sections 5-7) | 0.10 | ok |
| FIG | figures | 0.01 | ok |

## 9. Limits (plan section 8)

Three datasets from three laboratories with different gaps between sessions; carry-over uses all session-1 trials with hyper-parameters tuned for 20 trials; the population models see session 1 only; development evidence, not confirmatory.


Consistency checks passed: 78 (headline numbers recomputed from the subject-level rows).

Figures: V45_arms.png, V45_contrasts.png, V45_subjects.png
