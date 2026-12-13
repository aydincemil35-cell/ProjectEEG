"""
ProjectEEG v4.8 - report of the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, section 8): everything is reported
regardless of outcome. Plain Markdown, no LaTeX; results_v48/reports/V48_REPORT.md.
"""
import os

import numpy as np
import pandas as pd

from config import PATHS
from v48_settings import V48
import v48_settings as v8


def _f(v, nd=2, sign=True):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "-"
    if not np.isfinite(v):
        return "-"
    return f"{v:+.{nd}f}" if sign else f"{v:.{nd}f}"


COUNTS = ("Locked_Rows", "Found_Rows", "Missing", "Extra", "Duplicated_Keys", "K", "N", "Expected", "Found", "Available",
          "Usable", "Evaluated", "Rows", "G1_Rows", "G1b_Rows", "Subject_Sessions_x_Replicates", "Above_50pct",
          "Above_90pct", "Locked_N", "V48_N")


def _table(df, cols, max_rows=400):
    if df is None or len(df) == 0:
        return ["(none)", ""]
    cols = [c for c in cols if c in df.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.head(max_rows).iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if isinstance(v, (float, np.floating)) and np.isfinite(v) and c in COUNTS and float(v).is_integer():
                cells.append(str(int(v)))
            elif isinstance(v, (float, np.floating)) and np.isfinite(v) and c.startswith("Max_Abs_Diff"):
                cells.append(f"{float(v):.2e}")
            elif isinstance(v, (float, np.floating)):
                signed = c.endswith("_pp") or ("Estimate_pp" in df.columns and c.startswith(("CI95", "RE_")))
                cells.append(_f(v, 2 if c != "Min_P1_SD" else 6, sign=signed and c not in ("RE_Tau2", "RE_I2_pct"))
                             if np.isfinite(v) else "-")
            else:
                cells.append(str(v).replace("|", "/"))
        out.append("| " + " | ".join(cells) + " |")
    if len(df) > max_rows:
        out.append(f"({len(df) - max_rows} more rows in the table file)")
    out.append("")
    return out


def write_report(info, timer_rows, res):
    L = []
    smoke = info.get("smoke")
    L += ["# ProjectEEG v4.8: descriptive analysis", ""]
    if smoke:
        L += ["**SMOKE TEST on stand-in data: the numbers below are NOT results.**", ""]
    L += [f"Mode: {info.get('mode')}. Code release {info.get('code_release')}. Plan `{V48['plan_file']}` {v8.plan_hash()}; "
          f"CONFIG V48 {v8.v48_settings_hash()}. Run time {info.get('total_min', 0):.1f} min.", "",
          "v4.8 is descriptive: it tests no hypothesis and adds no confirmatory claim. Every dataset in it was used before "
          "(v4.1 to v4.7.2), so results on it were known when the plan was written.", ""]
    if info.get("stop"):
        L += [f"**The run STOPPED:** {info['stop']}", ""]
    # A. checks
    L += ["## A. Checks before the units", ""]
    fr = info.get("frozen_rows") or []
    bad = [r for r in fr if r[1] != r[2]]
    L += [f"- Frozen check: {len(fr)} rows, " + ("all as frozen." if not bad else f"{len(bad)} DIFFER: " +
          "; ".join(f"{n} ({b} vs frozen {a})" for n, a, b in bad))]
    L += [f"- Inputs: {info.get('inputs') or '-'}"]
    g = info.get("git") or {}
    if g.get("smoke"):
        L += ["- Public commit of the plan: not checked (smoke test)."]
    elif g:
        txt = ("committed and pushed" if g.get("ok") else ("NOT VERIFIED (--v48-skip-git-check): " + str(g.get("reason"))
               if g.get("skipped") else str(g.get("reason"))))
        unc = g.get("uncommitted") or []
        L += [f"- Public commit of the plan and the code: HEAD {g.get('head') or '-'}; {txt}; remote branches "
              f"{', '.join(g.get('remote_branches') or []) or '-'}; uncommitted files under code/docs/tests/README.md: "
              f"{len(unc)}" + (f" ({'; '.join(unc[:10])})" if unc else "") + "."]
    L += [f"- Stage V (v4.1 Stage B of BNCI2014_001 recomputed, weight cache off): {info.get('stage_v') or 'not run'}."]
    pf = info.get("preflight")
    if pf is not None and len(pf.get("check", [])):
        L += [f"- Preflight (plan 3.3): {'as expected' if pf.get('ok') else 'DIFFERS from the plan'}.", ""]
        L += _table(pf["check"], ["Item", "Expected", "Found", "Ok"])
    else:
        L += ["- Preflight: not run (smoke test or report only).", ""]
    # B. reproduction and completeness
    L += ["## B. Reproduction check and completeness", ""]
    for key, title in (("stage_r", "Stage R"), ("reproduction", "Full reproduction check"),
                       ("partb", "v4.5 Part B (reported, no stop)")):
        df = info.get(key)
        L += [f"{title}:", ""]
        L += _table(df, ["Check", "Locked_Rows", "Found_Rows", "Missing", "Extra", "Duplicated_Keys", "Max_Abs_Diff_BAcc",
                         "Max_Abs_Diff_Brier", "Ok", "Note"])
    comp = info.get("completeness")
    if comp is not None and len(comp):
        n_bad = int((~comp["Ok"]).sum())
        L += [f"Completeness gate: {'complete' if n_bad == 0 else 'INCOMPLETE'} ({len(comp) - n_bad} of {len(comp)} checks)."]
        L += _table(comp[~comp["Ok"]], ["Dataset", "Session", "Check", "Expected", "Found"]) if n_bad else [""]
    if res is None:
        L += ["No summaries: the run stopped before them (see above).", ""]
        return _write(L)
    s = res.get("summary")
    # C. questions
    L += ["## C. Q1 and Q2: first session, cold start", "",
          "D1 = ZS_CTTEA - FT_New, D2 = ZS_CTTEA - ZS_Static, D3 = FT_New - ZS_Static (pp). Main statistic: mean of dataset "
          "means with its conditional 95% interval (datasets fixed); RE = DerSimonian-Laird with the HKSJ interval; PI = 95% "
          "prediction interval.", ""]
    cols = ["Scope", "Contrast", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi", "RE_pp", "RE_HKSJ_CI_Lo", "RE_HKSJ_CI_Hi",
            "RE_PI_Lo", "RE_PI_Hi", "Subject_Weighted_pp", "Share_Below_m2_pct", "Share_Above_p2_pct", "Small_K", "Note"]
    if s is not None and len(s):
        L += ["System. Scope 'reported apart' = Batista2022 (O2) and Alawieh2025 (stress set), first session, not in the "
              "main means (plan 3.2 and 3.3); with K = 2 only the conditional statistic and the DerSimonian-Laird estimate.",
              ""]
        L += _table(s[(s["Model"] == res_system()) & s["Question"].isin(["Q1", "Q2"])], cols)
        L += ["## D. Q3: returning user (session 2, session-1 labels carried over)", "",
              "D1b = Carry_CTTEA - FT_New, D2b = Carry_CTTEA - ZS_Static (pp), on the eight datasets whose second session was "
              "built for v4.5 and v4.6.", ""]
        L += _table(s[(s["Model"] == res_system()) & (s["Question"] == "Q3")], cols)
        L += ["## E. Members and comparator (same contrasts)", ""]
        L += _table(s[(s["Model"] != res_system()) & s["Scope"].isin(["all", "reported apart"])],
                    ["Question", "Scope", "Model", "Contrast", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"])
    L += ["## F. Q4: sensitivity rows (system; subject-sessions removed from evaluation only)", "",
          "Limitation: the flagged subject-sessions stay in the training folds of the other subjects, so S1-S4 show their "
          "effect on evaluation, not on training.", ""]
    L += _table(res.get("sensitivity"), ["Question", "Contrast", "Analysis", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi",
                                         "Removed"])
    L += ["## G. Per dataset (system)", ""]
    d = res.get("datasets")
    if d is not None and len(d):
        L += _table(d[d["Model"] == res_system()], ["Question", "Scope", "Contrast", "Dataset", "N", "Mean_pp", "SD_pp"])
    L += ["## H. Arms and system against comparator", "",
          "Every arm for the four members, the system and the comparator (plan 7 item 4): mean of dataset means with its "
          "conditional 95% interval; balanced accuracy in %, Brier score as is. Per-dataset means: tables/V48_arm_means.csv.",
          ""]
    a = res.get("arms")
    if a is not None and len(a):
        L += _table(arm_display(a), ["Question", "Model", "Arm", "Metric", "K", "N", "Mean", "CI95_Lo", "CI95_Hi"],
                    max_rows=1000)
    L += _table(res.get("sys_vs_comp"), ["Question", "Arm", "K", "N", "Estimate_pp", "CI95_Lo", "CI95_Hi"])
    L += ["## I. Next to the locked summaries and the development estimates", "",
          "The locked summaries are recomputed from the locked rows. The v4.7.2 summaries average 10 replicates over all "
          "sessions; v4.8 averages 3 replicates over the first session, so the two differ by design. Development estimates "
          "are named as such and are expected to be optimistic.", ""]
    L += _table(res.get("locked"), ["Comparison", "Locked_pp", "Locked_N", "V48_pp", "V48_N", "Note"])
    L += ["## J. Run health (G1, G1b, G2)", ""]
    L += _table(res.get("g1"), ["Model", "Arm", "Rows", "G1_Rows", "G1b_Rows", "Min_P1_SD"])
    L += _table(res.get("g2"), ["Dataset", "Session", "Subject_Sessions_x_Replicates", "Median_Share", "Max_Share",
                                "Above_50pct", "Above_90pct"])
    L += ["G2 counts eigenvalues at the floor; with float32 matrices partly clamped matrices are undercounted (a lower "
          "bound).", ""]
    L += ["## K. Subjects", ""]
    L += ["Block length: the trial at which the calibration block (first 10 trials of each class) ends; median over the "
          "subject-sessions.", ""]
    L += _table(res.get("flow"), ["Dataset", "Session", "Decision", "Decision_Reason", "Available", "Usable", "Evaluated",
                                  "Excluded",
                                  "Calibration_Trials_Median", "Block_Length_Median", "Runs_z_Median"])
    L += ["## L. Limitations", "",
          "- Datasets from one lab are not independent (XEnvGraz and XEnvHybridGraz; others not verified).",
          "- Estimates on development data are expected to be optimistic.",
          "- Reference_Drift and Session_Shift are not reported or analysed (known float32 defect, v4.6 results section "
          "7). The frozen v4.6 and v4.7.2 unit code that Stage R reproduces computes them inside the units, so the "
          "per-unit files under tables/subject_level keep them; "
          + ("tables/V48_subjects.csv of this run (written before release 4.8.2) keeps them too; they enter no table or "
             "figure of this report." if info.get("drift_in_subjects") else "tables/V48_subjects.csv leaves them out."),
          "- Data problems found by the inventory were present in earlier runs (Dreyer2023 sub-13/14 in v4.1 and v4.3; the "
          "Yang2025 amplitude in v4.2 and v4.3); their effect on those results is not verified.", ""]
    if info.get("failures"):
        L += ["## Failures", ""] + [f"- {k}: {v}" for k, v in info["failures"].items()] + [""]
    L += ["## Stage times", ""]
    L += _table(pd.DataFrame(timer_rows or []), ["Stage", "Label", "Minutes", "Status"])
    return _write(L)


def arm_display(a):
    """The arm table as printed: balanced accuracy x 100 with 2 decimals, Brier with 4 decimals (text cells)."""
    rows = []
    for _, r in a.iterrows():
        pct = r["Metric"] == "BAcc"
        f = (lambda v: "-" if not np.isfinite(float(v)) else (f"{100.0 * float(v):.2f}" if pct else f"{float(v):.4f}"))
        rows.append({"Question": r["Question"], "Model": r["Model"], "Arm": r["Arm"],
                     "Metric": "BAcc (%)" if pct else r["Metric"], "K": r["K"], "N": r["N"],
                     "Mean": f(r["Mean_Of_Dataset_Means"]), "CI95_Lo": f(r["CI95_Lo"]), "CI95_Hi": f(r["CI95_Hi"])})
    return pd.DataFrame(rows)


def res_system():
    import analysis48
    return analysis48.SYSTEM


def _write(lines):
    os.makedirs(PATHS["reports"], exist_ok=True)
    p = os.path.join(PATHS["reports"], "V48_REPORT.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return p
