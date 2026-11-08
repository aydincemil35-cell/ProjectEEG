"""
ProjectEEG v4.3 - protocol C: strict causal split and causal online Euclidean alignment ("CausalTTEA")
(docs/DEVELOPMENT_PLAN.md, section 3.2).

  causal_split            evaluation trials after the calibration block (the protocol S calibration trials)
  running_alignments      W_t = R_t^(-1/2), with R_t the mean covariance of the calibration trials and of evaluation
                          trials 1..t, computed with the v4.1 function EuclideanAlignment.fit_from_covariances (with the
                          calibration trials alone it gives exactly the static v4.1 alignment). No label and no later
                          trial is used.
  classical_cttea_probas  FBCSP / TS-LDA: every evaluation trial t is aligned with W_t; ZS = the source model on it;
                          FT = the v4.1 personalisation redone with the calibration trials re-expressed under W_t.
                          TS-LDA: the v4.1 tangent-space step rescales the features by their mean norm over the trials
                          passed together; v4.1 passes all of a subject's trials (transductive). Protocol C uses the
                          calibration trials (under the current reference) and evaluation trials 1..t (each as computed
                          when it was classified), in the static and the CausalTTEA arm
  deep_cttea_probas       EEGNet-DANN: ZS on W_t-aligned trials; FT = network head fine-tuned once under the static
                          reference (as in v4.1), deep-feature LDA head redone under W_t at every trial

With the static matrix for every trial both functions reproduce the v4.1 probabilities (tests/test_online_alignment.py;
for TS-LDA with batch='full', the v4.1 set of trials). They only call functions of the frozen v4.1 code (evaluation.py,
models.py), except _ts_band_vectors, which repeats the steps of FastLogEuclidTangentSpace without its rescaling.
"""
import numpy as np

from config import CONFIG
from models import EuclideanAlignment, FastRegularizedCovariances, batch_spd_logm
from evaluation import (apply_target_feature_recentering, fit_personalized_lda, build_multiband_riemann_covs,
                        target_ea, M_FBCSP)

CHUNK = 48   # evaluation trials processed together (memory only; results do not depend on it)


def causal_split(tune_gidx, eval_gidx, y, min_eval=None, min_per_class=None):
    """Protocol C split of one subject. tune_gidx / eval_gidx: the protocol S calibration and evaluation trials
    (global indices, increasing = stored order). Returns (eval_c_gidx, block_end_gidx, ok, reason)."""
    pc = CONFIG["V43"]["protocol_c"]
    min_eval = int(pc["min_eval_trials"] if min_eval is None else min_eval)
    min_per_class = int(pc["min_per_class"] if min_per_class is None else min_per_class)
    tune_gidx, eval_gidx = np.asarray(tune_gidx), np.asarray(eval_gidx)
    block_end = int(np.max(tune_gidx))
    ev = np.sort(eval_gidx[eval_gidx > block_end])
    yc = np.asarray(y)[ev]
    n0, n1 = int(np.sum(yc == 0)), int(np.sum(yc == 1))
    if len(ev) < min_eval:
        return ev, block_end, False, f"{len(ev)} evaluation trials after the calibration block (< {min_eval})"
    if min(n0, n1) < min_per_class:
        return ev, block_end, False, f"{n0}/{n1} trials per class after the calibration block (< {min_per_class})"
    return ev, block_end, True, ""


def running_alignments(covs_cal, covs_eval):
    """Array (T, ch, ch): W_t for evaluation trial t (t = 1..T), from the calibration covariances and evaluation
    covariances 1..t (trial t included). Same dtype as the covariances (as EuclideanAlignment)."""
    covs_cal = np.asarray(covs_cal)
    covs_eval = np.asarray(covs_eval)
    T = len(covs_eval)
    out = np.empty((T,) + covs_cal.shape[1:], dtype=covs_cal.dtype)
    for t in range(T):
        both = np.concatenate([covs_cal, covs_eval[:t + 1]], axis=0)
        out[t] = EuclideanAlignment().fit_from_covariances(both).R_inv_sqrt
    return out


