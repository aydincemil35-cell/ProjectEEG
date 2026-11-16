"""
ProjectEEG v4.6 - data of the confirmatory study (docs/CONFIRMATORY_PLAN_V46.md, section 3).

  python code/main.py --v46-import <v4.4 folder> --v46-import <v4.5 folder>    (analysis environment; plan 3.3)
  python code/main.py --v46-build                                                (data environment; plan 3.4-3.6)

Import: copies the corrected v4.4 manifest (its hash must be V46["session1_manifest_hash"]), the session-1 checkpoints of
the six v4.4 datasets (each with the SHA-256 of that manifest) and the BNCI2014_001 checkpoint for Stage V. It changes
nothing in the source folders.

Build, one dataset at a time (each step resumable; re-running the same command continues where it stopped):
  metadata   imagery, left/right events, >= 10 subjects, >= 2 sessions
  probe      the first subject: grid channels (and, for the v4.4 datasets, exactly the checkpoint's channels); MOABB's
             session labels "0", "1"; the v4.4 event audit and trial-duration rule on session 2 (Ma2022: also session 1)
  subjects   both sessions in one MOABB call; S1 reproduction of the v4.4 checkpoint (every subject); session labels;
             Zhou2020 file audit of session_1 and session_2; session 2 cut to the session-1 length (S4)
  assemble   S2, S3 (v4.5 rule with amendment 1), subject rule (>= 60 left/right trials, both classes), dataset rule
             (>= 10 subjects); Ma2022's session-1 checkpoint (v4.4 rules); the session-2 file with its SHA-256; the O2
             runs test on the stored session-2 labels; the test set
A rule that stops the build stops it for that dataset only (status 'stopped', exit code 2); the others go on. The analysis
refuses a manifest with a stopped or pending dataset. data/v46_manifest.json lists everything. Nothing here looks at a
classification result.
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

import config
from config import CONFIG, PATHS, RUNTIME, logger
from release import CODE_RELEASE
from v46_settings import V46, settings_hash, plan_hash

RETRY_SLEEP_S = 20
FINAL = ("included", "excluded")


class Stop(RuntimeError):
    """A rule of the plan stops the build for one dataset (exit code 2)."""


class Pending(RuntimeError):
    """Subjects failed in this run but have attempts left: run the same command again (exit code 1)."""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    line = f" [v4.6 build] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "v46_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


def _sha256(path):
    import poolc
    return poolc._sha256(path)


def _atomic_json(path, obj):
    import poolc
    poolc._atomic_json(path, obj)


def _load_json(path, default):
    import poolc
    return poolc._load_json(path, default)


# =============================================================================================
# Paths
# =============================================================================================
def _root():
    """data/ - or, in the smoke test, a folder inside results_smoke/ so that stand-in data never sit next to real ones."""
    return os.path.join(PATHS["results"], "v46_smoke_data") if RUNTIME.get("smoke") else PATHS["data"]


def manifest_path():
    return os.path.join(_root(), "v46_manifest.json")


def data_dir():
    return os.path.join(_root(), "session2_v46")


def final_file(ds):
    return os.path.join(data_dir(), f"{ds}_session2.npz")


def staging_dir(ds):
    return os.path.join(PATHS["cache"], "v46_build", ds)


def v44_manifest_path():
    return os.path.join(PATHS["data"], "v44_manifest.json")


def load_manifest():
    return _load_json(manifest_path(), None)


# =============================================================================================
# Session-1 inputs (plan 3.2, 3.3)
# =============================================================================================
def load_v44_manifest(path=None):
    """(manifest or None, rows). The corrected v4.4 manifest: its content must give its stored hash and that hash must be
    the frozen one."""
    import poolc
    path = path or v44_manifest_path()
    man = _load_json(path, None)
    if man is None:
        return None, [{"Item": "v4.4 manifest", "Status": f"not found: {path} (run --v46-import first)"}]
    rec = poolc.manifest_hash(man)
    want = V46["session1_manifest_hash"]
    rows = [{"Item": "v4.4 manifest", "Status": f"stored hash {man.get('manifest_hash')}, recomputed {rec}, frozen {want}",
             "Ok": man.get("manifest_hash") == rec == want}]
    return (man if rows[0]["Ok"] else None), rows


def session1_checkpoint(ds):
    """(path, ch_names) of the session-1 checkpoint that data_io.load_dataset would read."""
    import poolc
    from data_io import _find_dataset_checkpoint
    return _find_dataset_checkpoint(ds, poolc.ds_cfg(ds))


def expected_session1_sha(ds, man44=None, man46=None):
    """The SHA-256 the session-1 checkpoint of ds must have: the v4.4 manifest's (six datasets) or the v4.6 manifest's
    (Ma2022, built here)."""
    if ds in V46["session1_from_v44"]:
        e = ((man44 or {}).get("datasets", {}) or {}).get(ds) or {}
        return e.get("checkpoint_sha256") if e.get("status") == "included" else None
    e = ((man46 or {}).get("datasets", {}) or {}).get(ds) or {}
    return e.get("session1_checkpoint_sha256")


def check_session1_inputs(datasets=None):
    """(ok, rows, v4.4 manifest): the v4.4 manifest is the frozen one, and each v4.4 dataset's checkpoint has its SHA-256."""
    man44, rows = load_v44_manifest()
    ok = man44 is not None
    for ds in datasets or V46["session1_from_v44"]:
        sha = expected_session1_sha(ds, man44)
        path, _ = session1_checkpoint(ds)
        if path is None:
            rows.append({"Item": ds, "Status": "session-1 checkpoint not found (run --v46-import)", "Ok": False})
            ok = False
            continue
        good = sha is not None and _sha256(path) == sha
        ok &= good
        rows.append({"Item": ds, "Status": ("SHA-256 as in the v4.4 manifest" if good else
                                             f"SHA-256 differs from the v4.4 manifest ({str(sha)[:12]})"),
                     "File": os.path.basename(path), "Ok": bool(good)})
    return ok, rows, man44


# =============================================================================================
# Import (plan 3.3)
# =============================================================================================
def _find_in(source, name):
    """A file of this name in <source>, <source>/data, <source>/data/checkpoints (first found)."""
    for d in (source, os.path.join(source, "data"), os.path.join(source, "data", "checkpoints")):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


