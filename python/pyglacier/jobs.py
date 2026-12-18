"""
pyglacier.jobs -- the campaign runner: N production jobs on one GPU, one seed (and one set of
files) per job, P at a time.

    glacier-run-jobs [-j P] [--mps] [--stagger S] [--campaign NAME] [--driver D] [--dry-run]
                    NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR] [driver args...]
    glacier-run-jobs [-j P] [--mps] [--stagger S] [--campaign NAME] [--dry-run]
                    --like CAMPAIGN.ENV NJOBS [FIRST_SEED] [OUTDIR]

This is what the productions' run_jobs.sh did in bash up to js-contrib v1.8; the three
run_jobs.sh (prod_hydro, prod_jet, prod_isr) are thin wrappers over it with
the same options, messages and files:

  -j P            P jobs at a time (default 1), each in its own working directory: the driver
                  makes OUTDIR/work/<file name> and changes into it, after making its path
                  options absolute (relative paths: from where the runner was started)
  --mps           the jobs as clients of a CUDA MPS daemon started for this campaign, stopped at
                  the end, also on Ctrl-C; its socket directory $MPS_DIR, default
                  ${XDG_RUNTIME_DIR:-/tmp}/xscape-mps.<pid> (UNIX sockets: ~100 characters at most)
  --stagger S     the first P jobs start S seconds apart, so their memory peaks do not coincide
  --campaign NAME files <base>_<NAME>_NNNN (FIRST_SEED 0) or <base>_<NAME>_seed<seed>; taken out
                  of the driver arguments wherever it stands
  --driver D      the per-job driver by name or path: hydro (the 3+1D medium alone, FNO training
                  data), jet-wake (the jet and its wake, two hydro legs), jet (one leg: recoils
                  and holes, no wake), jet-wake-2d (the wake approximated in 2+1D), vacuum (p+p),
                  isr (O+O, p+p) (DRIVERS); looked for in the wrapper's production tree, then the
                  current folder's, then pyglacier's (driver_roots).  Instead of PROD_SCRIPT, with
                  OUTDIR's default its folder's out/ (from a wrapper); taken out of the driver
                  arguments wherever it stands.  So every driver of prod_jet/ runs with its
                  run_jobs.sh: ./run_jobs.sh --driver vacuum 20 500 0 --user-xml ../config/pp19_200.xml
                  One job of a driver, from any folder: glacier-prod NAME (pyglacier.glacier_prod).
  --dry-run       print each job's command and stop: no files written, nothing started
  --like FILE     another campaign's settings, from its campaign.env (a pilot, a test, a campaign
                  to top up): its driver, events per job, driver options, TAG_PREFIX and seed
                  mode; give NJOBS, FIRST_SEED for fixed seeds (the same to repeat them, a new
                  range for more statistics; nothing for drawn ones) and OUTDIR (default: the
                  driver's out/).  Its input files are found here (the same path, else the same
                  place under this production/) and must have the campaign's checksums; a run
                  whose settings or image build differ from the file's stops (MANIFEST=warn: go
                  on).  Settings, not events: drawn seeds give new events.  OUTDIR's own
                  campaign.env is written and checked as always

FIRST_SEED 0 (a campaign): every job draws its own seed (the driver's --seed 0, recorded in the
seed registry), and the files are numbered 1..NJOBS under the campaign name (--campaign, else
the start time), which OUTDIR/run_jobs.campaign keeps, so the same command resumes it.
FIRST_SEED > 0: seeds FIRST_SEED.. as given, files named by seed.  Jobs whose .json says they
are complete are skipped; a failed job is logged and the others go on.  OUTDIR/run_jobs.finished
is written at the end (not on Ctrl-C).

OUTDIR/campaign.env (GLACIER 1.2.0): the campaign's settings, in the format of
tools/slurm_prod_array.sh's (KEY=VALUE, shell-quoted; INFO_* lines not compared): the driver by
its script, events per job, the driver's arguments with input files as resolved paths, their
checksums, TAG_PREFIX, the seed mode, the image build (or a release; a source checkout records
its git version as INFO_GLACIER only).  Written by the campaign's first run; a re-run whose
settings differ stops (MANIFEST=check, the default), only says so (warn) or is not checked (off).
NJOBS, -j, --mps and --stagger may change.

The driver and the file names come from the environment, as the wrappers set them:
PROD_SCRIPT (the per-job driver, unless --driver; default prod_hydro/run_prod.py), TAG_PREFIX (files
<prefix><seed>.*, ending in _seed; default: the one OUTDIR holds, else from the system of the
--user-xml (system_base: PbPb_0_30_jet_seed, OO_isr_seed, pp_isr_seed, ...), else by the
driver's name) and PROD_OUTDIR (the default OUTDIR: the wrapper's folder's out/; with --driver
that driver's folder's out/).

glacier-run-jobs (no wrapper, PROD_OUTDIR unset) runs from any folder with run_jobs.sh's
arguments: OUTDIR defaults to ./out, and a driver argument ../X that is not there from the current
folder but is from the driver's (../config/X.xml) is that file (driver_relative).  So
    cd prod_jet && ./run_jobs.sh -j 4 20 25 0 --user-xml ../config/PbPb_0_30_ZJet.xml
    glacier-run-jobs --driver jet-wake -j 4 20 25 0 --user-xml ../config/PbPb_0_30_ZJet.xml
run the same jobs, the first into prod_jet/out, the second into ./out.

run_commands() and MpsDaemon are the part that runs any list of commands P at a time; other
launchers use them too (glacier-analysis's oo_bias.py).

Standard library only: the wrappers run this file directly (python .../pyglacier/jobs.py), so
that the runner does not load pyjetscape_core.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# the drivers' default file prefixes (TAG_PREFIX) when it is not set and the job XML does not
# name the system (system_base)
DEFAULT_PREFIX = {"run_prod.py": "AuAu_0_10_seed", "run_prod_jet.py": "AuAu_0_10_jet_seed",
                  "run_prod_oo_isr.py": "OO_isr_seed", "run_prod_jet_single.py": "single_jet_seed",
                  "run_prod_wake_2d.py": "wake_2d_seed", "run_prod_vacuum.py": "pp_vacuum_seed"}
#: the drivers whose file names follow the system of their job XML, and the name's kind
#: (run_prod_vacuum.py: always p+p, whatever nuclei its XML names; run_prod_wake_2d.py: Trento)
SYSTEM_NAMED = {"run_prod.py": "", "run_prod_jet.py": "jet", "run_prod_oo_isr.py": "isr",
                "run_prod_jet_single.py": "single_jet"}
#: --driver's names: the drivers in the production folder (glacier's production/)
DRIVERS = {"hydro": "prod_hydro/run_prod.py", "jet-wake": "prod_jet/run_prod_jet.py",
           "jet": "prod_jet/run_prod_jet_single.py", "jet-wake-2d": "prod_jet/run_prod_wake_2d.py",
           "vacuum": "prod_jet/run_prod_vacuum.py", "isr": "prod_isr/run_prod_oo_isr.py"}


def _check_prefix(prefix):
    if prefix.startswith((".", "-")) or not _SAFE.fullmatch(prefix):
        _fail(f"TAG_PREFIX '{prefix}': use letters, digits, '.', '_', '-'")
    if not (prefix.endswith("_seed") and len(prefix) > len("_seed")):
        _fail(f"TAG_PREFIX '{prefix}': must end in _seed (files <prefix><NNNN>, and "
              "<prefix without _seed>_<campaign>_... for a campaign), e.g. PbPb_0_30_seed")


def system_base(user_xml, kind=""):
    """The file names' base from a job XML's <IS><MCGlauber> (GLACIER 1.1.0): the nuclei
    (mass numbers dropped) and, but for ``kind`` "isr", the centrality label cenMin_cenMax,
    then ``_<kind>``: AuAu_0_10_jet, PbPb_0_30_jet, NeNe_0_10_jet, AuAu_0_10 (hydro), OO_isr,
    pp_isr.  None if the XML names no nuclei (a Trento or p+p setup)."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(str(user_xml)).getroot()
    except (OSError, ET.ParseError):
        return None
    m = root.find("IS/MCGlauber")
    if m is None:
        return None

    def text(tag):
        return (m.findtext(tag) or "").strip()

    proj, targ = (re.sub(r"\d+$", "", text(t)) for t in ("projectile", "target"))
    if not proj or not targ or not _SAFE.fullmatch(proj + targ):
        return None
    name = proj + targ
    if kind != "isr":
        try:
            name += f"_{float(text('cenMin')):g}_{float(text('cenMax')):g}"
        except ValueError:
            pass
    return f"{name}_{kind}" if kind else name


