"""
tests/test_jobs.py

The campaign runner pyglacier.jobs (GLACIER step 4(d)), which replaced the bash of
example/prod_AuAu_0_10/run_jobs.sh in v1.9:
- parity: v1.8's run_jobs.sh (frozen in fixtures/) and the new one, with a stub driver, over a
  matrix of options: the same driver calls, files, messages and exit codes (only the usage
  text differs, and is left out);
- run_commands: P at a time, in order, the stagger, Ctrl-C;
- --dry-run writes nothing; the wrappers keep what launchers check in an image;
- the launchers' --dry-run (launch_2gpu.sh, slurm_prod_array.sh) prints their commands and
  creates nothing.
"""

from __future__ import annotations

import ast
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
from pyglacier import paths  # noqa: E402
EXAMPLE = ROOT / "production"
UTILS = paths.utils_dir()      # js-contrib's utils/ (in a glacier checkout: its X-SCAPE's js-contrib)
OLD = Path(__file__).parent / "fixtures" / "run_jobs_v1_8.sh"
NEW = EXAMPLE / "prod_hydro" / "run_jobs.sh"
COMMON = EXAMPLE / "common" / "run_jobs.sh"
needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

STUB = r'''#!/usr/bin/env python3
"""Stands in for a production driver: records its arguments, writes a .json per its options."""
import argparse, json, os, sys, time
p = argparse.ArgumentParser()
p.add_argument("--events", type=int); p.add_argument("--seed", type=int)
p.add_argument("--campaign"); p.add_argument("--index", type=int, default=1)
p.add_argument("--outdir"); p.add_argument("--out")
p.add_argument("--fail-index", type=int); p.add_argument("--partial-index", type=int)
p.add_argument("--particlize", action="store_true"); p.add_argument("--cut", type=int, default=0)
p.add_argument("--sleep", type=float, default=0)
a, extra = p.parse_known_args()
name = a.out[:-3]
with open(os.path.join(a.outdir, "calls.txt"), "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
print("stub job", name, "seed", a.seed)
time.sleep(a.sleep)
if a.fail_index == a.index:
    sys.exit(3)
d = {"events_written": a.events - (1 if a.partial_index == a.index else 0)}
if a.particlize:
    d["particlize_events_written"] = a.events
if a.cut:
    d["events_cut_at_max_ntau"] = a.cut
json.dump(d, open(os.path.join(a.outdir, name + ".json"), "w"))
'''

# (name, environment, runs); OUT is the run's output directory
CASES = [
    ("seeds_and_resume", {}, [["3", "5", "1", "OUT"], ["3", "5", "1", "OUT"]]),
    ("campaign_parallel", {}, [["-j", "2", "3", "5", "0", "OUT", "--campaign", "c1", "--grid", "g.yaml"]]),
    ("campaign_first_and_failure", {}, [["--campaign", "c2", "4", "5", "0", "OUT", "--fail-index", "2"]]),
    ("seed_campaign", {}, [["-j2", "2", "5", "7", "OUT", "--campaign", "x"],
                           ["2", "5", "7", "OUT", "--campaign=x"]]),
    ("default_campaign_resumed", {}, [["2", "5", "0", "OUT"], ["3", "5", "0", "OUT"]]),
    ("partial_and_particlize", {}, [["3", "5", "1", "OUT", "--partial-index", "2", "--particlize"],
                                    ["3", "5", "1", "OUT"]]),
    ("max_ntau_note", {}, [["2", "5", "1", "OUT", "--cut", "2"]]),
    ("tag_prefix", {"TAG_PREFIX": "PbPb_0_30_seed"}, [["-j", "2", "2", "4", "1", "OUT", "--campaign", "z"]]),
    ("default_outdir", {}, [["2", "5", "1", "--grid", "g.yaml"]]),
    ("registry", {}, [["1", "5", "0", "OUT", "--seed-registry", "none"],
                      ["1", "5", "0", "OUT2", "--seed-registry", "/proc/nope/x.tsv"]]),
    ("refusals", {}, [["--campaign", "a", "1", "5", "0", "OUT", "--campaign", "b"],
                      ["1", "5", "0", "OUT", "--seed", "3"], ["1", "5", "0", "OUT", "--index=2"],
                      ["1", "5", "0", "OUT", "--outdir", "x"], ["-j", "0", "1", "5", "1"],
                      ["--stagger", "1.5", "1", "5", "1"], ["--campaign", "a b", "1", "5", "0", "OUT"],
                      ["--campaign", "a", "1", "5", "0", "OUT"], ["--campaign", "b", "1", "5", "0", "OUT"]]),
    ("bad_prefix", {"TAG_PREFIX": "PbPb_0_30"}, [["1", "5", "1", "OUT"]]),
]
_TS = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d|\d{8}-\d{6}")


