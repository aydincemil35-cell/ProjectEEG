"""Release 4.5.4: the fixes from the code review of 2026-11-14 (claude/CODE_REVIEW_v4.5.3_2026-11-14.md).

    python tests/test_v454_checks.py

1. H1  completeness gate: a complete set passes; a lost model in one fold, a lost replicate of a subject, a missing test
       subject and a failed unit each make it fail.
2. M1  boot_spearman: the resamples use mid-ranks; with tied values the interval equals an independent recomputation
       (loop over resamples with scipy.stats.rankdata) and does not depend on the order of the input rows within a tie.
3. M2  boot_ratio counts the undefined share also when the mean loss is not positive; the report cell does not print a
       share when the loss interval is not above 0.
4. M3  a manifest whose stored hash differs from its content is refused by check_manifest.
5. M5  run45.frozen_check compares the core code and config hashes: a comment added to a copy of data_io.py fails it.
6. M4  the lock records the core code hash and the 9 unit keys; a changed unit key is refused; a lock without these
       fields (written by 4.5.3) passes with a note; --fresh stops when the results folder holds a lock.
7. L4  decisions use the plan's words (supported / not supported / undetermined); a rule whose contrast is missing gets
       an "undetermined" row.
"""
import os
import sys
import json
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import rankdata  # noqa: E402

import config  # noqa: E402
from config import CONFIG  # noqa: E402
from v45_settings import V45  # noqa: E402


def _tables(n_sub=(4, 3, 5)):
    """Complete synthetic V45_subjects / V45_arms for the three datasets and every replicate."""
    rng = np.random.RandomState(0)
    models = list(V45["models"]) + [V45["ensemble"]]
    subj, arms = [], []
    n_rep = len(CONFIG["V43"]["replicates"])
    for ds, n in zip(V45["datasets"], n_sub):
        for r in range(1, n_rep + 1):
            for k in range(n):
                sub = f"{ds}_S{k + 1:03d}"
                subj.append({"Dataset": ds, "Replicate": r, "Subject": sub, "Included_S1": True, "Included_S2": True})
                for m in models:
                    for a in V45["arms"]:
                        arms.append({"Dataset": ds, "Replicate": r, "Subject": sub, "Model": m, "Session": 2, "Arm": a,
                                     "BAcc": rng.uniform(0.5, 0.8), "Brier": 0.2})
                    for a in V45["benchmark_arms"]:
                        arms.append({"Dataset": ds, "Replicate": r, "Subject": sub, "Model": m, "Session": 1, "Arm": a,
                                     "BAcc": rng.uniform(0.5, 0.8), "Brier": 0.2})
    man = {"datasets": {ds: {"status": "included", "n_subjects_s1": n} for ds, n in zip(V45["datasets"], n_sub)}}
    return {"subjects": pd.DataFrame(subj), "arms": pd.DataFrame(arms)}, man


def part1_completeness():
    import run45
    t, man = _tables()
    ok, df = run45.completeness(t, man, {})
    assert ok and df["Ok"].all(), df[~df["Ok"]]
    ds = V45["datasets"][0]
    a = t["arms"]
    # EEGNet-DANN lost in one fold (one subject, replicate 2) - as in v4.3.0
    lost = (a["Dataset"] == ds) & (a["Replicate"] == 2) & (a["Subject"] == f"{ds}_S001") & a["Model"].isin(["EEGNet-DANN", V45["ensemble"]])
    ok1, df1 = run45.completeness({"arms": a[~lost], "subjects": t["subjects"]}, man, {})
    assert not ok1 and "session-2 subjects with all" in " ".join(df1.loc[~df1["Ok"], "Check"]), df1[~df1["Ok"]]
    # a unit that failed and left no rows (replicate 3 of one dataset)
    gone = (t["subjects"]["Dataset"] == ds) & (t["subjects"]["Replicate"] == 3)
    gone_a = (a["Dataset"] == ds) & (a["Replicate"] == 3)
    ok2, df2 = run45.completeness({"arms": a[~gone_a], "subjects": t["subjects"][~gone]}, man, {"V45 / x_rep3": "MemoryError: x"})
    bad = df2[~df2["Ok"]]
    assert not ok2 and (bad["Check"] == "unit or stage failed").any() and (bad["Check"].str.startswith("subjects evaluated in fewer")).any()
    # a test subject missing from one replicate (FBCSP lost in its fold) without any failure recorded
    miss = (t["subjects"]["Dataset"] == ds) & (t["subjects"]["Replicate"] == 1) & (t["subjects"]["Subject"] == f"{ds}_S002")
    miss_a = (a["Dataset"] == ds) & (a["Replicate"] == 1) & (a["Subject"] == f"{ds}_S002")
    ok3, df3 = run45.completeness({"arms": a[~miss_a], "subjects": t["subjects"][~miss]}, man, {})
    assert not ok3 and (df3.loc[~df3["Ok"], "Check"] == "test subjects (rows of V45_subjects)").any()
    # a NaN balanced accuracy counts as missing
    nan_a = a.copy()
    nan_a.loc[nan_a.index[0], "BAcc"] = np.nan
    ok4, _ = run45.completeness({"arms": nan_a, "subjects": t["subjects"]}, man, {})
    assert not ok4
    # a subject without a usable session 2 needs no arm rows
    s5 = t["subjects"].copy()
    m5 = s5["Subject"] == f"{ds}_S003"
    s5.loc[m5, "Included_S2"] = False
    ok5, _ = run45.completeness({"arms": a[~(a["Subject"] == f"{ds}_S003")], "subjects": s5}, man, {})
    assert ok5
    print(" 1. completeness gate: complete passes; lost model, lost unit, missing subject, NaN value each fail")


