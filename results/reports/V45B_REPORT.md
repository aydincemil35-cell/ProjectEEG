# ProjectEEG v4.5 Part B - TSMNet and EEG-SimpleConv (development study)

Run 2026-11-15T07:43:31 | code release 4.5.5 | addendum 56801611356f | implementation e7c74de8a475 | Part B settings 5cc011fa0923 | session-2 manifest e996a207cb41 | total 259.1 min

Development evidence only (docs/DEV_PLAN_V45.md section 9, docs/DEV_PLAN_V45_PART_B.md): no test, no alpha; every interval is an unadjusted 95% bootstrap interval, subjects resampled within dataset. Differences in percentage points (pp) of balanced accuracy.

Completeness: 28 of 28 checks passed (tables/V45B_completeness.csv).

## 1. Part A systems recomputed in Part B against the locked Part A table

| Model | Rows_Part_A | Rows_Part_B | Matched | Max_Abs_Diff_BAcc | Max_Abs_Diff_Brier | Ok |
|---|---|---|---|---|---|---|
| EEGNet-DANN | 3321 | 3321 | 3321 | 1.1102230246251565e-16 | 9.71445146547012e-17 | True |
| Ensemble FBCSP+TS+DANN | 3321 | 3321 | 3321 | 1.1102230246251565e-16 | 9.71445146547012e-17 | True |
| FBCSP | 3321 | 3321 | 3321 | 1.1102230246251565e-16 | 9.71445146547012e-17 | True |
| TS-LDA | 3321 | 3321 | 3321 | 1.1102230246251565e-16 | 9.8879238130678e-17 | True |

## 2. Training of the new networks (per fold)

| Model | Folds | From_Cache | Seconds_Mean | Loss_First | Loss_Last | Nu |
|---|---|---|---|---|---|---|
| EEG-SimpleConv | 45 | 0 | 133.417 | 1.172 | 0.705 | - |
| TSMNet | 45 | 0 | 93.691 | 0.665 | 0.425 | 2.456 |

## 3. Replacement rule (plan section 9)

A new model may replace a member only if, for ZS_Static and FT_New in session 1 and session 2, the lower bound of (new - replaced) is >= -0.5 pp.

| New | Replaces | Rule_Rows_Passed | Rule_Rows | Worst_Lower_Bound_pp | Verdict |
|---|---|---|---|---|---|
| TSMNet | TS-LDA | 4 | 4 | +0.10 | may replace |
| EEG-SimpleConv | EEGNet-DANN | 0 | 4 | -4.56 | does not replace |


All arms (rule arms marked):

