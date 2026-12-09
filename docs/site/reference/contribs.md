# Contribs and repositories

## What GLACIER is made of

GLACIER is a distribution: the [glacier repository](https://github.com/glacier-hic/glacier)
holds the Python package `pyglacier` (the bindings and the Pythonic layer), the production
drivers, the examples, the tools, the packaging (images, Mac wheel) and this site, and its
manifest `glacier.lock.toml` pins the commit of every other component. The contribs that ride on
it live in **glacier-contrib** (js-contrib's repository until its move), organised like
fastjet-contrib: each contrib in its own folder under
[`contribs/`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs), switched on
separately.

| Part | What it is | Build | Extra dependencies | Docs on this site |
|---|---|---|---|---|
| [pyglacier](https://github.com/glacier-hic/glacier/tree/main/python) (glacier) | pybind11 bindings ([`pyjetscape_core`][pyglacier.pyjetscape_core]), the `pyglacier` package with the Pythonic layer, the readers and converters, Python modules; `import jetscape` is the same package (js-contrib's PyJetscape up to v1.9) | C++ through X-SCAPE (`PYGLACIER_SOURCE_DIR`, `tools/glacier build`); already built in the container and the Mac wheel | pybind11; h5py, hdf5plugin, pyyaml | [Python](../python/index.md) |
| [production/, examples/](https://github.com/glacier-hic/glacier/tree/main/production) (glacier) | the production drivers and their configs, the Pythonic examples and Python modules | none | | [Run](../run/index.md) |
| [PyFNOHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro) (glacier-contrib) | a hydro module in Python backed by a PyTorch FNO, and the FNO's tensor helpers (`pyfnohydro`; `pyglacier.fno_hydro` forwards to it) | pure Python, on pyglacier | PyTorch (`pip install glacier-contrib[fno]`) | [Live PyTorch FNO hydro](../python/fno.md) |
| [FnoHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/FnoHydro) (glacier-contrib) | Fourier-neural-operator hydrodynamics as a C++ module through LibTorch, plus the bulk ROOT I/O library | C++ (`-DUSE_JS_CONTRIB=ON -DUSE_JS_FNO_HYDRO=ON`) | libtorch (~2 GB), ROOT | [Live PyTorch FNO hydro](../python/fno.md) |
| [FastHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/FastHydro) (glacier-contrib) | MC-Glauber initial state and a fast 3+1D Milne finite-volume hydro solver, with the MATTER + LBT → CausalLiquefier jet-deposition workflow and paired background/jet evolutions | pure Python, on pyglacier | PyTorch, scipy, h5py, pyyaml | [FastHydro](../python/fasthydro.md) |
| [Visualization](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/Visualization) (glacier-contrib) | 3D PyVista rendering of the hydro evolution, resampled from Milne to Cartesian coordinates, with a jet parton-shower overlay | pure Python, on pyglacier | pyvista, scipy, vtk, imageio (`imageio-ffmpeg` for `.mp4`) | [3D visualization](../python/visualization.md) |

FastHydro, PyFNOHydro and Visualization have no CMake build of their own. They read the
framework through pyglacier's bindings and so need a current `pyjetscape_core`. glacier-contrib
installs as one Python distribution, `glacier-contrib` (FastHydro and PyFNOHydro; `[fno]` adds
PyTorch).

## The pieces of a working setup

| Component | Repository / image | Role |
|---|---|---|
| glacier | [glacier-hic/glacier](https://github.com/glacier-hic/glacier) | the manifest, `pyglacier`, the drivers, examples and tools, the packaging, this site |
| X-SCAPE | [glacier-hic/X-SCAPE](https://github.com/glacier-hic/X-SCAPE), branch `glacier` ([JETSCAPE/X-SCAPE](https://github.com/JETSCAPE/X-SCAPE) `contrib` plus the bindings' build hook) | the framework and the C++ physics modules (MATTER, LBT, liquefier, hadronization, …) |
| MUSIC4GPU | [glacier-hic/MUSIC4GPU](https://github.com/glacier-hic/MUSIC4GPU), branch `glacier` | MUSIC viscous hydro with CUDA and Metal back ends |
| iSS | [glacier-hic/iSS](https://github.com/glacier-hic/iSS), branch `glacier` | Cooper–Frye particlization (oversampling, SMASH-ready output, correlated sampling on threads) |
| 3D MC-Glauber | [glacier-hic/3dMCGlauber](https://github.com/glacier-hic/3dMCGlauber), branch `glacier` | the initial state |
| freestream-milne | [glacier-hic/freestream-milne](https://github.com/glacier-hic/freestream-milne), branch `glacier` | free streaming, for the 2+1D chain |
| LBT tables | [JETSCAPE/LBT-tables](https://github.com/JETSCAPE/LBT-tables) | LBT's scattering tables (`tools/glacier fetch`, or `glacier-fetch-data lbt` with the wheel) |
| glacier-contrib | [glacier-hic/glacier-contrib](https://github.com/glacier-hic/glacier-contrib), branch `glacier` | the contribs above |
| glacier-analysis | [glacier-hic/glacier-analysis](https://github.com/glacier-hic/glacier-analysis) | the physics analyses, their notebooks, the ROOT readers and the Rivet analyses; the manifest names the commit each release was tested with |
| Production images | `ghcr.io/glacier-hic/glacier-prod` | everything above, built, for Linux with NVIDIA GPUs (amd64 and arm64) |
| Development images | `ghcr.io/glacier-hic/glacier-dev` | the build environment without sources, for a source build on Linux with NVIDIA GPUs |
| Mac wheel | the [glacier releases](https://github.com/glacier-hic/glacier/releases) | everything above, built for Apple Silicon with Metal, installed with uv |
| FNO models | [Zenodo record 16647726](https://doi.org/10.5281/zenodo.16647726) | the trained FNO hydro models and their training data ([Live PyTorch FNO hydro](../python/fno.md#where-the-models-come-from)) |

`tools/glacier fetch` puts every component at its manifest commit; `tools/glacier status`
shows what differs. See [Source build](../install/source.md).

## Versions that belong together

| glacier | components | Mac wheel | container | glacier-analysis |
|---|---|---|---|---|
| `v1.0.0` | the commits of its `glacier.lock.toml` | 1.0.0 | `cu126-v1.0.0` (`cu130-v1.0.0`, `cu124-v1.0.0`) | the commit its manifest names |
| `main` | the commits of its `glacier.lock.toml` | | `cu126` (moving) | `main` |

The container images and the Mac wheel of a release are built from its manifest, so there is
nothing to match by hand: with a source build, `tools/glacier fetch` does the same.
glacier-analysis `main` needs GLACIER's readers (`pyglacier`); its tag `v1.9` is for js-contrib v1.9.

Up to v1.9 the stack was js-contrib's: js-contrib in an X-SCAPE `contrib` tree, the images
`jhputschke/xscape-prod:cu126-v1.9` (Docker Hub), the Mac wheels on
[jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos/releases); js-contrib v1.9
and GLACIER v1.0.0 give identical production files.
