"""Minimal stand-ins for the parts of MNE and MOABB that code/heldout.py uses (TEST USE ONLY).

install(root) puts fake 'mne', 'moabb', 'moabb.datasets', 'moabb.datasets.utils', 'moabb.datasets.fake' and
'moabb.paradigms' modules into sys.modules. The fake datasets 'download' files into root/mne_data (counted per
subject), and the fake LeftRightImagery returns deterministic epochs in which channel c of the 21-channel grid has
the value (grid index of c + 1) microvolts, so the tests can check channel order, session filter and window crop.
"""
import os
import sys
import json
import glob
import types
import zipfile
import fnmatch
from pathlib import Path

import numpy as np
import pandas as pd

GRID = ["FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6", "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
        "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6"]
DOWNLOADS = {}          # (dataset, subject) -> number of times its files were created
FAIL_ONCE = set()       # (dataset, subject): first paradigm call raises a network-type error
FAIL_ALWAYS = set()     # (dataset, subject): every paradigm call raises a network-type error
ROOT = {"path": None}
STORE_HITS = {}         # (dataset, subject) -> files taken from the local NEMAR store instead of downloading
NEMAR_FETCHES = {}      # nemar id -> files fetched from the (fake) NEMAR mirror
DEPOSITS = {}           # nemar id -> {"per_subject": bool, "files": {name: (subject or None, bytes)}}
SEARCH_EXTRA = []       # further dataset names returned by dataset_search


class HTTPError(Exception):
    pass


class NemarDownloadError(RuntimeError):
    pass


class FakeRaw:
    def __init__(self, ch_names):
        self.ch_names = list(ch_names) + ["STI 014", "EOG1"]
        self.info = {"ch_names": self.ch_names, "ch_types": ["eeg"] * len(ch_names) + ["stim", "eog"]}


class _Base:
    SUBJECTS = 12
    CHANNELS = GRID + ["Fz", "Pz"]
    TRIALS = {}           # subject -> trials per session (default 80)
    DEFAULT_TRIALS = 80
    EVENTS = {"left_hand": 1, "right_hand": 2}
    INTERVAL = [0, 4]
    PARADIGM = "imagery"
    SESSIONS = 2

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.subject_list = list(range(1, self.SUBJECTS + 1))
        self.event_id = dict(self.EVENTS)
        self.n_sessions = self.SESSIONS
        self.interval = list(self.INTERVAL)
        self.paradigm = self.PARADIGM
        self.code = getattr(self, "CODE", type(self).__name__)

    # files ------------------------------------------------------------------------------------------------
    def _files(self, sub):
        d = os.path.join(ROOT["path"], "mne_data", type(self).__name__)
        return [os.path.join(d, f"S{sub:03d}_a.dat"), os.path.join(d, f"S{sub:03d}_b.dat")]

    FORBIDDEN = False   # the original repository answers 403 (like Weibo2014's Harvard Dataverse files)

    def _ensure(self, sub):
        files = self._files(sub)
        if not all(os.path.exists(f) for f in files):
            os.makedirs(os.path.dirname(files[0]), exist_ok=True)
            store = self.__dict__.get("_sourcedata_store")       # set by heldout_disk.attach_store (MOABB's store lookup)
            missing = [f for f in files if not os.path.exists(f)]
            for f in list(missing):
                src = os.path.join(str(store()), os.path.basename(f)) if store else None
                if src and os.path.isfile(src):
                    os.link(src, f)
                    missing.remove(f)
                    STORE_HITS[(type(self).__name__, sub)] = STORE_HITS.get((type(self).__name__, sub), 0) + 1
            if missing and self.FORBIDDEN:
                raise HTTPError(f"403 Client Error: Forbidden for url: https://repository.example/{type(self).__name__}/{sub}")
            for f in missing:
                with open(f, "wb") as fh:
                    fh.write(b"x" * 1000)
            if missing:
                DOWNLOADS[(type(self).__name__, sub)] = DOWNLOADS.get((type(self).__name__, sub), 0) + 1

    def _nemar_subject_ids(self, subject):
        return subject

    SHARED = False   # True: data_path also returns one file shared by all subjects (like Brandl2020's mnt.mat)

    def _shared(self):
        return os.path.join(ROOT["path"], "mne_data", type(self).__name__, "shared_montage.dat")

    def data_path(self, subject, **kw):
        self._ensure(subject)
        out = self._files(subject)
        if self.SHARED:
            if not os.path.exists(self._shared()):
                with open(self._shared(), "wb") as fh:
                    fh.write(b"m")
                DOWNLOADS[(type(self).__name__, "shared")] = DOWNLOADS.get((type(self).__name__, "shared"), 0) + 1
            out = out + [self._shared()]
        return out

    BROKEN = False

    def get_data(self, subjects):
        out = {}
        for s in subjects:
            self._ensure(s)
            if self.BROKEN:
                raise OSError(f"cannot read the files of subject {s} (simulated broken loader)")
            out[s] = {"0": {"0": FakeRaw(self.CHANNELS)}}
        return out


