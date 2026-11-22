"""
ProjectEEG v4.7 - data of the confirmatory study on unseen datasets (docs/CONFIRMATORY_PLAN_V47.md, section 3 and 12).

  python code/main.py --v47-import <folder> [--v47-import <folder>]   (either environment; plan 12, item 11)
  python code/main.py --v47-build [--raw-dir D:\\ProjectEEG_data\\raw]  (data environment; plan 3.3-3.6)

Import: copies the BNCI2014_001 checkpoint (its name carries the settings hash data_io expects) for the loader equivalence
check, Stage V and the smoke test. It changes nothing in the source folders.

Build (each step resumable; the same command continues where it stopped):
  0  environment (pinned MOABB, MNE range) and the frozen check
  1  loader equivalence: loaders47.raw_to_epochs on MOABB's raw runs of BNCI2014_001 subject 1 must reproduce the
     checkpoint within 0.001 SD (before any v4.7 file is downloaded); a failure stops everything
  2  pinned listings (OpenNeuro snapshot 1.0.3, figshare version 1) and the documentation files
  per dataset:
  3  release check: every needed file in the listing (missing -> subject-session excluded; > 10% -> stop)
  4  probe (first subject, first session): channels, sampling rate, event audit, Ma2022 MAT cross-check; then its sessions
  5  subjects, one at a time: files fetched and checked, every session epoched, usable sessions stored as npz, raw files
     deleted; the timing check of ds007221
  6  assembly: count rule, subject and dataset rules, O2 runs test, the test set
A rule that stops the build stops it for that dataset only (status 'stopped', exit code 2); the others go on. The analysis
refuses a manifest with a stopped or pending dataset. data/v47_manifest.json lists everything. Nothing here looks at a
classification result. This module imports neither torch nor evaluation code (data environment).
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
from v47_settings import V47, settings_hash, plan_hash
import loaders47 as L

RETRY_SLEEP_S = 20
FINAL = ("included", "excluded")
DEFAULT_RAW_DIR_WINDOWS = "D:\\ProjectEEG_data\\raw"
DISK_MARGIN_GB = 5.0
FETCH_TRIES = 3
GB_PER_SUBJECT = {"XEnvGraz": 1.3, "XEnvHybridGraz": 0.6, "Ma2022": 0.05}


class Stop(RuntimeError):
    """A rule of the plan stops the build for one dataset (exit code 2)."""


class Pending(RuntimeError):
    """Subjects failed in this run but have attempts left: run the same command again (exit code 1)."""


class DiskSpaceLow(RuntimeError):
    pass


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    line = f" [v4.7 build] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "v47_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


def _atomic_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=str)
    os.replace(tmp, path)


def _load_json(path, default):
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return default


def _err_text(ex):
    parts, seen, c = [f"{type(ex).__name__}: {ex}"], {id(ex)}, ex.__cause__ or ex.__context__
    while c is not None and id(c) not in seen and len(parts) < 4:
        seen.add(id(c))
        parts.append(f"{type(c).__name__}: {c}")
        c = c.__cause__ or c.__context__
    return " <- caused by ".join(parts)


# =============================================================================================
# Paths
# =============================================================================================
def _root():
    """data/ - or, in the smoke test, a folder inside results_smoke/ so that stand-in data never sit next to real ones."""
    return os.path.join(PATHS["results"], "v47_smoke_data") if RUNTIME.get("smoke") else PATHS["data"]


def manifest_path():
    return os.path.join(_root(), "v47_manifest.json")


def data_dir(ds):
    return os.path.join(_root(), "v47", ds)


def subject_file(ds, sub, ses):
    return os.path.join(data_dir(ds), f"sub-{int(sub):03d}_{ses}.npz")


def erd_file(ds):
    return os.path.join(data_dir(ds), f"erd_{ds}.npz")


def listing_dir():
    return os.path.join(_root(), "v47_listings")


def staging_dir(ds):
    return os.path.join(PATHS["cache"], "v47_build", ds)


def raw_dir():
    d = RUNTIME.get("v47_raw_dir")
    if d:
        return os.path.abspath(d)
    if os.name == "nt":
        return DEFAULT_RAW_DIR_WINDOWS
    return os.path.join(PATHS["data"], "v47_raw")


def load_manifest():
    return _load_json(manifest_path(), None)


def _rel(path):
    return os.path.relpath(path, _root()).replace(os.sep, "/")


# =============================================================================================
# Small rules
# =============================================================================================
def protocol_c_check(y):
    """Plan 12, item 9: the protocol C split as evaluation.split_subject_trials (balanced first calibration trials) and
    online_alignment.causal_split (>= 20 evaluation trials and >= 5 per class after the block), without importing them
    (this module runs in the data environment). Returns (ok, record)."""
    y = np.asarray(y).astype(int)
    n_total = len(y)
    tr, abl = CONFIG["TRAINING"], CONFIG["ABLATION"]
    pc = CONFIG["V43"]["protocol_c"]
    if n_total < 3:
        return False, {"block_end": None, "n_eval": 0, "per_class": [0, 0], "reason": f"{n_total} trials"}
    use_balanced = abl.get("use_balanced_chrono_split", True)
    calib_mode = tr.get("calibration_mode", "fixed_trials")
    max_frac = float(tr.get("max_calib_fraction", 0.45))
    n_calib = int(tr.get("calibration_trials", 20)) if calib_mode == "fixed_trials" else None
    if n_calib is not None and n_calib > 0:
        target = min(int(n_calib), max(2, int(n_total * max_frac)))
    else:
        target = max(2, int(n_total * float(tr.get("calibration_ratio", 0.40))))
    i0, i1 = np.where(y == 0)[0], np.where(y == 1)[0]
    if (not use_balanced) or len(i0) < 2 or len(i1) < 2:
        split = min(max(1, target), n_total - 1)
        tune, ev = np.arange(split), np.arange(split, n_total)
    else:
        n0 = min(len(i0) - 1, max(1, target // 2))
        n1 = min(len(i1) - 1, max(1, target - n0))
        tune = np.sort(np.concatenate([i0[:n0], i1[:n1]]))
        ev = np.sort(np.concatenate([i0[n0:], i1[n1:]]))
    block_end = int(np.max(tune))
    evc = ev[ev > block_end]
    c0, c1 = int(np.sum(y[evc] == 0)), int(np.sum(y[evc] == 1))
    rec = {"block_end": block_end, "block_length": block_end + 1, "n_eval": int(len(evc)), "per_class": [c0, c1]}
    if len(evc) < int(pc["min_eval_trials"]):
        return False, dict(rec, reason=f"{len(evc)} evaluation trials after the calibration block (< {pc['min_eval_trials']})")
    if min(c0, c1) < int(pc["min_per_class"]):
        return False, dict(rec, reason=f"{c0}/{c1} trials per class after the calibration block (< {pc['min_per_class']})")
    return True, dict(rec, reason="")


def runs_z(y):
    from order_audit import runs_test
    return runs_test(np.asarray(y))[2]


def count_ok(found, documented):
    """Plan 12, item 4: |found - documented| <= 10% of documented (ds007221), or inside the declared range (Ma2022)."""
    if documented is None:
        return None
    if isinstance(documented, (list, tuple)):
        return bool(documented[0] <= found <= documented[1])
    return bool(abs(found - documented) <= float(V47["rules"]["count_tolerance"]) * documented)


# =============================================================================================
# Manifest
# =============================================================================================
def manifest_hash(man):
    core = {k: man.get(k) for k in ("version", "settings_hash", "plan_hash", "test_set", "equivalence", "listings")}
    core["datasets"] = {}
    for n, e in sorted((man.get("datasets") or {}).items()):
        core["datasets"][n] = {k: v for k, v in e.items() if k not in ("updated", "note", "error")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def test_set(man):
    """Included datasets that pass O1 and O2 (plan 3.5), in the declared order."""
    out = []
    for ds in V47["datasets"]:
        e = (man.get("datasets") or {}).get(ds) or {}
        if e.get("status") == "included" and V47["order_o1"].get(ds) and (e.get("order") or {}).get("O2_pass"):
            out.append(ds)
    return out


def write_manifest(man):
    ds = man.setdefault("datasets", {})
    names = V47["datasets"] if not man.get("smoke") else list(ds)
    man["included"] = [n for n in names if (ds.get(n) or {}).get("status") == "included"]
    eq_ok = man.get("smoke") or (man.get("equivalence") or {}).get("status") == "passed"
    man["complete"] = bool(eq_ok and all((ds.get(n) or {}).get("status") in FINAL for n in names))
    man["test_set"] = test_set(man) if not man.get("smoke") else list(man["included"])
    man["updated"] = _now()
    man["manifest_hash"] = manifest_hash(json.loads(json.dumps(man, default=str)))
    _atomic_json(manifest_path(), man)
    return man


def init_manifest():
    return {"version": "4.7", "code_release": CODE_RELEASE, "created": _now(), "settings_hash": settings_hash(),
            "plan_hash": plan_hash(), "datasets": {}, "listings": {}}


# =============================================================================================
# Import (plan 12, item 11)
# =============================================================================================
def _find_in(source, name):
    for d in (source, os.path.join(source, "data"), os.path.join(source, "data", "checkpoints")):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


def import_inputs(sources):
    """Copies the BNCI2014_001 checkpoint from earlier project folders into data/checkpoints/. Returns (exit code, rows).
    Fail closed: a file whose name does not carry the settings hash data_io expects is not copied."""
    from data_io import compute_dataset_checkpoint_hash
    ds = V47["equivalence"]["dataset"]
    rows = []
    sources = [os.path.abspath(s) for s in sources]
    found = None
    for s in sources:
        if not os.path.isdir(s):
            rows.append({"Item": s, "Status": "folder not found", "Ok": False})
            continue
        for d in (os.path.join(s, "data", "checkpoints"), os.path.join(s, "checkpoints"), s):
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d), reverse=True):
                if f.startswith("checkpoint_v3_") and f"_{ds}_" in f and f.endswith(".npz") and found is None:
                    found = os.path.join(d, f)
    if found is None:
        rows.append({"Item": ds, "Status": "no checkpoint found in the given folders (give the v4.6 or v4.5 folder)",
                     "Ok": False})
        return 2, rows
    fname = os.path.basename(found)
    try:
        with np.load(found, allow_pickle=True) as z:
            ch = [str(c) for c in z["ch_names"].tolist()]
        good = fname.endswith(f"_{compute_dataset_checkpoint_hash(ds, CONFIG['DATASETS'].get(ds, {}), ch)}.npz")
    except Exception as ex:
        good = False
        fname = f"{fname} ({type(ex).__name__})"
    if not good:
        rows.append({"Item": ds, "Status": f"{fname}: settings hash in the name differs - NOT copied", "Ok": False})
        return 2, rows
    dst = os.path.join(PATHS["checkpoints"], os.path.basename(found))
    if os.path.exists(dst) and L.sha256_file(dst) == L.sha256_file(found):
        rows.append({"Item": ds, "Status": f"{fname}: already in place", "Ok": True})
        return 0, rows
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + f".{os.getpid()}.tmp"
    shutil.copy2(found, tmp)
    os.replace(tmp, dst)
    rows.append({"Item": ds, "Status": f"{fname}: copied ({os.path.getsize(dst) / 1e6:.0f} MB) from {os.path.dirname(found)}",
                 "Ok": True})
    return 0, rows


def checkpoint_path():
    from data_io import _find_dataset_checkpoint
    ds = V47["equivalence"]["dataset"]
    p, _ = _find_dataset_checkpoint(ds, CONFIG["DATASETS"].get(ds, {}))
    return p


# =============================================================================================
# Rule 1: loader equivalence (plan 3.4 item 1; 12, items 1-2)
# =============================================================================================
def _moabb_dataset(name):
    from data_io import _instantiate_moabb_dataset
    cfg = CONFIG["DATASETS"].get(name, {"moabb_class": name})
    obj = _instantiate_moabb_dataset(cfg.get("moabb_class", name), init_kwargs=cfg.get("init_kwargs"))
    try:
        import heldout_disk as HD
        HD.attach_store(obj)
    except Exception:
        pass
    return obj


def equivalence_check():
    """Returns the record {'status': 'passed'|'failed', ...}; raises on errors (downloads, imports): run again."""
    import poolc
    from data_io import load_dataset
    from moabb.paradigms import LeftRightImagery
    from moabb.datasets.preprocessing import RawToEvents, SetRawAnnotations
    q = V47["equivalence"]
    name, sub = q["dataset"], int(q["subject"])
    path = checkpoint_path()
    if path is None:
        raise RuntimeError(f"the {name} checkpoint is missing: run  python code/main.py --v47-import <v4.6 folder>  first")
    X, y, g, ch, info = load_dataset(name)
    m = np.asarray(g) == sub
    Xc, yc = np.asarray(X)[m], np.asarray(y)[m]
    rec = {"dataset": name, "subject": sub, "checkpoint": os.path.basename(path), "checkpoint_sha256": L.sha256_file(path),
           "checkpoint_trials": int(len(yc)), "channels": list(ch)}
    ds = _moabb_dataset(name)
    paradigm = LeftRightImagery(fmin=V47["prep"]["l_freq"], fmax=V47["prep"]["h_freq"], tmin=0.0, tmax=None,
                                resample=V47["prep"]["target_sfreq"])
    event_id = dict(paradigm.used_events(ds))
    interval = list(ds.interval)
    with poolc._DownloadEnv():
        data = ds.get_data(subjects=[sub])
    sessions = list(data[sub].keys())
    first = sessions[0]
    Xs, ys, runs = [], [], []
    raw_names = None
    for run, raw in data[sub][first].items():
        gm = L.grid_map(raw.ch_names)
        missing = [c for c in ch if c not in gm]
        if missing:
            return dict(rec, status="failed", reason=f"run {run}: checkpoint channels {missing} not in the raw")
        raw_names = [gm[c] for c in ch]
        r2 = raw.copy()
        SetRawAnnotations(event_id, interval=interval).transform(r2)
        ev = RawToEvents(event_id=event_id, interval=interval).transform(r2)
        if len(ev) == 0:
            continue
        Xr, yr, _, inf = L.raw_to_epochs(raw, ev, event_id, interval, raw_names)
        Xs.append(Xr)
        ys.append(yr)
        runs.append({"run": str(run), "epochs": inf["epochs"], "dropped": inf["dropped"]})
    rec.update({"moabb_session": str(first), "runs": runs, "event_id": event_id, "interval": interval})
    if not Xs:
        return dict(rec, status="failed", reason="no epochs from MOABB's raw runs")
    Xn, yn = np.concatenate(Xs), np.concatenate(ys)
    rec["new_trials"] = int(len(yn))
    if len(yn) != len(yc):
        return dict(rec, status="failed", reason=f"{len(yn)} trials now, {len(yc)} in the checkpoint")
    if not np.array_equal(yn, yc):
        return dict(rec, status="failed", reason="labels differ from the checkpoint")
    t1 = int(Xc.shape[2])
    if Xn.shape[2] < t1:
        return dict(rec, status="failed", reason=f"{Xn.shape[2]} samples per trial (< {t1} in the checkpoint)")
    from data_io import ensure_microvolt_scale
    sd = float(np.std(Xc))
    diff = float(np.max(np.abs(ensure_microvolt_scale(Xn[:, :, :t1]) - Xc)) / sd) if sd > 0 else float("inf")
    rec["max_abs_diff_sd"] = diff
    # diagnostic (no rule): the same subject through MOABB's own paradigm
    try:
        par2 = LeftRightImagery(fmin=V47["prep"]["l_freq"], fmax=V47["prep"]["h_freq"], tmin=0.0, tmax=None,
                                resample=V47["prep"]["target_sfreq"], channels=raw_names)
        with poolc._DownloadEnv():
            Xm, lm, meta = par2.get_data(dataset=ds, subjects=[sub])
        mm = (meta["session"] == first).to_numpy()
        Xm = Xm[mm]
        a, b = L.window_slice(Xm.shape[2], V47["prep"]["target_sfreq"])
        Xm = Xm[:, :, a:b]
        if Xm.shape == Xn.shape:
            rec["diag_vs_moabb_paradigm_sd"] = float(np.max(np.abs(Xm - Xn)) / sd)
        else:
            rec["diag_vs_moabb_paradigm_sd"] = f"shapes differ {Xm.shape} vs {Xn.shape}"
    except Exception as ex:
        rec["diag_vs_moabb_paradigm_sd"] = f"not computed ({type(ex).__name__}: {str(ex)[:200]})"
    tol = float(q["max_abs_diff_sd"])
    if diff <= tol:
        return dict(rec, status="passed", reason="")
    return dict(rec, status="failed", reason=f"signal differs from the checkpoint by {diff:.5f} SD (> {tol})")


# =============================================================================================
# Listings and documentation (plan 12, item 10)
# =============================================================================================
def _listing_file(key):
    return os.path.join(listing_dir(), f"{key}.json")


def get_listing(man, key):
    """The pinned listing: fetched once, saved, and from then on read from disk and checked against the manifest's
    SHA-256. Returns {filename: entry}."""
    p = _listing_file(key)
    rec = (man.get("listings") or {}).get(key)
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            js = json.load(fh)
        sha = L.listing_sha(js["files"])
        if rec and rec.get("sha256") != sha:
            raise Stop(f"the saved listing {os.path.basename(p)} differs from the one recorded in the manifest")
    else:
        if key == "ds007221":
            d = V47["ds007221"]
            files = L.openneuro_listing(d["dataset"], d["tag"], d["api"])
            meta = {"dataset": d["dataset"], "tag": d["tag"], "doi": d["doi"]}
        else:
            f = V47["figshare"]
            files, m = L.figshare_listing(f["api"])
            meta = {"article": f["article"], "version": f["version"], "api_id": m.get("id"), "api_version": m.get("version"),
                    "doi": m.get("doi")}
            if int(m.get("version") or -1) != int(f["version"]) or int(m.get("id") or -1) != int(f["article"]):
                raise RuntimeError(f"figshare API returned article {m.get('id')} version {m.get('version')}")
        js = {"meta": meta, "fetched": _now(), "files": files}
        _atomic_json(p, js)
        sha = L.listing_sha(files)
    man.setdefault("listings", {})[key] = {"file": _rel(p), "sha256": sha, "n_files": len(js["files"]),
                                          "meta": js.get("meta"), "fetched": js.get("fetched")}
    return {f["filename"]: f for f in js["files"]}


def doc_file(key, listing, fname):
    """A documentation file of the listing (recordings.tsv, channels.tsv, ...), fetched once into the listings folder."""
    e = listing.get(fname)
    if e is None:
        raise Stop(f"{fname} is not in the pinned {key} listing")
    dest = os.path.join(listing_dir(), key + "_docs", fname.replace("/", "__"))
    L.fetch(e, dest)
    return dest


# =============================================================================================
# Needed files (plan 3.3, 3.4 item 2; 12, items 3-4)
# =============================================================================================
def _sub_label(ds, sub):
    return f"sub-{int(sub):02d}" if V47["source"][ds] == "ds007221" else f"sub-{int(sub):03d}"


def needed_ds007221(ds, recordings, listing):
    """{(sub, ses): {'runs': [{'run', 'stem', 'files', 'trial_count', 'documented_lr'}], 'documented', 'missing', 'scans'}}."""
    spec = V47["ds007221"]["runs"][ds]
    out = {}
    df = recordings
    for sub in V47["subjects"][ds]:
        sl = _sub_label(ds, sub)
        for ses in V47["sessions"][ds]:
            rows = df[(df["subject"] == sl) & (df["session"] == ses)]
            seen, runs = set(), []
            for _, r in rows.iterrows():
                task = str(r.get("task", "")).strip()
                acq = str(r.get("acquisition", "")).strip()
                acq = None if acq in ("", "N/A", "n/a", "nan") else acq
                if task not in spec["task"] or acq not in spec["acq"]:
                    continue
                stem = str(r["file"]).strip()
                if stem in seen:
                    continue
                seen.add(stem)
                types = [t for t in str(r.get("event_types", "")).split(",") if t.strip()]
                n_lr = sum(1 for t in types if t.strip() in V47["classes"])
                tc = int(float(r["trial_count"]))
                doc = tc * n_lr / len(types) if types else None
                base = f"{sl}/{ses}/eeg/{stem}"
                files = [f"{base}_eeg.vhdr", f"{base}_eeg.vmrk", f"{base}_eeg.eeg", f"{base}_events.tsv",
                         f"{base}_channels.tsv"]
                runs.append({"run": int(float(r["run"])), "stem": stem, "files": files, "trial_count": tc,
                             "documented_lr": doc, "sfreq": float(r.get("sampling_freq") or 0)})
            runs.sort(key=lambda d: d["run"])
            files = [f for rr in runs for f in rr["files"]]
            missing = [f for f in files if f not in listing]
            if not runs:
                missing = ["no run of this condition in recordings.tsv"]
            scans = f"{sl}/{ses}/{sl}_{ses}_scans.tsv"
            out[(sub, ses)] = {"runs": runs, "files": files, "missing": missing,
                               "documented": float(sum(rr["documented_lr"] or 0 for rr in runs)) if runs else None,
                               "scans": scans if scans in listing else None}
    return out


def needed_ma2022(listing):
    f = V47["figshare"]
    out = {}
    for sub in V47["subjects"]["Ma2022"]:
        for ses in V47["sessions"]["Ma2022"]:
            stem = f["file_stem"].format(sub=sub, ses=ses)
            files = [f"{stem}_eeg.edf", f"{stem}_events.tsv"]
            out[(sub, ses)] = {"runs": [{"run": 1, "stem": stem, "files": files}], "files": files,
                               "missing": [x for x in files if x not in listing],
                               "documented": list(V47["count_ranges"]["Ma2022"]), "mat": f"{stem}_eeg.mat", "scans": None}
    return out


# =============================================================================================
# Per-dataset state (staging folder, resumable)
# =============================================================================================
class State:
    def __init__(self, ds):
        self.ds = ds
        self.dir = staging_dir(ds)
        self.path = os.path.join(self.dir, "status.json")
        self.state = _load_json(self.path, {"dataset": ds, "subjects": {}, "created": _now()})

    def save(self):
        self.state["updated"] = _now()
        _atomic_json(self.path, self.state)

    def sub(self, sub):
        return self.state["subjects"].setdefault(str(sub), {"status": "pending", "attempts": 0, "sessions": {}})

    def erd_path(self, sub, ses):
        return os.path.join(self.dir, f"erd_sub-{int(sub):03d}_{ses}.npz")

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# =============================================================================================
# Files of one subject
# =============================================================================================
def _local(ds, fname):
    key = V47["source"][ds]
    return os.path.join(raw_dir(), key, *fname.split("/"))


def check_space(ds):
    d = raw_dir()
    os.makedirs(d, exist_ok=True)
    free = shutil.disk_usage(d).free / 1e9
    need = GB_PER_SUBJECT.get(ds, 1.0) * 1.2 + DISK_MARGIN_GB
    if free < need:
        raise DiskSpaceLow(f"{ds}: {free:.1f} GB free in {d}, about {need:.0f} GB needed for the next subject")


def fetch_files(ds, listing, names, notes=None):
    """Fetches and checks the listed files; returns {name: (local path, sha256)}. notes (a list) receives the files whose
    size differed from the listing but were confirmed by the server's MD5 (plan 12, item 10)."""
    out = {}
    for n in names:
        dest = _local(ds, n)
        r, last = None, None
        for k in range(FETCH_TRIES):            # network hiccups: the same attempt tries a file a few times
            try:
                r = L.fetch(listing[n], dest)
                break
            except Exception as ex:
                last = ex
                time.sleep(0 if RUNTIME.get("smoke") else 5 * (k + 1))
        if r is None:
            raise RuntimeError(f"{n}: download failed {FETCH_TRIES} times - {type(last).__name__}: {last}") from last
        if r.get("listing_size_differs") and notes is not None:
            notes.append(f"{n}: size {r['bytes']} differs from the listing, confirmed by the server's MD5")
        out[n] = (dest, L.sha256_file(dest))
    return out


