import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import copy
import json
import time
import hashlib
import warnings
import numpy as np
from scipy.linalg import eigh
from scipy.linalg.lapack import dpotrf, dpotrs
from scipy.special import expit
from sklearn.base import BaseEstimator, TransformerMixin, ClassifierMixin
from sklearn.pipeline import Pipeline
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.preprocessing import StandardScaler
from sklearn.covariance import ledoit_wolf_shrinkage
from mne.filter import filter_data
import torch
import torch.nn as nn
from torch.utils.data import TensorDataset, DataLoader
from config import CONFIG, RUNTIME, PATHS, logger

MODEL_CACHE_STATS = {"trained": 0, "hits": 0, "seconds_saved": 0.0, "seconds_trained": 0.0}
with open(os.path.abspath(__file__), "rb") as _fh:
    _MODELS_FILE_SHA = hashlib.sha256(_fh.read().replace(b"\r\n", b"\n")).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------
# SPD solves. scipy.linalg.solve(A, b, assume_a="pos") is LAPACK ?posv = ?potrf + ?potrs (upper).
# Calling the two routines directly gives the same numbers (checked bit-for-bit on 600 random
# systems) and lets one Cholesky factor serve several right-hand sides.
# ---------------------------------------------------------------------------------------------
def spd_factor(A):
    A = np.asarray(A, dtype=np.float64)
    if not np.all(np.isfinite(A)):
        raise ValueError("array must not contain infs or NaNs")
    c, info = dpotrf(A, lower=0, clean=1, overwrite_a=0)
    if info > 0:
        raise np.linalg.LinAlgError("Matrix is singular or not positive definite.")
    if info < 0:
        raise ValueError(f"LAPACK dpotrf: illegal value in argument {-info}")
    return c


def spd_solve_with_factor(c, b):
    b = np.asarray(b, dtype=np.float64)
    if not np.all(np.isfinite(b)):
        raise ValueError("array must not contain infs or NaNs")
    x, info = dpotrs(c, b, lower=0, overwrite_b=0)
    if info != 0:
        raise ValueError(f"LAPACK dpotrs failed (info={info})")
    return x


def compute_trial_covariances(X, centered=True):
    """Computes trial-wise spatial covariance matrices using BLAS GEMM (@)."""
    if centered:
        Xc = X - np.mean(X, axis=2, keepdims=True)
        denom = max(1, X.shape[2] - 1)
    else:
        Xc = X
        denom = max(1, X.shape[2])
    return (Xc @ Xc.transpose(0, 2, 1)) / float(denom)


def batch_spd_logm(covs, eps=1e-10):
    """Computes batched matrix logarithms for 3D (N, C, C) or 4D (B, N, C, C) SPD matrices via eigendecomposition."""
    try:
        with torch.no_grad():
            t_covs = torch.as_tensor(covs)
            evals, evecs = torch.linalg.eigh(t_covs)
            log_evals = torch.log(torch.clamp(evals, min=eps))
            log_covs = (evecs * log_evals.unsqueeze(-2)) @ evecs.transpose(-2, -1)
            return log_covs.cpu().numpy()
    except Exception:
        evals, evecs = np.linalg.eigh(covs)
        log_evals = np.log(np.maximum(evals, eps))
        return (evecs * log_evals[..., None, :]) @ np.swapaxes(evecs, -1, -2)


