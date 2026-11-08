"""v4.3.1: probability clip before log_loss (evaluation._clip_proba) and the master-ensemble mix patch (ensemble.mix).

    python tests/test_probability_clip.py

1. A probability of 1.0000000119208867 (the value that stopped 5 Dreyer2023 folds in v4.3.0) no longer raises in
   _composite or in optimize_ensemble_weights_inner_cv; without the clip, scikit-learn >= 1.7 raises.
2. In-range probabilities (float32 and float64) pass through _clip_proba unchanged (same values, same dtype), and
   _composite gives exactly the v4.1 value, so every score v4.1-v4.3 computed is unchanged.
3. evaluation.py with the clip undone hashes to the v4.1 value; any other change to the file is detected.
4. ensemble.mix (the user's v4.3.0 patch, kept verbatim): output in [0, 1] and rows sum to 1.
"""
import os
import sys
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
import config  # noqa: E402

import numpy as np  # noqa: E402
from sklearn.metrics import balanced_accuracy_score, log_loss  # noqa: E402


def _v41_composite(y_true, proba):
    return balanced_accuracy_score(y_true, np.argmax(proba, axis=1)) - 0.05 * log_loss(y_true, proba, labels=[0, 1])


def _probas(rng, n, dtype):
    p1 = rng.uniform(0.0, 1.0, n)
    return np.column_stack([1.0 - p1, p1]).astype(dtype)


def test_value_above_one():
    import evaluation as ev
    y = np.array([0, 1, 1, 0, 1, 0])
    p = np.array([[0.9, 0.1], [0.2, 0.8], [0.0, 1.0000000119208867], [0.6, 0.4], [0.3, 0.7], [0.55, 0.45]])
    assert p[2, 1] > 1.0
    try:
        log_loss(y, p, labels=[0, 1])
        print(" scikit-learn accepts y_prob > 1 in this version (the v4.3.0 error came from scikit-learn 1.7.x)")
    except ValueError as e:
        print(f" without the clip: ValueError ({str(e)[:70]}...)")
    score = ev._composite(y, p)
    assert np.isfinite(score)
    rng = np.random.default_rng(3)
    val = {}
    for m in ("FBCSP", "EEGNet-DANN", config.M_TS):
        val[m] = {}
        for s in range(5):
            ys = rng.integers(0, 2, 20)
            ys[:2] = [0, 1]
            pp = _probas(rng, 20, np.float64)
            if m == "EEGNet-DANN":
                pp[0] = [0.0, 1.0000000119208867]
            val[m][s] = (pp, pp, ys)
    dual, tri = ev.optimize_ensemble_weights_inner_cv(val)
    assert abs(sum(dual) - 1.0) < 1e-9 and abs(sum(tri) - 1.0) < 1e-9
    print(f" with the clip: _composite {score:.4f}; inner ensemble weights {dual}, {tri}")


def test_in_range_unchanged():
    import evaluation as ev
    rng = np.random.default_rng(7)
    for dtype in (np.float32, np.float64):
        for _ in range(200):
            n = int(rng.integers(4, 60))
            p = _probas(rng, n, dtype)
            p[0] = [1.0, 0.0]
            p[1] = [0.0, 1.0]
            y = rng.integers(0, 2, n)
            y[:2] = [0, 1]
            c = ev._clip_proba(p)
            assert c.dtype == p.dtype and np.array_equal(c, p)
            assert ev._composite(y, p) == _v41_composite(y, p)
    print(" in-range float32 / float64 probabilities: _clip_proba unchanged, _composite equals the v4.1 formula exactly")


def test_revert_hash():
    path = os.path.join(ROOT, "code", "evaluation.py")
    with open(path, "rb") as fh:
        text = fh.read().replace(b"\r\n", b"\n").decode("utf-8")
    now = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
    assert now == config.FROZEN_EVAL_V431, now
    assert config.evaluation_hash_without_v431_clip() == config.FROZEN_V41["evaluation.py"]
    assert config.evaluation_hash_without_v431_clip(text) == config.FROZEN_V41["evaluation.py"]
    changed = text.replace("- 0.05 * log_loss(y_true, proba", "- 0.06 * log_loss(y_true, proba", 1)
    assert changed != text and config.evaluation_hash_without_v431_clip(changed) != config.FROZEN_V41["evaluation.py"]
    print(f" evaluation.py {now} (4.3.1); with the clip undone {config.FROZEN_V41['evaluation.py']} (= v4.1); "
          "another change is detected")


def test_mix():
    import ensemble
    h = config.code_file_hashes(["ensemble.py"])["ensemble.py"]
    assert h == "4f573d21d4", h
    rng = np.random.default_rng(5)
    grid = ensemble.simplex_grid(0.1)
    for w in grid:
        ps = [_probas(rng, 30, np.float64) for _ in range(3)]
        ps[2][0] = [0.0, 1.0000000119208867]
        out = ensemble.mix(w, ps)
        assert out.min() >= 0.0 and out.max() <= 1.0
        assert np.allclose(out.sum(axis=1), 1.0, atol=1e-12)
    print(f" ensemble.py {h} (the user's v4.3.0 patch): mix output in [0, 1], rows sum to 1 ({len(grid)} grid points)")


if __name__ == "__main__":
    test_value_above_one()
    test_in_range_unchanged()
    test_revert_hash()
    test_mix()
    print("test_probability_clip: passed")
