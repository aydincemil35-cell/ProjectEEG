"""
ProjectEEG v4.8 - the run of the descriptive analysis (docs/DESCRIPTIVE_PLAN_V48.md, sections 2, 5, 6 and 9): frozen check,
units (72: one per dataset and replicate for the 15 project datasets, one per dataset-session and replicate for the v4.7
data), Stage R, their collection, the lock, the completeness gate, the reproduction check and the record of the public
commit of the plan. Every output goes to results_v48/ and every cache to data/cache_v48/ (main.py sets the folders).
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
import v48_settings as v8
from v48_settings import V48

STAGE = "V48"
TABLES = {"arms": "V48_arms", "subjects": "V48_subjects", "health": "V48_health", "training": "V48_tsmnet_diagnostics",
          "timing": "V48_timing"}
# smoke test (stand-in data; numbers are not results): one dataset of each kind, one replicate
SMOKE = {"cold": ["Dreyer2023"], "two_session": ["Lee2019_MI", "Pan2025"], "v47": ["XEnvGraz"]}


def frozen_check():
    return v8.frozen_check()


def deps_v48():
    """Functions whose source enters every unit key: those of the v4.7.2 unit (run472.deps_v472, which holds the v4.7
    and v4.6 unit functions) plus unit46, unit48 and build48's loaders."""
    import run472
    import unit46
    import unit48
    import build48
    out = list(run472.deps_v472())
    for mod, name in ((unit46, "unit46"), (unit48, "unit48")):
        for _, obj in sorted(vars(mod).items()):
            if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == name and obj not in out:
                out.append(obj)
    out += [build48.load_session1, build48.load_session2, build48._drop, build48.excluded_subjects, build48.expected_sha]
    import session2
    import build46
    out += [session2.load_session2, build46.load_session2]
    return out


def smoke():
    return bool(RUNTIME.get("smoke"))


def n_reps():
    return 1 if smoke() else int(V48["replicates"])


def cold_datasets():
    return list(SMOKE["cold"]) if smoke() else list(V48["cold"])


def two_session_datasets():
    return list(SMOKE["two_session"]) if smoke() else list(V48["two_session"])


def v47_datasets():
    return list(SMOKE["v47"]) if smoke() else list(V48["v47"])


def v47_sessions(man472):
    import build472
    return [(ds, ses) for ds in v47_datasets() for ses in build472.sessions_of(ds, man472)]


def unit_name(kind, ds, ses, r, man472=None):
    import build48
    import build472
    if kind == "v47":
        return f"{ds}_{ses}_rep{r + 1}_{build472.session_digest(ds, ses, man472)}"
    return f"{ds}_rep{r + 1}_{build48.input_digest(ds)}"


def units_v48(man472):
    """Stage R units first (plan 5), then the rest in a fixed order."""
    import unit48
    import unit472
    deps = deps_v48()
    out = []
    for r in range(n_reps()):
        for ds in two_session_datasets():
            out.append(Unit(STAGE, unit_name("two", ds, None, r), unit48.two_session_unit, deps, (ds, r), cost=1.0))
        for ds in cold_datasets():
            out.append(Unit(STAGE, unit_name("cold", ds, None, r), unit48.cold_unit, deps, (ds, r), cost=1.0))
        for ds, ses in v47_sessions(man472):
            out.append(Unit(STAGE, unit_name("v47", ds, ses, r, man472), unit472.v472_unit, deps, (ds, ses, r), cost=1.0))
    first = stage_r_names(man472)
    return sorted(out, key=lambda u: (u.unit not in first, out.index(u)))


def stage_r_names(man472):
    names = []
    for ds, ses, rep in V48["reproduction"]["stage_r"]:
        if ses is None and ds in two_session_datasets():
            names.append(unit_name("two", ds, None, rep - 1))
        elif ses is not None and ds in v47_datasets():
            names.append(unit_name("v47", ds, ses, rep - 1, man472))
    return names


def kind_of(ds):
    if ds in V48["v47"]:
        return "v4.7"
    return "two-session" if ds in V48["two_session"] else "single-session"


# plan 7, last line: not computed for v4.8 (known float32 defect, v4.6 results section 7). The frozen v4.6 and v4.7.2
# unit code that Stage R reproduces computes them inside the unit (cross_session.subject_probabilities,
# unit472.v472_unit), so the per-unit files keep them; they are left out of V48_subjects.csv and of every analysis.
NOT_REPORTED = ("Reference_Drift", "Reference_Drift_S1", "Reference_Drift_S2", "Session_Shift")


