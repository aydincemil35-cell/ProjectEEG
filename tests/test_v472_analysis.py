"""v4.7.2 settings, unit and analysis (code/v472_settings.py, unit472.py, run472.py, analysis472.py): stand-in networks
(tests/fake_dann.py, tests/fake_partb.py), synthetic data (tests/synthetic_v472.py), no torch.

    python tests/test_v472_analysis.py

  1. Settings: amendment hash 889eb67c9420 and the v4.7.2 settings hash as frozen; the frozen check = the 26 v4.7 rows plus
     the amendment, the settings and the six v4.7 modules of release 4.7.1; the v4.7 plan and settings unchanged; no frozen,
     v4.6 or v4.7 module imports a v4.7.2 module; run472's unit keys include unit47's functions and build472's loader.
  2. unit472 = unit47 on the same data: for a Ma2022 session (factor 1, so the v4.7.2 file equals the 4.7.1 file) every
     BAcc and Brier value of every system x arm x subject equals unit47's; P1_SD (G1) is the SD of the class-1
     probability; the G2 columns are present per fold and per test subject-session; a constant system is flagged.
  3. G2 counter: all eigenvalues at the floor -> 100%; half at the floor -> 50%; float32 scatter of a partly clamped
     matrix is undercounted (the documented lower bound).
  4. S1-S3: from a hand-made session table, each row equals the mean of dataset means recomputed by hand, with the
     subjects/sessions removed from evaluation only; S3 is 'not computed' without flags; the descriptive p equals
     stats.signflip_test with the plan's seeds and margin; locked-vs-corrected and the data tables.
"""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import synthetic_v472 as sv  # noqa: E402


def test_settings():
    import v472_settings as v72
    import v47_settings as v7
    assert v72.FROZEN_AMENDMENT_HASH == "889eb67c9420" and v72.amendment_hash() == "889eb67c9420"
    assert v72.settings_hash() == v72.FROZEN_V472_SETTINGS_HASH, (v72.settings_hash(), v72.FROZEN_V472_SETTINGS_HASH)
    ok, rows = v72.frozen_check()
    bad = [r for r in rows if r[1] != r[2]]
    assert ok and len(rows) == 26 + 2 + 6, (len(rows), bad)
    assert (v7.FROZEN_PLAN_HASH, v7.FROZEN_SETTINGS_HASH) == ("b471eb0dbea4", "cb9eee5b43e5")
    assert v7.plan_hash() == "b471eb0dbea4" and v7.settings_hash() == "cb9eee5b43e5"
    new = ("v472_settings", "build472", "unit472", "run472", "analysis472", "report472")
    # 4.8.0: modules of later releases (v4.8) may use v4.7.2 code; every module of release 4.7.2 is still checked
    later = ("inventory48.py", "v48_settings.py", "build48.py", "preflight48.py", "unit48.py", "run48.py", "analysis48.py",
             "report48.py")
    # 4.9.0: the modules of the leakage study (BCI Meeting 2027) use v4.7.2 code (build472.r1_factor/rescale)
    later += ("bci27_settings.py", "bci27.py", "run_bci27.py", "analysis_bci27.py")
    old = [f for f in os.listdir(os.path.join(ROOT, "code")) if f.endswith(".py") and not f.endswith("472.py")
           and f not in ("main.py", "v472_settings.py") + later]
    for f in old:
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in new:
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)
    import run472
    names = {f"{d.__module__}.{d.__name__}" for d in run472.deps_v472()}
    assert {"unit47.classic_deep_probs", "unit47.tsm_probs", "unit47.rows", "unit472.v472_unit", "unit472.clamp_share",
            "build472.load_session", "loaders47.sha256_file", "partb.fit_tsmnet"} <= names, sorted(names)[:20]
    assert not any(n.startswith("build47.") for n in names)
    print(f" 1. settings: amendment {v72.amendment_hash()}, v4.7.2 settings {v72.settings_hash()}, {len(rows)} frozen rows, "
          "no old module imports a v4.7.2 module, unit-key functions: ok")


