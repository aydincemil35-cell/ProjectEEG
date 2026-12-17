"""
ProjectEEG releases 4.9.0-4.9.3 - summaries, fallback rule and report of the leakage and unit-error study
(docs/LEAKAGE_PLAN_BCI27.md, sections 8 and 9). Reads the collected rows only; trains nothing. Release 4.9.2 (report
layer only): collapse shares are NaN when a P1_SD or clamp share is not finite; collapse shares of the real errors
(BCI27_real_collapse); the real-errors shift of the units row only beside the model's natural EA setting; the fallback
thresholds compare values rounded to 1e-9 pp. Release 4.9.3: a stop in a folder that already has a lock writes only
reports/BCI27_STOP_REPORT.md; the report shows the git state at --report-only beside the recorded one.
"""
import os
from datetime import datetime

import numpy as np
import pandas as pd

from config import PATHS
from bci27_settings import BCI27
import bci27

TABLE_NAMES = {"effects": "BCI27_effects", "summary": "BCI27_summary", "collapse": "BCI27_collapse",
               "seeds": "BCI27_seed_stability", "c3": "BCI27_c3_parts", "real_loso": "BCI27_real_loso",
               "real_cv": "BCI27_real_cv", "real_collapse": "BCI27_real_collapse", "realistic": "BCI27_realistic",
               "fallback": "BCI27_fallback"}

# Natural configuration of each model (plan 4 and 5: FBCSP, TS-LDA, EEGNet with EA; TSMNet without). The real errors
# (plan 7) run only in it; their rows carry EA = "natural".
NATURAL_EA = {bci27.M_FBCSP: "on", bci27.M_TS: "on", bci27.M_EEG: "on", bci27.M_TSM: "off"}


def _r9(v):
    """A value in pp rounded to 1e-9 pp before a threshold comparison (as v4.6-v4.8 round subject values), so that a
    difference that is exactly on a threshold is not moved across it by floating-point error (release 4.9.2)."""
    v = float(v)
    return round(v, 9) if np.isfinite(v) else v


def _flag(values, test):
    """1.0 where test(value) holds, 0.0 where not, NaN where the value is not finite (release 4.9.2: a missing P1_SD
    or clamp share is not 'no collapse')."""
    v = pd.to_numeric(values, errors="coerce").astype(float).to_numpy()
    out = np.where(test(np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0)), 1.0, 0.0)
    out[~np.isfinite(v)] = np.nan
    return out


def _share(s):
    """Mean of 0/1 flags; NaN if there is no row or any flag is NaN."""
    a = np.asarray(s, dtype=float)
    return float(a.mean()) if len(a) and np.isfinite(a).all() else np.nan


def _f(df, **kw):
    m = np.ones(len(df), dtype=bool)
    for k, v in kw.items():
        m &= (df[k].astype(str) == str(v)).to_numpy()
    return df[m]


# =============================================================================================
# Paired effects (plan 8)
# =============================================================================================
def effects(rows):
    """One row per subject x model x condition (x EA): the effect in pp against the matching C0. Axis L: per seed. Axis
    U: the paired difference per replicate, then the subject's mean over the replicates."""
    if rows is None or len(rows) == 0:
        return pd.DataFrame()
    d = rows.copy()
    out = []
    L = d[d["Axis"] == "L"]
    if len(L):
        key = ["Set", "Model", "Seed", "Subject"]
        c0 = L[L["Condition"] == "C0"].set_index(key)
        for cond in sorted(set(L["Condition"]) - {"C0"}):
            c = L[L["Condition"] == cond].set_index(key)
            common = c.index.intersection(c0.index)
            for k in common:
                a, b = c.loc[k], c0.loc[k]
                out.append({"Axis": "L", "Set": k[0], "Model": k[1], "Seed": k[2], "Subject": k[3], "Condition": cond,
                            "EA": "natural", "Effect_pp": 100.0 * (float(a["BAcc"]) - float(b["BAcc"])),
                            "Effect_Copied_pp": 100.0 * (float(a["BAcc_Copied"]) - float(b["BAcc_Copied"])),
                            "Effect_Rest_pp": 100.0 * (float(a["BAcc_Rest"]) - float(b["BAcc_Rest"])),
                            "Brier_Diff": float(a["Brier"]) - float(b["Brier"])})
    U = d[d["Axis"] == "U"]
    if len(U):
        key = ["Set", "Model", "EA", "Replicate", "Fold", "Subject"]
        c0 = U[U["Condition"] == "C0"].set_index(key)
        tmp = []
        for cond in sorted(set(U["Condition"]) - {"C0"}):
            c = U[U["Condition"] == cond].set_index(key)
            common = c.index.intersection(c0.index)
            for k in common:
                a, b = c.loc[k], c0.loc[k]
                tmp.append({"Set": k[0], "Model": k[1], "EA": k[2], "Replicate": k[3], "Subject": k[5], "Condition": cond,
                            "Effect_pp": 100.0 * (float(a["BAcc"]) - float(b["BAcc"])),
                            "Brier_Diff": float(a["Brier"]) - float(b["Brier"])})
        if tmp:
            t = pd.DataFrame(tmp).groupby(["Set", "Model", "EA", "Condition", "Subject"], as_index=False)[
                ["Effect_pp", "Brier_Diff"]].mean()
            for r in t.to_dict("records"):
                out.append(dict(r, Axis="U", Seed=np.nan))
    return pd.DataFrame(out)


