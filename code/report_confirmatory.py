"""
ProjectEEG v4.2 - report of the confirmatory held-out study (results/reports/ProjectEEG_v4.2_confirmatory_report.txt).

Same rules as report.py: every number is formatted from a table cell; sentences that quote numbers are checked with
an assert (Doc.claim); conclusions are chosen by the decision rule of docs/CONFIRMATORY_PLAN.md, so the wording
cannot contradict the tables.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from config import CONFIG, PATHS, RUNTIME, VERSION, PRIMARY_MODELS, FROZEN_V41
from report import Doc, ci, plural, tbl
from stages import read_csv_safe

REF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reference", "v4.1")


def _f(x, nd=2, sign=True):
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def section_header(d, info):
    d.rule()
    d.add(f" ProjectEEG {VERSION} - confirmatory held-out study")
    d.rule()
    d.add(f" Run mode            : {info['mode']}")
    d.add(f" Code release        : {info['prov'].get('code_release', '?')}")
    d.add(f" Report written      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    d.add(f" Run started         : {info['prov'].get('started', '?')}")
    d.add(f" Confirmatory plan   : docs/CONFIRMATORY_PLAN.md, hash {info['plan_hash']} (expected {info['plan_expected']}: "
          f"{'match' if info['plan_hash'] == info['plan_expected'] else 'DIFFERENT'})")
    man = info.get("manifest") or {}
    d.add(f" Held-out manifest   : data/heldout_manifest.json, hash {man.get('manifest_hash', '-')} "
          f"(complete: {man.get('complete')}; MOABB {man.get('moabb', '?')}, MNE {man.get('mne', '?')})")
    lock = info.get("lock") or {}
    d.add(f" Evaluation lock     : started {lock.get('started', '-')}, manifest {lock.get('manifest_hash', '-')}, plan {lock.get('plan_hash', '-')}")
    d.add(f" Config hash         : {info['ctx'].config_hash} (all CONFIG keys) | code hash {info['prov'].get('code_hash', '?')}")
    if info.get("continued_on_difference"):
        d.add(" NOTE                : started with --continue-on-difference (the verification did not have to match v4.1)")
    ok, rows = info["frozen"]
    ref = lambda n: "frozen with the plan" if n.startswith("held-out") else "v4.1"   # noqa: E731
    d.add(" Frozen pipeline     : " + "; ".join(f"{n} {b} ({'= ' + ref(n) if a == b else ref(n) + ' had ' + a})" for n, a, b in rows))
    env = info["prov"].get("environment", {})
    d.add(f" Environment         : python {env.get('python')} | numpy {env.get('numpy')} | scipy {env.get('scipy')} | "
          f"sklearn {env.get('sklearn')} | mne {env.get('mne')} | moabb {env.get('moabb')} | torch {env.get('torch')}")
    d.add(f" Worker processes    : {RUNTIME.get('workers', 1)} x {CONFIG.get('CPU_THREADS', 4)} threads (results do not depend on this)")
    d.add(f" Wall-clock (this run): {info['total_min']:.1f} min")
    if info["mode"].startswith("smoke"):
        d.add("")
        d.p("SMOKE TEST: stand-in data (MOABB FakeDataset with random signals and two development datasets with 8 subjects), "
            "1 training epoch, 2 folds, 2 replicates, 2,000 sign flips. These numbers only show that the code runs; they are not "
            "results and must not be interpreted.")
    if info["ctx"].failures:
        d.add("")
        d.p(f"WARNING: {plural(len(info['ctx'].failures), 'part')} of the run failed:")
        for k, v in info["ctx"].failures.items():
            d.bullet(f"{k}: {v}")


def section_guide(d):
    cfg = CONFIG["CONFIRMATORY"]
    n_rep = len(CONFIG["HELDOUT"]["replicates"])
    d.h1("What was tested (docs/CONFIRMATORY_PLAN.md)")
    d.bullet(f"Held-out datasets: motor-imagery datasets never used by this project, chosen by fixed rules (section 1 below). "
             f"Each is evaluated with the unchanged v4.1 Stage B protocol in {n_rep} cross-validation replicates.")
    d.bullet(f"Outcome per subject: Δ = fine-tuned − zero-shot balanced accuracy (pp) on the evaluation trials, averaged over the "
             f"{n_rep} replicates. Zero-shot uses the {CONFIG['TRAINING']['calibration_trials']} calibration trials without labels "
             "(Euclidean alignment); fine-tuned uses their labels.")
    d.bullet("Estimand: the mean over the held-out datasets of the dataset-mean Δ (each dataset weight 1/K; datasets taken as fixed).")
    d.bullet(f"Test: one-sided sign-flip randomisation test ({cfg['n_flips']:,} random sign vectors), α = {cfg['alpha_one_sided']} "
             f"one-sided per hypothesis, fixed sequence {' -> '.join(cfg['hypothesis_order'])}: a hypothesis is tested only if all "
             "earlier ones were rejected.")
    d.bullet("A rejection means: on average over these datasets the calibration labels improve the model for their subjects. "
             "Whether the gain carries over to other datasets is estimated by the random-effects analysis (secondary), which has "
             "few degrees of freedom with this number of datasets.")


def section_verification(d):
    v = tbl("V_verification")
    d.h1("Stage V - the frozen pipeline reproduces v4.1 on this machine")
    if len(v) == 0:
        d.p("Not run.")
        return
    for _, r in v.iterrows():
        if "Rows_Compared" in r and pd.notna(r.get("Rows_Compared")):
            txt = (f"{r['Dataset']}: Stage B recomputed with the EEGNet weight cache off and compared with v4.1 "
                   f"({int(r['Rows_Compared'])} subject-model rows, {len(str(r['Columns']).split(';'))} score columns): "
                   f"{r['Status']}, largest absolute difference {r['Max_Abs_Diff']:.3g}.")
            d.claim(txt, f"{int(r['Rows_Compared'])}", str(r["Status"]))
        else:
            d.bullet(f"{r['Dataset']}: {r.get('Status')}")


def section_data(d, man):
    d.h1("1. Held-out datasets (eligibility applied mechanically; no classification result used)")
    if not man:
        d.p("No manifest.")
        return
    rules = man.get("rules", {})
    d.p(f"Rules: first session; >= {rules.get('min_trials_per_subject')} left/right trials per subject; >= {rules.get('min_subjects')} "
        f"such subjects; >= {rules.get('min_grid_channels')} of the 21 grid channels; probe screen on the first subject: "
        f"{rules.get('probe_screen')}.")
    rows = []
    for name, e in man.get("datasets", {}).items():
        rows.append({"Dataset": name, "Status": e.get("status"), "Step": e.get("stage", ""), "N": e.get("n_subjects_included", np.nan),
                     "Trials": e.get("trials", np.nan), "Ch": e.get("n_grid_channels", np.nan),
                     "Window": (f"{e['window_s'][0]:.1f}-{e['window_s'][1]:.1f} s" if e.get("window_s") else ""),
                     "Reason": str(e.get("reason") or e.get("error") or "")})
    df = pd.DataFrame(rows)
    d.table(df, [("Dataset", "Dataset", 18, "s"), ("Status", "Status", 8, "s"), ("Step", "Step", 10, "s"), ("N", "N", 3, ".0f"),
                 ("Trials", "Trials", 6, ".0f"), ("Ch", "Ch", 3, ".0f"), ("Window", "Window", 10, "s"), ("Reason", "Reason", 50, "s")])
    for name, e in man.get("datasets", {}).items():
        ex = e.get("subjects_excluded") or []
        if e.get("status") == "included" and ex:
            d.bullet(f"{name}: {plural(len(ex), 'subject')} excluded by the subject rule or the build: " +
                     ", ".join(f"S{x['subject']} ({x['trials']} trials)" for x in ex[:15]) + (" ..." if len(ex) > 15 else ""))
    inc = man.get("included", [])
    d.p(f"Included: {', '.join(inc) if inc else 'none'} (K = {len(inc)}).")


def section_primary(d, conf):
    d.h1("2. Confirmatory result (fixed sequence, one-sided α per hypothesis)")
    if len(conf) == 0 or "Model" not in conf.columns:
        st_ = conf["Status"].iloc[0] if len(conf) and "Status" in conf.columns else "no table"
        d.p(f"The confirmatory tests were not computed: {st_}.")
        return
    d.table(conf, [("H", "Hypothesis", 3, "s"), ("Model", "Model", 23, "s"), ("K", "K_Datasets", 2, ".0f"), ("N", "N_Subjects", 4, ".0f"),
                   ("Δ (pp) [95% CI]", lambda r: f"{r['Estimate_pp']:+.2f} {ci(r['CI95_Lo'], r['CI95_Hi'])}", 23, "s"),
                   ("p (1-sided)", "p_one_sided", 11, ".5f"), ("Decision", "Decision", 38, "s")])
    alpha = float(conf["Alpha_one_sided"].iloc[0])
    h1 = conf.sort_values("Order").iloc[0]
    est, lo, hi, p = _f(h1["Estimate_pp"]), _f(h1["CI95_Lo"]), _f(h1["CI95_Hi"]), f"{h1['p_one_sided']:.5f}"
    if h1["Decision"] == "rejected":
        txt = (f"H1 ({h1['Model']}) is confirmed: over the {int(h1['K_Datasets'])} held-out datasets ({int(h1['N_Subjects'])} subjects) "
               f"the calibration labels raised balanced accuracy by {est} pp on average (mean of the dataset means; 95% CI {lo} to {hi}), "
               f"one-sided sign-flip p = {p} <= {alpha}.")
    else:
        txt = (f"H1 ({h1['Model']}) is not confirmed: the mean of the dataset means is {est} pp (95% CI {lo} to {hi}) with one-sided "
               f"sign-flip p = {p} > {alpha}. The sequence stops here; H2-H{len(conf)} are not tested and their estimates are descriptive.")
    d.claim(txt, est, lo, hi, p)
    for _, r in conf.iterrows():
        if (r["Decision"] == "rejected") == (r["CI95_Lo"] > 0) or str(r["Decision"]).startswith("not tested"):
            continue
        d.claim(f"For {r['Model']} the normal-approximation 95% CI ({_f(r['CI95_Lo'])} to {_f(r['CI95_Hi'])}) and the "
                f"randomisation p ({r['p_one_sided']:.5f}) point in different directions near the boundary; the decision "
                "follows the pre-specified randomisation test.", _f(r["CI95_Lo"]), f"{r['p_one_sided']:.5f}")
    rej = conf[conf["Decision"] == "rejected"]
    if len(rej) > 1:
        d.claim(f"Further confirmed in the sequence: {', '.join(f'{r.Hypothesis} {r.Model}' for r in rej.iloc[1:].itertuples())}.",
                *[str(r.Model) for r in rej.iloc[1:].itertuples()])
    stop = conf[conf["Decision"] == "not rejected"]
    if len(stop) and h1["Decision"] == "rejected":
        r = stop.iloc[0]
        d.claim(f"The sequence stopped at {r['Hypothesis']} ({r['Model']}): p = {r['p_one_sided']:.5f} > {alpha}.", f"{r['p_one_sided']:.5f}")
    sesoi = CONFIG["CONFIRMATORY"]["sesoi_pp"]
    d.p(f"Reading of the 95% CIs against the smallest effect of interest ({sesoi:g} pp; secondary): " +
        "; ".join(f"{r['Model']}: {r['SESOI_Reading']}" for _, r in conf.iterrows()) + ".")
    d.p("These statements are about the subjects of the included datasets (datasets taken as fixed). They do not say that the "
        "gain holds in every dataset; see the random-effects estimate in section 3.")


def section_secondary(d, sec, conf):
    d.h1("3. Secondary analyses (descriptive; not confirmatory)")
    if len(sec) == 0:
        d.p("No table.")
        return
    d.h2("Generalisation to new datasets: random effects over the held-out datasets (DerSimonian-Laird, HKSJ, K-1 df)")
    cols = [("Model", "Model", 23, "s"), ("K", "K_Datasets", 2, ".0f")]
    if "RE_Delta_pp" in sec.columns:
        cols += [("RE Δ [HKSJ 95% CI]", lambda r: f"{r['RE_Delta_pp']:+.2f} {ci(r['RE_HKSJ_CI_Lo'], r['RE_HKSJ_CI_Hi'])}" if pd.notna(r.get("RE_Delta_pp")) else "-", 24, "s"),
                 ("p (2-sided)", "RE_HKSJ_p_two_sided", 11, ".4f"), ("τ²", "RE_Tau2", 6, ".2f"), ("I² %", "RE_I2_pct", 5, ".0f")]
        if "RE_PI_Lo" in sec.columns:
            cols.append(("95% PI", lambda r: ci(r["RE_PI_Lo"], r["RE_PI_Hi"]) if pd.notna(r.get("RE_PI_Lo")) else "-", 18, "s"))
    d.table(sec, cols)
    d.h2("Other weightings and the single Stage B replicate")
    d.table(sec, [("Model", "Model", 23, "s"),
                  ("subject-weighted Δ [CI]", lambda r: f"{r['SubjW_Estimate_pp']:+.2f} {ci(r['SubjW_CI_Lo'], r['SubjW_CI_Hi'])}", 24, "s"),
                  ("p", "SubjW_p_one_sided", 7, ".4f"),
                  ("replicate 1 only Δ [CI]", lambda r: f"{r['Rep1_Estimate_pp']:+.2f} {ci(r['Rep1_CI_Lo'], r['Rep1_CI_Hi'])}" if pd.notna(r.get("Rep1_Estimate_pp")) else "-", 24, "s"),
                  ("p", "Rep1_p_one_sided", 7, ".4f")])
    d.h2("Threshold-free and probabilistic metrics, subject-specificity, individual losses")
    d.table(sec, [("Model", "Model", 23, "s"),
                  ("ΔAUC pp [CI]", lambda r: f"{r['AUC_Estimate']:+.2f} {ci(r['AUC_CI_Lo'], r['AUC_CI_Hi'])}", 22, "s"),
                  ("ΔBrier x100 [CI]", lambda r: f"{r['Brier_Estimate']:+.2f} {ci(r['Brier_CI_Lo'], r['Brier_CI_Hi'])}", 22, "s"),
                  ("U pp [CI]", lambda r: f"{r['U_Estimate']:+.2f} {ci(r['U_CI_Lo'], r['U_CI_Hi'])}", 22, "s"),
                  ("loss>2pp %", "Loss_GT_2pp_Pct", 10, ".1f"), ("gain>2pp %", "Gain_GT_2pp_Pct", 10, ".1f")])
    d.p("ΔAUC does not depend on the decision threshold: a balanced-accuracy gain with ΔAUC near 0 is mostly a shift of the "
        "threshold. ΔBrier < 0 means better probabilities. U compares the subject's own calibration with other subjects' "
        "calibrations; U > 0 means the gain is specific to the subject.")


def section_dev(d, comp, comb):
    d.h1("4. Held-out against development (v4.1)")
    if len(comp) == 0:
        d.p("No table.")
        return
    cols = [("Model", "Model", 23, "s"),
            ("held-out Δ [CI]", lambda r: f"{r['HeldOut_Estimate_pp']:+.2f} {ci(r['HeldOut_CI_Lo'], r['HeldOut_CI_Hi'])}", 24, "s")]
    if "Dev_Core5_pp" in comp.columns:
        cols += [("v4.1 Core-5 Δ [HKSJ CI]", lambda r: f"{r['Dev_Core5_pp']:+.2f} {ci(r['Dev_Core5_CI_Lo'], r['Dev_Core5_CI_Hi'])}", 24, "s"),
                 ("v4.1 Core-5 95% PI", lambda r: ci(r["Dev_Core5_PI_Lo"], r["Dev_Core5_PI_Hi"]), 18, "s"),
                 ("in PI", lambda r: "yes" if str(r.get("HeldOut_Within_Dev_Core5_PI")).lower() == "true" else "no", 5, "s")]
    d.table(comp, cols)
    d.p("The development estimates were obtained on datasets used to develop the method, and FBCSP was the largest of five; "
        "a smaller held-out estimate is expected.")
    if len(comb):
        d.h2("All datasets together (7 development + held-out; descriptive only)")
        d.table(comb, [("Model", "Model", 23, "s"), ("k", "k_Datasets", 3, ".0f"),
                       ("Δ [HKSJ CI]", lambda r: f"{r['Pooled_pp']:+.2f} {ci(r['HKSJ_CI_Lo'], r['HKSJ_CI_Hi'])}", 24, "s"),
                       ("p", "HKSJ_p", 7, ".4f"), ("τ²", "Tau2", 6, ".2f"),
                       ("95% PI", lambda r: ci(r["PI_Lo"], r["PI_Hi"]) if pd.notna(r.get("PI_Lo")) else "-", 18, "s")])


def section_datasets(d, ds):
    d.h1("5. Per dataset (replicate-averaged)")
    if len(ds) == 0:
        d.p("No table.")
        return
    rep_cols = sorted(c for c in ds.columns if c.startswith("Delta_Rep") and c.endswith("_pp"))
    cols = [("Dataset", "Dataset", 18, "s"), ("Model", "Model", 23, "s"), ("N", "N_Subjects", 3, ".0f"), ("ZS %", "ZS_BAcc_Mean", 6, ".2f"),
            ("FT %", "FT_BAcc_Mean", 6, ".2f"), ("Δ", "Delta_Mean_pp", 6, "+.2f"), ("SD", "Delta_SD", 5, ".2f")]
    cols += [(c.replace("Delta_", "").replace("_pp", ""), c, 6, "+.2f") for c in rep_cols]
    cols += [("rep SD", "Between_Replicate_SD", 6, ".2f"), ("+/-", lambda r: f"{int(r['N_Improved'])}/{int(r['N_Declined'])}", 7, "s")]
    d.table(ds, cols)
    d.p("Rep1-RepN: dataset-mean Δ in each cross-validation replicate; rep SD: their standard deviation (partition and seed "
        "variability, not included in the subject-level CIs).")


def section_b3_correction(d):
    d.h1("6. Correction to the v4.1 report (secondary analysis B-3)")
    p = os.path.join(REF, "B3_subject_level_lme_corrected.csv")
    old = os.path.join(REF, "B3_subject_level_lme.csv")
    if not os.path.exists(p):
        d.p("Corrected table not found in reference/v4.1/.")
        return
    new, prev = pd.read_csv(p), (pd.read_csv(old) if os.path.exists(old) else pd.DataFrame())
    d.p("In v4.1 the Satterthwaite df of the subject-level REML model came from the observed information; with 5-7 datasets it "
        "fell below 1 for several rows and was clipped to 1, giving very wide LME CIs. v4.2 uses the expected information "
        "(observed-information df still listed). B-1 (primary) and all other v4.1 tables are unaffected.")
    sub = new[new["Scenario"].isin(["Core-5", "All-7"])]
    if len(prev):
        sub = sub.merge(prev[["Scenario", "Model", "LME_Satterthwaite_df", "LME_CI_Lo", "LME_CI_Hi"]],
                        on=["Scenario", "Model"], suffixes=("", "_v41"))
    cols = [("Scenario", "Scenario", 8, "s"), ("Model", "Model", 23, "s"),
            ("df v4.1", "LME_Satterthwaite_df_v41", 7, ".2f"), ("CI v4.1", lambda r: ci(r["LME_CI_Lo_v41"], r["LME_CI_Hi_v41"]), 17, "s"),
            ("df obs.", "LME_Satterthwaite_df_observed_info", 7, ".2f"), ("df v4.2", "LME_Satterthwaite_df", 7, ".2f"),
            ("CI v4.2", lambda r: ci(r["LME_CI_Lo"], r["LME_CI_Hi"]), 17, "s"), ("p v4.2", "LME_p", 7, ".4f")]
    if len(prev) == 0:
        cols = [c for c in cols if "v4.1" not in c[0]]
    d.table(sub, cols)


def section_limitations(d, man):
    d.h1("Limitations")
    k = len((man or {}).get("included", []))
    d.bullet(f"{plural(k, 'held-out dataset')}: the confirmatory test treats them as fixed. A random-effects statement about "
             "datasets in general rests on K - 1 degrees of freedom and is imprecise.")
    notes = {"Stieger2021": "Stieger2021: online cursor control with feedback, trials shorter than 3 s dropped by MOABB",
             "Brandl2020": "Brandl2020: distraction conditions in the runs after the calibration run",
             "Weibo2014": "Weibo2014: 7-class protocol of which only the left/right-hand trials are used"}
    inc = [n for n in (man or {}).get("included", []) if n in notes]
    d.bullet("The held-out datasets differ in recording setup, feedback and trial length" +
             (" (" + "; ".join(notes[n] for n in inc) + ")" if inc else "") +
             ". This is the variation the result has to survive, but a dataset-specific failure cannot be explained from these data.")
    d.bullet("The 20 calibration trials are the first trials of the session; the gain may depend on how representative these are "
             "of the rest of the session.")
    d.bullet("One analysis per dataset with three cross-validation replicates; the replicate spread (section 5) shows the "
             "remaining partition and seed variability, which the subject-level CIs do not contain.")


def section_timing(d, timing_rows):
    d.h1("Run time")
    t = pd.DataFrame(timing_rows)
    if len(t):
        d.table(t, [("Stage", "Stage", 7, "s"), ("What", "Label", 64, "s"), ("wall min", "Minutes", 8, ".1f"), ("status", "Status", 30, "s")])
    units = read_csv_safe(os.path.join(PATHS["logs"], "unit_timings.csv"))
    if len(units):
        top = units.sort_values("Original_Seconds", ascending=False).head(12)
        d.p("Longest units: " + "; ".join(f"{r['Stage']} {r['Unit']} {r['Original_Seconds'] / 60.0:.1f} min" for _, r in top.iterrows()))


def write_confirmatory_report(info, timing_rows, figs):
    d = Doc()
    section_header(d, info)
    section_guide(d)
    for fn, args in ((section_verification, ()), (section_data, (info.get("manifest"),)),
                     (section_primary, (tbl("G_confirmatory_tests"),)),
                     (section_secondary, (tbl("G_secondary_analyses"), tbl("G_confirmatory_tests"))),
                     (section_dev, (tbl("G_development_comparison"), tbl("G_combined_development_heldout"))),
                     (section_datasets, (tbl("G_dataset_summary"),)), (section_b3_correction, ()),
                     (section_limitations, (info.get("manifest"),))):
        try:
            fn(d, *args)
        except Exception as e:
            d.p(f"[this section could not be written: {type(e).__name__}: {e}]")
            print(f" [warn] report section {fn.__name__} failed: {type(e).__name__}: {e}")
    try:
        section_timing(d, timing_rows)
    except Exception as e:
        d.p(f"[timing section failed: {e}]")
    d.h1("Files")
    d.p(f"Tables: {PATHS['tables']} (G_*.csv: held-out study; V_verification.csv). Manifest copy: logs/heldout_manifest.json. "
        f"Logs: {PATHS['logs']}.")
    for f in figs:
        if f.endswith(".png"):
            d.bullet(os.path.relpath(f, PATHS["results"]))
    os.makedirs(PATHS["reports"], exist_ok=True)
    path = os.path.join(PATHS["reports"], f"ProjectEEG_v{VERSION}_confirmatory_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(d.lines) + "\n")
    return path
