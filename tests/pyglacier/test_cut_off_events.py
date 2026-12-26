"""Events MUSIC stopped at the edge of its grid (jet_hit_boundary, bg_hit_boundary): no reader and
no converter returns them (pyglacier.hadrons_h5.cut_off)."""
import warnings

import numpy as np
import pytest

h5py = pytest.importorskip("h5py")
pytest.importorskip("hdf5plugin")

from pyglacier import hadrons_h5 as H  # noqa: E402

BINS = np.array([[20.0, 40.0], [40.0, 60.0]])


def _had(n, value):
    p = np.zeros((n, 4), np.float32)
    p[:, 0], p[:, 1] = value, 0.5
    return {"pid": np.full(n, 211, np.int32), "pstat": np.full(n, 11, np.int32), "p": p,
            "x": np.zeros((n, 4), np.float32)}


def _job(folder, name="A_seed0001", jet=(0, 1, 0, 0), bg=(0, 0, 0, 0), units=(0, 0, 1, 1), uuid="u1",
         flags=True):
    """Four events, two per background; event e has e + 1 hadrons per bulk sample."""
    stem = str(folder / name)
    at = {"hadrons_only": True, "source_uuid": uuid, "prod_seed": 1, "pthat_bins": BINS}
    rows = [dict({"bg_unit": u, "pthat_bin": e % 2, "pthat": 30.0},
                 **({"jet_hit_boundary": jet[e], "bg_hit_boundary": bg[e]} if flags else {}))
            for e, u in enumerate(units)]
    for tag, n in (("bulk_jet", 2), ("jet_frag", 1)):
        with H.HadronH5Writer(f"{stem}_hadrons_{tag}.h5", tag=tag, n_samples=n, attrs=at,
                              initiators=True) as w:
            for e, row in enumerate(rows):
                w.append_unit([_had(e + 1, 10 * e + k) for k in range(n)], np.zeros((1, 11)),
                              unit=e, event=e, seed=e, **row)
    with H.HadronH5Writer(f"{stem}_hadrons_bulk_bg.h5", tag="bulk_bg", n_samples=2, attrs=at) as w:
        for u in sorted(set(units)):
            w.append_unit([_had(1, 100 + u)] * 2, unit=u, event=units.index(u), seed=u)
    return stem


def test_rule():
    assert H.cut_off({"pthat": [1.0]}) is None
    nan = float("nan")                                  # not set in a particlize file
    assert H.cut_off({"jet_hit_boundary": [0, 1, nan]}).tolist() == [False, True, False]
    # a background's flag holds for all its events
    t = {"jet_hit_boundary": [0] * 4, "bg_hit_boundary": [0, 0, 1, 0], "bg_unit": [0, 0, 1, 1]}
    assert H.cut_off(t).tolist() == [False, False, True, True]


def test_campaign_reader_has_no_number_for_them(tmp_path):
    a, b = _job(tmp_path), _job(tmp_path, "A_seed0002", jet=(1, 0, 0, 0), uuid="u2")
    with pytest.warns(RuntimeWarning, match="2 of 8 events left out") as rec:
        r = H.HadronFileReader(str(tmp_path))
    assert any("A_seed0001 event 1, A_seed0002 event 0" in str(w.message) for w in rec)
    assert any(w.filename == __file__ for w in rec if "left out" in str(w.message))
    with r:
        assert r.n_events == 6 and r.left_out() == [(a, 1), (b, 0)]
        assert [r.locate(g) for g in r.events()] == [(0, 0), (0, 2), (0, 3), (1, 1), (1, 2), (1, 3)]
        assert [r.global_event(*r.locate(g)) for g in range(6)] == list(range(6))
        with pytest.raises(H.CutOffEventError):
            r.global_event(0, 1)
        with pytest.raises(IndexError):
            r.locate(6)
        # the numbers of the hadrons: e + 1 in event e
        want = [1, 3, 4, 2, 3, 4]
        assert [len(r.jet_event(g, 0, fragments=False)["pid"]) for g in range(6)] == want
        assert r.total("bulk_jet")[0] == pytest.approx(np.mean(want))
        assert r.total("jet_frag", events=[1, 2])[0] == pytest.approx(3.5)
        assert r.total("bulk_jet", mask=lambda ev, info: np.full(len(ev), info.local_event == 2)
                       )[0] == pytest.approx(1.0)
        for paired in (False, True):
            d, _ = r.jet_minus_background("pt", [0, 1], paired=paired)
            assert d[0] == pytest.approx(np.mean(want) - 1)
        arr = r.hadron_array("bulk_jet", samples=0)
        assert arr.info["units"]["local_event"].tolist() == [0, 2, 3, 1, 2, 3]
        assert np.diff(arr.sample_offsets).tolist() == want
        assert r.pthat_bin_events(1).tolist() == [2, 3, 5]
        assert [r.event_info(g).pthat_bin for g in r.pthat_bin_events(1)] == [1, 1, 1]


