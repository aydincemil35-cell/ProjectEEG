"""
ProjectEEG v4.2 (code release 4.2.2) - data loading.

Default behaviour (no flags): every dataset is read from the preprocessed checkpoint files in
data/checkpoints/ (or a folder given with --checkpoint-dir). Nothing is downloaded and nothing is
re-preprocessed. If a file is missing, a DataNotFoundError explains which file is expected.

v4.1: no band-pass filtering at load time (the v4.0 'ERD summary' covariates were recomputed on every load
and never used; descriptive covariates now come from the covariance cache and the calibration trials only),
a small in-process cache of loaded datasets (arrays are read-only), and a header-only data inventory.

With --allow-download the MOABB / EDF build paths of v3.5 are enabled again; the new checkpoint files are written to
data/checkpoints/. v4.2: the MOABB build steps are split into helper functions (_probe_channels,
_channel_permutation, _moabb_subject_arrays) that the held-out build (heldout.py) reuses, so the held-out datasets
get exactly the preprocessing of the development datasets.

File names are kept exactly as in v3.4/v3.5 so existing checkpoints can be copied over unchanged:
  checkpoint_v3_<x>_<Dataset>_sensorimotor_21_<hash>.npz         (erd_summary_*.json files are no longer read)
  checkpoint_v3_4_PhysionetMI_moabb_filteronly_sensorimotor_21.npz (PhysionetMI, unified filter-only)
  checkpoint_v3_4_PhysionetMI_factor_<mode>_sensorimotor_21.npz    (preprocessing control, Stage E-4)
"""
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import inspect
import json
import time
import glob
import hashlib
from collections import OrderedDict
import numpy as np

from config import (
    CONFIG,
    PATHS,
    RUNTIME,
    EXPECTED_SUBJECT_COUNTS,
    SENSORIMOTOR_21_CHANNELS,
    SENSORIMOTOR_1005_FALLBACK,
    SENSORIMOTOR_1020_EXTENDED_FALLBACK,
    PHYSIONET_64_CHANNELS,
    logger,
    set_global_seed,
)

CKPT_FORMAT_TAG = "v3_4"   # file-name tag of newly written checkpoints (format unchanged since v3.4)
FACTOR_MODES = ("baseline_only", "ica_only", "autoreject_only")


class DataNotFoundError(FileNotFoundError):
    pass


# =============================================================================================
# Small helpers
# =============================================================================================
def deterministic_str_to_int(val, mod=10000):
    digest = hashlib.sha256(str(val).encode("utf-8")).hexdigest()[:8]
    return int(digest, 16) % mod


def subject_number(group_id):
    """'PhysionetMI_S007' -> 7 ; 7 -> 7 ; 'X_abc' -> stable integer."""
    s_str = str(group_id).split("_S")[-1] if "_S" in str(group_id) else str(group_id)
    digits = "".join(ch for ch in s_str if ch.isdigit())
    return int(digits) if digits else deterministic_str_to_int(group_id, mod=10000)


def normalize_channel_name(ch_name):
    clean = str(ch_name).strip().rstrip(".")
    upper_map = {
        c.upper(): c for c in (
            SENSORIMOTOR_21_CHANNELS + SENSORIMOTOR_1005_FALLBACK +
            SENSORIMOTOR_1020_EXTENDED_FALLBACK + PHYSIONET_64_CHANNELS
        )
    }
    return upper_map.get(clean.upper(), clean)


def resolve_dataset_channels(available_ch_names, channel_mode=None):
    if channel_mode is None:
        channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    norm_to_idx, norm_to_raw = {}, {}
    for idx, raw_ch in enumerate(available_ch_names):
        nc = normalize_channel_name(raw_ch).upper()
        if nc not in norm_to_idx:
            norm_to_idx[nc] = idx
            norm_to_raw[nc] = raw_ch
    if channel_mode == "native":
        canonical = [normalize_channel_name(c) for c in available_ch_names]
        return canonical, list(available_ch_names), list(range(len(available_ch_names)))

    canonical_list, raw_list, idx_list = [], [], []
    for target_ch in SENSORIMOTOR_21_CHANNELS:
        key = target_ch.upper()
        if key in norm_to_idx:
            canonical_list.append(target_ch)
            raw_list.append(norm_to_raw[key])
            idx_list.append(norm_to_idx[key])
    if len(canonical_list) < 12:
        for fb_ch in SENSORIMOTOR_1005_FALLBACK:
            key = fb_ch.upper()
            if key in norm_to_idx and fb_ch not in canonical_list:
                canonical_list.append(fb_ch)
                raw_list.append(norm_to_raw[key])
                idx_list.append(norm_to_idx[key])
    if len(canonical_list) <= 8:
        for ext_ch in SENSORIMOTOR_1020_EXTENDED_FALLBACK:
            if len(canonical_list) >= 14:
                break
            key = ext_ch.upper()
            if key in norm_to_idx and ext_ch not in canonical_list:
                canonical_list.append(ext_ch)
                raw_list.append(norm_to_raw[key])
                idx_list.append(norm_to_idx[key])
    if len(canonical_list) < 3:
        canonical = [normalize_channel_name(c) for c in available_ch_names]
        return canonical, list(available_ch_names), list(range(len(available_ch_names)))
    return canonical_list, raw_list, idx_list


