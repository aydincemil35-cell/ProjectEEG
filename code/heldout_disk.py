"""
ProjectEEG v4.2.2 - disk handling of the held-out preparation (used by heldout.py; nothing here looks at a result).

The first v4.2 run (code release 4.2.0) left about 300 GB of MOABB downloads in the MNE data folder and the second
(4.2.1) stopped with 12 GB free. This module lets the preparation work from what is already on disk and keep the disk
almost empty while it runs:

  inventory        which datasets already have a checkpoint (.npz) and how much raw data of each is on disk
  free_final       deletes the raw data of candidates that are final (included or excluded); development datasets and
                   folders that cannot be attributed to a candidate are never touched
  attach_store     MOABB's own loaders take files that are already in the local NEMAR store (hard links, no download);
                   new files still come from the original repository ('upstream' provider)
  nemar_fetch      when the original repository refuses a download (HTTP 401/403/404/429; Weibo2014's Harvard Dataverse
                   files answered 403 on 28 October 2026), the subject's original files are fetched from MOABB's NEMAR
                   mirror: MOABB documents them as byte-identical to the upstream files, SHA-256 checked
  YangArchive      Yang2025 comes as one 65.6 GB ZIP. It is used in place: one subject's first session is extracted,
                   read and deleted at a time (CRC-checked), instead of extracting all 62 subjects x 3 sessions
  weibo_place      Weibo2014's loader expects subject_<n>.mat; it is taken from the NEMAR copy when Dataverse refuses
  before/after     per subject: stale extractions of an interrupted run are removed before reading; after the subject's
                   epochs are saved its raw files are deleted, with their hard-linked copies in the NEMAR store

MOABB 1.7.2 internals used (all wrapped, with a clear error if missing): BaseDataset._sourcedata_store,
BaseDataset._nemar_subject_ids, BaseDataset.sourcedata_path, moabb.datasets.download.{nemar_store, data_dl,
get_dataset_path, nemar_sourcedata_dl, _sourcedata_files_for_subject, _manifest_subject_files, SOURCEDATA_PROVENANCE}.
"""
import os
import re
import json
import shutil
import zipfile
import functools
from pathlib import Path

GB = 1e9

# How each candidate's raw files can be removed per subject (MOABB 1.7.2 loaders):
#   data_path  data_path(subject) returns the subject's own files (a file seen for an earlier subject is shared)
#   new_files  per-subject ZIP + extraction: every file created while the subject was read belongs to it
#   archive    one archive for all subjects (YangArchive)
# Any other candidate keeps its raw files until it is final.
RAW_POLICY = {"Stieger2021": "data_path", "Brandl2020": "data_path", "Weibo2014": "data_path",
              "GrosseWentrup2009": "data_path", "Schirrmeister2017": "data_path",
              "Forenzo2023": "new_files", "Zhou2020": "new_files", "Yang2025": "archive"}
# Extracted per-subject folders (relative to the dataset's MNE-*-data folder). A folder left by an interrupted attempt
# may be incomplete and MOABB would use it as it is, so it is deleted before every read of the subject (the ZIP is
# kept and extracted again, which checks every file's CRC).
STALE_DIRS = {"Forenzo2023": ["Subject{s:02d}"], "Zhou2020": ["S{s:02d}"]}
# Loaders that download with pooch directly and never read the NEMAR store: a store of theirs is dead weight.
STORE_NOT_READ = {"Stieger2021"}
# Loaders that can use a subject fetched from NEMAR (they read through MOABB's data_dl/data_path, or have an adapter).
NEMAR_READY = {"Brandl2020", "Forenzo2023", "Zhou2020", "Yang2025", "Weibo2014"}
# MOABB folder names that do not contain the class name.
EXTRA_TOKENS = {"GrosseWentrup2009": ["munichmi"], "PhysionetMI": ["eegbci"], "Cho2017": ["gigadb"],
                "Shin2017A": ["eegfnirs"], "BNCI2014_001": ["bnci2014001"], "Lee2019_MI": ["lee2019mi"],
                "Weibo2014": ["weibo2014"]}