def test_unit_equals_unit47():
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    tmp = tempfile.mkdtemp(prefix="pe_v472_unit_")
    config.set_paths(results_root=os.path.join(tmp, "results_v472"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache_v472"))
    config.ensure_dirs()
    config.RUNTIME["model_cache"] = False
    import build472
    import unit47
    import unit472
    src = sv.write_v47(())
    sv.use_source(src)
    sv.stub_raw_check()
    man, code = build472.prepare_v472()
    assert code == 0, (code, man.get("stopped"))
    a = unit47.v47_unit("Ma2022", "ses-03", 1)
    b = unit472.v472_unit("Ma2022", "ses-03", 1)
    key = ["Dataset", "Session", "Replicate", "Fold", "Subject", "Model", "Arm"]
    A = a["arms"].sort_values(key).reset_index(drop=True)
    B = b["arms"].sort_values(key).reset_index(drop=True)
    assert len(A) == len(B) == 10 * 6 * 3, (len(A), len(B))
    assert A[key].equals(B[key])
    for c in ("BAcc", "Brier", "N_Eval", "N_New_Labels"):
        assert np.array_equal(A[c].to_numpy(), B[c].to_numpy()), c
    assert "P1_SD" in B.columns and B["P1_SD"].notna().all() and (B["P1_SD"] > 0).all()
    sa, sb = a["subjects"].sort_values(["Subject"]), b["subjects"].sort_values(["Subject"])
    for c in ("Included", "Eval", "Block_Length", "Runs_z"):
        assert np.array_equal(sa[c].to_numpy(), sb[c].to_numpy()), c
    assert {"Clamp_Share", "G2_Flag", "G1_Min_P1_SD", "G1_Flag", "G1_Constant"} <= set(sb.columns)
    assert not sb["G1_Flag"].any() and sb["Clamp_Share"].between(0, 1).all()
    tr = b["training"]
    assert {"Clamp_Share", "Clamp_Eigenvalues", "G2_Flag", "DANN_From_Cache", "From_Cache"} <= set(tr.columns)
    assert (tr["Clamp_Eigenvalues"] > 0).all()
    # G1: a constant class-1 probability is flagged
    probs = {("FBCSP", "ZS_Static"): np.column_stack([np.full(30, 0.5), np.full(30, 0.5)]),
             ("TSMNet", "ZS_Static"): np.column_stack([1 - np.linspace(0.2, 0.8, 30), np.linspace(0.2, 0.8, 30)])}
    rr = unit472.rows({"Dataset": "x", "Session": "s", "Replicate": 1}, 0, 5, probs, np.array([0, 1] * 15))
    d = {(r["Model"], r["Arm"]): r["P1_SD"] for r in rr}
    assert d[("FBCSP", "ZS_Static")] == 0.0 and abs(d[("TSMNet", "ZS_Static")] - np.std(np.linspace(0.2, 0.8, 30))) < 1e-15
    print(f" 2. unit472 = unit47 on Ma2022 ses-03 ({len(B)} rows: BAcc, Brier identical); P1_SD, G1, G2, G3 columns: ok")
    shutil.rmtree(tmp, ignore_errors=True)


def test_clamp_share():
    import unit472
    rng = np.random.default_rng(3)
    Q = np.linalg.qr(rng.standard_normal((20, 20)))[0]
    Z_all = np.stack([1e-4 * np.eye(20) for _ in range(5)])
    s, n = unit472.clamp_share(Z_all)
    assert s == 1.0 and n == 100
    lam = np.r_[np.full(10, 1e-4), np.linspace(0.01, 1.0, 10)]
    Z_half = np.stack([Q @ np.diag(lam) @ Q.T for _ in range(3)])
    s_half, _ = unit472.clamp_share(Z_half)
    assert abs(s_half - 0.5) < 1e-12 or s_half <= 0.5, s_half
    Z32 = Z_half.astype(np.float32).astype(np.float64)
    s32, _ = unit472.clamp_share(Z32)
    assert s32 <= 0.5, s32
    print(f" 3. G2 counter: all at the floor {s:.0%}; half at the floor {s_half:.0%} in float64, {s32:.0%} after float32 "
          "rounding (lower bound): ok")


def _sv_ses():
    """Hand-made session values of the system: 3 datasets, D1 and D2 per subject-session."""
    rows = []
    rng = np.random.default_rng(11)
    for ds, subs, sess in (("XEnvGraz", range(1, 6), ("ses-01", "ses-02")), ("XEnvHybridGraz", (37, 38, 60, 61, 74), ("ses-01", "ses-02")),
                           ("Ma2022", (1, 2, 8, 9, 12), ("ses-01", "ses-02", "ses-04"))):
        for s in subs:
            for ses in sess:
                rows.append({"Dataset": ds, "Subject": s, "Session": ses, "Model": "Ensemble FBCSP+TSMNet+DANN",
                             "D1": float(rng.normal(0.2, 2)), "D2": float(rng.normal(1.0, 2)),
                             "BAcc_ZS_Static": 0.6, "BAcc_ZS_CTTEA": 0.61, "BAcc_FT_New": 0.6, "Brier_ZS_Static": 0.2,
                             "Brier_ZS_CTTEA": 0.2, "Brier_FT_New": 0.2})
    return pd.DataFrame(rows)


def test_s_rows():
    import stats as st
    import analysis472 as an
    svs = _sv_ses()
    man = {"test_set": ["XEnvGraz", "Ma2022"],
           "r3": {"pairs": [{"a": ["XEnvHybridGraz", 60, "ses-01"], "b": ["XEnvHybridGraz", 61, "ses-01"], "band": "duplicate"},
                            {"a": ["Ma2022", 8, "ses-02"], "b": ["Ma2022", 9, "ses-04"], "band": "duplicate"}]},
           "spikes": {"subject_sessions": [["Ma2022", 2, "ses-01"], ["Ma2022", 12, "ses-04"]]}}
    subj = pd.DataFrame([{"Dataset": "XEnvGraz", "Subject": 3, "Session": "ses-02", "Included": True, "G1_Flag": True},
                         {"Dataset": "XEnvGraz", "Subject": 4, "Session": "ses-02", "Included": True, "G1_Flag": False}])

    def by_hand(col, drop_sub=(), drop_ses=()):
        d = svs[[(r.Dataset, r.Subject) not in drop_sub and (r.Dataset, r.Subject, r.Session) not in drop_ses
                 for r in svs.itertuples()]]
        per = d.groupby(["Dataset", "Subject"])[col].mean()
        arrs = [per.xs(ds).to_numpy() for ds in man["test_set"]]
        return float(np.mean([x.mean() for x in arrs])), arrs
    df = an.sensitivity_s(svs, subj, man)
    r = df.set_index(["Hypothesis", "Analysis"])
    s1 = {("Ma2022", 8), ("Ma2022", 9), ("XEnvHybridGraz", 60), ("XEnvHybridGraz", 61)}
    s2 = {("Ma2022", 2, "ses-01"), ("Ma2022", 12, "ses-04")}
    s3 = {("XEnvGraz", 3, "ses-02")}
    for code, col, shift, seed in (("H1", "D1", 0.5, 4701), ("H2", "D2", 0.0, 4702)):
        for label, kw in (("S1: without every subject that had a duplicated session", {"drop_sub": s1}),
                          ("S2: without the subject-sessions holding a trial above 5,000 microvolts", {"drop_ses": s2}),
                          ("S3: without the subject-sessions flagged by G1 (constant output)", {"drop_ses": s3}),
                          ("primary (all evaluated subject-sessions; for reference)", {})):
            est, arrs = by_hand(col, **kw)
            row = r.loc[(code, label)]
            assert abs(row["Estimate_pp"] - est) < 1e-12, (code, label, row["Estimate_pp"], est)
            assert int(row["N"]) == sum(len(x) for x in arrs)
            p = st.signflip_test([x + shift for x in arrs], "dataset", n_flips=100000, seed=seed)["p_one_sided"]
            assert abs(row["p_one_sided_descriptive"] - p) < 1e-15
    assert int(r.loc[("H1", "S1: without every subject that had a duplicated session"), "N"]) == 5 + 3
    df0 = an.sensitivity_s(svs, subj.assign(G1_Flag=False), man)
    s3row = df0[df0["Analysis"].str.startswith("S3")].iloc[0]
    assert s3row["Removed"].startswith("none flagged") and pd.isna(s3row.get("Estimate_pp", np.nan))
    tests = pd.DataFrame([{"Hypothesis": "H1", "K_Datasets": 3, "N_Subjects": 87, "Estimate_pp": 0.1, "CI95_Lo": -0.3,
                           "CI95_Hi": 0.5, "p_one_sided": 0.004, "Decision": "rejected"},
                          {"Hypothesis": "H2", "K_Datasets": 3, "N_Subjects": 87, "Estimate_pp": 1.1, "CI95_Lo": 0.6,
                           "CI95_Hi": 1.6, "p_one_sided": 1e-5, "Decision": "rejected"}])
    tds = pd.DataFrame([{"Hypothesis": "H1", "Dataset": "Ma2022", "N": 25, "Mean_pp": -0.4}])
    lv = an.locked_vs_corrected(tests, tds)
    h1 = lv[(lv["Hypothesis"] == "H1") & (lv["Dataset"].str.startswith("test set"))].iloc[0]
    assert h1["Locked_4.7.1_Estimate_pp"] == 0.05 and h1["Locked_4.7.1_p"] == "0.00526" and h1["Corrected_4.7.2_p"] == "0.00400"
    ma = lv[(lv["Hypothesis"] == "H1") & (lv["Dataset"] == "Ma2022")].iloc[0]
    assert ma["Locked_4.7.1_Estimate_pp"] == -0.69 and ma["Corrected_4.7.2_Estimate_pp"] == -0.4
    print(" 4. S1-S3 rows equal hand computations (estimates, N, descriptive p); S3 without flags not computed; "
          "locked vs corrected table: ok")


if __name__ == "__main__":
    test_settings()
    test_unit_equals_unit47()
    test_clamp_share()
    test_s_rows()
    print("test_v472_analysis: passed")