def align_datasets_to_common_intersection(datasets_dict, target_tmax=None):
    if not datasets_dict:
        return datasets_dict, []
    ds_names = list(datasets_dict.keys())
    common_upper = set(c.upper() for c in datasets_dict[ds_names[0]]["ch_names"])
    for name in ds_names[1:]:
        common_upper &= set(c.upper() for c in datasets_dict[name]["ch_names"])
    ref_order = list(dict.fromkeys(
        SENSORIMOTOR_21_CHANNELS + SENSORIMOTOR_1005_FALLBACK + SENSORIMOTOR_1020_EXTENDED_FALLBACK + PHYSIONET_64_CHANNELS
    ))
    ordered_common = [c for c in ref_order if c.upper() in common_upper]
    if not ordered_common:
        ordered_common = [c for c in datasets_dict[ds_names[0]]["ch_names"] if c.upper() in common_upper]

    min_n_times = min(d["X"].shape[2] for d in datasets_dict.values())
    if target_tmax is not None:
        sfreq = float(CONFIG["DATA"]["target_sfreq"])
        act_tmin = float(CONFIG["DATA"].get("active_tmin", 0.5))
        max_samples = max(16, int(round((float(target_tmax) - act_tmin) * sfreq)))
        min_n_times = min(min_n_times, max_samples)

    aligned = {}
    for name, pack in datasets_dict.items():
        ch_map = {c.upper(): i for i, c in enumerate(pack["ch_names"])}
        pick_idx = [ch_map[c.upper()] for c in ordered_common if c.upper() in ch_map]
        aligned[name] = {**pack, "X": pack["X"][:, pick_idx, :min_n_times].astype(np.float32, copy=False),
                         "ch_names": list(ordered_common)}
    return aligned, ordered_common


def ensure_microvolt_scale(X):
    X_f32 = np.asarray(X, dtype=np.float32)
    if X_f32.size == 0:
        return X_f32
    sample_slice = X_f32[:min(64, len(X_f32))]
    med_std = float(np.median(np.std(sample_slice, axis=-1)))
    if 0.0 < med_std < 1e-2:
        return X_f32 * 1e6
    return X_f32


def compute_dataset_checkpoint_hash(dataset_name, ds_cfg, ch_names):
    """Unchanged from v3.5 (part of the checkpoint file name)."""
    payload = {
        "dataset": dataset_name,
        "channel_mode": CONFIG.get("CHANNEL_MODE", "sensorimotor_21"),
        "channels": list(ch_names),
        "sfreq": float(CONFIG["DATA"]["target_sfreq"]),
        "active_tmin": float(ds_cfg.get("active_tmin", 0.5)),
        "active_tmax": float(ds_cfg.get("active_tmax", 4.0)),
        "max_sessions": int(ds_cfg.get("max_sessions", 1)),
        "seed": int(CONFIG["SEED"]),
    }
    if ds_cfg.get("init_kwargs"):
        payload["init_kwargs"] = ds_cfg["init_kwargs"]
    return hashlib.md5(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:10]


def _format_subject_group_id(dataset_name, sub_val):
    s_str = str(sub_val)
    if s_str.startswith(f"{dataset_name}_"):
        return s_str
    try:
        return f"{dataset_name}_S{int(sub_val):03d}"
    except Exception:
        return f"{dataset_name}_{s_str}"


def checkpoint_search_dirs():
    dirs = [PATHS["checkpoints"]] + [d for d in RUNTIME.get("extra_checkpoint_dirs", []) if d]
    out = []
    for d in dirs:
        d = os.path.abspath(d)
        if d not in out:
            out.append(d)
    return out


def _require_download_permission(what):
    if not RUNTIME.get("allow_download", False):
        raise DataNotFoundError(
            f"{what} was not found in {checkpoint_search_dirs()} and downloading/re-preprocessing is disabled. "
            "Copy the v3.5 checkpoint files into data/checkpoints/ (see data/checkpoints/README.txt or run "
            "'python tools/import_checkpoints.py <old results folder>'), or start with --allow-download."
        )


def _limit_subjects(pack):
    """Smoke mode: keep the first N subjects (sorted by subject number). No effect in a full run."""
    n_max = RUNTIME.get("max_subjects_per_dataset")
    if not n_max:
        return pack
    groups = np.asarray(pack["groups"])
    subs = sorted(np.unique(groups), key=lambda s: (subject_number(s), str(s)))
    keep = set(subs[: int(n_max)])
    mask = np.array([g in keep for g in groups])
    return {**pack, "X": pack["X"][mask], "y": np.asarray(pack["y"])[mask], "groups": groups[mask]}


_PACK_CACHE = OrderedDict()   # (path, size, mtime, subject limit) -> (X, y, groups, ch_names); arrays read-only
_PACK_CACHE_MAX = 2


def _file_sig(path):
    st = os.stat(path)
    return (os.path.abspath(path), int(st.st_size), int(st.st_mtime))


def _read_npz_pack(path, dataset_name):
    """Reads one checkpoint file. The last two files read are kept in memory (read-only arrays), so stages and
    transfer pairs that use the same dataset do not read it again."""
    key = _file_sig(path) + (dataset_name,)
    hit = _PACK_CACHE.get(key)
    if hit is not None:
        _PACK_CACHE.move_to_end(key)
        return hit
    with np.load(path, allow_pickle=True) as data:
        X = ensure_microvolt_scale(data["X"])
        y = data["y"].astype(np.int64)
        groups = np.array([_format_subject_group_id(dataset_name, g) for g in data["groups"]])
        ch_names = [str(c) for c in data["ch_names"].tolist()] if "ch_names" in data else None
    for arr in (X, y, groups):
        arr.flags.writeable = False
    out = (X, y, groups, ch_names)
    _PACK_CACHE[key] = out
    while len(_PACK_CACHE) > _PACK_CACHE_MAX:
        _PACK_CACHE.popitem(last=False)
    return out