def delete_raw(paths):
    if RUNTIME.get("keep_raw"):
        return 0.0
    freed = 0
    for p in paths:
        try:
            if os.path.isfile(p):
                freed += os.path.getsize(p)
                os.remove(p)
        except OSError:
            pass
    for p in sorted({os.path.dirname(x) for x in paths}, key=len, reverse=True):
        cur = p
        root = raw_dir()
        while cur.startswith(root + os.sep):
            try:
                os.rmdir(cur)
            except OSError:
                break
            cur = os.path.dirname(cur)
    return freed / 1e9


# =============================================================================================
# Reading one subject-session
# =============================================================================================
def _scans_info(path):
    """{acq_time (earliest), other columns of the first row} from a scans.tsv (descriptive, plan 12 item 14)."""
    if not path or not os.path.exists(path):
        return {}
    df = L.read_tsv(path)
    out = {}
    if "acq_time" in df.columns:
        t = sorted(v for v in df["acq_time"].tolist() if v and v.lower() not in ("n/a", "nan"))
        out["acq_time"] = t[0] if t else None
    for c in df.columns:
        if c not in ("filename", "acq_time") and len(df):
            out[f"scans_{c}"] = str(df[c].iloc[0])
    return out


def _channels_tsv_names(path):
    df = L.read_tsv(path)
    col = "name" if "name" in df.columns else df.columns[0]
    return [str(v) for v in df[col].tolist()]


