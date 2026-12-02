> **Run manual.** This is the README of releases 4.4 to 4.7.1, kept as it was when it moved here (the new README is in the
> repository root). It was written for the author's Windows computer: paths such as `C:\Projeler` and
> `D:\ProjectEEG_data` are those of that computer. Where it says "pre-registered", read "pre-specified": the plans were
> frozen and hashed in this repository, not filed with a public registry.

# ProjectEEG

## Why this project exists

I started ProjectEEG to understand how EEG is used in brain-computer interfaces: how motor-imagery signals are recorded, cleaned and turned into decisions by algorithms. The more I learned and implemented, the more I questioned whether all these algorithms are truly meaningful. Many methods are evaluated on one or two small datasets, tuned on the same data they are tested on, and reported as a single accuracy without uncertainty. The project gradually changed from "build a good decoder" into a question about evidence: when a method seems to help, does the gain hold across datasets, subjects and random seeds, and does it hold on data that played no part in developing it?

This shapes everything below:
- an analysis plan fixed before the results;
- the same eligibility rules for every dataset;
- uncertainty and between-dataset differences reported with every number;
- tests that no information from a test subject leaks into training;
- confirmatory runs on datasets never used before.

Small or negative results are reported in the same way as positive ones.

## Where the project stands (v4.7, code release 4.7.1)

**v4.7 tests a zero-label start on datasets this project has never used** (`docs/CONFIRMATORY_PLAN_V47.md`, frozen
2026-11-20 with this release, before any v4.7 data file was downloaded; binding from the first `--v47-build`).
- **Question:** can a user whom the model has never seen start a session with no labelled trials at all?
- **System:** unchanged since v4.6 (equal-weight ensemble of FBCSP, TSMNet and EEGNet-DANN, code frozen as release 4.6.0).
  Every session of an unseen subject is an independent cold start, evaluated exactly as session 1 in v4.6 (`unit46.py`'s
  session-1 path; `code/unit47.py` repeats it and a test shows the probabilities are identical). 10 replicates.
- **H1 (primary, non-inferiority):** ZS_CTTEA - FT_New > -0.5 pp. **H2 (fixed sequence):** ZS_CTTEA - ZS_Static > 0.
  One-sided sign-flip test of the mean of dataset means (the v4.4 test), seeds 4701/4702, alpha 0.025.
- **Data (outside MOABB):** XEnvGraz (OpenNeuro ds007221 1.0.3, 14 subjects, 2 sessions), XEnvHybridGraz (ds007221, 48
  subjects, offline Graz runs, 2 sessions), Ma2022 (figshare version 1, 25 subjects, 5 sessions). New readers
  (`code/loaders47.py`) repeat MOABB's processing step by step; before any v4.7 file is downloaded the build checks that they
  reproduce the BNCI2014_001 checkpoint of subject 1 within 0.001 SD.
- **Not tested here.** The build ran on fake MNE/MOABB modules and fake OpenNeuro/figshare servers, the analysis on
  synthetic EEG with stand-in networks. The loader equivalence check and the smoke test on the user's computer are the first
  runs with real MNE, MOABB and torch.
- **Secondary family** (plan section 7, later sessions of seen subjects): not in this release; reported as "not run".

**v4.6 (finished 2026-11-17, release 4.6.0):** H1 rejected (Carry_CTTEA - FT_New +1.06 pp [+0.53, +1.60], K 6, N 89) and H2
rejected (Carry_CTTEA - ZS_Static +1.88 pp [+1.23, +2.52]); Ma2022 was excluded by the build rule (its MOABB source could
not be downloaded), so K was 6.

## Where the project stood before v4.7 (v4.6, code release 4.6.0)

**v4.6 is the confirmatory test of what v4.5 chose** (`docs/CONFIRMATORY_PLAN_V46.md`, frozen 2026-11-15 before any later
session of pool c and before any of Ma2022 was downloaded).
- **System:** the equal-weight ensemble of FBCSP, TSMNet and EEGNet-DANN (TSMNet frozen exactly as release 4.5.5, with the
  two properties M1 and M2 stated in the plan). **Protocol:** Carry_CTTEA (the subject's labelled session 1 is carried over,
  session 2 uses online alignment and no new label).
