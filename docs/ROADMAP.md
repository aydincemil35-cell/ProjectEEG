# ProjectEEG roadmap after v4.4

## v4.1 - development run (done, 2026-10-26)

Seven development datasets, five models, Stages A-R. Summary in `docs/CONFIRMATORY_PLAN.md` section 1.

## v4.2 - confirmatory held-out study (done, 2026-10-29)

**Data.** Five datasets never used before: Weibo2014, Stieger2021, Brandl2020, Forenzo2023 and Yang2025 (162 subjects).

**Result.**
- **H1 (FBCSP) not rejected:** +0.43 pp [-0.10, +0.96], one-sided p = 0.0547. The fixed sequence stopped there.
- **The other models (descriptive only):** gains of +0.70 to +1.16 pp.
- **The calibration gain is small:** every upper CI bound is below 2 pp.

## v4.3 - development study (done, 2026-10-30; code release 4.3.1 governs)

**Datasets.** The 12 datasets used so far: development pool a (8 datasets, 355 subjects) and stress pool b.

**Decisions.**
- **D1:** CausalTTEA joins the system (C2 master ensemble +0.97 pp, HKSJ lower bound +0.11).
- **D2:** full EEGNet-DANN.
- **D3:** the safety gate is kept, as a secondary component.
- **D4:** the v4.4 primary hypothesis is the label value of EEGNet-DANN.

## v4.4 - confirmatory study on pool c (now; `docs/CONFIRMATORY_PLAN_V44.md`)

**Data.** Datasets never used (pool c), built with MOABB's development version pinned to a commit, in a separate data environment.

**Tests.** H1 (EEGNet-DANN label value) and then H2 (CausalTTEA for the master ensemble), fixed sequence.

## v4.5 - returning users (next; development study)

**Data.** Session 2 of Lee2019_MI, BNCI2014_001 and Stieger2021 (123 subjects), never evaluated before.

**Question.** Online alignment and carried-over labels against a fresh calibration across sessions.

**Output.** The cross-session protocol and the primary hypothesis of v4.6, a confirmatory test on the later sessions of pool c, which v4.4 leaves untouched.
