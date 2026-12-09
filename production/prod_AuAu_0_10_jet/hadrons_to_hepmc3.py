#!/usr/bin/env python3
"""
production/prod_AuAu_0_10_jet/hadrons_to_hepmc3.py -- kept until GLACIER 2.0, with the same
options: the converter is the command ``glacier-to-hepmc3`` (pyglacier.hepmc3_out, also
``python -m pyglacier.hepmc3_out``), which every pyglacier install has.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
from pyglacier import hepmc3_out as _impl  # noqa: E402


def parse_args(argv=None):
    return _impl.parse_args(argv, "hadrons_to_hepmc3.py")


def main(argv=None):
    return _impl.main(argv, "hadrons_to_hepmc3.py")


if __name__ == "__main__":
    print("hadrons_to_hepmc3.py: note -- the converter is the command glacier-to-hepmc3 (the same "
          "options); this script goes in GLACIER 2.0", file=sys.stderr)
    raise SystemExit(main())
