"""
ProjectEEG v4.2 (code release 4.2.2) - held-out datasets: eligibility, download and build, manifest.

v4.2.2 (after the second run stopped with 12 GB free and Weibo2014's repository answered 403; still no evaluation, the
rules are unchanged; details in heldout_disk.py and docs/CHANGELOG.md):
  * The preparation starts with a disk inventory and deletes the raw data of candidates that are already final.
  * Candidates are prepared one after the other (probe, build, delete its raw data), those whose raw data are already
    on disk first. A candidate that does not fit on the disk now is postponed until the others have freed space.
  * Files already on disk are used: the local NEMAR store through MOABB's own store lookup, Yang2025's archive in
    place (one subject at a time). Extractions left by an interrupted run are removed and redone from the archive.
  * If the original repository refuses a download (HTTP 401/403/404/429), the subject comes from MOABB's NEMAR mirror.
  * Raw files are deleted per subject also for per-subject ZIP datasets and for the hard-linked copies in the store.
  * Probe failures count towards the two-run rule only within one code release.

v4.2.1 (after the first v4.2 run stopped with a full disk; no evaluation had started, the rules are unchanged):
  * MOABB 1.7.2 is used with its 'upstream' download provider (environment variable MOABB_DOWNLOAD_PROVIDER, set
    only inside this process): every dataset is downloaded from its original repository, subject by subject. With
    the default provider MOABB first mirrored large parts of each dataset from the NEMAR store (thousands of files
    for one probe subject), which used up the 317 GB that were free. The provider is recorded in the manifest.
  * On Windows, MOABB's downloaders rename files with os.rename / Path.rename, which fails when the target exists
    (after an interrupted or repeated download); during the build such a rename of a file replaces the target, as it
    does on Linux and macOS.
  * Every new folder a candidate creates in the MNE data folder is recorded and deleted when the candidate is final
    (included or excluded), unless --keep-raw. Before each download the free disk space is checked; if it is too
    low the preparation stops cleanly (nothing is counted as a failure).
  * The probe reads the first subject only, retries once after deleting the candidate's partial downloads, and logs
    the reason of a failure. A candidate whose first subject cannot be loaded in two runs (four attempts) is
    excluded as 'build failed' - the subject rule of CONFIRMATORY_PLAN section 3 step 4 applied to the probe subject.
    This is a declared deviation (docs/CHANGELOG.md, v4.2.1): the plan probes 'the first subject that loads', but
    in the first run Weibo2014, Yang2025 and Zhou2020 failed on each of their first three subjects (which points to
    the loader rather than to one subject), and for Yang2025 every further subject meant another download of its
    65.6 GB archive.

The rules are fixed in docs/ANALYSIS_PLAN.md section 6 and operationalised in docs/CONFIRMATORY_PLAN.md section 3.
Nothing here looks at a classification result: the decisions use MOABB metadata, channel names and trial counts only.

Steps for every candidate (in the order of config.HELDOUT_CANDIDATES):
  1. metadata  available in the installed MOABB, left- and right-hand classes, at least min_subjects subjects,
               never used by this project (no download)
  2. declared  practical exclusions given with --skip-heldout (recorded with their reason, before any evaluation)
  3. probe     the first subject is downloaded: its EEG channel names give the number of grid channels (>= 12
               needed); if it has fewer than min_trials left/right trials in its first session, the candidate stops
               here (the trial count of these protocols is fixed by design; saves downloading the rest)
  4. build     every subject: same preprocessing as the development datasets (data_io._moabb_subject_arrays), first
               session only; the epochs are saved per subject, then the subject's downloaded files are deleted
               (unless --keep-raw), so the disk never holds more than a few subjects of raw data
  5. assemble  subjects with >= min_trials trials are included; the dataset is included if >= min_subjects remain;
               its checkpoint file is written to data/checkpoints/ (same format and name scheme as the development
               checkpoints) and its SHA-256 goes into the manifest

The manifest (data/heldout_manifest.json) lists every candidate with its status, reason and numbers. The
confirmatory evaluation (Stage G) runs only when the manifest is complete, and records the manifest hash.
Every step is resumable: re-running the same command continues where it stopped.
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

from config import CONFIG, PATHS, RUNTIME, SENSORIMOTOR_21_CHANNELS, HELDOUT_CANDIDATES, CODE_RELEASE, logger
import heldout_disk as HD

# Approximate download per subject (GB) for the time estimate and the disk check (from the dataset repositories).
APPROX_GB_PER_SUBJECT = {"Stieger2021": 0.62, "Schirrmeister2017": 1.1, "Brandl2020": 0.67, "Weibo2014": 0.35,
                         "GrosseWentrup2009": 0.9, "Chang2025": 0.5, "Forenzo2023": 3.0, "Zhou2020": 1.2}
# Datasets that come as one archive for all subjects (GB): the archive and its extracted files are on disk together.
ARCHIVE_GB = {"Yang2025": 66.0}
DISK_FACTOR = 2.5      # download + extracted files
DISK_MARGIN_GB = 3.0   # staging files, checkpoint, temporary files
MIN_FREE_GB = 6.0      # never start a download with less free space
RAW_FIRST_MIN_GB = 0.5 # candidates with more raw data than this already on disk are prepared first
# How each dataset's raw files are deleted per subject: heldout_disk.RAW_POLICY (4.2.2; replaces PER_SUBJECT_FILES).
MAX_ATTEMPTS = 4   # per subject over all runs (2 per run); then the subject is recorded as 'build failed'
RETRY_SLEEP_S = 20


# =============================================================================================
# Small helpers
# =============================================================================================
def _now():
    return datetime.now().isoformat(timespec="seconds")


def _sha256(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _atomic_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=str)
    os.replace(tmp, path)


def _load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return default


def _log(msg):
    line = f" [held-out] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "heldout_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


def plan_hash():
    from config import PROJECT_ROOT
    p = os.path.join(PROJECT_ROOT, "docs", "CONFIRMATORY_PLAN.md")
    if not os.path.exists(p):
        return "missing"
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]


def manifest_hash(manifest):
    """Hash of what the evaluation depends on: rules, and per candidate its status, reason, included subjects and
    checkpoint SHA-256 (timestamps and timings are left out)."""
    core = {"rules": manifest.get("rules"), "datasets": {}}
    for name, e in sorted(manifest.get("datasets", {}).items()):
        core["datasets"][name] = {k: e.get(k) for k in ("status", "reason", "subjects_included", "checkpoint_sha256")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def load_manifest():
    return _load_json(PATHS["heldout_manifest"], None)


def heldout_checkpoint_dir():
    return PATHS.get("heldout_checkpoints") or PATHS["checkpoints"]


def candidate_list():
    return list(RUNTIME.get("heldout_candidates_override") or HELDOUT_CANDIDATES)


def _norm(name):
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def discover_candidates(base):
    """Other MOABB datasets that meet rule 1 by metadata: MOABB's dataset_search (imagery paradigm, left- and right-hand
    events, >= min_subjects). Development datasets, their subsets (name prefix, e.g. Dreyer2023A) and aliases (same
    MOABB code, e.g. BNCI2014001) are left out, as are aliases of the listed candidates. Returns (names, note)."""
    if not CONFIG["HELDOUT"].get("search_moabb", True) or RUNTIME.get("heldout_candidates_override"):
        return [], ""
    try:
        from moabb.datasets.utils import dataset_search
        found = dataset_search(paradigm="imagery", events=["left_hand", "right_hand"], has_all_events=True,
                               min_subjects=int(CONFIG["HELDOUT"]["min_subjects"]))
    except Exception as e:
        return [], f"MOABB dataset search not available ({type(e).__name__}: {e}); only the listed candidates are used"
    from data_io import _instantiate_moabb_dataset
    dev_names = [_norm(n) for n in CONFIG["ACTIVE_DATASETS"]]
    known_codes = []
    for n in list(CONFIG["ACTIVE_DATASETS"]) + list(base):
        try:
            known_codes.append(_norm(_instantiate_moabb_dataset(CONFIG["DATASETS"].get(n, {}).get("moabb_class", n)).code))
        except Exception:
            pass
    base_norm = {_norm(b) for b in base}
    extra = []
    for ds in found:
        cls = type(ds).__name__
        n, c = _norm(cls), _norm(getattr(ds, "code", ""))
        if n in base_norm or cls in extra or "fake" in n:
            continue
        if any(n.startswith(d) for d in dev_names) or (c and any(c == k or c.startswith(k) for k in known_codes)):
            continue
        extra.append(cls)
    return extra, (f"MOABB dataset search found {len(extra)} further candidate(s): {', '.join(extra)}" if extra else
                   "MOABB dataset search found no further candidate")


def ds_cfg_for(name):
    return CONFIG["DATASETS"].get(name, {"moabb_class": name, "active_tmin": 0.5, "active_tmax": 4.0, "max_sessions": 1})


def _instantiate(name):
    """MOABB dataset object for a candidate (data_io._instantiate_moabb_dataset: keyword filtering, accept=True)."""
    from data_io import _instantiate_moabb_dataset
    cfg = ds_cfg_for(name)
    return _instantiate_moabb_dataset(cfg.get("moabb_class", name), init_kwargs=cfg.get("init_kwargs"))


def _grid_channels(available_ch_names):
    from data_io import normalize_channel_name
    have = {normalize_channel_name(c).upper() for c in available_ch_names}
    return [c for c in SENSORIMOTOR_21_CHANNELS if c.upper() in have]


def _mne_data_roots():
    """MNE data folders, the main one first (MNE_DATA, else ~/mne_data), then per-dataset folders from MNE's config."""
    roots = []
    try:
        import mne
        cfg = mne.get_config() or {}
    except Exception:
        cfg = {}
    if os.environ.get("MNE_DATA"):
        roots.append(os.environ["MNE_DATA"])
    if cfg.get("MNE_DATA"):
        roots.append(cfg["MNE_DATA"])
    roots.append(os.path.join(os.path.expanduser("~"), "mne_data"))
    roots += [v for k, v in sorted(cfg.items()) if v and k.startswith("MNE_DATASETS_") and k.endswith("_PATH")]
    out = []
    for r in roots:
        ra = os.path.abspath(str(r))
        if ra and len(ra) > 3 and ra not in out:
            out.append(ra)
    return out