def clear_pack_cache():
    _PACK_CACHE.clear()


def _npz_member_shape(path, member="X"):
    """Shape of one array inside an .npz file, read from its .npy header only (no data read)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as zf:
            with zf.open(member + ".npy") as fh:
                version = np.lib.format.read_magic(fh)
                if version == (1, 0):
                    shape, _, _ = np.lib.format.read_array_header_1_0(fh)
                elif version == (2, 0):
                    shape, _, _ = np.lib.format.read_array_header_2_0(fh)
                else:
                    raise ValueError(f"npy format {version}")
                return tuple(int(v) for v in shape)
    except Exception:
        with np.load(path, allow_pickle=True) as data:
            return tuple(data[member].shape)


def _read_npz_labels(path, dataset_name):
    """y, groups and channel names of a checkpoint without reading the EEG array."""
    with np.load(path, allow_pickle=True) as data:
        y = data["y"].astype(np.int64)
        groups = np.array([_format_subject_group_id(dataset_name, g) for g in data["groups"]])
        ch_names = [str(c) for c in data["ch_names"].tolist()] if "ch_names" in data else None
    return y, groups, ch_names


# =============================================================================================
# PhysionetMI: unified filter-only checkpoint and single-factor variants
# =============================================================================================
def _physionet_variant_filename(factor_mode):
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    if factor_mode == "filter_only":
        return f"checkpoint_v3_4_PhysionetMI_moabb_filteronly_{channel_mode}.npz"
    return f"checkpoint_v3_4_PhysionetMI_factor_{factor_mode}_{channel_mode}.npz"


def _find_file(fname):
    for d in checkpoint_search_dirs():
        cand = os.path.join(d, fname)
        if os.path.exists(cand):
            return cand
    return None


def load_physionet_variant(factor_mode="filter_only"):
    """filter_only = the unified PhysionetMI used everywhere; other modes are Stage E-4 controls."""
    fname = _physionet_variant_filename(factor_mode)
    path = _find_file(fname)
    label = "PhysionetMI_MOABB_FilterOnly" if factor_mode == "filter_only" else f"PhysionetMI_{factor_mode}"
    if path is not None:
        t0 = time.perf_counter()
        X, y, groups, ch_names = _read_npz_pack(path, "PhysionetMI")
        pack = {"dataset": label, "X": X, "y": y, "groups": groups, "ch_names": ch_names or list(SENSORIMOTOR_21_CHANNELS),
                "stage1_wall_sec": time.perf_counter() - t0, "source_file": path}
        return _limit_subjects(pack)
    _require_download_permission(fname)
    return _limit_subjects(_build_physionet_variant(factor_mode))


# =============================================================================================
# Generic datasets
# =============================================================================================
def _find_dataset_checkpoint(dataset_name, ds_cfg):
    """Returns (path, ch_names) of the newest matching checkpoint (hash-verified), or (None, None)."""
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    min_req_channels = int(ds_cfg.get("min_sensorimotor_channels", 0))
    prefixes = tuple(f"checkpoint_v3_{tag}_{dataset_name}_{channel_mode}_"
                     for tag in ("5", "4", "3", "2", "1_2", "1", "0"))
    for d in checkpoint_search_dirs():
        if not os.path.isdir(d):
            continue
        for fname in sorted(os.listdir(d), reverse=True):
            if not (fname.startswith(prefixes) and fname.endswith(".npz")):
                continue
            path = os.path.join(d, fname)
            try:
                with np.load(path, allow_pickle=True) as data:
                    ch_names = ([str(c) for c in data["ch_names"].tolist()] if "ch_names" in data
                                else resolve_dataset_channels(PHYSIONET_64_CHANNELS, channel_mode)[0])
            except Exception as e:
                logger.warning(f"Checkpoint read warning ({path}): {e}")
                continue
            if channel_mode == "sensorimotor_21" and min_req_channels > 0 and len(ch_names) < min_req_channels:
                continue
            expected_hash = compute_dataset_checkpoint_hash(dataset_name, ds_cfg, ch_names)
            if not fname.endswith(f"_{expected_hash}.npz"):
                logger.info(f"Skipping checkpoint {fname}: expected hash {expected_hash}.")
                continue
            return path, ch_names
    return None, None


def load_or_build_dataset(dataset_name, ds_cfg=None):
    """Returns a pack dict {dataset, X, y, groups(str), ch_names, source_file, ...}; X is read-only."""
    ds_cfg = ds_cfg if ds_cfg is not None else CONFIG["DATASETS"].get(dataset_name, {})
    target_sfreq = float(CONFIG["DATA"]["target_sfreq"])

    if dataset_name == "PhysionetMI" and not ds_cfg.get("use_legacy_ica_ar_bl", False):
        pack_fo = load_physionet_variant("filter_only")
        return {**pack_fo, "dataset": "PhysionetMI", "preproc_mode": "moabb_filter_only"}

    path, ch_names = _find_dataset_checkpoint(dataset_name, ds_cfg)
    if path is not None:
        t0 = time.perf_counter()
        X, y, groups, _ = _read_npz_pack(path, dataset_name)
        return _limit_subjects({"dataset": dataset_name, "X": X, "y": y, "groups": groups, "ch_names": ch_names,
                                "stage1_wall_sec": time.perf_counter() - t0, "source_file": path})

    if dataset_name == "PhysionetMI":
        legacy = _load_physionet_legacy_64ch(ds_cfg)
        if legacy is not None:
            return legacy
        if ds_cfg.get("use_legacy_ica_ar_bl", False):
            # The old FIR+ICA+Autoreject+baseline pipeline is not rebuilt automatically (a MOABB build would be a
            # different preprocessing and silently mislabel the control condition).
            raise DataNotFoundError(
                "Legacy-preprocessed PhysionetMI checkpoint (checkpoint_v3_*_PhysionetMI_sensorimotor_21_<hash>.npz or "
                "checkpoint_v2_*.npz) not found; the 'legacy_full' preprocessing-control condition is skipped.")
    expected_hash_hint = "checkpoint_v3_*_{}_{}_<hash>.npz".format(dataset_name, CONFIG.get("CHANNEL_MODE"))
    _require_download_permission(expected_hash_hint)
    return _limit_subjects(_build_dataset_from_moabb(dataset_name, ds_cfg, target_sfreq))


def _load_physionet_legacy_64ch(ds_cfg):
    """v2.x 64-channel PhysionetMI checkpoints (legacy FIR+ICA+Autoreject+baseline preprocessing)."""
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    legacy_prefixes = tuple(f"checkpoint_v2_{v}_" for v in ("24", "23", "22", "21", "20", "19"))
    for d in checkpoint_search_dirs():
        if not os.path.isdir(d):
            continue
        for fname in sorted(os.listdir(d), reverse=True):
            if not (fname.startswith(legacy_prefixes) and fname.endswith(".npz")):
                continue
            legacy_ckpt = os.path.join(d, fname)
            X_64, y, groups, _ = _read_npz_pack(legacy_ckpt, "PhysionetMI")
            canonical_ch, _, pick_idx = resolve_dataset_channels(PHYSIONET_64_CHANNELS, channel_mode)
            X = X_64[:, pick_idx, :].astype(np.float32, copy=False)
            return _limit_subjects({"dataset": "PhysionetMI", "X": X, "y": y, "groups": groups, "ch_names": canonical_ch,
                                    "stage1_wall_sec": 0.0, "source_file": legacy_ckpt})
    return None


def load_legacy_full_physionet():
    """Condition 5 of the preprocessing control (Stage E-4): v3.x PhysionetMI checkpoint built with the old
    FIR + 15-IC ICA + Autoreject + baseline pipeline."""
    ds_cfg = dict(CONFIG["DATASETS"]["PhysionetMI"])
    ds_cfg["use_legacy_ica_ar_bl"] = True
    return load_or_build_dataset("PhysionetMI", ds_cfg)


def pool_aligned_datasets(aligned_packs_dict, source_names, pool_name="Pooled_Source"):
    X_list, y_list, g_list, ch_names = [], [], [], None
    for s_name in source_names:
        if s_name not in aligned_packs_dict:
            continue
        p = aligned_packs_dict[s_name]
        X_list.append(p["X"])
        y_list.append(p["y"])
        g_list.append(np.array([f"{s_name}_{g}" if not str(g).startswith(s_name) else str(g) for g in p["groups"]]))
        ch_names = p["ch_names"]
    if not X_list:
        raise ValueError(f"Pool {pool_name}: No valid source datasets found to pool.")
    return {
        "dataset": pool_name,
        "X": np.concatenate(X_list, axis=0).astype(np.float32, copy=False),
        "y": np.concatenate(y_list, axis=0).astype(np.int64, copy=False),
        "groups": np.concatenate(g_list, axis=0),
        "ch_names": list(ch_names) if ch_names else [],
        "stage1_wall_sec": 0.0,
    }


def load_dataset(dataset_name):
    """Main entry: returns (X, y, int_groups, ch_names, info) with integer subject ids (as v3.5)."""
    pack = load_or_build_dataset(dataset_name)
    int_groups = np.array([subject_number(g) for g in pack["groups"]], dtype=np.int64)
    info = {"source_file": pack.get("source_file", ""), "stage1_wall_sec": pack.get("stage1_wall_sec", 0.0)}
    return pack["X"], pack["y"], int_groups, pack.get("ch_names", []), info


# =============================================================================================
# Data inventory (Stage A and --check-data)
# =============================================================================================
def _locate(name):
    """(path, ch_names, dataset label for groups, channel subset or None) of an inventory entry, without reading X."""
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    if name == "PhysionetMI" or name.startswith("PhysionetMI ["):
        mode = "filter_only" if name == "PhysionetMI" else name[len("PhysionetMI ["):-1]
        if mode in ("filter_only",) + FACTOR_MODES:
            fname = _physionet_variant_filename(mode)
            path = _find_file(fname)
            if path is None:
                raise DataNotFoundError(f"{fname} was not found in {checkpoint_search_dirs()}")
            with np.load(path, allow_pickle=True) as data:
                ch = [str(c) for c in data["ch_names"].tolist()] if "ch_names" in data else list(SENSORIMOTOR_21_CHANNELS)
            return path, ch, None
        # legacy_full
        ds_cfg = dict(CONFIG["DATASETS"]["PhysionetMI"])
        path, ch = _find_dataset_checkpoint("PhysionetMI", ds_cfg)
        if path is not None:
            return path, ch, None
        legacy_prefixes = tuple(f"checkpoint_v2_{v}_" for v in ("24", "23", "22", "21", "20", "19"))
        for d in checkpoint_search_dirs():
            if os.path.isdir(d):
                for fname in sorted(os.listdir(d), reverse=True):
                    if fname.startswith(legacy_prefixes) and fname.endswith(".npz"):
                        canonical_ch, _, pick_idx = resolve_dataset_channels(PHYSIONET_64_CHANNELS, channel_mode)
                        return os.path.join(d, fname), canonical_ch, pick_idx
        raise DataNotFoundError(
            "Legacy-preprocessed PhysionetMI checkpoint (checkpoint_v3_*_PhysionetMI_sensorimotor_21_<hash>.npz or "
            "checkpoint_v2_*.npz) not found; the 'legacy_full' preprocessing-control condition is skipped.")
    ds_cfg = CONFIG["DATASETS"].get(name, {})
    path, ch = _find_dataset_checkpoint(name, ds_cfg)
    if path is None:
        raise DataNotFoundError(
            "checkpoint_v3_*_{}_{}_<hash>.npz was not found in {}".format(name, channel_mode, checkpoint_search_dirs()))
    return path, ch, None


def calibration_trials_for(n_trials):
    """Number of calibration trials split_subject_trials() takes from a subject with n_trials trials."""
    n_cal = int(CONFIG["TRAINING"].get("calibration_trials", 20))
    max_frac = float(CONFIG["TRAINING"].get("max_calib_fraction", 0.45))
    return min(n_cal, max(2, int(n_trials * max_frac)))


def inventory_row(name, expected_n=None):
    """One row of the data inventory, read from the file headers, labels and channel names only (no EEG array)."""
    t0 = time.perf_counter()
    row = {"Dataset": name, "Status": "missing", "File": "", "Expected_N": expected_n}
    try:
        path, ch, pick = _locate(name)
        y, groups, _ = _read_npz_labels(path, "PhysionetMI" if name.startswith("PhysionetMI") else name)
        shape = _npz_member_shape(path, "X")
        n_ch = len(pick) if pick is not None else int(shape[1])
        pack = _limit_subjects({"X": np.zeros((len(y), 0, 0), dtype=np.float32), "y": y, "groups": groups})
        y, groups = np.asarray(pack["y"]), np.asarray(pack["groups"])
        subs = np.unique(groups)
        per_sub = np.array([int(np.sum(groups == s)) for s in subs])
        nums = sorted(subject_number(s) for s in subs)
        missing = sorted(set(range(1, expected_n + 1)) - set(nums)) if expected_n else []
        n_cal = np.array([calibration_trials_for(n) for n in per_sub])
        target_cal = int(CONFIG["TRAINING"].get("calibration_trials", 20))
        row.update({
            "Status": "ok", "File": os.path.basename(path),
            "Loaded_N": int(len(subs)), "Missing_Count": int(len(missing)) if expected_n else np.nan,
            "Missing_Subject_IDs": ",".join(str(m) for m in missing) if missing else "",
            "Trials": int(len(y)), "Channels": int(n_ch), "Samples": int(shape[2]),
            "Duration_s": float(shape[2]) / float(CONFIG["DATA"]["target_sfreq"]),
            "Trials_Per_Subject_Min": int(per_sub.min()), "Trials_Per_Subject_Median": float(np.median(per_sub)),
            "Trials_Per_Subject_Max": int(per_sub.max()), "Class1_Fraction": float(np.mean(y == 1)),
            "Subjects_Calib_Below_Target": int(np.sum(n_cal < target_cal)),
            "Calib_Trials_Min": int(n_cal.min()),
            "Eval_Trials_Min": int(np.min(per_sub - n_cal)), "Eval_Trials_Median": float(np.median(per_sub - n_cal)),
            "Load_Seconds": time.perf_counter() - t0,
        })
    except DataNotFoundError as e:
        row.update({"Status": "missing", "Note": str(e)})
    except Exception as e:  # unreadable file etc.
        row.update({"Status": "error", "Note": f"{type(e).__name__}: {e}"})
    return row


def data_inventory(include_controls=True):
    rows = []
    for ds in CONFIG["ACTIVE_DATASETS"]:
        rows.append({**inventory_row(ds, EXPECTED_SUBJECT_COUNTS.get(ds)), "Role": "benchmark"})
    if include_controls and CONFIG["STAGES"].get("run_physionet_preproc_control", True):
        for mode in FACTOR_MODES + ("legacy_full",):
            rows.append({**inventory_row(f"PhysionetMI [{mode}]", EXPECTED_SUBJECT_COUNTS["PhysionetMI"]),
                         "Role": "preprocessing control"})
    return rows


def heldout_candidates_report(candidates, development_datasets):
    """Which candidate held-out datasets the installed MOABB provides, from class metadata only (nothing is
    downloaded). A candidate is 'eligible so far' if it has left- and right-hand imagery classes, at least 10
    subjects and was never used by this project; channel and trial checks need the data and come later."""
    rows = []
    try:
        import moabb
        moabb_version = getattr(moabb, "__version__", "?")
    except Exception as e:
        return [{"Dataset": c, "Available": False, "Note": f"MOABB not importable: {e}"} for c in candidates]
    for name in candidates:
        cls_name = CONFIG["DATASETS"].get(name, {}).get("moabb_class", name)
        row = {"Dataset": name, "MOABB": moabb_version, "Available": _moabb_dataset_class(cls_name) is not None}
        if not row["Available"]:
            row["Note"] = "not in this MOABB version"
            rows.append(row)
            continue
        try:
            ds = _instantiate_moabb_dataset(cls_name, CONFIG["DATASETS"].get(name, {}).get("init_kwargs"))
            ev = getattr(ds, "event_id", {}) or {}
            subj = list(getattr(ds, "subject_list", []))
            lr = ("left_hand" in ev) and ("right_hand" in ev)
            row.update({"Subjects": len(subj), "Classes": ",".join(sorted(ev.keys())), "Left_Right": lr,
                        "Sessions": getattr(ds, "n_sessions", None), "Interval_s": str(getattr(ds, "interval", "")),
                        "Paradigm": getattr(ds, "paradigm", ""),
                        "Eligible_So_Far": bool(lr and len(subj) >= 10 and name not in development_datasets)})
        except Exception as e:
            row.update({"Note": f"{type(e).__name__}: {e}"})
        rows.append(row)
    return rows


def list_checkpoint_files():
    out = []
    for d in checkpoint_search_dirs():
        out.extend(sorted(glob.glob(os.path.join(d, "checkpoint_*.npz"))))
    return out


# =============================================================================================
# Build paths (only with --allow-download). Code unchanged from v3.5 apart from output folders.
# =============================================================================================
def _process_physionet_subject_variant(sub, runs, factor_mode):
    import mne
    from mne.preprocessing import ICA
    try:
        from autoreject import get_rejection_threshold
    except ImportError:
        get_rejection_threshold = None
    os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    set_global_seed(CONFIG["SEED"], include_torch=False)
    target_sfreq = float(CONFIG["DATA"]["target_sfreq"])
    act_tmin, act_tmax = float(CONFIG["DATA"]["active_tmin"]), float(CONFIG["DATA"]["active_tmax"])
    tmin_full = float(CONFIG["DATA"]["tmin"])
    try:
        raw_fnames = mne.datasets.eegbci.load_data(sub, runs, verbose=False)
        raw = mne.concatenate_raws([mne.io.read_raw_edf(f, preload=True, verbose=False) for f in raw_fnames])
        mne.datasets.eegbci.standardize(raw)
        if factor_mode == "ica_only":
            raw.set_montage(mne.channels.make_standard_montage("standard_1005"), on_missing="ignore")
        if abs(float(raw.info["sfreq"]) - target_sfreq) > 1e-2:
            raw.resample(target_sfreq, verbose=False)
        raw.filter(1.0, 40.0, method="iir", verbose=False)
        if factor_mode == "ica_only":
            ica = ICA(n_components=15, max_iter="auto", random_state=CONFIG["SEED"])
            ica.fit(raw, decim=3, verbose=False)
            eog_indices, _ = ica.find_bads_eog(raw, ch_name="Fp1", verbose=False)
            muscle_indices, _ = ica.find_bads_muscle(raw, verbose=False)
            bads = list(set(eog_indices + muscle_indices))
            if bads:
                ica.exclude = bads
                ica.apply(raw, verbose=False)
        events, event_id = mne.events_from_annotations(raw, event_id=dict(T1=2, T2=3), verbose=False)
        canonical_ch, matched_raw_ch, _ = resolve_dataset_channels(raw.ch_names, CONFIG.get("CHANNEL_MODE", "sensorimotor_21"))
        picks = mne.pick_channels(raw.ch_names, include=matched_raw_ch, ordered=True)
        if factor_mode == "baseline_only":
            ep_full = mne.Epochs(raw, events, event_id, tmin=tmin_full, tmax=act_tmax, proj=False, picks=picks,
                                 baseline=(tmin_full, 0.0), preload=True, reject=None, verbose=False)
            epochs = ep_full.crop(tmin=act_tmin, tmax=act_tmax)
        else:
            epochs = mne.Epochs(raw, events, event_id, tmin=act_tmin, tmax=act_tmax, proj=False, picks=picks,
                                baseline=None, preload=True, reject=None, verbose=False)
        if factor_mode == "autoreject_only" and get_rejection_threshold is not None:
            try:
                epochs.drop_bad(reject=get_rejection_threshold(epochs, ch_types="eeg", verbose=False), verbose=False)
            except Exception:
                pass
        if len(epochs) == 0:
            return {"sub": sub, "status": "failed", "error": "All epochs dropped"}
        n_expected = int(round((act_tmax - act_tmin) * target_sfreq))
        X_ep = ensure_microvolt_scale(epochs.get_data()[:, :, :n_expected].astype(np.float32))
        y_ep = (epochs.events[:, -1] - 2).astype(np.int64)
        return {"sub": sub, "status": "success", "X": X_ep, "y": y_ep,
                "groups": [f"PhysionetMI_S{int(sub):03d}"] * len(y_ep), "ch_names": list(canonical_ch)}
    except Exception as e:
        return {"sub": sub, "status": "failed", "error": str(e)}


def _build_physionet_variant(factor_mode):
    from joblib import Parallel, delayed
    t0 = time.perf_counter()
    runs = CONFIG["DATASETS"]["PhysionetMI"].get("runs", [4, 8, 12])
    n_jobs = min(4, max(1, (os.cpu_count() or 4) // 2))
    print(f" [data] Building PhysionetMI [{factor_mode}] from EDF files (109 subjects)...")
    results = Parallel(n_jobs=n_jobs)(delayed(_process_physionet_subject_variant)(sub, runs, factor_mode) for sub in range(1, 110))
    X_list, y_list, g_list, ch_names, min_t = [], [], [], list(SENSORIMOTOR_21_CHANNELS), None
    for res in results:
        if res["status"] == "success" and len(res["X"]) > 0:
            X_list.append(res["X"])
            y_list.append(res["y"])
            g_list.extend(res["groups"])
            ch_names = res["ch_names"]
            min_t = res["X"].shape[2] if min_t is None else min(min_t, res["X"].shape[2])
    if not X_list:
        raise RuntimeError(f"PhysionetMI [{factor_mode}] could not be built (EDF files not available).")
    X_all = ensure_microvolt_scale(np.concatenate([x[:, :, :min_t] for x in X_list], axis=0))
    y_all = np.concatenate(y_list).astype(np.int64)
    groups_all = np.array(g_list)
    out_path = os.path.join(PATHS["checkpoints"], _physionet_variant_filename(factor_mode))
    os.makedirs(PATHS["checkpoints"], exist_ok=True)
    np.savez(out_path, X=X_all, y=y_all, groups=groups_all, ch_names=np.array(ch_names))
    label = "PhysionetMI_MOABB_FilterOnly" if factor_mode == "filter_only" else f"PhysionetMI_{factor_mode}"
    return {"dataset": label, "X": X_all, "y": y_all, "groups": groups_all, "ch_names": ch_names,
            "stage1_wall_sec": time.perf_counter() - t0, "source_file": out_path}


def _moabb_dataset_class(moabb_class_name):
    """The MOABB dataset class, or None. Also looks in moabb.datasets.fake (FakeDataset, used by the smoke test)."""
    import moabb.datasets as mb_datasets
    cls = getattr(mb_datasets, moabb_class_name, None)
    if cls is None:
        try:
            import moabb.datasets.fake as mb_fake
            cls = getattr(mb_fake, moabb_class_name, None)
        except Exception:
            cls = None
    return cls


def _instantiate_moabb_dataset(moabb_class_name, init_kwargs=None):
    cls = _moabb_dataset_class(moabb_class_name)
    if cls is None:
        raise ImportError(f"Dataset class '{moabb_class_name}' was not found in MOABB (needs MOABB >= 1.1).")
    valid_params = set(inspect.signature(cls.__init__).parameters.keys())
    kwargs = {k: v for k, v in (init_kwargs or {}).items() if k in valid_params}
    if "accept" in valid_params and "accept" not in kwargs:
        kwargs["accept"] = True
    return cls(**kwargs)


def _probe_channels(dataset_obj, subject_list, errors=None):
    """EEG channel names of the first subject whose raw data can be read (v3.5 logic). The raw data are released
    immediately afterwards (v4.2: the v3.5 code kept them in memory for the whole build). v4.2.1: the reason a
    subject could not be read is appended to `errors` (a list) instead of being dropped."""
    import gc
    import mne
    available_ch_names, probe_subject = None, None
    for probe_sub in subject_list:
        try:
            raw_dict = dataset_obj.get_data(subjects=[probe_sub])
            for sess_dict in raw_dict[probe_sub].values():
                for raw_inst in sess_dict.values():
                    eeg_picks = mne.pick_types(raw_inst.info, meg=False, eeg=True, stim=False, eog=False, emg=False, exclude=[])
                    available_ch_names = ([raw_inst.ch_names[i] for i in eeg_picks] if len(eeg_picks) > 0 else list(raw_inst.ch_names))
                    probe_subject = probe_sub
                    break
                if available_ch_names:
                    break
            del raw_dict
            gc.collect()
            if available_ch_names:
                break
        except Exception as e:
            if errors is not None:
                errors.append(f"subject {probe_sub}: {type(e).__name__}: {e}")
            continue
    return available_ch_names, probe_subject


def _channel_permutation(paradigm, dataset_obj, probe_subject, canonical_ch, available_ch_names, matched_raw_ch):
    """Order of the paradigm's output channels relative to the canonical grid order (v3.5 logic)."""
    ch_perm = None
    if probe_subject is not None:
        try:
            ep_probe, _, _ = paradigm.get_data(dataset=dataset_obj, subjects=[probe_subject], return_epochs=True)
            ep_ch_upper = [normalize_channel_name(c).upper() for c in ep_probe.info["ch_names"]]
            ch_perm = [ep_ch_upper.index(c.upper()) for c in canonical_ch if c.upper() in ep_ch_upper]
            del ep_probe
        except Exception:
            raw_sub_upper = [normalize_channel_name(c).upper() for c in available_ch_names if c in set(matched_raw_ch)]
            if len(raw_sub_upper) == len(canonical_ch):
                ch_perm = [raw_sub_upper.index(c.upper()) for c in canonical_ch]
    return ch_perm