def read_session_ds007221(ds, item, local, channels=None, probe=False):
    """Epochs of one ds007221 subject-session. channels: the dataset's grid channels (None at the probe). Returns
    (result dict, audit dict); raises L.AuditError for a failed audit."""
    sf_doc = float(V47["sfreq"][ds])
    Xs, ys, runs, onsets, audits = [], [], [], [], []
    erd_p, erd_n = None, 0
    grid_names = None
    for rr in item["runs"]:
        vhdr = local[rr["files"][0]][0]
        raw = L.read_brainvision(vhdr)
        sf = float(raw.info["sfreq"])
        if sf != sf_doc:
            raise L.AuditError(f"run {rr['run']}: sampling rate {sf} Hz (documented {sf_doc})")
        gm = L.grid_map(raw.ch_names)
        tsv_names = _channels_tsv_names(local[rr["files"][4]][0])
        not_listed = [g for g, rn in gm.items() if rn not in tsv_names]
        if not_listed:
            raise L.AuditError(f"run {rr['run']}: grid channels {not_listed} of the header are not in channels.tsv")
        want = list(gm) if channels is None else list(channels)
        lacking = [c for c in want if c not in gm]
        if lacking:
            raise L.AuditError(f"run {rr['run']}: channel(s) {lacking} of the dataset missing")
        if grid_names is None:
            grid_names = want
        df = L.read_tsv(local[rr["files"][3]][0])
        ev, labs, aud = L.run_events(df, sf, raw.first_samp)
        aud.update({"run": rr["run"], "trial_count_documented": rr["trial_count"],
                    "count_ok": count_ok(aud["class_events"], rr["trial_count"])})
        audits.append(aud)
        if probe:
            if not aud["increasing"] or not aud["gaps_ok"]:
                raise L.AuditError(f"run {rr['run']}: onsets not increasing or less than "
                                   f"{V47['rules']['min_onset_gap_s']} s apart (min gap {aud['min_gap_s']:.3f} s)")
            if not aud["count_ok"]:
                raise L.AuditError(f"run {rr['run']}: {aud['class_events']} class events, recordings.tsv documents "
                                   f"{rr['trial_count']} (> 10% apart)")
        if len(ev) == 0:
            continue
        rn = [gm[c] for c in grid_names]
        X, y, sel, inf = L.raw_to_epochs(raw, ev, {"left_hand": 1, "right_hand": 2}, V47["interval"][ds], rn)
        aud["epochs"], aud["dropped"] = inf["epochs"], inf["dropped"]
        Xs.append(X)
        ys.append(y)
        runs.append(np.full(len(y), rr["run"], dtype=np.int16))
        onsets.append((ev[sel, 0] - raw.first_samp) / sf)
        if "C3" in gm and "C4" in gm:
            p, n = erd_power(raw, ev, [gm["C3"], gm["C4"]])
            if n:
                erd_p = p * n if erd_p is None else erd_p + p * n
                erd_n += n
        del raw
        gc.collect()
    if probe:
        tot = {}
        for a in audits:
            for k, v in a["counts"].items():
                tot[k] = tot.get(k, 0) + v
        if not (tot.get("left_hand", 0) and tot.get("right_hand", 0)):
            raise L.AuditError(f"left- and right-hand events not both present ({tot})")
    if not Xs:
        return {"X": None, "y": np.zeros(0, int), "channels": grid_names, "erd": None}, {"runs": audits}
    res = {"X": np.concatenate(Xs), "y": np.concatenate(ys), "run": np.concatenate(runs), "onset": np.concatenate(onsets),
           "channels": grid_names, "erd": (erd_p / erd_n if erd_n else None), "erd_trials": erd_n}
    return res, {"runs": audits, "events_left_right": int(sum(a["left_right"] for a in audits))}


