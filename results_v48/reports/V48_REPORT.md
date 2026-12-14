# ProjectEEG v4.8: descriptive analysis

Mode: v4.8 descriptive analysis. Code release 4.8.2. Plan `docs/DESCRIPTIVE_PLAN_V48.md` 3a6e6665bafa; CONFIG V48 2ee95f23738d. Run time 1099.1 min.

v4.8 is descriptive: it tests no hypothesis and adds no confirmatory claim. Every dataset in it was used before (v4.1 to v4.7.2), so results on it were known when the plan was written.

## A. Checks before the units

- Frozen check: 42 rows, all as frozen.
- Inputs: every file as imported (SHA-256), manifests and locked tables as frozen
- Public commit of the plan and the code: HEAD 9525bc1800a030efab9d74be86addf71728f3444; committed and pushed; remote branches origin/HEAD -> origin/main, origin/main; uncommitted files under code/docs/tests/README.md: 0.
- Stage V (v4.1 Stage B of BNCI2014_001 recomputed, weight cache off): equal within 1e-9 (max abs difference 1.1102230246251565e-16).
- Preflight (plan 3.3): as expected.

| Item | Expected | Found | Ok |
|---|---|---|---|
| datasets not analysed | BNCI2014_001; Cho2017; Liu2024; PhysionetMI; Shin2017A; Yang2025 | BNCI2014_001; Cho2017; Liu2024; PhysionetMI; Shin2017A; Yang2025 | True |
| datasets apart by O2 | Batista2022 | Batista2022 | True |
| subject-sessions excluded | ('Dreyer2023', '1', '13', 'R3'); ('Dreyer2023', '1', '14', 'R3'); ('Dreyer2023', '1', '41', 'R5'); ('Forenzo2023', '1', '10', 'R2'); ('Stieger2021', '1', '33', 'R6') | ('Dreyer2023', '1', '13', 'R3'); ('Dreyer2023', '1', '14', 'R3'); ('Dreyer2023', '1', '41', 'R5'); ('Forenzo2023', '1', '10', 'R2'); ('Stieger2021', '1', '33', 'R6') | True |
| repeated-trial flags (R6, kept) | ('Dreyer2023', '1', '29') | ('Dreyer2023', '1', '29') | True |
| trials above 5,000 uV (kept subject-sessions) | ('Dreyer2023', '1', '4', '15'); ('Dreyer2023', '1', '4', '16'); ('Dreyer2023', '1', '4', '197'); ('Dreyer2023', '1', '4', '24'); ('Dreyer2023', '1', '4', '99'); ('Dreyer2023', '1', '9', '63'); ('Leeuwis2021', '1', '10', '131'); ('Leeuwis2021', '1', '3', '82'); ('Ma2022', 'ses-01', '2', '0'); ('Ma2022', 'ses-02', '2', '78'); ('Ma2022', 'ses-04', '12', '59'); ('Wang2025', '1', '2', '120'); ('Wang2025', '2', '2', '140'); ('XEnvHybridGraz', 'ses-01', '39', '40'); ('XEnvHybridGraz', 'ses-01', '52', '78'); ('Zhou2020', '2', '19', '20'); ('Zhou2020', '2', '19', '21'); ('Zhou2020', '2', '19', '60'); ('Zhou2020', '2', '5', '106') | ('Dreyer2023', '1', '4', '15'); ('Dreyer2023', '1', '4', '16'); ('Dreyer2023', '1', '4', '197'); ('Dreyer2023', '1', '4', '24'); ('Dreyer2023', '1', '4', '99'); ('Dreyer2023', '1', '9', '63'); ('Leeuwis2021', '1', '10', '131'); ('Leeuwis2021', '1', '3', '82'); ('Ma2022', 'ses-01', '2', '0'); ('Ma2022', 'ses-02', '2', '78'); ('Ma2022', 'ses-04', '12', '59'); ('Wang2025', '1', '2', '120'); ('Wang2025', '2', '2', '140'); ('XEnvHybridGraz', 'ses-01', '39', '40'); ('XEnvHybridGraz', 'ses-01', '52', '78'); ('Zhou2020', '2', '19', '20'); ('Zhou2020', '2', '19', '21'); ('Zhou2020', '2', '19', '60'); ('Zhou2020', '2', '5', '106') | True |
| of them in a calibration block | ('Dreyer2023', '1', '4', '15'); ('Dreyer2023', '1', '4', '16'); ('Ma2022', 'ses-01', '2', '0') | ('Dreyer2023', '1', '4', '15'); ('Dreyer2023', '1', '4', '16'); ('Ma2022', 'ses-01', '2', '0') | True |
| subjects per dataset-session | Alawieh2025/1=27; Batista2022/1=20; Brandl2020/1=16; Dreyer2023/1=84; Farabbi2020/1=12; Farabbi2020/2=12; Forenzo2023/1=24; Kumar2024/1=18; Kumar2024/2=18; Lee2019_MI/1=54; Lee2019_MI/2=54; Leeuwis2021/1=55; Ma2022/ses-01=24; Ma2022/ses-02=20; Ma2022/ses-03=22; Ma2022/ses-04=20; Ma2022/ses-05=22; Pan2023/1=14; Pan2023/2=14; Pan2025/1=10; Pan2025/2=10; Stieger2021/1=59; Stieger2021/2=59; Wang2025/1=15; Wang2025/2=15; Weibo2014/1=10; XEnvGraz/ses-01=14; XEnvGraz/ses-02=14; XEnvHybridGraz/ses-01=46; XEnvHybridGraz/ses-02=48; Zhou2020/1=20; Zhou2020/2=20 | Alawieh2025/1=27; Batista2022/1=20; Brandl2020/1=16; Dreyer2023/1=84; Farabbi2020/1=12; Farabbi2020/2=12; Forenzo2023/1=24; Kumar2024/1=18; Kumar2024/2=18; Lee2019_MI/1=54; Lee2019_MI/2=54; Leeuwis2021/1=55; Ma2022/ses-01=24; Ma2022/ses-02=20; Ma2022/ses-03=22; Ma2022/ses-04=20; Ma2022/ses-05=22; Pan2023/1=14; Pan2023/2=14; Pan2025/1=10; Pan2025/2=10; Stieger2021/1=59; Stieger2021/2=59; Wang2025/1=15; Wang2025/2=15; Weibo2014/1=10; XEnvGraz/ses-01=14; XEnvGraz/ses-02=14; XEnvHybridGraz/ses-01=46; XEnvHybridGraz/ses-02=48; Zhou2020/1=20; Zhou2020/2=20 | True |
| v4.7 subjects whose first session is not ses-01 | ('Ma2022', '16', 'ses-05'); ('XEnvHybridGraz', '60', 'ses-02'); ('XEnvHybridGraz', '61', 'ses-02'); ('XEnvHybridGraz', '74', 'ses-02'); ('XEnvHybridGraz', '75', 'ses-02'); ('XEnvHybridGraz', '76', 'ses-02'); ('XEnvHybridGraz', '77', 'ses-02'); ('XEnvHybridGraz', '78', 'ses-02') | ('Ma2022', '16', 'ses-05'); ('XEnvHybridGraz', '60', 'ses-02'); ('XEnvHybridGraz', '61', 'ses-02'); ('XEnvHybridGraz', '74', 'ses-02'); ('XEnvHybridGraz', '75', 'ses-02'); ('XEnvHybridGraz', '76', 'ses-02'); ('XEnvHybridGraz', '77', 'ses-02'); ('XEnvHybridGraz', '78', 'ses-02') | True |
| v4.7.2 subject-sessions not usable by amendment 1 R3 (manifest status, inherited) | ('Ma2022', '15', 'ses-02'); ('Ma2022', '15', 'ses-04'); ('Ma2022', '15', 'ses-05'); ('Ma2022', '16', 'ses-01'); ('Ma2022', '16', 'ses-02'); ('Ma2022', '16', 'ses-03'); ('Ma2022', '16', 'ses-04'); ('Ma2022', '17', 'ses-03'); ('Ma2022', '17', 'ses-04'); ('Ma2022', '18', 'ses-04'); ('Ma2022', '18', 'ses-05'); ('Ma2022', '19', 'ses-02'); ('Ma2022', '20', 'ses-02'); ('Ma2022', '20', 'ses-03'); ('Ma2022', '8', 'ses-05'); ('Ma2022', '9', 'ses-02'); ('XEnvHybridGraz', '60', 'ses-01'); ('XEnvHybridGraz', '61', 'ses-01') | ('Ma2022', '15', 'ses-02'); ('Ma2022', '15', 'ses-04'); ('Ma2022', '15', 'ses-05'); ('Ma2022', '16', 'ses-01'); ('Ma2022', '16', 'ses-02'); ('Ma2022', '16', 'ses-03'); ('Ma2022', '16', 'ses-04'); ('Ma2022', '17', 'ses-03'); ('Ma2022', '17', 'ses-04'); ('Ma2022', '18', 'ses-04'); ('Ma2022', '18', 'ses-05'); ('Ma2022', '19', 'ses-02'); ('Ma2022', '20', 'ses-02'); ('Ma2022', '20', 'ses-03'); ('Ma2022', '8', 'ses-05'); ('Ma2022', '9', 'ses-02'); ('XEnvHybridGraz', '60', 'ses-01'); ('XEnvHybridGraz', '61', 'ses-01') | True |
| Q1 subjects per dataset (first session) | Brandl2020=16; Dreyer2023=84; Farabbi2020=12; Forenzo2023=24; Kumar2024=18; Lee2019_MI=54; Leeuwis2021=55; Ma2022=25; Pan2023=14; Pan2025=10; Stieger2021=59; Wang2025=15; Weibo2014=10; XEnvGraz=14; XEnvHybridGraz=48; Zhou2020=20 | Brandl2020=16; Dreyer2023=84; Farabbi2020=12; Forenzo2023=24; Kumar2024=18; Lee2019_MI=54; Leeuwis2021=55; Ma2022=25; Pan2023=14; Pan2025=10; Stieger2021=59; Wang2025=15; Weibo2014=10; XEnvGraz=14; XEnvHybridGraz=48; Zhou2020=20 | True |

## B. Reproduction check and completeness

Stage R:

| Check | Locked_Rows | Found_Rows | Missing | Extra | Duplicated_Keys | Max_Abs_Diff_BAcc | Max_Abs_Diff_Brier | Ok |
|---|---|---|---|---|---|---|---|---|
| Stage R: v4.6 Pan2025 replicate 1 | 540 | 540 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| Stage R: v4.7.2 XEnvGraz ses-01 replicate 1 | 252 | 252 | 0 | 0 | 0 | 5.55e-17 | 8.33e-17 | True |

Full reproduction check:

| Check | Locked_Rows | Found_Rows | Missing | Extra | Duplicated_Keys | Max_Abs_Diff_BAcc | Max_Abs_Diff_Brier | Ok |
|---|---|---|---|---|---|---|---|---|
| v4.6 Kumar2024 | 2916 | 2916 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| v4.6 Farabbi2020 | 1944 | 1944 | 0 | 0 | 0 | 5.55e-17 | 8.33e-17 | True |
| v4.6 Pan2023 | 2268 | 2268 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| v4.6 Pan2025 | 1620 | 1620 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| v4.6 Wang2025 | 2430 | 2430 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| v4.6 Zhou2020 | 3240 | 3240 | 0 | 0 | 0 | 1.11e-16 | 8.33e-17 | True |
| v4.7.2 XEnvGraz, replicates 1-3 | 1512 | 1512 | 0 | 0 | 0 | 1.11e-16 | 8.33e-17 | True |
| v4.7.2 XEnvHybridGraz, replicates 1-3 | 5076 | 5076 | 0 | 0 | 0 | 1.11e-16 | 9.71e-17 | True |
| v4.7.2 Ma2022, replicates 1-3 | 5832 | 5832 | 0 | 0 | 0 | 5.55e-17 | 8.33e-17 | True |