NEMAR_WHOLE_TREE_MAX_GB = 20.0   # a NEMAR deposit that cannot select one subject is fetched whole only up to this size
ACCESS_ERROR = re.compile(r"(\b(401|403|404|429)\b[^\n]{0,80}(error|forbidden|unauthorized|not found|too many))|"
                          r"\bforbidden\b|\bunauthorized\b|too many requests", re.I)
# Weibo2014 (MOABB 1.7.2, Weibo2014.eeg_data_path): subject number -> start of its file name in the original archives
WEIBO_PREFIX = {1: "cl", 2: "cyy", 3: "kyf", 4: "lnn", 5: "ls", 6: "ry", 7: "wcf", 8: "wx", 9: "yyx", 10: "zd"}


def _H():
    import heldout
    return heldout


def _norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def _core(folder_name):
    n = _norm(folder_name)
    if n.startswith("mne"):
        n = n[3:]
    if n.endswith("data"):
        n = n[:-4]
    return n


def is_access_error(err):
    return bool(ACCESS_ERROR.search(str(err)))


# =============================================================================================
# Sizes and deletion
# =============================================================================================
def tree_bytes(path, seen=None):
    """Bytes under path; a hard-linked file is counted once per `seen` set."""
    seen = set() if seen is None else seen
    total = 0
    if os.path.isfile(path):
        items = [path]
    else:
        items = (os.path.join(d, f) for d, _, fs in os.walk(path) for f in fs)
    for p in items:
        try:
            s = os.stat(p)
        except OSError:
            continue
        key = (s.st_dev, s.st_ino) if s.st_ino else p
        if key in seen:
            continue
        seen.add(key)
        total += s.st_size
    return total


def disk_free_gb(path=None):
    try:
        return shutil.disk_usage(path or _H()._download_root()).free / GB
    except Exception:
        return float("inf")


def delete_paths(paths):
    """Deletes files and folders (only inside the MNE data folders). Returns GB freed, measured on the disk."""
    roots = [os.path.abspath(r) for r in _H()._mne_data_roots()]
    before = disk_free_gb()
    for p in paths:
        pa = os.path.abspath(p)
        if pa in roots or not any(pa.startswith(r + os.sep) for r in roots):
            continue
        try:
            if os.path.isdir(pa):
                shutil.rmtree(pa, ignore_errors=True)
            elif os.path.exists(pa):
                os.remove(pa)
        except Exception:
            pass
    return max(0.0, disk_free_gb() - before)


def _inode_index(folder):
    idx = {}
    for d, _, fs in os.walk(folder):
        for f in fs:
            p = os.path.join(d, f)
            try:
                s = os.stat(p)
            except OSError:
                continue
            if s.st_ino:
                idx.setdefault((s.st_dev, s.st_ino), []).append(p)
    return idx


def delete_with_twins(files, store):
    """Deletes files and, for hard-linked ones, their other links inside the dataset's NEMAR store."""
    twins = []
    linked = []
    for f in files:
        try:
            s = os.stat(f)
            if s.st_nlink > 1 and s.st_ino:
                linked.append((s.st_dev, s.st_ino))
        except OSError:
            pass
    if linked and store and os.path.isdir(store):
        idx = _inode_index(store)
        for k in linked:
            twins.extend(idx.get(k, []))
    return delete_paths(list(files) + twins)


# =============================================================================================
# Which folder belongs to which dataset
# =============================================================================================
def moabb_class(name):
    try:
        from data_io import _moabb_dataset_class
        from heldout import ds_cfg_for
        return _moabb_dataset_class(ds_cfg_for(name).get("moabb_class", name))
    except Exception:
        return None


@functools.lru_cache(maxsize=None)
def dataset_tokens(name):
    toks = {_norm(name)} | {_norm(t) for t in EXTRA_TOKENS.get(name, [])}
    try:
        ds = _H()._instantiate(name)
        if getattr(ds, "code", None):
            toks.add(_norm(ds.code))
    except Exception:
        pass
    return frozenset(t for t in toks if len(t) >= 4)


