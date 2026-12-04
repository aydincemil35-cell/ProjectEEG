"""
ProjectEEG v4.7.2 - the run on the corrected data (docs/CONFIRMATORY_PLAN_V47_AMENDMENT_1.md, sections 2, 4 and 5): frozen
check, units (one dataset x one session x one replicate, all 90), their collection, the lock, the completeness gate of the
v4.7 plan (section 4, unchanged: run47.completeness) and the record of the public commit of the amendment.
Every output goes to results_v472/ and every cache to data/cache_v472/ (main.py sets the folders).
"""
import os
import json
import inspect
import subprocess
from datetime import datetime

import pandas as pd

import config
from config import PATHS, RUNTIME
from stages import Unit, run_unit, save_table
import v47_settings as v7
import v472_settings as v72
from v472_settings import V472

STAGE = "V472"
TABLES = {"arms": "V472_arms", "subjects": "V472_subjects", "training": "V472_tsmnet_diagnostics", "timing": "V472_timing"}


def frozen_check():
    return v72.frozen_check()


def deps_v472():
    """Functions whose source enters every unit key: those of the v4.7 unit (run47.deps_v47 without build47's loaders) and
    this release's unit and loaders."""
    import run47
    import unit472
    import build472
    import loaders47
    out = [d for d in run47.deps_v47() if getattr(d, "__module__", "") != "build47"]
    for _, obj in sorted(vars(unit472).items()):
        if (inspect.isfunction(obj) or inspect.isclass(obj)) and getattr(obj, "__module__", "") == "unit472":
            out.append(obj)
    out += [build472.load_session, build472.session_files, build472._root]
    assert loaders47.sha256_file in out
    return out


def n_reps(man=None):
    return v7.n_replicates(smoke=bool((man or {}).get("smoke") or RUNTIME.get("smoke")))


def datasets_to_run(man):
    from v47_settings import V47
    inc = set((man or {}).get("included", []))
    return [d for d in V47["datasets"] if d in inc]


def unit_list(man):
    import build472
    return [(ds, ses) for ds in datasets_to_run(man) for ses in build472.sessions_of(ds, man)]


def unit_name(ds, ses, r, man):
    import build472
    return f"{ds}_{ses}_rep{r + 1}_{build472.session_digest(ds, ses, man)}"


def units_v472(man):
    import unit472
    deps = deps_v472()
    out = []
    for ds, ses in unit_list(man):
        for r in range(n_reps(man)):
            name = unit_name(ds, ses, r, man)
            after = [(STAGE, unit_name(ds, ses, 0, man))] if r > 0 else []
            out.append(Unit(STAGE, name, unit472.v472_unit, deps, (ds, ses, r), after=after, cost=1.0))
    return out


def stage_collect(ctx, man):
    parts = {k: [] for k in TABLES}
    for u in units_v472(man):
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


# =============================================================================================
# Lock (one manifest, amendment, plan, settings, frozen system and unit code per results folder)
# =============================================================================================
def lock_path():
    return os.path.join(PATHS["logs"], "v472_lock.json")


def lock_content(man, ctx):
    _, rows = frozen_check()
    return {"manifest_hash": man.get("manifest_hash"), "source_manifest_hash": man.get("source_manifest_hash"),
            "amendment_hash": v72.amendment_hash(), "v472_settings_hash": v72.settings_hash(), "plan_hash": v7.plan_hash(),
            "settings_hash": v7.settings_hash(), "test_set": man.get("test_set"), "frozen": {n: b for n, _, b in rows},
            "core_code_hash": ctx.core_code_hash, "config_hash": ctx.config_hash,
            "unit_keys": {u.unit: ctx.unit_key(u.stage, u.unit, list(u.deps) + [u.fn]) for u in units_v472(man)}}


def check_or_write_lock(man, ctx, write=True):
    """Returns (ok, lock, notes); write=False (report-only mode): a missing lock is refused, never written."""
    want = lock_content(man, ctx)
    p = lock_path()
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            have = json.load(fh)
        notes = [f"{k} differs from the lock" for k, v in want.items() if have.get(k) != v]
        return not notes, have, notes
    if not write:
        return False, None, ["no lock in this results folder (results_v472/logs/v472_lock.json): nothing to report"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rec = dict(want, code_release=config.CODE_RELEASE, written=datetime.now().isoformat(timespec="seconds"))
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    return True, rec, []


# =============================================================================================
# Public commit of the amendment (amendment section 2): read-only git queries, never a commit or a push
# =============================================================================================
def _git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=config.PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=20)
        return out.returncode, out.stdout.decode("utf-8", "replace").strip()
    except Exception as ex:
        return -1, f"{type(ex).__name__}"


def git_state():
    """{'head', 'amendment_tracked', 'amendment_clean', 'pushed', 'remote_branches', 'uncommitted', 'ok', 'reason'}.
    'pushed' = HEAD is contained in a remote-tracking branch of this clone (as of its last fetch or push)."""
    rel = V472["amendment_file"]
    st = {"checked": datetime.now().isoformat(timespec="seconds"), "amendment": rel}
    rc, head = _git("rev-parse", "HEAD")
    if rc != 0:
        return dict(st, ok=False, head=None, reason="not a git repository, or git is not on PATH")
    st["head"] = head
    rc_t, _ = _git("ls-files", "--error-unmatch", rel)
    st["amendment_tracked"] = rc_t == 0
    rc_d, _ = _git("diff", "--quiet", "HEAD", "--", rel)
    st["amendment_clean"] = rc_d == 0
    _, br = _git("branch", "-r", "--contains", "HEAD")
    st["remote_branches"] = [b.strip() for b in br.splitlines() if b.strip()]
    st["pushed"] = bool(st["remote_branches"])
    _, unc = _git("status", "--porcelain", "--", "code", "docs", "tests", "README.md")
    st["uncommitted"] = [x for x in unc.splitlines() if x.strip()][:50]
    reasons = []
    if not st["amendment_tracked"]:
        reasons.append(f"{rel} is not committed")
    elif not st["amendment_clean"]:
        reasons.append(f"{rel} differs from the last commit")
    if not st["pushed"]:
        reasons.append("the last commit is not on a remote branch (not pushed, or not fetched)")
    return dict(st, ok=not reasons, reason="; ".join(reasons))


def git_record_path():
    return os.path.join(PATHS["logs"], "v472_git.json")


def record_git(state):
    """The state at the first start of the run is kept (a resumed run adds its own state under 'later')."""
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


def completeness(tables, man, failures, smoke=False):
    """The completeness gate of the v4.7 plan (section 4), unchanged (amendment section 4)."""
    import run47
    return run47.completeness(tables, man, failures, smoke=smoke)


def analyse(ctx, tables, man):
    import analysis472 as an
    res = an.run_analysis(tables["arms"], tables["subjects"], man, tables.get("training"))
    for k, name in an.TABLE_NAMES.items():
        if k in res and res[k] is not None:
            save_table(res[k], name, ctx)
    return res
