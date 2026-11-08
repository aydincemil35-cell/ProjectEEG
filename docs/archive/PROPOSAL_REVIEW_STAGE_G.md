# Review of the "Statistical Power, Algorithms and Runtime" Proposal, and the Stage G Addendum

**Scope.** This document reviews every item of the proposal (Sections 1 to 4, roadmap P1 to P6) against the ProjectEEG code and its frozen results, then describes what was implemented as the post-hoc **Stage G addendum**.

**Code base used.** The attached archive contains **v3.5.0** (`FROZEN_GIT_TAG = "v3.5.0-frozen"`, Config_Hash `6015cc682ea1`), not v3.5.1. The bundled `ProjectEEG_FINAL_REPORT.txt` and certificate match this code exactly: same per-file SHA-256 signatures, same seven Stage_Cache_Hash values. All new work lives in new modules plus a few hook lines (Section 6). It therefore ports to v3.5.1 with little effort.

**Guardrail status.**
- `CONFIG`, `bci_models.py` and `train_eval.py` are byte-identical to v3.5.0.
- Config_Hash and all nine frozen cache keys are unchanged; this is verified by script and checked again at runtime.
- No statistic is hard-coded in report prose. Hard-coded numbers found in the v3.5.0 `main.py` notes were replaced by DataFrame-driven text with runtime asserts.
- The existing `v3.5.0-frozen` tag is never moved.
- This file and every new report use plain Unicode, no LaTeX.

---

## 0. Verdict at a glance

| Proposal item | Verdict | What was done |
| --- | --- | --- |
| S1(a) p-value table (Core-5) | **Not usable.** The values do not match the project's data, and the table contains arithmetic errors | Not used anywhere |
| S1(a) correlation-aware (Westfall-Young) adjustment | **Valid idea**, but only within the same pre-specified m = 5 family | G-2: step-down minP with rank-uniformised margins, reported as post-hoc sensitivity |
| S1(a) hierarchical gatekeeping (m = 3 primary, then ensembles) | **Post-hoc family choice, so it cannot be confirmatory.** The "test the secondary family if any primary is rejected" rule does not control the FWER | G-2: valid serial gatekeeping (secondary family tested only if all three primaries are rejected), reported as post-hoc sensitivity |
| S1(b) subject-level LME with "df ≈ 280-360" and "CIs 40-55% narrower" | **Incorrect.** With k = 5-7 datasets a correctly specified model keeps about k-1 df unless τ² is estimated at exactly 0 | G-1: REML one-stage model (heteroscedastic, Satterthwaite) next to the frozen HKSJ, plus a null calibration on the fitted design |
| S1(b) clustered bootstrap code | **Defective.** It doubles the p-values, under-covers at k = 5, and estimates a different quantity | Re-implemented as written for auditing only |
| S2.1 ρ-gated TS-LDA (P4) | **Contraindicated by the project's own evidence.** The gate fires for every TS-LDA subject (ρ ≥ 4), turning it into a 1-DoF offset, which Stage C-2 already measured at about 1 pp worse | G-3: P4 implemented exactly as written, plus a leak-free calibration-LOO alternative, measured on all 7 cohorts. Not adopted |
| S2.2 "refined" 1-scale EEGNet + GRL + Deep-LDA | **Already exists** as `EEGNetDANN` with `use_multiscale_cnn=False, use_channel_attention=False`. Promoting it post hoc needs held-out confirmation | No new class. Recommendation in Section 2.2 |
| S2.2 AdaptiveL2SPGate | **Does not match the code.** Fine-tuning is head-only, the key `classifier.weight` does not exist, and the thresholds were read off Stage E-3 | G-4: implemented as a calibration-only head-decoupling gate, reported by regime and flagged as in-sample |
| S2.3 Brier-gated Tri-Ensemble | **Valid idea, but the spec is internally inconsistent** (τ = 0.10 vs 0.08; ω_min floor vs zeroing) | G-4: zero-shot Brier on the 20 calibration trials (leak-free, no extra fitting), reported by regime |
| S3.1 inner-CV ANOVA precomputation | **The 93% claim is false.** f_classif is 1-12% of inner-CV time; measured gain is 1.0-1.3x. The proposal's code also leaks and mutates its input | Exact-equivalent fast path in `addendum_fastpaths.py` (tested identical); not wired into the frozen module |
| S3.2 Cholesky solves | **Already implemented.** `solve(..., assume_a="pos")` is LAPACK `?posv`, i.e. Cholesky | Measured; nothing to change |
| S3.3 vectorised donor swap | **The proposal's code computes a different metric.** An exact version gives 2.5-5.7x per call, about 1-2 s per full run | Exact-equivalent batched version (tested to 1e-12); not wired in |
| S3.4 DataLoader removal | **Not applicable / harmful.** `fine_tune` uses no DataLoader; changing source-training batching changes the RNG stream and breaks reproducibility | Declined |
| S3.5 float32 SPD logm | **No gain.** The code already uses batched eigh in float64; float32 was slower here (0.78x) and changes the cached features | Declined |
| Roadmap P1-P4 as "drop-in patches" to `bci_models.py` / `train_eval.py` | **Would trigger the full 6.4 h recompute.** Both files' SHA-256 feed every Stage_Cache_Hash | Declined; fast paths kept for the next planned re-freeze |

