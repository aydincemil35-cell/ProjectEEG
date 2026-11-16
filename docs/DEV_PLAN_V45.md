# ProjectEEG v4.5 development plan: returning users

Frozen before the first session-2 download. The SHA-256 of this file (12 hex, line endings normalised) is recorded in
`code/v45_settings.py` (`FROZEN_PLAN_HASH`), in `data/v45_manifest.json` and in every report. Plain text only: no LaTeX.

## 1. Status and what is fixed

v4.5 is a development study. It tests nothing and has no alpha: every interval is an unadjusted 95% interval, and every
"supported" below means "the interval clears the stated bar in these data". Confirmation is v4.6, on later sessions of
pool c, with a protocol chosen from this study by the rule in section 7.

Fixed and unchanged from v4.4 (hashes checked at the start of every run): the v4.1 pipeline (`models.py`, `evaluation.py`,
`CONFIG` pipeline keys), the v4.3.1 system files (`ensemble.py`, `online_alignment.py`, `dev_evaluation.py`), `CONFIG["V43"]`,
`CONFIG["V44"]`, and `config.py` and `data_io.py` byte for byte (release 4.4.0). New code in v4.5: `v45_settings.py`,
`session2.py`, `cross_session.py`, `analysis45.py`, `report45.py` and the `main.py` modes. Nothing new is added to a model.
Part A (this plan, sections 2-8) is run first. Part B (section 9) is declared here and run later; Part A's results do not
change what Part B contains.

## 2. Question

For a subject who comes back for a second session, using a population model that was trained on other subjects' first
sessions only:
1. How much accuracy is lost from session 1 to session 2, and how much of that does online alignment recover?
2. Does the subject's own earlier labelled session (carry-over), with or without online alignment, beat using no own data?
3. Does it match 20 freshly labelled trials (non-inferiority, margin 0.5 pp)?
4. Do 20 new labels add anything on top of carry-over?
5. Is the value of 20 labels different in a later session than in the first?
6. Does the gain of online alignment rise with how far the running reference drifts (the v4.3 moderator), and does the
   carry-over gain rise with the session-to-session shift of the reference?

Why carry-over could be the largest lever in the project: it gives the model 100 or more labelled trials of the same subject
instead of 20, while the earlier levers (labels about 0.3 pp, online alignment about 1 pp, within one session) were small.
This is a hypothesis for a development study, not a result.

## 3. Data

Session 2 of the three development datasets already used (session 1 = the existing checkpoints): Lee2019_MI (54 subjects),
BNCI2014_001 (9) and Stieger2021 (60, the subjects of v4.3); N = 123 if every subject is usable. Pool c is not used.

Build (`python code/main.py --v45-build`, data environment: MOABB commit bed9f0fa1b9c, MNE 1.13.2): MOABB returns all sessions
of a subject; session 2 is the second one, built with exactly the steps of the session-1 build (`data_io._moabb_subject_arrays`:
window 0.5-4.0 s after the start of the imagery interval, float32, label 1 = right hand, grid channels in the grid order, cut to
the length of the session-1 data). One subject at a time; the downloaded files are deleted after each subject.

Fail-closed rules (a violation stops the build with exit code 2 and writes nothing as a result; nothing is dropped silently):
- S1 Reproduction of session 1, for every subject: the first session read now has the checkpoint's number of trials and labels
  and its signal differs from the checkpoint rows by at most 0.001 SD (maximum absolute difference). This proves which session
  "second" is.
- S2 A subject without a second session is recorded as excluded with the reason. More than 10% of a dataset's subjects in that
  state stops the build.
- S3 Trial counts: a subject deviating by more than 10% from the dataset's modal session-2 count is recorded; more than 10% of
  subjects deviating stops the build. A subject with fewer than 60 left/right trials, or with one class only, is excluded and
  recorded; more than 10% of subjects in that state stops the build.
- S4 Session 2 must have at least as many samples as the session-1 data.
- S5 `data/v45_manifest.json` lists every subject (sessions seen, trials, check values), the SHA-256 of each session-2 file, the
  plan hash and the settings hash. The analysis refuses to start if any of them differs.

## 4. Protocol and arms

The population models are the frozen ones, trained on session 1 of the training subjects in the three cross-validation
replicates of v4.3 (replicate 1 = the Stage B partition; replicates 2 and 3 = partition seeds 101 and 202). A test subject
is followed into session 2.

