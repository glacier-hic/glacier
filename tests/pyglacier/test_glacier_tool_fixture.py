"""
tests/pyglacier/test_glacier_tool_fixture.py

glacier-analysis is a test fixture of glacier.lock.toml (the commit a release was tested
with): tools/glacier fetch skips it unless asked, its old name js-analysis still works until
2.0, and tools/gate.py compares results stored under the old name with new ones.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def glacier():
    return _load("glacier_tool", ROOT / "tools" / "glacier")


@pytest.fixture(scope="module")
def gate():
    sys.path.insert(0, str(ROOT / "tools"))
    return _load("gate_tool", ROOT / "tools" / "gate.py")


def test_manifest_marks_the_analyses_as_a_test_fixture():
    with open(ROOT / "glacier.lock.toml", "rb") as fh:
        comps = tomllib.load(fh)["components"]
    fixtures = [n for n, c in comps.items() if c.get("test_fixture")]
    assert fixtures == ["glacier-analysis"]
    assert "js-analysis" not in comps
    assert comps["glacier-analysis"]["old_paths"] == ["external/js-analysis"]


def test_fetch_skips_fixtures_unless_asked(glacier, monkeypatch):
    seen = []
    monkeypatch.setattr(glacier, "checkout", lambda name, comp, want: seen.append(name) or want)
    monkeypatch.setattr(glacier, "load_state", lambda: {"js-analysis": {"commit": "x"}})
    saved = {}
    monkeypatch.setattr(glacier, "save_state", lambda s: saved.update(s))
    args = SimpleNamespace(only=None, override=[], no_post=True, with_test_fixtures=False)
    glacier.cmd_fetch(args)
    assert "glacier-analysis" not in seen and "xscape" in seen
    seen.clear()
    glacier.cmd_fetch(SimpleNamespace(**{**vars(args), "with_test_fixtures": True}))
    assert "glacier-analysis" in seen
    seen.clear()
    glacier.cmd_fetch(SimpleNamespace(**{**vars(args), "only": ["js-analysis"]}))   # old name
    assert seen == ["glacier-analysis"]
    assert "glacier-analysis" in saved and "js-analysis" not in saved          # state renamed


def test_pin_takes_the_old_name(glacier, capsys):
    glacier.cmd_pin(SimpleNamespace(name="js-analysis"))
    new = capsys.readouterr()
    glacier.cmd_pin(SimpleNamespace(name="glacier-analysis"))
    assert new.out == capsys.readouterr().out and "is now 'glacier-analysis'" in new.err


def test_gate_compares_the_old_name_with_the_new(gate):
    assert gate._renamed({"js-analysis": "abc", "xscape": "x"}) == \
        {"glacier-analysis": "abc", "xscape": "x"}


def test_glacier_contrib_left_xscapes_tree():
    """1.3: glacier-contrib in external/glacier-contrib (pip-installed), its old checkout in
    X-SCAPE's external_packages/js-contrib moved there by fetch, the old name an alias."""
    with open(ROOT / "glacier.lock.toml", "rb") as fh:
        comps = tomllib.load(fh)["components"]
    assert "js-contrib" not in comps
    c = comps["glacier-contrib"]
    assert c["path"] == "external/glacier-contrib" and not c.get("test_fixture")
    assert c["old_paths"] == ["external/xscape/external_packages/js-contrib"]


def test_pin_takes_js_contrib(glacier, capsys):
    glacier.cmd_pin(SimpleNamespace(name="js-contrib"))
    old = capsys.readouterr()
    glacier.cmd_pin(SimpleNamespace(name="glacier-contrib"))
    assert old.out == capsys.readouterr().out and "is now 'glacier-contrib'" in old.err


def test_gate_compares_js_contrib_with_glacier_contrib(gate):
    assert gate._renamed({"js-contrib": "abc", "js-analysis": "d"}) == \
        {"glacier-contrib": "abc", "glacier-analysis": "d"}
    assert "js-contrib" not in gate.COMPONENT_DIRS          # no longer in X-SCAPE's tree


def test_cuda_fno_preset_is_gone():
    with open(ROOT / "tools" / "presets.toml", "rb") as fh:
        assert "cuda-fno" not in tomllib.load(fh)
