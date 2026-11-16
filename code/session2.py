"""
ProjectEEG v4.5 - session 2 of the three development datasets: build (data environment) and load (analysis environment)
(docs/DEV_PLAN_V45.md, section 3).

The session-1 checkpoints of Lee2019_MI, BNCI2014_001 and Stieger2021 are the ones of v4.1-v4.4. Session 2 is the second
session MOABB returns for each subject, built with exactly the steps of the session-1 build (data_io._moabb_subject_arrays:
window 0.5-4.0 s after the start of the imagery interval, float32, label 1 = right hand, channels in the grid order).

Fail-closed rules (new from the Zhou2020 defect of v4.4; none of them looks at a classification result):
  S1  Reproduction of session 1. MOABB returns all sessions of a subject in one call; the first one must reproduce the
      subject's rows in the session-1 checkpoint (same number of trials, labels equal, signal within 0.001 SD). It is
      checked for EVERY subject, not only subjects 1-2. A mismatch stops the build: the session order or the loader is not
      what built the checkpoint, so "second session" would be unproven.
  S2  Session 2 must exist. A subject with a single session is recorded as excluded with that reason; if more than
      max_count_deviations of the subjects are in that position the build stops (a loader problem looks like this).
  S3  Trial counts (with amendment 1, docs/DEV_PLAN_V45_AMENDMENT_1.md, release 4.5.3). The modal-count test is first
      applied to the session-1 checkpoint. If it passes there (fixed counts: Lee2019_MI, BNCI2014_001), then against the
      dataset's modal session-2 count a subject deviating by more than trial_count_tolerance is recorded and if more than
      max_count_deviations of the subjects deviate the build stops. If it fails there (counts vary by design: Stieger2021,
      where MOABB rejects trials shorter than the window), the median session-2 count must lie within
      AMENDMENT_1['s3_median_tolerance'] of the median session-1 count; deviations from the modal count are still recorded.
      Subjects with fewer than min_trials_session2 left/right trials are excluded and recorded (more than
      max_count_deviations of them stops the build).
  S4  The window must be at least as long as the session-1 data; session-2 data are cut to the session-1 length.
  S5  Nothing is dropped silently: data/v45_manifest.json lists every subject, its trials, sessions seen and check values.
The files are deleted subject by subject after their epochs are saved (heldout_disk policy), as in the held-out builds.
Every step is resumable: run the same command again.
"""
import os
import gc
import json
import time
import shutil
import hashlib
import traceback
from datetime import datetime

import numpy as np

from config import CONFIG, PATHS, RUNTIME, CODE_RELEASE, logger
import heldout as H
import heldout_disk as HD
from v45_settings import V45, AMENDMENT_1, settings_hash, plan_hash, amendments

# Datasets whose files are not covered by heldout_disk.RAW_POLICY: the new files of a subject are deleted after its read
EXTRA_RAW_POLICY = {"Lee2019_MI": "new_files", "BNCI2014_001": "new_files"}
# Download per subject, sessions 1 and 2 together (only shown in the log). Stieger2021: figshare 13123148, files
# S<n>_Session_1.mat + S<n>_Session_2.mat of all 62 subjects = 77.5 GB (listing read 2026-11-11). Lee2019_MI: NEMAR's
# copy nm000338 is 60.8 GB for 54 subjects (GigaDB's .mat files, which MOABB reads, were not measured). BNCI2014_001:
# not measured, small.
APPROX_GB_PER_SUBJECT = {"Lee2019_MI": 1.1, "BNCI2014_001": 0.06, "Stieger2021": 1.25}
# 4.5.2: the session-1 settings limit some loaders to their first session (CONFIG["DATASETS"]["Stieger2021"]
# ["init_kwargs"]["sessions"] = [1], so that the other 6-10 sessions were never downloaded). Session 2 needs sessions 1
# (rule S1) and 2. config.py is frozen, so the override lives here; every other loader setting stays as for session 1.
SESSIONS_V45 = {"Stieger2021": [1, 2]}
MAX_ATTEMPTS = 4
RETRY_SLEEP_S = 20


class Stop(RuntimeError):
    """A rule of the plan stops the build (exit code 2); nothing is saved as a result."""


class Pending(RuntimeError):
    """Some subjects failed in this run but have attempts left: run the same command again (exit code 1)."""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    line = f" [session 2] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "v45_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


def _root():
    """data/ - or, in the smoke test, a folder inside results_smoke/ so that stand-in data never sit next to real ones."""
    return os.path.join(PATHS["results"], "v45_smoke_data") if RUNTIME.get("smoke") else PATHS["data"]