class AdaptiveLDAClassifier(BaseEstimator, ClassifierMixin):
    """Analytical Shrinkage LDA with Class-Balanced Target Recentering, Dimensionality-Aware
    Empirical-Bayes t-Shrinkage, Analytical Leave-One-Out (LOO) Confidence Gate, and
    Huygens-Steiner Total Covariance Adaptation (Lotte et al., 2018; Efron & Morris, 1973)."""
    def __init__(self, shrinkage=0.08):
        self.shrinkage = shrinkage
        self.classes_ = np.array([0, 1])
        self.mu0_ = None
        self.mu1_ = None
        self.global_mean_ = None
        self.S_src_ = None
        self.gamma_ = 0.08
        self.Sigma_ = None
        self.Sigma_chol_ = None   # Cholesky factor of Sigma_ (reused by every solve against Sigma_)
        self.pi0_ = 0.5
        self.pi1_ = 0.5
        self.coef_ = None
        self.intercept_ = 0.0
        self.loo_reliability_ = 0.55
        self.recenter_mode_ = (
            "bias_t_gated"
            if CONFIG["ABLATION"].get("use_bias_t_gated_recentering", False)
            else "full"
        )

    @staticmethod
    def _compute_within_scatter_and_gamma(X, y, mu0, mu1, shrinkage, min_gamma=0.04):
        n_samples, _ = X.shape
        R = np.empty_like(X, dtype=np.float64)
        m0 = (y == 0)
        m1 = (y == 1)
        R[m0] = X[m0] - mu0
        R[m1] = X[m1] - mu1

        S = (R.T @ R) / float(max(1, n_samples))
        if shrinkage == "auto" or shrinkage is None:
            try:
                gamma = float(ledoit_wolf_shrinkage(R, assume_centered=True))
            except Exception:
                gamma = 0.08
        else:
            gamma = float(shrinkage)

        gamma = float(np.clip(gamma, min_gamma, 1.0))
        return S, gamma

    @staticmethod
    def _shrink_cov(S, gamma):
        d = S.shape[0]
        trace_d = np.trace(S) / float(d)
        return (1.0 - gamma) * S + gamma * trace_d * np.eye(d, dtype=np.float64)

    @staticmethod
    def _solve_lda_params(mu0, mu1, Sigma, pi0=0.5, pi1=0.5, chol=None):
        """Returns (w, b, chol): chol is the Cholesky factor of Sigma so callers can reuse it."""
        diff = (mu1 - mu0).astype(np.float64)
        if chol is None:
            chol = spd_factor(Sigma)
        w = spd_solve_with_factor(chol, diff)
        prior_log = np.log(max(pi1, 1e-6) / max(pi0, 1e-6))
        b = -0.5 * float(np.dot(mu1 + mu0, w)) + prior_log
        return w, b, chol

    def fit(self, X, y):
        X = np.asarray(X, dtype=np.float64)
        y = np.asarray(y)
        self.classes_ = np.unique(y)
        m0 = (y == 0)
        m1 = (y == 1)
        self.pi0_ = float(np.mean(m0)) if np.any(m0) else 0.5
        self.pi1_ = float(np.mean(m1)) if np.any(m1) else 0.5
        self.mu0_ = np.mean(X[m0], axis=0) if np.any(m0) else np.zeros(X.shape[1], dtype=np.float64)
        self.mu1_ = np.mean(X[m1], axis=0) if np.any(m1) else np.zeros(X.shape[1], dtype=np.float64)
        self.global_mean_ = self.pi0_ * self.mu0_ + self.pi1_ * self.mu1_

        self.S_src_, self.gamma_ = self._compute_within_scatter_and_gamma(
            X, y, self.mu0_, self.mu1_, self.shrinkage, min_gamma=0.04
        )
        self.Sigma_ = self._shrink_cov(self.S_src_, self.gamma_)
        self.coef_, self.intercept_, self.Sigma_chol_ = self._solve_lda_params(
            self.mu0_, self.mu1_, self.Sigma_, self.pi0_, self.pi1_
        )
        self.loo_reliability_ = 0.55
        return self

    def compute_gated_recenter_shift(self, X_tune_scaled, y_tune=None, tau=None, force_mode=None):
        if not CONFIG["ABLATION"].get("use_feature_recentering", True):
            return np.zeros((1, X_tune_scaled.shape[1]), dtype=X_tune_scaled.dtype)
        if tau is None:
            tau = float(CONFIG["TRAINING"].get("recenter_tau", 4.0))
        n_t = len(X_tune_scaled)
        base_weight = float(n_t) / float(n_t + tau)

        active_mode = force_mode if force_mode is not None else getattr(self, "recenter_mode_", "full")

        if y_tune is not None:
            m0 = (y_tune == 0)
            m1 = (y_tune == 1)
            n0, n1 = int(np.sum(m0)), int(np.sum(m1))
            if n0 > 0 and n1 > 0:
                tune_mean = 0.5 * (
                    np.mean(X_tune_scaled[m0], axis=0, keepdims=True) +
                    np.mean(X_tune_scaled[m1], axis=0, keepdims=True)
                )
                if active_mode == "bias_t_gated" and n0 >= 2 and n1 >= 2 and self.coef_ is not None:
                    z_t = self.decision_function(X_tune_scaled)
                    z_bias = 0.5 * (float(np.mean(z_t[m0])) + float(np.mean(z_t[m1])))
                    se_bias = 0.5 * float(np.sqrt(np.var(z_t[m0], ddof=1) / n0 + np.var(z_t[m1], ddof=1) / n1 + 1e-6))
                    t_bias = abs(z_bias) / se_bias
                    tau_b = float(CONFIG["TRAINING"].get("bias_t_threshold", 1.25))
                    bias_gate = float((t_bias ** 2) / (t_bias ** 2 + tau_b ** 2))
                    return (base_weight * bias_gate) * tune_mean
                return base_weight * tune_mean

        tune_mean = np.mean(X_tune_scaled, axis=0, keepdims=True)
        return base_weight * tune_mean

    @staticmethod
    def _resolve_eb_tau(n_features):
        tr = CONFIG["TRAINING"]
        if n_features <= 32:
            return float(tr.get("eb_t_threshold_fbcsp", 1.85))
        elif n_features <= 68:
            return float(tr.get("eb_t_threshold_dann", 1.50))
        return float(tr.get("eb_t_threshold_riemann", 1.85))

    def adapt_to_target(self, X_tune, y_tune, target_weight=0.25):
        X_t = np.asarray(X_tune, dtype=np.float64)
        y_t = np.asarray(y_tune)
        r = float(max(0.0, target_weight))
        base_w = r / (1.0 + r) if r < 1.0 else float(np.clip(r, 0.0, 1.0))

        m0 = (y_t == 0)
        m1 = (y_t == 1)
        n0 = int(np.sum(m0))
        n1 = int(np.sum(m1))

        mu0_t = np.mean(X_t[m0], axis=0) if n0 > 0 else self.mu0_
        mu1_t = np.mean(X_t[m1], axis=0) if n1 > 0 else self.mu1_

        diff_src = self.mu1_ - self.mu0_
        diff_t = mu1_t - mu0_t
        tgt_center = self.pi0_ * mu0_t + self.pi1_ * mu1_t

        if CONFIG["ABLATION"].get("use_empirical_bayes_lda", True) and n0 >= 2 and n1 >= 2:
            v0 = np.var(X_t[m0], axis=0, ddof=1) / float(n0)
            v1 = np.var(X_t[m1], axis=0, ddof=1) / float(n1)
            se_diff = np.sqrt(v0 + v1 + 1e-6)
            tau_t = self._resolve_eb_tau(X_t.shape[1])
            t_stat = (diff_t - diff_src) / se_diff
            shrink_mask = (t_stat ** 2) / (t_stat ** 2 + tau_t ** 2)
            diff_t_clean = diff_src + shrink_mask * (diff_t - diff_src)
            mu0_t_clean = tgt_center - 0.5 * diff_t_clean
            mu1_t_clean = tgt_center + 0.5 * diff_t_clean
        else:
            shrink_mask = np.ones_like(diff_src)
            mu0_t_clean = mu0_t
            mu1_t_clean = mu1_t

        loo_reliability = 0.55
        if CONFIG["ABLATION"].get("use_loo_confidence_gated_ft", True) and n0 >= 2 and n1 >= 2:
            y_sign = np.where(y_t == 1, 1.0, -1.0)
            zs_scores = X_t @ self.coef_ + self.intercept_
            zs_acc = float(np.mean((zs_scores * y_sign) > 0))

            mu0_loo = (float(n0) * mu0_t[None, :] - X_t[m0]) / float(n0 - 1)
            mu1_loo = (float(n1) * mu1_t[None, :] - X_t[m1]) / float(n1 - 1)
            diff_0_loo = diff_src + shrink_mask * ((mu1_t[None, :] - mu0_loo) - diff_src)
            diff_1_loo = diff_src + shrink_mask * ((mu1_loo - mu0_t[None, :]) - diff_src)

            chol_src = self.Sigma_chol_ if self.Sigma_chol_ is not None else spd_factor(self.Sigma_)
            w_loo_0 = spd_solve_with_factor(chol_src, diff_0_loo.T).T
            w_loo_1 = spd_solve_with_factor(chol_src, diff_1_loo.T).T
            c_loo_0 = 0.5 * (mu1_t[None, :] + mu0_loo)
            c_loo_1 = 0.5 * (mu1_loo + mu0_t[None, :])

            loo_scores = np.empty(len(X_t), dtype=np.float64)
            loo_scores[m0] = np.sum((X_t[m0] - c_loo_0) * w_loo_0, axis=1)
            loo_scores[m1] = np.sum((X_t[m1] - c_loo_1) * w_loo_1, axis=1)
            loo_acc = float(np.mean((loo_scores * y_sign) > 0))

            loo_reliability = float(np.clip(0.55 * loo_acc + 0.45 * zs_acc, 0.35, 0.95))
            gate = float(np.clip((loo_acc - 0.38) / 0.36, 0.18, 1.15))
            if zs_acc >= 0.80 and loo_acc < zs_acc - 0.08:
                gate = min(gate, 0.60)
            w = float(np.clip(base_w * gate, 0.04, 0.44))
        else:
            w = base_w

        S_t, gamma_t = self._compute_within_scatter_and_gamma(
            X_t, y_t, mu0_t, mu1_t, shrinkage="auto", min_gamma=0.20
        )
        S_t_reg = self._shrink_cov(S_t, max(gamma_t, self.gamma_, 0.25))

        mu0_new = (1.0 - w) * self.mu0_ + w * mu0_t_clean
        mu1_new = (1.0 - w) * self.mu1_ + w * mu1_t_clean

        d0 = (mu0_t_clean - self.mu0_)[:, None]
        d1 = (mu1_t_clean - self.mu1_)[:, None]
        shift_scatter = w * (1.0 - w) * (self.pi0_ * (d0 @ d0.T) + self.pi1_ * (d1 @ d1.T))

        S_comb = (1.0 - w) * self.S_src_ + w * S_t_reg + shift_scatter
        gamma_eff = max(self.gamma_, 0.06)
        Sigma_new = self._shrink_cov(S_comb, gamma_eff)

        adapted = copy.copy(self)
        adapted.mu0_ = mu0_new
        adapted.mu1_ = mu1_new
        adapted.global_mean_ = self.pi0_ * mu0_new + self.pi1_ * mu1_new
        adapted.Sigma_ = Sigma_new
        adapted.coef_, adapted.intercept_, adapted.Sigma_chol_ = self._solve_lda_params(
            mu0_new, mu1_new, Sigma_new, self.pi0_, self.pi1_
        )
        adapted.loo_reliability_ = loo_reliability
        adapted.recenter_mode_ = getattr(self, "recenter_mode_", "full")
        return adapted

    def adapt_offset_only(self):
        """Baseline: applies feature recentering (X - shift) only while keeping w0 and b0 fixed."""
        adapted = copy.copy(self)
        adapted.loo_reliability_ = 0.55
        return adapted

    def adapt_intercept_only(self, X_tune_rec, y_tune, tau=4.0):
        """1-DoF Intercept-Only calibration baseline: freezes weight vector w0 and updates
        only the scalar threshold b0 using the class-balanced mean logit shift on calibration trials."""
        X_t = np.asarray(X_tune_rec, dtype=np.float64)
        y_t = np.asarray(y_tune)
        m0 = (y_t == 0)
        m1 = (y_t == 1)
        scores = X_t @ self.coef_
        if np.any(m0) and np.any(m1):
            mean_s = 0.5 * (float(np.mean(scores[m0])) + float(np.mean(scores[m1])))
        else:
            mean_s = float(np.mean(scores)) if len(scores) else 0.0
        n_t = len(X_t)
        w_b = float(n_t) / float(n_t + tau)
        b_target = -mean_s
        adapted = copy.copy(self)
        adapted.intercept_ = (1.0 - w_b) * float(self.intercept_) + w_b * b_target
        adapted.loo_reliability_ = 0.55
        return adapted

    def decision_function(self, X):
        X = np.asarray(X, dtype=np.float64)
        return X @ self.coef_ + self.intercept_

    def predict_proba(self, X):
        logits = np.clip(self.decision_function(X), -30.0, 30.0)
        p1 = expit(logits)
        return np.column_stack([1.0 - p1, p1])

    def predict(self, X):
        return (self.decision_function(X) > 0.0).astype(int)