def summarise(eff, axis, seed=1):
    """Per model x condition x EA: dataset means, SD, n; equal-weight mean of the dataset means with its conditional
    normal 95% CI (stats.weighted_dataset_mean); HKSJ random-effects mean and CI (analysis46.re_meta)."""
    import stats as st
    import analysis46 as a46
    if eff is None or len(eff) == 0:
        return pd.DataFrame()
    e = eff[eff["Axis"] == axis]
    if axis == "L":
        e = e[e["Seed"].astype(float) == seed]
    rows = []
    for (m, c, ea), g in e.groupby(["Model", "Condition", "EA"]):
        groups, r = [], {"Axis": axis, "Model": m, "Condition": c, "EA": ea}
        for ds in BCI27["pool"]:
            v = g[g["Set"] == ds]["Effect_pp"].astype(float).to_numpy()
            v = v[np.isfinite(v)]
            r[f"{ds}_mean_pp"] = float(np.mean(v)) if len(v) else np.nan
            r[f"{ds}_sd_pp"] = float(np.std(v, ddof=1)) if len(v) > 1 else np.nan
            r[f"{ds}_n"] = int(len(v))
            if len(v):
                groups.append(v)
        w = st.weighted_dataset_mean(groups, weights="dataset")
        r.update({"K": w["k"], "N": w["n"], "Mean_pp": w["estimate"], "CI_Lo_pp": w["ci_lo"], "CI_Hi_pp": w["ci_hi"]})
        re = a46.re_meta(groups)
        r.update({"HKSJ_pp": re["RE_pp"], "HKSJ_CI_Lo_pp": re["RE_HKSJ_CI_Lo"], "HKSJ_CI_Hi_pp": re["RE_HKSJ_CI_Hi"],
                  "Tau2": re["RE_Tau2"]})
        rows.append(r)
    return pd.DataFrame(rows)


def collapse(rows):
    """Per axis x model x condition x EA: share of test subjects with G1b (P1_SD < 1e-3) and, for TSMNet, with G2 (clamp
    share above 0.9), and their difference to the matching C0 in percentage points (plan 8, 9)."""
    if rows is None or len(rows) == 0:
        return pd.DataFrame()
    d = rows[rows["Axis"].isin(["L", "U"])].copy()
    d = d[~((d["Axis"] == "L") & (d["Seed"].astype(float) != 1))]
    g1b_min, g2_flag = float(BCI27["g1b_min_sd"]), float(BCI27["g2_flag_share"])
    d["G1b"] = _flag(d["P1_SD"], lambda v: v < g1b_min)
    d["G2"] = _flag(d["Clamp_Share"], lambda v: v > g2_flag)
    g = d.groupby(["Axis", "Model", "Condition", "EA"]).agg(N=("BAcc", "size"), G1b_Share=("G1b", _share),
                                                             G2_Share=("G2", _share)).reset_index()
    g.loc[g["Model"] != bci27.M_TSM, "G2_Share"] = np.nan
    base = g[g["Condition"] == "C0"].set_index(["Axis", "Model", "EA"])
    for col in ("G1b_Share", "G2_Share"):
        g[f"{col}_minus_C0_pp"] = [100.0 * (r[col] - base.loc[(r["Axis"], r["Model"], r["EA"]), col])
                                   if (r["Axis"], r["Model"], r["EA"]) in base.index else np.nan
                                   for r in g.to_dict("records")]
    return g


