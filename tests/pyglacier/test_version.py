"""
tests/test_version.py

pyglacier.version() and the files' provenance: the writers name GLACIER and record the version
of the code that wrote them (glacier_version), since GLACIER 1.0.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import h5py
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))

from pyglacier.hadrons_h5 import HadronH5Writer  # noqa: E402
from pyglacier.version import version  # noqa: E402


def test_version_is_a_release_a_commit_or_unknown():
    v = version()
    assert re.fullmatch(r"\d+(\.\d+)*|git [0-9a-zA-Z.\-]+|unknown|.+", v), v
    assert version() is v                                    # computed once


def test_version_from_a_build_file(tmp_path, monkeypatch):
    # the production image: no git checkout, no installed distribution, the file its build wrote
    import pyglacier.version as pv
    (tmp_path / "_build_version.txt").write_text("1.0.0\n")
    monkeypatch.setattr(pv, "_CHECKOUT", str(tmp_path / "not_a_checkout"))
    monkeypatch.setattr(pv, "_BUILD_FILE", str(tmp_path / "_build_version.txt"))
    pv.version.cache_clear()
    try:
        assert pv.version() == "1.0.0"
    finally:
        pv.version.cache_clear()


def test_hadron_file_names_glacier_and_its_version(tmp_path):
    w = HadronH5Writer(str(tmp_path / "h.h5"), tag="bulk_bg", n_samples=1, attrs={"source": "test"})
    n = 3
    w.append_unit([{"pid": np.array([211, -211, 111], np.int32), "pstat": np.zeros(n, np.int32),
                    "p": np.ones((n, 4), np.float32), "x": np.zeros((n, 4), np.float32)}],
                  unit=0, event=0, seed=1)
    w.close(complete=True)
    with h5py.File(tmp_path / "h.h5") as f:
        assert f.attrs["producer"] == "GLACIER (pyglacier.hadrons_h5)"
        assert f.attrs["glacier_version"] == version()