def normalise(k, df):
    """One layout for the three kinds of unit: Session as text ('1', '2' or the v4.7 label), a Kind column; the v4.7
    unit's health rows are taken from its subject rows; the columns of NOT_REPORTED are dropped."""
    if df is None or len(df) == 0:
        return df
    d = df.drop(columns=[c for c in NOT_REPORTED if c in df.columns])
    if "Session" in d.columns:
        d["Session"] = d["Session"].astype(str)
    if "Dataset" in d.columns:
        d["Kind"] = d["Dataset"].map(kind_of)
    return d


def health_from_v47(subjects):
    cols = ["Dataset", "Session", "Replicate", "Fold", "Subject", "Clamp_Share", "G2_Flag"]
    if subjects is None or len(subjects) == 0:
        return pd.DataFrame(columns=cols)
    return subjects[[c for c in cols if c in subjects.columns]].copy()


def run_one(ctx, u):
    out = run_unit(ctx, u.stage, u.unit, u.fn, u.deps, *u.args)
    if u.fn.__name__ == "v472_unit":
        out = dict(out)
        out["health"] = health_from_v47(out.get("subjects"))
    return {k: normalise(k, out.get(k)) for k in TABLES}


def stage_collect(ctx, man472, only=None):
    parts = {k: [] for k in TABLES}
    for u in units_v48(man472):
        if only is not None and u.unit not in only:
            continue
        print(f"\n [{STAGE}] {u.unit}")
        try:
            out = run_one(ctx, u)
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
        if only is None:
            save_table(df, name, ctx)
        tables[k] = df
    return tables


# =============================================================================================
# Reproduction check (plan 5)
# =============================================================================================
def _keyed(df, keys, cols):
    d = df.copy()
    for k in keys:
        d[k] = d[k].astype(str)
    return d.set_index(keys)[cols]


def compare_rows(found, locked, keys, label):
    """One row: rows of the locked table, rows found, missing, extra, largest absolute differences of BAcc and Brier."""
    tol = float(V48["reproduction"]["tolerance"])
    cols = ["BAcc", "Brier"]
    a, b = _keyed(locked, keys, cols), _keyed(found, keys, cols)
    dup = int(a.index.duplicated().sum() + b.index.duplicated().sum())
    a, b = a[~a.index.duplicated()], b[~b.index.duplicated()]
    common = a.index.intersection(b.index)
    miss, extra = len(a.index.difference(b.index)), len(b.index.difference(a.index))
    diffs = {}
    for c in cols:
        x, y = a.loc[common, c].astype(float).to_numpy(), b.loc[common, c].astype(float).to_numpy()
        both_nan = np.isnan(x) & np.isnan(y)
        d = np.where(both_nan, 0.0, np.abs(x - y))
        diffs[c] = float(np.nanmax(np.where(np.isnan(d), np.inf, d))) if len(d) else 0.0
    ok = miss == 0 and extra == 0 and dup == 0 and len(common) > 0 and all(v <= tol for v in diffs.values())
    return {"Check": label, "Locked_Rows": int(len(a)), "Found_Rows": int(len(b)), "Missing": miss, "Extra": extra,
            "Duplicated_Keys": dup, "Max_Abs_Diff_BAcc": diffs["BAcc"], "Max_Abs_Diff_Brier": diffs["Brier"],
            "Tolerance": tol, "Ok": bool(ok)}


def locked_tables():
    import build48
    return {n: pd.read_csv(build48.locked_path(n)) for n in V48["locked_tables"]}


V46_KEYS = ["Dataset", "Replicate", "Subject", "Session", "Model", "Arm"]
V472_KEYS = ["Dataset", "Session", "Replicate", "Subject", "Model", "Arm"]