def _make(name, **attrs):
    return type(name, (_Base,), attrs)


def _mne_data():
    return os.path.join(ROOT["path"], "mne_data")


class WeiboForbidden(_Base):
    """Weibo2014 as in MOABB 1.7.2 with its repository answering 403: the loader reads MNE-weibo-2014/subject_<n>.mat."""
    SUBJECTS = 10
    FORBIDDEN = True
    nemar_id = "nmWEIBO"
    CODE = "Weibo 2014"
    PREFIX = {1: "cl", 2: "cyy", 3: "kyf", 4: "lnn", 5: "ls", 6: "ry", 7: "wcf", 8: "wx", 9: "yyx", 10: "zd"}

    def _files(self, sub):
        return [os.path.join(_mne_data(), "MNE-weibo-2014", f"subject_{sub}.mat")]

    def _ensure(self, sub):
        f = self._files(sub)[0]
        if not os.path.isfile(f):
            raise HTTPError(f"403 Client Error: Forbidden for url: https://dataverse.harvard.edu/api/access/datafile/{sub}")
        with open(f, "rb") as fh:
            assert fh.read() == f"weibo-{self.PREFIX[sub]}".encode(), "wrong Weibo file placed"


class YangArchiveFake(_Base):
    """Yang2025: one archive for all subjects; MOABB's loader reads <data_path>/<root>/sourcedata/2C dataset/sub-NNN."""
    SUBJECTS = 12
    nemar_id = "nmYANG"
    CODE = "Yang2025"
    paradigm_type = "2C"
    SESSIONS_READ = []

    def data_path(self, subject, **kw):
        raise RuntimeError("MOABB's own Yang2025.data_path would extract the whole 65.6 GB archive")

    def _files(self, sub):
        return []

    def _ensure(self, sub):
        base = Path(self.data_path(sub))
        root = next(c for c in [base, *base.iterdir()] if c.is_dir() and (c / "sourcedata").exists())
        sd = root / "sourcedata" / "2C dataset" / f"sub-{sub:03d}"
        for ses in (1, 2, 3):
            f = sd / f"ses-{ses:02d}" / "eeg" / "data.bdf"
            if f.is_file():
                assert f.read_bytes() == f"sub-{sub:03d}-ses-{ses:02d}".encode() * 50, f"incomplete file {f}"
                type(self).SESSIONS_READ.append((sub, ses))
        if not (sd / "ses-01" / "eeg" / "data.bdf").is_file():
            raise FileNotFoundError(f"No BDF files found for sub-{sub:03d}")


