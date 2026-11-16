"""
ProjectEEG v4.5 Part B - statistics (docs/DEV_PLAN_V45.md sections 6 and 9; docs/DEV_PLAN_V45_PART_B.md).

Development evidence: no test, no alpha; unadjusted 95% percentile bootstrap intervals, B = 10000, seed 4501, subjects
resampled within their dataset (the functions of analysis45, unchanged).

  replacement rule (plan section 9)  new model - replaced member, absolute balanced accuracy, subject level (mean over
                                     replicates), ZS_Static and FT_New, session 1 and session 2: the new model may enter
                                     a later protocol only if all four lower bounds are >= -0.5 pp
  descriptive                        the same difference for every other arm; variant ensemble - Part A ensemble for
                                     every arm; contrasts X1-X6 and arm means of the new systems; the selection rule of
                                     plan section 7 applied to the variant ensembles
"""
import contextlib

import numpy as np
import pandas as pd

import analysis45 as an
from v45_settings import V45
from v45b_settings import V45B

NEW = list(V45B["new_models"])
VARIANTS = list(V45B["variant_ensembles"])
TABLE_NAMES = {"rule": "V45B_replacement_rule", "rule_summary": "V45B_replacement_summary", "ensembles": "V45B_ensembles",
               "contrasts": "V45B_contrasts", "arm_means": "V45B_arm_means", "selection": "V45B_selection",
               "subject_arm_values": "V45B_subject_arm_values"}


@contextlib.contextmanager
def _models(names):
    """analysis45.contrast_table loops over analysis45.MODELS; here over the Part B systems."""
    old = an.MODELS
    an.MODELS = list(names)
    try:
        yield
    finally:
        an.MODELS = old


def _diff_rows(sav, new, old, kind):
    rows = []
    margin = float(V45B["ni_margin_pp"])
    a = sav[sav["Model"] == new].set_index(["Dataset", "Subject"])
    b = sav[sav["Model"] == old].set_index(["Dataset", "Subject"])
    common = a.index.intersection(b.index)
    for sess, arms in ((1, V45["benchmark_arms"]), (2, V45["arms"])):
        for arm in arms:
            col = f"S{sess}_{arm}"
            if col not in a.columns or col not in b.columns:
                continue
            d = (100.0 * (a.loc[common, col] - b.loc[common, col])).dropna()
            if len(d) == 0:
                continue
            strata = d.index.get_level_values("Dataset").to_numpy()
            est, lo, hi = an.boot_mean(d.to_numpy(float), strata, "n")
            rule_arm = sess in V45B["rule_sessions"] and arm in V45B["rule_arms"] and kind == "replacement"
            row = {"Comparison": kind, "New": new, "Reference": old, "Session": sess, "Arm": arm, "N_Subjects": int(len(d)),
                   "Mean_New_pct": 100.0 * float(a.loc[d.index, col].mean()),
                   "Mean_Reference_pct": 100.0 * float(b.loc[d.index, col].mean()),
                   "Diff_pp": est, "CI_Low_pp": lo, "CI_High_pp": hi, "Rule_Arm": bool(rule_arm),
                   "Not_Worse_Than_Margin": bool(np.isfinite(lo) and lo >= -margin)}
            for ds in sorted(set(strata)):
                row[f"Diff_{ds}_pp"] = float(d[strata == ds].mean())
            rows.append(row)
    return rows


def rule_tables(sav):
    rows = []
    for new, old in V45B["replaces"].items():
        rows += _diff_rows(sav, new, old, "replacement")
    for new, old in V45B.get("descriptive_pairs", []):
        rows += _diff_rows(sav, new, old, "descriptive")
    rule = pd.DataFrame(rows)
    summ = []
    need = len(V45B["rule_sessions"]) * len(V45B["rule_arms"])
    for new, old in V45B["replaces"].items():
        r = rule[(rule["New"] == new) & (rule["Reference"] == old) & rule["Rule_Arm"]] if len(rule) else rule
        n_ok = int(r["Not_Worse_Than_Margin"].sum()) if len(r) else 0
        complete = len(r) == need
        summ.append({"New": new, "Replaces": old, "Rule_Rows": int(len(r)), "Rule_Rows_Passed": n_ok,
                     "Verdict": ("may replace" if complete and n_ok == need else
                                 ("undetermined" if not complete else "does not replace")),
                     "Worst_Lower_Bound_pp": float(r["CI_Low_pp"].min()) if len(r) else np.nan})
    return rule, pd.DataFrame(summ)


def ensemble_table(sav):
    rows = []
    for v in VARIANTS:
        rows += _diff_rows(sav, v, V45["ensemble"], "ensemble")
    return pd.DataFrame(rows)


def run_analysis(arms, subjects):
    arms = arms.copy()
    sav = an.subject_arm_values(arms)
    rule, summ = rule_tables(sav) if len(sav) else (pd.DataFrame(), pd.DataFrame())
    ens = ensemble_table(sav) if len(sav) else pd.DataFrame()
    wide = an.wide_table(arms)
    contr = an.contrast_values(wide) if len(wide) else pd.DataFrame()
    sv = an.subject_values(contr) if len(contr) else pd.DataFrame()
    with _models(NEW + VARIANTS):
        con = an.contrast_table(sv) if len(sv) else pd.DataFrame()
    am = an.arm_means(arms[arms["Model"].isin(NEW + VARIANTS + list(V45["models"]) + [V45["ensemble"]])])
    sel = pd.concat([an.selection(sav, m) for m in VARIANTS], ignore_index=True) if len(sav) else pd.DataFrame()
    return {"rule": rule, "rule_summary": summ, "ensembles": ens, "contrasts": con, "arm_means": am, "selection": sel,
            "subject_arm_values": sav}
