"""End-to-end test of the v4.5 cross-session study on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v45.py [--smoke] [--workers N] [--keep]

--smoke   main.py --smoke: the three session-1 checkpoints are synthetic, session 2 is the smoke stand-in (8 subjects, 2 folds,
          1 epoch, 2 replicates)
default   three synthetic datasets (Lee2019_MI, BNCI2014_001, Stieger2021) with a synthetic session 1 and a session 2 with
          a gain drift, a session-2 manifest written like the build writes it, 3 replicates.
EEGNet-DANN is replaced by tests/fake_dann.FakeDANN. Stage V cannot match v4.1 on synthetic data: --continue-on-difference.

Checks: the run finishes and a second run reloads every unit; the arms table has the expected rows for every evaluated subject;
the contrasts, their intervals' centre, the decisions and the selection are recomputed from the arms table with independent
code; the lock refuses a changed manifest; a changed session-2 file is refused (SHA-256); report, figures and zip exist.
"""
import os
import sys
import json
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# name: (subjects, trials per session, samples, effect, channels)
SPECS = {"Lee2019_MI": (10, 80, 400, 0.6, None), "BNCI2014_001": (9, 72, 400, 0.5, "bnci"), "Stieger2021": (10, 90, 400, 0.5, None)}


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def write_all(data_dir, with_session2=True):
    import heldout
    import session2
    from data_io import write_dataset_checkpoint, _format_subject_group_id
    from synthetic_data import make_subject_trials, CH_POOL, BNCI_LIKE
    os.makedirs(os.path.join(data_dir, "checkpoints"), exist_ok=True)
    man = {"version": "4.5", "settings_hash": None, "plan_hash": None, "datasets": {}}
    for i, (name, (n_sub, n_tr, n_t, eff, chs)) in enumerate(SPECS.items()):
        chs = BNCI_LIKE if chs == "bnci" else CH_POOL
        rng = np.random.default_rng(900 + i)
        X1, y1, g1, X2, y2, g2 = [], [], [], [], [], []
        for s in range(1, n_sub + 1):
            X, y = make_subject_trials(rng, 2 * n_tr, chs, n_t, effect=eff, shift=0.15 * rng.normal())
            a, b = slice(0, n_tr), slice(n_tr, 2 * n_tr)
            X1.append(X[a] * np.linspace(1.0, 1.3, n_tr)[:, None, None].astype(np.float32))
            y1.append(y[a])
            X2.append((X[b] * np.linspace(1.3, 1.9, n_tr)[:, None, None]).astype(np.float32))   # session 2: the gain drifted on
            y2.append(y[b])
            g1.extend([_format_subject_group_id(name, s)] * n_tr)
            g2.extend([_format_subject_group_id(name, s)] * n_tr)
        write_dataset_checkpoint(name, heldout.ds_cfg_for(name), chs, np.concatenate(X1), np.concatenate(y1).astype(np.int64), np.array(g1))
        if with_session2:
            os.makedirs(session2.data_dir(), exist_ok=True)
            p = session2.final_file(name)
            np.savez(p, X=np.concatenate(X2), y=np.concatenate(y2).astype(np.int64), groups=np.array(g2), ch_names=np.array(chs))
            man["datasets"][name] = {"dataset": name, "status": "included", "n_subjects_s2": n_sub, "n_trials_s2": n_sub * n_tr,
                                     "file": os.path.basename(p), "file_sha256": heldout._sha256(p)}
    return man


def write_manifest(man):
    import session2
    from v45_settings import settings_hash, plan_hash, amendments
    man["settings_hash"], man["plan_hash"] = settings_hash(), plan_hash()
    man["amendments"] = amendments()                    # release 4.5.3: written by the build, checked by the analysis
    return session2._write_manifest(man)


def read(res_dir, name):
    return pd.read_csv(os.path.join(res_dir, "tables", f"{name}.csv"))


