"""
pyglacier.viscous_history -- pi^{mu nu} and Pi rebuilt from a stored hydro history.

A history that holds only e and the flow velocity (an FNO prediction, or MUSIC's evolution
written on an output grid by ``run_prod_jet.py``) gives freeze-out surfaces without viscous
terms, so iSS applies no delta f (protons about -28 %, <pT> +6 to +13 %, v2, v3 +12 %, +30 %
against MUSIC's own surface in 0-10 % Au+Au). X-SCAPE's ``HistoryViscous`` rebuilds them:
MUSIC's relaxation equations integrated through the stored frames, with MUSIC's eta/s(T) and
zeta/s(T) (parametrization 3), then interpolated to the surface cells.

    fd = ...                                  # a FluidDynamics holding the history
    fd.find_freezeout_surface(0.15, dtau, dx, deta)
    info = fill_viscous(fd, pair_file_attrs)  # sets pi, Pi on the cells
    info["backend"]                           # "cpu" or "gpu"

The transport parameters come from the production's XML (``prod_user_xml``, the first
``<MUSIC>`` block) and the EoS from MUSIC's hotQCD table of the file's EOS
(``pair_file.find_eos_table``). ``gpu=True`` runs music4gpu's HistoryViscousGPU (Metal or
CUDA, float) when the build has it, else the CPU.
"""

from __future__ import annotations

import re

import numpy as np

#: MUSIC's <Hydro><MUSIC> tags -> HistoryViscous's parameters (and MUSIC's defaults there)
MUSIC_TAGS = {
    "shear_viscosity_3_T_kink_in_GeV": "shear_T_kink",
    "shear_viscosity_3_at_kink": "shear_at_kink",
    "shear_viscosity_3_low_T_slope_in_GeV": "shear_low_T_slope",
    "shear_viscosity_3_high_T_slope_in_GeV": "shear_high_T_slope",
    "bulk_viscosity_3_max": "bulk_max",
    "bulk_viscosity_3_T_peak_in_GeV": "bulk_T_peak",
    "bulk_viscosity_3_width_in_GeV": "bulk_width",
    "bulk_viscosity_3_lambda_asymm": "bulk_lambda_asymm",
}


def _str(v):
    return v.decode() if isinstance(v, bytes) else str(v)


def music_transport_params(xml_text: str) -> dict:
    """HistoryViscous's transport parameters from the first ``<MUSIC>`` block of a jetscape
    XML. Raises ValueError unless both eta/s(T) and zeta/s(T) use MUSIC's parametrization 3
    (``<T_dependent_Shear_to_S_ratio>3``, ``<temperature_dependent_bulk_viscosity>3``), the
    only one HistoryViscous implements."""
    m = re.search(r"<MUSIC>.*?</MUSIC>", _str(xml_text), re.S)
    if not m:
        raise ValueError("no <MUSIC> block in the XML")
    block = m.group(0)

    def tag(name):
        t = re.search(rf"<{name}>\s*([^<\s]+)\s*</{name}>", block)
        return t.group(1) if t else None

    shear, bulk = tag("T_dependent_Shear_to_S_ratio"), tag("temperature_dependent_bulk_viscosity")
    if shear is None or bulk is None or int(float(shear)) != 3 or int(float(bulk)) != 3:
        raise ValueError(f"MUSIC ran eta/s(T) parametrization {shear}, zeta/s(T) {bulk}: "
                         "HistoryViscous implements 3 for both")
    out = {}
    for name, key in MUSIC_TAGS.items():
        v = tag(name)
        if v is not None:
            out[key] = float(v)
    return out


def transport_params_of(attrs) -> dict:
    """The transport parameters of a pair (or prediction) file: its ``prod_user_xml``."""
    xml = attrs.get("prod_user_xml")
    if xml is None:
        raise ValueError("the file records no production XML (prod_user_xml): pass params=")
    return music_transport_params(_str(xml))


def eos_arrays(attrs, eos_table=None):
    """(e, P, T) of MUSIC's hotQCD table of the file's EOS, e increasing."""
    from .pair_file import find_eos_table
    t = np.fromfile(find_eos_table(attrs, eos_table), dtype="<f8").reshape(-1, 4)
    t = t[np.argsort(t[:, 0])]
    return (np.ascontiguousarray(t[:, 0]), np.ascontiguousarray(t[:, 1]),
            np.ascontiguousarray(t[:, 3]))


def fill_viscous(fd, attrs=None, *, params=None, gpu=False, eos=None, eos_table=None,
                 T_cut=None) -> dict:
    """Rebuild pi^{mu nu} and Pi on the cells of ``fd``'s last ``find_freezeout_surface()``.

    fd      a pyglacier FluidDynamics whose history holds energy_density, vx, vy, vz
    attrs   the history file's attributes (transport parameters from ``prod_user_xml``, the
            EoS from its EOS) unless ``params`` / ``eos`` are given
    params  HistoryViscous parameters (``fill_viscous_from_history``'s keys); with ``attrs``
            they override the file's
    gpu     opt-in: music4gpu's HistoryViscousGPU when the build has it
    eos     (e, P, T) arrays instead of the file's hotQCD table
    T_cut   grid points below it [GeV] are not evolved (HistoryViscous's default 0.10)

    Returns {"backend": "cpu" | "gpu", "params": the parameters used}.
    """
    p = dict(transport_params_of(attrs)) if attrs is not None else {}
    p.update(params or {})
    if T_cut is not None:
        p["T_cut"] = float(T_cut)
    if eos is None:
        if attrs is None:
            raise ValueError("fill_viscous: give attrs or eos")
        eos = eos_arrays(attrs, eos_table)
    e, P, T = (np.ascontiguousarray(np.asarray(a, dtype=np.float64)) for a in eos)
    used_gpu = fd.fill_viscous_from_history(e, P, T, dict(p, gpu=bool(gpu)))
    return {"backend": "gpu" if used_gpu else "cpu", "params": p}
