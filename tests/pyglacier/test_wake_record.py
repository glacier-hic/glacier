"""pyglacier.wake_record and run_prod_jet.py --wake-record: the medium along a droplet's way, the
four-momentum through a surface, the file, the scaled droplets, the options.  No compiled
extension: stubs stand in for MUSIC, the liquefier and the smooth hadrons."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

h5py = pytest.importorskip("h5py")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from pyglacier import wake_record as wr  # noqa: E402
from pyglacier.bulk_sources import Grid  # noqa: E402

GRID = Grid(nx=41, ny=41, neta=33, ntau=101, x_min=-10, dx=0.5, y_min=-10, dy=0.5, eta_min=-4,
            deta=0.25, tau_min=0.5, dtau=0.05)


def _frames(vr=0.0, rapidity=lambda eta: eta):
    """e = 10 + x + 2 y + 3 eta everywhere, a constant transverse rapidity-frame flow vr along x
    and the longitudinal flow rapidity ``rapidity(eta)``."""
    x, y, eta = np.meshgrid(*(GRID.axis(k) for k in ("x", "y", "eta")), indexing="ij")
    Y = rapidity(eta)
    f = np.stack([50 + x + 2 * y + 3 * eta, vr / np.cosh(Y), 0 * x, np.tanh(Y)], -1)
    return [f] * GRID.ntau


def _row(tau, x, y, eta):
    return [tau, x, y, eta, 5.0, 4.0, 1.0, 2.0]


def test_medium_follows_the_flow():
    rows = np.array([_row(0.5, 1.1, -2.3, 0.6), _row(1.63, 0.0, 0.0, 0.0)])
    m = wr.medium(_frames(vr=0.5), GRID, rows, tau_delay=0.5)
    assert m["path"].shape == (2, 26, 3) and m["around"].shape == (2, 26, 12, 4)
    assert np.array_equal(wr.AROUND[:6], 2 * wr.AROUND[6:])
    assert np.allclose(np.diff(m["tau"]), 0.2)
    # Bjorken flow: eta stays; the transverse drift is vr per fm/c, from the deposit on
    drift = 0.5 * np.clip(m["tau"][None] - (rows[:, :1] + 0.5), 0, None)
    assert np.allclose(m["path"][:, :, 0], rows[:, 1:2] + drift, atol=1e-3)
    assert np.allclose(m["path"][:, :, 1:], rows[:, None, 2:4], atol=1e-5)
    assert np.allclose(m["along"][..., 1:], [0.5, 0, 0], atol=1e-5)
    e = 50 + m["path"] @ [1, 2, 3]
    assert np.allclose(m["along"][..., 0], e, atol=1e-3)
    assert np.allclose(m["around"][..., 0], e[..., None] + wr.AROUND @ [1, 2, 3], atol=1e-3)
    assert np.allclose(m["fixed"][..., 0], (50 + rows[:, 1:4] @ [1, 2, 3])[:, None], atol=1e-3)


def test_medium_longitudinal_flow():
    # flow rapidity 1.2 eta: d eta / d ln tau = tanh(Y - eta)
    row = np.array([_row(0.5, 0, 0, 1.0)])
    m = wr.medium(_frames(rapidity=lambda eta: 1.2 * eta), GRID, row, tau_delay=0.5)
    eta, t = 1.0, np.linspace(0, np.log(m["tau"][-1] / 1.0), 20001)
    for dt in np.diff(t):
        eta += dt * np.tanh(0.2 * eta)
    assert m["path"][0, -1, 2] == pytest.approx(eta, abs=1e-3)


def test_medium_outside_the_grid():
    m = wr.medium(_frames(vr=0.9), GRID, np.array([_row(0.5, 9.9, 0, 0), _row(0.5, 30, 0, 0)]), 0.0)
    assert np.all(m["along"][1] == 0) and np.all(m["path"][1, :, 0] == 30)
    assert m["along"][0, 0, 0] > 0 and m["along"][0, -1, 0] == 0
    assert m["path"][0, -1, 0] < 10.6                      # stops where the fluid ends


def _swirl():
    """A medium with every flow component, different at every time and place."""
    x, y, eta = np.meshgrid(*(GRID.axis(k) for k in ("x", "y", "eta")), indexing="ij")
    for k in range(GRID.ntau):
        tau = GRID.tau_min + k * GRID.dtau
        Y = 1.1 * eta + 0.03 * x
        e = 20 / tau * np.exp(-((x - 0.5) ** 2 + 1.5 * y ** 2) / 40 - eta ** 2 / 12)
        vx, vy = 0.06 * x + 0.03 * y, 0.05 * y - 0.02 * x + 0.1
        yield np.stack([e, vx / np.cosh(Y), vy / np.cosh(Y), np.tanh(Y)], -1)


def test_medium_is_the_one_of_the_trained_models():
    """Fixed numbers: a wake model is only right for the inputs it was trained with.  If this has to
    change, existing models (glacier-hic/glacier-ml-wake) need a new training."""
    rows = np.array([_row(0.7, 2.1, -1.3, 0.6), _row(1.33, -3.2, 0.8, -1.1)])
    m = wr.medium(list(_swirl()), GRID, rows, tau_delay=1.0)
    got = [m["tau"][15], *m["path"][0, 15], *m["path"][1, 25], *m["along"][0, 15],
           *m["along"][1, 25], *m["around"][0, 15, :6, 0], *m["around"][1, 25, 7, 1:]]
    want = [3.5, 2.26344, -1.31601, 0.69312, -3.73727, 1.4993, -1.28756, 4.74052,
            0.0954036, -0.0109601, 0.136339, 1.85717, -0.174143, 0.242614, -0.236291, 4.23476,
            5.04867, 5.03847, 4.13929, 4.3828, 4.91856, -0.20255, 0.25141, -0.2504]
    np.testing.assert_allclose(got, want, rtol=2e-5)


def test_background_map():
    vr, rapidity = 0.5, lambda eta: 1.2 * eta
    m = wr.background_map(_frames(vr, rapidity), GRID, step=(0.4, 1.0, 0.5))
    # 41 points of 0.5 fm in pairs, the last alone; 33 of 0.25 likewise; every 8th frame
    assert m["map"].shape == (13, 21, 21, 17, 4) and m["map"].dtype == np.float16
    assert np.allclose(m["map_tau"], 0.5 + 0.4 * np.arange(13))
    assert np.allclose(m["map_x"][[0, 1, -1]], [-9.75, -8.75, 10])
    assert np.allclose(m["map_eta"][[0, -1]], [-3.875, 4])
    x, y, eta = np.meshgrid(m["map_x"], m["map_y"], m["map_eta"], indexing="ij")
    assert np.allclose(m["map"][3, ..., 0], 50 + x + 2 * y + 3 * eta, rtol=1e-3)
    # the last cells hold one point: the velocities there are exact
    e1 = eta[0, 0, -1]
    assert np.allclose(m["map"][0, -1, -1, -1, 1:],
                       [vr / np.cosh(rapidity(e1) - e1), 0, np.tanh(rapidity(e1) - e1)], atol=1e-3)
    # weighted with the energy density, and no fluid gives zeros
    f = np.zeros((GRID.nx, GRID.ny, GRID.neta, 4))
    f[0, 0, 0], f[1, 0, 0] = [3, 0.4 / np.cosh(-4), 0, np.tanh(-4)], [1, 0, 0, np.tanh(-4)]
    c = wr.background_map([f], GRID, step=(0.4, 1.0, 0.5))["map"][0]
    assert np.allclose(c[0, 0, 0], [4 / 8, 0.3, 0, c[0, 0, 0, 3]], atol=1e-3)
    assert np.all(c[1:] == 0)


def _cells(n=1, **kw):
    from pyglacier.particlize_h5 import SURFACE_COLUMNS
    c = np.zeros((n, len(SURFACE_COLUMNS)), np.float32)
    for k, v in dict(dict(tau=2.0, ds0=1.0, u0=1.0, e=0.25, T=0.15, P=0.05), **kw).items():
        c[:, SURFACE_COLUMNS.index(k)] = v
    return c


def test_surface_momentum():
    assert np.allclose(wr.surface_momentum(_cells(3)), [3 * 2 * 0.25, 0, 0, 0])
    # boosted along x and in eta: the energy density's flow T^{0 nu} dSigma_0
    u, eta = 0.6, 0.7
    p = wr.surface_momentum(_cells(u0=np.hypot(1, u), u1=u, eta=eta))
    T00, T0x = 0.3 * (1 + u * u) - 0.05, 0.3 * np.hypot(1, u) * u
    assert np.allclose(p, [2 * T00 * np.cosh(eta), 2 * T0x, 0, 2 * T00 * np.sinh(eta)])
    q = wr.surface_momentum(_cells(pi01=0.02, Pi=0.01, ds1=0.5))
    # pi^{0x} flows through both faces, Pi only through dSigma_x
    assert np.allclose(q, [2 * (0.25 + 0.5 * 0.02), 2 * (0.02 + 0.5 * 0.06), 0, 0])


class _Smooth:
    pt_edges, y, phi, groups = np.array([0, 1.0, 2.0]), np.zeros(2), np.zeros(4), ("pi", "p")

    def __call__(self, cells):
        return np.full((2, 2, 2, 4), float(len(cells)))


class _Liquefier:
    def __init__(self, rows):
        self.rows = np.c_[rows, np.full((len(rows), 4), 0.1)]

    def droplets_numpy(self):
        return self.rows[:, :8]

    def droplet_fluid_numpy(self):
        return self.rows[:, 8:]

    def add_droplets_numpy(self, x):
        self.rows = np.r_[self.rows, x]

    def get_dropletlist_size(self):
        return len(self.rows)


class _Jet:
    """A jet leg with 100 cells and one more per 5 GeV deposited."""

    def __init__(self, rows):
        self.liq, self.runs = _Liquefier(rows), 0

    def get_liquefier(self):
        return self.liq

    def Clear(self):
        self.liq.rows = self.liq.rows[:0]

    def Exec(self):
        self.runs += 1

    def surface_to_numpy(self):
        return _cells(100 + int(round(self.liq.rows[:, 4].sum() / 5)))


class _Frames(SimpleNamespace):
    def frame_numpy(self, k):
        return np.ones((self.nx, self.ny, self.neta, 4), np.float32) * [1, 0, 0, 0]

    def get_data_size(self):
        return 1


def _bg():
    b = _Frames(**{k: getattr(GRID, k) for k in GRID.__dataclass_fields__})
    return SimpleNamespace(get_bulk_info=lambda: b)


def _record(e, unit, jet, new):
    return {"event": e, "bg_unit": unit, "jet": np.array(jet.surface_to_numpy()),
            "bg": _cells(100) if new else None, "initiators": np.zeros((2, 10)),
            "row": {"event": e, "bg_unit": unit, "pthat": 55.0, "bg_key": "ab"}}


def test_writer(tmp_path):
    rows = np.array([_row(0.6, 0, 0, 0), _row(0.8, 1, 0, 0)])
    w = wr.WakeRecordWriter(tmp_path / "a_wake.h5", _Smooth(), tau_delay=0.5,
                            attrs={"seed": 3}, scales=(0.5, 2), scale_every=2)
    runs = []
    for e, (unit, new) in enumerate([(0, True), (0, False), (1, True)]):
        jet = _Jet(rows)
        w.capture(_record(e, unit, jet, new), _bg(), jet)
        runs.append(jet.runs)
    w.close(True, {"pthat_bins": [50, 70]})
    assert runs == [3, 0, 2]                               # the control once per job
    with h5py.File(tmp_path / "a_wake.h5") as f:
        assert f.attrs["complete"] and f.attrs["nevents"] == 3 and f.attrs["seed"] == 3
        assert list(f["backgrounds"]) == ["000000", "000001"]
        g = f["events/000002"]
        assert g.attrs["written"] and g.attrs["pthat"] == 55 and g.attrs["bg_unit"] == 1
        assert np.array_equal(g["droplets"], rows) and g["fluid"].shape == (2, 4)
        assert np.all(g["wake"][:] == 2)
        assert np.all(g["scaled/x0.5/wake"][:] == 1) and np.all(g["scaled/x2/wake"][:] == 4)
        assert g["momentum"][0] == pytest.approx(2 * 2 * 0.25)
        assert "scaled" not in f["events/000001"]


def test_writer_stores_the_background_map_only_when_asked(tmp_path):
    for name, option in (("off", {}), ("on", {"background_map": True})):
        jet = _Jet(np.array([_row(0.6, 0, 0, 0)]))
        w = wr.WakeRecordWriter(tmp_path / f"{name}_wake.h5", _Smooth(), tau_delay=0.5, **option)
        w.capture(_record(0, 0, jet, True), _bg(), jet)
        w.capture(_record(1, 0, jet, False), _bg(), jet)
        w.close(True)
    with h5py.File(tmp_path / "off_wake.h5") as off, h5py.File(tmp_path / "on_wake.h5") as on:
        assert set(off["backgrounds/000000"]) == {"hadrons", "momentum"}
        assert "background_map_step" not in off.attrs
        g = on["backgrounds/000000"]
        assert set(g) == {"hadrons", "momentum", "map", "map_tau", "map_x", "map_y", "map_eta"}
        assert g["map"].shape[:-1] == tuple(len(g[f"map_{k}"]) for k in ("tau", "x", "y", "eta"))
        assert np.all(g["map"][..., 0] == 1)
        for k in off["events/000000"]:
            assert np.array_equal(off["events/000000"][k], on["events/000000"][k])


def test_reruns_cut_off_at_the_grid_edge_are_flagged(tmp_path):
    jet = _Jet(np.array([_row(0.6, 0, 0, 0), _row(0.8, 1, 0, 0)]))
    big = 1.5 * jet.liq.rows[:, 4].sum()
    jet.get_hit_grid_boundary = lambda: jet.liq.rows[:, 4].sum() > big
    w = wr.WakeRecordWriter(tmp_path / "c_wake.h5", _Smooth(), tau_delay=0.5, scales=(0.5, 2))
    msg = w.capture(_record(0, 0, jet, True), _bg(), jet)
    w.close(True)
    assert w.n_reruns_cut_off == 1 and "cut off at the grid's edge (flagged): x2," in msg
    with h5py.File(tmp_path / "c_wake.h5") as f:
        g = f["events/000000/scaled"]
        assert g["x0.5"].attrs["jet_hit_boundary"] == 0 and g["x2"].attrs["jet_hit_boundary"] == 1


def test_writer_refuses_another_jet_leg(tmp_path):
    jet = _Jet(np.array([_row(0.6, 0, 0, 0)]))
    rec = _record(0, 0, jet, True)
    rec["jet"] = rec["jet"][:-1]
    w = wr.WakeRecordWriter(tmp_path / "b_wake.h5", _Smooth(), tau_delay=0.5, scales=(2,))
    with pytest.raises(RuntimeError, match="another surface"):
        w.capture(rec, _bg(), jet)
    w.close(False)
    with h5py.File(tmp_path / "b_wake.h5") as f:
        assert not f.attrs["complete"] and "written" not in f["events/000000"].attrs


def _driver():
    path = ROOT / "production" / "prod_jet" / "run_prod_jet.py"
    spec = importlib.util.spec_from_file_location("run_prod_jet_wake", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_options(monkeypatch):
    drv = _driver()

    def check(*argv):
        monkeypatch.setattr(sys, "argv", ["run_prod_jet.py", *argv])
        a = drv.parse_args()
        drv.check_wake_record(a)
        return a

    assert check().wake_scales == ()
    a = check("--hadrons-only", "--wake-record", "--wake-scales", "0.5,2,4", "--wake-scale-every",
              "4")
    assert a.wake_scales == (0.5, 2.0, 4.0) and a.wake_scale_every == 4
    assert not a.wake_background_map
    assert check("--hadrons-only", "--wake-record", "--wake-background-map").wake_background_map
    for bad in (["--wake-record"], ["--wake-scales", "2"], ["--wake-background-map"],
                ["--hadrons-only", "--wake-record", "--no-deposit"],
                ["--hadrons-only", "--wake-record", "--wake-scales", "0,2"],
                ["--hadrons-only", "--wake-record", "--wake-scales", "x"],
                ["--hadrons-only", "--wake-record", "--wake-scale-every", "0"]):
        with pytest.raises(SystemExit):
            check(*bad)