def manifest_path():
    return os.path.join(_root(), "v45_manifest.json")


def data_dir():
    return os.path.join(_root(), "session2")


def staging_dir(ds):
    return os.path.join(PATHS["cache"], "session2_build", ds)


def final_file(ds):
    return os.path.join(data_dir(), f"{ds}_session2.npz")


def manifest_hash(man):
    core = {k: man.get(k) for k in ("version", "settings_hash", "plan_hash", "datasets")}
    for e in core["datasets"].values():
        e.pop("updated", None)
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def load_manifest():
    return H._load_json(manifest_path(), None)


def _write_manifest(man):
    man["complete"] = all(e.get("status") in ("included", "excluded") for e in man["datasets"].values()) and \
        all(d in man["datasets"] for d in V45["datasets"])
    man["included"] = [k for k, e in man["datasets"].items() if e.get("status") == "included"]
    man["updated"] = _now()
    man["manifest_hash"] = manifest_hash(json.loads(json.dumps(man, default=str)))
    H._atomic_json(manifest_path(), man)
    return man


# =============================================================================================
# Reading one subject: both sessions, the first one against the checkpoint
# =============================================================================================
def _crop(X_sub, labels_sub, act_tmin, act_tmax, sfreq):
    """The window and label steps of data_io._moabb_subject_arrays."""
    n_total = X_sub.shape[2]
    start = min(max(0, int(round(act_tmin * sfreq))), max(0, n_total - 16))
    end = min(n_total, int(round(act_tmax * sfreq)))
    if end - start < 16:
        start, end = 0, n_total
    Xc = X_sub[:, :, start:end].astype(np.float32, copy=False)
    lab = np.asarray([str(v).lower() for v in labels_sub])
    y = np.where(np.char.find(lab, "right") >= 0, 1, 0).astype(np.int64)
    return Xc, y


def read_sessions(paradigm, dataset_obj, sub, ch_perm, act_tmin, act_tmax, sfreq, wanted=(0, 1)):
    """{'names': session names in MOABB order, 'n_sessions', 'X0','y0' (session 1), 'X1','y1' (session 2) or None}."""
    X_sub, labels_sub, meta = paradigm.get_data(dataset=dataset_obj, subjects=[sub])
    if len(X_sub) == 0:
        return {"names": [], "n_sessions": 0, "reason": "no epochs"}
    if ch_perm is not None and len(ch_perm) == X_sub.shape[1]:
        X_sub = X_sub[:, ch_perm, :]
    labels_sub = np.asarray(labels_sub)
    if "session" not in meta.columns:
        return {"names": [], "n_sessions": 0, "reason": "MOABB returned no session column"}
    names = list(dict.fromkeys(meta["session"].tolist()))
    out = {"names": [str(n) for n in names], "n_sessions": len(names), "epoch_samples": int(X_sub.shape[2])}
    for k in wanted:
        if k >= len(names):
            out[f"X{k}"] = out[f"y{k}"] = None
            continue
        m = (meta["session"] == names[k]).to_numpy()
        out[f"X{k}"], out[f"y{k}"] = _crop(X_sub[m], labels_sub[m], act_tmin, act_tmax, sfreq)
    return out


def check_session1(X_new, y_new, X_ckpt, y_ckpt, t1):
    """Rule S1 for one subject: (ok, max abs difference in SD of the checkpoint rows, text)."""
    if X_new is None:
        return False, np.nan, "no first session"
    if len(y_new) != len(y_ckpt):
        return False, np.nan, f"{len(y_new)} trials in the first session read now, {len(y_ckpt)} in the checkpoint"
    if X_new.shape[2] < t1:
        return False, np.nan, f"first session has {X_new.shape[2]} samples (< {t1} in the checkpoint)"
    if not np.array_equal(y_new, y_ckpt):
        return False, np.nan, "labels of the first session differ from the checkpoint"
    from data_io import ensure_microvolt_scale
    a = ensure_microvolt_scale(X_new[:, :, :t1])
    sd = float(np.std(X_ckpt))
    diff = float(np.max(np.abs(a - X_ckpt)) / sd) if sd > 0 else np.inf
    tol = float(V45["env_check"]["max_abs_diff_sd"])
    return diff <= tol, diff, ("" if diff <= tol else f"signal differs from the checkpoint by {diff:.4f} SD (> {tol})")


