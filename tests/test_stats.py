"""Unit tests for code/stats.py. Runs under pytest or as a plain script:
    python tests/test_stats.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))

import stats as st  # noqa: E402


def _frozen_dl_meta():
    """The scalar v3.5 implementation (kept verbatim in stats.dersimonian_laird_meta)."""
    return st.dersimonian_laird_meta


def test_hksj_vectorized_matches_scalar_meta():
    dl = _frozen_dl_meta()
    rng = np.random.default_rng(0)
    for k in (2, 4, 5, 7):
        for _ in range(200):
            eff = rng.normal(0.8, 1.0, size=k)
            ses = np.abs(rng.normal(0.5, 0.3, size=k)) + 1e-3
            ref = dl(eff, ses)
            vec = st.hksj_meta_vectorized(eff, ses)
            for key in ("pooled", "ci_lo", "ci_hi", "p_val", "I2", "hksj_ci_lo", "hksj_ci_hi", "hksj_p_val"):
                assert abs(ref[key] - vec[key]) < 1e-10, (k, key, ref[key], vec[key])


def test_reml_closed_form_matches_dense_likelihood():
    rng = np.random.default_rng(1)
    groups = [rng.normal(1.0, 2.0, size=n) for n in (5, 9, 7, 12)]
    n = np.array([len(g) for g in groups], dtype=float)
    means = np.array([g.mean() for g in groups])
    ss = np.array([np.sum((g - g.mean()) ** 2) for g in groups])
    for _ in range(50):
        tau2 = float(rng.uniform(0.0, 3.0))
        s = rng.uniform(0.5, 6.0, size=len(groups))
        a = st._neg2_reml(tau2, s, n, means, ss)
        b = st.neg2_reml_dense(tau2, s, groups)
        assert abs(a - b) < 1e-8 * max(1.0, abs(b)), (a, b)


def test_reml_gradient_matches_finite_differences():
    rng = np.random.default_rng(2)
    groups = [rng.normal(0.0, 3.0, size=n) for n in (6, 11, 8)]
    n = np.array([len(g) for g in groups], dtype=float)
    means = np.array([g.mean() for g in groups])
    ss = np.array([np.sum((g - g.mean()) ** 2) for g in groups])
    tau2, s = 0.7, np.array([2.0, 5.0, 3.0])
    g_tau, g_s = st._grad_neg2_reml(tau2, s, n, means, ss)
    h = 1e-6
    num_tau = (st._neg2_reml(tau2 + h, s, n, means, ss) - st._neg2_reml(tau2 - h, s, n, means, ss)) / (2 * h)
    assert abs(num_tau - g_tau) < 1e-5, (num_tau, g_tau)
    for i in range(3):
        e = np.zeros(3)
        e[i] = h
        num = (st._neg2_reml(tau2, s + e, n, means, ss) - st._neg2_reml(tau2, s - e, n, means, ss)) / (2 * h)
        assert abs(num - g_s[i]) < 1e-5, (i, num, g_s[i])


def test_reml_optimum_matches_bruteforce_dense_optimisation():
    from scipy import optimize
    rng = np.random.default_rng(3)
    u = rng.normal(0.0, 1.5, size=4)
    groups = [u[i] + rng.normal(0.0, 1.0 + 0.5 * i, size=n) for i, n in enumerate((8, 10, 6, 12))]
    fit = st.fit_random_intercept_reml(groups, heteroscedastic=True)

    def obj(phi):
        return st.neg2_reml_dense(float(np.exp(phi[0])), np.exp(phi[1:]), groups)

    x0 = np.log(np.concatenate([[1.0], [np.var(g, ddof=1) for g in groups]]))
    brute = optimize.minimize(obj, x0, method="Nelder-Mead", options={"maxiter": 40000, "xatol": 1e-10, "fatol": 1e-12})
    if fit.tau2_at_boundary:
        assert np.exp(brute.x[0]) < 1e-3
    else:
        assert abs(np.log(fit.tau2) - brute.x[0]) < 1e-3, (fit.tau2, np.exp(brute.x[0]))
        assert np.allclose(np.log(fit.sigma2), brute.x[1:], atol=1e-3)
    # the closed-form objective at our optimum must not be worse than the brute-force optimum
    n_tot = sum(len(g) for g in groups)
    ours = st.neg2_reml_dense(fit.tau2, fit.sigma2, groups)
    assert ours <= brute.fun + 1e-6, (ours, brute.fun, n_tot)


def test_balanced_large_n_satterthwaite_df_is_k_minus_1():
    rng = np.random.default_rng(4)
    k, n_i = 5, 4000
    u = np.array([-1.5, -0.4, 0.3, 0.9, 1.8])
    groups = [u[i] + rng.normal(0.0, 1.0, size=n_i) for i in range(k)]
    fit = st.fit_random_intercept_reml(groups, heteroscedastic=True)
    assert not fit.tau2_at_boundary
    assert abs(fit.beta - np.mean([g.mean() for g in groups])) < 1e-3  # GLS weights differ slightly (hetero sigma_i)
    assert abs(fit.df_satterthwaite - (k - 1)) < 0.15, fit.df_satterthwaite


def test_boundary_fit_gives_large_df_and_fixed_effect_se():
    rng = np.random.default_rng(5)
    groups = [rng.normal(0.0, 2.0, size=n) for n in (40, 60, 50, 45, 55)]
    # force homogeneous group means so that tau2_hat = 0 for sure
    groups = [g - g.mean() + 0.1 for g in groups]
    fit = st.fit_random_intercept_reml(groups, heteroscedastic=True)
    assert fit.tau2_at_boundary
    assert fit.df_satterthwaite > 100
    v = np.array([np.var(g, ddof=1) / len(g) for g in groups])
    # with tau2 = 0 the GLS variance is the inverse-variance (fixed-effect) variance, up to the REML
    # sigma_i^2 = SS_i / (n_i - 1) correction
    assert abs(fit.se - np.sqrt(1.0 / np.sum(1.0 / v))) / fit.se < 0.05


def test_holm_matches_v35_holm():
    holm_bonferroni_adjust = st.holm_bonferroni_adjust
    rng = np.random.default_rng(6)
    for _ in range(200):
        p = rng.uniform(0, 0.3, size=5).tolist()
        assert np.allclose(st.holm_adjust(p), holm_bonferroni_adjust(p), atol=0, rtol=0)


def test_serial_gatekeeping_closes_gate():
    out = st.serial_gatekeeping_holm({"A": 0.01, "B": 0.02, "C": 0.20}, {"D": 0.001, "E": 0.002})
    assert out["D"]["tested"] is False and out["E"]["adj_p"] == 1.0
    out2 = st.serial_gatekeeping_holm({"A": 0.01, "B": 0.02, "C": 0.03}, {"D": 0.001, "E": 0.040})
    assert out2["D"]["tested"] is True and abs(out2["E"]["adj_p"] - 0.040) < 1e-12


def test_stepdown_minp_limits():
    rng = np.random.default_rng(7)
    B, m = 50000, 4
    # independent uniform nulls -> step-down minP ~ step-down Sidak
    p_null = rng.uniform(size=(B, m))
    p_obs = np.array([0.004, 0.02, 0.03, 0.5])
    adj = st.stepdown_minp_adjust(p_obs, p_null)
    sidak = [1 - (1 - 0.004) ** 4, 1 - (1 - 0.02) ** 3, 1 - (1 - 0.03) ** 2, 0.5]
    sidak = np.maximum.accumulate(sidak)
    assert np.allclose(adj, sidak, atol=0.006), (adj, sidak)
    # perfectly correlated nulls -> no penalty at all
    col = rng.uniform(size=(B, 1))
    adj_c = st.stepdown_minp_adjust(p_obs, np.repeat(col, m, axis=1))
    assert np.allclose(adj_c, np.maximum.accumulate(np.sort(p_obs))[np.argsort(np.argsort(p_obs))], atol=0.006)


def test_uniformized_minp_never_below_raw_and_single_test_identity():
    rng = np.random.default_rng(8)
    B, m = 40000, 5
    z = rng.standard_normal((B, 1)) * 0.8 + rng.standard_normal((B, m)) * 0.6
    from scipy.stats import norm as _n
    # deliberately conservative margins (as with the truncated HKSJ): p = 2*sf(|z|/1.3)
    p_null = 2 * _n.sf(np.abs(z) / 1.3)
    U = st.uniformize_margins(p_null)
    assert np.allclose(U.mean(axis=0), 0.5, atol=0.01)
    p_obs = np.array([0.003, 0.012, 0.04, 0.2, 0.6])
    adj = st.stepdown_minp_adjust(p_obs, U)
    assert np.all(adj >= p_obs - 0.004), (adj, p_obs)
    holm = np.array(st.holm_adjust(p_obs.tolist()))
    assert np.all(adj <= holm + 0.004), (adj, holm)
    single = st.stepdown_minp_adjust(p_obs[:1], U[:, :1])
    assert abs(single[0] - p_obs[0]) < 0.002


def test_brier_softmax_weights():
    w = st.brier_softmax_weights({"a": 0.20, "b": 0.22, "c": 0.30}, tau=0.10, invalid_threshold=0.25)
    assert w["c"] == 0.0 and abs(w["a"] + w["b"] - 1.0) < 1e-12 and w["a"] > w["b"]
    assert abs(w["a"] / w["b"] - np.exp(0.02 / 0.10)) < 1e-9
    u = st.brier_softmax_weights({"a": 0.3, "b": 0.4}, invalid_threshold=0.25)
    assert u == {"a": 0.5, "b": 0.5}


def test_qprofile_tau2_ci_roots():
    from scipy.stats import chi2
    rng = np.random.default_rng(9)
    y = rng.normal(0, 1.0, size=6)
    se = np.full(6, 0.4)
    lo, hi = st.qprofile_tau2_ci(y, se)
    assert 0.0 <= lo <= hi
    w = 1.0 / (se ** 2 + hi)
    th = np.sum(w * y) / np.sum(w)
    q = np.sum(w * (y - th) ** 2)
    assert abs(q - chi2.ppf(0.025, 5)) < 1e-6
    lo0, hi0 = st.qprofile_tau2_ci(np.zeros(5), np.full(5, 0.5))
    assert lo0 == 0.0 and hi0 == 0.0


def test_discordant_null_matches_monte_carlo():
    rng = np.random.default_rng(11)
    for n0, n1, d0, d1 in ((12, 10, 3, 2), (60, 60, 9, 7), (11, 11, 0, 4), (40, 35, 12, 15)):
        exact = st.discordant_null_loss_probability(n0, n1, d0, d1, -2.0)
        u0 = rng.binomial(d0, 0.5, size=400000)
        u1 = rng.binomial(d1, 0.5, size=400000)
        delta = 100.0 * (0.5 * (2 * u0 - d0) / n0 + 0.5 * (2 * u1 - d1) / n1)
        mc = float(np.mean(delta < -2.0))
        assert abs(exact - mc) < 0.004, (n0, n1, d0, d1, exact, mc)
    assert st.discordant_null_loss_probability(20, 20, 0, 0) == 0.0


def test_stratified_bootstrap_point_and_coverage():
    v = np.r_[np.full(10, 1.0), np.full(30, 3.0)]
    s = np.r_[["a"] * 10, ["b"] * 30]
    m, lo, hi = st.stratified_bootstrap_ci(v, s, 500, 1, weights="n")
    assert abs(m - 2.5) < 1e-12 and lo == hi == 2.5
    m2, _, _ = st.stratified_bootstrap_ci(v, s, 500, 1, weights="equal")
    assert abs(m2 - 2.0) < 1e-12


def test_expected_info_df_balanced_homoscedastic_is_exactly_k_minus_1():
    """Balanced design, common sigma: REML = ANOVA estimators and Var(MSB) = 2 E[MSB]^2 / (k-1), so the
    expected-information Satterthwaite df equals k - 1 exactly (any n)."""
    rng = np.random.default_rng(11)
    for k, n_i in ((3, 12), (5, 20), (7, 9)):
        u = rng.normal(0.0, 2.0, size=k)
        groups = [u[i] + rng.normal(0.0, 1.0, size=n_i) for i in range(k)]
        fit = st.fit_random_intercept_reml(groups, heteroscedastic=False)
        if fit.tau2_at_boundary:
            continue
        assert abs(fit.df_satterthwaite - (k - 1)) < 1e-4, (k, n_i, fit.df_satterthwaite)


def test_expected_info_df_is_stable_where_observed_info_collapses():
    """The v4.1 Core-5 FBCSP configuration (dataset means and SDs of v4.1): the observed-information df falls below 1,
    the expected-information df stays near k - 2 .. k - 1."""
    rng = np.random.default_rng(3)
    spec = [(109, 0.46, 5.49), (9, 3.49, 3.18), (52, 1.42, 2.19), (87, 1.07, 2.89), (54, 2.41, 5.31)]
    groups = []
    for n, m, sd in spec:
        g = rng.normal(0.0, 1.0, size=n)
        groups.append((g - g.mean()) / g.std(ddof=1) * sd + m)
    fit = st.fit_random_intercept_reml(groups, heteroscedastic=True)
    assert not fit.tau2_at_boundary
    assert fit.df_satterthwaite_observed < 1.5, fit.df_satterthwaite_observed
    assert 2.0 < fit.df_satterthwaite < 4.0, fit.df_satterthwaite
    assert fit.ci_lo > 0.0 and fit.ci_hi < 3.0


def test_signflip_matches_exact_enumeration():
    import itertools
    rng = np.random.default_rng(8)
    groups = [rng.normal(0.8, 2.0, size=5), rng.normal(0.2, 1.0, size=6)]
    x = np.concatenate(groups)
    for weights in ("dataset", "subject"):
        if weights == "dataset":
            w = np.r_[np.full(5, 1 / 10), np.full(6, 1 / 12)]
        else:
            w = np.full(11, 1 / 11)
        T = float(np.sum(w * x))
        allT = np.array([np.sum(np.array(sg) * w * x) for sg in itertools.product((-1.0, 1.0), repeat=11)])
        exact = float(np.mean(allT >= T - 1e-12))
        exact2 = float(np.mean(np.abs(allT) >= abs(T) - 1e-12))
        r = st.signflip_test(groups, weights=weights, n_flips=200000, seed=5)
        assert abs(r["T"] - T) < 1e-12
        assert abs(r["p_one_sided"] - exact) < 0.004, (weights, r["p_one_sided"], exact)
        assert abs(r["p_two_sided"] - exact2) < 0.005, (weights, r["p_two_sided"], exact2)
        wm = st.weighted_dataset_mean(groups, weights=weights)
        assert abs(wm["estimate"] - T) < 1e-12


def test_signflip_type1_error_under_symmetric_null():
    rng = np.random.default_rng(21)
    rej = 0
    n_rep = 400
    for i in range(n_rep):
        groups = [rng.standard_t(4, size=n) * s for n, s in ((10, 3.0), (16, 2.0), (40, 4.0))]
        rej += st.signflip_test(groups, "dataset", n_flips=1000, seed=i)["p_one_sided"] <= 0.025
    assert rej / n_rep < 0.025 + 3 * np.sqrt(0.025 * 0.975 / n_rep), rej / n_rep


def test_fixed_sequence_rule():
    assert st.fixed_sequence([0.01, 0.02, 0.2, 0.001], 0.025) == ["rejected", "rejected", "not rejected",
                                                                  "not tested (sequence stopped earlier)"]
    assert st.fixed_sequence([0.03, 0.001], 0.025) == ["not rejected", "not tested (sequence stopped earlier)"]
    assert st.fixed_sequence([0.025], 0.025) == ["rejected"]
    assert st.fixed_sequence([float("nan"), 0.0], 0.025)[0] == "not rejected"


def test_weighted_dataset_mean_se():
    groups = [np.array([1.0, 2.0, 3.0, 4.0]), np.array([0.0, 2.0])]
    wm = st.weighted_dataset_mean(groups, "dataset")
    assert abs(wm["estimate"] - (2.5 + 1.0) / 2) < 1e-12
    se = np.sqrt((np.var(groups[0], ddof=1) / 4 + np.var(groups[1], ddof=1) / 2) / 4)
    assert abs(wm["se"] - se) < 1e-12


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
