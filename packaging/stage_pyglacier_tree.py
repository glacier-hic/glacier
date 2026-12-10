#!/usr/bin/env python3
"""
packaging/stage_pyglacier_tree.py -- put glacier's production drivers, examples and tools into
a copy of the pyglacier package, as pyglacier/_tree/, for the pyglacier wheel (from 1.1.0).

    python packaging/stage_pyglacier_tree.py GLACIER_ROOT PKG_DIR

PKG_DIR is the pyglacier package folder of a copy of python/ (packaging/macos/build_pyglacier.sh
makes it), never the checkout's: _tree/ is build output (.gitignore).  It gets

    _tree/production/   production/'s tracked files
    _tree/examples/     examples/'s tracked files
    _tree/utils/        tools/'s tracked files without glacier's own (fetch, build, the gate:
                        pyglacier.copy_examples.GLACIER_ONLY), and container/image_check.py
                        (glacier-selftest runs it) from packaging/container/
    _tree/BUILD_INFO.txt  the glacier commit they come from

pyglacier.paths finds them there (production_dir, examples_dir, utils_dir) when the package
is not in a checkout, so a Python-only release brings new drivers without a new glacier-macos
wheel.  A wheel holds no links: a link to a file becomes the file, a link to a folder (the
folders' old names, prod_AuAu_0_10_jet -> prod_jet) is left out -- glacier-examples makes those
in every copy (copy_examples.link_old_folders).  Standard library only.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

#: glacier's own tools/ files, not shipped: the same list as pyglacier.copy_examples.GLACIER_ONLY
#: (tests/pyglacier/test_stage_tree.py checks that they agree)
GLACIER_ONLY = ("glacier", "gate.py", "presets.toml", "build_reference.sh", "check_docs.py")

#: what is staged: (source folder in glacier, folder under _tree, top-level names left out)
PARTS = (("production", "production", ()),
         ("examples", "examples", ()),
         ("tools", "utils", GLACIER_ONLY))


def tracked(root: Path, folder: str) -> list[str]:
    """The files git tracks under root/folder, relative to it."""
    out = subprocess.run(["git", "-C", str(root / folder), "ls-files", "-z", "."],
                         check=True, capture_output=True).stdout.decode()
    return [f for f in out.split("\0") if f]


def stage_part(root: Path, folder: str, dest: Path, skip=()) -> tuple[int, list[str]]:
    """Copy root/folder's tracked files into dest -> (files copied, folder links left out)."""
    src = root / folder
    n, dir_links = 0, []
    for rel in tracked(root, folder):
        if rel.split("/", 1)[0] in skip:
            continue
        source = src / rel
        if source.is_symlink() and source.is_dir():
            dir_links.append(rel)          # glacier-examples makes these in the copy
            continue
        if not source.exists():
            raise FileNotFoundError(f"{source}: a tracked link to nothing")
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)       # follows a link to a file: the file
        n += 1
    return n, dir_links


def stage(root: Path, pkg: Path) -> Path:
    """Stage production/, examples/ and tools/ of the glacier checkout ``root`` into
    ``pkg``/_tree -> that folder."""
    root, pkg = root.resolve(), pkg.resolve()
    if not (root / "glacier.lock.toml").is_file():
        raise SystemExit(f"{root} is not a glacier checkout")
    if not (pkg / "__init__.py").is_file() or pkg.name != "pyglacier":
        raise SystemExit(f"{pkg} is not a pyglacier package folder")
    if (root / "python" / "pyglacier").resolve() == pkg:
        raise SystemExit("stage into a copy of python/, not into the checkout")
    tree = pkg / "_tree"
    if tree.exists():
        shutil.rmtree(tree)
    for folder, name, skip in PARTS:
        n, links = stage_part(root, folder, tree / name, skip)
        print(f"stage_pyglacier_tree: {folder}/ -> _tree/{name}/: {n} files"
              + (f" (folder links left out: {', '.join(links)})" if links else ""))
    image_check = root / "packaging" / "container" / "image_check.py"
    (tree / "utils" / "container").mkdir(parents=True, exist_ok=True)
    shutil.copy2(image_check, tree / "utils" / "container" / "image_check.py")
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
                            capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain",
                            "--untracked-files=no"], check=True, capture_output=True,
                           text=True).stdout.strip()
    (tree / "BUILD_INFO.txt").write_text(
        f"glacier {commit}{' (modified)' if dirty else ''}: production/, examples/, tools/ "
        "(as utils/)\n")
    return tree


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    stage(Path(argv[0]), Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
