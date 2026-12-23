# GLACIER

**GPU-accelerated X-SCAPE heavy-ion simulations, driven from Python, with the data out in the open.**

GLACIER (GPU-accelerated Liquefier And Coupled In-medium Energy-loss Routines) builds on the [JETSCAPE](https://github.com/JETSCAPE/JETSCAPE) / [X-SCAPE](https://github.com/JETSCAPE/X-SCAPE) framework (new feature releases will be included) with significant improvements: the hydrodynamics and liquefier on the GPU (CUDA, Metal), much faster particlization, and the production machinery (much of it contributed back to the upcoming X-SCAPE 3.0 release). It packages tested, pinned combinations of these components and adds GPU builds, Python bindings of the whole framework, machine-learning integration (a live PyTorch FNO hydro, training data from the productions), ready-made productions, containers and a Mac wheel, as well as analysis examples, Rivet integration and documentation including tutorials.

It takes the full multistage simulation (3+1D viscous hydrodynamics, MATTER + LBT jets with the medium response, Cooper–Frye particlization and hadronization) and makes it fast enough, scriptable enough and portable enough to produce large event samples, for physics analyses and as training data for machine-learned surrogates. Up to its release v1.9 this was js-contrib, the contrib package of X-SCAPE; GLACIER 1.0 is the same stack under one name, one manifest and one Python API, with output identical to v1.9.

GLACIER is the side that **produces the files**: the simulation, the productions and their campaigns, and the readers and converters for what they write. The **analyses of those files** live in their own repository, [glacier-analysis](https://github.com/glacier-hic/glacier-analysis): the physics analyses (RAA, the jet wake, Z+jet, bulk and flow, Pb+Pb), their notebooks, the ROOT readers and the Rivet analyses, as worked examples of how to use the output. Both work in every setup; see [the two folders](https://glacier-hic.github.io/glacier/install/#two-folders-of-yours-the-examples-and-the-analyses) and [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md).

*A Pb+Pb Z+jet event at 5.02 TeV, 3 fm/c after the collision: the medium without the jet's deposit, with it, and the difference, the jet's wake. The Z (white arrow, its muons in green) recoils against the parton shower. Drawn by `wake_pyvista.py` from the [example on the OSDF](https://glacier-hic.github.io/glacier/contribs/visualization/#example-data-a-pbpb-zjet-event-on-the-osdf).*

- **GPU acceleration**

  ______________________________________________________________________

  MUSIC hydro runs on the GPU: CUDA on NVIDIA cards, Metal on Apple Silicon. Several jobs share one GPU, so a single workstation produces thousands of Au+Au events with jets per hour.

  [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md)

- **Python and PyTorch**

  ______________________________________________________________________

  The whole framework is available in Python. You can run events, read results as numpy or awkward arrays, write your own modules in Python, and put a live PyTorch FNO in place of the hydro.

  [Python and ML](https://glacier-hic.github.io/glacier/about/python-ml/index.md)

- **Runs anywhere**

  ______________________________________________________________________

  Choose a production container (Docker or Apptainer, NVIDIA GPUs), a native Mac wheel (Metal), a lightweight analysis environment, or a full source build in conda.

  [Choose your setup](https://glacier-hic.github.io/glacier/install/index.md)

- **Open data on the OSDF**

  ______________________________________________________________________

  Productions are shared on the Open Science Data Federation and can be read without an account, either by downloading them or by opening them in place over `osdf://`.

  [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md)

## From zero to an analysed event

Each block below goes line by line from nothing to an analysed event: the software, a clone of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis) (where the analyses live), one central (0–10 %) Au+Au event at 200 GeV with a jet through the whole chain, and its analysis with glacier-analysis's `analysis/tutorials/first_event.py`. The chain is the [one-stage Au+Au production](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md) with JETSCAPE's AA22 settings, the one [validated against RHIC data](https://glacier-hic.github.io/glacier/analysis/auau-rhic/index.md): 3D MC-Glauber, Pythia, 3+1D MUSIC on the GPU, MATTER + LBT with recoils and holes in that medium, Colorless hadronization of the jet and iSS for the medium's hadrons.

**Linux + NVIDIA GPU (container):**

```bash
docker pull ghcr.io/glacier-hic/glacier-prod:cu126-v1.4.0
mkdir -p work
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis   # the analyses (once)
# the production drivers and their XMLs, copied out of the image (once): work/production
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" \
  ghcr.io/glacier-hic/glacier-prod:cu126-v1.4.0 glacier-examples /work
# one Au+Au event with a jet on the GPU, from that XML: the hadron files to work/out_auau
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126-v1.4.0 \
  glacier-prod jet --events 1 --seed 1 --user-xml /work/production/config/AuAu_JS_tune_AA22_3d.xml \
    --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir /work/out_auau
# its analysis, from the glacier-analysis clone (no GPU needed)
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work/glacier-analysis \
  ghcr.io/glacier-hic/glacier-prod:cu126-v1.4.0 python analysis/tutorials/first_event.py /work/out_auau
```

Everything lands in `./work/`, which the container sees as `/work`: the glacier-analysis clone, your copy of the production drivers and their XMLs (`work/production/`; the image's own tree is read-only), and the event's hadron files. The event runs from the XML in that copy, `work/production/config/AuAu_JS_tune_AA22_3d.xml`: change a setting there and run again. `glacier-prod jet` runs the one-stage driver from any folder ([The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md)). Other CUDA versions, Apptainer and Jupyter: [Production container](https://glacier-hic.github.io/glacier/install/container/index.md).

**Mac, Apple Silicon (wheel):**

```bash
curl -LsSf https://raw.githubusercontent.com/glacier-hic/glacier/main/packaging/macos/install.sh | sh
source ~/.venvs/glacier-1.4.0/bin/activate
glacier-examples ~/glacier-work
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
glacier-prod jet --events 1 --seed 1 --user-xml ~/glacier-work/production/config/AuAu_JS_tune_AA22_3d.xml --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

The script installs uv, the environment of the latest release and the LBT tables (LBT is part of the energy loss), runs the self-test and prints the `source` line; `glacier-examples` copies the production drivers and their XMLs out of the wheel into `~/glacier-work/production` (once; it never overwrites), and the event runs from the XML in that copy, which you can edit; the clone of the analyses is needed once; MUSIC runs on the Mac's GPU (Metal). These lines have no comments on purpose: zsh, the Mac's shell, hands a pasted `# ...` on to the command ([Mac: pasting commands](https://glacier-hic.github.io/glacier/install/mac/#pasting-commands-into-the-terminal-zsh)). `git` comes with the Command Line Tools, which macOS offers to install the first time; without them, download glacier-analysis instead ([Mac, step 6](https://glacier-hic.github.io/glacier/install/mac/#step-6-get-the-analyses-glacier-analysis-and-analyse-the-event)).

The installation by hand

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then, in a new Terminal window (so that `uv` is found); `VER` is the latest release on [the Releases page](https://github.com/glacier-hic/glacier/releases), `glacier-fetch-data lbt` fetches the LBT tables (240 MB) and `glacier-selftest` checks the environment:

```bash
VER=1.4.0
mkdir -p ~/glacier-work && cd ~/glacier-work
curl -LO https://github.com/glacier-hic/glacier/releases/download/v$VER/glacier-$VER-cp313.lock.txt
uv venv --managed-python ~/.venvs/glacier-$VER --python 3.13
source ~/.venvs/glacier-$VER/bin/activate
uv pip sync glacier-$VER-cp313.lock.txt
glacier-fetch-data lbt
glacier-selftest
```

Then the last four lines of the block above (from `glacier-examples` on).

Next: the 3+1D FNO hydro on the Mac (1.3)

The wheel also runs a trained 3+1D Fourier neural operator as the hydro of a job, on the Mac's GPU with MLX (no PyTorch): MUSIC's string stage, the FNO's evolution, freeze-out and hadrons, a few seconds per Au+Au event. Fetch a model once (1.2 GB) and run glacier-contrib's driver:

```bash
glacier-fetch-data fno U800_s2
git clone -b glacier-v1.4.0 https://github.com/glacier-hic/glacier-contrib.git ~/glacier-work/glacier-contrib
cd ~/glacier-work/glacier-contrib/contribs/PyFnoHydro3d/example
python run_fno_live.py --run ~/Library/Caches/xscape/fno/U800_s2 --events 2 --string-gpu --out-dir ~/glacier-work/fno_live
```

`U800_s2` is the default run (`glacier-fetch-data fno` alone lists the others). It holds only for the model's training setup (Au+Au 0–10 % at 200 GeV, this tune). From 1.4.0 the viscous corrections are rebuilt from the predicted evolution by default (`--no-viscous` gives the ideal surface of 1.3.0): [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#on-a-mac-the-mac-wheel-from-13).

**Source build:**

```bash
cd glacier
conda activate js_fno
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-analysis
glacier-prod jet --events 1 --seed 1 --user-xml production/config/AuAu_JS_tune_AA22_3d.xml \
  --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
cd ~/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

In your glacier checkout, built (`tools/glacier fetch`, `tools/glacier build`), in its conda environment, which has the checkout's `pyglacier` installed; the clone is needed once. Building it: [Source build](https://glacier-hic.github.io/glacier/install/source/index.md).

**Any computer (analysis only):**

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git && cd glacier-analysis
env/setup_analysis_env.sh
source ~/.venvs/glacier_analysis/bin/activate
python env/check_env.py
python analysis/tutorials/first_event.py /path/to/out_auau
```

`setup_analysis_env.sh` makes the venv `~/.venvs/glacier_analysis`, `check_env.py` checks it, and `/path/to/out_auau` is an event run elsewhere. No GPU and no X-SCAPE build: only what reading and analysing the files needs, including files on the [OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md). See [Analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md).

Without a copy from glacier-examples

The installation alone is complete: the production drivers and their XMLs are inside it, and `glacier-examples` only makes a copy you can edit. Without it, name the XML in the installation, either by the driver's relative path or by its absolute one:

|              | relative, as from the driver's folder           | absolute                                                                                                                                                      |
| ------------ | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| container    | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | `/opt/glacier/production/config/AuAu_JS_tune_AA22_3d.xml`                                                                                                     |
| Mac wheel    | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | in the environment's `site-packages/pyglacier/_tree/production/config/`; `glacier-prod --list` shows where the drivers are, `config/` is beside their folders |
| source build | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | the checkout's `production/config/`                                                                                                                           |

`glacier-prod` takes a `../X` that does not exist from the current folder as relative to the driver's folder and says so (`../config/AuAu_JS_tune_AA22_3d.xml: not found here, the driver's: …`); a `../config/` next to your current folder would come first. These XMLs are read-only in the container and part of the installation on the Mac: read them, but change a setting in a copy. Either way the job writes the XML it ran next to its output.

The driver picks p̂T between 30 and 40 GeV and regenerates the hard process until its leading parton is at |y| < 1; `--seed 1` makes the file stem `single_jet_seed0001`. In the container on a GB10 the event took 6 s, 16 s with the start-up. `first_event.py` finds the files in the directory and prints the event's record, the charged-hadron multiplicity and mean pT of the medium, and the jets of the jet's hadrons, with the hadrons of the medium's holes subtracted inside each jet. One event on a GB10 (`cu130-v1.9`, 2026-12-08) gave:

```text
HadronArray(9131 hadrons in 1 samples) | HadronArray(267 hadrons in 1 samples)
event 0: pT-hat 30.3 GeV, b 4.23 fm, N_part 284, N_coll 852
medium: dN_ch/deta at |eta| < 0.5 = 566.0 (one sample)
medium: <pT> of those = 0.578 GeV
jet hadrons, sample 0: 3 anti-kT R=0.4 jets above 5 GeV, leading pT 20.5 GeV, 19.7 GeV after subtracting the holes' hadrons (76 in the event) at eta 1.10
```

Another GPU gives slightly different numbers. The script is a short one on pyglacier's readers (`HadronArray`, `select`) and glacier-analysis's jet tools (`analysis/common/jets.py`): read it, copy it, change it. An analysis of your own builds on the same blocks, the analyses of glacier-analysis (RAA, the jet wake, Z+jet, bulk and flow, Pb+Pb, ROOT, Rivet) on productions: [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md), [Analyse](https://glacier-hic.github.io/glacier/analysis/index.md). More on this event and its files: [Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md); productions to analyse without running one: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).

From there, the site follows the order you work in:

1. **[Install](https://glacier-hic.github.io/glacier/install/index.md):** choose one of the four setups.
1. **[Run](https://glacier-hic.github.io/glacier/run/index.md):** start with [your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md), then run the productions: [Au+Au with jets in one stage](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), the [two-stage production with the jet's wake](https://glacier-hic.github.io/glacier/run/auau-jet/index.md), [Z+jet in Pb+Pb](https://glacier-hic.github.io/glacier/run/zjet-other/index.md), and [at scale on clusters](https://glacier-hic.github.io/glacier/run/clusters/index.md).
1. **[Analyse](https://glacier-hic.github.io/glacier/analysis/index.md)** with the analyses of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis) or [your own](https://glacier-hic.github.io/glacier/analysis/writing/index.md): [hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md), [jets with FastJet](https://glacier-hic.github.io/glacier/analysis/jets/index.md), [hydro and hadrons together](https://glacier-hic.github.io/glacier/analysis/hydro-hadrons/index.md) (the jet wake), the [Au+Au RAA validation](https://glacier-hic.github.io/glacier/analysis/auau-rhic/index.md), and [ROOT](https://glacier-hic.github.io/glacier/analysis/root/index.md). The physics analysis scripts are work in progress and need further vetting: examples of how to use the outputs, not validated results.
1. **[Extend in Python](https://glacier-hic.github.io/glacier/python/index.md):** the [Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md), [your own modules](https://glacier-hic.github.io/glacier/python/modules/index.md), and the [contribs](https://glacier-hic.github.io/glacier/contribs/index.md): the [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md) (models from [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/)), the [2+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno/index.md), FastHydro and the 3D visualization.
1. **[Rivet / HepMC](https://glacier-hic.github.io/glacier/rivet/index.md):** the hadron files as [HepMC3 files](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md) with the full decay history, analysed with [Rivet](https://glacier-hic.github.io/glacier/rivet/rivet/index.md) in a conda environment of its own.

## What is in the box

```mermaid
%%{init: {"flowchart": {"subGraphTitleMargin": {"top": 6, "bottom": 22}}}}%%
flowchart TB
  subgraph engine["Simulation engine (C++)"]
    direction TB
    XS["X-SCAPE<br/>framework"] --- M4G["MUSIC4GPU<br/>CUDA / Metal"]
    XS --- ISS["iSS<br/>Cooper–Frye"]
    XS --- GLB["3D MC-Glauber"]
    XS --- JET["MATTER + LBT<br/>+ liquefier"]
  end
  subgraph py["Python (pyglacier)"]
    direction TB
    CORE["pyglacier core<br/>C++ bindings"] --> JS["pyglacier package<br/>Pythonic layer"]
    JS --> MOD["your Python modules<br/>PyFNOHydro (PyTorch, glacier-contrib)"]
  end
  engine --> CORE
  JS --> PROD["productions<br/>Au+Au · Pb+Pb · Z+jet"]
  PROD --> H5[("HDF5 / ROOT files")]
  H5 --> OSDF[("OSDF<br/>osdf:///fno4hic")]
  H5 --> ANA["analysis<br/>numpy · awkward · FastJet · ROOT"]
  OSDF --> ANA
  H5 --> HM["HepMC3 files<br/>with decay history"]
  OSDF --> HM
  HM --> RIV["Rivet<br/>(own conda env)"]
```

The physics behind each box is explained in [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md). If you use these simulations in a publication, cite the papers listed in [Publications and citing](https://glacier-hic.github.io/glacier/about/references/index.md).

Status

GLACIER pins every component in its manifest (`glacier.lock.toml`): X-SCAPE (its `glacier` branch: X-SCAPE 2.1.1 with the back-ported fixes and features of the 3.0 release candidate), MUSIC4GPU, iSS, 3dMCGlauber, freestream-milne, glacier-contrib and the LBT tables. The current release is **v1.4.0**; the Mac wheel, the `pyglacier` package and the production images carry its number: the images are tagged by CUDA version (`cu126`, `cu130`, `cu124`) and, per release, `cu126-v1.4.0` etc. See [Repositories and versions](https://glacier-hic.github.io/glacier/reference/contribs/index.md) for the full list of components, and [Contribs](https://glacier-hic.github.io/glacier/contribs/index.md) for the modules on top.

GLACIER 1.0 contains everything of js-contrib up to its last release, v1.9, with identical production output (checked file by file on CUDA and Metal); these pages describe GLACIER. What changed and when: the [GLACIER changelog](https://glacier-hic.github.io/glacier/reference/changelog/index.md), [X-SCAPE and package changes](https://glacier-hic.github.io/glacier/reference/changes/index.md), the [CHANGELOG](https://github.com/glacier-hic/glacier/blob/main/CHANGELOG.md) and js-contrib's [v1.9 release notes](https://github.com/glacier-hic/glacier/blob/main/docs/notes/RELEASE_v1.9.md); the documentation of js-contrib v1.9 and earlier stays at [jhputschke.github.io/js-contrib](https://jhputschke.github.io/js-contrib/).
