"""
ProjectEEG v4.5 Part B - SPD domain statistics and TSMNet tangent features in NumPy (float64), used at inference.

TSMNet (Kobler et al. 2022) normalises the SPD matrix Z of a trial with the statistics of its domain (SPDDSMBN). With the
domain means of the output fixed to the identity and one shared dispersion parameter nu (the paper's section 4), the
normalisation followed by the LogEig layer is

    features(Z) = nu / sqrt(s2 + var_eps) * vec( logm( G^(-1/2) Z G^(-1/2) ) )

where G is the domain mean and s2 the domain dispersion (mean squared affine-invariant distance to G). Our version computes
G by one step of the Karcher flow from the log-Euclidean mean (the paper does one Karcher step per batch), identically in
training (partb_models, torch) and at inference (here).

Domains in this project:
  training          one domain per training subject (in training: the trials of that subject in the batch; after
                    training, for the features of the deep-LDA head: all its training trials)
  static reference  the 20 calibration trials of a session (labels not used)
  causal reference  the calibration trials and the evaluation trials 1..t (trial t uses only trials up to t)
  carry-over        session 1: all its trials (a past, complete session); session 2: the arm's reference
No function here sees a label.
"""
import numpy as np

SQRT2 = np.sqrt(2.0)


def sym(A):
    return 0.5 * (A + np.swapaxes(A, -1, -2))


def _eig_apply(S, f):
    w, U = np.linalg.eigh(sym(np.asarray(S, dtype=np.float64)))
    return (U * f(w)[..., None, :]) @ np.swapaxes(U, -1, -2)


def logm(S, floor=1e-10):
    return _eig_apply(S, lambda w: np.log(np.maximum(w, floor)))


def expm(S):
    return _eig_apply(S, np.exp)


def invsqrtm(S, floor=1e-10):
    return _eig_apply(S, lambda w: 1.0 / np.sqrt(np.maximum(w, floor)))


def vec(D):
    """Upper triangle of symmetric matrices (..., p, p) -> (..., p(p+1)/2); off-diagonal entries times sqrt(2), so that
    the Euclidean norm of the vector equals the Frobenius norm of the matrix."""
    p = D.shape[-1]
    i, j = np.triu_indices(p)
    w = np.where(i == j, 1.0, SQRT2)
    return D[..., i, j] * w


def domain_stats(Z, floor=1e-10):
    """(G^(-1/2), s2) of a set of SPD matrices Z (n, p, p): one Karcher-flow step from the log-Euclidean mean."""
    Z = sym(np.asarray(Z, dtype=np.float64))
    if Z.ndim != 3 or len(Z) == 0:
        raise ValueError("domain_stats needs a non-empty set of matrices (n, p, p)")
    L = logm(Z, floor).mean(axis=0)
    G0h, G0ih = expm(0.5 * L), expm(-0.5 * L)
    T = logm(sym(G0ih @ Z @ G0ih), floor).mean(axis=0)
    G = sym(G0h @ expm(T) @ G0h)
    Gih = invsqrtm(G, floor)
    D = logm(sym(Gih @ Z @ Gih), floor)
    s2 = float(np.mean(np.sum(D * D, axis=(-1, -2))))
    return Gih, s2


def running_stats(Z_ref, Z_eval, floor=1e-10):
    """Causal reference: for evaluation trial t (0-based), the statistics of Z_ref and Z_eval[0..t].
    Returns (Gih (T, p, p), s2 (T,))."""
    Z_ref, Z_eval = np.asarray(Z_ref, dtype=np.float64), np.asarray(Z_eval, dtype=np.float64)
    T = len(Z_eval)
    p = Z_eval.shape[-1]
    Gih, s2 = np.empty((T, p, p)), np.empty(T)
    for t in range(T):
        Gih[t], s2[t] = domain_stats(np.concatenate([Z_ref, Z_eval[:t + 1]], axis=0), floor)
    return Gih, s2


def static_stats(Z_ref, n_eval, floor=1e-10):
    """Static reference repeated for n_eval evaluation trials."""
    G, s = domain_stats(Z_ref, floor)
    return np.repeat(G[None], n_eval, axis=0), np.full(n_eval, s)


def tangent_features(Z, Gih, s2, nu, var_eps=1e-5, floor=1e-10):
    """features(Z) as in the module docstring. Gih: (p, p) for all trials or (n, p, p) per trial; s2: scalar or (n,)."""
    Z = sym(np.asarray(Z, dtype=np.float64))
    Gih = np.asarray(Gih, dtype=np.float64)
    D = logm(sym(Gih @ Z @ Gih), floor)
    scale = float(nu) / np.sqrt(np.asarray(s2, dtype=np.float64) + float(var_eps))
    scale = np.broadcast_to(scale, (len(Z),))
    return vec(D) * scale[:, None]
