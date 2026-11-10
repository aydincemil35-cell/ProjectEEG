"""
ProjectEEG v4.2 - analysis stages (development stages of v4.1; the v4.2 held-out stages V and G are in confirmatory.py).

Every stage reads its inputs from the data checkpoints or from tables written by earlier stages, and writes its
outputs as CSV files under results/tables/. Long stages are split into units (one dataset, one transfer pair, ...).
A finished unit leaves a marker in results/logs/stage_markers/ that records the config hash and a hash of the code
it depends on. If a run is interrupted, re-running the same command skips finished units whose marker still
matches (use --fresh to start from scratch). With --workers N > 1 the units of all long stages are computed first
by N worker processes (results identical to a sequential run: every unit seeds itself), then the stages collect
their outputs from the markers.

Stage list (plain names; see docs/METHODS.md and docs/ANALYSIS_PLAN.md):
  A    data inventory (file headers only)
  B    within-dataset cross-subject benchmark on the 7 datasets (5 models)        [long]
  B-1  random-effects meta-analysis (DL + HKSJ, Holm m=5)  -- PRIMARY ANALYSIS
       + 95% prediction interval and smallest-effect-of-interest reading (secondary)
  B-2  ">2 pp loss" audit against an exact discordant-trial null
  B-3  subject-level random-intercept model (REML, Satterthwaite) + null calibration   [sensitivity]
  B-4  multiplicity sensitivity (correlation-aware minP; serial gatekeeping)            [sensitivity]
  B-5  secondary metrics: ROC-AUC and Brier score (threshold vs discrimination)         [secondary]
  B-6  moderators of the calibration gain (calibration-trial covariates)                [exploratory]
  C-1  repeated cross-validation (new subject partitions and seeds)                     [long]
  C-2  baselines and component ablations                                                 [long]
  C-3  exploratory adaptation variants computed inside Stage B
  D    calibration-budget curve (10-120 trials, fixed evaluation tail)                  [long]
  E    cross-dataset transfer: controls (E-1), clustered analysis (E-2), regime split
       and exploratory gating (E-3)                                                     [long]
  E-4  PhysionetMI preprocessing control                                                [long]
  R    reproducibility check: one dataset recomputed with the weight cache off
  F    held-out datasets (only with --run-heldout)
"""
import os
import sys
import json
import time
import inspect
import hashlib
import traceback
from collections import OrderedDict
from datetime import datetime

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from config import (
    CONFIG, PATHS, RUNTIME, VERSION, get_config_hash, code_file_hashes, set_global_seed, logger,
    M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3, PRIMARY_MODELS, PHYSIONET_ANOMALOUS_SUBJECTS,
    SCEN_CORE5, SCEN_ALL7, SCEN_NO_LIU, SCEN_NO_SHIN, EXPECTED_SUBJECT_COUNTS,
)
import stats as st

CORE_MODULES = ("config.py", "data_io.py", "models.py", "evaluation.py", "stats.py")
SCEN_CORE5_PHYS_CLEAN = "Core-5, PhysionetMI without 6 recording-anomaly subjects"


# =============================================================================================
# Run context, units and markers
# =============================================================================================
class RunContext:
    def __init__(self, fresh=False, run_id=None):
        self.config_hash = get_config_hash()
        self.core_code_hash = hashlib.sha256(json.dumps(code_file_hashes(list(CORE_MODULES)), sort_keys=True).encode()).hexdigest()[:12]
        self.fresh = fresh
        self.run_id = run_id or f"{datetime.now().strftime('%Y%m%dT%H%M%S')}-{os.getpid()}"
        self.unit_log = []          # one dict per unit
        self.failures = OrderedDict()
        self.parallel_failed = {}   # (stage, unit) -> (error, retryable) from the parallel phase
        os.makedirs(PATHS["markers"], exist_ok=True)

    def unit_key(self, stage, unit, fn_objs):
        src = []
        for obj in fn_objs:
            try:
                src.append(inspect.getsource(obj).replace("\r\n", "\n"))
            except Exception:
                src.append(repr(obj))
        payload = {"stage": stage, "unit": unit, "config": self.config_hash, "core": self.core_code_hash,
                   "fn": hashlib.sha256("||".join(src).encode()).hexdigest()[:16], "version": VERSION}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def _safe(name):
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in str(name))


def _cache_stats():
    try:
        import models
        return dict(models.MODEL_CACHE_STATS)
    except Exception:
        return {}


def _file_name(path):
    """Last part of a path written on any system (a marker written on Windows holds backslashes)."""
    return [p for p in str(path).replace("\\", "/").split("/") if p][-1]


def resolve_marker_files(m):
    """{table: path} for the outputs a marker lists, or (None, reason). Release 4.4.3: a marker written before 4.4.3
    holds absolute paths, which no longer exist after the project folder is moved (the 2026-11-08 run recomputed every
    unit for this reason). A path that does not exist is looked up by its file name in results/tables/subject_level,
    where every unit writes its outputs. The marker itself is not changed."""
    files, moved, missing = {}, 0, []
    for name, path in (m.get("files") or {}).items():
        if os.path.exists(path):
            files[name] = path
            continue
        alt = os.path.join(PATHS["subject_tables"], m.get("file_names", {}).get(name) or _file_name(path))
        if os.path.exists(alt):
            files[name] = alt
            moved += 1
        else:
            missing.append(_file_name(path))
    if missing:
        return None, f"outputs missing: {len(missing)} of {len(m.get('files') or {})} files (first: {missing[0]})"
    return files, ("outputs found by file name in results/tables/subject_level (marker written in another folder)"
                   if moved else "")


def marker_state(ctx, stage, unit, fn_objs, key=None):
    """(state, marker, files, reason) of a unit's marker. state: 'match' (outputs can be reloaded), 'absent',
    'fresh' (--fresh), 'key differs', 'outputs missing' or 'unreadable'."""
    key = key or ctx.unit_key(stage, unit, list(fn_objs))
    path = os.path.join(PATHS["markers"], f"{_safe(stage)}__{_safe(unit)}.json")
    if not os.path.exists(path):
        return "absent", None, None, "no marker (not computed before)"
    if ctx.fresh:
        return "fresh", None, None, "--fresh"
    try:
        with open(path, "r", encoding="utf-8") as fh:
            m = json.load(fh)
    except Exception as e:
        return "unreadable", None, None, f"marker unreadable ({type(e).__name__})"
    if m.get("key") != key:
        diff = [what for what, mine in (("config", ctx.config_hash),) if m.get("config_hash") not in (None, mine)]
        return "key differs", m, None, ("marker key differs: " + (", ".join(diff) + " hash changed" if diff else
                                                                    "the code of the unit, the core modules or the version changed"))
    files, why = resolve_marker_files(m)
    if files is None:
        return "outputs missing", m, None, why
    return "match", m, files, why


def run_unit(ctx, stage, unit, fn, fn_objs, *args, **kwargs):
    """Runs fn(*args, **kwargs) -> {table_name: DataFrame}, or reloads its saved output if a matching
    marker exists. Outputs go to results/tables/subject_level/<stage>__<unit>__<table>.csv. The reason a unit is
    computed rather than reloaded goes to the 'Reason' column of logs/unit_timings.csv (release 4.4.3)."""
    key = ctx.unit_key(stage, unit, list(fn_objs) + [fn])
    marker = os.path.join(PATHS["markers"], f"{_safe(stage)}__{_safe(unit)}.json")
    state, m, files, why = marker_state(ctx, stage, unit, None, key=key)
    if state == "match":
        out = {name: read_csv_safe(path) for name, path in files.items()}
        this_run = m.get("run_id") == ctx.run_id
        if not this_run:
            print(f" [resume] {stage} / {unit}: finished earlier ({m.get('seconds', 0.0) / 60.0:.1f} min), outputs reloaded"
                  + (f" ({why})" if why else ""))
        ctx.unit_log.append({"Stage": stage, "Unit": unit, "Status": "computed (worker)" if this_run else "reloaded",
                             "Seconds": float(m.get("seconds", np.nan)) if this_run else 0.0,
                             "Original_Seconds": m.get("seconds", np.nan),
                             "EEGNet_Trained": m.get("model_cache", {}).get("trained", np.nan) if this_run else 0,
                             "EEGNet_Reused": m.get("model_cache", {}).get("hits", np.nan) if this_run else 0,
                             "EEGNet_Train_Seconds": m.get("model_cache", {}).get("seconds_trained", np.nan) if this_run else 0.0,
                             "EEGNet_Seconds_Saved": m.get("model_cache", {}).get("seconds_saved", np.nan) if this_run else 0.0,
                             "Reason": m.get("computed_because", "") if this_run else why})
        return out
    if state in ("key differs", "outputs missing", "unreadable"):
        print(f" [recompute] {stage} / {unit}: a marker exists but cannot be used - {why}")
    if (stage, unit) in ctx.parallel_failed:
        err, retryable = ctx.parallel_failed[(stage, unit)]
        if not retryable:
            raise RuntimeError(f"failed in the parallel phase (see logs/units/{_safe(stage)}__{_safe(unit)}.log): {err}")
        print(f" [retry] {stage} / {unit}: failed in the parallel phase ({err}); running it again in the main process")
    before = _cache_stats()
    t0 = time.perf_counter()
    out = fn(*args, **kwargs)
    secs = time.perf_counter() - t0
    after = _cache_stats()
    delta = {k: after.get(k, 0) - before.get(k, 0) for k in after}
    files = {}
    os.makedirs(PATHS["subject_tables"], exist_ok=True)
    for name, df in out.items():
        path = os.path.join(PATHS["subject_tables"], f"{_safe(stage)}__{_safe(unit)}__{_safe(name)}.csv")
        df.to_csv(path, index=False)
        files[name] = path
    tmp = f"{marker}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"key": key, "files": files, "file_names": {n: os.path.basename(p) for n, p in files.items()},
                   "seconds": secs, "finished": datetime.now().isoformat(timespec="seconds"),
                   "config_hash": ctx.config_hash, "run_id": ctx.run_id, "model_cache": delta,
                   "process": "worker" if RUNTIME.get("in_worker") else "main", "computed_because": why}, fh, indent=2)
    os.replace(tmp, marker)
    ctx.unit_log.append({"Stage": stage, "Unit": unit, "Status": "computed", "Seconds": secs, "Original_Seconds": secs,
                         "EEGNet_Trained": delta.get("trained", 0), "EEGNet_Reused": delta.get("hits", 0),
                         "EEGNet_Train_Seconds": delta.get("seconds_trained", 0.0), "EEGNet_Seconds_Saved": delta.get("seconds_saved", 0.0),
                         "Reason": why})
    return out


def save_table(df, name, ctx=None):
    os.makedirs(PATHS["tables"], exist_ok=True)
    df = df.copy()
    if ctx is not None and len(df) > 0:
        df["Config_Hash"] = ctx.config_hash
    path = os.path.join(PATHS["tables"], f"{name}.csv")
    df.to_csv(path, index=False)
    return path


def read_csv_safe(path):
    """pd.read_csv that returns an empty DataFrame for a missing or empty file."""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def load_table(name):
    return read_csv_safe(os.path.join(PATHS["tables"], f"{name}.csv"))


def scenario_map(datasets):
    """Pre-specified scenarios (same definitions as v3.5). Core-5 = all datasets except Liu2024 and Shin2017A."""
    all_ds = sorted(list(datasets))
    core5 = [d for d in all_ds if d not in ("Liu2024", "Shin2017A")]
    out = OrderedDict()
    out[SCEN_CORE5] = core5
    out[SCEN_ALL7] = all_ds
    out[SCEN_NO_LIU] = [d for d in all_ds if d != "Liu2024"]
    out[SCEN_NO_SHIN] = [d for d in all_ds if d != "Shin2017A"]
    for d in core5:
        out[f"Core-5 without {d}"] = [x for x in core5 if x != d]
    for d in core5:
        out[f"All-7 without {d}"] = [x for x in all_ds if x != d]
    return out


def boot_n():
    return int(CONFIG["STATS"].get("stage_bootstrap_resamples", 5000))


def _bacc(y, p):
    from sklearn.metrics import balanced_accuracy_score
    return float(balanced_accuracy_score(y, np.argmax(p, axis=1)))


def _prepare_dataset(ds_name):
    """Loads one dataset, applies CAR and returns (X_car, y, int groups, channel names, covariance cache). The cache
    key is the same as in Stage B, so the band-pass filtering is done once per dataset."""
    from data_io import load_dataset, ensure_microvolt_scale
    from evaluation import prepare_global_covariance_cache
    X_raw, y, groups, ch_names, _ = load_dataset(ds_name)
    X = ensure_microvolt_scale(X_raw)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X = X - np.mean(X, axis=1, keepdims=True)
    cov_cache = prepare_global_covariance_cache(X, y, groups, use_ea=CONFIG["ABLATION"].get("use_ea", True),
                                                dataset_name=ds_name, ch_names=ch_names)
    return X, np.asarray(y), np.asarray(groups), ch_names, cov_cache


def _subject_split(y, test_idx, test_groups, sub):
    from evaluation import split_subject_trials
    sub_gidx = test_idx[test_groups == sub]
    y_sub = y[sub_gidx]
    if len(sub_gidx) < 5:
        return None
    _, y_tune, _, y_eval, tune_gidx, eval_gidx = split_subject_trials(np.zeros(len(sub_gidx)), y_sub, idx_sub=sub_gidx)
    if len(y_eval) == 0 or len(np.unique(y_tune)) < 2:
        return None
    return y_tune, y_eval, tune_gidx, eval_gidx


# =============================================================================================
# Unit registry (used by the stages and by the parallel scheduler)
# =============================================================================================
class Unit:
    def __init__(self, stage, unit, fn, deps, args, after=(), cost=1.0):
        self.stage, self.unit, self.fn, self.deps, self.args = stage, unit, fn, list(deps), tuple(args)
        self.after, self.cost = list(after), float(cost)

    @property
    def key(self):
        return (self.stage, self.unit)


def _size(info, ds, default=(2000, 20, 560)):
    r = info.get(ds) if info else None
    return (float(r[0]), float(r[1]), float(r[2])) if r else tuple(float(v) for v in default)


