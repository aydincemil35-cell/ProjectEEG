"""
ProjectEEG v4.3 - data checks and audits, run before any evaluation (docs/DEVELOPMENT_PLAN.md, sections 2.2-2.4).

  check_files       every dataset of pools a and b has its checkpoint; each former held-out checkpoint has the SHA-256
                    recorded in the v4.2 manifest (reference/v4.2/heldout_manifest.json)
  order_audit       O1 (loader review, CONFIG['V43']['order_o1']) and O2 (Wald-Wolfowitz runs test on the stored class
                    sequence of every subject; a dataset passes if the median z is at least -3)
  forenzo_audit     F1/F2 on the first-session left/right MI runs of Forenzo2023 subject 1 (downloaded with MOABB and
                    deleted afterwards, or read from a folder given with --forenzo-dir)
  decide_pools      writes data/v43_pools.json once; later runs read it and never change it

Nothing here looks at a result: the audits read labels, trial order and event tables only.
"""
import os
import re
import json
import glob
import shutil
from datetime import datetime

import numpy as np
import pandas as pd

from config import CONFIG, PATHS, PROJECT_ROOT, RUNTIME
import config

GB = 1e9
FORENZO_ZIP_GB = 3.4          # Subject01.zip on KiltHub (3,393,282,286 bytes)
FORENZO_NEED_FREE_GB = 10.0   # zip + extracted files + margin
FORENZO_RUN_RE = re.compile(r"Subject(\d+)_Session(\d+)_([A-Za-z0-9]+)_([A-Za-z0-9]+)_R(\d+)\.mat$")


class AuditError(RuntimeError):
    """An audit could not be run (the v4.3 run stops: pool membership must be fixed before any evaluation)."""


def pools_path():
    return PATHS.get("v43_pools") or os.path.join(PATHS["data"], "v43_pools.json")


def v42_manifest_path():
    return PATHS.get("v42_manifest") or os.path.join(PROJECT_ROOT, "reference", "v4.2", "heldout_manifest.json")


# =============================================================================================
# Runs test (O2)
# =============================================================================================
def runs_test(y):
    """Wald-Wolfowitz runs test of a binary sequence. Returns (runs, expected runs, z). z is very negative when the
    classes come in long blocks (e.g. all left, then all right) and about 0 for a random order."""
    y = np.asarray(y).astype(int)
    n0, n1 = int(np.sum(y == 0)), int(np.sum(y == 1))
    n = n0 + n1
    if n0 == 0 or n1 == 0 or n < 3:
        return (1 if n else 0), np.nan, np.nan
    runs = 1 + int(np.sum(y[1:] != y[:-1]))
    mu = 2.0 * n0 * n1 / n + 1.0
    var = 2.0 * n0 * n1 * (2.0 * n0 * n1 - n) / (n * n * (n - 1.0))
    z = (runs - mu) / np.sqrt(var) if var > 0 else np.nan
    return runs, float(mu), float(z)


def _labels_of(name):
    from data_io import _locate, _read_npz_labels, subject_number
    path, _, _ = _locate(name)
    y, groups, _ = _read_npz_labels(path, name)
    subs = np.array([subject_number(g) for g in groups])
    n_max = RUNTIME.get("max_subjects_per_dataset")
    if n_max:
        keep = sorted(np.unique(subs))[:int(n_max)]
        m = np.isin(subs, keep)
        y, subs = y[m], subs[m]
    return y, subs, path


