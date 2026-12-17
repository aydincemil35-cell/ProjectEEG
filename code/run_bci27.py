"""
ProjectEEG releases 4.9.0-4.9.3 - the run of the leakage and unit-error study (docs/LEAKAGE_PLAN_BCI27.md, section 10): import,
input check, frozen check, the unit list and its order, collection, the lock, the git gate and the completeness gate.
Outputs go to results_bci2027/ (smoke: results_smoke/bci27/), caches to data/cache_bci2027/ (main.py sets the folders).
Release 4.9.2: git_text / load_git_record (the report-only run reports the recorded git state) and the run record
logs/bci27_run.json (whether the last unit run computed C2); no change to the units, their keys or the lock.
Release 4.9.3: git_text names later runs that were not committed and pushed or ran at another HEAD, live_git_text (the
state at --report-only, recorded nowhere); completeness() checks the exact row composition, the total and finite C3
parts on axis L; no change to the units, their keys or the lock.
"""
import os
import json
import inspect
import subprocess
from datetime import datetime

import numpy as np
import pandas as pd

import config
from config import PATHS, RUNTIME
from stages import Unit, run_unit, save_table
import bci27_settings as bs
from bci27_settings import BCI27

STAGE = "BCI27"
TABLES = {"rows": "BCI27_rows", "training": "BCI27_training"}


def frozen_check():
    return bs.frozen_check()


def smoke():
    return bool(RUNTIME.get("smoke"))


# =============================================================================================
# Import and inputs (plan 10)
# =============================================================================================
def data_dir():
    return os.path.join(PATHS["data"], BCI27["folders"]["data"])


def record_path():
    return os.path.join(data_dir(), "bci27_import.json")


def _rel_to_data(rel):
    parts = str(rel).replace("\\", "/").split("/")
    return os.path.join(PATHS["data"], *(parts[1:] if parts and parts[0] == "data" else parts))


def _v47_manifest_ok(man):
    import build47
    want = BCI27["v47"]["manifest_hash"]
    return man is not None and man.get("manifest_hash") == want and build47.manifest_hash(man) == want


def _v47_entries(man):
    """[(rel, sha256, session, subject)] of the usable XEnvHybridGraz files of the sessions of plan 3."""
    e = (man.get("datasets") or {}).get(BCI27["v47"]["dataset"]) or {}
    out = []
    for s, v in sorted((e.get("subjects") or {}).items(), key=lambda kv: int(kv[0])):
        for ses in BCI27["v47"]["sessions"]:
            r = (v.get("sessions") or {}).get(ses) or {}
            if r.get("status") == "usable":
                out.append(("data/" + str(r["file"]).replace("\\", "/"), r.get("sha256"), ses, int(s)))
    return out


