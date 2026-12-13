# ProjectEEG v4.8 data inventory (release 4.8.0)

Settings e22f0b2a3306; written 2026-12-11T15:01:15; exit code 0. Read only: no accuracy was computed and no model was trained. The numbers describe the data; the v4.8 plan sets its rules after reading them.

Folders read: C:\Projeler\ProjectEEG_v4.4; C:\Projeler\ProjectEEG_v4.5; C:\Projeler\ProjectEEG_v4.6; C:\Projeler\ProjectEEG_v4.7

## Files

271 files, 271 ok; 5 manifests, 5 with their stored hash. Table V48I_files.csv.

## Datasets and sessions

| Dataset | Session | Group | N | Trials min/med/max | Grid (core) | Window s | Loader x | Median SD uV min-max (ratio) | SD outside 0.1-500 | Flat | >5000 uV (trials) | Rank < channels | Median z (O2) | First 20 one class | v4.7 rules |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Dreyer2023 | s1 | development v4.1-v4.3 | 87 | 160/240/240 | 21 (yes) | 3.50 | 1.0 | 5.30-117.74 (22.2) | 0 | 0 | 2 (6) | 1 | 2.07 (pass) | 0 | pass |
| Weibo2014 | s1 | development v4.1-v4.3 | 10 | 140/160/160 | 21 (yes) | 3.50 | 1.0 | 6.65-29.67 (4.5) | 0 | 0 | 0 (0) | 0 | 0.82 (pass) | 0 | pass |
| Brandl2020 | s1 | development v4.1-v4.3 | 16 | 502/504/504 | 21 (yes) | 3.50 | 1.0 | 8.50-17.36 (2.0) | 0 | 0 | 0 (0) | 0 | 12.02 (pass) | 0 | pass |
| Forenzo2023 | s1 | development v4.1-v4.3 | 25 | 72/73/75 | 21 (yes) | 3.50 | 1.0 | 2.81-578.90 (205.9) | 1 | 0 | 1 (20) | 0 | 3.98 (pass) | 0 | pass |
| Yang2025 | s1 | development v4.1-v4.3 | 51 | 199/200/200 | 20 (yes) | 3.50 | 1.0 | 3060.05-4.5e+04 (14.6) | 51 | 0 | 51 (10198) | 1 | 0.43 (pass) | 0 | pass |
| Lee2019_MI | s1 | development v4.1-v4.3, v4.5 | 54 | 100/100/100 | 20 (yes) | 3.50 | 1.0 | 5.19-32.50 (6.3) | 0 | 0 | 0 (0) | 0 | 1.41 (pass) | 0 | pass |
| Lee2019_MI | s2 | development v4.1-v4.3, v4.5 | 54 | 100/100/100 | 20 (yes) | 3.50 | 1.0 | 4.85-25.39 (5.2) | 0 | 0 | 0 (0) | 0 | 1.41 (pass) | 0 | pass |
| Stieger2021 | s1 | development v4.1-v4.3, v4.5 | 60 | 68/126/190 | 21 (yes) | 2.50 | 1.0 | 2.35-8.35 (3.6) | 0 | 0 | 0 (0) | 0 | 3.22 (pass) | 0 | pass |
| Stieger2021 | s2 | development v4.1-v4.3, v4.5 | 60 | 66/124/169 | 21 (yes) | 2.50 | 1.0 | 2.36-7.20 (3.1) | 0 | 0 | 0 (0) | 0 | 3.21 (pass) | 0 | pass |
| BNCI2014_001 | s1 | development v4.1-v4.3, v4.5 | 9 | 144/144/144 | 17 (yes) | 3.50 | 1.0 | 6.57-11.30 (1.7) | 0 | 0 | 0 (0) | 0 | 1.34 (pass) | 0 | fails |
| BNCI2014_001 | s2 | development v4.1-v4.3, v4.5 | 9 | 144/144/144 | 17 (yes) | 3.50 | 1.0 | 6.76-11.13 (1.6) | 0 | 0 | 0 (0) | 0 | 1.34 (pass) | 0 | fails |
| Cho2017 | s1 | development v4.1-v4.3 | 52 | 200/200/240 | 21 (yes) | 2.50 | 1.0 | 129.21-542.62 (4.2) | 1 | 0 | 2 (4) | 0 | -14.04 (fails) | 52 | pass |
| Liu2024 | s1 | development v4.1-v4.3 | 50 | 40/40/40 | 8 (yes) | 2.00 | 1.0 | 2.30-19.56 (8.5) | 0 | 0 | 1 (1) | 0 | 6.09 (pass) | 0 | fails |
| PhysionetMI | s1 | development v4.1-v4.3 | 109 | 36/45/57 | 21 (yes) | 3.50 | 1.0 | 4.65-58.30 (12.5) | 0 | 0 | 0 (0) | 0 | 3.08 (pass) | 0 | fails |
| Shin2017A | s1 | development v4.1-v4.3 | 29 | 60/60/60 | 1 (no) | 3.50 | 1.0 | 5.57-15.86 (2.8) | 0 | 0 | 0 (0) | 0 | 3.91 (pass) | 0 | fails |
| Kumar2024 | s1 | used in v4.4 | 18 | 80/80/80 | 11 (yes) | 3.50 | 1.0 | 3.06-6.03 (2.0) | 0 | 0 | 0 (0) | 0 | 0.34 (pass) | 0 | pass |
| Kumar2024 | s2 | used in v4.4 | 18 | 77/80/80 | 11 (yes) | 3.50 | 1.0 | 2.96-6.79 (2.3) | 0 | 0 | 0 (0) | 0 | 0.23 (pass) | 0 | pass |
| Batista2022 | s1 | used in v4.4 | 20 | 168/210/210 | 11 (yes) | 3.50 | 1.0 | 4.20-7.91 (1.9) | 0 | 0 | 0 (0) | 0 | -4.98 (fails) | 0 | pass |
| Farabbi2020 | s1 | used in v4.4 | 12 | 160/160/160 | 11 (yes) | 3.50 | 1.0 | 3.76-55.69 (14.8) | 0 | 0 | 0 (0) | 0 | 1.82 (pass) | 0 | pass |
| Farabbi2020 | s2 | used in v4.4 | 12 | 160/160/160 | 11 (yes) | 3.50 | 1.0 | 3.80-47.74 (12.6) | 0 | 0 | 0 (0) | 0 | 1.67 (pass) | 0 | pass |
| Leeuwis2021 | s1 | used in v4.4 | 55 | 160/160/160 | 11 (yes) | 3.50 | 1.0 | 5.69-14.52 (2.6) | 0 | 0 | 2 (2) | 0 | 1.43 (pass) | 0 | pass |
| Pan2023 | s1 | used in v4.4 | 14 | 120/120/120 | 21 (yes) | 3.50 | 1.0 | 6.26-29.63 (4.7) | 0 | 0 | 0 (0) | 0 | 4.95 (pass) | 0 | pass |
| Pan2023 | s2 | used in v4.4 | 14 | 120/120/120 | 21 (yes) | 3.50 | 1.0 | 5.21-25.17 (4.8) | 0 | 0 | 0 (0) | 0 | 5.23 (pass) | 0 | pass |
| Pan2025 | s1 | used in v4.4 | 10 | 160/180/201 | 21 (yes) | 3.50 | 1.0 | 3.66-32.36 (8.8) | 0 | 0 | 0 (0) | 0 | 0.00 (pass) | 0 | pass |
| Pan2025 | s2 | used in v4.4 | 10 | 170/180/200 | 21 (yes) | 3.50 | 1.0 | 4.05-15.12 (3.7) | 0 | 0 | 0 (0) | 0 | -0.11 (pass) | 0 | pass |
| Wang2025 | s1 | used in v4.4 | 15 | 200/200/200 | 21 (yes) | 3.50 | 1.0 | 5.82-13.15 (2.3) | 0 | 0 | 1 (1) | 0 | 7.09 (pass) | 0 | pass |
| Wang2025 | s2 | used in v4.4 | 15 | 200/200/200 | 21 (yes) | 3.50 | 1.0 | 5.73-13.88 (2.4) | 0 | 0 | 1 (1) | 0 | 7.51 (pass) | 0 | pass |
| Zhou2020 | s1 | used in v4.4 | 20 | 119/120/146 | 21 (yes) | 3.50 | 1.0 | 2.92-6.85 (2.3) | 0 | 0 | 0 (0) | 0 | 0.18 (pass) | 0 | pass |
| Zhou2020 | s2 | used in v4.4 | 20 | 120/120/120 | 21 (yes) | 3.50 | 1.0 | 2.57-8.31 (3.2) | 0 | 0 | 2 (4) | 0 | 0.55 (pass) | 0 | pass |
| Alawieh2025 | s1 | used in v4.4 (stress set) | 27 | 60/80/160 | 11 (yes) | 3.50 | 1.0 | 2.88-7.84 (2.7) | 0 | 0 | 0 (0) | 0 | 0.23 (pass) | 0 | pass |
| XEnvGraz | ses-01 | confirmatory v4.7 | 14 | 120/120/140 | 21 (yes) | 3.50 | 1.0 | 7.67-39.93 (5.2) | 0 | 0 | 0 (0) | 0 | 4.95 (pass) | 0 | pass |
| XEnvGraz | ses-02 | confirmatory v4.7 | 14 | 120/120/140 | 21 (yes) | 3.50 | 1.0 | 7.84-26.56 (3.4) | 0 | 0 | 0 (0) | 0 | 5.68 (pass) | 0 | pass |
| XEnvHybridGraz | ses-01 | confirmatory v4.7 | 46 | 79/80/80 | 21 (yes) | 3.50 | 1.0 | 5.93-41.13 (6.9) | 0 | 0 | 2 (2) | 0 | 0.79 (pass) | 0 | pass |
| XEnvHybridGraz | ses-02 | confirmatory v4.7 | 48 | 80/80/80 | 21 (yes) | 3.50 | 1.0 | 2.91-29.32 (10.1) | 0 | 0 | 0 (0) | 0 | 0.90 (pass) | 0 | pass |
| Ma2022 | ses-01 | confirmatory v4.7 | 24 | 74/94/100 | 11 (yes) | 3.50 | 1.0 | 0.58-3.77 (6.5) | 0 | 0 | 1 (1) | 0 | -0.14 (pass) | 0 | pass |
| Ma2022 | ses-02 | confirmatory v4.7 | 20 | 82/95/100 | 11 (yes) | 3.50 | 1.0 | 0.75-5.73 (7.7) | 0 | 0 | 1 (1) | 0 | 0.06 (pass) | 0 | pass |
| Ma2022 | ses-03 | confirmatory v4.7 | 22 | 83/96/100 | 11 (yes) | 3.50 | 1.0 | 0.36-6.89 (19.3) | 0 | 0 | 0 (0) | 0 | 0.58 (pass) | 0 | pass |
| Ma2022 | ses-04 | confirmatory v4.7 | 20 | 87/98/100 | 11 (yes) | 3.50 | 1.0 | 0.40-7.51 (18.9) | 0 | 0 | 1 (1) | 0 | 0.40 (pass) | 0 | pass |
| Ma2022 | ses-05 | confirmatory v4.7 | 22 | 83/97/100 | 11 (yes) | 3.50 | 1.0 | 0.72-8.03 (11.1) | 0 | 0 | 0 (0) | 0 | 0.19 (pass) | 0 | pass |

## Copies

- Exact copies (identical EEG array): 1 groups (V48I_exact_copies.csv).
- Near copies (r > 0.99): 3 pairs with at least half of the shorter session matching, 2 pairs with fewer (V48I_near_copies.csv; scope 'within dataset' or 'across datasets').
- Subject-sessions with repeated trials inside them: 5 (V48I_repeated_trials.csv).

  - within dataset: Liu2024 s1 sub-004 / Liu2024 s1 sub-005: m 40 of 40, max r 1.0000, labels agree 40 of 40
  - within dataset: Liu2024 s1 sub-011 / Liu2024 s1 sub-015: m 40 of 40, max r 1.0000, labels agree 40 of 40
  - within dataset: Liu2024 s1 sub-047 / Liu2024 s1 sub-049: m 40 of 40, max r 1.0000, labels agree 40 of 40

## Tables

V48I_files, V48I_manifests, V48I_other_checkpoints, V48I_v472_manifest, V48I_datasets, V48I_subject_sessions, V48I_large_trials, V48I_exact_copies, V48I_near_copies, V48I_repeated_trials, V48I_not_in_across_scan.

