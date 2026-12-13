"""v4.8 read-only data inventory (code/inventory48.py, release 4.8.0): synthetic project folders, no real EEG, no MNE/torch.

    python tests/test_v48_inventory.py

Three fake project folders (a v4.4-like, a v4.5-like and a v4.7-like one) with session-1 checkpoints named as data_io
names them, v4.4/v4.5/v4.6/v4.7.2 manifests with their stored hashes and session-2 / v4.7.2 files. Planted in them:
  - Weibo2014 sub-3 stored in volts (the loader leaves it, so its median SD is about 1e-5 uV), sub-5 with one trial repeated
  - Kumar2024 class-sorted labels (O2 fails, the first 20 trials one class), sub-2 one trial above 5,000 uV, sub-4 one flat
    channel, sub-5 an exact copy of sub-1; session 2 sub-2 a near copy of session 1 sub-3
  - Lee2019_MI checkpoint in two folders (byte-identical), sub-1 average-referenced (rank 20 of 21); session 2 stored in volts
  - XEnvGraz (v4.7.2 files, other channel order, 4 s) ses-01 sub-2 a near copy of Weibo2014 sub-4 (across datasets)
Checks:
  1. complete run (exit 0): every planted finding is reported, nothing else; no other near-copy pair; the folders are
     byte-identical before and after (read only); no torch or MNE imported; the report and all tables exist
  2. near-copy scan against a brute-force count on random data
  3. STOPs (exit 2, nothing measured): a copy that differs between folders; a session-2 file that differs from its
     manifest; a hand-edited manifest; a session-1 checkpoint that is not the one of the v4.4 manifest
  4. an expected dataset not found: exit 1, the rest measured
  5. main.py --v48-inventory end to end (subprocess): exit 1 with the real candidate list (most datasets absent here),
     results only in results_v48 of the given results folder, the zip written
"""
import os
import sys
import json
import copy
import shutil
import hashlib
import tempfile
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config  # noqa: E402
import data_io  # noqa: E402
import inventory48 as inv  # noqa: E402
import v48_settings as v8  # noqa: E402
from config import SENSORIMOTOR_21_CHANNELS  # noqa: E402

RNG = np.random.default_rng(4800)
CH = list(SENSORIMOTOR_21_CHANNELS)
T = 560
CANDS = {"Weibo2014": "development v4.1-v4.3", "Kumar2024": "used in v4.4", "Lee2019_MI": "development v4.1-v4.3, v4.5",
         "XEnvGraz": "confirmatory v4.7"}


def _eeg(n, ch=21, t=T, scale=10.0):
    return (RNG.standard_normal((n, ch, t)) * scale).astype(np.float32)