@functools.lru_cache(maxsize=None)
def nemar_ids(name):
    cls = moabb_class(name)
    nid = getattr(cls, "nemar_id", None) if cls is not None else None
    return (nid,) if nid else ()


def locate_raw(dev_names, cand_names):
    """{name: {"folders": [...], "stores": [...]}} plus the unattributed top-level folders, per MNE data folder.
    A folder belongs to a dataset if its name (without 'MNE-' and '-data') equals one of the dataset's names or is the
    beginning of one (a folder shared by subsets, e.g. MNE-guttmannflury2025-data). A NEMAR store belongs to the
    datasets that declare its NEMAR id."""
    names = list(dict.fromkeys(list(dev_names) + list(cand_names)))
    tok = {n: dataset_tokens(n) for n in names}
    nid_owner = {}
    for n in names:
        for nid in nemar_ids(n):
            nid_owner.setdefault(nid, []).append(n)
    out = {n: {"folders": [], "stores": []} for n in names}
    owners, unknown = {}, []
    for r in _H()._mne_data_roots():
        if not os.path.isdir(r):
            continue
        for entry in sorted(os.listdir(r)):
            p = os.path.join(r, entry)
            if not os.path.isdir(p):
                continue
            if entry.upper() == "NEMAR":
                for nid in sorted(os.listdir(p)):
                    sp = os.path.join(p, nid)
                    own = nid_owner.get(nid, [])
                    owners[sp] = own
                    for n in own:
                        out[n]["stores"].append(sp)
                    if not own:
                        unknown.append(sp)
                continue
            c = _core(entry)
            own = [n for n in names if any(c == t or (len(c) >= 6 and t.startswith(c)) for t in tok[n])]
            owners[p] = own
            for n in own:
                out[n]["folders"].append(p)
            if not own:
                unknown.append(p)
    return out, owners, unknown


# =============================================================================================
# Inventory and freeing finished candidates
# =============================================================================================
def _dev_checkpoint(name):
    try:
        from data_io import _locate
        path = _locate(name)[0]
        return bool(path) and os.path.exists(path)
    except Exception:
        return False


def inventory(man, cands, dev_names, log=True):
    """Prints and returns the disk inventory: for each development dataset and held-out candidate, its checkpoint and
    the raw data on disk, and what happens to it."""
    H = _H()
    loc, owners, unknown = locate_raw(dev_names, cands)
    rows = []
    for n in list(dev_names) + list(cands):
        paths = loc[n]["folders"] + loc[n]["stores"]
        raw = tree_bytes_many(paths) / GB
        if n in dev_names:
            ck = "yes" if _dev_checkpoint(n) else "NO"
            st, action = "-", ("kept (development data; tools/clean_heldout_downloads.py --development deletes it)"
                               if raw > 0.05 else "")
            role = "development"
        else:
            e = man.get("datasets", {}).get(n, {})
            st = e.get("status", "?")
            ck = "yes" if st == "included" else ("staging" if os.path.isdir(H.Candidate(n).dir) else "-")
            role = "held-out"
            if st in ("included", "excluded"):
                action = "delete now (candidate finished)" if raw > 0.05 else ""
            else:
                action = "reused, deleted subject by subject" if raw > 0.05 else "downloaded subject by subject"
        rows.append({"dataset": n, "role": role, "status": st, "checkpoint": ck, "raw_gb": raw, "action": action,
                     "paths": paths})
    unk = [(p, tree_bytes(p) / GB) for p in unknown]
    if log:
        H._log(f"disk inventory - free in {H._download_root()}: {disk_free_gb():.1f} GB")
        H._log(f"  {'Dataset':<21}{'Role':<12}{'Status':<10}{'Checkpoint':<11}{'Raw on disk':>12}  Action")
        for r in rows:
            if r["role"] == "held-out" and r["status"] == "excluded" and r["raw_gb"] <= 0.05:
                continue
            H._log(f"  {r['dataset']:<21}{r['role']:<12}{r['status']:<10}{r['checkpoint']:<11}{r['raw_gb']:>9.1f} GB  {r['action']}")
        for p, g in unk:
            if g > 0.05:
                H._log(f"  not attributed, not touched: {p} ({g:.1f} GB)")
    return rows, loc, owners


