"""
tests/pyglacier/test_rehadronize_package.py

GLACIER 1.1.0: the rehadronization code is pyglacier.rehadronize (colorless, icolored, replay,
negative), production/common/ holds the scripts with the old options, prod_isr/ links to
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
    for where in ("common", "prod_isr"):              # the script and its old path (a link)
        s = _load(PROD / where / script, f"_t_{where}_{mod}")
        assert s.CONFIG == str(PROD / "config")
        assert s._impl is impl
        names = [k for k, v in vars(impl).items() if callable(v) and not k.startswith("_")
                 and getattr(v, "__module__", "") == impl.__name__ and k not in ("main", "parse_args")]
        assert all(getattr(s, k) is getattr(impl, k) for k in names)
        assert s.parse_args.__module__ != impl.__name__        # the script passes its CONFIG
    assert (PROD / "prod_isr" / script).is_symlink()
    assert (PROD / "prod_isr" / script).resolve() == (PROD / "common" / script).resolve()


def test_shared_production_tools_moved_to_common():
    for name in ("hadronize.py", "run_hadronize.py", "add_initiators.py"):
        assert (PROD / "common" / name).is_file() and not (PROD / "common" / name).is_symlink()
        old = PROD / "prod_jet" / name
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


def test_a_two_stage_file_points_at_its_particlize_file(tmp_path):
    """hadronize.py's jet_frag file keeps no partons/ (the particlize file has them): the
    modes that need them say where they are and that hadronize.py is the way back."""
    pytest.importorskip("h5py")
    import h5py
    from pyglacier.rehadronize._common import no_partons_message
    f = _jet_frag(tmp_path / "S_seed0001_hadrons_jet_frag.h5", hadronize_xml="<jetscape/>",
                  partons=False)
    msg = no_partons_message("rehadronize_colorless.py", f)
    assert "glacier-hadronize" in msg and "S_seed0001_particlize.h5 --check" in msg
    assert "its particlize file" in msg                    # not there: named, not a path
    with h5py.File(tmp_path / "S_seed0001_particlize.h5", "w"):
        pass
    assert str(tmp_path / "S_seed0001_particlize.h5") in no_partons_message("x", f)
    # an O+O job without the stored inputs: the option that stores them
    o = _jet_frag(tmp_path / "O_hadrons_jet_frag.h5", partons=False, jet_hadronization_xml=
                  "<JetHadronization><name>iColored</name></JetHadronization>")
    assert "--store-partons" in no_partons_message("x", o)
    assert "--store-hadronization-input" in no_partons_message("x", o, "hadronization_input/")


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


#: rehadronize_icolored.py's block up to 1.0.0 (ICOLORED_XML), with its defaults of the command
#: line (--colour-closure fake, --colour-duplicates fail) and eCM 200
OLD_ICOLORED = {"name": "iColored", "take_recoil": "1", "eCMforHadronization": "200",
                "reco_Mlevelmax": "1", "reco_Blevelmax": "1", "reco_goldstone": "0",
                "thermreco_distmax": "5.0", "shower_recofactor": "1.0", "thermal_recofactor": "1.0",
                "recobias_t": "0", "hydro_Tc": "0.16", "eta_max_boost_inv": "2.0",
                "had_postprop": "0.0", "part_prop": "0.0", "pythia_decays": "on", "tau0Max": "10.0",
                "weak_decays": "deprecated", "colour_duplicates": "fail",
                "LinesToRead": "Init:showProcesses = off", "reco_hadrons_in_pythia": "1",
                "additional_pythia_particles": "0", "colour_closure": "fake", "reseed_per_event": "1"}


def _effective(block):
    """The job's view: the block's element, else the main XML's (X-SCAPE's user-over-main)."""
    import xml.etree.ElementTree as ET
    main = ET.parse(ROOT / "external" / "xscape" / "config" / "jetscape_main.xml").getroot()
    mjh = main.find(".//JetHadronization")
    out = {}
    for k in OLD_ICOLORED:
        n = block.find(k) if block.find(k) is not None else mjh.find(k)
        out[k] = " ".join((n.text or "").split()) if n is not None else None
    return out


def test_icolored_settings_without_a_stored_block_are_the_old_ones(tmp_path):
    pytest.importorskip("h5py")
    if not (ROOT / "external" / "xscape" / "config" / "jetscape_main.xml").exists():
        pytest.skip("no X-SCAPE tree")
    from pyglacier.prod import xmledit
    from pyglacier.rehadronize import icolored
    jh, origin = icolored.icolored_block("")
    assert origin.endswith("OO_MCGlauber_MUSIC_isr.xml")
    for k, v in (("colour_closure", "fake"), ("colour_duplicates", "fail"),
                 ("eCMforHadronization", "200")):            # what main() sets from the options
        xmledit.set_text(jh, k, v)
    assert _effective(jh) == OLD_ICOLORED


def test_icolored_block_sources(tmp_path):
    pytest.importorskip("h5py")
    from pyglacier.rehadronize import icolored
    stored = ("<JetHadronization><name>iColored</name><hydro_Tc>0.15</hydro_Tc>"
              "<store_input>1</store_input></JetHadronization>")
    jh, origin = icolored.icolored_block(stored)
    assert "jet_hadronization_xml" in origin and jh.findtext("hydro_Tc") == "0.15"
    assert jh.findtext("store_input") == "0" and jh.findtext("reseed_per_event") == "1"
    # a Colorless file's block is not iColored's: the O+O user XML
    jh, origin = icolored.icolored_block("<JetHadronization><name>colorless</name></JetHadronization>")
    assert origin.endswith(icolored.ICOLORED_USER_XML)
    x = tmp_path / "mine.xml"
    x.write_text("<jetscape><JetHadronization><name>iColored</name><tau0Max>1</tau0Max>"
                 "</JetHadronization></jetscape>")
    jh, origin = icolored.icolored_block(stored, override=str(x))
    assert origin == str(x) and jh.findtext("tau0Max") == "1"
    x.write_text("<jetscape><JetHadronization><name>colorless</name></JetHadronization></jetscape>")
    with pytest.raises(SystemExit, match="iColored"):
        icolored.icolored_block("", override=str(x))


def _run_env():
    """The environment to run a driver in, or None (no compiled core, build or Pythia data)."""
    import os
    import shutil
    try:
        import pyglacier
        from pyglacier import paths
        build = paths.build_dir()
    except Exception:                                    # noqa: BLE001
        return None
    if not getattr(pyglacier, "HAS_CORE", False) or not (build / "runJetscape").exists():
        return None
    env = dict(os.environ, PYTHONPATH=str(ROOT / "python"), OPENBLAS_NUM_THREADS="1")
    if not env.get("PYTHIA8DATA"):
        cfg = shutil.which("pythia8-config")
        if cfg is None:
            return None
        env["PYTHIA8DATA"] = subprocess.run([cfg, "--xmldoc"], capture_output=True,
                                            text=True).stdout.strip()
    return env


def test_replay_check_reproduces_a_colorless_job(tmp_path):
    """Option B of 1.1.0: a Colorless job's jet_frag file (run_prod_vacuum.py, 2 fragmentations,
    an eta cut) is replayed from partons/ with the job's settings and seeds: identical; a changed
    stored momentum is caught."""
    env = _run_env()
    if env is None:
        pytest.skip("needs pyglacier's compiled core, an X-SCAPE build and Pythia's data")
    import shutil
    r = subprocess.run([sys.executable, str(PROD / "prod_jet" / "run_prod_vacuum.py"),
                        "--events", "4", "--seed", "21", "--user-xml",
                        str(PROD / "config" / "PbPb_0_30_ZJet.xml"), "--pthat-bins", "35-45",
                        "--lepton-ptmin", "20", "--lepton-etamax", "2.5", "--n-frag", "2",
                        "--eta-max", "2.6", "--no-x", "--outdir", str(tmp_path),
                        "--workdir", str(tmp_path / "work"), "--seed-registry", "none"],
                       capture_output=True, text=True, env=env, cwd=tmp_path)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    f = tmp_path / "vacuum_jet_seed0021_hadrons_jet_frag.h5"
    replay = [sys.executable, "-m", "pyglacier.rehadronize", "replay"]
    r = subprocess.run(replay + [str(f), "--check"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "4 of 4 events identical" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]
    import h5py
    import hdf5plugin  # noqa: F401
    bad = tmp_path / "changed_hadrons_jet_frag.h5"
    shutil.copy(f, bad)
    with h5py.File(bad, "r+") as h:
        p = h["hadrons/p"][3]
        p[1] += 0.5
        h["hadrons/p"][3] = p
    r = subprocess.run(replay + [str(bad), "--check"], capture_output=True, text=True, env=env)
    assert r.returncode == 1 and "MISMATCH" in r.stdout, r.stdout[-2000:]


def test_icolored_warns_about_partons_without_colour_tags():
    """LBT's partons in the in-medium jet drivers carry no colour tags: iColored makes no
    strings from them (0 hadrons), so the mode warns before it starts."""
    from pyglacier.rehadronize.icolored import untagged_fraction
    p = np.zeros((4, 14))
    p[:, 1] = [21, 1, -2, 211]           # gluon, d, ubar, a pion (not counted)
    p[0, 12:14] = [101, 102]
    p[1, 12] = 102
    p[2, 13] = 101
    assert untagged_fraction(p) == 0.0
    p[0, 12:14] = 0                      # the gluon untagged
    assert untagged_fraction(p) == pytest.approx(1 / 3)
    p[0, 2] = -1                         # a hole: not counted
    assert untagged_fraction(p) == 0.0
