"""
ProjectEEG v4.7.2 - corrected data of v4.7 (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, section 3).

  python code/main.py --v472-build [--raw-dir D:\\ProjectEEG_data\\raw]   (data environment; needs MNE and the network)

Input: the locked 4.7.1 data (data/v47_manifest.json, manifest ea63b24a9763, and its npz files in data/v47/); they are read,
never changed. Output: data/v472/ (one npz per subject-session) and data/v472_manifest.json. Rules, in this order:
  R1  scale correction: ds007221 subject-sessions with a median trial SD above 1,000 are multiplied by 1e-6 (Ma2022 and
      files already in microvolts unchanged); check: three subject-sessions rebuilt from the raw files (OpenNeuro, public
      unsigned address) with the 4.7.1 loader and the R1 factor must equal the new files within 0.001 SD (else STOP)
  R2  scale gate: median trial SD 0.1-500 microvolts per subject-session and max/min <= 50 per dataset (else STOP)
  R3  duplicated recordings: trial-level correlation scan per source; m = trials of the shorter session matching the other
      above r 0.99; m >= half -> both subject-sessions not usable; 1 <= m < half -> STOP
  R4  dead channels: a channel SD below 1e-4 x the session's median channel SD -> STOP
  then the plan's subject and dataset rules (3.4.4-5), O2 (3.5) and the test set on what remains. No trial is removed; trials
  above 5,000 microvolts are listed (sensitivity row S2).
A STOP is resolved only by a declared deviation (plan 3.4, item 6). The same command resumes: a complete manifest is not
rebuilt; a passed raw check is reused while its three target files are unchanged. Nothing here looks at a classification
result. This module imports neither torch nor evaluation code (data environment).
"""
import os
import gc
import json
import copy
import time
import hashlib
import traceback
from datetime import datetime

import numpy as np

from config import PATHS, RUNTIME, logger
from release import CODE_RELEASE
import build47
import loaders47 as L
import v47_settings as v7
import v472_settings as v72
from v47_settings import V47
from v472_settings import V472