- **H1 (primary, non-inferiority):** Carry_CTTEA - FT_New > -0.5 pp. **H2 (fixed sequence):** Carry_CTTEA - ZS_Static > 0.
  One-sided sign-flip test of the mean of dataset means (the v4.4 test), alpha 0.025.
- **Data:** session 2 of the pool c datasets with a documented second day: Kumar2024, Ma2022 (session 1 built new),
  Farabbi2020, Pan2023, Pan2025, Wang2025, Zhou2020 (up to 7 datasets, about 114 subjects). Session 1 is the v4.4 checkpoint.
- **Not tested here** (at release 4.6.0). The build ran on fake MOABB datasets and the analysis on synthetic EEG with
  stand-in networks only.

## Where the project stood before v4.6 (v4.5, code release 4.5.5)

**Before v4.5.**
- v4.1 (development) and v4.2 (confirmatory, 5 new datasets, 162 subjects): the labels of 20 calibration trials improved every model by less than 2 pp; the pre-registered FBCSP test did not reject (+0.43 pp [-0.10, +0.96], one-sided p = 0.0547). The choice of model changed accuracy far more.
- v4.3 (development study, 287 subjects): online alignment (CausalTTEA) joined the system; calibration labels and online alignment were worth about the same.
- v4.4 (confirmatory, pool c): both hypotheses were rejected at the 2 pp threshold (H1 +0.49 pp, H2 +0.90 pp, locked analysis of 2026-11-01); release 4.4.2 corrected an incomplete Zhou2020 download as a declared deviation. Details: `docs/CHANGELOG.md`.

**v4.5 Part A is a development study of returning users** (`docs/DEV_PLAN_V45.md`, plan hash 36e8cd48db94, frozen before any session-2 download). Nothing is tested and there is no alpha: every interval is an unadjusted 95% interval.
- **Question.** For a subject who comes back for a second session, how much accuracy is lost, how much of it does online alignment recover, and does the subject's own earlier labelled session (carry-over) beat or match 20 new labels?
- **System.** The frozen one, unchanged (FBCSP, TS-LDA, EEGNet-DANN and their equal-weight mean). The population models are trained on session 1 of other subjects only. Six arms in session 2: ZS_Static, ZS_CTTEA, FT_New, Carry, Carry_CTTEA, Carry_FT_New.
- **Data.** Session 2 of Lee2019_MI (54 subjects), BNCI2014_001 (9) and Stieger2021 (60): N up to 123, subject level. The build has fail-closed rules S1-S5 (it proves that "session 2" is the second session; nothing is dropped silently).
- **Build status (2026-11-13, release 4.5.2).** Lee2019_MI and BNCI2014_001 are built. Stieger2021 was read for all 60 subjects, but rule S3 stopped the build, because its trial counts vary by design: MOABB drops trials shorter than the 3-s window, and the session-1 checkpoint fails the same test. **Amendment 1** (`docs/DEV_PLAN_V45_AMENDMENT_1.md`, a declared deviation approved on 2026-11-14, written before any session-2 result) replaces the test for such a dataset with a median test. Release 4.5.3 implements it; the build was completed with it on 2026-11-14 (N = 123). Release 4.5.4 adds the fixes of the code review of 2026-11-14 (completeness gate, mid-ranks in the Spearman resamples, recovered-share cell, manifest hash, run-time core-hash check, lock with unit keys); none changes a unit key. Part A was run with 4.5.4 on 2026-11-14 (next bullet).
- **Output.** Contrasts with intervals, decision rules D1-D6, and a recommendation for the v4.6 protocol by a fixed rule (fewest new labels among the arms within 0.5 pp of the best).
- **Part A result (run 2026-11-14, release 4.5.4, locked).** N = 123. For the ensemble, online alignment helped in session 2 (+1.13 pp [+0.66, +1.63]); carry-over with online alignment (Carry_CTTEA) beat using no own data (+1.80 pp [+1.21, +2.39]) and was not worse than 20 new labels (+0.64 pp [+0.12, +1.18]); on average there was no session loss (session 2 was 1.6 pp better than session 1). The selection rule chose Carry_CTTEA (no new labels) for v4.6. Development evidence, no test.
- **Part B** (plan section 9; addendum `docs/DEV_PLAN_V45_PART_B.md`, release 4.5.5): TSMNet (our causal version of its domain normalisation; candidate to replace TS-LDA) and EEG-SimpleConv (control of the EEGNet-DANN architecture), on the same data and arms. A new model may replace a member only if ZS and FT are not worse by more than 0.5 pp in both sessions. `python code/main.py --v45b`. The torch code of Part B was written without torch: `tests/test_partb_torch.py` and the smoke test on the analysis computer are its first runs.
- **Not tested here.** The code was written where MOABB, NEMAR and GigaDB could not be reached and no EEG data was available. The build ran on fake MOABB datasets and the evaluation on synthetic EEG only. The first real run is therefore also the first real test of the build.

