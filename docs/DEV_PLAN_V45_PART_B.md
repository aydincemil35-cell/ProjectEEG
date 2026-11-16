# ProjectEEG v4.5 Part B addendum: TSMNet and EEG-SimpleConv

Written on 2026-11-14 for docs/DEV_PLAN_V45.md section 9, frozen before the first Part B run. The SHA-256 of this file (12 hex,
line endings normalised) is in `code/v45b_settings.py` (`FROZEN_ADDENDUM_HASH`), in the Part B lock and in the report. The
hash of the implementation is stated at the end; the run refuses to start if any of them differs. Plain text only.

## 1. Status and what was known when this was written

- Part A (sections 2-8 of the plan) was run, locked and reported before this addendum (release 4.5.4, 2026-11-14). Its
  results were known when the implementation choices below were made.
- The plan fixed in advance: the two models, that a new model replaces a member and is not added, and the rule (section 4
  below). This addendum fixes what the plan left open: which member TSMNet may replace, how its domain normalisation is made
  causal, the training settings, and the outputs.
- Disclosed: TSMNet is compared with TS-LDA (the user's decision of 2026-11-14, on the ground that both are covariance /
  tangent-space models). In Part A, TS-LDA was the weakest of the three members (ensemble session 2, Carry_CTTEA: TS-LDA
  71.85%, EEGNet-DANN 73.56%), so this choice makes the replacement rule easier to pass than a comparison with EEGNet-DANN
  would. The report therefore also prints, descriptively, TSMNet against EEGNet-DANN (the strongest member), and the
  variant ensemble against the Part A ensemble in every arm (section 5).
- Development evidence only: no test, no alpha, unadjusted 95% intervals, as Part A.

## 2. Data, protocol and arms

Unchanged from Part A: the session-1 checkpoints and the session-2 build of Lee2019_MI (54), BNCI2014_001 (9) and
Stieger2021 (60) with manifest e996a207cb41; the three replicates; the frozen population models; the protocol C split of
both sessions; the six session-2 arms and three session-1 arms; balanced accuracy averaged over replicates per subject.
Each new model is trained on the same training subjects of every fold as the frozen models.

## 3. The two models

EEG-SimpleConv (El Ouahidi et al. 2024), a control of the EEGNet-DANN architecture:
- Network: average pooling by 2 (160 Hz to 80 Hz), embedding convolution (64 filters, kernel 8), then 2 blocks of two
  convolutions (kernel 8, BatchNorm, ReLU) and max-pooling by 2, the width growing by sqrt(2) per block (64, 91, 129),
  global average over time, linear class head and linear domain head.
- Everything else is the frozen EEGNet-DANN path: same inputs (each subject aligned by its own EA), the frozen training loop
  (domain-adversarial head, prototype loss, label smoothing, max-norm, 10 epochs), the frozen personalisation, and the
  adaptation settings (target_ratio, blend_alpha) of the EEGNet-DANN model of the same fold (as the v4.3 backbone control).
- Not as in the paper: no mixup, no subject-classification head (our domain-adversarial head instead), no test-time
  BatchNorm statistics (they would use later trials), no resampling filter (average pooling).

TSMNet (Kobler et al. 2022):
- Network (paper, Table 4): temporal convolution (4 filters, reflection padding), spatial convolution over all channels
  (40 filters), covariance pooling (40 x 40), BiMap to 20 x 20 with orthonormal columns, ReEig (threshold 1e-4), domain
  normalisation, LogEig (210 features), linear head.
