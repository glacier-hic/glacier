# Speed settings: what is on by default

The settings that make a production faster or its files smaller, in one list: what each does, where it is set, and whether it is **on or off by default**. The last column says whether it changes the output.

- **Same output:** a launch or bookkeeping setting. Pick it per machine.
- **Changes the output:** a campaign choice. The difference is at the level of float rounding or within the physics uncertainties, but it does not average out. Use **one setting for all jobs of a campaign** and don't mix the two in one data set. The job's `.json` records the hydro settings (`"hydro"`).

The measurements behind the numbers, and what each setting changes in detail, are on [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md). How to size jobs and threads on a machine: [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/#launch-settings).

## On by default

Nothing to do. Turn them off only to continue an older campaign or to check something.

| setting                              | where                                                                                                                                            | what it does                                                                                                                             | output                   | off with                                                 |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------ | -------------------------------------------------------- |
| larger late time step                | production XMLs: `<late_delta_tau>` 0.05 from `<late_tau_switch>` 3 fm/c; `--late-dtau`, `--late-tau` in `run_prod_jet.py`, `run_prod_oo_isr.py` | Δτ 0.02 → 0.05 fm/c from τ = 3 fm/c (stored frames and freeze-out checks stay every 0.1 fm/c): about half the MUSIC steps                | changes (medium at 10⁻³) | `--late-dtau 0`                                          |
| MUSIC_2 restarts from MUSIC_1        | `run_prod_jet.py --music2-restart`                                                                                                               | the jet leg starts from the background's state before the first droplet instead of from τ₀: −19 % wall time per two-stage job            | same                     | `--no-music2-restart`                                    |
| slim framework copy of the evolution | `--bulk-info slim` (`run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_prod_wake_2d.py`)                                    | Matter, LBT and the liquefier read e, s, T, v only: 24 instead of 112 bytes per cell (~7 GiB less at 0–10 % Au+Au)                       | same                     | `--bulk-info full`                                       |
| Blosc-zstd compression               | `--compression` (`run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py`)                                                                         | the evolution files 1.4–1.6× smaller than with LZF, lossless, at the same job time                                                       | same (lossless)          | `--compression lzf` (or `none`)                          |
| compiled FNO load                    | `run_fno_live.py` (PyFnoHydro3d)                                                                                                                 | T, P, s from the EoS and the copy into the framework in one compiled pass: 0.78 → 0.24 s per event (GB10), +12 % events/h for 4 FNO jobs | same (bit-identical)     | an older pyglacier (the numpy route)                     |
| passive OpenMP waits                 | GPU builds of MUSIC                                                                                                                              | idle OpenMP threads sleep instead of spinning (GB10: CPU time 106 → 9 s for one run)                                                     | same                     | `MUSIC_OMP_DEFAULTS=0`, or an explicit `OMP_WAIT_POLICY` |

Always on, with no switch, each with the same output as before: the freeze-out surface's η-slices in parallel; the string source skipping empty steps and binning strings by reach; the liquefier evaluating only droplets that can deposit; iSS's δf table read once per process; the SurfaceFinder reading node temperatures and interpolating straight from the stored records (FNO route), and its speed limit testing all cells in one compiled pass; MUSIC's reconstruction solvers stopping at float resolution (at the level of float rounding).

## Off by default: launch settings (same output)

Set per machine; [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/#launch-settings) has the measured values.

| setting                          | where                | what it does                                                                                    | default                                     |
| -------------------------------- | -------------------- | ----------------------------------------------------------------------------------------------- | ------------------------------------------- |
| `OMP_NUM_THREADS` ≈ cores / jobs | environment          | several jobs per GPU without oversubscribing the cores                                          | all cores per job                           |
| `MUSIC_CUDA_SYNC=block`          | environment (CUDA)   | the host sleeps while it waits for the GPU: ~30 % less CPU per event                            | `auto` (`slurm_prod_array.sh` sets `block`) |
| `LBT_TABLE_CACHE=FILE`           | environment          | all jobs map one read-only copy of LBT's 0.66 GB of tables: −0.6 GB and 6–11 s start-up per job | off: each job reads its own                 |
| `KMP_BLOCKTIME=0`                | environment (Mac)    | with `OMP_WAIT_POLICY=passive`: threads sleep at once                                           | runtime default                             |
| `--stagger S`                    | `run_jobs.sh`        | the first jobs start S s apart, so their memory peaks don't coincide                            | 0 (12 s in the SLURM script's Au+Au setup)  |
| `--mps`                          | `run_jobs.sh` (CUDA) | the jobs share the GPU through CUDA MPS: +5–12 % where it works                                 | off                                         |
| `-j P`                           | `run_jobs.sh`        | P jobs at once per GPU: the GPU needs several to stay busy                                      | 1                                           |

## Off by default: campaign choices (change the output)

| setting                       | where                                                                                                                           | what it does                                                                                                        | gain (measured)                                                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `--string-gpu`                | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py`, `run_fno_live.py` (XML `<string_source_gpu>`) | the 3dMCGlauber strings' source filled on the GPU (float; 1.7 × 10⁻⁶ of the source)                                 | 3.3 → 0.04 s per 3D medium; Au+Au events/h +41 / +33 / +17 % at 1 / 3 / 6 jobs (M3 Max), +27 / +10 / +4 % (GB10) |
| `--surface-gpu`               | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` (XML `<freeze_out_surface_gpu>`)               | MUSIC's freeze-out surface found on the GPU (Cornelius in float; the same cells)                                    | one job: 4.88 → 4.00 s per event (GB10); 4 jobs sharing a GPU: no more events/h                                  |
| `--surface-gpu` (FNO route)   | `run_fno_live.py` (the module's `<surface_gpu>`; `PyFnoHydro3d.surface(gpu=True)`)                                              | X-SCAPE's SurfaceFinder: the crossing test and Cornelius on the GPU (float; the same cells)                         | 0.54 → 0.24 s per event (GB10); one job 3.60 → 3.33 s; 4 jobs sharing a GPU: +2 %, within noise                  |
| `--active-region 1e-5`        | `run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py` (XML `<active_region_eps>`)                                              | the GPU evolves only the blocks near matter and keeps the vacuum frozen                                             | GPU time ×0.69 (Au+Au), ×0.47 (O+O); wake energy per event changes by ~0.8 %                                     |
| `--eloss-threads N`           | `run_prod_jet.py` (off), `run_prod_oo_isr.py` (**on**: −1, all `OMP_NUM_THREADS`) (XML `<Eloss><nThreads>`)                     | an event's showers in parallel; the result does not depend on N, but differs from serial                            | depends on the showers per event                                                                                 |
| `--fs-gpu`, `--fs-dim-phip N` | `run_prod_jet_single.py`, 2+1D chain (XML `<FreestreamMilne><gpu>`, `<dim_phip>`)                                               | free streaming on the GPU; fewer directions of its angular integral (100 instead of 500 in `AuAu_SIMS_2d_AA22.xml`) | 0.19 → 0.06 s per medium (M3 Max)                                                                                |

When to turn the GPU options on: with several jobs sharing one GPU and cores to spare, the GPU is the bottleneck, so keep `--string-gpu` and `--surface-gpu` off or measure. With one job per GPU, few or slow CPU cores per GPU, or a Mac, turn them on ([details](https://glacier-hic.github.io/glacier/about/gpu/#the-freeze-out-surface-on-the-gpu-opt-in)).

## Less work or smaller files per event

What a job computes and keeps. These are choices about the data set more than about the machine.

| setting                                                                           | where                                                             | what it does                                                                                                      | default                         |
| --------------------------------------------------------------------------------- | ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- | ------------------------------- |
| `--reuse N`                                                                       | `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` | N jet events per background hydro (`--pthat-bins` windows share backgrounds too)                                  | 1: a new background every event |
| `--particlize-only`                                                               | `run_prod_jet.py`                                                 | the particlize file only, no pair file (its writer took ~4.3 s per event on one core); MUSIC still runs both legs | off: both files                 |
| `--hadrons-only`                                                                  | `run_prod_jet.py`                                                 | hadronize in the job and keep only the hadron files: no hydro history, no surfaces to sample again                | off                             |
| `--no-hydro-file`, `--no-particlize`                                              | `run_prod_oo_isr.py`                                              | skip those files                                                                                                  | off                             |
| `--keep-bits N`                                                                   | `run_prod.py`, `run_prod_jet.py`, `run_prod_oo_isr.py`            | round the evolutions to N mantissa bits before compressing (12: ~2× smaller, relative error ≤ 1.2 × 10⁻⁴); lossy  | bit-exact                       |
| `--hadron-keep-bits-p/-x`, `--keep-bits-p/-x`, `--eta-max`, `--charged`, `--no-x` | the jet drivers, `run_prod_oo_isr.py`, `hadronize.py`             | smaller hadron files: rounded momenta and positions, a pseudorapidity cut, charged only, no positions             | full precision, everything      |

## Checks (off by default, slow)

| variable                      | what it does                                                             |
| ----------------------------- | ------------------------------------------------------------------------ |
| `MUSIC_FORCE_CPU=1`           | the double-precision CPU path of the same binary                         |
| `MUSIC_PROFILE=1`             | MUSIC's timers, printed at the end (cumulative over the job)             |
| `MUSIC_STRING_GPU_CHECK=1`    | every string-source fill also on the CPU, the largest difference printed |
| `MUSIC_FREEZEOUT_GPU_CHECK=1` | every freeze-out check also on the CPU, the differences printed          |
| `MUSIC_RESTART_VERIFY=1`      | every jet leg also from τ₀, compared with the restart                    |
