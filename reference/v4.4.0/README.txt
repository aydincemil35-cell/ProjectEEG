The locked v4.4.0 analysis (code release 4.4.0), as sent back on 2026-11-01: the manifest it was locked on
(manifest hash e7651fe14ccc), the lock, the pools, the confirmatory tests, the per-dataset test outcomes, the
sensitivity rows and the report. Copied unchanged from ProjectEEG_v4.4.0_results.zip.

Code release 4.4.2 rebuilds Zhou2020 (a declared deviation, docs/CHANGELOG.md and plan section 10). It reads this folder
to (1) check that every other dataset of the corrected manifest is exactly the locked build (same status, subjects and
checkpoint SHA-256) and (2) report the locked tests next to the corrected ones. Nothing here is changed by any run.
