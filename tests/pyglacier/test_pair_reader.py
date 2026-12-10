"""
tests/pyglacier/test_pair_reader.py

pyglacier.pair_file (GLACIER 1.1.0): PairFile reads one hydro pair file, PairFileReader a
campaign of them, and HadronFileReader's EventInfo.pair() leads from a hadron-level event to
its pair file.  On small synthetic files in both conventions (MUSIC pairs: frames written,
the EoS from MUSIC's hotQCD table; FastHydro pairs: one frame more, the EoS in eos/), every
answer is checked against the raw h5py reads the website's Hydro and hadrons page did by hand;
and, where FastHydro's readers are installed, against its PairBrowser on the same file.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

h5py = pytest.importorskip("h5py")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "python"))
sys.path.insert(0, str(HERE))

NE, NX, NY, NETA, NTAU = 3, 4, 5, 3, 7
COLS = ["tau", "x", "y", "eta", "E", "px", "py", "pz"]


def _eos_table(path):
    """A fake hotQCD table, (n, 4) little-endian float64, columns e, P, s, T, unsorted."""
    e = np.linspace(0.01, 50.0, 400)
    t = np.column_stack([e, e / 3, e ** 0.75, 0.1 + 0.02 * np.sqrt(e)])
    t[::-1].astype("<f8").tofile(path)
    return t


def make_pair(path, *, convention="frames_written", eos="9", eos_group=False, seed=0):
    rng = np.random.default_rng(seed)
    arr = rng.random((NE, 4, NX, NY, NETA, NTAU)).astype("f4")
    bg = arr.copy()
    bg[:, :, :, :, :, 3:] += rng.random((NE, 4, NX, NY, NETA, NTAU - 3)).astype("f4")
    nfo = np.array([7, 5, 6], np.int32)
    nfo_bg = np.array([6, 5, 4], np.int32)
    drops = [rng.random((n, 8)) for n in (3, 0, 2)]
    with h5py.File(path, "w") as f:
        f["arr"], f["arr_bg"] = arr, bg
        f["ntau_freezeout"], f["ntau_freezeout_bg"] = nfo, nfo_bg
        f["tau_freezeout"] = 0.5 + 0.1 * nfo
        f["tau_freezeout_bg"] = 0.5 + 0.1 * nfo_bg
        f.attrs.update(nx=NX, ny=NY, neta=NETA, x_min=-1.5, dx=1.0, y_min=-2.0, dy=1.0,
                       eta_min=-0.5, deta=0.5, tau_min=0.5, dtau=0.1)
        if convention:
            f.attrs["freezeout_convention_id"] = convention
        if eos_group:
            g = f.create_group("eos")
            g["e_tab"] = np.linspace(0.0, 10.0, 11)
            g["p_tab"] = np.linspace(0.0, 10.0, 11) / 3
            g["T_tab"] = 0.1 + 0.01 * np.arange(11)
            f.attrs["eos_kind"] = "hotqcd (table)"
        else:
            f.attrs["eos"] = eos
            f.attrs["eos_kind"] = f"hotqcd (MUSIC EOS {eos})"
        f["source/droplets"] = np.concatenate(drops)
        f["source/offsets"] = np.cumsum([0] + [len(d) for d in drops])
        f["source"].attrs["droplet_columns"] = COLS
        f["diag/E_droplets"] = [d[:, 4].sum() for d in drops]
        f["shower/partons"] = rng.random((5, 13))
        f["shower/parton_offsets"] = [0, 2, 2, 5]
        f["shower/vertices"] = rng.random((4, 6))
        f["shower/vertex_offsets"] = [0, 1, 3, 4]
        f["shower/initiators"] = rng.random((3, 11))
        f["shower/initiator_offsets"] = [0, 1, 2, 3]
    return arr, bg, nfo, nfo_bg, drops


def test_grid_frames_diff_and_live_as_the_raw_reads(tmp_path, monkeypatch):
    from pyglacier.pair_h5 import PairFile
    p = tmp_path / "pair.h5"
    arr, bg, nfo, nfo_bg, drops = make_pair(p)
    with PairFile(p) as pf:
        x, y, eta, tau = pf.grid()
        assert np.allclose(x, -1.5 + np.arange(NX)) and np.allclose(eta, [-0.5, 0, 0.5])
        assert np.allclose(tau, 0.5 + 0.1 * np.arange(NTAU)) and pf.nevents == NE
        for i in range(NE):
            for k in (0, 4):
                assert np.array_equal(pf.frame(i, k), arr[i, :, :, :, :, k])
                assert np.array_equal(pf.frame(i, k, leg="bg", channel=2), bg[i, 2, ..., k])
                d = pf.diff(i, k)
                assert d.dtype == np.float64
                assert np.array_equal(d, arr[i, 0, ..., k].astype(np.float64)
                                      - bg[i, 0, ..., k].astype(np.float64))
            # frames_written: the counts are the live frames
            assert pf.live(i) == min(nfo[i], nfo_bg[i])
            assert pf.live_leg(i, "jet") == nfo[i] and pf.live_leg(i, "bg") == nfo_bg[i]
            assert pf.tau_freezeout(i, "bg") == pytest.approx(0.5 + 0.1 * nfo_bg[i])
        assert np.array_equal(pf.diff(0, 2), np.zeros((NX, NY, NETA)))   # before the deposit
        with pytest.raises(ValueError):
            pf.frame(0, 0, leg="background")


def test_an_open_file(tmp_path):
    from pyglacier.pair_h5 import PairFile
    p = tmp_path / "pair.h5"
    arr = make_pair(p)[0]
    f = h5py.File(p, "r")
    with PairFile(f) as pf:
        assert pf.path == str(p) and np.array_equal(pf.frame(1, 2), arr[1, :, :, :, :, 2])
    assert not f.id.valid                                        # closed with the PairFile


def test_droplets_diag_and_showers(tmp_path):
    from pyglacier.pair_h5 import PairFile
    p = tmp_path / "pair.h5"
    _, _, _, _, drops = make_pair(p)
    with PairFile(p) as pf:
        assert pf.droplet_columns == tuple(COLS)
        for i, d in enumerate(drops):
            assert np.array_equal(pf.droplets(i), d)
            assert pf.deposited_energy(i) == pytest.approx(pf.diag("E_droplets")[i])
        assert pf.droplets(1).shape == (0, 8) and pf.deposited_energy(1) == 0.0
        partons, vertices, ini = pf.showers(2)
        assert partons.shape == (3, 13) and vertices.shape == (1, 6) and ini.shape == (1, 11)
        with pytest.raises(KeyError, match="no diag/nothing"):
            pf.diag("nothing")


def test_legacy_convention_counts_one_frame_less(tmp_path):
    from pyglacier.pair_h5 import PairFile
    p = tmp_path / "fh.h5"
    _, _, nfo, nfo_bg, _ = make_pair(p, convention=None, eos_group=True)    # FastHydro / fast_data
    with PairFile(p) as pf:
        for i in range(NE):
            assert pf.live(i) == min(nfo[i], nfo_bg[i]) - 1
        # the EoS of a FastHydro file: its own eos/ group
        e, P, s, T = pf.eos_table()
        assert s is None and np.allclose(P, e / 3)
        assert pf.temperature(2.5) == pytest.approx(0.125)
        assert np.allclose(pf.temperature(np.array([[0.0, 10.0]])), [[0.1, 0.2]])


def test_temperature_from_musics_table(tmp_path, monkeypatch):
    from pyglacier import pair_file
    from pyglacier.pair_h5 import PairFile
    p = tmp_path / "pair.h5"
    make_pair(p, eos="91")
    tabdir = tmp_path / "EOS"
    tabdir.mkdir()
    t = _eos_table(tabdir / pair_file.EOS_TABLES["91"])
    _eos_table(tabdir / pair_file.EOS_TABLES["9"])
    monkeypatch.setenv("MUSIC_EOS_TABLE", str(tabdir / pair_file.EOS_TABLES["9"]))  # a sibling
    with PairFile(p) as pf:
        e = np.array([0.0, 0.234, 1.0, 7.5, 100.0])
        assert np.allclose(pf.temperature(e), np.interp(e, t[:, 0], t[:, 3]))
        assert np.all(np.diff(pf.eos_table()[0]) > 0)                       # sorted in e
    # eos_table= names a table: it must be the file's EOS
    with PairFile(p, eos_table=str(tabdir / pair_file.EOS_TABLES["9"])) as pf:
        with pytest.raises(ValueError, match="not the table of the file's EOS 91"):
            pf.temperature(1.0)
    # nowhere to be found
    monkeypatch.delenv("MUSIC_EOS_TABLE")
    monkeypatch.setattr("pyglacier.paths.build_dir", lambda: tmp_path / "no_build")
    with PairFile(p) as pf:
        with pytest.raises(FileNotFoundError, match="MUSIC_EOS_TABLE"):
            pf.temperature(1.0)
    assert pair_file.file_eos({"eos_kind": "hotqcd (MUSIC EOS 91)"}) == "91"
    assert pair_file.file_eos({}) == "9"


def test_reader_numbers_a_campaign(tmp_path):
    from pyglacier.pair_h5 import PairFileReader
    a, b = tmp_path / "a.h5", tmp_path / "b.h5"
    arr_a = make_pair(a, seed=1)[0]
    arr_b = make_pair(b, seed=2)[0]
    with h5py.File(tmp_path / "not_a_pair.h5", "w") as f:
        f["arr"] = np.zeros((1, 4, 1, 1, 1, 1))
    for source in (tmp_path, str(tmp_path / "*.h5"), [str(a), str(b)]):
        with PairFileReader(source) as r:
            assert r.n_events == 2 * NE and list(r.events()) == list(range(2 * NE))
            assert r.locate(0) == (0, 0) and r.locate(NE + 1) == (1, 1)
            pf, i = r.pair(NE + 2)
            assert i == 2 and np.array_equal(pf.frame(i, 1), arr_b[2, :, :, :, :, 1])
            pf, i = r.pair(1)
            assert np.array_equal(pf.frame(i, 1), arr_a[1, :, :, :, :, 1])
            with pytest.raises(IndexError):
                r.locate(2 * NE)
    with pytest.raises(FileNotFoundError):
        PairFileReader(tmp_path / "empty_dir_*")


def test_event_info_pair(tmp_path):
    from test_particlize_h5 import _seed_files

    from pyglacier.hadrons_h5 import HadronFileReader
    stems = [_seed_files(tmp_path, "A", (0, 0)), _seed_files(tmp_path, "B", (0, 1))]
    arrs = []
    for k, stem in enumerate(stems):            # the seed files' pair files get the fluid
        with h5py.File(f"{stem}.h5", "r") as f:
            ini, off = f["shower/initiators"][:], f["shower/initiator_offsets"][:]
        arrs.append(make_pair(f"{stem}.h5", seed=k)[0][:2])
        with h5py.File(f"{stem}.h5", "a") as f:  # two events each, as the particlize files
            for name in ("arr", "arr_bg"):
                data = f[name][:2]
                del f[name]
                f[name] = data
            del f["shower/initiators"], f["shower/initiator_offsets"]
            f["shower/initiators"], f["shower/initiator_offsets"] = ini, off
    with HadronFileReader(str(tmp_path)) as r:
        for g in r.events():
            info = r.event_info(g)
            assert info.pair_path() == f"{info.stem}.h5"        # pair_file names run_X.h5
            p = info.pair()
            assert np.array_equal(p.frame(info.local_event, 3),
                                  arrs[info.file_index][info.local_event, :, :, :, :, 3])
            assert info.pair() is p                              # kept open for the job
        held = r._pf[1]
    assert not held._f.id.valid                                  # closed with the reader


def test_event_info_pair_without_the_pair_file(tmp_path):
    from test_particlize_h5 import _seed_files

    from pyglacier.hadrons_h5 import HadronFileReader
    stem = _seed_files(tmp_path, "A", (0, 0))
    with HadronFileReader(str(tmp_path)) as r:
        info = r.event_info(0)
        info.initiators()                         # the hadron side needs no pair file ...
        Path(f"{stem}.h5").unlink()
        with pytest.raises(FileNotFoundError, match="pair file"):
            info.pair()                           # ... the fluid does


def test_matches_fasthydros_pair_browser(tmp_path):
    browse = pytest.importorskip("fasthydro.browse")
    pytest.importorskip("fast_data.viz")
    from pyglacier.pair_h5 import PairFile
    for conv in ("frames_written", None):
        p = tmp_path / f"pair_{conv}.h5"
        make_pair(p, convention=conv)
        with PairFile(p) as pf, browse.PairBrowser(str(p), check_ic=False) as pb:
            for i in range(NE):
                assert pf.live(i) == pb.live(i)
                assert pf.deposited_energy(i) == pytest.approx(pb.deposited_energy(i))
                for k in range(NTAU):
                    assert np.array_equal(pf.diff(i, k), pb.diff(i, k))
            assert np.allclose(pf.tau, pb.tau) and np.allclose(pf.x, pb.x)
