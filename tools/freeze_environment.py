"""Writes the complete list of packages of the current Python environment (release 4.4.3).

    conda activate base       &  python tools/freeze_environment.py analysis
    conda activate eeg_data   &  python tools/freeze_environment.py data

Writes, in docs/environments/:
    <name>_pip.txt        every installed package as name==version (pip list --format=freeze)
    <name>_conda.txt      conda list --explicit (exact conda packages with their URLs), when conda is available
    <name>_summary.json   Python, operating system, conda environment, date, and the comparison with the lock file
It compares the installed versions with requirements_<name>_lock.txt (requirements_analysis_lock.txt or
requirements_data_env_lock.txt) and prints every difference. It changes nothing in the environment. The files hold no
user name or computer name.
"""
import os
import re
import sys
import json
import platform
import subprocess
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCKS = {"analysis": "requirements_analysis_lock.txt", "data": "requirements_data_env_lock.txt"}


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_pins(path):
    """{normalised name: version} of the 'name==version' lines of a lock file."""
    pins = {}
    if not os.path.exists(path):
        return pins
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].strip()
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)$", line)
        if m:
            pins[_norm(m.group(1))] = m.group(2)
    return pins


def installed():
    r = subprocess.run([sys.executable, "-m", "pip", "list", "--format=freeze"], capture_output=True, text=True)
    lines = [ln.strip() for ln in r.stdout.splitlines() if "==" in ln]
    return lines, {_norm(ln.split("==")[0]): ln.split("==")[1] for ln in lines}


def conda_explicit():
    exe = os.environ.get("CONDA_EXE") or "conda"
    try:
        r = subprocess.run([exe, "list", "--explicit"], capture_output=True, text=True, timeout=300)
        return r.stdout if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in LOCKS:
        print(__doc__)
        return 2
    name = argv[0]
    out_dir = os.path.join(ROOT, "docs", "environments")
    os.makedirs(out_dir, exist_ok=True)
    lines, have = installed()
    with open(os.path.join(out_dir, f"{name}_pip.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(lines, key=str.lower)) + "\n")
    conda = conda_explicit()
    if conda:
        with open(os.path.join(out_dir, f"{name}_conda.txt"), "w", encoding="utf-8") as fh:
            fh.write(conda)
    pins = lock_pins(os.path.join(ROOT, LOCKS[name]))
    diff = {p: {"lock": v, "installed": have.get(p, "not installed")} for p, v in sorted(pins.items()) if have.get(p) != v}
    summary = {"environment": name, "written": datetime.now().isoformat(timespec="seconds"),
               "python": platform.python_version(), "os": f"{platform.system()} {platform.version()}",
               "conda_env": os.environ.get("CONDA_DEFAULT_ENV"), "n_packages": len(lines),
               "lock_file": LOCKS[name], "lock_pins": len(pins), "differences_from_lock": diff,
               "conda_list_written": bool(conda)}
    with open(os.path.join(out_dir, f"{name}_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print(f" {len(lines)} packages written to docs/environments/{name}_pip.txt"
          + (f" and docs/environments/{name}_conda.txt" if conda else " (conda list not available)"))
    if diff:
        print(f" DIFFERENT from {LOCKS[name]}:")
        for p, d in diff.items():
            print(f"   {p:<16} lock {d['lock']:<14} installed {d['installed']}")
    else:
        print(f" every pinned version equals {LOCKS[name]} ({len(pins)} pins)")
    return 0 if not diff else 1


if __name__ == "__main__":
    sys.exit(main())
