"""Stand-ins for the parts of MNE and MOABB that code/loaders47.py and code/build47.py use (TEST USE ONLY).

install() puts fake 'mne' (Annotations, create_info, io.RawArray, io.read_raw_brainvision, Epochs, pick_channels, filter)
and fake 'moabb' modules (BNCI2014_001 with raw runs, LeftRightImagery, preprocessing.SetRawAnnotations / RawToEvents) into
sys.modules. The fake Raw.filter is a 4th-order Butterworth band-pass applied forward and backward per segment (split at
'edge' annotations); Epochs cut [tmin, tmax] inclusive, drop epochs outside the data or overlapping a 'bad' annotation and
repeated events; Epochs.resample uses scipy.signal.resample to round(n x new / old) samples. They test orchestration,
windows, labels and rules - not MNE's numbers (the loader equivalence check on the user's computer tests those).
"""
import os
import sys
import copy
import types
import configparser

import numpy as np
from scipy.signal import butter, sosfiltfilt, resample as _resample

GRID = ["FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6", "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
        "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6"]
VERSION = {"mne": "1.13.2", "moabb": "1.8.0"}
BNCI = {"raws": None, "event_id": {"left_hand": 1, "right_hand": 2}, "interval": [2, 6], "gets": 0}


class Annotations:
    def __init__(self, onset, duration, description, orig_time=None):
        self.onset = np.atleast_1d(np.asarray(onset, dtype=float))
        self.duration = np.atleast_1d(np.asarray(duration, dtype=float))
        self.description = np.atleast_1d(np.asarray(description, dtype=object))

    def __len__(self):
        return len(self.onset)

    def __getitem__(self, idx):
        idx = np.atleast_1d(np.arange(len(self))[idx])
        return Annotations(self.onset[idx], self.duration[idx], self.description[idx])

    def __add__(self, other):
        return Annotations(np.concatenate([self.onset, other.onset]), np.concatenate([self.duration, other.duration]),
                           np.concatenate([self.description, other.description]))


def create_info(ch_names, sfreq, ch_types="eeg"):
    t = [ch_types] * len(ch_names) if isinstance(ch_types, str) else list(ch_types)
    return {"ch_names": list(ch_names), "sfreq": float(sfreq), "ch_types": t}


class RawArray:
    def __init__(self, data, info, first_samp=0, verbose=None):
        self._data = np.array(data, dtype=np.float64)
        self.info = dict(info)
        self.info["ch_names"] = list(info["ch_names"])
        self.info["ch_types"] = list(info["ch_types"])
        self.first_samp = int(first_samp)
        self.annotations = Annotations([], [], [])

    @property
    def ch_names(self):
        return list(self.info["ch_names"])

    @property
    def n_times(self):
        return self._data.shape[1]

    def copy(self):
        return copy.deepcopy(self)

    def pick(self, picks):
        idx = [self.info["ch_names"].index(p) for p in picks]
        self._data = self._data[idx]
        self.info["ch_names"] = [self.info["ch_names"][i] for i in idx]
        self.info["ch_types"] = [self.info["ch_types"][i] for i in idx]
        return self

    def set_annotations(self, ann, *a, **k):
        self.annotations = ann if ann is not None else Annotations([], [], [])
        return self

    def set_channel_types(self, mapping, verbose=None):
        for c, t in mapping.items():
            self.info["ch_types"][self.info["ch_names"].index(c)] = t
        return self

    def get_data(self, picks=None):
        return self._data.copy()

    def filter(self, l_freq, h_freq, method="fir", picks="data", verbose=None, **kw):
        sf = self.info["sfreq"]
        nyq = sf / 2.0
        sos = butter(4, [l_freq / nyq, min(h_freq / nyq, 0.99)], btype="bandpass", output="sos")
        bounds = sorted({int(round(o * sf)) for o, d in zip(self.annotations.onset, self.annotations.description)
                         if str(d).lower().startswith(("edge", "bad_acq_skip"))})
        cuts = [0] + [b for b in bounds if 0 < b < self.n_times] + [self.n_times]
        rows = [i for i, t in enumerate(self.info["ch_types"]) if t == "eeg"]
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a > 30:
                self._data[rows, a:b] = sosfiltfilt(sos, self._data[rows, a:b], axis=-1, padlen=min(27, b - a - 1))
        return self