Read in this order:
- `docs/CONFIRMATORY_PLAN_V46.md`: the v4.6 confirmatory plan (system, data rules, hypotheses, tests, power);
- `docs/DEV_PLAN_V45.md`: question, data rules, arms, contrasts, statistics, decision rules;
- `docs/DEV_PLAN_V45_AMENDMENT_1.md`: rule S3 for datasets with variable trial counts (declared deviation, 2026-11-14);
- `docs/CHANGELOG.md`: what changed since v4.4.2;
- `docs/METHODS.md`: what every stage computes.

## Folder layout

```
ProjectEEG_v4.5/
├── code/
│   ├── main.py               entry point (run this)
│   ├── config.py             every setting; hashes of the frozen pipeline, system and plans (byte-identical to 4.4.0)
│   ├── release.py            the code release number (4.5.4)
│   ├── v45_settings.py       v4.5 settings, their hash, the plan hash and amendment 1                       (new)
│   ├── session2.py           session-2 build (data environment), manifest, loader with SHA-256 check         (new)
│   ├── cross_session.py      the six arms: carry-over and online alignment across sessions, one unit         (new)
│   ├── analysis45.py         contrasts, bootstrap, decision rules, selection                                 (new)
│   ├── report45.py           report and figures                                                              (new)
│   ├── run45.py              units, collection, frozen-system check, lock                                    (new)
│   ├── dev_evaluation.py, online_alignment.py, ensemble.py   the v4.3.1 system (unchanged, checked at start)
│   ├── models.py, evaluation.py   v4.1 code; evaluation.py adds only the 4.3.1 probability clip (checked at start)
│   ├── poolc.py, confirm44.py, report44.py   v4.4 (kept; --v44)
│   ├── dev_stages.py, dev_report.py, order_audit.py   v4.3 (kept)
│   ├── confirmatory.py, report_confirmatory.py, heldout.py, heldout_disk.py   v4.2 (kept; --v42)
│   └── data_io.py, stages.py, stats.py, parallel.py, figures.py, report.py
├── data/checkpoints/         preprocessed session-1 EEG files; after the build also data/session2/ and v45_manifest.json
├── reference/                earlier result tables (v4.1, v4.2, v4.3.0, v4.3.1) and the locked v4.4.0 analysis
├── results/                  filled by the runs
├── tools/                    import_checkpoints.py, clean_heldout_downloads.py, freeze_environment.py
├── tests/
├── docs/                     DEV_PLAN_V45.md, CONFIRMATORY_PLAN_V44.md, DEVELOPMENT_PLAN.md (v4.3), CONFIRMATORY_PLAN.md (v4.2),
│                             ANALYSIS_PLAN.md (v4.1), METHODS.md, CHANGELOG.md, ROADMAP.md
├── requirements_analysis_lock.txt   the analysis environment, exact versions (4.4.3)
├── requirements_data_env_lock.txt   the data environment, exact versions (4.4.3; MOABB commit bed9f0fa1b9c, MNE 1.13.2)
├── requirements.txt, requirements_data_env.txt   the loose lists of earlier releases
├── .gitattributes, .gitignore       git: files are stored byte for byte; data, caches, zips and run logs stay out
└── README.md
```

## Installing from scratch (Windows)

The project folder must be outside OneDrive, for example `C:\Projeler\ProjectEEG_v4.5`. Every run prints a warning if a project folder is inside OneDrive (4.4.3, carried into 4.5.1).