def _copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + f".{os.getpid()}.tmp"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def import_inputs(sources):
    """Copies the session-1 inputs from earlier project folders into data/. Returns (exit code, rows). Fail closed: a
    file whose hash differs is not copied."""
    import poolc
    from data_io import compute_dataset_checkpoint_hash
    rows = []
    sources = [os.path.abspath(s) for s in sources]
    for s in sources:
        if not os.path.isdir(s):
            rows.append({"Item": s, "Status": "folder not found", "Ok": False})
    dst_man = v44_manifest_path()
    man44 = None
    src_man = next((p for p in (_find_in(s, "v44_manifest.json") for s in sources) if p), None)
    if src_man is None:
        rows.append({"Item": "v44_manifest.json", "Status": "not found in the given folders", "Ok": False})
    else:
        m, r = load_v44_manifest(src_man)
        rows += [dict(x, Item=f"v4.4 manifest ({src_man})") for x in r]
        if m is not None:
            man44 = m
            if not (os.path.exists(dst_man) and _sha256(dst_man) == _sha256(src_man)):
                _copy(src_man, dst_man)
    wanted = {}
    if man44 is not None:
        for ds in V46["session1_from_v44"]:
            e = man44["datasets"].get(ds) or {}
            if e.get("status") != "included" or not e.get("checkpoint"):
                rows.append({"Item": ds, "Status": f"not included in the v4.4 manifest ({e.get('status')})", "Ok": False})
                continue
            wanted[ds] = (e["checkpoint"], e["checkpoint_sha256"])
    # Stage V: the BNCI2014_001 checkpoint (its name carries its settings hash)
    from confirmatory import VERIFY_DATASET
    for s in sources:
        d = os.path.join(s, "data", "checkpoints")
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d), reverse=True):
            if f.startswith(f"checkpoint_v3_") and f"_{VERIFY_DATASET}_" in f and f.endswith(".npz") and VERIFY_DATASET not in wanted:
                wanted[VERIFY_DATASET] = (f, None)
    for ds, (fname, sha) in sorted(wanted.items()):
        src = next((p for p in (_find_in(s, fname) for s in sources) if p), None)
        dst = os.path.join(PATHS["checkpoints"], fname)
        if src is None:
            rows.append({"Item": ds, "Status": f"{fname} not found in the given folders", "Ok": False})
            continue
        if sha is None:      # Stage V file: the name's settings hash must be the one data_io expects
            try:
                with np.load(src, allow_pickle=True) as z:
                    ch = [str(c) for c in z["ch_names"].tolist()]
                cfg = CONFIG["DATASETS"].get(ds, {})
                good = fname.endswith(f"_{compute_dataset_checkpoint_hash(ds, cfg, ch)}.npz")
            except Exception as ex:
                good = False
                fname = f"{fname} ({type(ex).__name__})"
        else:
            good = _sha256(src) == sha
        if not good:
            rows.append({"Item": ds, "Status": f"{fname}: hash differs - NOT copied", "Ok": False})
            continue
        if os.path.exists(dst) and (sha is None or _sha256(dst) == sha) and os.path.getsize(dst) == os.path.getsize(src):
            rows.append({"Item": ds, "Status": f"{fname}: already in place", "Ok": True})
            continue
        _copy(src, dst)
        rows.append({"Item": ds, "Status": f"{fname}: copied ({os.path.getsize(dst) / 1e6:.0f} MB)", "Ok": True})
    if VERIFY_DATASET not in wanted:
        rows.append({"Item": VERIFY_DATASET, "Status": "no checkpoint found for Stage V (give the v4.5 folder too)", "Ok": False})
    ok = bool(rows) and all(r.get("Ok") for r in rows)
    if ok:
        ok, chk, _ = check_session1_inputs()
        rows += [dict(r, Item=f"check: {r['Item']}") for r in chk]
    return (0 if ok else 2), rows


# =============================================================================================
# Manifest
# =============================================================================================
def manifest_hash(man):
    core = {k: man.get(k) for k in ("version", "settings_hash", "plan_hash", "session1_manifest_hash", "test_set")}
    core["datasets"] = {}
    for n, e in sorted((man.get("datasets") or {}).items()):
        core["datasets"][n] = {k: v for k, v in e.items() if k not in ("updated", "note", "error")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def test_set(man):
    """Included datasets that pass O1 and O2 (plan 3.5), in the declared order."""
    out = []
    for ds in V46["datasets"]:
        e = (man.get("datasets") or {}).get(ds) or {}
        if e.get("status") == "included" and V46["order_o1"].get(ds) and (e.get("order") or {}).get("O2_pass"):
            out.append(ds)
    return out


def write_manifest(man):
    ds = man.setdefault("datasets", {})
    man["included"] = [n for n in V46["datasets"] if (ds.get(n) or {}).get("status") == "included"]
    man["complete"] = all((ds.get(n) or {}).get("status") in FINAL for n in V46["datasets"]) if not man.get("smoke") \
        else all((e or {}).get("status") in FINAL for e in ds.values())
    man["test_set"] = test_set(man) if not man.get("smoke") else [n for n in man["included"]]
    man["updated"] = _now()
    man["manifest_hash"] = manifest_hash(json.loads(json.dumps(man, default=str)))
    _atomic_json(manifest_path(), man)
    return man


def init_manifest():
    return {"version": "4.6", "code_release": CODE_RELEASE, "created": _now(), "settings_hash": settings_hash(),
            "plan_hash": plan_hash(), "session1_manifest_hash": V46["session1_manifest_hash"], "datasets": {}}


# =============================================================================================
# Per-dataset state (staging folder, resumable; keys as poolc.Cand.state so poolc's download handling works on it)
# =============================================================================================
class State:
    def __init__(self, ds):
        self.ds = ds
        self.dir = staging_dir(ds)
        self.path = os.path.join(self.dir, "status.json")
        self.state = _load_json(self.path, {"dataset": ds, "subjects": {}, "created": _now(), "raw_files": []})

    def save(self):
        self.state["updated"] = _now()
        _atomic_json(self.path, self.state)

    def file(self, sub):
        return os.path.join(self.dir, f"S{int(sub):04d}.npz")

    def sub(self, sub):
        return self.state["subjects"].setdefault(str(sub), {"status": "pending", "attempts": 0})

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# =============================================================================================
# Zhou2020: sessions 1 and 2 of the checked NEMAR copy (plan 3.4 item 4)
# =============================================================================================
def _expected_runs(name, sub, k):
    import poolc
    info = poolc._STORE.get(name)
    if info is None:
        raise poolc.AuditFailed(f"{name} subject {sub}: the NEMAR copy was not checked before reading")
    subj = f"S{int(sub):02d}"
    exp = sorted(r for r in info["files"] if r.startswith(f"{subj}/session_{k}/") and r.lower().endswith(".npz"))
    if not exp:
        raise poolc.AuditFailed(f"{name} subject {sub}: the deposit lists no run file in {subj}/session_{k}")
    return subj, exp


def _session_files(folder, subj, k):
    d = os.path.join(folder, f"session_{k}")
    return sorted(f"{subj}/session_{k}/{f}" for f in os.listdir(d) if f.lower().endswith(".npz")) if os.path.isdir(d) else []


def _session_dirs(folder):
    return sorted(d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d))) if os.path.isdir(folder) else []