class ForenzoZip(_Base):
    """Forenzo2023-like: per-subject ZIP downloaded to MNE-forenzo2023-data/files/<id>.zip and extracted to
    Subject<NN>/publicData; an existing extraction is used as it is (like MOABB)."""
    SUBJECTS = 25
    DEFAULT_TRIALS = 80
    nemar_id = "nmFORENZO"
    CODE = "Forenzo2023"

    def _dir(self):
        return os.path.join(_mne_data(), "MNE-forenzo2023-data")

    def _files(self, sub):
        return []

    def _ensure(self, sub):
        subj = os.path.join(self._dir(), f"Subject{sub:02d}", "publicData")
        if os.path.isdir(subj) and glob.glob(os.path.join(subj, "*.mat")):
            pass                                                       # used as it is (MOABB behaviour)
        else:
            z = os.path.join(self._dir(), "files", f"{1000 + sub}")
            os.makedirs(os.path.dirname(z), exist_ok=True)
            store = self.__dict__.get("_sourcedata_store")
            src = os.path.join(str(store()), "files", f"{1000 + sub}") if store else None
            if src and os.path.isfile(src):
                if os.path.exists(z):
                    os.remove(z)
                os.link(src, z)
                STORE_HITS[("Forenzo2023", sub)] = STORE_HITS.get(("Forenzo2023", sub), 0) + 1
            else:
                with zipfile.ZipFile(z, "w") as zf:
                    for r in (1, 2, 3):
                        zf.writestr(f"run{r}.mat", b"r" * 200)
                DOWNLOADS[("Forenzo2023", sub)] = DOWNLOADS.get(("Forenzo2023", sub), 0) + 1
            os.rename(z, z + ".zip") if not os.path.exists(z + ".zip") else os.replace(z, z + ".zip")
            os.makedirs(subj, exist_ok=True)
            with zipfile.ZipFile(z + ".zip") as zf:
                zf.extractall(subj)
        runs = sorted(glob.glob(os.path.join(subj, "*.mat")))
        assert len(runs) == 3 and all(os.path.getsize(r) == 200 for r in runs), f"incomplete extraction {runs}"


DISK_VARIANT = {"Weibo2014": type("Weibo2014", (WeiboForbidden,), {}), "Yang2025": type("Yang2025", (YangArchiveFake,), {}),
                "Forenzo2023": type("Forenzo2023", (ForenzoZip,), {})}


DATASETS = {
    "Weibo2014": _make("Weibo2014", SUBJECTS=12, TRIALS={5: 40}),
    "Brandl2020": _make("Brandl2020", SUBJECTS=11, CHANNELS=[c.upper() for c in GRID], SHARED=True),  # upper-case names
    "GrosseWentrup2009": _make("GrosseWentrup2009", SUBJECTS=10, CHANNELS=[str(i) for i in range(1, 129)]),
    "Chang2025": _make("Chang2025", SUBJECTS=28, DEFAULT_TRIALS=10, EVENTS={"left_hand": 1, "right_hand": 2, "both_hands": 3}),
    "Zhou2016": _make("Zhou2016", SUBJECTS=4),
    "Schirrmeister2017": _make("Schirrmeister2017", SUBJECTS=14),
    "Stieger2021": _make("Stieger2021", SUBJECTS=62),
    "Forenzo2023": _make("Forenzo2023", SUBJECTS=25, DEFAULT_TRIALS=8),
    "NewMI2026": _make("NewMI2026", SUBJECTS=10, INTERVAL=[0, 3]),          # found only by dataset_search
    "BrokenMI2026": _make("BrokenMI2026", SUBJECTS=12, BROKEN=True),        # its loader always fails (found by search)
    "Dreyer2023A": _make("Dreyer2023A", SUBJECTS=60),                       # subset of a development dataset
    "BNCI2014001": _make("BNCI2014001", SUBJECTS=9, CODE="BNCI2014-001"),   # alias of a development dataset
    "BNCI2014_001": _make("BNCI2014_001", SUBJECTS=9, CODE="BNCI2014-001"),
    "Cho2017": _make("Cho2017", SUBJECTS=52), "Dreyer2023": _make("Dreyer2023", SUBJECTS=87),
    "Lee2019_MI": _make("Lee2019_MI", SUBJECTS=54, CODE="Lee2019-MI"), "Liu2024": _make("Liu2024", SUBJECTS=50),
    "Shin2017A": _make("Shin2017A", SUBJECTS=29), "PhysionetMI": _make("PhysionetMI", SUBJECTS=109, CODE="PhysionetMotorImagery"),
}


