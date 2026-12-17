# Changelog

## v4.9.3 (2026-12-16: fixes from the review of 4.9.2, before its run)

An external review of release 4.9.2 (2026-12-16; each item checked by running the code on the synthetic project of the
tests) found three medium (M1-M3) and four lower items (D1-D4). Nothing in `bci27.py`, the plan (c77712e92720), CONFIG
BCI27 (8b6e1aadb433) or the 45 frozen rows changes, so every unit key and every lock field is the same as in 4.9.0-4.9.2.
No unit of the study had been computed (4.9.2 was not run).

- **M1, a stop in a locked results folder (`main.py run_bci27`, `analysis_bci27.write_stop_report`):** once
  `results_bci2027/logs/bci27_lock.json` exists, a stop before every gate has passed (frozen files, inputs, lock) changes
  no file of the folder: the provenance of the call is held in a temporary folder until the lock check has passed, the
  git state is recorded in `logs/bci27_git.json` only after it, and the stop writes `reports/BCI27_STOP_REPORT.md` only
  (no `BCI27_REPORT.md`, provenance, config, requirements, run or git record, timings, tables or results zip). Before, a
  stop rewrote `BCI27_REPORT.md` as a stop report and `logs/provenance.json`, `config_used.json` and
  `requirements_used.txt` with the stopped call. `--report-only` in a locked folder writes its provenance to
  `logs/provenance_report_only.json` and keeps the run's `provenance.json`. The git gate does not stop in a locked folder
  (plan 10; unchanged), and a new or unlocked folder behaves as before.
- **M2, git line (`run_bci27.git_text`, `live_git_text`, `main.py`):** the line names the later runs of the folder that
  were not committed and pushed (with the reason of the last one) or ran at another HEAD; when every later run was at the
  same clean HEAD it says so. Before, a resumed run on uncommitted code was shown as "committed and pushed".
  `--report-only` shows the recorded state ("as recorded by the run") and, on its own line ("git now"), the state at that
  moment from read-only git queries; it does not write `logs/bci27_git.json`.
- **D1, completeness gate (`run_bci27.completeness`):** three new checks: the exact number of rows per axis x set x
  condition x EA setting x model (x seed on axis L) as the unit list plans it, so a row outside the plan (for example a C2
  row in a run without C2, an unknown set or EA setting) fails; the total number of rows; every `BAcc_Copied` and
  `BAcc_Rest` of axis L finite (a NaN was dropped silently from the C3 parts before).
- **D2, Python 3.11 check (`tests/test_py311_syntax.py`):** also scans `tools/` and `docs/` (126 files, was 122), and
  fails if a scanned folder has no .py file.
