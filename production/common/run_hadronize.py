#!/usr/bin/env python3
"""
production/common/run_hadronize.py (linked from prod_jet/): the code is pyglacier.run_hadronize,
also the command ``glacier-hadronize`` (GLACIER 1.1.0); this script keeps its path, its options,
and runs this folder's hadronize.py with ../config/hadronize.xml as before.

Hadronize a campaign: hadronize.py on every complete ``*_particlize.h5``, P at a time.  The
run_jobs.sh counterpart for the hadronization step (PLAN_particlize_h5.md).

    ./run_hadronize.py out_had -j 4 --oversample 500 --n-frag 50
    ./run_hadronize.py out_had -j 4 --oversample 200 --oversample-bg auto      # --reuse runs
    ./run_hadronize.py out_had -j 4 --follow --oversample 500 --n-frag 50      # during
                                                                               # run_jobs.sh
    ./run_hadronize.py out_had --dry-run --oversample 500                      # the plan only
    ./run_hadronize.py out_had -j 4 --oversample 500 --n-frag 50 \
                       --keep-bits-p 12 --keep-bits-x 8      # rounded p, x: 58% of the disk
    ./run_hadronize.py out_had -j 4 --oversample 500 --n-frag 50 \
                       --eta-max 2                           # only |eta| < 2: ~60% of the disk
    ./run_hadronize.py out_had -j 4 --oversample 500 --n-frag 50 \
                       --charged --no-x                      # charged, no positions

INPUTS are directories (their ``*_particlize.h5``), particlize files, or glob patterns.
Every option not listed under "run_hadronize options" goes to each hadronize.py unchanged
(--oversample, --oversample-bg, --n-frag, --tags, --seed, --events, --out-dir,
--keep-bits-p, --keep-bits-x, --eta-max, --charged, --no-x, --hadronize-xml, --build, ...);
they are checked once before anything starts.  Keep them the same for the whole campaign:
completed files are skipped whatever settings made them.

- **Only complete inputs.**  A particlize file is written event by event while its job runs
  and marked ``complete`` when the job ends; only complete files are hadronized.  Files
  still being written are reported as incomplete (without --follow) or waited for.
- **Restarting.**  ``--skip-complete`` is passed unless you pass ``--force``: files whose
  hadron outputs are all complete are skipped without starting a process, missing or
  incomplete outputs are redone.  Re-running the same command finishes an interrupted pass.
- **--follow** hadronizes files as a running ``run_jobs.sh`` campaign completes them.  It
  stops when every input directory holds ``run_jobs.finished`` (written by run_jobs.sh at
  the end of a campaign) and nothing is left to do, or after ``--idle-exit`` minutes with no
  new work and nothing running.
- **Logs** are appended to ``<stem>_hadronize.log`` next to the outputs.  A summary at the
  end lists what was done, skipped, failed and left incomplete; the exit code is 1 if a
  hadronize.py run failed.  Ctrl-C stops the running processes: they close their outputs as
  incomplete (within one iSS pass, up to ~90 s; a second Ctrl-C kills them at once), and
  the next run redoes those files.
- **Memory.**  Each process needs ~1.6 GB; beyond ~1500 iSS oversamples (of its largest
  surface, e.g. an --oversample-bg auto background) ~0.3 MB more per oversample.  A warning
  is printed when P processes would not fit into the available memory.

hadronize.py runs on one core, so P up to the number of free cores is useful; while GPU
jobs run on the same machine, leave them their cores (on the GB10 3-4 processes keep up
with a four-job campaign).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HADRONIZE = os.path.join(HERE, "hadronize.py")       # run per file, in its own process
CONFIG = os.path.join(os.path.dirname(HERE), "config")
sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
from pyglacier import run_hadronize as _impl  # noqa: E402

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})
PROG = "run_hadronize.py"


def parse_args(argv=None):
    return _impl.parse_args(argv, PROG, __doc__)


def Plan(passthrough):                                # noqa: N802 - the class, with this CONFIG
    return _impl.Plan(passthrough, CONFIG, PROG)


def main(argv=None):
    return _impl.main(argv, CONFIG, [sys.executable, HADRONIZE], PROG, __doc__)


if __name__ == "__main__":
    raise SystemExit(main())
