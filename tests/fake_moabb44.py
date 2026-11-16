"""Stand-ins for the parts of MNE and MOABB (develop, pinned commit) that code/poolc.py uses (TEST USE ONLY).

install(root, specs) puts fake 'mne', 'moabb', 'moabb.datasets', 'moabb.datasets.utils', 'moabb.datasets.fake' and
'moabb.paradigms' modules into sys.modules. Every fake dataset 'downloads' files into root/mne_data/<name>/ when a
subject is read (an archive dataset writes one shared file for all subjects). Raws carry annotations (class events,
optional end-of-trial markers 897/898, optional varying durations), so the event audit and the duration rule can be
tested. LeftRightImagery returns deterministic epochs (channel c of the grid = its grid index + 1 microvolts plus a
small signal), two sessions; only the first may be used.
"""
import os
import sys
import types

import numpy as np
import pandas as pd

GRID = ["FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6", "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
        "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6"]
CAP32 = ["Fp1", "Fz", "F3", "F7", "FT9", "FC5", "FC1", "C3", "T7", "TP9", "CP5", "CP1", "Pz", "P3", "P7", "O1",
         "Oz", "O2", "P4", "P8", "TP10", "CP6", "CP2", "Cz", "C4", "T8", "FT10", "FC6", "FC2", "F4", "F8", "Fp2"]
ROOT = {"path": None}
READS = {}            # (dataset, subject) -> times its raw data were read
FAIL_ONCE = set()     # (dataset, subject): the first read raises a network-type error
BROKEN = set()        # (dataset, subject): every read raises a non-network error
SEARCH = []           # dataset names returned by dataset_search
VERSION = {"mne": "1.13.1", "moabb": "1.8.0"}
SPECS = {}
TREE_DOWNLOADS = {}   # dataset -> times its whole-deposit 'tree' was downloaded (like Zhou2020's NEMAR copy)
INTERRUPT = set()     # (dataset, subject): the read writes a partial file, then raises KeyboardInterrupt (once)
# NEMAR sourcedata copies (spec key 'nemar_tree', like Zhou2020 at the pinned MOABB commit)
STORE_FAIL = set()    # dataset: nemar_sourcedata_dl raises (network)
STORE_FORGET = {}     # dataset -> files (relative to sourcedata/) that nemar_sourcedata_dl does not write
SKIP_RUN = set()      # (dataset, subject, run index): the loader cannot read this run file and skips it (MOABB warns only)
UPSTREAM = {}         # dataset -> subjects taken from the upstream archive (Zenodo) instead of the NEMAR copy


def default_spec(**kw):
    s = {"subjects": 12, "channels": GRID + ["Fz", "Pz"], "trials": 80, "trials_by_subject": {}, "order": "random",
         "interval": [0, 4], "end_marker_after": None, "ann_duration": 0.0, "ann_duration_vary": False,
         "archive": False, "whole_tree": False, "tree_dir": None, "events": {"left_hand": 1, "right_hand": 2}, "paradigm": "imagery", "seed": 1,
         "offset_uV": 0.0, "nemar_tree": None}
    s.update(kw)
    return s


class Annotations:
    def __init__(self, onset, duration, description):
        self.onset = np.asarray(onset, dtype=float)
        self.duration = np.asarray(duration, dtype=float)
        self.description = np.asarray(description, dtype=object)

    def __len__(self):
        return len(self.onset)


class FakeRaw:
    def __init__(self, ch_names, sfreq, annotations):
        self.ch_names = list(ch_names) + ["STI 014"]
        self.info = {"ch_names": self.ch_names, "sfreq": float(sfreq), "ch_types": ["eeg"] * len(ch_names) + ["stim"]}
        self.annotations = annotations
        self.first_samp = 0


