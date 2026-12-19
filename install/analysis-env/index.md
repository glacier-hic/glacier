# Analysis environment

The analyses run from a clone of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis), the repository of the physics analyses (RAA, the jet wake, Z+jet, bulk and flow, O+O, Pb+Pb, the ROOT readers and the Rivet analyses), split from js-contrib with their history. They read the production files through GLACIER's readers, the `pyglacier` package (`import jetscape` is the same package, the name up to js-contrib v1.9), so they need no GPU, no X-SCAPE build, no compiled pyjetscape_core, no conda and no ROOT. This page sets up the **analysis venv**, a plain Python venv for any computer with Python 3.10 or later; the Mac wheel and the production container carry the same analysis packages.

## The three environments

Each of them has the analysis packages (pyglacier's `analysis` extra: the HDF5 readers, uproot and awkward, FastJet, vector, particle, hist, mplhep, scipy, pandas, Jupyter, pyhepmc, and pelicanfs for `osdf://` files). In each, you work from a clone of glacier-analysis:

| environment                       | for                                                                                                                                                                 | how                                                                                              |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| **the analysis venv**             | any computer: you get the files (from a disk or the [OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md)), or analyse on a laptop and simulate elsewhere | `env/setup_analysis_env.sh` of the clone, [below](#1-make-the-venv)                              |
| **the Mac wheel** (glacier-macos) | a Mac that also runs the productions                                                                                                                                | its venv already has the packages: [clone and run](#the-mac-wheel)                               |
| **the production container**      | a Linux machine or cluster with the image                                                                                                                           | the image has the packages (not its `-slim` tags): [mount your clone](#the-production-container) |

A **GLACIER source build** (for developers, the fourth setup) works too, from its conda environment, in one of two ways: [below](#a-glacier-source-build).

The scripts that also make their input files (`AuAu-RHIC/run_validation.sh`, the `make_data.sh` scripts, `OO-RHIC/oo_bias.py`, ...) run GLACIER's production drivers. They find them in `$JS_EXAMPLE` (a glacier checkout's `production/`), else through the installed `pyglacier` package, which knows its own drivers: in the venv the glacier clone the setup made, in the wheel and the image their own copy.

## What works in it, and what doesn't

| works                                                                                                                                 | doesn't                                                                                         |
| ------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| every HDF5 file of a production: pair, particlize and hadron files (pyglacier.hadrons_h5, pyglacier.particlize_h5, pyglacier.showers) | anything that runs X-SCAPE: `run_prod_jet.py`, `run_jobs.sh`                                    |
| `glacier-to-root` (hadron files → ROOT ntuples, written with uproot) and reading ROOT files with uproot                               | re-hadronization (`hadronize.py`, `run_hadronize.py`): iSS and Pythia live in the compiled core |
| the analysis scripts and notebooks of glacier-analysis, `jet_wake.ipynb`, the FastJet tutorials                                       | the ROOT macros and the C++ reader, unless ROOT is added ([below](#root-next-to-it))            |
| the visualization of stored files (`wake_pyvista.py`, `hydro_jet_particles_pyvista.py --file`)                                        | the visualization of a live event                                                               |

`pyglacier.HAS_CORE` is `False` in this venv. That is expected: every reader works without the compiled core.

Decays when reading and HepMC3 files

The readers decay files stored at the base level (the productions' default) when reading ([Analyse](https://glacier-hic.github.io/glacier/analysis/index.md), the box at the top). That needs a decayer: the compiled one (`HadronDecayer` in `pyjetscape_core`) or, without the compiled core, Pythia's Python module, which the setup installs (not with `--no-pythia`). Where neither exists, read the files as stored (`decay_to=None`, `--decay-to stored`, `DECAY_TO=stored`); a base-level file otherwise stops with an ImportError that says so. Older files need no decayer.

| environment                                | decays base-level files with                                                                                                                    | HepMC3 (`pyhepmc`)                |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| production container                       | the compiled decayer (Pythia 8.312)                                                                                                             | included                          |
| Mac wheel (glacier-macos, macOS 26)        | the compiled decayer (Pythia 8.310, bundled)                                                                                                    | included in `pyglacier[analysis]` |
| this venv, Linux x86-64                    | `pythia8mc` 8.312.1, the container's Pythia: the same decays (Python 3.9–3.13)                                                                  | included                          |
| this venv, Apple-silicon macOS 15 or later | `pythia8mc` 8.318.3 (Python 3.9–3.14)                                                                                                           | included                          |
| this venv, **Linux aarch64** (e.g. a GB10) | none: no `pythia8mc` wheel. Use the [production container](https://glacier-hic.github.io/glacier/install/container/index.md), or read as stored | included                          |

Different Pythia versions decay equally well but not hadron for hadron alike. The HepMC3 files record which decayer and version ran (run attributes `js_decay_backend`, `js_decay_pythia_version`); in Python, `Hadrons.decay_info` and `Decayer.info()` say it. Readers and the [HepMC3 converter](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md) in one environment always agree. Check the decayer and its version, and run the decay tests of the glacier the venv uses:

```bash
python -c "from pyglacier.decays import Decayer; print(Decayer('standard').info())"
cd "$(python -c 'from pyglacier import paths; print(paths.pyjetscape_dir().parent)')"
python -m pytest -q tests/pyglacier/test_decays.py tests/pyglacier/test_read_decays.py
```

## 1. Make the venv

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git
cd glacier-analysis
env/setup_analysis_env.sh
```

The script

1. creates the venv (default `~/.venvs/glacier_analysis`; give another directory as the first argument). Re-running it on an existing venv updates it;
1. clones the glacier repository into the venv (`VENV/src/glacier`, at `$GLACIER_REF`, default `main`; `GLACIER_REF=v1.3.0` for a release), or takes your checkout with `--glacier DIR`;
1. installs that checkout's pyglacier (`python/`) in editable mode with its extras: `analysis` (pelicanfs for the OSDF among them), `viz` (pyvista and vtk, on by default) and `pythia` (Pythia's Python module, where a wheel exists), plus glacier-analysis's own `env/requirements_extra.txt`, about 1.6 GB in total. The production image and the Mac wheel install the same lists;
1. downloads MUSIC's two hotQCD EoS tables (3.2 MB each, md5-checked) into the venv: EOS 91 (SMASH hadron list, the current productions) and EOS 9 (UrQMD, older files). It sets `MUSIC_EOS_TABLE` in its `activate` script to the EOS 9 file; the tools take the table of a file's EOS from the same directory. The pair files store the energy density, not the temperature; `jet_wake.ipynb`, `analysis/wake_*.py` and the visualization use the table to convert e → T;
1. runs `env/check_env.py`.

Nothing outside the venv directory is written, except a Jupyter kernel spec if you ask for one.

## 2. Activate and check

```bash
source ~/.venvs/glacier_analysis/bin/activate
python env/check_env.py /path/to/out          # opens every file of a production directory
python analysis/tutorials/first_event.py /path/to/out_auau # the first event (one Au+Au event)
```

`check_env.py` checks the packages, the Blosc filter (the HDF5 files are Blosc-compressed and don't open without `hdf5plugin`), PyROOT if present, the EoS table and off-screen rendering. With a directory it opens its pair, hadron and ROOT files. Two flags:

| flag            | does                                                    |
| --------------- | ------------------------------------------------------- |
| `--no-render`   | skips the off-screen rendering test                     |
| `--remote-test` | also reads one public object over `gs://` and `osdf://` |

## 3. Options

```bash
env/setup_analysis_env.sh [VENV_DIR] [options]
```

| option                   |                                                                                                                                                                                                                                                                                 |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--uv`                   | create the venv and install with [uv](https://docs.astral.sh/uv/): much faster (uv must be on `PATH`)                                                                                                                                                                           |
| `--python PY`            | the interpreter for the venv (default `python3`; 3.10 or later). On a Mac `python3` is often Apple's 3.9: `--python /opt/homebrew/bin/python3`                                                                                                                                  |
| `--glacier DIR`          | the glacier checkout whose readers (pyglacier, `python/`) are installed (default `$GLACIER`, else a clone at `$GLACIER_REF` in the venv)                                                                                                                                        |
| `--js-contrib DIR`       | stops with a pointer: js-contrib up to v1.9 takes glacier-analysis's tag `v1.9` (`git checkout v1.9`), whose script installs that js-contrib's PyJetscape                                                                                                                       |
| `--no-viz`               | leave out pyvista/vtk/ffmpeg (about 0.6 GB of the 1.6 GB)                                                                                                                                                                                                                       |
| `--no-pythia`            | leave out Pythia's Python module (`pythia8mc`); the readers then cannot decay base-level files when reading                                                                                                                                                                     |
| `--with-fasthydro`       | also install [FastHydro](https://glacier-hic.github.io/glacier/contribs/fasthydro/index.md) (glacier-contrib, at the commit glacier's manifest pins), for FastHydro's own files and readers; **not needed for the production files**. Its solver also needs `pip install torch` |
| `--system-site-packages` | let the venv see the packages of the Python it is made from, e.g. PyROOT of a conda env ([ROOT](#root-next-to-it)); on an existing venv it switches this on                                                                                                                     |
| `--with-gcs`             | add Google Cloud Storage (`gcsfs`, `google-cloud-storage`, the `gcs` extra): `gs://` URLs for fsspec, h5py and uproot                                                                                                                                                           |
| `--no-pelican`           | ignored: pelicanfs (`osdf://` and `pelican://` URLs) is part of the analysis list since 2026-11                                                                                                                                                                                 |
| `--eos-table PATH`       | copy the EoS tables from `PATH` (an `EOS/hotQCD` directory of a MUSIC or X-SCAPE build, or one of its `.dat` files) instead of downloading them; a table not found there is downloaded                                                                                          |
| `--no-eos`               | neither download nor copy them                                                                                                                                                                                                                                                  |
| `--kernel NAME`          | register a Jupyter kernel `NAME` for the venv (for VS Code or a JupyterLab elsewhere)                                                                                                                                                                                           |
| `--check DIR`            | at the end, open the production files in `DIR`                                                                                                                                                                                                                                  |

Full description: [`env/README.md`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/README.md) of glacier-analysis and `env/setup_analysis_env.sh --help`.

## The Mac wheel

The [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md)'s venv has the analysis packages (`glacier-macos` requires `pyglacier[analysis]`) and its own production drivers and configs (inside the wheel). Clone glacier-analysis and run from the clone in that venv:

```bash
source ~/.venvs/glacier-<version>/bin/activate
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
cd ~/glacier-work/glacier-analysis && python analysis/wake_hadrons.py /path/to/out -o wake_hadrons.h5
```

The installed `pyglacier` points the analyses at the wheel's drivers, so no `JS_EXAMPLE` is needed; the scripts that make data run them with the wheel's X-SCAPE on the Mac's GPU. The wheel has no PyVista: for the [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/index.md) on a Mac, make the analysis venv next to it.

## The production container

The [image](https://glacier-hic.github.io/glacier/install/container/index.md) has the analysis packages (pyglacier's `analysis` extra; not the `-slim` tags, which hold the production only) and its own glacier (`/opt/glacier`), but not the analyses. Clone glacier-analysis on the host into the directory you mount at `/work`, so that the results land in your clone, and mount the production files next to it:

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v /data:/data:ro \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126-v1.3.0 \
  python analysis/wake_hadrons.py /data/out -o wake_hadrons.h5
```

Inside, the image's `pyglacier` points the analyses at the image's drivers, so no `JS_EXAMPLE` is needed; the scripts that make data run the image's drivers and write into `--out` / `$OUT` (your clone's `runs/`, or a mounted folder). With Apptainer, `--bind` instead of `-v`. More, with Jupyter and Apptainer: [Production container](https://glacier-hic.github.io/glacier/install/container/#7-the-analyses-glacier-analysis-and-analysis-without-a-gpu) and [`README_Container_Usage.md`](https://github.com/glacier-hic/glacier/blob/main/packaging/container/README_Container_Usage.md).

## A GLACIER source build

A [source build](https://glacier-hic.github.io/glacier/install/source/index.md)'s install script installs its checkout's `pyglacier` package and glacier-contrib into the conda environment (`js_fno`) as editable packages (B below, already done), and `pyglacier.paths` finds the checkout's `production/` and build: the analyses run in it as they are, with no `use_tree.sh`. To use another checkout in a shell (a second one, a worktree, another build directory), A points that shell at it:

**A. `use_tree.sh`, per shell.** It points the current shell at one tree, in front of the installed one, and installs nothing:

```bash
conda activate js_fno
source ~/glacier-analysis/env/use_tree.sh ~/other-glacier          # [BUILD_DIR], default external/xscape/build_gpu
cd ~/glacier-analysis && python analysis/wake_hadrons.py /path/to/out -o wake_hadrons.h5
```

It sets `PYTHONPATH` (the checkout's `python/` and glacier-contrib's FastHydro, from `external/glacier-contrib`; glacier-analysis after its PR #16 for GLACIER 1.3), `JS_EXAMPLE` (its `production/`: the drivers and configs the data-making scripts run) and `JETSCAPE_BUILD`. Source it again with another checkout to switch (a production checkout, a worktree); it works in bash and zsh. The analysis packages come from that environment: add missing ones with conda, not pip, which may replace the numpy the checkout's `pyjetscape_core` is built against.

**B. Installed once, editable** (what the install script did for its tree; for another tree, or after `JS_FNO_NO_EDITABLE=1`). Only its Python files; the compiled core stays in the tree:

```bash
conda activate js_fno
pip install --no-deps -e glacier/python
```

Then `import pyglacier` works in every shell of that env, and `pyglacier.paths` gives the analyses that tree's drivers and build, with no `JS_EXAMPLE`. Two cautions:

- `--no-deps`: without it pip installs pyglacier's dependencies and may replace the numpy (and h5py) the tree's `pyjetscape_core` is built against.
- It ties the env to that one checkout: a second one (a worktree) would still import the installed one's readers. `use_tree.sh` (or `PYTHONPATH`) comes first and overrides it for a shell; `pip uninstall pyglacier` takes it out again.

glacier-analysis needs GLACIER (the readers' `read_units`, `kinematics`, `jets` and `stitching`): with an older tree, `analysis/common` stops with a message that says so.

## ROOT next to it

ROOT isn't needed: `glacier-to-root` falls back to uproot, and the ntuples hold the same hadrons. You want ROOT for PyROOT and RDataFrame, the `root` prompt and browser, the ROOT macros and the C++ reader of glacier-analysis's `analysis_root/`, or the `--bits-p`/`--bits-x` options of `glacier-to-root`. A venv sees ROOT only when it is made **from the Python that ROOT was built for**, with `--system-site-packages`.

**conda with ROOT + the venv (tested):**

```bash
# 1. conda, once (skip if you have it): Miniforge, conda-forge by default
curl -fLO "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash "Miniforge3-$(uname)-$(uname -m).sh" -b -p ~/miniforge3
source ~/miniforge3/bin/activate

# 2. an env with ROOT (ROOT >= 6.34 reads the RNTuple files glacier-to-root writes)
conda create -n root -c conda-forge "root>=6.34"
conda activate root

# 3. the venv, from this env's Python
cd glacier-analysis
env/setup_analysis_env.sh ~/.venvs/glacier_analysis_root --system-site-packages
```

`check_env.py` then prints `ok PyROOT 6.xx ... writes with ROOT`. Afterwards PyROOT works from the venv alone; for the `root` prompt and compiled macros, `conda activate root` (without it ACLiC doesn't find the system headers: `'assert.h' file not found`):

```bash
source ~/.venvs/glacier_analysis_root/bin/activate
EX=$(python -c 'from pyglacier import paths; print(paths.production_dir())')   # GLACIER's production/
glacier-to-root /path/to/out -j 4

conda activate root
root -l -b -q 'analysis_root/hadron_distributions.C+("/path/to/out")'      # in glacier-analysis
```

The same works with any other ROOT that has PyROOT (LCG/CVMFS, Homebrew, a source build): make the venv from the `python3` in which `import ROOT` works, with `--python "$(which python3)" --system-site-packages`.

**one conda env with everything (untested):**

```bash
cd glacier-analysis
conda env create -f env/environment.yml    # env "glacier_analysis"
conda activate glacier_analysis
pip install --no-deps -e /path/to/glacier/python   # the readers (a glacier checkout)
python env/check_env.py /path/to/out
```

Everything comes from conda-forge except the scikit-hep `fastjet` and pyglacier (editable). The EoS tables are not part of it; add them with

```bash
mkdir -p "$CONDA_PREFIX/share/music_eos/hotQCD"
for t in binary SMASH_binary; do                         # EOS 9 and EOS 91
  curl -fL -o "$CONDA_PREFIX/share/music_eos/hotQCD/hrg_hotqcd_eos_$t.dat" \
    https://api.bitbucket.org/2.0/repositories/wayne_state_nuclear_theory/hotqcd/src/main/hrg_hotqcd_eos_$t.dat
done
conda env config vars set MUSIC_EOS_TABLE="$CONDA_PREFIX/share/music_eos/hotQCD/hrg_hotqcd_eos_binary.dat"
conda activate glacier_analysis                               # again, to pick up the variable
```

More on ROOT, RDataFrame and the C++ reader: [ROOT and C++](https://glacier-hic.github.io/glacier/analysis/root/index.md).

## FastJet

|           | Python                                                                                                                   | C++ (ROOT macros, programs)                                                                                                        |
| --------- | ------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| package   | scikit-hep `fastjet` (the FastJet library is in the wheel): the classic SWIG interface and the array (awkward) interface | conda-forge `fastjet-cxx` (FastJet, `fastjet-config`) and `fastjet-contrib` (fjcontrib as one library, `libfastjetcontribfragile`) |
| install   | already in the venv                                                                                                      | `conda install -c conda-forge fastjet-cxx fastjet-contrib` in the ROOT env                                                         |
| fjcontrib | only SoftDrop, Lund declusterings, energy correlators and N-subjettiness, through the array interface                    | all of it (`#include <fastjet/contrib/SoftDrop.hh>`, ...; link `-lfastjetcontribfragile`)                                          |

Jet finding on the hadron files: [Jets with FastJet](https://glacier-hic.github.io/glacier/analysis/jets/index.md); the analyses' own jets with the holes subtracted: [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md).

## Files on the OSDF or in Google Cloud Storage

pelicanfs (default) and gcsfs (`--with-gcs`) are fsspec file systems, so `osdf://` and `gs://` URLs work wherever fsspec does: uproot takes the URL directly, and h5py takes the file object fsspec opens (with `hdf5plugin` imported). Only the chunks you read travel over the network. Reading the public `osdf:///fno4hic` namespace needs no login or token. How to find, download and read the published productions: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).

## Jupyter

```bash
source ~/.venvs/glacier_analysis/bin/activate
cd ~/glacier-analysis && jupyter lab analysis/wake_hadrons.ipynb             # glacier-analysis's notebooks
cd "$(python -c 'from pyglacier import paths; print(paths.examples_dir())')/analysis"
jupyter notebook jet_wake.ipynb                                         # GLACIER's examples/analysis
```

The notebooks name the kernel they were saved with. If Jupyter asks, choose "Python 3 (ipykernel)": started from the activated venv, that is the venv. For a Jupyter elsewhere (VS Code, a JupyterLab of another env), register the venv with `--kernel glacier_analysis` and choose that kernel. The notebooks take their inputs from environment variables: `jet_wake.ipynb` reads `../../production/prod_jet/out/AuAu_0_10_jet_seed0001.h5` unless `WAKE_H5` names another pair file; glacier-analysis's need theirs set: `HADRON_DIR=/path/to/out` (the `analysis/tutorials` notebooks), `WAKE_HAD=.../wake_hadrons.h5` and `WAKE_OBS=.../wake_observables.h5` (`wake_hadrons.ipynb`, `wake_observables.ipynb`); each stops with the variable's name when it is missing.

**Headless machines:** the visualization renders off-screen and `check_env.py` tests that it works. If it fails on a machine without a display, run under `xvfb-run` (Linux, `apt install xvfb`).

## Without a checkout: the pyglacier wheel

The `pyglacier` package (with the `jetscape` shim) and the same analysis packages also come as a pure-Python wheel, part of every [glacier release](https://github.com/glacier-hic/glacier/releases). It installs on any platform, in any Python 3.10+ environment, instead of the setup script's glacier clone:

```bash
VER=1.3.0
uv pip install "pyglacier[analysis] @ https://github.com/glacier-hic/glacier/releases/download/v$VER/pyglacier-$VER-py3-none-any.whl"
```

Quote the argument: zsh treats `[...]` as a pattern. The readers, HadronArray, the awkward views, the analyses' functions and the notebooks work with it; running X-SCAPE does not. Unlike the setup script, it does not install pyvista, and it does not fetch the EoS tables: download both as in the conda tab above and point `MUSIC_EOS_TABLE` at one of them (the tools take the other from the same directory). glacier-analysis needs pyglacier, or a pyjetscape wheel of 1.9.

## Threads and memory

The analysis tools are mostly single-threaded Python. Parallelise over files with processes, and keep processes × threads at or below the number of cores.

| tool                                                                  | parallel with                                             | memory                                                                                                                |
| --------------------------------------------------------------------- | --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| HadronFileReader                                                      | one process; split a campaign by `events=` over processes | the units it reads: a background of 2000 oversamples is ~14 M hadrons, ~1.5 GB with the derived kinematics (estimate) |
| `wake_observables.py -j N`, `wake_hadrons.py -j N` (glacier-analysis) | N processes over files                                    | about +0.5 GB per process for the read-ahead (`wake_observables.py`)                                                  |
| `glacier-to-root -j N`                                                | N processes                                               | ~80 B per hadron of the largest tag: ~3.5 GB for a 15-event file at 400 oversamples                                   |
| `hadron_distributions.C` (RDataFrame)                                 | its `threads` argument                                    |                                                                                                                       |
| numpy (OpenBLAS)                                                      | `OPENBLAS_NUM_THREADS`                                    | set it to 1 when running with `-j`, or the processes oversubscribe the cores                                          |
| Blosc decompression (h5py)                                            | `BLOSC_NTHREADS`                                          | helps little; leave it unset with `-j`                                                                                |

Measured times and more: [`docs/README_analysis.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_analysis.md#threads-and-memory).

## Next: start analysing

[Analyse](https://glacier-hic.github.io/glacier/analysis/index.md) walks through what a production writes and how to read it: hadrons, jets with FastJet, hydro and hadrons together, O+O, and ROOT. [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md) puts the readers' building blocks together into a script of your own.