def place_subject(name, ds, sub):
    """Before a subject is read: a subject folder whose first two sessions differ from the deposit is removed, and the
    loader places it again from the checked copy (as poolc.place_subject for session 1)."""
    import poolc
    subj, exp1 = _expected_runs(name, sub, 1)
    _, exp2 = _expected_runs(name, sub, 2)
    folder = os.path.join(poolc._loader_dir(name, ds, sub), subj)
    if _session_dirs(folder)[:2] == ["session_1", "session_2"] and _session_files(folder, subj, 1) == exp1 \
            and _session_files(folder, subj, 2) == exp2:
        return folder
    shutil.rmtree(folder, ignore_errors=True)
    _log(f"{name} subject {sub}: its folder differed from the deposit's sessions 1-2; placed again from the copy")
    return os.path.join(poolc._loader_dir(name, ds, sub), subj)


def audit_subject(name, ds, sub, r):
    """After a subject was read: the first two session folders are session_1 and session_2, their run files are the
    deposit's (size, SHA-256 where given) and MOABB returned epochs from every run of both. Raises poolc.AuditFailed."""
    import poolc
    subj = f"S{int(sub):02d}"
    folder = os.path.join(poolc._loader_dir(name, ds, sub), subj)
    dirs = _session_dirs(folder)
    if dirs[:2] != ["session_1", "session_2"]:
        raise poolc.AuditFailed(f"{name} subject {sub}: the first two session folders are {dirs[:2]}, not session_1, session_2")
    out = {}
    for k in (1, 2):
        _, exp = _expected_runs(name, sub, k)
        runs = _session_files(folder, subj, k)
        if runs != exp:
            raise poolc.AuditFailed(f"{name} subject {sub}: session_{k} has {len(runs)} of the deposit's {len(exp)} run files")
        n_sha = 0
        for rel in exp:
            entry = poolc._STORE[name]["files"][rel]
            p = os.path.join(folder, f"session_{k}", rel.split("/")[-1])
            size = poolc._prov_size(entry)
            if size is not None and os.path.getsize(p) != size:
                raise poolc.AuditFailed(f"{name} subject {sub}: {rel} has {os.path.getsize(p)} of {size} bytes")
            if entry.get("sha256"):
                if poolc._file_sha256(p) != str(entry["sha256"]).lower():
                    raise poolc.AuditFailed(f"{name} subject {sub}: {rel} differs from the deposit (SHA-256)")
                n_sha += 1
        meta = r.get(f"meta{k - 1}")
        if meta is None or "run" not in getattr(meta, "columns", []):
            raise poolc.AuditFailed(f"{name} subject {sub}: MOABB returned no run information for session {k}")
        n_read = int(meta["run"].nunique())
        if n_read != len(exp):
            raise poolc.AuditFailed(f"{name} subject {sub}: MOABB returned epochs from {n_read} of the {len(exp)} runs of "
                                    f"session_{k} (the loader skips a run it cannot read)")
        out[f"session_{k}"] = {"runs": len(exp), "runs_read": n_read, "sha256_checked": n_sha}
    return out


# =============================================================================================
# Reading one subject: both sessions in one MOABB call
# =============================================================================================
def read_subject(name, ds, paradigm, sub, ch_perm):
    """{'names', 'n_sessions', 'X0','y0','meta0' (session 1), 'X1','y1','meta1' (session 2)} in MOABB's session order; the
    window, dtype and label steps of data_io._moabb_subject_arrays (session2._crop)."""
    import poolc
    import session2 as s2
    cfg = poolc.ds_cfg(name)
    tmin, tmax = float(cfg.get("active_tmin", 0.5)), float(cfg.get("active_tmax", 4.0))
    sf = float(CONFIG["DATA"]["target_sfreq"])
    X_sub, labels, meta = paradigm.get_data(dataset=ds, subjects=[sub])
    out = {"names": [], "n_sessions": 0}
    if len(X_sub) == 0 or "session" not in meta.columns:
        return out
    if ch_perm is not None and len(ch_perm) == X_sub.shape[1]:
        X_sub = X_sub[:, ch_perm, :]
    labels = np.asarray(labels)
    names = list(dict.fromkeys(meta["session"].tolist()))
    out.update({"names": [str(n) for n in names], "n_sessions": len(names), "epoch_samples": int(X_sub.shape[2])})
    for k in (0, 1):
        if k >= len(names):
            out[f"X{k}"] = out[f"y{k}"] = out[f"meta{k}"] = None
            continue
        m = (meta["session"] == names[k]).to_numpy()
        out[f"X{k}"], out[f"y{k}"] = s2._crop(X_sub[m], labels[m], tmin, tmax, sf)
        out[f"meta{k}"] = meta[m].reset_index(drop=True)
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
    tol = float(V46["s1_max_abs_diff_sd"])
    return diff <= tol, diff, ("" if diff <= tol else f"signal differs from the checkpoint by {diff:.4f} SD (> {tol})")


def _session1_reference(ds):
    """Session-1 checkpoint of a v4.4 dataset: X, y, int subjects, channels."""
    from data_io import load_dataset
    X, y, g, ch, info = load_dataset(ds)
    return {"X": np.asarray(X), "y": np.asarray(y), "g": np.asarray(g), "ch": [str(c) for c in ch],
            "subjects": sorted(int(s) for s in np.unique(g)), "source_file": info.get("source_file")}


def _subject_map(ds, subjects):
    from data_io import _format_subject_group_id, subject_number
    return {subject_number(_format_subject_group_id(ds, s)): s for s in subjects}


