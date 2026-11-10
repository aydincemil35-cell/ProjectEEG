"""
ProjectEEG v4.4 - pool c data (docs/CONFIRMATORY_PLAN_V44.md, section 3). Runs in the data environment:

    python code/main.py --v44-build

Steps (each resumable; re-running the same command continues where it stopped):
  1. environment  MOABB must be the pinned commit of its develop branch, MNE >= 1.13 and < 1.14 (plan 3.1)
  2. env check    subjects 1 and 2 of Weibo2014 and Brandl2020 are rebuilt and compared with the v4.2 checkpoints;
                  the build stops before any pool c download unless they are identical or equal within
                  0.001 x SD (plan 3.2)
  3. discovery    the declared candidates plus MOABB's dataset_search at the pinned commit, minus the datasets
                  already used and the declared exclusions (plan 3.3)
  4. per candidate, one after the other:
       metadata   imagery, left- and right-hand events, >= 10 subjects
       probe      first subject: >= 11 of the 21 grid channels with C3, Cz, C4; >= 60 left/right trials in session 1;
                  event audit (F1 and the declared trial-count range) and trial-duration rule from the raw events
                  of session 1 (plan 3.4); a primary candidate that fails an audit goes to the stress stratum
       build      every subject: same preprocessing as all earlier checkpoints (data_io._moabb_subject_arrays),
                  first session only, saved to a staging folder; then the files its download created are deleted
                  (Kumar2024: after the last subject, its files serve every subject)
       assemble   subjects with >= 60 trials and both classes; the dataset needs >= 10; checkpoint written to
                  data/checkpoints with its SHA-256 in the manifest
  5. data/v44_manifest.json lists every candidate with its status, stratum, reason, audits and numbers.

4.4.2 additions (plan section 10):
  - STORE_CHECK datasets (Zhou2020): before anything is read, the NEMAR sourcedata copy is completed (only missing
    files) and checked against the deposit's sourcedata_provenance.json; every subject is audited after reading (first
    session folder session_1, all run files of the deposit with their SHA-256, every run read). Failures stop the build.
  - CORRECTIONS (Zhou2020): rebuilt once while the manifest holds the build of the locked v4.4.0 analysis; the locked
    checkpoint is kept in data/checkpoints/locked_v440 and the correction is recorded in the manifest.

Nothing here looks at a classification result.
"""
import os
import gc
import json
import time
import shutil
import hashlib
import platform
import traceback
from datetime import datetime

import numpy as np

import config
from config import CONFIG, PATHS, RUNTIME, SENSORIMOTOR_21_CHANNELS, logger
from release import CODE_RELEASE

DISK_FACTOR = 2.5      # download + extracted files
DISK_MARGIN_GB = 3.0   # staging files, checkpoint, temporary files
MIN_FREE_GB = 6.0      # never start a download with less free space
RETRY_SLEEP_S = 20
MAX_ATTEMPTS = 4       # per subject over all runs (2 per run); then the subject is recorded as 'build failed'
# 4.4.1: datasets whose download serves every subject at once keep their files until the last subject (plan 3.5 names
# Kumar2024, CONFIG["V44"]["archive"]). Zhou2020's NEMAR copy arrives as the whole deposit (about 77 GB, 860 files) for
# any single subject, so deleting it after each subject meant downloading 77 GB per subject. Any other dataset whose
# one-subject download is far larger than a subject's share switches to the same mode automatically. File handling
# only: it cannot change a checkpoint, so it is not part of CONFIG.
KEEP_UNTIL_END = {"Zhou2020"}
KEEP_GB = {"Zhou2020": 90.0}       # disk needed before the first download of such a dataset
AUTO_KEEP_MIN_GB = 5.0             # a one-subject download above max(5 GB, 4 x the expected size per subject)
AUTO_KEEP_FACTOR = 4.0
# 4.4.2: datasets read from a NEMAR sourcedata copy whose deposit cannot name a subject's files. MOABB (pinned commit)
# then trusts any copy that holds data, so a copy left half-way by an interrupted download is read as if complete.
# For these datasets the build completes the copy, checks it against the deposit's sourcedata_provenance.json before
# anything is read, and audits every subject's files (see store_check and audit_subject). Checks only: no checkpoint
# changes when the copy is complete, so this is not part of CONFIG.
STORE_CHECK = {"Zhou2020"}
# 4.4.2: declared corrections (plan section 10). A dataset listed here is rebuilt once, from a checked copy, when the
# manifest still holds the build that the locked v4.4.0 analysis used (reference/v4.4.0/v44_manifest.json).
CORRECTIONS = {
    "Zhou2020": {"release": "4.4.2", "locked_manifest": "e7651fe14ccc",
                 "reason": "the 4.4.0 build read subjects 4-20 from a NEMAR copy of nm000237 left incomplete by an "
                           "interrupted download (MOABB trusts any copy that holds data): runs were missing"},
}
LOCKED_REFERENCE = os.path.join(config.PROJECT_ROOT, "reference", "v4.4.0")


class DiskSpaceLow(RuntimeError):
    pass


class StoreIncomplete(RuntimeError):
    """The NEMAR copy of a STORE_CHECK dataset is missing files or could not be completed: nothing is read from it."""


class AuditFailed(RuntimeError):
    """A subject of a STORE_CHECK dataset was not read from its complete first session: the build stops (the subject
    is not excluded, because the data, not the subject, are at fault)."""


class BuildStop(RuntimeError):
    """A condition of the plan stops the build (environment, frozen plan, data-environment check)."""


def V():
    return CONFIG["V44"]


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
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return default


def _log(msg):
    line = f" [pool c] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "poolc_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


def _err_text(ex):
    """The error and its causes (MOABB wraps download errors, e.g. NemarDownloadError from a nemar-py error)."""
    parts, seen, c = [f"{type(ex).__name__}: {ex}"], {id(ex)}, ex.__cause__ or ex.__context__
    while c is not None and id(c) not in seen and len(parts) < 4:
        seen.add(id(c))
        parts.append(f"{type(c).__name__}: {c}")
        c = c.__cause__ or c.__context__
    return " <- caused by ".join(parts)


def _log_traceback(what):
    """The full traceback into results/logs/poolc_build.log (not on the screen)."""
    try:
        with open(os.path.join(PATHS["logs"], "poolc_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} traceback ({what}):\n{traceback.format_exc()}\n")
    except Exception:
        pass


def _norm(name):
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def ds_cfg(name):
    """Dataset settings: the CONFIG entry if there is one, else the defaults (window 0.5-4.0 s, first session).
    data_io.load_or_build_dataset uses the same lookup, so the checkpoint name is the same in both environments."""
    return CONFIG["DATASETS"].get(name, {})


def _instantiate(name):
    from data_io import _instantiate_moabb_dataset
    cfg = ds_cfg(name)
    return _instantiate_moabb_dataset(cfg.get("moabb_class", name), init_kwargs=cfg.get("init_kwargs"))


def grid_channels(available_ch_names):
    from data_io import normalize_channel_name
    have = {normalize_channel_name(c).upper() for c in available_ch_names}
    return [c for c in SENSORIMOTOR_21_CHANNELS if c.upper() in have]


def _retryable(err):
    t = str(err).lower()
    return any(k in t for k in ("timeout", "timed out", "connection", "http", "ssl", "network", "temporarily", "reset",
                                 "remote", "download", "memoryerror", "unable to allocate", "not enough memory",
                                 "checksum", "incomplete", "eof", "urlopen", "max retries", "nemar"))


def _dependency_hint(err):
    t = str(err)
    for mod, pkg in (("h5py", "h5py"), ("mat73", "mat73"), ("pymatreader", "pymatreader"), ("edfio", "edfio"),
                     ("pooch", "pooch"), ("tqdm", "tqdm"), ("eeglabio", "eeglabio"), ("mne_bids", "mne-bids"),
                     ("remotezip", "remotezip"), ("pybv", "pybv"), ("edflib", "edflib-python"),
                     ("nemar", "nemar-py")):
        if f"No module named '{mod}'" in t or f'No module named "{mod}"' in t:
            return f" -> install the missing package in the data environment:  pip install {pkg}"
    return ""


# =============================================================================================
# 1. Environment (plan 3.1)
# =============================================================================================
def installed_moabb():
    """Version, git commit and source of the installed MOABB. The commit comes from the pip record of a
    'pip install git+...@<commit>' (direct_url.json), or from git when MOABB is installed from a local clone."""
    out = {"version": "not installed", "commit": None, "source": None}
    try:
        import moabb
        out["version"] = str(getattr(moabb, "__version__", "?"))
        out["path"] = os.path.dirname(getattr(moabb, "__file__", "") or "")
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    try:
        from importlib import metadata
        txt = metadata.distribution("moabb").read_text("direct_url.json")
        if txt:
            d = json.loads(txt)
            out["source"] = d.get("url")
            out["commit"] = (d.get("vcs_info") or {}).get("commit_id")
            if not out["commit"]:
                # installed from GitHub's archive of a commit: .../archive/<40-hex commit>.zip
                import re
                m = re.search(r"/archive/([0-9a-f]{40})\.(zip|tar\.gz)$", str(d.get("url", "")))
                out["commit"] = m.group(1) if m else None
    except Exception:
        pass
    if not out["commit"]:
        try:
            import subprocess
            r = subprocess.run(["git", "-C", out.get("path") or ".", "rev-parse", "HEAD"], capture_output=True, text=True,
                               timeout=10)
            if r.returncode == 0 and len(r.stdout.strip()) == 40:
                out["commit"] = r.stdout.strip()
                out["source"] = out["source"] or "local git clone"
        except Exception:
            pass
    return out


def _version_tuple(v):
    parts = []
    for p in str(v).split(".")[:3]:
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts + [0] * (3 - len(parts)))


