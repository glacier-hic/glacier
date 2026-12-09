# About GLACIER

GLACIER (GPU-accelerated Liquefier And Coupled In-medium Energy-loss Routines) builds on the [JETSCAPE](https://github.com/JETSCAPE/JETSCAPE) / [X-SCAPE](https://github.com/JETSCAPE/X-SCAPE) heavy-ion event generator (new feature releases will be included; it is meant for C-SCAPE, which is in development, too) with significant improvements: the hydrodynamics and liquefier on the GPU (CUDA, Metal), much faster particlization, and the production machinery, much of it contributed back to the upcoming X-SCAPE 3.0 release. It packages tested, pinned combinations of these components in one manifest. The framework and its physics modules stay in X-SCAPE. GLACIER adds what is needed to run them at scale and to use the results: GPU hydrodynamics, Python bindings and a Python layer, HDF5 writers and the readers that analyse their files (the `pyglacier` package), the production scripts, containers and a Mac wheel, and data sharing on the Open Science Data Federation (OSDF). Machine-learning hydro modules and the other contribs live in [glacier-contrib](https://github.com/glacier-hic/glacier-contrib), which plays the role for it that [fastjet-contrib](https://fastjet.hepforge.org/contrib/) does for FastJet. Up to its release v1.9 all of this was js-contrib, the contrib package of X-SCAPE. The physics analyses built on these readers, and the analysis environment, are in their own repository, [glacier-analysis](https://github.com/glacier-hic/glacier-analysis).

The physics is the standard X-SCAPE multistage chain: a 3D Monte Carlo Glauber initial state with dynamical strings, PYTHIA 8 hard scatterings, MATTER + LBT jet energy loss with recoils, energy–momentum deposition of the jet into the fluid, 3+1D viscous MUSIC hydrodynamics, Cooper–Frye particlization with iSS and string hadronization of the jets. GLACIER's productions run this chain on the GPU for large event samples: Au+Au with a jet and its medium response, O+O with initial-state radiation, and Pb+Pb Z+jet.

This section explains why the package exists, what physics the productions contain, how the GPU and Python parts fit in, and what to cite. To get going right away, see [Install](https://glacier-hic.github.io/glacier/install/index.md) and [Run](https://glacier-hic.github.io/glacier/run/index.md).

- **Why GLACIER**

  ______________________________________________________________________

  What it adds on top of X-SCAPE: large GPU productions with jets and their wake, ML training data, Python access to the framework, portable setups and open data.

  [Why GLACIER](https://glacier-hic.github.io/glacier/about/why/index.md)

- **The physics**

  ______________________________________________________________________

  The event chain as the productions configure it, stage by stage, from the initial state to the hadrons, with the parameters and the publications behind each module.

  [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md)

- **GPU acceleration**

  ______________________________________________________________________

  MUSIC on CUDA and Metal: what runs on the GPU, how close it is to CPU MUSIC, and the throughput per machine.

  [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md)

- **Python and machine learning**

  ______________________________________________________________________

  The framework in Python, modules written in Python, and Fourier neural operator (FNO) hydro with PyTorch.

  [Python and machine learning](https://glacier-hic.github.io/glacier/about/python-ml/index.md)

- **Publications and citing**

  ______________________________________________________________________

  The papers behind the framework and every module, and how to cite GLACIER.

  [Publications and citing](https://glacier-hic.github.io/glacier/about/references/index.md)
