# ProjectEEG

Calibration of motor-imagery brain-computer interfaces (BCIs) on open EEG data: how much do new labelled calibration trials add, and can label-free methods replace them? Three confirmatory tests, each with an analysis plan frozen before its data were downloaded, on public data that played no part in developing the method: 8 datasets in v4.4, the second session of 6 of them in v4.6, and 3 further datasets in v4.7.

**In short.** Twenty new labelled calibration trials added at most about 0.5 percentage points (pp) of balanced accuracy: significant in the locked v4.4 analysis, not significant after a declared data correction. In v4.6 and v4.7, starting without new labels was not worse than recalibrating with 20 of them. Label-free online alignment consistently added about 1 pp. All effects are small (0 to 2 pp at about 60 to 67% balanced accuracy), offline, in healthy adults.

**Status (November 2026).** Single author, not peer reviewed. A preprint is planned for January 2027. The code was written with AI assistance (see "Authorship and AI assistance").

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
| v4.7, unseen datasets, every session a cold start | Can a new user start with no labels at all? | 3 / 87 | H1: ZS_CTTEA - FT_New > -0.5 (non-inferiority) | +0.05 [-0.35, +0.46] | 0.005 | H0 rejected |
| | | 3 / 87 | H2: ZS_CTTEA - ZS_Static > 0 | +1.19 [+0.74, +1.64] | 0.00001 | H0 rejected |

Terms: ZS = zero-shot, no labels from the user; FT / FT_New = fine-tuning with 20 new labelled trials (10 per class); CTTEA = causal online Euclidean alignment, updated trial by trial without labels; Static = no online alignment; Carry = the user's labelled first session carried over to session 2. In v4.4 the smallest effect of interest was 2 pp; H2 was tested only if H1 was rejected (fixed sequence), and the same holds in v4.6 and v4.7.

**v4.4 correction.** After the locked v4.4.0 analysis, the build log showed that Zhou2020 had been read from an incomplete download. It was rebuilt from the complete deposit as a declared deviation (release 4.4.2). The trigger was the trial counts, but the decision came after the locked results were known; both analyses are reported. Details: `docs/CHANGELOG.md`.

**Earlier rounds.** v4.1 to v4.3 developed the system on 12 other open datasets. Within them, v4.2 tested whether 20 labelled trials improve FBCSP on 5 new datasets (162 subjects): not rejected, +0.43 pp [-0.10, +0.96], p = 0.055 (`reference/v4.2/`). v4.5 studied returning users on Lee2019_MI, BNCI2014_001 and Stieger2021 (N = 123) and chose the v4.6 protocol by a fixed rule; it is development evidence only, with no test.

**Limits.** Offline analysis of public data from healthy adults; effects of 0 to 2 pp; few datasets per test (v4.7: K = 3, two of them from one lab); Ma2022 could not be downloaded for v4.6 and was excluded by the build rule. Effects found during development shrank on unseen data. Details and sensitivity analyses are in each report.

## What "pre-specified" means here, and what the history can show

- Each confirmatory plan was frozen before its data were downloaded: v4.4 on 30 October 2026, v4.6 on 15 November 2026, v4.7 on 20 November 2026 (`docs/CONFIRMATORY_PLAN_V44.md`, `_V46.md`, `_V47.md`). The code checks the plan's hash at every start and refuses to run if it changed; each report prints the hashes it ran with. Changes after freezing are reported as declared deviations.
- The plans were not filed with a public registry. "Pre-specified" is meant in this sense.
- This repository was started on 8 November 2026, after the v4.4 results. Only for v4.6 was the plan committed (16 November) before its results (17 November); the v4.7 plan and results were committed together. Commit dates are set on the author's computer, so the history is supporting evidence, not proof of the order.

## Where each release is

The `main` branch holds the newest release only; earlier code is under the tags.

| Tag or commit | Code release | Contents |
|---|---|---|
| `v4.4.2` | 4.4.2 | v4.4 plan, locked 4.4.0 analysis (`results/locked_v440/`), corrected 4.4.2 analysis (`results/`) |
| `v4.4.3` | 4.4.3 | technical fixes, no new result |
| `v4.5.5` | 4.5.5 | v4.5 development study of returning users (Part A and Part B) with reports |
| `v4.6.0` | 4.6.0 | v4.6 plan and code, committed before the run |
| commit `f22349a` | 4.6.0 | v4.6 results (run 17 November 2026) |
| `v4.7.1` | 4.7.1 | v4.7 plan, code and results (run 21 November 2026) |

Reports: `results/reports/` in each release (for example `results/reports/V47_REPORT.md`). Methods: `docs/METHODS.md`. Change history: `docs/CHANGELOG.md`.

## Repository layout (main)

```
code/        pipeline, models, builds and analyses (entry point: code/main.py)
docs/        frozen plans, methods, changelog, run manual (RUNNING.md)
results/     reports, tables, figures and build logs of the newest release
reference/   locked tables of earlier releases
tests/       unit tests and pipelines on synthetic data
tools/       helper scripts
requirements_*_lock.txt   pinned analysis and data environments
```

## Running the code

The run manual written for the author's Windows computer is `docs/RUNNING.md` (the README of releases 4.4 to 4.7.1, kept as it was). Paths such as `C:\Projeler` and `D:\ProjectEEG_data` are those of that computer; provenance files and logs also contain local paths. Data are downloaded by the build from the public sources (MOABB at a pinned commit, OpenNeuro, figshare) and are not part of this repository.

## Data

No EEG data are included. All datasets are public and belong to their authors, under their own licences; cite the original dataset papers when you use them. The result tables contain per-subject accuracies derived from these datasets.

## Licence

MIT (see `LICENSE`) for the code and the documents written for this project. The datasets keep their own licences.
