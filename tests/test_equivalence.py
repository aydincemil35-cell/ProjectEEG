"""v4.0 speed-ups must not change what is computed.

    python tests/test_equivalence.py      (needs numpy/scipy/sklearn; mne/torch can be the sandbox stubs)

1. Cholesky reuse in AdaptiveLDAClassifier == scipy.linalg.solve(assume_a="pos") as in v3.5 (bit-for-bit).
2. Inner-CV grid with ANOVA scores computed once == SelectKBest refitted for every k (v3.5 code path): identical
   choices and identical validation probabilities (v4.1: evaluation._tune_lda_head, used by the nested inner CV).
3. Batched 'swapped' donor probabilities == the v3.5 donor loop (to 1e-12, identical argmax).
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))


def _scipy_factor(A):
    return np.asarray(A, dtype=np.float64)


def _scipy_solve(A, b):
    from scipy.linalg import solve
    return solve(A, b, assume_a="pos")


def test_spd_solve_bitwise_equal_to_scipy_solve():
    import models
    from scipy.linalg import solve
    rng = np.random.default_rng(0)
    for n in (4, 16, 42, 110, 140):
        for _ in range(40):
            M = rng.normal(size=(n, n + 5))
            A = M @ M.T / n + 0.1 * np.eye(n)
            b1 = rng.normal(size=n)
            b2 = rng.normal(size=(n, 7))
            c = models.spd_factor(A)
            assert np.array_equal(models.spd_solve_with_factor(c, b1), solve(A, b1, assume_a="pos"))
            assert np.array_equal(models.spd_solve_with_factor(c, b2), solve(A, b2, assume_a="pos"))


def test_adaptive_lda_identical_to_v35_solves():
    """Runs fit/adapt_to_target twice: with the v4.0 factor reuse and with every solve replaced by scipy's
    solve(Sigma, rhs, assume_a='pos') (the v3.5 code). Coefficients must be identical."""
    import models
    rng = np.random.default_rng(1)
    Xs = rng.normal(size=(600, 40))
    ys = rng.integers(0, 2, 600)
    Xs[ys == 1] += 0.4
    Xt = rng.normal(size=(20, 40)) + 0.2
    yt = np.array([0, 1] * 10)
    Xt[yt == 1] += 0.4

    def run():
        base = models.AdaptiveLDAClassifier(shrinkage=0.08).fit(Xs, ys)
        ad = base.adapt_to_target(Xt, yt, target_weight=0.25)
        return base.coef_.copy(), base.intercept_, ad.coef_.copy(), ad.intercept_, ad.loo_reliability_

    new = run()
    orig_f, orig_s = models.spd_factor, models.spd_solve_with_factor
    try:
        models.spd_factor = _scipy_factor                       # "factor" = the matrix itself
        models.spd_solve_with_factor = _scipy_solve             # solve(Sigma, rhs) exactly as v3.5
        old = run()
    finally:
        models.spd_factor, models.spd_solve_with_factor = orig_f, orig_s
    assert np.array_equal(new[0], old[0]) and new[1] == old[1]
    assert np.array_equal(new[2], old[2]) and new[3] == old[3] and new[4] == old[4]


def _feature_fold(n_sub=30, n_trials=60, n_feat=231, seed=0):
    rng = np.random.default_rng(seed)
    X, y, g = [], [], []
    w = rng.normal(0, 1, size=n_feat) * (rng.uniform(size=n_feat) < 0.15)
    for s in range(n_sub):
        off = rng.normal(0, 0.5, size=n_feat)
        ys = np.array([0, 1] * (n_trials // 2))
        X.append(rng.normal(0, 1, size=(n_trials, n_feat)) + off + 0.35 * np.outer(2 * ys - 1, w))
        y.append(ys)
        g.append(np.full(n_trials, s + 1))
    return np.vstack(X), np.concatenate(y), np.concatenate(g)


def test_inner_cv_shared_anova_identical_to_v35():
    import evaluation
    from sklearn.feature_selection import SelectKBest, f_classif

    def v35_selector(k, scores, pvalues, X_fit, y_fit):
        return SelectKBest(f_classif, k=k).fit(X_fit, y_fit)

    for model_name, n_feat, seed in (("TS-LDA", 231, 1), ("FBCSP", 42, 2), ("TS-LDA", 90, 3)):
        X, y, g = _feature_fold(n_feat=n_feat, seed=seed)
        val_subs = evaluation.inner_validation_subjects(g, 42 + seed)
        src = ~np.isin(g, val_subs)
        val_feats = []
        for s in val_subs:
            idx = np.where(g == s)[0]
            Xt, yt, Xe, ye = evaluation.split_subject_trials(X[idx], y[idx])
            val_feats.append((s, Xt, yt, Xe, ye))
        a, pa = evaluation._tune_lda_head(model_name, X[src], y[src], val_feats)
        orig = evaluation._selector_from_scores
        try:
            evaluation._selector_from_scores = v35_selector
            b, pb = evaluation._tune_lda_head(model_name, X[src], y[src], val_feats)
        finally:
            evaluation._selector_from_scores = orig
        for key in ("k", "shrinkage", "target_ratio", "blend_alpha"):
            assert a[key] == b[key], (model_name, key, a[key], b[key])
        assert pa.keys() == pb.keys()
        for s in pa:
            for u, v in zip(pa[s], pb[s]):
                assert np.array_equal(np.asarray(u), np.asarray(v)), (model_name, s)


def test_swapped_probability_batched_matches_v35_loop():
    import models
    import evaluation
    rng = np.random.default_rng(5)
    d, n_eval, n_don = 110, 220, 20
    Xs = rng.normal(size=(2000, d))
    ys = rng.integers(0, 2, 2000)
    base = models.AdaptiveLDAClassifier(shrinkage=0.08).fit(Xs + 0.3 * ys[:, None], ys)
    donors = []
    for _ in range(n_don):
        Xt = rng.normal(size=(20, d))
        yt = np.array([0, 1] * 10)
        shift = base.compute_gated_recenter_shift(Xt, y_tune=yt, force_mode="full")
        donors.append((base.adapt_to_target(Xt - shift, yt, target_weight=0.25), shift))
    eval_f = rng.normal(size=(n_eval, d))
    zs_p = base.predict_proba(eval_f)
    for use_rec in (True, False):
        loop = []
        for d_clf, d_shift in donors:  # v3.5 loop
            ef = eval_f - d_shift
            prior = base.predict_proba(ef) if use_rec else zs_p
            loop.append(0.55 * prior + 0.45 * d_clf.predict_proba(ef))
        a = np.mean(loop, axis=0)
        b = evaluation.swapped_same_fold_proba(eval_f, base, donors, 0.45, use_rec, zs_p)
        assert np.max(np.abs(a - b)) < 1e-12, np.max(np.abs(a - b))
        assert np.array_equal(np.argmax(a, axis=1), np.argmax(b, axis=1))


if __name__ == "__main__":
    tests = [v for k_, v in sorted(globals().items()) if k_.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"[FAIL] {fn.__name__}: {type(exc).__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