def order_audit(datasets):
    """Per-subject runs test on the stored class sequence and the per-dataset O1/O2 result."""
    o1 = CONFIG["V43"]["order_o1"]
    z_min = float(CONFIG["V43"]["order_o2_min_median_z"])
    subj_rows, ds_rows = [], []
    for name in datasets:
        y, subs, path = _labels_of(name)
        zs = []
        for s in pd.unique(subs):
            ys = y[subs == s]
            runs, mu, z = runs_test(ys)
            zs.append(z)
            subj_rows.append({"Dataset": name, "Subject": int(s), "Trials": int(len(ys)), "Class0": int(np.sum(ys == 0)),
                              "Class1": int(np.sum(ys == 1)), "Runs": int(runs), "Expected_Runs": mu, "Runs_z": z})
        med = float(np.nanmedian(zs)) if np.any(np.isfinite(zs)) else np.nan
        o1_ok = o1.get(name)
        o2_ok = bool(np.isfinite(med) and med >= z_min)
        ds_rows.append({"Dataset": name, "Subjects": int(len(zs)), "Median_Runs_z": med,
                        "Min_Runs_z": float(np.nanmin(zs)) if np.any(np.isfinite(zs)) else np.nan,
                        "O1_Loader_Keeps_Order": ("not reviewed" if o1_ok is None else bool(o1_ok)),
                        "O2_Classes_Interleaved": o2_ok, "Order_Usable": bool(o1_ok) and o2_ok,
                        "File": os.path.basename(path)})
    return pd.DataFrame(ds_rows), pd.DataFrame(subj_rows)


# =============================================================================================
# SHA-256 of the former held-out checkpoints and presence of every pool dataset
# =============================================================================================
def check_files(datasets):
    from data_io import _locate
    import heldout
    man = {}
    try:
        with open(v42_manifest_path(), "r", encoding="utf-8") as fh:
            man = json.load(fh).get("datasets", {})
    except Exception as e:
        man = {"__error__": f"{type(e).__name__}: {e}"}
    former = set(CONFIG["V43"]["former_heldout"])
    rows = []
    for name in datasets:
        row = {"Dataset": name, "Former_Heldout": name in former}
        try:
            path, ch, _ = _locate(name)
            row.update({"File": os.path.basename(path), "Folder": os.path.dirname(path), "Channels": len(ch or []),
                        "Status": "found"})
        except Exception as e:
            row.update({"File": "", "Status": f"missing: {str(e)[:200]}"})
            rows.append(row)
            continue
        if name in former:
            e = man.get(name, {})
            exp_sha, exp_name = e.get("checkpoint_sha256"), e.get("checkpoint")
            if not exp_sha:
                row.update({"SHA256_Expected": "", "Status": "no SHA-256 in the v4.2 manifest"})
            else:
                actual = heldout._sha256(path)
                same_name = (exp_name is None) or (os.path.basename(path) == exp_name)
                row.update({"SHA256_Expected": exp_sha, "SHA256_Actual": actual,
                            "Status": "SHA-256 as in v4.2" if (actual == exp_sha and same_name) else
                            ("DIFFERENT from v4.2" if actual != exp_sha else "same content, other file name")})
        rows.append(row)
    return pd.DataFrame(rows)


def files_ok(df):
    if df is None or len(df) == 0:
        return False
    return all(s == "found" or s == "SHA-256 as in v4.2" or s == "same content, other file name" for s in df["Status"])


# =============================================================================================
# Forenzo2023 event audit (F1, F2)
# =============================================================================================
def _as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    a = np.asarray(v)
    return a.ravel().tolist() if a.ndim else [a.item()]


def read_forenzo_run(path):
    """Events of one Forenzo2023 run file, read the same way as MOABB 1.7.2 (Forenzo2023._load_mat_run)."""
    from pymatreader import read_mat
    mat = read_mat(str(path))
    eeg = mat.get("eeg", mat)
    d = eeg if isinstance(eeg, dict) else mat
    data = np.asarray(d["data"])
    n_samples = int(data.shape[-1]) if data.ndim else 0
    fs = float(d.get("fs", 1000.0))
    targets = [int(t) for t in _as_list(d.get("targets", []))]
    ev = d.get("event", None)
    lat, dur, types = [], [], []
    if isinstance(ev, dict) and "latency" in ev:
        lat = [float(x) for x in _as_list(ev.get("latency"))]
        dur = [float(x) for x in _as_list(ev.get("duration"))] if "duration" in ev else []
        types = [str(x) for x in _as_list(ev.get("type"))] if "type" in ev else []
    elif isinstance(ev, list):
        lat = [float(e.get("latency", 0)) for e in ev]
        dur = [float(e["duration"]) for e in ev if "duration" in e]
        types = [str(e.get("type", "")) for e in ev]
    return {"fs": fs, "n_samples": n_samples, "targets": targets, "latency": lat, "duration": dur, "type": types}


