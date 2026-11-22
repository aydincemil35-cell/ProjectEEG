"""
ProjectEEG v4.7 - readers and the raw-to-epochs function for data outside MOABB (docs/CONFIRMATORY_PLAN_V47.md,
sections 3.2-3.4 and 12).

  raw_to_epochs      MOABB LeftRightImagery at the pinned commit, step by step with MNE (plan 12, item 1); used for every
                     v4.7 dataset and, on BNCI2014_001 subject 1, for the loader equivalence check (plan 3.4, rule 1)
  read_edf           a small EDF reader (NumPy) for the Ma2022 figshare files (plan 12, item 5)
  read_brainvision   the ds007221 runs through MNE, non-EEG channels set to misc (plan 12, item 3)
  events             ds007221 and Ma2022 events.tsv, with their audits (plan 3.4 item 3, 12 items 3-5 and 8)
  mat_crosscheck     the Ma2022 probe session: EDF trials against the authors' MAT file (plan 12, item 6)
  erd_timecourse     the timing check of ds007221 (plan 6, item 8; 12, item 13)
  listings, fetch    pinned file lists (OpenNeuro API, figshare API) and downloads with size / MD5 checks (plan 12, item 10)

MNE is imported inside the functions (the analysis environment imports this module only for its NumPy helpers). Nothing
here looks at a classification result.
"""
import os
import io
import json
import time
import hashlib

import numpy as np

from config import SENSORIMOTOR_21_CHANNELS
from v47_settings import V47

GRID = list(SENSORIMOTOR_21_CHANNELS)


class AuditError(RuntimeError):
    """A probe audit or a data check failed (the caller decides: exclusion, not usable, or stop)."""


# =============================================================================================
# Channels
# =============================================================================================
def grid_map(ch_names):
    """{grid name: raw name} for the grid channels present (names normalised as data_io does), in grid order."""
    from data_io import normalize_channel_name
    have = {}
    for c in ch_names:
        k = normalize_channel_name(c).upper()
        if k not in have:
            have[k] = c
    return {g: have[g.upper()] for g in GRID if g.upper() in have}


# =============================================================================================
# The raw-to-epochs function (plan 12, item 1)
# =============================================================================================
def _keep_annotation(desc):
    d = str(desc).strip().lower()
    return d.startswith("bad") or d == "edge boundary"


def window_slice(n_total, sfreq):
    """The window of data_io._moabb_subject_arrays: samples round(0.5 x sfreq) to round(4.0 x sfreq) after the interval
    start (the same arithmetic, including its fallbacks)."""
    t0, t1 = V47["prep"]["window"]
    start = min(max(0, int(round(t0 * sfreq))), max(0, n_total - 16))
    end = min(n_total, int(round(t1 * sfreq)))
    if end - start < 16:
        start, end = 0, n_total
    return start, end


def n_times_in_window(tmin, tmax, sfreq):
    """MOABB _n_times_in_window: the number of samples mne.Epochs gives for [tmin, tmax] at sfreq."""
    return int(round(tmax * sfreq)) - int(round(tmin * sfreq)) + 1


