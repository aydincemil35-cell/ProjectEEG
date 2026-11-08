# Changelog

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
