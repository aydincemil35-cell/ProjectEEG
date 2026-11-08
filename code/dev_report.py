"""
ProjectEEG v4.3 - report of the development study (results/reports/ProjectEEG_v4.3_development_report.txt).

Same rules as report.py and report_confirmatory.py: every number is formatted from a table cell; sentences that quote
numbers are checked with an assert (Doc.claim); the decisions are taken from H_decisions.csv, which applies
docs/DEVELOPMENT_PLAN.md section 5 mechanically, so the wording cannot contradict the tables.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from config import (CONFIG, PATHS, RUNTIME, VERSION, CODE_RELEASE, V431_GOVERNANCE, M_FBCSP, M_TS, M_DANN, M_MASTER,
                    M_SIMPLE, M_FBCSP_GATED, M_TS_GATED)
from report import Doc, ci, plural, tbl


def _f(x, nd=2, sign=True):
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _pct(x, nd=1):
    return f"{100.0 * float(x):.{nd}f}%"


def _row(df, **flt):
    if df is None or len(df) == 0:
        return None
    m = np.ones(len(df), dtype=bool)
    for k, v in flt.items():
        if k not in df.columns:
            return None
        m &= (df[k] == v).to_numpy()
    sub = df[m]
    return sub.iloc[0] if len(sub) else None


def section_header(d, info):
    d.rule()
    d.add(f" ProjectEEG {VERSION} - development study (docs/DEVELOPMENT_PLAN.md), code release {CODE_RELEASE}")
    d.rule()
    d.add(f" Governance          : {V431_GOVERNANCE}")
    prov = info["prov"]
    d.add(f" Run mode            : {info['mode']}")
    d.add(f" Code release        : {prov.get('code_release', '?')}")
    d.add(f" Report written      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    d.add(f" Run started         : {prov.get('started', '?')}")
    for lab, (have, exp) in (("Development plan    ", info["plan"]), ("V43 settings        ", info["settings"])):
        d.add(f" {lab}: hash {have} (frozen {exp}: {'match' if have == exp else 'DIFFERENT'})")
    ok, rows = info["frozen"]
    d.add(" Frozen v4.1 pipeline: " + "; ".join(f"{n} {b} ({'= frozen' if a == b else 'frozen ' + a})" for n, a, b in rows))
    d.add(f" Config hash         : {info['ctx'].config_hash} (all CONFIG keys) | code hash {prov.get('code_hash', '?')}")
    env = prov.get("environment", {})
    d.add(f" Environment         : python {env.get('python')} | numpy {env.get('numpy')} | scipy {env.get('scipy')} | "
          f"sklearn {env.get('sklearn')} | mne {env.get('mne')} | moabb {env.get('moabb')} | torch {env.get('torch')}")
    d.add(f" Worker processes    : {RUNTIME.get('workers', 1)} x {CONFIG.get('CPU_THREADS', 4)} threads (results do not depend on this)")
    d.add(f" Wall-clock (this run): {info['total_min']:.1f} min")
    if info.get("continued_on_difference"):
        d.add(" NOTE                : started with --continue-on-difference")
    if info["mode"].startswith("smoke"):
        d.add("")
        d.p("SMOKE TEST: 3 development datasets and 1 stress dataset with 8 subjects, 1 training epoch, 2 folds, 2 replicates, "
            "2,000 sign flips. These numbers only show that the code runs; they are not results and must not be interpreted. "
            "The reproduction check is expected to differ from v4.1 in a smoke test.")
    if info["ctx"].failures:
        d.add("")
        d.p(f"WARNING: {plural(len(info['ctx'].failures), 'part')} of the run failed:")
        for k, v in info["ctx"].failures.items():
            d.bullet(f"{k}: {v}")


def section_guide(d, pools):
    v = CONFIG["V43"]
    d.h1("What this run is")
    d.p("A development study on datasets this project has used before (pool a), with a stress stratum reported separately "
        "(pool b). Its estimates and p-values are development evidence, not confirmation: they choose, by the fixed rules of "
        "docs/DEVELOPMENT_PLAN.md section 5, the system and the single primary hypothesis of the confirmatory v4.4 study on "
        "unused datasets (pool c, untouched).")
    d.bullet(f"Pool a ({plural(len(pools['pool_a']), 'dataset')}, {len(v['replicates'])} cross-validation replicates): "
             f"{', '.join(pools['pool_a'])}.")
    d.bullet(f"Pool b ({plural(len(pools['pool_b']), 'dataset')}, replicate 1): {', '.join(pools['pool_b'])}.")
    d.bullet(f"CausalTTEA analysis set (pool a datasets whose stored trial order passed O1 and O2): "
             f"{', '.join(pools['cttea_set']) or 'none'}. Pool b, descriptive: {', '.join(pools['cttea_descriptive']) or 'none'}.")
    d.bullet("Estimate: mean of the dataset means of the replicate-averaged subject values, 95% CI conditional on the datasets; "
             f"two-sided sign-flip p ({v['stats']['n_flips']:,} flips); random effects DerSimonian-Laird with the modified HKSJ "
             "interval and a 95% prediction interval for a new, similar dataset. No multiplicity correction is claimed.")
    d.bullet("ZS = zero-shot (the 20 calibration trials are used without labels, for Euclidean alignment); FT = with their "
             "labels. CausalTTEA = each evaluation trial aligned with the running mean covariance of the calibration trials "
             "and the evaluation trials up to it (no labels, no later trials).")


def section_data(d, files, pools_t, order_t, forenzo_t, lat_t):
    d.h1("1. Data checks and audits (done before any evaluation)")
    d.h2("Files")
    if files is not None and len(files):
        n_sha = int((files["Status"] == "SHA-256 as in v4.2").sum()) if "Status" in files else 0
        n_former = int(files["Former_Heldout"].sum()) if "Former_Heldout" in files else 0
        d.claim(f"{plural(len(files), 'dataset')} found; {n_sha} of {n_former} former held-out checkpoints have the SHA-256 "
                "recorded in the v4.2 manifest.", n_sha, n_former)
        bad = files[~files["Status"].isin(["found", "SHA-256 as in v4.2", "same content, other file name"])]
        for _, r in bad.iterrows():
            d.bullet(f"{r['Dataset']}: {r['Status']}")
    d.h2("Forenzo2023 event audit (plan 2.3)")
    if forenzo_t is not None and len(forenzo_t):
        r0 = forenzo_t.iloc[0]
        d.claim(f"Source: {r0['Source']}; first session {r0['Session']}; F1 (one target code 1 or 2 per event, every run) "
                f"{'holds' if bool(r0['F1']) else 'FAILS'}; F2: {_pct(r0['F2_Fraction'])} of the events have no other event "
                f"within 4.0 s ({'holds' if bool(r0['F2']) else 'FAILS'}) -> pool {'a' if bool(r0['Passed']) else 'b'}.",
                _pct(r0["F2_Fraction"]))
        d.table(forenzo_t, [("Run file", "Run_File", 34, "s"), ("Events", "Events", 6, ".0f"), ("Targets", "Targets", 7, ".0f"),
                            ("Codes", "Target_Codes", 6, "s"), ("Med. gap s", "Median_Gap_s", 10, ".2f"),
                            ("Min gap s", "Min_Gap_s", 9, ".2f"), ("Med. dur. s", "Median_Duration_s", 11, ".2f"),
                            ("dur>=4s", "Share_Duration_GE_4s", 7, ".2f")])
    else:
        d.p("Not run (Forenzo2023 is not part of this run).")
    d.h2("Trial order (plan 2.4)")
    d.table(order_t, [("Dataset", "Dataset", 14, "s"), ("Subjects", "Subjects", 8, ".0f"),
                      ("Median runs z", "Median_Runs_z", 13, ".2f"), ("Min z", "Min_Runs_z", 7, ".2f"),
                      ("O1 loader", "O1_Loader_Keeps_Order", 9, "s"), ("O2 interleaved", "O2_Classes_Interleaved", 14, "s"),
                      ("Usable", "Order_Usable", 6, "s")])
    d.h2("Pools")
    d.table(pools_t, [("Dataset", "Dataset", 14, "s"), ("Pool", "Pool", 4, "s"), ("CausalTTEA set", "CausalTTEA_Set", 14, "s")])
    d.h2("Label direction check (calibration lateralisation, replicate 1)")
    if lat_t is not None and len(lat_t):
        d.p("Mu lateralisation of the calibration trials: positive = the expected contralateral desynchronisation. A negative "
            "dataset mean suggests swapped left/right labels. Accuracy measures do not depend on the label direction.")
        d.table(lat_t, [("Pool", "Pool", 4, "s"), ("Dataset", "Dataset", 14, "s"), ("N", "N", 4, ".0f"),
                        ("Mu mean dB", "Mu_Lat_dB_Mean", 10, "+.2f"), ("Mu median", "Mu_Lat_dB_Median", 9, "+.2f"),
                        ("Share > 0", "Mu_Lat_Share_Positive", 9, ".2f"), ("Beta mean dB", "Beta_Lat_dB_Mean", 12, "+.2f")])
        fz = _row(lat_t, Dataset="Forenzo2023")
        if fz is not None:
            d.claim(f"Forenzo2023: mean mu lateralisation {_f(fz['Mu_Lat_dB_Mean'])} dB. MOABB 1.7.2 maps target 1 to "
                    "left_hand while the dataset description gives 1 = right; a negative mean agrees with swapped labels.",
                    _f(fz["Mu_Lat_dB_Mean"]))


def section_verification(d, v_df, rep_df):
    d.h1("2. Verification and reproduction of the v4.1 pipeline")
    if v_df is not None and len(v_df):
        r = v_df.iloc[0]
        d.claim(f"Stage V (BNCI2014_001, v4.1 Stage B recomputed with the weight cache off): {r.get('Status')} "
                f"(largest difference {r.get('Max_Abs_Diff')}).", r.get("Status"))
    if rep_df is not None and len(rep_df):
        comp = rep_df[rep_df["Source"] != "none"]
        n_ok = int(comp["Status"].isin(["identical", "equal within 1e-9"]).sum())
        d.claim(f"Rows of the five v4.1 models compared with v4.1 / v4.2: {n_ok} of {len(comp)} dataset-replicate blocks "
                "identical.", n_ok, len(comp))
        d.table(rep_df, [("Dataset", "Dataset", 14, "s"), ("Rep", "Replicate", 3, ".0f"), ("Source", "Source", 12, "s"),
                         ("Rows ref", "Rows_Reference", 8, ".0f"), ("Rows v4.3", "Rows_v43", 9, ".0f"),
                         ("Max diff", "Max_Abs_Diff", 9, ".2e"), ("Status", "Status", 28, "s")])


def _contrast_table(d, df):
    w = int(min(52, max(24, df["Model"].astype(str).str.len().max())))
    d.table(df, [("Model", "Model", w, "s"), ("K", "K", 2, ".0f"), ("N", "N", 4, ".0f"), ("Est. pp", "Estimate_pp", 7, "+.2f"),
                 ("95% CI", lambda r: ci(r["CI_Lo"], r["CI_Hi"]) if pd.notna(r.get("CI_Lo")) else "-", 16, "s"),
                 ("p 2-sided", "p_two_sided", 9, ".4f"), ("RE pp", "RE_pp", 6, "+.2f"),
                 ("HKSJ CI", lambda r: ci(r["RE_HKSJ_CI_Lo"], r["RE_HKSJ_CI_Hi"]) if pd.notna(r.get("RE_HKSJ_CI_Lo")) else "-", 16, "s"),
                 ("PI", lambda r: ci(r["RE_PI_Lo"], r["RE_PI_Hi"]) if pd.notna(r.get("RE_PI_Lo")) else "-", 16, "s"),
                 ("gain>2", "Share_Gain_GT_2pp", 6, ".2f"), ("loss>2", "Share_Loss_GT_2pp", 6, ".2f")])


def section_s(d, con, absol, pool, title):
    d.h1(title)
    a = absol[(absol["Pool"] == pool) & absol["Quantity"].isin(["ZS accuracy (%)", "FT accuracy (%)"])] if len(absol) else absol
    if len(a):
        wide = a.pivot_table(index="Model", columns="Quantity", values="Mean_of_Dataset_Means", sort=False).reset_index()
        d.h2("Absolute balanced accuracy (mean of dataset means, %)")
        d.table(wide, [("Model", "Model", 34, "s"), ("ZS %", "ZS accuracy (%)", 7, ".2f"), ("FT %", "FT accuracy (%)", 7, ".2f")])
    c = con[con["Pool"] == pool] if len(con) else con
    for code, lab in (("S1", "S1 - value of the 20 calibration labels: FT - ZS (pp)"),
                      ("S2", "S2 - master ensemble FT minus each model's FT (pp)"),
                      ("S3", "S3 - simplified minus full EEGNet-DANN (replicate 1; non-inferiority margin -0.5 pp)"),
                      ("S4", "S4 - safety gate: gated FT - FT (pp) and loss shares"),
                      ("S5", "S5 - calibration budget: FT - ZS (pp) on the same evaluation trials")):
        sub = c[c["Contrast"] == code] if len(c) else c
        if len(sub) == 0:
            continue
        d.h2(lab)
        if code == "S3":
            sub = sub.assign(Model=sub["Quantity"])
        if code == "S5":
            sub = sub.assign(Model=sub["Model"] + " @" + sub["Budget"].astype(int).astype(str))
        _contrast_table(d, sub)
        if code == "S4":
            for _, r in sub.iterrows():
                d.claim(f"{r['Model']}: subjects losing more than 2 pp {_pct(r['Loss_Share_Without_Gate'])} without and "
                        f"{_pct(r['Loss_Share_With_Gate'])} with the gate.", _pct(r["Loss_Share_Without_Gate"]))


def section_c(d, con, absol, pool, title):
    c = con[(con["Pool"] == pool) & con["Contrast"].isin(["C1", "C2", "C3", "C4", "C5"])] if len(con) else con
    if len(c) == 0:
        return
    d.h1(title)
    a = absol[(absol["Pool"] == pool) & absol["Quantity"].astype(str).str.startswith("protocol C")] if len(absol) else absol
    if len(a):
        wide = a.pivot_table(index="Model", columns="Quantity", values="Mean_of_Dataset_Means", sort=False).reset_index()
        cols = [("Model", "Model", 24, "s")]
        for arm in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA"):
            q = f"protocol C {arm} accuracy (%)"
            if q in wide.columns:
                cols.append((arm.replace("_", " "), q, 11, ".2f"))
        d.h2("Absolute balanced accuracy on the evaluation trials after the calibration block (%)")
        d.table(wide, cols)
    for code in ("C1", "C2", "C3", "C4", "C5"):
        sub = c[c["Contrast"] == code]
        if len(sub):
            d.h2(f"{code} - {sub.iloc[0]['Quantity']}")
            _contrast_table(d, sub)


def section_v430(d, cmp):
    """v4.3.1: every row of the v4.3.0 run (reference/v4.3.0) against this run."""
    d.h2("v4.3.1: comparison with the v4.3.0 run as it was made (reference/v4.3.0)")
    if cmp is None or len(cmp) == 0:
        d.p("Not compared.")
        return
    if cmp["Status"].astype(str).str.startswith("not compared").all():
        d.p(f"Not compared ({cmp['Status'].iloc[0][len('not compared ('):-1]}).")
        return
    c = cmp[~cmp["Status"].astype(str).str.startswith("not compared")]
    st = c["Status"].astype(str)
    n_blocks = len(c)
    n_same = int((st == "identical").sum())
    n_new = int(st.str.startswith("identical, plus").sum())
    n_diff = int((st == "DIFFERENT").sum())
    n_miss = int((st == "ROWS MISSING in v4.3.1").sum())
    d.claim(f"Blocks (table x dataset x replicate x model) compared: {n_blocks}; identical: {n_same}; identical with new "
            f"rows: {n_new}; different: {n_diff}; with v4.3.0 rows missing: {n_miss}.", n_blocks, n_same, n_new, n_diff, n_miss)
    new = c[c["New_Rows_v431"] > 0]
    outside = new[~((new["Dataset"] == "Dreyer2023") & new["Replicate"].isin([2, 3]))]
    d.claim(f"New rows (in v4.3.1 only): {int(new['New_Rows_v431'].sum())}, of which {int(outside['New_Rows_v431'].sum())} "
            "lie outside Dreyer2023 replicates 2-3 (expected: 0; v4.3.0 lost 5 Dreyer2023 folds there to the probability "
            "error).", int(new["New_Rows_v431"].sum()), int(outside["New_Rows_v431"].sum()))
    if n_diff == 0 and n_miss == 0:
        d.p("Every row that v4.3.0 computed is identical in v4.3.1, so the probability clip changed nothing except the folds "
            "that failed in v4.3.0. Contrasts and decisions can still differ, because they now include those folds.")
    else:
        d.p("Some v4.3.0 rows are different or missing in v4.3.1 (table below). This was not expected; the cause must be "
            "found before the decisions are used.")
    show = c[(c["New_Rows_v431"] > 0) | (c["Missing_Rows_v431"] > 0) | (c["Status"] == "DIFFERENT")]
    if len(show):
        d.table(show, [("Table", "Table", 24, "s"), ("Dataset", "Dataset", 12, "s"), ("Rep", "Replicate", 3, ".0f"),
                       ("Model", "Model", 26, "s"), ("v4.3.0", "Rows_v430", 6, ".0f"), ("v4.3.1", "Rows_v431", 6, ".0f"),
                       ("Max diff", "Max_Abs_Diff", 9, ".2e"), ("Status", "Status", 34, "s")])


def section_decisions(d, dec, dec_old=None):
    d.h1("3. Decisions for v4.4 (docs/DEVELOPMENT_PLAN.md section 5, applied mechanically)")
    if dec is None or len(dec) == 0:
        d.p("Not computed.")
        return
    d.p(V431_GOVERNANCE)
    for _, r in dec.iterrows():
        d.claim(f"{r['Decision']} ({r['Question']}): {r['Outcome']}. {r['Criterion_Values']}.", r["Outcome"])
    if dec_old is not None and len(dec_old):
        old = dec_old.set_index("Decision")
        side = dec[["Decision", "Question", "Outcome"]].copy()
        side["Outcome_v430"] = [old["Outcome"].get(k, "-") if "Outcome" in old.columns else "-" for k in side["Decision"]]
        side["Same"] = np.where(side["Outcome"] == side["Outcome_v430"], "same", "CHANGED")
        d.h2("D1-D4 side by side: v4.3.0 as run (5 Dreyer2023 folds missing) and v4.3.1 (governs)")
        for _, r in side.iterrows():
            d.claim(f"{r['Decision']}: v4.3.0 as run: {r['Outcome_v430']} | v4.3.1 (governs): {r['Outcome']} [{r['Same']}]",
                    r["Outcome_v430"], r["Outcome"])
        n_changed = int((side["Same"] == "CHANGED").sum())
        d.claim(f"Decisions that changed between v4.3.0 and v4.3.1: {n_changed} of {len(side)}.", n_changed, len(side))
    d.p("These decisions use pool a only. The v4.4 plan computes its power from the development estimate shrunk towards 0, "
        "because v4.2 showed that development estimates overstate held-out effects.")


def section_master(d, mw):
    if mw is None or len(mw) == 0:
        return
    d.h1("8. Master ensemble weights (per fold)")
    a = mw[mw["Pool"] == "a"]
    if len(a):
        lam = a["Lambda"].value_counts().sort_index()
        d.claim("Lambda chosen in pool a folds: " + ", ".join(f"{k:g}: {int(v)}" for k, v in lam.items()) + ".",
                *[int(v) for v in lam.values])
        n_fb = int(a["Fallback_Equal_Weights"].sum())
        if n_fb:
            d.bullet(f"{plural(n_fb, 'fold')} had fewer than 3 inner-validation subjects with all three experts and used equal "
                     "weights with lambda 0.")
    d.table(mw, [("Dataset", "Dataset", 14, "s"), ("Rep", "Replicate", 3, ".0f"), ("Fold", "Fold", 4, ".0f"),
                 ("ZS F/T/D", lambda r: f"{r['W_ZS_FBCSP']:.1f}/{r['W_ZS_TS-LDA']:.1f}/{r['W_ZS_EEGNet-DANN']:.1f}", 11, "s"),
                 ("FT F/T/D", lambda r: f"{r['W_FT_Population_FBCSP']:.1f}/{r['W_FT_Population_TS-LDA']:.1f}/"
                                        f"{r['W_FT_Population_EEGNet-DANN']:.1f}", 11, "s"),
                 ("lambda", "Lambda", 6, ".2f"), ("inner", "N_Inner_Subjects", 5, ".0f")])


def section_backbone(d, bb):
    if bb is None or len(bb) == 0:
        return
    d.h2("EEGNet-DANN simplified: training time and size (descriptive)")
    tf, ts = bb["Train_Seconds_Full"].median(), bb["Train_Seconds_Simplified"].median()
    pf, ps = bb["Params_Full"].median(), bb["Params_Simplified"].median()
    if not (np.isfinite(tf) and np.isfinite(ts)):
        d.p("Training times were not recorded (stand-in network).")
        return
    d.claim(f"Median outer training time per fold: full {tf:.0f} s, simplified {ts:.0f} s (a time read from the weight cache "
            f"is the time of the original training); parameters: full {pf:.0f}, simplified {ps:.0f}.", f"{tf:.0f}", f"{ts:.0f}")


def section_timing(d, timer_rows, cache_stats):
    d.h1("9. Run time")
    d.table(pd.DataFrame(timer_rows), [("Stage", "Stage", 8, "s"), ("What", "Label", 60, "s"), ("min", "Minutes", 7, ".1f"),
                                       ("Status", "Status", 20, "s")])
    if cache_stats:
        d.bullet(f"EEGNet trainings: {cache_stats.get('trained', 0)} computed, {cache_stats.get('hits', 0)} identical ones reused "
                 "from the weight cache.")


def write_dev_report(info, timer_rows, figs, cache_stats):
    d = Doc()
    pools = info["pools"]
    section_header(d, info)
    section_guide(d, pools)
    section_data(d, tbl("H_files"), tbl("H_pools"), tbl("H_order_audit"), tbl("H_forenzo_audit"), tbl("H_lateralisation"))
    section_verification(d, tbl("V_verification"), tbl("H_reproduction_check"))
    section_v430(d, tbl("H_v430_comparison"))
    con, absol = tbl("H_contrasts"), tbl("H_absolute_accuracy")
    import dev_stages
    section_decisions(d, tbl("H_decisions"), None if info["mode"].startswith("v4.3 smoke") else dev_stages.v430_decisions())
    section_s(d, con, absol, "a", "4. Results, pool a - protocol S (the v4.1 split)")
    section_backbone(d, tbl("H_backbone_folds"))
    section_c(d, con, absol, "a", "5. Results, pool a - protocol C (strict causal split, CausalTTEA analysis set)")
    section_s(d, con, absol, "b", "6. Stress stratum (pool b, replicate 1) - protocol S")
    section_c(d, con, absol, "b", "7. Stress stratum (pool b) - protocol C, descriptive")
    section_master(d, tbl("H_master_weights"))
    section_timing(d, timer_rows, cache_stats)
    if figs:
        d.h1("Figures")
        for f in figs:
            d.bullet(os.path.relpath(f, PATHS["results"]))
    os.makedirs(PATHS["reports"], exist_ok=True)
    path = os.path.join(PATHS["reports"], f"ProjectEEG_v{VERSION}_development_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(d.lines) + "\n")
    return path
