"""Code release of ProjectEEG (from 4.4.2 on; 4.5.0 = the v4.5 cross-session study; 4.5.1 = 4.5.0 plus the 4.4.3 technical fixes; 4.5.2 = session 2 of Stieger2021 is read; 4.5.3 = amendment 1, rule S3 for datasets with variable trial counts; 4.5.4 = fixes from the code review of 2026-11-14; 4.5.5 = v4.5 Part B, TSMNet and EEG-SimpleConv; 4.6.0 = the v4.6 confirmatory study on session 2 of pool c; 4.7.0 = the v4.7 confirmatory study on unseen datasets; 4.7.1 = build47.py and main.py compile with Python 3.11, the Python of eeg_data; 4.7.2 = the corrected v4.7 analysis of
docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, a declared deviation: data rules R1-R4, run-health records G1-G3, results_v472/); 4.8.0 = the read-only v4.8 data inventory (code/inventory48.py, results_v48/); 4.8.1 = the descriptive v4.8 analysis
(docs/DESCRIPTIVE_PLAN_V48.md, code/build48.py, preflight48.py, unit48.py, run48.py, analysis48.py, report48.py; results_v48/); 4.8.2 = fixes
of the v4.8 code before its run; 4.9.0 = the leakage and unit-error study for the BCI Meeting 2027 (docs/LEAKAGE_PLAN_BCI27.md,
code/bci27_settings.py, bci27.py, run_bci27.py, analysis_bci27.py; results_bci2027/); 4.9.1 = fixes of the BCI 2027
run and summaries before its run (completeness gate, fallback rule, realistic effects; plan and unit keys unchanged); 4.9.2 =
fixes of the BCI 2027 report layer before its run (git line and C2 setting of --report-only from their records, real-errors
collapse shares, natural-EA real shift, thresholds on values rounded to 1e-9 pp, NaN collapse shares, stale summary tables
removed; plan, settings, bci27.py and unit keys unchanged); 4.9.3 = fixes from the review of 4.9.2 before its run (a stop in
a locked results folder changes none of its files and writes reports/BCI27_STOP_REPORT.md; later runs and the live state in
the git line; exact row composition and finite C3 parts in the completeness gate; tools/ and docs/ in the Python 3.11
check; zero-shot tests with EA off and an isolation test; plan, settings, bci27.py and unit keys unchanged).

config.py and data_io.py are part of the key of every finished evaluation unit (stages.CORE_MODULES): any byte changed
in them makes every unit of the locked v4.4.0 analysis count as unfinished. From release 4.4.2 they stay byte-identical
to release 4.4.0, so the release number lives here. Importing this module sets config.CODE_RELEASE, which still reads
"4.4.0" in config.py. The release is a label: it is not part of CONFIG and changes no result.
"""
import config

CODE_RELEASE = "4.9.3"
config.CODE_RELEASE = CODE_RELEASE
