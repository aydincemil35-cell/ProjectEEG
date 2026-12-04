"""Fake OpenNeuro / figshare servers and synthetic v4.7 source files (TEST USE ONLY).

Server.urlopen replaces loaders47._urlopen: POST to the OpenNeuro GraphQL URL returns the snapshot listing, GET of the
figshare API URL returns the version listing, GET of a file URL returns the file (with an S3-style ETag = MD5 for
ds007221). Files live in a 'remote' folder on disk. write_ds007221 / write_ma2022 make small datasets with the documented
layout (BrainVision runs with events.tsv / channels.tsv / recordings.tsv; EDF + events.tsv + MAT + channels.tsv).
"""
import io
import os
import json
import hashlib

import numpy as np

import fake_mne47 as fm

MA_CH = ["FP1", "FP2", "FZ", "F3", "F4", "F7", "F8", "FC1", "FC2", "FC5", "FC6", "CZ", "C3", "C4", "T3", "T4", "A1", "A2",
         "CP1", "CP2", "CP5", "CP6", "PZ", "P3", "P4", "T5", "T6", "PO3", "PO4", "OZ", "O1", "O2"]


class _Resp:
    def __init__(self, data, headers=None):
        self._b = io.BytesIO(data)
        self.headers = headers or {}

    def read(self, n=-1):
        return self._b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Server:
    def __init__(self, remote):
        self.remote = remote
        self.ds_files = {}         # filename -> local path (ds007221)
        self.fs_files = {}         # filename -> local path (figshare)
        self.requests = []
        self.fail_once = set()     # urls that fail the first time
        self.corrupt = set()       # urls that serve wrong bytes

    def add_ds(self, rel, path):
        self.ds_files[rel] = path

    def add_fs(self, name, path):
        self.fs_files[name] = path

    def ds_listing(self):
        out = []
        for rel, p in sorted(self.ds_files.items()):
            out.append({"filename": rel, "size": os.path.getsize(p), "id": rel,
                        "urls": [f"https://s3.fake/openneuro.org/ds007221/{rel}"]})
        return out

    def fs_listing(self):
        out = []
        for i, (name, p) in enumerate(sorted(self.fs_files.items())):
            out.append({"id": 1000 + i, "name": name, "size": os.path.getsize(p), "computed_md5": _md5(p),
                        "download_url": f"https://ndownloader.fake/files/{1000 + i}"})
        return out

    def urlopen(self, req, timeout=60):
        url = req.full_url
        self.requests.append((req.get_method(), url))
        if url in self.fail_once:
            self.fail_once.discard(url)
            raise ConnectionError("Connection reset by peer (simulated)")
        if "graphql" in url:
            q = json.loads(req.data.decode())["query"]
            assert 'datasetId: "ds007221"' in q and 'tag: "1.0.3"' in q and "recursive: true" in q, q
            body = {"data": {"snapshot": {"id": "ds007221:1.0.3", "files": self.ds_listing()}}}
            return _Resp(json.dumps(body).encode())
        if "api.figshare.com" in url:
            body = {"id": 19228725, "version": 1, "doi": "10.6084/m9.figshare.19228725.v1", "files": self.fs_listing()}
            return _Resp(json.dumps(body).encode())
        if url.startswith("https://s3.fake/openneuro.org/ds007221/"):
            rel = url[len("https://s3.fake/openneuro.org/ds007221/"):]
            p = self.ds_files[rel]
            b = open(p, "rb").read()
            if url in self.corrupt:
                b = b[:-1] + bytes([(b[-1] + 1) % 256])
            return _Resp(b, {"ETag": '"' + hashlib.md5(open(p, "rb").read()).hexdigest() + '"', "Content-Length": str(len(b))})
        if url.startswith("https://ndownloader.fake/files/"):
            fid = int(url.rsplit("/", 1)[1])
            name = sorted(self.fs_files)[fid - 1000]
            return _Resp(open(self.fs_files[name], "rb").read())
        raise RuntimeError(f"fake server: unknown URL {url}")


def _md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def _tsv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\t".join(header) + "\n")
        for r in rows:
            fh.write("\t".join(str(v) for v in r) + "\n")


# =============================================================================================
# ds007221
# =============================================================================================
DS_CH = fm.GRID + ["Fz", "HEO", "VEO", "Trigger"]


