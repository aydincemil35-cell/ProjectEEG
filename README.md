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

## Where the project stands (v4.4, code release 4.4.3)

**v4.1 (development) and v4.2 (confirmatory, 5 new datasets, 162 subjects).**
- The labels of 20 calibration trials improved every model by less than 2 pp.
- The pre-registered test for FBCSP did not reject: +0.43 pp [-0.10, +0.96], one-sided p = 0.0547.
- The choice of model changed accuracy far more: 6.3 pp on average within a dataset.

**v4.3 (development study on the datasets used so far; code release 4.3.1 governs).** By fixed rules it chose the system and the one hypothesis that v4.4 tests:
- **Online alignment (CausalTTEA) joins the system.** On 287 subjects, ZS-CausalTTEA beat static ZS by +0.97 pp for the master ensemble (HKSJ lower bound +0.11).
- **Calibration labels and online alignment were worth about the same.** C4 for the master ensemble was -0.18 pp.
- **EEGNet-DANN had the most robust label value:** +0.63 pp, prediction-interval lower bound +0.07.
- **The full network and the safety gate are kept.**

**v4.4 is the confirmatory study of that choice on datasets never used (pool c)** (`docs/CONFIRMATORY_PLAN_V44.md`, frozen before any pool c download).
- **H1 (primary):** the 20 calibration labels improve EEGNet-DANN (FT - ZS > 0).
- **H2:** online alignment improves the master ensemble without labels (C2 > 0). It is tested only if H1 is rejected.
- **Data.** Pool c comes from MOABB's development version, pinned to one commit, because the candidates are not in MOABB 1.7.2. It is therefore built in a separate Python environment (the data environment). The evaluation runs in the v4.3.1 environment and reads the built files only.

**The locked v4.4.0 analysis (2026-11-01; `reference/v4.4.0`).** Both hypotheses were rejected; both gains are smaller than the 2 pp threshold.
- **H1:** +0.49 pp [+0.08, +0.90], K = 8, N = 160, one-sided p = 0.0082.
- **H2:** +0.90 pp [+0.38, +1.41], K = 7, N = 140, p = 0.0003.
- **Data defect found afterwards:** Zhou2020 had been read from an incomplete download.
- **Release 4.4.2 corrects it as a declared deviation (plan section 10).** Zhou2020 is rebuilt from a checked copy and its evaluation is rerun. The report shows the locked and the corrected tests side by side, and the locked analysis stays as it is (see `docs/CHANGELOG.md`).

**The corrected analysis (release 4.4.2, run 2026-11-08).** Zhou2020 has 20 subjects and 2425 trials instead of 16 and 1705.
- **H1:** +0.30 pp [-0.10, +0.70], one-sided p = 0.0742: not rejected.
- **H2:** not tested, because H1 was not rejected; descriptive +0.96 pp [+0.45, +1.47].
- The seven other datasets gave exactly the locked numbers (largest difference 0.0).
- Both analyses are reported. The locked one is not overwritten.

**Release 4.4.3** adds technical fixes only: no rule, test, unit key or result changes (`docs/CHANGELOG.md`).

Read in this order:
- `docs/CONFIRMATORY_PLAN_V44.md`: candidates, rules, audits, hypotheses and tests;
- `docs/CHANGELOG.md`: what changed since v4.3.1;
- `docs/METHODS.md`: what every stage computes.

## Folder layout

```
ProjectEEG_v4.4/
├── code/
│   ├── main.py               entry point (run this)
│   ├── config.py             every setting; hashes of the frozen pipeline, system and plans (as in 4.4.0)
│   ├── release.py            the code release number (4.4.3; config.py stays byte-identical to 4.4.0)
│   ├── poolc.py              v4.4 pool c build (data environment): checks, discovery, probe, audits, build  (new)
│   ├── confirm44.py          v4.4 evaluation (analysis environment): manifest, H2 set, units, tests        (new)
│   ├── report44.py           v4.4 report and figures                                                      (new)
│   ├── dev_evaluation.py, online_alignment.py, ensemble.py   the v4.3.1 system (unchanged, checked at start)
│   ├── models.py, evaluation.py   v4.1 code; evaluation.py adds only the 4.3.1 probability clip (checked at start)
│   ├── dev_stages.py, dev_report.py, order_audit.py   v4.3 (kept; --v43)
│   ├── confirmatory.py, report_confirmatory.py, heldout.py, heldout_disk.py   v4.2 (kept; --v42)
│   └── data_io.py, stages.py, stats.py, parallel.py, figures.py, report.py
├── data/checkpoints/         preprocessed EEG files (earlier datasets and, after the build, pool c)
├── reference/                earlier result tables (v4.1, v4.2, v4.3.0, v4.3.1) and the locked v4.4.0 analysis
├── results/                  filled by the runs
├── tools/                    import_checkpoints.py, clean_heldout_downloads.py, freeze_environment.py (4.4.3)
├── tests/
├── docs/                     CONFIRMATORY_PLAN_V44.md, DEVELOPMENT_PLAN.md (v4.3), CONFIRMATORY_PLAN.md (v4.2),
│                             ANALYSIS_PLAN.md (v4.1), METHODS.md, CHANGELOG.md, ROADMAP.md
├── requirements_analysis_lock.txt   the analysis environment, exact versions (4.4.3)
├── requirements_data_env_lock.txt   the data environment, exact versions (4.4.3)
├── requirements.txt, requirements_data_env.txt   the loose lists of earlier releases
├── .gitattributes, .gitignore       git: files are stored byte for byte; data, caches, zips and run logs stay out
└── README.md
```

