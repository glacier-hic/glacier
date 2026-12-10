"""
pyglacier.glacier_prod -- one production job from any folder: the command glacier-prod.

    glacier-prod DRIVER [driver options...]
    glacier-prod jet-wake --events 2 --seed 1 --write-particlize both
    glacier-prod jet --events 20 --seed 1 --reuse 10 --user-xml ../config/AuAu_SIMS_2d_AA22.xml --fs-gpu
    glacier-prod vacuum --events 1000 --seed 1 --user-xml ../config/pp19_200.xml
    glacier-prod jet-wake --help                 # the driver's options
    glacier-prod --list                          # the drivers and where they are

DRIVER is a name of pyglacier.jobs.DRIVERS (hydro, jet-wake, jet, jet-wake-2d, vacuum, isr), the
same names as glacier-run-jobs --driver, or a driver's path.  The command runs the driver with
the arguments as given, its output on the terminal, as `python run_prod_jet.py ...` in the
driver's folder would, except:

- the driver is the one of the production tree the current folder is in (cd my_copy/prod_jet:
  that copy's, also edited), else pyglacier's (production_dir(): the checkout's, the installed
  package's, the image's /opt/glacier/production);
- --outdir defaults to ./out of the current folder (the drivers' own default, their folder's out/,
  is inside site-packages in an installed package and read-only in the container);
- a relative ../X that does not exist from the current folder but does from the driver's (the
  examples' ../config/X.xml) is that file, with a note (pyglacier.jobs.driver_relative).

A campaign of the same driver: glacier-run-jobs --driver DRIVER (pyglacier.jobs).
"""

from __future__ import annotations

import os
import sys

from .jobs import DRIVERS, _logical_abspath, driver_relative, driver_roots, driver_script

USAGE = __doc__.split("\n\n")[1]


def _has_outdir(args: list) -> bool:
    return any(a == "--outdir" or a.startswith("--outdir=") for a in args)


def command(argv: list) -> list:
    """The driver's command line (python, the driver, its arguments) for glacier-prod's ``argv``."""
    name, args = argv[0], list(argv[1:])
    script = driver_script(name, what="glacier-prod")
    args = driver_relative(args, script)
    if not _has_outdir(args) and not {"-h", "--help"} & set(args):
        args += ["--outdir", _logical_abspath("out")]
    return [sys.executable, script, *args]


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(USAGE)
        print("\n  drivers: " + ", ".join(DRIVERS) + "   (glacier-prod --list: where they are)")
        return 0 if argv else 2
    if argv[0] == "--list":
        for name, rel in DRIVERS.items():
            roots = driver_roots(rel)
            found = next((str(r / rel) for r in roots if (r / rel).is_file()), "(not found)")
            print(f"  {name:12s} {found}")
        return 0
    cmd = command(argv)
    print(f"glacier-prod: {' '.join(cmd[1:])}", file=sys.stderr, flush=True)
    os.execv(cmd[0], cmd)
    return 0  # not reached


if __name__ == "__main__":
    sys.exit(main())
