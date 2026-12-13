"""
ProjectEEG v4.8 - preflight of the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, sections 3.2, 3.3 and 3.5).

Before the lock, the rules of plan 3.2 are recomputed on the imported files (stored data only: counts, label order,
amplitude, covariance rank, signal identity; never a classification result) and the result must equal the named lists of
CONFIG V48 'expected'; any other result stops the run (resolved only by a declared deviation). Rules, in this order:
  1. v4.7 data rules: at least 60 trials, both classes, at least 11 grid channels including C3, Cz and C4, and protocol C
     (evaluation.split_subject_trials, then online_alignment.causal_split: at least 20 evaluation trials and 5 per class
     after the calibration block); a dataset needs at least 10 subjects with a usable session (checked last).
  2. O2: a dataset whose median runs-test z (over its usable subject-sessions) is below -3 is reported apart.
  3. R2: median trial SD outside 0.1-500 uV excludes the subject-session; then, per dataset-session on what remains, a
     largest/smallest ratio above 50 means the dataset is not analysed.
  4. R3: every trial against every trial of the other subject-sessions of the dataset, all sessions together (common
     channels, shortest window, mean removed, unit norm): a pair with r > 0.99 excludes both subject-sessions, if both
     are still in after rules 1 and 3 (rules in order; a pair with an earlier-excluded partner is listed only).
  5. R4: a grid channel with SD below 1e-4 x the session's median channel SD.
  6. R5: rank of the mean trace-normalised covariance (inventory48.cov_rank) below the channel count.
  7. R6: a pair inside one subject-session with r > 0.99 excludes it if one trial is a calibration trial and the other a
     protocol C evaluation trial, or if r > 0.9999; other pairs are flagged.
  Trials above 5,000 uV are listed (flag only). The first rule a subject-session fails is its reason. The measures are
  those of the 4.8.0 inventory (inventory48 and build472 functions, called unchanged).
"""
import time

import numpy as np
import pandas as pd

import evaluation as ev
import online_alignment as oa
import inventory48 as I
import build472 as B
from order_audit import runs_test
from v48_settings import V48, analysed_datasets


def _log(msg):
    print(f" [preflight] {msg}", flush=True)


def blocks_from_record(rec):
    """{(dataset, session label): [items]} with session '1', '2' or the v4.7 label; items as inventory48.read_block takes
    them."""
    import build48
    out = {}
    for f in rec.get("files", []):
        kind = f["kind"]
        ses = "1" if kind == "session1" else ("2" if kind.startswith("session2") else f["session"])
        it = {"kind": kind, "path": build48.data_path(f["file"]), "subject": f["subject"] or None}
        out.setdefault((f["dataset"], ses), []).append(it)
    return out


def calibration_split(y):
    """(calibration trials, protocol C evaluation trials, ok, reason) of one subject-session (local indices)."""
    y = np.asarray(y)
    n = len(y)
    idx = np.arange(n)
    dummy = np.zeros((n, 1, 1), dtype=np.float32)
    _, _, _, _, tune, evl = ev.split_subject_trials(dummy, y, idx_sub=idx)
    ev_c, block_end, ok, reason = oa.causal_split(tune, evl, y)
    return np.asarray(tune), np.asarray(ev_c), bool(ok), reason


def rule1(y, ch):
    """(ok, reason) of the v4.7 data rules for one subject-session."""
    r = V48["rules"]
    n_grid, core = I.grid_info(ch)
    labels = set(int(v) for v in np.unique(y))
    if len(y) < int(r["min_trials"]):
        return False, f"rule 1: {len(y)} trials (< {r['min_trials']})"
    if labels != {0, 1}:
        return False, "rule 1: not both classes"
    if n_grid < int(r["min_grid_channels"]) or not core:
        return False, f"rule 1: {n_grid} grid channels" + ("" if core else ", C3/Cz/C4 missing")
    _, _, ok, reason = calibration_split(y)
    if not ok:
        return False, f"rule 1: protocol C ({reason})"
    return True, ""


def scan_pairs(M, owner, r_min, block):
    """Every pair of trials (upper triangle) with r > r_min: [(i, j, r)] (global indices)."""
    out = []
    n = len(M)
    for a in range(0, n, int(block)):
        b = min(n, a + int(block))
        S = M[a:b] @ M[a:].T
        rows, cols = np.nonzero(S > float(r_min))
        if len(rows):
            gi, gj = a + rows, a + cols
            keep = gj > gi
            for i, j, v in zip(gi[keep].tolist(), gj[keep].tolist(), S[rows[keep], cols[keep]].tolist()):
                out.append((i, j, float(v)))
        del S
    return out