- Domain normalisation (our SPDDSMBN): the domain mean G is one Karcher-flow step from the log-Euclidean mean of the
  domain's matrices; the dispersion s2 is the mean squared affine-invariant distance to G; the output is
  nu / sqrt(s2 + 1e-5) x logm(G^(-1/2) Z G^(-1/2)), with one learned dispersion parameter nu shared by all domains and the
  domain means of the output fixed to the identity (the paper's section 4).
- Domains: in training, the trials of one subject within a batch (domain-balanced batches: 5 subjects x 10 trials); after
  training, for the features of the deep-LDA head, all training trials of a subject. In evaluation the domain statistics
  take the place of the alignment of the other systems:
  - ZS_Static and FT_New: the 20 calibration trials of the session (unlabelled for ZS);
  - ZS_CTTEA: the calibration trials and the evaluation trials 1..t, recomputed for every t (causal);
  - Carry, Carry_CTTEA: session-1 trials with labels, normalised by all session-1 trials of the subject; session-2 trials by
    the static or causal statistics;
  - Carry_FT_New: session-1 trials (session-1 statistics) and the 20 calibration trials (static statistics);
  - session 1: ZS_Static, ZS_CTTEA and FT_New on its protocol C split, the same way.
- Input: the CAR-referenced trials without EA (the normalisation is the network's own domain adaptation).
- Personalisation: the frozen one (feature standardisation, deep-LDA head fusion, gated recentring, head fine-tuning with
  L2-SP, blend of the recentred prior), on the tangent features; the frozen default settings target_ratio 0.25 and
  blend_alpha 0.45 (no inner tuning).
- Training: cross-entropy, Adam, learning rate 1e-3, weight decay 1e-4 (not on the BiMap matrix), 20 epochs, no early
  stopping. Not as in the paper: 20 instead of 50 epochs and no selection by validation loss (run time); Adam with an
  orthogonal parametrisation of the BiMap matrix instead of Riemannian Adam; the batch statistics are used in training in
  place of the paper's momentum estimates; temporal kernel 17 samples at 160 Hz (the paper's 25 at 250 Hz, about 100 ms);
  our preprocessing (the checkpoints') instead of the paper's 4-36 Hz band-pass and windows; a ridge of 1e-4 times the mean
  eigenvalue on the 40 x 40 covariance.
- Causality: no statistic of a trial uses a later trial; tested in tests/test_partb_spd.py (NumPy, stand-in matrices) and
  tests/test_partb_torch.py (the real network).

## 4. The rule of plan section 9

For each new model and the member it may replace (TSMNet and TS-LDA; EEG-SimpleConv and EEGNet-DANN): the subject-level
difference new - replaced of absolute balanced accuracy, mean over subjects with its bootstrap interval, in four cells:
ZS_Static and FT_New, session 1 and session 2. The new model may replace the member in a later protocol only if all four
lower bounds are >= -0.5 pp ("may replace"); otherwise "does not replace". Nothing is selected or changed automatically.

## 5. Descriptive outputs

- The same difference for every other arm, including Carry_CTTEA (the arm selected by Part A).
- TSMNet - EEGNet-DANN, every arm and session (descriptive; not a rule).
- The variant ensembles "Ensemble FBCSP+TSMNet+DANN" and "Ensemble FBCSP+TS+SimpleConv" (equal-weight means) against the
  Part A ensemble, every arm and session.
- Contrasts X1-X6 (plan section 5) and arm means of the new models and the variant ensembles; the selection rule of plan
  section 7 applied to the variant ensembles.

## 6. Fail-closed checks of the run

- Frozen: the Part A frozen system, plan, settings and amendment 1 (as in Part A), and the Part B settings, this addendum and
  the implementation hash below.
- Part B runs in the results folder of Part A and refuses to start without the Part A lock. It writes its own tables
  (V45B_*), markers (stage V45B), lock (logs/v45b_lock.json) and report; it never writes a Part A table.
- The Part A systems are recomputed in every unit and must equal the locked Part A table (balanced accuracy and Brier score,
  every row, up to 1e-12); EEGNet-DANN is also run through the Part B functions and must equal Part A (0 difference). Either
  failing, or an incomplete set of units, stops the analysis.
- Before the real run: tests/test_partb_torch.py with the real torch, and the smoke test (`python code/main.py --v45b --smoke`).

## 7. Running it

Analysis environment, same folder as Part A: `python code/main.py --v45b`. One worker. Run time is not known before the
smoke test; it is reported. Send back `ProjectEEG_v<release>_partB_results.zip`.

Implementation hash: e7c74de8a475
