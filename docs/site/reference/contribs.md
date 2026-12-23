# Repositories and versions

GLACIER is a distribution: the [glacier repository](https://github.com/glacier-hic/glacier)
holds the Python package `pyglacier` (the bindings and the Pythonic layer), the production
drivers, the examples, the tools, the packaging (images, Mac wheel) and this site, and its
manifest `glacier.lock.toml` pins the commit of every other component. The contribs that ride on
it (the FNO hydros, FastHydro, Visualization) are described in [Contribs](../contribs/index.md),
with how to install them.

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
| glacier-contrib | [glacier-hic/glacier-contrib](https://github.com/glacier-hic/glacier-contrib), branch `glacier` | the [contribs](../contribs/index.md) |
| glacier-analysis | [glacier-hic/glacier-analysis](https://github.com/glacier-hic/glacier-analysis) | the physics analyses, their notebooks, the ROOT readers and the Rivet analyses; the manifest names the commit each release was tested with |
| Production images | `ghcr.io/glacier-hic/glacier-prod` | everything above, built, for Linux with NVIDIA GPUs (amd64 and arm64) |
| Development images | `ghcr.io/glacier-hic/glacier-dev` | the build environment without sources, for a source build on Linux with NVIDIA GPUs |
| Mac wheel | the [glacier releases](https://github.com/glacier-hic/glacier/releases) | everything above, built for Apple Silicon with Metal, installed with uv; from 1.3 its lock adds glacier-contrib and glacierfno (glacier-ml-fno) as wheels from their releases, and mlx: the 3+1D FNO hydro |
| FNO models (2+1D) | [Zenodo record 16647726](https://doi.org/10.5281/zenodo.16647726) | the trained 2+1D FNO hydro models and their training data ([2+1D FNO hydro](../contribs/fno.md#where-the-models-come-from)) |
| glacier-ml-fno | [glacier-hic/glacier-ml-fno](https://github.com/glacier-hic/glacier-ml-fno), its site [glacier-hic.github.io/glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/) | the training code of the 3+1D FNO (`glacierfno`); the trained runs on the OSDF (`osdf:///fno4hic/RHIC/models/`); [3+1D FNO hydro](../contribs/fno3d.md) runs them in a job |

`tools/glacier fetch` puts every component at its manifest commit; `tools/glacier status`
shows what differs. See [Source build](../install/source.md).

## Versions that belong together

| glacier | components | Mac wheel | container | glacier-analysis |
|---|---|---|---|---|
| `v1.4.0` | the commits of its `glacier.lock.toml`; MUSIC4GPU `v1.5gpu`, glacier-contrib 1.4.0 (`glacier-v1.4.0`), glacierfno 0.6.0 (glacier-ml-fno `glacier-v0.6.0`) | 1.4.0 (with glacierfno 0.6.0, glacier-contrib 1.4.0, mlx 0.33.0) | `cu126-v1.4.0` (`cu130-v1.4.0`, `cu124-v1.4.0`); glacier-ml-fno's `cu126-v0.6.0`, `cu130-v0.6.0` on them | the commit its manifest names |
| `v1.3.0` | the commits of its `glacier.lock.toml`; glacier-contrib 1.3.0 (`glacier-v1.3.0`), glacierfno 0.5.0 (glacier-ml-fno `glacier-v0.5.0`) | 1.3.0 (with glacierfno 0.5.0, glacier-contrib 1.3.0, mlx 0.33.0) | `cu126-v1.3.0` (`cu130-v1.3.0`, `cu124-v1.3.0`); glacier-ml-fno's `cu126-v0.5.0`, `cu130-v0.5.0` on them | the commit its manifest names |
| `v1.2.0` | the commits of its `glacier.lock.toml` | 1.2.0 | `cu126-v1.2.0` (`cu130-v1.2.0`, `cu124-v1.2.0`) | tested with the commit its manifest names; its own versions ([glacier-analysis's README](https://github.com/glacier-hic/glacier-analysis#versions)) |
| `v1.1.0` | the commits of its `glacier.lock.toml` | 1.1.0 (glacier-macos; pyglacier 1.1.x on top: [Python-only patch releases](../install/mac.md)) | `cu126-v1.1.0` (`cu130-v1.1.0`, `cu124-v1.1.0`) | the commit its manifest names |
| `v1.0.0` | the commits of its `glacier.lock.toml` | 1.0.0 | `cu126-v1.0.0` (`cu130-v1.0.0`, `cu124-v1.0.0`) | the commit its manifest names |
| `main` | the commits of its `glacier.lock.toml` | | `cu126` (moving) | `main` |

The container images and the Mac wheel of a release are built from its manifest, so there is
nothing to match by hand: with a source build, `tools/glacier fetch` does the same.
glacier-analysis `main` needs GLACIER's readers (`pyglacier`); its tag `v1.9` is for js-contrib v1.9.

Up to v1.9 the stack was js-contrib's: js-contrib in an X-SCAPE `contrib` tree, the images
`jhputschke/xscape-prod:cu126-v1.9` (Docker Hub), the Mac wheels on
[jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos/releases); js-contrib v1.9
and GLACIER v1.0.0 give identical production files.
