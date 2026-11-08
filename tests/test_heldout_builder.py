"""Held-out preparation (code/heldout.py) on fake MNE/MOABB modules (tests/fake_moabb.py): eligibility steps,
per-subject build and raw-file deletion without re-download, resume, retries, assembly into a checkpoint that
data_io.load_dataset reads back, manifest hash and the lock.

    python tests/test_heldout_builder.py
"""
import os
import sys
import json
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402  (first, as main.py)
import numpy as np  # noqa: E402

import fake_moabb  # noqa: E402


def run():
    tmp = tempfile.mkdtemp(prefix="projecteeg_v42_heldout_")
    try:
        fake_moabb.install(tmp)
        config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                         cache_root=os.path.join(tmp, "cache"))
        config.ensure_dirs()
        import heldout
        import data_io
        heldout.RETRY_SLEEP_S = 0
        heldout.CODE_RELEASE = "4.2.2"     # the held-out preparation is v4.2 code (release 4.2.2); v4.3 does not use it
        fake_moabb.FAIL_ONCE.add(("Brandl2020", 3))
        fake_moabb.FAIL_ALWAYS.add(("Weibo2014", 7))
        skip = {"Stieger2021": "download size (test)"}

        man = heldout.prepare_heldout(skip=skip)
        ds = man["datasets"]
        st = {k: (v["status"], v.get("stage")) for k, v in ds.items()}
        print(" first run:", st)
        assert st["Ma2022"] == ("excluded", "metadata") and "not in" in ds["Ma2022"]["reason"]
        assert st["Zhou2016"] == ("excluded", "metadata")
        assert st["Schirrmeister2017"] == ("excluded", "metadata") and "not motor imagery" in ds["Schirrmeister2017"]["reason"]
        assert st["Stieger2021"] == ("excluded", "declared") and ds["Stieger2021"]["reason"].startswith("practical")
        assert st["GrosseWentrup2009"] == ("excluded", "probe") and "grid channels" in ds["GrosseWentrup2009"]["reason"]
        assert st["Chang2025"] == ("excluded", "probe") and "(< 60)" in ds["Chang2025"]["reason"]
        assert st["Forenzo2023"] == ("excluded", "probe")
        assert st["Brandl2020"] == ("included", "assembled"), st["Brandl2020"]          # recovered from one network error
        assert st["NewMI2026"] == ("included", "assembled") and ds["NewMI2026"]["found_by"] == "MOABB dataset search"
        assert "Dreyer2023A" not in ds and "BNCI2014001" not in ds and "Cho2017" not in ds
        assert st["Weibo2014"][0] == "pending" and not man["complete"], "subject 7 keeps failing: dataset must stay pending"
        assert st["BrokenMI2026"] == ("error", "probe") and "simulated broken loader" in ds["BrokenMI2026"]["error"], ds["BrokenMI2026"]
        assert man["download_provider"].startswith("upstream;") and os.environ.get("MOABB_DOWNLOAD_PROVIDER") is None
        # downloads of excluded candidates are deleted; nothing of finished candidates is left
        mne_dir = os.path.join(tmp, "mne_data")
        for gone in ("GrosseWentrup2009", "Chang2025", "Forenzo2023", "Brandl2020", "NewMI2026", "BrokenMI2026"):
            assert not os.path.exists(os.path.join(mne_dir, gone)), gone
        # deleted raw files were never downloaded twice
        shared_dl = fake_moabb.DOWNLOADS.pop(("Brandl2020", "shared"), 0)
        assert shared_dl <= 2, shared_dl       # the shared file is fetched again at most once (after the probe subject)
        broken_dl = fake_moabb.DOWNLOADS.pop(("BrokenMI2026", 1), 0)
        assert broken_dl == 2, broken_dl         # partial downloads are deleted between the two probe attempts
        assert all(n == 1 for n in fake_moabb.DOWNLOADS.values()), fake_moabb.DOWNLOADS
        left = [f for d, _, fs in os.walk(os.path.join(tmp, "mne_data")) for f in fs]
        assert not any("Brandl2020" in os.path.join(d, f) for d, _, fs in os.walk(os.path.join(tmp, "mne_data")) for f in fs), left

        dl_before = dict(fake_moabb.DOWNLOADS)
        # a run with too little disk space stops cleanly before downloading and counts nothing as a failure
        real_free = heldout._free_gb
        heldout._free_gb = lambda: 3.0
        man_low = heldout.prepare_heldout(skip=skip)
        heldout._free_gb = real_free
        assert "not enough free disk space" in man_low.get("stopped", ""), man_low.get("stopped")
        assert man_low["datasets"]["BrokenMI2026"]["status"] != "excluded"          # the stop is not counted as a failure
        assert heldout.Candidate("BrokenMI2026").state.get("probe_failed_runs") == 1
        man2 = heldout.prepare_heldout(skip=skip)                  # second run: subject 7 reaches 4 attempts
        ds2 = man2["datasets"]
        assert "stopped" not in man2
        assert ds2["BrokenMI2026"]["status"] == "excluded" and ds2["BrokenMI2026"]["reason"].startswith("build failed"), ds2["BrokenMI2026"]
        assert not os.path.exists(os.path.join(tmp, "mne_data", "Weibo2014")), "Weibo2014 downloads must be deleted once it is final"
        assert ds2["Weibo2014"]["status"] == "included", ds2["Weibo2014"]
        excl = {int(x["subject"]): x for x in ds2["Weibo2014"]["subjects_excluded"]}
        assert set(excl) == {5, 7} and excl[5]["trials"] == 40 and "build failed" in excl[7]["reason"], excl
        assert ds2["Weibo2014"]["n_subjects_included"] == 10
        assert man2["complete"], {k: v["status"] for k, v in ds2.items()}
        assert all(fake_moabb.DOWNLOADS[k] == v for k, v in dl_before.items()), "finished subjects must not be downloaded again"
        assert ds2["Brandl2020"]["checkpoint_sha256"] == ds["Brandl2020"]["checkpoint_sha256"]

        # checkpoints read back through the normal loader: channel order, first session only, window crop
        for name, n_sub, samples in (("Weibo2014", 10, 560), ("Brandl2020", 11, 560), ("NewMI2026", 10, 400)):
            X, y, groups, ch, info = data_io.load_dataset(name)
            assert ch == fake_moabb.GRID, (name, ch)
            assert X.shape[1:] == (21, samples), (name, X.shape)
            assert len(np.unique(groups)) == n_sub, (name, np.unique(groups))
            per = [int(np.sum(groups == g)) for g in np.unique(groups)]
            assert set(per) == {80}, (name, per)                       # 80 trials of the first session only
            means = X.mean(axis=(0, 2))
            assert np.allclose(means, np.arange(1, 22), atol=1e-4), (name, means[:5])   # value = grid index + 1 uV
            assert X.min() > 0, "the first 0.5 s must be cropped"
            assert np.mean(y == 1) == 0.5
        # manifest hash stable on a no-op run; lock freezes the manifest
        h = man2["manifest_hash"]
        man3 = heldout.prepare_heldout(skip=skip)
        assert man3["manifest_hash"] == h
        import confirmatory as cf
        ok, lock = cf.check_or_write_lock(man3, heldout.plan_hash())
        assert ok and lock["manifest_hash"] == h
        man4 = heldout.prepare_heldout(skip={})                     # a later change of the declared exclusions is ignored
        assert man4["manifest_hash"] == h and man4["datasets"]["Stieger2021"]["status"] == "excluded"
        bad = dict(man3, manifest_hash="different")
        ok2, _ = cf.check_or_write_lock(bad, heldout.plan_hash())
        assert not ok2
        print(" manifest:", json.dumps({k: v["status"] for k, v in man4["datasets"].items()}))
        heldout.print_manifest(man4)
        # Windows rename behaviour: a rename onto an existing file replaces it inside the build environment only
        a, b = os.path.join(tmp, "a.bin"), os.path.join(tmp, "b.bin")
        open(a, "w").write("new")
        open(b, "w").write("old")

        def strict_rename(src, dst, *x, **k):
            if os.path.exists(dst):
                raise FileExistsError(dst)
            return os.replace(src, dst)
        real_rename = os.rename
        os.rename = strict_rename
        try:
            with heldout._DownloadEnvironment(force_rename_fix=True):
                os.rename(a, b)
                assert os.environ["MOABB_DOWNLOAD_PROVIDER"] == "upstream"
            assert open(b).read() == "new" and not os.path.exists(a)
            assert os.rename is strict_rename          # restored on exit
            open(a, "w").write("x")
            try:
                os.rename(a, b)
                raise AssertionError("outside the build environment the strict rename must still fail")
            except FileExistsError:
                pass
        finally:
            os.rename = real_rename
        print("test_heldout_builder: all checks passed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
