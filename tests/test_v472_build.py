"""v4.7.2 build (code/build472.py, docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md section 3): no real EEG, no download.

    python tests/test_v472_build.py

  1. Measures: median trial SD (SD over samples, mean over channels, median over trials); R1 factor only above 1,000 and
     only for ds007221; rescaling; the R3 scan in three bands (exact copy with other labels, near copy r > 0.999, half the
     trials copied -> duplicate; 10 of 60 copied -> partial; repeats inside one session not counted; unrelated sessions
     nothing); R4 dead channel; trials above 5,000 microvolts.
  2. Build on synthetic 4.7.1-like data (tests/synthetic_v472.py; raw check replaced by a stub here, checked in 4): R1
     factors (XEnvGraz and XEnvHybridGraz sub-37..44 x 1e-6, sub-74/75 and Ma2022 unchanged), copies in data/v472/ equal
     the 4.7.1 arrays x factor, the 4.7.1 files and manifest untouched; R2 ranges; R3 finds the two pairs (exact copy;
     near copy with flipped labels), both sessions of each not usable, every subject kept; O2 and the test set recomputed;
     R4 passes; the spike trial listed and kept; load_session, check_manifest; a second build changes nothing; a
     hand-edited manifest is refused; with the v4.7.2 lock present nothing is rebuilt.
  3. STOPs: a partial copy (R3), a dead channel (R4), a file above 500 microvolts (R2); a stopped build stays stopped;
     a 4.7 manifest that is not the locked one is refused.
  4. Raw check on fake OpenNeuro files (fake MNE, tests/fake_mne47.py; the real build47 makes the 4.7.1 data): XEnvGraz
     sub-01 and XEnvHybridGraz sub-37 stored x 1e6, sub-74 in microvolts; the three subject-sessions are fetched through
     the unsigned address, sizes logged against the listing, rebuilt with the 4.7.1 loader, equal within 0.001 SD, raw
     files deleted; a raw file changed by 1% (same size) stops the build.
"""
import os
import sys
import json
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import test_v47_build as tb  # noqa: E402  (installs the fake MNE/MOABB modules first, as test_v47_build does)
import synthetic_v472 as sv  # noqa: E402


