"""
ProjectEEG v4.4 - report of the confirmatory study on pool c (results/reports/ProjectEEG_v4.4_confirmatory_report.txt)
and its figures.

Same rules as the earlier reports: every number is formatted from a table cell; sentences that quote numbers are
checked with an assert (Doc.claim); the test decisions are taken from V44_confirmatory_tests.csv, which applies
docs/CONFIRMATORY_PLAN_V44.md section 5 mechanically, so the wording cannot contradict the tables.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from config import CONFIG, PATHS, RUNTIME, VERSION
from release import CODE_RELEASE
from report import Doc, ci, plural, tbl


def _f(x, nd=2):
    return f"{x:+.{nd}f}"


def _pct(x, nd=1):
    return f"{100.0 * float(x):.{nd}f}%"


def section_header(d, info):
    d.rule()
    d.add(f" ProjectEEG {VERSION} - confirmatory study on pool c (docs/CONFIRMATORY_PLAN_V44.md), code release {CODE_RELEASE}")
    d.rule()
    prov = info["prov"]
    d.add(f" Run mode            : {info['mode']}")
    d.add(f" Report written      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    d.add(f" Run started         : {prov.get('started', '?')}")
    ok, rows = info["frozen"]
    d.add(" Frozen code, settings and plans (plan section 2):")
    for n, a, b in rows:
        d.add(f"   {n:<46} {b:<14} {'= frozen' if a == b else 'DIFFERENT (frozen ' + a + ')'}")
    man = info.get("manifest") or {}
    env = man.get("environment", {})
    mb = env.get("moabb", {}) if isinstance(env.get("moabb"), dict) else {}
    d.add(f" Manifest            : hash {man.get('manifest_hash')} | data environment: MOABB {mb.get('version')} commit "
          f"{str(mb.get('commit'))[:12]} | MNE {env.get('mne')} | python {env.get('python')}")
    lock = info.get("lock") or {}
    corr = info.get("correction")
    if corr:
        lk0 = lock.get("locked_lock") or {}
        d.add(f" Lock (locked v4.4.0): written {lk0.get('started', '-')} (manifest {lk0.get('manifest_hash', '-')}, plan "
              f"{lk0.get('plan_hash', '-')})")
        d.add(f" Lock (corrected)    : written {lock.get('started', '-')} (manifest {lock.get('manifest_hash', '-')}, plan "
              f"{lock.get('plan_hash', '-')})")
        for c in corr["corrections"]:
            d.add(f" DEVIATION           : {c['dataset']} rebuilt in code release {c.get('release')} (plan section 10) - "
                  f"{c.get('reason')}")
    else:
        d.add(f" Lock                : written {lock.get('started', '-')} (manifest {lock.get('manifest_hash', '-')}, plan "
              f"{lock.get('plan_hash', '-')})")
    aenv = prov.get("environment", {})
    d.add(f" Analysis environment: python {aenv.get('python')} | numpy {aenv.get('numpy')} | sklearn {aenv.get('sklearn')} | "
          f"mne {aenv.get('mne')} | torch {aenv.get('torch')}")
    d.add(f" Worker processes    : {RUNTIME.get('workers', 1)} x {CONFIG.get('CPU_THREADS', 4)} threads (results do not depend on this)")
    d.add(f" Wall-clock (this run): {info['total_min']:.1f} min")
    if info.get("continued_on_difference"):
        d.add(" NOTE                : started with --continue-on-difference")
    if info["mode"].startswith("v4.4 smoke"):
        d.add("")
        d.p("SMOKE TEST: stand-in pool c data, few subjects, 1 training epoch, 2 folds, 2 replicates, 2,000 sign flips. These "
            "numbers only show that the code runs; they are not results and must not be interpreted.")
    if info["ctx"].failures:
        d.add("")
        d.p(f"WARNING: {plural(len(info['ctx'].failures), 'part')} of the run failed:")
        for k, v in info["ctx"].failures.items():
            d.bullet(f"{k}: {v}")


def section_summary(d, tests, pools):
    d.h1("1. Result of the confirmatory tests (plan section 5)")
    if tests is None or len(tests) == 0:
        d.p("Not computed.")
        return
    t = CONFIG["V44"]["tests"]
    for _, r in tests.iterrows():
        est = r.get("Estimate_pp")
        if pd.notna(est):
            txt = (f"{r['Hypothesis']} ({r['Model']}, {r['Contrast']}): estimate {_f(est)} pp, 95% CI "
                   f"{ci(r['CI95_Lo'], r['CI95_Hi'])}, K = {int(r['K_Datasets'])} datasets, N = {int(r['N_Subjects'])} subjects")
            vals = [_f(est), ci(r["CI95_Lo"], r["CI95_Hi"]), int(r["K_Datasets"]), int(r["N_Subjects"])]
            if pd.notna(r.get("p_one_sided")):
                txt += f"; one-sided sign-flip p = {r['p_one_sided']:.5f} (alpha {r['Alpha_one_sided']:g})"
                vals.append(f"{r['p_one_sided']:.5f}")
            txt += f" -> {r['Decision']}. Reading against {t['sesoi_pp']:g} pp: {r['SESOI_Reading']}."
            vals.append(r["Decision"])
            d.claim(txt, *vals)
        else:
            d.claim(f"{r['Hypothesis']} ({r['Model']}): {r['Decision']}.", r["Decision"])
    d.p("Inference is conditional on the pool c datasets: a rejection means a gain on average for the subjects of these "
        "datasets, not for every dataset. H2 is tested only if H1 is rejected (fixed sequence, each at one-sided alpha "
        f"{t['alpha_one_sided']:g}).")
    d.h2("Dataset means of the test outcomes")
    d.table(tbl("V44_test_datasets"), [("H", "Hypothesis", 2, "s"), ("Dataset", "Dataset", 14, "s"), ("N", "N", 4, ".0f"),
                                       ("Mean pp", "Mean_pp", 8, "+.2f"), ("SD pp", "SD_pp", 6, ".2f"),
                                       ("gain>2", "Share_Gain_GT_2pp", 6, ".2f"), ("loss>2", "Share_Loss_GT_2pp", 6, ".2f")])


def section_correction(d, cmp_df, ds_df):
    """4.4.2: the locked v4.4.0 tests next to the corrected ones (declared deviation, plan section 10)."""
    d.h2("Locked v4.4.0 analysis next to the corrected analysis (declared deviation, plan section 10)")
    if cmp_df is None or len(cmp_df) == 0:
        d.p("Not computed.")
        return
    d.p("The locked analysis is the one the lock fixed; it is reported unchanged (reference/v4.4.0). The corrected "
        "analysis differs only in the declared dataset(s) below; every other dataset is the locked build (checked "
        "against reference/v4.4.0/v44_manifest.json before the evaluation).")
    if ds_df is not None and len(ds_df):
        ds_df = ds_df.copy()
        ds_df["Subjects_Excluded"] = ds_df["Subjects_Excluded"].astype(object).where(
            ds_df["Subjects_Excluded"].notna() & (ds_df["Subjects_Excluded"].astype(str) != ""), "-")
        d.table(_dash(ds_df), [("Dataset", "Dataset", 10, "s"), ("Build", "Build", 18, "s"), ("Status", "Status", 9, "s"),
                               ("Subj", "Subjects", 4, ".0f"), ("Trials", "Trials", 6, ".0f"),
                               ("H2 set", lambda r: str(r["In_H2_Set"]), 6, "s"),
                               ("Excluded subjects", "Subjects_Excluded", 24, "s")])
    d.add("")
    d.table(_dash(cmp_df), [("Analysis", "Analysis", 20, "s"), ("H", "Hypothesis", 2, "s"), ("K", "K_Datasets", 2, ".0f"),
                            ("N", "N_Subjects", 4, ".0f"), ("Est. pp", "Estimate_pp", 7, "+.2f"),
                            ("95% CI", lambda r: ci(r["CI95_Lo"], r["CI95_Hi"]) if pd.notna(r["CI95_Lo"]) else "-", 16, "s"),
                            ("p one-sided", lambda r: f"{r['p_one_sided']:.5f}" if pd.notna(r["p_one_sided"]) else "-", 11, "s"),
                            ("Decision", "Decision", 34, "s")])
    lk = cmp_df[cmp_df["Analysis"].str.endswith("(locked)")].set_index("Hypothesis")
    co = cmp_df[cmp_df["Analysis"].str.endswith("(corrected)")].set_index("Hypothesis")
    hs = [h for h in ("H1", "H2") if h in lk.index and h in co.index]
    differ = [h for h in hs if str(lk.loc[h, "Decision"]) != str(co.loc[h, "Decision"])]
    if not differ:
        d.claim("The decisions of the locked and the corrected analysis agree: "
                + "; ".join(f"{h} {co.loc[h, 'Decision']}" for h in hs) + ".", *[str(co.loc[h, "Decision"]) for h in hs])
    else:
        for h in differ:
            d.claim(f"{h}: {lk.loc[h, 'Decision']} in the locked analysis, {co.loc[h, 'Decision']} in the corrected one.",
                    str(lk.loc[h, "Decision"]), str(co.loc[h, "Decision"]))
        d.p("The decisions differ, so the conclusion is not robust to the correction; both analyses are reported.")


def _dash(df):
    """Empty text cells shown as '-' (a CSV round trip turns them into NaN)."""
    if df is None or len(df) == 0:
        return df
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object or df[c].dtype == bool:
            df[c] = df[c].astype(object).where(df[c].notna(), "-")
    return df


def section_data(d, man, pools, env_t, pools_t, order_t):
    pools_t, env_t = _dash(pools_t), _dash(env_t)
    d.h1("2. Data (plan section 3)")
    d.h2("Data-environment check (plan 3.2)")
    st_ = (man or {}).get("env_check", {}).get("status", "-")
    d.claim(f"Status: {st_}.", st_)
    if env_t is not None and len(env_t):
        d.table(env_t, [("Dataset", "Dataset", 12, "s"), ("S", "Subject", 2, ".0f"), ("Trials", "Trials_New", 6, ".0f"),
                        ("Max diff uV", "Max_Abs_Diff_uV", 11, ".3g"), ("/ SD", "Max_Abs_Diff_over_SD", 8, ".2e"),
                        ("Status", "Status", 24, "s")])
    d.h2("Candidates (manifest)")
    if pools_t is not None and len(pools_t):
        inc = pools_t[(pools_t["Status"] == "included")]
        n_p = int((inc["Stratum"] == "primary").sum())
        n_s = int((inc["Stratum"] == "stress").sum())
        d.claim(f"{plural(len(pools_t), 'candidate')}: {n_p} included in the primary pool, {n_s} in the stress stratum, "
                f"{int((pools_t['Status'] == 'excluded').sum())} excluded.", n_p, n_s)
        d.table(pools_t, [("Dataset", "Dataset", 20, "s"), ("Status", "Status", 9, "s"), ("Stratum", "Stratum", 7, "s"),
                          ("Subj", "Subjects", 4, ".0f"), ("Grid", "Grid_Channels", 4, ".0f"),
                          ("Reason", lambda r: r["Stratum_Reason"] if r["Status"] == "included" else r["Reason"], 64, "s")])
        aud = pools_t[pd.to_numeric(pools_t["Class_Events_Probe"], errors="coerce").notna()] \
            if "Class_Events_Probe" in pools_t else pools_t.iloc[0:0]
        if len(aud):
            d.h2("Event audit and trial-duration rule (probe subject, session 1)")
            d.table(aud, [("Dataset", "Dataset", 14, "s"), ("Events", "Class_Events_Probe", 6, ".0f"),
                          ("Range", "Count_Range", 8, "s"), ("Count ok", lambda r: str(r["Count_OK"]), 8, "s"),
                          ("F1", lambda r: str(r["F1"]), 5, "s"), ("Duration", "Duration_Note", 72, "s")])
    d.h2("Trial order and the H2 set (plan 3.6)")
    if order_t is not None and len(order_t):
        d.table(order_t, [("Dataset", "Dataset", 14, "s"), ("Subj", "Subjects", 4, ".0f"), ("median z", "Median_Runs_z", 8, "+.2f"),
                          ("min z", "Min_Runs_z", 7, "+.2f"), ("O1", lambda r: str(r["O1_Loader_Keeps_Order"]), 5, "s"),
                          ("O2", lambda r: str(r["O2_Classes_Interleaved"]), 5, "s")])
    d.bullet(f"Primary pool: {', '.join(pools['primary']) or 'none'}.")
    d.bullet(f"H2 set: {', '.join(pools['h2_set']) or 'none'}.")
    d.bullet(f"Stress stratum: {', '.join(pools['stress']) or 'none'} (protocol C: {', '.join(pools['stress_c']) or 'none'}).")


def section_verification(d, v_df):
    d.h1("3. Verification of the v4.1 pipeline on this machine (Stage V)")
    if v_df is not None and len(v_df):
        r = v_df.iloc[0]
        d.claim(f"Stage V (BNCI2014_001, v4.1 Stage B recomputed with the weight cache off): {r.get('Status')} "
                f"(largest difference {r.get('Max_Abs_Diff')}).", r.get("Status"))
    else:
        d.p("Not run.")


def _contrast_table(d, df):
    w = int(min(52, max(24, df["Model"].astype(str).str.len().max())))
    d.table(df, [("Model", "Model", w, "s"), ("K", "K", 2, ".0f"), ("N", "N", 4, ".0f"), ("Est. pp", "Estimate_pp", 7, "+.2f"),
                 ("95% CI", lambda r: ci(r["CI_Lo"], r["CI_Hi"]) if pd.notna(r.get("CI_Lo")) else "-", 16, "s"),
                 ("RE pp", "RE_pp", 6, "+.2f"),
                 ("HKSJ CI", lambda r: ci(r["RE_HKSJ_CI_Lo"], r["RE_HKSJ_CI_Hi"]) if pd.notna(r.get("RE_HKSJ_CI_Lo")) else "-", 16, "s"),
                 ("I2 %", "RE_I2_pct", 5, ".0f"),
                 ("PI", lambda r: ci(r["RE_PI_Lo"], r["RE_PI_Hi"]) if pd.notna(r.get("RE_PI_Lo")) else "-", 16, "s"),
                 ("gain>2", "Share_Gain_GT_2pp", 6, ".2f"), ("loss>2", "Share_Loss_GT_2pp", 6, ".2f")])


def section_sensitivity(d, sens):
    d.h1("4. Sensitivity analyses of the test estimates (plan 6.5; estimates only)")
    if sens is None or len(sens) == 0:
        d.p("Not computed.")
        return
    d.table(sens, [("H", "Hypothesis", 2, "s"), ("Analysis", "Analysis", 44, "s"), ("K", "K", 2, ".0f"), ("N", "N", 4, ".0f"),
                   ("Est. pp", "Estimate_pp", 7, "+.2f"),
                   ("95% CI", lambda r: ci(r["CI95_Lo"], r["CI95_Hi"]) if pd.notna(r.get("CI95_Lo")) else "-", 16, "s")])


def section_descriptive(d, con, absol, pool, title):
    c = con[con["Pool"] == pool] if con is not None and len(con) else pd.DataFrame()
    if len(c) == 0:
        return
    d.h1(title)
    a = absol[(absol["Pool"] == pool)] if absol is not None and len(absol) else pd.DataFrame()
    if len(a):
        s_abs = a[a["Quantity"].isin(["ZS accuracy (%)", "FT accuracy (%)"])]
        if len(s_abs):
            wide = s_abs.pivot_table(index="Model", columns="Quantity", values="Mean_of_Dataset_Means", sort=False).reset_index()
            d.h2("Absolute balanced accuracy, protocol S (mean of dataset means, %)")
            d.table(wide, [("Model", "Model", 34, "s"), ("ZS %", "ZS accuracy (%)", 7, ".2f"), ("FT %", "FT accuracy (%)", 7, ".2f")])
        c_abs = a[a["Quantity"].astype(str).str.startswith("protocol C")]
        if len(c_abs):
            wide = c_abs.pivot_table(index="Model", columns="Quantity", values="Mean_of_Dataset_Means", sort=False).reset_index()
            cols = [("Model", "Model", 24, "s")]
            for arm in ("ZS_Static", "FT_Static", "ZS_CTTEA", "FT_CTTEA"):
                q = f"protocol C {arm} accuracy (%)"
                if q in wide.columns:
                    cols.append((arm.replace("_", " "), q, 11, ".2f"))
            d.h2("Absolute balanced accuracy, protocol C (evaluation trials after the calibration block, %)")
            d.table(wide, cols)
    for code, lab in (("S1", "S1 - value of the 20 calibration labels: FT - ZS (pp)"),
                      ("S2", "S2 - master ensemble FT minus each model's FT (pp)"),
                      ("S4", "S4 - safety gate: gated FT - FT (pp) and the shares of subjects losing more than 2 pp")):
        sub = c[c["Contrast"] == code]
        if len(sub) == 0:
            continue
        d.h2(lab)
        _contrast_table(d, sub)
        if code == "S4":
            for _, r in sub.iterrows():
                d.claim(f"{r['Model']}: subjects losing more than 2 pp {_pct(r['Loss_Share_Without_Gate'])} without and "
                        f"{_pct(r['Loss_Share_With_Gate'])} with the gate.", _pct(r["Loss_Share_Without_Gate"]))
    for code in ("C1", "C2", "C3", "C4", "C5"):
        sub = c[c["Contrast"] == code]
        if len(sub):
            d.h2(f"{code} - {sub.iloc[0]['Quantity']}")
            _contrast_table(d, sub)


def section_development(d, comp):
    d.h1("7. Pool c next to the development estimates (v4.3.1 pool a; plan 6.7)")
    if comp is None or len(comp) == 0:
        d.p("Not computed.")
        return
    sub = comp[comp["Contrast"].isin(["S1", "C2"])]
    d.table(sub, [("Contrast", "Contrast", 3, "s"), ("Model", "Model", 26, "s"), ("Dev pp", "Estimate_pp_Dev", 7, "+.2f"),
                  ("Pool c pp", "Estimate_pp_PoolC", 9, "+.2f"), ("Ratio", "Ratio_PoolC_to_Dev", 6, ".2f"),
                  ("Pool c 95% CI", lambda r: ci(r["CI_Lo_PoolC"], r["CI_Hi_PoolC"]) if pd.notna(r.get("CI_Lo_PoolC")) else "-", 16, "s")])
    d.p("The ratio is descriptive; the plan's power section (docs/CONFIRMATORY_PLAN_V44.md, section 7) states the "
        "shrinkage it assumed.")


def section_lateralisation(d, lat):
    d.h1("8. Label-direction check (calibration lateralisation; reported only, plan 6.6)")
    if lat is None or len(lat) == 0:
        d.p("Not computed.")
        return
    d.table(lat, [("Pool", "Pool", 4, "s"), ("Dataset", "Dataset", 14, "s"), ("N", "N", 4, ".0f"),
                  ("mu dB mean", "Mu_Lat_dB_Mean", 10, "+.2f"), ("median", "Mu_Lat_dB_Median", 7, "+.2f"),
                  ("share > 0", "Mu_Lat_Share_Positive", 9, ".2f"), ("beta dB", "Beta_Lat_dB_Mean", 8, "+.2f")])
    neg = lat[lat["Mu_Lat_dB_Mean"] < 0] if "Mu_Lat_dB_Mean" in lat else lat.iloc[0:0]
    d.claim(f"Datasets with a negative mean mu lateralisation (labels possibly swapped; does not change any within-dataset "
            f"accuracy): {len(neg)}.", len(neg))


def section_timing(d, timer_rows, cache_stats):
    d.h1("9. Run time")
    d.table(pd.DataFrame(timer_rows), [("Stage", "Stage", 8, "s"), ("What", "Label", 60, "s"), ("min", "Minutes", 7, ".1f"),
                                       ("Status", "Status", 20, "s")])
    if cache_stats and "trained" in cache_stats:
        d.bullet(f"EEGNet trainings: {cache_stats.get('trained', 0)} computed, {cache_stats.get('hits', 0)} identical ones reused "
                 "from the weight cache.")
    ur = (cache_stats or {}).get("unit_rows")
    if ur is not None and len(ur):
        # 4.4.3: every unit says whether it was reloaded or computed, and why (logs/unit_timings.csv, column Reason)
        ur = ur.copy()
        ur["Reason"] = ur["Reason"].fillna("").astype(str) if "Reason" in ur.columns else ""
        n_rel = int((ur["Status"] == "reloaded").sum())
        n_comp = int(ur["Status"].astype(str).str.startswith("computed").sum())
        assert n_rel + n_comp == len(ur), (n_rel, n_comp, len(ur))
        d.bullet(f"Units: {n_rel} reloaded from earlier markers, {n_comp} computed in this run (logs/unit_timings.csv).")
        why = ur[ur["Status"].astype(str).str.startswith("computed")]["Reason"].replace("", "not recorded (release before 4.4.3)")
        for reason, n in why.value_counts().items():
            d.bullet(f"  computed because: {reason} - {int(n)} unit(s)")
        moved = ur[(ur["Status"] == "reloaded") & ur["Reason"].str.startswith("outputs found by file name")]
        if len(moved):
            d.bullet(f"  {len(moved)} reloaded unit(s) were found by file name: their markers were written in another "
                     "project folder.")


def write_report(info, timer_rows, figs, cache_stats):
    d = Doc()
    pools = info["pools"]
    section_header(d, info)
    tests = tbl("V44_confirmatory_tests")
    section_summary(d, tests, pools)
    if info.get("correction"):
        section_correction(d, tbl("V44_locked_vs_corrected"), tbl("V44_correction_datasets"))
    section_data(d, info.get("manifest"), pools, tbl("V44_env_check"), tbl("V44_pools"), tbl("V44_order_audit"))
    section_verification(d, tbl("V_verification"))
    section_sensitivity(d, tbl("V44_sensitivity"))
    con, absol = tbl("V44_contrasts"), tbl("V44_absolute_accuracy")
    section_descriptive(d, con, absol, "c", "5. Descriptive results, primary pool (plan 6.1-6.4)")
    section_descriptive(d, con, absol, "s", "6. Stress stratum (descriptive, 1 replicate; plan 6.8)")
    section_development(d, tbl("V44_development_comparison"))
    section_lateralisation(d, tbl("V44_lateralisation"))
    section_timing(d, timer_rows, cache_stats)
    if figs:
        d.h1("Figures")
        for f in figs:
            d.bullet(os.path.relpath(f, PATHS["results"]))
    os.makedirs(PATHS["reports"], exist_ok=True)
    path = os.path.join(PATHS["reports"], f"ProjectEEG_v{VERSION}_confirmatory_report.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(d.lines) + "\n")
    return path


# =============================================================================================
# Figures
# =============================================================================================
def make_figures():
    """FigP1: dataset means of the H1 and H2 outcomes with the overall estimate; FigP2: S1 of every system."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out = []
    os.makedirs(PATHS["figures"], exist_ok=True)
    per = tbl("V44_test_datasets")
    tests = tbl("V44_confirmatory_tests")
    if len(per) and len(tests):
        hs = [h for h in ("H1", "H2") if (per["Hypothesis"] == h).any()]
        fig, axes = plt.subplots(1, len(hs), figsize=(6.0 * len(hs), 0.45 * per["Dataset"].nunique() + 2.4), squeeze=False)
        for ax, h in zip(axes[0], hs):
            p = per[per["Hypothesis"] == h].reset_index(drop=True)
            y = np.arange(len(p))[::-1]
            se = p["SD_pp"].fillna(0.0) / np.sqrt(p["N"].clip(lower=1))
            ax.errorbar(p["Mean_pp"], y, xerr=1.96 * se, fmt="o", color="#2b6cb0", ecolor="#90cdf4", capsize=3)
            r = tests[tests["Hypothesis"] == h].iloc[0]
            if pd.notna(r["Estimate_pp"]):
                ax.axvline(r["Estimate_pp"], color="#c05621", lw=1.5, label=f"mean of dataset means {r['Estimate_pp']:+.2f} pp")
                ax.axvspan(r["CI95_Lo"], r["CI95_Hi"], color="#fbd38d", alpha=0.35)
            ax.axvline(0.0, color="0.4", lw=0.8)
            ax.set_yticks(y)
            ax.set_yticklabels([f"{a} (n={int(b)})" for a, b in zip(p["Dataset"], p["N"])])
            ax.set_xlabel("pp")
            ax.set_title(f"{h}: {r['Model']} - {r['Decision']}", fontsize=10)
            ax.legend(loc="lower right", fontsize=8)
        fig.tight_layout()
        f = os.path.join(PATHS["figures"], "FigP1_tests_by_dataset.png")
        fig.savefig(f, dpi=150)
        plt.close(fig)
        out.append(f)
    con = tbl("V44_contrasts")
    if len(con):
        s1 = con[(con["Pool"] == "c") & (con["Contrast"] == "S1")].reset_index(drop=True)
        if len(s1):
            fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(s1) + 1.8))
            y = np.arange(len(s1))[::-1]
            ax.errorbar(s1["Estimate_pp"], y, xerr=[s1["Estimate_pp"] - s1["CI_Lo"], s1["CI_Hi"] - s1["Estimate_pp"]],
                        fmt="s", color="#2f855a", ecolor="#9ae6b4", capsize=3)
            ax.axvline(0.0, color="0.4", lw=0.8)
            ax.set_yticks(y)
            ax.set_yticklabels(s1["Model"])
            ax.set_xlabel("FT - ZS (pp), mean of dataset means with 95% CI")
            ax.set_title("Pool c: value of the 20 calibration labels (S1)", fontsize=10)
            fig.tight_layout()
            f = os.path.join(PATHS["figures"], "FigP2_label_value_all_systems.png")
            fig.savefig(f, dpi=150)
            plt.close(fig)
            out.append(f)
    return out