def environment():
    env = {"python": platform.python_version(), "platform": platform.platform()}
    for mod in ("numpy", "scipy", "pandas", "sklearn", "mne", "pymatreader", "mne_bids", "h5py"):
        try:
            m = __import__(mod)
            env[mod] = str(getattr(m, "__version__", "?"))
        except Exception:
            env[mod] = "not installed"
    env["moabb"] = installed_moabb()
    return env


FINGERPRINT_KEYS = ("python", "numpy", "scipy", "pandas", "sklearn", "mne", "pymatreader", "mne_bids", "h5py")


def env_fingerprint(env):
    """4.4.3: what the data-environment check depends on - package versions, the MOABB commit, the operating system
    build and a hash of the computer's name. platform.platform() is not used: Python 3.11 labels Windows 11 as
    'Windows-10' and Python 3.13 as 'Windows-11' on the same build. The computer's name is stored only as a hash."""
    fp = {k: env.get(k) for k in FINGERPRINT_KEYS}
    fp["moabb_commit"] = (env.get("moabb") or {}).get("commit")
    fp["os"] = f"{platform.system()} {platform.version()}"
    fp["machine"] = hashlib.sha256(f"{platform.node()}|{platform.machine()}".encode()).hexdigest()[:12]
    return fp


def env_check_due(man, fp_now, recheck=False):
    """4.4.3 (technical fix, plan section 10). Returns (due, reason). The check of plan 3.2 runs when it has not passed,
    when --recheck-env asks for it, or when the environment differs from the one its passed record was made in.
    A passed record made before 4.4.3 has no environment record: the check is then not repeated, with an explicit
    warning (before 4.4.3 nothing was said)."""
    rec = man.get("env_check", {}) or {}
    if rec.get("status") != "passed":
        return True, f"not passed yet (status {rec.get('status')})"
    if recheck:
        return True, "requested with --recheck-env"
    fp_rec = rec.get("fingerprint")
    if fp_rec is None:
        _log(f"WARNING: the data-environment check (plan 3.2) is recorded as passed on {rec.get('checked', 'an earlier date')}"
             " without a record of the environment it ran in (release before 4.4.3), so this build cannot tell whether")
        _log("  this environment or computer is the same. It is NOT repeated. If anything changed (a new installation, other")
        _log("  package versions, another computer), run the same command with --recheck-env: it rebuilds subjects 1-2 of")
        _log("  Weibo2014 and Brandl2020 and compares them with the v4.2 checkpoints (a small download).")
        return False, "passed (no environment record; not repeated, see the warning)"
    diff = [f"{k} {fp_rec.get(k)} -> {fp_now.get(k)}" for k in sorted(set(fp_rec) | set(fp_now))
            if fp_rec.get(k) != fp_now.get(k)]
    if diff:
        return True, "the environment differs from the one of the passed check: " + "; ".join(diff)
    return False, "passed in this environment"


def environment_check(env=None):
    """Plan 3.1. Returns (ok, rows of (what, required, found, ok))."""
    env = env or environment()
    v = V()
    mb = env["moabb"]
    rows = [("MOABB commit", v["moabb_commit"], mb.get("commit") or f"unknown (version {mb.get('version')})",
             mb.get("commit") == v["moabb_commit"])]
    mv = env.get("mne", "not installed")
    ok_mne = mv != "not installed" and _version_tuple(v["mne_min"]) <= _version_tuple(mv) < _version_tuple(v["mne_below"])
    rows.append(("MNE", f">= {v['mne_min']} and < {v['mne_below']}", mv, bool(ok_mne)))
    rows.append(("pymatreader", "installed", env.get("pymatreader", "not installed"), env.get("pymatreader") != "not installed"))
    return all(r[3] for r in rows), rows


def install_hint():
    v = V()
    return (f'pip install "moabb @ git+https://github.com/NeuroTechX/moabb.git@{v["moabb_commit"]}" '
            f'"mne>={v["mne_min"]},<{v["mne_below"]}" pymatreader')


class _DownloadEnv:
    """MOABB's download provider for the build (plan 3.5) and, on Windows, a rename of a file onto an existing file
    that replaces it (MOABB's downloaders rename with os.rename, which fails on Windows when the target exists after an
    interrupted download). Both are undone on exit."""

    def __enter__(self):
        self.prev = os.environ.get("MOABB_DOWNLOAD_PROVIDER")
        os.environ["MOABB_DOWNLOAD_PROVIDER"] = str(V()["download_provider"])
        self.orig_rename = os.rename
        if os.name == "nt":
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
        if self.prev is None:
            os.environ.pop("MOABB_DOWNLOAD_PROVIDER", None)
        else:
            os.environ["MOABB_DOWNLOAD_PROVIDER"] = self.prev
        return False


# =============================================================================================
# Disk: the MNE data folders, new files of a subject, free space
# =============================================================================================
def mne_data_roots():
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
        if len(ra) > 3 and ra not in out:
            out.append(ra)
    return out


def snapshot():
    """Every file in the MNE data folders (absolute paths)."""
    files = set()
    for r in mne_data_roots():
        if not os.path.isdir(r):
            continue
        for d, _, fs in os.walk(r):
            for f in fs:
                files.add(os.path.join(d, f))
    return files


def new_files(before):
    return sorted(snapshot() - set(before))


def delete_files(paths):
    """Deletes the given files (only inside the MNE data folders) and the folders they leave empty. Returns GB freed."""
    if RUNTIME.get("keep_raw"):
        return 0.0
    roots = mne_data_roots()
    freed, dirs = 0, set()
    for p in paths:
        pa = os.path.abspath(p)
        if not any(pa.startswith(r + os.sep) for r in roots):
            continue
        try:
            if os.path.isfile(pa) or os.path.islink(pa):
                freed += os.path.getsize(pa) if os.path.isfile(pa) else 0
                os.remove(pa)
                dirs.add(os.path.dirname(pa))
        except Exception:
            pass
    for d in sorted(dirs, key=len, reverse=True):
        cur = d
        while any(cur.startswith(r + os.sep) for r in roots) and cur not in roots:
            try:
                os.rmdir(cur)          # only empty folders
            except OSError:
                break
            cur = os.path.dirname(cur)
    return freed / 1e9


def _download_root():
    roots = [r for r in mne_data_roots() if os.path.isdir(r)]
    return roots[0] if roots else os.path.expanduser("~")


def free_gb():
    try:
        return shutil.disk_usage(_download_root()).free / 1e9
    except Exception:
        return float("inf")


def keep_mode(name, st):
    """True if the dataset's downloaded files are kept until its last subject (see KEEP_UNTIL_END)."""
    return name in V()["archive"] or name in KEEP_UNTIL_END or bool((st or {}).get("keep_until_end"))


def need_gb(name, st=None):
    v = V()
    if st is not None and keep_mode(name, st) and st.get("raw_files"):
        return MIN_FREE_GB         # the files that serve every subject are on the disk already
    if name in v["archive_gb"]:
        return float(v["archive_gb"][name]) + DISK_MARGIN_GB
    if name in KEEP_GB:
        return float(KEEP_GB[name]) + DISK_MARGIN_GB
    return max(MIN_FREE_GB, DISK_FACTOR * float(v["gb_per_subject"].get(name, 1.5)) + DISK_MARGIN_GB)


def _size_gb(paths):
    total = 0
    for p in paths:
        try:
            total += os.path.getsize(p)
        except OSError:
            pass
    return total / 1e9


def _new_data_gb(created, before):
    """GB of new data among the files one step created. MOABB places each subject's files from its NEMAR store as hard
    links: a link to a file that was on the disk before is no new data, and two links to one file count once. Exact
    above AUTO_KEEP_MIN_GB; below it the plain sum (an upper bound) is returned, which is all the callers compare."""
    gb = _size_gb(created)
    if gb <= AUTO_KEEP_MIN_GB:
        return gb
    seen = set()
    for p in before:
        try:
            s = os.stat(p)
        except OSError:
            continue
        if s.st_ino:
            seen.add((s.st_dev, s.st_ino))
    total = 0
    for p in created:
        try:
            s = os.stat(p)
        except OSError:
            continue
        key = (s.st_dev, s.st_ino)
        if s.st_ino and key in seen:
            continue
        if s.st_ino:
            seen.add(key)
        total += s.st_size
    return total / 1e9


def _created_ts(st):
    try:
        return datetime.fromisoformat(str(st.get("created"))).timestamp()
    except Exception:
        return time.time()


def handle_downloads(name, st, created, what, before=()):
    """After one subject (or a failed attempt): delete the files its download created, or keep them in keep mode.
    Switches to keep mode when one subject's download is far larger than a subject's share. Returns GB deleted."""
    if not created:
        return 0.0
    if not keep_mode(name, st):
        gb = _new_data_gb(created, before)
        limit = max(AUTO_KEEP_MIN_GB, AUTO_KEEP_FACTOR * float(V()["gb_per_subject"].get(name, 1.5)))
        if gb > limit:
            st["keep_until_end"] = True
            _log(f"{name}: {what} downloaded {gb:.1f} GB at once (expected about {V()['gb_per_subject'].get(name, 1.5):.2f} GB "
                 "per subject): these files serve every subject, so they are kept until the last subject and deleted then")
    if keep_mode(name, st):
        st["raw_files"] = sorted(set(st.get("raw_files", [])) | set(created))
        return 0.0
    return delete_files(created)