| Comparison | New | Reference | Session | Arm | N_Subjects | Mean_New_pct | Mean_Reference_pct | Diff [95% interval] | Rule_Arm | Not_Worse_Than_Margin |
|---|---|---|---|---|---|---|---|---|---|---|
| replacement | TSMNet | TS-LDA | 1 | ZS_Static | 123 | 70.44 | 68.60 | +1.84 [+0.73, +2.97] | True | True |
| replacement | TSMNet | TS-LDA | 1 | ZS_CTTEA | 123 | 71.30 | 70.19 | +1.11 [+0.11, +2.12] | False | True |
| replacement | TSMNet | TS-LDA | 1 | FT_New | 123 | 70.94 | 69.54 | +1.40 [+0.35, +2.48] | True | True |
| replacement | TSMNet | TS-LDA | 2 | ZS_Static | 123 | 71.92 | 70.17 | +1.75 [+0.70, +2.83] | True | True |
| replacement | TSMNet | TS-LDA | 2 | ZS_CTTEA | 123 | 73.18 | 71.51 | +1.67 [+0.65, +2.68] | False | True |
| replacement | TSMNet | TS-LDA | 2 | FT_New | 123 | 72.63 | 71.53 | +1.10 [+0.10, +2.08] | True | True |
| replacement | TSMNet | TS-LDA | 2 | Carry | 123 | 72.61 | 70.65 | +1.96 [+0.89, +3.05] | False | True |
| replacement | TSMNet | TS-LDA | 2 | Carry_CTTEA | 123 | 73.79 | 71.85 | +1.94 [+0.91, +2.92] | False | True |
| replacement | TSMNet | TS-LDA | 2 | Carry_FT_New | 123 | 72.70 | 71.05 | +1.64 [+0.60, +2.69] | False | True |
| replacement | EEG-SimpleConv | EEGNet-DANN | 1 | ZS_Static | 123 | 68.61 | 71.31 | -2.70 [-4.02, -1.36] | True | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 1 | ZS_CTTEA | 123 | 69.36 | 71.94 | -2.58 [-3.99, -1.15] | False | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 1 | FT_New | 123 | 68.82 | 72.03 | -3.21 [-4.48, -1.93] | True | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | ZS_Static | 123 | 69.67 | 72.40 | -2.72 [-4.25, -1.19] | True | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | ZS_CTTEA | 123 | 70.20 | 72.86 | -2.66 [-4.17, -1.15] | False | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | FT_New | 123 | 70.25 | 73.35 | -3.11 [-4.56, -1.62] | True | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | Carry | 123 | 70.18 | 72.96 | -2.77 [-4.22, -1.32] | False | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | Carry_CTTEA | 123 | 70.63 | 73.56 | -2.92 [-4.36, -1.48] | False | False |
| replacement | EEG-SimpleConv | EEGNet-DANN | 2 | Carry_FT_New | 123 | 70.31 | 73.10 | -2.79 [-4.23, -1.34] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 1 | ZS_Static | 123 | 70.44 | 71.31 | -0.87 [-2.45, +0.75] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 1 | ZS_CTTEA | 123 | 71.30 | 71.94 | -0.65 [-2.32, +1.03] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 1 | FT_New | 123 | 70.94 | 72.03 | -1.09 [-2.63, +0.49] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | ZS_Static | 123 | 71.92 | 72.40 | -0.47 [-2.36, +1.43] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | ZS_CTTEA | 123 | 73.18 | 72.86 | +0.32 [-1.55, +2.18] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | FT_New | 123 | 72.63 | 73.35 | -0.72 [-2.60, +1.13] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | Carry | 123 | 72.61 | 72.96 | -0.34 [-2.15, +1.46] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | Carry_CTTEA | 123 | 73.79 | 73.56 | +0.24 [-1.57, +2.01] | False | False |
| descriptive | TSMNet | EEGNet-DANN | 2 | Carry_FT_New | 123 | 72.70 | 73.10 | -0.40 [-2.20, +1.40] | False | False |


## 4. Variant ensembles against Ensemble FBCSP+TS+DANN (descriptive)

| New | Session | Arm | N_Subjects | Mean_New_pct | Mean_Reference_pct | Diff [95% interval] |
|---|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | 1 | ZS_Static | 123 | 73.43 | 72.19 | +1.24 [+0.60, +1.89] |
| Ensemble FBCSP+TSMNet+DANN | 1 | ZS_CTTEA | 123 | 74.76 | 73.69 | +1.07 [+0.53, +1.63] |
| Ensemble FBCSP+TSMNet+DANN | 1 | FT_New | 123 | 74.21 | 73.17 | +1.05 [+0.53, +1.59] |
| Ensemble FBCSP+TSMNet+DANN | 2 | ZS_Static | 123 | 74.81 | 73.81 | +1.00 [+0.43, +1.57] |
| Ensemble FBCSP+TSMNet+DANN | 2 | ZS_CTTEA | 123 | 76.11 | 74.94 | +1.17 [+0.60, +1.74] |
| Ensemble FBCSP+TSMNet+DANN | 2 | FT_New | 123 | 75.95 | 74.98 | +0.97 [+0.42, +1.53] |
| Ensemble FBCSP+TSMNet+DANN | 2 | Carry | 123 | 75.79 | 74.34 | +1.45 [+0.89, +2.02] |
| Ensemble FBCSP+TSMNet+DANN | 2 | Carry_CTTEA | 123 | 76.89 | 75.61 | +1.28 [+0.72, +1.81] |
| Ensemble FBCSP+TSMNet+DANN | 2 | Carry_FT_New | 123 | 75.85 | 74.59 | +1.26 [+0.73, +1.80] |
| Ensemble FBCSP+TS+SimpleConv | 1 | ZS_Static | 123 | 70.89 | 72.19 | -1.31 [-2.10, -0.52] |
| Ensemble FBCSP+TS+SimpleConv | 1 | ZS_CTTEA | 123 | 71.92 | 73.69 | -1.77 [-2.51, -1.03] |
| Ensemble FBCSP+TS+SimpleConv | 1 | FT_New | 123 | 71.63 | 73.17 | -1.54 [-2.28, -0.80] |
| Ensemble FBCSP+TS+SimpleConv | 2 | ZS_Static | 123 | 72.34 | 73.81 | -1.47 [-2.32, -0.63] |
| Ensemble FBCSP+TS+SimpleConv | 2 | ZS_CTTEA | 123 | 73.23 | 74.94 | -1.71 [-2.49, -0.95] |
| Ensemble FBCSP+TS+SimpleConv | 2 | FT_New | 123 | 73.77 | 74.98 | -1.20 [-1.96, -0.45] |
| Ensemble FBCSP+TS+SimpleConv | 2 | Carry | 123 | 73.15 | 74.34 | -1.20 [-1.95, -0.45] |
| Ensemble FBCSP+TS+SimpleConv | 2 | Carry_CTTEA | 123 | 73.94 | 75.61 | -1.67 [-2.39, -0.96] |
| Ensemble FBCSP+TS+SimpleConv | 2 | Carry_FT_New | 123 | 73.26 | 74.59 | -1.32 [-2.06, -0.59] |