def tree_bytes_many(paths):
    seen = set()
    return sum(tree_bytes(p, seen) for p in paths)


def deletable_paths(man, cands, dev_names, loc=None, owners=None, names=None):
    """Raw-data paths whose every owner is a final held-out candidate (included/excluded), plus the NEMAR stores of
    candidates whose loader never reads them. names: restrict to folders of these candidates."""
    if loc is None:
        loc, owners, _ = locate_raw(dev_names, cands)
    ds = man.get("datasets", {})
    final = {n for n in cands if ds.get(n, {}).get("status") in ("included", "excluded")}
    out = []
    for p, own in owners.items():
        if not own or any(o in dev_names or o not in cands for o in own):
            continue
        if names is not None and not any(o in names for o in own):
            continue
        is_store = os.path.basename(os.path.dirname(p)).upper() == "NEMAR"
        if all(o in final for o in own) or (is_store and all(o in STORE_NOT_READ for o in own)):
            out.append(p)
    return out


def free_final(man, cands, dev_names, names=None, loc=None, owners=None):
    """Deletes the raw data of finished candidates (unless --keep-raw). Returns GB freed."""
    from config import RUNTIME
    if RUNTIME.get("keep_raw"):
        return 0.0
    paths = deletable_paths(man, cands, dev_names, loc, owners, names)
    if not paths:
        return 0.0
    freed = delete_paths(paths)
    for p in paths:
        _H()._log(f"  deleted {p}" + ("" if not os.path.exists(p) else " (partly: a file may be open)"))
    return freed


# =============================================================================================
# NEMAR store and mirror
# =============================================================================================
def store_dir(ds):
    nid = getattr(type(ds), "nemar_id", None)
    if not nid:
        return None
    try:
        import moabb.datasets.download as mdl
        return str(mdl.nemar_store(ds.code, nid))
    except Exception:
        return os.path.join(_H()._download_root(), "NEMAR", nid)


def attach_store(ds):
    """Loads of this dataset object take files already in its local NEMAR store (MOABB's own store lookup), while the
    download provider stays 'upstream' (nothing is prefetched from NEMAR)."""
    sd = store_dir(ds)
    if sd and os.path.isdir(os.path.join(sd, "sourcedata")):
        p = Path(sd) / "sourcedata"
        ds._sourcedata_store = lambda p=p: p
        return True
    return False


def _manifest(ds):
    import moabb.datasets.download as mdl
    p = Path(store_dir(ds)) / mdl.SOURCEDATA_PROVENANCE
    return json.loads(p.read_text(encoding="utf-8"))


def nemar_fetch(name, ds, sub, margin_gb):
    """Fetches one subject's original files from MOABB's NEMAR mirror into the local store. Returns GB fetched.
    A deposit that cannot select one subject is fetched whole only if it is small (NEMAR_WHOLE_TREE_MAX_GB) or is the
    dataset's single archive, and only if it fits on the disk."""
    import moabb.datasets.download as mdl
    H = _H()
    nid = getattr(type(ds), "nemar_id", None)
    if not nid:
        raise RuntimeError(f"{name} has no NEMAR mirror")
    store = Path(store_dir(ds))
    ids = ds._nemar_subject_ids(sub) if hasattr(ds, "_nemar_subject_ids") else sub
    try:
        include = mdl._sourcedata_files_for_subject(store, nid, ids, False)   # fetches the deposit's manifest only
    except mdl.NemarDownloadError as ex:
        if "lists no sourcedata for subject" not in str(ex):
            raise
        include = None             # the deposit labels its subjects differently: only a whole (small) copy can be used
    rec = _manifest(ds)
    entries = [f for f in (rec.get("files") or []) if isinstance(f, dict)]
    if include is None:
        wanted = [f for f in entries if f.get("file")]
        size = sum(int(f.get("size") or 0) for f in wanted) / GB
        limit = max(NEMAR_WHOLE_TREE_MAX_GB, 1.1 * H.ARCHIVE_GB.get(name, 0.0))
        if size > limit:
            raise RuntimeError(f"the NEMAR copy of {name} cannot select one subject and is {size:.0f} GB in total")
        what = "the whole NEMAR copy (it cannot select one subject)"
    else:
        names = set(mdl._manifest_subject_files(rec, ids) or [])
        wanted = [f for f in entries if f.get("file") in names]
        what = f"subject {sub} ({len(names)} files)"
    missing = [f for f in wanted if not _is_file_in(store / "sourcedata", f["file"])]
    attach_store(ds)
    if not missing:
        return 0.0
    size = sum(int(f.get("size") or 0) for f in missing) / GB
    need = size + margin_gb
    if disk_free_gb() < need:
        raise H.DiskSpaceLow(f"{name}: {disk_free_gb():.0f} GB free, about {need:.0f} GB needed to fetch {what} from NEMAR")
    H._log(f"{name}: fetching {what} from MOABB's NEMAR mirror (about {size:.1f} GB)")
    mdl.nemar_sourcedata_dl(nid, ds.code, include=include)
    attach_store(ds)
    return size