# =============================================================================================
# One dataset
# =============================================================================================
class State:
    def __init__(self, ds):
        self.ds = ds
        self.dir = staging_dir(ds)
        self.path = os.path.join(self.dir, "status.json")
        self.state = H._load_json(self.path, {"dataset": ds, "subjects": {}, "created": _now()})

    def save(self):
        self.state["updated"] = _now()
        H._atomic_json(self.path, self.state)

    def file(self, sub):
        return os.path.join(self.dir, f"S{int(sub):04d}.npz")

    def sub(self, sub):
        return self.state["subjects"].setdefault(str(sub), {"status": "pending", "attempts": 0})

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def _checkpoint_arrays(ds):
    from data_io import load_dataset
    X, y, groups, ch_names, _ = load_dataset(ds)
    return np.asarray(X), np.asarray(y), np.asarray(groups), [str(c) for c in ch_names]


def _dataset_for_session2(ds):
    """MOABB dataset object for the session-2 build: exactly the session-1 settings (heldout.ds_cfg_for: class and
    init_kwargs, local NEMAR store attached), except that a loader limited to its first session reads sessions 1 and 2
    (SESSIONS_V45). Fail closed: a loader that still selects fewer than 2 sessions stops the build (release 4.5.2;
    4.5.0-4.5.1 used the session-1 object, so Stieger2021 returned session 1 only and rule S2 would have stopped it)."""
    from data_io import _instantiate_moabb_dataset
    cfg = H.ds_cfg_for(ds)
    kw = dict(cfg.get("init_kwargs") or {})
    if ds in SESSIONS_V45:
        kw["sessions"] = list(SESSIONS_V45[ds])
    obj = _instantiate_moabb_dataset(cfg.get("moabb_class", ds), init_kwargs=kw or None)
    HD.attach_store(obj)
    sel = getattr(obj, "sessions", None)
    if sel is not None and not isinstance(sel, (str, bytes)) and len(list(sel)) < 2:
        raise Stop(f"{ds}: the loader is limited to session(s) {list(sel)}, so session 2 cannot be read")
    return obj


def _session_of(path):
    return int(os.path.basename(path).split("_")[2].split(".")[0])


def clear_incomplete_sessions(ds, dataset_obj, sub, base=None):
    """4.5.2: Stieger2021's loader reads the subject's session files already on disk and then downloads nothing
    (moabb Stieger2021.data_path: 'if local: return local'). If a run stopped between the two files of a subject,
    session 1 alone would be read and the subject excluded wrongly ('only 1 session'). An incomplete set of the
    wanted session files is therefore deleted before the subject is read, so both files are downloaded again.
    Returns the deleted paths."""
    if ds not in SESSIONS_V45:
        return []
    import glob
    if base is None:
        from moabb.datasets.download import get_dataset_path
        base = os.path.join(get_dataset_path(dataset_obj.code, None), f"MNE-{dataset_obj.code}-data")
    want = set(SESSIONS_V45[ds])
    present = []
    for f in glob.glob(os.path.join(base, f"S{int(sub)}_Session_*.mat")):
        try:
            if _session_of(f) in want:
                present.append(f)
        except (IndexError, ValueError):
            continue
    if not present or {_session_of(f) for f in present} == want:
        return []
    for f in present:
        os.remove(f)
    _log(f"{ds} subject {sub}: only session file(s) {sorted(_session_of(f) for f in present)} of {sorted(want)} were on "
         "disk (an earlier run stopped between them); deleted, so both are downloaded again")
    return present


def _dataset_setup(ds, ch_ckpt, state):
    """MOABB dataset, paradigm and channel permutation, exactly as the session-1 build; the channel names must be the
    checkpoint's. The files of the probe subject (the first one, read here) are snapshotted first so that they are
    deleted with the subject's other files. Returns (dataset, paradigm, ch_perm, subjects, probe subject, snapshot)."""
    from data_io import _probe_channels, _channel_permutation, resolve_dataset_channels
    dataset_obj = _dataset_for_session2(ds)
    subjects = list(dataset_obj.subject_list)
    clear_incomplete_sessions(ds, dataset_obj, subjects[0])
    probe_snap = HD.before_subject(ds, dataset_obj, state, subjects[0])
    errors = []
    avail, probe_sub = _probe_channels(dataset_obj, subjects[:1], errors=errors)
    if not avail:
        if any("DiskSpaceLow" in x for x in errors):
            raise H.DiskSpaceLow("; ".join(errors))
        raise RuntimeError("the first subject could not be read: " + ("; ".join(errors) if errors else "no EEG channels"))
    canonical, matched, _ = resolve_dataset_channels(avail, CONFIG.get("CHANNEL_MODE", "sensorimotor_21"))
    if [str(c) for c in canonical] != list(ch_ckpt):
        raise Stop(f"{ds}: the channels of the loader ({list(canonical)}) are not those of the session-1 checkpoint ({list(ch_ckpt)})")
    paradigm = H._make_paradigm(matched)
    ch_perm = _channel_permutation(paradigm, dataset_obj, probe_sub, canonical, avail, matched)
    return dataset_obj, paradigm, ch_perm, subjects, probe_sub, probe_snap


