"""
ProjectEEG v4.8 - read-only data inventory (release 4.8.0). Analysis environment (numpy and pandas only):

    python code/main.py --v48-inventory C:\\Projeler\\ProjectEEG_v4.4 --v48-inventory C:\\Projeler\\ProjectEEG_v4.5 ...

Every given project folder is read, never written. Found in each folder (settings V48I["sources"]):
  session 1   data/checkpoints: the file data_io would read for each dataset (PhysionetMI: the filter-only file)
  session 2   data/v45_manifest.json + data/session2 (v4.5) and data/v46_manifest.json + data/session2_v46 (v4.6):
              datasets with status 'included'
  v4.7        data/v472_manifest.json + data/v472: every 'usable' subject-session of the corrected v4.7.2 data
  v4.4        data/v44_manifest.json: SHA-256 of the included session-1 checkpoints

Steps:
  1. integrity  every manifest gives its stored hash; every file has the SHA-256 of its manifest; a file found in several
                folders is byte-identical in all of them. Any failure: STOP (exit code 2), nothing is measured.
  2. measures   per subject-session, on the arrays as the analysis code receives them (data_io.ensure_microvolt_scale):
                trials, classes, grid channels, window, trial order (runs z), the first 20 trials, median trial SD
                (stored and as read), flat channels, large trials, covariance rank, SHA-256 of the EEG array and labels
  3. copies     exact copies (same EEG array); near copies inside each dataset (all its sessions together, every channel,
                full window) and across datasets (C3, Cz, C4, first 2.5 s): trial-level correlation as v4.7.2 R3
  4. outputs    results_v48/tables/V48I_*.csv, results_v48/reports/V48I_REPORT.md, results_v48/logs, and the zip
                ProjectEEG_v4.8.0_inventory.zip next to the results folder

Exit code 0 = complete; 1 = an expected dataset or a listed file was not found (outputs written for the rest; run again
with the folder that holds it); 2 = STOP (integrity). No accuracy is computed and no model is trained.
"""
import os
import re
import json
import time
import hashlib
import platform
import contextlib
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import PATHS, RUNTIME, SENSORIMOTOR_21_CHANNELS
from release import CODE_RELEASE
from v48_settings import V48I, settings_hash
import build472 as B
from order_audit import runs_test

CKPT_RE = re.compile(r"^checkpoint_v3_(?:5|4|3|2|1_2|1|0)_(?P<ds>.+?)_sensorimotor_21_(?P<h>[0-9a-f]{10})\.npz$")
_LOG_LINES = []


class Stop(RuntimeError):
    """An integrity check failed (exit code 2)."""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    line = f" [v4.8 inventory] {msg}"
    print(line)
    _LOG_LINES.append(f"{_now()} {msg}")
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "v48_inventory.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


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
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _p(folder, rel):
    return os.path.join(folder, *str(rel).split("/"))


# =============================================================================================
# Discovery (file names and manifests only)
# =============================================================================================
@contextlib.contextmanager
def _checkpoint_dir(d):
    old_ck, old_extra = PATHS.get("checkpoints"), RUNTIME.get("extra_checkpoint_dirs")
    PATHS["checkpoints"], RUNTIME["extra_checkpoint_dirs"] = d, []
    try:
        yield
    finally:
        PATHS["checkpoints"] = old_ck
        RUNTIME["extra_checkpoint_dirs"] = old_extra if old_extra is not None else []


def session1_files(folder):
    """([item], [note row]): the session-1 file data_io would read for each dataset in folder/data/checkpoints."""
    import data_io
    d = _p(folder, V48I["sources"]["session1_dir"])
    items, notes = [], []
    if not os.path.isdir(d):
        return items, notes
    names, seen = set(), []
    for f in sorted(os.listdir(d)):
        m = CKPT_RE.match(f)
        if m and m.group("ds") != "PhysionetMI":
            names.add(m.group("ds"))
            seen.append(f)
    with _checkpoint_dir(d):
        chosen = set()
        for n in sorted(names):
            path, _ = data_io._find_dataset_checkpoint(n, config.CONFIG["DATASETS"].get(n, {}))
            if path:
                chosen.add(os.path.basename(path))
                items.append({"kind": "session1", "dataset": n, "session": "s1", "folder": folder, "path": path,
                              "expected_sha256": None, "source": "checkpoint"})
    pf = os.path.join(d, V48I["sources"]["physionet_file"])
    if os.path.exists(pf):
        items.append({"kind": "session1", "dataset": "PhysionetMI", "session": "s1", "folder": folder, "path": pf,
                      "expected_sha256": None, "source": "checkpoint (filter-only)"})
    for f in seen:
        if f not in chosen:
            notes.append({"folder": folder, "file": f, "note": "not the file data_io reads (name hash or older version)"})
    return items, notes


