# Clusters, GPUs and monitoring

A production job keeps a GPU only partly busy: much of an event is host work (string deposition, Matter and LBT, the freeze-out search, writing). So a GPU needs several jobs at once, and **the cores and host memory per GPU, not the GPU, usually set the rate**. This page covers running at scale with the production container: the launch settings, SLURM arrays with Apptainer, several GPUs in one machine, watching a campaign with `jobmon.py`, and what to do when a run goes wrong. The single-machine commands are on the production pages ([Au+Au jets](https://glacier-hic.github.io/glacier/run/auau-jet/index.md), [Au+Au jets in one stage](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md)).

## Sizing: jobs, cores, memory

For the Au+Au jet production with the current code, per job:

|             |                                                                                          |
| ----------- | ---------------------------------------------------------------------------------------- |
| host memory | **plan 7 GB per job** (5 GB with `--particlize-only`), plus ~8 GB per node; Pb+Pb ~16 GB |
| cores       | ~1 core busy on average, with OpenMP bursts: **2–3 threads per job**                     |
| GPU memory  | ~1 GB per job: a 16 GB V100 holds 8–10 jobs                                              |
| disk        | 0.243 GB per event with pair + particlize files                                          |

An O+O job needs ~1.5 GB and, with 10 oversamples in the job, ~6 core-s per event. So set the number of jobs per GPU from the cores and memory a GPU gets: about cores / 2–3, and about (memory − 8 GB) / 7 GB. Lower the number of jobs where a node gives a GPU less, not the threads per job below 2. The measured and extrapolated rates per GPU type (V100, A40, A100, L40S, RTX 3090, GB10, M3 Max) are in [GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/index.md).

**Before a large campaign**, on the first node: a 20–30 min sweep of the jobs per GPU (e.g. 8, 12, 16) at the planned cores. Record events/h by makespan, the GPU use (`nvidia-smi dmon -s u`) and the memory peak. If the GPU stays below ~75 % busy while the cores are full, more cores per GPU pay, more jobs don't.

## Launch settings

None of these changes the output; together they decide how many jobs fit and how fast they run.

| setting                   | how                                               | why                                                                                                                                                         |
| ------------------------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| jobs per GPU              | `run_jobs.sh -j P`                                | the GPU needs several jobs to stay busy (10 on an RTX 3090 with 12 cores per GPU)                                                                           |
| threads per job           | `OMP_NUM_THREADS` ≈ cores per GPU / P, at least 2 | more threads than cores oversubscribe them                                                                                                                  |
| `OMP_WAIT_POLICY=passive` | environment                                       | idle OpenMP threads sleep instead of spinning                                                                                                               |
| `MUSIC_CUDA_SYNC=block`   | environment                                       | the host sleeps while it waits for the GPU: ~30 % less CPU per event at the same throughput                                                                 |
| `MUSIC_CUDA_SYNC=poll`    | environment, instead of `block` (after 1.4.0)     | only for one job per GPU on a GB10: the blocking wait returns late there, a jet event 3.44 → 2.87 s. No gain on a discrete GPU or with jobs sharing the GPU |
| `LBT_TABLE_CACHE=FILE`    | environment; FILE in a bound, writable directory  | all jobs map one read-only copy of LBT's 0.66 GB of tables: −0.6 GB and 6–11 s of start-up per job. The first job writes it                                 |
| `--stagger S`             | `run_jobs.sh` option                              | the first P jobs start S s apart, so their memory peaks don't coincide (12 for 8–10 jobs per GPU)                                                           |
| `--mps`                   | `run_jobs.sh` option, CUDA only                   | the jobs share the GPU through CUDA MPS: +5–12 % where it works                                                                                             |

Parallel showers (`--eloss-threads -1`, X-SCAPE `<Eloss><nThreads>`; the default of the O+O ISR driver, off in the Au+Au drivers) use the same `OMP_NUM_THREADS`: the showers start after the hydro, so the budget is not exceeded. Set `OMP_NUM_THREADS` for O+O jobs: unset, each job runs its showers on all cores of the node. Unlike the settings above they change the output (the showers of a seed), so they are a campaign choice, not a launch setting.

CUDA MPS in containers

MPS is not assured inside containers (on the GB10 the daemon does not start in one) and has never been tried on a cluster: run without it first, and test with `nvidia-cuda-mps-control -d; echo $?` inside the container. Two daemons in one container hang the second GPU's jobs. If the site runs MPS itself (`--gres=mps`), don't add `--mps`.

In Docker pass the variables with `-e`, in Apptainer with `--env A=1,B=2`. On a Mac the same rule holds without MPS: `OMP_NUM_THREADS=5 OMP_WAIT_POLICY=passive KMP_BLOCKTIME=0 ./run_jobs.sh -j 3 …` (or `glacier-run-jobs --driver jet-wake -j 3 …`) on a 16-core M3 Max.

## SLURM: one GPU per array task

[`tools/slurm_prod_array.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/slurm_prod_array.sh) runs a campaign as a job array in the production container: each task gets one GPU and runs `P` jobs on it with the launch settings above, with any production driver. [`tools/slurm_hadronize.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/slurm_hadronize.sh) is stage 2 on CPU nodes. SLURM gives whole GPUs, and only jobs in one allocation can share a GPU, so one SLURM job per production job would leave the GPUs mostly idle.

The complete guide, with every setting, the resources per GPU type and examples for each production, is [`tools/README_SLURM.md`](https://github.com/glacier-hic/glacier/blob/main/tools/README_SLURM.md). Copy the two scripts and that README to the cluster: nothing else from a checkout is needed, the drivers, XMLs and tools are in the image.

**1. Set up the site and pull the image** once, on a login node. Apptainer is a module on most clusters (`module spider apptainer`; the name may differ); `MODULES=apptainer` makes every task load it in its own shell too. The pull's cache and the output belong on scratch, not in `$HOME` (`WORK` is bound to `/work` and gets the campaign's files; sites name their scratch space differently, so set it yourself). A `.sif` holds one CPU architecture; on x86 login nodes with arm64 GPU nodes such as GH200, add `--arch arm64`:

```bash
ml apptainer
export MODULES=apptainer WORK=$SCRATCH/xscape_prod
export APPTAINER_CACHEDIR=$SCRATCH/.apptainer APPTAINER_TMPDIR=$SCRATCH/.apptainer/tmp
mkdir -p $APPTAINER_TMPDIR                 # for the pull; the jobs use the node's own disk
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126-<date>-<commit>
export SIF=$PWD/glacier_prod.sif
```

On the compute nodes each task points `APPTAINER_TMPDIR` at the node's own disk (`NODE_TMP`, default the job's `$SLURM_TMPDIR` or `$TMPDIR`, else `/tmp`) and removes its folder at the end. Most sites mount the `.sif` as it is; where a site's Apptainer converts it into a temporary folder on every exec (`INFO: Converting SIF file to temporary sandbox...`, ~5 GB and ~1 min each), the task unpacks it once there and runs from the copy (`UNPACK=auto`, the default; `UNPACK=1` at once, `0` never). `--check` says which kind your site is.

**2. Make the LBT table cache once** with one 1-event job (otherwise 20 tasks starting together each write their own copy; add your site's `-p`/`-A`):

**From any folder:**

```bash
mkdir -p $WORK/lbt_cache
srun --gres=gpu:1 --cpus-per-task=4 --mem=16G --time=0:20:00 \
  apptainer exec --nv --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --bind "$WORK:/work" "$SIF" \
  glacier-prod jet-wake --events 1 --seed 1 --outdir /work/lbt_cache/init \
    --seed-registry none 2>&1 | grep "LBT:"
rm -r $WORK/lbt_cache/init                 # the test event, not needed
```

**In the production folder:**

```bash
PROD=/opt/glacier/production/prod_jet
mkdir -p $WORK/lbt_cache
srun --gres=gpu:1 --cpus-per-task=4 --mem=16G --time=0:20:00 \
  apptainer exec --nv --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --pwd "$PROD" --bind "$WORK:/work" "$SIF" \
  python run_prod_jet.py --events 1 --seed 1 --outdir /work/lbt_cache/init \
    --seed-registry none 2>&1 | grep "LBT:"
rm -r $WORK/lbt_cache/init                 # the test event, not needed
```

The `grep` shows `LBT: wrote the table cache /work/lbt_cache/lbt_tables_v1.bin`. Where arm64 and amd64 nodes share a file system, keep one file per architecture (`LBT_CACHE=/work/lbt_cache/lbt_tables_v1_arm64.bin`).

**3. Check, try, run.** `--dry-run` prints a task's settings and container command on the login node; `--check` also asks the image (the driver, every input file, the first jobs' commands). Everything after `--` goes to every job's driver:

```bash
ARGS="--pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 --write-particlize both"
CAMPAIGN=pth10-40_eta06_c2 bash tools/slurm_prod_array.sh --check -- $ARGS

# trial: 2 tasks, 2 jobs of 15 events each
CAMPAIGN=trial NJOBS=2 EVENTS=15 P=2 sbatch --array=0-1 --time=2:00:00 tools/slurm_prod_array.sh -- $ARGS

# the campaign: 20 tasks x 40 jobs x 15 events = 12,000 events on 800 backgrounds,
# stage 2 submitted with it (each stage-2 task starts when its stage-1 task has finished)
CAMPAIGN=pth10-40_eta06_c2 NJOBS=40 EVENTS=15 HADRONIZE=1 HAD_SBATCH="-p cpu" \
  sbatch --array=0-19 tools/slurm_prod_array.sh -- $ARGS
```

`PRESET=auau_jet` takes the same driver options (and 45 events per job) from `tools/prod_presets.json`, the presets of [`prodwizard.py`](https://glacier-hic.github.io/glacier/reference/tools/index.md). The defaults, `P=10` jobs per GPU with `--gres=gpu:1 --cpus-per-task=20 --mem=96G`, are an A100's or A40's share of a node; for other GPUs pass `P` and the `sbatch` options (e.g. V100s: `P=8 … sbatch --cpus-per-task=16 --mem=64G`). Pb+Pb jobs need ~11 GB each (plan): about half as many per GPU at the same `--mem`, ~350–550 events/h on an A40 or A100 (estimate; the table per GPU type is in `README_SLURM.md`). The script sets `OMP_NUM_THREADS = cpus / P` itself, the CPUs shared equally (and warns below 2); `OMP_THREADS=3` sets it instead, also above the share (10 jobs × 3 threads on 24 hardware threads ran best on the 3090 box). At the 3090's measured rate, that 12,000-event campaign is ~11 GPU-hours, ~2.9 TB of stage-1 files and ~0.9 TB of hadrons.

### Drivers and setups

`DRIVER=` picks what runs (`run_jobs.sh --driver`), with its own defaults; `XML=`, `GRID=` and `HADRONIZE_XML=` pick the setup by its name in the image's `config/`, or a file of yours given with a path (`XML=./my.xml`, `XML=$HOME/xml/my.xml`: its folder is bound read-only into the container; it must be on a file system the compute nodes see; a bare name is always the image's, with a warning if a file of that name is in the current folder), and `XML_SET=` edits it (`--xml-set`):

| `DRIVER`                          | runs                                      | `EVENTS` | GPU                               | LBT cache                 | stage 2                   |
| --------------------------------- | ----------------------------------------- | -------- | --------------------------------- | ------------------------- | ------------------------- |
| `jet-wake` (default; `PROD=auau`) | the jet and its wake, two hydro legs      | 45       | yes                               | yes                       | with `--write-particlize` |
| `jet`                             | one hydro leg, recoils and holes, no wake | 40       | yes                               | yes                       | –                         |
| `jet-wake-2d`                     | the wake in 2+1D hydro                    | 100      | yes                               | yes                       | –                         |
| `vacuum`                          | the p+p reference                         | 500      | **no**: submit with `--gres=none` | –                         | –                         |
| `hydro`                           | the 3+1D medium alone (FNO training data) | 25       | yes                               | –                         | –                         |
| `isr` (`PROD=oo`)                 | O+O and p+p with ISR                      | 60       | yes                               | with `--eloss matter+lbt` | the bulk                  |

```bash
# Pb+Pb with one hydro leg, 10 jets per hydro event
DRIVER=jet XML=PbPb_0_10_jet.xml GRID=grid_PbPb.yaml EVENTS=40 sbatch tools/slurm_prod_array.sh -- --reuse 10
# its p+p reference, on CPUs
DRIVER=vacuum XML=pp19_5020.xml EVENTS=5000 sbatch --gres=none --cpus-per-task=32 tools/slurm_prod_array.sh
# your own XML (on a shared file system), with an energy-loss change
XML=$PWD/xml/AuAu_mine.xml XML_SET="Eloss/Matter/Q0=1.5" sbatch tools/slurm_prod_array.sh -- --write-particlize both
# O+O, hadron files only
DRIVER=isr CAMPAIGN=OO_c1 sbatch --mem=40G tools/slurm_prod_array.sh -- --bulk-hadrons 10 --no-particlize --no-hydro-file
```

The script refuses, before anything is submitted, events per job that are not a multiple of the reuse (`--reuse N`, or pT̂ windows × `--jets-per-bin`: `jet-wake` reuses its background leg for those events), and warns where setup and driver don't fit (an A+A XML for `vacuum`, a Pb+Pb XML without `grid_PbPb.yaml`, …).

| setting                                              | default                                         |                                                                                                                                                                 |
| ---------------------------------------------------- | ----------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SIF`                                                | `$HOME/glacier_prod.sif`                        | the image                                                                                                                                                       |
| `WORK`                                               | `$SCRATCH/xscape_prod`                          | bound to `/work`; writable, shared by the tasks: set it to the site's scratch space                                                                             |
| `MODULES`                                            |                                                 | modules each task loads first, e.g. `apptainer`                                                                                                                 |
| `NODE_TMP`, `UNPACK`                                 | the job's `$SLURM_TMPDIR`/`$TMPDIR`, `auto`     | node-local folder for Apptainer's temporary files; unpack the image once per task where the site converts the SIF on every exec                                 |
| `DRIVER`, `PRESET`                                   | `jet-wake`                                      | the driver; or a production of `prod_presets.json`                                                                                                              |
| `XML`, `GRID`, `HADRONIZE_XML`, `XML_SET`            | the driver's                                    | the setup (a name in `config/`, a file here, or a container path) and its edits                                                                                 |
| `CAMPAIGN`, `NJOBS`, `EVENTS`, `P`                   | per driver, 40, per driver, 10                  | campaign name, jobs per task, events per job, jobs at once per GPU                                                                                              |
| `OMP_THREADS`                                        | `--cpus-per-task` / `P`                         | threads per job (`OMP_NUM_THREADS`)                                                                                                                             |
| `TAG_PREFIX`                                         | the XML's system                                | file names, e.g. `PbPb_0_30_seed`                                                                                                                               |
| `SEED_MODE`                                          | `registry`                                      | `ranges` with `SEED_BASE`: task t runs seeds `SEED_BASE + t·NJOBS …`, no cross-node lock needed; the same `SEED_BASE` in two campaigns gives paired comparisons |
| `MUSIC_CUDA_SYNC`, `LBT_CACHE`, `STAGGER`, `USE_MPS` | `block`, per driver, 12 for `jet-wake`/`jet`, 0 | the launch settings (`LBT_CACHE=none`, `STAGGER=0` to turn off)                                                                                                 |
| `HADRONIZE`, `HAD_SBATCH`, `HAD_ARGS`                | 0                                               | 1: submit stage 2 with it                                                                                                                                       |
| `BINDS`                                              |                                                 | more binds, e.g. `"$PWD/xml:/xml"`                                                                                                                              |
| `MANIFEST`                                           | `check`                                         | refuse a resubmission whose settings differ from the campaign's `campaign.env` (`warn`, `off`)                                                                  |
| `DRY_RUN`                                            | 0                                               | 1 (`--dry-run`), 2 (`--check`)                                                                                                                                  |

Settings can also be given as `NAME=VALUE` arguments before `--` (`sbatch tools/slurm_prod_array.sh DRIVER=jet EVENTS=40 -- --reuse 10`); `EXTRA_ARGS="…"`, the driver options as one string, works as before.

- **Output:** `WORK/CAMPAIGN/t000/`, `t001/`, … with one shared seed registry `WORK/CAMPAIGN/seeds_used.tsv`. The script checks that file locks work across nodes, or use `SEED_MODE=ranges`.
- **One campaign, one set of settings:** the first task writes `WORK/CAMPAIGN/campaign.env` (driver, options, the input files' checksums, the image build); a resubmission with other settings stops and shows the difference, since finished jobs are skipped by seed and event count alone. Each task's directory also gets the runner's own (`tNNN/campaign.env`), the same file as local and 2-GPU runs write. `run_jobs.sh --like WORK/CAMPAIGN/campaign.env NJOBS [FIRST_SEED] OUTDIR` repeats a SLURM campaign's settings on one machine ([The run commands](https://glacier-hic.github.io/glacier/run/commands/#2-a-campaign-run_jobssh-or-glacier-run-jobs)).
- **Restarting:** submit the same command again; each task skips its finished jobs. A task that runs out of time resumes.
- **Time:** at ~25 s per event in a loaded job, a 15-event job takes ~6–7 min; allow 2× on V100s. Longer jobs (30 or 45 events) amortise the start-up better.
- **Memory:** SLURM counts the page cache of the HDF5 files being written; if tasks are killed near the limit, raise `--mem` by ~10–15 % rather than lowering `P`.
- **Disk:** one fast GPU can write more than an OSDF upload takes (an L40S up to ~0.7 TB/h with pair files). Use `--particlize-only` unless the hydro history is needed, and `upload_follow.py` ([Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/#uploading-while-a-production-runs)).

### Stage 2 on CPU nodes

`slurm_hadronize.sh` hadronizes the campaign with the same image, without a GPU: task *t* runs `run_hadronize.py` on `WORK/CAMPAIGN/t<ttt>/`, the directory of stage-1 task *t*, one process per core. `HADRONIZE=1` in stage 1 submits it; by hand:

```bash
CAMPAIGN=pth10-40_eta06_c2 \
  HAD_ARGS="--oversample 400 --oversample-bg per-pthat-bin --n-frag 50 --keep-bits-p 12 --keep-bits-x 8" \
  sbatch --array=0-19 tools/slurm_hadronize.sh
```

- Defaults: `--cpus-per-task=16 --mem=32G`; `HAD_ARGS` defaults to `--oversample 400 --n-frag 50 --keep-bits-p 12 --keep-bits-x 8`. **Keep `HAD_ARGS` the same for every task and resubmission.**
- The campaign's driver comes from its `campaign.env`: an `isr` campaign hadronizes the O+O bulk (`--tags bulk_bg` is added), and stage 1's `HADRONIZE_XML` is passed on. `INPUTS="/work/…"` takes other inputs (directories, particlize files or quoted globs, as paths inside the container); `--check` shows `run_hadronize.py`'s plan.
- Memory ~1.6–1.7 GB per process: ask for ~2 GB per core. One process does ~340 Au+Au events/h at 500 oversamples, so ~6–7 cores keep up with 2,000 events/h of stage 1.

## Several GPUs in one machine

MUSIC always uses the first GPU it sees, and `run_jobs.sh` doesn't assign GPUs: on a machine with several GPUs, run **one campaign per GPU**, each with its own `CUDA_VISIBLE_DEVICES` (or its own container), OUTDIR and campaign name. OUTDIRs side by side share the seed registry.

**Ready-made for Docker on two GPUs:** [`tools/launch_2gpu.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/launch_2gpu.sh) starts one container per GPU, each running `run_jobs.sh` with MPS, guards the disk and can upload every finished job to the OSDF while the campaign runs. [`tools/launch_2gpu_oo.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/launch_2gpu_oo.sh) does the same for O+O. Run them from `tools/` of a glacier checkout:

```bash
cd glacier/tools
# Au+Au with the defaults: 10 jobs per GPU, 3 threads, shared LBT tables, staggered start,
# blocking CUDA sync; 60 jobs x 45 events (a multiple of 20 jobs)
IMAGE=ghcr.io/glacier-hic/glacier-prod:cu126 \
nohup ./launch_2gpu.sh 60 45 0 /data/camp_pth3 --campaign pth3 \
    --pthat-bins 10-20,20-30,30-40 --jets-per-bin 5 --parton-ymax 0.6 \
    --write-particlize both > /data/camp_pth3.log 2>&1 &

# O+O, hadron files only (defaults: 8 jobs per GPU, 3 threads, MUSIC_CUDA_SYNC=block, MPS)
nohup ./launch_2gpu_oo.sh 64 100 0 /data/OO_had --campaign had1 \
    --bulk-hadrons 100 --no-particlize --no-hydro-file > /data/OO_had.log 2>&1 &
```

```text
./launch_2gpu.sh [options] NJOBS EVENTS_PER_JOB [FIRST_SEED] [OUTBASE] [driver / run_jobs.sh options]
```

- **NJOBS** is the total: GPU0 gets the first half, GPU1 the rest. Output goes to `OUTBASE/gpu0/` and `OUTBASE/gpu1/`, with a shared seed registry. With `FIRST_SEED 0` both directories hold files of the same names (different seeds): keep the directories.
- **The campaign's settings** (since 1.2.0): each GPU's directory gets a `campaign.env` (the driver, events per job, its options, the input files' checksums, the image build); a re-run with other settings stops and shows the difference (`MANIFEST=warn` to go on). NJOBS may grow.
- **Options before NJOBS:** `--lbt-cache FILE` (Au+Au default `/work/lbt_cache/lbt_tables_v1.bin`, made first if missing, ~1 min; `none` turns it off), `--stagger S` (Au+Au default 12; `0` off), `--min-free SIZE` (the disk guard: stops both containers below SIZE free, default `50G`), `--dry-run` (prints the containers' commands, and the LBT cache job if the file is missing, and starts nothing; no docker needed), and the upload options `--upload REMOTE`, `--delete KINDS` (`none`, `pair`, `all`, `hadrons`, …: [the kinds](https://glacier-hic.github.io/glacier/run/osdf/#uploading-while-a-production-runs)), `--keep-free SIZE`, `--verify-every N` ([Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/#uploading-while-a-production-runs)).
- **Environment:** `IMAGE`, `JOBS_PER_GPU` (default 10; O+O 8), `OMP_THREADS` (default 3), `WORKDIR` (mounted as `/work`, default `$HOME/prod_test`), `MUSIC_CUDA_SYNC` (default `block`), `TAG_PREFIX`. For an image older than 2026-10-10: `JOBS_PER_GPU=8 OMP_THREADS=4 ./launch_2gpu.sh --lbt-cache none --stagger 0 …`.
- **Stop** with Ctrl-C or `kill` (both containers and the uploader stop); **resume** with the same command.

Measured on 2 × RTX 3090 (24 cores, 125 GB) with the campaign setting: **2,160 events/h** for Au+Au at 10 jobs per GPU, 105 GB host memory peak; **13,728 events/h** for O+O with hadron files only. Details: [`tools/README_launch.md`](https://github.com/glacier-hic/glacier/blob/main/tools/README_launch.md).

**By hand, or with Apptainer** (one container for all GPUs, no `--mps`):

**From any folder:**

```bash
apptainer exec --nv --env OMP_NUM_THREADS=3,OMP_WAIT_POLICY=passive,MUSIC_CUDA_SYNC=block \
  --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --pwd "$PROD" --bind "$SCRATCH/prod:/work" glacier_prod.sif bash -c '
  trap "kill \$(jobs -p) 2>/dev/null; wait" INT TERM
  CUDA_VISIBLE_DEVICES=0 glacier-run-jobs --driver jet-wake -j 8 --stagger 12 --campaign AuAu_gpu0 24 45 0 /work/AuAu/gpu0 --write-particlize both &
  CUDA_VISIBLE_DEVICES=1 glacier-run-jobs --driver jet-wake -j 8 --stagger 12 --campaign AuAu_gpu1 24 45 0 /work/AuAu/gpu1 --write-particlize both &
  wait'
```

**In the production folder:**

```bash
apptainer exec --nv --env OMP_NUM_THREADS=3,OMP_WAIT_POLICY=passive,MUSIC_CUDA_SYNC=block \
  --env LBT_TABLE_CACHE=/work/lbt_cache/lbt_tables_v1.bin \
  --pwd "$PROD" --bind "$SCRATCH/prod:/work" glacier_prod.sif bash -c '
  trap "kill \$(jobs -p) 2>/dev/null; wait" INT TERM
  CUDA_VISIBLE_DEVICES=0 ./run_jobs.sh -j 8 --stagger 12 --campaign AuAu_gpu0 24 45 0 /work/AuAu/gpu0 --write-particlize both &
  CUDA_VISIBLE_DEVICES=1 ./run_jobs.sh -j 8 --stagger 12 --campaign AuAu_gpu1 24 45 0 /work/AuAu/gpu1 --write-particlize both &
  wait'
```

Under SLURM, if `CUDA_VISIBLE_DEVICES` is already set (e.g. `2,3`), use those numbers.

## Monitoring a campaign

[`tools/jobmon.py`](https://github.com/glacier-hic/glacier/blob/main/tools/jobmon.py) reads what the jobs write (their logs, `.json` summaries and the `run_jobs.*` markers) and shows jobs done / running / failed, events, events/h, the ETA, disk per event, the failed jobs with their last log lines, the deposition check, edge hits, skipped events and the most frequent warnings. It works on Docker, SLURM and Mac output alike, during a run or after.

```bash
tools/jobmon.py /data/c1                  # OUTBASE: its gpu0/, gpu1/, ... (or t000/, ...) are taken
tools/jobmon.py /data/c1 --njobs 100      # count the jobs not started yet too
tools/jobmon.py /data/c1 --watch          # live view, every 10 s
tools/jobmon.py /data/c1 --tui            # terminal UI: sort, filter, a job's details and live log
tools/jobmon.py /data/c1 --all            # every job; exit code 1 if one failed or is flagged
```

With the Mac wheel the command is `glacier-jobmon`. It needs only the standard library; `--watch` uses `rich` if installed and `--tui` needs `textual` (both in the [analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md)). For a workshop, the TUI runs in a browser: `textual serve "tools/jobmon.py /data/c1 --tui"` (package `textual-dev`).

- A job counts as running while its driver process is alive (on the machine that runs the jobs, containers included); on another machine, while its log changed in the last 15 min (`--stale`).
- The drivers' `event … done in` lines reach the log in blocks, so event counts jump by ~10–15 at a time; `PYTHONUNBUFFERED=1` in the jobs' environment avoids it. The s per event are exact.
- The hadron files of a running campaign hold every finished event (`--hadrons-only` commits each one), but the jobs keep them locked: read them with `HadronFileReader(OUTDIR, live=True)`, which takes the events every file has committed and leaves the jobs undisturbed. Close it and open a new one to see later events.

**The deposition check.** Once, in ~250 campaign jobs, all events of one job lost almost no jet energy (1–5 droplets per event instead of 13–34), with a correct background and no warning in the log; the same seed alone was normal. Check every campaign for it:

```bash
tools/check_deposition.py /work/AuAu_a                     # every job summary below it
tools/check_deposition.py /data/c1/gpu0 /data/c1/gpu1      # one campaign in two directories
```

It flags a job whose droplets per event fall below half the campaign's median (`--fraction`) and exits 1 if one is flagged. To redo it, move its files (`<stem>.*`) out of OUTDIR and run the campaign's command again. `slurm_prod_array.sh` runs it on each `jet-wake` task's directory.

## Checking a run

In a job log, `OUTDIR/<stem>.log`:

| line                                                                                                                                                                                                                 | means                                                                                                                                                                                                                                                                                                                       |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `[MUSIC-GPU] CUDA device: <GPU name> (cc X.Y, …)`                                                                                                                                                                    | the hydro runs on that GPU                                                                                                                                                                                                                                                                                                  |
| `[MUSIC-GPU] OMP wait policy: passive (max threads N)`                                                                                                                                                               | the thread settings arrived                                                                                                                                                                                                                                                                                                 |
| `[MUSIC-GPU] host sync: block`                                                                                                                                                                                       | `MUSIC_CUDA_SYNC=block` arrived                                                                                                                                                                                                                                                                                             |
| `LBT: wrote the table cache …` / `LBT: tables mapped read-only from …`                                                                                                                                               | the LBT cache works (`grep -L "mapped read-only" OUTDIR/*.log` lists jobs without it)                                                                                                                                                                                                                                       |
| `late step: delta_tau 0.02 -> 0.05 fm/c at step 130 …`                                                                                                                                                               | MUSIC's late time step is on                                                                                                                                                                                                                                                                                                |
| `MUSIC: KT flux fallback symmetric, conserving (<symmetric_flux_fallback> 1)` and `MUSIC: GPU shear regulator as on the CPU (<quest_revert_as_cpu> 1)`                                                               | MUSIC4GPU's [conservation fixes](https://glacier-hic.github.io/glacier/about/gpu/#the-conservation-fixes-on-by-default) are on (the default); `… the old rule (… 0)` means `--no-hydro-fixes` or an XML that sets 0                                                                                                         |
| `MUSIC active region: e > 1e-05 GeV/fm^3, halo 3 cells, …` and `GPU active region (…): 59.8 % of the blocks on average …`                                                                                            | the [active region](https://glacier-hic.github.io/glacier/about/gpu/#the-active-region-opt-in) is on (`--active-region`), with the share of the grid evolved; `… not available on this back-end` means the whole grid (a metallib without the active-region kernels)                                                        |
| `GPU active region (active_region_eps = 0.1 GeV/fm^3, halo 4): 46.6 % of the blocks on average …` for the jet legs, and their restart line ending `… of a run with another active region (…): its steps up to there` | [`--active-region-jet`](https://glacier-hic.github.io/glacier/about/gpu/#the-jet-legs-own-active-region-opt-in) is on and MUSIC_2 still starts from MUSIC_1's checkpoint; `the checkpoint's run evolved a smaller region …` means it started from τ₀                                                                        |
| `[MUSIC-GPU] viscous update: the fused kernel (the four kernels' result bit for bit in the first 32 substeps)`                                                                                                       | the [viscous update runs as one kernel](https://glacier-hic.github.io/glacier/about/gpu/#the-viscous-update-as-one-kernel-on-by-default) (CUDA); `… differs from the four kernels in this build …: the four kernels are used` means this build rounds the two differently and runs the four, with the results it always had |
| `MUSIC: KT fluxes once per face (<kt_face_flux> 1; GPU only)`                                                                                                                                                        | [`--face-flux`](https://glacier-hic.github.io/glacier/about/gpu/#the-kt-fluxes-once-per-face-opt-in) is on; a later `[MUSIC-GPU] kt_face_flux 1 needs symmetric_flux_fallback 1 …` means MUSIC computes the fluxes per cell after all                                                                                       |
| `restart MUSIC_2 starts from MUSIC_1's state …` / `restart OFF: …`                                                                                                                                                   | the MUSIC_2 restart, on or off with the reason                                                                                                                                                                                                                                                                              |
| `… done in … s` per event                                                                                                                                                                                            | the speed: events/h = jobs × 3600 / s per event                                                                                                                                                                                                                                                                             |
| `No CUDA device found`, `falling back to CPU`                                                                                                                                                                        | **no GPU**: ~7–10× slower and systematically different (~0.2 %). Don't add that output to a GPU campaign                                                                                                                                                                                                                    |
| `PairH5Writer: event i: the jet leg has e = … on the transverse edge of the output grid`                                                                                                                             | fluid above freeze-out reached the stored box's edge (`diag/{bg,jet}_hit_edge`); a few per campaign are expected, frequent ones mean the grid is too small                                                                                                                                                                  |

Each job also writes `<stem>.json` (seed, events written, settings, `events_hit_edge`, `droplets_total`), and a campaign ends with `OUTDIR/run_jobs.finished`.

## Troubleshooting

| symptom                                                                | cause and fix                                                                                                                                                                                                                         |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `./run_jobs.sh: No such file` (Apptainer)                              | no `--pwd "$PROD"`; or call `$PROD/run_jobs.sh`, or `glacier-run-jobs --driver jet-wake` (any folder)                                                                                                                                 |
| `--outdir: give OUTDIR as the argument after FIRST_SEED`               | OUTDIR is the 4th argument of `run_jobs.sh`, not an option                                                                                                                                                                            |
| `Read-only file system: …/seeds_used.tsv`                              | OUTDIR's parent isn't writable: put OUTDIR one level inside a bound directory (`/work/out`)                                                                                                                                           |
| only one job runs with `-j 2`                                          | NJOBS is 1: `-j` only limits how many run at once                                                                                                                                                                                     |
| `No CUDA device found` / jobs much slower                              | no GPU visible: `--nv` / `--gpus`, `CUDA_VISIBLE_DEVICES`, or per-campaign MPS on several GPUs                                                                                                                                        |
| `kernel launch … failed: no kernel image is available`                 | the image lacks this GPU's architecture (e.g. V100 with a `cu130` image): use `cu124` or `cu126`; discard that output                                                                                                                 |
| `--mps: could not start the MPS daemon`                                | MPS doesn't work in this container or site: drop `--mps`                                                                                                                                                                              |
| jobs killed (OOM)                                                      | plan ~7 GB per Au+Au job plus ~8 GB per node: lower `-j`, use `LBT_TABLE_CACHE` and `--stagger`, or ask for more `--mem`                                                                                                              |
| busy-spinning threads, the libgomp warning                             | `OMP_WAIT_POLICY=passive` before launching                                                                                                                                                                                            |
| the GPUs stay ~60 % busy whatever `-j`                                 | expected: the cores per GPU set the rate. More cores per GPU help, more jobs don't                                                                                                                                                    |
| one job's events have far fewer droplets than the rest                 | the rare failure of the deposition check: redo that job                                                                                                                                                                               |
| `unrecognized arguments: --late-dtau` (or `--no-music2-restart`)       | an older image without the option: drop it                                                                                                                                                                                            |
| the logo at the top of a job log shows as `<E2><95><B1>…` or boxes     | the log is viewed in a locale that is not UTF-8 (`less` under `LANG=C`: `LESSCHARSET=utf-8`). A job whose own locale is not UTF-8 writes an ASCII logo; `GLACIER_BANNER=ascii` (or `off`, no logo) in the jobs' environment forces it |
| `… is locked: a job is still writing it` when reading the hadron files | the jobs are still running: `HadronFileReader(OUTDIR, live=True)` reads the events they have committed (`incomplete()` lists the files still being written), or set `HDF5_USE_FILE_LOCKING=FALSE`                                     |
| a failed job                                                           | its `OUTDIR/<stem>.log`; rerun the same command (finished jobs are skipped)                                                                                                                                                           |

More cases: [`docs/README_2stage.md`, §7](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md#7-troubleshooting).

## Next steps

- [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md): move the outputs, or upload them while the campaign runs.
- [What a production writes](https://glacier-hic.github.io/glacier/analysis/files/index.md): the files of a finished campaign.