def _subject_raw_files(dataset_obj, sub):
    """Local files of one subject, from the dataset's own data_path(); only files inside the MNE data folders."""
    try:
        paths = dataset_obj.data_path(sub)
    except Exception:
        return []
    flat = []

    def _walk(p):
        if isinstance(p, (list, tuple)):
            for q in p:
                _walk(q)
        elif isinstance(p, dict):
            for q in p.values():
                _walk(q)
        elif p is not None:
            flat.append(str(p))
    _walk(paths)
    roots = _mne_data_roots()
    out = []
    for f in flat:
        fa = os.path.abspath(f)
        if os.path.isfile(fa) and any(fa.startswith(r + os.sep) for r in roots):
            out.append(fa)
            if fa.endswith(".set"):        # EEGLAB data file next to the header
                fdt = fa[:-4] + ".fdt"
                if os.path.isfile(fdt):
                    out.append(fdt)
    return sorted(set(out))


def _delete_files(files):
    freed = 0
    for f in files:
        try:
            sz = os.path.getsize(f)
            os.remove(f)
            freed += sz
        except Exception:
            pass
    return freed


class DiskSpaceLow(RuntimeError):
    pass


def _download_root():
    roots = [r for r in _mne_data_roots() if os.path.isdir(r)]
    return roots[0] if roots else os.path.expanduser("~")


