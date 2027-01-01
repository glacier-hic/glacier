"""
The readers with an afterburner's files (``afterburner="smash"``): the bulk legs after SMASH, the
jet's own hadrons and a modelled wake from the original files.  The energy of the stub hadrons says
which file they come from.
"""

from __future__ import annotations

import glob
import os
import warnings

import numpy as np
import pytest

from pyglacier import h5_to_root
from pyglacier.hadrons_h5 import HadronFileReader, HadronH5Writer, JetEvents, ORIGIN

E = {"bulk_jet": 1, "bulk_bg": 2, "jet_frag": 3, "bulk_wake": 4, "smash_bulk_jet": 11,
     "smash_bulk_bg": 12}


def _had(e, pstat):
    n = len(pstat)
    return {"pid": np.full(n, 211, np.int32), "pstat": np.asarray(pstat, np.int32),
            "p": np.tile(np.array([e, 0.5, 0, 0], np.float32), (n, 1)),
            "x": np.zeros((n, 4), np.float32)}


def _write(path, tag, e, pstat=(11, 11), uuid="u", units=2, **extra):
    attrs = dict(hadrons_only=True, source_uuid=uuid, decay_level="base", **extra)
    with HadronH5Writer(path, tag=tag, n_samples=2, attrs=attrs) as w:
        for u in range(units):
            w.append_unit([_had(e, pstat)] * 2, unit=u, event=u, seed=u, bg_unit=u)


def _job(folder, name="a", wake=False, smash=None, uuid="u"):
    """Two events; ``smash``: the folder of SMASH's files (None: not made)."""
    stem = f"{folder}/{name}"
    legs = ("bulk_bg",) if wake else ("bulk_jet", "bulk_bg")
    for tag in legs:
        _write(f"{stem}_hadrons_{tag}.h5", tag, E[tag], uuid=uuid)
        if smash is not None:
            os.makedirs(smash, exist_ok=True)
            _write(f"{smash}/{name}_smash_hadrons_{tag}.h5", tag, E["smash_" + tag],
                   (27, 27, 27), uuid=uuid)
    _write(f"{stem}_hadrons_jet_frag.h5", "jet_frag", E["jet_frag"], (0,), uuid=uuid)
    if wake:
        _write(f"{stem}_hadrons_bulk_wake.h5", "bulk_wake", E["bulk_wake"], (11, 11, -1), uuid=uuid,
               signed=True)
    return stem


def _energies(ev):
    return sorted(set(ev["p"][:, 0].tolist()))


@pytest.mark.parametrize("elsewhere", [False, True])
def test_bulk_after_smash_and_the_original_jet(tmp_path, elsewhere):
    out = tmp_path / "out"
    out.mkdir()
    where = tmp_path / "out_smash" if elsewhere else out
    stems = [_job(out, n, smash=where) for n in "ab"]
    opt = dict(afterburner="smash", decay_to=None)
    if elsewhere:
        opt["afterburner_dir"] = where
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with HadronFileReader(out, **opt) as r, JetEvents.from_stem(stems[0], **opt) as je:
            assert r.n_events == 4 and r.tags() == ("bulk_jet", "bulk_bg", "jet_frag")
            for ev in (r.jet_event(3, 1), je.jet_event(1, 1)):
                assert _energies(ev) == [E["jet_frag"], E["smash_bulk_jet"]]
                assert np.bincount(ev["origin"]).tolist() == [3, 1]
            assert _energies(r.background_event(3, 0)) == [E["smash_bulk_bg"]]
            assert r.total("bulk_bg")[0] == 3 and r.total("jet_frag")[0] == 1
            assert r.jet_minus_background("pt", [0, 1], fragments=True)[0] == [1]
        # without the option: the original files, each event once
        with HadronFileReader(out, decay_to=None) as r:
            assert r.n_events == 4 and r.total("bulk_bg")[0] == 2
            assert _energies(r.jet_event(0, 0)) == [E["bulk_jet"], E["jet_frag"]]
        for source in (f"{out}/*_hadrons_bulk_bg.h5", glob.glob(f"{out}/*_hadrons_bulk_bg.h5")):
            with HadronFileReader(source, decay_to=None) as r:
                assert r.n_events == 4
    assert h5_to_root.find_stems([str(out)]) == stems


def test_missing_smash_files_are_an_error(tmp_path):
    a, b = _job(tmp_path, "a", smash=tmp_path), _job(tmp_path, "b")
    with pytest.raises(FileNotFoundError, match="2 file.s. missing in 1 of 2.*b_smash_hadrons_bulk"):
        HadronFileReader(tmp_path, afterburner="smash")
    with HadronFileReader([a], afterburner="smash") as r:
        assert r.n_events == 2
    os.remove(f"{a}_smash_hadrons_bulk_bg.h5")
    with pytest.raises(FileNotFoundError, match="a_smash_hadrons_bulk_bg"):
        JetEvents.from_stem(a, afterburner="smash")
    with pytest.raises(FileNotFoundError, match="missing"):
        HadronFileReader([b], afterburner="smash", afterburner_dir=tmp_path / "nowhere")


def test_wrong_options_and_runs(tmp_path):
    stem = _job(tmp_path, smash=tmp_path)
    with pytest.raises(ValueError, match="known are"):
        HadronFileReader(tmp_path, afterburner="urqmd")
    with pytest.raises(ValueError, match="needs afterburner"):
        JetEvents.from_stem(stem, afterburner_dir=tmp_path)
    for tag in ("bulk_jet", "bulk_bg"):
        _write(f"{stem}_smash_hadrons_{tag}.h5", tag, 1, uuid="other")
    with pytest.raises(ValueError, match="same run"):
        JetEvents.from_stem(stem, afterburner="smash")
    with pytest.raises(ValueError, match="same run"):
        HadronFileReader(tmp_path, afterburner="smash")


def test_modelled_wake_warns_and_is_added(tmp_path):
    stem = _job(tmp_path, wake=True, smash=tmp_path)
    opt = dict(afterburner="smash", decay_to=None)
    with pytest.warns(RuntimeWarning, match="only the background went through") as rec:
        r = HadronFileReader(tmp_path, **opt)
        ev = r.jet_event(1, 0)
    assert len(rec) == 1                            # once, not again per event
    with pytest.warns(RuntimeWarning, match="only the background went through"):
        je = JetEvents.from_stem(stem, **opt)
    for ev in (ev, je.jet_event(1, 0)):
        assert _energies(ev) == [E["jet_frag"], E["bulk_wake"], E["smash_bulk_bg"]]
        np.testing.assert_array_equal(ev["weight"] < 0, ev["pstat"] < 0)
        assert ev["weight"][ev["origin"] == ORIGIN["wake"]].sum() == 1          # 1 + 1 - 1
        assert ev["weight"].sum() == 3 + 1 + 1
    assert (r.background_event(0, 0)["weight"] == 1).all()
    r.close(), je.close()


def test_smash_files_alone_say_what_is_missing(tmp_path):
    (tmp_path / "out").mkdir()
    _job(tmp_path / "out", smash=tmp_path / "alone")
    with pytest.warns(RuntimeWarning, match="without the jet's own hadrons"):
        r = HadronFileReader(tmp_path / "alone", decay_to=None)
    assert r.n_events == 2 and _energies(r.jet_event(0, 0)) == [E["smash_bulk_jet"]]
    r.close()
