"""
tests/pyglacier/test_stage_tree.py

From 1.1.0 the pyglacier wheel carries the production drivers, examples and tools
(pyglacier/_tree, packaging/stage_pyglacier_tree.py), so a Python-only release needs no new
glacier-macos wheel; packaging/macos/check_python_only.sh decides when one is needed.

    pytest tests/pyglacier/test_stage_tree.py -q
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from pyglacier import copy_examples, paths

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "packaging" / "stage_pyglacier_tree.py"
CHECK = ROOT / "packaging" / "macos" / "check_python_only.sh"


def _stage_module():
    spec = importlib.util.spec_from_file_location("stage_pyglacier_tree", STAGE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _is_checkout() -> bool:
    return (ROOT / "glacier.lock.toml").is_file() and (ROOT / ".git").exists()


def test_glacier_only_lists_agree():
    assert _stage_module().GLACIER_ONLY == copy_examples.GLACIER_ONLY


@pytest.fixture
def staged(tmp_path):
    if not _is_checkout():
        pytest.skip("not a glacier checkout")
    pkg = tmp_path / "pyglacier"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    return _stage_module().stage(ROOT, pkg)


def test_stage_has_the_drivers_examples_and_tools(staged):
    assert (staged / "production" / "prod_jet" / "run_prod_jet.py").is_file()
    assert (staged / "production" / "config").is_dir()
    assert (staged / "examples" / "pythonic").is_dir()
    assert (staged / "utils" / "jobmon.py").is_file()
    assert (staged / "utils" / "container" / "image_check.py").is_file()
    assert "glacier " in (staged / "BUILD_INFO.txt").read_text()
    # glacier's own tools stay out
    assert not any((staged / "utils" / name).exists() for name in copy_examples.GLACIER_ONLY)


def test_stage_leaves_out_folder_links_and_resolves_file_links(staged):
    prod = staged / "production"
    for old in copy_examples.OLD_FOLDERS:          # glacier-examples makes them in the copy
        assert not os.path.lexists(prod / old)
    linked = prod / "prod_isr" / "rehadronize_jets.py"
    assert linked.is_file() and not linked.is_symlink()
    assert linked.read_text() == (ROOT / "production" / "common" / "rehadronize_jets.py").read_text()
    # no link anywhere: a wheel holds none
    assert not [p for p in staged.rglob("*") if p.is_symlink()]


def test_stage_keeps_executable_bits(staged):
    assert os.access(staged / "production" / "prod_jet" / "run_prod_jet.py", os.X_OK)


def test_stage_refuses_the_checkouts_package():
    if not _is_checkout():
        pytest.skip("not a glacier checkout")
    with pytest.raises(SystemExit, match="copy of python/"):
        _stage_module().stage(ROOT, ROOT / "python" / "pyglacier")


def test_paths_use_the_package_tree(staged, monkeypatch, tmp_path):
    """A pyglacier wheel (not in a checkout) finds the drivers, examples and tools in its own
    _tree -- before an installed tree's copy (the Mac wheels up to 1.0.0)."""
    for k in ("XSCAPE", "JETSCAPE_BUILD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(paths, "pyjetscape_dir", lambda: tmp_path / "site")
    monkeypatch.setattr(paths, "package_tree", lambda: staged)
    old = tmp_path / "share" / "xscape"
    for d in ("production", "examples", "utils"):
        (old / d).mkdir(parents=True)
    monkeypatch.setattr(paths, "installed_tree", lambda: old)
    assert paths.production_dir() == staged / "production"
    assert paths.examples_dir() == staged / "examples"
    assert paths.utils_dir() == staged / "utils"
    # without the package tree (a pyglacier before 1.1.0): the installed tree, as before
    monkeypatch.setattr(paths, "package_tree", lambda: None)
    assert paths.production_dir() == old / "production"
    assert paths.utils_dir() == old / "utils"


def test_checkout_wins_over_a_package_tree(staged, monkeypatch):
    if not (ROOT / "production").is_dir():
        pytest.skip("not a glacier checkout")
    monkeypatch.setattr(paths, "package_tree", lambda: staged)
    assert paths.production_dir().resolve() == (ROOT / "production").resolve()
    assert paths.examples_dir().resolve() == (ROOT / "examples").resolve()


def test_glacier_examples_from_the_package_tree(staged, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "production_dir", lambda: staged / "production")
    monkeypatch.setattr(paths, "examples_dir", lambda: staged / "examples")
    dest = tmp_path / "work"
    assert copy_examples.main([str(dest)]) == 0
    for old, new in copy_examples.OLD_FOLDERS.items():
        assert os.readlink(dest / "production" / old) == new
    assert (dest / "production" / "prod_jet" / "run_prod_jet.py").is_file()


def test_the_checkouts_package_has_no_tree():
    assert not (ROOT / "python" / "pyglacier" / "_tree").exists()


# ------------------------------------------------------------------ check_python_only.sh
def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


def _versions(xs="1.1.0", pyg="1.1.0", py="3.13"):
    return (f"XSCAPE_VERSION={xs}   # the glacier-macos wheel\nPYGLACIER_VERSION={pyg}\n"
            f"PYTHON_VERSION={py}\nMACOSX_DEPLOYMENT_TARGET=26.0\n")


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None or shutil.which("bash") is None:
        pytest.skip("needs git and bash")
    r = tmp_path / "glacier"
    mac = r / "packaging" / "macos"
    mac.mkdir(parents=True)
    shutil.copy2(CHECK, mac / "check_python_only.sh")
    (mac / "versions.env").write_text(_versions())
    for f in ("glacier.lock.toml", "python/src/core.cc", "python/pyglacier/x.py",
              "production/prod_jet/run_prod_jet.py"):
        (r / f).parent.mkdir(parents=True, exist_ok=True)
        (r / f).write_text("a\n")
    _git(r, "init", "-q")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "1.1.0")
    _git(r, "tag", "v1.1.0")
    return r