def _moabb_subject_arrays(paradigm, dataset_obj, sub, ch_perm, act_tmin, act_tmax, max_sessions, target_sfreq):
    """Epochs of one subject in the project format (v3.5 logic, shared by the development and held-out builds):
    first max_sessions sessions, window act_tmin..act_tmax s after the start of the MOABB imagery interval,
    float32, label 1 = right hand. Returns (dict or None, reason)."""
    X_sub, labels_sub, meta_sub = paradigm.get_data(dataset=dataset_obj, subjects=[sub])
    if len(X_sub) == 0:
        return None, "no epochs"
    if ch_perm is not None and len(ch_perm) == X_sub.shape[1]:
        X_sub = X_sub[:, ch_perm, :]
    sessions = []
    if "session" in meta_sub.columns and max_sessions > 0:
        keep_sessions = list(dict.fromkeys(meta_sub["session"].tolist()))[:max_sessions]
        sess_mask = meta_sub["session"].isin(set(keep_sessions)).to_numpy()
        X_sub, labels_sub = X_sub[sess_mask], np.asarray(labels_sub)[sess_mask]
        sessions = [str(v) for v in keep_sessions]
    if len(X_sub) < 6:
        return None, f"only {len(X_sub)} trials"
    n_total_samples = X_sub.shape[2]
    start_idx = min(max(0, int(round(act_tmin * target_sfreq))), max(0, n_total_samples - 16))
    end_idx = min(n_total_samples, int(round(act_tmax * target_sfreq)))
    if end_idx - start_idx < 16:
        start_idx, end_idx = 0, n_total_samples
    X_crop = X_sub[:, :, start_idx:end_idx].astype(np.float32, copy=False)
    labels_arr = np.asarray([str(lbl).lower() for lbl in labels_sub])
    y_sub = np.where(np.char.find(labels_arr, "right") >= 0, 1, 0).astype(np.int64)
    if len(np.unique(y_sub)) < 2:
        return None, "only one class"
    return {"X": X_crop, "y": y_sub, "sessions": sessions, "epoch_samples": int(n_total_samples)}, ""