def forenzo_run_files(folder, subject=1, task="MI", axis="LR"):
    """First-session run files of one subject (the session MOABB stores as '0': the lowest session number among the
    files of this task and axis), in the order MOABB reads them (sorted file names)."""
    files = [p for p in glob.glob(os.path.join(folder, "**", "*.mat"), recursive=True)]
    by_sess = {}
    for p in files:
        m = FORENZO_RUN_RE.search(os.path.basename(p))
        if not m or int(m.group(1)) != int(subject):
            continue
        if m.group(3) == axis and m.group(4) == task:
            by_sess.setdefault(int(m.group(2)), []).append(p)
    if not by_sess:
        return None, []
    first = min(by_sess)
    return first, sorted(by_sess[first], key=lambda p: os.path.basename(p))


def evaluate_forenzo_runs(run_infos):
    """F1 and F2 from the event tables of the first-session runs."""
    cfg = CONFIG["V43"]["forenzo_audit"]
    codes = set(int(c) for c in cfg["codes"])
    gap_s, need = float(cfg["min_gap_s"]), float(cfg["min_fraction"])
    rows, all_ok_gaps, n_events_total = [], [], 0
    f1 = True
    for name, r in run_infos:
        lat = np.asarray(r["latency"], dtype=float)
        n_ev, n_tg = len(lat), len(r["targets"])
        codes_ok = all(int(t) in codes for t in r["targets"])
        f1_run = (n_ev == n_tg) and codes_ok and n_ev > 0
        f1 = f1 and f1_run
        fs = float(r["fs"]) or 1000.0
        order = np.argsort(lat, kind="stable")
        ls = lat[order]
        nxt = np.append(ls[1:], np.inf)
        ok_gap = (nxt - ls) / fs >= gap_s
        all_ok_gaps.extend(ok_gap.tolist())
        n_events_total += n_ev
        dur = np.asarray(r["duration"], dtype=float) / fs if r["duration"] else np.array([])
        types = pd.Series(r["type"]).value_counts().to_dict() if r["type"] else {}
        rows.append({"Run_File": name, "Events": n_ev, "Targets": n_tg, "Target_Codes": ",".join(str(c) for c in sorted(set(r["targets"]))),
                     "F1_Run": f1_run, "Events_With_Gap_GE_4s": int(np.sum(ok_gap)),
                     "Median_Gap_s": float(np.median(np.diff(ls) / fs)) if n_ev > 1 else np.nan,
                     "Min_Gap_s": float(np.min(np.diff(ls) / fs)) if n_ev > 1 else np.nan,
                     "Median_Duration_s": float(np.median(dur)) if len(dur) else np.nan,
                     "Share_Duration_GE_4s": float(np.mean(dur >= gap_s)) if len(dur) else np.nan,
                     "Event_Types": json.dumps(types), "Recording_s": r["n_samples"] / fs})
    frac = float(np.mean(all_ok_gaps)) if all_ok_gaps else np.nan
    f2 = bool(np.isfinite(frac) and frac >= need)
    return {"F1": bool(f1) and len(rows) > 0, "F2": f2, "F2_fraction": frac, "events": n_events_total,
            "runs": rows, "passed": bool(f1) and f2 and len(rows) > 0}