def raw_to_epochs(raw, events, event_id, interval, channels):
    """Epochs of one run in the project format.

    raw       mne.io.Raw (preloaded); not changed
    events    (n, 3) int array, MNE events at t0 (sample index including raw.first_samp)
    event_id  {"left_hand": code, "right_hand": code}
    interval  [start, end] s after t0 (the MOABB dataset interval)
    channels  raw channel names, in the order wanted (grid order)
    Returns (X (n, ch, samples) float32 microvolts, y (n,) int64 with 1 = right hand, selection (indices of the events
    kept), info). Steps as MOABB LeftRightImagery at the pinned commit (plan 12, item 1)."""
    import mne
    prep = V47["prep"]
    events = np.asarray(events, dtype=int).reshape(-1, 3)
    codes = {int(v): k for k, v in event_id.items()}
    r = raw.copy().pick(list(channels))
    ann = r.annotations
    keep = [i for i, d in enumerate(ann.description) if _keep_annotation(d)] if ann is not None and len(ann) else []
    r.set_annotations(ann[keep] if keep else None)
    r.filter(l_freq=prep["l_freq"], h_freq=prep["h_freq"], method=prep["method"], picks="data", verbose=False)
    picks = mne.pick_channels(r.ch_names, include=list(channels), ordered=True)
    if len(picks) != len(channels):
        raise AuditError(f"channels missing after picking: {sorted(set(channels) - set(r.ch_names))}")
    tmin, tmax = float(interval[0]), float(interval[1])
    ep = mne.Epochs(r, events, event_id={k: int(v) for k, v in event_id.items()}, tmin=tmin, tmax=tmax, proj=False,
                    baseline=None, preload=True, verbose=False, picks=picks, event_repeated="drop", on_missing="ignore",
                    reject_by_annotation=True)
    sf = float(prep["target_sfreq"])
    n_win = n_times_in_window(tmin, tmax, sf)
    ep.resample(sfreq=sf, verbose=False)
    X = np.asarray(ep.get_data()) * float(prep["unit_factor"])
    X = X[:, :, :n_win]
    start, end = window_slice(X.shape[2], sf)
    X = X[:, :, start:end].astype(np.float32, copy=False)
    lab = np.array([codes[int(c)] for c in ep.events[:, 2]], dtype=object)
    y = np.array([1 if str(v).lower().startswith("right") else 0 for v in lab], dtype=np.int64)
    sel = np.asarray(ep.selection, dtype=int)
    info = {"events": int(len(events)), "epochs": int(len(y)), "dropped": int(len(events) - len(y)),
            "samples_after_resample": int(min(len(ep.times), n_win)), "window": [int(start), int(end)]}
    return X, y, sel, info


# =============================================================================================
# events.tsv
# =============================================================================================
def read_tsv(path):
    import pandas as pd
    return pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False)


def _label_of(row):
    """'left_hand' / 'right_hand' / other text, from trial_type, else from value (1 left, 2 right)."""
    tt = str(row.get("trial_type", "")).strip().lower()
    if tt in ("left_hand", "left", "lefthand", "left hand"):
        return "left_hand"
    if tt in ("right_hand", "right", "righthand", "right hand"):
        return "right_hand"
    if tt in ("", "n/a", "nan") or tt.replace(".", "", 1).isdigit():
        v = str(row.get("value", "")).strip() if tt in ("", "n/a", "nan") else tt
        try:
            v = int(float(v))
        except ValueError:
            return ""
        return {1: "left_hand", 2: "right_hand"}.get(v, f"value {v}")
    return tt


def run_events(df, sfreq, first_samp=0):
    """Events of one ds007221 run (plan 12, items 3 and 8). Returns (events (n, 3) of the left/right trials, labels of
    every class event after collapsing duplicates, audit dict)."""
    rows = []
    for _, r in df.iterrows():
        lab = _label_of(r)
        if not lab:
            continue
        s = str(r.get("sample", "")).strip()
        try:
            samp = int(round(float(s)))
        except ValueError:
            samp = int(round(float(r["onset"]) * sfreq))
        rows.append((samp, lab))
    n_rows = len(rows)
    seen, uniq = set(), []
    for samp, lab in rows:
        if (samp, lab) in seen:
            continue
        seen.add((samp, lab))
        uniq.append((samp, lab))
    uniq.sort(key=lambda t: t[0])
    samples = np.array([s for s, _ in uniq], dtype=int)
    gaps = np.diff(samples) / float(sfreq) if len(samples) > 1 else np.array([np.inf])
    tol = 0.5 / float(sfreq)
    lr = [(s, lab) for s, lab in uniq if lab in V47["classes"]]
    code = {"left_hand": 1, "right_hand": 2}
    ev = np.array([[s + int(first_samp), 0, code[lab]] for s, lab in lr], dtype=int).reshape(-1, 3)
    counts = {}
    for _, lab in uniq:
        counts[lab] = counts.get(lab, 0) + 1
    audit = {"rows": int(n_rows), "duplicates_collapsed": int(n_rows - len(uniq)), "class_events": int(len(uniq)),
             "left_right": int(len(lr)), "counts": counts,
             "increasing": bool(np.all(np.diff(samples) > 0)) if len(samples) > 1 else True,
             "min_gap_s": float(np.min(gaps)) if len(gaps) else float("inf"),
             "gaps_ok": bool(np.all(gaps >= float(V47["rules"]["min_onset_gap_s"]) - tol))}
    return ev, [lab for _, lab in uniq], audit


