#!/usr/bin/env python3
"""
production/common/rehadronize_jets.py -- replay a jet_frag file: iColored from hadronization_input/, Colorless from partons/.

The code is pyglacier.rehadronize.replay (in the package since GLACIER 1.1.0, also the command
``glacier-rehadronize replay``); this script keeps its path (and its old one in prod_OO_isr/ until
2.0), its options (`python rehadronize_jets.py --help`), its names and ../config/ as the default config.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# one OpenBLAS thread per job unless set otherwise (before numpy is first imported)
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
from pyglacier.rehadronize import replay as _impl  # noqa: E402

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})
#: the productions' config/ next to this script's folder (hadronize.xml)
CONFIG = os.path.join(os.path.dirname(HERE), "config")


def parse_args(argv=None):
    return _impl.parse_args(argv, CONFIG)


def main(argv=None):
    return _impl.main(argv, CONFIG)


if __name__ == "__main__":
    raise SystemExit(main())
