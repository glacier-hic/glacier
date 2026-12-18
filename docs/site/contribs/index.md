# Contribs

GLACIER's contribs are modules and tools that sit on top of the framework but are not part of
the productions: neural-network surrogates of the hydro, a fast PyTorch hydro solver, 3D
rendering. They live in **glacier-contrib**
([glacier-hic/glacier-contrib](https://github.com/glacier-hic/glacier-contrib), branch
`glacier`; js-contrib's repository until its move), organised like fastjet-contrib: each contrib
in its own folder under
[`contribs/`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs), switched on
separately. glacier's manifest `glacier.lock.toml` pins its commit, so these pages describe the
contribs of the GLACIER version they belong to.

**The productions don't need glacier-contrib.** The build presets compile X-SCAPE without it
(`USE_JS_CONTRIB=OFF`), and no production driver imports it.

## The contribs

| Contrib | What it is | Build | Extra dependencies | Page |
|---|---|---|---|---|
| [PyFnoHydro3d](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFnoHydro3d) | the 3+1D FNO of [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/) as the hydro of a job (3D MC-Glauber strings → FNO → SurfaceFinder, iSS, and MATTER + LBT in its medium), and the same surface and hadronization for MUSIC and FNO evolution files | pure Python, on pyglacier | PyTorch, glacierfno (glacier-ml-fno) | [3+1D FNO hydro](fno3d.md) |
| [PyFNOHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro) | a 2+1D hydro module in Python backed by a PyTorch FNO, and the FNO's tensor helpers (`pyfnohydro`; `pyglacier.fno_hydro` forwards to it) | pure Python, on pyglacier | PyTorch (`pip install -e ".[fno]"` in a glacier-contrib clone) | [2+1D FNO hydro](fno.md) |
| [FnoHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/FnoHydro) | Fourier-neural-operator hydrodynamics as a C++ module through LibTorch, plus the bulk ROOT I/O library | C++ (`-DUSE_JS_CONTRIB=ON -DUSE_JS_FNO_HYDRO=ON`) | libtorch (~2 GB), ROOT | [2+1D FNO hydro](fno.md#the-c-fnohydro-libtorch) |
| [FastHydro](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/FastHydro) | MC-Glauber initial state and a fast 3+1D Milne finite-volume hydro solver, with the MATTER + LBT → CausalLiquefier jet-deposition workflow and paired background/jet evolutions | pure Python, on pyglacier | PyTorch, scipy, h5py, pyyaml | [FastHydro](fasthydro.md) |
| [Visualization](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/Visualization) | 3D PyVista rendering of the hydro evolution, resampled from Milne to Cartesian coordinates, with a jet parton-shower overlay | pure Python, on pyglacier | pyvista, scipy, vtk, imageio (`imageio-ffmpeg` for `.mp4`) | [3D visualization](visualization.md) |

Only FnoHydro has a CMake build. The others read the framework through pyglacier's bindings and
so need a current `pyjetscape_core`. glacier-contrib installs as one Python distribution,
`glacier-contrib` (`[fno]` adds PyTorch).

Each contrib's `README.md` in the repository is its developer documentation: its files, its
classes and its tests. These pages are for running it.

## Where the models come from

The FNO contribs run models trained outside GLACIER:

- **2+1D:** the models of [Phys. Rev. C 113, 014904 (2026)](https://doi.org/10.1103/jsh8-6tm7),
  on Zenodo ([2+1D FNO hydro](fno.md#where-the-models-come-from)).
- **3+1D:** **glacier-ml-fno**, the training code of the 3+1D FNO on GLACIER's MUSIC
  productions: models, normalization, training, evaluation and the trained runs on the OSDF.
  Its own site is [glacier-hic.github.io/glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/)
  ([how it fits with GLACIER](https://glacier-hic.github.io/glacier-ml-fno/about/glacier/)).
  The [3+1D FNO hydro](fno3d.md) page shows how to run one of its models in a GLACIER job.

## Installing glacier-contrib

| setup | glacier-contrib |
|---|---|
| [production image](../install/container.md) | included: pip-installed from `/opt/glacier/external/glacier-contrib` (FastHydro, PyFNOHydro, PyFnoHydro3d; the image has no PyTorch, the glacier-ml-fno image has) |
| [analysis venv](../install/analysis-env.md) | the Visualization scripts, cloned into the venv's glacier checkout; FastHydro with `--with-fasthydro` |
| [source build](../install/source.md) (the conda environment, `js_fno` by default) | `tools/glacier fetch` puts it in `external/glacier-contrib` (in X-SCAPE's `external_packages/js-contrib` up to 1.2; the fetch moves such a checkout). The environment's install script installs it only if the fetch ran first; in the guide's order, install it after the fetch: `pip install -e "external/glacier-contrib[fno]"` |
| [Mac wheel](../install/mac.md) | not included: clone glacier-contrib and install it into the wheel's environment, as below |

glacier-contrib is not on PyPI. From a clone (branch `glacier`), into an environment that has
`pyglacier` (a source build, the Mac wheel or the image):

```bash
git clone -b glacier https://github.com/glacier-hic/glacier-contrib.git && cd glacier-contrib
pip install -e .            # FastHydro, PyFNOHydro's config and rebinning helpers
pip install -e ".[fno]"     # + PyTorch: PyFNOHydro, FastHydro's torch solver
```

The [3+1D FNO hydro](fno3d.md#what-you-need) also needs glacierfno from a glacier-ml-fno
checkout.

The repositories, images and versions that belong together are listed in
[Repositories and versions](../reference/contribs.md).