def seed_stability(eff):
    """Axis L, the targets with 3 seeds: SD over the seeds of the C1 (and C3) effect per target, mean per dataset."""
    if eff is None or len(eff) == 0:
        return pd.DataFrame()
    e = eff[(eff["Axis"] == "L") & eff["Model"].isin(list(bci27.NETWORKS))]
    n_seeds = e.groupby(["Set", "Model", "Subject", "Condition"])["Seed"].nunique()
    keep = n_seeds[n_seeds >= 3].reset_index()[["Set", "Model", "Subject", "Condition"]]
    e = e.merge(keep, on=["Set", "Model", "Subject", "Condition"])
    if len(e) == 0:
        return pd.DataFrame()
    s = e.groupby(["Set", "Model", "Condition", "Subject"])["Effect_pp"].agg(["mean", "std"]).reset_index()
    return s.groupby(["Set", "Model", "Condition"]).agg(Targets=("Subject", "nunique"), Mean_Effect_pp=("mean", "mean"),
                                                         Mean_Seed_SD_pp=("std", "mean")).reset_index()


def c3_parts(eff):
    if eff is None or len(eff) == 0:
        return pd.DataFrame()
    e = eff[(eff["Axis"] == "L") & (eff["Condition"] == "C3") & (eff["Seed"].astype(float) == 1)]
    return e.groupby(["Model", "Set"]).agg(N=("Subject", "nunique"), Whole_pp=("Effect_pp", "mean"),
                                           Copied_25pct_pp=("Effect_Copied_pp", "mean"),
                                           Other_75pct_pp=("Effect_Rest_pp", "mean")).reset_index()


# =============================================================================================
# Real errors (plan 7)
# =============================================================================================
def real_loso(rows):
    d = rows[rows["Axis"] == "RL"] if rows is not None and len(rows) else pd.DataFrame()
    if len(d) == 0:
        return pd.DataFrame()
    a = d.pivot_table(index=["Set", "Model", "Subject"], columns="Condition", values="BAcc").reset_index()
    if not {"in", "out"} <= set(a.columns):
        return pd.DataFrame()
    a["Effect_pp"] = 100.0 * (a["in"] - a["out"])
    return a


def real_cv(rows):
    """Per set x model: the dataset mean BAcc in each state (mean over subjects, then over replicates) and the shift
    (kept - removed, raw - corrected); for the unit set also per group of subjects."""
    d = rows[rows["Axis"] == "RU"] if rows is not None and len(rows) else pd.DataFrame()
    if len(d) == 0:
        return pd.DataFrame()
    out = []
    for (name, m), g in d.groupby(["Set", "Model"]):
        is_unit = name == BCI27["real"]["unit_set"]["name"]
        states = ("raw", "corrected") if is_unit else ("kept", "removed")
        groups = [("all", g)]
        if is_unit:
            groups += [(lab, g[g["Group"] == lab]) for lab in BCI27["real"]["unit_set"]["groups"]]
        for lab, gg in groups:
            r = {"Set": name, "Model": m, "Subjects": lab}
            for stt in states:
                x = gg[gg["Condition"] == stt]
                per_rep = x.groupby("Replicate")["BAcc"].mean()
                r[f"BAcc_{stt}"] = float(per_rep.mean()) if len(per_rep) else np.nan
                r[f"N_{stt}"] = int(x["Subject"].nunique())
            r["Shift_pp"] = 100.0 * (r[f"BAcc_{states[0]}"] - r[f"BAcc_{states[1]}"])
            if is_unit:
                p = gg.pivot_table(index=["Replicate", "Subject"], columns="Condition", values="BAcc")
                if {"raw", "corrected"} <= set(p.columns):
                    r["Paired_pp"] = 100.0 * float((p["raw"] - p["corrected"]).groupby(level="Subject").mean().mean())
            out.append(r)
    return pd.DataFrame(out)


