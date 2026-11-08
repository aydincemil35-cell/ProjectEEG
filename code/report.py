"""
ProjectEEG v4.2 - text report of the development stages (results/reports/ProjectEEG_v4.2_report.txt, only with
--development; the confirmatory report is written by report_confirmatory.py).

Rules followed here:
  * every number is formatted from a cell of a table in results/tables/ (never typed in);
  * every sentence that quotes numbers is checked with an assert that the formatted values appear in it;
  * conclusions are chosen by the data (e.g. 'significant after Holm' only when Holm p < alpha), so the
    wording cannot contradict the tables;
  * the primary analysis is stated once (B-1, Core-5, Holm over 5 models); everything else is labelled
    as sensitivity, control or exploratory.
"""
import os
import textwrap
from datetime import datetime

import numpy as np
import pandas as pd

from config import (CONFIG, PATHS, RUNTIME, VERSION, PRIMARY_MODELS, M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3,
                    SCEN_CORE5, SCEN_ALL7, SCEN_NO_LIU)

W = 120


def plural(n, word, plural_word=None):
    n = int(n)
    return f"{n} {word if n == 1 else (plural_word or word + 's')}"


def tbl(name):
    from stages import read_csv_safe
    return read_csv_safe(os.path.join(PATHS["tables"], f"{name}.csv"))


def ci(lo, hi, nd=2):
    return f"[{lo:+.{nd}f}, {hi:+.{nd}f}]"


class Doc:
    def __init__(self):
        self.lines = []

    def add(self, s=""):
        self.lines.append(s)

    def rule(self, ch="="):
        self.add(ch * W)

    def h1(self, title):
        self.add("")
        self.rule()
        self.add(" " + title)
        self.rule()

    def h2(self, title):
        self.add("")
        self.add(" " + title)
        self.add(" " + "-" * min(W - 2, len(title)))

    def p(self, text, indent=" "):
        for para in str(text).split("\n"):
            wrapped = textwrap.wrap(para, width=W - len(indent) - 1, subsequent_indent="  ") or [""]
            for line in wrapped:
                self.add(indent + line)

    def bullet(self, text):
        self.p("* " + text)

    def claim(self, text, *values):
        """Adds a sentence and asserts that each formatted value occurs in it (report/table consistency)."""
        for v in values:
            assert str(v) in text, f"report consistency check failed: '{v}' not in: {text}"
        self.bullet(text)

    def table(self, df, cols):
        """cols: list of (header, column or callable(row), width, fmt)."""
        if df is None or len(df) == 0:
            self.p("(no rows)")
            return
        head = " | ".join(f"{h:<{w}}" if f in (None, "s") else f"{h:>{w}}" for h, _, w, f in cols)
        self.add(" " + head)
        self.add(" " + "-" * min(W, len(head)))
        for _, r in df.iterrows():
            cells = []
            for h, c, w, f in cols:
                v = c(r) if callable(c) else r.get(c, np.nan)
                if f in (None, "s"):
                    cells.append(f"{str(v)[:w]:<{w}}")
                else:
                    try:
                        cells.append(f"{format(float(v), f):>{w}}" if pd.notna(v) else f"{'-':>{w}}")
                    except (TypeError, ValueError):
                        cells.append(f"{str(v)[:w]:>{w}}")
            self.add(" " + " | ".join(cells))


def _row(df, **flt):
    sub = df
    for k, v in flt.items():
        sub = sub[sub[k] == v]
    return sub.iloc[0] if len(sub) == 1 else None


