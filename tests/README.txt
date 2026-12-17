Tests (run from the ProjectEEG_v4.5 folder, in the analysis environment; they need numpy/scipy/sklearn/pandas/matplotlib.
Seven of them also import mne or torch (test_cross_session, test_online_alignment, test_no_leakage, test_equivalence,
test_probability_clip, test_ensemble_and_audit, test_model_cache_logic); moabb can be absent - the build tests bring their
own fake MNE/MOABB modules):
  python tests/test_frozen.py              models.py / pipeline settings equal v4.1; evaluation.py equals v4.1 apart from the
                                           4.3.1 probability clip; the v4.3.1 system files; v4.2, v4.3, v4.4 and v4.5 plan and
                                           settings hashes; no later module reaches the frozen code; 4.7.2: the v4.7.2 frozen
                                           check (v4.7 rows, amendment 1, v4.7.2 settings, six v4.7 modules of 4.7.1);
                                           4.8.2: the v4.8 frozen check (42 rows, plan 3a6e6665bafa, CONFIG V48
                                           2ee95f23738d) and no earlier module imports a v4.8 module
  python tests/test_py311_syntax.py       4.7.1: every .py file compiles with the running Python, without a warning;
                                           run it also in eeg_data (Python 3.11); under 3.12+ a token scan flags f-strings
                                           that Python 3.11 rejects
  python tests/test_bci27.py              4.9.0, the leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md): plan,
                                           CONFIG BCI27 and build48.py as frozen (45 rows); derive_cache identical to
                                           evaluation.prepare_global_covariance_cache for clean data and added copies (EA
                                           on and off), within float32 rounding for factors; C3/C2/U conditions, seeds,
                                           seed targets; 672 units in the plan's order (451 without C2); test labels do not
                                           change predictions; paired effects, collapse shares and the fallback rule;
                                           4.9.2: real shift beside the natural EA setting, real-errors collapse shares,
                                           thresholds on values rounded to 1e-9 pp, NaN collapse shares, stale tables
                                           removed, git line and C2 setting from their records;
                                           4.9.3: zero-shot with EA on and off, isolation of two test subjects in one
                                           fold, later runs in the git line, NaN clamp share (S3); end to end in a
                                           locked folder: stops change no file and write the stop report (M1), git
                                           states of later runs and of --report-only (M2), strict completeness (D1),
                                           --bci27-skip-c2 against the run record (S1), C2 interrupted (S2)
  python tests/run_synthetic_bci27.py [--keep]
                                           4.9.0 end to end on synthetic v4.8 / v4.7 folders: import fail closed and read
                                           only; git gate; full run with stand-in networks; completeness gate; resume
                                           (every unit reloaded, same rows); C2 added later; lock refuses changed settings;
                                           report-only; smoke run with the real networks when torch is installed;
                                           4.9.2: report-only after a run without C2 (C2 setting and git state from the
                                           records), real-errors collapse table, stale summary tables deleted on a failed
                                           gate
  python tests/test_v48_run.py            4.8.1, the descriptive v4.8 analysis (docs/DESCRIPTIVE_PLAN_V48.md): plan and
                                           CONFIG V48 as frozen (42 frozen rows); the lists of CONFIG V48 agree with each
                                           other; no old module imports a v4.8 module; 72 units, Stage R first; the
                                           two-session unit = unit46.v46_unit row for row and the single-session unit = its
                                           session-1 rows (stand-in networks); preflight rules; small K, harm-share rounding,
                                           S2/S3 flags; reproduction comparison; SHA-checked import; 4.8.2: R3 acts
                                           only between subject-sessions left in by rules 1 and 3; the git gate on a
                                           temporary repository (uncommitted plan, code or docs, unpushed commit)
  python tests/run_synthetic_v48.py [--smoke]
                                           4.8.1 end to end on four synthetic earlier project folders with planted data
                                           problems: the 4.8.0 inventory, --v48-import (fail closed, read only), --v48 stops
                                           without the import, without a pushed plan, on a preflight difference and on a
                                           Stage R difference; 'locked' rows made by unit46/unit472 reproduced; resume;
                                           Q1/Q2/Q3 and sensitivity rows recomputed; Part B reported; NaN gate; lock;
                                           --v48-skip-git-check recorded; 4.8.2: the datasets reported apart have their
                                           own rows, S5/S7 only where they apply, no Reference_Drift columns in
                                           V48_subjects.csv, every model in report section H, --report-only keeps
                                           Stage V and Stage R; --smoke: main.py --v48 --smoke (5 units)
  python tests/test_v48_inventory.py      4.8.0, read-only data inventory on three synthetic project folders (no MNE, no
                                           torch): planted volt-scaled subject, repeated trial, class-sorted labels, trial
                                           above 5,000 uV, flat channel, exact copy, near copy across sessions and across
                                           datasets, average reference (rank), volt-scaled session 2; nothing else reported;
                                           source folders byte-identical afterwards; near-copy scan = brute force; STOPs
                                           (copy differs, file differs from its manifest, hand-edited manifest, not the v4.4
                                           checkpoint); missing dataset -> exit 1; main.py --v48-inventory end to end
  python tests/test_v472_build.py        4.7.2, amendment 1 (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md) section 3: median
                                           trial SD, R1 factor and copies (4.7.1 files untouched), R2 gate, R3 scan in three
                                           bands (exact copy, near copy, half copied, partial, repeats in one session), R4,
                                           trials above 5,000 microvolts; build on synthetic 4.7.1-like data; STOPs (partial
                                           copy, dead channel, file above 500 microvolts; a stop stays); the raw check on fake
                                           OpenNeuro files through the unsigned address (fake MNE): pass, a 1% change stops,
                                           a passed check is reused. Run it in eeg_data too (Python 3.11)
  python tests/test_v472_analysis.py      4.7.2: settings and frozen check (34 rows); no old module imports a v4.7.2
                                           module; unit472 gives exactly unit47's BAcc and Brier (stand-in networks); G1
                                           P1_SD; G2 clamp share (all / half at the floor, float32 lower bound); S1-S3 rows
                                           and their descriptive p recomputed by hand; locked-vs-corrected table
  python tests/run_synthetic_v472.py [--smoke]
                                           4.7.2 end to end: --v472-build (raw check stubbed), --v472 stops without a pushed
                                           amendment commit (git replaced by a stand-in), runs and resumes, outputs only in
                                           results_v472/, duplicates not evaluated, H1/H2 and S1/S2 recomputed, G1-G3 and
                                           data-rule tables, report sections, NaN gate, lock, --v472-skip-git-check recorded;
                                           --smoke: main.py --v472 --smoke (18 units)
  python tests/test_v47_analysis.py       4.7.0: v4.7 settings (frozen check = the v4.6 rows + plan, settings, unit46.py;
                                           replicates, arms, system, comparator); the build's protocol C check equals
                                           split_subject_trials + causal_split (3000 label sequences); unit47's session path
                                           gives exactly v4.6's session-1 probabilities (stand-in networks); subject values
                                           (replicates, then sessions), H1 non-inferiority, fixed sequence, < 2 datasets,
                                           harm rounding, sensitivity; completeness gate
  python tests/test_v47_loaders.py        4.7.0, no MNE: window arithmetic (data_io / MOABB), EDF reader (scaling,
                                           annotations signal, blank calibration, n_records -1), events.tsv rules
                                           (duplicates, gaps, labels, Ma2022 timelines), MAT detection and cross-check,
                                           pinned listings and downloads (size, MD5, ETag)
  python tests/test_v47_build.py          4.7.0, v4.7 build on fake MNE/MOABB and fake OpenNeuro/figshare servers: loader
                                           equivalence (pass; failure stops before any v4.7 request), release check,
                                           probe (MAT cross-check), missing / short / duplicated / blocked / other-timeline
                                           sessions, count rule, O2 and test set, stored npz, load_session, check_manifest
                                           (hand edit, changed file), resume without downloads, import
  python tests/run_synthetic_v47.py [--smoke]
                                           4.7.0, the v4.7 analysis end to end on synthetic data (stand-in networks, 3
                                           replicates): resume, rows, subject values, H1/H2 recomputed with independent
                                           sign-flip code, test set without the O2-failing dataset, system = mean of its
                                           three members, completeness, lock; --smoke: main.py --v47 --smoke (18 units)
  python tests/test_v46_analysis.py       4.6.0: v4.6 settings (frozen hashes; the v4.4 audit and v4.5 S3 values build46 reuses;
                                           comparator; light frozen check = run45b.frozen_check + v4.6 rows); H1 is a
                                           non-inferiority test (shift +0.5, p as stats.signflip_test); fixed sequence; harm
                                           shares after rounding; HKSJ/PI; completeness gate (missing replicate, duplicate,
                                           eigenvalue below 0.9e-4, failed unit)
  python tests/test_v46_build.py          4.6.0, v4.6 build on fake MOABB: S1 stop per dataset (others go on, not rebuilt),
                                           dataset rule, event audit on session 2, positional sessions (Farabbi2020), Ma2022
                                           session 1 built with the v4.4 rules, Zhou2020 audit of sessions 1-2 (a skipped run
                                           stops it), test set and O2, session-2 files, no download left, check_manifest
                                           (incomplete / hand-edited / changed file refused), import (a changed checkpoint is
                                           not copied)
  python tests/run_synthetic_v46.py [--smoke]
                                           4.6.0, the v4.6 analysis end to end on synthetic data (stand-in networks): resume,
                                           rows, system = mean of its three members, H1/H2 recomputed with independent
                                           sign-flip code, test set without the O2-failing dataset, diagnostics, report-only
                                           needs the lock, the lock refuses a changed manifest, completeness catches NaN Brier
  python tests/test_partb_spd.py           4.5.5, Part B without torch: SPD statistics and tangent features; the running
                                           statistics are causal; TSMNet arms (stand-in matrices, real Part B code): a later
                                           trial changes no earlier output, label use per arm, session-1 use; the Part B
                                           settings, addendum and implementation hashes are as frozen
  python tests/test_partb_torch.py         4.5.5, Part B with the REAL torch (analysis environment; fails if torch is
                                           missing): gradients of the spectral functions, torch statistics = NumPy, TSMNet and
                                           EEG-SimpleConv networks, fit / weight cache / determinism, batch-independent SPD
                                           matrices and features, causality of the TSMNet arms with the real network
  python tests/run_synthetic_v45b.py       4.5.5, Part B end to end on synthetic data (stand-in networks): refuses without
                                           Part A, resume, rows, EEGNet-DANN check 0, exact agreement with the Part A table,
                                           replacement rule recomputed, variant ensembles, report, lock
  python tests/test_cross_session.py       v4.5 carry-over: equals the v4.1 personalisation when the labelled set is the 20
                                           calibration trials; causality (a later evaluation trial changes no earlier output);
                                           ZS arms do not depend on labels (FBCSP); session 1 and session 2 aligned by their
                                           own reference; labelled-set effects on the arms
  python tests/test_session2_sessions.py   4.5.2: the session-2 loader reads sessions 1 and 2 (Stieger2021's session-1
                                           settings select session 1 only); config.py unchanged; a loader limited to one
                                           session stops the build; an incomplete pair of session files is deleted; 4.5.3: its log
                                           goes to a temporary folder
  python tests/test_v454_checks.py         4.5.4 (code review of 2026-11-14): a lost fold or unit stops the analysis
                                           (completeness gate, H1); Spearman resamples use mid-ranks and give a fixed
                                           interval with ties (M1); the recovered share is not printed when the loss is
                                           not above 0 and its undefined share is counted (M2); a hand-edited manifest is
                                           refused (M3); a changed data_io.py fails the run-time frozen check (M5); the
                                           lock records the unit keys and refuses changed unit code (M4); --fresh keeps
                                           a locked results folder; decision wording and undetermined rows (L4)
  python tests/test_s3_amendment.py        4.5.3: amendment 1 (rule S3) has its frozen hashes; the real trial counts of the
                                           2026-11-13 build pass (Stieger2021 by the median test, Lee2019_MI and BNCI2014_001
                                           by the modal test); half the trials, or more than 10% off the modal count with
                                           fixed counts, still stops; on fake MOABB: median test end to end, a dataset stopped
                                           by the 4.5.2 rule is included from its saved files (probe subject only downloaded),
                                           a 4.5.2 manifest is annotated without a download and refused by the analysis before
  python tests/test_session2_builder.py    v4.5 session-2 build on fake MOABB: rules S1-S5 (session-1 reproduction, missing
                                           second session, trial counts, sample length, manifest), pending/stopped exit codes,
                                           raw-file deletion, resume
  python tests/run_synthetic_v45.py [--smoke] [--workers 2]
                                           the v4.5 study end to end on synthetic data: manifest and SHA-256, units, resume,
                                           contrasts / decisions / selection recomputed with independent code, a changed
                                           manifest and a changed session-2 file are refused, report, figures
  python tests/test_release_442.py         4.4.2: core code hash and config hash equal the locked v4.4.0 run (unit keys
                                           unchanged); reference/v4.4.0 manifest gives its hash
  python tests/test_release_443.py         4.4.3: markers written in another folder are reloaded by file name (key and marker
                                           unchanged), reasons for recomputing; the declared correction on a locked, draft,
                                           fresh or recorded manifest; data-environment fingerprint and --recheck-env;
                                           OneDrive warning; lock files; .gitattributes / .gitignore
  python tests/test_poolc_build.py         v4.4 pool c build on fake MOABB/MNE: environment and data-environment checks
                                           (a failure stops before any candidate is read), discovery, declared exclusions,
                                           probe rules, event audit, trial-duration rule, strata, subject/dataset rules,
                                           retries, 'build failed', disk stop and resume, raw-file deletion, manifest
  python tests/run_synthetic_v44.py [--smoke] [--workers 2]
                                           the v4.4 analysis end to end on a synthetic pool c: manifest and SHA-256, H2 set
                                           from the order audit, Stage V, lock (a changed manifest is refused), units,
                                           resume, v4.1 rows equal a direct call, H1/H2 estimates, p-values and decisions
                                           recomputed, sensitivity, report, figures; 4.4.3: the whole project folder moved
                                           -> every finished unit reloaded by file name, none computed
  python tests/test_probability_clip.py    4.3.1: a probability of 1.0000000119 no longer stops a fold; in-range
                                           probabilities give exactly the v4.1 scores; the clip is the only change to
                                           evaluation.py; ensemble.mix output in [0, 1]
  python tests/test_v430_comparison.py     4.3.1: comparison with the v4.3.0 run (reference/v4.3.0): identical tables, new
                                           rows, a changed value and a missing row are each reported correctly
  python tests/test_online_alignment.py    v4.3 protocol C / CausalTTEA: reproduces v4.1 with a static reference; changing a
                                           later trial changes no earlier output; ZS outputs do not depend on the calibration
                                           labels; causal split
  python tests/test_ensemble_and_audit.py  v4.3 master ensemble (grid, lambda by leave-one-subject-out, ties, fallback) and the
                                           audits (runs test, Forenzo2023 rules F1/F2, run-file selection)
  python tests/run_synthetic_v43.py [--smoke] [--workers 2]   (--v43 mode)
                                           the v4.3 flow end to end on synthetic data: pools and order audit, Forenzo2023
                                           audit, SHA check, units, resume, v4.1 rows equal a direct call of the frozen
                                           function, estimates recomputed from the rows, decisions, report, figures
  python tests/test_stats.py               statistics (meta-analysis, REML model incl. expected-information df, multiplicity,
                                           exact null, sign-flip test, fixed sequence)
  python tests/test_heldout_builder.py     held-out eligibility, build, deletion without re-download, resume, retries,
                                           probe failures over two runs, download provider, disk-space stop, rename fix,
                                           channel order, first session, window, manifest, lock (fake MOABB)
  python tests/test_heldout_disk.py        disk handling (4.2.2): inventory, deletion of finished candidates, order and
                                           postponing, store reuse, NEMAR mirror after a 403, Yang2025 archive in place,
                                           stale extractions, --keep-raw (fake MOABB)
  python tests/test_equivalence.py         speed-ups give the same numbers as the v3.5 code paths
  python tests/test_model_cache_logic.py   control flow of the EEGNet weight cache (fake torch)
  python tests/test_no_leakage.py          inner-validation subjects never train the models used for tuning
  python tests/run_synthetic_confirmatory.py [--workers 3] [--smoke]
                                           the v4.2 flow end to end on synthetic held-out data
  python tests/run_synthetic_pipeline.py [--workers 3] [--default-config]
                                           the development stages (--development) on synthetic data
The synthetic tests check orchestration, rules and leakage; they say nothing about accuracy.
