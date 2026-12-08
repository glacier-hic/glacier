"""Jets of particle arrays: anti-kT per event (FastJet).  FastJet and awkward are imported only
when jets are clustered.

The jet prescriptions of the analyses -- the medium's holes and their subtraction in the jet
cone, the hard partons and the quark/gluon tag, the leading-track requirement -- are the
analyses' own: glacier-analysis's analysis/common/jets.py (jetscape.jets up to js-contrib v1.9),
which re-exports antikt."""

from __future__ import annotations

import numpy as np

from .kinematics import delta_phi, pt_eta_phi


def antikt(p, ev, n, R, ptmin=1.0, full=False):
    """anti-kT jets per event of the particles ``p`` (rows E, px, py, pz) with event index
    ``ev`` (``n`` events) -> (event, pt, eta, phi) per jet, with ``full`` also (px, py)."""
    import awkward as ak
    import fastjet
    cnt = np.bincount(ev, minlength=n)
    parts = ak.zip({"px": ak.unflatten(p[:, 1], cnt), "py": ak.unflatten(p[:, 2], cnt),
                    "pz": ak.unflatten(p[:, 3], cnt), "E": ak.unflatten(p[:, 0], cnt)})
    js = fastjet.ClusterSequence(parts, fastjet.JetDefinition(fastjet.antikt_algorithm, R)).inclusive_jets(min_pt=ptmin)
    nj = ak.to_numpy(ak.num(js))
    if not nj.sum():
        z = np.zeros(0)
        return (z.astype(int), z, z, z, z, z) if full else (z.astype(int), z, z, z)
    jx, jy, jz, jE = (ak.to_numpy(ak.flatten(js[k])) for k in ("px", "py", "pz", "E"))
    pt, eta, phi = pt_eta_phi(np.stack([jE, jx, jy, jz], axis=1))
    if full:
        return np.repeat(np.arange(n), nj), pt, eta, phi, jx, jy
    return np.repeat(np.arange(n), nj), pt, eta, phi