def _runner(script, tmp, env, args):
    stub = tmp / "stub.py"
    if not stub.exists():
        stub.write_text(STUB)
    # MANIFEST=off: the parity with v1.8 is about the runner; campaign.env (GLACIER 1.2.0) is
    # new and has its own tests below
    e = dict(os.environ, PROD_SCRIPT=str(stub), PROD_OUTDIR=str(tmp / "default_out"),
             PYTHIA8DATA="unused", MANIFEST="off",
             PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"])
    e.update(env)
    args = [str(tmp / a) if a in ("OUT", "OUT2") else a for a in args]
    return subprocess.run(["bash", str(script), *args], capture_output=True, text=True, env=e, cwd=tmp)


def _state(tmp, r, ordered):
    norm = lambda s: _TS.sub("<T>", s.replace(str(tmp), "<TMP>"))
    files = {_TS.sub("<T>", str(p.relative_to(tmp))): norm(p.read_text())
             for p in sorted(tmp.rglob("*")) if p.is_file() and p.name not in ("calls.txt", "stub.py")}
    calls = sorted(norm(ln) for p in tmp.rglob("calls.txt") for ln in p.read_text().splitlines())
    out = norm(r.stdout).splitlines()
    return {"rc": r.returncode, "stdout": out if ordered else sorted(out),
            "stderr": norm(r.stderr).splitlines(), "files": files, "calls": calls}


@needs_bash
@pytest.mark.parametrize("name,env,runs", CASES, ids=[c[0] for c in CASES])
def test_runner_is_v1_8_run_jobs(tmp_path, name, env, runs):
    ordered = not any(a and (a[0].startswith("-j")) for a in runs)
    got = {}
    for which, script in (("old", OLD), ("new", NEW)):
        tmp = tmp_path / which
        tmp.mkdir()
        got[which] = [_state(tmp, _runner(script, tmp, env, list(a)), ordered) for a in runs]
    for i, (a, b) in enumerate(zip(got["old"], got["new"])):
        assert a == b, (name, i, {k: (a[k], b[k]) for k in a if a[k] != b[k]})


@needs_bash
def test_dry_run_writes_nothing(tmp_path):
    r = _runner(NEW, tmp_path, {}, ["--dry-run", "-j", "2", "2", "5", "0", "OUT", "--campaign", "c"])
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert [ln.split(":")[0] for ln in lines] == ["job 0001 (to run)", "job 0002 (to run)"]
    assert "--events 5 --seed 0 --campaign c --index 2 --outdir" in lines[1]
    assert lines[1].endswith(f"{tmp_path}/OUT/AuAu_0_10_c_0002.log 2>&1")
    assert not (tmp_path / "OUT").exists() and not (tmp_path / "calls.txt").exists()


def _env_lines(path):
    return dict(ln.split("=", 1) for ln in path.read_text().splitlines())


@needs_bash
def test_campaign_env_written_and_checked(tmp_path):
    (tmp_path / "tune.xml").write_text("<jetscape/>\n")
    on = {"MANIFEST": "check"}
    args = ["2", "5", "1", "OUT", "--user-xml", "tune.xml", "--grid", "g.yaml"]
    r = _runner(NEW, tmp_path, on, args)
    assert r.returncode == 0, r.stderr
    mf = tmp_path / "OUT" / "campaign.env"
    d = _env_lines(mf)
    assert d["EVENTS"] == "5" and d["SEED_MODE"] == "fixed" and d["TAG_PREFIX"] == "AuAu_0_10_seed"
    assert d["DRIVER_ARGS"].count(str((tmp_path / "tune.xml").resolve())) == 1
    files = [ln.split("=", 1)[1] for ln in mf.read_text().splitlines() if ln.startswith("FILE_SHA256=")]
    assert len(files) == 2 and files[1] == "'g.yaml missing'" and "INFO_WRITTEN" in d
    assert re.fullmatch(r"'\S+/tune\.xml [0-9a-f]{16}'", files[0])
    first = mf.read_text()
    # the same settings, more jobs, another -j and the XML by its absolute path: a match
    r = _runner(NEW, tmp_path, on, ["-j", "2", "3", "5", "1", "OUT", "--user-xml",
                                    str(tmp_path / "tune.xml"), "--grid", "g.yaml"])
    assert r.returncode == 0 and "settings match" in r.stdout, r.stderr
    assert mf.read_text() == first                              # written once
    # another option: refused, no job started
    calls = (tmp_path / "OUT" / "calls.txt").read_text()
    r = _runner(NEW, tmp_path, on, args + ["--particlize"])
    assert r.returncode == 1 and "one campaign, one set of settings" in r.stderr
    assert "> DRIVER_ARGS=" in r.stderr and (tmp_path / "OUT" / "calls.txt").read_text() == calls
    # the dry run reports it and goes on
    r = _runner(NEW, tmp_path, on, ["--dry-run"] + args + ["--particlize"])
    assert r.returncode == 0 and "a real run would stop here" in r.stderr
    # the tune changed: refused; MANIFEST=warn runs anyway
    (tmp_path / "tune.xml").write_text("<jetscape><nEvents>3</nEvents></jetscape>\n")
    r = _runner(NEW, tmp_path, on, args)
    assert r.returncode == 1 and "FILE_SHA256" in r.stderr
    r = _runner(NEW, tmp_path, {"MANIFEST": "warn"}, args)
    assert r.returncode == 0 and "running anyway" in r.stderr
    assert mf.read_text() == first


@needs_bash
def test_campaign_env_off_and_bad_mode(tmp_path):
    r = _runner(NEW, tmp_path, {"MANIFEST": "off"}, ["1", "5", "1", "OUT"])
    assert r.returncode == 0 and not (tmp_path / "OUT" / "campaign.env").exists()
    r = _runner(NEW, tmp_path, {"MANIFEST": "maybe"}, ["1", "5", "1", "OUT"])
    assert r.returncode == 2 and "check, warn or off" in r.stderr


def _calls_in(d):
    import json
    p = d / "calls.txt"
    return [json.loads(ln) for ln in p.read_text().splitlines()] if p.exists() else []


@needs_bash
def test_like_repeats_a_pilot(tmp_path):
    (tmp_path / "tune.xml").write_text("<jetscape/>\n")
    on = {"MANIFEST": "check"}
    r = _runner(NEW, tmp_path, on, ["2", "5", "1", "OUT", "--user-xml", "tune.xml", "--grid", "g.yaml"])
    assert r.returncode == 0, r.stderr
    like = str(tmp_path / "OUT" / "campaign.env")
    # fixed seeds: FIRST_SEED needed
    r = _runner(NEW, tmp_path, on, ["--like", like, "3", "OUT2"])
    assert r.returncode == 2 and "give FIRST_SEED" in r.stderr
    # a new range with the same settings, from another folder
    sub = tmp_path / "elsewhere"
    sub.mkdir()
    r = _runner(NEW, sub, on, ["-j", "2", "--like", like, "3", "10", str(tmp_path / "OUT2")])
    assert r.returncode == 0, r.stderr
    assert "the same settings" in r.stdout
    calls = _calls_in(tmp_path / "OUT2")
    assert sorted(c[c.index("--seed") + 1] for c in calls) == ["10", "11", "12"]
    assert all(c[c.index("--events") + 1] == "5" for c in calls)
    tune = str((tmp_path / "tune.xml").resolve())
    assert all(c[c.index("--user-xml") + 1] == tune and "--grid" in c for c in calls)
    assert (tmp_path / "OUT2" / "campaign.env").is_file()
    # no driver options of its own; a changed input file or build is refused
    r = _runner(NEW, sub, on, ["--like", like, "1", "20", str(tmp_path / "OUT3"), "--particlize"])
    assert r.returncode == 2 and "come from the file" in r.stderr
    (tmp_path / "tune.xml").write_text("<jetscape><x/></jetscape>\n")
    r = _runner(NEW, sub, on, ["--like", like, "1", "20", str(tmp_path / "OUT3")])
    assert r.returncode == 2 and "checksum differs" in r.stderr
    (tmp_path / "tune.xml").write_text("<jetscape/>\n")
    other = tmp_path / "other.env"
    other.write_text(re.sub(r"IMAGE_BUILD=.*", "IMAGE_BUILD='glacier 9.9.9'", Path(like).read_text()))
    r = _runner(NEW, sub, on, ["--like", str(other), "1", "20", str(tmp_path / "OUT3")])
    assert r.returncode == 1 and "IMAGE_BUILD" in r.stderr
    r = _runner(NEW, sub, {"MANIFEST": "warn"}, ["--like", str(other), "1", "20", str(tmp_path / "OUT3")])
    assert r.returncode == 0, r.stderr


@needs_bash
def test_like_drawn_seeds_and_the_registry_note(tmp_path):
    on = {"MANIFEST": "check"}
    r = _runner(NEW, tmp_path, on, ["2", "5", "0", str(tmp_path / "A" / "pilot")])
    assert r.returncode == 0, r.stderr
    like = str(tmp_path / "A" / "pilot" / "campaign.env")
    r = _runner(NEW, tmp_path, on, ["--like", like, "2", "7", str(tmp_path / "A" / "x")])
    assert r.returncode == 2 and "drew its seeds" in r.stderr
    r = _runner(NEW, tmp_path, on, ["--like", like, "2", str(tmp_path / "A" / "main")])
    assert r.returncode == 0 and "seeds can repeat" not in r.stderr, r.stderr
    r = _runner(NEW, tmp_path, on, ["--like", like, "1", str(tmp_path / "B" / "main")])
    assert r.returncode == 0 and "seeds can repeat" in r.stderr


def test_manifest_compares_input_files_by_checksum():
    sys.path.insert(0, str(ROOT / "python"))
    from pyglacier import jobs
    a = ("DRIVER=prod_jet/run_prod_jet.py\nEVENTS=10\n"
         "DRIVER_ARGS='--user-xml /opt/glacier/production/config/X.xml --reuse 4'\n"
         "FILE_SHA256='/opt/glacier/production/config/X.xml 0123456789abcdef'\n"
         "IMAGE_BUILD='glacier 1.2.0'\nINFO_OUTDIR=/a\n")
    b = a.replace("/opt/glacier", "/home/u/glacier").replace("INFO_OUTDIR=/a", "INFO_OUTDIR=/b")
    assert jobs.manifest_diff(a, b) == []
    c = b.replace("0123456789abcdef", "fedcba9876543210")
    assert any("FILE_SHA256" in ln for ln in jobs.manifest_diff(a, c))
    assert jobs.manifest_diff(a, a.replace("--reuse 4", "--reuse 2"))


def test_run_commands_parallel_order_and_stagger(tmp_path):
    from pyglacier import jobs
    cmds = [jobs.Command([sys.executable, "-c", f"import time; time.sleep({d})"], str(tmp_path / f"{i}.log"))
            for i, d in enumerate((2.0, 0.1, 0.1, 0.1))]
    starts, ends = [], []
    t0 = time.time()
    codes = jobs.run_commands(cmds, 2, stagger=0.3, poll=0.05,
                              on_start=lambda i, c: starts.append((i, time.time() - t0)),
                              on_done=lambda i, c, rc: ends.append(i))
    assert codes == [0, 0, 0, 0] and [i for i, _ in starts] == [0, 1, 2, 3]
    assert starts[1][1] >= 0.3 and starts[2][1] < 1.5          # stagger in the first round only,
    assert starts[3][1] < 1.9                                    # then as slots free up (job 0 still runs)
    assert ends[0] == 1 and ends[-1] == 0                        # in the order they finish
    bad = jobs.Command([sys.executable, "-c", "import sys; print('x'); sys.exit(4)"], str(tmp_path / "b.log"))
    assert jobs.run_commands([bad], 1, poll=0.05) == [4] and (tmp_path / "b.log").read_text() == "x\n"


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_run_commands_interrupt_stops_the_jobs(tmp_path):
    from pyglacier import jobs
    cmds = [jobs.Command([sys.executable, "-c", "import time; time.sleep(30)"], str(tmp_path / f"{i}.log"))
            for i in range(3)]
    noted = []
    before = signal.signal(signal.SIGINT, signal.default_int_handler)   # (the gate may ignore it)
    try:
        t0 = time.time()
        signal.signal(signal.SIGALRM, lambda *a: os.kill(os.getpid(), signal.SIGINT))
        signal.setitimer(signal.ITIMER_REAL, 0.5)
        with pytest.raises(jobs.Interrupted):
            jobs.run_commands(cmds, 2, poll=0.05, interrupted_note=noted.append)
        assert noted == [2] and time.time() - t0 < 10            # two were running, both stopped
        assert signal.getsignal(signal.SIGINT) is signal.default_int_handler   # restored
        # ignored at the start (nohup, a background job): stays ignored, as with bash's trap
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        quick = jobs.Command([sys.executable, "-c", "pass"], str(tmp_path / "q.log"))
        assert jobs.run_commands([quick], 1, poll=0.05) == [0]
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)


