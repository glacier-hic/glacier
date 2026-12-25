#!/usr/bin/env python3
"""gate.py: run the regression levels on one X-SCAPE tree, and compare two runs.

    tools/gate.py run --xscape DIR --label NAME --platform cuda|metal|cpu
                      [--levels 0,1,2] [--cases a,b] [--with-gate-cases]
    tools/gate.py compare RESULTS_REF RESULTS_NEW [--perf-tol 0.10]

`run` writes results/<label>/<host>/:
  meta.json          host, platform, the tree's component commits, the data files' sha256
  level1/*.xml       pytest results per suite; level1/summary.json the outcome of every test
  level2/<case>/     out/ (the outputs), step<N>.log, case.json (commands, exit codes, wall
                     time, peak memory, every output file with its sha256)

Level 0 checks the tree (commits against glacier.lock.toml, the build, the data); level 1 runs
the test suites and the tutorials; level 2 the short production cases of
tests/regression/cases.toml. `compare` asks for identity: the same test outcomes, the same
output files, each one identical (HDF5 by h5_compare.py --ignore-stamps, ROOT by content,
HepMC3 without its header lines, JSON field by field, anything else byte for byte); wall time
and peak memory may be at most --perf-tol above the reference.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import platform as pyplatform
import re
import shutil
import socket
import subprocess
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "tests" / "regression" / "cases.toml"
ANALYSIS_INPUTS = ROOT / "tests" / "regression" / "analysis_inputs.toml"
ANALYSIS_CASES = ROOT / "tests" / "regression" / "analysis_cases.toml"
MANIFEST = ROOT / "glacier.lock.toml"
BUILD_DIRS = {"cuda": "build_gpu", "metal": "build_gpu", "cpu": "build_cpu"}
# warning threshold for peak memory per platform (wall time: --perf-tol everywhere)
MEM_TOL = {"metal": 0.20}
# component folders under external_packages, as the manifest names them
COMPONENT_DIRS = {"music4gpu": "music4gpu", "iss": "iSS", "mcglauber": "3dMCGlauber",
                  "freestream": "freestream-milne"}
# campaign.env (1.2.0): the campaign's settings, with host and time in its INFO_ lines
SKIP_OUTPUT = re.compile(r"(\.log|^run_jobs\.[a-z]+|^campaign\.env|\.pid|\.png|\.pdf|\.svg)$")


def say(msg: str) -> None:
    print(f"gate: {msg}", flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def git_head(d: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], text=True,
                              capture_output=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


class Tree:
    def __init__(self, xscape: Path, platform: str, analysis: Path | None = None):
        self.xscape = xscape.resolve()
        # glacier-analysis (js-analysis up to 1.1.0): the analyses' own repository, a test
        # fixture pinned in glacier.lock.toml, tested against this tree
        self.analysis = analysis.resolve() if analysis else None
        self.ext = self.xscape / "external_packages"
        # PyJetscape: glacier's python/ for glacier's own tree (step 5 on), else (a reference
        # tree, js-contrib's layout) its js-contrib's contribs/PyJetscape
        own = self.xscape == (ROOT / "external" / "xscape").resolve()
        # glacier-contrib: external/glacier-contrib from 1.3, before in X-SCAPE's tree (also
        # every reference tree's js-contrib)
        moved = ROOT / "external" / "glacier-contrib"
        self.jsc = moved if own and (moved / ".git").exists() else self.ext / "js-contrib"
        if own and (ROOT / "python" / "pyglacier").is_dir():       # step 6: production/, examples/
            self.pyj, self.pkg = ROOT / "python", ROOT / "python"
            self.example, self.tests = ROOT / "production", ROOT / "tests" / "pyglacier"
        elif own and (ROOT / "python" / "python" / "pyglacier").is_dir():   # step 5
            self.pyj, self.pkg = ROOT / "python", ROOT / "python" / "python"
            self.example, self.tests = ROOT / "python" / "example", ROOT / "python" / "tests"
        else:                                                         # js-contrib's layout
            self.pyj = self.jsc / "contribs" / "PyJetscape"
            self.pkg, self.example, self.tests = self.pyj / "python", self.pyj / "example", self.pyj / "tests"
        self.build = self.xscape / BUILD_DIRS[platform]
        self.platform = platform

    def env(self) -> dict:
        env = dict(os.environ)
        paths = [str(self.pkg),
                 str(self.jsc / "contribs" / "FastHydro" / "python")]
        if (self.jsc / "contribs" / "PyFNOHydro" / "python").is_dir():     # glacier-contrib
            paths.append(str(self.jsc / "contribs" / "PyFNOHydro" / "python"))
        env["PYTHONPATH"] = os.pathsep.join(paths + ([env["PYTHONPATH"]]
                                                     if env.get("PYTHONPATH") else []))
        env["JETSCAPE_BUILD"] = str(self.build)
        env["JS_EXAMPLE"] = str(self.example)      # glacier-analysis finds the drivers through it
        # Pythia needs its xmldoc; a login shell may set it (the Mac's ~/.zshrc), a
        # non-interactive one does not: take it from pythia8-config
        if not env.get("PYTHIA8DATA") and shutil.which("pythia8-config", path=env.get("PATH")):
            xmldoc = subprocess.run(["pythia8-config", "--xmldoc"], text=True,
                                    capture_output=True, env=env).stdout.strip()
            if xmldoc and Path(xmldoc).is_dir():
                env["PYTHIA8DATA"] = xmldoc
        return env

    def commits(self) -> dict:
        out = {"xscape": git_head(self.xscape)}
        for name, d in COMPONENT_DIRS.items():
            out[name] = git_head(self.ext / d)
        out["glacier-contrib"] = git_head(self.jsc)
        out["lbt-tables"] = git_head(self.ext / "LBT-tables-repo")
        if self.analysis:
            out["glacier-analysis"] = git_head(self.analysis)
        return out


# ── run ──────────────────────────────────────────────────────────────────────────────────

def check_imports(tree: Tree) -> dict:
    """Where pyglacier and fasthydro are imported from: they must come from this tree."""
    code = ("import json, pyglacier, fasthydro; "
            "print(json.dumps({'pyglacier': pyglacier.__file__, 'fasthydro': fasthydro.__file__,"
            " 'core': bool(getattr(pyglacier, 'HAS_CORE', False))}))")
    res = subprocess.run([sys.executable, "-c", code], env=tree.env(), text=True,
                         capture_output=True, cwd="/")
    if res.returncode != 0:
        raise SystemExit(f"gate: importing pyglacier/fasthydro failed:\n{res.stderr}")
    info = json.loads(res.stdout.strip().splitlines()[-1])
    for mod, home in (("pyglacier", tree.pyj), ("fasthydro", tree.jsc)):
        if not Path(info[mod]).resolve().is_relative_to(home.resolve()):
            raise SystemExit(f"gate: {mod} comes from {info[mod]}, not from {home}")
    if not info["core"]:
        raise SystemExit(f"gate: pyglacier has no compiled core in {tree.pyj}: build first")
    return info


def data_hashes(tree: Tree) -> dict:
    with open(MANIFEST, "rb") as fh:
        man = tomllib.load(fh)
    out = {}
    for name, comp in man["components"].items():
        rel = comp["path"].removeprefix("external/xscape/")
        base = tree.xscape / rel
        for pattern in comp.get("data", []):
            for f in sorted(base.glob(pattern)) if ".." not in pattern else \
                    sorted((base.parent).glob(pattern.removeprefix("../"))):
                if f.is_file():
                    out[str(f.resolve().relative_to(tree.xscape))] = sha256(f)
    return out


def level0(tree: Tree) -> dict:
    with open(MANIFEST, "rb") as fh:
        man = tomllib.load(fh)
    commits = tree.commits()
    want = {n: c["commit"] for n, c in man["components"].items() if n in commits}
    drift = {n: (commits.get(n), want[n]) for n in want if commits.get(n) != want[n]}
    built = (tree.build / "runJetscape").exists()
    return {"commits": commits, "drift": drift, "built": built}


def junit_outcomes(xml_path: Path) -> dict:
    out = {}
    if not xml_path.exists():
        return out
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        key = f"{tc.get('classname')}::{tc.get('name')}"
        tags = {child.tag for child in tc}
        out[key] = ("failed" if "failure" in tags else "error" if "error" in tags
                    else "skipped" if "skipped" in tags else "passed")
    return out


def tutorial_outcomes(log: Path) -> dict:
    """run_notebooks.py prints one line per notebook: ok / FAIL / skip NAME.ipynb."""
    out = {}
    if log.exists():
        text = re.sub(r"\x1b\[[0-9;]*m", "", log.read_text(errors="replace"))
        for m in re.finditer(r"^(ok|FAIL|skip)\s+(\S+\.ipynb)", text, re.M):
            out[m.group(2)] = {"ok": "passed", "FAIL": "failed", "skip": "skipped"}[m.group(1)]
    return out


def level1(tree: Tree, resdir: Path, with_tutorials: bool) -> dict:
    d = resdir / "level1"
    d.mkdir(parents=True, exist_ok=True)
    suites = {"pyjetscape": tree.tests,
              "fasthydro": tree.jsc / "contribs" / "FastHydro" / "tests",
              "visualization": tree.jsc / "contribs" / "Visualization" / "tests"}
    if tree.analysis:
        suites["glacier-analysis"] = tree.analysis / "tests"
    if (ROOT / "tools" / "remote_transfer" / "test").is_dir():    # GLACIER's tools (step 6.4)
        suites["tools"] = ROOT / "tools" / "remote_transfer" / "test"
    if (tree.jsc / "contribs" / "PyFNOHydro" / "tests").is_dir():  # glacier-contrib (GLACIER 1.0)
        suites["pyfnohydro"] = tree.jsc / "contribs" / "PyFNOHydro" / "tests"
    summary = {}
    for name, path in suites.items():
        xml = d / f"{name}.xml"
        say(f"level 1: {name}")
        with open(d / f"{name}.log", "w") as log:
            subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            f"--junitxml={xml}", str(path)], env=tree.env(), cwd=path,
                           stdout=log, stderr=subprocess.STDOUT)
        summary[name] = junit_outcomes(xml)
        counts = {k: sum(1 for v in summary[name].values() if v == k)
                  for k in ("passed", "failed", "error", "skipped")}
        say(f"level 1: {name}: {counts}")
    if not with_tutorials:
        (d / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
        return summary
    say("level 1: tutorials")
    with open(d / "tutorials.log", "w") as log:
        rc = subprocess.run([sys.executable, str(tree.jsc / "tutorials" / "run_notebooks.py"),
                             "pyjetscape"], env=tree.env(), cwd=tree.jsc,
                            stdout=log, stderr=subprocess.STDOUT).returncode
    summary["tutorials"] = tutorial_outcomes(d / "tutorials.log")
    if not summary["tutorials"]:
        summary["tutorials"] = {"run_notebooks.py pyjetscape": "passed" if rc == 0 else "failed"}
    (d / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def timed(cmd: str, cwd: Path, env: dict, log: Path) -> tuple[int, float, int]:
    """Run a bash command; return exit code, wall seconds, peak memory of the largest
    process in kB (from /usr/bin/time)."""
    tfile = log.with_suffix(".time")
    if sys.platform == "darwin":
        wrap = ["/usr/bin/time", "-l", "-o", str(tfile), "bash", "-c", cmd]
    else:
        wrap = ["/usr/bin/time", "-v", "-o", str(tfile), "bash", "-c", cmd]
    t0 = time.monotonic()
    with open(log, "w") as fh:
        rc = subprocess.run(wrap, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT).returncode
    wall = time.monotonic() - t0
    text = tfile.read_text() if tfile.exists() else ""
    if sys.platform == "darwin":
        m = re.search(r"(\d+)\s+maximum resident set size", text)
        rss = int(m.group(1)) // 1024 if m else 0          # bytes on macOS
    else:
        m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", text)
        rss = int(m.group(1)) if m else 0
    return rc, wall, rss


def inventory(out: Path) -> dict:
    files = {}
    for f in sorted(out.rglob("*")):
        if f.is_file() and not SKIP_OUTPUT.search(f.name):
            files[str(f.relative_to(out))] = {"sha256": sha256(f), "size": f.stat().st_size}
    return files


def run_cases(tree: Tree, resdir: Path, cases_file: Path, subdir: str, title: str,
              only: list[str] | None, with_gate: bool, subs: dict, bases: dict) -> dict:
    """Run the cases of cases_file into resdir/subdir/<case>/out: their steps in
    bases[case base] / case cwd, with {out} and the subs placeholders filled in."""
    with open(cases_file, "rb") as fh:
        cases = tomllib.load(fh)["case"]
    env = tree.env()
    summary = {}
    for name, case in cases.items():
        if only and name not in only:
            continue
        if case.get("when", "every") == "gate" and not with_gate and not only:
            continue
        cdir = resdir / subdir / name
        out = cdir / "out"
        if cdir.exists():
            shutil.rmtree(cdir)
        out.mkdir(parents=True)
        steps = []
        ok = True
        cwd = bases[case.get("base", next(iter(bases)))] / case.get("cwd", ".")
        for i, step in enumerate(case["steps"], 1):
            cmd = step.replace("{out}", str(out))
            for key, value in subs.items():
                cmd = cmd.replace(key, str(value))
            say(f"{title}: {name} step {i}: {cmd[:110]}")
            rc, wall, rss = timed(cmd, cwd, env, cdir / f"step{i}.log")
            steps.append({"cmd": step, "rc": rc, "wall_s": round(wall, 2), "max_rss_kb": rss})
            if rc != 0:
                say(f"{title}: {name} step {i} FAILED (exit {rc}), see {cdir / f'step{i}.log'}")
                ok = False
                break
        info = {"ok": ok, "steps": steps, "files": inventory(out)}
        (cdir / "case.json").write_text(json.dumps(info, indent=1) + "\n")
        summary[name] = {"ok": ok, "wall_s": sum(s["wall_s"] for s in steps),
                         "max_rss_kb": max((s["max_rss_kb"] for s in steps), default=0),
                         "n_files": len(info["files"])}
        say(f"{title}: {name}: {'ok' if ok else 'FAILED'}, {summary[name]['wall_s']:.0f} s, "
            f"{summary[name]['n_files']} files")
    return summary


def level2(tree: Tree, resdir: Path, only: list[str] | None, with_gate: bool) -> dict:
    return run_cases(tree, resdir, CASES, "level2", "level 2", only, with_gate, {},
                     {"example": tree.example})


def analysis_root(tree: Tree) -> Path:
    """The analyses: a glacier-analysis checkout's analysis/, else the tree's js-contrib's (up to
    the split, the reference)."""
    return tree.analysis / "analysis" if tree.analysis else tree.example / "analysis"


def host_dir(label: str) -> Path:
    return ROOT / "results" / label / socket.gethostname().split(".")[0]


def level_analysis(tree: Tree, resdir: Path, only: list[str] | None, args) -> dict:
    """The analyses on fixed inputs: tests/regression/analysis_cases.toml, with {ana} the
    analyses, {in} the inputs of `gate.py inputs`, {l2} the level-2 outputs of a reference."""
    ana = analysis_root(tree)
    subs = {"{ana}": ana, "{in}": host_dir(args.inputs_label) / "inputs",
            "{l2}": host_dir(args.l2_label) / "level2", "{reg}": CASES.parent}
    for key in ("{in}", "{l2}"):
        if not subs[key].is_dir():
            raise SystemExit(f"gate: {subs[key]} is missing (gate.py inputs / the level-2 reference)")
    return run_cases(tree, resdir, ANALYSIS_CASES, "analysis", "analysis", only, False, subs,
                     {"analysis": ana, "example": tree.example})


def cmd_run(args) -> int:
    analysis = Path(args.analysis) if args.analysis else None
    tree = Tree(Path(args.xscape), args.platform, analysis)
    host = socket.gethostname().split(".")[0]
    resdir = ROOT / "results" / args.label / host
    resdir.mkdir(parents=True, exist_ok=True)
    levels = set(args.levels.split(","))
    # a run of some levels keeps the results of the others from an earlier run
    old = resdir / "meta.json"
    meta = json.loads(old.read_text()) if old.exists() else {}
    if meta and meta.get("xscape") != str(tree.xscape):
        raise SystemExit(f"gate: {resdir} holds results of {meta.get('xscape')}: use another label")
    meta.update({"label": args.label, "host": host, "platform": args.platform,
                 "xscape": str(tree.xscape), "pyjetscape": str(tree.pyj),
                 "example": str(tree.example),
                 "python": sys.version.split()[0], "machine": pyplatform.machine(),
                 "started": dt.datetime.now().isoformat(timespec="seconds"),
                 "imports": check_imports(tree)})
    if "0" in levels:
        meta["level0"] = level0(tree)
        meta["data"] = data_hashes(tree)
        say(f"level 0: built={meta['level0']['built']}, drift={meta['level0']['drift'] or 'none'}, "
            f"{len(meta['data'])} data files")
    (resdir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    if "1" in levels:
        meta["level1"] = {k: len(v) for k, v in level1(tree, resdir, args.with_tutorials).items()}
    only = args.cases.split(",") if args.cases else None
    # a run of some cases (--cases) adds to the summary of the others
    if "2" in levels:
        meta["level2"] = {**(meta.get("level2", {}) if only else {}),
                          **level2(tree, resdir, only, args.with_gate_cases)}
    if "A" in levels:
        meta["analysis_root"] = str(analysis_root(tree))
        meta["analysis"] = {**(meta.get("analysis", {}) if only else {}),
                            **level_analysis(tree, resdir, only, args)}
    meta["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    (resdir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    say(f"done: {resdir}")
    return 0


# ── compare ──────────────────────────────────────────────────────────────────────────────

def hepmc_lines(path: Path) -> list[str]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as fh:
        return [ln for ln in fh if not ln.startswith("HepMC::")]


def _members_equal(x, y, sa: "Side", sb: "Side") -> bool:
    """Two ROOT objects as uproot reads them, member by member (histograms, graphs, strings,
    collections); arrays with NaN equal to NaN, strings with paths replaced."""
    import numpy as np
    if hasattr(x, "all_members") and hasattr(y, "all_members"):
        if getattr(x, "classname", None) != getattr(y, "classname", None):
            return False
        if hasattr(x, "__iter__") and hasattr(y, "__iter__") and not isinstance(x, str):
            # collections (TList, TObjArray): their items, then their own members
            if not _members_equal(list(x), list(y), sa, sb):
                return False
        x, y = x.all_members, y.all_members
    if isinstance(x, str) or isinstance(y, str):
        return isinstance(x, str) and isinstance(y, str) and sa.norm(str(x)) == sb.norm(str(y))
    if isinstance(x, dict) and isinstance(y, dict):
        keys = set(x) | set(y)
        return all(k in x and k in y and _members_equal(x[k], y[k], sa, sb)
                   for k in keys if k not in ("@fUniqueID", "@fBits"))
    if isinstance(x, (list, tuple)) and isinstance(y, (list, tuple)):
        return len(x) == len(y) and all(_members_equal(u, v, sa, sb) for u, v in zip(x, y))
    try:
        ax, ay = np.asarray(x), np.asarray(y)
    except Exception:
        return x == y
    if ax.dtype == object or ay.dtype == object:
        if ax.ndim == 0 or ay.ndim == 0:            # one opaque value (None, ...)
            try:
                return bool(x == y)
            except Exception:
                return repr(x) == repr(y)
        return ax.shape == ay.shape and all(
            _members_equal(u, v, sa, sb) for u, v in zip(ax.ravel(), ay.ravel()))
    if ax.shape != ay.shape:
        return False
    return bool(np.array_equal(ax, ay, equal_nan=ax.dtype.kind in "fc" and ay.dtype.kind in "fc"))


def root_equal(a: Path, b: Path, sa: "Side", sb: "Side") -> tuple[bool, str]:
    try:
        import uproot
    except ImportError as exc:
        return False, f"cannot compare ROOT files ({exc})"
    fa, fb = uproot.open(a), uproot.open(b)
    ca, cb = fa.classnames(cycle=False), fb.classnames(cycle=False)   # every key, folders too
    if sorted(ca) != sorted(cb):
        return False, f"keys differ: {sorted(set(ca) ^ set(cb))[:5]}"
    import awkward as ak
    for k in sorted(ca):
        if ca[k] != cb[k]:
            return False, f"{k}: {ca[k]} vs {cb[k]}"
        if ca[k].startswith("TDirectory"):
            continue                                # its contents are keys of their own
        oa, ob = fa[k], fb[k]
        if hasattr(oa, "arrays") and hasattr(ob, "arrays"):
            # TTree and RNTuple, jagged fields included
            aa, ab = oa.arrays(library="ak"), ob.arrays(library="ak")
            if sorted(aa.fields) != sorted(ab.fields):
                return False, f"{k}: fields differ"
            for br in aa.fields:
                if not ak.array_equal(aa[br], ab[br], equal_nan=True):
                    return False, f"{k}/{br} differs"
        elif not _members_equal(oa, ob, sa, sb):
            return False, f"{k} ({ca[k]}) differs"
    return True, ""


# HDF5 attributes that hold the tree's or the run's path (the build, the template XML, the
# hadronization XML): compared after the paths are replaced by placeholders
PATH_ATTRS = ("prod_build", "prod_template_xml", "hadronize_xml")
# provenance that names the code, not the data: GLACIER renamed it (1.0: GLACIER, pyglacier.*;
# the reference v1.9 says js-contrib, jetscape.*; 1.1.0: prod, the driver's path, which until
# then said PyJetscape/example/prod_AuAu_0_10_jet)
PROVENANCE_ATTRS = ("producer", "xscape_writer", "prod")
PROVENANCE_PATHS = ("*initiators@source",)          # "... (pyglacier.showers)"
# run times beyond what h5_compare's --ignore-stamps skips
TIMING_ATTRS = ("prod_hadronize_s_total",)
# run times and file UUIDs (stamps, as h5_compare --ignore-stamps treats them)
TIMING_KEY = re.compile(r"wall_s|_s_total$|(^|_)uuid$")
# datasets whose last bits vary between two runs of the same build (a sum in parallel, in
# varying order): equal within this relative tolerance; everything else bit for bit
NEAR = {"source/flux": 1e-12}


class Side:
    """One run's paths, replaced by placeholders before text is compared."""

    def __init__(self, xscape: str, out: Path, ana: str | None = None, pyj: str | None = None,
                 example: str | None = None):
        self.subs = [(str(out.resolve()), "{OUT}")]
        if ana:  # the analyses: in the reference tree's js-contrib, or a glacier-analysis checkout
            self.subs.append((str(Path(ana).resolve()), "{ANA}"))
        # PyJetscape and its drivers' folder: js-contrib's contribs/PyJetscape(/example) inside
        # the tree, glacier's python/(example) (step 5), or python/ and production/ (step 6) --
        # the drivers' folder first, then the package's, then {XSCAPE}, which holds js-contrib's
        pyj = pyj or str(Path(xscape) / "external_packages" / "js-contrib" / "contribs" / "PyJetscape")
        example = example or str(Path(pyj) / "example")
        self.subs.append((str(Path(example).resolve()), "{EX}"))
        self.subs.append((str(Path(pyj).resolve()), "{PYJ}"))
        self.subs.append((str(Path(xscape).resolve()), "{XSCAPE}"))

    def norm(self, value):
        if isinstance(value, bytes):
            value = value.decode(errors="replace")
        if isinstance(value, str):
            for old, new in self.subs:
                value = value.replace(old, new)
            return value
        if isinstance(value, dict):
            return {k: self.norm(v) for k, v in value.items() if not TIMING_KEY.search(k)}
        if isinstance(value, list):
            return [self.norm(v) for v in value]
        return value