def r2_out(median_sd):
    """R2 (rule 3), first part: the subject-session's median trial SD is outside the range of CONFIG V48."""
    r2 = V48["rules"]["r2"]
    return not (float(r2["min_median_sd"]) <= float(median_sd) <= float(r2["max_median_sd"]))


def split_pairs(pairs, owner, early, r3_min, r6_min):
    """Trial pairs of one dataset's scan -> ({unit: set of R3 partners}, {unit: [(trial i, trial j, r)] inside the unit,
    as indices into the scan}, [(i, j, r, acted on)] of the pairs between units above r3_min). A pair between units acts
    (R3) only when neither unit was excluded by an earlier rule (early[unit] True): plan 3.2, rules in order."""
    r3_hit, inside, r3_pairs = {}, {}, []
    for i, j, r in pairs:
        oi, oj = int(owner[i]), int(owner[j])
        if oi != oj:
            if r > r3_min:
                acted = not (early[oi] or early[oj])
                if acted:
                    r3_hit.setdefault(oi, set()).add(oj)
                    r3_hit.setdefault(oj, set()).add(oi)
                r3_pairs.append((i, j, r, acted))
        elif r > r6_min:
            inside.setdefault(oi, []).append((i, j, r))
    return r3_hit, inside, r3_pairs