def test_runner_is_standard_library_only():
    tree = ast.parse((ROOT / "python" / "pyglacier" / "jobs.py").read_text())
    top = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)} | \
          {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 0}
    # "version": pyglacier/version.py imported alone when run as a file (campaign.env's
    # GLACIER version); it is standard library only too
    assert top - {"__future__", "pyglacier", "version"} <= set(sys.stdlib_module_names)
    vtree = ast.parse((ROOT / "python" / "pyglacier" / "version.py").read_text())
    vtop = {n.names[0].name.split(".")[0] for n in ast.walk(vtree) if isinstance(n, ast.Import)} | \
           {n.module.split(".")[0] for n in ast.walk(vtree) if isinstance(n, ast.ImportFrom) and n.level == 0}
    assert vtop - {"__future__"} <= set(sys.stdlib_module_names)
    # pyglacier (paths) only when imported as the package, never when run as a file
    assert "if __package__:\n        from pyglacier import paths" in (ROOT / "python" / "pyglacier" / "jobs.py").read_text()


def test_wrappers_keep_what_launchers_check():
    # the runner is production/common/run_jobs.sh (1.1.0); every folder's run_jobs.sh runs it
    base = COMMON.read_text()
    assert "pyglacier/jobs.py" in base and "--stagger)" in base and "TAG_PREFIX:-" in base
    for d in ("prod_hydro", "prod_jet", "prod_isr"):
        w = (EXAMPLE / d / "run_jobs.sh").read_text()
        assert "TAG_PREFIX:-" in w and '"$HERE/../common/run_jobs.sh"' in w


