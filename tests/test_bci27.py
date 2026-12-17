"""Release 4.9.0: the leakage and unit-error study for the BCI Meeting 2027 (docs/LEAKAGE_PLAN_BCI27.md).

    python tests/test_bci27.py

Checks (synthetic data; the MNE band-pass filter is replaced by tests/fake_mne47.py; no network is trained):
- the plan, CONFIG BCI27 and build48.py are as frozen; the frozen check has every v4.8 row plus three; no module of an
  earlier release imports a 4.9.0 module;
- derive_cache = evaluation.prepare_global_covariance_cache: identical for the clean data, identical for data with an
  added copy of a subject (EA on and off), and equal up to float32 rounding for scaled subjects;
- C3 copies the first k = floor(0.25 n / 2) trials of each class in recording order; C2 changes the label of half of
  each class; the U factors; the U1 subject is a training subject; the seed rule of axis L and the 20 seed targets;
- the unit list: 672 units in the order of plan 10 (10 + 120 real errors, 60 axis U, 221 + 40 axis L, 221 C2) and
  451 without C2;
- zero-shot: a test subject's labels do not change its probabilities (stand-in networks and the real FBCSP / TS-LDA);
  each test subject is normalised on its own;
- the summaries: paired effects, equal-weight mean and its CI, collapse share against C0, the fallback decision;
- release 4.9.1: the fallback rule only on complete summaries, a loss of exactly 1 pp is small, realistic units row;
- release 4.9.2 (report layer): the real-errors shift only beside the natural EA setting (M2), collapse shares of the
  real errors (L2), thresholds on values rounded to 1e-9 pp (L3a), NaN collapse shares when a P1_SD or clamp share is
  missing (L3b), stale summary tables removed (L1), the git line and the C2 setting from their records (M1, L1);
- release 4.9.3 (review of 4.9.2):
  - D3: zero-shot with EA on AND off: a test subject's labels do not change its probabilities; isolation: in one
    evaluate() call with two test subjects A and B, scaling B by 1e6 and permuting B's labels leaves A's probabilities
    bit-identical, and predict() is never called with more than one subject (predict() itself normalises the trials it
    is given together, so batching two subjects would mix them; evaluate() never does this). In this file EEGNet and
    TSMNet are the stand-in networks; the same check with the real networks was run when 4.9.3 was built;
  - M2: the git line names later runs that were not committed and pushed or ran at another HEAD;
  - S3 "NaN TSMNet clamp share in the real-errors collapse table": FAILS if a missing clamp share is counted as "no
    collapse" (finite G2 share) instead of giving a NaN share and a NaN difference;
  - end to end on the synthetic project of run_synthetic_bci27 (stand-in networks; runs last, it changes the settings):
    - M1: in a locked folder with sentinel report, provenance, config, requirements and summary files, a stop by
      changed inputs, by a frozen-file difference and by a lock mismatch, with --bci27 and with --report-only, leaves
      every file of the results folder bit-identical (run.log apart), writes reports/BCI27_STOP_REPORT.md, writes no
      results zip and leaves no temporary provenance folder;
    - M2: clean first state + a later run on an uncommitted tree; clean first state + a later run at another HEAD;
      --report-only on an uncommitted tree shows the live state beside the recorded one and does not change
      logs/bci27_git.json;
    - D1: complete rows pass; one stray C2 row in a run without C2, one real-errors row with another EA setting (same
      number of rows), one NaN BAcc_Copied and one NaN BAcc_Rest on axis L are refused by completeness();
    - S1 "--bci27-skip-c2 given to --report-only although the last run computed C2": FAILS if the flag overrides the
      run record (C2 reported as not run, C2 missing from the summary, or exit 2);
    - S2 "C2 run interrupted after it started, then --report-only": FAILS if --report-only passes with a summary that
      lacks C2 while the run record says C2 was intended, if a stale summary table stays, or if --bci27
      --bci27-skip-c2 does not restore the summary without C2.
"""
import os
import re
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fake_mne47  # noqa: E402
fake_mne47.install()
import config  # noqa: E402

TMP = tempfile.mkdtemp(prefix="bci27_test_")
config.set_paths(results_root=os.path.join(TMP, "results"), data_root=os.path.join(TMP, "data"),
                 cache_root=os.path.join(TMP, "cache"))
import fake_dann  # noqa: E402
import fake_partb  # noqa: E402
fake_dann.install()
fake_partb.install()

import evaluation as ev  # noqa: E402
import bci27  # noqa: E402
import bci27_settings as bs  # noqa: E402
import run_bci27 as rb  # noqa: E402
import analysis_bci27 as an  # noqa: E402
from synthetic_data import make_subject_trials, CH_POOL  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def synth(n_sub=6, n_tr=40, n_t=320, seed=0):
    rng = np.random.default_rng(seed)
    Xs, ys, gs = [], [], []
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_tr, CH_POOL, n_t)
        Xs.append(X)
        ys.append(y)
        gs.append(np.full(n_tr, s, dtype=np.int64))
    X = bci27._car(np.concatenate(Xs))
    return X, np.concatenate(ys), np.concatenate(gs)


def same(a, b, rtol=0.0, atol=0.0):
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        return False
    return bool(np.allclose(a, b, rtol=rtol, atol=atol)) if (rtol or atol) else bool(np.array_equal(a, b))


def cache_equal(c1, c2, rtol=0.0, atol=0.0, keys=("broadband_covs", "fbcsp_covs_raw", "riem_covs_raw",
                                                     "fbcsp_covs_train_ea", "riem_log_train_ea")):
    ok = True
    for k in keys:
        ok &= same(c1[k], c2[k], rtol, atol)
    for k in ("full_subject_ea_cov", "full_subject_ea_ts"):
        ok &= sorted(c1[k]) == sorted(c2[k]) and all(same(c1[k][s], c2[k][s], rtol, atol) for s in c1[k])
    return bool(ok)


