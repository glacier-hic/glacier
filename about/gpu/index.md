# GPU acceleration

The viscous hydrodynamics is the most expensive part of an X-SCAPE heavy-ion event, and GLACIER runs it on the GPU with **MUSIC4GPU**, a port of MUSIC to CUDA (NVIDIA) and Metal (Apple Silicon). This page gives the speed-up and the throughput on the machines it was measured on, explains what runs on the GPU and what does not, how closely the GPU results agree with CPU MUSIC, and the launch settings that give that throughput. Read it before you plan a campaign or pick hardware. To launch jobs, see [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md).

Recent changes (December 2026)

The newest numbers on this page are from 2026-12-22: the first two tables of [GPU speed-up](#gpu-speed-up) and the section [Less work per step](#less-work-per-step). The other runtimes, throughputs and breakdowns were measured before the changes below (October–December 2026, each dated where it is given); read those as upper limits for the stages concerned.

- **MUSIC's step kernels do less work** ([details](#less-work-per-step)): the viscous update as one kernel instead of four (bit-identical and on by itself in a build with nvcc 13.0, such as a source build on the GB10; the production images, built with nvcc 12.4, 12.6 and 13.2, keep the four kernels), the jet leg of a two-stage job in a region of its own (`--active-region-jet`, opt-in), and the KT fluxes once per face (`--face-flux`, opt-in). Two-stage Au+Au jets: 1,190 → 2,620 events/h with 5 jobs sharing a GB10, about 2,740 → 4,230 on one RTX 3090 with 10 jobs. On a Mac only the jet leg's region pays. Against stock X-SCAPE 2.1.1 on the same GB10, a jet event of this job is now 37–50 times faster and the machine makes about 100 times the events per hour ([GPU speed-up](#gpu-speed-up)); the physics and technical bug fixes that also separate the two are on [X-SCAPE and package changes](https://glacier-hic.github.io/glacier/reference/changes/index.md).
- **The GPU's freeze-out search needs less host time**: the surface vector's storage is kept between MUSIC runs, 0.37 → 0.26 s per leg on the GB10 ([details](#the-freeze-out-surface-on-the-gpu-opt-in)).
- **MUSIC and the FNO route are level when jobs share a GPU**: 4 jobs on the GB10 make 1,535 events/h with MUSIC (1,765 with `--face-flux`) and 1,628 with the FNO ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#with-music4gpus-december-2026-step-kernels)).
- **MUSIC's freeze-out surface on the GPU** (opt-in, `--surface-gpu`): the crossing test, Cornelius and the interpolation of the surface search run on the GPU, in float, with the same cells as the CPU search. One job's surface takes 0.20–0.24 s per event instead of ~1.05–1.16 s ([details](#the-freeze-out-surface-on-the-gpu-opt-in)). With several jobs sharing one GPU it gives no more events per hour; for one job per GPU and on a host-bound discrete GPU it is the largest single gain (RTX 3090, one job: a jet event 4.6 → 2.8 s together with `--string-gpu`).
- **The FNO route's freeze-out surface on the GPU** (opt-in, `run_fno_live.py --surface-gpu`): X-SCAPE's SurfaceFinder hands its search to MUSIC4GPU's `IsosurfaceGPU`, 0.54 → 0.24 s per event on the GB10. Its reads of the stored evolution are faster too (bit-identical), and the FNO route's load (EoS and the copy into the framework) runs in one compiled pass (bit-identical): 4 FNO jobs on the GB10 1,519 → 1,706 events/h ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#compared-with-music)).
- **iSS** ([glacier-hic/iSS#2](https://github.com/glacier-hic/iSS/pull/2), iSS `e0ea702`): the particle yields per thermodynamic state of the surface instead of per cell, and the sampling tables built with them; the same hadrons bit for bit, 40–60 % less time per surface (e.g. 2.85 → 1.15 s on one thread at 40 samples on an M3 Max).
- **Correlated sampling is iSS's default** (`hadronize.xml`; `--uncorrelated-sampling` for the old one): the sampling runs on a job's threads, the same distributions (400 Au+Au events, every observable within 0.3 %); iSS 30–55 % less time per surface at 5 threads ([how iSS samples](https://glacier-hic.github.io/glacier/run/hadronization/index.md)).

Which of these settings are on by default: [Speed settings](https://glacier-hic.github.io/glacier/run/speed-settings/index.md).

## GPU speed-up

Measured on specific machines

These numbers come from a handful of machines and code states, and they change as the code does. Each one is given with its hardware and settings. The first two tables are from 2026-12-22, with the changes of [Less work per step](#less-work-per-step); the chart and the tables after them are older and say so. Re-measure on your own hardware before you size a campaign.

**With the current code** (2026-12-22): two-stage Au+Au 0–10 % jets with the wake, one background per 10 jets, hadrons made in the job (`--hadrons-only`).

| machine                          | before                | now                                                    | with                                                                                 |
| -------------------------------- | --------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------ |
| **GB10**, 5 jobs sharing the GPU | 1,190 events/h        | **2,620 events/h**; 2,890 with 8 jobs                  | `--active-region-jet 0.1 --face-flux`; the one-kernel viscous update is on by itself |
| **RTX 3090**, one GPU, 10 jobs   | 2,740 events/h        | **~4,230 events/h**                                    | the same options, the one-kernel update forced on (`MUSIC_VISCOUS_FUSED=1`)          |
| **M3 Max**, 3 jobs               | ~1,050 events/h       | **~2,250–2,300 events/h**                              | `--active-region-jet 0.1 --surface-gpu --string-gpu`                                 |
| GB10, one job alone              | 5.1 s per jet event   | **3.5 s**; 2.6 s with `--string-gpu --surface-gpu` too | as the GB10 above                                                                    |
| RTX 3090, one job alone          | 5.6 s per jet event   | **2.8 s**                                              | as the RTX 3090 above, with `--string-gpu --surface-gpu`                             |
| M3 Max, one job alone            | 3.6 s per further jet | **2.2 s**                                              | as the M3 Max above                                                                  |

The GB10 and the RTX 3090 ran `AuAu_JS_tune_AA22_3d.xml` (MUSIC grid 87 × 87 × 60, p̂T 30–40 GeV), the M3 Max the default XML (100 × 100 × 60, p̂T 50–70 GeV). The events/h count the events finished while all jobs were running. The seconds are for a jet event on a reused background, with its hadronization except on the M3 Max. What each change does, and where it does not pay (the two step kernels on a Mac, the one-kernel update with a compiler other than nvcc 13.0): [Less work per step](#less-work-per-step).

**Against the CPU and against stock X-SCAPE 2.1.1**, the same job on the GB10, one job alone (2026-12-22):

- **stock X-SCAPE 2.1.1** as released, with its own CPU MUSIC, iSS and 3dMCGlauber, built in the JETSCAPE container (GCC 11, Release) and run on all 20 threads. Speed is not the only difference: the [physics bug fixes](https://glacier-hic.github.io/glacier/reference/changes/#physics-bug-fixes) and [technical bug fixes](https://glacier-hic.github.io/glacier/reference/changes/#technical-bug-fixes) that GLACIER has and stock 2.1.1 lacks are listed on [X-SCAPE and package changes](https://glacier-hic.github.io/glacier/reference/changes/index.md);
- **GLACIER with MUSIC's CPU path** (`MUSIC_FORCE_CPU=1`, 20 threads);
- **GLACIER on the GPU** (4 threads): the build before the step-kernel changes (MUSIC4GPU `d4577ca`), the current code with the step-kernel options, and with `--string-gpu --surface-gpu` as well.

| GB10, one job alone                | stock X-SCAPE 2.1.1 | GLACIER, CPU path | GLACIER, GPU, before | GLACIER, GPU, current code | and both GPU options |
| ---------------------------------- | ------------------- | ----------------- | -------------------- | -------------------------- | -------------------- |
| a jet event on a reused background | 131 s               | 55 s              | 5.1 s                | 3.5 s                      | 2.6 s                |
| faster than stock 2.1.1 by         | –                   | 2.4×              | 26×                  | 37×                        | 50×                  |
| the first event of a background    | 277 s               | 105 s             | 13.8 s               | 12.3 s                     | 8.2 s                |
| faster than stock 2.1.1 by         | –                   | 2.6×              | 20×                  | 23×                        | 34×                  |
| the machine full                   | ~25 events/h        | ~60 events/h      | 1,190 events/h       | 2,620 events/h             | –                    |
| more than stock 2.1.1 by           | –                   | 2.4×              | 48×                  | 106×; 117× with 8 jobs     | –                    |

- **Stock 2.1.1 does less per event where it differs.** It has no late time step and no restart of the jet leg, so both legs run every step from τ0 (123 s and 132 s). Its iSS sampled the background's surface once per background (one sample, 22 s) and not the jet legs' surfaces, and it made one Colorless fragmentation; GLACIER's job makes 50 samples of both legs' surfaces and 10 fragmentations per jet event, in 0.6 s. The physics is not the same either: stock lacks the liquefier and source fixes of [the change list](https://glacier-hic.github.io/glacier/reference/changes/#physics-bug-fixes), so the two do not deposit the same energy. The job's XML was GLACIER's, without the settings stock does not know (the late time step, the cut on the hard partons' rapidity and eleven more).
- **Memory:** the stock job held 10 GB after its first event and 16.7 GB after three; a GLACIER job 4–6 GB.
- **The machine full:** for the two CPU columns that is one job on all cores (stock kept 15.5 of 20 threads busy), with one background per 10 jets; more CPU jobs at once were not tried. For the GPU it is 5 jobs sharing the GPU (8 for the 117×).
- The CPU path's jet leg also starts from τ0 (it keeps no checkpoint); it is 2.4 times faster than stock through the late time step and the host-side work listed under [Other speed-ups that matter](#other-speed-ups-that-matter).

### One job alone

No other job on the machine, 2026-12-22. "Before" is the build before the step-kernel changes (MUSIC4GPU `d4577ca`):

| machine                       | job                                                                   | before | with the step-kernel changes | and both GPU options |
| ----------------------------- | --------------------------------------------------------------------- | ------ | ---------------------------- | -------------------- |
| GB10                          | two-stage Au+Au, `--hadrons-only`: a jet event on a reused background | 5.1 s  | 3.5 s                        | 2.6 s                |
|                               | the same job: the first event of a background                         | 12.6 s | 11.0 s                       | 6.8 s                |
| RTX 3090 (Threadripper 3960X) | the same job: a jet event on a reused background                      | 5.6 s  | 4.6 s                        | 2.8 s                |
|                               | the same job: the first event of a background                         | 17.1 s | –                            | 6.4 s                |
| M3 Max                        | two-stage Au+Au, `--particlize-only`: three events on one background  | 15.8 s | 12.9 s                       | 10.2 s               |
|                               | the same job: each further jet on a background                        | 3.6 s  | –                            | 2.2 s                |
| GB10                          | one medium per jet event (`run_prod_jet_single.py`, `--string-gpu`)   | 5.2 s  | 4.4 s                        | –                    |
| GB10                          | the same events on the FNO route                                      | 3.9 s  | –                            | –                    |

The two GPU options are `--string-gpu --surface-gpu`. The step-kernel changes are the one-kernel viscous update, `--active-region-jet 0.1` and `--face-flux` on the GB10 and the RTX 3090 (there with the one-kernel update forced on), and `--active-region-jet 0.1` alone on the M3 Max, where the two kernels do not pay; the one-stage chain has no jet leg, so no region. The GB10 and the RTX 3090 ran `AuAu_JS_tune_AA22_3d.xml` (87 × 87 × 60), the M3 Max the default XML (100 × 100 × 60), so compare the columns of a row, not the rows. The jet events include their hadronization, the M3 Max's do not.

**When `--string-gpu` and `--surface-gpu` help: when the host is the limit, not the GPU.** They move host work (the strings' source fill, the freeze-out search) onto the GPU.

- **Host-bound: turn them on.** One job per GPU on any machine (the last column above). A discrete GPU with capacity to spare: on the RTX 3090 box the CPU's surface search is 64 % of the step time, and a job keeps the GPU only partly busy. A Mac: with 4–5 jobs on an M3 Max they still add 8–22 % on top of the jet leg's region, which is near the scatter of those runs.
- **GPU-bound: leave them off.** Several jobs sharing a GPU that is already full. The GB10's step kernels are bound by the memory rate its GPU shares with the host, and five to eight jobs keep it 80–95 % busy; the two options put more work on it and the events/h do not change (2,740 against 2,620 with five jobs, 2,780 against 2,890 with eight).
- **How to tell:** watch the GPU's utilization with the campaign running (`nvidia-smi dmon`, [Checking a run](https://glacier-hic.github.io/glacier/run/clusters/#checking-a-run)). Well below 80 %: the host is the limit. Above 90 %: the GPU is.

**After 1.4.0: the host between the GPU's steps** (on `main`, not yet released; the same output bit for bit). With the step kernels above, a jet event of one job alone waits mostly for the host. The changes need no setting, except the polling wait:

| machine             | job, one alone, `--hadrons-only` with all step-kernel changes            | before   | after                             |
| ------------------- | ------------------------------------------------------------------------ | -------- | --------------------------------- |
| GB10, 4 threads     | two-stage Au+Au: a jet event on a reused background                      | 3.68 s   | 3.44 s (without the iSS change)   |
|                     | the same with the iSS change and `MUSIC_CUDA_SYNC=poll`                  | –        | 2.82 s                            |
|                     | the same job, 40 events: peak memory                                     | 5.67 GiB | 4.78 GiB                          |
|                     | two-stage Au+Au with pair and particlize files, 10 events                | 86.7 s   | 72.7 s                            |
|                     | `run_prod_jet_single.py`, 40 events, one medium per 10 jets              | 55.6 s   | 48.3 s (the medium lookups alone) |
| RTX 3090, 3 threads | Pb+Pb dijets with both GPU options, 40 samples: iSS per surface          | 1,027 ms | 760 ms                            |
|                     | the same job: a jet event, the iSS change alone                          | 3.23 s   | 2.94 s                            |
|                     | the same job: MUSIC's set-up per jet event (the GPU grid's buffers kept) | 0.52 s   | 0.24 s                            |

"Before" is 1.4.0, except in the RTX 3090's two iSS rows, where it is the same build with iSS's code as in 1.4.0. What changed is listed under [Other speed-ups that matter](#other-speed-ups-that-matter). With several jobs sharing a GPU that is already busy the events/h change little (five jobs on the GB10: 2,697 → 2,737); there the gain is the memory per job.

Older single-job measurements (October 2026 and before)

| machine                        | job                                                                   | time                                                                                                                                 |
| ------------------------------ | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| 2 × RTX 3090, image of 2026-10 | Au+Au campaign setting, 15-event job                                  | 11.3 s per event with 48 threads, 15.0 s with 3; a jet event on a reused background 10.7 s ([breakdown](#where-an-events-time-goes)) |
| M3 Max, code of 2026-10        | Au+Au two-stage, 4 events, `--reuse 2 --write-particlize both`        | 54.7 s in all; a jet event on a reused background 6.5–7.2 s                                                                          |
|                                | O+O, 4 events                                                         | 9.2 s                                                                                                                                |
|                                | one O+O event through the whole chain (to hadrons) with the Mac wheel | 27 s                                                                                                                                 |
| GB10, older code               | Au+Au two-stage, 4 events, `--reuse 2 --write-particlize both`        | 92.9 s; a jet event on a reused background 12.3–14.6 s                                                                               |
|                                | O+O                                                                   | ~5 s per event                                                                                                                       |

### Throughput per machine

The current rates are in the first table of [GPU speed-up](#gpu-speed-up): 2,620 events/h on the GB10 with 5 jobs, about 4,230 on one RTX 3090 with 10, about 2,250–2,300 on an M3 Max with 3. The campaign measurements from before the December 2026 step-kernel changes:

Campaign throughput per machine, October to mid-December 2026

The productions:

- **Au+Au jets, campaign setting:** `prod_jet` (two stages: MUSIC_1 background, then MUSIC_2 with jet deposition) with `--pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both`: one background per 15 jet events, pair file and particlize file written. An "event" is a jet event.
- **O+O, hadron files only:** `prod_isr --bulk-hadrons 10 --no-particlize --no-hydro-file` (bulk hadrons made in the job, nothing else kept).

The rates are events per hour for the whole machine, from the campaign's makespan.

| machine                                                                        | production                                                                                                                                                                                                                                                              | launch                                                                             | events/h                                                                                          | per event                                                                     |
| ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| **2 × RTX 3090**, Threadripper 3960X (24 cores), 125 GB; Docker, current image | Au+Au, campaign setting, 15-event jobs                                                                                                                                                                                                                                  | per GPU: 10 jobs, `OMP_NUM_THREADS=3`, MPS, blocking sync, LBT cache, stagger 12 s | **2,160** (1,080 per GPU); ~2,400–2,500 expected with 45-event jobs                               | ~25 s in a loaded job; 2.1 GPU-s, 35 core-s; 0.243 GB on disk                 |
|                                                                                | O+O, hadron files only, ±10.5 fm grid, 60-event jobs                                                                                                                                                                                                                    | per GPU: 8 jobs, `OMP_NUM_THREADS=3`, MPS, blocking sync                           | **13,728** (6,860 per GPU)                                                                        | 4.0 s in a loaded job; 0.34 GPU-s, 6.1 core-s; 0.13 MB on disk                |
| **NVIDIA GB10**, 20 cores, 121 GB unified memory; native build                 | Au+Au, campaign setting, older code¹                                                                                                                                                                                                                                    | 4 jobs, MPS, `OMP_NUM_THREADS=5`, passive, blocking sync                           | **381** (~750–800 expected with the current code in this setting, not measured; see the next row) | 34–37 s in a job of 4                                                         |
|                                                                                | Au+Au two-stage, current code (2026-12), **not** the campaign setting: one p̂T window, one background per 10 jets, `AuAu_JS_tune_AA22_3d.xml` (grid 87 × 87 × 60, not 100 × 100 × 60), hadrons made in the job (`--hadrons-only`: 2 × 50 iSS samples, 10 fragmentations) | 5 jobs, MPS, `OMP_NUM_THREADS=4`, blocking sync, stagger 15 s                      | **~1,240** (1,187–1,235 by makespan)                                                              | 14.3–15.0 s in a job of 5; GPU ~95 % busy, ~5 of 20 cores; 4.4–5.7 GB per job |
|                                                                                | O+O, hadron files only, older code¹ and ±15 fm grid                                                                                                                                                                                                                     | 8 jobs, MPS, `OMP_NUM_THREADS=2`                                                   | **1,620** (~3,500–4,500 expected, not measured)                                                   | 17 s in a job of 8; GPU 92 % busy                                             |
|                                                                                | Pb+Pb 5.02 TeV Z+jet vs Au+Au jets, hadrons only, 2 jobs                                                                                                                                                                                                                | `OMP_NUM_THREADS=6`, blocking sync                                                 | Pb+Pb **323**, Au+Au 693 in the same setup                                                        | Pb+Pb 2.1× the time and memory (14–16 GB per job)                             |
| **Apple M3 Max**, 16 cores, 64 GB; Metal                                       | Au+Au, older code¹, **not** the campaign setting: a new background every event, p̂T 50–70 GeV, no particlize file                                                                                                                                                        | 3 jobs, `OMP_NUM_THREADS=5`, passive, LBT cache                                    | **263** (284 from the per-event times)                                                            | ~38 s in a job of 3                                                           |
|                                                                                | O+O                                                                                                                                                                                                                                                                     | not measured as a campaign                                                         | –                                                                                                 | –                                                                             |

¹ These campaigns predate the latest GPU changes (the solver stop and the late time step) and, on the M3 Max, the host-CPU fixes; both machines are GPU-bound, so these should help them most. The expected rates are estimates.

### GPU vs CPU MUSIC

How much faster a production runs on the GPU than on MUSIC's CPU path (`MUSIC_FORCE_CPU=1`, same binary, same events) on the **same machine**. These are speed-ups over each machine's own CPU, not a comparison between GPUs. Two numbers answer different questions:

- **Single event:** one job alone on the machine, GPU against CPU path. This is what a user running a few events sees.
- **Whole machine:** each path with as many jobs at once as pays, best events/h against best events/h. This is what a campaign sees.

The chart and the table under it were measured **before the December 2026 improvements** (October 2026 code on the RTX 3090 box, older code still on the GB10 and the M3 Max). The GB10's current numbers are in the second table of [GPU speed-up](#gpu-speed-up).

Single event: one job alone, GPU vs CPU pathWhole machine: best events/h, GPU vs CPU pathRange

Measured before the December 2026 improvements. Speed-up of the GPU over MUSIC's CPU path on the same machine. Hover a bar for the measured times and rates; the numbers are in the table below.

The numbers behind the chart, and why the two speed-ups differ (October 2026 and before)

|                            | 2 × RTX 3090, Threadripper 3960X (24 cores)                | GB10 (20 Arm cores, one integrated GPU)   | M3 Max (12 performance + 4 efficiency cores, Metal) |
| -------------------------- | ---------------------------------------------------------- | ----------------------------------------- | --------------------------------------------------- |
| code and setting           | current `cu124` image, Au+Au campaign setting (2026-10-23) | code of 2026-10-03 to 10-08               | code of 2026-09 to 10-10                            |
| one job alone, CPU path    | 60.9 s/event (59 events/h)                                 | 230 s/event                               | 302 s/event                                         |
| one job alone, GPU         | 11.3 s/event (319 events/h)                                | 32 s/event                                | 28 s/event                                          |
| **single-event speed-up**  | **5.4×**                                                   | **7.2×**                                  | **10.8×** (12.8× in a September test)               |
| CPU path, machine full     | 4 jobs × 12 threads: 62 events/h (1.05× one job)           | not measured; 1.0–1.1× assumed            | not measured; 1.05–1.25× assumed                    |
| GPU, machine full          | 10 jobs per GPU, MPS: 2,846 events/h (8.9× one job)        | 6 jobs, MPS: 205 events/h (1.74× one job) | 3 jobs: 284 events/h (1.69× one job)                |
| **whole-machine speed-up** | **~46×** (35× counting job startup and ramp-up)            | **~11–13×**                               | **~15–17×**                                         |

The whole-machine speed-up is the single-event speed-up times what concurrent jobs add on the GPU, divided by what they add on the CPU path. The two differ this much because:

- **One GPU job leaves the machine mostly idle.** On the 3090 box a job alone keeps the GPU 18 % busy and 4.4 of 48 threads. More jobs fill the spare GPU and cores: 20 jobs (10 per GPU) give 8.9× the rate of one.
- **One CPU-path job already fills the machine.** MUSIC's OpenMP loops keep 42 of 48 threads busy, so 4 jobs × 12 threads gain only 5 %.
- **The 3090 box gains most** because it has two GPUs and 24 fast cores, so 20 jobs fit. Its rate is now limited by the CPUs (22 of 24 cores busy, GPUs 62 % busy). The GB10 and the M3 Max each have one integrated GPU, which is ~85 % busy at 3–6 jobs; more jobs add nothing.

The GB10 and M3 Max numbers are older

Their CPU/GPU pairs come from the 2026-10-08 comparison (6 events, two per background, MUSIC's own grid); their concurrent-job gains from a setting with a new background every event and p̂T 50–70 GeV. Both predate the GPU-side speed-ups of 2026-10-11/12 (on the M3 Max a job alone got 43 % faster), while the CPU path gained only the late time step, so their speed-ups today are probably higher. One CPU-path and one GPU job with the current code (~15 minutes per machine) would settle them.

- **The CPU path is a fair reference.** It takes the late time step, but MUSIC_2 starts from τ0 instead of restarting from MUSIC_1's state, which is how a CPU production would run. Both paths gave the same p̂T values and droplet counts.
- **MUSIC alone** gains more than the whole event. Per time step: 9.1× on the 3090 (vs 48 threads), ~5.2–5.5× on the GB10 (vs 20 threads), 5.0× on the M3 Max (vs 12 threads). One O+O event (wall time, indicative): ~3.5×, ~5.5× and ~8×.

### Where an event's time goes

On a discrete GPU most of an event is host work, and the largest single piece was the CPU's freeze-out search. MUSIC's own timers for the two-stage job on the RTX 3090 box (2026-12-22, one job alone, summed over its background and 10 jet legs):

| RTX 3090, per job of 11 legs                         | before | with the step-kernel options | and both GPU options |
| ---------------------------------------------------- | ------ | ---------------------------- | -------------------- |
| all MUSIC steps                                      | 50.0 s | 39.5 s                       | 11.9 s               |
| the RK steps (kernels and the host work around them) | 17.5 s | 11.1 s                       | 6.7 s                |
| of that, the sources put on the grid                 | 5.3 s  | 4.8 s                        | 0.6 s                |
| the freeze-out surface                               | 32.1 s | 28.0 s                       | 4.7 s                |
| packing the stored frames                            | 0.3 s  | 0.3 s                        | 0.3 s                |

With everything on, the kernels take 5.4 s of the 11.9 s and all host–device copies together 0.4 s. On the GB10 the same job with everything on spends 16.8 of 20.4 s in the RK steps: there the GPU is the limit. The stage-by-stage breakdown of a whole event, with the writers and stage 2, is older:

Stages of an Au+Au event on the RTX 3090 box, October 2026

The stages of one Au+Au event at the campaign setting, for **one job alone on the 3090 box**, same image on both paths (measured 2026-10-23 and 10-25, before the December 2026 changes: the freeze-out surface and iSS below now take less; an updated breakdown is in progress). Stage 1 is the GPU job; stage 2 is iSS on the saved freeze-out surfaces, run later on CPU cores. Times are per event in a 15-event job, so the background's hydro counts one fifteenth.

| per event, one job alone                     | GPU, 3 threads (campaign) | GPU, 48 threads         | CPU path, 48 threads    |
| -------------------------------------------- | ------------------------- | ----------------------- | ----------------------- |
| jet-leg hydro (MUSIC_2)                      | 8.24 s                    | 5.14 s                  | 51.52 s                 |
| GPU kernels                                  | 2.07 s (GPU 25 % busy)    | 1.80 s (GPU 35 % busy)  | –                       |
| CPU work around them                         | 6.17 s (1.8 cores)        | 3.34 s (7.6 threads)    | 51.52 s (45.5 threads)  |
| background hydro (MUSIC_1 + copy), ⅟₁₅       | 1.00 s                    | 0.36 s                  | 3.78 s                  |
| Pythia + Matter + LBT + liquefier            | 0.13 s                    | 0.14 s                  | 0.13 s                  |
| pair file writer                             | 4.34 s                    | 4.36 s                  | 4.18 s                  |
| particlize file writer                       | 1.32 s                    | 1.27 s                  | 1.27 s                  |
| **stage 1**                                  | **15.0 s** (hydro 61 %)   | **11.3 s** (hydro 49 %) | **60.9 s** (hydro 91 %) |
| stage 2, one core: iSS (400 oversamples)     | 6.45 s                    | 6.45 s                  | 6.45 s                  |
| stage 2, one core: jet fragmentation + files | 0.86 s                    | 0.86 s                  | 0.86 s                  |
| **both stages**                              | **22.3 s**                | **18.6 s**              | **68.2 s**              |

Inside the jet leg's hydro (`MUSIC_PROFILE=1`, 3 threads): the RK steps, where the host waits for the kernels, take 1.96 s; putting the string and droplet source terms on the grid (CPU, OpenMP) 2.93 s; the freeze-out surface 2.64 s (Cornelius 1.93 s, on the CPU after a copy from the GPU); packing and copying the frames 0.35 s; init and other 0.36 s. (With `--surface-gpu`, since 2026-12, the surface takes about 0.2 s per event.)

- **The GPU computes for about 2 s of a 15 s event.** The rest of the hydro is CPU work around the kernels, which runs in parallel: 48 threads cut it from 6.2 to 3.3 s, while the GPU part stays at ~2 s.
- **Matter + LBT take 0.13 s per event, under 1 %,** including Pythia and the liquefier, the same on both paths.
- **The writers take 5.6 s on one core,** as long as the GPU-path hydro with 48 threads; the pair file alone 4.3 s (reading the frames, resampling, HDF5). `--particlize-only` skips it.
- **Counting stage 2 lowers the single-event speed-up from 5.4× to 3.7×** (18.6 s against 68.2 s), since iSS costs the same on both paths. Stage 2 usually runs on a CPU cluster (`slurm_hadronize.sh`), where 4–5 cores keep up with 2,160 events/h; on the 3090 box itself it would cost ~17 % of stage 1's rate (~38× instead of 46× over the CPU path, an estimate).

iSS in stage 1?

Today the hydro (GPU and CPU parts) is about half of a stage-1 event. iSS at 400 oversamples adds ~7.3 s on one core, about as long as the hydro, so moving it into stage 1 drops the hydro to 30–40 % of the event if the job still writes its files (22.3 s and 18.6 s per event above). It stays near half only without the writers (`--hadrons-only`, ~16.6 s and ~13.0 s) or with few oversamples (1–10 oversamples cost mostly a fixed ~2.6 s per surface). But `--hadrons-only` writes no pair file, so there is no hydro history for FNO training and no surfaces to sample again. On a full 3090 box, already CPU-limited, iSS in stage 1 costs ~17 % of the rate either way. These rows add measured stage times; they were not run as jobs.

### Other speed-ups that matter

A pair event once took ~184 s on the GB10. Much of the way to today's rates came from the CPU side, with bit-identical output:

- **MUSIC's host work:** the string source fill skips empty steps and bins strings by transverse reach (15.3 → 5.9 s per event); the jet source is prepared once per step and the liquefier evaluates only droplets that can deposit (pair event 184 → 60 s).
- **Parallel freeze-out surface:** the surface search runs η-slices in parallel with OpenMP, deterministic across thread counts (9.6 → 1.2 s per event); with [`--surface-gpu`](#the-freeze-out-surface-on-the-gpu-opt-in) it runs on the GPU (0.20–0.24 s per event).
- **The FNO route's SurfaceFinder** reads the stored evolution directly instead of looking every field up by name (2026-12, bit-identical): 1.02 → 0.47 s per event on the GB10, 1.43 → 0.40 s on the M3 Max (5 threads). With `run_fno_live.py --surface-gpu` its crossing test and Cornelius run on the GPU (MUSIC4GPU's `IsosurfaceGPU`, opt-in, float): 0.54 → 0.24 s on the GB10, 0.40 → 0.17 s on the M3 Max.
- **Viscous terms rebuilt from a stored history** (X-SCAPE `HistoryViscous`, on by default in the FNO route): on the CPU with OpenMP (1.9 s per surface on one thread, 0.6 s on five, M3 Max), opt-in on the GPU with `--viscous-gpu` (MUSIC4GPU's `HistoryViscousGPU`, float, 1e-6 of the CPU's): 0.08–0.13 s on the M3 Max, 0.07–0.14 s on the GB10 ([what it computes](https://glacier-hic.github.io/glacier/about/physics/#14-hadrons-from-a-stored-hydro-history)).
- **The FNO route's load** (T, P, s from the EoS and the copy into `bulk_info`) in one compiled pass, bit-identical: 0.78 → 0.24 s per event on the GB10, 0.88 → 0.16 s on the M3 Max; 4 FNO jobs on the GB10 1,519 → 1,706 events/h ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/#compared-with-music)).
- **MUSIC_2 restarts from MUSIC_1's state** at the step before the first droplet, instead of re-running the early evolution (two-stage job −19 % wall time, on by default).
- **iSS:** the per-surface fixed cost fell from ~16.5 s to ~4 s, and the sampling loop was repacked; `hadronize.py` on both legs at 500 oversamples now takes ~10.6 s on one core (8.8 s with `--correlated`), against ~58 s before. The δf coefficient table is parsed once per process instead of once per sampled surface (50–65 ms each time; no setting, bit-identical): a 2+1D jet event with `--bulk-oversample 5` 1.47 → 1.08 s (M3 Max), 1.43 → 1.16–1.22 s (GB10); 3D about 1 %. Since 2026-12 ([glacier-hic/iSS#2](https://github.com/glacier-hic/iSS/pull/2)): the yields per thermodynamic state of the surface (a MUSIC Au+Au surface has ~13,000 states for 1.2M cells, 99 % of them on the isotherm) and the sampling tables built in the same pass, the same hadrons bit for bit on the M3 Max and the GB10. iSS per surface at 40 samples: 2.85 → 1.15 s on one thread, 1.18 → 0.63 s on five (M3 Max); correlated sampling 0.80 → 0.39 s on five threads. Since [glacier-hic/iSS#3](https://github.com/glacier-hic/iSS/pull/3) (after 1.4.0): with correlated sampling about 78 % of iSS's time per surface does not depend on the number of samples. Its block yields are computed two species at a time in a 2-double vector, the cell blocks are found by counting instead of a sort, and the states are numbered on the job's threads: the same hadrons bit for bit, the sampling step per surface 26–32 % shorter (GB10, Pb+Pb at 3 threads 582 → 417 ms, Au+Au at 4 threads 369 → 264 ms; RTX 3090, Pb+Pb at 3 threads 1,027 → 760 ms).
- **The host between MUSIC's steps** (after 1.4.0, bit-identical, no setting): the GPU grid's buffers are kept between MUSIC runs instead of being freed and page-locked again for every leg (RTX 3090, Pb+Pb: MUSIC's set-up per jet event 0.52 → 0.24 s); the liquefier's grid source visits only the droplets that deposit at the query time, and a substep whose source fill wrote nothing runs as one without a source (source pre-pass 0.105 → 0.027 s per jet leg on the GB10); Matter, LBT and the liquefier read the medium through the stored records (a jet event on a reused medium 293 → 104 ms in the one-stage chain).
- **The framework's copy of a new background in blocks** (after 1.4.0): MUSIC gives the pages of each copied block back and the previous medium's buffer is freed first, so MUSIC's store and the copy are never both whole in memory, which was a job's peak: 5.67 → 4.78 GiB for a two-stage Au+Au job on the GB10.
- **The pair and particlize writers on the job's threads** (after 1.4.0): the stored frames are read and Blosc compresses on the job's threads (`BLOSC_NTHREADS`, set to `OMP_NUM_THREADS`, at most 8, when the environment has none): a two-stage job with both files 86.7 → 72.7 s on the GB10 (10 events).
- **HDF5 writers and memory:** Blosc-zstd compression and a background stored once for all its jet events take the pair file from 400 to 170 MB per event (15 jets per background); reading the legs one frame at a time and a slim copy of the hydro history for the jets took a job's memory from ~20 GB to ~6–7 GB.
- **Shared LBT tables** (`LBT_TABLE_CACHE`): one read-only copy of LBT's 0.66 GB of tables for all jobs on a machine.

The complete list, with what is and is not bit-identical: [OPTIMIZATION_CHANGES.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/OPTIMIZATION_CHANGES.md).

## What runs on the GPU

MUSIC4GPU is a **direct port of MUSIC 3.1**: the same equations and the same numerical scheme (KT flux, Newton reconstruction, second-order Israel–Stewart viscous evolution). It adds no new physics. Two back ends share the same compute kernels and host code, and are chosen when MUSIC is built:

| back end  | hardware                                                            | used by                                                                                                              |
| --------- | ------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **CUDA**  | NVIDIA GPUs, discrete (V100 … H100, RTX) and Grace-Blackwell (GB10) | the [production container](https://glacier-hic.github.io/glacier/install/container/index.md), source builds on Linux |
| **Metal** | Apple Silicon (M1 or later)                                         | the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md), source builds on macOS                  |

When a configuration is supported, the **whole per-cell hydro time step runs on the GPU**: ideal evolution and reconstruction, shear stress and bulk pressure, velocity gradients, temperature-dependent η/s and ζ/s, the regulator, and the integration of the hydro source terms. The X-SCAPE productions (zero net baryon density, 3+1D grid) fall entirely inside it. Configurations outside it fall back to the CPU path, correct but slower: baryon diffusion, vorticity terms, a finite-μB EOS or μB-dependent shear. Two more parts can run on the GPU when asked: the strings' source of the 3D chain and free streaming in the 2+1D chain ([opt-in kernels](#two-more-opt-in-kernels-the-strings-source-and-free-streaming)); so can MUSIC's freeze-out surface search ([opt-in](#the-freeze-out-surface-on-the-gpu-opt-in)).

Everything else in the event runs on the CPU, unless one of five options moves it to the GPU. The diagram shows the default two-stage chain, the 3+1D FNO as the alternative for the medium, and where each option acts:

```mermaid
%%{init: {"themeVariables": {"fontSize": "18px"}, "flowchart": {"nodeSpacing": 40, "rankSpacing": 45}}}%%
flowchart TB
  IC["3D MC-Glauber strings<br/>CPU"]
  SRC["the strings' source for the hydro<br/>CPU · <b>GPU with ‑‑string‑gpu</b>"]:::opt
  FS["2+1D chain instead: TRENTo, free streaming<br/>CPU · <b>GPU with ‑‑fs‑gpu</b>"]:::opt
  IC --> SRC
  H["Pythia hard process<br/>CPU"] --> E["Matter + LBT energy loss<br/>CPU"]

  subgraph MR["MUSIC route (default)"]
    direction TB
    M1["MUSIC_1: background hydro<br/><b>GPU</b>"]:::gpu
    L["CausalLiquefier: the droplets and<br/>their source on the hydro grid<br/>CPU (added to the step on the GPU)"]
    M2["MUSIC_2: jet leg with the droplets<br/><b>GPU</b>"]:::gpu
    S["freeze-out surfaces of both legs<br/>CPU, OpenMP<br/><b>GPU with ‑‑surface‑gpu</b>"]:::opt
    L --> M2
    M1 --> S
    M2 --> S
  end

  subgraph FR["FNO route (alternative): no jet leg"]
    direction TB
    ST["string stage: MUSIC to τ = 0.7 fm/c<br/><b>GPU</b>"]:::gpu
    F["3+1D FNO predicts the evolution<br/><b>GPU</b> (PyTorch, MLX)"]:::gpu
    SF["SurfaceFinder<br/>CPU · <b>GPU with ‑‑surface‑gpu</b>"]:::opt
    V["viscous terms on the surface<br/>CPU · <b>GPU with ‑‑viscous‑gpu</b>"]:::opt
    ST --> F --> SF --> V
  end

  SRC --> M1
  FS --> M1
  SRC --> ST
  M1 -. medium .-> E
  F -. medium .-> E
  E --> L
  S --> W["HDF5 writers<br/>CPU"]
  V --> W
  W --> P["iSS particlization, hadronization<br/>CPU (in the job or in stage 2)"]

  classDef gpu stroke:#2e7d32,stroke-width:3px;
  classDef opt stroke:#ef6c00,stroke-width:3px,stroke-dasharray:6 4;
```

Green frames are always on the GPU; dashed orange frames are on the CPU by default and on the GPU with the option named:

| option                      | moves to the GPU                                        | where                                                                                                            |
| --------------------------- | ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `--string-gpu`              | the 3D MC-Glauber strings' source for the hydro         | the MUSIC drivers, `run_fno_live.py` ([details](#two-more-opt-in-kernels-the-strings-source-and-free-streaming)) |
| `--surface-gpu`             | MUSIC's freeze-out surface search                       | the MUSIC drivers, 3+1D ([details](#the-freeze-out-surface-on-the-gpu-opt-in))                                   |
| `--fs-gpu`                  | free streaming of the 2+1D chain (TRENTo initial state) | `run_prod_jet_single.py` ([details](#two-more-opt-in-kernels-the-strings-source-and-free-streaming))             |
| `--surface-gpu` (FNO route) | the SurfaceFinder's search in the predicted evolution   | `run_fno_live.py` ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md))              |
| `--viscous-gpu` (FNO route) | πμν and Π rebuilt on the surface                        | `run_fno_live.py`, `hadronize_evolution.py`                                                                      |

`--active-region`, `--active-region-jet` and `--face-flux` put nothing new on the GPU; they make its hydro steps cheaper ([the active region](#the-active-region-opt-in), [less work per step](#less-work-per-step)).

**The jet source is the one piece of a hydro step still on the CPU.** The liquefier turns the shower's soft partons into droplets, and at every step that has droplets their causal diffusion kernel is evaluated on MUSIC's grid on the CPU (OpenMP, only the cells a droplet reaches); the GPU's step kernel then adds that source. It has no GPU version, unlike the strings' source. With everything else on the GPU it takes 0.12 s per jet leg on the GB10, 6 % of the step time, and about as much on an RTX 3090, where half of it is the upload of the source buffer.

- **On the CPU:** the initial state, Pythia, the jet energy loss (Matter, LBT), the liquefier's droplets (the source is evaluated on the CPU and integrated on the GPU), the freeze-out surface search (Cornelius; on the GPU with [`--surface-gpu`](#the-freeze-out-surface-on-the-gpu-opt-in)), the HDF5 output, and the whole second stage: iSS particlization and hadronization. Stage 2 needs no GPU at all, so it runs on CPU nodes.
- **The FNO route** replaces MUSIC's background evolution by the prediction of a trained 3+1D Fourier neural operator, which also runs on the GPU. It has no jet leg, so no wake ([3+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno3d/index.md)).
- **One GPU per MUSIC.** MUSIC uses the first GPU it sees, so a machine with several GPUs runs one campaign per GPU (each with its own `CUDA_VISIBLE_DEVICES`).
- **The CPU path is still there.** `MUSIC_FORCE_CPU=1` runs the double-precision CPU path of the same binary, for validation.

The GPU is no longer the bottleneck

After the speed-ups (measured in October 2026), an Au+Au jet event on an RTX 3090 needs about **2 GPU-seconds but about 35 host core-seconds** (24 core-seconds for a job alone); the GPU computes for about 2 s of a 15 s event ([where the time goes](#where-an-events-time-goes)). On a discrete GPU the host cores, not the GPU, set the rate. That is why the launch settings below are mostly about cores and threads, and why several jobs share one GPU.

### Precision choices

- **Single precision on the GPU.** The kernels compute in FP32 (CUDA builds with `--use_fast_math`); the CPU path computes in double precision. Apple GPUs have no FP64, so Metal stays FP32. An FP64 build option has been assessed but not built.
- **Vacuum cells at rest.** In FP32, dilute vacuum cells could reach large u⁰ and stall an evolution. MUSIC4GPU puts vacuum cells (e < 10⁻⁵ fm⁻⁴, u⁰ > 10) at rest and zeroes non-finite viscous fields with a warning; `MUSIC_ABORT_ON_NONFINITE=1` stops the run instead.
- **The reconstruction solvers stop at float resolution.** No switch; the change is at the level of float rounding.
- **A larger time step late in the evolution** (on by default in the production XMLs): Δτ = 0.02 → 0.05 fm/c from τ = 3 fm/c, with the stored frames and freeze-out checks kept every 0.1 fm/c, so the output format does not change. It roughly halves the MUSIC steps and changes the medium at the 10⁻³ level, below the GPU-vs-CPU difference. The wake field differs cell by cell by ~5 %, almost all at scales below ~1 fm; at hadron level no change is seen within ±2 %. Keep **one setting per campaign**; `--late-dtau 0` gives a constant step.
- **Conserving fluxes and the CPU's shear regulator** ([on by default](#the-conservation-fixes-on-by-default) since 2026-11-17): the background loses 0.4 % less energy, the wake changes by ~1 % per event.
- **Evolving only the region with matter** ([opt-in, off by default](#the-active-region-opt-in)): the vacuum around the fireball is kept frozen instead of being evolved. It changes the medium at the level of float rounding, and the wake energy by ~0.8 % per event (with the conservation fixes).
- **The jet leg's own active region** ([opt-in](#the-jet-legs-own-active-region-opt-in)): the jet leg of a two-stage job evolves only the cells near its freeze-out surface. The background, which is the medium the showers read, is not touched; the wake changes by less than 0.03 % per event.
- **The KT fluxes once per face** ([opt-in](#the-kt-fluxes-once-per-face-opt-in)): the same scheme, rounded differently (yields within 2 × 10⁻⁷).

### The conservation fixes (on by default)

Two rules of MUSIC4GPU's step did not conserve what they should. Both are fixed, and the fixes are **on by default since 2026-11-17** (X-SCAPE `<Hydro><MUSIC>`):

- **`<symmetric_flux_fallback>1`** (CPU and GPU). The flux through the face between two cells is computed by each of the two. Where the half-cell state could not be reconstructed, each cell used its own state instead, so the two fluxes could differ and energy and charges were lost or gained at that face. Now both cells use the same flux.
- **`<quest_revert_as_cpu>1`** (GPU). In fast, dilute cells the shear-stress invariant can come out negative in single precision. The GPU then left the shear stress unregulated; now it sets it to zero, as the CPU does.

**What changes** (0–10 % Au+Au, 8 backgrounds, 32 jet events, against the old rules):

| quantity                                                                        | old rules                    | fixes (default)                                         |
| ------------------------------------------------------------------------------- | ---------------------------- | ------------------------------------------------------- |
| background fluid energy lost by τ = 8 fm/c (cells above 10⁻⁴ GeV/fm³)           | 1.3–1.9 %                    | 0.9–1.5 %                                               |
| wake energy / deposited energy                                                  | 1.022 ± 0.003                | 1.024 ± 0.003                                           |
| wake energy, per event                                                          |                              | changes by 0.9 % (median), 2.9 % at the 90th percentile |
| [active region](#the-active-region-opt-in) vs whole grid, wake energy per event | 1.2 % (median), 5.7 % (90th) | 0.84 % (median), 2.0 % (90th)                           |
| time per job                                                                    |                              | unchanged                                               |

With SMASH sources on a Cartesian grid the old rule lost about 10 % of the energy and baryon number. **Older campaigns** used the old rules: continue them with `--no-hydro-fixes` (all three production drivers), and don't mix the two in one data set. Every job's `.json` records the setting (`"hydro"`). **Metal** (M3 Max) has the fixes too and gives the same picture: with both 0 the output is byte-identical to the old code, and the backgrounds keep 0.33–0.43 % more energy by τ = 8 fm/c. The GB10 and M3 Max results side by side: [MUSIC4GPU `README_CUDA.md`, Phase 9](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/README_CUDA.md#phase-9--two-conservation-fixes-on-by-default-2026-11-17).

### The active region (opt-in)

Much of MUSIC's grid is vacuum: in 0–10 % Au+Au only about a third of the cells ever hold matter above 10⁻⁵ GeV/fm³. With `--active-region 1e-5` (all three production drivers; in the XML `<Hydro><MUSIC><active_region_eps>1e-5</active_region_eps>`) the GPU kernels evolve only the blocks of 8 × 8 × 4 cells within 3 cells of matter or of a jet source; the others stay frozen. The region is rebuilt every 0.1 fm/c.

- **Off by default.** Not set, or 0, evolves the whole grid exactly as before. With the region forced to the whole grid the output is bit-identical to off, so the mechanism itself changes nothing; only the frozen vacuum does.
- **CUDA and Metal.** On an M3 Max the region forced to the whole grid is bit-identical to off too, 54–58 % of the Au+Au blocks are active and a job alone is 8 % shorter; the wake energy per event changes by 0.6 % (median, 2.8 % at the 90th) with the fixes on. The numbers below are the GB10's. The CPU path evolves the whole grid.
- **It needs the matching X-SCAPE.** The drivers refuse `--active-region` when the main XML has no `<active_region_eps>`.

**Gain** (GPU kernel time per job, GB10):

|                                               | whole grid | active region | factor |
| --------------------------------------------- | ---------- | ------------- | ------ |
| Au+Au 0–10 %, late time step (the default)    | 8.73 s     | 6.00 s        | ×0.69  |
| Au+Au 0–10 %, constant step (`--late-dtau 0`) | 17.03 s    | 12.59 s       | ×0.74  |
| O+O (grid ±10.5 fm)                           | 7.20 s     | 3.40 s        | ×0.47  |

- **The two time-step modes.** The active region makes each step cheaper, the late step makes fewer steps, so the two multiply: both together bring Au+Au to ×0.35 of the whole-grid, constant-step GPU time.
- **Why it gains less with a constant step.** The share of the grid with matter grows as the fireball expands (Au+Au: 40 % of the blocks before τ = 3 fm/c, 66 % after). Most constant steps are late, dense ones, so the active region saves more GPU time there (4.4 s against 2.7 s per 2-event job) but a smaller fraction.
- **Smaller systems gain most:** in O+O only ~30 % of the blocks are active.
- **It pays where the GPU is the limit.** A job alone is partly bound by the host CPU and gains less (Au+Au −11 % per MUSIC step, O+O −19 % per job). On a GPU shared by several jobs the kernel time is what counts.

**What changes** (against off, same seeds, 32 Au+Au jet events):

| quantity                                           | active region vs whole grid                                                                           |
| -------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| backgrounds, energy-weighted                       | Δe                                                                                                    |
| freeze-out surfaces                                | within 8 elements per leg                                                                             |
| jet showers                                        | identical in all 32 events                                                                            |
| wake field δe, cell by cell                        | 0.2 % (median), at most 1.1 %                                                                         |
| wake energy, with the conservation fixes (default) | unbiased (+0.003 ± 0.002 of the deposit), 0.84 % per event (median), 2.0 % at the 90th percentile     |
| wake energy, old rules (`--no-hydro-fixes`)        | unbiased (+0.0001 ± 0.005), 1.2 % per event (median), 5.7 % at the 90th percentile                    |
| MUSIC_2 restart                                    | unchanged: a checkpoint rebuilds the region, so the jet leg evolves the same blocks as its background |

With the conservation fixes the per-event wake scatter is about that of the late time step (~0.8 %) and of the fixes themselves; with the old rules it was larger, from the dilute outer shell. The hot part of the wake agrees. **Hadron-level checks are still to be done**, so the active region is not used in the production presets. If you use it, keep **one setting per campaign**: the job XML records it. Every MUSIC run logs the share of active blocks ([Checking a run](https://glacier-hic.github.io/glacier/run/clusters/#checking-a-run)). Details: [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md#the-gpu-active-region-opt-in-off-by-default).

### Less work per step

With the solvers stopping at float resolution, most of MUSIC's step kernels are no longer limited by arithmetic but by memory traffic: on the GB10, which shares its memory with the host, every step kernel but one runs at the machine's memory rate. About 200 floats per cell and substep crossed the memory interface, of which 45 are the state. Three changes cut the work, each measured in the two-stage Au+Au job of [GPU speed-up](#gpu-speed-up) (0–10 %, `AuAu_JS_tune_AA22_3d.xml`, MUSIC grid 87 × 87 × 60, one background per 10 jet events, p̂T 30–40 GeV, hadrons made in the job):

|                                                                     | GPU kernel time per jet event | 5 jobs sharing the GB10 | output                                             |
| ------------------------------------------------------------------- | ----------------------------- | ----------------------- | -------------------------------------------------- |
| before                                                              | 2.41 s                        | 1,190 events/h          |                                                    |
| the viscous update as one kernel (**on by default** with nvcc 13.0) | 2.01 s                        | 1,370                   | the same, bit for bit                              |
| + the jet leg's own active region (`--active-region-jet 0.1`)       | 1.17 s                        | 2,190                   | the same showers; the wake within 0.03 % per event |
| + the KT fluxes once per face (`--face-flux`)                       | 1.04 s                        | 2,620                   | float rounding (yields within 2 × 10⁻⁷)            |

The output column was checked in Au+Au 0–10 % (this job; the jet leg's region also on an M3 Max's 100 × 100 × 60 grid at p̂T 50–70 GeV). For the one kernel, which is on by default, the regression gate's short productions also give the files of the build before bit for bit in O+O, Pb+Pb Z+jet and the 2+1D chain (GB10). The two options were not run in Pb+Pb, O+O or other centralities: the fluxes once per face are the same scheme rounded differently, so only rounding can differ there; the jet leg's region is an approximation, so compare it with the whole grid on a few backgrounds before a production in another system uses it.

The events/h count the events finished while all five jobs were running (`-j 5 --mps`, `OMP_NUM_THREADS=4`, `--hadrons-only`). With all three the GPU is busy 80 % of the time instead of 95 %, so the host CPU is the limit again, and more jobs per GPU pay: six jobs with 3 threads each make 2,690 events/h, eight with 2 threads 2,890 (GPU 87 % busy). `--string-gpu` and `--surface-gpu` on top of the three still do not pay when jobs share the GPU: they put the string fill and the surface search back on it (91–95 % busy), for 2,740 events/h with five jobs and 2,780 with eight, within the noise of the runs without them.

One job alone gains less, because the host's work between the hydro steps stays: a jet event on a reused background, its hadronization included, takes 5.1 s before, 4.4 s with the one-kernel viscous update and 3.5 s with all three. That is where `--string-gpu` and `--surface-gpu` belong: with them a jet event's hydro and surfaces take 2.8 instead of 3.8 s, and the first event of a background 7.8 instead of 12.8 s (surfaces to a particlize file). In the one-stage chain (a new medium for every jet event) the first and the third change apply: [compared with the FNO route](https://glacier-hic.github.io/glacier/contribs/fno3d/#with-music4gpus-december-2026-step-kernels).

**On a discrete GPU the host is the limit, and the GPU surface search is the large gain.** Measured on an RTX 3090 (Threadripper 3960X, nvcc 12.9, 2026-12-22, the same job):

| RTX 3090, one job alone                      | GPU kernel time per jet event | s per jet event (with hadronization) |
| -------------------------------------------- | ----------------------------- | ------------------------------------ |
| before the changes                           | 1.15 s                        | 5.6                                  |
| one viscous kernel (forced there, see above) | 1.07 s                        | 5.5                                  |
| + `--active-region-jet 0.1`                  | 0.64 s                        | 4.8                                  |
| + `--face-flux`                              | 0.56 s                        | 4.6                                  |
| + `--string-gpu --surface-gpu`               | 0.60 s                        | 2.8                                  |

The kernels need half the GPU time of the GB10's and the three changes cut it by the same factors, but the job hardly notices: on that box the CPU's freeze-out search is 64 % of the step time (32 of 50 s per job), so `--surface-gpu` is what shortens an event there, and the first event of a background goes from 17.1 to 6.4 s with `--string-gpu` as well. All host–device copies together are 3 % of the step time, so PCIe is not the limit.

**On a Mac only the jet leg's active region pays.** Checked on an M3 Max (Metal, 2026-12-22):

- the jet leg's region works as on CUDA: 31–33 % of the blocks on the 100 × 100 × 60 grid, the backgrounds and showers bit-identical, the wake within 0.008 % per event, a 6-event job 26.8 instead of 33.0 s;
- the one-kernel viscous update and the fluxes once per face were ported to Metal and give the same physics at rounding level, but neither is faster on Apple's GPU (the face kernel is 17 % slower per step). A Mac build therefore runs the four viscous kernels and the fluxes per cell as before: leave `--face-flux` off there;
- with one job on the Mac the older GPU options add to it: a 3-event job takes 15.8 s on the whole grid, 12.9 s with the jet leg's region, 10.9 s with `--surface-gpu` and 10.2 s with `--string-gpu` as well (every further jet on a background 2.2 instead of 3.6 s; the wake within 0.004 % per event against the whole grid);
- several jobs on the M3 Max (`--hadrons-only`, the default XML with p̂T 50–70 GeV, 10 jets per background, 3 jobs with 5 threads): about 1,050 jet events/h without options and 2,250–2,300 with the jet leg's region and both GPU options (915 and 1,710–1,740 with the start-up of these 10-event jobs). Five jobs with 3 threads are no faster within the scatter. A laptop throttles under sustained load: the same setting lost a third between a cool and a warm run, and repeats differ by up to 13 %.

The same job on both machines, one job alone (`run_prod_jet.py` with its default XML, 100 × 100 × 60, three events on one background, both surfaces to a particlize file):

|                                | GB10: the 3 events | GB10: each further jet | M3 Max: the 3-event job | M3 Max: each further jet |
| ------------------------------ | ------------------ | ---------------------- | ----------------------- | ------------------------ |
| before the changes, whole grid | 26.4 s             | 5.6 s                  | 15.8 s                  | 3.6 s                    |
| one viscous kernel (GB10 only) | 25.2 s             | 5.4 s                  | –                       | –                        |
| + `--active-region-jet 0.1`    | 20.8 s             | 4.0 s                  | 12.9 s                  | –                        |
| + `--surface-gpu`              | 17.3 s             | 3.1 s                  | 10.9 s                  | –                        |
| + `--string-gpu`               | 16.0 s             | 3.2 s                  | 10.2 s                  | 2.2 s                    |
| + `--face-flux` (GB10 only)    | 15.2 s             | 3.1 s                  | –                       | –                        |

One job alone, the M3 Max is about 1.5 times faster per jet event than the GB10, and the options take the same share off on both (a further jet −40 to −45 %). The jet legs evolve 34 % of their blocks on the GB10 and 31–33 % on the Mac. The GB10's side is the sum of the events' times; whether the Mac's job totals include the start-up is not recorded. The GB10 makes up for it with more jobs at once on its 20 cores.

#### The viscous update as one kernel (on by default)

θ, aμ, σμν, the advection of Wμν and Π and their relaxation were four kernels with five buffers between them (21 floats per cell written and read back). `gpu_viscous_fused` does the four in one, with the intermediate values in registers: that part takes 978 instead of 1,689 µs per substep (−42 %), the GPU time per jet event falls by 17 %.

- **The same result, bit for bit**: the job's hadron files and both legs' freeze-out surfaces (12.5 M cells) are identical to the build before.
- **A build tests itself.** Whether the two paths round alike depends on the compiler, so every process compares them on the GPU in its first 32 substeps and in every 512th after them. A build in which they differ goes on with the four kernels and says so.
- **Only nvcc 13.0 gives the same bits so far.** The GB10's source build (nvcc 13.0.88) passes the test. A build with nvcc 12.9 on an RTX 3090 box does not (about 3 floats in 10,000 differ per substep), and neither do the three production images of 1.4.0: `cu130` is built with nvcc 13.2 (about 500 floats differ per substep on the 87 × 87 × 60 grid; checked on the GB10), `cu126` with 12.6 (checked on the GB10) and `cu124` with 12.4. Such a build keeps the four kernels, with the results it always had, and gains nothing by default. `MUSIC_VISCOUS_FUSED=1` turns the fused kernel on there as a campaign choice at rounding level (on the 3090: at most 6 of 1.14 M surface cells per event, that part of a step −27 %).
- **Forced in the `cu130` image, it agrees with the four kernels in float precision.** One background and 10 jet events on the GB10, `MUSIC_VISCOUS_FUSED=1` against `=0` in the image: the same showers; the surfaces within 5 × 10⁻⁶ in cells; pion yields within 1.2 × 10⁻⁷, ⟨pT⟩ within 4 × 10⁻⁷, v₂ within 6 × 10⁻⁶; the wake within 0.002 % per event (rms 0.0007 %). A jet event of one job alone takes 4.06 instead of 4.33 s. In a container: `docker run -e MUSIC_VISCOUS_FUSED=1` or `apptainer exec --env MUSIC_VISCOUS_FUSED=1`. It is an environment variable, so neither the job's `.json` nor `campaign.env` records it: note it with the campaign, and use one setting for all its jobs.
- `MUSIC_VISCOUS_FUSED=0` runs the four kernels, `=check` compares every substep and prints the number of floats that differ (0 expected).

#### The jet leg's own active region (opt-in)

The two legs of a two-stage job need different things from MUSIC. The background's evolution is the medium of the jet: the showers and the liquefier read its temperature and flow velocity wherever a parton is, also outside the freeze-out surface. Of the jet leg's evolution only the freeze-out surface is used, when the job does not store the evolution itself. So the jet leg can leave out every cell that cannot reach its surface, which is far more than the vacuum the [active region](#the-active-region-opt-in) skips.

`run_prod_jet.py --active-region-jet 0.1` (with `--hadrons-only` or `--particlize-only`) gives MUSIC_2 a region of its own: the blocks within 4 cells of a cell with e > 0.1 GeV/fm³, 0.41 of the freeze-out energy density. MUSIC_2 still starts from MUSIC_1's checkpoint, and MUSIC_1 evolves the whole grid as before.

| 6 backgrounds, 60 jet events, against the whole grid | `--active-region-jet 0.1`               |
| ---------------------------------------------------- | --------------------------------------- |
| blocks the jet legs evolve                           | 46 % (42–50 % per jet leg)              |
| backgrounds, showers                                 | identical (not touched)                 |
| jet-leg surfaces: cells, pion yield, ⟨pT⟩            | within 1.6 × 10⁻⁵, 4 × 10⁻⁶, 1.3 × 10⁻⁵ |
| wake (jet leg − background, pion dN/dy), per event   | rms 0.007 %, at most 0.03 %             |
| wake summed over the events                          | −0.002 %                                |

These numbers come from a smooth Cooper–Frye integral over the surfaces, so they carry no sampling noise.

- **Why not a higher threshold.** A frozen cell keeps its energy density while its evolved neighbours dilute, so the region is surrounded by cells that stay just below the threshold. A droplet deposited late in such cells can lift them above freeze-out: at 0.2 GeV/fm³ one event in 30 gained 132 surface cells and 1.3 % of wake. At 0.1 no event of 60 moves by more than 0.03 %. `--active-region-jet EPS,HALO` sets other values; MUSIC refuses a threshold at or above the freeze-out energy density (a warning, and the whole grid).
- **Not for pair files.** Outside its region the jet leg's stored evolution is frozen, so the wake field ejet − ebg would be wrong in the dilute part. The driver refuses the option without `--hadrons-only` or `--particlize-only`.
- **With `--active-region` for the background too**, the background's region has to contain the jet leg's (a threshold not above, a halo not below), or MUSIC_2 cannot start from the checkpoint; the driver checks this. The background's default halo is 3, so use `--active-region-jet 0.1,3`, or give the background halo 4 as well (`--xml-set "Hydro[1]/MUSIC/active_region_halo=4"`). On the M3 Max `--active-region 1e-5` with halo 4 plus the jet leg's region was the fastest of the three (a 3-event job 12.4 s, against 12.9 s with the jet leg's region alone and 15.8 s on the whole grid).
- One setting per campaign; the job's `.json` records it (`"hydro"`: `active_region_jet`).

#### The KT fluxes once per face (opt-in)

The ideal step computed the flux through every face twice, once in each of the two cells that share it. With the conserving flux rule (the [conservation fixes](#the-conservation-fixes-on-by-default)) both cells compute the same flux, so `--face-flux` (`<kt_face_flux>1`) computes each face once, per block of 8 × 8 × 4 cells: 3.5 faces per cell instead of 6. The ideal step takes 1,145 instead of 1,696 µs per substep (−32 %), the GPU time per jet event falls by another 16 %.

Not bit-identical: the same scheme, rounded differently by the compiler, and the flux out of a cell is now exactly the flux into its neighbour. Against the fluxes per cell (6 backgrounds, 60 jet events): the same showers; surfaces within 10 of 1.1 M cells; pion yield and ⟨pT⟩ within 2 × 10⁻⁷, v₂ within 2 × 10⁻⁵; the wake within 0.006 % per event. That is the level of the solver stop. It needs the conservation fixes (not `--no-hydro-fixes`), and one setting per campaign. `run_prod_jet.py` and `run_prod_jet_single.py` take the option. It is for 3+1D grids: on a 2+1D grid a face has nothing to share and the kernel is slower, so MUSIC keeps the fluxes per cell there and says so in the log.

### Two more opt-in kernels: the strings' source and free streaming

MUSIC4GPU has two more kernels, each off by default and switched on per job. Both leave the physics as it is (the CPU code computes the same quantities in double precision).

**The strings' source on the GPU** (3D chain: 3dMCGlauber strings). Before every step MUSIC fills the energy and momentum source of the strings on the CPU, a sum over every string segment and remnant for every cell; with the strings flattened into arrays, one GPU thread per cell does it instead.

| setting                              | where                                                                            | what                                                                                         |
| ------------------------------------ | -------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `<Hydro><MUSIC><string_source_gpu>1` | XML                                                                              | the fill on the GPU; 0 (default) the CPU fill                                                |
| `--string-gpu`                       | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` | the same for a job (refused when the main XML has no `<string_source_gpu>`)                  |
| `MUSIC_STRING_GPU_CHECK=1`           | environment                                                                      | every fill also on the CPU, the largest difference printed at the end (for validation; slow) |

- **Only without net baryon density and pre-flow** (`Include_Rhob` 0, `stringPreEqFlowFactor` 0, the productions' settings); otherwise MUSIC keeps the CPU fill and says why. Jet sources are added on top as before.
- **Accuracy:** the GPU source differs from the CPU's by 1.7 × 10⁻⁶ of its maximum (Metal and CUDA, single against double precision); hadrons, freeze-out surface and dN/dη the same within errors (GB10: 1,181,243 against 1,181,227 surface cells, dN/dη 708.2 against 708.0).
- **Speed:** the fill takes 3.3 s → 0.04 s per 3D medium (M3 Max); 353 ms → 4 ms per call (GB10). Au+Au events per hour **+41 / +33 / +17 %** at 1 / 3 / 6 jobs on an M3 Max, +27 / +10 / +4 % on the GB10 (CUDA MPS), where the CPU fill was already fast and the jobs are GPU-bound.

**Free streaming on the GPU** (2+1D chain: TRENTo + free streaming + 2+1D MUSIC, X-SCAPE built with `USE_FREESTREAM`). freestream-milne streams the initial energy density along `dim_phip` directions and builds the stress tensor at every time step; that part runs on the GPU, the Landau matching (an eigenvalue problem per cell) on the CPU.

| setting                                      | where                    | what                                                                                                                                                                    |
| -------------------------------------------- | ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<Preequilibrium><FreestreamMilne><gpu>1`    | XML                      | streaming and stress tensor on the GPU (Metal or CUDA); 0 (default) everything on the CPU                                                                               |
| `<dim_phip>N`                                | XML                      | directions of the angular integral; 0 (default): the input file's 500. `config/AuAu_SIMS_2d_AA22.xml` uses 100 (the same hadrons within errors, 5 × cheaper on the CPU) |
| `<ntau>N`                                    | XML                      | time steps of free streaming; its frames are also the spacing of the stored pre-equilibrium history                                                                     |
| `<verbose>1`                                 | XML                      | freestream-milne's own terminal output (parameters, energies, timings); 0 (default) quiet                                                                               |
| `--fs-gpu`, `--fs-dim-phip N`, `--fs-ntau N` | `run_prod_jet_single.py` | the same for a job                                                                                                                                                      |
| `FS_BACKEND_CHECK=1`                         | environment              | the GPU result compared with the CPU's at every step (for validation)                                                                                                   |

- **Accuracy:** 4 × 10⁻⁷ of the maximum Tττ against the CPU (Metal and CUDA); charged dN/dη the same within +0.03 ± 0.03 %.
- **Speed:** 0.19 → 0.06 s per medium on an M3 Max (3 threads), 0.36 → 0.16 s on the GB10. With 20 jets per medium it adds 3–5 % to a 2D job's rate with idle cores and 17 % at 10 jobs at once, where the CPU version slows down.

### The freeze-out surface on the GPU (opt-in)

Every 0.1 fm/c MUSIC looks for the cubes between the last checked step and the current one that the freeze-out surface crosses, runs Cornelius on them and interpolates the fields at the surface elements. With the GPU surface this runs on the GPU, next to the evolution it already holds there: the same cubes (the crossing test is exact), Cornelius and the interpolation in single precision. Details: MUSIC4GPU's [FreezeoutGPU.md](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/docs/FreezeoutGPU.md).

| setting                                   | where                                                                            | what                                                                                                           |
| ----------------------------------------- | -------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `<Hydro><MUSIC><freeze_out_surface_gpu>1` | XML                                                                              | the surface found on the GPU; 0 (default) the CPU search, bit for bit as before                                |
| `--surface-gpu`                           | `run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_oo_isr.py` | the same for a job (refused when the main XML has no `<freeze_out_surface_gpu>`); the job's `.json` records it |
| `MUSIC_FREEZEOUT_GPU_CHECK=1`             | environment                                                                      | every check also on the CPU, the differences printed at the end (for validation; slow)                         |

- **Only for one freeze-out energy density, without charges** (`Include_Rhob` 0), without the vorticity output, with the surface in memory and in 3+1D, the productions' settings; otherwise MUSIC keeps the CPU search and says why.
- **Accuracy:** 100 Au+Au 0–10 % events (10,150 checks, M3 Max): the same number of surface cells as the CPU search in every check, the energy through the surface within 2.3 × 10⁻⁷, bulk dN/dy, ⟨pT⟩, spectra, v₂{2} and v₃{2} within 1σ. The same cell counts with CUDA on the GB10, where the output is the same at 1 and 5 threads. Not bit-identical with the CPU's surface: use one setting for all jobs of a campaign.
- **Speed, one job:** the surface takes 0.20–0.24 s per event at any thread count, against 1.05 s (M3 Max) and 1.06–1.16 s (GB10) on the CPU at 5 threads, 3.1 s at 1 thread. One Au+Au jet job on the GB10 (p̂T 30–40, 10 iSS samples, 5 threads): **4.88 → 4.00 s** per event.
- **Less host time per check** (December 2026): every MUSIC run used to grow a new 140 MB surface vector, which was most of the GPU search's time on an RTX 3090 (4.6 s per job of 11 legs for 0.57 s of kernels). The vector's storage is now kept between runs, with the same surface cell for cell: 0.37 → 0.26 s per leg on the GB10, the hydro part of a jet event 2.11 → 1.96 s with everything on the GPU.
- **Speed, jobs sharing a GPU:** 4 jobs side by side on the GB10 made the same events per hour with either surface (CPU 1,323 / 1,290, GPU 1,206 / 1,337, two sets each; the GPU 84–92 % busy). With several jobs per GPU the GPU is the shared resource, and a job's CPU surface runs while the other jobs use the GPU.

**When to turn the GPU options on.** `--string-gpu` and `--surface-gpu` move work from the CPU cores to the GPU, so they help where the host is the limit and not where the GPU is ([the rule and the numbers](#one-job-alone)):

- **Several jobs share a GPU that is already full** (the GB10 at 4–8 jobs, 80–95 % busy): keep both off.
- **One job per GPU, a discrete GPU with capacity to spare, few or slow CPU cores per GPU, a Mac, single-event tests:** turn both on.

## How close is the GPU to CPU MUSIC?

**Method.** The same Au+Au 0–10 % jet job (6 jet events on 3 backgrounds, PythiaGun p̂T 50–70 GeV, Matter + LBT + liquefier) was run twice with identical options, once on the GPU and once with `MUSIC_FORCE_CPU=1`. Only MUSIC's arithmetic differs. The comparison goes cell by cell through the hydro fields, then the freeze-out surfaces, then hadrons: iSS was run on both paths' surfaces with the same seeds and correlated sampling, so the hadrons are identical wherever the surfaces agree and the difference is measured with little noise. It was done with CUDA on a GB10 and repeated with Metal on an M3 Max.

**Result.** The two paths agree to about 0.2–0.3 %, with identical freeze-out times. The small remaining difference is systematic, and the same with CUDA and Metal:

| quantity                                               | GPU vs CPU                     |
| ------------------------------------------------------ | ------------------------------ |
| freeze-out times (all 9 MUSIC runs)                    | identical                      |
| energy density above freeze-out, energy-weighted       | Δe                             |
| temperature                                            | ΔT                             |
| energy above freeze-out / in the dilute fluid below it | −0.3 % / +0.4 %                |
| freeze-out volume                                      | −0.19 %                        |
| charged hadrons                                        | **−0.20 ± 0.02 %**             |
| ⟨pT⟩, v₂, v₃, momentum anisotropy                      | equal within errors            |
| jet wake (events with the same showers)                | fields 0.1–1 %, integrals ~1 % |

**What it means.**

- **Within one campaign the difference is negligible**: far below model and tuning uncertainties.
- **Between paths it is a normalization offset** that does not average out (it has the same sign in every event). Keep a campaign, and an FNO training set, on one path; don't mix in CPU-fallback jobs; and name the path when you compare with CPU or published MUSIC results.
- **Single events can differ in their jets.** A 3×10⁻⁴ change in the temperature is enough to send Matter and LBT down another random sequence, so the same seed may give a different shower. Compare the two paths statistically.
- **Limits:** 6 events, one centrality, one p̂T window. A large campaign compared with the CPU build has not been done.

Full details: [MUSIC_CPU_vs_GPU.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/MUSIC_CPU_vs_GPU.md). The physics of the productions themselves is on [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md).

## Recommended launch settings

None of these settings changes the output; they only change how fast a campaign runs. They are **not built into the scripts**, because the best values depend on the machine's balance of cores, GPU and memory. These are the measured best values:

| setting                         | 2 × RTX 3090 (per GPU, Docker) | GB10                                  | M3 Max (Metal)                    | SLURM cluster (`slurm_prod_array.sh`)               |
| ------------------------------- | ------------------------------ | ------------------------------------- | --------------------------------- | --------------------------------------------------- |
| jobs at once (`run_jobs.sh -j`) | Au+Au 10, O+O 8                | Au+Au 4, O+O 8                        | Au+Au 3                           | `P=10` (default; see the per-GPU table)             |
| `OMP_NUM_THREADS`               | 3                              | Au+Au 5, O+O 2                        | 5                                 | `cpus-per-task / P`, at least 2 (set by the script) |
| `OMP_WAIT_POLICY`               | `passive`                      | `passive` (no measurable effect here) | `passive`, with `KMP_BLOCKTIME=0` | `passive` (set by the script)                       |
| `MUSIC_CUDA_SYNC`               | `block`                        | `block`; `poll` for one job per GPU   | – (CUDA only)                     | `block` (default)                                   |
| CUDA MPS (`--mps`)              | yes, one daemon per container  | yes, natively (not in a container)    | – (CUDA only)                     | off (`USE_MPS=0`), never tried on a cluster         |
| `LBT_TABLE_CACHE`               | yes (Au+Au)                    | optional (−0.6 GB per job)            | yes                               | yes (Au+Au, default path)                           |
| `--stagger`                     | 12 s (Au+Au)                   | –                                     | no gain                           | 12 s (Au+Au, default)                               |

**What each setting does:**

- **Jobs per GPU.** One job alone leaves the GPU idle much of the time, so several jobs share it. Size the number by the cores (~2–3 per job) and host memory (plan ~7 GB per Au+Au job, 5 GB with `--particlize-only`; ~1.5–2 GB per O+O job). If a node gives fewer cores per GPU, lower `-j`, not the threads per job.
- **`OMP_NUM_THREADS` ≈ cores / jobs.** By default every job starts one OpenMP thread per core, and several jobs then oversubscribe the cores. On the M3 Max, `-j 3` with default threads gave only 1.1× one job; with the cores split, 1.6×. **For one job alone, leave it unset**: on the GB10, fewer threads made a single job 24 % slower.
- **`OMP_WAIT_POLICY=passive`:** idle OpenMP threads sleep instead of spinning and stealing cores from the other jobs.
- **`MUSIC_CUDA_SYNC=block`:** the host thread sleeps while it waits for the GPU instead of spinning, ~30 % less CPU per event at the same throughput. The job log says `[MUSIC-GPU] host sync: block`.
- **`MUSIC_CUDA_SYNC=poll`** (after 1.4.0): the host asks the GPU every 50 µs whether a substep is done. On the GB10 the blocking wait returns 0.3–1.3 ms after the GPU has finished, on every substep; with `poll` a jet event of one job alone takes 2.87 s instead of 3.44 s, at the CPU time of `block`. Use it for **one job per GPU on a GB10**. On an RTX 3090 the blocking wait returns after 41 µs, and with several jobs sharing the GPU the wait is not the limit: keep `block` there.
- **CUDA MPS** lets the kernels of several jobs run side by side instead of taking turns: +5–7 % on the 3090s, +12.5 % on the GB10 at 4 jobs. Try without it first; if the GPU is under ~60 % busy it won't help. The MPS daemon does not start inside a container on the GB10, and two daemons in one container hang the second GPU's jobs: use one container per GPU.
- **`LBT_TABLE_CACHE=FILE`:** all jobs map one read-only copy of LBT's tables: −0.6 GB and 6–11 s of start-up per Au+Au job (on the M3 Max, start-up 14.5 → 3.0 s). Put the file on local disk, one file per LBT-tables version, not in the container's `/dev/shm`. O+O runs no LBT.
- **`run_jobs.sh --stagger S`:** the first jobs start S seconds apart so that their memory peaks don't coincide (−11 GB at 20 jobs on the 3090 box).
- **`OPENBLAS_NUM_THREADS=1`** is set by the drivers; more threads don't help.

**NVIDIA GPU, ~12 cores per GPU:**

One RTX 3090-class GPU, Au+Au campaign setting (one `run_jobs.sh` per GPU):

```bash
mkdir -p /scratch/lbt_cache
OMP_NUM_THREADS=3 MUSIC_CUDA_SYNC=block LBT_TABLE_CACHE=/scratch/lbt_cache/lbt_tables_v1.bin \
  ./run_jobs.sh -j 10 --mps --stagger 12 60 45 0 out_c --pthat-bins 10-20,20-30,30-40 \
  --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
# from any folder: glacier-run-jobs --driver jet-wake with the same arguments
```

With Docker on two GPUs, `tools/launch_2gpu.sh` (Au+Au) and `tools/launch_2gpu_oo.sh` (O+O) start one container and one MPS daemon per GPU, with the settings above as their defaults (Au+Au: 10 jobs and 3 threads per GPU, the LBT cache, `--stagger 12`).

**GB10:**

```bash
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive MUSIC_CUDA_SYNC=block \
  ./run_jobs.sh -j 4 --mps 20 25 0
# from any folder: glacier-run-jobs --driver jet-wake -j 4 --mps 20 25 0
```

For O+O: `OMP_NUM_THREADS=2` and `-j 8 --mps`.

With `--hadrons-only --active-region-jet 0.1 --face-flux` the GPU is no longer the limit for Au+Au, and more jobs with fewer threads pay: `OMP_NUM_THREADS=2` and `-j 8 --mps` made 2,890 events/h, `OMP_NUM_THREADS=4` and `-j 5` 2,620 ([measured](#less-work-per-step)).

**Mac (Metal):**

```bash
export LBT_TABLE_CACHE=/path/on/local/disk/lbt_tables_v1.bin
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  ./run_jobs.sh -j 3 --campaign test 20 25 0 ~/glacier-work/prod/out
# from any folder: glacier-run-jobs --driver jet-wake -j 3 --campaign test 20 25 0 ~/glacier-work/prod/out
```

With `--hadrons-only --active-region-jet 0.1 --surface-gpu --string-gpu` these 3 jobs made about 2,250–2,300 jet events/h on an M3 Max against about 1,050 without the options; 5 jobs with 3 threads were no faster ([measured](#less-work-per-step)).

`-j 4` with 4 threads was not better than `-j 3`. `--mps` and `MUSIC_CUDA_SYNC` don't apply. Keep the Mac awake for long campaigns (`caffeinate -i ./run_jobs.sh ...`).

Let the wizard write the command

[`tools/prodwizard.py`](https://github.com/glacier-hic/glacier/blob/main/tools/prodwizard.py) takes a production preset and a machine (`2x3090`, `gb10`, `m3max`, or a SLURM cluster with V100, A40, A100 or L40S) and writes the launch command with these settings, with estimates of events/h, duration, disk and memory. It never starts jobs.

Disk can become the limit

At 2,160 Au+Au events/h with the pair file, the 3090 box writes ~525 GB/h, more than the ~290 GB/h an upload to the OSDF takes. If you don't need the hydro history, use `--particlize-only` (0.097 instead of 0.243 GB per event) or a large local disk.

**On another machine,** measure: one job alone first (is the GPU mostly idle?), then a short sweep of `-j` with and without MPS, with `OMP_NUM_THREADS ≈ cores / jobs`. Use the same seeds in every run and compare events/h by makespan. If the GPU stays below ~75 % busy while the cores are full, the machine is host-limited: more cores per GPU pay, more jobs don't. How to launch and monitor: [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md).

## Cost on HPC

None of the cluster GPUs has been run yet. Scaling the measured 3090 and GB10 numbers by GPU speed and cores per GPU gives these **estimates** for the Au+Au campaign setting, per GPU:

| GPU             | jobs per GPU | cores per GPU | host memory per GPU | expected Au+Au events/h | limit                  |
| --------------- | ------------ | ------------- | ------------------- | ----------------------- | ---------------------- |
| V100 (16/32 GB) | 8            | 12–16         | 64 GB               | 700–950                 | GPU                    |
| A40 (48 GB)     | 10–12        | 16–24         | 90–100 GB           | 1,100–1,400             | cores at 16, GPU at 24 |
| A100 (40/80 GB) | 10–12        | 16–24         | 90–100 GB           | 1,000–1,500             | GPU or cores           |
| L40S (48 GB)    | 18–22        | 24–32         | 135–165 GB          | 2,000–2,900             | cores                  |

For NSF ACCESS resources, on well-sized nodes every option gives about **15–25 Au+Au events per ACCESS credit**: faster GPUs cost proportionally more per hour. An H100 pays off only with at least ~24 cores per GPU; with 16 it runs at an A100's rate. About **50,000–55,000 credits** of GPU time make a million Au+Au events. Storage (100–240 TB for those files) is the larger request. The first choice is NCSA DeltaAI (GH200, 72 Grace cores per H100, about 19–22 events per credit), the second NCSA Delta A40. Details, including Slurm settings per resource: [REPORT_CLUSTER_ACCESS.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/REPORT_CLUSTER_ACCESS.md).

### Speed-up per GPU against the CPU path

A cluster hands out a GPU together with a share of a node's cores and memory, so the useful number is events/h per GPU against the CPU path on that same share. The 3090 column is measured; the NCSA Delta columns are **estimates** (nothing has run on Delta), and Delta's smaller memory share gives lower rates than the table above.

| per GPU                                                                | 2 × RTX 3090 box (measured)                  | Delta A40 or A100 40 GB, 4-GPU node (estimate)                                                                              |
| ---------------------------------------------------------------------- | -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| share of the node                                                      | 12 Zen 2 cores (24 threads), ~62 GB          | 16 Milan cores, 62.5 GB (one GPU's charge on a 64-core, 256 GB node)                                                        |
| jobs per GPU                                                           | 10, `OMP_NUM_THREADS=3`                      | 8 with the pair file, 10 with `--particlize-only`; OMP 2; memory sets this                                                  |
| GPU path, events/h                                                     | 1,423 (1,080 by makespan), pair + particlize | 800–1,100 with the pair file, 1,000–1,400 with `--particlize-only`; limited by memory, then cores, so the A100 adds nothing |
| CPU path on the same cores, events/h                                   | 31 (half of the 62 measured on 24 cores)     | 47–62 (16 cores × 2.6 events/h per Zen 2 core × 1.15–1.5 for Milan)                                                         |
| **speed-up per GPU**                                                   | **46×** (35× by makespan)                    | **13–23×** with the pair file, **16–30×** with `--particlize-only`                                                          |
| one GPU replaces                                                       | ~550 Zen 2 cores (~420 by makespan)          | ~200–470 Milan cores                                                                                                        |
| events per ACCESS credit                                               | –                                            | 12–16 (pair), 15–21 (`--particlize-only`) at the A100 rate; about twice that on A40s if they cost half                      |
| **cost per event against Delta CPU nodes** (3.0–3.9 events per credit) | –                                            | **3–5× cheaper** (pair, A100 rate); up to 8–14× (`--particlize-only`, A40 at half rate)                                     |

- **Delta's per-GPU speed-up is lower than the 3090 box's** (13–30× against 35–46×): its 62.5 GB share holds only 8–10 jobs, too few to keep the GPU busy, and the CPU path does better on 16 newer cores than on 12.
- **The speed-up per credit is the per-GPU speed-up divided by ~4.2,** because Delta charges a GPU-hour (66.7 credits, cores included) about 4.2× the 16 core-hours of the same cores. The A40 is charged below the A100 rate, but Delta does not publish the factor.
- **Stage 2 changes little:** 7.3 core-s per event, about 0.002 credits on Delta CPU, against ~0.05–0.08 credits per event of GPU time.
- **Assumptions:** ~5 GB per job with `--particlize-only` and ~7 GB with the pair file; 25–35 s per event in a loaded job; 45-event jobs; a Milan core 1.15–1.5× a Zen 2 core for both paths; the A40's GPU time per event 1.0–1.2× the 3090's, the A100's 0.9–1.4×. The CPU path's rate per Milan core is not measured; its hydro is bandwidth-heavy and could scale less well.
- **Delta's 8-GPU A100 nodes** (more memory per GPU; check before planning) would lift the memory limit: ~1,100–1,700 events/h per GPU, about 18–36× the CPU path.
- **One short benchmark settles it:** one A40 at `-j 8` and `-j 10`, plus one CPU-path job on 16 cores (REPORT_CLUSTER_ACCESS.md §7).

## Full details

- [MUSIC_CPU_vs_GPU.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/MUSIC_CPU_vs_GPU.md): GPU vs CPU MUSIC, method and every number; FP32 vs FP64.
- [REPORT_SUMMARY_CLUSTER.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/REPORT_SUMMARY_CLUSTER.md): throughput summary of all machines and the cluster sizing model.
- [BENCHMARK_2x3090.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/BENCHMARK_2x3090.md), [BENCHMARK_GB10.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/BENCHMARK_GB10.md), [BENCHMARK_M3MAX.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/BENCHMARK_M3MAX.md), [BENCHMARK_PbPb_vs_AuAu.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/BENCHMARK_PbPb_vs_AuAu.md): the measurements per machine.
- [REPORT_FINAL_OPTIM.md](https://github.com/glacier-hic/glacier/blob/main/docs/notes/REPORT_FINAL_OPTIM.md): the throughput of the current image and the physics check of the late time step.
- MUSIC4GPU: [README](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/README.md), [CUDA](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/README_CUDA.md) and [Metal](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/README_Metal.md) back ends, [the vacuum-cell fix](https://github.com/glacier-hic/MUSIC4GPU/blob/XSCAPE/docs/VacReset_BUG.md).

## Next steps

- [Install the production container](https://glacier-hic.github.io/glacier/install/container/index.md) (CUDA) or [the Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) (Metal).
- [Launch campaigns on clusters and multi-GPU machines](https://glacier-hic.github.io/glacier/run/clusters/index.md).
- [Why GLACIER](https://glacier-hic.github.io/glacier/about/why/index.md) and [the physics of the productions](https://glacier-hic.github.io/glacier/about/physics/index.md).
