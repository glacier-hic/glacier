# tools — environments, productions, data tools

GLACIER's tools (js-contrib's `utils/` up to v1.9): setting up an environment, running
productions on a workstation or a cluster, watching them, inspecting and moving the files;
the container images are built from [`packaging/container/`](../packaging/container/). `glacier`,
`gate.py`, `presets.toml`, `build_reference.sh` and `check_docs.py` fetch, build and check
GLACIER itself; `glacier-utils` leaves them out. Each entry links
to its own documentation.

**In the Mac wheel (glacier-macos)** (0.2.0 or later) this folder is installed, and the tools are
commands of the environment, with the same options; `--help` shows them under the command's
name. `glacier-utils DEST` copies the folder to read or adapt.

| command | script |
|---|---|
| `glacier-prodwizard` | [`prodwizard.py`](prodwizard.py) (machine `mac_wheel`) |
| `glacier-jobmon` | [`jobmon.py`](jobmon.py) |
| `glacier-check-deposition` | [`check_deposition.py`](check_deposition.py) |
| `glacier-h5-inspect` | [`h5_inspect.py`](h5_inspect.py) |
| `glacier-osdf` | [`remote_transfer/js_osdf.py`](remote_transfer/js_osdf.py), in the wheel's environment (`JS_OSDF_NO_ENV=1`): none of its own in `~/.cache/js_osdf` |
| `glacier-upload-follow` | [`upload_follow.py`](upload_follow.py), likewise |
| `glacier-gcs` | [`remote_transfer/js_gcs.py`](remote_transfer/js_gcs.py), with its own environment in `~/.cache/js_gcs` (google-cloud-storage is not in the wheel) |
| `glacier-selftest` | [`container/image_check.py`](../packaging/container/image_check.py) `--analysis`, and the LBT tables |

## Environments