def _free_gb():
    try:
        return shutil.disk_usage(_download_root()).free / 1e9
    except Exception:
        return float("inf")


def _need_gb(name, yang=None):
    if name in ARCHIVE_GB:
        if yang is not None and yang.locate() is not None:
            return MIN_FREE_GB + 2.0                      # one extracted subject plus staging
        return 1.02 * ARCHIVE_GB[name] + DISK_MARGIN_GB
    return max(MIN_FREE_GB, DISK_FACTOR * APPROX_GB_PER_SUBJECT.get(name, 1.5) + DISK_MARGIN_GB)


def _check_space(name, st, yang=None):
    need = _need_gb(name, yang)
    free = _free_gb()
    if free < need:
        raise DiskSpaceLow(f"{name}: {free:.1f} GB free in {_download_root()}, about {need:.0f} GB needed for the next step")


def _root_entries():
    """Top-level entries of every MNE data folder (and of its NEMAR store folder), as absolute paths."""
    out = set()
    for r in _mne_data_roots():
        if not os.path.isdir(r):
            continue
        try:
            for name in os.listdir(r):
                out.add(os.path.join(r, name))
            nemar = os.path.join(r, "NEMAR")
            if os.path.isdir(nemar):
                out.update(os.path.join(nemar, n) for n in os.listdir(nemar))
        except Exception:
            pass
    return out


def _track_new(st, before):
    """Records the MNE-data entries created since `before` as belonging to this candidate (persisted in its state)."""
    new = sorted(_root_entries() - before)
    if new:
        st["created_paths"] = sorted(set(st.get("created_paths", [])) | set(new))
    return new


def _delete_created(st):
    """Deletes the download folders and files this candidate created (unless --keep-raw). Returns GB freed."""
    if RUNTIME.get("keep_raw"):
        return 0.0
    freed = 0
    roots = _mne_data_roots()
    for p in st.get("created_paths", []):
        pa = os.path.abspath(p)
        if not any(pa.startswith(r + os.sep) for r in roots) or pa in roots:
            continue
        try:
            if os.path.isdir(pa):
                for d, _, files in os.walk(pa):
                    for f in files:
                        try:
                            freed += os.path.getsize(os.path.join(d, f))
                        except Exception:
                            pass
                shutil.rmtree(pa, ignore_errors=True)
            elif os.path.isfile(pa):
                freed += os.path.getsize(pa)
                os.remove(pa)
        except Exception:
            pass
    st["created_paths"] = [p for p in st.get("created_paths", []) if os.path.exists(p)]
    return freed / 1e9


class _DownloadEnvironment:
    """Inside the held-out build: MOABB downloads from the original repositories (provider 'upstream'), and on Windows
    a rename of a file onto an existing file replaces it. Both are undone on exit."""

    def __init__(self, force_rename_fix=False):
        self.force = force_rename_fix

    def __enter__(self):
        self.prev_provider = os.environ.get("MOABB_DOWNLOAD_PROVIDER")
        os.environ["MOABB_DOWNLOAD_PROVIDER"] = "upstream"
        self.orig_rename = os.rename
        if os.name == "nt" or self.force:
            orig = self.orig_rename

            def _rename(src, dst, *a, **k):
                try:
                    return orig(src, dst, *a, **k)
                except FileExistsError:
                    if os.path.isfile(src) and os.path.isfile(dst):
                        return os.replace(src, dst)
                    raise
            os.rename = _rename
        return self

    def __exit__(self, *exc):
        os.rename = self.orig_rename
        if self.prev_provider is None:
            os.environ.pop("MOABB_DOWNLOAD_PROVIDER", None)
        else:
            os.environ["MOABB_DOWNLOAD_PROVIDER"] = self.prev_provider
        return False


def _retryable(err):
    t = str(err).lower()
    return any(k in t for k in ("timeout", "timed out", "connection", "http", "ssl", "network", "temporarily", "reset",
                                 "remote", "download", "memoryerror", "unable to allocate", "not enough memory",
                                 "checksum", "incomplete", "eof", "urlopen", "max retries"))


def _dependency_hint(err):
    t = str(err)
    for mod, pkg in (("h5py", "h5py"), ("mat73", "mat73"), ("pymatreader", "pymatreader"), ("edfio", "edfio"),
                     ("pooch", "pooch"), ("tqdm", "tqdm"), ("eeglabio", "eeglabio")):
        if f"No module named '{mod}'" in t or f'No module named "{mod}"' in t:
            return f" -> install the missing package:  pip install {pkg}"
    return ""


# =============================================================================================
# Per-candidate state (staging folder, resumable)
# =============================================================================================
class Candidate:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(PATHS["heldout_staging"], name)
        self.status_path = os.path.join(self.dir, "status.json")
        self.state = _load_json(self.status_path, {"dataset": name, "subjects": {}, "created": _now()})

    def save(self):
        self.state["updated"] = _now()
        _atomic_json(self.status_path, self.state)

    def subject_file(self, sub):
        return os.path.join(self.dir, f"S{int(sub):04d}.npz")

    def sub_state(self, sub):
        return self.state["subjects"].setdefault(str(sub), {"status": "pending", "attempts": 0})

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def _process_subject(cand, dataset_obj, paradigm, sub, ds_cfg):
    """Builds one subject into the staging folder. Returns 'ok', 'excluded' or raises."""
    from data_io import _moabb_subject_arrays
    st = cand.state
    target_sfreq = float(CONFIG["DATA"]["target_sfreq"])
    res, reason = _moabb_subject_arrays(paradigm, dataset_obj, sub, st.get("ch_perm"), float(ds_cfg.get("active_tmin", 0.5)),
                                        float(ds_cfg.get("active_tmax", 4.0)), int(ds_cfg.get("max_sessions", 1)), target_sfreq)
    ss = cand.sub_state(sub)
    if res is None:
        ss.update({"status": "excluded", "trials": 0, "reason": f"no usable epochs ({reason})"})
        return "excluded"
    n = int(len(res["y"]))
    os.makedirs(cand.dir, exist_ok=True)
    tmp = cand.subject_file(sub)[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, X=res["X"], y=res["y"])
    os.replace(tmp, cand.subject_file(sub))
    ss.update({"status": "ok", "trials": n, "class_counts": [int(np.sum(res["y"] == 0)), int(np.sum(res["y"] == 1))],
               "samples": int(res["X"].shape[2]), "sessions": res.get("sessions", []), "reason": ""})
    return "ok"