- **D3, zero-shot tests (`tests/test_bci27.py`):** the label test runs with EA on and off for the four models; a new
  isolation test puts two test subjects A and B in one fold and checks that B scaled by 1e6 with permuted labels leaves
  A's probabilities bit-identical (EA on and off, four models) and that `predict()` is called with one subject at a time.
  `predict()` normalises the trials it is given together (EA, the TS-LDA alignment and TSMNet's test-time statistics),
  so two subjects in one call would mix; `evaluate()` never makes such a call. In the test file EEGNet and TSMNet are the
  stand-in networks; the same check with the real networks was run when the release was built (bit-identical, no
  multi-subject call).
- **Scenarios not tested before (`tests/test_bci27.py`):** S1 `--report-only --bci27-skip-c2` after a run that computed
  C2 (fails if the flag overrides the run record); S2 a C2 run interrupted after it started, then `--report-only` (fails if
  it passes with a summary without C2, keeps a stale summary, or `--bci27 --bci27-skip-c2` does not restore the summary);
  S3 a missing TSMNet clamp share in the real-errors collapse table (fails if it counts as "no collapse"). 4.9.2 already
  handled all three; they are now tested.
- **Unchanged:** every frozen file and frozen check (core code 082256fdf884, config 6327a92b59e8; 45 BCI27 rows), the plan
  and CONFIG BCI27 hashes, `bci27.py` (byte-identical) and every other file under `code/` except `main.py` (only
  `run_bci27`), `run_bci27.py`, `analysis_bci27.py` and `release.py`. `run_bci27.lock_content(...)["unit_keys"]`: the 672
  keys (451 without C2) are identical to 4.9.2 (0 differ; hash of the key list 76499ac7778806bc), and so is every other
  lock field. Changed files: `main.py`, `run_bci27.py`, `analysis_bci27.py`, `release.py`, `README.md`, this changelog,
  `tests/README.txt`, `test_bci27.py`, `test_py311_syntax.py`, `test_release_442/443.py`, `test_v48_run.py`,
  `run_synthetic_v472.py` (the last four only accept 4.9.3).
- **Tests:** `test_bci27.py` has 110 checks; 18 of them fail on 4.9.2 (M1, M2, D1) and all pass on 4.9.3 (S1-S3 and D3
  pass on both: they test behaviour that was right but untested). Each new check was also run against a copy of 4.9.3
  with one defect put back (10 defects, for example the git record written before the lock check, the provenance
  written before the gates, a results zip or a normal report on a stop, `--report-only` writing the git record,
  `evaluate()` predicting all test subjects in one call, no composition check, no finite check, a temporary folder
  left behind): each made at least one check fail. Run in the sandbox from a fresh unpack of the zip with Python 3.13.18
  and the locked analysis versions (numpy 2.3.5, pandas 2.3.3, scipy 1.16.3, scikit-learn 1.7.2, torch 2.14.0+cpu,
  mne 1.12.1; stand-in networks where the tests use them): every test file and synthetic run; `test_bci27.py` and
  `run_synthetic_bci27.py` also with numpy 2.5.3, pandas 3.0.5, torch 2.15.0+cpu; `test_py311_syntax.py` with Python
  3.11.18 and 3.13.18. Not on Windows.
- **Not changed:** M3 concerns a copy of a live folder outside the release (the release zip holds no `__pycache__`, results
  or data); D4 and B1-B4 needed no code change; the old `C:\Users` paths in `reference/` (v4.1-v4.4.0 records), in two
  lines of this changelog and in `test_release_443.py` (accepted 30.11.2026, already public). The README's v4.8 lines and
  release table still wait for the user's wording.
## v4.9.2 (2026-12-16: fixes of the BCI 2027 report layer, before its run)

An external review of release 4.9.1 (2026-12-16; each item checked by running the code on the synthetic
project of the tests) found that the report and summary layer did not do everything plan sections 7-10 say: M1, M2
(medium), L1-L3 (low). Nothing in `bci27.py`, the plan (c77712e92720), CONFIG BCI27 (8b6e1aadb433) or the 45 frozen
rows changes, so every unit key and every lock field is the same as in 4.9.0 and 4.9.1. No unit of the study had been
computed (4.9.1 was not run).

- **M1, git line of `--report-only` (`main.py`, `run_bci27.git_text`, `load_git_record`):** the report-only run now
  reports the git state the run recorded in `logs/bci27_git.json` (HEAD and "committed and pushed", or "NOT verified
  (--bci27-skip-git-check)" with the reason) instead of a fixed text; the run and the report-only run use the same text.
- **L1, C2 setting of `--report-only` (`main.py`, `run_bci27.write_run_record`, `load_run_record`):** every unit run
  writes `logs/bci27_run.json` (whether it computed C2); `--report-only` checks completeness against that record, and
  uses its own `--bci27-skip-c2` only when there is no record (a different flag is reported and ignored). Before, a
  report-only run without the flag after a run without C2 stopped with exit 2 and overwrote the report as incomplete.
- **L1, stale summaries (`analysis_bci27.remove_stale_tables`):** when the completeness gate fails, the summary tables
  of an earlier complete state (BCI27_summary, BCI27_fallback and the other summary tables) are deleted and the report
  names them; the rows table is kept. To get the summary without C2 after an incomplete C2 block: `--bci27
  --bci27-skip-c2` (every other unit is reloaded).
- **M2, realistic units rows (`analysis_bci27.realistic`):** the real unit set runs only in each model's natural
  configuration (plan 4, 5, 7: FBCSP, TS-LDA, EEGNet with EA, TSMNet without), so its shift (`Real_CV_Shift_pp`) now
  stands only in the row of that EA setting, with the new column `Real_EA`; the other row leaves it empty. Before, the
  same shift stood beside the U2 value of both EA settings.
- **L2, collapse shares of the real errors (`analysis_bci27.real_collapse`, table `BCI27_real_collapse`, report
  section E):** per set x model (and, for XEnvHybridGraz ses-02, per group x1e6 / microvolt) the share of test-subject
  rows with G1b and, for TSMNet, G2 in each state, and the difference in pp (in - out, kept - removed, raw -
  corrected). Before, `collapse()` reported axes L and U only, although the real unit set is where the v4.7 TSMNet
  collapse was found.
- **L3a, thresholds (`analysis_bci27.fallback`):** every comparison of the fallback rule uses the value rounded to
  1e-9 pp (as v4.6-v4.8 round subject values): a C1 mean of exactly 1 pp is not "< 1 pp", a loss of exactly 1 pp is
  not "more than 1 pp", a collapse difference of exactly 2 pp is "at least 2 pp", also when floating-point error puts
  the value just across (for example 100 x (0.03 - 0.01) = 1.9999999999999998).
- **L3b, missing values (`analysis_bci27.collapse`):** a share is NaN when any row of its group has no finite P1_SD
  (or, for TSMNet, clamp share), so the fallback rule says "not decided" instead of counting it as "no collapse". The
  full run's completeness gate already refused such rows; this closes the path through `collapse()` alone.
- **L3c, banner:** the unit line says "1 worker (the units train networks; --workers is not used)".
- **Report note (section D):** with EA on, a factor applied to all trials of a subject cancels in that subject's own
  alignment, so U1/U2 with EA on are about zero by construction (checked with the real networks on synthetic data:
  mean 0.000 pp for every model, one TS-LDA subject 2.5 pp); the EA-off rows carry the unit-error effect.
- **Robustness:** `realistic()` no longer fails when there are no axis L summary rows (not reachable in a complete run).
- **Unchanged:** every frozen file and frozen check (core code 082256fdf884, config 6327a92b59e8; 45 BCI27 rows); the
  unit-key inputs of this and every earlier study; the units, the lock, the completeness gate and the fallback rule's
  definition. On the same complete synthetic rows, every table of 4.9.1 (effects, summary, collapse, seed stability,
  C3 parts, real LOSO, real CV, realistic, fallback) is identical in 4.9.2 except the intended Real_EA column and the
  empty off-natural shift. A report-layer edit after a run keeps the lock and every unit (checked: report-only and a
  resume after editing these files, 143 of 143 units reloaded). Changed files: `main.py`, `run_bci27.py`,
  `analysis_bci27.py`, `release.py`, `README.md`, this changelog, `tests/README.txt`, `test_bci27.py`,
  `run_synthetic_bci27.py`, `test_release_442/443.py`, `test_v48_run.py`, `run_synthetic_v472.py`.
- **Tests:** `test_bci27.py` gets `test_report_layer_492` (M2, L3a, L3b, L2, L1, M1; it fails in 8 places on 4.9.1 and
  passes on 4.9.2); `run_synthetic_bci27.py` checks report-only after a run without C2 (C2 setting and git state from
  the records), the real-errors collapse table, the natural-EA shift and the deletion of stale summary tables (it stops
  at the first new check on 4.9.1). Run in the sandbox with Python 3.13.18 in two environments: the locked analysis
  versions (numpy 2.3.5, pandas 2.3.3, scipy 1.16.3, scikit-learn 1.7.2, torch 2.14.0+cpu, mne 1.12.1) and a newer set
  (numpy 2.5.3, pandas 3.0.5, torch 2.15.0+cpu); not on Windows.
- **Not changed:** the README's v4.8 lines ("in progress") and release table, which wait for the user's wording.

## v4.9.1 (2026-12-15: fixes of the BCI 2027 run checks and summaries, before its run)

An external review of release 4.9.0 (2026-12-15; every item checked against the code) found that the run and summary
layer did not do everything plan sections 8-10 say. Nothing in `bci27.py`, the plan (c77712e92720), CONFIG BCI27
(8b6e1aadb433) or the 45 frozen rows changes, so every unit key and every lock field is the same as in 4.9.0: a
results folder or lock of 4.9.0 is accepted by 4.9.1. No unit of the study had been computed.

- **Completeness gate fails closed (plan 10):** `main.py --bci27` now stops with exit code 2 and computes no summary and
  no fallback decision when the gate does not pass (before: the summaries and the decision were written with exit code
  1). The smoke test still continues, as in v4.8.
- **Completeness gate complete (`run_bci27.completeness`):** real errors (i) every target x in/out x model once; real
  errors (ii) per set, state, replicate and model every subject of the state once, the same subjects in every replicate
  and model, removed = kept without the pair members, corrected = raw; axis L seeds 2-3 every seed target x condition x
  network once; axis L seed 1 checked by count (a duplicated row fails); no duplicated row overall; every P1_SD finite
  and every TSMNet clamp share finite (a NaN no longer counts as "no collapse").
- **Fallback rule (plan 9, `analysis_bci27.fallback`):** decided only on complete summaries (axis L C1 one row per model,
  axis U U1/U2 16 rows, every mean finite and over all four datasets, every collapse difference finite); otherwise
  "not decided (incomplete summaries: ...)". "No model loses more than 1 pp" is now Mean_pp >= -1 (a loss of exactly
  1.00 pp was counted as a loss).
- **Realistic effects (plan 8, `analysis_bci27.realistic`):** the units row now gives the direct effect of axis U (U2,
  per EA setting) and U2 x 11/48, beside the real-errors shift.
- **`run_bci27.pool_subjects`** reads the subject ids from the labels of the imported checkpoint (SHA-256 checked)
  without the EEG array, so the lock check and `--report-only` no longer load and filter the four datasets first; same
  subjects as `bci27.pool_data` (smoke limit, then exclusions; checked in the end-to-end test).
- **Git gate:** `run_bci27` has its own copies of the read-only helpers `_git` and `_porcelain_path` (identical to
  run48 of 4.8.2) instead of calling the unfrozen `run48.py`.
- **Banner:** `--bci27` prints the plan hash of the study (it printed the v4.2 plan hash; the line below it was right).
- **Tests:** `test_bci27.py` gets `test_fallback_edges` (exactly -1 pp, 15 of 16 axis U rows missing, a non-finite mean,
  fewer datasets, a missing collapse row, collapse +2 pp, realistic units row; it fails in 6 places on 4.9.0 and passes
  on 4.9.1); `run_synthetic_bci27.py` checks pool_subjects against pool_data, seven broken variants of a complete rows
  table refused by the completeness gate, and that incomplete results stop with exit 2 and no summary.
  `test_release_442/443`, `test_v48_run.py` and `run_synthetic_v472.py` accept 4.9.1.
- **Not changed (review items):** the Windows profile paths in old CHANGELOG entries, `tests/test_release_443.py` and
  `reference/*/provenance.json` (known and accepted on 2026-11-30, in the public history since 2026-12-02; D482-3).
- **Unchanged:** every frozen file and frozen check (core code 082256fdf884, config 6327a92b59e8; 45 BCI27 rows); unit-key
  inputs of this and every earlier study. Changed files: `main.py`, `run_bci27.py`, `analysis_bci27.py`, `release.py`,
  `README.md`, this changelog, `test_bci27.py`, `run_synthetic_bci27.py`, `test_release_442/443.py`, `test_v48_run.py`,
  `run_synthetic_v472.py`.

## v4.9.0 (2026-12-14: the leakage and unit-error study for the BCI Meeting 2027, plan frozen, and its code)

A separate descriptive study, independent of the calibration studies: how much a copy of the test subject's recording in
the training data (axis L) and data stored in another amplitude unit (axis U) change zero-shot cross-subject decoding,
injected into four clean datasets, plus the real errors of XEnvHybridGraz, Dreyer2023 and Liu2024 kept against removed
or corrected. The plan was approved by the user on 2026-12-14 (draft 5, after four external reviews) and is frozen with
this release before any result of the study. No earlier plan, frozen file, locked result or unit key changes.

- **Plan** `docs/LEAKAGE_PLAN_BCI27.md` (hash c77712e92720) with `CONFIG BCI27` in `code/bci27_settings.py` (hash 8b6e1aadb433).
  Frozen check: 45 rows = the 42 v4.8 rows + the plan + CONFIG BCI27 + `build48.py` as released in 4.8.2.
- **Import** (`main.py --bci27-import FOLDER`, repeatable; `run_bci27.import_inputs`): the five session-1 checkpoints
  (SHA-256 of the v4.8 import record), `v47_manifest.json` (hash ea63b24a9763) and the XEnvHybridGraz 4.7.1 files of
  ses-01 and ses-02 (48 each),
  each checked against its SHA-256 before it is placed; the record `data/bci27/bci27_import.json` is written only when
  complete; the source folders are only read.
- **Computation** (`code/bci27.py`): loaders (SHA-256 checked; v4.8 exclusions; XEnvHybridGraz R1 in memory with
  `build472.r1_factor`/`rescale`); `derive_cache` (the band covariances of the clean data reused for copies and times
  c^2 for factors, then the EA / multi-band / log-Euclidean part line for line as
  `evaluation.prepare_global_covariance_cache`); training with the frozen functions (`fit_classical_model`,
  `fit_deep_model(use_dann=False, tune=False)`, `partb.fit_tsmnet`); zero-shot prediction of each test subject on its own
  with all its trials and no label; the units of axis L (221 LOSO targets x C0/C1/C3, 20 targets with two more network
  seeds, C2 last), axis U (4 datasets x 3 replicates x 5 folds; C0/U1/U2 for every model, U3 and reverse for FBCSP and
  TS-LDA; EA on and off) and real errors (10 LOSO targets; 5-fold x 3 replicates in two states): 672 units, 451 without
  C2.
- **Run** (`code/run_bci27.py`, `main.py --bci27 [--smoke] [--report-only] [--bci27-skip-c2] [--bci27-skip-git-check]`):
  frozen check, inputs, git gate (plan and code committed and pushed; read-only git), lock
  `results_bci2027/logs/bci27_lock.json` (plan, settings, inputs, frozen rows, every unit key), units in the order of plan
  10 with resume (`stages.run_unit`; the network weight cache reuses finished networks of an interrupted unit),
  completeness gate. Outputs in `results_bci2027/`, caches in `data/cache_bci2027/`; results_v48/ and data/cache_v48/
  are not touched.
- **Summaries and report** (`code/analysis_bci27.py`): paired effects against C0, equal-weight mean of the dataset means
  with its conditional 95% CI (`stats.weighted_dataset_mean`) and HKSJ (`analysis46.re_meta`), collapse shares (G1b,
  G2) against C0, seed stability, C3 parts, real errors, realistic effects, the fallback rule of plan 9;
  `results_bci2027/reports/BCI27_REPORT.md`.
- **Tests** (stand-in networks `tests/fake_dann`/`fake_partb` and the stand-in MNE filter `tests/fake_mne47`; the smoke
  part of the end-to-end test ran with real torch 2.15.0 in the sandbox, not on Windows): `tests/test_bci27.py` (frozen
  values; derive_cache identical to the frozen function for clean data and copies, within float32 rounding for factors;
  conditions, seeds, unit list; test labels do not change predictions; summaries and fallback);
  `tests/run_synthetic_bci27.py` (import fail-closed and read-only, git gate, full run, resume, C2 added later, lock,
  report-only, smoke). `tests/test_frozen.py` gets `test_frozen_bci27`, and its v4.8 rule "no earlier module imports a
  v4.8 module" now exempts the four 4.9.0 modules (they import `build48`/`run48` helpers; the rule concerns the modules
  before v4.8); the same exemption is added to the matching rules of `test_v472_analysis.py` (build472) and
  `test_v48_run.py` (build48, run48). `test_release_442/443`, `test_v48_run.py` and `run_synthetic_v472.py` accept 4.9.0.
  At release: 32 of 32 test files pass from a fresh unpack of the zip (Python 3.13.18; real torch 2.15.0 and MNE 1.12.1
  in the sandbox, not Windows); `test_py311_syntax` passes with Python 3.11.18 and 3.13.18.
- **Unchanged:** every frozen file and frozen check (core code 082256fdf884, config 6327a92b59e8; v4.8: 42 rows); unit-key
  inputs of every earlier study. Changed files: `main.py` (four options, two run functions, docstring), `release.py`,
  `README.md`, this changelog, `tests/README.txt`, the six tests named above. New: the plan, the four modules, two tests.

## v4.8.2 (2026-12-12: the v4.8 code brought in line with the frozen plan, before the run)

An external review of release 4.8.1 (2026-12-12; every item checked against the code) found places where the code or
the report did not do what the frozen plan says. None of them touches a unit, Stage R, the plan, CONFIG V48 or a frozen
file; no v4.8 unit had been computed. The plan hash 3a6e6665bafa, the CONFIG V48 hash 2ee95f23738d and every unit key
(v4.8 included) are unchanged, so a results folder of 4.8.1 is accepted by the lock of 4.8.2.

- **Datasets reported apart (plan 3.2 rule 2, 3.3):** Batista2022 and Alawieh2025 were computed but appeared only pooled
  in sensitivity row S5. They now have their own rows: `V48_summary` (Question Q1, Scope "reported apart"; K = 2, so
  the conditional statistic and the DerSimonian-Laird estimate only), `V48_dataset_values`, `V48_arm_means` and
  `V48_system_vs_comparator` ("Q1 reported apart"), and the report (sections C, E, G, H). They stay out of every main
  mean.
- **Sensitivity rows:** S5 (apart datasets added) only for Q1 and S7 (without Ma2022) only where Ma2022 is in the set;
  for Q3 both rows equalled the main row under a misleading name.
- **Reference_Drift / Session_Shift (plan 7, last line):** the frozen v4.6 and v4.7.2 unit code that Stage R reproduces
  computes them inside the units, so "not computed" was not exact. They are dropped from `V48_subjects.csv`
  (`run48.normalise`; the per-unit files keep them) and the report says so; they enter no analysis.
- **Git gate (plan 9: "the plan and the code"):** `run48.git_state` now also stops on an uncommitted or new file under
  `code/` or `docs/` (tests/ and README.md recorded only); the report lists the uncommitted files. Paths read robustly
  from `git status --porcelain`.
- **Report:** section H prints every arm of the four members, the system and the comparator, balanced accuracy in %
  with 2 decimals and Brier with 4 (before: the system only, both as fractions with 2 decimals); `--report-only` reads
  Stage V and Stage R back from `V_verification.csv` and `V48_stage_r.csv`; the run banner names the v4.8 plan hash
  (it named the v4.2 plan); `V48_vs_locked` gives the v4.8 N of the development rows.
- **Preflight R3 in rule order (plan 3.2):** R3 acts only between subject-sessions that rules 1 and 3 (R2 range) left
  in; a pair with an earlier-excluded partner is listed in `V48_preflight_pairs` with `Acted_On` False. On the 4.8.0
  inventory no such pair exists (the within-dataset pairs are Dreyer2023 13/14, both kept by rules 1-3, and three
  Liu2024 pairs, all excluded by rule 1), so the expected lists of CONFIG V48 are unchanged.
- **Not changed:** the personal paths in old CHANGELOG entries (accepted on 2026-11-30; they are in the public history);
  the 4.8.0 inventory tables in `results_v48/`, which go into the results zip as the plan's input.
- **Tests (review stubs for torch; no MNE, no network):** `tests/test_frozen.py` gets `test_frozen_v48` (42 rows, plan
  and CONFIG V48 hashes, no earlier module imports a v4.8 module); `tests/test_v48_run.py` gets the git gate on a
  temporary repository and R3 in rule order, and accepts release 4.8.2 (CONFIG V48 keeps version 4.8.1);
  `tests/run_synthetic_v48.py` checks the apart rows, S5/S7, the subjects table, section H, the banner and report-only;
  `test_release_442/443` and `run_synthetic_v472.py` accept 4.8.2.
- **Unchanged:** every frozen file and frozen check (core code 082256fdf884, config 6327a92b59e8; v4.8: 42 rows);
  unit-key inputs of v4.5 Part A, Part B, v4.6, v4.7, v4.7.2 and v4.8 identical to 4.8.1. Changed files: `analysis48.py`,
  `report48.py`, `run48.py`, `preflight48.py`, `main.py` (banner, git stop message, report-only), `release.py`,
  `README.md`, this changelog, `tests/README.txt`, `test_frozen.py`, `test_v48_run.py`, `run_synthetic_v48.py`,
  `test_release_442.py`, `test_release_443.py`, `run_synthetic_v472.py`.

## v4.8.1 (2026-12-12: the v4.8 descriptive plan, frozen, and its code)

The plan of the descriptive v4.8 analysis was written from a blank page after the 4.8.0 inventory and approved by the
user on 2026-12-11. It is frozen with this release, before any v4.8 unit is computed, and is committed and pushed before
the run. v4.8 tests no hypothesis: every dataset in it was used before (plan section 0). No earlier plan, frozen file,
locked result or unit key changes.

- **Plan** `docs/DESCRIPTIVE_PLAN_V48.md` (hash 3a6e6665bafa) with `CONFIG V48` in `code/v48_settings.py` (hash
  2ee95f23738d; the inventory settings hash e22f0b2a3306 is unchanged). Frozen check of v4.8: 42 rows = the 34 rows of
  v4.7.2 + the plan + CONFIG V48 + the six modules of earlier releases that v4.8 calls, as released (`unit472.py`,
  `build472.py`, `session2.py`, `build46.py`, `analysis46.py`, `inventory48.py`). CONFIG V48 also lists the expected
  preflight results (subject and dataset exclusions, R6 flags, spike trials, N per dataset-session, the 18 v4.7.2
  subject-sessions not usable by amendment 1 R3) and the SHA-256 of the 4.8.0 files table and of the three locked tables
  (`V46_arms.csv`, `V472_arms.csv`, `V45B_arms.csv`).
- **Import (`code/build48.py`, `main.py --v48-import FOLDER`, repeatable).** Copies the files listed by the 4.8.0
  inventory (`results_v48/tables/V48I_files.csv`, itself checked against its SHA-256) and the three locked tables into
  `data/v48/` and `data/`, each checked against its SHA-256 before it is placed; nothing is written into the source
  folders and nothing is placed on a difference. A file the inventory found in several folders is imported once.
- **Preflight (`code/preflight48.py`).** The rules of plan section 3.2 on the stored data, in order; the subject and
  dataset decisions, the calibration block length, the runs test, the pair scan and the spike list are compared with
  the expected lists of CONFIG V48 and the run stops on a difference. A session-2 subject without a usable session 1 is
  not usable. Stage V (the label check) follows.
- **Units (`code/unit48.py`, `code/run48.py`).** `two_session_unit` is `unit46.v46_unit` plus P1_SD (G1) and the TSMNet
  clamp share (G2); `cold_unit` is the unit472 loop on session 1; the v4.7 data use `unit472.v472_unit`. 72 units (plan
  section 9). Stage R first computes Pan2025 replicate 1 and XEnvGraz ses-01 replicate 1 and compares them row by row
  with the locked tables (1e-9); after all units the full comparison runs; a mismatch stops the run. The v4.5 Part B
  comparison is reported only.
- **Analysis and report (`code/analysis48.py`, `code/report48.py`).** Completeness gate, D1/D2/D3 and D1b/D2b with the
  small-K rule, groups, sensitivity rows S1-S7, the v4.8 estimates beside the locked summaries, subject flow with the
  decision reason and the block length; `results_v48/reports/V48_REPORT.md` names the stop reason when the run stops.
- **Run (`main.py --v48` with `--smoke`, `--report-only`, `--v48-skip-git-check`).** Frozen check, inputs, preflight,
  Stage V, lock (`results_v48/logs/v48_lock.json`), Stage R, units, completeness gate, reproduction check, summaries,
  report, results zip `ProjectEEG_v4.8.1_results*.zip`. Resumable; results are never overwritten.
- **Found by the tests before this release and fixed in the new code:** the inventory stores v4.7.2 subjects as "1.0"
  (now read as 1); a Stieger2021 session-2 subject whose session 1 is excluded was counted (N 60 instead of 59); the
  reproduction comparison failed on duplicated keys (now counted and reported); `run_v48` named `V48` without
  importing it.
- **Tests (review stubs for torch; no MNE, no network):** new `tests/test_v48_run.py` (settings and frozen rows, units
  against unit46/unit472, preflight rules, analysis, reproduction comparison, import), `tests/synthetic_v48.py` and
  `tests/run_synthetic_v48.py` (synthetic v4.4-v4.7 folders and locked tables: inventory, import, every preflight stop,
  run and resume, Stage R against unit46/unit472 rows, report-only, NaN gate, lock refusal; `--smoke`).
  `test_release_442/443` and `run_synthetic_v472.py` accept 4.8.1; `test_v472_analysis.py` leaves out the six new
  v4.8 modules, which use v4.7.2 code by design.
- **Unchanged:** every frozen file and the frozen checks of v4.4-v4.7.2 (core code 082256fdf884, config 6327a92b59e8);
  unit-key inputs of v4.5 Part A, Part B, v4.6, v4.7 and v4.7.2 identical to 4.8.0; `inventory48.py`; `.gitignore`,
  `.gitattributes`. Changed files: `main.py` (the two options and their run functions), `release.py`,
  `v48_settings.py`, `README.md`, this changelog, `tests/README.txt`, `test_release_442.py`, `test_release_443.py`,
  `test_v472_analysis.py`, `run_synthetic_v472.py`.
- **Not done:** the 4.8.0 files table leaves `expected_sha256` empty for the session-1 rows (`inventory48.py` is
  frozen; the import checks every file against the SHA-256 the inventory measured, and the table against its own
  SHA-256 in CONFIG V48); whether Stage R holds within 1e-9 on the user's machine is known only after the run (the
  synthetic check is exact in this environment).
