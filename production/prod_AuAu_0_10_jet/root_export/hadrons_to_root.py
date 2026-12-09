#!/usr/bin/env python3
"""
production/prod_AuAu_0_10_jet/root_export/hadrons_to_root.py -- one hadron file -> a ROOT file.

Kept until GLACIER 2.0, with the same options and names: the converter and its C++ writers
(root_writers.h) are pyglacier.root_out, ``python -m pyglacier.root_out`` (a whole campaign:
the command glacier-to-root).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                "python"))
from pyglacier import root_out as _impl  # noqa: E402

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})

if __name__ == "__main__":
    print("hadrons_to_root.py: note -- the converter is python -m pyglacier.root_out (the same "
          "options); this script goes in GLACIER 2.0", file=sys.stderr)
    raise SystemExit(_impl.main())
