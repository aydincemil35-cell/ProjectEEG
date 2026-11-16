"""
ProjectEEG v4.5 Part B - the run: units, collection, frozen check, lock, completeness and the agreement with Part A.
The Part A tables and lock in the same results folder are read, never written.
"""
import os
import json
import inspect
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import CONFIG, PATHS
from stages import Unit, run_unit, save_table, load_table
import run45
import partb
import partb_spd
import v45b_settings as vb
from v45_settings import V45, settings_hash, plan_hash
from v45b_settings import V45B

STAGE = "V45B"
TABLES = {"arms": "V45B_arms", "subjects": "V45B_subjects", "check": "V45B_check", "training": "V45B_training",
          "timing": "V45B_timing"}
MODELS_ALL = list(V45["models"]) + [V45["ensemble"]] + list(V45B["new_models"]) + list(V45B["variant_ensembles"])


def frozen_check():
    ok, rows = run45.frozen_check()
    rows = list(rows) + vb.frozen_rows()
    return all(a == b for _, a, b in rows), rows


def deps_v45b():
    out = list(run45.deps_v45())
    for mod in (partb, partb_spd):
        for _, obj in sorted(vars(mod).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == mod.__name__:
                out.append(obj)
    try:
        import partb_models
        for _, obj in sorted(vars(partb_models).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == partb_models.__name__:
                out.append(obj)
    except Exception:
        pass
    return out


def units_v45b(man, info=None):
    from stages import _vol
    deps = deps_v45b()
    out = []
    for ds in V45["datasets"]:
        for r in range(len(CONFIG["V43"]["replicates"])):
            name = run45.unit_name(ds, r, man)
            after = [(STAGE, run45.unit_name(ds, 0, man))] if r > 0 else []
            out.append(Unit(STAGE, name, partb.v45b_unit, deps, (ds, r), after=after, cost=_vol(info, ds) * 20.0 + 1.0))
    return out


def stage_collect(ctx, man):
    parts = {k: [] for k in TABLES}
    for u in units_v45b(man):
        print(f"\n [{STAGE}] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"{STAGE} / {u.unit}"] = f"{type(e).__name__}: {e}"
            import traceback
            traceback.print_exc()
            continue
        for k in TABLES:
            df = out.get(k)
            if df is not None and len(df):
                parts[k].append(df)
    tables = {}
    for k, name in TABLES.items():
        df = pd.concat(parts[k], ignore_index=True) if parts[k] else pd.DataFrame()
        save_table(df, name, ctx)
        tables[k] = df
    return tables


def lock_path():
    return os.path.join(PATHS["logs"], "v45b_lock.json")


def check_or_write_lock(man, ctx):
    """One session-2 data version, plan, addendum, settings, implementation and unit code per results folder."""
    want = {"manifest_hash": man.get("manifest_hash"), "plan_hash": plan_hash(), "settings_hash": settings_hash(),
            "partb_settings_hash": vb.settings_hash(), "addendum_hash": vb.addendum_hash(),
            "implementation_hash": vb.implementation_hash(), "core_code_hash": ctx.core_code_hash,
            "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in units_v45b(man)}}
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if have.get(k) != v]
        return not notes, have, notes
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return True, rec, []


def completeness(tables, man, failures):
    """As run45.completeness, for all eight systems; plus: EEGNet-DANN through the Part B functions equals Part A
    (check table, every subject, difference 0 up to 1e-12)."""
    n_rep = len(CONFIG["V43"]["replicates"])
    n2, n1 = len(MODELS_ALL) * len(V45["arms"]), len(MODELS_ALL) * len(V45["benchmark_arms"])
    arms = tables.get("arms") if tables else None
    subj = tables.get("subjects") if tables else None
    chk = tables.get("check") if tables else None
    arms = arms if arms is not None else pd.DataFrame()
    subj = subj if subj is not None else pd.DataFrame()
    rows = [{"Dataset": "-", "Replicate": "-", "Check": "unit or stage failed", "Expected": "none", "Found": f"{k}: {v}",
             "Ok": False} for k, v in (failures or {}).items()]
    for ds in V45["datasets"]:
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        exp_n = e.get("n_subjects_s1", e.get("n_subjects_s2"))
        s_ds = subj[subj["Dataset"] == ds] if len(subj) else subj
        a_ds = arms[arms["Dataset"] == ds] if len(arms) else arms
        for r in range(1, n_rep + 1):
            s = s_ds[s_ds["Replicate"] == r] if len(s_ds) else s_ds
            a = a_ds[a_ds["Replicate"] == r] if len(a_ds) else a_ds
            n_sub = int(s["Subject"].nunique()) if len(s) else 0
            rows.append({"Dataset": ds, "Replicate": r, "Check": "test subjects", "Expected": exp_n, "Found": n_sub,
                         "Ok": exp_n is not None and n_sub == int(exp_n)})
            inc2 = set(s.loc[s["Included_S2"].astype(bool), "Subject"]) if len(s) and "Included_S2" in s else set()
            inc1 = set(s.loc[s["Included_S2"].astype(bool) & s["Included_S1"].astype(bool), "Subject"]) \
                if len(s) and {"Included_S1", "Included_S2"} <= set(s.columns) else set()
            good2 = good1 = 0
            if len(a):
                fin = a[np.isfinite(a["BAcc"].astype(float))]
                c2 = fin[fin["Session"].astype(int) == 2].drop_duplicates(["Subject", "Model", "Arm"]).groupby("Subject").size()
                c1 = fin[fin["Session"].astype(int) == 1].drop_duplicates(["Subject", "Model", "Arm"]).groupby("Subject").size()
                good2 = sum(int(c2.get(x, 0)) == n2 for x in inc2)
                good1 = sum(int(c1.get(x, 0)) == n1 for x in inc1)
            rows.append({"Dataset": ds, "Replicate": r, "Check": f"session-2 subjects with all {n2} system x arm values",
                         "Expected": len(inc2), "Found": good2, "Ok": good2 == len(inc2)})
            rows.append({"Dataset": ds, "Replicate": r, "Check": f"session-1 subjects with all {n1} system x arm values",
                         "Expected": len(inc1), "Found": good1, "Ok": good1 == len(inc1)})
    if chk is not None and len(chk):
        worst = float(np.nanmax(chk["Max_Abs_Diff_DANN"].astype(float)))
        rows.append({"Dataset": "all", "Replicate": "all", "Check": "EEGNet-DANN through the Part B functions equals Part A "
                     "(max abs probability difference)", "Expected": "<= 1e-12", "Found": worst, "Ok": bool(worst <= 1e-12)})
    else:
        rows.append({"Dataset": "all", "Replicate": "all", "Check": "EEGNet-DANN check rows", "Expected": "present",
                     "Found": "none", "Ok": False})
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()), df


def agreement_with_part_a(arms_b, smoke=False):
    """The Part A systems recomputed in Part B against the locked Part A table (tables/V45_arms.csv): same rows, same
    balanced accuracy and Brier score (up to 1e-12). Returns (ok, DataFrame of one row per Part A system)."""
    a = load_table("V45_arms")
    keys = ["Dataset", "Replicate", "Fold", "Subject", "Session", "Model", "Arm"]
    rows = []
    if a is None or len(a) == 0:
        return bool(smoke), pd.DataFrame([{"Model": "all", "Rows_Part_A": 0, "Rows_Part_B": 0, "Matched": 0,
                                           "Max_Abs_Diff_BAcc": np.nan, "Max_Abs_Diff_Brier": np.nan,
                                           "Ok": bool(smoke), "Note": "tables/V45_arms.csv not found"}])
    b = arms_b[arms_b["Model"].isin(a["Model"].unique())]
    a = a.copy()
    for k in ("Replicate", "Fold", "Session"):
        a[k], b[k] = a[k].astype(int), b[k].astype(int)
    a["Subject"], b["Subject"] = a["Subject"].astype(str), b["Subject"].astype(str)
    m = a.merge(b, on=keys, how="outer", suffixes=("_A", "_B"), indicator=True)
    for model, d in m.groupby("Model"):
        both = d[d["_merge"] == "both"]
        db = float(np.max(np.abs(both["BAcc_A"] - both["BAcc_B"]))) if len(both) else np.nan
        dr = float(np.max(np.abs(both["Brier_A"] - both["Brier_B"]))) if len(both) else np.nan
        ok = len(both) == len(d) and len(both) > 0 and db <= 1e-12 and dr <= 1e-12
        rows.append({"Model": model, "Rows_Part_A": int((d["_merge"] != "right_only").sum()),
                     "Rows_Part_B": int((d["_merge"] != "left_only").sum()), "Matched": int(len(both)),
                     "Max_Abs_Diff_BAcc": db, "Max_Abs_Diff_Brier": dr, "Ok": bool(ok), "Note": ""})
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()) or bool(smoke), df


def analyse(ctx, tables):
    import analysis45b as an
    res = an.run_analysis(tables["arms"], tables["subjects"])
    for k, name in an.TABLE_NAMES.items():
        save_table(res[k], name, ctx)
    return res
