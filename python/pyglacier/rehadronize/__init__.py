"""
pyglacier.rehadronize -- hadronize the jets of a jet_frag file again, without the production
(until 1.0.0 the scripts in production/prod_OO_isr; they work on any campaign's jet_frag file
that holds what they need).

    glacier-rehadronize colorless  F_hadrons_jet_frag.h5 --out G.h5    # Colorless on partons/
    glacier-rehadronize icolored   F_hadrons_jet_frag.h5 --out G.h5    # iColored on partons/
    glacier-rehadronize replay     F_hadrons_jet_frag.h5 --check       # the job's hadrons again
    glacier-rehadronize negative   F_hadrons_jet_frag.h5               # holes -> negative hadrons

iColored (and Hybrid) are EXPERIMENTAL: icolored, and replay and negative of an iColored
file, give model studies, not vetted results; Colorless is the productions' reference.

  colorless  Colorless (take_recoil) on the stored final partons (partons/); eCM from the
             source job's XML or --ecm-hadronization; --job: the job's own settings and
             seeds.  Any campaign whose jet_frag file has partons/ (run_prod_jet.py
             --hadrons-only, run_prod_jet_single.py, run_prod_vacuum.py, run_prod_wake_2d.py,
             run_prod_oo_isr.py --store-partons).  Not hadronize.py's jet_frag files: their partons are in
             the particlize file; hadronize.py --tags jet_frag hadronizes them again.
  icolored   iColored on partons/ that carry colour tags (vacuum jobs, O+O; not the in-medium
             jet drivers' LBT partons, which have none); optionally with beam ends; settings from the file's
             jet_hadronization_xml when it is iColored's, else the O+O ISR user XML
             (config/OO_MCGlauber_MUSIC_isr.xml), or --hadronization-xml; the rest is the main
             XML's, as in the job.
  replay     the job's own hadronization again: iColored from hadronization_input/
             (run_prod_oo_isr.py --store-hadronization-input), with the stored seeds, other
             seeds (--new-seeds), other Pythia lines (--line) or decays off; a Colorless file
             (no hadronization_input/: Colorless keeps no record of its Pythia input) from its
             partons/: --check with the job's recorded settings and seeds (colorless --job),
             --out through the colorless mode.  A two-stage file: hadronize.py P.h5 --check.
  negative   iColored jobs only: the holes plus the colour partners as negative hadrons
             (needs partons/ and hadronization_input/).  Colorless already writes the holes'
             hadrons, with pstat -1, into the jet_frag file.

The modules keep the options of the scripts they came from; production/common/ holds the
scripts (rehadronize_colorless.py, rehadronize_icolored.py, rehadronize_jets.py,
negative_hadrons.py), and prod_isr/ links to them until 2.0.  Each mode needs pyglacier's
compiled core and an X-SCAPE build (--build, default $JETSCAPE_BUILD).
"""

from __future__ import annotations

import os
import sys

MODES = {"colorless": "colorless", "icolored": "icolored", "replay": "replay",
         "negative": "negative"}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    mode, rest = argv[0], argv[1:]
    if mode not in MODES:
        print(f"glacier-rehadronize: unknown mode {mode!r}; one of {', '.join(MODES)}",
              file=sys.stderr)
        return 2
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    from importlib import import_module

    mod = import_module(f".{MODES[mode]}", __name__)
    return mod.main(rest)


if __name__ == "__main__":
    raise SystemExit(main())