def h5_same(a: Path, b: Path, sa: Side, sb: Side, h5_compare: Path) -> tuple[bool, str]:
    ignore = [f"--ignore=*@{n}" for n in PATH_ATTRS + TIMING_ATTRS + PROVENANCE_ATTRS] + \
             [f"--ignore={n}" for n in PROVENANCE_PATHS] + \
             [f"--ignore={d}" for d in NEAR]
    cmd = [sys.executable, str(h5_compare), str(a), str(b), "--ignore-stamps", *ignore]
    if subprocess.run(cmd + ["-q"], capture_output=True).returncode != 0:
        return False, subprocess.run(cmd, capture_output=True, text=True).stdout.strip()[-600:]
    import h5py
    import numpy as np
    with h5py.File(a, "r") as fa, h5py.File(b, "r") as fb:
        for d, rtol in NEAR.items():
            if (d in fa) != (d in fb):
                return False, f"{d} only in one file"
            if d in fa and not np.allclose(fa[d][()], fb[d][()], rtol=rtol, atol=0, equal_nan=True):
                return False, f"{d} differs beyond rtol {rtol}"
        objs_a, objs_b = {"/": fa}, {"/": fb}
        fa.visititems(lambda n, o: objs_a.__setitem__(n, o))
        fb.visititems(lambda n, o: objs_b.__setitem__(n, o))
        for n, oa in objs_a.items():
            ob = objs_b.get(n)
            for attr in PATH_ATTRS:
                if ob is None or (attr in oa.attrs) != (attr in ob.attrs):
                    continue
                if attr in oa.attrs and sa.norm(oa.attrs[attr]) != sb.norm(ob.attrs[attr]):
                    return False, f"{n}@{attr} differs beyond its paths"
    return True, ""


