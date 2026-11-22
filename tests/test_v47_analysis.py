"""v4.7 settings, the session path of the unit and the analysis rules (code/v47_settings.py, unit47.py, run47.py,
analysis47.py, build47.protocol_c_check) on synthetic and hand-made values.

    python tests/test_v47_analysis.py

1. Settings: the frozen check is the v4.6 check plus plan, settings and unit46.py; replicates 1-3 are CONFIG['V43']
   ['replicates'] and 4-10 follow the plan's formula; arms, system members and comparator are the v4.6 ones.
2. build47.protocol_c_check (data environment, no torch) gives exactly the split of evaluation.split_subject_trials and
   online_alignment.causal_split on 3000 label sequences (random, blocked, short, unbalanced).
3. unit47's session path equals v4.6's session-1 path: on synthetic data (stand-in networks) the probabilities of FBCSP,
   TS-LDA, EEGNet-DANN, the comparator (cross_session.subject_probabilities) and TSMNet (partb.tsm_member_probs) for
   session 1 are equal, array for array, to unit47.classic_deep_probs and unit47.tsm_probs.
4. Subject values: mean over replicates within a session, then over sessions (equal weights); H1 is a non-inferiority
   test (shift +0.5, p as stats.signflip_test); fixed sequence; fewer than 2 datasets; harm shares after rounding;
   sensitivity with Hybrid and Hybrid-online split.
5. Completeness gate: a missing replicate, a NaN Brier score, a missing subject, an eigenvalue below 0.9e-4 each fail it.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def test_settings():
    import v47_settings as v7
    import v46_settings as v6
    import cross_session as cs
    from v47_settings import V47
    if v7.FROZEN_SETTINGS_HASH != "PENDING":
        assert v7.settings_hash() == v7.FROZEN_SETTINGS_HASH, (v7.settings_hash(), v7.FROZEN_SETTINGS_HASH)
        assert v7.plan_hash() == v7.FROZEN_PLAN_HASH, (v7.plan_hash(), v7.FROZEN_PLAN_HASH)
    ok6, rows6 = v6.frozen_check()
    ok7, rows7 = v7.frozen_check()
    assert rows7[:len(rows6)] == list(rows6) and len(rows7) == len(rows6) + 3, rows7[len(rows6):]
    assert rows7[-1][0].startswith("unit46.py") and rows7[-1][1] == rows7[-1][2], rows7[-1]
    reps = V47["replicates"]
    assert len(reps) == 10 and reps[:3] == config.CONFIG["V43"]["replicates"][:3]
    assert reps[3] == {"partition_seed": 303, "seed_base": 3042} and reps[9] == {"partition_seed": 909, "seed_base": 9042}
    assert tuple(V47["arms"]) == tuple(cs.ARMS_S1) == tuple(v6.V46["benchmark_arms"])
    assert V47["system"] == v6.V46["system"] and V47["comparator"] == v6.V46["comparator"]
    assert V47["comparator"]["name"] == cs.M_ENS and V47["models"] == v6.V46["models"]
    assert V47["tests"]["H1"]["shift_pp"] == 0.5 and V47["tests"]["n_flips"] == 100000
    assert (V47["tests"]["H1"]["seed"], V47["tests"]["H2"]["seed"]) == (4701, 4702)
    print(" 1. settings: frozen check = v4.6 rows + 3; replicates, arms, system and comparator as planned")


def test_protocol_c():
    import evaluation as ev
    import online_alignment as oa
    import build47
    rng = np.random.default_rng(5)
    n_diff = 0
    for k in range(3000):
        n = int(rng.integers(3, 140))
        kind = k % 4
        if kind == 0:
            y = rng.integers(0, 2, n)
        elif kind == 1:
            b = int(rng.integers(1, 25))
            y = np.array([(i // b) % 2 for i in range(n)])
        elif kind == 2:
            y = (rng.random(n) < rng.uniform(0.05, 0.3)).astype(int)
        else:
            y = np.sort(rng.integers(0, 2, n))
        idx = np.arange(n) + 1000
        _, _, _, _, tune, evg = ev.split_subject_trials(np.zeros(n), y, idx_sub=idx)
        ok_ref = False
        if len(tune):
            yy = np.zeros(1000 + n, int)
            yy[1000:] = y
            ev_c, block_end, ok_ref, _ = oa.causal_split(tune, evg, yy)
        ok, rec = build47.protocol_c_check(y)
        if ok != bool(ok_ref) or (ok and rec["n_eval"] != len(ev_c)) or (len(tune) and rec["block_end"] != block_end - 1000):
            n_diff += 1
    assert n_diff == 0, n_diff
    print(" 2. protocol C check of the build equals split_subject_trials + causal_split (3000 label sequences)")


def _synthetic_unit():
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    tmp = tempfile.mkdtemp(prefix="pe_v47_unit_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(47)
    X1, y1, g1, X2, y2, g2 = [], [], [], [], [], []
    for s in range(1, 9):
        for sess, (XX, yy, gg) in enumerate(((X1, y1, g1), (X2, y2, g2))):
            X, y = make_subject_trials(rng, 60, CH_POOL, 400, effect=0.5, shift=0.1 * s)
            p = rng.permutation(60)
            XX.append(X[p] * np.float32(1 + 0.2 * sess))
            yy.append(y[p])
            gg.extend([s] * 60)
    return (np.concatenate(X1), np.concatenate(y1), np.array(g1), np.concatenate(X2), np.concatenate(y2), np.array(g2),
            CH_POOL)


def test_unit_session_path():
    import evaluation as ev
    import cross_session as cs
    import partb
    import unit47
    from dev_evaluation import run_frozen_evaluation
    from v45b_settings import V45B
    X1, y1, g1, X2, y2, g2, ch = _synthetic_unit()
    res, rec = run_frozen_evaluation(X1, y1, g1, "SynthV47", ch, None)
    X2c = ev.ensure_microvolt_scale(X2)
    X2c = X2c - np.mean(X2c, axis=1, keepdims=True)
    cc2 = ev.prepare_global_covariance_cache(X2c, y2, g2, use_ea=True, dataset_name="SynthV47_s2", ch_names=ch)
    n1 = len(y1)
    cc = cs.extended_cache(rec.cov_cache, cc2)
    X_ext = np.concatenate([rec.X_car, X2c.astype(rec.X_car.dtype)])
    y_ext = np.concatenate([y1, y2])
    subjects = sorted({(k[0], k[2]) for k in rec.subj if k[1] == config.M_FBCSP})
    p = int(V45B["tsmnet"]["n_bimap"])
    n_cmp, worst = 0, 0.0
    for fold in sorted({f for f, _ in subjects}):
        dm_t = partb.fit_tsmnet(rec.X_car, y1, g1, rec.train_idx[fold], 42 + fold)
        subs = [s for f, s in subjects if f == fold]
        Z = dm_t.model.spd_matrices(X_ext)
        Z1 = np.full((n1, p, p), np.nan)
        need = np.concatenate([np.flatnonzero(rec.groups == s) for s in subs])
        Z1[need] = dm_t.model.spd_matrices(rec.X_car[need])
        for sub in subs:
            all2 = n1 + np.flatnonzero(g2 == sub)
            probs, info = cs.subject_probabilities(rec, cc, X_ext, y_ext, n1, fold, sub, all2)
            sp = partb.subject_split(rec, y_ext, fold, sub, all2)
            tsm = partb.tsm_member_probs(dm_t, Z, sp)
            sp7 = unit47.subject_split(rec, y1, fold, sub)
            assert sp7["ok"] == info["Included_S1"] and sp7["ok"]
            mine = unit47.classic_deep_probs(rec, rec.cov_cache, rec.X_car, y1, fold, sub, sp7)
            mine_t = unit47.tsm_probs(dm_t, Z1, sp7)
            ref = {(m, a): v for (s, m, a), v in probs.items() if s == 1}
            assert set(mine) == set(ref), (set(mine) ^ set(ref))
            for k, v in ref.items():
                assert np.array_equal(mine[k], v), (k, float(np.max(np.abs(mine[k] - v))))
                n_cmp += 1
            for a in cs.ARMS_S1:
                worst = max(worst, float(np.max(np.abs(mine_t[a] - tsm[(1, a)]))))
                n_cmp += 1
    assert worst == 0.0, worst
    print(f" 3. unit47 session path equals v4.6's session-1 path ({n_cmp} probability arrays, all equal)")


def _arms(values, n_rep=3):
    """values: {(dataset, subject, session): (d1, d2)} -> arms rows of the system and the comparator for n_rep replicates."""
    import analysis47 as an
    rows = []
    for (ds, s, ses), (d1, d2) in values.items():
        for r in range(1, n_rep + 1):
            jit = 0.001 * (r - 2)
            ft = 0.70 + jit
            zc = ft + d1 / 100.0
            zs = zc - d2 / 100.0
            for m in an.SYSTEMS:
                for arm, b in (("ZS_Static", zs), ("ZS_CTTEA", zc), ("FT_New", ft)):
                    rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Subject": s, "Model": m, "Arm": arm,
                                 "BAcc": b, "Brier": 0.2})
    return pd.DataFrame(rows)


def test_analysis():
    import analysis47 as an
    import stats as st
    rng = np.random.default_rng(3)
    vals = {}
    for k, ds in enumerate(["XEnvGraz", "XEnvHybridGraz", "Ma2022"]):
        subs = range(37, 52) if ds == "XEnvHybridGraz" else range(1, 16)
        subs = list(subs) + ([74, 75, 76] if ds == "XEnvHybridGraz" else [])
        for s in subs:
            for j, ses in enumerate(["ses-01", "ses-02"] + (["ses-03"] if ds == "Ma2022" else [])):
                d1 = -0.3 + 0.2 * rng.standard_normal()
                vals[(ds, s, ses)] = (d1, d1 + 1.0)
    arms = _arms(vals)
    sv_ses = an.session_table(arms)
    sv = an.subject_table(sv_ses)
    # subject value = mean over sessions of the replicate means
    for ds, s in (("Ma2022", 4), ("XEnvGraz", 9)):
        sess = [k for k in vals if k[0] == ds and k[1] == s]
        want = np.mean([vals[k][0] for k in sess])
        got = float(sv[(sv["Dataset"] == ds) & (sv["Subject"] == s) & (sv["Model"] == an.SYSTEM)]["D1"].iloc[0])
        assert abs(got - want) < 1e-9, (got, want)
    man = {"included": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"], "test_set": ["XEnvGraz", "XEnvHybridGraz", "Ma2022"]}
    tests, td = an.confirmatory_tests(sv, man["test_set"])
    r1, r2 = tests.iloc[0], tests.iloc[1]
    arrays = [sv[(sv["Model"] == an.SYSTEM) & (sv["Dataset"] == d)]["D1"].to_numpy() for d in man["test_set"]]
    est = float(np.mean([a.mean() for a in arrays]))
    assert abs(r1["Estimate_pp"] - est) < 1e-12 and r1["Decision"] == "rejected", r1
    sf = st.signflip_test([a + 0.5 for a in arrays], "dataset", n_flips=100000, seed=4701)
    assert abs(sf["p_one_sided"] - r1["p_one_sided"]) < 1e-15 and r2["Decision"] in ("rejected", "not rejected")
    # H1 not rejected -> H2 not tested; fewer than 2 datasets
    arms_b = _arms({k: (v[0] - 0.4, v[1]) for k, v in vals.items()})
    tb, _ = an.confirmatory_tests(an.subject_table(an.session_table(arms_b)), man["test_set"])
    assert tb.iloc[0]["Decision"] == "not rejected" and tb.iloc[1]["Decision"].startswith("not tested (H1 not rejected")
    t1, _ = an.confirmatory_tests(sv, ["XEnvGraz"])
    assert t1.iloc[0]["Decision"].startswith("not tested (fewer than 2")
    # harm: a value of -2 - 1e-13 is not below -2 after rounding
    sv2 = sv.copy()
    sv2.loc[sv2["Model"] == an.SYSTEM, "D1"] = -2.0 - 1e-13
    h = an.harm_table(sv2, man["test_set"], man["test_set"])
    assert float(h[(h["Model"] == an.SYSTEM) & (h["Contrast"] == "D1")]["Share_Below_Minus2pp"].max()) == 0.0
    sens = an.sensitivity(sv, man, man["test_set"])
    hy = sens[(sens["Hypothesis"] == "H1") & (sens["Analysis"] == "Hybrid and Hybrid-online as two datasets")].iloc[0]
    assert int(hy["K"]) == 4 and "XEnvHybridGraz Hybrid-online" in hy["Datasets"], hy
    assert {"without Ma2022 (authors' preprocessing)", "subject-weighted mean"} <= set(sens["Analysis"])
    print(f" 4. values, H1 {r1['Decision']} (p {r1['p_one_sided']:.5f}), fixed sequence, < 2 datasets, harm rounding, sensitivity")


def _complete_tables(man, n_rep=10):
    import analysis47 as an
    rows, subj, tr = [], [], []
    for ds, e in man["datasets"].items():
        for ses in e["sessions"]:
            for r in range(1, n_rep + 1):
                tr.append({"Dataset": ds, "Session": ses, "Replicate": r, "Fold": 1, "Min_Eigenvalue": 1e-3,
                           "Finite_Matrices": True})
                for s in e["subjects_included"]:
                    subj.append({"Dataset": ds, "Session": ses, "Replicate": r, "Subject": s, "Included": True})
                    for m in an.SYSTEMS:
                        for a in an.ARMS:
                            rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Subject": s, "Model": m, "Arm": a,
                                         "BAcc": 0.7, "Brier": 0.2})
    return {"arms": pd.DataFrame(rows), "subjects": pd.DataFrame(subj), "training": pd.DataFrame(tr)}


def test_completeness():
    import run47
    man = {"included": ["XEnvGraz"], "datasets": {"XEnvGraz": {
        "status": "included", "sessions": {"ses-01": {}, "ses-02": {}}, "subjects_included": [1, 2, 3],
        "subjects": {str(s): {"sessions": {k: {"status": "usable", "file": f"v47/XEnvGraz/sub-{s:03d}_{k}.npz", "sha256": "x"}
                                           for k in ("ses-01", "ses-02")}} for s in (1, 2, 3)}}}}
    t = _complete_tables(man)
    ok, comp = run47.completeness(t, man, {})
    assert ok, comp[~comp["Ok"]]
    t1 = _complete_tables(man)
    a = t1["arms"]
    t1["arms"] = a[~((a["Replicate"] == 7) & (a["Subject"] == 2) & (a["Session"] == "ses-02"))]
    assert not run47.completeness(t1, man, {})[0]
    t2 = _complete_tables(man)
    t2["arms"].loc[t2["arms"].index[3], "Brier"] = np.nan
    assert not run47.completeness(t2, man, {})[0]
    t3 = _complete_tables(man)
    s = t3["subjects"]
    t3["subjects"] = s[~((s["Subject"] == 3) & (s["Session"] == "ses-01"))]
    assert not run47.completeness(t3, man, {})[0]
    t4 = _complete_tables(man)
    t4["training"].loc[t4["training"].index[5], "Min_Eigenvalue"] = 0.8e-4
    assert not run47.completeness(t4, man, {})[0]
    assert not run47.completeness(_complete_tables(man), man, {"V47 / x": "failed"})[0]
    print(" 5. completeness gate: missing replicate, NaN Brier, missing subject, low eigenvalue, failed unit each fail it")


if __name__ == "__main__":
    test_settings()
    test_protocol_c()
    test_unit_session_path()
    test_analysis()
    test_completeness()
    print("test_v47_analysis: passed")
