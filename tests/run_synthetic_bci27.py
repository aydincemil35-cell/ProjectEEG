"""End-to-end test of the BCI 2027 leakage and unit-error study (releases 4.9.0-4.9.2) on synthetic project folders.

    python tests/run_synthetic_bci27.py [--keep]

A synthetic 'v4.8 folder' (the five session-1 checkpoints) and a synthetic 'v4.7 folder' (v47_manifest.json and the
XEnvHybridGraz files, 37..73 stored x1e6) with the subject ids of the plan (Dreyer2023 13, 14, 41; Forenzo2023 10;
Stieger2021 33; Liu2024 pairs 4/5, 11/15, 47/49; XEnvHybridGraz 60/61). CONFIG BCI27 is pointed at these files (SHA-256,
subject counts, 2 replicates x 3 folds to keep the test short) and re-frozen in the test. The full run uses stand-in
networks (tests/fake_dann, tests/fake_partb); the smoke run at the end uses the REAL networks when torch is installed.

Checks: the import fails closed without the v4.7 folder, then copies every file (SHA-256) and changes nothing in the
source folders; --bci27 stops when the plan is not seen as committed and pushed (no lock); --bci27-skip-git-check runs
and records it; every unit, the completeness gate and the report; a second run reloads every unit and gives the same
rows; C2 added afterwards computes only the C2 units; the lock refuses changed settings; --report-only; the U1 subject is
a training subject; with EA a common factor (U3) leaves FBCSP unchanged; R1-corrected XEnvHybridGraz ses-01 is in
microvolts; the smoke run. Release 4.9.1: pool_subjects (labels only) = the subjects of pool_data; the completeness gate
refuses missing real-error, seed-2 and replicate rows, a duplicated row and non-finite P1_SD / clamp shares; incomplete
results stop with exit 2 and no summary. Release 4.9.2: --report-only takes the C2 setting from the run record and
keeps the recorded git state; the real-errors collapse table; the real-errors shift of the units rows only beside the
natural EA setting; stale summary tables are deleted when the completeness gate fails.
"""
import os
import sys
import json
import shutil
import hashlib
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fake_mne47  # noqa: E402
fake_mne47.install()
import config  # noqa: E402
from synthetic_data import make_subject_trials, CH_POOL  # noqa: E402

N_TR = 40
POOL_IDS = {"Dreyer2023": [1, 2, 3, 4, 5, 6, 13, 14, 41], "Lee2019_MI": [1, 2, 3, 4, 5],
            "Stieger2021": [1, 2, 3, 4, 5, 33], "Forenzo2023": [1, 2, 3, 4, 5, 10],
            "Liu2024": [1, 2, 3, 4, 5, 6, 7, 8, 11, 15, 47, 49]}
XENV_IDS = [58, 59, 60, 61, 62, 74, 75, 76]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def tree(folder):
    out = {}
    for d, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, folder)] = sha(p)
    return out