def _subject_map(ds, subjects):
    from data_io import _format_subject_group_id, subject_number
    return {subject_number(_format_subject_group_id(ds, s)): s for s in subjects}


def _build_dataset(ds, man, X1, y1, g1, ch1):
    """Reads session 2 of every subject of the checkpoint, subject by subject. Returns False if the disk stops it."""
    e = man["datasets"][ds]
    st = State(ds)
    t1 = int(X1.shape[2])
    cfg = H.ds_cfg_for(ds)
    tmin, tmax = float(cfg.get("active_tmin", 0.5)), float(cfg.get("active_tmax", 4.0))
    sfreq = float(CONFIG["DATA"]["target_sfreq"])
    for name, pol in EXTRA_RAW_POLICY.items():
        HD.RAW_POLICY.setdefault(name, pol)
    dataset_obj, paradigm, ch_perm, subjects, probe_sub, probe_snap = _dataset_setup(ds, ch1, st.state)
    smap = _subject_map(ds, subjects)
    ckpt_subjects = sorted(int(s) for s in np.unique(g1))
    missing = [s for s in ckpt_subjects if s not in smap]
    if missing:
        raise Stop(f"{ds}: subjects {missing} of the session-1 checkpoint are not in the loader's subject list")
    pending = [s for s in ckpt_subjects if st.sub(s)["status"] not in ("ok", "excluded")]
    _log(f"{ds}: reading session 2 of {len(pending)} of {len(ckpt_subjects)} subjects "
         f"(about {APPROX_GB_PER_SUBJECT.get(ds, 1.0):.2f} GB download each; files deleted after each subject)")
    t_start, n_done = time.perf_counter(), 0
    for s in pending:
        sub = smap[s]
        ss = st.sub(s)
        H._check_space(ds, st.state)
        ok_read = False
        for attempt in range(2):
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            before = H._root_entries()
            snap = None
            try:
                clear_incomplete_sessions(ds, dataset_obj, sub)
                snap = probe_snap if (sub == probe_sub and attempt == 0) else HD.before_subject(ds, dataset_obj, st.state, sub)
                r = read_sessions(paradigm, dataset_obj, sub, ch_perm, tmin, tmax, sfreq)
                H._track_new(st.state, before)
                m1 = g1 == s
                good, diff, txt = check_session1(r.get("X0"), r.get("y0"), X1[m1], y1[m1], t1)
                ss.update({"sessions": r["names"], "n_sessions": r["n_sessions"], "s1_check_diff_sd": None if not np.isfinite(diff) else diff,
                           "s1_check_ok": bool(good), "s1_check_text": txt})
                if not good and r.get("X0") is not None:
                    raise Stop(f"{ds} subject {s}: rule S1 - the first session read now does not reproduce the checkpoint: {txt}")
                if r.get("X1") is None:
                    ss.update({"status": "excluded", "trials": 0, "reason": f"only {r['n_sessions']} session(s) in the deposit"})
                else:
                    X2, y2 = r["X1"], r["y1"]
                    if X2.shape[2] < t1:
                        raise Stop(f"{ds} subject {s}: rule S4 - session 2 has {X2.shape[2]} samples (< {t1} of session 1)")
                    os.makedirs(st.dir, exist_ok=True)
                    tmp = st.file(s)[:-4] + f".{os.getpid()}.tmp.npz"
                    np.savez(tmp, X=X2[:, :, :t1], y=y2)
                    os.replace(tmp, st.file(s))
                    ss.update({"status": "ok", "trials": int(len(y2)), "class_counts": [int(np.sum(y2 == 0)), int(np.sum(y2 == 1))],
                               "samples": int(X2.shape[2]), "reason": ""})
                HD.after_subject(ds, dataset_obj, st.state, sub, snap)
                ok_read = True
                break
            except H.DiskSpaceLow:
                ss["attempts"] = max(0, int(ss.get("attempts", 1)) - 1)
                st.save()
                raise
            except Stop:
                H._track_new(st.state, before)
                st.save()
                raise
            except Exception as ex:
                H._track_new(st.state, before)
                err = f"{type(ex).__name__}: {ex}"
                logger.warning(traceback.format_exc())
                _log(f"{ds} subject {s}: attempt {attempt + 1} FAILED - {err[:400]}")
                try:
                    HD.after_subject(ds, dataset_obj, st.state, sub, snap)
                except Exception:
                    pass
                ss["error"] = err[:500]
                if attempt == 0:
                    time.sleep(RETRY_SLEEP_S)
        if not ok_read:
            if int(ss.get("attempts", 0)) >= MAX_ATTEMPTS:
                ss.update({"status": "failed", "reason": f"build failed after {ss['attempts']} attempts: {ss.get('error', '')[:200]}"})
        st.save()
        gc.collect()
        n_done += 1
        if n_done % 5 == 0 or s == pending[-1]:
            el = (time.perf_counter() - t_start) / 60
            _log(f"{ds}: {n_done}/{len(pending)} subjects ({el:.1f} min)")
    if probe_sub is not None and not any(smap.get(s) == probe_sub for s in pending):
        HD.after_subject(ds, dataset_obj, st.state, probe_sub, probe_snap)       # finished earlier; the probe read its files again
    st.save()
    return st, ckpt_subjects


