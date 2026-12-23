# conda_install — the `js_fno` conda environment

Scripts that create and check the `js_fno` conda env: the Python/ML stack of the contribs
(PyTorch, ROOT, glacierfno with its 4D neuraloperator, pelicanfs, uproot, …) and, in the `*_build_*` variants, the C++ tools
and libraries to build GLACIER (X-SCAPE with pyglacier's bindings). The step-by-step guide
(activate, fetch, build) is the site's [Source build](https://glacier-hic.github.io/glacier/install/source/);
this page is the reference for the scripts themselves.

## Why a conda install

**Mainly for macOS on Apple Silicon.** On Linux with an NVIDIA GPU, the Docker images are
the reference environment, with CUDA passed through to the container. Both sets are
published for amd64 and arm64 (aarch64):

| Images | aarch64 status |
|---|---|
| production `glacier-prod` ([`packaging/container/BuildContainerProd.md`](../../packaging/container/BuildContainerProd.md)): X-SCAPE and pyglacier built in | working: `cu130` arm64 tested on the GB10 |
| dev `glacier-dev` ([`packaging/container/BuildContainerDev.md`](../../packaging/container/BuildContainerDev.md)): the build environment, without sources | built and published, not tested yet on aarch64 |

On a Mac neither helps: Docker runs the containers in a Linux VM, which has no access to the
Apple GPU. Metal, and with it PyTorch's MPS backend and MLX, isn't available inside a
container, so PyTorch there runs on the CPU only. The images are also built for Linux and don't have Metal backends such as
music4gpu's.

A native conda env gives the Mac the GPU-accelerated stack: PyTorch with MPS, MLX, and
ARM-native builds of ROOT and the JETSCAPE C++ dependencies to build X-SCAPE against.

On Linux the env is an alternative to the containers: to work outside Docker, or on aarch64
machines where conda-forge has native builds of every C++ dependency.

## Scripts

| Script | What it does |
|---|---|
| [`test_js_fno_build_env.sh`](test_js_fno_build_env.sh) | Dry run: checks that every package is reachable, installs nothing. Run it first. |
| [`install_js_fno_build_minimal.sh`](install_js_fno_build_minimal.sh) | Full install: Python/ML stack + C++ build tools and JETSCAPE dependencies. Use to build X-SCAPE + js-contrib in the env. |
| [`install_js_fno_minimal.sh`](install_js_fno_minimal.sh) | Python/ML stack only, for an X-SCAPE built elsewhere. |
| [`pinned/install_js_fno_build_pinned.sh`](pinned/install_js_fno_build_pinned.sh) | The full install with exact versions. |
| [`pinned/install_js_fno_pinned.sh`](pinned/install_js_fno_pinned.sh) | The Python/ML stack with exact versions. |

The minimal scripts list top-level packages only, with floors where it matters, and take
the newest releases. The pinned ones fix every main package (Python 3.11.9, torch 2.4.1,
ROOT 6.36.14, …) for reproducibility.

## Quick start

From the glacier root:

```bash
bash tools/conda_install/test_js_fno_build_env.sh          # dry run
bash tools/conda_install/install_js_fno_build_minimal.sh   # Linux, CUDA from the driver
bash tools/conda_install/install_js_fno_build_minimal.sh none   # macOS Apple Silicon (CPU/MPS)
conda activate js_fno
```

A conda that is installed but not on `PATH` (no `conda init` in the shell's rc file) is found
by the scripts (`$CONDA_EXE`, `~/miniforge3`, `~/miniconda3`, `~/mambaforge`, `~/anaconda3`);
`conda activate` then needs `source <conda>/etc/profile.d/conda.sh` first, which the script
prints at the end.

## Arguments and settings

All four install scripts take the same arguments:

```
bash <script> [CUDA_VERSION] [CONDA_PREFIX]
```

| Argument | Meaning |
|---|---|
| `CUDA_VERSION` | `12.9`, `13.0`: the environment's CUDA, PyTorch's wheels for it (`cu129`, `cu130`) from download.pytorch.org and, in the `*_build_*` scripts on Linux, conda-forge's nvcc and runtime of the same version. `none`: CPU/MPS wheels from PyPI; use it on macOS. Omitted: from the driver (`nvidia-smi`): CUDA 13 → `13.0`, CUDA 12.x → `12.9`, no NVIDIA driver → `none`. An `nvcc` on the system is not looked at. |
| `CONDA_PREFIX` | Where to install Miniconda if no conda is found (default `~/miniconda3`); the script asks first. |

| Variable | Effect |
|---|---|
| `JS_FNO_ENV_NAME=<name>` | Name of the env (default `js_fno`), e.g. to try a new install next to a working one. |
| `JS_FNO_FORCE=1` | Replace an existing env of that name; without it the script stops. |
| `JS_FNO_NO_EDITABLE=1` | Skip the final `pip install -e` of pyglacier and glacier-contrib. |
| `JS_FNO_NO_MLX=1` | Skip MLX on Apple Silicon. |
| `JS_FNO_NO_GLACIERFNO=1` | Skip glacierfno and its 4D neuraloperator. |
| `JS_FNO_GLACIER_ML_FNO=<dir>` | Install glacierfno and the 4D neuraloperator editable from that glacier-ml-fno checkout instead of from GitHub at `GLACIER_ML_FNO_REF`. |

The minimal scripts take the same choices; the pinned ones don't have the environment's own
CUDA, pelicanfs or glacierfno yet.

`test_js_fno_build_env.sh` takes only `[CUDA_VERSION]`.

## What gets installed

In this order (conda packages from conda-forge; `mamba` is used when available):

| Step | Packages | Scripts |
|---|---|---|
| Env | Python 3.11 | all |
| C++ build | cmake, make, compilers, boost-cpp, zlib, hdf5, pythia8, hepmc3, fastjet, gsl, openmpi | `*_build_*` |
| CUDA (Linux, not `none`) | `cuda-version=<CUDA_VERSION>`, `cuda-nvcc`, `cuda-cudart-dev`, written to the environment's `conda-meta/pinned` so no later install moves them away from PyTorch's CUDA. 12.9 and 13.0 take GCC 14 and ROOT 6.36. A CUDA below 12.8 given as the argument (`12.6`) gets GCC 13 (`gcc_linux-64=13`, …, pinned too), the newest its nvcc accepts, and then ROOT 6.34: it reads RNTuple, but pyglacier's C++ RNTuple writers need 6.36 (in 6.34 their classes are still in `ROOT::Experimental`). MUSIC and PyTorch then share one CUDA runtime; a system toolkit is not used. | `install_js_fno_build_minimal.sh` |
| ROOT | `root>=6.34,<6.38` (pinned: 6.36.14; the PRC 113 014904 environment had 6.32.2, which conda-forge does not build for macOS arm64). 6.38 writes truncated-float TTree leaves uproot can't read yet. | all |
| PyTorch | torch, torchvision: pip, CUDA wheels or CPU with `none` (Linux); conda-forge's `pytorch` on macOS, solved with ROOT, which shares the env's OpenMP runtime (PyPI's macOS wheels bring their own libomp: `OMP: Error #15` next to the env's) | all |
| macOS | in the build script, `root>=6.36,<6.38`, `pytorch` and `torchvision` in the compilers' solve (ROOT 6.36 wants clang 18), then `libcxx-devel` at that clang's major version, both pinned: it makes the build link the env's libc++ like conda's ROOT, Pythia and HDF5 (not the SDK's: two libc++ crashed at exit); a newer libcxx-devel's headers don't compile with clang 18. No Accelerate BLAS any more. | macOS |
| Analysis (conda) | numpy, scipy, matplotlib, h5py, hdf5plugin, pandas, seaborn, tqdm, pyyaml, jupyterlab, notebook, ipykernel, metakernel (for ROOT's C++ kernel), ipywidgets, networkx, vector, pybind11, pytest; fastjet in the minimal Python-only script | all |
| pip | pelicanfs ≥ 1.4 with `aiowebdav2<1` (1.0 breaks pelicanfs 1.5's listing), uproot ≥ 5, awkward ≥ 2, pyvista, imageio, imageio-ffmpeg | all |
| MLX (pip) | `mlx>=0.30` (pinned: 0.32.3), Apple Silicon only | all |
| glacier | `pip install -e` of pyglacier (`python/`) and, once fetched, glacier-contrib (FastHydro, PyFNOHydro, PyFnoHydro3d), when run from a glacier checkout | all |
| glacierfno (pip) | glacier-ml-fno's inference package with its `osdf` extra (and `mlx` on Apple Silicon), and its 4D fork of neuraloperator, both from GitHub at `GLACIER_ML_FNO_REF` (`glacier-v0.6.0`). PyPI's `neuraloperator` does not build the 4D models, so it is not installed. After pyglacier, which glacierfno requires. | minimal scripts |

pip always runs with the new env's own Python, so an active venv elsewhere on `PATH` is
left alone.

## Platform notes

- **macOS, Apple Silicon.** Pass `none` (or nothing: without an NVIDIA driver it is `none`).
  PyTorch comes from conda-forge (MPS), ROOT is 6.36, and every conda call uses conda-forge
  only (`--override-channels`: a Miniconda base without a `.condarc` also lists `defaults`, and
  its libmamba 1.5 aborted the ROOT solve). MLX comes from PyPI; its wheels need macOS ≥ 14, and
  a failed MLX install only warns. Build with `--preset metal-conda`, which keeps Homebrew's
  libraries out. The scripts run with macOS's `bash` 3.2.
- **Linux aarch64 (e.g. GB10, Graviton).** conda-forge has native builds of all the C++
  dependencies and of CUDA 13's nvcc; the GB10's driver (CUDA 13) gets CUDA 13.0. To run
  productions, the tested production image is the alternative; to build X-SCAPE yourself, use
  this env (the dev image is untested on aarch64, see [above](#why-a-conda-install)).
- **Linux x86_64.** Works the same; the production and dev containers
  ([`packaging/container/BuildContainerProd.md`](../../packaging/container/BuildContainerProd.md),
  [`packaging/container/BuildContainerDev.md`](../../packaging/container/BuildContainerDev.md)) are the alternative.
  A driver for CUDA 12.x (e.g. R550, CUDA 12.4, where the CUDA 12.6 and 13 images don't run)
  gets CUDA 12.9 (PyTorch 2.13), which runs on it through CUDA's minor-version compatibility. A CUDA toolkit
  installed with the system (Ubuntu's `nvidia-cuda-toolkit` 12.4, with nvcc in `/usr/bin`) is
  not used: building MUSIC with it needed workarounds (its libraries are invisible to conda's
  linker, and its runtime is older than PyTorch's, so `import torch` failed after
  `import pyglacier`).

## glacier-ml-fno (formerly FNO4d)

The env has glacierfno for inference (the 3+1D FNO as a hydro, glacier-contrib's PyFnoHydro3d)
with glacier-ml-fno's 4D neuraloperator. The trained runs are not installed: download one as on
the site's [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/) page. To
train, or to work on glacier-ml-fno, use a checkout of it: `JS_FNO_GLACIER_ML_FNO=<dir>` installs
from it editable, and its `tools/install/install.sh --conda` in the active env adds the
training extra (`train`: tensorly-torch, scikit-image, wandb, ...). Details:
[glacier-ml-fno's installation](https://glacier-hic.github.io/glacier-ml-fno/).

## Related

- glacier-analysis's [`env/`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/README.md): a plain venv to analyse production
  files without X-SCAPE, conda or ROOT.
- [Troubleshooting](https://github.com/glacier-hic/glacier-contrib/blob/glacier/contribs/README.md#troubleshooting) in `contribs/README.md`.