def real_collapse(rows):
    """Collapse shares of the real errors (plan 8 applied to plan 7; release 4.9.2): per set x model (and, for the unit
    set, per group of subjects) the share of test-subject rows with G1b (P1_SD < 1e-3) and, for TSMNet, with G2 (clamp
    share above 0.9) in each of the two states, and their difference in pp (State_A - State_B: in - out, kept -
    removed, raw - corrected). A share is NaN when a row of the group has no finite P1_SD or clamp share."""
    if rows is None or len(rows) == 0:
        return pd.DataFrame()
    d = rows[rows["Axis"].isin(["RL", "RU"])].copy()
    if len(d) == 0:
        return pd.DataFrame()
    g1b_min, g2_flag = float(BCI27["g1b_min_sd"]), float(BCI27["g2_flag_share"])
    d["G1b"] = _flag(d["P1_SD"], lambda v: v < g1b_min)
    d["G2"] = _flag(d["Clamp_Share"], lambda v: v > g2_flag)
    unit = BCI27["real"]["unit_set"]["name"]
    out = []
    for (axis, name, m), g in d.groupby(["Axis", "Set", "Model"]):
        if axis == "RL":
            states = ("in", "out")
        else:
            states = ("raw", "corrected") if name == unit else ("kept", "removed")
        groups = [("all", g)]
        if axis == "RU" and name == unit and "Group" in g.columns:
            groups += [(lab, g[g["Group"] == lab]) for lab in BCI27["real"]["unit_set"]["groups"]]
        for lab, gg in groups:
            a, b = gg[gg["Condition"] == states[0]], gg[gg["Condition"] == states[1]]
            r = {"Axis": axis, "Set": name, "Model": m, "Subjects": lab, "State_A": states[0], "State_B": states[1],
                 "N_A": int(len(a)), "N_B": int(len(b)), "G1b_Share_A": _share(a["G1b"]), "G1b_Share_B": _share(b["G1b"])}
            r["G1b_A_minus_B_pp"] = 100.0 * (r["G1b_Share_A"] - r["G1b_Share_B"])
            if m == bci27.M_TSM:
                r["G2_Share_A"], r["G2_Share_B"] = _share(a["G2"]), _share(b["G2"])
                r["G2_A_minus_B_pp"] = 100.0 * (r["G2_Share_A"] - r["G2_Share_B"])
            else:
                r["G2_Share_A"] = r["G2_Share_B"] = r["G2_A_minus_B_pp"] = np.nan
            out.append(r)
    return pd.DataFrame(out)


def realistic(summary, rl, rcv):
    """Direct effect x observed share of affected subject-sessions (plan 8)."""
    out = []
    sh = BCI27["shares"]
    s = summary[summary["Axis"] == "L"] if summary is not None and len(summary) else pd.DataFrame()
    for name in ("XEnvHybridGraz ses-01", "Dreyer2023", "Liu2024"):
        a, n = sh[name]
        frac = a / float(n)
        for m in bci27.ALL_MODELS:
            r = {"Set": name, "Kind": "leakage", "Model": m, "Share": frac}
            for c in ("C1", "C3"):
                x = s[(s["Model"] == m) & (s["Condition"] == c)] if len(s) else s
                r[f"{c}_Mean_pp"] = float(x["Mean_pp"].iloc[0]) if len(x) else np.nan
                r[f"{c}_x_Share_pp"] = r[f"{c}_Mean_pp"] * frac
            if rl is not None and len(rl):
                x = rl[(rl["Set"] == name) & (rl["Model"] == m)]
                r["Real_LOSO_pp"] = float(x["Effect_pp"].mean()) if len(x) else np.nan
            if rcv is not None and len(rcv):
                x = rcv[(rcv["Set"] == name) & (rcv["Model"] == m) & (rcv["Subjects"] == "all")]
                r["Real_CV_Shift_pp"] = float(x["Shift_pp"].iloc[0]) if len(x) else np.nan
            out.append(r)
    # units (release 4.9.1): the direct effect of axis U (U2, every test subject in the other unit; plan 8) per EA
    # setting x the observed share 11/48, beside the real-errors shift. Release 4.9.2: the real set runs only in the
    # model's natural EA setting (plan 7), so its shift stands only in the row of that setting (Real_EA); the other row
    # leaves it empty instead of repeating it beside the U2 value of the other EA setting.
    name = BCI27["real"]["unit_set"]["name"]
    a, n = sh[name]
    frac = a / float(n)
    su = summary[(summary["Axis"] == "U") & (summary["Condition"] == "U2")] if summary is not None and len(summary) \
        else pd.DataFrame()
    for m in bci27.ALL_MODELS:
        for ea in ("on", "off"):
            r = {"Set": name, "Kind": "units", "Model": m, "EA": ea, "Share": frac, "Real_EA": NATURAL_EA[m]}
            x = su[(su["Model"] == m) & (su["EA"] == ea)] if len(su) else su
            r["U2_Mean_pp"] = float(x["Mean_pp"].iloc[0]) if len(x) else np.nan
            r["U2_x_Share_pp"] = r["U2_Mean_pp"] * frac
            if rcv is not None and len(rcv):
                x = rcv[(rcv["Set"] == name) & (rcv["Model"] == m) & (rcv["Subjects"] == "all")]
                r["Real_CV_Shift_pp"] = (float(x["Shift_pp"].iloc[0]) if len(x) else np.nan) \
                    if ea == NATURAL_EA[m] else np.nan
            out.append(r)
    return pd.DataFrame(out)