1. **Analysis environment.** Install Anaconda Distribution 2025.12-2 (64-bit). Then, in the Anaconda Prompt:
   - `conda activate base`
   - `python -m pip install -r requirements_analysis_lock.txt` (the exact versions of the 2026-11-08 run; torch comes from the PyTorch CPU index named in the file)
2. **Data environment** (only for `--v44-build` and, in v4.5, `--v45-build`):
   - `conda create -n eeg_data python=3.11.18 -y`
   - `conda activate eeg_data`
   - `python -m pip install -r requirements_data_env_lock.txt` (MOABB from GitHub's archive of the pinned commit; no git needed)
3. **Data.** Copy `data\checkpoints` from the backup into the project (or `python tools/import_checkpoints.py "<backup>\data\checkpoints" --move`). For v4.5 only the session-1 checkpoints of Lee2019_MI, BNCI2014_001 and Stieger2021 are needed; `--v45-build` adds session 2.
4. **Check.** In `base`: `python tests/test_frozen.py`, `python tests/test_release_442.py`, `python tests/test_release_443.py`, then `python code/main.py --check-data`.
5. **Record.** `python tools/freeze_environment.py analysis` in `base` and `python tools/freeze_environment.py data` in `eeg_data`.

What the lock files cannot hold: packages that the run did not record (psutil, joblib, and in the analysis environment pymatreader) and every dependency these packages pull in. Step 5 writes them down.

**Git.** `.gitattributes` holds `* -text`: git stores every file byte for byte and never converts line endings. `.gitignore` keeps `data/`, `__pycache__/`, zips, `run.log` and `warnings.log` out of the repository. `results/` is not ignored.

## Running v4.7 (release 4.7.1; Windows, Anaconda Prompt)

Use a new folder, so the v4.6 folder stays as it is: unpack `ProjectEEG_v4.7.1.zip` in `C:\Projeler` (it creates
`C:\Projeler\ProjectEEG_v4.7`; over a 4.7.0 folder it replaces the code and keeps `data\` and `results_smoke\`). Nothing in earlier folders is changed. The raw downloads go to `D:\ProjectEEG_data\raw`
(`--raw-dir PATH` for another folder) and are deleted subject by subject; the stored data (under 1 GB, estimate) go to
`data\v47\`.

| Step | Command (Anaconda Prompt) | Time |
|---|---|---|
| 1. Import | `conda activate base`, `cd C:\Projeler\ProjectEEG_v4.7`, then `python code/main.py --v47-import "C:\Projeler\ProjectEEG_v4.6"` | under 1 min |
| 2. Checks | `python tests/test_frozen.py`, `python tests/test_v47_analysis.py`, `python tests/test_v47_loaders.py`, `python tests/test_partb_torch.py` | about 5-10 min |
| 3. Smoke test | `python code/main.py --v47 --smoke` (stand-in data made from the BNCI2014_001 checkpoint; numbers mean nothing) | about 20-60 min (estimate) |
| 4. Build (data environment) | `conda activate eeg_data`, then `python tests/test_py311_syntax.py`, `python tests/test_v47_loaders.py`, `python tests/test_v47_build.py`, then `python code/main.py --v47-build` | about 39 GB of downloads plus reading (not measured) |
| 5. The study | `conda activate base`, then `python code/main.py --v47` | about 15-25 h with 1 worker (estimate from the v4.6 run time per unit, not measured; 90 units) |

- **Step 1** copies the BNCI2014_001 checkpoint (its name must carry the settings hash data_io expects). It is needed by the
  loader equivalence check (step 4), Stage V (step 5) and the smoke test.
- **Step 4:** the three tests check the build code under the data environment's Python (3.11) and packages. The build
  first runs the loader equivalence check (BNCI2014_001 subject 1, through MOABB at the pinned commit; a small
  download of seen data). If it fails, nothing of v4.7 is downloaded and the build stops (exit code 2). Then it saves the
  pinned file lists, checks the release, probes each dataset and builds the subjects one at a time. A rule that stops a
  dataset gives exit code 2 and the others go on; exit code 1 means "not finished, run again". It writes
  `data\v47_manifest.json` and `results\logs\v47_build.log`.
- **Step 5** checks the frozen code and data, runs Stage V, writes the lock, runs the units (datasets x sessions x 10
  replicates; resumable) and stops before any test if anything is incomplete. Send `ProjectEEG_v4.7.1_results.zip` (next to
  the `results` folder).

## Running v4.6 (release 4.6.0; Windows, Anaconda Prompt)

Use a new folder, so the locked v4.4 and v4.5 folders stay as they are: unpack `ProjectEEG_v4.6.0.zip` in `C:\Projeler`
(it creates `C:\Projeler\ProjectEEG_v4.6`). Nothing in the v4.4 or v4.5 folder is changed.

| Step | Command (Anaconda Prompt) | Time |
|---|---|---|
| 1. Import | `conda activate base`, `cd C:\Projeler\ProjectEEG_v4.6`, then `python code/main.py --v46-import "C:\Projeler\ProjectEEG_v4.4" --v46-import "C:\Projeler\ProjectEEG_v4.5"` | about 1 min |
| 2. Checks | `python tests/test_frozen.py`, `python tests/test_v46_analysis.py`, `python tests/test_partb_torch.py` | about 2-5 min |
| 3. Smoke test | `python code/main.py --v46 --smoke` (stand-in session 2 made from the imported session 1; numbers mean nothing) | about 15-30 min (estimate) |
| 4. Build (data environment) | `conda activate eeg_data`, then `python code/main.py --v46-build` | downloads; Zhou2020 needs about 90 GB free at once |
| 5. The study | `conda activate base`, then `python code/main.py --v46` | about 3-6 h (estimate) |

- **Step 1** copies `data\v44_manifest.json` (its hash must be 62ba1f926e96), the six session-1 checkpoints (each with its
  SHA-256) and the BNCI2014_001 checkpoint for Stage V. A file whose hash differs is not copied.
- **Step 4** stops for a dataset when a rule of the plan says so (exit code 2) and goes on with the others; exit code 1 means
  "not finished, run again". It writes `data\v46_manifest.json` and `results\logs\v46_build.log`.
- **Step 5** checks the frozen code and data, runs Stage V, writes the lock, runs 21 units (7 datasets x 3 replicates) and
  stops before any test if anything is incomplete. Send `ProjectEEG_v4.6.0_results.zip` (next to the `results` folder).

## Running v4.5 Part B (release 4.5.5; Windows, Anaconda Prompt)

Part A must be finished in the same folder (`C:\Projeler\ProjectEEG_v4.5`, with `results\logs\v45_lock.json`). Nothing is downloaded and no Part A file is written. Keep `data\cache\models`: the EEGNet-DANN networks of Part A are read from it.

| Step | Command (Anaconda Prompt) | Time |
|---|---|---|
| A. Update the code | `cd C:\Projeler`, then `tar -xf ProjectEEG_v4.5.5.zip` (replaces code, docs and tests; no `data\` or `results\` files) | seconds |
| B. Checks | `conda activate base`, `cd C:\Projeler\ProjectEEG_v4.5`, then `python tests/test_frozen.py`, `python tests/test_release_442.py`, `python tests/test_partb_spd.py`, `python tests/test_partb_torch.py` | about 2-5 min |
| C. Smoke test | `python code/main.py --v45b --smoke` (stand-in data in `results_smoke\`; numbers mean nothing; measures the time per unit) | about 15-30 min (estimate) |
| D. Send | `results_smoke\reports\V45B_REPORT.md` and `results_smoke\logs\run.log` (not the smoke zip: it holds stand-in EEG) | - |
| E. The run (after the smoke test was checked) | `python code/main.py --v45b` | not known before step C |

At the end of step E send `ProjectEEG_v4.5.5_partB_results.zip` (next to the `results` folder). If a step stops, send `results\logs\run.log`.

## Running v4.5 (Windows command prompt)

**Coming from 4.5.3 with the build complete and the smoke test passed (your folder `C:\Projeler\ProjectEEG_v4.5`).** Nothing is downloaded and nothing is rebuilt; the unit keys are those of 4.5.3.

| Step | Command | Time |
|---|---|---|
| A. Update the code | from `C:\Projeler`: `tar -xf ProjectEEG_v4.5.4.zip` (it replaces code, docs and tests; it holds no `data\` or `results\` files) | seconds |
| B. Check (analysis environment) | `conda activate base`, then `python tests/test_frozen.py`, `python tests/test_release_442.py`, `python tests/test_v454_checks.py` | about 1-2 min |
| C. The study | `python code/main.py`. A second smoke test is not needed (4.5.4 changes no unit code); run `python code/main.py --smoke` only if you want to see the new completeness line | about 2.5-6 h (estimate) |

**From scratch.** Start from the folder that contains the zip.

| Step | Command | Time |
|---|---|---|
| 1. Unpack | `tar -xf ProjectEEG_v4.5.4.zip` then `cd ProjectEEG_v4.5` | seconds |
| 2. Session-1 data | copy the contents of your earlier `data\checkpoints` into `ProjectEEG_v4.5\data\checkpoints` (or `python tools/import_checkpoints.py "<old folder>\data\checkpoints" --move`) | seconds |
| 3. Check the files (optional) | `python code/main.py --check-data` | about 1 min |
| 4. Build session 2 (data environment) | `conda activate eeg_data`, then `python code/main.py --v45-build` | about 135 GB of downloads (see below) plus reading: about 5-9 h at 12 MB/s |
| 5. Smoke test (analysis environment) | `conda activate base`, then `python code/main.py --smoke` | about 10-20 min (estimate); prints the time per unit |
| 6. The study (analysis environment) | `python code/main.py` | estimated 3-6 h with 1 worker (9 units); the smoke test gives a better figure |

- **Step 2.** The run needs the session-1 checkpoints of Lee2019_MI, BNCI2014_001 and Stieger2021. Other files may come along; they are not used.
- **Step 4: download.** Sessions 1 and 2 of every subject are downloaded (session 1 again, for rule S1) and deleted after the subject, so the disk never holds more than one subject (at most 1.7 GB) plus a 6 GB margin.
  - Stieger2021: 77.5 GB for all 62 subjects (figshare listing, 2026-11-11; about 75 GB for the 60 subjects of the checkpoint).
  - Lee2019_MI: about 60 GB for 54 subjects (NEMAR's copy is 60.8 GB; GigaDB's files, which MOABB reads, were not measured).
  - BNCI2014_001: under 1 GB.
  - Time is about 135 GB divided by the download speed: about 3 h at 12 MB/s (megabytes), about 25 h at 12 Mbit/s (megabits). Reading the files adds about 1-3 min per subject (estimate, 123 subjects). The servers (figshare, GigaDB) may be slower than the line.
- **Step 4: checks.**
  1. It checks the MOABB commit and the MNE version and stops if they differ.
  2. For every subject it reads the first session and compares it with the session-1 checkpoint (rule S1); only then does it read session 2.
  3. It deletes the downloaded files after each subject. Resumable: start the same command again.
  4. It ends with "Session 2 is complete" and writes `data/v45_manifest.json`.
  - Exit code 1: not finished (download error, disk): run it again. Exit code 2: a rule stopped it; send the files named below.
- **Step 6.**
  1. It checks the frozen system, the plan hash and the manifest (SHA-256 of every session-2 file).
  2. It runs the verification that the frozen pipeline reproduces v4.1 (about 3 min).
  3. It writes the lock, then runs 9 units (3 datasets x 3 replicates). EEGNet-DANN is trained in each unit, so this is the long part.
  4. It writes the contrasts, decisions, the choice for v4.6, figures, report and the results zip.
  - Resumable: start the same command again. Do not use `--continue-on-difference` unless the verification stops and you have asked first.

Options: `--workers N`, `--report-only`, `--check-data`, `--v44` and `--v42` (earlier reports), `--fresh`.

## What to send back

**One file:** `ProjectEEG_v4.5.4_results.zip`, written next to the `results` folder at the end of step 6. It holds the report `reports/V45_REPORT.md`, the tables `V45_*.csv`, the figures `V45_*.png` and the logs (including `v45_build.log`, `v45_manifest.json` and the lock). It holds no EEG data.

**If a step stops with an error, send:**
- `results\logs\run.log`;
- `results\logs\v45_build.log` (step 4);
- `data\v45_manifest.json` (step 4).
