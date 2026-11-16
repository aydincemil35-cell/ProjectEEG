"""
ProjectEEG v4.5 Part B - report (results/reports/V45B_REPORT.md).
"""
import os

import numpy as np
import pandas as pd

from config import PATHS
from v45_settings import V45
from v45b_settings import V45B
import v45b_settings as vb


def _f(x, d=2, sign=True):
    try:
        x = float(x)
    except Exception:
        return str(x)
    if not np.isfinite(x):
        return "-"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def _md(df, cols, fmt=None):
    fmt = fmt or {}
    if df is None or len(df) == 0:
        return "(none)\n"
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(fmt[c](r[c]) if c in fmt else str(r[c]) for c in cols) + " |")
    return "\n".join(out) + "\n"


def write_report(info, timer_rows, res):
    L = []
    prov = info.get("prov") or {}
    L.append("# ProjectEEG v4.5 Part B - TSMNet and EEG-SimpleConv (development study)\n")
    L.append(f"Run {prov.get('started', '')} | code release {prov.get('code_release', '')} | addendum {vb.addendum_hash()} | "
             f"implementation {vb.implementation_hash()} | Part B settings {vb.settings_hash()} | session-2 manifest "
             f"{(info.get('manifest') or {}).get('manifest_hash', '')} | total {info.get('total_min', 0):.1f} min\n")
    if info.get("smoke"):
        L.append("**SMOKE TEST: stand-in data, 1 epoch, 2 folds. The numbers are NOT results.**\n")
    L.append("Development evidence only (docs/DEV_PLAN_V45.md section 9, docs/DEV_PLAN_V45_PART_B.md): no test, no alpha; "
             "every interval is an unadjusted 95% bootstrap interval, subjects resampled within dataset. Differences in "
             "percentage points (pp) of balanced accuracy.\n")
    comp = info.get("completeness")
    if comp is not None and len(comp):
        L.append(f"Completeness: {int(comp['Ok'].sum())} of {len(comp)} checks passed (tables/V45B_completeness.csv).\n")
    agr = info.get("agreement")
    if agr is not None and len(agr):
        L.append("## 1. Part A systems recomputed in Part B against the locked Part A table\n")
        L.append(_md(agr, ["Model", "Rows_Part_A", "Rows_Part_B", "Matched", "Max_Abs_Diff_BAcc", "Max_Abs_Diff_Brier", "Ok"]))
    tr = info.get("training")
    if tr is not None and len(tr):
        L.append("## 2. Training of the new networks (per fold)\n")
        g = tr.groupby("Model").agg(Folds=("Fold", "size"), From_Cache=("From_Cache", "sum"), Seconds_Mean=("Seconds", "mean"),
                                    Loss_First=("Loss_First", "mean"), Loss_Last=("Loss_Last", "mean"), Nu=("Nu", "mean")).reset_index()
        L.append(_md(g, ["Model", "Folds", "From_Cache", "Seconds_Mean", "Loss_First", "Loss_Last", "Nu"],
                     {c: (lambda x: _f(x, 3, False)) for c in ("Seconds_Mean", "Loss_First", "Loss_Last", "Nu")}))
    if res:
        L.append("## 3. Replacement rule (plan section 9)\n")
        L.append(f"A new model may replace a member only if, for ZS_Static and FT_New in session 1 and session 2, the lower "
                 f"bound of (new - replaced) is >= -{V45B['ni_margin_pp']} pp.\n")
        L.append(_md(res["rule_summary"], ["New", "Replaces", "Rule_Rows_Passed", "Rule_Rows", "Worst_Lower_Bound_pp", "Verdict"],
                     {"Worst_Lower_Bound_pp": _f}))
        r = res["rule"]
        if len(r):
            r = r.copy()
            r["Diff [95% interval]"] = [f"{_f(a)} [{_f(b)}, {_f(c)}]" for a, b, c in zip(r["Diff_pp"], r["CI_Low_pp"], r["CI_High_pp"])]
            L.append("\nAll arms (rule arms marked):\n")
            L.append(_md(r, ["Comparison", "New", "Reference", "Session", "Arm", "N_Subjects", "Mean_New_pct", "Mean_Reference_pct",
                             "Diff [95% interval]", "Rule_Arm", "Not_Worse_Than_Margin"],
                         {"Mean_New_pct": lambda x: _f(x, 2, False), "Mean_Reference_pct": lambda x: _f(x, 2, False)}))
        e = res["ensembles"]
        if len(e):
            e = e.copy()
            e["Diff [95% interval]"] = [f"{_f(a)} [{_f(b)}, {_f(c)}]" for a, b, c in zip(e["Diff_pp"], e["CI_Low_pp"], e["CI_High_pp"])]
            L.append(f"\n## 4. Variant ensembles against {V45['ensemble']} (descriptive)\n")
            L.append(_md(e, ["New", "Session", "Arm", "N_Subjects", "Mean_New_pct", "Mean_Reference_pct", "Diff [95% interval]"],
                         {"Mean_New_pct": lambda x: _f(x, 2, False), "Mean_Reference_pct": lambda x: _f(x, 2, False)}))
        c = res["contrasts"]
        if len(c):
            c = c.copy()
            c["Mean [95% interval]"] = [f"{_f(a)} [{_f(b)}, {_f(d)}]" for a, b, d in zip(c["Estimate_pp"], c["CI_Low_pp"], c["CI_High_pp"])]
            L.append("\n## 5. Contrasts of the new systems (plan section 5, descriptive)\n")
            L.append(_md(c, ["Model", "Contrast", "Label", "N_Subjects", "Mean [95% interval]"]))
        s = res["selection"]
        if len(s):
            L.append("\n## 6. Selection rule of plan section 7 applied to the variant ensembles (descriptive)\n")
            L.append(_md(s, ["Model", "Arm", "Mean_BAcc_pct", "Diff_To_Best_pp", "CI_Low_pp", "Not_Worse_Than_Margin", "New_Labels",
                             "Selected"], {"Mean_BAcc_pct": lambda x: _f(x, 2, False), "Diff_To_Best_pp": _f, "CI_Low_pp": _f}))
    L.append("\n## 7. Timing\n")
    L.append(_md(pd.DataFrame(timer_rows), ["Stage", "Label", "Minutes", "Status"]) if timer_rows else "(none)\n")
    os.makedirs(PATHS["reports"], exist_ok=True)
    p = os.path.join(PATHS["reports"], "V45B_REPORT.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    return p