# =============================================================================================
# Fallback rule (plan 9)
# =============================================================================================
def fallback(summary, col):
    """Plan 9. Decided only on complete summaries (release 4.9.1): axis L C1 one row per model, axis U U1/U2 one row per
    model x condition x EA setting (16), every mean finite and over all pool datasets, and every collapse difference
    (G1b; G2 for TSMNet) finite; otherwise the decision is 'not decided (incomplete summaries)'. "No model loses more
    than 1 pp" = every U1/U2 mean >= -1 pp."""
    lim, cpp = float(BCI27["fallback"]["effect_pp"]), float(BCI27["fallback"]["collapse_pp"])
    K = len(BCI27["pool"])
    rows = []
    s = summary if summary is not None else pd.DataFrame()
    c1 = s[(s["Axis"] == "L") & (s["Condition"] == "C1")] if len(s) else s
    u = s[(s["Axis"] == "U") & (s["Condition"].isin(["U1", "U2"]))] if len(s) else s
    cu = col[(col["Axis"] == "U") & (col["Condition"].isin(["U1", "U2"]))] if col is not None and len(col) else pd.DataFrame()
    want_u = {(m, c, ea) for m in bci27.ALL_MODELS for c in ("U1", "U2") for ea in ("on", "off")}

    def complete(d, key_cols, want, value_cols):
        """One row per wanted key and every value finite."""
        if len(d) != len(want):
            return False
        if {tuple(r) for r in d[key_cols].itertuples(index=False)} != want:
            return False
        return all(bool(np.isfinite(d[c].astype(float)).all()) for c in value_cols)

    want_l = {(m,) for m in bci27.ALL_MODELS}
    ok_l = complete(c1, ["Model"], want_l, ["Mean_pp"]) and bool((c1["K"].astype(float) == K).all())
    ok_u = complete(u, ["Model", "Condition", "EA"], want_u, ["Mean_pp"]) and bool((u["K"].astype(float) == K).all())
    ok_c = complete(cu, ["Model", "Condition", "EA"], want_u, ["G1b_Share_minus_C0_pp"]) and \
        bool(np.isfinite(cu[cu["Model"] == bci27.M_TSM]["G2_Share_minus_C0_pp"].astype(float)).all())
    # every comparison on the value rounded to 1e-9 pp (release 4.9.2): exactly 1 pp is not "< 1 pp", a loss of exactly
    # 1 pp is not "more than 1 pp", a collapse difference of exactly 2 pp is "at least 2 pp"
    small_l = bool(ok_l and all(abs(_r9(v)) < lim for v in c1["Mean_pp"]))
    for r in c1.to_dict("records") if len(c1) else []:
        rows.append({"Part": "a: |C1 mean| < 1 pp", "Model": r["Model"], "EA": r["EA"], "Value_pp": r["Mean_pp"],
                     "Small": abs(_r9(r["Mean_pp"])) < lim})
    loss_ok = bool(ok_u and all(_r9(v) >= -lim for v in u["Mean_pp"]))
    for r in u.to_dict("records") if len(u) else []:
        rows.append({"Part": "b: no loss > 1 pp", "Model": r["Model"], "EA": r["EA"], "Condition": r["Condition"],
                     "Value_pp": r["Mean_pp"], "Small": _r9(r["Mean_pp"]) >= -lim})
    coll = False
    for r in cu.to_dict("records"):
        for k in ("G1b_Share_minus_C0_pp", "G2_Share_minus_C0_pp"):
            v = r.get(k)
            if v is not None and np.isfinite(v):
                hit = _r9(v) >= cpp
                coll |= hit
                rows.append({"Part": f"b: collapse ({k.split('_')[0]})", "Model": r["Model"], "EA": r["EA"],
                             "Condition": r["Condition"], "Value_pp": v, "Small": not hit})
    small_u = loss_ok and ok_c and not coll
    if not (ok_l and ok_u and ok_c):
        missing = [n for n, ok in (("axis L C1", ok_l), ("axis U U1/U2", ok_u), ("collapse U1/U2", ok_c)) if not ok]
        decision = f"not decided (incomplete summaries: {', '.join(missing)})"
    else:
        decision = ("audit only (both axes small)" if small_l and small_u else
                    ("report axis U; axis L small" if small_l else ("report axis L; axis U small" if small_u else
                                                                      "report both axes")))
    rows.append({"Part": "decision", "Model": "", "EA": "", "Value_pp": np.nan, "Small": small_l and small_u,
                 "Decision": decision, "Axis_L_Small": small_l, "Axis_U_Small": small_u})
    return pd.DataFrame(rows), decision


