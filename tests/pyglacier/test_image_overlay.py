"""
tests/pyglacier/test_image_overlay.py

Python-only updates in an existing production image (GLACIER 1.3 on): a newer glacier tree's
python/ first on PYTHONPATH (packaging/container/glacier-overlay) takes the image's compiled core
(GLACIER_CORE_DIR) only for the image's own X.Y; campaign.env records the overlay with the
image's build.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from pyglacier import paths

ROOT = Path(__file__).resolve().parents[2]
OVERLAY = ROOT / "packaging" / "container" / "glacier-overlay"
CORE = "pyjetscape_core.cpython-313-darwin.so"


def _tree(root: Path, version="1.3.1") -> Path:
    """A glacier tree without git: python/pyglacier (version.py) and versions.env."""
    pkg = root / "python" / "pyglacier"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    shutil.copy2(ROOT / "python" / "pyglacier" / "version.py", pkg / "version.py")
    mac = root / "packaging" / "macos"
    mac.mkdir(parents=True)
    (mac / "versions.env").write_text(f"XSCAPE_VERSION=1.3.0\nPYGLACIER_VERSION={version}\n")
    return pkg


def _image(root: Path, version="1.3.0") -> Path:
    core = root / "image_pyglacier"
    core.mkdir()
    (core / CORE).write_bytes(b"")
    (core / "_build_version.txt").write_text(version + "\n")
    return core


@pytest.mark.parametrize("v, xy", [("1.3.0", (1, 3)), ("v1.3.1", (1, 3)),
                                   ("1.3.1 (tree)", (1, 3)), ("1.2.0+ (git v1.2.0-3-gabc)", (1, 2)),
                                   ("git 12f330d", None), ("unknown", None), ("", None)])
def test_release_xy(v, xy):
    assert paths.release_xy(v) == xy


def test_the_image_core_for_the_same_minor_release(tmp_path):
    pkg, core = _tree(tmp_path / "tree", "1.3.1"), _image(tmp_path, "1.3.0")
    got = paths.image_core(pkg, str(core))
    assert got[0] == core / CORE and "1.3.0" in got[1] and "1.3.1 (tree)" in got[1]


def test_another_minor_release_is_refused(tmp_path):
    pkg, core = _tree(tmp_path / "tree", "1.4.0"), _image(tmp_path, "1.3.0")
    got = paths.image_core(pkg, str(core))
    assert got[0] is None and "own X.Y (1.4)" in got[1]


def test_no_overlay_cases(tmp_path, monkeypatch):
    pkg, core = _tree(tmp_path / "tree"), _image(tmp_path)
    monkeypatch.delenv("GLACIER_CORE_DIR", raising=False)
    assert paths.image_core(pkg) is None                           # not set: the environment's
    monkeypatch.setenv("GLACIER_CORE_DIR", str(core))
    assert paths.image_core(pkg)[0] == core / CORE                 # set: taken from there
    assert paths.image_core(pkg, "") is None                       # no GLACIER_CORE_DIR
    assert paths.image_core(core, str(core)) is None               # the image's own pyglacier
    (pkg / CORE).write_bytes(b"")
    assert paths.image_core(pkg, str(core)) is None                # the tree has its own core


def test_an_untagged_image_is_taken_without_a_check(tmp_path):
    pkg, core = _tree(tmp_path / "tree"), _image(tmp_path, "git abc1234")
    got = paths.image_core(pkg, str(core))
    assert got[0] == core / CORE and "no version check" in got[1]


def _overlay(tree, core, *cmd, contrib=None):
    env = {**os.environ, "GLACIER_CORE_DIR": str(core), "PYTHONPATH": "/image/python"}
    args = ["bash", str(OVERLAY)] + (["--contrib", str(contrib)] if contrib else []) + [str(tree), *cmd]
    return subprocess.run(args, capture_output=True, text=True, env=env)


def test_glacier_overlay_puts_the_tree_first(tmp_path):
    _tree(tmp_path / "tree", "1.3.1")
    core = _image(tmp_path, "1.3.0")
    contrib = tmp_path / "contrib"
    for d in ("FastHydro", "PyFnoHydro3d"):
        (contrib / "contribs" / d / "python").mkdir(parents=True)
    r = _overlay(tmp_path / "tree", core, "sh", "-c",
                 'echo "$PYTHONPATH"; echo "$GLACIER_OVERLAY_VERSION"', contrib=contrib)
    assert r.returncode == 0, r.stderr
    pp, ver = r.stdout.splitlines()
    parts = pp.split(":")
    assert parts[0] == str((tmp_path / "tree" / "python").resolve())
    assert str((contrib / "contribs" / "PyFnoHydro3d" / "python").resolve()) in parts
    assert parts[-1] == "/image/python"
    assert ver.startswith("glacier 1.3.1 (tree); glacier-contrib ")


def test_glacier_overlay_refuses_another_minor_release(tmp_path):
    _tree(tmp_path / "tree", "1.4.0")
    r = _overlay(tmp_path / "tree", _image(tmp_path, "1.3.0"), "true")
    assert r.returncode == 3 and "own X.Y (1.4)" in r.stderr


def test_glacier_overlay_needs_an_image_of_1_3(tmp_path):
    _tree(tmp_path / "tree")
    env = {k: v for k, v in os.environ.items() if k != "GLACIER_CORE_DIR"}
    r = subprocess.run(["bash", str(OVERLAY), str(tmp_path / "tree"), "true"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2 and "GLACIER_CORE_DIR" in r.stderr


def test_campaign_env_records_the_overlay(monkeypatch):
    from pyglacier import jobs
    real = os.path.isfile
    monkeypatch.setattr(jobs.os.path, "isfile",
                        lambda p: p == "/opt/X-SCAPE/BUILD_INFO.txt" or real(p))
    monkeypatch.setattr(jobs, "_sha16", lambda p: "0123456789abcdef")
    monkeypatch.delenv("GLACIER_OVERLAY_VERSION", raising=False)
    assert jobs._build_id()[0] == "0123456789abcdef"
    monkeypatch.setenv("GLACIER_OVERLAY_VERSION", "glacier 1.3.1 (tree)")
    monkeypatch.setenv("GLACIER_OVERLAY", "/overlay")
    assert jobs._build_id()[0] == "0123456789abcdef + overlay glacier 1.3.1 (tree)"