def npz_equal(a: Path, b: Path, sa: Side, sb: Side) -> tuple[bool, str]:
    """numpy archives array by array (their zip entries carry the time of writing); strings
    with paths replaced, NaN equal to NaN."""
    import numpy as np
    with np.load(a, allow_pickle=False) as fa, np.load(b, allow_pickle=False) as fb:
        if set(fa.files) != set(fb.files):
            return False, f"arrays {sorted(set(fa.files) ^ set(fb.files))[:5]} in one only"
        for k in sorted(fa.files):
            x, y = fa[k], fb[k]
            if x.dtype.kind in "US" or y.dtype.kind in "US":
                same = x.shape == y.shape and all(
                    sa.norm(str(u)) == sb.norm(str(v)) for u, v in zip(x.ravel(), y.ravel()))
            else:
                same = x.dtype == y.dtype and np.array_equal(
                    x, y, equal_nan=x.dtype.kind in "fc")
            if not same:
                return False, f"array {k} differs"
    return True, ""


def same_file(a: Path, b: Path, sa: Side, sb: Side, h5_compare: Path) -> tuple[bool, str]:
    name = a.name
    if name.endswith(".h5"):
        return h5_same(a, b, sa, sb, h5_compare)
    if name.endswith(".root"):
        return root_equal(a, b, sa, sb)
    if ".hepmc" in name:
        return (hepmc_lines(a) == hepmc_lines(b)), "event lines differ"
    if name.endswith(".npz"):
        return npz_equal(a, b, sa, sb)
    if name.endswith(".json"):
        ok = sa.norm(json.loads(a.read_text())) == sb.norm(json.loads(b.read_text()))
        return ok, "fields differ beyond paths and run times"
    try:
        ta, tb = a.read_text(), b.read_text()
    except UnicodeDecodeError:
        return (sha256(a) == sha256(b)), "bytes differ"
    return (sa.norm(ta) == sb.norm(tb)), "text differs beyond paths"