def _is_file_in(folder, name):
    p = Path(folder) / name
    return not Path(name).is_absolute() and p.is_file()


def weibo_place(ds, sub):
    """Weibo2014: puts subject_<sub>.mat where MOABB's loader looks for it, from the NEMAR copy (a .mat file whose
    name starts with the subject's prefix, directly or inside one of the original ZIP archives)."""
    import moabb.datasets.download as mdl
    base = Path(mdl.get_dataset_path("WEIBO", None)) / "MNE-weibo-2014"
    target = base / f"subject_{int(sub)}.mat"
    if target.is_file():
        return str(target)
    prefix = WEIBO_PREFIX[int(sub)]
    others = [p for s, p in WEIBO_PREFIX.items() if s != int(sub) and p.startswith(prefix) and p != prefix]
    src = Path(store_dir(ds)) / "sourcedata"
    found = []
    for d, _, fs in os.walk(src):
        for f in fs:
            p = os.path.join(d, f)
            if f.lower().endswith(".zip"):
                try:
                    with zipfile.ZipFile(p) as zf:
                        for m in zf.namelist():
                            b = m.rsplit("/", 1)[-1]
                            if b and b.startswith(prefix) and not any(b.startswith(o) for o in others):
                                found.append((p, m))
                except zipfile.BadZipFile:
                    continue
            elif f == f"subject_{int(sub)}.mat" or (f.startswith(prefix) and not any(f.startswith(o) for o in others)):
                found.append((p, None))
    if len(found) != 1:
        listing = sorted(os.path.relpath(os.path.join(d, f), src) for d, _, fs in os.walk(src) for f in fs)
        raise RuntimeError(f"Weibo2014 subject {sub}: {len(found)} files starting with '{prefix}' in the NEMAR copy "
                           f"({', '.join(str(x[1] or x[0]) for x in found[:4])}); it holds: {', '.join(listing[:12])}")
    base.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".mat.part")
    p, m = found[0]
    if m is None:
        shutil.copyfile(p, tmp)
    else:
        with zipfile.ZipFile(p) as zf, zf.open(m) as fin, open(tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout, 1 << 20)       # reading the whole member checks its CRC
    os.replace(tmp, target)
    return str(target)