@needs_bash
def test_hydro_runner_keeps_the_callers_driver(tmp_path):
    """prod_hydro/run_jobs.sh with PROD_SCRIPT and TAG_PREFIX of another folder (as
    glacier-analysis's run_bulk.sh calls it): the caller's driver and prefix."""
    r = _runner(NEW, tmp_path, {"TAG_PREFIX": "bulk_seed"}, ["--dry-run", "1", "2", "5", "OUT"])
    assert r.returncode == 0, r.stderr
    assert str(tmp_path / "stub.py") in r.stdout and "bulk_seed0005" in r.stdout, r.stdout


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None,
                    reason="the launchers run on Linux (docker, realpath -m, numfmt)")
def test_launch_2gpu_dry_run(tmp_path):
    env = dict(os.environ, WORKDIR=str(tmp_path / "work"), IMAGE="img:tag",
               PATH="/usr/bin:/bin")                             # no docker needed
    r = subprocess.run(["bash", str(UTILS / "launch_2gpu.sh"), "--dry-run", "--min-free", "0", "5", "3", "1",
                        "/work/t", "--campaign", "c"], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    runs = [ln for ln in r.stdout.splitlines() if ln.startswith("docker run -d")]
    assert len(runs) == 2 and "./run_jobs.sh -j 10 --mps --stagger 12 3 3 1 /work/t/gpu0 --campaign c" in runs[0]
    assert "2 3 4 /work/t/gpu1" in runs[1]                       # GPU1: the second half of the seeds
    assert "python run_prod_jet.py --events 1" in r.stdout        # the LBT cache job it would run
    assert not (tmp_path / "work").exists()
    r = subprocess.run(["bash", str(UTILS / "launch_2gpu_oo.sh"), "--dry-run", "--min-free", "0", "4", "60"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "prod_isr" in r.stdout and "--stagger" not in r.stdout, r.stdout


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_dry_run(tmp_path):
    env = dict(os.environ, WORK=str(tmp_path / "w"), SIF=str(tmp_path / "missing.sif"), SLURM_CPUS_PER_TASK="20",
               SEED_MODE="ranges", SLURM_ARRAY_TASK_ID="2", PATH="/usr/bin:/bin")
    r = subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh"), "--dry-run"], capture_output=True,
                       text=True, env=env)
    assert r.returncode == 0, r.stderr
    cmd = [ln for ln in r.stdout.splitlines() if " exec --nv " in ln]
    assert len(cmd) == 1 and "./run_jobs.sh -j 10 --stagger 12 --campaign AuAu_0_10_jet_t002 40 45 81" in cmd[0]
    assert not (tmp_path / "w").exists()


def _slurm(tmp_path, env, args=()):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("SLURM_")},
           "WORK": str(tmp_path / "w"), "SIF": str(tmp_path / "missing.sif"), "SLURM_CPUS_PER_TASK": "20",
           "PATH": "/usr/bin:/bin", **env}
    return subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh"), "--dry-run", *args], capture_output=True,
                          text=True, env=env)