class FakeEpochs:
    def __init__(self, ch_names):
        self.info = {"ch_names": list(ch_names)}
        self.ch_names = list(ch_names)


class LeftRightImagery:
    def __init__(self, fmin=1.0, fmax=40.0, tmin=0.0, tmax=None, resample=160.0, channels=None):
        self.channels = list(channels) if channels is not None else None
        self.resample = float(resample)

    def get_data(self, dataset, subjects, return_epochs=False):
        sub = subjects[0]
        key = (type(dataset).__name__, sub)
        if key in FAIL_ALWAYS:
            raise ConnectionError("HTTP download failed (simulated)")
        if key in FAIL_ONCE:
            FAIL_ONCE.discard(key)
            raise ConnectionError("Connection reset by peer (simulated)")
        dataset._ensure(sub)
        chans = list(reversed(self.channels if self.channels is not None else dataset.CHANNELS))   # reversed on purpose
        n_tr = dataset.TRIALS.get(sub, dataset.DEFAULT_TRIALS)
        n_s = int(round((dataset.interval[1] - dataset.interval[0]) * self.resample))
        rows, Xs, labels = [], [], []
        for sess in ("0", "1"):                   # two sessions: only the first may be used
            for t in range(n_tr):
                lab = "left_hand" if t % 2 == 0 else "right_hand"
                x = np.empty((len(chans), n_s), dtype=np.float64)
                wave = 0.1e-6 * np.sin(2 * np.pi * 10.0 * np.arange(n_s) / self.resample + t)   # small signal (std > 0)
                for c_i, c in enumerate(chans):
                    up = c.upper()
                    base = (GRID.index(next(g for g in GRID if g.upper() == up)) + 1) if any(g.upper() == up for g in GRID) else 99
                    x[c_i] = base * 1e-6 + (1e-6 if sess == "1" else 0.0) + wave   # session 1 shifted by +1 uV
                x[:, : int(0.5 * self.resample)] = -5e-6                           # first 0.5 s marked (must be cropped)
                Xs.append(x)
                labels.append(lab)
                rows.append({"session": sess, "run": "0", "subject": sub})
        X = np.stack(Xs) if Xs else np.zeros((0, len(chans), n_s))
        meta = pd.DataFrame(rows)
        if return_epochs:
            return FakeEpochs(chans), np.array(labels), meta
        return X, np.array(labels), meta


def dataset_search(paradigm=None, events=None, has_all_events=False, min_subjects=1, **kw):
    out = []
    names = ("Weibo2014", "NewMI2026", "BrokenMI2026", "Dreyer2023A", "BNCI2014001", "Cho2017", "Zhou2016")
    if SEARCH_EXTRA:
        names = names + tuple(SEARCH_EXTRA)
    for name in names:
        ds = getattr(sys.modules["moabb.datasets"], name)()
        if len(ds.subject_list) >= min_subjects and all(e in ds.event_id for e in (events or [])):
            out.append(ds)
    return out


# ---- moabb.datasets.download (the parts heldout_disk.py uses) ------------------------------------------------------
SOURCEDATA_PROVENANCE = "sourcedata/sourcedata_provenance.json"


def get_dataset_path(sign, path=None):
    return path or _mne_data()


def nemar_store(code, nemar_id, path=None):
    return Path(get_dataset_path(code, path)) / "NEMAR" / nemar_id


def _manifest_subject_files(record, subject):
    entries = [e for e in (record.get("files") or []) if isinstance(e, dict)]
    if not any("subject" in e for e in entries):
        return None
    return [e["file"] for e in entries if str(e.get("subject")) == str(subject)]


