"""pyglacier's version, for the provenance of the files it writes (``glacier_version``).

    from pyglacier.version import version
    version()   # '1.0.0' (installed, or a checkout at the tag v1.0.0), 'git 12f330d' (a checkout
                # between releases; '-dirty' with modified files), 'unknown'

A glacier checkout answers with git (its release tags are vX.Y.Z): the source the files came from.
Otherwise the version a build wrote next to the package (``_build_version.txt``: the production
image, which has neither git nor an installed distribution), else the installed distribution's
version (the Mac wheel, pip).
"""
from __future__ import annotations

import functools
import os
import re
import subprocess

_HERE = os.path.dirname(os.path.abspath(__file__))
_CHECKOUT = os.path.dirname(os.path.dirname(_HERE))          # python/pyglacier -> the checkout
_BUILD_FILE = os.path.join(_HERE, "_build_version.txt")      # written by the image's build


@functools.lru_cache(maxsize=None)
def version() -> str:
    """The version of the code that runs: see the module's docstring."""
    if os.path.exists(os.path.join(_CHECKOUT, ".git")) and \
            os.path.isfile(os.path.join(_CHECKOUT, "glacier.lock.toml")):
        try:
            r = subprocess.run(["git", "-C", _CHECKOUT, "describe", "--tags", "--long", "--dirty",
                                "--match", "v[0-9]*", "--always"],
                               capture_output=True, text=True, timeout=10)
            d = r.stdout.strip()
            if r.returncode == 0 and d:
                m = re.fullmatch(r"v(\d+(?:\.\d+)*)-0-g[0-9a-f]+", d)
                return m.group(1) if m else f"git {d}"
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        with open(_BUILD_FILE) as fh:
            v = fh.read().strip()
        if v:
            return v
    except OSError:
        pass
    try:
        from importlib.metadata import PackageNotFoundError, version as _dist_version
        try:
            return _dist_version("pyglacier")
        except PackageNotFoundError:
            pass
    except ImportError:                                       # pragma: no cover
        pass
    return "unknown"