def s3_count_test(s1_counts, s2_counts, n):
    """Rule S3, the trial-count part (plan section 3 with amendment 1). No classification result is used.
    s1_counts: {subject: trials in the session-1 checkpoint} for every subject of the checkpoint; s2_counts: {subject:
    session-2 trials} for the subjects with a second session; n: number of subjects of the checkpoint.
    Returns the test used ('modal' or 'median (amendment 1)'), its values and 'stop' (None, or the reason)."""
    tol = float(V45["trial_count_tolerance"])
    max_dev = float(V45["max_count_deviations"])

    def modal_deviations(counts):
        a = np.array(list(counts.values()), dtype=np.int64)
        if not len(a):
            return 0, {}
        modal = int(np.bincount(a).argmax())
        return modal, {s: int(v) for s, v in counts.items() if modal and abs(v - modal) > tol * modal}
    m1, d1 = modal_deviations(s1_counts)
    m2, d2 = modal_deviations(s2_counts)
    out = {"s3_session1_modal": m1, "s3_session1_deviations": len(d1), "modal_trials": m2,
           "count_deviations": {str(k): v for k, v in sorted(d2.items())}, "stop": None}
    if len(d1) <= max_dev * n:
        out["s3_test"] = "modal"
        if len(d2) > max_dev * n:
            out["stop"] = (f"rule S3 - {len(d2)} of {n} subjects deviate by more than {tol:.0%} from the modal session-2 trial count "
                           f"({m2}): {dict(sorted(d2.items()))}")
        return out
    mtol = float(AMENDMENT_1["s3_median_tolerance"])
    med1 = float(np.median(list(s1_counts.values()))) if s1_counts else float("nan")
    med2 = float(np.median(list(s2_counts.values()))) if s2_counts else float("nan")
    rel = (med2 - med1) / med1 if med1 else float("nan")
    out.update({"s3_test": "median (amendment 1)", "s3_median_s1": med1, "s3_median_s2": med2,
                "s3_median_rel_diff": None if not np.isfinite(rel) else round(float(rel), 4)})
    if not (np.isfinite(rel) and abs(rel) <= mtol):
        out["stop"] = (f"rule S3 (amendment 1) - the median session-2 trial count ({med2:g}) differs by {rel:+.1%} from the median "
                       f"session-1 count ({med1:g}); at most {mtol:.0%} is allowed")
    return out


def _s3_fields(s3):
    return {k: v for k, v in s3.items() if k != "stop"}