## Updating to 4.4.3 (nothing is run again)

Release 4.4.3 changes no result, so neither the build nor the analysis needs to run again.

| Step | Command (Anaconda Prompt) | Time |
|---|---|---|
| 1. Unpack over the existing folder | from `C:\Projeler`: `tar -xf ProjectEEG_v4.4.3.zip` | seconds |
| 2. Check | `cd ProjectEEG_v4.4`, `conda activate base`, then `python tests/test_frozen.py`, `python tests/test_release_442.py` and `python tests/test_release_443.py` | about 1 min |
| 3. Record the analysis environment | `python tools/freeze_environment.py analysis` | seconds |
| 4. Record the data environment | `conda activate eeg_data`, then `python tools/freeze_environment.py data` | seconds |

- **Step 1.** It replaces the code and the documents and leaves `data` and `results` as they are.
- **Steps 3-4.** They write `docs/environments/` (complete package lists) and print any version that differs from the lock files. Send that folder back (or commit it).
- **The next `--v44-build`** will print a warning: the data-environment check passed before 4.4.3, so it has no record of the environment it ran in. Nothing needs to be done unless the environment changed; then add `--recheck-env`.

## Installing from scratch (Windows)

The project folder must be outside OneDrive, for example `C:\Projeler\ProjectEEG_v4.4`. Every run prints a warning if a project folder is inside OneDrive (4.4.3).

1. **Analysis environment.** Install Anaconda Distribution 2025.12-2 (64-bit). Then, in the Anaconda Prompt:
   - `conda activate base`
   - `python -m pip install -r requirements_analysis_lock.txt` (the exact versions of the 2026-11-08 run; torch comes from the PyTorch CPU index named in the file)
