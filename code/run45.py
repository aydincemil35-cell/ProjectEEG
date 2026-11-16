"""
ProjectEEG v4.5 - the run: units (one dataset x one replicate), their collection, the frozen-system check and the lock.
"""
import os
import json
import hashlib
import inspect
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import CONFIG, PATHS
from stages import Unit, run_unit, save_table
import dev_stages as dst
import cross_session as cs
import session2
import v45_settings as vs
from v45_settings import V45, settings_hash, plan_hash

TABLES = {"arms": "V45_arms", "subjects": "V45_subjects", "timing": "V45_timing"}

# Release 4.5.4 (code review of 2026-11-14, finding M5): the core code and config hashes of the locked v4.4.0 run. They are
# in every unit key; until 4.5.3 only tests/test_release_442.py compared them, now the run itself does.
LOCKED_CORE_CODE_HASH = "082256fdf884"
LOCKED_CONFIG_HASH = "6327a92b59e8"


def core_code_hash():
    from stages import CORE_MODULES
    return hashlib.sha256(json.dumps(config.code_file_hashes(list(CORE_MODULES)), sort_keys=True).encode()).hexdigest()[:12]


def frozen_check():
    """The frozen system of v4.4 (config.v44_frozen_check) plus this study's plan and settings. [(name, expected, actual)]"""
    ok, rows = config.v44_frozen_check()
    rows = list(rows) + [("CONFIG['V45'] (v4.5 settings, code/v45_settings.py)", vs.FROZEN_SETTINGS_HASH, settings_hash()),
                         ("docs/DEV_PLAN_V45.md", vs.FROZEN_PLAN_HASH, plan_hash()),
                         ("docs/DEV_PLAN_V45_AMENDMENT_1.md", vs.FROZEN_AMENDMENT_1_HASH, vs.amendment_1_hash()),
                         ("AMENDMENT_1 (code/v45_settings.py)", vs.FROZEN_AMENDMENT_1_SETTINGS_HASH, vs.amendment_1_settings_hash()),
                         ("core code (config.py, data_io.py, models.py, evaluation.py, stats.py)", LOCKED_CORE_CODE_HASH, core_code_hash()),
                         ("config hash (get_config_hash)", LOCKED_CONFIG_HASH, config.get_config_hash())]
    return all(a == b for _, a, b in rows), rows