def delete_kept(name, st):
    """End of a keep-mode dataset (built or excluded): its kept files, and every file written since the candidate started
    inside the same top-level folders of the MNE data folders (e.g. the part of an interrupted download that no subject
    recorded). Returns GB deleted."""
    files = set(st.get("raw_files", []))
    if not files and not keep_mode(name, st):
        return 0.0
    t0 = _created_ts(st) - 60.0
    roots = mne_data_roots()
    tops = set()
    for f in files:
        fa = os.path.abspath(f)
        for r in roots:
            if fa.startswith(r + os.sep):
                rel = os.path.relpath(fa, r).split(os.sep)
                # MOABB keeps every NEMAR deposit in <MNE data>/NEMAR/<deposit id>: that folder, not NEMAR/, is this
                # dataset's own
                depth = 2 if rel[0].upper() == "NEMAR" and len(rel) > 2 else 1
                if len(rel) > depth:
                    tops.add(os.path.join(r, *rel[:depth]))
    for top in sorted(tops):
        for d, _, fs in os.walk(top):
            for x in fs:
                pth = os.path.join(d, x)
                try:
                    if os.path.getmtime(pth) >= t0:
                        files.add(pth)
                except OSError:
                    pass
    if name in STORE_CHECK:
        # 4.4.2: the dataset's own NEMAR copy (NEMAR/<deposit id>), whatever its age: it was completed and checked for
        # this build, and a copy left on the disk is what the 4.4.0 restart read from
        try:
            from moabb.datasets import download as mdl
            ds = _instantiate(name)
            store = os.path.abspath(str(mdl.nemar_store(ds.code, ds.nemar_id)))
            for d, _, fs in os.walk(store):
                files.update(os.path.join(d, x) for x in fs)
        except Exception as ex:
            _log(f"{name}: its NEMAR copy could not be located for deletion ({type(ex).__name__}: {ex})")
    freed = delete_files(sorted(files))
    st["raw_files"] = [] if not RUNTIME.get("keep_raw") else st.get("raw_files", [])
    return freed


def check_space(name, st=None):
    need, free = need_gb(name, st), free_gb()
    if free < need:
        raise DiskSpaceLow(f"{name}: {free:.1f} GB free in {_download_root()}, about {need:.0f} GB needed for the next step")


# =============================================================================================
# Per-candidate state (staging folder, resumable)
# =============================================================================================
class Cand:
    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(PATHS["v44_staging"], name)
        self.status_path = os.path.join(self.dir, "status.json")
        self.state = _load_json(self.status_path, {"dataset": name, "subjects": {}, "created": _now(), "raw_files": []})

    def save(self):
        self.state["updated"] = _now()
        _atomic_json(self.status_path, self.state)

    def subject_file(self, sub):
        return os.path.join(self.dir, f"S{int(sub):04d}.npz")

    def sub_state(self, sub):
        return self.state["subjects"].setdefault(str(sub), {"status": "pending", "attempts": 0})

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# =============================================================================================
# 4.4.2: NEMAR sourcedata copies (STORE_CHECK) and declared corrections (CORRECTIONS)
# =============================================================================================
_STORE = {}     # dataset -> {"store": path, "files": {name relative to sourcedata/: provenance entry}}, set by store_check


def _prov_size(entry):
    for k in ("size", "bytes", "size_bytes", "nbytes"):
        if entry.get(k) is not None:
            try:
                return int(entry[k])
            except (TypeError, ValueError):
                return None
    return None


def _file_sha256(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def store_check(name, ds):
    """STORE_CHECK datasets, before any subject is read. Completes the NEMAR sourcedata copy with MOABB's
    nemar_sourcedata_dl for the whole tree (nemar-py downloads only the files that are not on the disk), then checks
    that every file listed in the deposit's sourcedata_provenance.json is there with its recorded size. Raises
    StoreIncomplete otherwise: nothing is read from an unchecked copy."""
    from moabb.datasets import download as mdl
    nemar_id = getattr(ds, "nemar_id", None)
    if not nemar_id:
        raise StoreIncomplete(f"{name}: the installed MOABB names no NEMAR deposit for this dataset")
    store = os.path.abspath(str(mdl.nemar_store(ds.code, nemar_id)))
    _log(f"{name}: completing and checking the NEMAR copy {nemar_id} in {store} (only missing files are downloaded)")
    try:
        with _DownloadEnv():
            mdl.nemar_sourcedata_dl(nemar_id, ds.code)
    except Exception as ex:
        _log_traceback(f"{name} NEMAR copy {nemar_id}")
        raise StoreIncomplete(f"{name}: the NEMAR copy {nemar_id} could not be completed: {_err_text(ex)[:600]}") from ex
    prov = os.path.join(store, "sourcedata", "sourcedata_provenance.json")
    try:
        with open(prov, "r", encoding="utf-8") as fh:
            record = json.load(fh)
    except Exception as ex:
        raise StoreIncomplete(f"{name}: {prov} is missing or unreadable ({type(ex).__name__}: {ex})") from ex
    entries = {str(x["file"]).replace("\\", "/"): x for x in (record.get("files") or [])
               if isinstance(x, dict) and x.get("file")}
    if not entries:
        raise StoreIncomplete(f"{name}: {prov} lists no files")
    missing, wrong = [], []
    for rel, x in entries.items():
        p = os.path.join(store, "sourcedata", *rel.split("/"))
        if not os.path.isfile(p):
            missing.append(rel)
            continue
        size = _prov_size(x)
        if size is not None and os.path.getsize(p) != size:
            wrong.append(f"{rel} ({os.path.getsize(p)} of {size} bytes)")
    if missing or wrong:
        raise StoreIncomplete(f"{name}: the NEMAR copy {nemar_id} is still incomplete: {len(missing)} of {len(entries)} "
                              f"files missing, {len(wrong)} with another size (first: {(missing + wrong)[0]})")
    _STORE[name] = {"store": store, "files": entries}
    sized = sum(1 for x in entries.values() if _prov_size(x) is not None)
    _log(f"{name}: NEMAR copy complete - all {len(entries)} files of the deposit's provenance list are present "
         f"({sized} with their recorded size checked)")
    return entries


def _expected_runs(name, sub):
    info = _STORE.get(name)
    if info is None:
        raise AuditFailed(f"{name} subject {sub}: the NEMAR copy was not checked before reading")
    subj = f"S{int(sub):02d}"
    exp = sorted(r for r in info["files"] if r.startswith(f"{subj}/session_1/") and r.lower().endswith(".npz"))
    if not exp:
        raise AuditFailed(f"{name} subject {sub}: the deposit lists no run file in {subj}/session_1")
    return subj, exp


def _loader_files(folder, subj):
    """(sorted session folders, sorted run files of session_1 as '<subj>/session_1/<file>') of a loader folder."""
    if not os.path.isdir(folder):
        return [], []
    sessions = sorted(d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d)))
    s1 = os.path.join(folder, "session_1")
    runs = sorted(f"{subj}/session_1/{f}" for f in os.listdir(s1) if f.lower().endswith(".npz")) if os.path.isdir(s1) else []
    return sessions, runs


def _loader_dir(name, ds, sub):
    """The loader's data folder for this subject, asked with the checked NEMAR copy active (as MOABB does around a
    subject's load): Zhou2020.data_path places a missing subject folder from the copy and never falls back to the
    upstream download while the copy holds the subject."""
    from moabb.datasets import download as mdl
    from pathlib import Path
    with mdl.active_sourcedata_store(Path(_STORE[name]["store"]) / "sourcedata"):
        return str(ds.data_path(sub))


def place_subject(name, ds, sub):
    """STORE_CHECK datasets, before a subject is read: the loader reads a subject folder as it finds it, so a folder
    left by an earlier build (possibly placed from an incomplete copy) is removed when its first session differs from
    the deposit's, and the loader places it again from the checked copy."""
    subj, exp = _expected_runs(name, sub)
    folder = os.path.join(_loader_dir(name, ds, sub), subj)
    sessions, runs = _loader_files(folder, subj)
    if sessions[:1] == ["session_1"] and runs == exp:
        return folder
    shutil.rmtree(folder, ignore_errors=True)
    _log(f"{name} subject {sub}: its folder differed from the deposit's first session; placed again from the copy")
    return os.path.join(_loader_dir(name, ds, sub), subj)


def audit_subject(name, ds, sub, res):
    """STORE_CHECK datasets, after a subject was read and before it is saved. The loader numbers sessions by position
    and skips a run it cannot read, so: the first session folder must be session_1, its run files must be the deposit's
    (SHA-256 checked when the provenance gives one), and MOABB must have returned epochs from every run. Raises
    AuditFailed; returns a short record for the subject state."""
    subj, exp = _expected_runs(name, sub)
    folder = os.path.join(_loader_dir(name, ds, sub), subj)
    sessions, runs = _loader_files(folder, subj)
    if sessions[:1] != ["session_1"]:
        raise AuditFailed(f"{name} subject {sub}: the first session folder is {sessions[0] if sessions else 'missing'}, "
                          "not session_1")
    if runs != exp:
        miss, extra = sorted(set(exp) - set(runs)), sorted(set(runs) - set(exp))
        raise AuditFailed(f"{name} subject {sub}: session_1 has {len(runs)} of the deposit's {len(exp)} run files "
                          f"(missing: {', '.join(miss) or 'none'}; not in the deposit: {', '.join(extra) or 'none'})")
    n_sha = 0
    for rel in exp:
        entry = _STORE[name]["files"][rel]
        p = os.path.join(folder, "session_1", rel.split("/")[-1])
        size = _prov_size(entry)
        if size is not None and os.path.getsize(p) != size:
            raise AuditFailed(f"{name} subject {sub}: {rel} has {os.path.getsize(p)} of {size} bytes")
        if entry.get("sha256"):
            if _file_sha256(p) != str(entry["sha256"]).lower():
                raise AuditFailed(f"{name} subject {sub}: {rel} differs from the deposit (SHA-256)")
            n_sha += 1
    meta = res.get("meta")
    if meta is None or "run" not in getattr(meta, "columns", []):
        raise AuditFailed(f"{name} subject {sub}: MOABB returned no run information")
    n_read = int(meta["run"].nunique())
    if n_read != len(exp):
        raise AuditFailed(f"{name} subject {sub}: MOABB returned epochs from {n_read} of the {len(exp)} runs of session_1 "
                          "(the loader skips a run it cannot read)")
    return {"session": "session_1", "runs": len(exp), "runs_read": n_read, "sha256_checked": n_sha}