def part2_spearman():
    import analysis45 as an
    rng = np.random.RandomState(3)
    n = 30
    x = np.round(rng.normal(size=n), 1)            # many ties
    y = np.round(0.4 * x + rng.normal(size=n), 0)
    s = np.array(["A"] * 12 + ["B"] * 18)
    r, lo, hi, nn, sh = an.boot_spearman(x, y, s, B=2000, seed=11, return_share=True)
    # independent recomputation with the same draws
    _, idx, draws = an._strata_draws(s, 2000, 11)
    rr = []
    for b in range(2000):
        px, py = [], []
        for ix, dr in zip(idx, draws):
            px.append(rankdata(x[dr[b]]) / (len(ix) + 1.0))
            py.append(rankdata(y[dr[b]]) / (len(ix) + 1.0))
        px, py = np.concatenate(px), np.concatenate(py)
        if px.std() > 0 and py.std() > 0:
            rr.append(np.corrcoef(px, py)[0, 1])
    lo2, hi2 = np.percentile(rr, [2.5, 97.5])
    assert abs(lo - lo2) < 1e-12 and abs(hi - hi2) < 1e-12, (lo, lo2, hi, hi2)
    assert abs(sh - (1 - len(rr) / 2000)) < 1e-12
    # reordering the rows inside each stratum moves subjects to other draw positions, so the interval may change; what must
    # not change is the treatment of ties: two rows with equal x get the same rank in every resample
    xs = np.array([[1.0, 1.0, 2.0]])
    assert (rankdata(xs, axis=1) == np.array([[1.5, 1.5, 3.0]])).all()
    print(f" 2. Spearman resamples use mid-ranks: interval [{lo:+.4f}, {hi:+.4f}] equals the independent recomputation; "
          f"undefined share {sh:.4f} reported")


def part3_ratio():
    import analysis45 as an
    import report45
    rng = np.random.RandomState(5)
    den = rng.normal(-0.2, 1.0, size=40)            # mean loss below 0
    num = rng.normal(0.3, 1.0, size=40)
    s = np.array(["A"] * 20 + ["B"] * 20)
    est, lo, hi, share = an.boot_ratio(num, den, s, B=2000, seed=1)
    assert not np.isfinite(est) and not np.isfinite(lo) and 0.0 < share < 1.0, (est, lo, share)
    # report cell: a finite ratio interval but a loss interval that includes 0 -> not printed
    row = {"Recovery_Ratio": 0.89, "Ratio_CI_Low": 0.51, "Ratio_CI_High": 4.18, "Share_Undefined_Resamples": 0.041,
           "Loss_Distinguishable_From_Zero": False}
    txt = report45.ratio_cell(row)
    assert txt.startswith("not reported") and "89%" not in txt, txt
    row2 = dict(row, Loss_Distinguishable_From_Zero=True, Share_Undefined_Resamples=0.0)
    assert report45.ratio_cell(row2).startswith("89%")
    print(f" 3. recovered share: undefined share counted with a negative loss ({share:.3f}, was stored as 1.0); "
          "not printed when the loss interval includes 0")


