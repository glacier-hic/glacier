# Changelog

GLACIER's releases. The physics changes of the components are listed where they are made:
X-SCAPE's in its [`RELEASE_NOTES.md`](https://github.com/JETSCAPE/X-SCAPE/blob/contrib/RELEASE_NOTES.md)
(also the site's [Changes](https://glacier-hic.github.io/glacier/reference/changes/) page),
MUSIC4GPU's in [glacier-hic/MUSIC4GPU](https://github.com/glacier-hic/MUSIC4GPU). Up to v1.9 the
stack was js-contrib's: its release notes are in
[`docs/notes/RELEASE_v1.9.md`](docs/notes/RELEASE_v1.9.md).

## Unreleased

### New

- **A training record of the wake** (`run_prod_jet.py --hadrons-only --wake-record`,
  `pyglacier.wake_record`): `<stem>_wake.h5` with, per jet event, the droplets, the background
  fluid along each droplet's way and the wake's mean hadrons without sampling noise
  (glacier-contrib's `SmoothHadrons`), in rapidity bins of 0.25. `--wake-scales`, `--wake-scale-every`: the jet leg
  repeated on the same background with the droplets' four-momenta scaled.
  `--wake-background-map`: also the whole background in cells of about 1 fm. Off by default; the
  hadron files are identical with and without it.

- **The wake from a trained model** (`run_prod_jet.py --hadrons-only --wake-model FILE`,
  `pyglacier.wake_model`): the second hydro run and iSS on its surface are replaced by a network
  that gives the wake's hadrons from the droplets and the background. Writes
  `<stem>_hadrons_bulk_wake.h5` in place of `bulk_jet`: signed hadrons, those with `pstat` < 0
  count with weight −1. `HadronFileReader`, `JetEvents`, the ROOT and the HepMC3 converter read
  it. The model file refuses a job with other physics settings than its training; any impact
  parameters inside the trained range are accepted, another pT̂ range or other cell sizes of
  the hydro give a warning, and
  another system or centrality needs `--wake-model-untested`. Jets, fragments
  and background of a seed are the same with and without it. A model's `.npz` file needs only
  NumPy (`pyglacier.wake_network`), its `.pt` file PyTorch; the models come from
  glacier-hic/glacier-ml-wake.

- **Reading events after SMASH** (`HadronFileReader(..., afterburner="smash")`, also
  `JetEvents.from_stem`): the bulk legs are SMASH's files, `<stem>_smash_hadrons_bulk_{jet,bg}.h5`
  next to the original ones or in `afterburner_dir`; the jet's own hadrons and a modelled wake,
  which SMASH did not see, come from the original files. A missing SMASH file is an error; with a
  modelled wake a warning says that only the background was rescattered. The files are made by the
  driver in glacier-hic/smash-fast (`afterburner/`).

- **Undecayed bulk hadrons from a bulk-only job** (`run_prod_jet_single.py --bulk-only
  --bulk-keep-primaries N`): `<stem>_hadrons_bulk_bg_primary.h5` with the first N samples per
  hydro event as iSS drew them, in full precision and with positions, the input for SMASH
  (glacier-hic/smash-fast). Sample k is the same draw as sample k of the decayed file. Off by default.

- **`weight` in single events**: `jet_event` and `background_event` give per hadron 1, or −1 for the
  ones to subtract (`pstat` < 0: a modelled wake's missing hadrons, the medium's holes).

### Faster

- **Less host time and memory per jet event, the same output** (the speed assessment of
  2026-12-23/24: glacier-hic/MUSIC4GPU#39, glacier-hic/X-SCAPE#20,
  glacier-hic/iSS#3, and pyglacier). After 1.4.0's kernel speed-ups a jet event of the
  two-stage chain is bound by the host between the GPU's steps. One job alone, `--hadrons-only`,
  the hadron files identical to 1.4.0's in every case:

    - GB10, Au+Au 0–10 %, 4 threads, the blocking wait: a jet event 3.68 → 3.44 s without the
      iSS change (with it and `MUSIC_CUDA_SYNC=poll`: 2.82 s); the peak memory of a 40-event
      job 5.67 → 4.78 GiB.
    - GB10, `run_prod_jet_single.py`, 40 events: 55.6 → 48.3 s with the lookups alone.
    - GB10, the two-stage job with pair and particlize files, 10 events: 86.7 → 72.7 s.

  With several jobs sharing a GPU that is already busy the rate changes little (5 jobs on the
  GB10: 2,697 → 2,737 events/h with the first five of these changes); the gain there is the
  memory per job. The parts:
    - **iSS, correlated sampling** (glacier-hic/iSS#3): the block yields two species
      at a time in a 2-double vector, the cell blocks by counting instead of a sort, the states
      numbered on the job's threads. The sampling step per surface 26–32 % shorter (GB10, Pb+Pb
      at 3 threads: 582 → 417 ms; RTX 3090 box, Pb+Pb dijets at 3 threads: 1,027 → 760 ms, a jet
      event 3.23 → 2.94 s). The new file is built without floating-point contraction and
      checks itself against the old loop; `ISS_BLOCK_YIELDS=loop` and `ISS_PREPARE_SERIAL=1`
      give the code as before.
    - **Memory** (X-SCAPE `MusicWrapper`, MUSIC4GPU `release_hydro_info_upto`): the framework's
      copy of a new background's evolution is made in blocks, MUSIC gives each copied block's
      pages back, and the previous medium's buffer is freed before MUSIC builds the new one. The
      store and the copy are never both whole in memory, which was a job's peak.
      `XSCAPE_KEEP_HISTORY_BUFFER=1`: as before.
    - **The GPU grid's buffers are kept between MUSIC runs** (CUDA): a leg no longer frees and
      page-locks its staging memory again. The MUSIC set-up of a jet event on an RTX 3090 (Pb+Pb,
      134 × 134 × 80) 0.52 → 0.24 s; on the GB10 43 → 17 ms per leg. `MUSIC_GPU_GRID_REUSE=0`:
      as before.
    - **Medium lookups** (`EvolutionHistory`): no message formatting for points outside the
      history, cosh and sinh once per η<sub>s</sub> value, and `get()` on a record store through
      the records' own interpolation. A jet event on a reused medium 293 → 104 ms.
    - **The jet source:** the liquefier's grid source visits only the droplets that deposit at
      the query time (`LiquefierBase::deposits_at`; MUSIC's source pre-pass 0.105 → 0.027 s per
      jet leg on the GB10), and MUSIC runs a substep whose source fill wrote nothing as one
      without a source. `XSCAPE_JET_SOURCE_SKIP=0`, `MUSIC_SOURCE_SKIP_EMPTY=0`: as before.
    - **`MUSIC_CUDA_SYNC=poll`** (opt-in, CUDA): the host asks the GPU every 50 µs whether a
      substep is done. For one job per GPU on a GB10, where the blocking wait returns 0.3–1.3 ms
      late on every substep: a jet event 3.44 → 2.87 s at the CPU time of `block`. Nothing to
      gain on an RTX 3090 (the blocking wait returns after 41 µs) or with jobs sharing the GPU;
      the launchers keep `block`.
    - **The pair and particlize writers** (pyglacier): `get_native_frame_numpy` reads a stored
      frame on the job's threads (`PairH5Writer.Exec` 2.24 → 1.29 s per jet event), and Blosc
      compresses on the job's threads: `h5_compression.blosc_threads()` sets `BLOSC_NTHREADS`,
      when the environment has none, to `OMP_NUM_THREADS` (at most 8). The values read back are
      the same; the bytes of a compressed chunk can differ in the order of its blocks.

### Changed

- **The 3D Pb+Pb inputs have the Pb+Pb refit of the bulk** (`config/PbPb_0_10_jet.xml`,
  `PbPb_0_30_ZJet.xml`; arXiv:2601.17234, Table V): `ylossParam4At10` 2.95 → 2.8 and freeze-out at
  0.12 GeV/fm³ (136 MeV) instead of T = 150 MeV. dN_ch/dη falls by 4–8 %: 1–3 % above ALICE at
  |η| < 0.5 and 0–40 % (before 6–8 %), still 12–13 % above at 2 < |η| < 3.5 (208 events). Samples from
  before and after are not combinable; `--wake-model` refuses a Pb+Pb model trained before. The old
  settings are kept as `config/PbPb_0_10_jet_ml-wake.xml`, for jobs with the LHC wake model
  `wake_PbPb_0_80_v1`, which was trained on them. The Au+Au, 200 GeV O+O and 2+1D inputs are unchanged.

- **The O+O and Ne+Ne inputs at 5.36 TeV are removed for now** (`config/OO_5360_jet.xml`,
  `NeNe_5360_jet.xml`): their bulk was the RHIC fit, refitted neither for the LHC nor for small
  systems. They are in 1.4.0 (`git show v1.4.0:production/config/OO_5360_jet.xml`). `grid_oo.yaml` and
  the p+p reference `pp19_5360.xml` stay.

- **Events that MUSIC cut off at the edge of its grid are left out by every reader.** If the
  freeze-out surface reaches the transverse edge, MUSIC stops the event there and its hadrons are
  wrong; the jobs already flagged this (`jet_hit_boundary`, `bg_hit_boundary`), but nothing used
  the flag. `HadronFileReader` now gives these events no number and warns (`left_out()` lists
  them; `n_events` and all averages are without them), `Hadrons.from_h5` and `HadronArray.from_h5`
  leave them out with a warning, `JetEvents`, `HadronFile.sample_event` and `read_units` refuse
  them (`CutOffEventError`), and the ROOT and HepMC3 converters do not export them. In a campaign
  with such an event, the global event numbers after it shift by one; without one, nothing changes.
  The jobs' `.json` counts them (`events_cut_off`), `glacier-jobmon` shows them, hadronize.py
  copies the flags to the hadron files' `units/`, and the wake record flags its scaled reruns.
  Found in 1 of 2,000 Au+Au 0–10 % dijet events, where a jet deposited energy at r = 13 fm.
- **glacier-contrib pinned at `0625e98`** (glacier-hic/glacier-contrib#128, #129, #130):
  `pyfnohydro3d.smooth_iss`, the mean of iSS's samples of a surface.
- **X-SCAPE pinned at `2322dc0`** (glacier-hic/X-SCAPE#20), **MUSIC4GPU at
  `973ea93`** (glacier-hic/MUSIC4GPU#39) and **iSS at `87c9189`**
  (glacier-hic/iSS#3): the entries under Faster. The regression gate on the GB10 (levels 1 and 2, 2026-12-24): all 1,126 tests pass, and every dataset of the 11 short productions is identical to the 1.4.0 reference's; the files differ only in the iSS commit they record.

### Fixed

- **Negative jet hadrons are subtracted in histograms**: with recoils and no liquefier, `jet_frag` and
  `extra_frag` hold the medium's holes as hadrons with `pstat` < 0. `hist`, `total` and
  `jet_minus_background(fragments=True)` of `HadronFileReader`, and `hist` and `total` of `Hadrons`,
  added them; they now count with weight −1, as those of a modelled wake did already. **Results of these
  functions change for such files** (3D Pb+Pb R_AA production: 44 % of the jet files' hadrons), all others are
  the same bit for bit. Scripts that read the hadrons and subtract them themselves are not affected. A script
  that gave these functions the sign in `weights` must drop it, and `weights` of w² no longer sum to a
  variance for such files: use the error the functions return.

- **SMASH files next to the original ones were read as further events**: `HadronFileReader` and
  `h5_to_root` on such a folder counted every event twice, half of them without the jet's own
  hadrons. They now read the original files only, unless `afterburner="smash"` asks for SMASH's.

- **Broken hadrons no longer stop an analysis** (`pyglacier.decays`, so every reader that decays).
  Pb+Pb files made with an iSS before `15f2f88` hold a few far forward hadrons with NaN momenta
  (`PbPb_0_10`: about one per sample), and reading such a sample raised "Pythia failed to decay a
  111". These hadrons are now left out, and a hadron that Pythia cannot decay stays undecayed. Both
  give a warning with pid, pT, η and φ (the first 10 one by one, then the count) and are counted in
  `n_dropped` and `n_undecayed`. Read as stored (`decay_to=None`), the NaN hadrons are still there.
  Files without them read bit for bit as before.

- **No NaN and no unphysical hadrons far forward** (iSS at `15f2f88`, glacier-hic/iSS#4; X-SCAPE's
  `get_iSS.sh` has the same pin, X-SCAPE at `950e322`, glacier-hic/X-SCAPE#21). iSS boosted cells and decay products with
  single-precision velocities, which lose 1/γ² from γ ≈ 1000 on. Pb+Pb samples at 5.02 TeV had about 35
  NaN hadrons per million, which stopped reads with "Pythia failed to decay", and hadrons of up to tens
  of TeV. One 0–10 % event, 300 samples, the same surface and seed: 343 NaN → 0 in 9.4 million hadrons,
  and the energy per sample is 874 ± 1 instead of 890 ± 1 TeV (the surface carries 869). |η| < 5 is
  unchanged to 1e-4; at |η| 8–9 there are about 1 % fewer hadrons with 4–7 % lower ⟨pT⟩. Needs a rebuild.
  Files written before keep their NaN; do not combine them with new ones beyond |η| ≈ 5.
- **Reading decayed hadrons: a Σ⁰ whose rounded mass is just above Λe⁺e⁻** (`pyglacier.decays`).
  1.4.0 gives a mass below the lightest threshold (Λγ, 1.1157 GeV) the PDG mass. An energetic Σ⁰
  rounded by `--keep-bits-p` to 1.1172–1.119 GeV is above it, but when Pythia picks Σ⁰ → Λe⁺e⁻
  (0.5 %, threshold 1.1167 GeV) it finds no phase space, and the read stopped with "Pythia failed
  to decay a 3212" (one of 1.8 million Σ⁰ of a p+p sample at 5.02 TeV). A hadron Pythia cannot
  decay now gets the PDG mass and a second try, counted in `n_mass_reset`; all other decays are
  the same as before. Python only, no rebuild. `tests/pyglacier/test_decays.py`.

## 1.4.0 (2026-12-22), tag `v1.4.0`

### New

- **Viscous terms rebuilt from a stored hydro history** (X-SCAPE `HistoryViscous`; pyglacier
  `viscous_history.fill_viscous`, binding `fill_viscous_from_history`). A history that holds
  only e and the flow velocity (an FNO prediction, MUSIC's evolution on an output grid) gave
  freeze-out surfaces without π^μν and Π, so iSS applied no δf: protons −28 %, ⟨pT⟩ +6 to
  +13 %, v₂ +12 %, v₃ +30 % against MUSIC's own surface (0–10 % Au+Au, grid check, 100
  events). `HistoryViscous` integrates MUSIC's relaxation equations through the stored frames
  (τ_π = 5η/(e+P), δ_ππ, λ_πΠ; τ_Π, δ_ΠΠ; MUSIC's η/s(T), ζ/s(T), parametrization 3, read
  from the production's XML), from π = Π = 0, and sets π (projected to each cell's u) and Π
  on the surface cells. On MUSIC's own surface it gives MUSIC's δf to 0.5 % in yields and
  ⟨pT⟩, 1 % in v₂, 3 % in v₃; hadrons from the history's own surface match MUSIC's to 1 % at
  mid-rapidity in yields, ⟨pT⟩, v₂ and v₃. Navier–Stokes alone suffices for Π but not for π
  (1.5× too large, 3–10× before τ = 2 fm/c). CPU (OpenMP): 1.9 s per surface on one thread,
  0.6 s on five (M3 Max); the GPU, opt-in (`gpu=True`; music4gpu `HistoryViscousGPU`, Metal
  and CUDA, float, 1e-6 of the CPU's values): 0.08–0.13 s. Off unless called. X-SCAPE
  `4656992` (glacier-hic/X-SCAPE#15), MUSIC4GPU `d4577ca` (glacier-hic/MUSIC4GPU#32).
- **The FNO route, opt-in** (glacier-contrib `fcf2e0d`, glacier-hic/glacier-contrib#124):
  `--viscous` / `--viscous-gpu` in `run_fno_live.py` and `hadronize_evolution.py` (the module's
  `<viscous>`), the transport parameters from the file's production XML or the training
  production's string stage; the hadron files record `surface_ideal` and `viscous`. Off by
  default until the FNO's viscous hadrons have been compared with MUSIC's. On the GB10 0.4 s
  per event on the CPU, 0.09 s on the GPU.
- **glacier-analysis `71f40a7`** (glacier-hic/glacier-analysis#17): `hydro_hist_vs_surface`'s
  `hist_visc` variant (the viscous terms rebuilt from the history; `--viscous-gpu`).
- **The FNO route rebuilds the viscous terms by default** (glacier-contrib `31955c5`, glacier-hic/glacier-contrib#126):
  `run_fno_live.py`, the module (`<viscous>` 1) and `prepare_job`; `--no-viscous` or
  `<viscous>0` for an ideal surface; `hadronize_evolution.py`, which compares evolutions, stays
  ideal unless `--viscous`. Against MUSIC from the same strings (U400_s2, 200 events of Au+Au
  0–10 % with jets, 100 iSS samples): dN<sub>ch</sub>/dη 0.995, yields and ⟨pT⟩ within 0.5 %,
  v₂{2} −2.7 ± 0.9 %, v₃{2} −3.3 ± 1.7 % (below 0.6 GeV; v_n(pT) above agree), the jets' hadrons
  within the errors above 4 GeV. Cost on an M3 Max: 0.62 s per event on the CPU, 0.11 s with
  `--viscous-gpu`.
- **U800_s2 is the default FNO run** (glacier-hic/glacier-ml-fno#25): the four-velocity target on
  800 training events, the best fields on the 0–10 % test set; `glacierfno-fetch` also offers
  U400_s2 and MX400_s1 (0–10 % and 30–40 %, for 0–40 % by interpolation), all with MLX weights
  on the OSDF. A model interpolates between trained centralities, it does not extrapolate.
- **glacier-analysis `b05bdb5`** (glacier-hic/glacier-analysis#19): `viscous_corr` section 8,
  MUSIC against the FNO with the viscous rebuild, both from the strings, and their timing on an
  M3 Max (2 jobs side by side: MUSIC 5.1–5.5 s per event, the FNO 4.0–5.0 s).


- **`run_prod_jet.py --active-region-jet EPS[,HALO]` (opt-in): the jet leg's own active
  region.** The background's evolution is the medium the showers and the liquefier read, also
  outside the freeze-out surface; of the jet leg's evolution only the surface is used when the
  job does not store it. With `--active-region-jet 0.1` (halo 4 by default) MUSIC_2 evolves
  only the blocks within 4 cells of e > 0.1 GeV/fm³ (0.41 of the freeze-out energy density),
  46 % of them (42–50 % per jet leg), and still starts from MUSIC_1's checkpoint; MUSIC_1 is not
  touched. Six 0–10 % Au+Au backgrounds, 60 jet events, against the whole grid: the same
  showers, jet-leg surfaces within 1.6e-5 in cells and 4e-6 in the pion yield, the wake
  (jet leg − background, pion dN/dy, smooth Cooper–Frye) within 0.03 % in every event (rms
  0.007 %). GPU kernel time per jet event 2.01 → 1.17 s; 5 jobs sharing the GB10
  1,370 → 2,190 events/h. The driver takes it only with `--hadrons-only` or
  `--particlize-only` (outside its region the jet leg's stored evolution is frozen), with
  the MUSIC_2 restart, and, with `--active-region` for the background too, only if the
  background's region contains the jet leg's; a region the user XML gives MUSIC_2 itself is
  checked in the same way. Higher thresholds were scanned and not recommended: frozen cells
  keep their energy density, and at 0.2 GeV/fm³ a late droplet lifted such cells above
  freeze-out in one event of 30 (+1.3 % wake). The job's `.json` records it (`"hydro"`:
  `active_region_jet`). X-SCAPE: the active region's tags per MUSIC instance
  (glacier-hic/X-SCAPE#17); MUSIC4GPU: a run may start from the checkpoint of a run that
  evolved a larger region, and a threshold at or above the freeze-out energy density is
  refused (glacier-hic/MUSIC4GPU#36). CUDA and Metal: on an M3 Max (100 × 100 × 60 grid) the
  jet legs evolve 31–33 % of their blocks, backgrounds and showers are bit-identical, the wake
  within 0.008 % per event, a 6-event job 33.0 → 26.8 s.
- **`--face-flux` (opt-in, `run_prod_jet.py` and `run_prod_jet_single.py`): MUSIC's KT fluxes
  once per face** (`<Hydro><MUSIC><kt_face_flux>1`; MUSIC4GPU `gpu_ideal_faces`, CUDA, 3+1D). The ideal step
  computed the flux through every face in both cells that share it; with the conserving flux
  rule the two are the same flux, so it is computed once, per block of 8 × 8 × 4 cells: the
  ideal step 1,696 → 1,145 µs per substep, GPU kernel time per jet event another −16 %,
  2,190 → 2,620 events/h on top of the two above. Not bit-identical (float rounding):
  six backgrounds and 60 jet events against the fluxes per cell give the same showers,
  surfaces within 10 of 1.1 M cells, pion yield and ⟨pT⟩ within 2e-7, v₂ within 2e-5, the
  wake within 0.006 % per event. Needs the conservation fixes (the driver refuses it with
  `--no-hydro-fixes`); one setting per campaign; recorded in the job's `.json` (`"hydro"`:
  `kt_face_flux`). In the one-stage chain (4 jobs, one medium per jet event) 1,535 → 1,765
  events/h, which is the FNO route's rate (1,628 with its viscous rebuild, 1,746 without). On
  a 2+1D grid the kernel has nothing to share and is slower, so MUSIC keeps the fluxes per
  cell there, with a line in the log. For CUDA: the Metal port (glacier-hic/MUSIC4GPU#35) gives the same results at rounding level but is
  17 % slower per step on an M3 Max, so leave it off
  on a Mac. glacier-hic/MUSIC4GPU#34, glacier-hic/X-SCAPE#18.

### Changed

- **iSS samples correlated by default** (`production/config/hadronize.xml`
  `<correlated_sampling>1`): random numbers addressed by the cell, so the sampling runs on a
  job's threads and gives the same hadrons at any thread count (iSS 30–55 % less time per
  surface at 5 threads; about the same CPU time). The same distributions as the conventional
  sampling: 400 Au+Au 0–10 % events per mode (M3 Max, 40 samples, the same hydro), every
  observable within 0.3 % (v₂{2} +0.2 ± 1.1 %, π± +0.14 % at 2σ, the multiplicity
  fluctuations per sample the same). Other draws: `--uncorrelated-sampling` (`hadronize.py`,
  `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_prod_wake_2d.py`)
  keeps the conventional sampling, to continue a campaign begun with it. The hadron files and
  the jobs' `.json` record the mode as `iss_sampling`; `correlated_sampling` keeps meaning the
  legs paired (`--correlated`, which needs correlated sampling).
- **The FNO route too** (glacier-contrib `4027b0b`, glacier-hic/glacier-contrib#122: `run_fno_live.py`, `hadronize_evolution.py`):
  `--uncorrelated-sampling`, and its hadron files record `iss_sampling`.

- **X-SCAPE pinned at `521cb3c`** (glacier-hic/X-SCAPE#16, #17, #18, and #19: the start-up
  banner's GLACIER version 1.4.0) and **MUSIC4GPU at `be68a30`, its release `v1.5gpu`**
  (glacier-hic/MUSIC4GPU#33 to #38; Zenodo 10.5281/zenodo.25548526, all versions
  10.5281/zenodo.25202789): the entries of this section that name those pull requests. The
  regression gate on the GB10 (2026-12-22): all tests pass, and the short productions give
  the data of the build before bit for bit in every job in which that build's Milne flag
  read 0 (see Fixed).
- **glacier-contrib pinned at its release 1.4.0** (`eff2b26`, glacier-hic/glacier-contrib#127;
  the tag `glacier-v1.4.0` and its wheel come with this release). Since `31955c5` also:
  FastHydro's tests find X-SCAPE's main XML in the glacier-contrib layout (`4a96b7a`), so the
  one test of the gate's level 1 that had failed since the contribs moved out of X-SCAPE's
  tree passes.

### The `js_fno` environment (`tools/conda_install`)

- **Its own CUDA:** conda-forge's nvcc and CUDA runtime at the CUDA version of PyTorch's wheels
  (`cuda-version`, pinned in the environment's `conda-meta/pinned`), so MUSIC and PyTorch share
  one runtime. A CUDA toolkit of the system is no longer used: Ubuntu's CUDA 12.4 (an RTX 3090
  workstation, driver R550) needed workarounds (its libraries invisible to conda's linker, and
  `import torch` failing after `import pyglacier` on its older runtime).
- **The CUDA version comes from the driver**, not from an installed nvcc: CUDA 13 → 13.0 (`cu130`,
  the GB10), CUDA 12.x → 12.9 (`cu129`, PyTorch 2.13; R550 runs it). Both take GCC 14 and ROOT
  6.36. (First 12.6: its nvcc needs GCC 13, with which conda-forge's ROOT is 6.34, too old for
  pyglacier's C++ RNTuple writers; an explicit `12.6` still gets GCC 13 and ROOT 6.34.)
- **The dry run finds a conda that isn't on `PATH`**, as the install scripts do.
- **macOS:** the build script stopped at the C++ install with `_CUDA_PKGS[@]: unbound variable`:
  macOS runs `bash` 3.2, for which an empty array under `set -u` is unbound (the Mac has no CUDA
  packages). 3dMCGlauber `1792dd3` (glacier-hic/3dMCGlauber#2): the libtool sed of
  `get_LHAPDF.sh` works with macOS's BSD sed.
- **glacierfno and pelicanfs by default:** glacier-ml-fno's inference package (`glacier-v0.5.0`)
  with its 4D neuraloperator, which replaces PyPI's (no 4D models), and pelicanfs for `osdf://`.
  `JS_FNO_NO_GLACIERFNO=1` skips it, `JS_FNO_GLACIER_ML_FNO=<dir>` installs it editable from a
  checkout.
- **A conda that isn't on `PATH`** (no `conda init`) is found and used, and the script ends with
  the `source …/conda.sh && conda activate` line for such shells.
- The pinned scripts (`pinned/`) are unchanged.
- **Pins:** 3dMCGlauber `002e1e8` (glacier-hic/3dMCGlauber#1: LHAPDF 6.2.1 builds with conda's
  GCC 14, and `Metropolis.e` links the bundled LHAPDF next to conda-forge's `lhapdf`);
  glacier-contrib `18e22a9` (glacier-hic/glacier-contrib#120: PyFnoHydro3d imports torch before
  pyglacier's core).

### macOS (the Source build route, checked on macOS 26.2)

- **Every conda call is conda-forge only** (`--override-channels`): a Miniconda base without a
  `.condarc` also listed `defaults`, and libmamba 1.5 aborted the ROOT solve.
- **PyTorch from conda-forge**, solved with ROOT ≥ 6.36 in the compilers' step, then `libcxx-devel` at the
  major version of that clang (both pinned; libc++ 21's headers don't compile with clang 18):
  PyPI's wheels bring their own libomp (`OMP: Error #15` next to the env's), `compilers` alone
  took clang 21 and then only ROOT 6.34, and the build linked the SDK's libc++ next to the env's
  (a crash at exit). The Accelerate BLAS step is gone (it existed for PyPI torch's libomp).
- **`--preset metal-conda`**: `metal` plus `-DOpenMP_libomp_PREFIX=$CONDA_PREFIX` and
  `-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local`, so Homebrew's libomp, HDF5 and Pythia
  headers stay out; `metal` is unchanged for the M3's build.
- 3dMCGlauber `2d26ca1` (glacier-hic/3dMCGlauber#3): LHAPDF configures on Apple Silicon in conda,
  stops at its first error, and downloads with curl where wget is missing.
- `pyglacier/__init__.py`: the import-order comment says that no order helps PyPI's macOS torch.

### Docs

- The 3+1D FNO page: the default run and the runs' centrality range, the viscous rebuild as the
  default with the comparison with MUSIC from the same strings (figures), and the timing on a
  Mac; the quickstart, physics, GPU and speed-settings pages follow.

- **The analyses in a source build need no `use_tree.sh`:** `js_fno` has the checkout's
  pyglacier and glacier-contrib, and `pyglacier.paths` finds `production/` and the build. The
  step is gone from the Source build, home, first-event and Analyse pages; `use_tree.sh` (fixed
  for 1.3's `external/glacier-contrib` in glacier-hic/glacier-analysis#16) is for another tree.

### Faster

- **The freeze-out surface's storage is kept between MUSIC runs** (glacier-hic/MUSIC4GPU#37):
  every run grew a new 140 MB surface vector, with its copies and page faults, which was most
  of the GPU surface search's time on an RTX 3090 (4.6 s per job of 11 legs for 0.57 s of
  kernels). The same surface, cell for cell. GB10 with `--surface-gpu`: the search 0.37 →
  0.26 s per leg, the hydro part of a jet event 2.11 → 1.96 s.
- **MUSIC's viscous update as one GPU kernel, the same output** (MUSIC4GPU
  `gpu_viscous_fused`, CUDA; glacier-hic/MUSIC4GPU#33). After the solvers' stop at float
  resolution the step kernels are bound by memory traffic on a GPU that shares the host's
  memory (the GB10): ~200 floats per cell and substep crossed the memory interface, 45 of them
  the state. θ, a^μ, σ^μν, the advection of W^μν and Π and their relaxation were four kernels
  with five buffers between them; one kernel does them with the intermediate values in
  registers: 1,689 → 978 µs per substep for that part, GPU kernel time per two-stage Au+Au jet
  event 2.41 → 2.01 s, 5 jobs sharing the GB10 1,190 → 1,370 events/h. Bit for
  bit the four kernels' result (the job's hadron files and both legs' surfaces are identical);
  because that depends on how the compiler contracts products into FMAs, every process
  compares the two paths in its first 32 substeps and every 512th after them and falls back
  to the four kernels if they differ. `MUSIC_VISCOUS_FUSED=0`: the four kernels; `=check`:
  both in every substep, the number of differing floats printed. On by default; no setting.
  **With nvcc 12 the two paths differ** (an RTX 3090 box with 12.9.86, and the kernels with
  the production image's 12.4.131: about 3 floats in 10,000 per substep), so such a build
  keeps the four kernels by itself, logs it once per process, and gains nothing by default;
  `MUSIC_VISCOUS_FUSED=1` uses the fused kernel there at rounding level (at most 6 of 1.14 M
  surface cells per event; 533 → 392 µs per substep on the 3090).
  **The 1.4.0 images keep the four kernels too** (checked on the GB10 after the release):
  `cu130` is built with nvcc 13.2, whose fused kernel differs in about 500 floats per substep
  on the 87 × 87 × 60 grid, and `cu126` with 12.6. So far the bits agree only with nvcc
  13.0.88, the GB10's source build. Forced in the `cu130` image (`MUSIC_VISCOUS_FUSED=1`
  against `=0`, one background and 10 jet events): the same showers, surfaces within 5e-6 in
  cells, pion yields within 1.2e-7, the wake within 0.002 % per event.
  For CUDA: on Metal the kernel's port (glacier-hic/MUSIC4GPU#35) is neither bit-identical
  (about 13 % of the floats differ, at rounding) nor faster on an M3 Max, so a Mac build keeps
  the four kernels unless `MUSIC_VISCOUS_FUSED=1` asks for it.
- **iSS 40–60 % less time per surface, the same hadrons:** iSS `e0ea702`
  (glacier-hic/iSS#2; X-SCAPE `0ce7f28`, glacier-hic/X-SCAPE#14). The particle yields per
  thermodynamic state of the surface instead of per cell (a MUSIC Au+Au surface: ~13,000
  states for 1.2M cells, 99 % on the isotherm), the sampling tables built with them in one
  pass on the job's threads, correlated sampling's block yields in one pass. Bit for bit the
  same hadrons (M3 Max and GB10: conventional and correlated sampling at 1 and 5 threads,
  40 and 100 samples, the FNO route). iSS per surface (MUSIC Au+Au, 40 samples): M3 Max
  2.85 → 1.15 s on one thread, 1.18 → 0.63 s on five; GB10 2.2 → 1.05 s, 0.96 → 0.55 s;
  correlated sampling on five threads 0.80 → 0.39 s (M3 Max), 0.84 → 0.42 s (GB10).
- **The FNO route's freeze-out surface, 2–5× faster, same output:** X-SCAPE `d9b7df1`
  (glacier-hic/X-SCAPE#8): `SurfaceFinder` reads the node temperatures and interpolates at the
  surface elements straight from the stored records (`EvolutionHistory::GetCellTemperature`,
  `GetInterpolated`; unit test `evolution_fast_reads`), and `store_fluid_cells_from_numpy_3d`
  sets the field names through `SetDataInfo` (before, every cell read looked each name up again,
  which also slowed Matter's and LBT's medium lookups in the FNO route). Surface per event (live
  FNO jet route, 5 events), 1 / 5 threads: M3 Max 5.6 → 1.2 s / 1.43 → 0.40 s, GB10 3.63 → 1.20 s /
  1.02 → 0.47 s; hadron files bit-identical on both. MUSIC's own surface is unchanged.
- **The FNO route's load in one compiled pass, same output:** `PyFnoHydro3d.load` (glacier-contrib
  `5680bfd`, glacier-hic/glacier-contrib#121) fills `bulk_info` through pyglacier's new `store_fluid_cells_with_eos_3d`: T, P and s
  from the EoS table as `np.interp` gives them, bit for bit (its rounding probed once per table:
  `eos_interp_numpy_like`; the FMA that clang's numpy uses or not), the interval by index on the
  uniform hotQCD table, and the copy into record order per (x, y, η) run, in parallel. Its speed
  limit tests every cell's speed in one pass (`speed_above`) and changes only those over c on their
  flat indices; `edge_report` evaluates T only on the edges. The load per event (5 threads):
  M3 Max 0.88 → 0.16 s, GB10 0.78 → 0.24 s; the same `bulk_info` and hadron files as before on
  both (the M3 Max's numpy fuses the slope term, the GB10's does not: the probe picks each).
  4 FNO jet jobs side by side on the GB10: 1,519 → 1,706 events/h; one job alone 4.15 → 3.60 s
  per event.
- **The FNO route's freeze-out surface on the GPU, opt-in (`run_fno_live.py --surface-gpu`):**
  X-SCAPE's `SurfaceFinder` (`set_gpu`, `SurfaceFinderParams::gpu`; X-SCAPE `58c0095`, glacier-hic/X-SCAPE#12) hands the
  3+1D crossing test and Cornelius to MUSIC4GPU's new `IsosurfaceGPU` (`071e997`, glacier-hic/MUSIC4GPU#31; Metal and CUDA;
  the same flat Cornelius in float as MUSIC's own GPU surface): the same cubes (the test exact),
  the fields at the elements, the cells and their order as on the CPU. Only where the lattice is
  the stored grid (PyFnoHydro3d's default) and the node temperatures are finite; otherwise it says
  why and searches on the CPU. pyglacier: `find_freezeout_surface(..., gpu=True)`; glacier-contrib:
  `PyFnoHydro3d.surface(gpu=True)`, the module's `<surface_gpu>`. M3 Max, 100 FNO events (MV_s2,
  seed 11): the same cell count in every event (55,786,044), the energy through the surface within
  3e-6 (median), the surface 0.40 → 0.17 s per event; bulk hadrons within sampling noise (a second
  CPU sampling with another iSS seed differs as much); the noise-free Cooper-Frye v2, v3 and
  π⁺ yield of the two surfaces agree to 1e-8. GB10 (CUDA): the same cell counts, the energy
  within 5e-6, the surface 0.54 → 0.24 s per event; one job 3.60 → 3.33 s per event, 4 jobs
  1,706 → 1,738 events/h (within the noise: the GPU is then 87 % busy), so it stays opt-in, as
  MUSIC's. With both changes an FNO event takes 2.3 s on the M3 Max (3.6 s before).
- **The FNO route's smooth Cooper–Frye pass on the GPU:** glacier-contrib `5228f11`
  (glacier-hic/glacier-contrib#123): `smooth.flow_vectors` (the noise-free spectra and V_n(pT) of
  the FNO hadronic validation) runs in PyTorch (float64) when CUDA is there (`backend="auto"`;
  `"numpy"` keeps the old path); the hadronize log and the `info` of `<stem>_hadrons_smoothcf.npz`
  name the backend. It was about 85 % of a hadronization. GB10, 3 MUSIC Au+Au 0–10 % events:
  13.3–14.5 s → 0.93–1.01 s per event, the flow vectors within 8e-15 of NumPy's, the integrated
  v2, v3, v4 the same to six digits.
- **MUSIC's freeze-out surface on the GPU, opt-in (`--surface-gpu`):** MUSIC4GPU `69615b6`
  (glacier-hic/MUSIC4GPU#29, #30; FreezeoutGPU, Metal and CUDA;
  [docs/FreezeoutGPU.md](https://github.com/glacier-hic/MUSIC4GPU/blob/69615b60246ca41dbe520ea3555f662468eabeee/docs/FreezeoutGPU.md)),
  X-SCAPE `7c91d9a` (glacier-hic/X-SCAPE#9, #10; `<Hydro><MUSIC><freeze_out_surface_gpu>`, 0 in
  `jetscape_main.xml`). With **`--surface-gpu`** (all four MUSIC drivers, like `--string-gpu`)
  or `freeze_out_surface_gpu 1`, the CPU's search between two checked steps runs on the GPU:
  the same cubes (the crossing test exact), Cornelius in float (`gpu/cornelius_flat.h`, in
  double bit for bit cornelius.cpp), the same interpolation. Where the run allows it: one
  e_fo, no charges, no vorticity output, surface in memory, 3+1D; otherwise MUSIC says why and
  uses the CPU. The default stays the CPU search, bit for bit as before; the job's `.json`
  records the setting (`freeze_out_surface_gpu`, in `"hydro"` for the drivers that have it).
  Au+Au 0-10 % on the M3 Max: the surface 0.24 s per event instead of 3.1 s (1 thread) /
  1.05 s (5 threads), the event 8.8 → 5.2 s / 4.5 → 3.4 s. 100 events, GPU against CPU: the
  same cell count in all 10,150 checks, the energy through the surface within 2.3e-7, bulk
  hadron dN/dy, ⟨pT⟩, spectra, v2{2} and v3{2} within 1σ. GB10 (CUDA): the surface 0.20 s per
  event instead of 1.06–1.16 s (5 threads), the same cell counts in every check, the GPU's
  output the same at 1 and 5 threads. Why opt-in: on the GB10 one job alone takes 4.00 s per
  jet event instead of 4.88 s, but 4 jobs sharing the GPU made the same events per hour with
  either (CPU 1,323 / 1,290, GPU 1,206 / 1,337; the GPU 84–92 % busy). Turn it on for one job
  per GPU, few CPU cores, or the Mac; the GPU surface is not bit-identical with CPU-surface
  files, so use one setting for all jobs of a campaign. The CPU search's interpolation is
  rewritten field by field (bit-identical, 2–12 % faster).

### The Mac wheel build

- **Version 1.4.0** in `packaging/macos/versions.env` (glacier-macos and pyglacier, a full
  release: compiled code changed; glacier-contrib 1.4.0); the Mac release notes
  `packaging/macos/release_notes/1.4.0.md`.
- **glacierfno 0.6.0** (glacier-ml-fno `glacier-v0.6.0`) in the Mac wheel's lock
  (`GLACIERFNO_VERSION`) and in the `js_fno` install scripts (`GLACIER_ML_FNO_REF`): U800_s2 as
  the default run with U400_s2 and MX400_s1 offered, the per-event energy scale for several
  centralities, `FnoPredictor(refine=)`, and the self-test fixes. On an M3 Max U800_s2 on MLX
  is identical to 0.5.0's prediction, and a live FNO job gives the same hadron file.
- **`BUILD_INFO.txt` names the glacier-contrib commit of the tree that is built**
  (`packaging/macos/build_wheel.sh`): `release.sh` builds from a fresh clone, but the line
  came from the checkout the script runs from, so that checkout had to be kept at its pin
  (as for 1.3.0). It now reads `external/glacier-contrib` beside the X-SCAPE tree it builds,
  and falls back to the checkout's as before.

### Build presets

- **X-SCAPE's own HepMC writers are no longer built** by the `cuda`, `metal` and `cpu` presets
  (`-DCMAKE_DISABLE_FIND_PACKAGE_HEPMC=ON`), as in the production image; no production config
  uses them, and HepMC3 files come from `glacier-to-hepmc3` (`*.hepmc.gz`). X-SCAPE's lookup
  took a HepMC from `/usr/local` built against another ROOT, which made the compiled core
  unloadable.

### Fixed

- **A false "kernel launch failed: out of memory" after a GPU allocation failure**
  (glacier-hic/MUSIC4GPU#38). When the GPU is full for a moment (another process), MUSIC's
  grid allocation fails and that leg runs on the CPU, as designed. The CUDA runtime's last
  error was not cleared, so the next leg on the GPU reported it as a failed launch of its
  first kernel, although the launch had succeeded. Results were not affected (two jobs with
  and without the fix give identical files); the message is gone.
- **The Milne velocity interpolation was on or off by chance in a MUSIC job** (X-SCAPE
  `EvolutionHistory::tau_eta_is_tz`, glacier-hic/X-SCAPE#16). The flag had no initializer and
  `MpiMusic` never sets it, so it held whatever the heap did when the hydro module was
  created; a non-zero byte reads as true, and `EvolutionHistory::get()` then skipped the
  interpolation of the entry below for the whole job, without a message. Found on the GB10 on
  2026-12-22: two jobs with the same seed, one with two more tags in its XML, read 0 and 69;
  their backgrounds were bitwise identical, the flow velocity at a droplet differed by
  0.4–0.9 %, and the showers of all 10 events differed (59.2 against 60.9 GeV deposited in
  the first). Repeated runs of one command gave the same value, but the value follows
  incidental details of the invocation, not the physics setting. **In the regression gate's
  two-stage cases on the GB10, two of four jobs ran without the interpolation on 2026-12-20,
  and none of twelve when the same commands were rerun with the same binaries on 12-22** into
  another output folder. A build with the flag forced on reproduces those two jobs of 12-20
  bit for bit, the fixed build all the others. So a campaign made with such a build can be a
  mix, job by job; which a job had cannot be read from its files (a rerun of that job with
  the fix tells: the same showers mean it read 0).
  Now the history's flags and grid values are initialized (false, 0). Jobs in which the flag
  read 0 are unchanged, bit for bit. Affected: productions with X-SCAPE `4656992` or later
  (2026-12-20) up to this fix; before that the MUSIC route did not read the flag. On the
  RTX 3090 box the standard two-stage job read non-zero (with the fix 270 instead of 252
  droplets in 10 events); on an M3 Max four job shapes read 0.
- **The flow velocity between the grid points of a stored history** (X-SCAPE
  `EvolutionHistory`, `milne_velocity`, on by default): the lab vz ≈ tanh η_s was interpolated
  linearly between η_s grid points, which undershoots the curve and pulled the longitudinal
  flow toward mid-rapidity by about Δη_s² tanh(η_s)/4 in rapidity (0.024 on the FNO grid's
  Δη_s = 0.3125, ~0.01 on MUSIC's 0.2). Now u^μ is interpolated in Milne components. It
  changes every read of a (τ, x, y, η_s) history: surfaces found in it (the FNO route, a
  history's surface) and the medium Matter and LBT read in every route. On the grid check
  (100 events) the history's hadrons had dN/dη falling with |η| (0.95 of MUSIC's at η = 4)
  and v₂, v₃ 3–5 % low; with the fix dN/dη is within 1.3 % up to |η| = 3 and v₂, v₃ within
  1 %. `get()` and `GetInterpolated()` still agree bit for bit; `set_milne_velocity(False)`
  restores the old interpolation (X-SCAPE `4656992`, glacier-hic/X-SCAPE#15).
- **Reading decayed hadrons: a Σ⁰ whose rounded mass is below Λγ** (`pyglacier.decays`). A
  hadron keeps its own mass √(E² − p²) when it is within 10 % of the PDG mass; with
  `--keep-bits-p` rounding, very forward Σ⁰ (|y| ≈ 4) came out at 1.102–1.114 GeV, within
  10 % of 1.1926 but below the Λγ threshold (1.1157), and `Hadrons.from_h5` of a base-level
  file stopped with "Pythia failed to decay a 3212" (found on the GB10 on 2026-12-19, 140 of
  22,591 Σ⁰ in one file). Now a mass at or below the species' lightest decay threshold (the
  least sum of the products' masses over its open multi-body channels:
  `HadronDecayer.m_threshold`, the same in the pythia8 backend) also gets the PDG mass, counted
  in `n_mass_reset`. Only hadrons that could not decay are affected; everything else decays
  as before. `tests/pyglacier/test_decays.py`.

## 1.3.0 (2026-12-18), tag `v1.3.0`

### New

- **Python-only updates in an existing image (`glacier-overlay`).** A patch release's tree, or a
  checkout of one's own, of the image's X.Y runs in the image already pulled, so a Python fix
  needs no new image (an Apptainer `.sif` is several GB):
  `glacier-overlay [--contrib DIR] [--fno DIR] TREE CMD...` puts the tree's `python/` (and
  newer glacier-contrib or glacier-ml-fno checkouts) first on `PYTHONPATH`.
  - pyglacier takes the image's compiled core (`GLACIER_CORE_DIR`, set in the image) when its
    own tree has none, only for the image's own X.Y (`pyglacier.paths.image_core`; another X.Y:
    no core, with a warning, and the helper stops). A tree without git reports its
    `versions.env` version (`1.3.1 (tree)`).
  - `campaign.env` records it: `IMAGE_BUILD` gets `+ overlay <versions>` (compared: a campaign
    stops when its overlay changes), `INFO_OVERLAY` the paths.
  - `packaging/macos/check_python_only.sh --image` also checks the image's own files
    (`Dockerfile.prod`, `python/pyproject.toml`, `packaging/container/`): whether an overlay is
    enough for a patch.
  - Not yet: `tools/slurm_prod_array.sh` does not wrap its jobs in an overlay.

- **The FNO in the Mac wheel's lock, by default** (decided 2026-12-18: MLX and the FNO
  install with every Mac wheel, PyTorch stays an optional extra outside the lock).
  `packaging/macos/fno_requirements.sh` adds glacierfno (glacier-ml-fno's release wheel, with
  neuralop_mlx), glacier-contrib (its release wheel: pyfnohydro3d) and `mlx` pinned exactly to
  every lock: `build_wheel.sh`, `build_pyglacier.sh --lock` and both modes of `release.sh`. The
  versions are in `versions.env` (`GLACIERFNO_VERSION`, `GLACIER_CONTRIB_VERSION`,
  `MLX_VERSION`); a Python-only release may move them. `FNO_WHEELS=<dir>` takes the two wheels
  from a directory (a test build before their releases), `FNO=0` leaves the FNO out. The FNO
  adds 83 MB to the download (mlx-metal), no PyTorch. The model weights stay on demand
  (`glacier-fetch-data fno RUN`, 1.2 GB a run).

- **The Mac wheel's FNO hooks** (`packaging/macos/src/xscape/cli.py`, in the compiled wheel
  from 1.3.0, so that the FNO itself can follow in Python-only releases):
  - `glacier-fetch-data fno [RUN]`: a trained FNO run for the live FNO hydro (MV_s2, U_s2;
    1.2 GB) into `~/Library/Caches/xscape/fno`, through glacierfno's `models.fetch` (config,
    normalizer, MLX weights checked against their export record); no RUN lists the offered runs.
  - `glacier-selftest` runs glacierfno's FNO check when glacierfno is installed: a tiny run on
    MLX (Metal and CPU), the backend choice, PyTorch not needed, PyFnoHydro3d, the cached runs.
  Without glacierfno both say so and go on. Checked in a 1.2.0 environment with glacierfno and
  glacier-contrib added and PyTorch removed.

- **A Contribs section on the site** (`contribs/`) for glacier-contrib's modules:
  - an overview, with where the models come from and how to install glacier-contrib;
  - a new page, *3+1D FNO hydro* (PyFnoHydro3d: the FNO as the hydro of a job, MATTER + LBT in
    its medium, the file and live routes, log, time and GPU memory, limits);
  - *2+1D FNO hydro* (renamed from "Live PyTorch FNO hydro", with the publication), *FastHydro*
    and *3D visualization*, moved from Python.

  The old `python/...` addresses redirect (`mkdocs-redirects`, added to
  `docs/site/requirements.txt`). Reference › glacier-contrib is now *Repositories and versions*,
  with glacier-ml-fno. The pages link to glacier-ml-fno's site where it covers the models.
- **`pyglacier.evolution_layout`: the layout of the hydro-evolution files, for readers.** Which
  dataset holds which evolution (`arr`, `arr_bg`, `both`), their freeze-out vectors and the
  file's freeze-out convention (`live_frames`), the grid attributes, the shared-background row
  views and the events that own each background, in one module of pure h5py. `PairFile` reads
  through it; so does glacier-ml-fno's lazy training reader. A new test writes a small file with
  each writer (`FnoH5Writer` as `H5BulkWriter` uses it, a pair, `PairH5Writer` with full and
  shared backgrounds) and reads it back through the module.
- **`python -m pyglacier.rechunk_h5`** rewrites files that store a whole event per chunk (the
  FNO4d data files, fast_data and FastHydro output) with one τ frame per chunk, as the writers do,
  rebuilding row views; everything else is copied unchanged. On a 25-event FNO4d file:
  939 → 658 MiB, a 5-frame window read 5× faster.

### Fixed

- **`js_osdf.py` (`glacier-osdf`) after the issuer forgets its client.** The browser login
  kept the OAuth client it registered at the namespace's issuer; once the issuer no longer knew
  it (seen 2026-12-18: HTTP 401 `invalid_client`, "Unknown client"), every renewal and every new
  login reused the dead client and failed, and only deleting the login file helped. Now a
  renewal that gets `invalid_client` drops the client and says to log in again (its refresh
  token belongs to that client), and a login registers a new client and goes on.
  `tests/pyglacier/test_js_osdf_client.py` (a fake issuer).

### Changed

- **X-SCAPE pinned at `ede5356`** ([glacier-hic/X-SCAPE#7](https://github.com/glacier-hic/X-SCAPE/pull/7)):
  the start-up banner says GLACIER 1.3.0.

- **Version 1.3.0** in `packaging/macos/versions.env` (glacier-macos and pyglacier); the Mac
  release notes `packaging/macos/release_notes/1.3.0.md`; the Mac README and site: the 3+1D FNO
  hydro runs with the wheel (`glacier-fetch-data fno`, glacier-contrib's `run_fno_live.py`).

- **glacier-contrib pinned at its release 1.3.0** (`glacier-v1.3.0`, `fb089ae`): PyFnoHydro3d
  without PyTorch on the Mac (#118); the wheel on that release is the one the Mac lock names.

- **glacier-contrib out of X-SCAPE's tree.** The component `js-contrib` is now
  `glacier-contrib`, in `external/glacier-contrib` instead of X-SCAPE's
  `external_packages/js-contrib`, where it sat for X-SCAPE's in-tree build
  (`USE_JS_CONTRIB=ON`), which no preset uses any more. It is pure Python and pip-installed:
  - `tools/glacier fetch` moves an existing checkout to the new path; the old name works until
    2.0 (`tools/glacier pin js-contrib`, `--only js-contrib`, the gate's stored results).
  - The production image installs it (`pip install --no-deps -e /opt/glacier/external/glacier-contrib`:
    FastHydro, PyFNOHydro, PyFnoHydro3d) instead of putting FastHydro and PyFNOHydro on
    `PYTHONPATH`, records its commit in `BUILD_INFO.txt`, and keeps the old path
    (`/opt/X-SCAPE/external_packages/js-contrib`) as a link until 2.0. The `js_fno` install
    scripts take the new path (the old one for an older checkout); the Mac wheel's
    `BUILD_INFO.txt` and `release.sh` record its pin from there.
  - The preset `cuda-fno` (the C++ 2+1D FnoHydro with LibTorch, the last in-tree build) is
    dropped: PyFNOHydro and PyFnoHydro3d replace it.
  - `packaging/macos/check_python_only.sh` compares `glacier.lock.toml` component by component:
    a change of glacier-contrib's or glacier-analysis's pin alone (not in the wheel) no longer
    asks for a new glacier-macos wheel.
  - glacier-analysis's `env/setup_analysis_env.sh` reads the component under either name
    (glacier-analysis's main, needed for the analysis venv on 1.3).

- **`run_prod_jet_single.py`: all bulk samples in one iSS pass.**
  - With jets and `--bulk-oversample B`, the job's iSS task now draws reuse × B samples per
    hydro event in one pass. Jet event i takes samples b · reuse + i mod reuse, the same
    assignment as before, so readers, embedding and mixing are unchanged. Each sample is still
    an independent event of the same surface.
  - Before, samples 1 … B − 1 came from B − 1 further iSS passes over the same cells, about 0.85 s
    each on a 3D Au+Au event (GB10, 5 threads). At B = 10 that was about 7 of the 12.5 s of a jet
    event (profiled 2026-12-17); one pass costs about as much as one sample.
  - Only sample 0 changes: before, it was bit for bit the B = 1 sample of the same seed (iSS
    draws all samples of a species from one stream). `--bulk-sample0-compat` keeps that layout,
    for regressions and comparisons with older files.
  - The bulk file records `bulk_sampling_mode` (`one_pass` | `sample0_compat`), and the job's
    JSON summary does too.
  - B = 1 and `--bulk-only` are unchanged, so the regression cases are too.

- **glacier-contrib pinned at `7e920d7`** ([glacier-hic/glacier-contrib#115](https://github.com/glacier-hic/glacier-contrib/pull/115),
  [#116](https://github.com/glacier-hic/glacier-contrib/pull/116),
  [#117](https://github.com/glacier-hic/glacier-contrib/pull/117)): PyFnoHydro3d, the 3+1D FNO of
  glacier-ml-fno as a hydro module (`<Hydro><CustomModuleFnoHydro3d>`).
  - Per event, its own MUSIC deposits the 3D MC-Glauber strings to τ = 0.5 fm/c, and the FNO
    predicts the evolution.
  - SurfaceFinder, iSS, and MATTER + LBT run on that medium, without a liquefier.
  - The same freeze-out runs on MUSIC and FNO evolution files, for the hadronic validation.
  - The examples are `run_fno_live.py` (also for jets, with `config/AuAu_0_10_fno_live_jet.xml`),
    `hadronize_evolution.py` and `live_fno_hadrons.py`.
  - The surface cells are isothermal (#117): e, P and T are set to the switching isotherm, as
    MUSIC writes them, instead of the values interpolated from the grid. iSS gets about 4× faster
    (1.6 → 0.4 s per event). Hadron yields change by 0.2–3 %. `isothermal_surface: 0` (or
    `--no-isothermal` in the examples) restores the interpolated values. The job reports the EoS
    load and the SurfaceFinder times separately.
  - `run_fno_live.py` names and pairs its hadron files as `run_prod_jet_single.py` does:
    `<stem>_hadrons_bulk_bg.h5` (was `<stem>_hadrons.h5`), one `source_uuid` for both files, and
    the jet file `hadrons_only` with `units/bg_unit`. `HadronFileReader` reads a live jet job as
    a `--hadrons-only` one.
  - It needs PyTorch and glacier-ml-fno's `glacierfno`; see the site's
    [3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/).
  - Nothing else in glacier-contrib changed. After `tools/glacier fetch`, reinstall it editable
    (`pip install -e external/xscape/external_packages/js-contrib`).
- **X-SCAPE pinned at `0ddf8a7`** ([glacier-hic/X-SCAPE#6](https://github.com/glacier-hic/X-SCAPE/pull/6)).
  When the SurfaceFinder's lattice is the stored grid (same steps and node count, as for the FNO
  grid at its own spacing), the node temperatures are read from the stored cells instead of
  interpolated at them: that table was 83 % of the 3+1D search (profiled), 2.2 s → 0.5 s per
  surface on the GB10. The surface is the same up to float rounding (cell count and energy per η
  window equal, flow within 1e-5 at |η| < 3; smooth Cooper–Frye spectra and v_n within 1e-8), not
  bit for bit: hadron files made before (e.g. the FNO hadronic validation's A5, with `c3d66ae`) are
  reproduced to that precision. Other lattices are unchanged bit for bit. Rebuild with
  `tools/glacier build --preset cuda`.
- **X-SCAPE pinned at `c3d66ae`** ([glacier-hic/X-SCAPE#5](https://github.com/glacier-hic/X-SCAPE/pull/5)).
  The SurfaceFinder's 3+1D search reads each cube's corners from a table computed once per
  lattice node: 30 s → 2.2 s per surface on the 64 × 64 × 32 × 112 grid (GB10), the surface the
  same up to float rounding. Its surface cells now carry net baryon, charge and strangeness
  densities of 0; they were uninitialised, and iSS read the garbage (up to 1e18) as its baryon
  density for every surface built from a stored evolution. Rebuild with
  `tools/glacier build --preset cuda` (done for the GB10's `build_gpu` on 2026-12-17: glacier's
  tests pass, the surface bit for bit as the PR's build). Both came up in the hadronic validation
  of glacier-ml-fno's 3+1D FNO (MUSIC and FNO evolutions through the same SurfaceFinder and iSS,
  glacier-contrib's PyFnoHydro3d), which zeroes the three densities itself for older builds.
  X-SCAPE's `RELEASE_NOTES.md` lists both under #5 (its commit `de3bf51`, notes only, is not
  pinned).

## 1.2.0 (2026-12-14)

New tools for campaigns and clusters, a smaller memory footprint, no physics change: the files of
the gate's twelve short productions (Au+Au two-stage, particlize-only and hadrons-only, O+O,
Pb+Pb Z+jet and its vacuum reference, the one-stage 2+1D and 3D cases, the 2+1D wake) hold the
same datasets as 1.1.0's, every one identical (CUDA on a GB10, 2026-12-14, gate `rc120a`
against 1.1.0's `rc3`). What differs is provenance: `iss_commit` (the iSS pin), the job XML
(`<slim_bulk_info>` from the XML file rather than added by the driver, the same value) and the
new `prod_bulk_info`; the one-stage 3D Au+Au case peaks at 5.0 instead of 9.1 GB (the slim copy
by default). Level 1: 1,225 tests, all as before or new and passing.

### New

- **The SLURM scripts run every production driver.** `tools/slurm_prod_array.sh` takes
  `DRIVER=jet-wake|jet|jet-wake-2d|vacuum|hydro|isr` (`run_jobs.sh --driver`; `PROD=auau|oo` keep
  working as `jet-wake` / `isr`), each with its own defaults: events per job, the LBT cache
  (also for `isr --eloss matter+lbt`), the stagger, the deposition check (`jet-wake` only), the
  campaign's name; `vacuum` runs without a GPU, one job per CPU. The setup: `XML=`, `GRID=`,
  `HADRONIZE_XML=` by name from the image's `config/`, or a file of yours given with a path
  (`./my.xml`; its folder is bound read-only; a bare name that is also a file in the current
  folder is warned about), and `XML_SET="PATH=VALUE;…"` (`--xml-set`); `PRESET=` a production of
  `tools/prod_presets.json`. The driver's options go after `--` (`sbatch slurm_prod_array.sh
  DRIVER=jet -- --reuse 10`; settings also as `NAME=VALUE` arguments); `EXTRA_ARGS` still works.
  Refused before submitting: events per job that are not a multiple of the reuse (`--reuse`, or
  pT̂ windows × `--jets-per-bin`), `--reuse` with `--pthat-bins`, `XML=` together with
  `--user-xml`; warnings where setup and driver don't fit (an A+A XML for `vacuum`, a Pb+Pb XML
  without `grid_PbPb.yaml`, …). `--check` (`DRY_RUN=2`) asks the image before submitting: the
  driver, every input file, the runner's own `--dry-run`. Images before 1.1.0 run `jet`,
  `jet-wake-2d` and `vacuum` through `PROD_SCRIPT`.
- **`campaign.env`:** the first task writes the campaign's settings (driver, events, options,
  the input files' checksums, `TAG_PREFIX`, seeds, the image build) to `WORK/CAMPAIGN/`; a
  resubmission with other settings stops and shows the difference (`MANIFEST=warn|off`), since
  finished jobs are skipped by seed and event count alone. Every task ends with
  `jobs complete: N of NJOBS`.
- **Stage 2 chained:** `HADRONIZE=1` makes the first stage-1 task submit `slurm_hadronize.sh`
  for the same array with `--dependency=aftercorr` (`HAD_SBATCH`, `HAD_ARGS`).
  `slurm_hadronize.sh` takes the driver, the input binds and the hadronization XML from
  `campaign.env`, accepts `DRIVER=`, `NAME=VALUE` arguments, `--dry-run` and `--check`
  (`run_hadronize.py --dry-run` in the image).
- **`MODULES="apptainer"`** (both scripts): every task loads the modules in its own shell,
  setting up `module` itself (Lmod or Environment Modules), for sites that start jobs with a
  clean environment; a failed load stops with the module system's message. `WORK` falling back
  to `$HOME` (no `$SCRATCH`) is warned about.
- **Apptainer on the nodes** (both scripts): each task points `APPTAINER_TMPDIR` at the node's
  own disk (`NODE_TMP`, default the job's `$SLURM_TMPDIR`/`$TMPDIR`, else `/tmp`; a login-node
  value passed on by `sbatch` is not used) and removes its folder at the end, also on `scancel`.
  Where the site's Apptainer converts the SIF into a temporary folder on every exec, the task
  unpacks it once there (`apptainer build --sandbox`) and runs every later exec from the copy:
  `UNPACK=auto` (default, detected from Apptainer's message), `1`, `0`.
- **`OMP_THREADS=N`** (`slurm_prod_array.sh`): the threads per job; without it the task's CPUs
  are shared equally between the `P` jobs as before. More than the share is allowed (with a note):
  10 jobs × 3 threads on 24 hardware threads ran best on the 3090 box.
- **`--parton-ptmin PT`: a pT cut on the hardest parton** (`run_prod_jet.py`,
  `run_prod_vacuum.py`, `run_prod_jet_single.py`, `run_prod_wake_2d.py`; X-SCAPE PythiaGun
  `<partonPtMin>`, X-SCAPE pin `80741ee` to `67fd124`, [glacier-hic/X-SCAPE#2](https://github.com/glacier-hic/X-SCAPE/pull/2)).
  PythiaGun keeps only events whose hardest handed-over parton (status 62 after ISR/MPI, or the
  final partons with FSR on; leptons do not count) has pT > PT; a rejected event is regenerated
  before any shower or hydro, as with `--parton-ymax`. The rejected events are counted with
  `--parton-ymax` and the trigger, so the per-window cross sections are Pythia's × kept/tried of
  all cuts (`pthat_bin_acceptance`, `pthat_bin_n_tried`, `pthat_bin_n_kept`,
  `pthat_bin_sigma_gen_raw`). Files record `parton_ptmin`; `parton_pt_lead` per event was
  recorded already. For a measurement with a high leading-jet threshold: the low p̂<sub>T</sub>
  windows that completeness needs run only the events an ISR kick lifts above the cut. CMS
  η-gap dijets (leading jet > 130 GeV): windows 60-105,105-125,125-150,150-600 with
  `--parton-ptmin 115` keep 98.4 % of the selected cross section with ~65k events instead of
  ~170k (glacier-analysis `analysis/dijet/README_pthat.md`). Checked in p+p (5.02 TeV, 4,000
  events): acceptance 4.24 ± 0.09 % in 60–105 GeV and 72.3 ± 0.9 % in 105–125 GeV, against
  4.15 % and 73.5 % in a standalone Pythia sample; every kept event above the cut; σ = σ_raw ×
  acceptance. Without the option nothing changes. `pyjetscape_core.PYTHIA_GUN_HAS_PARTON_PT_CUT`
  and `pythia_gun_bins()["pt_min"]` tell a build that has it.
- **`upload_follow.py --delete KINDS`: delete any kind of file once its upload is verified**
  (also `launch_2gpu.sh --delete`, `prodwizard.py --delete`). A comma list of `pair`,
  `particlize`, `surfaces`, `hadrons` (every `<stem>_hadrons_*.h5`), `primaries`, `inline`,
  `root`, `hepmc`, `other`, or `none`, `all` (= `pair,particlize`, unchanged) and `data` (every
  kind); the `.json`, `.log`, `.xml` still always stay. `--delete hadrons` lets a
  `--hadrons-only` campaign run on a disk smaller than its output (before, hadron files were
  never deleted). The uploader now takes every file of a finished job, whatever its suffix: a
  file belongs to the job with the longest stem it starts with (a job is a `<stem>.json` with
  `events_requested` or a `<stem>.xml`), files written later next to a finished job
  (`hadronize.py`, `glacier-to-root`) go up once they settle, the files of an unfinished job
  never, the files of no job in the last pass. OUTBASE may be one `run_jobs.sh` directory
  itself (a one-GPU machine; before, only its subdirectories were looked at, so nothing went
  up). The upload state records each file's kind; an older state is read by file name.
  `launch_2gpu.sh` checks `--delete` before it starts anything; the wizard's disk check knows
  which kind holds a preset's output. Tests: `tools/remote_transfer/test/test_upload_follow.py`.
- **`tools/README_SLURM.md`:** the guide to both scripts (drivers, setups, resources per GPU,
  seeds, stage 2, checks, examples per production); the two scripts and it are all a cluster
  needs. The site's [Clusters](https://glacier-hic.github.io/glacier/run/clusters/) page follows it.

- **Reading a campaign while its jobs run:** `HadronFileReader(OUTDIR, live=True)` opens the
  hadron (and particlize) files without HDF5 file locking, which does not disturb the jobs,
  and reads the events every file of a production file has committed (`nunits_written`;
  `bulk_bg` also needs the event's background). `incomplete()` lists the production files
  still being written; a new reader sees the events committed since. `pyglacier.h5_live`:
  `open_h5`, `FileLockedError`. Tests: `tests/pyglacier/test_hadron_live.py` (the writer in
  a child process, so the lock is real).
- **The start-up banner in logs that are not UTF-8** (X-SCAPE pin `67fd124` to `a59ef6c`,
  [glacier-hic/X-SCAPE#3](https://github.com/glacier-hic/X-SCAPE/pull/3)): the
  GLACIER logo is drawn with Unicode line and block characters, which show as garbage under
  `LANG=C` or a legacy character set. A job whose locale (`LC_ALL`, `LC_CTYPE`, `LANG`) is
  not UTF-8 now writes an ASCII logo; `GLACIER_BANNER=color|plain|ascii|off` chooses it
  (`off`: no logo; the version and citation lines always show). X-SCAPE unit test
  `glacier_banner`. The same X-SCAPE branch rewrites its README as GLACIER's extension of
  X-SCAPE 2.1.1 (the 3.0 release candidate's fixes and listed features; no Python or
  O+O parts), and its RELEASE_NOTES name glacier-hic/X-SCAPE#2 for
  `<partonPtMin>` instead of the branch. The README links MUSIC4GPU and its DOI.
- **The banner says GLACIER 1.2.0** (X-SCAPE pin `a59ef6c` to `2154005`,
  [glacier-hic/X-SCAPE#4](https://github.com/glacier-hic/X-SCAPE/pull/4)), and the line below it
  matches X-SCAPE's README: `based on X-SCAPE 2.1.1 with the back-ported fixes and features of
  the X-SCAPE 3.0 release candidate (includes JETSCAPE 4.0.2)` instead of `based on X-SCAPE 3.0
  RC`.

- **`campaign.env` for every campaign, not only SLURM ones.** The runner (`run_jobs.sh`,
  `glacier-run-jobs`, each GPU of `launch_2gpu.sh`, each SLURM task) writes
  `OUTDIR/campaign.env` on a campaign's first run, in the format of `slurm_prod_array.sh`'s: the
  driver by its script, events per job, the driver's arguments with the input files as resolved
  paths and their checksums, `TAG_PREFIX`, the seed mode, the image build (or a GLACIER release;
  a source checkout between releases records its git version only, `INFO_GLACIER`, so a pull
  does not stop a campaign). A re-run whose settings differ stops with the lines that differ,
  since finished jobs are skipped by seed and event count alone; `NJOBS`, `-j`, `--mps` and
  `--stagger` may change. `MANIFEST=warn` only says so, `MANIFEST=off` skips it, `--dry-run`
  reports it. The same campaign started with `glacier-run-jobs --driver jet-wake` or from
  `prod_jet/run_jobs.sh`, from any folder, reads the same. Tests in `tests/pyglacier/test_jobs.py`
  (the v1.8 parity cases run with `MANIFEST=off`). Input files are compared by checksum, not
  path, so the same files under another prefix (another machine, the container and a source
  checkout) match.
- **`run_jobs.sh --like OLD/campaign.env NJOBS [FIRST_SEED] [OUTDIR]`** (also
  `glacier-run-jobs`): another campaign's settings again, a pilot's for the main run, a test's,
  a campaign's for more statistics. The driver, events per job, its options, `TAG_PREFIX` and the
  seed mode come from the file (a SLURM campaign's too); its input files are found here (the
  same path, else the same place under this `production/`) and must have its checksums. Fixed
  seeds need `FIRST_SEED` (the same repeats it bit for bit, a new range adds statistics); drawn
  seeds give new events, with a note when the new OUTDIR has another seed registry. A run whose
  settings or image build differ from the file stops (`MANIFEST=warn` to go on); the driver's
  own options are refused with it.

### Changed

- **The slim medium copy is the default in every production driver.** The drivers whose MUSIC
  hands its evolution to the framework (the medium Matter, LBT and the liquefier read) now all
  have `--bulk-info slim|full`, `slim` by default: `run_prod_jet_single.py` (`glacier-prod jet`,
  `run_jobs.sh --driver jet`) and `run_prod_wake_2d.py` (`jet-wake-2d`) get it, as
  `run_prod_jet.py` and `run_prod_oo_isr.py` already had (`pyglacier.prod.options`:
  `add_bulk_info_arg`, `apply_bulk_info`, `check_bulk_info`). Until now the single-leg driver
  took X-SCAPE's default, the full copy: a 3D Pb+Pb 0–10 % job (`config/PbPb_0_10_jet.xml`)
  peaked at 30.5 GB, with the slim copy at 12.0–13.3 GB (184 jobs, GB10, 2026-12-10), and its
  files are bit-identical (all 26 datasets of a job, 255,816 hadrons, with the same
  `--file-uuid`). The slim copy keeps e, s, T, vx, vy, vz per cell (24 instead of 112 bytes):
  everything Matter, LBT and the liquefier read.
- The job says which copy ran (`medium   MUSIC -> framework: slim copy (e, s, T, vx, vy, vz)`)
  and records it: `bulk_info` in the job's `.json` and `prod_bulk_info` in the files'
  provenance. With a pre-equilibrium history in memory (`<Preequilibrium><evolutionInMemory>`
  1, the 2+1D TRENTo + free-streaming chains such as `config/PbPb_SIMS_2d_AA22.xml`) MUSIC keeps
  the full copy, as before; the job then says `full copy (a pre-equilibrium history in memory)`
  and records `full`. An `--xml-set Hydro/MUSIC/slim_bulk_info=…` must agree with
  `--bulk-info` (e.g. `=1` with the default, as campaigns started before this change pass it);
  a contradicting one is refused.

- **The slim copy is also the default in the XML files.** `<slim_bulk_info>1` in the first
  `<Hydro><MUSIC>` block of `AuAu_JS_tune_AA22_3d.xml`, `AuAu_MCGlauber_MUSIC_0_10_jet.xml`,
  `NeNe_5360_jet.xml`, `OO_5360_jet.xml`, `PbPb_0_10_jet.xml` and `PbPb_0_30_ZJet.xml`, as the
  three ISR files already had: a run without a production driver (`runJetscape`,
  `glacier-run -u`, a main of your own) gets the 24-byte-per-cell copy too, instead of
  X-SCAPE's full copy (a 3D Pb+Pb 0–10 % job ~13 instead of ~30 GB, the same output). The
  drivers set it from `--bulk-info` as before, so productions do not change. Not set: the
  2+1D `*_SIMS_2d_AA22*.xml` (the free-streaming history in memory keeps the full copy, and
  MUSIC would warn), `AuAu_MCGlauber_MUSIC_0_10_fast.xml` (`dump_hydro_only` 1: no framework
  copy) and `bulk_info_test.xml`.

- **glacier-analysis is a test fixture of the manifest, named glacier-analysis.** The component
  `js-analysis` of `glacier.lock.toml` is now `glacier-analysis`, in `external/glacier-analysis`,
  marked `test_fixture`: the glacier-analysis commit a release was tested with (`tools/gate.py
  --analysis`, `packaging/macos/smoke_wheel.sh`), not part of GLACIER. `tools/glacier fetch`
  skips it unless `--with-test-fixtures` or `--only glacier-analysis` asks for it, and
  `tools/glacier status` reports it as "not fetched (test fixture)". The container fetches an
  explicit list and the Mac wheel never used it: neither changes. The old name works until 2.0
  (`tools/glacier pin js-analysis`, `--only`, `--override`, `gate.py compare --expect-change`,
  with a notice); `fetch` moves an old `external/js-analysis` checkout to the new path, and
  `gate.py compare` reads results stored under the old name. `smoke_wheel.sh` takes
  `GLACIER_ANALYSIS=DIR` (the old `JS_ANALYSIS` still works). glacier-analysis has versions of
  its own (`main`, publication tags; its README's "Versions"). Tests:
  `tests/pyglacier/test_glacier_tool_fixture.py`. Docs: the source build's section 7, the
  living links to the old `jhputschke/js-analysis` address, and the Mac guide's tarball folder
  (`glacier-analysis-main`).

### Fixed

- **Uploads left hadron files out.** `upload_follow.py` uploaded only `bulk_jet`, `bulk_bg`,
  `jet_frag` and their primaries, not `<stem>_hadrons_extra_frag.h5` (`--extra-hard`),
  `<stem>_inline_*.h5`, `<stem>_surfaces.h5` or `hadronize.py`'s and `glacier-to-root`'s output;
  `js_osdf.py` / `js_gcs.py --what h5` missed `extra_frag`, the primaries, `jet_neg`, the inline
  and surface files. Both now take every `<stem>_hadrons_*.h5` (see `--delete KINDS` above).
- **A hadron file locked by a running job no longer reads as missing.** `HadronFileReader`
  stopped with "no particlize file (or --hadrons-only jet file)": the lock made the
  hadrons-only check fail quietly. It now raises `FileLockedError`, which names
  `live=True` and `HDF5_USE_FILE_LOCKING=FALSE`. `HadronFile` reads only the committed units
  of a file whose offsets run past `nunits_written` (a job that died mid-commit).
- **The pyglacier wheel was built from a stale copy.** A setuptools `python/build/` (60 files,
  older than 1.1.0's sources) was committed with the 1.1.0 changelog, and `build_pyglacier.sh`
  copies every tracked file of `python/`: setuptools then packed that old copy, so a wheel built
  from `v1.1.0` on lacked e.g. `pyglacier.paths.package_tree` and found no production drivers.
  The released 1.1.0 wheel was built before and is fine; the images are not affected (they use
  `python/` directly). `python/build/` is untracked and ignored, and `build_pyglacier.sh` removes
  a `build/` from its copy. Found by the Mac wheel trial on GitHub's runner.
- **The Mac wheel with a newer Pythia:** `build_wheel.sh` also copies Pythia's `tunes/` (Pythia
  8.318 reads `tunes/Monash2013-ee.cmnd` next to `xmldoc/`).
- **freestream-milne configures with CMake 4** (pin `2e56ac0` to `4fd81cd`): its
  `cmake_minimum_required` was 2.6, which CMake 4 refuses ("Compatibility with CMake < 3.5 has
  been removed"), so X-SCAPE did not configure with Homebrew's current CMake (4.5.1, also on
  GitHub's macos-26 runner). Now 3.5, as X-SCAPE's own. Compile flags unchanged.
- **iSS: SMASH-list decays no longer kill a job** (iSS pin `fdf50d3` to `986900d`,
  [glacier-hic/iSS#1](https://github.com/glacier-hic/iSS/pull/1)). A hadron keeps its mass as a
  float (`iSS_Hadron::mass`); with `<decay_smash_list> 1` (EOS 91) the Breit-Wigner masses of
  daughters in channels closed at the pole masses were accepted when their sum in double was
  below the mother's mass, but stored as floats they could reach it, and
  `perform_two_body_decay` called `exit(1)` ("can not found decays!", e.g. f2(1270) at 1.276
  GeV to ρρ). About 1 in 10⁹ decays, so rare per event, but it lost the whole job: a two-leg
  `run_prod_jet.py` job with 50 iSS samples per leg died in its first central Au+Au event. The
  same rounding gave a float sum exactly equal to the mother's mass NaN momenta (about 6
  daughters in 10⁹ decays) and left a daughter rounded onto its lowest mass undecayed (the
  "mothers left undecayed" warnings).
- Now the daughters' masses must fit as floats (a draw that fits only in double is drawn
  again), a channel without room is re-drawn among the other open channels (the mother is kept
  if none is left), and the two- and three-body decays no longer exit: a shortfall by rounding
  decays at rest. One summary line at the end counts these cases and ends with
  `mothers kept: N`. The output is bit-identical unless the fix triggers: identical hadron
  files for `run_prod_jet.py` with the same `--file-uuid` (rhicML), identical decays in every
  test seed where it did not trigger, and no crash, NaN or undecayed mother in 10¹⁰ test decays
  (before: 11 crashes, 18 undecayed). The GB10 job that died reproduces the crash with its
  `--file-uuid` on the old pin. Only `decay_smash_list 1` runs (the SMASH hadron list decayed by
  iSS) were affected; finished files of such runs may hold a few NaN-momentum or undecayed
  hadrons per 10⁹ decays.

### Notes

- **GLACIER gets a DOI per release** (Zenodo): `CITATION.cff` (GitHub's "Cite this repository")
  and `.zenodo.json` (what Zenodo reads: the creators, GPL-3.0-or-later, the JETSCAPE framework
  paper arXiv:1903.07706 as a reference, MUSIC4GPU's DOI 10.5281/zenodo.25202789 as required
  software, X-SCAPE as what GLACIER derives from). The repository's Zenodo webhook is on; the
  GitHub Release of v1.2.0 makes the first record. `version` and `date-released` in
  `CITATION.cff` follow each release.
- **MUSIC4GPU has a DOI** (pin `a4fd188` to `bee75ea`, its release
  [v1.4.1gpu](https://github.com/glacier-hic/MUSIC4GPU/releases/tag/v1.4.1gpu)): the release adds
  `CITATION.cff` (the MUSIC authors and papers, Cornelius, GPL-2.0-or-later) and nothing else, so
  the source is the 1.1.0 pin's. Zenodo archives it as
  [10.5281/zenodo.25202790](https://doi.org/10.5281/zenodo.25202790); the DOI of all its versions
  is [10.5281/zenodo.25202789](https://doi.org/10.5281/zenodo.25202789).
- **iSS, bulk and particlize files are complete with the slim copy.** MUSIC finds its
  freeze-out surface on its own full fields during the evolution and hands those cells over
  (π^μν, Π and the μ's included): the bulk hadrons (`--bulk-hadrons`) and the particlize files
  (`run_prod_jet.py --write-particlize`) do not depend on `--bulk-info`. Only a surface the
  framework builds from the copy (`FindSurfaceFromEvolution`) needs the full copy, and it is
  refused on a slim one.
- Unchanged: X-SCAPE's `jetscape_main.xml` keeps `<slim_bulk_info> 0`, the safe default for
  modules that read P, π^μν, Π or the μ's from the framework's medium, or build a surface from
  it; `--bulk-info full` gives them the full copy. `prod_hydro/run_prod.py` has no option: it
  writes from MUSIC's own store (`dump_hydro_only`), no framework copy. `run_prod_vacuum.py`
  has no medium.

## 1.1.0 (2026-12-10)

Layout and names, no physics change: the files of the gate's eleven short productions (Au+Au
two-stage, particlize-only and hadrons-only, O+O, Pb+Pb Z+jet and its vacuum reference, the
one-stage 2+1D and 3D cases) are identical to v1.9's reference, as 1.0.0's were, apart from one
provenance attribute (`prod`, below); the two HepMC files the converter writes differ from v1.9's
as they did for 1.0.0 (CUDA on a GB10, 2026-12-10, X-SCAPE `80741eeb` with GLACIER's banner). The old paths
keep working until 2.0: the folders' and scripts' old names are links, the converters' old
scripts forward to the new commands.

### Where things went

| GLACIER 1.0.0 | GLACIER 1.1.0 |
|---|---|
| `production/prod_AuAu_0_10_jet` | `production/prod_jet` (every system; the old name is a link until 2.0) |
| `production/prod_AuAu_0_10` | `production/prod_hydro` (link until 2.0) |
| `production/prod_OO_isr` | `production/prod_isr` (O+O and p+p ISR setups; link until 2.0) |
| `prod_AuAu_0_10/run_jobs.sh` (the runner the others wrapped) | `production/common/run_jobs.sh`; every folder's `run_jobs.sh` runs it |
| `prod_AuAu_0_10_jet/hadronize.py`, `run_hadronize.py`, `add_initiators.py` | `production/common/` (links in `prod_jet` until 2.0) |
| `prod_OO_isr/rehadronize_colorless.py`, `rehadronize_icolored.py`, `rehadronize_jets.py`, `negative_hadrons.py` | `pyglacier.rehadronize` (`colorless`, `icolored`, `replay`, `negative`), the command `glacier-rehadronize`, the scripts in `production/common/` (links in `prod_isr` until 2.0) |
| `prod_AuAu_0_10_jet/run_h5toROOT.py` | the command `glacier-to-root` (`pyglacier.h5_to_root`); the script forwards until 2.0 |
| `prod_AuAu_0_10_jet/hadrons_to_hepmc3.py` | the command `glacier-to-hepmc3` (`pyglacier.hepmc3_out`); the script forwards until 2.0 |
| `prod_AuAu_0_10_jet/root_export/hadrons_to_root.py` | `python -m pyglacier.root_out`; the script forwards until 2.0 |
| `prod_AuAu_0_10_jet/root_export/` (checks, benchmark, README) | `tools/root_export/` |
| `prod_AuAu_0_10_jet/jet_wake.ipynb`, `prod_OO_isr/oo_isr_overview.ipynb`, `prod_AuAu_0_10/check_output.ipynb`, `wake_2d_smooth.py` | `examples/analysis/` (the hydro check as `hydro_check_output.ipynb`) |
| `music_cpu_gpu_hydro.py`, `music_cpu_gpu_hadrons.py`, `paired_noise.py`, `wake_grid_compare.py`, `prod_OO_isr/hadro_compare/`, `hard_sub_compare/` | `examples/validation/` |
| glacier-analysis's venv `~/.venvs/js_analysis` (conda env, kernel `js_analysis`) | `~/.venvs/glacier_analysis`, `glacier_analysis`; an existing `js_analysis` venv is updated in place |

### New

- `glacier-prod NAME [options]`: one production job from any folder, its output on the
  terminal: `glacier-prod jet --events 1 --seed 1 ...` runs `run_prod_jet_single.py` (names:
  `hydro`, `jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `isr`, as `--driver`; `--list`). Inside a
  production tree it runs that tree's driver, elsewhere pyglacier's; `--outdir` defaults to
  `./out`. Your first event uses it, so the commands are the same in the container, on a Mac
  and in a source build, with no `glacier-examples` copy first. `glacier-run-jobs --driver` now
  also prefers the current folder's production tree.
- `run_jobs.sh --driver NAME` (and `glacier-run-jobs --driver`): any production driver from a
  production folder's runner, e.g. `prod_jet/run_jobs.sh --driver jet|jet-wake-2d|vacuum`
  (`run_prod_jet_single.py`, `run_prod_wake_2d.py`, `run_prod_vacuum.py`; `jet-wake` is
  `run_prod_jet.py`, `hydro` `run_prod.py`), instead of `PROD_SCRIPT=… ../prod_hydro/run_jobs.sh`; their files are named `single_jet_…` (or
  `<system>_single_jet_…`), `pp_vacuum_…` and `wake_2d_…` without `TAG_PREFIX` (before:
  `AuAu_0_10_…` for every one of them). `glacier-run-jobs --driver D` takes any `./run_jobs.sh` example's
  arguments from any folder: OUTDIR defaults to `./out` there (no longer the driver's folder,
  inside the package when installed), and a relative `../config/X.xml` that does not exist from
  there is the driver's. The website's `run_jobs.sh` examples show the command next to them.
- `pyglacier.pair_file`: `PairFile` and `PairFileReader` read the hydro pair files (grid,
  frames of either leg, the difference, the live frames in either freeze-out convention,
  droplets, diag, showers, e → T with the file's EoS); `HadronFileReader.event_info(g).pair()`
  leads from a hadron-level event to its pair file. The website's Hydro and hadrons page uses
  them.
- `glacier-rehadronize replay` replays a file Colorless made (no `hadronization_input/`) from its
  `partons/` with the job's settings and seeds (`colorless --job`), `--check` included;
  `negative` refuses such files (Colorless already writes the holes' hadrons).
- `rehadronize icolored` takes iColored's settings from the file's `jet_hadronization_xml`, else
  from the O+O user XML, or `--hadronization-xml` (it had a copy of an O+O job's block).
- `glacier-hadronize`: stage 2 as a command, from any directory (`pyglacier.run_hadronize`, the
  code of `run_hadronize.py`, which stays with its options and its own `hadronize.py`). It runs
  `python -m pyglacier.hadronize` per file; the hadrons are the same, dataset for dataset (checked
  on the gate's Au+Au two-stage files).
- The production image has pyglacier's commands (`glacier-hadronize`, `glacier-to-root`,
  `glacier-to-hepmc3`, `glacier-rehadronize`, `glacier-run-jobs`): pyglacier is on `PYTHONPATH` there, not
  pip-installed, so `packaging/container/make_commands.py` writes them as pip would; the build
  checks that they run.
- Website: Run → Hadronization, every way to make the hadrons (bulk and jets, in the job or
  afterwards), what each production stores for it, where the scripts are, and the checks.
- Mac: Python-only patch releases. The pyglacier wheel carries the production drivers, examples
  and tools (`pyglacier/_tree`; `packaging/stage_pyglacier_tree.py`), which until 1.0.0 were in
  the glacier-macos wheel; glacier-macos X.Y requires `pyglacier>=X.Y.Z,<X.(Y+1)` instead of one
  version. A 1.1.Z that changes no compiled code is a new pyglacier wheel and lock only
  (`packaging/macos/build_pyglacier.sh`, `release.sh --pyglacier-only`, on any OS), and an
  installed 1.1 environment updates with `uv pip sync`. `check_python_only.sh` decides: it
  stops such a release when the manifest, `data/`, the bindings (`python/src/`) or the wheel's
  own build changed since `v$XSCAPE_VERSION`. `pyglacier.paths` looks in the checkout, then the
  wheel's `_tree`, then a 1.0 wheel's tree; `glacier-selftest` names the pyglacier version.

### Changes

- The start-up banner is GLACIER's (X-SCAPE `glacier`
  [#1](https://github.com/glacier-hic/X-SCAPE/pull/1)): the GLACIER logo (colored on a terminal),
  `GLACIER version = X.Y.Z`, and `based on X-SCAPE 3.0 RC (includes JETSCAPE 4.0.2)` with the
  JETSCAPE citation. Output files are unchanged.
- File names follow the system of the `--user-xml` (`PbPb_0_30_jet_…`, `NeNe_0_10_jet_…`,
  `pp_isr_…`); the default XMLs give 1.0.0's names. `TAG_PREFIX` and `--out` still choose; an
  OUTDIR keeps the prefix it holds, so a campaign begun with 1.0.0 resumes under its names.
- `glacier-examples` keeps links in a copy and makes the old folder names there (a wheel cannot
  hold links); the launchers and SLURM scripts also run 1.0.0's images.
- `production/config/*.xml` and `*.yaml` are unchanged, comments and `<outputFilename>`
  included: every output stores their text.
- `glacier-rehadronize` on a jet file `hadronize.py` made (its partons are in the particlize
  file) points at `hadronize.py --tags jet_frag` / `--check` instead of asking for
  `--store-partons`; `icolored` warns about partons without colour tags (LBT in the in-medium
  jet drivers), from which it makes no hadrons.
- `.gitignore` (here and in glacier-analysis) leaves out editors' and IDEs' own files: VS Code
  (`.vscode/`), JetBrains (`.idea/`), Visual Studio, Zed, Fleet, Eclipse, Sublime, Spyder,
  Vim/Emacs backups, `.claude/settings.local.json`, `.DS_Store`.
- `test_h5_tooling_imports_without_the_compiled_extension` passes with an editable install of
  pyglacier (`pip install -e python/`), whose finder had loaded the checkout's compiled core
  into the test's copy without it.
- `glacier-examples` and `glacier-utils` copy everything from an installed package that sits in a
  venv inside some other git repository (a project's `.venv`): they asked git for the tracked
  files, git listed none, and the copy came out empty without an error (also in 1.0.0; found by
  the 1.1.0 Mac wheel test). They now copy the packaged tree whole and use git only where it
  tracks the files.

### Output

- `prod`, which said `PyJetscape/example/prod_AuAu_0_10_jet`, names the driver
  (`production/prod_jet/run_prod_jet.py`, ...); the ROOT files' provenance names
  `glacier-to-root`. The gate treats `prod` as provenance, like `producer`.

## 1.0.0 (2026-12-09)

The first GLACIER release: js-contrib v1.9's stack under one name, one manifest and one Python
API. GLACIER starts its own numbering here; js-contrib's releases up to v1.9 (never published)
are its history. **No physics change:** every production file of v1.9 is reproduced byte for byte (CUDA on a
GB10, Metal on an M3 Max), the analyses give identical results, the Mac wheel and the image the
same files as v1.9's.

### Where things went

| up to js-contrib v1.9 | GLACIER 1.0.0 |
|---|---|
| X-SCAPE `contrib` with `get_js_contrib.sh` | glacier's manifest `glacier.lock.toml`; `tools/glacier fetch`, `tools/glacier build --preset cuda\|metal\|cpu` |
| `contribs/PyJetscape/python/jetscape` (`import jetscape`) | `python/pyglacier` (`import pyglacier`; `import jetscape` is the same package, with a DeprecationWarning; it goes in 2.0) |
| `contribs/PyJetscape/example/prod_*`, `example/config` | `production/` |
| the rest of `contribs/PyJetscape/example` | `examples/` |
| `contribs/PyJetscape/tests` | `tests/pyglacier` |
| `utils/` | `tools/`; the container files in `packaging/container/` |
| `website/` (the site) and `docs/` | `docs/site/` and `docs/notes/` |
| `tutorials/` | `tutorials/` |
| `jetscape.fno_hydro`, the FNO's tensor helpers in `jetscape.utils` | glacier-contrib's `pyfnohydro` (`pip install -e ".[fno]"` in a glacier-contrib clone); the old names forward with a DeprecationWarning |
| `jetscape.jets`' prescriptions (`subtract_negatives`, `has_leading_track`, ...) | glacier-analysis's `analysis/common/jets.py`; `pyglacier.jets` keeps `antikt` |
| the validation studies `liquefier_frame_test`, `liquefier_in_2d`, `hydro_hist_vs_surface` | glacier-analysis's `validation/` |
| js-contrib (FastHydro, FnoHydro, Visualization) | glacier-contrib (js-contrib's repository, branch `glacier`), one distribution `glacier-contrib` |
| the images `jhputschke/xscape-prod:cuNNN-v1.9` (Docker Hub) | `ghcr.io/glacier-hic/glacier-prod:cuNNN-v1.0.0`, built from the manifest |
| the Mac wheels on jhputschke/xscape-macos (`xscape`, `pyjetscape`), the venv `~/.venvs/xscape-VER` | the glacier releases (`glacier-macos`, `pyglacier`), the venv `~/.venvs/glacier-VER`; `install.sh` in `packaging/macos/` |
| `xscape-examples ~/xscape/examples` (one folder) | `glacier-examples ~/glacier-work`: `~/glacier-work/production` and `~/glacier-work/examples` |
| the commands `xscape-examples`, `xscape-run`, `xscape-selftest`, `xscape-fetch-data`, `xscape-osdf`, ... (wheel and image) | `glacier-examples`, `glacier-run`, `glacier-selftest`, `glacier-fetch-data`, `glacier-osdf`, ...; the old names print a note and run the new command until 2.0 |
| the analyses' clone `js-analysis`, the Apptainer image `xscape_prod.sif` | `glacier-analysis`, `glacier_prod.sif` |

### Output

- The files name GLACIER: `producer` (e.g. `GLACIER (pyglacier.hadrons_h5)`), `xscape_writer`
  (`pyglacier.pair_h5.PairH5Writer`, ...) and the showers' `initiators@source`, where v1.9 wrote
  js-contrib and `jetscape.*`; every file records `glacier_version`, the version of the code that
  wrote it. The data are unchanged: the short productions are identical to v1.9's apart from these
  attributes.

### New

- `tools/gate.py`: the regression gate every change passes (the package's and the contribs'
  tests, short productions byte-identical to a reference, the analyses on fixed inputs).
- glacier-analysis's `env/setup_analysis_env.sh` installs the readers from a glacier checkout
  (`--glacier DIR`, or a clone). glacier-analysis's main imports `pyglacier`; with js-contrib v1.9
  use its tag `v1.9`.
- `pyglacier.paths.production_dir()`; `glacier-utils` copies the tools without glacier's own.

### Deprecated

- The package name `jetscape`: `import jetscape` still gives `pyglacier` (the same module
  objects), but warns once per process (DeprecationWarning, at the importing line; shown by
  default in scripts and notebooks). The production drivers, the examples, the tools,
  glacier-contrib and glacier-analysis import `pyglacier`. The old name goes in GLACIER 2.0.
- `pyglacier.fno_hydro` and the FNO's tensor helpers in `pyglacier.utils`: glacier-contrib's
  `pyfnohydro`.
