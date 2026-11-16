"""
ProjectEEG v4.5 - analysis of the cross-session study (docs/DEV_PLAN_V45.md, sections 5-7).

Development study: no test, no alpha. Every interval is an unadjusted 95% percentile bootstrap interval, subjects
resampled within their dataset (B = 10000, seed 4501); the main estimate weights subjects equally (pooled N), the
dataset-weighted estimate (mean of the K = 3 dataset means) and the per-dataset estimates are descriptive.
A subject's value is the mean over the replicates in which it is evaluated.
"""
import numpy as np
import pandas as pd
from scipy.stats import rankdata

from v45_settings import V45

ARMS_S2 = list(V45["arms"])
ARMS_S1 = list(V45["benchmark_arms"])
MODELS = list(V45["models"]) + [V45["ensemble"]]
PRIMARY = V45["primary_models"]
LEVEL = float(V45["level"])
LO_Q, HI_Q = 100 * (1 - LEVEL) / 2, 100 * (1 + LEVEL) / 2

# code, label, minuend, subtrahend (columns of the wide table: S<session>_<arm>), kind
CONTRASTS = [
    ("X1", "Online alignment, session 2 (ZS CausalTTEA - ZS static)", "S2_ZS_CTTEA", "S2_ZS_Static", "diff"),
    ("X1s1", "Online alignment, session 1 (ZS CausalTTEA - ZS static)", "S1_ZS_CTTEA", "S1_ZS_Static", "diff"),
    ("X2a", "Carry-over against nothing (Carry - ZS static)", "S2_Carry", "S2_ZS_Static", "diff"),
    ("X2b", "Carry-over + online alignment against nothing (Carry_CTTEA - ZS static)", "S2_Carry_CTTEA", "S2_ZS_Static", "diff"),
    ("X2c", "Carry-over on top of online alignment (Carry_CTTEA - ZS CausalTTEA)", "S2_Carry_CTTEA", "S2_ZS_CTTEA", "diff"),
    ("X3a", "Carry-over against 20 new labels (Carry - FT new)", "S2_Carry", "S2_FT_New", "ni"),
    ("X3b", "Carry-over + online alignment against 20 new labels (Carry_CTTEA - FT new)", "S2_Carry_CTTEA", "S2_FT_New", "ni"),
    ("X4a", "20 new labels on top of carry-over (Carry_FT_New - Carry)", "S2_Carry_FT_New", "S2_Carry", "diff"),
    ("X4b", "Carry-over on top of 20 new labels (Carry_FT_New - FT new)", "S2_Carry_FT_New", "S2_FT_New", "diff"),
    ("X5L", "Session loss, static (ZS static session 1 - session 2)", "S1_ZS_Static", "S2_ZS_Static", "diff"),
    ("X5Lo", "Session loss, online alignment (ZS CausalTTEA session 1 - session 2)", "S1_ZS_CTTEA", "S2_ZS_CTTEA", "diff"),
    ("X6a", "Value of 20 labels, session 1 (FT new - ZS static)", "S1_FT_New", "S1_ZS_Static", "diff"),
    ("X6b", "Value of 20 labels, session 2 (FT new - ZS static)", "S2_FT_New", "S2_ZS_Static", "diff"),
]
COMPOSITE = {"X6": ("Value of 20 labels, session 2 minus session 1", "X6b", "X6a")}      # difference of two contrasts


# =============================================================================================
# Wide table and subject-level values
# =============================================================================================
def wide_table(arms):
    """One row per (Dataset, Replicate, Subject, Model); columns S<session>_<arm> (BAcc, 0-1) and the same with Brier_."""
    if arms is None or len(arms) == 0:
        return pd.DataFrame()
    d = arms.copy()
    d["col"] = "S" + d["Session"].astype(int).astype(str) + "_" + d["Arm"].astype(str)
    w = d.pivot_table(index=["Dataset", "Replicate", "Subject", "Model"], columns="col", values="BAcc", aggfunc="first")
    w.columns.name = None
    return w.reset_index()


def contrast_values(wide):
    """Per (Dataset, Replicate, Subject, Model): every contrast in pp (NaN where an arm is missing)."""
    out = wide[["Dataset", "Replicate", "Subject", "Model"]].copy()
    for code, _, a, b, _ in CONTRASTS:
        out[code] = 100.0 * (wide[a] - wide[b]) if (a in wide.columns and b in wide.columns) else np.nan
    for code, (_, a, b) in COMPOSITE.items():
        out[code] = out[a] - out[b]
    return out


