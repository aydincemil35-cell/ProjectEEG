"""v4.1 leakage tests (synthetic data; EEGNet replaced by the classical stand-in FakeDANN).

    python tests/test_no_leakage.py

1. Outer protocol: replacing one test subject's EVALUATION trials by noise must not change anything that is decided
   before that subject is scored: the fold's hyper-parameters and ensemble weights, the zero-shot / fine-tuned scores
   of the other subjects of the same fold, and the subject's own calibration-trial covariates.
2. Inner protocol: the feature extractors and the inner EEGNet model used to choose the hyper-parameters are fitted
   without the inner-validation subjects, and those subjects are aligned with their calibration trials only.
"""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402  (thread settings before numpy)
import numpy as np  # noqa: E402


def _data(n_sub=20, n_tr=48, seed=3):
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(seed)
    Xs, ys, gs = [], [], []
    for s in range(1, n_sub + 1):
        X, y = make_subject_trials(rng, n_tr, CH_POOL, 400)
        Xs.append(X)
        ys.append(y)
        gs.extend([s] * len(y))
    return np.concatenate(Xs), np.concatenate(ys).astype(np.int64), np.array(gs), list(CH_POOL)


def _setup(tmp):
    import fake_dann
    fake_dann.install()
    config.set_paths(results_root=os.path.join(tmp, "res"), data_root=os.path.join(tmp, "data"))
    config.ensure_dirs()


