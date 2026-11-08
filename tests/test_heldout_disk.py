"""Disk handling of the held-out preparation (code release 4.2.2; code/heldout_disk.py) on fake MNE/MOABB modules:
inventory, deletion of finished candidates' raw data at the start, candidates prepared one after the other with
local raw data first, postponing when the disk is too full, reuse of files in the local NEMAR store, the NEMAR mirror
after a refused (403) download (Weibo2014), Yang2025's archive read in place one subject at a time, removal of a stale
extraction, per-subject deletion including hard-linked store copies, and the two-run rule counted per code release.

    python tests/test_heldout_disk.py
"""
import os
import sys
import io
import json
import shutil
import zipfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402  (first, as main.py)

import fake_moabb  # noqa: E402


def _write(p, data=b"x" * 1000):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data)


def _zip_bytes(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for n, b in members.items():
            zf.writestr(n, b)
    return buf.getvalue()


def _setup_disk(mne):
    """What two interrupted runs left behind."""
    # an excluded candidate (Chang2025) with its download folder and NEMAR store
    _write(os.path.join(mne, "MNE-chang2025-data", "S01", "a.dat"))
    _write(os.path.join(mne, "NEMAR", "nmCHANG", "sourcedata", "S01.zip"))
    # Stieger2021's store: its loader never reads it
    _write(os.path.join(mne, "NEMAR", "nmSTIEGER", "sourcedata", "S1_Session_2.mat"))
    # Brandl2020: three subjects already in the NEMAR store (MOABB's store lookup links them instead of downloading)
    for s in (1, 2, 3):
        for part in ("a", "b"):
            _write(os.path.join(mne, "NEMAR", "nmBRANDL", "sourcedata", f"S{s:03d}_{part}.dat"))
    # Yang2025: its archive in the store (under its figshare file id) and a truncated partial extraction
    top = "WBCIC_SHU Motor Imagery dataset/sourcedata/2C dataset"
    members = {f"{top}/sub-{s:03d}/ses-{ses:02d}/eeg/{f}": f"sub-{s:03d}-ses-{ses:02d}".encode() * 50
               for s in range(1, 13) for ses in (1, 2, 3) for f in ("data.bdf", "evt.bdf")}
    members["WBCIC_SHU Motor Imagery dataset/README.md"] = b"readme"
    _write(os.path.join(mne, "NEMAR", "nmYANG", "sourcedata", "files", "51001884"), _zip_bytes(members))
    _write(os.path.join(mne, "MNE-yang2025-data", top, "sub-005", "ses-01", "eeg", "data.bdf"), b"trunc")
    # Forenzo2023: subject 1's ZIP in the store and a partial extraction of it
    _write(os.path.join(mne, "NEMAR", "nmFORENZO", "sourcedata", "files", "1001"),
           _zip_bytes({f"run{r}.mat": b"r" * 200 for r in (1, 2, 3)}))
    _write(os.path.join(mne, "MNE-forenzo2023-data", "Subject01", "publicData", "run1.mat"), b"r" * 200)
    # a development dataset's raw data, an unrelated folder and an unknown store: never touched
    _write(os.path.join(mne, "MNE-lee2019-mi-data", "sess01_subj01_EEG_MI.mat"))
    _write(os.path.join(mne, "MNE-sample-data", "sample.fif"))
    _write(os.path.join(mne, "NEMAR", "nm999999", "sourcedata", "x.dat"))
    # Weibo2014 on NEMAR: three original archives, no per-subject selection
    pre = {1: "cl", 2: "cyy", 3: "kyf", 4: "lnn", 5: "ls", 6: "ry", 7: "wcf", 8: "wx", 9: "yyx", 10: "zd"}
    groups = [(1, 2, 3, 4), (5, 6, 7), (8, 9, 10)]
    fake_moabb.DEPOSITS["nmWEIBO"] = {"per_subject": False, "files": {
        f"MI_data_{i + 1}.zip": (None, _zip_bytes({f"{pre[s]}.mat": f"weibo-{pre[s]}".encode() for s in g}))
        for i, g in enumerate(groups)} | {"README.txt": (None, b"readme")}}


def run():
    tmp = tempfile.mkdtemp(prefix="projecteeg_v422_disk_")
    try:
        fake_moabb.install(tmp, variant="disk")
        fake_moabb.SEARCH_EXTRA[:] = ["Yang2025"]
        mne = os.path.join(tmp, "mne_data")
        config.set_paths(results_root=os.path.join(tmp, "results"), data_root=os.path.join(tmp, "data"),
                         cache_root=os.path.join(tmp, "cache"))
        config.ensure_dirs()
        import heldout
        import heldout_disk as HD
        heldout.CODE_RELEASE = "4.2.2"     # the held-out preparation is v4.2 code (release 4.2.2); v4.3 does not use it
        heldout.RETRY_SLEEP_S = 0
        HD.YangArchive.MIN_ZIP_BYTES = 1
        heldout.RAW_FIRST_MIN_GB = 0.0          # the fake files are tiny
        _setup_disk(mne)
        # Weibo2014 failed once under code release 4.2.1 (403): not counted any more
        w = heldout.Candidate("Weibo2014")
        w.state.update({"probe_failed_runs": 1, "probe_last_error": "HTTPError: 403 Client Error: Forbidden"})
        w.save()

        # ---- run 1 with too little disk space: some candidates are postponed, nothing counts as a failure ----
        real_free = heldout._free_gb
        heldout._free_gb = lambda: 7.0
        man = heldout.prepare_heldout()
        heldout._free_gb = real_free
        ds = man["datasets"]
        assert "not enough free disk space" in man.get("stopped", ""), man.get("stopped")
        assert ds["Yang2025"]["status"] == "pending" and not heldout.Candidate("Yang2025").state.get("probe_failed_runs")
        log = open(os.path.join(tmp, "results", "logs", "heldout_build.log"), encoding="utf-8").read()
        assert "Yang2025: postponed" in log and "Forenzo2023: postponed" in log, log[-2000:]
        # finished candidates' raw data and Stieger2021's unread store were deleted at the start
        assert not os.path.exists(os.path.join(mne, "NEMAR", "nmSTIEGER")), "Stieger2021's store is never read"
        for keep in ("MNE-lee2019-mi-data", "MNE-sample-data", os.path.join("NEMAR", "nm999999")):
            assert os.path.exists(os.path.join(mne, keep)), keep

        # ---- run 2 with enough space --------------------------------------------------------------------------
        man = heldout.prepare_heldout()
        ds = man["datasets"]
        st = {k: (v["status"], v.get("stage")) for k, v in ds.items()}
        print(" run 2:", st)
        assert "stopped" not in man, man.get("stopped")
        assert st["Chang2025"] == ("excluded", "probe")
        assert st["Forenzo2023"] == ("included", "assembled"), st["Forenzo2023"]
        assert st["Brandl2020"] == ("included", "assembled") and st["Yang2025"] == ("included", "assembled")
        assert st["Weibo2014"] == ("included", "assembled"), ds["Weibo2014"]
        assert ds["Weibo2014"]["download_route"] == "nemar" and ds["Brandl2020"]["download_route"] == "upstream"
        # order: candidates with raw data on disk first
        order = [ln.split("in this order: ")[1].split(" (")[0] for ln in open(os.path.join(tmp, "results", "logs",
                 "heldout_build.log"), encoding="utf-8") if "in this order:" in ln][0].split(", ")
        assert order.index("Yang2025") < order.index("Weibo2014") and order.index("Forenzo2023") < order.index("Stieger2021"), order
        # Brandl2020 subjects 1-3 came from the store, the others were downloaded once each
        assert all(fake_moabb.STORE_HITS.get(("Brandl2020", s), 0) == 2 for s in (1, 2, 3)), fake_moabb.STORE_HITS
        assert all(("Brandl2020", s) not in fake_moabb.DOWNLOADS for s in (1, 2, 3)), fake_moabb.DOWNLOADS
        # Forenzo2023: the partial extraction of subject 1 was redone from the stored ZIP (the fake checks all 3 runs)
        assert fake_moabb.STORE_HITS.get(("Forenzo2023", 1)) == 1 and ("Forenzo2023", 1) not in fake_moabb.DOWNLOADS
        # Yang2025: first sessions only, every subject read from complete files (the truncated one was replaced)
        sess = fake_moabb.YangArchiveFake.SESSIONS_READ
        assert sess and all(ses == 1 for _, ses in sess) and {s for s, _ in sess} == set(range(1, 13)), sess
        # Weibo2014: the probe failure under 4.2.1 is kept for the record but not counted; its small NEMAR copy
        # (no per-subject selection) was fetched once
        assert "Weibo2014: 1 failing run(s) under code release 4.2.1 are kept for the record but not counted (the download code changed in 4.2.2)" in log
        assert fake_moabb.NEMAR_FETCHES.get("nmWEIBO") == 4, fake_moabb.NEMAR_FETCHES
        # nothing of the finished candidates is left; development and unknown folders are untouched
        left = sorted(os.listdir(mne)) + sorted(os.listdir(os.path.join(mne, "NEMAR")))
        print(" left in mne_data:", left)
        assert left == ["MNE-lee2019-mi-data", "MNE-sample-data", "NEMAR", "nm999999"], left
        assert man["complete"], {k: v["status"] for k, v in ds.items()}

        # ---- a leftover folder of a finished candidate is deleted at the start of the next run ------------------
        _write(os.path.join(mne, "MNE-chang2025-data", "late.dat"))
        heldout.prepare_heldout()
        assert not os.path.exists(os.path.join(mne, "MNE-chang2025-data"))

        # ---- --keep-raw keeps everything ------------------------------------------------------------------------
        config.RUNTIME["keep_raw"] = True
        _write(os.path.join(mne, "MNE-chang2025-data", "late.dat"))
        heldout.prepare_heldout()
        assert os.path.exists(os.path.join(mne, "MNE-chang2025-data"))
        config.RUNTIME["keep_raw"] = False
        print("test_heldout_disk: all checks passed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