def test_frozen():
    print("frozen")
    ok, rows = bs.frozen_check()
    import v48_settings as v8
    _, r48 = v8.frozen_check()
    check(ok, "frozen check passes")
    check(len(rows) == len(r48) + 3, f"frozen rows: {len(rows)} = v4.8's {len(r48)} + 3")
    check(bs.plan_hash() == bs.FROZEN_PLAN_HASH, f"plan hash {bs.plan_hash()} as frozen")
    check(bs.settings_hash() == bs.FROZEN_BCI27_SETTINGS_HASH, f"CONFIG BCI27 {bs.settings_hash()} as frozen")
    code = os.path.join(os.path.dirname(HERE), "code")
    new = {"bci27", "bci27_settings", "run_bci27", "analysis_bci27"}
    bad = []
    for f in sorted(os.listdir(code)):
        if f.endswith(".py") and f[:-3] not in new and f != "main.py":
            src = open(os.path.join(code, f), encoding="utf-8").read()
            if re.search(r"^\s*(import|from)\s+(bci27|bci27_settings|run_bci27|analysis_bci27)\b", src, re.M):
                bad.append(f)
    check(not bad, f"no earlier module imports a 4.9.0 module {bad}")


def test_derive_cache():
    print("derive_cache = prepare_global_covariance_cache")
    X, y, g = synth()
    ch = list(CH_POOL)
    base = ev.prepare_global_covariance_cache(X, y, g, use_ea=True, dataset_name="t_base", ch_names=ch)
    d0 = bci27.derive_cache(base, np.arange(len(y)), np.ones(len(y)), g, use_ea=True)
    check(cache_equal(base, d0), "clean data: identical")
    # added copy of subject 2 (C1) and of its first 10 trials (C3), EA on and off
    for label, pos in (("full copy", np.arange(40)), ("partial copy", np.arange(10))):
        src = np.flatnonzero(g == 2)[pos]
        Xa = np.concatenate([X, X[src]])
        ya = np.concatenate([y, y[src]])
        ga = np.concatenate([g, np.full(len(src), 900002)])
        for ea in (True, False):
            ref = ev.prepare_global_covariance_cache(Xa, ya, ga, use_ea=ea, dataset_name=f"t_{label}_{ea}", ch_names=ch)
            dd = bci27.derive_cache(base, np.concatenate([np.arange(len(y)), src]), np.ones(len(ya)), ga, use_ea=ea)
            check(cache_equal(ref, dd), f"{label}, EA {'on' if ea else 'off'}: identical")
    # scaled subjects (U1 / U2 / U3 / reverse): equal up to float32 rounding. The reference recomputes the band
    # covariances from the scaled float32 trials, so it differs from the exact c^2 scaling by its own rounding; the
    # derived cache must stay within 1e-4 of the largest covariance and 5e-3 in the log-Euclidean features
    def close(a, b, k):
        a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
        d = float(np.max(np.abs(a - b)))
        return d <= (5e-3 if k == "riem_log_train_ea" else 1e-4 * float(np.max(np.abs(a))))
    for label, f in (("one subject x1e6", {3: 1e6}), ("five subjects x1e6", {s: 1e6 for s in range(1, 6)}),
                     ("all x1e3", {s: 1e3 for s in range(1, 7)}), ("one subject x1e-6", {6: 1e-6})):
        sc = np.array([f.get(int(s), 1.0) for s in g])
        Xs = bci27.scaled(X, sc)
        for ea in (True, False):
            ref = ev.prepare_global_covariance_cache(Xs, y, g, use_ea=ea, dataset_name=f"t_s_{label}_{ea}", ch_names=ch)
            dd = bci27.derive_cache(base, np.arange(len(y)), sc, g, use_ea=ea)
            ok = all(close(ref[k], dd[k], k) for k in ("broadband_covs", "fbcsp_covs_raw", "riem_covs_raw",
                                                       "fbcsp_covs_train_ea", "riem_log_train_ea"))
            ok &= all(np.allclose(ref["full_subject_ea_cov"][s_] * 1.0, dd["full_subject_ea_cov"][s_], rtol=1e-4,
                                  atol=1e-4 * float(np.max(np.abs(ref["full_subject_ea_cov"][s_]))))
                      for s_ in ref["full_subject_ea_cov"])
            check(ok, f"{label}, EA {'on' if ea else 'off'}: equal up to float32 rounding")
    # with EA the aligned features do not depend on a common factor: the derived cache is closer to the clean one
    # than the recomputed reference is
    c = np.full(len(y), 1e3)
    ref = ev.prepare_global_covariance_cache(bci27.scaled(X, c), y, g, use_ea=True, dataset_name="t_inv", ch_names=ch)
    dd = bci27.derive_cache(base, np.arange(len(y)), c, g, use_ea=True)
    d_ref = float(np.max(np.abs(ref["riem_log_train_ea"] - base["riem_log_train_ea"])))
    d_der = float(np.max(np.abs(dd["riem_log_train_ea"] - base["riem_log_train_ea"])))
    check(d_der <= d_ref, f"EA on, all x1e3: derived {d_der:.1e} from clean <= recomputed {d_ref:.1e}")
    return X, y, g, base


def test_conditions():
    print("conditions")
    y = np.array([0, 1] * 40 + [0] * 4)      # n 84: 44 of class 0, 40 of class 1
    cp, rp = bci27.c3_positions(y)
    k = int(np.floor(0.25 * 84 / 2))
    check(len(cp) == 2 * k and set(cp) == set(np.flatnonzero(y == 0)[:k]) | set(np.flatnonzero(y == 1)[:k]),
          f"C3: first k = {k} trials of each class")
    check(len(rp) == 84 - 2 * k and not set(cp) & set(rp), "C3: the other trials")
    y2 = bci27.c2_labels(y, 5)
    check(int((y2 != y).sum()) == 22 + 20 and np.array_equal(y2, bci27.c2_labels(y, 5)),
          "C2: half of each class changes label (deterministic)")
    check(abs(int((y2 == 1).sum()) - int((y == 1).sum())) <= 2, "C2: class sizes kept (within 2)")
    g = np.repeat(np.arange(1, 6), 4)
    tr, te = np.flatnonzero(g != 5), np.flatnonzero(g == 5)
    s = {c: bci27.u_scale(c, g, tr, te, 2) for c in ("C0", "U1", "U2", "U3", "REV")}
    check(np.all(s["C0"] == 1) and np.all(s["U1"][g == 2] == 1e6) and np.all(s["U1"][g != 2] == 1),
          "C0 and U1 factors")
    check(np.all(s["U2"][tr] == 1e6) and np.all(s["U2"][te] == 1), "U2: training x1e6, test x1")
    check(np.all(s["U3"] == 1e3) and np.all(s["REV"][te] == 1e-6) and np.all(s["REV"][tr] == 1), "U3 and reverse")
    subs = list(range(1, 30))
    picks = {bci27.u1_subject(subs, r, k) for r in range(3) for k in range(5)}
    check(picks <= set(subs) and bci27.u1_subject(subs, 1, 2) == bci27.u1_subject(subs, 1, 2), "U1 subject rule")
    check(rb.seed_targets(list(range(100, 184))) == [100, 121, 142, 162, 183], "seed targets of 84 subjects")
    check(rb.seed_targets(list(range(1, 25))) == [1, 7, 13, 18, 24], "seed targets of 24 subjects")