def _user_xml_arg(args):
    """The --user-xml among the driver's arguments, or None."""
    for i, a in enumerate(args):
        if a == "--user-xml" and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--user-xml="):
            return a.split("=", 1)[1]
    return None


def default_prefix(script, args, outdir):
    """TAG_PREFIX when it is not set: the one OUTDIR already holds (a re-run resumes it), else
    from the system of the job XML given with --user-xml (system_base), else the driver's
    default (DEFAULT_PREFIX)."""
    pfile = os.path.join(outdir, "run_jobs.prefix")
    if os.path.isfile(pfile):
        return _read(pfile)
    name = Path(script).name
    xml = _user_xml_arg(args)
    if name in SYSTEM_NAMED and xml:
        base = system_base(xml, SYSTEM_NAMED[name])
        if base:
            return base + "_seed"
    return DEFAULT_PREFIX.get(name, "AuAu_0_10_seed")
_SAFE = re.compile(r"[A-Za-z0-9._-]+")


def _python_dir() -> Path:
    """The folder that holds the package (glacier's python/)."""
    return Path(__file__).resolve().parents[1]


def production_dir() -> Path:
    """The production drivers (glacier's production/): pyglacier.paths' when imported as part of
    the package (the console script), else the checkout's, next to this file's python/ (run as a
    file from a tree, as run_jobs.sh does)."""
    if __package__:
        from pyglacier import paths
        return Path(paths.production_dir())
    return _python_dir().parent / "production"


def stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def say(*a, err=False):
    print(*a, file=sys.stderr if err else sys.stdout, flush=True)


class Usage(SystemExit):
    """An error of the command line: message (if any) to stderr, exit 2."""


def _fail(msg: str, code: int = 2):
    say(msg, err=True)
    raise SystemExit(code)


# ────────────────────────────────────────────────────────────────────── running commands
@dataclass
class Command:
    """One job: argv, run with stdout and stderr into `log` (a path), in `cwd` with `env`
    (None: this process's)."""
    argv: list
    log: str
    cwd: str | None = None
    env: dict | None = None
    data: dict = field(default_factory=dict)      # the caller's (name, seed, ...)


_SIGNALS = {signal.SIGINT, signal.SIGTERM}


def _ignore_interrupts():
    # what bash does for a background job of a script: Ctrl-C reaches the runner only, which
    # stops the jobs itself (SIGTERM); the mask the start was made under is lifted
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGQUIT, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, _SIGNALS)


class Interrupted(Exception):
    pass


