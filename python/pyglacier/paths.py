"""
python/pyglacier/paths.py

Where the X-SCAPE tree, its build and the main XML are, for scripts and notebooks that live
anywhere -- a copy in a container's /work, a user's own directory -- instead of inside the
tree (docs/Plans/PLAN_container_user.md, step 1).  Pure Python, no build needed.
Paths are absolute but not resolved (symlinks kept), as the production scripts make them.

    XSCAPE          the X-SCAPE tree (the production image sets it to /opt/X-SCAPE);
                    default: the checkout this package sits in -- js-contrib's layout
                    (X-SCAPE/external_packages/js-contrib/contribs/PyJetscape/python/jetscape)
                    or glacier's (glacier/python/pyglacier, X-SCAPE in
                    glacier/external/xscape) -- else the installed tree of the Mac wheel
                    (macOS: site-packages/xscape/share/xscape)
    JETSCAPE_BUILD  the build tree to run; default: <XSCAPE>/build_gpu, or the installed
                    tree itself, which holds music_input, EOS and the tables

The installed tree of the wheel (``cmake --install`` of X-SCAPE) has config/ and the data of
a build tree side by side, so it serves as both XSCAPE and the build.

The production drivers, the examples and the tools come, outside a checkout, with the
pyglacier wheel itself (from 1.1.0: pyglacier/_tree/production, examples, utils, staged by
packaging/stage_pyglacier_tree.py), so a Python-only release changes them without a new
glacier-macos wheel; the Mac wheels up to 1.0.0 had them in their installed tree.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

__all__ = ["pyjetscape_dir", "production_dir", "examples_dir", "utils_dir", "xscape_root",
           "build_dir", "main_xml", "installed_package", "installed_tree", "package_tree"]


def pyjetscape_dir() -> Path:
    """The folder that holds this package (glacier's python/: pyglacier/, the jetscape shim,
    src/, CMakeLists.txt) -- the folder on sys.path."""
    return Path(os.path.abspath(__file__)).parents[1]


def _glacier_root() -> Path | None:
    """The glacier checkout this package sits in (pyjetscape_dir() is its python/), or None."""
    root = pyjetscape_dir().parent
    return root if (root / "glacier.lock.toml").is_file() else None


def package_tree() -> Path | None:
    """The production drivers, examples and tools the pyglacier wheel carries
    (site-packages/pyglacier/_tree: production/, examples/, utils/), or None: a checkout,
    an editable install, or a pyglacier wheel before 1.1.0."""
    tree = Path(os.path.abspath(__file__)).parent / "_tree"
    return tree if tree.is_dir() else None


def _packaged(name: str) -> Path | None:
    tree = package_tree()
    return tree / name if tree is not None and (tree / name).is_dir() else None


def installed_package() -> Path | None:
    """The Mac wheel's package directory (site-packages/xscape: bin, lib, share, the
    compiled core), or None when that wheel is not installed.  Found without importing it."""
    try:
        spec = importlib.util.find_spec("xscape")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.submodule_search_locations:
        return None
    return Path(os.path.abspath(list(spec.submodule_search_locations)[0]))


def release_xy(version: str):
    """(X, Y) of a version string ('1.3.0', 'v1.3.1', '1.3.0 (tree)', '1.3.0+ (git ...)': a
    checkout after that release), or None for one without a release number ('git 12f330d',
    'unknown')."""
    import re
    m = re.match(r"^v?(\d+)\.(\d+)(?:\.\d+)*(?:[+\s]|$)", (version or "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def image_core(package_dir, core_dir=None):
    """The production image's compiled core for an overlay (GLACIER 1.3 on), or None.

    An overlay is a newer glacier tree whose python/ comes first on PYTHONPATH in an existing
    image (glacier-overlay): its pyglacier has no compiled core, and the image's
    (GLACIER_CORE_DIR, which the image sets) is used instead, if it is the same X.Y. Within a
    minor release the bindings do not change (a Python-only patch never needs new ones), so a
    1.3.2 tree runs on a 1.3.0 image but not on a 1.2 or 1.4 one. Returns
    ``(core_file, note)``: the file (None when refused) and why, or None when not an overlay
    (the package has its own core, or no GLACIER_CORE_DIR)."""
    package_dir = Path(package_dir)
    core_dir = core_dir if core_dir is not None else os.environ.get("GLACIER_CORE_DIR")
    if not core_dir or any(package_dir.glob("pyjetscape_core*.so")):
        return None
    core_dir = Path(core_dir)
    if core_dir.resolve() == package_dir.resolve():
        return None
    cores = sorted(core_dir.glob("pyjetscape_core*.so"))
    if not cores:
        return None
    from .version import release_of_tree
    try:
        image = (core_dir / "_build_version.txt").read_text().strip()
    except OSError:
        image = "unknown"
    tree = release_of_tree(package_dir)
    a, b = release_xy(image), release_xy(tree)
    if a and b and a != b:
        return (None, f"the image's compiled core is GLACIER {image}, this tree {tree}: an overlay "
                      f"runs only on an image of its own X.Y ({b[0]}.{b[1]}); pull that image")
    note = (f"the image's compiled core (GLACIER {image}) for this tree ({tree})"
            + ("" if a and b else ": no release number on one side, so no version check"))
    return (cores[0], note)


def installed_tree() -> Path | None:
    """The Mac wheel's X-SCAPE tree (<package>/share/xscape), or None."""
    pkg = installed_package()
    tree = pkg / "share" / "xscape" if pkg is not None else None
    return tree if tree is not None and tree.is_dir() else None