def _labels(n, sorted_=False):
    y = np.array([0, 1] * (n // 2), dtype=np.int64)
    return np.sort(y) if sorted_ else RNG.permutation(y)


def _sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _ckpt(folder, name, X, y, subs, ch=CH):
    d = os.path.join(folder, "data", "checkpoints")
    os.makedirs(d, exist_ok=True)
    h = data_io.compute_dataset_checkpoint_hash(name, config.CONFIG["DATASETS"].get(name, {}), ch)
    p = os.path.join(d, f"checkpoint_v3_4_{name}_sensorimotor_21_{h}.npz")
    groups = np.array([f"{name}_S{int(s):03d}" for s in subs])
    np.savez(p, X=X, y=y, groups=groups, ch_names=np.array(ch))
    return p


def _session2(folder, sub, name, X, y, subs):
    d = os.path.join(folder, "data", sub)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"{name}_session2.npz")
    np.savez(p, X=X, y=y, groups=np.array([f"{name}_S{int(s):03d}" for s in subs]), ch_names=np.array(CH))
    return p


def _write(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)


def build_folders(base):
    """Returns ([folder A, B, C], facts)."""
    A, Bf, C = (os.path.join(base, n) for n in ("ProjectEEG_v4.4", "ProjectEEG_v4.5", "ProjectEEG_v4.7"))
    facts = {}
    # Weibo2014: 6 subjects x 40 trials
    Xs, ys, gs = [], [], []
    for s in range(1, 7):
        X = _eeg(40)
        if s == 3:
            X = (X * 1e-6).astype(np.float32)
        if s == 5:
            X[7] = X[3]
        Xs.append(X)
        ys.append(_labels(40))
        gs += [s] * 40
    facts["weibo_sub4"] = (Xs[3].copy(), ys[3].copy())
    _ckpt(A, "Weibo2014", np.concatenate(Xs), np.concatenate(ys), gs)
    # Kumar2024: 5 subjects x 40 trials, class-sorted
    Xs, ys, gs = [], [], []
    for s in range(1, 6):
        X = _eeg(40)
        y = _labels(40, sorted_=True)
        if s == 2:
            X[11, 4, 100] = 8000.0
        if s == 4:
            X[:, 5, :] = 0.0
        if s == 5:
            X, y = Xs[0].copy(), ys[0].copy()
        Xs.append(X)
        ys.append(y)
        gs += [s] * 40
    kumar_s1_sub3 = (Xs[2].copy(), ys[2].copy())
    pk = _ckpt(A, "Kumar2024", np.concatenate(Xs), np.concatenate(ys), gs)
    man44 = {"datasets": {"Kumar2024": {"status": "included", "stratum": "primary", "reason": "", "subjects_included": 5,
                                        "checkpoint_sha256": _sha(pk)}}}
    import poolc
    man44["manifest_hash"] = poolc.manifest_hash(man44)
    _write(os.path.join(A, "data", "v44_manifest.json"), man44)
    # Kumar2024 session 2 (v4.6): 3 subjects; sub-2 = near copy of session 1 sub-3
    X2 = [_eeg(40), (kumar_s1_sub3[0] + 0.01 * _eeg(40)).astype(np.float32), _eeg(40)]
    y2 = [_labels(40), kumar_s1_sub3[1].copy(), _labels(40)]
    p2 = _session2(A, "session2_v46", "Kumar2024", np.concatenate(X2), np.concatenate(y2), [1] * 40 + [2] * 40 + [3] * 40)
    man46 = {"version": "4.6.0", "settings_hash": "x", "plan_hash": "y", "session1_manifest_hash": "z", "test_set": ["Kumar2024"],
             "datasets": {"Kumar2024": {"status": "included", "file_sha256": _sha(p2)},
                          "Ma2022": {"status": "excluded", "reason": "NEMAR 404"}}}
    import build46
    man46["manifest_hash"] = build46.manifest_hash(man46)
    _write(os.path.join(A, "data", "v46_manifest.json"), man46)
    # Lee2019_MI: 4 subjects x 40 trials, sub-1 average-referenced; same checkpoint in A and B
    Xs, ys, gs = [], [], []
    for s in range(1, 5):
        X = _eeg(40)
        if s == 1:
            X = (X - X.mean(axis=1, keepdims=True)).astype(np.float32)
        Xs.append(X)
        ys.append(_labels(40))
        gs += [s] * 40
    pl = _ckpt(Bf, "Lee2019_MI", np.concatenate(Xs), np.concatenate(ys), gs)
    os.makedirs(os.path.join(A, "data", "checkpoints"), exist_ok=True)
    shutil.copy2(pl, os.path.join(A, "data", "checkpoints", os.path.basename(pl)))
    # Lee2019_MI session 2 (v4.5), stored in volts
    p3 = _session2(Bf, "session2", "Lee2019_MI", (_eeg(80) * 1e-6).astype(np.float32), np.concatenate([_labels(40), _labels(40)]),
                   [1] * 40 + [2] * 40)
    man45 = {"version": "4.5", "settings_hash": "s", "plan_hash": "p",
             "datasets": {"Lee2019_MI": {"status": "included", "file": "session2/Lee2019_MI_session2.npz", "file_sha256": _sha(p3)}}}
    import session2
    man45["manifest_hash"] = session2.manifest_hash(json.loads(json.dumps(man45)))
    _write(os.path.join(Bf, "data", "v45_manifest.json"), man45)
    # XEnvGraz (v4.7.2): channels reversed, 640 samples; ses-01 sub-2 = near copy of Weibo2014 sub-4
    chx = list(reversed(CH))
    man72 = {"version": "4.7.2", "datasets": {"XEnvGraz": {"status": "included", "subjects": {}}}}
    for ses, subs in (("ses-01", [1, 2, 3]), ("ses-02", [1, 2])):
        for s in subs:
            if ses == "ses-01" and s == 2:
                Xw, yw = facts["weibo_sub4"]
                X = _eeg(40, t=640)
                X[:, :, :T] = Xw[:, ::-1, :] + 0.01 * _eeg(40)
                y = yw.copy()
            else:
                X, y = _eeg(40, t=640), _labels(40)
            rel = f"v472/XEnvGraz/sub-{s:03d}_{ses}.npz"
            p = os.path.join(C, "data", *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            np.savez(p, X=X.astype(np.float32), y=y, ch_names=np.array(chx))
            e = man72["datasets"]["XEnvGraz"]["subjects"].setdefault(str(s), {"sessions": {}})
            e["sessions"][ses] = {"status": "usable", "file": rel, "sha256": _sha(p)}
    man72["datasets"]["XEnvGraz"]["subjects"]["4"] = {"sessions": {"ses-01": {"status": "not usable",
                                                                               "reason": "R3 duplicate"}}}
    import build472
    man72["manifest_hash"] = build472.manifest_hash(json.loads(json.dumps(man72)))
    _write(os.path.join(C, "data", "v472_manifest.json"), man72)
    return [A, Bf, C], facts


def _tree_hashes(folders):
    out = {}
    for f in folders:
        for d, _, files in os.walk(f):
            for n in files:
                p = os.path.join(d, n)
                out[p] = _sha(p)
    return out


def _run(folders, results, candidates=CANDS):
    config.set_paths(results_root=results, data_root=os.path.join(results, "_data"), cache_root=os.path.join(results, "_cache"))
    old = copy.deepcopy(v8.V48I)
    v8.V48I["candidates"] = dict(candidates)
    v8.V48I["sources"]["v47_datasets"] = ["XEnvGraz"]
    v8.V48I["cross"]["block"] = 64
    v8.V48I["near"]["block"] = 64
    try:
        return inv.run_inventory(folders)
    finally:
        v8.V48I.clear()
        v8.V48I.update(old)


def _t(results, name):
    return pd.read_csv(os.path.join(results, "tables", name))


def test_complete_run():
    base = tempfile.mkdtemp(prefix="pe_v48_inv_")
    folders, _ = build_folders(base)
    before = _tree_hashes(folders)
    res = os.path.join(base, "results_v48")
    code = _run(folders, res)
    assert code == 0, code
    assert _tree_hashes(folders) == before, "a source folder changed"
    assert "torch" not in sys.modules and "mne" not in sys.modules
    files = _t(res, "V48I_files.csv")
    lee = files[(files.dataset == "Lee2019_MI") & (files.session == "s1")]
    assert len(lee) == 2 and sorted(lee.status.str.startswith("ok"))
    assert lee.status.str.contains("copy").sum() == 1
    sub = _t(res, "V48I_subject_sessions.csv")
    assert len(sub) == 6 + 5 + 3 + 4 + 2 + 3 + 2, len(sub)
    w = sub[sub.dataset == "Weibo2014"].set_index("subject")
    assert w.loc[3, "median_sd_uV"] < 0.1 and 5 < w.loc[1, "median_sd_uV"] < 15
    assert (w.loader_factor == 1.0).all()
    k = sub[(sub.dataset == "Kumar2024") & (sub.session == "s1")].set_index("subject")
    assert k.loc[2, "n_above_spike_uV"] == 1 and k.loc[[1, 3, 4, 5], "n_above_spike_uV"].sum() == 0
    assert k.loc[4, "n_flat"] == 1 and k.loc[4, "flat_channels"] == CH[5] and k.loc[[1, 2, 3, 5], "n_flat"].sum() == 0
    assert (~k.first20_both_classes).all() and (k.runs_z < -5).all()
    lee1 = sub[(sub.dataset == "Lee2019_MI") & (sub.session == "s1")].set_index("subject")
    assert lee1.loc[1, "cov_rank"] == 20 and (lee1.loc[[2, 3, 4], "cov_rank"] == 21).all()
    lee2 = sub[(sub.dataset == "Lee2019_MI") & (sub.session == "s2")]
    assert (lee2.loader_factor == 1e6).all() and (lee2.median_sd_uV > 5).all() and (lee2.median_sd_stored < 1e-4).all()
    ds = _t(res, "V48I_datasets.csv").set_index(["dataset", "session"])
    assert ds.loc[("Weibo2014", "s1"), "n_sd_outside_r2"] == 1 and not ds.loc[("Weibo2014", "s1"), "r2_ratio_ok"]
    assert not ds.loc[("Kumar2024", "s1"), "o2_pass"] and ds.loc[("Weibo2014", "s1"), "o2_pass"]
    assert ds.loc[("Kumar2024", "s1"), "n_with_flat_channel"] == 1
    assert ds.loc[("Lee2019_MI", "s1"), "n_rank_below_channels"] == 1
    assert ds.loc[("XEnvGraz", "ses-01"), "group"] == "confirmatory v4.7" and ds.loc[("XEnvGraz", "ses-01"), "samples_min"] == 640
    big = _t(res, "V48I_large_trials.csv")
    hit = big[(big.dataset == "Kumar2024") & (big.subject == 2) & big.above_spike_uV]
    assert len(hit) == 1 and int(hit.trial.iloc[0]) == 11
    ex = _t(res, "V48I_exact_copies.csv")
    assert len(ex) == 1 and "Kumar2024 s1 sub-001" in ex.members.iloc[0] and "Kumar2024 s1 sub-005" in ex.members.iloc[0]
    assert bool(ex.labels_identical.iloc[0])
    near = _t(res, "V48I_near_copies.csv")
    got = {(r.scope, r.a, r.b, r.band) for r in near.itertuples()}
    want = {("within dataset", "Kumar2024 s1 sub-001", "Kumar2024 s1 sub-005", "duplicate"),
            ("within dataset", "Kumar2024 s1 sub-003", "Kumar2024 s2 sub-002", "duplicate"),
            ("across datasets", "Weibo2014 s1 sub-004", "XEnvGraz ses-01 sub-002", "duplicate")}
    assert got == want, got
    for r in near.itertuples():
        assert r.m == 40 and r.label_pairs_agree == r.label_pairs, r
    rep = _t(res, "V48I_repeated_trials.csv")
    assert len(rep) == 1 and rep.dataset.iloc[0] == "Weibo2014" and int(rep.subject.iloc[0]) == 5
    st = _t(res, "V48I_v472_manifest.csv")
    assert (st.status == "not usable").sum() == 1
    report = open(os.path.join(res, "reports", "V48I_REPORT.md"), encoding="utf-8").read()
    assert "exit code 0" in report and "no accuracy was computed" in report and "Kumar2024 s1 sub-003 / Kumar2024 s2 sub-002" in report
    shutil.rmtree(base, ignore_errors=True)
    print("  complete run: ok")


def test_scan_brute_force():
    import build472 as B
    n_own, per = 6, 30
    X = RNG.standard_normal((n_own * per, 4, 50)).astype(np.float32)
    owner = np.repeat(np.arange(n_own), per)
    X[35] = X[2] * 3.0          # owner 1 trial 5 = owner 0 trial 2 (scaled: r = 1)
    X[100] = X[2] + 0.001       # owner 3 trial 10 = owner 0 trial 2 (offset: r = 1)
    X[61] = X[70]               # inside owner 2
    labels = RNG.integers(0, 2, len(X))
    M = B.unit_trials(X, [0, 1, 2, 3], 50)
    hits, best, agree, inside = inv.scan(M, owner, labels, 0.99, 7)
    S = M @ M.T
    want = {}
    for i in range(len(X)):
        for j in range(len(X)):
            if owner[i] != owner[j] and S[i, j] > 0.99:
                want.setdefault((int(owner[i]), int(owner[j])), set()).add(i)
    assert hits == want, (hits, want)
    assert inside == {2: 1}
    group = np.array([0, 0, 1, 1, 1, 1])
    hits_g, _, _, _ = inv.scan(M, owner, labels, 0.99, 7, group=group)
    assert set(hits_g) == {(0, 3), (3, 0), (1, 3), (3, 1)}, hits_g  # (0, 1) is inside group 0
    print("  near-copy scan = brute force: ok")


def _expect_stop(mutate, tag):
    base = tempfile.mkdtemp(prefix=f"pe_v48_stop_{tag}_")
    folders, _ = build_folders(base)
    mutate(folders)
    res = os.path.join(base, "results_v48")
    code = _run(folders, res)
    assert code == 2, (tag, code)
    assert not os.path.exists(os.path.join(res, "tables", "V48I_subject_sessions.csv")), tag
    assert "STOP" in open(os.path.join(res, "reports", "V48I_REPORT.md"), encoding="utf-8").read()
    shutil.rmtree(base, ignore_errors=True)


def test_stops():
    def copy_differs(folders):
        d = os.path.join(folders[1], "data", "checkpoints")
        p = os.path.join(d, [f for f in os.listdir(d) if "Lee2019_MI" in f][0])
        with np.load(p, allow_pickle=True) as z:
            arr = {k: z[k] for k in z.files}
        arr["X"] = arr["X"].copy()
        arr["X"][0, 0, 0] += 1.0
        np.savez(p, **arr)

    def s2_differs(folders):
        p = os.path.join(folders[0], "data", "session2_v46", "Kumar2024_session2.npz")
        with open(p, "ab") as fh:
            fh.write(b"\0")

    def manifest_edited(folders):
        p = os.path.join(folders[2], "data", "v472_manifest.json")
        man = json.load(open(p, encoding="utf-8"))
        man["datasets"]["XEnvGraz"]["subjects"]["4"]["sessions"]["ses-01"]["status"] = "usable2"
        _write(p, man)

    def not_v44_checkpoint(folders):
        d = os.path.join(folders[0], "data", "checkpoints")
        p = os.path.join(d, [f for f in os.listdir(d) if "Kumar2024" in f][0])
        with np.load(p, allow_pickle=True) as z:
            arr = {k: z[k] for k in z.files}
        arr["y"] = arr["y"].copy()
        arr["y"][0] = 1 - arr["y"][0]
        np.savez(p, **arr)

    for tag, f in (("copy", copy_differs), ("s2", s2_differs), ("manifest", manifest_edited), ("v44", not_v44_checkpoint)):
        _expect_stop(f, tag)
    print("  STOPs (copy differs, session-2 file differs, hand-edited manifest, not the v4.4 checkpoint): ok")


def test_missing():
    base = tempfile.mkdtemp(prefix="pe_v48_missing_")
    folders, _ = build_folders(base)
    res = os.path.join(base, "results_v48")
    code = _run(folders, res, candidates={**CANDS, "Dreyer2023": "development v4.1-v4.3"})
    assert code == 1, code
    assert len(_t(res, "V48I_subject_sessions.csv")) == 25
    assert "Dreyer2023 (session-1 checkpoint)" in open(os.path.join(res, "reports", "V48I_REPORT.md"), encoding="utf-8").read()
    shutil.rmtree(base, ignore_errors=True)
    print("  expected dataset not found: exit 1, the rest measured: ok")


def test_main_end_to_end():
    import zipfile
    base = tempfile.mkdtemp(prefix="pe_v48_main_")
    folders, _ = build_folders(base)
    proj = os.path.join(base, "ProjectEEG_v4.8")
    shutil.copytree(os.path.join(ROOT, "code"), os.path.join(proj, "code"), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(proj, "docs"))
    cmd = [sys.executable, os.path.join(proj, "code", "main.py")]
    for f in folders:
        cmd += ["--v48-inventory", f]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=proj)
    assert r.returncode == 1, (r.returncode, r.stdout[-3000:], r.stderr[-3000:])
    assert os.path.exists(os.path.join(proj, "results_v48", "reports", "V48I_REPORT.md"))
    assert not os.path.exists(os.path.join(proj, "results"))
    zp = os.path.join(proj, v8.V48I["folders"]["zip"])
    with zipfile.ZipFile(zp) as zf:
        names = zf.namelist()
    assert all(n.startswith("results_v48/") for n in names) and "results_v48/tables/V48I_subject_sessions.csv" in names
    shutil.rmtree(base, ignore_errors=True)
    print("  main.py --v48-inventory end to end: ok")


if __name__ == "__main__":
    print(f"v4.8 inventory tests (settings {v8.settings_hash()}):")
    test_scan_brute_force()
    test_complete_run()
    test_stops()
    test_missing()
    test_main_end_to_end()
    print("All v4.8 inventory tests passed.")