def static_alignments(covs_cal, T):
    """The static v4.1 alignment (calibration trials only) for each of T evaluation trials (protocol C static arm of
    TS-LDA, and the tests)."""
    W = EuclideanAlignment().fit_from_covariances(np.asarray(covs_cal)).R_inv_sqrt
    return np.repeat(W[None], T, axis=0)


def _align(W_stack, covs):
    """(W_i C_i W_i^T) for stacks W (n, ch, ch) and C (..., n, ch, ch), as EuclideanAlignment.transform_covariances."""
    W = W_stack.astype(covs.dtype, copy=False)
    return (W @ covs) @ np.swapaxes(W, -1, -2)


def classical_from_features(cm, Xt_raw, Xe_raw, y_tune):
    """ZS and FT probabilities from raw (unselected) features: the steps of evaluation.classical_subject_probas after
    feature extraction, unchanged."""
    Xt = cm.scaler.transform(cm.selector.transform(Xt_raw))
    Xe = cm.scaler.transform(cm.selector.transform(Xe_raw))
    base = cm.lda
    p_zs = base.predict_proba(Xe)
    Xt_r, Xe_r, _ = apply_target_feature_recentering(Xt, Xe, y_tune=y_tune, base_clf=base, force_mode="full")
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    prior = base.predict_proba(Xe_r) if use_rec_prior else p_zs
    clf_ft = fit_personalized_lda(base, cm.train_feats, cm.y_train, Xt_r, y_tune, cm.target_ratio)
    a = cm.blend_alpha
    return p_zs, (1.0 - a) * prior + a * clf_ft.predict_proba(Xe_r)


def _ts_band_vectors(cm, fb5, rr):
    """Tangent vectors per band of aligned covariances BEFORE the ITSA rescaling: the steps of
    models.FastLogEuclidTangentSpace.transform / project_from_logm, unchanged, without the division by the mean norm
    (which depends on the set of trials passed together). Returns a list of (n, d_band) arrays."""
    ext = cm.extractor
    log_covs = batch_spd_logm(FastRegularizedCovariances(shrinkage=0.1, eps=1e-3).transform(
        build_multiband_riemann_covs(fb5, rr)), ext.eps)
    ext._init_indices(log_covs.shape[-1])
    if log_covs.ndim == 3:
        diffs = [log_covs - ext.mean_log_[None, :, :]]
    else:
        diff_4d = log_covs - ext.mean_log_[:, None, :, :]
        diffs = [diff_4d[k] for k in range(diff_4d.shape[0])]
    out = []
    for d in diffs:
        v = d[:, ext._triu_idx[0], ext._triu_idx[1]].copy()
        v[:, ext._off_diag_mask] *= np.sqrt(2.0)
        out.append(v)
    return out


def _itsa_scale(vec_cal, norms_eval):
    """The ITSA rescaling of v4.1 (FastLogEuclidTangentSpace._extract_single_band_vec): mean row norm over the trials
    passed together, in the v4.1 order (calibration trials first, then evaluation trials)."""
    if not CONFIG["ABLATION"].get("use_itsa_norm_rescaling", True):
        return 1.0
    mean_norm = float(np.mean(np.concatenate([np.linalg.norm(vec_cal, axis=1), norms_eval])))
    return mean_norm if mean_norm > 1e-8 else 1.0