def pooled(summary: dict) -> dict:
    """{module::test: outcome} over all suites; pytest's classname may carry the package path."""
    out = {}
    for tests in summary.values():
        for key, outcome in tests.items():
            cls, _, name = key.partition("::")
            if not cls:              # a module skipped as a whole: its dotted path is the name
                cls, name = name.rsplit(".", 1)[-1], "<module>"
            out[f"{cls.rsplit('.', 1)[-1]}::{name}" if name else key] = outcome
    return out


def gate_only(name: str) -> bool:
    """A level-2 case that runs only with --with-gate-cases (cases.toml: when = "gate")."""
    with open(CASES, "rb") as fh:
        return tomllib.load(fh)["case"].get(name, {}).get("when", "every") == "gate"


#: components renamed since a stored result was made: old name -> new
COMPONENT_ALIASES = {"js-analysis": "glacier-analysis", "js-contrib": "glacier-contrib"}


def _renamed(commits: dict) -> dict:
    return {COMPONENT_ALIASES.get(k, k): v for k, v in commits.items()}


def cmd_compare(args) -> int:
    ra, rb = Path(args.ref), Path(args.new)
    ma = json.loads((ra / "meta.json").read_text())
    mb = json.loads((rb / "meta.json").read_text())
    problems, perf = [], []
    # peak memory varies up to ~12% between two runs of the same code on the M3 (macOS counts
    # the memory shared with the GPU), below 1% on the GB10
    mem_tol = args.mem_tol if args.mem_tol is not None else \
        MEM_TOL.get(mb.get("platform"), args.perf_tol)
    print(f"reference: {ra}  ({ma['xscape']})\nnew:       {rb}  ({mb['xscape']})")
    # level 0: same commits, same data; results made before a component was renamed carry its
    # old name (COMPONENT_ALIASES), compared under the new one
    ca, cb = (_renamed(m.get("level0", {}).get("commits", {})) for m in (ma, mb))
    expected = {COMPONENT_ALIASES.get(k, k)
                for k in (args.expect_change.split(",") if args.expect_change else [])}
    for k in sorted(set(ca) | set(cb)):
        if k in expected:
            print(f"level 0: {k}: {ca.get(k, '-')[:12]} -> {cb.get(k, '-')[:12]} (expected)")
            continue
        if ca.get(k) != cb.get(k):
            problems.append(f"level 0: {k} commit {ca.get(k, '-')[:12]} vs {cb.get(k, '-')[:12]}")
    da, db = ma.get("data", {}), mb.get("data", {})
    for k in sorted(set(da) | set(db)):
        if da.get(k) != db.get(k):
            problems.append(f"level 0: data {k} differs or is missing")
    # level 1: the same outcome for every test
    sa, sb = ra / "level1" / "summary.json", rb / "level1" / "summary.json"
    if sa.exists() and sb.exists():
        la, lb = json.loads(sa.read_text()), json.loads(sb.read_text())
        # pooled over the suites by module and test name: a test that moved (e.g. from
        # PyJetscape to js-analysis) still meets its reference; tutorials only when both ran
        if not (la.get("tutorials") and lb.get("tutorials")):
            la.pop("tutorials", None); lb.pop("tutorials", None)
        pa, pb = pooled(la), pooled(lb)
        new_tests = []
        for t in sorted(set(pa) | set(pb)):
            if t not in pa and pb[t] in ("passed", "skipped"):
                new_tests.append(t)                 # added with the change: not a regression
            elif pa.get(t) != pb.get(t):
                problems.append(f"level 1: {t}: {pa.get(t, '-')} vs {pb.get(t, '-')}")
        for t in new_tests:
            print(f"NEW     level 1: {t}: {pb[t]}")
        print(f"level 1: {len(pb)} tests compared ({', '.join(f'{k} {len(v)}' for k, v in sorted(lb.items()))})")
    # level 2 and the analyses (level A): identical outputs, time and memory
    h5_compare = ROOT / "tools" / "h5_compare.py"           # GLACIER; js-contrib's up to v1.9
    if not h5_compare.is_file():
        h5_compare = Path(mb["xscape"]) / "external_packages" / "js-contrib" / "utils" / "h5_compare.py"
    stages = [(st, c) for st in ("level2", "analysis") if (ra / st).exists()
              for c in sorted((ra / st).glob("*"))]
    for stage, cdir in stages:
        name = cdir.name
        tag = "level 2" if stage == "level2" else "analysis"
        ja = json.loads((cdir / "case.json").read_text())
        fb = rb / stage / name / "case.json"
        if not fb.exists():
            if stage == "level2" and gate_only(name):
                print(f"{tag}: {name}: not run (a gate case: --with-gate-cases)")
            else:
                problems.append(f"{tag}: {name}: missing in the new run")
            continue
        jb = json.loads(fb.read_text())
        if not (ja["ok"] and jb["ok"]):
            problems.append(f"{tag}: {name}: a run failed (ref ok={ja['ok']}, new ok={jb['ok']})")
            continue
        fa_, fb_ = set(ja["files"]), set(jb["files"])
        for f in sorted(fa_ ^ fb_):
            problems.append(f"{tag}: {name}: {f} only in {'reference' if f in fa_ else 'new'}")
        ndiff = 0
        side_a = Side(ma["xscape"], cdir / "out", ma.get("analysis_root"), ma.get("pyjetscape"),
                      ma.get("example"))
        side_b = Side(mb["xscape"], rb / stage / name / "out", mb.get("analysis_root"),
                      mb.get("pyjetscape"), mb.get("example"))
        for f in sorted(fa_ & fb_):
            if ja["files"][f]["sha256"] == jb["files"][f]["sha256"]:
                continue
            ok, why = same_file(cdir / "out" / f, rb / stage / name / "out" / f,
                                side_a, side_b, h5_compare)
            if not ok:
                ndiff += 1
                problems.append(f"{tag}: {name}: {f}: {why}")
        wa = sum(s["wall_s"] for s in ja["steps"]); wb = sum(s["wall_s"] for s in jb["steps"])
        xa = max(s["max_rss_kb"] for s in ja["steps"]); xb = max(s["max_rss_kb"] for s in jb["steps"])
        if wa >= 2 and wb > wa * (1 + args.perf_tol):      # not the jitter of short steps
            perf.append(f"{tag}: {name}: wall {wb:.0f} s vs {wa:.0f} s")
        if xa > 0 and xb > xa * (1 + mem_tol):
            perf.append(f"{tag}: {name}: peak memory {xb // 1024} MB vs {xa // 1024} MB")
        print(f"{tag}: {name}: {len(fa_ & fb_)} files, {ndiff} differ; "
              f"wall {wb:.0f}/{wa:.0f} s, peak {xb // 1024}/{xa // 1024} MB (new/ref)")
    for p in perf:
        print(f"SLOWER  {p}")
    for p in problems:
        print(f"DIFF    {p}")
    print("IDENTICAL" if not problems else f"{len(problems)} differences")
    return 1 if problems or (perf and args.strict_perf) else 0


