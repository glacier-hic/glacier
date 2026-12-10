"""
python/pyglacier/copy_examples.py

``glacier-examples [DEST]`` -- copy PyJetscape's examples into a writable directory: the
console script of the installed package (the Mac wheel, glacier-macos), the Python twin of the
production image's utils/container/glacier-examples.

``glacier-utils [DEST]`` -- the same for the tools (glacier's tools/, js-contrib's utils/ up
to v1.9: jobmon.py, prodwizard.py, h5_inspect.py, remote_transfer/, ...), to read or adapt;
pyglacier.paths.utils_dir().

The examples write next to themselves, and an installed or image tree is read-only, so
they run from a copy:

    glacier-examples                 # -> /work/production, /work/examples in the image,
                                    #    else ./production, ./examples
    glacier-examples ~/glacier-work        # -> ~/glacier-work/production, ~/glacier-work/examples

Copies the production drivers and their configs (pyglacier.paths.production_dir()) to
DEST/production and the examples (pyglacier.paths.examples_dir(): pythonic/, python_modules/,
the example scripts) to DEST/examples, side by side as in the glacier repository, so their links
to each other (examples -> ../../production/config) keep working; AGENTS.md and CLAUDE.md (the
notes for coding assistants) also to DEST, unless it has them.  DEST may exist and hold other
things (a glacier-analysis clone, the tools' copy); DEST/production and DEST/examples must be new or
empty.  An installed tree that keeps both in one folder (up to js-contrib v1.9) is copied as it
is, into a new or empty DEST.  Without outputs (out/, out_*/, *.h5, *.root) and caches; in a
git checkout, the tracked files only.  Never overwrites.  The copies find the X-SCAPE tree and
its build through pyglacier.paths ($XSCAPE, $JETSCAPE_BUILD, else the checkout or the
installed tree).
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys

from pathlib import Path

from . import paths

#: left out of a copy made outside git: outputs and caches
_EXCLUDE = ("__pycache__", ".ipynb_checkpoints", "out", "out_*", "*.h5", "*.root")


def _in_git_checkout(path: str) -> bool:
    """A .git in ``path`` or above -- checked without running git, which on a Mac without
    the Command Line Tools opens an install dialog."""
    path = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def _in_package_tree(src: str) -> bool:
    """``src`` is in pyglacier's packaged tree (pyglacier/_tree of an installed wheel)."""
    tree = paths.package_tree()
    if tree is None:
        return False
    try:
        return Path(os.path.realpath(src)).is_relative_to(os.path.realpath(tree))
    except (OSError, ValueError):
        return False


