# Leakage and unit-error study (BCI Meeting 2027): frozen plan

Frozen with code release 4.9.0 before any result of this study is computed. Approved by the user on 14.12.2026 (plan
draft 5, reviewed four times by an external model and checked against the 4.8.2 code). Settings: `code/bci27_settings.py`
(CONFIG BCI27); the plan hash and the settings hash are checked at every start (`code/bci27.py`, frozen check). The study
is descriptive: it has no confirmatory hypothesis and no significance test.

## 1. Question
How much do the integrity errors found in open motor-imagery (MI) datasets change zero-shot cross-subject decoding?
- Axis L (leakage): a copy of the test subject's recording sits in the training data.
- Axis U (units): part of the data is stored in another amplitude unit.
- Real errors: the errors as they occur in three open datasets, kept against removed or corrected.

## 2. Separation from the ProjectEEG calibration studies
No calibration arm (no fine-tuning with target labels, no online alignment, no carry-over). Offline zero-shot only, clean
against corrupted. No v4.4-v4.8 result is recomputed or reported. Outputs in `results_bci2027/`, caches in
`data/cache_bci2027/`; `results_v48/` and `data/cache_v48/` are never read or written by this study.

## 3. Data
- Injection pool: session 1 of Dreyer2023, Lee2019_MI, Stieger2021 and Forenzo2023, the session-1 checkpoints of the
  v4.8 inventory (SHA-256 in CONFIG BCI27), without the subjects excluded by v4.8 (Dreyer2023 13 and 14 by R3 and 41 by
  R5; Forenzo2023 10 by R2; Stieger2021 33 by R6). Subjects: Dreyer2023 84, Lee2019_MI 54, Stieger2021 59, Forenzo2023 24;
  K 4, N 221. Any other count stops the run.
- Real errors: XEnvHybridGraz sessions ses-01 and ses-02 from the 4.7.1 files (manifest `v47_manifest.json`, hash
  ea63b24a9763; 48 subjects in each session), Dreyer2023 session 1 with subjects 13 and 14 (only 41 excluded; 86
  subjects), Liu2024 session 1 (all 50 subjects; 14 channels of which 8 on the 21-channel grid, 40 trials, 2.0 s).
- Every array is passed through `data_io.ensure_microvolt_scale` after loading (as the frozen pipeline does) and then
  CAR-referenced. Every injection comes after this step and before any model scaler.
- XEnvHybridGraz "R1-corrected" = the v4.7.2 rule R1 applied in memory to each 4.7.1 subject-session
  (`build472.r1_factor`, `build472.rescale`: factor 1e-6 when the median trial SD exceeds 1000). "Raw" = the 4.7.1 file
  as stored.
- Yang2025 is not used.

## 4. Models and test-time normalisation (4.8.2 code, unchanged)
- FBCSP and TS-LDA: `evaluation.fit_classical_model` with its frozen nested tuning; EA on: training subjects aligned by
  their own full-subject EA (as the frozen pipeline); EA off: `use_ea=False`.
- Multi-scale EEGNet without DANN: `evaluation.fit_deep_model(use_dann=False, tune=False)` (the frozen
  `TorchClassifierWrapper`; prototype loss and the LDA head fusion stay on). The adaptation settings that tune=True would
  choose are not used by a zero-shot prediction. EA on: dual-stream full-subject EA of each training subject; EA off: the
  identity.
- TSMNet: `partb.fit_tsmnet` on CAR trials (natural configuration, no input EA). "EA on" (axis U only): every subject's
  trials multiplied by its full-subject broadband EA matrix before TSMNet.
