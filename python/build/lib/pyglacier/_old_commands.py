"""The commands' names up to js-contrib v1.9, xscape-examples, xscape-utils and xscape-run-jobs:
they run the GLACIER command of the same name (glacier-*) after a note, until GLACIER 2.0."""
from __future__ import annotations

import os
import sys


def main():
    old = os.path.basename(sys.argv[0])
    new = "glacier-" + old.split("-", 1)[1] if old.startswith("xscape-") else old
    print(f"{old}: the command is {new} since GLACIER 1.0 (the old name goes in 2.0)",
          file=sys.stderr)
    if new == "glacier-examples":
        from .copy_examples import main as run
    elif new == "glacier-utils":
        from .copy_examples import utils_main as run
    elif new == "glacier-run-jobs":
        from .jobs import main as run
    else:
        raise SystemExit(f"{old}: no such command")
    return run()