def _vol(info, ds, samples=None):
    n, ch, t = _size(info, ds)
    return n * ch * (t if samples is None else samples) / 1e6


def units_b(info=None):
    return [Unit("B", ds, _stage_b_unit, deps_b(), (ds,), cost=7.2 * _vol(info, ds) + 1.0) for ds in CONFIG["ACTIVE_DATASETS"]]


def units_c1(info=None):
    rc = CONFIG["STAGES"]["repeated_cv"]
    return [Unit("C1", f"{ds}_rep{r + 1}", _stage_c1_unit, deps_b() + [_stage_c1_unit], (ds, r), cost=7.2 * _vol(info, ds) + 1.0)
            for ds in rc["datasets"] if ds in CONFIG["DATASETS"] for r in range(len(rc["replicates"]))]


def units_c2(info=None):
    return [Unit("C2", ds, _stage_c2_unit, deps_c2(), (ds,), after=[("B", ds)], cost=20.0 * _vol(info, ds) + 1.0)
            for ds in CONFIG["STAGES"]["ablation_datasets"] if ds in CONFIG["DATASETS"]]


def units_d(info=None):
    budgets = list(CONFIG["STAGES"]["extended_calibration_budgets"])
    offset = int(CONFIG["STAGES"]["extended_fixed_eval_offset"])
    return [Unit("D", ds, _stage_d_unit, deps_d(), (ds, budgets, offset), after=[("B", ds)], cost=1.5 * _vol(info, ds) + 1.0)
            for ds in CONFIG["STAGES"]["extended_curve_datasets"]]


def _pair_unit_name(src, tgt):
    return f"{src}_to_{tgt}"


def units_e(info=None):
    out = []
    for src, tgt in [tuple(p) for p in CONFIG["CROSS_DATASET"]["pairs"]]:
        n_src = sum(_size(info, s)[0] for s in src.split("+"))
        ch = min(_size(info, s)[1] for s in src.split("+") + [tgt])
        out.append(Unit("E", _pair_unit_name(src, tgt), _stage_e_unit, deps_e(), (src, tgt), cost=2.8 * n_src * ch * 400 / 1e6 + 1.0))
    return out


def units_e4(info=None):
    out = []
    pairs = {_pair_unit_name(*tuple(p)) for p in CONFIG["CROSS_DATASET"]["pairs"]}
    n_src = _size(info, "PhysionetMI")[0]
    for mode in E4_CONDITIONS:
        for tgt in ("Cho2017", "BNCI2014_001"):
            ch = min(21.0, _size(info, tgt)[1])
            same_as_e = mode == "filter_only" and _pair_unit_name("PhysionetMI", tgt) in pairs
            after = [("E", _pair_unit_name("PhysionetMI", tgt))] if same_as_e else []
            cost = (0.3 if same_as_e else 2.8) * n_src * ch * 400 / 1e6 + 1.0
            out.append(Unit("E4", f"{mode}_to_{tgt}", _stage_e4_unit, deps_e4(), (mode, tgt), after=after, cost=cost))
    return out


def units_r(info=None):
    ds = "BNCI2014_001"
    if ds not in CONFIG["ACTIVE_DATASETS"]:
        return []
    return [Unit("R", ds, _stage_r_unit, deps_b() + [_stage_r_unit], (ds,), after=[("B", ds)], cost=7.2 * _vol(info, ds) + 1.0)]


def units_f(info=None):
    return [Unit("F", ds, _stage_f_unit, deps_b() + [_stage_f_unit], (ds,), cost=10.0) for ds in CONFIG["HELDOUT_DATASETS"]]


UNIT_BUILDERS = OrderedDict([("B", units_b), ("C1", units_c1), ("C2", units_c2), ("D", units_d), ("E", units_e),
                             ("E4", units_e4), ("R", units_r), ("F", units_f)])


def size_info_from_inventory(inv):
    """{dataset: (trials, channels, samples)} from the Stage A table (used only to order and time the units)."""
    out = {}
    if inv is None or len(inv) == 0:
        return out
    for r in inv.to_dict("records"):
        if r.get("Status") == "ok" and r.get("Role") == "benchmark":
            out[r["Dataset"]] = (r["Trials"], r["Channels"], r["Samples"])
    return out


# =============================================================================================
# Stage A: data inventory
# =============================================================================================
def stage_a_inventory(ctx):
    from data_io import data_inventory
    rows = data_inventory(include_controls=True)
    df = pd.DataFrame(rows)
    save_table(df, "A_data_inventory", ctx)
    return df


# =============================================================================================
# Stage B: within-dataset benchmark
# =============================================================================================
def deps_b():
    import evaluation as ev
    return [ev.evaluate_cross_subject, ev.summarize_dataset_scores, ev.fit_classical_model, ev._tune_lda_head,
            ev.classical_target_features, ev.classical_subject_probas, ev.fit_deep_model, ev._tune_deep_head,
            ev.deep_subject_probas, ev.prepare_global_covariance_cache, ev.swapped_same_fold_proba, ev.RhoGatedLDA,
            ev.calibration_loo_arm_choice, ev._score_row, ev.optimize_ensemble_weights_inner_cv, ev.fold_partition,
            ev.calibration_lateralization]


def _stage_b_unit(dataset_name):
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    X, y, groups, ch_names, _ = load_dataset(dataset_name)
    res = evaluate_cross_subject(X, y, groups, dataset_name=dataset_name, ch_names=ch_names, collect_variants=True)
    if not res:
        raise RuntimeError(f"{dataset_name}: evaluation returned no results (too few subjects?)")
    summ = pd.DataFrame(res["summary_rows"])
    summ["Eval_Minutes"] = res["timing"]["cv_wall_sec"] / 60.0
    return {"subject_scores": res["df"], "summary": summ, "variants": res["variants_df"],
            "hyperparams": res["hyperparams_df"], "train_curves": res["curves_df"]}


