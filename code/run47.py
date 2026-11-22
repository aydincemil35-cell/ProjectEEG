"""
ProjectEEG v4.7 - the run: frozen check, units (one dataset x one session x one replicate), their collection, the lock and
the completeness gate (docs/CONFIRMATORY_PLAN_V47.md sections 2, 3.6 and 4).
"""
import os
import json
import inspect
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import PATHS, RUNTIME
from stages import Unit, run_unit, save_table
import v47_settings as v7
from v47_settings import V47

STAGE = "V47"
TABLES = {"arms": "V47_arms", "subjects": "V47_subjects", "training": "V47_tsmnet_diagnostics", "timing": "V47_timing"}
SYSTEMS = list(V47["models"]) + [V47["system"]["name"], V47["comparator"]["name"]]


def frozen_check():
    """Every frozen file and setting (plan section 2). (all equal, [(name, expected, actual)])"""
    return v7.frozen_check()


def deps_v47():
    """Functions whose source enters every unit key: those of the v4.6 unit (the v4.5 cross-session unit's dependencies,
    the Part B implementation, unit46) and this study's unit and session loader. A failed import stops here."""
    import run46
    import unit47
    import build47
    import loaders47
    out = [d for d in run46.deps_v46() if getattr(d, "__module__", "") != "build46"]
    for _, obj in sorted(vars(unit47).items()):
        if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == "unit47":
            out.append(obj)
    out += [build47.load_session, build47.session_files, build47._root, loaders47.sha256_file]
    return out


def n_reps(man=None):
    return v7.n_replicates(smoke=bool((man or {}).get("smoke") or RUNTIME.get("smoke")))


def datasets_to_run(man):
    """The included datasets of the manifest, in the declared order (the test set and the datasets failing O2)."""
    inc = set((man or {}).get("included", []))
    return [d for d in V47["datasets"] if d in inc]


def unit_list(man):
    """[(dataset, session)] of every included dataset and every session that holds usable subject-sessions."""
    import build47
    out = []
    for ds in datasets_to_run(man):
        for ses in build47.sessions_of(ds, man):
            out.append((ds, ses))
    return out


def unit_name(ds, ses, r, man):
    import build47
    return f"{ds}_{ses}_rep{r + 1}_{build47.session_digest(ds, ses, man)}"


def units_v47(man):
    import unit47
    deps = deps_v47()
    out = []
    for ds, ses in unit_list(man):
        for r in range(n_reps(man)):
            name = unit_name(ds, ses, r, man)
            after = [(STAGE, unit_name(ds, ses, 0, man))] if r > 0 else []
            out.append(Unit(STAGE, name, unit47.v47_unit, deps, (ds, ses, r), after=after, cost=1.0))
    return out


def stage_collect(ctx, man):
    parts = {k: [] for k in TABLES}
    for u in units_v47(man):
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
    return os.path.join(PATHS["logs"], "v47_lock.json")