def run_preflight(rec):
    """Returns {'subjects', 'datasets', 'pairs', 'spikes', 'check': DataFrames, 'ok': bool, 'decisions': {...}}."""
    t0 = time.perf_counter()
    R = V48["rules"]
    blocks = blocks_from_record(rec)
    order = list(I.V48I["candidates"]) + sorted({k[0] for k in blocks} - set(I.V48I["candidates"]))
    sub_rows, ds_rows, pair_rows, spike_rows = [], [], [], []
    for ds in order:
        keys = sorted([k for k in blocks if k[0] == ds], key=lambda k: (k[1] not in ("1",), k[1]))
        if not keys:
            continue
        units = []        # (session, subject, X as read, ch, y, row)
        for (d_, ses) in keys:
            its = blocks[(d_, ses)]
            Xs, Xr, y, g, ch, factor, _ = I.read_block(ds, ses, its)
            for s in sorted(int(v) for v in np.unique(g)):
                m = g == s
                Xm, ym = Xr[m], y[m]
                ok1, why1 = rule1(ym, ch)
                med = B.median_trial_sd(Xm)
                ratios = B.channel_sd_ratios(Xm)
                flat = [ch[i] for i in np.flatnonzero(ratios < float(R["r4_min_ratio"]))]
                eig_ratio, rank = I.cov_rank(Xm)
                peaks = np.max(np.abs(np.asarray(Xm, dtype=np.float64)), axis=(1, 2))
                big = np.flatnonzero(peaks > float(R["spike_uV"]))
                labels = set(int(v) for v in np.unique(ym))
                z = float(runs_test(ym)[2]) if labels <= {0, 1} and len(labels) == 2 else float("nan")
                tune, ev_c, okc, _ = calibration_split(ym) if labels == {0, 1} else (np.array([], int), np.array([], int), False, "")
                row = {"Dataset": ds, "Session": ses, "Subject": s, "Trials": int(len(ym)),
                       "Class0": int(np.sum(ym == 0)), "Class1": int(np.sum(ym == 1)), "Channels": len(ch),
                       "Grid_Channels": I.grid_info(ch)[0], "Rule1_Ok": ok1, "Rule1_Reason": why1,
                       "Median_SD_uV": med, "Flat_Channels": ",".join(flat), "Cov_Eig_Ratio": eig_ratio, "Cov_Rank": rank,
                       "Runs_z": z, "Calibration_Trials": int(len(tune)), "Eval_Trials": int(len(ev_c)),
                       "Block_Length": int(np.max(tune)) + 1 if len(tune) else 0,
                       "Trials_Above_Spike": int(len(big)), "Loader_Factor": factor}
                for t in big:
                    spike_rows.append({"Dataset": ds, "Session": ses, "Subject": s, "Trial": int(t), "Peak_uV": float(peaks[t]),
                                       "In_Calibration": bool(t in set(tune.tolist()))})
                units.append((ses, s, Xm, ch, ym, row, tune, ev_c))
            del Xs, Xr
        # R3 and R6: one scan over all sessions of the dataset (common channels, shortest window)
        common = [c for c in units[0][3] if all(c in u[3] for u in units[1:])]
        n_t = min(int(u[2].shape[2]) for u in units)
        n_all = sum(len(u[4]) for u in units)
        M = np.empty((n_all, len(common) * n_t), dtype=np.float32)
        owner, start, pos = np.empty(n_all, dtype=np.int64), [], 0
        for i, u in enumerate(units):
            M[pos:pos + len(u[4])] = B.unit_trials(u[2], [list(u[3]).index(c) for c in common], n_t)
            owner[pos:pos + len(u[4])] = i
            start.append(pos)
            pos += len(u[4])
        pairs = scan_pairs(M, owner, min(float(R["r3_r_min"]), float(R["r6_r_min"])), R["block"])
        del M
        # plan 3.2: the rules apply in this order, so R3 (rule 4) acts only between subject-sessions that rules 1 and 3
        # (R2 range) left in; a pair with an earlier-excluded partner is listed with Acted_On False
        early = [(not u[5]["Rule1_Ok"]) or r2_out(u[5]["Median_SD_uV"]) for u in units]
        r3_hit, inside, r3_pairs = split_pairs(pairs, owner, early, float(R["r3_r_min"]), float(R["r6_r_min"]))
        for i, j, r, acted in r3_pairs:
            oi, oj = int(owner[i]), int(owner[j])
            ui, uj = units[oi], units[oj]
            pair_rows.append({"Dataset": ds, "Kind": "R3", "Session_A": ui[0], "Subject_A": ui[1],
                              "Trial_A": i - start[oi], "Session_B": uj[0], "Subject_B": uj[1], "Trial_B": j - start[oj],
                              "r": r, "Label_A": int(ui[4][i - start[oi]]), "Label_B": int(uj[4][j - start[oj]]),
                              "Acted_On": acted})
        inside = {o: [(a - start[o], b - start[o], r) for a, b, r in v] for o, v in inside.items()}
        for i, u in enumerate(units):
            ses, s, Xm, ch, ym, row, tune, ev_c = u
            ins = inside.get(i, [])
            tset, eset = set(tune.tolist()), set(ev_c.tolist())
            cross = [(a, b, r) for a, b, r in ins if (a in tset and b in eset) or (b in tset and a in eset)]
            exact = [(a, b, r) for a, b, r in ins if r > float(R["r6_exact_r"])]
            for a, b, r in ins:
                pair_rows.append({"Dataset": ds, "Kind": "R6", "Session_A": ses, "Subject_A": s, "Trial_A": a, "Session_B": ses,
                                  "Subject_B": s, "Trial_B": b, "r": r, "Label_A": int(ym[a]), "Label_B": int(ym[b]),
                                  "Crosses_Calibration": (a, b, r) in cross})
            row.update({"R3_Partners": ";".join(f"{units[o][0]}/{units[o][1]}" for o in sorted(r3_hit.get(i, ()))),
                        "R6_Pairs": len(ins), "R6_Crossing": len(cross), "R6_Exact": len(exact)})
            # the first rule failed
            r2_bad = r2_out(row["Median_SD_uV"])
            reason, code = "", ""
            for c, bad, txt in (("rule 1", not row["Rule1_Ok"], row["Rule1_Reason"]),
                                ("R2", r2_bad, f"median trial SD {row['Median_SD_uV']:.1f} uV"),
                                ("R3", bool(r3_hit.get(i)), f"shares trials with {row['R3_Partners']}"),
                                ("R4", bool(row["Flat_Channels"]), f"dead channel {row['Flat_Channels']}"),
                                ("R5", row["Cov_Rank"] < row["Channels"], f"rank {row['Cov_Rank']} of {row['Channels']}"),
                                ("R6", bool(cross or exact), f"{len(cross)} pairs across the calibration block, {len(exact)} exact")):
                if bad:
                    code, reason = c, txt
                    break
            row.update({"Excluded_By": code, "Reason": reason, "R6_Flag": bool(ins) and not code})
            sub_rows.append(row)
        del units
        _log(f"{ds}: {sum(1 for r in sub_rows if r['Dataset'] == ds)} subject-sessions, {time.perf_counter() - t0:.0f} s")
    sdf = pd.DataFrame(sub_rows)
    # plan 3.3: a subject without a usable session 1 has no session 2 either (no session-1 labels to carry over; the
    # session-2 loader removes it and the two-session unit evaluates the subjects of session 1)
    s1_ok = {(r.Dataset, int(r.Subject)) for r in sdf.itertuples() if str(r.Session) == "1" and not r.Excluded_By}
    sdf["No_Usable_Session1"] = [str(r.Session) == "2" and (r.Dataset, int(r.Subject)) not in s1_ok for r in sdf.itertuples()]
    sdf["Usable"] = (sdf["Excluded_By"] == "") & ~sdf["No_Usable_Session1"]
    sdf["R6_Flag"] = sdf["R6_Flag"] & sdf["Usable"]
    # dataset decisions: R2 ratio (after the R2 subject exclusions), at least 10 usable subjects, O2, by design
    dec = {}
    for ds, d in sdf.groupby("Dataset", sort=False):
        reasons = []
        for ses, dd in d.groupby("Session"):
            kept = dd[(dd["Excluded_By"] == "") | (dd["Excluded_By"].isin(["R3", "R4", "R5", "R6"]))]
            kept = kept[kept["Rule1_Ok"]]
            vals = kept["Median_SD_uV"].to_numpy(dtype=float)
            vals = vals[(vals >= float(R["r2"]["min_median_sd"])) & (vals <= float(R["r2"]["max_median_sd"]))]
            ratio = float(vals.max() / vals.min()) if len(vals) and vals.min() > 0 else float("nan")
            ds_rows.append({"Dataset": ds, "Session": ses, "Subject_Sessions": int(len(dd)),
                            "Usable": int(dd["Usable"].sum()), "R2_Ratio": ratio,
                            "Median_Runs_z": float(np.nanmedian(dd["Runs_z"])) if dd["Runs_z"].notna().any() else float("nan")})
            if np.isfinite(ratio) and ratio > float(R["r2"]["max_ratio"]):
                reasons.append(f"R2 ratio {ratio:.1f} in session {ses}")
        usable = d[d["Usable"]]
        n_sub = usable["Subject"].nunique()
        if n_sub < int(R["min_subjects"]):
            reasons.append(f"{n_sub} subjects with a usable session (< {R['min_subjects']})")
        z = float(np.nanmedian(usable["Runs_z"])) if len(usable) and usable["Runs_z"].notna().any() else float("nan")
        if reasons:
            dec[ds] = ("not analysed", "; ".join(reasons))
        elif np.isfinite(z) and z < float(R["o2_min_median_z"]):
            dec[ds] = ("apart (O2)", f"median runs z {z:.2f}")
        elif ds in V48["apart"]:
            dec[ds] = ("apart (design)", V48["apart"][ds])
        elif ds in analysed_datasets():
            dec[ds] = ("analysed", "")
        else:
            dec[ds] = ("not in the plan", "")
    ddf = pd.DataFrame(ds_rows)
    ddf["Decision"] = ddf["Dataset"].map(lambda d: dec[d][0])
    ddf["Decision_Reason"] = ddf["Dataset"].map(lambda d: dec[d][1])
    sdf["Dataset_Decision"] = sdf["Dataset"].map(lambda d: dec[d][0])
    sdf["Dataset_Reason"] = sdf["Dataset"].map(lambda d: dec[d][1])
    check, ok = compare(sdf, pd.DataFrame(spike_rows), dec)
    _log(f"done in {(time.perf_counter() - t0) / 60:.1f} min: " + ("as expected" if ok else "DIFFERS from CONFIG V48 'expected'"))
    return {"subjects": sdf, "datasets": ddf, "pairs": pd.DataFrame(pair_rows), "spikes": pd.DataFrame(spike_rows),
            "check": check, "ok": ok, "decisions": dec}