def subject_values(contr, extra=None):
    """Mean over replicates per (Dataset, Subject, Model); NaN-aware. extra: per-subject columns to average too."""
    cols = [c for c in contr.columns if c not in ("Dataset", "Replicate", "Subject", "Model")]
    g = contr.groupby(["Dataset", "Subject", "Model"], sort=False)[cols].mean().reset_index()
    return g


# =============================================================================================
# Bootstrap
# =============================================================================================
def _strata_draws(strata, B, seed):
    rng = np.random.RandomState(seed)
    labels = list(dict.fromkeys(strata.tolist()))
    idx = [np.flatnonzero(strata == lab) for lab in labels]
    return labels, idx, [ix[rng.randint(0, len(ix), size=(B, len(ix)))] for ix in idx]


def boot_mean(values, strata, weights="n", B=None, seed=None):
    """(estimate, lo, hi) of the weighted mean of per-subject values, subjects resampled within their stratum."""
    B = int(V45["n_boot"] if B is None else B)
    seed = int(V45["boot_seed"] if seed is None else seed)
    v = np.asarray(values, dtype=float)
    s = np.asarray(strata)
    keep = np.isfinite(v)
    v, s = v[keep], s[keep]
    if len(v) == 0:
        return np.nan, np.nan, np.nan
    labels, idx, draws = _strata_draws(s, B, seed)
    sizes = np.array([len(i) for i in idx], dtype=float)
    w = sizes / sizes.sum() if weights == "n" else np.full(len(idx), 1.0 / len(idx))
    point = float(sum(wi * v[i].mean() for wi, i in zip(w, idx)))
    boot = sum(wi * v[dr].mean(axis=1) for wi, dr in zip(w, draws))
    lo, hi = np.percentile(boot, [LO_Q, HI_Q])
    return point, float(lo), float(hi)


def boot_ratio(num, den, strata, B=None, seed=None):
    """Ratio of mean(num) to mean(den) (pooled N), its interval, and the share of resamples with a non-positive
    denominator (the ratio is then undefined and left out). The interval is reported only if >= 95% are defined."""
    B = int(V45["n_boot"] if B is None else B)
    seed = int(V45["boot_seed"] if seed is None else seed)
    n_, d_, s = np.asarray(num, float), np.asarray(den, float), np.asarray(strata)
    keep = np.isfinite(n_) & np.isfinite(d_)
    n_, d_, s = n_[keep], d_[keep], s[keep]
    if len(n_) == 0:
        return np.nan, np.nan, np.nan, np.nan
    labels, idx, draws = _strata_draws(s, B, seed)
    N = float(len(n_))
    bn = sum(len(i) / N * n_[dr].mean(axis=1) for i, dr in zip(idx, draws))
    bd = sum(len(i) / N * d_[dr].mean(axis=1) for i, dr in zip(idx, draws))
    ok = bd > 0
    share = float(1.0 - ok.mean())                 # release 4.5.4 (M2): counted also when the mean loss is not positive
    r = bn[ok] / bd[ok]
    point = float(n_.mean() / d_.mean()) if np.mean(d_) > 0 else np.nan
    if share > 0.05 or not np.isfinite(point):
        return point, np.nan, np.nan, share
    lo, hi = np.percentile(r, [LO_Q, HI_Q])
    return point, float(lo), float(hi), share


def _within_ranks(values, strata_idx):
    """Ranks within each stratum scaled to (0, 1): rank / (n + 1); strata_idx: list of index arrays (per stratum)."""
    out = np.empty(len(values))
    for ix in strata_idx:
        out[ix] = rankdata(values[ix]) / (len(ix) + 1.0)
    return out


def _pearson_rows(a, b):
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    den = np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
    with np.errstate(invalid="ignore", divide="ignore"):
        return (a * b).sum(axis=1) / den