class Stop(RuntimeError):
    """A rule of the amendment stops the build (exit code 2)."""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log(msg):
    line = f" [v4.7.2 build] {msg}"
    print(line)
    try:
        os.makedirs(PATHS["logs"], exist_ok=True)
        with open(os.path.join(PATHS["logs"], "v472_build.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{_now()} {msg}\n")
    except Exception:
        pass


# =============================================================================================
# Paths
# =============================================================================================
def _root():
    """data/ - or, in the smoke test, a folder inside the smoke results folder."""
    return os.path.join(PATHS["results"], V472["folders"]["smoke_data"]) if RUNTIME.get("smoke") else PATHS["data"]


def manifest_path():
    return os.path.join(_root(), V472["folders"]["manifest"])


def data_dir(ds):
    return os.path.join(_root(), V472["folders"]["data"], ds)


def subject_file(ds, sub, ses):
    return os.path.join(data_dir(ds), f"sub-{int(sub):03d}_{ses}.npz")


def erd_file(ds):
    return os.path.join(data_dir(ds), f"erd_{ds}.npz")


def rawcheck_dir():
    return os.path.join(build47.raw_dir(), V472["folders"]["rawcheck"])


def lock_path():
    return os.path.join(PATHS["logs"], "v472_lock.json")


def load_manifest():
    return build47._load_json(manifest_path(), None)


def _rel(path):
    return os.path.relpath(path, _root()).replace(os.sep, "/")


def _src_path(rel):
    return os.path.join(build47._root(), *str(rel).split("/"))


def _dataset_names(man):
    return list(V47["datasets"]) if not (man or {}).get("smoke") else list((man or {}).get("datasets", {}))


# =============================================================================================
# Measures (amendment section 3)
# =============================================================================================
def median_trial_sd(X):
    """R1/R2: the SD over samples of every trial and channel, its mean over channels, the median over trials."""
    X = np.asarray(X, dtype=np.float64)
    if X.size == 0:
        return float("nan")
    return float(np.median(np.std(X, axis=2).mean(axis=1)))


def r1_factor(ds, med):
    r = V472["r1"]
    return float(r["factor"]) if ds in r["datasets"] and np.isfinite(med) and med > float(r["threshold"]) else 1.0


def rescale(X, factor):
    X = np.asarray(X, dtype=np.float32)
    return X.copy() if factor == 1.0 else (X.astype(np.float64) * float(factor)).astype(np.float32)


def channel_sd_ratios(X):
    """R4: per channel, its SD over the whole session (all trials and samples) / the median of these SDs."""
    X = np.asarray(X, dtype=np.float64)
    sd = np.std(np.transpose(X, (1, 0, 2)).reshape(X.shape[1], -1), axis=1)
    med = float(np.median(sd))
    return sd / med if med > 0 else np.zeros_like(sd)


def spike_trials(X, limit):
    m = np.max(np.abs(np.asarray(X, dtype=np.float64)), axis=(1, 2))
    return [(int(i), float(m[i])) for i in np.flatnonzero(m > float(limit))]


def x_digest(X):
    """SHA-256 (16 hex) of the array's shape, dtype and bytes: independent of the npz container (whose zip entries carry
    the time of writing)."""
    X = np.ascontiguousarray(X)
    h = hashlib.sha256(f"{X.shape}|{X.dtype.str}|".encode())
    h.update(X.tobytes())
    return h.hexdigest()[:16]


def unit_trials(X, ch_idx, n_t):
    """R3: every trial as one vector (channels x samples), mean removed, scaled to unit norm (float32)."""
    V = np.asarray(X, dtype=np.float64)[:, ch_idx, :n_t].reshape(len(X), -1)
    V = V - V.mean(axis=1, keepdims=True)
    n = np.linalg.norm(V, axis=1, keepdims=True)
    V = np.divide(V, n, out=np.zeros_like(V), where=n > 0)
    return V.astype(np.float32)


def r3_scan(sessions, r_min, block=1024):
    """sessions: [(key, X (n, C, T), channel names)] of one source. Every trial is compared with every trial of every other
    subject-session (matches inside one subject-session are not counted). Returns ({(i, j): number of trials of session i
    that match some trial of session j with correlation > r_min}, {(i, j): largest correlation}, channels used, samples)."""
    if len(sessions) < 2:
        return {}, {}, [], 0
    ch0 = list(sessions[0][2])
    common = [c for c in ch0 if all(c in list(s[2]) for s in sessions[1:])]
    if not common:
        raise Stop("R3: the subject-sessions of one source share no channel")
    n_t = min(int(s[1].shape[2]) for s in sessions)
    parts, owner = [], []
    for i, (_, X, ch) in enumerate(sessions):
        ch = list(ch)
        parts.append(unit_trials(X, [ch.index(c) for c in common], n_t))
        owner.append(np.full(len(X), i, dtype=np.int64))
    M = np.concatenate(parts)
    owner = np.concatenate(owner)
    del parts
    counts, best = {}, {}
    r_min = float(r_min)
    for a in range(0, len(M), block):
        S = M[a:a + block] @ M.T
        rows, cols = np.nonzero(S > r_min)
        if len(rows):
            oi, oj = owner[a + rows], owner[cols]
            keep = oi != oj
            rows, cols, oi, oj = rows[keep], cols[keep], oi[keep], oj[keep]
            vals = S[rows, cols]
            for (r, j) in {(int(r), int(j)) for r, j in zip(rows, oj)}:
                k = (int(owner[a + r]), j)
                counts[k] = counts.get(k, 0) + 1
            for i_, j_, v in zip(oi, oj, vals):
                k = (int(i_), int(j_))
                if float(v) > best.get(k, -1.0):
                    best[k] = float(v)
        del S
    return counts, best, common, n_t


def r3_pairs(keys, n_trials, counts, best, fraction):
    """Pairs of subject-sessions with any match: m = matching trials of the shorter one (equal length: the larger of the two
    counts). Returns [record] with 'band' 'duplicate' or 'partial'."""
    out = []
    seen = set()
    for (i, j) in sorted(counts):
        a, b = min(i, j), max(i, j)
        if (a, b) in seen:
            continue
        seen.add((a, b))
        c_ab, c_ba = counts.get((a, b), 0), counts.get((b, a), 0)
        na, nb = int(n_trials[a]), int(n_trials[b])
        if na < nb:
            m, short = c_ab, na
        elif nb < na:
            m, short = c_ba, nb
        else:
            m, short = max(c_ab, c_ba), na
        if m == 0:
            continue
        band = "duplicate" if m >= float(fraction) * short else "partial"
        out.append({"a": keys[a], "b": keys[b], "trials_a": na, "trials_b": nb, "matched_a": int(c_ab), "matched_b": int(c_ba),
                    "m": int(m), "shorter_trials": short, "max_r": max(best.get((a, b), 0.0), best.get((b, a), 0.0)),
                    "band": band})
    return out


def _key(ds, sub, ses):
    return [ds, int(sub), ses]


def _key_txt(k):
    return f"{k[0]} sub-{int(k[1]):03d} {k[2]}"


# =============================================================================================
# Manifest
# =============================================================================================
VOLATILE = ("updated", "manifest_hash", "created", "note", "log")


def manifest_hash(man):
    core = {k: v for k, v in man.items() if k not in VOLATILE}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def write_manifest(man):
    man["updated"] = _now()
    man["manifest_hash"] = manifest_hash(json.loads(json.dumps(man, default=str)))
    build47._atomic_json(manifest_path(), man)
    return man


def init_manifest(src):
    return {"version": V472["version"], "code_release": CODE_RELEASE, "created": _now(),
            "amendment_hash": v72.amendment_hash(), "v472_settings_hash": v72.settings_hash(),
            "plan_hash": v7.plan_hash(), "settings_hash": v7.settings_hash(),
            "source_manifest_hash": (src or {}).get("manifest_hash"), "source_manifest": "v47_manifest.json",
            "smoke": bool((src or {}).get("smoke")), "equivalence": copy.deepcopy((src or {}).get("equivalence")),
            "listings": copy.deepcopy((src or {}).get("listings")), "datasets": {}, "complete": False}


def session_files(ds, ses, e=None):
    """[(subject, path, sha256)] of the usable subject-sessions of one session (v4.7.2 files), ascending subject number."""
    e = e if e is not None else ((load_manifest() or {}).get("datasets", {}).get(ds) or {})
    out = []
    for s, v in sorted((e.get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
        r = (v.get("sessions") or {}).get(ses) or {}
        if r.get("status") == "usable":
            out.append((int(s), os.path.join(_root(), *str(r["file"]).split("/")), r.get("sha256")))
    return out


def sessions_of(ds, man=None):
    e = ((man or load_manifest() or {}).get("datasets", {}) or {}).get(ds) or {}
    return [s for s in (V47["sessions"].get(ds) or sorted(e.get("sessions", {}))) if s in (e.get("sessions") or {})]


def session_digest(ds, ses, man=None):
    e = ((man or load_manifest() or {}).get("datasets", {}) or {}).get(ds) or {}
    files = [(s, sha) for s, _, sha in session_files(ds, ses, e)]
    return hashlib.sha256(json.dumps(files).encode()).hexdigest()[:8]


def files_ok(ds, e):
    for ses in sessions_of(ds, {"datasets": {ds: e}}):
        for _, p, sha in session_files(ds, ses, e):
            if not os.path.exists(p) or L.sha256_file(p) != sha:
                return False
    if e.get("erd_file"):
        p = os.path.join(_root(), *e["erd_file"].split("/"))
        if not os.path.exists(p) or L.sha256_file(p) != e.get("erd_sha256"):
            return False
    return True


def load_session(ds, ses):
    """(X, y, int groups, ch_names) of one session from the v4.7.2 files: the usable subject-sessions in ascending subject
    number; fails closed if the manifest or a file does not match (as build47.load_session)."""
    man = load_manifest()
    e = (man or {}).get("datasets", {}).get(ds)
    if not e or e.get("status") != "included":
        raise RuntimeError(f"{ds}: not included in {manifest_path()}")
    files = session_files(ds, ses, e)
    if not files:
        raise RuntimeError(f"{ds} {ses}: no usable subject-session in the manifest")
    Xs, ys, gs, ch = [], [], [], None
    for s, p, sha in files:
        if not os.path.exists(p) or L.sha256_file(p) != sha:
            raise RuntimeError(f"{ds} {ses} subject {s}: the file is missing or differs from the manifest")
        with np.load(p, allow_pickle=True) as z:
            Xs.append(np.asarray(z["X"], dtype=np.float32))
            ys.append(np.asarray(z["y"], dtype=np.int64))
            c = [str(x) for x in z["ch_names"].tolist()]
        if ch is None:
            ch = c
        elif c != ch:
            raise RuntimeError(f"{ds} {ses} subject {s}: channels differ from the session's first subject")
        gs.append(np.full(len(ys[-1]), s, dtype=np.int64))
    t = min(x.shape[2] for x in Xs)
    return np.concatenate([x[:, :, :t] for x in Xs]), np.concatenate(ys), np.concatenate(gs), ch


def _inputs_match(man):
    return (man.get("amendment_hash"), man.get("v472_settings_hash"), man.get("plan_hash"), man.get("settings_hash")) == \
        (v72.amendment_hash(), v72.settings_hash(), v7.plan_hash(), v7.settings_hash())


def check_manifest():
    """(ok, rows, manifest): present, its own hash, built from the locked 4.7.1 data with this amendment and these settings,
    complete (raw check passed, no stop), every file's SHA-256."""
    man = load_manifest()
    rows = []
    if man is None:
        return False, [{"Dataset": "-", "Status": f"{manifest_path()} is missing: run  python code/main.py --v472-build  first"}], None
    ok = True
    rec = manifest_hash(json.loads(json.dumps(man, default=str)))
    if man.get("manifest_hash") != rec:
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"its stored hash {man.get('manifest_hash')} differs from its content "
                                                     f"({rec}): changed outside the build"})
    if not _inputs_match(man):
        ok = False
        rows.append({"Dataset": "manifest", "Status": "built with another amendment, v4.7.2 settings, v4.7 plan or v4.7 settings "
                                                     f"({man.get('amendment_hash')} / {man.get('v472_settings_hash')} / "
                                                     f"{man.get('plan_hash')} / {man.get('settings_hash')})"})
    if not man.get("smoke") and man.get("source_manifest_hash") != V472["source"]["manifest_hash"]:
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"built from the 4.7 manifest {man.get('source_manifest_hash')}, not the "
                                                     f"locked {V472['source']['manifest_hash']}"})
    if man.get("stopped"):
        ok = False
        rows.append({"Dataset": "manifest", "Status": f"the build stopped: {str(man['stopped'])[:300]}"})
    if not man.get("complete"):
        ok = False
        rows.append({"Dataset": "manifest", "Status": "not complete (raw check not passed, or the build did not finish)"})
    for ds, e in (man.get("datasets") or {}).items():
        if e.get("status") != "included":
            rows.append({"Dataset": ds, "Status": f"{e.get('status')}: {e.get('reason', '')}"})
            continue
        if not files_ok(ds, e):
            ok = False
            rows.append({"Dataset": ds, "Status": "a subject-session file (or the timing-check file) is missing or its SHA-256 "
                                                  "differs from the manifest"})
            continue
        ses = e.get("sessions") or {}
        ses_txt = ", ".join(f"{k} {v.get('n_subjects')}" for k, v in ses.items())
        rows.append({"Dataset": ds, "Status": f"ok ({e.get('n_subjects_included')} subjects; sessions {ses_txt}; O2 "
                                              f"{'passes' if (e.get('order') or {}).get('O2_pass') else 'fails'})"})
    return ok, rows, man


