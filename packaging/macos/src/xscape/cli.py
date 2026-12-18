"""
The Mac wheel's commands:

    runJetscape USER_XML [MAIN_XML]   X-SCAPE's runJetscape with this install's data, in the
                                       current directory (stops if the XML needs files it
                                       doesn't have: use glacier-run)
    glacier-run -w RUN_DIR -u USER_XML  run_in_workdir.sh: one run in its own directory, any
                                       XML as it is; checks modules, tags and inputs first
    glacier-fetch-data lbt [--from DIR] the LBT tables (236 MB download, 1.1 GB unpacked) into
                                       ~/Library/Caches/xscape, linked into this install
    glacier-fetch-data fno [RUN]        a trained FNO run for the live FNO hydro (1.2 GB) into
                                       ~/Library/Caches/xscape/fno (glacierfno.models; no RUN:
                                       the offered runs)
    glacier-selftest                    the environment: bindings, HDF5 filters, pelicanfs,
                                       paths, EOS table, LBT tables, the FNO (glacierfno.selftest),
                                       one synthetic event

GLACIER's tools (its tools/), run from the copy the pyglacier wheel carries (pyglacier/_tree/utils,
from 1.1.0; share/xscape/utils in the wheels up to 1.0.0; glacier-utils copies it), in this
environment:

    glacier-osdf                        remote_transfer/js_osdf.py: production files on the OSDF
    glacier-upload-follow               upload_follow.py: upload a running production's jobs
    glacier-jobmon                      jobmon.py: watch a run_jobs.sh production
    glacier-prodwizard                  prodwizard.py: plan a production (--machine mac_wheel)
    glacier-h5-inspect                  h5_inspect.py: any HDF5 file, js-contrib formats decoded
    glacier-check-deposition            check_deposition.py: jet jobs with too little deposition
    glacier-gcs                         remote_transfer/js_gcs.py: Google Cloud Storage (its own
                                       environment in ~/.cache/js_gcs, made on first use)
"""

from __future__ import annotations

import argparse
import getopt
import hashlib
import importlib.util
import os
import sys
import types
from pathlib import Path

from . import LBT_TABLES_COMMIT, PACKAGE, TREE, __version__, environment, lbt, xmlcheck

#: sha256 of every LBT table file, written at build time from the tables built against
LBT_SHA256 = PACKAGE / "lbt_tables.sha256"


#: exit status when a check stops a run before it starts (as X-SCAPE's run_xml.py)
EXIT_CHECK = 3
def _utils_dir() -> Path:
    """GLACIER's tools: the pyglacier wheel's copy (pyglacier/_tree/utils, from 1.1.0), else
    the one this wheel had up to 1.0.0 (share/xscape/utils).  Found without importing
    pyglacier, whose import loads the compiled core."""
    try:
        spec = importlib.util.find_spec("pyglacier")
    except (ImportError, ValueError):
        spec = None
    if spec is not None and spec.submodule_search_locations:
        packaged = Path(list(spec.submodule_search_locations)[0]) / "_tree" / "utils"
        if packaged.is_dir():
            return packaged
    return TREE / "utils"


#: GLACIER's tools/ (js-contrib's utils/ up to v1.9)
UTILS = _utils_dir()


def _stop(prog: str, problems: list[str], hint: str) -> int:
    for p in problems:
        print(f"{prog}: {p}", file=sys.stderr)
    print(f"{prog}: nothing was run. {hint}", file=sys.stderr)
    return EXIT_CHECK


def run_jetscape() -> None:
    args = sys.argv[1:]
    user = args[0] if args and not args[0].startswith("-") else None
    if user and os.path.isfile(user) and not os.environ.get("XSCAPE_RUN_HERE"):
        try:
            missing = xmlcheck.cwd_problems(user)
        except Exception:                        # a broken XML: X-SCAPE reports it
            missing = []
        if missing:
            sys.exit(_stop("runJetscape", [
                f"{user} reads files relative to the current directory, and "
                f"{os.getcwd()} lacks them:\n    " + "\n    ".join(missing)],
                "Run it with glacier-run, which prepares a run directory and makes the XML's "
                f"paths absolute:\n    glacier-run -w RUN_DIR -u {user}\n"
                "(XSCAPE_RUN_HERE=1 runs here anyway.)"))
    os.execve(str(PACKAGE / "bin" / "runJetscape"), ["runJetscape", *args], environment())