# =============================================================================================
# Yang2025: one 65.6 GB archive, used in place
# =============================================================================================
class YangArchive:
    ZIP_NAME = "WBCIC_SHU_Motor_Imagery_dataset.zip"     # where MOABB 1.7.2 puts the downloaded archive
    MIN_ZIP_BYTES = 50e9

    def __init__(self, ds):
        import moabb.datasets.download as mdl
        self.ds = ds
        self.ptype = getattr(ds, "paradigm_type", "2C")
        self.base = Path(mdl.get_dataset_path("Yang2025", None)) / "MNE-yang2025-data"
        self.zip_path = self.base / self.ZIP_NAME
        self._index = None
        self.cleaned = False

    # -- the archive ------------------------------------------------------------------------------------
    def _valid(self, p):
        key = (str(p), os.path.getsize(p) if os.path.exists(p) else -1)
        if getattr(self, "_valid_key", None) == key:
            return True
        try:
            with zipfile.ZipFile(p) as zf:          # reads the central directory: a truncated file fails here
                pat = re.compile(rf"(^|/)sourcedata/{re.escape(self.ptype)} dataset/sub-\d{{3}}/")
                ok = any(pat.search(n) for n in zf.namelist())
        except (zipfile.BadZipFile, OSError):
            return False
        if ok:
            self._valid_key = (str(p), os.path.getsize(p))
        return ok

    def locate(self):
        """Path of a complete archive on disk (moved to where MOABB expects it), or None."""
        if self.zip_path.is_file() and self._valid(self.zip_path):
            return self.zip_path
        cands = []
        for folder in [self.base, Path(store_dir(self.ds) or self.base)]:
            if folder.is_dir():
                for d, _, fs in os.walk(folder):
                    for f in fs:
                        p = Path(d) / f
                        try:
                            if p.stat().st_size >= self.MIN_ZIP_BYTES:
                                cands.append(p)
                        except OSError:
                            pass
        for p in sorted(cands, key=lambda q: -q.stat().st_size):
            if self._valid(p):
                self.base.mkdir(parents=True, exist_ok=True)
                os.replace(p, self.zip_path)
                _H()._log(f"Yang2025: using the archive already on disk ({p})")
                return self.zip_path
        return None

    def clean_stale(self):
        """Deletes everything in MNE-yang2025-data except the archive (a partial extraction of an interrupted run
        cannot be trusted; subjects are extracted again from the archive, CRC-checked)."""
        from config import RUNTIME
        if self.cleaned or not self.base.is_dir():
            return 0.0
        paths = [str(p) for p in self.base.iterdir() if p != self.zip_path]
        sd = store_dir(self.ds)
        if sd and os.path.isdir(sd) and not RUNTIME.get("keep_raw"):
            paths.append(sd)                          # never read by this adapter (an archive in it was moved out)
        self.cleaned = True
        freed = delete_paths(paths) if paths else 0.0
        if freed > 0.05:
            _H()._log(f"Yang2025: deleted {freed:.1f} GB left by an earlier run (partial extraction, store copy)")
        return freed

    def ensure_zip(self, margin_gb):
        z = self.locate()
        if z is not None:
            return z
        H = _H()
        need = 1.02 * H.ARCHIVE_GB["Yang2025"] + margin_gb
        if disk_free_gb() < need:
            raise H.DiskSpaceLow(f"Yang2025: {disk_free_gb():.0f} GB free, about {need:.0f} GB needed for its 65.6 GB archive")
        import moabb.datasets.download as mdl
        from moabb.datasets import yang2025 as ymod
        H._log("Yang2025: downloading its 65.6 GB archive (MOABB data_dl, the same call as MOABB's own loader)")
        dl = Path(mdl.data_dl(ymod._ZIP_URL, "Yang2025", path=str(self.base)))
        if dl != self.zip_path:
            os.replace(dl, self.zip_path)
        if not self._valid(self.zip_path):
            raise RuntimeError("Yang2025: the downloaded archive is not a complete ZIP file")
        return self.zip_path

    # -- one subject --------------------------------------------------------------------------------------
    def _members(self, zf):
        if self._index is None:
            pat = re.compile(rf"^(.*?(?:^|/)sourcedata/{re.escape(self.ptype)} dataset/sub-(\d{{3}}))/")
            idx = {}
            for n in zf.namelist():
                m = pat.match(n)
                if m and not n.endswith("/"):
                    idx.setdefault(int(m.group(2)), {"dir": m.group(1), "files": []})["files"].append(n)
            self._index = idx
        return self._index

    def extract_subject(self, sub, margin_gb):
        """Extracts the subject's first-session files (all its files if the archive has no session 1 for it, which
        is what MOABB's loader would then use first). Returns the extracted folder."""
        z = self.ensure_zip(margin_gb)
        self.clean_stale()
        with zipfile.ZipFile(z) as zf:
            idx = self._members(zf)
            if int(sub) not in idx:
                raise FileNotFoundError(f"Yang2025: the archive has no files for sub-{int(sub):03d}")
            files = idx[int(sub)]["files"]
            ses1 = [n for n in files if re.search(r"(/ses-?01/|_ses-?01_)", n)]
            for n in (ses1 or files):
                target = self.base / n
                if target.is_file() and target.stat().st_size == zf.getinfo(n).file_size:
                    continue                             # extracted by this run already (probe, then build)
                zf.extract(n, str(self.base))            # reads the whole member: its CRC is checked
            return self.base / idx[int(sub)]["dir"]

    def remove_subject(self, sub):
        if self._index and int(sub) in self._index:
            return delete_paths([str(self.base / self._index[int(sub)]["dir"])])
        return 0.0

    def install(self, margin_gb):
        """MOABB's Yang2025 loader calls data_path(subject) and reads the files under the returned folder; this
        instance's data_path extracts only that subject instead of the whole archive."""
        def _data_path(subject, path=None, force_update=False, update_path=None, verbose=None):
            self.extract_subject(subject, margin_gb)
            return str(self.base)
        self.ds.data_path = _data_path
        return self


