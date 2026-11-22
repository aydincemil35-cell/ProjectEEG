"""v4.7 readers and checks without MNE (code/loaders47.py): window arithmetic, EDF reader, events.tsv rules, MAT detection,
pinned listings and downloads.

    python tests/test_v47_loaders.py

1. window_slice equals the window of data_io._moabb_subject_arrays (session2._crop) for every length 1-2000 at 160 Hz;
   n_times_in_window is MOABB's formula; the analysis window is 560 samples for a 0-4 s epoch at 1000 and at 250 Hz.
2. read_edf: digital-to-physical scaling (a sine read back within half a quantisation step), the 'EDF Annotations'
   signal skipped, a channel with blank calibration fields marked invalid, the record count taken from the file size
   when the header says -1.
3. run_events: exact duplicate rows collapsed and counted, feet/rest kept for the audit but not as trials, onsets less
   than 4.0 s apart flagged, labels from value when trial_type is n/a; ma2022_events: onsets on the EDF timeline,
   consecutive windows, and a file that fits neither (AuditError).
4. mat_trials: the data array found in any axis order, labels 1/2 and 0/1; two candidate arrays or labels with other
   values fail; mat_crosscheck passes on the same data and fails on a 2% change.
5. fetch: size and MD5 checked (figshare), S3 ETag MD5 checked, a wrong file refused and removed, a correct file in
   place not fetched again, a listing size that differs accepted only when the server's length and MD5 confirm the file;
   openneuro_listing sends the pinned snapshot query and refuses another tag.
"""
import os
import sys
import json
import hashlib
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
sys.path.insert(0, HERE)
import config  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import loaders47 as L  # noqa: E402
import fake_v47_sources as fs  # noqa: E402


def test_window():
    import session2
    for n in range(1, 2001):
        X = np.zeros((1, 1, n), np.float32)
        a, b = L.window_slice(n, 160.0)
        Xc, _ = session2._crop(X, ["left_hand"], 0.5, 4.0, 160.0)
        assert Xc.shape[2] == b - a, n
    assert L.n_times_in_window(0.0, 4.0, 160.0) == 641 and L.n_times_in_window(0.0, 4.0 - 1 / 250, 160.0) == 640
    assert L.n_times_in_window(2.0, 6.0, 160.0) == 641
    for sf, tmax in ((1000.0, 4.0), (250.0, 4.0 - 1 / 250)):
        n_native = int(round(tmax * sf)) + 1
        n_res = min(int(round(n_native * 160.0 / sf)), L.n_times_in_window(0.0, tmax, 160.0))
        a, b = L.window_slice(n_res, 160.0)
        assert b - a == 560, (sf, n_res, a, b)
    print(" 1. window arithmetic as data_io / MOABB; 560 samples at 1000 and 250 Hz")


def test_edf():
    tmp = tempfile.mkdtemp(prefix="pe_v47_edf_")
    sf = 50.0
    t = np.arange(400) / sf
    data = np.stack([100 * np.sin(2 * np.pi * 3 * t + k) for k in range(len(fs.MA_CH))])
    p = os.path.join(tmp, "a.edf")
    phys = fs.write_edf(p, fs.MA_CH, data, sf, blank=("A2",))
    e = L.read_edf(p)
    assert e["labels"] == fs.MA_CH and all(f == sf for f in e["sfreq"])
    i = fs.MA_CH.index("C3")
    q = e["quant_uV"][i]
    assert np.max(np.abs(e["data"][i] * 1e6 - phys[i])) < 1e-6 and np.max(np.abs(e["data"][i] * 1e6 - data[i])) <= q / 2 + 1e-9
    assert e["valid"][fs.MA_CH.index("A2")] is False and np.all(np.isnan(e["data"][fs.MA_CH.index("A2")]))
    b = bytearray(open(p, "rb").read())
    b[236:244] = b"-1      "
    p2 = os.path.join(tmp, "b.edf")
    open(p2, "wb").write(bytes(b))
    e2 = L.read_edf(p2)
    assert e2["n_records"] == 8 and np.array_equal(e2["data"][i], e["data"][i])
    print(f" 2. EDF reader: scaling within half a step ({q:.4f} uV), annotations skipped, blank calibration invalid, n_records -1")


