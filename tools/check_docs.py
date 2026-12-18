#!/usr/bin/env python3
"""
tools/check_docs.py -- every code snippet and link of the website against the code as it is.

    python tools/check_docs.py --site ~/JetScape/js-contrib --analysis ~/JetScape/glacier-analysis \
        [--tree <X-SCAPE tree with a build>] [--json report.json] [--page analysis/jets.md]
        [--readmes [--extra-repo ~/FNO4d]]

The site is GLACIER's mkdocs site when --site is a glacier checkout (the pages under
mkdocs.yml's docs_dir, docs/site; the repositories glacier, glacier-contrib as tools/glacier
fetch put it in external/xscape/external_packages/js-contrib, and glacier-analysis), else js-contrib's
(the pages under website/, up to v1.9); plus the notebooks mkdocs-jupyter renders (mkdocs.yml
notebook_dirs).  Per page and notebook it checks

  paths    every file or folder a snippet names (scripts, configs, example folders, js-contrib
           and glacier-analysis paths) exists in js-contrib or glacier-analysis
  imports  every `import` / `from ... import` of a Python snippet or notebook cell resolves:
           pyglacier.* (or jetscape.*) against the tree's package (module and names), the analysis modules
           against glacier-analysis
  options  every --option a shell command passes to a script is in that script's --help
           (Python scripts, run with the tree's environment) or, for shell scripts, in its text
  links    relative links resolve to a page or file, GitHub links of js-contrib and glacier-analysis
           to a file in that repository

With --readmes also js-contrib's READMEs and docs/ (docs/Plans left out).  There, paths of the
tree's component checkouts (external_packages/*, e.g. MUSIC4GPU) and of --extra-repo checkouts
count, GitHub links pinned to a commit are checked at that commit, relative links out of
js-contrib resolve in the X-SCAPE tree, and git-ignored paths (outputs, downloads), a script
the page shows in full and a path `on branch x` are not reported.

It prints what does not hold, page by page (exit 1 if anything is reported).  It runs nothing but
`--help`.  Model: GLACIER step 4 (docs PR); later the gate's documentation check.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

#: the package the code samples import: pyglacier, or jetscape, its old name (the shim)
PACKAGE = ("pyglacier", "jetscape")

FENCE = re.compile(r"^(?P<ind>[ \t]*)(?P<fence>```+|~~~+)\s*(?P<lang>[\w+-]*)[^\n]*\n(?P<body>.*?)^(?P=ind)(?P=fence)\s*$",
                   re.S | re.M)
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
GITHUB = re.compile(r"https://github\.com/(?:jhputschke|glacier-hic)/(js-contrib|js-analysis|glacier|glacier-contrib|glacier-analysis)/(?:blob|tree)/([^/]+)/([^)#?\s]+)")
PATHLIKE = re.compile(r"(?<![\w$./{-])((?:\.\./|\./)?(?:[\w.-]+/)+[\w.-]+\.(?:py|sh|xml|yaml|yml|ipynb|C|h|md|toml|json|txt)"
                      r"|(?:\.\./|\./)?(?:[\w.-]+/)*[\w-]+\.(?:py|sh))(?![\w/])")
PY_LANGS = {"python", "py", "python3", "pycon"}
SH_LANGS = {"bash", "sh", "shell", "console", "zsh", ""}
SCRIPT_CALL = re.compile(r"(?:^|[\s;&|(])(?:python3?\s+(?:-u\s+)?|\./|bash\s+|sh\s+)?((?:[\w.~/${}-]*/)?[\w.-]+\.(?:py|sh))\b(.*)")
OPTION = re.compile(r"(?<![\w-])(--[A-Za-z][\w-]*)")
#: a path in a command or a string that starts at a repository's top folder (files and folders)
REPO_PATH = re.compile(r"(?<![\w$./{~-])((?:\.\./|\./)*(?:contribs|utils|example|analysis_root|rivet_ana|"
                       r"prod_jet|prod_hydro|prod_isr|prod_AuAu_0_10_jet|prod_AuAu_0_10|prod_OO_isr|common|"
                       r"external_packages)/[\w./-]+)")
#: first path components that mean a file of one of the repositories (inline code in the prose)
REPO_TOPS = {"contribs", "example", "utils", "analysis", "analysis_root", "rivet_ana", "env", "docs",
             "website", "tutorials", "prod_hydro", "prod_jet", "prod_isr", "common", "config",
             "prod_AuAu_0_10", "prod_AuAu_0_10_jet", "prod_OO_isr",   # the old names: links until 2.0
             "external_packages", "build_gpu", "tools", "packaging", "tests", "python",
             "production", "examples", "external"}
#: the drivers the run_jobs.sh wrappers start (PROD_SCRIPT): options after the numbers are theirs
RUN_JOBS_DRIVERS = ("prod_hydro/run_prod.py", "prod_jet/run_prod_jet.py",
                    "prod_jet/run_prod_jet_single.py", "prod_isr/run_prod_oo_isr.py")


class Repo:
    """The tracked files of a checkout (and their folders), by relative path and by basename."""

    def __init__(self, root: Path, name: str):
        self.root, self.name = root.resolve(), name
        self.rel, self.base = set(), {}
        files = subprocess.run(["git", "-C", str(self.root), "ls-files"], capture_output=True,
                               text=True, check=True).stdout.splitlines()
        for f in files:
            parts = f.split("/")
            for i in range(1, len(parts) + 1):
                rel = "/".join(parts[:i])
                if rel not in self.rel:
                    self.rel.add(rel)
                    self.base.setdefault(parts[i - 1], []).append(rel)

    def has_suffix(self, path: str) -> bool:
        """A path that some file of the repository ends with (the snippet's folder unknown)."""
        p = re.sub(r"^(\./)+", "", path)
        while p.startswith("../"):
            p = p[3:]
        if p in self.rel:
            return True
        tail = "/" + p
        return any(r.endswith(tail) for r in self.base.get(Path(p).name, []))


def code_blocks(text: str):
    for m in FENCE.finditer(text):
        yield m.group("lang").lower(), m.group("body"), text.count("\n", 0, m.start()) + 1


def notebook_cells(path: Path):
    nb = json.loads(path.read_text())
    for i, c in enumerate(nb.get("cells", [])):
        src = "".join(c.get("source", []))
        yield c.get("cell_type"), src, i + 1


WRITES = re.compile(r"%%writefile\s+(\S+)|open\(\s*[\"']([^\"']+)[\"']\s*,\s*[\"'][wa]|"
                    r"(?:Path|path)\(\s*[\"']([^\"']+)[\"']\s*\)\.write_text|cat\s*>\s*(\S+)|-o\s+(\S+\.\w+)|"
                    r"--save\s+(\S+)|\bcp\s+(?:-\w+\s+)*\S+\s+(\S+)|>\s*(\S+\.\w+)")


def written_files(text: str) -> set:
    """Names of the files a page or notebook writes itself (%%writefile, open(..., 'w'), cat >),
    and scripts it shows in full (a block whose first line is `# name.py ...`, or that starts with
    #! after prose naming `name.sh`)."""
    out = {Path(x).name for m in WRITES.findall(text) for x in m if x}
    for m in FENCE.finditer(text):
        first = m.group("body").split("\n", 1)[0]
        named = re.match(r"#\s*([\w.-]+\.(?:py|sh))\b", first)
        if named:
            out.add(named.group(1))
        elif first.startswith("#!"):
            para = re.split(r"\n\s*\n", text[:m.start()].rstrip())[-1]
            named = re.findall(r"`([\w.-]+\.(?:py|sh))\b", para)
            if named:
                out.add(named[0])
    return out


def python_imports(src: str):
    """(module, names) of the imports of a snippet; None when it does not parse (a fragment)."""
    src = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith(("%", "!", ">>>", "...")))
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [(a.name, []) for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            out.append((n.module, [a.name for a in n.names if a.name != "*"]))
    return out


class Checker:
    def __init__(self, site: Path, analysis: Path, tree: Path | None, extra_repos=None):
        self.site, self.analysis_root = site.resolve(), analysis.resolve()
        self.glacier = (self.site / "glacier.lock.toml").is_file()
        cfg = (self.site / "mkdocs.yml").read_text()
        m = re.search(r"^docs_dir:\s*(\S+)", cfg, re.M)
        self.web = self.site / (m.group(1) if m else "website")
        self.jsa = Repo(self.analysis_root, "glacier-analysis")
        if self.glacier:                        # GLACIER: glacier, glacier-contrib, glacier-analysis
            self.gl = Repo(self.site, "glacier")
            contrib = self.site / "external" / "glacier-contrib"           # 1.3 on
            if not (contrib / ".git").exists():                                # up to 1.2
                contrib = self.site / "external" / "xscape" / "external_packages" / "js-contrib"
            self.jsc = Repo(contrib, "js-contrib") if (contrib / ".git").exists() else self.gl
            self.repos = [self.gl] + ([self.jsc] if self.jsc is not self.gl else []) + [self.jsa]
            tree = tree or (self.site / "external" / "xscape")
        else:
            self.jsc = self.gl = Repo(self.site, "js-contrib")
            self.repos = [self.jsc, self.jsa]
        self.tree = tree
        for extra, name in ((tree, "X-SCAPE"), (Path(__file__).resolve().parents[1], "glacier")):
            if extra and (Path(extra) / ".git").exists() and \
                    all(r.root != Path(extra).resolve() for r in self.repos):
                self.repos.append(Repo(Path(extra), name))
        if tree:                                # MUSIC4GPU, iSS, ... (their own checkouts)
            for comp in sorted((Path(tree) / "external_packages").glob("*/.git")):
                if comp.parent.name != "js-contrib":
                    self.repos.append(Repo(comp.parent, comp.parent.name))
        for extra in extra_repos or ():
            self.repos.append(Repo(Path(extra), Path(extra).name))
        self.env = dict(os.environ)
        if self.glacier:
            contribs = self.jsc.root / "contribs"
            py = [str(self.site / "python"), str(contribs / "FastHydro" / "python"),
                  str(contribs / "PyFNOHydro" / "python")]
        else:
            py = [str(self.site / "contribs" / "PyJetscape" / "python"),
                  str(self.site / "contribs" / "FastHydro" / "python")]
        self.env["PYTHONPATH"] = os.pathsep.join(py + [str(self.analysis_root / "analysis")]
                                                 + ([self.env["PYTHONPATH"]] if self.env.get("PYTHONPATH") else []))
        self.env["JS_EXAMPLE"] = str(self.site / "production" if self.glacier else
                                     self.site / "contribs" / "PyJetscape" / "example")
        if tree:
            self.env["XSCAPE"] = str(tree)
            self.env.setdefault("JETSCAPE_BUILD", str(tree / "build_gpu"))
        sys.path[:0] = py + [str(self.analysis_root / "analysis")]
        self.notebook_dirs = [(a.strip(), b.strip()) for blk in
                              re.findall(r"notebook_dirs:\s*\n((?:\s+[\w/.-]+:\s*[\w/.-]+\n)+)", cfg)
                              for a, b in (ln.split(":") for ln in blk.splitlines() if ":" in ln)]

    # ── paths ────────────────────────────────────────────────────────────────────────────
    def path_ok(self, p: str) -> bool:
        if any(c in p for c in "<>*{}$") or p.startswith(("/", "~", "http")):
            return True                         # a placeholder, a glob, an absolute or user path
        p = re.sub(r":\d+(-\d+)?$", "", p)      # file.cpp:53
        m = re.match(r"^(?:\.\./)*external_packages/([\w.-]+)/(.+)$", p)
        if m and m.group(1) != "js-contrib":    # a component's own file: in its checkout
            return any(r.has_suffix(m.group(2)) for r in self.repos if r.name.lower() in
                       (m.group(1).lower(), "music4gpu" if m.group(1).lower() == "music" else ""))
        if re.match(r"^(\./)?build[\w-]*/", p):
            return True                         # an X-SCAPE build folder
        if "external_packages/js-contrib/" in p:   # js-contrib inside an X-SCAPE tree
            p = p.split("external_packages/js-contrib/", 1)[1]
        if "external/glacier-contrib/" in p:       # glacier-contrib's checkout (1.3 on)
            p = p.split("external/glacier-contrib/", 1)[1]
        if re.match(r"^(\.\./)*external_packages/[\w.-]+/?$", p):
            return True                         # a component folder of the X-SCAPE tree
        if not self.glacier and re.match(r"^(\./)?examples/", p) and not any(r.has_suffix(p) for r in self.repos):
            p = "contribs/PyJetscape/example/" + p.split("examples/", 1)[1]   # glacier-examples' copy
        web = self.web
        if (web / p).exists() or (p.endswith("/index.md") and (web / (p[:-9] + ".md")).exists()):
            return True                         # a page of the site (or its built folder)
        for base in (getattr(self, "page_dir", None), self.site):
            if base is not None and subprocess.run(["git", "-C", str(base), "check-ignore", "-q", p],
                                                   capture_output=True).returncode == 0:
                return True                     # a file the repository ignores: an output, a download
        name = Path(p).name
        if (re.match(r"^(my_|your_|test_|run_my_|launch_my)", name) or len(Path(p).stem) <= 2
                or re.match(r"^(\./)?(out|work|data|figures|tmp|results_local)/", p)
                or set(p.split("/")[1:]) & {"out", "sub", "runs", "work"}):
            return True                         # the reader's own file, or one a snippet writes
        return any(r.has_suffix(p) for r in self.repos)

    # ── imports ──────────────────────────────────────────────────────────────────────────
    @lru_cache(maxsize=None)
    def module(self, name: str):
        import importlib
        if name == "jetscape" or name.startswith("jetscape."):
            name = "pyglacier" + name[len("jetscape"):]     # the old name: the same modules
        try:
            return importlib.import_module(name), None
        except SystemExit as exc:
            return None, f"SystemExit: {exc}"
        except Exception as exc:                # noqa: BLE001
            return None, f"{type(exc).__name__}: {exc}"

    def import_problems(self, imports):
        out = []
        for mod, names in imports:
            top = mod.split(".")[0]
            ours = top in PACKAGE or self.jsa.has_suffix(f"analysis/{top}.py") \
                or self.jsa.has_suffix(f"analysis/{top}/__init__.py")
            if not ours:
                continue
            m, why = self.module(mod)
            if m is None:
                if top not in PACKAGE and why and "No module named" not in why:
                    continue                    # an analysis module that needs its data or env
                out.append(f"import {mod}: {why}")
                continue
            for n in names:
                if not hasattr(m, n):
                    sub, _ = self.module(f"{mod}.{n}")     # a submodule (pyglacier.prod, common.decay)
                    if sub is None:
                        out.append(f"from {mod} import {n}: no such name")
        return out

    def attribute_problems(self, src: str):
        """alias.name of `import M as alias` / `import M` for our modules: the name exists."""
        try:
            tree = ast.parse("\n".join(l for l in src.splitlines()
                                       if not l.lstrip().startswith(("%", "!", ">>>", "..."))))
        except SyntaxError:
            return []
        alias = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    top = a.name.split(".")[0]
                    if top in PACKAGE or self.jsa.has_suffix(f"analysis/{top}.py"):
                        alias[a.asname or a.name] = a.name
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                for a in n.names:               # from pyglacier import kinematics as K
                    full = f"{n.module}.{a.name}"
                    if n.module.split(".")[0] in PACKAGE and self.module(full)[0] is not None:
                        alias[a.asname or a.name] = full
        out = []
        for n in ast.walk(tree):
            if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                    and n.value.id in alias and isinstance(n.ctx, ast.Load)):
                m, _ = self.module(alias[n.value.id])
                if m is not None and not hasattr(m, n.attr) and self.module(f"{alias[n.value.id]}.{n.attr}")[0] is None:
                    out.append(f"{n.value.id}.{n.attr}: {alias[n.value.id]} has no {n.attr}")
        return sorted(set(out))

    # ── options ──────────────────────────────────────────────────────────────────────────
    def find_script(self, call: str):
        name = Path(call).name
        hits = [(repo, r) for repo in self.repos for r in repo.base.get(name, [])]
        if len(hits) > 1:                       # prefer the one whose path the call ends with
            tail = [h for h in hits if ("/" + h[1]).endswith("/" + call.lstrip("./"))]
            hits = tail or hits
        return hits[0] if len(hits) == 1 or hits else None

    @lru_cache(maxsize=None)
    def script_text(self, repo_name: str, rel: str) -> str:
        repo = next(r for r in self.repos if r.name == repo_name)
        path = repo.root / rel
        text = path.read_text(errors="replace")
        # --help only where the script parses its arguments, itself or through a module's main()
        # (a thin wrapper): a script that ignores them (e.g. a generator) would run its work
        if path.suffix == ".py" and "__main__" in text and re.search(
                r"argparse|ArgumentParser|parse_args|sys\.argv|\bclick\b|typer|\w\.main\(", text):
            try:
                r = subprocess.run([sys.executable, str(path), "--help"], cwd=path.parent,
                                   env=self.env, capture_output=True, text=True, timeout=120)
                if r.returncode == 0 and "usage" in r.stdout.lower():
                    return r.stdout + text      # help, and the source for sub-commands' options
            except subprocess.TimeoutExpired:
                pass
        return text

    def option_problems(self, body: str):
        out, cont = [], ""
        for line in body.splitlines():
            line = cont + line.split(" #")[0]
            if line.rstrip().endswith("\\"):
                cont = line.rstrip()[:-1] + " "
                continue
            cont = ""
            line = re.sub(r"^\s*[$>]\s+", "", line)
            for seg in re.split(r"\s*(?:&&|\|\||;|\|)\s*", line):
                m = SCRIPT_CALL.search(seg)
                if not m:
                    continue
                call, rest = m.group(1), m.group(2)
                hit = self.find_script(call)
                if not hit:
                    if not self.path_ok(call) and Path(call).name not in getattr(self, "written", ()):
                        out.append(f"script {call}: not found")
                    continue
                repo, rel = hit
                text = self.script_text(repo.name, rel)
                for passed in set(re.findall(r"\[([\w.-]+\.py) options\]", text)):
                    d = self.find_script(str(Path(rel).parent / passed))
                    if d:
                        text += self.script_text(d[0].name, d[1])
                same = [(r, x) for r in self.repos for x in r.base.get(Path(call).name, [])]
                if len(same) > 1 and not ("/" in call.lstrip("./")):   # a bare name: any of them
                    text += "".join(self.script_text(r.name, x) for r, x in same)
                if Path(rel).name == "run_jobs.sh":    # the rest goes to the driver it starts
                    for drv in RUN_JOBS_DRIVERS:
                        d = self.find_script(drv)
                        if d:
                            text += self.script_text(d[0].name, d[1])
                rest = re.split(r"(?:^|\s)--(?:\s|$)", rest)[0]   # after a bare --: the options it passes on
                for opt in OPTION.findall(rest):
                    if opt in ("--help",) or re.search(rf"(?<![\w-]){re.escape(opt)}(?![\w-])", text):
                        continue
                    out.append(f"{call}: option {opt} not in its --help")
        return out

    # ── links ────────────────────────────────────────────────────────────────────────────
    def link_problems(self, page: Path, text: str):
        out = []
        for target in LINK.findall(text):
            g = GITHUB.match(target)
            if g:
                repo = {"js-contrib": self.jsc, "glacier-contrib": self.jsc, "glacier": self.gl}.get(g.group(1), self.jsa)
                ref, rel = g.group(2), g.group(3).rstrip("/")
                if re.fullmatch(r"[0-9a-f]{7,40}|v\d[\w.]*", ref):   # a commit or a tag: the file then
                    ok = subprocess.run(["git", "-C", str(repo.root), "cat-file", "-e", f"{ref}:{rel}"],
                                        capture_output=True).returncode == 0
                else:
                    ok = rel in repo.rel
                if not ok:
                    out.append(f"link {target}: no {rel} in {g.group(1)}" + (f" at {ref}" if ref != "main" else ""))
                continue
            if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                continue
            t = target.split("#")[0]
            if not t:
                continue
            p = (page.parent / t).resolve()
            for web, repo_dir in self.notebook_dirs:
                try:
                    p_rel = p.relative_to(self.web / web)
                except ValueError:
                    continue
                p = self.site / repo_dir / p_rel
            if not p.is_relative_to(self.site) and self.tree and page.is_relative_to(self.site):
                inner = Path(self.tree) / "external_packages" / "js-contrib" / page.parent.relative_to(self.site)
                p = Path(os.path.normpath(inner / t))
            if not p.exists() and not p.with_suffix(".md").exists() and not (p / "index.md").exists():
                out.append(f"link {target}: no such page or file")
        return out

    # ── a page ───────────────────────────────────────────────────────────────────────────
    def inline_problems(self, text, label):
        """Inline code in the prose (`a/b/c.py`, `utils/analysis_env/`): repository paths."""
        out = []
        prose = FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
        for m in re.finditer(r"(?<!`)`([^`\n]+)`(?!`)", prose):
            if re.match(r"\s*on branch\b", prose[m.end():m.end() + 12]):
                continue                        # a path on another branch (`a/b` on branch `x`)
            if prose[m.start() - 1:m.start()] == "[" and prose[m.end():m.end() + 2] == "](":
                continue                        # a link's text: the link itself is checked
            tok = m.group(1).strip().rstrip("/,.;:")
            if (" " in tok or "/" not in tok or tok.startswith(("/", "~", "http", "$", "-", "<"))
                    or any(c in tok for c in "<>*{}$=()[]|")):
                continue
            first = tok.split("/")[0]
            if first not in REPO_TOPS and not re.search(r"\.(py|sh|xml|yaml|yml|ipynb|C|h|md|toml)$", tok):
                continue                        # a module path, a keyword, ... not a file
            if Path(tok).name in getattr(self, "written", ()) or self.path_ok(tok):
                continue
            line = prose.count("\n", 0, m.start()) + 1
            out.append(f"{label}:{line}: path {tok}: in neither js-contrib nor glacier-analysis")
        return out

    def check_text(self, label, text, page=None, lang_default=""):
        self.written = written_files(text)
        self.page_dir = page.parent if page is not None else None
        problems = []
        blocks = list(code_blocks(text)) if page is None or page.suffix == ".md" else []
        for lang, body, line in blocks:
            problems += self.check_block(lang, body, f"{label}:{line}")
        problems += self.inline_problems(text, label)
        if page is not None and page.suffix == ".md":
            problems += [f"{label}: {p}" for p in self.link_problems(page, text)]
        return problems

    def check_block(self, lang, body, where):
        out = []
        if lang == "mermaid":
            return []
        seen = set()
        for p in PATHLIKE.findall(body):
            p = p.lstrip("-")                   # an arrow in a diagram: --mix.py-->
            if Path(p).name in getattr(self, "written", ()):
                continue
            if lang in PY_LANGS and "/" not in p:
                continue                        # in Python a bare name.py is an attribute
            seen.add(p)
            if not self.path_ok(p):
                out.append(f"{where}: path {p}: in neither js-contrib nor glacier-analysis")
        if lang in SH_LANGS or lang in PY_LANGS:
            # folders the block's own commands write (--out hepmc/x.gz, OUTDIR out_mb_x, ...)
            made = {seg for m in re.finditer(r"(?:--out(?:dir|-dir)?|-o)[=\s]+[\"']?([\w./-]+)", body)
                    for seg in m.group(1).split("/") if seg not in ("", ".", "..")}
            for mt in REPO_PATH.finditer(body):
                tok = mt.group(1).rstrip("/,.;:)\"'")
                comps = tok.split("/")
                if comps[-1].startswith("out") or (made & set(comps[1:])):
                    continue                    # a production's output folder
                before = body[max(0, mt.start() - 24):mt.start()]
                if re.search(r"(--out(?:dir|-dir)?|-o|OUT=|OUTDIR=|>)\s*=?\s*$", before):
                    continue                    # an output the command writes
                if tok in seen or Path(tok).name in getattr(self, "written", ()):
                    continue
                seen.add(tok)
                if not self.path_ok(tok):
                    out.append(f"{where}: path {tok}: in neither js-contrib nor glacier-analysis")
        if lang in PY_LANGS:
            imps = python_imports(body)
            if imps:
                out += [f"{where}: {p}" for p in self.import_problems(imps)]
                out += [f"{where}: {p}" for p in self.attribute_problems(body)]
        if lang in SH_LANGS:
            out += [f"{where}: {p}" for p in self.option_problems(body)]
        return out

    def check_notebook(self, path: Path, label: str):
        self.written = written_files("\n".join(src for _, src, _ in notebook_cells(path)))
        out = []
        for kind, src, i in notebook_cells(path):
            if kind == "code":
                shell = "\n".join(l.lstrip()[1:] for l in src.splitlines() if l.lstrip().startswith("!"))
                out += self.check_block("python", src, f"{label}[cell {i}]")
                if shell:
                    out += self.check_block("bash", shell, f"{label}[cell {i}]")
            elif kind == "markdown":
                out += [f"{label}[cell {i}]: {p}" for p in self.link_problems(path, src)]
                for lang, body, _ in code_blocks(src):
                    out += self.check_block(lang, body, f"{label}[cell {i}]")
        return out