def _ts_probas(cm, cov_cache, tune_gidx, eval_gidx, W_list, store, batch):
    """TS-LDA under per-trial alignments. The ITSA feature scale at evaluation trial t is the mean tangent-vector norm
    over the calibration trials (re-expressed under W_t) and the evaluation trials 1..t, each as computed when it was
    classified (under its own W_i): 'causal'. 'full' uses all evaluation trials (with one W for all trials this is
    exactly the v4.1 set of trials; tests only)."""
    n_t, T = len(tune_gidx), len(eval_gidx)
    fb_raw, rr_raw = cov_cache["fbcsp_covs_raw"], cov_cache["riem_covs_raw"]
    cal_vecs, ev_vecs = [None] * T, [None] * T
    for start in range(0, T, CHUNK):
        ts = np.arange(start, min(T, start + CHUNK))
        m = len(ts)
        sets = np.concatenate([np.append(tune_gidx, eval_gidx[t]) for t in ts])
        Ws = np.repeat(W_list[ts], n_t + 1, axis=0)
        bands = _ts_band_vectors(cm, _align(Ws[None], fb_raw[:5, sets]), _align(Ws, rr_raw[sets]))
        for k, t in enumerate(ts):
            rows = slice(k * (n_t + 1), (k + 1) * (n_t + 1))
            cal_vecs[t] = [bv[rows][:n_t] for bv in bands]
            ev_vecs[t] = [bv[rows][n_t:] for bv in bands]
    n_b = len(ev_vecs[0]) if T else 0
    ev_norms = [np.array([np.linalg.norm(ev_vecs[t][b], axis=1)[0] for t in range(T)]) for b in range(n_b)]
    for t in range(T):
        upto = t + 1 if batch == "causal" else T
        scales = [_itsa_scale(cal_vecs[t][b], ev_norms[b][:upto]) for b in range(n_b)]
        Xt_raw = np.hstack([cal_vecs[t][b] / scales[b] for b in range(n_b)])
        Xe_raw = np.hstack([ev_vecs[t][b] / scales[b] for b in range(n_b)])
        store(t, Xt_raw, Xe_raw)


def classical_cttea_probas(cm, cov_cache, tune_gidx, eval_gidx, y_tune, W_list, with_ft=True, batch="causal"):
    """ZS and FT probabilities (T, 2) of a classical model when evaluation trial t is aligned with W_list[t] and the
    calibration trials are re-expressed under the same W_list[t] (W_list from the 8-30 Hz covariances).
    FBCSP features are per trial. TS-LDA features are rescaled by a mean norm over a set of trials (see _ts_probas):
    batch='causal' (protocol C) uses the calibration trials and evaluation trials 1..t; batch='full' uses all
    evaluation trials, as v4.1 (tests only)."""
    if not getattr(cm, "use_ea", True):
        raise ValueError("CausalTTEA needs Euclidean alignment (use_ea)")
    tune_gidx, eval_gidx = np.asarray(tune_gidx), np.asarray(eval_gidx)
    y_tune = np.asarray(y_tune)
    W_list = np.asarray(W_list)
    n_t, T = len(tune_gidx), len(eval_gidx)
    p_zs = np.empty((T, 2))
    p_ft = np.empty((T, 2)) if with_ft else None

    def _store(t, Xt_raw, Xe_raw):
        if with_ft:
            zs, ft = classical_from_features(cm, Xt_raw, Xe_raw, y_tune)
            p_zs[t], p_ft[t] = zs[0], ft[0]
        else:
            p_zs[t] = cm.lda.predict_proba(cm.scaler.transform(cm.selector.transform(Xe_raw)))[0]

    if cm.name != M_FBCSP:
        _ts_probas(cm, cov_cache, tune_gidx, eval_gidx, W_list, _store, batch)
        return p_zs, p_ft
    fb_raw = cov_cache["fbcsp_covs_raw"]
    for start in range(0, T, CHUNK):
        ts = np.arange(start, min(T, start + CHUNK))
        m = len(ts)
        sets = np.concatenate([np.append(tune_gidx, eval_gidx[t]) for t in ts])          # m x (n_t + 1) trials
        Ws = np.repeat(W_list[ts], n_t + 1, axis=0)
        F = cm.extractor.transform(_align(Ws[None], fb_raw[:, sets])).reshape(m, n_t + 1, -1)
        for k, t in enumerate(ts):
            _store(t, F[k, :n_t], F[k, n_t:])
    return p_zs, p_ft


def _deep_features(model, X_stack):
    return model._extract_scaled_features(model._transform_scaler(X_stack))


