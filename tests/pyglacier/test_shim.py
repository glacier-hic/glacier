"""
tests/test_shim.py

The package's former name: ``jetscape`` (PyJetscape of js-contrib up to v1.9) is pyglacier,
through the shim python/jetscape -- the same module objects, not copies, so code written for
js-contrib (the examples, FastHydro, js-analysis) runs unchanged.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

PYTHON = Path(__file__).resolve().parents[2] / "python"
sys.path.insert(0, str(PYTHON))

import jetscape  # noqa: E402
import pyglacier  # noqa: E402


def test_the_package_is_pyglacier():
    assert jetscape is pyglacier
    assert Path(jetscape.__file__).parent == PYTHON / "pyglacier"


def test_modules_are_the_same_objects():
    import jetscape.hadrons_h5 as old
    import pyglacier.hadrons_h5 as new
    assert old is new
    assert old.HadronFileReader is new.HadronFileReader
    assert new.__spec__.name == "pyglacier.hadrons_h5"     # its own spec, not the alias's


def test_subpackages_and_from_imports():
    from jetscape.prod import options as old
    import pyglacier.prod.options as new
    from jetscape import paths
    assert old is new and paths is pyglacier.paths
    assert sys.modules["pyglacier.prod"].__spec__.name == "pyglacier.prod"


def test_missing_modules_stay_missing():
    assert importlib.util.find_spec("jetscape.no_such_module") is None


def test_python_m_runs_the_pyglacier_module():
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(PYTHON), os.environ.get("PYTHONPATH", "")]))
    for name in ("jetscape", "pyglacier"):
        r = subprocess.run([sys.executable, "-m", f"{name}.repad_h5", "--help"],
                           capture_output=True, text=True, env=env, cwd="/")
        assert r.returncode == 0, r.stderr
        assert "usage:" in r.stdout and "--choose-ntau" in r.stdout
