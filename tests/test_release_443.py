"""Release 4.4.3 (technical fixes; docs/CHANGELOG.md). No download, no real EEG.

    python tests/test_release_443.py

1. Unit markers survive a moved project folder: a marker written elsewhere (absolute Windows paths, as the locked
   v4.4.0 run wrote them under OneDrive\\Desktop) is reloaded from results/tables/subject_level by file name, the
   function is not called, and the unit key is unchanged. A missing output is recomputed with its reason in
   unit_timings.csv (column Reason).
2. The declared correction is decided on the manifest as found:
   - the locked manifest starts the correction and keeps a byte copy as data/v44_manifest_v440.json;
   - a manifest that is not the locked one but holds an earlier build of the dataset (the draft 4.4.2 left one)
     stops with an explicit message, and no file is changed;
   - a manifest without any earlier build of the dataset records "not needed";
   - a manifest that records the correction is left alone.
3. The data-environment check: repeated when the environment differs from the one of its passed record, or with
   --recheck-env; a passed record without an environment record (before 4.4.3) is not repeated but warned about.
4. A project folder inside OneDrive gives a warning; package versions that differ from the analysis lock file are
   reported; tools/freeze_environment.py reads the lock files.
"""
import os
import io
import sys
import json
import shutil
import hashlib
import tempfile
import contextlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)

import config  # noqa: E402
import release  # noqa: E402

import pandas as pd  # noqa: E402


def _paths(tmp):
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "data", "cache"))
    config.ensure_dirs()


CALLS = []


def _unit_fn(x):
    CALLS.append(x)
    return {"scores": pd.DataFrame({"Subject": [1, 2], "BAcc": [0.6, 0.7 + x]})}


def test_markers_after_move():
    import stages
    tmp = tempfile.mkdtemp(prefix="pe443_mark_")
    _paths(tmp)
    ctx = stages.RunContext(run_id="first")
    out = stages.run_unit(ctx, "E", "Demo_rep1", _unit_fn, [], 0.05)
    assert len(CALLS) == 1 and ctx.unit_log[-1]["Status"] == "computed"
    assert ctx.unit_log[-1]["Reason"] == "no marker (not computed before)", ctx.unit_log[-1]
    marker = os.path.join(config.PATHS["markers"], "E__Demo_rep1.json")
    m = json.load(open(marker, encoding="utf-8"))
    key = m["key"]
    # the marker as the locked v4.4.0 run wrote it: absolute paths of another folder, no file_names
    m["files"] = {n: "C:\\Users\\aydin\\OneDrive\\Desktop\\ProjectEEG_v4.4\\results\\tables\\subject_level\\" + os.path.basename(p)
                  for n, p in m["files"].items()}
    m.pop("file_names", None)
    m.pop("computed_because", None)
    json.dump(m, open(marker, "w", encoding="utf-8"))
    ctx2 = stages.RunContext(run_id="second")
    assert ctx2.unit_key("E", "Demo_rep1", [_unit_fn]) == key, "the unit key changed"
    out2 = stages.run_unit(ctx2, "E", "Demo_rep1", _unit_fn, [], 0.05)
    assert len(CALLS) == 1, "the unit was computed again"
    assert ctx2.unit_log[-1]["Status"] == "reloaded" and ctx2.unit_log[-1]["Reason"].startswith("outputs found by file name")
    assert out2["scores"].equals(out["scores"])
    assert json.load(open(marker, encoding="utf-8"))["files"] == m["files"], "the marker was changed"
    # main._marker_matches (used to pick the units for the worker processes) agrees
    import main as entry

    class U:
        stage, unit, fn, deps = "E", "Demo_rep1", _unit_fn, []
    assert entry._marker_matches(ctx2, U)
    # an output that is really missing: computed again, with the reason
    os.remove(os.path.join(config.PATHS["subject_tables"], "E__Demo_rep1__scores.csv"))
    ctx3 = stages.RunContext(run_id="third")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        stages.run_unit(ctx3, "E", "Demo_rep1", _unit_fn, [], 0.05)
    assert len(CALLS) == 2 and ctx3.unit_log[-1]["Status"] == "computed"
    assert ctx3.unit_log[-1]["Reason"] == "outputs missing: 1 of 1 files (first: E__Demo_rep1__scores.csv)", ctx3.unit_log[-1]
    assert "[recompute] E / Demo_rep1" in buf.getvalue()
    m3 = json.load(open(marker, encoding="utf-8"))
    assert m3["file_names"] == {"scores": "E__Demo_rep1__scores.csv"} and m3["computed_because"].startswith("outputs missing")
    # a different code version: the key differs and the reason says so
    ctx4 = stages.RunContext(run_id="fourth")
    ctx4.config_hash = "000000000000"
    with contextlib.redirect_stdout(io.StringIO()):
        stages.run_unit(ctx4, "E", "Demo_rep1", _unit_fn, [], 0.05)
    assert ctx4.unit_log[-1]["Reason"] == "marker key differs: config hash changed", ctx4.unit_log[-1]
    # the report counts reloaded and computed units and their reasons from the unit log
    import report44
    rows = pd.DataFrame(ctx2.unit_log + ctx3.unit_log)

    class D:
        lines = []

        def h1(self, t):
            self.lines.append(t)

        def table(self, *a, **k):
            pass

        def bullet(self, t):
            self.lines.append(t)
    d = D()
    report44.section_timing(d, [], {"unit_rows": rows})
    txt = "\n".join(d.lines)
    assert "Units: 1 reloaded from earlier markers, 1 computed in this run" in txt, txt
    assert "computed because: outputs missing" in txt and "found by file name" in txt, txt
    shutil.rmtree(tmp, ignore_errors=True)
    print(" 1. markers: a marker written in another folder is reloaded by file name (unit key unchanged, marker "
          "unchanged); a missing output or a changed key is recomputed with its reason; the report counts both")