def _make_paradigm(matched_raw_ch):
    from moabb.paradigms import LeftRightImagery
    return LeftRightImagery(fmin=1.0, fmax=40.0, tmin=0.0, tmax=None, resample=float(CONFIG["DATA"]["target_sfreq"]),
                            channels=list(matched_raw_ch))


# =============================================================================================
# Main entry
# =============================================================================================
def _metadata_rows(candidates):
    from data_io import heldout_candidates_report
    rows = heldout_candidates_report(candidates, CONFIG["ACTIVE_DATASETS"])
    return {r["Dataset"]: r for r in rows}


def prepare_heldout(skip=None, accept_build_errors=False, extra_entries=None):
    """Runs steps 1-5 for every candidate that is not final yet and writes the manifest. Returns the manifest.
    skip: {dataset: reason} practical exclusions declared before the evaluation.
    extra_entries: smoke test only - development datasets used as stand-ins ({name: entry})."""
    with _DownloadEnvironment():
        return _prepare_heldout(skip, accept_build_errors, extra_entries)


def _prepare_heldout(skip=None, accept_build_errors=False, extra_entries=None):
    skip = dict(skip or {})
    rules = {k: CONFIG["HELDOUT"][k] for k in ("min_trials_per_subject", "min_subjects", "min_grid_channels", "probe_screen")}
    man = load_manifest() or {}
    lock = os.path.join(PATHS["logs"], "confirmatory_lock.json")
    if man.get("complete") and os.path.exists(lock):
        _log("the manifest is complete and the confirmatory evaluation has started: no change is made to it")
        return man
    if man.get("rules") and man.get("rules") != rules:
        _log("the eligibility rules differ from the existing manifest: every candidate is checked again")
        man["datasets"] = {}
    man.update({"version": "4.2", "code_version": CODE_RELEASE, "rules": rules, "plan_hash": plan_hash(),
                "created": man.get("created", _now()),
                "download_provider": (f"{os.environ.get('MOABB_DOWNLOAD_PROVIDER', 'auto')}; files already in the local NEMAR "
                                      "store are used; MOABB's NEMAR mirror when the original repository refuses")})
    man.pop("stopped", None)
    man.setdefault("datasets", {})
    try:
        import moabb
        import mne
        man["moabb"], man["mne"] = getattr(moabb, "__version__", "?"), mne.__version__
    except Exception as e:
        man["moabb"] = f"not importable: {e}"
    min_trials, min_subj, min_ch = int(rules["min_trials_per_subject"]), int(rules["min_subjects"]), int(rules["min_grid_channels"])

    base = candidate_list()
    extra, note = discover_candidates(base)
    if note:
        _log(note)
    man["candidate_search"] = note
    cands = base + extra
    meta = _metadata_rows(cands)
    todo = []
    for name in cands:
        e = man["datasets"].get(name, {})
        if e.get("status") in ("included", "excluded"):
            redeclare = name in skip and e.get("stage") != "declared"
            broken = e.get("status") == "included" and not _checkpoint_ok(e)
            if not redeclare and not broken:
                continue
            if broken and not redeclare:
                _log(f"{name}: checkpoint missing or changed; it will be built again")
        m = meta.get(name, {})
        base = {"dataset": name, "moabb_class": ds_cfg_for(name).get("moabb_class", name),
                "init_kwargs": ds_cfg_for(name).get("init_kwargs", {}), "subjects_moabb": m.get("Subjects"),
                "classes": m.get("Classes"), "found_by": "MOABB dataset search" if name in extra else "listed in v4.1",
                "updated": _now()}
        not_mi = CONFIG["HELDOUT"].get("not_imagery", {})
        if not m.get("Available"):
            man["datasets"][name] = {**base, "status": "excluded", "stage": "metadata", "reason": m.get("Note") or "not in the installed MOABB"}
        elif not m.get("Left_Right"):
            man["datasets"][name] = {**base, "status": "excluded", "stage": "metadata", "reason": "no left-hand and right-hand classes"}
        elif (m.get("Subjects") or 0) < min_subj:
            man["datasets"][name] = {**base, "status": "excluded", "stage": "metadata",
                                     "reason": f"{m.get('Subjects')} subjects in MOABB (< {min_subj})"}
        elif name in CONFIG["ACTIVE_DATASETS"]:
            man["datasets"][name] = {**base, "status": "excluded", "stage": "metadata", "reason": "development dataset"}
        elif name in not_mi:
            man["datasets"][name] = {**base, "status": "excluded", "stage": "metadata", "reason": f"not motor imagery: {not_mi[name]}"}
        elif name in skip:
            man["datasets"][name] = {**base, "status": "excluded", "stage": "declared", "reason": f"practical: {skip[name]}"}
            Candidate(name).cleanup()
        else:
            man["datasets"][name] = {**man["datasets"].get(name, {}), **base, "status": "pending"}
            todo.append(name)
    _write_manifest(man, cands, extra_entries)

    dev_names = list(CONFIG["ACTIVE_DATASETS"])
    rows = []
    if not RUNTIME.get("heldout_candidates_override"):          # (the smoke test's stand-ins have no raw data)
        rows, loc, owners = HD.inventory(man, cands, dev_names)
        freed = HD.free_final(man, cands, dev_names, loc=loc, owners=owners)
        if freed > 0.05:
            _log(f"deleted {freed:.1f} GB of raw data of finished candidates; free now: {_free_gb():.1f} GB")
    if todo:
        est = sum(ARCHIVE_GB.get(n) or APPROX_GB_PER_SUBJECT.get(n, 0.8) * float(meta.get(n, {}).get("Subjects") or 0) for n in todo)
        # raw data still on disk after the deletion above (hard links counted once)
        raw_local = {r["dataset"]: HD.tree_bytes_many([p for p in r["paths"] if os.path.exists(p)]) / 1e9
                     for r in rows if r["role"] == "held-out" and r["dataset"] in todo}
        first = [n for n in todo if raw_local.get(n, 0.0) > RAW_FIRST_MIN_GB]
        todo = sorted(first, key=lambda n: -raw_local[n]) + [n for n in todo if n not in first]
        _log(f"to prepare, in this order: {', '.join(todo)} (one after the other: probe, build, then its raw data are "
             f"deleted; those with raw data already on disk first; at most about {est:.0f} GB are downloaded in total, "
             f"never all at once{' - raw data kept because of --keep-raw' if RUNTIME.get('keep_raw') else ''})")
        _disk_note()
    deferred, last_low = [], None
    for name in todo:
        try:
            _process_candidate(name, man, min_trials, min_ch, min_subj, cands, extra_entries, dev_names)
        except DiskSpaceLow as e:
            deferred.append(name)
            last_low = e
            _log(f"{name}: postponed - {e}; the other candidates are prepared first")
    for name in list(deferred):                                 # the others may have freed enough space
        try:
            _process_candidate(name, man, min_trials, min_ch, min_subj, cands, extra_entries, dev_names)
            deferred.remove(name)
        except DiskSpaceLow as e:
            last_low = e
    if deferred:
        man["stopped"] = f"not enough free disk space for {', '.join(deferred)} - {last_low}"
        _log(f"STOPPED: {man['stopped']}. Free disk space (or skip that dataset with --skip-heldout) and run the same "
             "command again; everything finished so far is kept.")
    if accept_build_errors:
        for name in cands:
            e = man["datasets"].get(name, {})
            if e.get("status") in ("pending", "error"):
                e.update({"status": "excluded", "stage": "build", "reason": f"build failed (accepted with --accept-build-errors): {e.get('error', '')[:300]}"})
                Candidate(name).cleanup()
    return _write_manifest(man, cands, extra_entries)