def cmd_inputs(args) -> int:
    """Make the analyses' fixed inputs (tests/regression/analysis_inputs.toml), once, with a
    reference tree and its analyses' own data-making scripts."""
    tree = Tree(Path(args.xscape), args.platform, Path(args.analysis) if args.analysis else None)
    resdir = host_dir(args.label)
    resdir.mkdir(parents=True, exist_ok=True)
    only = args.cases.split(",") if args.cases else None
    ana = analysis_root(tree)
    summary = run_cases(tree, resdir, ANALYSIS_INPUTS, "inputs", "inputs", only, False,
                        {"{ana}": ana, "{reg}": CASES.parent},
                        {"analysis": ana, "example": tree.example})
    old = json.loads((resdir / "meta.json").read_text()) if only and (resdir / "meta.json").exists() else {}
    meta = {"xscape": str(tree.xscape), "analysis": str(ana),
            "inputs": {**old.get("inputs", {}), **summary},
            "commits": tree.commits(), "made": dt.datetime.now().isoformat(timespec="seconds")}
    (resdir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    say(f"done: {resdir}")
    return 0 if all(v["ok"] for v in summary.values()) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="gate.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--xscape", required=True, help="the X-SCAPE tree to test (built)")
    r.add_argument("--label", required=True, help="results/<label>/<host>/")
    r.add_argument("--platform", required=True, choices=sorted(BUILD_DIRS))
    r.add_argument("--levels", default="0,1,2")
    r.add_argument("--analysis", default="",
                   help="a glacier-analysis checkout to test against the tree: the pinned test "
                        "fixture is tools/glacier fetch --only glacier-analysis, in "
                        "external/glacier-analysis")
    r.add_argument("--cases", default="", help="comma-separated level-2 cases (default all)")
    r.add_argument("--with-gate-cases", action="store_true",
                   help="also the cases marked when = \"gate\" (the step-3 gate, releases)")
    r.add_argument("--with-tutorials", action="store_true",
                   help="also run the tutorials (written for js-contrib 1.5): not in the "
                        "refactoring tests, only once they are refreshed (step 6)")
    r.add_argument("--inputs-label", default="ainputs",
                   help="level A: the inputs made by `gate.py inputs` (results/<label>/<host>)")
    r.add_argument("--l2-label", default="ref1",
                   help="level A: the reference whose level-2 outputs serve as inputs")
    i = sub.add_parser("inputs", help="make the analyses' fixed inputs (once, with the reference)")
    i.add_argument("--xscape", required=True)
    i.add_argument("--platform", required=True, choices=sorted(BUILD_DIRS))
    i.add_argument("--analysis", default="", help="a glacier-analysis checkout")
    i.add_argument("--label", default="ainputs")
    i.add_argument("--cases", default="")
    c = sub.add_parser("compare")
    c.add_argument("ref")
    c.add_argument("new")
    c.add_argument("--perf-tol", type=float, default=0.10,
                   help="wall time (and peak memory off the Mac) at most this much above the reference")
    c.add_argument("--mem-tol", type=float, default=None,
                   help="peak memory threshold (default: 0.20 on Metal, else --perf-tol)")
    c.add_argument("--strict-perf", action="store_true", help="slower = failure")
    c.add_argument("--expect-change", default="",
                   help="components whose commit is meant to differ, e.g. "
                        "js-contrib,glacier-analysis")
    args = ap.parse_args(argv)
    return {"run": cmd_run, "inputs": cmd_inputs, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
