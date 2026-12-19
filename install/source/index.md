# Source build (conda)

The source build is a checkout of the [glacier repository](https://github.com/glacier-hic/glacier): its manifest, `glacier.lock.toml`, pins every component (X-SCAPE, MUSIC4GPU, iSS, 3dMCGlauber, freestream-milne, glacier-contrib, the LBT tables), `tools/glacier fetch` puts each at its commit under `external/`, and `tools/glacier build` compiles X-SCAPE with pyglacier's bindings in the `js_fno` conda environment. You need it to change C++ (X-SCAPE modules, MUSIC4GPU, iSS, 3dMCGlauber), the bindings or the `pyglacier` package, to use the C++ FNO hydro (FnoHydro, through LibTorch) or the 2+1D FNO hydro, and for ROOT output. If you only want to run productions, write scripts and Python modules, or analyse, the [container](https://glacier-hic.github.io/glacier/install/container/index.md) or the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) gets you there without compiling.

**Why conda.** One conda prefix holds every C++ dependency (Boost, Pythia8, HDF5, GSL, HepMC3, FastJet, ROOT) next to Python, PyTorch, pybind11 and the analysis packages, so CMake finds them all without system packages. That matters most on Apple Silicon (native ARM builds, PyTorch with MPS) and on Linux `aarch64` (AWS Graviton, ARM servers, GB10), where several JETSCAPE dependencies are missing from the usual package managers; conda-forge has native builds of all of them.

The order of the steps: get glacier, make the environment, fetch the components, build, check that `pyglacier` imports, run the tests, then get the analyses, which live in their own repository.

## Requirements

**Linux:**

- x86_64 or aarch64.
- For MUSIC on the GPU: an NVIDIA GPU with a driver for CUDA 12 or 13 (R525 or newer). The environment brings its own nvcc and CUDA runtime, at the CUDA version of PyTorch's wheels; a CUDA toolkit on the system (Ubuntu's `nvidia-cuda-toolkit`, `/usr/local/cuda`) is neither needed nor used. Without a GPU, MUSIC builds and runs on the CPU.
- git, and conda. The install script uses an installed conda that isn't on `PATH` (`~/miniforge3`, `~/miniconda3`, ... in a shell without `conda init`) and otherwise offers to install Miniconda.
- On a machine with an NVIDIA GPU, the [dev container](#the-dev-container-linux-nvidia) is an alternative to step 2's environment.

**macOS:**

- An Apple Silicon Mac with macOS 14 or later (MLX). PyTorch comes from conda-forge, not PyPI: PyPI's wheels bring their own OpenMP runtime, which aborts next to the environment's (`OMP: Error #15`).
- Homebrew may be installed: the `metal-conda` preset keeps the build away from its libraries.
- Xcode with its Metal toolchain, for MUSIC on the GPU (`-DUSE_METAL=ON`).
- git, and conda. The install script uses an installed conda that isn't on `PATH` and otherwise offers to install Miniconda.

The Mac wheel and a source build on one Mac

They can coexist, but use them in separate Terminal windows: the source build's conda environment and variables (`PYTHONPATH`, `XSCAPE`, ...) must not be active where the wheel's environment runs.

## 1. Get glacier

```bash
git clone https://github.com/glacier-hic/glacier.git
cd glacier
```

A tagged release (`git checkout v1.3.0`) pins the stack of that release; `main` is the latest tested stack.

## 2. Create the `js_fno` environment

Run the scripts from the glacier checkout: they finish with an editable `pip install -e` of pyglacier (`python/`) and, once step 3 has fetched it, glacier-contrib, so the package you import is the one you build. With a conda environment of your own instead (it needs the packages below), skip this step: step 5 installs pyglacier into it.

```bash
bash tools/conda_install/test_js_fno_build_env.sh          # dry run: is every package reachable?
```

**Linux:**

```bash
bash tools/conda_install/install_js_fno_build_minimal.sh        # CUDA from the driver: 13.0 or 12.9
# bash tools/conda_install/install_js_fno_build_minimal.sh 12.9 # or force a CUDA version
conda activate js_fno
```

**macOS:**

```bash
bash tools/conda_install/install_js_fno_build_minimal.sh none   # PyTorch (MPS) and ROOT from conda-forge
conda activate js_fno
```

Without `conda init` (`conda: command not found` in a new shell)

Load conda first, `source ~/miniforge3/etc/profile.d/conda.sh && conda activate js_fno` (the script prints the line for your conda), or keep that line as an alias in `~/.bashrc`: `alias glacier-env='source ~/miniforge3/etc/profile.d/conda.sh && conda activate js_fno'`.

The dry run prints `[PASS]`/`[FAIL]`/`[WARN]` per package and ends with `All checks passed — safe to run install_js_fno_build_minimal.sh.` It takes the same CUDA argument (`none` on a Mac). The install script then creates the environment (Python 3.11) with:

| layer               | packages                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C++ build           | cmake, make, compilers, boost-cpp, zlib, hdf5, pythia8, hepmc3, fastjet, gsl, openmpi                                                                                                                                                                                                                                                                                                                                              |
| CUDA (Linux)        | conda-forge's `cuda-nvcc` and `cuda-cudart-dev` at PyTorch's CUDA version (`cuda-version=12.9` or `13.0`), pinned in the environment's `conda-meta/pinned` so later installs keep it; GCC 14 and ROOT 6.36 with either. A CUDA below 12.8 given as the argument (e.g. `12.6`) gets GCC 13, which its nvcc needs, and then ROOT 6.34: that reads RNTuple, but pyglacier's C++ RNTuple writers (`root_out`'s ROOT writers) need 6.36 |
| ROOT                | `root>=6.34,<6.38` from conda-forge                                                                                                                                                                                                                                                                                                                                                                                                |
| PyTorch             | torch, torchvision: CUDA wheels from download.pytorch.org (or CPU wheels with `none`) on Linux; conda-forge's `pytorch` on macOS, which shares the environment's OpenMP runtime                                                                                                                                                                                                                                                    |
| macOS               | ROOT ≥ 6.36 and PyTorch solved together with the compilers (clang 18), then `libcxx-devel` of the same major version as that clang (pinned with it): the build links the environment's `libc++`, as conda's ROOT, Pythia and HDF5 do                                                                                                                                                                                               |
| analysis and tests  | numpy, scipy, matplotlib, h5py, hdf5plugin, pandas, JupyterLab, ipykernel, vector, pybind11, pytest, ...; with pip: pelicanfs (`osdf://`), uproot, awkward, pyvista, imageio                                                                                                                                                                                                                                                       |
| MLX                 | Apple Silicon only                                                                                                                                                                                                                                                                                                                                                                                                                 |
| glacier             | `pip install -e` of pyglacier and, once fetched, glacier-contrib (FastHydro, PyFNOHydro, PyFnoHydro3d)                                                                                                                                                                                                                                                                                                                             |
| the FNO's inference | glacierfno from [glacier-ml-fno](https://github.com/glacier-hic/glacier-ml-fno) at the release that goes with this GLACIER (`glacier-v0.5.0`), with its 4D neuraloperator: PyPI's `neuraloperator` has no 4D models ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md))                                                                                                                              |