def run_commands(commands, parallel: int = 1, *, stagger: float = 0, on_start=None,
                 on_done=None, poll: float = 0.5, interrupted_note=None):
    """Run `commands` (Command; any iterable, taken one at a time as a slot frees up) in
    order, at most `parallel` at a time.  on_start(i, cmd) is called just before command i
    starts; on_done(i, cmd, returncode) when it has finished (in the order they finish).
    `stagger`: the first `parallel` commands start that many seconds apart.  SIGINT/SIGTERM:
    the running commands get SIGTERM, then Interrupted is raised (interrupted_note(n_running)
    is called first).  Returns the return codes, in order."""
    codes, cmds = [], []
    running = []                                    # (index, Popen, log file), in start order
    nstarted = 0
    def handler(signum, frame):
        raise Interrupted

    # a signal ignored at the start (a campaign started in the background, or with nohup)
    # stays ignored, as bash's traps leave it
    old = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)
           if signal.getsignal(s) is not signal.SIG_IGN}
    for s in old:
        signal.signal(s, handler)

    def reap_one(block: bool):
        while True:
            for j, (i, p, fh) in enumerate(running):
                rc = p.poll()
                if rc is not None:
                    fh.close()
                    del running[j]
                    codes[i] = rc
                    if on_done:
                        on_done(i, cmds[i], rc)
                    return True
            if not block:
                return False
            time.sleep(poll)

    try:
        it = iter(commands)
        while True:
            c = next(it, None)                       # as bash: the next job (its checks), then a slot
            if c is None:
                break
            while len(running) >= parallel:
                reap_one(block=True)
            i = len(cmds)
            cmds.append(c)
            codes.append(None)
            if stagger and 0 < nstarted < parallel:
                time.sleep(stagger)
            nstarted += 1
            if on_start:
                on_start(i, c)
            fh = open(c.log, "w")                    # noqa: SIM115 (open while the job runs)
            signal.pthread_sigmask(signal.SIG_BLOCK, _SIGNALS)    # started and recorded at once
            try:
                p = subprocess.Popen(c.argv, stdout=fh, stderr=subprocess.STDOUT, cwd=c.cwd,
                                     env=c.env, preexec_fn=_ignore_interrupts)  # noqa: PLW1509 (no threads)
                running.append((i, p, fh))
            finally:
                signal.pthread_sigmask(signal.SIG_UNBLOCK, _SIGNALS)
        while running:
            reap_one(block=True)
    except Interrupted:
        for s, h in old.items():                     # a second Ctrl-C: as without the runner
            signal.signal(s, h)
        if interrupted_note:
            interrupted_note(len(running))
        for _, p, _ in running:
            if p.poll() is None:
                p.terminate()
        for _, p, fh in running:
            p.wait()
            fh.close()
        raise
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    return codes