def ma2022_events(df, n_samples, sfreq):
    """Trials of one Ma2022 session on the EDF timeline (plan 12, item 5). Returns (events (n, 3) with t0 samples,
    audit dict). Raises AuditError if neither the onsets nor consecutive 4 s windows fit the file."""
    n_win = int(V47["mat_crosscheck"]["samples"])
    rows = []
    for _, r in df.iterrows():
        lab = _label_of(r)
        if lab not in V47["classes"]:
            continue
        on = str(r.get("onset", "")).strip()
        rows.append((float(on) if on not in ("", "n/a") else float(r["sample"]) / float(sfreq), lab))
    rows.sort(key=lambda t: t[0])
    if not rows:
        raise AuditError("events.tsv: no left- or right-hand trial")
    onsets = np.array([o for o, _ in rows])
    starts = np.round(onsets * sfreq).astype(int)
    fits = bool(np.all(starts >= 0) and np.all(starts + n_win <= n_samples) and np.all(np.diff(starts) >= n_win))
    if fits:
        mode = "onsets"
    elif n_samples == n_win * len(rows):
        mode = "consecutive windows"
        starts = np.arange(len(rows)) * n_win
    else:
        raise AuditError(f"events.tsv: {len(rows)} trials do not fit the EDF ({n_samples} samples): the onsets are not on "
                         f"its timeline and it does not hold {n_win} samples per trial")
    code = {"left_hand": 1, "right_hand": 2}
    ev = np.array([[s, 0, code[lab]] for s, (_, lab) in zip(starts, rows)], dtype=int)
    gaps = np.diff(starts) / float(sfreq) if len(starts) > 1 else np.array([np.inf])
    tol = 0.5 / float(sfreq)
    audit = {"mode": mode, "left_right": int(len(rows)), "counts": {k: sum(1 for _, l in rows if l == k) for k in V47["classes"]},
             "increasing": bool(np.all(np.diff(onsets) > 0)) if len(onsets) > 1 else True,
             "min_gap_s": float(np.min(gaps)) if len(gaps) else float("inf"),
             "gaps_ok": bool(np.all(gaps >= float(V47["rules"]["min_onset_gap_s"]) - tol)),
             "samples": int(n_samples)}
    return ev, audit


# =============================================================================================
# EDF (Ma2022)
# =============================================================================================
_UNITS = {"uv": 1e-6, "µv": 1e-6, "μv": 1e-6, "mv": 1e-3, "v": 1.0, "nv": 1e-9, "": 1e-6}


