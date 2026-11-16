"""Release 4.5.3: rule S3 with amendment 1 (docs/DEV_PLAN_V45_AMENDMENT_1.md).

    python tests/test_s3_amendment.py

1. The amendment file and its settings have the frozen hashes; the plan and the v4.5 settings hashes are unchanged.
2. The real trial counts of the 2026-11-13 build (session-1 checkpoint and session 2, per subject, copied below):
   - Stieger2021: the session-1 checkpoint fails the modal test (41 of 60), so the median test applies and passes
     (124.5 against 126, -1.2%); the plan's modal test alone would have stopped it (40 of 60, the stop of 2026-11-13);
   - Lee2019_MI (100 per subject) and BNCI2014_001 (144) keep the modal test and pass;
   - Stieger2021 with every session-2 count halved (a loader that loses half the runs) stops the build.
3. A fixed-count dataset whose session 2 deviates for more than 10% of subjects still stops (the plan's test, unchanged).
4. End to end on the fake MOABB (tests/fake_moabb.py), BNCI2014_001 with variable session-1 counts:
   - the build passes with the median test, and the manifest records the test, its values and amendment 1;
   - session 2 at half the trials stops it (rule S3, amendment 1); nothing is included;
   - the per-subject minimum (60 trials) still applies under the median test (1 of 9 below it stops the build).
5. A dataset included by release 4.5.2 (no S3 fields) is annotated without a new download, and the analysis refuses a
   manifest written without amendment 1.
6. The user's case: a dataset stopped by the 4.5.2 rule after every subject was read is included by 4.5.3 from the saved
   per-subject files; only the probe subject is downloaded again.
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

# Per-subject trial counts of the user's build (2026-11-13): session-1 checkpoint (v4.3/v4.4) and session 2 (release 4.5.2).
STIEGER_S1 = {1: 148, 2: 143, 3: 160, 4: 123, 6: 137, 7: 120, 8: 119, 9: 100, 10: 173, 11: 169, 12: 133, 13: 119, 14: 129,
              15: 116, 16: 159, 17: 122, 18: 102, 19: 123, 20: 93, 21: 127, 22: 78, 23: 145, 24: 133, 25: 135, 26: 144, 27: 140,
              28: 109, 29: 123, 30: 121, 31: 157, 32: 83, 33: 155, 34: 91, 35: 139, 36: 129, 37: 153, 38: 142, 39: 87, 40: 186,
              41: 137, 42: 138, 43: 68, 44: 125, 45: 88, 46: 106, 47: 170, 48: 93, 49: 118, 50: 148, 51: 96, 52: 87, 53: 115,
              54: 190, 55: 121, 56: 139, 57: 76, 58: 143, 59: 103, 61: 145, 62: 68}
STIEGER_S2 = {1: 125, 2: 138, 3: 129, 4: 66, 6: 153, 7: 77, 8: 166, 9: 71, 10: 168, 11: 139, 12: 79, 13: 155, 14: 146,
              15: 110, 16: 148, 17: 106, 18: 116, 19: 133, 20: 73, 21: 109, 22: 124, 23: 144, 24: 138, 25: 100, 26: 98, 27: 137,
              28: 144, 29: 122, 30: 125, 31: 133, 32: 88, 33: 136, 34: 98, 35: 130, 36: 89, 37: 151, 38: 125, 39: 68, 40: 100,
              41: 130, 42: 157, 43: 116, 44: 110, 45: 95, 46: 128, 47: 169, 48: 70, 49: 90, 50: 108, 51: 115, 52: 127, 53: 147,
              54: 141, 55: 122, 56: 106, 57: 124, 58: 137, 59: 88, 61: 158, 62: 91}


def part1_hashes():
    import v45_settings as vs
    assert vs.amendment_1_hash() == vs.FROZEN_AMENDMENT_1_HASH, (vs.amendment_1_hash(), vs.FROZEN_AMENDMENT_1_HASH)
    assert vs.amendment_1_settings_hash() == vs.FROZEN_AMENDMENT_1_SETTINGS_HASH
    assert vs.plan_hash() == vs.FROZEN_PLAN_HASH == "36e8cd48db94"
    assert vs.settings_hash() == vs.FROZEN_SETTINGS_HASH == "5d0f96f47ce0"
    assert "s3_median_tolerance" not in vs.V45 and vs.AMENDMENT_1["s3_median_tolerance"] == 0.10
    a = vs.amendments()["1"]
    assert a["hash"] == vs.FROZEN_AMENDMENT_1_HASH and a["file"] == "docs/DEV_PLAN_V45_AMENDMENT_1.md"
    print(f" 1. amendment 1 {a['hash']} / settings {a['settings_hash']}; plan 36e8cd48db94 and settings 5d0f96f47ce0 unchanged")


def part2_real_counts():
    import session2
    st = session2.s3_count_test(STIEGER_S1, STIEGER_S2, 60)
    assert st["stop"] is None, st["stop"]
    assert st["s3_test"].startswith("median") and st["s3_session1_deviations"] == 41 and st["s3_session1_modal"] == 123
    assert st["s3_median_s1"] == 126.0 and st["s3_median_s2"] == 124.5 and st["s3_median_rel_diff"] == round(-1.5 / 126, 4)
    assert st["modal_trials"] == 125 and len(st["count_deviations"]) == 40          # still recorded
    # the plan's test alone (session 1 treated as fixed): the stop of 2026-11-13
    fixed_s1 = {s: 125 for s in STIEGER_S1}
    st0 = session2.s3_count_test(fixed_s1, STIEGER_S2, 60)
    assert st0["s3_test"] == "modal" and st0["stop"] and "40 of 60" in st0["stop"] and "(125)" in st0["stop"], st0["stop"]
    # Lee2019_MI and BNCI2014_001: fixed counts keep the modal test
    lee = session2.s3_count_test({s: 100 for s in range(1, 55)}, {s: 100 for s in range(1, 55)}, 54)
    bnci = session2.s3_count_test({s: 144 for s in range(1, 10)}, {s: 144 for s in range(1, 10)}, 9)
    assert lee["s3_test"] == bnci["s3_test"] == "modal" and lee["stop"] is None and bnci["stop"] is None
    assert lee["s3_session1_deviations"] == 0 and lee["count_deviations"] == {}
    # a loader that loses half of session 2 stops Stieger2021
    half = session2.s3_count_test(STIEGER_S1, {s: v // 2 for s, v in STIEGER_S2.items()}, 60)
    assert half["stop"] and "amendment 1" in half["stop"] and half["s3_median_rel_diff"] < -0.4, half
    # 15% fewer or 20% more trials in session 2 also stop (the limit is 10% either way)
    low = session2.s3_count_test(STIEGER_S1, {s: int(round(v * 0.85)) for s, v in STIEGER_S2.items()}, 60)
    high = session2.s3_count_test(STIEGER_S1, {s: int(round(v * 1.2)) for s, v in STIEGER_S2.items()}, 60)
    assert low["stop"] and high["stop"]
    print(" 2. real counts: Stieger2021 median test passes (124.5 vs 126, -1.2%; 41/60 off the mode in session 1); "
          "the plan's modal test alone stops it (40/60); Lee2019_MI and BNCI2014_001 keep the modal test; half or +20% stops")


def part3_fixed_still_stops():
    import session2
    s1 = {s: 80 for s in range(1, 21)}
    s2 = dict(s1)
    s2.update({1: 60, 2: 60, 3: 60})                    # 3 of 20 (15%) off the mode
    r = session2.s3_count_test(s1, s2, 20)
    assert r["s3_test"] == "modal" and r["stop"] and "rule S3 - 3 of 20" in r["stop"], r
    s2b = dict(s1)
    s2b.update({1: 60, 2: 60})                          # 2 of 20 (10%): recorded, not a stop
    r2 = session2.s3_count_test(s1, s2b, 20)
    assert r2["stop"] is None and set(r2["count_deviations"]) == {"1", "2"}
    print(" 3. fixed-count dataset: more than 10% off the modal session-2 count still stops; up to 10% is recorded")


def part4_5_end_to_end():
    tmp = tempfile.mkdtemp(prefix="projecteeg_v453_s3_")
    try:
        import fake_moabb
        fake_moabb.install(tmp)
        config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                         cache_root=os.path.join(tmp, "cache"))
        config.ensure_dirs()
        import heldout
        import data_io
        import session2
        import v45_settings as vs
        heldout.RETRY_SLEEP_S = 0
        session2.RETRY_SLEEP_S = 0
        dsm = sys.modules["moabb.datasets"]
        name = "BNCI2014_001"

        def _files(self, sub):
            d = os.path.join(fake_moabb.ROOT["path"], "mne_data", f"MNE-{self.code.lower()}-data")
            return [os.path.join(d, f"S{sub:03d}_a.dat"), os.path.join(d, f"S{sub:03d}_b.dat")]
        setattr(dsm, name, type(name, (getattr(dsm, name),), {"_files": _files}))
        cls = getattr(dsm, name)
        var = {1: 70, 2: 80, 3: 90, 4: 100, 5: 110, 6: 120, 7: 130, 8: 140, 9: 150}      # variable session-1 counts
        cls.TRIALS = dict(var)
        data_io._build_dataset_from_moabb(name, config.CONFIG["DATASETS"][name], float(config.CONFIG["DATA"]["target_sfreq"]))
        shutil.rmtree(os.path.join(tmp, "mne_data"), ignore_errors=True)
        fake_moabb.DOWNLOADS.clear()

        def fresh():
            shutil.rmtree(session2.data_dir(), ignore_errors=True)
            shutil.rmtree(os.path.join(config.PATHS["cache"], "session2_build"), ignore_errors=True)
            if os.path.exists(session2.manifest_path()):
                os.remove(session2.manifest_path())
        orig = session2.read_sessions

        def wrap(cut):
            def f(paradigm, dataset_obj, sub, *a, **k):
                r = orig(paradigm, dataset_obj, sub, *a, **k)
                if sub in cut and r.get("X1") is not None:
                    r["X1"], r["y1"] = r["X1"][:cut[sub]], r["y1"][:cut[sub]]
                return r
            return f
        try:
            # 4a: variable counts in both sessions -> median test, included
            man, code = session2.prepare_session2(datasets=[name])
            e = man["datasets"][name]
            assert code == 0 and e["status"] == "included", (code, e.get("reason"))
            assert e["s3_test"].startswith("median") and e["s3_session1_deviations"] == 8 and e["s3_median_s1"] == 110.0
            assert e["s3_median_s2"] == 110.0 and e["s3_median_rel_diff"] == 0.0 and e["n_subjects_s2"] == 9
            assert man["amendments"] == vs.amendments()
            ok, rows, _ = session2.check_manifest([name])
            assert ok, rows
            print(" 4a. variable session-1 counts: median test, included; manifest records the test and amendment 1")
            # 4b: half of session 2 -> stop, nothing included
            fresh()
            session2.read_sessions = wrap({s: n // 2 for s, n in var.items()})
            man2, code2 = session2.prepare_session2(datasets=[name])
            e2 = man2["datasets"][name]
            assert code2 == 2 and e2["status"] == "stopped" and "rule S3 (amendment 1)" in e2["reason"], e2
            assert e2["s3_median_s2"] == 55.0 and not os.path.exists(session2.final_file(name))
            print(" 4b. session 2 at half the trials: stopped by S3 (amendment 1); no file written")
            # 4c: the per-subject minimum still applies: subject 1 cut to 40 trials (1 of 9 = 11%) -> stop
            fresh()
            session2.read_sessions = wrap({1: 40})
            man3, code3 = session2.prepare_session2(datasets=[name])
            e3 = man3["datasets"][name]
            assert code3 == 2 and "fewer than 60" in e3["reason"], e3
            print(" 4c. under the median test, fewer than 60 trials in more than 10% of subjects still stops")
        finally:
            session2.read_sessions = orig

        # 6: the user's case: the 4.5.2 rule stopped the dataset after every subject was read; 4.5.3 resumes from the saved
        #    per-subject files (only the probe subject is downloaded again) and includes it under the median test
        fresh()
        real = session2.s3_count_test
        session2.s3_count_test = lambda s1, s2, n: real({k: 125 for k in s1}, s2, n)       # the plan's test alone (4.5.2)
        try:
            man6, code6 = session2.prepare_session2(datasets=[name])
        finally:
            session2.s3_count_test = real
        assert code6 == 2 and "rule S3 -" in man6["datasets"][name]["reason"], man6["datasets"][name]
        saved = sorted(f for f in os.listdir(os.path.join(config.PATHS["cache"], "session2_build", name)) if f.endswith(".npz"))
        assert len(saved) == 9, saved
        dl = dict(fake_moabb.DOWNLOADS)
        man7, code7 = session2.prepare_session2(datasets=[name])
        e7 = man7["datasets"][name]
        new_dl = {k: v - dl.get(k, 0) for k, v in fake_moabb.DOWNLOADS.items() if v != dl.get(k, 0)}
        assert code7 == 0 and e7["status"] == "included" and e7["s3_test"].startswith("median"), (code7, e7)
        assert list(new_dl.values()) == [1] and list(new_dl)[0][1] == 1, new_dl                 # the probe subject only
        assert e7["n_subjects_s2"] == 9 and e7["n_trials_s2"] == sum(var.values())
        print(" 6. stopped by the 4.5.2 rule after all subjects were read: 4.5.3 includes the dataset from the saved files; "
              "only the probe subject is downloaded again")

        # 5: a dataset included by 4.5.2 (fixed counts, no S3 fields) is annotated without downloading
        cls.TRIALS = {}
        for f in os.listdir(config.PATHS["checkpoints"]):
            os.remove(os.path.join(config.PATHS["checkpoints"], f))
        data_io._build_dataset_from_moabb(name, config.CONFIG["DATASETS"][name], float(config.CONFIG["DATA"]["target_sfreq"]))
        shutil.rmtree(os.path.join(tmp, "mne_data"), ignore_errors=True)
        fresh()
        man4, code4 = session2.prepare_session2(datasets=[name])
        assert code4 == 0 and man4["datasets"][name]["s3_test"] == "modal"
        with open(session2.manifest_path(), "r", encoding="utf-8") as fh:
            m = json.load(fh)
        for k in ("s3_test", "s3_session1_modal", "s3_session1_deviations"):
            m["datasets"][name].pop(k)
        m.pop("amendments")
        m["code_version"] = "4.5.2"
        with open(session2.manifest_path(), "w", encoding="utf-8") as fh:
            json.dump(m, fh)
        ok, rows, _ = session2.check_manifest([name])
        assert not ok and any("amendments" in str(r.get("Status")) for r in rows), rows
        n_dl = sum(fake_moabb.DOWNLOADS.values())
        sha = m["datasets"][name]["file_sha256"]
        man5, code5 = session2.prepare_session2(datasets=[name])
        e5 = man5["datasets"][name]
        assert code5 == 0 and sum(fake_moabb.DOWNLOADS.values()) == n_dl, "downloaded again"
        assert e5["s3_test"] == "modal" and e5["s3_session1_deviations"] == 0 and "s3_annotated" in e5 and e5["file_sha256"] == sha
        assert man5["amendments"] == vs.amendments()
        ok, rows, _ = session2.check_manifest([name])
        assert ok, rows
        print(" 5. a 4.5.2 manifest without amendment 1 is refused by the analysis; the build annotates the included dataset "
              "(modal test) without a download and the same file")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    part1_hashes()
    part2_real_counts()
    part3_fixed_still_stops()
    part4_5_end_to_end()
    print("test_s3_amendment: passed")


if __name__ == "__main__":
    main()