def _run_args(argv: list[str]) -> tuple[str | None, str | None, bool]:
    """-u, -m and -f of run_in_workdir.sh's arguments (anything else is its business)."""
    try:
        opts, _ = getopt.getopt(argv, "w:u:d:b:m:fh")
    except getopt.GetoptError:
        return None, None, False
    o = dict(opts)
    return o.get("-u"), o.get("-m"), "-f" in o


def run_in_workdir() -> None:
    argv = sys.argv[1:]
    user, main, force = _run_args(argv)
    if user and os.path.isfile(user) and not force:
        main = main or str(TREE / "config" / "jetscape_main.xml")
        try:
            problems = xmlcheck.check_run(user, main)
        except Exception as e:                   # a broken XML: run_xml.py reports it
            problems = [] if "ParseError" in type(e).__name__ else [str(e)]
        if problems:
            sys.exit(_stop("glacier-run", problems, "(-f runs anyway.)"))
    env = environment()
    env["PYTHON"] = sys.executable               # run_xml.py: this environment's Python
    os.execve("/bin/bash", ["bash", str(PACKAGE / "bin" / "run_in_workdir.sh"),
                            "-d", str(TREE), "-b", str(PACKAGE / "bin" / "runJetscape"),
                            *argv], env)


# ------------------------------------------------------------------- js-contrib's tools
def _tool(script: str, env: dict | None = None, args: list[str] | None = None) -> None:
    """Run utils/<script> of the wheel as its own __main__, under the command's name."""
    path = UTILS / script
    prog = os.path.basename(sys.argv[0])
    if not path.is_file():
        sys.exit(f"{prog}: {path} is not in this install (GLACIER's tools come with the "
                 "pyglacier wheel from 1.1.0, with this one up to 1.0.0)")
    os.environ.update(environment())
    os.environ.update(env or {})
    sys.argv = [prog, *(sys.argv[1:] if args is None else args)]
    sys.path.insert(0, str(path.parent))
    # as `python <script>` would run it, but under the command's name: runpy.run_path sets
    # sys.argv[0] to the script's path, which argparse shows in the usage
    main = types.ModuleType("__main__")
    main.__file__ = str(path)
    sys.modules["__main__"] = main
    exec(compile(path.read_text(), str(path), "exec"), main.__dict__)


#: js_osdf.py and upload_follow.py make an environment of their own in ~/.cache/js_osdf
#: unless told not to: this one has their packages (pelicanfs, google-crc32c, h5py)
_OSDF_ENV = {"JS_OSDF_NO_ENV": "1"}


def osdf() -> None:
    _tool("remote_transfer/js_osdf.py", _OSDF_ENV)


def upload_follow() -> None:
    _tool("upload_follow.py", _OSDF_ENV)


def jobmon() -> None:
    _tool("jobmon.py")


def prodwizard() -> None:
    _tool("prodwizard.py")


def h5_inspect() -> None:
    _tool("h5_inspect.py")


def check_deposition() -> None:
    _tool("check_deposition.py")


def gcs() -> None:
    _tool("remote_transfer/js_gcs.py")


def selftest() -> None:
    """The environment, after installing: this install, the LBT tables, then js-contrib's
    container/image_check.py --analysis (the bindings, HDF5 filters, pelicanfs, paths, the
    analysis packages, one synthetic event through awkward, FastJet and mplhep, MUSIC's EoS
    table)."""
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(selftest.__doc__.strip())
        return
    print(f"glacier-selftest: xscape {__version__} at {PACKAGE}")
    try:
        from importlib.metadata import version
        pyg = version("pyglacier")
    except Exception:                       # noqa: BLE001  (not installed as a distribution)
        pyg = "?"
    print(f"glacier-selftest: pyglacier {pyg}; tools in {UTILS}")
    lbt_dir = TREE / "LBT-tables"
    if lbt_dir.is_dir():
        print(f"glacier-selftest: ok    LBT tables {os.path.realpath(lbt_dir)}")
    else:
        print("glacier-selftest: note  LBT tables not fetched yet: glacier-fetch-data lbt "
              "(needed by LBT and Matter's recoil)")
    # the FNO (GLACIER 1.3 on: glacierfno, pyfnohydro3d and mlx come with the wheel's lock):
    # glacierfno does the checks, so they change with a Python-only release
    fno = _fno_module("selftest")
    if fno is None:
        print("glacier-selftest: note  FNO packages not installed (glacierfno): no live FNO hydro")
    else:
        os.environ.setdefault("GLACIERFNO_CACHE", str(_cache() / "fno"))
        if not fno.check(log=lambda line: print(f"glacier-selftest: {line}")):
            sys.exit("glacier-selftest: FAIL  the FNO check above (glacierfno-selftest repeats it)")
    _tool("container/image_check.py", args=["--analysis"])


