"""
tests/test_shim.py

The package's former name: ``jetscape`` (PyJetscape of js-contrib up to v1.9) is pyglacier,
through the shim python/jetscape -- the same module objects, not copies, so code written for
js-contrib (the examples, FastHydro, glacier-analysis) runs unchanged. Since GLACIER step 6.9 the
first import of the old name warns (DeprecationWarning, at the importing line).
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import warnings
from pathlib import Path

PYTHON = Path(__file__).resolve().parents[2] / "python"
sys.path.insert(0, str(PYTHON))

with warnings.catch_warnings():                # the warning itself: the tests at the end
    warnings.simplefilter("ignore", DeprecationWarning)
    import jetscape  # noqa: E402
import pyglacier  # noqa: E402

ENV = dict(os.environ, PYTHONPATH=os.pathsep.join([str(PYTHON), os.environ.get("PYTHONPATH", "")]))
OLD_NAME = "the package name 'jetscape'"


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
    for name in ("jetscape", "pyglacier"):
        r = subprocess.run([sys.executable, "-m", f"{name}.repad_h5", "--help"],
                           capture_output=True, text=True, env=ENV, cwd="/")
        assert r.returncode == 0, r.stderr
        assert "usage:" in r.stdout and "--choose-ntau" in r.stdout


def _run(tmp_path, code, *opts):
    script = tmp_path / "uses_old_name.py"
    script.write_text(code)
    return subprocess.run([sys.executable, *opts, str(script)], capture_output=True, text=True,
                          env=ENV, cwd=str(tmp_path))


def test_old_name_warns_at_the_importing_line(tmp_path):
    r = _run(tmp_path, "import os\nimport jetscape.hadrons_h5\nprint(jetscape.__name__)\n")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "pyglacier"
    assert "uses_old_name.py:2: DeprecationWarning: " + OLD_NAME in r.stderr
    assert "import pyglacier instead" in r.stderr
    assert r.stderr.count("DeprecationWarning") == 1             # once per process


def test_old_name_through_import_module_names_the_caller(tmp_path):
    r = _run(tmp_path, "import importlib\nimportlib.import_module('jetscape')\n")
    assert "uses_old_name.py:2: DeprecationWarning" in r.stderr, r.stderr


def test_old_name_fails_under_error_filter(tmp_path):
    r = _run(tmp_path, "import jetscape\n", "-W", "error:" + OLD_NAME + ":DeprecationWarning")
    assert r.returncode != 0 and "DeprecationWarning" in r.stderr


def test_pyglacier_imports_without_the_warning(tmp_path):
    r = _run(tmp_path, "import pyglacier, pyglacier.hadrons_h5, pyglacier.prod.options\n",
             "-W", "error:" + OLD_NAME + ":DeprecationWarning")
    assert r.returncode == 0, r.stderr