- **Commands (the user's machine, analysis environment `base`):** `python tests/test_py311_syntax.py`,
  `python tests/test_frozen.py`, `python tests/test_v48_run.py`, then
  `python code/main.py --v48-import C:\Projeler\ProjectEEG_v4.4 --v48-import C:\Projeler\ProjectEEG_v4.5
  --v48-import C:\Projeler\ProjectEEG_v4.6 --v48-import C:\Projeler\ProjectEEG_v4.7`,
  `python code/main.py --v48 --smoke`, commit and push, `python code/main.py --v48`.

## v4.8.0 (2026-12-11: read-only data inventory before the v4.8 plan)

v4.8 is a descriptive re-analysis of the data the project used in v4.1-v4.7. Before its plan is written and frozen, this
release reads every file the project holds for those datasets and records what the data are. It computes no accuracy and
trains no model; no plan, frozen file, locked result or unit key changes. The v4.7 datasets are read from the corrected
v4.7.2 files.

- **Inventory (`code/inventory48.py`, `code/v48_settings.py`, `main.py --v48-inventory FOLDER`, repeatable; analysis
  environment, numpy and pandas only).** The given project folders are only read. Found in each: the session-1 file
  data_io reads for each dataset in `data/checkpoints` (PhysionetMI: the filter-only file), the included session-2 files of
  `data/v45_manifest.json` and `data/v46_manifest.json`, the usable subject-sessions of `data/v472_manifest.json`, and the
  session-1 checkpoint SHA-256 of `data/v44_manifest.json`. Candidates (24 datasets with their status group) are declared
  in the settings before any file is read; other checkpoints found are listed. Settings hash printed at run time.
- **Integrity first:** every manifest must give its stored hash (the project's own hash functions), every file the SHA-256
  of its manifest, a v4.4 dataset's checkpoint the one of the v4.4 manifest, and a file found in several folders must be
  byte-identical in all of them; otherwise STOP (exit code 2) before anything is measured.
- **Per subject-session**, on the arrays as the analysis code receives them (`data_io.ensure_microvolt_scale` on the whole
  file or session): trials and classes, grid channels and C3/Cz/C4, window, runs z of the stored class order and whether
  the first 20 trials hold both classes, median trial SD as stored and as read (v4.7.2 R2 measure and range), flat channels
  (R4 measure), trials above 5,000 microvolts and trials whose peak exceeds 10 x the subject-session's median peak (listed),
  smallest/largest eigenvalue and rank of the mean trace-normalised covariance, SHA-256 of the EEG array and of the labels.
  Per dataset-session: the summaries, O2 (median z >= -3) and the v4.7 data rules as reference columns (no decision).
- **Copies:** exact copies (same EEG array) over everything; near copies with the v4.7.2 R3 measure (trial-level
  correlation above 0.99; 'duplicate' if at least half of the shorter session matches, else 'partial'), inside each
  dataset over all its sessions (common channels, shortest window) with label agreement, repeated trials inside one
  subject-session, and across datasets on a common grid (C3, Cz, C4; first 2.5 s). The measures are build472's functions,
  called unchanged.
- **Outputs:** `results_v48/tables/V48I_*.csv`, `results_v48/reports/V48I_REPORT.md`, `results_v48/logs/v48_inventory.log`
  and `v48_inventory.json`; zip `ProjectEEG_v4.8.0_inventory.zip` next to the results folder. Exit code 0 = complete,
  1 = an expected dataset or listed file not found (the rest is measured), 2 = STOP.
- **Tests:** new `tests/test_v48_inventory.py` (synthetic folders; no MNE, no torch); `test_release_442/443` accept 4.8.0;
  `test_v472_analysis.py` ("no old module imports a v4.7.2 module") leaves out the two v4.8 modules, which use v4.7.2
  code by design; the 51 modules of release 4.7.2 it checked are all still checked. `run_synthetic_v472.py` accepts the
  results zip name of release 4.8.0 beside 4.7.2 (the zip name carries the code release; the v4.7.2 analysis itself is
  unchanged).
- **Unchanged:** every frozen file and the frozen checks of v4.4-v4.7.2 (core code 082256fdf884, config 6327a92b59e8);
  unit-key inputs of v4.5 Part A, Part B, v4.6, v4.7 and v4.7.2 identical to 4.7.2; `.gitignore`, `.gitattributes`.
  Changed files: `main.py` (the option, its folder results_v48/ and its run function), `release.py`, this changelog,
  `tests/README.txt`, `test_release_442.py`, `test_release_443.py`, `test_v472_analysis.py`, `run_synthetic_v472.py`.
- **Commands (the user's machine, analysis environment `base`).** `python tests/test_py311_syntax.py`,
  `python tests/test_frozen.py`, `python tests/test_v48_inventory.py`, then
  `python code/main.py --v48-inventory C:\Projeler\ProjectEEG_v4.4 --v48-inventory C:\Projeler\ProjectEEG_v4.5
  --v48-inventory C:\Projeler\ProjectEEG_v4.6 --v48-inventory C:\Projeler\ProjectEEG_v4.7`.

## v4.7.2 (2026-12-03: the corrected v4.7 analysis, amendment 1, a declared deviation)

Re-checks of the locked 4.7.1 analysis (run 2026-11-21; lock: plan b471eb0dbea4, settings cb9eee5b43e5, manifest
ea63b24a9763) found two errors in the published data that the plan's rules did not catch: the ds007221 values of XEnvGraz
and of XEnvHybridGraz sub-37..73 are stored about 1e6 too large while sub-74..84 are in microvolts (TSMNet's output was
constant in those 11 subjects), and nine pairs of subject-sessions hold the same recording (one XEnvHybridGraz pair inside
one evaluation unit, eight Ma2022 pairs, two of them with labels that disagree). The user approved amendment 1 on
2026-12-03. It is frozen with this release, before any v4.7.2 unit is computed, and is committed and pushed before the run
(amendment section 2). The v4.7 plan, the v4.7 settings and every v4.7 module are unchanged; the locked 4.7.1 results
stay as they are and are reported beside the corrected ones.

- **Amendment** `docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md` (hash 889eb67c9420) with its settings `code/v472_settings.py`
  (hash f41184397fd5). Frozen check of v4.7.2: 34 rows = the 26 rows of v4.7 + the amendment + the v4.7.2 settings + the
  six v4.7 modules it calls, as released in 4.7.1 (`unit47.py`, `build47.py`, `loaders47.py`, `analysis47.py`, `run47.py`,
  `report47.py`).
- **Data (`code/build472.py`, `main.py --v472-build [--raw-dir]`, data environment).** Reads the locked 4.7.1 data
  (`data/v47_manifest.json` must have the locked hash and every file its SHA-256) and never changes them. R1: every
  ds007221 subject-session with a median trial SD above 1,000 is multiplied by 1e-6, Ma2022 is unchanged; copies in
  `data/v472/` with the factor and the median SD before and after. R1 check: XEnvGraz sub-01 ses-01, XEnvHybridGraz sub-37
  ses-01 and sub-74 ses-01 are fetched through OpenNeuro's public unsigned address (sizes compared with the pinned listing
  and logged), rebuilt with the 4.7.1 loader and the R1 factor, and must equal the new files within 0.001 SD; raw files are
  deleted afterwards; a passed check is reused while its three target arrays are unchanged. R2: median trial SD 0.1-500
  microvolts per subject-session and largest/smallest <= 50 per dataset. R3: trial-level correlation scan per source
  (ds007221 together, Ma2022), every trial against every trial of every other subject-session; m >= half of the shorter
  session's trials -> both not usable; 1 <= m < half -> STOP. R4: a channel SD below 1e-4 x the session's median channel SD
  -> STOP. Trials above 5,000 microvolts are listed and kept. Then the plan's subject and dataset rules, O2 and the test set
  on what remains. A STOP stays until a declared deviation; exit code 1 = run again (for example no network for the raw
  check). Writes `data/v472_manifest.json` and `results_v472/logs/v472_build.log`.
- **Analysis (`code/unit472.py`, `run472.py`, `analysis472.py`, `report472.py`, `main.py --v472` with `--smoke`,
  `--report-only`, `--v472-skip-git-check`).** All 90 units again (stage V472) on the v4.7.2 files; the unit is unit47's
  loop with unit47's functions called unchanged, plus G1 (SD of the class-1 probability per model, arm, subject-session and
  replicate; below 1e-6 flagged), G2 (TSMNet ReEig clamp share per fold and per test subject-session; flagged above 90%; a
  lower bound with float32 matrices) and G3 (networks loaded from the cache). None of them stops a unit. The completeness
  gate and the tests are those of 4.7.1 (`run47.completeness`, `analysis47.run_analysis`, unchanged); their decisions are
  the confirmatory decisions of v4.7. Added: S1-S3 (estimates with a descriptive p), the G1-G3 tables, the data-rule
  tables, and the locked 4.7.1 results beside the corrected ones. Before the first unit, `--v472` stops unless git shows
  the amendment committed and the commit on a remote branch (read-only queries); `--v472-skip-git-check` runs anyway and
  the report says the commit was not verified. Report `results_v472/reports/V472_REPORT.md`; lock
  `results_v472/logs/v472_lock.json`; results zip `ProjectEEG_v4.7.2_results.zip`.
- **Folders (amendment G3).** `results_v472/`, `data/v472/`, `data/v472_manifest.json`, new caches `data/cache_v472/`
  (`%LOCALAPPDATA%\ProjectEEG\cache_v472` when the project is inside OneDrive); smoke test `results_smoke/v472/` (already
  ignored by git) and `data/cache_v472/smoke/`. Nothing under `results/`, `data/v47/` or `data/cache/` is written.
  `.gitignore` is unchanged.
- **README.md:** the Status line no longer points to a section that does not exist ("(see "Authorship and AI
  assistance")" removed; the user's decision of 2026-12-03). README.md, LICENSE and docs/RUNNING.md are now in the release
  as on GitHub main (commit f27c2eff, 2026-12-02).
- **Tests:** new `tests/test_v472_build.py`, `tests/test_v472_analysis.py`, `tests/run_synthetic_v472.py` (and helper
  `tests/synthetic_v472.py`); `tests/test_frozen.py` adds `test_frozen_v472`; `tests/fake_v47_sources.py` takes an
  optional per-subject `scale` (stored values x factor) for the raw-check test; `test_release_442/443` accept 4.7.2.
- **Unchanged:** frozen check of v4.7, 26 of 26 rows (core code 082256fdf884, config 6327a92b59e8); unit-key inputs of
  v4.5 Part A (69 function sources), Part B (102), v4.6 (110) and v4.7 (116) identical to 4.7.1, so no earlier result can
  recompute. The v4.7.2 units have their own key (121 function sources) and their own results folder.
- **Commands (the user's machine).** Data environment (`eeg_data`): `python tests/test_py311_syntax.py`,
  `python tests/test_v47_build.py`, `python tests/test_v472_build.py`, then `python code/main.py --v472-build` (reads
  `data/v47/`, writes `data/v472/`; the raw check downloads about 1 GB into the raw folder and deletes it). Analysis
  environment (`base`): `python tests/test_frozen.py`, `python tests/test_v472_analysis.py`,
  `python tests/run_synthetic_v472.py`, then `python code/main.py --v472 --smoke`. After the amendment and this code are
  committed and pushed: `python code/main.py --v472` (about 14 h; resumable with the same command).
- **Not done:** the README rows for v4.7.2 (after the run, wording with the user); the report to the dataset authors;
  the secondary family of the v4.7 plan; v4.8.
- **Declared deviation:** amendment 1 itself (v4.7 plan section 11), chosen after the locked results and after
  descriptive re-analyses of them (amendment section 2).

## v4.7.1 (2026-11-20: technical fix, the build runs under Python 3.11)

`python code/main.py --v47-build` stopped in the data environment `eeg_data` before doing anything: `code/build47.py` held two
f-strings that reuse the quote of the enclosing f-string inside a replacement field, which only Python 3.12+ accepts
(PEP 701); `eeg_data` runs Python 3.11.18 (environment recorded in the v4.6 manifest). The smoke test had passed because
the analysis environment `base` runs Python 3.13. Nothing was downloaded, built or written by the failed call.

- **Fix (`code/build47.py`):** the session list of the build log line in `assemble` and of the Stage M line in
  `check_manifest` is built first into a variable `ses_txt`, then put into the f-string. The text produced is the same
  (checked on sample manifests). No other line changes; the abstract syntax trees of all other functions are identical.
- **Fix (`code/main.py`, docstring only):** the `--raw-dir` help line had `D:\ProjectEEG_data\raw` with single
  backslashes: Python read `\r` as a carriage return (the `--help` text broke there) and `\P` gave a SyntaxWarning in
  Python 3.12+. The backslashes are now doubled in the source; only the module docstring changes.
- **New test `tests/test_py311_syntax.py`:** every file under `code/` and `tests/` compiles with the running Python without a
  warning (decisive when run in `eeg_data`); under Python 3.12+ a token scan also flags the f-string forms Python 3.11
  rejects. It fails on 4.7.0 (Python 3.11: build47.py line 1072; Python 3.13: the main.py docstring) and passes on 4.7.1.
- **Plan section 11:** a technical fix of data-preparation code that cannot change an included dataset's numbers, made
  before any v4.7 data were built and before the lock; logged here. Plan, settings and plan section 12 unchanged (plan
  b471eb0dbea4, settings cb9eee5b43e5).
- **Unchanged:** frozen check 26 of 26 rows (core code 082256fdf884, config 6327a92b59e8); unit-key inputs of v4.5 Part A
  (69 function sources), Part B (102), v4.6 (110) and v4.7 (116) identical to 4.7.0, so the 4.7.0 smoke test stays valid
  and no unit recomputes. `release.py` 4.7.1; `tests/test_release_442.py` and `test_release_443.py` accept 4.7.1.
- **Tests:** all files compiled with Python 3.11.18, 3.12.3 and 3.13.18 in Claude's workspace; the suite and the synthetic
  runs as for 4.7.0 (stubs as there). The loader and build tests (fake MNE, fake servers) have not yet run under the real
  `eeg_data` packages (numpy 2.4.6, pandas 3.1.0, scipy 1.17.1): the user runs them there before the build.
- **Declared deviations:** none.

## v4.7.0 (2026-11-20: the v4.7 confirmatory study on unseen datasets)

The user settled the v4.7 design on 2026-11-20 (H1 non-inferiority ZS_CTTEA - FT_New > -0.5 pp, H2 in fixed sequence
ZS_CTTEA - ZS_Static > 0; datasets XEnvGraz and XEnvHybridGraz from OpenNeuro ds007221 1.0.3 and Ma2022 from figshare
version 1; every session of an unseen subject an independent cold start; 10 replicates) and accepted the plan draft the same
day. The plan was frozen with this release, before any v4.7 data file was downloaded. No frozen file, plan, settings,
amendment, addendum or Part B implementation file changes; no v4.4-v4.6 module changes.

- **Plan** `docs/CONFIRMATORY_PLAN_V47.md` (hash b471eb0dbea4) with its settings `code/v47_settings.py` (settings hash
  cb9eee5b43e5). Sections 1-11 are the accepted draft. Added before the freeze: section 0 lists the metadata read while the
  code was written (S3 listings of sub-01, sub-37, sub-74 ses-01; some `recordings.tsv` rows; the `events.tsv` of sub-74
  ses-01 hybridonline graz run-01, which lists every marker twice; the figshare file list of sub-001/002; MOABB's paradigm,
  preprocessing and Ma2022 source at the pinned commit; no EEG value); section 12 fixes the implementation details the
  draft left open (the raw-to-epochs steps as MOABB at the pinned commit; intervals, Ma2022 0 to 4 - 1/250 s with EDGE
  boundaries as MOABB's Ma2022 loader; duplicate events collapsed; documented counts from `recordings.tsv`; the EDF reader;
  the MAT cross-check; channels; the protocol C check in the build; pinned listings and downloads; stored data; timing
  check; first session; the secondary family in a later release).
- **Data (`code/loaders47.py`, `code/build47.py`, `main.py --v47-import`, `--v47-build [--raw-dir]`).** Import of the
  BNCI2014_001 checkpoint (name-hash checked). Build: environment and frozen check; rule 1, the loader equivalence check on
  BNCI2014_001 subject 1 through MOABB's raw runs (before any v4.7 request; a failure stops everything); pinned listings
  (OpenNeuro snapshot API, figshare version API) saved with their SHA-256; release check; probe (channels and
  `channels.tsv`, sampling rate, event audit, Ma2022 MAT cross-check); subjects one at a time with size/MD5-checked
  downloads, every session epoched and stored as npz if usable, raw files deleted; count rule, subject and dataset rules,
  O2 and the test set; timing-check file for ds007221. A stop is per dataset (exit code 2); exit code 1 = run again.
- **Analysis (`code/unit47.py`, `run47.py`, `analysis47.py`, `report47.py`, `main.py --v47` with `--smoke`,
  `--report-only`).** One unit = dataset x session x replicate: the frozen evaluation, TSMNet per fold (as 4.6.0), and the
  three arms by the session-1 branches of `cross_session.subject_probabilities` and `partb.tsm_member_probs`, copied line
  by line into `unit47.py` (a test shows the probabilities are identical). Subject value = mean over replicates within a
  session, then over sessions; H1/H2 with the v4.4 sign-flip test (seeds 4701/4702); HKSJ and prediction intervals;
  sensitivity (subject-weighted, leave one out, without Ma2022, Hybrid and Hybrid-online split, O2-failing added), by
  session (first session, each session, environment if documented), harm, system against comparator, development
  comparison, TSMNet diagnostics, timing check, subject flow, secondary family "not run". Completeness gate and lock as v4.6.
- **Smoke test** (`--v47 --smoke`): stand-in data made from the imported BNCI2014_001 checkpoint for every dataset and
  session (8 subjects, 1 epoch, 2 folds, 2 replicates); prints the time per unit.
- **Unchanged:** frozen check 23 of 23 rows of v4.6 (core code 082256fdf884, config 6327a92b59e8, `cross_session.py`
  76d07db090, v4.6 plan 58f94cddb375 and settings 99ca66ec14ad); `unit46.py` d720f57f75 is now part of the frozen check
  (26 rows). Unit-key inputs of v4.5 Part A (69 function sources), Part B (102) and v4.6 (110) identical to 4.6.0. The v4.7
  units are new (116 function sources).
- **Changed files besides the new ones:** `main.py` (the v4.7 commands and `--raw-dir`; the banner shows the v4.7 plan hash),
  `release.py` (4.7.0), `README.md`, `tests/README.txt`, `tests/test_frozen.py` (new `test_frozen_v47`; nothing removed).
- **Tests:** `tests/test_v47_loaders.py` (no MNE), `tests/test_v47_analysis.py`, `tests/test_v47_build.py` (fake MNE/MOABB and
  fake OpenNeuro/figshare servers: `tests/fake_mne47.py`, `tests/fake_v47_sources.py`), `tests/run_synthetic_v47.py` (also
  `--smoke`). In this workspace torch and MNE were replaced by review stubs (not shipped); the networks by
  `tests/fake_dann.py` and `tests/fake_partb.py`.
- **Not done here:** the secondary family (plan section 7; a later release). Real MNE, MOABB, OpenNeuro, figshare and torch
  were not reachable: the equivalence check, the smoke test and `tests/test_partb_torch.py` on the user's computer are their
  first runs.
- **Declared deviations:** none.

## v4.6.0 (2026-11-15: the v4.6 confirmatory study on session 2 of pool c)

The user accepted the v4.6 design on 2026-11-15 (system FBCSP + TSMNet + EEGNet-DANN, protocol Carry_CTTEA, H1
non-inferiority then H2 superiority, Ma2022 included with its session 1 built new, the Part A ensemble descriptive only,
sessions 3+ not used). The plan was written and frozen before any later session of pool c and before any of Ma2022 was
downloaded. No frozen file, plan, settings, amendment, addendum or Part B implementation file changes (frozen check: 23 rows
equal; `cross_session.py` 76d07db090 is now frozen as part of the system).

- **Plan** `docs/CONFIRMATORY_PLAN_V46.md` (hash 58f94cddb375) with its settings `code/v46_settings.py` (settings hash
  99ca66ec14ad; both in `FROZEN_PLAN_HASH`, `FROZEN_SETTINGS_HASH`). The different-day documentation of all seven datasets was checked against the MOABB docstrings at
  the pinned commit and the original deposits before the freeze. Correction to the design note of 2026-11-15: its power
  table assumed a dataset-level sign-flip test; the plan uses the v4.4 test (subject-level flips, datasets fixed), as the
  note's analysis rule says, and its power table replaces the earlier one.
- **Data (`code/build46.py`, `main.py --v46-import`, `--v46-build`).** Import of the corrected v4.4 manifest (hash
  62ba1f926e96), the six session-1 checkpoints (SHA-256) and the Stage V checkpoint. Build: metadata, probe (channels equal to
  the checkpoint's, session labels "0"/"1", the v4.4 event audit and trial-duration rule on session 2), both sessions per
  subject in one MOABB call, S1 reproduction of the v4.4 checkpoint for every subject, Zhou2020's NEMAR copy completed and
  sessions 1 and 2 audited, S2/S3/S4, subject and dataset rules, Ma2022's session-1 checkpoint with the v4.4 rules, O2 runs
  test and the test set. A stop is per dataset (exit code 2, the others go on) and is not rebuilt automatically.
- **Analysis (`code/unit46.py`, `run46.py`, `analysis46.py`, `report46.py`, `main.py --v46`).** The v4.5 frozen evaluation and
  cross-session functions plus the Part B TSMNet functions as called in 4.5.5; the system and the comparator ensemble; H1/H2
  with the v4.4 sign-flip test, HKSJ and prediction intervals beside them; sensitivity, contrasts X1-X6, harm, system
  against comparator, development comparison.
- **From the code reviews** (outside frozen files): TSMNet diagnostics per fold (output-layer row norms, M1; smallest
  eigenvalue of the SPD matrices, L2, also a completeness check); completeness gate with finite Brier score, no duplicates
  and no NaN (L5); a failed import stops the run (L6); `--report-only` needs the lock and never writes it (L8); harm shares
  after rounding to 1e-9 pp (R2); block length and runs-test z per subject (4.5.3 review, L6). Not taken: Z1-Z4 and the
  `cross_session.py` items L1/L2 (they change frozen files); the Part B items L1, L3, L4 (frozen implementation; L4 is
  stated in the plan).
- **Tests:** `tests/test_v46_build.py` (build on fake MOABB, import), `tests/test_v46_analysis.py` (settings, tests, fixed
  sequence, harm rounding, completeness gate), `tests/run_synthetic_v46.py` (end to end on synthetic data, also `--smoke`).
  `tests/fake_moabb44.py` gained optional session counts per dataset and subject (default behaviour unchanged).
  `tests/run_synthetic_confirmatory.py` now passes `--v42`: it had failed since release 4.5.0, when the default mode became
  v4.5 (found by the 4.6.0 release check; test only, no code change).
- **Not tested here:** real MOABB downloads of the later sessions and the real networks (no torch in this workspace).

## v4.5.5 (2026-11-14: v4.5 Part B, TSMNet and EEG-SimpleConv)

Part A (release 4.5.4) was run, locked and reported on 2026-11-14 (`claude/ProjectEEG_v4.5_RESULTS_AND_V46_OPTIONS.md` in the project notes). The user decided on 2026-11-14 to run Part B before v4.6, as the plan says, with TSMNet as a candidate to replace TS-LDA and its own causal domain normalisation. Nothing of Part A changes: no frozen file, plan, settings, amendment or Part A unit key (the inputs of the 9 Part A unit keys are identical to 4.5.4, checked in this workspace).

- **Addendum** `docs/DEV_PLAN_V45_PART_B.md` (plan section 9): the two models, the member each may replace (TSMNet - TS-LDA, EEG-SimpleConv - EEGNet-DANN), the causal version of TSMNet's domain normalisation, the training settings and their differences from the papers, the rule (ZS_Static and FT_New, sessions 1 and 2, lower bound >= -0.5 pp), the descriptive outputs and the fail-closed checks. It states the implementation hash and discloses that Part A was known, and that TS-LDA was the weakest Part A member (so TSMNet is also printed against EEGNet-DANN).
- **New code (no frozen file touched):** `v45b_settings.py` (settings, addendum and implementation hashes), `partb_spd.py` (NumPy SPD statistics and tangent features), `partb_models.py` (TSMNet and EEG-SimpleConv networks; wrappers that subclass the frozen `TorchClassifierWrapper`, so the personalisation is the frozen one), `partb.py` (the unit and the arms), `run45b.py`, `analysis45b.py`, `report45b.py`; `main.py --v45b` (and `--v45b --smoke`).
- **Checks of a Part B run:** the Part A frozen check plus the Part B settings, addendum and implementation hashes; Part B refuses to start without the Part A lock; it writes only V45B_* tables, its own markers and `logs/v45b_lock.json`; the Part A systems are recomputed in every unit and must equal the locked `V45_arms.csv` exactly, and EEGNet-DANN run through the Part B functions must equal Part A (difference 0); an incomplete set of units stops the analysis.
- **Tests:** `tests/test_partb_spd.py` (NumPy statistics, causality of the running statistics, causality and label use of the TSMNet arms, frozen Part B hashes), `tests/test_partb_torch.py` (needs the real torch: gradients of the spectral functions, torch statistics equal NumPy, the networks, fit / cache / determinism, batch-independent SPD matrices and features, causality with the real network), `tests/run_synthetic_v45b.py` (end to end with stand-ins), `tests/fake_partb.py`.
- **Not tested here:** the real networks. This workspace has no torch; `tests/test_partb_torch.py` and the smoke test on the user's computer are the first runs of the torch code.

## v4.5.4 (2026-11-14: fixes from the independent code review, before the real v4.5 run)

Source: `claude/CODE_REVIEW_v4.5.3_2026-11-14.md` (a separate review session; no STOP finding, no leakage, frozen files intact). These fixes were made after the build and the smoke test and before the real analysis, so no session-2 result had been seen. No frozen file, plan, settings, amendment or unit key changes: the inputs of the 9 unit keys (69 function sources, core code 082256fdf884, config 6327a92b59e8) are identical to 4.5.3, checked in this workspace.

- **H1, completeness gate (`run45.completeness`, `main.py`).** Until 4.5.3 a lost fold, model or unit did not stop the analysis: the subject's value became the mean over the replicates present, and the report said nothing (v4.3.0's lost Dreyer2023 folds had the same mechanism). Now the analysis runs only if no unit failed, every subject of the session-1 checkpoint is a test subject in every replicate, and every usable subject has all 4 systems x 6 arms (and 4 x 3 session-1 arms) with a finite balanced accuracy. Otherwise it stops (exit code 2) before any contrast, decision or selection; the checks are written to `tables/V45_completeness.csv`, and the report states the completeness in one line.
- **M1, Spearman resamples (`analysis45.boot_spearman`).** The resamples now use mid-ranks (`scipy.stats.rankdata`), as the point estimate. Until 4.5.3 they used ordinal ranks from `np.argsort`, whose order among ties NumPy does not define, so the X7 intervals (and rule D5 near 0) could differ between machines. The share of undefined resamples is now reported (`V45_moderators.csv`).
- **M2, recovered share (`analysis45.boot_ratio`, `report45.ratio_cell`).** The report cell no longer prints the share when the loss interval is not above 0 (plan section 6; rule D6 already said so). The undefined share is now counted also when the mean loss is not positive (it was stored as 1.0), and the point estimate is left empty then.
- **M3, manifest hash (`session2.check_manifest`).** The stored manifest hash is recomputed from the content; a hand-edited manifest is refused.
- **M5, run-time frozen check (`run45.frozen_check`).** It now also compares the core code hash (config.py, data_io.py, models.py, evaluation.py, stats.py) with 082256fdf884 and the config hash with 6327a92b59e8. Until 4.5.3 only `tests/test_release_442.py` did.
- **M4, lock (`run45.check_or_write_lock`, `main.py`).** The lock now records the core code hash, the config hash, the code release and the 9 unit keys; a later run whose unit key differs is refused (use a new results folder). A lock written before 4.5.4 passes with a note. `--fresh` no longer deletes a results folder that holds a lock unless `--delete-locked-results` is given.
- **M6.** `.gitignore` now holds `results_smoke/` (115 MB of stand-in EEG made from session 1 must not enter the repository that becomes public).
- **L3, L4.** `tests/README.txt` names the seven tests that need mne or torch. Decisions print the plan's words (supported / not supported / undetermined), and a rule whose contrast is missing gets an "undetermined" row instead of no row.
- **Test fixes.** `tests/run_synthetic_v45.py` ended its best-arm check in `or True`; it now recomputes the best arm on the subjects with every arm, ties by complexity. New `tests/test_v454_checks.py` covers H1, M1-M5 and L4.
- **Not done (later):** L1, L2, L5, L6 and the frozen-file items Z1-Z4 of the review (they change unit keys or frozen hashes; v4.6 plan).

## v4.5.3 (2026-11-14: amendment 1, rule S3 for datasets with variable trial counts; declared deviation)

- **What happened.** The session-2 build of release 4.5.2 ran from 2026-11-11 to 2026-11-13.
  - Lee2019_MI (54 subjects, 5400 trials) and BNCI2014_001 (9 subjects, 1296 trials) were included. Rule S1 passed for every subject (largest difference 2.97e-07 SD and 8.70e-08 SD).
  - Stieger2021 was read for all 60 subjects (S1 passed, largest difference 1.32e-06 SD). The build then stopped by rule S3 (exit code 2): "40 of 60 subjects deviate by more than 10% from the modal session-2 trial count (125)".
  - No session-2 classification result existed. The analysis had not started and there was no lock.
- **Why S3 stopped it.** S3 assumed a fixed number of trials per session. That holds for Lee2019_MI (100) and BNCI2014_001 (144), but not for Stieger2021.
  - With the interval [0, 3] s of the session-1 build, MOABB rejects trials shorter than the window. The build log reports 17-71% rejected per session-1 record and 29-73% per session-2 record.
  - The same test applied to the session-1 checkpoint also fails: 41 of 60 subjects are off its modal count (123).
- **Amendment 1** (`docs/DEV_PLAN_V45_AMENDMENT_1.md`, hash c3efaea074e8; values `AMENDMENT_1` in `code/v45_settings.py`, hash 0b9ea4e1250f). This is a declared deviation, approved by the user on 2026-11-14.
  - The modal-count test is first applied to the session-1 checkpoint. If it passes there, S3 is unchanged.
  - If it fails there, the median session-2 count must lie within 10% of the median session-1 count.
  - The per-subject minimum (60 trials, both classes) and rules S1, S2, S4 and S5 are unchanged.
  - It was written after the build stopped and after the trial counts were seen, before any classification result and before the lock. It uses trial counts only.
  - The plan file and the v4.5 settings are unchanged: 36e8cd48db94 and 5d0f96f47ce0.
- **Code.**
  - `session2.s3_count_test` holds the rule.
  - `session2.audit_and_assemble` records the test used and its values in the manifest.
  - `session2.annotate_s3` adds the same fields to datasets that 4.5.2 included. It reads their checkpoint and session-2 file, changes no file and downloads nothing, and it stops if the amended rule would stop the dataset.
  - The manifest, the lock (`results/logs/v45_lock.json`) and the report record the amendment. The analysis refuses a manifest without it.
  - `--v45-build` now checks the plan, the settings and the amendment against their frozen hashes before it starts.
  - The report opens with a section "Declared deviations from the plan".
- **What the next build does on the user's computer** (checked in this workspace on a copy of the user's build state, with MOABB's probe replaced):
  - Lee2019_MI and BNCI2014_001 are kept (same SHA-256) and annotated with the modal test.
  - Stieger2021 passes the median test: 124.5 against 126, -1.2%. It is assembled from the 60 saved per-subject files, giving 7186 trials and N = 123 in total.
  - Only the probe subject is downloaded again: Stieger2021 subject 1, about 1.25 GB.
- **Packaging fixes (4.5.2 defects; no effect on any run).**
  - `tests/test_session2_sessions.py` wrote two lines into the project's `results/logs/v45_build.log`, which then shipped in the 4.5.2 zip. It now writes to a temporary folder and checks that the project's log is untouched.
  - The 4.5.2 zip also shipped `code/main.py.orig`, a leftover copy that nothing imports. It is removed.
  - The release zip carries no `results/` files, so unpacking it over a project folder cannot overwrite a log.
- **Tests:** `tests/test_s3_amendment.py` is new. `test_frozen` checks the amendment hashes. `test_session2_sessions` is changed. `run_synthetic_v45` writes the amendments into its manifest. `test_release_442` and `test_release_443` accept 4.5.3.
- **What does not change.** The frozen system, `config.py` and `data_io.py` (byte-identical), and the unit keys (core 082256fdf884, config 6327a92b59e8).
- **Still open:** the environment constraint files (`docs/environments/` as pip constraints).

## v4.5.2 (2026-11-11: session 2 of Stieger2021 is read; technical fix before any v4.5 run)

- **Defect (found while estimating the download for the user, before any real run).** The session-1 settings limit Stieger2021's loader to its first session (`CONFIG["DATASETS"]["Stieger2021"]["init_kwargs"]["sessions"] = [1]`, so that the other 6-10 sessions were never downloaded). Releases 4.5.0-4.5.1 created the session-2 loader with the same settings. MOABB would therefore have returned session 1 only, and rule S2 would have stopped the build for Stieger2021 (fail closed, not silent). The synthetic tests did not see it, because their fake loaders ignore `sessions`.
- **Fix** (`session2._dataset_for_session2`): the loader gets exactly the session-1 settings, except `sessions = [1, 2]` for Stieger2021 (`SESSIONS_V45`). `config.py` stays frozen and byte-identical. A loader that still selects fewer than 2 sessions stops the build.
- **Interrupted downloads** (`session2.clear_incomplete_sessions`). Stieger2021's loader reads the session files already on disk and then downloads nothing. If a run stopped between a subject's two files, session 1 alone would be read and the subject excluded wrongly. An incomplete pair is now deleted before the subject is read.
- **Download estimate in the log and README:**
  - Stieger2021: 1.25 GB per subject, from figshare's file listing (sessions 1 and 2 of 62 subjects = 77.5 GB).
  - Lee2019_MI: about 1.1 GB per subject (NEMAR copy 60.8 GB; GigaDB not measured).
  - Total about 135 GB.
- **Test:** `tests/test_session2_sessions.py`.
- **What does not change.**
  - The plan, the settings, the frozen system and the unit keys: plan 36e8cd48db94, settings 5d0f96f47ce0.
  - No v4.5 result exists yet.
- **Still open:** the environment constraint files promised after 4.4.3 (exact versions of every package, from `docs/environments/`). They are not in this release.

## v4.5.1 (2026-11-09: release 4.5.0 plus the technical fixes of 4.4.3)

- **What changed.** Release 4.5.0 carries the 4.4.3 fixes, byte for byte the same code:
  - `stages.py`: unit markers survive a moved project folder, and every unit records why it was computed;
  - `poolc.py`: the correction gate and the data-environment fingerprint;
  - `report44.py`;
  - `main.py`: OneDrive warning, `--recheck-env`, lock differences.
- **New files:** the environment lock files, `tools/freeze_environment.py`, `.gitattributes`, `.gitignore` and `tests/test_release_443.py`. The entry below gives the details.
- **What does not change.**
  - The v4.5 plan and settings hashes are unchanged: 36e8cd48db94 and 5d0f96f47ce0.
  - The frozen system is unchanged, as are the unit keys (core 082256fdf884, config 6327a92b59e8).
  - No v4.5 run has been made yet, so no v4.5 result can be affected.
- **Test fix.** In 4.5.0, `tests/run_synthetic_v44.py` did not pass `--v44`, so on the 4.5.0 tree it ran the v4.5 mode and failed. It now passes `--v44` whenever `main.py` has that mode. This affected only the test, not any run.
- **Zip name.** The results zip is named after the release: `ProjectEEG_v4.5.1_results.zip`. Section 10 of the frozen plan names `ProjectEEG_v4.5.0_results.zip`; it is the same file under the release number of the code that runs.

## v4.4.3 (technical fixes; plan section 10; 2026-11-09, after the lock of the corrected analysis)

**What this entry is.** It records the 2026-11-08 run of release 4.4.2 on a reinstalled computer and the technical fixes that run showed.
- **Why each fix is allowed.** Every change below is a technical fix in the sense of plan section 10 (file handling, environment, logging). None can change the numbers of an included dataset.
- **What stays the same.** The rules (section 3), outcomes (section 4) and tests (section 5) are unchanged. No unit key changes: core code hash 082256fdf884 and config hash 6327a92b59e8, as in the locked run (`tests/test_release_442.py`). No result is recomputed or overwritten. `config.py`, `data_io.py` and every frozen file are byte-identical to 4.4.2 (`tests/test_frozen.py`).
- **After the lock.** These changes were made after the lock of the corrected analysis (`results/logs/v44_lock_v442.json`, 2026-11-08 17:10:38).
  - Two of them change data-preparation code in `poolc.py`: the correction gate and the data-environment check. Plan section 10 asks for such fixes to be logged before the lock. They are logged here, after it.
  - Both act only on later builds. The pool c build was complete before the lock and is not run again. The corrected analysis was computed by release 4.4.2 and stays as it is.

### The 2026-11-08 run (release 4.4.2)

Sources: the user's account; `results/logs` (run.log, unit_timings.csv, stage_timings.csv, provenance.json, v44_manifest.json); the tables of `ProjectEEG_v4.4.2_results.zip`. Items marked "(user)" are from the account only and could not be checked against a file.

1. **Project location (user).**
   - The project was in OneDrive\Desktop. Freeing OneDrive space (free plan, 5 GB) deleted the local copies of every project file larger than 300 KB.
   - The project was restored from a USB backup made before the computer was reset, to `C:\Projeler\ProjectEEG_v4.4`, outside OneDrive.
2. **Traces of the rejected draft 4.4.2 (user).** The draft had run briefly with `--v44-build` in this folder on 2026-11-01. It had:
   - rewritten `data/v44_manifest.json`: Zhou2020 'pending', manifest edf94f7f98a3, and a record of 20 complete subjects written without a build;
   - deleted the three Zhou2020 stage markers;
   - left a copy `checkpoint_v3_4_Zhou2020_sensorimotor_21_6a8ba3abc6_locked_v440.npz`.

   Before the released 4.4.2 was started, the user:
   - restored `data/v44_manifest.json` from `results/logs/v44_manifest.json`, byte-identical to `reference/v4.4.0` (e7651fe14ccc);
   - restored the three markers from `ProjectEEG_v4.4.0_results.zip`;
   - deleted the extra .npz after checking that both files had the locked SHA-256 (cf27fde6...b266);
   - kept the draft's manifest in `_draft442_backup/` with a README;
   - left the logs (run.log, poolc_build.log) untouched.
3. **Environments rebuilt.**
   - **Analysis environment:** Anaconda 2025.12-2 base (user) with mne 1.12.1, moabb 1.7.2, torch 2.14.0+cpu and pymatreader added by pip. The run recorded Python 3.13.9, numpy 2.3.5, scipy 1.16.3, scikit-learn 1.7.2, pandas 2.3.3 and matplotlib 3.10.6.
   - `test_release_442` and `test_frozen` passed (user). Stage V: equal within 1e-9, largest difference 1.1e-16.
   - **Data environment:** the manifest recorded Python 3.11.18, MOABB commit bed9f0fa1b9c, MNE 1.13.2, numpy 2.4.6, scipy 1.17.1, pandas 3.1.0, scikit-learn 1.9.1, pymatreader 1.3.2, mne_bids 0.20.0 and h5py 3.16.0. A first installation had brought pandas 3.1.1 (user); the build ran with 3.1.0.
   - **Not rerun:** the data-environment check (Weibo2014, Brandl2020). The manifest recorded it as passed (2026-10-30), with no record of the environment it ran in. Fixed below.
4. **Build.**
   - The reset had deleted the partial NEMAR copy, so the whole of nm000237 (77 GB) was downloaded (user).
   - The correction started at 14:58:24 and was done at 17:06:02.
   - Zhou2020 now has 20 subjects and 2425 trials (locked build: 16 subjects, 1705 trials), checkpoint SHA-256 0e32a42a...e2d9.
   - Manifest 62ba1f926e96, "pool c complete". The 148.1 GB downloaded were deleted (user).
5. **Analysis.**
   - The first start ran Stage V (3.6 min) and wrote the corrected lock at 17:10:38. It was then interrupted (terminal closed) and resumed at 17:19:50.
   - Stage E computed 25 units and reloaded none (147.9 min). The 22 units of the seven other datasets should have been reloaded from the locked run.
   - **Cause (found for 4.4.3 from the records).** The markers of the locked run list their output files by absolute path under `C:\Users\aydin\OneDrive\Desktop\ProjectEEG_v4.4\`. After the move these paths do not exist, and `stages.run_unit` recomputed the units without a word.
   - **Not the cause:**
     - the unit keys: all 26 keys of the locked run equal the keys of this run;
     - the deleted %LOCALAPPDATA% cache: it holds model weights and covariances, and whether a unit is reloaded depends only on its marker and its output files.
   - **Consequence.** The 22 units were recomputed from the data, and their results equal the locked run exactly. Without Zhou2020, the largest absolute difference is 0.0 in V44_S_subject_scores (3672 rows), V44_C_subject_scores (1596), V44_S_subject_outcomes (1368), V44_C_subject_outcomes (604) and V44_contrasts_by_dataset (204). This is an independent reproduction of the locked numbers on a reinstalled computer.
6. **Results.** The declared correction was defined before this analysis: `poolc.CORRECTIONS` in release 4.4.2 (2026-11-02); the build started it at 14:58:24; the corrected lock was written at 17:10:38, before Stage E. Both analyses are reported side by side (`V44_locked_vs_corrected.csv`). The locked analysis (`reference/v4.4.0`, `results/locked_v440`) is not overwritten.

   | Analysis | H1, EEGNet-DANN FT - ZS | H2, master ensemble CausalTTEA - static |
   |---|---|---|
   | v4.4.0, locked (K 8, N 160 / K 7, N 140) | +0.49 pp [+0.08, +0.90], p 0.0082, rejected | +0.90 pp [+0.38, +1.41], p 0.0003, rejected |
   | 4.4.2, corrected (K 8, N 164 / K 7, N 144) | +0.30 pp [-0.10, +0.70], p 0.0742, not rejected | +0.96 pp [+0.45, +1.47], not tested (H1 not rejected), descriptive |

   - Zhou2020's mean H1 contrast went from +0.62 pp (n 16) to -0.94 pp (n 20).
   - H1 without Zhou2020 (sensitivity, not a test): +0.47 pp [+0.03, +0.91].
7. **Repository (user).** The project is in a private GitHub repository, tag v4.4.2. `.gitattributes` holds `* -text` (no line-ending conversion, so file hashes stay as they are). `.gitignore` keeps out data/, __pycache__/, *.zip, run.log and warnings.log. Both files are now part of the release.

### Technical fixes

Each fix is a technical fix (plan section 10) and cannot change the numbers of an included dataset.

- **Unit markers survive a moved project folder** (`stages.py`, `main.py`).
  - A marker now also lists its output files by name (`file_names`).
  - A listed path that does not exist is looked up by its file name in `results/tables/subject_level`, where every unit writes its outputs. Older markers (absolute paths only) are read the same way. Markers are never rewritten.
  - The unit key and its computation are unchanged; `stages.py` is not a core module.
  - Every unit now says why it was computed rather than reloaded, in the column `Reason` of `logs/unit_timings.csv` and in the marker (`computed_because`):
    - no marker;
    - marker key differs (and whether the config hash changed);
    - outputs missing (with the first missing file);
    - marker unreadable;
    - `--fresh`.
  - A marker that exists but cannot be used is announced as `[recompute]`.
  - The run-time section of the report counts the reloaded and computed units and their reasons. This applies to reports written by later runs; the 4.4.2 report is not rewritten.
- **The declared correction is decided on the manifest as found** (`poolc.correction_gate`, before the build writes anything).
  - **Locked manifest:** its content gives e7651fe14ccc and it holds the locked Zhou2020 checkpoint. The correction starts, and `data/v44_manifest_v440.json` is now a byte copy of the file as found (before 4.4.3 it was copied after the build had already rewritten the file).
  - **A manifest that records the correction** (started, done or not needed) is left alone.
  - **No earlier build of the dataset:** the build records "not needed". The analysis reads only corrections that are "done", so it is unaffected.
  - **Any other state stops the build (exit 2) with an explicit message, and no file is changed.** This covers an earlier build of the dataset in a manifest that is not the locked one, as the draft left it, and a manifest whose content does not give its recorded hash. The message names the locked hash, the hash found, the checkpoints, the traces found, and how to restore the locked manifest. Before 4.4.3 such a manifest was passed over without a word, and `v44_manifest_v440.json` was not written.
- **The data-environment check knows the environment it ran in** (`poolc.env_check_due`, `--recheck-env`).
  - A passed check now records a fingerprint:
    - Python and package versions;
    - the MOABB commit;
    - the Windows build number (not `platform.platform()`, which Python 3.11 labels "Windows-10" and Python 3.13 "Windows-11" on the same build);
    - a hash of the computer's name, never the name itself.
  - The check is repeated when any of these differs, or with `--recheck-env`. The earlier record is kept in `env_check_history`.
  - A passed record without a fingerprint (all records before 4.4.3, including the current manifest) is not repeated, but every build prints an explicit warning that names `--recheck-env`.
  - `env_check` is not part of the manifest hash, so a repeated check changes neither the manifest hash nor the lock.
- **Environment locks.**
  - `requirements_analysis_lock.txt` holds the exact versions recorded by the 2026-11-08 run. `requirements_data_env_lock.txt` holds the versions recorded in the manifest, with MOABB from the archive of the pinned commit.
  - `tools/freeze_environment.py` writes the complete package list of either environment to `docs/environments/` and prints every difference from the lock file.
  - The analysis run notes package versions that differ from the lock file (in `provenance.json`, `lock_differences`). The note does not stop the run: Stage V decides.
  - README: "Installing from scratch (Windows)".
  - Not covered by the lock files: psutil, joblib and, in the analysis environment, pymatreader (the run did not record them), and the dependencies the pinned packages pull in. The freeze tool writes them down.
- **OneDrive** (`main.py`). Every run prints an explicit warning when the project, data, results or cache folder lies inside OneDrive. The run continues. `RUNTIME["project_in_onedrive"]` records it in `provenance.json`.
- **Git.** `.gitattributes` (`* -text`) and `.gitignore` (data/, __pycache__/, *.zip, run.log, warnings.log) are part of the release.
- **Tests.**
  - New: `tests/test_release_443.py` covers markers after a move, the correction gate in all four states, the data-environment fingerprint, the OneDrive warning and the lock files.
  - `tests/run_synthetic_v44.py` now moves the whole project folder after the second run and checks that every finished unit is reloaded by file name and none is computed. This is the 2026-11-08 situation end to end.
  - `test_release_442.py` accepts release 4.4.3; its core and config hash checks are unchanged.
  - In `test_poolc_build.py`, the simulated 4.4.0 build runs without a declared correction, as 4.4.0 had none.
- **Release number** 4.4.3 (`code/release.py`).

## v4.5.0 (Part A: returning users; plan docs/DEV_PLAN_V45.md, 2026-11-08)

**What it is.** A development study of one question: for a subject who comes back for a second session, how much accuracy is lost, how much does online alignment recover, and does the subject's own earlier labelled session (carry-over) beat or match 20 new labels. Session 2 of Lee2019_MI, BNCI2014_001 and Stieger2021 (N up to 123).

**Unchanged (checked at the start of every run).** The v4.1 pipeline, the v4.3.1 system files, `CONFIG["V43"]`, `CONFIG["V44"]`, and `config.py` and `data_io.py` byte for byte (release 4.4.0). The release number lives in `code/release.py` (4.5.0). The v4.5 settings hash is 5d0f96f47ce0 and the plan hash is 36e8cd48db94 (`code/v45_settings.py`).

### Build (data environment, `--v45-build`)
- `session2.py` builds session 2 with exactly the steps of the session-1 build, one subject at a time, and deletes the downloaded files after each subject.
- **Fail-closed rules S1-S5.** S1: the first session read now must reproduce the session-1 checkpoint for every subject (trial count, labels, at most 0.001 SD). S2: a subject without a second session is recorded; more than 10% stops the build. S3: trial counts against the modal count, fewer than 60 trials or one class only is excluded, more than 10% stops. S4: session 2 must be at least as long as the session-1 samples. S5: a manifest with SHA-256 per file and the plan and settings hashes.
- Exit codes: 0 complete, 1 unfinished (run again), 2 stopped by a rule.

### Analysis (analysis environment, `python code/main.py`)
- `cross_session.py`: one unit per dataset and replicate. It runs the frozen evaluation of session 1, then the six session-2 arms (ZS_Static, ZS_CTTEA, FT_New, Carry, Carry_CTTEA, Carry_FT_New) for FBCSP, TS-LDA, EEGNet-DANN and the equal-weight mean ensemble. Each session is aligned by its own reference. The carry-over code reproduces the v4.1 personalisation exactly when the labelled set is the 20 calibration trials (test_cross_session.py).
- `analysis45.py`: subject-level contrasts X1-X7, the recovery ratio, decision rules D1-D6, the selection rule for v4.6. Dataset-stratified percentile bootstrap (B = 10000, seed 4501), unadjusted 95% intervals. No test, no alpha.
- `report45.py`: the report `results/reports/V45_REPORT.md`, three figures, runtime consistency checks (every number in the report text is formatted from the tables).
- `run45.py`: units, collection, the frozen-system check and the lock (a changed manifest, plan or settings is refused; a changed session-2 file is refused by its SHA-256).
- `main.py`: `--v45-build`; the default mode is now the v4.5 study; `--v44` keeps the v4.4 modes.

### Tests
- New: `test_cross_session.py`, `test_session2_builder.py`, `run_synthetic_v45.py`. `test_frozen.py` also checks the v4.5 hashes and that no frozen module imports a v4.5 module.

### Not in this release
- Part B (TSMNet with our own causal version, EEG-SimpleConv) is declared in the plan (section 9) and comes after Part A is reported.
- The real MOABB / NEMAR / GigaDB services and the real session-2 data were not available where the code was written. The build and the evaluation were tested on fake MOABB datasets and synthetic EEG only.

## v4.4.2 (declared correction of Zhou2020; plan section 10; 2026-11-02, after the locked v4.4.0 analysis)

**Why.**
- **Interrupted download.** In the v4.4.0 build the Zhou2020 download (NEMAR nm000237, 860 files, 77.1 GB) was interrupted during subject 4.
- **MOABB trusted the partial copy.** At the pinned commit, MOABB trusts any NEMAR copy that holds data when the deposit cannot name a subject's files. After the restart, subjects 4-20 were read from whatever runs were on the disk.
- **Evidence.** The deposit has 6 runs (120 left/right trials) in the first session of each checked subject. The build got 100, 60, 80, 79, 60 and 100 trials for six included subjects. Four subjects (S8, S14, S16, S19) were excluded with 20-40 trials.
- **Which subjects are right.** Only S1-S3 were certainly read from a complete copy.
- **The tests themselves.** The locked tests were reproduced exactly from the subject tables. The defect is in the data of one of the eight datasets, not in the analysis.

**Principle.** The locked v4.4.0 analysis stays as it is and is reported unchanged. The corrected analysis is a declared deviation (plan section 10), reported next to it. Every other dataset must be exactly the locked build. The plan (8d3c7986f04d), `CONFIG["V44"]` (238077c4800b) and the v4.3.1 system are unchanged.

### Build (data environment, `--v44-build`)
- **Declared correction (`poolc.CORRECTIONS`).** Zhou2020 is rebuilt once, and only while the manifest still holds the locked build: the same checkpoint SHA-256 as `reference/v4.4.0/v44_manifest.json`, manifest e7651fe14ccc.
  - **Before the rebuild:** a copy of that manifest is kept as `data/v44_manifest_v440.json`. The locked checkpoint moves to `data/checkpoints/locked_v440/` (the rebuilt one has the same file name).
  - **Record:** the correction is written into the manifest (`corrections`). A later run never starts it again.
- **NEMAR copy check (`STORE_CHECK`, Zhou2020).** It runs before anything is read, for every Zhou2020 build, not only this correction.
  - The copy is completed with MOABB's `nemar_sourcedata_dl` for the whole tree. nemar-py downloads only the missing files, about 25-30 GB here.
  - Every file of the deposit's `sourcedata_provenance.json` must then be present, with its recorded size where the list gives one (the log says how many sizes were checked).
  - **Fails closed:** a failed or incomplete download stops the build (exit 1, run again) and nothing is read.
- **Per-subject audit (Zhou2020).** It is data-driven: the expected runs come from the deposit's list, not from fixed numbers.
  - **Before reading:** a subject folder left by an earlier build is removed when its first session differs from the deposit's, and MOABB places it again from the checked copy.
  - **After reading:**
    - the first session folder must be `session_1`;
    - its run files must be the deposit's (SHA-256 checked);
    - MOABB must have returned epochs from every run (its loader skips a run it cannot read).
  - **Failure:** the build stops (exit 2). The subject is neither saved nor excluded.
  - **Record:** the result is kept per subject in the manifest (`file_audit`).
- **Clean-up.** At the end of Zhou2020 its NEMAR copy is deleted, including the partial copy that 4.4.0 left on the disk.

### Analysis (analysis environment, `python code/main.py`)
- **Correction check.** The corrected manifest is accepted only if every dataset other than the declared correction equals the locked build (status, stratum, reason, subjects, checkpoint SHA-256: everything the manifest hash covers). Otherwise the run stops.
- **The locked records stay.**
  - `results/logs/v44_lock.json` and `data/v44_pools.json` stay as they are.
  - The corrected evaluation gets its own lock (`results/logs/v44_lock_v442.json`) and pools (`data/v44_pools_v442.json`, order audit recomputed), each written once.
- **Units.** Only Zhou2020's units are computed, under new unit names (`..._v442`). The locked units, their markers and their subject-level outputs stay, and the other seven datasets are reloaded.
- **Archive.** Before the V44 tables are overwritten, the locked analysis' tables, report, figures and records are copied to `results/locked_v440/`.
- **Report.**
  - The header names the deviation and both locks.
  - Section 1 adds "Locked v4.4.0 analysis next to the corrected analysis": Zhou2020 before and after, and the H1/H2 rows of both analyses.
  - One sentence says whether the decisions agree. If they differ, it says the conclusion is not robust to the correction.
  - New tables `V44_locked_vs_corrected.csv` and `V44_correction_datasets.csv`.
- **Reference.** `reference/v4.4.0/` holds the locked manifest, lock, pools, tests, per-dataset outcomes, sensitivity rows and report, copied unchanged from the v4.4.0 results.

### Unchanged on purpose
- **`config.py` and `data_io.py` are byte-identical to release 4.4.0.** Both are part of the key of every finished unit (`stages.CORE_MODULES`): one changed byte would make all 25 units of the locked run count as unfinished.
  - The release number therefore moved to `code/release.py`, which sets `config.CODE_RELEASE` at start; `config.py` still reads "4.4.0".
  - The run-level metadata the audit needs is captured in `poolc.subject_arrays` instead of `data_io`.
  - **Checked against the locked run's markers:** the unit keys computed by this release equal all 25 markers of the v4.4.0 run (logs/stage_markers in its results). With the reviewed draft, none of the 25 matched.

### Not taken from the draft 4.4.2 that was reviewed
The draft is in no release. It was reviewed and replaced because:
- **Ineffective completeness check.** It read MOABB's metadata of all sessions, and MOABB numbers sessions by position. A subject missing 2 of its 6 first-session runs passed the check.
- **Repeated rebuild.** The rebuild started whenever Zhou2020 had fewer than 20 subjects. Any later build with an excluded subject would have wiped and rebuilt it again.
- **Lock bypass.** From "4.4.2" on, any manifest was accepted and the lock rewritten.
- **Failures swallowed.**
  - The store completion called a function nemar-py does not have, and a positional `download()` call that fails.
  - Failures were silenced, and a missing provenance file counted as "ok".
- **Locked results overwritten.** Locked markers were deleted and the locked tables overwritten. The promised side-by-side report was not implemented.
- **Unit cache invalidated.** `config.py` and `data_io.py` were changed, so every locked unit would have been recomputed (0 of 25 unit keys matched the locked markers).
- **Claim written before the fact.** Its records said "20 complete subjects" before the rebuild had run.

### Tests
- **`tests/test_release_442.py`:** the unit keys (core code hash 082256fdf884, config hash 6327a92b59e8) equal the locked run's; the release number is 4.4.2; `reference/v4.4.0` gives its manifest hash and the declared correction names it.
- **`tests/test_poolc_build.py`:**
  - **Zhou2020 stand-in.** It reproduces MOABB's behaviour at the pinned commit: a copy that cannot name a subject's files, trusted once it holds data; positional session numbers; skipped unreadable runs.
  - **Test 6, the correction.** A build from an incomplete copy (80/120/40 trials, S3 read from session_2) is corrected once into 12 × 120 audited trials.
    - The locked checkpoint is kept, Kumar2024 is untouched, and a stale subject folder is replaced.
    - No subject comes from the upstream archive, and a second run changes nothing.
    - The analysis refuses any other change.
  - **Test 7, fail-closed.** A failed or incomplete download reads nothing (exit 1). A skipped run stops the build (exit 2) without saving or excluding the subject.
- **`tests/run_synthetic_v44.py`, corrected analysis.**
  - Locked lock and pools unchanged, and only the corrected units computed.
  - Corrected tests recomputed; locked tests equal to the reference; locked tables archived; report side by side.
  - A second run reloads everything, and other changes are refused.

## v4.4.1 (technical fix of the pool c build; 2026-10-30, during the first real build)

Plan section 10 allows technical fixes to downloads and file handling that cannot change an included dataset's numbers. This release has only such fixes. The plan (8d3c7986f04d), `CONFIG["V44"]` (238077c4800b) and the v4.3.1 system are unchanged; every rule of section 3 is applied as before. Only `code/poolc.py` (and its tests) changed.

**Why.** The first real build (code release 4.4.0) showed two problems:
- **Zhou2020 downloaded 77 GB for every subject.** Its NEMAR deposit records no subject for its files, so MOABB fetches the whole `sourcedata/` tree (860 files, 77.1 GB) whichever subject is asked for. Release 4.4.0 deleted each subject's downloads after the subject (plan 3.5), so every subject downloaded the same 77 GB again: about 2 h per subject, about 40 h for the dataset.
- **Ma2022's error was hidden.** The log said only "Could not download NEMAR dataset nm000288"; MOABB keeps the real cause as a chained exception, which was not printed. On 2026-10-30 NEMAR's dataset list (data.nemar.org) does not contain nm000288, while the neighbouring deposits answer normally. The cause is on the data host, not in this code.

### Changed
- **Files that serve every subject are kept until the dataset's last subject, then deleted.**
  - Zhou2020 is declared so. Any other dataset switches to this by itself when one subject's download is larger than max(5 GB, 4 × its expected size per subject); the log says so.
  - At the end of such a dataset (built or excluded), the code deletes the kept files and every file written since the candidate started inside the same top-level folder (for a NEMAR store, `NEMAR/<deposit id>`), so the part of an interrupted download is deleted too. Other deposits are not touched.
  - **Disk.** Zhou2020 needs about 93 GB free before its download (77 GB plus a margin). MOABB then links each subject's files from that copy, or copies them where a link is not possible (up to about 77 GB more). The build stops cleanly if space runs short, as before.
  - This is the per-archive rule that plan 3.5 states for Kumar2024, applied to a NEMAR deposit that behaves like one archive. Which files are read, and how, is unchanged, so the numbers cannot change.
- **Error causes are shown.** A failure prints the error with its chained causes (up to 4); the full traceback goes to `results/logs/poolc_build.log`.
- **Probe failures under an earlier code release are kept for the record but not counted.** The "build failed" rule (first subject fails in 2 runs) counts runs under the current code release only. For Ma2022 this means 2 runs under 4.4.1. If NEMAR still does not serve nm000288, it is then excluded as "build failed", as the rule says. The second run takes about a minute.
- **Time left.** A subject that included the shared download is left out of the time-left estimate, which otherwise showed about 2,000 min for Zhou2020.
  - Download sizes for this estimate and for the switch above count only new data.
  - MOABB places each Zhou2020 subject's files as hard links to the kept copy; such a link is not counted.
- **Data-environment check, missing reference.** A v4.2 checkpoint missing from `data/checkpoints` is now an error to fix (README step 2), with the reason on the screen, and the next run checks again. Before, it was reported as a failed check with no reason on the screen. A real difference in the data still stops the build.
- **Results zip:** `ProjectEEG_v4.4.1_results.zip` (the name follows the code release).

### Tests
- `tests/test_poolc_build.py`:
  - **Zhou2020 stand-in:** downloads its whole deposit at once; it must be downloaded once, survive an interruption (Ctrl+C) half-way, and be deleted at the end with the partial file, while another deposit's file survives.
  - **Automatic switch:** a discovered stand-in switches to keeping its files by itself, at its second subject.
  - **Hard links:** the stand-ins hard-link each subject's files from the kept copy, as MOABB does. Later subjects count for the time left; a version that counted the links as downloads fails this test.
  - **Error causes and probe counting:** causes are shown, and a failure under 4.4.0 is not counted.
  - **Missing reference:** a missing reference is an error, not a failure.

## v4.4.0 (confirmatory study on pool c; 2026-10-30, after the v4.3.1 results)

A new study. Its plan, `docs/CONFIRMATORY_PLAN_V44.md` (hash 8d3c7986f04d), was written after the v4.3.1 results and before any pool c data were downloaded. Its hash and the hash of `CONFIG["V44"]` (238077c4800b) are checked at every start of the build and of the analysis.

**What it tests** (from D1-D4 of v4.3.1):
- **H1:** EEGNet-DANN FT - ZS > 0 (protocol S).
- **H2:** master ensemble ZS-CausalTTEA - ZS-static > 0 (protocol C), only if H1 is rejected.
- **Test:** one-sided sign-flip tests of the mean of dataset means, α 0.025 each, fixed sequence.

**What did not change.**
- The v4.3.1 system: `models.py` (4a0e30aa80), `evaluation.py` (b62ffe4362, with the v4.1 file underneath), `ensemble.py` (4f573d21d4), `online_alignment.py` and `dev_evaluation.py`.
- The pipeline settings (d0bfcb768391) and `CONFIG["V43"]` (0231d8cd75c6). All are checked at start.
- Every pool c unit is the v4.3.1 unit function `dev_evaluation.dev_unit`.

### New
- **Two environments.**
  - Pool c is built in a data environment with MOABB pinned to commit `bed9f0fa1b9c4d3f71c7f2ddb22e4e44383211b5` (develop, 2026-10-29) and MNE 1.13.
  - The analysis environment is the v4.3.1 one and reads the npz files only.
  - `requirements_data_env.txt` installs the data environment.
- **`poolc.py` (`--v44-build`).**
  - **Environment check:** commit and MNE version.
  - **Data-environment check:** subjects 1-2 of Weibo2014 and Brandl2020 rebuilt and compared with the v4.2 checkpoints, before any pool c download.
  - **Discovery:** the declared candidates plus MOABB's dataset search at the pinned commit; declared exclusions with reasons.
  - **Probe:** at least 11 grid channels with C3/Cz/C4, at least 60 trials.
  - **Event audit:** shared onsets, and the trial count in the declared range.
  - **Trial-duration rule:** from annotation durations that vary, or from end-of-trial markers.
  - **Build:** subject by subject; each subject's downloaded files are deleted after it is built (Kumar2024 after its last subject); resumable.
  - **Manifest:** with SHA-256.
- **`confirm44.py` (default run).**
  - Manifest and SHA-256 check, the H2 set from the order audit (written once), Stage V, the lock.
  - The evaluation units, H1/H2, sensitivity analyses, descriptive analyses with the v4.3 analysis code, and the development comparison with `reference/v4.3.1`.
- **`report44.py`:** report and figures (FigP1 tests by dataset, FigP2 label value of every system).
- **`dev_stages.analyses` and `lateralisation_table`** take the pools and the table names as arguments; with the defaults they are the v4.3 functions unchanged.
- **Modes.** `python code/main.py` now runs v4.4; `--v43` runs the v4.3 study (finished).
- **Tests.**
  - `tests/test_poolc_build.py`, with fake MOABB/MNE in `tests/fake_moabb44.py`: every rule, audit, deletion, resume and stop.
  - `tests/run_synthetic_v44.py`: the analysis end to end, the lock, and the tests recomputed.

### Found while building v4.4 (before any pool c download)
- **MOABB develop requires MNE ≥ 1.13**, and the v4.2/v4.3 environment has MNE 1.12.1. This is why there are two environments, and why the data-environment check compares rebuilt v4.2 subjects before pool c is built.
- **Zhou2020's channel names now come from the authors' documentation in MOABB** (readme and `MI_dataset.py` of the original deposit). This meets the v4.3 condition for admitting it.
- **Forenzo2024 was removed from MOABB** (continuous pursuit). **Wang2026's loader drops trials shorter than 5 s**, so it is a declared exclusion.
- **Several candidates have only 11 grid channels** (32-channel caps): Kumar2024, Ma2022, Batista2022, Farabbi2020 and Leeuwis2021. The sensitivity analysis without them was declared in the v4.3 decisions.

## v4.3.1 (repair release of the v4.3 development study; 2026-10-29, after the v4.3.0 run)

**Why.** In the v4.3.0 run, scikit-learn 1.7.2 `log_loss` stopped 5 Dreyer2023 folds (replicate 2 folds 1 and 4; replicate 3 folds 1, 3 and 4). The error was "y_prob contains values greater than 1: 1.0000000119208867": rounding in the EEGNet-DANN probabilities gave a value just above 1. For those folds the frozen function lost every EEGNet-DANN-based model, and so the master ensemble and the protocol C rows.

**Governance.** The completed v4.3.1 run governs decisions D1-D4. This was decided by the user on 2026-10-29, after the v4.3.0 run and before the v4.3.1 run. The v4.3.0 run as it was made is kept in `reference/v4.3.0` and reported next to v4.3.1; it is not used for the decisions.

**What changed.**
- **`evaluation.py`** (caca4f2b24 -> b62ffe4362). A new function `_clip_proba` clips probabilities to [0, 1] before `log_loss`. It is used in `_composite` and at the three `log_loss` calls of `optimize_ensemble_weights_inner_cv`.
  - Values inside [0, 1] are returned unchanged (same values, same dtype). So every score that v4.1-v4.3.0 computed stays the same.
  - `config.frozen_pipeline_check()` now checks `evaluation.py` twice: the file against b62ffe4362, and the file with the clip undone against the v4.1 hash caca4f2b24. So the clip is verifiably the only change to the v4.1 file.
- **`ensemble.py`.** The user's v4.3.0 patch (below) is kept verbatim.
- **Comparison stage H-C.** It compares every row of the v4.3.0 run with this run: S rows, new S rows, protocol C, budget, master weights and gate.
  - The result is written to `H_v430_comparison.csv`.
  - Expected: every v4.3.0 row identical, plus new rows only in Dreyer2023 replicates 2-3.
- **Report.**
  - The governance statement.
  - The comparison with v4.3.0.
  - D1-D4 side by side: v4.3.0 as run, and v4.3.1, which governs.
- **Results zip:** `ProjectEEG_v4.3.1_results.zip`.
- **Tests.**
  - `tests/test_probability_clip.py`.
  - `tests/test_v430_comparison.py`.
  - `tests/test_frozen.py` checks the two `evaluation.py` hashes.

**What did not change.**
- `models.py` (4a0e30aa80) and the pipeline settings (d0bfcb768391).
- `docs/DEVELOPMENT_PLAN.md` (c70cecbf5a04) and `CONFIG["V43"]` (0231d8cd75c6).
- The config hash (e7e05a211535).
- The EEGNet weight cache key, which does not include `evaluation.py` or `config.py`. So the v4.3.1 run reads every EEGNet training from the cache, including those of the 5 folds: both models of a fold were trained before the error.

## Record: v4.3.0 code release 4.3.0-local
The v4.3.0 run was completed with code release 4.3.0 plus one local change by the user in `code/ensemble.py`, function `mix`. The change was made after the first attempt stopped in the master-ensemble fits (Yang2025 replicate 3, protocol C: the same probability error). The file hash changed to 4f573d21d4. The line

```
    return out
```

became

```
    out = np.clip(out, 0.0, 1.0)
    out = out / out.sum(axis=-1, keepdims=True)
    return out
```

All v4.3.0 results were computed with this change (`results/logs/provenance.json` of that run). v4.3.1 keeps it verbatim.

## v4.3.0 (development study; 2026-10-29, after the v4.2 results)

A new study, not a change of v4.2. Its plan is `docs/DEVELOPMENT_PLAN.md` (hash c70cecbf5a04), written before any v4.3 result. It is checked by hash at every start, together with `CONFIG["V43"]` (0231d8cd75c6).

**What did not change.**
- `models.py` and `evaluation.py`: byte-identical to v4.1 (4a0e30aa80, caca4f2b24).
- The pipeline settings: d0bfcb768391.
- The v4.2 plan and its settings: b4f2516e0009, d1755fa0c118.
- `python code/main.py --v42` still rebuilds the v4.2 report.

### New
- **Default mode: the v4.3 development study.**
  - Stages: O (data checks, audits, pools), V (verification as in v4.2), H (one unit per dataset and replicate), then the reproduction check, analyses, decisions D1-D4, figures, report and zip.
  - `--check-data` now checks the 12 datasets of pools a and b, and the v4.2 SHA-256 of the five former held-out files.
- **The five v4.1 models are computed by the frozen function.** `dev_evaluation.py` calls `evaluation.evaluate_cross_subject` exactly as v4.1 Stage B and C-1 did.
  - Pass-through wrappers record the fitted models and predictions; everything new is computed afterwards from that record.
  - So the EEGNet weight cache of v4.1/v4.2 is reused, and the rows can be compared with `reference/` (reproduction check).
- **New code.**
  - **`online_alignment.py`.** Protocol C (strict causal split) and CausalTTEA: the running reference uses the v4.1 alignment function. Classical models are re-personalised per trial; for EEGNet-DANN the head is fine-tuned once and the deep-feature LDA head is redone per trial.
  - **`ensemble.py`.** The master ensemble: label-free ZS weights; FT weights shrunk towards subject Brier weights, with λ chosen by leave-one-subject-out inner validation.
  - **Safety gate.** Leave-one-out over the calibration trials.
  - **Calibration budget.** 10/20/40 calibration trials on a fixed evaluation set.
  - **Simplified EEGNet-DANN.** Single scale, without the squeeze-and-excitation block and without the prototype loss.
- **`order_audit.py`.**
  - The trial-order audit: O1 is a review of the MOABB 1.7.2 loaders; O2 is a Wald-Wolfowitz runs test per subject.
  - The Forenzo2023 event audit (F1/F2), on subject 1 downloaded with MOABB and deleted afterwards, or read from `--forenzo-dir`.
  - The pools are written once to `data/v43_pools.json`.
- **Tests.**
  - `tests/test_online_alignment.py`: static equivalence with v4.1, causality, independence from the calibration labels, causal split.
  - `tests/test_ensemble_and_audit.py`.
  - `tests/run_synthetic_v43.py` (smoke and full configuration).
  - `tests/test_frozen.py` now also checks the v4.3 hashes.

### Found while building v4.3 (stated in the plan before any v4.3 result)
- **Trial order.**
  - The MOABB 1.7.2 loaders store Cho2017 class-blocked: all left-hand trials, then all right-hand trials.
  - They store Brandl2020's feedback trials grouped by distraction condition.
  - A raw-data rebuild cannot recover the recording order of either, so the planned "data layer v2" rebuild was replaced by the order audit.
- **Forenzo2023 labels.** The dataset description gives target 1 = right and 2 = left. MOABB 1.7.2 (and its development branch on 2026-10-28) maps 1 to left_hand.
  - The v4.2 data agree: Forenzo2023 is the only dataset with a negative mean calibration mu lateralisation (-0.46 dB).
  - No accuracy measure depends on the label direction, so the labels are kept as stored.
  - This is worth reporting to MOABB.
- **A transductive step in v4.1 TS-LDA.** The tangent-space features of a test subject are rescaled by their mean norm over all of the subject's trials passed together: calibration and evaluation trials, without labels (ITSA rescaling).
  - So the v4.1 and v4.2 TS-LDA results, ZS and FT alike, use one scale per band estimated from the unlabelled evaluation trials. This changes nothing in their Δ comparisons, which use the same features in both arms.
  - Protocol C uses the causal version in both of its TS-LDA arms.

### Record: v4.2 code release 4.2.2-local
The v4.2 run was completed with code release 4.2.2 plus one local change by the user in `code/heldout_disk.py`, function `weibo_place`. The file hash changed from 2587fb0486 to 0d1bbc30ca. The condition

```
elif f.startswith(prefix) and not any(f.startswith(o) for o in others):
```

became

```
elif f == f"subject_{int(sub)}.mat" or (f.startswith(prefix) and not any(f.startswith(o) for o in others)):
```

because MOABB's NEMAR copy of Weibo2014 holds `subject_<n>.mat` files, not the original archive names. The 4.2.2 adapter had assumed the archive names (my error); one probe run failed under 4.2.2 without consequence. All other code files equal the shipped 4.2.2. v4.3 ships the corrected file.

## v4.2.2 (disk-aware held-out preparation; 2026-10-28, after the second v4.2 run stopped)

This is the same study as before:
- `docs/CONFIRMATORY_PLAN.md` (b4f2516e0009), the held-out rules and test settings (d1755fa0c118) and the frozen pipeline (d0bfcb768391) are unchanged;
- `models.py` and `evaluation.py` are unchanged;
- no held-out dataset has been evaluated, and no lock file exists.

Only the preparation of the held-out data changed, plus `tools/clean_heldout_downloads.py`. The synthetic end-to-end test gives the same subject scores as releases 4.2.0 and 4.2.1 (SHA b5785be7d74e51d3).

### What happened in the second run (code release 4.2.1, 2026-10-28)
- **Stage V passed again.** All rows were equal within 1e-9; the largest difference was 1.1e-16.
- **Stage H stopped after 0.4 min.** 12 GB were free in `C:\Users\aydin\mne_data`, and Forenzo2023 needed about 12 GB. The roughly 300 GB downloaded by the first run were still on disk.
- **Weibo2014 was refused.** Harvard Dataverse answered "403 Forbidden" to both download attempts of its first subject. Under 4.2.1 this counted as one failing run.

### Changes
- **Disk inventory at the start of Stage H.** For every development dataset and held-out candidate it shows whether its checkpoint (.npz) exists, how much raw data it has on disk (hard-linked files counted once) and what happens to that data.
- **Raw data of finished candidates are deleted.** This happens at the start and as soon as each candidate becomes final (included or excluded). Never touched:
  - development datasets;
  - folders that cannot be attributed to a candidate;
  - anything at all with `--keep-raw`.

  Stieger2021's NEMAR copy is deleted at once, because its loader downloads with pooch and never reads the store.
- **One candidate after the other.** Each candidate goes through probe, build and deletion of its raw data before the next one starts. Candidates with raw data already on disk go first.
  - A candidate that does not fit on the disk is postponed until the others have freed space.
  - The run stops only if nothing more fits; a stop for disk space never counts as a failure.
  - Each candidate's eligibility depends only on its own files, so the order changes no rule outcome.
- **Files already on disk are used.**
  - **Local NEMAR store.** Files in it are used through MOABB's own store lookup. The download provider stays 'upstream', so nothing is prefetched.
  - **Yang2025.** Its 65.6 GB archive is used in place: a subject's files are extracted (CRC-checked), read and deleted, one subject at a time, instead of extracting all 62 subjects × 3 sessions at once. Only the first session's files are extracted, which is the only session the pipeline uses (plan section 2); the epochs are therefore the same as with MOABB's full extraction. If the archive has no first session for a subject, all of that subject's files are extracted. The partial extraction left by the first run is deleted, because a file truncated by the full disk cannot be trusted.
  - **Interrupted extractions.** An extraction of a per-subject ZIP (Forenzo2023, Zhou2020) left by an interrupted attempt is deleted before the subject is read. MOABB would otherwise use it as it is.
- **Per-subject deletion is extended.** It now also covers:
  - per-subject ZIP datasets (everything created while the subject was read);
  - the hard-linked copies of a subject's files in the NEMAR store.
- **NEMAR mirror when the original repository refuses.** On HTTP 401, 403, 404 or 429, the candidate's files come from MOABB's NEMAR mirror from then on.
  - MOABB documents the NEMAR `sourcedata` as the original files, byte-identical, and nemar checks their SHA-256. It was MOABB's default route in the first run.
  - A deposit that cannot select one subject is fetched whole only if it is at most 20 GB (or is the dataset's single archive) and fits on the disk.
  - For Weibo2014, the subject's file is placed where MOABB's loader expects it (`subject_<n>.mat`, matched by the same file-name prefixes the loader uses).
  - The route is recorded per candidate in the manifest (`download_route`).
- **`tools/clean_heldout_downloads.py`.** It prints the inventory and deletes only the raw data of finished candidates. With `--development` it also offers the raw data of development datasets whose checkpoint exists. 4.2.1's version deleted the downloads of all candidates, including the reusable ones.
- **Smaller fixes.**
  - The main MNE data folder is chosen deterministically (MNE_DATA, otherwise `~/mne_data`).
  - In the smoke test, the Stage V difference is labelled as expected.
- **Tests.** `tests/test_heldout_disk.py` covers on fake MOABB modules:
  - the inventory;
  - deletion at the start and per candidate;
  - development and unknown folders left untouched;
  - order and postponing;
  - reuse of the store;
  - Weibo2014 through the NEMAR mirror after a 403;
  - Yang2025 from its stored archive (first sessions only, truncated extraction replaced);
  - a stale Forenzo2023 extraction redone;
  - `--keep-raw`.

  A separate check continued a 4.2.1 state with 4.2.2.

### Deviation from docs/CONFIRMATORY_PLAN.md, declared before any held-out evaluation
- **The rule.** The two-run rule for probe failures (introduced in 4.2.1) now counts failures within one code release only. Failures under an earlier release are kept in the candidate's state (`probe_failed_history`) and logged, but not counted.
- **Why.** A new release changes how files are downloaded, so an earlier failure says nothing about whether the data can be read. Weibo2014's 4.2.1 failure was a refused download, which the NEMAR route of 4.2.2 addresses. 4.2.1 handled the 4.2.0 failures in the same way.
- **Why it is outcome-blind.** No classification result exists at this point.

## v4.2.1 (bug-fix release of the held-out preparation; 2026-10-28, after the first v4.2 run stopped)

The study is the same v4.2 study: `docs/CONFIRMATORY_PLAN.md` (hash b4f2516e0009), the held-out rules and test settings (d1755fa0c118), the frozen pipeline (d0bfcb768391), `models.py` and `evaluation.py` are unchanged, and the run still reports `ProjectEEG 4.2`. Only the code that downloads and prepares the held-out datasets changed. No held-out dataset had been evaluated, and no lock file existed, when these changes were made. The code release is printed in the banner and recorded in `provenance.json` and in the report.

### What happened in the first run (code release 4.2.0, 2026-10-27)
- **Stage V passed.** The BNCI2014_001 recomputation equalled the v4.1 result in all 45 rows (largest difference 1.1e-16).
- **Stage H stopped after 521.7 min** with `OSError: [Errno 28] No space left on device`. 317 GB had been free at the start.
  - **Cause 1.** MOABB 1.7.2 downloads with its 'auto' provider by default. Before the original download, this provider mirrors files of the dataset from the NEMAR store into `mne_data\NEMAR` (thousands of files for one probe subject).
  - **Cause 2.** The probe of Yang2025, a single 65.6 GB archive, tried three subjects, and the archive was fetched again for each of them.
- **Probe results that stand.** They are recorded in `data/heldout_manifest.json` and are not repeated:
  - GrosseWentrup2009: 0 grid channels;
  - HefmiIch2025 and Kumar2024: 11 grid channels each;
  - Wairagkar2018: 3 grid channels;
  - Chang2025: 20 left/right trials in its first session;
  - GuttmannFlury2025_ME and GuttmannFlury2025_MI: 40 trials each;
  - Wang2026: 0 trials.
- **Probes passed:** Stieger2021 (21 grid channels, 148 trials) and Brandl2020 (21 grid channels, 504 trials). Their probe subjects are kept and their builds continue.
- **Probes failed:**
  - Weibo2014, Yang2025 and Zhou2020: "no EEG channel names could be read"; the underlying error was not logged.
  - Forenzo2023: `FileExistsError [WinError 183]` while MOABB renamed a downloaded file.
  - These four are probed again. Their 4.2.0 failures are not counted towards the build-failed rule.

### Changes
- **Download provider.** The held-out build sets `MOABB_DOWNLOAD_PROVIDER=upstream`, only inside the run. With it, every dataset comes from its original repository, subject by subject. The provider is recorded in the manifest.
- **Renames on Windows.** MOABB's downloaders rename files with `os.rename`, which on Windows fails when the target already exists. During the build such a rename replaces the target, as it does on Linux and macOS. The original function is restored afterwards.
- **Disk.** Every folder a candidate creates in the MNE data folder is recorded. It is deleted when the candidate is final (included or excluded), unless `--keep-raw` is given.
  - Before each download the free space is checked: at least 10 GB, or 2.5 times the archive plus 5 GB for Yang2025 (about 170 GB).
  - If there is too little, the run stops cleanly with a message, and nothing is counted as a failure.
- **Errors.** The probe now logs the underlying error of a failed subject, instead of "no EEG channel names".
- **Probe retries.** The probe reads the first subject only. It makes 2 attempts per run, and deletes the candidate's partial downloads between them.
- **New tool:** `tools/clean_heldout_downloads.py`. It lists and deletes the download folders of the held-out candidates and the NEMAR store folder in the MNE data folder. Development datasets are never touched.
- **Logs.** Download progress bars are no longer written into `run.log`.
- **Tests.** The held-out builder test covers:
  - a candidate whose loader always fails (error after run 1, excluded after run 2, partial downloads deleted between attempts);
  - the provider setting and its restoration;
  - deletion of the downloads of finished candidates;
  - the stop on low disk space;
  - the rename fix.

  A state left by code release 4.2.0 was continued with 4.2.1 in a separate check:
  - only the unfinished subject was downloaded;
  - included datasets were not downloaded again;
  - 4.2.0 probe failures were not counted.

  The synthetic confirmatory run gives the same subject scores as with 4.2.0 (SHA b5785be7d74e51d3).

### Deviation from docs/CONFIRMATORY_PLAN.md, declared before any held-out evaluation
- **What the plan says.** Section 3 step 3 probes "the first subject that loads". Step 4 excludes a subject as "build failed" after 4 attempts over at least 2 runs.
- **What 4.2.1 does.** It probes the first subject in MOABB's list only. If that subject cannot be loaded in 2 runs (2 attempts each, so 4 attempts over 2 runs), the candidate is excluded as "build failed", rather than moving on to its next subject. The manifest gives the last error.
- **Why.** In the first run, Weibo2014, Yang2025 and Zhou2020 failed on each of their first three subjects, which points to the loader rather than to one subject. For Yang2025, every further subject meant another 65.6 GB download.
- **Why it is outcome-blind.** The decision uses only whether files can be read; no classification result exists at this point.
- **Scope.** It affects only candidates whose first subject keeps failing to load.

## v4.2 (confirmatory held-out study; 2026-10-26, after the v4.1 results)

The evaluation pipeline is unchanged. `models.py` and `evaluation.py` are byte-identical to v4.1, and the settings that determine the per-subject scores have the v4.1 hash; all of this is checked at the start of every run. What is new is the held-out study and the tools around it. Everything below was decided after the v4.1 results were seen and before any held-out data were downloaded.

### Confirmatory study (docs/CONFIRMATORY_PLAN.md, frozen by hash)
- Primary test, chosen by a power simulation from the v4.1 estimates (`docs/power_simulation.py`):
  - fixed sequence H1 FBCSP -> H2 Ensemble FBCSP+DANN -> H3 TS-LDA -> H4 Ensemble FBCSP+TS+DANN -> H5 EEGNet-DANN (order: v4.1 Core-5 standardised effect);
  - each hypothesis is a one-sided subject-level sign-flip test at α = 0.025 of the mean of the held-out dataset means of Δ;
  - Δ of a subject is averaged over 3 cross-validation replicates.
- The random-effects analysis (DerSimonian-Laird with HKSJ) is secondary in v4.2, because with 2-4 held-out datasets its power is 0.0-0.6 even at the development effect. Every other secondary analysis is listed in the plan.
- Held-out eligibility (ANALYSIS_PLAN section 6) is applied mechanically by `code/heldout.py` in five steps: metadata, declared practical exclusions, a probe of the first subject (channels, trial count), build, and the subject/dataset rules. The result is written to `data/heldout_manifest.json`, with the SHA-256 of every checkpoint.
  - Added in v4.2: the rule 'motor imagery' excludes Schirrmeister2017, whose trials are executed movements.
  - Added in v4.2: besides the 12 candidates listed in v4.1, MOABB's dataset search is used, so that every eligible dataset of the installed MOABB is considered. Development datasets, their subsets and their aliases are left out.
- Stage V: before any held-out evaluation, BNCI2014_001 is recomputed with the EEGNet weight cache off and compared with the v4.1 result in `reference/v4.1/`; the run stops if they differ.
- Stage G: one unit per held-out dataset and replicate, run in parallel workers like the v4.1 stages. A lock file fixes the manifest and the plan when the evaluation starts.
- New report (`ProjectEEG_v4.2_confirmatory_report.txt`), figures FigG1 and FigG2, and tables G_*.csv and V_verification.csv.

### Correction to v4.1 (after results; secondary analysis B-3 only)
- **What was wrong.** The Satterthwaite df of the subject-level REML model used the observed information of the variance parameters. With 5-7 datasets and a flat REML likelihood the df fell below 1, and the code clipped it to 1. This affected Core-5 FBCSP and Ensemble FBCSP+DANN and five rows of the All-7 scenarios (three in All-7, two in All-7 without Liu2024), and gave LME CIs such as -2.85 to +5.66 pp.
- **The fix.** v4.2 uses the expected (Fisher) information, in closed form: the REML likelihood splits into a within-dataset chi-square part and the REML likelihood of the dataset means. For a balanced design the df is exactly k − 1, which is a new test. Core-5 FBCSP: df 2.97, CI +0.33 to +2.48. The observed-information df is still reported, and the null calibration includes both versions.
- **Where to find it.** The corrected v4.1 tables are in `reference/v4.1/B3_*_corrected.csv` and section 6 of the v4.2 report.
- **What it does not change.** B-1, the primary analysis, and every other v4.1 table are unaffected.

### Engineering
- The MOABB build steps of v3.5 were split into helper functions (`data_io._probe_channels`, `_channel_permutation`, `_moabb_subject_arrays`), so the held-out build uses exactly the development preprocessing.
  - The v3.5 build kept the probe subject's raw data in memory for the whole build; this is fixed.
  - Checkpoint files are written atomically.
- The held-out build is resumable per subject. Downloaded files are deleted per subject once its epochs are saved (`--keep-raw` keeps them). A file that several subjects use, such as Brandl2020's montage, is kept until the dataset is finished.
  - Network errors are retried.
  - Missing reader packages are named with the install command, and are checked at the start.
- Stieger2021: only the first session is downloaded (MOABB `sessions=[1]`), about 39 GB instead of roughly 400 GB for all 7-11 sessions.
- Parallel workers report the peak memory of every unit.
- `--fresh` no longer deletes the held-out build state.
- `--development` runs the v4.1 development stages with this code. The default command runs the v4.2 study.
- Tests:
  - expected-information df (exact k − 1 in balanced designs; stable where the observed-information df collapses);
  - the sign-flip test against exact enumeration, and its type-I error;
  - fixed sequence;
  - the held-out build on fake MNE/MOABB modules (eligibility steps, no re-download, resume, retries, channel order, first session, window, manifest, lock);
  - the v4.2 flow end to end on synthetic data: 1 and 3 workers give identical tables, and decisions follow the rule;
  - frozen hashes.

## v4.1 (development run with protocol corrections; replaces the v4.0 run, which never produced results)

v4.0 was only run up to its data check, so no v4.x result existed when these changes were made. Details and the reasons are in `docs/ANALYSIS_PLAN.md`.

### Changes that affect results
- Nested inner validation that reproduces the outer protocol: the CSP filters, the tangent-space reference and a separate inner EEGNet-DANN are trained without the inner-validation subjects, and these subjects are aligned with their own calibration trials only. Up to v4.0 they had trained all three and were aligned with all of their trials, so the tuning saw them as known subjects (this mostly inflated the deep model's validation scores and therefore its ensemble weight). Costs one extra EEGNet training per fold (on about 80% of the data); in total the run trains 260 EEGNet models and reuses 56 (v4.0 design: about 185 trained).
- One FBCSP definition (4 CSP components per band) in every stage; v4.0 Stages C-E used 6. C-2 references are now the Stage B models, checked subject by subject (`C2_reference_check.csv`).
- Ablated EEGNet backbones (C-2) and the EEGNet without GRL (E, E-4) reuse the adaptation settings of the full EEGNet-DANN of the same fold or pair, so only the ablated component differs (v4.0 tuned each separately).
- C-1 is now repeated cross-validation of the full pipeline (all five models, new subject partition and new seeds per replicate; replicate 0 = Stage B) instead of three seeds with fixed folds and a fixed-weight ensemble.
- Descriptive per-subject covariates come from the calibration trials only (zero-shot calibration accuracy, mu/beta lateralisation). The old ERD columns (all trials, partly EEG-aligned data) are removed.

### New analyses (secondary or exploratory; the primary analysis is unchanged)
- B-1: 95% prediction interval for a new dataset; reading of each CI against a 2 pp smallest effect of interest and the largest average gain the CI allows; sensitivity scenario without the six PhysionetMI recording-anomaly subjects.
- B-5: ROC-AUC and Brier score of ZS and FT, pooled like B-1 (threshold re-centring vs better class separation).
- B-6 (exploratory): who gains from calibration (calibration-trial covariates, no evaluation trial used).
- C-1 summary: SD of the dataset-mean Δ across replicates versus the B-1 standard error.
- EEGNet training-loss curves and a convergence table (diagnostic only).
- Per-fold hyper-parameters and ensemble weights (`B_fold_hyperparameters.csv`).
- Stage R: reproducibility check inside the run (BNCI2014_001 recomputed with the weight cache off).
- `--check-heldout`: which candidate held-out datasets the installed MOABB provides (metadata only, no download).
- Report: the zero-shot definition is stated precisely (EA uses the 20 calibration trials, unlabelled), a statement on the development status of the evidence opens the report, and the analysis-plan hash is printed.

### Speed and workflow (no change to what is computed)
- Parallel execution of the long stage units (`--workers N`, automatic by default from CPU count and free memory, at most 4); every unit seeds itself, and each worker uses the same 4 threads as a sequential run. Sequential and 3-worker runs give bitwise identical tables (synthetic test). Units start longest first; units that can reuse earlier EEGNet trainings wait for them. A unit that runs out of memory in a worker is retried in the main process. One log per unit in `results/logs/units/`; progress lines show the estimated remaining time.
- No band-pass filtering at load time (the unused ERD summary was recomputed on every load: about 7 minutes per run); the data inventory reads only file headers (seconds instead of about 2 minutes); the last two datasets read stay in memory (read-only).
- Covariance caches: Stages C and D reuse the Stage B cache (v4.0 used a different key and filtered again); keys use a hash of the full EEG array; files are written atomically.
- Cache folder outside OneDrive when the project is inside OneDrive (`%LOCALAPPDATA%\ProjectEEG\cache`; `--cache-dir` to choose).
- The run ends by writing `ProjectEEG_v4.1_results.zip` next to the results folder (the file to send back).
- `tools/import_checkpoints.py SRC --move` moves the data from the v4.0 folder in seconds.

### Tests
- `tests/test_no_leakage.py`: replacing a test subject's evaluation trials by noise changes nothing decided before it is scored; inner-validation subjects never train the extractors or the inner EEGNet.
- `tests/run_synthetic_pipeline.py --workers N --default-config --n-sub 20`: full configuration in parallel, resume, C-2 = Stage B, R = Stage B.

### Considered and not adopted
See `docs/ANALYSIS_PLAN.md` section 7 (leave-one-subject-out, more EEGNet epochs, removing PhysionetMI subjects from the primary set, 2 pp or LME as decision rule, trial-level or Bayesian models).

## v4.0 (clean re-run of the v3.5 protocol)

### What stays the same
- The five models, their training, inner-CV hyper-parameter selection, the 20-trial calibration and the evaluation split.
- All settings that affect results (CONFIG values are identical to v3.5; only non-result keys were removed or renamed).
- The primary analysis: DL + HKSJ meta-analysis of Δ, Holm over 5 models, Core-5 primary, All-7 co-reported.
- The data: the v3.4/v3.5 checkpoint files are read unchanged (same file names and hashes).

### Run and project organisation
- New folder layout: `code/`, `data/checkpoints/`, `data/cache/`, `results/{reports,tables,figures,logs}/`, `tools/`, `tests/`, `docs/`.
- One entry point with modes: `--check-data`, `--smoke`, full run, `--fresh`, `--report-only`.
- Clean run: v4.0 never reads v3.x result tables or caches; everything is recomputed from the EEG checkpoints.
- No downloads or re-preprocessing unless `--allow-download` is given (v3.5 automatically tried to download missing subjects of Dreyer2023 and Lee2019_MI).
- The legacy-preprocessing control condition is skipped with a message if its checkpoint is missing (v3.5 would have rebuilt it with the MOABB pipeline under the 'legacy' label).
- Read-only provenance: v3.5 initialised a git repository and created tags automatically; v4.0 only records `git describe` if the folder is already a repository.
- Resumable: long stages are split into units (dataset, transfer pair, condition). A finished unit leaves a marker keyed on the config hash and the hash of the code it depends on; re-running the same command continues an interrupted run with identical results.
- Timing log per stage and per unit (`results/logs/stage_timings.csv`, `unit_timings.csv`), environment and config dumps (`provenance.json`, `config_used.json`, `requirements_used.txt`).
- `verify_reproducibility.py` no longer re-runs the whole pipeline; it repeats one dataset twice and compares it with the main run (5-15 min).
- Plain names everywhere: TS-LDA (was TangentSpace-LDA), Ensemble FBCSP+DANN, Ensemble FBCSP+TS+DANN (was Tri-Ensemble (All 3)), Stage titles without marketing words.

### Speed (none of these changes what is computed; tests in `tests/test_equivalence.py`, `tests/test_model_cache_logic.py`)
- EEGNet weight reuse inside a run: an identical training (same data, labels, domains, settings, code, torch version, threads and RNG state) is done once. Stages C, D and E-4 repeat about 30 trainings of Stage B and E; these are now loaded. The RNG state after training is stored and restored, so the rest of the run is unchanged. `--no-model-cache` disables it.
- AdaptiveLDAClassifier: one Cholesky factor of the covariance serves all solves against it (LAPACK potrf/potrs; bit-identical to `scipy.linalg.solve(assume_a="pos")`). The gain is small (matrices are at most 140 × 140).
- Deep feature extraction: same batches as before, as tensor slices under `torch.inference_mode()` instead of a DataLoader (small gain).
- Inner CV: ANOVA F-scores computed once per fold instead of once per candidate k (identical selected features).
- 'Swapped' control: donor probabilities in one matrix product instead of a Python loop (equal up to floating-point summation order).
- The v3.6 Stage G-4 (calibration gating in cross-dataset transfer) needed a second training of all source models; in v4.0 the gates are computed in the Stage E pass.

### Analyses
- v3.6 Stage G analyses are now regular stages: G-1 -> B-3 (subject-level REML model + null calibration), G-2 -> B-4 (minP, serial gatekeeping), G-3 -> C-3 (TS-LDA adaptation variants, computed inside Stage B on the same folds instead of a replication), G-4 -> E-3 (regime split + exploratory gating, subject-level).
- New exploratory variant in C-3: three-model ensemble with per-subject weights from the zero-shot Brier score on the calibration trials (within-dataset analogue of the v3.6 cross-dataset gate).
- B-2 null for '>2 pp loss': exact sign-symmetric null conditional on each subject's changed predictions (v3.5 assumed a fixed 4.5% change rate). Needs the discordant-trial counts, which Stage B now stores.
- C-2 pooled CIs: subject-level stratified bootstrap over the pooled subjects (v3.5 combined per-dataset CIs and, when paired columns were missing, used an approximate CI; that fallback is removed).
- Stage E: the cosine between the source and the fine-tuned EEGNet-DANN head is recorded per subject as a diagnostic (`E_subject_rows.csv`).

### Report and figures
- Every number is read from a table cell; every sentence that quotes numbers is checked by an assert; conclusions (significant / not significant, CI above / below / includes 0) are chosen from the data, so the wording cannot contradict the tables.
- Removed: hard-coded historical numbers (v2.24/v3.3 accuracies), fixed claims about specific pairs, the '±Seed SD (~0.28 pp)' band and fixed axis limits in the figures.
- Fixed: pluralisation ("1 subjects"), the fixed-tail audit sentence (computed per dataset; v3.5 claimed every Dreyer2023 subject has 240 trials).
- Figures redrawn with one fixed colour per model (colour-blind-checked palette) and marker shapes; seven figures (meta-analysis, calibration curve, subject scatter, ablations, cross-dataset, exploratory variants, preprocessing control).

### Considered and not adopted
- Adaptive L2-SP gate inside the primary EEGNet-DANN fine-tuning: it would change a primary model after its results were seen. The closely related head-decoupling gate is evaluated as an exploratory rule in E-3 instead.
- Trial-precision weighting of subjects in the subject-level model: it changes the question from 'average subject' to 'average trial', gives datasets with long sessions (Dreyer2023, Cho2017) most of the weight, and treats measurement noise as the only between-subject variation. The heteroscedastic REML model of B-3 already gives each dataset its own residual variance.
- Gatekeeping p-values in the B-1 primary table: gatekeeping was proposed after the v3.5 results; it is reported in B-4 as a sensitivity analysis only.

## v3.6 (Stage G addendum)
Post-hoc sensitivity and exploratory analyses on the cached v3.5 results; see `docs/archive/PROPOSAL_REVIEW_STAGE_G.md`.