def check_outputs(res_dir, smoke):
    import analysis45 as an
    from v45_settings import V45
    arms, subj = read(res_dir, "V45_arms"), read(res_dir, "V45_subjects")
    con, dec, sel = read(res_dir, "V45_contrasts"), read(res_dir, "V45_decisions"), read(res_dir, "V45_selection")
    out = {}
    assert len(arms) > 0 and len(con) > 0
    # rows: every included subject/replicate has all arms for the four systems
    for (ds, rep, sub), d in arms[arms["Session"] == 2].groupby(["Dataset", "Replicate", "Subject"]):
        assert set(d["Model"]) == set(an.MODELS), (ds, rep, sub, set(d["Model"]))
        for m, dm in d.groupby("Model"):
            assert sorted(dm["Arm"]) == sorted(V45["arms"]), (ds, rep, sub, m)
    s1 = arms[arms["Session"] == 1]
    assert set(s1["Arm"]) == set(V45["benchmark_arms"])
    inc = subj[subj["Included_S2"] == True]  # noqa: E712
    assert len(arms[(arms["Session"] == 2) & (arms["Model"] == an.MODELS[0])]) == len(inc) * len(V45["arms"]), "arm rows != included subjects x arms"
    out["rows"] = len(arms)
    # independent recomputation of the contrasts (plain pandas, no use of analysis45 functions)
    piv = arms.pivot_table(index=["Dataset", "Replicate", "Subject", "Model"], columns=["Session", "Arm"], values="BAcc")
    piv.columns = [f"S{s}_{a}" for s, a in piv.columns]
    sub_mean = piv.groupby(["Dataset", "Subject", "Model"]).mean()
    for model in V45["primary_models"]:
        sm = sub_mean.xs(model, level="Model")
        for code, a, b in (("X1", "S2_ZS_CTTEA", "S2_ZS_Static"), ("X2b", "S2_Carry_CTTEA", "S2_ZS_Static"), ("X3b", "S2_Carry_CTTEA", "S2_FT_New"),
                           ("X5L", "S1_ZS_Static", "S2_ZS_Static")):
            v = 100 * (sm[a] - sm[b]).dropna()
            r = con[(con["Model"] == model) & (con["Contrast"] == code)].iloc[0]
            assert int(r["N_Subjects"]) == len(v) and abs(r["Estimate_pp"] - v.mean()) < 1e-9, (model, code, r["Estimate_pp"], v.mean())
            assert r["CI_Low_pp"] <= v.mean() <= r["CI_High_pp"]
            eq = np.mean([v.xs(ds, level="Dataset").mean() for ds in v.index.get_level_values("Dataset").unique()])
            assert abs(r["DatasetWeighted_pp"] - eq) < 1e-9
        x6 = 100 * ((sm["S2_FT_New"] - sm["S2_ZS_Static"]) - (sm["S1_FT_New"] - sm["S1_ZS_Static"])).dropna()
        r = con[(con["Model"] == model) & (con["Contrast"] == "X6")].iloc[0]
        assert abs(r["Estimate_pp"] - x6.mean()) < 1e-9
        # decisions follow the stated bars
        d = dec[dec["Model"] == model].set_index("Rule")
        r1 = con[(con["Model"] == model) & (con["Contrast"] == "X1")].iloc[0]
        assert (d.loc["D1", "Supported"] == "supported") == bool(r1["CI_Low_pp"] > 0)
        r3 = con[(con["Model"] == model) & (con["Contrast"] == "X3b")].iloc[0]
        assert (d.loc["D3a", "Supported"] == "supported") == bool(r3["CI_Low_pp"] >= -0.5)
        # selection: one selected arm, the best, fewest new labels among the arms within the margin
        s = sel[sel["Model"] == model]
        assert s["Selected"].sum() == 1 and s["Is_Best"].sum() == 1
        # release 4.5.4: the best arm recomputed on the subjects with every arm (as the selection rule), ties by complexity;
        # until 4.5.3 this line ended in "or True" and could not fail
        full = sm.dropna(subset=[f"S2_{a}" for a in V45["arms"]])
        means = {a: float(full[f"S2_{a}"].mean()) for a in V45["arms"]}
        cx = {a: i for i, a in enumerate(["ZS_Static", "Carry", "ZS_CTTEA", "Carry_CTTEA", "FT_New", "Carry_FT_New"])}
        assert s.loc[s["Is_Best"], "Arm"].iloc[0] == max(means, key=lambda a: (means[a], -cx[a]))
        ok = s[s["Not_Worse_Than_Margin"]]
        assert s.loc[s["Selected"], "New_Labels"].iloc[0] == ok["New_Labels"].min()
    out["recomputed"] = True
    # the carry arms must differ from the population arms (the carry-over code really ran)
    p = piv.dropna()
    assert (p["S2_Carry"] - p["S2_ZS_Static"]).abs().max() > 0
    assert os.path.exists(os.path.join(res_dir, "reports", "V45_REPORT.md"))
    txt = open(os.path.join(res_dir, "reports", "V45_REPORT.md"), encoding="utf-8").read()
    assert "Consistency checks passed" in txt and "$" not in txt and "\\(" not in txt
    for f in ("V45_arms.png", "V45_contrasts.png", "V45_subjects.png"):
        assert os.path.exists(os.path.join(res_dir, "figures", f)), f
    out["report"] = True
    return out


def main():
    keep = "--keep" in sys.argv
    smoke = "--smoke" in sys.argv
    workers = _arg("--workers", "2")
    tmp = tempfile.mkdtemp(prefix="projecteeg_v45_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    fake_dann.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    import v45_settings
    if v45_settings.FROZEN_PLAN_HASH == "pending":      # before the plan is frozen (development of v4.5 only)
        v45_settings.FROZEN_PLAN_HASH = v45_settings.plan_hash()
    import session2
    man = write_all(data_dir, with_session2=not smoke)
    if not smoke:
        write_manifest(man)
    import main as entry
    argv = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", str(workers), "--continue-on-difference"]
    argv += ["--smoke"] if smoke else []
    rc = entry.main(argv)
    print(f" first run exit code {rc}")
    rc2 = entry.main(argv)
    print(f" resume run exit code {rc2}")
    assert rc == 0 and rc2 == 0, (rc, rc2)
    checks = {}
    if not smoke:
        ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
        checks["second_run_reloaded_all"] = bool((ul.tail(9)["Status"] == "reloaded").all()) if len(ul) >= 9 else False
        assert checks["second_run_reloaded_all"], ul.tail(12)
        checks.update(check_outputs(res_dir, smoke))
        # a changed manifest after the lock: refused
        mp = session2.manifest_path()
        locked_copy = os.path.join(tmp, "locked_manifest.json")
        shutil.copy2(mp, locked_copy)
        m = json.load(open(mp))
        m["note"] = "x"
        m["datasets"]["Lee2019_MI"]["n_subjects_s2"] = 99
        session2._write_manifest(m)
        rc3 = entry.main(argv)
        assert rc3 == 2, rc3
        checks["lock_refuses_changed_manifest"] = True
        shutil.copy2(locked_copy, mp)
        # a changed session-2 file: refused (SHA-256)
        p = session2.final_file("Stieger2021")
        with open(p, "ab") as fh:
            fh.write(b"x")
        rc4 = entry.main(argv)
        assert rc4 == 2, rc4
        checks["sha_refuses_changed_file"] = True
    else:
        assert os.path.exists(os.path.join(res_dir, "reports", "V45_REPORT.md"))
    print(" checks:", checks)
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc, rc2, checks


if __name__ == "__main__":
    main()
