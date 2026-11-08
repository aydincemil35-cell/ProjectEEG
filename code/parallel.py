"""
ProjectEEG v4.2 - parallel execution of the long stage units.

Every unit (one dataset of Stage B, one transfer pair of Stage E, ...) is independent: it seeds its own random
number generators, reads only the data checkpoints and shared caches, and writes its own outputs and marker.
Running units in parallel worker processes therefore gives the same numbers as running them one after the
other. Each worker uses CONFIG['CPU_THREADS'] threads, as a sequential run does, because the torch result of a
training depends on the thread count.

Scheduling: a unit starts when the units it should follow have finished (only to let it reuse their cached
EEGNet trainings), longest first. A unit that fails because memory ran out is retried later in the main process;
any other failure is reported and not repeated.
"""
import os
import sys
import time
import traceback
import contextlib
import importlib
from datetime import datetime, timedelta

MEMORY_GB_PER_WORKER = 3.5   # peak of the largest unit (Stage B Dreyer2023) is about 3 GB


def available_memory_gb():
    """Available physical memory in GB, or None if it cannot be read."""
    try:
        import psutil
        return psutil.virtual_memory().available / 1e9
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = _MS()
            ms.dwLength = ctypes.sizeof(_MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return ms.ullAvailPhys / 1e9
        except Exception:
            pass
    try:
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024 / 1e9
    except Exception:
        pass
    return None


def auto_workers(threads_per_worker=4, max_workers=4):
    """Number of worker processes: logical CPUs / threads per worker, limited by available memory and by 4."""
    n_cpu = os.cpu_count() or 4
    by_cpu = max(1, n_cpu // max(1, int(threads_per_worker)))
    mem = available_memory_gb()
    by_mem = max(1, int((mem - 2.0) // MEMORY_GB_PER_WORKER)) if mem else by_cpu
    return int(max(1, min(max_workers, by_cpu, by_mem))), {"logical_cpus": n_cpu, "available_memory_gb": mem,
                                                           "limit_by_cpu": by_cpu, "limit_by_memory": by_mem}


def peak_memory_gb():
    """Peak resident memory of this process in GB (each unit runs in a fresh worker process, so this is the unit's
    peak). None if it cannot be read."""
    try:
        import psutil
        mi = psutil.Process().memory_info()
        peak = getattr(mi, "peak_wset", None)          # Windows
        if peak:
            return peak / 1e9
    except Exception:
        pass
    try:
        import resource
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return kb / 1e6 if sys.platform != "darwin" else kb / 1e9
    except Exception:
        return None


def _is_memory_error(text):
    t = str(text).lower()
    return any(k in t for k in ("memoryerror", "unable to allocate", "not enough memory", "out of memory",
                                "brokenprocesspool", "terminated abruptly", "cannot allocate memory"))


def _init_worker(payload):
    """Runs once in every worker process: same CONFIG, paths and runtime switches as the main process."""
    for p in payload.get("sys_path", []):
        if p not in sys.path:
            sys.path.insert(0, p)
    import config
    config.CONFIG.clear()
    config.CONFIG.update(payload["config"])
    config.PATHS.clear()
    config.PATHS.update(payload["paths"])
    config.RUNTIME.update(payload["runtime"])
    config.RUNTIME["in_worker"] = True
    import logging
    import warnings
    warnings.filterwarnings("ignore")
    logging.basicConfig(filename=os.path.join(config.PATHS["logs"], f"warnings_worker_{os.getpid()}.log"),
                        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        import mne
        mne.set_log_level("WARNING")
    except Exception:
        pass
    hook = payload.get("init_hook")
    if hook:   # used by the tests to replace EEGNet by a classical stand-in
        mod, fn = hook.split(":")
        getattr(importlib.import_module(mod), fn)()


def _run_unit_in_worker(run_id, stage, unit, fn, deps, args):
    import config
    import stages
    ctx = stages.RunContext(fresh=False, run_id=run_id)
    os.makedirs(config.PATHS["unit_logs"], exist_ok=True)
    log_path = os.path.join(config.PATHS["unit_logs"], f"{stages._safe(stage)}__{stages._safe(unit)}.log")
    t0 = time.perf_counter()
    status, err = "ok", ""
    with open(log_path, "w", encoding="utf-8") as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh):
        print(f"{stage} / {unit} started {datetime.now().isoformat(timespec='seconds')} (worker pid {os.getpid()})")
        try:
            stages.run_unit(ctx, stage, unit, fn, deps, *args)
        except Exception as e:
            status, err = "failed", f"{type(e).__name__}: {e}"
            traceback.print_exc()
        peak = peak_memory_gb()
        print(f"{stage} / {unit} {status} after {(time.perf_counter() - t0) / 60.0:.1f} min"
              + (f", peak memory {peak:.2f} GB" if peak else ""))
    try:
        import data_io
        data_io.clear_pack_cache()
        import gc
        gc.collect()
    except Exception:
        pass
    return {"stage": stage, "unit": unit, "status": status, "error": err, "retryable": _is_memory_error(err),
            "seconds": time.perf_counter() - t0, "log": log_path, "unit_log": ctx.unit_log, "peak_gb": peak}


def _fmt_dur(sec):
    sec = max(0, int(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d} h" if sec >= 3600 else f"{sec // 60} min"


def run_units_parallel(units, workers, payload, run_id, printer=print):
    """Computes the units in a pool of worker processes. Returns {(stage, unit): result dict}."""
    import concurrent.futures as cf
    import multiprocessing as mp
    keys = {u.key for u in units}
    pending = {u.key: u for u in units}
    results, running = {}, {}
    total_cost = sum(u.cost for u in units) or 1.0
    done_cost = 0.0
    t_start = time.perf_counter()
    printer(f" [parallel] {len(units)} units on {workers} worker processes ({payload['config'].get('CPU_THREADS', 4)} threads each); "
            f"per-unit logs in {payload['paths']['unit_logs']}")
    broken = False
    # a fresh process for every unit (Python >= 3.11): memory is returned to the system after each unit and every unit
    # starts from the same state; costs a few seconds of start-up per unit
    extra = {"max_tasks_per_child": 1} if sys.version_info >= (3, 11) else {}
    ex = cf.ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn"), initializer=_init_worker,
                                initargs=(payload,), **extra)
    try:
        while pending or running:
            ready = [u for u in pending.values() if all((d in results) or (d not in keys) for d in u.after)]
            ready.sort(key=lambda u: -u.cost)
            while ready and len(running) < workers and not broken:
                u = ready.pop(0)
                del pending[u.key]
                try:
                    fut = ex.submit(_run_unit_in_worker, run_id, u.stage, u.unit, u.fn, u.deps, u.args)
                except Exception as e:   # pool already broken
                    broken = True
                    results[u.key] = {"stage": u.stage, "unit": u.unit, "status": "failed", "error": f"{type(e).__name__}: {e}",
                                      "retryable": True, "seconds": 0.0, "unit_log": []}
                    continue
                running[fut] = u
                printer(f" [parallel] started  {u.stage} / {u.unit}   ({datetime.now().strftime('%H:%M:%S')})")
            if broken and not running:
                for u in list(pending.values()):
                    results[u.key] = {"stage": u.stage, "unit": u.unit, "status": "not run", "error": "worker pool stopped",
                                      "retryable": True, "seconds": 0.0, "unit_log": []}
                pending.clear()
                break
            if not running:
                if pending:   # only possible with a dependency cycle; run the rest anyway
                    for u in pending.values():
                        u.after = []
                    continue
                break
            finished, _ = cf.wait(list(running.keys()), return_when=cf.FIRST_COMPLETED)
            for fut in finished:
                u = running.pop(fut)
                try:
                    res = fut.result()
                except Exception as e:   # worker died (e.g. out of memory)
                    broken = True
                    res = {"stage": u.stage, "unit": u.unit, "status": "failed", "error": f"{type(e).__name__}: {e}",
                           "retryable": True, "seconds": 0.0, "unit_log": []}
                results[u.key] = res
                done_cost += u.cost
                elapsed = time.perf_counter() - t_start
                eta = elapsed * (total_cost - done_cost) / max(done_cost, 1e-9)
                tag = "done   " if res["status"] == "ok" else "FAILED "
                peak_txt = f", peak {res['peak_gb']:.1f} GB" if res.get("peak_gb") else ""
                printer(f" [parallel] {tag} {u.stage} / {u.unit} in {res['seconds'] / 60.0:.1f} min{peak_txt}"
                        f"{'' if res['status'] == 'ok' else ' - ' + res['error'][:160]} | {len(results)}/{len(units)} units, "
                        f"elapsed {_fmt_dur(elapsed)}, estimated remaining {_fmt_dur(eta)} "
                        f"(finish ~{(datetime.now() + timedelta(seconds=eta)).strftime('%H:%M')})")
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    if broken:
        printer(" [parallel] the worker pool stopped (most often: not enough memory). Units that did not finish are run "
                "again in the main process. Next time use fewer workers, e.g. --workers 2.")
    return results
