"""Part B without torch (python tests/test_partb_spd.py):
1. partb_spd: vec keeps the Frobenius norm; for commuting matrices the domain mean is the geometric mean; the normalised
   domain is centred (mean log ~ 0) and has the target dispersion; orthogonal congruence leaves feature norms unchanged;
   static_stats equals domain_stats.
2. Causality of the TSMNet statistics: a later evaluation trial changes no earlier running statistic.
3. TSMNet arms (partb.tsm_member_probs with the FakeTSM stand-in, real Part B code after the SPD matrices):
   a later session-2 evaluation trial changes no earlier output in any arm; the labels of the evaluation trials change
   nothing; the calibration labels change only FT_New and Carry_FT_New; the subject's session 1 changes only the carry arms
   (session 2) and the session-1 benchmark; ZS arms use no label.
4. Part B frozen rows: settings, addendum and implementation hashes are as frozen (after the release is frozen)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import partb_spd as spd  # noqa: E402


def rand_spd(rng, n, p, spread=1.0):
    A = rng.normal(size=(n, p, p))
    return A @ np.swapaxes(A, 1, 2) / p + spread * 0.1 * np.eye(p)


def test_spd_math():
    rng = np.random.default_rng(0)
    p = 6
    D = spd.sym(rng.normal(size=(5, p, p)))
    assert np.allclose(np.linalg.norm(spd.vec(D), axis=1), np.linalg.norm(D, axis=(1, 2)))
    diag = np.stack([np.diag(np.exp(rng.normal(size=p))) for _ in range(7)])
    Gih, _ = spd.domain_stats(diag)
    geo = np.exp(np.mean(np.log(np.stack([np.diag(d) for d in diag])), axis=0))
    assert np.allclose(np.diag(Gih), 1.0 / np.sqrt(geo)) and np.allclose(Gih, np.diag(np.diag(Gih)))
    Z = rand_spd(rng, 30, p)
    Gih, s2 = spd.domain_stats(Z)
    L = spd.logm(spd.sym(Gih @ Z @ Gih))
    before = np.linalg.norm(spd.logm(Z).mean(0) - spd.logm(Z).mean(0).trace() / p * np.eye(p))
    assert np.linalg.norm(L.mean(0)) < 0.05 * max(1.0, before), np.linalg.norm(L.mean(0))
    F = spd.tangent_features(Z, Gih, s2, 1.7)
    assert abs(np.mean(np.sum(F * F, axis=1)) - 1.7 ** 2 * s2 / (s2 + 1e-5)) < 1e-8
    Q, _ = np.linalg.qr(rng.normal(size=(p, p)))
    Zq = Q @ Z @ Q.T
    Gq, sq = spd.domain_stats(Zq)
    Fq = spd.tangent_features(Zq, Gq, sq, 1.7)
    assert np.allclose(np.linalg.norm(F, axis=1), np.linalg.norm(Fq, axis=1), atol=1e-8)
    G1, s1 = spd.static_stats(Z[:20], 4)
    G0, s0 = spd.domain_stats(Z[:20])
    assert np.allclose(G1, G0[None]) and np.allclose(s1, s0)
    print("PASS test_spd_math")


def test_running_causal():
    rng = np.random.default_rng(1)
    Zr, Ze = rand_spd(rng, 20, 5), rand_spd(rng, 15, 5)
    G, s = spd.running_stats(Zr, Ze)
    Ze2 = Ze.copy()
    Ze2[9] = rand_spd(rng, 1, 5, 3.0)[0]
    G2, s2 = spd.running_stats(Zr, Ze2)
    assert np.array_equal(G[:9], G2[:9]) and np.array_equal(s[:9], s2[:9])
    assert not np.allclose(G[9:], G2[9:])
    g, ss = spd.domain_stats(np.concatenate([Zr, Ze[:4]]))
    assert np.allclose(G[3], g) and np.isclose(s[3], ss)
    print("PASS test_running_causal")


class _DM:
    def __init__(self, model, base_state):
        self.model, self.base_state, self.target_ratio, self.blend_alpha = model, base_state, 0.25, 0.45


def _setup():
    import fake_partb
    from synthetic_data import make_subject_trials, CH_POOL
    rng = np.random.default_rng(5)
    Xs, ys, gs = [], [], []
    for s in range(1, 7):
        X, y = make_subject_trials(rng, 120, CH_POOL, 300, effect=0.6, shift=0.1 * rng.normal())
        Xs.append(X)
        ys.append(y)
        gs += [s] * 120
    X, y, g = np.concatenate(Xs), np.concatenate(ys), np.array(gs)
    # subject 6 is the test subject: its first 60 trials = session 1, the last 60 = session 2
    tr = g != 6
    m = fake_partb.FakeTSM().fit(X[tr], y[tr], groups=g[tr])
    dm = _DM(m, m.get_state())
    idx6 = np.flatnonzero(g == 6)
    s1, s2 = idx6[:60], idx6[60:]

    def split(yv):
        def bal(ix):
            t = np.concatenate([ix[yv[ix] == 0][:10], ix[yv[ix] == 1][:10]])
            t.sort()
            ev_ = ix[ix > t.max()]
            return t, ev_
        t1, e1 = bal(s1)
        t2, e2 = bal(s2)
        return {"tune1": t1, "eval1": e1, "y_tune1": yv[t1], "ev1_c": e1, "ok1": True, "pos1": np.arange(len(e1)),
                "tune2": t2, "ev2_c": e2, "ok2": True, "y_t2": yv[t2], "all1": s1, "y_all1": yv[s1]}
    return dm, m, X, y, split


def _all_equal(a, b, keys):
    return all(np.array_equal(a[k], b[k]) for k in keys)


def test_tsm_arms():
    import partb
    dm, m, X, y, split = _setup()
    sp = split(y)
    Z = m.spd_matrices(X)
    base = partb.tsm_member_probs(dm, Z, sp)
    assert set(base) == {(2, a) for a in partb.ARMS_S2} | {(1, a) for a in partb.ARMS_S1}
    for k, p in base.items():
        assert p.shape == (len(sp["ev2_c"] if k[0] == 2 else sp["ev1_c"]), 2) and np.allclose(p.sum(1), 1.0), k
    # (a) a later session-2 evaluation trial changes no earlier output, in any arm
    k_ = 15
    Z2 = Z.copy()
    Z2[sp["ev2_c"][k_]] = Z[sp["ev2_c"][k_]] * 3.0 + np.eye(Z.shape[-1])
    alt = partb.tsm_member_probs(dm, Z2, sp)
    for arm in partb.ARMS_S2:
        assert np.array_equal(base[(2, arm)][:k_], alt[(2, arm)][:k_]), arm
    assert any(not np.allclose(base[(2, a)][k_ + 1:], alt[(2, a)][k_ + 1:]) for a in ("ZS_CTTEA", "Carry_CTTEA"))
    # (b) the labels of the evaluation trials are not an input of tsm_member_probs (sp holds none)
    assert not any(k in sp for k in ("y_eval_S1", "y_eval_S2"))
    # (c) calibration labels of session 2 (split unchanged): only FT_New and Carry_FT_New change
    sp_c = dict(sp, y_t2=1 - sp["y_t2"])
    alt = partb.tsm_member_probs(dm, Z, sp_c)
    for k in base:
        changed = not np.array_equal(base[k], alt[k])
        assert changed == (k in ((2, "FT_New"), (2, "Carry_FT_New"))), (k, changed)
    # (d) the subject's session 1 (signal and labels): session-2 ZS_Static, ZS_CTTEA, FT_New unchanged; carry arms change
    Z3 = Z.copy()
    Z3[sp["all1"]] = Z[sp["all1"]] * 2.0 + 0.5 * np.eye(Z.shape[-1])
    sp_d = dict(sp, y_all1=1 - sp["y_all1"])
    alt = partb.tsm_member_probs(dm, Z3, sp_d)
    for a in ("ZS_Static", "ZS_CTTEA", "FT_New"):
        assert np.array_equal(base[(2, a)], alt[(2, a)]), a
    for a in ("Carry", "Carry_CTTEA", "Carry_FT_New"):
        assert not np.array_equal(base[(2, a)], alt[(2, a)]), a
    # (e) ZS arms use no label at all: every label flipped
    sp_e = dict(sp, y_t2=1 - sp["y_t2"], y_tune1=1 - sp["y_tune1"], y_all1=1 - sp["y_all1"])
    alt = partb.tsm_member_probs(dm, Z, sp_e)
    for k in base:
        if k[1].startswith("ZS"):
            assert np.array_equal(base[k], alt[k]), k
    # (f) a second call gives identical arrays (the model state is restored)
    again = partb.tsm_member_probs(dm, Z, sp)
    assert _all_equal(base, again, base.keys())
    print("PASS test_tsm_arms (causality, label use, session-1 use, determinism)")


def test_frozen_rows():
    import v45b_settings as vb
    rows = vb.frozen_rows()
    for n, a, b in rows:
        print(f"   {n}: frozen {a}, now {b}")
    assert all(a == b for _, a, b in rows), rows
    print("PASS test_frozen_rows")


def test_part_a_untouched():
    """Release 4.5.5: the inputs of the 9 Part A unit keys equal release 4.5.4 (function sources 70d3566495e60c89, core
    082256fdf884, config 6327a92b59e8); no frozen or Part A module imports a Part B module."""
    import hashlib
    import inspect
    import json
    import config
    import run45
    import stages
    src = "||".join(inspect.getsource(o).replace("\r\n", "\n") for o in run45.deps_v45() + [run45.cs.v45_unit])
    fn = hashlib.sha256(src.encode()).hexdigest()[:16]
    core = hashlib.sha256(json.dumps(config.code_file_hashes(list(stages.CORE_MODULES)), sort_keys=True).encode()).hexdigest()[:12]
    print(f"   Part A unit-key inputs: functions {fn}, core {core}, config {config.get_config_hash()}")
    assert (fn, core, config.get_config_hash()) == ("70d3566495e60c89", "082256fdf884", "6327a92b59e8")
    root = os.path.join(os.path.dirname(HERE), "code")
    for f in ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py", "config.py", "data_io.py",
              "stats.py", "cross_session.py", "session2.py", "analysis45.py", "run45.py", "report45.py", "v45_settings.py"):
        txt = open(os.path.join(root, f), encoding="utf-8").read()
        for mod in ("partb", "partb_models", "partb_spd", "run45b", "analysis45b", "report45b", "v45b_settings"):
            assert f"import {mod}" not in txt and f"from {mod} " not in txt, (f, mod)
    print("PASS test_part_a_untouched")


if __name__ == "__main__":
    test_spd_math()
    test_running_causal()
    test_tsm_arms()
    test_part_a_untouched()
    test_frozen_rows()
    print("test_partb_spd: passed")
