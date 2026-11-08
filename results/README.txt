Filled by the v4.4 runs (docs/CONFIRMATORY_PLAN_V44.md):

  python code/main.py --v44-build   (data environment)
    logs/poolc_build.log            every step of the pool c build
    tables/V44_env_check.csv        data-environment check (Weibo2014, Brandl2020 subjects 1-2)

  python code/main.py               (analysis environment)
    reports/ProjectEEG_v4.4_confirmatory_report.txt   (main output)
    tables/V44_confirmatory_tests.csv                  H1 and H2: estimates, CIs, p-values, decisions
    tables/V44_test_datasets.csv, V44_sensitivity.csv  dataset means of the test outcomes; sensitivity analyses
    tables/V44_pools.csv, V44_order_audit*.csv         manifest summary, audits, trial order, H2 set
    tables/V44_S_*.csv, V44_C_*.csv                    protocol S and protocol C rows (per subject, fold, replicate)
    tables/V44_contrasts*.csv, V44_absolute_accuracy.csv   descriptive analyses (pools c and s)
    tables/V44_development_comparison.csv, V44_lateralisation.csv
    tables/V_verification.csv                          Stage V
    figures/FigP1_*.png, FigP2_*.png
    logs/                                              run.log, provenance, versions, v44_lock.json, copies of
                                                       v44_manifest.json and v44_pools.json

ProjectEEG_v4.4.0_results.zip (next to this folder) holds all of it and no EEG data.