def annotate_s3(ds, man):
    """Release 4.5.3: a dataset included by 4.5.2 (before amendment 1) gets the S3 fields of the amended rule, computed from
    its session-1 checkpoint and its session-2 file (subjects included). The file itself is not changed. If the amended
    rule would stop the dataset, the build stops (fail closed)."""
    e = man["datasets"][ds]
    if "s3_test" in e:
        return
    _, _, g1, _ = _checkpoint_arrays(ds)
    with np.load(final_file(ds), allow_pickle=True) as z:
        g2 = [str(x) for x in z["groups"].tolist()]
    from data_io import subject_number
    ckpt_subjects = sorted(int(s) for s in np.unique(g1))
    s1_counts = {s: int(np.sum(g1 == s)) for s in ckpt_subjects}
    s2n = np.array([subject_number(x) for x in g2], dtype=np.int64)
    s2_counts = {int(s): int(np.sum(s2n == s)) for s in np.unique(s2n)}
    s3 = s3_count_test(s1_counts, s2_counts, len(ckpt_subjects))
    if s3["stop"]:
        raise Stop(f"{ds}: {s3['stop']} (amended rule applied to the dataset included by release 4.5.2)")
    if s3["modal_trials"] != e.get("modal_trials") or s3["count_deviations"] != e.get("count_deviations", {}):
        raise Stop(f"{ds}: the S3 values recomputed from the session-2 file ({s3['modal_trials']}, {s3['count_deviations']}) differ "
                   f"from the manifest ({e.get('modal_trials')}, {e.get('count_deviations')})")
    e.update(_s3_fields(s3))
    e["s3_annotated"] = f"release {CODE_RELEASE}: amended S3 values computed from the checkpoint and the session-2 file"
    _log(f"{ds}: S3 under amendment 1 - test {s3['s3_test']} (session-1 checkpoint: {s3['s3_session1_deviations']} of "
         f"{len(ckpt_subjects)} subjects off the modal count {s3['s3_session1_modal']}); unchanged, not rebuilt")


def audit_and_assemble(ds, man, st, ckpt_subjects, X1, g1):
    """Rules S2, S3 and the final file. Returns the manifest entry (status 'included', or raises Stop)."""
    e = man["datasets"][ds]
    min_tr = int(V45["min_trials_session2"])
    max_dev = float(V45["max_count_deviations"])
    subs = {s: st.sub(s) for s in ckpt_subjects}
    pending = [s for s, v in subs.items() if v["status"] not in ("ok", "excluded", "failed")]
    if pending:
        raise Pending(f"{ds}: subjects {pending} are not built yet")
    failed = {s: v for s, v in subs.items() if v["status"] == "failed"}
    if failed:
        raise Stop(f"{ds}: subjects {sorted(failed)} could not be built ({next(iter(failed.values())).get('reason', '')}); "
                   "not excluded silently - run again, or send results/logs/v45_build.log")
    n = len(ckpt_subjects)
    no_s2 = [s for s, v in subs.items() if v["status"] == "excluded"]
    if len(no_s2) > max_dev * n:
        raise Stop(f"{ds}: rule S2 - {len(no_s2)} of {n} subjects have no second session ({len(no_s2) / n:.0%} > {max_dev:.0%})")
    ok = {s: v for s, v in subs.items() if v["status"] == "ok"}
    s1_counts = {s: int(np.sum(np.asarray(g1) == s)) for s in ckpt_subjects}
    s3 = s3_count_test(s1_counts, {s: int(v["trials"]) for s, v in ok.items()}, n)
    if s3["stop"]:
        e.update(_s3_fields(s3))
        raise Stop(f"{ds}: {s3['stop']}")
    short = {s: v["trials"] for s, v in ok.items() if v["trials"] < min_tr or min(v["class_counts"]) < 1}
    if len(short) > max_dev * n:
        raise Stop(f"{ds}: rule S3 - {len(short)} of {n} subjects have fewer than {min_tr} left/right trials (or one class only) in session 2")
    use = [s for s in ckpt_subjects if s in ok and s not in short]
    if len(use) < 5:
        raise Stop(f"{ds}: only {len(use)} subjects with a usable session 2")
    Xs, ys, gs = [], [], []
    from data_io import ensure_microvolt_scale, _format_subject_group_id
    for s in use:
        with np.load(st.file(s)) as z:
            Xs.append(z["X"])
            ys.append(z["y"])
        gs.extend([_format_subject_group_id(ds, s)] * len(ys[-1]))
    X2 = ensure_microvolt_scale(np.concatenate(Xs, axis=0))
    y2 = np.concatenate(ys).astype(np.int64)
    os.makedirs(data_dir(), exist_ok=True)
    path = final_file(ds)
    tmp = path[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, X=X2, y=y2, groups=np.array(gs), ch_names=np.array(man["datasets"][ds].get("ch_names", [])))
    os.replace(tmp, path)
    e.update({"status": "included", "n_subjects_s1": n, "n_subjects_s2": len(use), "n_trials_s2": int(len(y2)),
              **_s3_fields(s3),
              "excluded_subjects": {str(s): (subs[s].get("reason") or f"{subs[s]['trials']} trials (< {min_tr})")
                                    for s in sorted(set(no_s2) | set(short))},
              "sessions_read": sorted({tuple(v.get("sessions", [])[:2]) for v in subs.values() if v.get("sessions")}),
              "max_s1_check_diff_sd": max([v["s1_check_diff_sd"] for v in subs.values() if v.get("s1_check_diff_sd") is not None] or [0.0]),
              "file": os.path.relpath(path, _root()).replace(os.sep, "/"), "file_sha256": H._sha256(path),
              "samples": int(X2.shape[2]), "channels": int(X2.shape[1]), "updated": _now()})
    return e


