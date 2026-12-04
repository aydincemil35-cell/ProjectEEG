"""Synthetic locked-4.7.1-like data for the v4.7.2 tests (TEST USE ONLY): subject-session npz files and a v4.7 manifest written
as build47 writes them, with the errors the amendment corrects.

write_v47(options) -> the v4.7 manifest. Datasets (60 trials, 21 channels, 320 samples per subject-session):
  XEnvGraz        subjects 1-10, ses-01/02, stored 1e6 too large (R1 multiplies by 1e-6)
  XEnvHybridGraz  subjects 37-44 stored 1e6 too large, 74-75 in microvolts (mixed, as in ds007221); class blocks of 10, so
                  the dataset fails O2 (evaluated, not in the test set)
  Ma2022          subjects 1-10, ses-01/03, microvolts
options (set of names):
  dup      XEnvHybridGraz sub-040 ses-01 is an exact copy of sub-041 ses-01                (R3: both not usable)
  near     Ma2022 sub-004 ses-03 = sub-003 ses-01 + noise of 1e-3 SD, labels flipped     (R3: both not usable)
  spike    Ma2022 sub-002 ses-01 trial 7 holds 6,000 microvolts                           (listed, kept; S2)
  partial  Ma2022 sub-006 ses-03 trials 0-9 = sub-005 ses-01 trials 0-9                   (R3: STOP)
  dead     Ma2022 sub-007 ses-01 channel 3 is flat                                        (R4: STOP)
  big      Ma2022 sub-008 ses-03 x 1e3 (median trial SD above 500 microvolts)             (R2: STOP)
"""
import numpy as np

SPECS = {"XEnvGraz": (list(range(1, 11)), ["ses-01", "ses-02"], 0.6, "random"),
         "XEnvHybridGraz": (list(range(37, 45)) + [74, 75], ["ses-01", "ses-02"], 0.5, "blocked"),
         "Ma2022": (list(range(1, 11)), ["ses-01", "ses-03"], 0.5, "random")}
N_TR, N_T = 60, 320
DEFAULT = ("dup", "near", "spike")


def _scale(ds, s):
    return 1e6 if ds == "XEnvGraz" or (ds == "XEnvHybridGraz" and s < 74) else 1.0


def make_arrays(options=DEFAULT):
    """{(ds, sub, ses): (X float32 as stored, y)} with the options applied."""
    from synthetic_data import make_subject_trials, CH_POOL
    out = {}
    for i, (ds, (subs, sessions, eff, order)) in enumerate(SPECS.items()):
        rng = np.random.default_rng(4720 + i)
        for s in subs:
            shift = 0.15 * rng.normal()
            for j, ses in enumerate(sessions):
                X, y = make_subject_trials(rng, N_TR, CH_POOL, N_T, effect=eff, shift=shift)
                if order == "blocked":
                    i0, i1 = np.flatnonzero(y == 0), np.flatnonzero(y == 1)
                    p = np.concatenate([np.concatenate([i0[k:k + 10], i1[k:k + 10]]) for k in range(0, len(i0), 10)])
                else:
                    p = rng.permutation(N_TR)
                out[(ds, s, ses)] = [(X[p] * np.float32(1.0 + 0.2 * j)).astype(np.float64), y[p].astype(np.int64)]
    o = set(options or ())
    if "dup" in o:
        X, y = out[("XEnvHybridGraz", 41, "ses-01")]
        out[("XEnvHybridGraz", 40, "ses-01")] = [X.copy(), y.copy()]
    if "near" in o:
        X, y = out[("Ma2022", 3, "ses-01")]
        rng = np.random.default_rng(7)
        out[("Ma2022", 4, "ses-03")] = [X + 1e-3 * np.std(X) * rng.standard_normal(X.shape), 1 - y]
    if "spike" in o:
        out[("Ma2022", 2, "ses-01")][0][7, 0, 50] = 6000.0
    if "partial" in o:
        out[("Ma2022", 6, "ses-03")][0][:10] = out[("Ma2022", 5, "ses-01")][0][:10]
    if "dead" in o:
        out[("Ma2022", 7, "ses-01")][0][:, 3, :] = 0.0
    if "big" in o:
        out[("Ma2022", 8, "ses-03")][0] *= 1e3
    for k, v in out.items():
        v[0] = (v[0] * _scale(k[0], k[1])).astype(np.float32)
    return out


