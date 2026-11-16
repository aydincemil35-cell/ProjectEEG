"""v4.6 build (code/build46.py) on fake MOABB/MNE modules (tests/fake_moabb44.py): no download, no real EEG.

    python tests/test_v46_build.py

Session 1 of six datasets is first built as v4.4 built it (poolc functions, first session only) and recorded in a v4.4-style
manifest; then the v4.6 build runs (plan sections 3.3-3.6):
  Kumar2024    archive for all subjects, 11 grid channels, end markers after 6 s     -> included
  Ma2022       session 1 built here: 2 of 13 subjects with 40 session-1 trials (v4.4 subject rule), 1 subject with one
               session (10 usable)                                                  -> included, own session-1 checkpoint
  Farabbi2020  3 documented sessions, numbered by position; subject 5 has only 2    -> included, subject 5 excluded
  Pan2023      the v4.4 checkpoint of subject 3 differs (rule S1)                   -> stopped; not rebuilt on the next run
  Pan2025      10 subjects, one with 30 session-2 trials                            -> excluded (dataset rule, 9 < 10)
  Wang2025     100 left/right events in session 2 (declared 180-220)                -> excluded (event audit, probe)
  Zhou2020     NEMAR copy completed and checked; sessions 1 and 2 of every subject audited -> included
Then: exit codes, the S1 values, the test set and O2, the session-2 files (labels and length), Ma2022's checkpoint, no
downloaded file left, check_manifest (incomplete, then complete after a recorded decision; a hand-edited manifest and a
changed file are refused), load_session2 / session1_file_check, a Zhou2020 run that MOABB skips stops the dataset, and the
import step (a changed checkpoint is not copied).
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
import fake_moabb44 as fm  # noqa: E402

GRID = fm.GRID
KUMAR22 = ["F7", "F3", "Fz", "F4", "F8", "FC5", "FC1", "FC2", "FC6", "C3", "Cz", "C4", "CP5", "CP1", "CP2", "CP6", "P7",
           "P3", "Pz", "P4", "P8", "POz"]
V44_SETS = ["Kumar2024", "Farabbi2020", "Pan2023", "Pan2025", "Wang2025", "Zhou2020"]


def specs(skip_zhou_run=False):
    S = fm.default_spec
    return {
        "Kumar2024": S(subjects=12, channels=KUMAR22, trials=80, archive=True, end_marker_after=6.0, interval=[0, 5], seed=4),
        "Ma2022": S(subjects=13, channels=fm.CAP32, trials=90, trials_by_subject={2: 40, 7: 40}, sessions=5,
                    sessions_by_subject={11: 1}, ann_duration=1.5, seed=5),
        "Farabbi2020": S(subjects=12, channels=fm.CAP32, trials=160, sessions=3, sessions_by_subject={5: 2}, seed=7),
        "Pan2023": S(subjects=12, channels=GRID + ["Fz"], trials=120, seed=9),
        "Pan2025": S(subjects=10, channels=GRID, trials=180, trials2_by_subject={3: 30}, seed=10),
        "Wang2025": S(subjects=12, channels=GRID + ["Fz"], trials=200, trials2_by_subject={s: 100 for s in range(1, 13)}, seed=11),
        "Zhou2020": S(subjects=12, channels=GRID + ["F3", "F4"], trials=120, seed=12,
                      nemar_tree={"nemar_id": "nm000237", "sessions": 3, "runs": 6, "tpr": 20}),
    }


def _setup(tag, sp):
    tmp = tempfile.mkdtemp(prefix=f"pe_v46_build_{tag}_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache"))
    config.ensure_dirs()
    fm.install(tmp, sp)
    import poolc
    import build46
    poolc.RETRY_SLEEP_S = 0
    build46.RETRY_SLEEP_S = 0
    poolc.AUTO_KEEP_MIN_GB, poolc.AUTO_KEEP_FACTOR = 2e-5, 0.0
    poolc.KEEP_GB = {"Zhou2020": 1.0}
    poolc.environment = lambda: {"python": "3", "mne": fm.VERSION["mne"], "pymatreader": "1",
                                 "moabb": {"version": "1.8.0", "commit": config.CONFIG["V44"]["moabb_commit"]}}
    return tmp, poolc, build46


def build_v44_session1(poolc, datasets, perturb=None):
    """Session-1 checkpoints as the v4.4 build made them (first session only) and a v4.4-style manifest. perturb:
    (dataset, subject) whose checkpoint rows are changed by 1% (rule S1 must catch it)."""
    from data_io import write_dataset_checkpoint, ensure_microvolt_scale, _format_subject_group_id
    man = {"version": "4.4", "datasets": {"Ma2022": {"status": "excluded", "stage": "probe", "reason": "NemarDownloadError"}}}
    for name in datasets:
        ds = poolc._instantiate(name)
        if name in poolc.STORE_CHECK:
            fm.write_store(name)
        Xs, ys, gs, canonical, subs = [], [], [], None, []
        for sub in ds.subject_list:
            _, avail, canonical, matched, paradigm, ch_perm = poolc._subject_setup(name, ds, sub)
            res, _ = poolc.subject_arrays(paradigm, ds, sub, ch_perm, name)
            X = res["X"]
            if perturb == (name, sub):
                X = X * np.float32(1.01)
            Xs.append(X)
            ys.append(res["y"])
            gs += [_format_subject_group_id(name, sub)] * len(res["y"])
            subs.append(int(sub))
        t = min(x.shape[2] for x in Xs)
        X = ensure_microvolt_scale(np.concatenate([x[:, :, :t] for x in Xs]))
        p = write_dataset_checkpoint(name, poolc.ds_cfg(name), canonical, X, np.concatenate(ys), np.array(gs))
        man["datasets"][name] = {"status": "included", "stratum": "primary", "reason": "meets all rules",
                                 "subjects_included": subs, "checkpoint": os.path.basename(p),
                                 "checkpoint_sha256": poolc._sha256(p)}
    man["manifest_hash"] = poolc.manifest_hash(man)
    with open(os.path.join(config.PATHS["data"], "v44_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man, fh)
    shutil.rmtree(os.path.join(fm.ROOT["path"], "mne_data"), ignore_errors=True)
    os.makedirs(os.path.join(fm.ROOT["path"], "mne_data"), exist_ok=True)
    fm.READS.clear()
    return man


def freeze_for_test(man44):
    """The fake v4.4 manifest has another hash than the real one: the test settings use it (and their own hash)."""
    import v46_settings as v6
    v6.V46["session1_manifest_hash"] = man44["manifest_hash"]
    v6.FROZEN_SETTINGS_HASH = v6.settings_hash()
    v6.FROZEN_PLAN_HASH = v6.plan_hash()
    import build46
    build46.V46 = v6.V46


def _downloaded_files():
    out = []
    for d, _, fs in os.walk(os.path.join(fm.ROOT["path"], "mne_data")):
        out += [os.path.join(d, f) for f in fs]
    return out


def test_build():
    tmp, poolc, build46 = _setup("main", specs())
    man44 = build_v44_session1(poolc, V44_SETS, perturb=("Pan2023", 3))
    freeze_for_test(man44)
    ok_in, rows, _ = build46.check_session1_inputs()
    assert ok_in, rows
    man, code = build46.prepare_v46()
    st = {n: e["status"] for n, e in man["datasets"].items()}
    print(" 1. statuses:", st, "exit", code)
    assert code == 2, code
    assert st == {"Kumar2024": "included", "Ma2022": "included", "Farabbi2020": "included", "Pan2023": "stopped",
                  "Pan2025": "excluded", "Wang2025": "excluded", "Zhou2020": "included"}, st
    E = man["datasets"]
    assert "rule S1" in E["Pan2023"]["reason"] and "subject 3" in E["Pan2023"]["reason"], E["Pan2023"]["reason"]
    assert "dataset rule" in E["Pan2025"]["reason"] and "3" in E["Pan2025"]["excluded_subjects"], E["Pan2025"]
    assert E["Wang2025"]["stage"] == "probe" and "100 left/right events" in E["Wang2025"]["reason"], E["Wang2025"]
    assert E["Farabbi2020"]["n_subjects_s2"] == 11 and "session order not provable" in E["Farabbi2020"]["excluded_subjects"]["5"]
    # Ma2022: session 1 built with the v4.4 rules; subject 11 has one session; 2 and 7 have 40 session-1 trials
    ma = E["Ma2022"]
    assert ma["n_subjects_s1"] == 11 and set(ma["session1_excluded_subjects"]) == {"2", "7"}, ma
    assert ma["n_subjects_s2"] == 10 and "11" in ma["excluded_subjects"], ma
    from data_io import load_dataset
    X1, y1, g1, ch1, info = load_dataset("Ma2022")
    assert sorted(set(g1.tolist())) == [1, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13] and poolc._sha256(info["source_file"]) == ma["session1_checkpoint_sha256"]
    # S1 values, sessions seen, Zhou2020 audits
    for n in ("Kumar2024", "Farabbi2020", "Zhou2020"):
        assert E[n]["max_s1_check_diff_sd"] <= 1e-6, (n, E[n]["max_s1_check_diff_sd"])
    assert all(len(v) == 2 and v["session_2"]["runs"] == 6 and v["session_2"]["runs_read"] == 6
               for v in E["Zhou2020"]["file_audit"].values()) and len(E["Zhou2020"]["file_audit"]) == 12
    assert fm.TREE_DOWNLOADS.get("Zhou2020") == 1, fm.TREE_DOWNLOADS
    print(" 2. rules: S1 stop, dataset rule, event audit, positional sessions, Ma2022 session-1 rules, Zhou2020 audits of "
          "sessions 1-2: as expected")
    # test set and O2
    assert man["test_set"] == ["Kumar2024", "Ma2022", "Farabbi2020", "Zhou2020"], man["test_set"]
    assert all(E[n]["order"]["O2_pass"] for n in man["test_set"])
    # session-2 file content: labels of MOABB's session "1", cut to the session-1 length
    X2, y2, g2, ch2 = build46.load_session2("Kumar2024")
    Xk, yk, gk, chk, _ = load_dataset("Kumar2024")
    assert X2.shape[1:] == Xk.shape[1:] and list(ch2) == list(chk)
    for s in (1, 6):
        assert np.array_equal(y2[g2 == s], fm._labels(fm.SPECS["Kumar2024"], s, "1", 80)), s
        assert not np.array_equal(y2[g2 == s], yk[gk == s])
    print(" 3. test set Kumar2024, Ma2022, Farabbi2020, Zhou2020 (O2 passes); session-2 files hold MOABB's session '1'")
    left = _downloaded_files()
    assert not left, left[:5]
    # second run: nothing is rebuilt, the stopped dataset is not read again
    reads = dict(fm.READS)
    man2, code2 = build46.prepare_v46()
    assert code2 == 2 and dict(fm.READS) == reads and man2["manifest_hash"] == man["manifest_hash"], (code2, fm.READS)
    print(" 4. no downloaded file left; a second run reads nothing and keeps the stopped dataset stopped")
    # analysis-side checks
    ok, rows, _ = build46.check_manifest()
    assert not ok and any("not complete" in r["Status"] for r in rows), rows
    m = build46.load_manifest()
    m["datasets"]["Pan2023"].update({"status": "excluded", "reason": "test: decision recorded"})
    build46.write_manifest(m)
    ok, rows, _ = build46.check_manifest()
    assert ok, rows
    build46.session1_file_check("Ma2022", load_dataset("Ma2022")[4]["source_file"])
    build46.session1_file_check("Zhou2020", load_dataset("Zhou2020")[4]["source_file"])
    m = build46.load_manifest()
    m["datasets"]["Kumar2024"]["n_subjects_s2"] = 99            # hand edit without the build
    with open(build46.manifest_path(), "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    ok, rows, _ = build46.check_manifest()
    assert not ok and any("changed outside the build" in r["Status"] for r in rows), rows
    m["datasets"]["Kumar2024"]["n_subjects_s2"] = 12
    build46.write_manifest(m)
    with open(build46.final_file("Zhou2020"), "ab") as fh:
        fh.write(b"x")
    ok, rows, _ = build46.check_manifest()
    assert not ok and any("SHA-256 differs" in r["Status"] for r in rows), rows
    print(" 5. check_manifest: incomplete refused; complete accepted; a hand-edited manifest and a changed file refused")
    shutil.rmtree(tmp, ignore_errors=True)


def test_zhou_skipped_run():
    sp = specs()
    tmp, poolc, build46 = _setup("zhou", {"Zhou2020": sp["Zhou2020"], "Kumar2024": sp["Kumar2024"]})
    man44 = build_v44_session1(poolc, ["Zhou2020", "Kumar2024"])
    import v46_settings as v6
    keep = list(v6.V46["session1_from_v44"])
    v6.V46["session1_from_v44"] = ["Kumar2024", "Zhou2020"]       # this test builds two of the six
    freeze_for_test(man44)
    fm.SKIP_RUN.add(("Zhou2020", 4, 2))
    man, code = build46.prepare_v46(datasets=["Zhou2020"])
    e = man["datasets"]["Zhou2020"]
    assert code == 2 and e["status"] == "stopped" and "returned epochs from 5 of the 6 runs" in e["reason"], (code, e)
    v6.V46["session1_from_v44"] = keep
    print(" 6. Zhou2020: a run the loader skips stops the dataset (audit), nothing is saved as a result")
    shutil.rmtree(tmp, ignore_errors=True)


def test_import():
    sp = specs()
    tmp, poolc, build46 = _setup("import", {"Pan2023": sp["Pan2023"], "Zhou2020": sp["Zhou2020"], "Kumar2024": sp["Kumar2024"],
                                            "Farabbi2020": sp["Farabbi2020"], "Pan2025": sp["Pan2025"], "Wang2025": sp["Wang2025"]})
    man44 = build_v44_session1(poolc, V44_SETS)
    freeze_for_test(man44)
    from data_io import write_dataset_checkpoint
    from confirmatory import VERIFY_DATASET
    src44 = os.path.join(tmp, "ProjectEEG_v4.4")
    src45 = os.path.join(tmp, "ProjectEEG_v4.5")
    shutil.copytree(config.PATHS["data"], os.path.join(src44, "data"), ignore=shutil.ignore_patterns("cache"))
    rng = np.random.default_rng(1)
    ch = ["FC3", "FC1", "FCz", "FC2", "FC4", "C5", "C3", "C1", "Cz", "C2", "C4", "C6", "CP3", "CP1", "CPz", "CP2", "CP4"]
    write_dataset_checkpoint(VERIFY_DATASET, config.CONFIG["DATASETS"][VERIFY_DATASET], ch,
                             rng.normal(size=(20, len(ch), 50)).astype(np.float32), np.array([0, 1] * 10),
                             np.array([f"{VERIFY_DATASET}_S001"] * 20), out_dir=os.path.join(src45, "data", "checkpoints"))
    new_data = os.path.join(tmp, "ProjectEEG_v4.6", "data")
    config.set_paths(results_root=os.path.join(tmp, "ProjectEEG_v4.6", "results"), data_root=new_data,
                     cache_root=os.path.join(new_data, "cache"))
    config.ensure_dirs()
    code, rows = build46.import_inputs([src44, src45])
    assert code == 0, rows
    assert len([f for f in os.listdir(config.PATHS["checkpoints"]) if f.endswith(".npz")]) == 7
    # a changed source checkpoint is not copied
    for f in os.listdir(config.PATHS["checkpoints"]):
        os.remove(os.path.join(config.PATHS["checkpoints"], f))
    pz = os.path.join(src44, "data", "checkpoints", man44["datasets"]["Pan2023"]["checkpoint"])
    with open(pz, "ab") as fh:
        fh.write(b"0")
    code, rows = build46.import_inputs([src44, src45])
    assert code == 2 and any("NOT copied" in r["Status"] for r in rows if r["Item"] == "Pan2023"), rows
    assert not os.path.exists(os.path.join(config.PATHS["checkpoints"], os.path.basename(pz)))
    print(" 7. import: the v4.4 manifest (its hash), six checkpoints (SHA-256) and the Stage V file are copied; a changed "
          "checkpoint is not")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_build()
    test_zhou_skipped_run()
    test_import()
    print("test_v46_build: passed")
