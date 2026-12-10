"""What the rehadronization modules share: the productions' config/, which hadronizer made
a jet_frag file, and what to say about a file without the stored partons."""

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


def no_partons_message(script: str, path: str, need: str = "partons/") -> str:
    """The error for a jet_frag file without ``need`` (partons/ or hadronization_input/).  A
    two-stage file (hadronize.py from a particlize file) keeps its partons in the particlize
    file, not in the jet_frag file: point at hadronize.py there, the way to hadronize those
    jets again (--check replays them)."""
    import h5py

    with h5py.File(path, "r") as f:
        at = f.attrs
        two_stage = (str(at.get("tag", "")) == "jet_frag" and "partons" not in f
                     and at.get("hadronize_xml") is not None
                     and "jet_hadronization_xml" not in at)
    if two_stage:
        stem = path[: -len("_hadrons_jet_frag.h5")] if path.endswith("_hadrons_jet_frag.h5") \
            else os.path.splitext(path)[0]
        pf = f"{stem}_particlize.h5"
        where = pf if os.path.exists(pf) else f"its particlize file ({os.path.basename(pf)})"
        return (f"{script}: {path} was made by hadronize.py from a particlize file, which "
                f"holds its partons, not the jet_frag file: hadronize the jets again from "
                f"{where} with glacier-hadronize (run_hadronize.py) --tags jet_frag (--seed, "
                f"--n-frag, --hadronize-xml, --decay-level), or replay them with "
                f"python -m pyglacier.hadronize {os.path.basename(pf)} --check")
    hint = {"partons/": "run with --store-partons",
            "hadronization_input/": "run_prod_oo_isr.py --store-hadronization-input"}[need]
    return f"{script}: {path} has no {need} ({hint})"