def _gate_setup(tag):
    tmp = tempfile.mkdtemp(prefix=f"pe443_{tag}_")
    _paths(tmp)
    import poolc
    poolc.LOCKED_REFERENCE = os.path.join(ROOT, "reference", "v4.4.0")
    poolc.CORRECTIONS = {"Zhou2020": {"release": "4.4.2", "locked_manifest": "e7651fe14ccc",
                                      "reason": "the 4.4.0 build read subjects 4-20 from an incomplete copy"}}
    return tmp, poolc


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def _log_text():
    p = os.path.join(config.PATHS["logs"], "poolc_build.log")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def test_correction_gate():
    # A. the locked manifest (reference/v4.4.0): the correction starts, the manifest as found is kept byte for byte
    tmp, poolc = _gate_setup("locked")
    shutil.copy2(os.path.join(poolc.LOCKED_REFERENCE, "v44_manifest.json"), config.PATHS["v44_manifest"])
    before = _sha(config.PATHS["v44_manifest"])
    man = poolc.load_manifest()
    ok, plan = poolc.correction_gate(man)
    assert ok and plan == {"Zhou2020": "locked"}, plan
    kept = poolc.locked_manifest_copy_path()
    assert _sha(kept) == before, "data/v44_manifest_v440.json is not a byte copy of the manifest as found"
    poolc.start_corrections(man, plan)
    c = man["corrections"][0]
    assert c["status"] == "started" and c["locked_manifest_kept"] == "v44_manifest_v440.json"
    assert man["datasets"]["Zhou2020"]["status"] == "pending"
    ok, plan = poolc.correction_gate(poolc.load_manifest())
    assert ok and plan == {"Zhou2020": "recorded"}, plan
    shutil.rmtree(tmp, ignore_errors=True)
    # B. a manifest left by a draft: not the locked one, Zhou2020 'pending' with subject records -> explicit stop
    tmp, poolc = _gate_setup("draft")
    m = json.load(open(os.path.join(poolc.LOCKED_REFERENCE, "v44_manifest.json"), encoding="utf-8"))
    z = m["datasets"]["Zhou2020"]
    z.update({"status": "pending", "subjects_included": list(range(1, 21)), "checkpoint_sha256": None})
    m["manifest_hash"] = poolc.manifest_hash(m)
    json.dump(m, open(config.PATHS["v44_manifest"], "w", encoding="utf-8"), indent=2)
    before = _sha(config.PATHS["v44_manifest"])
    ok, plan = poolc.correction_gate(poolc.load_manifest())
    assert not ok, plan
    log = _log_text()
    assert "STOP: data/v44_manifest.json is not the manifest of the locked v4.4.0 analysis" in log, log[-2000:]
    assert "copy reference/v4.4.0/v44_manifest.json to data/v44_manifest.json" in log
    assert _sha(config.PATHS["v44_manifest"]) == before and not os.path.exists(poolc.locked_manifest_copy_path())
    # the same through the build entry: exit 2 before anything is written
    poolc.environment = lambda: {"python": "3", "mne": "1.13.2", "pymatreader": "1",
                                 "moabb": {"version": "1.8.0", "commit": config.CONFIG["V44"]["moabb_commit"]}}
    man, code = poolc.prepare_pool_c()
    assert man is None and code == 2 and _sha(config.PATHS["v44_manifest"]) == before
    # the locked manifest with only its recorded hash changed: also refused (its content no longer gives it)
    m2 = json.load(open(os.path.join(poolc.LOCKED_REFERENCE, "v44_manifest.json"), encoding="utf-8"))
    m2["datasets"]["Kumar2024"]["reason"] = "changed"
    ok, _ = poolc.correction_gate(m2)
    assert not ok
    shutil.rmtree(tmp, ignore_errors=True)
    # C. no earlier build of Zhou2020: 'not needed' is recorded, and only for a candidate of this build
    tmp, poolc = _gate_setup("fresh")
    man = poolc.init_manifest()
    ok, plan = poolc.correction_gate(man)
    assert ok and plan == {"Zhou2020": "fresh"}, plan
    poolc.start_corrections(man, plan)
    assert not man.get("corrections"), "recorded for a dataset that is not a candidate"
    man["datasets"]["Zhou2020"] = {"status": "pending", "stage": "", "reason": "", "role": "primary"}
    poolc.start_corrections(man, plan)
    assert man["corrections"][0]["status"] == "not needed", man["corrections"]
    assert poolc.correction_gate(man) == (True, {"Zhou2020": "recorded"})
    # the analysis reads only corrections that are 'done': a 'not needed' record is no correction
    import confirm44
    assert confirm44.correction_info(man) is None
    shutil.rmtree(tmp, ignore_errors=True)
    print(" 2. declared correction: locked manifest -> started, byte copy kept; draft manifest -> explicit STOP (exit 2), "
          "nothing written; changed content -> STOP; no earlier build -> 'not needed' recorded; recorded -> left alone")