v4.5 Part B (reported, no stop):

| Check | Locked_Rows | Found_Rows | Missing | Extra | Duplicated_Keys | Max_Abs_Diff_BAcc | Max_Abs_Diff_Brier | Ok | Note |
|---|---|---|---|---|---|---|---|---|---|
| v4.5 Part B Lee2019_MI (reported, no stop) | 8748 | 8748 | 0 | 0 | 0 | 1.11e-16 | 9.89e-17 | True | - |
| v4.5 Part B Stieger2021 | 12960 | 9558 | - | - | - | - | - | - | not comparable: N 59 here against 60 in Part B (sub-33 excluded by R6) |

Completeness gate: complete (66 of 66 checks).

## C. Q1 and Q2: first session, cold start

D1 = ZS_CTTEA - FT_New, D2 = ZS_CTTEA - ZS_Static, D3 = FT_New - ZS_Static (pp). Main statistic: mean of dataset means with its conditional 95% interval (datasets fixed); RE = DerSimonian-Laird with the HKSJ interval; PI = 95% prediction interval.

System. Scope 'reported apart' = Batista2022 (O2) and Alawieh2025 (stress set), first session, not in the main means (plan 3.2 and 3.3); with K = 2 only the conditional statistic and the DerSimonian-Laird estimate.

| Scope | Contrast | K | N | Estimate_pp | CI95_Lo | CI95_Hi | RE_pp | RE_HKSJ_CI_Lo | RE_HKSJ_CI_Hi | RE_PI_Lo | RE_PI_Hi | Subject_Weighted_pp | Share_Below_m2_pct | Share_Above_p2_pct | Small_K | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | D1 | 16 | 478 | +0.67 | +0.37 | +0.96 | +0.62 | +0.25 | +0.98 | -0.34 | +1.57 | +0.74 | 10.67 | 25.10 | all statistics |  |
| all | D2 | 16 | 478 | +1.19 | +0.87 | +1.50 | +1.04 | +0.68 | +1.40 | -0.01 | +2.09 | +1.24 | 5.65 | 26.15 | all statistics |  |
| all | D3 | 16 | 478 | +0.52 | +0.32 | +0.73 | +0.47 | +0.22 | +0.71 | -0.13 | +1.06 | +0.50 | 5.44 | 15.06 | all statistics |  |
| development | D1 | 6 | 247 | +0.65 | +0.09 | +1.21 | +0.62 | +0.06 | +1.18 | -0.27 | +1.51 | +0.65 | 10.12 | 23.48 | all statistics |  |
| development | D2 | 6 | 247 | +1.22 | +0.67 | +1.76 | +1.15 | +0.73 | +1.57 | +0.69 | +1.60 | +1.20 | 6.07 | 25.51 | all statistics |  |
| development | D3 | 6 | 247 | +0.56 | +0.26 | +0.87 | +0.47 | +0.21 | +0.73 | +0.11 | +0.83 | +0.55 | 4.45 | 12.96 | all statistics |  |
| first tested in v4.4 | D1 | 7 | 144 | +0.91 | +0.51 | +1.32 | +0.84 | +0.24 | +1.45 | -0.32 | +2.01 | +1.19 | 9.03 | 30.56 | all statistics |  |
| first tested in v4.4 | D2 | 7 | 144 | +1.21 | +0.76 | +1.66 | +1.11 | +0.19 | +2.03 | -1.24 | +3.45 | +1.48 | 5.56 | 29.86 | all statistics |  |
| first tested in v4.4 | D3 | 7 | 144 | +0.30 | -0.01 | +0.60 | +0.32 | -0.20 | +0.84 | -0.84 | +1.48 | +0.28 | 5.56 | 11.81 | all statistics |  |
| first tested in v4.7 | D1 | 3 | 87 | +0.11 | -0.47 | +0.69 | +0.12 | -2.30 | +2.55 | -12.65 | +12.90 | +0.23 | 14.94 | 20.69 | all statistics | two of its three datasets from one lab (XEnvGraz, XEnvHybridGraz): not independent |
| first tested in v4.7 | D2 | 3 | 87 | +1.07 | +0.38 | +1.76 | +0.82 | -0.68 | +2.33 | -5.03 | +6.68 | +0.94 | 4.60 | 21.84 | all statistics | two of its three datasets from one lab (XEnvGraz, XEnvHybridGraz): not independent |
| first tested in v4.7 | D3 | 3 | 87 | +0.96 | +0.41 | +1.51 | +0.85 | -1.09 | +2.78 | -8.95 | +10.64 | +0.71 | 8.05 | 26.44 | all statistics | two of its three datasets from one lab (XEnvGraz, XEnvHybridGraz): not independent |
| reported apart | D1 | 2 | 47 | +1.19 | +0.24 | +2.13 | +1.06 | - | - | - | - | +1.23 | 17.02 | 34.04 | K = 2: no HKSJ interval, no prediction interval |  |
| reported apart | D2 | 2 | 47 | +1.85 | +0.93 | +2.78 | +1.66 | - | - | - | - | +1.94 | 4.26 | 38.30 | K = 2: no HKSJ interval, no prediction interval |  |
| reported apart | D3 | 2 | 47 | +0.66 | +0.10 | +1.23 | +0.45 | - | - | - | - | +0.71 | 8.51 | 25.53 | K = 2: no HKSJ interval, no prediction interval |  |

## D. Q3: returning user (session 2, session-1 labels carried over)

D1b = Carry_CTTEA - FT_New, D2b = Carry_CTTEA - ZS_Static (pp), on the eight datasets whose second session was built for v4.5 and v4.6.

| Scope | Contrast | K | N | Estimate_pp | CI95_Lo | CI95_Hi | RE_pp | RE_HKSJ_CI_Lo | RE_HKSJ_CI_Hi | RE_PI_Lo | RE_PI_Hi | Subject_Weighted_pp | Share_Below_m2_pct | Share_Above_p2_pct | Small_K | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | D1b | 8 | 202 | +1.02 | +0.60 | +1.44 | +0.96 | +0.55 | +1.38 | +0.54 | +1.39 | +1.00 | 10.89 | 25.25 | all statistics |  |
| all | D2b | 8 | 202 | +1.92 | +1.42 | +2.42 | +1.80 | +1.00 | +2.59 | -0.16 | +3.76 | +2.01 | 2.97 | 41.09 | all statistics |  |
| development of the protocol | D1b | 2 | 113 | +0.88 | +0.37 | +1.40 | +0.91 | - | - | - | - | +0.89 | 13.27 | 25.66 | K = 2: no HKSJ interval, no prediction interval |  |
| development of the protocol | D2b | 2 | 113 | +2.04 | +1.51 | +2.57 | +1.99 | - | - | - | - | +2.03 | 2.65 | 41.59 | K = 2: no HKSJ interval, no prediction interval |  |
| v4.6 data | D1b | 6 | 89 | +1.06 | +0.53 | +1.60 | +1.01 | +0.39 | +1.63 | +0.34 | +1.68 | +1.13 | 7.87 | 24.72 | all statistics |  |
| v4.6 data | D2b | 6 | 89 | +1.88 | +1.23 | +2.52 | +1.73 | +0.47 | +3.00 | -1.23 | +4.70 | +1.99 | 3.37 | 40.45 | all statistics |  |

## E. Members and comparator (same contrasts)

| Question | Scope | Model | Contrast | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|---|---|
| Q1 | all | FBCSP | D1 | 16 | 478 | +0.06 | -0.33 | +0.45 |
| Q1 | all | FBCSP | D2 | 16 | 478 | +0.95 | +0.59 | +1.31 |
| Q1 | all | FBCSP | D3 | 16 | 478 | +0.89 | +0.59 | +1.18 |
| Q1 | all | TS-LDA | D1 | 16 | 478 | -0.04 | -0.42 | +0.34 |
| Q1 | all | TS-LDA | D2 | 16 | 478 | +1.08 | +0.77 | +1.40 |
| Q1 | all | TS-LDA | D3 | 16 | 478 | +1.12 | +0.80 | +1.44 |
| Q1 | all | EEGNet-DANN | D1 | 16 | 478 | +0.16 | -0.14 | +0.47 |
| Q1 | all | EEGNet-DANN | D2 | 16 | 478 | +0.61 | +0.37 | +0.84 |
| Q1 | all | EEGNet-DANN | D3 | 16 | 478 | +0.44 | +0.18 | +0.71 |
| Q1 | all | TSMNet | D1 | 16 | 478 | +0.25 | +0.01 | +0.48 |
| Q1 | all | TSMNet | D2 | 16 | 478 | +0.93 | +0.72 | +1.14 |
| Q1 | all | TSMNet | D3 | 16 | 478 | +0.68 | +0.55 | +0.82 |
| Q1 | all | Ensemble FBCSP+TS+DANN | D1 | 16 | 478 | +0.07 | -0.29 | +0.43 |
| Q1 | all | Ensemble FBCSP+TS+DANN | D2 | 16 | 478 | +1.02 | +0.70 | +1.34 |
| Q1 | all | Ensemble FBCSP+TS+DANN | D3 | 16 | 478 | +0.95 | +0.67 | +1.23 |
| Q1 | reported apart | FBCSP | D1 | 2 | 47 | +0.03 | -0.94 | +1.00 |
| Q1 | reported apart | FBCSP | D2 | 2 | 47 | +1.31 | +0.38 | +2.24 |
| Q1 | reported apart | FBCSP | D3 | 2 | 47 | +1.28 | +0.47 | +2.09 |
| Q1 | reported apart | TS-LDA | D1 | 2 | 47 | +0.71 | -0.03 | +1.45 |
| Q1 | reported apart | TS-LDA | D2 | 2 | 47 | +1.65 | +0.94 | +2.35 |
| Q1 | reported apart | TS-LDA | D3 | 2 | 47 | +0.94 | +0.19 | +1.69 |
| Q1 | reported apart | EEGNet-DANN | D1 | 2 | 47 | +0.09 | -0.76 | +0.94 |
| Q1 | reported apart | EEGNet-DANN | D2 | 2 | 47 | +0.68 | -0.04 | +1.40 |
| Q1 | reported apart | EEGNet-DANN | D3 | 2 | 47 | +0.59 | -0.05 | +1.23 |
| Q1 | reported apart | TSMNet | D1 | 2 | 47 | +0.95 | +0.15 | +1.74 |
| Q1 | reported apart | TSMNet | D2 | 2 | 47 | +1.65 | +0.81 | +2.48 |
| Q1 | reported apart | TSMNet | D3 | 2 | 47 | +0.70 | +0.30 | +1.10 |
| Q1 | reported apart | Ensemble FBCSP+TS+DANN | D1 | 2 | 47 | +0.75 | -0.02 | +1.51 |
| Q1 | reported apart | Ensemble FBCSP+TS+DANN | D2 | 2 | 47 | +1.82 | +1.10 | +2.55 |
| Q1 | reported apart | Ensemble FBCSP+TS+DANN | D3 | 2 | 47 | +1.08 | +0.53 | +1.62 |
| Q3 | all | FBCSP | D1b | 8 | 202 | +0.46 | -0.03 | +0.96 |
| Q3 | all | FBCSP | D2b | 8 | 202 | +1.80 | +1.16 | +2.43 |
| Q3 | all | TS-LDA | D1b | 8 | 202 | +0.41 | -0.03 | +0.86 |
| Q3 | all | TS-LDA | D2b | 8 | 202 | +1.43 | +0.95 | +1.91 |
| Q3 | all | EEGNet-DANN | D1b | 8 | 202 | -0.04 | -0.44 | +0.35 |
| Q3 | all | EEGNet-DANN | D2b | 8 | 202 | +0.53 | +0.07 | +1.00 |
| Q3 | all | TSMNet | D1b | 8 | 202 | +0.63 | +0.24 | +1.01 |
| Q3 | all | TSMNet | D2b | 8 | 202 | +1.50 | +1.12 | +1.87 |
| Q3 | all | Ensemble FBCSP+TS+DANN | D1b | 8 | 202 | +0.68 | +0.18 | +1.17 |
| Q3 | all | Ensemble FBCSP+TS+DANN | D2b | 8 | 202 | +1.78 | +1.19 | +2.38 |