class BandBalancedSelectKBest(BaseEstimator, TransformerMixin):
    """Sub-band balanced ANOVA F-value selector for multi-band tangent space features."""
    def __init__(self, k=110, n_bands=3, min_band_fraction=0.22):
        self.k = k
        self.n_bands = n_bands
        self.min_band_fraction = min_band_fraction
        self.selected_indices_ = None
        self.scores_ = None

    def fit(self, X, y):
        n_features = X.shape[1]
        k_eff = min(self.k, n_features)
        scores, _ = f_classif(X, y)
        scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
        self.scores_ = scores

        use_balanced = CONFIG["ABLATION"].get("use_band_balanced_ts_select", False)
        if (not use_balanced) or self.n_bands <= 1 or (n_features % self.n_bands != 0):
            self.selected_indices_ = np.sort(np.argsort(scores)[::-1][:k_eff])
            return self

        band_dim = n_features // self.n_bands
        min_per_band = max(1, int(k_eff * self.min_band_fraction))
        chosen = set()

        for b in range(self.n_bands):
            start, end = b * band_dim, (b + 1) * band_dim
            b_scores = scores[start:end]
            top_b = np.argsort(b_scores)[::-1][:min_per_band] + start
            chosen.update(top_b.tolist())

        if len(chosen) < k_eff:
            global_order = np.argsort(scores)[::-1]
            for idx in global_order:
                if len(chosen) >= k_eff:
                    break
                chosen.add(int(idx))

        self.selected_indices_ = np.array(sorted(list(chosen))[:k_eff], dtype=int)
        return self

    def transform(self, X):
        return X[:, self.selected_indices_]

    def fit_transform(self, X, y):
        return self.fit(X, y).transform(X)


class BandpassFilter(BaseEstimator, TransformerMixin):
    def __init__(self, sfreq=160.0, l_freq=8.0, h_freq=30.0):
        self.sfreq = sfreq
        self.l_freq = l_freq
        self.h_freq = h_freq

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        if X.ndim >= 3 and X.shape[-2] == X.shape[-1]:
            return X
        X_f64 = np.asarray(X, dtype=np.float64)
        filt = filter_data(
            X_f64, sfreq=self.sfreq, l_freq=self.l_freq, h_freq=self.h_freq,
            method="iir", n_jobs=1, verbose=False, copy=True
        )
        return filt.astype(X.dtype, copy=False)

    def fit_transform(self, X, y=None):
        return self.transform(X)


class FastRegularizedCovariances(BaseEstimator, TransformerMixin):
    def __init__(self, shrinkage=0.1, eps=1e-3):
        self.shrinkage = shrinkage
        self.eps = eps

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        if X.ndim >= 3 and X.shape[-2] == X.shape[-1]:
            covs = X
        else:
            covs = compute_trial_covariances(X, centered=True)
        n_ch = covs.shape[-1]
        traces = np.trace(covs, axis1=-2, axis2=-1)[..., None, None]
        eye = np.eye(n_ch, dtype=covs.dtype)
        return (1.0 - self.shrinkage) * covs + (self.shrinkage * traces / float(n_ch) + self.eps) * eye