def read_edf(path):
    """{'labels', 'sfreq' (per signal), 'data' (n_signals, n_samples) volts (NaN rows where calibration is invalid),
    'valid' (bool per signal), 'quant_uV' (per signal), 'units', 'n_records', 'record_s'}. The 'EDF Annotations' signal is
    skipped. Plain EDF and EDF+ C (continuous)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    hdr = raw[:256].decode("latin-1")
    n_header = int(hdr[184:192].strip())
    n_records = int(hdr[236:244].strip())
    record_s = float(hdr[244:252].strip())
    ns = int(hdr[252:256].strip())
    sh = raw[256:n_header].decode("latin-1")

    def field(offset, width):
        return [sh[offset + i * width: offset + (i + 1) * width].strip() for i in range(ns)]
    o = 0
    labels = field(o, 16)
    o += 16 * ns
    o += 80 * ns                       # transducer
    units = field(o, 8)
    o += 8 * ns
    pmin, pmax = field(o, 8), field(o + 8 * ns, 8)
    o += 16 * ns
    dmin, dmax = field(o, 8), field(o + 8 * ns, 8)
    o += 16 * ns
    o += 80 * ns                       # prefiltering
    spr = [int(v) for v in field(o, 8)]
    rec_len = int(sum(spr))
    body = np.frombuffer(raw, dtype="<i2", offset=n_header)
    n_rec_file = len(body) // rec_len
    if n_records < 0 or n_records > n_rec_file:
        n_records = n_rec_file
    body = body[: n_records * rec_len].reshape(n_records, rec_len)
    keep = [i for i, lab in enumerate(labels) if "annotation" not in lab.lower()]
    sf = [spr[i] / record_s for i in range(ns)]
    starts = np.concatenate([[0], np.cumsum(spr)])
    n_samp = {i: spr[i] * n_records for i in keep}
    n_max = max(n_samp.values()) if n_samp else 0
    data = np.full((len(keep), n_max), np.nan)
    valid, quant = [], []
    for j, i in enumerate(keep):
        dig = body[:, starts[i]:starts[i + 1]].reshape(-1).astype(np.float64)
        try:
            p0, p1, d0, d1 = float(pmin[i]), float(pmax[i]), float(dmin[i]), float(dmax[i])
            ok = (p1 != p0) and (d1 != d0) and np.isfinite([p0, p1, d0, d1]).all()
        except ValueError:
            ok = False
        u = units[i].strip().lower()
        if ok and u not in _UNITS:
            ok = False
        if not ok:
            valid.append(False)
            quant.append(np.nan)
            continue
        cal = (p1 - p0) / (d1 - d0)
        scale = _UNITS[u]
        data[j, : len(dig)] = (dig * cal + (p0 - d0 * cal)) * scale
        valid.append(True)
        quant.append(abs(cal) * scale * 1e6)
    return {"labels": [labels[i] for i in keep], "sfreq": [sf[i] for i in keep], "data": data, "valid": valid,
            "quant_uV": quant, "units": [units[i] for i in keep], "n_records": int(n_records), "record_s": record_s}


def edf_raw(edf, channels, sfreq, onsets_samples=None):
    """mne.io.RawArray of the given EDF labels (volts, type eeg) with an 'EDGE boundary' annotation at every trial onset
    after the first (plan 12, item 5; as MOABB's Ma2022 loader)."""
    import mne
    idx = [edf["labels"].index(c) for c in channels]
    data = edf["data"][idx]
    info = mne.create_info(list(channels), float(sfreq), ch_types="eeg")
    raw = mne.io.RawArray(data, info, verbose=False)
    if onsets_samples is not None and len(onsets_samples) > 1:
        on = np.asarray(sorted(onsets_samples)[1:], dtype=float) / float(sfreq)
        raw.set_annotations(mne.Annotations(onset=on, duration=np.zeros(len(on)), description=["EDGE boundary"] * len(on)))
    return raw


# =============================================================================================
# BrainVision (ds007221)
# =============================================================================================
def read_brainvision(vhdr):
    """The run through MNE (preloaded), HEO/VEO/EKG/EMG/Trigger set to misc (plan 12, item 3)."""
    import mne
    raw = mne.io.read_raw_brainvision(vhdr, preload=True, verbose=False)
    non = {c for c in V47["ds007221"]["non_eeg_channels"]}
    mapping = {c: "misc" for c in raw.ch_names if c in non}
    if mapping:
        raw.set_channel_types(mapping, verbose=False)
    return raw


# =============================================================================================
# The MAT cross-check (Ma2022 probe session; plan 12, item 6)
# =============================================================================================
def read_mat(path):
    """{variable: value} of a MAT file (pymatreader for v5 and v7.3 files; SciPy as a fallback)."""
    try:
        from pymatreader import read_mat as _rm
        return _rm(path)
    except ImportError:
        from scipy.io import loadmat
        d = loadmat(path, squeeze_me=True)
        return {k: v for k, v in d.items() if not k.startswith("__")}


def _numeric_arrays(d, prefix=""):
    out = {}
    for k, v in (d or {}).items():
        name = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_numeric_arrays(v, name + "."))
        else:
            try:
                a = np.asarray(v)
            except Exception:
                continue
            if a.dtype.kind in "fiub" and a.size:
                out[name] = a
    return out


