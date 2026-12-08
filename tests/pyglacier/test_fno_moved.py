"""
tests/pyglacier/test_fno_moved.py -- PyFNOHydro moved to glacier-contrib (pyfnohydro, GLACIER
step 6.7): the old names (pyglacier.fno_hydro, pyglacier.PyFNOHydro / fno_config_from_xml,
pyglacier.utils' tensor helpers, and their jetscape twins) forward there with a
DeprecationWarning; without pyfnohydro they say where it went.
"""

from __future__ import annotations

import importlib
import sys

import warnings

import pytest

import pyglacier
from pyglacier import _moved, utils

pytest.importorskip("pyglacier.pyjetscape_core", reason="pyfnohydro needs the compiled core")


def _pyfnohydro_or_skip():
    try:
        return _moved.import_pyfnohydro()
    except ImportError:
        pytest.skip("pyfnohydro (glacier-contrib) is not here")


def test_old_names_forward_with_a_warning():
    pf = _pyfnohydro_or_skip()
    with pytest.warns(DeprecationWarning, match="moved to glacier-contrib"):
        assert pyglacier.fno_config_from_xml is pf.fno_config_from_xml
    with pytest.warns(DeprecationWarning, match="pyfnohydro.PyFNOHydro"):
        assert pyglacier.PyFNOHydro is pf.PyFNOHydro
    for name in ("bulk_info_to_tensor", "tensor_to_bulk_info", "rebin_preeq_to_fno_grid"):
        with pytest.warns(DeprecationWarning, match=f"pyglacier.utils.{name} moved"):
            assert getattr(utils, name) is getattr(pf, name)
    with warnings.catch_warnings():               # the old package name's own warning
        warnings.simplefilter("ignore", DeprecationWarning)
        import jetscape
    with pytest.warns(DeprecationWarning):
        assert jetscape.fno_config_from_xml is pf.fno_config_from_xml


def test_the_old_module_forwards(monkeypatch):
    pf = _pyfnohydro_or_skip()
    monkeypatch.delitem(sys.modules, "pyglacier.fno_hydro", raising=False)
    with pytest.warns(DeprecationWarning, match="pyglacier.fno_hydro moved"):
        mod = importlib.import_module("pyglacier.fno_hydro")
    assert mod.PyFNOHydro is pf.PyFNOHydro


def test_without_pyfnohydro_the_message_says_where(monkeypatch):
    monkeypatch.setattr(_moved, "_candidates", lambda: iter(()))
    monkeypatch.setitem(sys.modules, "pyfnohydro", None)          # not importable
    with pytest.warns(DeprecationWarning), pytest.raises(ImportError, match="glacier-contrib"):
        pyglacier.fno_config_from_xml
    with pytest.raises(AttributeError):
        utils.no_such_name