The CUDA version comes from the driver, not from an `nvcc` on the system: a driver for CUDA 13 (R580 on: the GB10, GH200, Blackwell) gets 13.0 (`cu130`), one for CUDA 12.x gets 12.9 (`cu129`): the newest CUDA 12 whose nvcc takes GCC 14, which ROOT 6.36 needs (PyTorch 2.13 has `cu129` wheels; 2.14 only `cu126`, whose nvcc needs GCC 13). CUDA's minor-version compatibility runs 12.9 on any 12.x driver, e.g. R550 (CUDA 12.4). MUSIC and PyTorch then use one CUDA runtime, so they import in either order.

Arguments and settings, the same for all install scripts:

|                               |                                                                                                                                                                   |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1st argument                  | the CUDA of the environment (`12.9`, `13.0`): PyTorch's wheels and, on Linux, conda-forge's nvcc and runtime of that version; or `none`; omitted: from the driver |
| 2nd argument                  | where to install Miniconda if no conda is found (default `~/miniconda3`)                                                                                          |
| `JS_FNO_ENV_NAME=<name>`      | another environment name, e.g. a new install next to a working `js_fno`                                                                                           |
| `JS_FNO_FORCE=1`              | replace an existing environment of that name (otherwise the script stops)                                                                                         |
| `JS_FNO_NO_EDITABLE=1`        | skip the final editable install of pyglacier and glacier-contrib                                                                                                  |
| `JS_FNO_NO_MLX=1`             | skip MLX on Apple Silicon                                                                                                                                         |
| `JS_FNO_NO_GLACIERFNO=1`      | skip glacierfno and its neuraloperator                                                                                                                            |
| `JS_FNO_GLACIER_ML_FNO=<dir>` | install glacierfno editable from your glacier-ml-fno checkout instead of from GitHub at the release tag                                                           |

