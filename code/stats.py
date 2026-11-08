"""
ProjectEEG v4.2 - statistics (pure numpy/scipy, no project state).

1. dersimonian_laird_meta / hksj_meta_vectorized : DerSimonian-Laird random effects with the modified
   Hartung-Knapp-Sidik-Jonkman CI (max(1, q), t with k-1 df). This is the PRIMARY analysis (Stage B-1).
2. holm_bonferroni_adjust, compute_bootstrap_ci  : unchanged from v3.5.
3. fit_random_intercept_reml : one-stage subject-level random-intercept model
       Delta_ij = beta + u_i + e_ij, u_i ~ N(0, tau^2), e_ij ~ N(0, sigma_i^2)
   fitted by REML with Satterthwaite df (sensitivity analysis, Stage B-3). v4.2: the df uses the expected
   (Fisher) information of the variance parameters; v4.1 used the observed information, which with 5 datasets
   and a flat REML likelihood gave df < 1 (then clipped to 1). The observed-information df is still reported.
4. pooled_subject_t, two_level_bootstrap : analyses that ignore or approximate dataset clustering;
   reported only to show how they behave in the null calibration (Stage B-3).
5. holm_adjust / serial_gatekeeping_holm / stepdown_minp_adjust : multiplicity sensitivity (Stage B-4).
6. simulate_null_calibration : type-I error / coverage of every method under beta = 0 on the fitted design.
7. discordant_null_loss_probability : exact sign-symmetric null for the ">2 pp loss" audit (Stage B-2).
8. prediction_interval : 95% random-effects prediction interval for the effect in a new dataset (v4.1, B-1).
9. signflip_test / fixed_sequence : the confirmatory test of v4.2 (subject-level sign-flip randomisation test of a
   weighted mean of dataset means) and the fixed-sequence procedure over the pre-ordered hypotheses.

All effects are in percentage points (pp).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Sequence

import numpy as np
from scipy import optimize
from scipy.stats import norm, t as student_t


# =============================================================================
# 1. Vectorized replica of the frozen DL + modified-HKSJ meta-analysis
# =============================================================================
def hksj_meta_vectorized(effects: np.ndarray, ses: np.ndarray) -> Dict[str, np.ndarray]:
    """Row-wise replica of train_eval.dersimonian_laird_meta for k >= 2.

    effects : (B, k) or (k,) array of dataset-level effects
    ses     : (B, k) or (k,) array of dataset-level standard errors
    Returns a dict of (B,) arrays (or scalars if 1-D input). The arithmetic follows the frozen
    implementation line by line (v floor 1e-6, DL tau^2, max(1, q) truncation, t_{k-1}).
    """
    y = np.atleast_2d(np.asarray(effects, dtype=np.float64))
    s = np.asarray(ses, dtype=np.float64)
    s = np.broadcast_to(np.atleast_2d(s), y.shape)
    squeeze = np.ndim(effects) == 1
    k = y.shape[1]
    if k < 2:
        raise ValueError("hksj_meta_vectorized requires k >= 2 (the frozen code special-cases k == 1)")
    v = np.maximum(s ** 2, 1e-6)
    w_fe = 1.0 / v
    sum_w = np.sum(w_fe, axis=1)
    theta_fe = np.sum(w_fe * y, axis=1) / sum_w
    Q = np.sum(w_fe * (y - theta_fe[:, None]) ** 2, axis=1)
    df = float(k - 1)
    c_denom = sum_w - np.sum(w_fe ** 2, axis=1) / sum_w
    tau2 = np.maximum(0.0, (Q - df) / np.maximum(c_denom, 1e-8))
    I2 = np.where(Q > df, np.maximum(0.0, ((Q - df) / np.maximum(Q, 1e-8)) * 100.0), 0.0)
    w_re = 1.0 / (v + tau2[:, None])
    sum_wre = np.sum(w_re, axis=1)
    theta_re = np.sum(w_re * y, axis=1) / sum_wre
    se_dl = np.sqrt(1.0 / sum_wre)
    p_dl = 2.0 * (1.0 - norm.cdf(np.abs(theta_re / np.maximum(se_dl, 1e-8))))
    q_hksj = np.sum(w_re * (y - theta_re[:, None]) ** 2, axis=1) / max(df, 1.0)
    se_hk = np.sqrt(np.maximum(1.0, q_hksj) / sum_wre)
    t_crit = float(student_t.ppf(0.975, df=df))
    t_stat = theta_re / np.maximum(se_hk, 1e-8)
    p_hk = 2.0 * (1.0 - student_t.cdf(np.abs(t_stat), df=df))
    out = {
        "pooled": theta_re,
        "se_dl": se_dl,
        "ci_lo": theta_re - 1.96 * se_dl,
        "ci_hi": theta_re + 1.96 * se_dl,
        "p_val": p_dl,
        "I2": I2,
        "tau2": tau2,
        "se_hk": se_hk,
        "t_hk": t_stat,
        "hksj_ci_lo": theta_re - t_crit * se_hk,
        "hksj_ci_hi": theta_re + t_crit * se_hk,
        "hksj_p_val": p_hk,
        "df": np.full(y.shape[0], df),
    }
    if squeeze:
        out = {key: float(val[0]) for key, val in out.items()}
    return out


# =============================================================================
# 2. One-stage IPD random-intercept model fitted by REML (+ Satterthwaite df)
# =============================================================================
@dataclass
class LMEResult:
    beta: float
    se: float
    df_satterthwaite: float
    ci_lo: float
    ci_hi: float
    p_satterthwaite: float
    ci_z_lo: float
    ci_z_hi: float
    p_z: float
    tau2: float
    sigma2: List[float]
    tau2_at_boundary: bool
    heteroscedastic: bool
    n_groups: int
    n_obs: int
    neg2_reml_loglik: float
    converged: bool
    df_satterthwaite_observed: float = float("nan")   # observed-information version (v4.1 method), not clipped
    df_method: str = "expected information"

    def as_dict(self) -> dict:
        return asdict(self)


def _group_summaries(groups_data: Sequence[np.ndarray]):
    n = np.array([len(g) for g in groups_data], dtype=np.float64)
    if np.any(n < 2):
        raise ValueError("every group needs >= 2 observations for a REML random-intercept fit")
    means = np.array([float(np.mean(g)) for g in groups_data])
    ss = np.array([float(np.sum((np.asarray(g, dtype=np.float64) - np.mean(g)) ** 2)) for g in groups_data])
    return n, means, ss


def _expand_sigma(log_s: np.ndarray, k: int, hetero: bool) -> np.ndarray:
    return np.exp(log_s) if hetero else np.full(k, float(np.exp(log_s[0])))


def _neg2_reml(tau2: float, s: np.ndarray, n: np.ndarray, means: np.ndarray, ss: np.ndarray) -> float:
    """-2 x REML log-likelihood (up to an additive constant) for the block-compound-symmetric model.

    Derivation (per group i, V_i = s_i I + tau2 J):
      log|V_i|            = (n_i - 1) log s_i + log(s_i + n_i tau2)
      1' V_i^-1 1         = 1 / c_i,  c_i = s_i / n_i + tau2
      r_i' V_i^-1 r_i     = SS_i / s_i + (ybar_i - beta)^2 / c_i
    Profiling beta (GLS) and adding the REML term log(sum_i 1/c_i) gives the expression below
    (the constant sum_i log n_i is dropped).
    """
    c = s / n + tau2
    w = 1.0 / c
    W = float(np.sum(w))
    beta = float(np.sum(w * means) / W)
    within = float(np.sum((n - 1.0) * np.log(s) + ss / s))
    between = float(np.sum(np.log(c) + (means - beta) ** 2 / c))
    return within + between + float(np.log(W))


def _grad_neg2_reml(tau2: float, s: np.ndarray, n: np.ndarray, means: np.ndarray, ss: np.ndarray):
    """Analytic gradient of _neg2_reml w.r.t. (tau2, s_1..s_k) (natural parameters).
    beta is profiled out, so by the envelope theorem it is treated as fixed."""
    c = s / n + tau2
    w = 1.0 / c
    W = float(np.sum(w))
    beta = float(np.sum(w * means) / W)
    e2 = (means - beta) ** 2
    common = w - e2 * w ** 2 - (w ** 2) / W  # d/dc_i of [log c_i + e_i^2 / c_i] + d/dc_i log W
    g_tau = float(np.sum(common))
    g_s = (n - 1.0) / s - ss / s ** 2 + common / n
    return g_tau, g_s


def _objective_factory(n, means, ss, hetero: bool, fixed_tau2: Optional[float]):
    k = len(n)

    def unpack(phi):
        if fixed_tau2 is None:
            tau2 = float(np.exp(phi[0]))
            log_s = phi[1:]
        else:
            tau2 = float(fixed_tau2)
            log_s = phi
        return tau2, _expand_sigma(log_s, k, hetero)

    def fun(phi):
        tau2, s = unpack(phi)
        return _neg2_reml(tau2, s, n, means, ss)

    def jac(phi):
        tau2, s = unpack(phi)
        g_tau, g_s = _grad_neg2_reml(tau2, s, n, means, ss)
        g_log_s = g_s * s  # chain rule for log parameters
        g_log_s = g_log_s if hetero else np.array([float(np.sum(g_log_s))])
        if fixed_tau2 is None:
            return np.concatenate([[g_tau * tau2], g_log_s])
        return g_log_s

    return fun, jac, unpack


def _numerical_hessian(jac, phi: np.ndarray, rel_step: float = 1e-5) -> np.ndarray:
    p = len(phi)
    H = np.empty((p, p), dtype=np.float64)
    for j in range(p):
        h = rel_step * max(1.0, abs(phi[j]))
        e = np.zeros(p)
        e[j] = h
        H[:, j] = (np.asarray(jac(phi + e)) - np.asarray(jac(phi - e))) / (2.0 * h)
    return 0.5 * (H + H.T)


def fit_random_intercept_reml(groups_data: Sequence[np.ndarray], heteroscedastic: bool = True,
                              alpha: float = 0.05) -> LMEResult:
    """REML fit of Delta_ij = beta + u_i + e_ij with a Satterthwaite df for the test of beta.

    Boundary handling follows the KKT condition: the model is first fitted with tau2 = 0; if the
    derivative of -2 l_R with respect to tau2 at that point is >= 0, tau2_hat = 0 is the constrained
    REML solution (a 'singular fit'); otherwise the interior optimum is located.
    """
    n, means, ss = _group_summaries(groups_data)
    k = len(n)
    s0 = np.maximum(ss / (n - 1.0), 1e-8)
    if not heteroscedastic:
        s0 = np.array([max(float(np.sum(ss) / np.sum(n - 1.0)), 1e-8)])
    log_s0 = np.log(s0)
    # Box constraints on log-parameters keep every trial point finite (no exp overflow / log(0)).
    s_bounds = [(float(ls) - np.log(1e6), float(ls) + np.log(1e6)) for ls in log_s0]
    scale_t = max(float(np.var(means, ddof=1)) if k > 1 else 0.0, float(np.mean(s0[0] / n if not heteroscedastic else s0 / n)), 1e-8)
    t_bounds = [(float(np.log(1e-10 * scale_t)), float(np.log(1e4 * scale_t)))]

    # (a) tau2 fixed at 0
    fun0, jac0, unpack0 = _objective_factory(n, means, ss, heteroscedastic, fixed_tau2=0.0)
    with np.errstate(all="ignore"):
        res0 = optimize.minimize(fun0, log_s0, jac=jac0, method="L-BFGS-B", bounds=s_bounds)
    _, s_at0 = unpack0(res0.x)
    g_tau_at0, _ = _grad_neg2_reml(0.0, s_at0, n, means, ss)
    boundary = g_tau_at0 >= 0.0

    if boundary:
        phi_hat = res0.x
        fun, jac, unpack = fun0, jac0, unpack0
        converged = bool(res0.success)
        tau2_hat, s_hat = 0.0, s_at0
    else:
        fun, jac, unpack = _objective_factory(n, means, ss, heteroscedastic, fixed_tau2=None)
        v0 = s_at0 / n
        tau_start = max(float(np.var(means, ddof=1) - np.mean(v0)), 0.05 * float(np.mean(v0)))
        best = None
        for t_start in (tau_start, 0.25 * tau_start, 4.0 * tau_start):
            x0 = np.concatenate([[np.clip(np.log(t_start), t_bounds[0][0], t_bounds[0][1])], res0.x])
            with np.errstate(all="ignore"):
                r = optimize.minimize(fun, x0, jac=jac, method="L-BFGS-B", bounds=t_bounds + s_bounds)
            if not np.isfinite(r.fun):
                continue
            if best is None or r.fun < best.fun:
                best = r
        if best is None:
            raise FloatingPointError("REML optimisation produced no finite solution")
        phi_hat = best.x
        converged = bool(best.success)
        tau2_hat, s_hat = unpack(phi_hat)
        if tau2_hat <= np.exp(t_bounds[0][0]) * 1.0001:
            # interior search collapsed onto the lower bound: treat as the boundary solution
            phi_hat, fun, jac, unpack = res0.x, fun0, jac0, unpack0
            tau2_hat, s_hat, boundary, converged = 0.0, s_at0, True, bool(res0.success)

    c = s_hat / n + tau2_hat
    W = float(np.sum(1.0 / c))
    beta = float(np.sum(means / c) / W)
    var_beta = 1.0 / W
    se = float(np.sqrt(var_beta))

    # Satterthwaite: nu = 2 Var(beta)^2 / (g' A g), A = asymptotic covariance of the variance parameters.
    # (a) v4.2 default: A from the expected (Fisher) information, closed form (see _expected_info_df).
    df_satt = _expected_info_df(n, s_hat, tau2_hat, boundary, heteroscedastic)
    # (b) v4.1 method, reported for transparency: A from the observed information (numerical Hessian of -2 l_R).
    try:
        H2 = _numerical_hessian(jac, np.asarray(phi_hat, dtype=np.float64))  # Hessian of -2 l_R
        try:
            A = 2.0 * np.linalg.inv(H2)
        except np.linalg.LinAlgError:
            A = 2.0 * np.linalg.pinv(H2)
        dvar_dc = (1.0 / W ** 2) / c ** 2           # d(1/W)/dc_i
        g_log_s = dvar_dc * (s_hat / n)              # d/dlog s_i  (dc_i/dlog s_i = s_i / n_i)
        g_log_s = g_log_s if heteroscedastic else np.array([float(np.sum(g_log_s))])
        g = g_log_s if boundary else np.concatenate([[float(np.sum(dvar_dc)) * tau2_hat], g_log_s])
        var_var = float(g @ A @ g)
        df_obs = float(2.0 * var_beta ** 2 / var_var) if var_var > 0 else float("inf")
    except Exception:
        df_obs = float("nan")
    df_satt = float(np.clip(df_satt, 1e-3, 1e6)) if np.isfinite(df_satt) else 1e6

    q = 1.0 - alpha / 2.0
    t_crit = float(student_t.ppf(q, df=df_satt))
    z_crit = float(norm.ppf(q))
    tval = beta / se if se > 0 else 0.0
    return LMEResult(
        beta=beta,
        se=se,
        df_satterthwaite=df_satt,
        ci_lo=beta - t_crit * se,
        ci_hi=beta + t_crit * se,
        p_satterthwaite=float(2.0 * student_t.sf(abs(tval), df=df_satt)),
        ci_z_lo=beta - z_crit * se,
        ci_z_hi=beta + z_crit * se,
        p_z=float(2.0 * norm.sf(abs(tval))),
        tau2=float(tau2_hat),
        sigma2=[float(x) for x in np.broadcast_to(s_hat, (k,))],
        tau2_at_boundary=bool(boundary),
        heteroscedastic=bool(heteroscedastic),
        n_groups=int(k),
        n_obs=int(np.sum(n)),
        neg2_reml_loglik=float(fun(phi_hat)),
        converged=converged,
        df_satterthwaite_observed=float(df_obs),
        df_method="expected information",
    )


def _expected_info_df(n, s_hat, tau2_hat, boundary, heteroscedastic):
    """Satterthwaite df for beta with the expected REML information of (tau2, sigma2_1..k).

    The REML likelihood of the random-intercept model factorises into a within-dataset part (SS_i / s_i ~ chi2 with
    n_i - 1 df) and the REML likelihood of the dataset means (ybar_i ~ N(beta, c_i), c_i = s_i / n_i + tau2). Its
    expected information is therefore I = I_within + I_between with
        I_within[s_i, s_i] = (n_i - 1) / (2 s_i^2)
        I_between[a, b]    = 1/2 d_a' (P o P) d_b,  P = diag(w) - w w' / sum(w),  w_i = 1 / c_i,
    where d_a = dc/d(theta_a) (a vector of ones for tau2, e_i / n_i for s_i) and o is the elementwise product.
    Var(beta_hat) = 1 / sum(w); its gradient is g = D (1 / (W^2 c^2)). nu = 2 Var^2 / (g' I^-1 g).
    At the boundary (tau2_hat = 0) tau2 is not a free parameter, as in the observed-information version."""
    n = np.asarray(n, dtype=np.float64)
    s_hat = np.asarray(np.broadcast_to(s_hat, n.shape), dtype=np.float64)
    k = len(n)
    c = s_hat / n + float(tau2_hat)
    w = 1.0 / c
    W = float(np.sum(w))
    P = np.diag(w) - np.outer(w, w) / W
    Q = P ** 2
    rows = [] if boundary else [np.ones(k)]
    if heteroscedastic:
        rows += [np.eye(k)[j] / n[j] for j in range(k)]
    else:
        rows.append(1.0 / n)
    D = np.array(rows)
    info = 0.5 * D @ Q @ D.T
    off = 0 if boundary else 1
    if heteroscedastic:
        for j in range(k):
            info[off + j, off + j] += (n[j] - 1.0) / (2.0 * s_hat[j] ** 2)
    else:
        info[off, off] += float(np.sum(n - 1.0)) / (2.0 * s_hat[0] ** 2)
    try:
        A = np.linalg.inv(info)
    except np.linalg.LinAlgError:
        A = np.linalg.pinv(info)
    var_beta = 1.0 / W
    g = D @ ((1.0 / W ** 2) / c ** 2)
    var_var = float(g @ A @ g)
    return float(2.0 * var_beta ** 2 / var_var) if var_var > 0 else float("inf")


def neg2_reml_dense(tau2: float, sigma2: Sequence[float], groups_data: Sequence[np.ndarray]) -> float:
    """Brute-force dense-matrix -2 REML log-likelihood (test oracle for _neg2_reml).
    Uses the same additive-constant convention (drops N log 2 pi, the - log|X'X|-type constants
    and sum_i log n_i)."""
    y = np.concatenate([np.asarray(g, dtype=np.float64) for g in groups_data])
    sizes = [len(g) for g in groups_data]
    N = len(y)
    V = np.zeros((N, N))
    start = 0
    for i, n_i in enumerate(sizes):
        sl = slice(start, start + n_i)
        V[sl, sl] = sigma2[i] * np.eye(n_i) + tau2 * np.ones((n_i, n_i))
        start += n_i
    Vinv = np.linalg.inv(V)
    X = np.ones((N, 1))
    XtVX = float((X.T @ Vinv @ X).item())
    beta = float((X.T @ Vinv @ y).item()) / XtVX
    r = y - beta
    _, logdet = np.linalg.slogdet(V)
    return float(logdet + r @ Vinv @ r + np.log(XtVX) - np.sum(np.log(sizes)))


def qprofile_tau2_ci(effects: Sequence[float], ses: Sequence[float], alpha: float = 0.05):
    """Q-profile confidence interval for tau^2 (Viechtbauer, 2007).
    Solves Q_gen(tau2) = sum_i (y_i - theta(tau2))^2 / (v_i + tau2) = chi2_{k-1} quantiles.
    Returns (lower, upper); a bound is 0 when the corresponding equation has no positive root."""
    from scipy.optimize import brentq
    from scipy.stats import chi2
    y = np.asarray(effects, dtype=np.float64)
    v = np.maximum(np.asarray(ses, dtype=np.float64) ** 2, 1e-12)
    k = len(y)

    def q_gen(t2):
        w = 1.0 / (v + t2)
        th = np.sum(w * y) / np.sum(w)
        return float(np.sum(w * (y - th) ** 2))

    def solve(target):
        if q_gen(0.0) <= target:
            return 0.0
        hi = max(1.0, 10.0 * float(np.var(y, ddof=1)))
        while q_gen(hi) > target:
            hi *= 10.0
        return float(brentq(lambda t2: q_gen(t2) - target, 0.0, hi, xtol=1e-12))

    upper = solve(float(chi2.ppf(alpha / 2.0, k - 1)))
    lower = solve(float(chi2.ppf(1.0 - alpha / 2.0, k - 1)))
    return lower, upper


# =============================================================================
# 3. Pooled subject-level t-test (the "df ~ N - 1" analysis; ignores dataset clustering)
# =============================================================================
def pooled_subject_t(groups_data: Sequence[np.ndarray], alpha: float = 0.05) -> Dict[str, float]:
    y = np.concatenate([np.asarray(g, dtype=np.float64) for g in groups_data])
    N = len(y)
    m = float(np.mean(y))
    se = float(np.std(y, ddof=1) / np.sqrt(N))
    df = float(N - 1)
    tc = float(student_t.ppf(1.0 - alpha / 2.0, df))
    return {
        "mean": m, "se": se, "df": df,
        "ci_lo": m - tc * se, "ci_hi": m + tc * se,
        "p": float(2.0 * student_t.sf(abs(m / se), df)) if se > 0 else 1.0,
    }


# =============================================================================
# 4. The proposal's two-level cluster bootstrap, re-implemented faithfully in numpy
# =============================================================================
def two_level_bootstrap(groups_data: Sequence[np.ndarray], beta_point: float, n_boot: int = 2000,
                               seed: int = 42) -> Dict[str, float]:
    """Mirrors compute_hierarchical_lme_inference() from the proposal:
      * resample k datasets with replacement, then subjects within each with replacement,
      * statistic = unweighted mean of the concatenated subjects (NOT the LME estimand),
      * percentile 95% CI,
      * p = 2 * mean(|boot - mean(boot)| >= |beta_point|), clipped to [1/n_boot, 1].
    The last line double-counts a two-sided tail proportion; it is kept as written so that its
    operating characteristics can be measured, not because it is correct."""
    rng = np.random.default_rng(seed)
    arrays = [np.asarray(g, dtype=np.float64) for g in groups_data]
    k = len(arrays)
    boot = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        picks = rng.integers(0, k, size=k)
        tot, cnt = 0.0, 0
        for d in picks:
            arr = arrays[d]
            idx = rng.integers(0, len(arr), size=len(arr))
            tot += float(np.sum(arr[idx]))
            cnt += len(arr)
        boot[b] = tot / cnt
    lo, hi = np.percentile(boot, [2.5, 97.5])
    p = float(np.mean(np.abs(boot - np.mean(boot)) >= abs(beta_point)) * 2.0)
    p = min(1.0, max(1.0 / n_boot, p))
    return {"ci_lo": float(lo), "ci_hi": float(hi), "p": p, "boot_mean": float(np.mean(boot))}


# =============================================================================
# 5. Multiplicity procedures
# =============================================================================
def holm_adjust(p_values: Sequence[float]) -> List[float]:
    """Step-down Holm; identical arithmetic to train_eval.holm_bonferroni_adjust."""
    p = np.asarray(p_values, dtype=np.float64)
    m = len(p)
    if m == 0:
        return []
    order = np.argsort(p)
    adjusted = np.zeros(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        p_adj = min(1.0, p[idx] * (m - rank))
        running_max = max(running_max, p_adj)
        adjusted[idx] = running_max
    return adjusted.tolist()


def serial_gatekeeping_holm(p_primary: Dict[str, float], p_secondary: Dict[str, float],
                            alpha: float = 0.05) -> Dict[str, Dict[str, object]]:
    """Valid serial gatekeeping (Westfall & Krishen, 2001): Holm within the primary family; the
    secondary family is tested (Holm, full alpha) ONLY if every primary hypothesis is rejected.
    If the gate stays closed, secondary hypotheses are reported as 'not tested' (adjusted p = 1).

    Note: the proposal's rule 'test the secondary family if the primary family rejects the global
    null' (i.e. if ANY primary is rejected) does not control the familywise error rate when some
    primary nulls are true, so it is deliberately not implemented here."""
    out: Dict[str, Dict[str, object]] = {}
    prim_names = list(p_primary.keys())
    prim_adj = holm_adjust([p_primary[n_] for n_ in prim_names])
    all_rejected = all(pa < alpha for pa in prim_adj)
    for name, pa in zip(prim_names, prim_adj):
        out[name] = {"family": "primary", "adj_p": float(pa), "tested": True}
    sec_names = list(p_secondary.keys())
    if all_rejected and sec_names:
        sec_adj = holm_adjust([p_secondary[n_] for n_ in sec_names])
        for name, pa in zip(sec_names, sec_adj):
            out[name] = {"family": "secondary", "adj_p": float(pa), "tested": True}
    else:
        for name in sec_names:
            out[name] = {"family": "secondary", "adj_p": 1.0, "tested": False}
    return out


def uniformize_margins(p_null: np.ndarray) -> np.ndarray:
    """Replaces each column of simulated null p-values by its empirical CDF value (mid-rank / B).

    Why: the frozen HKSJ test (with the max(1, q) truncation) is conservative, so its simulated null
    p-values are stochastically larger than Uniform(0,1). Feeding them directly into minP would
    silently 're-calibrate' each marginal test under a plug-in parametric model (anti-conservative if
    tau^2 is under-estimated, e.g. tau^2_hat = 0). Uniformizing keeps only the dependence structure
    (a Gaussian-model copula), so the adjustment can only remove the independence penalty:
    raw p <= minP-adjusted p <= Sidak/Holm step-down (up to Monte-Carlo error)."""
    p_null = np.asarray(p_null, dtype=np.float64)
    B = p_null.shape[0]
    ranks = np.argsort(np.argsort(p_null, axis=0, kind="mergesort"), axis=0, kind="mergesort").astype(np.float64)
    return (ranks + 0.5) / B


def stepdown_minp_adjust(p_obs: np.ndarray, p_null: np.ndarray) -> np.ndarray:
    """Westfall-Young step-down minP adjustment.
    p_obs  : (m,) observed marginal p-values
    p_null : (B, m) null p-values with Uniform(0,1) margins (see uniformize_margins) carrying the
             joint dependence of the m tests
    Returns (m,) adjusted p-values (monotone in the order of p_obs)."""
    p_obs = np.asarray(p_obs, dtype=np.float64)
    p_null = np.asarray(p_null, dtype=np.float64)
    order = np.argsort(p_obs)
    m = len(order)
    adj_sorted = np.empty(m, dtype=np.float64)
    for r in range(m):
        remaining = order[r:]
        min_null = np.min(p_null[:, remaining], axis=1)
        adj_sorted[r] = float(np.mean(min_null <= p_obs[order[r]]))
    adj_sorted = np.maximum.accumulate(adj_sorted)
    out = np.empty(m, dtype=np.float64)
    out[order] = np.minimum(adj_sorted, 1.0)
    return out


def simulate_correlated_hksj_null(within_cov: Sequence[np.ndarray], tau2: np.ndarray, between_corr: np.ndarray,
                                  ses_obs: np.ndarray, n_sim: int = 20000, seed: int = 42) -> np.ndarray:
    """Parametric draws of the joint null distribution of the m HKSJ p-values.

    within_cov[i] : (m, m) covariance of the dataset-i mean-Delta vector (S_i / n_i)
    tau2          : (m,) between-dataset variance per model (DL estimate)
    between_corr  : (m, m) between-dataset correlation (assumption; default = pooled within corr)
    ses_obs       : (k, m) dataset-level SEs used by the frozen meta-analysis (held fixed, as in the
                    frozen pipeline which treats them as known)
    Returns (n_sim, m) array of null HKSJ p-values."""
    rng = np.random.default_rng(seed)
    k = len(within_cov)
    m = len(tau2)
    D = np.diag(np.sqrt(np.maximum(tau2, 0.0)))
    B_cov = D @ between_corr @ D
    draws = np.empty((n_sim, k, m), dtype=np.float64)
    for i in range(k):
        cov_i = within_cov[i] + B_cov
        cov_i = 0.5 * (cov_i + cov_i.T) + 1e-12 * np.eye(m)
        L = np.linalg.cholesky(cov_i)
        draws[:, i, :] = rng.standard_normal((n_sim, m)) @ L.T
    p_null = np.empty((n_sim, m), dtype=np.float64)
    for j in range(m):
        res = hksj_meta_vectorized(draws[:, :, j], ses_obs[:, j])
        p_null[:, j] = res["hksj_p_val"]
    return p_null


def brier_score_binary(p1: np.ndarray, y: np.ndarray) -> float:
    """Brier score for a binary task given P(class 1)."""
    p1 = np.asarray(p1, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    return float(np.mean((p1 - y) ** 2))


def brier_softmax_weights(brier: Dict[str, float], tau: float = 0.10, invalid_threshold: float = 0.25,
                          all_invalid_fallback: str = "uniform") -> Dict[str, float]:
    """Calibration-reliability weights (proposal Section 2.3, made internally consistent):
      w_m proportional to exp(-BS_m / tau) over models with BS_m <= invalid_threshold, 0 otherwise.
    BS = 0.25 is the Brier score of the constant 0.5 forecaster, so a model at or below chance
    calibration gets zero weight. The proposal's text also mentions a floor w_min = 0.05, which
    contradicts zeroing; no floor is applied here. If every model is invalid, weights are uniform."""
    names = list(brier.keys())
    bs = np.array([float(brier[n_]) for n_ in names], dtype=np.float64)
    valid = bs <= invalid_threshold
    if not np.any(valid):
        if all_invalid_fallback != "uniform":
            raise ValueError("only the 'uniform' fallback is implemented")
        return {n_: 1.0 / len(names) for n_ in names}
    shifted = np.where(valid, bs - np.min(bs[valid]), np.inf)
    e = np.where(valid, np.exp(-shifted / float(tau)), 0.0)
    w = e / np.sum(e)
    return {n_: float(wi) for n_, wi in zip(names, w)}


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()
    return float(np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-8))


def paired_bootstrap_ci(values: Sequence[float], n_resamples: int = 5000, seed: int = 42):
    """Identical arithmetic to train_eval.compute_bootstrap_ci (RandomState, percentile 2.5/97.5)."""
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) < 2:
        m = float(np.mean(arr)) if len(arr) else 0.0
        return m, m, m
    rng = np.random.RandomState(seed)
    idx = rng.randint(0, len(arr), size=(n_resamples, len(arr)))
    means = np.mean(arr[idx], axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(np.mean(arr)), float(lo), float(hi)


# =============================================================================
# 6. Data-calibrated null simulation of every inference method
# =============================================================================
def simulate_null_calibration(n_per_group: Sequence[int], sigma_per_group: Sequence[float], tau2: float,
                              n_sim: int = 1000, n_boot: int = 300, seed: int = 2026,
                              alpha: float = 0.05, include_bootstrap: bool = True) -> Dict[str, Dict[str, float]]:
    """Simulates Delta_ij = u_i + e_ij (true beta = 0) and returns, for each method, the empirical
    type-I error, 95% CI coverage of 0 and mean CI width.

    Methods
      hksj              : dersimonian_laird_meta HKSJ branch (the pre-specified analysis)
      lme_satterthwaite : heteroscedastic REML LME, Satterthwaite df
      lme_z             : same estimate, Wald z (what the proposal's code reports with 1.96)
      pooled_subject_t  : all subjects pooled, df = N - 1 (the proposal's 'df ~ 280-360' claim)
      two_level_bootstrap: dataset-then-subject resampling bootstrap with its percentile p formula
    """
    rng = np.random.default_rng(seed)
    n_arr = np.asarray(n_per_group, dtype=int)
    sd_arr = np.asarray(sigma_per_group, dtype=np.float64)
    methods = ["hksj", "lme_satterthwaite", "lme_satterthwaite_observed_info", "lme_z", "pooled_subject_t"]
    if include_bootstrap:
        methods.append("two_level_bootstrap")
    rej = {m_: 0 for m_ in methods}
    cov_ = {m_: 0 for m_ in methods}
    width = {m_: [] for m_ in methods}
    dfs, dfs_obs = [], []
    boundary = 0
    for rep in range(n_sim):
        u = rng.normal(0.0, np.sqrt(max(tau2, 0.0)), size=len(n_arr))
        groups = [u[i] + rng.normal(0.0, sd_arr[i], size=n_arr[i]) for i in range(len(n_arr))]
        means = np.array([g.mean() for g in groups])
        ses = np.maximum(np.array([g.std(ddof=1) / np.sqrt(len(g)) for g in groups]), 1e-4)
        hk = hksj_meta_vectorized(means, ses)
        res = {
            "hksj": (hk["hksj_ci_lo"], hk["hksj_ci_hi"], hk["hksj_p_val"]),
        }
        lme = fit_random_intercept_reml(groups, heteroscedastic=True, alpha=alpha)
        dfs.append(lme.df_satterthwaite)
        boundary += int(lme.tau2_at_boundary)
        res["lme_satterthwaite"] = (lme.ci_lo, lme.ci_hi, lme.p_satterthwaite)
        d_obs = lme.df_satterthwaite_observed
        d_obs = float(np.clip(d_obs, 1.0, 1e6)) if np.isfinite(d_obs) else 1e6   # as in v4.1 (clipped at 1)
        dfs_obs.append(d_obs)
        tq = float(student_t.ppf(1.0 - alpha / 2.0, d_obs))
        res["lme_satterthwaite_observed_info"] = (lme.beta - tq * lme.se, lme.beta + tq * lme.se,
                                                  float(2.0 * student_t.sf(abs(lme.beta / lme.se), d_obs)) if lme.se > 0 else 1.0)
        res["lme_z"] = (lme.ci_z_lo, lme.ci_z_hi, lme.p_z)
        pt = pooled_subject_t(groups, alpha=alpha)
        res["pooled_subject_t"] = (pt["ci_lo"], pt["ci_hi"], pt["p"])
        if include_bootstrap:
            lme_h = fit_random_intercept_reml(groups, heteroscedastic=False, alpha=alpha)
            bs = two_level_bootstrap(groups, lme_h.beta, n_boot=n_boot, seed=int(rng.integers(1, 2**31 - 1)))
            res["two_level_bootstrap"] = (bs["ci_lo"], bs["ci_hi"], bs["p"])
        for m_ in methods:
            lo, hi, p = res[m_]
            rej[m_] += int(p < alpha)
            cov_[m_] += int(lo <= 0.0 <= hi)
            width[m_].append(hi - lo)
    out = {}
    for m_ in methods:
        out[m_] = {
            "type1_error": rej[m_] / n_sim,
            "ci_coverage": cov_[m_] / n_sim,
            "mean_ci_width": float(np.mean(width[m_])),
        }
    out["_meta"] = {
        "n_sim": float(n_sim),
        "median_satterthwaite_df": float(np.median(dfs)),
        "median_satterthwaite_df_observed_info": float(np.median(dfs_obs)),
        "tau2_boundary_rate": boundary / n_sim,
        "mc_se_at_0.05": float(np.sqrt(0.05 * 0.95 / n_sim)),
    }
    return out


# =============================================================================
# 7. v3.5 primitives (unchanged arithmetic)
# =============================================================================
def dersimonian_laird_meta(effects, ses):
    """DerSimonian-Laird random-effects meta-analysis with the modified HKSJ adjustment (unchanged from v3.5)."""
    y = np.asarray(effects, dtype=np.float64)
    v = np.maximum(np.asarray(ses, dtype=np.float64) ** 2, 1e-6)
    k = len(y)
    if k == 0:
        return {"pooled": 0.0, "ci_lo": 0.0, "ci_hi": 0.0, "p_val": 1.0, "I2": 0.0, "tau2": 0.0,
                "hksj_ci_lo": 0.0, "hksj_ci_hi": 0.0, "hksj_p_val": 1.0, "se_dl": np.nan, "se_hk": np.nan}
    if k == 1:
        se = float(np.sqrt(v[0]))
        ci_l, ci_h = float(y[0] - 1.96 * se), float(y[0] + 1.96 * se)
        p = float(2.0 * (1.0 - norm.cdf(abs(float(y[0] / max(se, 1e-8))))))
        return {"pooled": float(y[0]), "ci_lo": ci_l, "ci_hi": ci_h, "p_val": p, "I2": 0.0, "tau2": 0.0,
                "hksj_ci_lo": ci_l, "hksj_ci_hi": ci_h, "hksj_p_val": p, "se_dl": se, "se_hk": se}
    w_fe = 1.0 / v
    sum_w = float(np.sum(w_fe))
    theta_fe = float(np.sum(w_fe * y) / sum_w)
    Q = float(np.sum(w_fe * ((y - theta_fe) ** 2)))
    df = float(k - 1)
    c_denom = sum_w - float(np.sum(w_fe ** 2)) / sum_w
    tau2 = max(0.0, (Q - df) / max(c_denom, 1e-8))
    I2 = max(0.0, ((Q - df) / max(Q, 1e-8)) * 100.0) if Q > df else 0.0
    w_re = 1.0 / (v + tau2)
    sum_wre = float(np.sum(w_re))
    theta_re = float(np.sum(w_re * y) / sum_wre)
    se_dl = float(np.sqrt(1.0 / sum_wre))
    p_dl = float(2.0 * (1.0 - norm.cdf(abs(theta_re / max(se_dl, 1e-8)))))
    q_hksj = float(np.sum(w_re * ((y - theta_re) ** 2)) / max(df, 1.0))
    se_hk = float(np.sqrt(max(1.0, q_hksj) / sum_wre))
    t_crit = float(student_t.ppf(0.975, df=df))
    p_hk = float(2.0 * (1.0 - student_t.cdf(abs(theta_re / max(se_hk, 1e-8)), df=df)))
    return {
        "pooled": float(theta_re), "ci_lo": float(theta_re - 1.96 * se_dl), "ci_hi": float(theta_re + 1.96 * se_dl),
        "p_val": float(p_dl), "I2": float(I2), "tau2": float(tau2),
        "hksj_ci_lo": float(theta_re - t_crit * se_hk), "hksj_ci_hi": float(theta_re + t_crit * se_hk),
        "hksj_p_val": float(p_hk), "se_dl": float(se_dl), "se_hk": float(se_hk),
    }


def prediction_interval(pooled, se, tau2, k, level=0.95):
    """Random-effects prediction interval for the true effect in a new, similar dataset (Higgins, Thompson &
    Spiegelhalter 2009): pooled ± t_{k-2} * sqrt(tau² + SE²). Needs k >= 3 datasets; returns (nan, nan) otherwise."""
    k = int(k)
    if k < 3 or not np.isfinite(se) or not np.isfinite(pooled):
        return np.nan, np.nan
    half = float(student_t.ppf(0.5 + level / 2.0, df=k - 2)) * float(np.sqrt(max(float(tau2), 0.0) + float(se) ** 2))
    return float(pooled - half), float(pooled + half)


def holm_bonferroni_adjust(p_values):
    """Holm step-down adjustment (unchanged from v3.5)."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    adjusted = np.zeros(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        p_adj = min(1.0, p_values[idx] * (m - rank))
        running_max = max(running_max, p_adj)
        adjusted[idx] = running_max
    return adjusted.tolist()


def compute_bootstrap_ci(values, n_resamples=10000, seed=42):
    """Subject-level percentile bootstrap 95% CI of the mean (unchanged from v3.5)."""
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) < 2:
        m = float(np.mean(arr)) if len(arr) else 0.0
        return m, m, m
    rng = np.random.RandomState(seed)
    idx = rng.randint(0, len(arr), size=(n_resamples, len(arr)))
    means = np.mean(arr[idx], axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(np.mean(arr)), float(lo), float(hi)


def stratified_bootstrap_ci(values, strata, n_resamples=5000, seed=42, weights="n"):
    """Percentile CI of a pooled mean when subjects are resampled WITHIN their dataset (stratum).
    weights='n' -> pooled subject mean (strata weighted by size); 'equal' -> mean of stratum means."""
    v = np.asarray(values, dtype=np.float64)
    s = np.asarray(strata)
    labels = list(dict.fromkeys(s.tolist()))
    groups = [v[s == lab] for lab in labels]
    sizes = np.array([len(g) for g in groups], dtype=np.float64)
    w = sizes / sizes.sum() if weights == "n" else np.full(len(groups), 1.0 / len(groups))
    point = float(np.sum([wi * g.mean() for wi, g in zip(w, groups)]))
    rng = np.random.RandomState(seed)
    boot = np.zeros(n_resamples)
    for wi, g in zip(w, groups):
        if len(g) == 1:
            boot += wi * g[0]
            continue
        idx = rng.randint(0, len(g), size=(n_resamples, len(g)))
        boot += wi * g[idx].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return point, float(lo), float(hi)


# =============================================================================
# 8. Exact null for the ">2 pp loss" audit
# =============================================================================
def discordant_null_loss_probability(n0, n1, d0, d1, threshold_pp=-2.0):
    """P(Delta_BAcc < threshold) under a sign-symmetric null, conditional on the observed discordant trials.

    For binary predictions, a trial on which the zero-shot and fine-tuned predictions differ is correct
    under exactly one of them. Under the null 'fine-tuning neither helps nor hurts', each of the d_c
    discordant trials of class c is a gain or a loss with probability 1/2, independently. Then
        Delta_BAcc = 0.5 * (2 U0 - d0) / n0 + 0.5 * (2 U1 - d1) / n1 ,  U_c ~ Binomial(d_c, 1/2)
    (n_c = evaluation trials of class c). The probability is computed exactly by enumeration.
    This conditions on how many predictions changed, unlike v3.5, which assumed a fixed 4.5 % flip rate."""
    from scipy.stats import binom
    n0, n1, d0, d1 = int(n0), int(n1), int(d0), int(d1)
    if n0 <= 0 or n1 <= 0:
        return np.nan
    u0 = np.arange(d0 + 1)
    u1 = np.arange(d1 + 1)
    p0 = binom.pmf(u0, d0, 0.5)
    p1 = binom.pmf(u1, d1, 0.5)
    delta = 100.0 * (0.5 * (2 * u0[:, None] - d0) / n0 + 0.5 * (2 * u1[None, :] - d1) / n1)
    return float(np.sum(np.outer(p0, p1)[delta < threshold_pp - 1e-12]))


# =============================================================================
# 9. Confirmatory test of v4.2 (docs/CONFIRMATORY_PLAN.md)
# =============================================================================
def weighted_dataset_mean(groups_data: Sequence[np.ndarray], weights: str = "dataset") -> Dict[str, float]:
    """Weighted mean of the subject values with its conditional standard error (datasets fixed).

    weights = 'dataset': every dataset gets weight 1/K (the mean of the dataset means; primary in v4.2)
              'subject': every subject gets weight 1/N (the mean over all subjects; secondary)
    SE = sqrt(sum_k a_k^2 s_k^2 / n_k) with a_k the dataset weight and s_k the within-dataset SD; the 95% CI is
    T +- 1.96 SE (normal approximation, conditional on the datasets)."""
    arrays = [np.asarray(g, dtype=np.float64) for g in groups_data if len(g) > 0]
    K = len(arrays)
    if K == 0:
        return {"estimate": float("nan"), "se": float("nan"), "ci_lo": float("nan"), "ci_hi": float("nan"), "k": 0, "n": 0}
    n = np.array([len(a) for a in arrays], dtype=np.float64)
    if weights == "dataset":
        a = np.full(K, 1.0 / K)
    elif weights == "subject":
        a = n / n.sum()
    else:
        raise ValueError(f"unknown weights '{weights}'")
    means = np.array([a_.mean() for a_ in arrays])
    var_k = np.array([a_.var(ddof=1) if len(a_) > 1 else 0.0 for a_ in arrays])
    est = float(np.sum(a * means))
    se = float(np.sqrt(np.sum(a ** 2 * var_k / n)))
    return {"estimate": est, "se": se, "ci_lo": est - 1.959963984540054 * se, "ci_hi": est + 1.959963984540054 * se,
            "k": int(K), "n": int(n.sum())}


def signflip_test(groups_data: Sequence[np.ndarray], weights: str = "dataset", n_flips: int = 100000, seed: int = 0,
                  chunk: int = 4000) -> Dict[str, float]:
    """Subject-level sign-flip randomisation test of T = weighted mean of the dataset means (see weighted_dataset_mean).

    Null hypothesis: every subject's value is symmetric about 0 (calibration labels make no difference to that
    subject). Under it, each subject's sign is +/- with probability 1/2 independently; n_flips random sign vectors
    give the reference distribution. One-sided p (greater) = (1 + #{T* >= T}) / (n_flips + 1); two-sided uses |T|.
    The test is exact for the sharp null and conservative for the weaker null 'weighted mean of the subject
    effects <= 0' (the flip variance includes the squared subject effects). Datasets are treated as fixed."""
    arrays = [np.asarray(g, dtype=np.float64) for g in groups_data if len(g) > 0]
    K = len(arrays)
    if K == 0:
        return {"T": float("nan"), "p_one_sided": float("nan"), "p_two_sided": float("nan"), "n_flips": 0, "seed": int(seed)}
    x = np.concatenate(arrays)
    n = np.array([len(a) for a in arrays], dtype=np.float64)
    if weights == "dataset":
        w = np.concatenate([np.full(len(a), 1.0 / (K * len(a))) for a in arrays])
    elif weights == "subject":
        w = np.full(len(x), 1.0 / len(x))
    else:
        raise ValueError(f"unknown weights '{weights}'")
    wx = w * x
    T_obs = float(np.sum(wx))
    tol = 1e-12 * max(1.0, float(np.sum(np.abs(wx))))
    rng = np.random.default_rng(int(seed))
    ge = ab = 0
    done = 0
    while done < n_flips:
        m = min(chunk, n_flips - done)
        signs = rng.integers(0, 2, size=(m, len(x)), dtype=np.int8).astype(np.float64) * 2.0 - 1.0
        T = signs @ wx
        ge += int(np.sum(T >= T_obs - tol))
        ab += int(np.sum(np.abs(T) >= abs(T_obs) - tol))
        done += m
    return {"T": T_obs, "p_one_sided": (1.0 + ge) / (n_flips + 1.0), "p_two_sided": (1.0 + ab) / (n_flips + 1.0),
            "n_flips": int(n_flips), "seed": int(seed), "k": int(K), "n": int(n.sum())}


def fixed_sequence(p_values: Sequence[float], alpha: float) -> List[str]:
    """Fixed-sequence (hierarchical) testing: hypotheses are tested in the pre-specified order, each at the full
    alpha, and testing stops at the first non-rejection. Controls the family-wise error rate at alpha."""
    out, go_on = [], True
    for p in p_values:
        if not go_on:
            out.append("not tested (sequence stopped earlier)")
            continue
        if p is not None and np.isfinite(p) and p <= alpha:
            out.append("rejected")
        else:
            out.append("not rejected")
            go_on = False
    return out