def test_env_check_due():
    tmp, poolc = _gate_setup("env")
    env = {"python": "3.11.18", "numpy": "2.4.6", "scipy": "1.17.1", "pandas": "3.1.0", "sklearn": "1.9.1",
           "mne": "1.13.2", "pymatreader": "1.3.2", "mne_bids": "0.20.0", "h5py": "3.16.0",
           "moabb": {"commit": config.CONFIG["V44"]["moabb_commit"]}}
    fp = poolc.env_fingerprint(env)
    assert len(fp["machine"]) == 12 and "Windows-10" not in json.dumps(fp)
    man = {"env_check": {"status": "passed", "checked": "2026-10-30T11:20:00", "rows": []}}
    due, why = poolc.env_check_due(man, fp)
    assert not due and "no environment record" in why
    assert "It is NOT repeated" in _log_text() and "--recheck-env" in _log_text()
    assert poolc.env_check_due(man, fp, recheck=True)[0]
    man["env_check"]["fingerprint"] = dict(fp)
    assert poolc.env_check_due(man, fp) == (False, "passed in this environment")
    other = dict(fp, pandas="3.1.1")
    due, why = poolc.env_check_due(man, other)
    assert due and "pandas 3.1.0 -> 3.1.1" in why, why
    due, why = poolc.env_check_due(man, dict(fp, machine="0" * 12))
    assert due and "machine" in why
    assert poolc.env_check_due({"env_check": {"status": "pending"}}, fp)[0]
    shutil.rmtree(tmp, ignore_errors=True)
    print(" 3. data-environment check: repeated for another package version, another computer or --recheck-env; a "
          "passed record without an environment record is not repeated but warned about")