def test_a_cut_off_background_takes_its_events_along(tmp_path):
    _job(tmp_path, jet=(0,) * 4, bg=(1, 0, 0, 0))
    with pytest.warns(RuntimeWarning, match="2 of 4 events left out"):
        r = H.HadronFileReader(str(tmp_path))
    assert r.n_events == 2 and r.total("bulk_bg")[0] == pytest.approx(1.0)
    r.close()


def test_single_files(tmp_path):
    from pyglacier.hadron_array import HadronArray

    stem = _job(tmp_path)
    path = f"{stem}_hadrons_bulk_jet.h5"
    with pytest.warns(RuntimeWarning, match="1 of 4 events left out.*event 1"):
        h = H.Hadrons.from_h5(path)
    assert h.n_units == 3 and h.units["unit"].tolist() == [0, 2, 3]
    assert h.total()[0] == pytest.approx((1 + 3 + 4) / 3)
    with pytest.warns(RuntimeWarning, match="left out"):
        arr = HadronArray.from_h5(path, units=slice(0, 2))
    assert arr.info["units"]["unit"].tolist() == [0]
    assert H.Hadrons.from_h5(path, _every_unit=True).n_units == 4
    with H.HadronFile(path) as hf:
        assert hf.cut_off.tolist() == [False, True, False, False]
        assert len(hf.sample_event(2, 0)["pid"]) == 3
        with pytest.raises(H.CutOffEventError, match="event 1 was cut off"):
            hf.sample_event(1, 0)
    with H.JetEvents.from_stem(stem) as je:
        with pytest.warns(RuntimeWarning, match="1 of 4"):
            assert je.events() == [0, 2, 3]
        assert len(je.jet_event(2, 1)["pid"]) == 6
        for get in (je.jet_event, je.background_event):
            with pytest.raises(H.CutOffEventError):
                get(1, 0)
    with h5py.File(path) as f:
        assert H.read_units(f, 1)["counts"].tolist() == [2]
        with pytest.raises(H.CutOffEventError):
            H.read_units(f, 4)
        with pytest.warns(RuntimeWarning, match="left out"):
            u = H.whole_units(f, 4)
        assert u.tolist() == [0, 2, 3] and H.read_units(f, u)["counts"].tolist() == [2, 6, 8]
        p, counts = H.unit_momenta(f, u)
        assert counts.tolist() == [2, 6, 8] and len(p) == 16


def test_nothing_changes_without_such_events(tmp_path):
    for sub, kw in (("flags", dict(jet=(0,) * 4)), ("old", dict(flags=False))):
        (tmp_path / sub).mkdir()
        stem = _job(tmp_path / sub, **kw)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with H.HadronFileReader(str(tmp_path / sub)) as r:
                assert r.n_events == 4 and r.left_out() == [] and r.locate(1) == (0, 1)
                assert r.total("bulk_jet")[0] == pytest.approx(2.5)
            assert H.Hadrons.from_h5(f"{stem}_hadrons_bulk_jet.h5").n_units == 4
            with H.JetEvents.from_stem(stem) as je:
                assert je.events() == [0, 1, 2, 3]


def test_root_converter(tmp_path):
    from pyglacier import h5_to_root as r2
    from pyglacier import root_out

    stem = _job(tmp_path)
    with pytest.warns(RuntimeWarning, match="left out"):
        c = root_out.load_columns(f"{stem}_hadrons_bulk_jet.h5")
    assert sorted(set(c["event"].tolist())) == [0, 2, 3] and len(c["pid"]) == 16
    ev, _ = r2.event_table(stem, ["bulk_jet", "bulk_bg", "jet_frag"])
    assert ev["event"].tolist() == [0, 1, 2, 3] and ev["jet_hit_boundary"].tolist() == [0, 1, 0, 0]
    assert ev["n_samples_jet"].tolist() == [2, 0, 2, 2] and ev["n_samples_frag"].tolist() == [1, 0, 1, 1]
    assert ev["n_samples_bg"].tolist() == [2] * 4