## F. Q4: sensitivity rows (system; subject-sessions removed from evaluation only)

Limitation: the flagged subject-sessions stay in the training folds of the other subjects, so S1-S4 show their effect on evaluation, not on training.

| Question | Contrast | Analysis | K | N | Estimate_pp | CI95_Lo | CI95_Hi | Removed |
|---|---|---|---|---|---|---|---|---|
| Q1 | D1 | main | 16 | 478 | +0.67 | +0.37 | +0.96 |  |
| Q1 | D1 | S1 without the subject-sessions with a trial above 5,000 uV | 16 | 470 | +0.65 | +0.36 | +0.95 | Dreyer2023 1 sub-4; Dreyer2023 1 sub-9; Leeuwis2021 1 sub-3; Leeuwis2021 1 sub-10; Ma2022 ses-01 sub-2; Wang2025 1 sub-2; XEnvHybridGraz ses-01 sub-39; XEnvHybridGraz ses-01 sub-52 |
| Q1 | D1 | S2 without the subject-sessions where the system or a member has G1 or G1b | 16 | 477 | +0.68 | +0.39 | +0.98 | Ma2022 ses-01 sub-2 |
| Q1 | D1 | S3 without the subject-sessions whose TSMNet clamp share is above 90% | 16 | 478 | +0.67 | +0.37 | +0.96 | none |
| Q1 | D1 | S4 without the subject-sessions with repeated-trial flags | 16 | 477 | +0.67 | +0.37 | +0.96 | Dreyer2023 1 sub-29 |
| Q1 | D1 | S5 with Batista2022 and Alawieh2025 added | 18 | 525 | +0.72 | +0.44 | +1.01 |  |
| Q1 | D1 | S6 without Dreyer2023 | 15 | 394 | +0.65 | +0.34 | +0.96 | Dreyer2023 |
| Q1 | D1 | S6 without Weibo2014 | 15 | 468 | +0.60 | +0.34 | +0.85 | Weibo2014 |
| Q1 | D1 | S6 without Brandl2020 | 15 | 462 | +0.66 | +0.35 | +0.97 | Brandl2020 |
| Q1 | D1 | S6 without Forenzo2023 | 15 | 454 | +0.76 | +0.46 | +1.07 | Forenzo2023 |
| Q1 | D1 | S6 without Lee2019_MI | 15 | 424 | +0.66 | +0.35 | +0.97 | Lee2019_MI |
| Q1 | D1 | S6 without Stieger2021 | 15 | 419 | +0.67 | +0.36 | +0.99 | Stieger2021 |
| Q1 | D1 | S6 without Kumar2024 | 15 | 460 | +0.61 | +0.31 | +0.92 | Kumar2024 |
| Q1 | D1 | S6 without Farabbi2020 | 15 | 466 | +0.67 | +0.36 | +0.98 | Farabbi2020 |
| Q1 | D1 | S6 without Leeuwis2021 | 15 | 423 | +0.58 | +0.27 | +0.88 | Leeuwis2021 |
| Q1 | D1 | S6 without Pan2023 | 15 | 464 | +0.65 | +0.35 | +0.95 | Pan2023 |
| Q1 | D1 | S6 without Pan2025 | 15 | 468 | +0.64 | +0.33 | +0.95 | Pan2025 |
| Q1 | D1 | S6 without Wang2025 | 15 | 463 | +0.68 | +0.38 | +0.99 | Wang2025 |
| Q1 | D1 | S6 without Zhou2020 | 15 | 458 | +0.70 | +0.39 | +1.01 | Zhou2020 |
| Q1 | D1 | S6 without XEnvGraz | 15 | 464 | +0.67 | +0.37 | +0.98 | XEnvGraz |
| Q1 | D1 | S6 without XEnvHybridGraz | 15 | 430 | +0.66 | +0.35 | +0.97 | XEnvHybridGraz |
| Q1 | D1 | S6 without Ma2022 | 15 | 453 | +0.78 | +0.47 | +1.08 | Ma2022 |
| Q1 | D1 | S7 without Ma2022 | 15 | 453 | +0.78 | +0.47 | +1.08 | Ma2022 |
| Q1 | D2 | main | 16 | 478 | +1.19 | +0.87 | +1.50 |  |
| Q1 | D2 | S1 without the subject-sessions with a trial above 5,000 uV | 16 | 470 | +1.17 | +0.85 | +1.48 | Dreyer2023 1 sub-4; Dreyer2023 1 sub-9; Leeuwis2021 1 sub-3; Leeuwis2021 1 sub-10; Ma2022 ses-01 sub-2; Wang2025 1 sub-2; XEnvHybridGraz ses-01 sub-39; XEnvHybridGraz ses-01 sub-52 |
| Q1 | D2 | S2 without the subject-sessions where the system or a member has G1 or G1b | 16 | 477 | +1.19 | +0.87 | +1.50 | Ma2022 ses-01 sub-2 |
| Q1 | D2 | S3 without the subject-sessions whose TSMNet clamp share is above 90% | 16 | 478 | +1.19 | +0.87 | +1.50 | none |
| Q1 | D2 | S4 without the subject-sessions with repeated-trial flags | 16 | 477 | +1.19 | +0.88 | +1.50 | Dreyer2023 1 sub-29 |
| Q1 | D2 | S5 with Batista2022 and Alawieh2025 added | 18 | 525 | +1.26 | +0.96 | +1.56 |  |
| Q1 | D2 | S6 without Dreyer2023 | 15 | 394 | +1.18 | +0.85 | +1.51 | Dreyer2023 |
| Q1 | D2 | S6 without Weibo2014 | 15 | 468 | +1.13 | +0.85 | +1.41 | Weibo2014 |
| Q1 | D2 | S6 without Brandl2020 | 15 | 462 | +1.19 | +0.86 | +1.52 | Brandl2020 |
| Q1 | D2 | S6 without Forenzo2023 | 15 | 454 | +1.23 | +0.91 | +1.56 | Forenzo2023 |
| Q1 | D2 | S6 without Lee2019_MI | 15 | 424 | +1.17 | +0.84 | +1.50 | Lee2019_MI |
| Q1 | D2 | S6 without Stieger2021 | 15 | 419 | +1.20 | +0.87 | +1.53 | Stieger2021 |
| Q1 | D2 | S6 without Kumar2024 | 15 | 460 | +1.17 | +0.84 | +1.50 | Kumar2024 |
| Q1 | D2 | S6 without Farabbi2020 | 15 | 466 | +1.27 | +0.94 | +1.60 | Farabbi2020 |
| Q1 | D2 | S6 without Leeuwis2021 | 15 | 423 | +1.12 | +0.79 | +1.44 | Leeuwis2021 |
| Q1 | D2 | S6 without Pan2023 | 15 | 464 | +1.15 | +0.84 | +1.45 | Pan2023 |
| Q1 | D2 | S6 without Pan2025 | 15 | 468 | +1.16 | +0.84 | +1.49 | Pan2025 |
| Q1 | D2 | S6 without Wang2025 | 15 | 463 | +1.17 | +0.84 | +1.49 | Wang2025 |
| Q1 | D2 | S6 without Zhou2020 | 15 | 458 | +1.26 | +0.93 | +1.59 | Zhou2020 |
| Q1 | D2 | S6 without XEnvGraz | 15 | 464 | +1.14 | +0.83 | +1.46 | XEnvGraz |
| Q1 | D2 | S6 without XEnvHybridGraz | 15 | 430 | +1.20 | +0.87 | +1.53 | XEnvHybridGraz |
| Q1 | D2 | S6 without Ma2022 | 15 | 453 | +1.24 | +0.91 | +1.57 | Ma2022 |
| Q1 | D2 | S7 without Ma2022 | 15 | 453 | +1.24 | +0.91 | +1.57 | Ma2022 |
| Q1 | D3 | main | 16 | 478 | +0.52 | +0.32 | +0.73 |  |
| Q1 | D3 | S1 without the subject-sessions with a trial above 5,000 uV | 16 | 470 | +0.51 | +0.31 | +0.72 | Dreyer2023 1 sub-4; Dreyer2023 1 sub-9; Leeuwis2021 1 sub-3; Leeuwis2021 1 sub-10; Ma2022 ses-01 sub-2; Wang2025 1 sub-2; XEnvHybridGraz ses-01 sub-39; XEnvHybridGraz ses-01 sub-52 |
| Q1 | D3 | S2 without the subject-sessions where the system or a member has G1 or G1b | 16 | 477 | +0.51 | +0.30 | +0.71 | Ma2022 ses-01 sub-2 |
| Q1 | D3 | S3 without the subject-sessions whose TSMNet clamp share is above 90% | 16 | 478 | +0.52 | +0.32 | +0.73 | none |
| Q1 | D3 | S4 without the subject-sessions with repeated-trial flags | 16 | 477 | +0.52 | +0.32 | +0.73 | Dreyer2023 1 sub-29 |
| Q1 | D3 | S5 with Batista2022 and Alawieh2025 added | 18 | 525 | +0.54 | +0.35 | +0.73 |  |
| Q1 | D3 | S6 without Dreyer2023 | 15 | 394 | +0.53 | +0.31 | +0.75 | Dreyer2023 |
| Q1 | D3 | S6 without Weibo2014 | 15 | 468 | +0.54 | +0.34 | +0.74 | Weibo2014 |
| Q1 | D3 | S6 without Brandl2020 | 15 | 462 | +0.54 | +0.32 | +0.75 | Brandl2020 |
| Q1 | D3 | S6 without Forenzo2023 | 15 | 454 | +0.47 | +0.26 | +0.68 | Forenzo2023 |
| Q1 | D3 | S6 without Lee2019_MI | 15 | 424 | +0.51 | +0.30 | +0.72 | Lee2019_MI |
| Q1 | D3 | S6 without Stieger2021 | 15 | 419 | +0.52 | +0.31 | +0.74 | Stieger2021 |
| Q1 | D3 | S6 without Kumar2024 | 15 | 460 | +0.55 | +0.34 | +0.77 | Kumar2024 |
| Q1 | D3 | S6 without Farabbi2020 | 15 | 466 | +0.60 | +0.39 | +0.81 | Farabbi2020 |
| Q1 | D3 | S6 without Leeuwis2021 | 15 | 423 | +0.54 | +0.32 | +0.75 | Leeuwis2021 |
| Q1 | D3 | S6 without Pan2023 | 15 | 464 | +0.50 | +0.30 | +0.69 | Pan2023 |
| Q1 | D3 | S6 without Pan2025 | 15 | 468 | +0.52 | +0.31 | +0.74 | Pan2025 |
| Q1 | D3 | S6 without Wang2025 | 15 | 463 | +0.48 | +0.27 | +0.70 | Wang2025 |
| Q1 | D3 | S6 without Zhou2020 | 15 | 458 | +0.56 | +0.35 | +0.77 | Zhou2020 |
| Q1 | D3 | S6 without XEnvGraz | 15 | 464 | +0.47 | +0.27 | +0.67 | XEnvGraz |
| Q1 | D3 | S6 without XEnvHybridGraz | 15 | 430 | +0.54 | +0.33 | +0.76 | XEnvHybridGraz |
| Q1 | D3 | S6 without Ma2022 | 15 | 453 | +0.47 | +0.26 | +0.67 | Ma2022 |
| Q1 | D3 | S7 without Ma2022 | 15 | 453 | +0.47 | +0.26 | +0.67 | Ma2022 |
| Q3 | D1b | main | 8 | 202 | +1.02 | +0.60 | +1.44 |  |
| Q3 | D1b | S1 without the subject-sessions with a trial above 5,000 uV | 8 | 199 | +1.06 | +0.63 | +1.49 | Wang2025 2 sub-2; Zhou2020 2 sub-5; Zhou2020 2 sub-19 |
| Q3 | D1b | S2 without the subject-sessions where the system or a member has G1 or G1b | 8 | 202 | +1.02 | +0.60 | +1.44 | none |
| Q3 | D1b | S3 without the subject-sessions whose TSMNet clamp share is above 90% | 8 | 202 | +1.02 | +0.60 | +1.44 | none |
| Q3 | D1b | S4 without the subject-sessions with repeated-trial flags | 8 | 202 | +1.02 | +0.60 | +1.44 | none |
| Q3 | D1b | S6 without Lee2019_MI | 7 | 148 | +1.06 | +0.59 | +1.52 | Lee2019_MI |
| Q3 | D1b | S6 without Stieger2021 | 7 | 143 | +1.02 | +0.55 | +1.50 | Stieger2021 |
| Q3 | D1b | S6 without Kumar2024 | 7 | 184 | +0.96 | +0.56 | +1.35 | Kumar2024 |
| Q3 | D1b | S6 without Farabbi2020 | 7 | 190 | +1.05 | +0.58 | +1.51 | Farabbi2020 |
| Q3 | D1b | S6 without Pan2023 | 7 | 188 | +0.93 | +0.47 | +1.38 | Pan2023 |
| Q3 | D1b | S6 without Pan2025 | 7 | 192 | +1.08 | +0.64 | +1.53 | Pan2025 |
| Q3 | D1b | S6 without Wang2025 | 7 | 187 | +1.12 | +0.67 | +1.57 | Wang2025 |
| Q3 | D1b | S6 without Zhou2020 | 7 | 182 | +0.94 | +0.49 | +1.40 | Zhou2020 |
| Q3 | D2b | main | 8 | 202 | +1.92 | +1.42 | +2.42 |  |
| Q3 | D2b | S1 without the subject-sessions with a trial above 5,000 uV | 8 | 199 | +1.96 | +1.45 | +2.48 | Wang2025 2 sub-2; Zhou2020 2 sub-5; Zhou2020 2 sub-19 |
| Q3 | D2b | S2 without the subject-sessions where the system or a member has G1 or G1b | 8 | 202 | +1.92 | +1.42 | +2.42 | none |
| Q3 | D2b | S3 without the subject-sessions whose TSMNet clamp share is above 90% | 8 | 202 | +1.92 | +1.42 | +2.42 | none |
| Q3 | D2b | S4 without the subject-sessions with repeated-trial flags | 8 | 202 | +1.92 | +1.42 | +2.42 | none |
| Q3 | D2b | S6 without Lee2019_MI | 7 | 148 | +1.87 | +1.31 | +2.43 | Lee2019_MI |
| Q3 | D2b | S6 without Stieger2021 | 7 | 143 | +1.92 | +1.36 | +2.49 | Stieger2021 |
| Q3 | D2b | S6 without Kumar2024 | 7 | 184 | +1.83 | +1.35 | +2.30 | Kumar2024 |
| Q3 | D2b | S6 without Farabbi2020 | 7 | 190 | +2.13 | +1.56 | +2.69 | Farabbi2020 |
| Q3 | D2b | S6 without Pan2023 | 7 | 188 | +1.79 | +1.24 | +2.34 | Pan2023 |
| Q3 | D2b | S6 without Pan2025 | 7 | 192 | +2.01 | +1.46 | +2.55 | Pan2025 |
| Q3 | D2b | S6 without Wang2025 | 7 | 187 | +1.90 | +1.40 | +2.40 | Wang2025 |
| Q3 | D2b | S6 without Zhou2020 | 7 | 182 | +1.88 | +1.37 | +2.40 | Zhou2020 |

