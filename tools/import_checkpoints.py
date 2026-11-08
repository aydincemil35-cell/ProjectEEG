"""
Copy (or move) the preprocessed EEG files of an earlier ProjectEEG version into data/checkpoints/.

    python tools/import_checkpoints.py "C:\\path\\to\\ProjectEEG_v4.0\\data\\checkpoints" --move   (from v4.0; instant)
    python tools/import_checkpoints.py "C:\\path\\to\\ProjectEEG_V3_6\\results"                  (from v3.5/v3.6; copies)
    python tools/import_checkpoints.py SOURCE_FOLDER --dry-run   (only list what would be copied)

Copies checkpoint_*.npz (the preprocessed EEG). erd_summary_*.json files are no longer used (v4.1). Old caches,
result tables and reports are NOT copied: v4.1 recomputes everything from the EEG files.
Afterwards run:  python code/main.py --check-data
"""
import os
import sys
import shutil


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    src = os.path.abspath(argv[0])
    move, dry = "--move" in argv, "--dry-run" in argv
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dst = os.path.join(root, "data", "checkpoints")
    os.makedirs(dst, exist_ok=True)
    if not os.path.isdir(src):
        print(f"Folder not found: {src}")
        return 2
    files = [f for f in sorted(os.listdir(src)) if f.startswith("checkpoint_") and f.endswith(".npz")]
    if not files:
        print(f"No checkpoint_*.npz files in {src}")
        return 2
    total = 0
    for f in files:
        size = os.path.getsize(os.path.join(src, f))
        total += size
        target = os.path.join(dst, f)
        if os.path.exists(target) and os.path.getsize(target) == size:
            print(f"  exists   {f}")
            continue
        print(f"  {'move' if move else 'copy'}     {f}  ({size / 1e6:.0f} MB)")
        if not dry:
            (shutil.move if move else shutil.copy2)(os.path.join(src, f), target)
    print(f"\n{len(files)} files, {total / 1e9:.2f} GB {'(dry run, nothing copied)' if dry else '-> ' + dst}")
    print("Next: python code/main.py --check-data")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