def _container_cmd(r):
    cmd = [ln for ln in r.stdout.splitlines() if " exec " in ln and "run_jobs.sh" in ln]
    assert len(cmd) == 1, r.stdout + r.stderr
    return cmd[0]


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_drivers(tmp_path):
    """1.2.0: DRIVER= picks the driver (run_jobs.sh --driver), XML=/GRID= a config file by name,
    the driver's options after --, the old PROD= names still work."""
    r = _slurm(tmp_path, {"DRIVER": "jet", "XML": "PbPb_0_10_jet.xml", "GRID": "grid_PbPb.yaml"},
               ["--", "--reuse", "10"])
    assert r.returncode == 0, r.stderr
    c = _container_cmd(r)
    assert " exec --nv " in c and "./run_jobs.sh -j 10 --driver jet --stagger 12" in c
    assert "--campaign PbPb_0_10_jet_t000 40 40 0 /work/PbPb_0_10_jet/t000" in c
    assert "--user-xml /opt/glacier/production/config/PbPb_0_10_jet.xml" in c and "--reuse 10" in c
    assert "LBT_TABLE_CACHE=/work/lbt_cache" in c
    # vacuum: no GPU, one job per CPU, no LBT cache, no --nv
    r = _slurm(tmp_path, {"DRIVER": "vacuum", "XML": "pp19_200.xml", "SLURM_CPUS_PER_TASK": "8"})
    c = _container_cmd(r)
    assert " --nv " not in c and "-j 8 --driver vacuum" in c and "LBT_TABLE_CACHE" not in c
    # the folder's own drivers run without --driver; PROD=oo is DRIVER=isr
    c = _container_cmd(_slurm(tmp_path, {"PROD": "oo"}))
    assert "--pwd /opt/glacier/production/prod_isr" in c and "--driver" not in c and " 40 60 0 " in c
    assert _slurm(tmp_path, {"PROD": "oo", "DRIVER": "jet"}).returncode == 1
    c = _container_cmd(_slurm(tmp_path, {"DRIVER": "hydro"}))
    assert "--pwd /opt/glacier/production/prod_hydro" in c and "--campaign AuAu_0_10_t000 40 25 0" in c
    # the old EXTRA_ARGS and the options after -- go to the driver in that order
    c = _container_cmd(_slurm(tmp_path, {"EXTRA_ARGS": "--write-particlize both"}, ["--", "--parton-ymax", "0.6"]))
    assert c.endswith("--write-particlize both --parton-ymax 0.6 ")
    assert not (tmp_path / "w").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_checks(tmp_path):
    """Refused before anything is submitted: events per job against the reuse, --pthat-bins with
    --reuse, XML= with --user-xml, --xml-set for a driver without it, unknown settings."""
    r = _slurm(tmp_path, {}, ["--", "--pthat-bins", "10-20,20-30", "--jets-per-bin", "5"])   # 45 % 10
    assert r.returncode == 1 and "not a multiple of 10" in r.stderr
    r = _slurm(tmp_path, {"EVENTS": "40"}, ["--", "--pthat-bins", "10-20,20-30", "--reuse", "2"])
    assert r.returncode == 1 and "sets --reuse itself" in r.stderr
    r = _slurm(tmp_path, {"DRIVER": "jet", "EVENTS": "30"}, ["--", "--reuse", "4"])
    assert r.returncode == 1 and "multiple of 4" in r.stderr
    r = _slurm(tmp_path, {"XML": "PbPb_0_10_jet.xml"}, ["--", "--user-xml", "x.xml"])
    assert r.returncode == 1 and "give one" in r.stderr
    r = _slurm(tmp_path, {"DRIVER": "vacuum", "XML_SET": "a/b=1"})
    assert r.returncode == 1 and "no --xml-set" in r.stderr
    r = _slurm(tmp_path, {}, ["NOPE=1"])
    assert r.returncode == 1 and "unknown setting" in r.stderr
    r = _slurm(tmp_path, {"HADRONIZE": "1"})
    assert r.returncode == 1 and "--write-particlize" in r.stderr
    # warnings only: a PP19 file belongs to vacuum, Pb+Pb wants its grid
    r = _slurm(tmp_path, {"DRIVER": "vacuum", "XML": "PbPb_0_10_jet.xml"})
    assert r.returncode == 0 and "PP19" in r.stderr
    r = _slurm(tmp_path, {"XML": "PbPb_0_10_jet.xml"})
    assert r.returncode == 0 and "grid_PbPb.yaml" in r.stderr


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_settings_and_files(tmp_path):
    """NAME=VALUE arguments, XML_SET, a file of this machine bound read-only, PRESET from
    prod_presets.json, HADRONIZE=1's stage-2 submission."""
    xml = tmp_path / "xml" / "mine.xml"
    xml.parent.mkdir()
    xml.write_text("<jetscape/>")
    r = _slurm(tmp_path, {}, ["DRIVER=jet", f"XML={xml}", "XML_SET=Eloss/Matter/Q0=1.5;Eloss/Lbt/alphas=0.28",
                              "EVENTS=20"])
    c = _container_cmd(r)
    assert f"{xml.parent}:/glacier_in/0:ro" in c and "--user-xml /glacier_in/0/mine.xml" in c
    assert "--xml-set Eloss/Matter/Q0=1.5 --xml-set Eloss/Lbt/alphas=0.28" in c
    assert "--campaign mine_jet_t000 40 20 0" in c
    # a bare name is the image's config/ file, also when a file of that name is here: warned
    (tmp_path / "PbPb_0_10_jet.xml").write_text("<jetscape/>")
    r = subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh"), "--dry-run", "XML=PbPb_0_10_jet.xml"],
                       capture_output=True, text=True, cwd=tmp_path,
                       env={**os.environ, "WORK": str(tmp_path / "w"), "SIF": "x", "SLURM_CPUS_PER_TASK": "20"})
    assert r.returncode == 0 and "XML=./PbPb_0_10_jet.xml" in r.stderr, r.stderr
    assert "--user-xml /opt/glacier/production/config/PbPb_0_10_jet.xml" in r.stdout
    r = subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh"), "--dry-run", "XML=./PbPb_0_10_jet.xml"],
                       capture_output=True, text=True, cwd=tmp_path,
                       env={**os.environ, "WORK": str(tmp_path / "w"), "SIF": "x", "SLURM_CPUS_PER_TASK": "20"})
    assert "bare name" not in r.stderr and "--user-xml /glacier_in/0/PbPb_0_10_jet.xml" in r.stdout
    r = _slurm(tmp_path, {"PRESET": "pbpb_zjet", "P": "3"})
    c = _container_cmd(r)
    assert "TAG_PREFIX=PbPb_0_30_seed" in c and "--user-xml /opt/glacier/production/config/PbPb_0_30_ZJet.xml" in c
    assert "--campaign pbpb_zjet_t000 40 96 0" in c and "--jets-per-bin 4" in c
    r = _slurm(tmp_path, {"HADRONIZE": "1", "HAD_SBATCH": "-p cpu"}, ["--", "--write-particlize", "both"])
    assert r.returncode == 0, r.stderr
    assert "--dependency=aftercorr:" in r.stdout and "-p cpu" in r.stdout and "slurm_hadronize.sh" in r.stdout
    assert not (tmp_path / "w").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_omp_threads(tmp_path):
    """OMP_NUM_THREADS: the task's CPUs shared equally between the P jobs, unless OMP_THREADS sets it
    (more than the share is a note, fewer than 2 a warning, not a number an error)."""
    c = _container_cmd(_slurm(tmp_path, {"SLURM_CPUS_PER_TASK": "24"}))
    assert "OMP_NUM_THREADS=2\\," in c
    r = _slurm(tmp_path, {"SLURM_CPUS_PER_TASK": "24", "OMP_THREADS": "3"})
    assert "OMP_NUM_THREADS=3\\," in _container_cmd(r) and "30 on 24 CPUs" in r.stderr
    r = _slurm(tmp_path, {"OMP_THREADS": "1"})
    assert "OMP_NUM_THREADS=1\\," in _container_cmd(r) and "at least 2" in r.stderr
    assert _slurm(tmp_path, {"OMP_THREADS": "x"}).returncode == 1


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_modules_and_work(tmp_path):
    """MODULES= loads apptainer in the job's shell (here a stand-in module system, found through
    MODULESHOME); a failed load stops with the module system's message; WORK without $SCRATCH warns."""
    mods = tmp_path / "mods"
    (mods / "init").mkdir(parents=True)
    (mods / "apptainer" / "bin").mkdir(parents=True)
    app = mods / "apptainer" / "bin" / "apptainer"
    app.write_text("#!/bin/sh\nexit 0\n")
    app.chmod(0o755)
    (mods / "init" / "bash").write_text(
        'module() { [ "$1" = load ] || return 1; shift; for m in "$@"; do\n'
        f'  [ -d "{mods}/$m/bin" ] || {{ echo "unknown module $m" >&2; return 1; }}\n'
        f'  PATH="{mods}/$m/bin:$PATH"; done; }}\n')
    r = _slurm(tmp_path, {"MODULES": "apptainer", "MODULESHOME": str(mods)})
    assert r.returncode == 0, r.stderr
    assert f"modules: apptainer ({app})" in r.stdout and _container_cmd(r).startswith(str(app))
    r = _slurm(tmp_path, {"MODULES": "tacc-apptainer", "MODULESHOME": str(mods)})
    assert r.returncode == 1 and "unknown module tacc-apptainer" in r.stderr and "failed" in r.stderr
    r = _slurm(tmp_path, {"MODULES": "apptainer"})                     # no module command at all
    assert r.returncode == 1 and "no module command" in r.stderr
    env = {k: v for k, v in os.environ.items() if k not in ("WORK", "SCRATCH") and not k.startswith("SLURM_")}
    r = subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh"), "--dry-run"], capture_output=True, text=True,
                       env={**env, "HOME": str(tmp_path), "SIF": "x", "SLURM_CPUS_PER_TASK": "20"})
    assert r.returncode == 0 and "set WORK to your scratch space" in r.stderr


