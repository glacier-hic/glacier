"""What the rehadronization modules share: the productions' config/ and which hadronizer made
a jet_frag file."""

from __future__ import annotations

import os


def config_dir() -> str:
    """production/config of the glacier checkout or of the installed tree (the default
    hadronize.xml lives there)."""
    from .. import paths

    return str(paths.production_dir() / "config")


def hadronizer_of(path: str) -> str | None:
    """Which jet hadronization made the jet_frag file ``path``: "icolored" (a run_prod_oo_isr.py
    job: iColoredHadronization, with or without hadronization_input/), "colorless" (Colorless on
    the stored partons/: hadronize.py, run_prod_jet.py --hadrons-only, run_prod_jet_single.py,
    run_prod_vacuum.py, rehadronize colorless) or None (no jet_frag file, or not known)."""
    import h5py

    if not os.path.exists(path):
        return None
    with h5py.File(path, "r") as f:
        at = f.attrs
        if str(at.get("tag", "")) != "jet_frag":
            return None
        if "hadronization_input" in f:
            return "icolored"
        had = str(at.get("hadronization", "")).lower()
        jh = str(at.get("jet_hadronization_xml", ""))
        if had == "icolored" or "iColored" in jh:
            return "icolored"
        if "partons" in f and (had == "colorless" or at.get("hadronize_xml") is not None
                               or "Colorless" in jh):
            return "colorless"
    return None