def _paths(tag):
    tmp = tempfile.mkdtemp(prefix=f"pe_v472_build_{tag}_")
    config.set_paths(results_root=os.path.join(tmp, "results_v472"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache_v472"))
    config.ensure_dirs()
    config.RUNTIME.pop("smoke", None)
    config.RUNTIME["v47_raw_dir"] = os.path.join(tmp, "raw")
    return tmp


def test_measures():
    import build472 as b
    rng = np.random.default_rng(0)
    X = rng.standard_normal((30, 4, 100)) * np.array([1.0, 2.0, 3.0, 4.0])[None, :, None]
    want = float(np.median([np.mean([np.std(X[t, c]) for c in range(4)]) for t in range(30)]))
    assert abs(b.median_trial_sd(X) - want) < 1e-12
    assert b.r1_factor("XEnvGraz", 1000.0001) == 1e-6 and b.r1_factor("XEnvGraz", 1000.0) == 1.0
    assert b.r1_factor("XEnvHybridGraz", 3e6) == 1e-6 and b.r1_factor("Ma2022", 3e6) == 1.0
    Xs = (X * 1e6).astype(np.float32)
    assert np.array_equal(b.rescale(Xs, 1.0), Xs) and np.allclose(b.rescale(Xs, 1e-6), X, rtol=1e-6, atol=1e-6)
    # R3 bands
    A = rng.standard_normal((60, 4, 100))
    B = A.copy()                                            # exact copy (labels would differ: not looked at)
    C = rng.standard_normal((60, 4, 100))
    C[:30] = A[:30]                                         # half copied -> duplicate
    D = rng.standard_normal((60, 4, 100))
    E = rng.standard_normal((60, 4, 100))
    E[:10] = D[:10]                                         # 10 of 60 -> partial
    F = A + 1e-3 * rng.standard_normal(A.shape)             # near copy
    G = rng.standard_normal((40, 4, 100))
    G[5] = G[6]                                             # repeat inside one session
    ch = ["C3", "Cz", "C4", "Pz"]
    sess = [(("x", 1, "a"), A, ch), (("x", 2, "a"), B, ch), (("x", 3, "a"), C, ch), (("x", 4, "a"), D, ch),
            (("x", 5, "a"), E, ch), (("x", 6, "a"), F, ["Pz", "C3", "Cz", "C4"]), (("x", 7, "a"), G, ch)]
    sess[5] = (("x", 6, "a"), F[:, [3, 0, 1, 2], :], ["Pz", "C3", "Cz", "C4"])     # other channel order: matched by name
    counts, best, common, n_t = b.r3_scan(sess, 0.99, block=50)
    assert common == ch and n_t == 100
    pairs = b.r3_pairs([list(s[0]) for s in sess], [len(s[1]) for s in sess], counts, best, 0.5)
    got = {(p["a"][1], p["b"][1]): (p["m"], p["band"]) for p in pairs}
    assert got[(1, 2)] == (60, "duplicate") and got[(1, 6)] == (60, "duplicate") and got[(2, 6)] == (60, "duplicate"), got
    assert got[(1, 3)] == (30, "duplicate") and got[(4, 5)] == (10, "partial"), got
    assert all(7 not in k for k in got), "a repeat inside one session is not counted"
    assert best[(0, 5)] > 0.999 and set(got) == {(1, 2), (1, 3), (1, 6), (2, 3), (2, 6), (3, 6), (4, 5)}, set(got)
    # R4 and spikes
    Xd = rng.standard_normal((20, 5, 50))
    Xd[:, 2, :] *= 1e-5
    rr = b.channel_sd_ratios(Xd)
    assert rr[2] < 1e-4 and np.all(rr[[0, 1, 3, 4]] > 0.5)
    Xs2 = rng.standard_normal((20, 5, 50))
    Xs2[3, 1, 7] = -5000.5
    Xs2[9, 4, 0] = 5000.0
    assert b.spike_trials(Xs2, 5000.0) == [(3, 5000.5)]
    assert b.x_digest(Xs2) == b.x_digest(Xs2.copy()) and b.x_digest(Xs2) != b.x_digest(Xs2.astype(np.float32))
    print(" 1. measures, R1 factor, R3 bands (copy, near copy, half, partial, repeats in one session), R4, spikes: ok")


def test_build():
    tmp = _paths("main")
    import build47
    import build472 as b
    src = sv.write_v47()
    sv.use_source(src)
    sv.stub_raw_check()
    src_sha = {p: build47.L.sha256_file(p) for p in _files(os.path.join(tmp, "data", "v47"))}
    src_man = open(build47.manifest_path(), "rb").read()
    man, code = b.prepare_v472()
    assert code == 0 and man["complete"] and not man.get("stopped"), (code, man.get("stopped"))
    E = man["datasets"]
    f = {(ds, int(s), ses): r["r1_factor"] for ds, e in E.items() for s, v in e["subjects"].items()
         for ses, r in v["sessions"].items()}
    assert all(f[k] == 1e-6 for k in f if k[0] == "XEnvGraz")
    assert all(f[k] == (1e-6 if k[1] < 74 else 1.0) for k in f if k[0] == "XEnvHybridGraz")
    assert all(f[k] == 1.0 for k in f if k[0] == "Ma2022")
    for ds, s, ses in [("XEnvGraz", 3, "ses-02"), ("XEnvHybridGraz", 74, "ses-01"), ("Ma2022", 5, "ses-03")]:
        with np.load(build47.subject_file(ds, s, ses)) as z0, np.load(b.subject_file(ds, s, ses)) as z1:
            assert z1["X"].dtype == np.float32 and np.array_equal(z0["y"], z1["y"]) and list(z0["ch_names"]) == list(z1["ch_names"])
            exp = (z0["X"].astype(np.float64) * f[(ds, s, ses)]).astype(np.float32)
            assert np.array_equal(z1["X"], exp)
    assert {p: build47.L.sha256_file(p) for p in _files(os.path.join(tmp, "data", "v47"))} == src_sha
    assert open(build47.manifest_path(), "rb").read() == src_man, "the 4.7.1 manifest must not change"
    r2 = man["r2"]["datasets"]
    assert r2["XEnvGraz"]["passed"] and 1.0 < r2["XEnvGraz"]["min"] < r2["XEnvGraz"]["max"] < 100.0, r2["XEnvGraz"]
    assert r2["XEnvHybridGraz"]["ratio"] < 5.0, r2["XEnvHybridGraz"]
    r3 = man["r3"]
    pairs = {(tuple(p["a"]), tuple(p["b"])): p for p in r3["pairs"]}
    assert set(pairs) == {(("XEnvHybridGraz", 40, "ses-01"), ("XEnvHybridGraz", 41, "ses-01")),
                          (("Ma2022", 3, "ses-01"), ("Ma2022", 4, "ses-03"))}, set(pairs)
    assert all(p["band"] == "duplicate" and p["m"] == 60 for p in pairs.values())
    assert pairs[(("Ma2022", 3, "ses-01"), ("Ma2022", 4, "ses-03"))]["max_r"] > 0.9999
    assert r3["matches_expected"] is False and r3["passed"] and len(r3["excluded"]) == 4
    h = E["XEnvHybridGraz"]
    assert h["subjects"]["40"]["sessions"]["ses-01"]["status"] == "not usable" and h["subjects"]["40"]["status"] == "included"
    assert "duplicated recording" in h["subjects"]["41"]["sessions"]["ses-01"]["reason"]
    assert h["sessions"]["ses-01"]["n_subjects"] == 8 and h["sessions"]["ses-02"]["n_subjects"] == 10
    assert E["Ma2022"]["sessions"]["ses-01"]["n_subjects"] == 9 and E["Ma2022"]["sessions"]["ses-03"]["n_subjects"] == 9
    assert all(E[d]["n_subjects_included"] == 10 for d in E)
    assert "40_ses-01" not in h["order"]["runs_z"] and man["test_set"] == ["XEnvGraz", "Ma2022"], man["test_set"]
    assert man["counts"]["subject_sessions_before"] == 60 and man["counts"]["subject_sessions_after"] == 56
    assert man["r4"]["passed"] and man["r4"]["smallest"]["ratio"] > 0.01
    assert [(s["dataset"], s["subject"], s["session"], s["trial"]) for s in man["spikes"]["trials"]] == [("Ma2022", 2, "ses-01", 7)]
    assert man["amendment_hash"] == "889eb67c9420" and man["source_manifest_hash"] == src["manifest_hash"]
    X, y, g, ch = b.load_session("XEnvHybridGraz", "ses-01")
    assert 40 not in set(g) and 41 not in set(g) and len(y) == 8 * 60 and float(np.std(X)) < 100.0
    ok, rows, _ = b.check_manifest()
    assert ok, rows
    stamp = {p: os.path.getmtime(p) for p in _files(os.path.join(tmp, "data", "v472"))}
    man2, code2 = b.prepare_v472()
    assert code2 == 0 and man2["manifest_hash"] == man["manifest_hash"]
    assert {p: os.path.getmtime(p) for p in _files(os.path.join(tmp, "data", "v472"))} == stamp, "a complete build is not redone"
    mm = b.load_manifest()
    mm["datasets"]["Ma2022"]["n_subjects_included"] = 99
    build47._atomic_json(b.manifest_path(), mm)
    ok, rows, _ = b.check_manifest()
    assert not ok and any("changed outside the build" in r["Status"] for r in rows)
    build47._atomic_json(b.manifest_path(), man2)
    os.makedirs(os.path.dirname(b.lock_path()), exist_ok=True)
    with open(b.lock_path(), "w", encoding="utf-8") as fh:
        json.dump({"test": True}, fh)
    man3, code3 = b.prepare_v472()
    assert code3 == 0 and man3["manifest_hash"] == man["manifest_hash"]
    print(" 2. build: R1 factors and copies, 4.7.1 files untouched, R2, R3 pairs (4 subject-sessions out, every subject kept),"
          " O2/test set, R4, spike kept, load_session, check_manifest, resume, refusal, lock: ok")
    shutil.rmtree(tmp, ignore_errors=True)


def _files(d):
    out = []
    for r, _, fs in os.walk(d):
        out += [os.path.join(r, x) for x in fs]
    return sorted(out)


def test_stops():
    import build472 as b
    for opt, rule in (("partial", "R3"), ("dead", "R4"), ("big", "R2")):
        tmp = _paths(opt)
        src = sv.write_v47(sv.DEFAULT + (opt,))
        sv.use_source(src)
        sv.stub_raw_check()
        man, code = b.prepare_v472()
        assert code == 2 and man["stopped"].startswith(rule) and not man["complete"], (opt, code, man.get("stopped"))
        man2, code2 = b.prepare_v472()
        assert code2 == 2, "a stopped build stays stopped"
        ok, rows, _ = b.check_manifest()
        assert not ok
        print(f" 3. {opt}: STOP by {rule} - {man['stopped'][:110]}")
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = _paths("source")
    src = sv.write_v47()
    sv.use_source(src)
    import v472_settings as v72
    v72.V472["source"]["manifest_hash"] = "ea63b24a9763"
    v72.FROZEN_V472_SETTINGS_HASH = v72.settings_hash()
    man, code = b.prepare_v472()
    assert code == 2 and man is None
    print(" 3. a 4.7 manifest other than the locked one is refused")
    shutil.rmtree(tmp, ignore_errors=True)


def test_raw_check():
    """Fake MNE and fake OpenNeuro: the real 4.7.1 build makes the stored data, then the real raw check runs."""
    import importlib
    tb._settings()
    import build472 as b
    importlib.reload(b)                     # the real raw_check (earlier tests replaced it by a stub)
    spec = tb.ds_spec()
    for s, sp in spec.items():
        if sp["group"] in ("graz", "hybrid"):
            sp["scale"] = 1e6
    tmp, b47, server = tb.setup("v472raw", ds=spec)
    man47, code47 = b47.prepare_v47()
    assert code47 == 0, code47
    sv.use_source(man47)
    import v472_settings as v72
    v72.V472["raw_check"]["unsigned_base"] = "https://s3.fake/openneuro.org/ds007221/"
    v72.FROZEN_V472_SETTINGS_HASH = v72.settings_hash()
    config.set_paths(results_root=os.path.join(tmp, "results_v472"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache_v472"))
    config.ensure_dirs()
    eeg = os.path.join(tmp, "remote", "ds", "sub-37", "ses-01", "eeg", "sub-37_ses-01_task-hybrid_acq-graz_run-01_eeg.eeg")
    good = open(eeg, "rb").read()
    (np.frombuffer(good, dtype="<f4") * np.float32(1.01)).astype("<f4").tofile(eeg)
    n0 = len(server.requests)
    man, code = b.prepare_v472()
    assert code == 2 and man["stopped"].startswith("R1 check") and "sub-037" in man["stopped"], (code, man.get("stopped"))
    its = {(i["dataset"], i["subject"]): i for i in man["raw_check"]["items"]}
    assert its[("XEnvGraz", 1)]["status"] == "passed" and its[("XEnvHybridGraz", 37)]["status"] == "failed"
    print(" 4. raw check: a raw file changed by 1% stops the build -", man["stopped"][:100])
    with open(eeg, "wb") as fh:
        fh.write(good)
    os.remove(b.manifest_path())
    man, code = b.prepare_v472()
    assert code == 0 and man["complete"], (code, man.get("stopped"), (man.get("raw_check") or {}).get("reason"))
    rc = man["raw_check"]
    assert rc["status"] == "passed" and not rc.get("reused"), rc
    its = {(i["dataset"], i["subject"]): i for i in rc["items"]}
    assert its[("XEnvGraz", 1)]["factor"] == 1e-6 and its[("XEnvHybridGraz", 37)]["factor"] == 1e-6
    assert its[("XEnvHybridGraz", 74)]["factor"] == 1.0
    for it in rc["items"]:
        assert it["status"] == "passed" and it["max_abs_diff_sd"] < 1e-5 and it["diag_vs_471_file_sd"] < 1e-5, it
        assert it["files"] and all(f_["listing_bytes"] == f_["bytes"] for f_ in it["files"]), it["files"][:2]
    urls = [u for _, u in server.requests[n0:] if "/sub-" in u]
    assert urls and all(u.startswith("https://s3.fake/openneuro.org/ds007221/") for u in urls)
    left = _files(os.path.join(tmp, "raw"))
    assert not left, left[:3]
    E = man["datasets"]
    assert E["XEnvGraz"]["subjects"]["2"]["sessions"]["ses-01"]["r1_factor"] == 1e-6
    assert E["XEnvHybridGraz"]["subjects"]["75"]["sessions"]["ses-02"]["r1_factor"] == 1.0
    assert man["r3"]["pairs"] == [] and man["r2"]["passed"] and man["r4"]["passed"]
    n1 = len(server.requests)
    os.remove(b.manifest_path())
    b.write_manifest(dict(man, complete=False))
    man_r, code_r = b.prepare_v472()
    assert code_r == 0 and man_r["raw_check"].get("reused") and len(server.requests) == n1, "a passed check is reused"
    print(" 4. raw check passed: 3 subject-sessions through the unsigned address, factors 1e-6 / 1e-6 / 1, max difference "
          f"{max(i['max_abs_diff_sd'] for i in rc['items']):.1e} SD, sizes equal to the listing, raw files deleted, reused later")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_measures()
    test_build()
    test_stops()
    test_raw_check()
    print("test_v472_build: passed")
