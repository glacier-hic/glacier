# Tools

The [`tools/`](https://github.com/glacier-hic/glacier/tree/main/tools) folder holds the tools around the simulations. They help you plan a production, watch it run, check its files, and move them. Each one is a plain script, and `--help` lists all of its options.

On a Mac: commands of the Mac wheel

From 0.2.0 the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) ships `tools/` and has the tools as commands, run in the wheel's environment with the same options (`--help` shows them under the command's name). `glacier-utils DEST` copies `tools/` to read or adapt.

| command                    | script                                                                           |
| -------------------------- | -------------------------------------------------------------------------------- |
| `glacier-prodwizard`       | `prodwizard.py` (machine `mac_wheel`)                                            |
| `glacier-jobmon`           | `jobmon.py`                                                                      |
| `glacier-check-deposition` | `check_deposition.py`                                                            |
| `glacier-h5-inspect`       | `h5_inspect.py`                                                                  |
| `glacier-osdf`             | `remote_transfer/js_osdf.py`, in the wheel's environment (no `~/.cache/js_osdf`) |
| `glacier-upload-follow`    | `upload_follow.py`, likewise                                                     |
| `glacier-gcs`              | `remote_transfer/js_gcs.py`, with its own environment in `~/.cache/js_gcs`       |
| `glacier-selftest`         | `container/image_check.py --analysis`, plus the LBT tables                       |

## Planning: `prodwizard.py`

You choose a production preset and a machine. The wizard writes the launch command with the settings measured on that machine. It estimates events per hour, duration, disk and memory (each marked measured or estimated) and checks the plan. **It never starts jobs.**

```bash
python tools/prodwizard.py --list                                  # presets and machines
python tools/prodwizard.py --preset auau_jet --machine 2x3090 --events 2000
python tools/prodwizard.py --preset oo_hadrons --machine slurm_a100 --events 10000 --save launch_oo.sh
python tools/prodwizard_tui.py                                     # the same as an interactive wizard (Textual)
```

| Presets                                                                                       | Machines                                                                                      |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `auau_jet`, `auau_particlize_only`, `auau_hadrons_only`, `oo_hadrons`, `oo_full`, `pbpb_zjet` | `2x3090`, `gb10`, `m3max`, `mac_wheel`, `slurm_v100`, `slurm_a40`, `slurm_a100`, `slurm_l40s` |

`m3max` is a Mac with a glacier checkout and the `fno_env_mlx` conda environment. `mac_wheel` is a Mac with the Mac wheel: the commands activate `$VIRTUAL_ENV` (outside an environment the default is the newest `~/.venvs/glacier-<version>`, so run the wizard in the activated `~/.venvs/glacier-VER`), run `run_jobs.sh` in your copy of the examples, `$XSCAPE_EXAMPLES` (default `~/glacier-work/examples`), and watch it with `glacier-jobmon`. Run inside the wheel's environment, the wizard picks `mac_wheel` by itself; the settings are the M3 Max's.

```bash
glacier-prodwizard --preset auau_jet --machine mac_wheel --events 300    # on a Mac with the wheel
```

## Launching

