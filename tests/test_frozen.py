"""v4.4 must use the v4.1 evaluation pipeline (only the 4.3.1 probability clip added to evaluation.py), the v4.3.1 system
and the frozen plans.

    python tests/test_frozen.py

Checks: models.py / pipeline settings equal v4.1; evaluation.py equals the v4.3.1 hash, and with the clip undone the v4.1
hash; the v4.2 confirmatory plan and its settings are
unchanged; docs/DEVELOPMENT_PLAN.md and CONFIG['V43'] have the hashes frozen in config.py; no v4.3 module is imported
by models.py or evaluation.py.
"""
import os
import sys
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
import config  # noqa: E402


def test_frozen():
    ok, rows = config.v44_frozen_check()
    for name, expected, actual in rows:
        print(f" {name:<42} expected {expected}  actual {actual}  {'ok' if expected == actual else 'DIFFERENT'}")
    assert ok
    with open(os.path.join(ROOT, "docs", "CONFIRMATORY_PLAN.md"), "rb") as fh:
        h = hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()[:12]
    print(f" {'docs/CONFIRMATORY_PLAN.md':<36} expected {config.CONFIRMATORY_PLAN_HASH}  actual {h}")
    assert h == config.CONFIRMATORY_PLAN_HASH
    assert config.CONFIG["CONFIRMATORY"]["hypothesis_order"][0] == "FBCSP"
    assert sorted(config.CONFIG["CONFIRMATORY"]["hypothesis_order"]) == sorted(config.PRIMARY_MODELS)
    dp, vs = config.development_plan_hash(), config.get_v43_settings_hash()
    print(f" {'docs/DEVELOPMENT_PLAN.md':<36} expected {config.DEVELOPMENT_PLAN_HASH}  actual {dp}")
    print(f" {'CONFIG[V43]':<36} expected {config.V43_SETTINGS_HASH}  actual {vs}")
    assert dp == config.DEVELOPMENT_PLAN_HASH and vs == config.V43_SETTINGS_HASH
    for f in ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py"):
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in ("poolc", "confirm44", "report44"):
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)
        assert 'CONFIG["V44"]' not in src and "CONFIG['V44']" not in src, f
    for f in ("models.py", "evaluation.py"):
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in ("dev_evaluation", "online_alignment", "ensemble", "order_audit", "dev_stages"):
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)
        assert 'CONFIG["V43"]' not in src and "CONFIG['V43']" not in src, f


def test_frozen_v45():
    """Release 4.5.0: the frozen core is untouched; the v4.5 settings and plan have their frozen hashes; the frozen modules do
    not import any v4.5 module."""
    import v45_settings as vs
    assert vs.FROZEN_PLAN_HASH != "pending", "the v4.5 plan hash is not frozen yet"
    assert vs.settings_hash() == vs.FROZEN_SETTINGS_HASH, (vs.settings_hash(), vs.FROZEN_SETTINGS_HASH)
    assert vs.plan_hash() == vs.FROZEN_PLAN_HASH, (vs.plan_hash(), vs.FROZEN_PLAN_HASH)
    for f in ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py", "config.py", "data_io.py"):
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in ("cross_session", "session2", "analysis45", "report45", "run45", "v45_settings"):
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)
        assert 'CONFIG["V45"]' not in src and "CONFIG['V45']" not in src, f
    # release 4.5.3: amendment 1 (rule S3) has its own frozen hashes; the plan and the settings above are unchanged
    assert vs.amendment_1_hash() == vs.FROZEN_AMENDMENT_1_HASH, (vs.amendment_1_hash(), vs.FROZEN_AMENDMENT_1_HASH)
    assert vs.amendment_1_settings_hash() == vs.FROZEN_AMENDMENT_1_SETTINGS_HASH
    assert (vs.FROZEN_PLAN_HASH, vs.FROZEN_SETTINGS_HASH) == ("36e8cd48db94", "5d0f96f47ce0")
    for f in ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py", "config.py", "data_io.py"):
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        assert "AMENDMENT_1" not in src, f


def test_frozen_v47():
    """Release 4.7.0: the v4.7 frozen check (the 23 rows of v4.6 plus the v4.7 plan, settings and unit46.py) passes, and no
    frozen or v4.6 module imports a v4.7 module."""
    import v47_settings as v7
    ok, rows = v7.frozen_check()
    for name, expected, actual in rows[-3:]:
        print(f" {name:<42} expected {expected}  actual {actual}  {'ok' if expected == actual else 'DIFFERENT'}")
    assert ok, [r for r in rows if r[1] != r[2]]
    assert v7.FROZEN_PLAN_HASH != "PENDING" and v7.FROZEN_SETTINGS_HASH != "PENDING"
    frozen = ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py", "config.py", "data_io.py",
              "stats.py", "cross_session.py", "partb.py", "partb_spd.py", "partb_models.py", "unit46.py", "build46.py",
              "run46.py", "analysis46.py")
    for f in frozen:
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in ("v47_settings", "build47", "loaders47", "unit47", "run47", "analysis47", "report47"):
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)


