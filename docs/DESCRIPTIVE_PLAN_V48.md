# ProjectEEG v4.8: descriptive plan

Status: approved by the user on 2026-12-11 and frozen with code release 4.8.1 (2026-12-12), before any v4.8 unit is
computed. Written from a blank page after the read-only inventory of release 4.8.0; it takes in the checked findings of
two external reviews (11.12.2026) and the label check of section 3.5. The SHA-256 of this file (12 hex, line endings
normalised) and the hash of `CONFIG V48` (`code/v48_settings.py`) are checked at every start of the run and recorded in
`results_v48/logs/v48_lock.json` and in the report. The plan is committed and pushed to the public repository before the
run (section 9). Plain text only: no LaTeX.

## 0. What was known before this plan

- Every dataset in this plan was used before (v4.1 to v4.7.2), so results on it are known:
  - v4.1 development: Dreyer2023, Lee2019_MI, Cho2017, BNCI2014_001, Liu2024, PhysionetMI, Shin2017A;
  - v4.2 held-out test (earlier system): Weibo2014, Stieger2021, Brandl2020, Forenzo2023, Yang2025; all five then
    joined the v4.3 development pool a;
  - v4.4 confirmatory test of pool c, first session, with the v4.4 system: Kumar2024, Batista2022, Farabbi2020,
    Leeuwis2021, Pan2023, Pan2025, Wang2025, Zhou2020, Alawieh2025 (stress set);
  - with the system of this plan: v4.5 Part B (Lee2019_MI, Stieger2021, BNCI2014_001, sessions 1 and 2;
    development); v4.6 (six pool c datasets, sessions 1 and 2; locked; its session-1 result served as the development
    estimate of v4.7); v4.7.2 (XEnvGraz, XEnvHybridGraz, Ma2022; locked).
- Therefore v4.8 is descriptive. It tests no hypothesis and adds no confirmatory claim. In the preprint it has its own
  section after the confirmatory results of v4.4, v4.6 and v4.7.
- Before this plan the data were described only by read-only inventories; no accuracy was computed for them. This plan
  uses the inventory of release 4.8.0 (run 11.12.2026, settings e22f0b2a3306, tables `V48I_*`) and the label check of
  section 3.5. Every exclusion in section 3 is named from them and rests on stored data only (counts, label order,
  amplitude, covariance rank, signal identity), never on a classification result.
- Data problems found by the inventory were present in earlier runs: the Dreyer2023 sub-13/14 copy in v4.1 and v4.3;
  the Yang2025 amplitude in v4.2 and v4.3 (its checkpoint equals the v4.2 one, SHA-256 checked 11.12.2026). Their effect
  on those results is not verified.

## 1. Purpose and questions

Describe, on all usable data of the project, how the frozen system behaves under the calibration strategies, and how
far the estimates differ between data used to develop the system and data it first met in a confirmatory test.

- **Q1 (main).** First session (session 1; for the v4.7 datasets the first usable session, as in v4.7.2; section 3.4),
  cold start: D1 = ZS_CTTEA - FT_New (zero labels with online alignment against a 20-trial calibration), D2 = ZS_CTTEA -
  ZS_Static (gain of online alignment), D3 = FT_New - ZS_Static (gain of 20 labelled trials).
- **Q2.** Q1 by group of first use:
  - development: data on which the system or its parts were chosen (v4.1, the v4.3 pools, v4.5);
  - first tested in v4.4: tested once with the v4.4 system, before the current system existed; six of them were then
    evaluated with the current system in v4.6, Leeuwis2021 never;
  - first tested in v4.7: first met by the current system in its confirmatory test.