def process_subject(name, ds, paradigm, s, sub, st, ref):
    """Reads one subject (checkpoint number s, MOABB id sub) and saves it to the staging folder. Returns its status."""
    ss = st.sub(s)
    ch_perm = st.state.get("ch_perm")
    if name in V46["store_check"]:
        place_subject(name, ds, sub)
    r = read_subject(name, ds, paradigm, sub, ch_perm)
    ss.update({"sessions": r["names"], "n_sessions": r["n_sessions"]})
    labels = list(V46["session_labels"])
    if r["n_sessions"] >= 2 and r["names"][:2] != labels:
        raise Stop(f"{name} subject {s}: MOABB's first two session labels are {r['names'][:2]}, not {labels}")
    if name in V46["store_check"] and r["n_sessions"] >= 2:
        ss["audit"] = audit_subject(name, ds, sub, r)
    if ref is not None:            # rule S1
        m = ref["g"] == s
        t1 = int(ref["X"].shape[2])
        good, diff, txt = check_session1(r.get("X0"), r.get("y0"), ref["X"][m], ref["y"][m], t1)
        ss.update({"s1_check_ok": bool(good), "s1_check_diff_sd": None if not np.isfinite(diff) else diff, "s1_check_text": txt})
        if not good:
            raise Stop(f"{name} subject {s}: rule S1 - the first session read now does not reproduce the v4.4 checkpoint: {txt}")
    else:                          # Ma2022: the v4.4 subject rule on session 1
        y0 = r.get("y0")
        n0 = 0 if y0 is None else int(len(y0))
        ok0 = y0 is not None and n0 >= int(V46["rules"]["min_trials"]) and len(np.unique(y0)) == 2
        ss.update({"s1_trials": n0, "s1_class_counts": [] if y0 is None else [int(np.sum(y0 == 0)), int(np.sum(y0 == 1))],
                   "s1_samples": None if y0 is None else int(r["X0"].shape[2]), "s1_included": bool(ok0),
                   "s1_reason": "" if ok0 else f"{n0} left/right trials in session 1 (< {V46['rules']['min_trials']}) or one class"})
    os.makedirs(st.dir, exist_ok=True)
    if r["n_sessions"] < 2 or r.get("X1") is None:
        ss.update({"status": "excluded", "trials": 0, "reason": f"only {r['n_sessions']} session(s) read",
                   "no_session2": True})
        if ref is None and ss.get("s1_included"):
            _save(st, s, X0=r["X0"], y0=r["y0"])
        return "excluded"
    if name in V46["positional_sessions"] and r["n_sessions"] < int(V46["documented_sessions"][name]):
        ss.update({"status": "excluded", "trials": 0, "no_session2": True,
                   "reason": f"session order not provable: {r['n_sessions']} of the {V46['documented_sessions'][name]} "
                             "documented sessions present (sessions are numbered by folder position)"})
        if ref is None and ss.get("s1_included"):
            _save(st, s, X0=r["X0"], y0=r["y0"])
        return "excluded"
    X2, y2 = r["X1"], r["y1"]
    if ref is not None:
        t1 = int(ref["X"].shape[2])
        if X2.shape[2] < t1:
            raise Stop(f"{name} subject {s}: rule S4 - session 2 has {X2.shape[2]} samples (< {t1} of session 1)")
        X2 = X2[:, :, :t1]
        _save(st, s, X=X2, y=y2)
    else:
        _save(st, s, X=X2, y=y2, **({"X0": r["X0"], "y0": r["y0"]} if r.get("X0") is not None else {}))
    ss.update({"status": "ok", "trials": int(len(y2)), "class_counts": [int(np.sum(y2 == 0)), int(np.sum(y2 == 1))],
               "samples": int(r["X1"].shape[2]), "reason": ""})
    return "ok"


def _save(st, s, **arrays):
    tmp = st.file(s)[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, **arrays)
    os.replace(tmp, st.file(s))


# =============================================================================================
# Probe (plan 3.4 item 2)
# =============================================================================================
def _metadata(name, e):
    """Returns (dataset object or None, problems)."""
    import poolc
    try:
        ds = poolc._instantiate(name)
    except Exception as ex:
        return None, [f"not available in the installed MOABB ({type(ex).__name__}: {str(ex)[:200]})"]
    ev = getattr(ds, "event_id", {}) or {}
    par = str(getattr(ds, "paradigm", ""))
    n_sub = len(getattr(ds, "subject_list", []))
    n_ses = getattr(ds, "n_sessions", None)
    e.update({"moabb_code": getattr(ds, "code", ""), "n_subjects_moabb": n_sub, "n_sessions_moabb": n_ses,
              "interval": list(getattr(ds, "interval", [])), "events": sorted(ev)})
    problems = []
    if "imagery" not in par:
        problems.append(f"paradigm '{par}'")
    if not ("left_hand" in ev and "right_hand" in ev):
        problems.append("no left- and right-hand events")
    if n_sub < int(V46["rules"]["min_subjects"]):
        problems.append(f"{n_sub} subjects (< {V46['rules']['min_subjects']})")
    if n_ses is not None and int(n_ses) < int(V46["rules"]["min_sessions"]):
        problems.append(f"{n_ses} session(s) (< {V46['rules']['min_sessions']})")
    return ds, problems


def _audit_ok(aud):
    notes = []
    if not aud["F1"]:
        notes.append(f"{aud['F1_shared_onsets']} class events share an onset")
    if aud["count_ok"] is False:
        notes.append(f"{aud['class_events']} left/right events, outside {aud['count_range'][0]}-{aud['count_range'][1]}")
    if not aud["duration_ok"]:
        notes.append(f"trial-duration rule: {aud['duration_note']}")
    return not notes, notes


def _probe_attempt(name, ds, e, st, ref, s, sub):
    import poolc
    from data_io import resolve_dataset_channels  # noqa: F401  (poolc._subject_setup uses it)
    if name in V46["store_check"]:
        place_subject(name, ds, sub)
    raws, avail, canonical, matched, paradigm, ch_perm = poolc._subject_setup(name, ds, sub)
    grid = poolc.grid_channels(avail)
    rules = V46["rules"]
    core = [c for c in rules["core_channels"] if c in grid]
    e.update({"probe_subject": int(s), "raw_eeg_channels": len(avail), "n_grid_channels": len(grid), "grid_channels": grid,
              "canonical_channels": list(canonical)})
    if ref is not None and [str(c) for c in canonical] != list(ref["ch"]):
        raise Stop(f"{name}: the channels found ({list(canonical)}) are not those of the v4.4 checkpoint ({list(ref['ch'])})")
    if len(grid) < int(rules["min_grid_channels"]) or len(core) < len(rules["core_channels"]):
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"{len(grid)} of the 21 grid channels (rule: >= {rules['min_grid_channels']} with C3, Cz, C4)"})
        return "excluded"
    names = list(raws.keys())
    labels = list(V46["session_labels"])
    if len(names) < 2:
        raise Stop(f"{name}: the probe subject {s} has {len(names)} session(s) in MOABB; the dataset documents "
                   f"{V46['documented_sessions'].get(name)}")
    if names[:2] != labels:
        raise Stop(f"{name}: MOABB's first two session labels are {names[:2]}, not {labels}")
    aud2 = poolc.audits_from_raws(name, ds, raws[names[1]])
    e["audit_session2"] = aud2
    notes = []
    ok2, n2 = _audit_ok(aud2)
    notes += [f"session 2: {x}" for x in n2]
    if ref is None:
        aud1 = poolc.audits_from_raws(name, ds, raws[names[0]])
        e["audit_session1"] = aud1
        ok1, n1 = _audit_ok(aud1)
        notes += [f"session 1: {x}" for x in n1]
    del raws
    gc.collect()
    if notes:
        e.update({"status": "excluded", "stage": "probe", "reason": "event audit or trial-duration rule: " + "; ".join(notes)})
        return "excluded"
    st.state.update({"canonical_ch": list(canonical), "matched_raw_ch": list(matched), "ch_perm": ch_perm,
                     "probe_subject": int(s)})
    process_subject(name, ds, paradigm, s, sub, st, ref)
    st.state["probe_done"] = True
    return "ok"