def mat_trials(mat, n_trials, n_channels, n_samples):
    """(data (trials, channels, samples), labels (trials,), names) from the MAT variables: the only 3-D numeric array with
    axes of these sizes and the only numeric vector of n_trials entries with two distinct values. AuditError otherwise."""
    arrs = _numeric_arrays(mat)
    cands = []
    for name, a in arrs.items():
        if a.ndim != 3:
            continue
        sizes = list(a.shape)
        perms = []
        import itertools
        for p in itertools.permutations(range(3)):
            if (sizes[p[0]], sizes[p[1]], sizes[p[2]]) == (n_trials, n_channels, n_samples):
                perms.append(p)
        if len(perms) == 1:
            cands.append((name, np.transpose(a, perms[0])))
        elif len(perms) > 1:
            raise AuditError(f"MAT variable {name} {a.shape}: its axes cannot be told apart")
    if len(cands) != 1:
        raise AuditError(f"MAT file: {len(cands)} arrays of shape (trials {n_trials}, channels {n_channels}, samples "
                         f"{n_samples}); variables: {', '.join(f'{k} {tuple(v.shape)}' for k, v in arrs.items())}")
    labs = [(k, np.asarray(v).reshape(-1)) for k, v in arrs.items()
            if np.asarray(v).squeeze().ndim == 1 and np.asarray(v).size == n_trials and len(np.unique(v)) == 2]
    if len(labs) != 1:
        raise AuditError(f"MAT file: {len(labs)} label vectors of {n_trials} entries with two values")
    lv = labs[0][1].astype(float)
    vals = sorted(np.unique(lv))
    if vals == [1.0, 2.0]:
        y = (lv == 2.0).astype(np.int64)
    elif vals == [0.0, 1.0]:
        y = (lv == 1.0).astype(np.int64)
    else:
        raise AuditError(f"MAT labels {labs[0][0]} have values {vals} (expected 1/2 or 0/1)")
    return cands[0][1].astype(np.float64), y, (cands[0][0], labs[0][0])


def mat_crosscheck(edf, events, edf_y, mat, grid_names):
    """Plan 12, item 6. edf: read_edf output; events: (n, 3) t0 samples; edf_y: labels from events.tsv; grid_names: EDF
    labels of the grid channels. Returns (ok, record)."""
    n = len(events)
    n_win = int(V47["mat_crosscheck"]["samples"])
    tol = float(V47["mat_crosscheck"]["max_diff_sd_fraction"])
    rec = {"edf_trials": int(n)}
    try:
        D, y_mat, names = mat_trials(mat, n, len(edf["labels"]), n_win)
    except AuditError as ex:
        rec["reason"] = str(ex)
        return False, rec
    rec.update({"mat_variables": list(names), "mat_trials": int(len(y_mat))})
    if not np.array_equal(np.asarray(edf_y, dtype=np.int64), y_mat):
        rec["reason"] = f"labels differ in {int(np.sum(np.asarray(edf_y) != y_mat))} of {n} trials"
        return False, rec
    med_sd = float(np.median(np.std(D, axis=-1)))
    if 0.0 < med_sd < 1e-2:
        D = D * 1e6
        rec["mat_unit"] = "volts (x 1e6)"
    else:
        rec["mat_unit"] = "microvolts"
    worst, steps = 0.0, []
    for nm in grid_names:
        i = edf["labels"].index(nm)
        x = np.stack([edf["data"][i, s: s + n_win] for s in events[:, 0]]) * 1e6
        m = D[:, i, :]
        sd = float(np.std(m))
        d = float(np.max(np.abs(x - m))) / sd if sd > 0 else np.inf
        worst = max(worst, d)
        q = edf["quant_uV"][i]
        steps.append(float(np.max(np.abs(x - m)) / q) if q and np.isfinite(q) and q > 0 else np.nan)
    rec.update({"max_diff_sd": worst, "max_diff_quant_steps": float(np.nanmax(steps)) if steps else np.nan,
                "quant_uV": [float(edf["quant_uV"][edf["labels"].index(nm)]) for nm in grid_names]})
    ok = bool(worst <= tol)
    if not ok:
        rec["reason"] = f"signal differs from the MAT file by {worst:.4f} SD (> {tol})"
    return ok, rec


