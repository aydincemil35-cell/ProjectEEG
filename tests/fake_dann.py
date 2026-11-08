"""Deterministic, torch-free stand-in for models.TorchClassifierWrapper (TEST USE ONLY).

It exposes the attributes/methods that evaluation.fit_deep_model / deep_subject_probas use, with a classical
feature extractor (fixed random spatial projection + log-variance) and the AdaptiveLDAClassifier as 'deep-LDA
head'. It tests orchestration (nested inner validation, parallel workers, resume, statistics, report), not
EEGNet-DANN accuracy. install() replaces models.TorchClassifierWrapper (also used as worker init hook)."""
import copy

import numpy as np
from sklearn.preprocessing import StandardScaler

from models import AdaptiveLDAClassifier


class FakeDANN:
    def __init__(self, epochs=None, lr=None, ft_lr=None, batch_size=64, device="cpu", use_dann=True):
        self.use_dann = use_dann
        self.recenter_mode_ = "full"
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None
        self.loo_reliability_ = 0.60
        self.train_loss_curve_ = []
        self.head_cos_sim_ = np.nan

    def _transform_scaler(self, X):
        return np.asarray(X, dtype=np.float32)

    def _extract_scaled_features(self, X_scaled):
        rng = np.random.default_rng(1234 + X_scaled.shape[1] + (0 if self.use_dann else 7))
        P = rng.normal(size=(16, X_scaled.shape[1]))
        Z = np.einsum("kc,nct->nkt", P, np.asarray(X_scaled, dtype=np.float64))
        return np.log(np.var(Z, axis=2) + 1e-6)

    def fit(self, X, y, groups=None):
        self.in_channels_ = int(X.shape[1])
        self.n_train_trials_ = int(len(X))
        raw = self._extract_scaled_features(self._transform_scaler(X))
        self.cached_raw_src_feats_ = raw
        self.feat_scaler_ = StandardScaler().fit(raw)
        self.cached_src_feats_ = self.feat_scaler_.transform(raw)
        self.src_feat_lda_ = AdaptiveLDAClassifier(shrinkage=0.10).fit(self.cached_src_feats_, y)
        n = max(2, int(len(y) % 7) + 3)
        self.train_loss_curve_ = [0.70 * 0.9 ** k for k in range(n)]
        return self

    def get_state(self):
        return {"lda": copy.deepcopy(self.src_feat_lda_)}

    def set_state(self, state):
        self.src_feat_lda_ = copy.deepcopy(state["lda"])
        self.adapted_feat_lda_ = None
        self.target_feat_shift_ = None

    def fine_tune(self, X_tune, y_tune, target_ratio=None, ft_epochs=None, force_recenter_mode=None):
        f = self.feat_scaler_.transform(self._extract_scaled_features(self._transform_scaler(X_tune)))
        self.target_feat_shift_ = self.src_feat_lda_.compute_gated_recenter_shift(f, y_tune=y_tune, force_mode="full")
        self.adapted_feat_lda_ = self.src_feat_lda_.adapt_to_target(f - self.target_feat_shift_, y_tune,
                                                                    target_weight=0.25 if target_ratio is None else target_ratio)
        return self

    def predict_proba_from_raw_features(self, raw, use_recentered_prior=False, center_target_logits=False):
        f = self.feat_scaler_.transform(raw)
        if self.adapted_feat_lda_ is not None and not use_recentered_prior:
            return self.adapted_feat_lda_.predict_proba(f - self.target_feat_shift_)
        if use_recentered_prior and self.target_feat_shift_ is not None:
            f = f - self.target_feat_shift_
        return self.src_feat_lda_.predict_proba(f)

    def predict_proba(self, X):
        return self.predict_proba_from_raw_features(self._extract_scaled_features(self._transform_scaler(X)))


def install():
    """Replace the real EEGNet-DANN wrapper by FakeDANN (main process and worker processes)."""
    import models
    models.TorchClassifierWrapper = FakeDANN