def deep_cttea_probas(dm, cov_cache, X_car, tune_gidx, eval_gidx, y_tune, W_list, with_ft=True):
    """ZS and FT probabilities (T, 2) of EEGNet-DANN with evaluation trial t aligned with W_list[t] (broadband
    covariances for dual-stream EA). FT: the network head is fine-tuned once on the statically aligned calibration
    trials (as evaluation.deep_subject_probas); the deep-feature recentring and LDA adaptation are redone under
    W_list[t] at every trial, with the same calls as TorchClassifierWrapper.fine_tune."""
    tune_gidx, eval_gidx = np.asarray(tune_gidx), np.asarray(eval_gidx)
    y_tune = np.asarray(y_tune)
    W_list = np.asarray(W_list)
    T, n_t = len(eval_gidx), len(tune_gidx)
    model = dm.model
    use_rec_prior = CONFIG["ABLATION"].get("use_recentered_prior_blending", True)
    Xe_al = (W_list.astype(X_car.dtype, copy=False) @ X_car[eval_gidx])
    model.set_state(dm.base_state)
    model.recenter_mode_ = "full"
    raw_e = _deep_features(model, Xe_al)
    p_zs = model.predict_proba_from_raw_features(raw_e, use_recentered_prior=False)
    p_ft = None
    if with_ft:
        ea = target_ea(cov_cache, tune_gidx, dm.dual_stream)
        if ea is None:
            raise ValueError("CausalTTEA needs Euclidean alignment (use_ea)")
        Xt_static = ea.transform(X_car[tune_gidx])
        model.fine_tune(Xt_static, y_tune, target_ratio=dm.target_ratio, force_recenter_mode="full")
        lda = model.src_feat_lda_
        p_ft = np.empty((T, 2))
        a = dm.blend_alpha
        for start in range(0, T, CHUNK):
            ts = np.arange(start, min(T, start + CHUNK))
            Xc = (np.repeat(W_list[ts], n_t, axis=0).astype(X_car.dtype, copy=False)
                  @ np.tile(X_car[tune_gidx], (len(ts), 1, 1)))
            raw_c = _deep_features(model, Xc).reshape(len(ts), n_t, -1)
            for k, t in enumerate(ts):
                f_std = model.feat_scaler_.transform(raw_c[k])
                shift = lda.compute_gated_recenter_shift(f_std, y_tune=y_tune, force_mode="full")
                model.target_feat_shift_ = shift
                model.adapted_feat_lda_ = lda.adapt_to_target(f_std - shift, y_tune, target_weight=dm.target_ratio)
                prior = (model.predict_proba_from_raw_features(raw_e[t:t + 1], use_recentered_prior=True)
                         if use_rec_prior else p_zs[t:t + 1])
                raw_ft = model.predict_proba_from_raw_features(raw_e[t:t + 1], use_recentered_prior=False)
                p_ft[t] = ((1.0 - a) * prior + a * raw_ft)[0]
    model.set_state(dm.base_state)
    return p_zs, p_ft


def classical_alignments(cov_cache, tune_gidx, eval_c_gidx, online=True):
    covs = cov_cache["riem_covs_raw"]
    return (running_alignments(covs[tune_gidx], covs[eval_c_gidx]) if online
            else static_alignments(covs[tune_gidx], len(eval_c_gidx)))


def deep_alignments(cov_cache, tune_gidx, eval_c_gidx, dual_stream, online=True):
    covs = cov_cache["broadband_covs" if dual_stream else "riem_covs_raw"]
    return (running_alignments(covs[tune_gidx], covs[eval_c_gidx]) if online
            else static_alignments(covs[tune_gidx], len(eval_c_gidx)))


def reference_drift(covs_cal, covs_eval):
    """Descriptive: affine-invariant distance between the static reference R_0 and the final running reference R_T,
    sqrt(sum log^2 eig(W_0 R_T W_0)), on the directions EA keeps (CAR makes the covariances rank-deficient)."""
    W0 = EuclideanAlignment().fit_from_covariances(np.asarray(covs_cal)).R_inv_sqrt.astype(np.float64)
    RT = np.mean(np.concatenate([covs_cal, covs_eval]).astype(np.float64), axis=0)
    ev = np.linalg.eigvalsh(W0 @ RT @ W0)
    ev = ev[ev > 1e-6 * max(float(np.max(ev)), 1e-300)]
    return float(np.sqrt(np.sum(np.log(ev) ** 2))) if len(ev) else np.nan