# =============================================================================================
# Timing check (plan 6, item 8; 12, item 13)
# =============================================================================================
def erd_timecourse(raw, events, channels):
    """(bands, channels, bins) dB relative to the baseline, from -2 to +6 s around t0. channels: raw names of C3, C4."""
    import mne
    e = V47["erd"]
    out = []
    r0 = raw.copy().pick(list(channels))
    ann = r0.annotations
    keep = [i for i, d in enumerate(ann.description) if _keep_annotation(d)] if ann is not None and len(ann) else []
    r0.set_annotations(ann[keep] if keep else None)
    sf = float(r0.info["sfreq"])
    bins = int(round((e["tmax"] - e["tmin"]) / e["bin_s"]))
    for band in ("mu", "beta"):
        lo, hi = e["bands"][band]
        r = r0.copy().filter(l_freq=lo, h_freq=hi, method="iir", picks="data", verbose=False)
        ep = mne.Epochs(r, events, tmin=e["tmin"], tmax=e["tmax"], proj=False, baseline=None, preload=True, verbose=False,
                        event_repeated="drop", on_missing="ignore", reject_by_annotation=True)
        p = np.mean(np.asarray(ep.get_data()) ** 2, axis=0)                     # (channels, samples)
        n_bin = int(round(e["bin_s"] * sf))
        pb = np.stack([p[:, k * n_bin:(k + 1) * n_bin].mean(axis=1) for k in range(bins)], axis=1)
        t = e["tmin"] + (np.arange(bins) + 0.5) * e["bin_s"]
        base = (t >= e["baseline"][0]) & (t < e["baseline"][1])
        out.append(10.0 * np.log10(pb / pb[:, base].mean(axis=1, keepdims=True)))
    return np.stack(out, axis=0), int(len(ep))


def erd_times():
    e = V47["erd"]
    bins = int(round((e["tmax"] - e["tmin"]) / e["bin_s"]))
    return e["tmin"] + (np.arange(bins) + 0.5) * e["bin_s"]


# =============================================================================================
# Pinned listings and downloads (plan 3.3 and 12, item 10)
# =============================================================================================
USER_AGENT = "ProjectEEG-v4.7 (urllib)"


def _urlopen(req, timeout=60):
    """urllib.request.urlopen (replaced by the tests)."""
    import urllib.request
    return urllib.request.urlopen(req, timeout=timeout)


def _request(url, data=None, headers=None):
    import urllib.request
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    return urllib.request.Request(url, data=data, headers=h, method="POST" if data is not None else "GET")


def openneuro_listing(dataset, tag, api, retries=4):
    """Every file of the snapshot: [{'filename', 'size', 'urls'}] (OpenNeuro GraphQL API, recursive file list)."""
    q = ('query { snapshot(datasetId: "%s", tag: "%s") { id files(recursive: true) { filename urls size id } } }'
         % (dataset, tag))
    body = json.dumps({"query": q}).encode()
    last = None
    for k in range(retries):
        try:
            with _urlopen(_request(api, data=body, headers={"Content-Type": "application/json"}), timeout=120) as resp:
                js = json.loads(resp.read().decode())
            if js.get("errors"):
                raise RuntimeError(f"OpenNeuro API: {js['errors'][0].get('message')}")
            snap = js["data"]["snapshot"]
            if snap is None or str(snap.get("id", "")).split(":")[-1] != tag:
                raise RuntimeError(f"OpenNeuro API: snapshot {dataset}:{tag} not returned")
            files = [{"filename": f["filename"], "size": int(f["size"]) if f.get("size") is not None else None,
                      "urls": list(f.get("urls") or [])} for f in snap["files"]]
            return sorted(files, key=lambda f: f["filename"])
        except Exception as ex:          # network errors: try again
            last = ex
            time.sleep(min(30, 2 ** k))
    raise RuntimeError(f"OpenNeuro listing of {dataset} {tag} failed: {type(last).__name__}: {last}")


