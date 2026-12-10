"""
xscape: X-SCAPE for Apple Silicon Macs, with MUSIC on the Metal GPU.

This package holds an installed X-SCAPE: bin/ (runJetscape, run_in_workdir.sh), lib/ (the
libraries, MUSIC's Metal shaders; the Homebrew libraries they need in .dylibs/),
share/xscape/ (config/, EOS, iSS, 3dMCGlauber and trento data, Pythia's xmldoc and pdfdata,
BUILD_INFO.txt) and pyglacier's compiled core.  The Python interface is the ``pyglacier``
package (the pyglacier wheel), which finds all of this through pyglacier.paths and, from
1.1.0, carries GLACIER's production drivers, examples and tools itself (up to 1.0.0 they were
in share/xscape), so a Python-only release needs no new copy of this wheel; the LBT tables
come separately: ``glacier-fetch-data lbt``.
"""

from __future__ import annotations

import os
from pathlib import Path

from ._build import LBT_TABLES_COMMIT, VERSION as __version__  # noqa: F401

#: this package: bin/, lib/, share/
PACKAGE = Path(os.path.abspath(__file__)).parent
#: the installed X-SCAPE tree (the data folder of a build, and config/)
TREE = PACKAGE / "share" / "xscape"


def environment(base: dict | None = None) -> dict:
    """``base`` (default: this process's environment) with what X-SCAPE's C++ code reads to
    find this install: its data folder, MUSIC's EOS, the LBT tables, Pythia's data."""
    env = dict(os.environ if base is None else base)
    env["XSCAPE_DATA_DIR"] = str(TREE)
    env["HYDROPROGRAMPATH"] = str(TREE)
    env["LBT_TABLES_PATH"] = str(TREE / "LBT-tables")
    env["PYTHIA8DATA"] = str(TREE / "Pythia8" / "xmldoc")
    return env