def make_paradigm(matched_raw_ch):
    from moabb.paradigms import LeftRightImagery
    return LeftRightImagery(fmin=1.0, fmax=40.0, tmin=0.0, tmax=None, resample=float(CONFIG["DATA"]["target_sfreq"]),
                            channels=list(matched_raw_ch))


class _MetaCapture:
    """Passes every call to the paradigm and keeps the metadata of the epochs it returned (4.4.2: the audit needs the
    run of every kept epoch; data_io stays byte-identical to 4.4.0)."""

    def __init__(self, paradigm):
        self._p = paradigm
        self.meta = None

    def get_data(self, *a, **k):
        out = self._p.get_data(*a, **k)
        if not k.get("return_epochs"):
            self.meta = out[2]
        return out

    def __getattr__(self, attr):
        return getattr(self._p, attr)


def subject_arrays(paradigm, ds, sub, ch_perm, name):
    """One subject in the project format (data_io._moabb_subject_arrays, as every earlier checkpoint). 4.4.2: the
    result also carries "meta", MOABB's metadata of the kept epochs (the same first-session rule as data_io)."""
    from data_io import _moabb_subject_arrays
    cfg = ds_cfg(name)
    cap = _MetaCapture(paradigm)
    max_sessions = int(cfg.get("max_sessions", 1))
    res, reason = _moabb_subject_arrays(cap, ds, sub, ch_perm, float(cfg.get("active_tmin", 0.5)),
                                        float(cfg.get("active_tmax", 4.0)), max_sessions,
                                        float(CONFIG["DATA"]["target_sfreq"]))
    if res is not None and cap.meta is not None:
        meta = cap.meta
        if "session" in meta.columns and max_sessions > 0:
            keep = list(dict.fromkeys(meta["session"].tolist()))[:max_sessions]
            meta = meta[meta["session"].isin(set(keep)).to_numpy()].reset_index(drop=True)
        if len(meta) != len(res["y"]):
            raise AuditFailed(f"{name} subject {sub}: {len(meta)} metadata rows for {len(res['y'])} epochs")
        res["meta"] = meta
    return res, reason


def process_subject(cand, ds, paradigm, sub):
    """Builds one subject into the staging folder. Returns 'ok' or 'excluded'."""
    st = cand.state
    checked = cand.name in STORE_CHECK
    if checked:
        place_subject(cand.name, ds, sub)
    res, reason = subject_arrays(paradigm, ds, sub, st.get("ch_perm"), cand.name)
    ss = cand.sub_state(sub)
    if res is None:
        ss.update({"status": "excluded", "trials": 0, "reason": f"no usable epochs ({reason})"})
        return "excluded"
    audit = audit_subject(cand.name, ds, sub, res) if checked else None
    n = int(len(res["y"]))
    os.makedirs(cand.dir, exist_ok=True)
    tmp = cand.subject_file(sub)[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, X=res["X"], y=res["y"])
    os.replace(tmp, cand.subject_file(sub))
    ss.update({"status": "ok", "trials": n, "class_counts": [int(np.sum(res["y"] == 0)), int(np.sum(res["y"] == 1))],
               "samples": int(res["X"].shape[2]), "sessions": res.get("sessions", []), "reason": ""})
    if audit is not None:
        ss["audit"] = audit
    return "ok"


# =============================================================================================
# Raw data of a subject: channels and the class events of session 1 (plan 3.4, steps 2-4)
# =============================================================================================
def read_raws(ds, sub):
    """{session: [(run, raw), ...]} in MOABB's order (the first session is the one every checkpoint uses)."""
    data = ds.get_data(subjects=[sub])
    sessions = data[sub] if sub in data else next(iter(data.values()))
    return {str(s): list(runs.items()) for s, runs in sessions.items()}


def eeg_channels(raw):
    import mne
    picks = mne.pick_types(raw.info, meg=False, eeg=True, stim=False, eog=False, emg=False, exclude=[])
    return [raw.ch_names[i] for i in picks] if len(picks) else list(raw.ch_names)


def _raw_events(raw, event_id):
    """Class events and other markers of one run: lists of (onset s, duration s, label) and (onset s, marker).
    From the annotations when they carry the class names (most MOABB loaders), else from the stim channel."""
    classes = {k for k in event_id if k in ("left_hand", "right_hand")}
    code_to_label = {int(c): k for k, c in event_id.items() if k in classes}
    ann = getattr(raw, "annotations", None)
    cls_ev, other = [], []
    if ann is not None and len(ann) and any(str(d) in classes for d in ann.description):
        for o, d, desc in zip(ann.onset, ann.duration, ann.description):
            desc = str(desc)
            if desc in classes:
                cls_ev.append((float(o), float(d), desc))
            else:
                other.append((float(o), desc))
        return cls_ev, other, "annotations"
    try:
        import mne
        ev = mne.find_events(raw, shortest_event=0, verbose=False)
        sf = float(raw.info["sfreq"])
        t0 = float(getattr(raw, "first_samp", 0))
        for samp, _, code in ev:
            t = (float(samp) - t0) / sf
            if int(code) in code_to_label:
                cls_ev.append((t, 0.0, code_to_label[int(code)]))
            else:
                other.append((t, str(int(code))))
        if ann is not None:
            other += [(float(o), str(desc)) for o, desc in zip(ann.onset, ann.description)]
        return cls_ev, other, "stim channel"
    except Exception as e:
        return cls_ev, other, f"no events read ({type(e).__name__})"


def _is_end_marker(desc):
    d = str(desc).strip().lower()
    dur = V()["duration"]
    if d in {str(c) for c in dur["end_codes"]}:
        return True
    return any(t in d.replace(" ", "_") for t in dur["end_texts"])


def audits_from_raws(name, ds, session_runs):
    """Event audit (F1, trial count) and the trial-duration rule on the class events of session 1 (plan 3.4)."""
    v = V()
    dur = v["duration"]
    cls_all, n_shared, sources, durations = [], 0, set(), []
    for run, raw in session_runs:
        cls_ev, other, src = _raw_events(raw, getattr(ds, "event_id", {}))
        sources.add(src)
        cls_ev = sorted(cls_ev)
        onsets = np.array([c[0] for c in cls_ev])
        sf = float(raw.info["sfreq"]) if hasattr(raw, "info") and "sfreq" in raw.info else 1000.0
        if len(onsets) > 1:
            n_shared += int(np.sum(np.diff(onsets) < 1.0 / sf))
        ann_d = np.array([c[1] for c in cls_ev], dtype=float)
        varying = len(ann_d) > 1 and float(np.nanmax(ann_d) - np.nanmin(ann_d)) > float(dur["vary_range_s"])
        ends = sorted(o for o, d in other if _is_end_marker(d))
        for i, (o, d_ann, lab) in enumerate(cls_ev):
            nxt = cls_ev[i + 1][0] if i + 1 < len(cls_ev) else float("inf")
            measured = np.nan
            if varying and d_ann > 0:
                measured = d_ann
            else:
                e_after = [t for t in ends if o < t < nxt]
                if e_after:
                    measured = e_after[0] - o
            durations.append(measured)
        cls_all += cls_ev
    n = len(cls_all)
    rng = v["count_ranges"].get(name)
    count_ok = None if rng is None else bool(rng[0] <= n <= rng[1])
    d = np.array(durations, dtype=float)
    measured = d[np.isfinite(d)]
    frac_measured = float(len(measured) / n) if n else 0.0
    window_end = float(getattr(ds, "interval", [0, 4])[0]) + float(dur["window_end_s"])
    if n and frac_measured >= float(dur["min_measured_fraction"]):
        long_frac = float(np.mean(measured >= window_end - 1e-9))
        dur_ok = bool(long_frac >= float(dur["min_long_fraction"]))
        dur_note = (f"{len(measured)} of {n} trials with a measured duration (median {np.median(measured):.2f} s); "
                    f"{100 * long_frac:.0f}% last until {window_end:.1f} s after the event")
    else:
        long_frac, dur_ok = np.nan, True
        dur_note = (f"{len(measured)} of {n} trials with a measured duration: fixed-length trials as documented")
    f1_ok = n_shared == 0
    return {"class_events": int(n), "left": int(sum(1 for c in cls_all if c[2] == "left_hand")),
            "right": int(sum(1 for c in cls_all if c[2] == "right_hand")), "event_source": ";".join(sorted(sources)),
            "F1_shared_onsets": int(n_shared), "F1": bool(f1_ok),
            "count_range": rng, "count_ok": count_ok,
            "duration_measured_fraction": frac_measured, "duration_median_s": float(np.median(measured)) if len(measured) else None,
            "duration_long_fraction": None if not np.isfinite(long_frac) else float(long_frac),
            "window_end_s": window_end, "duration_ok": bool(dur_ok), "duration_note": dur_note,
            "event_audit_ok": bool(f1_ok and count_ok is not False)}


# =============================================================================================
# 2. Data-environment check (plan 3.2)
# =============================================================================================
def _subject_setup(name, ds, sub):
    """Channels of one subject (read once), canonical order, paradigm and channel permutation, as every build."""
    from data_io import resolve_dataset_channels, _channel_permutation
    raws = read_raws(ds, sub)
    first_raw = next(iter(raws.values()))[0][1]
    avail = eeg_channels(first_raw)
    canonical, matched, _ = resolve_dataset_channels(avail, CONFIG.get("CHANNEL_MODE", "sensorimotor_21"))
    paradigm = make_paradigm(matched)
    ch_perm = _channel_permutation(paradigm, ds, sub, canonical, avail, matched)
    return raws, avail, canonical, matched, paradigm, ch_perm