def fake_subs():
    return {ds: list(range(1, n + 1)) for ds, n in bs.BCI27["n"].items()}


def test_units():
    print("unit list")
    targets = {n: bci27.pair_members(n) for n in bs.BCI27["real"]["leak_sets"]}
    u = rb.units(fake_subs(), with_c2=True, targets=targets)
    kinds = [n.unit.split("_")[0] for n in u]
    cnt = {k: kinds.count(k) for k in ("RL", "RU", "U", "L", "C2")}
    check(cnt == {"RL": 10, "RU": 120, "U": 60, "L": 261, "C2": 221}, f"unit counts {cnt}")
    check(len(u) == 672 and len({x.unit for x in u}) == 672, "672 distinct units")
    order = [k for i, k in enumerate(kinds) if i == 0 or kinds[i - 1] != k]
    check(order == ["RL", "RU", "U", "L", "C2"], f"order {order}")
    first_l = [x.unit for x in u if x.unit.startswith("L_")]
    check(all(n.endswith("seed1") for n in first_l[:221]) and all(not n.endswith("seed1") for n in first_l[221:]),
          "axis L: every seed-1 unit before the extra seeds")
    check(len(rb.units(fake_subs(), with_c2=False, targets=targets)) == 451, "451 units without C2")
    check(targets == {"XEnvHybridGraz ses-01": [60, 61], "Dreyer2023": [13, 14], "Liu2024": [4, 5, 11, 15, 47, 49]},
          "real-errors targets")
    check(bci27.partners("Liu2024", 15) == [11] and bci27.partners("Dreyer2023", 13) == [14], "partners")


def test_zero_shot(X, y, g, base):
    print("zero-shot")
    tr = np.flatnonzero(g != 6)
    test = np.flatnonzero(g == 6)
    y_perm = y.copy()
    y_perm[test] = np.random.default_rng(1).permutation(y[test])
    ch = list(CH_POOL)
    bases = {True: base, False: ev.prepare_global_covariance_cache(X, y, g, use_ea=False, dataset_name="t_zs_off",
                                                                     ch_names=ch)}
    for ea in (True, False):        # release 4.9.3 (D3): EA off too (the main arm of axis U)
        for model in bci27.ALL_MODELS:
            ps = []
            for yy in (y, y_perm):
                fit = bci27.train(model, X, bases[ea], yy, g, tr, 11, ea)
                p, _, _ = bci27.predict(model, fit, X, bases[ea], test, ea)
                ps.append(np.asarray(p))
            check(np.array_equal(ps[0], ps[1]), f"{model}, EA {'on' if ea else 'off'}: test labels do not change the "
                  "probabilities")


def test_isolation_493():
    """D3 (release 4.9.3): two test subjects A and B in one evaluate() call (one fold): B scaled by 1e6 and its labels
    permuted leave A's probabilities bit-identical, EA on and off, every model; predict() sees one subject at a time."""
    print("isolation of test subjects (release 4.9.3)")
    X, y, g = synth()
    ch = list(CH_POOL)
    A, B = 5, 6
    tr = np.flatnonzero(~np.isin(g, [A, B]))
    orig = bci27.predict
    for ea in (True, False):
        got = {}
        for label in ("clean", "B corrupted"):
            Xs, ys = X, y
            if label == "B corrupted":
                Xs = X.copy()
                Xs[g == B] = (Xs[g == B].astype(np.float64) * 1e6).astype(X.dtype)
                ys = y.copy()
                ys[g == B] = np.random.default_rng(3).permutation(y[g == B])
            cc = ev.prepare_global_covariance_cache(Xs, ys, g, use_ea=ea, dataset_name=f"t_iso_{label}_{ea}",
                                                    ch_names=ch)
            seen = {}

            def spy(model, fitted, X_in, cc_, idx, use_ea, _seen=seen):
                p, c, m = orig(model, fitted, X_in, cc_, idx, use_ea)
                _seen[(model, tuple(sorted(set(int(v) for v in g[idx]))))] = np.asarray(p).copy()
                return p, c, m
            bci27.predict = spy
            try:
                bci27.evaluate({"Axis": "T"}, list(bci27.ALL_MODELS), {m: Xs for m in bci27.ALL_MODELS}, cc, ys, g, tr,
                               [A, B], 11, ea, [], [])
            finally:
                bci27.predict = orig
            got[label] = seen
        for m in bci27.ALL_MODELS:
            a, b = got["clean"].get((m, (A,))), got["B corrupted"].get((m, (A,)))
            check(a is not None and b is not None and np.array_equal(a, b),
                  f"{m}, EA {'on' if ea else 'off'}: subject B scaled x1e6 and relabelled leaves A bit-identical")
        multi = [k for d in got.values() for k in d if len(k[1]) > 1]
        check(not multi, f"EA {'on' if ea else 'off'}: predict() is called with one subject at a time ({multi[:2]})")


