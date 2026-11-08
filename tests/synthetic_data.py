"""Synthetic stand-ins for the v3.5 checkpoint files (TEST USE ONLY).

Writes files with exactly the names and array layout data_io.py expects, so the whole v4.1 pipeline can
be exercised without the real EEG data. The signals are simple motor-imagery-like sources (class-dependent
mu/beta power over C3/C4 with subject-specific mixing); they say nothing about real accuracy."""
import os
import json

import numpy as np

CH_POOL = ["FC5", "FC3", "FC1", "FCz", "FC2", "FC4", "FC6", "C5", "C3", "C1", "Cz", "C2", "C4", "C6",
           "CP5", "CP3", "CP1", "CPz", "CP2", "CP4", "CP6"]
BNCI_LIKE = ["FC3", "FC1", "FCz", "FC2", "FC4", "C5", "C3", "C1", "Cz", "C2", "C4", "C6", "CP3", "CP1", "CPz", "CP2", "CP4"]


def make_subject_trials(rng, n_trials, ch_names, n_times, sfreq=160.0, effect=0.7, shift=0.0):
    n_ch = len(ch_names)
    t = np.arange(n_times) / sfreq
    A = np.eye(n_ch) + 0.25 * rng.normal(size=(n_ch, n_ch))
    gain = rng.uniform(0.6, 1.4)
    i3, i4 = ch_names.index("C3"), ch_names.index("C4")
    y = np.array([0, 1] * (n_trials // 2))
    X = np.empty((n_trials, n_ch, n_times), dtype=np.float32)
    for k, yi in enumerate(y):
        src = rng.normal(0.0, 1.0, size=(n_ch, n_times))
        for ch, sign in ((i3, 1.0), (i4, -1.0)):
            amp = 1.0 + effect * sign * (1 if yi == 1 else -1) * 0.5 + shift
            ph = rng.uniform(0, 2 * np.pi)
            src[ch] += 2.0 * amp * np.sin(2 * np.pi * rng.uniform(9.0, 12.0) * t + ph)
            src[ch] += 1.2 * amp * np.sin(2 * np.pi * rng.uniform(18.0, 24.0) * t + ph)
        X[k] = gain * 10.0 * (A @ src)
    return X, y


def write_dataset(path, name, n_sub, n_trials, ch_names, n_times, seed, effect=0.7, shift=0.0):
    rng = np.random.default_rng(seed)
    Xs, ys, gs = [], [], []
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_trials, ch_names, n_times, effect=effect, shift=shift)
        Xs.append(X)
        ys.append(y)
        gs.extend([f"{name}_S{s:03d}"] * len(y))
    np.savez(path, X=np.concatenate(Xs), y=np.concatenate(ys).astype(np.int64), groups=np.array(gs), ch_names=np.array(ch_names))


def build_synthetic_checkpoints(ckpt_dir, n_sub=10, small=True):
    """Creates every file the pipeline reads (7 benchmark datasets + PhysionetMI control variants)."""
    import config
    from data_io import compute_dataset_checkpoint_hash
    os.makedirs(ckpt_dir, exist_ok=True)
    sf = 160.0
    specs = {  # name: (channels, trials per subject, n_times)
        "BNCI2014_001": (BNCI_LIKE, 48, 400),
        "Cho2017": (CH_POOL, 48 if small else 200, 400),
        "Dreyer2023": (CH_POOL, 140, 400),
        "Lee2019_MI": (CH_POOL, 48, 400),
        "Liu2024": (CH_POOL[:7] + CH_POOL[7:14] + ["CP3", "CP4"], 40, 320),
        "Shin2017A": (CH_POOL, 40, 400),
    }
    for i, (name, (chs, n_tr, n_t)) in enumerate(specs.items()):
        ds_cfg = config.CONFIG["DATASETS"][name]
        h = compute_dataset_checkpoint_hash(name, ds_cfg, chs)
        path = os.path.join(ckpt_dir, f"checkpoint_v3_4_{name}_sensorimotor_21_{h}.npz")
        write_dataset(path, name, n_sub, n_tr, chs, n_t, seed=100 + i)
    phys = os.path.join(ckpt_dir, "checkpoint_v3_4_PhysionetMI_moabb_filteronly_sensorimotor_21.npz")
    write_dataset(phys, "PhysionetMI", n_sub + 2, 44, CH_POOL, 560, seed=7)
    for j, mode in enumerate(("baseline_only", "ica_only", "autoreject_only")):
        write_dataset(os.path.join(ckpt_dir, f"checkpoint_v3_4_PhysionetMI_factor_{mode}_sensorimotor_21.npz"),
                      "PhysionetMI", n_sub + 2, 44, CH_POOL, 560, seed=7, shift=0.05 * (j + 1))
    h = compute_dataset_checkpoint_hash("PhysionetMI", config.CONFIG["DATASETS"]["PhysionetMI"], CH_POOL)
    write_dataset(os.path.join(ckpt_dir, f"checkpoint_v3_3_PhysionetMI_sensorimotor_21_{h}.npz"),
                  "PhysionetMI", n_sub + 2, 44, CH_POOL, 560, seed=8, shift=0.4)
    with open(os.path.join(ckpt_dir, "README_SYNTHETIC.txt"), "w") as fh:
        fh.write("synthetic test data\n")
    return sorted(os.listdir(ckpt_dir))