def env_check(man):
    """Rebuilds the declared subjects of Weibo2014 and Brandl2020 and compares them with the v4.2 checkpoints."""
    from data_io import _find_dataset_checkpoint, _read_npz_pack, ensure_microvolt_scale, _format_subject_group_id
    v = V()["env_check"]
    tol = float(v["max_abs_diff_sd"])
    rows = []
    with _DownloadEnv():
        for name, subs in v["datasets"].items():
            path, ref_ch = _find_dataset_checkpoint(name, ds_cfg(name))
            if path is None:
                # a setup step left out (README step 2), not a difference in the data: an error, so the next run retries
                row = {"Dataset": name, "Subject": None, "Status": "ERROR",
                       "Reason": "the v4.2 checkpoint is not in data/checkpoints (README step 2 moves it there from the "
                                 "v4.3 folder)"}
                rows.append(row)
                _log(f"data-environment check {name}: {row['Status']} {row['Reason']}")
                continue
            X_ref, y_ref, g_ref, _ = _read_npz_pack(path, name)
            ds = _instantiate(name)
            for sub in subs:
                before = snapshot()
                try:
                    check_space(name)
                    _, avail, canonical, matched, paradigm, ch_perm = _subject_setup(name, ds, sub)
                    res, reason = subject_arrays(paradigm, ds, sub, ch_perm, name)
                    gid = _format_subject_group_id(name, sub)
                    m = np.asarray(g_ref) == gid
                    row = {"Dataset": name, "Subject": int(sub), "Reference": os.path.basename(path),
                           "Trials_Ref": int(m.sum()), "Channels_Ref": len(ref_ch), "Samples_Ref": int(X_ref.shape[2])}
                    if res is None:
                        row.update({"Status": "FAILED", "Reason": f"no epochs ({reason})"})
                    else:
                        Xn = ensure_microvolt_scale(res["X"])
                        xr = np.asarray(X_ref[m])
                        row.update({"Trials_New": int(len(Xn)), "Channels_New": len(canonical),
                                    "Samples_New": int(Xn.shape[2])})
                        same_layout = (list(canonical) == list(ref_ch) and len(Xn) == len(xr)
                                       and Xn.shape[2] >= xr.shape[2] and np.array_equal(np.asarray(res["y"]), np.asarray(y_ref)[m]))
                        if not same_layout:
                            row.update({"Status": "FAILED", "Reason": "channels, trial count, labels or length differ"})
                        else:
                            xn = Xn[:, :, :xr.shape[2]]
                            diff = float(np.max(np.abs(xn.astype(np.float64) - xr.astype(np.float64))))
                            sd = float(np.std(xr.astype(np.float64)))
                            row.update({"Max_Abs_Diff_uV": diff, "SD_Ref_uV": sd, "Max_Abs_Diff_over_SD": diff / sd if sd > 0 else np.nan})
                            if diff == 0.0:
                                row.update({"Status": "identical", "Reason": ""})
                            elif sd > 0 and diff <= tol * sd:
                                row.update({"Status": "equal within tolerance", "Reason": f"<= {tol:g} x SD"})
                            else:
                                row.update({"Status": "FAILED", "Reason": f"largest difference above {tol:g} x SD"})
                except DiskSpaceLow:
                    raise
                except Exception as ex:
                    logger.warning(traceback.format_exc())
                    _log_traceback(f"data-environment check {name} subject {sub}")
                    row = {"Dataset": name, "Subject": int(sub), "Status": "ERROR",
                           "Reason": f"{_err_text(ex)[:400]}{_dependency_hint(str(ex))}"}
                finally:
                    freed = delete_files(new_files(before))
                rows.append(row)
                _log(f"data-environment check {name} S{sub}: {row['Status']} {row.get('Reason', '')}"
                     + (f" (largest difference {row['Max_Abs_Diff_uV']:.3g} uV)" if "Max_Abs_Diff_uV" in row else ""))
            del ds
            gc.collect()
    errors = [r for r in rows if r["Status"] == "ERROR"]
    failed = [r for r in rows if r["Status"] == "FAILED"]
    status = "passed" if rows and not errors and not failed else ("error" if errors and not failed else "failed")
    man["env_check"] = {"status": status, "rows": rows, "checked": _now(), "fingerprint": env_fingerprint(environment())}
    try:
        import pandas as pd
        from stages import save_table
        save_table(pd.DataFrame(rows), "V44_env_check")
    except Exception:
        pass
    return status


# =============================================================================================
# 3. Discovery (plan 3.3)
# =============================================================================================
def discover():
    """Returns (primary, discovered, stress, search_note): the declared candidates and the further datasets MOABB's
    dataset_search finds at the pinned commit (imagery, both hand events, >= 10 subjects)."""
    v = V()
    declared = set(v["primary"]) | set(v["stress"]) | set(v["declared_exclusions"])
    used_norm = [_norm(n) for n in v["used"]]
    try:
        from moabb.datasets.utils import dataset_search
        found = dataset_search(paradigm="imagery", events=["left_hand", "right_hand"], has_all_events=True,
                               min_subjects=int(v["rules"]["min_subjects"]))
    except Exception as e:
        return list(v["primary"]), [], list(v["stress"]), f"MOABB dataset search not available ({type(e).__name__}: {e})"
    used_codes = set()
    for n in v["used"]:
        try:
            used_codes.add(_norm(_instantiate(n).code))
        except Exception:
            pass
    extra, skipped = [], []
    for ds in found:
        cls = type(ds).__name__
        n, c = _norm(cls), _norm(getattr(ds, "code", ""))
        if cls in declared or "fake" in n or cls in extra:
            continue
        if any(n.startswith(u) for u in used_norm) or (c and any(c == k or c.startswith(k) for k in used_codes)):
            skipped.append(cls)
            continue
        extra.append(cls)
    note = (f"MOABB dataset search: {len(found)} datasets; further candidates: {', '.join(extra) if extra else 'none'}; "
            f"left out as already used or aliases: {', '.join(sorted(set(skipped))) if skipped else 'none'}")
    return list(v["primary"]), extra, list(v["stress"]), note


# =============================================================================================
# Manifest
# =============================================================================================
def manifest_path():
    return PATHS["v44_manifest"]


def load_manifest():
    return _load_json(manifest_path(), None)