class MpsDaemon:
    """A CUDA MPS control daemon for one campaign: start() exports CUDA_MPS_PIPE_DIRECTORY and
    CUDA_MPS_LOG_DIRECTORY into `env` (default os.environ), so the jobs started afterwards are
    its clients; stop() quits it and removes the directories it made."""

    def __init__(self, mps_dir: str | None = None, env: dict | None = None, verbose: bool = True):
        self.env = os.environ if env is None else env
        self.dir = mps_dir or os.environ.get("MPS_DIR") or \
            os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", f"xscape-mps.{os.getpid()}")
        self.verbose, self.created, self.running = verbose, False, False

    def check(self):
        """None if a daemon can be started here, else the reason."""
        if shutil.which("nvidia-cuda-mps-control") is None:
            return "--mps: nvidia-cuda-mps-control not found"
        sock = f"{self.dir}/pipe/control"
        if len(sock) > 100:
            return (f"--mps: '{sock}' is {len(sock)} characters; MPS's UNIX sockets need ~100 or "
                    "fewer (it then fails silently). Set MPS_DIR to a shorter directory.")
        return None

    def start(self) -> str | None:
        """Start it; None on success, else the error message."""
        why = self.check()
        if why:
            return why
        self.created = not os.path.exists(self.dir)
        os.makedirs(f"{self.dir}/pipe", exist_ok=True)
        os.makedirs(f"{self.dir}/log", exist_ok=True)
        self.env["CUDA_MPS_PIPE_DIRECTORY"] = f"{self.dir}/pipe"
        self.env["CUDA_MPS_LOG_DIRECTORY"] = f"{self.dir}/log"
        env = self.env if self.env is not os.environ else None
        if subprocess.run(["nvidia-cuda-mps-control", "-d"], env=env, check=False).returncode != 0:
            msg = f"--mps: could not start the MPS daemon in {self.dir} (another one running?):"
            try:
                tail = Path(self.dir, "log", "control.log").read_text().splitlines()[-5:]
                msg += "".join("\n" + ln for ln in tail)
            except OSError:
                pass
            return msg
        self.running = True
        if self.verbose:
            say(f"[{stamp()}] MPS: daemon started, pipe directory {self.env['CUDA_MPS_PIPE_DIRECTORY']}")
        return None

    def stop(self):
        if not self.running:
            return
        env = self.env if self.env is not os.environ else None
        subprocess.run(["nvidia-cuda-mps-control"], input=b"quit\n", env=env, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.running = False
        if self.verbose:
            try:
                n = Path(self.dir, "log", "control.log").read_text().count("NEW CLIENT")
            except OSError:
                n = 0
            say(f"[{stamp()}] MPS: daemon stopped ({n} client connection(s))")
        if self.created:                           # only what this campaign made
            shutil.rmtree(f"{self.dir}/pipe", ignore_errors=True)
            shutil.rmtree(f"{self.dir}/log", ignore_errors=True)
            try:
                os.rmdir(self.dir)
            except OSError:
                pass


# ─────────────────────────────────────────────────────────────────────── the campaign
USAGE = """\
  run_jobs.sh [-j P] [--mps] [--stagger S] [--campaign NAME] [--driver D] [--dry-run] NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR] [driver args...]
  run_jobs.sh 20 25 0                         # unique seeds -> ./out/<base>_<start time>_00NN.h5
  run_jobs.sh 20 25 0 --campaign mb_a         # the same, named ./out/<base>_mb_a_00NN.h5
  run_jobs.sh 20 25 1                         # seeds 1..20 -> ./out/<prefix>00NN.h5
  run_jobs.sh -j 4 --mps 20 25 0              # four at a time, sharing the GPU via CUDA MPS
  run_jobs.sh 20 25 0 out_eta2p5 --grid ../config/grid_x10_eta2p5.yaml
  run_jobs.sh --driver vacuum 20 500 0        # another driver: hydro, jet-wake, jet, jet-wake-2d, vacuum, isr
  run_jobs.sh -j 4 --like pilot/campaign.env 200 out_main   # a campaign's settings again: NJOBS [FIRST_SEED] [OUTDIR]
  (glacier-run-jobs, python -m pyglacier.jobs: the same; the driver is --driver, else $PROD_SCRIPT)"""


def usage():
    say(USAGE)
    raise SystemExit(2)


def driver_roots(rel: str, wrapper_script: str | None = None) -> list:
    """Where a driver (DRIVERS' path ``rel``) is looked for, in order: the production folder of
    the wrapper's own driver (PROD_SCRIPT: a run_jobs.sh runs the drivers of its tree), the
    production tree the current folder is in (cd my_copy/prod_jet: that copy's drivers, also
    edited ones), then production_dir() (the checkout's, the installed package's, the image's)."""
    roots = [Path(_logical_abspath(wrapper_script)).parent.parent] if wrapper_script else []
    here = Path(_logical_abspath("."))
    for d in (here, *here.parents):
        if (d / rel).is_file():
            roots.append(d)
            break
    roots.append(production_dir())
    return roots


def driver_script(name: str, wrapper_script: str | None = None, what: str = "--driver") -> str:
    """--driver's script: a name of DRIVERS, looked for in driver_roots(); or a driver's path
    (relative: to the current directory)."""
    if name not in DRIVERS:
        if name.endswith(".py") or os.sep in name:
            path = _logical_abspath(name)
            if not os.path.isfile(path):
                _fail(f"{what} {name}: no such file")
            return path
        _fail(f"{what} {name}: one of {', '.join(DRIVERS)}, or a driver's path")
    roots = driver_roots(DRIVERS[name], wrapper_script)
    for root in roots:
        path = root / DRIVERS[name]
        if path.is_file():
            return str(path)
    _fail(f"{what} {name}: {DRIVERS[name]} not found in {' or '.join(map(str, roots))}")


def driver_relative(args: list, script: str) -> list:
    """The driver arguments with a relative path that starts with ../ and exists from the
    driver's folder but not from here (the examples' ../config/X.xml) made that file, with a
    note: glacier-run-jobs takes run_jobs.sh's arguments from any folder.  A path that exists
    from here is kept as given."""
    base, out = Path(script).parent, []
    for a in args:
        opt, eq, v = a.partition("=") if a.startswith("--") else ("", "", a)
        val = v if eq else a
        if val.startswith("../") and not os.path.exists(val) and (base / val).exists():
            new = os.path.normpath(str(base / val))
            say(f"{val}: not found here, the driver's: {new}")
            a = f"{opt}={new}" if eq else new
        out.append(a)
    return out


def _logical_abspath(p: str) -> str:
    """As bash's `cd p && pwd`: relative to $PWD (symbolic links kept), normalised."""
    if os.path.isabs(p):
        return os.path.normpath(p)
    base = os.environ.get("PWD")
    try:
        if not base or not os.path.samefile(base, "."):
            base = os.getcwd()
    except OSError:
        base = os.getcwd()
    return os.path.normpath(os.path.join(base, p))


def _complete(js: Path, events: int) -> bool:
    try:
        d = json.loads(js.read_text())
        s = d.get("events_skipped", 0)
        p = d.get("particlize_events_written")
        return d["events_written"] + s == events and (p is None or p + s == events)
    except Exception:                               # noqa: BLE001 (as the bash check: not complete)
        return False


@dataclass
class Campaign:
    """The jobs of one run_jobs command: names, seeds, commands."""
    script: str
    prefix: str
    njobs: int
    events: int
    seed0: int
    outdir: str
    campaign: str
    args: list
    python: str = "python"

    @property
    def base(self) -> str:
        return self.prefix[:-len("_seed")]

    def tag(self, k: int) -> str:
        """File stem of job k (0-based): by job number when the seed is drawn, else by seed."""
        if self.seed0 == 0:
            return f"{self.base}_{self.campaign}_{k + 1:04d}"
        if self.campaign:
            return f"{self.base}_{self.campaign}_seed{self.seed0 + k:04d}"
        return f"{self.prefix}{self.seed0 + k:04d}"

    def label(self, k: int) -> str:
        return f"job {k + 1:04d}" if self.seed0 == 0 else f"seed {self.seed0 + k}"

    def argv(self, k: int) -> list:
        seed = 0 if self.seed0 == 0 else self.seed0 + k
        naming = ["--campaign", self.campaign, "--index", str(k + 1)] if self.campaign else []
        return [self.python, self.script, "--events", str(self.events), "--seed", str(seed), *naming,
                "--outdir", self.outdir, "--out", f"{self.tag(k)}.h5", *self.args]

    def command(self, k: int) -> Command:
        return Command(self.argv(k), os.path.join(self.outdir, f"{self.tag(k)}.log"), data={"k": k})

    def complete(self, k: int) -> bool:
        return _complete(Path(self.outdir, f"{self.tag(k)}.json"), self.events)


def _registry_problem(outdir: str, args: list):
    registry = os.path.join(os.path.dirname(outdir), "seeds_used.tsv")
    for i, a in enumerate(args):
        if a == "--seed-registry" and i + 1 < len(args):
            registry = args[i + 1]
        elif a.startswith("--seed-registry="):
            registry = a.split("=", 1)[1]
    if registry.lower() == "none":
        return None
    d = os.path.dirname(registry) or "."
    while not os.path.exists(d):                     # the driver creates missing directories
        d = os.path.dirname(d)
    if (os.path.exists(registry) and not os.access(registry, os.W_OK)) or \
            (not os.path.exists(registry) and not os.access(d or ".", os.W_OK)):
        return (f"The seed registry {registry} can't be written (read-only, or no permission; in a "
                f"container, is it inside a bound directory?). Put OUTDIR one level deeper, e.g. "
                f"{outdir}/out, choose the file with --seed-registry PATH, or turn it off with "
                "--seed-registry none (explicit seeds only: seed 0 then has no protection against "
                "repeats).")
    return None


# ─────────────────────────────────────────────────────── the campaign's settings (campaign.env)
#: the driver options naming input files, whose checksums campaign.env records
FILE_OPTIONS = ("--user-xml", "--main-xml", "--grid", "--hadronize-xml")
#: OUTDIR/campaign.env: what makes the campaign's files, written by its first run; a re-run
#: whose settings differ is refused (MANIFEST=check), only reported (warn) or not checked (off).
#: The format of tools/slurm_prod_array.sh's WORK/CAMPAIGN/campaign.env: KEY=VALUE lines, the
#: values shell-quoted, INFO_* lines not compared.
MANIFEST_FILE = "campaign.env"


def _sha16(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def _resolve_file(val: str, script: str) -> str | None:
    """A FILE_OPTIONS value as the jobs find it: from here, else from the driver's folder."""
    cand = [val] if os.path.isabs(val) else [val, str(Path(script).parent / val)]
    found = next((c for c in cand if os.path.isfile(c)), None)
    return os.path.realpath(found) if found else None


def _canonical_args(args: list, script: str) -> tuple:
    """The driver arguments with every FILE_OPTIONS value as its resolved path (so the same
    campaign started from another folder, or with glacier-run-jobs, reads the same), and
    [(path, checksum or 'missing')] of those files."""
    out, files, skip = [], [], False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        opt, eq, v = a.partition("=")
        if opt in FILE_OPTIONS and (eq or i + 1 < len(args)):
            val = v if eq else args[i + 1]
            path = _resolve_file(val, script)
            files.append((path or val, _sha16(path) if path else "missing"))
            out += [opt, path or val]
            skip = not eq
        else:
            out.append(a)
    return out, files


def _build_id() -> tuple:
    """(IMAGE_BUILD, the GLACIER version): the image's build (BUILD_INFO.txt's checksum, as
    slurm_prod_array.sh records it), else a release's version; a source checkout between
    releases (git describe: changes with every commit and edit) is "source checkout", its
    version only recorded (INFO_GLACIER), so a pull does not stop the campaign."""
    v = _glacier_version()
    if os.path.isfile("/opt/X-SCAPE/BUILD_INFO.txt"):
        build = _sha16("/opt/X-SCAPE/BUILD_INFO.txt")
        # an overlay (glacier-overlay: newer Python code in this image) is part of the build:
        # a campaign stops if it changes, as for a new image
        overlay = os.environ.get("GLACIER_OVERLAY_VERSION")
        return (f"{build} + overlay {overlay}" if overlay else build), v
    if v.startswith("git ") or v == "unknown":
        return "source checkout", v
    return "glacier " + v, v


def _glacier_version() -> str:
    try:
        if __package__:                     # pyglacier.jobs (glacier-run-jobs): the package's
            from .version import version
        else:                               # run as a file by run_jobs.sh: its folder is first on
            from version import version     # sys.path, so version.py alone, not the package
        return version()
    except Exception:  # noqa: BLE001
        return "unknown"


def manifest_text(*, driver: str, script: str, events: int, args: list, prefix: str,
                  seed0: int, njobs: int, outdir: str, parallel: int) -> str:
    """campaign.env's text for this run (see MANIFEST_FILE)."""
    import shlex
    q = shlex.quote
    # the driver by its script (--driver jet-wake and prod_jet/run_jobs.sh name the same one)
    name = (os.path.relpath(os.path.realpath(script), os.path.realpath(production_dir()))
            if _inside(script, production_dir()) else os.path.realpath(script))
    cargs, files = _canonical_args(args, script)
    build, version = _build_id()
    lines = [f"DRIVER={q(name)}",
             f"EVENTS={q(str(events))}",
             f"DRIVER_ARGS={q(' '.join(q(a) for a in cargs))}"]
    lines += [f"FILE_SHA256={q(f'{f} {h}')}" for f, h in files]
    lines += [f"TAG_PREFIX={q(prefix)}",
              f"SEED_MODE={q('registry' if seed0 == 0 else 'fixed')}",
              f"IMAGE_BUILD={q(build)}",
              f"INFO_GLACIER={q(version)}",
              *([f"INFO_OVERLAY={q(os.environ['GLACIER_OVERLAY'])}"]
                if os.environ.get("GLACIER_OVERLAY") else []),
              f"INFO_RUNNER={q('run_jobs.sh (pyglacier.jobs)' + (f', --driver {driver}' if driver else ''))}",
              f"INFO_OUTDIR={q(outdir)}",
              f"INFO_FIRST_SEED={q(str(seed0))}",
              f"INFO_NJOBS={q(str(njobs))}",
              f"INFO_PARALLEL={q(str(parallel))}",
              f"INFO_WRITTEN={q(time.strftime('%Y-%m-%d %H:%M:%S') + ', ' + socket.gethostname())}"]
    return "\n".join(lines) + "\n"


def _inside(path: str, root) -> bool:
    try:
        return Path(path).resolve().is_relative_to(Path(root).resolve())
    except (OSError, ValueError):
        return False


def parse_manifest(text: str) -> list:
    """campaign.env's lines as [(KEY, value)], the values unquoted (shell quoting)."""
    import shlex
    out = []
    for ln in text.splitlines():
        if "=" not in ln or ln.startswith("#"):
            continue
        k, v = ln.split("=", 1)
        try:
            words = shlex.split(v)
        except ValueError:
            words = [v]
        out.append((k, " ".join(words) if len(words) != 1 else words[0]))
    return out


def _compared(text: str) -> list:
    """The lines a check compares: no INFO_*, input files by checksum rather than path (the
    same files under another prefix, e.g. a container and a source checkout, compare equal)."""
    import shlex
    pairs = parse_manifest(text)
    sha = {}
    for k, v in pairs:
        if k == "FILE_SHA256" and " " in v:
            path, h = v.rsplit(" ", 1)
            sha[path] = h
    out = []
    for k, v in pairs:
        if k.startswith("INFO_"):
            continue
        if k == "FILE_SHA256":
            v = v.rsplit(" ", 1)[-1] if " " in v else v
        elif k == "DRIVER_ARGS":
            words, norm, i = shlex.split(v), [], 0
            while i < len(words):
                w = words[i]
                opt, eq, val = w.partition("=")
                if opt in FILE_OPTIONS and eq:
                    norm.append(f"{opt}=<{sha.get(val, val)}>")
                elif w in FILE_OPTIONS and i + 1 < len(words):
                    norm += [w, f"<{sha.get(words[i + 1], words[i + 1])}>"]
                    i += 1
                else:
                    norm.append(w)
                i += 1
            v = " ".join(norm)
        out.append(f"{k}={v}")
    return out


def manifest_diff(stored: str, new: str) -> list:
    """The compared lines (_compared) that differ: ['< stored', '> new', ...]; [] if they
    agree."""
    a, b = _compared(stored), _compared(new)
    return [f"< {ln}" for ln in a if ln not in b] + [f"> {ln}" for ln in b if ln not in a]


def check_manifest(outdir: str, text: str, mode: str, *, dry: bool = False) -> None:
    """Write OUTDIR/campaign.env on the campaign's first run; on a re-run compare (mode check:
    refuse a difference, warn: report it, off: neither).  dry: compare and report only."""
    mf = os.path.join(outdir, MANIFEST_FILE)
    if mode == "off":
        return
    if not os.path.isfile(mf):
        if not dry:
            Path(mf).write_text(text)
            say(f"wrote the campaign's settings: {mf}")
        return
    d = manifest_diff(_read_all(mf), text)
    if not d:
        say(f"the campaign's settings match {mf}")
        return
    say(f"{mf} (the campaign's settings, <) differs from this run's (>):\n  " + "\n  ".join(d),
        err=True)
    if dry:
        say("(dry run: a real run would " + ("stop here" if mode == "check" else "go on") + ")",
            err=True)
        return
    if mode == "warn":
        say("MANIFEST=warn: running anyway", err=True)
        return
    _fail("one campaign, one set of settings (finished jobs are skipped by seed and event count "
          "alone, so other settings would mix into it): use another OUTDIR, or MANIFEST=warn", 1)


def like_campaign(path: str) -> dict:
    """A campaign's settings from its campaign.env (run_jobs.sh --like): the driver's script,
    events per job, the driver's arguments (input files found here: the same path, else the same
    place under this production/, checked against their checksums), TAG_PREFIX, the seed mode,
    and the file's text for the check."""
    import shlex
    if not os.path.isfile(path):
        _fail(f"--like {path}: no such file")
    text = _read_all(path)
    d = {}
    for k, v in parse_manifest(text):
        d.setdefault(k, []).append(v)
    one = lambda k: (d.get(k) or [""])[0]      # noqa: E731
    for k in ("DRIVER", "EVENTS", "SEED_MODE"):
        if not one(k):
            _fail(f"--like {path}: no {k} (not a campaign.env)")
    name = one("DRIVER")
    if name in DRIVERS:                          # slurm_prod_array.sh's: a driver's name
        script = driver_script(name, what="--like: DRIVER")
    elif os.path.isabs(name):
        script = name
    else:
        script = str(production_dir() / name)
    if not os.path.isfile(script):
        _fail(f"--like {path}: the driver {name} is not in this installation ({script})")
    sha = dict(v.rsplit(" ", 1) for v in d.get("FILE_SHA256", []) if " " in v)

    def here(p):                                 # an input file of the campaign, found here
        cands = [p]
        if "/production/" in p:
            cands.append(str(production_dir() / p.rsplit("/production/", 1)[1]))
        cands.append(str(Path(script).parent / p))
        for c in cands:
            if os.path.isfile(c):
                if p in sha and sha[p] not in ("missing", "?") and _sha16(c) != sha[p]:
                    _fail(f"--like {path}: {c} is not the campaign's {Path(p).name} (its checksum "
                          f"differs from {sha[p]}): another version of the file")
                return c
        if sha.get(p) == "missing":
            return p                             # missing then too: as the campaign ran
        _fail(f"--like {path}: input file {p} not found here (nor under {production_dir()})")

    words, args, i = shlex.split(one("DRIVER_ARGS")), [], 0
    while i < len(words):
        w = words[i]
        opt, eq, val = w.partition("=")
        if opt in FILE_OPTIONS and eq:
            args.append(f"{opt}={here(val)}")
        elif w in FILE_OPTIONS and i + 1 < len(words):
            args += [w, here(words[i + 1])]
            i += 1
        else:
            args.append(w)
        i += 1
    mode = one("SEED_MODE")
    if mode not in ("registry", "fixed", "ranges"):
        _fail(f"--like {path}: SEED_MODE {mode!r}")
    return {"script": script, "events": int(one("EVENTS")), "args": args,
            "prefix": one("TAG_PREFIX") or None, "seed_mode": mode, "text": text,
            "first_seed": one("INFO_FIRST_SEED"), "outdir": one("INFO_OUTDIR"),
            "parallel": one("INFO_PARALLEL")}


def _read_all(p: str) -> str:
    with open(p) as fh:
        return fh.read()


def _read(p: str) -> str:
    return Path(p).read_text().rstrip("\n")          # as $(cat p)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    par, mps, stagger, campaign, dry, driver, like = "1", False, "0", "", False, "", ""
    while argv:
        a = argv[0]
        if a == "-j":
            if len(argv) < 2:
                usage()
            par = argv[1]; argv = argv[2:]
        elif a.startswith("-j"):
            par = a[2:]; argv = argv[1:]
        elif a == "--mps":
            mps = True; argv = argv[1:]
        elif a == "--dry-run":
            dry = True; argv = argv[1:]
        elif a == "--stagger":
            if len(argv) < 2:
                usage()
            stagger = argv[1]; argv = argv[2:]
        elif a == "--campaign":
            if len(argv) < 2 or not argv[1]:
                usage()
            campaign = argv[1]; argv = argv[2:]
        elif a.startswith("--campaign="):
            campaign = a.split("=", 1)[1]
            if not campaign:
                usage()
            argv = argv[1:]
        elif a == "--driver" or a.startswith("--driver="):
            if a == "--driver" and len(argv) < 2:
                usage()
            driver = argv[1] if a == "--driver" else a.split("=", 1)[1]
            argv = argv[2:] if a == "--driver" else argv[1:]
            if not driver:
                usage()
        elif a == "--like" or a.startswith("--like="):
            if a == "--like" and len(argv) < 2:
                usage()
            like = argv[1] if a == "--like" else a.split("=", 1)[1]
            argv = argv[2:] if a == "--like" else argv[1:]
            if not like:
                usage()
        elif a in ("-h", "--help"):
            say(USAGE)
            return 0
        else:
            break
    if not par.isdigit() or int(par) == 0:
        _fail(f"-j needs a positive integer, got '{par}'")
    if not stagger.isdigit():
        _fail(f"--stagger needs whole seconds, got '{stagger}'")
    par, stagger = int(par), int(stagger)
    like_info = None
    if like:
        # --like FILE NJOBS [FIRST_SEED] [OUTDIR]: the campaign's driver, events, options, prefix
        if driver:
            _fail("--like takes the driver from the file: no --driver")
        like_info = like_campaign(like)
        if not argv or not argv[0].isdigit():
            _fail("--like FILE NJOBS [FIRST_SEED] [OUTDIR]: NJOBS missing")
        rest_like, seed_arg = argv[1:], None
        if rest_like and rest_like[0].isdigit():
            seed_arg, rest_like = rest_like[0], rest_like[1:]
        if len(rest_like) > 1 or (rest_like and rest_like[0].startswith("-")):
            _fail("--like: the driver's options come from the file; give only NJOBS "
                  "[FIRST_SEED] [OUTDIR] (runner options such as -j before them)")
        if like_info["seed_mode"] == "registry":
            if seed_arg not in (None, "0"):
                _fail("--like: the campaign drew its seeds (FIRST_SEED 0); a fixed FIRST_SEED "
                      "would be other settings")
            seed_arg = "0"
        elif seed_arg in (None, "0"):
            _fail(f"--like: the campaign ran fixed seeds (from {like_info['first_seed'] or '?'}): "
                  "give FIRST_SEED, the same to repeat it, a new range for more statistics")
        if os.environ.get("TAG_PREFIX") and like_info["prefix"] and \
                os.environ["TAG_PREFIX"] != like_info["prefix"]:
            _fail(f"--like: TAG_PREFIX={os.environ['TAG_PREFIX']}, the campaign's is "
                  f"{like_info['prefix']}")
        if like_info["prefix"]:
            os.environ["TAG_PREFIX"] = like_info["prefix"]
        os.environ["PROD_SCRIPT"] = like_info["script"]
        argv = [argv[0], str(like_info["events"]), seed_arg] + rest_like + like_info["args"]
        say(f"--like {like}: {like_info['script']}, {like_info['events']} events per job, "
            f"{like_info['seed_mode']} seeds" + (f" (it ran -j {like_info['parallel']})"
                                                 if like_info["parallel"] else ""))
    if len(argv) < 3:
        usage()
    for name, v in zip(("NJOBS", "EVENTS_PER_JOB", "FIRST_SEED"), argv[:3]):
        if not v.isdigit():
            say(f"{name}={v}: needs a non-negative integer", err=True)
            usage()
    njobs, events, seed0 = (int(v) for v in argv[:3])

    ex = production_dir()
    script = os.environ.get("PROD_SCRIPT") or str(ex / "prod_hydro" / "run_prod.py")
    prefix = os.environ.get("TAG_PREFIX") or None      # else default_prefix, once OUTDIR is known
    if prefix is not None:
        _check_prefix(prefix)

    # the arguments after the numbers go to every job, except --campaign (this runner's,
    # wherever it stands) and the options it sets per job itself
    def set_campaign(c):
        nonlocal campaign
        if not c or (campaign and campaign != c):
            _fail(f"--campaign: given as '{campaign}' and '{c}'")
        campaign = c

    if campaign:
        set_campaign(campaign)
    rest, passed = argv[3:], []
    while rest:
        a = rest[0]
        if a == "--campaign":
            if len(rest) < 2:
                usage()
            set_campaign(rest[1]); rest = rest[2:]
        elif a.startswith("--campaign="):
            set_campaign(a.split("=", 1)[1]); rest = rest[1:]
        elif a == "--driver" or a.startswith("--driver="):
            d = (rest[1] if len(rest) > 1 else "") if a == "--driver" else a.split("=", 1)[1]
            if not d or (driver and driver != d):
                _fail(f"--driver: given as '{driver}' and '{d}'" if d else "--driver needs a name")
            driver = d; rest = rest[2:] if a == "--driver" else rest[1:]
        elif a == "--outdir" or a.startswith("--outdir="):
            _fail("--outdir: give OUTDIR as the argument after FIRST_SEED instead, e.g. "
                  f"run_jobs.sh {njobs} {events} {seed0} /work/out")
        elif a.split("=", 1)[0] in ("--seed", "--index", "--events", "--out"):
            _fail(f"{a.split('=', 1)[0]}: set by run_jobs.sh for every job (NJOBS EVENTS_PER_JOB "
                  "FIRST_SEED [OUTDIR]); don't pass it")
        else:
            passed.append(a); rest = rest[1:]
    if driver:
        script = driver_script(driver, os.environ.get("PROD_SCRIPT"))
    wrapper_out = os.environ.get("PROD_OUTDIR")    # set by every run_jobs.sh, for its own driver
    if wrapper_out:
        outdir = str(Path(script).parent / "out") if (driver or like) else wrapper_out
    else:                          # glacier-run-jobs: the folder it is started in, not the driver's
        outdir = "out"             # (in an installed package that is inside site-packages)
    if passed and not passed[0].startswith("-"):       # an optional OUTDIR before the options
        outdir = passed.pop(0)
    passed = driver_relative(passed, script)          # after OUTDIR: never redirected
    outdir = _logical_abspath(outdir)
    if prefix is None:
        prefix = default_prefix(script, passed, outdir)
        _check_prefix(prefix)
    if not dry:
        try:
            os.makedirs(outdir, exist_ok=True)
        except OSError:
            _fail("OUTDIR: cannot create it", 1)
        why = _registry_problem(outdir, passed)
        if why:
            _fail(why, 1)

    # the file prefix: one per OUTDIR, so a re-run resumes the same files
    pfile = os.path.join(outdir, "run_jobs.prefix")
    if os.path.isfile(pfile) and _read(pfile) != prefix:
        _fail(f"{outdir} holds jobs with TAG_PREFIX '{_read(pfile)}' (run_jobs.prefix), not "
              f"'{prefix}': one prefix per OUTDIR, so a re-run resumes it. Use another OUTDIR, or "
              f"TAG_PREFIX={_read(pfile)}.")
    if not dry:
        Path(pfile).write_text(prefix + "\n")

    # campaign: FIRST_SEED 0 (unique seeds) or --campaign names the files <base>_<name>_NNNN
    if seed0 == 0 or campaign:
        cfile = os.path.join(outdir, "run_jobs.campaign")
        stored = _read(cfile) if os.path.isfile(cfile) else ""
        if not campaign:
            campaign = stored or time.strftime("%Y%m%d-%H%M%S")
        elif stored and stored != campaign:
            _fail(f"{outdir} holds campaign '{stored}' (run_jobs.campaign), not '{campaign}': one "
                  "campaign per OUTDIR, so a re-run resumes it. Use another OUTDIR.")
        if campaign.startswith((".", "-")) or not _SAFE.fullmatch(campaign):
            _fail(f"--campaign '{campaign}': use letters, digits, '.', '_', '-'")
        if not dry:
            Path(cfile).write_text(campaign + "\n")
    camp = Campaign(script, prefix, njobs, events, seed0, outdir, campaign, passed,
                    python=shutil.which("python") or sys.executable)

    # the campaign's settings: OUTDIR/campaign.env, as slurm_prod_array.sh writes one
    mode = os.environ.get("MANIFEST", "check")
    if mode not in ("check", "warn", "off"):
        _fail(f"MANIFEST={mode}: check, warn or off")
    text = manifest_text(driver=driver, script=script, events=events, args=passed, prefix=prefix,
                         seed0=seed0, njobs=njobs, outdir=outdir, parallel=par)
    if like_info is not None:
        # the campaign it is like: the same settings (input files by checksum), the same build
        d = manifest_diff(like_info["text"], text)
        if d and mode != "off":
            say(f"--like {like}: the campaign's settings (<) and this run's (>) differ:\n  "
                + "\n  ".join(d), err=True)
            if mode == "check" and not dry:
                _fail("--like repeats a campaign's settings exactly: MANIFEST=warn to run anyway "
                      "(e.g. another image build, on purpose)", 1)
        elif not d:
            say(f"--like {like}: the same settings")
        old = like_info["outdir"]
        if (like_info["seed_mode"] == "registry" and old
                and os.path.dirname(os.path.normpath(old)) != os.path.dirname(outdir)):
            say(f"note: {outdir} draws its seeds against {os.path.dirname(outdir)}/seeds_used.tsv, "
                f"the campaign against {os.path.dirname(os.path.normpath(old))}/seeds_used.tsv: "
                "seeds can repeat between the two (a few percent for thousands of jobs); keep "
                "both under one output root, or use fixed, separate seed ranges", err=True)
    check_manifest(outdir, text, mode, dry=dry)

    if dry:
        for k in range(njobs):
            state = "complete, skipped" if camp.complete(k) else "to run"
            say(f"{camp.label(k)} ({state}): " + " ".join(_quote(x) for x in camp.argv(k))
                + f" > {camp.command(k).log} 2>&1")
        return 0

    # written when the campaign ends (not on Ctrl-C), so run_hadronize.py --follow knows no
    # more files are coming; a new campaign in this OUTDIR removes it
    finished = os.path.join(outdir, "run_jobs.finished")
    if os.path.exists(finished):
        os.remove(finished)

    # Pythia needs PYTHIA8DATA only where its compiled-in xmldoc path is invalid (a relocated
    # conda Pythia, e.g. js_fno); there importing pyjetscape_core aborts. Homebrew's is fine.
    if not os.environ.get("PYTHIA8DATA") and subprocess.run(
            [camp.python, "-c", f"import sys; sys.path.insert(0, {str(_python_dir())!r}); import pyglacier"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode != 0:
        _fail("PYTHIA8DATA is not set and importing pyjetscape_core fails without it: point it to "
              "Pythia's xmldoc ('conda activate js_fno' sets it).", 1)

    daemon = MpsDaemon() if mps else None
    if daemon:
        why = daemon.start()
        if why:
            _fail(why, 1)
    failed = []
    try:
        def todo():                                  # checked when the runner gets to job k
            for k in range(njobs):
                if camp.complete(k):
                    say(f"[{stamp()}] {camp.label(k)}: already complete, skipping")
                else:
                    yield camp.command(k)

        def started(i, c):
            k = c.data["k"]
            say(f"[{stamp()}] {camp.label(k)}: job {k + 1}/{njobs}, {events} events -> "
                f"{outdir}/{camp.tag(k)}.h5")

        def done(i, c, rc):
            k = c.data["k"]
            if rc == 0:
                say(f"[{stamp()}] {camp.label(k)}: ok")
            else:
                say(f"[{stamp()}] {camp.label(k)}: FAILED (see {outdir}/{camp.tag(k)}.log)")
                failed.append(camp.label(k))

        try:
            run_commands(todo(), par, stagger=stagger, on_start=started, on_done=done,
                         interrupted_note=lambda n: say(f"interrupted: stopping {n} running job(s)",
                                                        err=True))
        except (Interrupted, KeyboardInterrupt):     # (a second Ctrl-C while stopping)
            return 130
    finally:
        if daemon:
            daemon.stop()

    seeds = ("seeds from OS entropy (each job's .json)" if seed0 == 0
             else f"seeds {seed0}..{seed0 + njobs - 1}")
    text = (f"finished {stamp()}: " + (f"campaign {campaign}, jobs 1..{njobs}, " if campaign else "")
            + f"{seeds}, {events} events each\n")
    if failed:
        text += f"failed: {' '.join(failed)}\n"
    Path(finished).write_text(text)

    # events longer than tau.max_ntau keep only their first max_ntau frames: that is the point
    # of setting it (e.g. early times only), so a count, not an error
    ncut = 0
    for p in glob.glob(os.path.join(outdir, glob.escape(re.sub(r"[0-9]*$", "", camp.tag(0))) + "*.json")):
        try:
            d = json.loads(Path(p).read_text())
            ncut += d.get("events_cut_at_max_ntau", 0) + d.get("legs_cut_at_max_ntau", 0)
        except (OSError, ValueError, TypeError):
            pass
    if ncut > 0:
        say(f"note: {ncut} event(s) ran past tau.max_ntau and kept only its first frames "
            "(set max_ntau: 0 to keep whole events).")
    if failed:
        say(f"failed: {' '.join(failed)}")
        return 1
    say(f"all {njobs} jobs done: {outdir}")
    return 0


def _quote(s: str) -> str:
    return s if re.fullmatch(r"[\w@%+=:,./-]+", s) else "'" + s.replace("'", "'\"'\"'") + "'"


if __name__ == "__main__":
    sys.exit(main())