def make_rows(c1_eff, u2_eff_off, u2_constant_off):
    rows = []
    rng = np.random.default_rng(3)
    for ds_i, ds in enumerate(bs.BCI27["pool"]):
        for s in range(1, 11):
            for m in bci27.ALL_MODELS:
                b0 = 0.6 + 0.01 * rng.normal()
                for c, eff in (("C0", 0.0), ("C1", c1_eff + 0.01 * ds_i), ("C3", 0.01)):
                    rows.append({"Axis": "L", "Set": ds, "Condition": c, "EA": "natural", "Model": m, "Seed": 1,
                                 "Subject": s, "BAcc": b0 + eff, "Brier": 0.2, "P1_SD": 0.1, "BAcc_Copied": b0,
                                 "BAcc_Rest": b0, "Clamp_Share": 0.0 if m == bci27.M_TSM else np.nan})
                for ea in ("on", "off"):
                    for r in (1, 2):
                        u2 = u2_eff_off if ea == "off" else 0.0
                        sd2 = 0.0 if (ea == "off" and s <= u2_constant_off) else 0.1
                        for c, eff, sd in (("C0", 0.0, 0.1), ("U1", -0.003, 0.1), ("U2", u2, sd2)):
                            rows.append({"Axis": "U", "Set": ds, "Condition": c, "EA": ea, "Model": m, "Replicate": r,
                                         "Fold": 1, "Subject": s, "BAcc": b0 + eff, "Brier": 0.2, "P1_SD": sd,
                                         "Clamp_Share": 0.0 if m == bci27.M_TSM else np.nan})
    return pd.DataFrame(rows)


def test_summaries():
    print("summaries")
    res = an.run_analysis({"rows": make_rows(0.05, -0.2, 3)})
    s = res["summary"]
    c1 = s[(s["Axis"] == "L") & (s["Condition"] == "C1")]
    check(len(c1) == 4 and np.allclose(c1["Mean_pp"], 6.5), "axis L C1: equal-weight mean of the dataset means 6.5 pp")
    u2 = s[(s["Axis"] == "U") & (s["Condition"] == "U2") & (s["EA"] == "off")]
    check(np.allclose(u2["Mean_pp"], -20.0), "axis U U2 EA off: -20 pp")
    col = res["collapse"]
    x = col[(col["Axis"] == "U") & (col["Condition"] == "U2") & (col["EA"] == "off")]
    check(np.allclose(x["G1b_Share_minus_C0_pp"], 30.0), "collapse share U2 EA off: +30 pp against C0")
    check(res["decision"] == "report both axes", f"fallback, both large: {res['decision']}")
    res = an.run_analysis({"rows": make_rows(-0.01, -0.2, 0)})
    check(res["decision"] == "report axis U; axis L small", f"fallback, C1 mean 0.5 pp: {res['decision']}")
    res = an.run_analysis({"rows": make_rows(0.05, 0.0, 0)})
    check(res["decision"] == "report axis L; axis U small", f"fallback, no unit effect: {res['decision']}")
    res = an.run_analysis({"rows": make_rows(0.05, 0.0, 1)})
    check(res["decision"] == "report both axes", f"fallback, collapse in 1 of 10 subjects (10 pp): {res['decision']}")
    res = an.run_analysis({"rows": make_rows(-0.01, 0.0, 0)})
    check(res["decision"] == "audit only (both axes small)", f"fallback, both small: {res['decision']}")


def test_fallback_edges():
    """Release 4.9.1: the fallback rule decides only on complete summaries; a loss of exactly 1 pp is not 'more than
    1 pp'; the realistic table has the units row U2 x 11/48."""
    print("fallback edges, realistic units")
    K = len(bs.BCI27["pool"])

    def summary(c1, u):
        rows = [{"Axis": "L", "Model": m, "Condition": "C1", "EA": "natural", "K": K, "Mean_pp": c1}
                for m in bci27.ALL_MODELS]
        rows += [{"Axis": "U", "Model": m, "Condition": c, "EA": ea, "K": K, "Mean_pp": u}
                 for m in bci27.ALL_MODELS for c in ("U1", "U2") for ea in ("on", "off")]
        return pd.DataFrame(rows)

    def coll(v=0.0):
        return pd.DataFrame([{"Axis": "U", "Model": m, "Condition": c, "EA": ea, "G1b_Share_minus_C0_pp": v,
                              "G2_Share_minus_C0_pp": v if m == bci27.M_TSM else np.nan}
                             for m in bci27.ALL_MODELS for c in ("U1", "U2") for ea in ("on", "off")])

    _, d = an.fallback(summary(0.5, -1.0), coll())
    check(d == "audit only (both axes small)", f"loss of exactly 1 pp is small: {d}")
    _, d = an.fallback(summary(0.5, -1.01), coll())
    check(d == "report axis U; axis L small", f"loss of 1.01 pp is large: {d}")
    s = summary(0.5, -0.1)
    keep = ~((s["Axis"] == "U") & ~((s["Model"] == bci27.ALL_MODELS[0]) & (s["Condition"] == "U1") & (s["EA"] == "on")))
    _, d = an.fallback(s[keep], coll())
    check(d.startswith("not decided"), f"15 of 16 axis U rows missing: {d}")
    s = summary(0.5, -0.1)
    s.loc[s.index[-1], "Mean_pp"] = np.nan
    _, d = an.fallback(s, coll())
    check(d.startswith("not decided"), f"a non-finite axis U mean: {d}")
    s = summary(0.5, -0.1)
    s.loc[s.index[0], "K"] = K - 1
    _, d = an.fallback(s, coll())
    check(d.startswith("not decided"), f"axis L C1 over fewer datasets: {d}")
    _, d = an.fallback(summary(0.5, -0.1), coll().head(15))
    check(d.startswith("not decided"), f"a collapse row missing: {d}")
    _, d = an.fallback(summary(0.5, -0.1), coll(2.0))
    check(d == "report axis U; axis L small", f"collapse +2 pp: {d}")
    r = an.realistic(summary(0.5, -4.8), None, None)
    u = r[r["Kind"] == "units"]
    a, n = bs.BCI27["shares"][bs.BCI27["real"]["unit_set"]["name"]]
    check(len(u) == 2 * len(bci27.ALL_MODELS) and np.allclose(u["U2_Mean_pp"], -4.8) and
          np.allclose(u["U2_x_Share_pp"], -4.8 * a / n), f"realistic units: U2 x {a}/{n} per model and EA setting")


