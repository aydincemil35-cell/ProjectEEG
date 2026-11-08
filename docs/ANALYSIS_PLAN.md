# ProjectEEG v4.1 - analysis plan

Written before any v4.x result existed (v4.0 never produced results: only its data check was run). The hash of this file is printed at the start of every run and stored in `results/logs/provenance.json`. Any later change to it has to be listed in `docs/CHANGELOG.md` with the reason and the date, marked "after results" if results had been seen.

## 1. Status of this run

The seven benchmark datasets (PhysionetMI, BNCI2014_001, Cho2017, Dreyer2023, Lee2019_MI, Liu2024, Shin2017A) have been analysed in v2-v3.5. Model settings, adaptation rules, hyper-parameter grids, ensemble priors and analysis choices were developed while their results were known. v4.1 is therefore a **development run**. Its p-values and CIs describe these datasets under the stated model; they are not a confirmatory test of the method.

A confirmatory test is planned for v4.2: the same frozen pipeline, run once on motor-imagery datasets never used by this project, with a confirmatory plan written after v4.1 and before any held-out result (section 6).

## 2. Question and estimand

For a new user of a motor-imagery BCI, how much do the labels of 20 calibration trials improve a model trained on other people?

- Unit: subject. Per subject, Δ = FT − ZS balanced accuracy (pp) on the trials after the calibration trials.
- ZS: source model applied without any label of the subject; the subject's calibration trials are used, unlabelled, for Euclidean alignment.
- FT: the same model adapted with the labels of the calibration trials (feature recentring, analytical LDA update, deep-head fine-tuning; unchanged since v3.5).
- Calibration trials: the first 10 per class in recording order; capped at 45% of a subject's trials (some PhysionetMI, Liu2024 and Shin2017A subjects get fewer; reported in Stage A).
- Dataset-level estimand: mean Δ over the subjects of a dataset. Pooled estimand: random-effects mean over datasets.

## 3. Primary analysis (unchanged since v3.5)

Stage B-1: for each of the 5 models (FBCSP, TS-LDA, EEGNet-DANN, Ensemble FBCSP+DANN, Ensemble FBCSP+TS+DANN), DerSimonian-Laird random-effects pooling of the per-dataset mean Δ with SE = SD/√n, CI and p from the modified Hartung-Knapp-Sidik-Jonkman method (variance multiplier at least 1, t with k−1 df). Holm correction over the 5 models. Primary dataset set: Core-5 (all except Liu2024 and Shin2017A). All-7 co-reported. alpha = 0.05, two-sided. A model is called "statistically significant" only if its Holm-adjusted p < 0.05 in Core-5.

## 4. Protocol corrections in v4.1 (decided before any v4.x result)

These change the numbers relative to v3.5. They correct the procedure; they were not chosen to improve any result, and their direction of effect is not known in advance.

1. **Nested inner validation that reproduces the outer protocol.** Up to v4.0 the inner-validation subjects of each fold (used to choose the number of features, LDA shrinkage, adaptation weight, blending weight and ensemble weights) had also trained the CSP filters, the tangent-space reference and the EEGNet-DANN, and were aligned with all of their trials. The validation scores were therefore those of seen subjects; this mainly favoured the deep model and its ensemble weight. Now the extractors and a separate inner EEGNet-DANN are trained on the inner-training subjects only, and every inner-validation subject is aligned with its calibration trials and scored on its remaining trials, exactly like a test subject. The outer models are trained on all training subjects as before.
2. **One FBCSP definition** (4 CSP components per band, CONFIG) in all stages; v4.0 Stages C-E used 6. The C-2 references are now the Stage B models.
3. **Ablations and controls reuse the settings of the model they are compared with**: ablated EEGNet backbones (C-2) and the EEGNet without GRL (E, E-4) use the adaptation settings of the full EEGNet-DANN of the same fold or pair, so only the ablated component differs.
4. Unused 'ERD' covariates (computed on all trials, partly on aligned data) are replaced by calibration-trial covariates (descriptive).

## 5. Secondary and exploratory analyses (fixed now; none changes the primary decision rule)

- B-1 secondary reading: 95% prediction interval for a new dataset (t with k−2 df); reading of the HKSJ CI against a smallest effect size of interest of **2 pp** (the same threshold as the B-2 loss audit since v3.x). v3.5 effects of about +0.4 to +1.5 pp were known when this value was written down, so the 2 pp reading is descriptive only. The CI upper bound ("the CI excludes average gains above X pp") is reported for every model so that readers can apply their own threshold.
- B-1 sensitivity: Core-5 with PhysionetMI subjects 88, 89, 92, 100, 104, 106 removed (known recording/annotation problems).
- B-2 to B-4: as in v4.0 (loss audit with exact null; subject-level REML model with null calibration; minP and gatekeeping as multiplicity sensitivity).
- B-5 (secondary): the same pooling for the change in ROC-AUC and in Brier score; AUC separates threshold re-centring from better class separation.
- B-6 (exploratory): within-dataset Spearman correlation of Δ with two calibration-trial covariates (zero-shot accuracy on the calibration trials; mu lateralisation contrast), pooled with Fisher's z. Covariates use no evaluation trial.
- C-1: repeated cross-validation on PhysionetMI, Cho2017, BNCI2014_001 (Stage B + 2 replicates with new subject partitions and seeds; full pipeline incl. ensembles). Reported: SD of the dataset-mean Δ across replicates versus the B-1 SE. Not used to change the B-1 SE in this run.
- C-2, C-3, D, E, E-4 as described in docs/METHODS.md.
- R: Stage B of BNCI2014_001 recomputed with the weight cache off; must match Stage B.
- EEGNet training-loss curves: diagnostic only; the number of epochs (10) is not changed in v4.1.

## 6. Held-out (confirmatory) study, v4.2 - rules fixed now

Eligibility of a held-out dataset (applied mechanically, before any held-out result):

1. Available in the installed MOABB, never used by this project, motor imagery with left-hand and right-hand classes (only these two classes are used).
2. First session only; same preprocessing as the development data (MOABB 1-40 Hz IIR, 160 Hz, 0.5 s after the cue to 4.0 s or the trial end, CAR, the 21-channel sensorimotor grid).
3. A subject is included if it has at least 60 left/right trials (20 calibration + at least 40 evaluation trials). A dataset is included if at least 10 subjects qualify and at least 12 of the 21 grid channels exist.
4. A dataset may be left out only for a practical reason stated before evaluation (for example download size), never because of its results.

The confirmatory hypothesis (which model, one- or two-sided, which test for the small number of held-out datasets) is chosen after v4.1 from the development results and written into `docs/CONFIRMATORY_PLAN.md` before the held-out evaluation is run. The held-out evaluation runs once; its result is reported whatever it is.

## 7. What v4.1 does not do (considered, not adopted)

- Leave-one-subject-out for the small datasets: 8 instead of 7 training subjects for BNCI2014_001 at almost twice the cost; the 5-fold split is the pre-specified protocol.
- More EEGNet epochs: a method change after v3.5 results; the convergence diagnostic is recorded first.
- Removing the PhysionetMI recording-anomaly subjects from the primary set: reported as a sensitivity analysis instead.
- Using the 2 pp threshold or the LME as the decision rule: both stay secondary.
- Trial-level mixed models or Bayesian random-effects meta-analysis: possible later sensitivity analyses; not needed for the question as stated.