def import_inputs(sources):
    """Copies every input of plan 3 from the given project folders into this project's data/, each checked against its
    SHA-256 (the source folders are only read). Returns (exit code, rows)."""
    import build48
    sources = [os.path.abspath(s) for s in sources]
    rows, files = [], []
    for ds, f in BCI27["checkpoints"].items():
        ok, status = build48._place(sources, f["file"], f["sha256"], _rel_to_data(f["file"]))
        rows.append({"Item": f"{ds} session 1", "Ok": ok, "Status": status})
        files.append({"kind": "checkpoint", "dataset": ds, "file": f["file"], "sha256": f["sha256"], "ok": ok})
    rel = BCI27["v47"]["manifest"]
    man, man_src = None, None
    for s in sources:
        p = os.path.join(s, *rel.split("/"))
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as fh:
                cand = json.load(fh)
            if _v47_manifest_ok(cand):
                man, man_src = cand, p
                break
    if man is None:
        rows.append({"Item": "v4.7 manifest", "Ok": False,
                     "Status": f"{rel} with hash {BCI27['v47']['manifest_hash']} not found in the given folders"})
    else:
        dst = _rel_to_data(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        want_sha = build48.sha256_file(man_src)
        ok, status = build48._place([os.path.dirname(os.path.dirname(man_src))], rel, want_sha, dst)
        rows.append({"Item": "v4.7 manifest", "Ok": ok, "Status": status})
        files.append({"kind": "v47 manifest", "dataset": BCI27["v47"]["dataset"], "file": rel, "sha256": want_sha, "ok": ok})
        entries = _v47_entries(man)
        for ses, n_want in BCI27["v47"]["sessions"].items():
            n = sum(1 for e in entries if e[2] == ses)
            rows.append({"Item": f"XEnvHybridGraz {ses}: usable subject-sessions in the manifest", "Ok": n == n_want,
                         "Status": f"{n} (plan: {n_want})"})
        bad = []
        for rel_f, sha, ses, sub in entries:
            ok_f, st = build48._place(sources, rel_f, sha, _rel_to_data(rel_f))
            files.append({"kind": "v47 file", "dataset": BCI27["v47"]["dataset"], "session": ses, "subject": sub,
                          "file": rel_f, "sha256": sha, "ok": ok_f})
            if not ok_f:
                bad.append(f"{ses} sub-{sub}: {st}")
        rows.append({"Item": f"XEnvHybridGraz files ({len(entries)})", "Ok": not bad,
                     "Status": "all in place" if not bad else f"{len(bad)} not placed (first: {bad[0]})"})
    complete = all(r["Ok"] for r in rows)
    if complete:
        os.makedirs(data_dir(), exist_ok=True)
        rec = {"version": BCI27["version"], "written": datetime.now().isoformat(timespec="seconds"),
               "settings_hash": bs.settings_hash(), "files": files}
        rec["record_hash"] = record_hash(rec)
        with open(record_path(), "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=2)
    return (0 if complete else 2), rows


def record_hash(rec):
    import hashlib
    core = {k: v for k, v in rec.items() if k not in ("written", "record_hash")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:12]


def load_record():
    try:
        with open(record_path(), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def check_inputs():
    """(ok, rows, record): the import record and every imported file with its SHA-256 (plan 10)."""
    import build48
    rec = load_record()
    if rec is None:
        return False, [{"Item": "import record", "Ok": False,
                        "Status": f"{record_path()} missing: run  python code/main.py --bci27-import <folders>  first"}], None
    rows = [{"Item": "import record", "Ok": rec.get("record_hash") == record_hash(rec),
             "Status": "own hash as written" if rec.get("record_hash") == record_hash(rec) else "own hash differs"}]
    for ds, f in BCI27["checkpoints"].items():
        p = _rel_to_data(f["file"])
        ok = os.path.exists(p) and build48.sha256_file(p) == f["sha256"]
        rows.append({"Item": f"{ds} session 1", "Ok": ok, "Status": "SHA-256 as frozen" if ok else "missing or differs"})
    p = _rel_to_data(BCI27["v47"]["manifest"])
    man = None
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            man = json.load(fh)
    ok_m = _v47_manifest_ok(man)
    rows.append({"Item": "v4.7 manifest", "Ok": ok_m, "Status": f"hash {BCI27['v47']['manifest_hash']}" if ok_m else
                 "missing or hash differs"})
    if ok_m:
        entries = _v47_entries(man)
        bad = [f"{ses} sub-{sub}" for rel_f, sha, ses, sub in entries
               if not os.path.exists(_rel_to_data(rel_f)) or build48.sha256_file(_rel_to_data(rel_f)) != sha]
        counts = {ses: sum(1 for e in entries if e[2] == ses) for ses in BCI27["v47"]["sessions"]}
        ok_c = counts == dict(BCI27["v47"]["sessions"])
        rows.append({"Item": "XEnvHybridGraz files", "Ok": not bad and ok_c,
                     "Status": (f"{len(entries)} files, SHA-256 as the manifest" if not bad else f"{len(bad)} missing or "
                                f"differ (first: {bad[0]})") + ("" if ok_c else f"; counts {counts}")})
    return all(r["Ok"] for r in rows), rows, rec


# =============================================================================================
# Units (plan 10: real errors, axis U, axis L seed 1, axis L seeds 2-3, C2)
# =============================================================================================
def deps():
    """Functions whose source enters every unit key: every function and class of bci27.py and the frozen functions it
    calls outside the core modules (which enter through the core hash)."""
    import bci27
    import partb
    import partb_models
    import partb_spd
    import unit472
    import build472
    out = []
    for _, obj in sorted(vars(bci27).items()):
        if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == "bci27":
            out.append(obj)
    out += [partb.fit_tsmnet, partb_models.TSMNetWrapper, partb_models.TSMNetModule, partb_spd.domain_stats,
            partb_spd.tangent_features, unit472.clamp_share, unit472.p1_sd, build472.r1_factor, build472.rescale,
            build472.median_trial_sd]
    return out


def pool_subjects():
    """{dataset: sorted subject ids} of the injection pool, read from the labels of the imported checkpoint without the
    EEG array (no filtering, nothing written; release 4.9.1). Same subjects as bci27.pool_data: the smoke limit of
    data_io._limit_subjects (first N subject numbers) first, then the v4.8 exclusions."""
    import bci27
    import data_io
    out = {}
    for ds in BCI27["pool"]:
        path, _ = data_io._find_dataset_checkpoint(ds, config.CONFIG["DATASETS"].get(ds, {}))
        want = BCI27["checkpoints"][ds]["sha256"]
        if path is None or not bci27._sha_checked(path, want):
            raise RuntimeError(f"{ds}: the session-1 checkpoint ({path}) is not the imported one (SHA-256 {want[:12]})")
        _, groups, _ = data_io._read_npz_labels(path, ds)
        subs = sorted({int(data_io.subject_number(x)) for x in groups})
        n_max = RUNTIME.get("max_subjects_per_dataset")
        if n_max:
            subs = subs[:int(n_max)]
        excluded = {int(x) for x in BCI27["excluded"][ds]}
        out[ds] = [x for x in subs if x not in excluded]
    return out


def seed_targets(subs):
    k = int(BCI27["smoke"]["seed_targets_per_dataset"]) if smoke() else int(BCI27["seed_targets_per_dataset"])
    pos = sorted({int(round(x)) for x in np.linspace(0, len(subs) - 1, k)})
    return [subs[p] for p in pos]


def real_targets():
    """{set: [targets]} of real errors (i); in the smoke test only the members present in the loaded data."""
    import bci27
    out = {}
    for name in BCI27["real"]["leak_sets"]:
        members = bci27.pair_members(name)
        if smoke():
            have = set(bci27.subjects_of(bci27.real_data(name, "kept")["groups"]))
            members = [m for m in members if m in have and all(p in have for p in bci27.partners(name, m))]
        out[name] = members
    return out


def units(subs=None, with_c2=True, targets=None):
    """The ordered unit list. subs: {dataset: subjects} (pool_subjects()); targets: real_targets()."""
    import bci27
    subs = subs if subs is not None else pool_subjects()
    targets = targets if targets is not None else real_targets()
    d = deps()
    reps = int(BCI27["smoke"]["replicates"]) if smoke() else int(BCI27["replicates"])
    n_folds = int(BCI27["smoke"]["n_folds"]) if smoke() else int(BCI27["n_folds"])
    out = []
    R = BCI27["real"]
    for name, tl in targets.items():
        for t in tl:
            out.append(Unit(STAGE, f"RL_{name}_sub{t}", bci27.rl_unit, d, (name, t)))
    sets = [(n, ("kept", "removed")) for n in R["leak_sets"]] + [(R["unit_set"]["name"], ("raw", "corrected"))]
    for name, states in sets:
        if name in targets and not targets[name] and smoke():
            continue
        for st in states:
            for r in range(reps):
                for k in range(n_folds):
                    out.append(Unit(STAGE, f"RU_{name}_{st}_rep{r + 1}_fold{k + 1}", bci27.ru_unit, d, (name, st, r, k)))
    for ds in BCI27["pool"]:
        for r in range(reps):
            for k in range(n_folds):
                out.append(Unit(STAGE, f"U_{ds}_rep{r + 1}_fold{k + 1}", bci27.u_unit, d, (ds, r, k)))
    loso = {ds: (s[:int(BCI27["smoke"]["loso_targets"])] if smoke() else list(s)) for ds, s in subs.items()}
    for ds in BCI27["pool"]:
        for t in loso[ds]:
            out.append(Unit(STAGE, f"L_{ds}_sub{t}_seed1", bci27.l_unit, d, (ds, t, 0, ("C0", "C1", "C3"))))
    for step_i, step in enumerate(BCI27["extra_seed_steps"]):
        for ds in BCI27["pool"]:
            for t in seed_targets(subs[ds]):
                out.append(Unit(STAGE, f"L_{ds}_sub{t}_seed{step_i + 2}", bci27.l_unit, d, (ds, t, step, ("C0", "C1", "C3"))))
    if with_c2:
        for ds in BCI27["pool"]:
            for t in loso[ds]:
                out.append(Unit(STAGE, f"C2_{ds}_sub{t}", bci27.l_unit, d, (ds, t, 0, ("C2",))))
    return out


def collect(ctx, unit_list, on_unit=None):
    """Runs (or reloads) every unit in order; failures go to ctx.failures and the run goes on. Returns the tables."""
    parts = {k: [] for k in TABLES}
    n = len(unit_list)
    for i, u in enumerate(unit_list):
        print(f"\n [{STAGE}] {i + 1}/{n} {u.unit}   ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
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
        if on_unit is not None:
            on_unit(i, u)
    tables = {}
    for k, name in TABLES.items():
        df = pd.concat(parts[k], ignore_index=True) if parts[k] else pd.DataFrame()
        save_table(df, name, ctx)
        tables[k] = df
    return tables


# =============================================================================================
# Completeness gate
# =============================================================================================
def completeness(tables, failures, unit_list, subs, smoke_run=False, targets=None):
    """(ok, table), plan 10 ("every unit, every row finite, subject counts of section 3"): no unit failed; no duplicated
    row; every BAcc, Brier and P1_SD finite, and the TSMNet clamp share; real errors (i): every target x in/out x model
    once; real errors (ii): per set, state, replicate and model every subject of the state once, the same subjects in
    every replicate and model, removed = kept without the pair members, corrected = raw; axis L: every target x
    condition x model once for seed 1, every seed target x seed 2-3 x condition x network once; axis U: every subject
    once per replicate, condition, EA setting and model; the pool and real sets have the subject counts of plan 3 (not
    in the smoke test). Release 4.9.1 added the real errors, seeds 2-3, P1_SD/clamp share and the duplicate checks."""
    import bci27
    rows = [{"Check": "no unit failed", "Expected": 0, "Found": len(failures), "Ok": not failures}]
    df = tables.get("rows")
    if df is None or len(df) == 0:
        rows.append({"Check": "rows", "Expected": "rows", "Found": 0, "Ok": False})
        return False, pd.DataFrame(rows)

    def add(check, expected, found, ok):
        rows.append({"Check": check, "Expected": expected, "Found": found, "Ok": bool(ok)})

    key = ["Axis", "Set", "Condition", "EA", "Model", "Seed", "Replicate", "Fold", "Subject", "Role"]
    n_dup = int(df[key].astype(str).duplicated().sum())
    add("no duplicated row (axis, set, condition, EA, model, seed, replicate, fold, subject, role)", 0, n_dup, n_dup == 0)
    fin = np.isfinite(df["BAcc"].astype(float)) & np.isfinite(df["Brier"].astype(float))
    add("every BAcc and Brier score finite", 0, int((~fin).sum()), fin.all())
    sd_ok = np.isfinite(df["P1_SD"].astype(float))
    add("every P1_SD finite (G1b)", 0, int((~sd_ok).sum()), sd_ok.all())
    tsm = df[df["Model"] == bci27.M_TSM]
    cl_ok = np.isfinite(tsm["Clamp_Share"].astype(float))
    add("every TSMNet clamp share finite (G2)", 0, int((~cl_ok).sum()), cl_ok.all())
    if not smoke_run:
        for ds in BCI27["pool"]:
            add(f"{ds}: subjects (plan 3)", BCI27["n"][ds], len(subs[ds]), len(subs[ds]) == BCI27["n"][ds])

    def count(d, **eq):
        m = np.ones(len(d), dtype=bool)
        for c, v in eq.items():
            m &= (d[c].astype(float) == float(v)).to_numpy() if c in ("Seed", "Replicate", "Subject") else \
                (d[c] == v).to_numpy()
        return int(m.sum())

    names = {u.unit for u in unit_list}
    exp = {}        # release 4.9.3 (D1): expected rows per (axis, set, condition, EA, model, seed of axis L)

    def want(axis, s, c, ea, m, seed, n):
        if n:
            k_ = (axis, s, c, ea, m, seed)
            exp[k_] = exp.get(k_, 0) + int(n)

    # real errors (i)
    targets = targets if targets is not None else {}
    rl = df[df["Axis"] == "RL"]
    bad = sum(int(count(rl, Set=name, Condition=st, Model=m, Subject=t) != 1)
              for name, tl in targets.items() for t in tl for st in ("in", "out") for m in bci27.ALL_MODELS)
    n_rl = sum(len(tl) for tl in targets.values())
    add(f"real errors (i): every target ({n_rl}) x in/out x model once", 0, bad, bad == 0 and
        sum(1 for n in names if n.startswith("RL_")) == n_rl)
    if any(n.startswith("RL_") for n in names):
        for name, tl in targets.items():
            for st in ("in", "out"):
                for m in bci27.ALL_MODELS:
                    want("RL", name, st, "natural", m, "-", len(tl))
    # real errors (ii)
    ru = df[df["Axis"] == "RU"]
    R = BCI27["real"]
    reps = int(BCI27["smoke"]["replicates"]) if smoke_run else int(BCI27["replicates"])
    sets = [(n, ("kept", "removed")) for n in R["leak_sets"]] + [(R["unit_set"]["name"], ("raw", "corrected"))]
    for name, states in sets:
        if not any(n.startswith(f"RU_{name}_") for n in names):
            continue
        subj = {}
        bad = 0
        for st in states:
            seen = None
            for r in range(1, reps + 1):
                for m in bci27.ALL_MODELS:
                    x = ru[(ru["Set"] == name) & (ru["Condition"] == st) & (ru["Model"] == m) &
                           (ru["Replicate"].astype(float) == r)]
                    s_ = x["Subject"].astype(int).tolist()
                    bad += int(len(s_) != len(set(s_)) or not s_ or (seen is not None and set(s_) != seen))
                    seen = set(s_) if seen is None else seen
            subj[st] = seen or set()
        if name in R["leak_sets"]:
            bad += int(subj["removed"] != subj["kept"] - set(bci27.pair_members(name)))
        else:
            bad += int(subj["corrected"] != subj["raw"])
        add(f"real errors (ii) {name}: every subject once per state x replicate x model", 0, bad, bad == 0)
        for st in states:
            for m in bci27.ALL_MODELS:
                want("RU", name, st, "natural", m, "-", reps * len(subj[st]))
        if not smoke_run and name in R["n"]:
            got = len(subj[states[0]])
            add(f"real errors {name}: subjects (plan 3)", R["n"][name], got, got == R["n"][name])
    # axis L
    lax = df[df["Axis"] == "L"]
    want_l = {ds: list(s[:int(BCI27["smoke"]["loso_targets"])] if smoke_run else s) for ds, s in subs.items()}
    conds = ["C0", "C1", "C3"] + (["C2"] if any(n.startswith("C2_") for n in names) else [])
    bad = 0
    for ds in BCI27["pool"]:
        l1 = lax[(lax["Set"] == ds) & (lax["Seed"].astype(float) == 1)]
        for c in conds:
            for m in bci27.ALL_MODELS:
                x = l1[(l1["Condition"] == c) & (l1["Model"] == m)]["Subject"].astype(int).tolist()
                bad += int(sorted(x) != sorted(want_l[ds]))
    add(f"axis L seed 1: every target x {'/'.join(conds)} x model once", 0, bad, bad == 0)
    for ds in BCI27["pool"]:
        for c in conds:
            for m in bci27.ALL_MODELS:
                want("L", ds, c, "natural", m, 1, len(want_l[ds]))
    bad = 0
    n_seed = 0
    conds_s = ["C0", "C1", "C3"]        # the extra seeds have no C2 (plan 5)
    for ds in BCI27["pool"]:
        st_ = seed_targets(subs[ds])
        for k in range(2, 2 + len(BCI27["extra_seed_steps"])):
            for c in conds_s:
                for m in bci27.NETWORKS:
                    want("L", ds, c, "natural", m, k, len(st_))
        for t in st_:
            for k in range(2, 2 + len(BCI27["extra_seed_steps"])):
                n_seed += 1
                for c in conds_s:
                    for m in bci27.NETWORKS:
                        bad += int(count(lax, Set=ds, Seed=k, Condition=c, Model=m, Subject=t) != 1)
    n_c2_extra = int(((lax["Condition"] == "C2") & (lax["Seed"].astype(float) != 1)).sum())
    add(f"axis L seeds 2-{1 + len(BCI27['extra_seed_steps'])}: every seed target ({n_seed} target-seeds) x "
        f"{'/'.join(conds_s)} x network once", 0, bad + n_c2_extra, bad + n_c2_extra == 0)
    # axis U
    u = df[df["Axis"] == "U"]
    bad = 0
    for ds in BCI27["pool"]:
        for cond in BCI27["u_conditions"]["classical"]:
            models = list(bci27.ALL_MODELS) if cond in BCI27["u_conditions"]["networks"] else list(bci27.CLASSICAL)
            for ea in ("on", "off"):
                for m in models:
                    for r in range(1, reps + 1):
                        x = u[(u["Set"] == ds) & (u["Condition"] == cond) & (u["EA"] == ea) & (u["Model"] == m) &
                              (u["Replicate"].astype(float) == r)]
                        ok = len(x) == len(subs[ds]) and set(x["Subject"].astype(int)) == set(subs[ds])
                        bad += int(not ok)
                    want("U", ds, cond, ea, m, "-", reps * len(subs[ds]))
    add("axis U: every subject once per replicate x condition x EA x model", 0, bad, bad == 0)
    # release 4.9.3 (D1): no row outside the plan (a stray condition, set, EA setting or model, for example C2 rows in a
    # run without C2), the exact number of rows, and finite copied/other accuracies on axis L (C3 parts)
    seed_col = df["Seed"].astype(float).to_numpy()
    got = {}
    for ax, s, c, ea, m, sd in zip(df["Axis"], df["Set"], df["Condition"], df["EA"], df["Model"], seed_col):
        k_ = (ax, s, c, ea, m, int(sd) if (ax == "L" and np.isfinite(sd)) else "-")
        got[k_] = got.get(k_, 0) + 1
    differ = [k_ for k_ in sorted(set(exp) | set(got), key=str) if exp.get(k_, 0) != got.get(k_, 0)]
    first = [f"{'/'.join(str(x) for x in k_)}: expected {exp.get(k_, 0)}, found {got.get(k_, 0)}" for k_ in differ[:3]]
    add("exact composition: rows per (axis, set, condition, EA, model, seed) as planned", 0,
        f"{len(differ)} group(s) differ" + (f" (e.g. {'; '.join(first)})" if first else ""), not differ)
    n_exp = sum(exp.values())
    add("total rows", n_exp, len(df), len(df) == n_exp)
    lx = df[df["Axis"] == "L"]
    fin_l = np.isfinite(lx["BAcc_Copied"].astype(float)) & np.isfinite(lx["BAcc_Rest"].astype(float))
    add("axis L: every BAcc_Copied and BAcc_Rest finite (C3 parts)", 0, int((~fin_l).sum()), bool(fin_l.all()))
    out = pd.DataFrame(rows)
    return bool(out["Ok"].all()), out


# =============================================================================================
# Lock
# =============================================================================================
def lock_path():
    return os.path.join(PATHS["logs"], "bci27_lock.json")


def lock_content(rec, ctx, unit_list):
    _, rows = frozen_check()
    return {"plan_hash": bs.plan_hash(), "bci27_settings_hash": bs.settings_hash(),
            "import_record_hash": (rec or {}).get("record_hash"), "frozen": {n: b for n, _, b in rows},
            "core_code_hash": ctx.core_code_hash, "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in unit_list}}


def check_or_write_lock(rec, ctx, unit_list, write=True):
    """A lock written for the full unit list (with C2) covers a run without C2: the units present must match."""
    want = lock_content(rec, ctx, unit_list)
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if k != "unit_keys" and have.get(k) != v]
        hk = have.get("unit_keys") or {}
        diff = [u for u, k in want["unit_keys"].items() if hk.get(u) != k]
        if diff:
            notes.append(f"unit keys differ from the lock ({len(diff)} units; first: {diff[0]})")
        return not notes, have, notes
    if not write:
        return False, None, ["no lock in this results folder: nothing to report"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    return True, out, []


# =============================================================================================
# Git gate (plan 10): read-only git queries, never a commit or a push
# =============================================================================================
def _git(*args):
    """Read-only git query (copy of run48._git of release 4.8.2, kept here so that the gate does not depend on an
    unfrozen module; release 4.9.1)."""
    try:
        out = subprocess.run(["git", *args], cwd=config.PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=20)
        return out.returncode, out.stdout.decode("utf-8", "replace").strip()
    except Exception as ex:
        return -1, f"{type(ex).__name__}"


def _porcelain_path(line):
    """The path of one line of `git status --porcelain` ('XY path' or 'XY old -> new'; the first line may have lost its
    leading space to strip()). Copy of run48._porcelain_path of release 4.8.2."""
    parts = line.strip().split(None, 1)
    path = parts[1] if len(parts) > 1 else ""
    if " -> " in path:
        path = path.split(" -> ")[-1]
    return path.strip().strip('"').replace("\\", "/")


def git_state():
    st = {"checked": datetime.now().isoformat(timespec="seconds"), "plan": BCI27["plan_file"]}
    rel = BCI27["plan_file"]
    rc, head = _git("rev-parse", "HEAD")
    if rc != 0:
        return dict(st, ok=False, head=None, reason="not a git repository, or git is not on PATH")
    st["head"] = head
    rc_t, _ = _git("ls-files", "--error-unmatch", rel)
    st["plan_tracked"] = rc_t == 0
    rc_d, _ = _git("diff", "--quiet", "HEAD", "--", rel)
    st["plan_clean"] = rc_d == 0
    _, br = _git("branch", "-r", "--contains", "HEAD")
    st["remote_branches"] = [b.strip() for b in br.splitlines() if b.strip()]
    st["pushed"] = bool(st["remote_branches"])
    _, unc = _git("status", "--porcelain", "--", "code", "docs", "tests", "README.md")
    st["uncommitted"] = [x for x in unc.splitlines() if x.strip()][:50]
    code_docs = [_porcelain_path(x) for x in st["uncommitted"]]
    code_docs = [x for x in code_docs if x.startswith(("code/", "docs/"))]
    st["uncommitted_code_docs"] = code_docs
    reasons = []
    if not st["plan_tracked"]:
        reasons.append(f"{rel} is not committed")
    elif not st["plan_clean"]:
        reasons.append(f"{rel} differs from the last commit")
    if code_docs:
        reasons.append(f"{len(code_docs)} file(s) under code/ or docs/ not committed ({', '.join(code_docs[:5])}"
                       + (", ..." if len(code_docs) > 5 else "") + ")")
    if not st["pushed"]:
        reasons.append("the last commit is not on a remote branch (not pushed, or not fetched)")
    return dict(st, ok=not reasons, reason="; ".join(reasons))


def git_record_path():
    return os.path.join(PATHS["logs"], "bci27_git.json")


def _state_text(st):
    return (f"HEAD {st.get('head')}; " + ("committed and pushed" if st.get("ok") else
            ("NOT verified (--bci27-skip-git-check): " if st.get("skipped") else "") + str(st.get("reason"))))


def git_text(rec):
    """One line for the report from a git record: the first state that passed or skipped the gate (HEAD and 'committed
    and pushed', or 'NOT verified (--bci27-skip-git-check)' with the reason; release 4.9.2: the same text in a run and
    in --report-only), then the later runs of the folder (release 4.9.3): any later run that was not committed and
    pushed, or ran at another HEAD, is named, so a resumed run on uncommitted code is never shown as 'committed and
    pushed' only."""
    if not rec:
        return "not recorded (no logs/bci27_git.json)"
    text = _state_text(rec)
    later = [x for x in (rec.get("later") or []) if isinstance(x, dict)]
    if later:
        dirty = [x for x in later if not x.get("ok")]
        moved = [x for x in later if x.get("head") != rec.get("head")]
        if dirty or moved:
            parts = []
            if dirty:
                parts.append(f"{len(dirty)} NOT committed and pushed (last: {_state_text(dirty[-1])})")
            if moved:
                heads = sorted({str(x.get("head")) for x in moved})
                parts.append(f"{len(moved)} at another HEAD ({', '.join(heads)})")
            text += f"; LATER RUNS ({len(later)}): " + "; ".join(parts)
        else:
            text += f"; later runs ({len(later)}): same HEAD, committed and pushed"
    return text


def live_git_text():
    """Release 4.9.3: the git state at the time of --report-only (read-only git queries, nothing recorded)."""
    return _state_text(git_state())


def load_git_record():
    p = git_record_path()
    if not os.path.exists(p):
        return None
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def run_record_path():
    return os.path.join(PATHS["logs"], "bci27_run.json")


def write_run_record(skip_c2):
    """Release 4.9.2: what the last unit run of this results folder computed (with or without C2), so that
    --report-only checks completeness against it instead of against its own command line."""
    p = run_record_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump({"skip_c2": bool(skip_c2), "written": datetime.now().isoformat(timespec="seconds")}, fh, indent=2)


def load_run_record():
    p = run_record_path()
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as fh:
            rec = json.load(fh)
        return rec if isinstance(rec.get("skip_c2"), bool) else None
    except Exception:
        return None


def record_git(state):
    p = git_record_path()
    have = None
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as fh:
                have = json.load(fh)
        except Exception:
            have = None
    rec = have if have else dict(state)
    if have:
        rec.setdefault("later", []).append(state)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return rec
