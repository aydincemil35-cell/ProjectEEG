"""Deterministic, torch-free stand-ins for the Part B wrappers (TEST USE ONLY).

FakeSimpleConv  tests.fake_dann.FakeDANN with another fixed projection (the EEG-SimpleConv path is the EEGNet-DANN path).
FakeTSM         SPD matrices from a fixed random projection of the trial covariance (20 x 20); everything after the
                matrices is the real Part B code: partb_spd statistics and tangent features, the frozen AdaptiveLDA head
                (as FakeDANN), fine_tune on features passed through as a 2-D input.
They test orchestration, causality and label use, not accuracy. install() replaces the classes in partb_models."""
import numpy as np
from sklearn.preprocessing import StandardScaler

from models import AdaptiveLDAClassifier
import partb_spd as spd
from fake_dann import FakeDANN


class FakeSimpleConv(FakeDANN):
    def _extract_scaled_features(self, X_scaled):
        rng = np.random.default_rng(4321 + X_scaled.shape[1])
        P = rng.normal(size=(12, X_scaled.shape[1]))
        Z = np.einsum("kc,nct->nkt", P, np.asarray(X_scaled, dtype=np.float64))
        return np.log(np.var(Z, axis=2) + 1e-6)


class FakeTSM(FakeDANN):
    P_DIM = 20

    def _proj(self, n_ch):
        rng = np.random.default_rng(777 + n_ch)
        return rng.normal(size=(self.P_DIM, n_ch)) / np.sqrt(n_ch)

    def _extract_scaled_features(self, X_scaled):
        X_scaled = np.asarray(X_scaled)
        if X_scaled.ndim == 2:
            return X_scaled.astype(np.float64)
        raise RuntimeError("FakeTSM: features need domain statistics")

    def spd_matrices(self, X):
        X = np.asarray(X, dtype=np.float64)
        P = self._proj(X.shape[1])
        Xc = X - X.mean(axis=2, keepdims=True)
        C = Xc @ np.swapaxes(Xc, 1, 2) / (X.shape[2] - 1)
        Z = P @ C @ P.T
        tr = np.trace(Z, axis1=1, axis2=2) / self.P_DIM
        return Z + 1e-3 * tr[:, None, None] * np.eye(self.P_DIM)

    def nu_value(self):
        return 1.0

    def features(self, Z, Gih, s2):
        return spd.tangent_features(Z, Gih, s2, self.nu_value())

    def fit(self, X, y, groups=None):
        groups, y = np.asarray(groups), np.asarray(y)
        Z = self.spd_matrices(X)
        raw = np.empty((len(X), self.P_DIM * (self.P_DIM + 1) // 2))
        for g in np.unique(groups):
            m = groups == g
            G, s2 = spd.domain_stats(Z[m])
            raw[m] = self.features(Z[m], G, s2)
        self.cached_raw_src_feats_ = raw
        self.feat_scaler_ = StandardScaler().fit(raw)
        self.src_feat_lda_ = AdaptiveLDAClassifier(shrinkage=0.10).fit(self.feat_scaler_.transform(raw), y)
        self.train_loss_curve_ = [0.69, 0.6]
        self.loaded_from_cache_ = False
        return self


def install():
    import partb_models
    partb_models.SimpleConvWrapper = FakeSimpleConv
    partb_models.TSMNetWrapper = FakeTSM