def _attempt(label, fn):
    """Runs one check group; an exception (for example a function that does not exist in an older release) is a
    failure of that group, not a crash of the test file."""
    try:
        fn()
    except Exception as e:
        check(False, f"{label}: {type(e).__name__}: {e}")


def test_report_layer_492():
    """Release 4.9.2 (Gemini review of 4.9.1, checked 16.12.2026): M2 the real-errors shift only beside the natural EA
    setting; L2 collapse shares of the real errors; L3a thresholds on values rounded to 1e-9 pp; L3b a missing P1_SD or
    clamp share gives a NaN share (not 'no collapse'); L1 stale summary tables removed; M1 the git line of the report
    from the record; L1 the run record of C2."""
    print("report layer (release 4.9.2)")
    K = len(bs.BCI27["pool"])
    unit = bs.BCI27["real"]["unit_set"]["name"]
    eps = 2.0 ** -52

    def summary(c1, u):
        rows = [{"Axis": "L", "Model": m, "Condition": "C1", "EA": "natural", "K": K, "Mean_pp": c1}
                for m in bci27.ALL_MODELS]
        rows += [{"Axis": "U", "Model": m, "Condition": c, "EA": ea, "K": K, "Mean_pp": u}
                 for m in bci27.ALL_MODELS for c in ("U1", "U2") for ea in ("on", "off")]
        return pd.DataFrame(rows)

    def coll(v=0.0):
        return pd.DataFrame([{"Axis": "U", "Model": m, "Condition": c, "EA": ea, "G1b_Share_minus_C0_pp": v,
                              "G2_Share_minus_C0_pp": v if m == bci27.M_TSM else np.nan}
                             for m in bci27.ALL_MODELS for c in ("U1", "U2") for ea in ("on", "off")])

    def m2():
        rcv = pd.DataFrame([{"Set": unit, "Model": m, "Subjects": "all", "Shift_pp": float(i + 1)}
                            for i, m in enumerate(bci27.ALL_MODELS)])
        r = an.realistic(summary(0.5, -4.8), None, rcv)
        u = r[r["Kind"] == "units"]
        nat = {bci27.M_FBCSP: "on", bci27.M_TS: "on", bci27.M_EEG: "on", bci27.M_TSM: "off"}
        ok = len(u) == 2 * len(bci27.ALL_MODELS) and "Real_EA" in u.columns
        for i, m in enumerate(bci27.ALL_MODELS):
            for ea in ("on", "off"):
                x = u[(u["Model"] == m) & (u["EA"] == ea)].iloc[0]
                want = float(i + 1) if ea == nat[m] else None
                got = x["Real_CV_Shift_pp"]
                ok &= (np.isnan(got) if want is None else got == want) and x["Real_EA"] == nat[m]
        check(bool(ok), "M2: the real-errors shift only in the row of the natural EA setting (Real_EA)")

    def l3a():
        _, d = an.fallback(summary(1.0 - eps, -0.1), coll())
        check(d == "report axis L; axis U small", f"L3a: |C1| = 1 - 2^-52 is 1 pp, not < 1 pp: {d}")
        _, d = an.fallback(summary(0.5, -1.0 - 2 * eps), coll())
        check(d == "audit only (both axes small)", f"L3a: a loss of 1 + 2^-51 pp is 1 pp, not more: {d}")
        v = 100.0 * (0.03 - 0.01)          # 1.9999999999999998 in floating point
        _, d = an.fallback(summary(0.5, -0.1), coll(v))
        check(v < 2.0 and d == "report axis U; axis L small", f"L3a: a collapse of 100 x (0.03 - 0.01) pp is 2 pp: {d}")

    def l3b():
        rows = []
        for m in bci27.ALL_MODELS:
            for c in ("C0", "U1", "U2"):
                for ea in ("on", "off"):
                    for s in range(1, 11):
                        rows.append({"Axis": "U", "Set": "Dreyer2023", "Condition": c, "EA": ea, "Model": m,
                                     "Seed": np.nan, "Replicate": 1, "Fold": 1, "Subject": s, "BAcc": 0.6,
                                     "P1_SD": 0.1, "Clamp_Share": 0.1 if m == bci27.M_TSM else np.nan})
        df = pd.DataFrame(rows)
        col = an.collapse(df)
        fine = np.isfinite(col["G1b_Share_minus_C0_pp"]).all()
        df.loc[(df["Condition"] == "U1") & (df["Model"] == bci27.M_FBCSP) & (df["EA"] == "off") &
               (df["Subject"] == 3), "P1_SD"] = np.nan
        col2 = an.collapse(df)
        x = col2[(col2["Condition"] == "U1") & (col2["Model"] == bci27.M_FBCSP) & (col2["EA"] == "off")]
        _, d = an.fallback(summary(0.5, -0.1), col2)
        check(bool(fine) and np.isnan(float(x["G1b_Share"].iloc[0])) and d.startswith("not decided"),
              f"L3b: a NaN P1_SD gives a NaN collapse share and no decision: {d}")
        df2 = pd.DataFrame(rows)
        df2.loc[(df2["Condition"] == "U2") & (df2["Model"] == bci27.M_TSM) & (df2["EA"] == "on"), "P1_SD"] = 1e-5
        x = an.collapse(df2)
        x = x[(x["Condition"] == "U2") & (x["Model"] == bci27.M_TSM) & (x["EA"] == "on")].iloc[0]
        check(abs(x["G1b_Share"] - 1.0) < 1e-12 and abs(x["G1b_Share_minus_C0_pp"] - 100.0) < 1e-9,
              "L3b: with every value finite the shares are unchanged (10 of 10 collapsed = +100 pp)")

    def l2():
        rows = []
        for m in bci27.ALL_MODELS:
            for st in ("raw", "corrected"):
                for rep in (1, 2):
                    for s, grp in ((37, "x1e6"), (38, "x1e6"), (74, "microvolt"), (75, "microvolt")):
                        bad = m == bci27.M_TSM and st == "raw" and grp == "microvolt"
                        rows.append({"Axis": "RU", "Set": unit, "Condition": st, "EA": "natural", "Model": m,
                                     "Seed": np.nan, "Replicate": rep, "Subject": s, "Group": grp, "BAcc": 0.5 if bad else 0.6,
                                     "P1_SD": 1e-5 if bad else 0.1,
                                     "Clamp_Share": (0.95 if bad else 0.1) if m == bci27.M_TSM else np.nan})
            for st in ("in", "out"):
                for t in (13, 14):
                    rows.append({"Axis": "RL", "Set": "Dreyer2023", "Condition": st, "EA": "natural", "Model": m,
                                 "Seed": 1, "Replicate": np.nan, "Subject": t, "Group": np.nan, "BAcc": 0.6,
                                 "P1_SD": 1e-4 if (st == "in" and t == 13) else 0.1,
                                 "Clamp_Share": 0.1 if m == bci27.M_TSM else np.nan})
        rc = an.real_collapse(pd.DataFrame(rows))
        t = rc[(rc["Set"] == unit) & (rc["Model"] == bci27.M_TSM)].set_index("Subjects")
        f = rc[(rc["Set"] == unit) & (rc["Model"] == bci27.M_FBCSP) & (rc["Subjects"] == "all")].iloc[0]
        rl = rc[(rc["Axis"] == "RL") & (rc["Model"] == bci27.M_EEG)].iloc[0]
        ok = (set(t.index) == {"all", "x1e6", "microvolt"} and t.loc["all", "State_A"] == "raw" and
              abs(t.loc["all", "G1b_Share_A"] - 0.5) < 1e-12 and abs(t.loc["all", "G1b_A_minus_B_pp"] - 50.0) < 1e-9 and
              abs(t.loc["microvolt", "G2_A_minus_B_pp"] - 100.0) < 1e-9 and abs(t.loc["x1e6", "G1b_A_minus_B_pp"]) < 1e-12
              and int(t.loc["all", "N_A"]) == 8 and np.isnan(f["G2_Share_A"]) and abs(f["G1b_A_minus_B_pp"]) < 1e-12
              and rl["State_A"] == "in" and abs(rl["G1b_A_minus_B_pp"] - 50.0) < 1e-9)
        check(bool(ok), "L2: collapse shares of the real errors (raw - corrected per group; in - out)")
        bad_rows = pd.DataFrame(rows)
        bad_rows.loc[bad_rows.index[0], "P1_SD"] = np.nan
        rc2 = an.real_collapse(bad_rows)
        first = bad_rows.iloc[0]
        x = rc2[(rc2["Set"] == first["Set"]) & (rc2["Model"] == first["Model"]) & (rc2["Subjects"] == "all")].iloc[0]
        check(np.isnan(x["G1b_Share_A"]) and np.isnan(x["G1b_A_minus_B_pp"]),
              "L2: a NaN P1_SD gives a NaN real-errors share")
        res = an.run_analysis({"rows": pd.DataFrame(rows)})
        check("real_collapse" in res and an.TABLE_NAMES.get("real_collapse") == "BCI27_real_collapse",
              "L2: run_analysis returns the real-errors collapse table (BCI27_real_collapse)")

    def l1_stale():
        os.makedirs(config.PATHS["tables"], exist_ok=True)
        for n in ("BCI27_summary", "BCI27_fallback", "BCI27_rows"):
            pd.DataFrame({"a": [1]}).to_csv(os.path.join(config.PATHS["tables"], f"{n}.csv"), index=False)
        gone = an.remove_stale_tables()
        left = os.path.exists(os.path.join(config.PATHS["tables"], "BCI27_rows.csv"))
        check(set(gone) == {"BCI27_summary", "BCI27_fallback"} and left and not any(
            os.path.exists(os.path.join(config.PATHS["tables"], f"{n}.csv")) for n in ("BCI27_summary", "BCI27_fallback")),
            f"L1: stale summary tables deleted, the rows table kept ({gone})")

    def m1_l1_records():
        t_ok = rb.git_text({"head": "abc", "ok": True})
        t_skip = rb.git_text({"head": "abc", "ok": False, "skipped": True, "reason": "not pushed"})
        check(t_ok == "HEAD abc; committed and pushed" and t_skip.startswith("HEAD abc; NOT verified")
              and "not recorded" in rb.git_text(None), "M1: git line from the record (pushed / NOT verified / none)")
        rb.write_run_record(True)
        a = rb.load_run_record()
        rb.write_run_record(False)
        b = rb.load_run_record()
        with open(rb.run_record_path(), "w", encoding="utf-8") as fh:
            fh.write("{broken")
        c = rb.load_run_record()
        check(a["skip_c2"] is True and b["skip_c2"] is False and c is None,
              "L1: run record of C2 written and read back; a broken record is ignored")
        os.remove(rb.run_record_path())

    for label, fn in (("M2", m2), ("L3a", l3a), ("L3b", l3b), ("L2", l2), ("L1 stale", l1_stale),
                      ("M1/L1 records", m1_l1_records)):
        _attempt(label, fn)