def probe(name, ds, man, st, ref, s, sub):
    import poolc
    e = man["datasets"][name]
    if st.state.get("probe_done"):
        return "ok"
    last_err = ""
    n_att = int(V46["rules"]["attempts_per_run"])
    for attempt in range(1, n_att + 1):
        before = poolc.snapshot()
        try:
            poolc.check_space(name, st.state)
            _log(f"{name}: probe (subject {s}: channels, session labels, event audit){'' if attempt == 1 else f' - attempt {attempt}'}")
            with poolc._DownloadEnv():
                res = _probe_attempt(name, ds, e, st, ref, s, sub)
            poolc.handle_downloads(name, st.state, poolc.new_files(before), "the probe subject", before)
            st.save()
            if res == "ok":
                a = e.get("audit_session2", {})
                _log(f"{name}: probe ok - {e.get('n_grid_channels')} grid channels; session 2 of subject {s}: "
                     f"{a.get('class_events')} class events; {a.get('duration_note')}")
            return res
        except (poolc.DiskSpaceLow, poolc.StoreIncomplete, poolc.AuditFailed, Stop):
            st.save()
            raise
        except Exception as ex:
            last_err = poolc._err_text(ex)
            logger.warning(traceback.format_exc())
            _log(f"{name}: probe attempt {attempt} FAILED - {last_err[:900]}{poolc._dependency_hint(last_err)}")
            poolc.handle_downloads(name, st.state, poolc.new_files(before), "a failed attempt", before)
            st.save()
            if attempt < n_att:
                time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
    st.state["probe_failed_runs"] = int(st.state.get("probe_failed_runs", 0)) + 1
    st.state["probe_last_error"] = last_err[:1000]
    st.save()
    if st.state["probe_failed_runs"] >= int(V46["rules"]["failed_runs_to_exclude"]):
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"build failed: the probe subject could not be loaded in {st.state['probe_failed_runs']} runs "
                            f"({n_att} attempts each); last error: {last_err[:300]}"})
        return "excluded"
    e.update({"status": "error", "stage": "probe", "error": last_err[:1000]})
    _log(f"{name}: probe failed in this run; it is tried again in the next run (after a second failing run the dataset "
         "is excluded as 'build failed', plan 3.4)")
    return "error"


# =============================================================================================
# One dataset
# =============================================================================================
def _subjects(name, ds, ref):
    """[(checkpoint number, MOABB id)] in order: the checkpoint's subjects, or MOABB's list (Ma2022)."""
    from data_io import subject_number, _format_subject_group_id
    moabb = list(ds.subject_list)
    n_max = RUNTIME.get("max_subjects_per_dataset")
    if ref is not None:
        smap = _subject_map(name, moabb)
        missing = [s for s in ref["subjects"] if s not in smap]
        if missing:
            raise Stop(f"{name}: subjects {missing} of the v4.4 checkpoint are not in the loader's subject list")
        out = [(s, smap[s]) for s in ref["subjects"]]
    else:
        out = [(subject_number(_format_subject_group_id(name, x)), x) for x in moabb]
    return out[:int(n_max)] if n_max else out


def build_dataset(name, man):
    """Probe, subjects and assembly of one dataset. Raises Stop / Pending / poolc errors; returns the entry."""
    import poolc
    e = man["datasets"][name]
    st = State(name)
    ds, problems = _metadata(name, e)
    if problems:
        e.update({"status": "excluded", "stage": "metadata", "reason": "; ".join(problems)})
        return e
    ref = None
    if name in V46["session1_from_v44"]:
        ref = _session1_reference(name)
        e.update({"session1_checkpoint": os.path.basename(str(ref["source_file"])),
                  "session1_checkpoint_sha256": _sha256(ref["source_file"]), "n_subjects_s1": len(ref["subjects"])})
    subs = _subjects(name, ds, ref)
    if name in V46["store_check"]:
        poolc.check_space(name, st.state)
        poolc.store_check(name, ds)
    s0, sub0 = subs[0]
    res = probe(name, ds, man, st, ref, s0, sub0)
    if res != "ok":
        if res == "excluded":
            poolc.delete_kept(name, st.state)
            st.cleanup()
            _log(f"{name}: excluded - {e.get('reason')}")
        return e
    paradigm = poolc.make_paradigm(st.state["matched_raw_ch"])
    pending = [(s, sub) for s, sub in subs if st.sub(s)["status"] not in ("ok", "excluded", "failed")]
    _log(f"{name}: reading sessions 1-2 of {len(pending)} of {len(subs)} subjects"
         + (" (one set of files for all subjects, deleted after the last one)" if poolc.keep_mode(name, st.state) else
            " (downloads deleted after each subject)"))
    t_start, n_done = time.perf_counter(), 0
    for s, sub in pending:
        ss = st.sub(s)
        poolc.check_space(name, st.state)
        ok_read = False
        for attempt in range(2):
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            before = poolc.snapshot()
            try:
                with poolc._DownloadEnv():
                    process_subject(name, ds, paradigm, s, sub, st, ref)
                poolc.handle_downloads(name, st.state, poolc.new_files(before), f"subject {s}", before)
                ok_read = True
                break
            except (poolc.DiskSpaceLow, poolc.StoreIncomplete, poolc.AuditFailed, Stop):
                ss["attempts"] = max(0, int(ss.get("attempts", 1)) - 1)
                poolc.handle_downloads(name, st.state, poolc.new_files(before), f"subject {s}", before)
                st.save()
                raise
            except Exception as ex:
                poolc.handle_downloads(name, st.state, poolc.new_files(before), f"a failed attempt of subject {s}", before)
                err = poolc._err_text(ex)
                logger.warning(traceback.format_exc())
                _log(f"{name} subject {s}: attempt {attempt + 1} FAILED - {err[:400]}{poolc._dependency_hint(err)}")
                ss["error"] = err[:500]
                if attempt == 0:
                    time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
        if not ok_read and int(ss.get("attempts", 0)) >= int(V46["rules"]["max_subject_attempts"]):
            ss.update({"status": "failed", "reason": f"build failed after {ss['attempts']} attempts: {ss.get('error', '')[:200]}"})
        st.save()
        gc.collect()
        n_done += 1
        if n_done % 5 == 0 or (s, sub) == pending[-1]:
            _log(f"{name}: {n_done}/{len(pending)} subjects ({(time.perf_counter() - t_start) / 60:.1f} min, "
                 f"{poolc.free_gb():.0f} GB free)")
    assemble(name, man, st, subs, ref)
    freed = poolc.delete_kept(name, st.state)
    if freed > 0.05:
        _log(f"{name}: deleted {freed:.1f} GB of downloads")
    st.cleanup()
    return e