def readme_pages(site: Path):
    """The repository's own Markdown outside the site (READMEs, docs/ or GLACIER's docs/notes/),
    which the site links to; the historical plans (Plans/) left out."""
    files = subprocess.run(["git", "-C", str(site), "ls-files", "*.md"], capture_output=True,
                           text=True, check=True).stdout.splitlines()
    for f in sorted(files):
        if f.startswith(("website/", "docs/Plans/", "docs/site/", "docs/notes/Plans/")) or "/node_modules/" in f:
            continue
        yield site / f, f


def analysis_pages(analysis: Path):
    """glacier-analysis's own Markdown (its READMEs and AGENTS.md), which the site and js-contrib's
    AGENTS.md point to; labelled glacier-analysis/<path>."""
    files = subprocess.run(["git", "-C", str(analysis), "ls-files", "*.md"], capture_output=True,
                           text=True, check=True).stdout.splitlines()
    for f in sorted(files):
        if "/node_modules/" not in f:
            yield analysis / f, f"glacier-analysis/{f}"


def pages(site: Path):
    m = re.search(r"^docs_dir:\s*(\S+)", (site / "mkdocs.yml").read_text(), re.M)
    web = site / (m.group(1) if m else "website")
    for p in sorted(web.rglob("*.md")):
        if "_tools" not in p.parts:
            yield p, p.relative_to(web).as_posix()
    cfg = (site / "mkdocs.yml").read_text()
    for src_dir in re.findall(r"notebook_dirs:\s*\n((?:\s+[\w/.-]+:\s*[\w/.-]+\n)+)", cfg):
        for line in src_dir.splitlines():
            if ":" in line:
                d = line.split(":")[0].strip()
                for nb in sorted((site / d).glob("*.ipynb")):
                    yield nb, nb.relative_to(site).as_posix()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True, type=Path,
                    help="a glacier checkout (GLACIER's site), or a js-contrib checkout (up to v1.9)")
    ap.add_argument("--analysis", required=True, type=Path, help="glacier-analysis checkout")
    ap.add_argument("--tree", type=Path, default=None,
                    help="X-SCAPE tree with a build (XSCAPE, JETSCAPE_BUILD for the scripts' --help)")
    ap.add_argument("--page", action="append", default=[], help="only these pages (repeatable)")
    ap.add_argument("--readmes", action="store_true",
                    help="also js-contrib's READMEs and docs/ (the Markdown the site links to), and "
                         "glacier-analysis's Markdown (its READMEs, AGENTS.md)")
    ap.add_argument("--extra-repo", action="append", default=[], type=Path,
                    help="another checkout whose paths the READMEs name (e.g. FNO4d; repeatable)")
    ap.add_argument("--json", type=Path, default=None, help="write the report as JSON")
    a = ap.parse_args(argv)
    chk = Checker(a.site, a.analysis, a.tree, a.extra_repo)
    report = {}
    todo = list(pages(a.site)) + (list(readme_pages(a.site)) + list(analysis_pages(a.analysis))
                                  if a.readmes else [])
    for path, label in todo:
        if a.page and label not in a.page:
            continue
        probs = chk.check_notebook(path, label) if path.suffix == ".ipynb" else \
            chk.check_text(label, path.read_text(), path)
        if probs:
            report[label] = sorted(set(probs), key=probs.index)
    n = sum(len(v) for v in report.values())
    for label, probs in report.items():
        print(f"== {label} ({len(probs)})")
        for p in probs:
            print("  ", p)
    print(f"{n} findings on {len(report)} pages" if n else "no findings")
    if a.json:
        a.json.write_text(json.dumps(report, indent=1) + "\n")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