def erd_power(raw, events, names):
    """Mean power (bands, 2, bins) over the trials of one run and the number of trials (plan 12, item 13)."""
    import mne
    e = V47["erd"]
    r0 = raw.copy().pick(list(names))
    ann = r0.annotations
    keep = [i for i, d in enumerate(ann.description) if L._keep_annotation(d)] if ann is not None and len(ann) else []
    r0.set_annotations(ann[keep] if keep else None)
    sf = float(r0.info["sfreq"])
    bins = int(round((e["tmax"] - e["tmin"]) / e["bin_s"]))
    n_bin = int(round(e["bin_s"] * sf))
    out, n = [], 0
    for band in ("mu", "beta"):
        lo, hi = e["bands"][band]
        r = r0.copy().filter(l_freq=lo, h_freq=hi, method="iir", picks="data", verbose=False)
        ep = mne.Epochs(r, events, tmin=e["tmin"], tmax=e["tmax"], proj=False, baseline=None, preload=True, verbose=False,
                        event_repeated="drop", on_missing="ignore", reject_by_annotation=True)
        d = np.asarray(ep.get_data())
        n = len(d)
        if n == 0:
            return None, 0
        p = np.mean(d ** 2, axis=0)
        out.append(np.stack([p[:, k * n_bin:(k + 1) * n_bin].mean(axis=1) for k in range(bins)], axis=1))
    return np.stack(out, axis=0), n


def erd_db(p):
    """dB relative to the mean of the baseline bins (plan 12, item 13)."""
    e = V47["erd"]
    t = L.erd_times()
    base = (t >= e["baseline"][0]) & (t < e["baseline"][1])
    return 10.0 * np.log10(p / p[..., base].mean(axis=-1, keepdims=True))