def _runs_z(y):
    from order_audit import runs_test
    return runs_test(np.asarray(y))[2]


def assemble(name, man, st, subs, ref):
    """Rules S2, S3, the subject and dataset rules, Ma2022's session-1 checkpoint, the session-2 file and O2."""
    import poolc
    import session2 as s2
    from data_io import ensure_microvolt_scale, _format_subject_group_id, write_dataset_checkpoint
    e = man["datasets"][name]
    rules = V46["rules"]
    max_dev = float(V46["max_count_deviations"])
    min_tr = int(rules["min_trials"])
    states = {s: st.sub(s) for s, _ in subs}
    pending = [s for s, v in states.items() if v["status"] not in ("ok", "excluded", "failed")]
    if pending:
        raise Pending(f"{name}: subjects {pending} are not built yet")
    failed = {s: v for s, v in states.items() if v["status"] == "failed"}
    if failed:
        raise Stop(f"{name}: subjects {sorted(failed)} could not be built ({next(iter(failed.values())).get('reason', '')}); "
                   "not excluded silently (plan 3.4) - run again, or send results/logs/v46_build.log")
    # session-1 subjects: the checkpoint's (v4.4), or those passing the v4.4 subject rule (Ma2022)
    if ref is not None:
        s1_subjects = [s for s, _ in subs]
        s1_counts = {s: int(np.sum(ref["g"] == s)) for s in s1_subjects}
        t1 = int(ref["X"].shape[2])
    else:
        s1_subjects = [s for s, _ in subs if states[s].get("s1_included")]
        s1_excl = {str(s): states[s].get("s1_reason") or "no session 1" for s, _ in subs if not states[s].get("s1_included")}
        e["session1_excluded_subjects"] = s1_excl
        if len(s1_subjects) < int(rules["min_subjects"]):
            e.update({"status": "excluded", "stage": "session 1",
                      "reason": f"{len(s1_subjects)} subjects with >= {min_tr} left/right trials and both classes in session 1 "
                                f"(< {rules['min_subjects']}; v4.4 dataset rule)"})
            return e
        s1_counts = {s: int(states[s]["s1_trials"]) for s in s1_subjects}
        t1 = min(int(states[s]["s1_samples"]) for s in s1_subjects)
        Xs, ys, gs = [], [], []
        for s in s1_subjects:
            with np.load(st.file(s)) as z:
                Xs.append(np.asarray(z["X0"])[:, :, :t1])
                ys.append(np.asarray(z["y0"]))
            gs.extend([_format_subject_group_id(name, s)] * len(ys[-1]))
        X1 = ensure_microvolt_scale(np.concatenate(Xs, axis=0))
        path1 = write_dataset_checkpoint(name, poolc.ds_cfg(name), st.state["canonical_ch"], X1,
                                         np.concatenate(ys).astype(np.int64), np.array(gs))
        del Xs, X1
        gc.collect()
        e.update({"session1_checkpoint": os.path.basename(path1), "session1_checkpoint_sha256": _sha256(path1),
                  "n_subjects_s1": len(s1_subjects), "session1_trials": int(sum(s1_counts.values())),
                  "session1_samples": t1})
        _log(f"{name}: session-1 checkpoint written ({len(s1_subjects)} subjects) -> {os.path.basename(path1)}")
    n = len(s1_subjects)
    no_s2 = [s for s in s1_subjects if states[s]["status"] == "excluded"]
    if len(no_s2) > max_dev * n:
        raise Stop(f"{name}: rule S2 - {len(no_s2)} of {n} subjects have no usable second session ({len(no_s2) / n:.0%} > "
                   f"{max_dev:.0%})")
    ok = {s: states[s] for s in s1_subjects if states[s]["status"] == "ok"}
    s3 = s2.s3_count_test(s1_counts, {s: int(v["trials"]) for s, v in ok.items()}, n)
    e.update({k: v for k, v in s3.items() if k != "stop"})
    if s3["stop"]:
        raise Stop(f"{name}: {s3['stop']}")
    short = {s: v["trials"] for s, v in ok.items() if v["trials"] < min_tr or min(v["class_counts"]) < 1}
    if len(short) > max_dev * n:
        raise Stop(f"{name}: subject rule - {len(short)} of {n} subjects have fewer than {min_tr} left/right trials (or one "
                   "class) in session 2")
    if ref is None:
        too_short = [s for s in ok if int(states[s]["samples"]) < t1]
        if too_short:
            raise Stop(f"{name}: rule S4 - session 2 of subjects {too_short} is shorter than the session-1 data ({t1} samples)")
    use = [s for s in s1_subjects if s in ok and s not in short]
    excluded = {str(s): (states[s].get("reason") or f"{states[s].get('trials')} trials (< {min_tr}) or one class")
                for s in s1_subjects if s not in use}
    base = {"n_subjects_s1": n, "excluded_subjects": excluded,
            "sessions_seen": sorted({tuple(v.get("sessions", [])) for v in states.values() if v.get("sessions")}),
            "max_s1_check_diff_sd": max([v["s1_check_diff_sd"] for v in states.values()
                                         if v.get("s1_check_diff_sd") is not None] or [0.0]) if ref is not None else None}
    audits = {str(s): v["audit"] for s, v in states.items() if v.get("audit")}
    if audits:
        base["file_audit"] = audits
    if len(use) < int(rules["min_subjects"]):
        e.update({**base, "status": "excluded", "stage": "assemble",
                  "reason": f"{len(use)} subjects with a usable session 2 (< {rules['min_subjects']}; dataset rule)"})
        return e
    Xs, ys, gs, zs = [], [], [], {}
    for s in use:
        with np.load(st.file(s)) as z:
            Xs.append(np.asarray(z["X"])[:, :, :t1])
            ys.append(np.asarray(z["y"]))
        gs.extend([_format_subject_group_id(name, s)] * len(ys[-1]))
        zs[str(s)] = _runs_z(ys[-1])
    X2 = ensure_microvolt_scale(np.concatenate(Xs, axis=0))
    y2 = np.concatenate(ys).astype(np.int64)
    os.makedirs(data_dir(), exist_ok=True)
    path = final_file(name)
    tmp = path[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, X=X2, y=y2, groups=np.array(gs), ch_names=np.array(st.state["canonical_ch"]))
    os.replace(tmp, path)
    zv = np.array([v for v in zs.values() if v is not None and np.isfinite(v)], dtype=float)
    med = float(np.median(zv)) if len(zv) else float("nan")
    o2 = bool(np.isfinite(med) and med >= float(V46["order_o2_min_median_z"]))
    e.update({**base, "status": "included", "stage": "assembled", "reason": "meets all rules", "error": "",
              "n_subjects_s2": len(use), "subjects_s2": [int(s) for s in use], "n_trials_s2": int(len(y2)),
              "trials_s2_min": int(min(len(v) for v in ys)), "trials_s2_median": float(np.median([len(v) for v in ys])),
              "trials_s2_max": int(max(len(v) for v in ys)), "class1_fraction_s2": float(np.mean(y2 == 1)),
              "samples": int(X2.shape[2]), "channels": int(X2.shape[1]), "ch_names": list(st.state["canonical_ch"]),
              "file": os.path.relpath(path, _root()).replace(os.sep, "/"), "file_sha256": _sha256(path),
              "order": {"O1": bool(V46["order_o1"].get(name)), "O2_median_z": med, "O2_pass": o2,
                        "O2_min_z": float(np.min(zv)) if len(zv) else None, "runs_z": zs},
              "built": _now()})
    _log(f"{name}: included - {len(use)} of {n} subjects, {len(y2)} session-2 trials; O2 median z {med:+.2f} "
         f"({'passes' if o2 else 'FAILS'}) -> {os.path.basename(path)}")
    return e