## G. Per dataset (system)

| Question | Scope | Contrast | Dataset | N | Mean_pp | SD_pp |
|---|---|---|---|---|---|---|
| Q1 | all | D1 | Dreyer2023 | 84 | +0.92 | +2.98 |
| Q1 | all | D1 | Weibo2014 | 10 | +1.71 | +4.43 |
| Q1 | all | D1 | Brandl2020 | 16 | +0.77 | +1.84 |
| Q1 | all | D1 | Forenzo2023 | 24 | -0.77 | +3.09 |
| Q1 | all | D1 | Lee2019_MI | 54 | +0.74 | +2.95 |
| Q1 | all | D1 | Stieger2021 | 59 | +0.55 | +2.45 |
| Q1 | all | D1 | Kumar2024 | 18 | +1.42 | +2.14 |
| Q1 | all | D1 | Farabbi2020 | 12 | +0.55 | +1.58 |
| Q1 | all | D1 | Leeuwis2021 | 55 | +1.97 | +4.44 |
| Q1 | all | D1 | Pan2023 | 14 | +0.93 | +2.63 |
| Q1 | all | D1 | Pan2025 | 10 | +1.01 | +1.73 |
| Q1 | all | D1 | Wang2025 | 15 | +0.38 | +2.26 |
| Q1 | all | D1 | Zhou2020 | 20 | +0.13 | +1.75 |
| Q1 | all | D1 | XEnvGraz | 14 | +0.55 | +2.14 |
| Q1 | all | D1 | XEnvHybridGraz | 48 | +0.78 | +3.05 |
| Q1 | all | D1 | Ma2022 | 25 | -0.99 | +2.60 |
| Q1 | all | D2 | Dreyer2023 | 84 | +1.32 | +3.07 |
| Q1 | all | D2 | Weibo2014 | 10 | +1.97 | +4.43 |
| Q1 | all | D2 | Brandl2020 | 16 | +1.07 | +1.62 |
| Q1 | all | D2 | Forenzo2023 | 24 | +0.49 | +2.90 |
| Q1 | all | D2 | Lee2019_MI | 54 | +1.42 | +2.79 |
| Q1 | all | D2 | Stieger2021 | 59 | +1.02 | +2.21 |
| Q1 | all | D2 | Kumar2024 | 18 | +1.48 | +2.08 |
| Q1 | all | D2 | Farabbi2020 | 12 | -0.13 | +1.47 |
| Q1 | all | D2 | Leeuwis2021 | 55 | +2.25 | +4.19 |
| Q1 | all | D2 | Pan2023 | 14 | +1.79 | +4.11 |
| Q1 | all | D2 | Pan2025 | 10 | +1.54 | +1.74 |
| Q1 | all | D2 | Wang2025 | 15 | +1.49 | +1.95 |
| Q1 | all | D2 | Zhou2020 | 20 | +0.06 | +1.45 |
| Q1 | all | D2 | XEnvGraz | 14 | +1.87 | +3.30 |
| Q1 | all | D2 | XEnvHybridGraz | 48 | +0.97 | +2.95 |
| Q1 | all | D2 | Ma2022 | 25 | +0.37 | +2.03 |
| Q1 | all | D3 | Dreyer2023 | 84 | +0.40 | +1.15 |
| Q1 | all | D3 | Weibo2014 | 10 | +0.26 | +2.24 |
| Q1 | all | D3 | Brandl2020 | 16 | +0.31 | +0.84 |
| Q1 | all | D3 | Forenzo2023 | 24 | +1.26 | +1.89 |
| Q1 | all | D3 | Lee2019_MI | 54 | +0.68 | +2.45 |
| Q1 | all | D3 | Stieger2021 | 59 | +0.47 | +1.63 |
| Q1 | all | D3 | Kumar2024 | 18 | +0.06 | +1.33 |
| Q1 | all | D3 | Farabbi2020 | 12 | -0.68 | +1.65 |
| Q1 | all | D3 | Leeuwis2021 | 55 | +0.28 | +1.63 |
| Q1 | all | D3 | Pan2023 | 14 | +0.86 | +2.69 |
| Q1 | all | D3 | Pan2025 | 10 | +0.54 | +0.79 |
| Q1 | all | D3 | Wang2025 | 15 | +1.11 | +1.06 |
| Q1 | all | D3 | Zhou2020 | 20 | -0.07 | +1.72 |
| Q1 | all | D3 | XEnvGraz | 14 | +1.32 | +2.32 |
| Q1 | all | D3 | XEnvHybridGraz | 48 | +0.19 | +1.87 |
| Q1 | all | D3 | Ma2022 | 25 | +1.37 | +2.57 |
| Q1 | reported apart | D1 | Batista2022 | 20 | +0.92 | +2.16 |
| Q1 | reported apart | D1 | Alawieh2025 | 27 | +1.46 | +4.33 |
| Q1 | reported apart | D2 | Batista2022 | 20 | +1.29 | +2.15 |
| Q1 | reported apart | D2 | Alawieh2025 | 27 | +2.42 | +4.23 |
| Q1 | reported apart | D3 | Batista2022 | 20 | +0.37 | +0.93 |
| Q1 | reported apart | D3 | Alawieh2025 | 27 | +0.96 | +2.81 |
| Q3 | all | D1b | Lee2019_MI | 54 | +0.76 | +3.07 |
| Q3 | all | D1b | Stieger2021 | 59 | +1.00 | +2.46 |
| Q3 | all | D1b | Kumar2024 | 18 | +1.46 | +4.23 |
| Q3 | all | D1b | Farabbi2020 | 12 | +0.82 | +1.45 |
| Q3 | all | D1b | Pan2023 | 14 | +1.67 | +2.25 |
| Q3 | all | D1b | Pan2025 | 10 | +0.58 | +2.09 |
| Q3 | all | D1b | Wang2025 | 15 | +0.28 | +2.40 |
| Q3 | all | D1b | Zhou2020 | 20 | +1.57 | +2.59 |
| Q3 | all | D2b | Lee2019_MI | 54 | +2.22 | +3.12 |
| Q3 | all | D2b | Stieger2021 | 59 | +1.86 | +2.54 |
| Q3 | all | D2b | Kumar2024 | 18 | +2.56 | +4.83 |
| Q3 | all | D2b | Farabbi2020 | 12 | +0.44 | +1.15 |
| Q3 | all | D2b | Pan2023 | 14 | +2.79 | +2.19 |
| Q3 | all | D2b | Pan2025 | 10 | +1.30 | +1.95 |
| Q3 | all | D2b | Wang2025 | 15 | +2.02 | +3.83 |
| Q3 | all | D2b | Zhou2020 | 20 | +2.15 | +3.93 |

## H. Arms and system against comparator

Every arm for the four members, the system and the comparator (plan 7 item 4): mean of dataset means with its conditional 95% interval; balanced accuracy in %, Brier score as is. Per-dataset means: tables/V48_arm_means.csv.

