"""run_prod_jet_single.py's bulk sampling layout (--bulk-oversample B): by default the job's iSS
task draws reuse x B samples in one pass; --bulk-sample0-compat keeps the earlier layout (reuse in
the task, B - 1 further passes); --bulk-only draws B per hydro event.  --dry-run: no build needed."""

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "production"
DRIVER = EXAMPLE / "prod_jet" / "run_prod_jet_single.py"
XML_3D = EXAMPLE / "config" / "AuAu_JS_tune_AA22_3d.xml"


def _task_samples(tmp_path, *extra):
    cmd = [sys.executable, str(DRIVER), "--user-xml", str(XML_3D), "--seed", "3",
           "--seed-registry", "none", "--outdir", str(tmp_path), "--dry-run", *extra]
    r = subprocess.run(cmd, cwd=DRIVER.parent, capture_output=True, text=True, timeout=300,
                       check=False)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    xmls = sorted(tmp_path.glob("*.xml"))
    assert len(xmls) == 1, list(tmp_path.iterdir())
    iss = ET.parse(xmls[0]).getroot().find("SoftParticlization/iSS")
    return int(iss.findtext("number_of_repeated_sampling")), r.stdout


@pytest.mark.parametrize("extra, want", [
    (("--events", "4", "--reuse", "2", "--bulk-oversample", "3"), 6),          # one pass: reuse x B
    (("--events", "4", "--reuse", "2", "--bulk-oversample", "3", "--bulk-sample0-compat"), 2),
    (("--events", "4", "--reuse", "2"), 2),                                    # B = 1: as before
    (("--events", "2", "--bulk-only", "--bulk-oversample", "3"), 3),           # bulk only: B
])
def test_samples_drawn_by_the_task(tmp_path, extra, want):
    n, out = _task_samples(tmp_path, *extra)
    assert n == want
    assert f"{want} sample(s) per hydro event" in out


@pytest.mark.parametrize("extra, want", [
    (("--bulk-only", "--bulk-oversample", "3", "--bulk-keep-primaries", "2"), 2),
    (("--bulk-only", "--bulk-oversample", "3"), 0),                            # off by default
])
def test_keep_primaries_reaches_iss(tmp_path, extra, want):
    _task_samples(tmp_path, "--events", "2", *extra)
    iss = ET.parse(next(tmp_path.glob("*.xml"))).getroot().find("SoftParticlization/iSS")
    assert int(iss.findtext("keep_primaries")) == want


@pytest.mark.parametrize("extra", [("--bulk-keep-primaries", "2"),              # needs --bulk-only
                                   ("--bulk-only", "--bulk-keep-primaries", "-1")])
def test_keep_primaries_refused(tmp_path, extra):
    cmd = [sys.executable, str(DRIVER), "--user-xml", str(XML_3D), "--seed", "3", "--events", "2",
           "--seed-registry", "none", "--outdir", str(tmp_path), "--dry-run", *extra]
    r = subprocess.run(cmd, cwd=DRIVER.parent, capture_output=True, text=True, timeout=300,
                       check=False)
    assert r.returncode != 0
    assert "--bulk-keep-primaries" in r.stdout + r.stderr


def test_layout_helpers():
    """bulk_in_task and bulk_sampling_mode, the two places the layout is decided."""
    import importlib.util
    from types import SimpleNamespace
    spec = importlib.util.spec_from_file_location("rpjs", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(DRIVER.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(DRIVER.parent))
    a = SimpleNamespace(bulk_only=False, reuse=20, bulk_oversample=10, bulk_sample0_compat=False)
    assert mod.bulk_in_task(a) == 200 and mod.bulk_sampling_mode(a) == "one_pass"
    a.bulk_sample0_compat = True
    assert mod.bulk_in_task(a) == 20 and mod.bulk_sampling_mode(a) == "sample0_compat"
    a.bulk_oversample = 1
    assert mod.bulk_sampling_mode(a) == "one_pass"          # B = 1: one layout
    b = SimpleNamespace(bulk_only=True, reuse=1, bulk_oversample=5, bulk_sample0_compat=True)
    assert mod.bulk_in_task(b) == 5 and mod.bulk_sampling_mode(b) == "one_pass"
