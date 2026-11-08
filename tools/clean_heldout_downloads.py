"""
Shows what raw EEG data are on disk and deletes what is no longer needed (code release 4.2.2).

    python tools/clean_heldout_downloads.py               inventory, then asks before deleting the raw data of
                                                          held-out candidates that are finished (included or excluded)
    python tools/clean_heldout_downloads.py --development also offers the raw data of development datasets whose
                                                          checkpoint (.npz) exists - not needed for v4.2, but a later
                                                          version that changes the preprocessing would download them again
    python tools/clean_heldout_downloads.py --dry-run     inventory only
    python tools/clean_heldout_downloads.py --yes         no question

You do not need this tool for the v4.2 run: `python code/main.py` makes the same inventory and deletes the raw data of
finished candidates itself. Raw data of candidates that are still to be prepared are kept, because the run uses them
instead of downloading them again. Only folders inside your MNE data folder(s) that belong to a dataset are considered;
anything else (for example MNE-sample-data) is never touched. Checkpoints in data/checkpoints are never touched.
"""
import os
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))


def _setup():
    import config
    data_root = os.path.join(config.PROJECT_ROOT, "data")
    if "onedrive" in os.path.abspath(data_root).lower():
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
        cache_root = os.path.join(base, "ProjectEEG", "cache")
    else:
        cache_root = os.path.join(data_root, "cache")
    config.set_paths(results_root=os.path.join(config.PROJECT_ROOT, "results"), data_root=data_root, cache_root=cache_root)
    return config


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--development", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args(argv)
    config = _setup()
    import heldout
    import heldout_disk as HD
    man = heldout.load_manifest() or {"datasets": {}}
    cands = list(man.get("datasets", {}).keys()) or list(config.HELDOUT_CANDIDATES)
    dev = list(config.CONFIG["ACTIVE_DATASETS"])
    print(f" MNE data folder(s): {', '.join(r for r in heldout._mne_data_roots() if os.path.isdir(r))}")
    print(f" manifest: {config.PATHS['heldout_manifest']}" + ("" if man.get("datasets") else " (not found: nothing is finished)"))
    rows, loc, owners = HD.inventory(man, cands, dev)
    paths = HD.deletable_paths(man, cands, dev, loc, owners)
    if args.development:
        for r in rows:
            if r["role"] == "development" and r["checkpoint"] == "yes":
                for p in r["paths"]:
                    if all(o in dev for o in owners.get(p, [])) and owners.get(p):
                        paths.append(p)
    if not paths:
        print(" Nothing to delete.")
        return 0
    print("\n Would delete:")
    total = 0.0
    for p in paths:
        g = HD.tree_bytes(p) / 1e9
        total += g
        print(f"   {g:8.1f} GB  {p}")
    print(f"   {total:8.1f} GB  in total (hard-linked files are counted once per folder)")
    if args.dry_run:
        return 0
    if not args.yes and input(" Delete these folders? [y/N] ").strip().lower() not in ("y", "yes"):
        print(" Nothing deleted.")
        return 1
    freed = HD.delete_paths(paths)
    for p in paths:
        print(f" {'deleted' if not os.path.exists(p) else 'could not delete everything in'} {p}")
    print(f" freed {freed:.1f} GB; free now: {HD.disk_free_gb():.1f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