def _first_sessions_v47():
    """{(dataset, subject): first session} of the v4.7 datasets (analysis47._first_sessions on the v4.7.2 manifest)."""
    import analysis47
    import build472
    return analysis47._first_sessions(build472.load_manifest(), V48["v47"])


def _v472_r3_inherited():
    """{(dataset, subject, session)} of the v4.7 datasets whose status in the v4.7.2 manifest is 'not usable' by R3."""
    import build472
    man = build472.load_manifest() or {}
    out = set()
    for ds in V48["v47"]:
        e = (man.get("datasets") or {}).get(ds) or {}
        for s, v in (e.get("subjects") or {}).items():
            for ses, r in ((v or {}).get("sessions") or {}).items():
                if (r or {}).get("status") != "usable" and "R3" in str((r or {}).get("reason", "")):
                    out.add((ds, str(int(s)), ses))
    return out


def compare(sdf, spikes, dec):
    """(check table, ok): every list of CONFIG V48 'expected' against what was found."""
    E = V48["expected"]
    live = [d for d, (k, _) in dec.items() if k != "not analysed"]
    rows = []

    def add(item, want, have):
        rows.append({"Item": item, "Expected": "; ".join(map(str, sorted(want, key=str))) or "none",
                     "Found": "; ".join(map(str, sorted(have, key=str))) or "none", "Ok": set(want) == set(have)})

    add("datasets not analysed", set(E["not_analysed"]), {d for d, (k, _) in dec.items() if k == "not analysed"})
    add("datasets apart by O2", set(E["apart_o2"]), {d for d, (k, _) in dec.items() if k == "apart (O2)"})
    s = sdf[sdf["Dataset"].isin(live)]
    add("subject-sessions excluded", {tuple(map(str, e)) for e in E["excluded"]},
        {(r.Dataset, str(r.Session), str(int(r.Subject)), r.Excluded_By) for r in s.itertuples() if r.Excluded_By})
    add("repeated-trial flags (R6, kept)", {tuple(map(str, e)) for e in E["r6_flags"]},
        {(r.Dataset, str(r.Session), str(int(r.Subject))) for r in s.itertuples() if r.R6_Flag})
    kept = {(r.Dataset, str(r.Session), int(r.Subject)) for r in s.itertuples() if r.Usable}
    sp = spikes if len(spikes) else pd.DataFrame(columns=["Dataset", "Session", "Subject", "Trial", "In_Calibration"])
    sp = sp[[(r.Dataset, str(r.Session), int(r.Subject)) in kept for r in sp.itertuples()]] if len(sp) else sp
    add("trials above 5,000 uV (kept subject-sessions)", {tuple(map(str, e)) for e in E["spike_trials"]},
        {(r.Dataset, str(r.Session), str(int(r.Subject)), str(int(r.Trial))) for r in sp.itertuples()})
    add("of them in a calibration block", {tuple(map(str, e)) for e in E["spike_in_calibration"]},
        {(r.Dataset, str(r.Session), str(int(r.Subject)), str(int(r.Trial))) for r in sp.itertuples() if r.In_Calibration})
    n_have = {f"{d}|{ses}": int(len(g)) for (d, ses), g in s[s["Usable"]].groupby(["Dataset", "Session"])}
    add("subjects per dataset-session", {f"{k}={v}" for k, v in E["n"].items()}, {f"{k}={v}" for k, v in n_have.items()})
    q1 = {}
    for d in live:
        if d in V48["v47"]:
            continue
        q1[d] = int(((s["Dataset"] == d) & (s["Session"].astype(str) == "1") & s["Usable"]).sum())
    try:
        first = _first_sessions_v47()
        for (d, _s) in first:
            if d in live:
                q1[d] = q1.get(d, 0) + 1
        add("v4.7 subjects whose first session is not ses-01", {tuple(map(str, e)) for e in E["q1_later_sessions"]},
            {(d, str(int(s_)), ses) for (d, s_), ses in first.items() if ses != "ses-01"})
        add("v4.7.2 subject-sessions not usable by amendment 1 R3 (manifest status, inherited)",
            {tuple(map(str, e)) for e in E["v472_r3_inherited"]}, _v472_r3_inherited())
    except Exception as ex:
        rows.append({"Item": "first sessions of the v4.7 datasets", "Expected": "computed", "Found": f"{type(ex).__name__}: {ex}",
                     "Ok": False})
    want_q1 = {f"{k}={v}" for k, v in E["q1_n"].items()}
    have_q1 = {f"{k}={v}" for k, v in q1.items() if k in E["q1_n"] or k in analysed_datasets()}
    add("Q1 subjects per dataset (first session)", want_q1, have_q1)
    df = pd.DataFrame(rows)
    return df, bool(df["Ok"].all())


def save(res, ctx=None):
    from stages import save_table
    for k, name in (("subjects", "V48_preflight_subjects"), ("datasets", "V48_preflight_datasets"),
                    ("pairs", "V48_preflight_pairs"), ("spikes", "V48_spike_trials"), ("check", "V48_preflight_check")):
        save_table(res[k], name, ctx)
