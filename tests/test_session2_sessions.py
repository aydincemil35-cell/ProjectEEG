"""Release 4.5.2: the session-2 build reads sessions 1 and 2 of every dataset.

    python tests/test_session2_sessions.py

The session-1 settings limit Stieger2021's loader to its first session (CONFIG["DATASETS"]["Stieger2021"]
["init_kwargs"]["sessions"] = [1]). In 4.5.0-4.5.1 the session-2 build used that object, so MOABB returned session 1
only and rule S2 would have stopped the build. Checks:
1. Stieger2021 is created with the session-1 settings except sessions = [1, 2]; config.py is not changed.
2. Lee2019_MI and BNCI2014_001 are created exactly as for session 1.
3. A loader that still selects fewer than 2 sessions stops the build (session2.Stop).
4. A fake Stieger2021 loader that honours `sessions` returns two sessions to read_sessions' order rule.
5. An incomplete pair of session files left by an interrupted run is deleted before the subject is read.
6. Release 4.5.3: the test writes its log to a temporary folder (in 4.5.2 it wrote two lines into the project's
   results/logs/v45_build.log, which then shipped in the release zip).
"""
import os
import sys
import copy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)

import config  # noqa: E402
import data_io  # noqa: E402
import heldout_disk as HD  # noqa: E402
import session2  # noqa: E402


class FakeStieger:
    def __init__(self, interval=None, sessions=None, fix_bads=True):
        self.interval, self.fix_bads = interval, fix_bads
        self.sessions = sessions
        self.subject_list = list(range(1, 63))


class FakeLee:
    def __init__(self, train_run=True, test_run=None, resting_state=False, sessions=None):
        self.sessions = (1, 2) if sessions is None else sessions
        self.subject_list = list(range(1, 55))


class FakeBNCI:
    def __init__(self):
        self.subject_list = list(range(1, 10))


def main():
    # release 4.5.3: the session-2 log of this test goes to a temporary folder, never to the project's results/logs
    import tempfile
    tmp_root = tempfile.mkdtemp(prefix="pe453_sessions_")
    project_log = os.path.join(ROOT, "results", "logs", "v45_build.log")
    log_before = os.path.getsize(project_log) if os.path.exists(project_log) else None
    config.set_paths(results_root=os.path.join(tmp_root, "results"), data_root=os.path.join(tmp_root, "data"),
                     cache_root=os.path.join(tmp_root, "cache"))
    before = copy.deepcopy(config.CONFIG["DATASETS"])
    classes = {"Stieger2021": FakeStieger, "Lee2019_MI": FakeLee, "BNCI2014_001": FakeBNCI}
    calls = []
    orig_cls, orig_attach = data_io._moabb_dataset_class, HD.attach_store

    def fake_class(name):
        calls.append(name)
        return classes.get(name)
    data_io._moabb_dataset_class = fake_class
    HD.attach_store = lambda ds: None
    try:
        st = session2._dataset_for_session2("Stieger2021")
        assert st.sessions == [1, 2], st.sessions
        assert st.interval == [0, 3] and st.fix_bads is True       # every other session-1 setting kept
        assert config.CONFIG["DATASETS"] == before, "config changed"
        assert config.CONFIG["DATASETS"]["Stieger2021"]["init_kwargs"]["sessions"] == [1]
        print(" 1. Stieger2021: session-1 settings (interval [0, 3], fix_bads) with sessions [1, 2]; config.py unchanged")
        lee = session2._dataset_for_session2("Lee2019_MI")
        assert tuple(lee.sessions) == (1, 2)
        bnci = session2._dataset_for_session2("BNCI2014_001")
        assert not hasattr(bnci, "sessions")
        print(" 2. Lee2019_MI (sessions 1, 2 by default) and BNCI2014_001 created as for session 1")
        saved = dict(session2.SESSIONS_V45)
        session2.SESSIONS_V45.clear()
        try:
            session2._dataset_for_session2("Stieger2021")
            raise AssertionError("a loader limited to session 1 was accepted")
        except session2.Stop as e:
            assert "limited to session(s) [1]" in str(e), e
        finally:
            session2.SESSIONS_V45.update(saved)
        print(" 3. a loader limited to one session stops the build (fail closed)")
    finally:
        data_io._moabb_dataset_class, HD.attach_store = orig_cls, orig_attach
    import numpy as np
    import pandas as pd

    class Paradigm:
        def get_data(self, dataset, subjects):
            ses = list(dataset.sessions)
            n = 6
            X = np.zeros((n * len(ses), 3, 400), dtype=np.float32)
            for i, s in enumerate(ses):
                X[i * n:(i + 1) * n] += s
            y = np.array(["left_hand", "right_hand"] * (n // 2) * len(ses))
            meta = pd.DataFrame({"session": [str(s - 1) for s in ses for _ in range(n)]})
            return X, y, meta
    r = session2.read_sessions(Paradigm(), FakeStieger(sessions=[1, 2]), 1, None, 0.5, 3.0, 160.0)
    assert r["n_sessions"] == 2 and r["X0"] is not None and r["X1"] is not None, r.keys()
    assert float(r["X0"].mean()) < float(r["X1"].mean())       # session 1 first, session 2 second
    r1 = session2.read_sessions(Paradigm(), FakeStieger(sessions=[1]), 1, None, 0.5, 3.0, 160.0)
    assert r1["n_sessions"] == 1 and r1["X1"] is None            # what 4.5.0-4.5.1 would have seen
    print(" 4. with sessions [1, 2] read_sessions returns sessions 1 and 2 in order; with [1] only one (the 4.5.1 defect)")
    # 5. an interrupted run left only S7_Session_1.mat: it is deleted before subject 7 is read; complete sets and other
    #    subjects' files stay
    import tempfile
    import shutil
    base = tempfile.mkdtemp(prefix="pe452_")
    for f in ("S7_Session_1.mat", "S8_Session_1.mat", "S8_Session_2.mat", "S7_Session_3.mat", "S70_Session_1.mat"):
        open(os.path.join(base, f), "wb").write(b"x")
    gone = session2.clear_incomplete_sessions("Stieger2021", None, 7, base=base)
    assert [os.path.basename(f) for f in gone] == ["S7_Session_1.mat"], gone
    assert sorted(os.listdir(base)) == ["S70_Session_1.mat", "S7_Session_3.mat", "S8_Session_1.mat", "S8_Session_2.mat"]
    assert session2.clear_incomplete_sessions("Stieger2021", None, 8, base=base) == []
    assert session2.clear_incomplete_sessions("Lee2019_MI", None, 7, base=base) == []
    shutil.rmtree(base, ignore_errors=True)
    print(" 5. an incomplete pair of Stieger2021 session files (interrupted run) is deleted before the subject is read")
    log_after = os.path.getsize(project_log) if os.path.exists(project_log) else None
    assert log_after == log_before, "the test wrote to the project's results/logs/v45_build.log"
    assert os.path.exists(os.path.join(tmp_root, "results", "logs", "v45_build.log"))
    shutil.rmtree(tmp_root, ignore_errors=True)
    print(" 6. the test's log lines went to a temporary folder, not to the project's results/logs (4.5.2 packaging defect)")
    print("test_session2_sessions: passed")


if __name__ == "__main__":
    main()
