"""Release 4.4.2 invariants.

1. The key of every finished evaluation unit includes a hash of config.py, data_io.py, models.py, evaluation.py and
   stats.py (stages.CORE_MODULES) and the config hash. The locked v4.4.0 run recorded core code hash 082256fdf884 and
   config hash 6327a92b59e8 (its logs/provenance.json). They must stay the same, or the corrected analysis would
   recompute every unit of the locked run instead of reloading it.
2. The release number comes from code/release.py.
3. reference/v4.4.0/v44_manifest.json gives its recorded hash, and the declared correction names that manifest.
"""
import os
import sys
import json
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))

import config  # noqa: E402
import release  # noqa: E402

LOCKED_CORE_CODE_HASH = "082256fdf884"     # logs/provenance.json of the locked v4.4.0 run
LOCKED_CONFIG_HASH = "6327a92b59e8"


def main():
    from stages import CORE_MODULES
    core = hashlib.sha256(json.dumps(config.code_file_hashes(list(CORE_MODULES)), sort_keys=True).encode()).hexdigest()[:12]
    assert core == LOCKED_CORE_CODE_HASH, f"core code hash {core} != {LOCKED_CORE_CODE_HASH}: a core module changed"
    assert config.get_config_hash() == LOCKED_CONFIG_HASH, config.get_config_hash()
    print(f" 1. unit keys as in the locked run: core code {core}, config {config.get_config_hash()}")
    assert release.CODE_RELEASE == config.CODE_RELEASE and release.CODE_RELEASE in ("4.4.2", "4.4.3", "4.5.0", "4.5.1", "4.5.2", "4.5.3", "4.5.4", "4.5.5", "4.6.0", "4.7.0", "4.7.1", "4.7.2", "4.8.0", "4.8.1", "4.8.2", "4.9.0", "4.9.1", "4.9.2", "4.9.3"), (release.CODE_RELEASE, config.CODE_RELEASE)   # 4.4.3, 4.5.0 and 4.5.1 keep the 4.4.2 core
    import poolc
    import report44
    assert poolc.CODE_RELEASE == report44.CODE_RELEASE == release.CODE_RELEASE
    print(f" 2. code release {release.CODE_RELEASE} from code/release.py (the 4.4.2 core is unchanged)")
    ref = poolc.locked_reference_manifest()
    assert ref is not None and ref["manifest_hash"] == "e7651fe14ccc", ref and ref.get("manifest_hash")
    assert poolc.CORRECTIONS["Zhou2020"]["locked_manifest"] == ref["manifest_hash"]
    z = ref["datasets"]["Zhou2020"]
    assert z["status"] == "included" and len(z["subjects_included"]) == 16, z
    for f in ("v44_lock.json", "v44_pools.json", "V44_confirmatory_tests.csv"):
        assert os.path.exists(os.path.join(poolc.LOCKED_REFERENCE, f)), f
    lock = json.load(open(os.path.join(poolc.LOCKED_REFERENCE, "v44_lock.json")))
    assert lock["manifest_hash"] == ref["manifest_hash"]
    print(" 3. reference/v4.4.0: manifest e7651fe14ccc (hash recomputed), lock and tests present; the declared correction "
          "names it")
    print("test_release_442: passed")


if __name__ == "__main__":
    main()