def forenzo_audit(files_dir=None, log=print):
    """Downloads Forenzo2023 subject 1 (unless files_dir is given), reads its first-session LR MI runs, applies F1/F2
    and deletes the downloaded files. Raises AuditError if the audit cannot be run."""
    cfg = CONFIG["V43"]["forenzo_audit"]
    sub = int(cfg["subject"])
    if files_dir:
        sess, files = forenzo_run_files(files_dir, sub, cfg["task"], cfg["axis"])
        if not files:
            raise AuditError(f"no Subject{sub:02d}_Session*_{cfg['axis']}_{cfg['task']}_R*.mat files under {files_dir}")
        infos = [(os.path.basename(p), read_forenzo_run(p)) for p in files]
        out = evaluate_forenzo_runs(infos)
        out.update({"source": f"files given with --forenzo-dir ({files_dir})", "session": sess})
        return out
    try:
        import moabb  # noqa: F401
        from moabb.datasets import Forenzo2023
        import pymatreader  # noqa: F401
    except Exception as e:
        raise AuditError(f"MOABB 1.7.2 and pymatreader are needed for the Forenzo2023 audit ({type(e).__name__}: {e}). "
                         "Install with: pip install moabb==1.7.2 pymatreader")
    import heldout
    import heldout_disk as hd
    ds = Forenzo2023()
    # files of subject 1 already on disk (e.g. kept with --keep-raw in v4.2): read them, download and delete nothing
    for folder in hd._dataset_folders("Forenzo2023", ds):
        sess, files = forenzo_run_files(os.path.join(folder, f"Subject{sub:02d}"), sub, cfg["task"], cfg["axis"])
        if files:
            infos = [(os.path.basename(p), read_forenzo_run(p)) for p in files]
            out = evaluate_forenzo_runs(infos)
            out.update({"source": f"files already on disk ({folder})", "session": sess})
            return out
    try:
        hd.attach_store(ds)
    except Exception:
        pass
    free = hd.disk_free_gb(heldout._download_root())
    log(f" [audit] Forenzo2023: downloading subject {sub} (Subject{sub:02d}.zip, {FORENZO_ZIP_GB:.1f} GB; deleted after "
        f"the audit). Free disk space: {free:.1f} GB")
    if free < FORENZO_NEED_FREE_GB:
        raise AuditError(f"only {free:.1f} GB free in the MNE data folder; the Forenzo2023 audit needs about "
                         f"{FORENZO_NEED_FREE_GB:.0f} GB for a moment (the files are deleted afterwards)")
    snapshot = hd.before_subject("Forenzo2023", ds, {}, sub)
    keep = RUNTIME.get("keep_raw")
    try:
        try:
            base = ds.data_path(sub)
        except Exception as e:
            if hd.is_access_error(e):
                log(f" [audit] the original repository refused the download ({str(e)[:120]}); trying MOABB's NEMAR mirror")
                hd.nemar_fetch("Forenzo2023", ds, sub, 3.0)
                base = ds.data_path(sub)
            else:
                raise
        sess, files = forenzo_run_files(str(base), sub, cfg["task"], cfg["axis"])
        if not files:
            raise AuditError(f"subject {sub}: no first-session {cfg['axis']} {cfg['task']} run files under {base}")
        infos = [(os.path.basename(p), read_forenzo_run(p)) for p in files]
        out = evaluate_forenzo_runs(infos)
        out.update({"source": f"MOABB {getattr(__import__('moabb'), '__version__', '?')} download of subject {sub}",
                    "session": sess})
    except AuditError:
        raise
    except Exception as e:
        raise AuditError(f"the Forenzo2023 audit could not read subject {sub}: {type(e).__name__}: {e}")
    finally:
        if not keep:
            try:
                freed = hd.after_subject("Forenzo2023", ds, {}, sub, snapshot)
                log(f" [audit] Forenzo2023 subject {sub}: downloaded files deleted ({freed:.1f} GB freed)")
            except Exception as e:
                log(f" [audit] could not delete the Forenzo2023 download ({e}); delete MNE-forenzo2023-data/Subject"
                    f"{sub:02d} and its zip by hand")
    return out


# =============================================================================================
# Pools
# =============================================================================================
def _forenzo_rows(fa):
    return pd.DataFrame(fa.get("runs", []))