---

## 1. Section 1: statistics

### 1.1 The Core-5 p-value table does not come from this project

| Model | Proposal "unadjusted p_HKSJ" | Bundled report, Core-5 p_HK | Bundled Holm_HK (m = 5) |
| --- | --- | --- | --- |
| FBCSP | 0.0612 | 0.015 | 0.073 |
| TangentSpace-LDA | 0.0078 | 0.023 | 0.090 |
| EEGNet-DANN | 0.0184 | 0.050 | 0.150 |
| Ensemble (FBCSP+DANN) | 0.0112 | 0.132 | 0.230 |
| Tri-Ensemble (All 3) | 0.0041 | 0.115 | 0.230 |

Even the ranking is reversed: the proposal makes Tri-Ensemble the strongest result, but it is among the weakest. The table is also internally inconsistent. For example, the naive Holm value for TS-LDA should be 0.0078 × 4 = 0.0312 (it is ranked second), not 0.0390. The "Westfall-Young" column cannot have been computed, because no correlation model was ever specified. None of these numbers appear in any output.

### 1.2 Gatekeeping is a post-hoc family choice

The pre-specified analysis is the step-down Holm over the five models per scenario (`Holm_HK`). Re-partitioning that family after seeing that Core-5 misses 0.05 is a forking-paths decision, whatever its merits would have been a priori.

The bundled numbers show why this matters. On Core-5, Holm with m = 3 over {FBCSP 0.015, TS-LDA 0.023, EEGNet-DANN 0.050} gives about 0.045, 0.046 and 0.050. The first two would "cross" 0.05 only because the family was redrawn. The serial gate stays closed because EEGNet-DANN is not rejected.

The proposal's own rule (test the ensembles if the primary family "rejects the global null") does not control the familywise error rate when some primary nulls are true, so it was not implemented. G-2 reports the valid serial version as **post-hoc sensitivity**.

The legitimate way to use the correlation between models is to keep the same m = 5 family and replace Holm by a step-down minP. G-2 does this. It simulates the joint null of the five HKSJ tests from the subject-level covariance of Δ across models, then converts each margin to uniform by ranks. That way the procedure only removes the independence penalty and never re-calibrates the (conservative) HKSJ test under a plug-in model. By construction, raw p ≤ minP ≤ Holm, up to Monte-Carlo error. G-2 also prints the actual pooled correlations, so the proposal's assumed ρ ≈ 0.75-0.92 can be checked.

### 1.3 A subject-level LME does not buy ~300 degrees of freedom

Write Δ_ij = β + u_i + e_ij, with u_i ~ N(0, τ²) and e_ij ~ N(0, σ_i²). The REML generalised-least-squares estimate is

  β̂ = Σ_i w_i ȳ_i / Σ_i w_i,  with  w_i = 1 / (σ_i² / n_i + τ²).

These are exactly the weights of the two-stage random-effects meta-analysis. All the information about τ² sits in the k dataset means, so the Satterthwaite df for β is about k-1 whenever τ̂² > 0. Large df appear only when τ̂² is estimated at exactly 0. The model then becomes the fixed-effect analysis, which the frozen HKSJ protocol deliberately avoids. In the proposal's code, the CI uses 1.96 (z), the residual variance is homoscedastic (the statsmodels default), and the bootstrap is separate from the model.