def write_v47(options=DEFAULT):
    """Writes the npz files and data/v47_manifest.json (equivalence 'passed', every dataset included) through build47's
    own helpers; returns the manifest."""
    import build47
    from synthetic_data import CH_POOL
    arrays = make_arrays(options)
    man = build47.init_manifest()
    man["equivalence"] = {"status": "passed", "max_abs_diff_sd": 0.0, "note": "synthetic test"}
    for ds, (subs, sessions, _, _) in SPECS.items():
        subjects, ses_info, zs = {}, {}, {}
        for s in subs:
            subjects[str(s)] = {"status": "included", "reason": "", "sessions": {}}
            for j, ses in enumerate(sessions):
                X, y = arrays[(ds, s, ses)]
                path = build47.subject_file(ds, s, ses)
                build47._save_npz(path, X=X, y=y, run=np.ones(N_TR, np.int16), onset=np.arange(N_TR) * 8.0,
                                  ch_names=np.array(CH_POOL))
                z = float(build47.runs_z(y))
                zs[f"{s}_{ses}"] = z
                subjects[str(s)]["sessions"][ses] = {"status": "usable", "file": build47._rel(path),
                                                     "sha256": build47.L.sha256_file(path), "trials": N_TR,
                                                     "class_counts": [int(np.sum(y == 0)), int(np.sum(y == 1))], "runs_z": z,
                                                     "acq_time": f"2025-0{1 + j}-01T10:00:00"}
                ses_info.setdefault(ses, {"subjects": [], "n_subjects": 0, "n_trials": 0})
                ses_info[ses]["subjects"].append(s)
                ses_info[ses]["n_subjects"] += 1
                ses_info[ses]["n_trials"] += N_TR
        med = float(np.median(list(zs.values())))
        man["datasets"][ds] = {"dataset": ds, "status": "included", "reason": "meets all rules", "channels": list(CH_POOL),
                               "n_grid_channels": 21, "subjects": subjects, "subjects_included": list(subs),
                               "n_subjects_included": len(subs), "n_subjects_documented": len(subs), "sessions": ses_info,
                               "order": {"O1": True, "O2_median_z": med, "O2_pass": med >= -3.0, "runs_z": zs}}
    return build47.write_manifest(man)


def use_source(man):
    """The v4.7.2 settings take this manifest as 'the locked 4.7.1 manifest'; the frozen settings hash follows."""
    import v472_settings as v72
    v72.V472["source"]["manifest_hash"] = man["manifest_hash"]
    v72.FROZEN_V472_SETTINGS_HASH = v72.settings_hash()


def stub_raw_check():
    """The raw check needs raw BrainVision files (tests/test_v472_build.py checks it on fake OpenNeuro files); the
    synthetic data have none, so it is replaced by a passed record that names the three targets."""
    import build472

    def fake(src, recs):
        items = []
        for ds, sub, ses, f in build472.V472["raw_check"]["subject_sessions"]:
            k = (ds, int(sub), ses)
            if k in recs:
                items.append({"dataset": ds, "subject": int(sub), "session": ses, "expected_factor": f, "factor": recs[k]["r1_factor"],
                              "status": "passed", "max_abs_diff_sd": 0.0, "target_x_sha256": recs[k]["x_sha256"], "files": []})
        return {"status": "passed", "reason": "", "base_url": build472.V472["raw_check"]["unsigned_base"], "items": items,
                "note": "synthetic test stub"}
    build472.raw_check = fake
