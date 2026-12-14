<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/site/assets/logo/glacier-logo-dark.png">
    <img alt="GLACIER: GPU-accelerated Liquefier And Coupled In-medium Energy-loss Routines" src="docs/site/assets/logo/glacier-logo-light.png" width="560">
  </picture>
</p>

<p align="center"><b>GPU-accelerated X-SCAPE heavy-ion simulations, driven from Python, with the data out in the open.</b></p>

<p align="center">
  <a href="https://glacier-hic.github.io/glacier/"><b>Documentation</b></a> ·
  <a href="https://glacier-hic.github.io/glacier/install/">Install</a> ·
  <a href="https://glacier-hic.github.io/glacier/run/first-event/">Your first event</a> ·
  <a href="https://glacier-hic.github.io/glacier/analysis/">Analyse</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="https://glacier-hic.github.io/glacier/about/references/">Citing</a>
</p>

<p align="center"><a href="https://doi.org/10.5281/zenodo.25210806"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.25210806.svg" alt="DOI 10.5281/zenodo.25210806"></a></p>

GLACIER (GPU-accelerated Liquefier And Coupled In-medium Energy-loss Routines) builds on the
[JETSCAPE](https://github.com/JETSCAPE/JETSCAPE) /
[X-SCAPE](https://github.com/JETSCAPE/X-SCAPE) framework (new feature releases will be included)
with significant improvements: the hydrodynamics and liquefier on the GPU (CUDA, Metal), much
faster particlization, and the production machinery (much of it contributed back to the upcoming
X-SCAPE 3.0 release). It packages tested, pinned combinations of these components and adds GPU
builds, Python bindings of the whole framework, machine-learning integration (a live PyTorch FNO
hydro, training data from the productions), ready-made productions, containers and a Mac wheel,
as well as analysis examples, Rivet integration and documentation including tutorials.

It takes the full multistage simulation (3+1D viscous hydrodynamics, MATTER + LBT jets with the
medium response, Cooper–Frye particlization and hadronization) and makes it fast enough,
scriptable enough and portable enough to produce large event samples, for physics analyses and
as training data for machine-learned surrogates.

Up to its release v1.9 this was js-contrib, the contrib package of X-SCAPE. **GLACIER 1.0** is the
same stack under one name, one manifest and one Python API, with production files identical to
v1.9's; the [changelog](CHANGELOG.md) lists where everything went. **GLACIER 1.1** renames the
production folders (`prod_jet`, `prod_hydro`, `prod_isr`) and adds the commands (`glacier-prod`,
`glacier-run-jobs --driver`, `glacier-hadronize`, ...), with identical production files.

## Getting started

Four setups, each with a quick start that goes from nothing to an analysed event:

| setup | for | guide |
|---|---|---|
| **Production container** (Docker, Apptainer) | productions, your own scripts and Python modules, analysis; Linux with an NVIDIA GPU, HPC clusters | [Production container](https://glacier-hic.github.io/glacier/install/container/) |
| **Mac wheel** | the same, natively on Apple Silicon (Metal) | [Mac](https://glacier-hic.github.io/glacier/install/mac/) |
| **Analysis environment** | reading and analysing production files; any computer with Python, no GPU | [Analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/) |
| **Source build** (this repository) | changing the C++, the bindings or `pyglacier` | [Source build](https://glacier-hic.github.io/glacier/install/source/) |

The analyses of the files are in [glacier-analysis](https://github.com/glacier-hic/glacier-analysis):
R<sub>AA</sub>, the jet wake, Z+jet, bulk and flow, Pb+Pb, the ROOT readers and the Rivet analyses.

## Building from this repository

```bash
git clone https://github.com/glacier-hic/glacier.git && cd glacier
conda activate js_fno                     # the build environment: tools/conda_install
tools/glacier fetch                       # every component at its pinned commit, plus data
tools/glacier status                      # the checkouts against the manifest
tools/glacier verify-data                 # the data against data/checksums.toml
tools/glacier build --preset cuda         # or metal, cpu: X-SCAPE with the production flags
```

The components land in `external/` (X-SCAPE in `external/xscape`, laid out as X-SCAPE's own
`get_*.sh` scripts lay them out), and `pyglacier`'s compiled core next to its sources in
`python/pyglacier`. Details, the conda environment and the tests:
[Source build](https://glacier-hic.github.io/glacier/install/source/).

## What is where

| path | holds |
|---|---|
| `glacier.lock.toml` | the manifest: every component's repository and pinned commit |
| `python/` | the package `pyglacier` (`import jetscape`, its name up to v1.9, still works and warns) and its bindings' sources |
| `production/` | the production drivers (`prod_*`) and their configs |
| `examples/` | examples: the Pythonic layer, Python modules of your own, ROOT, AGENTS.md for assistants |
| `tools/` | `tools/glacier` (fetch, status, build), the regression gate `gate.py`, campaign and transfer tools |
| `packaging/` | the production images (`container/`) and the Mac wheel (`macos/`) |
| `docs/` | the site's sources (`site/`) and dated notes (`notes/`) |
| `tutorials/` | the tutorials' notebooks (written for 1.5; an update is planned) |
| `data/` | the checksums of the downloaded data (`tools/glacier verify-data`) |
| `tests/` | the package's tests |

The components the manifest pins, all in [glacier-hic](https://github.com/glacier-hic):
[X-SCAPE](https://github.com/glacier-hic/X-SCAPE) (`glacier`: X-SCAPE `contrib` plus the build
hook of the bindings), [MUSIC4GPU](https://github.com/glacier-hic/MUSIC4GPU),
[iSS](https://github.com/glacier-hic/iSS), [3dMCGlauber](https://github.com/glacier-hic/3dMCGlauber),
[freestream-milne](https://github.com/glacier-hic/freestream-milne),
[glacier-contrib](https://github.com/glacier-hic/glacier-contrib) (FastHydro, FnoHydro,
PyFNOHydro, Visualization) and [glacier-analysis](https://github.com/glacier-hic/glacier-analysis);
the LBT tables are JETSCAPE's.

## How changes are checked

Every change passes `tools/gate.py` on a CUDA machine (GB10) and a Metal one (M3 Max) against
the reference, js-contrib v1.9: the tests of the package and the contribs, short productions
whose files must be byte-identical, and the analyses on fixed inputs. `tools/build_reference.sh`
builds the reference tree the way js-contrib users built it.

## Citing and license

If you use these simulations in a publication, cite the papers in
[Publications and citing](https://glacier-hic.github.io/glacier/about/references/).
GLACIER is GPL-3.0-or-later, as X-SCAPE.
