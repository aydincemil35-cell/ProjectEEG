"""Tests of protocol C and CausalTTEA (docs/DEVELOPMENT_PLAN.md, 3.2), on synthetic data with the classical models and
the torch-free EEGNet stand-in (tests/fake_dann.py).

    python tests/test_online_alignment.py

1. static equivalence: with the reference held at R_0 the CausalTTEA code reproduces the v4.1 probabilities of
   classical_subject_probas / deep_subject_probas (ZS and FT)
2. running reference: W_1 uses the calibration trials and evaluation trial 1 only; W computed from R_0 equals the static
   v4.1 alignment exactly
3. causality: changing evaluation trial t + k leaves every output for trials up to t identical (ZS and FT)
4. labels: permuting the calibration labels leaves every ZS output identical
5. causal split: block end, minimum trial rules
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402


def _setup():
    import fake_dann
    fake_dann.install()
    tmp = tempfile.mkdtemp(prefix="pe_v43_oa_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(11)
    Xs, ys, gs = [], [], []
    for s in range(1, 9):
        X, y = make_subject_trials(rng, 60, CH_POOL, 400, effect=0.5, shift=0.2 * rng.normal())
        # drift within the session, so the running reference really moves
        X = X * np.linspace(1.0, 1.6, len(X))[:, None, None].astype(np.float32)
        Xs.append(X)
        ys.append(y)
        gs.extend([s] * len(y))
    X = np.concatenate(Xs).astype(np.float32)
    y = np.concatenate(ys).astype(np.int64)
    groups = np.array(gs)
    X = X - X.mean(axis=1, keepdims=True)     # CAR, as evaluate_cross_subject
    import evaluation as ev
    cc = ev.prepare_global_covariance_cache(X, y, groups, use_ea=True, dataset_name="SynthOA", ch_names=CH_POOL)
    train_idx = np.flatnonzero(groups != 8)
    models = {n: ev.fit_classical_model(n, cc, y, groups, train_idx, 42) for n in (config.M_FBCSP, config.M_TS)}
    models[config.M_DANN] = ev.fit_deep_model(X, cc, y, groups, train_idx, 42)
    sub_gidx = np.flatnonzero(groups == 8)
    _, y_tune, _, y_eval, tune_gidx, eval_gidx = ev.split_subject_trials(np.zeros(len(sub_gidx)), y[sub_gidx], idx_sub=sub_gidx)
    return X, y, groups, cc, models, tune_gidx, eval_gidx, y_tune


def _perturbed_cache(cc, X, gidx, factor=1.7):
    cc2 = dict(cc)
    for key in ("broadband_covs", "riem_covs_raw"):
        a = cc[key].copy()
        a[gidx] = a[gidx] * factor
        cc2[key] = a
    fb = cc["fbcsp_covs_raw"].copy()
    fb[:, gidx] = fb[:, gidx] * factor
    cc2["fbcsp_covs_raw"] = fb
    X2 = X.copy()
    X2[gidx] = X2[gidx] * np.sqrt(factor)
    return cc2, X2


def main():
    import evaluation as ev
    import online_alignment as oa
    X, y, groups, cc, models, tune, evg, y_tune = _setup()
    res = {}

    # 2. running reference
    W_run = oa.classical_alignments(cc, tune, evg, online=True)
    W_static = oa.classical_alignments(cc, tune, evg, online=False)
    ea0 = ev.EuclideanAlignment().fit_from_covariances(cc["riem_covs_raw"][tune]).R_inv_sqrt
    assert np.array_equal(W_static[0], ea0)
    W1 = ev.EuclideanAlignment().fit_from_covariances(np.concatenate([cc["riem_covs_raw"][tune],
                                                                      cc["riem_covs_raw"][evg[:1]]])).R_inv_sqrt
    assert np.array_equal(W_run[0], W1)
    res["reference_moves"] = float(np.max(np.abs(W_run[-1] - W_static[-1])))
    assert res["reference_moves"] > 1e-4

    # 1. static equivalence
    worst = 0.0
    for name in (config.M_FBCSP, config.M_TS):
        cp = ev.classical_subject_probas(models[name], cc, tune, evg, y_tune)
        zs, ft = oa.classical_cttea_probas(models[name], cc, tune, evg, y_tune, W_static, batch="full")
        worst = max(worst, float(np.max(np.abs(zs - cp["p_zs"]))), float(np.max(np.abs(ft - cp["p_ft"]))))
        # causal batch: at the last trial it holds the same trials as v4.1
        zs_c, ft_c = oa.classical_cttea_probas(models[name], cc, tune, evg, y_tune, W_static, batch="causal")
        worst = max(worst, float(np.max(np.abs(zs_c[-1] - cp["p_zs"][-1]))), float(np.max(np.abs(ft_c[-1] - cp["p_ft"][-1]))))
        if name == config.M_TS:
            res["ts_causal_batch_differs_before_last_trial"] = float(np.max(np.abs(zs_c[:-1] - cp["p_zs"][:-1])))
    dm = models[config.M_DANN]
    dp = ev.deep_subject_probas(dm, cc, X, tune, evg, y_tune)
    Wd = oa.deep_alignments(cc, tune, evg, dm.dual_stream, online=False)
    zs, ft = oa.deep_cttea_probas(dm, cc, X, tune, evg, y_tune, Wd)
    worst = max(worst, float(np.max(np.abs(zs - dp["p_zs"]))), float(np.max(np.abs(ft - dp["p_ft"]))))
    res["static_equivalence_max_abs_diff"] = worst
    assert worst < 1e-6, worst

    # 3. causality
    t, k = 9, 5
    cc2, X2 = _perturbed_cache(cc, X, evg[t + k])
    same = True
    for name in (config.M_FBCSP, config.M_TS):
        a = oa.classical_cttea_probas(models[name], cc, tune, evg, y_tune, oa.classical_alignments(cc, tune, evg))
        b = oa.classical_cttea_probas(models[name], cc2, tune, evg, y_tune, oa.classical_alignments(cc2, tune, evg))
        same &= np.array_equal(a[0][:t + 1], b[0][:t + 1]) and np.array_equal(a[1][:t + 1], b[1][:t + 1])
        changed = not np.array_equal(a[0][t + k:], b[0][t + k:])
        assert changed, "the perturbation did not change the perturbed trial"
    a = oa.deep_cttea_probas(dm, cc, X, tune, evg, y_tune, oa.deep_alignments(cc, tune, evg, dm.dual_stream))
    b = oa.deep_cttea_probas(dm, cc2, X2, tune, evg, y_tune, oa.deep_alignments(cc2, tune, evg, dm.dual_stream))
    same &= np.array_equal(a[0][:t + 1], b[0][:t + 1]) and np.array_equal(a[1][:t + 1], b[1][:t + 1])
    res["future_trial_changes_no_earlier_output"] = bool(same)
    assert same

    # 4. calibration labels do not reach the ZS outputs
    perm = np.random.default_rng(3).permutation(len(y_tune))
    y_perm = y_tune[perm]
    same = True
    for name in (config.M_FBCSP, config.M_TS):
        W = oa.classical_alignments(cc, tune, evg)
        same &= np.array_equal(oa.classical_cttea_probas(models[name], cc, tune, evg, y_tune, W)[0],
                               oa.classical_cttea_probas(models[name], cc, tune, evg, y_perm, W)[0])
    Wd = oa.deep_alignments(cc, tune, evg, dm.dual_stream)
    same &= np.array_equal(oa.deep_cttea_probas(dm, cc, X, tune, evg, y_tune, Wd)[0],
                           oa.deep_cttea_probas(dm, cc, X, tune, evg, y_perm, Wd)[0])
    res["zs_independent_of_calibration_labels"] = bool(same)
    assert same

    # 5. causal split
    yy = np.array([0, 0, 0, 1, 0, 1, 1, 1, 0, 1] + [0, 1] * 15)
    tune_ = np.array([0, 1, 3, 5])
    ev_ = np.setdiff1d(np.arange(len(yy)), tune_)
    ev_c, block_end, ok, _ = oa.causal_split(tune_, ev_, yy, min_eval=20, min_per_class=5)
    assert block_end == 5 and ev_c[0] == 6 and ok and len(ev_c) == len(yy) - 6
    _, _, ok2, why = oa.causal_split(tune_, ev_, yy, min_eval=40, min_per_class=5)
    assert not ok2 and "evaluation trials" in why
    res["causal_split"] = True
    print(" test_online_alignment:", res)
    print(" ALL ONLINE-ALIGNMENT TESTS PASSED")
    return res


if __name__ == "__main__":
    main()