def _check(repo):
    return subprocess.run(["bash", str(repo / "packaging" / "macos" / "check_python_only.sh")],
                          capture_output=True, text=True)


def _commit(repo, path, text="b\n"):
    (repo / path).write_text(text)
    _git(repo, "commit", "-q", "-am", path)


def test_python_only_changes_need_no_new_mac_wheel(repo):
    _commit(repo, "python/pyglacier/x.py")
    _commit(repo, "production/prod_jet/run_prod_jet.py")
    _commit(repo, "packaging/macos/versions.env", _versions(pyg="1.1.1"))   # the patch's version
    r = _check(repo)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("path,text", [
    ("python/src/core.cc", "b\n"),
    ("glacier.lock.toml", "b\n"),
    ("packaging/macos/versions.env", _versions(py="3.14")),
])
def test_compiled_changes_need_a_new_mac_wheel(repo, path, text):
    _commit(repo, path, text)
    r = _check(repo)
    assert r.returncode == 1, r.stdout + r.stderr
    assert path in r.stdout


_LOCK = """[components.xscape]
commit = "{x}"
path = "external/xscape"

[components.glacier-contrib]
commit = "{c}"
path = "external/glacier-contrib"
"""


def test_a_glacier_contrib_pin_alone_needs_no_new_mac_wheel(repo):
    """1.3: glacier-contrib is pip-installed, not in the wheel; X-SCAPE still counts."""
    _commit(repo, "glacier.lock.toml", _LOCK.format(x="aaa", c="ccc"))
    _git(repo, "tag", "-f", "v1.1.0")
    _commit(repo, "glacier.lock.toml", _LOCK.format(x="aaa", c="ddd"))
    r = _check(repo)
    assert r.returncode == 0, r.stdout + r.stderr
    _commit(repo, "glacier.lock.toml", _LOCK.format(x="bbb", c="ddd"))
    r = _check(repo)
    assert r.returncode == 1 and "component xscape" in r.stdout, r.stdout + r.stderr


def test_image_files_need_new_images_but_not_a_new_wheel(repo):
    """--image (GLACIER 1.3): the image's own files count too (glacier-overlay is not enough)."""
    (repo / "packaging" / "container").mkdir(parents=True)
    (repo / "packaging" / "container" / "Dockerfile.prod").write_text("a\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "image")
    _git(repo, "tag", "-f", "v1.1.0")
    _commit(repo, "packaging/container/Dockerfile.prod", "b\n")
    assert _check(repo).returncode == 0                       # the wheel: Python-only
    r = subprocess.run(["bash", str(repo / "packaging" / "macos" / "check_python_only.sh"),
                        "--image"], capture_output=True, text=True)
    assert r.returncode == 1 and "Dockerfile.prod" in r.stdout and "new images" in r.stdout
