"""v4.7 build (code/build47.py, code/loaders47.py) on fake MNE/MOABB modules and fake OpenNeuro / figshare servers
(tests/fake_mne47.py, tests/fake_v47_sources.py): no download, no real EEG.

    python tests/test_v47_build.py

The test settings shrink the data (ds007221 at 100 Hz, 3 Graz runs per session; Ma2022 at 50 Hz, 11 subjects, 3 sessions;
XEnvHybridGraz 12 subjects) and use their own settings hash; the rules are the plan's.
  1. Main build: loader equivalence passes on a checkpoint made by the same function; pinned listings saved; XEnvGraz
     (sub-05 ses-02 missing from the listing -> excluded session; sub-03 ses-01 with 50 left/right trials -> count outside
     10% and not usable; sub-04 ses-02 with 4 runs) included, O2 passes; XEnvHybridGraz (Hybrid-online events listed twice,
     grazonline runs ignored, class blocks of 10) included, O2 fails -> not in the test set; Ma2022 (probe MAT cross-check
     passes, a blank-calibration channel A2 not used, sub-004 ses-02 onsets on another timeline -> consecutive windows,
     sub-002 ses-03 with 50 trials -> not usable) included. Exit 0, test set, raw folder empty, listing SHA in the manifest.
  2. Stored data: npz per usable subject-session (560 samples at 160 Hz for ds007221), labels and runs as in events.tsv,
     load_session, check_manifest; a second build changes nothing and downloads nothing; a hand-edited manifest and a
     changed npz are refused.
  3. Equivalence failure: the checkpoint differs -> exit 2, nothing of v4.7 requested; the next run stops again.
  4. Probe audit: MAT labels flipped -> Ma2022 excluded with the reason; a download that fails once is fetched again.
  5. Count rule: 3 of 11 Ma2022 subjects with 50 trials in every session (> 10% of subject-sessions) -> Ma2022 stopped.
  6. Release check: > 10% of XEnvGraz subject-sessions missing from the listing -> stopped.
  7. Import: the BNCI2014_001 checkpoint is copied only with the expected settings hash in its name.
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
import fake_mne47 as fm  # noqa: E402
import fake_v47_sources as fs  # noqa: E402

fm.install()


def _settings():
    """Small test data, the plan's rules; the settings get their own hash."""
    import v47_settings as v7
    V = v7.V47
    V["sfreq"].update({"XEnvGraz": 100.0, "XEnvHybridGraz": 100.0, "Ma2022": 50.0})
    V["interval"]["Ma2022"] = [0.0, 4.0 - 1.0 / 50.0]
    V["mat_crosscheck"]["samples"] = 200
    V["subjects"]["XEnvHybridGraz"] = list(range(37, 47)) + [74, 75]
    V["subjects"]["Ma2022"] = list(range(1, 12))
    V["sessions"]["Ma2022"] = ["ses-01", "ses-02", "ses-03"]
    v7.FROZEN_SETTINGS_HASH = v7.settings_hash()
    v7.FROZEN_PLAN_HASH = v7.plan_hash()


def ds_spec(missing_graz=1):
    spec = {}
    for s in range(1, 15):
        spec[s] = {"group": "graz", "sessions": {"ses-01": {"runs": 3}, "ses-02": {"runs": 3}}}
    spec[4]["sessions"]["ses-02"]["runs"] = 4
    spec[3]["sessions"]["ses-01"]["trials"] = {1: 20}          # 50 left/right trials in the session
    for s in range(5, 5 + missing_graz):
        spec[s]["sessions"]["ses-02"]["missing"] = [2]
    for s in list(range(37, 47)) + [74, 75]:
        grp = "hybrid" if s < 74 else "hybridonline"
        spec[s] = {"group": grp, "sessions": {k: {"runs": 2, "order": "blocked", "dup": grp == "hybridonline"}
                                              for k in ("ses-01", "ses-02")}}
    return spec