class FastLogEuclidTangentSpace(BaseEstimator, TransformerMixin):
    """Multi-band 4D (B, N, C, C) SPD Log-Euclidean Tangent Space projection with ITSA Frobenius norm rescaling."""
    def __init__(self, eps=1e-10):
        self.eps = eps
        self.mean_log_ = None
        self._triu_idx = None
        self._off_diag_mask = None

    def _init_indices(self, n_ch):
        if self._triu_idx is None or len(self._triu_idx[0]) != (n_ch * (n_ch + 1)) // 2:
            self._triu_idx = np.triu_indices(n_ch)
            self._off_diag_mask = (self._triu_idx[0] != self._triu_idx[1])

    def _extract_single_band_vec(self, diff_3d):
        vec = diff_3d[:, self._triu_idx[0], self._triu_idx[1]].copy()
        vec[:, self._off_diag_mask] *= np.sqrt(2.0)
        if CONFIG["ABLATION"].get("use_itsa_norm_rescaling", True):
            mean_norm = float(np.mean(np.linalg.norm(vec, axis=1)))
            if mean_norm > 1e-8:
                vec = vec / mean_norm
        return vec

    def project_from_logm(self, log_covs):
        n_ch = log_covs.shape[-1]
        self._init_indices(n_ch)
        if log_covs.ndim == 3:
            diff_3d = log_covs - self.mean_log_[None, :, :]
            return self._extract_single_band_vec(diff_3d)
        else:
            diff_4d = log_covs - self.mean_log_[:, None, :, :]
            vecs = [self._extract_single_band_vec(diff_4d[b]) for b in range(diff_4d.shape[0])]
            return np.hstack(vecs)

    def fit_transform_from_logm(self, log_covs):
        if log_covs.ndim == 3:
            self.mean_log_ = np.mean(log_covs, axis=0)
        else:
            self.mean_log_ = np.mean(log_covs, axis=1)
        return self.project_from_logm(log_covs)

    def fit(self, X, y=None):
        log_covs = batch_spd_logm(X, self.eps)
        self.mean_log_ = np.mean(log_covs, axis=0 if log_covs.ndim == 3 else 1)
        return self

    def transform(self, X):
        log_covs = batch_spd_logm(X, self.eps)
        return self.project_from_logm(log_covs)

    def fit_transform(self, X, y=None):
        log_covs = batch_spd_logm(X, self.eps)
        return self.fit_transform_from_logm(log_covs)


class EuclideanAlignment:
    """Euclidean Space Data Alignment (He & Wu, 2019; Wu, 2025) with optional sample-size adaptive shrinkage."""
    def __init__(self, tol_ratio=1e-4, shrinkage="auto"):
        self.tol_ratio = tol_ratio
        self.shrinkage = shrinkage
        self.R_inv_sqrt = None

    def fit_from_covariances(self, covs):
        n_trials = max(1, covs.shape[0])
        R_mean = np.mean(covs, axis=0).astype(np.float64)
        n_ch = R_mean.shape[0]
        trace_d = np.trace(R_mean) / float(n_ch)

        if self.shrinkage == "adaptive" or (
            CONFIG["ABLATION"].get("use_adaptive_ea_shrinkage", False) and self.shrinkage == "auto"
        ):
            gamma_ea = float(np.clip(0.36 / float(n_trials), 0.004, 0.022))
        elif isinstance(self.shrinkage, (int, float)):
            gamma_ea = float(self.shrinkage)
        else:
            gamma_ea = 0.001

        R_mean = (1.0 - gamma_ea) * R_mean + gamma_ea * trace_d * np.eye(n_ch, dtype=np.float64)
        evals, evecs = eigh(R_mean)

        tol = evals.max() * self.tol_ratio
        inv_sqrt_evals = np.zeros_like(evals)
        mask = evals > tol
        inv_sqrt_evals[mask] = 1.0 / np.sqrt(evals[mask])

        R_inv_sqrt = (evecs * inv_sqrt_evals[None, :]) @ evecs.T
        self.R_inv_sqrt = R_inv_sqrt.astype(covs.dtype, copy=False)
        return self

    def fit(self, X):
        covs = compute_trial_covariances(X, centered=True)
        return self.fit_from_covariances(covs)

    def transform(self, X):
        if self.R_inv_sqrt is None:
            return X
        return self.R_inv_sqrt @ X

    def transform_covariances(self, covs):
        if self.R_inv_sqrt is None:
            return covs
        W = self.R_inv_sqrt.astype(covs.dtype, copy=False)
        return (W @ covs) @ W.T

    def fit_transform(self, X):
        return self.fit(X).transform(X)