def _process_candidate(name, man, min_trials, min_ch, min_subj, cands, extra_entries, dev_names):
    """Probe (if not done), build (if the probe passed), then delete the candidate's raw data once it is final."""
    e = man["datasets"][name]
    if not Candidate(name).state.get("probe_done") and e.get("status") in ("pending", "error"):
        _probe(name, man, min_trials, min_ch, cands, extra_entries)
    if man["datasets"][name].get("status") == "pending" and Candidate(name).state.get("probe_done"):
        _build(name, man, min_trials, min_subj, cands, extra_entries)
    if man["datasets"][name].get("status") in ("included", "excluded") and not RUNTIME.get("heldout_candidates_override"):
        freed = HD.free_final(man, cands, dev_names, names=[name])
        if freed > 0.05:
            _log(f"{name}: deleted {freed:.1f} GB of raw data; free now: {_free_gb():.1f} GB")


def _checkpoint_ok(e):
    f = e.get("checkpoint")
    if not f:
        return False
    p = os.path.join(heldout_checkpoint_dir(), f)
    return os.path.exists(p) and _sha256(p) == e.get("checkpoint_sha256")


def _disk_note():
    try:
        roots = _mne_data_roots()
        root = next((r for r in roots if os.path.isdir(r)), os.path.expanduser("~"))
        free = shutil.disk_usage(root).free / 1e9
        _log(f"free disk space where MOABB downloads go ({root}): {free:.0f} GB")
        if free < 8:
            _log("WARNING: less than 8 GB free there; the largest subject files are about 1-2 GB, plus the checkpoints")
    except Exception:
        pass


def _write_manifest(man, cands, extra_entries=None):
    if extra_entries:
        for k, v in extra_entries.items():
            man["datasets"][k] = v
    order = list(cands) + [k for k in (extra_entries or {}) if k not in cands]
    man["datasets"] = {k: man["datasets"][k] for k in order if k in man["datasets"]}
    man["complete"] = all(e.get("status") in ("included", "excluded") for e in man["datasets"].values())
    man["included"] = [k for k, e in man["datasets"].items() if e.get("status") == "included"]
    man["updated"] = _now()
    man["manifest_hash"] = manifest_hash(man)
    _atomic_json(PATHS["heldout_manifest"], man)
    return man


def _dataset_for_build(name):
    """MOABB dataset object for probing/building: files already in its local NEMAR store are used, and Yang2025's
    archive is read in place."""
    ds = _instantiate(name)
    HD.attach_store(ds)
    yang = HD.YangArchive(ds).install(DISK_MARGIN_GB) if name == "Yang2025" else None
    return ds, yang


def _prepare_read(name, ds, st, sub, yang):
    """Before a subject is read: a stale extraction is removed, Yang2025's archive is located (or downloaded), and on
    the NEMAR route the subject's files are fetched from the mirror. Returns the file snapshot for after_subject."""
    snap = HD.before_subject(name, ds, st, sub)
    if st.get("route") == "nemar":
        HD.nemar_fetch(name, ds, sub, DISK_MARGIN_GB)
        if name == "Weibo2014":
            HD.weibo_place(ds, sub)
    if yang is not None:
        yang.ensure_zip(DISK_MARGIN_GB)
    return snap


