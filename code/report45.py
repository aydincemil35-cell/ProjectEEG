"""
ProjectEEG v4.5 - figures and report of the cross-session study. Every number in the report is formatted from a table cell
(never typed); `consistency_checks` recomputes the headline numbers from the subject-level rows and asserts they match.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from config import PATHS, CONFIG
from v45_settings import V45, settings_hash, plan_hash
import analysis45 as an

PRIMARY_SYSTEM = V45["ensemble"]
PALETTE = {"Lee2019_MI": "#1f77b4", "BNCI2014_001": "#d95f02", "Stieger2021": "#2ca02c"}


# =============================================================================================
# Checks
# =============================================================================================
def consistency_checks(tables):
    """Recomputes headline numbers from subject-level values; AssertionError on any difference."""
    con, sv, sav = tables["contrasts"], tables["subject_values"], tables["subject_arm_values"]
    n_checked = 0
    for _, r in con.iterrows():
        d = sv[sv["Model"] == r["Model"]][r["Contrast"]].dropna() if r["Contrast"] in sv.columns else None
        if d is None or len(d) == 0:
            continue
        assert int(r["N_Subjects"]) == len(d), (r["Model"], r["Contrast"], r["N_Subjects"], len(d))
        assert abs(float(r["Estimate_pp"]) - float(d.mean())) < 1e-9, (r["Model"], r["Contrast"])
        assert r["CI_Low_pp"] <= r["Estimate_pp"] + 1e-9 <= r["CI_High_pp"] + 2e-9, (r["Model"], r["Contrast"], "estimate outside its interval")
        n_checked += 1
    # contrasts from the arm values: X2b = 100 * (S2_Carry_CTTEA - S2_ZS_Static)
    for model in tables["contrasts"]["Model"].unique():
        a = sav[sav["Model"] == model]
        if {"S2_Carry_CTTEA", "S2_ZS_Static"} <= set(a.columns):
            r = con[(con["Model"] == model) & (con["Contrast"] == "X2b")]
            if len(r):
                both = a.dropna(subset=["S2_Carry_CTTEA", "S2_ZS_Static"])
                assert abs(100 * float((both["S2_Carry_CTTEA"] - both["S2_ZS_Static"]).mean()) - float(r.iloc[0]["Estimate_pp"])) < 1e-6
                n_checked += 1
    dec = tables["decisions"]
    for _, d in dec.iterrows():
        code = {"D1": "X1", "D2": "X2b", "D3a": "X3b", "D3b": "X3a", "D4": "X6"}.get(d["Rule"])
        if code:
            r = con[(con["Model"] == d["Model"]) & (con["Contrast"] == code)].iloc[0]
            assert f"{r['Estimate_pp']:+.2f} pp [{r['CI_Low_pp']:+.2f}, {r['CI_High_pp']:+.2f}]" in d["Detail"], (d["Rule"], d["Detail"])
            n_checked += 1
    sel = tables["selection"]
    for model, s in sel.groupby("Model"):
        assert int(s["Selected"].sum()) == 1 and int(s["Is_Best"].sum()) == 1, model
        assert bool(s.loc[s["Selected"], "Not_Worse_Than_Margin"].iloc[0]) or bool(s.loc[s["Selected"], "Is_Best"].iloc[0])
        n_checked += 1
    return n_checked


# =============================================================================================
# Figures
# =============================================================================================
def make_figures(tables=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from stages import load_table
    os.makedirs(PATHS["figures"], exist_ok=True)
    if tables is None:
        tables = {k: load_table(f"V45_{k}") for k in ("contrasts", "arm_means", "subject_values", "subject_arm_values", "moderators")}
        tables["subjects"] = load_table("V45_subjects")
    out = []
    am, con = tables["arm_means"], tables["contrasts"]
    # 1. arms
    if len(am):
        fig, axes = plt.subplots(1, len(an.PRIMARY), figsize=(4.2 * len(an.PRIMARY), 4.2), sharey=True)
        axes = np.atleast_1d(axes)
        order = [(1, a) for a in an.ARMS_S1] + [(2, a) for a in an.ARMS_S2]
        for ax, model in zip(axes, an.PRIMARY):
            d = am[am["Model"] == model]
            for k, (sess, arm) in enumerate(order):
                r = d[(d["Session"] == sess) & (d["Arm"] == arm)]
                if len(r):
                    r = r.iloc[0]
                    ax.errorbar(r["BAcc_pct"], k, xerr=[[r["BAcc_pct"] - r["CI_Low_pct"]], [r["CI_High_pct"] - r["BAcc_pct"]]],
                                fmt="o", color="#1f77b4" if sess == 2 else "#7f7f7f", capsize=3)
            ax.set_yticks(range(len(order)))
            ax.set_yticklabels([f"S{s} {a}" for s, a in order], fontsize=8)
            ax.invert_yaxis()
            ax.set_title(model, fontsize=10)
            ax.set_xlabel("balanced accuracy (%), mean and 95% interval")
            ax.grid(axis="x", alpha=0.3)
        fig.tight_layout()
        p = os.path.join(PATHS["figures"], "V45_arms.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out.append(p)
    # 2. contrasts, forest
    if len(con):
        codes = ["X1", "X2a", "X2b", "X2c", "X3a", "X3b", "X4a", "X4b", "X5L", "X6"]
        fig, ax = plt.subplots(figsize=(7.5, 5.2))
        cols = {"Ensemble FBCSP+TS+DANN": "#1f77b4", "EEGNet-DANN": "#d95f02", "TS-LDA": "#2ca02c"}
        for j, model in enumerate(an.PRIMARY):
            for i, code in enumerate(codes):
                r = con[(con["Model"] == model) & (con["Contrast"] == code)]
                if len(r):
                    r = r.iloc[0]
                    y = i + (j - 1) * 0.22
                    ax.errorbar(r["Estimate_pp"], y, xerr=[[r["Estimate_pp"] - r["CI_Low_pp"]], [r["CI_High_pp"] - r["Estimate_pp"]]],
                                fmt="o", color=cols[model], capsize=2, label=model if i == 0 else None)
        ax.axvline(0, color="k", lw=0.8)
        ax.axvline(-float(V45["ni_margin_pp"]), color="#999999", lw=0.8, ls="--")
        ax.set_yticks(range(len(codes)))
        ax.set_yticklabels(codes)
        ax.invert_yaxis()
        ax.set_xlabel("difference (pp), mean and unadjusted 95% interval (dashed: non-inferiority margin)")
        ax.legend(fontsize=8)
        ax.grid(axis="x", alpha=0.3)
        fig.tight_layout()
        p = os.path.join(PATHS["figures"], "V45_contrasts.png")
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out.append(p)
    # 3. subject-level scatter: Carry_CTTEA against FT_New, and the two moderators
    sav, sv, subj = tables["subject_arm_values"], tables["subject_values"], tables["subjects"]
    if len(sav):
        a = sav[sav["Model"] == PRIMARY_SYSTEM]
        if {"S2_Carry_CTTEA", "S2_FT_New"} <= set(a.columns):
            fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
            ax = axes[0]
            for ds, d in a.groupby("Dataset"):
                ax.scatter(100 * d["S2_FT_New"], 100 * d["S2_Carry_CTTEA"], s=14, alpha=0.8, label=ds, color=PALETTE.get(ds))
            lim = [30, 100]
            ax.plot(lim, lim, "k-", lw=0.7)
            ax.set_xlim(lim)
            ax.set_ylim(lim)
            ax.set_xlabel("FT new, 20 labels (%)")
            ax.set_ylabel("Carry_CTTEA (%)")
            ax.set_title("session 2, one point per subject", fontsize=10)
            ax.legend(fontsize=8)
            mod = subj.groupby(["Dataset", "Subject"], sort=False)[[c for c in ("Reference_Drift_S2", "Session_Shift") if c in subj.columns]].mean().reset_index()
            v = sv[sv["Model"] == PRIMARY_SYSTEM].merge(mod, on=["Dataset", "Subject"])
            for ax, (xc, yc, xl, yl) in zip(axes[1:], (("Reference_Drift_S2", "X1", "reference drift, session 2", "online-alignment gain (pp)"),
                                                          ("Session_Shift", "X2b", "session-to-session shift", "carry-over + online gain (pp)"))):
                if xc in v.columns and yc in v.columns:
                    for ds, d in v.groupby("Dataset"):
                        ax.scatter(d[xc], d[yc], s=14, alpha=0.8, color=PALETTE.get(ds), label=ds)
                    ax.axhline(0, color="k", lw=0.7)
                    ax.set_xlabel(xl)
                    ax.set_ylabel(yl)
            fig.tight_layout()
            p = os.path.join(PATHS["figures"], "V45_subjects.png")
            fig.savefig(p, dpi=150)
            plt.close(fig)
            out.append(p)
    return out


# =============================================================================================
# Report
# =============================================================================================
def _fmt_ci(r, e="Estimate_pp", lo="CI_Low_pp", hi="CI_High_pp"):
    return f"{r[e]:+.2f} [{r[lo]:+.2f}, {r[hi]:+.2f}]"


def _md_table(df, cols, header=None, fmt=None):
    header = header or cols
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            f = (fmt or {}).get(c)
            if f is not None:
                cells.append(f(r))
                continue
            v = r[c]
            if isinstance(v, float):
                cells.append("-" if not np.isfinite(v) else f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def ratio_cell(r):
    """Recovered share (X5R), printed only as the plan allows (section 6): the loss interval lies above 0 and at least 95%
    of the resamples are defined. Release 4.5.4 (code review finding M2): until 4.5.3 the loss condition was not checked
    here, so a share could be printed while rule D6 said it is not reported."""
    if np.isfinite(r["Ratio_CI_Low"]) and bool(r["Loss_Distinguishable_From_Zero"]):
        return f"{100 * r['Recovery_Ratio']:.0f}% [{100 * r['Ratio_CI_Low']:.0f}%, {100 * r['Ratio_CI_High']:.0f}%]"
    sh = r["Share_Undefined_Resamples"]
    return ("not reported (loss interval not above 0" + (f"; undefined in {100 * sh:.1f}% of resamples" if np.isfinite(sh) else "") + ")"
            if not bool(r["Loss_Distinguishable_From_Zero"]) else f"not reported (undefined in {100 * sh:.1f}% of resamples)")


def declared_deviations_md(man):
    """Declared deviations from docs/DEV_PLAN_V45.md: the amendments recorded in the manifest, with their hashes, and the
    S3 test used for each dataset (values copied from the manifest, not typed here)."""
    import v45_settings as vs
    L = ["## Declared deviations from the plan\n"]
    am = (man or {}).get("amendments") or {}
    if not am:
        L.append("None recorded in the session-2 manifest.\n")
        return "\n".join(L)
    cur = vs.amendments()
    for k, a in sorted(am.items()):
        same = "matches this code" if cur.get(k) == a else "DIFFERS from this code"
        L.append(f"- Amendment {k} ({a.get('file')}, hash {a.get('hash')}, settings {a.get('settings_hash')}, approved {a.get('approved')}; "
                 f"{same}): {a.get('subject')}. Written after the session-2 build stopped by rule S3 and after the trial counts were "
                 "seen; before any session-2 classification result and before the lock.")
    rows = []
    for ds, e in sorted(((man or {}).get("datasets") or {}).items()):
        if "s3_test" not in e:
            continue
        txt = (f"session-1 checkpoint: {e.get('s3_session1_deviations')} of {e.get('n_subjects_s1', '?')} subjects off its modal count "
               f"{e.get('s3_session1_modal')}")
        if str(e.get("s3_test", "")).startswith("median"):
            rel = e.get("s3_median_rel_diff")
            txt += (f"; median session-2 count {e.get('s3_median_s2'):g} against {e.get('s3_median_s1'):g} in session 1"
                    + (f" ({100 * rel:+.1f}%)" if rel is not None else ""))
        txt += f"; {len(e.get('count_deviations') or {})} subjects off the modal session-2 count {e.get('modal_trials')} (recorded)"
        rows.append(f"  - {ds}: S3 test {e.get('s3_test')} - {txt}")
    if rows:
        L.append("- Rule S3 per dataset:")
        L.extend(rows)
    L.append("")
    return "\n".join(L)


def write_report(info, timer_rows, figs, tables):
    n_checked = consistency_checks(tables)
    con, am, rec, mod, dec, sel, flow = (tables[k] for k in ("contrasts", "arm_means", "recovery", "moderators", "decisions", "selection", "flow"))
    man, prov = info.get("manifest") or {}, info.get("prov") or {}
    L = []
    L.append("# ProjectEEG v4.5 - returning users (development study)\n")
    L.append(f"Run {prov.get('started', '')} | code release {prov.get('code_release', '')} | settings {settings_hash()} | plan {plan_hash()} | "
             f"session-2 manifest {man.get('manifest_hash', '-')} | total {info.get('total_min', float('nan')):.1f} min\n")
    if info.get("smoke"):
        L.append("**SMOKE TEST: the session-2 data are stand-ins made from session 1; the numbers mean nothing.**\n")
    L.append("Development evidence only: no test, no alpha; every interval is an unadjusted 95% bootstrap interval, subjects "
             "resampled within dataset (docs/DEV_PLAN_V45.md section 6). Differences are in percentage points (pp) of balanced accuracy.\n")
    L.append(declared_deviations_md(man))
    comp = info.get("completeness")
    if comp is not None and len(comp):
        n_ok = int(comp["Ok"].sum())
        L.append(f"Completeness (release 4.5.4): {n_ok} of {len(comp)} checks passed - every unit finished, every subject of "
                 "the session-1 checkpoint is a test subject in every replicate, and every usable subject has all system x arm "
                 "values (tables/V45_completeness.csv).\n" if n_ok == len(comp) else
                 f"**INCOMPLETE: {len(comp) - n_ok} of {len(comp)} completeness checks failed (tables/V45_completeness.csv).**\n")
    L.append("## 1. Subjects\n")
    if len(flow):
        L.append(_md_table(flow, ["Dataset", "Test_Subjects", "Session2_Usable", "Session1_Usable", "Both_Usable", "Median_N_S1", "Median_N_S2",
                                  "Median_Eval_S1", "Median_Eval_S2"]))
        why = [f"- {r['Dataset']}: {r['Exclusion_Reasons_S2']}" for _, r in flow.iterrows() if r.get("Exclusion_Reasons_S2")]
        if why:
            L.append("\nWhy session 2 was not usable for some subjects:\n" + "\n".join(why))
    L.append("\n## 2. Decision rules (plan section 7)\n")
    if len(dec):
        for model, d in dec.groupby("Model", sort=False):
            L.append(f"**{model}**\n")
            L.append(_md_table(d, ["Rule", "Claim", "Supported", "Detail"]))
            L.append("")
    L.append("## 3. Contrasts, primary system and others (pp)\n")
    if len(con):
        for model in an.PRIMARY:
            d = con[con["Model"] == model]
            if len(d):
                L.append(f"**{model}**\n")
                L.append(_contrast_md(d))
                L.append("")
    L.append("## 4. Session loss and the share recovered by online alignment\n")
    if len(rec):
        L.append(_md_table(rec, ["Model", "N_Subjects", "loss", "recovery", "ratio"], header=["System", "N", "Loss, ZS static (pp)", "Recovery by online alignment (pp)",
                           "Recovered share"],
                           fmt={"loss": lambda r: _fmt_ci(r, "Mean_Loss_pp", "Loss_CI_Low_pp", "Loss_CI_High_pp"),
                                "recovery": lambda r: f"{r['Mean_Recovery_pp']:+.2f}",
                                "ratio": ratio_cell}))
    L.append("\n## 5. Mean balanced accuracy of every arm (%)\n")
    if len(am):
        for model in an.PRIMARY:
            d = am[am["Model"] == model].sort_values(["Session", "Arm"])
            L.append(f"**{model}**\n")
            L.append(_md_table(d, ["Session", "Arm", "N_Subjects", "bacc", "Brier"], header=["Session", "Arm", "N", "Balanced accuracy (%) [95% interval]", "Brier"],
                               fmt={"bacc": lambda r: f"{r['BAcc_pct']:.2f} [{r['CI_Low_pct']:.2f}, {r['CI_High_pct']:.2f}]", "Brier": lambda r: f"{r['Brier']:.4f}"}))
            L.append("")
    L.append("## 6. Moderators (Spearman after ranking within dataset)\n")
    if len(mod):
        L.append(_md_table(mod[mod["Model"].isin(an.PRIMARY)], ["Model", "Moderator", "Label", "N_Subjects", "rho"], header=["System", "Code", "Question", "N", "rho [95% interval]"],
                           fmt={"rho": lambda r: f"{r['Spearman']:+.2f} [{r['CI_Low']:+.2f}, {r['CI_High']:+.2f}]"}))
    L.append("\n## 7. Choice for the v4.6 protocol (plan section 7, session 2)\n")
    if len(sel):
        for model, s in sel.groupby("Model", sort=False):
            L.append(f"**{model}**: selected arm **{s.loc[s['Selected'], 'Arm'].iloc[0]}** (best by mean: {s.loc[s['Is_Best'], 'Arm'].iloc[0]}).\n")
            L.append(_md_table(s.sort_values("Mean_BAcc_pct", ascending=False), ["Arm", "Mean_BAcc_pct", "diff", "Not_Worse_Than_Margin", "New_Labels"],
                               header=["Arm", "Mean (%)", "Difference to best (pp) [95% interval]", "Within margin", "New labels"],
                               fmt={"diff": lambda r: ("best" if r["Is_Best"] else _fmt_ci(r, "Diff_To_Best_pp", "CI_Low_pp", "CI_High_pp")),
                                    "Not_Worse_Than_Margin": lambda r: "yes" if r["Not_Worse_Than_Margin"] else "no"}))
            L.append("")
    L.append("## 8. Timing\n")
    if timer_rows:
        L.append(_md_table(pd.DataFrame(timer_rows), ["Stage", "Label", "Minutes", "Status"]))
    L.append("\n## 9. Limits (plan section 8)\n")
    L.append("Three datasets from three laboratories with different gaps between sessions; carry-over uses all session-1 trials with "
             "hyper-parameters tuned for 20 trials; the population models see session 1 only; development evidence, not confirmatory.\n")
    L.append(f"\nConsistency checks passed: {n_checked} (headline numbers recomputed from the subject-level rows).\n")
    if figs:
        L.append("Figures: " + ", ".join(os.path.basename(f) for f in figs))
    os.makedirs(PATHS["reports"], exist_ok=True)
    path = os.path.join(PATHS["reports"], "V45_REPORT.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path


def _contrast_md(d):
    rows = ["| Code | Contrast | N | Mean [95% interval] | Dataset-weighted [95% interval] | Share below -2 pp |", "|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        rows.append(f"| {r['Contrast']} | {r['Label']} | {int(r['N_Subjects'])} | {_fmt_ci(r)} | "
                    f"{_fmt_ci(r, 'DatasetWeighted_pp', 'DW_CI_Low_pp', 'DW_CI_High_pp')} | {100 * r['Share_Below_Minus_Harm']:.0f}% |")
    return "\n".join(rows)