def boot_spearman(x, y, strata, B=None, seed=None, return_share=False):
    """Spearman correlation after ranking within each dataset (so that dataset differences do not create correlation),
    with a bootstrap interval (subjects resampled within dataset, re-ranked in every resample).
    Release 4.5.4 (code review finding M1): the resamples use mid-ranks (scipy.stats.rankdata, as the point estimate);
    until 4.5.3 they used ordinal ranks from np.argsort, whose order among tied values is not defined by NumPy, so the
    interval depended on the machine. With return_share, the share of resamples whose correlation is undefined is returned
    as a fifth value."""
    B = int(V45["n_boot"] if B is None else B)
    seed = int(V45["boot_seed"] if seed is None else seed)
    x, y, s = np.asarray(x, float), np.asarray(y, float), np.asarray(strata)
    keep = np.isfinite(x) & np.isfinite(y)
    x, y, s = x[keep], y[keep], s[keep]
    if len(x) < 5:
        return (np.nan, np.nan, np.nan, int(len(x))) + ((np.nan,) if return_share else ())
    labels, idx, draws = _strata_draws(s, B, seed)
    rx, ry = _within_ranks(x, idx), _within_ranks(y, idx)
    point = float(np.corrcoef(rx, ry)[0, 1])
    parts_x, parts_y = [], []
    for ix, dr in zip(idx, draws):
        xs, ys = x[dr], y[dr]
        rkx = rankdata(xs, axis=1)
        rky = rankdata(ys, axis=1)
        parts_x.append(rkx / (len(ix) + 1.0))
        parts_y.append(rky / (len(ix) + 1.0))
    r = _pearson_rows(np.concatenate(parts_x, axis=1), np.concatenate(parts_y, axis=1))
    fin = np.isfinite(r)
    share = float(1.0 - fin.mean())
    r = r[fin]
    lo, hi = np.percentile(r, [LO_Q, HI_Q]) if len(r) else (np.nan, np.nan)
    return (point, float(lo), float(hi), int(len(x))) + ((share,) if return_share else ())


# =============================================================================================
# Tables
# =============================================================================================
def contrast_table(sv):
    """Every contrast x model: pooled-N estimate and interval, dataset-weighted estimate and interval, per-dataset
    estimates, share of subjects below -harm_pp."""
    rows = []
    codes = [c[0] for c in CONTRASTS] + list(COMPOSITE)
    labels = {c[0]: c[1] for c in CONTRASTS}
    labels.update({k: v[0] for k, v in COMPOSITE.items()})
    kinds = {c[0]: c[4] for c in CONTRASTS}
    for model in MODELS:
        d = sv[sv["Model"] == model]
        for code in codes:
            if code not in d.columns:
                continue
            v = d[code].to_numpy(float)
            ok = np.isfinite(v)
            if ok.sum() == 0:
                continue
            est, lo, hi = boot_mean(v, d["Dataset"].to_numpy(), "n")
            est_e, lo_e, hi_e = boot_mean(v, d["Dataset"].to_numpy(), "equal")
            row = {"Model": model, "Contrast": code, "Label": labels[code], "Kind": kinds.get(code, "diff"),
                   "N_Subjects": int(ok.sum()), "Estimate_pp": est, "CI_Low_pp": lo, "CI_High_pp": hi,
                   "DatasetWeighted_pp": est_e, "DW_CI_Low_pp": lo_e, "DW_CI_High_pp": hi_e,
                   "Share_Below_Minus_Harm": float(np.mean(v[ok] < -float(V45["harm_pp"]))),
                   "Primary_Model": model in PRIMARY}
            for ds in sorted(d["Dataset"].unique()):
                vv = d.loc[d["Dataset"] == ds, code].to_numpy(float)
                vv = vv[np.isfinite(vv)]
                row[f"N_{ds}"] = int(len(vv))
                row[f"Mean_{ds}_pp"] = float(vv.mean()) if len(vv) else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def recovery_table(sv):
    """Share of the session loss that online alignment recovers: mean(X1) / mean(X5L), subjects with both."""
    rows = []
    for model in MODELS:
        d = sv[sv["Model"] == model]
        if not {"X1", "X5L"} <= set(d.columns):
            continue
        ok = d["X1"].notna() & d["X5L"].notna()
        d = d[ok]
        if len(d) == 0:
            continue
        est, lo, hi, share = boot_ratio(d["X1"], d["X5L"], d["Dataset"])
        loss = boot_mean(d["X5L"], d["Dataset"].to_numpy())
        rows.append({"Model": model, "N_Subjects": int(len(d)), "Mean_Loss_pp": loss[0], "Loss_CI_Low_pp": loss[1],
                     "Loss_CI_High_pp": loss[2], "Mean_Recovery_pp": float(d["X1"].mean()), "Recovery_Ratio": est,
                     "Ratio_CI_Low": lo, "Ratio_CI_High": hi, "Share_Undefined_Resamples": share,
                     "Loss_Distinguishable_From_Zero": bool(np.isfinite(loss[1]) and loss[1] > 0)})
    return pd.DataFrame(rows)