def _build_dataset_from_moabb(dataset_name, ds_cfg, target_sfreq):
    """Development datasets (--allow-download only). Same steps as v3.5; v4.2 only moved them into the helper
    functions above so that the held-out build (heldout.py) uses exactly the same code."""
    from moabb.paradigms import LeftRightImagery
    t0 = time.perf_counter()
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    act_tmin, act_tmax = float(ds_cfg.get("active_tmin", 0.5)), float(ds_cfg.get("active_tmax", 4.0))
    max_sessions = int(ds_cfg.get("max_sessions", 1))
    print(f" [data] Loading {dataset_name} via MOABB LeftRightImagery (download may take long)...")
    dataset_obj = _instantiate_moabb_dataset(ds_cfg.get("moabb_class", dataset_name), init_kwargs=ds_cfg.get("init_kwargs"))
    subject_list = list(dataset_obj.subject_list)
    available_ch_names, probe_subject = _probe_channels(dataset_obj, subject_list)
    if not available_ch_names:
        raise RuntimeError(f"{dataset_name}: Could not read valid EEG channels from any subject.")
    canonical_ch, matched_raw_ch, _ = resolve_dataset_channels(available_ch_names, channel_mode)
    paradigm = LeftRightImagery(fmin=1.0, fmax=40.0, tmin=0.0, tmax=None, resample=target_sfreq, channels=matched_raw_ch)
    ch_perm = _channel_permutation(paradigm, dataset_obj, probe_subject, canonical_ch, available_ch_names, matched_raw_ch)

    X_list, y_list, groups_list, min_time_samples = [], [], [], None
    for sub in subject_list:
        try:
            res, _ = _moabb_subject_arrays(paradigm, dataset_obj, sub, ch_perm, act_tmin, act_tmax, max_sessions, target_sfreq)
            if res is None:
                continue
            X_crop, y_sub = res["X"], res["y"]
            min_time_samples = X_crop.shape[2] if min_time_samples is None else min(min_time_samples, X_crop.shape[2])
            X_list.append(X_crop)
            y_list.append(y_sub)
            groups_list.extend([_format_subject_group_id(dataset_name, sub)] * len(y_sub))
        except Exception as e:
            logger.warning(f"{dataset_name} subject {sub} failed: {e}")
    if not X_list:
        raise RuntimeError(f"{dataset_name}: No subject could be processed successfully.")
    X_all = ensure_microvolt_scale(np.concatenate([x[:, :, :min_time_samples] for x in X_list], axis=0))
    y_all = np.concatenate(y_list).astype(np.int64)
    groups_all = np.array(groups_list)
    ckpt_path = write_dataset_checkpoint(dataset_name, ds_cfg, canonical_ch, X_all, y_all, groups_all)
    print(f" [data] {dataset_name}: {len(np.unique(groups_all))} subjects, {len(X_all)} trials -> {ckpt_path}")
    return {"dataset": dataset_name, "X": X_all, "y": y_all, "groups": groups_all, "ch_names": canonical_ch,
            "stage1_wall_sec": time.perf_counter() - t0, "source_file": ckpt_path}