Split of session 2 (protocol C of v4.3): the balanced first 20 trials (10 per class, `split_subject_trials`) are the calibration
block; the trials after the block are evaluated one by one, causally (no trial after the one being predicted enters its
alignment, its feature scale or its decision). A subject needs at least 20 evaluation trials and 5 per class after the block.

| Arm | Alignment of the session-2 trials | Labelled data used by the personalisation |
|---|---|---|
| ZS_Static | static reference (the 20 calibration trials, unlabelled use) | none |
| ZS_CTTEA | causal running reference (calibration trials and evaluation trials 1..t) | none |
| FT_New | static | the 20 calibration trials with labels |
| Carry | static | all labelled trials of the subject's session 1 |
| Carry_CTTEA | causal running reference | as Carry |
| Carry_FT_New | static | session-1 trials and the 20 calibration trials, all with labels |

Carry-over definition (decided 2026-11-08): each session is aligned by its own reference. The session-1 trials are expressed
under the Euclidean alignment of all session-1 trials of that subject (a past, fully available session: no causality
question); session-2 trials are expressed under the arm's session-2 reference. The variant that re-expresses session-1 trials
under the session-2 reference is not run. The personalisation is the v4.1 one (feature recentring with the class-balanced mean
of the labelled set, analytical LDA adaptation, blend with the recentred zero-shot prior; for EEGNet-DANN the head is
fine-tuned once on the labelled set). Its hyper-parameters (target_ratio, blend_alpha) are the frozen ones chosen for 20
calibration trials; they are not re-tuned for the larger carry-over set. In the carry arms the labelled set is
time-invariant, so only the evaluation trial changes with t. For TS-LDA the feature scale at trial t is the mean tangent-vector
norm over the labelled set and evaluation trials 1..t (as in `online_alignment`, batch 'causal'); for the carry arms the
labelled set is therefore part of that scale.

Session-1 benchmark: the arms ZS_Static, ZS_CTTEA and FT_New on the same subject's session 1 (the protocol C split of session 1),
used for the session loss and for the value of labels in a first session.

Systems: FBCSP, TS-LDA, EEGNet-DANN, and the equal-weight mean of their three probabilities (named
"Ensemble FBCSP+TS+DANN"; no per-subject weights, no master ensemble: its measured gain over the plain mean was +0.01 pp in
v4.3 and +0.14 pp in v4.4). Primary system: the ensemble; EEGNet-DANN and TS-LDA are the other reported systems; FBCSP is
reported in the tables.

## 5. Outcomes and contrasts

Outcome: balanced accuracy on the evaluation trials of one subject, session and arm, averaged over the replicates in which the
subject is evaluated; contrasts are in percentage points (pp). Brier score is reported beside it.

| Code | Contrast (pp) |
|---|---|
| X1 | ZS_CTTEA - ZS_Static, session 2 (X1s1: the same in session 1) |
| X2a, X2b | Carry - ZS_Static; Carry_CTTEA - ZS_Static |
| X2c | Carry_CTTEA - ZS_CTTEA |
| X3a, X3b | Carry - FT_New; Carry_CTTEA - FT_New (non-inferiority) |
| X4a, X4b | Carry_FT_New - Carry; Carry_FT_New - FT_New |
| X5L, X5Lo | session loss: session 1 minus session 2 of ZS_Static; of ZS_CTTEA |
| X5R | recovery ratio: mean(X1) / mean(X5L) over subjects with both |
| X6a, X6b, X6 | FT_New - ZS_Static in session 1; in session 2; X6 = X6b - X6a |
| X7a-X7d | Spearman correlations (ranked within dataset): X1 with the reference drift of session 2; X1s1 with the drift of session 1; X2b with the session-to-session shift; X5L with the session-to-session shift |

Reference drift: affine-invariant distance between the static reference and the final running reference, as in v4.3.
Session-to-session shift: the same distance between the session-1 reference (all trials) and the mean covariance of the 20
session-2 calibration trials.

## 6. Statistics

- Unit: the subject (N up to 123). A subject's value is the mean over replicates. Main estimate: the mean over subjects.
- Interval: percentile bootstrap, B = 10000, seed 4501, subjects resampled within their dataset; unadjusted, 95%.
- Descriptive beside it: the dataset-weighted mean (mean of the K = 3 dataset means) with its interval, and each dataset's
  mean. With K = 3 a dataset-level interval has 2 degrees of freedom and is not used for evidence.