def test_onedrive_and_locks():
    import main as entry
    tmp = tempfile.mkdtemp(prefix="pe443_od_")
    config.set_paths(results_root=os.path.join(tmp, "OneDrive", "Desktop", "P", "results"),
                     data_root=os.path.join(tmp, "OneDrive", "Desktop", "P", "data"))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert entry.warn_onedrive()
    assert "WARNING: these folders are inside OneDrive" in buf.getvalue() and "results" in buf.getvalue()
    _paths(tmp)
    with contextlib.redirect_stdout(io.StringIO()):
        assert entry.warn_onedrive() is ("onedrive" in config.PROJECT_ROOT.lower())
    env = {"python": "3.13.9", "numpy": "2.3.5", "scipy": "1.16.3", "sklearn": "1.7.2", "pandas": "2.3.4",
           "mne": "1.12.1", "moabb": "1.7.2", "torch": "2.14.0+cpu", "matplotlib": "3.10.6"}
    assert entry.lock_differences(env) == {"pandas": ("2.3.3", "2.3.4")}, entry.lock_differences(env)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import freeze_environment as fe
    a = fe.lock_pins(os.path.join(ROOT, "requirements_analysis_lock.txt"))
    d = fe.lock_pins(os.path.join(ROOT, "requirements_data_env_lock.txt"))
    assert a["torch"] == "2.14.0+cpu" and a["scikit-learn"] == "1.7.2" and "pymatreader" not in a, a
    assert d["mne"] == "1.13.2" and d["pandas"] == "3.1.0" and "moabb" not in d, d
    req = open(os.path.join(ROOT, "requirements_data_env_lock.txt"), encoding="utf-8").read()
    assert config.CONFIG["V44"]["moabb_commit"] in req
    for f, want in ((".gitattributes", "* -text\n"), (".gitignore", None)):
        txt = open(os.path.join(ROOT, f), encoding="utf-8").read()
        assert want is None or txt == want, (f, txt)
    gi = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read().split()
    assert gi == ["data/", "__pycache__/", "*.zip", "run.log", "warnings.log", "results_smoke/"], gi   # 4.5.4: results_smoke/ (M6)
    shutil.rmtree(tmp, ignore_errors=True)
    print(" 4. OneDrive warning; lock differences reported; lock files readable (MOABB commit as the plan pins it); "
          ".gitattributes and .gitignore as declared")


def main():
    assert release.CODE_RELEASE == config.CODE_RELEASE and release.CODE_RELEASE in ("4.4.3", "4.5.1", "4.5.2", "4.5.3", "4.5.4", "4.5.5", "4.6.0", "4.7.0", "4.7.1", "4.7.2", "4.8.0", "4.8.1", "4.8.2", "4.9.0", "4.9.1", "4.9.2", "4.9.3"), release.CODE_RELEASE
    test_markers_after_move()
    test_correction_gate()
    test_env_check_due()
    test_onedrive_and_locks()
    print("test_release_443: passed")


if __name__ == "__main__":
    main()
