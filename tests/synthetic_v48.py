"""Synthetic project folders for the v4.8 tests (TEST USE ONLY): earlier project folders as the user holds them, written with
the project's own file names and manifest hash functions, with known data problems planted in them.

build_folders(base) -> ({name: folder}, facts). Folders (60 trials, 21 grid channels, 400 samples per subject-session):
  ProjectEEG_v4.4  data/checkpoints: Dreyer2023 (10 subjects), Lee2019_MI, Pan2025, Batista2022, Alawieh2025, Yang2025
                   (6 each) and BNCI2014_001 (write_bnci: 4 x 48 trials); data/v44_manifest.json (Pan2025, Batista2022,
                   Alawieh2025)
  ProjectEEG_v4.5  data/checkpoints: a byte-identical copy of the Lee2019_MI checkpoint (inventory: 'ok (copy)', not
                   imported twice); data/session2/Lee2019_MI_session2.npz and data/v45_manifest.json
  ProjectEEG_v4.6  data/session2_v46/Pan2025_session2.npz and data/v46_manifest.json
  ProjectEEG_v4.7  data/v472/XEnvGraz/sub-00X_ses-0Y.npz (6 subjects, 2 sessions) and data/v472_manifest.json: sub-3's
                   ses-02 has the earlier acq_time, sub-6's ses-01 is not usable (both: first session ses-02)
Planted (session 1 unless named):
  Dreyer2023  sub-1 trial 3 at 6,000 uV (calibration block; listed, kept)       sub-4 trials 30/40 r = 0.9996 (R6 flag)
              sub-5 and sub-6 share 40 trials (R3, both excluded)                sub-7 one channel the mean of two (R5)
              sub-8 x 100 (median trial SD above 500 uV: R2)
  Lee2019_MI  sub-6 trial 45 = trial 30 (exact: R6; its session 2 is then not evaluated either, as Stieger2021 sub-33);
              session 2 sub-2 trial 45 at 6,000 uV (evaluation part; listed, kept)
  Batista2022 labels in blocks of 10 (median runs z about -6.5: apart by O2)
  Alawieh2025 sub-2 trial 50 = trial 25 (exact: R6), sub-3 trial 35 = trial 5 + noise (crosses the calibration block: R6)
  Yang2025    sub-1 x 0.02 and sub-2 x 5 (largest/smallest median trial SD above 50: not analysed)
  BNCI2014_001 48 trials per subject (rule 1: not analysed)

write_locked(base, folders) computes the 'locked' tables in a separate data folder with the earlier releases' own units:
V46_arms.csv (unit46.v46_unit, Pan2025, replicates 1-3, plus the same rows renamed Kumar2024), V472_arms.csv
(unit472.v472_unit, XEnvGraz, both sessions, replicates 1-3, plus a replicate 4 that must be ignored) and V45B_arms.csv
(Part B stand-in: the Pan2025 rows renamed Lee2019_MI and Stieger2021, an EEG-SimpleConv model; reported only).
patch_settings(facts, ...) points CONFIG V48 at these folders (datasets, expected lists, hashes) and re-freezes its hash.
"""
import os
import json
import shutil
import hashlib

import numpy as np
import pandas as pd

import config
from synthetic_data import make_subject_trials, CH_POOL

N_TR, N_T = 60, 400
CH = list(CH_POOL)
COLD = {"Dreyer2023": 10, "Batista2022": 6, "Alawieh2025": 6, "Yang2025": 6}
TWO = {"Lee2019_MI": ("v45", 6), "Pan2025": ("v46", 6)}
V47_SUBJECTS = [1, 2, 3, 4, 5, 6]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)


