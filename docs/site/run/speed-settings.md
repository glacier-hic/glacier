# Speed settings: what is on by default

The settings that make a production faster or its files smaller, in one list: what each does,
where it is set, and whether it is **on or off by default**. The last column says whether it
changes the output.

- **Same output:** a launch or bookkeeping setting. Pick it per machine.
- **Changes the output:** a campaign choice. The difference is at the level of float
  rounding or within the physics uncertainties, but it does not average out. Use **one
  setting for all jobs of a campaign** and don't mix the two in one data set. The job's
  `.json` records the hydro settings (`"hydro"`).

The measurements behind the numbers, and what each setting changes in detail, are on
[GPU acceleration](../about/gpu.md). How to size jobs and threads on a machine:
[Clusters, GPUs and monitoring](clusters.md#launch-settings).

## On by default

Nothing to do. Turn them off only to continue an older campaign or to check something.

<div class="dense-table" markdown>

| setting | where | what it does | output | off with |
|---|---|---|---|---|
| larger late time step | production XMLs: `<late_delta_tau>` 0.05 from `<late_tau_switch>` 3 fm/c; `--late-dtau`, `--late-tau` in `run_prod_jet.py`, `run_prod_oo_isr.py` | Δτ 0.02 → 0.05 fm/c from τ = 3 fm/c (stored frames and freeze-out checks stay every 0.1 fm/c): about half the MUSIC steps | changes (medium at 10⁻³) | `--late-dtau 0` |
| MUSIC_2 restarts from MUSIC_1 | `run_prod_jet.py --music2-restart` | the jet leg starts from the background's state before the first droplet instead of from τ₀: −19 % wall time per two-stage job | same | `--no-music2-restart` |
| the viscous update as one GPU kernel | MUSIC4GPU, CUDA builds with nvcc 13.0 (a source build on the GB10); the production images (nvcc 12.4, 12.6, 13.2) keep the four kernels ([why](../about/gpu.md#the-viscous-update-as-one-kernel-on-by-default)) | one kernel instead of four: GPU time per Au+Au jet event −17 %, 1,190 → 1,370 events/h with 5 jobs sharing a GB10 | same, bit for bit (every process tests that and falls back if its build differs) | `MUSIC_VISCOUS_FUSED=0` |
| slim framework copy of the evolution | `--bulk-info slim` (`run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_prod_wake_2d.py`) | Matter, LBT and the liquefier read e, s, T, v only: 24 instead of 112 bytes per cell (~7 GiB less at 0–10 % Au+Au) | same | `--bulk-info full` |
| Blosc-zstd compression | `--compression` (`run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py`) | the evolution files 1.4–1.6× smaller than with LZF, lossless, at the same job time | same (lossless) | `--compression lzf` (or `none`) |
| compiled FNO load | `run_fno_live.py` (PyFnoHydro3d) | T, P, s from the EoS and the copy into the framework in one compiled pass: 0.78 → 0.24 s per event (GB10), +12 % events/h for 4 FNO jobs | same (bit-identical) | an older pyglacier (the numpy route) |
| correlated sampling in iSS | `production/config/hadronize.xml` `<correlated_sampling>1` (since 2026-12): `hadronize.py`, `run_prod_jet.py --hadrons-only`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_prod_wake_2d.py`, the FNO route (`run_fno_live.py`, `hadronize_evolution.py`) | random numbers addressed by the cell: the sampling runs on the job's threads, and the hadrons are the same at any thread count; iSS 30–55 % less time per surface at 5 threads, about the same CPU time | changes the draws, not the distributions (400 Au+Au events: every observable within 0.3 %) | `--uncorrelated-sampling` |
| Blosc on the job's threads | `BLOSC_NTHREADS` (environment); unset, pyglacier's writers set it to `OMP_NUM_THREADS`, at most 8 | the pair and particlize files are compressed on the job's threads, and the pair writer reads the stored frames on them: a two-stage job with both files 86.7 → 72.7 s (GB10, 10 events) | same values (the bytes of a compressed chunk can differ) | `BLOSC_NTHREADS=1` |
| passive OpenMP waits | GPU builds of MUSIC | idle OpenMP threads sleep instead of spinning (GB10: CPU time 106 → 9 s for one run) | same | `MUSIC_OMP_DEFAULTS=0`, or an explicit `OMP_WAIT_POLICY` |

</div>

Always on, with no switch, each with the same output as before: the freeze-out surface's
η-slices in parallel; the string source skipping empty steps and binning strings by reach; the
liquefier evaluating only droplets that can deposit; iSS's δf table read once per process;
the SurfaceFinder reading node temperatures and interpolating straight from the stored records
(FNO route), and its speed limit testing all cells in one compiled pass; MUSIC's reconstruction solvers stopping at float resolution (at the level of float
rounding); the GPU grid's buffers kept between MUSIC runs (`MUSIC_GPU_GRID_REUSE=0` frees them
as before); the framework's copy of a new background made in blocks, so that MUSIC's store and
the copy are never both in memory (−0.9 GiB at the peak of an Au+Au job;
`XSCAPE_KEEP_HISTORY_BUFFER=1` as before); the medium lookups of Matter, LBT and the liquefier
through the stored records; a jet-source substep that deposits nothing run as one without a
source; iSS's block yields two species at a time and its cell blocks and states on the job's
threads (`ISS_BLOCK_YIELDS=loop`, `ISS_PREPARE_SERIAL=1` as before).

## Off by default: launch settings (same output)

Set per machine; [Clusters, GPUs and monitoring](clusters.md#launch-settings) has the measured
values.

<div class="dense-table" markdown>

| setting | where | what it does | default |
|---|---|---|---|
| `OMP_NUM_THREADS` ≈ cores / jobs | environment | several jobs per GPU without oversubscribing the cores | all cores per job |
| `MUSIC_CUDA_SYNC=block` | environment (CUDA) | the host sleeps while it waits for the GPU: ~30 % less CPU per event | `auto` (`slurm_prod_array.sh` sets `block`) |
| `MUSIC_CUDA_SYNC=poll` | environment (CUDA) | the host asks the GPU every 50 µs whether a substep is done, instead of the blocking wait, which on a GB10 returns 0.3–1.3 ms late: a jet event 3.44 → 2.87 s for **one job per GPU on a GB10**, at the CPU time of `block`. No gain on an RTX 3090 or with jobs sharing the GPU: keep `block` there | `auto` |
| `LBT_TABLE_CACHE=FILE` | environment | all jobs map one read-only copy of LBT's 0.66 GB of tables: −0.6 GB and 6–11 s start-up per job | off: each job reads its own |
| `KMP_BLOCKTIME=0` | environment (Mac) | with `OMP_WAIT_POLICY=passive`: threads sleep at once | runtime default |
| `--stagger S` | `run_jobs.sh` | the first jobs start S s apart, so their memory peaks don't coincide | 0 (12 s in the SLURM script's Au+Au setup) |
| `--mps` | `run_jobs.sh` (CUDA) | the jobs share the GPU through CUDA MPS: +5–12 % where it works | off |
| `-j P` | `run_jobs.sh` | P jobs at once per GPU: the GPU needs several to stay busy | 1 |

</div>

## Off by default: campaign choices (change the output)

<div class="dense-table" markdown>

| setting | where | what it does | gain (measured) |
|---|---|---|---|
| `--string-gpu` | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_fno_live.py` (XML `<string_source_gpu>`) | the 3dMCGlauber strings' source filled on the GPU (float; 1.7 × 10⁻⁶ of the source) | 3.3 → 0.04 s per 3D medium; Au+Au events/h +41 / +33 / +17 % at 1 / 3 / 6 jobs (M3 Max), +27 / +10 / +4 % (GB10) |
| `--surface-gpu` | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` (XML `<freeze_out_surface_gpu>`) | MUSIC's freeze-out surface found on the GPU (Cornelius in float; the same cells) | one job: 4.88 → 4.00 s per event (GB10), a two-stage jet event 4.6 → 2.8 s with `--string-gpu` on an RTX 3090 box; 4 jobs sharing a GPU: no more events/h |
| `--surface-gpu` (FNO route) | `run_fno_live.py` (the module's `<surface_gpu>`; `PyFnoHydro3d.surface(gpu=True)`) | X-SCAPE's SurfaceFinder: the crossing test and Cornelius on the GPU (float; the same cells) | 0.54 → 0.24 s per event (GB10); one job 3.60 → 3.33 s; 4 jobs sharing a GPU: +2 %, within noise |
| viscous terms on the GPU | `--viscous-gpu` (FNO route), pyglacier `viscous_history.fill_viscous(..., gpu=True)` (`fill_viscous_from_history`, `params={"gpu": True}`) | π^μν and Π rebuilt from a stored history on the GPU (music4gpu `HistoryViscousGPU`, float; 1e-6 of the CPU's); the rebuild itself is on by default in the FNO route | 0.64 → 0.08 s per surface (M3 Max, 5 CPU threads → Metal); 0.62 → 0.11 s per live FNO event, 2 jobs side by side |
| `--active-region 1e-5` | `run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py` (XML `<active_region_eps>`) | the GPU evolves only the blocks near matter and keeps the vacuum frozen | GPU time ×0.69 (Au+Au), ×0.47 (O+O); wake energy per event changes by ~0.8 % |
| `--active-region-jet` | `run_prod_jet.py`, with `--hadrons-only` or `--particlize-only` (XML: `<active_region_eps>`, `<active_region_halo>` in MUSIC_2's own block) | the jet leg evolves only the blocks near its freeze-out surface (`0.1`: within 4 cells of e > 0.1 GeV/fm³, 46 % of them) and still starts from the background's checkpoint; the background is not touched | GPU time per jet event 2.01 → 1.17 s, 1,370 → 2,190 events/h (5 jobs sharing a GB10); the same showers, the wake within 0.03 % per event |
| `--face-flux` | `run_prod_jet.py`, `run_prod_jet_single.py` (XML `<kt_face_flux>`) | the KT flux through every face computed once instead of once in each of its two cells (3+1D, CUDA; slower on a Mac, leave it off there) | the ideal step −32 %, 2,190 → 2,620 events/h on top of the two above; float rounding (yields within 2 × 10⁻⁷) |
| `MUSIC_VISCOUS_FUSED=1` | the job's environment (CUDA), in a build that keeps the four viscous kernels: the production images, an RTX box's source build. In a container: `docker run -e MUSIC_VISCOUS_FUSED=1`, `apptainer exec --env MUSIC_VISCOUS_FUSED=1` | the viscous update as one kernel without the build's self-test (a source build with nvcc 13.0 runs it already, with the same bits) | GPU time per jet event −17 % on the GB10, −7 % on an RTX 3090; float rounding: in the `cu130` image the surfaces agree within 5 × 10⁻⁶ in cells, the yields within 2 × 10⁻⁷, the wake within 0.002 % per event. Not recorded in the job's files: note it with the campaign |
| `--eloss-threads N` | `run_prod_jet.py` (off), `run_prod_oo_isr.py` (**on**: −1, all `OMP_NUM_THREADS`) (XML `<Eloss><nThreads>`) | an event's showers in parallel; the result does not depend on N, but differs from serial | depends on the showers per event |
| `--fs-gpu`, `--fs-dim-phip N` | `run_prod_jet_single.py`, 2+1D chain (XML `<FreestreamMilne><gpu>`, `<dim_phip>`) | free streaming on the GPU; fewer directions of its angular integral (100 instead of 500 in `AuAu_SIMS_2d_AA22.xml`) | 0.19 → 0.06 s per medium (M3 Max) |

</div>

When to turn `--string-gpu` and `--surface-gpu` on: when the host is the limit, not the GPU.
With one job per GPU, a discrete GPU that has capacity to spare (an RTX 3090 box: a jet event
4.6 → 2.8 s), few or slow CPU cores per GPU, or a Mac, turn them on. With several jobs
sharing a GPU that is already 80–95 % busy (the GB10, whose kernels are bound by the memory
rate), leave them off: they put more work on the GPU and the events/h do not change
([the rule and the numbers](../about/gpu.md#one-job-alone)).
`--active-region-jet`, `--face-flux` and, in a build that keeps the four viscous kernels,
`MUSIC_VISCOUS_FUSED=1` are the other kind: they take work off the GPU, so they
pay most where several jobs share one
([details](../about/gpu.md#less-work-per-step)).

## Less work or smaller files per event

What a job computes and keeps. These are choices about the data set more than about the
machine.

<div class="dense-table" markdown>

| setting | where | what it does | default |
|---|---|---|---|
| `--reuse N` | `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` | N jet events per background hydro (`--pthat-bins` windows share backgrounds too) | 1: a new background every event |
| `--particlize-only` | `run_prod_jet.py` | the particlize file only, no pair file (its writer took ~4.3 s per event on one core); MUSIC still runs both legs | off: both files |
| `--hadrons-only` | `run_prod_jet.py` | hadronize in the job and keep only the hadron files: no hydro history, no surfaces to sample again | off |
| `--no-hydro-file`, `--no-particlize` | `run_prod_oo_isr.py` | skip those files | off |
| `--keep-bits N` | `run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py` | round the evolutions to N mantissa bits before compressing (12: ~2× smaller, relative error ≤ 1.2 × 10⁻⁴); lossy | bit-exact |
| `--hadron-keep-bits-p/-x`, `--keep-bits-p/-x`, `--eta-max`, `--charged`, `--no-x` | the jet drivers, `run_prod_oo_isr.py`, `hadronize.py` | smaller hadron files: rounded momenta and positions, a pseudorapidity cut, charged only, no positions | full precision, everything |

</div>

## Checks (off by default, slow)

| variable | what it does |
|---|---|
| `MUSIC_FORCE_CPU=1` | the double-precision CPU path of the same binary |
| `MUSIC_PROFILE=1` | MUSIC's timers, printed at the end (cumulative over the job) |
| `MUSIC_STRING_GPU_CHECK=1` | every string-source fill also on the CPU, the largest difference printed |
| `MUSIC_FREEZEOUT_GPU_CHECK=1` | every freeze-out check also on the CPU, the differences printed |
| `MUSIC_RESTART_VERIFY=1` | every jet leg also from τ₀, compared with the restart |
| `MUSIC_VISCOUS_FUSED=check` | every substep with the fused viscous kernel and with the four kernels; the number of floats that differ is printed per run (0 expected) |