def manifest_hash(man):
    """Hash of what the evaluation depends on: per candidate its status, stratum, reason, included subjects and
    checkpoint SHA-256 (timestamps and timings are left out)."""
    core = {"datasets": {}}
    for name, e in sorted(man.get("datasets", {}).items()):
        core["datasets"][name] = {k: e.get(k) for k in ("status", "stratum", "reason", "subjects_included",
                                                        "checkpoint_sha256")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


FINAL = ("included", "excluded")


def write_manifest(man):
    ds = man.get("datasets", {})
    man["included_primary"] = [n for n, e in ds.items() if e.get("status") == "included" and e.get("stratum") == "primary"]
    man["included_stress"] = [n for n, e in ds.items() if e.get("status") == "included" and e.get("stratum") == "stress"]
    man["complete"] = bool(ds) and all(e.get("status") in FINAL for e in ds.values()) and \
        man.get("env_check", {}).get("status") in ("passed", "not run (smoke test)")
    man["manifest_hash"] = manifest_hash(man)
    man["updated"] = _now()
    _atomic_json(manifest_path(), man)
    return man


def _entry(man, name, role):
    e = man["datasets"].setdefault(name, {"status": "pending", "stage": "", "reason": "", "role": role})
    e.setdefault("role", role)
    return e


def locked_reference_manifest():
    """The manifest the locked v4.4.0 analysis used (reference/v4.4.0), or None. Its content must give its hash."""
    p = os.path.join(LOCKED_REFERENCE, "v44_manifest.json")
    m = _load_json(p, None)
    if m is None:
        return None
    if manifest_hash(m) != m.get("manifest_hash"):
        raise RuntimeError(f"{p}: its content does not give its recorded manifest hash; restore it from the v4.4.2 zip")
    return m


_INITIAL_ENTRY_KEYS = ("status", "stage", "reason", "role")


def _build_trace(man, name):
    """What an earlier build of this dataset left (empty list = none): manifest fields beyond the initial ones, subject
    records in its staging status file, subject files in its staging folder."""
    trace = []
    e = man.get("datasets", {}).get(name) or {}
    if e.get("status") in FINAL:
        trace.append(f"manifest status '{e.get('status')}'")
    if e.get("checkpoint_sha256"):
        trace.append(f"checkpoint SHA-256 {str(e['checkpoint_sha256'])[:8]}...")
    other = sorted(k for k, v in e.items() if k not in _INITIAL_ENTRY_KEYS and v not in (None, "", [], {}))
    if other:
        trace.append("manifest fields " + ", ".join(other[:6]) + (" ..." if len(other) > 6 else ""))
    cand = Cand(name)
    if cand.state.get("subjects"):
        trace.append(f"{len(cand.state['subjects'])} subject record(s) in {os.path.relpath(cand.status_path, config.PROJECT_ROOT)}")
    if os.path.isdir(cand.dir) and any(f.endswith(".npz") for f in os.listdir(cand.dir)):
        trace.append("subject files in " + os.path.relpath(cand.dir, config.PROJECT_ROOT))
    return trace


def locked_manifest_copy_path():
    return os.path.join(os.path.dirname(manifest_path()), "v44_manifest_v440.json")


def correction_gate(man):
    """4.4.3 (technical fix, plan section 10): decides, BEFORE the build changes data/v44_manifest.json, how each
    declared correction (CORRECTIONS) applies to the manifest as it was found. Returns (ok, {dataset: kind}):
      'recorded'  the manifest already records the correction (started, done or not needed): nothing to decide;
      'locked'    the manifest is the one of the locked v4.4.0 analysis (its content gives the locked hash) and holds the
                  locked build of the dataset: the correction starts; data/v44_manifest_v440.json is kept now, a byte
                  copy of the file as found;
      'fresh'     no earlier build of the dataset in this manifest or its staging folder: it is built from the deposit
                  with the corrected code, and the manifest records that no correction was needed.
    Any other state (an earlier build of the dataset in a manifest that is not the locked one, e.g. one left by a draft)
    stops the build with an explicit message (ok False); nothing is written. Before 4.4.3 such a state was passed over
    without a word and data/v44_manifest_v440.json was not written."""
    plan = {}
    recorded = {c.get("dataset") for c in man.get("corrections", [])}
    for name, c in CORRECTIONS.items():
        if name in recorded:
            plan[name] = "recorded"
            continue
        trace = _build_trace(man, name)
        if not trace:
            plan[name] = "fresh"
            continue
        try:
            ref = locked_reference_manifest()
        except RuntimeError as ex:
            _log(f"STOP: {ex}")
            return False, plan
        if ref is None or ref.get("manifest_hash") != c["locked_manifest"]:
            _log(f"STOP: {name} has an earlier build in data/v44_manifest.json, but reference/v4.4.0/v44_manifest.json is "
                 f"missing or is not the locked manifest {c['locked_manifest']}, so the declared correction cannot be "
                 "checked. Restore the reference folder from the release zip. Nothing was changed.")
            return False, plan
        r = ref.get("datasets", {}).get(name, {})
        recorded_hash, content_hash = man.get("manifest_hash"), manifest_hash(man)
        if recorded_hash == content_hash == c["locked_manifest"] and e_sha(man, name) == r.get("checkpoint_sha256"):
            keep = locked_manifest_copy_path()
            if not os.path.exists(keep):
                shutil.copy2(manifest_path(), keep)
            kept = _load_json(keep, {})
            if manifest_hash(kept) != c["locked_manifest"]:
                _log(f"STOP: data/v44_manifest_v440.json exists but is not the locked manifest {c['locked_manifest']} "
                     f"(its content gives {manifest_hash(kept)}). Move it away and run again. Nothing else was changed.")
                return False, plan
            plan[name] = "locked"
            continue
        _log("STOP: data/v44_manifest.json is not the manifest of the locked v4.4.0 analysis and does not record the "
             f"declared correction of {name} ({c['release']}).")
        _log(f"  {'locked manifest':<22}{c['locked_manifest']} (reference/v4.4.0/v44_manifest.json)")
        _log(f"  {'this manifest':<22}recorded hash {recorded_hash}, its content gives {content_hash}")
        _log(f"  {name + ' checkpoint':<22}here {str(e_sha(man, name))[:12]}, locked {str(r.get('checkpoint_sha256'))[:12]}")
        _log(f"  {'earlier build traces':<22}{'; '.join(trace)}")
        _log("  The build cannot tell whether this is the locked build, a corrected one or one left by a draft release.")
        _log("  To correct the locked build: copy reference/v4.4.0/v44_manifest.json to data/v44_manifest.json (it is the")
        _log("  file the locked analysis used; results/logs/v44_manifest.json of the 4.4.0 results zip is the same file),")
        _log(f"  then run the same command again. Nothing was changed by this run.")
        return False, plan
    return True, plan


def e_sha(man, name):
    return (man.get("datasets", {}).get(name) or {}).get("checkpoint_sha256")


def start_corrections(man, plan):
    """Declared corrections (CORRECTIONS, plan section 10), as decided by correction_gate before the manifest was
    changed. 'locked': moves the locked checkpoint to data/checkpoints/locked_v440/ (the rebuilt checkpoint has the same
    file name), resets the dataset's subjects and records the correction in the manifest. 'fresh': records that no
    correction was needed (4.4.3). A later run never starts either again."""
    ref = None
    for name, kind in plan.items():
        c = CORRECTIONS[name]
        if kind == "fresh":
            if name not in man.get("datasets", {}):
                continue                     # not a candidate of this build: nothing to record
            man.setdefault("corrections", []).append({
                "dataset": name, "release": CODE_RELEASE, "status": "not needed", "decided": _now(),
                "reason": f"no earlier build of {name} in this manifest: built from the deposit with the corrected build "
                          f"code (the correction {c['release']} applies to the locked v4.4.0 build only)"})
            write_manifest(man)
            _log(f"{name}: no earlier build in this manifest - built from the deposit with the corrected code; the "
                 f"declared correction {c['release']} is recorded as not needed")
            continue
        if kind != "locked":
            continue
        ref = ref or locked_reference_manifest()
        r = ref["datasets"][name]
        e = man["datasets"][name]
        old = os.path.join(PATHS["checkpoints"], str(r.get("checkpoint")))
        kept = os.path.join(PATHS["checkpoints"], "locked_v440", os.path.basename(old))
        if os.path.isfile(old) and _sha256(old) == r["checkpoint_sha256"]:
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            if os.path.exists(kept) and _sha256(kept) == r["checkpoint_sha256"]:
                os.remove(old)
            else:
                os.replace(old, kept)
        cand = Cand(name)
        cand.state["subjects"] = {}
        cand.save()
        for f in (os.listdir(cand.dir) if os.path.isdir(cand.dir) else []):
            if f.endswith(".npz"):
                os.remove(os.path.join(cand.dir, f))
        man.setdefault("corrections", []).append({
            "dataset": name, "release": c["release"], "reason": c["reason"], "status": "started", "started": _now(),
            "locked_manifest": c["locked_manifest"], "locked_checkpoint": r.get("checkpoint"),
            "locked_checkpoint_sha256": r["checkpoint_sha256"],
            "locked_checkpoint_kept": os.path.relpath(kept, PATHS["checkpoints"]) if os.path.exists(kept) else None,
            "locked_manifest_kept": os.path.basename(locked_manifest_copy_path()),
            "locked_subjects_included": r.get("subjects_included"), "locked_subjects_excluded": r.get("subjects_excluded"),
            "locked_trials": r.get("trials")})
        e.update({"status": "pending", "stage": "build", "error": ""})
        write_manifest(man)
        _log(f"{name}: declared correction {c['release']} started (plan section 10): {c['reason']}. The locked checkpoint "
             f"is kept in data/checkpoints/locked_v440 and the locked manifest in data/v44_manifest_v440.json; every "
             "subject is rebuilt from a checked copy")


def finish_correction(man, name):
    """Records the result of a started correction once the dataset is final again."""
    e = man["datasets"].get(name, {})
    for c in man.get("corrections", []):
        if c.get("dataset") == name and c.get("status") == "started" and e.get("status") in FINAL:
            c.update({"status": "done", "finished": _now(), "result_status": e.get("status"),
                      "checkpoint": e.get("checkpoint"), "checkpoint_sha256": e.get("checkpoint_sha256"),
                      "subjects_included": e.get("subjects_included"), "subjects_excluded": e.get("subjects_excluded"),
                      "trials": e.get("trials")})
            _log(f"{name}: declared correction done - {e.get('status')}, {len(e.get('subjects_included') or [])} "
                 f"subjects, {e.get('trials')} trials (locked build: {len(c.get('locked_subjects_included') or [])} "
                 f"subjects, {c.get('locked_trials')} trials)")


# =============================================================================================
# 4. Per candidate: metadata, probe, build, assemble
# =============================================================================================
def _metadata(name, e):
    """Step 1 of plan 3.4. Returns True if the candidate goes on to the probe."""
    v = V()
    try:
        ds = _instantiate(name)
    except Exception as ex:
        e.update({"status": "excluded", "stage": "metadata",
                  "reason": f"not available in the installed MOABB ({type(ex).__name__}: {str(ex)[:200]})"})
        return False
    ev = getattr(ds, "event_id", {}) or {}
    par = str(getattr(ds, "paradigm", ""))
    n_sub = len(getattr(ds, "subject_list", []))
    e.update({"moabb_code": getattr(ds, "code", ""), "n_subjects_moabb": n_sub, "interval": list(getattr(ds, "interval", [])),
              "events": sorted(ev)})
    problems = []
    if "imagery" not in par:
        problems.append(f"paradigm '{par}'")
    if not ("left_hand" in ev and "right_hand" in ev):
        problems.append("no left- and right-hand events")
    if n_sub < int(v["rules"]["min_subjects"]):
        problems.append(f"{n_sub} subjects (< {v['rules']['min_subjects']})")
    if problems:
        e.update({"status": "excluded", "stage": "metadata", "reason": "; ".join(problems)})
        return False
    return True


def _probe_attempt(name, cand, e):
    v = V()
    ds = _instantiate(name)
    subjects = list(ds.subject_list)
    sub = subjects[0]
    st = cand.state
    raws, avail, canonical, matched, paradigm, ch_perm = _subject_setup(name, ds, sub)
    grid = grid_channels(avail)
    core = [c for c in v["rules"]["core_channels"] if c in grid]
    st.update({"subjects_all": [int(x) if str(x).isdigit() else x for x in subjects], "raw_eeg_channels": len(avail),
               "grid_channels": grid, "probe_subject": sub})
    e.update({"probe_subject": sub, "raw_eeg_channels": len(avail), "n_grid_channels": len(grid), "grid_channels": grid})
    if len(grid) < int(v["rules"]["min_grid_channels"]) or len(core) < len(v["rules"]["core_channels"]):
        missing = [c for c in v["rules"]["core_channels"] if c not in grid]
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"{len(grid)} of the 21 grid channels (rule: >= {v['rules']['min_grid_channels']} with C3, Cz, C4)"
                            + (f"; missing {', '.join(missing)}" if missing else "")
                            + f"; channel names start with {', '.join(map(str, avail[:6]))}"})
        return "excluded"
    session_runs = next(iter(raws.values()))
    aud = audits_from_raws(name, ds, session_runs)
    e["audit"] = aud
    del raws
    gc.collect()
    st.update({"canonical_ch": list(canonical), "matched_raw_ch": list(matched), "ch_perm": ch_perm})
    status = process_subject(cand, ds, paradigm, sub)
    n_tr = cand.sub_state(sub).get("trials", 0)
    st["probe_done"] = True
    st["probe_trials"] = n_tr
    e["probe_trials"] = n_tr
    if status != "ok" or n_tr < int(v["rules"]["min_trials"]):
        e.update({"status": "excluded", "stage": "probe",
                  "reason": f"first subject ({sub}) has {n_tr} left/right trials in its first session (< {v['rules']['min_trials']})"})
        return "excluded"
    # stratum (plan 3.4 steps 3, 4 and 6)
    notes = []
    if not aud["F1"]:
        notes.append(f"event audit: {aud['F1_shared_onsets']} class events share an onset")
    if aud["count_ok"] is False:
        notes.append(f"event audit: {aud['class_events']} left/right events in session 1, outside {aud['count_range'][0]}-"
                     f"{aud['count_range'][1]}")
    if not aud["duration_ok"]:
        notes.append(f"trial-duration rule: {aud['duration_note']}")
    if e.get("role") == "stress":
        e["stratum"] = "stress"
        e["stratum_reason"] = "declared stress candidate (population)"
    elif notes:
        e["stratum"] = "stress"
        e["stratum_reason"] = "; ".join(notes)
    else:
        e["stratum"] = "primary"
        e["stratum_reason"] = "meets the probe rules and audits"
    return "ok"