# =============================================================================================
# R1 and its raw check
# =============================================================================================
def apply_r1(src):
    """Reads every usable 4.7.1 subject-session (SHA-256 checked), applies R1 and writes the copy to data/v472/. Returns
    {(ds, sub, ses): record}."""
    recs = {}
    for ds in _dataset_names(src):
        e = (src.get("datasets") or {}).get(ds) or {}
        if e.get("status") != "included":
            continue
        n_f = 0
        for s, v in sorted((e.get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
            for ses, r in sorted((v.get("sessions") or {}).items()):
                if r.get("status") != "usable":
                    continue
                p = _src_path(r["file"])
                if not os.path.exists(p) or L.sha256_file(p) != r.get("sha256"):
                    raise Stop(f"R1: the 4.7.1 file {r['file']} is missing or differs from data/v47_manifest.json")
                with np.load(p, allow_pickle=True) as z:
                    arrays = {k: np.asarray(z[k]) for k in z.files}
                X = arrays["X"]
                med0 = median_trial_sd(X)
                f = r1_factor(ds, med0)
                Xn = rescale(X, f)
                arrays["X"] = Xn
                out = subject_file(ds, s, ses)
                build47._save_npz(out, **arrays)
                n_f += int(f != 1.0)
                recs[(ds, int(s), ses)] = {"file": _rel(out), "sha256": L.sha256_file(out), "x_sha256": x_digest(Xn),
                                           "source_file": r["file"], "source_sha256": r["sha256"], "r1_factor": f,
                                           "median_sd_before": med0, "median_sd_after": median_trial_sd(Xn),
                                           "max_abs_uV": float(np.max(np.abs(Xn))) if Xn.size else float("nan"),
                                           "trials": int(len(Xn)), "channels": int(Xn.shape[1]), "samples": int(Xn.shape[2])}
                del X, Xn, arrays
        _log(f"R1 {ds}: {sum(1 for k in recs if k[0] == ds)} subject-sessions copied to {_rel(data_dir(ds))}; "
             f"{n_f} multiplied by {V472['r1']['factor']:g}")
        gc.collect()
    return recs


def _fetch(entry, dest):
    last = None
    for k in range(build47.FETCH_TRIES):
        try:
            return L.fetch(entry, dest)
        except Exception as ex:
            last = ex
            time.sleep(0 if RUNTIME.get("smoke") else 5 * (k + 1))
    raise RuntimeError(f"{entry['filename']}: download failed {build47.FETCH_TRIES} times - {type(last).__name__}: {last}") from last


def raw_check(src, recs):
    """R1 check: the three subject-sessions of V472['raw_check'] rebuilt from the raw files (public unsigned OpenNeuro
    address; sizes compared with the pinned listing and logged) with the 4.7.1 loader (build47.read_session_ds007221,
    data_io.ensure_microvolt_scale, float32) and the R1 factor; the maximum absolute difference to the data/v472 file must
    be at most 0.001 SD of that file. Returns the record (status 'passed' or 'failed'); network or import errors raise."""
    from data_io import ensure_microvolt_scale
    rc = V472["raw_check"]
    tol = float(rc["max_abs_diff_sd"])
    work = json.loads(json.dumps(src, default=str))
    listing = build47.get_listing(work, "ds007221")
    recordings = L.read_tsv(build47.doc_file("ds007221", listing, "recordings.tsv"))
    out = {"status": "passed", "reason": "", "base_url": rc["unsigned_base"], "listing_sha256": (work.get("listings") or {}).get(
        "ds007221", {}).get("sha256"), "max_abs_diff_sd": tol, "items": [], "checked": _now()}
    fails, needs = [], {}
    for ds, sub, ses, f_exp in rc["subject_sessions"]:
        if ds not in needs:
            needs[ds] = build47.needed_ds007221(ds, recordings, listing)
        item = needs[ds].get((int(sub), ses))
        key = (ds, int(sub), ses)
        it = {"dataset": ds, "subject": int(sub), "session": ses, "expected_factor": float(f_exp), "files": []}
        out["items"].append(it)
        if item is None or item["missing"] or key not in recs:
            it["status"] = "failed"
            it["reason"] = "not in the pinned listing or not a usable 4.7.1 subject-session"
            fails.append(f"{_key_txt(list(key))}: {it['reason']}")
            continue
        local = {}
        for n in item["files"]:
            e = listing[n]
            dest = os.path.join(rawcheck_dir(), "ds007221", *n.split("/"))
            r = _fetch({"filename": n, "size": e.get("size"), "urls": [rc["unsigned_base"] + n]}, dest)
            local[n] = (dest, L.sha256_file(dest))
            it["files"].append({"file": n, "listing_bytes": e.get("size"), "bytes": int(r["bytes"]), "source": r["source"],
                                "md5_checked": bool(r.get("md5_checked")), "size_differs": bool(r.get("listing_size_differs"))})
            _log(f"raw check {_key_txt(list(key))}: {n} {r['bytes']} bytes (listing {e.get('size')}; {r['source']})")
        try:
            res, _ = build47.read_session_ds007221(ds, item, local, src["datasets"][ds]["channels"], probe=False)
        except L.AuditError as ex:
            it.update({"status": "failed", "reason": f"the 4.7.1 loader refused the raw files: {ex}"})
            fails.append(f"{_key_txt(list(key))}: {it['reason']}")
            continue
        finally:
            build47.delete_raw([p for p, _ in local.values()])
        rec = recs[key]
        f = float(rec["r1_factor"])
        it["factor"] = f
        Xr = ensure_microvolt_scale(res["X"]).astype(np.float32) if res.get("X") is not None else None
        with np.load(os.path.join(_root(), *rec["file"].split("/")), allow_pickle=True) as z:
            Xt, yt = np.asarray(z["X"]), np.asarray(z["y"])
        with np.load(_src_path(rec["source_file"]), allow_pickle=True) as z:
            Xo = np.asarray(z["X"])
        reasons = []
        if f != float(f_exp):
            reasons.append(f"R1 factor {f:g}, expected {float(f_exp):g}")
        if Xr is None or len(Xr) != len(Xt):
            reasons.append(f"{0 if Xr is None else len(Xr)} trials rebuilt, {len(Xt)} in the file")
        elif not np.array_equal(np.asarray(res["y"]), yt):
            reasons.append("labels differ from the file")
        elif Xr.shape[1] != Xt.shape[1] or Xr.shape[2] < Xt.shape[2]:
            reasons.append(f"shape {Xr.shape} rebuilt, {Xt.shape} in the file")
        else:
            t1 = Xt.shape[2]
            sd = float(np.std(Xt.astype(np.float64)))
            diff = float(np.max(np.abs(rescale(Xr[:, :, :t1], f).astype(np.float64) - Xt.astype(np.float64)))) / sd if sd > 0 else float("inf")
            sd0 = float(np.std(Xo.astype(np.float64)))
            it.update({"trials": int(len(Xt)), "max_abs_diff_sd": diff, "target_sd": sd,
                       "diag_vs_471_file_sd": float(np.max(np.abs(Xr[:, :, :t1].astype(np.float64) - Xo.astype(np.float64)))) / sd0
                       if sd0 > 0 else float("inf"), "target_x_sha256": rec["x_sha256"]})
            if not diff <= tol:
                reasons.append(f"max abs difference {diff:.3g} SD (> {tol})")
        it["status"] = "failed" if reasons else "passed"
        it["reason"] = "; ".join(reasons)
        _log(f"raw check {_key_txt(list(key))}: {it['status']}" + (f" - {it['reason']}" if reasons else
             f" (max abs difference {it['max_abs_diff_sd']:.2e} SD, factor {f:g})"))
        if reasons:
            fails.append(f"{_key_txt(list(key))}: {it['reason']}")
        gc.collect()
    if fails:
        out.update({"status": "failed", "reason": "; ".join(fails)})
    return out


def _reuse_raw_check(old, recs):
    """A passed raw check of an earlier run, if its three target arrays are unchanged."""
    rc = (old or {}).get("raw_check") or {}
    if rc.get("status") != "passed" or rc.get("base_url") != V472["raw_check"]["unsigned_base"]:
        return None
    for it in rc.get("items", []):
        rec = recs.get((it["dataset"], int(it["subject"]), it["session"]))
        if rec is None or rec["x_sha256"] != it.get("target_x_sha256"):
            return None
    return dict(rc, reused=True)


# =============================================================================================
# R2-R4, spikes
# =============================================================================================
def r2_gate(recs):
    g = V472["r2"]
    rows, fails = {}, []
    for ds in sorted({k[0] for k in recs}):
        meds = {k: r["median_sd_after"] for k, r in recs.items() if k[0] == ds}
        v = np.array(list(meds.values()), dtype=float)
        lo, hi = float(np.min(v)), float(np.max(v))
        ratio = hi / lo if lo > 0 else float("inf")
        outside = [_key_txt(list(k)) + f" ({m:.3g})" for k, m in meds.items()
                   if not (float(g["min_median_sd"]) <= m <= float(g["max_median_sd"]))]
        rows[ds] = {"subject_sessions": len(v), "min": lo, "max": hi, "ratio": ratio, "outside": outside,
                    "expected_range": V472["expected"]["r2_range"].get(ds), "expected_ratio": V472["expected"]["r2_ratio"].get(ds),
                    "passed": not outside and ratio <= float(g["max_ratio"])}
        if outside:
            fails.append(f"{ds}: median trial SD outside {g['min_median_sd']}-{g['max_median_sd']} microvolts: "
                         + ", ".join(outside[:6]))
        if ratio > float(g["max_ratio"]):
            fails.append(f"{ds}: largest / smallest median trial SD {ratio:.3g} (> {g['max_ratio']})")
        _log(f"R2 {ds}: median trial SD {lo:.3g} to {hi:.3g} microvolts, ratio {ratio:.3g} -> "
             f"{'passes' if rows[ds]['passed'] else 'FAILS'}")
    return {"datasets": rows, "passed": not fails, "reason": "; ".join(fails)}


def r3_run(recs, src):
    """The R3 scan per source over the R1 copies; returns the record (pairs, excluded subject-sessions)."""
    r3 = V472["r3"]
    names = _dataset_names(src)
    pairs, info = [], {}
    for source, dss in r3["sources"].items():
        dss = [d for d in dss if d in names]
        keys = sorted([k for k in recs if k[0] in dss], key=lambda k: (dss.index(k[0]), k[1], k[2]))
        if not keys:
            continue
        sess = []
        for k in keys:
            with np.load(os.path.join(_root(), *recs[k]["file"].split("/")), allow_pickle=True) as z:
                sess.append((k, np.asarray(z["X"]), [str(c) for c in z["ch_names"].tolist()]))
        t0 = time.perf_counter()
        counts, best, common, n_t = r3_scan(sess, r3["r_min"])
        n_tr = [len(s[1]) for s in sess]
        del sess
        gc.collect()
        found = r3_pairs([_key(*k) for k in keys], n_tr, counts, best, r3["duplicate_fraction"])
        pairs += [dict(p, source=source) for p in found]
        info[source] = {"datasets": dss, "subject_sessions": len(keys), "trials": int(sum(n_tr)), "channels": common,
                        "samples": int(n_t), "pairs": len(found), "seconds": round(time.perf_counter() - t0, 1)}
        _log(f"R3 {source}: {len(keys)} subject-sessions, {sum(n_tr)} trials, {len(common)} channels x {n_t} samples: "
             f"{len(found)} pair(s) with a trial correlated above {r3['r_min']}")
    for p in pairs:
        _log(f"R3 pair {_key_txt(p['a'])} / {_key_txt(p['b'])}: m {p['m']} of {p['shorter_trials']} trials, max r "
             f"{p['max_r']:.6f} -> {p['band']}")
    partial = [p for p in pairs if p["band"] == "partial"]
    dup = [p for p in pairs if p["band"] == "duplicate"]
    excluded = sorted({tuple(p["a"]) for p in dup} | {tuple(p["b"]) for p in dup}, key=lambda k: (names.index(k[0]), k[1], k[2]))
    exp = sorted([sorted([tuple(e[:3]), tuple(e[3:])]) for e in V472["expected"]["r3_pairs"]])
    got = sorted([sorted([tuple(p["a"]), tuple(p["b"])]) for p in dup])
    return {"r_min": float(r3["r_min"]), "duplicate_fraction": float(r3["duplicate_fraction"]), "sources": info,
            "pairs": pairs, "partial": partial, "excluded": [list(k) for k in excluded],
            "matches_expected": got == exp,
            "passed": not partial,
            "reason": "; ".join(f"partial copy {_key_txt(p['a'])} / {_key_txt(p['b'])}: m {p['m']} of {p['shorter_trials']}"
                                for p in partial)}


def r4_and_spikes(recs, usable):
    lim = float(V472["r4"]["min_ratio"])
    dead, ratios, spikes = [], {}, []
    for k in usable:
        with np.load(os.path.join(_root(), *recs[k]["file"].split("/")), allow_pickle=True) as z:
            X = np.asarray(z["X"])
            ch = [str(c) for c in z["ch_names"].tolist()]
        rr = channel_sd_ratios(X)
        i = int(np.argmin(rr))
        ratios[k] = (float(rr[i]), ch[i])
        for j in np.flatnonzero(rr < lim):
            dead.append(f"{_key_txt(list(k))} {ch[int(j)]} (ratio {float(rr[int(j)]):.2e})")
        for t, m in spike_trials(X, V472["spike_uV"]):
            spikes.append({"dataset": k[0], "subject": int(k[1]), "session": k[2], "trial": t, "max_abs_uV": m})
        del X
    kmin = min(ratios, key=lambda k: ratios[k][0]) if ratios else None
    r4 = {"min_ratio": lim, "smallest": ({"subject_session": _key_txt(list(kmin)), "channel": ratios[kmin][1],
                                          "ratio": ratios[kmin][0]} if kmin else None),
          "expected_smallest": V472["expected"]["r4_min_ratio"], "dead": dead, "passed": not dead,
          "reason": ("dead channel(s): " + ", ".join(dead[:6])) if dead else ""}
    exp = sorted(tuple(x) for x in V472["expected"]["spike_trials"])
    got = sorted((s["dataset"], s["subject"], s["session"], s["trial"]) for s in spikes)
    sp = {"limit_uV": float(V472["spike_uV"]), "trials": spikes,
          "subject_sessions": sorted({(s["dataset"], s["subject"], s["session"]) for s in spikes}),
          "matches_expected": got == exp}
    _log(f"R4: smallest channel SD ratio {r4['smallest']['ratio'] if kmin else float('nan'):.3g} "
         f"({r4['smallest']['subject_session'] if kmin else '-'}) -> {'passes' if not dead else 'FAILS'}; "
         f"{len(spikes)} trial(s) above {V472['spike_uV']:g} microvolts (kept)")
    return r4, sp


# =============================================================================================
# Assembly (plan 3.4 items 4-5 and 3.5 on what remains)
# =============================================================================================
def assemble(src, man, recs, excluded, smoke=False):
    excl = {tuple(k) for k in excluded}
    rules = V47["rules"]
    for ds in _dataset_names(src):
        e_src = (src.get("datasets") or {}).get(ds) or {}
        e = copy.deepcopy(e_src)
        e.pop("updated", None)
        if e_src.get("status") != "included":
            man["datasets"][ds] = e
            continue
        subjects, zs, per_ses = {}, {}, {}
        for s, v in (e_src.get("subjects") or {}).items():
            sv = copy.deepcopy(v)
            for ses, r in (v.get("sessions") or {}).items():
                if r.get("status") != "usable":
                    continue
                k = (ds, int(s), ses)
                r2 = dict(copy.deepcopy(r), **recs[k])
                if k in excl:
                    r2.update({"status": "not usable", "reason": "duplicated recording (amendment rule R3)"})
                else:
                    zs[f"{s}_{ses}"] = r.get("runs_z")
                    per_ses.setdefault(ses, []).append(int(s))
                sv["sessions"][ses] = r2
            use = [ses for ses, r in sv["sessions"].items() if r.get("status") == "usable"]
            sv["status"] = "included" if use else "excluded"
            if not use:
                sv["reason"] = "no usable session after rule R3"
            subjects[str(s)] = sv
        use = sorted(int(s) for s, v in subjects.items() if v["status"] == "included")
        zv = np.array([v for v in zs.values() if v is not None and np.isfinite(v)], dtype=float)
        med = float(np.median(zv)) if len(zv) else float("nan")
        o2 = bool(np.isfinite(med) and med >= float(V47["order_o2_min_median_z"]))
        ses_info = {ses: {"subjects": sorted(v), "n_subjects": len(v),
                          "n_trials": int(sum(subjects[str(s)]["sessions"][ses]["trials"] for s in v))}
                    for ses, v in sorted(per_ses.items())}
        e.update({"subjects": subjects, "subjects_included": use, "n_subjects_included": len(use), "sessions": ses_info,
                  "order": {"O1": bool(V47["order_o1"].get(ds)), "O2_median_z": med, "O2_pass": o2,
                            "O2_min_z": float(np.min(zv)) if len(zv) else None, "runs_z": zs}})
        for key in ("erd_file", "erd_sha256", "erd_subject_sessions"):
            e.pop(key, None)
        if e_src.get("erd_file"):
            p = _src_path(e_src["erd_file"])
            if os.path.exists(p) and L.sha256_file(p) == e_src.get("erd_sha256"):
                with np.load(p, allow_pickle=True) as z:
                    arr = {k_: np.asarray(z[k_]) for k_ in z.files}
                keep = [i for i, kk in enumerate(arr["keys"].tolist()) if str(kk) in zs]
                arr["erd_db"], arr["keys"] = arr["erd_db"][keep], arr["keys"][keep]
                build47._save_npz(erd_file(ds), **arr)
                e.update({"erd_file": _rel(erd_file(ds)), "erd_sha256": L.sha256_file(erd_file(ds)),
                          "erd_subject_sessions": len(keep), "erd_source": e_src["erd_file"]})
        if not smoke and len(use) < int(rules["min_subjects"]):
            e.update({"status": "excluded", "reason": f"{len(use)} subjects with a usable session after rule R3 "
                                                      f"(< {rules['min_subjects']}; dataset rule)"})
        else:
            e.update({"status": "included", "reason": "meets all rules (v4.7.2: R1-R4 applied)"})
        man["datasets"][ds] = e
        ses_txt = ", ".join("%s %d" % (k_, v_["n_subjects"]) for k_, v_ in ses_info.items())
        _log(f"{ds}: {e['status']} - {len(use)} subjects; sessions {ses_txt}; O2 median z {med:+.2f} "
             f"({'passes' if o2 else 'FAILS'})")
    names = _dataset_names(src)
    man["included"] = [n for n in names if (man["datasets"].get(n) or {}).get("status") == "included"]
    man["test_set"] = build47.test_set(man) if not smoke else list(man["included"])
    return man


# =============================================================================================
# Main entry (--v472-build)
# =============================================================================================
def _complete_and_intact(man):
    if not man or not man.get("complete") or man.get("stopped") or not _inputs_match(man):
        return False
    if man.get("manifest_hash") != manifest_hash(json.loads(json.dumps(man, default=str))):
        return False
    return all(files_ok(ds, e) for ds, e in (man.get("datasets") or {}).items() if e.get("status") == "included")


def prepare_v472():
    """Returns (manifest, exit code): 0 complete, 1 something left to do (run again), 2 stopped by a rule or a check."""
    smoke = bool(RUNTIME.get("smoke"))
    _log("=" * 90)
    _log(f"ProjectEEG v4.7.2 build (code release {CODE_RELEASE}) - amendment {v72.amendment_hash()}, v4.7.2 settings "
         f"{v72.settings_hash()}, v4.7 plan {v7.plan_hash()}, v4.7 settings {v7.settings_hash()}")
    fz_ok, fz_rows = v72.frozen_check()
    if not fz_ok and not smoke:
        for n_, a, b in fz_rows:
            if a != b:
                _log(f"  {n_}: frozen {a}, found {b}")
        _log("STOP: a frozen file, plan, amendment or settings differ from the frozen version; restore them from the release zip.")
        return None, 2
    old = load_manifest()
    if old and old.get("complete") and os.path.exists(lock_path()):
        _log("the v4.7.2 manifest is complete and the v4.7.2 analysis has started: no change is made to it")
        return old, 0
    ok, rows, src = build47.check_manifest()
    if not ok or src is None:
        for r in rows:
            _log(f"  4.7.1 data {r.get('Dataset')}: {r.get('Status')}")
        _log("STOP: the locked 4.7.1 data (data/v47_manifest.json and data/v47/) are not complete or differ from their manifest.")
        return None, 2
    if not smoke and src.get("manifest_hash") != V472["source"]["manifest_hash"]:
        _log(f"STOP: data/v47_manifest.json has hash {src.get('manifest_hash')}; v4.7.2 corrects the locked 4.7.1 data "
             f"(manifest {V472['source']['manifest_hash']}).")
        return None, 2
    if _complete_and_intact(old) and old.get("source_manifest_hash") == src.get("manifest_hash"):
        _log(f"data/v472_manifest.json is complete (manifest {old['manifest_hash']}); nothing to do")
        return old, 0
    if old and old.get("stopped") and _inputs_match(old) and old.get("source_manifest_hash") == src.get("manifest_hash"):
        _log(f"STOP (earlier run): {old['stopped']}. A stop is resolved only by a declared deviation (plan 3.4 item 6). "
             "Send results_v472/logs/v472_build.log and data/v472_manifest.json.")
        return old, 2
    man = init_manifest(src)
    code = 0
    try:
        recs = apply_r1(src)
        by_ds = {}
        for k, r in recs.items():
            d = by_ds.setdefault(k[0], {"subject_sessions": 0, "rescaled": 0, "before": [], "after": []})
            d["subject_sessions"] += 1
            d["rescaled"] += int(r["r1_factor"] != 1.0)
            d["before"].append(r["median_sd_before"])
            d["after"].append(r["median_sd_after"])
        man["r1"] = {"threshold": V472["r1"]["threshold"], "factor": V472["r1"]["factor"], "datasets": {
            ds: {"subject_sessions": d["subject_sessions"], "rescaled": d["rescaled"],
                 "median_sd_before": [float(min(d["before"])), float(max(d["before"]))],
                 "median_sd_after": [float(min(d["after"])), float(max(d["after"]))]} for ds, d in by_ds.items()}}
        if smoke:
            man["raw_check"] = {"status": "not run (smoke test)"}
        else:
            rc = _reuse_raw_check(old, recs)
            if rc is None:
                _log("R1 check: three subject-sessions rebuilt from the raw files (OpenNeuro ds007221 1.0.3, public unsigned "
                     "address)")
                try:
                    rc = raw_check(src, recs)
                except Exception as ex:
                    logger.warning(traceback.format_exc())
                    rc = {"status": "error", "reason": build47._err_text(ex)[:600], "checked": _now()}
                    _log(f"R1 check could not run - {rc['reason']}; run the same command again (data environment, network)")
                    code = 1
                else:
                    _log(f"R1 check: {rc['status']}" + (f" - {rc['reason']}" if rc.get("reason") else ""))
            else:
                _log("R1 check: passed in an earlier run for the same three files (reused)")
            man["raw_check"] = rc
            if rc["status"] == "failed":
                raise Stop(f"R1 check: {rc['reason']}")
        r2 = r2_gate(recs)
        man["r2"] = r2
        if not r2["passed"]:
            raise Stop(f"R2: {r2['reason']}")
        r3 = r3_run(recs, src)
        man["r3"] = r3
        if not r3["passed"]:
            raise Stop(f"R3: {r3['reason']}")
        excl = {tuple(k) for k in r3["excluded"]}
        usable = [k for k in recs if k not in excl]
        r4, spikes = r4_and_spikes(recs, usable)
        man["r4"], man["spikes"] = r4, spikes
        if not r4["passed"]:
            raise Stop(f"R4: {r4['reason']}")
        man["counts"] = {"subject_sessions_before": len(recs), "subject_sessions_after": len(usable),
                         "expected_before": V472["expected"]["subject_sessions_before"],
                         "expected_after": V472["expected"]["subject_sessions_after"]}
        assemble(src, man, recs, r3["excluded"], smoke=smoke)
        exp_n = V472["expected"]["n_subjects"]
        man["counts"]["subjects"] = {ds: (man["datasets"].get(ds) or {}).get("n_subjects_included") for ds in _dataset_names(src)}
        man["counts"]["expected_subjects"] = exp_n
        if not smoke and r3.get("matches_expected") is False:
            _log("NOTE: the R3 pairs differ from the pairs expected in the amendment (no rule; reported)")
        if not smoke and spikes.get("matches_expected") is False:
            _log("NOTE: the trials above 5,000 microvolts differ from those listed in the amendment (no rule; reported)")
    except Stop as ex:
        man["stopped"] = str(ex)
        man["complete"] = False
        write_manifest(man)
        _log(f"STOP (amendment rule): {ex}. A stop is resolved only by a declared deviation. Send "
             "results_v472/logs/v472_build.log and data/v472_manifest.json.")
        return man, 2
    man["complete"] = code == 0
    man = write_manifest(man)
    _log(f"manifest {man['manifest_hash']}: included {man['included']}; test set {man['test_set']}; "
         f"{man['counts']['subject_sessions_after']} of {man['counts']['subject_sessions_before']} subject-sessions usable; "
         f"{'complete' if man['complete'] else 'NOT complete'}")
    return man, code


# =============================================================================================
# Smoke test only (analysis environment): stand-in 4.7 data, then the real v4.7.2 build on them
# =============================================================================================
def smoke_data():
    """Stand-in 4.7.1 data for the v4.7.2 smoke test, written as build47 writes them (inside the smoke results folder):
    every dataset x session is the BNCI2014_001 checkpoint with each subject's trials permuted and independent noise
    (0.5 x each trial's SD, so copies of a trial in different sessions correlate at about 0.8: no near-copies); XEnvGraz and the first half of the XEnvHybridGraz subjects are
    multiplied by 1e6 (R1), one Ma2022 subject-session is an exact copy of another (R3) and one Ma2022 trial holds a
    6,000 microvolt value (spike list). The numbers mean nothing."""
    from data_io import load_dataset
    name = V47["equivalence"]["dataset"]
    X, y, g, ch, _ = load_dataset(name)
    X, y, g = np.asarray(X), np.asarray(y), np.asarray(g)
    man = build47.init_manifest()
    man.update({"smoke": True, "note": "STAND-IN data for the v4.7.2 smoke test (BNCI2014_001 session 1)",
                "equivalence": {"status": "not run (smoke test)"}})
    subs_ckpt = sorted(int(s) for s in np.unique(g))
    for k, ds in enumerate(V47["datasets"]):
        ids = V47["subjects"][ds][:len(subs_ckpt)]
        subjects, ses_info = {}, {}
        for j, ses in enumerate(V47["sessions"][ds]):
            rng = np.random.RandomState(4720 + 10 * k + j)
            for i_s, (s_ck, s) in enumerate(zip(subs_ckpt, ids)):
                m = np.flatnonzero(g == s_ck)
                m = m[rng.permutation(len(m))]
                sd_t = np.std(X[m].astype(np.float64), axis=(1, 2), keepdims=True)
                Xs = (X[m] + 0.5 * sd_t * rng.standard_normal(X[m].shape)).astype(np.float32)
                ys = y[m]
                if ds == "XEnvGraz" or (ds == "XEnvHybridGraz" and i_s < len(ids) // 2):
                    Xs = (Xs.astype(np.float64) * 1e6).astype(np.float32)
                if ds == "Ma2022" and i_s == 0 and j == 2:
                    Xs[5, 0, 10] = 6000.0
                path = build47.subject_file(ds, s, ses)
                build47._save_npz(path, X=Xs, y=ys.astype(np.int64), run=np.ones(len(m), np.int16),
                                  onset=np.arange(len(m), dtype=float) * 8.0, ch_names=np.array(ch))
                z = build47.runs_z(ys)
                subjects.setdefault(str(s), {"status": "included", "reason": "", "sessions": {}})["sessions"][ses] = {
                    "status": "usable", "file": build47._rel(path), "sha256": L.sha256_file(path), "trials": int(len(m)),
                    "class_counts": [int(np.sum(ys == 0)), int(np.sum(ys == 1))], "runs_z": float(z) if np.isfinite(z) else None}
            ses_info[ses] = {"subjects": list(ids), "n_subjects": len(ids), "n_trials": int(np.sum(np.isin(g, subs_ckpt)))}
        if ds == "Ma2022" and len(ids) >= 3:
            a = subjects[str(ids[2])]["sessions"]["ses-01"]
            b = subjects[str(ids[1])]["sessions"]["ses-02"]
            src_p = os.path.join(build47._root(), *a["file"].split("/"))
            dst_p = os.path.join(build47._root(), *b["file"].split("/"))
            with np.load(src_p, allow_pickle=True) as z:
                arr = {kk: np.asarray(z[kk]) for kk in z.files}
            build47._save_npz(dst_p, **arr)
            b.update({"sha256": L.sha256_file(dst_p), "trials": a["trials"], "class_counts": a["class_counts"],
                      "runs_z": a["runs_z"]})
        man["datasets"][ds] = {"dataset": ds, "status": "included", "channels": list(ch), "n_grid_channels": len(ch),
                               "subjects": subjects, "subjects_included": list(ids), "n_subjects_included": len(ids),
                               "n_subjects_documented": len(V47["subjects"][ds]), "sessions": ses_info,
                               "order": {"O1": True, "O2_pass": True, "O2_median_z": 0.0, "runs_z": {}},
                               "note": "STAND-IN for the v4.7.2 smoke test", "smoke": True}
    build47.write_manifest(man)
    return man
