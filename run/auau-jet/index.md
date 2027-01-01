# Au+Au jets in two stages: the real wake

`prod_jet` is the main production: 0–10 % Au+Au collisions at 200 GeV (3D MC-Glauber strings, MUSIC on the GPU) with a hard jet whose energy loss feeds back into the medium. Each event is written as a **pair** of hydro evolutions, the background and the same event with the jet, and, for hadron-level work, as the freeze-out surfaces and partons that a second stage turns into hadrons on CPUs. Use it for the medium response to jets (the wake) in hydro and in hadrons, for jet observables with a realistic background, and as training data for the ML hydro surrogates. This page goes from a single job to a campaign; the first two events are in [Your first event](https://glacier-hic.github.io/glacier/run/first-event/#2-two-auau-jet-events).

## How an event is made

```text
IS (3dMCGlauber) -> Hard (PythiaGun) -> NullPreDynamics
   -> MUSIC_1                    background leg               -> arr_bg
   -> Liquefier + Eloss          Matter + LBT on MUSIC_1's medium -> droplets
   -> MUSIC_2                    the same strings + the droplets  -> arr
```

**Why pairs.** Both legs start from the same initial condition and are bit-identical until the first droplet deposits, so `arr - arr_bg` is the jet's effect on the medium and nothing else: no event-by-event fluctuation of the bulk to subtract statistically. The same holds at hadron level: iSS on the jet leg's surface minus iSS on the background's.

The background leg doesn't depend on the jet. So a background can be **shared** by several jets (`--reuse N`, or several pT̂ windows with `--pthat-bins`): MUSIC_1 runs once per background, MUSIC_2 once per jet. MUSIC_2 also starts from MUSIC_1's saved state just before the first droplet can deposit (τ ≈ 1 fm/c), with bit-identical output; this is on by default. The physics settings (EOS, liquefier, Matter and LBT) are discussed in [The physics](https://glacier-hic.github.io/glacier/about/physics/index.md). The energy loss is JETSCAPE's AA22 Type 3 setting (arXiv:2204.01163) since 2026-12-02, q̂ type 1 with α_s 0.25 before; samples from before and after are not combinable.

## 1. Checks before a campaign

The driver `run_prod_jet.py` runs one job: one seed, N events. `glacier-prod jet-wake` runs it from any folder (first tab); the script itself runs from the production folder (second tab; in the container `/opt/glacier/production/prod_jet`, Docker's start directory; on a Mac your `glacier-examples` copy). Write the output under a directory you can write (in the container, `--outdir /work/out_val` with your directory mounted at `/work`):

**From any folder:**

```bash
# 1. the XML and the grid, checked; the job XML written, no event
glacier-prod jet-wake --events 1 --seed 1 --dry-run --outdir out_val

# 2. null test: MUSIC_2 without the liquefier must reproduce the background bit for bit
glacier-prod jet-wake --events 1 --seed 901 --write-particlize both --no-deposit --outdir out_val

# 3. validation: the hadrons are also made in the job, to compare with stage 2
glacier-prod jet-wake --events 2 --seed 900 --write-particlize both --validate-inline --outdir out_val
```

**In the production folder:**

```bash
# 1. the XML and the grid, checked; the job XML written, no event
python run_prod_jet.py --events 1 --seed 1 --dry-run --outdir out_val

# 2. null test: MUSIC_2 without the liquefier must reproduce the background bit for bit
python run_prod_jet.py --events 1 --seed 901 --write-particlize both --no-deposit --outdir out_val

# 3. validation: the hadrons are also made in the job, to compare with stage 2
python run_prod_jet.py --events 2 --seed 900 --write-particlize both --validate-inline --outdir out_val
```

- **Null test.** `arr == arr_bg` in every frame (`diag/frames_identical == ntau` in the pair file), and the two stored surfaces are identical:

```bash
python -c "import numpy as np; from pyglacier.particlize_h5 import ParticlizeFile as P; \
p = P('out_val/AuAu_0_10_jet_seed0901_particlize.h5'); \
print(np.array_equal(p.surface('jet', 0), p.surface('bg', 0)))"      # True
```

- **Validation.** `hadronize.py --use-stored-seeds` on the validation file must reproduce the in-job hadrons bit for bit (run it without `--keep-bits-*` or `--eta-max`). The script is in *Checks before a campaign* of the [folder's README](https://github.com/glacier-hic/glacier/blob/main/production/prod_jet/README.md#checks-before-a-campaign). `--validate-inline` changes the jet sample of a seed (it adds tasks, which shifts the energy loss's random streams): use it for validation jobs only.
- **One event with a jet:** `diag/n_droplets > 0`, and the legs differ only after the first deposit.

With pT̂ windows, also run the null test with the windows (`--pthat-bins … --no-deposit`). For hardware checks (GPU found, settings arrived) see [Checking a run](https://glacier-hic.github.io/glacier/run/clusters/#checking-a-run).

## 2. Stage 1: hydro and jets on the GPU

### `run_jobs.sh`

```text
./run_jobs.sh [-j P] [--mps] [--stagger S] [--campaign NAME] [--dry-run] NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR] [run_prod_jet.py options]
glacier-run-jobs --driver jet-wake ...    # the same arguments, from any folder (OUTDIR default ./out)
```

| argument          |                                                                                                                    |
| ----------------- | ------------------------------------------------------------------------------------------------------------------ |
| `NJOBS`           | number of jobs = number of output files; total events = NJOBS × EVENTS_PER_JOB                                     |
| `-j P`            | at most P jobs at once (default 1); it doesn't create jobs                                                         |
| `FIRST_SEED`      | `0`: a new seed per job, never repeated (a campaign, the usual choice); `> 0`: seeds FIRST_SEED, FIRST_SEED+1, …   |
| `--campaign NAME` | names the files `AuAu_0_10_jet_NAME_0001.h5`, …; without it, the start time                                        |
| `OUTDIR`          | the output directory: the argument after FIRST_SEED (default `./out`), **not** `--outdir`. One campaign per OUTDIR |
| after OUTDIR      | options for every job, e.g. `--write-particlize both`, `--pthat-bins …`                                            |
| `--dry-run`       | prints every job's command and writes nothing                                                                      |

- **Restarting:** run the same command again. Jobs whose `.json` says complete are skipped, unfinished ones are redone (in a seed-0 campaign with a new seed). The skip test looks only at file names and event counts: give every setting its own OUTDIR.
- **Seed registry:** `seeds_used.tsv` in OUTDIR's parent, shared by the campaigns side by side there, under a lock.
- **A seed is a set of collisions.** The same seed gives the same background in every campaign, whatever the jet settings. That is what paired comparisons want, and wrong for campaigns meant as more statistics: use `FIRST_SEED 0` for those.
- `--mps` (CUDA only) lets the P jobs share the GPU through CUDA MPS; `--stagger S` starts the first P jobs S seconds apart. Both are discussed in [Clusters](https://glacier-hic.github.io/glacier/run/clusters/#launch-settings).
- At the end, `OUTDIR/run_jobs.finished` is written; each job leaves `<stem>.log`, `<stem>.json` and `<stem>.xml`.
- **One campaign, one set of settings** (since 1.2.0): `OUTDIR/campaign.env` holds the campaign's settings (the driver, events per job, its options, the input files' checksums, `TAG_PREFIX`, the seed mode, the image build or GLACIER release), written by the first run in the format of the SLURM script's. A re-run with other settings stops and shows the lines that differ, since finished jobs are skipped by seed and event count alone; `NJOBS`, `-j`, `--mps`, `--stagger` may change. Input files are compared by checksum, so the same files under another path (another machine, the container and a source checkout) match. `MANIFEST=warn` only says so, `MANIFEST=off` skips the check; `--dry-run` reports a difference without stopping. A source checkout between releases records its git version without comparing it.
- **`--like OLD/campaign.env NJOBS [FIRST_SEED] [OUTDIR]`** runs another campaign's settings again, e.g. the main run after a pilot: `./run_jobs.sh -j 4 --like pilot/campaign.env 200 out_main`. Fixed seeds need `FIRST_SEED` (the same repeats the pilot bit for bit, a new range adds statistics); drawn seeds give new events, and should share the pilot's output root (one seed registry), which the runner reminds you of.
- `--eloss-threads -1` runs the showers of an event in parallel (X-SCAPE `<Eloss><nThreads>`; off by default here). It changes the showers of a seed, and gains nothing measurable here: the showers take ~0.1 s of a ~19 s event. It pays for the O+O production with ISR (`prod_isr`), where it is the default; details in the [folder's README](https://github.com/glacier-hic/glacier/blob/main/production/prod_jet/README.md#parallel-showers).
- `--active-region 1e-5` lets the GPU evolve only the region with matter and keep the vacuum frozen (MUSIC4GPU `<active_region_eps>`; **off by default**; CUDA and Metal). GPU kernel time ×0.69 with the late step, ×0.74 with `--late-dtau 0`. The medium changes at float rounding, the wake energy by ~0.8 % per event, unbiased; hadron-level checks are still open. One setting per campaign: [the active region](https://glacier-hic.github.io/glacier/about/gpu/#the-active-region-opt-in).
- `--active-region-jet 0.1` gives the jet leg a region of its own (with `--hadrons-only` or `--particlize-only`; **off by default**): MUSIC_2 evolves only the blocks within 4 cells of e > 0.1 GeV/fm³, 46 % of them, and still starts from MUSIC_1's checkpoint. The background is not touched, so the showers are the same; the wake changes by less than 0.03 % per event (60 events). With 5 jobs sharing a GB10: 1,370 → 2,190 events/h; on an M3 Max a 6-event job 33.0 → 26.8 s. [Details](https://glacier-hic.github.io/glacier/about/gpu/#the-jet-legs-own-active-region-opt-in).
- `--face-flux` computes MUSIC's KT fluxes once per face instead of once per cell and face (`<kt_face_flux>`; **off by default**; CUDA builds, on a Mac it is slower): the ideal step −32 %, the same scheme at float rounding (yields within 2 × 10⁻⁷). One setting per campaign: [details](https://glacier-hic.github.io/glacier/about/gpu/#the-kt-fluxes-once-per-face-opt-in).
- `--no-hydro-fixes` switches off MUSIC4GPU's [conservation fixes](https://glacier-hic.github.io/glacier/about/gpu/#the-conservation-fixes-on-by-default) (on by default since 2026-11-17): only to continue a campaign begun before them. The job's `.json` records the setting (`"hydro"`).

### What to store

| option                                      | stores                                                                                                                  | use                                                                                    |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| (default)                                   | the hydro pair `<stem>.h5`                                                                                              | FNO training data, hydro-level wake                                                    |
| `--write-particlize both`                   | + `<stem>_particlize.h5`: both freeze-out surfaces (full viscous information), the final partons, the shower initiators | hadron level: jet − background. **Add it to every job that should get hadrons later**  |
| `--write-particlize jet`                    | + the jet leg's surface only                                                                                            | the jet event's hadrons without background subtraction (turns the MUSIC_2 restart off) |
| `--write-particlize both --particlize-only` | only the particlize file, no pair file                                                                                  | hadrons without the hydro history: ~2.5× less disk, ~3 s per event faster              |
| `--hadrons-only`                            | only hadron files, made in the job; no stage 2                                                                          | little or no oversampling ([below](#hadrons-in-the-job-hadrons-only))                  |

The pair file is unchanged, byte for byte, by `--write-particlize`.

### pT̂ windows and shared backgrounds

A background costs about as much as a jet leg. For a real campaign, share each background among several jets in several pT̂ windows:

```bash
... --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5
```

- **How.** One Pythia per window, each with its own seed and cross section; event *i* uses window *i* mod K. `--reuse` is set to K × M (here 3 × 5 = 15), so one background serves 15 events, 5 in each window.
- **EVENTS_PER_JOB must be a multiple of K × M** (15, 30, 45, …).
- **Cost.** An event costs about (1 + 1/(K·M)) / 2 of an event with its own background: 0.53 for K·M = 15.
- **Cross sections.** Each window records its σ; combine windows with those weights ([Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md)). Results stitched over windows have errors correlated through the shared backgrounds; per-window results and jet − background don't.
- `--reuse N` alone shares a background among N jets of one window. `--pthat-min/--pthat-max` set a single window (default 50–70 GeV); `--hard pgun --pgun-pt P` shoots one parton (`--pgun-y`, `--pgun-id`, and `--pgun-grid 20,50,100:0,1,2 --pgun-per-point N` for several (pT, y) points on one background).

### The parton rapidity cut

At low pT̂ the jets spread far in rapidity, and much hydro time would go to events that cannot reach a mid-rapidity measurement. `--parton-ymax Y` keeps only events whose shower-initiating partons pass a rapidity cut; rejected events are regenerated in Pythia before any shower or hydro, and the cross sections are corrected by the kept/tried fraction.

| `--parton-y-mode`   | keeps the event if            | for |
| ------------------- | ----------------------------- | --- |
| `leading` (default) | the hardest parton has        | y   |
| `both`              | the two hardest have          | y   |
| `any`               | either of the two hardest has | y   |

The cut only selects events; the analysis applies its own. So Y must be looser than the analysis acceptance: `--parton-ymax 0.6` (leading) is complete for jets up to |η_jet| ≈ 0.4–0.5; for inclusive R = 0.4 jets at |η_jet| < 0.6 use `--parton-ymax 0.7 --parton-y-mode any`. For wake hadrons at |η| < η_max, about Y ≈ η_max + 1 with `any`.

### The parton pT cut

`--parton-ptmin PT` (GLACIER 1.2.0) keeps only events whose hardest shower-initiating parton has pT > PT, cut after ISR and MPI. It is meant for a measurement with a high leading-jet threshold: the low p̂T windows needed for completeness (an ISR kick lifts their hardest parton above p̂T) then run only the events that can pass the trigger, instead of mostly events that cannot. Rejected events are regenerated before any shower or hydro, counted with `--parton-ymax` and the trigger, and the cross sections are Pythia's × kept/tried of all cuts. As with the rapidity cut, PT must stay below the analysis threshold by the energy loss and the jet response it allows. Example, the CMS η-gap dijets (leading jet pT > 130 GeV, glacier-analysis `analysis/dijet/README_pthat.md`): `--pthat-bins 60-105,105-125,125-150,150-600 --parton-ptmin 115` keeps 98.4 % of the selected cross section with about 2.6 times fewer events than the windows without it. In p+p (5.02 TeV, no FSR) the cut keeps 4.2 % of 60–105 GeV and 72 % of 105–125 GeV.

### Defaults worth knowing

- **MUSIC's late time step.** From τ = 3 fm/c MUSIC steps 0.05 fm/c instead of 0.02. The stored frames stay at 0.1 fm/c; the medium changes at 1e-3 and the hadron level by less than ±2 %. **Keep one setting per campaign**: `--late-dtau 0` gives a constant step.
- **MUSIC_2 from MUSIC_1's state.** Bit-identical output, ~25 core-s less per jet event; `--no-music2-restart` turns it off. Every job log says `restart` at the start, on or off.
- **EOS 91** (hotQCD with the SMASH hadron list), which iSS decays itself; `--eos 9` only to rerun older campaigns.
- **The slim medium copy** (since 1.2.0). MUSIC hands Matter, LBT and the liquefier a copy of its evolution with e, s, T, vx, vy, vz per cell (24 instead of 112 bytes): a 3D Pb+Pb 0–10 % job peaks at 12–13 GB instead of ~30, with bit-identical files. `--bulk-info full` gives the whole `FluidCellInfo`, for modules that read P, πμν, Π or the μ's from the framework's medium. The iSS, bulk and particlize files do not depend on it: MUSIC hands over its own freeze-out surface. Every driver has the option (slim by default), and the jet and Z+jet XMLs of `production/config/` set `<slim_bulk_info>1` for runs without a driver (`runJetscape`, `glacier-run -u`). With a pre-equilibrium history in memory (the 2+1D free-streaming chains) MUSIC keeps the full copy and the job says so.
- **The liquefier's frame** is the Bjorken frame (`<CausalLiquefier><frame>bjorken</frame>`, [The physics](https://glacier-hic.github.io/glacier/about/physics/#5-energymomentum-deposition-the-causalliquefier)): forward droplets spread as midrapidity ones do. Campaigns made before 2026-11 used the lab frame, which deposits forward droplets displaced and far too narrow; `--liquefier-frame lab` reproduces them. Only droplets at η_s = 0 deposit the same in both: the lab frame pulls the others toward midrapidity (by 0.4 units already at η_s = 1), so the wake at |η_s| < 1 differs by 3 % in energy at RHIC, and by 19 % for Z+jet events at the LHC, where most droplets are made forward. `--liquefier-frame fluid` diffuses each droplet in the rest frame of the background fluid where it was made. It agrees with the Bjorken frame along η_s and in energy, but moves late deposits outward with the radial flow; FastHydro does not support it yet. **Do not mix frames in a wake analysis.** The pair file records it (`liquefier_frame`).
- **To choose it:** `run_prod_jet.py ... --liquefier-frame fluid`, or the same flag after `run_jobs.sh`'s arguments (`./run_jobs.sh -j 2 20 25 0 out_fluid --liquefier-frame fluid`, or from any folder `glacier-run-jobs --driver jet-wake -j 2 20 25 0 out_fluid --liquefier-frame fluid`).
- **Use a new output directory per frame:** `run_jobs.sh` skips completed jobs whatever their frame; its `campaign.env` stops a re-run with another frame in the same directory.
- **Needs an X-SCAPE with the option.** The script refuses an older build; images from before 2026-11 have only the lab frame.
- **The frames compared** on the same events (Au+Au, LHC Z+jet, single quarks at fixed rapidity and energy): glacier-analysis's `validation/liquefier_frame_test/`. Per jet, the lab error depends on the jet's rapidity, not its energy. The fluid frame makes the wake about 1.5 % harder.
- **The output grid** of the pair file is `production/config/grid_fno.yaml` (64 × 64 × 32 cells, x, y ±12.2 fm, η_s ±4.84); `--grid FILE` for another. Never mix grids in one training set.

### The event's other hard scatterings

`--extra-hard` adds the event's other hard scatterings above a threshold p₀ (the XML's `<extraHard><pTHatMin>`, 10 GeV for Au+Au) to every jet event, showered in the jet leg with the trigger; `--hard none --extra-hard` gives minimum-bias events. At 200 GeV they are rare (~0.13 per 0–10 % event above 10 GeV), at the LHC they are not (~15 per 0–10 % Pb+Pb event above 15 GeV). Without the option nothing changes, and with it the trigger, `jet_frag` and `bulk_bg` stay bit-identical for the same seed. Everything about it: [Extra hard scatterings](https://glacier-hic.github.io/glacier/run/extra-hard/index.md).

Every option of `run_prod_jet.py`: the *Options* table of the [folder's README](https://github.com/glacier-hic/glacier/blob/main/production/prod_jet/README.md#options).

## 3. Stage 2: hadronization on CPUs

`hadronize.py` turns one particlize file into hadrons: iSS samples both stored surfaces (with viscous corrections), and Colorless hadronization (X-SCAPE's `ColorlessHadronization`: strings formed without the partons' colour tags, fragmented by Pythia 8's Lund model) turns the stored partons into hadrons, the holes separately into hadrons with `pstat −1`. It needs no GPU and no MUSIC. `run_hadronize.py` runs it over a whole campaign, `-j P` files at a time, and skips files whose hadrons are complete:

**Docker:**

```bash
IMG=ghcr.io/glacier-hic/glacier-prod:cu126          # the image of stage 1
docker run --rm --user "$(id -u):$(id -g)" -e OMP_NUM_THREADS=2 \
  -v "$HOME/prod:/work" $IMG \
  ./run_hadronize.py /work/AuAu_a -j 8 --oversample 500 --n-frag 50
```

**Apptainer:**

```bash
PROD=/opt/glacier/production/prod_jet
apptainer exec --env OMP_NUM_THREADS=2 --pwd "$PROD" --bind "$SCRATCH/prod:/work" \
  glacier_prod.sif ./run_hadronize.py /work/AuAu_a -j 8 --oversample 500 --n-frag 50
```

**Mac / source build:**

```bash
glacier-hadronize out_had -j 8 --oversample 500 --n-frag 50     # from any directory
python run_hadronize.py out_had -j 8 --oversample 500 --n-frag 50   # the same, in prod_jet/
```

`glacier-hadronize` (GLACIER 1.1 on: the Mac wheel, a source build, the 1.1 images) is `run_hadronize.py` as a command, with the same options and the same hadrons; the scripts stay. Inputs are directories, particlize files or quoted globs. Per production file it writes `<stem>_hadrons_bulk_jet.h5`, `<stem>_hadrons_bulk_bg.h5` and `<stem>_hadrons_jet_frag.h5` next to it.

| option                               |                                                                                                                                                                                                                                                                                           |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-j P`                               | processes at once, ~1.4–1.7 GB and one core each                                                                                                                                                                                                                                          |
| `--oversample N`                     | iSS samples per jet-leg surface (default 100)                                                                                                                                                                                                                                             |
| `--n-frag K`                         | Colorless hadronizations of each event's stored partons (default 10): K independent fragmentations of the same partons, each with its own seed, stored as K samples of the event's jet (average over them, as over iSS oversamples); `<JetHadronization>` of `hadronize.xml` sets them up |
| `--oversample-bg auto`               | a background shared by N events gets N × the samples: the optimal split for jet − background under `--reuse`                                                                                                                                                                              |
| `--oversample-bg per-pthat-bin`      | for `--pthat-bins` campaigns analysed per window: M × the samples (M = `--jets-per-bin`)                                                                                                                                                                                                  |
| `--correlated`                       | correlated jet/background sampling: jet − background ~8× less noisy at                                                                                                                                                                                                                    |
| `--keep-bits-p B`, `--keep-bits-x B` | round momenta and positions to B mantissa bits: `12` and `8` store 58 % of the bytes with no visible effect on ensemble observables                                                                                                                                                       |
| `--eta-max X`, `--charged`, `--no-x` | store only                                                                                                                                                                                                                                                                                |
| `--tags`                             | a subset of `bulk_jet,bulk_bg,jet_frag`                                                                                                                                                                                                                                                   |
| `--decay-level base\|legacy`         | the jets' decay level: `base` (default; π⁰, η, Σ⁰, K⁰ undecayed, as iSS stores the bulk; decayed when read) or `legacy` (Pythia decays them, as older productions did); [Run](https://glacier-hic.github.io/glacier/run/index.md), the box at the top                                     |
| `--follow`                           | keep running next to a stage 1 that is still writing; stop when its campaign is finished                                                                                                                                                                                                  |
| `--dry-run`                          | show the plan only                                                                                                                                                                                                                                                                        |
| `--force`                            | redo complete files (e.g. with other settings)                                                                                                                                                                                                                                            |

Decide the hadron settings once per campaign

The precision (`--keep-bits-*`), the selection (`--eta-max`, `--charged`, `--no-x`) and the background oversampling must be the same for every file: pass the same flags to every call, `--follow` and restarts included. Complete files are skipped whatever settings made them. Nothing is lost for good: the particlize file and the stored seeds reproduce the exact hadrons with `--force`. Keep the validation job at full precision and without cuts.

**Alongside production.** Start `run_hadronize.py --follow` next to `run_jobs.sh`; it hadronizes each file as its job completes and stops when the campaign writes `run_jobs.finished`. On a machine whose cores are the limit, its cores come out of stage 1's rate, so on clusters stage 2 usually runs separately on CPU nodes ([SLURM](https://glacier-hic.github.io/glacier/run/clusters/#stage-2-on-cpu-nodes)). Only the particlize files need to travel there: they are self-contained.

Another hadronization of a campaign next to the first (other seeds or settings, the bulk kept), the jets of hadrons-only jobs made again, and the checks: [Hadronization](https://glacier-hic.github.io/glacier/run/hadronization/index.md).

### Hadrons in the job (`--hadrons-only`)

For campaigns with little or no oversampling (1–10 samples per jet event), the hadrons can be made in the GPU job itself: `run_prod_jet.py --hadrons-only` writes only the three hadron files, the undecayed bulk hadrons (`*_primary.h5`, for SMASH later; `--keep-primaries 0` turns them off) and the `.json`. No pair or particlize file, no stage 2:

**From any folder:**

```bash
glacier-run-jobs --driver jet-wake -j 8 --mps 60 45 0 /work/AuAu_ho --reuse 4 --hadrons-only
```

**In the production folder:**

```bash
./run_jobs.sh -j 8 --mps 60 45 0 /work/AuAu_ho --reuse 4 --hadrons-only
```

Its options are `hadronize.py`'s (`--oversample`, default 1; `--n-frag`, default 1; `--correlated`; `--eta-max`, `--charged`, `--no-x`; the rounding is `--hadron-keep-bits-p/-x`; `--file-uuid` to repeat a stored job). The hadrons equal those of the two-stage path bit for bit for the same seed, file identifier and sample counts (`hadronize.py --oversample 1 --oversample-bg auto --n-frag 1` on that job's particlize file; [Reproducing a job](#reproducing-a-job)). What is lost: no surfaces (no new samples later) and no hydro history. On the GB10 it cost ~4 % in events/h against `--particlize-only` and wrote 0.64 MB per event, against ~160 MB in two stages.

#### A training record of the wake (`--wake-record`)

With `--hadrons-only`, `--wake-record` also writes `<stem>_wake.h5`: what a model of the wake is trained on. Per jet event it holds the droplets MUSIC got, the background fluid along each droplet's way, and the wake's hadrons as the mean of iSS's samples, without sampling noise, so that no oversampling is needed. With `--wake-scales 0.5,2,4` the jet leg is repeated on the same background with all droplets scaled; `--wake-scale-every 4` does so for every fourth event only:

```bash
./run_jobs.sh -j 4 --mps 4 250 0 /work/AuAu_wake --reuse 5 --hadrons-only \
    --wake-record --wake-scales 0.5,2,4 --wake-scale-every 4
```

The job's hadron files are the same with and without the record. It needs an NVIDIA GPU, nvcc or a kernel compiled before, glacier-contrib's `pyfnohydro3d`, and EOS 91. On a GB10 an event takes up to 6 s more, and a scaled jet leg that and the hydro's time; the first job on a machine also makes a table of the decays, once, in one to two minutes. The file grows by about 0.5 MB per event and 0.25 MB per scaled leg. The layout: `pyglacier.wake_record`.

`--wake-background-map` also stores each background's whole medium, averaged over cells of about 1 fm, 0.5 in rapidity and every 0.4 fm/c (1 to 2 MB per background). It is off by default: today's models do not use it.

#### The wake from a trained model (`--wake-model`)

With `--hadrons-only`, `--wake-model FILE` leaves out the second hydro run and iSS on its surface. A network gives the wake's hadrons from the event's droplets and the background along their ways:

```bash
./run_jobs.sh -j 4 --mps 4 250 0 /work/AuAu_model --reuse 5 --hadrons-only --wake-model wake.pt
```

The job writes `<stem>_hadrons_bulk_wake.h5` in place of `bulk_jet`: the wake alone, not the whole bulk. It is a difference, so some of its hadrons are missing ones: they have `pstat` < 0 and count with weight −1 ([how to read it](https://glacier-hic.github.io/glacier/analysis/hadrons/#a-modelled-wake)). Jets, fragments and background are the same as without the model, for the same seed.

- The file carries the settings of its training. A job with another EOS, freeze-out temperature, viscosity or liquefier is refused. Any centrality inside the trained range is fine; one outside it, another collision system or another generator of the jets (`--hard`) needs `--wake-model-untested`. For the Pb+Pb model `wake_PbPb_0_80_v1` use `production/config/PbPb_0_10_jet_ml-wake.xml`, the settings it was trained on; `PbPb_0_10_jet.xml` has another freeze-out since 2026-12-30 and is refused.
- Another pT̂ range or other cell sizes of the hydro (`<grid_step_x>` ... and the liquefier's `<dx>`, `<dy>`, `<deta>`) only give a warning. The model sees the deposits and the medium at fixed distances around them, not pT̂ or the hydro's cells; the README of the model file says where it was tested. Cells coarser than in the training are not advised.
- `wake_model_outside`, an attribute of the wake's file and an entry of the job's `.json`, lists all these differences (`[]`: none).
- It cannot be combined with `--correlated`, `--extra-hard` or `--wake-record`.
- It ends at pT = 4 GeV and |y| = 4, and its hadrons have no positions.
- A model comes as an `.npz` file, which needs nothing more, or as a `.pt` file, which needs PyTorch. Both give the same wake: an `.npz` file brings a few test events of the training code, and a job stops if it doesn't reproduce them. The models are made in glacier-hic/glacier-ml-wake.

## 4. A realistic campaign

The campaign setting used for the production runs: three pT̂ windows, 5 jets per window per background, the leading parton at |y| < 0.6, everything stored for hadronization.

**Docker:**

```bash
IMG=ghcr.io/glacier-hic/glacier-prod:cu126          # for a campaign: a dated tag or the digest
mkdir -p ~/prod/lbt_cache
docker run -d --name c1 --gpus all --user "$(id -u):$(id -g)" \
  -e OMP_NUM_THREADS=3 -e OMP_WAIT_POLICY=passive -e MUSIC_CUDA_SYNC=block \
  -e LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin -v "$HOME/prod:/work" $IMG \
  ./run_jobs.sh -j 6 --mps --stagger 12 --campaign pth10-40_eta06_c1 67 15 0 \
    /work/AuAu_0_10_pth10-40_eta06_c1 \
    --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
docker logs -f c1             # progress;  docker stop c1 stops it cleanly
# or the command glacier-run-jobs --driver jet-wake with the same arguments instead of ./run_jobs.sh
```

`-j 6` with 3 threads each suits one GPU with ~24 cores and 64 GB; size `-j` to your machine (~2–3 cores and ~7 GB per job).

**Apptainer:**

```bash
PROD=/opt/glacier/production/prod_jet
mkdir -p $SCRATCH/prod/lbt_cache
apptainer exec --nv \
  --env OMP_NUM_THREADS=3,OMP_WAIT_POLICY=passive,MUSIC_CUDA_SYNC=block \
  --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --pwd "$PROD" --bind "$SCRATCH/prod:/work" glacier_prod.sif \
  ./run_jobs.sh -j 6 --stagger 12 --campaign pth10-40_eta06_c1 67 15 0 \
    /work/AuAu_0_10_pth10-40_eta06_c1 \
    --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
# or glacier-run-jobs --driver jet-wake with the same arguments instead of ./run_jobs.sh
# (then --pwd "$PROD" is not needed)
```

On a SLURM cluster use the array script instead: [Clusters](https://glacier-hic.github.io/glacier/run/clusters/#slurm-one-gpu-per-array-task).

**Mac:**

```bash
cd ~/glacier-work/production/prod_jet
OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 \
  caffeinate -i ./run_jobs.sh -j 3 --campaign pth10-40_eta06_c1 67 15 0 ~/glacier-work/prod/AuAu_c1 \
    --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
# from any folder: caffeinate -i glacier-run-jobs --driver jet-wake with the same arguments
```

On a Mac, split the cores between the jobs (`-j` × threads ≈ the performance cores) and use `passive`, or several jobs gain nothing; `--mps` is CUDA only. `caffeinate -i` keeps the Mac awake.

That is 67 jobs × 15 events = 1,005 events on 67 backgrounds. Then stage 2, with the background sampled per window and the hadrons rounded:

**From any folder:**

```bash
glacier-hadronize /work/AuAu_0_10_pth10-40_eta06_c1 -j 16 \
  --oversample 400 --oversample-bg per-pthat-bin --n-frag 50 --keep-bits-p 12 --keep-bits-x 8
```

**In the production folder:**

```bash
./run_hadronize.py /work/AuAu_0_10_pth10-40_eta06_c1 -j 16 \
  --oversample 400 --oversample-bg per-pthat-bin --n-frag 50 --keep-bits-p 12 --keep-bits-x 8
```

400 samples per jet event, 5 × 400 = 2,000 per background and window, 50 fragmentations.

**What to expect.** Measured with the campaign setting:

|                                                                                                                                                                                                                 |                                                                                                                                                                                                                               |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2 × RTX 3090 (24 cores), 10 jobs per GPU                                                                                                                                                                        | **2,160 events/h** (1,080 per GPU), ~25 s per event in a loaded job                                                                                                                                                           |
| GB10, `-j 5 --mps`, `OMP_NUM_THREADS=4` (current code; not the campaign setting: one p̂T window, one background per 10 events, the AA22 3D grid of 87 × 87 × 60 cells, stage 2 in the job with `--hadrons-only`) | **~1,240 events/h**, ~14–15 s per event in a job, GPU ~95 % busy (2026-12; 336 with the code before the solver stop and the late time step)                                                                                   |
| GB10, the same setting with the new step kernels (p̂T 30–40 GeV, 60-event jobs)                                                                                                                                  | **1,370 events/h** by default (one viscous kernel; 1,190 before), **2,190** with `--active-region-jet 0.1`, **2,620** with `--face-flux` too ([details](https://glacier-hic.github.io/glacier/about/gpu/#less-work-per-step)) |
| host memory per job                                                                                                                                                                                             | ~6–7 GB with the shared LBT tables; plan 7 GB (5 GB with `--particlize-only`)                                                                                                                                                 |
| disk, stage 1                                                                                                                                                                                                   | **0.243 GB per event** (pair + particlize); 0.097 GB with `--particlize-only`                                                                                                                                                 |
| stage 2                                                                                                                                                                                                         | ~340 events/h per core at 500 oversamples (10.6 s per event, both legs; 8.8 s with `--correlated`): ~6–7 cores keep up with 2,000 events/h                                                                                    |
| disk, hadrons                                                                                                                                                                                                   | ~100 MB per leg and event at 500 oversamples, full precision; 58 % of that with `--keep-bits-p 12 --keep-bits-x 8`, and ~60 % of that again with `--eta-max 2`                                                                |

On a cluster, the sizing per GPU type and a 12,000-event SLURM example are in [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md); the hardware numbers in [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md).

Pin the image, one per campaign

The moving tags (`cu126`) change with every build, and different builds can differ in the last digits or more. For a campaign use a dated tag (`cu126-<YYYYMMDD>-<commit>`) or the digest, the same one on every machine, and note it: the files don't record which image made them. Run the whole campaign on GPUs: MUSIC's CPU path differs systematically (~0.2 % in multiplicity).

## Reproducing a job

- **The same seed and settings** repeat everything before the hadronization bit for bit, in the same build environment: the media, the partons, the droplets, the event record.
- **The hadrons** are seeded per unit and sample from `--hadronize-seed` and the job's **file identifier** (`file_uuid` of the particlize file, `source_uuid` of the hadron files), a new random one per job, so that a rerun or a second job with the same seed never repeats another file's samples. To repeat a job's hadrons, give it the stored identifier: `--file-uuid STORED.h5` (a hadron or particlize file of that job) or `--file-uuid UUID`. The job then repeats the stored files in every dataset; it refuses to overwrite an existing output and records the reuse (`file_uuid_reused`).
- **Stage 2** takes the identifier from the particlize file, so `hadronize.py` on the same file with the same settings repeats its hadrons; with the settings of a `--hadrons-only` job (`--oversample 1 --oversample-bg auto --n-frag 1`) it gives that job's hadrons bit for bit.
- **Checked** (2026-12-05, GB10, 10 PythiaGun events): with one `--file-uuid` two jobs of one build, jobs of two X-SCAPE builds, and stage 1 + `hadronize.py` against `--hadrons-only` gave bit-identical hadron files (`bulk_bg`, `bulk_jet`, `jet_frag` and their primaries, initiators and partons).
- **Another build environment** (another machine or container image) does not reproduce a file bit for bit (above).

## One hydro leg (`run_prod_jet_single.py`)

When the medium's response to the jet is not needed (inclusive jet and hadron RAA with recoils and holes, JETSCAPE's picture), one MUSIC run per medium, reused for many jets and without the liquefier, is several times cheaper: [Au+Au jets in one stage](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), with its settings (`config/AuAu_JS_tune_AA22_3d.xml`), options, outputs and costs.

## After the campaign

- **Watch and check it:** `tools/jobmon.py OUTDIR --watch`, and the deposition check `tools/check_deposition.py OUTDIR` (Mac wheel: `glacier-jobmon`, `glacier-check-deposition`), which flags the rare job whose jets deposited far less than the rest: [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/#monitoring-a-campaign).
- **Move the files:** `--what h5` (particlize + hadron files) for the analysis, `--what pair` for FNO training: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).
- **Analyse:** [Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md) (HadronFileReader, cross-section weights, jet − background), [Jets with FastJet](https://glacier-hic.github.io/glacier/analysis/jets/index.md), [ROOT and C++](https://glacier-hic.github.io/glacier/analysis/root/index.md) (`glacier-to-root`), [Bulk and flow](https://glacier-hic.github.io/glacier/analysis/bulk/index.md) (Nch, [pT], vₙ{2}).

Full details, every option and the measurements: [`prod_jet/README.md`](https://github.com/glacier-hic/glacier/blob/main/production/prod_jet/README.md) and [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md).
