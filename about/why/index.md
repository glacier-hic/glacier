# Why GLACIER

X-SCAPE can simulate a heavy-ion collision from the initial state to the final hadrons, with jets that lose energy in a 3+1D viscous fluid and feed that energy back into it. A few such events are easy to make. Hundreds of thousands are not: MUSIC on a CPU takes minutes per event, the event record is written in formats meant for small samples, and the framework is driven from C++ and XML only. GLACIER closes that gap. It makes large, GPU-accelerated productions of the full chain possible, writes them in a form that both physics analyses and machine learning can use, gives access to all of it from Python, and shares the results openly. Read this page to see what the package adds and how it relates to the framework; the physics itself is on [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md).

## What it adds

### 1. Large-statistics productions with full 3+1D hydro

MUSIC, the 3+1D second-order viscous hydro of X-SCAPE, runs on the GPU through **MUSIC4GPU**: CUDA on NVIDIA cards and Metal on Apple Silicon. It is a direct port of MUSIC's CPU algorithms (no new physics) and is checked against the CPU build down to the final hadrons. Several production jobs share one GPU, so a single workstation produces large samples, and the same container runs on HPC clusters. Details and throughput per machine: [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md).

The productions are split into **two stages**:

1. **On the GPU:** initial state, hard process, jet energy loss and hydro. Each job writes the hydro evolution and/or the *input* to hadronization (the freeze-out surfaces and the final partons) straight to HDF5.
1. **On CPUs, later:** Cooper–Frye sampling and jet hadronization from those stored inputs, with as many oversamples as the analysis needs.