def read_session_ma2022(item, local, channels=None, probe=False, mat_path=None, channels_tsv=None):
    """Epochs of one Ma2022 subject-session (plan 12, items 5-6)."""
    sf_doc = float(V47["sfreq"]["Ma2022"])
    edf = L.read_edf(local[item["files"][0]][0])
    gm = L.grid_map(edf["labels"])
    if channels_tsv is not None:
        names = _channels_tsv_names(channels_tsv)
        from data_io import normalize_channel_name
        listed = {normalize_channel_name(n).upper() for n in names}
        not_listed = [g for g in gm if g.upper() not in listed]
        if not_listed:
            raise L.AuditError(f"grid channels {not_listed} of the EDF header are not in channels.tsv")
    want = list(gm) if channels is None else list(channels)
    lacking = [c for c in want if c not in gm]
    if lacking:
        raise L.AuditError(f"channel(s) {lacking} of the dataset missing")
    idx = [edf["labels"].index(gm[c]) for c in want]
    bad = [want[k] for k, i in enumerate(idx) if not edf["valid"][i]]
    if bad:
        raise L.AuditError(f"grid channel(s) {bad} without a valid calibration in the EDF header")
    sfs = {edf["sfreq"][i] for i in idx}
    if sfs != {sf_doc}:
        raise L.AuditError(f"sampling rate {sorted(sfs)} Hz (documented {sf_doc})")
    n_samples = int(np.sum(np.isfinite(edf["data"][idx[0]])))
    df = L.read_tsv(local[item["files"][1]][0])
    ev, aud = L.ma2022_events(df, n_samples, sf_doc)
    if probe:
        if not (aud["counts"].get("left_hand") and aud["counts"].get("right_hand")):
            raise L.AuditError(f"left- and right-hand events not both present ({aud['counts']})")
        if not aud["gaps_ok"]:
            raise L.AuditError(f"trial onsets less than {V47['rules']['min_onset_gap_s']} s apart on the EDF timeline")
    y_ev = (ev[:, 2] == 2).astype(np.int64)
    if mat_path is not None:
        ok, rec = L.mat_crosscheck(edf, ev, y_ev, L.read_mat(mat_path), [gm[c] for c in want])
        aud["mat_crosscheck"] = rec
        if not ok:
            raise L.AuditError(f"MAT cross-check: {rec.get('reason')}")
    raw = L.edf_raw(edf, [gm[c] for c in want], sf_doc, onsets_samples=ev[:, 0])
    X, y, sel, inf = L.raw_to_epochs(raw, ev, {"left_hand": 1, "right_hand": 2}, V47["interval"]["Ma2022"],
                                     [gm[c] for c in want])
    aud.update({"epochs": inf["epochs"], "dropped": inf["dropped"],
                "quant_uV": [float(edf["quant_uV"][i]) for i in idx]})
    res = {"X": X, "y": y, "run": np.ones(len(y), dtype=np.int16), "onset": ev[sel, 0] / sf_doc, "channels": want,
           "erd": None, "erd_trials": 0}
    return res, {"runs": [aud], "events_left_right": int(aud["left_right"])}


# =============================================================================================
# One subject (all its sessions)
# =============================================================================================
def _save_npz(path, **arrays):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, **arrays)
    os.replace(tmp, path)


def process_subject(ds, sub, st, need, listing, channels, probe=False, docs=None):
    """Builds every session of one subject; usable sessions are stored. Raises L.AuditError only at the probe."""
    ss = st.sub(sub)
    from data_io import ensure_microvolt_scale
    for ses in V47["sessions"][ds]:
        item = need[(sub, ses)]
        rec = {"documented": item["documented"]}
        if item["missing"]:
            ss["sessions"][ses] = dict(rec, status="missing", reason="not in the pinned listing: " + "; ".join(item["missing"][:3]))
            continue
        names = list(item["files"])
        if item.get("scans"):
            names.append(item["scans"])
        is_probe = probe and ses == V47["sessions"][ds][0]
        if is_probe and ds == "Ma2022":
            if item["mat"] not in listing:
                raise L.AuditError(f"{item['mat']} (MAT cross-check) is not in the pinned listing")
            names.append(item["mat"])
        notes = []
        local = fetch_files(ds, listing, names, notes)
        rec["sources"] = {n: s for n, (_, s) in local.items()}
        if notes:
            rec["fetch_notes"] = notes
        rec.update(_scans_info(local[item["scans"]][0]) if item.get("scans") else {})
        try:
            if V47["source"][ds] == "ds007221":
                res, aud = read_session_ds007221(ds, item, local, channels, probe=is_probe)
            else:
                res, aud = read_session_ma2022(item, local, channels, probe=is_probe,
                                               mat_path=local[item["mat"]][0] if is_probe else None,
                                               channels_tsv=(docs or {}).get("channels_tsv") if is_probe else None)
        except L.AuditError as ex:
            if is_probe:
                delete_raw([p for p, _ in local.values()])
                raise
            ss["sessions"][ses] = dict(rec, status="not usable", reason=str(ex))
            delete_raw([p for p, _ in local.values()])
            continue
        rec["audit"] = aud
        y = res["y"]
        n = int(len(y))
        rec.update({"trials": n, "class_counts": [int(np.sum(y == 0)), int(np.sum(y == 1))],
                    "count_ok": count_ok(n, item["documented"])})
        if channels is None:
            channels = list(res["channels"])
        reasons = []
        if n < int(V47["rules"]["min_trials"]) or min(rec["class_counts"]) < 1:
            reasons.append(f"{n} left/right trials (< {V47['rules']['min_trials']}) or one class")
        pc_ok, pc = protocol_c_check(y) if n else (False, {"reason": "no trials"})
        rec["protocol_c"] = pc
        if not pc_ok and not reasons:
            reasons.append(f"protocol C minimum: {pc['reason']}")
        if is_probe:
            Xm = ensure_microvolt_scale(res["X"]) if res["X"] is not None else None
            rec["median_sd_uV"] = float(np.median(np.std(Xm, axis=-1))) if Xm is not None and len(Xm) else None
        if reasons:
            ss["sessions"][ses] = dict(rec, status="not usable", reason="; ".join(reasons))
        else:
            X = ensure_microvolt_scale(res["X"]).astype(np.float32)
            path = subject_file(ds, sub, ses)
            _save_npz(path, X=X, y=y.astype(np.int64), run=res["run"], onset=np.asarray(res["onset"], float),
                      ch_names=np.array(channels))
            rec.update({"status": "usable", "reason": "", "file": _rel(path), "sha256": L.sha256_file(path),
                        "samples": int(X.shape[2]), "runs_z": float(runs_z(y)) if np.isfinite(runs_z(y)) else None})
            if res.get("erd") is not None:
                _save_npz(st.erd_path(sub, ses), p=res["erd"], n=np.array(res["erd_trials"]))
            ss["sessions"][ses] = rec
        delete_raw([p for p, _ in local.values()])
        gc.collect()
    usable = [s for s, v in ss["sessions"].items() if v.get("status") == "usable"]
    ss.update({"status": "ok", "usable_sessions": usable,
               "reason": "" if usable else "no usable session: " + "; ".join(
                   f"{s} {v.get('reason', '')}" for s, v in sorted(ss["sessions"].items()))})
    return channels