def run_analysis(tables):
    rows = tables.get("rows")
    eff = effects(rows)
    summ = pd.concat([summarise(eff, "L", 1), summarise(eff, "U")], ignore_index=True) if len(eff) else pd.DataFrame()
    col = collapse(rows)
    rl, rcv = real_loso(rows), real_cv(rows)
    fb, decision = fallback(summ, col)
    return {"effects": eff, "summary": summ, "collapse": col, "seeds": seed_stability(eff), "c3": c3_parts(eff),
            "real_loso": rl, "real_cv": rcv, "real_collapse": real_collapse(rows), "realistic": realistic(summ, rl, rcv),
            "fallback": fb, "decision": decision}


def remove_stale_tables():
    """Release 4.9.2: when the completeness gate fails, the summary tables of an earlier complete state must not stay
    beside the 'incomplete' report. Deletes tables/<name>.csv of every summary table; returns the names deleted."""
    gone = []
    for name in TABLE_NAMES.values():
        p = os.path.join(PATHS["tables"], f"{name}.csv")
        if os.path.exists(p):
            os.remove(p)
            gone.append(name)
    return gone


# =============================================================================================
# Report
# =============================================================================================
def _md(df, cols=None, digits=2):
    if df is None or len(df) == 0:
        return "(no rows)\n"
    d = df[[c for c in (cols or df.columns) if c in df.columns]].copy()
    for c in d.columns:
        if d[c].dtype.kind == "f":
            d[c] = d[c].map(lambda v: "" if not np.isfinite(v) else f"{v:.{digits}f}")
        else:
            d[c] = d[c].map(lambda v: "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else v)
    head = "| " + " | ".join(map(str, d.columns)) + " |\n|" + "---|" * len(d.columns) + "\n"
    return head + "".join("| " + " | ".join(map(str, r)) + " |\n" for r in d.astype(str).values.tolist())


_RUN_LABELS = (("stop", "stop"), ("inputs", "inputs"), ("git_text", "git"),
               ("git_now_text", "git now"),
               ("lock_text", "lock"), ("c2_text", "c2"))


def _run_lines(info):
    return [f"- {label}: {info[k]}" for k, label in _RUN_LABELS if info.get(k)]


def write_stop_report(info):
    """Release 4.9.3 (M1): a stop before every gate has passed, in a results folder that already has a lock (a started or
    finished study), writes only reports/BCI27_STOP_REPORT.md; reports/BCI27_REPORT.md, logs/ (provenance, records,
    timings), tables/ and the results zip of the folder stay as they are."""
    os.makedirs(PATHS["reports"], exist_ok=True)
    p = os.path.join(PATHS["reports"], "BCI27_STOP_REPORT.md")
    fr = info.get("frozen_rows") or []
    L = ["# Leakage and unit-error study: STOP in a locked results folder", "",
         f"Written {datetime.now().isoformat(timespec='seconds')}; code release {info.get('code_release')}; "
         f"mode: {info.get('mode')}.", "",
         "This results folder already has logs/bci27_lock.json, so nothing of the study in it was changed: "
         "reports/BCI27_REPORT.md, logs/ (provenance, records, timings), tables/ and the results zip are as they were.",
         ""] + _run_lines(info)
    L.append(f"- frozen check: {sum(1 for _, a, b in fr if a == b)} of {len(fr)} rows as frozen")
    L += [f"  - DIFFERS: {n}: {b} (frozen: {a})" for n, a, b in fr if a != b]
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return p


def write_report(info, res, timer_rows):
    os.makedirs(PATHS["reports"], exist_ok=True)
    p = os.path.join(PATHS["reports"], "BCI27_REPORT.md")
    L = [f"# Leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md): report",
         "", f"Written {datetime.now().isoformat(timespec='seconds')}; code release {info.get('code_release')}; "
         f"mode: {info.get('mode')}.", ""]
    if info.get("smoke"):
        L += ["**Smoke test: 8 subjects per dataset, one training epoch, reduced folds and targets. The numbers are NOT "
              "results.**", ""]
    L += ["## A. Run", ""]
    L += _run_lines(info)
    if info.get("removed_stale"):
        L.append("- summary tables of an earlier complete state deleted (completeness gate not passed): "
                 + ", ".join(info["removed_stale"]))
    fr = info.get("frozen_rows") or []
    L.append(f"- frozen check: {sum(1 for _, a, b in fr if a == b)} of {len(fr)} rows as frozen")
    if info.get("completeness") is not None:
        L += ["", "Completeness gate:", "", _md(info["completeness"])]
    if info.get("failures"):
        L += ["", "Failed units:", ""] + [f"- {k}: {v}" for k, v in info["failures"].items()]
    if res:
        L += ["", "## B. Fallback rule (plan 9)", "", f"Decision: **{res.get('decision')}**", "",
              _md(res.get("fallback"), ["Part", "Model", "EA", "Condition", "Value_pp", "Small"])]
        cols = ["Model", "Condition", "EA", "K", "N", "Mean_pp", "CI_Lo_pp", "CI_Hi_pp", "HKSJ_pp", "HKSJ_CI_Lo_pp",
                "HKSJ_CI_Hi_pp"] + [f"{ds}_mean_pp" for ds in BCI27["pool"]]
        s = res.get("summary")
        L += ["", "## C. Axis L (leakage; LOSO, seed 1; effect = condition - C0, pp)", "",
              _md(s[s["Axis"] == "L"] if s is not None and len(s) else s, cols),
              "", "C3 parts (copied 25% and the other 75%):", "", _md(res.get("c3")),
              "", "Seed stability (networks, targets with 3 seeds):", "", _md(res.get("seeds")),
              "", "## D. Axis U (units; 5-fold x replicates; effect = condition - C0 of the same EA setting, pp)", "",
              "With EA on, a factor applied to all trials of one subject cancels in that subject's own alignment (EA "
              "divides by the subject's mean covariance), so U1 and U2 with EA on are about zero by construction; the "
              "EA-off rows carry the effect of the unit error.", "",
              _md(s[s["Axis"] == "U"] if s is not None and len(s) else s, cols),
              "", "## E. Collapse (share of test subjects; difference to C0 in pp)", "", _md(res.get("collapse"), digits=3),
              "", "Real errors (share of test-subject rows in each state; difference State_A - State_B in pp; natural "
              "configuration):", "", _md(res.get("real_collapse"), digits=3),
              "", "## F. Real errors", "", "(i) LOSO, partner in minus partner out (pp):", "",
              _md(res.get("real_loso")), "", "(ii) 5-fold CV, dataset means per state and shift (pp):", "",
              _md(res.get("real_cv"), digits=4), "", "## G. Realistic effects (effect x observed share)", "",
              _md(res.get("realistic"))]
    if timer_rows:
        L += ["", "## H. Stages", "", _md(pd.DataFrame(timer_rows))]
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return p