def prepare_session2(datasets=None):
    """Builds session 2 of the datasets. Returns (manifest, code): 0 complete, 1 unfinished (disk, network), 2 stopped by a rule."""
    with H._DownloadEnvironment():
        return _prepare(datasets)


def _prepare(datasets=None):
    datasets = list(datasets or V45["datasets"])
    man = load_manifest() or {}
    lock = os.path.join(PATHS["logs"], "v45_lock.json")
    if man.get("complete") and os.path.exists(lock):
        _log("the manifest is complete and the evaluation has started: no change is made to it")
        return man, 0
    man.update({"version": "4.5", "code_version": CODE_RELEASE, "settings_hash": settings_hash(), "plan_hash": plan_hash(),
                "amendments": amendments(), "created": man.get("created", _now())})
    man.pop("stopped", None)
    man.setdefault("datasets", {})
    try:
        import moabb
        import mne
        man["moabb"], man["mne"] = getattr(moabb, "__version__", "?"), mne.__version__
    except Exception as ex:
        man["moabb"] = f"not importable: {ex}"
    code = 0
    for ds in datasets:
        e = man["datasets"].get(ds, {})
        if e.get("status") == "included" and os.path.exists(final_file(ds)) and H._sha256(final_file(ds)) == e.get("file_sha256"):
            try:
                annotate_s3(ds, man)
            except Stop as ex:
                e.update({"status": "stopped", "reason": str(ex)})
                man["stopped"] = str(ex)
                _log(f"STOP (rule of the plan): {ex}")
                return _write_manifest(man), 2
            continue
        man["datasets"][ds] = {"dataset": ds, "status": "pending", "updated": _now()}
        try:
            X1, y1, g1, ch1 = _checkpoint_arrays(ds)
            man["datasets"][ds]["ch_names"] = ch1
            st, ckpt_subjects = _build_dataset(ds, man, X1, y1, g1, ch1)
            audit_and_assemble(ds, man, st, ckpt_subjects, X1, g1)
            _log(f"{ds}: session 2 complete - {man['datasets'][ds]['n_subjects_s2']} subjects, {man['datasets'][ds]['n_trials_s2']} trials")
            if not RUNTIME.get("keep_raw"):
                freed = H._delete_created(st.state)
                if freed > 0.05:
                    _log(f"{ds}: deleted {freed:.1f} GB of downloads")
            st.cleanup()
        except Pending as ex:
            man["datasets"][ds].update({"status": "pending", "note": str(ex)})
            _log(f"{ex}; run the same command again (a subject is given up after {MAX_ATTEMPTS} attempts)")
            code = max(code, 1)
        except H.DiskSpaceLow as ex:
            man["datasets"][ds].update({"status": "pending", "note": str(ex)})
            man["stopped"] = f"not enough free disk space - {ex}"
            _log(f"STOPPED: {man['stopped']}. Free disk space and run the same command again; finished subjects are kept.")
            code = max(code, 1)
            _write_manifest(man)
            break
        except Stop as ex:
            man["datasets"][ds].update({"status": "stopped", "reason": str(ex)})
            man["stopped"] = str(ex)
            _log(f"STOP (rule of the plan): {ex}")
            code = 2
            _write_manifest(man)
            break
        except Exception as ex:
            man["datasets"][ds].update({"status": "error", "error": f"{type(ex).__name__}: {ex}"[:600]})
            logger.warning(traceback.format_exc())
            _log(f"{ds}: FAILED - {type(ex).__name__}: {str(ex)[:400]}{H._dependency_hint(str(ex))}; run the same command again")
            code = max(code, 1)
        _write_manifest(man)
    man = _write_manifest(man)
    if code == 0 and not all(man["datasets"].get(d, {}).get("status") == "included" for d in datasets):
        code = 1
    return man, code