2. **Data environment** (only for `--v44-build` and, in v4.5, `--v45-build`):
   - `conda create -n eeg_data python=3.11.18 -y`
   - `conda activate eeg_data`
   - `python -m pip install -r requirements_data_env_lock.txt` (MOABB from GitHub's archive of the pinned commit; no git needed)
3. **Data.** Copy `data\checkpoints` from the backup into the project (or `python tools/import_checkpoints.py "<backup>\data\checkpoints" --move`). Copy `data\v44_manifest.json` and `data\v44_pools.json` as well.
4. **Check.** In `base`: `python tests/test_frozen.py`, `python tests/test_release_442.py`, `python tests/test_release_443.py`, then `python code/main.py --check-data`.
5. **Record.** `python tools/freeze_environment.py analysis` in `base` and `python tools/freeze_environment.py data` in `eeg_data`.

What the lock files cannot hold: packages that the run did not record (psutil, joblib, and in the analysis environment pymatreader) and every dependency these packages pull in. Step 5 writes them down.

**Git.** `.gitattributes` holds `* -text`: git stores every file byte for byte and never converts line endings. `.gitignore` keeps `data/`, `__pycache__/`, zips, `run.log` and `warnings.log` out of the repository. `results/` is not ignored.

## The 4.4.2 correction (after the locked v4.4.0 analysis)

Release 4.4.2 rebuilds Zhou2020 and evaluates it next to the locked analysis (see `docs/CHANGELOG.md`). The other datasets, the locked lock and the locked results are kept as they are.

| Step | Command (Windows command prompt) | Time |
|---|---|---|
| 1. Unpack over the existing folder | from the folder that contains `ProjectEEG_v4.4`: `tar -xf ProjectEEG_v4.4.2.zip` | seconds |
| 2. Rebuild Zhou2020 (data environment) | `cd ProjectEEG_v4.4`, `conda activate eeg_data`, `python code/main.py --v44-build` | about 1 h: the missing ~25-30 GB of the NEMAR copy, then 20 subjects |
| 3. Corrected analysis (analysis environment) | `conda activate base`, `python code/main.py` | about 20-30 min: only Zhou2020's units are computed |

- **Step 1.** It replaces the code and leaves `data` and `results` as they are. Keep the partial NEMAR copy in `C:\Users\aydin\mne_data\NEMAR\nm000237`; it shortens the download. It is deleted at the end of step 2.
- **Step 2.** It completes and checks the copy before anything is read, then audits every subject (first session, every run). It ends with "pool c complete".
  - If it stops with "STOP (download)", run it again.
  - If it stops with "STOP (audit)", send `results\logs\poolc_build.log` and `data\v44_manifest.json`.
  - Disk: about 93 GB free before the download.
- **Step 3.** It checks that every other dataset is exactly the locked build, then writes the corrected lock and pools.
  - It computes only Zhou2020 (the seven other datasets are reloaded from the locked run).
  - The report adds the locked and the corrected tests side by side.
  - Send back `ProjectEEG_v4.4.2_results.zip`.

## Running v4.4 (Windows command prompt)

Start from the folder that contains `ProjectEEG_v4.3` and the zip.

| Step | Command | Time |
|---|---|---|
| 1. Unpack | `tar -xf ProjectEEG_v4.4.zip` then `cd ProjectEEG_v4.4` | seconds |
| 2. Move the data | `python tools/import_checkpoints.py "..\ProjectEEG_v4.3\data\checkpoints" --move` | seconds |
| 3. Create the data environment (once) | see "Installing from scratch", step 2 | about 5 min |
| 4. Build pool c (data environment) | `conda activate eeg_data`, then `python code/main.py --v44-build` | about 3-5 h, mostly downloads |
| 5. Smoke test (analysis environment, optional) | `python code/main.py --smoke` | about 10-20 min |
| 6. The study (analysis environment) | `python code/main.py` | about 4-8 h with 1 worker |

- **Step 2.** The run needs:
  - BNCI2014_001 (Stage V);
  - Weibo2014 and Brandl2020 (the data-environment check compares with them).

  The other files may come along; they are not used.
- **Step 3.** `requirements_data_env_lock.txt` installs MOABB at the pinned commit from GitHub (no git needed) together with MNE 1.13.2. Your usual environment stays as it is: it remains the analysis environment.
- **Step 4.**
  1. **Checks.** It checks the MOABB commit and the MNE version, and stops if they differ.
  2. **Data-environment check.** It rebuilds subjects 1-2 of Weibo2014 and Brandl2020 (about 2 GB, deleted afterwards). They must equal the v4.2 checkpoints; otherwise it stops before any pool c download. From 4.4.3 it records the environment it ran in and repeats itself when the Python or package versions, the MOABB commit, the Windows build or the computer differ; `--recheck-env` repeats it on request.
  3. **The candidates,** one after the other: probe, audits, build, delete the raw files.
     - About 105 GB are downloaded in total. Most datasets are deleted subject by subject.
     - Kumar2024 (one archive) and Zhou2020 are kept until their last subject. NEMAR holds Zhou2020 as one 77 GB set of files for all subjects, so Zhou2020 needs about 93 GB free at once.
     - Everything is deleted at the end of its dataset.
     - Every step is resumable: start the same command again.
  4. **The manifest.** It ends with "pool c complete" and writes `data/v44_manifest.json`.
- **Step 5.** It runs every analysis step on development datasets as stand-ins, in `results_smoke/`. Its numbers mean nothing.
- **Step 6.**
  1. It checks the code, the plans and the manifest with the SHA-256 of every pool c file.
  2. It fixes the H2 set from the trial order, once.
  3. It runs Stage V (about 3 min).
  4. It writes the lock.
  5. It evaluates every pool c dataset with 3 replicates (the stress stratum with 1). EEGNet is trained new for pool c, so this is the long part.
  6. It runs the tests and writes the report and the results zip.

  It is resumable: start the same command again.

**If step 4 stops:**
- **Disk:** free space and start it again.
- **A download error:** start it again; a candidate whose first subject fails in two runs is excluded as "build failed", as in v4.2.
- **The data-environment check or the environment:** send `results\logs\poolc_build.log` and `data\v44_manifest.json`.

Options:
- `--workers N`;
- `--report-only`;
- `--keep-raw`: keep the pool c downloads;
- `--continue-on-difference`: only after asking me;
- `--v43`, `--v42`: rebuild the earlier reports;
- `--check-data`: the manifest and the pool c files;
- `--recheck-env` (with `--v44-build`): repeat the data-environment check.

## What to send back

**One file:** `ProjectEEG_v<release>_results.zip` (for example `ProjectEEG_v4.4.2_results.zip`), written next to the `results` folder at the end of step 6. It holds:
- the report `reports/ProjectEEG_v4.4_confirmatory_report.txt`;
- the tables `V44_*.csv`;
- the figures and the logs (including `poolc_build.log`, `v44_manifest.json` and `v44_pools.json`).

It holds no EEG data.

**If a step stops with an error, send:**
- `results\logs\run.log`;
- `results\logs\poolc_build.log`;
- `data\v44_manifest.json`.