def test_git_text_and_s3_493():
    """M2 (release 4.9.3) on records, and S3: a NaN TSMNet clamp share in the real-errors collapse table."""
    print("git text with later runs; S3 (release 4.9.3)")
    first = {"head": "aaa", "ok": True, "reason": ""}
    t_dirty = rb.git_text(dict(first, later=[{"head": "aaa", "ok": False, "reason": "1 file(s) not committed"}]))
    t_moved = rb.git_text(dict(first, later=[{"head": "bbb", "ok": True, "reason": ""}]))
    t_same = rb.git_text(dict(first, later=[{"head": "aaa", "ok": True, "reason": ""}]))
    check("LATER RUNS (1)" in t_dirty and "NOT committed and pushed" in t_dirty and "1 file(s) not committed" in t_dirty,
          f"M2: a later run on an uncommitted tree is named: {t_dirty}")
    check("LATER RUNS (1)" in t_moved and "another HEAD (bbb)" in t_moved, f"M2: a later run at another HEAD: {t_moved}")
    check("same HEAD, committed and pushed" in t_same and "LATER" not in t_same, f"M2: clean later runs: {t_same}")
    check(rb.git_text(first) == "HEAD aaa; committed and pushed", "M2: no later run: as before")
    unit = bs.BCI27["real"]["unit_set"]["name"]
    rows = []
    for st in ("raw", "corrected"):
        for s_, grp in ((37, "x1e6"), (74, "microvolt")):
            for m in bci27.ALL_MODELS:
                rows.append({"Axis": "RU", "Set": unit, "Condition": st, "EA": "natural", "Model": m, "Seed": np.nan,
                             "Replicate": 1, "Subject": s_, "Group": grp, "BAcc": 0.6, "P1_SD": 0.1,
                             "Clamp_Share": (np.nan if (st == "raw" and s_ == 74) else 0.1) if m == bci27.M_TSM
                             else np.nan})
    rc = an.real_collapse(pd.DataFrame(rows))
    t = rc[(rc["Model"] == bci27.M_TSM) & (rc["Subjects"] == "all")].iloc[0]
    check(np.isnan(t["G2_Share_A"]) and np.isnan(t["G2_A_minus_B_pp"]) and np.isfinite(t["G2_Share_B"]) and
          np.isfinite(t["G1b_A_minus_B_pp"]), "S3: a NaN TSMNet clamp share gives a NaN G2 share and difference, "
          "the G1b share stays finite")