def _tracked_files(src: str) -> list[str] | None:
    """The files git tracks under ``src`` (relative paths), or None: outside a checkout, in
    pyglacier's packaged tree, or where git tracks nothing (an installed package in a venv that
    sits inside some other git repository: there git lists nothing, and the copy must not come
    out empty)."""
    if _in_package_tree(src) or not _in_git_checkout(src):
        return None
    try:
        r = subprocess.run(["git", "-C", src, "ls-files", "-z", "."], capture_output=True,
                           timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [f for f in r.stdout.decode().split("\0") if f] or None


def copy_tree(src: str, dest: str, prog: str = "glacier-examples", skip=()) -> str:
    """Copy ``src`` into ``dest`` (new or empty) -> ``src``: in a git checkout the tracked
    files only, else everything but outputs and caches (_EXCLUDE); never the top-level
    names in ``skip``."""
    if not os.path.isdir(src):
        raise FileNotFoundError(f"{prog}: nothing to copy at {src}")
    if os.path.exists(dest) and os.listdir(dest):
        raise FileExistsError(f"{prog}: {dest} exists and is not empty; give another "
                              "directory (nothing is overwritten)")
    os.makedirs(dest, exist_ok=True)
    tracked = _tracked_files(src)
    if tracked is not None:
        for rel in tracked:
            if rel.split("/", 1)[0] in skip:
                continue
            target = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            source = os.path.join(src, rel)
            if os.path.islink(source):        # a link stays a link (the old folder names, 1.1.0)
                os.symlink(os.readlink(source), target)
            else:
                shutil.copy2(source, target)
    else:
        def ignore(_dir, names):
            top = os.path.realpath(_dir) == os.path.realpath(src)
            return {n for n in names if any(fnmatch.fnmatch(n, p) for p in _EXCLUDE)
                    or (top and n in skip)}
        shutil.copytree(src, dest, ignore=ignore, dirs_exist_ok=True, symlinks=True)
    return src


#: the production folders' names until 1.0.0 -> their names from 1.1.0: links in every copy,
#: until 2.0 (a wheel cannot hold links, so the copy makes them, whatever it was copied from)
OLD_FOLDERS = {"prod_AuAu_0_10_jet": "prod_jet", "prod_AuAu_0_10": "prod_hydro",
               "prod_OO_isr": "prod_isr"}


def link_old_folders(production: str) -> list[str]:
    """In a copy of production/: a link per old folder name whose new folder is there and
    whose old name is free -> the links made."""
    made = []
    for old, new in OLD_FOLDERS.items():
        link = os.path.join(production, old)
        if os.path.isdir(os.path.join(production, new)) and not os.path.lexists(link):
            os.symlink(new, link)
            made.append(old)
    return made


def copy_examples(dest: str) -> str:
    """Copy the production and the examples into DEST/production and DEST/examples (each new
    or empty; DEST may hold other things) -> the source directory (their parent).  An
    installed tree with one folder for both: into ``dest`` itself, new or empty."""
    prod, ex = paths.production_dir(), paths.examples_dir()
    if os.path.realpath(prod) == os.path.realpath(ex):          # one folder for both
        return copy_tree(str(ex), dest, "glacier-examples")
    targets = (os.path.join(dest, "production"), os.path.join(dest, "examples"))
    for t in targets:                                  # check both before copying either
        if os.path.exists(t) and (not os.path.isdir(t) or os.listdir(t)):
            raise FileExistsError(f"glacier-examples: {t} exists and is not empty; give another "
                                  "DEST (nothing is overwritten)")
    copy_tree(str(prod), targets[0], "glacier-examples")
    link_old_folders(targets[0])
    copy_tree(str(ex), targets[1], "glacier-examples")
    for name in ("AGENTS.md", "CLAUDE.md"):            # for an assistant opened in DEST
        src, to = os.path.join(ex, name), os.path.join(dest, name)
        if os.path.isfile(src) and not os.path.lexists(to):
            shutil.copy2(src, to)
    return str(os.path.dirname(os.path.realpath(prod)))


#: glacier's own tools/ files (fetch, build, the gate): not part of a user's copy of the tools
GLACIER_ONLY = ("glacier", "gate.py", "presets.toml", "build_reference.sh", "check_docs.py")


def copy_utils(dest: str) -> str:
    """Copy the tools (glacier's tools/, js-contrib's utils/ up to v1.9) into ``dest`` (new or
    empty) -> the source directory."""
    return copy_tree(str(paths.utils_dir()), dest, "glacier-utils", skip=GLACIER_ONLY)


def main(argv=None) -> int:
    default = "/work" if os.path.isdir("/work") else "."
    p = argparse.ArgumentParser(
        prog="glacier-examples",
        description="Copy the production drivers and the examples into DEST/production and "
                    "DEST/examples, writable copies to run and adapt.")
    p.add_argument("dest", nargs="?", default=default,
                   help="the parent directory; its production/ and examples/ must be new or "
                        f"empty (default: {'/work' if default == '/work' else 'the current directory'})")
    a = p.parse_args(argv)
    dest = os.path.abspath(os.path.expanduser(a.dest))
    try:
        src = copy_examples(dest)
    except (FileNotFoundError, FileExistsError) as e:
        print(e, file=sys.stderr)
        return 1
    split = os.path.isdir(os.path.join(dest, "production"))
    print(f"glacier-examples: {src} -> "
          + (f"{os.path.join(dest, 'production')}, {os.path.join(dest, 'examples')}" if split else dest))
    first = (os.path.join(dest, "examples", "pythonic") if split
             else os.path.join(dest, "pythonic"))
    print(f"  e.g. cd {first} && python oo_workflow.py --events 1")
    return 0


def utils_main(argv=None) -> int:
    default = "/work/utils" if os.path.isdir("/work") else "utils"
    p = argparse.ArgumentParser(
        prog="glacier-utils",
        description="Copy the production, monitoring, transfer and inspection tools "
                    "(glacier's tools/) into a writable directory, to read or adapt.")
    p.add_argument("dest", nargs="?", default=default,
                   help=f"new or empty directory (default: {default})")
    a = p.parse_args(argv)
    dest = os.path.abspath(os.path.expanduser(a.dest))
    try:
        src = copy_utils(dest)
    except (FileNotFoundError, FileExistsError) as e:
        print(e, file=sys.stderr)
        return 1
    print(f"glacier-utils: {src} -> {dest}")
    print(f"  e.g. python {os.path.join(dest, 'h5_inspect.py')} --help")
    return 0


if __name__ == "__main__":
    sys.exit(main())