class Epochs:
    def __init__(self, raw, events, event_id=None, tmin=0.0, tmax=1.0, proj=False, baseline=None, preload=True, verbose=None,
                 picks=None, event_repeated="error", on_missing="raise", reject_by_annotation=True):
        sf = raw.info["sfreq"]
        events = np.asarray(events, dtype=int).reshape(-1, 3)
        codes = None if event_id is None else set(int(v) for v in (event_id.values() if isinstance(event_id, dict) else event_id))
        s0, s1 = int(round(tmin * sf)), int(round(tmax * sf))
        n = s1 - s0 + 1
        bad = [(int(round(o * sf)), int(round((o + d) * sf))) for o, d, ds in
               zip(raw.annotations.onset, raw.annotations.duration, raw.annotations.description) if str(ds).lower().startswith("bad")]
        picks = list(range(len(raw.ch_names))) if picks is None else list(picks)
        keep, seen, data = [], set(), []
        for k, (samp, _, code) in enumerate(events):
            if codes is not None and code not in codes:
                continue
            if samp in seen and event_repeated == "drop":
                continue
            seen.add(samp)
            a = samp - raw.first_samp + s0
            b = a + n
            if a < 0 or b > raw.n_times:
                continue
            if reject_by_annotation and any(lo < b and hi >= a for lo, hi in bad):
                continue
            keep.append(k)
            data.append(raw._data[picks, a:b])
        self.selection = np.array(keep, dtype=int)
        self.events = events[self.selection] if len(keep) else np.zeros((0, 3), int)
        self._data = np.stack(data) if data else np.zeros((0, len(picks), n))
        self.info = {"sfreq": sf, "ch_names": [raw.ch_names[i] for i in picks]}
        self.times = (np.arange(n) + s0) / sf

    def __len__(self):
        return len(self._data)

    def resample(self, sfreq, verbose=None, **kw):
        old = self.info["sfreq"]
        n_new = int(round(self._data.shape[2] * sfreq / old))
        self._data = _resample(self._data, n_new, axis=2) if len(self._data) else np.zeros(self._data.shape[:2] + (n_new,))
        self.times = self.times[0] + np.arange(n_new) / sfreq
        self.info["sfreq"] = float(sfreq)
        return self

    def get_data(self, *a, **k):
        return self._data.copy()


def pick_channels(ch_names, include, ordered=True, exclude=()):
    return [list(ch_names).index(c) for c in include]


# =============================================================================================
# BrainVision (a minimal reader of the files tests write with write_brainvision)
# =============================================================================================
def write_brainvision(base, ch_names, data_uV, sfreq):
    """base.vhdr / .vmrk / .eeg, IEEE_FLOAT_32 multiplexed, microvolts, resolution 1."""
    stem = os.path.basename(base)
    with open(base + ".vhdr", "w", encoding="utf-8") as fh:
        fh.write("Brain Vision Data Exchange Header File Version 1.0\n\n[Common Infos]\nCodepage=UTF-8\n"
                 f"DataFile={stem}.eeg\nMarkerFile={stem}.vmrk\nDataFormat=BINARY\nDataOrientation=MULTIPLEXED\n"
                 f"NumberOfChannels={len(ch_names)}\nSamplingInterval={1e6 / sfreq:g}\n\n[Binary Infos]\n"
                 "BinaryFormat=IEEE_FLOAT_32\n\n[Channel Infos]\n")
        for i, c in enumerate(ch_names):
            fh.write(f"Ch{i + 1}={c},,1,µV\n")
    with open(base + ".vmrk", "w", encoding="utf-8") as fh:
        fh.write("Brain Vision Data Exchange Marker File, Version 1.0\n\n[Common Infos]\n"
                 f"DataFile={stem}.eeg\n\n[Marker Infos]\nMk1=New Segment,,1,1,0\n")
    np.asarray(data_uV, dtype="<f4").T.tofile(base + ".eeg")


def read_raw_brainvision(vhdr, preload=True, verbose=None):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    with open(vhdr, encoding="utf-8") as fh:
        txt = fh.read().split("\n", 1)[1]
    cp.read_string(txt)
    n = int(cp["Common Infos"]["NumberOfChannels"])
    sf = 1e6 / float(cp["Common Infos"]["SamplingInterval"])
    names, res = [], []
    for i in range(n):
        parts = cp["Channel Infos"][f"Ch{i + 1}"].split(",")
        names.append(parts[0])
        res.append(float(parts[2] or 1.0) * 1e-6)
    path = os.path.join(os.path.dirname(vhdr), cp["Common Infos"]["DataFile"])
    d = np.fromfile(path, dtype="<f4").reshape(-1, n).T.astype(np.float64) * np.asarray(res)[:, None]
    raw = RawArray(d, create_info(names, sf, "eeg"))
    raw.set_annotations(Annotations([0.0], [0.0], ["New Segment/"]))
    return raw