def test_events():
    import v47_settings as v7
    v7.V47["mat_crosscheck"]["samples"] = 200          # small test files: 50 Hz, 200 samples per stored trial
    rows = [["3.0", "0", "left_hand", 1, 3000], ["3.0", "0", "left_hand", 1, 3000], ["9.0", "0", "feet", 3, 9000],
            ["15.0", "0", "right_hand", 2, 15000], ["18.0", "0", "n/a", 2, 18000]]
    df = pd.DataFrame(rows, columns=["onset", "duration", "trial_type", "value", "sample"]).astype(str)
    ev, labs, aud = L.run_events(df, 1000.0, first_samp=7)
    assert aud["rows"] == 5 and aud["duplicates_collapsed"] == 1 and aud["class_events"] == 4 and aud["left_right"] == 3
    assert ev[:, 0].tolist() == [3007, 15007, 18007] and ev[:, 2].tolist() == [1, 2, 2]
    assert aud["min_gap_s"] == 3.0 and not aud["gaps_ok"] and aud["increasing"]
    win = 200
    n = 6
    df2 = pd.DataFrame({"onset": [f"{4.0 * k:.3f}" for k in range(n)], "trial_type": ["left_hand", "right_hand"] * 3,
                        "value": ["1", "2"] * 3})
    ev2, a2 = L.ma2022_events(df2, n * win, 50.0)
    assert a2["mode"] == "onsets" and ev2[:, 0].tolist() == [k * win for k in range(n)] and a2["gaps_ok"]
    df3 = df2.assign(onset=[f"{2.0 + 8.0 * k:.3f}" for k in range(n)])
    ev3, a3 = L.ma2022_events(df3, n * win, 50.0)
    assert a3["mode"] == "consecutive windows" and ev3[:, 0].tolist() == [k * win for k in range(n)]
    df4 = pd.DataFrame({"sample": [str(k * win) for k in range(n)], "trial_type": ["1", "2"] * 3})
    ev4, a4 = L.ma2022_events(df4, n * win, 50.0)          # no onset column; numeric trial_type read as value
    assert a4["mode"] == "onsets" and ev4[:, 2].tolist() == [1, 2] * 3
    try:
        L.ma2022_events(df3, n * win + 7, 50.0)
        raise AssertionError("must fail")
    except L.AuditError:
        pass
    print(" 3. events.tsv: duplicates collapsed, labels, gaps; Ma2022 onsets / consecutive windows / refusal")


def test_mat():
    import v47_settings as v7
    v7.V47["mat_crosscheck"]["samples"] = 200
    rng = np.random.default_rng(1)
    D = rng.standard_normal((70, 32, 200))
    y = rng.integers(1, 3, 70).astype(float)
    for perm in ((0, 1, 2), (2, 1, 0), (1, 2, 0)):
        d, yy, names = L.mat_trials({"x": np.transpose(D, perm), "lab": y, "fs": 50.0}, 70, 32, 200)
        assert np.array_equal(d, D) and np.array_equal(yy, (y == 2).astype(int)) and names == ("x", "lab")
    _, yy, _ = L.mat_trials({"x": D, "lab": y - 1}, 70, 32, 200)
    assert np.array_equal(yy, (y == 2).astype(int))
    for bad in ({"x": D, "z": D, "lab": y}, {"x": D, "lab": y + 3}, {"x": D}):
        try:
            L.mat_trials(bad, 70, 32, 200)
            raise AssertionError(bad.keys())
        except L.AuditError:
            pass
    sf = 50.0
    data = 8 * rng.standard_normal((32, 70 * 200))
    tmp = tempfile.mkdtemp(prefix="pe_v47_mat_")
    phys = fs.write_edf(os.path.join(tmp, "m.edf"), fs.MA_CH, data, sf)
    edf = L.read_edf(os.path.join(tmp, "m.edf"))
    trials = np.stack([phys[:, k * 200:(k + 1) * 200] for k in range(70)])
    ev = np.array([[k * 200, 0, int(y[k])] for k in range(70)])
    grid = ["FC1", "C3", "C4"]
    ok, rec = L.mat_crosscheck(edf, ev, (y == 2).astype(int), {"data": trials.astype(np.float32), "labels": y}, grid)
    assert ok and rec["max_diff_sd"] < 1e-5, rec
    ok, rec = L.mat_crosscheck(edf, ev, (y == 2).astype(int), {"data": (trials * 1.02).astype(np.float32), "labels": y}, grid)
    assert not ok and "differs" in rec["reason"]
    ok, rec = L.mat_crosscheck(edf, ev, (y == 2).astype(int), {"data": (trials * 1e-6).astype(np.float64), "labels": y}, grid)
    assert ok and rec["mat_unit"].startswith("volts"), rec
    print(" 4. MAT detection (axis order, label coding, ambiguity) and the cross-check (same, 2% off, volts)")


