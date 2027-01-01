"""
Hadrons to subtract (``pstat`` < 0) in the jet files: the readers' sums and histograms count them
with weight -1, the functions that return hadrons leave them as they are.
"""

from __future__ import annotations

import numpy as np
import pytest

from pyglacier.hadrons_h5 import HadronFileReader, HadronH5Writer, Hadrons


def _had(pt, pstat):
    pt = np.asarray(pt, float)
    p = np.stack([np.hypot(pt, 0.14), pt, 0 * pt, 0 * pt], 1).astype(np.float32)
    return {"pid": np.full(len(pt), 211, np.int32), "pstat": np.asarray(pstat, np.int32), "p": p,
            "x": np.zeros((len(pt), 4), np.float32)}


@pytest.fixture()
def stem(tmp_path):
    s = str(tmp_path / "job")
    attrs = dict(hadrons_only=True, source_uuid="u", decay_level="base")
    units = {"bulk_jet": [_had([1, 1, 1], [11] * 3)], "bulk_bg": [_had([1, 1], [11] * 2)],
             # two fragmentations: +3 -1 (a hole hadron) and +2 -1 (a hole parton, pstat -2)
             "jet_frag": [_had([1, 1, 5, 1], [0, 0, 0, -1]), _had([1, 5, 5], [0, 0, -2])],
             "extra_frag": [_had([1, 1], [0, -1])]}
    for tag, samples in units.items():
        with HadronH5Writer(f"{s}_hadrons_{tag}.h5", tag=tag, n_samples=len(samples), attrs=attrs) as w:
            w.append_unit(samples, unit=0, event=0, seed=1, bg_unit=0)
    return s


BINS = [0, 2, 10]


def test_reader_subtracts(stem):
    with HadronFileReader([stem], decay_to=None) as r:
        h, err = r.hist("jet_frag", "pt", BINS)
        np.testing.assert_allclose(h, [(3 - 1) / 2, (2 - 1) / 2])
        np.testing.assert_allclose(err, np.sqrt([4, 3]) / 2)            # every hadron adds to the error
        assert r.total("jet_frag")[0] == pytest.approx(3 / 2) and r.total("extra_frag")[0] == 0
        # callables, and weights on top of the sign
        h, _ = r.hist("jet_frag", lambda ev, info: ev.pt, BINS, weights=lambda ev, info: 2 * ev.charged)
        np.testing.assert_allclose(h, [2, 1])
        d, _ = r.jet_minus_background("pt", BINS, fragments=True)
        np.testing.assert_allclose(d, [1 + 1, 0.5])
        # without them: a mask, as before
        h, _ = r.hist("jet_frag", "pt", BINS, mask=lambda ev, info: ev.pstat >= 0)
        np.testing.assert_allclose(h, [3 / 2, 2 / 2])


def test_hadrons_themselves_are_unchanged(stem):
    path = f"{stem}_hadrons_jet_frag.h5"
    h = Hadrons.from_h5(path, decay_to=None)
    assert len(h.pid) == 7 and (h.pstat < 0).sum() == 2 and h.total()[0] == pytest.approx(3 / 2)
    np.testing.assert_allclose(h.hist(h.pt, BINS)[0], [1, 0.5])
    with HadronFileReader([stem], decay_to=None) as r:
        assert len(r.hadron_array("jet_frag").pid) == 7
        ev = r.jet_event(0, 0)
        assert len(ev["pid"]) == 3 + 4 + 2 and ev["weight"].sum() == 3 + 2 + 0


def test_bulk_files_do_not_know_negative_hadrons(tmp_path):
    f = tmp_path / "a_hadrons_bulk_bg.h5"
    with HadronH5Writer(f, tag="bulk_bg", n_samples=1) as w:
        w.append_unit([_had([1, 1], [11, -1])], unit=0, event=0, seed=1)
    assert Hadrons.from_h5(f).total()[0] == 2