For exact reproducibility there are pinned variants in `tools/conda_install/pinned/` (`install_js_fno_build_pinned.sh`, Python 3.11.9, torch 2.4.1, ROOT 6.36.14, ...). They don't have the environment's own CUDA, pelicanfs or glacierfno yet: they take the CUDA toolkit of the system. Details: [`tools/conda_install/README.md`](https://github.com/glacier-hic/glacier/blob/main/tools/conda_install/README.md).

One checkout, one environment

A build belongs to the environment that made it: `external/xscape/build_gpu` and the compiled core in `python/pyglacier/` are linked against that environment's libraries. Building the same checkout from a second environment replaces the first one's build, and the first environment's `import pyglacier` then loads mismatched libraries. For a second environment use a second checkout (`git worktree add`).

## 3. Fetch the components

```bash
python tools/glacier fetch            # every component at its manifest commit, with its data
python tools/glacier status           # the checkouts against the manifest: all "ok"
python tools/glacier verify-data      # the downloaded data against data/checksums.toml
```

`fetch` clones each component into `external/` and runs its data steps: MUSIC's hotQCD EoS tables, iSS's EoS and delta-f tables, 3dMCGlauber's LHAPDF (compiled here, so run it in the activated environment) and the CT10nnlo set, the LBT tables (1.2 GB). X-SCAPE lands in `external/xscape`, the other components in its `external_packages/`, glacier-contrib in `external/glacier-contrib` (from 1.3; a checkout of 1.2 had it in X-SCAPE's `external_packages/js-contrib`, and `fetch` moves it). glacier-analysis is not fetched: it is not part of GLACIER (section 7).

| component                                         | in                                       | used for                                                                                     |
| ------------------------------------------------- | ---------------------------------------- | -------------------------------------------------------------------------------------------- |
| X-SCAPE (`glacier-hic/X-SCAPE`, branch `glacier`) | `external/xscape`                        | the framework                                                                                |
| MUSIC4GPU                                         | `.../external_packages/music4gpu`        | MUSIC on the GPU (CUDA, Metal) or the CPU                                                    |
| iSS                                               | `.../external_packages/iSS`              | particlization, the hadronization of stored surfaces                                         |
| 3dMCGlauber                                       | `.../external_packages/3dMCGlauber`      | the initial state (also needed for iColored and iMATTER)                                     |
| freestream-milne                                  | `.../external_packages/freestream-milne` | the 2+1D chain's free streaming                                                              |
| glacier-contrib                                   | `external/glacier-contrib`               | FastHydro, FnoHydro, PyFNOHydro, PyFnoHydro3d, Visualization; not needed for the productions |
| the LBT tables                                    | `.../external_packages/LBT-tables`       | LBT's scattering tables, needed at run time                                                  |

glacier-contrib's Python contribs (FastHydro, PyFNOHydro) go into the environment once the fetch has run. The script of step 2 installs them only when the fetch ran before it, so in this order install them now (editable, with PyTorch for PyFNOHydro; [Installing glacier-contrib](https://glacier-hic.github.io/glacier/contribs/#installing-glacier-contrib)):

```bash
pip install -e "external/glacier-contrib[fno]"
```

After `git pull` of glacier

A pull can move pins in `glacier.lock.toml`: `python tools/glacier status` shows `DRIFT` for them. Run `python tools/glacier fetch` again (it only touches what moved) and rebuild. To try another commit of one component inside the pinned stack: `python tools/glacier fetch --only music4gpu --override music4gpu=<commit>`.

## 4. Build

```bash
python tools/glacier build --preset cuda     # Linux, NVIDIA GPU (build_gpu)
python tools/glacier build --preset metal-conda    # macOS, Metal, in js_fno (build_gpu)
python tools/glacier build --preset cpu      # CPU only (build_cpu)
```

The presets (`tools/presets.toml`) hold the flags of the tested production builds: MUSIC (on the GPU with `cuda`/`metal`), iSS, 3dMCGlauber, free streaming, ROOT, and pyglacier's bindings from glacier's `python/` (`PYGLACIER_SOURCE_DIR`), compiled inside X-SCAPE's tree so they see its definitions. The build goes to `external/xscape/build_gpu`, where the production drivers (`--build`) and pyglacier.paths look by default; another directory: pass `--build` to the scripts or set `JETSCAPE_BUILD`. `--reconfigure` reruns CMake; `--jobs N` limits the parallel compile.