- **Q3.** Returning user, second session with the session-1 labels carried over: D1b = Carry_CTTEA - FT_New,
  D2b = Carry_CTTEA - ZS_Static (the v4.6 contrasts), on the eight datasets whose second session was built for v4.5 and
  v4.6 (a second recording day in MOABB's order). Not in Q3: the v4.7 datasets. XEnvGraz and XEnvHybridGraz record two
  environments in counterbalanced order, not a return visit; Ma2022 was analysed only as independent cold starts in
  v4.7, and a carry-over analysis of it would be a new protocol on a dataset near chance. Their later sessions are
  reported as cold starts (section 3.4).
- **Q4.** Robustness to data quality: Q1 and Q3 without flagged subject-sessions (section 7).

## 2. System and evaluation (frozen code, nothing tuned)

- **System:** the equal-weight mean of the probabilities of FBCSP, TSMNet and EEGNet-DANN ("Ensemble
  FBCSP+TSMNet+DANN"), unchanged since v4.6. **Comparator:** FBCSP + TS-LDA + EEGNet-DANN. The four members are reported
  too. TSMNet exactly as in v4.6, including review properties M1 and M2.
- **Frozen check at every start** (the run stops if any differs): every row of the v4.7.2 frozen check (core code
  082256fdf884, config 6327a92b59e8, `cross_session.py` 76d07db090, the v4.6 plan and settings, the v4.7 plan and
  settings, amendment 1 and the v4.7.2 settings), plus this plan and `CONFIG V48`.
- **Arms.** First session: ZS_Static, ZS_CTTEA, FT_New. Second session: Carry, Carry_CTTEA, Carry_FT_New, and the
  first-session arms. Definitions of the v4.5 plan section 4, the Part B addendum section 3 and the v4.6 plan.
- **First session (cold start):** population models are trained on the same session of the other subjects of the same
  dataset (cross-subject cross-validation within the dataset, `dev_evaluation.run_frozen_evaluation`; TSMNet per fold as
  in `unit46.py`). This is the session-1 path of the v4.6 unit, which is also the v4.7 unit.
- **Second session:** the v4.6 unit (population models from session 1 of the other subjects; the test subject's
  session-1 labels carried over).
- **v4.7 datasets:** every session an independent cold start, exactly as the v4.7.2 units.
- **Replicates: 3,** `CONFIG["V43"]["replicates"]` 1-3 (default partition; partition seeds 101 and 202 with seed bases
  1042 and 2042): the replicates of v4.6 and the first three of the ten of v4.7.2.
- **Caches:** new empty folders (`data/cache_v48/`); no model or covariance from an earlier run is read, so every
  network is retrained and the reproduction check (section 5) is a real recomputation.
- **Stage V:** before the first unit, v4.1 Stage B of BNCI2014_001 is recomputed with the cache off and must equal v4.1.
  It checks the frozen v4.1 path only (FBCSP, TS-LDA, EEGNet-DANN); TSMNet and the arms are checked by Stage R
  (section 5). BNCI2014_001 is not analysed (section 3.3).

## 3. Data

### 3.1 Sources (no new download)

The files read by the 4.8.0 inventory, imported read-only and checked against the SHA-256 in `V48I_files.csv` (that
table's own SHA-256, 3bb8ee51d84d..., is recorded in `CONFIG V48`); any difference stops the run:

- session 1 of every v4.1-v4.4 dataset: the checkpoints in `C:\Projeler\ProjectEEG_v4.4\data\checkpoints` (the copies
  in the v4.5-v4.7 folders are byte-identical). Older references: the five v4.2 held-out checkpoints equal
  `reference/v4.2/heldout_manifest.json`, the v4.4 datasets the v4.4 manifest 62ba1f926e96 (checked 11.12.2026); the
  v4.1 checkpoints (Dreyer2023, Lee2019_MI) have no older recorded hash, so the inventory's SHA-256 is their reference;
- session 2 of Lee2019_MI and Stieger2021: v4.5 folder, manifest e996a207cb41;
- session 2 of the six pool c datasets: v4.6 folder, manifest 08d06e7e53cd;
- the v4.7 datasets: `data/v472/` of the v4.7 folder, manifest 4b01f2cfa16e (rules R1-R4 of amendment 1 already
  applied).

Data preparation is that of each source and is not repeated: band-pass 1-40 Hz, 160 Hz, the window from 0.5 s after
the start of the dataset's imagery interval to its end, at most 4.0 s (3.5 s, 560 samples; Stieger2021 2.5 s, 400
samples), the channels of the 21-channel sensorimotor grid that the dataset has (analysed datasets: 11, 20 or 21, always
with C3, Cz and C4), microvolts, float32, label 1 = right hand.

### 3.2 Rules (stored data only; applied in this order)

Every exclusion below removes the subject-session, or the dataset, from training and from evaluation. O2 (rule 2)
excludes nothing: it moves a dataset to separate reporting.

1. **Data rules of v4.7** (section 3.4 items 4-5): a usable subject-session has at least 60 left/right trials, both
   classes, at least 11 grid channels including C3, Cz and C4, and the protocol C minimum: with the calibration block =
   the first 10 trials of each class (`evaluation.split_subject_trials`), at least 20 evaluation trials and 5 per class
   after the block (`online_alignment.causal_split`). A dataset needs at least 10 subjects with a usable session.
2. **O2:** a dataset whose median runs-test z is below -3 is evaluated and reported apart, not in the main means.
3. **R2 amplitude:** first per subject-session: a median trial SD (SD over samples per trial and channel, mean over
   channels, median over trials) outside 0.1-500 uV excludes it. Then per dataset-session on what remains: if the
   largest median is more than 50 times the smallest, the dataset is not analysed (none expected: largest ratio at this
   step 22.2, Dreyer2023, whose largest median is sub-41; 19.3 once R5 excludes sub-41, Ma2022 ses-03).
4. **R3 copies:** every trial of a dataset is compared with every trial of the other subject-sessions of the same
   dataset, all sessions together (so also a subject's own sessions), on its channels and shortest window (mean
   removed, unit norm). Two subject-sessions that share at least one trial with r > 0.99 are both excluded, for training
   and for evaluation (which copy is the original cannot be known). Pairs across datasets (C3, Cz, C4, 400 samples) are
   reported, not acted on: population models are trained within a dataset, so such a pair cannot reach a test
   subject's training.
5. **R4 dead channels:** a grid channel with SD below 1e-4 times the session's median channel SD excludes the
   subject-session (none found).
6. **R5 covariance rank (new):** the eigenvalues of the mean of the trace-normalised trial covariances (time mean
   removed, float64; `inventory48.cov_rank`); rank = the number above 1e-6 times the largest. A rank below the channel
   count excludes the subject-session: the alignment and the Riemannian members need a full-rank reference covariance.
7. **R6 repeated trials inside a session (new):** a pair of trials of one subject-session with r > 0.99 excludes the
   subject-session if one trial is a calibration trial and the other an evaluation trial (FT_New would be trained on a
   copy of a test trial), or if the pair is an exact copy (r > 0.9999; the recording holds the same trials twice, as R3
   between subjects). Other pairs are flagged only.
8. **Trials above 5,000 uV:** no trial is removed; the subject-session is flagged (user decision 11.12.2026).

Alawieh2025 is reported apart by design (the stress set of the v4.4 plan), not by a data rule.

### 3.3 Named exclusions and flags

The preflight of the run recomputes rules 1-7 and must find exactly these lists; any other result stops the run before
the lock (resolved only by a declared deviation).

**Datasets not analysed:**
- BNCI2014_001: 9 subjects (rule 1).
- Cho2017: trials stored class-sorted, every first-20 block holds one class, so protocol C is impossible in all 52
  subjects; O2 median z -14.04.
- Liu2024: 40 trials per patient, 8 grid channels, 2.0 s window (rule 1); also three copied patient pairs (4/5, 11/15,
  47/49; all 40 trials, labels identical).
- PhysionetMI: 36-57 trials per subject (rule 1).
- Shin2017A: 1 grid channel, no C3/Cz/C4 (rule 1).
- Yang2025: median trial SD 3,060-44,620 uV in all 51 subjects (R2; about 1000 times the usual range; cause not
  verified). Not analysed (user decision, 11.12.2026).

**Subject-sessions excluded inside analysed datasets (detected by the preflight):**
- Dreyer2023 sub-13 and sub-14 (session 1): R3, one 40-trial run shared (r 1.0000), labels agree in 20 of 40.
- Dreyer2023 sub-41 (session 1): R5, rank 13 of 21 (eigenvalue ratio 3.9e-7); 261 repeated trial pairs inside it.
- Forenzo2023 sub-10 (session 1): R2, median trial SD 578.9 uV (next highest 6.5); 20 trials above 5,000 uV.
- Stieger2021 sub-33 (session 1): R6, trials 61-79 are exact copies of trials 136-154 (19 pairs, r 1.0, labels
  identical; all in the evaluation trials, no calibration trial involved). Also out of Q3 (no session 1).
- Protocol C: none (label check, section 3.5).

**Inherited from the v4.7.2 manifest (not re-detected; the preflight checks the manifest's status):** the 18
subject-sessions excluded by amendment 1 R3 (XEnvHybridGraz sub-060 and sub-061 ses-01; Ma2022: the 16 listed in
amendment 1 section 3).

**Datasets evaluated and reported apart:** Batista2022, N 20 (O2 median z -4.98); Alawieh2025, N 27 (stress set).

**Flagged, kept (sensitivity rows, section 7):**
- Trials above 5,000 uV (13 subject-sessions, 19 trials): Dreyer2023 sub-4 (5 trials; 15 and 16 in the calibration
  block) and sub-9 (1); Leeuwis2021 sub-3 and sub-10 (1 each); Wang2025 sub-2 session 1 and session 2 (1 each);
  Zhou2020 sub-5 session 2 (1) and sub-19 session 2 (3); XEnvHybridGraz sub-39 and sub-52 ses-01 (1 each); Ma2022 sub-2
  ses-01 (trial 0, in the calibration block) and ses-02, sub-12 ses-04 (1 each). Only the three trials named are in a
  calibration block; all others are evaluation trials (section 3.5).
- Repeated trials inside a session (R6, flag only): Dreyer2023 sub-29, 15 pairs, all among the evaluation trials,
  r 0.990-0.993, labels equal in 9 of 15 (not exact copies; probably a common slow waveform).

**Copy scans, scope and result:** within each dataset all sessions were scanned; pairs found only in Liu2024 and
Dreyer2023 (and, earlier, by v4.7.2 R3). Across datasets 146,946 trials of 1,106 subject-sessions in 22 datasets were
scanned (Liu2024 and Shin2017A not: window or channels); one pair was found, Yang2025 sub-38 / XEnvHybridGraz sub-39
ses-01 (11 of the 80 trials of the shorter session matched 16 trials of the other, max r 0.9946; of the 19 matched trial
pairs 9 have equal labels; most likely a common slow drift, not a copy; not verified). Moot here: Yang2025 is not
analysed.

### 3.4 Analysis sets (expected; N from the preflight)

- **Main (Q1), first session, K 16, N 478:**
  - development: Dreyer2023 84, Weibo2014 10, Brandl2020 16, Forenzo2023 24, Lee2019_MI 54, Stieger2021 59 (K 6, N 247);
  - first tested in v4.4: Kumar2024 18, Farabbi2020 12, Leeuwis2021 55, Pan2023 14, Pan2025 10, Wang2025 15,
    Zhou2020 20 (K 7, N 144);
  - first tested in v4.7: XEnvGraz 14, XEnvHybridGraz 48, Ma2022 25 (K 3, N 87), the N of v4.7.2. First session as v4.7
    (`analysis47._first_sessions`): among the subject's usable sessions, the one with the earlier `acq_time` when both
    have one, else the lowest session label. By `acq_time`, XEnvHybridGraz sub-74 to sub-78 take ses-02 (recorded before
    ses-01; section 3.5). Three subjects enter with a later session because their earlier ones are excluded:
    XEnvHybridGraz sub-60 and sub-61 (ses-02), Ma2022 sub-16 (ses-05).
- **Returning user (Q3), K 8, N 202:** Lee2019_MI 54, Stieger2021 59 (development of the protocol), Kumar2024 18,
  Farabbi2020 12, Pan2023 14, Pan2025 10, Wang2025 15, Zhou2020 20 (v4.6 data).
- **Later v4.7 sessions:** each as a cold start, as v4.7.2 (descriptive; mainly the reproduction check).

### 3.5 Label check before the freeze (done 11.12.2026)

Read only, on the user's PC, from the stored labels and signals of the files of section 3.1 (no model, no accuracy;
a read-only script of an external review): protocol C fails in no subject-session of the analysed datasets; the
spike trials in a calibration block are the three named in section 3.3; no repeated pair crosses the calibration block
(Dreyer2023 sub-29, Stieger2021 sub-33); the five v4.2 held-out checkpoints equal their v4.2 hashes; XEnvHybridGraz
sub-74 to sub-78 have ses-02 before ses-01 by `acq_time` (also checked on the v4.7.2 manifest 4b01f2cfa16e on
12.12.2026). The run's preflight recomputes all of it with the project's
own functions (`evaluation.split_subject_trials`, `online_alignment.causal_split`, `analysis47._first_sessions`) and
stops on any difference.

## 4. Outcomes and summaries

- Split of each session: protocol C (section 3.2, rule 1; the evaluation trials are scored one by one, causally).
- Per model, arm, subject-session and replicate: balanced accuracy and Brier score on the evaluation trials.
- Contrasts in pp: 100 x the difference of balanced accuracies (section 1).
- Subject value: the mean over the 3 replicates. Dataset estimate: the mean over its subjects.
- **Main statistic:** the mean of dataset means (equal weights), `stats.weighted_dataset_mean`: SE = sqrt(sum_k a_k^2
  s_k^2 / n_k) with a_k = 1/K and s_k the within-dataset SD; 95% interval = estimate +- 1.96 SE. This interval is
  conditional on the datasets: it does not include the spread between datasets. Beside it, for that spread: the
  DerSimonian-Laird estimate with the HKSJ 95% interval (q floored at 1, as frozen) and the 95% prediction interval
  (t with K - 2 degrees of freedom), as `analysis46.re_meta`. Also the subject-weighted mean and the shares of subjects
  below -2 pp and above +2 pp (subject values rounded to 1e-9 pp before counting).
- **Small K:** with K >= 3 everything above is reported; with K = 2 the dataset values, the main statistic with its
  conditional interval and the DerSimonian-Laird estimate only (no HKSJ, no prediction interval); with K = 1 the dataset
  values only. The v4.7 group has K 3, two of its datasets from one lab: its intervals are labelled as such.
- No hypothesis test and no p-value.

## 5. Reproduction checks (fail-closed)

- **v4.6:** for the six pool c datasets, every balanced accuracy and Brier score (every model, arm, subject, session and
  replicate) must equal the locked `V46_arms.csv` within 1e-9.
- **v4.7.2:** for the nine v4.7 dataset-sessions, replicates 1-3 must equal the rows of replicates 1-3 of the locked
  `V472_arms.csv` within 1e-9.
- The equality holds row by row only. The locked v4.7.2 summaries average 10 replicates over all sessions, the v4.8
  summaries 3 replicates over the first session, so the two summaries differ by design; both are reported (section 7).
- The locked tables are imported read-only from the v4.6 and v4.7 folders; their SHA-256 is recorded in `CONFIG V48`
  (`V46_arms.csv` d2d7a92e9d70..., `V472_arms.csv` 8f703d224d41...; for the Part B comparison `V45B_arms.csv`
  e36650772ff2...).
- **Order:** Stage R first computes one small unit of each (Pan2025 replicate 1; XEnvGraz ses-01 replicate 1); a
  mismatch stops the run before any other unit. After all units the full comparison runs; a mismatch stops the run
  before the summaries (exit 2).
- **v4.5 Part B** (Lee2019_MI, Stieger2021): compared where the locked Part B tables hold the same quantity; differences
  are reported, no stop (different code path; whether a row-level comparison is possible is not verified).
  Stieger2021 has N 59 here against 60 in Part B (sub-33 excluded by R6), so the training subjects of its folds differ
  and its rows are not comparable; Lee2019_MI has the same 54 subjects.

## 6. Run health and completeness

- **G1 constant output:** for every model, arm, subject-session and replicate, the SD of the predicted probability of
  class 1 over the evaluation trials; below 1e-6 flags (as v4.7.2). **G1b near-constant:** the same SD below 1e-3 flags
  too. Neither stops the run.
- **G2 TSMNet clamp share:** the share of eigenvalues at or below 1e-4 x (1 + 1e-6), per fold and per test
  subject-session; flagged above 90%. Never stops the run.
- Handling of G1, G1b, G2 and the spike flags (user decision 11.12.2026): the system is unchanged; flags are reported
  and shown in sensitivity rows.
- **Completeness gate** (before any summary): no unit failed; every subject-session of an analysis set has every model
  and arm with a finite balanced accuracy and Brier score in all 3 replicates; TSMNet's smallest eigenvalue is at least
  0.9 x 1e-4 in every fold. The last item is a numerical check (no eigenvalue below ReEig's floor); it does not detect a
  collapsed network, which G1, G1b and G2 report. Otherwise the run stops before the summaries.

## 7. Descriptive analyses

1. Q1: D1, D2, D3 of the system, main statistic and per dataset; the same contrasts for the four members and the
   comparator.
2. Q2: the same per group, and the group means side by side.
3. Q3: D1b and D2b of the system, all and per group (development of the protocol vs v4.6 data), per dataset; members and
   comparator too.
4. Balanced accuracy and Brier of every arm for the four members, the system and the comparator.
5. System against comparator in every arm.
6. **Sensitivity rows** (subject-sessions removed from evaluation only; training unchanged):
   - S1 without the spike-flagged subject-sessions;
   - S2 without the subject-sessions where the system or any of its three members (FBCSP, TSMNet, EEGNet-DANN) has a G1
     or G1b flag in any arm and replicate;
   - S3 without the subject-sessions whose TSMNet clamp share is above 90% in any replicate;
   - S4 without the subject-sessions with repeated-trial flags (Dreyer2023 sub-29);
   - S5 with Batista2022 and Alawieh2025 added;
   - S6 leave one dataset out;
   - S7 without Ma2022 (authors' preprocessing, near chance in v4.7.2).
   Limitation, stated with the rows: the flagged subject-sessions stay in the training folds of the other subjects, so
   S1-S4 show their effect on evaluation, not on training.
7. The v4.8 estimates next to the locked summaries of v4.6 and v4.7.2 (same rows by section 5, different averaging) and
   next to the earlier development estimates, named as such.
8. Subjects: per dataset and session the subjects available, usable, evaluated and excluded, with the reason; the
   calibration block length and the runs-test z.
9. Limitations stated with the results: datasets from one lab are not independent (XEnvGraz and XEnvHybridGraz;
   others not verified); estimates on development data are expected to be optimistic.

Not computed: Reference_Drift and session_shift (known float32 defect, v4.6 results section 7).

## 8. Reported regardless of outcome

The frozen check, the preflight lists (section 3.3) with every exclusion and its reason, the label check (section 3.5),
Stage V, Stage R and the full reproduction check, G1, G1b and G2, the completeness gate, every table of section 7. Small
and negative results are reported in the same way as positive ones.

## 9. Run steps and run time

1. Tests (analysis environment), including `tests/test_py311_syntax.py`.
2. `python code/main.py --v48-import C:\Projeler\ProjectEEG_v4.4 --v48-import C:\Projeler\ProjectEEG_v4.5
   --v48-import C:\Projeler\ProjectEEG_v4.6 --v48-import C:\Projeler\ProjectEEG_v4.7`: copies the files of section 3.1
   (session-1 checkpoints from the v4.4 folder) and the locked tables, each checked against its recorded SHA-256.
3. Smoke test: `python code/main.py --v48 --smoke` (stand-in data; writes only into `results_smoke/v48`; a rough
   measure of run time).
4. Commit and push this plan and the code of release 4.8.1 to the public repository. The run checks it (read-only git
   queries) and stops otherwise; `--v48-skip-git-check` runs anyway and the report says the commit was not verified.
5. Run: `python code/main.py --v48`: frozen check, inputs, preflight, Stage V, lock (`results_v48/logs/v48_lock.json`),
   Stage R, units, completeness gate, reproduction check, summaries, report, results zip. Resumable; results are never
   overwritten.

Units: one per dataset and replicate for the 8 two-session datasets (24), one per dataset and replicate for the 7 other
single-session datasets (21), one per dataset-session and replicate for the v4.7 data (27): 72 units.
Run time: about 15-30 h on the user's laptop (scaled from v4.6, 260 min, and v4.7.2, 699.5 min, by the number of
trials; not verified). The smoke test measures it.

## 10. Deviations

- No change to sections 2-6 after the freeze.
- Technical fixes that cannot change a number (file handling, messages) are logged in `docs/CHANGELOG.md` with their
  reason.
- Any other change, including the resolution of a stop, is a declared deviation reported next to the result it could
  affect.

## 11. Decisions before the freeze and implementation

- **Decided 11.12.2026 (user):** TSMNet collapse and spike trials are flagged and shown in sensitivity rows; the
  system is unchanged (keeps the reproduction check of section 5). Not chosen: excluding flagged subject-sessions from
  the main analysis, robust scaling.
- **Decided 11.12.2026 (user):** Yang2025 is not analysed (section 3.3).
- **Approved 11.12.2026 (user):** copied trials out (Stieger2021 sub-33 excluded by R6).
- **Approved 11.12.2026 (user):** Q3 without the v4.7 datasets (section 1); the first session of the v4.7 datasets as
  v4.7's frozen code (`analysis47._first_sessions` takes the first usable session; the v4.7 plan text, section 12 item
  14, names ses-01 or the earlier `acq_time`), N 87, rather than "first recorded session or none" (N 84); the named
  exclusions of section 3.3 and the three groups of section 1.
- **Implementation (release 4.8.1):** `CONFIG V48` in `code/v48_settings.py` (lists of section 3.3 under 'expected',
  groups, contrasts, rules, locked tables). `build48.py`: import, input checks, loaders (the excluded subjects are
  removed before anything is computed; a subject whose session 1 is excluded has no session 2 either). `preflight48.py`:
  rules 1-7 with the inventory's measures (`inventory48`, `build472` functions), compared with 'expected'.
  `unit48.py`: the two-session unit (the v4.6 unit line by line, plus G1 and G2) and the single-session unit (the v4.7.2
  unit line by line on session 1); the v4.7 data run through `unit472.v472_unit` unchanged. `run48.py`: units, Stage R,
  lock, completeness gate, reproduction check, Part B comparison, record of the public commit. `analysis48.py`,
  `report48.py`: section 7 and section 8. Modules of earlier releases called unchanged and checked at every start:
  `unit472.py`, `build472.py`, `session2.py`, `build46.py`, `analysis46.py`, `inventory48.py`.
- **Details fixed with the code:** replicate r = `CONFIG["V43"]["replicates"][r]`; session labels '1' and '2' for the
  project datasets, the v4.7 labels otherwise; rule 2 (O2) uses the median runs z over the dataset's usable
  subject-sessions, all sessions; the R2 ratio of rule 3 uses the subject-sessions that pass rule 1 and the R2 range;
  R6 "evaluation trial" = a protocol C evaluation trial (after the calibration block); the inherited v4.7.2 exclusions
  of section 3.3 are checked as the 18 subject-sessions whose manifest status is 'not usable' with reason R3; the smoke
  test runs one dataset of each kind (Dreyer2023; Lee2019_MI and Pan2025; XEnvGraz) on stand-in data with 1 replicate.
- **Recorded at the freeze:** SHA-256 of `V48I_files.csv` 3bb8ee51d84d6ec5..., `V46_arms.csv` d2d7a92e9d70c55c...,
  `V472_arms.csv` 8f703d224d412bc5..., `V45B_arms.csv` e36650772ff2778e... (full values in `CONFIG V48`); source
  manifests 62ba1f926e96 (v4.4), e996a207cb41 (v4.5), 08d06e7e53cd (v4.6), 4b01f2cfa16e (v4.7.2). The hash of this
  file and of `CONFIG V48` are printed by the run, frozen in `code/v48_settings.py` and recorded in the lock.