def _labels(spec, sub, sess, n):
    rng = np.random.default_rng(spec["seed"] * 1000 + sub * 10 + int(sess))
    y = np.array([0, 1] * (n // 2) + [0] * (n % 2))
    if spec["order"] == "random":
        y = rng.permutation(y)
    elif spec["order"] == "blocked":
        y = np.sort(y)
    return y


class _Base:
    NAME = "Base"
    _in_get_data = False      # MOABB makes the NEMAR copy active only around a subject's load

    def __init__(self, **kwargs):
        sp = SPECS[self.NAME]
        self.spec = sp
        self.subject_list = list(range(1, sp["subjects"] + 1))
        self.event_id = dict(sp["events"])
        self.interval = list(sp["interval"])
        self.paradigm = sp["paradigm"]
        self.code = sp.get("code", self.NAME)
        self.nemar_id = (sp.get("nemar_tree") or {}).get("nemar_id")
        self.n_sessions = int((sp.get("nemar_tree") or {}).get("sessions", sp.get("sessions", 2)))

    def _dir(self):
        return os.path.join(ROOT["path"], "mne_data", f"MNE-{self.NAME.lower()}-data")

    def _tree(self):
        if self.spec.get("nemar_tree"):
            return os.path.join(store_root(self.nemar_id), "sourcedata")
        if self.spec.get("tree_dir"):
            return os.path.join(ROOT["path"], "mne_data", *self.spec["tree_dir"].split("/"))
        return os.path.join(self._dir(), "tree")

    def _ensure(self, sub):
        key = (self.NAME, sub)
        READS[key] = READS.get(key, 0) + 1
        if key in BROKEN:
            raise OSError(f"cannot read the files of subject {sub} (simulated broken file)")
        if key in FAIL_ONCE:
            FAIL_ONCE.discard(key)
            raise ConnectionError("Connection reset by peer (simulated download error)")
        os.makedirs(self._dir(), exist_ok=True)
        if key in INTERRUPT:
            INTERRUPT.discard(key)
            os.makedirs(self._tree(), exist_ok=True)
            with open(os.path.join(self._tree(), f"partial_S{sub:03d}.part"), "wb") as fh:
                fh.write(b"p" * 3000)
            raise KeyboardInterrupt
        if self.spec.get("nemar_tree"):
            # MOABB at the pinned commit: a deposit that cannot name a subject's files is trusted as complete as soon
            # as its copy holds any data; otherwise the whole tree is downloaded. The subject's folder is then linked
            # from the copy (all files the copy has for this subject), or taken from the upstream archive.
            if not store_holds_data(self.nemar_id):
                nemar_sourcedata_dl(self.nemar_id, self.code)
            self._in_get_data = True
            try:
                self.data_path(sub)
            finally:
                self._in_get_data = False
            return
        if self.spec["whole_tree"] and sub >= int(self.spec.get("tree_from", 1)):
            tree = [os.path.join(self._tree(), f"S{s_:02d}.zip") for s_ in self.subject_list]
            if not all(os.path.exists(f) for f in tree):
                TREE_DOWNLOADS[self.NAME] = TREE_DOWNLOADS.get(self.NAME, 0) + 1
                for f in tree:
                    os.makedirs(os.path.dirname(f), exist_ok=True)
                    with open(f, "wb") as fh:
                        fh.write(b"t" * 30000)
            # like MOABB's fill_tree_from_store: the subject's files are hard-linked from the store into the loader's
            # folder (30 kB, above the test's 20 kB switch size, so only a link-aware size keeps it from counting)
            link = os.path.join(self._dir(), f"S{sub:02d}", "data.zip")
            if not os.path.exists(link):
                os.makedirs(os.path.dirname(link), exist_ok=True)
                os.link(tree[sub - 1], link)
            return
        files = ([os.path.join(self._dir(), "all_subjects_archive.zip")] if self.spec["archive"] else
                 [os.path.join(self._dir(), f"sub-{sub:03d}", f"run{r}.dat") for r in (1, 2)])
        for f in files:
            if not os.path.exists(f):
                os.makedirs(os.path.dirname(f), exist_ok=True)
                with open(f, "wb") as fh:
                    fh.write(b"x" * 2000)

    def data_path(self, sub):
        """Like Zhou2020.data_path: an existing subject folder with run files is used as it is; else the folder is
        filled from the NEMAR copy (whatever the copy holds for this subject); else the upstream archive (complete)."""
        data_dir = self._dir()
        subj = os.path.join(data_dir, f"S{sub:02d}")
        have = [f for _, _, fs in os.walk(subj) for f in fs if f.endswith(".npz")] if os.path.isdir(subj) else []
        if have:
            return data_dir
        src = os.path.join(self._tree(), f"S{sub:02d}")
        if os.path.isdir(src) and (ACTIVE_STORE or self._in_get_data):
            for d, _, fs in os.walk(src):
                for f in fs:
                    rel = os.path.relpath(os.path.join(d, f), src)
                    dst = os.path.join(subj, rel)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    os.link(os.path.join(d, f), dst)
            return data_dir
        UPSTREAM.setdefault(self.NAME, []).append(sub)
        for rel, content in tree_files(self.NAME).items():
            if rel.startswith(f"S{sub:02d}/"):
                dst = os.path.join(data_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as fh:
                    fh.write(content)
        return data_dir

    def _layout(self, sub):
        """[(session key, [(run key, trials), ...]), ...] as the loader returns them. NEMAR-tree datasets: the session
        folders of the subject's folder in sorted order, numbered by position (as Zhou2020's loader), runs it cannot
        read are skipped."""
        nt = self.spec.get("nemar_tree")
        if not nt:
            # release 4.6.0: optional 'sessions' (default 2, as before), 'sessions_by_subject' and 'trials2_by_subject'
            # (left/right trials of the sessions after the first)
            n = int(self.spec["trials_by_subject"].get(sub, self.spec["trials"]))
            n2 = int(self.spec.get("trials2_by_subject", {}).get(sub, n))
            n_ses = int(self.spec.get("sessions_by_subject", {}).get(sub, self.spec.get("sessions", 2)))
            return [(str(k), [("0", n if k == 0 else n2)]) for k in range(n_ses)]
        subj = os.path.join(self._dir(), f"S{sub:02d}")
        out = []
        sess = sorted(d for d in os.listdir(subj) if os.path.isdir(os.path.join(subj, d))) if os.path.isdir(subj) else []
        for i, sd in enumerate(sess):
            runs = sorted(f for f in os.listdir(os.path.join(subj, sd)) if f.endswith(".npz"))
            rr = [(str(j), int(nt["tpr"])) for j, _ in enumerate(runs) if (self.NAME, sub, j) not in SKIP_RUN]
            if rr:
                out.append((str(i), rr))
        return out

    def _n(self, sub):
        lay = self._layout(sub)
        return sum(n for _, n in lay[0][1]) if lay else 0

    def get_data(self, subjects):
        out = {}
        sf = 250.0
        for sub in subjects:
            self._ensure(sub)
            sess = {}
            for s, runs in self._layout(sub):
                n = sum(k for _, k in runs)
                y = _labels(self.spec, sub, s, n)
                onsets = 2.0 + 8.0 * np.arange(n)
                desc = ["left_hand" if v == 0 else "right_hand" for v in y]
                dur = np.full(n, float(self.spec["ann_duration"]))
                if self.spec["ann_duration_vary"]:
                    dur = dur + np.linspace(0, 2.0, n)
                on, du, de = list(onsets), list(dur), list(desc)
                if self.spec["end_marker_after"] is not None:
                    for i, o in enumerate(onsets):
                        on.append(o + float(self.spec["end_marker_after"]))
                        du.append(0.0)
                        de.append("897" if i % 2 == 0 else "898")
                        on.append(o + 0.5)          # a feedback-onset marker inside every trial (not an end marker)
                        du.append(0.0)
                        de.append("781")
                order = np.argsort(on, kind="stable")
                ann = Annotations(np.array(on)[order], np.array(du)[order], np.array(de, dtype=object)[order])
                sess[s] = {"0": FakeRaw(self.spec["channels"], sf, ann)}
            out[sub] = sess
        return out


# ---------------------------------------------------------------------------------------------
# NEMAR sourcedata copies (spec key 'nemar_tree': {"nemar_id", "sessions", "runs", "tpr"}; "runs" may be a dict
# subject -> runs of every session, default key 0)
# ---------------------------------------------------------------------------------------------
def store_root(nemar_id):
    return os.path.join(ROOT["path"], "mne_data", "NEMAR", nemar_id)


def _spec_by_deposit(nemar_id):
    for name, sp in SPECS.items():
        if (sp.get("nemar_tree") or {}).get("nemar_id") == nemar_id:
            return name, sp
    raise KeyError(nemar_id)


def tree_files(name):
    """{relative name under sourcedata/: bytes} of the complete deposit."""
    sp = SPECS[name]
    nt = sp["nemar_tree"]
    out = {}
    for sub in range(1, sp["subjects"] + 1):
        runs = nt["runs"].get(sub, nt["runs"].get(0, 6)) if isinstance(nt["runs"], dict) else int(nt["runs"])
        for k in range(1, int(nt["sessions"]) + 1):
            for r in range(1, int(runs) + 1):
                out[f"S{sub:02d}/session_{k}/run_{r:02d}.npz"] = (f"{name}|{sub}|{k}|{r}|".encode() * 40)
    return out


def write_provenance(name):
    import hashlib
    import json
    sp = SPECS[name]
    src = os.path.join(store_root(sp["nemar_tree"]["nemar_id"]), "sourcedata")
    os.makedirs(src, exist_ok=True)
    files = [{"file": rel, "size": len(c), "sha256": hashlib.sha256(c).hexdigest()} for rel, c in tree_files(name).items()]
    with open(os.path.join(src, "sourcedata_provenance.json"), "w", encoding="utf-8") as fh:
        json.dump({"files": files}, fh)


def write_store(name, drop=()):
    """A copy of the deposit as an interrupted download leaves it: everything but `drop` (relative names)."""
    sp = SPECS[name]
    src = os.path.join(store_root(sp["nemar_tree"]["nemar_id"]), "sourcedata")
    write_provenance(name)
    for rel, content in tree_files(name).items():
        if rel in drop:
            continue
        p = os.path.join(src, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(content)


def store_holds_data(nemar_id):
    src = os.path.join(store_root(nemar_id), "sourcedata")
    for _, _, fs in os.walk(src):
        if any(f != "sourcedata_provenance.json" for f in fs):
            return True
    return False


def nemar_sourcedata_dl(nemar_id, dataset_code, path=None, force_update=False, subject=None, include=None, verbose=None):
    """Whole sourcedata tree; files already on the disk are kept (trust_existing)."""
    name, sp = _spec_by_deposit(nemar_id)
    if name in STORE_FAIL:
        raise ConnectionError(f"Could not download sourcedata/ for NEMAR dataset {nemar_id}: simulated network error")
    src = os.path.join(store_root(nemar_id), "sourcedata")
    if not os.path.exists(os.path.join(src, "sourcedata_provenance.json")):
        write_provenance(name)
    wrote = False
    for rel, content in tree_files(name).items():
        p = os.path.join(src, *rel.split("/"))
        if os.path.exists(p) or rel in STORE_FORGET.get(name, ()):
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(content)
        wrote = True
    if wrote:
        TREE_DOWNLOADS[name] = TREE_DOWNLOADS.get(name, 0) + 1
    return src


def nemar_store(dataset_code, nemar_id, path=None):
    return store_root(nemar_id)


ACTIVE_STORE = []     # stores made active by active_sourcedata_store (the fake loader reads the copy directly)


class active_sourcedata_store:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        ACTIVE_STORE.append(str(self.store))
        return self

    def __exit__(self, *exc):
        ACTIVE_STORE.pop()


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
        dataset._ensure(sub)
        chans = list(reversed(self.channels if self.channels is not None else dataset.spec["channels"]))
        n_s = int(round((dataset.interval[1] - dataset.interval[0]) * self.resample)) + 1
        rows, Xs, labels = [], [], []
        rng = np.random.default_rng(dataset.spec["seed"] * 7919 + sub)
        for sess, runs in dataset._layout(sub):
            n_tr = sum(k for _, k in runs)
            run_of = [r for r, k in runs for _ in range(k)]
            y = _labels(dataset.spec, sub, sess, n_tr)
            for t in range(n_tr):
                x = np.empty((len(chans), n_s), dtype=np.float64)
                wave = 2e-6 * np.sin(2 * np.pi * 10.0 * np.arange(n_s) / self.resample + t) * (1.0 + 0.3 * y[t])
                for c_i, c in enumerate(chans):
                    up = c.upper()
                    base = (GRID.index(next(g for g in GRID if g.upper() == up)) + 1) if any(g.upper() == up for g in GRID) else 30
                    x[c_i] = (base + dataset.spec["offset_uV"]) * 1e-6 + wave + 0.5e-6 * rng.standard_normal(n_s)
                Xs.append(x)
                labels.append("left_hand" if y[t] == 0 else "right_hand")
                rows.append({"session": sess, "run": run_of[t], "subject": sub})
        X = np.stack(Xs)
        if return_epochs:
            return FakeEpochs(chans), np.array(labels), pd.DataFrame(rows)
        return X, np.array(labels), pd.DataFrame(rows)


def dataset_search(paradigm=None, events=None, has_all_events=False, min_subjects=1, **kw):
    out = []
    for name in SEARCH:
        ds = getattr(sys.modules["moabb.datasets"], name)()
        if len(ds.subject_list) >= min_subjects and all(e in ds.event_id for e in (events or [])):
            out.append(ds)
    return out


def find_events(raw, shortest_event=0, verbose=False):
    return np.zeros((0, 3), dtype=int)


def install(root, specs, search=()):
    ROOT["path"] = root
    READS.clear()
    TREE_DOWNLOADS.clear()
    INTERRUPT.clear()
    STORE_FAIL.clear()
    STORE_FORGET.clear()
    UPSTREAM.clear()
    SKIP_RUN.clear()
    FAIL_ONCE.clear()
    BROKEN.clear()
    SPECS.clear()
    SPECS.update(specs)
    SEARCH[:] = list(search)
    mne = types.ModuleType("mne")
    mne.__version__ = VERSION["mne"]
    mne.pick_types = lambda info, meg=False, eeg=True, stim=False, eog=False, emg=False, exclude=(): [
        i for i, t in enumerate(info["ch_types"]) if t == "eeg"]
    mne.find_events = find_events
    mne.get_config = lambda key=None, *a, **k: ({"MNE_DATA": os.path.join(root, "mne_data")} if key is None else
                                                (os.path.join(root, "mne_data") if key == "MNE_DATA" else None))
    mne.set_log_level = lambda *a, **k: None
    moabb = types.ModuleType("moabb")
    moabb.__version__ = VERSION["moabb"]
    moabb.__file__ = os.path.join(root, "moabb", "__init__.py")
    dsm = types.ModuleType("moabb.datasets")
    for name in specs:
        setattr(dsm, name, type(name, (_Base,), {"NAME": name}))
    download = types.ModuleType("moabb.datasets.download")
    download.nemar_store = nemar_store
    download.nemar_sourcedata_dl = nemar_sourcedata_dl
    download.active_sourcedata_store = active_sourcedata_store
    utils = types.ModuleType("moabb.datasets.utils")
    utils.dataset_search = dataset_search
    fake = types.ModuleType("moabb.datasets.fake")
    par = types.ModuleType("moabb.paradigms")
    par.LeftRightImagery = LeftRightImagery
    moabb.datasets, moabb.paradigms = dsm, par
    dsm.utils, dsm.fake, dsm.download = utils, fake, download
    sys.modules.update({"mne": mne, "moabb": moabb, "moabb.datasets": dsm, "moabb.datasets.utils": utils,
                        "moabb.datasets.fake": fake, "moabb.datasets.download": download, "moabb.paradigms": par})
    os.environ["MNE_DATA"] = os.path.join(root, "mne_data")
    os.makedirs(os.environ["MNE_DATA"], exist_ok=True)


def raw_files(name):
    d = os.path.join(ROOT["path"], "mne_data", f"MNE-{name.lower()}-data")
    out = []
    for dd, _, fs in os.walk(d):
        out += [os.path.join(dd, f) for f in fs]
    return out
