# SLURM campaigns with the GLACIER production container

Two scripts run GLACIER productions on a SLURM cluster in the production image (Apptainer or
Singularity):

| script | stage | what one array task does |
|---|---|---|
| [`slurm_prod_array.sh`](slurm_prod_array.sh) | 1, GPU | fills **one GPU** with `P` production jobs at once (`run_jobs.sh -j P`), with any driver: the jet and its wake, one hydro leg, the 2+1D wake, the p+p reference, the hydro alone, O+O with ISR |
| [`slurm_hadronize.sh`](slurm_hadronize.sh) | 2, CPU | hadronizes the particlize files of one stage-1 task (`run_hadronize.py`), one process per core |

**What to copy to the cluster:** these two scripts and this README. Nothing else from a glacier
checkout is needed: the drivers, the XMLs (`config/`), `prod_presets.json`, `jobmon.py` and
`check_deposition.py` are all in the image. `prod_presets.json` next to the scripts is used if it
is there (for `--dry-run` without the image).

**Why one GPU per task with many jobs:** SLURM gives whole GPUs, and only jobs inside one
allocation can share one. A production job keeps a GPU only a little busy and ~1 core busy on
average, so a GPU needs ~10 jobs, and the cores and host memory per GPU, not the GPU, usually
set the rate. If the site offers GPU sharing (`--gres=shard` or `--gres=mps`), many small SLURM
jobs are an option too.