def _cache() -> Path:
    return Path(os.environ.get("XSCAPE_CACHE", Path.home() / "Library" / "Caches" / "xscape"))


def _fno_module(name: str):
    """glacierfno's module ``name`` (the FNO packages of the wheel's lock, GLACIER 1.3 on), or
    None when glacierfno is not installed."""
    if importlib.util.find_spec("glacierfno") is None:
        return None
    return importlib.import_module(f"glacierfno.{name}")


def _check_lbt(tables: Path) -> list[str]:
    """Files of ``tables`` whose sha256 differs from the build's (empty: all match)."""
    bad = []
    for line in LBT_SHA256.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        f = tables / name
        h = hashlib.sha256()
        try:
            with open(f, "rb") as fh:
                for block in iter(lambda: fh.read(1 << 22), b""):
                    h.update(block)
        except OSError:
            bad.append(name)
            continue
        if h.hexdigest() != digest:
            bad.append(name)
    return bad


def fetch_data(argv=None) -> int:
    p = argparse.ArgumentParser(prog="glacier-fetch-data",
                                description="Fetch the data that is not in the wheel.")
    p.add_argument("what", choices=["lbt", "fno"],
                   help="lbt: the LBT tables; fno: a trained FNO run (glacierfno.models)")
    p.add_argument("run", nargs="?", help="fno: the run (no RUN: the offered runs)")
    p.add_argument("--from", dest="src", metavar="DIR",
                   help="use LBT tables already on disk (e.g. a checkout's "
                        "external_packages/LBT-tables): checked, then linked, not copied")
    a = p.parse_args(argv)
    if a.what == "fno":
        models = _fno_module("models")
        if models is None:
            print("glacier-fetch-data: the FNO packages (glacierfno) are not installed in this "
                  "environment", file=sys.stderr)
            return 1
        args = [a.run] if a.run else ["--list"]
        return models.main(args + ["--cache-dir", str(_cache() / "fno")])
    if a.run:
        p.error("lbt takes no RUN")
    if a.src:
        target = Path(a.src).expanduser().resolve()
    else:
        target = _cache() / f"LBT-tables-{LBT_TABLES_COMMIT[:7]}"
        if not target.is_dir():
            lbt.download(target, LBT_TABLES_COMMIT)
    bad = _check_lbt(target)
    if bad:
        print(f"glacier-fetch-data: {target}: {len(bad)} file(s) missing or different from the "
              f"build's: {', '.join(bad[:5])}", file=sys.stderr)
        return 1
    link = TREE / "LBT-tables"
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        print(f"glacier-fetch-data: {link} is a directory; left as it is", file=sys.stderr)
        return 1
    link.symlink_to(target, target_is_directory=True)
    print(f"glacier-fetch-data: LBT tables {target} (checked) -> {link}")
    return 0


#: the commands' names up to js-contrib v1.9 (xscape-*): the GLACIER commands, until GLACIER 2.0
_OLD = {"xscape-run": "run_in_workdir", "xscape-fetch-data": "fetch_data",
        "xscape-selftest": "selftest", "xscape-osdf": "osdf", "xscape-upload-follow": "upload_follow",
        "xscape-jobmon": "jobmon", "xscape-prodwizard": "prodwizard",
        "xscape-h5-inspect": "h5_inspect", "xscape-check-deposition": "check_deposition",
        "xscape-gcs": "gcs"}


def old_command():
    """An xscape-* command: a note, then the glacier-* command of the same name."""
    old = os.path.basename(sys.argv[0])
    if old not in _OLD:
        raise SystemExit(f"{old}: no such command")
    print(f"{old}: the command is glacier-{old.split('-', 1)[1]} since GLACIER 1.0 "
          "(the old name goes in 2.0)", file=sys.stderr)
    return globals()[_OLD[old]]()
