"""
ProjectEEG v4.8 - inputs of the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, section 3.1): import, checks, loaders.

Import (main.py --v48-import FOLDER ...): the files read by the inventory of release 4.8.0 are copied read-only from the
earlier project folders into data/ of this folder, each checked against the SHA-256 of the inventory's file table
(V48I_files.csv, whose own SHA-256 is frozen in CONFIG V48): the session-1 checkpoints, the session-2 files of v4.5 and
v4.6, the v4.7.2 subject-session files, the four source manifests (their stored hash = recomputed hash = the frozen value)
and the three locked tables (data/v48/: V46_arms and V472_arms for the reproduction check, V45B_arms for the Part B
comparison). A file whose hash differs is not copied. The import
record data/v48/v48_import.json lists every file with its SHA-256; nothing is written into the source folders.

Loaders: session 1 through data_io.load_dataset (the file read must be the imported one), session 2 through the loaders of
v4.5 (session2.load_session2) and v4.6 (build46.load_session2), which check their own manifests; the subject-sessions named
in CONFIG V48 'expected/excluded' are removed before anything is computed (plan 3.2: from training and from evaluation; a
subject whose session 1 is excluded has no session 2 either). The v4.7 datasets are read by build472.load_session inside
the unchanged v4.7.2 unit.
"""
import os
import json
import shutil
import hashlib
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import PATHS, RUNTIME
from v48_settings import V48


def _now():
    return datetime.now().isoformat(timespec="seconds")