# =============================================================================================
# MOABB (BNCI2014_001 subject 1 for the equivalence check)
# =============================================================================================
def make_bnci_raws(seed=1, n_runs=2, trials=24, sfreq=250.0):
    """Raw runs of a fake BNCI2014_001 subject 1: GRID channels except FC5/FC6 plus Fz, Pz and EOG; events every 7 s,
    interval [2, 6] (as MOABB's BNCI2014_001)."""
    rng = np.random.default_rng(seed)
    names = ["Fz"] + [c for c in GRID if c not in ("FC5", "FC6")] + ["Pz", "EOG1"]
    runs = {}
    for r in range(n_runs):
        n = int((trials * 7 + 6) * sfreq)
        data = 1e-6 * (10 * rng.standard_normal((len(names), n)) + np.arange(len(names))[:, None])
        info = create_info(names, sfreq, ["eeg"] * (len(names) - 1) + ["eog"])
        raw = RawArray(data, info)
        y = rng.permutation([1, 2] * (trials // 2))
        ev = np.array([[int((2 + 7 * k) * sfreq), 0, int(y[k])] for k in range(trials)])
        raw._fake_events = ev
        runs[str(r)] = raw
    return runs


class BNCI2014_001:
    code = "BNCI2014-001"

    def __init__(self, **kw):
        self.subject_list = list(range(1, 10))
        self.event_id = dict(BNCI["event_id"])
        self.interval = list(BNCI["interval"])
        self.paradigm = "imagery"

    def get_data(self, subjects=None, **kw):
        BNCI["gets"] += 1
        return {s: {"0train": {k: v.copy() for k, v in BNCI["raws"].items()}} for s in subjects}


class LeftRightImagery:
    def __init__(self, fmin=8, fmax=32, tmin=0.0, tmax=None, resample=None, channels=None, **kw):
        self.channels = channels

    def used_events(self, ds):
        return {"left_hand": ds.event_id["left_hand"], "right_hand": ds.event_id["right_hand"]}

    def get_data(self, dataset=None, subjects=None, **kw):
        raise RuntimeError("fake MOABB: the paradigm itself is not modelled")


class SetRawAnnotations:
    def __init__(self, event_id, interval):
        self.event_id = event_id

    def transform(self, raw, y=None):
        return raw


class RawToEvents:
    def __init__(self, event_id, interval, **kw):
        self.codes = set(event_id.values())

    def transform(self, raw, y=None):
        ev = getattr(raw, "_fake_events", np.zeros((0, 3), int))
        return ev[np.isin(ev[:, 2], list(self.codes))]


def install():
    mne = types.ModuleType("mne")
    mne.__version__ = VERSION["mne"]
    mne.Annotations, mne.create_info, mne.Epochs, mne.pick_channels = Annotations, create_info, Epochs, pick_channels
    mne.set_log_level = lambda *a, **k: None
    mne.get_config = lambda *a, **k: None
    io = types.ModuleType("mne.io")
    io.RawArray, io.read_raw_brainvision = RawArray, read_raw_brainvision
    filt = types.ModuleType("mne.filter")

    def filter_data(data, sfreq, l_freq, h_freq, **kw):
        nyq = sfreq / 2.0
        sos = butter(4, [l_freq / nyq, min(h_freq / nyq, 0.99)], btype="bandpass", output="sos")
        return sosfiltfilt(sos, np.asarray(data, float), axis=-1, padlen=min(150, np.asarray(data).shape[-1] - 1))
    filt.filter_data = filter_data
    prep = types.ModuleType("mne.preprocessing")
    prep.ICA = object
    mne.io, mne.filter, mne.preprocessing = io, filt, prep
    moabb = types.ModuleType("moabb")
    moabb.__version__ = VERSION["moabb"]
    moabb.__file__ = "/fake/moabb/__init__.py"
    dsm = types.ModuleType("moabb.datasets")
    dsm.BNCI2014_001 = BNCI2014_001
    pre = types.ModuleType("moabb.datasets.preprocessing")
    pre.SetRawAnnotations, pre.RawToEvents = SetRawAnnotations, RawToEvents
    fake = types.ModuleType("moabb.datasets.fake")
    par = types.ModuleType("moabb.paradigms")
    par.LeftRightImagery = LeftRightImagery
    moabb.datasets, moabb.paradigms = dsm, par
    dsm.preprocessing, dsm.fake = pre, fake
    sys.modules.update({"mne": mne, "mne.io": io, "mne.filter": filt, "mne.preprocessing": prep, "moabb": moabb,
                        "moabb.datasets": dsm, "moabb.datasets.preprocessing": pre, "moabb.datasets.fake": fake,
                        "moabb.paradigms": par})