| Question | Model | Arm | Metric | K | N | Mean | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|---|---|
| Q1 | FBCSP | ZS_Static | BAcc (%) | 16 | 478 | 62.72 | 61.51 | 63.93 |
| Q1 | FBCSP | ZS_Static | Brier | 16 | 478 | 0.2288 | 0.2219 | 0.2357 |
| Q1 | FBCSP | ZS_CTTEA | BAcc (%) | 16 | 478 | 63.67 | 62.42 | 64.91 |
| Q1 | FBCSP | ZS_CTTEA | Brier | 16 | 478 | 0.2201 | 0.2137 | 0.2265 |
| Q1 | FBCSP | FT_New | BAcc (%) | 16 | 478 | 63.60 | 62.39 | 64.81 |
| Q1 | FBCSP | FT_New | Brier | 16 | 478 | 0.2226 | 0.2160 | 0.2293 |
| Q1 | TS-LDA | ZS_Static | BAcc (%) | 16 | 478 | 63.75 | 62.48 | 65.02 |
| Q1 | TS-LDA | ZS_Static | Brier | 16 | 478 | 0.2259 | 0.2184 | 0.2333 |
| Q1 | TS-LDA | ZS_CTTEA | BAcc (%) | 16 | 478 | 64.83 | 63.52 | 66.14 |
| Q1 | TS-LDA | ZS_CTTEA | Brier | 16 | 478 | 0.2198 | 0.2121 | 0.2275 |
| Q1 | TS-LDA | FT_New | BAcc (%) | 16 | 478 | 64.87 | 63.59 | 66.15 |
| Q1 | TS-LDA | FT_New | Brier | 16 | 478 | 0.2197 | 0.2122 | 0.2272 |
| Q1 | EEGNet-DANN | ZS_Static | BAcc (%) | 16 | 478 | 62.00 | 61.04 | 62.97 |
| Q1 | EEGNet-DANN | ZS_Static | Brier | 16 | 478 | 0.2241 | 0.2201 | 0.2282 |
| Q1 | EEGNet-DANN | ZS_CTTEA | BAcc (%) | 16 | 478 | 62.61 | 61.60 | 63.62 |
| Q1 | EEGNet-DANN | ZS_CTTEA | Brier | 16 | 478 | 0.2186 | 0.2148 | 0.2224 |
| Q1 | EEGNet-DANN | FT_New | BAcc (%) | 16 | 478 | 62.45 | 61.45 | 63.44 |
| Q1 | EEGNet-DANN | FT_New | Brier | 16 | 478 | 0.2218 | 0.2177 | 0.2260 |
| Q1 | TSMNet | ZS_Static | BAcc (%) | 16 | 478 | 65.44 | 64.18 | 66.70 |
| Q1 | TSMNet | ZS_Static | Brier | 16 | 478 | 0.2298 | 0.2216 | 0.2381 |
| Q1 | TSMNet | ZS_CTTEA | BAcc (%) | 16 | 478 | 66.37 | 65.07 | 67.67 |
| Q1 | TSMNet | ZS_CTTEA | Brier | 16 | 478 | 0.2158 | 0.2079 | 0.2237 |
| Q1 | TSMNet | FT_New | BAcc (%) | 16 | 478 | 66.12 | 64.87 | 67.38 |
| Q1 | TSMNet | FT_New | Brier | 16 | 478 | 0.2179 | 0.2105 | 0.2253 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | ZS_Static | BAcc (%) | 16 | 478 | 66.74 | 65.45 | 68.02 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | ZS_Static | Brier | 16 | 478 | 0.2059 | 0.2003 | 0.2115 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | BAcc (%) | 16 | 478 | 67.92 | 66.59 | 69.25 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | Brier | 16 | 478 | 0.2005 | 0.1949 | 0.2060 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | FT_New | BAcc (%) | 16 | 478 | 67.26 | 65.96 | 68.55 |
| Q1 | Ensemble FBCSP+TSMNet+DANN | FT_New | Brier | 16 | 478 | 0.2034 | 0.1980 | 0.2089 |
| Q1 | Ensemble FBCSP+TS+DANN | ZS_Static | BAcc (%) | 16 | 478 | 65.45 | 64.15 | 66.76 |
| Q1 | Ensemble FBCSP+TS+DANN | ZS_Static | Brier | 16 | 478 | 0.2100 | 0.2045 | 0.2155 |
| Q1 | Ensemble FBCSP+TS+DANN | ZS_CTTEA | BAcc (%) | 16 | 478 | 66.47 | 65.15 | 67.80 |
| Q1 | Ensemble FBCSP+TS+DANN | ZS_CTTEA | Brier | 16 | 478 | 0.2050 | 0.1994 | 0.2106 |
| Q1 | Ensemble FBCSP+TS+DANN | FT_New | BAcc (%) | 16 | 478 | 66.40 | 65.11 | 67.69 |
| Q1 | Ensemble FBCSP+TS+DANN | FT_New | Brier | 16 | 478 | 0.2060 | 0.2003 | 0.2116 |
| Q3 | FBCSP | ZS_Static | BAcc (%) | 8 | 202 | 64.49 | 62.46 | 66.52 |
| Q3 | FBCSP | ZS_Static | Brier | 8 | 202 | 0.2211 | 0.2089 | 0.2333 |
| Q3 | FBCSP | ZS_CTTEA | BAcc (%) | 8 | 202 | 65.17 | 63.20 | 67.15 |
| Q3 | FBCSP | ZS_CTTEA | Brier | 8 | 202 | 0.2148 | 0.2036 | 0.2261 |
| Q3 | FBCSP | FT_New | BAcc (%) | 8 | 202 | 65.82 | 63.74 | 67.89 |
| Q3 | FBCSP | FT_New | Brier | 8 | 202 | 0.2128 | 0.2009 | 0.2248 |
| Q3 | FBCSP | Carry | BAcc (%) | 8 | 202 | 65.34 | 63.31 | 67.37 |
| Q3 | FBCSP | Carry | Brier | 8 | 202 | 0.2160 | 0.2042 | 0.2279 |
| Q3 | FBCSP | Carry_CTTEA | BAcc (%) | 8 | 202 | 66.28 | 64.25 | 68.32 |
| Q3 | FBCSP | Carry_CTTEA | Brier | 8 | 202 | 0.2093 | 0.1982 | 0.2204 |
| Q3 | FBCSP | Carry_FT_New | BAcc (%) | 8 | 202 | 65.52 | 63.49 | 67.54 |
| Q3 | FBCSP | Carry_FT_New | Brier | 8 | 202 | 0.2148 | 0.2030 | 0.2266 |
| Q3 | TS-LDA | ZS_Static | BAcc (%) | 8 | 202 | 65.29 | 63.31 | 67.27 |
| Q3 | TS-LDA | ZS_Static | Brier | 8 | 202 | 0.2207 | 0.2080 | 0.2333 |
| Q3 | TS-LDA | ZS_CTTEA | BAcc (%) | 8 | 202 | 66.28 | 64.23 | 68.33 |
| Q3 | TS-LDA | ZS_CTTEA | Brier | 8 | 202 | 0.2158 | 0.2031 | 0.2285 |
| Q3 | TS-LDA | FT_New | BAcc (%) | 8 | 202 | 66.31 | 64.28 | 68.34 |
| Q3 | TS-LDA | FT_New | Brier | 8 | 202 | 0.2146 | 0.2015 | 0.2276 |
| Q3 | TS-LDA | Carry | BAcc (%) | 8 | 202 | 65.94 | 63.95 | 67.94 |
| Q3 | TS-LDA | Carry | Brier | 8 | 202 | 0.2149 | 0.2026 | 0.2273 |
| Q3 | TS-LDA | Carry_CTTEA | BAcc (%) | 8 | 202 | 66.72 | 64.63 | 68.82 |
| Q3 | TS-LDA | Carry_CTTEA | Brier | 8 | 202 | 0.2099 | 0.1975 | 0.2223 |
| Q3 | TS-LDA | Carry_FT_New | BAcc (%) | 8 | 202 | 66.14 | 64.13 | 68.16 |
| Q3 | TS-LDA | Carry_FT_New | Brier | 8 | 202 | 0.2137 | 0.2013 | 0.2262 |
| Q3 | EEGNet-DANN | ZS_Static | BAcc (%) | 8 | 202 | 62.40 | 60.91 | 63.89 |
| Q3 | EEGNet-DANN | ZS_Static | Brier | 8 | 202 | 0.2196 | 0.2134 | 0.2258 |
| Q3 | EEGNet-DANN | ZS_CTTEA | BAcc (%) | 8 | 202 | 62.67 | 61.15 | 64.18 |
| Q3 | EEGNet-DANN | ZS_CTTEA | Brier | 8 | 202 | 0.2171 | 0.2112 | 0.2231 |
| Q3 | EEGNet-DANN | FT_New | BAcc (%) | 8 | 202 | 62.98 | 61.39 | 64.57 |
| Q3 | EEGNet-DANN | FT_New | Brier | 8 | 202 | 0.2180 | 0.2116 | 0.2245 |
| Q3 | EEGNet-DANN | Carry | BAcc (%) | 8 | 202 | 62.77 | 61.26 | 64.28 |
| Q3 | EEGNet-DANN | Carry | Brier | 8 | 202 | 0.2189 | 0.2127 | 0.2251 |
| Q3 | EEGNet-DANN | Carry_CTTEA | BAcc (%) | 8 | 202 | 62.94 | 61.43 | 64.45 |
| Q3 | EEGNet-DANN | Carry_CTTEA | Brier | 8 | 202 | 0.2164 | 0.2104 | 0.2224 |
| Q3 | EEGNet-DANN | Carry_FT_New | BAcc (%) | 8 | 202 | 62.80 | 61.28 | 64.32 |
| Q3 | EEGNet-DANN | Carry_FT_New | Brier | 8 | 202 | 0.2186 | 0.2123 | 0.2248 |
| Q3 | TSMNet | ZS_Static | BAcc (%) | 8 | 202 | 66.34 | 64.43 | 68.24 |
| Q3 | TSMNet | ZS_Static | Brier | 8 | 202 | 0.2227 | 0.2097 | 0.2357 |
| Q3 | TSMNet | ZS_CTTEA | BAcc (%) | 8 | 202 | 67.32 | 65.42 | 69.23 |
| Q3 | TSMNet | ZS_CTTEA | Brier | 8 | 202 | 0.2118 | 0.1995 | 0.2241 |
| Q3 | TSMNet | FT_New | BAcc (%) | 8 | 202 | 67.21 | 65.29 | 69.12 |
| Q3 | TSMNet | FT_New | Brier | 8 | 202 | 0.2118 | 0.1998 | 0.2238 |
| Q3 | TSMNet | Carry | BAcc (%) | 8 | 202 | 66.95 | 65.05 | 68.85 |
| Q3 | TSMNet | Carry | Brier | 8 | 202 | 0.2121 | 0.2004 | 0.2238 |
| Q3 | TSMNet | Carry_CTTEA | BAcc (%) | 8 | 202 | 67.83 | 65.94 | 69.72 |
| Q3 | TSMNet | Carry_CTTEA | Brier | 8 | 202 | 0.2038 | 0.1927 | 0.2149 |
| Q3 | TSMNet | Carry_FT_New | BAcc (%) | 8 | 202 | 67.12 | 65.21 | 69.04 |
| Q3 | TSMNet | Carry_FT_New | Brier | 8 | 202 | 0.2113 | 0.1996 | 0.2230 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | ZS_Static | BAcc (%) | 8 | 202 | 67.97 | 65.93 | 70.02 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | ZS_Static | Brier | 8 | 202 | 0.1998 | 0.1905 | 0.2090 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | BAcc (%) | 8 | 202 | 69.27 | 67.27 | 71.28 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | Brier | 8 | 202 | 0.1959 | 0.1869 | 0.2048 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | FT_New | BAcc (%) | 8 | 202 | 68.87 | 66.79 | 70.96 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | FT_New | Brier | 8 | 202 | 0.1970 | 0.1877 | 0.2062 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry | BAcc (%) | 8 | 202 | 68.58 | 66.52 | 70.65 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry | Brier | 8 | 202 | 0.1978 | 0.1889 | 0.2068 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry_CTTEA | BAcc (%) | 8 | 202 | 69.89 | 67.81 | 71.97 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry_CTTEA | Brier | 8 | 202 | 0.1944 | 0.1857 | 0.2031 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry_FT_New | BAcc (%) | 8 | 202 | 68.69 | 66.61 | 70.76 |
| Q3 | Ensemble FBCSP+TSMNet+DANN | Carry_FT_New | Brier | 8 | 202 | 0.1974 | 0.1884 | 0.2064 |
| Q3 | Ensemble FBCSP+TS+DANN | ZS_Static | BAcc (%) | 8 | 202 | 67.04 | 65.00 | 69.08 |
| Q3 | Ensemble FBCSP+TS+DANN | ZS_Static | Brier | 8 | 202 | 0.2036 | 0.1942 | 0.2130 |
| Q3 | Ensemble FBCSP+TS+DANN | ZS_CTTEA | BAcc (%) | 8 | 202 | 68.24 | 66.17 | 70.30 |
| Q3 | Ensemble FBCSP+TS+DANN | ZS_CTTEA | Brier | 8 | 202 | 0.2001 | 0.1908 | 0.2093 |
| Q3 | Ensemble FBCSP+TS+DANN | FT_New | BAcc (%) | 8 | 202 | 68.14 | 66.04 | 70.25 |
| Q3 | Ensemble FBCSP+TS+DANN | FT_New | Brier | 8 | 202 | 0.1988 | 0.1890 | 0.2085 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry | BAcc (%) | 8 | 202 | 67.68 | 65.60 | 69.75 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry | Brier | 8 | 202 | 0.2006 | 0.1913 | 0.2100 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry_CTTEA | BAcc (%) | 8 | 202 | 68.82 | 66.67 | 70.96 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry_CTTEA | Brier | 8 | 202 | 0.1971 | 0.1878 | 0.2064 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry_FT_New | BAcc (%) | 8 | 202 | 67.85 | 65.76 | 69.94 |
| Q3 | Ensemble FBCSP+TS+DANN | Carry_FT_New | Brier | 8 | 202 | 0.1999 | 0.1905 | 0.2093 |
| Q1 reported apart | FBCSP | ZS_Static | BAcc (%) | 2 | 47 | 67.33 | 63.48 | 71.18 |
| Q1 reported apart | FBCSP | ZS_Static | Brier | 2 | 47 | 0.2104 | 0.1898 | 0.2310 |
| Q1 reported apart | FBCSP | ZS_CTTEA | BAcc (%) | 2 | 47 | 68.65 | 64.69 | 72.61 |
| Q1 reported apart | FBCSP | ZS_CTTEA | Brier | 2 | 47 | 0.2024 | 0.1827 | 0.2222 |
| Q1 reported apart | FBCSP | FT_New | BAcc (%) | 2 | 47 | 68.61 | 64.56 | 72.67 |
| Q1 reported apart | FBCSP | FT_New | Brier | 2 | 47 | 0.2025 | 0.1821 | 0.2230 |
| Q1 reported apart | TS-LDA | ZS_Static | BAcc (%) | 2 | 47 | 67.47 | 63.50 | 71.43 |
| Q1 reported apart | TS-LDA | ZS_Static | Brier | 2 | 47 | 0.2083 | 0.1866 | 0.2301 |
| Q1 reported apart | TS-LDA | ZS_CTTEA | BAcc (%) | 2 | 47 | 69.11 | 65.03 | 73.19 |
| Q1 reported apart | TS-LDA | ZS_CTTEA | Brier | 2 | 47 | 0.1994 | 0.1776 | 0.2212 |
| Q1 reported apart | TS-LDA | FT_New | BAcc (%) | 2 | 47 | 68.40 | 64.34 | 72.47 |
| Q1 reported apart | TS-LDA | FT_New | Brier | 2 | 47 | 0.2018 | 0.1797 | 0.2239 |
| Q1 reported apart | EEGNet-DANN | ZS_Static | BAcc (%) | 2 | 47 | 65.44 | 61.88 | 68.99 |
| Q1 reported apart | EEGNet-DANN | ZS_Static | Brier | 2 | 47 | 0.2181 | 0.2039 | 0.2322 |
| Q1 reported apart | EEGNet-DANN | ZS_CTTEA | BAcc (%) | 2 | 47 | 66.12 | 62.59 | 69.64 |
| Q1 reported apart | EEGNet-DANN | ZS_CTTEA | Brier | 2 | 47 | 0.2125 | 0.1993 | 0.2257 |
| Q1 reported apart | EEGNet-DANN | FT_New | BAcc (%) | 2 | 47 | 66.03 | 62.45 | 69.61 |
| Q1 reported apart | EEGNet-DANN | FT_New | Brier | 2 | 47 | 0.2154 | 0.2009 | 0.2298 |
| Q1 reported apart | TSMNet | ZS_Static | BAcc (%) | 2 | 47 | 66.83 | 63.10 | 70.55 |
| Q1 reported apart | TSMNet | ZS_Static | Brier | 2 | 47 | 0.2212 | 0.1969 | 0.2454 |
| Q1 reported apart | TSMNet | ZS_CTTEA | BAcc (%) | 2 | 47 | 68.47 | 64.61 | 72.33 |
| Q1 reported apart | TSMNet | ZS_CTTEA | Brier | 2 | 47 | 0.2055 | 0.1829 | 0.2280 |
| Q1 reported apart | TSMNet | FT_New | BAcc (%) | 2 | 47 | 67.53 | 63.74 | 71.32 |
| Q1 reported apart | TSMNet | FT_New | Brier | 2 | 47 | 0.2094 | 0.1876 | 0.2312 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | ZS_Static | BAcc (%) | 2 | 47 | 68.27 | 64.37 | 72.18 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | ZS_Static | Brier | 2 | 47 | 0.2005 | 0.1822 | 0.2187 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | BAcc (%) | 2 | 47 | 70.13 | 66.15 | 74.10 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | Brier | 2 | 47 | 0.1935 | 0.1760 | 0.2111 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | FT_New | BAcc (%) | 2 | 47 | 68.94 | 64.98 | 72.90 |
| Q1 reported apart | Ensemble FBCSP+TSMNet+DANN | FT_New | Brier | 2 | 47 | 0.1970 | 0.1790 | 0.2149 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | ZS_Static | BAcc (%) | 2 | 47 | 68.18 | 64.22 | 72.14 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | ZS_Static | Brier | 2 | 47 | 0.2010 | 0.1831 | 0.2190 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | ZS_CTTEA | BAcc (%) | 2 | 47 | 70.01 | 65.98 | 74.03 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | ZS_CTTEA | Brier | 2 | 47 | 0.1950 | 0.1773 | 0.2127 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | FT_New | BAcc (%) | 2 | 47 | 69.26 | 65.20 | 73.32 |
| Q1 reported apart | Ensemble FBCSP+TS+DANN | FT_New | Brier | 2 | 47 | 0.1961 | 0.1778 | 0.2145 |