def deps_v45():
    out = list(dst.deps_h())
    for mod in (cs,):
        for _, obj in sorted(vars(mod).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == mod.__name__:
                out.append(obj)
    out += [session2.load_session2, session2.check_session1]
    return out


def unit_name(ds, r, man):
    sha = ((man or {}).get("datasets", {}).get(ds, {}) or {}).get("file_sha256", "nodata")
    return f"{ds}_rep{r + 1}_{str(sha)[:8]}"


def units_v45(man, info=None):
    from stages import _vol
    deps = deps_v45()
    out = []
    for ds in V45["datasets"]:
        for r in range(len(CONFIG["V43"]["replicates"])):
            name = unit_name(ds, r, man)
            after = [("V45", unit_name(ds, 0, man))] if r > 0 else []
            out.append(Unit("V45", name, cs.v45_unit, deps, (ds, r), after=after, cost=_vol(info, ds) * 12.0 + 1.0))
    return out


def stage_collect(ctx, man):
    parts = {k: [] for k in TABLES}
    for u in units_v45(man):
        print(f"\n [V45] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"V45 / {u.unit}"] = f"{type(e).__name__}: {e}"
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
    return os.path.join(PATHS["logs"], "v45_lock.json")


def unit_keys(ctx, man):
    """{unit name: unit key} of the 9 units (the key decides whether a unit is recomputed)."""
    return {u.unit: ctx.unit_key(u.stage, u.unit, u.deps) for u in units_v45(man)}


def check_or_write_lock(man, ctx=None):
    """The evaluation belongs to one session-2 data version, one plan and (release 4.5.4, finding M4) one version of the
    unit code: a different manifest/plan/settings/amendment, core code hash or unit key is refused. A lock written before
    4.5.4 has no code fields; they are then reported as 'not recorded', not refused. Returns (ok, lock, notes)."""
    want = {"manifest_hash": man.get("manifest_hash"), "plan_hash": plan_hash(), "settings_hash": settings_hash(),
            "amendments": vs.amendments()}
    code = {}
    if ctx is not None:
        code = {"core_code_hash": ctx.core_code_hash, "config_hash": ctx.config_hash, "unit_keys": unit_keys(ctx, man)}
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        ok = all(have.get(k) == v for k, v in want.items())
        notes = []
        for k, v in code.items():
            if k not in have:
                notes.append(f"{k} not recorded in the lock (written before release 4.5.4)")
            elif have[k] != v:
                ok = False
                notes.append(f"{k} differs from the lock: the results in this folder were computed by other code")
        return ok, have, notes
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = dict(want, **code, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return True, rec, []


def completeness(tables, man, failures):
    """Release 4.5.4 (code review of 2026-11-14, finding H1): the analysis runs only on a complete set of units.
    Complete means: no unit failed; per dataset and replicate, every subject of the session-1 checkpoint has a row in
    V45_subjects; every subject with a usable session 2 has 4 systems x 6 arms (and, with a usable session 1, 4 x 3
    benchmark arms) with a finite balanced accuracy; every subject is evaluated in every replicate.
    Returns (ok, DataFrame of checks). Nothing is dropped or repaired here."""
    n_rep = len(CONFIG["V43"]["replicates"])
    models = list(V45["models"]) + [V45["ensemble"]]
    n2, n1 = len(models) * len(V45["arms"]), len(models) * len(V45["benchmark_arms"])
    arms = tables.get("arms") if tables else None
    subj = tables.get("subjects") if tables else None
    arms = arms if arms is not None else pd.DataFrame()
    subj = subj if subj is not None else pd.DataFrame()
    rows = []
    for k, v in (failures or {}).items():
        rows.append({"Dataset": "-", "Replicate": "-", "Check": "unit or stage failed", "Expected": "none", "Found": f"{k}: {v}",
                     "Ok": False})
    for ds in V45["datasets"]:
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        exp_n = e.get("n_subjects_s1", e.get("n_subjects_s2"))
        s_ds = subj[subj["Dataset"] == ds] if len(subj) else subj
        a_ds = arms[arms["Dataset"] == ds] if len(arms) else arms
        reps_per_subject = s_ds.groupby("Subject")["Replicate"].nunique() if len(s_ds) else pd.Series(dtype=int)
        for r in range(1, n_rep + 1):
            s = s_ds[s_ds["Replicate"] == r] if len(s_ds) else s_ds
            a = a_ds[a_ds["Replicate"] == r] if len(a_ds) else a_ds
            n_sub = int(s["Subject"].nunique()) if len(s) else 0
            rows.append({"Dataset": ds, "Replicate": r, "Check": "test subjects (rows of V45_subjects)",
                         "Expected": exp_n, "Found": n_sub, "Ok": exp_n is not None and n_sub == int(exp_n)})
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
        short = int((reps_per_subject < n_rep).sum()) if len(reps_per_subject) else 0
        rows.append({"Dataset": ds, "Replicate": "all", "Check": f"subjects evaluated in fewer than {n_rep} replicates",
                     "Expected": 0, "Found": short, "Ok": short == 0 and len(reps_per_subject) > 0})
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()), df


def analyse(ctx, tables):
    """Statistics -> tables (saved) -> returns the analysis tables."""
    import analysis45 as an
    res = an.run_analysis(tables["arms"], tables["subjects"])
    names = {"contrasts": "V45_contrasts", "recovery": "V45_recovery", "arm_means": "V45_arm_means", "moderators": "V45_moderators",
             "decisions": "V45_decisions", "selection": "V45_selection", "flow": "V45_flow", "subject_values": "V45_subject_values",
             "subject_arm_values": "V45_subject_arm_values"}
    for k, name in names.items():
        save_table(res[k], name, ctx)
    return res
