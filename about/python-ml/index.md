# Python and machine learning

X-SCAPE is a C++ framework. GLACIER opens it to Python, not as a wrapper that runs a finished binary, but down to the module level: Python can drive the event loop, read every intermediate result as numpy arrays, and replace any stage of the simulation with a class of its own. This page explains why that matters for heavy-ion physics and what you can do with it today; the [Python section](https://glacier-hic.github.io/glacier/python/index.md) shows how. The machine-learning modules built on it, the FNO hydros among them, are in [Contribs](https://glacier-hic.github.io/glacier/contribs/index.md); the 3+1D FNO surrogates are trained in [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/), which has its own site.

## Why Python

**Machine learning lives in Python.** Neural networks are trained, evaluated and changed in PyTorch. A surrogate model that is only usable after it has been exported, frozen and re-linked into C++ is slow to iterate on. With GLACIER a PyTorch model can be a JETSCAPE module: it receives the initial condition from the framework, predicts the medium, and Matter, LBT and iSS run on its prediction as they would on MUSIC.

**Hydro surrogates need hydro.** A Fourier neural operator (FNO) learns the map from an initial condition to the full space-time evolution of the medium. In 2+1D it reproduces MUSIC orders of magnitude faster ([Phys. Rev. C 113, 014904 (2026)](https://doi.org/10.1103/jsh8-6tm7)). Training it, and the 3+1D and jet-deposition models that follow, takes many MUSIC evolutions in a format a training code reads directly. The productions write exactly that.

**Jets in a medium need pairs.** To learn how a jet changes the medium, a model needs the same event twice: once without the jet and once with its deposited energy, on an identical initial condition. Then `arr - arr_bg` is the jet's effect and nothing else. The two-stage productions (MUSIC, GPU) and FastHydro (a fast solver written in PyTorch) both write such pairs.

**Physics modules are faster to prototype in Python.** An idea for an energy-loss kernel or a hadronization model can be written as a Python class in an afternoon and run inside the full event, next to the C++ modules, without recompiling X-SCAPE. Once it works, it ports to C++ line by line, because the Python interface keeps the C++ names and argument order.

**Analysis is in numpy, awkward and FastJet.** Hadrons, partons and showers come out of an event, or out of the production files, as numpy arrays and nested awkward arrays with four-vector kinematics, ready for `fastjet` and histogramming.

## What works today

| you want to                                                                                                                           | use                                                                                                                              | page                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| run events from Python and read every result as numpy                                                                                 | pyjetscape_core and the Pythonic layer                                                                                           | [The Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md)   |
| replace a stage (hard process, energy loss, hadronization, ...) with your own Python class                                            | the module base classes, `@js.module`                                                                                            | [Writing modules in Python](https://glacier-hic.github.io/glacier/python/modules/index.md) |
| run a 2+1D PyTorch FNO as the hydro, live, while you train it                                                                         | [`PyFNOHydro`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFNOHydro) (glacier-contrib's `pyfnohydro`) | [2+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno/index.md)              |
| run the 3+1D FNO of [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/) as the hydro of a job, with 3D MC-Glauber and iSS | [`PyFnoHydro3d`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFnoHydro3d) (glacier-contrib)            | [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md)            |
| train and evaluate 3+1D FNO surrogates on the productions                                                                             | [glacier-ml-fno](https://github.com/glacier-hic/glacier-ml-fno) (`glacierfno`)                                                   | [its own site](https://glacier-hic.github.io/glacier-ml-fno/)                              |
| make large samples of jet-deposition pairs fast, on CPU, CUDA or Apple MPS                                                            | FastHydro                                                                                                                        | [FastHydro](https://glacier-hic.github.io/glacier/contribs/fasthydro/index.md)             |
| produce FNO training data with the real MUSIC + jet chain on GPUs                                                                     | the Au+Au jet production                                                                                                         | [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md)     |
| analyse hadrons and jets from the production files                                                                                    | HadronArray, awkward, FastJet                                                                                                    | [Analyse](https://glacier-hic.github.io/glacier/analysis/index.md)                         |
| look at the medium and the shower in 3D                                                                                               | the PyVista scripts                                                                                                              | [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/index.md)  |

Python modules run in the container and with the Mac wheel as they are: no compiler is needed. PyTorch is needed only for the FNO hydros and FastHydro, and only a [source build](https://glacier-hic.github.io/glacier/install/source/index.md) has it (the `js_fno` environment); the container and the wheel do not.

## Where the pieces live

- **GLACIER** ([glacier](https://github.com/glacier-hic/glacier)): `pyglacier`, the bindings and the Pythonic layer, the production drivers that write the training data, the readers.
- **[Contribs](https://glacier-hic.github.io/glacier/contribs/index.md)** ([glacier-contrib](https://github.com/glacier-hic/glacier-contrib)): the modules on top, pinned with each GLACIER release: the [3+1D](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md) and [2+1D](https://glacier-hic.github.io/glacier/contribs/fno/index.md) FNO hydros, [FastHydro](https://glacier-hic.github.io/glacier/contribs/fasthydro/index.md) and the [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/index.md).
- **[glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/)** ([repository](https://github.com/glacier-hic/glacier-ml-fno)): the 3+1D FNO itself: models, normalization, training, evaluation, and the trained runs on the OSDF. It reads the productions' files and has its own releases and site; PyFnoHydro3d imports its inference code to run a trained model in a job.

## Next steps

- [The Python layers](https://glacier-hic.github.io/glacier/python/index.md): where the bindings come from, and a first event from Python.
- [Contribs](https://glacier-hic.github.io/glacier/contribs/index.md): the FNO hydros, FastHydro and the 3D visualization.
- [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/): training and evaluating the 3+1D FNO on the productions.
- [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md) of the chain the modules plug into.
- [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md): why the MUSIC productions that make the training data are fast.