**Monte-Carlo calibration** (`tools/simulate_meta_inference_calibration.py`):
- True effect is 0, 2,000 simulated benchmarks per row, Monte-Carlo SE of a 5% rate about 0.005.
- Cohort sizes are the real Core-5 / All-7 n_i.
- Subject-level SD of Δ is set by evaluation-set size (an assumption).
- Run on this sandbox.

Type-I error at nominal 0.05:

| Scenario | τ (pp) | ≈ I² | Frozen HKSJ | REML-LME Satterthwaite | Proposal LME + z | Pooled subject t (df = N-1) | Proposal bootstrap as written |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Core-5 | 0 | 0% | 0.005 | 0.032 | 0.038 | 0.044 | 0.002 |
| Core-5 | 0.30 | 34% | 0.027 | 0.066 | 0.090 | 0.098 | 0.012 |
| Core-5 | 0.50 | 59% | 0.046 | 0.078 | 0.129 | 0.184 | 0.030 |
| Core-5 | 0.75 | 76% | 0.057 | 0.066 | 0.138 | 0.294 | 0.046 |
| All-7 | 0 | 0% | 0.012 | 0.036 | 0.046 | 0.048 | 0.002 |
| All-7 | 0.30 | 27% | 0.043 | 0.070 | 0.100 | 0.086 | 0.006 |
| All-7 | 0.50 | 51% | 0.050 | 0.072 | 0.127 | 0.142 | 0.010 |
| All-7 | 0.75 | 70% | 0.056 | 0.072 | 0.138 | 0.230 | 0.029 |

What the simulation shows:
- **Median Satterthwaite df** is about 200 when τ = 0 (τ̂² = 0 in about 62% of runs), but 3.7-5.3 whenever τ > 0.
- **The correctly specified LME has no power advantage.** Its CIs are on average 5-15% *wider* than the frozen HKSJ, and it is mildly liberal (0.066-0.078).
- **The "40-55% narrower" CIs only come from anti-conservative methods.** They are reproduced only by LME + z (up to 2.8x the nominal error) and by the pooled subject-level t (up to 5.9x).
- **The proposal's bootstrap fails in both directions.** Its p-value formula doubles a two-sided proportion, so its p-values are too large. Its percentile CI under-covers at k = 5 (91% at τ = 0.75).

G-1 repeats this on **your** fitted design: n_i, σ_i, and τ² both at its REML estimate and at its Q-profile 95% upper limit. It also prints the LME next to the frozen HKSJ for every model and scenario. The LME is a legitimate one-stage sensitivity analysis of the same estimand. It is not a route to significance that the pre-specified analysis did not reach.

### 1.4 What remains true

- The frozen conclusions stand as stated in the README.
- Only FBCSP is significant after the pre-specified 5-model Holm, and only on All-7.
- Nothing in Stage G is labelled confirmatory. Every addendum row carries `Analysis_Status`.

---

## 2. Section 2: algorithms

### 2.1 ρ-gated TS-LDA (P4)

**Facts from the code**
- `AdaptiveLDAClassifier.adapt_to_target` never fits an LDA from the calibration trials alone, unlike the proposal's `_solve_lda(X_cal, y_cal)`.
- It shrinks the target mean difference toward the source with Empirical-Bayes t-weights.
- It caps the adaptation weight at 0.44 through an analytical leave-one-out gate.
- It blends the target scatter (shrinkage ≥ 0.25) into the source scatter.
- The proposal's premise, "w_adapt = Σ_adapt⁻¹(μ1 − μ0) rotates toward calibration noise", describes a different algorithm.