def test_locked_folder_493():
    """End to end (release 4.9.3): M1, M2, D1, S1, S2 on the synthetic project of run_synthetic_bci27 (stand-in
    networks). Runs last: the harness changes the study settings for its small synthetic pool."""
    print("locked results folder, git states, strict completeness, S1, S2 (release 4.9.3, end to end)")
    import hashlib
    import json
    import run_synthetic_bci27 as h
    import main as entry
    tmp = tempfile.mkdtemp(prefix="bci27_t493_")
    # a private temporary folder for this test, so that a held provenance folder of another process (for example
    # run_synthetic_bci27 running at the same time) is not counted
    tmp_root = os.path.join(tmp, "systemp")
    os.makedirs(tmp_root)
    old_tempdir, tempfile.tempdir = tempfile.tempdir, tmp_root
    real_git_state, real_frozen = rb.git_state, rb.frozen_check
    try:
        v48, v47, ck, mh = h.build(tmp)
        h.patch(ck, mh)
        data, res = os.path.join(tmp, "run", "data"), os.path.join(tmp, "run", "results_bci2027")
        run_dir = os.path.dirname(res)
        base = ["--data-dir", data, "--results-dir", res, "--workers", "1", "--no-zip"]
        check(entry.main(base + ["--bci27-import", v48, "--bci27-import", v47]) == 0, "e2e: import")
        check(entry.main(base + ["--bci27", "--bci27-skip-c2", "--bci27-skip-git-check"]) == 0,
              "e2e: run without C2 (locked folder from here on)")
        tab = os.path.join(res, "tables")
        rows = pd.read_csv(os.path.join(tab, "BCI27_rows.csv"))
        # ---- D1 on the rows of the run
        subs, targets = rb.pool_subjects(), rb.real_targets()
        ul = rb.units(subs, with_c2=False, targets=targets)
        ok, _ = rb.completeness({"rows": rows}, {}, ul, subs, targets=targets)
        check(ok, "D1: the complete rows pass")
        stray = rows[(rows["Axis"] == "L") & (rows["Condition"] == "C1")].head(1).copy()
        stray["Condition"] = "C2"
        variants = {"one stray C2 row in a run without C2": pd.concat([rows, stray], ignore_index=True)}
        d = rows.copy()
        d.loc[d.index[(d["Axis"] == "RL")][0], "EA"] = "on"     # same number of rows: only the composition check sees it
        variants["one real-errors row with EA 'on' instead of 'natural'"] = d
        for col in ("BAcc_Copied", "BAcc_Rest"):
            d = rows.copy()
            d.loc[d.index[(d["Axis"] == "L")][0], col] = np.nan
            variants[f"one NaN {col} on axis L"] = d
        for label, d in variants.items():
            ok, _ = rb.completeness({"rows": d}, {}, ul, subs, targets=targets)
            check(not ok, f"D1: refused: {label}")

        # ---- M1: sentinels, then stops by inputs, frozen check and lock, with --bci27 and --report-only
        def snapshot():
            out = {}
            for d, _, fs in os.walk(res):
                for f in fs:
                    rel = os.path.relpath(os.path.join(d, f), res).replace(os.sep, "/")
                    if rel in ("logs/run.log", "logs/warnings.log", "reports/BCI27_STOP_REPORT.md"):
                        continue
                    with open(os.path.join(d, f), "rb") as fh:
                        out[rel] = hashlib.sha256(fh.read()).hexdigest()
            return out
        sentinels = {os.path.join(res, "reports", "BCI27_REPORT.md"): None,
                     os.path.join(res, "logs", "provenance.json"): None,
                     os.path.join(res, "logs", "config_used.json"): None,
                     os.path.join(res, "logs", "requirements_used.txt"): None,
                     os.path.join(tab, "BCI27_summary.csv"): None}
        for p_ in sentinels:
            with open(p_, "rb") as fh:
                sentinels[p_] = fh.read()
            with open(p_, "wb") as fh:
                fh.write(b"SENTINEL " + os.path.basename(p_).encode() + b"\n")
        snap = snapshot()
        ck_file = rb._rel_to_data(next(iter(bs.BCI27["checkpoints"].values()))["file"])     # an imported input
        stop_rep = os.path.join(res, "reports", "BCI27_STOP_REPORT.md")

        def changed_inputs():
            with open(ck_file, "rb") as fh:
                keep = fh.read()
            with open(ck_file, "ab") as fh:
                fh.write(b"x")

            def undo():
                with open(ck_file, "wb") as fh_:
                    fh_.write(keep)
            return undo

        def frozen_difference():
            def fake():
                ok_, rows_ = real_frozen()
                n0, a0, _ = rows_[0]
                return False, [(n0, a0, "0" * 12)] + list(rows_[1:])
            rb.frozen_check = fake
            return lambda: setattr(rb, "frozen_check", real_frozen)

        def lock_mismatch():
            def _extra_unit_dependency():     # enters run_bci27.deps(), so every unit key differs from the lock
                return 4.93
            _extra_unit_dependency.__module__ = "bci27"
            bci27._extra_unit_dependency = _extra_unit_dependency
            return lambda: delattr(bci27, "_extra_unit_dependency")

        for trig_name, trig in (("changed inputs", changed_inputs), ("frozen-file difference", frozen_difference),
                                ("lock mismatch", lock_mismatch)):
            for flags in (["--bci27", "--bci27-skip-c2"], ["--bci27", "--report-only"]):
                if os.path.exists(stop_rep):
                    os.remove(stop_rep)
                undo = trig()
                try:
                    rc = entry.main(base + flags)
                finally:
                    undo()
                txt = ""
                if os.path.exists(stop_rep):
                    with open(stop_rep, encoding="utf-8") as fh:
                        txt = fh.read()
                check(rc == 2 and snapshot() == snap and "STOP in a locked results folder" in txt and "- stop:" in txt
                      and not os.path.exists(os.path.join(res, "logs", "provenance_report_only.json")),
                      f"M1: {trig_name}, {' '.join(flags)}: exit 2, every file unchanged, stop report written")
        zips_before = sorted(f for f in os.listdir(run_dir) if f.endswith(".zip"))
        undo = lock_mismatch()
        try:
            rc = entry.main([a for a in base if a != "--no-zip"] + ["--bci27", "--bci27-skip-c2"])
        finally:
            undo()
        check(rc == 2 and sorted(f for f in os.listdir(run_dir) if f.endswith(".zip")) == zips_before
              and snapshot() == snap, "M1: a stop without --no-zip writes no results zip")
        held = sorted(os.listdir(tmp_root))
        check(held == [], f"M1: no temporary folder left ({held})")
        for p_, b in sentinels.items():
            with open(p_, "wb") as fh:
                fh.write(b)
        check(entry.main(base + ["--bci27", "--report-only"]) == 0 and
              os.path.exists(os.path.join(res, "logs", "provenance_report_only.json")),
              "M1: --report-only after the gates passes; its provenance goes to logs/provenance_report_only.json")

        # ---- M2: git states of later runs and of --report-only (git_state replaced; read only)
        gpath = rb.git_record_path()

        def first_clean(head):
            with open(gpath, "w", encoding="utf-8") as fh:
                json.dump({"head": head, "ok": True, "reason": "", "skipped": False}, fh)

        def git_line():
            with open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8") as fh:
                return [ln for ln in fh.read().splitlines() if ln.startswith("- git")]
        first_clean("aaa111")
        rb.git_state = lambda: {"ok": False, "head": "aaa111", "reason": "1 file(s) under code/ or docs/ not committed"}
        rc = entry.main(base + ["--bci27", "--bci27-skip-c2"])
        gl = git_line()
        check(rc == 0 and any("LATER RUNS (1)" in ln and "NOT committed and pushed" in ln for ln in gl),
              f"M2: clean first state + later run on an uncommitted tree is named: {gl}")
        first_clean("aaa111")
        rb.git_state = lambda: {"ok": True, "head": "bbb222", "reason": ""}
        rc = entry.main(base + ["--bci27", "--bci27-skip-c2"])
        gl = git_line()
        check(rc == 0 and any("another HEAD (bbb222)" in ln for ln in gl),
              f"M2: clean first state + later run at another HEAD is named: {gl}")
        with open(gpath, "rb") as fh:
            g_before = fh.read()
        rb.git_state = lambda: {"ok": False, "head": "ccc333", "reason": "2 file(s) under code/ not committed"}
        rc = entry.main(base + ["--bci27", "--report-only"])
        gl = git_line()
        with open(gpath, "rb") as fh:
            g_after = fh.read()
        check(rc == 0 and g_after == g_before and any(ln.startswith("- git now") and "HEAD ccc333" in ln and
                                                      "not committed" in ln for ln in gl)
              and any("as recorded by the run" in ln for ln in gl),
              f"M2: --report-only on an uncommitted tree: live state beside the record, record unchanged: {gl}")
        rb.git_state = real_git_state

        # ---- S2: C2 run interrupted after it started (run record written, no C2 unit), then --report-only
        p_summ = os.path.join(tab, "BCI27_summary.csv")
        rb.write_run_record(False)
        rc = entry.main(base + ["--bci27", "--report-only"])
        with open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8") as fh:
            rep = fh.read()
        check(rc == 2 and "incomplete (plan section 10)" in rep and not os.path.exists(p_summ),
              "S2: --report-only after an interrupted C2 run: incomplete, exit 2, no stale summary")
        rc = entry.main(base + ["--bci27", "--bci27-skip-c2", "--bci27-skip-git-check"])
        check(rc == 0 and os.path.exists(p_summ), "S2: --bci27 --bci27-skip-c2 restores the summary without C2")

        # ---- S1: --report-only with --bci27-skip-c2 although the last run computed C2
        check(entry.main(base + ["--bci27", "--bci27-skip-git-check"]) == 0, "S1: C2 computed")
        rc = entry.main(base + ["--bci27", "--report-only", "--bci27-skip-c2"])
        with open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8") as fh:
            rep = fh.read()
        summ = pd.read_csv(p_summ)
        check(rc == 0 and "c2: run (last block) (as recorded by the last run" in rep and "C2" in set(summ["Condition"]),
              "S1: the run record decides over a contradicting --bci27-skip-c2 (C2 reported and summarised)")
    finally:
        tempfile.tempdir = old_tempdir
        rb.git_state, rb.frozen_check = real_git_state, real_frozen
        if hasattr(bci27, "_extra_unit_dependency"):
            delattr(bci27, "_extra_unit_dependency")
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_frozen()
    X, y, g, base = test_derive_cache()
    test_conditions()
    test_units()
    test_zero_shot(X, y, g, base)
    test_summaries()
    test_fallback_edges()
    test_report_layer_492()
    test_isolation_493()
    test_git_text_and_s3_493()
    test_locked_folder_493()        # last: changes the study settings for the synthetic pool
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