# =============================================================================================
# Per subject: before reading and after the epochs are saved
# =============================================================================================
def _dataset_folders(name, ds):
    try:
        import moabb.datasets.download as mdl
        sign = ds.code
        p = Path(mdl.get_dataset_path(sign, None)) / f"MNE-{str(sign).lower()}-data"
        return [str(p)]
    except Exception:
        return []


def _file_states(folders):
    """{path: (inode, size, mtime)} of the files under these folders."""
    out = {}
    for f in folders:
        if f and os.path.isdir(f):
            for d, _, fs in os.walk(f):
                for x in fs:
                    p = os.path.join(d, x)
                    try:
                        s = os.stat(p)
                        out[p] = (s.st_ino, s.st_size, s.st_mtime_ns)
                    except OSError:
                        pass
    return out


def before_subject(name, ds, st, sub):
    """Removes an extraction of this subject left by an earlier (possibly interrupted) attempt and, for 'new_files'
    datasets, returns the state of the files present before the subject is read."""
    if name in STALE_DIRS:
        dirs = [os.path.join(f, t.format(s=int(sub))) for f in _dataset_folders(name, ds) for t in STALE_DIRS[name]]
        dirs = [d for d in dirs if os.path.isdir(d)]
        if dirs:
            delete_paths(dirs)
            _H()._log(f"{name} subject {sub}: removed an extraction left by an earlier attempt; it is extracted again")
    if RAW_POLICY.get(name) == "new_files":
        return _file_states(_dataset_folders(name, ds) + [store_dir(ds)])
    return None


def after_subject(name, ds, st, sub, snapshot, yang=None):
    """Deletes the subject's raw files once its epochs are saved (unless --keep-raw). Returns GB freed."""
    from config import RUNTIME
    if RUNTIME.get("keep_raw"):
        return 0.0
    H = _H()
    policy = RAW_POLICY.get(name)
    store = store_dir(ds)
    if policy == "archive" and yang is not None:
        return yang.remove_subject(sub)
    if policy == "data_path":
        files = H._subject_raw_files(ds, sub)
        seen = set(st.get("seen_files", []))
        st["seen_files"] = sorted(seen | set(files))
        return delete_with_twins([f for f in files if f not in seen], store)
    if policy == "new_files" and snapshot is not None:
        now = _file_states(_dataset_folders(name, ds) + [store])
        new = sorted(p for p, v in now.items() if snapshot.get(p) != v)     # created or replaced while it was read
        dirs = [os.path.join(f, t.format(s=int(sub))) for f in _dataset_folders(name, ds) for t in STALE_DIRS.get(name, [])]
        freed = delete_with_twins(new, store)
        return freed + delete_paths([d for d in dirs if os.path.isdir(d)])
    return 0.0