def _switch_to_nemar(name, st, err):
    """True if this failure was a refused download and the candidate now switches to MOABB's NEMAR mirror."""
    if st.get("route") == "nemar" or name not in HD.NEMAR_READY or not HD.nemar_ids(name) or not HD.is_access_error(err):
        return False
    st["route"] = "nemar"
    _log(f"{name}: the original repository refused the download ({str(err)[:160]}); from now on its files come from "
         "MOABB's NEMAR mirror (byte-identical copies of the original files)")
    return True


def _cleanup_failed_read(name, ds, st, sub, snap, yang):
    """Partial files of a failed read are deleted (not for 'data_path' datasets: asking them for their files could
    start a download)."""
    if HD.RAW_POLICY.get(name) in ("new_files", "archive"):
        try:
            HD.after_subject(name, ds, st, sub, snap, yang)
        except Exception:
            pass


def _probe_attempt(name, cand, st, e, min_trials, min_ch, ds, yang):
    """One attempt of step 3. Returns 'excluded', 'ok' or raises."""
    from data_io import _probe_channels, _channel_permutation, resolve_dataset_channels
    subjects = list(ds.subject_list)
    snap = _prepare_read(name, ds, st, subjects[0], yang)
    try:
        errors = []
        avail, probe_sub = _probe_channels(ds, subjects[:1], errors=errors)
        if not avail:
            if any("DiskSpaceLow" in x for x in errors):
                raise DiskSpaceLow("; ".join(errors))
            raise RuntimeError("the first subject could not be read: " + ("; ".join(errors) if errors else "no EEG channels"))
        grid = _grid_channels(avail)
        st.update({"subjects_all": [int(x) if str(x).isdigit() else x for x in subjects], "raw_eeg_channels": len(avail),
                   "grid_channels": grid, "probe_subject": probe_sub})
        if len(grid) < min_ch:
            e.update({"status": "excluded", "stage": "probe", "reason": f"{len(grid)} of the 21 grid channels (< {min_ch}); "
                      f"channel names start with {', '.join(map(str, avail[:6]))}", "n_grid_channels": len(grid)})
            return "excluded"
        canonical, matched, _ = resolve_dataset_channels(avail, CONFIG.get("CHANNEL_MODE", "sensorimotor_21"))
        paradigm = _make_paradigm(matched)
        ch_perm = _channel_permutation(paradigm, ds, probe_sub, canonical, avail, matched)
        st.update({"canonical_ch": list(canonical), "matched_raw_ch": list(matched), "ch_perm": ch_perm})
        status = _process_subject(cand, ds, paradigm, probe_sub, ds_cfg_for(name))
    except BaseException:
        _cleanup_failed_read(name, ds, st, subjects[0], snap, yang)
        raise
    n_tr = cand.sub_state(probe_sub).get("trials", 0)
    # the subject's own files, read while they exist (data_path() of a deleted file would download it again)
    HD.after_subject(name, ds, st, probe_sub, snap, yang)
    st["probe_done"] = True
    st["probe_trials"] = n_tr
    if CONFIG["HELDOUT"].get("probe_screen", True) and (status != "ok" or n_tr < min_trials):
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"first subject ({probe_sub}) has {n_tr} left/right trials in its first session (< {min_trials})",
                  "n_grid_channels": len(grid)})
        return "excluded"
    e.update({"n_grid_channels": len(grid), "grid_channels": grid, "probe_trials": n_tr, "error": ""})
    return "ok"


def _probe(name, man, min_trials, min_ch, cands, extra_entries):
    """Step 3 for one candidate: channel check and first-subject trial count. Two attempts per run (a third if the
    first refused download switches the candidate to the NEMAR mirror); the partial downloads of a failed attempt are
    deleted before the next. After failures in two runs of the same code release the candidate is excluded as
    'build failed'."""
    cand = Candidate(name)
    e = man["datasets"][name]
    st = cand.state
    if st.get("probe_done"):
        return
    if st.get("probe_failed_runs") and st.get("probe_failed_release") != CODE_RELEASE:
        # failures under an earlier code release (other download code) are kept for the record, not counted
        st.setdefault("probe_failed_history", []).append({"release": st.get("probe_failed_release", "4.2.1"),
                                                         "runs": st["probe_failed_runs"],
                                                         "last_error": str(st.get("probe_last_error", ""))[:300]})
        _log(f"{name}: {st['probe_failed_runs']} failing run(s) under code release {st.get('probe_failed_release', '4.2.1')} "
             f"are kept for the record but not counted (the download code changed in {CODE_RELEASE})")
        st["probe_failed_runs"] = 0
    t0 = time.perf_counter()
    last_err = ""
    attempt, n_attempts = 0, 2
    while attempt < n_attempts:
        attempt += 1
        before = _root_entries()
        ds = yang = None
        try:
            ds, yang = _dataset_for_build(name)
            _check_space(name, st, yang)
            _log(f"{name}: probe (first subject: channel names and trial count){'' if attempt == 1 else f' - attempt {attempt}'}"
                 f"{' - files from the NEMAR mirror' if st.get('route') == 'nemar' else ''}")
            res = _probe_attempt(name, cand, st, e, min_trials, min_ch, ds, yang)
            _track_new(st, before)
            e["download_route"] = st.get("route", "upstream")
            cand.save()
            if res == "excluded":
                freed = _delete_created(st)
                cand.cleanup()
                _log(f"{name}: excluded - {e['reason']}" + (f" (deleted {freed:.1f} GB of downloads)" if freed > 0.05 else ""))
            else:
                _log(f"{name}: probe ok - {e.get('n_grid_channels')} grid channels, first subject {e.get('probe_trials')} trials "
                     f"({(time.perf_counter() - t0) / 60:.1f} min)")
            gc.collect()
            _write_manifest(man, cands, extra_entries)
            return
        except DiskSpaceLow:
            cand.save()
            raise
        except Exception as ex:
            _track_new(st, before)
            last_err = f"{type(ex).__name__}: {ex}"
            logger.warning(traceback.format_exc())
            _log(f"{name}: probe attempt {attempt} FAILED - {last_err[:600]}{_dependency_hint(last_err)}")
            freed = _delete_created(st)
            if freed > 0.05:
                _log(f"{name}: deleted {freed:.1f} GB of partial downloads before the next attempt")
            if _switch_to_nemar(name, st, last_err):
                n_attempts = max(n_attempts, attempt + 1)
                cand.save()
                continue
            if attempt < n_attempts:
                time.sleep(RETRY_SLEEP_S)
        finally:
            del ds
            gc.collect()
    st["probe_failed_runs"] = int(st.get("probe_failed_runs", 0)) + 1
    st["probe_failed_release"] = CODE_RELEASE
    st["probe_last_error"] = last_err[:1000]
    cand.save()
    if st["probe_failed_runs"] >= 2:
        e.update({"status": "excluded", "stage": "probe", "error": "",
                  "reason": f"build failed: the first subject could not be loaded in {st['probe_failed_runs']} runs "
                            f"(2 attempts each); last error: {last_err[:300]}"})
        _delete_created(st)
        cand.cleanup()
        _log(f"{name}: excluded - {e['reason']}")
    else:
        e.update({"status": "error", "stage": "probe", "error": last_err[:1000]})
        _log(f"{name}: probe failed in this run; it is tried again in the next run (after a second failing run the "
             "candidate is excluded as 'build failed')")
    _write_manifest(man, cands, extra_entries)


