"""v4.4 pool c build (code/poolc.py) on fake MOABB/MNE modules (tests/fake_moabb44.py): no download, no real EEG.

    python tests/test_poolc_build.py

1. The data-environment check rebuilds subjects 1-2 of Weibo2014 and Brandl2020 and finds them identical to the
   reference checkpoints; with a reference that differs by 1% it fails and NO pool c candidate is read.
2. A wrong MOABB commit stops the build before anything is read.
3. Rules and audits, one candidate each:
     Kumar2024    11 grid channels, archive (one file for all subjects, deleted after the last), end markers after
                  6 s (duration rule holds)                                   -> included, primary
     Ma2022       11 grid channels, class-blocked labels, constant annotation durations (a cue time, not a trial
                  length)                                                     -> included, primary
     Batista2022  first subject unreadable in two runs                        -> excluded, build failed
     Farabbi2020  one network error (retried), one unreadable subject, one subject with 30 trials
                                                                              -> included, primary, 10 subjects
     Leeuwis2021  end-of-trial markers 2.5 s after the cue (duration rule fails); the disk runs low half-way
                  (the build stops cleanly and resumes without rebuilding finished subjects)
                                                                              -> included, stress
     Pan2023      100 left/right events, outside the declared 108-132         -> included, stress
     Pan2025      9 subjects                                                  -> excluded, metadata
     Wang2025     most subjects have 30 trials                                -> excluded, dataset rule
     Zhou2020     a NEMAR copy that cannot name a subject's files (like nm000237, 77 GB): the copy is completed and
                  checked before the probe, every subject is audited (session_1, all runs), the files are kept until
                  the last subject (downloaded once), the run is interrupted half-way and resumed, and at the end the
                  copy and the partial file of the interrupted download are deleted
                                                                              -> included, primary
     NewMI2029    found by dataset_search; channels named EEG1..EEG26         -> excluded, probe (channels)
     NewMI2027    found by dataset_search; varying annotation durations >= 4 s; the whole deposit at once from
                  subject 2 on, so the build switches to keeping the files by itself (downloaded once)
                                                                              -> included, primary
     NewMI2028    found by dataset_search; first subject has 40 trials        -> excluded, probe (trials)
     Alawieh2025  declared stress candidate                                   -> included, stress
     Vagaja2023   declared exclusion                                          -> never read
     Cho2017, Dreyer2023A (already used / alias) returned by dataset_search   -> left out
4. The manifest is complete, every checkpoint has its SHA-256 and loads with data_io.load_dataset, and no
   downloaded file is left in the MNE data folder.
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
import fake_moabb44 as fm  # noqa: E402

GRID = fm.GRID
KUMAR22 = ["F7", "F3", "Fz", "F4", "F8", "FC5", "FC1", "FC2", "FC6", "C3", "Cz", "C4", "CP5", "CP1", "CP2", "CP6", "P7",
           "P3", "Pz", "P4", "P8", "POz"]
LEEUWIS16 = "F3 Fz F4 FC5 FC1 FC2 FC6 T7 C3 C4 Cz T8 CP5 CP1 CP2 CP6".split()
ALAWIEH = [c.upper() for c in fm.CAP32]


def specs():
    S = fm.default_spec
    return {
        "Weibo2014": S(subjects=10, channels=GRID + ["Fz", "Pz", "O1"], trials=80, seed=2),
        "Brandl2020": S(subjects=16, channels=GRID + ["Fz"], trials=84, seed=3),
        "Kumar2024": S(subjects=12, channels=KUMAR22, trials=80, archive=True, end_marker_after=6.0, interval=[0, 5], seed=4),
        "Ma2022": S(subjects=12, channels=fm.CAP32, trials=90, order="blocked", ann_duration=1.5, seed=5),
        "Batista2022": S(subjects=12, channels=fm.CAP32, trials=100, seed=6),
        "Farabbi2020": S(subjects=12, channels=fm.CAP32, trials=160, trials_by_subject={7: 30}, seed=7),
        "Leeuwis2021": S(subjects=12, channels=LEEUWIS16, trials=160, end_marker_after=2.5, seed=8),
        "Pan2023": S(subjects=11, channels=GRID + ["Fz"], trials=100, seed=9),
        "Pan2025": S(subjects=9, channels=GRID, trials=180, seed=10),
        "Wang2025": S(subjects=12, channels=GRID + ["Fz"], trials=200, trials_by_subject={s: 30 for s in range(2, 7)}, seed=11),
        "Zhou2020": S(subjects=12, channels=GRID + ["F3", "F4"], trials=120, seed=12,
                      nemar_tree={"nemar_id": "nm000237", "sessions": 2, "runs": 6, "tpr": 20}),
        "NewMI2029": S(subjects=12, channels=[f"EEG{i}" for i in range(1, 27)], trials=120, seed=19),
        "NewMI2027": S(subjects=10, channels=GRID, trials=60, ann_duration=4.5, ann_duration_vary=True, whole_tree=True, tree_from=2, seed=13),
        "NewMI2028": S(subjects=12, channels=GRID, trials=80, trials_by_subject={1: 40}, seed=14),
        "Alawieh2025": S(subjects=10, channels=ALAWIEH, trials=70, seed=15),
        "Vagaja2023": S(subjects=26, channels=fm.CAP32, trials=40, seed=16),
        "Cho2017": S(subjects=52, channels=GRID, trials=200, seed=17),
        "Dreyer2023A": S(subjects=60, channels=GRID, trials=240, seed=18),
    }


def _setup(tag):
    tmp = tempfile.mkdtemp(prefix=f"pe_v44_build_{tag}_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache"))
    config.ensure_dirs()
    fm.install(tmp, specs(), search=["Cho2017", "Dreyer2023A", "Vagaja2023", "NewMI2027", "NewMI2028", "NewMI2029", "Kumar2024"])
    import poolc
    poolc.RETRY_SLEEP_S = 0
    poolc.AUTO_KEEP_MIN_GB, poolc.AUTO_KEEP_FACTOR = 2e-5, 0.0     # 20 kB: only the fake whole-deposit downloads
    poolc.KEEP_GB = {"Zhou2020": 1.0}                               # the test disk is small
    poolc.environment = lambda: {"python": "3", "mne": fm.VERSION["mne"], "pymatreader": "1",
                                 "moabb": {"version": "1.8.0", "commit": config.CONFIG["V44"]["moabb_commit"]}}
    if config.CONFIRMATORY_PLAN_V44_HASH == "PENDING":
        config.CONFIRMATORY_PLAN_V44_HASH = config.v44_plan_hash()
        config.V44_SETTINGS_HASH = config.get_v44_settings_hash()
    return tmp, poolc


def write_reference(poolc, perturb=0.0):
    """v4.2-style checkpoints of Weibo2014 and Brandl2020 (subjects 1-3) made with the same build functions."""
    from data_io import write_dataset_checkpoint, ensure_microvolt_scale, _format_subject_group_id
    for name in ("Weibo2014", "Brandl2020"):
        ds = poolc._instantiate(name)
        Xs, ys, gs, canonical = [], [], [], None
        for sub in (1, 2, 3):
            _, avail, canonical, matched, paradigm, ch_perm = poolc._subject_setup(name, ds, sub)
            res, _ = poolc.subject_arrays(paradigm, ds, sub, ch_perm, name)
            Xs.append(res["X"])
            ys.append(res["y"])
            gs += [_format_subject_group_id(name, sub)] * len(res["y"])
        X = ensure_microvolt_scale(np.concatenate(Xs)) * np.float32(1.0 + perturb)
        write_dataset_checkpoint(name, poolc.ds_cfg(name), canonical, X, np.concatenate(ys), np.array(gs))
    # the reference build 'downloaded' files too; start the candidate test with an empty MNE data folder
    shutil.rmtree(os.path.join(fm.ROOT["path"], "mne_data"), ignore_errors=True)
    os.makedirs(os.path.join(fm.ROOT["path"], "mne_data"), exist_ok=True)
    fm.READS.clear()


def test_env_check_fails_stops_build():
    tmp, poolc = _setup("envfail")
    # the v4.2 checkpoints not moved yet (README step 2): an error to fix, not a difference; the next run checks again
    man, code = poolc.prepare_pool_c()
    assert code == 1 and man["env_check"]["status"] == "error", (code, man["env_check"])
    assert all("README step 2" in r["Reason"] for r in man["env_check"]["rows"]), man["env_check"]["rows"]
    assert not fm.READS, fm.READS
    write_reference(poolc, perturb=0.01)
    man, code = poolc.prepare_pool_c()
    assert code == 2, code
    assert man["env_check"]["status"] == "failed", man["env_check"]
    read_names = {k[0] for k in fm.READS}
    assert read_names <= {"Weibo2014", "Brandl2020"}, read_names
    assert not man.get("complete")
    print(" 1b. data-environment check: missing reference -> error (run again); 1% different reference -> failed; "
          "no candidate read")
    shutil.rmtree(tmp, ignore_errors=True)


def test_wrong_commit_stops():
    tmp, poolc = _setup("commit")
    poolc.environment = lambda: {"python": "3", "mne": "1.13.1", "pymatreader": "1",
                                 "moabb": {"version": "1.8.0", "commit": "0" * 40}}
    man, code = poolc.prepare_pool_c()
    assert code == 2 and man is None and not fm.READS, (code, fm.READS)
    print(" 2. wrong MOABB commit: stopped before anything was read")
    shutil.rmtree(tmp, ignore_errors=True)


def test_build():
    tmp, poolc = _setup("main")
    write_reference(poolc)
    fm.FAIL_ONCE.add(("Farabbi2020", 3))
    fm.BROKEN.update({("Farabbi2020", 5), ("Batista2022", 1)})
    # run 1: the disk runs low while Leeuwis2021 subject 5 is next
    orig_check = poolc.check_space
    state = {"armed": True}

    def low_disk(name, st=None):
        st_ = poolc.Cand(name).state
        if name == "Leeuwis2021" and state["armed"] and sum(1 for v in st_["subjects"].values() if v["status"] == "ok") >= 4:
            state["armed"] = False
            raise poolc.DiskSpaceLow("Leeuwis2021: 1.0 GB free (simulated)")
        return orig_check(name, st)
    poolc.check_space = low_disk
    man, code = poolc.prepare_pool_c()
    assert code == 1, code
    assert man["env_check"]["status"] == "passed", man["env_check"]
    assert all(r["Status"] == "identical" for r in man["env_check"]["rows"]), man["env_check"]["rows"]
    print(" 1. data-environment check: 4 subjects identical")
    assert man["datasets"]["Batista2022"]["status"] == "error", man["datasets"]["Batista2022"]
    assert man["datasets"]["Leeuwis2021"]["status"] == "pending"
    reads_before = {s: fm.READS.get(("Leeuwis2021", s), 0) for s in range(1, 13)}
    assert all(reads_before[s] == 1 for s in (2, 3, 4)), reads_before
    # run 2: resumes; it is interrupted (Ctrl+C) while Zhou2020 subject 5 is being read
    poolc.check_space = orig_check
    fm.INTERRUPT.add(("Zhou2020", 5))
    try:
        poolc.prepare_pool_c()
        raise AssertionError("the interruption did not happen")
    except KeyboardInterrupt:
        pass
    zdir = os.path.join(tmp, "mne_data", "NEMAR", "nm000237", "sourcedata")
    assert os.path.exists(os.path.join(zdir, "S01", "session_1", "run_01.npz")), "Zhou2020's copy was deleted early"
    assert fm.TREE_DOWNLOADS.get("Zhou2020") == 1, fm.TREE_DOWNLOADS
    other = os.path.join(tmp, "mne_data", "NEMAR", "nm999999", "other_deposit.bin")   # another deposit, written now
    os.makedirs(os.path.dirname(other), exist_ok=True)
    with open(other, "wb") as fh:
        fh.write(b"o")
    # run 3: finishes
    man, code = poolc.prepare_pool_c()
    assert code == 0, (code, {n: (e["status"], e.get("reason")) for n, e in man["datasets"].items()})
    assert fm.TREE_DOWNLOADS == {"Zhou2020": 1, "NewMI2027": 1}, fm.TREE_DOWNLOADS
    assert not os.path.exists(os.path.join(tmp, "mne_data", "NEMAR", "nm000237")), "kept or partial files were left"
    assert os.path.exists(other), "a file of another NEMAR deposit was deleted"
    os.remove(other)
    shutil.rmtree(os.path.join(tmp, "mne_data", "NEMAR"), ignore_errors=True)
    with open(os.path.join(config.PATHS["logs"], "poolc_build.log"), encoding="utf-8") as fh:
        blog = fh.read()
    # NewMI2027's whole deposit came with subject 2 (as Zhou2020's did in the real run): the switch happens inside the
    # build, and that subject's time (mostly the download) is left out of the time-left estimate
    assert "NewMI2027: subject 2 downloaded" in blog, "the build did not switch NewMI2027 to keeping its files"
    s2 = [ln for ln in blog.splitlines() if "NewMI2027 S2:" in ln]
    assert s2 and "time left shown after the next subject" in s2[-1], s2
    # later subjects only hard-link their files from the kept copy: no new data, so they count for the time left
    later = [ln for ln in blog.splitlines() if ("NewMI2027 S" in ln or "Zhou2020 S" in ln) and "trials (" in ln
             and "last subject" not in ln and "NewMI2027 S2:" not in ln]
    assert later and all("min left for this dataset" in ln for ln in later), later
    print(" 3a. whole-deposit downloads: Zhou2020 (declared) and NewMI2027 (switched by itself) downloaded once each; "
          "kept files and the partial file of the interrupted download deleted at the end")
    assert all(fm.READS.get(("Leeuwis2021", s), 0) == 1 for s in (2, 3, 4)), "finished subjects were rebuilt"
    ds = man["datasets"]
    expect = {"Kumar2024": ("included", "primary"), "Ma2022": ("included", "primary"),
              "Batista2022": ("excluded", None), "Farabbi2020": ("included", "primary"),
              "Leeuwis2021": ("included", "stress"), "Pan2023": ("included", "stress"), "Pan2025": ("excluded", None),
              "Wang2025": ("excluded", None), "Zhou2020": ("included", "primary"), "NewMI2029": ("excluded", None),
              "NewMI2027": ("included", "primary"),
              "NewMI2028": ("excluded", None), "Alawieh2025": ("included", "stress"), "Vagaja2023": ("excluded", None)}
    for n, (status, stratum) in expect.items():
        assert ds[n]["status"] == status, (n, ds[n])
        if stratum:
            assert ds[n]["stratum"] == stratum, (n, ds[n].get("stratum"), ds[n].get("stratum_reason"))
    assert "build failed" in ds["Batista2022"]["reason"]
    assert ds["Pan2025"]["stage"] == "metadata"
    assert "subjects with >= 60" in ds["Wang2025"]["reason"]
    assert "grid channels" in ds["NewMI2029"]["reason"]
    assert "40 left/right trials" in ds["NewMI2028"]["reason"]
    assert ds["Farabbi2020"]["n_subjects_included"] == 10, ds["Farabbi2020"]
    assert "duration" in ds["Leeuwis2021"]["stratum_reason"], ds["Leeuwis2021"]
    assert "outside 108-132" in ds["Pan2023"]["stratum_reason"], ds["Pan2023"]
    assert ds["Kumar2024"]["audit"]["duration_ok"] and ds["Kumar2024"]["audit"]["duration_measured_fraction"] == 1.0
    assert ds["Ma2022"]["audit"]["duration_measured_fraction"] == 0.0, ds["Ma2022"]["audit"]   # constant: a cue time
    assert ds["NewMI2027"]["audit"]["duration_measured_fraction"] == 1.0 and ds["NewMI2027"]["audit"]["duration_ok"]
    assert ds["Kumar2024"]["n_grid_channels"] == 11 and ds["Alawieh2025"]["n_grid_channels"] == 11
    assert not any(k[0] in ("Vagaja2023", "Cho2017", "Dreyer2023A") for k in fm.READS), "a left-out dataset was read"
    assert set(man["discovery"]["discovered"]) == {"NewMI2027", "NewMI2028", "NewMI2029"}, man["discovery"]
    print(" 3. rules and audits: every candidate has the expected status and stratum; the resume rebuilt nothing")
    # 4. manifest, checkpoints, no raw files left
    assert man["complete"] and set(man["included_primary"]) == {"Kumar2024", "Ma2022", "Farabbi2020", "Zhou2020", "NewMI2027"}
    from data_io import load_dataset
    import confirm44
    ok, rows, _ = confirm44.check_manifest()
    assert ok, rows
    for n in man["included_primary"] + man["included_stress"]:
        X, y, g, ch, _ = load_dataset(n)
        assert len(np.unique(g)) == ds[n]["n_subjects_included"] and set(np.unique(y)) == {0, 1}
        assert X.shape[1] == len(ch) == ds[n]["n_channels"] and X.shape[2] == 560, (n, X.shape)
    left = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(tmp, "mne_data")) for f in fs]
    assert not left, left
    print(" 4. manifest complete, SHA-256 verified, checkpoints load, no downloaded file left")
    shutil.rmtree(tmp, ignore_errors=True)


def test_error_text_and_release_reset():
    tmp, poolc = _setup("errtext")
    # the cause of a wrapped download error is shown (MOABB raises NemarDownloadError from the nemar-py error)
    try:
        try:
            raise ValueError("no files match subject '001' in nm000288")
        except ValueError as inner:
            raise RuntimeError("Could not download NEMAR dataset nm000288.") from inner
    except RuntimeError as ex:
        txt = poolc._err_text(ex)
    assert "Could not download" in txt and "caused by ValueError: no files match" in txt, txt
    # failing probe runs of an earlier code release are not counted (Ma2022 failed once under 4.4.0)
    write_reference(poolc)
    fm.BROKEN.add(("Ma2022", 1))
    c = poolc.Cand("Ma2022")
    c.state.update({"probe_failed_runs": 1, "probe_failed_release": "4.4.0", "probe_last_error": "NemarDownloadError"})
    c.save()
    man, code = poolc.prepare_pool_c()
    e = man["datasets"]["Ma2022"]
    assert e["status"] == "error", e                  # one failing run under this release: tried again next time
    assert poolc.Cand("Ma2022").state["probe_failed_history"][0]["release"] == "4.4.0"
    print(" 5. error causes are shown; probe failures of an earlier code release are not counted")
    shutil.rmtree(tmp, ignore_errors=True)


def _skip_all_but(*keep):
    return {n: "not part of this test" for n in specs() if n not in keep + ("Weibo2014", "Brandl2020")}


def _reads(name):
    return sum(v for (d, _), v in fm.READS.items() if d == name)


def test_zhou_correction():
    """4.4.2: a Zhou2020 build read from an incomplete copy (as the 4.4.0 restart did) is rebuilt once, from a completed
    and checked copy; the locked build is kept; nothing else changes; a later run does nothing."""
    import json
    tmp, poolc = _setup("corr")
    write_reference(poolc)
    skip = _skip_all_but("Kumar2024", "Zhou2020")
    # A. 4.4.0 behaviour (no store check, no declared correction) on a copy left incomplete by an interrupted download
    poolc.STORE_CHECK = set()
    poolc.CORRECTIONS = {}
    drop = ([f"S02/session_1/run_{r:02d}.npz" for r in (5, 6)] + [f"S03/session_1/run_{r:02d}.npz" for r in range(1, 7)]
            + [f"S04/session_1/run_{r:02d}.npz" for r in range(1, 5)])
    fm.write_store("Zhou2020", drop=drop)
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 0, code
    import re
    with open(os.path.join(config.PATHS["logs"], "poolc_build.log"), encoding="utf-8") as fh:
        tr = {int(m.group(1)): int(m.group(2)) for m in re.finditer(r"Zhou2020 S(\d+): ok, (\d+) trials", fh.read())}
    assert tr[2] == 80 and tr[3] == 120 and tr[4] == 40, tr     # S3: session_2 read as the first session
    z0 = man["datasets"]["Zhou2020"]
    assert z0["status"] == "included" and 4 not in z0["subjects_included"], z0
    locked_sha, kumar_sha = z0["checkpoint_sha256"], man["datasets"]["Kumar2024"]["checkpoint_sha256"]
    ref = os.path.join(tmp, "reference_v440")
    os.makedirs(ref)
    shutil.copy2(config.PATHS["v44_manifest"], os.path.join(ref, "v44_manifest.json"))
    poolc.LOCKED_REFERENCE = ref
    poolc.CORRECTIONS = {"Zhou2020": {"release": "4.4.2", "locked_manifest": man["manifest_hash"],
                                      "reason": "test: read from an incomplete copy"}}
    store = os.path.join(tmp, "mne_data", "NEMAR", "nm000237", "sourcedata")
    assert os.path.isdir(store), "the incomplete copy should still be on the disk (as on the user's computer)"
    stale = os.path.join(tmp, "mne_data", f"MNE-zhou2020-data", "S02", "session_1")     # a folder the 4.4.0 build left
    os.makedirs(stale)
    for r in range(1, 5):
        os.link(os.path.join(store, "S02", "session_1", f"run_{r:02d}.npz"), os.path.join(stale, f"run_{r:02d}.npz"))
    reads_k = _reads("Kumar2024")
    # B. 4.4.2: the declared correction
    poolc.STORE_CHECK = {"Zhou2020"}
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 0, code
    assert len(man["corrections"]) == 1, man.get("corrections")
    c = man["corrections"][0]
    assert c["status"] == "done" and c["locked_checkpoint_sha256"] == locked_sha and c["result_status"] == "included", c
    z = man["datasets"]["Zhou2020"]
    assert z["checkpoint_sha256"] != locked_sha and len(z["subjects_included"]) == 12, z
    with open(os.path.join(config.PATHS["logs"], "poolc_build.log"), encoding="utf-8") as fh:
        blog = fh.read()
    after = blog[blog.index("Zhou2020: declared correction 4.4.2 started"):]
    tr = {int(m.group(1)): int(m.group(2)) for m in re.finditer(r"Zhou2020 S(\d+): ok, (\d+) trials", after)}
    assert sorted(tr) == list(range(2, 13)) and set(tr.values()) == {120}, tr
    fa = man["datasets"]["Zhou2020"]["file_audit"]
    assert sorted(fa, key=int) == [str(i) for i in range(1, 13)] and all(
        v == {"session": "session_1", "runs": 6, "runs_read": 6, "sha256_checked": 6} for v in fa.values()), fa
    assert after.count("NEMAR copy complete") >= 1 and "Zhou2020: probe ok" in after
    assert man["datasets"]["Kumar2024"]["checkpoint_sha256"] == kumar_sha and _reads("Kumar2024") == reads_k
    kept = os.path.join(config.PATHS["checkpoints"], "locked_v440", z["checkpoint"])
    assert os.path.exists(kept) and poolc._sha256(kept) == locked_sha, "the locked checkpoint was not kept"
    assert os.path.exists(os.path.join(os.path.dirname(config.PATHS["v44_manifest"]), "v44_manifest_v440.json"))
    assert fm.TREE_DOWNLOADS.get("Zhou2020") == 1, fm.TREE_DOWNLOADS        # only the missing files, once
    assert not fm.UPSTREAM.get("Zhou2020"), fm.UPSTREAM                     # every subject from the checked copy
    assert not os.path.exists(os.path.join(tmp, "mne_data", "NEMAR", "nm000237")), "the copy was not deleted at the end"
    assert "Zhou2020 subject 2: its folder differed from the deposit's first session" in after
    # the analysis accepts the corrected manifest only while everything else is the locked build
    import confirm44
    corr = confirm44.correction_info(man)
    ok, rows, _ = confirm44.check_correction(man, corr)
    assert ok and corr["datasets"] == ["Zhou2020"], rows
    bad = json.loads(json.dumps(man))
    bad["datasets"]["Kumar2024"]["checkpoint_sha256"] = "0" * 64
    ok, rows, _ = confirm44.check_correction(bad, corr)
    assert not ok and any("Kumar2024" == r["Dataset"] for r in rows), rows
    # C. a later run changes nothing
    h, reads_z = man["manifest_hash"], _reads("Zhou2020")
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 0 and man["manifest_hash"] == h and _reads("Zhou2020") == reads_z and len(man["corrections"]) == 1
    print(" 6. declared correction: Zhou2020 built from an incomplete copy (80/120/40 trials, S3 from session_2) is rebuilt "
          "once from the completed copy (12 x 120 trials, every subject audited); locked checkpoint kept; Kumar2024 "
          "untouched; a stale subject folder replaced; a second run changes nothing; the analysis refuses other changes")
    shutil.rmtree(tmp, ignore_errors=True)


def test_store_checks_fail_closed():
    """4.4.2: nothing is read from a copy that could not be completed; a subject whose first session is not complete
    stops the build instead of being saved or excluded."""
    tmp, poolc = _setup("store")
    write_reference(poolc)
    skip = _skip_all_but("Zhou2020")
    log_path = os.path.join(config.PATHS["logs"], "poolc_build.log")
    fm.STORE_FAIL.add("Zhou2020")
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 1 and _reads("Zhou2020") == 0, (code, fm.READS)
    assert "STOP (download)" in open(log_path, encoding="utf-8").read()
    fm.STORE_FAIL.clear()
    fm.STORE_FORGET["Zhou2020"] = ["S05/session_2/run_03.npz"]
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 1 and _reads("Zhou2020") == 0, (code, fm.READS)
    assert "is still incomplete: 1 of 144 files missing" in open(log_path, encoding="utf-8").read()
    fm.STORE_FORGET.clear()
    fm.SKIP_RUN.add(("Zhou2020", 3, 2))
    man, code = poolc.prepare_pool_c(skip=skip)
    txt = open(log_path, encoding="utf-8").read()
    assert code == 2 and "STOP (audit)" in txt and "epochs from 5 of the 6 runs of session_1" in txt, code
    cand = poolc.Cand("Zhou2020")
    assert cand.state["subjects"]["3"]["status"] not in ("ok", "excluded", "failed"), cand.state["subjects"]["3"]
    assert not os.path.exists(cand.subject_file(3)), "a subject that failed the audit was saved"
    fm.SKIP_RUN.clear()
    man, code = poolc.prepare_pool_c(skip=skip)
    assert code == 0 and len(man["datasets"]["Zhou2020"]["subjects_included"]) == 12, (code, man["datasets"]["Zhou2020"])
    print(" 7. store checks fail closed: a failed or incomplete download reads nothing (exit 1); a subject with a run the "
          "loader skipped stops the build (exit 2) without being saved or excluded; the next run completes")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_store_checks_fail_closed()
    test_zhou_correction()
    test_error_text_and_release_reset()
    test_wrong_commit_stops()
    test_env_check_fails_stops_build()
    test_build()
    print("test_poolc_build: passed")
