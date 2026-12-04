# ProjectEEG v4.7 plan, amendment 1: corrected analysis 4.7.2 (scale of ds007221, duplicated recordings)

Status: approved by the user on 2026-12-03 and frozen with code release 4.7.2. Declared deviation from
`docs/CONFIRMATORY_PLAN_V47.md` (plan hash b471eb0dbea4) under its section 11. The plan file and the v4.7 settings (hash
cb9eee5b43e5) are unchanged. The SHA-256 of this file (12 hex, line endings normalised) is recorded in the v4.7.2 settings, in
`data/v472_manifest.json`, in `results_v472/logs/v472_lock.json` and in the report. Plain text only: no LaTeX.

## 1. Why

- The locked v4.7 analysis (run 21.11.2026, code release 4.7.1; lock: plan b471eb0dbea4, settings cb9eee5b43e5,
  manifest ea63b24a9763) rejected H1 (D1 +0.05 pp [-0.35, +0.46], p 0.00526) and H2 (D2 +1.19 pp [+0.74, +1.64],
  p 1/100,001), K 3, N 87.
- A re-check of the locked results (01-03.12.2026) found two errors in the published data that the plan's data
  preparation (section 3.2: "microvolts") and rules (section 3.4) did not catch:
  - (a) **Scale.** In ds007221 the stored values of every task-graz file (XEnvGraz) and of the Hybrid files of sub-37 to
    sub-73 are about 1e6 too large (median trial SD 2.9e6 to 4.1e7 in the stored unit); the 22 Hybrid-online files
    (sub-74 to sub-84) are in microvolts (6 to 23). The BrainVision headers of both groups are identical (pybv 0.7.6,
    IEEE_FLOAT_32, every channel "0.1, µV"), so the difference is in the stored values. The v4.4 check named in section 3.4
    (`ensure_microvolt_scale`) only corrects values that are too small. The 1e6 factor of XEnvGraz was seen in the build
    check before the run and judged harmless under a constant-factor assumption; the mixed units inside XEnvHybridGraz were
    not seen. They made TSMNet's output constant in all 11 Hybrid-online subjects.
  - (b) **Duplicated recordings.** The same signal appears under two subject-session labels. XEnvHybridGraz: sub-60 ses-01
    and sub-61 ses-01 (identical files on OpenNeuro); both are in the same evaluation unit, so in 8 of 10 replicates the
    test subject's own recording was in the training set. Ma2022 (figshare version 1): 8 pairs (section 3, R3). Six have
    identical stored signals (five of them also identical labels and byte-identical MAT files); two are near-identical
    (every trial correlated above 0.999). In two pairs the labels disagree (sub-020 ses-02 and ses-03: 48 of 100 labels
    agree; sub-008 ses-05 and sub-009 ses-02: 46 of 100).
- As in the v4.4.2 precedent, the analysis is rerun with both errors corrected and reported next to the locked one.

## 2. When this was written

- After the locked v4.7.1 results and after descriptive re-analyses of them, including the effect of removing the
  duplicated sessions from the locked numbers (removing the sessions: H1 p 0.0051; removing every subject with a
  duplicated session: H1 p 0.078). The rules below were chosen knowing these numbers. They use the stored data only
  (amplitudes and signal identity), never classification results.
- Before any v4.7.2 unit is computed. This file is committed and pushed to the public repository before the v4.7.2
  analysis starts; the commit hash is recorded in the report.

## 3. Data rules (added to section 3.4; applied in this order; everything else in section 3 unchanged)

- **R1 Scale correction (ds007221).** For each subject-session of the stored 4.7.1 npz: the SD over samples of every
  trial and channel, its mean over channels, and the median of that over trials (median trial SD; the same measure is used
  in R2). If it is above 1,000, every value is multiplied by 1e-6; otherwise the file is unchanged. Ma2022 is unchanged. The 4.7.1 files (`data/v47/`) are not modified: corrected copies go to `data/v472/`, and
  the manifest records for each subject-session the factor and the median SD before and after.
  - Why rescaling and not a new download: every step between the raw file and the npz is linear (band-pass filter,
    epoching, resampling, unit factor) and no step depends on amplitude (no amplitude-based rejection). Rescaling the npz
    equals a rebuild from corrected raw values up to float32 rounding.
  - Check (fail-closed): three subject-sessions are rebuilt from the raw files with the 4.7.1 loader and the R1 factor:
    sub-01 ses-01 (task-graz), sub-37 ses-01 (Hybrid) and sub-74 ses-01 (Hybrid-online, factor 1, must come out
    unchanged). The files come from OpenNeuro ds007221 1.0.3 through its public, unsigned address (the signed links in
    the pinned listing expired on 23.11.2026); their sizes are compared with the pinned listing and logged.
    The maximum absolute difference to the `data/v472/` npz must be at most 0.001 SD (as rule 3.4.1); otherwise the build
    stops.
  - The ERD timing check (section 6, item 8) is a ratio in dB and does not depend on the scale.
- **R2 Scale gate (fail-closed).** After R1, every usable subject-session has a median trial SD between 0.1 and 500 µV,
  and within each dataset the largest of these medians is at most 50 times the smallest. Otherwise the build stops (rule
  3.4.6). Expected: XEnvGraz 7.7 to 39.9, XEnvHybridGraz 2.9 to 41.1, Ma2022 0.36 to 8.0 µV (ratios 5.2, 14.1 and 22.5).
