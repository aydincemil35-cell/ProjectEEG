"""
ProjectEEG v4.7.2 - report (results_v472/reports/V472_REPORT.md), docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md section 6.

The amendment as a declared deviation with its hash and the public commit; the locked 4.7.1 and corrected 4.7.2 results
side by side; the data rules R1-R4 with the raw check; S1-S3; G1-G3; then the v4.7 report body (report47.write_report,
release 4.7.1, unchanged) on the corrected units.
"""
import os

import numpy as np
import pandas as pd

from config import PATHS
import v47_settings as v7
import v472_settings as v72
from v472_settings import V472
from report45b import _f, _md
import report47


def _tab(df, cols, fmt=None):
    if df is None or len(df) == 0:
        return "(none)\n"
    cols = [c for c in cols if c in df.columns]
    return _md(df, cols, fmt)


def _p(x):
    try:
        x = float(x)
    except Exception:
        return "-"
    return "-" if not np.isfinite(x) else f"{x:.5f}"


def _git_line(git):
    if not git:
        return "not recorded"
    if git.get("smoke"):
        return "not checked (smoke test)"
    if git.get("skipped"):
        return (f"NOT VERIFIED (--v472-skip-git-check): {git.get('reason', '')}; HEAD {git.get('head') or '-'}. The amendment "
                "requires a public commit before the run (section 2).")
    return (f"HEAD {git.get('head')}; amendment committed and unchanged: {bool(git.get('amendment_tracked')) and bool(git.get('amendment_clean'))}; "
            f"on remote branch(es): {', '.join(git.get('remote_branches') or []) or 'none'}"
            + (f"; uncommitted changes in code/docs/tests: {len(git.get('uncommitted') or [])}" if git.get("uncommitted") else ""))


def _where(path):
    """A folder inside the project as a relative path; outside it only its last two parts (no user path in the report)."""
    import config
    p, root = os.path.abspath(path), os.path.abspath(config.PROJECT_ROOT)
    if p.startswith(root + os.sep):
        return os.path.relpath(p, root).replace(os.sep, "/") + "/"
    return ".../" + "/".join(p.replace(os.sep, "/").rstrip("/").split("/")[-2:]) + "/"