- Zero-shot prediction of a test subject: no label of the test subject is used. Its EA matrix (models with EA) and its
  TSMNet domain statistics are computed from all trials of its session; FBCSP/TS-LDA features go through the frozen
  `evaluation.classical_target_features` with all trials; EEGNet as `evaluation.deep_subject_probas` before its
  fine-tuning step; TSMNet as `partb.tsm_fixed_tune` without a labelled set. Each test subject is normalised on its own
  (TS-LDA's tangent-space norm scaling uses the batch it receives, so test subjects are never passed together).
- The covariance cache (`evaluation.prepare_global_covariance_cache`) is computed once per dataset on the clean data. An
  injected training set reuses it: a copied trial has the band covariances of its source trial; a factor c multiplies
  them by c^2 (filtering and covariance are linear and quadratic in the signal). The EA, multi-band and log-Euclidean
  part is then recomputed exactly as the frozen function does (`bci27.derive_cache`, test `tests/test_bci27.py`).
- Model weights are cached in `data/cache_bci2027/models` (the frozen weight cache), so a unit stopped half way reuses
  the networks it had finished.

## 5. Axis L (leakage)
- Leave-one-subject-out (LOSO) in each of the 221 subjects: target = test subject; training = the other subjects of its
  dataset. A copy of the target's trials is ADDED to the training data as a new subject (id 900000 + target id).
- Conditions:
  - C0 clean;
  - C1 full copy of the target's session, same labels;
  - C3 partial copy: from each class the first k = floor(0.25 n / 2) trials of the target in recording order (2k
    trials), same labels; outputs on the whole session (primary) and, as a diagnostic, on the copied 2k trials and on the
    other n - 2k trials;
  - C2 full copy whose labels agree in about 50%: in each class floor(n_class / 2) trials, drawn with
    RandomState(seed_c2 + target position), get the other label. C2 runs after every other unit; `--bci27-skip-c2` ends
    the run without it (recorded in the report). Expected: no inflation.
- Seeds (replicate design (a), user decision 14.12.2026): every model is trained with seed
  seed_l + 1000 x dataset position + target position (positions in the order of section 3 and in sorted subject order),
  the same in C0, C1, C2 and C3. The networks are trained with two more seeds (+100000 and +200000) in 20 fixed targets,
  5 per dataset: the subjects at positions round(linspace(0, n - 1, 5)) of the sorted list. The main summary uses seed 1
  only; the 20 targets x 3 seeds give the seed-stability row (SD over the seeds of the C1 - C0 effect).
- Each model in its natural configuration (FBCSP, TS-LDA, EEGNet with EA; TSMNet without). No EA on/off doubling.

## 6. Axis U (units)
- Subject-wise 5-fold cross-validation of each dataset (`evaluation.fold_partition`), 3 replicates: partition seed
  seed_u_part + replicate, training seed seed_u_train + 100 x replicate + fold (replicate and fold counted from 0).
- Conditions, each with EA on and EA off (TSMNet: section 4), each against the clean C0 of the same EA setting, fold
  and replicate:
  - U1: one training subject x1e6, drawn from the sorted training subjects with RandomState(seed_u1 + 100 x replicate +
    fold); its test subjects measure the spill-over to clean subjects;
  - U2: every training subject x1e6, test subjects x1 (the configuration found in XEnvHybridGraz);
  - U3: the whole dataset x1e3 (the factor observed in the stored Yang2025 data), FBCSP and TS-LDA only: for the
    networks a factor shared by training and test cancels in the channel scaler, and with EA also in EA;
  - Reverse: training x1, test subjects x1e-6, FBCSP and TS-LDA only (after the channel scaler it equals U2 for the
    networks).

## 7. Real errors (zero-shot; natural configuration)
- Leakage sets: XEnvHybridGraz ses-01 (R1-corrected; pair 60/61), Dreyer2023 session 1 (13/14: 40 of 240 trials
  shared, labels agree in 20 of 40), Liu2024 session 1 (pairs 4/5, 11/15, 47/49; reported in its own row).
  (i) LOSO paired effect on the copied subjects themselves: BAcc with the partner in training minus BAcc with the
  partner removed (10 targets). (ii) 5-fold CV x 3 replicates of the dataset with the pairs kept against the dataset with
  both members of every pair removed: shift of the dataset mean (it mixes leakage with which subjects enter the mean;
  descriptive).
- Unit set: XEnvHybridGraz ses-02 (48 subjects; 37 stored x1e6, sub-37..73; 11 in microvolts, sub-74..84), raw against
  R1-corrected, 5-fold CV x 3 replicates on the same partitions; reported for all 48 and for the two groups.
- Seeds as axis U with their own bases (seed_r_part, seed_r_train; LOSO: seed_r_loso + target id).

## 8. Outcomes and summaries
- Per test subject and condition: balanced accuracy (BAcc) of the zero-shot prediction, Brier score, P1_SD (SD over the
  trials of the class-1 probability), constant output G1b = P1_SD < 1e-3, and for TSMNet the clamped-eigenvalue share G2
  (`unit472.clamp_share`; flag above 0.9).
- Direct effect (pp): BAcc(condition) - BAcc(matching C0) of the same subject (L: the target; U2, U3, reverse: every test
  subject). Spill-over: U1 effect on the test subjects of the fold.
- Per model, condition (and EA setting): per dataset mean and SD over subjects (axis U: the subject's mean over the 3
  replicates first); overall mean of the dataset means with equal weights and its conditional normal 95% CI
  (`stats.weighted_dataset_mean`, datasets fixed, as v4.8); HKSJ random-effects mean and CI (df K - 1;
  `analysis46.re_meta`) beside it, descriptive.
- Realistic effect: direct effect x observed share of affected subject-sessions: leakage XEnvHybridGraz ses-01 2/48,
  Dreyer2023 2/87, Liu2024 6/50; units XEnvHybridGraz 11/48. C1 x share is an upper bound for a full copy; for a partial
  copy C3 x share and the real-errors row are the estimate.
- Collapse share: share of test subjects with G1b; TSMNet share with G2 above 0.9.

## 9. Fallback rule
The abstract reports the audit only if BOTH (a) |overall mean of the dataset means of the C1 effect| < 1 pp in every
model AND (b) in U1 and U2 (EA on and off) no model loses more than 1 pp (overall mean) and no collapse occurs. Collapse =
in U1 or U2, in any model and EA setting, the G1b share of the test subjects, or for TSMNet the G2 share, exceeds its
matching C0 share by at least 2 percentage points. If one axis passes, the abstract reports the other axis and states
that this one was small. The rule is computed by the code (`analysis_bci27.fallback`).

## 10. Run, resume and checks
- `python code/main.py --bci27-import FOLDER [--bci27-import FOLDER ...]` copies the five session-1 checkpoints, the v4.7
  manifest and the XEnvHybridGraz files of ses-01 and ses-02 (48 subject-sessions each in the manifest), each checked
  against its SHA-256; the source folders are only read.
- `python code/main.py --bci27 --smoke`: every code path on the imported data with 8 subjects per dataset and one
  training epoch (results_smoke/bci27/; numbers are not results).
- `python code/main.py --bci27`: frozen check (every v4.8 row plus this plan, CONFIG BCI27 and the release-4.8.2 modules
  it calls); inputs (SHA-256); git gate (this plan and the code committed and pushed; `--bci27-skip-git-check` runs
  anyway and the report says "not verified"); lock (`results_bci2027/logs/bci27_lock.json`: plan, settings, inputs,
  frozen rows and every unit key; a different lock stops the run); units in the order real errors, axis U, axis L
  seed 1, axis L seeds 2-3, C2; completeness gate (every unit, every row finite, subject counts of section 3); summaries;
  report.
- Resume: every unit is written to disk when it is done and reloaded on restart (`stages.run_unit`); a unit stopped half
  way is recomputed, reusing the networks already in the weight cache. Same command after a shutdown.
- Expected run time on the user's PC (timing probe 14.12.2026, projection): about 95-100 h without C2, about 115-120 h
  with C2 (not measured).

## 11. Deviations
Any change after freezing is a declared deviation, recorded in the CHANGELOG and the report with both values where a
number changes.