def _manifest_check(man, kind):
    """(stored hash, recomputed hash) of a manifest with the project's own hash function."""
    if kind == "v44":
        import poolc
        return man.get("manifest_hash"), poolc.manifest_hash(man)
    if kind == "v45":
        import session2
        return man.get("manifest_hash"), session2.manifest_hash(json.loads(json.dumps(man)))
    if kind == "v46":
        import build46
        return man.get("manifest_hash"), build46.manifest_hash(json.loads(json.dumps(man)))
    return man.get("manifest_hash"), B.manifest_hash(json.loads(json.dumps(man)))


def manifest_files(folder):
    """([item], [manifest row], {v4.4 dataset: checkpoint sha256}, [v4.7.2 status row])."""
    src = V48I["sources"]
    items, mrows, v44, v472_rows = [], [], {}, []
    for kind, mkey in (("v44", "v44_manifest"), ("v45", "v45_manifest"), ("v46", "v46_manifest"), ("v472", "v472_manifest")):
        mp = _p(folder, src[mkey])
        man = _load_json(mp)
        if man is None:
            continue
        stored, rec = _manifest_check(man, kind)
        mrows.append({"folder": folder, "manifest": src[mkey], "stored_hash": stored, "recomputed_hash": rec,
                      "ok": bool(stored is not None and stored == rec)})
        ds_all = man.get("datasets") or {}
        if kind == "v44":
            for ds, e in ds_all.items():
                if (e or {}).get("status") == "included" and e.get("checkpoint_sha256"):
                    v44[ds] = e["checkpoint_sha256"]
        elif kind in ("v45", "v46"):
            ddir = src["v45_dir" if kind == "v45" else "v46_dir"]
            for ds, e in sorted(ds_all.items()):
                if (e or {}).get("status") != "included":
                    continue
                items.append({"kind": f"session2 {kind}", "dataset": ds, "session": "s2", "folder": folder,
                              "path": _p(folder, ddir + f"/{ds}_session2.npz"), "expected_sha256": e.get("file_sha256"),
                              "source": f"{src[mkey]}"})
        else:
            for ds, e in sorted(ds_all.items()):
                for s, v in sorted(((e or {}).get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
                    for ses, r in sorted(((v or {}).get("sessions") or {}).items()):
                        st = (r or {}).get("status")
                        v472_rows.append({"dataset": ds, "subject": int(s), "session": ses, "status": st,
                                          "reason": (r or {}).get("reason", ""), "dataset_status": (e or {}).get("status")})
                        if (e or {}).get("status") == "included" and st == "usable":
                            items.append({"kind": "v4.7.2", "dataset": ds, "session": ses, "subject": int(s),
                                          "folder": folder, "path": _p(folder, "data/" + str(r["file"])),
                                          "expected_sha256": r.get("sha256"), "source": src[mkey]})
    return items, mrows, v44, v472_rows


def discover(folders):
    items, notes, mrows, v44, v472_rows = [], [], [], {}, []
    for f in folders:
        a, n = session1_files(f)
        b, m, v, r = manifest_files(f)
        items += a + b
        notes += n
        mrows += m
        v472_rows += r
        for ds, sha in v.items():
            v44.setdefault(ds, set()).add(sha)
    return items, notes, mrows, v44, v472_rows


# =============================================================================================
# Integrity (step 1)
# =============================================================================================
def _logical(it):
    return (it["kind"].split(" ")[0], it["dataset"], it["session"], it.get("subject"))


def integrity(items, mrows, v44):
    """Hashes every file. Returns (file rows, problems, missing, chosen items: one per logical file)."""
    rows, problems, missing, by_key = [], [], [], {}
    for m in mrows:
        if not m["ok"]:
            problems.append(f"{m['manifest']} in {m['folder']}: stored hash {m['stored_hash']}, recomputed {m['recomputed_hash']}")
    for it in items:
        r = {"kind": it["kind"], "dataset": it["dataset"], "session": it["session"], "subject": it.get("subject"),
             "folder": it["folder"], "file": os.path.relpath(it["path"], it["folder"]).replace(os.sep, "/"),
             "source": it["source"], "expected_sha256": it.get("expected_sha256")}
        if not os.path.exists(it["path"]):
            r.update({"status": "missing"})
            missing.append(f"{it['dataset']} {it['session']} ({r['file']} in {it['folder']})")
            rows.append(r)
            continue
        sha = sha256_file(it["path"])
        it["sha256"] = sha
        r.update({"size": int(os.path.getsize(it["path"])), "sha256": sha})
        if it.get("expected_sha256") and sha != it["expected_sha256"]:
            r["status"] = "differs from its manifest"
            problems.append(f"{it['dataset']} {it['session']}: {r['file']} in {it['folder']} differs from {it['source']}")
        elif it["kind"] == "session1" and it["dataset"] in v44 and sha not in v44[it["dataset"]]:
            r["status"] = "differs from the v4.4 manifest"
            problems.append(f"{it['dataset']} s1: {r['file']} in {it['folder']} is not the checkpoint of data/v44_manifest.json")
        else:
            r["status"] = "ok"
        rows.append(r)
        by_key.setdefault(_logical(it), []).append(it)
    chosen = []
    for key, group in by_key.items():
        shas = sorted({g["sha256"] for g in group})
        if len(shas) > 1:
            problems.append(f"{key[1]} {key[2]}: the copies in {', '.join(g['folder'] for g in group)} are not byte-identical")
        for g in group[1:]:
            for r in rows:
                if r.get("folder") == g["folder"] and r["dataset"] == g["dataset"] and r["session"] == g["session"] and \
                        r.get("subject") == g.get("subject") and r["kind"] == g["kind"] and r["status"] == "ok":
                    r["status"] = "ok (copy; read from " + group[0]["folder"] + ")"
        chosen.append(group[0])
    for ds, shas in v44.items():
        if len(shas) > 1:
            problems.append(f"{ds}: the v4.4 manifests of the given folders give different checkpoints")
    return rows, problems, missing, chosen


# =============================================================================================
# Reading (as the analysis code receives the arrays)
# =============================================================================================
def _ints(groups, ds):
    import data_io
    return np.array([data_io.subject_number(data_io._format_subject_group_id(ds, g)) for g in groups], dtype=np.int64)


def read_block(ds, ses, its):
    """One dataset-session: (stored X, X as read, y, int subjects, channel names, loader factor, file of each subject).
    Session 1 and 2: one file, ensure_microvolt_scale on the whole array (data_io._read_npz_pack, unit46). v4.7.2: the
    usable subject files in ascending subject number, cut to the shortest (build472.load_session), then the same scaling
    (evaluation.py)."""
    import data_io
    if its[0]["kind"] == "v4.7.2":
        Xs, ys, gs, ch = [], [], [], None
        for it in sorted(its, key=lambda i: int(i["subject"])):
            with np.load(it["path"], allow_pickle=True) as z:
                Xs.append(np.asarray(z["X"], dtype=np.float32))
                ys.append(np.asarray(z["y"], dtype=np.int64))
                c = [str(x) for x in z["ch_names"].tolist()]
            if ch is None:
                ch = c
            elif c != ch:
                raise Stop(f"{ds} {ses} subject {it['subject']}: channels differ from the session's first subject")
            gs.append(np.full(len(ys[-1]), int(it["subject"]), dtype=np.int64))
        t = min(x.shape[2] for x in Xs)
        X = np.concatenate([x[:, :, :t] for x in Xs])
        y, g = np.concatenate(ys), np.concatenate(gs)
        files = {int(i["subject"]): i for i in its}
    else:
        it = its[0]
        with np.load(it["path"], allow_pickle=True) as z:
            X = np.asarray(z["X"], dtype=np.float32)
            y = np.asarray(z["y"], dtype=np.int64)
            g = _ints(z["groups"], ds)
            ch = [str(c) for c in z["ch_names"].tolist()] if "ch_names" in z else None
        if ch is None:
            if ds != "PhysionetMI":
                raise Stop(f"{ds} {ses}: the file has no channel names")
            ch = list(SENSORIMOTOR_21_CHANNELS)   # as data_io._locate for the filter-only PhysionetMI file
        files = {int(s): it for s in np.unique(g)}
    Xr = data_io.ensure_microvolt_scale(X)
    factor = 1.0 if Xr is X or np.shares_memory(Xr, X) else 1e6
    return X, Xr, y, g, ch, factor, files


# =============================================================================================
# Measures per subject-session (step 2)
# =============================================================================================
def _norm_ch(c):
    import data_io
    return data_io.normalize_channel_name(c).upper()


def grid_info(ch):
    have = {_norm_ch(c) for c in ch}
    grid = [c for c in SENSORIMOTOR_21_CHANNELS if c.upper() in have]
    core = all(c.upper() in have for c in V48I["v47_rules"]["core_channels"])
    return len(grid), core


def cov_rank(X):
    """Eigenvalues of the mean trace-normalised trial covariance (float64): (smallest/largest, rank)."""
    Xc = np.asarray(X, dtype=np.float64)
    Xc = Xc - Xc.mean(axis=2, keepdims=True)
    C = np.einsum("nct,ndt->ncd", Xc, Xc)
    tr = np.trace(C, axis1=1, axis2=2)
    ok = tr > 0
    if not np.any(ok):
        return 0.0, 0
    C = (C[ok] / tr[ok][:, None, None]).mean(axis=0)
    ev = np.linalg.eigvalsh(C)
    top = float(ev[-1])
    if top <= 0:
        return 0.0, 0
    return float(max(ev[0], 0.0) / top), int(np.sum(ev > float(V48I["rank_tol"]) * top))


def label_digest(y):
    y = np.ascontiguousarray(np.asarray(y, dtype=np.int64))
    return hashlib.sha256(y.tobytes()).hexdigest()[:16]


def measure_subject(Xs, Xr, y, ch, peak_rows, key):
    """One subject-session row (Xs as stored, Xr as read)."""
    n = int(len(y))
    labels = sorted(int(v) for v in np.unique(y))
    finite = bool(np.all(np.isfinite(Xr)))
    ratios = B.channel_sd_ratios(Xr) if finite else np.full(len(ch), np.nan)
    flat = [ch[i] for i in np.flatnonzero(ratios < float(V48I["r4_min_ratio"]))]
    peaks = np.max(np.abs(np.asarray(Xr, dtype=np.float64)), axis=(1, 2)) if finite else np.full(n, np.nan)
    med_peak = float(np.median(peaks)) if n else float("nan")
    pr = peaks / med_peak if med_peak > 0 else np.full(n, np.nan)
    big = np.flatnonzero((peaks > float(V48I["spike_uV"])) | (pr > float(V48I["spike_peak_ratio"])))
    for i in big:
        peak_rows.append({**key, "trial": int(i), "label": int(y[i]), "peak_uV": float(peaks[i]),
                          "peak_ratio": float(pr[i]), "above_spike_uV": bool(peaks[i] > float(V48I["spike_uV"]))})
    eig_ratio, rank = cov_rank(Xr) if finite and n else (float("nan"), 0)
    _, _, z = runs_test(y) if set(labels) <= {0, 1} else (0, 0, float("nan"))
    k = int(V48I["calibration_trials"])
    return {**key, "trials": n, "class0": int(np.sum(y == 0)), "class1": int(np.sum(y == 1)),
            "labels": ",".join(str(v) for v in labels), "finite": finite,
            "samples": int(Xr.shape[2]), "window_s": float(Xr.shape[2]) / float(V48I["sfreq"]),
            "median_sd_stored": B.median_trial_sd(Xs) if finite else float("nan"),
            "median_sd_uV": B.median_trial_sd(Xr) if finite else float("nan"),
            "flat_channels": ",".join(flat), "n_flat": len(flat),
            "max_peak_uV": float(np.max(peaks)) if n else float("nan"), "max_peak_ratio": float(np.max(pr)) if n else float("nan"),
            "n_above_spike_uV": int(np.sum(peaks > float(V48I["spike_uV"]))),
            "n_peak_ratio_above": int(np.sum(pr > float(V48I["spike_peak_ratio"]))),
            "cov_eig_ratio": eig_ratio, "cov_rank": rank, "n_channels": len(ch),
            "runs_z": float(z), "first20_both_classes": bool(len(set(y[:k].tolist())) == 2),
            "x_digest": B.x_digest(Xs), "y_digest": label_digest(y)}


# =============================================================================================
# Near copies (step 3)
# =============================================================================================
def scan(M, owner, labels, r_min, block, group=None):
    """Every trial against every later trial (upper triangle), float32. Pairs of different owners (and, with group, of
    different groups only) above r_min are matches. Returns ({(i, j): set of trials of owner i matching owner j},
    {(i, j): largest r}, {(i, j): [label pairs agreeing, label pairs]}, {owner: matched pairs inside it})."""
    hits, best, agree, inside = {}, {}, {}, {}
    n = len(M)
    r_min = float(r_min)
    for a in range(0, n, int(block)):
        b = min(n, a + int(block))
        S = M[a:b] @ M[a:].T
        rows, cols = np.nonzero(S > r_min)
        if len(rows):
            gi, gj = a + rows, a + cols
            keep = gj > gi
            rows, cols, gi, gj = rows[keep], cols[keep], gi[keep], gj[keep]
            vals = S[rows, cols]
            for i, j, v in zip(gi.tolist(), gj.tolist(), vals.tolist()):
                oi, oj = int(owner[i]), int(owner[j])
                if oi == oj:
                    if group is None:
                        inside[oi] = inside.get(oi, 0) + 1
                    continue
                if group is not None and group[oi] == group[oj]:
                    continue
                hits.setdefault((oi, oj), set()).add(i)
                hits.setdefault((oj, oi), set()).add(j)
                k = (min(oi, oj), max(oi, oj))
                if v > best.get(k, -1.0):
                    best[k] = float(v)
                ag = agree.setdefault(k, [0, 0])
                ag[0] += int(labels[i] == labels[j])
                ag[1] += 1
        del S
    return hits, best, agree, inside


def pair_rows(keys, n_trials, hits, best, agree, scope):
    counts = {k: len(v) for k, v in hits.items()}
    recs = B.r3_pairs(keys, n_trials, counts, best, V48I["near"]["duplicate_fraction"])
    out = []
    for r in recs:
        i, j = keys.index(r["a"]), keys.index(r["b"])
        ag = agree.get((min(i, j), max(i, j)), [0, 0])
        out.append({"scope": scope, "a": _key_txt(r["a"]), "b": _key_txt(r["b"]),
                    "dataset_a": r["a"][0], "dataset_b": r["b"][0], "trials_a": r["trials_a"], "trials_b": r["trials_b"],
                    "matched_a": r["matched_a"], "matched_b": r["matched_b"], "m": r["m"], "shorter_trials": r["shorter_trials"],
                    "band": r["band"], "max_r": r["max_r"], "label_pairs_agree": ag[0], "label_pairs": ag[1]})
    return out


def _key_txt(k):
    return f"{k[0]} {k[1]} sub-{int(k[2]):03d}"


def unit_rows(X, ch_idx, n_t):
    return B.unit_trials(X, ch_idx, n_t)


# =============================================================================================
# Run
# =============================================================================================
def _expected_missing(chosen):
    have = {(it["dataset"]) for it in chosen if it["kind"] == "session1" or it["kind"] == "v4.7.2"}
    out = []
    for ds in V48I["candidates"]:
        if ds in V48I["sources"]["v47_datasets"]:
            if not any(it["kind"] == "v4.7.2" and it["dataset"] == ds for it in chosen):
                out.append(f"{ds} (v4.7.2 files)")
        elif ds not in have:
            out.append(f"{ds} (session-1 checkpoint)")
    return out


def _group_of(ds, kind):
    g = V48I["candidates"].get(ds)
    if g is None:
        return "not a declared candidate"
    if ds in V48I["sources"]["v47_datasets"] and kind != "v4.7.2":
        return "other source (not the v4.7.2 data)"
    return g


def run_inventory(folders):
    """Returns the exit code (0, 1, 2)."""
    t0 = time.perf_counter()
    for d in ("tables", "reports", "logs"):
        os.makedirs(PATHS[d], exist_ok=True)
    folders = [os.path.abspath(f) for f in folders]
    _log(f"release {CODE_RELEASE}, settings {settings_hash()}, folders: {'; '.join(folders)}")
    for f in folders:
        if not os.path.isdir(f):
            _log(f"not a folder: {f}")
            _write_meta(folders, 1, t0, {"error": f"not a folder: {f}"})
            return 1
    items, notes, mrows, v44, v472_rows = discover(folders)
    _log(f"found {len(items)} files to read ({sum(1 for i in items if i['kind'] == 'session1')} session-1 checkpoints, "
         f"{sum(1 for i in items if i['kind'].startswith('session2'))} session-2 files, "
         f"{sum(1 for i in items if i['kind'] == 'v4.7.2')} v4.7.2 subject-session files), {len(mrows)} manifests")
    file_rows, problems, missing, chosen = integrity(items, mrows, v44)
    T = PATHS["tables"]
    pd.DataFrame(file_rows).to_csv(os.path.join(T, "V48I_files.csv"), index=False)
    pd.DataFrame(mrows).to_csv(os.path.join(T, "V48I_manifests.csv"), index=False)
    pd.DataFrame(notes, columns=["folder", "file", "note"]).to_csv(os.path.join(T, "V48I_other_checkpoints.csv"), index=False)
    pd.DataFrame(v472_rows).to_csv(os.path.join(T, "V48I_v472_manifest.csv"), index=False)
    if problems:
        for p in problems:
            _log(f"STOP: {p}")
        _write_report([], [], [], [], [], file_rows, mrows, problems, missing, folders, 2)
        _write_meta(folders, 2, t0, {"problems": problems})
        return 2
    missing = missing + _expected_missing(chosen)
    for m in missing:
        _log(f"missing: {m}")

    # step 2: measures, dataset by dataset; near copies inside each dataset; reduced rows for the across-dataset scan
    blocks = {}
    for it in chosen:
        blocks.setdefault((it["dataset"], it["session"], it["kind"].split(" ")[0]), []).append(it)
    order = list(V48I["candidates"]) + sorted({k[0] for k in blocks} - set(V48I["candidates"]))
    sub_rows, peak_rows, ds_rows, near_rows, inside_rows = [], [], [], [], []
    cross_parts, cross_owner, cross_labels, cross_keys, cross_ntr, cross_group, cross_skip = [], [], [], [], [], [], []
    cc = V48I["cross"]
    for ds in order:
        keys_ds = sorted([k for k in blocks if k[0] == ds], key=lambda k: (k[1] != "s1", k[1]))
        if not keys_ds:
            continue
        td = time.perf_counter()
        sess_units = []   # (key tuple, X as read, channel names, y) per subject-session of the dataset
        for (d_, ses, kind) in keys_ds:
            Xs, Xr, y, g, ch, factor, files = read_block(ds, ses, blocks[(d_, ses, kind)])
            n_grid, core = grid_info(ch)
            subs = sorted(int(s) for s in np.unique(g))
            rows_here = []
            for s in subs:
                m = g == s
                key = {"dataset": ds, "session": ses, "subject": s, "kind": kind}
                r = measure_subject(Xs[m], Xr[m], y[m], ch, peak_rows, key)
                r.update({"group": _group_of(ds, kind), "loader_factor": factor, "grid_channels": n_grid, "core_channels": core,
                          "file": os.path.basename(files[s]["path"]) if s in files else ""})
                rows_here.append(r)
                sess_units.append(((ds, ses, s), Xr[m], ch, y[m]))
            sub_rows += rows_here
            ds_rows.append(_dataset_row(ds, ses, kind, rows_here, ch, n_grid, core, factor))
            del Xs
        # near copies inside the dataset (all its sessions, common channels, shortest window)
        if len(sess_units) >= 2:
            common = [c for c in sess_units[0][2] if all(c in u[2] for u in sess_units[1:])]
            n_t = min(int(u[1].shape[2]) for u in sess_units)
            if common:
                n_all = sum(len(u[3]) for u in sess_units)
                M = np.empty((n_all, len(common) * n_t), dtype=np.float32)   # filled in place (memory)
                owner, labs, pos = [], [], 0
                for i, (_, X, ch, y) in enumerate(sess_units):
                    M[pos:pos + len(X)] = unit_rows(X, [list(ch).index(c) for c in common], n_t)
                    pos += len(X)
                    owner.append(np.full(len(X), i, dtype=np.int64))
                    labs.append(np.asarray(y))
                owner, labs = np.concatenate(owner), np.concatenate(labs)
                hits, best, agree, inside = scan(M, owner, labs, V48I["near"]["r_min"], V48I["near"]["block"])
                del M
                keys = [list(u[0]) for u in sess_units]
                ntr = [int(len(u[3])) for u in sess_units]
                near_rows += pair_rows(keys, ntr, hits, best, agree, "within dataset")
                for o, c in inside.items():
                    inside_rows.append({"dataset": ds, "session": keys[o][1], "subject": keys[o][2], "trial_pairs_above_r": c})
            else:
                _log(f"{ds}: the sessions share no channel; no near-copy scan inside the dataset")
        # reduced rows for the scan across datasets
        for (k, X, ch, y) in sess_units:
            chn = [_norm_ch(c) for c in ch]
            want = [c.upper() for c in cc["channels"]]
            if not all(w in chn for w in want) or X.shape[2] < int(cc["samples"]):
                cross_skip.append({"dataset": k[0], "session": k[1], "subject": k[2],
                                   "reason": "core channels missing" if not all(w in chn for w in want) else "window shorter than 2.5 s"})
                continue
            cross_parts.append(unit_rows(X, [chn.index(w) for w in want], int(cc["samples"])))
            idx = len(cross_keys)
            cross_owner.append(np.full(len(X), idx, dtype=np.int64))
            cross_labels.append(np.asarray(y))
            cross_keys.append(list(k))
            cross_ntr.append(int(len(y)))
            cross_group.append(k[0])
        del sess_units
        _log(f"{ds}: {sum(1 for r in sub_rows if r['dataset'] == ds)} subject-sessions measured in "
             f"{time.perf_counter() - td:.0f} s")

    # step 3b: across datasets
    across = []
    if len(set(cross_group)) >= 2:
        tc = time.perf_counter()
        M = np.concatenate(cross_parts)
        owner = np.concatenate(cross_owner)
        labs = np.concatenate(cross_labels)
        del cross_parts
        gid = {g: i for i, g in enumerate(sorted(set(cross_group)))}
        group = np.array([gid[g] for g in cross_group], dtype=np.int64)
        _log(f"across datasets: {len(M)} trials of {len(cross_keys)} subject-sessions ({len(gid)} datasets)")
        hits, best, agree, _ = scan(M, owner, labs, cc["r_min"], cc["block"], group=group)
        del M
        across = pair_rows(cross_keys, cross_ntr, hits, best, agree, "across datasets")
        _log(f"across datasets: {len(across)} pairs with a match, {time.perf_counter() - tc:.0f} s")
    near_rows += across

    # exact copies (same EEG array)
    exact = []
    sdf = pd.DataFrame(sub_rows)
    if len(sdf):
        for dig, grp in sdf.groupby("x_digest"):
            if len(grp) > 1:
                exact.append({"x_digest": dig, "members": "; ".join(f"{r.dataset} {r.session} sub-{int(r.subject):03d}"
                                                                     for r in grp.itertuples()),
                              "n": int(len(grp)), "labels_identical": bool(grp["y_digest"].nunique() == 1)})
    sdf.to_csv(os.path.join(T, "V48I_subject_sessions.csv"), index=False)
    pd.DataFrame(ds_rows).to_csv(os.path.join(T, "V48I_datasets.csv"), index=False)
    pd.DataFrame(exact, columns=["x_digest", "members", "n", "labels_identical"]).to_csv(
        os.path.join(T, "V48I_exact_copies.csv"), index=False)
    near_cols = ["scope", "a", "b", "dataset_a", "dataset_b", "trials_a", "trials_b", "matched_a", "matched_b", "m",
                 "shorter_trials", "band", "max_r", "label_pairs_agree", "label_pairs"]
    pd.DataFrame(near_rows, columns=near_cols).to_csv(os.path.join(T, "V48I_near_copies.csv"), index=False)
    pd.DataFrame(inside_rows, columns=["dataset", "session", "subject", "trial_pairs_above_r"]).to_csv(
        os.path.join(T, "V48I_repeated_trials.csv"), index=False)
    pd.DataFrame(peak_rows).to_csv(os.path.join(T, "V48I_large_trials.csv"), index=False)
    pd.DataFrame(cross_skip, columns=["dataset", "session", "subject", "reason"]).to_csv(
        os.path.join(T, "V48I_not_in_across_scan.csv"), index=False)
    code = 1 if missing else 0
    _write_report(sub_rows, ds_rows, exact, near_rows, inside_rows, file_rows, mrows, [], missing, folders, code)
    _write_meta(folders, code, t0, {"missing": missing})
    _log(f"done in {(time.perf_counter() - t0) / 60:.1f} min, exit code {code}")
    return code


def _dataset_row(ds, ses, kind, rows, ch, n_grid, core, factor):
    tr = np.array([r["trials"] for r in rows])
    sd = np.array([r["median_sd_uV"] for r in rows], dtype=float)
    z = np.array([r["runs_z"] for r in rows], dtype=float)
    rr = V48I["r2"]
    fin = sd[np.isfinite(sd) & (sd > 0)]
    ratio = float(fin.max() / fin.min()) if len(fin) else float("nan")
    rules = V48I["v47_rules"]
    n_ok = int(np.sum(tr >= int(rules["min_trials"])))
    med_z = float(np.nanmedian(z)) if np.any(np.isfinite(z)) else float("nan")
    return {"dataset": ds, "session": ses, "kind": kind, "group": _group_of(ds, kind), "subjects": len(rows),
            "trials": int(tr.sum()), "trials_min": int(tr.min()), "trials_median": float(np.median(tr)),
            "trials_max": int(tr.max()), "class1_fraction": float(sum(r["class1"] for r in rows)) / max(1, int(tr.sum())),
            "channels": len(ch), "grid_channels": n_grid, "core_channels": core,
            "samples_min": int(min(r["samples"] for r in rows)), "window_s": float(min(r["window_s"] for r in rows)),
            "loader_factor": factor, "median_sd_uV_min": float(np.nanmin(sd)) if np.any(np.isfinite(sd)) else float("nan"),
            "median_sd_uV_median": float(np.nanmedian(sd)) if np.any(np.isfinite(sd)) else float("nan"),
            "median_sd_uV_max": float(np.nanmax(sd)) if np.any(np.isfinite(sd)) else float("nan"),
            "sd_ratio_max_min": ratio,
            "n_sd_outside_r2": int(np.sum(~((sd >= float(rr["min_median_sd"])) & (sd <= float(rr["max_median_sd"]))))),
            "r2_ratio_ok": bool(np.isfinite(ratio) and ratio <= float(rr["max_ratio"])),
            "n_not_finite": int(sum(1 for r in rows if not r["finite"])),
            "n_with_flat_channel": int(sum(1 for r in rows if r["n_flat"])),
            "n_with_trial_above_spike_uV": int(sum(1 for r in rows if r["n_above_spike_uV"])),
            "trials_above_spike_uV": int(sum(r["n_above_spike_uV"] for r in rows)),
            "n_with_peak_ratio_above": int(sum(1 for r in rows if r["n_peak_ratio_above"])),
            "n_rank_below_channels": int(sum(1 for r in rows if r["cov_rank"] < r["n_channels"])),
            "median_runs_z": med_z, "o2_pass": bool(np.isfinite(med_z) and med_z >= float(V48I["o2_min_median_z"])),
            "n_first20_one_class": int(sum(1 for r in rows if not r["first20_both_classes"])),
            "v47_rules_subjects_60_trials": n_ok,
            "v47_rules_pass": bool(n_ok >= int(rules["min_subjects"]) and n_grid >= int(rules["min_grid_channels"]) and core)}


def _fmt(v, nd=2):
    try:
        if isinstance(v, (bool, np.bool_)):
            return "yes" if v else "no"
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        f = float(v)
        return "-" if not np.isfinite(f) else (f"{f:.{nd}g}" if abs(f) >= 1e4 or (0 < abs(f) < 1e-2) else f"{f:.{nd}f}")
    except Exception:
        return str(v)


def _write_report(sub_rows, ds_rows, exact, near_rows, inside_rows, file_rows, mrows, problems, missing, folders, code):
    L = ["# ProjectEEG v4.8 data inventory (release " + CODE_RELEASE + ")", "",
         f"Settings {settings_hash()}; written {_now()}; exit code {code}. Read only: no accuracy was computed and no model "
         "was trained. The numbers describe the data; the v4.8 plan sets its rules after reading them.", "",
         "Folders read: " + "; ".join(folders), ""]
    if problems:
        L += ["## STOP (integrity)", ""] + [f"- {p}" for p in problems] + ["", "Nothing was measured.", ""]
    if missing:
        L += ["## Not found", ""] + [f"- {m}" for m in missing] + [""]
    L += ["## Files", "", f"{len(file_rows)} files, {sum(1 for r in file_rows if str(r.get('status', '')).startswith('ok'))} ok; "
          f"{len(mrows)} manifests, {sum(1 for m in mrows if m['ok'])} with their stored hash. Table V48I_files.csv.", ""]
    if ds_rows:
        L += ["## Datasets and sessions", "",
              "| Dataset | Session | Group | N | Trials min/med/max | Grid (core) | Window s | Loader x | Median SD uV min-max (ratio) "
              "| SD outside 0.1-500 | Flat | >5000 uV (trials) | Rank < channels | Median z (O2) | First 20 one class | v4.7 rules |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in ds_rows:
            L.append(f"| {r['dataset']} | {r['session']} | {r['group']} | {r['subjects']} | {r['trials_min']}/{_fmt(r['trials_median'], 0)}/"
                     f"{r['trials_max']} | {r['grid_channels']} ({_fmt(r['core_channels'])}) | {_fmt(r['window_s'])} | {_fmt(r['loader_factor'], 1)} | "
                     f"{_fmt(r['median_sd_uV_min'])}-{_fmt(r['median_sd_uV_max'])} ({_fmt(r['sd_ratio_max_min'], 1)}) | "
                     f"{r['n_sd_outside_r2']} | {r['n_with_flat_channel']} | {r['n_with_trial_above_spike_uV']} "
                     f"({r['trials_above_spike_uV']}) | {r['n_rank_below_channels']} | {_fmt(r['median_runs_z'])} "
                     f"({'pass' if r['o2_pass'] else 'fails'}) | {r['n_first20_one_class']} | "
                     f"{'pass' if r['v47_rules_pass'] else 'fails'} |")
        L.append("")
    if sub_rows or ds_rows:
        dup = [r for r in near_rows if r["band"] == "duplicate"]
        part = [r for r in near_rows if r["band"] == "partial"]
        L += ["## Copies", "",
              f"- Exact copies (identical EEG array): {len(exact)} groups (V48I_exact_copies.csv).",
              f"- Near copies (r > {V48I['near']['r_min']}): {len(dup)} pairs with at least half of the shorter session "
              f"matching, {len(part)} pairs with fewer (V48I_near_copies.csv; scope 'within dataset' or 'across datasets').",
              f"- Subject-sessions with repeated trials inside them: {len(inside_rows)} (V48I_repeated_trials.csv).", ""]
        for r in dup:
            L.append(f"  - {r['scope']}: {r['a']} / {r['b']}: m {r['m']} of {r['shorter_trials']}, max r {r['max_r']:.4f}, "
                     f"labels agree {r['label_pairs_agree']} of {r['label_pairs']}")
        L.append("")
    L += ["## Tables", "",
          "V48I_files, V48I_manifests, V48I_other_checkpoints, V48I_v472_manifest, V48I_datasets, V48I_subject_sessions, "
          "V48I_large_trials, V48I_exact_copies, V48I_near_copies, V48I_repeated_trials, V48I_not_in_across_scan.", ""]
    with open(os.path.join(PATHS["reports"], "V48I_REPORT.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


def _write_meta(folders, code, t0, extra):
    meta = {"code_release": CODE_RELEASE, "settings_hash": settings_hash(), "written": _now(), "exit_code": int(code),
            "folders": folders, "minutes": round((time.perf_counter() - t0) / 60.0, 2), "python": platform.python_version(),
            "numpy": np.__version__, "pandas": pd.__version__, **extra}
    with open(os.path.join(PATHS["logs"], "v48_inventory.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, default=str)