| Question | Arm | K | N | Estimate_pp | CI95_Lo | CI95_Hi |
|---|---|---|---|---|---|---|
| Q1 | ZS_Static | 16 | 478 | +1.28 | +0.86 | +1.71 |
| Q1 | ZS_CTTEA | 16 | 478 | +1.45 | +1.00 | +1.89 |
| Q1 | FT_New | 16 | 478 | +0.85 | +0.43 | +1.28 |
| Q3 | ZS_Static | 8 | 202 | +0.94 | +0.41 | +1.46 |
| Q3 | ZS_CTTEA | 8 | 202 | +1.04 | +0.51 | +1.57 |
| Q3 | FT_New | 8 | 202 | +0.73 | +0.16 | +1.30 |
| Q3 | Carry | 8 | 202 | +0.91 | +0.38 | +1.43 |
| Q3 | Carry_CTTEA | 8 | 202 | +1.07 | +0.54 | +1.60 |
| Q3 | Carry_FT_New | 8 | 202 | +0.84 | +0.33 | +1.35 |
| Q1 reported apart | ZS_Static | 2 | 47 | +0.09 | -0.90 | +1.08 |
| Q1 reported apart | ZS_CTTEA | 2 | 47 | +0.12 | -0.76 | +1.00 |
| Q1 reported apart | FT_New | 2 | 47 | -0.32 | -1.19 | +0.55 |

## I. Next to the locked summaries and the development estimates

The locked summaries are recomputed from the locked rows. The v4.7.2 summaries average 10 replicates over all sessions; v4.8 averages 3 replicates over the first session, so the two differ by design. Development estimates are named as such and are expected to be optimistic.

| Comparison | Locked_pp | Locked_N | V48_pp | V48_N | Note |
|---|---|---|---|---|---|
| v4.6 locked rows, D1b (six datasets, 3 replicates) | +1.06 | 89 | +1.06 | 89 | same rows by plan 5; equal by construction |
| v4.6 locked rows, D2b (six datasets, 3 replicates) | +1.88 | 89 | +1.88 | 89 | same rows by plan 5; equal by construction |
| v4.7.2 locked rows, D1 (all sessions, 10 replicates) | +0.00 | 87 | +0.11 | 87 | v4.8: first session, 3 replicates (different averaging) |
| v4.7.2 locked rows, D2 (all sessions, 10 replicates) | +1.08 | 87 | +1.07 | 87 | v4.8: first session, 3 replicates (different averaging) |
| development estimate of v4.6 (v4.5 Part B, session 2, N 123), D1b dataset-weighted | +1.33 | 123 | +1.06 | 89 | development estimate, not a test result; v4.8: the six v4.6 datasets |
| development estimate of v4.6 (v4.5 Part B, session 2, N 123), D2b dataset-weighted | +2.89 | 123 | +1.88 | 89 | development estimate, not a test result; v4.8: the six v4.6 datasets |
| development estimate of v4.7 (v4.6 session 1), D1 dataset-weighted | +0.74 | - | +0.11 | 87 | development estimate, not a test result; v4.8: the v4.7 datasets, first session |
| development estimate of v4.7 (v4.6 session 1), D2 dataset-weighted | +1.04 | - | +1.07 | 87 | development estimate, not a test result; v4.8: the v4.7 datasets, first session |

## J. Run health (G1, G1b, G2)

