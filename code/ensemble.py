"""
ProjectEEG v4.3 - the master ensemble (docs/DEVELOPMENT_PLAN.md, section 3.3).

Experts: FBCSP, TS-LDA, EEGNet-DANN (each with its own FT settings). Per fold, on the inner-validation subjects
(the same subjects and predictions the v4.1 inner validation produced):
  ZS weights   population weights on the simplex grid (step 0.1, 66 points) maximising the mean inner score of the ZS
               predictions (no label of the test subject is used)
  FT weights   w = (1 - lambda) x population FT weights + lambda x subject weights, where the subject weights are a
               softmax of the Brier scores of the experts' ZS predictions on the subject's 20 calibration trials
               (tau 0.10, invalid above 0.25; v4.1 C-3). lambda in {0, 0.25, 0.5, 1} is chosen on the inner-validation
               subjects; for each of them the population weights are re-chosen without that subject (leave-one-out),
               so lambda = 0 is not favoured by in-sample selection. Ties: first grid point, smaller lambda.
Inner score: evaluation._composite (balanced accuracy - 0.05 x log-loss), the v3.5 inner score.
"""
import numpy as np

from config import CONFIG, M_FBCSP, M_TS, M_DANN
from evaluation import _composite
from stats import brier_score_binary, brier_softmax_weights

EXPERTS = (M_FBCSP, M_TS, M_DANN)
MIN_INNER_SUBJECTS = 3


def simplex_grid(step=None):
    """Weight vectors (w_FBCSP, w_TS, w_DANN) on the simplex with the given step, in a fixed order."""
    step = float(CONFIG["V43"]["master"]["grid_step"] if step is None else step)
    n = int(round(1.0 / step))
    return np.array([(i / n, j / n, (n - i - j) / n) for i in range(n + 1) for j in range(n + 1 - i)], dtype=np.float64)


def mix(weights, probas):
    """sum_e w_e p_e for probas = [p_FBCSP, p_TS, p_DANN] (each (n, 2))."""
    out = np.zeros_like(np.asarray(probas[0], dtype=np.float64))
    for w, p in zip(weights, probas):
        out = out + float(w) * np.asarray(p, dtype=np.float64)
    out = np.clip(out, 0.0, 1.0)
    out = out / out.sum(axis=-1, keepdims=True)
    return out


def subject_brier_weights(p_cal, y_cal):
    """Subject weights from the experts' ZS calibration probabilities (dict expert -> (n, 2)); returns (w, brier)."""
    m = CONFIG["V43"]["master"]
    brier = {e: brier_score_binary(np.asarray(p_cal[e])[:, 1], np.asarray(y_cal)) for e in EXPERTS}
    w = brier_softmax_weights(brier, tau=float(m["brier_tau"]), invalid_threshold=float(m["brier_invalid_threshold"]))
    return np.array([w[e] for e in EXPERTS]), brier


def _score_matrix(subjects, which, grid):
    """S[s, g] = inner score of grid point g on subject s ('zs' or 'ft' predictions)."""
    S = np.empty((len(subjects), len(grid)))
    for i, s in enumerate(subjects):
        probas = [s[which][e] for e in EXPERTS]
        for g, w in enumerate(grid):
            S[i, g] = _composite(s["y_e"], mix(w, probas))
    return S


def _argmax_first(v):
    v = np.asarray(v, dtype=np.float64)
    return int(np.flatnonzero(v == np.max(v))[0])


def fit_master_weights(inner_subjects):
    """inner_subjects: list of {'subject', 'y_e', 'zs': {expert: p}, 'ft': {expert: p}, 'p_cal': {expert: p}, 'y_t'}
    (one per inner-validation subject that has predictions of all three experts). Returns a dict with the ZS weights,
    population FT weights, lambda and the per-lambda scores."""
    grid = simplex_grid()
    lambdas = [float(v) for v in CONFIG["V43"]["master"]["lambda_grid"]]
    n = len(inner_subjects)
    if n < MIN_INNER_SUBJECTS:
        eq = np.full(3, 1.0 / 3.0)
        return {"w_zs": eq, "w_ft_pop": eq, "lambda": 0.0, "n_inner": n, "fallback": True,
                "lambda_scores": {lam: np.nan for lam in lambdas}}
    S_zs = _score_matrix(inner_subjects, "zs", grid)
    S_ft = _score_matrix(inner_subjects, "ft", grid)
    w_zs = grid[_argmax_first(S_zs.mean(axis=0))]
    w_ft = grid[_argmax_first(S_ft.mean(axis=0))]
    # lambda by leave-one-subject-out over the inner-validation subjects
    lam_scores = {lam: [] for lam in lambdas}
    for i, s in enumerate(inner_subjects):
        others = np.delete(S_ft, i, axis=0)
        w_pop_i = grid[_argmax_first(others.mean(axis=0))]
        w_sub, _ = subject_brier_weights(s["p_cal"], s["y_t"])
        probas = [s["ft"][e] for e in EXPERTS]
        for lam in lambdas:
            w = (1.0 - lam) * w_pop_i + lam * w_sub
            lam_scores[lam].append(_composite(s["y_e"], mix(w, probas)))
    means = {lam: float(np.mean(v)) for lam, v in lam_scores.items()}
    best = max(means.values())
    lam_star = min(lam for lam, v in means.items() if v == best)
    return {"w_zs": w_zs, "w_ft_pop": w_ft, "lambda": float(lam_star), "n_inner": n, "fallback": False,
            "lambda_scores": means}


def subject_ft_weights(fit, p_cal, y_cal):
    """Final FT weights of one test subject: (1 - lambda) x population + lambda x subject Brier weights."""
    w_sub, brier = subject_brier_weights(p_cal, y_cal)
    lam = float(fit["lambda"])
    return (1.0 - lam) * np.asarray(fit["w_ft_pop"]) + lam * w_sub, w_sub, brier
