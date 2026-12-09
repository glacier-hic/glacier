"""
tests/pyglacier/test_rehadronize_package.py

GLACIER 1.1.0: the rehadronization code is pyglacier.rehadronize (colorless, icolored, replay,
negative), production/common/ holds the scripts with the old options, prod_OO_isr/ links to
them, and the command glacier-rehadronize runs the modes.  Which hadronizer made a jet_frag
file decides what replay and negative do: a Colorless file (no hadronization_input/) is
replayed from its partons/, and negative refuses it.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
PROD = ROOT / "production"
SCRIPTS = {"rehadronize_colorless.py": "colorless", "rehadronize_icolored.py": "icolored",
           "rehadronize_jets.py": "replay", "negative_hadrons.py": "negative"}


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _jet_frag(path, *, hin=False, partons=True, **attrs):
    import h5py

    with h5py.File(path, "w") as f:
        f.attrs["tag"] = "jet_frag"
        for k, v in attrs.items():
            f.attrs[k] = v
        if partons:
            f.create_group("partons").create_dataset("data", data=np.zeros((1, 14)))
        if hin:
            f.create_group("hadronization_input").create_dataset("data", data=np.zeros((1, 8)))
    return str(path)


@pytest.mark.parametrize("script,mod", sorted(SCRIPTS.items()))
def test_scripts_are_the_package_code(script, mod):
    pytest.importorskip("h5py")
    impl = __import__(f"pyglacier.rehadronize.{mod}", fromlist=["main"])
    for where in ("common", "prod_OO_isr"):              # the script and its old path (a link)
        s = _load(PROD / where / script, f"_t_{where}_{mod}")
        assert s.CONFIG == str(PROD / "config")
        assert s._impl is impl
        names = [k for k, v in vars(impl).items() if callable(v) and not k.startswith("_")
                 and getattr(v, "__module__", "") == impl.__name__ and k not in ("main", "parse_args")]
        assert all(getattr(s, k) is getattr(impl, k) for k in names)
        assert s.parse_args.__module__ != impl.__name__        # the script passes its CONFIG
    assert (PROD / "prod_OO_isr" / script).is_symlink()
    assert (PROD / "prod_OO_isr" / script).resolve() == (PROD / "common" / script).resolve()


def test_shared_production_tools_moved_to_common():
    for name in ("hadronize.py", "run_hadronize.py", "add_initiators.py"):
        assert (PROD / "common" / name).is_file() and not (PROD / "common" / name).is_symlink()
        old = PROD / "prod_AuAu_0_10_jet" / name
        assert old.is_symlink() and old.resolve() == (PROD / "common" / name).resolve()
    assert not (PROD / "common" / "run_jobs.sh").is_symlink()


def test_colorless_default_hadronize_xml():
    pytest.importorskip("h5py")
    from pyglacier.rehadronize import colorless
    a = colorless.parse_args(["x_hadrons_jet_frag.h5", "--out", "y.h5"])
    assert a.hadronize_xml == str(PROD / "config" / "hadronize.xml")
    a = colorless.parse_args(["x_hadrons_jet_frag.h5", "--out", "y.h5"], "/elsewhere")
    assert a.hadronize_xml == "/elsewhere/hadronize.xml"


def test_hadronizer_of(tmp_path):
    pytest.importorskip("h5py")
    from pyglacier.rehadronize._common import hadronizer_of
    assert hadronizer_of(_jet_frag(tmp_path / "a.h5", hin=True)) == "icolored"
    assert hadronizer_of(_jet_frag(tmp_path / "b.h5", jet_hadronization_xml=
                                   "<JetHadronization><name>iColored</name></JetHadronization>")) == "icolored"
    assert hadronizer_of(_jet_frag(tmp_path / "c.h5", hadronize_xml="<jetscape/>")) == "colorless"
    assert hadronizer_of(_jet_frag(tmp_path / "d.h5", hadronization="colorless")) == "colorless"
    assert hadronizer_of(_jet_frag(tmp_path / "e.h5", hadronize_xml="<jetscape/>", partons=False)) is None
    assert hadronizer_of(str(tmp_path / "missing.h5")) is None


def test_replay_of_a_colorless_file_refuses_icolored_options(tmp_path, capsys):
    pytest.importorskip("h5py")
    from pyglacier.rehadronize import replay
    f = _jet_frag(tmp_path / "v_hadrons_jet_frag.h5", hadronize_xml="<jetscape/>")
    with pytest.raises(SystemExit, match="made by Colorless"):
        replay.main([f, "--out", str(tmp_path / "o.h5"), "--line", "StringZ:aLund = 0.7"])
    with pytest.raises(SystemExit, match="two\\s+calls"):
        replay.main([f, "--check", "--out", str(tmp_path / "o.h5")])


def test_negative_refuses_a_colorless_file(tmp_path):
    pytest.importorskip("h5py")
    from pyglacier import HAS_CORE
    if not HAS_CORE:
        pytest.skip("negative checks the compiled core first")
    from pyglacier.rehadronize import negative
    f = _jet_frag(tmp_path / "v_hadrons_jet_frag.h5", hadronize_xml="<jetscape/>")
    with pytest.raises(SystemExit, match="made by Colorless"):
        negative.main([f])


def test_command_dispatch():
    run = lambda *a: subprocess.run([sys.executable, "-m", "pyglacier.rehadronize", *a],
                                    capture_output=True, text=True, cwd=ROOT / "python")
    r = run("--help")
    assert r.returncode == 0 and "colorless" in r.stdout and "replay" in r.stdout
    r = run("bogus")
    assert r.returncode == 2 and "unknown mode" in r.stderr
    r = run("replay", "--help")
    assert r.returncode == 0 and "--new-seeds" in r.stdout


def test_entry_point_is_declared():
    import tomllib
    proj = tomllib.loads((ROOT / "python" / "pyproject.toml").read_text())
    assert proj["project"]["scripts"]["glacier-rehadronize"] == "pyglacier.rehadronize:main"
