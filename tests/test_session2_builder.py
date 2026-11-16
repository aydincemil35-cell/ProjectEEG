"""v4.5 session-2 build (code/session2.py) on fake MNE/MOABB modules (tests/fake_moabb.py).

    python tests/test_session2_builder.py

The fake datasets return two sessions per subject; the second is shifted by +1 uV, so the test can tell them apart.
1. the session-1 checkpoint is built from the fake loader (data_io), then session 2 is built: the arrays are session 2
   (value = channel grid index + 1 uV (+1 uV session shift)), cut to the session-1 length, int subject ids, SHA-256 in
   the manifest, raw files deleted, every subject downloaded once
2. a network error on one subject is retried; a finished build is not redone (no further download)
3. rule S1: a loader that returns another number of trials for the first session than the checkpoint stops the build
   (exit code 2) and nothing is included
4. rule S2: subjects without a second session are recorded as excluded (few) or stop the build (more than 10%)
5. rule S3: trial counts: one deviating subject is recorded, too many stop the build; a subject with < 60 trials is
   excluded and recorded
6. load_session2 fails closed when the file changed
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

import fake_moabb  # noqa: E402


def run():
    tmp = tempfile.mkdtemp(prefix="projecteeg_v45_s2_")
    try:
        fake_moabb.install(tmp)
        config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                         cache_root=os.path.join(tmp, "cache"))
        config.ensure_dirs()
        import heldout
        import data_io
        import session2
        heldout.RETRY_SLEEP_S = 0
        session2.RETRY_SLEEP_S = 0
        dsm = sys.modules["moabb.datasets"]
        names = ["BNCI2014_001", "Lee2019_MI"]

        def _files(self, sub):                  # MOABB's folder layout: MNE-<code>-data (heldout_disk._dataset_folders)
            d = os.path.join(fake_moabb.ROOT["path"], "mne_data", f"MNE-{self.code.lower()}-data")
            return [os.path.join(d, f"S{sub:03d}_a.dat"), os.path.join(d, f"S{sub:03d}_b.dat")]
        for n in names:
            setattr(dsm, n, type(n, (getattr(dsm, n),), {"_files": _files}))
        for n in names:                                            # session-1 checkpoints from the fake loader
            getattr(dsm, n).DEFAULT_TRIALS = 80
            data_io._build_dataset_from_moabb(n, config.CONFIG["DATASETS"][n], float(config.CONFIG["DATA"]["target_sfreq"]))
        shutil.rmtree(os.path.join(tmp, "mne_data"), ignore_errors=True)       # raw files of the session-1 build are long gone
        fake_moabb.DOWNLOADS.clear()
        X1, y1, g1, ch1, _ = data_io.load_dataset("BNCI2014_001")
        assert X1.shape[0] == 9 * 80

        # --- 1 + 2: the build, a network error, a second run
        fake_moabb.FAIL_ONCE.add(("BNCI2014_001", 4))
        man, code = session2.prepare_session2(datasets=names)
        assert code == 0, (code, man.get("stopped"), {k: v.get("status") for k, v in man["datasets"].items()})
        e = man["datasets"]["BNCI2014_001"]
        assert e["status"] == "included" and e["n_subjects_s2"] == 9 and e["n_trials_s2"] == 9 * 80 and e["max_s1_check_diff_sd"] <= 0.001
        X2, y2, g2, ch2 = session2.load_session2("BNCI2014_001")
        assert X2.shape == (720, X1.shape[1], X1.shape[2]) and list(ch2) == list(ch1) and g2.dtype.kind == "i"
        assert sorted(set(g2.tolist())) == list(range(1, 10))
        grid = fake_moabb.GRID
        for c_i, c in enumerate(ch1):                              # channel grid index + 1 uV, + 1 uV session shift, + the small wave
            v = X2[:, c_i, :].mean()
            assert abs(v - (grid.index(c) + 1 + 1.0)) < 0.2, (c, v)
            assert abs(X1[:, c_i, :].mean() - (grid.index(c) + 1)) < 0.2
        assert not np.array_equal(X1[:80], X2[:80])
        dl = {k: v for k, v in fake_moabb.DOWNLOADS.items() if k[0] == "BNCI2014_001"}
        assert all(v == 1 for v in dl.values()) and len(dl) == 9, dl                     # each subject downloaded once
        leftovers = [f for d, _, fs in os.walk(os.path.join(tmp, "mne_data")) for f in fs]
        assert not leftovers, leftovers[:5]                                              # raw files deleted
        n_dl = sum(fake_moabb.DOWNLOADS.values())
        man2, code2 = session2.prepare_session2(datasets=names)
        assert code2 == 0 and sum(fake_moabb.DOWNLOADS.values()) == n_dl                  # nothing downloaded again
        assert man2["manifest_hash"] == man["manifest_hash"]
        print(" 1-2 build, retry, resume: OK")

        # --- 6 (early): fail closed
        p = session2.final_file("BNCI2014_001")
        with open(p, "ab") as fh:
            fh.write(b"x")
        try:
            session2.load_session2("BNCI2014_001")
            raise AssertionError("a changed file was accepted")
        except RuntimeError as ex:
            assert "differs" in str(ex)
        ok, rows, _ = session2.check_manifest(["BNCI2014_001"])
        assert not ok
        print(" 6 SHA-256 check: OK")

        # --- 3: rule S1
        def fresh():
            shutil.rmtree(session2.data_dir(), ignore_errors=True)
            shutil.rmtree(os.path.join(config.PATHS["cache"], "session2_build"), ignore_errors=True)
            if os.path.exists(session2.manifest_path()):
                os.remove(session2.manifest_path())
        fresh()
        dsm.BNCI2014_001.TRIALS = {4: 70}
        man3, code3 = session2.prepare_session2(datasets=["BNCI2014_001"])
        dsm.BNCI2014_001.TRIALS = {}
        assert code3 == 2 and man3["datasets"]["BNCI2014_001"]["status"] == "stopped" and "rule S1" in man3["datasets"]["BNCI2014_001"]["reason"], man3
        assert not os.path.exists(session2.final_file("BNCI2014_001"))
        print(" 3 rule S1: OK")

        # --- 4, 5: rules S2 / S3 through a wrapped reader (the fake gives equal counts in both sessions)
        orig = session2.read_sessions

        def wrap(drop_session2=(), cut=None):
            def f(paradigm, dataset_obj, sub, *a, **k):
                r = orig(paradigm, dataset_obj, sub, *a, **k)
                if sub in drop_session2:
                    r["X1"] = r["y1"] = None
                    r["n_sessions"] = 1
                if cut and sub in cut and r.get("X1") is not None:
                    r["X1"], r["y1"] = r["X1"][:cut[sub]], r["y1"][:cut[sub]]
                return r
            return f
        # Lee2019_MI has 54 subjects: 3 without session 2 (5.6%), one with 70 trials (12.5% below the mode, recorded), one with 40 (excluded)
        fresh()
        session2.read_sessions = wrap(drop_session2=(2, 9, 30), cut={7: 70, 11: 40})
        man4, code4 = session2.prepare_session2(datasets=["Lee2019_MI"])
        e4 = man4["datasets"]["Lee2019_MI"]
        assert code4 == 0 and e4["status"] == "included", (code4, e4.get("reason"))
        assert e4["n_subjects_s2"] == 54 - 3 - 1 and set(e4["excluded_subjects"]) == {"2", "9", "30", "11"}, e4["excluded_subjects"]
        assert "7" in e4["count_deviations"] and "11" in e4["count_deviations"] and e4["modal_trials"] == 80
        _, _, g, _ = session2.load_session2("Lee2019_MI")
        assert 2 not in g and 11 not in g and 7 in g
        print(" 4-5 recorded exclusions: OK")
        # BNCI2014_001: 1 of 9 without session 2 is 11% (> 10%) -> stop
        fresh()
        session2.read_sessions = wrap(drop_session2=(3,))
        man5, code5 = session2.prepare_session2(datasets=["BNCI2014_001"])
        assert code5 == 2 and "rule S2" in man5["datasets"]["BNCI2014_001"]["reason"], man5["datasets"]["BNCI2014_001"]
        fresh()
        session2.read_sessions = wrap(cut={3: 60})
        man6, code6 = session2.prepare_session2(datasets=["BNCI2014_001"])
        assert code6 == 2 and "rule S3" in man6["datasets"]["BNCI2014_001"]["reason"], man6["datasets"]["BNCI2014_001"]
        session2.read_sessions = orig
        print(" 4-5 stops: OK")
        print(" test_session2_builder: OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
