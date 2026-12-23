# X-SCAPE on a Mac

> GLACIER's Mac guide; the site's [Mac page](https://glacier-hic.github.io/glacier/install/mac/) is its short form. Up to 1.9 the wheels were js-contrib's, on [jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos).

X-SCAPE with MUSIC on the Mac's own GPU (Metal), installed with one command, no compiler
and no containers. Docker and other containers on a Mac can't reach the GPU, so on a Mac
this replaces the [production image](https://github.com/glacier-hic/glacier/blob/main/packaging/container/README_Container_Usage.md);
the scripts, notebooks and outputs are the same.

One environment, three uses:

| | use | GPU | you bring |
|---|---|---|---|
| [1](#1-the-production-scripts) | **the production scripts** (`run_prod_jet.py`, `run_prod_oo_isr.py`, `run_jobs.sh`, `hadronize.py`, ...) | Metal (stage 2 hadronization: CPU) | an output directory |
| [2](#2-your-own-scripts-and-notebooks) | **your own scripts and notebooks**, production-like (the O+O workflow, the examples) | Metal | your scripts, notebooks, XMLs |
| [3](#3-analysis) | **analysis**: hadron and pair files, FastJet, plots, notebooks | no | the files |

The environment holds X-SCAPE with MUSIC (music4gpu, Metal), iSS, 3dMCGlauber, Matter, LBT,
iColored and Pythia, compiled, with pyglacier and its Pythonic layer
([`PYTHONIC.md`](https://github.com/glacier-hic/glacier/blob/main/python/PYTHONIC.md)),
and the analysis packages (awkward, vector, fastjet, particle, hist, mplhep, matplotlib,
scipy, pandas, uproot, Jupyter), precompiled: for developing X-SCAPE itself see
[2.5](#25-developing-x-scape-or-pyglacier-not-with-this-environment). How it is built: [`BUILDING.md`](BUILDING.md).

Contents: [Get started](#get-started) · [The rules](#the-rules) ·
[1 Productions](#1-the-production-scripts) · [2 Own scripts and notebooks](#2-your-own-scripts-and-notebooks) ·
[3 Analysis](#3-analysis) · [4 Productions and data](#4-productions-and-data) ·
[Jupyter](#jupyter) · [What runs with the wheel](#what-runs-with-the-wheel) ·
[Updating and removing](#updating-and-removing) · [Troubleshooting](#troubleshooting) ·
[Reference](#reference)

---

## Get started

**Prerequisites.** A Mac with Apple Silicon (M1 or later) on **macOS 26** or later
( → About This Mac), about 3 GB of disk (1 GB of it uv's download cache, `uv cache clean`), internet for the installation. Not needed: Xcode,
Homebrew, conda, Docker, an Apple developer account. `git` (for the analyses) comes with
Apple's Command Line Tools, which macOS offers to install the first time; §3 has a download
without it.

**Pasting into the Terminal.** Most commands here carry comments (`# ...`). zsh, the Mac's
shell, hands a pasted comment on to the command unless its option `interactivecomments` is on:
a pasted block then stops with `zsh: number expected` and runs nothing. Turn it on once,
`echo 'setopt interactivecomments' >> ~/.zshrc`, and open a new Terminal window (for the window
you are in, paste `setopt interactivecomments` on its own: as the first line of a block it comes
too late). The installation and first-event lines below have no comments.

### One command

```bash
curl -LsSf https://raw.githubusercontent.com/glacier-hic/glacier/main/packaging/macos/install.sh | sh
```

[`install.sh`](https://github.com/glacier-hic/glacier/blob/main/packaging/macos/install.sh) does steps
1–4 below for the latest release: it installs uv (unless a recent one is already there),
creates the environment `~/.venvs/glacier-VER` from the release's lock file, fetches the LBT
tables and runs `glacier-selftest`. It takes a few minutes (93 s on an M3 Max with a fast connection, everything downloaded), checks the Mac
first (Apple Silicon, macOS 26, 3 GB free) and ends with `GLACIER VER is installed in ...`
and the line that activates the environment. Then, line by line, the analyses
([glacier-analysis](https://github.com/glacier-hic/glacier-analysis)), your first event (step 5) and its
analysis:

```bash
source ~/.venvs/glacier-1.4.0/bin/activate
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
glacier-examples ~/glacier-work
cd ~/glacier-work/examples/pythonic && python oo_workflow.py --events 1 --outdir ~/glacier-work/out_oo
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_oo
```

The `source` line is the one the script printed; it is needed in every new Terminal window. The
clone of the analyses is needed once.

Options go after `sh -s --`, e.g.
`curl -LsSf https://raw.githubusercontent.com/glacier-hic/glacier/main/packaging/macos/install.sh | sh -s -- --version 1.1.0 --examples ~/glacier-work`:

| option | |
|---|---|
| `--version VER` | the release to install (default: the latest on the Releases page) |
| `--venv DIR` | the environment (default: `~/.venvs/glacier-VER`) |
| `--examples DIR` | also copy the examples to `DIR` (`glacier-examples`; never overwrites) |
| `--force` | delete an existing environment first |
| `--no-lbt`, `--no-selftest` | skip the LBT tables, the self-test |

Running it again is safe: it reuses the environment and the LBT tables, and the lock file
makes the environment exactly the release again (`--force` builds it new). Besides the
environment it writes only uv (`~/.local/bin`, whose installer adds that directory to your
shell's `PATH`), uv's cache and Python, and the LBT tables in `~/Library/Caches/xscape`.

### Step by step

The same by hand, what the script does:

**Releases** are on [glacier's Releases page](https://github.com/glacier-hic/glacier/releases).
Each one carries three files for the Mac: the `glacier-macos` wheel (X-SCAPE, 168 MB), the `pyglacier`
wheel (the Python package) and a **lock file**, `glacier-<version>-cp313.lock.txt`, which
names every package of the environment with its exact version and checksum. You install
from the lock file, so every Mac gets the same software. Below, `VER` is the release's
version (e.g. `1.0.0`).

**Version numbers.** A release has GLACIER's number: glacier-macos 1.1.0 is glacier's tag `v1.1.0`,
its `pyglacier` wheel is pyglacier 1.1.0, and the production containers of that release are
tagged the same way (`ghcr.io/glacier-hic/glacier-prod:cu126-v1.1.0`, `cu130-v1.1.0`,
`cu124-v1.1.0`). A Mac environment and a container with the same version are built from the
same manifest (Metal here, CUDA there). GLACIER starts its own numbering at 1.0.0: up to 1.9 the
Mac wheels were js-contrib's `xscape` and `pyjetscape` (xscape 1.9 = js-contrib `v1.9` =
pyjetscape 1.9, on jhputschke/xscape-macos; 0.1.0 and 0.2.0 before). A fix
of the packaging alone gets `.postN` (e.g. `1.0.0.post1`).

**Step 1: install uv** (Astral's Python package manager; one program, in `~/.local/bin`):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then open a new Terminal window (or `source ~/.local/bin/env`), so that `uv` is found.
With Homebrew, `brew install uv` works too.

**Step 2: the environment** (uv downloads Python 3.13 and about 200 MB of packages; seconds to a few minutes, depending on the connection):

```bash
VER=1.1.0
mkdir -p ~/glacier-work && cd ~/glacier-work
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv venv --managed-python ~/.venvs/glacier-$VER --python 3.13
source ~/.venvs/glacier-$VER/bin/activate
uv pip sync glacier-$VER-cp313.lock.txt
```

`--managed-python` makes uv use its own Python, never one from Homebrew, conda or
python.org that happens to be installed, so nothing outside the environment is used.
`source .../activate` is needed in every new Terminal window in which you use X-SCAPE (your
prompt then starts with `(glacier-VER)`).

**Step 3: the LBT tables** (the jet energy-loss tables: a 240 MB download, 1.1 GB on disk,
kept in `~/Library/Caches/xscape` and shared by all your environments):

```bash
glacier-fetch-data lbt
```

It checks every file against the release's checksums and ends with
`glacier-fetch-data: LBT tables ... (checked) -> ...`.

**Step 4: check it**

```bash
glacier-selftest
# ... image_check: ok    pyjetscape_core imports ...  ... image_check: all ok
```

It checks this install, the LBT tables, the bindings, the HDF5 filters, pelicanfs, the
analysis packages, MUSIC's EoS table, and runs one synthetic event through awkward, FastJet
and mplhep. It ends with `image_check: all ok`, and stops at the first failure with
`image_check: FAIL: ...`. The first run after the installation takes a little longer
(matplotlib builds its font cache once).

**Step 5: your first event** (one O+O event through the whole chain: 3dMCGlauber → Pythia
with initial-state radiation → MUSIC on the GPU → Matter + LBT → iColored + iSS; under a
minute (27 s on an M3 Max), two hadron files in `~/glacier-work/out_oo/`):

```bash
glacier-examples ~/glacier-work
cd ~/glacier-work/examples/pythonic
python oo_workflow.py --events 1 --outdir ~/glacier-work/out_oo
```

**Step 6: the analyses and the event's analysis.** The physics analyses are in
[glacier-analysis](https://github.com/glacier-hic/glacier-analysis) (§3); clone it next to the examples:

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_oo
```

The clone is needed once. The same event from its XML alone, without Python: `glacier-run -w ~/glacier-work/runs/oo -u
~/glacier-work/examples/pythonic/oo_workflow.xml` (section [2.2](#22-one-xml-glacier-run)).

`glacier-utils ~/glacier-work/utils` copies GLACIER's tools (`jobmon.py`, `prodwizard.py`,
`h5_inspect.py`, `remote_transfer/`, ...), to read or adapt. You don't need the copy to run
them: they are commands of the environment ([section 4](#4-productions-and-data)).

---

## The rules

1. **Your files live in your own directories** (e.g. `~/glacier-work`). The installed X-SCAPE
   (inside `~/.venvs/...`) is not edited; the examples run from a copy (`glacier-examples`),
   because they write next to themselves.
2. **Activate the environment** in every new Terminal window:
   `source ~/.venvs/glacier-VER/bin/activate`.
3. **One environment per release.** A release fixes all the software; for a campaign, keep
   to one release, and don't mix files of two releases (physics fixes change results). The
   environment's `BUILD_INFO.txt` lists the commits it was built from:
   `cat "$(python -c 'import xscape; print(xscape.TREE)')/BUILD_INFO.txt"`.
4. **Everything finds the installed X-SCAPE by itself** (`pyglacier.paths`). Leave the
   variables `XSCAPE`, `JETSCAPE_BUILD`, `PYTHONPATH` and `DYLD_LIBRARY_PATH` unset in this
   environment: they are for a source build and would point it elsewhere.
5. **The GPU is used automatically.** MUSIC runs on Metal; there is nothing to switch on.
   Results across Macs or macOS versions agree statistically, not bit for bit.

Where things are:

| | where |
|---|---|
| the environment | `~/.venvs/glacier-VER` |
| the installed X-SCAPE (data, config, BUILD_INFO.txt) | `python -c "import xscape; print(xscape.TREE)"` |
| the examples: production scripts, notebooks, XMLs | your copy, e.g. `~/glacier-work/examples` (`glacier-examples`) |
| the LBT tables | `~/Library/Caches/xscape/LBT-tables-<commit>` |

---

## 1 The production scripts

The productions run from your copy of the examples, with the same options as on a GPU
server or in the container. Their full documentation:
[`prod_jet/README.md`](https://github.com/glacier-hic/glacier/blob/main/production/prod_jet/README.md)
(Au+Au with jets), [`prod_isr/README.md`](https://github.com/glacier-hic/glacier/blob/main/production/prod_isr/README.md)
(O+O with ISR), [`README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md)
(the two stages).

```bash
cd ~/glacier-work/production/prod_jet

# Au+Au 0-10 % with a jet: 2 events (about 40 s on an M3 Max)
python run_prod_jet.py --events 2 --seed 1 --write-particlize both --outdir ~/glacier-work/prod/out

# a campaign: 20 jobs x 25 events, unique seeds, 3 jobs at a time on the GPU
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  ./run_jobs.sh -j 3 --campaign test 20 25 0 ~/glacier-work/prod/out

# stage 2 (hadronization) on the CPU
python run_hadronize.py ~/glacier-work/prod/out -j 4 --oversample 500 --n-frag 50

# O+O with initial-state radiation
cd ~/glacier-work/production/prod_isr
python run_prod_oo_isr.py --events 2 --seed 5 --outdir ~/glacier-work/prod/out_oo
```

- **Put OUTDIR one level inside a directory of yours** (`~/glacier-work/prod/out`): every job
  records its seed in `OUTDIR/../seeds_used.tsv`.
- **Your own physics settings:** copy a user XML from `~/glacier-work/production/config/`, edit it,
  and pass it with `--user-xml my.xml`.
- **Several jobs at once:** on an M3 Max, `-j 3` with `OMP_NUM_THREADS=5` and
  `OMP_WAIT_POLICY=passive` gave the most events per hour (`-j` × threads ≈ the
  performance cores). Without `passive`, idle OpenMP threads spin and slow the other jobs.
- **Long campaigns:** keep the Mac awake, e.g. `caffeinate -i ./run_jobs.sh ...`.
- **ROOT output** (`glacier-to-root`) needs PyROOT, which this environment does not have;
  uproot (included) reads ROOT files.
- **The event's other hard scatterings** (from 0.2.0; [`README_extra_hard.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_extra_hard.md)):
  `--extra-hard` adds them to the triggering one, `--hard none --extra-hard` makes minimum-bias
  events. The O+O and Ne+Ne XMLs at 5.36 TeV are in `config/`:

  ```bash
  cd ~/glacier-work/production/prod_jet
  python run_prod_jet.py --events 10 --seed 1 --extra-hard --hadrons-only --outdir ~/glacier-work/prod/extra
  python run_prod_jet.py --events 10 --seed 1 --user-xml ../config/NeNe_5360_jet.xml \
      --grid ../config/grid_oo.yaml --extra-hard --hadrons-only --out NeNe_5360_seed0001.h5 \
      --outdir ~/glacier-work/prod/nene
  TAG_PREFIX=OO_5360_seed ./run_jobs.sh --campaign mb1 4 30 1 ~/glacier-work/prod/oo_mb \
      --user-xml ../config/OO_5360_jet.xml --grid ../config/grid_oo.yaml \
      --hard none --extra-hard --hadrons-only
  python ~/glacier-work/glacier-analysis/analysis/bulk/bulk_obs.py ~/glacier-work/prod/oo_mb   # Nch, [pT], v_n{2} (glacier-analysis, §3)
  ```

  These XMLs need X-SCAPE's `<extraHard>` (0.2.0 or later). In an older environment
  `glacier-run` and the scripts stop with `tags of ... that the main XML ... lacks: <extraHard>`.

---

## 2 Your own scripts and notebooks

### 2.1 Start from the examples

`glacier-examples DEST` copies GLACIER's production drivers into `DEST/production` (the
production scripts and notebooks, the user XMLs in `config/`) and its examples into
`DEST/examples` (the Pythonic examples in `pythonic/`, the toy modules in `python_modules/`).
`DEST` may already hold other things (your glacier-analysis clone); `DEST/production` and
`DEST/examples` must be new. It never overwrites. The analyses are not among them: they are in glacier-analysis ([§3](#3-analysis)).

```bash
glacier-examples ~/glacier-work          # once (done in Get started)
cd ~/glacier-work/examples/pythonic
python oo_workflow.py --events 3 --seed 7 --outdir ~/glacier-work/out_oo
```

[`oo_workflow.py`](https://github.com/glacier-hic/glacier/blob/main/examples/pythonic/oo_workflow.py)
takes any user XML with `--xml`. Its notebook version, `oo_workflow.ipynb` (the same run, then
the hadron files read back, awkward arrays, spectra with errors, FastJet), runs in
[Jupyter](#jupyter).

### 2.2 One XML: glacier-run

`glacier-run -w RUN_DIR -u USER_XML` runs X-SCAPE's `runJetscape` on a user XML in a directory
of its own, with no Python of yours. It takes any XML as it is: the examples' and X-SCAPE's
own test XMLs (in `xscape.TREE / "config"`). Your file is not changed:

```bash
glacier-run -w ~/glacier-work/runs/oo -u ~/glacier-work/examples/pythonic/oo_workflow.xml
glacier-run -w ~/glacier-work/runs/pp -u "$(python -c 'import xscape; print(xscape.TREE)')/config/jetscape_user.xml"
```

`RUN_DIR` gets copies of both XMLs, `jetscape_main.xml` and `<name>.run.xml`, with every
`../` path made absolute. These paths are written relative to an X-SCAPE build directory
(`../external_packages/iSS/...`, `../config/...`) and are found in the installed X-SCAPE. Also
in `RUN_DIR`: links to the tables, a private `music_input` and every output. Give your own
input files as absolute paths.

Before anything runs, `glacier-run` checks the XML and stops (exit status 3, nothing run) if:

| it reports | because |
|---|---|
| `needs modules this Mac wheel does not have` | the XML asks for ROOT writers, HepMC, SMASH, CLVisc or IPGlasma, which the wheel is built without; X-SCAPE would only warn and run without them |
| `turns automatic module setup off` | the XML is written for a C++ test program that builds its own pipeline; `runJetscape` would run nothing |
| `asks Pythia for LHAPDF6 sets` | the wheel's Pythia has no LHAPDF6 plugin and would crash |
| `tags of ... that the main XML ... lacks` | a misspelled tag, or an XML newer than this X-SCAPE (e.g. `<extraHard>` in an environment older than 0.2.0) |
| `inputs with no file behind them` | an input this X-SCAPE does not have (SMASH's, the test hydro files, Martini's data), or a wrong path |

`-f` runs anyway. Plain `runJetscape USER_XML` runs in the current directory, which must have
what the XML reads there (3dMCGlauber's `tables/`, MUSIC's `music_input`, the `../` paths). It
stops and points to `glacier-run` when those are missing.

### 2.3 A script of your own

Put your script and its user XML in a directory of yours (start from a copy of
`examples/pythonic/oo_workflow.xml` and `oo_workflow.py`). The skeleton every such script has:

```python
# ~/glacier-work/mine/my_job.py
import os
import pyglacier as js
from pyglacier.hadrons_h5 import HadronH5Writer

out = os.path.expanduser("~/glacier-work/out_mine")
with js.JobDir(out, os.path.expanduser("~/glacier-work/mine/my_job.xml")) as job:   # private working directory
    with js.per_event(job.main_xml, job.user_xml) as driver, \
         HadronH5Writer(f"{out}/my_job_hadrons.h5", tag="jet_frag", n_samples=1) as h5:
        for i in driver.events():                                          # one iteration per event
            jets = driver.hadronization_manager.hadron_array()
            h5.append_unit(jets.to_dict(), unit=i, event=i)
            print(i, len(jets), "jet hadrons")
```

```bash
cd ~/glacier-work/mine && python my_job.py
```

- `js.JobDir(out_dir, user_xml)` copies your XML to `out_dir/`, points it at the installed
  X-SCAPE's tables, gives the job a private working directory `out_dir/work/<name>` and removes
  it after a successful run. Use absolute output paths: inside the `with` the current directory
  is that working directory. It checks the XMLs as `glacier-run` does: a tag the main XML lacks
  or an input with no file behind it raises `pyglacier.workdir.XMLProblem` before X-SCAPE starts.
- `driver.events()`, `final_parton_array()`, `hadron_array()`, the hadron files, writing a
  module of your own in Python: [`PYTHONIC.md`](https://github.com/glacier-hic/glacier/blob/main/python/PYTHONIC.md).
- **Modules of your own in Python** (a hard process, energy loss, hadronization, an afterburner,
  a writer) run in X-SCAPE's event loop with this environment as they are, next to the C++
  modules: start from `examples/python_modules/` (`python run_by_hand_pythonic.py --style new`;
  the modules are in `toy_modules_pythonic.py`, an XML that names them in `user_from_xml.xml`).
- X-SCAPE's defaults are in `config/jetscape_main.xml` of the installed X-SCAPE
  (`python -c "import xscape; print(xscape.TREE / 'config')"`).

### 2.4 Python packages that are not in the environment

```bash
uv pip install seaborn
```

`uv pip sync` (of the same or a new lock) removes them again: keep your additions in a file
(`my_packages.txt`) and run `uv pip install -r my_packages.txt` after each sync. Don't
change numpy or h5py this way.

### 2.5 Developing X-SCAPE or pyglacier: not with this environment

This environment is precompiled: X-SCAPE, MUSIC4GPU, iSS, 3dMCGlauber, pyglacier's
bindings and the libraries they need were built once, for the release. It runs them, and
you can build on top of them in Python, but it can't rebuild them.

| you want to | use |
|---|---|
| run productions; write your own scripts, notebooks and Python modules ([`PYTHONIC.md`](https://github.com/glacier-hic/glacier/blob/main/python/PYTHONIC.md)); analyse | this environment |
| change X-SCAPE's C++ (modules, framework), MUSIC4GPU (Metal), iSS, 3dMCGlauber, pyglacier's bindings or the `pyglacier` package | a **source build** of a glacier checkout in the **native conda environment**: Xcode with its Metal toolchain, a conda environment with Python and pybind11 (step by step: the site's [Source build](https://glacier-hic.github.io/glacier/install/source/), `tools/glacier build --preset metal`) |

Both can live on one Mac. Use them in separate Terminal windows: the source build's conda
environment and variables (`PYTHONPATH`, `XSCAPE`, ...) must not be active where this
environment runs ([rule 4](#the-rules)).

---

## 3 Analysis

The same environment is the analysis environment; no GPU is needed. The physics analyses
(R_AA, the jet wake, Z+jet, bulk and flow, O+O, Pb+Pb, the Rivet analyses) live in their own
repository, [glacier-analysis](https://github.com/glacier-hic/glacier-analysis). They only read
production files and this environment has everything they need: clone it next to the examples
and run them from the clone.

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis   # once
cd ~/glacier-work/glacier-analysis
python analysis/wake_hadrons.py ~/glacier-work/prod/out -o wake_hadrons.h5    # jet and wake observables
python env/check_env.py ~/glacier-work/prod/out                               # the packages, every file
git pull                                                                # later: update the analyses
```

Without git (macOS offers it with the Command Line Tools on first use):
`curl -L https://github.com/glacier-hic/glacier-analysis/archive/refs/heads/main.tar.gz | tar xz -C ~/glacier-work && mv ~/glacier-work/glacier-analysis-main ~/glacier-work/glacier-analysis`.
The installed `pyglacier` points the analyses at this environment's drivers, so the scripts that
make their own input files run the wheel's X-SCAPE on the GPU, with no `JS_EXAMPLE` to set.
glacier-analysis needs the readers of 1.9 or later: any GLACIER release.

A script of your own reads the files with the same readers:

```bash
cd ~/glacier-work/mine
python my_analysis.py ~/glacier-work/prod/out
```

Reading the files: `js.HadronArray.from_h5("..._hadrons_jet_frag.h5")`, `.to_awkward()`,
`js.select(...)`, FastJet on the jagged arrays
([`PYTHONIC.md`](https://github.com/glacier-hic/glacier/blob/main/python/PYTHONIC.md));
readers for whole campaigns and the analysis notebooks:
[`README_analysis.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_analysis.md).
The building blocks for your own analyses:
[Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/).
Notebooks to start from:

| notebook | where | reads |
|---|---|---|
| `pythonic/oo_workflow.ipynb` (sections 4-6) | your copy of the examples | the hadron files of your own run |
| `pythonic/oo_analysis.ipynb` | your copy of the examples | the O+O hadron files streamed from the OSDF (pelicanfs is in the environment from 0.2.0) |
| `examples/analysis/jet_wake.ipynb` | your copy of the examples | a pair file and its hadron files |
| `examples/analysis/oo_isr_overview.ipynb` | your copy of the examples | an O+O production |
| `analysis/tutorials/hadron_distributions.ipynb`, `jet_fastjet*.ipynb` | your glacier-analysis clone | a production directory |
| `analysis/bulk/extra_hard_bulk_jets.ipynb`, `bulk_obs.py` | your glacier-analysis clone | a minimum-bias or extras campaign (`--extra-hard`) |

**Analysis on another computer** (Linux, an Intel Mac, a cluster) needs only the Python
package, not X-SCAPE: in any Python 3.10+ environment,

```bash
uv pip install "pyglacier[analysis] @ https://github.com/glacier-hic/glacier/releases/download/v$VER/pyglacier-$VER-py3-none-any.whl"
```

(quote it: zsh treats `[...]` as a pattern). The readers, `HadronArray`, the awkward views and
the notebooks work there; running X-SCAPE does not.

---

## 4 Productions and data

GLACIER's production tools are commands of the environment. They run the copies of
GLACIER's `tools/` scripts that the wheel ships, in this environment, from any directory.
Each command's `--help` is the script's.

**Plan** a production with the settings measured on an M3 Max: the commands, events per hour,
duration, disk and memory, with checks (events per job, memory, campaign name). It prints the
plan, or saves it as a script (`--save launch.sh`). It never starts jobs:

```bash
glacier-prodwizard --list                                   # productions and machines
glacier-prodwizard --preset auau_jet --machine mac_wheel --events 300 --campaign c1
```

`--machine mac_wheel` (the default inside this environment) writes commands for it. It
activates `$VIRTUAL_ENV` (default the newest `~/.venvs/glacier-<version>`), `cd`s into your copy of the examples
(`$XSCAPE_EXAMPLES`, default `~/glacier-work/examples`), runs `run_jobs.sh` and watches with
`glacier-jobmon`.

**Run and watch:**

```bash
cd ~/glacier-work/production/prod_jet
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  caffeinate -i ./run_jobs.sh -j 3 --campaign c1 20 15 0 ~/glacier-work/prod/c1
glacier-jobmon ~/glacier-work/prod/c1 --tui                       # in a second Terminal window
glacier-check-deposition ~/glacier-work/prod/c1                   # jobs whose jets deposited too little
```

**Look into a file:** `glacier-h5-inspect FILE.h5 [--stats]` shows any HDF5 file, with
GLACIER's pair, hydro and hadron formats decoded.

**Move files to and from the OSDF** (`osdf:///fno4hic`). Reading the public namespace needs no
login. Writing needs a browser login once per Mac, or a token file (`--token-file`):

```bash
glacier-osdf login                                          # once; glacier-osdf status: who, how long
glacier-osdf upload ~/glacier-work/prod/c1 --what h5              # -> osdf:///fno4hic/c1/
glacier-osdf ls c1 --what h5
glacier-osdf download c1 --what h5 --to ~/glacier-work/data       # -> ~/glacier-work/data/c1/
glacier-upload-follow ~/glacier-work/prod/c1 c1 --follow          # upload jobs as they finish
```

These run in this environment, which has pelicanfs: they make no environment of their own in
`~/.cache/js_osdf`, as the scripts do elsewhere. `glacier-gcs` does the same for Google Cloud
Storage with a service-account key; on its first use it makes its own environment in
`~/.cache/js_gcs` (google-cloud-storage is not in this one).

The tools' documentation: [`tools/README.md`](https://github.com/glacier-hic/glacier/blob/main/tools/README.md),
[`remote_transfer/README.md`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/README.md),
[`README_launch.md`](https://github.com/glacier-hic/glacier/blob/main/tools/README_launch.md).

---

## Jupyter

```bash
source ~/.venvs/glacier-VER/bin/activate
cd ~/glacier-work/examples
jupyter lab
```

It opens in your browser. The notebooks run with the environment's Python ("Python 3
(ipykernel)"); simulations in a notebook use the GPU as scripts do. Stop it with Ctrl-C
(twice) in the Terminal.

**VS Code:** open `~/glacier-work/examples`, then "Python: Select Interpreter" (and for notebooks
"Select Kernel") → `~/.venvs/glacier-VER/bin/python`.

---

## What runs with the wheel

The wheel is built without ROOT, HepMC, SMASH, CLVisc, IPGlasma, PyTorch (and so the 2+1D FNO
hydro), LHAPDF6 for Pythia, Martini's data and X-SCAPE's test hydro files. What needs
them stops with a message naming what is missing; for those, use a source build or the
production container.

**The 3+1D FNO hydro** runs (from 1.3): glacierfno with MLX on Metal and glacier-contrib's
PyFnoHydro3d come with the wheel, no PyTorch. Fetch a trained model once, then run the live
FNO with glacier-contrib's driver (from a clone at its release tag):

```bash
glacier-fetch-data fno U800_s2                   # 1.2 GB into ~/Library/Caches/xscape/fno
git clone -b glacier-v1.4.0 https://github.com/glacier-hic/glacier-contrib.git ~/glacier-work/glacier-contrib
cd ~/glacier-work/glacier-contrib/contribs/PyFnoHydro3d/example
python run_fno_live.py --run ~/Library/Caches/xscape/fno/U800_s2 --events 2 --string-gpu --out-dir ~/glacier-work/fno_live
```

`U800_s2` is the default run (from 1.4); `glacier-fetch-data fno` alone lists the others. A run
holds only for its training setup (Au+Au 0–10 % at 200 GeV for `U800_s2`, this tune). From 1.4
the viscous corrections (δf) are rebuilt from the predicted evolution by default; `--no-viscous`
gives the ideal surface. The website's 3+1D FNO hydro page has the details and the validation.

**X-SCAPE's test XMLs** (`xscape.TREE / "config"`), with `glacier-run`:

| | XMLs |
|---|---|
| run | `jetscape_user.xml`, `_brick_hybrid_hadronization`, `_DIS`, `_MUSIC`, `_OO_ISR_MatterLBT_iColored`, `_photoproduction`, `_twostagehydro`, `_FSFileTest` (TRENTo + free streaming + MUSIC, from 1.7 on) |
| stop: module not in the wheel | `_rMatterLbt`, `_root_test` (the HepMC writer: X-SCAPE would skip it without a word; `-f` runs them without it); `BulkFastTest/*` (3), `_dAu3d` (ROOT bulk writer); `_3DGlauber_MUSIC_iSS_SMASH_test`, `_test_smash_RC1_1`, `_AA_dukeTune`, `_sims` (SMASH); `jetscape_clvisc` (CLVisc); `_IPGlasmaMUSIC` (IPGlasma) |
| stop: automatic module setup off (for C++ test programs) | `FVvsMUSIC/*` (3), `_iMATTERMCGlauber*` (3), `_MUSICMainClockTest`, `_SMASHInitialCondition`, `_SMASHNucleusTest`, `_test` |
| stop: input not shipped | `_HydroFile`, `_PbPb_hard_nPDF` (`../examples/test_hydro_files`); `_AA_dukeTune_InitialFromFile` (`/data`) |
| stop: tag unknown to X-SCAPE | `_MCGlauberMUSIC`, `3D/*` (2): `<nEvents_MCGla>` is in no main XML |
| stop: LHAPDF6 | `_nPDF_test` |

**The examples** (your `glacier-examples` copy): everything runs but:

| example | needs |
|---|---|
| `python_fno_test.py` | PyTorch, the 2+1D FNO hydro (the 3+1D FNO runs: see above) |
| `python_fast_bulk_root_writer.py`, `validate_h5_vs_root.py`, glacier-analysis's `analysis_root/` | ROOT (PyROOT); `glacier-to-root` writes the ROOT files with uproot instead |
| `music_cpu_gpu_hydro.py` | a CPU MUSIC build next to the GPU one |
| `hadro_compare/run_hadro_compare.sh` | two builds |
| the movie step of glacier-analysis's `analysis/zjet/test/make_data.sh` | glacier-contrib's Visualization |

The analysis notebooks and scripts need production output: yours, or files from the OSDF.

---

## Updating and removing

**A new release:** a new environment next to the old one, so a running campaign keeps its
software. With the script (the latest release, or `sh -s -- --version VER`):

```bash
curl -LsSf https://raw.githubusercontent.com/glacier-hic/glacier/main/packaging/macos/install.sh | sh
source ~/.venvs/glacier-<new version>/bin/activate
glacier-examples ~/glacier-work-<new version>   # the examples of this release
```

or by hand:

```bash
VER=<new version>
cd ~/glacier-work
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv venv --managed-python ~/.venvs/glacier-$VER --python 3.13 && source ~/.venvs/glacier-$VER/bin/activate
uv pip sync glacier-$VER-cp313.lock.txt
glacier-fetch-data lbt                    # reuses the tables in the cache when they match
glacier-selftest
glacier-examples ~/glacier-work-$VER   # the examples of this release
glacier-utils ~/glacier-work/utils-$VER         # its tools, to read (optional)
```

**A patch release** (X.Y.Z, from 1.1.1) that changes only Python has just a new pyglacier wheel,
with the production drivers, examples and tools; the large glacier-macos wheel stays the X.Y
one. Install it as above, or update an X.Y environment in place (not while a campaign runs in
it), then copy the new drivers next to your old copy, which is never overwritten:

```bash
VER=<patch version>
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv pip sync glacier-$VER-cp313.lock.txt   # in the X.Y environment: replaces pyglacier only
glacier-selftest
glacier-examples ~/glacier-work-$VER
```

**Removing:** `rm -rf ~/.venvs/glacier-VER` (one environment),
`rm -rf ~/Library/Caches/xscape` (the LBT tables), `uv cache clean` (uv's downloads).
uv itself: `rm ~/.local/bin/uv ~/.local/bin/uvx`.

---

## Troubleshooting

| symptom | cause, fix |
|---|---|
| `zsh: command not found: uv` | open a new Terminal window, or `source ~/.local/bin/env` |
| `zsh: number expected`, `zsh: no matches found: (...)`, `fatal: Too many arguments`, `unrecognized arguments: # ...` after pasting a command with a comment | zsh, the Mac's shell, passes a pasted `# ...` on to the command: paste `setopt interactivecomments` on its own, then the block again (as the first line of the block it comes too late); for every new window, once: `echo 'setopt interactivecomments' >> ~/.zshrc` |
| `install.sh: this shell runs under Rosetta (x86_64)` | the Terminal is set to open using Rosetta: Finder → Applications → Utilities → Terminal → Get Info → untick "Open using Rosetta" |
| `install.sh: ... exists but is no environment` | `--venv` names a directory that is not an environment: another directory, or `--force` to replace it |
| `... has no wheels with a matching platform tag` | the Mac runs macOS older than 26, or has an Intel processor: update macOS; Intel Macs are not supported |
| `zsh: no matches found: pyglacier[analysis]...` | quote the argument: `"pyglacier[analysis] @ ..."` |
| `ModuleNotFoundError: No module named 'jetscape'` | the environment is not active: `source ~/.venvs/glacier-VER/bin/activate` |
| `import pyglacier` takes a source checkout, or `JobDir: not found: .../music_input` | `PYTHONPATH`, `XSCAPE` or `JETSCAPE_BUILD` set (e.g. in `~/.zshrc`): `unset PYTHONPATH XSCAPE JETSCAPE_BUILD` |
| LBT: `cannot open ... LBT-tables` | step 3 not done in this environment: `glacier-fetch-data lbt` |
| `glacier-fetch-data: ... file(s) missing or different` | an interrupted download: `rm -rf ~/Library/Caches/xscape/LBT-tables-*` and run it again |
| `glacier-examples: ... exists and is not empty` | it never overwrites: give another directory |
| `python: can't open file 'run_prod_jet.py'` | run it from `~/glacier-work/production/prod_jet` (the copy), not from elsewhere |
| `sh: ./Metropolis.e: No such file or directory`, then `Can not generate ...` | `runJetscape` (0.1.0) in a directory without 3dMCGlauber's `tables/`: use `glacier-run -w RUN_DIR -u USER_XML`. From 0.2.0 `runJetscape` stops first and says so |
| `runJetscape: ... reads files relative to the current directory` | the same: `glacier-run` (section [2.2](#22-one-xml-glacier-run)); `XSCAPE_RUN_HERE=1` runs there anyway |
| `glacier-run: ... needs modules this Mac wheel does not have`, `... automatic module setup off`, `... LHAPDF6` | the XML can't run with the wheel ([What runs with the wheel](#what-runs-with-the-wheel)); `-f` runs anyway |
| `tags of ... that the main XML ... lacks: <extraHard>` | an XML newer than the environment's X-SCAPE: install the current release |
| `ValueError: Protocol not known: osdf` | an environment older than 0.2.0, which has no pelicanfs: install the current release, or `uv pip install pelicanfs` |
| `js_osdf: No module named 'google_crc32c' ... ~/.cache/js_osdf/venv` | the same, with `tools/remote_transfer/js_osdf.py` from a copy: use `glacier-osdf` of a 0.2.0 environment |
| MUSIC slow, no GPU | inside a virtual machine or a container there is no Metal GPU: run natively in Terminal |
| `ModuleNotFoundError: ROOT` | ROOT is not in this environment (see section 1); uproot reads ROOT files |

---

## Reference

**Commands** (in the activated environment):

| command | does |
|---|---|
| `glacier-fetch-data lbt [--from DIR]` | the LBT tables into `~/Library/Caches/xscape` (`$XSCAPE_CACHE`), checked, linked into this environment; `--from` uses tables already on disk |
| `glacier-selftest` | checks the environment ([Step 4](#get-started)) |
| `glacier-examples [DEST]` | copies the examples to `DEST` (default `./examples`); never overwrites |
| `glacier-utils [DEST]` | copies GLACIER's `tools/` to `DEST` (default `./utils`); never overwrites |
| `glacier-run -w RUN_DIR -u USER_XML [-m MAIN_XML] [-f]` | X-SCAPE's `runJetscape` on a user XML in its own directory (`run_in_workdir.sh`), the XML's `../` paths made absolute in copies, checked first ([2.2](#22-one-xml-glacier-run)); e.g. 2 pp events: `glacier-run -w ~/glacier-work/runs/pp -u "$(python -c 'import xscape; print(xscape.TREE)')/config/jetscape_user.xml"` |
| `runJetscape USER_XML [MAIN_XML]` | X-SCAPE's executable with this environment's data, in the current directory (stops if the XML needs files the directory lacks) |
| `glacier-prodwizard [--preset P --machine mac_wheel --events N ...]` | plans a production: commands, rates, disk, memory, checks (`tools/prodwizard.py`; no options: the terminal UI) |
| `glacier-jobmon OUTDIR [--tui] [--watch]` | a `run_jobs.sh` production's progress, rate, ETA and failures (`tools/jobmon.py`) |
| `glacier-check-deposition DIR...` | jet jobs whose jets deposited far less than the campaign's median (`tools/check_deposition.py`) |
| `glacier-h5-inspect FILE... [--stats]` | any HDF5 file, GLACIER's formats decoded (`tools/h5_inspect.py`) |
| `glacier-osdf {login,status,ls,du,upload,download,rm} ...` | production files on the OSDF, `osdf:///fno4hic` (`tools/remote_transfer/js_osdf.py`, in this environment) |
| `glacier-upload-follow OUTBASE REMOTE [--follow] [--delete ...]` | uploads a production's finished jobs while it runs (`tools/upload_follow.py`) |
| `glacier-gcs {ls,upload,download,...} ...` | the same for Google Cloud Storage (`tools/remote_transfer/js_gcs.py`; its own environment in `~/.cache/js_gcs`) |

**Python:** `import pyglacier as js` (`import jetscape` is the same package; `js.JobDir`, `js.per_event`, the readers);
`pyglacier.paths.xscape_root()`, `build_dir()`, `main_xml()`, `examples_dir()`, `utils_dir()`;
`xscape.TREE` (the installed X-SCAPE), `xscape.PACKAGE`.

**Variables:**

| variable | default | for |
|---|---|---|
| `XSCAPE_CACHE` | `~/Library/Caches/xscape` | where `glacier-fetch-data` keeps the LBT tables |
| `XSCAPE`, `JETSCAPE_BUILD` | unset | a source build instead of the installed X-SCAPE; leave unset |
| `XSCAPE_RUN_HERE` | unset | `1`: `runJetscape` runs in the current directory even if it lacks what the XML reads there |
| `XSCAPE_EXAMPLES` | `~/glacier-work/examples` | `glacier-prodwizard --machine mac_wheel`: your copy of the examples |
| `OMP_NUM_THREADS`, `OMP_WAIT_POLICY` | all cores, active | threads per job; `passive` when several jobs share the Mac |

`PYTHIA8DATA`, `XSCAPE_DATA_DIR`, `HYDROPROGRAMPATH` and `LBT_TABLES_PATH` are set by the
environment itself for each run.