def ma_spec(short=((2, "ses-03"),)):
    spec = {s: {k: {"trials": 76} for k in ("ses-01", "ses-02", "ses-03")} for s in range(1, 12)}
    for s, k in short:
        spec[s][k]["trials"] = 50
    spec[4]["ses-02"]["timeline"] = "original"
    return spec


def bnci_checkpoint(perturb=1.0):
    """The BNCI2014_001 'checkpoint' of subject 1 made by loaders47.raw_to_epochs from the fake raws (as the real one is
    made by MOABB); perturb scales it."""
    import loaders47 as L
    from data_io import write_dataset_checkpoint
    fm.BNCI["raws"] = fm.make_bnci_raws()
    Xs, ys = [], []
    for run, raw in fm.BNCI["raws"].items():
        gm = L.grid_map(raw.ch_names)
        X, y, _, _ = L.raw_to_epochs(raw, raw._fake_events, fm.BNCI["event_id"], fm.BNCI["interval"], list(gm.values()))
        Xs.append(X)
        ys.append(y)
        ch = list(gm)
    X = np.concatenate(Xs) * np.float32(perturb)
    y = np.concatenate(ys)
    return write_dataset_checkpoint("BNCI2014_001", config.CONFIG["DATASETS"]["BNCI2014_001"], ch, X, y,
                                    np.array(["BNCI2014_001_S001"] * len(y)))


def setup(tag, ds=None, ma=None, perturb=1.0, mat_flip=False):
    tmp = tempfile.mkdtemp(prefix=f"pe_v47_build_{tag}_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache"))
    config.ensure_dirs()
    config.RUNTIME["v47_raw_dir"] = os.path.join(tmp, "raw")
    config.RUNTIME.pop("smoke", None)
    config.RUNTIME.pop("max_subjects_per_dataset", None)
    import poolc
    import build47
    import loaders47 as L
    build47.RETRY_SLEEP_S = 0
    build47.time.sleep = lambda s: None
    L.time.sleep = lambda s: None
    poolc.environment = lambda: {"python": "3", "mne": fm.VERSION["mne"], "pymatreader": "1",
                                 "moabb": {"version": "1.8.0", "commit": config.CONFIG["V44"]["moabb_commit"]}}
    server = fs.Server(os.path.join(tmp, "remote"))
    fs.write_ds007221(server, os.path.join(tmp, "remote"), ds if ds is not None else ds_spec(), 100.0)
    fs.write_ma2022(server, os.path.join(tmp, "remote"), ma if ma is not None else ma_spec(), 50.0, mat_flip=mat_flip)
    L._urlopen = server.urlopen
    bnci_checkpoint(perturb)
    return tmp, build47, server


def _raw_files(tmp):
    out = []
    for d, _, f in os.walk(os.path.join(tmp, "raw")):
        out += [os.path.join(d, x) for x in f]
    return out


