# Python

GLACIER's Python interface, the package `pyglacier` (`import jetscape` is the same package), lets you run X-SCAPE events from Python, read what every module produced as numpy arrays while the event is still in memory, and put modules of your own, written in Python, into the chain. Use it when the productions' command-line scripts are not enough: for a study of your own, for a notebook, for machine learning, or to try a new physics module without touching C++. Why this matters for ML is on [Python and machine learning](https://glacier-hic.github.io/glacier/about/python-ml/index.md).

## The three layers

```mermaid
flowchart TB
    A["Your script or notebook"] --> B["Pythonic layer<br/>per_event, final_parton_array(), HadronArray,<br/>to_awkward, select, @js.module"]
    B --> C["jetscape package (pure Python)<br/>drivers, HDF5 writers and readers,<br/>PyFNOHydro, utils"]
    C --> D["pyjetscape_core (pybind11)<br/>X-SCAPE's C++ classes with their C++ names"]
    D --> E["X-SCAPE + MUSIC4GPU, iSS, Pythia, ..."]
```

- **pyjetscape_core** is the compiled extension: pybind11 bindings of X-SCAPE's classes (`JetScape`, `JetScapePerEvent`, `Parton`, `FourVector`, `PartonShower`, the module base classes, MUSIC, iSS access, ...) with their C++ names and argument order, so C++ code ports line by line. Every module base class has a *trampoline*: a Python subclass runs as a real JETSCAPE module.
- **The `jetscape` package** is pure Python around it: event-loop drivers (pyglacier.run_jetscape), the HDF5 writers and readers of the productions, [`PyFNOHydro`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro) (glacier-contrib's `pyfnohydro`), conversion helpers (pyglacier.utils), and pyglacier.paths / JobDir, which find the X-SCAPE tree and give each run a working directory. The HDF5 readers work without the compiled extension; `jetscape.HAS_CORE` says whether it is there.
- **The Pythonic layer** is installed onto the bound classes by `import pyglacier`: numpy record arrays instead of column indices, hadrons as one array per field, awkward views with `vector` kinematics, an event loop that is a context manager, and modules that declare their XML parameters. It only adds names, so code written against the bare bindings keeps working.

In code, `import pyglacier as js` gives the package and the Pythonic layer; the bound classes themselves are in `pyglacier.pyjetscape_core`:

```python
import pyglacier as js                         # package + Pythonic layer
from pyglacier import pyjetscape_core as core  # the bound C++ classes: core.JetEnergyLoss, core.FourVector, ...
```

PyTorch: import it first

`torch` and the compiled extension each bring an OpenMP runtime; the one loaded second can crash the process. When you use PyTorch, `import torch` **before** `import pyglacier`. On macOS `import pyglacier` does this for you if PyTorch is installed.

## Where you get it

**Container:**

The production image `ghcr.io/glacier-hic/glacier-prod` has `pyjetscape_core` and the `jetscape` package on `PYTHONPATH`, plus the analysis packages (awkward, vector, FastJet, Jupyter). PyTorch is not included. Copy the examples out of the read-only image once, and clone the analyses next to them:

```bash
mkdir -p work
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 \
  xscape-examples /work
git clone https://github.com/glacier-hic/glacier-analysis.git work/js-analysis   # the analyses
```

Details: [Production container](https://glacier-hic.github.io/glacier/install/container/index.md).

**Mac (xscape wheel):**

The `xscape` wheel (X-SCAPE with MUSIC4GPU for Metal, and the compiled `pyjetscape_core`) and the `pyjetscape` wheel (the `jetscape` package) install into one Python environment; `import pyglacier` finds the compiled core there. PyTorch is not included. Copy the examples, and clone the analyses next to them:

```bash
xscape-examples ~/xscape
git clone https://github.com/glacier-hic/glacier-analysis.git ~/xscape/js-analysis   # the analyses
```

Details: [Mac (xscape wheel)](https://glacier-hic.github.io/glacier/install/mac/index.md).

**Source build:**

Build a glacier checkout with the bindings into `external/xscape/build_gpu`, where pyglacier.paths looks. The presets set `-DUSE_MUSIC=ON` and `-DUSE_3DGlauber=ON`, which the bindings need (MUSIC's wrapper, iColoredHadronization and iMATTER), and MUSIC on the GPU:

```bash
conda activate js_fno                  # its install script installed pyglacier (editable)
cd glacier
python tools/glacier fetch
python tools/glacier build --preset cuda                         # metal on a Mac
python -c "import pyglacier; print(pyglacier.HAS_CORE)"               # True
git clone https://github.com/glacier-hic/glacier-analysis.git ~/js-analysis   # the analyses
```

The extension must be built for the Python you run it with. Details: [Source build (conda)](https://glacier-hic.github.io/glacier/install/source/index.md).

With only the [analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md) (no X-SCAPE build) you can read and analyse every production file, but not run events. The physics analyses themselves are not part of the package: they are in [js-analysis](https://github.com/glacier-hic/glacier-analysis), which you clone in any of these setups ([Choose your setup](https://glacier-hic.github.io/glacier/install/index.md)); the building blocks they share are in the `jetscape` package ([Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md)).

## A first event from Python

This runs one O+O event through the whole chain (3D MC-Glauber, Pythia with initial-state radiation, MUSIC, Matter, hadronization) with the user XML of the Pythonic example and prints what the jet left behind. Save it as `my_first.py` in `pythonic/` of your examples, next to `oo_workflow.xml`:

```python
import numpy as np
import pyglacier as js

with js.JobDir("out_first", "oo_workflow.xml") as job:          # a private working directory
    with js.per_event(job.main_xml, job.user_xml, n_events=1) as driver:
        for i in driver.events():                                # results are in memory here
            partons = driver.energy_loss_manager.final_parton_array()   # numpy records
            jet = driver.hadronization_manager.hadron_array()          # HadronArray
            print(f"event {i}: {len(partons)} final partons,",
                  f"leading parton pT {np.hypot(partons['px'], partons['py']).max():.1f} GeV,",
                  f"{len(jet)} jet hadrons")
```

Run it there:

**Container:**

```bash
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" \
  -w /work/examples/pythonic ghcr.io/glacier-hic/glacier-prod:cu126 python my_first.py
```

**Mac (xscape wheel):**

```bash
cd ~/xscape/examples/pythonic && python my_first.py
```

**Source build:**

```bash
cd glacier/examples/pythonic && python my_first.py
```

On a GB10 (v1.9, CUDA) it took a few seconds and printed `event 0: 8 final partons, leading parton pT 19.8 GeV, 87 jet hadrons`; another GPU gives slightly different numbers.

- `js.JobDir(out_dir, user_xml)` copies the XML to `out_dir/`, points its relative paths at the X-SCAPE build, and runs inside `out_dir/work/<name>`, because MUSIC, 3dMCGlauber and iSS read and write files in the current directory. Write your own outputs to absolute paths.
- `js.per_event(...)` as a context manager runs `Init()` on entry and `Finish()` on exit; `driver.events()` yields once per event, after the event ran and before its memory is freed.

A longer version that writes the hadrons to files is `pythonic/oo_workflow.py` (`python oo_workflow.py --events 3 --seed 7 --outdir out_oo`).

## Three ways to drive a run

|                 | how                                                        | modules come from                                                              | event loop |
| --------------- | ---------------------------------------------------------- | ------------------------------------------------------------------------------ | ---------- |
| A, from the XML | `pyglacier.run_jetscape.run_automatic(main_xml, user_xml)` | the XML (C++ factory, plus registered Python modules)                          | C++        |
| B, by hand      | `run_manual(main_xml, user_xml, modules=[...])`            | a Python list; the user XML sets `<enableAutomaticTaskListDetermination>false` | C++        |
| C, per event    | `js.per_event(main_xml, user_xml, tasks=None)`             | the XML, or `tasks=[...]` as in B                                              | Python     |

Mode C is the one to use for analysis and for anything that reads results: only there is each event's data still in memory when your code runs.

## Pages in this section

- [The Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md): running events, the result arrays, hadrons, awkward, FastJet, showers.
- [Writing modules in Python](https://glacier-hic.github.io/glacier/python/modules/index.md): your own hard process, energy loss, hadronization, afterburner or writer, with a worked example.
- [Live PyTorch FNO hydro](https://glacier-hic.github.io/glacier/python/fno/index.md): a PyTorch Fourier neural operator as the hydro module.
- [FastHydro](https://glacier-hic.github.io/glacier/python/fasthydro/index.md): MC-Glauber and a 3+1D hydro solver in PyTorch, with jet-deposition pairs.
- [3D visualization](https://glacier-hic.github.io/glacier/python/visualization/index.md): the medium and the parton shower in PyVista.
- [Python API](https://glacier-hic.github.io/glacier/python/api/index.md): every class and function with its signature and documentation, generated from the source.

The full reference of the bindings and the package is [`python/README.md`](https://github.com/glacier-hic/glacier/blob/main/python/README.md); all examples are listed in [`examples/README.md`](https://github.com/glacier-hic/glacier/blob/main/examples/README.md).