## 5. Contrasts of the new systems (plan section 5, descriptive)

| Model | Contrast | Label | N_Subjects | Mean [95% interval] |
|---|---|---|---|---|
| TSMNet | X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +1.26 [+0.92, +1.62] |
| TSMNet | X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +0.86 [+0.54, +1.20] |
| TSMNet | X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.69 [+0.50, +0.89] |
| TSMNet | X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +1.87 [+1.47, +2.28] |
| TSMNet | X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.61 [+0.39, +0.83] |
| TSMNet | X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.01 [-0.26, +0.22] |
| TSMNet | X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +1.16 [+0.76, +1.57] |
| TSMNet | X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.08 [-0.04, +0.21] |
| TSMNet | X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | +0.07 [-0.12, +0.26] |
| TSMNet | X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.48 [-3.15, +0.19] |
| TSMNet | X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -1.88 [-3.46, -0.30] |
| TSMNet | X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.50 [+0.28, +0.71] |
| TSMNet | X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +0.71 [+0.46, +0.97] |
| TSMNet | X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.21 [-0.10, +0.52] |
| EEG-SimpleConv | X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +0.52 [+0.14, +0.91] |
| EEG-SimpleConv | X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +0.75 [+0.37, +1.15] |
| EEG-SimpleConv | X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.51 [+0.11, +0.92] |
| EEG-SimpleConv | X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +0.96 [+0.47, +1.49] |
| EEG-SimpleConv | X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.44 [+0.11, +0.79] |
| EEG-SimpleConv | X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.06 [-0.46, +0.31] |
| EEG-SimpleConv | X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.39 [-0.06, +0.82] |
| EEG-SimpleConv | X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.12 [-0.00, +0.25] |
| EEG-SimpleConv | X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | +0.06 [-0.28, +0.39] |
| EEG-SimpleConv | X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.06 [-2.47, +0.33] |
| EEG-SimpleConv | X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -0.84 [-2.21, +0.56] |
| EEG-SimpleConv | X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.21 [-0.11, +0.54] |
| EEG-SimpleConv | X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +0.58 [+0.16, +1.01] |
| EEG-SimpleConv | X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.37 [-0.09, +0.85] |
| Ensemble FBCSP+TSMNet+DANN | X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +1.30 [+0.88, +1.75] |
| Ensemble FBCSP+TSMNet+DANN | X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +1.33 [+0.91, +1.78] |
| Ensemble FBCSP+TSMNet+DANN | X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.99 [+0.64, +1.34] |
| Ensemble FBCSP+TSMNet+DANN | X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +2.08 [+1.56, +2.62] |
| Ensemble FBCSP+TSMNet+DANN | X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.78 [+0.48, +1.08] |
| Ensemble FBCSP+TSMNet+DANN | X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.15 [-0.49, +0.19] |
| Ensemble FBCSP+TSMNet+DANN | X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.94 [+0.44, +1.46] |
| Ensemble FBCSP+TSMNet+DANN | X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.05 [-0.06, +0.16] |
| Ensemble FBCSP+TSMNet+DANN | X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | -0.10 [-0.41, +0.21] |
| Ensemble FBCSP+TSMNet+DANN | X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.38 [-3.00, +0.25] |
| Ensemble FBCSP+TSMNet+DANN | X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -1.35 [-2.80, +0.11] |
| Ensemble FBCSP+TSMNet+DANN | X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.78 [+0.43, +1.16] |
| Ensemble FBCSP+TSMNet+DANN | X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +1.14 [+0.77, +1.53] |
| Ensemble FBCSP+TSMNet+DANN | X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.36 [-0.08, +0.81] |
| Ensemble FBCSP+TS+SimpleConv | X1 | Online alignment, session 2 (ZS CausalTTEA - ZS static) | 123 | +0.89 [+0.47, +1.33] |
| Ensemble FBCSP+TS+SimpleConv | X1s1 | Online alignment, session 1 (ZS CausalTTEA - ZS static) | 123 | +1.03 [+0.62, +1.46] |
| Ensemble FBCSP+TS+SimpleConv | X2a | Carry-over against nothing (Carry - ZS static) | 123 | +0.81 [+0.37, +1.24] |
| Ensemble FBCSP+TS+SimpleConv | X2b | Carry-over + online alignment against nothing (Carry_CTTEA - ZS static) | 123 | +1.60 [+1.03, +2.20] |
| Ensemble FBCSP+TS+SimpleConv | X2c | Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA) | 123 | +0.71 [+0.31, +1.12] |
| Ensemble FBCSP+TS+SimpleConv | X3a | Carry-over against 20 new labels (Carry - FT new) | 123 | -0.63 [-1.00, -0.27] |
| Ensemble FBCSP+TS+SimpleConv | X3b | Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new) | 123 | +0.17 [-0.31, +0.67] |
| Ensemble FBCSP+TS+SimpleConv | X4a | 20 new labels on top of carry-over (Carry_FT_New - Carry) | 123 | +0.12 [-0.01, +0.25] |
| Ensemble FBCSP+TS+SimpleConv | X4b | Carry-over on top of 20 new labels (Carry_FT_New - FT new) | 123 | -0.51 [-0.84, -0.19] |
| Ensemble FBCSP+TS+SimpleConv | X5L | Session loss, static (ZS static session 1 - session 2) | 123 | -1.45 [-3.02, +0.12] |
| Ensemble FBCSP+TS+SimpleConv | X5Lo | Session loss, online alignment (ZS CausalTTEA session 1 - session 2) | 123 | -1.31 [-2.80, +0.20] |
| Ensemble FBCSP+TS+SimpleConv | X6a | Value of 20 labels, session 1 (FT new - ZS static) | 123 | +0.74 [+0.40, +1.09] |
| Ensemble FBCSP+TS+SimpleConv | X6b | Value of 20 labels, session 2 (FT new - ZS static) | 123 | +1.43 [+1.02, +1.87] |
| Ensemble FBCSP+TS+SimpleConv | X6 | Value of 20 labels, session 2 minus session 1 | 123 | +0.69 [+0.26, +1.14] |


