"""
tests/test_prod_package.py

What the production drivers share is the package pyglacier.prod (GLACIER step 4(c)): no driver loads
another by its file path, the drivers' old names are the package's, and the job-XML editing
(pyglacier.prod.xmledit) and the hard-process checks behave as they did in the drivers.  The
drivers' job XMLs were compared before and after the move with their --dry-run (every driver,
17 option sets: identical); the gate's level 2 runs them.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
EX = ROOT / "production"
DRIVER_DIRS = ("common", "prod_hydro", "prod_jet", "prod_isr")


def _load(rel, name):
    spec = importlib.util.spec_from_file_location(name, EX / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_no_production_script_loads_another_by_its_path():
    offenders = [str(p.relative_to(EX)) for d in DRIVER_DIRS for p in sorted((EX / d).rglob("*.py"))
                 if re.search(r"spec_from_file_location|SourceFileLoader|runpy\.run_path",
                              p.read_text())]
    assert not offenders, offenders
    pkg = ROOT / "python" / "pyglacier"
    assert not [p.name for p in pkg.rglob("*.py") if "spec_from_file_location" in p.read_text()
                and p.name not in ("copy_examples.py",)]


def test_importing_the_package_needs_no_tree():
    from pyglacier import prod
    from pyglacier.prod import bulk, hadronization, hard, options, xmledit  # noqa: F401
    assert set(prod._PATHS) == {"XSCAPE", "BUILD", "MAIN_XML"}
    assert hard.JET_USER_XML_NAME == "AuAu_MCGlauber_MUSIC_0_10_jet.xml"
    assert hadronization.HADRONIZE_XML_NAME == "hadronize.xml"
    assert (EX / "config" / hard.JET_USER_XML_NAME).exists()


def test_the_drivers_names_are_the_package_code():
    pytest.importorskip("yaml")
    try:
        rp = _load("prod_hydro/run_prod.py", "_t_rp")
        rj = _load("prod_jet/run_prod_jet.py", "_t_rj")
        rv = _load("prod_jet/run_prod_vacuum.py", "_t_rv")
        rs = _load("prod_jet/run_prod_jet_single.py", "_t_rs")
        rh = _load("prod_isr/rehadronize_jets.py", "_t_rh")
    except FileNotFoundError as exc:          # pyglacier.paths: no X-SCAPE tree around
        pytest.skip(str(exc))
    from pyglacier.prod import bulk, hadronization, hard, options, xmledit
    for name in ("add_h5_args", "check_env", "apply_hydro_fixes", "eloss_start_rule"):
        assert getattr(rp, name) is getattr(options, name), name
    for name in ("music_box", "load_grid_yaml", "collision_system", "_TOL"):
        assert getattr(rp, name) is getattr(bulk, name), name
    assert rj._set is xmledit.set_value and rj._text is xmledit.text
    assert rj._set_text is xmledit.set_text and rj._xml_path is xmledit.xml_path
    assert rj.apply_xml_set is xmledit.apply_xml_set and rj.check_xml_set is xmledit.check_xml_set
    for name in ("parse_pthat_bins", "open_pthat_bins", "configure_pythia_gun", "TRIGGER_CUTS",
                 "pthat_windows_final", "check_trigger", "open_pgun"):
        assert getattr(rj, name) is getattr(hard, name), name
    assert rj._phi_arg is hard.phi_arg and rj._recoil_id is hard.recoil_id
    assert rv.check_args is hard.check_hard_job_args
    assert rv.hadronize_blocks is hadronization.hadronize_blocks
    assert rs.medium_desc is bulk.medium_desc and rs.BULK_2D_Y_MARGIN == bulk.BULK_2D_Y_MARGIN
    assert rs.apply_xml_set is xmledit.apply_xml_set
    assert rh.user_xml is hadronization.user_xml
    for mod in (rj, rv, rs):                   # the drivers' defaults: the examples' config/
        assert mod.CONFIG == str(EX / "config") or Path(mod.CONFIG) == EX / "config"


def _doc():
    return ET.fromstring("<jetscape><Eloss><Matter><Q0>1</Q0></Matter><tStart>0.5</tStart></Eloss>"
                         "<Hydro><MUSIC><a>1</a></MUSIC><MUSIC><a>2</a></MUSIC></Hydro></jetscape>")


def test_xmledit_values_and_paths():
    from pyglacier.prod import xmledit as X
    root = _doc()
    assert X.text(root, "Eloss/tStart") == "0.5"
    eloss = root.find("Eloss")
    X.set_value(eloss, "deltaT", 0.1)                      # a missing child is created, padded
    assert eloss.find("deltaT").text == " 0.1 " and X.text(root, "Eloss/deltaT") == "0.1"
    X.set_value(eloss, "tStart", 0.6)                      # an existing one is replaced
    assert X.text(root, "Eloss/tStart") == "0.6" and len(eloss.findall("tStart")) == 1
    node, why = X.xml_path(root, "Hydro/MUSIC[2]/a", create=False)
    assert why is None and node.text == "2"
    node, why = X.xml_path(root, "Hydro/MUSIC/a", create=False)
    assert node is None and "occurs 2 times" in why


def test_apply_xml_set_checks_and_reports():
    from pyglacier.prod import xmledit as X
    root = _doc()
    problems, applied = X.apply_xml_set(root, ["Eloss/tStart=0.6", "Hydro/MUSIC[1]/a=5",
                                               "Eloss/Matter=3", "Hydro/MUSIC/a=7", "nonsense"])
    assert applied == ["Eloss/tStart=0.6", "Hydro/MUSIC[1]/a=5"]
    assert X.text(root, "Eloss/tStart") == "0.6"
    assert len(problems) == 3                              # children, ambiguous, no '='
    assert any("child elements" in p for p in problems) and any("occurs 2 times" in p for p in problems)
    # the driver's own setting afterwards: check_xml_set reports the lost --xml-set value
    X.set_value(root, "Eloss/tStart", "0.4")
    assert X.check_xml_set(root, applied) and "the driver sets this element" in X.check_xml_set(root, applied)[0]


def test_pthat_windows_parse_and_text():
    from pyglacier.prod import hard
    bins = hard.parse_pthat_bins("10-20,20-30")
    assert [tuple(map(float, b)) for b in bins] == [(10.0, 20.0), (20.0, 30.0)]
    assert hard.pthat_bins_text(bins) == "10 20 20 30"     # PythiaGun's <pTHatBin> list


def test_one_xml_set_for_every_driver():
    """apply_xml_set is every driver's --xml-set (the one-stage, 2+1D wake and O+O drivers'
    unchecked variants are gone): a path names one element, not one with children; the O+O
    driver's exact text and existing parent as options; check_xml_set refuses what the
    driver overwrites or removes."""
    from pyglacier.prod import xmledit as X
    root = _doc()
    problems, applied = X.apply_xml_set(root, ["Hydro/MUSIC/a=9"])          # ambiguous
    assert applied == [] and "give its index" in problems[0]
    oo = ET.fromstring("<jetscape><IS><MCGlauber><projectile>O</projectile></MCGlauber></IS></jetscape>")
    problems, applied = X.apply_xml_set(oo, ["IS/MCGlauber/projectile=p", "IS/MCGlauber/target=p",
                                             "Foo/bar=1"], pad=False, create="leaf")
    assert oo.find("IS/MCGlauber/projectile").text == "p"                    # exact, no padding
    assert oo.find("IS/MCGlauber/target").text == "p"                        # a new leaf
    assert applied == ["IS/MCGlauber/projectile=p", "IS/MCGlauber/target=p"]
    assert problems == ["--xml-set Foo/bar: no <Foo> in the user XML"]
    root = _doc()
    _, applied = X.apply_xml_set(root, ["Eloss/tStart=0.6", "Eloss/Matter/Q0=2"])
    root.find("Eloss").remove(root.find("Eloss/Matter"))                      # the driver drops it
    bad = X.check_xml_set(root, applied)
    assert len(bad) == 1 and "removes this element" in bad[0]
    assert not hasattr(X, "set_xml_paths")


def test_surface_gpu_sets_and_records_the_gpu_surface(tmp_path):
    """--surface-gpu writes <freeze_out_surface_gpu>1 into the job's MUSIC block (opt-in; the
    CPU is the default), refuses an X-SCAPE without the setting, and the setting a job runs
    with is the job XML's, else the main XML's, else 0."""
    import argparse
    import xml.etree.ElementTree as ET
    from pyglacier.prod import options

    def main_xml(value):
        tag = "" if value is None else f"<freeze_out_surface_gpu>{value}</freeze_out_surface_gpu>"
        f = tmp_path / f"main_{value}.xml"
        f.write_text(f"<jetscape><Hydro><MUSIC>{tag}</MUSIC></Hydro></jetscape>")
        return str(f)

    p = argparse.ArgumentParser()
    options.add_surface_gpu_arg(p)
    for argv, main_value, want in (([], 0, 0), (["--surface-gpu"], 0, 1), ([], None, 0),
                                   ([], 1, 1)):
        a = p.parse_args(argv)
        music = ET.fromstring("<MUSIC/>")
        assert options.apply_surface_gpu(a, music, main_xml(main_value)) == []
        assert a.freeze_out_surface_gpu == want
        node = music.find("freeze_out_surface_gpu")
        assert (node is not None and node.text.strip() == "1") == ("--surface-gpu" in argv)
    # an X-SCAPE without the GPU surface: --surface-gpu is a problem
    a = p.parse_args(["--surface-gpu"])
    bad = options.apply_surface_gpu(a, ET.fromstring("<MUSIC/>"), main_xml(None))
    assert len(bad) == 1 and "X-SCAPE#9" in bad[0]
    # a user XML's own setting wins over the main XML's
    a = p.parse_args([])
    music = ET.fromstring("<MUSIC><freeze_out_surface_gpu> 1 </freeze_out_surface_gpu></MUSIC>")
    options.apply_surface_gpu(a, music, main_xml(0))
    assert a.freeze_out_surface_gpu == 1
    # and the drivers' "hydro" record has it
    h = argparse.Namespace(no_hydro_fixes=False)
    options.apply_hydro_fixes(h, ET.fromstring("<MUSIC/>"), main_xml(0))
    assert h.hydro["freeze_out_surface_gpu"] == 0


def test_face_flux_option(tmp_path):
    """--face-flux writes <kt_face_flux>1 into the job's MUSIC block (opt-in), refuses an
    X-SCAPE without the tag and a job without the symmetric fallback; the "hydro" record has
    the value the job runs with (the job XML's, else the main XML's, else 0)."""
    import argparse
    import xml.etree.ElementTree as ET
    from pyglacier.prod import options

    fixes = ("<symmetric_flux_fallback>1</symmetric_flux_fallback>"
             "<quest_revert_as_cpu>1</quest_revert_as_cpu>")

    def main_xml(name, tags):
        f = tmp_path / f"main_{name}.xml"
        f.write_text(f"<jetscape><Hydro><MUSIC>{tags}</MUSIC></Hydro></jetscape>")
        return str(f)
    new, old = main_xml("new", fixes + "<kt_face_flux>0</kt_face_flux>"), main_xml("old", fixes)
    p = argparse.ArgumentParser()
    options.add_face_flux_arg(p)
    options.add_hydro_fixes_arg(p)

    def run(argv, main, music="<MUSIC/>"):
        a, m = p.parse_args(argv), ET.fromstring(music)
        return a, m, options.apply_hydro_fixes(a, m, main) + options.apply_face_flux(a, m, main)

    a, m, bad = run([], new)
    assert bad == [] and a.hydro["kt_face_flux"] == 0 and m.find("kt_face_flux") is None
    a, m, bad = run(["--face-flux"], new)
    assert bad == [] and a.hydro["kt_face_flux"] == 1
    assert m.find("kt_face_flux").text.strip() == "1"
    # an X-SCAPE without the tag: the option is a problem, the record is 0
    a, m, bad = run(["--face-flux"], old)
    assert len(bad) == 1 and "X-SCAPE#18" in bad[0]
    a, m, bad = run([], old)
    assert bad == [] and a.hydro["kt_face_flux"] == 0
    # the faces' fluxes are the symmetric rule's
    a, m, bad = run(["--face-flux", "--no-hydro-fixes"], new)
    assert len(bad) == 1 and "symmetric_flux_fallback" in bad[0]
    # a user XML's own setting is recorded and checked in the same way
    on = "<MUSIC><kt_face_flux> 1 </kt_face_flux></MUSIC>"
    a, m, bad = run([], new, on)
    assert bad == [] and a.hydro["kt_face_flux"] == 1
    a, m, bad = run(["--no-hydro-fixes"], new, on)
    assert len(bad) == 1 and "symmetric_flux_fallback" in bad[0]
    # a driver without the "hydro" record (run_prod_jet_single.py): the tag alone
    a, m = argparse.Namespace(face_flux=True), ET.fromstring("<MUSIC/>")
    assert options.apply_face_flux(a, m, new) == [] and not hasattr(a, "hydro")
    assert m.find("kt_face_flux").text.strip() == "1"
    assert len(options.apply_face_flux(a, ET.fromstring("<MUSIC/>"), old)) == 1


def test_active_region_jet_option(tmp_path):
    """--active-region-jet EPS[,HALO] writes the jet leg's own region into MUSIC_2's block
    and the "hydro" record; it needs an X-SCAPE with the region per instance, a job that
    does not keep the jet leg's evolution, the MUSIC_2 restart, and a background region
    that contains it.  A region the user XML gives MUSIC_2 is checked in the same way."""
    import argparse
    import xml.etree.ElementTree as ET
    import pytest
    from pyglacier.prod import options

    def main_xml(name, comment):
        f = tmp_path / f"main_{name}.xml"
        f.write_text(f"<jetscape><Hydro><MUSIC><!-- {comment} -->"
                     "<active_region_eps>0</active_region_eps>"
                     "<active_region_halo>3</active_region_halo></MUSIC></Hydro></jetscape>")
        return str(f)
    new, old = main_xml("new", "marker: active_region_per_instance"), main_xml("old", "none")
    p = argparse.ArgumentParser()
    options.add_active_region_jet_arg(p)

    def run(argv, main=new, bg="<MUSIC/>", jet="<MUSIC/>", stores=False, restart=True):
        a = p.parse_args(argv)
        a.hydro = {}
        mb, mj = ET.fromstring(bg), ET.fromstring(jet)
        bad = options.apply_active_region_jet(a, mb, mj, main, stores_jet_leg=stores,
                                              restart=restart)
        return a, mj, bad

    a, mj, bad = run([])
    assert bad == [] and "active_region_jet" not in a.hydro and len(mj) == 0
    a, mj, bad = run(["--active-region-jet", "0.1"])
    assert bad == [] and a.hydro["active_region_jet"] == [0.1, 4]
    assert (mj.findtext("active_region_eps").strip(),
            mj.findtext("active_region_halo").strip()) == ("0.1", "4")
    a, mj, bad = run(["--active-region-jet", "0.15,6"])
    assert bad == [] and a.hydro["active_region_jet"] == [0.15, 6]
    assert options.parse_active_region_jet(" 0.2 , 6 ") == (0.2, 6)
    for text in ("x", "0", "-1", "0.1,0", "0.1,2,3", "0.1,", "0.1,2.5"):
        with pytest.raises(ValueError):
            options.parse_active_region_jet(text)
        a, mj, bad = run(["--active-region-jet", text])
        assert len(bad) == 1 and bad[0].startswith("--active-region-jet:") and len(mj) == 0
    # each requirement is a problem of its own, and nothing is written then
    a, mj, bad = run(["--active-region-jet", "0.1"], main=old)
    assert len(bad) == 1 and "X-SCAPE#17" in bad[0] and len(mj) == 0
    a, mj, bad = run(["--active-region-jet", "0.1"], stores=True)
    assert len(bad) == 1 and "--hadrons-only" in bad[0]
    a, mj, bad = run(["--active-region-jet", "0.1"], restart=False)
    assert len(bad) == 1 and "--no-music2-restart" in bad[0]
    # with a region for the background too, it has to contain the jet leg's
    region = "<MUSIC><active_region_eps>1e-5</active_region_eps></MUSIC>"
    a, mj, bad = run(["--active-region-jet", "0.1,4"], bg=region)
    assert len(bad) == 1 and "has to contain" in bad[0]
    a, mj, bad = run(["--active-region-jet", "0.1,3"], bg=region)
    assert bad == [] and a.hydro["active_region_jet"] == [0.1, 3]
    # MUSIC_2's own tags from the user XML: recorded, and checked in the same way
    own = ("<MUSIC><active_region_eps> 0.2 </active_region_eps>"
           "<active_region_halo> 6 </active_region_halo></MUSIC>")
    a, mj, bad = run([], jet=own)
    assert bad == [] and a.hydro["active_region_jet"] == [0.2, 6]
    a, mj, bad = run([], jet=own, stores=True)
    assert len(bad) == 1 and "--hadrons-only" in bad[0]
    a, mj, bad = run([], jet="<MUSIC><active_region_eps>0</active_region_eps></MUSIC>",
                     stores=True)
    assert bad == [] and "active_region_jet" not in a.hydro
