# The run commands

[Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md) ran one driver by hand. A production uses a few more commands: one per step, from a single job to the files an analysis reads. This page lists them in the order a production uses them. Each step links to the page with the in-depth examples. Which commands an install has (container, Mac wheel, source build, analysis venv): [Commands](https://glacier-hic.github.io/glacier/reference/commands/index.md) in the Reference. Every setting that makes a job faster or its files smaller, with what is on by default: [Speed settings](https://glacier-hic.github.io/glacier/run/speed-settings/index.md).

**From where:** the `glacier-*` commands run from any folder. Inside a production tree (your copy from `glacier-examples DEST`, or a checkout's `production/`) they run that tree's drivers, edited ones too; elsewhere pyglacier's own (the checkout's, the installed package's, the image's `/opt/glacier/production`). Without `--outdir` or OUTDIR they write to `./out`, and a `../config/X.xml` that is not there from the current folder is the production's ([Without a copy from glacier-examples](https://glacier-hic.github.io/glacier/run/first-event/#without-a-copy): which file that is in the container, the Mac wheel and a source build); to change a setting, name the XML of your copy. The scripts themselves (`python run_prod_jet.py`, `./run_jobs.sh`) run from their production folder.

## 1. One job: a driver

A driver runs one job: one seed, N events, one set of files. Each production folder has one, and `prod_jet/` has three more. `glacier-prod NAME` runs one from any folder, with its output on the terminal; `glacier-prod NAME --help` lists its options:

```bash
glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir out
glacier-prod jet --events 20 --seed 1 --reuse 10 \
    --user-xml ../config/AuAu_SIMS_2d_AA22.xml --fs-gpu
glacier-prod vacuum --events 1000 --seed 1 --user-xml ../config/pp19_200.xml
glacier-prod --list            # the drivers, and which copy is used from here
glacier-prod jet --help        # a driver's options
# the script itself, in its production folder: the same as the first line
cd production/prod_jet
python run_prod_jet.py --events 2 --seed 1 --write-particlize both --outdir out
```

| name          | driver in `production/`           | runs                                                                                   | in depth                                                                                                                                                        |
| ------------- | --------------------------------- | -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `hydro`       | `prod_hydro/run_prod.py`          | the 3+1D medium alone (3D MC-Glauber strings, MUSIC): the FNO training data            | [Hydro only](https://glacier-hic.github.io/glacier/run/#hydro-only-prod_hydro)                                                                                  |
| `jet-wake`    | `prod_jet/run_prod_jet.py`        | the jet and its wake: two hydro legs, background and background + the jet's deposition | [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md)                                                                          |
| `jet`         | `prod_jet/run_prod_jet_single.py` | the jet in one hydro leg: recoils and holes, no wake; 3+1D or 2+1D                     | [one stage](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), [Rapid: 2+1D](https://glacier-hic.github.io/glacier/run/rapid-2d/index.md)      |
| `jet-wake-2d` | `prod_jet/run_prod_wake_2d.py`    | the wake approximated on a 2+1D medium                                                 | [Wake approx. in 2+1D](https://glacier-hic.github.io/glacier/run/wake-2d/index.md)                                                                              |
| `vacuum`      | `prod_jet/run_prod_vacuum.py`     | the p+p reference: the same PythiaGun, Matter in vacuum                                | [one stage](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), [Z+jet](https://glacier-hic.github.io/glacier/run/zjet-other/#the-pp-reference) |
| `isr`         | `prod_isr/run_prod_oo_isr.py`     | O+O and p+p with initial-state radiation (in development)                              | [folder README](https://github.com/glacier-hic/glacier/blob/main/production/prod_isr/README.md)                                                                 |

The name is the same for one job (`glacier-prod NAME`) and a campaign (`glacier-run-jobs --driver NAME`, `./run_jobs.sh --driver NAME`).

Other systems, Z+jet and minimum bias are the same drivers with another XML or options: [Z+jet and other systems](https://glacier-hic.github.io/glacier/run/zjet-other/index.md), [Multiple hard scatterings](https://glacier-hic.github.io/glacier/run/extra-hard/index.md).

## 2. A campaign: `run_jobs.sh` or `glacier-run-jobs`

Many jobs of one driver, `-j P` at a time on one GPU, new seeds per job, resumable:

```bash
# from any folder
glacier-run-jobs --driver jet-wake -j 4 --mps 20 25 0 out_c1 --write-particlize both
glacier-run-jobs --driver jet -j 10 100 200 0 out_2d \
    --user-xml ../config/AuAu_SIMS_2d_AA22.xml --fs-gpu --reuse 20
# every job's command, nothing started:
glacier-run-jobs --driver jet-wake --dry-run -j 4 20 25 0 out_c1
# the same in prod_jet/: its run_jobs.sh runs the folder's driver unless --driver names another
./run_jobs.sh -j 4 --mps 20 25 0 out_c1 --write-particlize both
./run_jobs.sh --driver jet -j 10 100 200 0 out_2d \
    --user-xml ../config/AuAu_SIMS_2d_AA22.xml --fs-gpu --reuse 20
```

- `NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR]`, then the driver's options. `FIRST_SEED 0` is a campaign of new seeds. Running the same command again skips finished jobs.
- `glacier-run-jobs --driver D` takes the same arguments from any folder. Without OUTDIR it writes to `./out` there, and a `../config/X.xml` that is not there is the driver's.
- **The campaign's settings:** the first run writes `OUTDIR/campaign.env` (the driver, events per job, its options, the input files' checksums, `TAG_PREFIX`, the seed mode, the image build), and a re-run with other settings stops; `NJOBS`, `-j`, `--mps`, `--stagger` may change ([Au+Au jets](https://glacier-hic.github.io/glacier/run/auau-jet/#run_jobssh)).
- **A campaign's settings again** (a pilot, a test, more statistics): `glacier-run-jobs -j 4 --like pilot/campaign.env 200 out_main` takes the driver, events per job, options, `TAG_PREFIX` and seed mode from the file; you give `NJOBS`, `FIRST_SEED` for fixed seeds (the same to repeat a pilot bit for bit, a new range for more statistics) and `OUTDIR`. The input files must have the campaign's checksums; another image build stops it (`MANIFEST=warn` to go on). Drawn seeds (`FIRST_SEED 0`) give new events with the same settings: keep both under one output root, so they share a seed registry.
- Options, seeds and file names: [the general shape](https://glacier-hic.github.io/glacier/run/#the-general-shape). A campaign step by step: [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/#run_jobssh). Several GPUs, SLURM and Apptainer (`tools/launch_2gpu.sh`, `tools/slurm_prod_array.sh`): [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md).
- The wizard writes the command for a preset and a machine: `python tools/prodwizard.py --preset auau_jet --machine 2x3090 --events 2000` (`glacier-prodwizard` on a Mac; [Tools](https://glacier-hic.github.io/glacier/reference/tools/#planning-prodwizardpy)).

**Without a driver:** `runJetscape` on a user XML runs one job as the XML writes it, for one event or a test; what to set in the XML and what only the drivers give: [Without a driver: runJetscape](https://glacier-hic.github.io/glacier/run/runjetscape/index.md).

## 3. Watching and checking it

```bash
# done, running, failed, events/h, ETA (on a Mac: glacier-jobmon)
python tools/jobmon.py out_c1 --watch
# what a file holds (on a Mac: glacier-h5-inspect)
python tools/h5_inspect.py out_c1/F.h5
```

[Monitoring a campaign](https://glacier-hic.github.io/glacier/run/clusters/#monitoring-a-campaign), [Checking a run](https://glacier-hic.github.io/glacier/run/clusters/#checking-a-run), and the other tools: [Tools](https://glacier-hic.github.io/glacier/reference/tools/index.md). In the container and on a Mac, `glacier-utils DEST` copies `tools/` into a folder of yours.

## 4. The hadrons afterwards

Jobs with `--write-particlize both` keep the freeze-out surfaces. Their hadrons are made later on CPUs, as often as wanted. Jobs that made their hadrons themselves can have the jets made again:

```bash
# a campaign's particlize files
glacier-hadronize out_c1 -j 8 --oversample 500 --n-frag 50
# a jet file's partons, fragmented again
glacier-rehadronize colorless out/S_hadrons_jet_frag.h5 --out G.h5 --seed 7 --n-frag 10
# the job's own jet hadronization again
glacier-rehadronize replay F.h5 --check
```

`glacier-rehadronize` has four modes: `colorless`, `icolored`, `replay`, `negative`. All of them, what each needs stored and the checks: [Hadronization: every way](https://glacier-hic.github.io/glacier/run/hadronization/index.md).

## 5. Files for other tools

```bash
glacier-to-root out_c1 -j 4                     # ROOT files (RNTuple or TTree)
glacier-to-hepmc3 out_c1 --out hepmc/auau.hepmc.gz -j 8 --beams Au,Au,200     # HepMC3, for Rivet
```

[ROOT and C++](https://glacier-hic.github.io/glacier/analysis/root/#2-convert-a-campaign-glacier-to-root), [HepMC3 from the hadron files](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md). The analyses read the HDF5 files directly: [Analyse](https://glacier-hic.github.io/glacier/analysis/index.md).

## 6. Moving the files

`tools/remote_transfer/js_osdf.py` (`glacier-osdf` on a Mac) uploads and downloads campaigns on the OSDF, also while a production runs: [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).
