"""
pyglacier.viscous_history and the binding fill_viscous_from_history (X-SCAPE HistoryViscous):
the transport parameters from a production XML, and pi^{mu nu}, Pi on a Bjorken flow at
constant temperature (their Navier-Stokes limits when relaxation is fast), CPU and, where the
build has one, the GPU path.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from pyglacier import viscous_history as vh  # noqa: E402

XML = """<jetscape><Hydro><MUSIC><name>MUSIC_1</name>
  <shear_viscosity_eta_over_s>0.108</shear_viscosity_eta_over_s>
  <T_dependent_Shear_to_S_ratio>3</T_dependent_Shear_to_S_ratio>
  <shear_viscosity_3_T_kink_in_GeV>0.206</shear_viscosity_3_T_kink_in_GeV>
  <shear_viscosity_3_at_kink>0.108</shear_viscosity_3_at_kink>
  <shear_viscosity_3_low_T_slope_in_GeV>-1.999</shear_viscosity_3_low_T_slope_in_GeV>
  <shear_viscosity_3_high_T_slope_in_GeV>1.999</shear_viscosity_3_high_T_slope_in_GeV>
  <temperature_dependent_bulk_viscosity>3</temperature_dependent_bulk_viscosity>
  <bulk_viscosity_3_max>0.092</bulk_viscosity_3_max>
  <bulk_viscosity_3_T_peak_in_GeV>0.180</bulk_viscosity_3_T_peak_in_GeV>
  <bulk_viscosity_3_width_in_GeV>0.067</bulk_viscosity_3_width_in_GeV>
  <bulk_viscosity_3_lambda_asymm>-0.8</bulk_viscosity_3_lambda_asymm>
</MUSIC><MUSIC><name>MUSIC_2</name><bulk_viscosity_3_max>9</bulk_viscosity_3_max></MUSIC>
</Hydro></jetscape>"""


def test_transport_params_from_the_first_music_block():
    p = vh.music_transport_params(XML)
    assert p == {"shear_T_kink": 0.206, "shear_at_kink": 0.108, "shear_low_T_slope": -1.999,
                 "shear_high_T_slope": 1.999, "bulk_max": 0.092, "bulk_T_peak": 0.180,
                 "bulk_width": 0.067, "bulk_lambda_asymm": -0.8}
    assert vh.transport_params_of({"prod_user_xml": XML.encode()}) == p


def test_other_parametrizations_are_refused():
    with pytest.raises(ValueError, match="parametrization"):
        vh.music_transport_params(XML.replace("<T_dependent_Shear_to_S_ratio>3",
                                              "<T_dependent_Shear_to_S_ratio>1"))
    with pytest.raises(ValueError, match="prod_user_xml"):
        vh.transport_params_of({})


# ------------------------------------------------------------------------------ the binding

core = pytest.importorskip("pyglacier.pyjetscape_core", exc_type=ModuleNotFoundError)
if not hasattr(core.FluidDynamics, "fill_viscous_from_history"):
    pytest.skip("pyjetscape_core built without fill_viscous_from_history",
                allow_module_level=True)

NX = NY = NETA = 12
NTAU = 40
TAU0, DTAU, X0, DX, ETA0, DETA = 0.5, 0.1, -2.2, 0.4, -1.5, 0.25
HBARC = 0.19733


def bjorken_fd():
    """e = 1 GeV/fm^3 everywhere (T = 0.2 GeV in the table below), vz = tanh(eta_s)."""
    eta = ETA0 + DETA * np.arange(NETA)
    f = np.zeros((6, NX, NY, NETA, NTAU), dtype=np.float32)
    f[0] = 0.2
    f[1] = 1.0
    f[2] = 0.25
    f[5] = np.tanh(eta)[None, None, :, None]
    fd = core.FluidDynamics()
    fd.set_hydro_grid_info(TAU0, DTAU, NTAU, X0, DX, NX, X0, DX, NY, ETA0, DETA, NETA,
                           False, False)
    fd.store_fluid_cells_from_numpy_3d(f, ["temperature", "energy_density", "pressure",
                                           "vx", "vy", "vz"])
    fd.set_hydro_status_finished()
    return fd


def conformal_eos():
    e = 0.01 * np.arange(1, 401, dtype=np.float64)
    return e, e / 4, 0.2 * e ** 0.25


def cells(taus):
    c = np.zeros((len(taus), 32), dtype=np.float32)
    c[:, 0] = taus           # tau, x, y, eta, ds0..3, u0..3, ...
    c[:, 1], c[:, 2], c[:, 3] = 0.1, -0.2, 0.3
    c[:, 8] = 1.0            # u^tau (at rest in Milne)
    return c


@pytest.mark.parametrize("gpu", [False, True])
def test_bjorken_reaches_navier_stokes(gpu):
    fd = bjorken_fd()
    fd.store_surface_from_numpy(cells([3.0, 3.5]))
    params = {"shear_relax_time_factor": 1e-6, "bulk_relax_time_factor": 1e-6}
    info = vh.fill_viscous(fd, params=params, eos=conformal_eos(), gpu=gpu)
    if gpu and info["backend"] != "gpu":
        pytest.skip("no GPU path in this build")
    assert info["backend"] == ("gpu" if gpu else "cpu")
    out = np.asarray(fd.surface_to_numpy()).reshape(-1, 32)
    T, epP = 0.2, 1.25
    s = epP / T
    eta_s = max(0.108 - 1.999 * (T - 0.206), 1e-3)
    zeta_s = 0.092 / (1 + ((T - 0.18) / (0.067 * 0.2)) ** 2)
    for row, tau in zip(out, (3.0, 3.5)):
        th, tm = 1 / tau, 0.06
        Pi = -zeta_s * s * th * HBARC / (1 + 2 / 3 * tm * th)
        f = (2 * eta_s * s * HBARC + 1.2 * tm * Pi) / (1 + 4 / 3 * tm * th)
        assert row[31] == pytest.approx(Pi, rel=0.03)                 # Pi
        assert row[30] == pytest.approx(-2 / 3 / tau * f, rel=0.03)   # pi^{33}
        assert row[25] == pytest.approx(1 / 3 / tau * f, rel=0.03)    # pi^{11}
        assert row[25] + row[28] + row[30] == pytest.approx(0, abs=1e-6)


def test_plain_fluid_dynamics_has_the_trampolines_members():
    # FluidDynamics() itself (no Python subclass) is built as the trampoline
    # (py::init_alias): its members exist and keep their values
    fd = core.FluidDynamics()
    assert fd.get_preserve_bulk_info() is False
    fd.set_preserve_bulk_info(True)
    assert fd.get_preserve_bulk_info() is True
    fd.reset_out_of_range_count()
    assert fd.get_out_of_range_count() == 0
    many = [core.FluidDynamics() for _ in range(200)]
    for f in many:
        f.set_preserve_bulk_info(True)
    assert all(f.get_preserve_bulk_info() for f in many)