def _subject(rng, blocked=False):
    X, y = make_subject_trials(rng, N_TR, CH, N_T, effect=0.7, shift=0.15 * rng.normal())
    if blocked:
        i0, i1 = np.flatnonzero(y == 0), np.flatnonzero(y == 1)
        p = np.concatenate([np.concatenate([i0[k:k + 10], i1[k:k + 10]]) for k in range(0, len(i0), 10)])
        X, y = X[p], y[p]
    return X.astype(np.float64), y.astype(np.int64)


def _near(x, rng, e):
    """x plus noise of e x its SD (correlation about 1 / sqrt(1 + e^2))."""
    return x + e * np.std(x) * rng.standard_normal(x.shape)


def session1_arrays():
    """{dataset: {subject: (X float64, y)}} with the planted problems."""
    out = {}
    for i, (ds, n) in enumerate(list(COLD.items()) + [(d, n) for d, (_, n) in TWO.items()]):
        rng = np.random.default_rng(4810 + i)
        out[ds] = {s: _subject(rng, blocked=(ds == "Batista2022")) for s in range(1, n + 1)}
    d = out["Dreyer2023"]
    d[1][0][3, 0, 50] = 6000.0
    rng = np.random.default_rng(1)
    d[4][0][40] = _near(d[4][0][30], rng, 0.03)
    d[6][0][:40], d[6][1][:40] = d[5][0][:40].copy(), d[5][1][:40].copy()
    a, b, k = CH.index("CP4"), CH.index("C6"), CH.index("CP6")
    d[7][0][:, k, :] = 0.5 * (d[7][0][:, a, :] + d[7][0][:, b, :])
    d[8] = (d[8][0] * 100.0, d[8][1])
    a_ = out["Alawieh2025"]
    a_[2][0][50] = a_[2][0][25]
    a_[3][0][35] = _near(a_[3][0][5], rng, 0.05)
    lee = out["Lee2019_MI"]
    lee[6][0][45] = lee[6][0][30]
    yg = out["Yang2025"]
    yg[1] = (yg[1][0] * 0.02, yg[1][1])
    yg[2] = (yg[2][0] * 5.0, yg[2][1])
    return out


def session2_arrays():
    out = {}
    for i, (ds, (_, n)) in enumerate(TWO.items()):
        rng = np.random.default_rng(4820 + i)
        out[ds] = {s: _subject(rng) for s in range(1, n + 1)}
    out["Lee2019_MI"][2][0][45, 2, 100] = 6000.0
    return out


def _pack(ds, subs):
    from data_io import _format_subject_group_id
    X = np.concatenate([subs[s][0] for s in sorted(subs)]).astype(np.float32)
    y = np.concatenate([subs[s][1] for s in sorted(subs)]).astype(np.int64)
    g = np.array([_format_subject_group_id(ds, s) for s in sorted(subs) for _ in range(len(subs[s][1]))])
    return X, y, g


def write_checkpoint(folder, ds, subs, ch=CH):
    from data_io import write_dataset_checkpoint
    X, y, g = _pack(ds, subs)
    return write_dataset_checkpoint(ds, config.CONFIG["DATASETS"].get(ds, {}), ch, X, y, g,
                                    out_dir=os.path.join(folder, "data", "checkpoints"))


def write_bnci_to(folder, n_sub=4, n_tr=48):
    """As run_synthetic_v47.write_bnci, into folder/data/checkpoints."""
    from synthetic_data import BNCI_LIKE
    from confirmatory import VERIFY_DATASET
    rng = np.random.default_rng(1)
    subs = {}
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_tr, BNCI_LIKE, 400)
        p = rng.permutation(n_tr)
        subs[s] = (X[p], y[p])
    return write_checkpoint(folder, VERIFY_DATASET, subs, ch=BNCI_LIKE)


def v47_arrays():
    rng = np.random.default_rng(4830)
    out = {}
    for s in V47_SUBJECTS:
        for j, ses in enumerate(("ses-01", "ses-02")):
            X, y = _subject(rng)
            p = rng.permutation(N_TR)
            out[(s, ses)] = ((X[p] * (1.0 + 0.2 * j)).astype(np.float32), y[p])
    return out