def reproduction(arms, locked, scope=None):
    """Rows of the v4.6 datasets against V46_arms.csv and the v4.7 rows of replicates 1-3 against those of V472_arms.csv.
    scope: None (everything) or the Stage R units [(dataset, session or None, replicate)]."""
    rows = []
    v46 = V48["reproduction"]["v46_datasets"]
    L46, L472 = locked["V46_arms"], locked["V472_arms"]
    L472 = L472[L472["Replicate"].astype(int) <= int(V48["replicates"])]
    a = arms.copy()
    a["Replicate"] = a["Replicate"].astype(int)
    if scope is None:
        for ds in v46:
            rows.append(compare_rows(a[a["Dataset"] == ds], L46[L46["Dataset"] == ds], V46_KEYS, f"v4.6 {ds}"))
        for ds in V48["v47"]:
            rows.append(compare_rows(a[a["Dataset"] == ds], L472[L472["Dataset"] == ds], V472_KEYS, f"v4.7.2 {ds}, replicates 1-3"))
    else:
        for ds, ses, rep in scope:
            if ses is None:
                f = a[(a["Dataset"] == ds) & (a["Replicate"] == rep)]
                l_ = L46[(L46["Dataset"] == ds) & (L46["Replicate"].astype(int) == rep)]
                rows.append(compare_rows(f, l_, V46_KEYS, f"Stage R: v4.6 {ds} replicate {rep}"))
            else:
                f = a[(a["Dataset"] == ds) & (a["Session"].astype(str) == ses) & (a["Replicate"] == rep)]
                l_ = L472[(L472["Dataset"] == ds) & (L472["Session"].astype(str) == ses) & (L472["Replicate"].astype(int) == rep)]
                rows.append(compare_rows(f, l_, V472_KEYS, f"Stage R: v4.7.2 {ds} {ses} replicate {rep}"))
    df = pd.DataFrame(rows)
    return bool(len(df) and df["Ok"].all()), df


def partb_comparison(arms, locked):
    """Plan 5, last item (reported, no stop): the rows of v4.5 Part B that hold the same quantity. Lee2019_MI has the same
    54 subjects (every system of v4.8, both sessions, 3 replicates); Stieger2021 has N 59 here against 60 in Part B
    (sub-33 excluded by R6), so the training subjects of its folds differ and its rows are not comparable."""
    import unit46
    L = (locked or {}).get("V45B_arms")
    if L is None or arms is None or len(arms) == 0:
        return pd.DataFrame()
    systems = set(unit46.V46["models"]) | {unit46.SYSTEM, unit46.COMPARATOR}
    a = arms[arms["Dataset"] == "Lee2019_MI"]
    lk = L[(L["Dataset"] == "Lee2019_MI") & L["Model"].isin(systems)]
    rows = [compare_rows(a, lk, V46_KEYS, "v4.5 Part B Lee2019_MI (reported, no stop)")]
    rows.append({"Check": "v4.5 Part B Stieger2021", "Locked_Rows": int((L["Dataset"] == "Stieger2021").sum()),
                 "Found_Rows": int((arms["Dataset"] == "Stieger2021").sum()), "Missing": np.nan, "Extra": np.nan,
                 "Duplicated_Keys": np.nan, "Max_Abs_Diff_BAcc": np.nan, "Max_Abs_Diff_Brier": np.nan,
                 "Tolerance": np.nan, "Ok": np.nan,
                 "Note": "not comparable: N 59 here against 60 in Part B (sub-33 excluded by R6)"})
    return pd.DataFrame(rows)