# =============================================================================================
# Main entry (--v46-build)
# =============================================================================================
def prepare_v46(datasets=None):
    """Returns (manifest, exit code): 0 complete, 1 something left to do (run again), 2 stopped by a rule."""
    import poolc
    datasets = list(datasets or V46["datasets"])
    smoke = bool(RUNTIME.get("smoke"))
    env = poolc.environment()
    ok_env, env_rows = poolc.environment_check(env)
    _log("=" * 90)
    _log(f"ProjectEEG v4.6 build (code release {CODE_RELEASE}) - plan {plan_hash()}, settings {settings_hash()}")
    for what, req, found, ok in env_rows:
        _log(f"  {what:<12} required {req} | found {found} | {'ok' if ok else 'DIFFERENT'}")
    if not ok_env and not smoke:
        _log("STOP: the data environment does not match the plan (section 3.1). Install it with:")
        _log("  " + poolc.install_hint())
        return None, 2
    from v46_settings import frozen_check
    fz_ok, fz_rows = frozen_check()
    if not fz_ok and not smoke:
        for n_, a, b in fz_rows:
            if a != b:
                _log(f"  {n_}: frozen {a}, found {b}")
        _log("STOP: a frozen file, plan or settings differ from the frozen version; restore them from the release zip.")
        return None, 2
    ok_in, in_rows, man44 = check_session1_inputs()
    for r in in_rows:
        _log(f"  {r['Item']:<14} {r['Status']}")
    if not ok_in and not smoke:
        _log("STOP: the session-1 inputs are missing or differ (plan 3.3). Run  python code/main.py --v46-import "
             "<v4.4 folder> --v46-import <v4.5 folder>  in the analysis environment first.")
        return None, 2
    man = load_manifest() or init_manifest()
    if (man.get("plan_hash"), man.get("settings_hash")) != (plan_hash(), settings_hash()) and not smoke:
        _log(f"STOP: data/v46_manifest.json was started with plan {man.get('plan_hash')} / settings {man.get('settings_hash')}; "
             "it cannot be continued with this code.")
        return man, 2
    lock = os.path.join(PATHS["logs"], "v46_lock.json")
    if man.get("complete") and os.path.exists(lock):
        _log("the manifest is complete and the evaluation has started: no change is made to it")
        return man, 0
    man["environment"] = env
    man["code_release"] = CODE_RELEASE
    man.pop("stopped", None)
    code = 0
    for name in datasets:
        e = man["datasets"].setdefault(name, {"dataset": name, "status": "pending"})
        if e.get("status") == "stopped":
            _log(f"{name}: stopped by a rule of the plan in an earlier run ({str(e.get('reason', ''))[:300]}); it is not built "
                 "again - a stop is resolved only by a declared deviation (plan 3.4 item 6). Send results/logs/v46_build.log.")
            code = 2
            continue
        if e.get("status") in FINAL:
            if e.get("status") == "included" and not (os.path.exists(final_file(name)) and _sha256(final_file(name)) == e.get("file_sha256")):
                _log(f"{name}: the session-2 file is missing or differs from the manifest - built again")
            else:
                continue
        e.update({"status": "pending", "updated": _now()})
        e.pop("reason", None)
        try:
            build_dataset(name, man)
            if e.get("status") == "excluded":
                st = State(name)
                poolc.delete_kept(name, st.state)
                st.cleanup()
        except Pending as ex:
            e.update({"status": "pending", "note": str(ex)})
            _log(f"{ex}; run the same command again (a subject is given up after {V46['rules']['max_subject_attempts']} attempts)")
            code = max(code, 1)
        except poolc.DiskSpaceLow as ex:
            e.update({"status": "pending", "note": str(ex)})
            man["stopped"] = f"not enough free disk space - {ex}"
            _log(f"STOPPED: {man['stopped']}. Free disk space and run the same command again; finished subjects are kept.")
            write_manifest(man)
            return man, max(code, 1)
        except poolc.StoreIncomplete as ex:
            e.update({"status": "pending", "note": str(ex)})
            _log(f"{name}: {ex} - nothing was read from the copy; run the same command again (only missing files are downloaded)")
            code = max(code, 1)
        except (Stop, poolc.AuditFailed) as ex:
            e.update({"status": "stopped", "reason": str(ex)})
            _log(f"STOP for {name} (rule of the plan): {ex}")
            freed = poolc.delete_kept(name, State(name).state)      # the staging folder is kept for the diagnosis
            if freed > 0.05:
                _log(f"{name}: deleted {freed:.1f} GB of downloads")
            code = 2
        except Exception as ex:
            e.update({"status": "error", "error": f"{type(ex).__name__}: {ex}"[:600]})
            logger.warning(traceback.format_exc())
            _log(f"{name}: FAILED - {type(ex).__name__}: {str(ex)[:400]}; run the same command again")
            code = max(code, 1)
        e["updated"] = _now()
        write_manifest(man)
    man = write_manifest(man)
    if code == 0 and not man["complete"]:
        code = 1
    _log(f"manifest {man['manifest_hash']}: included {man['included']}; test set {man['test_set']}; "
         f"{'complete' if man['complete'] else 'NOT complete'}")
    return man, code