def build(base):
    from data_io import write_dataset_checkpoint, _format_subject_group_id
    import build47
    rng = np.random.default_rng(2027)
    v48 = os.path.join(base, "ProjectEEG_v4.8")
    v47 = os.path.join(base, "ProjectEEG_v4.7")
    ck = {}
    for ds, ids in POOL_IDS.items():
        Xs, ys, gs = [], [], []
        for s in ids:
            X, y = make_subject_trials(rng, N_TR, CH_POOL, 320)
            if ds == "Dreyer2023" and s == 14:         # 13/14 share their first 10 trials (partial copy)
                X[:10], y[:10] = Xs[ids.index(13)][:10], ys[ids.index(13)][:10]
            Xs.append(X)
            ys.append(y)
            gs += [_format_subject_group_id(ds, s)] * N_TR
        p = write_dataset_checkpoint(ds, config.CONFIG["DATASETS"].get(ds, {}), list(CH_POOL), np.concatenate(Xs),
                                     np.concatenate(ys).astype(np.int64), np.array(gs),
                                     out_dir=os.path.join(v48, "data", "checkpoints"))
        ck[ds] = {"file": "data/checkpoints/" + os.path.basename(p), "sha256": sha(p)}
    subjects = {}
    for s in XENV_IDS:
        sess = {}
        for ses in ("ses-01", "ses-02"):
            X, y = make_subject_trials(rng, N_TR, CH_POOL, 320)
            if s <= 73:
                X = (X.astype(np.float64) * 1e6).astype(np.float32)     # stored x1e6 (R1 corrects it)
            rel = f"v47/XEnvHybridGraz/sub-{s:03d}_{ses}.npz"
            p = os.path.join(v47, "data", *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            np.savez(p, X=X, y=y.astype(np.int64), ch_names=np.array(CH_POOL))
            sess[ses] = {"status": "usable", "file": rel, "sha256": sha(p)}
        subjects[str(s)] = {"sessions": sess}
    man = {"version": "4.7.1", "settings_hash": "synthetic", "plan_hash": "synthetic", "test_set": ["XEnvHybridGraz"],
           "equivalence": None, "listings": {}, "datasets": {"XEnvHybridGraz": {"status": "included",
                                                                                "subjects": subjects}}}
    man["manifest_hash"] = build47.manifest_hash(man)
    with open(os.path.join(v47, "data", "v47_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man, fh, indent=1)
    return v48, v47, ck, man["manifest_hash"]


def patch(ck, man_hash):
    import bci27_settings as bs
    B = bs.BCI27
    B["checkpoints"] = ck
    B["v47"]["manifest_hash"] = man_hash
    B["v47"]["sessions"] = {"ses-01": len(XENV_IDS), "ses-02": len(XENV_IDS)}
    B["n"] = {"Dreyer2023": 6, "Lee2019_MI": 5, "Stieger2021": 5, "Forenzo2023": 5}
    B["real"]["n"] = {"XEnvHybridGraz ses-01": 8, "Dreyer2023": 8, "Liu2024": 12, "XEnvHybridGraz ses-02": 8}
    B["n_folds"], B["replicates"] = 3, 2
    refreeze()


def refreeze():
    import bci27_settings as bs
    bs.FROZEN_BCI27_SETTINGS_HASH = bs.settings_hash()


def read(res, name):
    return pd.read_csv(os.path.join(res, "tables", f"{name}.csv"))


def main():
    keep = "--keep" in sys.argv
    tmp = tempfile.mkdtemp(prefix="bci27_e2e_")
    print(f" folder: {tmp}")
    v48, v47, ck, man_hash = build(tmp)
    import models
    import partb_models
    real_classes = (models.TorchClassifierWrapper, partb_models.SimpleConvWrapper, partb_models.TSMNetWrapper)
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    import main as entry
    import run_bci27 as rb
    import bci27_settings as bs
    patch(ck, man_hash)
    data, res = os.path.join(tmp, "run", "data"), os.path.join(tmp, "run", "results_bci2027")
    base = ["--data-dir", data, "--results-dir", res, "--workers", "1", "--no-zip"]
    before = {f: tree(f) for f in (v48, v47)}
    # import: fail closed without the v4.7 folder; then complete; again: already in place; sources unchanged
    assert entry.main(base + ["--bci27-import", v48]) == 2
    assert not os.path.exists(os.path.join(data, "bci27", "bci27_import.json"))
    assert entry.main(base + ["--bci27-import", v48, "--bci27-import", v47]) == 0
    rec = json.load(open(os.path.join(data, "bci27", "bci27_import.json"), encoding="utf-8"))
    assert len(rec["files"]) == 5 + 1 + 2 * len(XENV_IDS), len(rec["files"])
    assert entry.main(base + ["--bci27-import", v48, "--bci27-import", v47]) == 0
    assert {f: tree(f) for f in (v48, v47)} == before, "the import changed a source folder"
    print(" import: fail closed, complete, read only")
    # git gate: this tree is not a pushed git repository
    assert entry.main(base + ["--bci27", "--bci27-skip-c2"]) == 2
    assert not os.path.exists(os.path.join(res, "logs", "bci27_lock.json"))
    print(" git gate: stops before the lock")
    rc = entry.main(base + ["--bci27", "--bci27-skip-c2", "--bci27-skip-git-check"])
    assert rc == 0, rc
    rows1 = read(res, "BCI27_rows")
    comp = read(res, "BCI27_completeness")
    assert comp["Ok"].astype(str).eq("True").all(), comp
    g = json.load(open(os.path.join(res, "logs", "bci27_git.json"), encoding="utf-8"))
    assert g.get("skipped") is True
    rep = open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8").read()
    assert "NOT verified" in rep and "## B. Fallback rule" in rep and "## F. Real errors" in rep, rep[:2000]
    assert "C2" not in set(rows1["Condition"])
    n_units = len(pd.read_csv(os.path.join(res, "logs", "unit_timings.csv")))
    print(f" run: exit 0, {len(rows1)} rows, {n_units} units, completeness passed")
    # release 4.9.2: --report-only WITHOUT --bci27-skip-c2 after a run without C2 takes the C2 setting from the run
    # record (L1) and keeps the recorded git state in the report (M1); the real-errors collapse table (L2); the
    # real-errors shift of the units rows only beside the natural EA setting (M2)
    import bci27
    rec = json.load(open(os.path.join(res, "logs", "bci27_run.json"), encoding="utf-8"))
    assert rec["skip_c2"] is True, rec
    assert entry.main(base + ["--bci27", "--report-only"]) == 0
    rep = open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8").read()
    assert "NOT verified" in rep and f"HEAD {g.get('head')}" in rep, [ln for ln in rep.splitlines() if "git" in ln]
    assert "not run (--bci27-skip-c2) (as recorded by the last run" in rep
    rcol = read(res, "BCI27_real_collapse")
    unit_set = bs.BCI27["real"]["unit_set"]["name"]
    t = rcol[(rcol["Set"] == unit_set) & (rcol["Model"] == bci27.M_TSM)]
    assert set(t["Subjects"]) == {"all", "x1e6", "microvolt"} and np.isfinite(t["G1b_A_minus_B_pp"]).all() and \
        np.isfinite(t["G2_A_minus_B_pp"]).all(), t
    assert set(rcol["Axis"]) == {"RL", "RU"} and "Real errors (share of test-subject rows" in rep
    real = read(res, "BCI27_realistic")
    u = real[real["Kind"] == "units"]
    nat = {bci27.M_FBCSP: "on", bci27.M_TS: "on", bci27.M_EEG: "on", bci27.M_TSM: "off"}
    assert all(np.isfinite(r["Real_CV_Shift_pp"]) == (r["EA"] == nat[r["Model"]]) and r["Real_EA"] == nat[r["Model"]]
               for r in u.to_dict("records")), u
    print(" report-only after a run without C2: C2 setting and git state as recorded; real-errors collapse; "
          "real shift only beside the natural EA setting")
    # structure
    U = rows1[rows1["Axis"] == "U"]
    import bci27
    for (ds, r, f), d in U[U["Condition"] == "U1"].groupby(["Set", "Replicate", "Fold"]):
        cs = set(d["Corrupted_Subject"].astype(int))
        assert len(cs) == 1 and not cs & set(d["Subject"].astype(int)), (ds, r, f, cs)
    a = U[(U["Model"] == "FBCSP") & (U["EA"] == "on")].pivot_table(index=["Set", "Replicate", "Subject"],
                                                                    columns="Condition", values="BAcc")
    same = float(np.mean(np.isclose(a["U3"], a["C0"], atol=1e-9)))
    assert same >= 0.9, same
    L = rows1[rows1["Axis"] == "L"]
    assert set(L["Condition"]) == {"C0", "C1", "C3"} and L[L["Condition"] == "C3"]["BAcc_Copied"].notna().all()
    assert set(L[L["Seed"] > 1]["Model"]) == set(bci27.NETWORKS)
    RL = rows1[rows1["Axis"] == "RL"]
    assert set(RL["Subject"].astype(int)) == {60, 61, 13, 14, 4, 5, 11, 15, 47, 49}, set(RL["Subject"])
    RU = rows1[rows1["Axis"] == "RU"]
    assert set(RU[RU["Set"] == "XEnvHybridGraz ses-02"]["Group"]) == {"x1e6", "microvolt"}
    X1, _, _, _ = bci27.load_v47_set("ses-01", corrected=True)
    assert 0.1 < float(np.median(np.std(X1, axis=2))) < 1000.0
    print(f" structure: U1 subject in training; FBCSP U3 = C0 with EA in {same:.0%}; axis L, real errors as planned")
    # resume: every unit reloaded, same rows
    assert entry.main(base + ["--bci27", "--bci27-skip-c2", "--bci27-skip-git-check"]) == 0
    ul = pd.read_csv(os.path.join(res, "logs", "unit_timings.csv"))
    assert (ul.tail(n_units)["Status"] == "reloaded").all()
    rows2 = read(res, "BCI27_rows")
    a, b = rows1.drop(columns=["Config_Hash"]), rows2.drop(columns=["Config_Hash"])
    assert a.shape == b.shape and list(a.columns) == list(b.columns)
    for c in a.columns:     # floats compared to 1e-12 (the last digit of a CSV round trip may differ)
        if a[c].dtype.kind == "f":
            assert np.allclose(a[c], b[c], rtol=1e-12, atol=0, equal_nan=True), c
        else:
            assert a[c].equals(b[c]), c
    print(" resume: every unit reloaded, identical rows")
    # C2 afterwards: only the C2 units are computed
    assert entry.main(base + ["--bci27", "--bci27-skip-git-check"]) == 0
    ul = pd.read_csv(os.path.join(res, "logs", "unit_timings.csv"))
    new = ul.tail(n_units + sum(bs.BCI27["n"].values()))
    comp_units = set(new[new["Status"] == "computed"]["Unit"])
    assert comp_units and all(u.startswith("C2_") for u in comp_units), comp_units
    rows3 = read(res, "BCI27_rows")
    assert "C2" in set(rows3["Condition"])
    print(f" C2: {len(comp_units)} units computed, the rest reloaded")
    # release 4.9.1: pool_subjects reads only the labels and gives the subjects of pool_data
    import run_bci27 as rb
    subs = rb.pool_subjects()
    assert subs == {ds: bci27.subjects_of(bci27.pool_data(ds)["groups"]) for ds in bs.BCI27["pool"]}, subs
    # release 4.9.1: the completeness gate sees every axis, duplicates and non-finite P1_SD / clamp shares
    targets = rb.real_targets()
    ul_all = rb.units(subs, with_c2=True, targets=targets)
    ok, _ = rb.completeness({"rows": rows3}, {}, ul_all, subs, targets=targets)
    assert ok
    i_tsm = rows3.index[(rows3["Model"] == bci27.M_TSM) & (rows3["Axis"] == "U")][0]
    broken = {
        "real errors (i) missing": rows3[rows3["Axis"] != "RL"],
        "one RL target missing": rows3[~((rows3["Axis"] == "RL") & (rows3["Subject"].astype(int) == 60))],
        "real errors (ii) removed state, replicate 2 missing": rows3[~((rows3["Axis"] == "RU") &
                                                                      (rows3["Condition"] == "removed") &
                                                                      (rows3["Replicate"].astype(float) == 2))],
        "axis L seed 2 row missing": rows3.drop(rows3.index[(rows3["Axis"] == "L") & (rows3["Seed"] == 2)][:1]),
        "duplicated axis L row": pd.concat([rows3, rows3[rows3["Axis"] == "L"].head(1)], ignore_index=True),
        "NaN P1_SD": rows3.assign(P1_SD=rows3["P1_SD"].where(rows3.index != rows3.index[-1], np.nan)),
        "NaN TSMNet clamp share": rows3.assign(Clamp_Share=rows3["Clamp_Share"].where(rows3.index != i_tsm, np.nan)),
    }
    for label, d in broken.items():
        ok, c = rb.completeness({"rows": d}, {}, ul_all, subs, targets=targets)
        assert not ok, label
    print(f" completeness gate: complete rows pass; {len(broken)} broken variants are refused")
    # report only
    assert entry.main(base + ["--bci27", "--report-only"]) == 0
    # release 4.9.1: incomplete results stop without a summary or a fallback decision (exit 2)
    p_rows = os.path.join(res, "tables", "BCI27_rows.csv")
    keep_rows = open(p_rows, "rb").read()
    rows3[rows3["Axis"] != "RL"].to_csv(p_rows, index=False)
    p_summ, p_fb = (os.path.join(res, "tables", f"{n}.csv") for n in ("BCI27_summary", "BCI27_fallback"))
    assert os.path.exists(p_summ) and os.path.exists(p_fb)
    assert entry.main(base + ["--bci27", "--report-only"]) == 2
    rep = open(os.path.join(res, "reports", "BCI27_REPORT.md"), encoding="utf-8").read()
    assert "incomplete (plan section 10)" in rep and "## B. Fallback rule" not in rep, rep[:2000]
    # release 4.9.2 (L1): no stale summary table stays beside the incomplete report
    assert not os.path.exists(p_summ) and not os.path.exists(p_fb) and "summary tables of an earlier complete" in rep
    with open(p_rows, "wb") as fh:
        fh.write(keep_rows)
    assert entry.main(base + ["--bci27", "--report-only"]) == 0
    assert os.path.exists(p_summ) and os.path.exists(p_fb)
    print(" incomplete results: STOP, no summary (exit 2), stale summary tables deleted; complete again: rewritten")
    # lock refuses changed settings
    bs.BCI27["c3_fraction"] = 0.3
    refreeze()
    assert entry.main(base + ["--bci27", "--bci27-skip-git-check"]) == 2
    bs.BCI27["c3_fraction"] = 0.25
    refreeze()
    print(" report-only; the lock refuses changed settings")
    # smoke run with the real networks (when torch is installed)
    try:
        import torch  # noqa: F401
        models.TorchClassifierWrapper = real_classes[0]
        partb_models.SimpleConvWrapper, partb_models.TSMNetWrapper = real_classes[1], real_classes[2]
        kind = "real networks"
    except Exception:
        kind = "stand-in networks (torch not installed)"
    res_s = os.path.join(tmp, "run", "results_smoke_bci27")
    rc = entry.main(["--data-dir", data, "--results-dir", res_s, "--workers", "1", "--no-zip", "--bci27", "--smoke"])
    assert rc == 0, rc
    rs = read(res_s, "BCI27_rows")
    assert set(rs["Model"]) == set(bci27.ALL_MODELS) and rs["BAcc"].notna().all()
    print(f" smoke ({kind}): exit 0, {len(rs)} rows")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nALL PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