# =============================================================================================
# Probe (plan 3.4 item 3)
# =============================================================================================
def probe(ds, man, st, need, listing, docs):
    e = man["datasets"][ds]
    if st.state.get("probe_done"):
        return "ok"
    first_ses = V47["sessions"][ds][0]
    cands = [s for s in V47["subjects"][ds] if not need[(s, first_ses)]["missing"]]
    if not cands:
        e.update({"status": "excluded", "stage": "probe", "reason": "no subject has a first session in the listing"})
        return "excluded"
    sub = cands[0]
    n_att = int(V47["rules"]["attempts_per_run"])
    last = ""
    for attempt in range(1, n_att + 1):
        try:
            check_space(ds)
            _log(f"{ds}: probe (subject {sub}, {first_ses}: channels, sampling rate, event audit"
                 f"{', MAT cross-check' if ds == 'Ma2022' else ''}){'' if attempt == 1 else f' - attempt {attempt}'}")
            channels = process_subject(ds, sub, st, need, listing, None, probe=True, docs=docs)
            ss = st.sub(sub)
            p = ss["sessions"].get(first_ses, {})
            n_grid = len(channels or [])
            core = [c for c in V47["rules"]["core_channels"] if c in (channels or [])]
            e["probe"] = {"subject": int(sub), "session": first_ses, "n_grid_channels": n_grid, "grid_channels": channels,
                          "audit": p.get("audit"), "median_sd_uV": p.get("median_sd_uV"), "trials": p.get("trials")}
            if n_grid < int(V47["rules"]["min_grid_channels"]) or len(core) < len(V47["rules"]["core_channels"]):
                e.update({"status": "excluded", "stage": "probe",
                          "reason": f"{n_grid} of the 21 grid channels (rule: >= {V47['rules']['min_grid_channels']} with "
                                    "C3, Cz, C4)"})
                return "excluded"
            st.state.update({"channels": list(channels), "probe_done": True, "probe_subject": int(sub)})
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            st.save()
            _log(f"{ds}: probe ok - {n_grid} grid channels; subject {sub} {first_ses}: {p.get('trials')} left/right trials")
            return "ok"
        except L.AuditError as ex:
            st.state.get("subjects", {}).pop(str(sub), None)
            st.save()
            e.update({"status": "excluded", "stage": "probe", "reason": f"probe audit (subject {sub}, {first_ses}): {ex}"})
            return "excluded"
        except (DiskSpaceLow, Stop):
            st.save()
            raise
        except Exception as ex:
            last = _err_text(ex)
            logger.warning(traceback.format_exc())
            _log(f"{ds}: probe attempt {attempt} FAILED - {last[:900]}")
            st.state.get("subjects", {}).pop(str(sub), None)
            st.save()
            if attempt < n_att:
                time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
    st.state["probe_failed_runs"] = int(st.state.get("probe_failed_runs", 0)) + 1
    st.state["probe_last_error"] = last[:1000]
    st.save()
    if st.state["probe_failed_runs"] >= int(V47["rules"]["failed_runs_to_exclude"]):
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"build failed: the probe subject could not be loaded in {st.state['probe_failed_runs']} runs "
                            f"({n_att} attempts each); last error: {last[:300]}"})
        return "excluded"
    e.update({"status": "error", "stage": "probe", "error": last[:1000]})
    _log(f"{ds}: probe failed in this run; it is tried again in the next run (after a second failing run the dataset is "
         "excluded as 'build failed', plan 3.4)")
    return "error"


# =============================================================================================
# One dataset
# =============================================================================================
def _documentation(ds, man):
    """(listing, needed files, docs) of the dataset."""
    if V47["source"][ds] == "ds007221":
        listing = get_listing(man, "ds007221")
        docs = {}
        for f in V47["ds007221"]["top_files"]:
            if f in listing:
                docs[f] = doc_file("ds007221", listing, f)
        if "recordings.tsv" not in docs:
            raise Stop("recordings.tsv is not in the pinned ds007221 listing")
        rec = L.read_tsv(docs["recordings.tsv"])
        need = needed_ds007221(ds, rec, listing)
        man.setdefault("documentation", {})["ds007221"] = {k: L.sha256_file(v) for k, v in docs.items()}
        return listing, need, docs
    listing = get_listing(man, "figshare")
    docs = {"channels_tsv": doc_file("figshare", listing, V47["figshare"]["channels_file"])}
    man.setdefault("documentation", {})["figshare"] = {V47["figshare"]["channels_file"]: L.sha256_file(docs["channels_tsv"])}
    return listing, needed_ma2022(listing), docs


def build_dataset(ds, man):
    e = man["datasets"][ds]
    st = State(ds)
    listing, need, docs = _documentation(ds, man)
    # rule 2: release check
    keys = sorted(need)
    missing = {f"{_sub_label(ds, s)} {ses}": v["missing"][:3] for (s, ses), v in need.items() if v["missing"]}
    frac = len(missing) / max(1, len(keys))
    e["release_check"] = {"subject_sessions": len(keys), "missing": len(missing), "missing_items": missing,
                          "missing_fraction": frac}
    if frac > float(V47["rules"]["max_missing_fraction"]):
        raise Stop(f"{ds}: release check - {len(missing)} of {len(keys)} subject-sessions have a file missing from the "
                   f"pinned listing ({frac:.0%} > 10%)")
    res = probe(ds, man, st, need, listing, docs)
    if res != "ok":
        if res == "excluded":
            st.cleanup()
            _log(f"{ds}: excluded - {e.get('reason')}")
        return e
    channels = st.state["channels"]
    subs = list(V47["subjects"][ds])
    n_max = RUNTIME.get("max_subjects_per_dataset")
    if n_max:
        subs = subs[:int(n_max)]
    pending = [s for s in subs if st.sub(s)["status"] not in ("ok", "failed")]
    _log(f"{ds}: building {len(pending)} of {len(subs)} subjects (raw files in {raw_dir()}, deleted after each subject)")
    t0, done = time.perf_counter(), 0
    for sub in pending:
        ss = st.sub(sub)
        check_space(ds)
        ok_read = False
        for attempt in range(2):
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            try:
                process_subject(ds, sub, st, need, listing, channels)
                ok_read = True
                break
            except (DiskSpaceLow, Stop):
                ss["attempts"] = max(0, int(ss.get("attempts", 1)) - 1)
                st.save()
                raise
            except Exception as ex:
                err = _err_text(ex)
                logger.warning(traceback.format_exc())
                _log(f"{ds} subject {sub}: attempt {attempt + 1} FAILED - {err[:400]}")
                ss["error"] = err[:500]
                ss["sessions"] = {}
                if attempt == 0:
                    time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
        if not ok_read and int(ss.get("attempts", 0)) >= int(V47["rules"]["max_subject_attempts"]):
            ss.update({"status": "failed", "reason": f"build failed after {ss['attempts']} attempts: {ss.get('error', '')[:200]}"})
        st.save()
        done += 1
        if done % 5 == 0 or sub == pending[-1]:
            _log(f"{ds}: {done}/{len(pending)} subjects ({(time.perf_counter() - t0) / 60:.1f} min)")
    assemble(ds, man, st, subs, need)
    st.cleanup()
    return e


