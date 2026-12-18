# Mac (wheel)

On an Apple Silicon Mac, X-SCAPE runs natively with MUSIC on the Mac's own GPU through Metal. It comes as a Python wheel, `glacier-macos`, installed with [uv](https://docs.astral.sh/uv/) from a lock file. There is no compiler and no container involved. Docker on a Mac can't reach the GPU, so on a Mac the wheel takes the place of the [production container](https://glacier-hic.github.io/glacier/install/container/index.md); the scripts, notebooks and outputs are the same. The environment holds X-SCAPE with MUSIC (MUSIC4GPU, Metal), iSS, 3dMCGlauber, Matter, LBT, iColored and Pythia, pyglacier and its Pythonic layer, and the analysis packages (awkward, vector, fastjet, particle, hist, mplhep, matplotlib, scipy, pandas, uproot, JupyterLab), pelicanfs for `osdf://` paths, and GLACIER's production tools as commands (`glacier-prodwizard`, `glacier-jobmon`, `glacier-osdf`, ...).

**What it can't do:** rebuild X-SCAPE or the bindings (that needs the [source build](https://glacier-hic.github.io/glacier/install/source/index.md)), ROOT/PyROOT (uproot, included, reads ROOT files), and PyTorch (not in the environment). Some modules and data are not in it: [What runs with the wheel](#what-runs-with-the-wheel). Intel Macs are not supported.

## Requirements

- A Mac with Apple Silicon (M1 or later) on **macOS 26** or later (Apple menu → About This Mac).
- About 3 GB of disk, 1 GB of it uv's download cache (`uv cache clean` frees it).
- Internet access during the installation.

You do **not** need Xcode, Homebrew, conda, Docker or an Apple developer account. git is needed only to clone the analyses ([step 6](#step-6-get-the-analyses-glacier-analysis-and-analyse-the-event)): on first use macOS offers to install it with the Command Line Tools, and the analyses also come as a download.

Releases

The wheels are attached to the [glacier releases](https://github.com/glacier-hic/glacier/releases). The current release is **v1.3.0**; check that page for the latest. Each release carries three files for the Mac: the `glacier-macos` wheel (X-SCAPE, 168 MB), the `pyglacier` wheel (the Python package), and a **lock file** `glacier-<version>-cp313.lock.txt`, which names every package of the environment with its exact version and checksum. You install from the lock file, so every Mac gets exactly the same software.

**Version numbers:** a release has GLACIER's number (glacier-macos 1.3.0 = glacier `v1.3.0` = pyglacier 1.3.0), the same number as the production containers of that release (`cu126-v1.3.0`, `cu130-v1.3.0`, `cu124-v1.3.0`), which are built from the same manifest. GLACIER starts its own numbering at 1.0.0. Up to 1.9 the wheels were js-contrib's `xscape` and `pyjetscape`, on [jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos/releases) (xscape 1.9 = js-contrib `v1.9` = pyjetscape 1.9; 0.1.0 and 0.2.0 before that).

### Pasting commands into the Terminal (zsh)

Most commands on this site carry comments (`# ...`). The Mac's shell, zsh, hands a pasted comment on to the command unless its option `interactivecomments` is on: a pasted block then stops with `zsh: number expected` (or `Too many arguments`, `unrecognized arguments`) and runs nothing. Turn the option on once, then open a new Terminal window:

```bash
echo 'setopt interactivecomments' >> ~/.zshrc
```

For the window you are in, paste `setopt interactivecomments` on its own; as the first line of a longer block it comes too late (zsh reads the whole pasted block first). The installation and first-event blocks below have no comments, so they work either way.

## Install with one command

```bash
curl -LsSf https://raw.githubusercontent.com/glacier-hic/glacier/main/packaging/macos/install.sh | sh
```

The script, [`install.sh`](https://github.com/glacier-hic/glacier/blob/main/packaging/macos/install.sh), does steps 1–4 below for the latest release:

1. checks the Mac (Apple Silicon, macOS 26 or later, 3 GB free) before downloading anything;
1. installs uv, unless a recent one is already there;
1. creates the environment `~/.venvs/glacier-VER` from the release's lock file;
1. fetches the LBT tables and runs `glacier-selftest`.

It takes a few minutes (93 s on an M3 Max with a fast connection, everything downloaded) and ends with `GLACIER VER is installed in ...` and the line that activates the environment. Then, line by line, the analyses, your first event and its analysis (steps 5 and 6):

```bash
source ~/.venvs/glacier-1.3.0/bin/activate
glacier-examples ~/glacier-work
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
glacier-prod jet --events 1 --seed 1 --user-xml ~/glacier-work/production/config/AuAu_JS_tune_AA22_3d.xml --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

The `source` line is the one the script printed; it is needed in every new Terminal window. The clone of the analyses is needed once.

Options go after `sh -s --`, for example `... | sh -s -- --version 1.3.0 --examples ~/glacier-work`:

| option                      | does                                                                                                    |
| --------------------------- | ------------------------------------------------------------------------------------------------------- |
| `--version VER`             | installs this release (default: the latest on the Releases page)                                        |
| `--venv DIR`                | puts the environment in `DIR` (default: `~/.venvs/glacier-VER`)                                         |
| `--examples DIR`            | also copies the production and the examples into `DIR/production` and `DIR/examples` (never overwrites) |
| `--force`                   | deletes an existing environment first                                                                   |
| `--no-lbt`, `--no-selftest` | skips the LBT tables, the self-test                                                                     |

Running it again is safe: it reuses the environment and the LBT tables, and the lock file makes the environment exactly the release again (`--force` builds it new). Apart from the environment it writes only uv (in `~/.local/bin`; uv's installer adds that directory to your shell's `PATH`), uv's cache and Python, and the LBT tables in `~/Library/Caches/xscape`.

The steps below do the same by hand.

## Step 1: install uv

uv is Astral's Python package manager: a single program in `~/.local/bin`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then open a new Terminal window (or run `source ~/.local/bin/env`) so that `uv` is found. With Homebrew, `brew install uv` works too.

## Step 2: create the environment from the lock file

`VER` is the latest release on the [Releases page](https://github.com/glacier-hic/glacier/releases).

```bash
VER=1.3.0
mkdir -p ~/glacier-work && cd ~/glacier-work
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv venv --managed-python ~/.venvs/glacier-$VER --python 3.13
source ~/.venvs/glacier-$VER/bin/activate
uv pip sync glacier-$VER-cp313.lock.txt
```

uv downloads Python 3.13 and about 200 MB of packages, which takes seconds to a few minutes depending on the connection.

- `--managed-python` makes uv use its own Python, never one from Homebrew, conda or python.org that happens to be installed, so nothing outside the environment is used.
- `uv pip sync` installs exactly what the lock lists, hash-checked, and removes anything else.
- `source ~/.venvs/glacier-$VER/bin/activate` is needed in **every new Terminal window** where you use X-SCAPE. Your prompt then starts with `(glacier-1.3.0)`.

## Step 3: fetch the LBT tables

LBT, the jet energy-loss module, needs its scattering tables: a 240 MB download, 1.1 GB on disk. They are kept in `~/Library/Caches/xscape` and shared by all your environments.

```bash
glacier-fetch-data lbt
```

It checks every file against the release's checksums and ends with `glacier-fetch-data: LBT tables ... (checked) -> ...`. If you already have the tables on disk, `glacier-fetch-data lbt --from DIR` uses them instead of downloading.

## Step 4: check the environment

```bash
glacier-selftest
# ... image_check: all ok
python -c "import pyglacier as js; print(js.HAS_CORE, js.pyjetscape_core.MUSIC_BACKEND)"
# -> True music4gpu-metal
```

`glacier-selftest` checks the bindings, the HDF5 filters, pelicanfs, the paths to the installed X-SCAPE, the analysis packages, MUSIC's EoS table and the LBT tables, and sends one synthetic event through awkward, FastJet and mplhep. It stops at the first failure. `True` means the compiled bindings load; `music4gpu-metal` means they were built with the Metal MUSIC. The first `import` after the installation takes a little longer, because matplotlib builds its font cache once.

When an event runs, MUSIC prints the GPU it uses when it starts: `[MUSIC-GPU] Metal device: <your chip>`. There is nothing to switch on. If instead you see `[MUSIC-GPU] Metal init failed, falling back to CPU.`, MUSIC runs on the CPU; that happens inside a virtual machine or a container, so run natively in Terminal.

## Step 5: copy the examples and run one event

```bash
glacier-examples ~/glacier-work
glacier-utils ~/glacier-work/utils
glacier-prod jet --events 1 --seed 1 --user-xml ~/glacier-work/production/config/AuAu_JS_tune_AA22_3d.xml \
    --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
```

`glacier-prod jet` runs the wheel's one-stage driver from any folder, here with the XML of your copy, `~/glacier-work/production/config/` ([The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md)). `glacier-examples` copies every example into a directory of yours, to read, edit and run: the production scripts, the Pythonic examples (`pythonic/`), the toy Python modules (`python_modules/`), the production notebooks and the user XMLs. The Pythonic examples and notebooks write next to themselves, so they run from this copy; inside `~/glacier-work/production`, `glacier-prod` runs the copy's drivers, edited ones too. `glacier-utils` (optional) copies GLACIER's `tools/`, to read or adapt. The analyses are not among them: [step 6](#step-6-get-the-analyses-glacier-analysis-and-analyse-the-event). `glacier-utils` does the same for GLACIER's `tools/` (`jobmon.py`, `prodwizard.py`, `h5_inspect.py`, `remote_transfer/`, ...); you don't need the copy to use them, they are commands of the environment ([Command reference](#command-reference)). Neither ever overwrites: for a fresh copy, give a new directory.

The event is one central Au+Au collision at 200 GeV with a jet through the [one-stage chain](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md): 3dMCGlauber, Pythia, 3+1D MUSIC on the GPU, MATTER + LBT with recoils and holes (the LBT tables come with the installation), Colorless + iSS. It writes two hadron files to `~/glacier-work/out_auau/` and records its seed in `~/glacier-work/seeds_used.tsv`. What it did: [Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md).

## Step 6: get the analyses (glacier-analysis) and analyse the event

The physics analyses (RAA, the jet wake, Z+jet, bulk and flow, Pb+Pb, the Rivet analyses) live in their own repository, [glacier-analysis](https://github.com/glacier-hic/glacier-analysis). They only read production files, and this environment has everything they need, so a clone next to the examples is all it takes. Its `analysis/tutorials/first_event.py` analyses the event of step 5:

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

The clone is needed once (`git pull` in it updates the analyses).

It prints the event's record, the medium's dNch/dη and ⟨pT⟩ and the jets of the jet's hadrons, with the holes subtracted ([the output of one event](https://glacier-hic.github.io/glacier/#from-zero-to-an-analysed-event)).

Without git, download it instead: `curl -L https://github.com/glacier-hic/glacier-analysis/archive/refs/heads/main.tar.gz | tar xz -C ~/glacier-work && mv ~/glacier-work/glacier-analysis-main ~/glacier-work/glacier-analysis`. Run its scripts and notebooks from the clone, in this environment ([Analysis](#analysis)); `git -C ~/glacier-work/glacier-analysis pull` updates it. glacier-analysis needs GLACIER's readers: any GLACIER environment.

## The rules

1. **Your files live in your own directories** (e.g. `~/glacier-work`). The installed X-SCAPE inside `~/.venvs/...` is not edited; the examples run from your copy.
1. **Activate the environment** in every new Terminal window: `source ~/.venvs/glacier-VER/bin/activate`.
1. **One environment per release.** A release fixes all the software. For a campaign, keep to one release, and don't mix files of two releases, since physics fixes change results. The commits a release was built from: `cat "$(python -c 'import xscape; print(xscape.TREE)')/BUILD_INFO.txt"`.
1. **Everything finds the installed X-SCAPE by itself** (pyglacier.paths). Leave `XSCAPE`, `JETSCAPE_BUILD`, `PYTHONPATH` and `DYLD_LIBRARY_PATH` unset in this environment: they belong to a source build and would point it elsewhere.
1. **Results agree statistically, not bit for bit,** across Macs and macOS versions.

|                                                           | where                                                                                                           |
| --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| the environment                                           | `~/.venvs/glacier-VER`                                                                                          |
| the installed X-SCAPE (data, `config/`, `BUILD_INFO.txt`) | `python -c "import xscape; print(xscape.TREE)"`                                                                 |
| X-SCAPE's default parameters                              | `config/jetscape_main.xml` in that tree                                                                         |
| the production drivers and the examples                   | your copies, e.g. `~/glacier-work/production` and `~/glacier-work/examples` (`glacier-examples ~/glacier-work`) |
| the analyses                                              | your clone of glacier-analysis, e.g. `~/glacier-work/glacier-analysis` (step 6)                                 |
| GLACIER's tools (`tools/`)                                | inside the installed tree (`utils/`); your copy with `glacier-utils`                                            |
| the LBT tables                                            | `~/Library/Caches/xscape/LBT-tables-<commit>`                                                                   |

## One XML: `glacier-run`

`glacier-run` runs X-SCAPE's `runJetscape` on a user XML in a directory of its own, and takes any XML as it is: one of the installed X-SCAPE's `config/`, one of the examples, or your own.

```bash
glacier-run -w ~/glacier-work/runs/oo -u ~/glacier-work/examples/pythonic/oo_workflow.xml
glacier-run -w ~/glacier-work/runs/pp -u "$(python -c 'import xscape; print(xscape.TREE)')/config/jetscape_user.xml"
```

- It copies both XMLs into the run directory (`jetscape_main.xml`, `<name>.run.xml`; your file is not changed), with every `../` path made absolute. A `../` path with no file behind it is looked up in the installed X-SCAPE by its last parts: `../external_packages/iSS/iSS_tables` becomes its `iSS_tables`, `../config/HH_LightExcitedMesons.xml` its `config/...`. Give inputs of your own as absolute paths.
- It links the tables 3dMCGlauber and LBT read from the working directory and gives the run a private `music_input`, so several runs can go at once.
- **Before anything runs it checks the XML** and stops (exit code 3) with the reason:
  - a tag the main XML lacks: X-SCAPE would stop at the first with `User XML tag <...> is unrecognized`. Either the tag is misspelled or the XML is newer than the environment (`<extraHard>` in an environment before 0.2.0);
  - an input with no file behind it (the test hydro files, SMASH's configuration);
  - a module this wheel does not have ([below](#what-runs-with-the-wheel)), which X-SCAPE would only warn about and then run without;
  - automatic module setup turned off (`<enableAutomaticTaskListDetermination> false`): such XMLs are written for C++ test programs, and `runJetscape` would run nothing;
  - an LHAPDF6 set for Pythia (`PDF:pSet = LHAPDF6:...`), which the wheel's Pythia can't load.

`glacier-run -f ...` runs anyway.

`runJetscape USER_XML` runs X-SCAPE in the current directory, as it is. When the XML needs files there that the directory lacks (3dMCGlauber's `tables/`, MUSIC's `music_input`, `../` paths), it stops and points to `glacier-run`, rather than failing in the middle with `sh: ./Metropolis.e: No such file or directory` (`XSCAPE_RUN_HERE=1` runs it anyway). Use `glacier-run`.

## Running the productions

The productions run with the same options as on a GPU server or in the container: one job with `glacier-prod`, a campaign with `run_jobs.sh` in your copy of the examples (or `glacier-run-jobs`), the hadrons with `glacier-hadronize` ([The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md)).

**From any folder:**

```bash
# Au+Au 0-10 % with a jet: 2 events (about 40 s on an M3 Max)
glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir ~/glacier-work/prod/out

# a campaign: 20 jobs x 25 events, unique seeds, 3 jobs at a time on the GPU (its own OUTDIR)
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  glacier-run-jobs --driver jet-wake -j 3 --campaign test 20 25 0 ~/glacier-work/prod/out_test --write-particlize both

# stage 2 (hadronization) on the CPU
glacier-hadronize ~/glacier-work/prod/out -j 4 --oversample 500 --n-frag 50
```

**In the production folder:**

```bash
cd ~/glacier-work/production/prod_jet

# Au+Au 0-10 % with a jet: 2 events (about 40 s on an M3 Max)
python run_prod_jet.py --events 2 --seed 1 --write-particlize both --outdir ~/glacier-work/prod/out

# a campaign: 20 jobs x 25 events, unique seeds, 3 jobs at a time on the GPU (its own OUTDIR)
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  ./run_jobs.sh -j 3 --campaign test 20 25 0 ~/glacier-work/prod/out_test --write-particlize both

# stage 2 (hadronization) on the CPU
python run_hadronize.py ~/glacier-work/prod/out -j 4 --oversample 500 --n-frag 50
```

- **Put OUTDIR one level inside a directory of yours** (`~/glacier-work/prod/out`): every job records its seed in `OUTDIR/../seeds_used.tsv`.
- **Your own physics settings:** copy a user XML from `~/glacier-work/production/config/`, edit it and pass it with `--user-xml my.xml`.
- **Several jobs at once:** on an M3 Max, `-j 3` with `OMP_NUM_THREADS=5` and `OMP_WAIT_POLICY=passive` gave the most events per hour; aim for `-j` × threads ≈ the number of performance cores. Without `passive`, idle OpenMP threads spin and slow the other jobs down.
- **Long campaigns:** keep the Mac awake, e.g. `caffeinate -i ./run_jobs.sh ...` (or `caffeinate -i glacier-run-jobs --driver jet-wake ...`).
- **ROOT output** (`glacier-to-root` with ROOT) needs PyROOT, which this environment does not have; uproot writes and reads the ROOT files instead.
- **The extra hard scatterings, minimum bias, O+O and Ne+Ne at 5.36 TeV** (`run_prod_jet.py --extra-hard`, `--hard none`, `../config/OO_5360_jet.xml`, `NeNe_5360_jet.xml`) need the 0.2.0 environment or later. An older one stops with the unknown-tag message for `<extraHard>`: install the new release next to it.

**Plan, watch and upload with the tools.** `glacier-prodwizard` writes the launch commands for this Mac with the measured settings (machine `mac_wheel`: this environment, your copy of the examples, `run_jobs.sh`) and estimates the duration, disk and memory; it never starts jobs. `glacier-jobmon` watches the campaign.

```bash
glacier-prodwizard --preset auau_jet --machine mac_wheel --events 300 --campaign test
glacier-jobmon ~/glacier-work/prod/out_test --tui                # the campaign above, while it runs
glacier-check-deposition ~/glacier-work/prod/out_test
glacier-upload-follow ~/glacier-work/prod/out_test AuAu_test --follow   # its finished jobs, to the OSDF
```

`mac_wheel` takes the environment from `$VIRTUAL_ENV` (default the newest `~/.venvs/glacier-<version>`) and the production from `$XSCAPE_EXAMPLES/production` (default `~/glacier-work`, the `glacier-examples` copy); inside this environment the wizard picks it by itself. The rates are the M3 Max's. The tools and their options: [Tools](https://glacier-hic.github.io/glacier/reference/tools/index.md); the OSDF: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/#on-a-mac).

The productions themselves: [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md), [Au+Au jets (one stage)](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), [Z+jet and other systems](https://glacier-hic.github.io/glacier/run/zjet-other/index.md), [Extra hard scatterings](https://glacier-hic.github.io/glacier/run/extra-hard/index.md).

## Your own scripts and Python modules

Put your script and its user XML in a directory of yours, starting from a copy of `examples/pythonic/oo_workflow.py` and `oo_workflow.xml` (`oo_workflow.py` takes any user XML with `--xml`). The skeleton every such script has:

```python
# ~/glacier-work/mine/my_job.py
import os
import pyglacier as js
from pyglacier.hadrons_h5 import HadronH5Writer

out = os.path.expanduser("~/glacier-work/out_mine")
with js.JobDir(out, os.path.expanduser("~/glacier-work/mine/my_job.xml")) as job:  # private working dir
    with js.per_event(job.main_xml, job.user_xml) as driver, \
         HadronH5Writer(f"{out}/my_job_hadrons.h5", tag="jet_frag", n_samples=1) as h5:
        for i in driver.events():                                         # one iteration per event
            jets = driver.hadronization_manager.hadron_array()
            h5.append_unit(jets.to_dict(), unit=i, event=i)
            print(i, len(jets), "jet hadrons")
```

`js.JobDir(out_dir, user_xml)` copies your XML to `out_dir/`, points it at the installed X-SCAPE's tables, runs the job in a private directory `out_dir/work/<name>` and removes it after a successful run. Inside the `with` block the current directory is that working directory, so use absolute output paths. Details: [The Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md).

**Physics modules in Python** (a hard process, energy loss, hadronization, an afterburner, a writer) run inside X-SCAPE's event loop with this environment as it is, next to the C++ modules. Start from `examples/python_modules/` (`python run_by_hand_pythonic.py --style new`) and read [Writing modules in Python](https://glacier-hic.github.io/glacier/python/modules/index.md).

**More Python packages:** `uv pip install seaborn`. A later `uv pip sync` (of the same or a new lock) removes them again, so keep your additions in a file and run `uv pip install -r my_packages.txt` after each sync. Don't change numpy or h5py this way.

## Analysis

The same environment is an analysis environment; analysis needs no GPU. The analyses run from your clone of glacier-analysis ([step 6](#step-6-get-the-analyses-glacier-analysis-and-analyse-the-event)), for example the jet and wake observables of the two Au+Au events above:

```bash
cd ~/glacier-work/glacier-analysis
python analysis/wake_hadrons.py ~/glacier-work/prod/out -o wake_hadrons.h5
python env/check_env.py ~/glacier-work/prod/out           # the packages, and every file of a production
```

The installed `pyglacier` points them at the wheel's drivers, so the scripts that make their own input files run the wheel's X-SCAPE on the Mac's GPU, with no `JS_EXAMPLE` to set. An analysis of your own builds on the same readers: [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md). Notebooks to start from:

| notebook                                                              | where                       | reads                                                                         |
| --------------------------------------------------------------------- | --------------------------- | ----------------------------------------------------------------------------- |
| `pythonic/oo_workflow.ipynb` (sections 4–6)                           | your copy of the examples   | the hadron files of your own run                                              |
| `pythonic/oo_analysis.ipynb`                                          | your copy of the examples   | the O+O hadron files streamed from the OSDF (pelicanfs is in the environment) |
| `examples/analysis/jet_wake.ipynb`                                    | your copy of the examples   | a pair file and its hadron files                                              |
| `analysis/tutorials/hadron_distributions.ipynb`, `jet_fastjet*.ipynb` | your glacier-analysis clone | a production directory                                                        |
| `analysis/bulk/` (`bulk_obs.py`, notebooks)                           | your glacier-analysis clone | Nch, [pT] and vₙ of extras or minimum-bias files                              |

`osdf://` paths work as they are (`fsspec`, `uproot`, `h5py` through pelicanfs), and `glacier-osdf download` fetches whole productions: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md). `glacier-h5-inspect FILE.h5` shows any HDF5 file, with GLACIER's formats decoded.

To analyse on another computer (Linux, an Intel Mac, a cluster) you need only the Python package, not X-SCAPE: see [the analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/#without-a-checkout-the-pyglacier-wheel).

3D visualization is not in the wheel

The wheel has neither PyVista nor the [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/index.md) scripts (`wake_pyvista.py`, `hydro_jet_particles_pyvista.py`). For movies of the medium, the jet wake and the hadrons, create the [analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md) next to this one, from your glacier-analysis clone (it clones glacier, and glacier-contrib for the scripts): `~/glacier-work/glacier-analysis/env/setup_analysis_env.sh --python /opt/homebrew/bin/python3` (a Python 3.10 or later; Apple's `python3` is 3.9). Its visualization stack is installed by default. [How, step by step](https://glacier-hic.github.io/glacier/contribs/visualization/#requirements).

## Jupyter and VS Code

```bash
source ~/.venvs/glacier-VER/bin/activate
cd ~/glacier-work                      # the examples and your glacier-analysis clone side by side
jupyter lab
```

JupyterLab opens in your browser. Notebooks run with the environment's Python ("Python 3 (ipykernel)"), and simulations in a notebook use the GPU as scripts do. Stop it with Ctrl-C twice in the Terminal.

**VS Code:** open `~/glacier-work`, then "Python: Select Interpreter" (for notebooks also "Select Kernel") and choose `~/.venvs/glacier-VER/bin/python`.

## Command reference

In the activated environment:

| command                                                  | does                                                                                                                                                                                                                                                  |
| -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `glacier-fetch-data lbt [--from DIR]`                    | the LBT tables into `~/Library/Caches/xscape` (or `$XSCAPE_CACHE`), checked and linked into this environment                                                                                                                                          |
| `glacier-selftest`                                       | checks the environment: bindings, HDF5 filters, pelicanfs, paths, analysis packages, EoS table, LBT tables, one synthetic event                                                                                                                       |
| `glacier-examples [DEST]`                                | copies the examples to `DEST` (default `./examples`); never overwrites                                                                                                                                                                                |
| `glacier-utils [DEST]`                                   | copies GLACIER's `tools/` to `DEST` (default `./utils`); never overwrites                                                                                                                                                                             |
| `glacier-prod NAME [options]`                            | one production job from any folder: `jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `hydro`, `isr`; `--list`; inside your copy of `production/`, its drivers ([The run commands](https://glacier-hic.github.io/glacier/run/commands/#1-one-job-a-driver)) |
| `glacier-run-jobs [--driver NAME] ...`                   | a campaign of a driver, `-j P` at a time, resumable: `run_jobs.sh` from any folder                                                                                                                                                                    |
| `glacier-hadronize OUTDIR`, `glacier-rehadronize MODE F` | the hadrons of a campaign's particlize files; a jet file's jets again ([Hadronization](https://glacier-hic.github.io/glacier/run/hadronization/index.md))                                                                                             |
| `glacier-to-root`, `glacier-to-hepmc3`                   | hadron files to ROOT (uproot) and HepMC3                                                                                                                                                                                                              |
| `glacier-run -w RUN_DIR -u USER_XML [-f]`                | X-SCAPE's `runJetscape` on any user XML, in a directory of its own; checks the XML first ([above](#one-xml-glacier-run))                                                                                                                              |
| `runJetscape USER_XML`                                   | X-SCAPE's executable with this environment's data, in the current directory; stops if the directory lacks what the XML needs                                                                                                                          |
| `glacier-prodwizard`                                     | plans a production (`tools/prodwizard.py`; `--machine mac_wheel`)                                                                                                                                                                                     |
| `glacier-jobmon OUTDIR`                                  | watches a `run_jobs.sh` production (`tools/jobmon.py`; `--watch`, `--tui`)                                                                                                                                                                            |
| `glacier-check-deposition DIR`                           | flags Au+Au jet jobs with far too little deposition (`tools/check_deposition.py`)                                                                                                                                                                     |
| `glacier-h5-inspect FILE.h5`                             | any HDF5 file, GLACIER's formats decoded (`tools/h5_inspect.py`)                                                                                                                                                                                      |
| `glacier-osdf`                                           | `ls`, `du`, `download`, `upload`, `rm` on the OSDF, `osdf:///fno4hic` (`tools/remote_transfer/js_osdf.py`), in this environment                                                                                                                       |
| `glacier-upload-follow OUTBASE REMOTE`                   | uploads a running production's finished jobs to the OSDF (`tools/upload_follow.py`)                                                                                                                                                                   |
| `glacier-gcs`                                            | the same transfers for Google Cloud Storage (`tools/remote_transfer/js_gcs.py`); makes its own environment in `~/.cache/js_gcs` on first use; needs a service-account key                                                                             |

The tool commands run the copies of the `tools/` scripts installed with the wheel, with the same options; `--help` shows them under the command's name. Every command and where else it is: [Commands](https://glacier-hic.github.io/glacier/reference/commands/index.md).

## What runs with the wheel

The wheel is built without ROOT, HepMC, SMASH, CLVisc, IPGlasma and PyTorch (the 2+1D FNO hydro; the 3+1D FNO hydro runs, on MLX: [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md)); its Pythia has no LHAPDF6, and Martini's data and X-SCAPE's test hydro files are not installed. `glacier-run` names what an XML needs of these and stops. For them use the [production container](https://glacier-hic.github.io/glacier/install/container/index.md) or a [source build](https://glacier-hic.github.io/glacier/install/source/index.md).

|                                               | runs                                                                                                                                                                                                                                                                                                                    | does not run (why)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **productions**                               | `prod_hydro/run_prod.py`, `prod_jet/run_prod_jet.py` (also `--extra-hard`, `--hard none`, the 5.36 TeV O+O and Ne+Ne XMLs), `run_prod_vacuum.py`, `hadronize.py`, `run_hadronize.py` (`glacier-hadronize`), `prod_isr/run_prod_oo_isr.py`, `run_jobs.sh`, `glacier-rehadronize`                                         | `glacier-to-root` with ROOT (PyROOT)                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| **examples**                                  | `pythonic/` (scripts and both notebooks), `python_modules/`, `per_event_loop.py`, `python_bulk_h5_writer.py`, `inspect_bulk_info.py`, `python_bulk_root_writer.py` (uproot); the analyses of [glacier-analysis](https://glacier-hic.github.io/glacier/install/analysis-env/#the-mac-wheel), cloned next to the examples | `python_fno_test.py` (PyTorch), `python_fast_bulk_root_writer.py`, `validate_h5_vs_root.py`, `examples/validation/music_cpu_gpu_hydro.py` (a CPU MUSIC), `examples/validation/hadro_compare/run_hadro_compare.sh` (two builds); of glacier-analysis: `analysis_root/` (ROOT), the movie step of `analysis/zjet/test/make_data.sh` (Visualization)                                                                                                                                                     |
| **X-SCAPE's test XMLs** (installed `config/`) | `jetscape_user.xml`, `_MUSIC`, `_DIS`, `_photoproduction`, `_twostagehydro`, `_brick_hybrid_hadronization`, `_OO_ISR_MatterLBT_iColored`, `_FSFileTest` (TRENTo + free streaming + MUSIC)                                                                                                                               | the rest: the HepMC writer (`_rMatterLbt`, `_root_test`; `-f` runs them without it), ROOT writers (`BulkFastTest/`, `_dAu3d`), SMASH (`_AA_dukeTune`, `_sims` too), CLVisc, IPGlasma, test hydro files (`_HydroFile`, `_PbPb_hard_nPDF`; `_AA_dukeTune_InitialFromFile` reads `/data`), LHAPDF6 (`_nPDF_test`), automatic module setup off (`FVvsMUSIC/`, `_iMATTERMCGlauber*`, `_MUSICMainClockTest`, `_SMASH*`, `_test`); `_MCGlauberMUSIC` and `3D/` use a tag no main XML has (`<nEvents_MCGla>`) |

## Updating and removing

**A new release** goes into a new environment next to the old one, so a running campaign keeps its software. With the script (the latest release, or `sh -s -- --version VER`):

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
glacier-fetch-data lbt                    # reuses the cached tables when they match
glacier-examples ~/glacier-work-$VER   # the examples of this release
```

The analyses update on their own: `git -C ~/glacier-work/glacier-analysis pull`.

**A patch release** (X.Y.Z, from 1.1.1) that changes only Python has just a new pyglacier wheel, with the production drivers, examples and tools; the large glacier-macos wheel stays the X.Y one. Install it as above, or update an X.Y environment in place (not while a campaign runs in it), then copy the new drivers next to your old copy, which is never overwritten:

```bash
VER=<patch version>
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv pip sync glacier-$VER-cp313.lock.txt   # in the X.Y environment: replaces pyglacier only
glacier-selftest
glacier-examples ~/glacier-work-$VER
```

**Removing:**

```bash
rm -rf ~/.venvs/glacier-VER               # one environment
rm -rf ~/Library/Caches/xscape           # the LBT tables
uv cache clean                           # uv's downloads
rm ~/.local/bin/uv ~/.local/bin/uvx      # uv itself
```

## Troubleshooting

| symptom                                                                                                                                                     | cause and fix                                                                                                                                                                                                                                                        |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `zsh: command not found: uv`                                                                                                                                | open a new Terminal window, or `source ~/.local/bin/env`                                                                                                                                                                                                             |
| `zsh: number expected`, `zsh: no matches found: (...)`, `fatal: Too many arguments`, `unrecognized arguments: # ...` after pasting a command with a comment | zsh, the Mac's shell, passes a pasted `# ...` on to the command: paste `setopt interactivecomments` on its own, then the block again (as the first line of the block it comes too late); for every new window, once: `echo 'setopt interactivecomments' >> ~/.zshrc` |
| `install.sh: this shell runs under Rosetta (x86_64)`                                                                                                        | Terminal is set to open using Rosetta: Finder → Applications → Utilities → Terminal → Get Info → untick "Open using Rosetta"                                                                                                                                         |
| `install.sh: ... exists but is no environment`                                                                                                              | `--venv` names a directory that is not an environment: give another directory, or `--force` to replace it                                                                                                                                                            |
| `... has no wheels with a matching platform tag`                                                                                                            | macOS older than 26, or an Intel Mac: update macOS; Intel Macs are not supported                                                                                                                                                                                     |
| `zsh: no matches found: pyglacier[analysis]...`                                                                                                             | quote the argument: `"pyglacier[analysis] @ ..."`                                                                                                                                                                                                                    |
| `ModuleNotFoundError: No module named 'pyglacier'` (or `'jetscape'`)                                                                                        | the environment is not active: `source ~/.venvs/glacier-VER/bin/activate`                                                                                                                                                                                            |
| `import pyglacier` picks up a source checkout, or `JobDir: not found: .../music_input`                                                                      | `PYTHONPATH`, `XSCAPE` or `JETSCAPE_BUILD` set (e.g. in `~/.zshrc`): `unset PYTHONPATH XSCAPE JETSCAPE_BUILD`                                                                                                                                                        |
| LBT: `cannot open ... LBT-tables`                                                                                                                           | step 3 not done for this environment: `glacier-fetch-data lbt`                                                                                                                                                                                                       |
| `glacier-fetch-data: ... file(s) missing or different`                                                                                                      | an interrupted download: `rm -rf ~/Library/Caches/xscape/LBT-tables-*` and run it again                                                                                                                                                                              |
| `glacier-examples: ... exists and is not empty`                                                                                                             | it never overwrites: give another directory                                                                                                                                                                                                                          |
| `python: can't open file 'run_prod_jet.py'`                                                                                                                 | run it from your copy, `~/glacier-work/production/prod_jet`                                                                                                                                                                                                          |
| MUSIC slow, no GPU                                                                                                                                          | inside a virtual machine or a container there is no Metal GPU: run natively in Terminal                                                                                                                                                                              |
| `ModuleNotFoundError: No module named 'pyglacier'` in a glacier-analysis script, or `AttributeError: module 'jetscape.hadrons_h5' has no attribute ...`     | the environment is older than the readers glacier-analysis needs: glacier-analysis's main runs on GLACIER (`pyglacier`), so install the current GLACIER release; with a 1.9 environment check out glacier-analysis's tag `v1.9`                                      |
| `ModuleNotFoundError: ROOT`                                                                                                                                 | ROOT is not part of this environment; uproot reads ROOT files                                                                                                                                                                                                        |
| `sh: ./Metropolis.e: No such file or directory` (3dMCGlauber), from `runJetscape`                                                                           | an environment before 0.2.0, run in a directory without `tables/`: use `glacier-run -w RUN_DIR -u USER_XML`                                                                                                                                                          |
| `runJetscape: ... reads files relative to the current directory`                                                                                            | the same, caught: use `glacier-run`                                                                                                                                                                                                                                  |
| `User XML tag <extraHard> is unrecognized`, or `glacier-run: tags of ... that the main XML lacks`                                                           | the XML is newer than the environment (the extra hard scatterings need 0.2.0), or a tag is misspelled: install the current release                                                                                                                                   |
| `glacier-run: ... needs modules this Mac wheel does not have`                                                                                               | the XML uses ROOT, SMASH, CLVisc, IPGlasma or HepMC: [What runs with the wheel](#what-runs-with-the-wheel)                                                                                                                                                           |
| `glacier-run: ... turns automatic module setup off`                                                                                                         | an XML of an X-SCAPE C++ test program: run it with its program in a source build                                                                                                                                                                                     |
| JobDir / `enter_workdir` raise `XMLProblem`                                                                                                                 | the same checks from Python, before X-SCAPE starts: the message names the tags or inputs                                                                                                                                                                             |
| `ValueError: Protocol not known: osdf`                                                                                                                      | an environment before 0.2.0 has no pelicanfs: install the current release (or `uv pip install pelicanfs`)                                                                                                                                                            |
| `AttributeError: 'Client' object has no attribute 'info'` on an `osdf://` path                                                                              | installed after 2026-11-02, the environment has aiowebdav2 1.x, which pelicanfs (up to 1.5.0) cannot use: `uv pip install "aiowebdav2<1"` in the wheel's environment                                                                                                 |

The same guide, with every detail: [`packaging/macos/README.md`](https://github.com/glacier-hic/glacier/blob/main/packaging/macos/README.md) (js-contrib's wheels up to 1.9: [jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos)).

## Next: run your first event

You ran one event in step 5; [Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md) explains what it did, what the output files hold and where to go from there.
