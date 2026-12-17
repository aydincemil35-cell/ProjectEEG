"""v4.8 descriptive analysis (release 4.8.1; code/v48_settings.py, build48.py, preflight48.py, unit48.py, run48.py,
analysis48.py): fast checks without the end-to-end run (tests/run_synthetic_v48.py runs that). Stand-in networks
(tests/fake_dann.py, tests/fake_partb.py), synthetic data, no torch.

    python tests/test_v48_run.py

  1. Settings: the plan and CONFIG V48 as frozen; the frozen check = the 34 v4.7.2 rows plus the plan, CONFIG V48 and the
     six earlier modules v4.8 calls; the inventory settings of 4.8.0 unchanged; the dataset lists of CONFIG V48 agree with
     each other (every unit dataset in exactly one kind; the expected N per dataset-session and for Q1; the 230 v4.7.2
     subject-sessions of the inventory); no module of an earlier release imports a v4.8 module; the unit keys include
     unit46, unit48 and the loaders; 72 units with the two Stage R units first.
  2. Units: two_session_unit = unit46.v46_unit row for row (plus P1_SD); cold_unit = the session-1 rows of
     two_session_unit (the plan's claim: the session-1 path of the v4.6 unit is the v4.7 unit); P1_SD = SD of the class-1
     probability; G2 columns per fold and per test subject-session.
  3. Preflight rules on hand-made arrays: rule 1 (trials, classes, grid, protocol C), the calibration block, the pair scan
     against a brute-force count.
  4. Analysis: subject values per replicate then averaged; first sessions of the v4.7 data (acq_time; only usable
     sessions); the small-K rule and the 1e-9 rounding of the harm shares; the S2 and S3 flag sets.
  5. Reproduction comparison: equal, missing, extra, duplicated, beyond tolerance, NaN = NaN.
  6. Import: a file is copied only when its SHA-256 is the inventory's (else nothing is written); the inventory's float
     subject ('3.0') is read as '3'; copies and other kinds are not imported; without the import record the run stops.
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
import release  # noqa: E402,F401  (sets config.CODE_RELEASE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def test_settings():
    import v48_settings as v8
    import v472_settings as v72
    V = v8.V48
    ok, rows = v8.frozen_check()
    bad = [r for r in rows if r[1] != r[2]]
    _, r472 = v72.frozen_check()
    assert ok and not bad and len(rows) == len(r472) + 2 + 6 == 34 + 8, (len(rows), bad)
    assert v8.FROZEN_PLAN_HASH == v8.plan_hash() and v8.FROZEN_V48_SETTINGS_HASH == v8.v48_settings_hash()
    assert v8.settings_hash() == "e22f0b2a3306" == V["inventory"]["settings_hash"], v8.settings_hash()
    # CONFIG V48 was frozen with release 4.8.1 and keeps its version; 4.8.2 and 4.9.x change no frozen value
    assert V["version"] == "4.8.1" and config.CODE_RELEASE in ("4.8.1", "4.8.2", "4.9.0", "4.9.1", "4.9.2", "4.9.3"), config.CODE_RELEASE
    analysed = v8.analysed_datasets()
    units = v8.unit_datasets()
    kinds = list(V["cold"]) + list(V["two_session"]) + list(V["v47"])
    assert sorted(kinds) == sorted(units) and len(set(kinds)) == len(kinds) == 18
    assert not set(units) & set(V["expected"]["not_analysed"]) and set(V["apart"]) == {"Batista2022", "Alawieh2025"}
    assert V["v47"] == V["groups"]["first tested in v4.7"]
    assert set(V["expected"]["apart_o2"]) <= set(V["apart"])
    n = V["expected"]["n"]
    want = {f"{d}|1" for d in V["cold"]} | {f"{d}|{s}" for d in V["two_session"] for s in ("1", "2")}
    assert want <= set(n) and all(k.split("|")[0] in V["v47"] for k in set(n) - want)
    assert sum(v for k, v in n.items() if k.split("|")[0] in V["v47"]) == 230
    for d in V["two_session"]:
        assert n[f"{d}|1"] == n[f"{d}|2"] == V["expected"]["q1_n"][d], d
    for d in V["cold"]:
        if d in analysed:
            assert n[f"{d}|1"] == V["expected"]["q1_n"][d], d
    assert sorted(V["expected"]["q1_n"]) == sorted(analysed)
    assert {tuple(x) for x in V["expected"]["spike_in_calibration"]} <= {tuple(x) for x in V["expected"]["spike_trials"]}
    assert all(e[0] in units for e in V["expected"]["excluded"] + V["expected"]["r6_flags"])
    assert all(len(s) == 64 for s in [V["inventory"]["files_table_sha256"]] + [t["sha256"] for t in V["locked_tables"].values()])
    assert [list(x) for x in V["reproduction"]["stage_r"]] == [["Pan2025", None, 1], ["XEnvGraz", "ses-01", 1]]
    # no module of an earlier release imports a v4.8 module (4.9.0: the leakage-study modules of a later release may)
    new = ("v48_settings", "build48", "preflight48", "unit48", "run48", "analysis48", "report48", "inventory48")
    later = ("bci27_settings.py", "bci27.py", "run_bci27.py", "analysis_bci27.py")
    mine = tuple(f"{m}.py" for m in new) + ("main.py",) + later
    for f in os.listdir(os.path.join(ROOT, "code")):
        if f.endswith(".py") and f not in mine:
            src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
            for mod in new:
                assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)
    import run48
    names = {f"{d.__module__}.{d.__name__}" for d in run48.deps_v48()}
    assert {"unit46.v46_unit", "unit48.two_session_unit", "unit48.cold_unit", "unit48.clamp_share", "unit472.v472_unit",
            "build48.load_session1", "build48.load_session2", "build48.excluded_subjects", "session2.load_session2",
            "build46.load_session2", "build472.load_session", "partb.fit_tsmnet"} <= names, sorted(names)[:30]
    man = {"datasets": {ds: {"status": "included", "sessions": {s: {} for s in ses},
                             "subjects": {"1": {"sessions": {s: {"status": "usable", "file": f"v472/{ds}/sub-001_{s}.npz",
                                                                 "sha256": "x"} for s in ses}}}}
                        for ds, ses in (("XEnvGraz", ["ses-01", "ses-02"]), ("XEnvHybridGraz", ["ses-01", "ses-02"]),
                                        ("Ma2022", ["ses-01", "ses-02", "ses-03", "ses-04", "ses-05"]))}}
    us = run48.units_v48(man)
    assert len(us) == 72 and len({u.unit for u in us}) == 72
    assert us[0].unit.startswith("Pan2025_rep1_") and us[1].unit.startswith("XEnvGraz_ses-01_rep1_"), [u.unit for u in us[:3]]
    assert sorted(u.unit for u in us[:2]) == sorted(run48.stage_r_names(man))
    print(f" 1. settings: plan {v8.plan_hash()}, CONFIG V48 {v8.v48_settings_hash()}, {len(rows)} frozen rows, 18 unit datasets, "
          "72 units (Stage R first), no old module imports a v4.8 module: ok")


def _two_session_data(n_sub=6, n_tr=60, n_t=320):
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(48)
    out = []
    for _ in range(2):
        Xs, ys, gs = [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, n_tr, CH_POOL, n_t, shift=0.1 * s)
            p = rng.permutation(n_tr)
            Xs.append(X[p])
            ys.append(y[p].astype(np.int64))
            gs.append(np.full(n_tr, s, dtype=np.int64))
        out.append((np.concatenate(Xs), np.concatenate(ys), np.concatenate(gs), list(CH_POOL)))
    return out


def test_units():
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    import data_io
    import build46
    import build48
    import unit46
    import unit48
    tmp = tempfile.mkdtemp(prefix="projecteeg_v48u_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    (X1, y1, g1, ch), (X2, y2, g2, _) = _two_session_data()
    saved = (data_io.load_dataset, build46.session1_file_check, build46.load_session2, build48.load_session1,
             build48.load_session2)
    data_io.load_dataset = lambda ds: (X1.copy(), y1.copy(), g1.copy(), list(ch), {"source_file": "synthetic"})
    build46.session1_file_check = lambda ds, src: None
    build46.load_session2 = lambda ds: (X2.copy(), y2.copy(), g2.copy(), list(ch))
    build48.load_session1 = lambda ds: (X1.copy(), y1.copy(), g1.copy(), list(ch))
    build48.load_session2 = lambda ds: (X2.copy(), y2.copy(), g2.copy(), list(ch))
    try:
        a = unit46.v46_unit("Pan2025", 1)
        b = unit48.two_session_unit("Pan2025", 1)
        c = unit48.cold_unit("Pan2025", 1)
    finally:
        (data_io.load_dataset, build46.session1_file_check, build46.load_session2, build48.load_session1,
         build48.load_session2) = saved
    A, B, C = a["arms"], b["arms"], c["arms"]
    assert list(B.columns) == list(A.columns) + ["P1_SD"], list(B.columns)
    pd.testing.assert_frame_equal(A.reset_index(drop=True), B[list(A.columns)].reset_index(drop=True), check_exact=True)
    assert np.isfinite(B["P1_SD"]).all() and (B["P1_SD"] >= 0).all()
    keys = ["Subject", "Model", "Arm"]
    m = B[B["Session"] == 1].merge(C, on=keys, suffixes=("", "_c"))
    assert len(m) == len(C) == int((B["Session"] == 1).sum()) and len(C) == 6 * 6 * 3, (len(m), len(C))
    for col in ("BAcc", "Brier", "P1_SD", "N_Eval", "Fold"):
        assert np.max(np.abs(m[col].astype(float) - m[f"{col}_c"].astype(float))) <= 1e-12, col
    assert {"Clamp_Share", "Clamp_Eigenvalues", "G2_Flag", "Min_Eigenvalue"} <= set(b["training"].columns)
    h = b["health"]
    assert set(h["Session"]) == {1, 2} and len(h) == 2 * 6 and h["Clamp_Share"].between(0, 1).all()
    assert {"G1_Min_P1_SD", "G1_Flag", "Clamp_Share"} <= set(c["subjects"].columns) and len(c["health"]) == 6
    shutil.rmtree(tmp, ignore_errors=True)
    print(f" 2. units: two_session_unit = unit46.v46_unit ({len(A)} rows, exact) plus P1_SD; cold_unit = its session-1 rows "
          f"({len(C)} rows); G2 per fold and per subject-session: ok")


def test_rules():
    import preflight48 as pf
    from synthetic_data import CH_POOL
    y = np.array([0, 1] * 30)
    assert pf.rule1(y, CH_POOL)[0]
    assert not pf.rule1(y[:58], CH_POOL)[0] and "trials" in pf.rule1(y[:58], CH_POOL)[1]
    assert not pf.rule1(np.zeros(60, int), CH_POOL)[0]
    assert not pf.rule1(y, [c for c in CH_POOL if c != "Cz"])[0]
    assert not pf.rule1(y, CH_POOL[:10] + ["C3", "Cz", "C4"][:0])[0]
    tune, ev_c, ok, _ = pf.calibration_split(y)
    assert ok and sorted(tune.tolist()) == list(range(20)) and min(ev_c) >= 20 and len(ev_c) == 40
    yb = np.array(([0] * 10 + [1] * 10) * 3)
    tune, ev_c, ok, _ = pf.calibration_split(yb)
    assert ok and sorted(tune.tolist()) == list(range(20))
    yo = np.array([0] * 30 + [1] * 30)        # one class first: the calibration block runs to trial 39, 20 left
    tune, ev_c, ok, reason = pf.calibration_split(yo)
    assert len(tune) == 20 and (not ok or len(ev_c) >= 20)
    rng = np.random.default_rng(2)
    M = rng.standard_normal((300, 8)).astype(np.float32)
    M[50] = M[10] + 0.01 * rng.standard_normal(8)
    M[200] = M[10]
    M /= np.linalg.norm(M, axis=1, keepdims=True)
    got = pf.scan_pairs(M, np.zeros(300, int), 0.95, 64)
    S = M @ M.T
    brute = {(i, j) for i in range(300) for j in range(i + 1, 300) if S[i, j] > 0.95}
    assert {(i, j) for i, j, _ in got} == brute and {(10, 50), (10, 200), (50, 200)} <= brute
    # R3 in rule order (4.8.2): units 0, 1, 2; unit 2 failed rule 1 or R2 earlier. A copy between 0 and 1 excludes both;
    # a copy between 1 and 2 is listed but does not exclude 1; a pair inside unit 0 goes to R6.
    owner = np.array([0] * 4 + [1] * 4 + [2] * 4)
    pairs = [(0, 4, 0.995), (5, 9, 0.999), (1, 2, 0.993), (3, 10, 0.98)]
    hit, inside, r3p = pf.split_pairs(pairs, owner, [False, False, True], 0.99, 0.99)
    assert hit == {0: {1}, 1: {0}} and inside == {0: [(1, 2, 0.993)]}
    assert [(i, j, acted) for i, j, _, acted in r3p] == [(0, 4, True), (5, 9, False)]
    hit2, _, _ = pf.split_pairs(pairs, owner, [False, False, False], 0.99, 0.99)
    assert hit2 == {0: {1}, 1: {0, 2}, 2: {1}}
    assert pf.r2_out(0.05) and pf.r2_out(600.0) and not pf.r2_out(20.0)
    print(f" 3. preflight rules: rule 1, calibration block, pair scan = brute force ({len(brute)} pairs), R3 after rules 1 "
          "and 3: ok")


def test_git_state():
    """4.8.2: the run's git gate (plan 9) stops on an uncommitted plan, on uncommitted code or docs, and on a commit that
    is not on a remote branch; tests/ and README.md are recorded only. A real temporary repository (git on PATH)."""
    import subprocess
    import run48
    if shutil.which("git") is None:
        print(" 7. git gate: SKIPPED (git not on PATH)")
        return
    tmp = tempfile.mkdtemp(prefix="v48_git_")
    repo, remote = os.path.join(tmp, "repo"), os.path.join(tmp, "remote.git")
    for d in ("code", "docs", "tests"):
        os.makedirs(os.path.join(repo, d))
    for f in ("docs/DESCRIPTIVE_PLAN_V48.md", "code/a.py", "tests/t.py", "README.md"):
        with open(os.path.join(repo, f), "w") as fh:
            fh.write("x\n")
    g = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "init.defaultBranch=main"]

    def git(*a, cwd=repo):
        subprocess.run(g + list(a), cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    git("init", "--bare", remote, cwd=tmp)
    git("init")
    old = config.PROJECT_ROOT
    config.PROJECT_ROOT = repo
    try:
        st = run48.git_state()
        assert not st["ok"], st                                      # no commit yet
        git("add", "code/a.py")
        git("commit", "-m", "code only")
        st = run48.git_state()
        assert not st["ok"] and "is not committed" in st["reason"] and "docs/DESCRIPTIVE_PLAN_V48.md" in st["reason"], st
        git("add", "-A")
        git("commit", "-m", "c")
        st = run48.git_state()
        assert not st["ok"] and "remote branch" in st["reason"] and "code/" not in st["reason"], st
        git("remote", "add", "origin", remote)
        git("push", "-u", "origin", "HEAD:main")
        git("fetch")
        st = run48.git_state()
        assert st["ok"] and not st["uncommitted"], st
        with open(os.path.join(repo, "code", "a.py"), "a") as fh:
            fh.write("y\n")
        st = run48.git_state()
        assert not st["ok"] and "code/a.py" in st["reason"] and st["uncommitted_code_docs"] == ["code/a.py"], st
        git("checkout", "--", "code/a.py")
        with open(os.path.join(repo, "docs", "new.md"), "w") as fh:
            fh.write("n\n")
        st = run48.git_state()
        assert not st["ok"] and "docs/new.md" in st["reason"], st
        os.remove(os.path.join(repo, "docs", "new.md"))
        with open(os.path.join(repo, "tests", "t.py"), "a") as fh:
            fh.write("y\n")
        st = run48.git_state()
        assert st["ok"] and len(st["uncommitted"]) == 1, st          # tests/: recorded, no stop
        assert run48._porcelain_path("M code/x.py") == "code/x.py" == run48._porcelain_path(" M code/x.py")
        assert run48._porcelain_path('R  docs/a.md -> docs/b c.md') == "docs/b c.md"
    finally:
        config.PROJECT_ROOT = old
        shutil.rmtree(tmp, ignore_errors=True)
    print(" 7. git gate: uncommitted plan, uncommitted code/docs and an unpushed commit stop; tests/ recorded only: ok")


def _arms(rng):
    from v46_settings import V46
    models = list(V46["models"]) + [V46["system"]["name"], V46["comparator"]["name"]]
    rows = []
    for ds, ses_list, n in (("A", ["1"], 5), ("B", ["1", "2"], 4), ("C", ["1"], 6), ("XEnvGraz", ["ses-01", "ses-02"], 3)):
        for ses in ses_list:
            arms = ["ZS_Static", "ZS_CTTEA", "FT_New"] + (["Carry", "Carry_CTTEA", "Carry_FT_New"] if ses == "2" else [])
            for s in range(1, n + 1):
                for r in (1, 2, 3):
                    for m in models:
                        for a in arms:
                            rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Subject": s, "Model": m, "Arm": a,
                                         "BAcc": float(rng.uniform(0.4, 0.9)), "Brier": float(rng.uniform(0.1, 0.3)),
                                         "P1_SD": 0.1})
    return pd.DataFrame(rows)


def test_analysis():
    import stats as st
    import analysis46
    import analysis48 as an
    from v46_settings import V46
    sysn = V46["system"]["name"]
    arms = _arms(np.random.default_rng(7))
    sv = an.session_values(arms)
    one = arms[(arms["Dataset"] == "B") & (arms["Subject"] == 2) & (arms["Session"] == "2") & (arms["Model"] == sysn)]
    p = one.pivot_table(index="Replicate", columns="Arm", values="BAcc")
    want = float(np.mean(100.0 * (p["Carry_CTTEA"] - p["FT_New"])))
    got = sv[(sv["Dataset"] == "B") & (sv["Subject"] == 2) & (sv["Session"] == "2") & (sv["Model"] == sysn)]
    assert abs(float(got["D1b"].iloc[0]) - want) < 1e-12 and int(got["N_Replicates"].iloc[0]) == 3
    assert got["D1"].notna().all() and sv[sv["Session"] == "1"]["D1b"].isna().all()
    man = {"datasets": {"XEnvGraz": {"subjects": {
        "1": {"sessions": {"ses-01": {"status": "usable", "acq_time": "2025-01-01"}, "ses-02": {"status": "usable", "acq_time": "2025-02-01"}}},
        "2": {"sessions": {"ses-01": {"status": "usable", "acq_time": "2025-03-01"}, "ses-02": {"status": "usable", "acq_time": "2025-02-01"}}},
        "3": {"sessions": {"ses-01": {"status": "not usable"}, "ses-02": {"status": "usable", "acq_time": "2025-02-01"}}}}}}}
    first = an.first_sessions(sv, man)
    assert first[("XEnvGraz", 1)] == "ses-01" and first[("XEnvGraz", 2)] == "ses-02" and first[("XEnvGraz", 3)] == "ses-02"
    assert first[("B", 1)] == "1"
    v1 = an.q1_values(sv, man)
    assert set(v1[v1["Dataset"] == "B"]["Session"]) == {"1"} and len(v1[(v1["Dataset"] == "XEnvGraz") & (v1["Model"] == sysn)]) == 3
    # small K
    rng = np.random.default_rng(3)
    arrays = {d: rng.normal(1.0, 3.0, n) for d, n in (("A", 5), ("B", 4), ("C", 6))}
    s1, s2, s3 = an.summary({"A": arrays["A"]}), an.summary({k: arrays[k] for k in "AB"}), an.summary(arrays)
    assert s1["K"] == 1 and np.isnan(s1["Estimate_pp"]) and s1["Small_K"].startswith("K = 1")
    assert s2["K"] == 2 and np.isfinite(s2["Estimate_pp"]) and np.isfinite(s2["RE_pp"]) and np.isnan(s2["RE_HKSJ_CI_Lo"])
    assert np.isnan(s2["RE_PI_Lo"])
    wm = st.weighted_dataset_mean(list(arrays.values()), "dataset")
    re = analysis46.re_meta(list(arrays.values()))
    assert abs(s3["Estimate_pp"] - wm["estimate"]) < 1e-12 and abs(s3["CI95_Lo"] - wm["ci_lo"]) < 1e-12
    assert abs(s3["RE_PI_Hi"] - re["RE_PI_Hi"]) < 1e-12 and s3["Small_K"] == "all statistics"
    assert abs(s3["Estimate_pp"] - float(np.mean([a.mean() for a in arrays.values()]))) < 1e-12
    edge = {"A": np.array([-2.0 - 1e-12, -2.0 + 1e-12, 2.0 + 1e-12, 2.1, -3.0]), "B": np.array([0.0, 1.0])}
    se = an.summary(edge)
    assert abs(se["Share_Below_m2_pct"] - 100.0 / 7) < 1e-9 and abs(se["Share_Above_p2_pct"] - 100.0 / 7) < 1e-9, se
    # S2 (G1b of the system or a member) and S3 (clamp share above 90%)
    a2 = arms.copy()
    a2.loc[(a2["Dataset"] == "A") & (a2["Subject"] == 3) & (a2["Model"] == "FBCSP"), "P1_SD"] = 5e-4
    a2.loc[(a2["Dataset"] == "C") & (a2["Subject"] == 1) & (a2["Model"] == "TS-LDA"), "P1_SD"] = 0.0
    health = pd.DataFrame([{"Dataset": "C", "Session": "1", "Subject": 2, "Clamp_Share": 0.95},
                           {"Dataset": "C", "Session": "1", "Subject": 3, "Clamp_Share": 0.9}])
    fl = an.flags(None, a2, health)
    assert fl["S2"] == {("A", "1", 3)} and fl["S3"] == {("C", "1", 2)}, fl
    print(" 4. analysis: per-replicate contrasts, first sessions (acq_time, usable only), small K, harm-share rounding, "
          "S2/S3 flags: ok")


def test_compare_rows():
    import run48
    keys = ["Dataset", "Replicate", "Subject", "Session", "Model", "Arm"]
    base = pd.DataFrame([{"Dataset": "D", "Replicate": r, "Subject": s, "Session": 1, "Model": "M", "Arm": "A",
                          "BAcc": 0.5 + 0.01 * s, "Brier": 0.2} for r in (1, 2) for s in (1, 2, 3)])
    assert run48.compare_rows(base.assign(Session="1"), base, keys, "x")["Ok"]
    f = base.copy()
    f.loc[0, "BAcc"] += 2e-9
    r = run48.compare_rows(f, base, keys, "x")
    assert not r["Ok"] and abs(r["Max_Abs_Diff_BAcc"] - 2e-9) < 1e-12
    r = run48.compare_rows(base.iloc[1:], base, keys, "x")
    assert not r["Ok"] and r["Missing"] == 1 and r["Extra"] == 0
    r = run48.compare_rows(pd.concat([base, base.iloc[:1].assign(Subject=9)]), base, keys, "x")
    assert not r["Ok"] and r["Extra"] == 1
    r = run48.compare_rows(pd.concat([base, base.iloc[:1]]), base, keys, "x")
    assert not r["Ok"] and r["Duplicated_Keys"] == 1
    n = base.copy()
    n.loc[2, "Brier"] = np.nan
    assert run48.compare_rows(n, n, keys, "x")["Ok"] and not run48.compare_rows(n, base, keys, "x")["Ok"]
    assert not run48.compare_rows(base.iloc[:0], base.iloc[:0], keys, "x")["Ok"]
    print(" 5. reproduction comparison: equal, beyond tolerance, missing, extra, duplicated, NaN: ok")


def test_import():
    import build48
    tmp = tempfile.mkdtemp(prefix="projecteeg_v48i_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    src = os.path.join(tmp, "src")
    p = os.path.join(src, "data", "checkpoints", "a.npz")
    os.makedirs(os.path.dirname(p))
    with open(p, "wb") as fh:
        fh.write(b"abc" * 1000)
    good = build48.sha256_file(p)
    dst = build48.data_path("data/checkpoints/a.npz")
    ok, st_ = build48._place([src], "data/checkpoints/a.npz", "0" * 64, dst)
    assert not ok and not os.path.exists(dst) and "differs" in st_, st_
    ok, st_ = build48._place([src], "data/checkpoints/a.npz", good, dst)
    assert ok and build48.sha256_file(dst) == good and st_.startswith("copied")
    assert build48._place([src], "data/checkpoints/a.npz", good, dst) == (True, "already in place")
    assert not [f for f in os.listdir(os.path.dirname(dst)) if f.endswith(".tmp")]
    t = pd.DataFrame([{"kind": "v4.7.2", "dataset": "Ma2022", "session": "ses-01", "subject": "3.0", "folder": "x", "file": "f1",
                       "sha256": "a", "status": "ok"},
                      {"kind": "session1", "dataset": "Lee2019_MI", "session": "s1", "subject": "", "folder": "y", "file": "f2",
                       "sha256": "b", "status": "ok (copy; read from x)"},
                      {"kind": "session1", "dataset": "Lee2019_MI", "session": "s1", "subject": "", "folder": "x", "file": "f2",
                       "sha256": "b", "status": "ok"},
                      {"kind": "other", "dataset": "Z", "session": "s1", "subject": "", "folder": "x", "file": "f3",
                       "sha256": "c", "status": "ok"}])
    w = build48.wanted_files(t)
    assert [(r["kind"], r["subject"], r["folder"]) for r in w] == [("v4.7.2", "3", "x"), ("session1", "", "x")]
    ok, rows, rec = build48.check_inputs()
    assert not ok and rec is None and "missing" in rows[0]["Status"]
    assert build48.excluded_subjects("Dreyer2023", "1") == [13, 14, 41] and build48.excluded_subjects("Stieger2021", "2") == []
    X, y, g = build48._drop(np.arange(12).reshape(6, 1, 2), np.zeros(6), np.array([1, 1, 33, 33, 2, 2]), [33])
    assert list(g) == [1, 1, 2, 2] and X.shape == (4, 1, 2)
    shutil.rmtree(tmp, ignore_errors=True)
    print(" 6. import: SHA-checked copy (nothing written on a difference), float subject read as int, copies not imported, "
          "missing record stops, exclusions: ok")


if __name__ == "__main__":
    test_settings()
    test_units()
    test_rules()
    test_analysis()
    test_compare_rows()
    test_import()
    test_git_state()
    print("test_v48_run: passed")