def assemble(ds, man, st, subs, need):
    """Count rule, subject and dataset rules, O2, the timing-check file (plan 3.4 items 4-5, 3.5)."""
    e = man["datasets"][ds]
    rules = V47["rules"]
    states = {s: st.sub(s) for s in subs}
    pend = [s for s, v in states.items() if v["status"] not in ("ok", "failed")]
    if pend:
        raise Pending(f"{ds}: subjects {pend} are not built yet")
    failed = {s: v for s, v in states.items() if v["status"] == "failed"}
    if failed:
        raise Stop(f"{ds}: subjects {sorted(failed)} could not be built ({next(iter(failed.values())).get('reason', '')}); "
                   "not excluded silently (plan 3.4) - run again, or send results/logs/v47_build.log")
    sessions = [(s, ses, v) for s, st_ in states.items() for ses, v in st_["sessions"].items()]
    built = [(s, ses, v) for s, ses, v in sessions if v.get("status") in ("usable", "not usable") and "trials" in v]
    dev = [(s, ses) for s, ses, v in built if v.get("count_ok") is False]
    e["count_rule"] = {"subject_sessions_counted": len(built), "outside": len(dev),
                       "outside_items": [f"{_sub_label(ds, s)} {ses}" for s, ses in dev]}
    if built and len(dev) > float(rules["max_count_deviations"]) * len(built):
        raise Stop(f"{ds}: trial-count rule - {len(dev)} of {len(built)} subject-sessions are more than 10% from the "
                   "documentation (plan 3.4 item 4)")
    subjects = {}
    for s in subs:
        v = states[s]
        subjects[str(s)] = {"status": "included" if v.get("usable_sessions") else "excluded",
                            "reason": v.get("reason", ""), "sessions": v["sessions"]}
    use = [s for s in subs if states[s].get("usable_sessions")]
    base = {"channels": list(st.state.get("channels") or []), "n_grid_channels": len(st.state.get("channels") or []),
            "subjects": subjects, "n_subjects_documented": len(subs), "n_subjects_included": len(use)}
    if len(use) < int(rules["min_subjects"]):
        e.update({**base, "status": "excluded", "stage": "assemble",
                  "reason": f"{len(use)} subjects with a usable session (< {rules['min_subjects']}; dataset rule)"})
        return e
    zs = {}
    per_ses = {}
    for s in use:
        for ses, v in states[s]["sessions"].items():
            if v.get("status") == "usable":
                zs[f"{s}_{ses}"] = v.get("runs_z")
                per_ses.setdefault(ses, []).append(int(s))
    zv = np.array([v for v in zs.values() if v is not None and np.isfinite(v)], dtype=float)
    med = float(np.median(zv)) if len(zv) else float("nan")
    o2 = bool(np.isfinite(med) and med >= float(V47["order_o2_min_median_z"]))
    ses_info = {ses: {"subjects": sorted(v), "n_subjects": len(v),
                      "n_trials": int(sum(states[s]["sessions"][ses]["trials"] for s in v))} for ses, v in sorted(per_ses.items())}
    erd = {}
    if V47["source"][ds] == "ds007221":
        P, keys = [], []
        for s in use:
            for ses in V47["sessions"][ds]:
                p = st.erd_path(s, ses)
                if os.path.exists(p):
                    with np.load(p) as z:
                        P.append(erd_db(np.asarray(z["p"])))
                    keys.append(f"{s}_{ses}")
        if P:
            path = erd_file(ds)
            _save_npz(path, erd_db=np.stack(P), keys=np.array(keys), times=L.erd_times(), bands=np.array(["mu", "beta"]),
                      channels=np.array(V47["erd"]["channels"]))
            erd = {"erd_file": _rel(path), "erd_sha256": L.sha256_file(path), "erd_subject_sessions": len(keys)}
    e.update({**base, **erd, "status": "included", "stage": "assembled", "reason": "meets all rules", "error": "",
              "sessions": ses_info, "subjects_included": [int(s) for s in use],
              "order": {"O1": bool(V47["order_o1"].get(ds)), "O2_median_z": med, "O2_pass": o2,
                        "O2_min_z": float(np.min(zv)) if len(zv) else None, "runs_z": zs},
              "built": _now()})
    ses_txt = ", ".join(f"{k} {v['n_subjects']}" for k, v in ses_info.items())
    _log(f"{ds}: included - {len(use)} of {len(subs)} subjects; sessions {ses_txt}; "
         f"O2 median z {med:+.2f} ({'passes' if o2 else 'FAILS'})")
    return e


# =============================================================================================
# Main entry (--v47-build)
# =============================================================================================
def _env_fingerprint(env):
    import poolc
    return poolc.env_fingerprint(env)


def prepare_v47(datasets=None):
    """Returns (manifest, exit code): 0 complete, 1 something left to do (run again), 2 stopped by a rule."""
    import poolc
    datasets = list(datasets or V47["datasets"])
    smoke = bool(RUNTIME.get("smoke"))
    env = poolc.environment()
    ok_env, env_rows = poolc.environment_check(env)
    _log("=" * 90)
    _log(f"ProjectEEG v4.7 build (code release {CODE_RELEASE}) - plan {plan_hash()}, settings {settings_hash()}")
    for what, req, found, ok in env_rows:
        _log(f"  {what:<12} required {req} | found {found} | {'ok' if ok else 'DIFFERENT'}")
    if not ok_env and not smoke:
        _log("STOP: the data environment does not match the plan (section 3.1). Install it with:")
        _log("  " + poolc.install_hint())
        return None, 2
    from v47_settings import frozen_check
    fz_ok, fz_rows = frozen_check()
    if not fz_ok and not smoke:
        for n_, a, b in fz_rows:
            if a != b:
                _log(f"  {n_}: frozen {a}, found {b}")
        _log("STOP: a frozen file, plan or settings differ from the frozen version; restore them from the release zip.")
        return None, 2
    man = load_manifest() or init_manifest()
    if (man.get("plan_hash"), man.get("settings_hash")) != (plan_hash(), settings_hash()) and not smoke:
        _log(f"STOP: data/v47_manifest.json was started with plan {man.get('plan_hash')} / settings {man.get('settings_hash')}; "
             "it cannot be continued with this code.")
        return man, 2
    lock = os.path.join(PATHS["logs"], "v47_lock.json")
    if man.get("complete") and os.path.exists(lock):
        _log("the manifest is complete and the evaluation has started: no change is made to it")
        return man, 0
    man["environment"] = env
    man["moabb_commit"] = (env.get("moabb") or {}).get("commit")
    man["download_tool"] = {"name": "urllib (Python standard library)", "python": env.get("python")}
    man["code_release"] = CODE_RELEASE
    man["raw_dir"] = "configured" if RUNTIME.get("v47_raw_dir") else "default"
    man.pop("stopped", None)
    # rule 1: loader equivalence, before any v4.7 file is downloaded
    eq = man.get("equivalence") or {}
    fp = _env_fingerprint(env)
    if eq.get("status") == "failed":
        _log(f"STOP: the loader equivalence check failed earlier ({eq.get('reason')}); nothing of v4.7 is downloaded. A stop is "
             "resolved only by a declared deviation (plan 3.4 item 6). Send results/logs/v47_build.log.")
        write_manifest(man)
        return man, 2
    if eq.get("status") != "passed" or eq.get("fingerprint") != fp:
        _log(f"loader equivalence check (plan 3.4 rule 1): {V47['equivalence']['dataset']} subject "
             f"{V47['equivalence']['subject']} through loaders47.raw_to_epochs"
             + ("" if eq.get("status") != "passed" else " - repeated: the environment differs from the passed check"))
        try:
            rec = equivalence_check()
        except Exception as ex:
            err = _err_text(ex)
            logger.warning(traceback.format_exc())
            _log(f"the equivalence check could not run - {err[:600]}; run the same command again")
            man["equivalence"] = {"status": "error", "error": err[:600], "checked": _now()}
            write_manifest(man)
            return man, 1
        rec.update({"fingerprint": fp, "checked": _now()})
        man["equivalence"] = rec
        if rec["status"] != "passed":
            _log(f"STOP (plan 3.4 rule 1): the v4.7 raw-to-epochs function does not reproduce the checkpoint: {rec['reason']}")
            write_manifest(man)
            return man, 2
        _log(f"loader equivalence passed: max abs difference {rec['max_abs_diff_sd']:.2e} SD (<= "
             f"{V47['equivalence']['max_abs_diff_sd']}); MOABB's own paradigm: {rec.get('diag_vs_moabb_paradigm_sd')}")
        write_manifest(man)
    code = 0
    for name in datasets:
        e = man["datasets"].setdefault(name, {"dataset": name, "status": "pending"})
        if e.get("status") == "stopped":
            _log(f"{name}: stopped by a rule of the plan in an earlier run ({str(e.get('reason', ''))[:300]}); it is not built "
                 "again - a stop is resolved only by a declared deviation (plan 3.4 item 6). Send results/logs/v47_build.log.")
            code = 2
            continue
        if e.get("status") in FINAL:
            if e.get("status") == "included" and not files_ok(name, e):
                _log(f"{name}: a stored file is missing or differs from the manifest - built again")
            else:
                continue
        e.update({"status": "pending", "updated": _now()})
        e.pop("reason", None)
        try:
            build_dataset(name, man)
        except Pending as ex:
            e.update({"status": "pending", "note": str(ex)})
            _log(f"{ex}; run the same command again (a subject is given up after {V47['rules']['max_subject_attempts']} attempts)")
            code = max(code, 1)
        except DiskSpaceLow as ex:
            e.update({"status": "pending", "note": str(ex)})
            man["stopped"] = f"not enough free disk space - {ex}"
            _log(f"STOPPED: {man['stopped']}. Free disk space and run the same command again; finished subjects are kept.")
            write_manifest(man)
            return man, max(code, 1)
        except Stop as ex:
            e.update({"status": "stopped", "reason": str(ex)})
            _log(f"STOP for {name} (rule of the plan): {ex}")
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
def session_files(ds, ses, e=None):
    """[(subject, path, sha256)] of the usable subject-sessions of one session, ascending subject number."""
    e = e if e is not None else ((load_manifest() or {}).get("datasets", {}).get(ds) or {})
    out = []
    for s, v in sorted((e.get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
        r = (v.get("sessions") or {}).get(ses) or {}
        if r.get("status") == "usable":
            out.append((int(s), os.path.join(_root(), *str(r["file"]).split("/")), r.get("sha256")))
    return out


def files_ok(ds, e):
    for ses in V47["sessions"].get(ds, []):
        for _, p, sha in session_files(ds, ses, e):
            if not os.path.exists(p) or L.sha256_file(p) != sha:
                return False
    if e.get("erd_file"):
        p = os.path.join(_root(), *e["erd_file"].split("/"))
        if not os.path.exists(p) or L.sha256_file(p) != e.get("erd_sha256"):
            return False
    return True


def sessions_of(ds, man=None):
    e = ((man or load_manifest() or {}).get("datasets", {}) or {}).get(ds) or {}
    return [s for s in (V47["sessions"].get(ds) or sorted(e.get("sessions", {}))) if s in (e.get("sessions") or {})]


def session_digest(ds, ses, man=None):
    e = ((man or load_manifest() or {}).get("datasets", {}) or {}).get(ds) or {}
    files = [(s, sha) for s, _, sha in session_files(ds, ses, e)]
    return hashlib.sha256(json.dumps(files).encode()).hexdigest()[:8]


def load_session(ds, ses):
    """(X, y, int groups, ch_names) of one session: the usable subject-sessions in ascending subject number; fails closed
    if the manifest or a file does not match."""
    man = load_manifest()
    e = (man or {}).get("datasets", {}).get(ds)
    if not e or e.get("status") != "included":
        raise RuntimeError(f"{ds}: not included in {manifest_path()}")
    files = session_files(ds, ses, e)
    if not files:
        raise RuntimeError(f"{ds} {ses}: no usable subject-session in the manifest")
    Xs, ys, gs, ch = [], [], [], None
    for s, p, sha in files:
        if not os.path.exists(p) or L.sha256_file(p) != sha:
            raise RuntimeError(f"{ds} {ses} subject {s}: the file is missing or differs from the manifest")
        with np.load(p, allow_pickle=True) as z:
            Xs.append(np.asarray(z["X"], dtype=np.float32))
            ys.append(np.asarray(z["y"], dtype=np.int64))
            c = [str(x) for x in z["ch_names"].tolist()]
        if ch is None:
            ch = c
        elif c != ch:
            raise RuntimeError(f"{ds} {ses} subject {s}: channels differ from the session's first subject")
        gs.append(np.full(len(ys[-1]), s, dtype=np.int64))
    t = min(x.shape[2] for x in Xs)
    return np.concatenate([x[:, :, :t] for x in Xs]), np.concatenate(ys), np.concatenate(gs), ch


def check_manifest():
    """(ok, rows, manifest): complete, built for this plan and settings, its own hash, the equivalence check, every file's
    SHA-256."""
    man = load_manifest()
    rows = []
    if man is None:
        return False, [{"Dataset": "-", "Status": f"{manifest_path()} is missing: run  python code/main.py --v47-build  first"}], None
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
    if not man.get("smoke") and (man.get("equivalence") or {}).get("status") != "passed":
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"loader equivalence check: {(man.get('equivalence') or {}).get('status')}"})
    if not man.get("complete"):
        ok = False
        open_ = [n for n, e in (man.get("datasets") or {}).items() if e.get("status") not in FINAL]
        rows.append({"Dataset": "manifest", "Status": f"not complete (stopped, pending or failing: {', '.join(open_) or 'none'})"})
    for ds, e in (man.get("datasets") or {}).items():
        if e.get("status") != "included":
            rows.append({"Dataset": ds, "Status": f"{e.get('status')}: {e.get('reason', '')}"})
            continue
        if not files_ok(ds, dict(e, smoke=man.get("smoke"))):
            ok = False
            rows.append({"Dataset": ds, "Status": "a subject-session file (or the timing-check file) is missing or its SHA-256 "
                                                  "differs from the manifest"})
            continue
        ses = e.get("sessions") or {}
        ses_txt = ", ".join(f"{k} {v.get('n_subjects')}" for k, v in ses.items())
        rows.append({"Dataset": ds, "Status": f"ok ({e.get('n_subjects_included')} subjects; sessions {ses_txt}; O2 "
                                              f"{'passes' if (e.get('order') or {}).get('O2_pass') else 'fails'})"})
    return ok, rows, man


