"""
ProjectEEG v4.4 - confirmatory evaluation of pool c (docs/CONFIRMATORY_PLAN_V44.md, sections 2, 3.6-3.7 and 4-7).
Runs in the analysis environment (the v4.3.1 environment; reads the pool c checkpoints only):

  M  manifest: complete, every included checkpoint has its recorded SHA-256
  P  pools: primary and stress datasets from the manifest; O2 runs test on the stored labels; the H2 set
     (primary datasets passing O1 and O2) -> data/v44_pools.json, written once
  L  lock (first evaluation): manifest hash and plan hash -> results/logs/v44_lock.json
  E  evaluation units: dev_evaluation.dev_unit (the v4.3.1 unit function) for every pool c dataset and replicate
  T  H1 and H2 (fixed sequence), sensitivity analyses, descriptive analyses (dev_stages.analyses), label direction,
     development comparison

4.4.2: a declared correction recorded by the build (manifest 'corrections') is evaluated next to the locked analysis:
every other dataset must equal the locked build (reference/v4.4.0); the locked lock and pools stay; the corrected
evaluation has its own lock and pools (written once); only the corrected dataset's units are computed (unit names with
_v442); the locked tests are reported next to the corrected ones.
"""
import os
import json
from datetime import datetime

import numpy as np
import pandas as pd

import config
import release  # noqa: F401,E402  (sets config.CODE_RELEASE; config.py stays as in 4.4.0)
from config import CONFIG, PATHS, PROJECT_ROOT, M_DANN, M_MASTER
import stats as st
from stages import Unit, save_table, read_csv_safe, load_table, _vol, sesoi_reading
import dev_stages as dst

POOL_PRIMARY, POOL_STRESS = "c", "s"
TABLES = {"s_v41": "V44_S_v41_rows", "s_new": "V44_S_new_rows", "c": "V44_C_subject_scores",
          "budget": "V44_budget_subject_scores", "master_weights": "V44_master_weights",
          "master_subject_weights": "V44_master_subject_weights", "gate": "V44_gate_decisions",
          "backbone": "V44_backbone_folds", "hyperparams": "V44_fold_hyperparameters", "timing": "V44_unit_timing"}
REF_V431 = os.path.join(PROJECT_ROOT, "reference", "v4.3.1")


def V():
    return CONFIG["V44"]


# =============================================================================================
# M: manifest
# =============================================================================================
def check_manifest():
    """Returns (ok, rows, manifest). ok: the build is complete and every included checkpoint has its SHA-256."""
    import poolc
    from data_io import _find_dataset_checkpoint
    man = poolc.load_manifest()
    rows = []
    if man is None:
        return False, [{"Dataset": "-", "Status": "data/v44_manifest.json not found: run the build first "
                                                  "(python code/main.py --v44-build, data environment)"}], None
    if not man.get("complete"):
        open_ = [n for n, e in man.get("datasets", {}).items() if e.get("status") not in poolc.FINAL]
        rows.append({"Dataset": "-", "Status": f"the build is not complete (data-environment check: "
                                               f"{man.get('env_check', {}).get('status')}; open: {', '.join(open_) or 'none'})"})
        return False, rows, man
    ok = True
    for name, e in man.get("datasets", {}).items():
        if e.get("status") != "included":
            continue
        path, _ = _find_dataset_checkpoint(name, poolc.ds_cfg(name))
        if path is None:
            rows.append({"Dataset": name, "Status": "checkpoint not found", "File": e.get("checkpoint")})
            ok = False
            continue
        sha = poolc._sha256(path)
        good = sha == e.get("checkpoint_sha256")
        ok &= good
        rows.append({"Dataset": name, "Stratum": e.get("stratum"), "Status": "SHA-256 as in the manifest" if good else
                     "SHA-256 DIFFERS from the manifest", "File": os.path.basename(path)})
    return ok, rows, man