def checkpoint_path_for(dataset_name, ds_cfg, canonical_ch, out_dir=None):
    channel_mode = CONFIG.get("CHANNEL_MODE", "sensorimotor_21")
    ckpt_hash = compute_dataset_checkpoint_hash(dataset_name, ds_cfg, canonical_ch)
    tag = f"{CKPT_FORMAT_TAG}_{dataset_name}_{channel_mode}_{ckpt_hash}"
    return os.path.join(out_dir or PATHS["checkpoints"], f"checkpoint_{tag}.npz")


def write_dataset_checkpoint(dataset_name, ds_cfg, canonical_ch, X_all, y_all, groups_all, out_dir=None):
    """Writes the checkpoint file (same format and name as v3.4/v3.5); atomic (temporary file, then rename)."""
    out_dir = out_dir or PATHS["checkpoints"]
    os.makedirs(out_dir, exist_ok=True)
    ckpt_path = checkpoint_path_for(dataset_name, ds_cfg, canonical_ch, out_dir)
    tmp = ckpt_path[:-4] + f".{os.getpid()}.tmp.npz"
    np.savez(tmp, X=X_all, y=y_all, groups=groups_all, ch_names=np.array(canonical_ch))
    os.replace(tmp, ckpt_path)
    return ckpt_path