The split keeps the expensive GPU part from being repeated when the hadronization settings change, and lets cheap CPU nodes do the sampling. A one-job mode (`--hadrons-only`) does both stages at once when little oversampling is needed. How to run them: [Run](https://glacier-hic.github.io/glacier/run/index.md).

### 2. Jets and their wake: paired background/jet hydro

The medium's response to a jet (the wake) is a small perturbation on top of a fireball that fluctuates strongly from event to event. Subtracting a separate, average background leaves these fluctuations in. GLACIER's jet productions therefore evolve every event **twice, on the same initial condition**: once without the jet (the background leg) and once with the energy and momentum the jet deposits (the jet leg). Before the first deposit the two legs are bit-identical. The difference, jet leg minus background leg, is the jet's effect on the medium and nothing else, event by event.

The same idea carries over to the hadrons. Both legs' freeze-out surfaces are sampled with correlated random numbers, so that jet and background give the same hadrons where their surfaces agree. For Au+Au this makes jet − background about 8 times less noisy at `$|\eta| < 1$` at the same number of oversamples. The physics of the pair is explained in [The physics](https://glacier-hic.github.io/glacier/about/physics/#6-the-backgroundjet-hydro-pair).

### 3. Training data for machine-learned surrogates

Hydro is the most expensive part of the chain, and it is smooth enough to be learned. A Fourier neural operator (FNO) trained on MUSIC evolutions predicts the hydrodynamic evolution orders of magnitude faster ([Stewart and Putschke, Phys. Rev. C 113, 014904 (2026)](https://arxiv.org/abs/2507.23598)). GLACIER provides both sides of this:

- **Training data.** The productions resample MUSIC's evolution (energy density and flow velocity, every 0.1 fm/c) onto a fixed output grid chosen in a YAML file, and store background/jet pairs, so a 3+1D surrogate can learn both the medium and the jet's wake. [FastHydro](https://glacier-hic.github.io/glacier/python/fasthydro/index.md), a fast 3+1D finite-volume solver running the same jet-deposition chain, produces such pairs cheaply.
- **Using a trained model in the chain.** `FnoHydro` replaces MUSIC with an FNO in C++ (through LibTorch), and [`PyFNOHydro`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro) (glacier-contrib's `pyfnohydro`) runs a PyTorch model live from Python. See [Python and machine learning](https://glacier-hic.github.io/glacier/about/python-ml/index.md) and [Live PyTorch FNO hydro](https://glacier-hic.github.io/glacier/python/fno/index.md).

### 4. Python access to the whole framework

pyglacier exposes the X-SCAPE framework to Python (pyjetscape_core, built with pybind11), and the `pyglacier` package adds a "Pythonic" layer on top. With it you can build and run the task list from Python, read the hydro, surfaces, partons and hadrons as numpy arrays, and write your own modules in Python (a hard process, energy loss, hadronization, an afterburner, a writer) without recompiling anything. The production drivers themselves are Python scripts built on it; their shared code (`pyglacier.prod`) and the campaign runner (`pyglacier.jobs`, behind `run_jobs.sh`) are part of the package. See [Python](https://glacier-hic.github.io/glacier/python/index.md).

### 5. Portable ways to run

| setup                                                                                                                          | for                                                                      | runs on                                                          |
| ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| Production container `ghcr.io/glacier-hic/glacier-prod`                                                                        | productions, your own scripts and Python modules, analysis               | Linux with an NVIDIA GPU (Docker), HPC clusters (Apptainer)      |
| Mac wheel (`glacier-macos`, on the [glacier releases](https://github.com/glacier-hic/glacier/releases))                        | the same, natively with the Mac's GPU                                    | Apple Silicon Macs, macOS 26 or later                            |
| Analysis environment (a Python venv, made from a clone of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis)) | reading and analysing production files; the analyses of glacier-analysis | any computer with Python 3.10 or later; no GPU, no X-SCAPE build |
| Source build (conda)                                                                                                           | changing the C++ code, the bindings or the Python package                | Mac (Metal), Linux                                               |

The container and the wheel come precompiled. Which one to choose: [Install](https://glacier-hic.github.io/glacier/install/index.md).

### 6. Open data on the OSDF

Productions are shared on the Open Science Data Federation (OSDF) in the Pelican namespace `osdf:///fno4hic`. Reading it is public: no account, login or token is needed. Files can be downloaded with a provided tool or read in place over `osdf://`. Sharing the outputs means a campaign made once on GPUs serves many analyses and model trainings, and nobody needs a GPU just to analyse it. See [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).

## How it relates to JETSCAPE, X-SCAPE and C-SCAPE

- **JETSCAPE** is the modular, task-based framework for simulating all stages of a heavy-ion collision ([The JETSCAPE framework](https://arxiv.org/abs/1903.07706)).
- **X-SCAPE** extends it, among other things, to small systems: the 3D MC-Glauber initial state with strings, initial-state radiation with iMATTER, and exact four-momentum conservation between the hard and soft sectors ([arXiv:2308.02650](https://arxiv.org/abs/2308.02650), [arXiv:2407.17443](https://arxiv.org/abs/2407.17443)). GLACIER follows X-SCAPE's `contrib` branch.
- **C-SCAPE** is in development; GLACIER is meant to serve it too.

GLACIER builds on X-SCAPE and follows its releases: its manifest pins a tested commit of X-SCAPE and of every package around it, the hydro (MUSIC4GPU), the Cooper–Frye sampler (iSS), the initial state (3dMCGlauber), free streaming and the contribs, and `tools/glacier fetch` puts them together; pyglacier's bindings are built inside X-SCAPE's tree. The contribs (FastHydro, FnoHydro, PyFNOHydro, Visualization) live in [glacier-contrib](https://github.com/glacier-hic/glacier-contrib), to X-SCAPE what fastjet-contrib is to FastJet: contributions in their own repository that plug into the framework. Up to v1.9 this was js-contrib, fetched by X-SCAPE's `get_js_contrib.sh`. The full list of components and repositories is in [Contribs and repositories](https://glacier-hic.github.io/glacier/reference/contribs/index.md).

```mermaid
flowchart TB
  subgraph xs["X-SCAPE (framework, contrib branch)"]
    direction LR
    GLB["3dMCGlauber<br/>strings"] --> HARD["PYTHIA 8<br/>(+ iMATTER ISR)"]
    HARD --> ELOSS["MATTER + LBT<br/>+ CausalLiquefier"]
    M4G["MUSIC4GPU<br/>CUDA / Metal"] <--> ELOSS
    M4G --> ISS["iSS<br/>Cooper–Frye"]
    ELOSS --> HAD["string<br/>hadronization"]
  end
  subgraph jc["GLACIER"]
    direction LR
    PYJ["pyglacier<br/>bindings + Python package"]
    ML["glacier-contrib: FnoHydro ·<br/>PyFNOHydro · FastHydro"]
    PROD["productions<br/>Au+Au jet pairs · O+O ISR · Z+jet"]
    PYJ --> PROD
    ML --- PYJ
  end
  xs --> PYJ
  PROD -->|"GPU stage:<br/>hydro pairs, surfaces, partons"| H5[("HDF5 files")]
  H5 -->|"CPU stage"| HADR[("hadron files")]
  H5 --> OSDF[("OSDF<br/>osdf:///fno4hic")]
  HADR --> OSDF
  OSDF --> ANA["glacier-analysis<br/>numpy · FastJet · ROOT"]
  H5 --> TRAIN["FNO training"]
  OSDF --> TRAIN
```

## Next steps

- [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md): what exactly the productions simulate.
- [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md) and [Python and machine learning](https://glacier-hic.github.io/glacier/about/python-ml/index.md).
- [Install](https://glacier-hic.github.io/glacier/install/index.md), then [Run](https://glacier-hic.github.io/glacier/run/index.md) and [Analyse](https://glacier-hic.github.io/glacier/analysis/index.md).
- [Publications and citing](https://glacier-hic.github.io/glacier/about/references/index.md).