# =============================================================================================
# Completeness gate (plan 6)
# =============================================================================================
def completeness(tables, failures, smoke_run=False):
    """(ok, table): no unit failed; every evaluated subject-session has the six systems x every arm of its session with a
    finite BAcc and Brier score in every replicate; the subjects per dataset-session are those of the plan (not in the
    smoke test); TSMNet's smallest eigenvalue at least 0.9 x 1e-4 in every fold."""
    import unit46
    rows = []
    systems = set(unit46.V46["models"]) | {unit46.SYSTEM, unit46.COMPARATOR}
    rows.append({"Dataset": "-", "Session": "-", "Check": "no unit failed", "Expected": 0, "Found": len(failures),
                 "Ok": not failures})
    arms = tables.get("arms")
    reps = list(range(1, n_reps() + 1))
    if arms is None or len(arms) == 0:
        rows.append({"Dataset": "-", "Session": "-", "Check": "arms table", "Expected": "rows", "Found": 0, "Ok": False})
        return False, pd.DataFrame(rows)
    a = arms.copy()
    a["Session"] = a["Session"].astype(str)
    for (ds, ses), d in a.groupby(["Dataset", "Session"]):
        want_arms = V48["arms_s2"] if ses == "2" else V48["arms_s1"]
        n_sub = d["Subject"].nunique()
        bad = 0
        for sub, ds_ in d.groupby("Subject"):
            for r in reps:
                x = ds_[ds_["Replicate"].astype(int) == r]
                cells = {(m, aa) for m, aa, b, s in zip(x["Model"], x["Arm"], x["BAcc"], x["Brier"])
                         if np.isfinite(float(b)) and np.isfinite(float(s))}
                if not {(m, aa) for m in systems for aa in want_arms} <= cells:
                    bad += 1
        rows.append({"Dataset": ds, "Session": ses, "Check": "every system x arm finite in every replicate",
                     "Expected": 0, "Found": bad, "Ok": bad == 0})
        if not smoke_run:
            want = V48["expected"]["n"].get(f"{ds}|{ses}")
            rows.append({"Dataset": ds, "Session": ses, "Check": "evaluated subjects (plan 3.4)", "Expected": want,
                         "Found": int(n_sub), "Ok": want == int(n_sub)})
    if not smoke_run:
        have = {f"{ds}|{ses}" for ds, ses in a.groupby(["Dataset", "Session"]).groups}
        for k in sorted(set(V48["expected"]["n"]) - have):
            rows.append({"Dataset": k.split("|")[0], "Session": k.split("|")[1], "Check": "evaluated subjects (plan 3.4)",
                         "Expected": V48["expected"]["n"][k], "Found": 0, "Ok": False})
    tr = tables.get("training")
    if tr is not None and len(tr) and "Min_Eigenvalue" in tr.columns:
        t = tr[tr.get("N_Matrices", pd.Series(1, index=tr.index)).fillna(0).astype(float) > 0]
        low = t[t["Min_Eigenvalue"].astype(float) < float(V48["completeness_min_eigenvalue"])]
        rows.append({"Dataset": "-", "Session": "-", "Check": "TSMNet smallest eigenvalue >= 0.9 x 1e-4 in every fold",
                     "Expected": 0, "Found": int(len(low)), "Ok": len(low) == 0})
    df = pd.DataFrame(rows)
    return bool(df["Ok"].all()), df


# =============================================================================================
# Lock
# =============================================================================================
def lock_path():
    return os.path.join(PATHS["logs"], "v48_lock.json")


def lock_content(rec, man472, ctx, preflight_digest):
    _, rows = frozen_check()
    return {"plan_hash": v8.plan_hash(), "v48_settings_hash": v8.v48_settings_hash(),
            "import_record_hash": (rec or {}).get("record_hash"), "v472_manifest_hash": (man472 or {}).get("manifest_hash"),
            "preflight": preflight_digest, "frozen": {n: b for n, _, b in rows}, "core_code_hash": ctx.core_code_hash,
            "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in units_v48(man472)}}


def check_or_write_lock(rec, man472, ctx, preflight_digest, write=True):
    want = lock_content(rec, man472, ctx, preflight_digest)
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if have.get(k) != v and
                 not (k == "preflight" and v is None)]
        return not notes, have, notes
    if not write:
        return False, None, ["no lock in this results folder (results_v48/logs/v48_lock.json): nothing to report"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    return True, out, []


def preflight_digest(check):
    import hashlib
    if check is None or len(check) == 0:
        return None
    payload = check[["Item", "Found", "Ok"]].astype(str).values.tolist()
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()[:12]


# =============================================================================================
# Public commit of the plan (plan section 9): read-only git queries, never a commit or a push
# =============================================================================================
def _git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=config.PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=20)
        return out.returncode, out.stdout.decode("utf-8", "replace").strip()
    except Exception as ex:
        return -1, f"{type(ex).__name__}"


def _porcelain_path(line):
    """The path of one line of `git status --porcelain` ('XY path' or 'XY old -> new'; the first line may have lost its
    leading space to strip())."""
    parts = line.strip().split(None, 1)
    path = parts[1] if len(parts) > 1 else ""
    if " -> " in path:
        path = path.split(" -> ")[-1]
    return path.strip().strip('"').replace("\\", "/")


def git_state():
    """{'head', 'plan_tracked', 'plan_clean', 'pushed', 'remote_branches', 'uncommitted', 'ok', 'reason'}."""
    rel = V48["plan_file"]
    st = {"checked": datetime.now().isoformat(timespec="seconds"), "plan": rel}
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
    # plan section 9: the plan AND the code are committed and pushed; a changed or new file under code/ or docs/ stops
    # the run (tests/ and README.md are recorded only)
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
    return os.path.join(PATHS["logs"], "v48_git.json")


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


def analyse(ctx, tables, man472, preflight, locked):
    import analysis48 as an
    res = an.run_analysis(tables, man472, preflight, locked, smoke_run=smoke())
    for k, name in an.TABLE_NAMES.items():
        if k in res and res[k] is not None:
            save_table(res[k], name, ctx)
    return res