**The gate always fires**
- With multi-band tangent features (3 bands; 105 features per band on Liu2024's 14 channels, 231 on 21 channels) and k ∈ {80, 110, 140} selected, ρ = k / N_calib is 4.0-7.8.
- The gate threshold is ρ ≤ 2.0. The proposal also quotes 1.5 and 2.5 elsewhere; any of them fires here.
- So P4 reduces TS-LDA to a 1-DoF offset for 100% of subjects in all 7 cohorts.
- Stage C-2 already measured that arm: TS-LDA Full − Intercept-Only = **+1.03 pp [+0.15, +1.91]** and Full − Offset-Only = **+0.98 pp [+0.09, +1.87]**.
- P4 is therefore expected to cost about 1 pp outside Liu2024.

**The "+0.91 pp recovery" claim**
- It presupposes that Liu2024's −0.91 pp is a real negative transfer caused by rotation.
- With N_eval = 22 (one trial = 4.5 pp) and n = 50, that dataset mean must first be shown to differ from 0. G-3 prints its bootstrap CI.

**What G-3 measures** (exploratory), on all 7 cohorts and the same fold models:
- (a) frozen Full, which must reproduce the cached TS-LDA subject scores exactly;
- (b) Intercept-Only;
- (c) P4 as written;
- (d) a leak-free per-subject choice between Full and Intercept-Only by exact leave-one-out Brier score on the calibration trials only.

It reports paired differences with CIs per cohort, plus HKSJ across cohorts.

### 2.2 "Refined" EEGNet and the adaptive L2-SP gate

**The architecture already exists.** The proposed network (single-scale temporal conv, depthwise spatial conv, dual-stream EA input, GRL domain head, Deep-LDA head) is `EEGNetDANN` with `use_multiscale_cnn=False` and `use_channel_attention=False`: conv kernel 63 instead of 64, F1 = 8, D = 2. It is the "single-scale GRL" variant your v3.5.1 already back-fills. Choosing it as the new headline model *after* Stage C-2 and E-1 favoured it is a selection on the evaluation data. If you want it, freeze its config first and run the never-used blind cohorts once (`python main.py --run-heldout`; `Weibo2014`, `Ma2022`, `Stieger2021` are configured).

**The L2-SP gate does not match the code.**
- `fine_tune` trains only `fc_class`, with L2-SP toward the source head (weight 0.30). It scales the learning rate by the LOO reliability gate, and the backbone is frozen. A backbone α_SP therefore has nothing to act on.
- The state-dict key is `fc_class.weight`, not `classifier.weight`.
- The thresholds (cos < 0.10, ZS < 52%) separate exactly the Stage E-3 values (cos 0.039 on Physio→Cho vs 0.196-0.239 on Physio→BNCI). They were read off the evaluation data.

**What G-4 implements**
- A head-decoupling gate. When the cosine between the source head and a probe fitted on the 20 calibration trials is below 0.10, or the source head's calibration-trial zero-shot accuracy is below 52%, the DANN fine-tuned head is replaced by that calibration probe (the "Calib N=20 probe" of Stage E-1).
- Results are reported separately for Regime A and Regime B, and the Regime B numbers are labelled in-sample.

### 2.3 Calibration-reliability (Brier) weighted Tri-Ensemble

This is a sound idea for the Physio↔Cho failure, where the fixed-weight ensemble inherits the deep collapse.

**What G-4 implements**
- A leak-free, no-extra-fitting version: each model's Brier score is computed from its **zero-shot** probabilities on the 20 calibration trials.
- w_m ∝ exp(−BS_m / 0.10), with weight 0 for BS_m > 0.25 (the constant-0.5 forecaster) and uniform weights if all models are invalid.
- The weights are then applied to the fine-tuned probabilities.

**Proposal inconsistencies, resolved and documented**
- τ is given as 0.10 in the formula and 0.08 in the code; 0.10 is used.
- An ω_min = 0.05 floor contradicts zeroing; no floor is used.

**Reporting.** The gated variants are reported against the frozen Tri-Ensemble and DANN, per regime, with Target-RE HKSJ as in Stage E-2.

---

## 3. Section 3: runtime, measured instead of asserted

Measured on synthetic data with the project's real shapes, using the frozen functions as baseline. Sandbox: 2 vCPU, OpenBLAS 0.3.34, NumPy 2.5, Python 3.13. Reproduce with `python tools/bench_proposal_section3.py`.

| Item | Case | Frozen | Alternative | Speed-up | Note |
| --- | --- | --- | --- | --- | --- |
| [1] Inner-CV search | TS, Dreyer-like fold (70 × 240 trials, 693 features) | 1.73 s | 1.36 s | 1.28x | f_classif = 11.7% of inner-CV time |
| [1] Inner-CV search | TS, PhysionetMI-like fold | 1.00 s | 0.92 s | 1.09x | f_classif = 3.8% |
| [1] Inner-CV search | FBCSP, 28 features | 0.73 s | 0.73 s | 1.00x | f_classif = 1.2% |
| [2] LDA solve | d = 140 | 27 µs (already Cholesky) | 16 µs (explicit cho_*) | 1.6x | generic LU would be 270 µs; the frozen code does not use LU |
| [3] Donor swap per subject × model | 20 donors, d = 140, n_eval = 220 | 1.15 ms | 0.23 ms | 4.9x | whole run: about 2.2 s → 0.5 s |
| [5] SPD logm | 5,000 × 21×21 | 0.18 s (float64) | 0.23 s (float32) | 0.78x | max error 8.5e-7; changes cached features |

**Where the 6.4 hours actually go.** A full recompute trains about **214 EEGNet source models** (10 epochs each):

| Stage | Source models |
| --- | --- |
| Stage B, main evaluation | 35 |
| Stage C ablations + multi-seed | 135 |
| Stage D | 10 |
| Stage E | 14 |
| Stage E-3 | 20 |
| Determinism certificate (additional) | 10 |

None of the five proposed optimisations touches that cost. `tools/profile_stage.py --dataset BNCI2014_001` profiles one real evaluation on your machine and prints the share per category (DANN training, inner CV, covariance cache, adaptation), without touching any cached file.

The two exact-equivalent fast paths in `addendum_fastpaths.py` (shared-ANOVA inner CV; batched donor swap) are tested identical to the frozen code. They are deliberately **not** wired into `train_eval.py`: editing that file changes every Stage_Cache_Hash and forces the 6.4 h recompute. Adopt them at the next planned re-freeze.

---

## 4. What the Stage G addendum produces

All outputs are written to `results/ProjectEEG_V3_6_*`. Every CSV carries:
- `Config_Hash`, the frozen value, which is unchanged;
- `Addendum_Config_Hash`, a hash of all keys of `addendum_config.ADDENDUM_CONFIG`;
- `Addendum_Version` and `Analysis_Status`;
- for recomputed stages, a `Stage_Cache_Hash` built with the frozen `compute_stage_cache_hash`.

| Stage | Inputs | Cost | Output files |
| --- | --- | --- | --- |
| G-1 one-stage REML LME vs frozen HKSJ (+ proposal variants, + null calibration on your fitted design) | cached subject-score CSVs | seconds (calibration about 3 min, then cached) | `G1_SUBJECT_LEVEL_LME_SENSITIVITY.csv`, `G1_NULL_CALIBRATION_ON_FITTED_DESIGN.csv` |
| G-2 minP (same m = 5 family) + serial gatekeeping + Δ correlation matrix | cached CSVs | seconds | `G2_MULTIPLICITY_SENSITIVITY.csv`, `G2_DELTA_CORRELATION.csv` |
| G-3 TS-LDA gate ablation (Full / Intercept-Only / P4 / calibration-LOO) | cached datasets + cov caches | minutes, then cached | `G3_TSLDA_GATE_SUBJECT_SCORES.csv`, `G3_TSLDA_GATE_ABLATION.csv`, `G3_TSLDA_GATE_META.csv` |
| G-4 Brier-gated Tri-Ensemble + head-decoupling gate, by regime (opt-in) | retrains the 7 cross-dataset source models | tens of minutes, then cached | `G4_CROSSDATASET_GATING_SUBJECT_ROWS.csv`, `G4_CROSSDATASET_GATING_BY_REGIME.csv` |

**Built-in input checks.** Each check raises `AddendumInputMismatch` rather than reporting inconsistent numbers:
- G-1/G-2 must reproduce the cached per-dataset Δ / SD and the Stage B-1 Meta-Δ and p_HK (tolerance 1e-6).
- G-2 must reproduce the cached Holm_HK.
- G-3's Full arm must reproduce every cached TS-LDA subject score exactly.
- G-4 must reproduce the cached Stage E means (tolerance 0.01 pp).

**Runtime cache check.** The addendum report header also recomputes the Stage_Cache_Hash that each cached frozen table should carry and prints how many match. It shows "7/7" when nothing was invalidated.

---

## 5. Hard-coded statistics removed from `main.py` (guardrail 3)

The v3.5.0 `main.py` printed several notes as literal strings:
- the Stage E-1 limitation note (eleven accuracies);
- the Stage E-2 "Physio↔Cho ZS 51.0%-55.4%";
- the Stage E-3 factorial note (eight accuracies);
- both Stage D-1 audit notes (subject and trial counts) and the D-1 header n_eval range;
- the Stage B-2 discretisation note;
- the Stage C-2 header "N=170".

Each is now formatted from the cached DataFrames. Each also carries a runtime assert for the **relational** claim it makes, for example "DANN ZS < FBCSP ZS on both Physio↔Cho pairs" and "every single-factor condition stays above Legacy Full". A future run that contradicts the prose stops with a message instead of printing a stale sentence.

The only remaining literals are results of *earlier* protocol versions (V3.3 legacy preprocessing and V2.24). No v3.5 stage produces them. They now live in one labelled dictionary, `HISTORICAL_REFERENCE_VALUES`.

`tests/test_main_report_regression.py` does the following:
1. rebuilds every cached stage table from the bundled v3.5.0 report;
2. runs `main.py` end to end;
3. checks that the regenerated notes are character-identical to the v3.5.0 text.

A new **Stage E-2B** table in `main.py` splits the cached Stage E rows into Regime A and Regime B (pair-level, descriptive). On the bundled v3.5.0 numbers the split is:

| Model | Regime A | Regime B |
| --- | --- | --- |
| EEGNet-DANN | +1.40 pp | +1.46 pp |
| Tri-Ensemble | +1.11 pp | +1.54 pp |

So the strong "Regime B drives the E-2 gains" pattern quoted in your guardrails (A +0.56 to +0.84 pp, B +2.72 to +2.90 pp) must come from the v3.5.1 run. It is not reproduced by the v3.5.0 data in this archive.

---

## 6. Files

**New**
- `addendum_config.py`, `addendum_stats.py`, `addendum_fastpaths.py`, `phase6_addendum.py`
- `tools/simulate_meta_inference_calibration.py`, `tools/bench_proposal_section3.py`, `tools/profile_stage.py`
- `tests/test_addendum_stats.py`, `tests/test_fastpaths_equivalence.py`, `tests/test_phase6_backfill.py`, `tests/test_main_report_regression.py`, `tests/synthetic_fixtures.py`, `tests/fake_dann.py`
- this file

**Edited, cache-neutral**
- `main.py`: data-driven notes, Stage E-2B, and the Stage G hook after the frozen report is written.
- `phase5_ablation_and_plots.py`: one new helper, plus `df_ext.attrs` for the D-1 audit. The three helper functions whose source is hashed into stage keys are untouched.
- `config.py`: the new files are added to the per-file code hash and git-tracking lists only. `CONFIG` is untouched.
- `verify_reproducibility.py`: audits the addendum artifacts.
- `README.md`, `CLAIM_TO_EVIDENCE_MATRIX.md`.

**Unchanged**
- `bci_models.py`, `train_eval.py`, `bci_core.py`

**Provenance.** Source_Code_Hash changes, as it must for new code. The next run of `ensure_git_repo_and_tag()` will commit on top of `v3.5.0-frozen` without moving that tag. When you freeze the addendum, create a new tag yourself. For example: `git tag v3.6.0-addendum-frozen`.

---

## 7. Discrepancies between the guardrail numbers and the bundled v3.5.0 report

These do not affect the code, which reads whatever is in `results/`. They do mean the two documents describe different runs.

| Quantity | Guardrail | Bundled v3.5.0 report |
| --- | --- | --- |
| Cohort | BNCI2014_004 | Lee2019_MI |
| Core-5 N | 295 | 311 |
| Core-5 Holm_HK, TS-LDA | 0.0734 | 0.090 |
| All-7 EEGNet-DANN | +1.01 pp [−0.06, +2.07], 1/14 LOO | +0.40 pp [+0.07, +0.73] |
| All-7 Tri-Ensemble | +0.96 pp [−0.02, +1.94] | +0.73 pp [+0.07, +1.40] |
| Standard EEGNet vs DANN | 69.66 / 70.70 vs 67.62 / 68.62 | 69.57 / 70.32 vs 66.87 / 68.09 (FT_Full − FT_Std = −2.22 [−4.48, +0.03]) |
| E-3 condition at 75.6% | "ICA alone" | Baseline-only (75.63%); ICA alone is 77.60% |
| Physio→Cho | 53.9% | DANN ZS 51.04%, FT 53.07% |
| Liu2024 TS-LDA Δ | −0.90 pp | −0.91 pp |
