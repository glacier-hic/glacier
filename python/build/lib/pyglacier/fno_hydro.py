"""
python/pyglacier/fno_hydro.py

Moved: PyFNOHydro is glacier-contrib's pyfnohydro (`pip install -e ".[fno]"` in a glacier-contrib clone), since
GLACIER 1.0.  This module forwards there, with a DeprecationWarning, for one or two
releases:

    from pyfnohydro import PyFNOHydro, fno_config_from_xml       # the new names
"""

import warnings as _warnings

from ._moved import HOW as _HOW
from ._moved import import_pyfnohydro as _import_pyfnohydro

_warnings.warn(f"{__name__} moved to glacier-contrib: use pyfnohydro ({_HOW})",
               DeprecationWarning, stacklevel=2)
_m = _import_pyfnohydro("fno_hydro")
PyFNOHydro = _m.PyFNOHydro
fno_config_from_xml = _m.fno_config_from_xml
__all__ = ["PyFNOHydro", "fno_config_from_xml"]
