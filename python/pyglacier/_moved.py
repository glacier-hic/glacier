"""
python/pyglacier/_moved.py

PyFNOHydro and the FNO's tensor helpers moved out of pyglacier into glacier-contrib (GLACIER 1.0): the package pyfnohydro, `pip install -e ".[fno]"` in a glacier-contrib clone.  The old names --
pyglacier.fno_hydro, pyglacier.PyFNOHydro / fno_config_from_xml, pyglacier.utils'
bulk_info_to_tensor, tensor_to_bulk_info and rebin_preeq_to_fno_grid, and their jetscape.*
twins -- forward there for one or two releases, with a DeprecationWarning.

pyfnohydro is taken from the environment, else from glacier-contrib's checkout in a glacier
checkout (external/glacier-contrib; X-SCAPE's external_packages/js-contrib up to 1.2) or in
$XSCAPE (the images): contribs/PyFNOHydro/python.
"""

from __future__ import annotations

import importlib
import os
import sys
import warnings
from pathlib import Path

HOW = 'pip install -e ".[fno]" in a glacier-contrib clone (github.com/glacier-hic/glacier-contrib; not on PyPI)'


def _candidates():
    from . import paths
    roots = []
    glacier = paths._glacier_root()
    if glacier is not None:
        # glacier-contrib's own checkout (GLACIER 1.3 on), then X-SCAPE's tree (up to 1.2)
        yield glacier / "external" / "glacier-contrib" / "contribs" / "PyFNOHydro" / "python"
        roots.append(glacier / "external" / "xscape")
    if os.environ.get("XSCAPE"):
        roots.append(Path(os.path.abspath(os.environ["XSCAPE"])))
    for root in roots:
        yield root / "external_packages" / "js-contrib" / "contribs" / "PyFNOHydro" / "python"


def import_pyfnohydro(sub: str = ""):
    """pyfnohydro (or its submodule ``sub``): installed, else from glacier-contrib's checkout."""
    name = "pyfnohydro" + (f".{sub}" if sub else "")
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name not in ("pyfnohydro", name):
            raise
    for cand in _candidates():
        if (cand / "pyfnohydro" / "__init__.py").is_file():
            if str(cand) not in sys.path:
                sys.path.append(str(cand))
            return importlib.import_module(name)
    raise ImportError(f"PyFNOHydro moved to glacier-contrib: the package pyfnohydro ({HOW}); "
                      "it is not installed here") from None


def forward(module: str, name: str, target: str = ""):
    """The object ``name`` of pyfnohydro (or its submodule ``target``), with a warning that
    ``module.name`` moved there."""
    warnings.warn(f"{module}.{name} moved to glacier-contrib: use pyfnohydro.{name} ({HOW})",
                  DeprecationWarning, stacklevel=3)
    return getattr(import_pyfnohydro(target), name)