def arm_means(arms):
    """Mean BAcc (%) of every arm, session and model (subject means over replicates), pooled-N interval."""
    rows = []
    if arms is None or len(arms) == 0:
        return pd.DataFrame()
    sm = arms.groupby(["Dataset", "Subject", "Session", "Model", "Arm"], sort=False)["BAcc"].mean().reset_index()
    sb = arms.groupby(["Dataset", "Subject", "Session", "Model", "Arm"], sort=False)["Brier"].mean().reset_index()
    sm["Brier"] = sb["Brier"].to_numpy()
    for (model, sess, arm), d in sm.groupby(["Model", "Session", "Arm"], sort=False):
        est, lo, hi = boot_mean(100.0 * d["BAcc"].to_numpy(), d["Dataset"].to_numpy(), "n")
        row = {"Model": model, "Session": int(sess), "Arm": arm, "N_Subjects": int(len(d)), "BAcc_pct": est,
               "CI_Low_pct": lo, "CI_High_pct": hi, "Brier": float(d["Brier"].mean())}
        for ds in sorted(sm["Dataset"].unique()):
            vv = d.loc[d["Dataset"] == ds, "BAcc"]
            row[f"BAcc_{ds}_pct"] = 100.0 * float(vv.mean()) if len(vv) else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def moderator_table(sv_all, subj_tbl):
    """X7: does the online-alignment gain rise with the within-session reference drift, and the carry-over gain with the
    session-to-session shift (Spearman after ranking within dataset)."""
    rows = []
    if subj_tbl is None or len(subj_tbl) == 0:
        return pd.DataFrame()
    cols = [c for c in ("Reference_Drift_S2", "Reference_Drift_S1", "Session_Shift") if c in subj_tbl.columns]
    mod = subj_tbl.groupby(["Dataset", "Subject"], sort=False)[cols].mean().reset_index()
    pairs = [("X7a", "X1", "Reference_Drift_S2", "online-alignment gain in session 2 vs reference drift in session 2"),
             ("X7b", "X1s1", "Reference_Drift_S1", "online-alignment gain in session 1 vs reference drift in session 1"),
             ("X7c", "X2b", "Session_Shift", "carry-over + online gain vs session-to-session shift of the reference"),
             ("X7d", "X5L", "Session_Shift", "session loss vs session-to-session shift of the reference")]
    for model in MODELS:
        d = sv_all[sv_all["Model"] == model].merge(mod, on=["Dataset", "Subject"], how="inner")
        for code, ycol, xcol, label in pairs:
            if ycol not in d.columns or xcol not in d.columns:
                continue
            r, lo, hi, n, sh = boot_spearman(d[xcol], d[ycol], d["Dataset"], return_share=True)
            rows.append({"Model": model, "Moderator": code, "Label": label, "N_Subjects": n, "Spearman": r,
                         "CI_Low": lo, "CI_High": hi, "Share_Undefined_Resamples": sh})
    return pd.DataFrame(rows)


# =============================================================================================
# Decisions (development evidence, plan section 7)
# =============================================================================================
def _row(con, model, code):
    r = con[(con["Model"] == model) & (con["Contrast"] == code)]
    return r.iloc[0] if len(r) else None