def test_main():
    tmp, b, server = setup("main")
    man, code = b.prepare_v47()
    st = {n: e["status"] for n, e in man["datasets"].items()}
    print(" 1. statuses:", st, "exit", code, "test set", man["test_set"])
    log = open(os.path.join(config.PATHS["logs"], "v47_build.log"), encoding="utf-8").read()
    assert "FAILED" not in log, [x for x in log.splitlines() if "FAILED" in x][:3]
    assert code == 0, code
    assert st == {"XEnvGraz": "included", "XEnvHybridGraz": "included", "Ma2022": "included"}, st
    assert man["equivalence"]["status"] == "passed" and man["equivalence"]["max_abs_diff_sd"] == 0.0, man["equivalence"]
    assert man["test_set"] == ["XEnvGraz", "Ma2022"], man["test_set"]
    E = man["datasets"]
    g = E["XEnvGraz"]
    assert g["release_check"]["missing"] == 1 and g["subjects"]["5"]["sessions"]["ses-02"]["status"] == "missing"
    s3 = g["subjects"]["3"]["sessions"]["ses-01"]
    assert s3["status"] == "not usable" and s3["trials"] == 50 and s3["count_ok"] is False, s3
    assert g["count_rule"]["outside"] == 1 and g["subjects"]["3"]["status"] == "included"
    assert g["subjects"]["4"]["sessions"]["ses-02"]["trials"] == 80 and g["subjects"]["4"]["sessions"]["ses-02"]["documented"] == 80.0
    assert g["order"]["O2_pass"] and g["n_grid_channels"] == 21 and g["probe"]["subject"] == 1
    assert g["erd_subject_sessions"] == 26 and g.get("erd_sha256")
    h = E["XEnvHybridGraz"]
    assert not h["order"]["O2_pass"] and h["order"]["O2_median_z"] < -3
    a74 = h["subjects"]["74"]["sessions"]["ses-01"]
    assert a74["trials"] == 80 and all(r["duplicates_collapsed"] == 40 for r in a74["audit"]["runs"]), a74["audit"]
    assert len(a74["audit"]["runs"]) == 2, "the grazonline run must not be read"
    m = E["Ma2022"]
    assert m["probe"]["audit"]["runs"][0]["mat_crosscheck"]["max_diff_sd"] < 0.01, m["probe"]["audit"]
    assert m["subjects"]["4"]["sessions"]["ses-02"]["audit"]["runs"][0]["mode"] == "consecutive windows"
    assert m["subjects"]["4"]["sessions"]["ses-01"]["audit"]["runs"][0]["mode"] == "onsets"
    assert m["subjects"]["2"]["sessions"]["ses-03"]["status"] == "not usable"
    assert m["n_grid_channels"] == 11 and m["channels"] == ["FC5", "FC1", "FC2", "FC6", "C3", "Cz", "C4", "CP5", "CP1", "CP2", "CP6"]
    assert man["listings"]["ds007221"]["sha256"] and man["listings"]["figshare"]["sha256"]
    assert not _raw_files(tmp), _raw_files(tmp)[:3]
    # 2. stored data
    X, y, gr, ch = b.load_session("XEnvGraz", "ses-01")
    assert X.shape[2] == 560 and X.dtype == np.float32 and ch[:3] == ["FC5", "FC3", "FC1"] and 3 not in set(gr)
    assert sorted(set(gr)) == [s for s in range(1, 15) if s != 3]
    with np.load(b.subject_file("XEnvGraz", 2, "ses-01")) as z:
        yy, rr = z["y"], z["run"]
    ev = []
    for run in (1, 2, 3):
        p = os.path.join(tmp, "remote", "ds", "sub-02", "ses-01", "eeg", f"sub-02_ses-01_task-graz_run-{run:02d}_events.tsv")
        import pandas as pd
        d = pd.read_csv(p, sep="\t")
        ev += [1 if t == "right_hand" else 0 for t in d["trial_type"] if t in ("left_hand", "right_hand")]
    assert list(yy) == ev and list(rr) == sorted(rr), "labels and run order as in events.tsv"
    Xm, ym, gm, chm = b.load_session("Ma2022", "ses-03")
    assert 2 not in set(gm) and Xm.shape[1] == 11
    ok, rows, _ = b.check_manifest()
    assert ok, rows
    n_req = len(server.requests)
    man2, code2 = b.prepare_v47()
    assert code2 == 0 and len(server.requests) == n_req and man2["manifest_hash"] == man["manifest_hash"]
    mm = b.load_manifest()
    mm["datasets"]["Ma2022"]["n_subjects_included"] = 99
    b._atomic_json(b.manifest_path(), mm)
    ok, rows, _ = b.check_manifest()
    assert not ok and any("changed outside the build" in r["Status"] for r in rows)
    b._atomic_json(b.manifest_path(), man2)
    f = b.subject_file("XEnvGraz", 7, "ses-02")
    with np.load(f) as z:
        d = dict(z)
    d["X"] = d["X"] * np.float32(1.001)
    np.savez(f, **d)
    ok, rows, _ = b.check_manifest()
    assert not ok and any("SHA-256" in r["Status"] for r in rows)
    try:
        b.load_session("XEnvGraz", "ses-02")
        raise AssertionError("a changed file must be refused")
    except RuntimeError as ex:
        assert "differs from the manifest" in str(ex)
    print(" 2. stored data, load_session, check_manifest, second build without downloads, refusals: ok")
    shutil.rmtree(tmp, ignore_errors=True)