| Script                                                                                                                                                                                     | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `run_jobs.sh` (in each production folder)                                                                                                                                                  | runs a campaign of jobs with unique seeds, several at a time on one GPU; see [the productions](https://glacier-hic.github.io/glacier/run/index.md). A thin wrapper around the package's runner pyglacier.jobs, also the command `glacier-run-jobs` (from any folder, `--driver D`; [The run commands](https://glacier-hic.github.io/glacier/run/commands/#2-a-campaign-run_jobssh-or-glacier-run-jobs)); `--dry-run` prints every job's command; writes `OUTDIR/campaign.env` (the campaign's settings; a re-run with others stops) and takes `--like OLD/campaign.env NJOBS [FIRST_SEED] [OUTDIR]` (a campaign's settings again) |
| [`launch_2gpu.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/launch_2gpu.sh), [`launch_2gpu_oo.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/launch_2gpu_oo.sh) | one Docker container per GPU on a two-GPU machine, a disk guard, and optional upload to the OSDF while it runs                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| [`slurm_prod_array.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/slurm_prod_array.sh)                                                                                        | stage 1 as a SLURM array in the production container, one GPU per task, with any driver (`DRIVER=jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `hydro`, `isr`), the setup by name (`XML=`, `GRID=`, `XML_SET=`) or a preset (`PRESET=`); `--dry-run` / `--check` before submitting; `HADRONIZE=1` chains stage 2                                                                                                                                                                                                                                                                                                                     |
| [`slurm_hadronize.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/slurm_hadronize.sh)                                                                                          | stage 2 (hadronization) as a SLURM array on a CPU partition                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| [`README_SLURM.md`](https://github.com/glacier-hic/glacier/blob/main/tools/README_SLURM.md)                                                                                                | the guide to both: copy the two scripts and it to a cluster, nothing else is needed                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |

See [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md) for how they fit together.

## Monitoring: `jobmon.py`

`jobmon.py` watches a running (or finished) campaign using only what the jobs already write (logs and `.json`). It reports jobs done, running and failed, events per hour, ETA, disk per event, the machine's GPUs and memory, and the most frequent warnings. It also flags failed jobs with their last log lines.

```bash
python tools/jobmon.py out/                 # one summary; exit code 1 if a job failed or is flagged
python tools/jobmon.py out/ --watch         # live view, refreshed every 10 s
python tools/jobmon.py out/ --tui           # terminal UI: sortable job table, live log, problems tab
glacier-jobmon out/ --tui                    # the same with the Mac wheel
```

[`check_deposition.py`](https://github.com/glacier-hic/glacier/blob/main/tools/check_deposition.py) flags Au+Au jet jobs whose deposited droplets per event fall below half the campaign's median. This is a rare failure that leaves no log message.

## Inspecting files: `h5_inspect.py`

`h5_inspect.py` lists every group and dataset of an HDF5 file with its shape, dtype, storage and attributes. For GLACIER's hydro formats it also summarises the grid, the axes, the freeze-out, the `shower/`, `source/` and `diag/` tables, and flags inconsistencies. It needs only h5py and numpy.

```bash
python tools/h5_inspect.py out/AuAu_0_10_jet_seed0001.h5           # summary + tree
python tools/h5_inspect.py FILE.h5 --stats [--event 0]              # per-feature min/max/mean, NaN/inf
python tools/h5_inspect.py FILE.h5 --attr prod_user_xml             # one attribute in full
glacier-h5-inspect FILE.h5                                           # the Mac wheel's command
```

## Comparing files: `h5_compare.py`

[`h5_compare.py`](https://github.com/glacier-hic/glacier/blob/main/tools/h5_compare.py) compares two HDF5 files, or every `*.h5` of the same name in two directories. It is the check after a change that should not alter the output: run the same job with the same seed before and after, and compare.

```bash
python tools/h5_compare.py A.h5 B.h5                               # datasets and attributes that differ
python tools/h5_compare.py before/ after/ --ignore-stamps          # two directories; run stamps skipped
python tools/h5_compare.py A.h5 B.h5 --ignore 'diag/*' --no-attrs  # skip by pattern; datasets only
python tools/h5_compare.py A.h5 B.h5 --rtol 1e-6                   # floats may differ by 1e-6 (relative)
python tools/h5_compare.py A.h5 B.h5 -q && echo same               # exit code: 0 same, 1 different, 2 error
```

The comparison is bit-exact unless you give a tolerance: a dataset is the same only if shape, dtype and every byte agree. For a dataset that differs, the script prints how many values differ, the largest absolute and relative difference, and the index of the first one. For an attribute it prints both values.

For example, a hadron file against a copy with three momenta, one cell count and one attribute changed:

```text
datasets:   10 in A, 10 in B; 8 identical, 2 differ
  hadrons/p        3 of 1438404 values differ, max |a-b| 9.83e-06, max rel 1e-05, first at [1000, 0]
  units/n_cells    1 of 1 values differ, max |a-b| 1, max rel 1.01e-06, first at [0]
attributes: 25 in A, 27 in B; 24 identical, 1 differ
  @oversample      only in B: 101
ignored:    2 (-v lists them)
AuAu_0_10_jet_pth10-40_eta06_c1_0013_hadrons_bulk_bg.h5: DIFFERENT (3 differences)
```

Two runs of the same job never agree in everything: the wall times, the UUIDs that tie the files of a job together, the host name and the dates differ. `--ignore-stamps` skips these (`*wall_s*`, `*@*uuid*`, `*@prod_host`, `*@created`, `*@updated`). `--ignore PATTERN` skips more; a dataset is named by its path (`diag/wall_s`) and an attribute by `PATH@NAME` (`@nevents` for a file attribute). Large datasets are read in blocks, so evolution files of several GB need about 1 GB of memory. The script needs only h5py and numpy, plus hdf5plugin for Blosc-compressed files.

## Moving files: OSDF and Google Cloud Storage

| Script                                                                                                            | What it does                                                                                                                                                 |
| ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [`remote_transfer/js_osdf.py`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/js_osdf.py) | `ls`, `du`, `download`, `upload`, `rm` and `login` for the Pelican namespace `osdf:///fno4hic` (reading is public; writing needs a browser login or a token) |
| [`remote_transfer/js_gcs.py`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/js_gcs.py)   | the same commands for a Google Cloud Storage bucket                                                                                                          |
| [`upload_follow.py`](https://github.com/glacier-hic/glacier/blob/main/tools/upload_follow.py)                     | uploads a campaign's finished jobs to the OSDF **while it runs**, and can delete the verified uploads locally                                                |

Both transfer scripts select files by kind (`--what pair|h5|root|all`), skip files that are already there, and check every transfer by size and CRC32C. Each one builds its own Python environment on first use; the Mac wheel's `glacier-osdf` and `glacier-upload-follow` use the wheel's environment instead. See [Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md).

## Environments and builds

| Tool                                                                                                                                                  | What it does                                                                                                                                                                                                                                                                   |
| ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [`container/image_check.py`](https://github.com/glacier-hic/glacier/blob/main/packaging/container/image_check.py)                                     | the production image's check: the bindings, HDF5 filters, pelicanfs, paths; `--analysis` the analysis packages, one synthetic event and MUSIC's EoS table (`$MUSIC_EOS_TABLE`, else the build's); `glacier-selftest` on the Mac                                                |
| [`env/setup_analysis_env.sh`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/setup_analysis_env.sh), `check_env.py` (glacier-analysis) | the analysis venv, and a check that opens every file of a production ([Analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md))                                                                                                             |
| [`conda_install/`](https://github.com/glacier-hic/glacier/tree/main/tools/conda_install)                                                              | creates and checks the `js_fno` conda environment ([Source build](https://glacier-hic.github.io/glacier/install/source/index.md))                                                                                                                                              |
| [`configure.sh`](https://github.com/glacier-hic/glacier/blob/main/tools/configure.sh)                                                                 | interactive CMake configurator for X-SCAPE + glacier-contrib (needs `dialog`)                                                                                                                                                                                                  |
| [`gen_pyjetscape_stubs.py`](https://github.com/glacier-hic/glacier/blob/main/tools/gen_pyjetscape_stubs.py)                                           | regenerates the `.pyi` type stubs of `pyjetscape_core` for editors                                                                                                                                                                                                             |
| `Dockerfile.dev`, `Dockerfile.prod`                                                                                                                   | the development and production images ([BuildContainerProd.md](https://github.com/glacier-hic/glacier/blob/main/packaging/container/BuildContainerProd.md), [BuildContainerDev.md](https://github.com/glacier-hic/glacier/blob/main/packaging/container/BuildContainerDev.md)) |
