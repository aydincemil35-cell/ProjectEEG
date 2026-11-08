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


if __name__ == "__main__":
    test_frozen()
    print("test_frozen: passed")
