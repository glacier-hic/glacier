"""pyglacier's version, for the provenance of the files it writes (``glacier_version``).

    from pyglacier.version import version
    version()   # '1.0.0' (installed, or a checkout at the tag v1.0.0), 'git 12f330d' (a checkout
                # between releases; '-dirty' with modified files), 'unknown'

A glacier checkout answers with git (its release tags are vX.Y.Z): the source the files came from.
Otherwise the version a build wrote next to the package (``_build_version.txt``: the production
image, which has neither git nor an installed distribution), else a source tree's
``packaging/macos/versions.env`` ('1.3.1 (tree)': a glacier tree without git, e.g. an overlay copied
into a container), else the installed distribution's version (the Mac wheel, pip).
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
    tree = _tree_version(_HERE)
    if tree:
        return tree
    try:
        from importlib.metadata import PackageNotFoundError, version as _dist_version
        try:
            return _dist_version("pyglacier")
        except PackageNotFoundError:
            pass
    except ImportError:                                       # pragma: no cover
        pass
    return "unknown"


def _tree_version(package_dir) -> str:
    """'X.Y.Z (tree)' from a glacier tree's packaging/macos/versions.env (PYGLACIER_VERSION, the
    release the tree is or leads to), for a tree without git; '' if there is none."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(str(package_dir))))
    try:
        with open(os.path.join(root, "packaging", "macos", "versions.env")) as fh:
            text = fh.read()
    except OSError:
        return ""
    m = re.search(r"^PYGLACIER_VERSION=([0-9][^\s#]*)", text, re.M)
    return f"{m.group(1)} (tree)" if m else ""


def release_of_tree(package_dir) -> str:
    """The version of the pyglacier in ``package_dir`` (another tree than this one, e.g. an
    overlay's): its checkout's git version, else its pyproject.toml's, else 'unknown'."""
    package_dir = os.path.abspath(str(package_dir))
    checkout = os.path.dirname(os.path.dirname(package_dir))
    if os.path.exists(os.path.join(checkout, ".git")):
        try:
            r = subprocess.run(["git", "-C", checkout, "describe", "--tags", "--long", "--dirty",
                                "--match", "v[0-9]*", "--always"],
                               capture_output=True, text=True, timeout=10)
            d = r.stdout.strip()
            m = re.fullmatch(r"v(\d+(?:\.\d+)*)-(\d+)-g[0-9a-f]+(-dirty)?", d)
            if r.returncode == 0 and m:
                return m.group(1) if m.group(2) == "0" and not m.group(3) else f"{m.group(1)}+ (git {d})"
        except (OSError, subprocess.SubprocessError):
            pass
    return _tree_version(package_dir) or "unknown"


if __name__ == "__main__":       # python version.py [--tree PYGLACIER_DIR]: glacier-overlay uses it
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--tree":
        print(release_of_tree(sys.argv[2]))
    else:
        print(version())
