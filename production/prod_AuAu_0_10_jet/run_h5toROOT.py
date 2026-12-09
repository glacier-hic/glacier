#!/usr/bin/env python3
"""
production/prod_AuAu_0_10_jet/run_h5toROOT.py -- convert a hadronized campaign to ROOT.

Kept until GLACIER 2.0, with the same options and names: the converter is the command
``glacier-to-root`` (pyglacier.h5_to_root, also ``python -m pyglacier.h5_to_root``), which every
pyglacier install has.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# root_export/ on sys.path as before (`import hadrons_to_root` after importing this script)
sys.path.insert(0, os.path.join(HERE, "root_export"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
from pyglacier import h5_to_root as _impl  # noqa: E402

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})

if __name__ == "__main__":
    print("run_h5toROOT.py: note -- the converter is the command glacier-to-root (the same "
          "options); this script goes in GLACIER 2.0", file=sys.stderr)
    raise SystemExit(_impl.main())