# =============================================================================================
# Analysis environment
# =============================================================================================
def check_manifest(datasets=None):
    """(ok, rows, manifest): the manifest exists, belongs to these settings and plan, and every file has its SHA-256."""
    datasets = list(datasets or V45["datasets"])
    man = load_manifest()
    rows = []
    if man is None:
        return False, [{"Dataset": "-", "Status": "data/v45_manifest.json is missing: run  python code/main.py --v45-build  first"}], None
    ok = True
    # release 4.5.4 (code review finding M3): the stored manifest hash must equal the hash of the manifest's content, so
    # that a hand-edited manifest (for example a changed file_sha256) cannot pass the check or the lock
    recomputed = manifest_hash(json.loads(json.dumps(man, default=str)))
    if man.get("manifest_hash") != recomputed:
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"its stored hash {man.get('manifest_hash')} differs from its content "
                                                    f"({recomputed}): the manifest was changed outside the build. Run  python "
                                                    "code/main.py --v45-build  again (finished datasets are kept if their files match)"})
    if man.get("settings_hash") != settings_hash() or man.get("plan_hash") != plan_hash():
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"built for settings {man.get('settings_hash')} / plan {man.get('plan_hash')}, "
                                                    f"this code has {settings_hash()} / {plan_hash()}"})
    if man.get("amendments") != amendments():
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"built with plan amendments {_amend_ids(man.get('amendments'))}, this code has "
                                                    f"{_amend_ids(amendments())}: run  python code/main.py --v45-build  again"})
    for ds in datasets:
        e = man.get("datasets", {}).get(ds)
        if not e or e.get("status") != "included":
            ok = False
            rows.append({"Dataset": ds, "Status": f"not included ({(e or {}).get('status', 'missing')}) {(e or {}).get('reason', '')}"})
            continue
        p = final_file(ds)
        if not os.path.exists(p):
            ok = False
            rows.append({"Dataset": ds, "Status": f"file missing: {p}"})
        elif H._sha256(p) != e.get("file_sha256"):
            ok = False
            rows.append({"Dataset": ds, "Status": "SHA-256 differs from the manifest"})
        else:
            rows.append({"Dataset": ds, "Status": f"ok ({e['n_subjects_s2']} subjects, {e['n_trials_s2']} trials)"})
    return ok, rows, man


def _amend_ids(a):
    return ", ".join(f"{k} ({(v or {}).get('hash')}/{(v or {}).get('settings_hash')})" for k, v in sorted((a or {}).items())) or "none"


def load_session2(ds):
    """(X, y, int groups, ch_names) of session 2; fails closed if the manifest or the file does not match."""
    from data_io import subject_number
    man = load_manifest()
    e = (man or {}).get("datasets", {}).get(ds)
    if not e or e.get("status") != "included":
        raise RuntimeError(f"{ds}: session 2 is not in data/v45_manifest.json (run --v45-build)")
    p = final_file(ds)
    if not os.path.exists(p) or H._sha256(p) != e.get("file_sha256"):
        raise RuntimeError(f"{ds}: the session-2 file is missing or differs from the manifest")
    with np.load(p, allow_pickle=True) as z:
        X, y, g, ch = z["X"], z["y"], z["groups"], [str(c) for c in z["ch_names"].tolist()]
    return X, y, np.array([subject_number(s) for s in g], dtype=np.int64), ch


# =============================================================================================
# Smoke test only
# =============================================================================================
def smoke_session2(datasets=None):
    """Stand-in 'session 2' for the smoke test, made from the (8-subject) session-1 data: every subject's trials in reverse
    order, scaled by 1.1 with a little noise. It only exercises the code paths; the numbers mean nothing. Written inside
    results_smoke/, with a manifest that says so."""
    from data_io import load_dataset, _format_subject_group_id
    man = {"version": "4.5", "smoke": True, "settings_hash": settings_hash(), "plan_hash": plan_hash(), "amendments": amendments(),
           "datasets": {}}
    rng = np.random.RandomState(7)
    for ds in datasets or V45["datasets"]:
        X, y, g, ch, _ = load_dataset(ds)
        Xs, ys, gs = [], [], []
        for s in np.unique(g):
            m = np.flatnonzero(g == s)[::-1]
            Xs.append(1.1 * X[m] + 0.05 * float(np.std(X)) * rng.standard_normal(X[m].shape).astype(np.float32))
            ys.append(y[m])
            gs.extend([_format_subject_group_id(ds, int(s))] * len(m))
        os.makedirs(data_dir(), exist_ok=True)
        path = final_file(ds)
        np.savez(path, X=np.concatenate(Xs).astype(np.float32), y=np.concatenate(ys).astype(np.int64), groups=np.array(gs),
                 ch_names=np.array(ch))
        man["datasets"][ds] = {"dataset": ds, "status": "included", "n_subjects_s2": int(len(np.unique(g))),
                               "n_trials_s2": int(len(y)), "file": os.path.basename(path), "file_sha256": H._sha256(path),
                               "note": "STAND-IN for the smoke test: session 1 reversed, scaled and noised"}
    _write_manifest(man)
    return man
