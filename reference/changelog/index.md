# GLACIER changelog

GLACIER's own changes, release by release, newest first, starting with what is on `main` and not yet released. The full entries are in [`CHANGELOG.md`](https://github.com/glacier-hic/glacier/blob/main/CHANGELOG.md). What changed in X-SCAPE and the packages GLACIER pins (MUSIC4GPU, iSS, 3dMCGlauber, freestream-milne, the LBT tables), each change with what it does to the output, is on [X-SCAPE and package changes](https://glacier-hic.github.io/glacier/reference/changes/index.md).

## Unreleased (main, since 1.4.0)

- **Less host time and memory per jet event, the same output** (MUSIC4GPU #39, X-SCAPE #20, iSS #3, pyglacier): one job alone on the GB10 (Au+Au 0–10 %, 4 threads) a jet event 3.68 → 3.44 s without the iSS change, and the peak memory of a 40-event job 5.67 → 4.78 GiB; iSS's correlated sampling 26–32 % less time per surface (a Pb+Pb dijet event on an RTX 3090 box 3.23 → 2.94 s); the GPU grid's buffers kept between MUSIC runs (set-up of a jet event on an RTX 3090 0.52 → 0.24 s); pair and particlize files written on the job's threads. With jobs sharing a busy GPU the gain is the memory per job.
- **`MUSIC_CUDA_SYNC=poll`** (opt-in): for one job per GPU on a GB10 a jet event 3.44 → 2.87 s; no gain on a discrete GPU or with jobs sharing the GPU ([Speed settings](https://glacier-hic.github.io/glacier/run/speed-settings/index.md)).
- **The 3D Pb+Pb inputs have the Pb+Pb refit of the bulk** (arXiv:2601.17234, Table V: y-loss 2.8, freeze-out at 0.12 GeV/fm³): dNch/dη falls by 4–8 %, to 1–3 % above ALICE at |η| < 0.5 and 0–40 %. Not combinable with samples made before. The old settings stay as `PbPb_0_10_jet_ml-wake.xml`, for the LHC wake model trained on them.
- **The O+O and Ne+Ne inputs at 5.36 TeV are removed for now** ([Extra hard scatterings](https://glacier-hic.github.io/glacier/run/extra-hard/#oo-and-nene-at-536-tev)).
- **Fixed, changes results:** `hist`, `total` and `jet_minus_background(fragments=True)` subtract the negative hadrons (`pstat` < 0) in the jet files of productions with recoils and no liquefier; before they added them ([Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/#2-histograms-totals-and-the-wake)).
- **Fixed:** NaN hadrons and unphysical energies far forward in Pb+Pb (iSS #4, X-SCAPE #21); |η| < 5 is unchanged. Needs a rebuild.
- **Fixed:** reading decayed hadrons stopped with "Pythia failed to decay a 3212" when a Σ⁰'s rounded mass was just above the threshold of its rare decay to Λe⁺e⁻.

## 1.4.0 (2026-12-22)

Against 1.3.0 the jets' results change and hadron samples are other draws of the same distributions; MUSIC's hydro has no new default. With MUSIC4GPU `v1.5gpu`, glacier-contrib 1.4.0 and glacierfno 0.6.0:

- **The jets' medium:** between the ηs grid points of a stored hydro evolution the flow velocity is interpolated in Milne components (X-SCAPE #15). Matter, LBT and the liquefier read that medium, so showers differ event by event from 1.3.0's; hadrons made from a stored evolution have dN/dη within 1.3 % of MUSIC's up to |η| = 3 and v₂, v₃ within 1 %.
- **iSS samples correlated by default:** the same distributions (every observable within 0.3 % over 400 Au+Au events), other draws, the same hadrons at any thread count; `--uncorrelated-sampling` continues a campaign begun with the conventional sampling.
- **Viscous corrections on the FNO route, by default:** πμν and Π rebuilt from the predicted evolution (X-SCAPE `HistoryViscous`), so iSS applies δf; against MUSIC from the same strings yields and ⟨pT⟩ within 0.5 %, v₂{2} −2.7 ± 0.9 %; `--no-viscous` gives the ideal surface. `U800_s2` is the default run ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#viscous-corrections-the-default)).
- **iSS 40–60 % less time per surface, the same hadrons** (glacier-hic/iSS#2): the yields per thermodynamic state of the surface instead of per cell.
- **The FNO route's freeze-out surface, 2–5× faster, same output:** `SurfaceFinder` reads the node temperatures and the interpolation straight from the stored records (X-SCAPE `d9b7df1`, #8), and PyFnoHydro3d's cells get their field names once. Per event at 5 threads: GB10 1.02 → 0.47 s, M3 Max 1.43 → 0.40 s.
- **The FNO route's load in one compiled pass, same output:** T, P and s from the EoS and the speed limit in one pass (`pyglacier` `store_fluid_cells_with_eos_3d`, `speed_above`; glacier-contrib #121). Per event: GB10 0.78 → 0.24 s, M3 Max 0.88 → 0.16 s; 4 FNO jet jobs on the GB10 1,519 → 1,706 events/h.
- **Opt-in: MUSIC's freeze-out surface on the GPU** (`--surface-gpu` in the four MUSIC drivers, `<Hydro><MUSIC><freeze_out_surface_gpu>1`; MUSIC4GPU FreezeoutGPU, Metal and CUDA): the same cells as the CPU search in every check, the energy through the surface within 2.3e-7, Cornelius in float. 0.20–0.24 s instead of 1–3 s per event; one job 4.9 → 4.0 s per event on the GB10, but no more events per hour when 4 jobs share the GPU, so it stays off by default. Not bit-identical with CPU-surface files: one setting per campaign.
- **Opt-in: the FNO route's surface search on the GPU** (`run_fno_live.py --surface-gpu`, PyFnoHydro3d `<surface_gpu>`, `find_freezeout_surface(..., gpu=True)`; MUSIC4GPU IsosurfaceGPU): the same cells, the energy within 5e-6; 0.54 → 0.24 s per event on the GB10.
- **MUSIC's viscous update as one GPU kernel, same output** (CUDA; MUSIC4GPU #33): GPU time per two-stage Au+Au jet event 2.41 → 2.01 s, 5 jobs sharing a GB10 1,190 → 1,370 events/h. Bit for bit the four kernels' result with nvcc 13.0 (a source build on the GB10); every process tests that and falls back if a build differs, which the three production images (nvcc 12.4, 12.6, 13.2) and the RTX box's build (12.9) do ([details](https://glacier-hic.github.io/glacier/about/gpu/#less-work-per-step)).
- **Opt-in: the jet leg's own active region** (`run_prod_jet.py --active-region-jet 0.1`, with `--hadrons-only` or `--particlize-only`): MUSIC_2 evolves only the cells near its freeze-out surface (46 % of its blocks) and still starts from MUSIC_1's checkpoint; the background and the showers are untouched, the wake changes by less than 0.03 % per event (60 events). 1,370 → 2,190 events/h.
- **Opt-in: MUSIC's KT fluxes once per face** (`--face-flux`, `<kt_face_flux>1`; CUDA): the ideal step −32 %, 2,190 → 2,620 events/h on top; float rounding (yields within 2 × 10⁻⁷). One setting per campaign.
- **Fixed:** in a MUSIC job the flow velocity's Milne interpolation (X-SCAPE #15, 2026-12-20) was on or off by chance: a flag in X-SCAPE's `EvolutionHistory` that switches it off was never initialized ([what it changed](https://glacier-hic.github.io/glacier/reference/changes/#glaciers-x-scape-branch-and-its-packages)). Jobs in which it was on are unchanged, bit for bit. Which a job had followed incidental details of its invocation: on the GB10 two of four regression jobs ran without it on 2026-12-20 and none of twelve reruns on 12-22; the standard job had it off on the RTX 3090 box. A production made between 2026-12-20 and this fix can be a mix, job by job.
- **Fixed:** reading decayed hadrons stopped with "Pythia failed to decay a 3212" when a Σ⁰'s rounded mass (`--keep-bits-p`) fell below the Λγ threshold; such a mass now gets the PDG mass (`pyglacier.decays`, #26). Only hadrons that could not decay are affected.
- **The CPU freeze-out search's interpolation** in MUSIC, rewritten field by field: bit-identical, 2–12 % faster.
- **`js_fno`:** its own CUDA at PyTorch's version (13.0 or 12.9, from the driver), GCC 14 and ROOT 6.36; glacierfno and pelicanfs installed by default; on macOS conda-forge only, PyTorch from conda-forge, `--preset metal-conda`.
- **Build presets:** X-SCAPE's own HepMC writers are no longer built (`cuda`, `metal`, `cpu`), as in the production image; HepMC3 files come from `glacier-to-hepmc3`.
- **Docs:** [Speed settings](https://glacier-hic.github.io/glacier/run/speed-settings/index.md), every setting that makes a production faster, on or off by default; the GPU page and the 3+1D FNO page with the December measurements; the analyses in a source build need no `use_tree.sh`.

The details are in the CHANGELOG's 1.4.0 section.

## 1.3.0 (2026-12-18)

The MUSIC route gives the same files as 1.2.0; the FNO route's surface is found about 15× faster:

- **The 3+1D FNO hydro on a Mac:** the Mac wheel installs glacierfno 0.5.0 (MLX on Metal, no PyTorch), glacier-contrib 1.3.0 (PyFnoHydro3d) and mlx 0.33.0 by default; `glacier-fetch-data fno MV_s2` fetches a trained model, `glacier-selftest` checks the FNO ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#on-a-mac-the-mac-wheel-from-13)).
- **glacier-contrib out of X-SCAPE's tree:** `external/glacier-contrib`, pip-installed (the image, the install scripts); the old name `js-contrib` works until 2.0; the `cuda-fno` preset is dropped.
- **Containers:** `glacier-overlay TREE CMD` runs a newer glacier tree of the image's X.Y in the image you have, recorded in `campaign.env` ([Changing GLACIER's Python code](https://glacier-hic.github.io/glacier/install/container/#changing-glaciers-python-code-glacier-overlay)).
- **The OSDF:** `glacier-osdf` registers a new client when the issuer has forgotten the old one.
- **X-SCAPE** (glacier-hic/X-SCAPE `glacier` `ede5356`): the faster 3+1D SurfaceFinder (a node table, temperatures from the stored cells on the stored grid: 30 s → 2 s per FNO surface), which now sets the surface cells' charge densities (#5, #6); the banner says 1.3.0.

The details are in the CHANGELOG's 1.3.0 section.

## 1.2.0 (2026-12-14)

No physics change (the gate's twelve productions give the same datasets as 1.1.0's):

- **Productions:** the slim medium copy by default in every driver (`--bulk-info slim|full`, ~13 instead of ~30 GB for a 3D Pb+Pb job, identical files) and in the jet and Z+jet XMLs; `--parton-ptmin`, a pT cut on the hardest parton.
- **Campaigns:** `campaign.env`, the campaign's settings, for every campaign (local, 2-GPU, SLURM), so a re-run with other settings stops; `run_jobs.sh --like OLD/campaign.env` runs a pilot's or a campaign's settings again.
- **Clusters:** the SLURM scripts run every driver, chain stage 2 (`HADRONIZE=1`), load modules (`MODULES=`), use node-local Apptainer folders, and take `OMP_THREADS` ([Clusters](https://glacier-hic.github.io/glacier/run/clusters/index.md)).
- **Data:** `upload_follow.py --delete KINDS` for any kind of file; reading a running campaign with `HadronFileReader(..., live=True)`.
- **Fixes:** iSS's SMASH-list decays no longer kill a job; uploads include every hadron file.
- **X-SCAPE** (glacier-hic/X-SCAPE `glacier`, X-SCAPE 2.1.1 with the back-ported fixes and features of the 3.0 release candidate): the start-up banner in ASCII when the locale is not UTF-8 (`GLACIER_BANNER`); **MUSIC4GPU** v1.4.1gpu with its Zenodo DOI.

The details are in the CHANGELOG's 1.2.0 section.

## 1.1.0

The production folders renamed and the commands added (`glacier-prod`, `glacier-run-jobs --driver`, `glacier-hadronize`, `glacier-rehadronize`, the converters), again with identical production files. Its X-SCAPE is [glacier-hic/X-SCAPE](https://github.com/glacier-hic/X-SCAPE) `glacier`: X-SCAPE `contrib` plus the build hook of pyglacier's bindings (`PYGLACIER_SOURCE_DIR`), which changes no output ([X-SCAPE and package changes](https://glacier-hic.github.io/glacier/reference/changes/index.md)).

## 1.0.0

js-contrib v1.9's stack under one name, one manifest and one Python API, with identical production files; the CHANGELOG has a table of where everything went (the package `pyglacier`, `production/`, `examples/`, `tools/`, the images, the Mac wheel). js-contrib's own release notes up to v1.9: [`docs/notes/RELEASE_v1.9.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/RELEASE_v1.9.md).