def decisions(con, rec, mod):
    """Rules D1-D5 for every primary model (the first is the primary system). Wording is fixed in the plan."""
    ni = float(V45["ni_margin_pp"])
    rows = []
    for model in PRIMARY:
        def add(code, claim, ok, detail):
            rows.append({"Model": model, "Rule": code, "Claim": claim,
                         "Supported": "supported" if ok is True else ("not supported" if ok is False else "undetermined"),
                         "Detail": detail})
        r = _row(con, model, "X1")
        if r is not None:
            add("D1", "online alignment helps in session 2 (lower bound of ZS CausalTTEA - ZS static > 0)", bool(r["CI_Low_pp"] > 0),
                f"{r['Estimate_pp']:+.2f} pp [{r['CI_Low_pp']:+.2f}, {r['CI_High_pp']:+.2f}], N {int(r['N_Subjects'])}")
        r = _row(con, model, "X2b")
        if r is not None:
            add("D2", "carry-over with online alignment beats using no own data (lower bound of Carry_CTTEA - ZS static > 0)",
                bool(r["CI_Low_pp"] > 0), f"{r['Estimate_pp']:+.2f} pp [{r['CI_Low_pp']:+.2f}, {r['CI_High_pp']:+.2f}], N {int(r['N_Subjects'])}")
        for code, name in (("X3b", "Carry_CTTEA"), ("X3a", "Carry")):
            r = _row(con, model, code)
            if r is not None:
                add("D3" + ("a" if code == "X3b" else "b"),
                    f"{name} is not worse than 20 new labels by more than {ni:g} pp (lower bound of {name} - FT new >= -{ni:g})",
                    bool(r["CI_Low_pp"] >= -ni), f"{r['Estimate_pp']:+.2f} pp [{r['CI_Low_pp']:+.2f}, {r['CI_High_pp']:+.2f}], N {int(r['N_Subjects'])}")
        r = _row(con, model, "X6")
        if r is not None:
            ex = bool(r["CI_Low_pp"] > 0 or r["CI_High_pp"] < 0)
            add("D4", "the value of 20 labels differs between session 2 and session 1 (interval of the difference excludes 0)", ex,
                f"{r['Estimate_pp']:+.2f} pp [{r['CI_Low_pp']:+.2f}, {r['CI_High_pp']:+.2f}], N {int(r['N_Subjects'])}")
        if mod is not None and len(mod):
            m = mod[(mod["Model"] == model) & (mod["Moderator"] == "X7a")]
            if len(m):
                m = m.iloc[0]
                ex = bool(np.isfinite(m["CI_Low"]) and (m["CI_Low"] > 0 or m["CI_High"] < 0))
                add("D5", "the online-alignment gain depends on the reference drift (Spearman interval excludes 0)", ex,
                    f"rho {m['Spearman']:+.2f} [{m['CI_Low']:+.2f}, {m['CI_High']:+.2f}], N {int(m['N_Subjects'])}")
        if rec is not None and len(rec):
            q = rec[rec["Model"] == model]
            if len(q):
                q = q.iloc[0]
                if bool(q["Loss_Distinguishable_From_Zero"]) and np.isfinite(q["Ratio_CI_Low"]):
                    add("D6", "share of the session loss recovered by online alignment is defined (loss > 0)", True,
                        f"{100 * q['Recovery_Ratio']:.0f}% [{100 * q['Ratio_CI_Low']:.0f}%, {100 * q['Ratio_CI_High']:.0f}%] of a "
                        f"{q['Mean_Loss_pp']:.2f} pp loss")
                else:
                    add("D6", "share of the session loss recovered by online alignment is defined (loss > 0)", None,
                        f"loss {q['Mean_Loss_pp']:+.2f} pp [{q['Loss_CI_Low_pp']:+.2f}, {q['Loss_CI_High_pp']:+.2f}]: the ratio is not reported")
        # release 4.5.4 (L4): a rule whose contrast is missing is listed as undetermined, not left out
        have = {r_["Rule"] for r_ in rows if r_["Model"] == model}
        for code in ("D1", "D2", "D3a", "D3b", "D4", "D5", "D6"):
            if code not in have:
                add(code, "(the contrast of this rule could not be computed)", None, "missing contrast")
    order = {c: i for i, c in enumerate(("D1", "D2", "D3a", "D3b", "D4", "D5", "D6"))}
    out = pd.DataFrame(rows)
    if len(out):
        mo = {m: i for i, m in enumerate(PRIMARY)}
        out = out.assign(_m=out["Model"].map(mo), _o=out["Rule"].map(order)).sort_values(["_m", "_o"], kind="stable") \
            .drop(columns=["_m", "_o"]).reset_index(drop=True)
    return out


COMPLEXITY = {a: i for i, a in enumerate(["ZS_Static", "Carry", "ZS_CTTEA", "Carry_CTTEA", "FT_New", "Carry_FT_New"])}