def probe(name, man):
    v = V()
    cand = Cand(name)
    e = man["datasets"][name]
    st = cand.state
    if st.get("probe_done"):
        return "ok"
    if st.get("probe_failed_runs") and st.get("probe_failed_release") != CODE_RELEASE:
        st.setdefault("probe_failed_history", []).append({"release": st.get("probe_failed_release"),
                                                         "runs": st["probe_failed_runs"],
                                                         "last_error": str(st.get("probe_last_error", ""))[:300]})
        _log(f"{name}: {st['probe_failed_runs']} failing probe run(s) under code release {st.get('probe_failed_release')} "
             f"are kept for the record but not counted (the build code changed in {CODE_RELEASE})")
        st["probe_failed_runs"] = 0
    if name in STORE_CHECK:
        check_space(name, st)
        store_check(name, _instantiate(name))
    last_err = ""
    for attempt in range(1, int(v["rules"]["attempts_per_run"]) + 1):
        before = snapshot()
        try:
            check_space(name, st)
            _log(f"{name}: probe (first subject: channels, events, trial count){'' if attempt == 1 else f' - attempt {attempt}'}")
            with _DownloadEnv():
                res = _probe_attempt(name, cand, e)
            freed = handle_downloads(name, st, new_files(before), "the first subject", before)
            if freed > 0.05:
                _log(f"{name}: deleted {freed:.2f} GB of downloads")
            cand.save()
            if res == "excluded":
                delete_kept(name, st)
                cand.cleanup()
                _log(f"{name}: excluded - {e['reason']}")
            else:
                a = e.get("audit", {})
                _log(f"{name}: probe ok - {e.get('n_grid_channels')} grid channels, first subject {e.get('probe_trials')} trials; "
                     f"{a.get('class_events')} class events ({a.get('event_source')}); {a.get('duration_note')} -> "
                     f"{e.get('stratum')} ({e.get('stratum_reason')})")
            write_manifest(man)
            return res
        except (DiskSpaceLow, StoreIncomplete, AuditFailed):
            cand.save()
            raise
        except Exception as ex:
            last_err = _err_text(ex)
            logger.warning(traceback.format_exc())
            _log_traceback(f"{name} probe attempt {attempt}")
            _log(f"{name}: probe attempt {attempt} FAILED - {last_err[:900]}{_dependency_hint(last_err)}")
            handle_downloads(name, st, new_files(before), "a failed attempt", before)
            cand.save()
            if attempt < int(v["rules"]["attempts_per_run"]):
                time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
    st["probe_failed_runs"] = int(st.get("probe_failed_runs", 0)) + 1
    st["probe_failed_release"] = CODE_RELEASE
    st["probe_last_error"] = last_err[:1000]
    cand.save()
    if st["probe_failed_runs"] >= int(v["rules"]["failed_runs_to_exclude"]):
        e.update({"status": "excluded", "stage": "probe", "error": "",
                  "reason": f"build failed: the first subject could not be loaded in {st['probe_failed_runs']} runs "
                            f"({v['rules']['attempts_per_run']} attempts each); last error: {last_err[:300]}"})
        delete_kept(name, st)
        cand.cleanup()
        _log(f"{name}: excluded - {e['reason']}")
    else:
        e.update({"status": "error", "stage": "probe", "error": last_err[:1000]})
        _log(f"{name}: probe failed in this run; it is tried again in the next run (after a second failing run the "
             "candidate is excluded as 'build failed')")
    write_manifest(man)
    return "error"


def build(name, man):
    v = V()
    cand = Cand(name)
    e = man["datasets"][name]
    st = cand.state
    try:
        ds = _instantiate(name)
    except Exception as ex:
        e.update({"status": "error", "stage": "build", "error": f"{type(ex).__name__}: {ex}"})
        write_manifest(man)
        return False
    subjects = list(ds.subject_list)
    n_max = RUNTIME.get("max_subjects_per_dataset")
    if n_max:
        subjects = subjects[:int(n_max)]
    paradigm = make_paradigm(st["matched_raw_ch"])
    pending = [x for x in subjects if cand.sub_state(x)["status"] not in ("ok", "excluded", "failed")]
    _log(f"{name}: building {len(pending)} of {len(subjects)} subjects"
         + (" (one set of files for all subjects, kept until the last one and deleted then)" if keep_mode(name, st) else
            f" (about {v['gb_per_subject'].get(name, 1.5):.2f} GB download each, deleted after each subject)"))
    if name in STORE_CHECK and pending:
        check_space(name, st)
        store_check(name, ds)
    n_done, times = 0, []       # times: minutes per subject, without a subject that fetched the shared files
    for sub in pending:
        check_space(name, st)
        ss = cand.sub_state(sub)
        t0 = time.perf_counter()
        shared_dl = False
        for tries in (1, 2):
            ss["attempts"] = int(ss.get("attempts", 0)) + 1
            before = snapshot()
            try:
                with _DownloadEnv():
                    process_subject(cand, ds, paradigm, sub)
                created = new_files(before)
                shared_dl = _new_data_gb(created, before) > AUTO_KEEP_MIN_GB
                handle_downloads(name, st, created, f"subject {sub}", before)
                shared_dl = shared_dl and keep_mode(name, st)
                break
            except (DiskSpaceLow, StoreIncomplete, AuditFailed):
                ss["attempts"] = max(0, int(ss.get("attempts", 1)) - 1)
                cand.save()
                raise
            except Exception as ex:
                handle_downloads(name, st, new_files(before), f"a failed attempt of subject {sub}", before)
                err = _err_text(ex)
                ss.update({"status": "error", "reason": err[:500]})
                logger.warning(f"{name} subject {sub}: {traceback.format_exc()}")
                _log_traceback(f"{name} subject {sub}")
                if tries == 1 and _retryable(err):
                    _log(f"{name} subject {sub}: {err[:160]} - retrying in {RETRY_SLEEP_S} s")
                    time.sleep(RETRY_SLEEP_S if not RUNTIME.get("smoke") else 0)
                    continue
                if ss["attempts"] >= MAX_ATTEMPTS or not _retryable(err):
                    ss.update({"status": "failed", "trials": 0, "reason": f"build failed: {err[:300]}"})
                _log(f"{name} subject {sub}: FAILED - {err[:300]}{_dependency_hint(err)}")
                break
        cand.save()
        gc.collect()
        n_done += 1
        done = sum(1 for x in st["subjects"].values() if x["status"] in ("ok", "excluded", "failed"))
        minutes = (time.perf_counter() - t0) / 60
        if not shared_dl:
            times.append(minutes)
        left = len(pending) - n_done
        if not left:
            eta = "last subject of this dataset"
        elif times:
            eta = f"about {left * sum(times) / len(times):.0f} min left for this dataset"
        else:
            eta = "this subject included the download of the shared files; time left shown after the next subject"
        _log(f"{name} S{sub}: {ss.get('status')}, {ss.get('trials', 0)} trials ({minutes:.1f} min) | "
             f"{done}/{len(subjects)} subjects | {eta} | {free_gb():.0f} GB free")
    unresolved = [x for x in subjects if cand.sub_state(x)["status"] not in ("ok", "excluded", "failed")]
    if unresolved:
        e.update({"status": "pending", "stage": "build",
                  "error": f"{len(unresolved)} subject(s) not built yet (network or memory error); run the same command again"})
        write_manifest(man)
        return False
    assemble(name, cand, e, subjects)
    finish_correction(man, name)
    freed = delete_kept(name, st)
    if freed > 0.05:
        _log(f"{name}: deleted {freed:.1f} GB of downloads")
    del ds
    gc.collect()
    write_manifest(man)
    return True