def sha256_file(path, block=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def v48_dir():
    return os.path.join(PATHS["data"], V48["folders"]["data"])


def record_path():
    return os.path.join(v48_dir(), "v48_import.json")


def files_table_path():
    return os.path.join(v48_dir(), "V48I_files.csv")


def locked_path(name):
    return os.path.join(v48_dir(), f"{name}.csv")


def data_path(rel):
    """data/... (as the inventory records it) -> the same file under this project's data folder."""
    parts = str(rel).replace("\\", "/").split("/")
    if parts and parts[0] == "data":
        parts = parts[1:]
    return os.path.join(PATHS["data"], *parts)


# =============================================================================================
# Manifests of the sources (their own hash functions)
# =============================================================================================
def manifest_hash(kind, man):
    man = json.loads(json.dumps(man, default=str))
    if kind == "v44":
        import poolc
        return poolc.manifest_hash(man)
    if kind == "v45":
        import session2
        return session2.manifest_hash(man)
    if kind == "v46":
        import build46
        return build46.manifest_hash(man)
    if kind == "v472":
        import build472
        return build472.manifest_hash(man)
    raise ValueError(kind)


def manifest_ok(kind, path):
    """(ok, text): stored hash = recomputed hash = the frozen value."""
    man = _load_json(path)
    if man is None:
        return False, "missing or unreadable"
    rec = manifest_hash(kind, man)
    want = V48["manifests"][kind]["hash"]
    ok = man.get("manifest_hash") == rec == want
    return ok, f"stored {man.get('manifest_hash')}, recomputed {rec}, frozen {want}"


# =============================================================================================
# Import (plan 3.1, section 9 step 2)
# =============================================================================================
def _copy(src, dst, want_sha):
    """Copies src to dst through a temporary file; returns the SHA-256 of dst (checked by the caller)."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = f"{dst}.{os.getpid()}.tmp"
    shutil.copyfile(src, tmp)
    got = sha256_file(tmp)
    if got != want_sha:
        os.remove(tmp)
        return got
    os.replace(tmp, dst)
    return got


def _find(sources, rel, want_sha):
    """The first copy of rel in the given folders whose SHA-256 is want_sha: (path or None, notes)."""
    notes = []
    for s in sources:
        p = os.path.join(s, *str(rel).replace("\\", "/").split("/"))
        if not os.path.exists(p):
            continue
        got = sha256_file(p)
        if got == want_sha:
            return p, notes
        notes.append(f"{p}: SHA-256 {got[:12]} differs")
    return None, notes


def _place(sources, rel, want_sha, dst):
    """(ok, status): dst holds want_sha afterwards (already in place, or copied from a source folder)."""
    if os.path.exists(dst) and sha256_file(dst) == want_sha:
        return True, "already in place"
    src, notes = _find(sources, rel, want_sha)
    if src is None:
        return False, "not found with its SHA-256 in the given folders" + (f" ({'; '.join(notes)})" if notes else "")
    got = _copy(src, dst, want_sha)
    if got != want_sha:
        return False, f"copied file has SHA-256 {got[:12]} - NOT copied"
    return True, f"copied from {src}"


def read_files_table(path):
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    need = {"kind", "dataset", "session", "subject", "folder", "file", "sha256", "status"}
    if not need <= set(d.columns):
        raise RuntimeError(f"{path}: columns {sorted(need - set(d.columns))} missing")
    return d


def _subject_txt(v):
    """The inventory table stores the subject of a v4.7.2 row as '1.0' (a float column, empty for checkpoints): '1'."""
    v = str(v).strip()
    if v in ("", "nan", "None"):
        return ""
    return str(int(float(v)))


def wanted_files(table):
    """The rows to import: the kinds of CONFIG V48 whose status is 'ok' (one row per file; copies are not rows)."""
    d = table[table["kind"].isin(V48["import_kinds"]) & (table["status"] == "ok")]
    return [dict(r, subject=_subject_txt(r["subject"])) for _, r in d.iterrows()]


def import_inputs(sources):
    """Returns (exit code, rows). Fail closed: a file whose hash differs is not copied; the record is written only when
    every item is in place."""
    sources = [os.path.abspath(s) for s in sources]
    rows = []
    for s in sources:
        if not os.path.isdir(s):
            rows.append({"Item": s, "Status": "folder not found", "Ok": False})
    # the inventory's file table (this folder first, then the given folders)
    inv = V48["inventory"]
    dst_t = files_table_path()
    ok_t, st = _place([config.PROJECT_ROOT] + sources, inv["files_table"], inv["files_table_sha256"], dst_t)
    rows.append({"Item": "inventory file table V48I_files.csv", "Status": st, "Ok": ok_t})
    if not ok_t:
        return 2, rows
    table = read_files_table(dst_t)
    files = []
    for r in wanted_files(table):
        dst = data_path(r["file"])
        ok, st = _place(sources, r["file"], r["sha256"], dst)
        rows.append({"Item": f"{r['kind']} {r['dataset']} {r['session']}" + (f" sub-{r['subject']}" if r["subject"] else ""),
                     "Status": st, "Ok": ok})
        files.append({"kind": r["kind"], "dataset": r["dataset"], "session": r["session"], "subject": r["subject"],
                      "file": r["file"].replace("\\", "/"), "sha256": r["sha256"]})
    manifests = {}
    for kind, m in V48["manifests"].items():
        found = None
        for s in sources:
            p = os.path.join(s, *m["file"].split("/"))
            if os.path.exists(p) and manifest_ok(kind, p)[0]:
                found = p
                break
        if found is None:
            rows.append({"Item": f"manifest {m['file']}", "Status": f"not found with hash {m['hash']} in the given folders",
                         "Ok": False})
            continue
        sha = sha256_file(found)
        ok, st = _place([os.path.dirname(os.path.dirname(found))], m["file"], sha, data_path(m["file"]))
        rows.append({"Item": f"manifest {m['file']} ({m['hash']})", "Status": st, "Ok": ok})
        manifests[kind] = {"file": m["file"], "hash": m["hash"], "sha256": sha}
    locked = {}
    for name, t in V48["locked_tables"].items():
        ok, st = _place(sources, t["file"], t["sha256"], locked_path(name))
        rows.append({"Item": f"locked table {name}", "Status": st, "Ok": ok})
        locked[name] = {"file": f"data/{V48['folders']['data']}/{name}.csv", "sha256": t["sha256"]}
    ok_all = bool(rows) and all(r["Ok"] for r in rows)
    if ok_all:
        rec = {"version": V48["version"], "written": _now(), "inventory": dict(inv), "files": files,
               "manifests": manifests, "locked": locked, "sources": sources}
        rec["record_hash"] = record_hash(rec)
        os.makedirs(v48_dir(), exist_ok=True)
        with open(record_path(), "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=1)
        rows.append({"Item": "import record", "Status": f"data/{V48['folders']['data']}/v48_import.json "
                                                        f"({rec['record_hash']})", "Ok": True})
    return (0 if ok_all else 2), rows


def record_hash(rec):
    core = {k: rec.get(k) for k in ("version", "inventory", "files", "manifests", "locked")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:12]


def load_record():
    return _load_json(record_path())


# =============================================================================================
# Checks at every start (plan 3.1: any difference stops the run)
# =============================================================================================
def check_inputs(hash_files=True):
    """(ok, rows, record): the import record (its own hash, the frozen inventory table and manifests), every imported
    file with its SHA-256, the four manifests, the three locked tables."""
    rec = load_record()
    if rec is None:
        return False, [{"Item": "import record", "Status": f"{record_path()} missing: run  python code/main.py --v48-import "
                                                           "<folders>  first", "Ok": False}], None
    rows = []
    good = rec.get("record_hash") == record_hash(rec) and rec.get("inventory") == V48["inventory"]
    rows.append({"Item": "import record", "Status": f"hash {rec.get('record_hash')}" + ("" if good else
                 " - differs from its content or from CONFIG V48"), "Ok": bool(good)})
    p = files_table_path()
    ok_t = os.path.exists(p) and sha256_file(p) == V48["inventory"]["files_table_sha256"]
    rows.append({"Item": "V48I_files.csv", "Status": "SHA-256 as frozen" if ok_t else "missing or differs", "Ok": ok_t})
    if ok_t:
        want = {(r["file"].replace("\\", "/"), r["sha256"]) for r in wanted_files(read_files_table(p))}
        have = {(f["file"], f["sha256"]) for f in rec.get("files", [])}
        rows.append({"Item": "files of the record", "Status": f"{len(have)} files" + ("" if want == have else
                     f" - {len(want - have)} of the inventory missing, {len(have - want)} not in the inventory"),
                     "Ok": want == have})
    bad = []
    if hash_files:
        for f in rec.get("files", []):
            q = data_path(f["file"])
            if not os.path.exists(q) or sha256_file(q) != f["sha256"]:
                bad.append(f["file"])
    rows.append({"Item": "imported files", "Status": (f"{len(rec.get('files', []))} files, SHA-256 as recorded" if not bad else
                 f"{len(bad)} missing or changed: {', '.join(bad[:5])}"), "Ok": not bad})
    for kind, m in V48["manifests"].items():
        ok, st = manifest_ok(kind, data_path(m["file"]))
        rows.append({"Item": f"manifest {m['file']}", "Status": st, "Ok": ok})
    for name, t in V48["locked_tables"].items():
        q = locked_path(name)
        ok = os.path.exists(q) and sha256_file(q) == t["sha256"]
        rows.append({"Item": f"locked table {name}", "Status": "SHA-256 as frozen" if ok else "missing or differs", "Ok": ok})
    return all(r["Ok"] for r in rows), rows, rec


def expected_sha(kind, ds, session="s1", subject=""):
    rec = load_record() or {}
    for f in rec.get("files", []):
        if f["kind"] == kind and f["dataset"] == ds and f["session"] == session and str(f["subject"]) == str(subject):
            return f["sha256"]
    return None


# =============================================================================================
# Exclusions (plan 3.3) and loaders
# =============================================================================================
def excluded_subjects(ds, session="1"):
    return sorted(int(s) for d, ses, s, _ in V48["expected"]["excluded"] if d == ds and str(ses) == str(session))


def _drop(X, y, groups, subjects):
    if not subjects:
        return X, y, groups
    keep = ~np.isin(np.asarray(groups), np.asarray(subjects, dtype=np.int64))
    return X[keep], np.asarray(y)[keep], np.asarray(groups)[keep]


def load_session1(ds):
    """(X, y, int groups, ch_names) of session 1 without the excluded subjects; the file read must be the imported one
    (in the smoke test: any checkpoint data_io finds)."""
    from data_io import load_dataset
    X, y, groups, ch, info = load_dataset(ds)
    if not RUNTIME.get("smoke"):
        want = expected_sha("session1", ds)
        src = info.get("source_file")
        if want is None or not src or not os.path.exists(src) or sha256_file(src) != want:
            raise RuntimeError(f"{ds}: the session-1 file read ({src}) is not the imported file of the inventory")
    groups = np.asarray(groups)
    X, y, groups = _drop(X, y, groups, excluded_subjects(ds, "1"))
    return X, np.asarray(y), groups, list(ch)


def load_session2(ds):
    """(X, y, int groups, ch_names) of session 2 (the v4.5 or v4.6 file through its own loader) without the subjects whose
    session 1 or session 2 is excluded."""
    src = V48["two_session"][ds]
    if src == "v45":
        import session2
        X2, y2, g2, ch2 = session2.load_session2(ds)
        kind = "session2 v45"
    else:
        import build46
        X2, y2, g2, ch2 = build46.load_session2(ds)
        kind = "session2 v46"
    if not RUNTIME.get("smoke"):
        want = expected_sha(kind, ds, "s2")
        f = next((r["file"] for r in (load_record() or {}).get("files", []) if r["kind"] == kind and r["dataset"] == ds), None)
        if want is None or f is None or sha256_file(data_path(f)) != want:
            raise RuntimeError(f"{ds}: the session-2 file is not the imported file of the inventory")
    drop = sorted(set(excluded_subjects(ds, "1")) | set(excluded_subjects(ds, "2")))
    X2, y2, g2 = _drop(X2, y2, np.asarray(g2), drop)
    return X2, np.asarray(y2), g2, list(ch2)


def input_digest(ds):
    """Digest of what a unit of ds reads (SHA-256 of its files and its exclusions): part of the unit name."""
    rec = load_record() or {}
    files = sorted((f["kind"], f["file"], f["sha256"]) for f in rec.get("files", []) if f["dataset"] == ds
                   and f["kind"] != "v4.7.2")
    payload = {"files": files, "excluded": [list(map(str, e)) for e in V48["expected"]["excluded"] if e[0] == ds],
               "smoke": bool(RUNTIME.get("smoke"))}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:8]
