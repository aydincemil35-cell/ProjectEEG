Tests (run from the project folder; they need numpy/scipy/sklearn/pandas/matplotlib; torch/mne/moabb can be
absent - the held-out build test brings its own fake MNE/MOABB modules):
  python tests/test_frozen.py              models.py / pipeline settings equal v4.1; evaluation.py equals v4.1 apart from the
                                           4.3.1 probability clip; the v4.3.1 system files; v4.2, v4.3 and v4.4 plan and
                                           settings hashes; no later module reaches the frozen code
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