`metal-conda` is `metal` with two more flags, for the `js_fno` environment of step 2 on a Mac: `-DOpenMP_libomp_PREFIX=$CONDA_PREFIX` and `-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local`. Without them X-SCAPE takes Homebrew's libomp (its CMake asks `brew --prefix libomp`) and Homebrew's HDF5 and Pythia headers, next to the environment's Pythia library, and `import pyglacier` then fails. `metal` stays as the build of the M3 has it.

MUSIC4GPU compiles for the GPU it finds at configure time (`CMAKE_CUDA_ARCHITECTURES` defaults to `native`). On a node without a GPU, or for other GPUs, configure the tree yourself with the preset's flags (they are printed) and the architectures, e.g. `-DCMAKE_CUDA_ARCHITECTURES=80` for an A100. The nvcc is the environment's (step 2), with the environment's GCC as its host compiler; a CUDA toolkit on the system is not used. In an environment of your own with a system nvcc instead, nvcc may reject conda's newer GCC: then `export CUDAHOSTCXX=/usr/bin/g++`, as the container builds do. MUSIC on the CPU differs systematically from the GPU path, so don't mix CPU and GPU events in one campaign.

The flags behind the presets:

| flag                                        | what it does                                                                                                                                                                                                                                                                                                                                                                                                                          |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-DUSE_MUSIC=ON`                            | builds MUSIC; **required** for the bindings, which include MUSIC's wrapper                                                                                                                                                                                                                                                                                                                                                            |
| `-DUSE_CUDA=ON` / `-DUSE_METAL=ON`          | MUSIC from MUSIC4GPU on an NVIDIA GPU / on Apple Silicon (mutually exclusive; Metal only on macOS)                                                                                                                                                                                                                                                                                                                                    |
| `-DUSE_ISS=ON`                              | iSS; needed for hadronization (`hadronize.py`, `run_hadronize.py`)                                                                                                                                                                                                                                                                                                                                                                    |
| `-DUSE_3DGlauber=ON`                        | 3dMCGlauber; **required** for the bindings: without it iColoredHadronization and iMATTER are not compiled and pyjetscape_core fails to load (`undefined symbol ... iColoredHadronization`)                                                                                                                                                                                                                                            |
| `-DUSE_FREESTREAM=ON`                       | free streaming, for the 2+1D chain                                                                                                                                                                                                                                                                                                                                                                                                    |
| `-DCMAKE_DISABLE_FIND_PACKAGE_HEPMC=ON`     | X-SCAPE's own HepMC writers are not built, as in the production image; no production uses them, and HepMC3 files come from the hadron files ([`glacier-to-hepmc3`](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md), `*.hepmc.gz`). X-SCAPE looks for HepMC only in `$HEPMC_DIR` and `/usr/local` and, with ROOT, links HepMC's ROOT I/O: one in `/usr/local` built against another ROOT made the compiled core unloadable |
| `-DPYGLACIER_SOURCE_DIR=<glacier>/python`   | pyglacier's bindings `pyjetscape_core`, written into `python/pyglacier/`                                                                                                                                                                                                                                                                                                                                                              |
| `-DUSE_JS_CONTRIB=ON -DUSE_JS_FNO_HYDRO=ON` | the C++ FnoHydro module of glacier-contrib (LibTorch, about 2 GB, and ROOT); no preset builds it since 1.3, see below                                                                                                                                                                                                                                                                                                                 |
| ROOT                                        | used when the environment has it (`js_fno` does): adds the `FastRootBulkWriter` binding (`HAS_ROOT`). Without ROOT everything else builds and `HAS_ROOT` is `False`                                                                                                                                                                                                                                                                   |

After a change to the bindings only, rebuild just them: `cmake --build external/xscape/build_gpu --target pyjetscape_core`.

**FnoHydro (C++ FNO hydro).** The preset `cuda-fno`, which built X-SCAPE with glacier-contrib's C++ FnoHydro (LibTorch), was dropped in 1.3: PyFNOHydro (2+1D) and PyFnoHydro3d (3+1D) replace it, and glacier-contrib no longer sits in X-SCAPE's tree. GLACIER 1.2 still has it.

The 2+1D FNO hydro ([`PyFNOHydro`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro), glacier-contrib's `pyfnohydro`) needs no extra flag, only PyTorch in the Python environment, which `js_fno` has: [2+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno/index.md).

## 5. Install and check `pyglacier`

The build writes the compiled extension `pyjetscape_core*.so` into `python/pyglacier/`, for the Python of the environment that was active during the build. The `js_fno` environment of step 2 has the package already (its script installed it in editable mode). **In an environment of your own**, e.g. one that existed before this checkout, install it once, from the glacier checkout and in the environment you built with:

```bash
python -m pip install --no-deps -e python    # --no-deps: the environment's other packages stay as they are
```

Then it imports from anywhere in that environment:

```bash
python -c "import pyglacier as js; print(js.HAS_CORE, js.pyjetscape_core.MUSIC_BACKEND)"
# -> True music4gpu-cuda      (Linux)    or    True music4gpu-metal   (macOS)
```

`ModuleNotFoundError: No module named 'pyglacier'` means the package is not installed in the active Python (`which python`): install it as above. If an import then reports a missing package, `python -m pip install -e python` (without `--no-deps`) adds pyglacier's requirements.

`HAS_CORE` is `True` once the compiled extension loads; `MUSIC_BACKEND` names the MUSIC it was built against. `import jetscape` gives the same package (the name up to js-contrib v1.9), so older scripts run unchanged; it warns (DeprecationWarning) and goes in GLACIER 2.0. Without installing, `export PYTHONPATH="$PWD/python:$PYTHONPATH"` works too (the editable install is the better choice, e.g. for Jupyter). Either way, the compiled core must match the environment's Python version (the one it was built with).

- **`PYTHIA8DATA`:** the compiled core needs it, and `conda activate js_fno` sets it. Without it `import pyglacier` aborts with `Assertion 'InternalHelperPythia.particleData.isParticle(id)' failed`.
- **Import order with PyTorch and ROOT:** both ship their own `libomp`. Import `torch` before `pyglacier` and ROOT (on macOS, `import pyglacier` does this for you); if you see a segfault at import, check the order first. On macOS no order helps PyPI's torch wheels (`OMP: Error #15`): use conda-forge's PyTorch, as step 2 does. With a build against a system CUDA older than PyTorch's (not the case in step 2's environment), `import torch` after `pyglacier` fails with `undefined symbol: cudaGetDriverEntryPointByVersion`: the same remedy, torch first (PyFnoHydro3d does it itself).

