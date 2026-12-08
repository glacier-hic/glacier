"""
python/jetscape/__init__.py -- the former name of pyglacier.

PyJetscape's package ``jetscape`` (js-contrib up to v1.9) is ``pyglacier`` in GLACIER. This
shim keeps code written for it working, unchanged:

    import jetscape                    # is pyglacier itself
    import jetscape.hadrons_h5         # is pyglacier.hadrons_h5, the same module object
    from jetscape.prod import options  # pyglacier.prod.options
    python -m jetscape.repad_h5 ...    # runs pyglacier.repad_h5

The same objects, not copies: classes, caches and monkeypatches are shared between the two
names. New code imports pyglacier: since GLACIER step 6.9 the first ``import jetscape`` of a
process gives a DeprecationWarning, attributed to the line that imported it (Python shows it
by default for ``__main__``, i.e. scripts and notebooks; pytest lists it). GLACIER removes the
shim in 3.0.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
import warnings

_OLD, _NEW = "jetscape", "pyglacier"


def _real(name: str) -> str:
    return _NEW + name[len(_OLD):]


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """jetscape.<name> -> pyglacier.<name>: the module object pyglacier's import made."""

    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(_OLD + "."):
            return None
        spec = importlib.util.find_spec(_real(fullname))
        if spec is None:
            return None
        package = spec.submodule_search_locations is not None
        alias = importlib.machinery.ModuleSpec(fullname, self, origin=spec.origin,
                                               is_package=package)
        if package:
            alias.submodule_search_locations = list(spec.submodule_search_locations)
        return alias

    def __init__(self):
        self._specs = {}

    def create_module(self, spec):
        module = importlib.import_module(_real(spec.name))
        self._specs[spec.name] = module.__spec__     # importlib now sets the alias spec on it
        return module

    def exec_module(self, module):
        # nothing to run (pyglacier's import ran it); give the module back its own spec
        spec = self._specs.pop(module.__spec__.name, None) if module.__spec__ else None
        if spec is not None:
            module.__spec__ = spec

    def get_code(self, fullname):
        """For ``python -m jetscape.<module>``: the code of pyglacier.<module>."""
        real = _real(fullname)
        return importlib.util.find_spec(real).loader.get_code(real)

    def is_package(self, fullname):
        spec = importlib.util.find_spec(_real(fullname))
        return spec is not None and spec.submodule_search_locations is not None


if not any(isinstance(f, _Alias) for f in sys.meta_path):
    sys.meta_path.insert(0, _Alias())

_MESSAGE = ("the package name 'jetscape' (js-contrib's PyJetscape up to v1.9) is 'pyglacier' in "
            "GLACIER: import pyglacier instead; the old name goes in GLACIER 3.0")
_IMPORTLIB = os.path.dirname(importlib.__file__)


def _stacklevel() -> int:
    """warnings.warn's stacklevel for the line that imported jetscape. warnings already steps
    over importlib's bootstrap frames; this also steps over the importlib package
    (importlib.import_module), so the warning names the importer's file and line."""
    f, n = sys._getframe(2), 2                      # 1: this module; 2: the first frame above
    while f is not None:
        name = f.f_code.co_filename
        if "importlib" in name and "_bootstrap" in name:
            f = f.f_back                            # not counted: warnings skips it too
            continue
        if not name.startswith(_IMPORTLIB):
            break
        f, n = f.f_back, n + 1
    return n


warnings.warn(_MESSAGE, DeprecationWarning, stacklevel=_stacklevel())

# ``import jetscape`` gives pyglacier itself (importlib returns what sys.modules holds after
# this module ran)
sys.modules[__name__] = importlib.import_module(_NEW)