# =============================================================================================
# P: pools and the H2 set (plan 3.6)
# =============================================================================================
def order_o2(datasets):
    """Runs test per subject on the stored label sequence; O1 from the plan's loader review."""
    from order_audit import runs_test, _labels_of
    v = V()
    z_min = float(v["order_o2_min_median_z"])
    ds_rows, subj_rows = [], []
    for name in datasets:
        y, subs, path = _labels_of(name)
        zs = []
        for s in pd.unique(subs):
            ys = y[subs == s]
            runs, mu, z = runs_test(ys)
            zs.append(z)
            subj_rows.append({"Dataset": name, "Subject": int(s), "Trials": int(len(ys)), "Runs": int(runs),
                              "Expected_Runs": mu, "Runs_z": z})
        med = float(np.nanmedian(zs)) if np.any(np.isfinite(zs)) else np.nan
        o1 = v["order_o1"].get(name)
        o2 = bool(np.isfinite(med) and med >= z_min)
        ds_rows.append({"Dataset": name, "Subjects": int(len(zs)), "Median_Runs_z": med,
                        "Min_Runs_z": float(np.nanmin(zs)) if np.any(np.isfinite(zs)) else np.nan,
                        "O1_Loader_Keeps_Order": ("not reviewed" if o1 is None else bool(o1)), "O2_Classes_Interleaved": o2,
                        "Order_Usable": bool(o1) and o2})
    return pd.DataFrame(ds_rows), pd.DataFrame(subj_rows)


def pools_path():
    return PATHS["v44_pools"]


def decide_pools(man, ctx=None, path=None):
    """Primary and stress datasets from the manifest, the H2 set from the order audit; written once (plan 3.6).
    4.4.2: the corrected analysis fixes its own pools once (correction_pools_path), from the corrected manifest."""
    path = path or pools_path()
    mh = man.get("manifest_hash")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            rec = json.load(fh)
        if rec.get("manifest_hash") != mh or rec.get("plan_hash") != config.v44_plan_hash():
            raise RuntimeError(f"{path} was written for manifest {rec.get('manifest_hash')} / plan {rec.get('plan_hash')}; "
                               f"now manifest {mh} / plan {config.v44_plan_hash()}. The pools are fixed once.")
        return rec
    primary = list(man.get("included_primary", []))
    stress = list(man.get("included_stress", []))
    ds_order, subj_order = order_o2(primary + stress)
    usable = {r["Dataset"]: bool(r["Order_Usable"]) for r in ds_order.to_dict("records")}
    grid = {n: int(man["datasets"][n].get("n_grid_channels") or 0) for n in primary + stress}
    rec = {"created": datetime.now().isoformat(timespec="seconds"), "manifest_hash": mh, "plan_hash": config.v44_plan_hash(),
           "settings_hash": config.get_v44_settings_hash(), "code_release": config.CODE_RELEASE,
           "primary": primary, "stress": stress, "h2_set": [d for d in primary if usable.get(d)],
           "stress_c": [d for d in stress if usable.get(d)], "grid_channels": grid,
           "order_audit": ds_order.to_dict("records")}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, default=str)
    os.replace(tmp, path)
    if ctx is not None:
        save_table(subj_order, "V44_order_audit_subjects", ctx)
    return rec


def pool_tables(ctx, man, pools):
    rows = []
    for name, e in man.get("datasets", {}).items():
        a = e.get("audit") or {}
        rows.append({"Dataset": name, "Role": e.get("role"), "Status": e.get("status"), "Stage": e.get("stage"),
                     "Stratum": e.get("stratum"), "Reason": e.get("reason"), "Stratum_Reason": e.get("stratum_reason"),
                     "Subjects": e.get("n_subjects_included"), "Grid_Channels": e.get("n_grid_channels"),
                     "Trials_Median": e.get("trials_per_subject_median"), "Class_Events_Probe": a.get("class_events"),
                     "Count_Range": "-".join(map(str, a["count_range"])) if a.get("count_range") else None,
                     "Count_OK": a.get("count_ok"), "F1": a.get("F1"), "Duration_Note": a.get("duration_note"),
                     "Duration_OK": a.get("duration_ok"),
                     "H2_Set": name in pools.get("h2_set", []) or name in pools.get("stress_c", [])})
    df = pd.DataFrame(rows)
    save_table(df, "V44_pools", ctx)
    save_table(pd.DataFrame(pools.get("order_audit", [])), "V44_order_audit", ctx)
    env = man.get("env_check", {}).get("rows", [])
    if env:
        save_table(pd.DataFrame(env), "V44_env_check", ctx)
    return df