class FBCSP(BaseEstimator, TransformerMixin):
    """Vectorized Filter-Bank Common Spatial Patterns with symmetric extreme eigenvalue selection."""
    def __init__(self, sfreq=160.0, bands=None, n_components=None, reg=0.05):
        # Defaults are read when the object is created (v3.5 bound them at import time, so a changed CONFIG,
        # e.g. --smoke, was silently ignored). Explicit values are stored unchanged (sklearn clone() contract).
        self.sfreq = sfreq
        self.bands = CONFIG["FBCSP_BANDS"] if bands is None else bands
        self.n_components = CONFIG["TRAINING"].get("fbcsp_n_components", 4) if n_components is None else n_components
        self.reg = reg
        self.filters_ = []

    @staticmethod
    def _fit_csp_from_covs(covs, y, n_components=4, reg=0.05):
        n_ch = covs.shape[-1]
        n_comp_eff = min(n_components, n_ch)
        classes = np.unique(y)
        cov_classes = []
        for c in classes:
            C_mean = np.mean(covs[y == c], axis=0).astype(np.float64)
            trace = np.trace(C_mean)
            C_shrunk = (1.0 - reg) * C_mean + reg * (trace / float(n_ch)) * np.eye(n_ch, dtype=np.float64)
            cov_classes.append(C_shrunk)

        C0, C1 = cov_classes[0], cov_classes[1]
        evals, evecs = eigh(C0, C0 + C1)
        if CONFIG["ABLATION"].get("use_symmetric_csp", True):
            order = []
            for k in range((n_comp_eff + 1) // 2):
                order.append(n_ch - 1 - k)
                if len(order) < n_comp_eff:
                    order.append(k)
            order = np.array(order, dtype=int)
        else:
            order = np.argsort(np.abs(evals - 0.5))[::-1][:n_comp_eff]

        W = evecs[:, order].T
        return W.astype(covs.dtype, copy=False)

    @staticmethod
    def _transform_covs_with_filters(covs, W):
        power = np.maximum(np.einsum("kc,ncd,kd->nk", W, covs, W), 1e-10)
        log_abs = np.log(power)
        if CONFIG["ABLATION"].get("use_relative_band_csp", False):
            band_mean_pwr = np.maximum(np.mean(power, axis=1, keepdims=True), 1e-10)
            log_rel = np.log(power / band_mean_pwr)
            return 0.65 * log_abs + 0.35 * log_rel
        return log_abs

    def _get_band_covs(self, X, band_idx):
        if X.ndim == 4 and X.shape[0] == len(self.bands) and X.shape[2] == X.shape[3]:
            return X[band_idx]
        l_freq, h_freq = self.bands[band_idx]
        X_f64 = np.asarray(X, dtype=np.float64)
        X_filt = filter_data(
            X_f64, sfreq=self.sfreq, l_freq=float(l_freq), h_freq=float(h_freq),
            method="iir", n_jobs=1, verbose=False, copy=True
        )
        return compute_trial_covariances(X_filt.astype(X.dtype, copy=False), centered=True)

    def fit(self, X, y):
        self.filters_ = []
        for i in range(len(self.bands)):
            covs = self._get_band_covs(X, i)
            W = self._fit_csp_from_covs(covs, y, n_components=self.n_components, reg=self.reg)
            self.filters_.append(W)
        return self

    def transform(self, X):
        features = []
        for i, W in enumerate(self.filters_):
            covs = self._get_band_covs(X, i)
            features.append(self._transform_covs_with_filters(covs, W))
        return np.hstack(features)

    def fit_transform(self, X, y=None):
        self.filters_ = []
        features = []
        for i in range(len(self.bands)):
            covs = self._get_band_covs(X, i)
            W = self._fit_csp_from_covs(covs, y, n_components=self.n_components, reg=self.reg)
            self.filters_.append(W)
            features.append(self._transform_covs_with_filters(covs, W))
        return np.hstack(features)


def get_fbcsp_pipeline():
    k = CONFIG["TRAINING"].get("fbcsp_k", 20)
    shrinkage = CONFIG["TRAINING"].get("lda_shrinkage", 0.08)
    n_comp = CONFIG["TRAINING"].get("fbcsp_n_components", 4)
    return Pipeline([
        ("FBCSP", FBCSP(sfreq=CONFIG["DATA"]["target_sfreq"], n_components=n_comp)),
        ("FeatureSelect", SelectKBest(f_classif, k=k)),
        ("Scaler", StandardScaler()),
        ("LDA", AdaptiveLDAClassifier(shrinkage=shrinkage))
    ])


def get_riemannian_pipeline():
    l_freq, h_freq = CONFIG["RIEMANN_BAND"]
    k = CONFIG["TRAINING"].get("riemann_k", 110)
    shrinkage = CONFIG["TRAINING"].get("lda_shrinkage", 0.08)
    return Pipeline([
        ("Bandpass", BandpassFilter(sfreq=CONFIG["DATA"]["target_sfreq"], l_freq=l_freq, h_freq=h_freq)),
        ("CovReg", FastRegularizedCovariances(shrinkage=0.1, eps=1e-3)),
        ("TS", FastLogEuclidTangentSpace()),
        ("FeatureSelect", SelectKBest(f_classif, k=k)),
        ("Scaler", StandardScaler()),
        ("LDA", AdaptiveLDAClassifier(shrinkage=shrinkage))
    ])


class GRL(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, alpha):
        ctx.alpha = alpha
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad_output):
        return grad_output.neg() * ctx.alpha, None