def _sourcedata_files_for_subject(target_dir, nemar_id, subject, force_update):
    dep = DEPOSITS[nemar_id]
    files = [{"file": n, "size": len(b), **({"subject": str(sub)} if dep["per_subject"] else {})}
             for n, (sub, b) in dep["files"].items()]
    p = Path(target_dir) / SOURCEDATA_PROVENANCE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"files": files}), encoding="utf-8")
    sel = _manifest_subject_files({"files": files}, subject)
    if sel is None:
        return None
    if not sel:
        raise NemarDownloadError(f"NEMAR dataset {nemar_id} lists no sourcedata for subject {subject!r}.")
    return ["sourcedata/" + glob.escape(n) for n in sel]


def nemar_sourcedata_dl(nemar_id, dataset_code, path=None, force_update=False, subject=None, include=None, verbose=None):
    target = nemar_store(dataset_code, nemar_id, path) / "sourcedata"
    for n, (sub, b) in DEPOSITS[nemar_id]["files"].items():
        if include is not None and not any(fnmatch.fnmatchcase("sourcedata/" + n, pat) for pat in include):
            continue
        f = target / n
        if not f.is_file():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
            NEMAR_FETCHES[nemar_id] = NEMAR_FETCHES.get(nemar_id, 0) + 1
    return str(target)


def data_dl(url, sign, path=None, force_update=False, verbose=None, fname=None):
    raise RuntimeError("no network in the tests")


def install(root, variant=None):
    ROOT["path"] = root
    DOWNLOADS.clear()
    STORE_HITS.clear()
    NEMAR_FETCHES.clear()
    YangArchiveFake.SESSIONS_READ = []
    datasets = dict(DATASETS)
    if variant == "disk":
        datasets.update(DISK_VARIANT)
        datasets["Brandl2020"] = type("Brandl2020", (DATASETS["Brandl2020"],), {"nemar_id": "nmBRANDL"})
        datasets["Chang2025"] = type("Chang2025", (DATASETS["Chang2025"],), {"nemar_id": "nmCHANG"})
        datasets["Stieger2021"] = type("Stieger2021", (DATASETS["Stieger2021"],), {"nemar_id": "nmSTIEGER", "SUBJECTS": 14})
    mne = types.ModuleType("mne")
    mne.__version__ = "0.0-fake"
    mne.pick_types = lambda info, meg=False, eeg=True, stim=False, eog=False, emg=False, exclude=(): [
        i for i, t in enumerate(info["ch_types"]) if t == "eeg"]
    mne.get_config = lambda key=None, *a, **k: ({"MNE_DATA": os.path.join(root, "mne_data")} if key is None else
                                                (os.path.join(root, "mne_data") if key == "MNE_DATA" else None))
    mne.set_log_level = lambda *a, **k: None
    moabb = types.ModuleType("moabb")
    moabb.__version__ = "1.7.2-fake"
    dsm = types.ModuleType("moabb.datasets")
    for k, v in datasets.items():
        setattr(dsm, k, v)
    dl = types.ModuleType("moabb.datasets.download")
    for k in ("SOURCEDATA_PROVENANCE", "get_dataset_path", "nemar_store", "_manifest_subject_files",
              "_sourcedata_files_for_subject", "nemar_sourcedata_dl", "data_dl", "NemarDownloadError"):
        setattr(dl, k, globals()[k])
    ym = types.ModuleType("moabb.datasets.yang2025")
    ym._ZIP_URL = "https://ndownloader.figshare.com/files/51001884"
    utils = types.ModuleType("moabb.datasets.utils")
    utils.dataset_search = dataset_search
    fake = types.ModuleType("moabb.datasets.fake")
    par = types.ModuleType("moabb.paradigms")
    par.LeftRightImagery = LeftRightImagery
    moabb.datasets, moabb.paradigms = dsm, par
    dsm.utils, dsm.fake, dsm.download, dsm.yang2025 = utils, fake, dl, ym
    sys.modules.update({"mne": mne, "moabb": moabb, "moabb.datasets": dsm, "moabb.datasets.utils": utils,
                        "moabb.datasets.fake": fake, "moabb.paradigms": par, "moabb.datasets.download": dl,
                        "moabb.datasets.yang2025": ym})
