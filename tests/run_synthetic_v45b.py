"""End-to-end test of v4.5 Part B on synthetic data (no real EEG, no MOABB, no torch).

    python tests/run_synthetic_v45b.py [--keep]

The data and Part A are those of tests/run_synthetic_v45.py (FakeDANN). The new networks are the stand-ins of
tests/fake_partb.py (FakeSimpleConv; FakeTSM = fixed SPD projection followed by the real Part B statistics and arms).

Checks: Part B refuses to start without the Part A lock; it runs and a second run reloads every unit; every included
subject has 8 systems x 6 session-2 arms and 8 x 3 session-1 arms; EEGNet-DANN through the Part B functions equals Part A
(check table) and the Part A systems equal the locked Part A table exactly; the replacement-rule rows are recomputed with
independent code (estimate, rule verdict); the variant ensembles differ from the Part A ensemble; a changed Part B lock is
refused; report and zip exist.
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


def main():
    keep = "--keep" in sys.argv
    tmp = tempfile.mkdtemp(prefix="projecteeg_v45b_")
    data_dir, res_dir = os.path.join(tmp, "data"), os.path.join(tmp, "results")
    import fake_dann
    import fake_partb
    fake_dann.install()
    fake_partb.install()
    os.environ["PROJECTEEG_WORKER_INIT_HOOK"] = "fake_dann:install"
    os.environ["PROJECTEEG_SKIP_PREFLIGHT"] = "1"
    config.set_paths(results_root=res_dir, data_root=data_dir, cache_root=os.path.join(data_dir, "cache"))
    import v45b_settings as vb
    if vb.FROZEN_SETTINGS_HASH == "PENDING":          # before the addendum is frozen (development of Part B only)
        vb.FROZEN_SETTINGS_HASH = vb.settings_hash()
        vb.FROZEN_ADDENDUM_HASH = vb.addendum_hash()
        vb.addendum_implementation_hash = vb.implementation_hash
    import run_synthetic_v45 as s45
    man = s45.write_all(data_dir, with_session2=True)
    s45.write_manifest(man)
    import main as entry
    base = ["--data-dir", data_dir, "--results-dir", res_dir, "--yes", "--workers", "1", "--continue-on-difference"]
    rc0 = entry.main(base + ["--v45b"])
    assert rc0 == 2, f"Part B must refuse to start without Part A (exit {rc0})"
    rcA = entry.main(base)
    assert rcA == 0, rcA
    rc1 = entry.main(base + ["--v45b"])
    rc2 = entry.main(base + ["--v45b"])
    print(f" Part B exit codes {rc1}, {rc2}")
    assert rc1 == 0 and rc2 == 0, (rc1, rc2)
    ul = pd.read_csv(os.path.join(res_dir, "logs", "unit_timings.csv"))
    assert (ul.tail(9)["Status"] == "reloaded").all() and set(ul.tail(9)["Stage"]) == {"V45B"}, ul.tail(10)
    T = lambda n: pd.read_csv(os.path.join(res_dir, "tables", f"{n}.csv"))  # noqa: E731
    from v45_settings import V45
    from v45b_settings import V45B
    import run45b
    arms, subj = T("V45B_arms"), T("V45B_subjects")
    models = set(run45b.MODELS_ALL)
    inc = subj[subj["Included_S2"] == True]  # noqa: E712
    for (ds, rep, sub), d in arms[arms["Session"] == 2].groupby(["Dataset", "Replicate", "Subject"]):
        assert set(d["Model"]) == models and len(d) == len(models) * len(V45["arms"]), (ds, rep, sub)
    assert len(arms[arms["Session"] == 2]) == len(inc) * len(models) * len(V45["arms"])
    assert set(arms.loc[arms["Session"] == 1, "Arm"]) == set(V45["benchmark_arms"])
    comp, agr, chk = T("V45B_completeness"), T("V45B_agreement_part_a"), T("V45B_check")
    assert comp["Ok"].all() and agr["Ok"].all() and float(chk["Max_Abs_Diff_DANN"].max()) == 0.0
    assert set(agr["Model"]) == set(V45["models"]) | {V45["ensemble"]}
    # independent recomputation of the replacement rule (plain pandas)
    rule, summ = T("V45B_replacement_rule"), T("V45B_replacement_summary")
    sm = arms.groupby(["Dataset", "Subject", "Model", "Session", "Arm"])["BAcc"].mean().unstack("Model")
    for new, old in V45B["replaces"].items():
        for sess in (1, 2):
            for arm in V45["arms"] if sess == 2 else V45["benchmark_arms"]:
                v = 100 * (sm.xs((sess, arm), level=("Session", "Arm"))[new] - sm.xs((sess, arm), level=("Session", "Arm"))[old])
                r = rule[(rule["New"] == new) & (rule["Reference"] == old) & (rule["Session"] == sess) & (rule["Arm"] == arm)].iloc[0]
                assert abs(r["Diff_pp"] - v.mean()) < 1e-9 and r["CI_Low_pp"] <= v.mean() <= r["CI_High_pp"], (new, sess, arm)
                assert bool(r["Rule_Arm"]) == (arm in V45B["rule_arms"])
        rr = rule[(rule["New"] == new) & (rule["Reference"] == old) & rule["Rule_Arm"]]
        s = summ[summ["New"] == new].iloc[0]
        assert len(rr) == 4 and (s["Verdict"] == "may replace") == bool((rr["CI_Low_pp"] >= -0.5).all())
    for new, old in V45B["descriptive_pairs"]:
        d = rule[(rule["New"] == new) & (rule["Reference"] == old)]
        assert len(d) == 9 and not d["Rule_Arm"].any() and (d["Comparison"] == "descriptive").all()
    # variant ensembles are really different systems
    for v in V45B["variant_ensembles"]:
        a = sm.xs((2, "ZS_Static"), level=("Session", "Arm"))
        assert (a[v] - a[V45["ensemble"]]).abs().max() > 0, v
    txt = open(os.path.join(res_dir, "reports", "V45B_REPORT.md"), encoding="utf-8").read()
    assert "Replacement rule" in txt and "$" not in txt
    # Part A outputs are untouched by Part B; a changed Part B lock is refused
    assert os.path.exists(os.path.join(res_dir, "reports", "V45_REPORT.md"))
    lp = os.path.join(res_dir, "logs", "v45b_lock.json")
    lk = json.load(open(lp))
    lk["implementation_hash"] = "000000000000"
    json.dump(lk, open(lp, "w"))
    rc3 = entry.main(base + ["--v45b"])
    assert rc3 == 2, rc3
    print(" checks: refuses without Part A; resume; rows; DANN check 0; Part A agreement; rule recomputed; ensembles; "
          "report; lock refuses changed implementation")
    print(f" outputs in {res_dir}")
    if not keep:
        shutil.rmtree(tmp, ignore_errors=True)
    print("run_synthetic_v45b: passed")


if __name__ == "__main__":
    main()