## 6. Run the tests

```bash
pytest tests/pyglacier -q
```

Most of the Python tooling is tested without a build; the tests that need the compiled core are skipped when it doesn't load. glacier-contrib's FastHydro, PyFNOHydro and Visualization have their own suites in `external/glacier-contrib/contribs/*/tests`, the tools' transfer scripts in `tools/remote_transfer/test`. `tools/gate.py` runs all of them, short productions and the analyses against a reference run: the check every change to GLACIER passes.

## 7. The analyses (glacier-analysis)

The physics analyses are in [glacier-analysis](https://github.com/glacier-hic/glacier-analysis), not in glacier, and it has versions of its own: `main`, and tags for publications. Clone it anywhere and point a shell at the checkout with its `env/use_tree.sh`. (The manifest pins one of its commits only as a test fixture for GLACIER's gate: `tools/glacier fetch --only glacier-analysis` puts it in `external/glacier-analysis`; it is not the one to work with.)

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-analysis
conda activate js_fno
source ~/glacier-analysis/env/use_tree.sh /path/to/glacier        # [BUILD_DIR], default external/xscape/build_gpu
cd ~/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau   # the first event
python analysis/wake_hadrons.py /path/to/out -o wake_hadrons.h5          # a jet production
```

`use_tree.sh` sets `PYTHONPATH`, `JS_EXAMPLE` (the checkout's drivers, for the scripts that make their own input files) and `JETSCAPE_BUILD` for this shell, and installs nothing; source it again to switch trees. The other way, an editable install into the environment, and the details: [Analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/#a-glacier-source-build).

## The dev container (Linux, NVIDIA)

On Linux with an NVIDIA GPU, the dev image `ghcr.io/glacier-hic/glacier-dev` holds the same build environment as `js_fno`, ready-made: CUDA, a conda environment (`xscape`, already on `PATH`), PyTorch and the C++ dependencies, but **no sources**. Mount your glacier checkout (with its components fetched, step 3) and build inside it with step 4.

| tag     | GPUs                                   |
| ------- | -------------------------------------- |
| `cu126` | GH200, H100, A100, RTX 20/30/40xx      |
| `cu132` | the above plus Blackwell (GB200, GB10) |

```bash
docker pull ghcr.io/glacier-hic/glacier-dev:cu126
docker run --rm -it --gpus all -v "$PWD/glacier:/workspace/glacier" \
  ghcr.io/glacier-hic/glacier-dev:cu126
# inside: cd /workspace/glacier, then step 4
```

The image starts in `/workspace` and sets `CUDAHOSTCXX` for nvcc. It is published for amd64 and arm64, but has not been tested on aarch64 yet; there, use the conda environment. Image details: [`packaging/container/BuildContainerDev.md`](https://github.com/glacier-hic/glacier/blob/main/packaging/container/BuildContainerDev.md).

## Linux aarch64

On ARM servers (AWS Graviton, GH200, GB10) the conda environment is the tested way to build: conda-forge has native `aarch64` builds of every C++ dependency, and the CUDA 12.x PyTorch wheels run on a CUDA 13 driver. To run productions without building, the [production container](https://glacier-hic.github.io/glacier/install/container/index.md) has arm64 images (`cu126`, `cu130`).

## Up to js-contrib v1.9

Until GLACIER, js-contrib was built inside an X-SCAPE `contrib` checkout (`external_packages/get_js_contrib.sh`, `-DUSE_JS_CONTRIB=ON -DUSE_JS_PYJETSCAPE=ON`); its last release, v1.9, still builds that way: see its [README](https://github.com/glacier-hic/glacier-contrib/blob/v1.9/README.md#installation).

## Troubleshooting

| symptom                                                                                            | cause and fix                                                                                                                                                                                                                                 |
| -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `conda: command not found` after the install                                                       | the installer doesn't edit your shell config: run the printed init command, e.g. `~/miniconda3/bin/conda init zsh`, and open a new terminal                                                                                                   |
| `Environment 'js_fno' exists already`                                                              | remove it (`conda env remove -n js_fno`), replace it with `JS_FNO_FORCE=1`, or install next to it with `JS_FNO_ENV_NAME=js_fno_new`                                                                                                           |
| `ROOT was built for Python 3.12 …` on `import ROOT`, or a crash in `libCling.so` from `~/root/lib` | a ROOT of the system on `PYTHONPATH`/`LD_LIBRARY_PATH` (`source thisroot.sh` in `~/.bashrc`) comes before the environment's: don't source it in shells that use `js_fno`, or `unset PYTHONPATH LD_LIBRARY_PATH` after `conda activate js_fno` |
| `tools/glacier: ... tomllib`                                                                       | `tools/glacier` needs Python 3.11 or later: run it in the environment (`conda activate js_fno`)                                                                                                                                               |
| `glacier status` shows `DRIFT`                                                                     | a pin moved (a pull) or a checkout was changed by hand: `python tools/glacier fetch`                                                                                                                                                          |
| CMake doesn't find ROOT on macOS                                                                   | activate the environment before building; if it still fails, add `-DCMAKE_PREFIX_PATH="${CONDA_PREFIX}"`                                                                                                                                      |
| `pyjetscape_core` fails to load: `undefined symbol ... iColoredHadronization`                      | configure with `-DUSE_3DGlauber=ON` (the presets do)                                                                                                                                                                                          |
| `Assertion 'InternalHelperPythia.particleData.isParticle(id)' failed` on `import pyglacier`        | `PYTHIA8DATA` not set: `conda activate js_fno`                                                                                                                                                                                                |
| `MPS: False` for PyTorch on Apple Silicon                                                          | the environment was made without `none`, or Python runs under Rosetta: `python -c "import platform; print(platform.machine())"` must print `arm64`                                                                                            |
| `JobDir: not found: .../music_input`                                                               | the build directory is not `build_gpu`: set `JETSCAPE_BUILD` or pass `--build`                                                                                                                                                                |

The bindings and the package: [`python/README.md`](https://github.com/glacier-hic/glacier/blob/main/python/README.md); the environment: [`tools/conda_install/README.md`](https://github.com/glacier-hic/glacier/blob/main/tools/conda_install/README.md).

## Next: run your first event

With `build_gpu` built and `pyglacier` importing, [run your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md), then analyse it from your glacier-analysis clone ([step 7](#7-the-analyses-glacier-analysis)).