APPTAINER_STUB = r"""#!/bin/bash
# a stand-in for apptainer: build --sandbox makes the folder; exec runs sh/test natively (the
# image's production/ is the checkout's, EXAMPLE=), logs everything else and succeeds.
# CONVERT=1 prints Apptainer's message of a site that converts a SIF file on every exec.
if [ "$1" = build ]; then mkdir -p "$3"; echo "unpack $4" >> "$LOG"; exit 0; fi
shift; pwd=.
while [[ $1 == --* ]]; do case $1 in --nv) shift ;; --pwd) pwd=$2; shift 2 ;; *) shift 2 ;; esac; done
img=$1; shift
[ -d "$img" ] && kind=sandbox || kind=sif
[ "$kind" = sif ] && [ "${CONVERT:-0}" = 1 ] && echo "INFO:    Converting SIF file to temporary sandbox..." >&2
echo "exec $kind $1 tmp=$APPTAINER_TMPDIR" >> "$LOG"
case $1 in sh|test) cd "$pwd" 2>/dev/null; exec "$@" ;; esac
exit 0
"""


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="needs bash, df -P")
@pytest.mark.parametrize("convert,unpack,want", [("0", "auto", 0), ("1", "auto", 1), ("1", "1", 1), ("1", "0", 0),
                                                 ("0", "1", 1)])
