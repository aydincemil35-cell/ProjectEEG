"""
ProjectEEG v4.6 - report (results/reports/V46_REPORT.md), docs/CONFIRMATORY_PLAN_V46.md section 8.
"""
import os

import numpy as np
import pandas as pd

from config import PATHS
import v46_settings as v6
from v46_settings import V46
from report45b import _f, _md


def _ci(lo, hi, d=2):
    return f"[{_f(lo, d)}, {_f(hi, d)}]"


def write_report(info, timer_rows, res):
    L = []
    prov = info.get("prov") or {}
    man = info.get("manifest") or {}
    L.append("# ProjectEEG v4.6 - confirmatory test on the second session of pool c\n")
    L.append(f"Run {prov.get('started', '')} | code release {prov.get('code_release', '')} | plan {v6.plan_hash()} | settings "
             f"{v6.settings_hash()} | manifest {man.get('manifest_hash', '')} | session-1 manifest "
             f"{man.get('session1_manifest_hash', '')} | total {info.get('total_min', 0):.1f} min\n")
    if info.get("smoke"):
        L.append("**SMOKE TEST: stand-in session 2 (session 1 reversed and noised), 8 subjects, 1 epoch, 2 replicates. The "
                 "numbers are NOT results.**\n")
    L.append("Plan: docs/CONFIRMATORY_PLAN_V46.md (frozen 2026-11-15). System: the equal-weight ensemble of FBCSP, TSMNet and "
             "EEGNet-DANN (TSMNet frozen as release 4.5.5, with properties M1 and M2 of plan section 2). Protocol: Carry_CTTEA. "
             "Differences in percentage points (pp) of balanced accuracy. Inference is conditional on these datasets.\n")
    comp = info.get("completeness")
    if comp is not None and len(comp):
        L.append(f"Completeness gate: {int(comp['Ok'].sum())} of {len(comp)} checks passed (tables/V46_completeness.csv).\n")
    t = res.get("tests")
    L.append("## 1. Confirmatory tests (plan section 5)\n")
    if t is not None and len(t):
        for _, r in t.iterrows():
            L.append(f"- **{r['Hypothesis']}** ({r['Kind']}; {r['Contrast']}; H0: {r['H0']}): estimate {_f(r.get('Estimate_pp'))} pp, "
                     f"95% CI {_ci(r.get('CI95_Lo'), r.get('CI95_Hi'))}, K {r['K_Datasets']}, N {r['N_Subjects']}, "
                     f"one-sided p {('%.5f' % r['p_one_sided']) if pd.notna(r.get('p_one_sided')) else '-'} -> "
                     f"**{r['Decision']}**. Random effects {_f(r.get('RE_pp'))} pp, HKSJ {_ci(r.get('RE_HKSJ_CI_Lo'), r.get('RE_HKSJ_CI_Hi'))}, "
                     f"prediction interval {_ci(r.get('RE_PI_Lo'), r.get('RE_PI_Hi'))}; subjects below -2 pp "
                     f"{100 * float(r.get('Share_Below_Minus2pp', np.nan)):.0f}%, above +2 pp "
                     f"{100 * float(r.get('Share_Above_Plus2pp', np.nan)):.0f}%. Development (v4.5): "
                     f"{_f(r['Development_Dataset_Weighted_pp'])} pp (mean of dataset means), "
                     f"{_f(r['Development_Subject_Weighted_pp'])} pp (subject-weighted).")
        L.append("")
    td = res.get("test_datasets")
    if td is not None and len(td):
        L.append("Per dataset:\n")
        L.append(_md(td, ["Hypothesis", "Dataset", "N", "Mean_pp", "SD_pp", "Share_Below_Minus2pp", "Share_Above_Plus2pp"],
                     {"Mean_pp": _f, "SD_pp": lambda x: _f(x, 2, False),
                      "Share_Below_Minus2pp": lambda x: _f(x, 2, False), "Share_Above_Plus2pp": lambda x: _f(x, 2, False)}))
    L.append("## 2. Datasets and subjects (plan section 3)\n")
    fl = res.get("flow")
    if fl is not None and len(fl):
        cols = [c for c in ["Dataset", "Status", "In_Test_Set", "O2_Median_z", "Subjects_Session1", "Subjects_Session2_Built",
                            "Evaluated_Session2", "Block_Length_S2_Median", "Reason"] if c in fl.columns]
        L.append(_md(fl, cols, {"O2_Median_z": _f, "Block_Length_S2_Median": lambda x: _f(x, 0, False),
                                "Reason": lambda x: str(x)[:160] if pd.notna(x) else ""}))
    L.append("## 3. Sensitivity of the H1 and H2 estimates (plan section 6, item 5)\n")
    L.append(_md(res.get("sensitivity"), ["Hypothesis", "Analysis", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"],
                 {"Estimate_pp": _f, "CI95_Lo": _f, "CI95_Hi": _f}))
    L.append("## 4. Contrasts of the v4.5 plan, system and comparator (descriptive)\n")
    con = res.get("contrasts")
    if con is not None and len(con):
        c2 = con[con["Model"].isin([V46["system"]["name"], V46["comparator"]["name"]])]
        L.append(_md(c2, ["Model", "Contrast", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi", "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi",
                          "Share_Below_Minus2pp"],
                     {k: _f for k in ("Estimate_pp", "CI95_Lo", "CI95_Hi", "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi")} |
                     {"Share_Below_Minus2pp": lambda x: _f(x, 2, False)}))
    L.append("## 5. Absolute balanced accuracy (%), session 2, mean of dataset means (descriptive)\n")
    am = res.get("arm_means")
    if am is not None and len(am):
        a2 = am[(am["Metric"] == "BAcc (%)") & (am["Session"] == 2)]
        piv = a2.pivot_table(index="Model", columns="Arm", values="Mean_of_Dataset_Means").reset_index()
        cols = ["Model"] + [a for a in V46["arms"] if a in piv.columns]
        L.append(_md(piv, cols, {a: (lambda x: _f(x, 2, False)) for a in V46["arms"]}))
    L.append("## 6. System minus comparator (FBCSP+TS-LDA+DANN), per arm (descriptive)\n")
    L.append(_md(res.get("system_vs_comparator"), ["Session", "Arm", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"],
                 {"Estimate_pp": _f, "CI95_Lo": _f, "CI95_Hi": _f}))
    L.append("## 7. TSMNet diagnostics per dataset (M1 row norms, L2 eigenvalues)\n")
    L.append(_md(res.get("diagnostics"), ["Dataset", "Folds", "Row_Norm_Min", "Row_Norm_Max", "Nu_Min", "Nu_Max",
                                          "Loss_First_Median", "Loss_Last_Median", "Min_Eigenvalue", "Eigenvalues_Below_1e-4",
                                          "Networks_From_Cache"],
                 {k: (lambda x: _f(x, 3, False)) for k in ("Row_Norm_Min", "Row_Norm_Max", "Nu_Min", "Nu_Max",
                                                           "Loss_First_Median", "Loss_Last_Median")} |
                 {"Min_Eigenvalue": lambda x: f"{float(x):.3g}"}))
    L.append("## 8. Timing\n")
    tr = pd.DataFrame(timer_rows or [])
    if len(tr):
        L.append(_md(tr, ["Stage", "Label", "Minutes", "Units_Computed", "Units_Reloaded", "Status"],
                     {"Minutes": lambda x: _f(x, 1, False)}))
    if info.get("failures"):
        L.append("## Failures\n")
        for k, v in info["failures"].items():
            L.append(f"- {k}: {v}")
    path = os.path.join(PATHS["reports"], "V46_REPORT.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path
