The v4.3.0 run as it was made (code release 4.3.0 with the user's ensemble.py change, 4.3.0-local; see
docs/CHANGELOG.md). Copied unchanged from the results the user sent back on 2026-10-29 (results/tables and
results/logs/provenance.json of that run).

In that run, scikit-learn rejected a probability of 1.0000000119208867 and 5 Dreyer2023 folds lost every
EEGNet-DANN-based model (replicate 2 folds 1 and 4; replicate 3 folds 1, 3 and 4).

Stage H-C of code release 4.3.1 compares every row here with the new run (H_v430_comparison.csv), and the report
shows the v4.3.0 decisions (H_decisions.csv) next to the v4.3.1 decisions. The v4.3.1 run governs D1-D4.