def selection(sv, model):
    """Selection rule for the v4.6 protocol (plan section 7): the arm with the fewest new labels among those not worse than
    the best arm by more than ni_margin_pp (lower bound of arm - best >= -margin); ties by COMPLEXITY. Session 2."""
    d = sv[sv["Model"] == model]
    if len(d) == 0:
        return pd.DataFrame()
    ni = float(V45["ni_margin_pp"])
    # per-subject BAcc per arm: reconstruct from contrasts is not possible, so the caller passes arm values in sv (S2_<arm>)
    cols = {a: f"S2_{a}" for a in ARMS_S2 if f"S2_{a}" in d.columns}
    d = d.dropna(subset=list(cols.values()))           # only subjects with every arm: all arms are compared on the same subjects
    if len(d) == 0 or not cols:
        return pd.DataFrame()
    means = {a: float(d[c].mean()) for a, c in cols.items()}
    best = max(means, key=lambda a: (means[a], -COMPLEXITY[a]))
    rows = []
    for a, c in cols.items():
        diff = 100.0 * (d[c] - d[cols[best]]).to_numpy(float)
        est, lo, hi = boot_mean(diff, d["Dataset"].to_numpy(), "n") if a != best else (0.0, 0.0, 0.0)
        rows.append({"Model": model, "Arm": a, "Mean_BAcc_pct": 100.0 * means[a], "Is_Best": a == best,
                     "Diff_To_Best_pp": est, "CI_Low_pp": lo, "CI_High_pp": hi, "Not_Worse_Than_Margin": bool(lo >= -ni),
                     "New_Labels": int(V45["label_budget_new"][a]), "Complexity": COMPLEXITY[a]})
    t = pd.DataFrame(rows)
    ok = t[t["Not_Worse_Than_Margin"]]
    pick = ok.sort_values(["New_Labels", "Complexity"]).iloc[0]["Arm"]
    t["Selected"] = t["Arm"] == pick
    return t


def subject_arm_values(arms):
    """Per (Dataset, Subject, Model): mean over replicates of every S<session>_<arm> BAcc (0-1)."""
    w = wide_table(arms)
    if len(w) == 0:
        return w
    cols = [c for c in w.columns if c not in ("Dataset", "Replicate", "Subject", "Model")]
    return w.groupby(["Dataset", "Subject", "Model"], sort=False)[cols].mean().reset_index()


def flow_table(subjects):
    """Subjects per dataset: evaluated in the test folds, with a usable session 1 / session 2 (replicate 1)."""
    if subjects is None or len(subjects) == 0:
        return pd.DataFrame()
    rows = []
    for ds, d in subjects.groupby("Dataset", sort=False):
        d1 = d[d["Replicate"] == d["Replicate"].min()]
        row = {"Dataset": ds, "Test_Subjects": int(d1["Subject"].nunique()),
               "Session2_Usable": int(d1["Included_S2"].fillna(False).astype(bool).sum()),
               "Session1_Usable": int(d1["Included_S1"].fillna(False).astype(bool).sum()),
               "Both_Usable": int((d1["Included_S2"].fillna(False).astype(bool) & d1["Included_S1"].fillna(False).astype(bool)).sum())}
        for c in ("N_S1", "N_S2", "Eval_S1", "Eval_S2"):
            if c in d1.columns:
                row[f"Median_{c}"] = float(d1[c].median())
        why = d1.loc[~d1["Included_S2"].fillna(False).astype(bool), "Exclusion_S2"].fillna("").astype(str)
        row["Exclusion_Reasons_S2"] = "; ".join(sorted(set(r for r in why if r)))
        rows.append(row)
    return pd.DataFrame(rows)


def run_analysis(arms, subjects):
    """All tables of the analysis. arms / subjects: concatenated unit tables."""
    wide = wide_table(arms)
    contr = contrast_values(wide) if len(wide) else pd.DataFrame()
    sv = subject_values(contr) if len(contr) else pd.DataFrame()
    sav = subject_arm_values(arms)
    con = contrast_table(sv) if len(sv) else pd.DataFrame()
    rec = recovery_table(sv) if len(sv) else pd.DataFrame()
    am = arm_means(arms)
    mod = moderator_table(sv, subjects) if len(sv) else pd.DataFrame()
    dec = decisions(con, rec, mod) if len(con) else pd.DataFrame()
    sel = pd.concat([selection(sav, m) for m in PRIMARY], ignore_index=True) if len(sav) else pd.DataFrame()
    return {"contrasts": con, "recovery": rec, "arm_means": am, "moderators": mod, "decisions": dec, "selection": sel,
            "flow": flow_table(subjects), "subject_values": sv, "subject_arm_values": sav}