def _checkout_root() -> Path | None:
    """The X-SCAPE checkout this package sits in, or None (an installed package): a glacier
    checkout's external/xscape."""
    glacier = _glacier_root()
    root = glacier / "external" / "xscape" if glacier is not None else None
    return root if root is not None and (root / "config" / "jetscape_main.xml").is_file() else None


def _installed(name: str) -> Path | None:
    tree = installed_tree()
    return tree / name if tree is not None and (tree / name).is_dir() else None


def production_dir() -> Path:
    """The production drivers (prod_hydro, prod_jet, prod_isr) and their
    config/: a glacier checkout's production/, else the pyglacier wheel's (1.1.0 on), else the
    installed tree's (its production/, or the examples/ of a tree that keeps both in one
    folder, as js-contrib up to v1.9 did)."""
    glacier = _glacier_root()
    if glacier is not None and (glacier / "production").is_dir():
        return glacier / "production"
    return (_packaged("production") or _installed("production") or _installed("examples")
            or (glacier or pyjetscape_dir().parent) / "production")


def examples_dir() -> Path:
    """The examples (pythonic/, python_modules/, the example scripts and notebooks): a glacier
    checkout's examples/, else the pyglacier wheel's (1.1.0 on), else the installed tree's."""
    glacier = _glacier_root()
    if glacier is not None and (glacier / "examples").is_dir():
        return glacier / "examples"
    return _packaged("examples") or _installed("examples") or (glacier or pyjetscape_dir().parent) / "examples"


def utils_dir() -> Path:
    """The tools (jobmon.py, prodwizard.py, h5_inspect.py, remote_transfer/, ...; js-contrib's
    utils/ up to v1.9): in a glacier checkout its tools/, else the one in $XSCAPE's js-contrib
    (the v1.9 production image), else the pyglacier wheel's copy (1.1.0 on), else the copy in
    the Mac wheel's installed tree (share/xscape/utils, up to 1.0.0)."""
    glacier = _glacier_root()
    local = (glacier or pyjetscape_dir().parent) / "tools"
    if glacier is not None and (glacier / "tools" / "jobmon.py").is_file():
        return glacier / "tools"
    env = os.environ.get("XSCAPE")
    if env:
        cand = Path(os.path.abspath(env)) / "external_packages" / "js-contrib" / "utils"
        if cand.is_dir():
            return cand
    packaged = _packaged("utils")
    if packaged is not None:
        return packaged
    tree = installed_tree()
    if tree is not None and (tree / "utils").is_dir():
        return tree / "utils"
    return local


def xscape_root() -> Path:
    """The X-SCAPE tree: $XSCAPE, else the checkout this package sits in, else the xscape
    wheel's installed tree."""
    env = os.environ.get("XSCAPE")
    if env:
        return Path(os.path.abspath(env))
    root = _checkout_root() or installed_tree()
    if root is None:
        raise FileNotFoundError(
            "pyglacier.paths: no X-SCAPE tree found -- this package is not inside an X-SCAPE "
            "checkout and the Mac wheel is not installed; set XSCAPE (the tree) and, for "
            "a build other than <XSCAPE>/build_gpu, JETSCAPE_BUILD")
    return root


def build_dir() -> Path:
    """The build tree: $JETSCAPE_BUILD, else <X-SCAPE>/build_gpu, else -- an installed tree,
    which has music_input but no build_gpu -- the X-SCAPE tree itself."""
    env = os.environ.get("JETSCAPE_BUILD")
    if env:
        return Path(os.path.abspath(env))
    root = xscape_root()
    build = root / "build_gpu"
    if not build.exists() and (root / "music_input").is_file():
        return root
    return build


def main_xml() -> Path:
    """X-SCAPE's config/jetscape_main.xml."""
    return xscape_root() / "config" / "jetscape_main.xml"