def assemble(name, cand, e, subjects):
    """Subject and dataset rules, checkpoint file, manifest entry (plan 3.4 step 5)."""
    from data_io import ensure_microvolt_scale, _format_subject_group_id, write_dataset_checkpoint
    v = V()
    min_trials, min_subj = int(v["rules"]["min_trials"]), int(v["rules"]["min_subjects"])
    st = cand.state
    subs = [str(s) for s in subjects if str(s) in st["subjects"]]
    incl, excl = [], []
    for s in subs:
        x = st["subjects"][s]
        cc = x.get("class_counts", [0, 0])
        if x["status"] == "ok" and int(x.get("trials", 0)) >= min_trials and min(cc) > 0:
            incl.append(s)
        else:
            excl.append({"subject": s, "trials": int(x.get("trials", 0)),
                         "reason": x.get("reason") or f"{x.get('trials', 0)} left/right trials (< {min_trials})"})
    base = {"subjects_built": sum(1 for s in subs if st["subjects"][s]["status"] == "ok"), "subjects_excluded": excl,
            "canonical_channels": st.get("canonical_ch")}
    file_audit = {s: st["subjects"][s]["audit"] for s in subs if st["subjects"][s].get("audit")}
    if file_audit:      # 4.4.2, STORE_CHECK datasets: what was checked for every subject (kept after the staging goes)
        base["file_audit"] = file_audit
    if len(incl) < min_subj:
        e.update({**base, "status": "excluded", "stage": "build", "subjects_included": [],
                  "reason": f"{len(incl)} subjects with >= {min_trials} left/right trials and both classes (< {min_subj})"})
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
    path = write_dataset_checkpoint(name, ds_cfg(name), st["canonical_ch"], X_all, y_all, groups_all)
    per = np.array([int(st["subjects"][s]["trials"]) for s in incl])
    sessions = sorted({str(x) for s in incl for x in st["subjects"][s].get("sessions", [])})
    e.update({**base, "status": "included", "stage": "assembled", "reason": "meets all rules", "error": "",
              "subjects_included": [int(s) if str(s).isdigit() else s for s in incl],
              "n_subjects_included": len(incl), "trials": int(len(y_all)), "trials_per_subject_min": int(per.min()),
              "trials_per_subject_median": float(np.median(per)), "trials_per_subject_max": int(per.max()),
              "class1_fraction": float(np.mean(y_all == 1)), "samples": int(min_t), "n_channels": len(st["canonical_ch"]),
              "sessions_used": sessions, "checkpoint": os.path.basename(path), "checkpoint_sha256": _sha256(path),
              "built": _now()})
    del X_list, X_all
    gc.collect()
    cand.cleanup()
    _log(f"{name}: included ({e.get('stratum')}) - {len(incl)} subjects, {len(y_all)} trials, "
         f"{len(st['canonical_ch'])} channels -> {os.path.basename(path)}")


# =============================================================================================
# Main entry (--v44-build)
# =============================================================================================
def init_manifest():
    v = V()
    return {"version": config.VERSION, "code_release": CODE_RELEASE, "created": _now(),
            "plan_hash": config.v44_plan_hash(), "settings_hash": config.get_v44_settings_hash(),
            "pinned_commit": v["moabb_commit"], "rules": v["rules"], "datasets": {},
            "env_check": {"status": "pending"}}


def prepare_pool_c(skip=None, allow_other_moabb=False, recheck_env=False):
    """Steps 1-5. Returns (manifest, exit code): 0 complete, 1 something left to do (run again), 2 stopped by a rule."""
    smoke = bool(RUNTIME.get("smoke"))
    env = environment()
    ok_env, env_rows = environment_check(env)
    _log("=" * 90)
    _log(f"ProjectEEG {config.VERSION} pool c build (code release {CODE_RELEASE}) - {'SMOKE TEST (stand-in data)' if smoke else 'data environment'}")
    for what, req, found, ok in env_rows:
        _log(f"  {what:<12} required {req} | found {found} | {'ok' if ok else 'DIFFERENT'}")
    if not ok_env and not smoke:
        if allow_other_moabb:
            _log("  continuing with a different MOABB/MNE (--allow-other-moabb): this is a declared deviation and is "
                 "recorded in the manifest")
        else:
            _log("STOP: the data environment does not match the plan (section 3.1). Install it with:")
            _log("  " + install_hint())
            return None, 2
    fz_ok, fz_rows = config.v44_frozen_check()
    plan_rows = [r for r in fz_rows if r[0] in ("docs/CONFIRMATORY_PLAN_V44.md", "CONFIG['V44']")]
    if not smoke and any(a != b for _, a, b in plan_rows):
        for n, a, b in plan_rows:
            _log(f"  {n}: frozen {a}, found {b}")
        _log("STOP: the v4.4 plan or its settings differ from the frozen version; restore them from the v4.4 zip.")
        return None, 2
    man = load_manifest() or init_manifest()
    # 4.4.3: the declared corrections are decided on the manifest as found, before anything changes it
    corr_plan = {}
    if not smoke:
        ok_corr, corr_plan = correction_gate(man)
        if not ok_corr:
            return None, 2
    man["environment"] = env
    man["environment_ok"] = bool(ok_env)
    if not ok_env and allow_other_moabb:
        man.setdefault("deviations", []).append({"time": _now(), "what": "data environment differs from plan 3.1",
                                                 "rows": env_rows})
    if man.get("plan_hash") != config.v44_plan_hash() and not smoke:
        _log("STOP: data/v44_manifest.json was started with another plan; it cannot be continued.")
        return man, 2
    # 2. data-environment check
    if smoke:
        man["env_check"] = {"status": "not run (smoke test)", "rows": []}
    else:
        due, why = env_check_due(man, env_fingerprint(env), recheck_env)
        _log(f"data-environment check (plan 3.2): {why}")
        if due and man.get("env_check", {}).get("status") == "passed":
            man.setdefault("env_check_history", []).append(man["env_check"])     # the earlier passed record is kept
            man["env_check"] = {"status": "pending", "reason": why}
    if not smoke and man.get("env_check", {}).get("status") != "passed":
        _log("data-environment check (plan 3.2): rebuilding subjects 1-2 of Weibo2014 and Brandl2020 ...")
        try:
            status = env_check(man)
        except DiskSpaceLow as ex:
            _log(f"STOP (disk): {ex}. Free some space and run the same command again.")
            write_manifest(man)
            return man, 1
        write_manifest(man)
        if status != "passed":
            _log(f"STOP: the data-environment check {status.upper()} (table V44_env_check.csv). No pool c data were "
                 "downloaded. Send results/logs/poolc_build.log and data/v44_manifest.json.")
            return man, (1 if status == "error" else 2)
        _log("data-environment check passed")
    # 3. discovery
    if smoke:
        primary, extra, stress, note = smoke_candidates()
    else:
        primary, extra, stress, note = discover()
    man["discovery"] = {"declared_primary": primary, "discovered": extra, "declared_stress": stress, "note": note}
    _log(note)
    for name, reason in V()["declared_exclusions"].items():
        e = _entry(man, name, "declared exclusion")
        if e.get("status") != "excluded":
            e.update({"status": "excluded", "stage": "declared", "reason": reason})
    for name, reason in (skip or {}).items():
        e = _entry(man, name, "skipped")
        e.update({"status": "excluded", "stage": "declared at run time", "reason": reason})
    order = [(n, "primary") for n in primary] + [(n, "discovered") for n in extra] + [(n, "stress") for n in stress]
    for name, role in order:
        _entry(man, name, role)
    write_manifest(man)
    # 4.4.2: declared corrections (plan section 10), started once on the locked build
    if not smoke:
        start_corrections(man, corr_plan)
    # 4. candidates, one after the other
    code = 0
    for name, role in order:
        e = man["datasets"][name]
        if e.get("status") in FINAL:
            continue
        try:
            if e.get("stage") in ("", "metadata") and not _metadata(name, e):
                _log(f"{name}: excluded - {e['reason']}")
                write_manifest(man)
                continue
            e["stage"] = "probe" if e.get("stage") in ("", "metadata") else e["stage"]
            if not Cand(name).state.get("probe_done"):
                r = probe(name, man)
                if r != "ok":
                    if r == "error":
                        code = 1
                    continue
            if not build(name, man):
                code = 1
        except DiskSpaceLow as ex:
            _log(f"STOP (disk): {ex}. Free some space (or set MNE_DATA to a drive with more space) and run the same "
                 "command again; finished subjects are kept.")
            write_manifest(man)
            return man, 1
        except StoreIncomplete as ex:
            _log(f"STOP (download): {ex}. Nothing was read from the incomplete copy. Run the same command again (only "
                 "missing files are downloaded); if it stops here again, send results/logs/poolc_build.log.")
            write_manifest(man)
            return man, 1
        except AuditFailed as ex:
            _log(f"STOP (audit): {ex}. The subject was not saved and nothing was excluded. Send results/logs/"
                 "poolc_build.log and data/v44_manifest.json.")
            write_manifest(man)
            return man, 2
    man = write_manifest(man)
    summary(man)
    if man.get("complete"):
        _log(f"pool c complete: primary {', '.join(man['included_primary']) or 'none'}; stress "
             f"{', '.join(man['included_stress']) or 'none'} (manifest {man['manifest_hash']})")
        return man, 0
    return man, (code or 1)


def summary(man):
    _log("-" * 90)
    for name, e in man.get("datasets", {}).items():
        extra = ""
        if e.get("status") == "included":
            extra = f"{e.get('n_subjects_included')} subjects, {e.get('n_grid_channels')} grid channels, stratum {e.get('stratum')}"
        _log(f"  {name:<22} {e.get('status', ''):<9} {e.get('stage', ''):<10} {extra or str(e.get('reason', ''))[:110]}")


# =============================================================================================
# Smoke test: MOABB's FakeDataset as stand-in candidates (no download)
# =============================================================================================
SMOKE_NAMES = ["FakePoolC_A", "FakePoolC_B"]


def smoke_candidates():
    return list(SMOKE_NAMES), [], [], "smoke test: two MOABB FakeDataset stand-ins"


def install_smoke_classes():
    """Registers two FakeDataset stand-ins under SMOKE_NAMES in moabb.datasets (smoke test only)."""
    import moabb.datasets as mbd
    from moabb.datasets.fake import FakeDataset
    chans = list(SENSORIMOTOR_21_CHANNELS[:13]) + ["Fz", "Pz"]
    for i, name in enumerate(SMOKE_NAMES):
        def _init(self, _i=i, _name=name, **kw):
            FakeDataset.__init__(self, event_list=("left_hand", "right_hand"), n_sessions=2, n_runs=1, n_subjects=3,
                                 code=_name, paradigm="imagery", channels=chans, seed=10 + _i)
        setattr(mbd, name, type(name, (FakeDataset,), {"__init__": _init}))