def test_outer_eval_trials_do_not_leak():
    import pandas as pd
    from evaluation import evaluate_cross_subject, fold_partition, split_subject_trials
    tmp = tempfile.mkdtemp(prefix="leak_")
    try:
        _setup(tmp)
        X, y, g, ch = _data()
        base = evaluate_cross_subject(X, y, g, dataset_name="LeakTest", ch_names=ch, collect_variants=True, verbose=False)
        folds = fold_partition(g, config.CONFIG["TRAINING"]["n_splits"])
        fold_k, (_, test_idx) = 0, folds[0]
        target = int(np.unique(g[test_idx])[0])
        sub_idx = np.where(g == target)[0]
        _, _, _, _, _, eval_gidx = split_subject_trials(np.zeros(len(sub_idx)), y[sub_idx], idx_sub=sub_idx)
        X2 = X.copy()
        X2[eval_gidx] = np.random.default_rng(99).normal(scale=float(X.std()), size=X2[eval_gidx].shape).astype(np.float32)
        pert = evaluate_cross_subject(X2, y, g, dataset_name="LeakTest", ch_names=ch, collect_variants=True, verbose=False)

        hp_cols = ["K", "Shrinkage", "Target_Ratio", "Blend_Alpha", "W_FBCSP", "W_DANN", "W_TS"]
        h1 = base["hyperparams_df"][base["hyperparams_df"]["Fold"] == fold_k + 1][["Model"] + hp_cols].reset_index(drop=True)
        h2 = pert["hyperparams_df"][pert["hyperparams_df"]["Fold"] == fold_k + 1][["Model"] + hp_cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(h1, h2)

        cols = ["Zero_Shot_BAcc", "Fine_Tuned_BAcc", "Zero_Shot_AUC", "Fine_Tuned_AUC", "Zero_Shot_Brier", "Fine_Tuned_Brier",
                "ZS_Calib_BAcc", "Mu_Lat_dB_Calib", "Beta_Lat_dB_Calib"]
        others = [s for s in np.unique(g[test_idx]) if s != target]
        a = base["df"][base["df"]["Subject"].isin(others)].sort_values(["Model", "Subject"])[cols].to_numpy(float)
        b = pert["df"][pert["df"]["Subject"].isin(others)].sort_values(["Model", "Subject"])[cols].to_numpy(float)
        assert np.allclose(a, b, rtol=0, atol=1e-12, equal_nan=True), "other subjects of the fold changed"

        own_cols = ["ZS_Calib_BAcc", "Mu_Lat_dB_Calib", "Beta_Lat_dB_Calib", "Calib_Trials", "Eval_Trials"]
        a = base["df"][base["df"]["Subject"] == target].sort_values("Model")[own_cols].to_numpy(float)
        b = pert["df"][pert["df"]["Subject"] == target].sort_values("Model")[own_cols].to_numpy(float)
        assert np.allclose(a, b, rtol=0, atol=1e-12, equal_nan=True), "calibration-trial covariates of the subject changed"
        chg = (base["df"][base["df"]["Subject"] == target]["Fine_Tuned_BAcc"].to_numpy()
               != pert["df"][pert["df"]["Subject"] == target]["Fine_Tuned_BAcc"].to_numpy()).any()
        print(f"   outer: fold {fold_k + 1} unchanged for {len(others)} other subjects; perturbed subject's own scores changed: {bool(chg)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_inner_validation_subjects_not_in_inner_training():
    import evaluation as ev
    import fake_dann
    tmp = tempfile.mkdtemp(prefix="leak_")
    try:
        _setup(tmp)
        X, y, g, ch = _data(n_sub=25)
        Xc = X - X.mean(axis=1, keepdims=True)
        cov = ev.prepare_global_covariance_cache(Xc, y, g, use_ea=True, dataset_name="LeakInner", ch_names=ch)
        train_idx = np.where(g <= 20)[0]
        fold_seed = 42
        val_subs = set(ev.inner_validation_subjects(g[train_idx], fold_seed).tolist())
        assert len(val_subs) >= 2

        seen, ea_calls = [], []
        orig_fit, orig_ea = ev._fit_extractor, ev.EuclideanAlignment.fit_from_covariances

        def spy_fit(name, cov_cache, idx, y_idx, use_ea=True):
            seen.append(set(np.unique(g[idx]).tolist()))
            return orig_fit(name, cov_cache, idx, y_idx, use_ea=use_ea)

        def spy_ea(self, covs):
            ea_calls.append(len(covs))
            return orig_ea(self, covs)
        ev._fit_extractor = spy_fit
        ev.EuclideanAlignment.fit_from_covariances = spy_ea
        try:
            cm = ev.fit_classical_model(config.M_FBCSP, cov, y, g, train_idx, fold_seed)
        finally:
            ev._fit_extractor = orig_fit
            ev.EuclideanAlignment.fit_from_covariances = orig_ea
        assert len(seen) == 2, seen
        assert not (seen[0] & val_subs), "inner extractor was fitted on inner-validation subjects"
        assert seen[1] == set(np.unique(g[train_idx]).tolist()), "outer extractor must use all training subjects"
        n_cal = int(config.CONFIG["TRAINING"]["calibration_trials"])
        assert ea_calls and all(n == n_cal for n in ea_calls), f"inner-validation EA must use {n_cal} calibration trials: {ea_calls}"
        assert cm.info["n_inner_val"] == len(val_subs)

        fits = []

        class SpyDANN(fake_dann.FakeDANN):
            def fit(self, Xf, yf, groups=None):
                fits.append(set(np.unique(groups).tolist()))
                return super().fit(Xf, yf, groups=groups)
        import models
        orig_cls = models.TorchClassifierWrapper
        models.TorchClassifierWrapper = SpyDANN
        try:
            dm = ev.fit_deep_model(Xc, cov, y, g, train_idx, fold_seed)
        finally:
            models.TorchClassifierWrapper = orig_cls
        assert len(fits) == 2 and fits[0] == set(np.unique(g[train_idx]).tolist()) and not (fits[1] & val_subs)
        assert dm.info["n_inner_val"] == len(val_subs)
        print(f"   inner: {len(val_subs)} inner-validation subjects excluded from the inner FBCSP and inner EEGNet fits; "
              f"their alignment used {n_cal} calibration trials")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