| Model | Arm | Rows | G1_Rows | G1b_Rows | Min_P1_SD |
|---|---|---|---|---|---|
| EEGNet-DANN | Carry | 606 | 0 | 0 | 0.037776 |
| EEGNet-DANN | Carry_CTTEA | 606 | 0 | 0 | 0.024856 |
| EEGNet-DANN | Carry_FT_New | 606 | 0 | 0 | 0.038275 |
| EEGNet-DANN | FT_New | 2610 | 0 | 3 | 0.000287 |
| EEGNet-DANN | ZS_CTTEA | 2610 | 0 | 0 | 0.001949 |
| EEGNet-DANN | ZS_Static | 2610 | 0 | 3 | 0.000278 |
| Ensemble FBCSP+TS+DANN | Carry | 606 | 0 | 0 | 0.040369 |
| Ensemble FBCSP+TS+DANN | Carry_CTTEA | 606 | 0 | 0 | 0.040117 |
| Ensemble FBCSP+TS+DANN | Carry_FT_New | 606 | 0 | 0 | 0.041227 |
| Ensemble FBCSP+TS+DANN | FT_New | 2610 | 0 | 0 | 0.007492 |
| Ensemble FBCSP+TS+DANN | ZS_CTTEA | 2610 | 0 | 0 | 0.003552 |
| Ensemble FBCSP+TS+DANN | ZS_Static | 2610 | 0 | 0 | 0.003583 |
| Ensemble FBCSP+TSMNet+DANN | Carry | 606 | 0 | 0 | 0.047075 |
| Ensemble FBCSP+TSMNet+DANN | Carry_CTTEA | 606 | 0 | 0 | 0.051585 |
| Ensemble FBCSP+TSMNet+DANN | Carry_FT_New | 606 | 0 | 0 | 0.047191 |
| Ensemble FBCSP+TSMNet+DANN | FT_New | 2610 | 0 | 0 | 0.031294 |
| Ensemble FBCSP+TSMNet+DANN | ZS_CTTEA | 2610 | 0 | 0 | 0.032293 |
| Ensemble FBCSP+TSMNet+DANN | ZS_Static | 2610 | 0 | 0 | 0.026729 |
| FBCSP | Carry | 606 | 0 | 0 | 0.038495 |
| FBCSP | Carry_CTTEA | 606 | 0 | 0 | 0.037400 |
| FBCSP | Carry_FT_New | 606 | 0 | 0 | 0.038523 |
| FBCSP | FT_New | 2610 | 0 | 0 | 0.011734 |
| FBCSP | ZS_CTTEA | 2610 | 0 | 0 | 0.011131 |
| FBCSP | ZS_Static | 2610 | 0 | 0 | 0.011263 |
| TS-LDA | Carry | 606 | 0 | 0 | 0.045828 |
| TS-LDA | Carry_CTTEA | 606 | 0 | 0 | 0.045307 |
| TS-LDA | Carry_FT_New | 606 | 0 | 0 | 0.048316 |
| TS-LDA | FT_New | 2610 | 0 | 1 | 0.000556 |
| TS-LDA | ZS_CTTEA | 2610 | 0 | 1 | 0.000952 |
| TS-LDA | ZS_Static | 2610 | 0 | 1 | 0.000641 |
| TSMNet | Carry | 606 | 0 | 0 | 0.117147 |
| TSMNet | Carry_CTTEA | 606 | 0 | 0 | 0.100022 |
| TSMNet | Carry_FT_New | 606 | 0 | 0 | 0.116083 |
| TSMNet | FT_New | 2610 | 0 | 0 | 0.042668 |
| TSMNet | ZS_CTTEA | 2610 | 0 | 0 | 0.092043 |
| TSMNet | ZS_Static | 2610 | 0 | 0 | 0.046447 |

| Dataset | Session | Subject_Sessions_x_Replicates | Median_Share | Max_Share | Above_50pct | Above_90pct |
|---|---|---|---|---|---|---|
| Alawieh2025 | 1 | 81 | 0.00 | 0.00 | 0 | 0 |
| Batista2022 | 1 | 60 | 0.00 | 0.00 | 0 | 0 |
| Brandl2020 | 1 | 48 | 0.00 | 0.00 | 0 | 0 |
| Dreyer2023 | 1 | 252 | 0.00 | 0.00 | 0 | 0 |
| Farabbi2020 | 1 | 36 | 0.00 | 0.03 | 0 | 0 |
| Farabbi2020 | 2 | 36 | 0.00 | 0.02 | 0 | 0 |
| Forenzo2023 | 1 | 72 | 0.00 | 0.00 | 0 | 0 |
| Kumar2024 | 1 | 54 | 0.00 | 0.00 | 0 | 0 |
| Kumar2024 | 2 | 54 | 0.00 | 0.00 | 0 | 0 |
| Lee2019_MI | 1 | 162 | 0.00 | 0.00 | 0 | 0 |
| Lee2019_MI | 2 | 162 | 0.00 | 0.00 | 0 | 0 |
| Leeuwis2021 | 1 | 165 | 0.00 | 0.03 | 0 | 0 |
| Ma2022 | ses-01 | 72 | 0.33 | 0.68 | 16 | 0 |
| Ma2022 | ses-02 | 60 | 0.40 | 0.81 | 25 | 0 |
| Ma2022 | ses-03 | 66 | 0.03 | 0.51 | 1 | 0 |
| Ma2022 | ses-04 | 60 | 0.62 | 0.92 | 38 | 3 |
| Ma2022 | ses-05 | 66 | 0.15 | 0.41 | 0 | 0 |
| Pan2023 | 1 | 42 | 0.00 | 0.00 | 0 | 0 |
| Pan2023 | 2 | 42 | 0.00 | 0.00 | 0 | 0 |
| Pan2025 | 1 | 30 | 0.00 | 0.00 | 0 | 0 |
| Pan2025 | 2 | 30 | 0.00 | 0.00 | 0 | 0 |
| Stieger2021 | 1 | 177 | 0.00 | 0.00 | 0 | 0 |
| Stieger2021 | 2 | 177 | 0.00 | 0.00 | 0 | 0 |
| Wang2025 | 1 | 45 | 0.00 | 0.00 | 0 | 0 |
| Wang2025 | 2 | 45 | 0.00 | 0.00 | 0 | 0 |
| Weibo2014 | 1 | 30 | 0.00 | 0.00 | 0 | 0 |
| XEnvGraz | ses-01 | 42 | 0.00 | 0.00 | 0 | 0 |
| XEnvGraz | ses-02 | 42 | 0.00 | 0.00 | 0 | 0 |
| XEnvHybridGraz | ses-01 | 138 | 0.00 | 0.00 | 0 | 0 |
| XEnvHybridGraz | ses-02 | 144 | 0.00 | 0.00 | 0 | 0 |
| Zhou2020 | 1 | 60 | 0.00 | 0.00 | 0 | 0 |
| Zhou2020 | 2 | 60 | 0.00 | 0.00 | 0 | 0 |

G2 counts eigenvalues at the floor; with float32 matrices partly clamped matrices are undercounted (a lower bound).

## K. Subjects

Block length: the trial at which the calibration block (first 10 trials of each class) ends; median over the subject-sessions.