Contents: [Quick start](#quick-start) · [Drivers](#drivers-what-runs) ·
[Setups](#setups-xml-grid-presets) · [Driver options](#driver-options-and-events-per-job) ·
[Resources](#resources-per-gpu) · [Seeds](#seeds) · [Campaign settings](#the-campaigns-settings-campaignenv) ·
[Stage 2](#stage-2-hadronization-on-cpus) · [Checking](#checking-before-and-after) ·
[Settings](#all-settings) · [Examples](#examples) · [Troubleshooting](#troubleshooting)

## Quick start

```bash
# 0. the site: Apptainer is a module on most clusters (module spider apptainer: the name may
#    be tacc-apptainer, singularity, ...); its cache and the output on scratch, not in $HOME
ml apptainer
export MODULES=apptainer                         # the jobs load it too (see "Site setup")
export APPTAINER_CACHEDIR=$SCRATCH/.apptainer APPTAINER_TMPDIR=$SCRATCH/.apptainer/tmp
mkdir -p $APPTAINER_TMPDIR                       # for the pull; the jobs use the node's own disk
export WORK=$SCRATCH/xscape_prod                 # the campaigns' output: the site's scratch space

# 1. the image, once (a .sif holds one CPU architecture: on x86 login nodes with arm64 GPU
#    nodes such as GH200 add --arch arm64; pin a release tag for a campaign)
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu124-v1.1.0
export SIF=$PWD/glacier_prod.sif

# 2. LBT's table cache, once (jet drivers), so 20 tasks starting together don't each write one
mkdir -p $WORK/lbt_cache
srun --gres=gpu:1 --cpus-per-task=4 --mem=16G --time=0:20:00 \
  apptainer exec --nv --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --bind "$WORK:/work" "$SIF" glacier-prod jet-wake --events 1 --seed 1 \
  --outdir /work/lbt_cache/init --seed-registry none 2>&1 | grep "LBT:"
rm -r $WORK/lbt_cache/init                # shows: LBT: wrote the table cache ...

# 3. look before you submit: the task's settings and container command, then the image's view
CAMPAIGN=pth3_c1 bash slurm_prod_array.sh --dry-run -- --pthat-bins 10-20,20-30,30-40 \
  --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
CAMPAIGN=pth3_c1 bash slurm_prod_array.sh --check -- --pthat-bins 10-20,20-30,30-40 \
  --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both

# 4. a trial (2 tasks x 2 jobs x 15 events), then the campaign (20 GPUs x 40 jobs x 45 events);
#    resubmit the same command to resume. Add your site's -p / -A.
CAMPAIGN=trial NJOBS=2 EVENTS=15 P=2 sbatch --array=0-1 --time=2:00:00 slurm_prod_array.sh -- \
  --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both
CAMPAIGN=pth3_c1 HADRONIZE=1 HAD_SBATCH="-p cpu" sbatch --array=0-19 slurm_prod_array.sh -- \
  --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both

# 5. watch it (any node that sees $WORK)
apptainer exec --bind "$WORK:/work" "$SIF" python3 /opt/glacier/tools/jobmon.py /work/pth3_c1 --njobs 800
```

`PRESET=auau_jet CAMPAIGN=pth3_c1 sbatch --array=0-19 slurm_prod_array.sh` is the same campaign
from `prod_presets.json` (below). `HADRONIZE=1` submits stage 2 by itself: each stage-2 task
starts when its stage-1 task has finished.

### Site setup

- **Apptainer:** the scripts run `apptainer exec` (or `singularity exec`) on each node. A module
  loaded on the login node before `sbatch` usually reaches the job (`sbatch` exports your
  environment), but not where the site starts jobs with a clean environment.
  `MODULES="apptainer"` (several names separated by spaces) makes every task load them in its own
  shell; the scripts set up `module` themselves (Lmod or Environment Modules) and stop with the
  module system's message if a load fails. `HADRONIZE=1` passes it to stage 2.
- **Output, `WORK`:** bound to `/work` in the container, where every task writes. The default is
  `$SCRATCH/xscape_prod`, but many sites name their scratch space differently (NCSA Delta
  `/work/hdd/<project>/$USER`, NERSC `$PSCRATCH`, ...): set `WORK` yourself. Without `$SCRATCH`
  it falls back to `$HOME/xscape_prod`, with a warning; a campaign writes TBs.
- **The pull:** `apptainer pull` builds the ~5 GB image in `APPTAINER_CACHEDIR` and
  `APPTAINER_TMPDIR`: on scratch, they keep it out of a small `$HOME` quota. Where the `.sif`
  then lies (`$HOME`, project space, scratch) does not matter for the jobs.
- **On the nodes:** most sites' Apptainer mounts the `.sif` as it is (setuid, or squashfuse
  unprivileged) and needs no temporary space. Some can't; they convert the whole image into a
  temporary folder for every `apptainer exec` (`INFO: Converting SIF file to temporary
  sandbox...`, ~5 GB and ~1 min each). The scripts handle both:
  - each task points `APPTAINER_TMPDIR` at **the node's own disk**: `NODE_TMP`, by default the
    job's `$SLURM_TMPDIR` or `$TMPDIR`, else `/tmp`, in a folder of its own that is removed at the
    end (also on `scancel` and time-outs). A login-node `APPTAINER_TMPDIR`, which `sbatch` passes
    on, is not used there: it would put the conversions on shared storage. Its free space is in
    the task's output (`node-local temp: … (N GB free)`);
  - **`UNPACK=auto`** (default): if the first exec shows that the site converts, the task unpacks
    the image once into that folder (`apptainer build --sandbox`, needs ~6 GB free) and runs all its
    other container commands from the copy; `UNPACK=1` unpacks at once (no test), `UNPACK=0`
    never. `--check` on the login node says whether the site converts.

  To see what your site does: `srun --time=0:05:00 apptainer exec glacier_prod.sif true` on a
  compute node; the `Converting SIF file` line means it converts.
- **Account, partition:** your site's `sbatch -p … -A …`, or `#SBATCH` lines added to a copy of
  the script; stage 2 takes its own in `HAD_SBATCH`.

**How settings are given.** Every setting is an environment variable (`sbatch` passes your
environment to the job, `--export=ALL`, unless the site turns that off) or a `NAME=VALUE`
argument after the script's name. Everything after `--` goes to every job's driver:

```bash
DRIVER=jet EVENTS=40 sbatch slurm_prod_array.sh -- --reuse 10       # environment
sbatch slurm_prod_array.sh DRIVER=jet EVENTS=40 -- --reuse 10       # the same, as arguments
```

`EXTRA_ARGS="--reuse 10"` (one string, split at spaces) still works as before 1.2.0; it comes
before the options after `--`.

## Drivers: what runs

`DRIVER=` picks the production driver (`run_jobs.sh --driver`); the old `PROD=auau` /
`PROD=oo` are `jet-wake` / `isr`. Each driver brings its own defaults:

| `DRIVER` | runs | default `EVENTS` | GPU | LBT cache | `STAGGER` | stage 2 | default campaign |
|---|---|---|---|---|---|---|---|
| `jet-wake` (default) | `run_prod_jet.py`: the jet and its wake, two hydro legs (background, and background + the jet's deposition) | 45 | yes | yes | 12 | with `--write-particlize` | `AuAu_0_10_jet` |
| `jet` | `run_prod_jet_single.py`: one hydro leg, Matter + LBT with recoils and holes, no wake; Colorless and the bulk in the job | 40 | yes | yes | 12 | – | `single_jet` |
| `jet-wake-2d` | `run_prod_wake_2d.py`: the wake in 2+1D hydro with an eta response (TRENTo, free streaming) | 100 | yes | yes | 0 | – | `wake_2d` |
| `vacuum` | `run_prod_vacuum.py`: the p+p reference, Matter in vacuum, no hydro | 500 | **no** | – | 0 | – | `pp_vacuum` |
| `hydro` | `run_prod.py`: the 3+1D medium alone (FNO training data) | 25 | yes | – | 0 | – | `AuAu_0_10` |
| `isr` | `run_prod_oo_isr.py`: O+O and p+p with ISR (iMATTER), iColored | 60 | yes | with `--eloss matter+lbt` | 0 | the bulk, unless `--no-particlize` | `OO_isr` |

- **`vacuum` needs no GPU.** Its tasks run without `--nv`, one job per CPU (`P` defaults to
  `--cpus-per-task`, one thread each). The script's `#SBATCH --gres=gpu:1` still asks for a GPU:
  submit with `--gres=none` or to a CPU partition (it warns when a GPU was given). p+p is cheap
  (~0.01 s per 200 GeV event on one core): give it large `EVENTS`.
- **The deposition check** after the jobs applies to `jet-wake` only (the drivers that count
  droplets). Every task reports how many of its jobs are complete.
- **Images before GLACIER 1.1.0** have no `run_jobs.sh --driver`: there `jet`, `jet-wake-2d` and
  `vacuum` run through the hydro folder's runner as `PROD_SCRIPT` (with a warning; their files are
  then named `AuAu_0_10_…` unless `TAG_PREFIX`). js-contrib's images (up to v1.9) need
  `EXAMPLE=/opt/X-SCAPE/external_packages/js-contrib/contribs/PyJetscape/example`.

## Setups: XML, grid, presets

| setting | driver option | value |
|---|---|---|
| `XML` | `--user-xml` | the user XML |
| `GRID` | `--grid` | the output grid YAML (not for `vacuum`) |
| `HADRONIZE_XML` | `--hadronize-xml` | the hadronization settings (stage 2 takes it over) |
| `XML_SET` | `--xml-set PATH=VALUE` (repeated) | edits of the user XML, separated by spaces or `;`: `XML_SET="Eloss/Matter/Q0=1.5;Eloss/Lbt/alphas=0.28"`. `jet-wake`, `jet`, `jet-wake-2d`, `isr` |

A value is looked up three ways:

- **a bare name** (`XML=PbPb_0_10_jet.xml`): the image's `/opt/glacier/production/config/`, also
  when a file of that name is in the current folder (the script warns then: write `XML=./my.xml`
  for your own file);
- **a file on the cluster** (`XML=$PWD/xml/my.xml`, `XML=./my.xml`: anything with a `/` that
  exists): its folder is bound read-only into the container (`/glacier_in/N`); under `WORK` it is
  `/work/…`. The path is resolved when each task starts on its node, so the file must be on a
  file system the compute nodes see (`$HOME`, project space, `$SCRATCH`; not the login node's
  `/tmp`). Where a site forbids user binds, put it under `WORK`;
- **anything else with a `/`** (`/xml/my.xml` with `BINDS="$HOME/xml:/xml"`): a path inside the
  container.

Without `CAMPAIGN`, `XML=` names the campaign `<xml name>_<driver>` (`PbPb_0_10_jet` for
`DRIVER=jet XML=PbPb_0_10_jet.xml`). `--check` looks every file up in the image before anything
is submitted. Among the driver's own options (after `--`) a name is relative to the driver's
folder (`../config/X.xml`), as in `run_jobs.sh`.

The image's setups (`config/README.md` in the image has the details):

| file | setup | driver(s) | grid |
|---|---|---|---|
| `AuAu_MCGlauber_MUSIC_0_10_jet.xml` | Au+Au 200 GeV 0–10 % with a jet (the default of the jet drivers) | `jet-wake`, `jet` | default |
| `AuAu_JS_tune_AA22_3d.xml` | Au+Au 200 GeV, JETSCAPE's AA22 on 3D MUSIC (the Au+Au validation) | `jet` | default |
| `AuAu_MCGlauber_MUSIC_0_10_fast.xml` | Au+Au 200 GeV, hydro only (the default of `hydro`) | `hydro` | default |
| `AuAu_SIMS_2d_AA22_v2.xml` | the 2D chain (the default of `jet-wake-2d`) | `jet-wake-2d` | – |
| `PbPb_0_10_jet.xml` | Pb+Pb 5.02 TeV 0–10 % with a jet | `jet-wake`, `jet` | `grid_PbPb.yaml` |
| `PbPb_0_30_ZJet.xml` | Pb+Pb 5.02 TeV 0–30 % Z+jet | `jet-wake` | `grid_PbPb.yaml` |
| `PbPb_0_10_jet_ml-wake.xml` | the settings the LHC wake model was trained on, for `--wake-model` | `jet-wake` | `grid_PbPb.yaml` |
| `OO_MCGlauber_MUSIC_isr.xml` | O+O with ISR (the default of `isr`) | `isr` | default |
| `pp200_isr_rhictune.xml`, `pp200_isr_vacuum.xml` | p+p 200 GeV with ISR | `isr` | default |
| `pp19_200.xml`, `pp19_5020.xml`, `pp19_5020_ZJet.xml`, `pp19_5360.xml` | the PP19 p+p references of the A+A setups at 200 GeV, 5.02 TeV, Z+jet, 5.36 TeV | `vacuum` | – |

The script warns (and runs anyway) where a setup and driver don't fit: `vacuum` with an A+A XML
(it would run Matter in vacuum with the A+A Q0, not PP19's), an ISR setup outside `isr`, a 3D
setup in `jet-wake-2d`, a Pb+Pb, O+O or Ne+Ne XML without its grid, a jet setup in `hydro`.

**`TAG_PREFIX`** names the files (`<prefix without _seed>_<campaign>_…`); without it the runner
takes the job XML's system (`PbPb_0_10_jet_seed`, `OO_isr_seed`, …). One prefix per task directory.

**Presets.** `PRESET=` takes a production of `prod_presets.json` (the file `prodwizard.py` plans
with): its driver, driver options, `EVENTS`, `STAGGER`, LBT cache and `TAG_PREFIX`, under
whatever you set yourself, and the preset's name as the default campaign. The file next to the
script is used if there is one (or `PRESETS=FILE`), else the image's.

| `PRESET` | driver | what |
|---|---|---|
| `auau_jet` | `jet-wake` | Au+Au, 3 pT̂ windows × 5 jets, \|y\| < 0.6, pair + particlize files (45 events) |
| `auau_particlize_only` | `jet-wake` | the same, particlize files only (2.5× less disk) |
| `auau_hadrons_only` | `jet-wake` | the same, hadron files in the job (no stage 2) |
| `oo_hadrons` | `isr` | O+O, hadron files only (60 events) |
| `oo_full` | `isr` | O+O, all files |
| `pbpb_zjet` | `jet-wake` | Pb+Pb 0–30 % Z+jet, 6 windows × 4 jets, hadrons in the job (96 events, `TAG_PREFIX=PbPb_0_30_seed`) |

## Driver options and events per job

Everything after `--` (and `EXTRA_ARGS`) goes to every job unchanged: `--pthat-bins`,
`--write-particlize`, `--hadrons-only`, `--reuse`, `--bulk-hadrons`, …; each driver's README
in the image lists them (`/opt/glacier/production/prod_*/README.md`).

**Events per job and the reuse.** A background (one hydro event) is shared by several jet
events, and every background must get its full share, so `EVENTS` must be a multiple of the
reuse. The script checks it before submitting (the driver would refuse in every job):

| driver | reuse | `EVENTS` a multiple of |
|---|---|---|
| `jet-wake`, `jet-wake-2d` | `--reuse N`, or with `--pthat-bins` K windows × `--jets-per-bin` J (then no `--reuse`) | N, or K × J |
| `jet` | `--reuse N`; `--pthat-bins` K windows | N and K |
| `vacuum` | – | K windows |
| `isr` | `--reuse N` | N |

`jet-wake` reuses its first hydro leg (the background, MUSIC_1) for those events; the second
leg runs for every jet, since it carries that jet's deposition. Its cost per event goes as
(1 + 1/N)/2 of a full pair, so the campaign setting (3 windows × 5 jets, reuse 15) runs at
~0.53 of it. The one-leg `jet` driver saves the whole hydro for N − 1 of N events.

## Resources per GPU

The script's `#SBATCH` lines ask for `--gres=gpu:1 --cpus-per-task=20 --mem=96G --time=24:00:00`
per task with `P=10`: an A100's or A40's share of a node for Au+Au `jet-wake`. For other GPUs and
productions pass `P` and the `sbatch` options.

**Threads per job.** By default the task's CPUs are shared equally: `OMP_NUM_THREADS =
cpus-per-task / P`, rounded down (20 / 10 = 2; `vacuum`: 1). `OMP_THREADS=N` sets it instead,
also above the equal share: on the 3090 box 10 jobs × 3 threads on 24 hardware threads ran best,
since a job keeps ~1 core busy on average and only its OpenMP bursts (string deposition,
freeze-out search, parallel showers) use more. The script notes such oversubscription and warns
below 2 threads per job. Threads are not pinned; `OMP_WAIT_POLICY=passive` lets idle ones sleep.
A SLURM "CPU" is often a hardware thread (hyperthreading): `--cpus-per-task=24` can be 12 cores.

Au+Au `jet-wake` in the campaign setting, O+O (`isr`, hadron files) and Pb+Pb `jet-wake`, per
GPU (**extrapolated** from 2 × RTX 3090 and the GB10; none of these GPUs measured):

| GPU | `P` Au+Au | `--cpus-per-task` | `--mem` Au+Au | `--mem` O+O | events/h per GPU, Au+Au | O+O | `P` Pb+Pb (same `--mem` as Au+Au) | Pb+Pb |
|---|---|---|---|---|---|---|---|---|
| (RTX 3090, measured) | 10 | 12 physical | ~53 GB used | | 1,080 | 6,900 | 4 (Z+jet, ~40 GB used) | 280–390 (Z+jet) |
| V100 | 8 | 12–16 | 64G | 24G | 700–950 | 4,200–5,700 | 5 | 250–350 |
| A40 | 10–12 | 16–24 | 90–100G | 32G | 1,100–1,400 | 7,000–8,500 | 7–8 | 350–550 |
| A100 | 10–12 | 16–24 | 90–100G | 32G | 1,000–1,500 | 6,000–8,800 | 7–8 | 350–550 |
| L40S | 18–22 | 24–32 | 135–165G | 48G | 2,000–2,900 | 12,000–17,000 | 11–14 | 550–950 |

**Pb+Pb, how the estimate is made** (`PbPb_0_30_ZJet.xml` or `PbPb_0_10_jet.xml` with
`grid_PbPb.yaml`; best estimates, only the 3090 row measured):

- *Measured:* on the 3090 box, Pb+Pb Z+jet (6 windows × 4 jets, hadrons in the job) at 4 jobs
  per GPU ran 554–770 events/h for both GPUs, with an 80 GB host peak for 8 jobs. On the GB10 a
  Pb+Pb job costs **2.1×** the time and CPU of an Au+Au job per event, and its hydro box has
  2.4× the cells (docs/notes/BENCHMARK_PbPb_vs_AuAu.md).
- *Memory sets `P`:* ~9–10 GB per job on a discrete GPU (the 3090 box; 14–16 GB on the GB10,
  whose unified memory counts the hydro's GPU arrays). Plan **11 GB per job** with SLURM's page
  cache, plus 8 GB per node: `P` ≈ (`--mem` − 8 GB) / 11 GB, so the Au+Au `--mem` holds about
  half the jobs.
- *Rate:* a loaded Pb+Pb job does ~50–70 events/h (Au+Au's ~108 at 10 jobs per 3090, / 2.1; the
  3090 measurement, 70–95 per job at only 4 jobs per GPU, is the upper end), so `P` × 50–70,
  capped at the Au+Au GPU rate / 2.3 (V100: ~300–410). With half the jobs the cores are not the
  limit: fewer `--cpus-per-task` would do (2–3 per job).
- *0–10 % against Z+jet's 0–30 %:* central events have larger and longer-lived fireballs;
  expect somewhat fewer events/h with `PbPb_0_10_jet.xml` (~20 %, a guess) at the same memory.
  The pair file with `--write-particlize` adds disk, not much time (Au+Au: ±5–10 %).
- The Z+jet campaign's Delta share (`tools/zjet/zjet_slurm_campaign.sh`: A40, 16 cores, 58 GB,
  `P=3`) is ~150–300 events/h on this scaling.

- **Host memory per job:** Au+Au `jet-wake` ~7 GB (5 GB with `--particlize-only`), Pb+Pb ~9–10 GB
  on a discrete GPU (plan 11; 14–16 GB on the GB10),
  O+O ~1.5 GB; plus ~8 GB per node and 10–15 % for the page cache SLURM counts. If tasks are
  killed near the limit, raise `--mem` rather than lowering `P`. The other drivers have not been
  sized on a cluster: run a short trial and read the task's MaxRSS (`sacct -j ID -o MaxRSS`).
- **Time:** ~25 s per Au+Au event in a job sharing its GPU with 9 others (3090 class; ~2× on a
  V100), ~4 s per O+O event. A task that runs out of time resumes when you submit the same
  command again.
- **Disk:** 0.24 GB per Au+Au event with pair + particlize files; one fast GPU can write ~0.7 TB/h.
  Use `--particlize-only` unless the hydro history is needed.
- **Before a large campaign:** a 20–30 min sweep of `P` (e.g. 8, 12, 16) on the first node.
  If the GPU stays below ~75 % busy while the cores are full, more cores per GPU pay, more jobs
  don't.

Launch settings, the script's defaults (none changes the output):

| setting | default | |
|---|---|---|
| `MUSIC_CUDA_SYNC` | `block` | the host sleeps while it waits for the GPU: ~30 % less CPU per event |
| `LBT_CACHE` | `/work/lbt_cache/lbt_tables_v1.bin` (jet drivers, `isr --eloss matter+lbt`) | LBT's 0.66 GB of tables, shared read-only by all jobs of a node: −0.6 GB and 6–11 s per job; the first job writes it. `none`: off. Node-local: `BINDS=/tmp:/nodetmp LBT_CACHE=/nodetmp/lbt_tables_v1.bin`. Where arm64 and amd64 nodes share `WORK`, one file per architecture |
| `STAGGER` | 12 (`jet-wake`, `jet`), else 0 | seconds between the first `P` jobs' starts, so their memory peaks don't coincide |
| `USE_MPS` | 0 | 1: `run_jobs.sh --mps`, +5–12 % where it works; never tried on a cluster, not assured in containers. If the site runs MPS (`--gres=mps`), leave it 0 |

## Seeds

- **`SEED_MODE=registry`** (default): every job draws a new seed, checked against
  `WORK/CAMPAIGN/seeds_used.tsv`, which all tasks share under a file lock. That lock must hold
  across nodes: the script reads `WORK`'s mount options and stops on node-local or missing locks
  (Lustre `localflock`/`noflock`; NFS `nolock`, `local_lock=flock|all`), and if a test lock fails.
- **`SEED_MODE=ranges`:** task `t` runs seeds `SEED_BASE + t × NJOBS` … `+ NJOBS − 1`; no lock
  needed. Keep the ranges of different campaigns apart yourself (`SEED_BASE=100001` for the next).
- **Paired comparisons** (two settings or drivers on the same collisions, e.g. `jet` against
  `jet-wake`, or an `XML_SET` variation): two campaigns with `SEED_MODE=ranges` and the **same**
  `SEED_BASE`, `NJOBS` and `--array`. Campaigns meant as more statistics must use different seeds.

## The campaign's settings: campaign.env

The first task writes `WORK/CAMPAIGN/campaign.env`: the driver, events per job, the driver's
options, the checksum of every input file (XML, grid, hadronization XML), `TAG_PREFIX`, the seed
mode and the image build. **Every later task and resubmission compares its own settings with
it and stops on a difference**, with the lines that differ: the runner skips a finished job by
its seed and event count alone, so another XML or option would otherwise mix into the campaign
unnoticed. `NJOBS`, `P`, `--array` and the resources may change. To go on anyway,
`MANIFEST=warn` (only say so) or `MANIFEST=off`; for new settings, use a new `CAMPAIGN`.
Campaigns started before 1.2.0 get the file at their first resubmission. Stage 2 reads the
driver, the input binds and the hadronization XML from it. The runner inside each task also
writes its own `WORK/CAMPAIGN/tNNN/campaign.env` in the same format (as local and 2-GPU runs
do), so every campaign, local or SLURM, has its settings in a `campaign.env`.

## Stage 2: hadronization on CPUs

`slurm_hadronize.sh` task `t` runs `run_hadronize.py` on `WORK/CAMPAIGN/t<ttt>/` (a task without its
directory does nothing), `P` processes at once (default: `--cpus-per-task`, one thread each), in
the same image without a GPU.

```bash
CAMPAIGN=pth3_c1 sbatch --array=0-19 slurm_hadronize.sh
CAMPAIGN=pth3_c1 HAD_ARGS="--oversample 400 --oversample-bg per-pthat-bin --n-frag 50 \
  --keep-bits-p 12 --keep-bits-x 8" sbatch --array=0-19 slurm_hadronize.sh
CAMPAIGN=pth3_c1 bash slurm_hadronize.sh --check            # run_hadronize.py's plan for task 0
```

| setting | default | |
|---|---|---|
| `SIF`, `WORK`, `CAMPAIGN`, `MODULES`, `NODE_TMP`, `UNPACK` | as stage 1 | |
| `DRIVER` | the campaign's (`campaign.env`), else `jet-wake` | `jet-wake`: all three tags; `isr`: the O+O bulk (`--tags bulk_bg`). `PROD=auau`/`oo` as before |
| `P`, `THREADS` | cpus-per-task / `THREADS`, 1 | processes at once, `OMP_NUM_THREADS` per process |
| `HAD_ARGS` | `jet-wake`: `--oversample 400 --n-frag 50 --keep-bits-p 12 --keep-bits-x 8`; `isr`: `--tags bulk_bg --oversample 100` | `hadronize.py`'s options. **The same for the whole campaign:** complete files are skipped whatever settings made them. Add `--oversample-bg per-pthat-bin` (per-window analyses) or `--correlated` (jet − background with fewer oversamples). Stage 1's `HADRONIZE_XML` is added as `--hadronize-xml` unless given here |
| `INPUTS` | the task's directory | directories, particlize files or quoted globs, as `/work/…` paths |
| `BINDS` | | more binds (stage 1's input folders come from `campaign.env`) |
| `DRY_RUN` | 0 | 1 (`--dry-run`): print the command; 2 (`--check`): also `run_hadronize.py --dry-run` in the image |

`#SBATCH --cpus-per-task=16 --mem=32G --time=12:00:00`: ~1.6 GB per process (1.7 GB with
2000-sample backgrounds); Au+Au, both legs at 500 oversamples, ~10.6 s per event and process
(8.8 s with `--correlated`): one process does ~340 events/h, so ~6–7 cores keep up with
2,000 events/h of stage 1.

**Chained to stage 1:** with `HADRONIZE=1` the first stage-1 task submits `slurm_hadronize.sh`
for the same array with `--dependency=aftercorr:<stage-1 job>`, so stage-2 task `t` starts as
soon as stage-1 task `t` has finished successfully. `HAD_SBATCH` takes its `sbatch` options
(`"-p cpu -A abc --mem=48G"`), `HAD_ARGS` its hadronization options; the job ids go to
`WORK/CAMPAIGN/stage2_jobs.txt`. The script is looked for next to `slurm_prod_array.sh` in the
folder `sbatch` was run from (or its `tools/`), else `HAD_SCRIPT=`. A stage-1 task that fails
leaves its stage-2 task never runnable (`--kill-on-invalid-dep=yes` cancels it); when you
resubmit stage 1, `scancel` the old stage-2 job first. Only `jet-wake` with `--write-particlize`
and `isr` (without `--no-particlize`) have a stage 2; the other drivers hadronize in the job.

## Checking before and after

- **`--dry-run`** (`DRY_RUN=1`, on the login node): checks the settings and prints task
  `SLURM_ARRAY_TASK_ID`'s (default 0) settings and container command, and stage 2's `sbatch`
  with `HADRONIZE=1`. Nothing is created, neither the image nor apptainer is needed.
- **`--check`** (`DRY_RUN=2`): also asks the image: the driver, every input file (`XML`, `GRID`,
  …, `--user-xml` among the options), `TAG_PREFIX` support, `campaign.env` (does this submission
  match?), and the runner's own `--dry-run`, the first jobs' driver commands and file names.
  Creates nothing (a temporary `/work` if `WORK` doesn't exist).
- **Each task's output** (`xscape_prod_<job>_<task>.out`) starts with its settings, the user XML,
  the driver's options and the GPU, and ends with `jobs complete: N of NJOBS` and, for
  `jet-wake`, the deposition check.
- **Watching:** `apptainer exec --bind "$WORK:/work" "$SIF" python3 /opt/glacier/tools/jobmon.py
  /work/CAMPAIGN --njobs N` (done / running / failed, events/h, ETA, failed jobs with their last
  log lines; `--watch`, `--all`).
- **The deposition check over the whole campaign:** once in ~250 `jet-wake` jobs all events of one
  job lost almost no jet energy, with no warning in the log.
  `apptainer exec --bind "$WORK:/work" "$SIF" python3 /opt/glacier/tools/check_deposition.py /work/CAMPAIGN`
  flags such jobs (exit code 1); move a flagged job's files (`<stem>.*`) away and resubmit.
- **In a job's log** (`WORK/CAMPAIGN/t<ttt>/<stem>.log`): `[MUSIC-GPU] CUDA device: …` (the GPU
  is used; `No CUDA device found` means ~7–10× slower and different output: don't mix it in),
  `host sync: block`, `LBT: tables mapped read-only from …`.

## All settings

`slurm_prod_array.sh`; environment variables or `NAME=VALUE` arguments before `--`.

| setting | default | |
|---|---|---|
| `SIF` | `$HOME/glacier_prod.sif` (`$HOME/xscape_prod.sif` if only that exists) | the image |
| `WORK` | `$SCRATCH/xscape_prod` (`$HOME/…` without `$SCRATCH`, with a warning) | bound to `/work`: writable, the same for all tasks; the output |
| `MODULES` | | modules each task loads first, e.g. `apptainer` ([site setup](#site-setup)) |
| `NODE_TMP` | `$SLURM_TMPDIR`, `$TMPDIR`, `/tmp` | the node-local folder for Apptainer's temporary files and the unpacked image |
| `UNPACK` | `auto` | unpack the image once per task: `auto` where the site converts the SIF on every exec, `1` always, `0` never |
| `DRIVER` | `jet-wake` | [the driver](#drivers-what-runs); `PROD=auau`/`oo` is `jet-wake`/`isr` |
| `PRESET`, `PRESETS` | | [a production of `prod_presets.json`](#setups-xml-grid-presets), and that file |
| `XML`, `GRID`, `HADRONIZE_XML` | the driver's | `--user-xml`, `--grid`, `--hadronize-xml`: a config name, a file here, or a container path |
| `XML_SET` | | `--xml-set PATH=VALUE` edits, separated by spaces or `;` |
| `CAMPAIGN` | from `XML`, the preset, or the driver | task `t` writes `WORK/CAMPAIGN/t<ttt>/`, campaign name `CAMPAIGN_t<ttt>` |
| `TAG_PREFIX` | the job XML's system | file prefix ending in `_seed`, e.g. `PbPb_0_30_seed` |
| `P` | 10 (`vacuum`: `--cpus-per-task`) | jobs at once per task |
| `OMP_THREADS` | `--cpus-per-task` / `P` | `OMP_NUM_THREADS` per job ([threads per job](#resources-per-gpu)) |
| `NJOBS`, `EVENTS` | 40; per driver | jobs (files) per task, events per job |
| `SEED_MODE`, `SEED_BASE` | `registry`, 1 | [seeds](#seeds) |
| `MUSIC_CUDA_SYNC`, `LBT_CACHE`, `STAGGER`, `USE_MPS` | `block`, per driver, per driver, 0 | [launch settings](#resources-per-gpu) |
| `CHECK_DEPOSITION` | 1 for `jet-wake` | the per-task deposition check |
| `MANIFEST` | `check` | [`campaign.env`](#the-campaigns-settings-campaignenv): `check`, `warn`, `off` |
| `HADRONIZE`, `HAD_SBATCH`, `HAD_ARGS`, `HAD_SCRIPT` | 0 | [stage 2 chained](#stage-2-hadronization-on-cpus) |
| `BINDS` | | more binds, `host:container[,…]` |
| `EXTRA_ARGS` | | driver options as one string (before 1.2.0); the options after `--` come after it |
| `DRY_RUN` | 0 | 1 (`--dry-run`), 2 (`--check`) |
| `EXAMPLE` | `/opt/glacier/production` | the image's production folder (js-contrib images: theirs) |

## Examples

```bash
# Au+Au jets and wakes, the campaign setting, stage 2 chained (20 A100/A40)
CAMPAIGN=pth3_c1 PRESET=auau_jet HADRONIZE=1 HAD_SBATCH="-p cpu" sbatch --array=0-19 slurm_prod_array.sh

# the same on V100s: 8 jobs per GPU on 16 cores
CAMPAIGN=pth3_v100 PRESET=auau_jet P=8 sbatch --array=0-19 --cpus-per-task=16 --mem=64G slurm_prod_array.sh

# Pb+Pb 0-10 % jets and wakes, particlize files only (plan 11 GB per job: 8 jobs in the 96G)
XML=PbPb_0_10_jet.xml GRID=grid_PbPb.yaml P=8 sbatch slurm_prod_array.sh -- \
  --write-particlize both --particlize-only

# Pb+Pb 0-30 % Z+jet, hadrons in the job (A40: 3 jobs per GPU, 58 GB)
CAMPAIGN=zjet_c00 PRESET=pbpb_zjet P=3 SEED_MODE=ranges SEED_BASE=1 \
  sbatch --array=0-9 --cpus-per-task=16 --mem=58G slurm_prod_array.sh

# ... and its p+p reference: the same hard process, PP19's Matter, on CPUs
DRIVER=vacuum XML=pp19_5020_ZJet.xml CAMPAIGN=zjet_pp EVENTS=6000 \
  sbatch --gres=none --cpus-per-task=32 --mem=32G slurm_prod_array.sh -- \
  --pthat-bins 20-30,30-35,35-45,45-55,55-70,70-200 --lepton-ptmin 20 --lepton-etamax 2.5

# one hydro leg, 20 jets per hydro event (no wake): jet and hadron suppression
DRIVER=jet XML=AuAu_JS_tune_AA22_3d.xml EVENTS=200 CAMPAIGN=aa22 SEED_MODE=ranges SEED_BASE=1 \
  sbatch --array=0-9 slurm_prod_array.sh -- --reuse 20

# an energy-loss variation of it on the same collisions (the same seeds, NJOBS and --array)
DRIVER=jet XML=AuAu_JS_tune_AA22_3d.xml EVENTS=200 CAMPAIGN=aa22_q0_15 SEED_MODE=ranges SEED_BASE=1 \
  XML_SET="Eloss/Matter/Q0=1.5" sbatch --array=0-9 slurm_prod_array.sh -- --reuse 20

# your own XML from this machine (bound read-only)
DRIVER=jet-wake XML=$PWD/xml/PbPb_0_30_mine.xml GRID=grid_PbPb.yaml TAG_PREFIX=PbPb_0_30_seed \
  sbatch slurm_prod_array.sh -- --write-particlize both

# the 2+1D wake
DRIVER=jet-wake-2d EVENTS=100 sbatch slurm_prod_array.sh -- --fs-gpu

# hydro only (FNO training data), a narrower grid
DRIVER=hydro GRID=grid_x10_eta2p5.yaml CAMPAIGN=hydro_eta2p5 sbatch slurm_prod_array.sh

# O+O with ISR, hadron files only (12 jobs per A40)
PRESET=oo_hadrons CAMPAIGN=OO_c1 P=12 sbatch --cpus-per-task=16 --mem=32G slurm_prod_array.sh

# O+O with ISR, all files, then its bulk in stage 2
DRIVER=isr CAMPAIGN=OO_c2 HADRONIZE=1 sbatch --mem=40G slurm_prod_array.sh
```

## Troubleshooting

| symptom | cause and fix |
|---|---|
| `EVENTS=… is not a multiple of …` | the reuse: [events per job](#driver-options-and-events-per-job) |
| `… differs from this submission's` | `campaign.env`: [one campaign, one set of settings](#the-campaigns-settings-campaignenv) |
| `not found in the container` | an `XML`/`GRID` name not in the image's `config/`, or a file that is not on this machine; `--check` shows it before submitting |
| `file locks don't hold across nodes` | `WORK`'s file system: `SEED_MODE=ranges`, or a `WORK` with cluster-wide locks |
| `Read-only file system: …/seeds_used.tsv` | `WORK` (or a path in `BINDS`) not writable |
| `No CUDA device found` in a log | no GPU in the container: `--gres=gpu:1` and `--nv` (the script adds it for GPU drivers) |
| `kernel launch … no kernel image is available` | the image lacks this GPU's architecture (V100 with `cu130`): use `cu124`/`cu126`; discard that output |
| tasks killed (OOM) | raise `--mem` 10–15 % (page cache), use the LBT cache and the stagger, or lower `P` |
| `--mps: could not start the MPS daemon` | MPS doesn't work here: `USE_MPS=0` |
| a vacuum task holds a GPU | submit with `--gres=none` or to a CPU partition |
| stage-2 job pending with `DependencyNeverSatisfied` | its stage-1 task failed: fix and resubmit stage 1, then stage 2 by hand |
| `neither apptainer nor singularity found` | load its module: `ml apptainer` before `sbatch`, or `MODULES=apptainer` |
| `module load … failed` / `no module command here` | the site's module name (`module spider apptainer`), or load it before `sbatch` and leave `MODULES` empty |
| `WORK is $HOME/xscape_prod` | set `WORK` to the site's scratch space |
| `INFO: Converting SIF file to temporary sandbox` in a task's output | the site's Apptainer can't mount the SIF; with `UNPACK=auto` the task then unpacks it once ([on the nodes](#site-setup)) |
| `UNPACK: … needs ~6 GB` / `could not unpack` | `NODE_TMP=` a node-local folder with space, or `UNPACK=0` (every exec converts again) |
| `unknown setting` / `unknown argument` | settings are `NAME=VALUE` before `--`; the driver's options go after `--` |

## Tested

`MODULES` with a stand-in module system (found through `MODULESHOME`): a load, an unknown
module, no module command. The node-local temporary folder and `UNPACK` with an `apptainer`
stand-in that converts like such a site (Apptainer's message, `build --sandbox`): the image
unpacked once per task (stage 1 and 2), every later exec from the copy, the folder removed at
the end and on SIGTERM. 2026-12-11 on 2 × RTX 3090 without SLURM, with a stand-in for `apptainer` that ran each command in
Docker with the released images (`cu124-v1.1.0`, and `cu124-v1.0.0` for the older layout) and a
stand-in for `sbatch`: `--check` for every driver; real campaigns of `vacuum` (pp19_200, 2 × 20
events), `jet-wake` (1 event with `--write-particlize both`, `HADRONIZE=1`, then
`slurm_hadronize.sh` on its particlize file), and `jet` with a local XML bound read-only,
`XML_SET` and `--reuse 2`; a resubmission (finished jobs skipped) and one with other settings
(refused). The seed checks and the lock tests are as before 1.2.0 (stand-ins for `findmnt` and
`flock`, 2026-10-13). **Not yet run on a real SLURM cluster.**