# =============================================================================================
def section_header(d, ctx, prov, mode, total_min, cache_stats, timing_rows):
    d.rule()
    d.add(f" ProjectEEG {VERSION} results report")
    d.rule()
    d.add(f" Run mode            : {mode}")
    d.add(f" Report written      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    d.add(f" Run started         : {prov.get('started', '?')}")
    d.add(f" Config hash         : {ctx.config_hash}   (all CONFIG keys; written into every table)")
    d.add(f" Code hash           : {prov.get('code_hash', '?')}   | git: {prov.get('git', '?')}")
    d.add(f" Analysis plan       : docs/ANALYSIS_PLAN.md, hash {prov.get('analysis_plan_hash', '?')}")
    d.add(f" Worker processes    : {RUNTIME.get('workers', 1)} x {CONFIG.get('CPU_THREADS', 4)} threads (results do not depend on this)")
    env = prov.get("environment", {})
    d.add(f" Environment         : python {env.get('python')} | numpy {env.get('numpy')} | scipy {env.get('scipy')} | "
          f"sklearn {env.get('sklearn')} | mne {env.get('mne')} | moabb {env.get('moabb')} | torch {env.get('torch')}")
    d.add(f" Wall-clock (this run): {total_min:.1f} min")
    if cache_stats:
        d.add(f" EEGNet trainings    : {cache_stats.get('trained', 0)} computed, {cache_stats.get('hits', 0)} identical trainings reused "
              f"within the run (about {cache_stats.get('seconds_saved', 0.0) / 60.0:.0f} min saved)")
    if mode.startswith("smoke"):
        d.add("")
        d.p("SMOKE TEST: 8 subjects per dataset, 1 training epoch, 2 folds. These numbers only show that the code runs; "
            "they are not results and must not be interpreted.")
    d.add("")
    d.p("STATUS OF THE EVIDENCE: the seven benchmark datasets have been analysed in earlier versions (v2-v3.5), and model "
        "settings, adaptation rules and analysis choices were developed while looking at their results. Everything in this "
        "report is therefore development-set evidence: p-values and CIs describe these datasets under the stated model, "
        "but they are not a confirmatory test of the method. A confirmatory test needs datasets that were never used, "
        "analysed once with a plan fixed in advance (planned for v4.2; see docs/ANALYSIS_PLAN.md).")
    if ctx.failures:
        d.add("")
        d.p(f"WARNING: {plural(len(ctx.failures), 'part')} of the run failed; affected tables are incomplete:")
        for k, v in ctx.failures.items():
            d.bullet(f"{k}: {v}")


def section_reading_guide(d):
    d.h1("How to read this report")
    n_cal = CONFIG['TRAINING']['calibration_trials']
    d.bullet(f"ZS = zero-shot balanced accuracy of the model trained on other subjects, without any label of the test subject; "
             f"the subject's first {n_cal} trials are used, unlabelled, for Euclidean alignment. FT = balanced accuracy after "
             f"calibration with the labels of those {n_cal} trials (class-balanced, chronological; fewer for subjects with very "
             "few trials, see Stage A). Both are measured on the same remaining trials. Δ = FT − ZS in percentage points (pp), so Δ "
             "is the value of the calibration LABELS on top of unsupervised alignment. U = FT − 'swapped' accuracy (the subject "
             "evaluated with other subjects' calibration).")
    d.bullet("Hyper-parameters (number of features, LDA shrinkage, adaptation weight, blending weight, ensemble weights) are chosen "
             "inside each training fold on inner-validation subjects that are treated exactly like test subjects: the models used "
             "for this choice are trained without them, and they are aligned with their own first calibration trials only "
             "(changed in v4.1; earlier versions trained on these subjects too).")
    d.bullet("PRIMARY ANALYSIS (fixed before this run, unchanged since v3.5): Stage B-1, random-effects meta-analysis of Δ over "
             "datasets (DerSimonian-Laird with the Hartung-Knapp-Sidik-Jonkman CI), Holm correction across the 5 models, "
             f"alpha = {CONFIG['STATS']['alpha']}. Primary dataset set: {SCEN_CORE5} (all datasets except Liu2024 and Shin2017A); "
             f"{SCEN_ALL7} is co-reported.")
    d.bullet("Everything else is labelled: 'sensitivity' (other ways to analyse the same question), 'control' (diagnostic "
             "experiments) or 'exploratory' (methods not fixed in advance; useful for planning, not for claims).")
    d.bullet("CIs are 95% intervals. Subject-level bootstrap CIs resample subjects; pooled CIs over several datasets resample "
             "subjects within each dataset. The 95% prediction interval (PI) of B-1 is the range expected for the true Δ of a new, "
             "similar dataset.")
    d.bullet(f"Smallest effect size of interest: {CONFIG['STATS'].get('sesoi_pp', 2.0):g} pp (fixed before this run; the same 2 pp as "
             "the loss audit B-2). It is used only to describe what the CIs rule out; it does not change the primary decision rule.")


def section_a(d):
    inv = tbl("A_data_inventory")
    d.h1("Stage A - data used")
    if len(inv) == 0:
        d.p("No inventory table.")
        return
    d.table(inv, [("Dataset", "Dataset", 28, "s"), ("Role", "Role", 22, "s"), ("Status", "Status", 7, "s"),
                  ("Subj", "Loaded_N", 5, ".0f"), ("Expect", "Expected_N", 6, ".0f"), ("Trials", "Trials", 7, ".0f"),
                  ("Ch", "Channels", 3, ".0f"), ("Dur s", "Duration_s", 5, ".2f"),
                  ("Trials/subj", lambda r: f"{r['Trials_Per_Subject_Min']:.0f}-{r['Trials_Per_Subject_Max']:.0f}" if pd.notna(r.get('Trials_Per_Subject_Min')) else "-", 11, "s"),
                  ("File", "File", 40, "s")])
    bench = inv[(inv["Role"] == "benchmark") & (inv["Status"] == "ok")]
    if len(bench):
        n_sub, n_tr = int(bench["Loaded_N"].sum()), int(bench["Trials"].sum())
        txt = f"Benchmark: {plural(len(bench), 'dataset')}, {plural(n_sub, 'subject')}, {n_tr} trials."
        d.claim(txt, plural(n_sub, "subject"), f"{n_tr} trials")
        if RUNTIME.get("max_subjects_per_dataset"):
            d.bullet(f"Smoke test: only the first {RUNTIME['max_subjects_per_dataset']} subjects of each dataset are used.")
            return
        if "Subjects_Calib_Below_Target" in bench.columns:
            target = int(CONFIG["TRAINING"]["calibration_trials"])
            for _, r in bench[bench["Subjects_Calib_Below_Target"].fillna(0) > 0].iterrows():
                n_b = int(r["Subjects_Calib_Below_Target"])
                txt = (f"{r['Dataset']}: {plural(n_b, 'subject')} {'has' if n_b == 1 else 'have'} too few trials for {target} calibration "
                       f"trials (calibration is capped at {CONFIG['TRAINING']['max_calib_fraction']:.0%} of a subject's trials; minimum used: "
                       f"{int(r['Calib_Trials_Min'])}).")
                d.claim(txt, plural(n_b, "subject"), f"{int(r['Calib_Trials_Min'])}")
            r_min = bench.loc[bench["Eval_Trials_Min"].idxmin()]
            txt = (f"Fewest evaluation trials of any subject: {int(r_min['Eval_Trials_Min'])} ({r_min['Dataset']}); one changed prediction "
                   f"then moves balanced accuracy by about {200.0 / max(int(r_min['Eval_Trials_Min']), 1):.1f} pp.")
            d.claim(txt, f"{int(r_min['Eval_Trials_Min'])}")
        miss = bench[bench["Missing_Count"].fillna(0) > 0]
        for _, r in miss.iterrows():
            ids = str(r["Missing_Subject_IDs"]).split(",")
            id_txt = ",".join(ids[:25]) + (f",... ({len(ids)} in total)" if len(ids) > 25 else "")
            n_m = int(r["Missing_Count"])
            d.bullet(f"{r['Dataset']}: {plural(n_m, 'subject')} of the {int(r['Expected_N'])} listed by the dataset "
                     f"{'is' if n_m == 1 else 'are'} not in the checkpoint (ID {id_txt}); not available when the data were built.")


def section_b(d):
    master = tbl("B_master_summary")
    d.h1(f"Stage B - within-dataset cross-subject benchmark ({CONFIG['TRAINING']['n_splits']}-fold over subjects; "
         "no subject is in both training and test)")
    if len(master) == 0:
        d.p("Stage B produced no results.")
        return
    d.table(master, [("Dataset", "Dataset", 13, "s"), ("Model", "Model", 23, "s"), ("N", "N_Subjects", 4, ".0f"),
                     ("Eval", "Eval_Trials_Median", 5, ".0f"), ("ZS %", "ZS_BAcc_Mean", 6, ".2f"), ("FT %", "FT_BAcc_Mean", 6, ".2f"),
                     ("Δ pp", "Delta_Mean_pp", 6, "+.2f"), ("Δ 95% CI", lambda r: ci(r["Delta_CI_Lo"], r["Delta_CI_Hi"]), 16, "s"),
                     ("U pp", "U_Mean_pp", 6, "+.2f"), ("up/down", lambda r: f"{int(r['N_Improved'])}/{int(r['N_Declined'])}", 7, "s")])
    d.p("Eval = median number of evaluation trials per subject. up/down = subjects with Δ > 0 / Δ < 0.")
    neg = master[(master["Delta_CI_Hi"] < 0)]
    pos = master[(master["Delta_CI_Lo"] > 0)]
    d.claim(f"Per-dataset CIs: {plural(len(pos), 'dataset-model row')} with the whole CI above 0, {plural(len(neg), 'row')} with the "
            f"whole CI below 0, out of {len(master)}.", plural(len(pos), "dataset-model row"), f"out of {len(master)}")
    for _, r in neg.iterrows():
        txt = f"{r['Dataset']} / {r['Model']}: Δ = {r['Delta_Mean_pp']:+.2f} pp {ci(r['Delta_CI_Lo'], r['Delta_CI_Hi'])}, i.e. calibration lowered accuracy in this dataset."
        d.claim(txt, f"{r['Delta_Mean_pp']:+.2f}")
    for _, r in master[(master["Delta_Mean_pp"] < 0) & (master["Delta_CI_Hi"] >= 0)].iterrows():
        txt = (f"{r['Dataset']} / {r['Model']}: Δ = {r['Delta_Mean_pp']:+.2f} pp {ci(r['Delta_CI_Lo'], r['Delta_CI_Hi'])}; the CI includes 0, "
               "so this is not evidence of negative transfer.")
        d.claim(txt, f"{r['Delta_Mean_pp']:+.2f}")


def section_b1(d):
    b1 = tbl("B1_meta_analysis")
    d.h1("Stage B-1 - meta-analysis over datasets (PRIMARY ANALYSIS)")
    if len(b1) == 0:
        d.p("No meta-analysis table.")
        return
    alpha = float(CONFIG["STATS"]["alpha"])
    head = b1[b1["Scenario"].isin([SCEN_CORE5, SCEN_ALL7])]
    d.table(head, [("Scenario", "Scenario", 8, "s"), ("Model", "Model", 23, "s"), ("k", "k_Datasets", 2, ".0f"), ("N", "Total_N", 4, ".0f"),
                   ("Pooled Δ", "Meta_Delta_pp", 8, "+.2f"), ("HKSJ 95% CI", lambda r: ci(r["HKSJ_CI_Lo"], r["HKSJ_CI_Hi"]), 16, "s"),
                   ("p", "HKSJ_p", 6, ".3f"), ("Holm p", "HKSJ_Holm_p", 6, ".3f"), ("I² %", "I2_pct", 5, ".1f"),
                   ("95% PI", lambda r: ci(r["PI_Lo"], r["PI_Hi"]) if pd.notna(r.get("PI_Lo", np.nan)) else "-", 16, "s")])
    d.p("p = unadjusted HKSJ p; Holm p = adjusted over the 5 models of the same scenario (the decision rule). "
        "PI = 95% prediction interval for the true Δ of a new dataset (t with k−2 df; wide when k is small or I² is large). "
        "DerSimonian-Laird normal CIs (too narrow with k = 5-7) are in tables/B1_meta_analysis.csv.")
    d.h2("Result of the primary test")
    for scen in (SCEN_CORE5, SCEN_ALL7):
        sub = b1[b1["Scenario"] == scen]
        sig = sub[sub["HKSJ_Holm_p"] < alpha]
        k, n = int(sub["k_Datasets"].max()), int(sub["Total_N"].max())
        label = "primary" if scen == SCEN_CORE5 else "co-reported"
        if len(sig) == 0:
            d.claim(f"{scen} ({label}; k={k} datasets, N={n} subjects): no model has a Holm-adjusted p below {alpha}.", f"N={n}")
        else:
            parts = [f"{r['Model']} ({r['Meta_Delta_pp']:+.2f} pp {ci(r['HKSJ_CI_Lo'], r['HKSJ_CI_Hi'])}, Holm p = {r['HKSJ_Holm_p']:.3f})"
                     for _, r in sig.iterrows()]
            txt = f"{scen} ({label}; k={k} datasets, N={n} subjects): statistically significant after Holm correction: " + "; ".join(parts) + "."
            d.claim(txt, *[f"{r['Meta_Delta_pp']:+.2f} pp" for _, r in sig.iterrows()])
        rest = sub[sub["HKSJ_Holm_p"] >= alpha]
        if len(rest):
            parts = [f"{r['Model']} ({r['Meta_Delta_pp']:+.2f} pp, Holm p = {r['HKSJ_Holm_p']:.3f})" for _, r in rest.iterrows()]
            d.claim(f"{scen}: not significant after Holm correction: " + "; ".join(parts) + ".",
                    *[f"Holm p = {r['HKSJ_Holm_p']:.3f}" for _, r in rest.iterrows()])
    c5 = b1[b1["Scenario"] == SCEN_CORE5].set_index("Model")
    a7 = b1[b1["Scenario"] == SCEN_ALL7].set_index("Model")
    for m in PRIMARY_MODELS:
        if m in c5.index and m in a7.index:
            s5, s7 = c5.loc[m, "HKSJ_Holm_p"] < alpha, a7.loc[m, "HKSJ_Holm_p"] < alpha
            if s5 != s7:
                txt = (f"{m} is {'significant' if s5 else 'not significant'} in {SCEN_CORE5} (Holm p = {c5.loc[m, 'HKSJ_Holm_p']:.3f}) "
                       f"but {'significant' if s7 else 'not significant'} in {SCEN_ALL7} (Holm p = {a7.loc[m, 'HKSJ_Holm_p']:.3f}); "
                       f"the conclusion depends on which datasets are pooled, so it is not robust.")
                d.claim(txt, f"{c5.loc[m, 'HKSJ_Holm_p']:.3f}", f"{a7.loc[m, 'HKSJ_Holm_p']:.3f}")

    if "SESOI_Reading" in b1.columns:
        sesoi = float(CONFIG["STATS"].get("sesoi_pp", 2.0))
        d.h2(f"What the CIs rule out (smallest effect of interest {sesoi:g} pp; secondary reading)")
        for scen in (SCEN_CORE5, SCEN_ALL7):
            for _, r in b1[b1["Scenario"] == scen].iterrows():
                txt = (f"{scen}, {r['Model']}: HKSJ CI {ci(r['HKSJ_CI_Lo'], r['HKSJ_CI_Hi'])} -> {r['SESOI_Reading']}; the 95% CI "
                       f"excludes average gains above {r['HKSJ_CI_Hi']:+.2f} pp.")
                d.claim(txt, f"{r['HKSJ_CI_Hi']:+.2f}", str(r["SESOI_Reading"]))
        pi5 = b1[(b1["Scenario"] == SCEN_CORE5) & b1["PI_Lo"].notna()]
        if len(pi5):
            n_neg = int((pi5["PI_Lo"] < 0).sum())
            d.claim(f"{SCEN_CORE5}: the 95% prediction interval includes values below 0 for {n_neg} of {len(pi5)} models, i.e. for those "
                    "models a new dataset with no gain or a loss is compatible with the observed heterogeneity.", f"{n_neg} of {len(pi5)}")
    d.h2("Leave-one-dataset-out sensitivity")
    loo = b1[~b1["Scenario"].isin([SCEN_CORE5, SCEN_ALL7, "Core-5, PhysionetMI without 6 recording-anomaly subjects"])]
    n_scen = int(loo["Scenario"].nunique())
    for m in PRIMARY_MODELS:
        g = loo[loo["Model"] == m]
        if len(g) == 0:
            continue
        n_pos = int((g["HKSJ_CI_Lo"] > 0).sum())
        n_holm = int((g["HKSJ_Holm_p"] < alpha).sum())
        txt = (f"{m}: HKSJ CI above 0 in {n_pos} of {len(g)} leave-out scenarios; Holm p < {alpha} in {n_holm} of {len(g)}; "
               f"pooled Δ ranges {g['Meta_Delta_pp'].min():+.2f} to {g['Meta_Delta_pp'].max():+.2f} pp.")
        d.claim(txt, f"{n_pos} of {len(g)}", f"{g['Meta_Delta_pp'].min():+.2f}")
    d.p(f"({n_scen} scenarios: All-7 without Liu2024, without Shin2017A, and each Core-5 dataset left out of Core-5 and of All-7. "
        "Full table: tables/B1_meta_analysis.csv.)")
    clean_lbl = "Core-5, PhysionetMI without 6 recording-anomaly subjects"
    cl = b1[b1["Scenario"] == clean_lbl]
    if len(cl):
        d.h2("PhysionetMI recording anomalies (sensitivity)")
        n_sig_c = int((cl["HKSJ_Holm_p"] < alpha).sum())
        n_sig_5 = int((b1[b1["Scenario"] == SCEN_CORE5]["HKSJ_Holm_p"] < alpha).sum())
        rng = f"{cl['Meta_Delta_pp'].min():+.2f} to {cl['Meta_Delta_pp'].max():+.2f} pp"
        d.claim(f"Core-5 with PhysionetMI subjects 88, 89, 92, 100, 104 and 106 removed (known recording/annotation problems): pooled Δ "
                f"of the five models from {rng}; {n_sig_c} of {len(cl)} models significant after Holm ({n_sig_5} with all subjects).",
                rng, f"{n_sig_c} of {len(cl)}")
        for _, r in cl.iterrows():
            r5 = _row(b1, Scenario=SCEN_CORE5, Model=r["Model"])
            if r5 is not None and (r5["HKSJ_Holm_p"] < alpha) != (r["HKSJ_Holm_p"] < alpha):
                d.claim(f"{r['Model']}: Holm p = {r5['HKSJ_Holm_p']:.3f} with all subjects, {r['HKSJ_Holm_p']:.3f} without the six; the "
                        "significance decision depends on these subjects.", f"{r5['HKSJ_Holm_p']:.3f}", f"{r['HKSJ_Holm_p']:.3f}")


def section_b2(d):
    b2 = tbl("B2_loss_audit")
    d.h1("Stage B-2 - how often does calibration lower a subject's accuracy by more than 2 pp?")
    if len(b2) == 0:
        d.p("No table.")
        return
    d.p("With few evaluation trials one changed prediction moves accuracy by several pp, so a '>2 pp loss' rate is noisy. The "
        "null column gives the rate expected if fine-tuning had no effect at all: each trial whose prediction changed between ZS "
        "and FT is counted as a gain or a loss with probability 1/2 (exact, per subject, conditional on the observed changes; "
        "v3.5 assumed a fixed 4.5% change rate instead).")
    d.table(b2, [("Model", "Model", 23, "s"), ("Subset", "Subset", 18, "s"), ("N", "N_Subjects", 4, ".0f"),
                 ("eval trials", "Median_Eval_Trials", 11, ".0f"), ("1 trial = pp", "One_Trial_Step_pp_Median", 12, ".1f"),
                 ("loss>2pp %", "Observed_Loss_GT_2pp_Pct", 10, ".1f"), ("null %", "Null_Expected_Loss_GT_2pp_Pct", 7, ".1f"),
                 ("changed %", "Median_Discordant_Pct", 9, ".1f")])
    for m in (M_FBCSP, M_TS, M_ENS3):
        r = _row(b2, Model=m, Subset="All datasets")
        if r is None:
            continue
        rel = "below" if r["Observed_Loss_GT_2pp_Pct"] < r["Null_Expected_Loss_GT_2pp_Pct"] else "at or above"
        txt = (f"{m}: {r['Observed_Loss_GT_2pp_Pct']:.1f}% of subjects lose more than 2 pp, {rel} the {r['Null_Expected_Loss_GT_2pp_Pct']:.1f}% "
               "expected from trial-level noise alone.")
        d.claim(txt, f"{r['Observed_Loss_GT_2pp_Pct']:.1f}%", f"{r['Null_Expected_Loss_GT_2pp_Pct']:.1f}%")
    d.p("A rate below the null is consistent with an average gain; it does not show that no individual subject is harmed.")


def section_b3(d):
    lme, cal = tbl("B3_subject_level_lme"), tbl("B3_null_calibration")
    d.h1("Stage B-3 - subject-level random-intercept model (sensitivity analysis)")
    if len(lme) == 0:
        d.p("No table.")
        return
    d.p("Same question as B-1 analysed on subject-level Δ: Δ_ij = β + u_dataset + e_ij, REML, one residual variance per dataset, "
        "Satterthwaite degrees of freedom from the expected information of the variance parameters (v4.2; v4.1 used the observed "
        "information, which gave df < 1 for several rows and was clipped to 1). When the between-dataset variance τ² is estimated "
        "as exactly 0 the model becomes a fixed-effect analysis with ~N degrees of freedom and a much narrower CI; the null "
        "calibration below shows what that costs.")
    d.table(lme[lme["Scenario"].isin([SCEN_CORE5, SCEN_ALL7])],
            [("Scenario", "Scenario", 8, "s"), ("Model", "Model", 23, "s"),
             ("HKSJ Δ [CI]", lambda r: f"{r['HKSJ_Delta_pp']:+.2f} {ci(r['HKSJ_CI_Lo'], r['HKSJ_CI_Hi'])}", 23, "s"),
             ("Holm", "HKSJ_Holm_p", 5, ".3f"), ("LME β [CI]", lambda r: f"{r['LME_Beta_pp']:+.2f} {ci(r['LME_CI_Lo'], r['LME_CI_Hi'])}", 23, "s"),
             ("df", "LME_Satterthwaite_df", 6, ".1f"), ("df obs.", lambda r: r.get("LME_Satterthwaite_df_observed_info", np.nan), 7, ".1f"),
             ("LME Holm", "LME_Holm_p", 8, ".3f"),
             ("τ²=0", lambda r: "yes" if str(r["LME_Tau2_At_Zero"]).lower() in ("true", "1") else "no", 4, "s")])
    if len(cal):
        d.h2("Null calibration on the fitted design (true effect 0; subjects, variances and τ² taken from the data)")
        worst = cal[cal["Tau2_Scenario"] == "Q-profile 95% upper limit"].groupby("Method")["Type1_Error"].max()
        names = {"hksj": "HKSJ (primary)", "lme_satterthwaite": "LME, Satterthwaite df (expected information)",
                 "lme_satterthwaite_observed_info": "LME, Satterthwaite df (observed information, as in v4.1)", "lme_z": "LME, normal (z) CI",
                 "pooled_subject_t": "pooled subjects, t with N-1 df", "two_level_bootstrap": "two-level bootstrap"}
        n_sim = int(cal["n_sim"].max())
        mc = float(cal["MC_SE_at_0.05"].max())
        d.p(f"{n_sim} simulated benchmarks per row (Monte-Carlo SE of a 5% rate: {mc:.3f}). τ² is set to its REML estimate and to "
            "the upper end of its 95% Q-profile CI, because τ² = 0 estimates are common with 5-7 datasets even when τ² > 0.")
        for meth, val in worst.items():
            d.claim(f"{names.get(meth, meth)}: largest type-I error at the τ² upper limit = {val:.3f} (nominal {CONFIG['STATS']['alpha']}).", f"{val:.3f}")
        d.p("Full table: tables/B3_null_calibration.csv. HKSJ stays the primary method; the LME is reported as a sensitivity analysis.")


def section_b4(d):
    b4 = tbl("B4_multiplicity")
    d.h1("Stage B-4 - multiplicity sensitivity (same 5 tests, other corrections)")
    if len(b4) == 0:
        d.p("No table.")
        return
    d.table(b4, [("Scenario", "Scenario", 8, "s"), ("Model", "Model", 23, "s"), ("p", "HKSJ_p", 6, ".3f"), ("Holm", "Holm5_p", 6, ".3f"),
                 ("minP (corr)", "MinP_p_PooledWithinCorr", 11, ".3f"), ("minP (indep)", "MinP_p_IndependentBetween", 12, ".3f"),
                 ("gatekeeping", lambda r: (f"{r['Gatekeeping_p']:.3f} ({r['Gatekeeping_Family']})" if str(r["Gatekeeping_Tested"]).lower() in ("true", "1")
                                            else f"not tested ({r['Gatekeeping_Family']})"), 24, "s")])
    diff = float(np.max(np.abs(b4["MinP_p_PooledWithinCorr"] - b4["Holm5_p"])))
    d.claim(f"The correlation-aware step-down minP adjustment differs from Holm by at most {diff:.3f}.", f"{diff:.3f}")
    d.p("minP is a valid alternative to Holm for the same family. Serial gatekeeping (FBCSP, TS-LDA, EEGNet-DANN first; ensembles "
        "only if all three are rejected) would be a different, smaller family; it was chosen after earlier results were seen, so "
        "it is shown only as a sensitivity analysis and cannot replace the Holm decision of B-1.")


def section_b5(d):
    b5 = tbl("B5_secondary_metrics")
    d.h1("Stage B-5 - secondary metrics: threshold-free discrimination (ROC-AUC) and probability quality (Brier score)")
    if len(b5) == 0:
        d.p("No table.")
        return
    d.p("Same random-effects pooling as B-1 (DL + HKSJ), applied to the change from ZS to FT in ROC-AUC (pp) and in Brier score "
        "(x100; negative = better). AUC does not depend on the decision threshold: a balanced-accuracy gain with an AUC change "
        "near 0 means calibration mainly re-centres the threshold, not that it separates the classes better. Secondary "
        "endpoints, no multiplicity adjustment.")
    d.table(b5, [("Scenario", "Scenario", 8, "s"), ("Model", "Model", 23, "s"),
                 ("Δ BAcc [CI]", lambda r: f"{r['BAcc_Delta']:+.2f} {ci(r['BAcc_CI_Lo'], r['BAcc_CI_Hi'])}", 23, "s"),
                 ("Δ AUC [CI]", lambda r: f"{r['AUC_Delta']:+.2f} {ci(r['AUC_CI_Lo'], r['AUC_CI_Hi'])}", 23, "s"),
                 ("Δ Brier x100 [CI]", lambda r: f"{r['Brier_Delta']:+.2f} {ci(r['Brier_CI_Lo'], r['Brier_CI_Hi'])}", 23, "s")])
    for _, r in b5[b5["Scenario"] == SCEN_CORE5].iterrows():
        auc_state = ("above 0" if r["AUC_CI_Lo"] > 0 else ("below 0" if r["AUC_CI_Hi"] < 0 else "includes 0"))
        bacc_state = ("above 0" if r["BAcc_CI_Lo"] > 0 else ("below 0" if r["BAcc_CI_Hi"] < 0 else "includes 0"))
        txt = (f"{SCEN_CORE5}, {r['Model']}: Δ BAcc {r['BAcc_Delta']:+.2f} pp (CI {bacc_state}), Δ AUC {r['AUC_Delta']:+.2f} pp "
               f"(CI {auc_state}), Δ Brier x100 {r['Brier_Delta']:+.2f}.")
        d.claim(txt, f"{r['BAcc_Delta']:+.2f}", f"{r['AUC_Delta']:+.2f}", f"{r['Brier_Delta']:+.2f}")


def section_b6(d):
    b6 = tbl("B6_moderators")
    d.h1("Stage B-6 - who gains from calibration? (EXPLORATORY)")
    if len(b6) == 0:
        d.p("No table.")
        return
    d.p("Within-dataset Spearman correlation between a subject's Δ and a covariate measured on the calibration trials only "
        "(so the covariate and Δ share no evaluation trial and no measurement noise), pooled over datasets with Fisher's z and "
        "DL + HKSJ. Exploratory: no correction for the 10 tests, not a basis for claims.")
    d.table(b6, [("Covariate", "Covariate_Label", 52, "s"), ("Model", "Model", 23, "s"), ("k", "k_Datasets", 2, ".0f"),
                 ("N", "N", 4, ".0f"), ("ρ [CI]", lambda r: f"{r['Pooled_rho']:+.2f} {ci(r['CI_Lo'], r['CI_Hi'])}", 23, "s"),
                 ("p", "HKSJ_p", 6, ".3f")])
    n_ex = int(((b6["CI_Lo"] > 0) | (b6["CI_Hi"] < 0)).sum())
    d.claim(f"{n_ex} of {len(b6)} pooled correlations have a CI that excludes 0.", f"{n_ex} of {len(b6)}")


def section_convergence(d):
    cv = tbl("B_eegnet_convergence")
    d.h1("EEGNet-DANN training diagnostic (Stage B)")
    if len(cv) == 0:
        d.p("No table.")
        return
    ep = int(cv["Epochs"].max())
    d.p(f"Mean training loss per epoch of the outer (all training subjects) and inner (inner-training subjects) networks, "
        f"{ep} epochs as fixed since v3.5. A loss that still falls clearly over the last epochs suggests the network is not "
        "converged; this is a diagnostic only, the number of epochs is not changed after seeing it.")
    d.table(cv, [("Dataset", "Dataset", 13, "s"), ("Network", "Network", 7, "s"), ("folds", "N_Folds", 5, ".0f"),
                 ("last/first loss", "Last_Over_First_Loss", 15, ".3f"), ("% decrease, last 3 epochs", "Pct_Decrease_Last3_Epochs", 25, ".1f")])
    o = cv[cv["Network"] == "outer"]
    if len(o):
        r = o.loc[o["Pct_Decrease_Last3_Epochs"].idxmax()]
        d.claim(f"Largest decrease over the last 3 epochs: {r['Pct_Decrease_Last3_Epochs']:.1f}% ({r['Dataset']}, outer network).",
                f"{r['Pct_Decrease_Last3_Epochs']:.1f}%")


def section_r(d):
    r = tbl("R_reproducibility")
    d.h1("Stage R - reproducibility check")
    if len(r) == 0:
        d.p("Not run (use the default stages, or --stages R).")
        return
    for _, row in r.iterrows():
        if "Rows_Compared" not in row or pd.isna(row.get("Rows_Compared", np.nan)):
            d.bullet(f"{row['Dataset']}: {row['Status']}")
            continue
        proc = "?"
        try:
            import json
            with open(os.path.join(PATHS["markers"], f"R__{row['Dataset']}.json"), "r", encoding="utf-8") as fh:
                proc = json.load(fh).get("process", "?")
        except Exception:
            pass
        where = {"worker": "in a worker process", "main": "in the main process"}.get(proc, "")
        txt = (f"{row['Dataset']}: the Stage B evaluation was recomputed with the EEGNet weight cache off"
               f"{' (' + where + ')' if where else ''}; "
               f"{int(row['Rows_Compared'])} of {int(row['Rows_Stage_B'])} subject-model rows compared, largest difference "
               f"{row['Max_Abs_Diff']:.2e} -> {row['Status']}.")
        d.claim(txt, f"{int(row['Rows_Compared'])} of {int(row['Rows_Stage_B'])}", str(row["Status"]))


def section_c(d):
    rep, c2, ref_chk = tbl("C1_repeated_cv_summary"), tbl("C2_ablation"), tbl("C2_reference_check")
    d.h1("Stage C - repeated cross-validation, baselines and component ablations")
    if len(rep):
        n_rep = int(rep["N_Replicates"].max())
        d.h2(f"C-1 Repeated cross-validation ({n_rep} replicates: Stage B plus {n_rep - 1} new subject partitions and seeds)")
        d.table(rep, [("Dataset", "Dataset", 13, "s"), ("Model", "Model", 23, "s"), ("N", "N_Subjects", 4, ".0f"),
                      ("Δ mean", "Delta_Mean_Over_Replicates", 7, "+.2f"), ("Δ min", "Delta_Min", 6, "+.2f"), ("Δ max", "Delta_Max", 6, "+.2f"),
                      ("SD between reps", "Between_Replicate_SD", 15, ".2f"), ("B-1 SE", "StageB_SE", 6, ".2f"), ("SD/SE", "SD_Over_SE", 5, ".2f"),
                      ("CI>0 reps", "Replicates_CI_Above_0", 9, ".0f")])
        d.p("'SD between reps' = SD of the dataset-mean Δ across replicates (training-set, partition and seed variability). The "
            "B-1 standard error (SD/√n over subjects) does not contain this variability; SD/SE near or above 1 means the B-1 "
            f"uncertainty for that dataset is understated. With {n_rep} replicates the SD itself is imprecise.")
        worst = rep.loc[rep["SD_Over_SE"].idxmax()] if rep["SD_Over_SE"].notna().any() else None
        if worst is not None:
            d.claim(f"Largest ratio: {worst['Dataset']} / {worst['Model']}, SD between replicates {worst['Between_Replicate_SD']:.2f} pp vs "
                    f"B-1 SE {worst['StageB_SE']:.2f} pp (ratio {worst['SD_Over_SE']:.2f}).", f"{worst['SD_Over_SE']:.2f}")
        n_hi = int((rep["SD_Over_SE"] >= 1.0).sum())
        d.claim(f"{n_hi} of {len(rep)} dataset-model rows have SD/SE of 1 or more.", f"{n_hi} of {len(rep)}")
    if len(ref_chk):
        n_diff = int(ref_chk["N_Different"].sum())
        n_tot = int(ref_chk["N_Subjects"].sum())
        if n_diff == 0:
            d.claim(f"Check: the three C-2 reference systems reproduce the Stage B models for all {n_tot} subject rows (same folds, seeds "
                    "and code; differences below 1e-9 pp).", f"{n_tot}")
        else:
            d.claim(f"WARNING: {n_diff} of {n_tot} C-2 reference rows differ from Stage B (largest difference "
                    f"{ref_chk['Max_Abs_Diff_pp'].max():.4f} pp); see tables/C2_reference_check.csv.", f"{n_diff} of {n_tot}")
    if len(c2):
        pooled = c2[c2["Dataset"] == "Pooled"]
        n_ds, n_sub = int(pooled["N_Datasets"].max()), int(pooled["N_Subjects"].max())
        d.h2(f"C-2 Baselines and ablations, pooled over {plural(n_ds, 'dataset')} (N = {n_sub} subjects)")
        d.table(pooled, [("Category", "Category", 22, "s"), ("Variant", "Variant", 50, "s"), ("ZS %", "ZS_BAcc_Mean", 6, ".2f"),
                         ("FT %", "FT_BAcc_Mean", 6, ".2f"), ("Δ [CI]", lambda r: f"{r['Delta_Mean_pp']:+.2f} {ci(r['Delta_CI_Lo'], r['Delta_CI_Hi'])}", 23, "s"),
                         ("ref − variant FT [CI]", lambda r: "reference" if str(r["Is_Reference"]).lower() in ("true", "1")
                          else f"{r['Ref_Minus_Variant_FT_pp']:+.2f} {ci(r['Ref_Minus_Variant_CI_Lo'], r['Ref_Minus_Variant_CI_Hi'])}", 23, "s")])
        d.p("'ref − variant' > 0 means the variant is worse than its reference (FBCSP, TS-LDA or EEGNet-DANN full system; since "
            "v4.1 the references are the Stage B models). Ablated deep backbones use the adaptation settings of the reference model of "
            "the same fold, so only the ablated component differs.")
        nonref = pooled[~pooled["Is_Reference"].astype(str).str.lower().isin(["true", "1"])]
        clear = nonref[(nonref["Ref_Minus_Variant_CI_Lo"] > 0) | (nonref["Ref_Minus_Variant_CI_Hi"] < 0)]
        unclear = nonref.drop(clear.index)
        for _, r in clear.iterrows():
            direction = "worse" if r["Ref_Minus_Variant_FT_pp"] > 0 else "better"
            txt = (f"{r['Variant']}: fine-tuned accuracy {abs(r['Ref_Minus_Variant_FT_pp']):.2f} pp {direction} than {r['Reference']} "
                   f"{ci(r['Ref_Minus_Variant_CI_Lo'], r['Ref_Minus_Variant_CI_Hi'])}.")
            d.claim(txt, f"{abs(r['Ref_Minus_Variant_FT_pp']):.2f} pp")
        if len(unclear):
            d.claim(f"For the other {plural(len(unclear), 'variant')} the CI of 'ref − variant' includes 0, so these comparisons do not show "
                    "a difference.", plural(len(unclear), "variant"))
        for ref, noea in (("FBCSP full system (reference)", "FBCSP without EA"), ("TS-LDA full system (reference)", "TS-LDA without EA")):
            a, b = _row(pooled, Variant=ref), _row(pooled, Variant=noea)
            if a is not None and b is not None:
                g = a["ZS_BAcc_Mean"] - b["ZS_BAcc_Mean"]
                txt = f"Euclidean alignment, zero-shot: {ref.split(' ')[0]} {b['ZS_BAcc_Mean']:.2f}% without EA vs {a['ZS_BAcc_Mean']:.2f}% with EA ({g:+.2f} pp)."
                d.claim(txt, f"{g:+.2f} pp")
        d.p("Per-dataset rows: tables/C2_ablation.csv. No combined 'synergy' of components is claimed; each row is one comparison.")


def section_c3(d):
    by_ds, meta = tbl("C3_variants_by_dataset"), tbl("C3_variants_meta")
    d.h1("Stage C-3 - exploratory adaptation variants (computed inside Stage B on the same folds and splits)")
    if len(by_ds) == 0:
        d.p("No table.")
        return
    d.p("EXPLORATORY. TS-LDA intercept-only = only the decision threshold is recalibrated; rho-gate = the adaptation rule proposed "
        "for v3.6 (weights frozen when k/N_calib > 2); calibration-LOO choice = per subject, pick full or intercept-only adaptation "
        "by leave-one-out Brier score on the calibration trials; calibration-Brier ensemble = per-subject ensemble weights from the "
        "zero-shot Brier score on the calibration trials. None of these is part of the primary analysis.")
    if len(meta):
        d.table(meta, [("Scenario", "Scenario", 8, "s"), ("Variant", "Variant", 50, "s"), ("k", "k_Datasets", 2, ".0f"),
                       ("variant − ref [HKSJ CI]", lambda r: f"{r['Variant_Minus_Ref_pp']:+.2f} {ci(r['VMR_HKSJ_CI_Lo'], r['VMR_HKSJ_CI_Hi'])}", 23, "s"),
                       ("p", "VMR_HKSJ_p", 6, ".3f"), ("Δ with variant [HKSJ CI]", lambda r: f"{r['Delta_pp']:+.2f} {ci(r['Delta_HKSJ_CI_Lo'], r['Delta_HKSJ_CI_Hi'])}", 24, "s")])
    rg = by_ds[by_ds["Variant"] == "TS-LDA rho-gate (proposal P4)"]
    if len(rg) and "RhoGate_OffsetOnly_Rate" in rg.columns:
        n_tot = int(rg["N_Subjects"].sum())
        rate = float(np.average(rg["RhoGate_OffsetOnly_Rate"], weights=rg["N_Subjects"])) * 100.0
        txt = (f"The rho-gate fell back to offset-only adaptation for {rate:.1f}% of {n_tot} subjects (rho = k/N_calib from "
               f"{rg['Rho_Min'].min():.1f} to {rg['Rho_Max'].max():.1f}), so in practice it is an intercept-only method here.")
        d.claim(txt, f"{rate:.1f}%", f"{rg['Rho_Min'].min():.1f}")
    d.p("Per-dataset rows: tables/C3_variants_by_dataset.csv.")


def section_d(d):
    curve, diffs, tail = tbl("D1_calibration_curve"), tbl("D2_paired_differences"), tbl("D_fixed_tail_audit")
    offset = int(CONFIG["STAGES"]["extended_fixed_eval_offset"])
    d.h1(f"Stage D - calibration budget (evaluation always on the trials after the first {offset})")
    if len(curve) == 0:
        d.p("No table.")
        return
    for ds in CONFIG["STAGES"]["extended_curve_datasets"]:
        if ds not in set(curve["Dataset"]):
            d.bullet(f"{ds}: no subject has more than {offset + 10} trials, so it is not part of this stage.")
    for ds, g in tail.groupby("Dataset", sort=False) if len(tail) else []:
        parts = [f"{plural(r['N_Subjects'], 'subject')} with {int(r['Total_Trials'])} trials ({int(r['Eval_Trials'])} evaluation trials)"
                 for _, r in g.iterrows()]
        n_el, n_st, n_short = int(g["N_Eligible"].iloc[0]), int(g["N_Strict"].iloc[0]), int(g["N_Too_Short"].iloc[0])
        txt = f"{ds}: " + ", ".join(parts) + f"; {n_st} of {n_el} use the strict fixed split."
        if n_short:
            txt += f" {plural(n_short, 'subject')} with too few trials {'is' if n_short == 1 else 'are'} excluded."
        d.claim(txt, f"{n_st} of {n_el}")
    budgets = sorted(curve["Calib_Trials"].unique())
    piv_rows = []
    for (ds, m), g in curve.groupby(["Dataset", "Model"], sort=False):
        row = {"Dataset": ds, "Model": m}
        for b in budgets:
            v = g[g["Calib_Trials"] == b]["FT_BAcc_Mean"]
            row[f"N={b}"] = float(v.iloc[0]) if len(v) else np.nan
        piv_rows.append(row)
    piv = pd.DataFrame(piv_rows)
    d.table(piv, [("Dataset", "Dataset", 11, "s"), ("Model", "Model", 34, "s")] + [(f"N={b}", f"N={b}", 6, ".2f") for b in budgets])
    d.p("Fine-tuned balanced accuracy (%) by number of calibration trials. Target-only models use only the calibration trials.")
    if len(diffs):
        show = [b for b in (budgets[0], 20, budgets[-1]) if b in budgets]
        show = list(dict.fromkeys(show))
        d.h2("D-2 Paired differences (subjects as pairs)")
        rows = []
        for (ds, comp), g in diffs.groupby(["Dataset", "Comparison"], sort=False):
            row = {"Dataset": ds, "Comparison": comp}
            for b in show:
                r = g[g["Calib_Trials"] == b]
                row[f"N={b}"] = f"{r['Diff_pp'].iloc[0]:+.2f} {ci(r['CI_Lo'].iloc[0], r['CI_Hi'].iloc[0])}" if len(r) else "-"
            rows.append(row)
        d.table(pd.DataFrame(rows), [("Dataset", "Dataset", 11, "s"), ("Comparison", "Comparison", 34, "s")] + [(f"N={b}", f"N={b}", 22, "s") for b in show])
        for (ds, comp), g in diffs.groupby(["Dataset", "Comparison"], sort=False):
            last = g[g["Calib_Trials"] == budgets[-1]]
            if len(last):
                r = last.iloc[0]
                state = "above 0" if r["CI_Lo"] > 0 else ("below 0" if r["CI_Hi"] < 0 else "includes 0")
                txt = f"{ds}, {comp}, {int(r['Calib_Trials'])} trials: {r['Diff_pp']:+.2f} pp {ci(r['CI_Lo'], r['CI_Hi'])} (CI {state})."
                d.claim(txt, f"{r['Diff_pp']:+.2f} pp")


def section_e(d):
    e1, e2, e3, info = tbl("E1_pair_summary"), tbl("E2_clustered"), tbl("E3_regime_summary"), tbl("E_pair_info")
    d.h1("Stage E - cross-dataset transfer (source model trained on another dataset, calibrated on the target subject)")
    if len(e1) == 0:
        d.p("No table.")
        return
    from stages import E_LOGIT, E_NOGRL, E_PROBE_CAL, E_PROBE_5F, E_ENS, E_GATE_DANN, E_GATE_BRIER, E_GATE_BOTH
    if len(info):
        d.table(info, [("Pair", "Pair", 40, "s"), ("common ch", "Common_Channels", 9, ".0f"), ("src subj", "Source_Subjects", 8, ".0f"),
                       ("tgt subj", "Target_Subjects", 8, ".0f"), ("samples", "Samples", 7, ".0f")])
    d.h2("E-1 Per pair: primary models and controls")
    show = e1[e1["Role"].isin(["primary", "control"])]
    d.table(show, [("Pair", "Pair", 36, "s"), ("Model", "Model", 48, "s"), ("N", "N_Subjects", 3, ".0f"), ("ZS %", "ZS_BAcc_Mean", 6, ".2f"),
                   ("FT %", "FT_BAcc_Mean", 6, ".2f"), ("Δ pp", "Delta_Mean_pp", 6, "+.2f"), ("class-1 %", "ZS_Pred_Class1_Pct_Mean", 9, ".1f")])
    d.p(f"Controls: '{E_LOGIT}' removes the mean logit offset measured on the calibration trials; '{E_NOGRL}' is single-scale EEGNet "
        f"without domain-adversarial training (same adaptation settings as EEGNet-DANN); '{E_PROBE_CAL}' fits a new LDA on frozen deep features using only the calibration "
        f"trials; '{E_PROBE_5F}' uses about 80% of the subject's trials (an upper reference, not a usable method). class-1 % = share "
        "of zero-shot predictions in class 1 (50% = balanced).")
    for pair in CONFIG["CROSS_DATASET"]["regime_b_pairs"]:
        a, b, c = _row(e1, Pair=pair, Model=M_DANN), _row(e1, Pair=pair, Model=M_FBCSP), _row(e1, Pair=pair, Model=E_PROBE_5F)
        if a is None or b is None:
            continue
        rel = "below" if a["ZS_BAcc_Mean"] < b["ZS_BAcc_Mean"] else "at or above"
        txt = f"{pair}: EEGNet-DANN zero-shot {a['ZS_BAcc_Mean']:.2f}%, {rel} FBCSP ({b['ZS_BAcc_Mean']:.2f}%)"
        vals = [f"{a['ZS_BAcc_Mean']:.2f}%", f"{b['ZS_BAcc_Mean']:.2f}%"]
        if c is not None:
            txt += f"; the within-subject probe on the same frozen features reaches {c['ZS_BAcc_Mean']:.2f}%"
            vals.append(f"{c['ZS_BAcc_Mean']:.2f}%")
        d.claim(txt + ".", *vals)
    if len(e2):
        d.h2("E-2 All pairs together, counting each target subject once")
        d.table(e2, [("Model", "Model", 40, "s"), ("rows", "N_Rows", 4, ".0f"), ("subj", "N_Unique_Targets", 4, ".0f"),
                     ("Δ [CI], unique subjects", lambda r: f"{r['Clustered_Delta_pp']:+.2f} {ci(r['Clustered_CI_Lo'], r['Clustered_CI_Hi'])}", 23, "s"),
                     ("Holm (Wilcoxon)", "Clustered_Holm_p", 15, ".3f"),
                     ("target-dataset RE Δ [HKSJ CI]", lambda r: f"{r['TargetRE_Delta_pp']:+.2f} {ci(r['TargetRE_HKSJ_CI_Lo'], r['TargetRE_HKSJ_CI_Hi'])}"
                      if pd.notna(r["TargetRE_Delta_pp"]) else "-", 29, "s"), ("Holm", "TargetRE_Holm_p", 5, ".3f")])
        d.p("Rows are subject-pair results; a target subject that appears in several pairs is averaged first, so it is counted once.")
    if len(e3):
        d.h2("E-3 Transfer regime split and exploratory calibration-based gating")
        rb = ", ".join(CONFIG["CROSS_DATASET"]["regime_b_pairs"])
        d.p(f"Regime B = {rb} (the pairs on which the source deep head failed in v3.5; fixed before this run). Regime A = all other pairs. "
            f"Gating rules (EXPLORATORY, decided from the calibration trials only): '{E_GATE_DANN}' replaces the fine-tuned DANN by "
            "the calibration-trial probe when the probe's weight vector is nearly orthogonal to the source head (cosine < "
            f"{CONFIG['EXPLORATORY']['head_gate_cos_threshold']}) or the zero-shot calibration accuracy is below "
            f"{CONFIG['EXPLORATORY']['head_gate_zs_bacc_floor']}; '{E_GATE_BRIER}' weights the three models by their zero-shot Brier "
            "score on the calibration trials.")
        d.table(e3, [("Regime", "Regime", 6, "s"), ("Model", "Model", 47, "s"), ("role", "Role", 11, "s"), ("subj", "N_Unique_Targets", 4, ".0f"),
                     ("ZS %", "ZS_Mean", 6, ".2f"), ("FT %", "FT_Mean", 6, ".2f"),
                     ("Δ [CI]", lambda r: f"{r['Clustered_Delta_pp']:+.2f} {ci(r['Clustered_CI_Lo'], r['Clustered_CI_Hi'])}", 23, "s"),
                     ("vs reference [CI]", lambda r: f"{r['FT_Minus_Reference_pp']:+.2f} {ci(r['FT_Minus_Reference_CI_Lo'], r['FT_Minus_Reference_CI_Hi'])}"
                      if pd.notna(r.get("FT_Minus_Reference_pp", np.nan)) else "", 23, "s")])
        for regime in ("A", "B"):
            r = _row(e3, Regime=regime, Model=M_DANN)
            if r is not None:
                txt = f"EEGNet-DANN, regime {regime}: Δ = {r['Clustered_Delta_pp']:+.2f} pp {ci(r['Clustered_CI_Lo'], r['Clustered_CI_Hi'])} over {plural(r['N_Unique_Targets'], 'target subject')}."
                d.claim(txt, f"{r['Clustered_Delta_pp']:+.2f} pp")
        rd, rf = _row(e3, Regime="B", Model=M_DANN), _row(e3, Regime="B", Model=M_FBCSP)
        if rd is not None and rf is not None:
            if rd["ZS_Mean"] < rf["ZS_Mean"]:
                txt = (f"In regime B the zero-shot EEGNet-DANN ({rd['ZS_Mean']:.2f}%) is below zero-shot FBCSP ({rf['ZS_Mean']:.2f}%), so part of "
                       "the regime-B gain is the 20 calibration trials re-aligning a source head that does not fit the target; this is not "
                       "the same as personalising a model that already works.")
            else:
                txt = (f"In this run the regime-B zero-shot EEGNet-DANN ({rd['ZS_Mean']:.2f}%) is not below zero-shot FBCSP "
                       f"({rf['ZS_Mean']:.2f}%), so the v3.5 head mismatch did not recur.")
            d.claim(txt, f"{rd['ZS_Mean']:.2f}%", f"{rf['ZS_Mean']:.2f}%")


def section_e4(d):
    e4, skipped = tbl("E4_preprocessing_control"), tbl("E4_skipped_conditions")
    d.h1("Stage E-4 - PhysionetMI preprocessing control (source = PhysionetMI under 5 preprocessing pipelines)")
    if len(e4) == 0:
        d.p("No table.")
        return
    d.p("Control experiment: one source model per condition and target, so there is no CI; differences between conditions "
        "are descriptive. Condition 5 changes several steps at once (FIR instead of IIR filtering, ICA, Autoreject, baseline), "
        "so an effect there cannot be attributed to one step. Head cos = cosine between the source deep-LDA head and an LDA fitted "
        "on all of the target subject's trials (1 = same direction).")
    d.table(e4, [("Condition", "Condition", 44, "s"), ("Target", "Target", 12, "s"), ("Model", "Model", 48, "s"), ("N", "N_Subjects", 3, ".0f"),
                 ("ZS %", "ZS_BAcc_Mean", 6, ".2f"), ("FT %", "FT_BAcc_Mean", 6, ".2f"), ("head cos", "Head_Cosine_Oracle_Mean", 8, ".3f")])
    for tgt in e4["Target"].unique():
        g = e4[(e4["Target"] == tgt) & (e4["Model"] == M_DANN)]
        if len(g):
            lo, hi = g.loc[g["ZS_BAcc_Mean"].idxmin()], g.loc[g["ZS_BAcc_Mean"].idxmax()]
            txt = (f"PhysionetMI -> {tgt}, EEGNet-DANN zero-shot: lowest {lo['ZS_BAcc_Mean']:.2f}% ({lo['Condition']}), "
                   f"highest {hi['ZS_BAcc_Mean']:.2f}% ({hi['Condition']}).")
            d.claim(txt, f"{lo['ZS_BAcc_Mean']:.2f}%", f"{hi['ZS_BAcc_Mean']:.2f}%")
    for _, r in skipped.iterrows() if len(skipped) else []:
        d.bullet(f"Skipped: {r['Factor_Mode']} -> {r['Target']} ({r['Reason'][:150]})")


def section_f(d):
    f = tbl("F_heldout_summary")
    if len(f) == 0:
        return
    d.h1("Stage F - held-out datasets (evaluated once with the unchanged protocol)")
    d.table(f, [("Dataset", "Dataset", 13, "s"), ("Model", "Model", 23, "s"), ("N", "N_Subjects", 4, ".0f"), ("ZS %", "ZS_BAcc_Mean", 6, ".2f"),
                ("FT %", "FT_BAcc_Mean", 6, ".2f"), ("Δ [CI]", lambda r: f"{r['Delta_Mean_pp']:+.2f} {ci(r['Delta_CI_Lo'], r['Delta_CI_Hi'])}", 23, "s")])


def section_timing(d, timing_rows):
    d.h1("Run time")
    from stages import read_csv_safe
    units = read_csv_safe(os.path.join(PATHS["logs"], "unit_timings.csv"))
    t = pd.DataFrame(timing_rows)
    if len(t):
        if len(units):
            comp = units.groupby("Stage")["Original_Seconds"].sum() / 60.0
            t["Compute_Min"] = [comp.get(s.replace("-", ""), np.nan) if s.replace("-", "") in comp.index else np.nan for s in t["Stage"]]
        d.table(t, [("Stage", "Stage", 6, "s"), ("What", "Label", 52, "s"), ("wall min", "Minutes", 8, ".1f"),
                    ("compute min (incl. earlier runs)", lambda r: r.get("Compute_Min", np.nan), 32, ".1f"), ("status", "Status", 24, "s")])
        d.p("With several worker processes the long units are computed in the parallel phase (PAR); the stage rows then only "
            "collect their outputs, and 'compute min' adds up the time the units took in their workers.")
    if len(units):
        top = units.sort_values("Original_Seconds", ascending=False).head(10)
        d.p("Longest units: " + "; ".join(f"{r['Stage']} {r['Unit']} {r['Original_Seconds'] / 60.0:.1f} min" for _, r in top.iterrows()))


def section_limitations(d):
    master = tbl("B_master_summary")
    d.h1("Limitations")
    if len(master):
        k = int(master["Dataset"].nunique())
        d.bullet(f"The meta-analysis has only {k} datasets, so between-dataset heterogeneity is estimated with few degrees of freedom; "
                 "HKSJ CIs are wide by construction and the I² values are imprecise.")
    d.bullet(f"Calibration uses {CONFIG['TRAINING']['calibration_trials']} trials; datasets with few trials per subject leave few "
             "evaluation trials, so one changed prediction moves a subject's accuracy by several pp (see B-2).")
    d.bullet("Deep-learning results come from one training seed per fold in Stages B, D and E; C-1 shows how much the dataset-level "
             "results move with a new partition and seed (on three datasets).")
    d.bullet("Hyper-parameter grids, adaptation rules, ensemble weights and model settings were developed on these same datasets in "
             "earlier versions; only datasets never used before, analysed once with a fixed plan, give an untouched estimate.")
    d.bullet("The B-1 standard errors treat subjects as the only source of sampling variability; the variability of the trained "
             "models (C-1) is not included.")
    d.bullet("Zero-shot accuracy uses the 20 calibration trials for unsupervised alignment, so Δ measures the value of their labels, "
             "not the value of the 20 trials as such.")
    d.bullet("Stage E pairs share target subjects, and E-4 has one source model per condition; both are diagnostic, not confirmatory.")


def write_report(ctx, timing_rows, figs, cache_stats, total_min, mode, prov):
    d = Doc()
    section_header(d, ctx, prov, mode, total_min, cache_stats, timing_rows)
    section_reading_guide(d)
    for fn in (section_a, section_b, section_b1, section_b2, section_b3, section_b4, section_b5, section_b6, section_convergence,
               section_c, section_c3, section_d, section_e, section_e4, section_r, section_f):
        try:
            fn(d)
        except Exception as e:  # one broken section must not hide the others
            d.p(f"[this section could not be written: {type(e).__name__}: {e}]")
            print(f" [warn] report section {fn.__name__} failed: {type(e).__name__}: {e}")
    try:
        section_timing(d, timing_rows)
    except Exception as e:
        d.p(f"[timing section failed: {e}]")
    section_limitations(d)
    d.h1("Files")
    d.p(f"Tables: {PATHS['tables']} (subject-level rows in subject_level/). Logs: {PATHS['logs']}.")
    for f in figs:
        if f.endswith(".png"):
            d.bullet(os.path.relpath(f, PATHS["results"]))
    os.makedirs(PATHS["reports"], exist_ok=True)
    path = os.path.join(PATHS["reports"], f"ProjectEEG_v{VERSION}_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(d.lines) + "\n")
    return path
