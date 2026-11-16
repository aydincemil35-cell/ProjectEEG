"""v4.6 settings and analysis rules (code/v46_settings.py, code/analysis46.py, code/run46.py) on hand-made values.

    python tests/test_v46_analysis.py

1. Settings: frozen plan and settings hashes; the v4.4 audit values (count ranges, duration rule) and the v4.5 S3 values
   that build46 reuses are the ones V46 states; the comparator is the v4.5 ensemble; the light frozen check equals
   run45b.frozen_check plus the v4.6 rows; the core code hash function equals the one of stages.RunContext.
2. H1 is a non-inferiority test: values around -0.3 pp with a small spread are rejected (shifted by +0.5); exactly -0.5
   for everyone is not; its p equals stats.signflip_test of the shifted values; the estimate is the unshifted mean of
   dataset means.
3. Fixed sequence: H1 not rejected -> H2 'not tested'; fewer than 2 datasets -> 'not tested (fewer than 2 datasets)'.
4. Harm shares count after rounding to 1e-9 pp (a value of -2 + 1e-13 is not below -2).
5. Random effects: HKSJ interval and prediction interval present with K >= 3.
6. Completeness gate: a subject missing one replicate, a duplicated row, a fold whose smallest eigenvalue is below
   0.9e-4 each fail it.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def test_settings():
    import v46_settings as v6
    import v45_settings as v5
    from v46_settings import V46
    if v6.FROZEN_SETTINGS_HASH != "PENDING":
        assert v6.settings_hash() == v6.FROZEN_SETTINGS_HASH, (v6.settings_hash(), v6.FROZEN_SETTINGS_HASH)
        assert v6.plan_hash() == v6.FROZEN_PLAN_HASH, (v6.plan_hash(), v6.FROZEN_PLAN_HASH)
    v44 = config.CONFIG["V44"]
    for ds, r in V46["count_ranges"].items():
        assert v44["count_ranges"][ds] == r, ds          # poolc.audits_from_raws reads CONFIG["V44"]
    assert v44["duration"] == V46["duration"]
    assert V46["trial_count_tolerance"] == v5.V45["trial_count_tolerance"]          # session2.s3_count_test reads V45
    assert V46["max_count_deviations"] == v5.V45["max_count_deviations"]
    assert V46["s3_median_tolerance"] == v5.AMENDMENT_1["s3_median_tolerance"]
    assert V46["comparator"]["name"] == v5.V45["ensemble"] and V46["comparator"]["members"] == v5.V45["models"]
    assert V46["arms"] == v5.V45["arms"] and V46["benchmark_arms"] == v5.V45["benchmark_arms"]
    assert set(V46["session1_from_v44"]) | set(V46["session1_built"]) == set(V46["datasets"])
    assert all(v44["order_o1"][d] for d in V46["datasets"])
    import poolc
    assert set(V46["keep_until_end"]) == set(v44["archive"]) | set(poolc.KEEP_UNTIL_END)
    assert set(V46["store_check"]) == set(poolc.STORE_CHECK)
    import run45b
    ok_b, rows_b = run45b.frozen_check()
    ok6, rows6 = v6.frozen_check()
    assert rows6[:len(rows_b)] == list(rows_b) and len(rows6) == len(rows_b) + 3, rows6[len(rows_b):]
    import stages
    assert v6.core_code_hash() == stages.RunContext().core_code_hash == v6.LOCKED_CORE_CODE_HASH
    print(" 1. settings: frozen hashes, reused v4.4/v4.5 values, comparator and frozen check consistent")


def _sv(values_by_ds, col="D1", other=None):
    from analysis46 import SYSTEM
    rows = []
    for ds, vals in values_by_ds.items():
        for i, v in enumerate(vals):
            r = {"Dataset": ds, "Subject": i + 1, "Model": SYSTEM, col: v}
            if other is not None:
                r[other[0]] = other[1](v)
            rows.append(r)
    return pd.DataFrame(rows)


def test_tests():
    import analysis46 as an
    import stats as st
    rng = np.random.default_rng(3)
    vals = {f"D{k}": -0.3 + 0.2 * rng.standard_normal(15) for k in range(5)}
    sv = _sv(vals, other=("D2", lambda v: v + 1.0))
    tests, _ = an.confirmatory_tests(sv, list(vals))
    r1, r2 = tests.iloc[0], tests.iloc[1]
    est = float(np.mean([v.mean() for v in vals.values()]))
    assert abs(r1["Estimate_pp"] - est) < 1e-12 and est < 0
    p_ref = st.signflip_test([v + 0.5 for v in vals.values()], "dataset", n_flips=100000, seed=4601)["p_one_sided"]
    assert r1["p_one_sided"] == p_ref and r1["Decision"] == "rejected", (r1["p_one_sided"], p_ref)
    assert r2["Decision"] in ("rejected", "not rejected") and r2["flip_seed"] == 4602
    print(f" 2. H1 non-inferiority: estimate {est:+.2f} pp, p {r1['p_one_sided']:.5f} -> rejected; p equals signflip_test of D1 + 0.5")
    flat = {f"D{k}": np.full(12, -0.5) for k in range(4)}
    t2, _ = an.confirmatory_tests(_sv(flat, other=("D2", lambda v: 3.0)), list(flat))
    assert t2.iloc[0]["Decision"] == "not rejected" and t2.iloc[1]["Decision"].startswith("not tested (H1 not rejected")
    assert np.isfinite(t2.iloc[1]["Estimate_pp"]) and abs(t2.iloc[1]["Estimate_pp"] - 3.0) < 1e-12
    one = {"D0": np.full(12, 2.0)}
    t3, _ = an.confirmatory_tests(_sv(one, other=("D2", lambda v: v)), list(one))
    assert t3.iloc[0]["Decision"] == "not tested (fewer than 2 datasets)"
    assert t3.iloc[1]["Decision"].startswith("not tested")
    print(" 3. fixed sequence: H2 not tested when H1 is not rejected; fewer than 2 datasets: not tested")
    harm = {f"D{k}": np.array([-2.0 + 1e-13, -2.0 - 1e-13, -2.5, 0.0]) for k in range(3)}
    t4, td = an.confirmatory_tests(_sv(harm, other=("D2", lambda v: v)), list(harm))
    assert abs(t4.iloc[0]["Share_Below_Minus2pp"] - 0.25) < 1e-12, t4.iloc[0]["Share_Below_Minus2pp"]
    assert np.isfinite(t4.iloc[0]["RE_HKSJ_CI_Lo"]) and np.isfinite(t4.iloc[0]["RE_PI_Lo"])
    print(" 4-5. harm shares after rounding (one of four below -2 pp); HKSJ and prediction intervals present")


def test_completeness():
    import run46
    from v46_settings import V46
    systems = run46.SYSTEMS
    man = {"included": ["Kumar2024"], "datasets": {"Kumar2024": {"status": "included", "n_subjects_s1": 2}}}
    arms, subj, tr = [], [], []
    for rep in (1, 2, 3):
        for s in (1, 2):
            subj.append({"Dataset": "Kumar2024", "Replicate": rep, "Subject": s, "Included_S1": True, "Included_S2": True})
            for sess, aa in ((2, V46["arms"]), (1, V46["benchmark_arms"])):
                for m in systems:
                    for a in aa:
                        arms.append({"Dataset": "Kumar2024", "Replicate": rep, "Subject": s, "Session": sess, "Model": m,
                                     "Arm": a, "BAcc": 0.6, "Brier": 0.24})
        tr.append({"Dataset": "Kumar2024", "Replicate": rep, "Fold": 1, "Min_Eigenvalue": 1e-4, "Finite_Matrices": True})
    T = {"arms": pd.DataFrame(arms), "subjects": pd.DataFrame(subj), "training": pd.DataFrame(tr)}
    ok, comp = run46.completeness(T, man, {})
    assert ok, comp[~comp["Ok"]]
    bad = dict(T, arms=T["arms"][~((T["arms"]["Replicate"] == 3) & (T["arms"]["Subject"] == 2))])
    assert not run46.completeness(bad, man, {})[0]
    bad = dict(T, arms=pd.concat([T["arms"], T["arms"].iloc[:1]]))
    assert not run46.completeness(bad, man, {})[0]
    t2 = T["training"].copy()
    t2.loc[0, "Min_Eigenvalue"] = 8e-5
    assert not run46.completeness(dict(T, training=t2), man, {})[0]
    assert not run46.completeness(T, man, {"V46 / x": "MemoryError"})[0]
    print(" 6. completeness gate: a missing replicate, a duplicated row, an eigenvalue below 0.9e-4, a failed unit each fail it")


if __name__ == "__main__":
    test_settings()
    test_tests()
    test_completeness()
    print("test_v46_analysis: passed")