def decide_pools(forenzo_dir=None, log=print):
    """Returns the pool record; computes and writes it (data/v43_pools.json) only if it does not exist yet."""
    path = pools_path()
    plan_h, set_h = config.development_plan_hash(), config.get_v43_settings_hash()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            rec = json.load(fh)
        if rec.get("settings_hash") != set_h or rec.get("plan_hash") != plan_h:
            raise AuditError(f"{path} was written with plan {rec.get('plan_hash')} / settings {rec.get('settings_hash')}; "
                             f"this code has {plan_h} / {set_h}. The pools are fixed once; restore the plan or start a new "
                             "results folder with a new data folder")
        log(f" [audit] pools read from {path} (fixed on {rec.get('created')})")
        return rec
    v = CONFIG["V43"]
    pool_a, pool_b = list(v["pool_a"]), list(v["pool_b"])
    audits = {}
    if "Forenzo2023" in v.get("audited", {}):
        fa = forenzo_audit(forenzo_dir, log=log)
        audits["Forenzo2023"] = {k: fa[k] for k in ("F1", "F2", "F2_fraction", "events", "passed", "source", "session")}
        audits["Forenzo2023"]["runs"] = fa["runs"]
        (pool_a if fa["passed"] else pool_b).append("Forenzo2023")
        log(f" [audit] Forenzo2023: F1 {'holds' if fa['F1'] else 'FAILS'}, F2 {fa['F2_fraction'] * 100:.1f}% of "
            f"{fa['events']} events with no other event within {v['forenzo_audit']['min_gap_s']:.1f} s "
            f"({'holds' if fa['F2'] else 'FAILS'}) -> pool {'a' if fa['passed'] else 'b'}")
    ds_order, subj_order = order_audit(pool_a + pool_b)
    usable = {r["Dataset"]: bool(r["Order_Usable"]) for r in ds_order.to_dict("records")}
    rec = {"created": datetime.now().isoformat(timespec="seconds"), "plan_hash": plan_h, "settings_hash": set_h,
           "code_release": config.CODE_RELEASE, "smoke": bool(RUNTIME.get("smoke")),
           "pool_a": pool_a, "pool_b": pool_b,
           "cttea_set": [d for d in pool_a if usable.get(d)],
           "cttea_descriptive": [d for d in pool_b if usable.get(d)],
           "order_audit": ds_order.to_dict("records"), "audits": audits}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, default=str)
    os.replace(tmp, path)
    subj_order.to_csv(os.path.join(os.path.dirname(path), "v43_order_audit_subjects.csv"), index=False)
    log(f" [audit] pools fixed and written to {path}")
    return rec


def pool_tables(rec):
    """The audit outcome as tables for the report (H_pools, H_order_audit, H_forenzo_audit)."""
    pools = [{"Dataset": d, "Pool": "a", "CausalTTEA_Set": d in rec["cttea_set"]} for d in rec["pool_a"]]
    pools += [{"Dataset": d, "Pool": "b", "CausalTTEA_Set": False, "CausalTTEA_Descriptive": d in rec["cttea_descriptive"]}
              for d in rec["pool_b"]]
    fz = rec.get("audits", {}).get("Forenzo2023")
    fz_df = pd.DataFrame(fz["runs"]) if fz else pd.DataFrame()
    if fz:
        fz_df.insert(0, "Session", fz.get("session"))
        fz_df["F1"] = fz["F1"]
        fz_df["F2"] = fz["F2"]
        fz_df["F2_Fraction"] = fz["F2_fraction"]
        fz_df["Passed"] = fz["passed"]
        fz_df["Source"] = fz["source"]
    return pd.DataFrame(pools), pd.DataFrame(rec.get("order_audit", [])), fz_df


def subject_order_table():
    p = os.path.join(os.path.dirname(pools_path()), "v43_order_audit_subjects.csv")
    return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()


def free_space_note():
    try:
        import heldout
        return shutil.disk_usage(heldout._download_root()).free / GB
    except Exception:
        return float("nan")