def _build(name, man, min_trials, min_subj, cands, extra_entries):
    """Steps 4-5 for one candidate."""
    cand = Candidate(name)
    e = man["datasets"][name]
    st = cand.state
    ds_cfg = ds_cfg_for(name)
    try:
        ds, yang = _dataset_for_build(name)
    except Exception as ex:
        e.update({"status": "error", "stage": "build", "error": f"{type(ex).__name__}: {ex}"})
        _write_manifest(man, cands, extra_entries)
        return
    subjects = list(ds.subject_list)
    paradigm = _make_paradigm(st["matched_raw_ch"])
    keep_raw = bool(RUNTIME.get("keep_raw"))
    pending = [x for x in subjects if cand.sub_state(x)["status"] not in ("ok", "excluded", "failed")]
    n_total = len(subjects)
    if name in ARCHIVE_GB:
        size_note = f"one archive of about {ARCHIVE_GB[name]:.0f} GB for all subjects, read in place"
    else:
        size_note = f"about {APPROX_GB_PER_SUBJECT.get(name, 0.8):.1f} GB download each"
    _log(f"{name}: building {len(pending)} of {n_total} subjects ({size_note}"
         f"{'; files from the NEMAR mirror' if st.get('route') == 'nemar' else ''})")
    t_start, n_done_run = time.perf_counter(), 0
    for sub in pending:
        _check_space(name, st, yang)
        ss = cand.sub_state(sub)
        t0 = time.perf_counter()
        tries, n_tries = 0, 2
        while tries < n_tries:
            tries += 1
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            before = _root_entries()
            snap = None
            try:
                snap = _prepare_read(name, ds, st, sub, yang)
                _process_subject(cand, ds, paradigm, sub, ds_cfg)
                _track_new(st, before)
                HD.after_subject(name, ds, st, sub, snap, yang)
                break
            except DiskSpaceLow:
                ss["attempts"] = max(0, int(ss.get("attempts", 1)) - 1)      # not a failure of the subject
                cand.save()
                raise
            except Exception as ex:
                _track_new(st, before)
                _cleanup_failed_read(name, ds, st, sub, snap, yang)
                err = f"{type(ex).__name__}: {ex}"
                ss.update({"status": "error", "reason": err[:500]})
                logger.warning(f"{name} subject {sub}: {traceback.format_exc()}")
                if _switch_to_nemar(name, st, err):
                    n_tries = max(n_tries, tries + 1)
                    continue
                if tries < n_tries and _retryable(err):
                    _log(f"{name} subject {sub}: {err[:160]} - retrying in {RETRY_SLEEP_S} s")
                    time.sleep(RETRY_SLEEP_S)
                    continue
                if ss["attempts"] >= MAX_ATTEMPTS or not _retryable(err):
                    ss.update({"status": "failed", "trials": 0, "reason": f"build failed: {err[:300]}"})
                _log(f"{name} subject {sub}: FAILED - {err[:300]}{_dependency_hint(err)}")
                break
        cand.save()
        gc.collect()
        n_done_run += 1
        done = sum(1 for v in st["subjects"].values() if v["status"] in ("ok", "excluded", "failed"))
        rate = (time.perf_counter() - t_start) / n_done_run
        left = len(pending) - n_done_run
        _log(f"{name} S{sub}: {ss.get('status')}, {ss.get('trials', 0)} trials ({(time.perf_counter() - t0) / 60:.1f} min) | "
             f"{done}/{n_total} subjects | about {left * rate / 60:.0f} min left for this dataset | {_free_gb():.0f} GB free")
    unresolved = [x for x in subjects if cand.sub_state(x)["status"] not in ("ok", "excluded", "failed")]
    if unresolved:
        e.update({"status": "pending", "stage": "build",
                  "error": f"{len(unresolved)} subject(s) not built yet (network or memory error); run the same command again"})
        _write_manifest(man, cands, extra_entries)
        return
    created = list(st.get("created_paths", []))
    e["download_route"] = st.get("route", "upstream")
    _assemble(name, cand, e, min_trials, min_subj)
    if not keep_raw:
        freed = _delete_created({"created_paths": created})
        if freed > 0.05:
            _log(f"{name}: deleted {freed:.1f} GB of downloads")
    del ds
    gc.collect()
    _write_manifest(man, cands, extra_entries)