def test_frozen_v472():
    """Release 4.7.2: the v4.7.2 frozen check (the 26 v4.7 rows plus amendment 1, the v4.7.2 settings and the six v4.7
    modules of release 4.7.1) passes; the v4.7 plan and settings keep their hashes; no frozen, v4.6 or v4.7 module imports a
    v4.7.2 module."""
    import v472_settings as v72
    ok, rows = v72.frozen_check()
    for name, expected, actual in rows[-8:]:
        print(f" {name:<42} expected {expected}  actual {actual}  {'ok' if expected == actual else 'DIFFERENT'}")
    assert ok, [r for r in rows if r[1] != r[2]]
    assert (v72.FROZEN_AMENDMENT_HASH, len(rows)) == ("889eb67c9420", 34)
    frozen = ("models.py", "evaluation.py", "dev_evaluation.py", "online_alignment.py", "ensemble.py", "config.py", "data_io.py",
              "stats.py", "cross_session.py", "partb.py", "partb_spd.py", "partb_models.py", "unit46.py", "build46.py",
              "run46.py", "analysis46.py", "v47_settings.py", "build47.py", "loaders47.py", "unit47.py", "run47.py",
              "analysis47.py", "report47.py")
    for f in frozen:
        src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
        for mod in ("v472_settings", "build472", "unit472", "run472", "analysis472", "report472"):
            assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)


def test_frozen_v48():
    """Release 4.8.1 (checked again by 4.8.2): the v4.8 frozen check (the 34 v4.7.2 rows plus the v4.8 plan, CONFIG V48
    and the six modules of earlier releases that v4.8 calls) passes with the values frozen on 2026-12-12; no frozen or
    earlier module imports a v4.8 module."""
    import v48_settings as v8
    ok, rows = v8.frozen_check()
    for name, expected, actual in rows[-8:]:
        print(f" {name:<42} expected {expected}  actual {actual}  {'ok' if expected == actual else 'DIFFERENT'}")
    assert ok, [r for r in rows if r[1] != r[2]]
    assert (v8.FROZEN_PLAN_HASH, v8.FROZEN_V48_SETTINGS_HASH, len(rows)) == ("3a6e6665bafa", "2ee95f23738d", 42)
    assert v8.settings_hash() == "e22f0b2a3306"
    new = ("v48_settings", "build48", "preflight48", "unit48", "run48", "analysis48", "report48")
    # later releases (4.9.0) may import v4.8 modules; the rule is about the modules before v4.8
    later = ("bci27_settings.py", "bci27.py", "run_bci27.py", "analysis_bci27.py")
    mine = tuple(f"{m}.py" for m in new) + ("inventory48.py", "main.py") + later
    for f in sorted(os.listdir(os.path.join(ROOT, "code"))):
        if f.endswith(".py") and f not in mine:
            src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
            for mod in new:
                assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)


def test_frozen_bci27():
    """Release 4.9.0: the frozen check of the leakage and unit-error study (the 42 v4.8 rows plus its plan, CONFIG BCI27
    and build48.py as released in 4.8.2) passes with the values frozen on 2026-12-14; no earlier module imports a 4.9.0
    module."""
    import bci27_settings as bs
    ok, rows = bs.frozen_check()
    for name, expected, actual in rows[-3:]:
        print(f" {name:<42} expected {expected}  actual {actual}  {'ok' if expected == actual else 'DIFFERENT'}")
    assert ok, [r for r in rows if r[1] != r[2]]
    assert (bs.FROZEN_PLAN_HASH, bs.FROZEN_BCI27_SETTINGS_HASH, len(rows)) == (FROZEN_BCI27[0], FROZEN_BCI27[1], 45)
    new = ("bci27_settings", "bci27", "run_bci27", "analysis_bci27")
    for f in sorted(os.listdir(os.path.join(ROOT, "code"))):
        if f.endswith(".py") and f[:-3] not in new and f != "main.py":
            src = open(os.path.join(ROOT, "code", f), encoding="utf-8").read()
            for mod in new:
                assert f"import {mod}" not in src and f"from {mod}" not in src, (f, mod)


FROZEN_BCI27 = ("c77712e92720", "8b6e1aadb433")


if __name__ == "__main__":
    test_frozen()
    test_frozen_v45()
    test_frozen_v47()
    test_frozen_v472()
    test_frozen_v48()
    test_frozen_bci27()
    print("test_frozen: passed")
