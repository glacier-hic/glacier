"""
tests/test_converter_scripts.py

The converters' code is in the package (GLACIER step 4(b)): pyglacier.hadronize, pyglacier.root_out
and pyglacier.h5_to_root.  The scripts at the old paths -- example/prod_jet/hadronize.py,
run_h5toROOT.py, root_export/hadrons_to_root.py -- are thin wrappers with the same names and
options, and hadronize.py keeps its default hadronization XML (../config/hadronize.xml);
run_hadronize.py imports pyglacier.hadronize instead of loading hadronize.py by its path.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
JET = ROOT / "production" / "prod_jet"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_hadronize_script_is_the_package_code():
    from pyglacier import hadronize
    hz = _load(JET / "hadronize.py", "_t_hadronize")
    for name in ("TAGS", "background_samples", "_complete", "open_input", "production_key",
                 "check_settings", "JetFileInput"):
        assert getattr(hz, name) is getattr(hadronize, name), name
    a = hz.parse_args(["x_particlize.h5"])
    assert a.hadronize_xml == os.path.join(os.path.dirname(str(JET)), "config", "hadronize.xml")
    assert os.path.exists(a.hadronize_xml)
    assert a.build == hadronize.BUILD and a.main_xml == hadronize.MAIN_XML


def test_run_hadronize_imports_the_module():
    from pyglacier import hadronize
    rh = _load(JET / "run_hadronize.py", "_t_run_hadronize")
    assert rh.hz is hadronize and rh.HADRONIZE == str(JET / "hadronize.py")
    plan = rh.Plan(["--oversample", "3"])
    assert plan.h.hadronize_xml == os.path.join(rh.CONFIG, "hadronize.xml")


def test_root_scripts_are_the_package_code():
    from pyglacier import h5_to_root, root_out
    r2r = _load(JET / "run_h5toROOT.py", "_t_run_h5toROOT")
    h2r = _load(JET / "root_export" / "hadrons_to_root.py", "_t_hadrons_to_root")
    for name in ("main", "find_stems", "convert_stem", "write_campaign", "TAGS", "DEFAULT_TAGS"):
        assert getattr(r2r, name) is getattr(h5_to_root, name), name
    for name in ("main", "load_columns", "write_uproot", "have_pyroot"):
        assert getattr(h2r, name) is getattr(root_out, name), name


def test_commands_are_declared_and_the_old_scripts_forward():
    """1.1.0: glacier-to-root, glacier-to-hepmc3 (and glacier-rehadronize) are console scripts;
    the scripts at the old paths run the same code, with the same options, until 2.0."""
    import tomllib
    from pyglacier import hepmc3_out
    scripts = tomllib.loads((ROOT / "python" / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts["glacier-to-root"] == "pyglacier.h5_to_root:main"
    assert scripts["glacier-to-hepmc3"] == "pyglacier.hepmc3_out:main"
    h3 = _load(JET / "hadrons_to_hepmc3.py", "_t_hadrons_to_hepmc3")
    assert h3._impl is hepmc3_out
    a, b = h3.parse_args(["out/", "--out", "x.hepmc", "-j", "2", "--parts", "3"]), \
        hepmc3_out.parse_args(["out/", "--out", "x.hepmc", "-j", "2", "--parts", "3"])
    assert vars(a) == vars(b)
    for mod in ("pyglacier.h5_to_root", "pyglacier.hepmc3_out", "pyglacier.root_out"):
        r = subprocess.run([sys.executable, "-m", mod, "--help"], capture_output=True, text=True,
                           cwd=ROOT / "python")
        assert r.returncode == 0 and "usage" in r.stdout, (mod, r.stderr[-500:])
    moved = ROOT / "tools" / "root_export"
    for name in ("check_h5_vs_root.py", "bench_formats.py", "read_bench.C", "README.md"):
        assert (moved / name).is_file() and not (JET / "root_export" / name).exists(), name


def test_scripts_answer_help():
    for script in (JET / "hadronize.py", JET / "run_h5toROOT.py", JET / "hadrons_to_hepmc3.py",
                   JET / "root_export" / "hadrons_to_root.py", JET / "run_hadronize.py",
                   ROOT / "tools" / "root_export" / "check_h5_vs_root.py"):
        r = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
        assert r.returncode == 0 and "usage" in r.stdout, (script, r.stderr[-500:])


def test_container_writes_every_command(tmp_path):
    """The image has pyglacier on PYTHONPATH, not pip-installed: make_commands.py writes the
    [project.scripts] commands pip would; existing ones (the image's helpers) are kept."""
    import tomllib
    root = ROOT
    with open(root / "python" / "pyproject.toml", "rb") as f:
        scripts = tomllib.load(f)["project"]["scripts"]
    (tmp_path / "glacier-utils").write_text("#!/bin/sh\necho mine\n")
    subprocess.run([sys.executable, str(root / "packaging/container/make_commands.py"),
                    str(root / "python/pyproject.toml"), str(tmp_path)], check=True,
                   capture_output=True)
    assert set(scripts) <= {p.name for p in tmp_path.iterdir()}
    assert (tmp_path / "glacier-utils").read_text() == "#!/bin/sh\necho mine\n"
    env = dict(os.environ, PYTHONPATH=str(root / "python"))
    for cmd in ("glacier-to-root", "glacier-to-hepmc3"):
        r = subprocess.run([sys.executable, str(tmp_path / cmd), "--help"], env=env,
                           capture_output=True, text=True)
        assert r.returncode == 0 and r.stdout.startswith(f"usage: {cmd}"), r.stderr