## 6. Selection rule of plan section 7 applied to the variant ensembles (descriptive)

| Model | Arm | Mean_BAcc_pct | Diff_To_Best_pp | CI_Low_pp | Not_Worse_Than_Margin | New_Labels | Selected |
|---|---|---|---|---|---|---|---|
| Ensemble FBCSP+TSMNet+DANN | ZS_Static | 74.81 | -2.08 | -2.62 | False | 0 | False |
| Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | 76.11 | -0.78 | -1.08 | False | 0 | False |
| Ensemble FBCSP+TSMNet+DANN | FT_New | 75.95 | -0.94 | -1.46 | False | 20 | False |
| Ensemble FBCSP+TSMNet+DANN | Carry | 75.79 | -1.09 | -1.59 | False | 0 | False |
| Ensemble FBCSP+TSMNet+DANN | Carry_CTTEA | 76.89 | +0.00 | +0.00 | True | 0 | True |
| Ensemble FBCSP+TSMNet+DANN | Carry_FT_New | 75.85 | -1.04 | -1.51 | False | 20 | False |
| Ensemble FBCSP+TS+SimpleConv | ZS_Static | 72.34 | -1.60 | -2.20 | False | 0 | False |
| Ensemble FBCSP+TS+SimpleConv | ZS_CTTEA | 73.23 | -0.71 | -1.12 | False | 0 | False |
| Ensemble FBCSP+TS+SimpleConv | FT_New | 73.77 | -0.17 | -0.67 | False | 20 | False |
| Ensemble FBCSP+TS+SimpleConv | Carry | 73.15 | -0.79 | -1.26 | False | 0 | False |
| Ensemble FBCSP+TS+SimpleConv | Carry_CTTEA | 73.94 | +0.00 | +0.00 | True | 0 | True |
| Ensemble FBCSP+TS+SimpleConv | Carry_FT_New | 73.26 | -0.67 | -1.13 | False | 20 | False |


## 7. Timing

| Stage | Label | Minutes | Status |
|---|---|---|---|
| M | session-2 manifest and SHA-256 | 0.02 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 0.0 | ok |
| E | Part B units (new networks, all arms) | 258.86 | ok |
| T | replacement rule, ensembles, contrasts | 0.06 | ok |
