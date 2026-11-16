"""
ProjectEEG v4.6 - the run: frozen check, units (one dataset x one replicate), their collection, the lock, the completeness
gate (docs/CONFIRMATORY_PLAN_V46.md sections 2, 3.7 and 4).
"""
import os
import json
import inspect
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import CONFIG, PATHS
from stages import Unit, run_unit, save_table
import v46_settings as v6
from v46_settings import V46

STAGE = "V46"
TABLES = {"arms": "V46_arms", "subjects": "V46_subjects", "training": "V46_tsmnet_diagnostics", "timing": "V46_timing"}
SYSTEMS = list(V46["models"]) + [V46["system"]["name"], V46["comparator"]["name"]]


def frozen_check():
    """Every frozen file and setting (plan section 2). [(name, expected, actual)]"""
    return v6.frozen_check()


def deps_v46():
    """Functions whose source enters every unit key: the v4.5 cross-session unit's dependencies (frozen evaluation,
    cross_session), the Part B implementation and this study's unit and loaders. Release 4.6.0 (review of 4.5.5, L6): a
    failed import stops here instead of giving a unit key without the module."""
    import run45
    import partb
    import partb_spd
    import partb_models         # noqa: F401  (raises if torch or the module is missing)
    import unit46
    import build46
    out = list(run45.deps_v45())
    for mod in (partb, partb_spd, partb_models, unit46):
        for _, obj in sorted(vars(mod).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == mod.__name__:
                out.append(obj)
    out += [build46.load_session2, build46.session1_file_check, build46.expected_session1_sha, build46.session1_checkpoint]
    return out


def datasets_to_run(man):
    """The included datasets of the manifest, in the declared order (the test set and the datasets failing O2)."""
    inc = set((man or {}).get("included", []))
    names = V46["datasets"] if not (man or {}).get("smoke") else list((man or {}).get("datasets", {}))
    return [d for d in names if d in inc]


def unit_name(ds, r, man):
    e = ((man or {}).get("datasets", {}).get(ds, {}) or {})
    return f"{ds}_rep{r + 1}_{str(e.get('file_sha256', 'nodata'))[:8]}_{str(e.get('session1_checkpoint_sha256', 'nos1'))[:8]}"


def units_v46(man, info=None):
    from stages import _vol
    import unit46
    deps = deps_v46()
    out = []
    for ds in datasets_to_run(man):
        for r in range(len(CONFIG["V43"]["replicates"])):
            name = unit_name(ds, r, man)
            after = [(STAGE, unit_name(ds, 0, man))] if r > 0 else []
            out.append(Unit(STAGE, name, unit46.v46_unit, deps, (ds, r), after=after, cost=_vol(info, ds) * 15.0 + 1.0))
    return out


def stage_collect(ctx, man):
    parts = {k: [] for k in TABLES}
    for u in units_v46(man):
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
    return os.path.join(PATHS["logs"], "v46_lock.json")


def lock_content(man, ctx):
    _, rows = frozen_check()
    return {"manifest_hash": man.get("manifest_hash"), "plan_hash": v6.plan_hash(), "settings_hash": v6.settings_hash(),
            "session1_manifest_hash": man.get("session1_manifest_hash"), "test_set": man.get("test_set"),
            "frozen": {n: b for n, _, b in rows}, "core_code_hash": ctx.core_code_hash, "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in units_v46(man)}}


def check_or_write_lock(man, ctx, write=True):
    """One manifest, plan, settings, frozen system and unit code per results folder (plan 3.7). Returns (ok, lock, notes).
    write=False (report-only mode, review of 4.5.5, L8): a missing lock is refused, never written."""
    want = lock_content(man, ctx)
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if have.get(k) != v]
        return not notes, have, notes
    if not write:
        return False, None, ["no lock in this results folder (results/logs/v46_lock.json): nothing to report"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return True, rec, []


def completeness(tables, man, failures, smoke=False):
    """Plan section 4: the tests run only on a complete set of units. Checks (nothing is dropped or repaired here):
    no unit failed; per dataset and replicate every subject of the session-1 checkpoint is a test subject; every subject
    with a usable session 2 has all 6 systems x 6 arms (and with a usable session 1 6 x 3) with finite balanced accuracy
    and Brier score (release 4.6.0, review of 4.5.5, L5); every such subject in every replicate; TSMNet's smallest
    eigenvalue >= 0.9 x 1e-4 and finite matrices in every fold. Returns (ok, DataFrame)."""
    n_rep = len(CONFIG["V43"]["replicates"])
    n2, n1 = len(SYSTEMS) * len(V46["arms"]), len(SYSTEMS) * len(V46["benchmark_arms"])
    arms = (tables or {}).get("arms")
    subj = (tables or {}).get("subjects")
    tr = (tables or {}).get("training")
    arms = arms if arms is not None else pd.DataFrame()
    subj = subj if subj is not None else pd.DataFrame()
    tr = tr if tr is not None else pd.DataFrame()
    rows = [{"Dataset": "-", "Replicate": "-", "Check": "unit or stage failed", "Expected": "none", "Found": f"{k}: {v}",
             "Ok": False} for k, v in (failures or {}).items()]
    if len(arms):
        bad = arms[~(np.isfinite(arms["BAcc"].astype(float)) & np.isfinite(arms["Brier"].astype(float)))]
        rows.append({"Dataset": "all", "Replicate": "all", "Check": "rows with a non-finite balanced accuracy or Brier score",
                     "Expected": 0, "Found": int(len(bad)), "Ok": len(bad) == 0})
        dup = int(arms.duplicated(["Dataset", "Replicate", "Subject", "Session", "Model", "Arm"]).sum())
        rows.append({"Dataset": "all", "Replicate": "all", "Check": "duplicated rows", "Expected": 0, "Found": dup, "Ok": dup == 0})
    for ds in datasets_to_run(man):
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        exp_n = e.get("n_subjects_s1")
        if smoke and exp_n is not None:
            n_max = config.RUNTIME.get("max_subjects_per_dataset")
            exp_n = min(int(exp_n), int(n_max)) if n_max else exp_n
        s_ds = subj[subj["Dataset"] == ds] if len(subj) else subj
        a_ds = arms[arms["Dataset"] == ds] if len(arms) else arms
        t_ds = tr[tr["Dataset"] == ds] if len(tr) else tr
        inc_all = None
        for r in range(1, n_rep + 1):
            s = s_ds[s_ds["Replicate"] == r] if len(s_ds) else s_ds
            a = a_ds[a_ds["Replicate"] == r] if len(a_ds) else a_ds
            n_sub = int(s["Subject"].nunique()) if len(s) else 0
            rows.append({"Dataset": ds, "Replicate": r, "Check": "test subjects (rows of V46_subjects)", "Expected": exp_n,
                         "Found": n_sub, "Ok": exp_n is not None and n_sub == int(exp_n)})
            inc2 = set(s.loc[s["Included_S2"].astype(bool), "Subject"]) if len(s) and "Included_S2" in s else set()
            inc1 = set(s.loc[s["Included_S2"].astype(bool) & s["Included_S1"].astype(bool), "Subject"]) \
                if len(s) and {"Included_S1", "Included_S2"} <= set(s.columns) else set()
            inc_all = inc2 if inc_all is None else inc_all
            good2 = good1 = 0
            if len(a):
                fin = a[np.isfinite(a["BAcc"].astype(float)) & np.isfinite(a["Brier"].astype(float))]
                c2 = fin[fin["Session"].astype(int) == 2].drop_duplicates(["Subject", "Model", "Arm"]).groupby("Subject").size()
                c1 = fin[fin["Session"].astype(int) == 1].drop_duplicates(["Subject", "Model", "Arm"]).groupby("Subject").size()
                good2 = sum(int(c2.get(x, 0)) == n2 for x in inc2)
                good1 = sum(int(c1.get(x, 0)) == n1 for x in inc1)
            rows.append({"Dataset": ds, "Replicate": r, "Check": f"session-2 subjects with all {n2} system x arm values",
                         "Expected": len(inc2), "Found": good2, "Ok": good2 == len(inc2)})
            rows.append({"Dataset": ds, "Replicate": r, "Check": f"session-1 subjects with all {n1} system x arm values",
                         "Expected": len(inc1), "Found": good1, "Ok": good1 == len(inc1)})
            if inc_all is not None and inc2 != inc_all:
                rows.append({"Dataset": ds, "Replicate": r, "Check": "the same evaluated subjects in every replicate",
                             "Expected": len(inc_all), "Found": len(inc2), "Ok": False})
        reps = s_ds[s_ds["Included_S2"].astype(bool)].groupby("Subject")["Replicate"].nunique() if len(s_ds) and "Included_S2" in s_ds else pd.Series(dtype=int)
        short = int((reps < n_rep).sum()) if len(reps) else 0
        rows.append({"Dataset": ds, "Replicate": "all", "Check": f"evaluated subjects with fewer than {n_rep} replicates",
                     "Expected": 0, "Found": short, "Ok": short == 0})
        n_folds = int(t_ds.drop_duplicates(["Replicate", "Fold"]).shape[0]) if len(t_ds) else 0
        min_eig = float(np.nanmin(t_ds["Min_Eigenvalue"].astype(float))) if len(t_ds) else np.nan
        lim = float(V46["min_eig_ratio"]) * float(V46["reeig_eps"])
        fin_ok = bool(t_ds["Finite_Matrices"].astype(bool).all()) if len(t_ds) else False
        rows.append({"Dataset": ds, "Replicate": "all", "Check": f"TSMNet folds with diagnostics; smallest eigenvalue >= {lim:g}; "
                     "finite matrices", "Expected": f">= 1 fold per replicate, eigenvalue >= {lim:g}",
                     "Found": f"{n_folds} folds, smallest eigenvalue {min_eig:.3g}, finite {fin_ok}",
                     "Ok": n_folds >= n_rep and np.isfinite(min_eig) and min_eig >= lim and fin_ok})
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()), df


def analyse(ctx, tables, man):
    import analysis46 as an
    res = an.run_analysis(tables["arms"], tables["subjects"], man, tables.get("training"))
    for k, name in an.TABLE_NAMES.items():
        if k in res:
            save_table(res[k], name, ctx)
    return res