def test_slurm_unpack(tmp_path, convert, unpack, want):
    """Apptainer's temporary folder is node-local (NODE_TMP) and removed at the end; the image is
    unpacked once per task where the site converts the SIF on every exec (UNPACK=auto), or with
    UNPACK=1, and every later exec runs the unpacked copy."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "apptainer").write_text(APPTAINER_STUB)
    (bin_ / "apptainer").chmod(0o755)
    sif = tmp_path / "img.sif"
    sif.write_text("x")
    log, node = tmp_path / "log", tmp_path / "node"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SLURM_", "APPTAINER_"))}
    env.update(PATH=f"{bin_}:/usr/bin:/bin", LOG=str(log), CONVERT=convert, UNPACK=unpack, SIF=str(sif),
               WORK=str(tmp_path / "w"), NODE_TMP=str(node), EXAMPLE=str(EXAMPLE), SLURM_CPUS_PER_TASK="4",
               DRIVER="vacuum", NJOBS="1", EVENTS="10", SEED_MODE="ranges", SLURM_JOB_ID="7", MANIFEST="off")
    r = subprocess.run(["bash", str(UTILS / "slurm_prod_array.sh")], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = log.read_text().splitlines()
    assert sum(ln.startswith("unpack") for ln in lines) == want, lines
    runs = [ln for ln in lines if " ./run_jobs.sh " in ln or ln.split()[2:3] == ["./run_jobs.sh"]]
    assert len(runs) == 1 and runs[0].startswith("exec sandbox" if want else "exec sif"), lines
    assert all(f"tmp={node}/glacier-apptainer.7.0" in ln for ln in lines if ln.startswith("exec")), lines
    assert ("the image unpacked there" in r.stdout) == bool(want)
    assert list(node.iterdir()) == []                                # removed at the end


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_slurm_hadronize_dry_run(tmp_path):
    """Stage 2 takes the driver (and the binds and --hadronize-xml) from the campaign's campaign.env."""
    camp = tmp_path / "w" / "c1"
    (camp / "t000").mkdir(parents=True)
    (camp / "campaign.env").write_text("DRIVER=isr\nINFO_IN_BINDS=/x:/glacier_in/0:ro\n"
                                       "INFO_HADRONIZE_XML=/glacier_in/0/had.xml\n")
    env = dict(os.environ, WORK=str(tmp_path / "w"), SIF=str(tmp_path / "missing.sif"), CAMPAIGN="c1",
               SLURM_CPUS_PER_TASK="4", PATH="/usr/bin:/bin")
    r = subprocess.run(["bash", str(UTILS / "slurm_hadronize.sh"), "--dry-run"], capture_output=True, text=True,
                       env=env)
    assert r.returncode == 0, r.stderr
    assert "--tags bulk_bg --oversample 100 --hadronize-xml /glacier_in/0/had.xml" in r.stdout
    assert "/x:/glacier_in/0:ro" in r.stdout and "/work/c1/t000 -j 4" in r.stdout
    r = subprocess.run(["bash", str(UTILS / "slurm_hadronize.sh"), "--dry-run", "DRIVER=jet-wake"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 1 and "the campaign ran isr" in r.stderr


# ── 1.1.0: the default file names follow the job XML's system ─────────────────────────────

CONFIG = EXAMPLE / "config"


@pytest.mark.parametrize("xml,kind,want", [
    ("AuAu_MCGlauber_MUSIC_0_10_jet.xml", "jet", "AuAu_0_10_jet"),      # today's default name
    ("AuAu_MCGlauber_MUSIC_0_10_fast.xml", "", "AuAu_0_10"),
    ("PbPb_0_30_ZJet.xml", "jet", "PbPb_0_30_jet"),
    ("PbPb_0_10_jet.xml", "jet", "PbPb_0_10_jet"),
    ("OO_MCGlauber_MUSIC_isr.xml", "isr", "OO_isr"),                    # today's default name
    ("pp200_isr_rhictune.xml", "isr", "pp_isr"),
    ("AuAu_SIMS_2d_AA22.xml", "jet", None),                             # Trento: no nuclei
])
def test_system_base(xml, kind, want):
    from pyglacier.jobs import system_base
    assert system_base(CONFIG / xml, kind) == want
    assert system_base(CONFIG / "missing.xml", kind) is None


@pytest.mark.parametrize("nucleus,want", [("Ne20", "NeNe_0_10_jet"), ("O", "OO_0_10_jet")])
def test_system_base_of_another_system(tmp_path, nucleus, want):
    """A user's own XML: the nuclei without their mass numbers."""
    from pyglacier.jobs import system_base
    text = (CONFIG / "PbPb_0_10_jet.xml").read_text()
    for tag in ("projectile", "target"):
        assert f"<{tag}>Pb</{tag}>" in text
        text = text.replace(f"<{tag}>Pb</{tag}>", f"<{tag}>{nucleus}</{tag}>")
    (tmp_path / "own.xml").write_text(text)
    assert system_base(tmp_path / "own.xml", "jet") == want


def test_default_prefix(tmp_path):
    from pyglacier.jobs import default_prefix
    jet = str(EXAMPLE / "prod_jet" / "run_prod_jet.py")
    assert default_prefix(jet, [], str(tmp_path)) == "AuAu_0_10_jet_seed"
    xml = str(CONFIG / "PbPb_0_30_ZJet.xml")
    assert default_prefix(jet, ["--user-xml", xml], str(tmp_path)) == "PbPb_0_30_jet_seed"
    assert default_prefix(jet, [f"--user-xml={xml}"], str(tmp_path)) == "PbPb_0_30_jet_seed"
    isr = str(EXAMPLE / "prod_isr" / "run_prod_oo_isr.py")
    assert default_prefix(isr, ["--user-xml", str(CONFIG / "pp200_isr_rhictune.xml")],
                          str(tmp_path)) == "pp_isr_seed"
    single = str(EXAMPLE / "prod_jet" / "run_prod_jet_single.py")
    assert default_prefix(single, ["--user-xml", xml], str(tmp_path)) == "PbPb_0_30_single_jet_seed"
    assert default_prefix(single, ["--user-xml", str(CONFIG / "AuAu_SIMS_2d_AA22.xml")],
                          str(tmp_path)) == "single_jet_seed"             # Trento: no nuclei
    vacuum = str(EXAMPLE / "prod_jet" / "run_prod_vacuum.py")           # p+p, whatever the XML
    assert default_prefix(vacuum, ["--user-xml", xml], str(tmp_path)) == "pp_vacuum_seed"
    wake = str(EXAMPLE / "prod_jet" / "run_prod_wake_2d.py")
    assert default_prefix(wake, [], str(tmp_path)) == "wake_2d_seed"
    # a campaign already in OUTDIR keeps its prefix (made before 1.1.0 with the Au+Au name)
    (tmp_path / "run_jobs.prefix").write_text("AuAu_0_10_jet_seed\n")
    assert default_prefix(jet, ["--user-xml", xml], str(tmp_path)) == "AuAu_0_10_jet_seed"


@needs_bash
def test_jet_runner_names_files_by_the_system(tmp_path):
    """prod_jet/run_jobs.sh with a Pb+Pb XML and no TAG_PREFIX: PbPb_0_30_jet_seed files."""
    stub = tmp_path / "run_prod_jet.py"            # the runner names the prefix by the driver
    stub.write_text(STUB)
    env = {"PROD_SCRIPT": str(stub), "TAG_PREFIX": ""}
    r = _runner(EXAMPLE / "prod_jet" / "run_jobs.sh", tmp_path, env,
                ["--dry-run", "1", "2", "3", "OUT", "--user-xml", str(CONFIG / "PbPb_0_30_ZJet.xml")])
    assert r.returncode == 0, r.stderr
    assert "PbPb_0_30_jet_seed0003" in r.stdout, r.stdout


def test_drivers_exist():
    from pyglacier.jobs import DEFAULT_PREFIX, DRIVERS
    for rel in DRIVERS.values():
        assert (EXAMPLE / rel).is_file(), rel
        assert Path(rel).name in DEFAULT_PREFIX, rel


@needs_bash
@pytest.mark.parametrize("args", [["--driver", "vacuum", "--dry-run", "2", "5", "0"],
                                  ["--dry-run", "2", "5", "0", "--driver=vacuum"]])
def test_driver_option(tmp_path, args):
    """prod_jet/run_jobs.sh --driver vacuum: run_prod_vacuum.py of the same folder, its p+p
    names and prod_jet/out (not the wrapper's PROD_OUTDIR); before or after the numbers."""
    xml = str(CONFIG / "PbPb_0_30_ZJet.xml")
    r = _runner(EXAMPLE / "prod_jet" / "run_jobs.sh", tmp_path, {"TAG_PREFIX": ""},
                [*args, "--user-xml", xml])
    assert r.returncode == 0, r.stderr
    assert str(EXAMPLE / "prod_jet" / "run_prod_vacuum.py") in r.stdout, r.stdout
    assert "pp_vacuum_" in r.stdout and "--driver" not in r.stdout.split("run_prod_vacuum.py", 1)[1]
    assert f"--outdir {EXAMPLE / 'prod_jet' / 'out'}" in r.stdout, r.stdout


@needs_bash
def test_driver_from_the_wrappers_tree(tmp_path):
    """A copy of production/ (glacier-examples) runs its own drivers: --driver looks next to the
    wrapper's PROD_SCRIPT first.  (--driver jet is run_prod_jet_single.py; jet-wake run_prod_jet.py.)"""
    copy = tmp_path / "work" / "production" / "prod_jet"
    copy.mkdir(parents=True)
    for name in ("run_prod_jet.py", "run_prod_jet_single.py"):
        (copy / name).write_text(STUB)
    env = {"PROD_SCRIPT": str(copy / "run_prod_jet.py"), "TAG_PREFIX": ""}
    r = _runner(COMMON, tmp_path, env, ["--driver", "jet", "--dry-run", "1", "5", "3", "OUT"])
    assert r.returncode == 0, r.stderr
    assert str(copy / "run_prod_jet_single.py") in r.stdout and "single_jet_seed0003" in r.stdout


@needs_bash
@pytest.mark.parametrize("args,msg", [
    (["--driver", "nope", "1", "5", "1"], "one of hydro, jet-wake, jet,"),
    (["--driver", "missing.py", "1", "5", "1"], "no such file"),
    (["--driver", "jet", "1", "5", "1", "OUT", "--driver", "jet-wake"], "given as 'jet' and 'jet-wake'"),
])
def test_driver_refusals(tmp_path, args, msg):
    r = _runner(NEW, tmp_path, {}, ["--dry-run", *args])
    assert r.returncode != 0 and msg in r.stderr, (r.stdout, r.stderr)


def test_driver_names():
    """jet-wake: the two-leg driver; jet: one leg, no wake; jet-wake-2d: the 2+1D approximation."""
    from pyglacier.jobs import DRIVERS
    assert DRIVERS["jet-wake"].endswith("/run_prod_jet.py")
    assert DRIVERS["jet"].endswith("/run_prod_jet_single.py")
    assert DRIVERS["jet-wake-2d"].endswith("/run_prod_wake_2d.py")
    assert DRIVERS["hydro"].endswith("/run_prod.py")


def _console(cwd, args, env=None):
    """glacier-run-jobs as the console command runs it (the package's main, no wrapper)."""
    e = {k: v for k, v in os.environ.items() if k not in ("PROD_SCRIPT", "PROD_OUTDIR", "TAG_PREFIX")}
    e.update(PYTHONPATH=str(ROOT / "python"), **(env or {}))
    return subprocess.run([sys.executable, "-m", "pyglacier.jobs", *args], capture_output=True,
                          text=True, env=e, cwd=cwd)


def test_console_from_any_folder(tmp_path):
    """glacier-run-jobs --driver jet-wake with run_jobs.sh's arguments, from an unrelated folder:
    ../config/X.xml is the driver's, the files follow its system, OUTDIR is ./out."""
    r = _console(tmp_path, ["--driver", "jet-wake", "--dry-run", "1", "5", "3",
                            "--user-xml", "../config/PbPb_0_30_ZJet.xml", "--grid=../config/grid_fno.yaml"])
    assert r.returncode == 0, r.stderr
    assert str(EXAMPLE / "prod_jet" / "run_prod_jet.py") in r.stdout
    assert f"--user-xml {CONFIG / 'PbPb_0_30_ZJet.xml'}" in r.stdout, r.stdout
    assert f"--grid={CONFIG / 'grid_fno.yaml'}" in r.stdout, r.stdout
    assert f"--outdir {tmp_path / 'out'}" in r.stdout and "PbPb_0_30_jet_seed0003" in r.stdout
    assert "not found here, the driver's" in r.stdout


def test_console_keeps_paths_that_exist_here(tmp_path):
    """A ../config/X.xml that exists from the current folder is the user's: kept as given."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "PbPb_0_30_ZJet.xml").write_text("<jetscape/>")
    here = tmp_path / "run"
    here.mkdir()
    r = _console(here, ["--driver", "jet", "--dry-run", "1", "5", "3", "OUT",
                        "--user-xml", "../config/PbPb_0_30_ZJet.xml"])
    assert r.returncode == 0, r.stderr
    assert "--user-xml ../config/PbPb_0_30_ZJet.xml" in r.stdout and "not found here" not in r.stdout
    assert f"--outdir {here / 'OUT'}" in r.stdout


# ───────────────────────────────────────────── glacier-prod: one job from any folder
ECHO = r'''#!/usr/bin/env python3
import json, sys
print("ECHO " + json.dumps(sys.argv))
'''


def _prod(cwd, args):
    e = {k: v for k, v in os.environ.items() if k not in ("PROD_SCRIPT", "PROD_OUTDIR")}
    e["PYTHONPATH"] = str(ROOT / "python")
    return subprocess.run([sys.executable, "-m", "pyglacier.glacier_prod", *args],
                          capture_output=True, text=True, env=e, cwd=cwd)


def _echoed(r):
    import json
    line = next(ln for ln in r.stdout.splitlines() if ln.startswith("ECHO "))
    return json.loads(line[5:])


def _copy_tree(tmp_path, names=("run_prod_jet.py", "run_prod_jet_single.py")):
    """A production copy (as glacier-examples makes) whose drivers echo their arguments."""
    jet = tmp_path / "work" / "production" / "prod_jet"
    jet.mkdir(parents=True)
    (tmp_path / "work" / "production" / "config").mkdir()
    (tmp_path / "work" / "production" / "config" / "mine.xml").write_text("<jetscape/>")
    for n in names:
        (jet / n).write_text(ECHO)
    return jet


def test_prod_runs_the_current_trees_driver(tmp_path):
    """cd copy/prod_jet && glacier-prod jet: the copy's run_prod_jet_single.py, ./out, the
    arguments as given (../config/mine.xml exists from here: kept)."""
    jet = _copy_tree(tmp_path)
    r = _prod(jet, ["jet", "--events", "2", "--seed", "1", "--user-xml", "../config/mine.xml"])
    assert r.returncode == 0, r.stderr
    argv = _echoed(r)
    assert argv[0] == str(jet / "run_prod_jet_single.py")
    assert argv[1:] == ["--events", "2", "--seed", "1", "--user-xml", "../config/mine.xml",
                        "--outdir", str(jet / "out")]
    assert "glacier-prod: " in r.stderr


def test_prod_from_any_folder(tmp_path, monkeypatch):
    """From an unrelated folder: pyglacier's driver, ../config from the driver's folder, ./out;
    --outdir given (either form) is kept; --help passes through without --outdir."""
    from pyglacier.jobs import DRIVERS
    import pyglacier.glacier_prod as gp
    here = tmp_path / "anywhere"
    here.mkdir()
    monkeypatch.chdir(here)
    monkeypatch.delenv("PWD", raising=False)
    cmd = gp.command(["jet-wake", "--events", "1", "--user-xml", "../config/PbPb_0_30_ZJet.xml"])
    assert cmd[1] == str(EXAMPLE / DRIVERS["jet-wake"])
    assert cmd[2:] == ["--events", "1", "--user-xml", str(CONFIG / "PbPb_0_30_ZJet.xml"),
                       "--outdir", str(here / "out")]
    assert gp.command(["jet", "--outdir=/x/y"])[2:] == ["--outdir=/x/y"]
    assert gp.command(["jet", "--outdir", "o"])[2:] == ["--outdir", "o"]
    assert gp.command(["vacuum", "--help"])[2:] == ["--help"]


def test_prod_list_and_refusals(tmp_path):
    jet = _copy_tree(tmp_path, names=("run_prod_jet.py",))
    r = _prod(jet, ["--list"])
    assert r.returncode == 0, r.stderr
    rows = dict(ln.split(None, 1) for ln in r.stdout.splitlines())
    assert rows["jet-wake"] == str(jet / "run_prod_jet.py")                  # the copy's
    assert rows["jet"] == str(EXAMPLE / "prod_jet" / "run_prod_jet_single.py")  # not in the copy
    r = _prod(tmp_path, ["nope", "--events", "1"])
    assert r.returncode == 2 and "glacier-prod nope: one of hydro, jet-wake" in r.stderr
    r = _prod(tmp_path, [])
    assert r.returncode == 2 and "glacier-prod DRIVER" in r.stdout


@needs_bash
def test_runner_uses_the_current_trees_driver(tmp_path):
    """glacier-run-jobs --driver jet from inside a copy: the copy's driver (edited ones too)."""
    jet = _copy_tree(tmp_path)
    r = _console(jet, ["--driver", "jet", "--dry-run", "1", "5", "3", "OUT"])
    assert r.returncode == 0, r.stderr
    assert str(jet / "run_prod_jet_single.py") in r.stdout, r.stdout
