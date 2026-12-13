"""Code release of ProjectEEG (from 4.4.2 on; 4.5.0 = the v4.5 cross-session study; 4.5.1 = 4.5.0 plus the 4.4.3 technical fixes; 4.5.2 = session 2 of Stieger2021 is read; 4.5.3 = amendment 1, rule S3 for datasets with variable trial counts; 4.5.4 = fixes from the code review of 2026-11-14; 4.5.5 = v4.5 Part B, TSMNet and EEG-SimpleConv; 4.6.0 = the v4.6 confirmatory study on session 2 of pool c; 4.7.0 = the v4.7 confirmatory study on unseen datasets; 4.7.1 = build47.py and main.py compile with Python 3.11, the Python of eeg_data; 4.7.2 = the corrected v4.7 analysis of
docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, a declared deviation: data rules R1-R4, run-health records G1-G3, results_v472/); 4.8.0 = the read-only v4.8 data inventory (code/inventory48.py, results_v48/); 4.8.1 = the descriptive v4.8 analysis
(docs/DESCRIPTIVE_PLAN_V48.md, code/build48.py, preflight48.py, unit48.py, run48.py, analysis48.py, report48.py; results_v48/).

config.py and data_io.py are part of the key of every finished evaluation unit (stages.CORE_MODULES): any byte changed
in them makes every unit of the locked v4.4.0 analysis count as unfinished. From release 4.4.2 they stay byte-identical
to release 4.4.0, so the release number lives here. Importing this module sets config.CODE_RELEASE, which still reads
"4.4.0" in config.py. The release is a label: it is not part of CONFIG and changes no result.
"""
import config

CODE_RELEASE = "4.8.2"
config.CODE_RELEASE = CODE_RELEASE