# =============================================================================================
# L: lock (plan 3.7)
# =============================================================================================
def lock_path():
    return os.path.join(PATHS["logs"], "v44_lock.json")


def check_or_write_lock(man):
    p = lock_path()
    cur = {"manifest_hash": man.get("manifest_hash"), "plan_hash": config.v44_plan_hash(),
           "settings_hash": config.get_v44_settings_hash()}
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            lock = json.load(fh)
        same = all(lock.get(k) == v for k, v in cur.items())
        return same, lock
    lock = {**cur, "started": datetime.now().isoformat(timespec="seconds"),
            "primary": man.get("included_primary", []), "stress": man.get("included_stress", [])}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2)
    return True, lock


# =============================================================================================
# 4.4.2: a declared correction (plan section 10), evaluated next to the locked analysis
# =============================================================================================
LOCKED_TAG = "v4.4.0"


def correction_info(man):
    """The declared corrections the build finished (poolc.CORRECTIONS), or None."""
    done = [c for c in man.get("corrections", []) if c.get("status") == "done"]
    return {"corrections": done, "datasets": [c["dataset"] for c in done]} if done else None


def check_correction(man, corr):
    """Every dataset that is not a declared correction must be exactly the locked build (status, stratum, reason,
    subjects and checkpoint SHA-256 as in reference/v4.4.0/v44_manifest.json: everything the manifest hash covers).
    Returns (ok, rows, reference manifest)."""
    import poolc
    rows = []
    try:
        ref = poolc.locked_reference_manifest()
    except RuntimeError as ex:
        return False, [{"Dataset": "-", "Status": str(ex)}], None
    if ref is None:
        return False, [{"Dataset": "-", "Status": "reference/v4.4.0/v44_manifest.json not found"}], None
    ok = True
    for c in corr["corrections"]:
        decl = poolc.CORRECTIONS.get(c["dataset"], {})
        good = decl.get("locked_manifest") == ref["manifest_hash"] == c.get("locked_manifest")
        ok &= good
        e = man["datasets"].get(c["dataset"], {})
        rows.append({"Dataset": c["dataset"], "Status": (
            f"corrected in {c.get('release')} (declared): locked build {len(c.get('locked_subjects_included') or [])} "
            f"subjects, {c.get('locked_trials')} trials -> {e.get('status')}, {len(e.get('subjects_included') or [])} "
            f"subjects, {e.get('trials')} trials") if good else "a correction that is not declared for the locked manifest"})
    keys = ("status", "stratum", "reason", "subjects_included", "checkpoint_sha256")    # = what the manifest hash covers
    for name in sorted(set(ref["datasets"]) | set(man["datasets"])):
        if name in corr["datasets"]:
            continue
        a, b = ref["datasets"].get(name, {}), man["datasets"].get(name, {})
        if any(a.get(k) != b.get(k) for k in keys):
            ok = False
            rows.append({"Dataset": name, "Status": "DIFFERS from the locked build (only declared corrections may)"})
    return ok, rows, ref


def correction_lock_path():
    return os.path.join(PATHS["logs"], "v44_lock_v442.json")


def correction_pools_path():
    return os.path.join(os.path.dirname(pools_path()), "v44_pools_v442.json")