def stage_b_benchmark(ctx):
    subj, summ, var, hp, cur = [], [], [], [], []
    for u in units_b():
        print(f"\n [Stage B] {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"B / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            continue
        subj.append(out["subject_scores"])
        summ.append(out["summary"])
        for lst, k in ((var, "variants"), (hp, "hyperparams"), (cur, "train_curves")):
            if k in out and len(out[k]):
                lst.append(out[k])
    cat = (lambda L: pd.concat(L, ignore_index=True) if L else pd.DataFrame())
    df_subj, df_summ, df_var = cat(subj), cat(summ), cat(var)
    save_table(df_summ, "B_master_summary", ctx)
    save_table(df_subj, "B_subject_scores_all", ctx)
    save_table(df_var, "C3_variant_subject_scores", ctx)
    save_table(cat(hp), "B_fold_hyperparameters", ctx)
    curves = cat(cur)
    save_table(curves, "B_eegnet_training_curves", ctx)
    save_table(summarize_training_curves(curves), "B_eegnet_convergence", ctx)
    return df_subj, df_summ, df_var


def summarize_training_curves(curves):
    """Convergence diagnostic per dataset and network type (outer / inner): loss in the last epoch relative to the
    first, and the relative decrease over the last three epochs (still decreasing = possibly under-trained)."""
    if curves is None or len(curves) == 0:
        return pd.DataFrame()
    rows = []
    for (ds, net), g in curves.groupby(["Dataset", "Network"], sort=False):
        per_fold = []
        for _, gf in g.groupby("Fold"):
            loss = gf.sort_values("Epoch")["Loss"].to_numpy(dtype=np.float64)
            if len(loss) < 2:
                continue
            k = min(3, len(loss) - 1)
            per_fold.append((loss[-1] / max(loss[0], 1e-12), (loss[-1 - k] - loss[-1]) / max(abs(loss[-1 - k]), 1e-12) * 100.0, len(loss)))
        if per_fold:
            arr = np.array(per_fold)
            rows.append({"Dataset": ds, "Network": net, "N_Folds": len(per_fold), "Epochs": int(arr[:, 2].max()),
                         "Last_Over_First_Loss": float(arr[:, 0].mean()),
                         "Pct_Decrease_Last3_Epochs": float(arr[:, 1].mean())})
    return pd.DataFrame(rows)


def load_stage_b():
    return load_table("B_subject_scores_all"), load_table("B_master_summary"), load_table("C3_variant_subject_scores")


# =============================================================================================
# B-1: meta-analysis (PRIMARY) + prediction interval + SESOI reading (secondary)
# =============================================================================================
def sesoi_reading(lo, hi, sesoi):
    """Plain reading of a 95% CI against the smallest effect size of interest (pp). Secondary; the decision rule
    of B-1 stays the Holm-adjusted HKSJ p."""
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return "not estimable"
    if lo >= sesoi:
        return f"gain of at least {sesoi:g} pp"
    if lo > 0 and hi < sesoi:
        return f"gain, smaller than {sesoi:g} pp"
    if lo > 0:
        return "gain, size unclear"
    if hi <= -sesoi:
        return f"loss of at least {sesoi:g} pp"
    if hi < 0 and lo > -sesoi:
        return f"loss, smaller than {sesoi:g} pp"
    if hi < 0:
        return "loss, size unclear"
    if lo > -sesoi and hi < sesoi:
        return f"no effect as large as {sesoi:g} pp (equivalence)"
    return "inconclusive"


def _physionet_clean_rows(df_subj):
    """Per-model PhysionetMI summary rows without the 6 subjects with known recording anomalies (sensitivity)."""
    if df_subj is None or len(df_subj) == 0:
        return pd.DataFrame()
    g = df_subj[(df_subj["Dataset"] == "PhysionetMI") & (~df_subj["Subject"].isin(PHYSIONET_ANOMALOUS_SUBJECTS))]
    rows = []
    for m, gm in g.groupby("Model", sort=False):
        d = (gm["Fine_Tuned_BAcc"] - gm["Zero_Shot_BAcc"]).to_numpy() * 100.0
        u = (gm["Fine_Tuned_BAcc"] - gm["Swapped_BAcc"]).to_numpy() * 100.0
        rows.append({"Dataset": "PhysionetMI", "Model": m, "N_Subjects": int(len(gm)),
                     "ZS_BAcc_Mean": float(gm["Zero_Shot_BAcc"].mean() * 100.0), "FT_BAcc_Mean": float(gm["Fine_Tuned_BAcc"].mean() * 100.0),
                     "Delta_Mean_pp": float(d.mean()), "Delta_SD": float(d.std(ddof=1)) if len(d) > 1 else 0.0,
                     "U_Mean_pp": float(u.mean()), "U_SD": float(u.std(ddof=1)) if len(u) > 1 else 0.0})
    return pd.DataFrame(rows)


def stage_b1_meta(ctx, master_df, df_subj=None):
    if master_df is None or len(master_df) == 0:
        return pd.DataFrame()
    scen = scenario_map(master_df["Dataset"].unique())
    sources = [(label, ds_list, master_df) for label, ds_list in scen.items()]
    clean = _physionet_clean_rows(df_subj)
    if len(clean) and "PhysionetMI" in scen[SCEN_CORE5]:
        alt = pd.concat([master_df[master_df["Dataset"] != "PhysionetMI"], clean], ignore_index=True)
        sources.append((SCEN_CORE5_PHYS_CLEAN, scen[SCEN_CORE5], alt))
    sesoi = float(CONFIG["STATS"].get("sesoi_pp", 2.0))
    rows = []
    for scen_label, ds_list, src_df in sources:
        sub_df = src_df[src_df["Dataset"].isin(ds_list)]
        for m_name in PRIMARY_MODELS:
            m_df = sub_df[sub_df["Model"] == m_name]
            if len(m_df) < 2:
                continue
            n_vec = np.maximum(m_df["N_Subjects"].to_numpy(dtype=np.float64), 1.0)
            ses = np.maximum(m_df["Delta_SD"].to_numpy(dtype=np.float64) / np.sqrt(n_vec), 1e-4)
            meta_d = st.dersimonian_laird_meta(m_df["Delta_Mean_pp"].to_numpy(dtype=np.float64), ses)
            u_ses = np.maximum(m_df["U_SD"].to_numpy(dtype=np.float64) / np.sqrt(n_vec), 1e-4)
            meta_u = st.dersimonian_laird_meta(m_df["U_Mean_pp"].to_numpy(dtype=np.float64), u_ses)
            pi_lo, pi_hi = st.prediction_interval(meta_d["pooled"], meta_d.get("se_dl", np.nan), meta_d["tau2"], len(m_df))
            rows.append({
                "Scenario": scen_label, "k_Datasets": int(len(m_df)), "Total_N": int(m_df["N_Subjects"].sum()),
                "Datasets": ";".join(sorted(m_df["Dataset"])), "Model": m_name,
                "ZS_Weighted_Mean": float(np.average(m_df["ZS_BAcc_Mean"], weights=m_df["N_Subjects"])),
                "FT_Weighted_Mean": float(np.average(m_df["FT_BAcc_Mean"], weights=m_df["N_Subjects"])),
                "Meta_Delta_pp": meta_d["pooled"], "DL_CI_Lo": meta_d["ci_lo"], "DL_CI_Hi": meta_d["ci_hi"], "DL_p": meta_d["p_val"],
                "HKSJ_CI_Lo": meta_d["hksj_ci_lo"], "HKSJ_CI_Hi": meta_d["hksj_ci_hi"], "HKSJ_p": meta_d["hksj_p_val"],
                "I2_pct": meta_d["I2"], "Tau2": meta_d["tau2"], "PI_Lo": pi_lo, "PI_Hi": pi_hi,
                "SESOI_pp": sesoi, "SESOI_Reading": sesoi_reading(meta_d["hksj_ci_lo"], meta_d["hksj_ci_hi"], sesoi),
                "Meta_U_pp": meta_u["pooled"], "U_HKSJ_CI_Lo": meta_u["hksj_ci_lo"], "U_HKSJ_CI_Hi": meta_u["hksj_ci_hi"],
                "U_HKSJ_p": meta_u["hksj_p_val"],
            })
    df = pd.DataFrame(rows)
    if len(df):
        df["DL_Holm_p"] = 1.0
        df["HKSJ_Holm_p"] = 1.0
        for _, grp in df.groupby("Scenario", sort=False):
            df.loc[grp.index, "DL_Holm_p"] = st.holm_bonferroni_adjust(grp["DL_p"].tolist())
            df.loc[grp.index, "HKSJ_Holm_p"] = st.holm_bonferroni_adjust(grp["HKSJ_p"].tolist())
        df["Primary_Scenario"] = df["Scenario"] == SCEN_CORE5
        df["Significant_After_Holm"] = df["HKSJ_Holm_p"] < float(CONFIG["STATS"]["alpha"])
    save_table(df, "B1_meta_analysis", ctx)
    return df


# =============================================================================================
# B-5: secondary metrics (ROC-AUC and Brier score)
# =============================================================================================
def stage_b5_secondary(ctx, master_df):
    """Random-effects pooling (same DL + HKSJ as B-1) of the change in ROC-AUC (pp) and in Brier score (x100) from
    zero-shot to fine-tuned. AUC does not depend on the decision threshold, so a BAcc gain with an AUC change near
    0 means the gain comes from re-centring the threshold, not from better class separation. Secondary; no
    multiplicity adjustment is claimed."""
    if master_df is None or len(master_df) == 0 or "Delta_AUC_Mean_pp" not in master_df.columns:
        return pd.DataFrame()
    scen = scenario_map(master_df["Dataset"].unique())
    rows = []
    for scen_label in (SCEN_CORE5, SCEN_ALL7):
        sub = master_df[master_df["Dataset"].isin(scen[scen_label])]
        for m_name in PRIMARY_MODELS:
            g = sub[sub["Model"] == m_name]
            if len(g) < 2:
                continue
            n = np.maximum(g["N_Subjects"].to_numpy(dtype=np.float64), 1.0)
            row = {"Scenario": scen_label, "Model": m_name, "k_Datasets": int(len(g)), "Total_N": int(g["N_Subjects"].sum())}
            for metric, mcol, sdcol in (("BAcc", "Delta_Mean_pp", "Delta_SD"), ("AUC", "Delta_AUC_Mean_pp", "Delta_AUC_SD"),
                                        ("Brier", "Delta_Brier_x100", "Delta_Brier_SD")):
                ses = np.maximum(g[sdcol].to_numpy(dtype=np.float64) / np.sqrt(n), 1e-4)
                r = st.dersimonian_laird_meta(g[mcol].to_numpy(dtype=np.float64), ses)
                row.update({f"{metric}_Delta": r["pooled"], f"{metric}_CI_Lo": r["hksj_ci_lo"], f"{metric}_CI_Hi": r["hksj_ci_hi"],
                            f"{metric}_p": r["hksj_p_val"]})
            rows.append(row)
    df = pd.DataFrame(rows)
    save_table(df, "B5_secondary_metrics", ctx)
    return df


# =============================================================================================
# B-6: moderators of the calibration gain (exploratory)
# =============================================================================================
def stage_b6_moderators(ctx, df_subj):
    """Within-dataset Spearman correlation between a subject's calibration gain Δ and two covariates measured on the
    20 calibration trials only (zero-shot accuracy on those trials; mu lateralisation contrast). Because the
    covariates use different trials from Δ, they share no measurement noise with it (no regression-to-the-mean
    artefact). Correlations are pooled over datasets with Fisher's z and DL + HKSJ. Exploratory."""
    from scipy.stats import spearmanr
    if df_subj is None or len(df_subj) == 0 or "ZS_Calib_BAcc" not in df_subj.columns:
        return pd.DataFrame()
    cfg = CONFIG["STATS"].get("moderators", {})
    min_n = int(cfg.get("min_subjects", 8))
    scen = scenario_map(df_subj["Dataset"].unique())
    ds_keep = scen.get(cfg.get("scenario", SCEN_ALL7), list(df_subj["Dataset"].unique()))
    df = df_subj[df_subj["Model"].isin(PRIMARY_MODELS) & df_subj["Dataset"].isin(ds_keep)].copy()
    df["Delta_pp"] = (df["Fine_Tuned_BAcc"] - df["Zero_Shot_BAcc"]) * 100.0
    rows, per_ds = [], []
    for cov_col, label in (("ZS_Calib_BAcc", "zero-shot accuracy on the calibration trials"),
                           ("Mu_Lat_dB_Calib", "mu lateralisation contrast on the calibration trials")):
        for m_name in PRIMARY_MODELS:
            zs, ses, n_tot = [], [], 0
            for ds, g in df[df["Model"] == m_name].groupby("Dataset", sort=True):
                g = g[[cov_col, "Delta_pp"]].dropna()
                if len(g) < min_n or g[cov_col].nunique() < 3:
                    continue
                rho = float(spearmanr(g[cov_col], g["Delta_pp"]).correlation)
                if not np.isfinite(rho):
                    continue
                z = float(np.arctanh(np.clip(rho, -0.999, 0.999)))
                se = float(np.sqrt(1.06 / max(len(g) - 3, 1)))
                zs.append(z)
                ses.append(se)
                n_tot += len(g)
                per_ds.append({"Covariate": cov_col, "Model": m_name, "Dataset": ds, "N": int(len(g)), "Spearman_rho": rho})
            if len(zs) >= 2:
                r = st.dersimonian_laird_meta(zs, ses)
                rows.append({"Covariate": cov_col, "Covariate_Label": label, "Model": m_name, "k_Datasets": len(zs), "N": n_tot,
                             "Pooled_rho": float(np.tanh(r["pooled"])), "CI_Lo": float(np.tanh(r["hksj_ci_lo"])),
                             "CI_Hi": float(np.tanh(r["hksj_ci_hi"])), "HKSJ_p": r["hksj_p_val"], "I2_pct": r["I2"],
                             "Analysis": "exploratory"})
    out = pd.DataFrame(rows)
    save_table(out, "B6_moderators", ctx)
    save_table(pd.DataFrame(per_ds), "B6_moderators_by_dataset", ctx)
    return out


# =============================================================================================
# B-2: ">2 pp loss" audit with an exact discordant-trial null
# =============================================================================================
def stage_b2_loss_audit(ctx, df_subj):
    if df_subj is None or len(df_subj) == 0:
        return pd.DataFrame()
    df = df_subj[df_subj["Model"].isin(PRIMARY_MODELS)].copy()
    df["Delta_pp"] = (df["Fine_Tuned_BAcc"] - df["Zero_Shot_BAcc"]) * 100.0
    df["Null_P_Loss"] = [
        st.discordant_null_loss_probability(r.Eval_Class0, r.Eval_Class1, r.Discordant_Class0, r.Discordant_Class1, -2.0)
        for r in df.itertuples(index=False)
    ]
    df["Discordant_Pct"] = 100.0 * (df["Discordant_Class0"] + df["Discordant_Class1"]) / df["Eval_Trials"].clip(lower=1)
    rows = []
    subsets = [("All datasets", lambda d: d), ("N_eval >= 100", lambda d: d[d["Eval_Trials"] >= 100]),
               ("50 <= N_eval < 100", lambda d: d[(d["Eval_Trials"] >= 50) & (d["Eval_Trials"] < 100)]),
               ("N_eval < 50", lambda d: d[d["Eval_Trials"] < 50])]
    for m_name in PRIMARY_MODELS:
        m_df = df[df["Model"] == m_name]
        for label, fn in subsets:
            s = fn(m_df)
            if len(s) == 0:
                continue
            obs = int(np.sum(s["Delta_pp"] < -2.0))
            exp_null = float(np.nansum(s["Null_P_Loss"]))
            rows.append({
                "Model": m_name, "Subset": label, "N_Subjects": int(len(s)),
                "Datasets": ";".join(sorted(s["Dataset"].unique())),
                "Median_Eval_Trials": float(s["Eval_Trials"].median()),
                "One_Trial_Step_pp_Median": float(np.median(100.0 / s["Eval_Trials"].clip(lower=1))),
                "Observed_Loss_GT_2pp_N": obs, "Observed_Loss_GT_2pp_Pct": 100.0 * obs / len(s),
                "Null_Expected_Loss_GT_2pp_N": exp_null, "Null_Expected_Loss_GT_2pp_Pct": 100.0 * exp_null / len(s),
                "Median_Discordant_Pct": float(s["Discordant_Pct"].median()),
            })
    out = pd.DataFrame(rows)
    save_table(out, "B2_loss_audit", ctx)
    df[["Dataset", "Model", "Subject", "Eval_Trials", "Delta_pp", "Discordant_Pct", "Null_P_Loss"]].to_csv(
        os.path.join(PATHS["subject_tables"], "B2_subject_null_probabilities.csv"), index=False)
    return out


# =============================================================================================
# B-3: subject-level random-intercept model + null calibration (sensitivity)
# =============================================================================================
def _deltas(df_subj):
    df = df_subj[df_subj["Model"].isin(PRIMARY_MODELS)].copy()
    df["Delta_pp"] = (df["Fine_Tuned_BAcc"] - df["Zero_Shot_BAcc"]) * 100.0
    return df


def _groups_for(df, datasets, model):
    out = []
    for d in datasets:
        arr = df[(df["Dataset"] == d) & (df["Model"] == model)]["Delta_pp"].to_numpy(dtype=np.float64)
        if len(arr) >= 2:
            out.append(arr)
    return out


def stage_b3_lme(ctx, df_subj, b1):
    if df_subj is None or len(df_subj) == 0:
        return pd.DataFrame(), pd.DataFrame()
    cfg = CONFIG["STATS"]["lme"]
    df = _deltas(df_subj)
    scen = scenario_map(df["Dataset"].unique())
    rows = []
    for scen_label in (SCEN_CORE5, SCEN_ALL7, SCEN_NO_LIU):
        for model in PRIMARY_MODELS:
            groups = _groups_for(df, scen[scen_label], model)
            if len(groups) < 2:
                continue
            hk = b1[(b1["Scenario"] == scen_label) & (b1["Model"] == model)]
            lme = st.fit_random_intercept_reml(groups, heteroscedastic=bool(cfg["heteroscedastic"]))
            rows.append({
                "Scenario": scen_label, "Model": model, "k_Datasets": len(groups), "N_Subjects": int(sum(len(g) for g in groups)),
                "HKSJ_Delta_pp": float(hk["Meta_Delta_pp"].iloc[0]) if len(hk) else np.nan,
                "HKSJ_CI_Lo": float(hk["HKSJ_CI_Lo"].iloc[0]) if len(hk) else np.nan,
                "HKSJ_CI_Hi": float(hk["HKSJ_CI_Hi"].iloc[0]) if len(hk) else np.nan,
                "HKSJ_p": float(hk["HKSJ_p"].iloc[0]) if len(hk) else np.nan,
                "HKSJ_Holm_p": float(hk["HKSJ_Holm_p"].iloc[0]) if len(hk) else np.nan,
                "LME_Beta_pp": lme.beta, "LME_SE_pp": lme.se, "LME_Satterthwaite_df": lme.df_satterthwaite,
                "LME_Satterthwaite_df_observed_info": lme.df_satterthwaite_observed, "LME_df_Method": lme.df_method,
                "LME_CI_Lo": lme.ci_lo, "LME_CI_Hi": lme.ci_hi, "LME_p": lme.p_satterthwaite,
                "LME_Tau2": lme.tau2, "LME_Tau2_At_Zero": bool(lme.tau2_at_boundary), "LME_Converged": bool(lme.converged),
                "LME_Wald_z_CI_Lo": lme.ci_z_lo, "LME_Wald_z_CI_Hi": lme.ci_z_hi, "LME_Wald_z_p": lme.p_z,
            })
    lme_df = pd.DataFrame(rows)
    if len(lme_df):
        lme_df["LME_Holm_p"] = np.nan
        for _, grp in lme_df.groupby("Scenario", sort=False):
            lme_df.loc[grp.index, "LME_Holm_p"] = st.holm_adjust(grp["LME_p"].tolist())
    save_table(lme_df, "B3_subject_level_lme", ctx)

    nc = CONFIG["STATS"]["null_calibration"]
    cal_rows = []
    for j, scen_label in enumerate(nc["scenarios"]):
        for i, model in enumerate(nc["models"]):
            groups = _groups_for(df, scen.get(scen_label, []), model)
            if len(groups) < 2:
                continue
            fit = st.fit_random_intercept_reml(groups, heteroscedastic=True)
            n_i = [len(g) for g in groups]
            sd_i = list(np.sqrt(fit.sigma2))
            means = [float(np.mean(g)) for g in groups]
            ses = [max(float(np.std(g, ddof=1)) / np.sqrt(len(g)), 1e-4) for g in groups]
            _, tau2_ul = st.qprofile_tau2_ci(means, ses)
            for t_idx, (t_label, tau2_sim) in enumerate((("REML estimate", fit.tau2), ("Q-profile 95% upper limit", tau2_ul))):
                res = st.simulate_null_calibration(n_i, sd_i, tau2=tau2_sim, n_sim=int(nc["n_sim"]), n_boot=int(nc["n_boot"]),
                                                   seed=int(nc["seed"]) + 17 * j + i + 1000 * t_idx)
                meta = res.pop("_meta")
                for method, r in res.items():
                    cal_rows.append({
                        "Scenario": scen_label, "Model": model, "Method": method, "Tau2_Scenario": t_label,
                        "Tau2_Used": tau2_sim, "Type1_Error": r["type1_error"], "CI95_Coverage": r["ci_coverage"],
                        "Mean_CI_Width_pp": r["mean_ci_width"], "Median_Satterthwaite_df": meta["median_satterthwaite_df"],
                        "Median_Satterthwaite_df_observed_info": meta.get("median_satterthwaite_df_observed_info", np.nan),
                        "n_sim": int(meta["n_sim"]), "MC_SE_at_0.05": meta["mc_se_at_0.05"],
                    })
    cal_df = pd.DataFrame(cal_rows)
    save_table(cal_df, "B3_null_calibration", ctx)
    return lme_df, cal_df


# =============================================================================================
# B-4: multiplicity sensitivity
# =============================================================================================
def stage_b4_multiplicity(ctx, df_subj, master_df, b1):
    if df_subj is None or len(df_subj) == 0:
        return pd.DataFrame(), pd.DataFrame()
    cfg = CONFIG["STATS"]["multiplicity"]
    alpha = float(CONFIG["STATS"]["alpha"])
    df = _deltas(df_subj)
    scen = scenario_map(df["Dataset"].unique())
    models = list(cfg["primary_family"]) + list(cfg["secondary_family"])
    rows, corr_rows = [], []
    for s_idx, scen_label in enumerate(cfg["scenarios"]):
        ds_list = [d for d in scen.get(scen_label, []) if d in set(master_df["Dataset"])]
        k, m = len(ds_list), len(models)
        if k < 2:
            continue
        means = np.zeros((k, m))
        ses = np.zeros((k, m))
        for i, d in enumerate(ds_list):
            for j, mod in enumerate(models):
                r = master_df[(master_df["Dataset"] == d) & (master_df["Model"] == mod)].iloc[0]
                means[i, j] = float(r["Delta_Mean_pp"])
                ses[i, j] = max(float(r["Delta_SD"]) / np.sqrt(max(int(r["N_Subjects"]), 1)), 1e-4)
        within_cov, corr_list, n_list = [], [], []
        for i, d in enumerate(ds_list):
            piv = df[df["Dataset"] == d].pivot_table(index="Subject", columns="Model", values="Delta_pp").reindex(columns=models).dropna()
            if len(piv) >= 3:
                C = np.nan_to_num(np.corrcoef(piv.to_numpy(dtype=np.float64), rowvar=False), nan=0.0)
                np.fill_diagonal(C, 1.0)
                n_eff = len(piv)
            else:
                C, n_eff = np.eye(m), 0
            D = np.diag(ses[i])
            within_cov.append(D @ C @ D)
            corr_list.append(C)
            n_list.append(max(n_eff - 1, 0))
        wts = np.asarray(n_list, dtype=np.float64)
        R_w = np.sum([w * C for w, C in zip(wts, corr_list)], axis=0) / max(float(np.sum(wts)), 1.0)
        np.fill_diagonal(R_w, 1.0)
        obs = [st.hksj_meta_vectorized(means[:, j], ses[:, j]) for j in range(m)]
        p_obs = np.array([o["hksj_p_val"] for o in obs])
        tau2 = np.array([o["tau2"] for o in obs])
        b1_p = np.array([float(b1[(b1["Scenario"] == scen_label) & (b1["Model"] == mod)]["HKSJ_p"].iloc[0]) for mod in models])
        assert np.max(np.abs(p_obs - b1_p)) < 1e-9, "B-4: vectorized HKSJ does not reproduce Stage B-1"
        holm5 = np.array(st.holm_adjust(p_obs.tolist()))
        adj = {}
        for a_idx, assumption in enumerate(("pooled_within", "independent")):
            R_b = R_w if assumption == "pooled_within" else np.eye(m)
            p_null = st.simulate_correlated_hksj_null(within_cov, tau2, R_b, ses, n_sim=int(cfg["n_sim"]), seed=int(cfg["seed"]) + 31 * s_idx + a_idx)
            adj[assumption] = st.stepdown_minp_adjust(p_obs, st.uniformize_margins(p_null))
        gk = st.serial_gatekeeping_holm(
            {mod: float(p_obs[models.index(mod)]) for mod in cfg["primary_family"]},
            {mod: float(p_obs[models.index(mod)]) for mod in cfg["secondary_family"]}, alpha=alpha)
        for j, mod in enumerate(models):
            rows.append({
                "Scenario": scen_label, "Model": mod, "k_Datasets": k, "HKSJ_p": p_obs[j], "Holm5_p": holm5[j],
                "MinP_p_PooledWithinCorr": float(adj["pooled_within"][j]), "MinP_p_IndependentBetween": float(adj["independent"][j]),
                "Gatekeeping_Family": gk[mod]["family"], "Gatekeeping_Tested": gk[mod]["tested"], "Gatekeeping_p": gk[mod]["adj_p"],
                "n_sim": int(cfg["n_sim"]),
            })
        for a in range(m):
            for b in range(a + 1, m):
                corr_rows.append({"Scenario": scen_label, "Model_A": models[a], "Model_B": models[b],
                                  "Pooled_Within_Dataset_Corr": float(R_w[a, b])})
    out, corr = pd.DataFrame(rows), pd.DataFrame(corr_rows)
    save_table(out, "B4_multiplicity", ctx)
    save_table(corr, "B4_delta_correlation", ctx)
    return out, corr


# =============================================================================================
# Stage C-1: repeated cross-validation (new subject partitions and seeds; the full primary pipeline)
# =============================================================================================
def _stage_c1_unit(ds_name, rep_index):
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    rep = CONFIG["STAGES"]["repeated_cv"]["replicates"][rep_index]
    X, y, groups, ch_names, _ = load_dataset(ds_name)
    res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=False,
                                 partition_seed=rep["partition_seed"], seed_base=rep["seed_base"])
    df = res["df"].copy()
    df.insert(1, "Replicate", rep_index + 1)
    hp = res["hyperparams_df"].copy()
    hp.insert(1, "Replicate", rep_index + 1)
    return {"subject_scores": df, "hyperparams": hp}