def build_folders(base):
    import poolc
    import session2
    import build46
    import build472
    F = {n: os.path.join(base, n) for n in ("ProjectEEG_v4.4", "ProjectEEG_v4.5", "ProjectEEG_v4.6", "ProjectEEG_v4.7")}
    A, B, C, D = F["ProjectEEG_v4.4"], F["ProjectEEG_v4.5"], F["ProjectEEG_v4.6"], F["ProjectEEG_v4.7"]
    s1, s2 = session1_arrays(), session2_arrays()
    ck = {ds: write_checkpoint(A, ds, subs) for ds, subs in s1.items()}
    ck["BNCI2014_001"] = write_bnci_to(A)
    man44 = {"version": "4.4", "datasets": {ds: {"status": "included", "stratum": "primary", "reason": "",
                                                 "subjects_included": len(s1[ds]), "checkpoint_sha256": sha(ck[ds])}
                                            for ds in ("Pan2025", "Batista2022", "Alawieh2025")}}
    man44["manifest_hash"] = poolc.manifest_hash(man44)
    _write_json(os.path.join(A, "data", "v44_manifest.json"), man44)
    # v4.5: a copy of the Lee2019_MI checkpoint and its session 2
    os.makedirs(os.path.join(B, "data", "checkpoints"), exist_ok=True)
    shutil.copyfile(ck["Lee2019_MI"], os.path.join(B, "data", "checkpoints", os.path.basename(ck["Lee2019_MI"])))
    X, y, g = _pack("Lee2019_MI", s2["Lee2019_MI"])
    p45 = os.path.join(B, "data", "session2", "Lee2019_MI_session2.npz")
    os.makedirs(os.path.dirname(p45), exist_ok=True)
    np.savez(p45, X=X, y=y, groups=g, ch_names=np.array(CH))
    man45 = {"version": "4.5", "settings_hash": "synthetic", "plan_hash": "synthetic",
             "datasets": {"Lee2019_MI": {"status": "included", "file": "session2/Lee2019_MI_session2.npz",
                                         "file_sha256": sha(p45)}}}
    man45["manifest_hash"] = session2.manifest_hash(json.loads(json.dumps(man45)))
    _write_json(os.path.join(B, "data", "v45_manifest.json"), man45)
    # v4.6: session 2 of Pan2025
    X, y, g = _pack("Pan2025", s2["Pan2025"])
    p46 = os.path.join(C, "data", "session2_v46", "Pan2025_session2.npz")
    os.makedirs(os.path.dirname(p46), exist_ok=True)
    np.savez(p46, X=X, y=y, groups=g, ch_names=np.array(CH))
    man46 = {"version": "4.6.0", "settings_hash": "synthetic", "plan_hash": "synthetic", "session1_manifest_hash":
             man44["manifest_hash"], "test_set": ["Pan2025"],
             "datasets": {"Pan2025": {"status": "included", "file_sha256": sha(p46)}}}
    man46["manifest_hash"] = build46.manifest_hash(json.loads(json.dumps(man46)))
    _write_json(os.path.join(C, "data", "v46_manifest.json"), man46)
    # v4.7.2 files and manifest
    arr = v47_arrays()
    subjects, sessions = {}, {}
    for (s, ses), (X, y) in sorted(arr.items()):
        e = subjects.setdefault(str(s), {"status": "included", "sessions": {}})
        if s == 6 and ses == "ses-01":
            e["sessions"][ses] = {"status": "not usable", "reason": "R3 (synthetic)"}
            continue
        rel = f"v472/XEnvGraz/sub-{s:03d}_{ses}.npz"
        p = os.path.join(D, "data", *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        np.savez(p, X=X, y=y, ch_names=np.array(CH))
        early = (s == 3) == (ses == "ses-02")
        e["sessions"][ses] = {"status": "usable", "file": rel, "sha256": sha(p), "trials": N_TR,
                              "acq_time": f"2025-0{1 if early else 2}-01T10:00:00"}
        sessions.setdefault(ses, {"subjects": []})["subjects"].append(s)
    man472 = {"version": "4.7.2", "datasets": {"XEnvGraz": {"dataset": "XEnvGraz", "status": "included", "channels": CH,
                                                            "subjects": subjects, "sessions": sessions}}}
    man472["manifest_hash"] = build472.manifest_hash(json.loads(json.dumps(man472)))
    _write_json(os.path.join(D, "data", "v472_manifest.json"), man472)
    facts = {"manifests": {"v44": man44["manifest_hash"], "v45": man45["manifest_hash"], "v46": man46["manifest_hash"],
                           "v472": man472["manifest_hash"]}, "checkpoints": ck}
    return F, facts


# =============================================================================================
# 'Locked' tables, computed with the earlier releases' own units in a separate data folder
# =============================================================================================
def write_locked(base, F):
    import unit46
    import unit472
    gen = os.path.join(base, "_locked_gen")
    data = os.path.join(gen, "data")
    A, C, D = F["ProjectEEG_v4.4"], F["ProjectEEG_v4.6"], F["ProjectEEG_v4.7"]
    shutil.copytree(os.path.join(A, "data", "checkpoints"), os.path.join(data, "checkpoints"))
    shutil.copyfile(os.path.join(A, "data", "v44_manifest.json"), os.path.join(data, "v44_manifest.json"))
    shutil.copytree(os.path.join(C, "data", "session2_v46"), os.path.join(data, "session2_v46"))
    shutil.copyfile(os.path.join(C, "data", "v46_manifest.json"), os.path.join(data, "v46_manifest.json"))
    shutil.copytree(os.path.join(D, "data", "v472"), os.path.join(data, "v472"))
    shutil.copyfile(os.path.join(D, "data", "v472_manifest.json"), os.path.join(data, "v472_manifest.json"))
    old = {k: config.PATHS[k] for k in config.PATHS}
    config.set_paths(results_root=os.path.join(gen, "results"), data_root=data, cache_root=os.path.join(data, "cache"))
    config.ensure_dirs()
    try:
        v46 = pd.concat([unit46.v46_unit("Pan2025", r)["arms"] for r in range(3)], ignore_index=True)
        v472 = pd.concat([unit472.v472_unit("XEnvGraz", ses, r)["arms"] for ses in ("ses-01", "ses-02") for r in range(3)],
                         ignore_index=True)
    finally:
        config.PATHS.update(old)
    v46["Config_Hash"] = "synthetic"
    v472["Config_Hash"] = "synthetic"
    other = v46.assign(Dataset="Kumar2024", BAcc=v46["BAcc"] * 0.9)
    L46 = pd.concat([v46, other], ignore_index=True)
    r4 = v472[v472["Replicate"] == 3].assign(Replicate=4, BAcc=lambda d: 1.0 - d["BAcc"])
    L472 = pd.concat([v472, r4], ignore_index=True)
    pb = pd.concat([v46.assign(Dataset="Lee2019_MI"), v46.assign(Dataset="Stieger2021"),
                    v46[v46["Model"] == "FBCSP"].assign(Model="EEG-SimpleConv", Dataset="Lee2019_MI")], ignore_index=True)
    out = {}
    for name, df, folder, rel in (("V46_arms", L46, C, "results/tables/V46_arms.csv"),
                                  ("V472_arms", L472, D, "results_v472/tables/V472_arms.csv"),
                                  ("V45B_arms", pb, F["ProjectEEG_v4.5"], "results/tables/V45B_arms.csv")):
        p = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        df.to_csv(p, index=False)
        out[name] = {"file": rel, "sha256": sha(p), "rows": int(len(df))}
    return out, {"v46": v46, "v472": v472}


# =============================================================================================
# Settings of the test
# =============================================================================================
INVENTORY_CANDIDATES = {"Dreyer2023": "development v4.1-v4.3", "Yang2025": "development v4.1-v4.3",
                        "Lee2019_MI": "development v4.1-v4.3, v4.5", "BNCI2014_001": "development v4.1-v4.3, v4.5",
                        "Batista2022": "used in v4.4", "Pan2025": "used in v4.4", "Alawieh2025": "used in v4.4 (stress set)",
                        "XEnvGraz": "confirmatory v4.7"}

EXPECTED = {
    "not_analysed": ["BNCI2014_001", "Yang2025"],
    "apart_o2": ["Batista2022"],
    "excluded": [["Dreyer2023", "1", 5, "R3"], ["Dreyer2023", "1", 6, "R3"], ["Dreyer2023", "1", 7, "R5"],
                 ["Dreyer2023", "1", 8, "R2"], ["Lee2019_MI", "1", 6, "R6"], ["Alawieh2025", "1", 2, "R6"],
                 ["Alawieh2025", "1", 3, "R6"]],
    "r6_flags": [["Dreyer2023", "1", 4]],
    "spike_trials": [["Dreyer2023", "1", 1, 3], ["Lee2019_MI", "2", 2, 45]],
    "spike_in_calibration": [["Dreyer2023", "1", 1, 3]],
    "n": {"Dreyer2023|1": 6, "Lee2019_MI|1": 5, "Lee2019_MI|2": 5, "Pan2025|1": 6, "Pan2025|2": 6, "Batista2022|1": 6,
          "Alawieh2025|1": 4, "XEnvGraz|ses-01": 5, "XEnvGraz|ses-02": 6},
    "q1_later_sessions": [["XEnvGraz", 3, "ses-02"], ["XEnvGraz", 6, "ses-02"]],
    "v472_r3_inherited": [["XEnvGraz", 6, "ses-01"]],
    "q1_n": {"Dreyer2023": 6, "Lee2019_MI": 5, "Pan2025": 6, "XEnvGraz": 6},
}


def patch_settings(facts, inventory_sha, locked):
    """CONFIG V48 for the synthetic folders; FROZEN_V48_SETTINGS_HASH and FROZEN_PLAN_HASH follow."""
    import v48_settings as v8
    V = v8.V48
    V["groups"] = {"development": ["Dreyer2023", "Lee2019_MI"], "first tested in v4.4": ["Pan2025"],
                   "first tested in v4.7": ["XEnvGraz"]}
    V["apart"] = {"Batista2022": "O2 (median runs z below -3)", "Alawieh2025": "stress set of the v4.4 plan (by design)"}
    V["two_session"] = {"Lee2019_MI": "v45", "Pan2025": "v46"}
    V["cold"] = ["Dreyer2023", "Batista2022", "Alawieh2025"]
    V["v47"] = ["XEnvGraz"]
    V["q3_groups"] = {"development of the protocol": ["Lee2019_MI"], "v4.6 data": ["Pan2025"]}
    V["rules"]["min_subjects"] = 4
    V["expected"] = json.loads(json.dumps(EXPECTED))
    for k, h in facts["manifests"].items():
        V["manifests"][k]["hash"] = h
    V["inventory"]["files_table_sha256"] = inventory_sha
    for name, t in locked.items():
        V["locked_tables"][name]["sha256"] = t["sha256"]
    V["reproduction"]["v46_datasets"] = ["Pan2025"]
    refreeze()


def refreeze():
    import v48_settings as v8
    v8.FROZEN_V48_SETTINGS_HASH = v8.v48_settings_hash()
    v8.FROZEN_PLAN_HASH = v8.plan_hash()


def tree_hashes(folders):
    out = {}
    for f in folders:
        for d, _, files in os.walk(f):
            for n in files:
                p = os.path.join(d, n)
                out[p] = sha(p)
    return out
