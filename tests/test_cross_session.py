"""v4.5 cross-session functions (code/cross_session.py) on synthetic data, classical models and the torch-free
EEGNet stand-in (tests/fake_dann.py).

    python tests/test_cross_session.py

1. equivalence: with the labelled set = the 20 calibration trials under their static matrix and a static evaluation
   reference, classical_fixed_tune / deep_fixed_tune reproduce the v4.1 personalisation (classical_subject_probas /
   deep_subject_probas) - ZS and FT
2. a larger labelled set changes FT (and, for TS-LDA only, ZS through the feature scale); the order of the parts does not matter for FBCSP
3. causality of the carry arms under the running reference: changing evaluation trial t + k changes no output up to t
4. labels: permuting the labelled-set labels leaves ZS identical and changes FT
5. extended cache: session-2 trial i has index n1 + i and the arrays equal the two caches side by side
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
    tmp = tempfile.mkdtemp(prefix="pe_v45_cs_")
    config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                     cache_root=os.path.join(tmp, "cache"))
    config.ensure_dirs()
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(23)
    Xs, ys, gs = [], [], []
    for s in range(1, 9):
        for sess in (1, 2):
            X, y = make_subject_trials(rng, 60, CH_POOL, 400, effect=0.5, shift=0.2 * (s % 3) - 0.2)
            X = X * np.linspace(1.0, 1.5, len(X))[:, None, None].astype(np.float32)
            Xs.append(X)
            ys.append(y)
            gs.extend([f"S{s}|{sess}"] * len(y))
    X = np.concatenate(Xs).astype(np.float32)
    y = np.concatenate(ys).astype(np.int64)
    groups = np.array(gs)
    X = X - X.mean(axis=1, keepdims=True)
    import evaluation as ev
    cc = ev.prepare_global_covariance_cache(X, y, groups, use_ea=True, dataset_name="SynthCS", ch_names=CH_POOL)
    train = np.flatnonzero(~np.isin(groups, ["S8|1", "S8|2"]))
    models = {n: ev.fit_classical_model(n, cc, y, groups, train, 42) for n in (config.M_FBCSP, config.M_TS)}
    models[config.M_DANN] = ev.fit_deep_model(X, cc, y, groups, train, 42)
    s1 = np.flatnonzero(groups == "S8|1")
    s2 = np.flatnonzero(groups == "S8|2")
    return X, y, groups, cc, models, s1, s2


def main():
    import evaluation as ev
    import online_alignment as oa
    import cross_session as cs
    X, y, groups, cc, models, s1, s2 = _setup()
    _, y_tune, _, _, tune, evg = ev.split_subject_trials(np.zeros(len(s2)), y[s2], idx_sub=s2)
    ev_c, _, ok, _ = oa.causal_split(tune, evg, y)
    assert ok
    W_st = oa.classical_alignments(cc, tune, ev_c, online=False)
    W_run = oa.classical_alignments(cc, tune, ev_c, online=True)
    res = {}

    # 1. equivalence with the v4.1 personalisation
    worst = 0.0
    for name in (config.M_FBCSP, config.M_TS):
        zs_ref, ft_ref = oa.classical_cttea_probas(models[name], cc, tune, ev_c, y_tune, W_st, batch="causal")
        zs, ft = cs.classical_fixed_tune(models[name], cc, [(tune, W_st[0])], y_tune, ev_c, W_st)
        worst = max(worst, float(np.max(np.abs(zs - zs_ref))), float(np.max(np.abs(ft - ft_ref))))
        if name == config.M_FBCSP:      # per-trial features: the v4.1 function itself
            cp = ev.classical_subject_probas(models[name], cc, tune, ev_c, y_tune)
            worst = max(worst, float(np.max(np.abs(ft - cp["p_ft"]))), float(np.max(np.abs(zs - cp["p_zs"]))))
    dm = models[config.M_DANN]
    Wd = oa.deep_alignments(cc, tune, ev_c, dm.dual_stream, online=False)
    key = "broadband_covs" if dm.dual_stream else "riem_covs_raw"
    dp = ev.deep_subject_probas(dm, cc, X, tune, ev_c, y_tune)
    out = cs.deep_fixed_tune(dm, X, [(tune, cs.ea_matrix(cc[key][tune]))], y_tune, ev_c, {"a": Wd})
    worst = max(worst, float(np.max(np.abs(out["a"][0] - dp["p_zs"]))), float(np.max(np.abs(out["a"][1] - dp["p_ft"]))))
    res["equivalence_max_abs_diff"] = worst
    assert worst < 1e-5, worst

    # 2. a larger labelled set: FT changes, ZS does not; part order does not matter for FBCSP
    W1 = cs.ea_matrix(cc["riem_covs_raw"][s1])
    y1 = y[s1]
    big = [(s1, W1), (tune, W_st[0])]
    yb = np.concatenate([y1, y_tune])
    for name in (config.M_FBCSP, config.M_TS):
        zs0, ft0 = cs.classical_fixed_tune(models[name], cc, [(tune, W_st[0])], y_tune, ev_c, W_st)
        zs1, ft1 = cs.classical_fixed_tune(models[name], cc, big, yb, ev_c, W_st)
        assert np.max(np.abs(ft1 - ft0)) > 1e-4, name
        if name == config.M_FBCSP:      # TS-LDA: the ITSA feature scale is taken over the labelled set, so its ZS moves too
            assert np.max(np.abs(zs1 - zs0)) < 1e-6
    zsa, fta = cs.classical_fixed_tune(models[config.M_FBCSP], cc, big, yb, ev_c, W_st)
    zsb, ftb = cs.classical_fixed_tune(models[config.M_FBCSP], cc, big[::-1], np.concatenate([y_tune, y1]), ev_c, W_st)
    print("   part-order diff", float(np.max(np.abs(fta - ftb)))); assert np.max(np.abs(fta - ftb)) < 1e-5
    d_big = cs.deep_fixed_tune(dm, X, [(s1, cs.ea_matrix(cc[key][s1])), (tune, cs.ea_matrix(cc[key][tune]))], yb, ev_c, {"a": Wd})
    assert np.max(np.abs(d_big["a"][0] - out["a"][0])) < 1e-6 and np.max(np.abs(d_big["a"][1] - out["a"][1])) > 1e-5

    # 3. causality of the carry arms under the running reference
    t, k = 9, 5
    cc2 = {kk: v.copy() for kk, v in cc.items()}
    cc2["broadband_covs"][ev_c[t + k]] *= 1.7
    cc2["riem_covs_raw"][ev_c[t + k]] *= 1.7
    cc2["fbcsp_covs_raw"][:, ev_c[t + k]] *= 1.7
    X2 = X.copy()
    X2[ev_c[t + k]] *= np.sqrt(1.7)
    for name in (config.M_FBCSP, config.M_TS):
        Wa, Wb = oa.classical_alignments(cc, tune, ev_c), oa.classical_alignments(cc2, tune, ev_c)
        a = cs.classical_fixed_tune(models[name], cc, [(s1, W1)], y1, ev_c, Wa)
        b = cs.classical_fixed_tune(models[name], cc2, [(s1, W1)], y1, ev_c, Wb)
        assert np.array_equal(a[0][:t + 1], b[0][:t + 1]) and np.array_equal(a[1][:t + 1], b[1][:t + 1]), name
        assert not np.array_equal(a[1][t + k:], b[1][t + k:]), name
    Wa, Wb = oa.deep_alignments(cc, tune, ev_c, dm.dual_stream), oa.deep_alignments(cc2, tune, ev_c, dm.dual_stream)
    a = cs.deep_fixed_tune(dm, X, [(s1, cs.ea_matrix(cc[key][s1]))], y1, ev_c, {"a": Wa})["a"]
    b = cs.deep_fixed_tune(dm, X2, [(s1, cs.ea_matrix(cc[key][s1]))], y1, ev_c, {"a": Wb})["a"]
    assert np.array_equal(a[0][:t + 1], b[0][:t + 1]) and np.array_equal(a[1][:t + 1], b[1][:t + 1])
    res["causal"] = True

    # 4. labels
    perm = np.random.default_rng(1).permutation(len(y1))
    for name in (config.M_FBCSP, config.M_TS):
        zs0, ft0 = cs.classical_fixed_tune(models[name], cc, [(s1, W1)], y1, ev_c, W_st)
        zs1, ft1 = cs.classical_fixed_tune(models[name], cc, [(s1, W1)], y1[perm], ev_c, W_st)
        assert np.array_equal(zs0, zs1) and not np.array_equal(ft0, ft1), name
    res["labels"] = True

    # 5. extended cache
    half = len(y) // 2
    ca = {k_: (v[:half] if k_ != "fbcsp_covs_raw" else v[:, :half]) for k_, v in cc.items() if k_ in ("broadband_covs", "riem_covs_raw", "fbcsp_covs_raw")}
    cb = {k_: (v[half:] if k_ != "fbcsp_covs_raw" else v[:, half:]) for k_, v in cc.items() if k_ in ("broadband_covs", "riem_covs_raw", "fbcsp_covs_raw")}
    ce = cs.extended_cache(ca, cb)
    for k_ in ("broadband_covs", "riem_covs_raw", "fbcsp_covs_raw"):
        assert np.array_equal(ce[k_], cc[k_]), k_
    res["extended_cache"] = True
    print(" test_cross_session: OK", res)


if __name__ == "__main__":
    main()