def lock_content(man, ctx):
    _, rows = frozen_check()
    return {"manifest_hash": man.get("manifest_hash"), "plan_hash": v7.plan_hash(), "settings_hash": v7.settings_hash(),
            "test_set": man.get("test_set"), "frozen": {n: b for n, _, b in rows}, "core_code_hash": ctx.core_code_hash,
            "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in units_v47(man)}}


def check_or_write_lock(man, ctx, write=True):
    """One manifest, plan, settings, frozen system and unit code per results folder (plan 3.6). Returns (ok, lock, notes).
    write=False (report-only mode): a missing lock is refused, never written."""
    want = lock_content(man, ctx)
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if have.get(k) != v]
        return not notes, have, notes
    if not write:
        return False, None, ["no lock in this results folder (results/logs/v47_lock.json): nothing to report"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return True, rec, []


def completeness(tables, man, failures, smoke=False):
    """Plan section 4: the tests run only on a complete set of units. Checks (nothing is dropped or repaired here): no unit
    failed; per dataset, session and replicate every usable subject-session of the manifest is a test subject; every one
    whose protocol C split holds (Included) has all 6 systems x 3 arms with a finite balanced accuracy and Brier score; the
    same subjects in every replicate and every one in all replicates; no duplicated row; TSMNet's smallest eigenvalue
    >= 0.9 x 1e-4 and finite matrices in every fold. Returns (ok, DataFrame)."""
    import build47
    n_rep = n_reps(man)
    n_sys = len(SYSTEMS) * len(V47["arms"])
    arms = (tables or {}).get("arms")
    subj = (tables or {}).get("subjects")
    tr = (tables or {}).get("training")
    arms = arms if arms is not None else pd.DataFrame()
    subj = subj if subj is not None else pd.DataFrame()
    tr = tr if tr is not None else pd.DataFrame()
    rows = [{"Dataset": "-", "Session": "-", "Replicate": "-", "Check": "unit or stage failed", "Expected": "none",
             "Found": f"{k}: {v}", "Ok": False} for k, v in (failures or {}).items()]
    if len(arms):
        bad = arms[~(np.isfinite(arms["BAcc"].astype(float)) & np.isfinite(arms["Brier"].astype(float)))]
        rows.append({"Dataset": "all", "Session": "all", "Replicate": "all",
                     "Check": "rows with a non-finite balanced accuracy or Brier score", "Expected": 0, "Found": int(len(bad)),
                     "Ok": len(bad) == 0})
        dup = int(arms.duplicated(["Dataset", "Session", "Replicate", "Subject", "Model", "Arm"]).sum())
        rows.append({"Dataset": "all", "Session": "all", "Replicate": "all", "Check": "duplicated rows", "Expected": 0,
                     "Found": dup, "Ok": dup == 0})
    for ds, ses in unit_list(man):
        e = ((man or {}).get("datasets", {}) or {}).get(ds, {}) or {}
        exp_subs = {s for s, _, _ in build47.session_files(ds, ses, e)}
        if smoke:
            n_max = config.RUNTIME.get("max_subjects_per_dataset")
            exp_subs = set(sorted(exp_subs)[:int(n_max)]) if n_max else exp_subs
        s_ds = subj[(subj["Dataset"] == ds) & (subj["Session"] == ses)] if len(subj) else subj
        a_ds = arms[(arms["Dataset"] == ds) & (arms["Session"] == ses)] if len(arms) else arms
        t_ds = tr[(tr["Dataset"] == ds) & (tr["Session"] == ses)] if len(tr) else tr
        inc_first = None
        for r in range(1, n_rep + 1):
            s = s_ds[s_ds["Replicate"] == r] if len(s_ds) else s_ds
            a = a_ds[a_ds["Replicate"] == r] if len(a_ds) else a_ds
            found = set(int(x) for x in s["Subject"].unique()) if len(s) else set()
            rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Check": "test subjects (rows of V47_subjects)",
                         "Expected": len(exp_subs), "Found": len(found), "Ok": found == exp_subs})
            inc = set(int(x) for x in s.loc[s["Included"].astype(bool), "Subject"]) if len(s) and "Included" in s else set()
            good = 0
            if len(a):
                fin = a[np.isfinite(a["BAcc"].astype(float)) & np.isfinite(a["Brier"].astype(float))]
                c = fin.drop_duplicates(["Subject", "Model", "Arm"]).groupby("Subject").size()
                good = sum(int(c.get(x, 0)) == n_sys for x in inc)
            rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Check": f"subjects with all {n_sys} system x arm values",
                         "Expected": len(inc), "Found": good, "Ok": good == len(inc)})
            if inc_first is None:
                inc_first = inc
            elif inc != inc_first:
                rows.append({"Dataset": ds, "Session": ses, "Replicate": r, "Check": "the same evaluated subjects in every replicate",
                             "Expected": len(inc_first), "Found": len(inc), "Ok": False})
        reps = s_ds[s_ds["Included"].astype(bool)].groupby("Subject")["Replicate"].nunique() if len(s_ds) and "Included" in s_ds else pd.Series(dtype=int)
        short = int((reps < n_rep).sum()) if len(reps) else 0
        rows.append({"Dataset": ds, "Session": ses, "Replicate": "all", "Check": f"evaluated subjects with fewer than {n_rep} replicates",
                     "Expected": 0, "Found": short, "Ok": short == 0})
        n_folds = int(t_ds.drop_duplicates(["Replicate", "Fold"]).shape[0]) if len(t_ds) else 0
        min_eig = float(np.nanmin(t_ds["Min_Eigenvalue"].astype(float))) if len(t_ds) else np.nan
        lim = float(V47["min_eig_ratio"]) * float(V47["reeig_eps"])
        fin_ok = bool(t_ds["Finite_Matrices"].astype(bool).all()) if len(t_ds) else False
        rows.append({"Dataset": ds, "Session": ses, "Replicate": "all",
                     "Check": f"TSMNet folds with diagnostics; smallest eigenvalue >= {lim:g}; finite matrices",
                     "Expected": f">= 1 fold per replicate, eigenvalue >= {lim:g}",
                     "Found": f"{n_folds} folds, smallest eigenvalue {min_eig:.3g}, finite {fin_ok}",
                     "Ok": n_folds >= n_rep and np.isfinite(min_eig) and min_eig >= lim and fin_ok})
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()), df


def analyse(ctx, tables, man):
    import analysis47 as an
    res = an.run_analysis(tables["arms"], tables["subjects"], man, tables.get("training"))
    for k, name in an.TABLE_NAMES.items():
        if k in res and res[k] is not None:
            save_table(res[k], name, ctx)
    return res