def _assemble(name, cand, e, min_trials, min_subj):
    """Step 5: subject and dataset rules, checkpoint file, manifest entry."""
    from data_io import ensure_microvolt_scale, _format_subject_group_id, write_dataset_checkpoint
    st = cand.state
    subs = sorted(st["subjects"].keys(), key=lambda s: (int(s) if str(s).isdigit() else 10 ** 9, str(s)))
    incl, excl = [], []
    for s in subs:
        v = st["subjects"][s]
        if v["status"] == "ok" and int(v.get("trials", 0)) >= min_trials:
            incl.append(s)
        else:
            excl.append({"subject": s, "trials": int(v.get("trials", 0)),
                         "reason": v.get("reason") or f"{v.get('trials', 0)} left/right trials (< {min_trials})"})
    base = {"subjects_built": sum(1 for s in subs if st["subjects"][s]["status"] == "ok"), "subjects_excluded": excl,
            "grid_channels": st.get("canonical_ch"), "n_grid_channels": len(st.get("grid_channels", [])),
            "raw_eeg_channels": st.get("raw_eeg_channels"), "probe_trials": st.get("probe_trials")}
    if len(incl) < min_subj:
        e.update({**base, "status": "excluded", "stage": "build", "subjects_included": [],
                  "reason": f"{len(incl)} subjects with >= {min_trials} left/right trials (< {min_subj})"})
        cand.cleanup()
        _log(f"{name}: excluded - {e['reason']}")
        return
    X_list, y_list, g_list = [], [], []
    min_t = min(int(st["subjects"][s]["samples"]) for s in incl)
    for s in incl:
        with np.load(cand.subject_file(s)) as d:
            X_list.append(np.asarray(d["X"])[:, :, :min_t])
            y_list.append(np.asarray(d["y"]))
        g_list.extend([_format_subject_group_id(name, int(s) if str(s).isdigit() else s)] * len(y_list[-1]))
    X_all = ensure_microvolt_scale(np.concatenate(X_list, axis=0))
    y_all = np.concatenate(y_list).astype(np.int64)
    groups_all = np.array(g_list)
    ds_cfg = ds_cfg_for(name)
    path = write_dataset_checkpoint(name, ds_cfg, st["canonical_ch"], X_all, y_all, groups_all, out_dir=heldout_checkpoint_dir())
    per = np.array([int(st["subjects"][s]["trials"]) for s in incl])
    sessions = sorted({str(x) for s in incl for x in st["subjects"][s].get("sessions", [])})
    e.update({**base, "status": "included", "stage": "assembled", "reason": "meets all rules", "error": "",
              "subjects_included": [int(s) if str(s).isdigit() else s for s in incl],
              "n_subjects_included": len(incl), "trials": int(len(y_all)), "trials_per_subject_min": int(per.min()),
              "trials_per_subject_median": float(np.median(per)), "trials_per_subject_max": int(per.max()),
              "class1_fraction": float(np.mean(y_all == 1)), "samples": int(min_t),
              "window_s": [float(ds_cfg.get("active_tmin", 0.5)), float(ds_cfg.get("active_tmin", 0.5)) + min_t / float(CONFIG["DATA"]["target_sfreq"])],
              "sessions_used": sessions, "checkpoint": os.path.basename(path), "checkpoint_sha256": _sha256(path),
              "built": _now()})
    del X_list, X_all
    gc.collect()
    cand.cleanup()
    _log(f"{name}: included - {len(incl)} subjects, {len(y_all)} trials, {len(st['canonical_ch'])} channels -> {os.path.basename(path)}")


# =============================================================================================
# Printing
# =============================================================================================
def print_manifest(man):
    if not man:
        print(" [held-out] no manifest yet")
        return
    print(f"\n {'Candidate':<20} {'Status':<9} {'Subjects':>8} {'Trials':>7} {'Ch':>3}  Reason")
    print(" " + "-" * 118)
    for name, e in man.get("datasets", {}).items():
        print(f" {name:<20} {e.get('status', '?'):<9} {str(e.get('n_subjects_included', '-')):>8} {str(e.get('trials', '-')):>7} "
              f"{str(e.get('n_grid_channels', '-')):>3}  {str(e.get('reason') or e.get('error') or '')[:110]}")
    print(f"\n manifest {PATHS['heldout_manifest']} | complete: {man.get('complete')} | hash {man.get('manifest_hash')} | "
          f"included: {', '.join(man.get('included', [])) or 'none'}")


def smoke_standins(names):
    """Smoke test only: development datasets entered in the manifest as if they were held-out datasets, so that the
    evaluation and analysis code runs on real EEG. Never used outside --smoke."""
    from data_io import _locate, _read_npz_labels, _npz_member_shape, subject_number
    out = {}
    for n in names:
        try:
            path, ch, _ = _locate(n)
            y, groups, _ = _read_npz_labels(path, n)
            subs = sorted({subject_number(g) for g in groups})
            n_max = RUNTIME.get("max_subjects_per_dataset")
            subs = subs[:int(n_max)] if n_max else subs
            out[n] = {"dataset": n, "status": "included", "stage": "smoke stand-in",
                      "reason": "SMOKE TEST ONLY: development dataset used as a stand-in", "found_by": "smoke test",
                      "subjects_included": subs, "n_subjects_included": len(subs), "trials": int(len(y)),
                      "n_grid_channels": len(ch or []), "samples": int(_npz_member_shape(path, "X")[2]),
                      "checkpoint": os.path.basename(path), "checkpoint_path": path, "checkpoint_sha256": None}
        except Exception as e:
            _log(f"smoke stand-in {n} not available: {type(e).__name__}: {e}")
    return out