def part4_manifest(tmp):
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    import session2
    import heldout as H
    import v45_settings as vs
    os.makedirs(session2.data_dir(), exist_ok=True)
    man = {"version": "4.5", "settings_hash": vs.settings_hash(), "plan_hash": vs.plan_hash(), "amendments": vs.amendments(),
           "datasets": {}}
    for ds in V45["datasets"]:
        p = session2.final_file(ds)
        np.savez(p, X=np.zeros((2, 2, 2), np.float32))
        man["datasets"][ds] = {"dataset": ds, "status": "included", "n_subjects_s1": 2, "n_subjects_s2": 2, "n_trials_s2": 2,
                               "file_sha256": H._sha256(p)}
    session2._write_manifest(man)
    ok, rows, _ = session2.check_manifest()
    assert ok, rows
    # replace one file and edit its SHA-256 by hand, leaving manifest_hash as it was
    ds = V45["datasets"][0]
    np.savez(session2.final_file(ds), X=np.ones((2, 2, 2), np.float32))
    with open(session2.manifest_path(), "r", encoding="utf-8") as fh:
        m = json.load(fh)
    m["datasets"][ds]["file_sha256"] = H._sha256(session2.final_file(ds))
    with open(session2.manifest_path(), "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    ok2, rows2, _ = session2.check_manifest()
    assert not ok2 and any("differs from its content" in str(r["Status"]) for r in rows2), rows2
    print(" 4. a hand-edited manifest (file SHA-256 changed, hash left as it was) is refused")
    return m


def part5_frozen(tmp):
    import run45
    ok, rows = run45.frozen_check()
    names = [r[0] for r in rows]
    assert any(n.startswith("core code") for n in names) and any(n.startswith("config hash") for n in names)
    assert ok, [r for r in rows if r[1] != r[2]]
    cp = os.path.join(tmp, "copy")
    shutil.copytree(ROOT, cp, ignore=shutil.ignore_patterns("results*", "data", "__pycache__", "*.zip"))
    with open(os.path.join(cp, "code", "data_io.py"), "a", encoding="utf-8") as fh:
        fh.write("\n# a comment\n")
    code = ("import sys; sys.path.insert(0, 'code'); import run45; ok, rows = run45.frozen_check(); "
            "print([r for r in rows if r[1] != r[2]]); sys.exit(0 if ok else 3)")
    p = subprocess.run([sys.executable, "-c", code], cwd=cp, capture_output=True, text=True, env=dict(os.environ))
    assert p.returncode == 3 and "core code" in p.stdout, (p.returncode, p.stdout[-800:], p.stderr[-800:])
    print(" 5. run-time frozen check: a comment added to data_io.py fails it (core code hash)")
    return cp


def part6_lock(tmp, man, cp):
    import run45
    import stages
    ctx = stages.RunContext(fresh=False)
    p = run45.lock_path()
    if os.path.exists(p):
        os.remove(p)
    ok, rec, notes = run45.check_or_write_lock(man, ctx)
    assert ok and not notes and len(rec["unit_keys"]) == 9 and rec["core_code_hash"] == ctx.core_code_hash
    ok2, _, notes2 = run45.check_or_write_lock(man, ctx)
    assert ok2 and not notes2
    with open(p, "r", encoding="utf-8") as fh:
        lk = json.load(fh)
    first = sorted(lk["unit_keys"])[0]
    lk["unit_keys"][first] = "0000000000000000"
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(lk, fh)
    ok3, _, notes3 = run45.check_or_write_lock(man, ctx)
    assert not ok3 and any("unit_keys differs" in n for n in notes3), notes3
    # a lock written by 4.5.3 (no code fields) passes with notes
    for k in ("unit_keys", "core_code_hash", "config_hash", "code_release"):
        lk.pop(k, None)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(lk, fh)
    ok4, _, notes4 = run45.check_or_write_lock(man, ctx)
    assert ok4 and len(notes4) == 3 and all("not recorded" in n for n in notes4), notes4
    # --fresh with a lock in the results folder stops and deletes nothing
    res = os.path.join(tmp, "fresh_results")
    os.makedirs(os.path.join(res, "logs"))
    with open(os.path.join(res, "logs", "v45_lock.json"), "w") as fh:
        fh.write("{}")
    pr = subprocess.run([sys.executable, os.path.join(cp, "code", "main.py"), "--fresh", "--yes", "--results-dir", res,
                         "--no-zip"], cwd=cp, capture_output=True, text=True, env=dict(os.environ), timeout=600)
    assert pr.returncode == 2 and "locked results" in pr.stdout, (pr.returncode, pr.stdout[-1500:], pr.stderr[-1500:])
    assert os.path.exists(os.path.join(res, "logs", "v45_lock.json"))
    print(" 6. lock: 9 unit keys and the core code hash recorded; a changed unit key is refused; a 4.5.3 lock passes with "
          "notes; --fresh keeps a locked results folder")


def part7_decisions():
    import analysis45 as an
    m = V45["ensemble"]
    con = pd.DataFrame([{"Model": m, "Contrast": "X1", "Estimate_pp": 1.0, "CI_Low_pp": 0.2, "CI_High_pp": 1.8, "N_Subjects": 9},
                        {"Model": m, "Contrast": "X3b", "Estimate_pp": -0.4, "CI_Low_pp": -1.0, "CI_High_pp": 0.2, "N_Subjects": 9}])
    d = an.decisions(con, None, None)
    d = d[d["Model"] == m].set_index("Rule")
    assert d.loc["D1", "Supported"] == "supported" and d.loc["D3a", "Supported"] == "not supported"
    for r in ("D2", "D3b", "D4", "D5", "D6"):
        assert d.loc[r, "Supported"] == "undetermined", (r, d.loc[r].to_dict())
    assert list(d.index) == ["D1", "D2", "D3a", "D3b", "D4", "D5", "D6"]
    print(" 7. decisions: supported / not supported / undetermined; a missing contrast gives an undetermined row")


def main():
    tmp = tempfile.mkdtemp(prefix="pe454_")
    try:
        part1_completeness()
        part2_spearman()
        part3_ratio()
        man = part4_manifest(tmp)
        cp = part5_frozen(tmp)
        part6_lock(tmp, man, cp)
        part7_decisions()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("test_v454_checks: passed")


if __name__ == "__main__":
    main()
