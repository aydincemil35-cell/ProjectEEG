# ProjectEEG

Calibration of motor-imagery brain-computer interfaces (BCIs) on open EEG data: how much do new labelled calibration trials add, and can label-free methods replace them? Three confirmatory tests, each with an analysis plan frozen before its data were downloaded, on public data that played no part in developing the method: 8 datasets in v4.4, the second session of 6 of them in v4.6, and 3 further datasets in v4.7.

**In short.** Twenty new labelled calibration trials added at most about 0.5 percentage points (pp) of balanced accuracy: significant in the locked v4.4 analysis, not significant after a declared data correction. In v4.6 and v4.7, starting without new labels was not worse than recalibrating with 20 of them (in v4.7 only narrowly). Label-free online alignment consistently added about 1 pp. All effects are small (0 to 2 pp at about 60 to 67% balanced accuracy), offline, in healthy adults.

**Status (December 2026).** Single author, not peer reviewed. A preprint is planned for January 2027. The code was written with AI assistance.

## Why this project exists

I started ProjectEEG to understand how EEG is used in brain-computer interfaces: how motor-imagery signals are recorded, cleaned and turned into decisions by algorithms. The more I learned and implemented, the more I questioned whether all these algorithms are truly meaningful. Many methods are evaluated on one or two small datasets, tuned on the same data they are tested on, and reported as a single accuracy without uncertainty. The project gradually changed from "build a good decoder" into a question about evidence: when a method seems to help, does the gain hold across datasets, subjects and random seeds, and does it hold on data that played no part in developing it?

This shapes everything below:
- an analysis plan fixed before the results;
- the same eligibility rules for every dataset;
- uncertainty and between-dataset differences reported with every number;
- tests that no information from a test subject leaks into training;
- confirmatory runs on datasets never used before.

Small or negative results are reported in the same way as positive ones.

## Confirmatory results

Differences in percentage points (pp) of balanced accuracy. Estimate = mean of dataset means with 95% interval; one-sided sign-flip test (100,000 flips), alpha 0.025. K = datasets, N = subjects.

| Test | Question | K / N | Hypothesis (H0 rejected if) | Estimate [95% CI] | p | Result |
|---|---|---|---|---|---|---|
| v4.4, first session, locked analysis (4.4.0) | Do 20 labelled trials improve a model trained on other people? | 8 / 160 | H1: EEGNet-DANN FT - ZS > 0 | +0.49 [+0.08, +0.90] | 0.008 | H0 rejected |
| | | 7 / 140 | H2: ensemble ZS_CTTEA - ZS_Static > 0 | +0.90 [+0.38, +1.41] | 0.0003 | H0 rejected |
| v4.4, corrected analysis (4.4.2, declared deviation) | same | 8 / 164 | H1: as above | +0.30 [-0.10, +0.70] | 0.074 | not rejected |
| | | 7 / 144 | H2: as above | +0.96 [+0.45, +1.47] | - | not tested (descriptive) |
| v4.6, second session | Can a returning user start session 2 with no new labels? | 6 / 89 | H1: Carry_CTTEA - FT_New > -0.5 (non-inferiority) | +1.06 [+0.53, +1.60] | 0.00001 | H0 rejected |
| | | 6 / 89 | H2: Carry_CTTEA - ZS_Static > 0 | +1.88 [+1.23, +2.52] | 0.00001 | H0 rejected |
| v4.7, unseen datasets, every session a cold start, locked analysis (4.7.1) | Can a new user start with no labels at all? | 3 / 87 | H1: ZS_CTTEA - FT_New > -0.5 (non-inferiority) | +0.05 [-0.35, +0.46] | 0.005 | H0 rejected |
| | | 3 / 87 | H2: ZS_CTTEA - ZS_Static > 0 | +1.19 [+0.74, +1.64] | 0.00001 | H0 rejected |
| v4.7, corrected analysis (4.7.2, declared deviation; the confirmatory decision of v4.7) | same | 3 / 87 | H1: as above | +0.00 [-0.39, +0.39] | 0.009 | H0 rejected |
| | | 3 / 87 | H2: as above | +1.08 [+0.64, +1.52] | 0.00001 | H0 rejected |

Terms: ZS = zero-shot, no labels from the user; FT / FT_New = fine-tuning with 20 new labelled trials (10 per class); CTTEA = causal online Euclidean alignment, updated trial by trial without labels; Static = no online alignment; Carry = the user's labelled first session carried over to session 2. In v4.4 the smallest effect of interest was 2 pp; H2 was tested only if H1 was rejected (fixed sequence), and the same holds in v4.6 and v4.7.