| Dataset | Session | Decision | Decision_Reason | Available | Usable | Evaluated | Excluded | Calibration_Trials_Median | Block_Length_Median | Runs_z_Median |
|---|---|---|---|---|---|---|---|---|---|---|
| Dreyer2023 | 1 | analysed |  | 87 | 84 | 84 | sub-13 R3 (shares trials with 1/14); sub-14 R3 (shares trials with 1/13); sub-41 R5 (rank 13 of 21) | 20.00 | 22.00 | 2.07 |
| Weibo2014 | 1 | analysed |  | 10 | 10 | 10 |  | 20.00 | 20.00 | 0.82 |
| Brandl2020 | 1 | analysed |  | 16 | 16 | 16 |  | 20.00 | 20.00 | 12.02 |
| Forenzo2023 | 1 | analysed |  | 25 | 24 | 24 | sub-10 R2 (median trial SD 578.9 uV) | 20.00 | 20.00 | 3.98 |
| Yang2025 | 1 | not analysed | 0 subjects with a usable session (< 10) | 51 | 0 | 0 | sub-1 R2 (median trial SD 3345.2 uV); sub-2 R2 (median trial SD 5757.5 uV); sub-3 R2 (median trial SD 6500.5 uV); sub-4 R2 (median trial SD 4327.5 uV); sub-5 R2 (median trial SD 5119.8 uV); sub-6 R2 (median trial SD 5002.3 uV); sub-7 R2 (median trial SD 4749.0 uV); sub-8 R2 (median trial SD 4444.6 uV); sub-9 R2 (median trial SD 5782.2 uV); sub-10 R2 (median trial SD 4858.7 uV); sub-11 R2 (median trial SD 4766.7 uV); sub-12 R2 (median trial SD 4296.2 uV); sub-13 R2 (median trial SD 4076.8 uV); sub-14 R2 (median trial SD 3311.8 uV); sub-15 R2 (median trial SD 5228.8 uV); sub-16 R2 (median trial SD 5845.4 uV); sub-17 R2 (median trial SD 5560.0 uV); sub-18 R2 (median trial SD 4721.6 uV); sub-19 R2 (median trial SD 3687.0 uV); sub-20 R2 (median trial SD 6669.7 uV); sub-21 R2 (median trial SD 4037.2 uV); sub-22 R2 (median trial SD 9549.7 uV); sub-23 R2 (median trial SD 4175.4 uV); sub-24 R2 (median trial SD 5864.3 uV); sub-25 R2 (median trial SD 6045.8 uV); sub-26 R2 (median trial SD 6696.1 uV); sub-27 R2 (median trial SD 3060.0 uV); sub-28 R2 (median trial SD 7071.2 uV); sub-29 R2 (median trial SD 5648.5 uV); sub-30 R2 (median trial SD 8731.7 uV); sub-31 R2 (median trial SD 4086.5 uV); sub-32 R2 (median trial SD 5572.5 uV); sub-33 R2 (median trial SD 4867.3 uV); sub-34 R2 (median trial SD 5315.5 uV); sub-35 R2 (median trial SD 3488.0 uV); sub-36 R2 (median trial SD 3479.2 uV); sub-37 R2 (median trial SD 7151.3 uV); sub-38 R2 (median trial SD 44619.5 uV); sub-39 R2 (median trial SD 3612.5 uV); sub-40 R2 (median trial SD 4842.8 uV); sub-41 R2 (median trial SD 6538.7 uV); sub-42 R2 (median trial SD 3765.4 uV); sub-43 R2 (median trial SD 3492.2 uV); sub-44 R2 (median trial SD 6288.2 uV); sub-45 R2 (median trial SD 5100.9 uV); sub-46 R2 (median trial SD 4567.9 uV); sub-47 R2 (median trial SD 3119.0 uV); sub-48 R2 (median trial SD 6979.3 uV); sub-49 R2 (median trial SD 8729.1 uV); sub-50 R2 (median trial SD 6040.2 uV); sub-51 R2 (median trial SD 5486.6 uV) | 20.00 | 21.00 | 0.43 |
| Lee2019_MI | 1 | analysed |  | 54 | 54 | 54 |  | 20.00 | 23.00 | 1.41 |
| Lee2019_MI | 2 | analysed |  | 54 | 54 | 54 |  | 20.00 | 23.00 | 1.41 |
| Stieger2021 | 1 | analysed |  | 60 | 59 | 59 | sub-33 R6 (0 pairs across the calibration block, 19 exact) | 20.00 | 21.00 | 3.22 |
| Stieger2021 | 2 | analysed |  | 60 | 59 | 59 | sub-33 (session 1 excluded) | 20.00 | 22.00 | 3.21 |
| BNCI2014_001 | 1 | not analysed | 9 subjects with a usable session (< 10) | 9 | 9 | 0 |  | 20.00 | 21.00 | 1.34 |
| BNCI2014_001 | 2 | not analysed | 9 subjects with a usable session (< 10) | 9 | 9 | 0 |  | 20.00 | 21.00 | 1.34 |
| Cho2017 | 1 | not analysed | 0 subjects with a usable session (< 10) | 52 | 0 | 0 | sub-1 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-2 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-3 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-4 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-5 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-6 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-7 rule 1 (rule 1: protocol C (0/110 trials per class after the calibration block (< 5))); sub-8 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-9 rule 1 (rule 1: protocol C (0/110 trials per class after the calibration block (< 5))); sub-10 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-11 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-12 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-13 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-14 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-15 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-16 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-17 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-18 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-19 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-20 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-21 rule 1 (rule 1: protocol C (0/90 trials per class after the calibration block (< 5))); sub-22 rule 1 (rule 1: protocol C | 20.00 | 110.00 | -14.04 |
| Liu2024 | 1 | not analysed | 0 subjects with a usable session (< 10) | 50 | 0 | 0 | sub-1 rule 1 (rule 1: 40 trials (< 60)); sub-2 rule 1 (rule 1: 40 trials (< 60)); sub-3 rule 1 (rule 1: 40 trials (< 60)); sub-4 rule 1 (rule 1: 40 trials (< 60)); sub-5 rule 1 (rule 1: 40 trials (< 60)); sub-6 rule 1 (rule 1: 40 trials (< 60)); sub-7 rule 1 (rule 1: 40 trials (< 60)); sub-8 rule 1 (rule 1: 40 trials (< 60)); sub-9 rule 1 (rule 1: 40 trials (< 60)); sub-10 rule 1 (rule 1: 40 trials (< 60)); sub-11 rule 1 (rule 1: 40 trials (< 60)); sub-12 rule 1 (rule 1: 40 trials (< 60)); sub-13 rule 1 (rule 1: 40 trials (< 60)); sub-14 rule 1 (rule 1: 40 trials (< 60)); sub-15 rule 1 (rule 1: 40 trials (< 60)); sub-16 rule 1 (rule 1: 40 trials (< 60)); sub-17 rule 1 (rule 1: 40 trials (< 60)); sub-18 rule 1 (rule 1: 40 trials (< 60)); sub-19 rule 1 (rule 1: 40 trials (< 60)); sub-20 rule 1 (rule 1: 40 trials (< 60)); sub-21 rule 1 (rule 1: 40 trials (< 60)); sub-22 rule 1 (rule 1: 40 trials (< 60)); sub-23 rule 1 (rule 1: 40 trials (< 60)); sub-24 rule 1 (rule 1: 40 trials (< 60)); sub-25 rule 1 (rule 1: 40 trials (< 60)); sub-26 rule 1 (rule 1: 40 trials (< 60)); sub-27 rule 1 (rule 1: 40 trials (< 60)); sub-28 rule 1 (rule 1: 40 trials (< 60)); sub-29 rule 1 (rule 1: 40 trials (< 60)); sub-30 rule 1 (rule 1: 40 trials (< 60)); sub-31 rule 1 (rule 1: 40 trials (< 60)); sub-32 rule 1 (rule 1: 40 trials (< 60)); sub-33 rule 1 (rule 1: 40 trials (< 60)); sub-34 rule 1 (rule 1: 40 trials (< 60)); sub-35 rule 1 (rule 1: 40 trials (< 60)); sub-36 rule 1 (rule 1: 40 trials (< 60)); sub-37 rule 1 (rule 1: 40 trials (< 60)); sub-38 rule 1 (rule 1: 40 trials (< 60)); sub-39 rule 1 (rule 1: 40 trials (< 60)); sub-40 rule 1 (rule 1: 40 trials (< 60)); sub-41 rule 1 (rule 1: 40 trials (< 60)); sub-42 rule 1 (rule 1: 40 trials (< 60)); sub-43 rule 1 (rule 1: 40 trials (< 60)); sub-44 rule 1 (rule 1: 40 trials (< 60)); sub-45 rule 1 (rule 1: 40 trials (< 60)); sub-46 rule 1 (rule 1: 40 trials (< 60)); sub-47 rule 1 (rule 1: 40 trials (< 60)); sub-48 rule 1 (rule 1: 40 trials (< | 18.00 | 18.00 | 6.09 |
| PhysionetMI | 1 | not analysed | 0 subjects with a usable session (< 10) | 109 | 0 | 0 | sub-1 rule 1 (rule 1: 45 trials (< 60)); sub-2 rule 1 (rule 1: 45 trials (< 60)); sub-3 rule 1 (rule 1: 45 trials (< 60)); sub-4 rule 1 (rule 1: 45 trials (< 60)); sub-5 rule 1 (rule 1: 45 trials (< 60)); sub-6 rule 1 (rule 1: 45 trials (< 60)); sub-7 rule 1 (rule 1: 45 trials (< 60)); sub-8 rule 1 (rule 1: 45 trials (< 60)); sub-9 rule 1 (rule 1: 45 trials (< 60)); sub-10 rule 1 (rule 1: 45 trials (< 60)); sub-11 rule 1 (rule 1: 45 trials (< 60)); sub-12 rule 1 (rule 1: 45 trials (< 60)); sub-13 rule 1 (rule 1: 45 trials (< 60)); sub-14 rule 1 (rule 1: 45 trials (< 60)); sub-15 rule 1 (rule 1: 45 trials (< 60)); sub-16 rule 1 (rule 1: 45 trials (< 60)); sub-17 rule 1 (rule 1: 45 trials (< 60)); sub-18 rule 1 (rule 1: 45 trials (< 60)); sub-19 rule 1 (rule 1: 45 trials (< 60)); sub-20 rule 1 (rule 1: 45 trials (< 60)); sub-21 rule 1 (rule 1: 45 trials (< 60)); sub-22 rule 1 (rule 1: 45 trials (< 60)); sub-23 rule 1 (rule 1: 45 trials (< 60)); sub-24 rule 1 (rule 1: 45 trials (< 60)); sub-25 rule 1 (rule 1: 45 trials (< 60)); sub-26 rule 1 (rule 1: 45 trials (< 60)); sub-27 rule 1 (rule 1: 45 trials (< 60)); sub-28 rule 1 (rule 1: 45 trials (< 60)); sub-29 rule 1 (rule 1: 45 trials (< 60)); sub-30 rule 1 (rule 1: 45 trials (< 60)); sub-31 rule 1 (rule 1: 45 trials (< 60)); sub-32 rule 1 (rule 1: 45 trials (< 60)); sub-33 rule 1 (rule 1: 45 trials (< 60)); sub-34 rule 1 (rule 1: 43 trials (< 60)); sub-35 rule 1 (rule 1: 45 trials (< 60)); sub-36 rule 1 (rule 1: 45 trials (< 60)); sub-37 rule 1 (rule 1: 43 trials (< 60)); sub-38 rule 1 (rule 1: 45 trials (< 60)); sub-39 rule 1 (rule 1: 45 trials (< 60)); sub-40 rule 1 (rule 1: 45 trials (< 60)); sub-41 rule 1 (rule 1: 44 trials (< 60)); sub-42 rule 1 (rule 1: 45 trials (< 60)); sub-43 rule 1 (rule 1: 45 trials (< 60)); sub-44 rule 1 (rule 1: 45 trials (< 60)); sub-45 rule 1 (rule 1: 45 trials (< 60)); sub-46 rule 1 (rule 1: 45 trials (< 60)); sub-47 rule 1 (rule 1: 45 trials (< 60)); sub-48 rule 1 (rule 1: 45 trials (< | 20.00 | 20.00 | 3.08 |
| Shin2017A | 1 | not analysed | 0 subjects with a usable session (< 10) | 29 | 0 | 0 | sub-1 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-2 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-3 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-4 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-5 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-6 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-7 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-8 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-9 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-10 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-11 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-12 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-13 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-14 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-15 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-16 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-17 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-18 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-19 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-20 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-21 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-22 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-23 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-24 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-25 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-26 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-27 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-28 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing); sub-29 rule 1 (rule 1: 1 grid channels, C3/Cz/C4 missing) | 20.00 | 20.00 | 3.91 |
| Kumar2024 | 1 | analysed |  | 18 | 18 | 18 |  | 20.00 | 20.00 | 0.34 |
| Kumar2024 | 2 | analysed |  | 18 | 18 | 18 |  | 20.00 | 20.00 | 0.23 |
| Batista2022 | 1 | apart (O2) | median runs z -4.98 | 20 | 20 | 20 |  | 20.00 | 22.00 | -4.98 |
| Farabbi2020 | 1 | analysed |  | 12 | 12 | 12 |  | 20.00 | 20.50 | 1.82 |
| Farabbi2020 | 2 | analysed |  | 12 | 12 | 12 |  | 20.00 | 21.50 | 1.67 |
| Leeuwis2021 | 1 | analysed |  | 55 | 55 | 55 |  | 20.00 | 21.00 | 1.43 |
| Pan2023 | 1 | analysed |  | 14 | 14 | 14 |  | 20.00 | 20.00 | 4.95 |
| Pan2023 | 2 | analysed |  | 14 | 14 | 14 |  | 20.00 | 20.00 | 5.23 |
| Pan2025 | 1 | analysed |  | 10 | 10 | 10 |  | 20.00 | 22.00 | 0.00 |
| Pan2025 | 2 | analysed |  | 10 | 10 | 10 |  | 20.00 | 21.00 | -0.11 |
| Wang2025 | 1 | analysed |  | 15 | 15 | 15 |  | 20.00 | 20.00 | 7.09 |
| Wang2025 | 2 | analysed |  | 15 | 15 | 15 |  | 20.00 | 20.00 | 7.51 |
| Zhou2020 | 1 | analysed |  | 20 | 20 | 20 |  | 20.00 | 20.00 | 0.18 |
| Zhou2020 | 2 | analysed |  | 20 | 20 | 20 |  | 20.00 | 20.00 | 0.55 |
| Alawieh2025 | 1 | apart (design) | stress set of the v4.4 plan (by design) | 27 | 27 | 27 |  | 20.00 | 20.00 | 0.23 |
| XEnvGraz | ses-01 | analysed |  | 14 | 14 | 14 |  | 20.00 | 20.00 | 4.95 |
| XEnvGraz | ses-02 | analysed |  | 14 | 14 | 14 |  | 20.00 | 20.00 | 5.68 |
| XEnvHybridGraz | ses-01 | analysed |  | 46 | 46 | 46 |  | 20.00 | 22.00 | 0.79 |
| XEnvHybridGraz | ses-02 | analysed |  | 48 | 48 | 48 |  | 20.00 | 24.00 | 0.90 |
| Ma2022 | ses-01 | analysed |  | 24 | 24 | 24 |  | 20.00 | 21.00 | -0.14 |
| Ma2022 | ses-02 | analysed |  | 20 | 20 | 20 |  | 20.00 | 20.50 | 0.06 |
| Ma2022 | ses-03 | analysed |  | 22 | 22 | 22 |  | 20.00 | 21.00 | 0.58 |
| Ma2022 | ses-04 | analysed |  | 20 | 20 | 20 |  | 20.00 | 20.50 | 0.40 |
| Ma2022 | ses-05 | analysed |  | 22 | 22 | 22 |  | 20.00 | 21.00 | 0.19 |

## L. Limitations

- Datasets from one lab are not independent (XEnvGraz and XEnvHybridGraz; others not verified).
- Estimates on development data are expected to be optimistic.
- Reference_Drift and Session_Shift are not reported or analysed (known float32 defect, v4.6 results section 7). The frozen v4.6 and v4.7.2 unit code that Stage R reproduces computes them inside the units, so the per-unit files under tables/subject_level keep them; tables/V48_subjects.csv leaves them out.
- Data problems found by the inventory were present in earlier runs (Dreyer2023 sub-13/14 in v4.1 and v4.3; the Yang2025 amplitude in v4.2 and v4.3); their effect on those results is not verified.

## Stage times

| Stage | Label | Minutes | Status |
|---|---|---|---|
| I | inputs: import record, SHA-256 of every file, manifests, locked tables | 0.08 | ok |
| P | preflight: rules 1-7 recomputed on the imported files | 2.59 | ok |
| V | verification: v4.1 Stage B of BNCI2014_001 recomputed (weight cache off) | 2.62 | ok |
| R | Stage R: Pan2025 replicate 1 and XEnvGraz ses-01 replicate 1 against the locked rows | 17.14 | ok |
| E | v4.8 units (frozen evaluation, TSMNet, arms, G1, G2) | 1076.49 | ok |
| S | summaries (Q1-Q4, members, arms, sensitivity, health, subjects) | 0.02 | ok |