def _labels(rng, kind, n):
    if kind == "graz":
        y = np.array(["left_hand", "right_hand", "feet", "rest"] * (n // 4), dtype=object)
        return y[rng.permutation(len(y))]
    if kind == "blocked":
        return np.array([("left_hand" if (k // 10) % 2 == 0 else "right_hand") for k in range(n)], dtype=object)
    y = np.array(["left_hand", "right_hand"] * (n // 2), dtype=object)
    return y[rng.permutation(len(y))]


def write_ds007221(server, remote, spec, sfreq):
    """spec: {subject: {'group': 'graz'|'hybrid'|'hybridonline', 'scale': factor (optional, 4.7.2 tests), 'sessions': {ses:
    {'runs': n, 'trials': {run: n}, 'missing': [run], 'dup': bool, 'order': 'random'|'blocked'}}}}."""
    rows = []
    for sub, sp in sorted(spec.items()):
        sl = f"sub-{sub:02d}"
        rng = np.random.default_rng(700 + sub)
        for ses, ss in sp["sessions"].items():
            scans = []
            for run in range(1, ss["runs"] + 1):
                if sp["group"] == "graz":
                    task, acq, kind, types = "graz", "N/A", "graz", "left_hand,right_hand,feet,rest"
                    stem = f"{sl}_{ses}_task-graz_run-{run:02d}"
                else:
                    task, acq, kind, types = sp["group"], "graz", ss.get("order", "lr"), "left_hand,right_hand"
                    stem = f"{sl}_{ses}_task-{task}_acq-graz_run-{run:02d}"
                n_doc = 40
                n = ss.get("trials", {}).get(run, n_doc)
                labs = _labels(rng, kind, n)
                onsets = 3.0 + 6.0 * np.arange(n)
                n_samp = int((onsets[-1] + 7.0) * sfreq)
                data = 10 * rng.standard_normal((len(DS_CH), n_samp)) + np.arange(len(DS_CH))[:, None]
                for k, lab in enumerate(labs):     # a little lateralised mu power so the timing check has something
                    if lab in ("left_hand", "right_hand"):
                        a = int((onsets[k] + 0.5) * sfreq)
                        b = int((onsets[k] + 4.0) * sfreq)
                        ch = DS_CH.index("C4" if lab == "left_hand" else "C3")
                        data[ch, a:b] *= 0.7
                data = data * float(sp.get("scale", 1.0))     # 4.7.2 tests: values stored 1e6 too large, as in ds007221
                d = os.path.join(remote, "ds", sl, ses, "eeg")
                os.makedirs(d, exist_ok=True)
                base = os.path.join(d, stem + "_eeg")
                fm.write_brainvision(base, DS_CH, data, sfreq)
                ev_rows = []
                for k, lab in enumerate(labs):
                    code = {"left_hand": 1, "right_hand": 2, "feet": 3, "rest": 4}[lab]
                    r = [f"{onsets[k]:.3f}", "0.0", lab, code, int(round(onsets[k] * sfreq))]
                    ev_rows.append(r)
                    if ss.get("dup"):
                        ev_rows.append(r)
                _tsv(os.path.join(d, stem + "_events.tsv"), ["onset", "duration", "trial_type", "value", "sample"], ev_rows)
                _tsv(os.path.join(d, stem + "_channels.tsv"), ["name", "type", "units"], [[c, "EEG", "uV"] for c in DS_CH])
                for ext in ("_eeg.vhdr", "_eeg.vmrk", "_eeg.eeg", "_events.tsv", "_channels.tsv"):
                    rel = f"{sl}/{ses}/eeg/{stem}{ext}"
                    if ext == "_eeg.eeg" and run in ss.get("missing", []):
                        continue
                    server.add_ds(rel, os.path.join(d, stem + ext))
                rows.append([sl, ses, task, acq, run, n_doc, f"{sfreq:.1f}", len(DS_CH), f"{n_samp / sfreq:.1f}", 50, "nose",
                             types, stem])
                scans.append([f"eeg/{stem}_eeg.vhdr", f"2025-0{1 + int(ses[-1])}-1{run}T10:00:00"])
            if sp["group"] == "hybridonline":     # an online run (not used) listed twice, as in the real recordings.tsv
                stem = f"{sl}_{ses}_task-hybridonline_acq-grazonline_run-01"
                rows.append([sl, ses, "hybridonline", "grazonline", 1, 40, f"{sfreq:.1f}", len(DS_CH), "300.0", 50, "nose",
                             "left_hand,right_hand", stem])
                rows.append(rows[-1])
            sp_ = os.path.join(remote, "ds", sl, ses, f"{sl}_{ses}_scans.tsv")
            _tsv(sp_, ["filename", "acq_time"], scans)
            server.add_ds(f"{sl}/{ses}/{sl}_{ses}_scans.tsv", sp_)
    rec = os.path.join(remote, "ds", "recordings.tsv")
    _tsv(rec, ["subject", "session", "task", "acquisition", "run", "trial_count", "sampling_freq", "n_channels",
               "duration_sec", "line_freq", "reference", "event_types", "file"], rows)
    server.add_ds("recordings.tsv", rec)
    for f, txt in (("dataset_description.json", '{"Name": "fake", "DatasetDOI": "10.18112/openneuro.ds007221.v1.0.3"}'),
                   ("participants.tsv", "participant_id\tsource\n"), ("README.md", "fake\n"), ("CHANGES", "1.0.3\n")):
        p = os.path.join(remote, "ds", f)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(txt)
        server.add_ds(f, p)


# =============================================================================================
# Ma2022 (EDF, events.tsv, MAT)
# =============================================================================================
def write_edf(path, labels, data_uV, sfreq, blank=(), annotations=True):
    """EDF with 1 s records, digital -32768..32767 for +-500 uV; channels in 'blank' get empty calibration fields."""
    ns = len(labels) + (1 if annotations else 0)
    spr = int(sfreq)
    n_rec = data_uV.shape[1] // spr
    lab = list(labels) + (["EDF Annotations"] if annotations else [])
    pmin, pmax, dmin, dmax = -500.0, 500.0, -32768, 32767

    def f(v, w):
        s = str(v)
        return (s + " " * w)[:w]
    hdr = f("0", 8) + f("X", 80) + f("Startdate X", 80) + f("01.01.22", 8) + f("00.00.00", 8) + f(256 * (ns + 1), 8)
    hdr += f("", 44) + f(n_rec, 8) + f(1, 8) + f(ns, 4)
    sh = "".join(f(x, 16) for x in lab) + "".join(f("AgAgCl", 80) for _ in lab)
    sh += "".join(f("uV" if x not in blank else "", 8) for x in lab)
    sh += "".join(f(pmin if x not in blank else "", 8) for x in lab) + "".join(f(pmax if x not in blank else "", 8) for x in lab)
    sh += "".join(f(dmin if x not in blank else "", 8) for x in lab) + "".join(f(dmax if x not in blank else "", 8) for x in lab)
    sh += "".join(f("HP:0.5Hz", 80) for _ in lab) + "".join(f(spr if i < len(labels) else 8, 8) for i in range(ns))
    sh += "".join(f("", 32) for _ in lab)
    cal = (pmax - pmin) / (dmax - dmin)
    dig = np.clip(np.round((np.asarray(data_uV) - pmin) / cal + dmin), dmin, dmax).astype("<i2")
    phys = (dig.astype(np.float64) - dmin) * cal + pmin
    with open(path, "wb") as fh:
        fh.write((hdr + sh).encode("latin-1"))
        for r in range(n_rec):
            for i in range(len(labels)):
                fh.write(dig[i, r * spr:(r + 1) * spr].tobytes())
            if annotations:
                fh.write(np.zeros(8, "<i2").tobytes())
    return phys


def write_ma2022(server, remote, spec, sfreq, mat_flip=False):
    """spec: {subject: {ses: {'trials': n, 'timeline': 'edf'|'original'}}}. Returns {(sub, ses): labels}."""
    from scipy.io import savemat
    d = os.path.join(remote, "fs")
    os.makedirs(d, exist_ok=True)
    win = int(round(4 * sfreq))
    out = {}
    for sub, sess in sorted(spec.items()):
        rng = np.random.default_rng(900 + sub)
        for ses, ss in sess.items():
            n = ss.get("trials", 76)
            y = rng.permutation(np.array([1, 2] * (n // 2)))
            data = 8 * rng.standard_normal((len(MA_CH), n * win)) + np.arange(len(MA_CH))[:, None] * 0.1
            stem = f"sub-{sub:03d}_{ses}_task_motorimagery"
            blank = ("A2",) if (sub, ses) == (1, "ses-01") else ()
            phys = write_edf(os.path.join(d, stem + "_eeg.edf"), MA_CH, data, sfreq, blank=blank)
            on = (np.arange(n) * 4.0) if ss.get("timeline", "edf") == "edf" else (2.0 + 8.0 * np.arange(n))
            _tsv(os.path.join(d, stem + "_events.tsv"), ["onset", "duration", "trial_type", "value"],
                 [[f"{on[k]:.3f}", "4.0", {1: "left_hand", 2: "right_hand"}[int(y[k])], int(y[k])] for k in range(n)])
            server.add_fs(stem + "_eeg.edf", os.path.join(d, stem + "_eeg.edf"))
            server.add_fs(stem + "_events.tsv", os.path.join(d, stem + "_events.tsv"))
            if (sub, ses) == (1, "ses-01"):
                trials = np.stack([phys[:, k * win:(k + 1) * win] for k in range(n)]).astype(np.float32)
                labs = (3 - y) if mat_flip else y
                savemat(os.path.join(d, stem + "_eeg.mat"), {"data": trials, "labels": labs.astype(float),
                                                             "fs": float(sfreq)})
                server.add_fs(stem + "_eeg.mat", os.path.join(d, stem + "_eeg.mat"))
            out[(sub, ses)] = y
    p = os.path.join(d, "task-motorimagery_channels.tsv")
    _tsv(p, ["name", "type", "units"], [[c, "EEG", "uV"] for c in MA_CH])
    server.add_fs("task-motorimagery_channels.tsv", p)
    return out
