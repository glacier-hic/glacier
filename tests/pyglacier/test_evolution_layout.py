"""
tests/pyglacier/test_evolution_layout.py -- the writers' files read back through
pyglacier.evolution_layout (and rechunk_h5 keeps them intact).

Each writer writes a small file -- FnoH5Writer as H5BulkWriter uses it (one evolution),
FnoH5Writer with a second evolution (a pair), PairH5Writer with full and with shared
backgrounds -- and the layout module must find the same evolutions, freeze-out frames,
grid and background owners the writer put there. A format change in a writer that the
layout module does not follow fails here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

h5py = pytest.importorskip("h5py")
pytest.importorskip("scipy")

from pyglacier import evolution_layout as el                       # noqa: E402
from pyglacier.fno_h5_writer import SCALAR_KEYS                     # noqa: E402
from test_h5_bulk import write_two_ragged_events                    # noqa: E402
from test_pair_h5 import _pair_file, _reused_run                    # noqa: E402


def test_a_hydro_file_has_one_evolution_and_its_written_frames(tmp_path):
    p = tmp_path / "hydro.h5"
    src, payload = write_two_ragged_events(p, ntaus=(4, 7))
    with h5py.File(p, "r") as f:
        assert el.evolution_names(f) == ["arr"]
        assert el.freezeout_convention(f.attrs) == "frames_written"
        live = el.live_frames(f, "arr")
        assert list(live) == [4, 7]
        for e, n in enumerate(live):                  # nothing after the live frames
            assert not np.any(f["arr"][e, ..., n:])
            assert np.all(f["arr"][e, 0, ..., n - 1] > 0)
        g = el.grid(f.attrs)
        assert set(g) <= set(SCALAR_KEYS) and {"nx", "dx", "tau_min", "dtau"} <= set(g)
        assert g["dtau"] == pytest.approx(src.dtau)
        el.check_evolution(f, p, "arr")
        with pytest.raises(KeyError, match="evolutions here"):
            el.check_evolution(f, p, "arr_bg")
        assert el.background_ids(f, 2) is None and el.unique_bg_indices(f, 2) is None


def test_a_pair_has_two_legs_each_with_its_own_freezeout(tmp_path):
    p = _pair_file(tmp_path / "pair.h5", n_jet=6, n_bg=4)
    with h5py.File(p, "r") as f:
        assert sorted(el.evolution_names(f)) == ["arr", "arr_bg"]
        assert el.freezeout_names("arr_bg") == ("ntau_freezeout_bg", "tau_freezeout_bg")
        assert list(el.live_frames(f, "arr")) == [6]
        assert list(el.live_frames(f, "arr_bg")) == [4]
        for k in el.resolve_keys("both"):
            el.check_evolution(f, p, k)


@pytest.mark.parametrize("layout", ["full", "shared"])
def test_pair_writer_backgrounds_and_owners(tmp_path, layout):
    p, w = _reused_run(tmp_path, layout, bg_layout=layout)
    with h5py.File(p, "r") as f:
        n = f["arr"].shape[0]
        assert list(el.background_ids(f, n)) == [0, 0, 0, 3, 3]
        assert list(el.unique_bg_indices(f, n)) == [0, 3]
        assert sorted(el.evolution_names(f)) == ["arr", "arr_bg"]     # never the store
        assert f["arr_bg"].is_virtual == (layout == "shared")
        if layout == "shared":
            with pytest.raises(ValueError, match="store behind the row view"):
                el.check_evolution(f, p, "arr_bg_store")
        el.check_evolution(f, p, "arr_bg")
        live_bg = el.live_frames(f, "arr_bg")
        assert list(live_bg) == [3, 3, 3, 4, 4]


def test_both_layouts_read_the_same(tmp_path):
    pf, _ = _reused_run(tmp_path, "full", bg_layout="full")
    ps, _ = _reused_run(tmp_path, "shared", bg_layout="shared")
    with h5py.File(pf, "r") as a, h5py.File(ps, "r") as b:
        for k in ("arr", "arr_bg"):
            np.testing.assert_array_equal(a[k][:], b[k][:])
            np.testing.assert_array_equal(el.live_frames(a, k), el.live_frames(b, k))


def test_a_file_without_the_convention_counts_one_frame_more(tmp_path):
    p = tmp_path / "legacy.h5"
    write_two_ragged_events(p, ntaus=(4, 7))
    with h5py.File(p, "r+") as f:                  # as RootBulkWriter / fast_data wrote it
        del f.attrs["freezeout_convention_id"]
        f["ntau_freezeout"][:] = f["ntau_freezeout"][:] + 1
    with h5py.File(p, "r") as f:
        assert el.freezeout_convention(f.attrs) == "legacy_plus_one"
        assert list(el.live_frames(f, "arr")) == [4, 7]
    with pytest.raises(ValueError, match="unknown freezeout_convention_id"):
        el.freezeout_offset({"freezeout_convention_id": "frames_seen"})


def test_resolve_keys_and_unique_bg():
    assert el.resolve_keys("arr") == ("arr",)
    assert el.resolve_keys("both") == ("arr_bg", "arr")
    assert el.resolve_unique_bg(("arr_bg", "arr"), None) == (True, False)
    assert el.resolve_unique_bg(("arr_bg", "arr"), {"arr": True}) == (True, True)
    with pytest.raises(ValueError):
        el.resolve_keys(["both", "arr"])
    with pytest.raises(ValueError):
        el.resolve_unique_bg(("arr",), {"arr_bg": True})


def test_rechunk_keeps_a_shared_layout_file_and_its_views(tmp_path):
    from pyglacier.rechunk_h5 import frame_chunked, rechunk

    p, _ = _reused_run(tmp_path, "shared", bg_layout="shared")
    # make it whole-event chunked, as fast_data / converted files are
    q = tmp_path / "whole.h5"
    with h5py.File(p, "r") as fi, h5py.File(q, "w") as fo:
        fo.attrs.update(fi.attrs)
        for name, obj in fi.items():
            if isinstance(obj, h5py.Dataset) and obj.ndim == 6 and not obj.is_virtual:
                fo.create_dataset(name, data=obj[:], chunks=(1,) + obj.shape[1:],
                                  compression="lzf")
            elif not (isinstance(obj, h5py.Dataset) and obj.is_virtual):
                fi.copy(obj, fo, name=name)
        from pyglacier.fno_h5_writer import write_row_view
        write_row_view(fo, "arr_bg", "arr_bg_store", "arr_bg_rows")
    out = tmp_path / "out" / "whole.h5"
    out.parent.mkdir()
    assert rechunk(q, out, verbose=False)
    with h5py.File(q, "r") as a, h5py.File(out, "r") as b:
        assert not frame_chunked(a) and frame_chunked(b)
        assert b["arr_bg"].is_virtual and b["arr"].chunks[-1] == 1
        for k in ("arr", "arr_bg"):
            np.testing.assert_array_equal(a[k][:], b[k][:])
        assert dict(a.attrs).keys() == dict(b.attrs).keys()
        np.testing.assert_array_equal(a["diag/bg_id"][:], b["diag/bg_id"][:])
    assert not rechunk(out, tmp_path / "again.h5", verbose=False)   # already frame-chunked