def figshare_listing(api, retries=4):
    """[{'filename', 'size', 'urls', 'md5'}] of the figshare version (API)."""
    last = None
    for k in range(retries):
        try:
            with _urlopen(_request(api), timeout=120) as resp:
                js = json.loads(resp.read().decode())
            files = [{"filename": f["name"], "size": int(f["size"]), "urls": [f["download_url"]],
                      "md5": f.get("computed_md5") or f.get("supplied_md5")} for f in js["files"]]
            return sorted(files, key=lambda f: f["filename"]), {k_: js.get(k_) for k_ in ("id", "version", "doi")}
        except Exception as ex:
            last = ex
            time.sleep(min(30, 2 ** k))
    raise RuntimeError(f"figshare listing failed: {type(last).__name__}: {last}")


def file_md5(path, chunk=1 << 22):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def fetch(entry, dest, timeout=120):
    """Downloads one listing entry to dest (plan 12, item 10). Accepted if the size equals the listing's and the MD5 equals
    the listing's (figshare) or the server's plain-MD5 ETag (S3, where given); a size that differs from the listing is
    accepted only when the server's Content-Length and its plain-MD5 ETag both confirm the file (recorded). A file already
    in place with the listing's size (and MD5) is kept. Returns {'bytes', 'md5_checked', 'source', 'listing_size_differs'};
    raises RuntimeError otherwise (the partial file is removed)."""
    size = entry.get("size")
    want_md5 = entry.get("md5")
    if os.path.exists(dest) and size is not None and os.path.getsize(dest) == int(size):
        if want_md5 is None or file_md5(dest) == want_md5:
            return {"bytes": int(size), "md5_checked": want_md5 is not None, "source": "already in place"}
        os.remove(dest)
    if not entry.get("urls"):
        raise RuntimeError(f"{entry['filename']}: the listing gives no URL")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    h = hashlib.md5()
    n = 0
    etag, clen = None, None
    try:
        with _urlopen(_request(entry["urls"][0]), timeout=timeout) as resp:
            hd = getattr(resp, "headers", None) or {}
            etag = (hd.get("ETag") or "").strip('"')
            clen = hd.get("Content-Length")
            with open(tmp, "wb") as fh:
                while True:
                    b = resp.read(1 << 20)
                    if not b:
                        break
                    fh.write(b)
                    h.update(b)
                    n += len(b)
        got = h.hexdigest()
        if want_md5 is not None and got != want_md5:
            raise RuntimeError(f"{entry['filename']}: MD5 {got} differs from the listing's {want_md5}")
        etag_md5 = etag.lower() if (etag and len(etag) == 32 and all(c in "0123456789abcdef" for c in etag.lower())) else None
        if want_md5 is None and etag_md5 is not None and got != etag_md5:
            raise RuntimeError(f"{entry['filename']}: MD5 {got} differs from the server's ETag {etag_md5}")
        differs = size is not None and n != int(size)
        if differs:
            confirmed = etag_md5 is not None and got == etag_md5 and clen is not None and int(clen) == n
            if not confirmed:
                raise RuntimeError(f"{entry['filename']}: {n} bytes received, the listing says {size}")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return {"bytes": n, "md5_checked": want_md5 is not None or etag_md5 is not None, "source": "downloaded",
            "listing_size_differs": bool(differs)}


def sha256_file(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def listing_sha(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def tsv_bytes_to_frame(b):
    import pandas as pd
    return pd.read_csv(io.BytesIO(b), sep="\t", dtype=str, keep_default_na=False)
