"""Control-flow test of the EEGNet weight cache in models.TorchClassifierWrapper.fit (no real torch needed).

torch is replaced by a tiny fake whose 'RNG state' is a counter, and EEGNetDANN / the training loop by
deterministic stand-ins that consume that RNG. The test checks that
  * a second fit with identical inputs and RNG state is served from the cache, returns identical weights
    and leaves the RNG in exactly the state the real training would have left it in;
  * any change of RNG state, data or relevant CONFIG entry is a cache miss;
  * --no-model-cache (RUNTIME['model_cache'] = False) never reads or writes the cache.
It does not test EEGNet numerics (needs real torch)."""
import os
import sys
import pickle
import shutil
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))

import torch  # noqa: E402  (sandbox stub or real torch; the needed functions are patched below)

_RNG = {"c": 0}


class _State:
    def __init__(self, c):
        self.c = int(c)

    def numpy(self):
        return np.array([self.c], dtype=np.int64)


class _Param:
    def __init__(self, arr):
        self.arr = np.asarray(arr, dtype=np.float64)
        self.requires_grad = True

    @property
    def shape(self):
        return self.arr.shape

    def detach(self):
        return self

    def clone(self):
        return _Param(self.arr.copy())

    def cpu(self):
        return self


class _Linear:
    def __init__(self, w, b):
        self.weight, self.bias = _Param(w), _Param(b)


class FakeNet:
    def __init__(self, in_channels, num_classes=2, num_domains=2):
        _RNG["c"] += 1                                   # weight initialisation consumes the RNG
        r = np.random.RandomState(_RNG["c"])
        self.fc_class = _Linear(r.normal(size=(2, 4)), r.normal(size=2))

    def to(self, device):
        return self

    def parameters(self):
        return [self.fc_class.weight, self.fc_class.bias]

    def eval(self):
        return self

    def state_dict(self):
        return {"w": _Param(self.fc_class.weight.arr.copy()), "b": _Param(self.fc_class.bias.arr.copy())}

    def load_state_dict(self, sd, strict=True):
        self.fc_class.weight.arr = sd["w"].arr.copy()
        self.fc_class.bias.arr = sd["b"].arr.copy()


def fake_train_loop(self, X_scaled, y, groups, num_epochs, active_lr, is_finetune=False):
    for _ in range(3):                                   # three 'batches', each draws from the RNG
        _RNG["c"] += 7
        r = np.random.RandomState(_RNG["c"])
        self.model.fc_class.weight.arr += 0.01 * r.normal(size=(2, 4)) + 1e-3 * float(np.mean(X_scaled))
    return [1.0, 0.8, 0.7][:max(1, int(num_epochs))]


def fake_features(self, X_scaled):
    X = np.asarray(X_scaled, dtype=np.float64)
    return np.stack([X.mean(axis=(1, 2)), X.std(axis=(1, 2)), X[:, 0].mean(axis=1), X[:, -1].std(axis=1)], axis=1)


def install_fakes():
    import models
    torch.get_rng_state = lambda: _State(_RNG["c"])
    torch.set_rng_state = lambda s: _RNG.__setitem__("c", int(s.c))
    torch.manual_seed = lambda s: _RNG.__setitem__("c", int(s))
    torch.get_num_threads = lambda: 4
    torch.set_num_threads = lambda n: None

    def _save(obj, path):
        with open(path, "wb") as fh:
            pickle.dump(obj, fh)

    def _load(path, map_location=None, weights_only=False):
        with open(path, "rb") as fh:
            return pickle.load(fh)
    torch.save, torch.load = _save, _load
    models.EEGNetDANN = FakeNet
    models.TorchClassifierWrapper._train_loop = fake_train_loop
    models.TorchClassifierWrapper._extract_scaled_features = fake_features
    return models


def test_weight_cache_hits_misses_and_rng():
    import config
    models = install_fakes()
    tmp = tempfile.mkdtemp(prefix="v4_cache_test_")
    config.PATHS["model_cache"] = tmp
    config.RUNTIME["model_cache"] = True
    rng = np.random.default_rng(0)
    X = rng.normal(size=(60, 5, 32)).astype(np.float32)
    y = np.array([0, 1] * 30)
    g = np.repeat(np.arange(6), 10)
    stats = models.MODEL_CACHE_STATS
    try:
        _RNG["c"] = 42
        a = models.TorchClassifierWrapper(use_dann=True).fit(X, y, groups=g)
        rng_after_train = _RNG["c"]
        assert stats["trained"] == 1 and stats["hits"] == 0 and not a.loaded_from_cache_
        assert len(os.listdir(tmp)) == 1

        _RNG["c"] = 42
        b = models.TorchClassifierWrapper(use_dann=True).fit(X, y, groups=g)
        assert b.loaded_from_cache_ and stats["hits"] == 1 and stats["trained"] == 1
        assert np.array_equal(a.model.fc_class.weight.arr, b.model.fc_class.weight.arr)
        assert np.array_equal(a.model.fc_class.bias.arr, b.model.fc_class.bias.arr)
        assert _RNG["c"] == rng_after_train, "RNG state after a cache hit must equal the state after training"
        assert np.array_equal(a.src_feat_lda_.coef_, b.src_feat_lda_.coef_)
        assert a.train_loss_curve_ == b.train_loss_curve_ and len(a.train_loss_curve_) > 0, "loss curve must be cached too"

        _RNG["c"] = 43                                    # different seed -> miss
        models.TorchClassifierWrapper(use_dann=True).fit(X, y, groups=g)
        assert stats["trained"] == 2
        _RNG["c"] = 42                                    # different data -> miss
        X2 = X.copy()
        X2[0, 0, 0] += 1.0
        models.TorchClassifierWrapper(use_dann=True).fit(X2, y, groups=g)
        assert stats["trained"] == 3
        _RNG["c"] = 42                                    # different ablation switch -> miss
        config.CONFIG["ABLATION"]["use_multiscale_cnn"] = False
        try:
            models.TorchClassifierWrapper(use_dann=True).fit(X, y, groups=g)
        finally:
            config.CONFIG["ABLATION"]["use_multiscale_cnn"] = True
        assert stats["trained"] == 4
        _RNG["c"] = 42                                    # no DANN (no domain labels) -> different key
        models.TorchClassifierWrapper(use_dann=False).fit(X, y, groups=g)
        assert stats["trained"] == 5

        n_files = len(os.listdir(tmp))
        config.RUNTIME["model_cache"] = False             # disabled: always trains, never writes
        _RNG["c"] = 42
        c = models.TorchClassifierWrapper(use_dann=True).fit(X, y, groups=g)
        assert stats["trained"] == 6 and not c.loaded_from_cache_ and len(os.listdir(tmp)) == n_files
        assert np.array_equal(a.model.fc_class.weight.arr, c.model.fc_class.weight.arr)
    finally:
        config.RUNTIME["model_cache"] = True
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_weight_cache_hits_misses_and_rng()
    print("[PASS] test_weight_cache_hits_misses_and_rng")