**v4.4 correction.** After the locked v4.4.0 analysis, the build log showed that Zhou2020 had been read from an incomplete download. It was rebuilt from the complete deposit as a declared deviation (release 4.4.2). The trigger was the trial counts, but the decision came after the locked results were known; both analyses are reported. Details: `docs/CHANGELOG.md`.

**v4.7 correction.** A re-check of the locked v4.7.1 results found two errors in the published data that the plan's rules did not catch. In ds007221 most files store values about 10^6 times too large while 11 subjects are in microvolts, so one network (TSMNet) gave constant output for those 11 subjects. Nine pairs of subject-sessions are copies of the same recording (one pair in ds007221, eight in Ma2022); only the ds007221 pair could put a test subject's own recording into training. Amendment 1 (`docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md`) rescales the data, removes both members of every copied pair and adds run-health checks. It was written after the locked results and after descriptive re-analyses of them, and committed and pushed before the corrected run (commit `f43b1b0`); it states that the 4.7.2 decision is the confirmatory one, whatever it shows. Both analyses are reported. The corrected H1 is narrow: the estimate is zero, Ma2022 alone is -0.92 pp, and without either of the two ds007221 datasets, or without the 10 subjects who had a copied session, the descriptive p is above 0.025. Details: `results_v472/reports/V472_REPORT.md`.

**Earlier rounds.** v4.1 to v4.3 developed the system on 12 other open datasets. Within them, v4.2 tested whether 20 labelled trials improve FBCSP on 5 new datasets (162 subjects): not rejected, +0.43 pp [-0.10, +0.96], p = 0.055 (`reference/v4.2/`). v4.5 studied returning users on Lee2019_MI, BNCI2014_001 and Stieger2021 (N = 123) and chose the v4.6 protocol by a fixed rule; it is development evidence only, with no test.

**v4.8 (descriptive, in progress).** A descriptive re-analysis, with the v4.6 system, of the datasets used in v4.1 to v4.7.2 (first session of 16 datasets; second session of 8), under a plan written after a read-only data inventory (code release 4.8.0) and frozen before any v4.8 unit was computed (`docs/DESCRIPTIVE_PLAN_V48.md`, code release 4.8.1). It tests no hypothesis and adds no confirmatory evidence: every dataset in it was used before, so results on it were known when the plan was written. Its run first reproduces locked v4.6 and v4.7.2 rows (within 1e-9) and stops otherwise.