def stage_c1_repeated_cv(ctx):
    subs = []
    for u in units_c1():
        print(f"\n [Stage C-1] {u.unit}: repeated cross-validation")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
            subs.append(out["subject_scores"])
        except Exception as e:
            ctx.failures[f"C-1 / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
    df = pd.concat(subs, ignore_index=True) if subs else pd.DataFrame()
    save_table(df, "C1_repeated_cv_subject_scores", ctx)
    return df


def summarize_repeated_cv(ctx, df_b, df_c1):
    """Replicate 0 = Stage B. For every dataset and model: mean Δ per replicate, the SD of these means across
    replicates (training-set and partition variability, which the B-1 standard error SD/√n does not contain), and
    the ratio of that SD to the B-1 standard error."""
    if df_c1 is None or len(df_c1) == 0 or df_b is None or len(df_b) == 0:
        return pd.DataFrame(), pd.DataFrame()
    ds_list = list(df_c1["Dataset"].unique())
    b = df_b[df_b["Dataset"].isin(ds_list)].copy()
    b.insert(1, "Replicate", 0)
    allrep = pd.concat([b[df_c1.columns.intersection(b.columns)], df_c1], ignore_index=True)
    allrep["Delta_pp"] = (allrep["Fine_Tuned_BAcc"] - allrep["Zero_Shot_BAcc"]) * 100.0
    per = []
    for (ds, m, r), g in allrep.groupby(["Dataset", "Model", "Replicate"], sort=False):
        d = g["Delta_pp"].to_numpy()
        lo, hi = st.compute_bootstrap_ci(d, boot_n(), CONFIG["SEED"])[1:]
        per.append({"Dataset": ds, "Model": m, "Replicate": int(r), "N_Subjects": int(len(g)),
                    "ZS_BAcc": float(g["Zero_Shot_BAcc"].mean() * 100.0), "FT_BAcc": float(g["Fine_Tuned_BAcc"].mean() * 100.0),
                    "Delta_pp": float(d.mean()), "Delta_SD": float(d.std(ddof=1)) if len(d) > 1 else 0.0,
                    "Delta_CI_Lo": lo, "Delta_CI_Hi": hi})
    per = pd.DataFrame(per)
    agg = []
    for (ds, m), g in per.groupby(["Dataset", "Model"], sort=False):
        g0 = g[g["Replicate"] == 0]
        se_b = float(g0["Delta_SD"].iloc[0] / np.sqrt(max(int(g0["N_Subjects"].iloc[0]), 1))) if len(g0) else np.nan
        sd_rep = float(g["Delta_pp"].std(ddof=1)) if len(g) > 1 else np.nan
        agg.append({"Dataset": ds, "Model": m, "N_Replicates": int(len(g)), "N_Subjects": int(g["N_Subjects"].max()),
                    "Delta_Mean_Over_Replicates": float(g["Delta_pp"].mean()), "Delta_Min": float(g["Delta_pp"].min()),
                    "Delta_Max": float(g["Delta_pp"].max()), "Between_Replicate_SD": sd_rep, "StageB_SE": se_b,
                    "SD_Over_SE": sd_rep / se_b if se_b and np.isfinite(se_b) and se_b > 0 else np.nan,
                    "ZS_Between_Replicate_SD": float(g["ZS_BAcc"].std(ddof=1)) if len(g) > 1 else np.nan,
                    "Replicates_CI_Above_0": int((g["Delta_CI_Lo"] > 0).sum()), "Replicates_CI_Below_0": int((g["Delta_CI_Hi"] < 0).sum())})
    agg = pd.DataFrame(agg)
    save_table(per, "C1_repeated_cv_by_replicate", ctx)
    save_table(agg, "C1_repeated_cv_summary", ctx)
    return per, agg


# =============================================================================================
# Stage C-2: baselines and component ablations
# =============================================================================================
REF_FBCSP = "FBCSP full system (reference)"
REF_TS = "TS-LDA full system (reference)"
REF_DANN = "EEGNet-DANN full system (reference)"
ABLATION_VARIANTS = OrderedDict([
    ("Target-only FBCSP+LDA (20 calibration trials)", ("Baselines", REF_FBCSP)),
    ("FBCSP intercept-only adaptation", ("Baselines", REF_FBCSP)),
    ("FBCSP offset-only adaptation (recentering only)", ("Baselines", REF_FBCSP)),
    ("Target-only EA+TS+LogReg (20 calibration trials)", ("Baselines", REF_TS)),
    ("Source EA+TS+LogReg (recentering only)", ("Baselines", REF_TS)),
    ("TS-LDA intercept-only adaptation", ("Baselines", REF_TS)),
    ("TS-LDA offset-only adaptation (recentering only)", ("Baselines", REF_TS)),
    (REF_FBCSP, ("FBCSP components", REF_FBCSP)),
    ("FBCSP without EA", ("FBCSP components", REF_FBCSP)),
    ("FBCSP without feature recentering", ("FBCSP components", REF_FBCSP)),
    ("FBCSP without empirical-Bayes shrinkage", ("FBCSP components", REF_FBCSP)),
    ("FBCSP without LOO confidence gate", ("FBCSP components", REF_FBCSP)),
    (REF_TS, ("TS-LDA components", REF_TS)),
    ("TS-LDA without EA", ("TS-LDA components", REF_TS)),
    ("EEGNet single-scale (no DANN, no prototype loss)", ("EEGNet-DANN components", REF_DANN)),
    ("EEGNet multi-scale + SE (no DANN, no prototype loss)", ("EEGNet-DANN components", REF_DANN)),
    ("EEGNet multi-scale + SE + DANN (no prototype loss)", ("EEGNet-DANN components", REF_DANN)),
    ("EEGNet multi-scale + SE + prototype loss (no DANN)", ("EEGNet-DANN components", REF_DANN)),
    ("EEGNet-DANN without dual-stream EA", ("EEGNet-DANN components", REF_DANN)),
    ("EEGNet-DANN linear head only (no LDA head fusion)", ("EEGNet-DANN components", REF_DANN)),
    (REF_DANN, ("EEGNet-DANN components", REF_DANN)),
])
# reference variant -> Stage B model (the reference IS the Stage B model since v4.1; checked in C2_reference_check)
REF_TO_STAGE_B = {REF_FBCSP: M_FBCSP, REF_TS: M_TS, REF_DANN: M_DANN}
# Deep backbones: key -> (use_dann, CONFIG['ABLATION'] overrides, dual-stream EA input). The reference backbone
# is fit_deep_model() with default settings (identical to Stage B, reused through the weight cache).
DEEP_BACKBONES = OrderedDict([
    ("bb_std", (False, {"use_class_conditional_proto_loss": False, "use_multiscale_cnn": False, "use_channel_attention": False}, True)),
    ("bb_ms_nodann_noproto", (False, {"use_class_conditional_proto_loss": False}, True)),
    ("bb_ms_dann_noproto", (True, {"use_class_conditional_proto_loss": False}, True)),
    ("bb_ms_nodann_proto", (False, {}, True)),
    ("bb_full_single_ea", (True, {}, False)),
])
DEEP_SPECS = [  # variant, backbone, LDA head fusion at prediction time
    ("EEGNet single-scale (no DANN, no prototype loss)", "bb_std", True),
    ("EEGNet multi-scale + SE (no DANN, no prototype loss)", "bb_ms_nodann_noproto", True),
    ("EEGNet multi-scale + SE + DANN (no prototype loss)", "bb_ms_dann_noproto", True),
    ("EEGNet multi-scale + SE + prototype loss (no DANN)", "bb_ms_nodann_proto", True),
    ("EEGNet-DANN without dual-stream EA", "bb_full_single_ea", True),
    ("EEGNet-DANN linear head only (no LDA head fusion)", "reference", False),
    (REF_DANN, "reference", True),
]


def _fit_target_only_fbcsp_lda(fbcsp_covs_tune, y_tune, fbcsp_covs_eval, seed=42):
    """Calibration-budget-matched target-only FBCSP+LDA baseline trained on the calibration trials only."""
    from sklearn.feature_selection import SelectKBest, f_classif
    from sklearn.preprocessing import StandardScaler
    from models import FBCSP, AdaptiveLDAClassifier
    if len(np.unique(y_tune)) < 2 or len(y_tune) < 4:
        return np.full((fbcsp_covs_eval.shape[1], 2), 0.5, dtype=np.float64)
    try:
        n_comp = min(4, max(2, fbcsp_covs_tune.shape[-1] // 4))
        fbcsp = FBCSP(sfreq=CONFIG["DATA"]["target_sfreq"], n_components=n_comp, reg=0.15)
        f_tune = fbcsp.fit_transform(fbcsp_covs_tune, y_tune)
        f_eval = fbcsp.transform(fbcsp_covs_eval)
        sel = SelectKBest(f_classif, k=min(12, f_tune.shape[1])).fit(f_tune, y_tune)
        sc = StandardScaler().fit(sel.transform(f_tune))
        clf = AdaptiveLDAClassifier(shrinkage="auto").fit(sc.transform(sel.transform(f_tune)), y_tune)
        return clf.predict_proba(sc.transform(sel.transform(f_eval)))
    except Exception:
        return np.full((fbcsp_covs_eval.shape[1], 2), 0.5, dtype=np.float64)


def _fit_target_only_ts_lr(mb_covs_tune, y_tune, mb_covs_eval, seed=42):
    """Calibration-budget-matched target-only EA + tangent space + logistic regression baseline."""
    from sklearn.feature_selection import SelectKBest, f_classif
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from models import FastRegularizedCovariances, FastLogEuclidTangentSpace
    if len(np.unique(y_tune)) < 2 or len(y_tune) < 4:
        return np.full((mb_covs_eval.shape[-3], 2), 0.5, dtype=np.float64)
    try:
        cov_reg = FastRegularizedCovariances(shrinkage=0.15, eps=1e-3)
        ts = FastLogEuclidTangentSpace()
        f_tune = ts.fit_transform(cov_reg.transform(mb_covs_tune))
        f_eval = ts.transform(cov_reg.transform(mb_covs_eval))
        sel = SelectKBest(f_classif, k=min(40, f_tune.shape[1])).fit(f_tune, y_tune)
        sc = StandardScaler().fit(sel.transform(f_tune))
        clf = LogisticRegression(C=0.25, max_iter=300, random_state=seed).fit(sc.transform(sel.transform(f_tune)), y_tune)
        return clf.predict_proba(sc.transform(sel.transform(f_eval)))
    except Exception:
        return np.full((mb_covs_eval.shape[-3], 2), 0.5, dtype=np.float64)


def deps_c2():
    import evaluation as ev
    return deps_b() + [_stage_c2_unit, _prepare_dataset, _subject_split, _fit_target_only_fbcsp_lda, _fit_target_only_ts_lr, _bacc,
                       ev._fit_extractor, ev._riem_log_raw]


def _stage_c2_unit(ds_name):
    from sklearn.linear_model import LogisticRegression
    from evaluation import (fold_partition, fit_classical_model, classical_subject_probas, fit_deep_model,
                            deep_subject_probas, ablation_overrides)
    X, y, groups, ch_names, cov_cache = _prepare_dataset(ds_name)
    n_splits = min(CONFIG["TRAINING"]["n_splits"], len(np.unique(groups)))
    scores = []

    def add(variant, sub, zs, ft):
        scores.append({"Dataset": ds_name, "Variant": variant, "Category": ABLATION_VARIANTS[variant][0],
                       "Reference": ABLATION_VARIANTS[variant][1], "Subject": int(sub), "ZS_BAcc": zs * 100.0, "FT_BAcc": ft * 100.0})

    for fold, (train_idx, test_idx) in enumerate(fold_partition(groups, n_splits, None)):
        fold_seed = CONFIG["SEED"] + fold
        y_train = y[train_idx]
        cm_f = fit_classical_model(M_FBCSP, cov_cache, y, groups, train_idx, fold_seed)
        cm_t = fit_classical_model(M_TS, cov_cache, y, groups, train_idx, fold_seed)
        # 'without EA' variants keep every setting of the reference (same k, shrinkage, adaptation weights)
        cm_f_noea = fit_classical_model(M_FBCSP, cov_cache, y, groups, train_idx, fold_seed, use_ea=False, fixed_cfg=cm_f.cfg)
        cm_t_noea = fit_classical_model(M_TS, cov_cache, y, groups, train_idx, fold_seed, use_ea=False, fixed_cfg=cm_t.cfg)
        lr_ts = LogisticRegression(C=0.20, max_iter=300, random_state=fold_seed).fit(cm_t.train_feats, y_train)
        ref = fit_deep_model(X, cov_cache, y, groups, train_idx, fold_seed)       # = the Stage B model (weight cache)
        hp = (ref.target_ratio, ref.blend_alpha)
        backbones = {"reference": ref}
        for key, (use_dann, over, dual) in DEEP_BACKBONES.items():
            backbones[key] = fit_deep_model(X, cov_cache, y, groups, train_idx, fold_seed, use_dann=use_dann, fixed_hp=hp,
                                            dual_stream=dual, overrides=over)
        test_groups = groups[test_idx]
        for sub in np.unique(test_groups):
            sp = _subject_split(y, test_idx, test_groups, sub)
            if sp is None:
                continue
            y_tune, y_eval, tune_gidx, eval_gidx = sp
            cf = classical_subject_probas(cm_f, cov_cache, tune_gidx, eval_gidx, y_tune)
            ct = classical_subject_probas(cm_t, cov_cache, tune_gidx, eval_gidx, y_tune)
            cfn = classical_subject_probas(cm_f_noea, cov_cache, tune_gidx, eval_gidx, y_tune)
            ctn = classical_subject_probas(cm_t_noea, cov_cache, tune_gidx, eval_gidx, y_tune)
            n_t = cf["n_t"]

            b = _bacc(y_eval, _fit_target_only_fbcsp_lda(cf["aligned_fbcsp"][:, :n_t], y_tune, cf["aligned_fbcsp"][:, n_t:], seed=fold_seed))
            add("Target-only FBCSP+LDA (20 calibration trials)", sub, b, b)
            b = _bacc(y_eval, _fit_target_only_ts_lr(ct["aligned_mb"][:, :n_t], y_tune, ct["aligned_mb"][:, n_t:], seed=fold_seed))
            add("Target-only EA+TS+LogReg (20 calibration trials)", sub, b, b)

            r_f, a_f = cm_f.target_ratio, cm_f.blend_alpha
            b_zs_f = _bacc(y_eval, cf["p_zs"])
            add("FBCSP intercept-only adaptation", sub, b_zs_f, _bacc(y_eval, cm_f.lda.adapt_intercept_only(cf["Xt"], y_tune).predict_proba(cf["Xe"])))
            p_off_f = cm_f.lda.predict_proba(cf["Xe_rec"])
            add("FBCSP offset-only adaptation (recentering only)", sub, b_zs_f, _bacc(y_eval, p_off_f))
            add(REF_FBCSP, sub, b_zs_f, _bacc(y_eval, cf["p_ft"]))
            add("FBCSP without EA", sub, _bacc(y_eval, cfn["p_zs"]), _bacc(y_eval, cfn["p_ft"]))
            p_norec = (1.0 - a_f) * cf["p_zs"] + a_f * cm_f.lda.adapt_to_target(cf["Xt"], y_tune, target_weight=r_f).predict_proba(cf["Xe"])
            add("FBCSP without feature recentering", sub, b_zs_f, _bacc(y_eval, p_norec))
            for flag, label in (("use_empirical_bayes_lda", "FBCSP without empirical-Bayes shrinkage"),
                                ("use_loo_confidence_gated_ft", "FBCSP without LOO confidence gate")):
                with ablation_overrides({flag: False}):
                    clf_v = cm_f.lda.adapt_to_target(cf["Xt_rec"], y_tune, target_weight=r_f)
                add(label, sub, b_zs_f, _bacc(y_eval, (1.0 - a_f) * p_off_f + a_f * clf_v.predict_proba(cf["Xe_rec"])))

            b_zs_t = _bacc(y_eval, ct["p_zs"])
            add("Source EA+TS+LogReg (recentering only)", sub, _bacc(y_eval, lr_ts.predict_proba(ct["Xe"])), _bacc(y_eval, lr_ts.predict_proba(ct["Xe_rec"])))
            add("TS-LDA intercept-only adaptation", sub, b_zs_t, _bacc(y_eval, cm_t.lda.adapt_intercept_only(ct["Xt"], y_tune).predict_proba(ct["Xe"])))
            add("TS-LDA offset-only adaptation (recentering only)", sub, b_zs_t, _bacc(y_eval, cm_t.lda.predict_proba(ct["Xe_rec"])))
            add(REF_TS, sub, b_zs_t, _bacc(y_eval, ct["p_ft"]))
            add("TS-LDA without EA", sub, _bacc(y_eval, ctn["p_zs"]), _bacc(y_eval, ctn["p_ft"]))

            for label, bb_key, use_lda_head in DEEP_SPECS:
                dp = deep_subject_probas(backbones[bb_key], cov_cache, X, tune_gidx, eval_gidx, y_tune, use_lda_head=use_lda_head)
                add(label, sub, _bacc(y_eval, dp["p_zs"]), _bacc(y_eval, dp["p_ft"]))
    return {"ablation_scores": pd.DataFrame(scores)}


def stage_c2_ablation(ctx):
    ab = []
    for u in units_c2():
        print(f"\n [Stage C-2] {u.unit}: baselines and component ablations")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
            ab.append(out["ablation_scores"])
        except Exception as e:
            ctx.failures[f"C-2 / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
    ab_scores = pd.concat(ab, ignore_index=True) if ab else pd.DataFrame()
    ab_sum = summarize_ablation(ab_scores) if len(ab_scores) else pd.DataFrame()
    save_table(ab_scores, "C2_ablation_subject_scores", ctx)
    save_table(ab_sum, "C2_ablation", ctx)
    return ab_sum, ab_scores


def check_c2_references(ctx, ab_scores, df_b):
    """The three C-2 reference systems are, by construction, the Stage B models (same folds, seeds, code). This
    table shows the largest per-subject difference; it should be 0 (it is a determinism check across stages)."""
    if ab_scores is None or len(ab_scores) == 0 or df_b is None or len(df_b) == 0:
        return pd.DataFrame()
    rows = []
    for ref, model in REF_TO_STAGE_B.items():
        a = ab_scores[ab_scores["Variant"] == ref][["Dataset", "Subject", "ZS_BAcc", "FT_BAcc"]]
        b = df_b[df_b["Model"] == model][["Dataset", "Subject", "Zero_Shot_BAcc", "Fine_Tuned_BAcc"]]
        mg = a.merge(b, on=["Dataset", "Subject"], how="inner")
        if len(mg) == 0:
            continue
        diff = np.maximum(np.abs(mg["ZS_BAcc"] - 100.0 * mg["Zero_Shot_BAcc"]), np.abs(mg["FT_BAcc"] - 100.0 * mg["Fine_Tuned_BAcc"]))
        rows.append({"Reference": ref, "Stage_B_Model": model, "N_Subjects": int(len(mg)), "Max_Abs_Diff_pp": float(diff.max()),
                     "N_Different": int((diff > 1e-9).sum())})
    out = pd.DataFrame(rows)
    save_table(out, "C2_reference_check", ctx)
    return out


def summarize_ablation(scores):
    """Per dataset and pooled (subjects of all ablation datasets; bootstrap resampling within dataset)."""
    rows = []
    n_b = boot_n()
    seed = CONFIG["SEED"]
    for pooled in (False, True):
        groups = [("Pooled", scores)] if pooled else list(scores.groupby("Dataset", sort=False))
        for ds_label, g_ds in groups:
            for variant in ABLATION_VARIANTS:
                v = g_ds[g_ds["Variant"] == variant]
                if len(v) == 0:
                    continue
                ref = g_ds[g_ds["Variant"] == ABLATION_VARIANTS[variant][1]][["Dataset", "Subject", "ZS_BAcc", "FT_BAcc"]]
                mg = v.merge(ref, on=["Dataset", "Subject"], suffixes=("", "_Ref"))
                d = (v["FT_BAcc"] - v["ZS_BAcc"]).to_numpy()
                fd = (mg["FT_BAcc_Ref"] - mg["FT_BAcc"]).to_numpy()
                if pooled:
                    d_m, d_lo, d_hi = st.stratified_bootstrap_ci(d, v["Dataset"].to_numpy(), n_b, seed)
                    fd_m, fd_lo, fd_hi = st.stratified_bootstrap_ci(fd, mg["Dataset"].to_numpy(), n_b, seed) if len(fd) else (np.nan,) * 3
                else:
                    d_m, d_lo, d_hi = st.compute_bootstrap_ci(d, n_b, seed)
                    fd_m, fd_lo, fd_hi = st.compute_bootstrap_ci(fd, n_b, seed) if len(fd) else (np.nan,) * 3
                is_ref = variant == ABLATION_VARIANTS[variant][1]
                rows.append({
                    "Dataset": ds_label, "Category": ABLATION_VARIANTS[variant][0], "Variant": variant,
                    "Reference": ABLATION_VARIANTS[variant][1], "Is_Reference": is_ref,
                    "N_Subjects": int(len(v)), "N_Datasets": int(v["Dataset"].nunique()),
                    "ZS_BAcc_Mean": float(v["ZS_BAcc"].mean()), "FT_BAcc_Mean": float(v["FT_BAcc"].mean()),
                    "Delta_Mean_pp": d_m, "Delta_CI_Lo": d_lo, "Delta_CI_Hi": d_hi,
                    "Ref_Minus_Variant_FT_pp": 0.0 if is_ref else fd_m,
                    "Ref_Minus_Variant_CI_Lo": 0.0 if is_ref else fd_lo, "Ref_Minus_Variant_CI_Hi": 0.0 if is_ref else fd_hi,
                })
    return pd.DataFrame(rows)


# =============================================================================================
# C-3: exploratory adaptation variants computed inside Stage B
# =============================================================================================
def stage_c3_variants(ctx, df_var):
    if df_var is None or len(df_var) == 0:
        return pd.DataFrame(), pd.DataFrame()
    n_b, seed = boot_n(), CONFIG["SEED"]
    rows = []
    for (ds, variant), g in df_var.groupby(["Dataset", "Variant"], sort=True):
        zs, ft, ref = g["ZS_BAcc"].to_numpy() * 100.0, g["FT_BAcc"].to_numpy() * 100.0, g["Reference_FT_BAcc"].to_numpy() * 100.0
        d_m, d_lo, d_hi = st.compute_bootstrap_ci(ft - zs, n_b, seed)
        v_m, v_lo, v_hi = st.compute_bootstrap_ci(ft - ref, n_b, seed)
        row = {"Dataset": ds, "Variant": variant, "Reference_Model": g["Reference_Model"].iloc[0], "N_Subjects": int(len(g)),
               "ZS_BAcc_Mean": float(zs.mean()), "FT_BAcc_Mean": float(ft.mean()), "Reference_FT_Mean": float(ref.mean()),
               "Delta_Mean_pp": d_m, "Delta_CI_Lo": d_lo, "Delta_CI_Hi": d_hi, "Delta_SD": float(np.std(ft - zs, ddof=1)) if len(g) > 1 else 0.0,
               "Variant_Minus_Ref_pp": v_m, "Variant_Minus_Ref_CI_Lo": v_lo, "Variant_Minus_Ref_CI_Hi": v_hi,
               "Variant_Minus_Ref_SD": float(np.std(ft - ref, ddof=1)) if len(g) > 1 else 0.0}
        if "RhoGate_Gamma" in g.columns and g["RhoGate_Gamma"].notna().any():
            row["RhoGate_OffsetOnly_Rate"] = float(np.mean(g["RhoGate_Gamma"].fillna(0.0) < 1e-4))
            row["Rho_Min"] = float(g["Rho_k_over_Ncal"].min())
            row["Rho_Max"] = float(g["Rho_k_over_Ncal"].max())
        if "LOO_Choice" in g.columns and g["LOO_Choice"].notna().any():
            row["LOO_InterceptOnly_Rate"] = float(np.mean(g["LOO_Choice"] == "intercept_only"))
        if "W_DANN" in g.columns and g["W_DANN"].notna().any():
            row["Mean_W_FBCSP"], row["Mean_W_TS"], row["Mean_W_DANN"] = (float(g["W_FBCSP"].mean()), float(g["W_TS"].mean()), float(g["W_DANN"].mean()))
        rows.append(row)
    by_ds = pd.DataFrame(rows)
    meta_rows = []
    scen = scenario_map(by_ds["Dataset"].unique())
    for scen_label in (SCEN_CORE5, SCEN_ALL7):
        for variant in by_ds["Variant"].unique():
            sub = by_ds[(by_ds["Variant"] == variant) & (by_ds["Dataset"].isin(scen[scen_label])) & (by_ds["N_Subjects"] >= 2)]
            if len(sub) < 2:
                continue
            se_v = np.maximum(sub["Variant_Minus_Ref_SD"].to_numpy() / np.sqrt(sub["N_Subjects"].to_numpy()), 1e-4)
            mv = st.dersimonian_laird_meta(sub["Variant_Minus_Ref_pp"].to_numpy(), se_v)
            se_d = np.maximum(sub["Delta_SD"].to_numpy() / np.sqrt(sub["N_Subjects"].to_numpy()), 1e-4)
            md = st.dersimonian_laird_meta(sub["Delta_Mean_pp"].to_numpy(), se_d)
            meta_rows.append({"Scenario": scen_label, "Variant": variant, "Reference_Model": sub["Reference_Model"].iloc[0],
                              "k_Datasets": int(len(sub)), "Total_N": int(sub["N_Subjects"].sum()),
                              "Variant_Minus_Ref_pp": mv["pooled"], "VMR_HKSJ_CI_Lo": mv["hksj_ci_lo"], "VMR_HKSJ_CI_Hi": mv["hksj_ci_hi"],
                              "VMR_HKSJ_p": mv["hksj_p_val"], "Delta_pp": md["pooled"], "Delta_HKSJ_CI_Lo": md["hksj_ci_lo"],
                              "Delta_HKSJ_CI_Hi": md["hksj_ci_hi"], "Analysis": "exploratory"})
    meta = pd.DataFrame(meta_rows)
    save_table(by_ds, "C3_variants_by_dataset", ctx)
    save_table(meta, "C3_variants_meta", ctx)
    return by_ds, meta


# =============================================================================================
# Stage D: calibration-budget curve with a fixed evaluation tail
# =============================================================================================
D_FBCSP = "FBCSP transfer + adaptation"
D_FBCSP_INT = "FBCSP intercept-only"
D_TO_FBCSP = "Target-only FBCSP+LDA"
D_TS = "TS-LDA transfer + adaptation"
D_TO_TS = "Target-only EA+TS+LogReg"
D_DANN = "EEGNet-DANN transfer + adaptation"
D_MODELS = [D_FBCSP, D_FBCSP_INT, D_TO_FBCSP, D_TS, D_TO_TS, D_DANN]
D_DIFFS = [  # (label, model A, model B): paired FT_A - FT_B
    ("FBCSP full minus intercept-only", D_FBCSP, D_FBCSP_INT),
    ("FBCSP transfer minus target-only", D_FBCSP, D_TO_FBCSP),
    ("TS-LDA transfer minus target-only", D_TS, D_TO_TS),
]


def summarize_curve(sub_rows):
    n_b, seed = boot_n(), CONFIG["SEED"]
    rows = []
    for (ds, b, model), g in sub_rows.groupby(["Dataset", "Calib_Trials", "Model"], sort=False):
        ft = g["FT_BAcc"].to_numpy()
        d_m, d_lo, d_hi = st.compute_bootstrap_ci(ft - g["ZS_BAcc"].to_numpy(), n_b, seed)
        ft_m, ft_lo, ft_hi = st.compute_bootstrap_ci(ft, n_b, seed)
        rows.append({"Dataset": ds, "Calib_Trials": int(b), "Model": model, "N_Subjects": int(len(g)),
                     "ZS_BAcc_Mean": float(g["ZS_BAcc"].mean()), "FT_BAcc_Mean": ft_m, "FT_CI_Lo": ft_lo, "FT_CI_Hi": ft_hi,
                     "Delta_Mean_pp": d_m, "Delta_CI_Lo": d_lo, "Delta_CI_Hi": d_hi,
                     "Eval_Trials_Min": int(g["Eval_Trials"].min()), "Eval_Trials_Max": int(g["Eval_Trials"].max())})
    diffs = []
    for (ds, b), g in sub_rows.groupby(["Dataset", "Calib_Trials"], sort=False):
        piv = g.pivot_table(index="Subject", columns="Model", values="FT_BAcc")
        for label, a, c in D_DIFFS:
            if a in piv.columns and c in piv.columns:
                dd = (piv[a] - piv[c]).dropna().to_numpy()
                mm, lo, hi = st.compute_bootstrap_ci(dd, n_b, seed)
                diffs.append({"Dataset": ds, "Calib_Trials": int(b), "Comparison": label, "N_Subjects": int(len(dd)),
                              "Diff_pp": mm, "CI_Lo": lo, "CI_Hi": hi})
    return pd.DataFrame(rows), pd.DataFrame(diffs)


# =============================================================================================
# Stage E constants and summaries
# =============================================================================================
E_LOGIT = "EEGNet-DANN, logit-centred zero-shot"
E_NOGRL = "EEGNet (no GRL)"
E_PROBE_CAL = "EEGNet-DANN features + LDA on calibration trials"
E_PROBE_5F = "EEGNet-DANN features, within-subject 5-fold probe"
E_ENS = "Ensemble FBCSP+TS+DANN (fixed weights)"
E_GATE_DANN = "EEGNet-DANN with head-decoupling gate"
E_GATE_BRIER = "Ensemble, calibration-Brier weights"
E_GATE_BOTH = "Ensemble, calibration-Brier weights + head gate"
E_MAIN_MODELS = [M_FBCSP, M_TS, M_DANN, E_LOGIT, E_NOGRL, E_ENS]
E_EXPLORATORY = OrderedDict([(E_GATE_DANN, M_DANN), (E_GATE_BRIER, E_ENS), (E_GATE_BOTH, E_ENS)])


def _within_subject_probe(feats_all, y_all, n_folds=5):
    """Target-rich control: 5-fold LDA probe on frozen deep features within one subject (uses ~80% of trials)."""
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import balanced_accuracy_score
    from models import AdaptiveLDAClassifier
    idx0, idx1 = np.where(y_all == 0)[0], np.where(y_all == 1)[0]
    if len(idx0) < n_folds or len(idx1) < n_folds:
        return 50.0
    f0, f1 = np.array_split(idx0, n_folds), np.array_split(idx1, n_folds)
    accs = []
    for k in range(n_folds):
        te = np.sort(np.concatenate([f0[k], f1[k]]))
        tr = np.setdiff1d(np.arange(len(y_all)), te)
        if len(tr) < 6 or len(te) < 2:
            continue
        try:
            sc = StandardScaler().fit(feats_all[tr])
            clf = AdaptiveLDAClassifier(shrinkage="auto").fit(sc.transform(feats_all[tr]), y_all[tr])
            accs.append(balanced_accuracy_score(y_all[te], clf.predict(sc.transform(feats_all[te]))) * 100.0)
        except Exception:
            pass
    return float(np.mean(accs)) if accs else 50.0


def _regime(pair):
    return "B" if pair in set(CONFIG["CROSS_DATASET"]["regime_b_pairs"]) else "A"


def summarize_cross_dataset(df_sub):
    n_b, seed = boot_n(), CONFIG["SEED"]
    pair_rows = []
    for (pair, model), g in df_sub.groupby(["Pair", "Model"], sort=False):
        d_m, d_lo, d_hi = st.compute_bootstrap_ci(g["Delta_pp"].to_numpy(), n_b, seed)
        pair_rows.append({"Pair": pair, "Regime": _regime(pair), "Source": g["Source"].iloc[0], "Target": g["Target"].iloc[0],
                          "Model": model, "Role": g["Role"].iloc[0], "N_Subjects": int(len(g)),
                          "ZS_BAcc_Mean": float(g["ZS_BAcc"].mean()), "FT_BAcc_Mean": float(g["FT_BAcc"].mean()),
                          "Delta_Mean_pp": d_m, "Delta_CI_Lo": d_lo, "Delta_CI_Hi": d_hi,
                          "ZS_Pred_Class1_Pct_Mean": float(g["ZS_Pred_Class1_Pct"].mean()),
                          "ZS_Collapse_Index_Pct": float(g["ZS_Collapse_Index"].mean()),
                          "Mean_Abs_Logit_Bias": float(np.mean(np.abs(g["Tune_Logit_Bias"]))),
                          "Head_Decoupled_Rate": float(g["Head_Decoupled"].mean()), "Mean_W_DANN": float(g["W_DANN"].mean()),
                          "Head_Cos_Calib_Mean": float(g["Head_Cos_Calib"].mean())})
    e1 = pd.DataFrame(pair_rows)

    def clustered(g):
        uq = g.groupby("Target_Key", as_index=False).agg({"Target": "first", "ZS_BAcc": "mean", "FT_BAcc": "mean", "Delta_pp": "mean"})
        cl_m, cl_lo, cl_hi = st.compute_bootstrap_ci(uq["Delta_pp"].to_numpy(), n_b, seed)
        try:
            _, cl_p = wilcoxon(uq["ZS_BAcc"].to_numpy(), uq["FT_BAcc"].to_numpy())
            cl_p = 1.0 if np.isnan(cl_p) else float(cl_p)
        except ValueError:  # all differences zero
            cl_p = 1.0
        effs, ses = [], []
        for _, t_df in uq.groupby("Target"):
            if len(t_df) >= 2:
                tm, tlo, thi = st.compute_bootstrap_ci(t_df["Delta_pp"].to_numpy(), 2000, seed)
                effs.append(tm)
                ses.append(max((thi - tlo) / (2.0 * 1.96), 1e-4))
        re = st.dersimonian_laird_meta(effs, ses) if len(effs) >= 2 else None
        return uq, {"N_Rows": int(len(g)), "N_Unique_Targets": int(len(uq)), "N_Target_Datasets": int(uq["Target"].nunique()),
                    "ZS_Mean": float(uq["ZS_BAcc"].mean()), "FT_Mean": float(uq["FT_BAcc"].mean()),
                    "Clustered_Delta_pp": cl_m, "Clustered_CI_Lo": cl_lo, "Clustered_CI_Hi": cl_hi, "Clustered_Wilcoxon_p": cl_p,
                    "TargetRE_Delta_pp": re["pooled"] if re else np.nan, "TargetRE_HKSJ_CI_Lo": re["hksj_ci_lo"] if re else np.nan,
                    "TargetRE_HKSJ_CI_Hi": re["hksj_ci_hi"] if re else np.nan, "TargetRE_HKSJ_p": re["hksj_p_val"] if re else np.nan}

    e2_rows = []
    for model in E_MAIN_MODELS:
        g = df_sub[df_sub["Model"] == model]
        if len(g):
            e2_rows.append({"Model": model, **clustered(g)[1]})
    e2 = pd.DataFrame(e2_rows)
    if len(e2):
        e2["Clustered_Holm_p"] = st.holm_bonferroni_adjust(e2["Clustered_Wilcoxon_p"].tolist())
        e2["TargetRE_Holm_p"] = st.holm_bonferroni_adjust(e2["TargetRE_HKSJ_p"].fillna(1.0).tolist())

    e3_rows = []
    df = df_sub.copy()
    df["Regime"] = [_regime(p) for p in df["Pair"]]
    for regime in ("A", "B"):
        for model in E_MAIN_MODELS + list(E_EXPLORATORY.keys()):
            g = df[(df["Regime"] == regime) & (df["Model"] == model)]
            if len(g) == 0:
                continue
            _, res = clustered(g)
            row = {"Regime": regime, "Pairs": ";".join(sorted(g["Pair"].unique())), "N_Pairs": int(g["Pair"].nunique()),
                   "Model": model, "Role": g["Role"].iloc[0], **res, "Head_Decoupled_Rate": float(g["Head_Decoupled"].mean()),
                   "Mean_W_DANN": float(g["W_DANN"].mean())}
            if model in E_EXPLORATORY:
                ref = df[(df["Regime"] == regime) & (df["Model"] == E_EXPLORATORY[model])]
                a = g.groupby("Target_Key")["FT_BAcc"].mean()
                b = ref.groupby("Target_Key")["FT_BAcc"].mean()
                diff = (a - b.reindex(a.index)).dropna().to_numpy()
                v_m, v_lo, v_hi = st.compute_bootstrap_ci(diff, n_b, seed)
                row.update({"Reference": E_EXPLORATORY[model], "FT_Minus_Reference_pp": v_m,
                            "FT_Minus_Reference_CI_Lo": v_lo, "FT_Minus_Reference_CI_Hi": v_hi})
            e3_rows.append(row)
    return e1, e2, pd.DataFrame(e3_rows)


# =============================================================================================
# Stage E-4 conditions
# =============================================================================================
E4_CONDITIONS = OrderedDict([
    ("filter_only", "1 filter only (1-40 Hz IIR)"),
    ("baseline_only", "2 filter + baseline (-1, 0 s)"),
    ("ica_only", "3 filter + ICA (15 components)"),
    ("autoreject_only", "4 filter + Autoreject"),
    ("legacy_full", "5 legacy: FIR + ICA + Autoreject + baseline"),
])


def deps_d():
    import evaluation as ev
    return deps_b() + [_stage_d_unit, _prepare_dataset, _fit_target_only_fbcsp_lda, _fit_target_only_ts_lr, _bacc,
                       ev.split_subject_trials_fixed_eval, ev.split_subject_trials_prefix_budget, ev.fixed_tail_breakdown]


def _stage_d_unit(ds_name, budgets, offset):
    from evaluation import (fold_partition, fit_classical_model, classical_subject_probas, fit_deep_model, deep_subject_probas,
                            split_subject_trials_fixed_eval, fixed_tail_breakdown)
    X, y, groups, _, cov_cache = _prepare_dataset(ds_name)
    n_splits = min(CONFIG["TRAINING"]["n_splits"], len(np.unique(groups)))
    rows = []
    for fold, (train_idx, test_idx) in enumerate(fold_partition(groups, n_splits, None)):
        fold_seed = CONFIG["SEED"] + fold
        cm_f = fit_classical_model(M_FBCSP, cov_cache, y, groups, train_idx, fold_seed)
        cm_t = fit_classical_model(M_TS, cov_cache, y, groups, train_idx, fold_seed)
        dm = fit_deep_model(X, cov_cache, y, groups, train_idx, fold_seed)       # = the Stage B model (weight cache)
        test_groups = groups[test_idx]
        for sub in np.unique(test_groups):
            sub_gidx = test_idx[test_groups == sub]
            y_sub = y[sub_gidx]
            if len(sub_gidx) <= offset + 10:
                continue
            for b_trials in budgets:
                _, y_tune, _, y_eval, tune_gidx, eval_gidx = split_subject_trials_fixed_eval(
                    np.zeros(len(sub_gidx)), y_sub, n_calib_trials=b_trials, fixed_eval_offset=offset, idx_sub=sub_gidx)
                if len(y_eval) < 10 or len(np.unique(y_tune)) < 2:
                    continue
                grow = 1.0 + 0.012 * max(0, b_trials - 20)   # v3.5: target weight grows with the budget
                cf = classical_subject_probas(cm_f, cov_cache, tune_gidx, eval_gidx, y_tune, ratio_override=min(0.65, cm_f.target_ratio * grow))
                ct = classical_subject_probas(cm_t, cov_cache, tune_gidx, eval_gidx, y_tune, ratio_override=min(0.65, cm_t.target_ratio * grow))
                n_t = cf["n_t"]
                p_int_f = cm_f.lda.adapt_intercept_only(cf["Xt"], y_tune).predict_proba(cf["Xe"])
                p_to_f = _fit_target_only_fbcsp_lda(cf["aligned_fbcsp"][:, :n_t], y_tune, cf["aligned_fbcsp"][:, n_t:], seed=fold_seed)
                p_to_t = _fit_target_only_ts_lr(ct["aligned_mb"][:, :n_t], y_tune, ct["aligned_mb"][:, n_t:], seed=fold_seed)
                dp = deep_subject_probas(dm, cov_cache, X, tune_gidx, eval_gidx, y_tune)
                for label, pz, pf in ((D_FBCSP, cf["p_zs"], cf["p_ft"]), (D_FBCSP_INT, cf["p_zs"], p_int_f),
                                      (D_TO_FBCSP, cf["p_zs"], p_to_f), (D_TS, ct["p_zs"], ct["p_ft"]),
                                      (D_TO_TS, ct["p_zs"], p_to_t), (D_DANN, dp["p_zs"], dp["p_ft"])):
                    rows.append({"Dataset": ds_name, "Calib_Trials": int(b_trials), "Model": label, "Subject": int(sub),
                                 "Calib_Trials_Used": int(n_t), "Eval_Trials": int(len(y_eval)),
                                 "ZS_BAcc": _bacc(y_eval, pz) * 100.0, "FT_BAcc": _bacc(y_eval, pf) * 100.0})
    tail = fixed_tail_breakdown(y, groups, fixed_eval_offset=offset)
    tail_df = pd.DataFrame([{"Dataset": ds_name, **r, "N_Eligible": tail["n_eligible"], "N_Strict": tail["n_strict"],
                             "N_Too_Short": tail["n_too_short"]} for r in tail["rows"]])
    return {"subject_rows": pd.DataFrame(rows), "tail_audit": tail_df}


def stage_d_curve(ctx):
    subs, tails = [], []
    for u in units_d():
        print(f"\n [Stage D] {u.unit}: calibration budgets {u.args[1]}, evaluation on trials after index {u.args[2]}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"D / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            continue
        subs.append(out["subject_rows"])
        tails.append(out["tail_audit"])
    sub_rows = pd.concat(subs, ignore_index=True) if subs else pd.DataFrame()
    tail = pd.concat(tails, ignore_index=True) if tails else pd.DataFrame()
    curve, diffs = summarize_curve(sub_rows) if len(sub_rows) else (pd.DataFrame(), pd.DataFrame())
    save_table(curve, "D1_calibration_curve", ctx)
    save_table(diffs, "D2_paired_differences", ctx)
    save_table(tail, "D_fixed_tail_audit", ctx)
    return curve, diffs, tail


# =============================================================================================
# Stage E: cross-dataset transfer
# =============================================================================================
NOGRL_OVERRIDES = {"use_class_conditional_proto_loss": False, "use_multiscale_cnn": False, "use_channel_attention": False}


def _prepare_pair(src_spec, tgt_name, src_pack_override=None, src_cache_name=None):
    from data_io import load_or_build_dataset, align_datasets_to_common_intersection, pool_aligned_datasets, ensure_microvolt_scale
    from evaluation import prepare_global_covariance_cache
    src_parts = [p.strip() for p in src_spec.split("+")]
    packs = {k: load_or_build_dataset(k) for k in src_parts + [tgt_name]} if src_pack_override is None else \
        {"__src__": src_pack_override, tgt_name: load_or_build_dataset(tgt_name)}
    common_tmax = float(CONFIG["CROSS_DATASET"].get("common_active_tmax", 3.0))
    aligned, common_ch = align_datasets_to_common_intersection(packs, target_tmax=common_tmax)
    if src_pack_override is not None:
        src_pack = aligned["__src__"]
    elif len(src_parts) == 1:
        src_pack = aligned[src_parts[0]]
    else:
        src_pack = pool_aligned_datasets(aligned, src_parts, pool_name=f"Pool({'+'.join(src_parts)})")
    tgt_pack = aligned[tgt_name]
    X_src, y_src, g_src = ensure_microvolt_scale(src_pack["X"]), np.asarray(src_pack["y"], dtype=np.int64), np.asarray(src_pack["groups"])
    X_tgt, y_tgt, g_tgt = ensure_microvolt_scale(tgt_pack["X"]), np.asarray(tgt_pack["y"], dtype=np.int64), np.asarray(tgt_pack["groups"])
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X_src = X_src - np.mean(X_src, axis=1, keepdims=True)
        X_tgt = X_tgt - np.mean(X_tgt, axis=1, keepdims=True)
    src_cache = prepare_global_covariance_cache(X_src, y_src, g_src, use_ea=True, dataset_name=src_cache_name or src_pack["dataset"], ch_names=common_ch)
    tgt_cache = prepare_global_covariance_cache(X_tgt, y_tgt, g_tgt, use_ea=True, dataset_name=tgt_pack["dataset"], ch_names=common_ch)
    return {"X_src": X_src, "y_src": y_src, "g_src": g_src, "src_cache": src_cache,
            "X_tgt": X_tgt, "y_tgt": y_tgt, "g_tgt": g_tgt, "tgt_cache": tgt_cache, "common_ch": common_ch}


def _fit_source_models(pp):
    """Source models of one transfer pair, all trained on every source subject (seed = CONFIG SEED): FBCSP and
    TS-LDA with nested inner validation on the source subjects, EEGNet-DANN with an inner model, and the
    single-scale EEGNet without GRL (control) with the DANN's adaptation settings."""
    from evaluation import fit_classical_model, fit_deep_model
    seed = CONFIG["SEED"]
    cm_f = fit_classical_model(M_FBCSP, pp["src_cache"], pp["y_src"], pp["g_src"], None, seed)
    cm_t = fit_classical_model(M_TS, pp["src_cache"], pp["y_src"], pp["g_src"], None, seed)
    dm = fit_deep_model(pp["X_src"], pp["src_cache"], pp["y_src"], pp["g_src"], None, seed)
    ng = fit_deep_model(pp["X_src"], pp["src_cache"], pp["y_src"], pp["g_src"], None, seed, use_dann=False,
                        fixed_hp=(dm.target_ratio, dm.blend_alpha), overrides=NOGRL_OVERRIDES)
    return cm_f, cm_t, dm, ng


def deps_e():
    return deps_b() + [_stage_e_unit, _prepare_pair, _fit_source_models, _within_subject_probe, _bacc]


def _stage_e_unit(src_spec, tgt_name):
    from models import AdaptiveLDAClassifier
    from evaluation import split_subject_trials, classical_subject_probas, deep_subject_probas
    from data_io import subject_number
    exp = CONFIG["EXPLORATORY"]
    pair_label = f"{src_spec} -> {tgt_name}"
    pp = _prepare_pair(src_spec, tgt_name)
    cm_f, cm_t, dm, ng = _fit_source_models(pp)
    w_src_head = np.asarray(dm.model.src_feat_lda_.coef_, dtype=np.float64)
    ew = CONFIG["ENSEMBLE_WEIGHTS"]
    X_tgt, y_tgt, g_tgt, tgt_cache = pp["X_tgt"], pp["y_tgt"], pp["g_tgt"], pp["tgt_cache"]
    all_idx = np.arange(len(X_tgt))
    rows = []
    for sub in np.unique(g_tgt):
        s_mask = (g_tgt == sub)
        y_sub = y_tgt[s_mask]
        if int(s_mask.sum()) < 5:
            continue
        _, y_tune, _, y_eval, tune_gidx, eval_gidx = split_subject_trials(np.zeros(int(s_mask.sum())), y_sub, idx_sub=all_idx[s_mask])
        if len(y_eval) == 0 or len(np.unique(y_tune)) < 2:
            continue
        cf = classical_subject_probas(cm_f, tgt_cache, tune_gidx, eval_gidx, y_tune)
        ct = classical_subject_probas(cm_t, tgt_cache, tune_gidx, eval_gidx, y_tune)
        dp = deep_subject_probas(dm, tgt_cache, X_tgt, tune_gidx, eval_gidx, y_tune)
        raw_ev, raw_tu = dp["raw_e"], dp["raw_t"]
        p_zs_d, p_zs_tu, p_ft_d = dp["p_zs"], dp["p_zs_calib"], dp["p_ft"]
        eps_tu = np.clip(p_zs_tu[:, 1], 1e-5, 1.0 - 1e-5)
        tune_logit_bias = float(np.mean(np.log(eps_tu / (1.0 - eps_tu))))
        eps_ev = np.clip(p_zs_d[:, 1], 1e-5, 1.0 - 1e-5)
        p1c = 1.0 / (1.0 + np.exp(-(np.log(eps_ev / (1.0 - eps_ev)) - tune_logit_bias)))
        p_zs_d_centred = np.column_stack([1.0 - p1c, p1c])
        try:
            probe = AdaptiveLDAClassifier(shrinkage="auto").fit(dm.model.feat_scaler_.transform(raw_tu), y_tune)
            p_probe = probe.predict_proba(dm.model.feat_scaler_.transform(raw_ev))
            cos_head = st.cosine_similarity(w_src_head, probe.coef_)
        except Exception:
            p_probe, cos_head = np.full((len(y_eval), 2), 0.5), np.nan
        probe_5f = _within_subject_probe(np.vstack([raw_tu, raw_ev]), np.concatenate([y_tune, y_eval]), n_folds=5)
        head_cos_ft = dp["head_cos"]
        dn = deep_subject_probas(ng, tgt_cache, X_tgt, tune_gidx, eval_gidx, y_tune)
        p_zs_ng, p_ft_ng = dn["p_zs"], dn["p_ft"]

        p_zs_ens = ew["tri_fbcsp"] * cf["p_zs"] + ew["tri_dann"] * p_zs_d + ew["tri_riemann"] * ct["p_zs"]
        p_ft_ens = ew["tri_fbcsp"] * cf["p_ft"] + ew["tri_dann"] * p_ft_d + ew["tri_riemann"] * ct["p_ft"]

        # Exploratory gating (decided from the 20 calibration trials only)
        brier = {M_FBCSP: st.brier_score_binary(cf["p_zs_calib"][:, 1], y_tune),
                 M_TS: st.brier_score_binary(ct["p_zs_calib"][:, 1], y_tune),
                 M_DANN: st.brier_score_binary(p_zs_tu[:, 1], y_tune)}
        w = st.brier_softmax_weights(brier, tau=exp["brier_tau"], invalid_threshold=exp["brier_invalid_threshold"])
        pred_tu = np.argmax(p_zs_tu, axis=1)
        zs_cal_bacc_d = 0.5 * (np.mean(pred_tu[y_tune == 0] == 0) + np.mean(pred_tu[y_tune == 1] == 1))
        cos_for_gate = cos_head if np.isfinite(cos_head) else -1.0
        decouple = bool((cos_for_gate < exp["head_gate_cos_threshold"]) or (zs_cal_bacc_d < exp["head_gate_zs_bacc_floor"]))
        p_ft_d_gate = p_probe if decouple else p_ft_d
        p_ft_brier = w[M_FBCSP] * cf["p_ft"] + w[M_DANN] * p_ft_d + w[M_TS] * ct["p_ft"]
        p_ft_both = w[M_FBCSP] * cf["p_ft"] + w[M_DANN] * p_ft_d_gate + w[M_TS] * ct["p_ft"]

        sub_int = subject_number(sub)
        common = {"Pair": pair_label, "Source": src_spec, "Target": tgt_name, "Subject": sub_int,
                  "Target_Key": f"{tgt_name}_S{sub_int:03d}", "Calib_Trials": int(len(y_tune)), "Eval_Trials": int(len(y_eval)),
                  "Brier_FBCSP": brier[M_FBCSP], "Brier_TS": brier[M_TS], "Brier_DANN": brier[M_DANN],
                  "W_FBCSP": w[M_FBCSP], "W_TS": w[M_TS], "W_DANN": w[M_DANN], "Head_Cos_Calib": cos_head,
                  "Head_Cos_After_FT": head_cos_ft, "DANN_ZS_Calib_BAcc": float(zs_cal_bacc_d), "Head_Decoupled": decouple}
        entries = [
            (M_FBCSP, cf["p_zs"], cf["p_ft"], None, "primary"), (M_TS, ct["p_zs"], ct["p_ft"], None, "primary"),
            (M_DANN, p_zs_d, p_ft_d, None, "primary"), (E_LOGIT, p_zs_d_centred, p_ft_d, None, "control"),
            (E_NOGRL, p_zs_ng, p_ft_ng, None, "control"), (E_PROBE_CAL, p_probe, p_probe, None, "control"),
            (E_PROBE_5F, p_probe, p_probe, probe_5f, "control"), (E_ENS, p_zs_ens, p_ft_ens, None, "primary"),
            (E_GATE_DANN, p_zs_d, p_ft_d_gate, None, "exploratory"), (E_GATE_BRIER, p_zs_ens, p_ft_brier, None, "exploratory"),
            (E_GATE_BOTH, p_zs_ens, p_ft_both, None, "exploratory"),
        ]
        for name, pz, pf, override, role in entries:
            zs_pred, ft_pred = np.argmax(pz, axis=1), np.argmax(pf, axis=1)
            zs_b = float(override) if override is not None else _bacc(y_eval, pz) * 100.0
            ft_b = float(override) if override is not None else _bacc(y_eval, pf) * 100.0
            zc1, fc1 = float(np.mean(zs_pred == 1)) * 100.0, float(np.mean(ft_pred == 1)) * 100.0
            rows.append({**common, "Model": name, "Role": role, "ZS_BAcc": zs_b, "FT_BAcc": ft_b, "Delta_pp": ft_b - zs_b,
                         "ZS_Pred_Class1_Pct": zc1, "FT_Pred_Class1_Pct": fc1,
                         "ZS_Collapse_Index": abs(zc1 - 50.0) * 2.0, "FT_Collapse_Index": abs(fc1 - 50.0) * 2.0,
                         "Tune_Logit_Bias": tune_logit_bias if "DANN" in name else 0.0})
    return {"subject_rows": pd.DataFrame(rows), "pair_info": pd.DataFrame([{
        "Pair": pair_label, "Common_Channels": len(pp["common_ch"]), "Channel_List": ",".join(pp["common_ch"]),
        "Source_Subjects": int(len(np.unique(pp["g_src"]))), "Source_Trials": int(len(pp["y_src"])),
        "Target_Subjects": int(len(np.unique(g_tgt))), "Samples": int(X_tgt.shape[2]),
        "FBCSP_K": cm_f.cfg["k"], "TS_K": cm_t.cfg["k"],
        "DANN_Target_Ratio": dm.target_ratio, "DANN_Blend_Alpha": dm.blend_alpha,
        "DANN_Inner_Val_Subjects": dm.info.get("n_inner_val", 0)}])}


def stage_e_cross_dataset(ctx):
    subs, infos = [], []
    for u in units_e():
        print(f"\n [Stage E] {u.args[0]} -> {u.args[1]}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"E / {u.args[0]} -> {u.args[1]}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            continue
        subs.append(out["subject_rows"])
        infos.append(out["pair_info"])
    df_sub = pd.concat(subs, ignore_index=True) if subs else pd.DataFrame()
    info = pd.concat(infos, ignore_index=True) if infos else pd.DataFrame()
    e1, e2, e3 = summarize_cross_dataset(df_sub) if len(df_sub) else (pd.DataFrame(),) * 3
    save_table(df_sub, "E_subject_rows", ctx)
    save_table(info, "E_pair_info", ctx)
    save_table(e1, "E1_pair_summary", ctx)
    save_table(e2, "E2_clustered", ctx)
    save_table(e3, "E3_regime_summary", ctx)
    return e1, e2, e3


# =============================================================================================
# Stage E-4: PhysionetMI preprocessing control (source PhysionetMI under 5 preprocessing conditions)
# =============================================================================================
def deps_e4():
    return deps_b() + [_stage_e4_unit, _prepare_pair, _fit_source_models, _within_subject_probe, _bacc]


def _stage_e4_unit(mode, tgt_name):
    from data_io import load_physionet_variant, load_legacy_full_physionet, subject_number
    from models import AdaptiveLDAClassifier
    from evaluation import split_subject_trials, classical_subject_probas, deep_subject_probas
    src_pack = load_legacy_full_physionet() if mode == "legacy_full" else load_physionet_variant(mode)
    pp = _prepare_pair("PhysionetMI", tgt_name, src_pack_override=src_pack, src_cache_name=f"PhysionetMI_{mode}_to_{tgt_name}")
    cm_f, cm_t, dm, ng = _fit_source_models(pp)
    w_src = {M_DANN: np.asarray(dm.model.src_feat_lda_.coef_, dtype=np.float64), E_NOGRL: np.asarray(ng.model.src_feat_lda_.coef_, dtype=np.float64)}
    X_tgt, y_tgt, g_tgt, tgt_cache = pp["X_tgt"], pp["y_tgt"], pp["g_tgt"], pp["tgt_cache"]
    all_idx = np.arange(len(X_tgt))
    rows = []
    for sub in np.unique(g_tgt):
        s_mask = (g_tgt == sub)
        y_sub = y_tgt[s_mask]
        if int(s_mask.sum()) < 5:
            continue
        _, y_tune, _, y_eval, tune_gidx, eval_gidx = split_subject_trials(np.zeros(int(s_mask.sum())), y_sub, idx_sub=all_idx[s_mask])
        if len(y_eval) == 0 or len(np.unique(y_tune)) < 2:
            continue
        cf = classical_subject_probas(cm_f, tgt_cache, tune_gidx, eval_gidx, y_tune)
        ct = classical_subject_probas(cm_t, tgt_cache, tune_gidx, eval_gidx, y_tune)
        res = {M_FBCSP: (cf["p_zs"], cf["p_ft"]), M_TS: (ct["p_zs"], ct["p_ft"])}
        cos = {}
        p5 = np.nan
        for label, mdl in ((M_DANN, dm), (E_NOGRL, ng)):
            dp = deep_subject_probas(mdl, tgt_cache, X_tgt, tune_gidx, eval_gidx, y_tune)
            res[label] = (dp["p_zs"], dp["p_ft"])
            all_raw = np.vstack([dp["raw_t"], dp["raw_e"]])
            all_y = np.concatenate([y_tune, y_eval])
            if label == M_DANN:
                p5 = _within_subject_probe(all_raw, all_y, n_folds=5)
            try:  # oracle head: LDA on all of this subject's trials, compared with the source head
                tgt_lda = AdaptiveLDAClassifier(shrinkage="auto").fit(mdl.model.feat_scaler_.transform(all_raw), all_y)
                cos[label] = st.cosine_similarity(w_src[label], tgt_lda.coef_)
            except Exception:
                cos[label] = np.nan
        for label, (pz, pf) in res.items():
            rows.append({"Factor_Mode": mode, "Condition": E4_CONDITIONS[mode], "Target": tgt_name, "Model": label,
                         "Subject": subject_number(sub),
                         "ZS_BAcc": _bacc(y_eval, pz) * 100.0, "FT_BAcc": _bacc(y_eval, pf) * 100.0, "Head_Cosine_Oracle": cos.get(label, np.nan)})
        rows.append({"Factor_Mode": mode, "Condition": E4_CONDITIONS[mode], "Target": tgt_name, "Model": E_PROBE_5F,
                     "Subject": subject_number(sub), "ZS_BAcc": p5, "FT_BAcc": p5, "Head_Cosine_Oracle": np.nan})
    return {"subject_rows": pd.DataFrame(rows), "source_info": pd.DataFrame([{
        "Factor_Mode": mode, "Target": tgt_name, "Source_Subjects": int(len(np.unique(pp["g_src"]))),
        "Source_Trials": int(len(pp["y_src"])), "Common_Channels": len(pp["common_ch"])}])}


def stage_e4_preprocessing(ctx):
    subs, skipped, infos = [], [], []
    for u in units_e4():
        mode, tgt = u.args
        print(f"\n [Stage E-4] PhysionetMI [{mode}] -> {tgt}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
            subs.append(out["subject_rows"])
            if "source_info" in out:
                infos.append(out["source_info"])
        except FileNotFoundError as e:
            skipped.append({"Factor_Mode": mode, "Target": tgt, "Reason": str(e)})
            print(f" [skip] {mode} -> {tgt}: {e}")
        except Exception as e:
            if "DataNotFoundError" in str(e) or "not found" in str(e):
                skipped.append({"Factor_Mode": mode, "Target": tgt, "Reason": str(e)})
                print(f" [skip] {mode} -> {tgt}: {e}")
                continue
            ctx.failures[f"E-4 / {mode} -> {tgt}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
    df_sub = pd.concat(subs, ignore_index=True) if subs else pd.DataFrame()
    rows = []
    if len(df_sub):
        for (mode, tgt, model), g in df_sub.groupby(["Factor_Mode", "Target", "Model"], sort=False):
            rows.append({"Factor_Mode": mode, "Condition": g["Condition"].iloc[0], "Target": tgt, "Model": model,
                         "N_Subjects": int(len(g)), "ZS_BAcc_Mean": float(g["ZS_BAcc"].mean()), "FT_BAcc_Mean": float(g["FT_BAcc"].mean()),
                         "Delta_Mean_pp": float((g["FT_BAcc"] - g["ZS_BAcc"]).mean()), "Head_Cosine_Oracle_Mean": float(g["Head_Cosine_Oracle"].mean())})
    summ = pd.DataFrame(rows)
    save_table(df_sub, "E4_subject_rows", ctx)
    save_table(summ, "E4_preprocessing_control", ctx)
    save_table(pd.concat(infos, ignore_index=True) if infos else pd.DataFrame(), "E4_source_info", ctx)
    save_table(pd.DataFrame(skipped), "E4_skipped_conditions", ctx)
    return summ


# =============================================================================================
# Stage R: reproducibility check (inside the run)
# =============================================================================================
R_COLS = ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Swapped_BAcc", "Swapped_SameFold_BAcc", "Zero_Shot_AUC", "Fine_Tuned_AUC",
          "Zero_Shot_Brier", "Fine_Tuned_Brier"]


def _stage_r_unit(ds_name):
    """Recomputes the Stage B evaluation of one dataset with the EEGNet weight cache switched off (every network is
    trained again), in its own process when --workers > 1. Compared with Stage B in stage_r_summary()."""
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    prev = RUNTIME.get("model_cache", True)
    RUNTIME["model_cache"] = False
    try:
        X, y, groups, ch_names, _ = load_dataset(ds_name)
        res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=True)
    finally:
        RUNTIME["model_cache"] = prev
    return {"subject_scores": res["df"]}


def stage_r_reproducibility(ctx, df_b):
    rows = []
    for u in units_r():
        print(f"\n [Stage R] {u.unit}: Stage B evaluation recomputed without the weight cache")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
        except Exception as e:
            ctx.failures[f"R / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            continue
        rep = out["subject_scores"]
        unit_csv = os.path.join(PATHS["subject_tables"], f"B__{_safe(u.unit)}__subject_scores.csv")
        ref = read_csv_safe(unit_csv)   # the Stage B unit output, written the same way as the R output
        if len(ref) == 0 and df_b is not None and len(df_b):
            ref = df_b[df_b["Dataset"] == u.unit]
        if len(ref) == 0 or len(rep) == 0:
            rows.append({"Dataset": u.unit, "Status": "not compared (no Stage B rows)"})
            continue
        mg = ref.merge(rep, on=["Dataset", "Model", "Subject"], suffixes=("_B", "_R"))
        cols = [c for c in R_COLS if f"{c}_B" in mg.columns and f"{c}_R" in mg.columns]
        diffs = np.nanmax(np.abs(np.column_stack([mg[f"{c}_B"].to_numpy(float) - mg[f"{c}_R"].to_numpy(float) for c in cols])), axis=1) if cols else np.array([])
        mx = float(np.nanmax(diffs)) if len(diffs) else np.nan
        status = "identical" if mx == 0.0 else ("equal within 1e-9" if mx < 1e-9 else "DIFFERENT")
        rows.append({"Dataset": u.unit, "Rows_Compared": int(len(mg)), "Rows_Stage_B": int(len(ref)), "Columns": ";".join(cols),
                     "Max_Abs_Diff": mx, "Rows_Different": int((diffs > 1e-9).sum()) if len(diffs) else 0, "Status": status})
    out = pd.DataFrame(rows)
    save_table(out, "R_reproducibility", ctx)
    return out


# =============================================================================================
# Stage F: held-out datasets (only with --run-heldout)
# =============================================================================================
def _stage_f_unit(ds_name):
    from data_io import load_dataset
    from evaluation import evaluate_cross_subject
    X, y, groups, ch_names, _ = load_dataset(ds_name)
    res = evaluate_cross_subject(X, y, groups, dataset_name=ds_name, ch_names=ch_names, collect_variants=False)
    return {"subject_scores": res["df"], "summary": pd.DataFrame(res["summary_rows"])}


def stage_f_heldout(ctx):
    rows = []
    for u in units_f():
        print(f"\n [Stage F] held-out dataset {u.unit}")
        try:
            out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
            rows.append(out["summary"])
        except Exception as e:
            ctx.failures[f"F / {u.unit}"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
    df = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    save_table(df, "F_heldout_summary", ctx)
    return df
