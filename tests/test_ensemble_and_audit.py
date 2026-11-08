"""Tests of the master ensemble (docs/DEVELOPMENT_PLAN.md 3.3) and of the audits (2.3, 2.4).

    python tests/test_ensemble_and_audit.py

Master ensemble: the simplex grid; the population weights maximise the mean inner score; the subject weights are the
v4.1 C-3 Brier weights; lambda is chosen by leave-one-subject-out (a subject never helps choose the population weights
that score it); ties go to the smaller lambda; fewer than 3 inner subjects -> equal weights and lambda 0; a test
subject's ZS weights never depend on its labels.
Audits: runs test values; O2 on blocked and interleaved sequences; F1/F2 on synthetic event tables.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402


def _subject(rng, n=40, quality=(0.8, 0.7, 0.6)):
    y = np.array([0, 1] * (n // 2))
    out = {"y_e": y, "zs": {}, "ft": {}, "p_cal": {}, "y_t": np.array([0, 1] * 10)}
    for e, q in zip(("FBCSP", "TS-LDA", "EEGNet-DANN"), quality):
        for key, yy, qq in (("zs", y, q), ("ft", y, min(0.95, q + 0.05)), ("p_cal", out["y_t"], q)):
            p1 = np.clip(np.where(yy == 1, qq, 1 - qq) + 0.15 * rng.normal(size=len(yy)), 0.01, 0.99)
            out[key][e] = np.column_stack([1 - p1, p1])
    return out


def test_ensemble():
    import ensemble as ens
    from evaluation import _composite
    res = {}
    g = ens.simplex_grid(0.1)
    assert g.shape == (66, 3) and np.allclose(g.sum(axis=1), 1.0) and (g >= 0).all()
    rng = np.random.default_rng(1)
    subs = [_subject(rng) for _ in range(6)]
    fit = ens.fit_master_weights(subs)
    # population ZS weights = argmax of the mean inner score over the grid (brute force)
    scores = [np.mean([_composite(s["y_e"], ens.mix(w, [s["zs"][e] for e in ens.EXPERTS])) for s in subs]) for w in g]
    assert np.allclose(fit["w_zs"], g[int(np.flatnonzero(np.array(scores) == max(scores))[0])])
    # lambda: leave-one-subject-out by hand
    lam_scores = {}
    for lam in config.CONFIG["V43"]["master"]["lambda_grid"]:
        vals = []
        for i, s in enumerate(subs):
            others = [o for j, o in enumerate(subs) if j != i]
            sc = [np.mean([_composite(o["y_e"], ens.mix(w, [o["ft"][e] for e in ens.EXPERTS])) for o in others]) for w in g]
            w_pop = g[int(np.flatnonzero(np.array(sc) == max(sc))[0])]
            w_sub, _ = ens.subject_brier_weights(s["p_cal"], s["y_t"])
            vals.append(_composite(s["y_e"], ens.mix((1 - lam) * w_pop + lam * w_sub, [s["ft"][e] for e in ens.EXPERTS])))
        lam_scores[float(lam)] = float(np.mean(vals))
    best = max(lam_scores.values())
    assert fit["lambda"] == min(k for k, v in lam_scores.items() if v == best), (fit["lambda"], lam_scores)
    assert all(abs(fit["lambda_scores"][k] - v) < 1e-12 for k, v in lam_scores.items())
    res["lambda"] = fit["lambda"]
    # ties go to the smaller lambda: identical experts -> every lambda scores the same
    same = []
    for _ in range(4):
        s = _subject(rng, quality=(0.75, 0.75, 0.75))
        for key in ("zs", "ft", "p_cal"):
            s[key] = {e: s[key]["FBCSP"] for e in ens.EXPERTS}
        same.append(s)
    assert ens.fit_master_weights(same)["lambda"] == 0.0
    # fewer than 3 subjects
    fb = ens.fit_master_weights(subs[:2])
    assert fb["fallback"] and fb["lambda"] == 0.0 and np.allclose(fb["w_zs"], 1 / 3)
    # subject FT weights: (1 - lambda) population + lambda Brier weights; the ZS weights do not involve the test subject
    w_ft, w_sub, brier = ens.subject_ft_weights(fit, subs[0]["p_cal"], subs[0]["y_t"])
    assert np.allclose(w_ft, (1 - fit["lambda"]) * fit["w_ft_pop"] + fit["lambda"] * w_sub) and abs(w_ft.sum() - 1) < 1e-12
    res["ensemble"] = True
    return res


def test_audits():
    import order_audit as oa
    res = {}
    runs, mu, z = oa.runs_test([0] * 50 + [1] * 50)
    assert runs == 2 and abs(mu - 51.0) < 1e-12 and z < -9
    runs, mu, z = oa.runs_test([0, 1] * 50)
    assert runs == 100 and z > 9
    y = np.random.default_rng(0).integers(0, 2, size=200)
    assert abs(oa.runs_test(y)[2]) < 3.5
    assert np.isnan(oa.runs_test([0] * 10)[2])
    res["runs_test"] = True
    fs = 1000.0
    good = {"fs": fs, "n_samples": 200000, "targets": [1, 2] * 10, "latency": list(np.arange(20) * 6000.0),
            "duration": [3000.0] * 20, "type": []}
    out = oa.evaluate_forenzo_runs([("R01", good), ("R02", good)])
    assert out["F1"] and out["F2"] and out["passed"] and out["F2_fraction"] == 1.0
    bad_labels = dict(good, targets=[1, 2] * 5)                     # fewer targets than events
    assert not oa.evaluate_forenzo_runs([("R01", bad_labels)])["F1"]
    bad_codes = dict(good, targets=[1, 3] * 10)
    assert not oa.evaluate_forenzo_runs([("R01", bad_codes)])["F1"]
    close = dict(good, latency=list(np.arange(20) * 2000.0))        # events 2 s apart
    o2 = oa.evaluate_forenzo_runs([("R01", close)])
    assert o2["F1"] and not o2["F2"] and not o2["passed"]
    res["forenzo_rules"] = True
    tmp = __import__("tempfile").mkdtemp(prefix="pe_fz_")
    for name in ("Subject01_Session2_LR_MI_R01.mat", "Subject01_Session3_LR_MI_R02.mat", "Subject01_Session2_LR_MI_R03.mat",
                 "Subject01_Session2_UD_MI_R01.mat", "Subject02_Session1_LR_MI_R01.mat", "Subject01_Session2_LR_ME_R01.mat"):
        open(os.path.join(tmp, name), "w").close()
    sess, files = oa.forenzo_run_files(tmp, 1, "MI", "LR")
    assert sess == 2 and [os.path.basename(f) for f in files] == ["Subject01_Session2_LR_MI_R01.mat",
                                                                   "Subject01_Session2_LR_MI_R03.mat"]
    res["forenzo_files"] = True
    return res


if __name__ == "__main__":
    r = {}
    r.update(test_ensemble())
    r.update(test_audits())
    print(" test_ensemble_and_audit:", r)
    print(" ALL ENSEMBLE AND AUDIT TESTS PASSED")
