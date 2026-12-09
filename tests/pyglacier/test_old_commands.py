"""
tests/test_old_commands.py

The commands' names up to js-contrib v1.9 (xscape-examples, xscape-utils, xscape-run-jobs) run
the GLACIER commands (glacier-*) after a note, until GLACIER 2.0.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PYTHON = Path(__file__).resolve().parents[2] / "python"
ENV = dict(os.environ, PYTHONPATH=os.pathsep.join([str(PYTHON), os.environ.get("PYTHONPATH", "")]))


def _run_as(name, *args):
    code = ("import sys; sys.argv[0] = %r; from pyglacier._old_commands import main; "
            "sys.exit(main())" % name)
    return subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True,
                          env=ENV, cwd="/")


def test_each_old_name_notes_the_new_one_and_runs_it(tmp_path):
    for old in ("xscape-examples", "xscape-utils", "xscape-run-jobs"):
        r = _run_as(old, "--help")
        new = "glacier-" + old.split("-", 1)[1]
        assert f"{old}: the command is {new} since GLACIER 1.0" in r.stderr, r.stderr
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip(), "no help printed"


def test_unknown_name_stops():
    r = _run_as("xscape-nothing")
    assert r.returncode != 0