def test_fetch():
    tmp = tempfile.mkdtemp(prefix="pe_v47_fetch_")
    server = fs.Server(tmp)
    a = os.path.join(tmp, "a.bin")
    open(a, "wb").write(os.urandom(3000))
    server.add_ds("sub-01/x.eeg", a)
    server.add_fs("y.edf", a)
    L._urlopen = server.urlopen
    lst = L.openneuro_listing("ds007221", "1.0.3", "https://openneuro.fake/crn/graphql")
    assert lst[0]["filename"] == "sub-01/x.eeg" and lst[0]["size"] == 3000
    try:
        L.openneuro_listing("ds007221", "1.0.2", "https://openneuro.fake/crn/graphql", retries=1)
        raise AssertionError("another tag must be refused")
    except (RuntimeError, AssertionError) as ex:
        assert "failed" in str(ex) or "1.0.3" in str(ex)
    dest = os.path.join(tmp, "dl", "x.eeg")
    r = L.fetch(lst[0], dest)
    assert r["source"] == "downloaded" and r["md5_checked"] and L.file_md5(dest) == L.file_md5(a)
    server.requests.clear()
    assert L.fetch(lst[0], dest)["source"] == "already in place" and not server.requests
    os.remove(dest)
    r = L.fetch(dict(lst[0], size=2990), dest)          # the API size differs; the server's length and MD5 confirm the file
    assert r["listing_size_differs"] and L.file_md5(dest) == L.file_md5(a)
    server.corrupt.add(lst[0]["urls"][0])
    os.remove(dest)
    try:
        L.fetch(lst[0], dest)
        raise AssertionError("an ETag mismatch must be refused")
    except RuntimeError as ex:
        assert "ETag" in str(ex) and not os.path.exists(dest) and not os.path.exists(dest + ".part")
    flist, meta = L.figshare_listing("https://api.figshare.com/v2/articles/19228725/versions/1")
    assert meta["version"] == 1 and flist[0]["md5"] == L.file_md5(a)
    bad = dict(flist[0], md5="0" * 32)
    try:
        L.fetch(bad, os.path.join(tmp, "dl", "y.edf"))
        raise AssertionError("an MD5 mismatch must be refused")
    except RuntimeError as ex:
        assert "MD5" in str(ex)
    short = dict(flist[0], size=2999)
    try:
        L.fetch(short, os.path.join(tmp, "dl", "z.edf"))
        raise AssertionError("a size mismatch must be refused")
    except RuntimeError as ex:
        assert "bytes" in str(ex)
    print(" 5. listings and downloads: pinned query, size, MD5, ETag, file in place kept")


if __name__ == "__main__":
    L.time.sleep = lambda s: None
    test_window()
    test_edf()
    test_events()
    test_mat()
    test_fetch()
    print("test_v47_loaders: passed")