class SEChannelAttention(nn.Module):
    """Lightweight Squeeze-and-Excitation channel/filter attention block."""
    def __init__(self, channels=16, reduction=4):
        super().__init__()
        mid = max(4, channels // reduction)
        self.fc1 = nn.Linear(channels, mid)
        self.fc2 = nn.Linear(mid, channels)

    def forward(self, x):
        w = x.mean(dim=(-2, -1))
        w = torch.sigmoid(self.fc2(nn.functional.elu(self.fc1(w)))).unsqueeze(-1).unsqueeze(-1)
        return x * w


def compute_class_conditional_proto_loss(features, labels):
    """Class-conditional unit-sphere prototype alignment loss."""
    m0 = (labels == 0)
    m1 = (labels == 1)
    if int(m0.sum()) < 2 or int(m1.sum()) < 2:
        return torch.tensor(0.0, device=features.device)

    f_norm = nn.functional.normalize(features, p=2, dim=1)
    f0 = f_norm[m0]
    f1 = f_norm[m1]
    c0 = nn.functional.normalize(f0.mean(dim=0, keepdim=True), p=2, dim=1)
    c1 = nn.functional.normalize(f1.mean(dim=0, keepdim=True), p=2, dim=1)

    within_pull = (1.0 - (f0 * c0).sum(dim=1).mean()) + (1.0 - (f1 * c1).sum(dim=1).mean())
    between_push = torch.clamp((c0 * c1).sum(), min=-0.5) + 0.5
    return 0.5 * within_pull + 0.5 * between_push


class EEGNetDANN(nn.Module):
    """Multi-Scale Spectral-Temporal EEGNet-DANN capturing Mu (8-12 Hz, kernel=63) and
    Beta (13-30 Hz, kernel=31) sensorimotor rhythms in parallel temporal branches."""
    def __init__(self, in_channels, num_classes=2, num_domains=110):
        super(EEGNetDANN, self).__init__()
        self.use_multiscale = CONFIG["ABLATION"].get("use_multiscale_cnn", True)
        if self.use_multiscale:
            self.conv1_beta = nn.Conv2d(1, 4, (1, 31), padding=(0, 15), bias=False)
            self.conv1_mu = nn.Conv2d(1, 4, (1, 63), padding=(0, 31), bias=False)
        else:
            self.conv1 = nn.Conv2d(1, 8, (1, 63), padding=(0, 31), bias=False)

        self.batchnorm1 = nn.BatchNorm2d(8)
        self.depthwise = nn.Conv2d(8, 16, (in_channels, 1), groups=8, bias=False)
        self.batchnorm2 = nn.BatchNorm2d(16)
        self.pooling1 = nn.AvgPool2d((1, 4))
        self.sep_depth = nn.Conv2d(16, 16, (1, 15), padding=(0, 7), groups=16, bias=False)
        self.sep_point = nn.Conv2d(16, 16, (1, 1), bias=False)
        self.batchnorm3 = nn.BatchNorm2d(16)
        self.se_attn = (
            SEChannelAttention(16, reduction=4)
            if CONFIG["ABLATION"].get("use_channel_attention", True)
            else nn.Identity()
        )
        self.pooling2 = nn.AvgPool2d((1, 8))
        self.dropout = nn.Dropout(0.25)
        self.adaptive_pool = nn.AdaptiveAvgPool2d((1, 4))

        self.fc_class = nn.Linear(16 * 4, num_classes)
        self.fc_domain = nn.Linear(16 * 4, max(2, num_domains))

    def extract_features(self, x):
        x_in = x.unsqueeze(1)
        if self.use_multiscale:
            x = torch.cat([self.conv1_beta(x_in), self.conv1_mu(x_in)], dim=1)
        else:
            x = self.conv1(x_in)
        x = self.batchnorm1(x)
        x = self.depthwise(x)
        x = self.pooling1(nn.functional.elu(self.batchnorm2(x)))
        x = self.dropout(x)
        x = self.sep_depth(x)
        x = self.sep_point(x)
        x = nn.functional.elu(self.batchnorm3(x))
        x = self.se_attn(x)
        x = self.pooling2(x)
        x = self.dropout(x)
        return self.adaptive_pool(x).view(x.size(0), -1)

    def forward(self, x, alpha=0.0):
        features = self.extract_features(x)
        class_out = self.fc_class(features)
        reverse_features = GRL.apply(features, alpha)
        domain_out = self.fc_domain(reverse_features)
        return class_out, domain_out, features


def apply_max_norm_(model, max_val=1.0, eps=1e-8):
    with torch.no_grad():
        for param in model.parameters():
            if not param.requires_grad or param.ndim < 2:
                continue
            if param.ndim == 2:
                norm = param.norm(2, dim=1, keepdim=True)
            else:
                reduce_dims = tuple(range(1, param.ndim))
                norm = param.norm(2, dim=reduce_dims, keepdim=True)
            desired = torch.clamp(norm, max=max_val)
            param.mul_(desired / (norm + eps))


class TorchClassifierWrapper:
    """Multi-Scale EEGNet-DANN with SE-Attention, Prototype Alignment, Manifold-Preserving L2-SP,
    and Empirical-Bayes Deep-LDA Fusion."""
    def __init__(self, epochs=None, lr=None, ft_lr=None, batch_size=None, device=None, use_dann=True):
        tr = CONFIG["TRAINING"]
        self.epochs = tr["cnn_epochs"] if epochs is None else epochs
        self.lr = tr["lr"] if lr is None else lr
        self.ft_lr = tr["ft_lr"] if ft_lr is None else ft_lr
        self.batch_size = int(tr.get("batch_size", 64)) if batch_size is None else batch_size
        self.device = tr["device"] if device is None else device
        self.use_dann = use_dann
        self.model = None
        self.ch_mean_ = None
        self.ch_std_ = None
        self.unique_domains = None
        self.domain_map = {}
        self.feat_scaler_ = None
        self.src_feat_lda_ = None
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None
        self.w0_ = None
        self.b0_ = None
        self.cached_src_feats_ = None
        self.cached_raw_src_feats_ = None
        self.n_train_trials_ = 0
        self.n_train_domains_ = 0
        self.in_channels_ = 21
        self.effective_gate_ = 1.0
        self.loo_reliability_ = 0.60
        self.recenter_mode_ = "full"
        self.head_cos_sim_ = np.nan        # diagnostic: cos(source head, fine-tuned head) after fine_tune()
        self.loaded_from_cache_ = False
        self.train_loss_curve_ = []        # mean training loss per epoch (convergence diagnostic; stored in the cache)
        self.train_seconds_ = 0.0

    def _fit_transform_scaler(self, X):
        X_f32 = np.asarray(X, dtype=np.float32)
        self.ch_mean_ = np.mean(X_f32, axis=(0, 2), keepdims=True)
        self.ch_std_ = np.maximum(np.std(X_f32, axis=(0, 2), keepdims=True), 1e-6)
        return (X_f32 - self.ch_mean_) / self.ch_std_

    def _transform_scaler(self, X):
        X_f32 = np.asarray(X, dtype=np.float32)
        return (X_f32 - self.ch_mean_) / self.ch_std_

    def _extract_scaled_features(self, X_scaled):
        """Same batches as v3.5 (DataLoader, shuffle=False, batch = 2 x batch_size) taken as contiguous
        slices of one tensor, under torch.inference_mode(). Eval-mode BatchNorm/Dropout make each
        sample's features independent of the batch, and the batch boundaries are unchanged."""
        self.model.eval()
        X_t = torch.as_tensor(np.ascontiguousarray(X_scaled, dtype=np.float32))
        step = int(self.batch_size) * 2
        feats = []
        with torch.inference_mode():
            for start in range(0, X_t.shape[0], step):
                feats.append(self.model.extract_features(X_t[start:start + step].to(self.device)).cpu().numpy())
        return np.vstack(feats)

    # -----------------------------------------------------------------------------------------
    # Exact-key weight cache. Training is a deterministic function of: the input trials, labels and
    # domain ids, the hyper-parameters, CONFIG["TRAINING"] / CONFIG["ABLATION"], the torch RNG state at
    # the start of fit(), the thread count, the torch version and this file. All of these go into the
    # key, so a hit returns the weights the same training would have produced. The torch RNG state
    # after training is stored too and restored on a hit, so later random draws are unchanged.
    # Used inside one run to avoid re-training identical models (e.g. Stage C and D re-use Stage B
    # source models). Disable with --no-model-cache.
    # -----------------------------------------------------------------------------------------
    def _weight_cache_key(self, X, y, mapped_groups, in_channels, num_domains):
        h = hashlib.blake2b(digest_size=20)
        Xc = np.ascontiguousarray(X, dtype=np.float32)
        h.update(repr(Xc.shape).encode())
        h.update(memoryview(Xc).cast("B"))
        h.update(np.ascontiguousarray(y, dtype=np.int64).tobytes())
        h.update(b"none" if mapped_groups is None else np.ascontiguousarray(mapped_groups, dtype=np.int64).tobytes())
        meta = {
            "epochs": self.epochs, "lr": self.lr, "batch_size": self.batch_size, "device": str(self.device),
            "use_dann": bool(self.use_dann), "in_channels": int(in_channels), "num_domains": int(num_domains),
            "training": CONFIG["TRAINING"], "ablation": CONFIG["ABLATION"], "torch": torch.__version__,
            "threads": torch.get_num_threads(), "code": _MODELS_FILE_SHA,
        }
        h.update(json.dumps(meta, sort_keys=True, default=str).encode())
        h.update(torch.get_rng_state().numpy().tobytes())
        return h.hexdigest()

    @staticmethod
    def _weight_cache_path(key):
        return os.path.join(PATHS["model_cache"], f"eegnet_{key}.pt")

    def _try_load_weights(self, key):
        """Returns True if the cached weights were loaded. All checks happen before the model or the RNG is
        modified; if loading still fails half-way, fit() rebuilds the model from the saved RNG state."""
        path = self._weight_cache_path(key)
        if not os.path.exists(path):
            return False
        try:
            try:
                blob = torch.load(path, map_location="cpu", weights_only=True)
            except TypeError:  # torch < 1.13 has no weights_only
                blob = torch.load(path, map_location="cpu")
            if not isinstance(blob, dict) or blob.get("key") != key:
                return False
            state, rng_after = blob["state_dict"], blob["rng_after"]
            curve = [float(v) for v in blob.get("loss_curve", [])]
            current = self.model.state_dict()
            if set(state.keys()) != set(current.keys()) or any(tuple(state[k].shape) != tuple(v.shape) for k, v in current.items()):
                return False
        except Exception as e:
            logger.warning(f"Model cache entry {path} could not be read ({e}); training instead.")
            return False
        self._cache_load_started_ = True
        self.model.load_state_dict(state, strict=True)
        torch.set_rng_state(rng_after)
        self.train_loss_curve_ = curve
        self.train_seconds_ = float(blob.get("train_seconds", 0.0))
        MODEL_CACHE_STATS["hits"] += 1
        MODEL_CACHE_STATS["seconds_saved"] += float(blob.get("train_seconds", 0.0))
        return True

    def _save_weights(self, key, train_seconds):
        try:
            os.makedirs(PATHS["model_cache"], exist_ok=True)
            path = self._weight_cache_path(key)
            tmp = f"{path}.{os.getpid()}.tmp"
            torch.save({"key": key, "state_dict": {k: v.detach().cpu().clone() for k, v in self.model.state_dict().items()},
                        "rng_after": torch.get_rng_state(), "train_seconds": float(train_seconds),
                        "loss_curve": [float(v) for v in self.train_loss_curve_]}, tmp)
            os.replace(tmp, path)
        except Exception as e:
            logger.warning(f"Could not write model cache entry ({e}).")

    def fit(self, X, y, groups=None):
        torch.set_num_threads(CONFIG.get("CPU_THREADS", 4))
        in_channels = X.shape[1]
        self.in_channels_ = int(in_channels)
        self.n_train_trials_ = int(len(X))
        X_scaled = self._fit_transform_scaler(X)

        if groups is not None and self.use_dann:
            self.unique_domains = np.unique(groups)
            self.domain_map = {d: i for i, d in enumerate(self.unique_domains)}
            mapped_groups = np.array([self.domain_map[g] for g in groups], dtype=np.int64)
            num_domains = max(2, len(self.unique_domains))
        else:
            mapped_groups = None
            num_domains = 2
        self.n_train_domains_ = int(num_domains)

        use_cache = bool(RUNTIME.get("model_cache", True))
        cache_key = self._weight_cache_key(X, y, mapped_groups, in_channels, num_domains) if use_cache else None
        rng_before_init = torch.get_rng_state() if use_cache else None

        self.model = EEGNetDANN(in_channels=in_channels, num_domains=num_domains).to(self.device)
        for param in self.model.parameters():
            param.requires_grad = True

        self.loaded_from_cache_ = False
        if use_cache:
            self._cache_load_started_ = False
            try:
                self.loaded_from_cache_ = self._try_load_weights(cache_key)
            except Exception as e:
                logger.warning(f"Model cache load failed ({e}); training instead.")
                self.loaded_from_cache_ = False
            if not self.loaded_from_cache_ and self._cache_load_started_:
                # a partial load may have changed weights or RNG: restore the exact pre-initialisation state
                torch.set_rng_state(rng_before_init)
                self.model = EEGNetDANN(in_channels=in_channels, num_domains=num_domains).to(self.device)
                for param in self.model.parameters():
                    param.requires_grad = True
        if not self.loaded_from_cache_:
            t_train = time.perf_counter()
            curve = self._train_loop(X_scaled, y, mapped_groups, self.epochs, active_lr=self.lr, is_finetune=False)
            self.train_loss_curve_ = [float(v) for v in curve] if curve is not None else []
            self.train_seconds_ = time.perf_counter() - t_train
            MODEL_CACHE_STATS["trained"] += 1
            MODEL_CACHE_STATS["seconds_trained"] = MODEL_CACHE_STATS.get("seconds_trained", 0.0) + self.train_seconds_
            if use_cache:
                self._save_weights(cache_key, self.train_seconds_)

        raw_src_feats = self._extract_scaled_features(X_scaled)
        self.cached_raw_src_feats_ = raw_src_feats
        self.feat_scaler_ = StandardScaler().fit(raw_src_feats)
        self.cached_src_feats_ = self.feat_scaler_.transform(raw_src_feats)
        self.src_feat_lda_ = AdaptiveLDAClassifier(shrinkage=0.10).fit(self.cached_src_feats_, y)
        self.w0_ = self.model.fc_class.weight.detach().clone()
        self.b0_ = self.model.fc_class.bias.detach().clone()
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None
        self.effective_gate_ = 1.0
        self.loo_reliability_ = 0.60
        return self

    def get_state(self):
        return {k: v.detach().cpu().clone() for k, v in self.model.state_dict().items()}

    def set_state(self, state_dict):
        self.model.load_state_dict(state_dict, strict=True)
        self.w0_ = self.model.fc_class.weight.detach().clone()
        self.b0_ = self.model.fc_class.bias.detach().clone()
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None
        self.effective_gate_ = 1.0
        self.loo_reliability_ = 0.60

    def fine_tune(self, X_tune, y_tune, target_ratio=None, ft_epochs=None, force_recenter_mode=None):
        if target_ratio is None:
            target_ratio = CONFIG["TRAINING"].get("target_weight_ratio", 0.25)
        if ft_epochs is None:
            ft_epochs = int(CONFIG["TRAINING"]["ft_epochs"])

        X_scaled = self._transform_scaler(X_tune)
        X_tensor = torch.tensor(X_scaled, dtype=torch.float32, device=self.device)
        y_tensor = torch.tensor(y_tune, dtype=torch.long, device=self.device)

        use_l2_sp = CONFIG["ABLATION"].get("use_l2_sp_ft", True)
        l2_sp_weight = float(CONFIG["TRAINING"].get("l2_sp_weight", 0.30))

        w0 = self.model.fc_class.weight.detach().clone()
        b0 = self.model.fc_class.bias.detach().clone()
        self.w0_ = w0
        self.b0_ = b0

        self.model.eval()
        with torch.no_grad():
            raw_feats = self.model.extract_features(X_tensor)

        feats_np = raw_feats.cpu().numpy()

        if self.feat_scaler_ is not None and self.src_feat_lda_ is not None:
            active_rec_mode = force_recenter_mode if force_recenter_mode is not None else getattr(self, "recenter_mode_", "full")
            self.recenter_mode_ = active_rec_mode
            self.src_feat_lda_.recenter_mode_ = active_rec_mode
            feats_std = self.feat_scaler_.transform(feats_np)
            self.target_feat_shift_ = self.src_feat_lda_.compute_gated_recenter_shift(
                feats_std, y_tune=y_tune, force_mode=self.recenter_mode_
            )
            feats_std_rec = feats_std - self.target_feat_shift_

            self.adapted_feat_lda_ = self.src_feat_lda_.adapt_to_target(
                feats_std_rec, y_tune, target_weight=target_ratio
            )
            self.loo_reliability_ = getattr(self.adapted_feat_lda_, "loo_reliability_", 0.60)
            self.effective_gate_ = float(np.clip((self.loo_reliability_ - 0.40) / 0.38, 0.20, 0.90))
        else:
            self.target_feat_shift_ = None
            self.effective_gate_ = 0.50
            self.loo_reliability_ = 0.60

        for name, param in self.model.named_parameters():
            param.requires_grad = ("fc_class" in name)

        self.model.fc_class.train()
        opt = torch.optim.Adam(
            self.model.fc_class.parameters(),
            lr=self.ft_lr * self.effective_gate_,
            weight_decay=0.0 if use_l2_sp else 1e-2
        )
        criterion = nn.CrossEntropyLoss()

        for _ in range(ft_epochs):
            opt.zero_grad()
            logits = self.model.fc_class(raw_feats)
            loss = criterion(logits, y_tensor)
            if use_l2_sp:
                loss = loss + l2_sp_weight * (
                    torch.sum((self.model.fc_class.weight - w0) ** 2) +
                    torch.sum((self.model.fc_class.bias - b0) ** 2)
                )
            loss.backward()
            opt.step()
            apply_max_norm_(self.model.fc_class, max_val=1.0)
        self.model.eval()
        with torch.no_grad():
            v_ft = torch.cat([self.model.fc_class.weight.reshape(-1), self.model.fc_class.bias.reshape(-1)])
            v_0 = torch.cat([w0.reshape(-1), b0.reshape(-1)])
            denom = float(torch.linalg.norm(v_ft) * torch.linalg.norm(v_0))
            self.head_cos_sim_ = float(torch.dot(v_ft, v_0)) / denom if denom > 1e-12 else np.nan
        return self

    def _train_loop(self, X_scaled, y, groups, num_epochs, active_lr, is_finetune=False):
        params_to_optimize = [p for p in self.model.parameters() if p.requires_grad]
        weight_decay = 1e-2 if is_finetune else 1e-4
        opt = torch.optim.Adam(params_to_optimize, lr=active_lr, weight_decay=weight_decay)
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, num_epochs)) if not is_finetune else None

        use_domain = (groups is not None) and (not is_finetune) and self.use_dann and (len(np.unique(groups)) >= 2)
        use_proto = CONFIG["ABLATION"].get("use_class_conditional_proto_loss", True) and (not is_finetune)
        if use_domain:
            dataset = TensorDataset(
                torch.tensor(X_scaled, dtype=torch.float32),
                torch.tensor(y, dtype=torch.long),
                torch.tensor(groups, dtype=torch.long)
            )
        else:
            dataset = TensorDataset(
                torch.tensor(X_scaled, dtype=torch.float32),
                torch.tensor(y, dtype=torch.long)
            )

        loader = DataLoader(dataset, batch_size=self.batch_size, shuffle=True)
        label_smooth = float(CONFIG["TRAINING"].get("label_smoothing", 0.05)) if not is_finetune else 0.0
        criterion_class = nn.CrossEntropyLoss(label_smoothing=label_smooth)
        criterion_domain = nn.CrossEntropyLoss()
        domain_w = float(CONFIG["TRAINING"].get("domain_loss_weight", 0.15))
        proto_w = float(CONFIG["TRAINING"].get("proto_align_weight", 0.08))

        total_steps = max(1, num_epochs * len(loader))
        step = 0
        curve = []

        for _ in range(num_epochs):
            loss_sum, n_batches = 0.0, 0
            if is_finetune:
                self.model.eval()
                self.model.fc_class.train()
            else:
                self.model.train()

            for batch in loader:
                p = float(step) / total_steps
                alpha = (2.0 / (1.0 + np.exp(-10.0 * p)) - 1.0) if use_domain else 0.0

                b_X = batch[0].to(self.device)
                b_y = batch[1].to(self.device)

                opt.zero_grad()

                if use_domain:
                    b_d = batch[2].to(self.device)
                    class_out, domain_out, feats = self.model(b_X, alpha)
                    loss = criterion_class(class_out, b_y) + domain_w * criterion_domain(domain_out, b_d)
                    if use_proto:
                        loss = loss + proto_w * compute_class_conditional_proto_loss(feats, b_y)
                else:
                    class_out, _, feats = self.model(b_X, alpha=0.0)
                    loss = criterion_class(class_out, b_y)
                    if use_proto:
                        loss = loss + proto_w * compute_class_conditional_proto_loss(feats, b_y)

                loss.backward()
                opt.step()
                step += 1
                apply_max_norm_(self.model, max_val=1.0)
                loss_sum += float(loss.detach())   # bookkeeping only; does not change the computation
                n_batches += 1

            curve.append(loss_sum / max(1, n_batches))
            if scheduler is not None:
                scheduler.step()
        return curve

    def predict(self, X):
        return np.argmax(self.predict_proba(X), axis=1)

    def predict_proba_from_raw_features(self, raw_feats_np, use_recentered_prior=False, center_target_logits=False):
        self.model.eval()
        feats_t = torch.tensor(raw_feats_np, dtype=torch.float32, device=self.device)

        with torch.no_grad():
            if (use_recentered_prior or self.adapted_feat_lda_ is None) and self.w0_ is not None and self.b0_ is not None:
                logits = nn.functional.linear(feats_t, self.w0_, self.b0_)
            else:
                logits = self.model.fc_class(feats_t)
            if center_target_logits and logits.shape[0] >= 2:
                logit_diff = logits[:, 1] - logits[:, 0]
                logit_shift = torch.mean(logit_diff)
                logits = logits.clone()
                logits[:, 1] = logits[:, 1] - 0.5 * logit_shift
                logits[:, 0] = logits[:, 0] + 0.5 * logit_shift
            nn_proba = torch.softmax(logits, dim=1).cpu().numpy()

        if not CONFIG["ABLATION"].get("use_dann_lda_head_fusion", True) or self.src_feat_lda_ is None:
            return nn_proba

        w_nn = float(CONFIG["TRAINING"].get("dann_nn_fusion_weight", 0.55))
        w_lda = 1.0 - w_nn

        feats_all = self.feat_scaler_.transform(raw_feats_np)
        if self.adapted_feat_lda_ is not None and not use_recentered_prior:
            if self.target_feat_shift_ is not None:
                feats_all = feats_all - self.target_feat_shift_
            lda_proba = self.adapted_feat_lda_.predict_proba(feats_all)
            return w_nn * nn_proba + w_lda * lda_proba
        else:
            if use_recentered_prior and self.target_feat_shift_ is not None:
                feats_all = feats_all - self.target_feat_shift_
            lda_zs_proba = self.src_feat_lda_.predict_proba(feats_all)
            return w_nn * nn_proba + w_lda * lda_zs_proba

    def predict_proba(self, X):
        X_scaled = self._transform_scaler(X)
        raw_feats_np = self._extract_scaled_features(X_scaled)
        return self.predict_proba_from_raw_features(raw_feats_np, use_recentered_prior=False)