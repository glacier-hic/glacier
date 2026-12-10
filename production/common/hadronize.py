#!/usr/bin/env python3
"""
production/common/hadronize.py (linked from prod_jet/) -- hadronize what a production stored (iSS on the stored
freeze-out surfaces, ColorlessHadronization on the stored partons).

The code is pyglacier.hadronize (in the package since GLACIER step 4(b)); this
script keeps its path, its options (`python hadronize.py --help`), its names and its default
hadronization XML, ../config/hadronize.xml.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
from pyglacier import hadronize as _impl  # noqa: E402

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})
#: the examples' config/ next to this script (the default --hadronize-xml)
CONFIG = os.path.join(os.path.dirname(HERE), "config")


def parse_args(argv=None):
    return _impl.parse_args(argv, CONFIG)


def main(argv=None):
    return _impl.main(argv, CONFIG)


if __name__ == "__main__":
    raise SystemExit(main())