| | what | docs |
|---|---|---|
| [`conda_install/`](conda_install/) | creates and checks the `js_fno` conda env: the Python/ML stack, optionally with the C++ build tools for X-SCAPE and js-contrib (`install_js_fno_minimal.sh`, `install_js_fno_build_minimal.sh`), or pinned versions (`pinned/`); `test_js_fno_build_env.sh` checks every package without installing | [`contribs/README.md`](https://github.com/glacier-hic/glacier-contrib/blob/glacier/contribs/README.md) |
| [glacier-analysis `env/`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/README.md) | a Python venv for analysing the files of a production without X-SCAPE: HDF5 readers, uproot, the notebooks, the Visualization scripts; optionally PyROOT, GCS and Pelican/OSDF for Python | [glacier-analysis `env/README.md`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/README.md) |
| [`configure.sh`](configure.sh) | interactive CMake configurator for X-SCAPE + js-contrib (needs `dialog`) | the script |

## Containers and clusters

| | what | docs |
|---|---|---|
| [`Dockerfile.dev`](../packaging/container/Dockerfile.dev), [`Dockerfile.dev.blackwell`](../packaging/container/Dockerfile.dev.blackwell) | development images: the build and runtime environment without sources (CUDA 12.6 / 13.2) | [`BuildContainerDev.md`](../packaging/container/BuildContainerDev.md) |
| [`README_Container_Usage.md`](../packaging/container/README_Container_Usage.md), [`README_Mac_Usage.md`](../packaging/macos/README.md) | the user guides: the production image (Linux, NVIDIA), and the Mac wheel on a Mac (Metal; built and released by [jhputschke/xscape-macos](https://github.com/jhputschke/xscape-macos)) | — |
| [`Dockerfile.prod`](../packaging/container/Dockerfile.prod) | production images: X-SCAPE, MUSIC4GPU, iSS, 3dMCGlauber and pyglacier built in from the manifest, ready for `prod_jet` | [`BuildContainerProd.md`](../packaging/container/BuildContainerProd.md); running them: [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md) |
| [`prodwizard.py`](prodwizard.py) | plans a production: from a preset ([`prod_presets.json`](prod_presets.json): Au+Au pair + particlize, particlize-only or hadrons-only, O+O, Pb+Pb Z+jet) and a machine (2 × RTX 3090, GB10, M3 Max with a checkout and conda, a Mac with the Mac wheel (`mac_wheel`), SLURM with V100 / A40 / A100 / L40S) it writes the launch command with the measured settings, estimates events/h, duration, disk and memory (measured or estimated, with sources) and checks the plan; a wizard (Textual, [`prodwizard_tui.py`](prodwizard_tui.py), also `textual serve` for workshops) or `--preset … --machine …` on the command line; `--save` writes a launch script. Never starts jobs | [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md#launch-settings-for-several-jobs-per-gpu) |
| [`slurm_prod_array.sh`](slurm_prod_array.sh) | stage 1 as a SLURM array in the production container, one GPU per task, ~10 jobs per GPU with the launch settings of the current image (`MUSIC_CUDA_SYNC=block`, shared LBT tables, staggered start); any driver (`DRIVER=jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `hydro`, `isr`), the setup by name or file (`XML=`, `GRID=`, `HADRONIZE_XML=`, `XML_SET=`) or a preset of `prod_presets.json` (`PRESET=`); the driver's options after `--`; `--dry-run` and `--check` (asks the image); the campaign's settings kept in `campaign.env`; `HADRONIZE=1` chains stage 2 | [`README_SLURM.md`](README_SLURM.md) |
| [`slurm_hadronize.sh`](slurm_hadronize.sh) | stage 2 as a SLURM array on a CPU partition: `run_hadronize.py` on each stage-1 task's directory, one process per core; the driver from the campaign's `campaign.env` | [`README_SLURM.md`](README_SLURM.md) |
| [`launch_2gpu.sh`](launch_2gpu.sh) | a campaign on both GPUs of one machine with Docker: one container per GPU, `run_jobs.sh -j 8 --mps` in each, a disk guard (`--min-free`), and optionally `upload_follow.py` uploading the finished jobs while it runs; tuned on a 2 × RTX 3090 workstation | [`README_launch.md`](README_launch.md) |

## Data

| | what | docs |
|---|---|---|
| [`remote_transfer/`](remote_transfer/README.md) | `js_gcs.py` (Google Cloud Storage) and `js_osdf.py` (Pelican/OSDF, pelicanfs): upload and download production directories, single files or patterns, picked by kind (`--what pair\|h5\|root\|all`). They skip files already there, check every transfer, and each runs in an environment of its own | [`remote_transfer/README.md`](remote_transfer/README.md) |
| [`upload_follow.py`](upload_follow.py) | uploads a production's finished jobs to the OSDF **while it runs** (`--follow`), and optionally deletes the uploaded files locally once verified (size, manifest CRC32C, every Nth file downloaded and compared), by kind (`--delete pair,particlize,hadrons,…`), so a campaign is not limited by the local disk. Works on any directory of `run_jobs.sh` output directories (Docker, SLURM) or on one such directory; built on `remote_transfer/` | [`README_launch.md`](README_launch.md#uploading-to-the-osdf-fno4hic) |
| [`jobmon.py`](jobmon.py) | watches a production of `run_jobs.sh` jobs from what they already write (logs, `.json`): jobs done / running / failed, events, events/h, ETA, disk per event, the GPUs and memory of the machine, failed jobs with their last log lines, the deposition check below, edge hits, skipped events and the most frequent warnings. `--watch` is a live view (rich), `--tui` a terminal UI (Textual, [`jobmon_tui.py`](jobmon_tui.py)): a sortable and filterable job table, the selected job's details and live log, problems and warnings tabs, also in a browser with `textual serve`; without either one plain summary, exit code 1 if a job failed or is flagged. Docker, SLURM and macOS output alike; no change to the production scripts. Event counts jump by ~10–15 at a time, because the drivers' Python output reaches the log in blocks (`PYTHONUNBUFFERED=1` avoids it) | [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md#checking-a-run) |
| [`check_deposition.py`](check_deposition.py) | flags Au+Au jet jobs whose droplets per event fall below half the campaign's median (a rare failure without a log message) | [`docs/README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md#checking-a-run) |
| [`h5_inspect.py`](h5_inspect.py) | every group and dataset of an HDF5 file, plus a summary of GLACIER's hydro formats (grid, axes, freeze-out, `shower/`, `source/`, `diag/`) with consistency checks | the script; [main README](https://github.com/glacier-hic/glacier-contrib/blob/glacier/README.md#utilities) |
| [`h5_compare.py`](h5_compare.py) | compares two HDF5 files, or two directories of them, bit by bit: which datasets and attributes differ, how many values and by how much. `--ignore-stamps` skips what differs between any two runs (wall times and the free-streaming timer, UUIDs, host), `--ignore PATTERN` anything else, `--rtol` / `--atol` allow a tolerance for floats. Exit code 0 = the same, so it works as the check after a change that should leave the output of a job untouched | the script |
| [`h5_compression_bench.py`](h5_compression_bench.py) | compression ratio, write and read speed of the HDF5 filters on a real evolution dataset | [`docs/README_h5_optim.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_h5_optim.md) |

```bash
python tools/h5_inspect.py out/AuAu_0_10_jet_seed0001.h5            # summary + tree
python tools/h5_compare.py before/ after/ --ignore-stamps             # same job, two code versions: same output?
tools/remote_transfer/js_gcs.py upload /data/AuAu_c1 --what root      # -> gs://test_fno/AuAu_c1/
tools/remote_transfer/js_osdf.py download AuAu_c1 --what h5 --to /scratch   # osdf:///fno4hic/AuAu_c1/
glacier-osdf download AuAu_c1 --what h5 --to ~/data                        # the same, macOS xscape wheel
```

## Notes

| | what | docs |
|---|---|---|
| [`md2html.py`](md2html.py) | a Markdown note (an analysis summary, a README) as one self-contained HTML page, to read in a browser or send around: tables, figures embedded as data URIs, heading anchors, simple inline math (letters and Greek macros). Keeps the `<head>` (title, style) of an existing `.html` twin, e.g. one made by pandoc, else a built-in style. Needs markdown-it-py (it comes with rich, in the analysis environment) | the script |

```bash
python tools/md2html.py /path/to/figures/ANALYSIS_c00_01.md     # an analysis's summary
python tools/md2html.py NOTE.md -o note.html --title "My note"
```
