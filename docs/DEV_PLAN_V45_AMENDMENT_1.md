# ProjectEEG v4.5 plan, amendment 1: rule S3 for datasets with variable trial counts

Status: declared deviation from `docs/DEV_PLAN_V45.md` (plan hash 36e8cd48db94), approved by the user on 2026-11-14. The plan
file and the v4.5 settings (hash 5d0f96f47ce0) are unchanged. The SHA-256 of this file (12 hex, line endings normalised) is
recorded in `code/v45_settings.py` (`FROZEN_AMENDMENT_1_HASH`), in `data/v45_manifest.json`, in `results/logs/v45_lock.json` and
in the report. Plain text only: no LaTeX.

## 1. Why

- The session-2 build of 2026-11-13 (code release 4.5.2) stopped by rule S3 on Stieger2021: 40 of 60 subjects deviate by more
  than 10% from the modal session-2 trial count (125).
- S3 assumed a fixed number of trials per session. That holds for Lee2019_MI (100 per subject) and BNCI2014_001 (144 per
  subject). It does not hold for Stieger2021: with the interval [0, 3] s used for session 1, MOABB's loader rejects trials
  shorter than the window. The build log reports 17-71% of the epochs rejected per session-1 record and 29-73% per session-2
  record ("artifact or too short").
- The same test applied to the session-1 checkpoint of v4.3/v4.4 also fails: 41 of 60 Stieger2021 subjects deviate by more
  than 10% from its modal count (123). The test cannot tell a loader fault from the design of this dataset.

## 2. When this was written

- After the build stopped, and after the per-subject trial counts of both sessions had been seen.
- Before any session-2 classification result: the analysis had not started and `results/logs/v45_lock.json` did not exist.
- The rule below uses trial counts only.

## 3. The rule (replaces the first sentence of S3 in section 3 of the plan)

S3 Trial counts.
- (a) The modal-count test is first applied to the dataset's session-1 checkpoint: a subject whose session-1 trial count
  deviates by more than 10% from the modal session-1 count is counted.
- (b) If no more than 10% of the subjects deviate in session 1, the plan's test applies to session 2 unchanged: a subject
  deviating by more than 10% from the dataset's modal session-2 count is recorded; more than 10% of the subjects deviating
  stops the build.
- (c) If more than 10% of the subjects deviate in session 1, the trial count of the dataset varies by design, and the modal
  test is replaced by a dataset-level test: the median session-2 count (subjects with a second session) must lie within 10% of
  the median session-1 count (all subjects of the checkpoint); otherwise the build stops. Subjects deviating by more than 10%
  from the modal session-2 count are still recorded.
- (d) Unchanged: a subject with fewer than 60 left/right trials in session 2, or with one class only, is excluded and recorded;
  more than 10% of the subjects in that state stops the build. Rules S1, S2, S4 and S5 are unchanged.

## 4. Expected effect (from the counts seen; the build decides)

- Lee2019_MI and BNCI2014_001: test (b), as before. Both were included by release 4.5.2 under the same test; they are not
  rebuilt.
- Stieger2021: test (c). Median session-2 count 124.5 against 126 in session 1 (-1.2%). Every subject has at least 66 trials
  and at least 29 per class. N stays 123.

## 5. What still stops the build

A loader fault that loses runs or trials of session 2 (half the runs gives a median about 50% lower), a missing second session
(S2), a session mix-up (S1), a short window (S4) or a changed file (S5).

## 6. Reporting

The report prints this amendment as a declared deviation, with its hash and, for each dataset, the S3 test used and its values.