# =============================================================================================
# Smoke test only (analysis environment): stand-in data from the imported BNCI2014_001 checkpoint
# =============================================================================================
def smoke_data(datasets=None):
    """Stand-in v4.7 data for the smoke test: every dataset x session is the (8-subject) BNCI2014_001 checkpoint with the
    trials of each subject permuted (fixed seed per dataset and session), scaled and with a little noise. It exercises the
    code paths and measures the time per unit; the numbers mean nothing. Written inside results_smoke/."""
    from data_io import load_dataset
    name = V47["equivalence"]["dataset"]
    X, y, g, ch, info = load_dataset(name)
    X, y, g = np.asarray(X), np.asarray(y), np.asarray(g)
    man = init_manifest()
    man.update({"smoke": True, "note": "STAND-IN data for the smoke test: BNCI2014_001 session 1, permuted and noised",
                "equivalence": {"status": "not run (smoke test)"}})
    sd = float(np.std(X))
    for k, ds in enumerate(datasets or V47["datasets"]):
        subs_ckpt = sorted(int(s) for s in np.unique(g))
        ids = V47["subjects"][ds][:len(subs_ckpt)]
        subjects, ses_info = {}, {}
        for j, ses in enumerate(V47["sessions"][ds]):
            rng = np.random.RandomState(4700 + 10 * k + j)
            for s_ck, s in zip(subs_ckpt, ids):
                m = np.flatnonzero(g == s_ck)
                m = m[rng.permutation(len(m))]
                Xs = (1.0 + 0.05 * j) * X[m] + 0.05 * sd * rng.standard_normal(X[m].shape).astype(np.float32)
                ys = y[m]
                path = subject_file(ds, s, ses)
                _save_npz(path, X=Xs.astype(np.float32), y=ys.astype(np.int64), run=np.ones(len(m), np.int16),
                          onset=np.arange(len(m), dtype=float) * 8.0, ch_names=np.array(ch))
                z = runs_z(ys)
                subjects.setdefault(str(s), {"status": "included", "reason": "", "sessions": {}})["sessions"][ses] = {
                    "status": "usable", "file": _rel(path), "sha256": L.sha256_file(path), "trials": int(len(m)),
                    "class_counts": [int(np.sum(ys == 0)), int(np.sum(ys == 1))], "runs_z": float(z) if np.isfinite(z) else None,
                    "protocol_c": protocol_c_check(ys)[1]}
            ses_info[ses] = {"subjects": list(ids), "n_subjects": len(ids), "n_trials": int(np.sum(np.isin(g, subs_ckpt)))}
        man["datasets"][ds] = {"dataset": ds, "status": "included", "channels": list(ch), "n_grid_channels": len(ch),
                               "subjects": subjects, "subjects_included": list(ids), "n_subjects_included": len(ids),
                               "n_subjects_documented": len(V47["subjects"][ds]), "sessions": ses_info,
                               "order": {"O1": True, "O2_pass": True, "O2_median_z": 0.0, "runs_z": {}},
                               "note": "STAND-IN for the smoke test", "smoke": True}
    write_manifest(man)
    return man