def _read_json(p):
    try:
        with open(p, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def check_or_write_correction_lock(man, corr, ref):
    """The locked analysis stays locked: results/logs/v44_lock.json must be the lock of the reference manifest. The
    corrected evaluation gets its own lock (results/logs/v44_lock_v442.json), written once for the corrected manifest.
    A draft 4.4.2 that was never released rewrote v44_lock.json and kept the original as v44_lock_locked_v440.json;
    that original is put back."""
    p0 = lock_path()
    lock0 = _read_json(p0)
    if not lock0 or lock0.get("manifest_hash") != ref["manifest_hash"]:
        alt = _read_json(os.path.join(PATHS["logs"], "v44_lock_locked_v440.json"))
        if alt and alt.get("manifest_hash") == ref["manifest_hash"]:
            if lock0:
                with open(os.path.join(PATHS["logs"], "v44_lock_rewritten_by_draft.json"), "w", encoding="utf-8") as fh:
                    json.dump(lock0, fh, indent=2)
            with open(p0, "w", encoding="utf-8") as fh:
                json.dump(alt, fh, indent=2)
            lock0 = alt
        else:
            return False, {"reason": f"{p0} is not the lock of the locked manifest {ref['manifest_hash']}"}
    cur = {"manifest_hash": man.get("manifest_hash"), "plan_hash": config.v44_plan_hash(),
           "settings_hash": config.get_v44_settings_hash(), "locked_manifest": ref["manifest_hash"]}
    p = correction_lock_path()
    lk = _read_json(p)
    if lk is not None:
        return all(lk.get(k) == v for k, v in cur.items()), lk
    lk = {**cur, "started": datetime.now().isoformat(timespec="seconds"), "code_release": config.CODE_RELEASE,
          "corrections": [{k: c.get(k) for k in ("dataset", "release", "reason")} for c in corr["corrections"]],
          "locked_lock": lock0, "primary": man.get("included_primary", []), "stress": man.get("included_stress", [])}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(lk, fh, indent=2)
    return True, lk


def archive_locked_results():
    """Before the corrected analysis overwrites the V44 tables, a copy of the locked analysis' tables, report, figures
    and records goes to results/locked_v440/ (once). Returns the folder."""
    import shutil
    dst_root = os.path.join(PATHS["results"], "locked_v440")
    if os.path.isdir(dst_root):
        return dst_root
    for sub, pattern in (("tables", "V44_"), ("reports", "ProjectEEG_v4.4"), ("figures", "FigP"), ("logs", "v44_")):
        src = os.path.join(PATHS["results"], sub)
        if not os.path.isdir(src):
            continue
        os.makedirs(os.path.join(dst_root, sub), exist_ok=True)
        for f in os.listdir(src):
            if f.startswith(pattern) and os.path.isfile(os.path.join(src, f)) and "v442" not in f:
                shutil.copy2(os.path.join(src, f), os.path.join(dst_root, sub, f))
    return dst_root


def locked_vs_corrected(ctx, tests, pools, corr, ref):
    """The locked tests (reference/v4.4.0/V44_confirmatory_tests.csv) next to the corrected ones, and the corrected
    datasets before and after. Both tables are formatted in the report from these DataFrames."""
    import poolc
    locked = read_csv_safe(os.path.join(poolc.LOCKED_REFERENCE, "V44_confirmatory_tests.csv"))
    cols = ["Hypothesis", "K_Datasets", "N_Subjects", "Datasets", "Estimate_pp", "CI95_Lo", "CI95_Hi", "p_one_sided",
            "Decision", "SESOI_Reading"]
    rows = []
    for tag, df in ((LOCKED_TAG + " (locked)", locked), (config.CODE_RELEASE + " (corrected)", tests)):
        for _, r in df.iterrows():
            rows.append({"Analysis": tag, **{c: r.get(c) for c in cols}})
    cmp_df = pd.DataFrame(rows)
    save_table(cmp_df, "V44_locked_vs_corrected", ctx)
    ref_pools = _read_json(os.path.join(poolc.LOCKED_REFERENCE, "v44_pools.json")) or {}
    drows = []
    for c in corr["corrections"]:
        n = c["dataset"]
        e = ref["datasets"].get(n, {})
        drows.append({"Dataset": n, "Build": LOCKED_TAG + " (locked)", "Status": e.get("status"),
                      "Subjects": len(e.get("subjects_included") or []), "Trials": e.get("trials"),
                      "Subjects_Excluded": ";".join(str(x.get("subject")) for x in e.get("subjects_excluded") or []),
                      "In_H2_Set": n in ref_pools.get("h2_set", []), "Checkpoint_SHA256": e.get("checkpoint_sha256")})
        drows.append({"Dataset": n, "Build": config.CODE_RELEASE + " (corrected)", "Status": c.get("result_status"),
                      "Subjects": len(c.get("subjects_included") or []), "Trials": c.get("trials"),
                      "Subjects_Excluded": ";".join(str(x.get("subject")) for x in c.get("subjects_excluded") or []),
                      "In_H2_Set": n in pools.get("h2_set", []), "Checkpoint_SHA256": c.get("checkpoint_sha256")})
    ds_df = pd.DataFrame(drows)
    save_table(ds_df, "V44_correction_datasets", ctx)
    return cmp_df, ds_df


# =============================================================================================
# E: evaluation units (plan 2)
# =============================================================================================
def unit_plan(pools):
    v = V()
    plan = []
    for ds in pools["primary"]:
        for r in range(int(v["replicates_primary"])):
            plan.append((ds, r, POOL_PRIMARY, ds in pools["h2_set"]))
    for ds in pools["stress"]:
        for r in range(int(v["replicates_stress"])):
            plan.append((ds, r, POOL_STRESS, ds in pools["stress_c"]))
    return plan


def unit_name(ds, r, pool, run_c, corrected=()):
    """dst.unit_name; 4.4.2: a corrected dataset's units get the suffix _v442, so its locked units (and their outputs)
    stay as they were and the corrected ones are computed new."""
    name = dst.unit_name(ds, r, pool, run_c)
    return f"{name}_v442" if ds in corrected else name


def units_e(pools, info=None, corrected=()):
    from dev_evaluation import dev_unit
    deps = dst.deps_h()
    out = []
    for ds, r, pool, run_c in unit_plan(pools):
        name = unit_name(ds, r, pool, run_c, corrected)
        after = [("E", unit_name(ds, 0, pool, run_c, corrected))] if r > 0 else []
        cost = _vol(info, ds) * (7.2 + (2.0 if run_c else 0.0)) + 1.0
        out.append(Unit("E", name, dev_unit, deps, (ds, r, pool, run_c, False, False), after=after, cost=cost))
    return out


def stage_e_collect(ctx, pools, corrected=()):
    from stages import run_unit
    parts = {k: [] for k in TABLES}
    for u in units_e(pools, corrected=corrected):
        print(f"\n [Stage E] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"E / {u.unit}"] = f"{type(e).__name__}: {e}"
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
    s_long = dst.s_long_table(tables["s_v41"], tables["s_new"])
    save_table(s_long, "V44_S_subject_scores", ctx)
    return tables


# =============================================================================================
# T: outcomes, tests, sensitivity (plan 4, 5, 6.5)
# =============================================================================================
def h1_values(s_long, datasets):
    """{dataset: per-subject Δ (pp) of the H1 model, averaged over replicates} (plan 4)."""
    m = V()["tests"]["h1_model"]
    d = s_long[(s_long["Pool"] == POOL_PRIMARY) & (s_long["Model"] == m)].copy() if len(s_long) else s_long
    if len(d) == 0:
        return {}
    d["Delta_pp"] = 100.0 * (d["Fine_Tuned_BAcc"] - d["Zero_Shot_BAcc"])
    sm = d.groupby(["Dataset", "Subject"], sort=False)["Delta_pp"].mean().reset_index()
    return {ds: sm.loc[sm["Dataset"] == ds, "Delta_pp"].to_numpy(float) for ds in datasets if (sm["Dataset"] == ds).any()}


def h2_values(c_df, datasets):
    """{dataset: per-subject C2 (pp) of the H2 model, averaged over the replicates where the subject is included}."""
    m = V()["tests"]["h2_model"]
    if c_df is None or len(c_df) == 0 or "Included" not in c_df.columns:
        return {}
    d = c_df[(c_df["Pool"] == POOL_PRIMARY) & (c_df["Model"] == m) & (c_df["Included"] == True)  # noqa: E712
             & c_df["BAcc_ZS_Static"].notna() & c_df["BAcc_ZS_CTTEA"].notna()].copy()
    if len(d) == 0:
        return {}
    d["C2_pp"] = 100.0 * (d["BAcc_ZS_CTTEA"] - d["BAcc_ZS_Static"])
    sm = d.groupby(["Dataset", "Subject"], sort=False)["C2_pp"].mean().reset_index()
    return {ds: sm.loc[sm["Dataset"] == ds, "C2_pp"].to_numpy(float) for ds in datasets if (sm["Dataset"] == ds).any()}


def development_estimates():
    """The v4.3.1 pool a estimates (reference/v4.3.1/H_contrasts.csv): S1 of the H1 model and C2 of the H2 model."""
    t = V()["tests"]
    con = read_csv_safe(os.path.join(REF_V431, "H_contrasts.csv"))
    out = {"H1": np.nan, "H2": np.nan}
    if len(con):
        a = con[con["Pool"] == "a"]
        r1 = a[(a["Contrast"] == "S1") & (a["Model"] == t["h1_model"])]
        r2 = a[(a["Contrast"] == "C2") & (a["Model"] == t["h2_model"])]
        out["H1"] = float(r1["Estimate_pp"].iloc[0]) if len(r1) else np.nan
        out["H2"] = float(r2["Estimate_pp"].iloc[0]) if len(r2) else np.nan
    return out


def _test_row(code, model, contrast, vals, seed, run_test, not_tested_reason, dev):
    t = V()["tests"]
    names = [d for d, v in vals.items() if len(v)]
    arrays = [np.asarray(vals[d], dtype=np.float64) for d in names]
    row = {"Hypothesis": code, "Model": model, "Contrast": contrast, "K_Datasets": len(arrays),
           "N_Subjects": int(sum(len(a) for a in arrays)), "Datasets": ";".join(names),
           "Alpha_one_sided": float(t["alpha_one_sided"]), "n_flips": int(t["n_flips"]), "flip_seed": int(seed),
           "Development_Estimate_pp": dev}
    if arrays:
        wm = st.weighted_dataset_mean(arrays, "dataset")
        row.update({"Estimate_pp": wm["estimate"], "SE_pp": wm["se"], "CI95_Lo": wm["ci_lo"], "CI95_Hi": wm["ci_hi"],
                    "SESOI_Reading": sesoi_reading(wm["ci_lo"], wm["ci_hi"], float(t["sesoi_pp"])),
                    "Ratio_to_Development": wm["estimate"] / dev if np.isfinite(dev) and dev != 0 else np.nan})
        assert abs(wm["estimate"] - float(np.mean([a.mean() for a in arrays]))) < 1e-9
    else:
        row.update({"Estimate_pp": np.nan, "SE_pp": np.nan, "CI95_Lo": np.nan, "CI95_Hi": np.nan,
                    "SESOI_Reading": "not estimable", "Ratio_to_Development": np.nan})
    if len(arrays) < int(t["min_datasets"]):
        row.update({"p_one_sided": np.nan, "Decision": f"not tested (fewer than {t['min_datasets']} datasets)"})
    elif not run_test:
        row.update({"p_one_sided": np.nan, "Decision": not_tested_reason})
    else:
        sf = st.signflip_test(arrays, "dataset", n_flips=int(t["n_flips"]), seed=int(seed))
        row["p_one_sided"] = sf["p_one_sided"]
        assert abs(sf["T"] - row["Estimate_pp"]) < 1e-9
        row["Decision"] = "rejected" if sf["p_one_sided"] <= float(t["alpha_one_sided"]) else "not rejected"
    return row


def confirmatory_tests(ctx, s_long, c_df, pools):
    t = V()["tests"]
    dev = development_estimates()
    v1 = h1_values(s_long, pools["primary"])
    r1 = _test_row("H1", t["h1_model"], "FT - ZS (pp), protocol S", v1, t["seed_h1"], True, "", dev["H1"])
    h1_rej = r1["Decision"] == "rejected"
    v2 = h2_values(c_df, pools["h2_set"])
    r2 = _test_row("H2", t["h2_model"], "ZS CausalTTEA - ZS static (pp), protocol C", v2, t["seed_h2"], h1_rej,
                   "not tested (H1 not rejected; estimate descriptive)", dev["H2"])
    df = pd.DataFrame([r1, r2])
    # consistency of the decisions with the rules (plan 5)
    assert r1["Decision"] in ("rejected", "not rejected") or r1["Decision"].startswith("not tested")
    if not h1_rej:
        assert not r2["Decision"] in ("rejected", "not rejected")
    save_table(df, "V44_confirmatory_tests", ctx)
    rows = []
    for code, vals in (("H1", v1), ("H2", v2)):
        for d, a in vals.items():
            rows.append({"Hypothesis": code, "Dataset": d, "N": int(len(a)), "Mean_pp": float(np.mean(a)),
                         "SD_pp": float(np.std(a, ddof=1)) if len(a) > 1 else np.nan,
                         "Share_Gain_GT_2pp": float(np.mean(a > 2.0)), "Share_Loss_GT_2pp": float(np.mean(a < -2.0))})
    save_table(pd.DataFrame(rows), "V44_test_datasets", ctx)
    return df


def sensitivity(ctx, s_long, c_df, pools):
    """Plan 6.5: subject-weighted mean, without the 11-grid-channel datasets, leave one dataset out (estimates only)."""
    grid = pools.get("grid_channels", {})
    rows = []
    for code, vals in (("H1", h1_values(s_long, pools["primary"])), ("H2", h2_values(c_df, pools["h2_set"]))):
        names = [d for d, v in vals.items() if len(v)]

        def _row(label, use, weights="dataset"):
            arrays = [np.asarray(vals[d], float) for d in use]
            if not arrays:
                return {"Hypothesis": code, "Analysis": label, "K": 0, "N": 0}
            wm = st.weighted_dataset_mean(arrays, weights)
            return {"Hypothesis": code, "Analysis": label, "K": wm["k"], "N": wm["n"], "Datasets": ";".join(use),
                    "Estimate_pp": wm["estimate"], "CI95_Lo": wm["ci_lo"], "CI95_Hi": wm["ci_hi"]}
        rows.append(_row("primary: mean of dataset means", names))
        rows.append(_row("subject-weighted mean", names, "subject"))
        rows.append(_row("without the datasets with 11 grid channels", [d for d in names if int(grid.get(d, 21)) > 11]))
        for d in names:
            rows.append(_row(f"without {d}", [x for x in names if x != d]))
    df = pd.DataFrame(rows)
    save_table(df, "V44_sensitivity", ctx)
    return df


def descriptive(ctx, s_long, c_df, pools):
    """Plan 6.1-6.4 and 6.8 with the v4.3 analysis code (pools c and s)."""
    return dst.analyses(ctx, s_long, c_df, None, pools,
                        pool_sets=((POOL_PRIMARY, pools["primary"]), (POOL_STRESS, pools["stress"])),
                        c_sets=((POOL_PRIMARY, pools["h2_set"]), (POOL_STRESS, pools["stress_c"])), prefix="V44")


def development_comparison(ctx):
    """Plan 6.7: pool c next to the v4.3.1 pool a estimates for every contrast both have."""
    ref = read_csv_safe(os.path.join(REF_V431, "H_contrasts.csv"))
    now = load_table("V44_contrasts")
    if len(ref) == 0 or len(now) == 0:
        return pd.DataFrame()
    a = ref[ref["Pool"] == "a"][["Contrast", "Model", "Quantity", "K", "N", "Estimate_pp", "CI_Lo", "CI_Hi"]]
    c = now[now["Pool"] == POOL_PRIMARY][["Contrast", "Model", "Quantity", "K", "N", "Estimate_pp", "CI_Lo", "CI_Hi"]]
    mg = a.merge(c, on=["Contrast", "Model", "Quantity"], suffixes=("_Dev", "_PoolC"))
    mg["Ratio_PoolC_to_Dev"] = mg["Estimate_pp_PoolC"] / mg["Estimate_pp_Dev"]
    save_table(mg, "V44_development_comparison", ctx)
    return mg


# =============================================================================================
# Smoke test: a manifest of stand-in pool c datasets (development checkpoints; results_smoke/ only)
# =============================================================================================
def smoke_manifest(primary, stress):
    import poolc
    from data_io import _find_dataset_checkpoint
    man = poolc.init_manifest()
    man["env_check"] = {"status": "not run (smoke test)", "rows": []}
    man["environment"] = {"note": "smoke test: stand-in pool c from development checkpoints"}
    for names, stratum in ((primary, "primary"), (stress, "stress")):
        for name in names:
            path, ch = _find_dataset_checkpoint(name, poolc.ds_cfg(name))
            if path is None:
                man["datasets"][name] = {"status": "excluded", "stage": "smoke", "reason": "checkpoint not found"}
                continue
            man["datasets"][name] = {"status": "included", "stratum": stratum, "role": stratum, "stage": "smoke stand-in",
                                     "reason": "smoke test stand-in", "stratum_reason": "smoke test stand-in",
                                     "n_grid_channels": len(poolc.grid_channels(ch)), "checkpoint": os.path.basename(path),
                                     "checkpoint_sha256": poolc._sha256(path)}
    poolc.write_manifest(man)
    return man
