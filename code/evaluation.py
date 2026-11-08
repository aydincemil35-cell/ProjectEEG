"""
ProjectEEG v4.1 - within-dataset cross-subject evaluation and the model-fitting helpers shared by all stages.

Protocol (unchanged since v3.5): subject-wise K-fold cross-validation; per fold FBCSP, TS-LDA and EEGNet-DANN are
trained on the training subjects; each test subject is personalised with its first 20 calibration trials
(class-balanced, chronological) and evaluated on the remaining trials. Zero-shot (ZS) = the fold model without
label use; the subject's 20 calibration trials are used, unlabelled, for Euclidean alignment. Fine-tuned (FT) =
the same model adapted with the labels of those 20 trials.

v4.1 changes that affect results (decided before any v4.x result; docs/ANALYSIS_PLAN.md):
  * Nested inner validation that reproduces the outer protocol. v4.0 (and v3.5) chose the adaptation settings and
    ensemble weights on 'inner-validation' subjects whose data had also trained the CSP filters, the tangent-space
    reference point and the EEGNet-DANN, and whose Euclidean alignment used all of their trials. Now the feature
    extractors (and a separate inner EEGNet-DANN) are trained on the inner-training subjects only, and every
    inner-validation subject is aligned with its first 20 trials and scored on its remaining trials, exactly like a
    test subject.
  * One FBCSP definition everywhere (CONFIG TRAINING fbcsp_n_components; v4.0 Stages C-E used 6 components).
  * Stage C/D/E use the same fitting helpers as Stage B (fit_classical_model, fit_deep_model), so a model with the
    same data and seed is the same model in every stage.
v4.1 additions that do not change the primary numbers: per-subject ROC-AUC and Brier score, zero-shot accuracy on
the calibration trials, mu/beta lateralisation from the calibration trials, per-fold hyper-parameters and EEGNet
training-loss curves, optional reshuffled subject partitions (Stage C-1 repeated cross-validation).
"""
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import copy
import time
import hashlib
from contextlib import contextmanager
from datetime import datetime
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon
from scipy.special import expit
from sklearn.base import clone
from sklearn.model_selection import GroupKFold
from sklearn.metrics import balanced_accuracy_score, cohen_kappa_score, f1_score, log_loss, roc_auc_score
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.preprocessing import StandardScaler
from data_io import ensure_microvolt_scale
from models import (
    EuclideanAlignment,
    AdaptiveLDAClassifier,
    FastRegularizedCovariances,
    FBCSP,
    FastLogEuclidTangentSpace,
    compute_trial_covariances,
    batch_spd_logm
)
from config import (CONFIG, PATHS, RUNTIME, PHYSIONET_ANOMALOUS_SUBJECTS, logger, set_global_seed,
                    M_FBCSP, M_TS, M_DANN, M_ENS2, M_ENS3)
from stats import (compute_bootstrap_ci, holm_bonferroni_adjust, brier_score_binary, brier_softmax_weights)


def _filter_data(*args, **kwargs):
    from mne.filter import filter_data
    return filter_data(*args, **kwargs)


