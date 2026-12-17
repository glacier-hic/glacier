# ROOT, bulk and FNO files

The hydro evolution itself, cell by cell and frame by frame, as ROOT files or as the HDF5 schema
the FNO models train on, and the PyTorch hydro module that runs such a model inside X-SCAPE. The
guides are [ROOT and C++](../../analysis/root.md), [2+1D FNO hydro](../../contribs/fno.md) and
[FastHydro](../../contribs/fasthydro.md).

## Examples

### Read a ROOT bulk file

Files of X-SCAPE's C++ `FastRootBulkWriter` hold one event per entry; the reader returns numpy
arrays and the grid (needs `uproot`):

```python
from pyglacier.fast_root_bulk import read_fast_root_bulk

d = read_fast_root_bulk("hydro_evo_fast.root", entry_stop=2)     # the first two events
evo = d["events"][0]              # (ntau, nx, ny, neta, 4) float32
d["features"]                     # ('energy_density', 'vx', 'vy', 'vz')
d["ntau"], d["tau_freezeout"]     # frames written and the end of the hydro, per event
x = d["grid"]["x"]                # cell centres [fm]; also "y", "eta", "dx", "tau_min", "dtau"
```

### The hydro of a live event as numpy

Inside a `per_event` loop ([Run events](run.md)), after the hydro ran:

```python
from pyglacier.utils import bulk_info_to_numpy

arr = bulk_info_to_numpy(driver.hydro.get_bulk_info(), n_features=4)
# (ntau, nx, ny, 4): energy density, temperature, vx, vy
```

The full 3+1D evolution, one τ frame at a time, is
`driver.hydro.get_bulk_info().frame_numpy(k)` (`(nx, ny, neta, 4)`: energy density, vx, vy, vz),
listed under `EvolutionHistory` on [C++ bindings](core.md).

## Reading and writing ROOT

::: pyglacier.fast_root_bulk

::: pyglacier.bulk_root_writer

## The FNO4d HDF5 schema

::: pyglacier.fast_h5_bulk

::: pyglacier.bulk_sources

::: pyglacier.fno_h5_writer

::: pyglacier.h5_compression

::: pyglacier.repad_h5

### The layout, for readers

`pyglacier.evolution_layout` is what a reader needs to know about these files: which dataset
holds which evolution (`arr`, `arr_bg`, `both`), their freeze-out vectors and the file's
freeze-out convention (`live_frames`), the grid attributes, and the shared-background row
views with the events that own each background. `PairFile` reads through it, and so does
glacier-ml-fno's [`EvolutionArray`](https://glacier-hic.github.io/glacier-ml-fno/data/reader/), the lazy reader its training uses.
`tests/pyglacier/test_evolution_layout.py` writes a small file with each writer and reads it
back through this module.

::: pyglacier.evolution_layout

### One frame per chunk

`python -m pyglacier.rechunk_h5` rewrites files that store a whole event per chunk (the FNO4d
data files, fast_data and FastHydro output, files converted from ROOT) with one τ frame per
chunk, as glacier's writers do, so that reading a few frames, a crop or one channel no longer
decompresses the whole event. On a 25-event FNO4d file (65 × 65 × 33 × 39): 939 → 658 MiB
with Blosc-zstd, and a 5-frame window read 5× faster.

::: pyglacier.rechunk_h5

## The PyTorch hydro module

`PyFNOHydro` and `fno_config_from_xml` are glacier-contrib's `pyfnohydro`
([`contribs/PyFNOHydro`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro),
`pip install -e ".[fno]"` in a glacier-contrib clone); `pyglacier.fno_hydro` forwards to it with a
DeprecationWarning. The guide: [2+1D FNO hydro](../../contribs/fno.md).

## Conversions

::: pyglacier.utils