- X5R: ratio of the two means; resamples with a non-positive mean loss are left out and their share is reported; the ratio
  is reported only if the mean loss interval lies above 0 and at least 95% of the resamples are defined.
- Harm check (descriptive): share of subjects whose contrast is below -2 pp.
- No test, no p-value, no alpha, no multiplicity adjustment. The number of contrasts reported is the number in section 5
  times the number of systems; read intervals with that in mind.

## 7. Decision rules (development evidence), and the choice for v4.6

For each of the three reported systems (the ensemble first), evaluated on session 2 unless stated:
- D1 online alignment helps: lower bound of X1 > 0.
- D2 carry-over with online alignment beats using no own data: lower bound of X2b > 0.
- D3a / D3b carry-over (with / without online alignment) is not worse than 20 new labels by more than 0.5 pp: lower bound of
  X3b / X3a >= -0.5.
- D4 the value of 20 labels differs between a later and the first session: the interval of X6 excludes 0.
- D5 the online-alignment gain depends on the reference drift: the interval of X7a excludes 0.
- D6 online alignment recovers a defined share of the session loss: X5R reported under the rule in section 6.
The report prints each rule with its estimate and interval and the words "supported" or "not supported".

Selection rule for the v4.6 protocol (ensemble, session 2): the best arm is the one with the highest mean balanced accuracy;
among the arms whose lower bound of (arm - best) is at least -0.5 pp, the one with the fewest new labels is selected (ties:
ZS_Static, Carry, ZS_CTTEA, Carry_CTTEA, FT_New, Carry_FT_New in that order). It is a development recommendation; v4.6's
protocol and hypotheses are written after this study, with their own plan and lock, and pool c's later sessions stay
untouched until then.

## 8. Limits stated in advance

- Three datasets from three laboratories; the gap between sessions differs (days to weeks) and is not controlled.
- Carry-over uses all session-1 trials: their number differs between datasets (reported per dataset), and the
  hyper-parameters were not re-tuned for it, so carry-over may be understated.
- The population models see session 1 only, as in all earlier versions; a population model that also saw other subjects'
  later sessions is a different question.
- The 20 calibration trials of session 2 are the first trials of the session, as in v4.3; slow drift within the session is
  what the running reference sees.
- Results are development evidence: no claim of significance, no claim for pool c.

## 9. Part B, declared now, run after Part A

Two arms, to be run with the same session-2 data and the same protocol after Part A is finished and reported; Part A does not
change this list. The implementation is frozen in an addendum (`docs/DEV_PLAN_V45_PART_B.md`, with the implementation hash)
before the first Part B run.
- TSMNet (Kobler et al. 2022, symmetric-positive-definite network with domain-specific momentum batch normalisation; the
  authors' repository, BSD-3 licence). It replaces one member in the three-model ensemble; it needs our own causal (online)
  version of the domain-specific normalisation for the online arms, which is new code and is tested for causality like the
  online alignment.
- EEG-SimpleConv (El Ouahidi et al. 2024, a plain one-dimensional convolutional network): a control that tells whether the
  multi-scale and attention design of EEGNet-DANN earns its place.
- Rule: a new model replaces a member; it is not added. It enters a later protocol only if its absolute balanced accuracy for
  ZS and for FT is not worse than the member it replaces by more than 0.5 pp (lower bound of the difference >= -0.5 pp,
  subject-level, both sessions), on top of the session-1 comparison.
- Not in v4.5: CBraMod, REVE, MIRepNet, EEGPT, LaBraM (pretraining overlap with the pools, or unverified protocols), CCST,
  RMETNet, RMF, Graph-CSPNet, RGN, GREEN, EE(G)-SPDNet. SPDIM and the SPD Learn package only after their code and evaluation
  datasets are located.

## 10. Running it

1. Data environment (the v4.4 one): `python code/main.py --v45-build`. Hours, mostly downloads (Lee2019_MI and Stieger2021 are
   the large ones); resumable; send back `results/logs/v45_build.log` and `data/v45_manifest.json` if it stops.
2. Analysis environment: `python code/main.py` (smoke test first: `python code/main.py --smoke`). 9 units (3 datasets x 3
   replicates), resumable. The expected time is measured by the smoke test and printed in the README of the zip.
3. Send back `ProjectEEG_v4.5.0_results.zip`.