def split_subject_trials(X_sub, y_sub, ratio=None, n_calib_trials=None, idx_sub=None):
    use_balanced = CONFIG["ABLATION"].get("use_balanced_chrono_split", True)
    calib_mode = CONFIG["TRAINING"].get("calibration_mode", "fixed_trials")
    max_frac = float(CONFIG["TRAINING"].get("max_calib_fraction", 0.45))

    if n_calib_trials is None and calib_mode == "fixed_trials":
        n_calib_trials = int(CONFIG["TRAINING"].get("calibration_trials", 20))
    if ratio is None:
        ratio = float(CONFIG["TRAINING"].get("calibration_ratio", 0.40))

    n_total = len(X_sub)
    if n_calib_trials is not None and n_calib_trials > 0:
        max_allowed = max(2, int(n_total * max_frac))
        target_n_calib = min(int(n_calib_trials), max_allowed)
    else:
        target_n_calib = max(2, int(n_total * float(ratio)))

    idx_0 = np.where(y_sub == 0)[0]
    idx_1 = np.where(y_sub == 1)[0]

    if (not use_balanced) or len(idx_0) < 2 or len(idx_1) < 2:
        split_pt = min(max(1, target_n_calib), n_total - 1)
        tune_local = np.arange(split_pt)
        eval_local = np.arange(split_pt, n_total)
    else:
        n_0 = min(len(idx_0) - 1, max(1, target_n_calib // 2))
        n_1 = min(len(idx_1) - 1, max(1, target_n_calib - n_0))
        tune_local = np.sort(np.concatenate([idx_0[:n_0], idx_1[:n_1]]))
        eval_local = np.sort(np.concatenate([idx_0[n_0:], idx_1[n_1:]]))

    if idx_sub is not None:
        return (
            X_sub[tune_local], y_sub[tune_local],
            X_sub[eval_local], y_sub[eval_local],
            idx_sub[tune_local], idx_sub[eval_local]
        )
    return X_sub[tune_local], y_sub[tune_local], X_sub[eval_local], y_sub[eval_local]


def resolve_c3_c4_indices(ch_names, n_ch):
    if ch_names is not None and len(ch_names) == n_ch:
        upper_ch = [str(c).upper() for c in ch_names]
        if "C3" in upper_ch and "C4" in upper_ch:
            return upper_ch.index("C3"), upper_ch.index("C4")
    c3_idx = CONFIG["DATA"].get("c3_index", 8)
    c4_idx = CONFIG["DATA"].get("c4_index", 12)
    if n_ch > max(c3_idx, c4_idx):
        return c3_idx, c4_idx
    return None, None


def calibration_lateralization(cov_cache, tune_gidx, y_tune, ch_names):
    """Descriptive per-subject covariates from the calibration trials only (no evaluation trial is used):
    mu (8-12 Hz) and beta (12-24 Hz) lateralisation contrast in dB,
        mean over left-hand trials of [10 log10 P(C3) - 10 log10 P(C4)] minus the same mean over right-hand trials.
    Positive = the expected contralateral desynchronisation. Computed from the non-aligned (CAR) band covariances."""
    fb = cov_cache["fbcsp_covs_raw"]
    c3, c4 = resolve_c3_c4_indices(ch_names, fb.shape[-1])
    y_tune = np.asarray(y_tune)
    if c3 is None or c4 is None or not (np.any(y_tune == 0) and np.any(y_tune == 1)):
        return np.nan, np.nan
    out = []
    for bands in ((1,), (2, 3, 4)):
        p3 = np.mean([fb[b][tune_gidx, c3, c3] for b in bands], axis=0).astype(np.float64)
        p4 = np.mean([fb[b][tune_gidx, c4, c4] for b in bands], axis=0).astype(np.float64)
        d = 10.0 * np.log10(np.maximum(p3, 1e-20)) - 10.0 * np.log10(np.maximum(p4, 1e-20))
        out.append(float(np.mean(d[y_tune == 0]) - np.mean(d[y_tune == 1])))
    return out[0], out[1]


def _compute_data_content_fingerprint(X):
    """Hash of the full EEG array (v4.1; v4.0 hashed a small sample, so data that differed outside the sample could
    reuse a stale cache). About 1 s per 500 MB."""
    if X.size == 0:
        return "empty"
    h = hashlib.blake2b(digest_size=12)
    Xc = np.ascontiguousarray(X, dtype=np.float32)
    h.update(repr(Xc.shape).encode())
    h.update(memoryview(Xc).cast("B"))
    return h.hexdigest()


def find_existing_cov_cache(cov_cache_path, n_samples, n_ch, ref_var_00):
    """Returns the cache path if it exists and its first covariance matches the data (content check)."""
    if os.path.exists(cov_cache_path):
        try:
            with np.load(cov_cache_path) as data:
                b_covs = data["broadband_covs"]
                if b_covs.shape == (n_samples, n_ch, n_ch):
                    cached_v00 = float(b_covs[0, 0, 0])
                    if abs(cached_v00 - ref_var_00) <= max(0.02 * abs(ref_var_00), 1e-4):
                        return cov_cache_path
        except Exception:
            pass
    return None


def build_multiband_riemann_covs(fbcsp_covs, riem_covs):
    if not CONFIG["ABLATION"].get("use_multiband_riemann", True):
        return riem_covs
    mu_cov = fbcsp_covs[1]
    beta_cov = np.mean(fbcsp_covs[2:5], axis=0)
    return np.stack([mu_cov, beta_cov, riem_covs], axis=0)


def prepare_global_covariance_cache(X, y, groups, use_ea=True, results_dir=None, dataset_name="PhysionetMI", ch_names=None):
    """Band-pass filters every trial once (7 FBCSP bands + 8-30 Hz) and caches the trial covariances in
    the covariance cache folder (key = dataset, shape, channels, bands and a content fingerprint). The file is
    written atomically, so parallel workers never read a half-written cache."""
    t0 = time.perf_counter()
    cache_dir = PATHS["cov_cache"]
    os.makedirs(cache_dir, exist_ok=True)
    sfreq = float(CONFIG["DATA"]["target_sfreq"])
    fbcsp_bands = CONFIG["FBCSP_BANDS"]
    riem_band = CONFIG["RIEMANN_BAND"]
    n_samples, n_ch, _ = X.shape

    ch_signature = ",".join(ch_names) if ch_names else f"ch{n_ch}"
    v30_payload = (
        f"{dataset_name}_{X.shape}_{ch_signature}_{sfreq}_"
        f"{fbcsp_bands}_{riem_band}_{CONFIG['ABLATION'].get('use_car_before_ea', True)}"
    )
    try:
        import mne
        filt_version = getattr(mne, "__version__", "?")
    except Exception:
        filt_version = "?"
    content_fp = _compute_data_content_fingerprint(X)
    cache_key = hashlib.md5(f"{v30_payload}_{content_fp}_mne{filt_version}".encode()).hexdigest()[:12]
    cov_cache_path = os.path.join(cache_dir, f"cov_{dataset_name}_{cache_key}.npz")

    ref_cov_0 = compute_trial_covariances(X[:1], centered=True)
    ref_var_00 = float(ref_cov_0[0, 0, 0])

    existing_cov_path = find_existing_cov_cache(cov_cache_path, n_samples, n_ch, ref_var_00)

    loaded = False
    if existing_cov_path is not None:
        try:
            with np.load(existing_cov_path) as data:
                broadband_covs = data["broadband_covs"]
                fbcsp_covs_raw = data["fbcsp_covs_raw"]
                riem_covs_raw = data["riem_covs_raw"]
            loaded = True
            print(f" [cache] [{dataset_name}] band covariances loaded ({os.path.basename(existing_cov_path)})")
        except Exception as e:  # unreadable cache file: recompute
            print(f" [cache] [{dataset_name}] cache file unreadable ({type(e).__name__}); recomputing")
    if not loaded:
        # identical numbers for any n_jobs; inside a parallel worker one process avoids oversubscription
        n_jobs_filt = 1 if RUNTIME.get("in_worker") else CONFIG.get("CPU_THREADS", 4)
        print(f" [cache] [{dataset_name}] filtering 7 FBCSP bands + 8-30 Hz once ({n_samples} trials, {n_ch} channels)...")
        broadband_covs = compute_trial_covariances(X, centered=True).astype(np.float32, copy=False)
        fbcsp_covs_raw = np.empty((len(fbcsp_bands), n_samples, n_ch, n_ch), dtype=np.float32)

        X_f64 = np.asarray(X, dtype=np.float64)
        for b_idx, (l_freq, h_freq) in enumerate(fbcsp_bands):
            X_filt = _filter_data(
                X_f64, sfreq=sfreq, l_freq=float(l_freq), h_freq=float(h_freq),
                method="iir", n_jobs=n_jobs_filt, verbose=False, copy=True
            ).astype(np.float32, copy=False)
            fbcsp_covs_raw[b_idx] = compute_trial_covariances(X_filt, centered=True)

        X_riem = _filter_data(
            X_f64, sfreq=sfreq, l_freq=float(riem_band[0]), h_freq=float(riem_band[1]),
            method="iir", n_jobs=n_jobs_filt, verbose=False, copy=True
        ).astype(np.float32, copy=False)
        riem_covs_raw = compute_trial_covariances(X_riem, centered=True)

        tmp_path = f"{cov_cache_path}.{os.getpid()}.tmp.npz"
        try:
            np.savez(tmp_path, broadband_covs=broadband_covs, fbcsp_covs_raw=fbcsp_covs_raw, riem_covs_raw=riem_covs_raw)
            os.replace(tmp_path, cov_cache_path)
        except Exception as e:
            print(f" [cache] [{dataset_name}] could not write the covariance cache ({type(e).__name__}: {e})")
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    dual_stream = CONFIG["ABLATION"].get("use_dual_stream_spectral_ea", True)
    full_subject_ea_cov = {}
    full_subject_ea_ts = {}
    eye_ch = np.eye(n_ch, dtype=np.float32)

    for s in np.unique(groups):
        m_s = (groups == s)
        if use_ea:
            ea_c = EuclideanAlignment().fit_from_covariances(riem_covs_raw[m_s])
            full_subject_ea_cov[s] = ea_c.R_inv_sqrt
            if dual_stream:
                ea_t = EuclideanAlignment().fit_from_covariances(broadband_covs[m_s])
                full_subject_ea_ts[s] = ea_t.R_inv_sqrt
            else:
                full_subject_ea_ts[s] = ea_c.R_inv_sqrt
        else:
            full_subject_ea_cov[s] = eye_ch
            full_subject_ea_ts[s] = eye_ch

    fbcsp_covs_train_ea = np.empty_like(fbcsp_covs_raw)
    riem_covs_train_ea = np.empty_like(riem_covs_raw)
    for s, W in full_subject_ea_cov.items():
        m = (groups == s)
        WT = W.T
        fbcsp_covs_train_ea[:, m] = (W @ fbcsp_covs_raw[:, m]) @ WT
        riem_covs_train_ea[m] = (W @ riem_covs_raw[m]) @ WT

    riem_multiband_train_ea = build_multiband_riemann_covs(fbcsp_covs_train_ea, riem_covs_train_ea)
    cov_reg_step = FastRegularizedCovariances(shrinkage=0.1, eps=1e-3)
    riem_reg_train_ea = cov_reg_step.transform(riem_multiband_train_ea)
    riem_log_train_ea = batch_spd_logm(riem_reg_train_ea)

    print(f" [cache] [{dataset_name}] covariances + EA + log-Euclidean features ready ({time.perf_counter() - t0:.1f}s)")
    return {
        "broadband_covs": broadband_covs,
        "fbcsp_covs_raw": fbcsp_covs_raw,
        "riem_covs_raw": riem_covs_raw,
        "full_subject_ea_cov": full_subject_ea_cov,
        "full_subject_ea_ts": full_subject_ea_ts,
        "fbcsp_covs_train_ea": fbcsp_covs_train_ea,
        "riem_log_train_ea": riem_log_train_ea
    }


def apply_target_feature_recentering(X_tune_scaled, X_eval_scaled, y_tune=None, base_clf=None, tau=None, force_mode=None):
    if base_clf is not None and hasattr(base_clf, "compute_gated_recenter_shift"):
        shift = base_clf.compute_gated_recenter_shift(
            X_tune_scaled, y_tune=y_tune, tau=tau, force_mode=force_mode
        )
    else:
        if not CONFIG["ABLATION"].get("use_feature_recentering", True):
            shift = np.zeros((1, X_tune_scaled.shape[1]), dtype=X_tune_scaled.dtype)
        else:
            if tau is None:
                tau = float(CONFIG["TRAINING"].get("recenter_tau", 4.0))
            n_t = len(X_tune_scaled)
            weight = float(n_t) / float(n_t + tau)
            if y_tune is not None and np.any(y_tune == 0) and np.any(y_tune == 1):
                tune_mean = 0.5 * (
                    np.mean(X_tune_scaled[y_tune == 0], axis=0, keepdims=True) +
                    np.mean(X_tune_scaled[y_tune == 1], axis=0, keepdims=True)
                )
            else:
                tune_mean = np.mean(X_tune_scaled, axis=0, keepdims=True)
            shift = weight * tune_mean
    return X_tune_scaled - shift, X_eval_scaled - shift, shift


def fit_personalized_lda(base_clf, src_feat, y_src, tune_feat, y_tune, target_ratio):
    use_analytical = CONFIG["ABLATION"].get("use_analytical_adaptive_lda", True)
    if use_analytical and hasattr(base_clf, "adapt_to_target"):
        return base_clf.adapt_to_target(tune_feat, y_tune, target_weight=target_ratio)

    clf_ft = clone(base_clf)
    n_src = len(src_feat)
    n_tgt = max(1, len(tune_feat))
    repeats = max(1, int((target_ratio * n_src) / n_tgt))
    X_combined = np.vstack([src_feat, np.repeat(tune_feat, repeats, axis=0)])
    y_combined = np.concatenate([y_src, np.repeat(y_tune, repeats, axis=0)])
    clf_ft.fit(X_combined, y_combined)
    return clf_ft


def _selector_from_scores(k, scores, pvalues, X_fit, y_fit):
    """SelectKBest that reuses precomputed ANOVA scores (sklearn's own top-k mask is used, so the
    selected columns, tie handling and order are identical to SelectKBest(f_classif, k).fit(X_fit, y_fit))."""
    sel = SelectKBest(f_classif, k=k)
    sel.scores_ = scores
    sel.pvalues_ = pvalues
    sel.n_features_in_ = X_fit.shape[1]
    try:
        sel.transform(X_fit[:1])
        return sel
    except Exception:  # very old/new sklearn internals: fall back to a normal fit
        return SelectKBest(f_classif, k=k).fit(X_fit, y_fit)


# =============================================================================================
# Nested inner validation (v4.1): the inner split reproduces the outer protocol
# =============================================================================================
def inner_validation_subjects(train_groups, fold_seed):
    """The inner-validation subjects of one fold (same rule as v3.5/v4.0: up to 15 subjects, at most 1/5 of the
    training subjects, drawn with RandomState(fold_seed))."""
    unique_train_subs = np.unique(train_groups)
    n_val = min(CONFIG["TUNING_GRID"]["inner_val_subjects"], max(2, len(unique_train_subs) // 5))
    rng = np.random.RandomState(fold_seed)
    return rng.choice(unique_train_subs, size=n_val, replace=False)


def _val_splits(y, groups, pool_idx, val_subs):
    """Calibration/evaluation split of every inner-validation subject, as global trial indices (recording order)."""
    pool_idx = np.asarray(pool_idx)
    g_pool = np.asarray(groups)[pool_idx]
    out = []
    for s in val_subs:
        gidx = pool_idx[g_pool == s]
        if len(gidx) < 5:
            continue
        y_s = np.asarray(y)[gidx]
        _, y_t, _, y_e, t_g, e_g = split_subject_trials(np.zeros(len(gidx)), y_s, idx_sub=gidx)
        if len(y_e) == 0 or len(np.unique(y_t)) < 2:
            continue
        out.append((s, t_g, y_t, e_g, y_e))
    return out


def _clip_proba(proba):
    """v4.3.1: probabilities clipped to [0, 1] before log_loss. Float32 rounding in the deep model can give values such
    as 1.0000000119, which scikit-learn 1.7 rejects ("y_prob contains values greater than 1"). Values inside [0, 1]
    are returned unchanged (same values, same dtype), so every score that v4.1-v4.3 computed is unchanged."""
    return np.clip(proba, 0.0, 1.0)


def _composite(y_true, proba):
    """Inner-validation score used since v3.5: balanced accuracy - 0.05 x log-loss."""
    proba = _clip_proba(proba)
    return balanced_accuracy_score(y_true, np.argmax(proba, axis=1)) - 0.05 * log_loss(y_true, proba, labels=[0, 1])


@contextmanager
def ablation_overrides(overrides):
    """Temporarily sets CONFIG['ABLATION'] keys (used by component ablations and controls)."""
    if not overrides:
        yield
        return
    orig = {k: CONFIG["ABLATION"][k] for k in overrides}
    try:
        CONFIG["ABLATION"].update(overrides)
        yield
    finally:
        CONFIG["ABLATION"].update(orig)


# =============================================================================================
# Classical models (FBCSP, TS-LDA)
# =============================================================================================
class ClassicalModel:
    """A fitted FBCSP or TS-LDA source model of one fold: feature extractor, ANOVA top-k selector, scaler and
    adaptive LDA, plus the adaptation settings chosen by the inner validation."""

    def __init__(self, name, extractor, selector, scaler, lda, train_feats, y_train, cfg, val_preds, info, use_ea=True):
        self.name, self.extractor, self.selector, self.scaler, self.lda = name, extractor, selector, scaler, lda
        self.train_feats, self.y_train, self.cfg, self.val_preds, self.info, self.use_ea = (
            train_feats, y_train, cfg, val_preds, info, use_ea)

    @property
    def target_ratio(self):
        return self.cfg["target_ratio"]

    @property
    def blend_alpha(self):
        return self.cfg["blend_alpha"]


def _riem_log_raw(cov_cache):
    """Log-Euclidean multi-band covariances WITHOUT Euclidean alignment (computed once per cache, for the
    'without EA' ablations)."""
    if "riem_log_raw" not in cov_cache:
        mb = build_multiband_riemann_covs(cov_cache["fbcsp_covs_raw"], cov_cache["riem_covs_raw"])
        cov_cache["riem_log_raw"] = batch_spd_logm(FastRegularizedCovariances(shrinkage=0.1, eps=1e-3).transform(mb))
    return cov_cache["riem_log_raw"]


def _new_extractor(name):
    if name == M_FBCSP:
        return FBCSP(sfreq=CONFIG["DATA"]["target_sfreq"], n_components=int(CONFIG["TRAINING"].get("fbcsp_n_components", 4)))
    return FastLogEuclidTangentSpace()


def _fit_extractor(name, cov_cache, idx, y_idx, use_ea=True):
    """Fits FBCSP / the tangent-space reference on the training subjects idx (aligned with their own full-subject
    EA, as in v3.5) and returns (extractor, training features)."""
    ext = _new_extractor(name)
    if name == M_FBCSP:
        covs = cov_cache["fbcsp_covs_train_ea" if use_ea else "fbcsp_covs_raw"][:, idx]
        return ext, ext.fit_transform(covs, y_idx)
    logm = cov_cache["riem_log_train_ea"] if use_ea else _riem_log_raw(cov_cache)
    logm = logm[:, idx] if logm.ndim == 4 else logm[idx]
    return ext, ext.fit_transform_from_logm(logm)


def classical_target_features(name, extractor, cov_cache, tune_gidx, eval_gidx, use_ea=True):
    """Features of one target subject: Euclidean alignment from its calibration trials only, then the source
    extractor. Returns (calibration features, evaluation features, extras)."""
    tune_gidx, eval_gidx = np.asarray(tune_gidx), np.asarray(eval_gidx)
    both = np.concatenate([tune_gidx, eval_gidx])
    n_t = len(tune_gidx)
    ea = EuclideanAlignment().fit_from_covariances(cov_cache["riem_covs_raw"][tune_gidx]) if use_ea else None
    fb = cov_cache["fbcsp_covs_raw"][:, both]
    if ea is not None:
        fb = ea.transform_covariances(fb)
    mb = None
    if name == M_FBCSP:
        F = extractor.transform(fb)
    else:
        rr = cov_cache["riem_covs_raw"][both]
        if ea is not None:
            rr = ea.transform_covariances(rr)
        mb = build_multiband_riemann_covs(fb, rr)
        F = extractor.transform(FastRegularizedCovariances(shrinkage=0.1, eps=1e-3).transform(mb))
    return F[:n_t], F[n_t:], {"ea": ea, "aligned_fbcsp": fb, "aligned_mb": mb}


def _tune_lda_head(name, F_src, y_src, val_feats):
    """v3.5 inner-CV grid (unchanged): (k, shrinkage) by zero-shot score, then (target_ratio, blend_alpha) by
    fine-tuned score, both on the inner-validation subjects. val_feats = [(subject, X_calib, y_calib, X_eval, y_eval)]
    with features computed exactly as for a test subject."""
    is_fb = name == M_FBCSP
    k_grid = CONFIG["TUNING_GRID"]["fbcsp_k_grid"] if is_fb else CONFIG["TUNING_GRID"]["riemann_k_grid"]
    shrink_grid = CONFIG["TUNING_GRID"]["lda_shrinkage_grid"]
    ratios = CONFIG["TUNING_GRID"]["target_weight_ratios"]
    alphas = CONFIG["TUNING_GRID"]["ft_blend_alphas"]
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    best = {"k": min(CONFIG["TRAINING"]["fbcsp_k"] if is_fb else CONFIG["TRAINING"]["riemann_k"], F_src.shape[1]),
            "shrinkage": CONFIG["TRAINING"]["lda_shrinkage"],
            "target_ratio": CONFIG["TRAINING"]["target_weight_ratio"],
            "blend_alpha": CONFIG["TRAINING"]["ft_blend_alpha"], "inner_zs_score": np.nan, "inner_ft_score": np.nan}
    if not val_feats:
        return best, {}
    scores, pvalues = f_classif(F_src, y_src)
    best_zs = -1e9
    for k_cand in k_grid:
        k_eff = min(k_cand, F_src.shape[1])
        sel = _selector_from_scores(k_eff, scores, pvalues, F_src, y_src)
        sc = StandardScaler().fit(sel.transform(F_src))
        src_sel = sc.transform(sel.transform(F_src))
        for sh in shrink_grid:
            clf = AdaptiveLDAClassifier(shrinkage=sh).fit(src_sel, y_src)
            comp = float(np.mean([_composite(y_e, clf.predict_proba(sc.transform(sel.transform(X_e))))
                                  for (_, _, _, X_e, y_e) in val_feats]))
            if comp > best_zs:
                best_zs = comp
                best["k"], best["shrinkage"] = k_eff, sh
    best["inner_zs_score"] = best_zs
    sel = _selector_from_scores(best["k"], scores, pvalues, F_src, y_src)
    sc = StandardScaler().fit(sel.transform(F_src))
    src_sel = sc.transform(sel.transform(F_src))
    base = AdaptiveLDAClassifier(shrinkage=best["shrinkage"]).fit(src_sel, y_src)
    grid = {(r, a): [] for r in ratios for a in alphas}
    cached = {}
    for (s, X_t, y_t, X_e, y_e) in val_feats:
        Xt_s, Xe_s = sc.transform(sel.transform(X_t)), sc.transform(sel.transform(X_e))
        zs_p = base.predict_proba(Xe_s)
        Xt_r, Xe_r, _ = apply_target_feature_recentering(Xt_s, Xe_s, y_tune=y_t, base_clf=base, force_mode="full")
        prior = base.predict_proba(Xe_r) if use_rec_prior else zs_p
        for r in ratios:
            raw_ft = fit_personalized_lda(base, src_sel, y_src, Xt_r, y_t, r).predict_proba(Xe_r)
            for a in alphas:
                p = (1.0 - a) * prior + a * raw_ft
                grid[(r, a)].append(_composite(y_e, p))
                cached[(s, r, a)] = (zs_p, p, y_e)
    best_ft = -1e9
    for (r, a), vals in grid.items():
        if vals and float(np.mean(vals)) > best_ft:
            best_ft = float(np.mean(vals))
            best["target_ratio"], best["blend_alpha"] = r, a
    best["inner_ft_score"] = best_ft
    val_preds = {s: cached[(s, best["target_ratio"], best["blend_alpha"])] for (s, _, _, _, _) in val_feats}
    return best, val_preds


def fit_classical_model(name, cov_cache, y, groups, train_idx, fold_seed, tune=True, use_ea=True, fixed_cfg=None):
    """FBCSP or TS-LDA source model on the training subjects train_idx (None = all trials).
    tune=True: nested inner validation (extractor refitted on the inner-training subjects; inner-validation subjects
    treated exactly like test subjects). fixed_cfg: use these hyper-parameters instead (ablations)."""
    y = np.asarray(y)
    groups = np.asarray(groups)
    train_idx = np.arange(len(y)) if train_idx is None else np.asarray(train_idx)
    y_tr, g_tr = y[train_idx], groups[train_idx]
    cfg, val_preds, info = None, {}, {"n_inner_val": 0}
    if fixed_cfg is not None:
        cfg = dict(fixed_cfg)
    elif tune and CONFIG["ABLATION"].get("use_nested_hyperparam_tuning", True):
        val_subs = inner_validation_subjects(g_tr, fold_seed)
        splits = _val_splits(y, groups, train_idx, val_subs)
        inner_idx = train_idx[~np.isin(g_tr, val_subs)]
        if splits and len(np.unique(y[inner_idx])) == 2:
            ext_in, F_in = _fit_extractor(name, cov_cache, inner_idx, y[inner_idx], use_ea=use_ea)
            val_feats = []
            for (s, t_g, y_t, e_g, y_e) in splits:
                Xt, Xe, _ = classical_target_features(name, ext_in, cov_cache, t_g, e_g, use_ea=use_ea)
                val_feats.append((s, Xt, y_t, Xe, y_e))
            cfg, val_preds = _tune_lda_head(name, F_in, y[inner_idx], val_feats)
            info = {"n_inner_val": len(splits), "n_inner_train_subjects": int(len(np.unique(groups[inner_idx])))}
    ext, F = _fit_extractor(name, cov_cache, train_idx, y_tr, use_ea=use_ea)
    if cfg is None:
        cfg, _ = _tune_lda_head(name, F, y_tr, [])
    k = min(int(cfg["k"]), F.shape[1])
    cfg["k"] = k
    scores, pvalues = f_classif(F, y_tr)
    sel = _selector_from_scores(k, scores, pvalues, F, y_tr)
    sc = StandardScaler().fit(sel.transform(F))
    F_tr = sc.transform(sel.transform(F))
    lda = AdaptiveLDAClassifier(shrinkage=cfg["shrinkage"]).fit(F_tr, y_tr)
    lda.recenter_mode_ = "full"
    return ClassicalModel(name, ext, sel, sc, lda, F_tr, y_tr, cfg, val_preds, info, use_ea=use_ea)


def classical_subject_probas(cm, cov_cache, tune_gidx, eval_gidx, y_tune, ratio_override=None):
    """Zero-shot and personalised probabilities of one target subject (v3.5 personalisation, unchanged):
    feature recentering with the class-balanced calibration mean, analytical LDA adaptation, blend with the
    recentred zero-shot prior."""
    Xt_raw, Xe_raw, extra = classical_target_features(cm.name, cm.extractor, cov_cache, tune_gidx, eval_gidx, use_ea=cm.use_ea)
    Xt = cm.scaler.transform(cm.selector.transform(Xt_raw))
    Xe = cm.scaler.transform(cm.selector.transform(Xe_raw))
    base = cm.lda
    p_zs = base.predict_proba(Xe)
    p_zs_cal = base.predict_proba(Xt)
    Xt_r, Xe_r, shift = apply_target_feature_recentering(Xt, Xe, y_tune=y_tune, base_clf=base, force_mode="full")
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    prior = base.predict_proba(Xe_r) if use_rec_prior else p_zs
    ratio = cm.target_ratio if ratio_override is None else ratio_override
    clf_ft = fit_personalized_lda(base, cm.train_feats, cm.y_train, Xt_r, y_tune, ratio)
    a = cm.blend_alpha
    p_ft = (1.0 - a) * prior + a * clf_ft.predict_proba(Xe_r)
    return {"p_zs": p_zs, "p_ft": p_ft, "p_zs_calib": p_zs_cal, "p_prior": prior, "Xt": Xt, "Xe": Xe, "Xt_rec": Xt_r,
            "Xe_rec": Xe_r, "shift": shift, "clf_ft": clf_ft, "n_t": len(tune_gidx), **extra}


# =============================================================================================
# EEGNet-DANN (deep) models
# =============================================================================================
class DeepModel:
    """An outer EEGNet(-DANN) of one fold plus the adaptation settings (target_ratio, blend_alpha) chosen with an
    inner model trained on the inner-training subjects only."""

    def __init__(self, model, base_state, target_ratio, blend_alpha, val_preds, info, curves, dual_stream):
        self.model, self.base_state = model, base_state
        self.target_ratio, self.blend_alpha = target_ratio, blend_alpha
        self.val_preds, self.info, self.curves, self.dual_stream = val_preds, info, curves, dual_stream


def _deep_train_inputs(X_car, cov_cache, idx, groups, dual_stream):
    """Training inputs: each training subject aligned with its own full-subject EA (dual-stream: broadband
    covariance; single-stream: 8-30 Hz covariance), as in v3.5."""
    key = "full_subject_ea_ts" if dual_stream else "full_subject_ea_cov"
    idx = np.asarray(idx)
    g = np.asarray(groups)[idx]
    out = np.empty((len(idx),) + tuple(X_car.shape[1:]), dtype=X_car.dtype)
    for s in np.unique(g):
        m = g == s
        out[m] = cov_cache[key][s] @ X_car[idx[m]]
    return out


def target_ea(cov_cache, tune_gidx, dual_stream):
    """Euclidean alignment of a target subject from its calibration trials only (None if EA is switched off)."""
    if not CONFIG["ABLATION"].get("use_ea", True):
        return None
    covs = cov_cache["broadband_covs" if dual_stream else "riem_covs_raw"][np.asarray(tune_gidx)]
    return EuclideanAlignment().fit_from_covariances(covs)


def _tune_deep_head(inner, X_car, cov_cache, splits, dual_stream):
    """(target_ratio, blend_alpha) of the deep model chosen on inner-validation subjects with the outer protocol:
    calibration-trial EA, head fine-tuning + deep-LDA adaptation, blend with the recentred zero-shot prior."""
    ratios = CONFIG["TUNING_GRID"].get("dann_target_ratios", [0.18, 0.25, 0.32])
    alphas = CONFIG["TUNING_GRID"].get("dann_blend_alphas", [0.35, 0.45, 0.55])
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    state = inner.get_state()
    grid = {(r, a): [] for r in ratios for a in alphas}
    cached = {}
    for (s, t_g, y_t, e_g, y_e) in splits:
        ea = target_ea(cov_cache, t_g, dual_stream)
        Xt = ea.transform(X_car[t_g]) if ea is not None else X_car[t_g]
        Xe = ea.transform(X_car[e_g]) if ea is not None else X_car[e_g]
        inner.set_state(state)
        inner.recenter_mode_ = "full"
        raw_e = inner._extract_scaled_features(inner._transform_scaler(Xe))
        zs = inner.predict_proba_from_raw_features(raw_e, use_recentered_prior=False)
        for r in ratios:
            inner.set_state(state)
            inner.fine_tune(Xt, y_t, target_ratio=r, force_recenter_mode="full")
            prior = inner.predict_proba_from_raw_features(raw_e, use_recentered_prior=True) if use_rec_prior else zs
            raw_ft = inner.predict_proba_from_raw_features(raw_e, use_recentered_prior=False)
            for a in alphas:
                p = (1.0 - a) * prior + a * raw_ft
                grid[(r, a)].append(_composite(y_e, p))
                cached[(s, r, a)] = (zs, p, y_e)
    inner.set_state(state)
    best_r, best_a, best = CONFIG["TRAINING"]["target_weight_ratio"], CONFIG["TRAINING"]["ft_blend_alpha"], -1e9
    for (r, a), vals in grid.items():
        if vals and float(np.mean(vals)) > best:
            best, best_r, best_a = float(np.mean(vals)), r, a
    val_preds = {s: cached[(s, best_r, best_a)] for (s, _, _, _, _) in splits if (s, best_r, best_a) in cached}
    return best_r, best_a, val_preds, best


def fit_deep_model(X_car, cov_cache, y, groups, train_idx, fold_seed, use_dann=True, tune=True, fixed_hp=None,
                   dual_stream=None, overrides=None):
    """Outer EEGNet(-DANN) trained on the training subjects (torch seeded with fold_seed). With tune=True an inner
    model (seed fold_seed + inner_seed_offset) is trained on the inner-training subjects and the adaptation settings
    are chosen on the inner-validation subjects. fixed_hp = (target_ratio, blend_alpha) skips the inner model
    (ablations and controls reuse the settings of the model they are compared with). overrides = temporary
    CONFIG['ABLATION'] settings (architecture / loss switches)."""
    import models as _models   # looked up at call time (tests replace TorchClassifierWrapper)
    dual = CONFIG["ABLATION"].get("use_dual_stream_spectral_ea", True) if dual_stream is None else bool(dual_stream)
    y = np.asarray(y)
    groups = np.asarray(groups)
    train_idx = np.arange(len(y)) if train_idx is None else np.asarray(train_idx)
    y_tr, g_tr = y[train_idx], groups[train_idx]
    X_tr = _deep_train_inputs(X_car, cov_cache, train_idx, groups, dual)
    r, a = (CONFIG["TRAINING"]["target_weight_ratio"], CONFIG["TRAINING"]["ft_blend_alpha"]) if fixed_hp is None else fixed_hp
    val_preds, info, curves = {}, {"n_inner_val": 0}, {}
    with ablation_overrides(overrides):
        set_global_seed(fold_seed, include_torch=True)
        model = _models.TorchClassifierWrapper(use_dann=use_dann)
        model.fit(X_tr, y_tr, groups=g_tr)
        base_state = model.get_state()
        curves["outer"] = list(getattr(model, "train_loss_curve_", []))
        if fixed_hp is None and tune and CONFIG["ABLATION"].get("use_nested_hyperparam_tuning", True):
            val_subs = inner_validation_subjects(g_tr, fold_seed)
            splits = _val_splits(y, groups, train_idx, val_subs)
            inner_mask = ~np.isin(g_tr, val_subs)
            if splits and len(np.unique(y_tr[inner_mask])) == 2:
                set_global_seed(fold_seed + int(CONFIG["TUNING_GRID"].get("inner_seed_offset", 7919)), include_torch=True)
                inner = _models.TorchClassifierWrapper(use_dann=use_dann)
                inner.fit(X_tr[inner_mask], y_tr[inner_mask], groups=g_tr[inner_mask])
                curves["inner"] = list(getattr(inner, "train_loss_curve_", []))
                r, a, val_preds, score = _tune_deep_head(inner, X_car, cov_cache, splits, dual)
                info = {"n_inner_val": len(splits), "inner_ft_score": score,
                        "n_inner_train_subjects": int(len(np.unique(g_tr[inner_mask])))}
                del inner
    model.set_state(base_state)
    model.recenter_mode_ = "full"
    return DeepModel(model, base_state, r, a, val_preds, info, curves, dual)


def deep_subject_probas(dm, cov_cache, X_car, tune_gidx, eval_gidx, y_tune, use_lda_head=None):
    """Zero-shot and personalised probabilities of one target subject (v3.5 personalisation, unchanged)."""
    tune_gidx, eval_gidx = np.asarray(tune_gidx), np.asarray(eval_gidx)
    ea = target_ea(cov_cache, tune_gidx, dm.dual_stream)
    Xt = ea.transform(X_car[tune_gidx]) if ea is not None else X_car[tune_gidx]
    Xe = ea.transform(X_car[eval_gidx]) if ea is not None else X_car[eval_gidx]
    over = None if use_lda_head is None else {"use_dann_lda_head_fusion": bool(use_lda_head)}
    model = dm.model
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    with ablation_overrides(over):
        model.set_state(dm.base_state)
        model.recenter_mode_ = "full"
        raw_e = model._extract_scaled_features(model._transform_scaler(Xe))
        raw_t = model._extract_scaled_features(model._transform_scaler(Xt))
        p_zs = model.predict_proba_from_raw_features(raw_e, use_recentered_prior=False)
        p_zs_cal = model.predict_proba_from_raw_features(raw_t, use_recentered_prior=False)
        model.fine_tune(Xt, y_tune, target_ratio=dm.target_ratio, force_recenter_mode="full")
        prior = model.predict_proba_from_raw_features(raw_e, use_recentered_prior=True) if use_rec_prior else p_zs
        raw_ft = model.predict_proba_from_raw_features(raw_e, use_recentered_prior=False)
        p_ft = (1.0 - dm.blend_alpha) * prior + dm.blend_alpha * raw_ft
        out = {"p_zs": p_zs, "p_ft": p_ft, "p_zs_calib": p_zs_cal, "ea": ea, "Xt": Xt, "Xe": Xe, "raw_t": raw_t, "raw_e": raw_e,
               "eval_feats": model.feat_scaler_.transform(raw_e),
               "adapted": copy.copy(getattr(model, "adapted_feat_lda_", None)),
               "shift": None if getattr(model, "target_feat_shift_", None) is None else model.target_feat_shift_.copy(),
               "reliability": getattr(model, "loo_reliability_", 0.60),
               "head_cos": float(getattr(model, "head_cos_sim_", np.nan))}
        model.set_state(dm.base_state)
    return out


def optimize_ensemble_weights_inner_cv(val_preds_by_model):
    ew = CONFIG.get("ENSEMBLE_WEIGHTS", {})
    default_dual = (float(ew.get("dual_fbcsp", 0.44)), float(ew.get("dual_dann", 0.56)))
    default_tri = (
        float(ew.get("tri_fbcsp", 0.28)),
        float(ew.get("tri_dann", 0.50)),
        float(ew.get("tri_riemann", 0.22))
    )
    if not CONFIG["ABLATION"].get("use_inner_cv_ensemble_weights", True):
        return default_dual, default_tri

    if "FBCSP" not in val_preds_by_model or "EEGNet-DANN" not in val_preds_by_model:
        return default_dual, default_tri

    common_subs = sorted(
        list(set(val_preds_by_model["FBCSP"].keys()) & set(val_preds_by_model["EEGNet-DANN"].keys()))
    )
    if len(common_subs) < 3:
        return default_dual, default_tri

    def _model_val_score(m_name, subs):
        vals = []
        for s in subs:
            _, ft_p, y_e = val_preds_by_model[m_name][s]
            vals.append(balanced_accuracy_score(y_e, np.argmax(ft_p, axis=1)) - 0.05 * log_loss(y_e, _clip_proba(ft_p), labels=[0, 1]))
        return float(np.mean(vals))

    sc_f = _model_val_score("FBCSP", common_subs)
    sc_d = _model_val_score("EEGNet-DANN", common_subs)

    dann_gap_dual = sc_f - sc_d
    if dann_gap_dual > 0.030:
        prior_w_f = float(np.clip(default_dual[0] + 2.0 * dann_gap_dual, 0.44, 0.78))
    else:
        prior_w_f = default_dual[0]

    best_dual = default_dual
    best_dual_sc = -1e9
    for w_f in [0.35, 0.40, 0.44, 0.48, 0.55, 0.65, 0.75, 0.82]:
        w_d = round(1.0 - w_f, 2)
        sc = []
        for s in common_subs:
            _, ft_f, y_e = val_preds_by_model["FBCSP"][s]
            _, ft_d, _ = val_preds_by_model["EEGNet-DANN"][s]
            p = w_f * ft_f + w_d * ft_d
            sc.append(balanced_accuracy_score(y_e, np.argmax(p, axis=1)) - 0.05 * log_loss(y_e, _clip_proba(p), labels=[0, 1]))
        prior_pen = 0.04 * abs(w_f - prior_w_f)
        if float(np.mean(sc)) - prior_pen > best_dual_sc:
            best_dual_sc = float(np.mean(sc)) - prior_pen
            best_dual = (w_f, w_d)

    best_tri = default_tri
    if M_TS in val_preds_by_model:
        common_tri = sorted(list(set(common_subs) & set(val_preds_by_model[M_TS].keys())))
        if len(common_tri) >= 3:
            sc_r = _model_val_score(M_TS, common_tri)
            classical_best = max(sc_f, sc_r)
            dann_gap_tri = classical_best - sc_d
            if dann_gap_tri > 0.030:
                prior_tri_d = float(np.clip(default_tri[1] - 2.2 * dann_gap_tri, 0.12, 0.50))
                rem = 1.0 - prior_tri_d
                prior_tri_f = round(rem * (0.52 if sc_f >= sc_r else 0.44), 2)
            else:
                prior_tri_d = default_tri[1]
                prior_tri_f = default_tri[0]

            best_tri_sc = -1e9
            for w_d in [0.12, 0.20, 0.28, 0.36, 0.44, 0.48, 0.52]:
                for w_f in [0.22, 0.28, 0.34, 0.40, 0.46]:
                    w_r = round(1.0 - w_d - w_f, 2)
                    if w_r < 0.16 or w_r > 0.52:
                        continue
                    sc = []
                    for s in common_tri:
                        _, ft_f, y_e = val_preds_by_model["FBCSP"][s]
                        _, ft_d, _ = val_preds_by_model["EEGNet-DANN"][s]
                        _, ft_r, _ = val_preds_by_model[M_TS][s]
                        p = w_f * ft_f + w_d * ft_d + w_r * ft_r
                        sc.append(balanced_accuracy_score(y_e, np.argmax(p, axis=1)) - 0.05 * log_loss(y_e, _clip_proba(p), labels=[0, 1]))
                    prior_pen = 0.04 * (abs(w_d - prior_tri_d) + abs(w_f - prior_tri_f))
                    if float(np.mean(sc)) - prior_pen > best_tri_sc:
                        best_tri_sc = float(np.mean(sc)) - prior_pen
                        best_tri = (w_f, w_d, w_r)

    return best_dual, best_tri


def compute_subject_modulated_weights(base_weights, reliabilities, max_shift=0.05):
    w_arr = np.asarray(base_weights, dtype=np.float64)
    if CONFIG["ABLATION"].get("use_fair_fixed_fold_ensemble_weights", True):
        return w_arr
    if not CONFIG["ABLATION"].get("use_reliability_modulated_ensemble", False):
        return w_arr
    rel_arr = np.asarray(reliabilities, dtype=np.float64)
    rel_centered = rel_arr - np.mean(rel_arr)
    delta = np.clip(0.22 * rel_centered, -max_shift, max_shift)
    w_mod = np.clip(w_arr + delta, 0.12, 0.78)
    return w_mod / np.sum(w_mod)


def _extract_canonical_adapter_signature(base_lda, adapted_lda, shift_vec):
    w_src = np.asarray(base_lda.coef_, dtype=np.float64)
    b_src = float(base_lda.intercept_)
    order = np.argsort(np.abs(w_src))
    signs = np.where(w_src[order] >= 0.0, 1.0, -1.0)

    w_ft = np.asarray(adapted_lda.coef_, dtype=np.float64)
    b_ft = float(adapted_lda.intercept_)

    delta_w_canon = (w_ft[order] - w_src[order]) * signs
    delta_b = b_ft - b_src

    if shift_vec is not None:
        s_flat = np.asarray(shift_vec, dtype=np.float64).reshape(-1)
        shift_canon = s_flat[order] * signs
    else:
        shift_canon = np.zeros_like(delta_w_canon)

    return {
        "delta_w_canon": delta_w_canon,
        "delta_b": delta_b,
        "shift_canon": shift_canon
    }


def _evaluate_cross_fold_donor_proba(eval_f, base_lda_target, donor_canon_sig, blend_alpha, use_rec_prior, zs_p):
    w_src_t = np.asarray(base_lda_target.coef_, dtype=np.float64)
    b_src_t = float(base_lda_target.intercept_)
    order_t = np.argsort(np.abs(w_src_t))
    signs_t = np.where(w_src_t[order_t] >= 0.0, 1.0, -1.0)

    d_dw = donor_canon_sig["delta_w_canon"]
    d_sh = donor_canon_sig["shift_canon"]
    d_db = donor_canon_sig["delta_b"]

    k_t = len(w_src_t)
    k_d = len(d_dw)
    k_min = min(k_t, k_d)

    mapped_shift = np.zeros(k_t, dtype=np.float64)
    mapped_dw = np.zeros(k_t, dtype=np.float64)

    target_top_idx = order_t[k_t - k_min:]
    target_top_signs = signs_t[k_t - k_min:]
    donor_top_dw = d_dw[k_d - k_min:]
    donor_top_sh = d_sh[k_d - k_min:]

    mapped_shift[target_top_idx] = donor_top_sh * target_top_signs
    mapped_dw[target_top_idx] = donor_top_dw * target_top_signs

    eval_f_donor = eval_f - mapped_shift[None, :]
    d_prior = base_lda_target.predict_proba(eval_f_donor) if use_rec_prior else zs_p

    w_donor_t = w_src_t + mapped_dw
    b_donor_t = b_src_t + d_db
    logits = np.clip(eval_f_donor @ w_donor_t + b_donor_t, -30.0, 30.0)
    p1 = expit(logits)
    d_raw = np.column_stack([1.0 - p1, p1])

    return (1.0 - blend_alpha) * d_prior + blend_alpha * d_raw


class RhoGatedLDA:
    """Exploratory TS-LDA adaptation rule proposed in the v3.6 review request ('proposal P4', drop-in patch
    version): rho = k / N_calib; if rho > rho_threshold the weights are frozen and only the offset is
    re-estimated (1 DoF); otherwise a target LDA is blended in with a LOO-accuracy gate. With k >= 80
    selected TS features and N_calib = 20, rho >= 4, so the rule always falls back to offset-only.
    Kept to show that behaviour on fresh data; it is never part of the primary analysis."""

    def __init__(self, w_source, b_source, shrinkage=0.1, kappa=12.0, rho_threshold=2.0, delta_loo_floor=-0.05):
        self.w_source_ = np.asarray(w_source, dtype=np.float64).copy()
        self.b_source_ = float(b_source)
        self.shrinkage = float(shrinkage)
        self.kappa = float(kappa)
        self.rho_threshold = float(rho_threshold)
        self.delta_loo_floor = float(delta_loo_floor)
        self.w_ = self.w_source_.copy()
        self.b_ = self.b_source_
        self.gamma_ = np.nan
        self.rho_ = np.nan
        self.adaptation_mode_ = "source"

    @staticmethod
    def _solve_lda(X, y, shrinkage):
        from scipy.linalg import cho_factor, cho_solve
        X0, X1 = X[y == 0], X[y == 1]
        mu0, mu1 = X0.mean(axis=0), X1.mean(axis=0)
        S0 = np.cov(X0, rowvar=False, bias=False)
        S1 = np.cov(X1, rowvar=False, bias=False)
        n0, n1 = len(X0), len(X1)
        Sigma = ((n0 - 1) * S0 + (n1 - 1) * S1) / (n0 + n1 - 2)
        p = Sigma.shape[0]
        Sigma_reg = (1.0 - shrinkage) * Sigma + shrinkage * (np.trace(Sigma) / p) * np.eye(p)
        Sigma_reg = 0.5 * (Sigma_reg + Sigma_reg.T)
        c, lower = cho_factor(Sigma_reg, lower=True, check_finite=False)
        w = cho_solve((c, lower), mu1 - mu0, check_finite=False)
        return w, -0.5 * float(np.dot(w, mu0 + mu1))

    def _loo_bacc(self, X, y):
        n = len(y)
        preds = np.empty(n, dtype=int)
        for i in range(n):
            m = np.ones(n, dtype=bool)
            m[i] = False
            w_i, b_i = self._solve_lda(X[m], y[m], self.shrinkage)
            preds[i] = int(np.dot(X[i], w_i) + b_i >= 0.0)
        a0 = np.mean(preds[y == 0] == 0) if np.any(y == 0) else 0.5
        a1 = np.mean(preds[y == 1] == 1) if np.any(y == 1) else 0.5
        return float(0.5 * (a0 + a1))

    def adapt(self, X_cal, y_cal, zero_shot_acc):
        X_cal = np.asarray(X_cal, dtype=np.float64)
        y_cal = np.asarray(y_cal)
        n_cal, p = X_cal.shape
        self.rho_ = p / max(1, n_cal)
        if self.rho_ > self.rho_threshold:
            gamma = 0.0
        else:
            delta = self._loo_bacc(X_cal, y_cal) - float(zero_shot_acc)
            if delta < self.delta_loo_floor:
                gamma = 0.0
            else:
                gamma = float(1.0 / (1.0 + np.exp(-self.kappa * delta)))
                if self.rho_ > 1.0:
                    gamma *= (self.rho_threshold - self.rho_)
        gamma = float(np.clip(gamma, 0.0, 1.0))
        mu_all = X_cal.mean(axis=0)
        if gamma < 1e-4:
            self.w_ = self.w_source_.copy()
            self.b_ = -float(np.dot(self.w_, mu_all))
            self.adaptation_mode_ = "offset_only"
        else:
            w_a, b_a = self._solve_lda(X_cal, y_cal, self.shrinkage)
            self.w_ = (1.0 - gamma) * self.w_source_ + gamma * w_a
            self.b_ = (1.0 - gamma) * (-float(np.dot(self.w_source_, mu_all))) + gamma * b_a
            self.adaptation_mode_ = "blended"
        self.gamma_ = gamma
        return self

    def predict_proba(self, X):
        p1 = expit(np.clip(np.asarray(X, dtype=np.float64) @ self.w_ + self.b_, -30.0, 30.0))
        return np.column_stack([1.0 - p1, p1])


def full_adaptation_proba(base_clf, cached_train_feat, y_train, X_tune_feat, y_tune, X_eval_feat,
                          target_ratio, blend_alpha, use_rec_prior):
    """The standard (primary) LDA personalisation, as one function (same call sequence as the main loop)."""
    X_tune_rec, X_eval_rec, _ = apply_target_feature_recentering(
        X_tune_feat, X_eval_feat, y_tune=y_tune, base_clf=base_clf, force_mode="full"
    )
    zs_prior = base_clf.predict_proba(X_eval_rec) if use_rec_prior else base_clf.predict_proba(X_eval_feat)
    clf_ft = fit_personalized_lda(base_clf, cached_train_feat, y_train, X_tune_rec, y_tune, target_ratio)
    return (1.0 - blend_alpha) * zs_prior + blend_alpha * clf_ft.predict_proba(X_eval_rec)


def calibration_loo_arm_choice(base_clf, cached_train_feat, y_train, X_tune_feat, y_tune, target_ratio, blend_alpha,
                               use_rec_prior, tie_rule="prefer_full"):
    """Exploratory: per subject, choose between full adaptation and intercept-only using leave-one-out over the
    calibration trials only (both arms refitted on n-1 trials). Criterion: LOO Brier score."""
    n = len(y_tune)
    p_full = np.empty(n)
    p_int = np.empty(n)
    for i in range(n):
        m = np.ones(n, dtype=bool)
        m[i] = False
        p_full[i] = full_adaptation_proba(base_clf, cached_train_feat, y_train, X_tune_feat[m], y_tune[m],
                                          X_tune_feat[i:i + 1], target_ratio, blend_alpha, use_rec_prior)[0, 1]
        p_int[i] = base_clf.adapt_intercept_only(X_tune_feat[m], y_tune[m]).predict_proba(X_tune_feat[i:i + 1])[0, 1]
    bs_full = brier_score_binary(p_full, y_tune)
    bs_int = brier_score_binary(p_int, y_tune)
    if bs_int < bs_full or (tie_rule != "prefer_full" and bs_int == bs_full):
        return "intercept_only", bs_full, bs_int
    return "full", bs_full, bs_int


def swapped_same_fold_proba(eval_f, base_lda_ref, donors, blend_alpha, use_rec_prior, zs_p):
    """Average over same-fold donors of the donor-adapted, prior-blended probabilities (the 'swapped'
    control). One matrix product for all donor heads; equal to the v3.5 loop up to summation order."""
    if not donors:
        return zs_p
    X = np.asarray(eval_f, dtype=np.float64)
    W = np.stack([np.asarray(c.coef_, dtype=np.float64) for c, _ in donors])
    b = np.array([float(c.intercept_) for c, _ in donors])
    S = np.stack([np.zeros(X.shape[1]) if sh is None else np.asarray(sh, dtype=np.float64).reshape(-1) for _, sh in donors])
    raw_logits = X @ W.T - np.einsum("dj,dj->d", S, W)[None, :] + b[None, :]
    p_raw1 = expit(np.clip(raw_logits, -30.0, 30.0))
    if use_rec_prior:
        w0 = np.asarray(base_lda_ref.coef_, dtype=np.float64)
        b0 = float(base_lda_ref.intercept_)
        p_prior1 = expit(np.clip((X @ w0)[:, None] - (S @ w0)[None, :] + b0, -30.0, 30.0))
    else:
        p_prior1 = np.repeat(np.asarray(zs_p)[:, 1:2], len(donors), axis=1)
    p1 = np.mean((1.0 - blend_alpha) * p_prior1 + blend_alpha * p_raw1, axis=1)
    return np.column_stack([1.0 - p1, p1])


def fold_partition(groups, n_splits, partition_seed=None):
    """Subject-wise folds. partition_seed=None: sklearn GroupKFold (the Stage B partition since v3.5);
    an integer: subjects shuffled with RandomState(partition_seed) and dealt round-robin into the folds
    (Stage C-1 repeated cross-validation). Test indices are sorted, i.e. in recording order within a subject."""
    groups = np.asarray(groups)
    if partition_seed is None:
        return [(np.asarray(tr), np.asarray(te)) for tr, te in GroupKFold(n_splits=n_splits).split(np.zeros(len(groups)), groups=groups)]
    subs = np.unique(groups)
    perm = np.random.RandomState(int(partition_seed)).permutation(subs)
    fold_of = {s: i % n_splits for i, s in enumerate(perm)}
    f = np.array([fold_of[g] for g in groups])
    return [(np.where(f != k)[0], np.where(f == k)[0]) for k in range(n_splits)]


def _auc(y, p):
    try:
        return float(roc_auc_score(y, np.asarray(p)[:, 1]))
    except ValueError:
        return np.nan


def _score_row(dataset_name, model, sub, fold, s_info, y_eval, zs_p, ft_p, sw_p, sw_same_p, zs_cal_p=None):
    zs_pred, ft_pred = np.argmax(zs_p, axis=1), np.argmax(ft_p, axis=1)
    sw_pred, sw_same_pred = np.argmax(sw_p, axis=1), np.argmax(sw_same_p, axis=1)
    disc = zs_pred != ft_pred
    y_tune = s_info["y_tune"]
    return {
        "Dataset": dataset_name,
        "Model": model,
        "Subject": sub,
        "Fold": fold + 1,
        "Calib_Trials": s_info["n_calib"],
        "Eval_Trials": s_info["n_eval"],
        "Zero_Shot_BAcc": balanced_accuracy_score(y_eval, zs_pred),
        "Fine_Tuned_BAcc": balanced_accuracy_score(y_eval, ft_pred),
        "Swapped_BAcc": balanced_accuracy_score(y_eval, sw_pred),
        "Swapped_SameFold_BAcc": balanced_accuracy_score(y_eval, sw_same_pred),
        "Zero_Shot_Kappa": cohen_kappa_score(y_eval, zs_pred),
        "Fine_Tuned_Kappa": cohen_kappa_score(y_eval, ft_pred),
        "Fine_Tuned_F1": f1_score(y_eval, ft_pred, average="macro", zero_division=0),
        "Zero_Shot_AUC": _auc(y_eval, zs_p),
        "Fine_Tuned_AUC": _auc(y_eval, ft_p),
        "Zero_Shot_Brier": brier_score_binary(np.asarray(zs_p)[:, 1], y_eval),
        "Fine_Tuned_Brier": brier_score_binary(np.asarray(ft_p)[:, 1], y_eval),
        "ZS_Calib_BAcc": (balanced_accuracy_score(y_tune, np.argmax(zs_cal_p, axis=1))
                          if zs_cal_p is not None and len(np.unique(y_tune)) == 2 else np.nan),
        "Eval_Class0": int(np.sum(y_eval == 0)),
        "Eval_Class1": int(np.sum(y_eval == 1)),
        "Discordant_Class0": int(np.sum(disc & (y_eval == 0))),
        "Discordant_Class1": int(np.sum(disc & (y_eval == 1))),
        "Mu_Lat_dB_Calib": s_info["mu_lat"],
        "Beta_Lat_dB_Calib": s_info["beta_lat"],
    }


def summarize_dataset_scores(df, dataset_name, ch_names, timing=None, verbose=True, save_subject_csv=False):
    """Per-dataset, per-model summary (rows of the Stage B master table) from the subject-level scores."""
    lines = []

    def out(line=""):
        lines.append(line)
        if verbose:
            print(line)

    if len(df) == 0:
        out(f" [{dataset_name}] evaluation produced no subject scores.")
        return []
    unique_n = int(df["Subject"].nunique())
    model_names_list = list(df["Model"].unique())
    raw_p_delta, raw_p_u = [], []
    for name in model_names_list:
        m_df = df[df["Model"] == name]
        for col_a, col_b, acc in (("Zero_Shot_BAcc", "Fine_Tuned_BAcc", raw_p_delta), ("Swapped_BAcc", "Fine_Tuned_BAcc", raw_p_u)):
            try:
                _, p_val = wilcoxon(m_df[col_a].to_numpy(), m_df[col_b].to_numpy())
                p_val = 1.0 if np.isnan(p_val) else float(p_val)
            except ValueError:  # all differences zero
                p_val = 1.0
            acc.append(p_val)
    holm_p_delta = holm_bonferroni_adjust(raw_p_delta)
    holm_p_u = holm_bonferroni_adjust(raw_p_u)
    n_boot = CONFIG["TRAINING"].get("bootstrap_resamples", 10000)
    target_cal = int(CONFIG["TRAINING"].get("calibration_trials", 20))

    t_txt = ""
    if timing:
        t_txt = f" | evaluation {timing.get('cv_wall_sec', 0.0) / 60.0:.1f} min"
    out(f" [{dataset_name}] {unique_n} subjects, {len(ch_names) if ch_names else 0} channels{t_txt}")
    summary_rows = []
    for idx_m, name in enumerate(model_names_list):
        model_df = df[df["Model"] == name]
        zs_mean = model_df["Zero_Shot_BAcc"].mean() * 100.0
        ft_mean = model_df["Fine_Tuned_BAcc"].mean() * 100.0
        sw_mean = model_df["Swapped_BAcc"].mean() * 100.0
        delta_pp = (model_df["Fine_Tuned_BAcc"] - model_df["Zero_Shot_BAcc"]) * 100.0
        u_pp = (model_df["Fine_Tuned_BAcc"] - model_df["Swapped_BAcc"]) * 100.0
        d_auc = (model_df["Fine_Tuned_AUC"] - model_df["Zero_Shot_AUC"]) * 100.0
        d_brier = (model_df["Fine_Tuned_Brier"] - model_df["Zero_Shot_Brier"]) * 100.0
        d_m, d_lo, d_hi = compute_bootstrap_ci(delta_pp, n_resamples=n_boot, seed=CONFIG["SEED"])
        u_m, u_lo, u_hi = compute_bootstrap_ci(u_pp, n_resamples=n_boot, seed=CONFIG["SEED"])
        d_sd = float(np.std(delta_pp, ddof=1)) if len(delta_pp) > 1 else 0.0
        u_sd = float(np.std(u_pp, ddof=1)) if len(u_pp) > 1 else 0.0
        n_pos = int(np.sum(delta_pp > 1e-7))
        n_neg = int(np.sum(delta_pp < -1e-7))
        decline_2pp = float(np.mean(delta_pp < -2.0)) * 100.0
        if dataset_name == "PhysionetMI":
            clean = ~model_df["Subject"].isin(PHYSIONET_ANOMALOUS_SUBJECTS)
            clean_ft = model_df[clean]["Fine_Tuned_BAcc"].mean() * 100.0
        else:
            clean_ft = ft_mean
        out(f"   {name:<24} ZS {zs_mean:6.2f}%  FT {ft_mean:6.2f}%  Δ {d_m:+.2f} pp [{d_lo:+.2f}, {d_hi:+.2f}]  "
            f"U {u_m:+.2f} pp  up/down {n_pos}/{n_neg}")
        summary_rows.append({
            "Dataset": dataset_name, "Channels": len(ch_names) if ch_names else 0, "N_Subjects": unique_n, "Model": name,
            "ZS_BAcc_Mean": zs_mean, "FT_BAcc_Mean": ft_mean, "Clean_Cohort_FT_BAcc": clean_ft, "Swapped_BAcc_Mean": sw_mean,
            "Delta_Mean_pp": d_m, "Delta_SD": d_sd, "Delta_CI_Lo": d_lo, "Delta_CI_Hi": d_hi,
            "Delta_Wilcoxon_p": raw_p_delta[idx_m], "Delta_Wilcoxon_Holm_p": holm_p_delta[idx_m],
            "U_Mean_pp": u_m, "U_SD": u_sd, "U_CI_Lo": u_lo, "U_CI_Hi": u_hi,
            "U_Wilcoxon_p": raw_p_u[idx_m], "U_Wilcoxon_Holm_p": holm_p_u[idx_m],
            "FT_Kappa_Mean": float(model_df["Fine_Tuned_Kappa"].mean()), "FT_MacroF1_Mean": float(model_df["Fine_Tuned_F1"].mean() * 100.0),
            "ZS_AUC_Mean": float(model_df["Zero_Shot_AUC"].mean() * 100.0), "FT_AUC_Mean": float(model_df["Fine_Tuned_AUC"].mean() * 100.0),
            "Delta_AUC_Mean_pp": float(np.nanmean(d_auc)), "Delta_AUC_SD": float(np.nanstd(d_auc, ddof=1)) if len(d_auc) > 1 else 0.0,
            "ZS_Brier_x100": float(model_df["Zero_Shot_Brier"].mean() * 100.0), "FT_Brier_x100": float(model_df["Fine_Tuned_Brier"].mean() * 100.0),
            "Delta_Brier_x100": float(np.nanmean(d_brier)), "Delta_Brier_SD": float(np.nanstd(d_brier, ddof=1)) if len(d_brier) > 1 else 0.0,
            "N_Improved": n_pos, "N_Declined": n_neg, "Loss_GT_2pp_Pct": decline_2pp,
            "Eval_Trials_Median": float(model_df["Eval_Trials"].median()),
            "Calib_Trials_Min": int(model_df["Calib_Trials"].min()),
            "N_Calib_Below_Target": int((model_df["Calib_Trials"] < target_cal).sum()),
        })
    if save_subject_csv:
        os.makedirs(PATHS["subject_tables"], exist_ok=True)
        df.to_csv(os.path.join(PATHS["subject_tables"], f"B_subject_scores_{dataset_name}.csv"), index=False)
    return summary_rows


def evaluate_cross_subject(X, y, groups, dataset_name="PhysionetMI", ch_names=None, collect_variants=False,
                           partition_seed=None, seed_base=None, save_subject_csv=False, verbose=True):
    """Within-dataset cross-subject evaluation of the five primary models (Stage B protocol).
    partition_seed / seed_base: None = the Stage B partition (GroupKFold) and fold seeds SEED + fold; Stage C-1
    passes other values. Returns {"df", "summary_rows", "variants_df", "hyperparams_df", "curves_df", "timing"}."""
    eval_start_perf = time.perf_counter()
    set_global_seed()
    X = ensure_microvolt_scale(X)
    y = np.asarray(y)
    groups = np.asarray(groups)
    if CONFIG["ABLATION"].get("use_car_before_ea", True):
        X = X - np.mean(X, axis=1, keepdims=True)

    unique_subjects = np.unique(groups)
    n_splits = min(CONFIG["TRAINING"]["n_splits"], len(unique_subjects))
    if n_splits < 2:
        return {}
    use_ea = CONFIG["ABLATION"].get("use_ea", True)
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    use_cross_fold_donors = CONFIG["ABLATION"].get("use_cross_fold_full_donor_pool", True)
    exp_cfg = CONFIG.get("EXPLORATORY", {})
    rho_cfg = exp_cfg.get("rho_gate", {})
    seed0 = int(CONFIG["SEED"] if seed_base is None else seed_base)

    t_cache_start = time.perf_counter()
    cov_cache = prepare_global_covariance_cache(X, y, groups, use_ea=use_ea, dataset_name=dataset_name, ch_names=ch_names)
    cache_wall_sec = time.perf_counter() - t_cache_start

    folds = fold_partition(groups, n_splits, partition_seed)
    fold_wall_times = []
    fold_records = {}
    all_sub_records = {}
    global_canonical_adapters = {M_FBCSP: {}, M_TS: {}, M_DANN: {}}
    hp_rows, curve_rows = [], []

    if verbose:
        part = "GroupKFold" if partition_seed is None else f"shuffled partition (seed {partition_seed})"
        print(f" [{dataset_name}] {n_splits}-fold cross-subject CV ({part}): {len(unique_subjects)} subjects, {X.shape[1]} channels")
    for fold, (train_idx, test_idx) in enumerate(folds):
        fold_start_perf = time.perf_counter()
        fold_seed = seed0 + fold
        models_fit = {}
        t0 = time.perf_counter()
        for name in (M_FBCSP, M_TS):
            try:
                models_fit[name] = fit_classical_model(name, cov_cache, y, groups, train_idx, fold_seed)
            except Exception as e:
                print(f" [warn] [{dataset_name}] fold {fold + 1}: fitting {name} failed: {e}")
        t_pipe = time.perf_counter() - t0
        t0 = time.perf_counter()
        try:
            models_fit[M_DANN] = fit_deep_model(X, cov_cache, y, groups, train_idx, fold_seed)
        except Exception as e:
            print(f" [warn] [{dataset_name}] fold {fold + 1}: fitting {M_DANN} failed: {e}")
        t_dann = time.perf_counter() - t0

        val_preds_by_model = {name: m.val_preds for name, m in models_fit.items() if m.val_preds}
        (w_dual_fbcsp, w_dual_dann), (w_tri_fbcsp, w_tri_dann, w_tri_riem) = optimize_ensemble_weights_inner_cv(val_preds_by_model)
        for name, m in models_fit.items():
            row = {"Dataset": dataset_name, "Fold": fold + 1, "Fold_Seed": fold_seed, "Model": name,
                   "Target_Ratio": m.target_ratio, "Blend_Alpha": m.blend_alpha,
                   "N_Inner_Val": m.info.get("n_inner_val", 0), "N_Inner_Train_Subjects": m.info.get("n_inner_train_subjects", np.nan)}
            if isinstance(m, ClassicalModel):
                row.update({"K": m.cfg["k"], "Shrinkage": m.cfg["shrinkage"], "Inner_ZS_Score": m.cfg.get("inner_zs_score", np.nan),
                            "Inner_FT_Score": m.cfg.get("inner_ft_score", np.nan)})
            else:
                row.update({"Inner_FT_Score": m.info.get("inner_ft_score", np.nan)})
                for which, curve in m.curves.items():
                    for ep, val in enumerate(curve):
                        curve_rows.append({"Dataset": dataset_name, "Fold": fold + 1, "Network": which, "Epoch": ep + 1, "Loss": float(val)})
            hp_rows.append(row)
        hp_rows.append({"Dataset": dataset_name, "Fold": fold + 1, "Fold_Seed": fold_seed, "Model": M_ENS2,
                        "W_FBCSP": w_dual_fbcsp, "W_DANN": w_dual_dann})
        hp_rows.append({"Dataset": dataset_name, "Fold": fold + 1, "Fold_Seed": fold_seed, "Model": M_ENS3,
                        "W_FBCSP": w_tri_fbcsp, "W_DANN": w_tri_dann, "W_TS": w_tri_riem})

        t0_pers = time.perf_counter()
        fold_sub_list = []
        fold_fitted_adapters = {name: {} for name in models_fit}
        base_ldas_fold = {}
        for name, m in models_fit.items():
            base_ldas_fold[name] = copy.copy(m.lda) if isinstance(m, ClassicalModel) else copy.copy(m.model.src_feat_lda_)
        test_groups = groups[test_idx]
        for sub in np.unique(test_groups):
            sub_gidx = test_idx[test_groups == sub]
            y_sub = y[sub_gidx]
            if len(sub_gidx) < 5:
                continue
            _, y_tune, _, y_eval, tune_gidx, eval_gidx = split_subject_trials(np.zeros(len(sub_gidx)), y_sub, idx_sub=sub_gidx)
            if len(y_eval) == 0:
                continue
            mu_lat, beta_lat = calibration_lateralization(cov_cache, tune_gidx, y_tune, ch_names)
            fold_sub_list.append(sub)
            rec = {"fold": fold, "y_eval": y_eval, "y_tune": y_tune, "n_calib": len(y_tune), "n_eval": len(y_eval),
                   "mu_lat": mu_lat, "beta_lat": beta_lat, "eval_feats": {}, "zs_proba": {}, "ft_proba": {},
                   "reliability": {}, "zs_calib_proba": {}, "variants": {}, "dann_head_cos": np.nan}
            all_sub_records[sub] = rec

            for name, m in models_fit.items():
                if isinstance(m, ClassicalModel):
                    cp = classical_subject_probas(m, cov_cache, tune_gidx, eval_gidx, y_tune)
                    rec["zs_proba"][name], rec["ft_proba"][name] = cp["p_zs"], cp["p_ft"]
                    rec["zs_calib_proba"][name] = cp["p_zs_calib"]
                    rec["eval_feats"][name] = cp["Xe"]
                    rel = getattr(cp["clf_ft"], "loo_reliability_", 0.55)
                    rec["reliability"][name] = rel
                    fold_fitted_adapters[name][sub] = (cp["clf_ft"], cp["shift"], rel)
                    global_canonical_adapters[name][sub] = _extract_canonical_adapter_signature(m.lda, cp["clf_ft"], cp["shift"])
                    if collect_variants and name == M_TS and len(np.unique(y_tune)) >= 2:
                        base_clf, Xt, Xe = m.lda, cp["Xt"], cp["Xe"]
                        zs_cal_bacc = balanced_accuracy_score(y_tune, np.argmax(cp["p_zs_calib"], axis=1))
                        ft_int = base_clf.adapt_intercept_only(Xt, y_tune).predict_proba(Xe)
                        rg = RhoGatedLDA(base_clf.coef_, base_clf.intercept_,
                                         shrinkage=rho_cfg.get("shrinkage", 0.1), kappa=rho_cfg.get("kappa", 12.0),
                                         rho_threshold=rho_cfg.get("rho_threshold", 2.0),
                                         delta_loo_floor=rho_cfg.get("delta_loo_floor", -0.05)).adapt(Xt, y_tune, zs_cal_bacc)
                        choice, bs_full, bs_int = calibration_loo_arm_choice(
                            base_clf, m.train_feats, m.y_train, Xt, y_tune, m.target_ratio, m.blend_alpha,
                            use_rec_prior, tie_rule=exp_cfg.get("loo_tie_rule", "prefer_full"))
                        k_sel = int(Xt.shape[1])
                        rec["variants"]["TS-LDA intercept-only"] = (cp["p_zs"], ft_int, {"Rho_k_over_Ncal": k_sel / max(1, len(y_tune))})
                        rec["variants"]["TS-LDA rho-gate (proposal P4)"] = (cp["p_zs"], rg.predict_proba(Xe), {
                            "Rho_k_over_Ncal": rg.rho_, "RhoGate_Gamma": rg.gamma_, "RhoGate_Mode": rg.adaptation_mode_})
                        rec["variants"]["TS-LDA calibration-LOO choice"] = (cp["p_zs"], ft_int if choice == "intercept_only" else cp["p_ft"], {
                            "LOO_Choice": choice, "LOO_Brier_Full": bs_full, "LOO_Brier_InterceptOnly": bs_int})
                else:
                    dp = deep_subject_probas(m, cov_cache, X, tune_gidx, eval_gidx, y_tune)
                    rec["zs_proba"][name], rec["ft_proba"][name] = dp["p_zs"], dp["p_ft"]
                    rec["zs_calib_proba"][name] = dp["p_zs_calib"]
                    rec["eval_feats"][name] = dp["eval_feats"]
                    rec["reliability"][name] = dp["reliability"]
                    rec["dann_head_cos"] = dp["head_cos"]
                    fold_fitted_adapters[name][sub] = (dp["adapted"], dp["shift"], dp["reliability"])
                    if dp["adapted"] is not None and base_ldas_fold[name] is not None:
                        global_canonical_adapters[name][sub] = _extract_canonical_adapter_signature(base_ldas_fold[name], dp["adapted"], dp["shift"])

        fold_records[fold] = {
            "subs": sorted(fold_sub_list),
            "base_ldas": base_ldas_fold,
            "selected_hyperparams": {name: (m.target_ratio, m.blend_alpha) for name, m in models_fit.items()},
            "fold_fitted_adapters": fold_fitted_adapters,
            "dual_weights": (w_dual_fbcsp, w_dual_dann),
            "tri_weights": (w_tri_fbcsp, w_tri_dann, w_tri_riem),
        }
        fold_wall = time.perf_counter() - fold_start_perf
        fold_wall_times.append(fold_wall)
        if verbose:
            print(f"   [{dataset_name}] fold {fold + 1}/{n_splits}: classical {t_pipe:.0f}s, deep (outer + inner) {t_dann:.0f}s, "
                  f"personalisation {time.perf_counter() - t0_pers:.0f}s (total {fold_wall:.0f}s, {datetime.now().strftime('%H:%M:%S')})")

    t_swap_start = time.perf_counter()
    export_data = []
    variant_rows = []
    all_eval_subs = sorted(list(all_sub_records.keys()), key=lambda x: str(x))
    brier_tau = float(exp_cfg.get("brier_tau", 0.10))
    brier_invalid = float(exp_cfg.get("brier_invalid_threshold", 0.25))

    for sub in all_eval_subs:
        s_info = all_sub_records[sub]
        fold = s_info["fold"]
        f_rec = fold_records[fold]
        y_eval = s_info["y_eval"]

        same_fold_donors = [d for d in f_rec["subs"] if d != sub]
        if use_cross_fold_donors and len(same_fold_donors) < 10:
            cross_fold_donors = [d for d in all_eval_subs if d != sub and d not in same_fold_donors]
        else:
            cross_fold_donors = []

        sub_preds_zs = s_info["zs_proba"]
        sub_preds_ft = s_info["ft_proba"]
        sub_preds_cal = s_info["zs_calib_proba"]
        sub_preds_swap, sub_preds_swap_same = {}, {}

        for name, base_lda_ref in f_rec["base_ldas"].items():
            if name not in sub_preds_zs:
                continue
            _, blend_alpha = f_rec["selected_hyperparams"][name]
            zs_p = sub_preds_zs[name]
            ft_p = sub_preds_ft[name]
            eval_f = s_info["eval_feats"].get(name)

            same_p, swap_p = zs_p, zs_p
            if eval_f is not None and base_lda_ref is not None:
                donors = []
                for d in same_fold_donors:
                    tup = f_rec["fold_fitted_adapters"][name].get(d)
                    if tup is not None and tup[0] is not None:
                        donors.append((tup[0], tup[1]))
                cross_probas = []
                for d in cross_fold_donors:
                    canon_sig = global_canonical_adapters.get(name, {}).get(d)
                    if canon_sig is not None:
                        cross_probas.append(_evaluate_cross_fold_donor_proba(eval_f, base_lda_ref, canon_sig, blend_alpha, use_rec_prior, zs_p))
                if donors:
                    same_p = swapped_same_fold_proba(eval_f, base_lda_ref, donors, blend_alpha, use_rec_prior, zs_p)
                n_all = len(donors) + len(cross_probas)
                if n_all > 0:
                    total = (same_p * len(donors) if donors else 0.0) + (np.sum(cross_probas, axis=0) if cross_probas else 0.0)
                    swap_p = total / float(n_all)
            sub_preds_swap[name] = swap_p
            sub_preds_swap_same[name] = same_p
            export_data.append(_score_row(dataset_name, name, sub, fold, s_info, y_eval, zs_p, ft_p, swap_p, same_p, sub_preds_cal.get(name)))

        w_dual_fbcsp, w_dual_dann = f_rec["dual_weights"]
        w_tri_fbcsp, w_tri_dann, w_tri_riem = f_rec["tri_weights"]

        if M_FBCSP in sub_preds_zs and M_DANN in sub_preds_zs:
            w_df_mod, w_dd_mod = compute_subject_modulated_weights(
                [w_dual_fbcsp, w_dual_dann],
                [s_info["reliability"].get(M_FBCSP, 0.55), s_info["reliability"].get(M_DANN, 0.60)])
            ens_zs_p = w_dual_fbcsp * sub_preds_zs[M_FBCSP] + w_dual_dann * sub_preds_zs[M_DANN]
            ens_ft_p = w_df_mod * sub_preds_ft[M_FBCSP] + w_dd_mod * sub_preds_ft[M_DANN]
            ens_sw_p = w_dual_fbcsp * sub_preds_swap[M_FBCSP] + w_dual_dann * sub_preds_swap[M_DANN]
            ens_sw_same_p = w_dual_fbcsp * sub_preds_swap_same[M_FBCSP] + w_dual_dann * sub_preds_swap_same[M_DANN]
            ens_cal = w_dual_fbcsp * sub_preds_cal[M_FBCSP] + w_dual_dann * sub_preds_cal[M_DANN]
            export_data.append(_score_row(dataset_name, M_ENS2, sub, fold, s_info, y_eval, ens_zs_p, ens_ft_p, ens_sw_p, ens_sw_same_p, ens_cal))

        if M_FBCSP in sub_preds_zs and M_DANN in sub_preds_zs and M_TS in sub_preds_zs:
            w_tf_mod, w_td_mod, w_tr_mod = compute_subject_modulated_weights(
                [w_tri_fbcsp, w_tri_dann, w_tri_riem],
                [s_info["reliability"].get(M_FBCSP, 0.55), s_info["reliability"].get(M_DANN, 0.60), s_info["reliability"].get(M_TS, 0.55)])
            tri_zs_p = w_tri_fbcsp * sub_preds_zs[M_FBCSP] + w_tri_dann * sub_preds_zs[M_DANN] + w_tri_riem * sub_preds_zs[M_TS]
            tri_ft_p = w_tf_mod * sub_preds_ft[M_FBCSP] + w_td_mod * sub_preds_ft[M_DANN] + w_tr_mod * sub_preds_ft[M_TS]
            tri_sw_p = w_tri_fbcsp * sub_preds_swap[M_FBCSP] + w_tri_dann * sub_preds_swap[M_DANN] + w_tri_riem * sub_preds_swap[M_TS]
            tri_sw_same_p = (w_tri_fbcsp * sub_preds_swap_same[M_FBCSP] + w_tri_dann * sub_preds_swap_same[M_DANN]
                             + w_tri_riem * sub_preds_swap_same[M_TS])
            tri_cal = w_tri_fbcsp * sub_preds_cal[M_FBCSP] + w_tri_dann * sub_preds_cal[M_DANN] + w_tri_riem * sub_preds_cal[M_TS]
            export_data.append(_score_row(dataset_name, M_ENS3, sub, fold, s_info, y_eval, tri_zs_p, tri_ft_p, tri_sw_p, tri_sw_same_p, tri_cal))

            if collect_variants and len(np.unique(s_info["y_tune"])) == 2:
                y_tune = s_info["y_tune"]
                brier = {m: brier_score_binary(np.asarray(sub_preds_cal[m])[:, 1], y_tune) for m in (M_FBCSP, M_TS, M_DANN)}
                w_b = brier_softmax_weights(brier, tau=brier_tau, invalid_threshold=brier_invalid)
                ft_b = w_b[M_FBCSP] * sub_preds_ft[M_FBCSP] + w_b[M_TS] * sub_preds_ft[M_TS] + w_b[M_DANN] * sub_preds_ft[M_DANN]
                s_info["variants"]["Ensemble FBCSP+TS+DANN, calibration-Brier weights"] = (tri_zs_p, ft_b, {
                    "Brier_FBCSP": brier[M_FBCSP], "Brier_TS": brier[M_TS], "Brier_DANN": brier[M_DANN],
                    "W_FBCSP": w_b[M_FBCSP], "W_TS": w_b[M_TS], "W_DANN": w_b[M_DANN]})
            ref_tri_ft = balanced_accuracy_score(y_eval, np.argmax(tri_ft_p, axis=1))
        else:
            ref_tri_ft = np.nan

        for v_name, (pz, pf, meta) in s_info["variants"].items():
            if v_name.startswith("TS-LDA"):
                ref_model, ref_ft = M_TS, balanced_accuracy_score(y_eval, np.argmax(sub_preds_ft[M_TS], axis=1))
            else:
                ref_model, ref_ft = M_ENS3, ref_tri_ft
            variant_rows.append({
                "Dataset": dataset_name, "Subject": sub, "Fold": fold + 1, "Variant": v_name, "Reference_Model": ref_model,
                "Calib_Trials": s_info["n_calib"], "Eval_Trials": s_info["n_eval"],
                "ZS_BAcc": balanced_accuracy_score(y_eval, np.argmax(pz, axis=1)),
                "FT_BAcc": balanced_accuracy_score(y_eval, np.argmax(pf, axis=1)),
                "Reference_FT_BAcc": ref_ft, **meta,
            })

    swap_wall_sec = time.perf_counter() - t_swap_start
    cv_wall_sec = sum(fold_wall_times) + swap_wall_sec
    timing = {"cache_wall_sec": cache_wall_sec, "cv_wall_sec": cv_wall_sec,
              "total_wall_sec": time.perf_counter() - eval_start_perf}

    df = pd.DataFrame(export_data)
    summary_rows = summarize_dataset_scores(df, dataset_name, ch_names, timing=timing, verbose=verbose,
                                            save_subject_csv=save_subject_csv)
    return {"df": df, "summary_rows": summary_rows, "variants_df": pd.DataFrame(variant_rows),
            "hyperparams_df": pd.DataFrame(hp_rows), "curves_df": pd.DataFrame(curve_rows), "timing": timing}


def split_subject_trials_prefix_budget(X_sub, y_sub, n_calib_trials, fixed_eval_offset=40, idx_sub=None):
    """Splits a subject's trials using a fixed evaluation tail (trial index > fixed_eval_offset,
    i.e., after the first fixed_eval_offset//2 trials per class) so that all calibration budgets
    are evaluated on the exact same held-out trials."""
    idx_0 = np.where(y_sub == 0)[0]
    idx_1 = np.where(y_sub == 1)[0]
    max_per_class = max(2, fixed_eval_offset // 2)

    if len(idx_0) <= max_per_class + 2 or len(idx_1) <= max_per_class + 2:
        return split_subject_trials(X_sub, y_sub, n_calib_trials=n_calib_trials, idx_sub=idx_sub)

    n_per_class = min(max(1, n_calib_trials // 2), max_per_class)
    tune_local = np.sort(np.concatenate([idx_0[:n_per_class], idx_1[:n_per_class]]))
    eval_local = np.sort(np.concatenate([idx_0[max_per_class:], idx_1[max_per_class:]]))

    if idx_sub is not None:
        return (
            X_sub[tune_local], y_sub[tune_local],
            X_sub[eval_local], y_sub[eval_local],
            idx_sub[tune_local], idx_sub[eval_local]
        )
    return X_sub[tune_local], y_sub[tune_local], X_sub[eval_local], y_sub[eval_local]


def split_subject_trials_fixed_eval(X_sub, y_sub, n_calib_trials, fixed_eval_offset=120, idx_sub=None):
    return split_subject_trials_prefix_budget(
        X_sub, y_sub, n_calib_trials=n_calib_trials, fixed_eval_offset=fixed_eval_offset, idx_sub=idx_sub
    )


def audit_fixed_eval_tail_trials(y, groups, fixed_eval_offset=120):
    """Audits how many subjects satisfy the strict fixed-evaluation tail split (trial index > fixed_eval_offset)
    without falling back to proportional splitting, and summarizes the held-out evaluation trial count n_eval."""
    max_per_class = max(2, fixed_eval_offset // 2)
    n_subs = 0
    n_strict = 0
    eval_counts = []
    total_counts = []
    for sub in np.unique(groups):
        y_s = y[groups == sub]
        if len(y_s) <= fixed_eval_offset + 10:
            continue
        n_subs += 1
        total_counts.append(len(y_s))
        n0 = int(np.sum(y_s == 0))
        n1 = int(np.sum(y_s == 1))
        if n0 > max_per_class + 2 and n1 > max_per_class + 2:
            n_strict += 1
            eval_counts.append((n0 - max_per_class) + (n1 - max_per_class))
        else:
            eval_counts.append(max(0, len(y_s) - fixed_eval_offset))
    return {
        "n_eligible_subjects": n_subs,
        "n_strict_fixed_tail": n_strict,
        "min_total_trials": int(min(total_counts)) if total_counts else 0,
        "max_total_trials": int(max(total_counts)) if total_counts else 0,
        "min_eval_trials": int(min(eval_counts)) if eval_counts else 0,
        "median_eval_trials": int(np.median(eval_counts)) if eval_counts else 0,
        "max_eval_trials": int(max(eval_counts)) if eval_counts else 0
    }


def fixed_tail_breakdown(y, groups, fixed_eval_offset=120):
    """Per-dataset (total trials, n_eval) breakdown of the fixed-tail split used by Stage D."""
    y = np.asarray(y)
    groups = np.asarray(groups)
    max_per_class = max(2, fixed_eval_offset // 2)
    combos = {}
    n_elig, n_strict = 0, 0
    for sub in np.unique(groups):
        y_s = y[groups == sub]
        if len(y_s) <= fixed_eval_offset + 10:
            continue
        n_elig += 1
        n0, n1 = int(np.sum(y_s == 0)), int(np.sum(y_s == 1))
        if n0 > max_per_class + 2 and n1 > max_per_class + 2:
            n_strict += 1
            n_ev = (n0 - max_per_class) + (n1 - max_per_class)
        else:
            n_ev = max(0, len(y_s) - fixed_eval_offset)
        key = (int(len(y_s)), int(n_ev))
        combos[key] = combos.get(key, 0) + 1
    rows = [{"Total_Trials": k[0], "Eval_Trials": k[1], "N_Subjects": v} for k, v in sorted(combos.items())]
    return {"n_eligible": n_elig, "n_strict": n_strict, "rows": rows,
            "n_too_short": int(len(np.unique(groups)) - n_elig)}
