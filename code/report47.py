"""
ProjectEEG v4.7 - report (results/reports/V47_REPORT.md), docs/CONFIRMATORY_PLAN_V47.md section 9.
"""
import os

import numpy as np
import pandas as pd

from config import PATHS
import v47_settings as v7
from v47_settings import V47
from report45b import _f, _md


def _ci(lo, hi, d=2):
    return f"[{_f(lo, d)}, {_f(hi, d)}]"


def _tab(df, cols, fmt=None):
    if df is None or len(df) == 0:
        return "(none)\n"
    cols = [c for c in cols if c in df.columns]
    return _md(df, cols, fmt)


def _pct(x):
    try:
        x = float(x)
    except Exception:
        return "-"
    return "-" if not np.isfinite(x) else f"{100 * x:.0f}%"


def write_report(info, timer_rows, res):
    L = []
    prov = info.get("prov") or {}
    man = info.get("manifest") or {}
    L.append("# ProjectEEG v4.7 - confirmatory test of a zero-label start on unseen datasets\n")
    L.append(f"Run {prov.get('started', '')} | code release {prov.get('code_release', '')} | plan {v7.plan_hash()} | settings "
             f"{v7.settings_hash()} | manifest {man.get('manifest_hash', '')} | total {info.get('total_min', 0):.1f} min\n")
    if info.get("smoke"):
        L.append("**SMOKE TEST: stand-in data (BNCI2014_001 session 1 permuted and noised for every dataset and session), 8 "
                 "subjects, 1 epoch, 2 replicates. The numbers are NOT results.**\n")
    L.append("Plan: docs/CONFIRMATORY_PLAN_V47.md (frozen 2026-11-20). System: the equal-weight ensemble of FBCSP, TSMNet and "
             "EEGNet-DANN, frozen as release 4.6.0. Every session of an unseen subject is an independent cold start; the subject "
             f"value is the mean over its sessions of the mean over {info.get('n_replicates', len(V47['replicates']))} "
             "replicates. Differences in percentage points (pp) of "
             "balanced accuracy. Inference is conditional on these datasets; two of them come from one lab.\n")
    eq = man.get("equivalence") or {}
    L.append(f"Loader equivalence (plan 3.4 rule 1): {eq.get('status', '-')}"
             + (f", max abs difference {_f(eq.get('max_abs_diff_sd'), 6, False)} SD of the checkpoint "
                f"({eq.get('dataset')} subject {eq.get('subject')}, {eq.get('new_trials')} trials)" if eq.get("max_abs_diff_sd") is not None else "")
             + ".\n")
    comp = info.get("completeness")
    if comp is not None and len(comp):
        L.append(f"Completeness gate: {int(comp['Ok'].sum())} of {len(comp)} checks passed (tables/V47_completeness.csv).\n")
    if info.get("stage_v"):
        L.append(f"Stage V: {info['stage_v']}.\n")
    t = res.get("tests")
    L.append("## 1. Confirmatory tests (plan section 5)\n")
    if t is not None and len(t):
        for _, r in t.iterrows():
            L.append(f"- **{r['Hypothesis']}** ({r['Kind']}; {r['Contrast']}; H0: {r['H0']}): estimate {_f(r.get('Estimate_pp'))} pp, "
                     f"95% CI {_ci(r.get('CI95_Lo'), r.get('CI95_Hi'))}, K {r['K_Datasets']}, N {r['N_Subjects']}, "
                     f"one-sided p {('%.5f' % r['p_one_sided']) if pd.notna(r.get('p_one_sided')) else '-'} -> "
                     f"**{r['Decision']}**. Random effects {_f(r.get('RE_pp'))} pp, HKSJ {_ci(r.get('RE_HKSJ_CI_Lo'), r.get('RE_HKSJ_CI_Hi'))}, "
                     f"prediction interval {_ci(r.get('RE_PI_Lo'), r.get('RE_PI_Hi'))}; subjects below -2 pp "
                     f"{_pct(r.get('Share_Below_Minus2pp'))}, above +2 pp {_pct(r.get('Share_Above_Plus2pp'))}. Development "
                     f"(v4.6 session 1): {_f(r['Development_pp'])} pp {_ci(r.get('Development_CI_Lo'), r.get('Development_CI_Hi'))}; "
                     f"ratio {_f(r.get('Ratio_to_Development'), 2, False)}.")
        L.append("")
    L.append(_tab(res.get("test_datasets"), ["Hypothesis", "Dataset", "N", "Mean_pp", "SD_pp", "Share_Below_Minus2pp",
                                             "Share_Above_Plus2pp"],
                  {"Mean_pp": _f, "SD_pp": lambda x: _f(x, 2, False), "Share_Below_Minus2pp": _pct, "Share_Above_Plus2pp": _pct}))
    L.append("## 2. Datasets, sessions and subjects (plan sections 3 and 6, item 9)\n")
    L.append(_tab(res.get("flow"), ["Dataset", "Session", "Status", "In_Test_Set", "O2_Median_z", "Subjects_Documented",
                                    "Subjects_Included", "Subjects_Built", "Subjects_Usable", "Subjects_Missing_From_Listing",
                                    "Evaluated", "Block_Length_Median", "Runs_z_Median", "Reason"],
                  {"O2_Median_z": _f, "Block_Length_Median": lambda x: _f(x, 0, False), "Runs_z_Median": _f,
                   "Reason": lambda x: str(x)[:160] if pd.notna(x) else "",
                   **{c: (lambda x: "" if pd.isna(x) else str(x)) for c in ("In_Test_Set", "Status", "Subjects_Documented",
                                                                         "Subjects_Included", "Subjects_Built", "Subjects_Usable",
                                                                         "Subjects_Missing_From_Listing", "Evaluated")}}))
    L.append("## 3. Sensitivity of the H1 and H2 estimates (plan section 6, item 4)\n")
    L.append(_tab(res.get("sensitivity"), ["Hypothesis", "Analysis", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"],
                  {"Estimate_pp": _f, "CI95_Lo": _f, "CI95_Hi": _f}))
    L.append("## 4. By session (plan section 6, item 2)\n")
    L.append(_tab(res.get("by_session"), ["Contrast", "Analysis", "Dataset", "Session", "K", "N", "Estimate_pp", "SD_pp",
                                          "CI95_Lo", "CI95_Hi"],
                  {"Estimate_pp": _f, "SD_pp": lambda x: _f(x, 2, False), "CI95_Lo": _f, "CI95_Hi": _f,
                   "K": lambda x: "" if pd.isna(x) else str(int(x)), "N": lambda x: "" if pd.isna(x) else str(int(x))}))
    L.append("## 5. D1 and D2 of every system (descriptive)\n")
    L.append(_tab(res.get("contrasts"), ["Model", "Contrast", "Label", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi",
                                         "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi", "Share_Below_Minus2pp"],
                  {k: _f for k in ("Estimate_pp", "CI95_Lo", "CI95_Hi", "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi")} |
                  {"Share_Below_Minus2pp": _pct}))
    L.append("## 6. Absolute balanced accuracy (%), mean of dataset means over the test set (descriptive)\n")
    am = res.get("arm_means")
    if am is not None and len(am) and "Mean_of_Dataset_Means" in am.columns:
        a2 = am[am["Metric"] == "BAcc (%)"]
        piv = a2.pivot_table(index="Model", columns="Arm", values="Mean_of_Dataset_Means").reset_index()
        L.append(_tab(piv, ["Model"] + V47["arms"], {a: (lambda x: _f(x, 2, False)) for a in V47["arms"]}))
    else:
        L.append("(none)\n")
    L.append("## 7. Harm: share of subjects below -2 pp (plan section 6, item 3)\n")
    L.append(_tab(res.get("harm"), ["Model", "Contrast", "Dataset", "N", "Share_Below_Minus2pp", "Share_Above_Plus2pp"],
                  {"Share_Below_Minus2pp": _pct, "Share_Above_Plus2pp": _pct}))
    L.append("## 8. System minus comparator (FBCSP+TS-LDA+DANN), per arm (descriptive)\n")
    L.append(_tab(res.get("system_vs_comparator"), ["Arm", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"],
                  {"Estimate_pp": _f, "CI95_Lo": _f, "CI95_Hi": _f}))
    L.append("## 9. Development comparison (plan section 6, item 6)\n")
    L.append(_tab(res.get("development"), ["Hypothesis", "Development_pp (v4.6 session 1)", "Development_CI_Lo",
                                           "Development_CI_Hi", "v4.7_Estimate_pp", "v4.7_CI95_Lo", "v4.7_CI95_Hi",
                                           "Ratio_to_Development"],
                  {k: _f for k in ("Development_pp (v4.6 session 1)", "Development_CI_Lo", "Development_CI_Hi",
                                   "v4.7_Estimate_pp", "v4.7_CI95_Lo", "v4.7_CI95_Hi")} |
                  {"Ratio_to_Development": lambda x: _f(x, 2, False)}))
    L.append("## 10. TSMNet diagnostics per dataset and session (M1 row norms, L2 eigenvalues)\n")
    L.append(_tab(res.get("diagnostics"), ["Dataset", "Session", "Folds", "Row_Norm_Min", "Row_Norm_Max", "Nu_Min", "Nu_Max",
                                           "Loss_First_Median", "Loss_Last_Median", "Min_Eigenvalue", "Eigenvalues_Below_1e-4",
                                           "Networks_From_Cache"],
                  {k: (lambda x: _f(x, 3, False)) for k in ("Row_Norm_Min", "Row_Norm_Max", "Nu_Min", "Nu_Max",
                                                            "Loss_First_Median", "Loss_Last_Median")} |
                  {"Min_Eigenvalue": lambda x: f"{float(x):.3g}"}))
    L.append("## 11. Timing check of ds007221 (plan section 6, item 8; dB relative to -1 to 0 s, mean over subject-sessions)\n")
    tc = res.get("timing_check")
    if tc is not None and len(tc):
        keep = tc[np.isclose((tc["Time_s"] - 0.125) % 0.5, 0.0) | np.isclose((tc["Time_s"] - 0.125) % 0.5, 0.5)]
        piv = keep.pivot_table(index=["Dataset", "Band", "Channel"], columns="Time_s", values="Mean_dB").reset_index()
        piv.columns = [c if isinstance(c, str) else f"{c:+.2f}s" for c in piv.columns]
        tcols = [c for c in piv.columns if c.endswith("s") and c not in ("Dataset", "Band", "Channel")]
        L.append(_tab(piv, ["Dataset", "Band", "Channel"] + tcols, {c: (lambda x: _f(x, 1)) for c in tcols}))
        L.append("Full time course: tables/V47_timing_check.csv. Reported, no rule.\n")
    else:
        L.append("(none)\n")
    L.append("## 12. Secondary family (plan section 7)\n")
    L.append(_tab(res.get("secondary"), ["Dataset", "Session", "Status"]))
    L.append("## 13. Timing\n")
    tr = pd.DataFrame(timer_rows or [])
    if len(tr):
        L.append(_tab(tr, ["Stage", "Label", "Minutes", "Units_Computed", "Units_Reloaded", "Status"],
                      {"Minutes": lambda x: _f(x, 1, False)}))
    if info.get("failures"):
        L.append("## Failures\n")
        for k, v in info["failures"].items():
            L.append(f"- {k}: {v}")
    path = os.path.join(PATHS["reports"], "V47_REPORT.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path