def test_equivalence_failure():
    tmp, b, server = setup("eq", perturb=1.01)
    man, code = b.prepare_v47()
    assert code == 2 and man["equivalence"]["status"] == "failed" and "differs from the checkpoint" in man["equivalence"]["reason"]
    assert not server.requests, server.requests[:3]
    man, code = b.prepare_v47()
    assert code == 2 and not server.requests
    print(" 3. equivalence failure stops the build before any v4.7 request:", man["equivalence"]["reason"])
    shutil.rmtree(tmp, ignore_errors=True)


def test_probe_mat_and_retry():
    tmp, b, server = setup("mat", mat_flip=True)
    import v47_settings as v7
    server.fail_once.add("https://s3.fake/openneuro.org/ds007221/sub-01/ses-01/eeg/sub-01_ses-01_task-graz_run-01_eeg.eeg")
    man, code = b.prepare_v47(["XEnvGraz", "Ma2022"])
    E = man["datasets"]
    assert E["Ma2022"]["status"] == "excluded" and "MAT cross-check" in E["Ma2022"]["reason"], E["Ma2022"].get("reason")
    assert E["XEnvGraz"]["status"] == "included", E["XEnvGraz"].get("reason")
    assert v7.V47["datasets"] == ["XEnvGraz", "XEnvHybridGraz", "Ma2022"]
    print(" 4. probe MAT cross-check failure excludes Ma2022:", E["Ma2022"]["reason"][:90], "| a failed download is retried")
    shutil.rmtree(tmp, ignore_errors=True)


def test_count_rule_and_release_check():
    short = [(s, k) for s in (3, 5, 7) for k in ("ses-01", "ses-02", "ses-03")]
    tmp, b, server = setup("count", ds=ds_spec(missing_graz=4), ma=ma_spec(short=short))
    man, code = b.prepare_v47(["XEnvGraz", "Ma2022"])
    E = man["datasets"]
    assert code == 2, code
    assert E["Ma2022"]["status"] == "stopped" and "trial-count rule" in E["Ma2022"]["reason"], E["Ma2022"]
    assert E["XEnvGraz"]["status"] == "stopped" and "release check" in E["XEnvGraz"]["reason"], E["XEnvGraz"]
    n = len(server.requests)
    man, code = b.prepare_v47(["XEnvGraz", "Ma2022"])
    assert code == 2 and len(server.requests) == n
    print(" 5-6. count rule and release check stop their datasets (not rebuilt on the next run)")
    shutil.rmtree(tmp, ignore_errors=True)


def test_import():
    import build47
    tmp = tempfile.mkdtemp(prefix="pe_v47_import_")
    src = os.path.join(tmp, "old")
    config.set_paths(results_root=os.path.join(src, "results"), data_root=os.path.join(src, "data"),
                     cache_root=os.path.join(src, "data", "cache"))
    config.ensure_dirs()
    p = bnci_checkpoint()
    config.set_paths(results_root=os.path.join(tmp, "new", "results"), data_root=os.path.join(tmp, "new", "data"),
                     cache_root=os.path.join(tmp, "new", "data", "cache"))
    config.ensure_dirs()
    code, rows = build47.import_inputs([src])
    assert code == 0 and build47.checkpoint_path() is not None, rows
    bad = os.path.join(tmp, "bad", "data", "checkpoints")
    os.makedirs(bad)
    shutil.copy(p, os.path.join(bad, os.path.basename(p).replace(".npz", "0.npz").replace("_sensorimotor_21_", "_sensorimotor_21_x")))
    code, rows = build47.import_inputs([os.path.join(tmp, "bad")])
    assert code == 2 and "NOT copied" in rows[-1]["Status"], rows
    print(" 7. import copies the checkpoint only with the expected settings hash")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    _settings()
    test_main()
    test_equivalence_failure()
    test_probe_mat_and_retry()
    test_count_rule_and_release_check()
    test_import()
    print("test_v47_build: passed")