def write_report(info, timer_rows, res):
    man = info.get("manifest") or {}
    prov = info.get("prov") or {}
    L = []
    L.append("# ProjectEEG v4.7.2 - corrected confirmatory analysis of v4.7 (declared deviation: amendment 1)\n")
    L.append(f"Run {prov.get('started', '')} | code release {prov.get('code_release', '')} | amendment {v72.amendment_hash()} | "
             f"v4.7.2 settings {v72.settings_hash()} | v4.7 plan {v7.plan_hash()} | v4.7 settings {v7.settings_hash()} | "
             f"manifest {man.get('manifest_hash', '')} (from the 4.7.1 manifest {man.get('source_manifest_hash', '')}) | total "
             f"{info.get('total_min', 0):.1f} min\n")
    if info.get("smoke"):
        L.append("**SMOKE TEST: stand-in data (BNCI2014_001 session 1 permuted with noise; some files scaled by 1e6, one "
                 "copied, one trial with a 6,000 microvolt value), 1 epoch, 2 replicates. The numbers are NOT results.**\n")
    L.append("**Declared deviation.** `docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md` (SHA-256 "
             f"{v72.amendment_hash()}, approved on 2026-12-03, frozen with code release 4.7.2), under section 11 of the v4.7 "
             "plan. Two errors in the published data were found after the locked 4.7.1 analysis: the scale of ds007221 (values "
             "about 1e6 too large in XEnvGraz and sub-37..73 of XEnvHybridGraz, microvolts in sub-74..84) and duplicated "
             "recordings (one XEnvHybridGraz pair, eight Ma2022 pairs). The rules R1-R4 were chosen after the locked results "
             "and after descriptive re-analyses of them (amendment section 2). H1 and H2 below are the confirmatory decisions "
             "of v4.7, whatever they show; the locked 4.7.1 analysis is reported beside them (section A).\n")
    L.append(f"Public commit of the amendment (amendment section 2): {_git_line(info.get('git'))}.\n")
    L.append("## A. Locked 4.7.1 and corrected 4.7.2 (amendment section 5)\n")
    L.append(_tab(res.get("locked_vs_corrected"), ["Hypothesis", "Dataset", "Locked_4.7.1_K_N", "Locked_4.7.1_Estimate_pp",
                                                    "Locked_4.7.1_CI", "Locked_4.7.1_p", "Locked_4.7.1_Decision",
                                                    "Corrected_4.7.2_K_N", "Corrected_4.7.2_Estimate_pp", "Corrected_4.7.2_CI",
                                                    "Corrected_4.7.2_p", "Corrected_4.7.2_Decision"],
                  {"Locked_4.7.1_Estimate_pp": _f, "Corrected_4.7.2_Estimate_pp": _f,
                   **{c: (lambda x: "" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x))
                      for c in ("Locked_4.7.1_CI", "Locked_4.7.1_p", "Locked_4.7.1_Decision", "Corrected_4.7.2_CI",
                                "Corrected_4.7.2_p", "Corrected_4.7.2_Decision", "Locked_4.7.1_K_N", "Corrected_4.7.2_K_N")}}))
    L.append("Locked 4.7.1 values as printed in its report (lock: plan b471eb0dbea4, settings cb9eee5b43e5, manifest "
             "ea63b24a9763). Per-dataset rows: mean D1 / D2 of the system (pp).\n")
    L.append("## B. Data rules of the amendment (section 3)\n")
    r1 = man.get("r1") or {}
    L.append(f"**R1 scale correction** (median trial SD above {r1.get('threshold', V472['r1']['threshold']):g} -> x "
             f"{r1.get('factor', V472['r1']['factor']):g}; ds007221 only). Median trial SD before and after, microvolts "
             "after R1 (tables/V472_R1_scale.csv):\n")
    L.append(_tab(res.get("r1"), ["Dataset", "Subject_Sessions", "Rescaled", "Median_SD_Before_Min", "Median_SD_Before_Max",
                                   "Median_SD_After_Min", "Median_SD_After_Max"],
                  {c: (lambda x: f"{float(x):.4g}") for c in ("Median_SD_Before_Min", "Median_SD_Before_Max",
                                                              "Median_SD_After_Min", "Median_SD_After_Max")}))
    rc = man.get("raw_check") or {}
    L.append(f"**R1 check** (three subject-sessions rebuilt from the raw files, OpenNeuro ds007221 1.0.3 through "
             f"{rc.get('base_url', V472['raw_check']['unsigned_base'])}; tolerance {V472['raw_check']['max_abs_diff_sd']} SD): "
             f"**{rc.get('status', '-')}**" + (" (reused from an earlier build run)" if rc.get("reused") else "")
             + (f" - {rc.get('reason')}" if rc.get("reason") else "") + ".\n")
    L.append(_tab(res.get("raw_check"), ["Dataset", "Subject", "Session", "Factor", "Expected_Factor", "Trials",
                                          "Max_Abs_Diff_SD", "Diag_vs_4.7.1_File_SD", "Files", "Bytes", "Sizes_Equal_Listing",
                                          "Status"],
                  {"Max_Abs_Diff_SD": lambda x: "-" if pd.isna(x) else f"{float(x):.2e}",
                   "Diag_vs_4.7.1_File_SD": lambda x: "-" if pd.isna(x) else f"{float(x):.3g}",
                   "Factor": lambda x: "-" if pd.isna(x) else f"{float(x):g}",
                   "Expected_Factor": lambda x: "-" if pd.isna(x) else f"{float(x):g}"}))
    L.append(f"**R2 scale gate** ({V472['r2']['min_median_sd']}-{V472['r2']['max_median_sd']} microvolts per subject-session, "
             f"largest / smallest <= {V472['r2']['max_ratio']:g} per dataset):\n")
    L.append(_tab(res.get("r2"), ["Dataset", "Subject_Sessions", "Min_uV", "Max_uV", "Ratio", "Expected_Range",
                                   "Expected_Ratio", "Passed"],
                  {"Min_uV": lambda x: f"{float(x):.3g}", "Max_uV": lambda x: f"{float(x):.3g}",
                   "Ratio": lambda x: f"{float(x):.3g}"}))
    r3 = man.get("r3") or {}
    L.append(f"**R3 duplicated recordings** (trial correlation above {r3.get('r_min', V472['r3']['r_min'])}; m = matching "
             "trials of the shorter subject-session; both subject-sessions of a duplicate pair are not usable): "
             f"{len(r3.get('pairs') or [])} pair(s), {len(r3.get('excluded') or [])} subject-sessions excluded; "
             f"same pairs as expected in the amendment: {r3.get('matches_expected')}.\n")
    L.append(_tab(res.get("r3"), ["Source", "A", "B", "Trials_A", "Trials_B", "m", "Shorter", "Max_r", "Band"],
                  {"Max_r": lambda x: f"{float(x):.6f}"}))
    cnt = man.get("counts") or {}
    L.append(f"Subject-sessions: {cnt.get('subject_sessions_after', '-')} of {cnt.get('subject_sessions_before', '-')} usable "
             f"(expected {cnt.get('expected_after', '-')} of {cnt.get('expected_before', '-')}); subjects "
             f"{cnt.get('subjects', '-')} (expected {cnt.get('expected_subjects', '-')}). Test set: "
             f"{', '.join(man.get('test_set') or []) or 'none'}.\n")
    r4 = man.get("r4") or {}
    sm = r4.get("smallest") or {}
    L.append(f"**R4 dead channels** (channel SD below {V472['r4']['min_ratio']:g} x the session's median channel SD): "
             f"{'none' if r4.get('passed') else r4.get('reason', '-')}; smallest ratio {_f(sm.get('ratio'), 4, False)} "
             f"({sm.get('subject_session', '-')} {sm.get('channel', '')}; expected about {V472['expected']['r4_min_ratio']}).\n")
    sp = man.get("spikes") or {}
    L.append(f"**Trials above {V472['spike_uV']:g} microvolts** (kept; no trial is removed; same trials as listed in the "
             f"amendment: {sp.get('matches_expected')}):\n")
    L.append(_tab(res.get("spikes"), ["Dataset", "Subject", "Session", "Trial", "Max_Abs_uV"],
                  {"Max_Abs_uV": lambda x: f"{float(x):,.0f}"}))
    L.append("## C. Sensitivity rows S1-S3 (descriptive; amendment section 5)\n")
    L.append("Removed from evaluation only (training unchanged). The p values use the plan's test, seeds and margin but are "
             "descriptive, not decisions.\n")
    L.append(_tab(res.get("s_rows"), ["Hypothesis", "Analysis", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi",
                                       "p_one_sided_descriptive", "Removed"],
                  {"Estimate_pp": _f, "CI95_Lo": _f, "CI95_Hi": _f, "p_one_sided_descriptive": _p,
                   "K": lambda x: "" if pd.isna(x) else str(int(x)), "N": lambda x: "" if pd.isna(x) else str(int(x)),
                   "Removed": lambda x: str(x)[:200]}))
    L.append("## D. Run health G1-G3 (no rule; amendment section 4)\n")
    L.append(f"**G1 constant output** (SD over the evaluation trials of the class-1 probability below {V472['g1']['min_sd']:g}; "
             "per subject-session and replicate, any of the 6 systems x 3 arms):\n")
    L.append(_tab(res.get("g1"), ["Dataset", "Session", "Subject_Session_Replicates", "Flagged", "Flagged_Subjects",
                                   "Smallest_P1_SD"], {"Smallest_P1_SD": lambda x: f"{float(x):.3g}"}))
    L.append(_tab(res.get("g1_models"), ["Model", "Arm", "Rows", "Rows_Below_1e-6", "Smallest_P1_SD", "Median_P1_SD"],
                  {"Smallest_P1_SD": lambda x: f"{float(x):.3g}", "Median_P1_SD": lambda x: f"{float(x):.3g}"}))
    L.append(f"**G2 ReEig clamp share** of TSMNet (eigenvalues at or below {V472['g2']['eps']:g} x (1 + "
             f"{V472['g2']['rel_tol']:g}); flagged above {100 * V472['g2']['flag_share']:.0f}%). TSMNet's SPD matrices are "
             "float32: eigenvalues held at the floor scatter by about 6e-8 x the largest eigenvalue of the matrix, so a "
             "matrix with all eigenvalues at the floor is counted fully, but partly clamped matrices are undercounted. "
             "Read the shares as a lower bound.\n")
    L.append(_tab(res.get("g2"), ["Dataset", "Session", "Folds", "Fold_Share_Median", "Fold_Share_Max", "Folds_Flagged",
                                   "Test_Subject_Session_Replicates", "Subject_Share_Max", "Subject_Sessions_Flagged"],
                  {"Fold_Share_Median": lambda x: f"{100 * float(x):.1f}%", "Fold_Share_Max": lambda x: f"{100 * float(x):.1f}%",
                   "Subject_Share_Max": lambda x: f"{100 * float(x):.1f}%"}))
    L.append(f"**G3 new caches.** Outputs in {os.path.basename(PATHS['results'])}/, caches in {_where(PATHS['cache'])} (models "
             "and covariances). Folds whose networks were loaded from the cache (for example after a restart):\n")
    L.append(_tab(res.get("g3"), ["Dataset", "Session", "Folds", "TSMNet_From_Cache", "EEGNet_DANN_From_Cache"]))
    L.append("**Reference_Drift** (tables/V472_subjects.csv; plan section 6, item 9) is reported as computed. It is known "
             "to be distorted by the common-average null direction in float32 and is not interpreted.\n")
    L.append("## The v4.7 analysis on the corrected data (plan sections 4-9; report47 of release 4.7.1)\n")
    body_path = report47.write_report(info, timer_rows, res)
    with open(body_path, "r", encoding="utf-8") as fh:
        body = fh.read().splitlines()
    os.remove(body_path)
    start = next((i for i, x in enumerate(body) if x.startswith("Plan: docs/CONFIRMATORY_PLAN_V47.md")), 0)
    for line in body[start:]:
        if line.startswith("**SMOKE TEST"):
            continue
        L.append(line.replace("tables/V47_", "tables/V472_"))
    path = os.path.join(PATHS["reports"], "V472_REPORT.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path