**Leakage and unit-error study (descriptive, in progress).** A separate offline study of how the integrity errors found above (a copy of the test subject's recording in training; part of the data stored in another unit) change zero-shot cross-subject decoding, by injecting them into four clean datasets and by keeping or removing them where they occur (`docs/LEAKAGE_PLAN_BCI27.md`, plan frozen with code release 4.9.0 before any result; releases 4.9.1 and 4.9.2 fix the run checks, the summaries and the report before the run). It reuses no confirmatory result and has no calibration arm.

**Limits.** Offline analysis of public data from healthy adults; effects of 0 to 2 pp; few datasets per test (v4.7: K = 3, two of them from one lab); Ma2022 could not be downloaded for v4.6 and was excluded by the build rule. Published datasets can contain errors (v4.4 incomplete download, v4.7 scale and copied recordings); both were found after locked results. No trial is rejected by any plan: in v4.7.2 five trials above 5,000 microvolts stay in, and three of them (Ma2022) push many of TSMNet's eigenvalues to its floor when they are in the training folds. Effects found during development shrank on unseen data. Details and sensitivity analyses are in each report.

## What "pre-specified" means here, and what the history can show

- Each confirmatory plan was frozen before its data were downloaded: v4.4 on 30 October 2026, v4.6 on 15 November 2026, v4.7 on 20 November 2026 (`docs/CONFIRMATORY_PLAN_V44.md`, `_V46.md`, `_V47.md`); amendment 1 of v4.7 on 3 December 2026, after the locked v4.7.1 results. The code checks the plan's hash at every start and refuses to run if it changed; each report prints the hashes it ran with. Changes after freezing are reported as declared deviations.
- The plans were not filed with a public registry. "Pre-specified" is meant in this sense.
- This repository was started on 8 November 2026, after the v4.4 results. Only for v4.6 was the plan committed (16 November) before its results (17 November); the v4.7 plan and results were committed together; v4.7 amendment 1 was committed and pushed (4 December 2026) before the corrected run, and the code checked this before starting. Commit dates are set on the author's computer, so the history is supporting evidence, not proof of the order.

## Where each release is

The `main` branch holds the latest code release (4.9.3: the leakage and unit-error study, `docs/LEAKAGE_PLAN_BCI27.md`, and its code; the v4.8 code of 4.8.2 unchanged) with the v4.7.1, v4.7.2 and v4.8 results; earlier code is under the tags.

| Tag or commit | Code release | Contents |
|---|---|---|
| `v4.4.2` | 4.4.2 | v4.4 plan, locked 4.4.0 analysis (`results/locked_v440/`), corrected 4.4.2 analysis (`results/`) |
| `v4.4.3` | 4.4.3 | technical fixes, no new result |
| `v4.5.5` | 4.5.5 | v4.5 development study of returning users (Part A and Part B) with reports |
| `v4.6.0` | 4.6.0 | v4.6 plan and code, committed before the run |
| commit `f22349a` | 4.6.0 | v4.6 results (run 17 November 2026) |
| `v4.7.1` | 4.7.1 | v4.7 plan, code and results (run 21 November 2026) |
| commit `f43b1b0` | 4.7.2 | v4.7 amendment 1 and code, committed before the corrected run |
| `v4.7.2` | 4.7.2 | corrected v4.7 results (`results_v472/`, run 4 to 5 December 2026) |

Reports: `results/reports/` in each release (for example `results/reports/V47_REPORT.md`); the corrected v4.7 analysis is in `results_v472/reports/V472_REPORT.md`. Methods: `docs/METHODS.md`. Change history: `docs/CHANGELOG.md`.

## Repository layout (main)

```
code/        pipeline, models, builds and analyses (entry point: code/main.py)
docs/        frozen plans, methods, changelog, run manual (RUNNING.md)
results/     reports, tables, figures and build logs of the locked v4.7.1 analysis
results_v472/  reports, tables and build logs of the corrected v4.7.2 analysis
reference/   locked tables of earlier releases
tests/       unit tests and pipelines on synthetic data
tools/       helper scripts
requirements_*_lock.txt   pinned analysis and data environments
```

## Running the code

The run manual written for the author's Windows computer is `docs/RUNNING.md` (the README of releases 4.4 to 4.7.1, kept as it was). Paths such as `C:\Projeler` and `D:\ProjectEEG_data` are those of that computer; provenance files and logs also contain local paths. Data are downloaded by the build from the public sources (MOABB at a pinned commit, OpenNeuro, figshare) and are not part of this repository.

v4.8 (releases 4.8.1 and 4.8.2) downloads nothing: it reads the files the earlier releases built (plan section 9). In the analysis environment, from the release folder:

```
python tests/test_py311_syntax.py
python tests/test_frozen.py
python tests/test_v48_run.py
python code/main.py --v48-import <v4.4 folder> --v48-import <v4.5 folder> --v48-import <v4.6 folder> --v48-import <v4.7 folder>
python code/main.py --v48 --smoke
python code/main.py --v48
```

The import copies the files listed by the 4.8.0 inventory (`results_v48/tables/V48I_files.csv`) and the locked tables into `data/`, each checked against its SHA-256; nothing is written into the earlier folders. The plan and the code are committed and pushed before `--v48`, which checks this with read-only git queries (it stops if the plan or anything under `code/` or `docs/` is not committed, or if the commit is not on a remote branch). Outputs go to `results_v48/` (report `results_v48/reports/V48_REPORT.md`), caches to `data/cache_v48/`.

The leakage and unit-error study (release 4.9.3) also downloads nothing. From the release folder, in the analysis environment:

```
python tests/test_py311_syntax.py
python tests/test_frozen.py
python tests/test_bci27.py
python code/main.py --bci27-import <v4.8 folder> --bci27-import <v4.7 folder>
python code/main.py --bci27 --smoke
python code/main.py --bci27
```

The import copies the five session-1 checkpoints and the 4.7.1 XEnvHybridGraz files with their manifest into `data/`, each checked against its SHA-256. `--bci27` checks the frozen files, the inputs and (read-only git) that the plan and the code are committed and pushed, then computes its units in a fixed order; after a stop the same command resumes. `--bci27-skip-c2` ends the run without condition C2 (run `--bci27` again later to add it); `--report-only` rebuilds the report from the saved tables with the C2 setting and the git state recorded by the run, and the git state at that moment beside it. Once a results folder has its lock (`logs/bci27_lock.json`), a stop before every check has passed (frozen files, inputs, lock) changes none of its files and writes `reports/BCI27_STOP_REPORT.md` only. Outputs go to `results_bci2027/` (report `results_bci2027/reports/BCI27_REPORT.md`), caches to `data/cache_bci2027/`.

## Data

No EEG data are included. All datasets are public and belong to their authors, under their own licences; cite the original dataset papers when you use them. The result tables contain per-subject accuracies derived from these datasets.

## Licence

MIT (see `LICENSE`) for the code and the documents written for this project. The datasets keep their own licences.