# =============================================================================================
# Analysis environment
# =============================================================================================
def check_manifest():
    """(ok, rows, manifest): complete, built for this plan and settings, its own hash, the session-1 inputs, every file's
    SHA-256 (session 2; Ma2022's session-1 checkpoint)."""
    man = load_manifest()
    rows = []
    if man is None:
        return False, [{"Dataset": "-", "Status": f"{manifest_path()} is missing: run  python code/main.py --v46-build  first"}], None
    ok = True
    rec = manifest_hash(json.loads(json.dumps(man, default=str)))
    if man.get("manifest_hash") != rec:
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"its stored hash {man.get('manifest_hash')} differs from its content ({rec}): "
                                                     "changed outside the build"})
    if (man.get("settings_hash"), man.get("plan_hash")) != (settings_hash(), plan_hash()):
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"built for settings {man.get('settings_hash')} / plan {man.get('plan_hash')}, "
                                                     f"this code has {settings_hash()} / {plan_hash()}"})
    if not man.get("complete"):
        ok = False
        open_ = [n for n, e in (man.get("datasets") or {}).items() if e.get("status") not in FINAL]
        rows.append({"Dataset": "manifest", "Status": f"not complete (stopped, pending or failing: {', '.join(open_) or 'none'})"})
    man44 = None
    if not man.get("smoke"):
        ok_in, in_rows, man44 = check_session1_inputs()
        if not ok_in:
            ok = False
            rows += [{"Dataset": r["Item"], "Status": r["Status"]} for r in in_rows if not r.get("Ok")]
    for ds, e in (man.get("datasets") or {}).items():
        if e.get("status") != "included":
            rows.append({"Dataset": ds, "Status": f"{e.get('status')}: {e.get('reason', '')}"})
            continue
        p = final_file(ds)
        if not os.path.exists(p):
            ok = False
            rows.append({"Dataset": ds, "Status": f"session-2 file missing: {p}"})
            continue
        if _sha256(p) != e.get("file_sha256"):
            ok = False
            rows.append({"Dataset": ds, "Status": "session-2 file: SHA-256 differs from the manifest"})
            continue
        want1 = expected_session1_sha(ds, man44, man) if not man.get("smoke") else e.get("session1_checkpoint_sha256")
        path1, _ = session1_checkpoint(ds)
        if path1 is None or want1 is None or _sha256(path1) != want1:
            ok = False
            rows.append({"Dataset": ds, "Status": "session-1 checkpoint missing or its SHA-256 differs"})
            continue
        rows.append({"Dataset": ds, "Status": f"ok ({e['n_subjects_s2']} of {e['n_subjects_s1']} subjects, {e['n_trials_s2']} "
                                               f"session-2 trials; O2 {'passes' if (e.get('order') or {}).get('O2_pass') else 'fails'})"})
    return ok, rows, man


def load_session2(ds):
    """(X, y, int groups, ch_names) of session 2; fails closed if the manifest or the file does not match."""
    from data_io import subject_number
    man = load_manifest()
    e = (man or {}).get("datasets", {}).get(ds)
    if not e or e.get("status") != "included":
        raise RuntimeError(f"{ds}: session 2 is not included in {manifest_path()}")
    p = final_file(ds)
    if not os.path.exists(p) or _sha256(p) != e.get("file_sha256"):
        raise RuntimeError(f"{ds}: the session-2 file is missing or differs from the manifest")
    with np.load(p, allow_pickle=True) as z:
        X, y, g, ch = z["X"], z["y"], z["groups"], [str(c) for c in z["ch_names"].tolist()]
    return X, y, np.array([subject_number(s) for s in g], dtype=np.int64), ch


def session1_file_check(ds, source_file):
    """The unit's session-1 file must be the checked checkpoint (the SHA-256 the manifests give)."""
    man = load_manifest() or {}
    man44 = None if man.get("smoke") else _load_json(v44_manifest_path(), None)
    want = expected_session1_sha(ds, man44, man) if not man.get("smoke") else \
        ((man.get("datasets") or {}).get(ds) or {}).get("session1_checkpoint_sha256")
    if not source_file or want is None or _sha256(source_file) != want:
        raise RuntimeError(f"{ds}: the session-1 file read ({source_file}) is not the checked checkpoint")


# =============================================================================================
# Smoke test only (analysis environment): stand-in session 2 from the session-1 checkpoints
# =============================================================================================
def smoke_session2(datasets=None):
    """Stand-in 'session 2' for the smoke test, made from the (8-subject) session-1 checkpoints that are present: every
    subject's trials in reverse order, scaled by 1.1 with a little noise. It only exercises the code paths; the numbers
    mean nothing. Written inside results_smoke/, with a manifest that says so."""
    from data_io import load_dataset, _format_subject_group_id
    man = init_manifest()
    man.update({"smoke": True, "note": "STAND-IN data for the smoke test: session 1 reversed, scaled and noised"})
    rng = np.random.RandomState(46)
    for ds in datasets or V46["datasets"]:
        path1, _ = session1_checkpoint(ds)
        if path1 is None:
            man["datasets"][ds] = {"dataset": ds, "status": "excluded", "reason": "no session-1 checkpoint (smoke test)"}
            continue
        X, y, g, ch, info = load_dataset(ds)
        Xs, ys, gs, zs = [], [], [], {}
        for s in np.unique(g):
            m = np.flatnonzero(g == s)[::-1]
            Xs.append(1.1 * X[m] + 0.05 * float(np.std(X)) * rng.standard_normal(X[m].shape).astype(np.float32))
            ys.append(y[m])
            gs.extend([_format_subject_group_id(ds, int(s))] * len(m))
            zs[str(int(s))] = _runs_z(y[m])
        os.makedirs(data_dir(), exist_ok=True)
        path = final_file(ds)
        np.savez(path, X=np.concatenate(Xs).astype(np.float32), y=np.concatenate(ys).astype(np.int64), groups=np.array(gs),
                 ch_names=np.array(ch))
        man["datasets"][ds] = {"dataset": ds, "status": "included", "n_subjects_s1": int(len(np.unique(g))),
                               "n_subjects_s2": int(len(np.unique(g))), "n_trials_s2": int(len(y)), "ch_names": list(ch),
                               "file": os.path.basename(path), "file_sha256": _sha256(path),
                               "session1_checkpoint": os.path.basename(info.get("source_file") or path1),
                               "session1_checkpoint_sha256": _sha256(info.get("source_file") or path1),
                               "order": {"O1": True, "O2_pass": True, "O2_median_z": float(np.median(list(zs.values()))),
                                         "runs_z": zs},
                               "note": "STAND-IN for the smoke test"}
    write_manifest(man)
    return man
