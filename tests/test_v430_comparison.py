"""v4.3.1: comparison of this run with the v4.3.0 run as it was made (dev_stages.compare_with_v430), on the real v4.3.0
tables in reference/v4.3.0.

    python tests/test_v430_comparison.py

1. "this run" = the v4.3.0 tables themselves -> every block identical, no new rows
2. rows added for Dreyer2023 replicates 2-3 (the folds v4.3.0 lost) -> "identical, plus N new row(s)" in those blocks only
3. one changed value -> "DIFFERENT"; one removed row -> "ROWS MISSING in v4.3.1"
4. the report section (section_v430) passes its consistency checks for each case
"""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
import config  # noqa: E402

import pandas as pd  # noqa: E402


def _setup():
    tmp = tempfile.mkdtemp(prefix="pe_v431_cmp_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    import dev_stages as dst
    for name, ref_name, _, _ in dst.V430_TABLES:
        shutil.copy2(os.path.join(dst.REF_V430, f"{ref_name}.csv"), os.path.join(config.PATHS["tables"], f"{name}.csv"))
    return tmp, dst


def _report(dst, df):
    import dev_report
    from report import Doc
    d = Doc()
    dev_report.section_v430(d, df)
    return " ".join(" ".join(d.lines).split())   # wrapped lines joined


def test_comparison():
    tmp, dst = _setup()
    import stages
    ctx = stages.RunContext(fresh=False)
    tables = config.PATHS["tables"]

    df = dst.compare_with_v430(ctx)
    assert len(df) > 100 and (df["Status"] == "identical").all(), df["Status"].value_counts()
    assert int(df["New_Rows_v431"].sum()) == 0
    txt = _report(dst, df)
    assert "different: 0" in txt
    print(f" 1. same tables: {len(df)} blocks, all identical")

    # 2. new rows in Dreyer2023 replicate 2 (a copy of replicate-1 rows under a subject number v4.3.0 lacks there)
    p = os.path.join(tables, "H_S_v41_rows.csv")
    s = pd.read_csv(p, float_precision="round_trip")
    have = set(s.loc[(s["Dataset"] == "Dreyer2023") & (s["Replicate"] == 2) & (s["Model"] == "EEGNet-DANN"), "Subject"])
    r1 = s[(s["Dataset"] == "Dreyer2023") & (s["Replicate"] == 1) & (s["Model"] == "EEGNet-DANN")]
    add = r1[~r1["Subject"].isin(have)].head(7).assign(Replicate=2)
    assert len(add) == 7
    pd.concat([s, add], ignore_index=True).to_csv(p, index=False)
    df = dst.compare_with_v430(ctx)
    new = df[df["New_Rows_v431"] > 0]
    assert len(new) == 1 and new.iloc[0]["Dataset"] == "Dreyer2023" and int(new.iloc[0]["Replicate"]) == 2
    assert new.iloc[0]["Status"] == "identical, plus 7 new row(s)", new.iloc[0]["Status"]
    assert (df.drop(new.index)["Status"] == "identical").all()
    txt = _report(dst, df)
    assert "of which 0 lie outside Dreyer2023 replicates 2-3" in txt
    print(" 2. 7 new Dreyer2023 replicate-2 rows: reported in that block only")

    # 3. a changed value and a removed row
    p = os.path.join(tables, "H_C_subject_scores.csv")
    c = pd.read_csv(p, float_precision="round_trip")
    i = c.index[(c["Dataset"] == "Lee2019_MI") & (c["Model"] == "FBCSP")][0]
    c.loc[i, "BAcc_ZS_CTTEA"] = c.loc[i, "BAcc_ZS_CTTEA"] + 1e-12
    j = c.index[(c["Dataset"] == "Weibo2014") & (c["Model"] == "TS-LDA")][0]
    c.drop(index=j).to_csv(p, index=False)
    df = dst.compare_with_v430(ctx)
    bad = df[~df["Status"].str.startswith("identical")]
    assert set(bad["Status"]) == {"DIFFERENT", "ROWS MISSING in v4.3.1"}, bad
    assert bad.loc[bad["Status"] == "DIFFERENT", "Dataset"].tolist() == ["Lee2019_MI"]
    assert abs(float(bad.loc[bad["Status"] == "DIFFERENT", "Max_Abs_Diff"].iloc[0]) - 1e-12) < 1e-15
    assert bad.loc[bad["Status"] != "DIFFERENT", "Dataset"].tolist() == ["Weibo2014"]
    txt = _report(dst, df)
    assert "This was not expected" in txt
    print(" 3. a 1e-12 change and a removed row are both found")

    # smoke mode: nothing compared
    df = dst.compare_with_v430(ctx, smoke=True)
    assert df["Status"].str.startswith("not compared").all()
    assert "Not compared (smoke test)" in _report(dst, df)
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_comparison()
    print("test_v430_comparison: passed")