- **R3 Duplicated recordings.** Trial-level scan at full resolution, independent of the number of trials per file. Every
  trial (channels x samples, mean removed, scaled to unit norm) is compared with every trial of every other subject-session
  from the same source: ds007221 (XEnvGraz and XEnvHybridGraz together) and Ma2022. Matches inside one subject-session are
  not counted. For each pair of subject-sessions, m = the number of trials of the shorter one that match a trial of the
  other with correlation above 0.99.
  - m = 0: nothing.
  - m at least half of the shorter session's trials: both subject-sessions become not usable ("duplicated recording"),
    for training and for evaluation. No copy is kept: which label is the original cannot be known, and in two pairs the
    labels disagree.
  - m between 1 and less than half: the build stops (an unexpected partial copy; resolved only by a declared deviation).
  - Expected from the stored data (scan of 03.12.2026): 9 pairs, 18 subject-sessions, no partial copy.
    XEnvHybridGraz: sub-060 ses-01, sub-061 ses-01. Ma2022: sub-008 ses-05 = sub-009 ses-02; sub-015 ses-02 = sub-015
    ses-04; sub-015 ses-05 = sub-017 ses-03; sub-016 ses-01 = sub-017 ses-04; sub-016 ses-02 = sub-018 ses-04; sub-016
    ses-03 = sub-018 ses-05; sub-016 ses-04 = sub-019 ses-02; sub-020 ses-02 = sub-020 ses-03.
  - The plan's existing rules apply to what remains: a subject stays if it keeps at least one usable session (rule
    3.4.4) and a dataset with at least 10 such subjects (rule 3.4.5). Expected: every subject keeps a usable session;
    N stays 87 (14, 48, 25); 230 of 248 subject-sessions remain. Exclusions by R3 do not count towards the 10% limits of
    rules 3.4.2 (files missing from the listing) and 3.4.4 (trial counts).
  - O2 (section 3.5) and the test set are recomputed on the remaining usable subject-sessions.
- **R4 Dead channels (fail-closed).** A grid channel whose SD over a session is below 1e-4 times the session's median
  channel SD stops the build. Expected: none (smallest ratio in the stored data 0.0054).
- **No trial is removed.** The plan defines no trial rejection, and v4.4 and v4.6 removed none. Five trials have values
  above 5,000 µV after R1 (0-based index in the stored order): Ma2022 sub-002 ses-01 trial 0 (in the calibration block),
  sub-002 ses-02 trial 78, sub-012 ses-04 trial 59; XEnvHybridGraz sub-039 ses-01 trial 40, sub-052 ses-01 trial 78. They
  stay; sensitivity row S2 (section 5) shows them.

## 4. Run-health diagnostics and separate folders (the completeness gate of section 4 is unchanged)

None of G1 to G3 stops the run.

- **G1 Constant output.** For every model (FBCSP, TS-LDA, EEGNet-DANN, TSMNet, the system and the comparator), arm,
  subject-session and replicate, the SD over the evaluation trials of the predicted probability of class 1 (right hand) is
  recorded. A value below 1e-6 does not stop the run. The subject-session is flagged; the primary
  analysis uses the frozen system unchanged; sensitivity row S3 (section 5) shows the result without flagged
  subject-sessions.
- **G2 ReEig clamp rate.** For TSMNet, the share of eigenvalues at or below 1e-4 x (1 + 1e-6) is recorded per fold and
  per test subject-session. It is reported, and flagged above 90%; it never stops the run.
- **G3 Separate folders.** v4.7.2 writes every output to `results_v472/` and uses new, empty cache folders for models
  and covariances (`data/cache_v472/`), so no file of 4.7.1 or of the smoke run is overwritten or read back. The report
  lists how many folds loaded weights from the new cache (for example after a restart).

## 5. Analysis (sections 4-6 unchanged except as stated)

- **Units.** All 90 units are computed again with the same system, arms, replicates and seeds. Within a session the
  partition into folds is made over the remaining subjects, so folds can differ from 4.7.1.
- **Decision.** H1 and H2 of v4.7.2 (same tests, seeds 4701 and 4702, margin -0.5 pp, alpha 0.025, fixed sequence) are the
  confirmatory decisions of v4.7, whatever they show. The locked v4.7.1 analysis is reported beside them, as for v4.4.
- **Added sensitivity rows** (descriptive, section 6 item 4; from the v4.7.2 units; the subject-sessions are removed from
  evaluation only, their training use is unchanged):
  - S1: without every subject that had a duplicated session (Ma2022 subjects 8, 9, 15-20; XEnvHybridGraz 60 and 61).
  - S2: without the subject-sessions that hold a trial above 5,000 µV (section 3).
  - S3: without the subject-sessions flagged by G1 (only if there are any).
- **Reference_Drift** (`V47_subjects.csv`, section 6, item 9): reported as computed. It is known to be distorted by the common-average
  null direction in float32 and is not interpreted.

## 6. Files and reporting

- Not changed: `data/v47/`, `data/v47_manifest.json`, `data/cache/`, and every file under `results/` (the 4.7.1 results,
  logs and lock).
- New: `data/v472/`, `data/v472_manifest.json`, `data/cache_v472/`, and `results_v472/` (lock
  `results_v472/logs/v472_lock.json`, tables, logs, report).
- The report prints this amendment as a declared deviation with its hash; the R1 factors with the median SD before and
  after; the raw check; the R3 pairs with m and the excluded subject-sessions; R2 and R4; G1 to G3; and the locked 4.7.1 and
  corrected 4.7.2 results side by side.
- Expected run time: about 14 h (4.7.1: 863 min for 90 units).
