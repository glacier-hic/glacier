# Commands

Every command GLACIER installs, and where you have it. `--help` lists a command's options. How they fit together in a production: [The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md).

|                                                            | container         | Mac wheel                    | source build    | analysis venv                                    |
| ---------------------------------------------------------- | ----------------- | ---------------------------- | --------------- | ------------------------------------------------ |
| [pyglacier's commands](#pyglaciers-commands-every-install) | ✓                 | ✓                            | ✓               | ✓ (no X-SCAPE: see below)                        |
| [the image's commands](#the-container-only)                | ✓                 |                              |                 |                                                  |
| [the wheel's commands](#the-mac-wheel-only)                |                   | ✓                            |                 |                                                  |
| [`tools/glacier`](#a-glacier-checkout-toolsglacier)        |                   |                              | ✓               |                                                  |
| [the scripts](#scripts-not-commands)                       | in `/opt/glacier` | copied by `glacier-examples` | in the checkout | in the checkout, or copied by `glacier-examples` |

## pyglacier's commands: every install

They come with pyglacier: the Mac wheel (through `pyglacier[analysis]`), a source build (`pip install -e python`), the analysis venv, and the images from GLACIER 1.1 on (written by `packaging/container/make_commands.py`). They run from any folder.

| command                            | does                                                                                                                                                                         | page                                                                                                                                                        |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `glacier-prod NAME [options]`      | one job of a driver, its output on the terminal; `NAME`: `hydro`, `jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `isr`; `--list` shows them, `NAME --help` the driver's options | [The run commands](https://glacier-hic.github.io/glacier/run/commands/#1-one-job-a-driver)                                                                  |
| `glacier-run-jobs [--driver NAME]` | a campaign: N jobs of a driver, `-j P` at a time, resumable; the runner of every `run_jobs.sh`                                                                               | [The run commands](https://glacier-hic.github.io/glacier/run/commands/#2-a-campaign-run_jobssh-or-glacier-run-jobs)                                         |
| `glacier-hadronize OUTDIR`         | a campaign's hadrons from its particlize files, `-j P` at a time                                                                                                             | [Hadronization](https://glacier-hic.github.io/glacier/run/hadronization/#from-a-particlize-file-glacier-hadronize)                                          |
| `glacier-rehadronize MODE F`       | a jet file's jets made again from its stored partons or hadronization input; `MODE`: `colorless`, `icolored`, `replay`, `negative`                                           | [Hadronization](https://glacier-hic.github.io/glacier/run/hadronization/#from-a-jet-file-glacier-rehadronize)                                               |
| `glacier-to-root OUTDIR`           | hadron files → ROOT (RNTuple or TTree), a campaign at a time                                                                                                                 | [ROOT and C++](https://glacier-hic.github.io/glacier/analysis/root/#2-convert-a-campaign-glacier-to-root)                                                   |
| `glacier-to-hepmc3 OUTDIR`         | hadron files → HepMC3, for Rivet                                                                                                                                             | [HepMC3](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md)                                                                                        |
| `glacier-examples DEST`            | writable copies of `production/` and `examples/` in `DEST/production`, `DEST/examples` (container default: `/work`)                                                          | [Mac](https://glacier-hic.github.io/glacier/install/mac/index.md), [container](https://glacier-hic.github.io/glacier/install/container/#4-your-first-event) |
| `glacier-utils DEST`               | a writable copy of `tools/`: jobmon, prodwizard, h5_inspect, remote_transfer, the launchers (container default: `/work/utils`)                                               | [Tools](https://glacier-hic.github.io/glacier/reference/tools/index.md)                                                                                     |

- **Which drivers:** inside a production tree (a copy from `glacier-examples`, a checkout's `production/`), `glacier-prod` and `glacier-run-jobs` run that tree's drivers; elsewhere pyglacier's own. Both write to `./out` without `--outdir` or OUTDIR.
- **What needs X-SCAPE:** `glacier-prod`, `glacier-run-jobs`' drivers, `glacier-hadronize` and `glacier-rehadronize` need pyglacier's compiled core and an X-SCAPE build: the container, the Mac wheel and a source build have them, the analysis venv has not.
- **As modules:** `python -m pyglacier.glacier_prod` is `glacier-prod`, `python -m pyglacier.jobs` is `glacier-run-jobs`; `python -m pyglacier.hadronize F` (one particlize file, its `--check` modes) has no command of its own.
- **The old names** `xscape-examples`, `xscape-utils` and `xscape-run-jobs` (up to js-contrib v1.9) print a note and run the `glacier-*` command, until GLACIER 2.0.

## The container only

| command                 | does                                                                                                                                                                                |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `glacier-entry`         | the image's entrypoint: a writable `HOME` for `docker run --user`, then your command                                                                                                |
| `glacier-jupyter [DIR]` | JupyterLab on port 8888 (Docker: all interfaces, for `-p`; Apptainer: 127.0.0.1, for an ssh tunnel) ([Jupyter](https://glacier-hic.github.io/glacier/install/container/#8-jupyter)) |

The image's `glacier-examples` and `glacier-utils` are its own scripts with the defaults `/work` and `/work/utils`; they copy with pyglacier's code, as the commands above. The old names `xscape-entry`, `xscape-examples`, `xscape-utils` and `xscape-jupyter` work until GLACIER 2.0.

## The Mac wheel only

| command                          | does                                                                                                                                                                  |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `runJetscape USER.xml`           | X-SCAPE's executable                                                                                                                                                  |
| `glacier-run -w DIR -u USER.xml` | `runJetscape` on any XML in a run directory of its own, its `../` paths made absolute ([Mac](https://glacier-hic.github.io/glacier/install/mac/#one-xml-glacier-run)) |
| `glacier-fetch-data lbt`         | the LBT tables, which are not in the wheel (`--from DIR`: from a copy on disk)                                                                                        |
| `glacier-selftest`               | checks the install: the bindings, the LBT tables, the HDF5 filters, the analysis packages, one event through FastJet                                                  |
| `glacier-prodwizard`             | `tools/prodwizard.py`: plans a production                                                                                                                             |
| `glacier-jobmon OUTDIR`          | `tools/jobmon.py`: watches a campaign                                                                                                                                 |
| `glacier-h5-inspect FILE`        | `tools/h5_inspect.py`: what a file holds                                                                                                                              |
| `glacier-check-deposition DIR`   | `tools/check_deposition.py`: Au+Au jet jobs with too little deposition                                                                                                |
| `glacier-osdf`                   | `tools/remote_transfer/js_osdf.py`: the OSDF ([Data on the OSDF](https://glacier-hic.github.io/glacier/run/osdf/index.md))                                            |
| `glacier-upload-follow`          | `tools/upload_follow.py`: uploads a running production's finished jobs                                                                                                |
| `glacier-gcs`                    | `tools/remote_transfer/js_gcs.py`: Google Cloud Storage                                                                                                               |

`xscape-run` is the old name of `glacier-run` (until GLACIER 2.0). Elsewhere the tools run as scripts: `python tools/jobmon.py`, ... in a checkout, `python /opt/glacier/tools/jobmon.py` in the container ([Tools](https://glacier-hic.github.io/glacier/reference/tools/index.md)).

## A glacier checkout: `tools/glacier`

The source build's manager of the components that `glacier.lock.toml` pins ([Source build](https://glacier-hic.github.io/glacier/install/source/#3-fetch-the-components)):

| command                          | does                                                                                                                                                                                                                                                          |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `tools/glacier fetch`            | clones every component at its pinned commit, then the data and the builds; `--only NAME...`, `--override NAME=COMMIT`, `--no-post` (no data, no builds), `--with-test-fixtures` (also glacier-analysis at the commit a release was tested with, for the gate) |
| `tools/glacier status`           | compares the checkouts with the manifest                                                                                                                                                                                                                      |
| `tools/glacier verify-data`      | checks the data against `data/checksums.toml` (`--record` writes it)                                                                                                                                                                                          |
| `tools/glacier build --preset P` | configures and builds X-SCAPE with a preset                                                                                                                                                                                                                   |
| `tools/glacier pin NAME`         | prints a component's pinned commit                                                                                                                                                                                                                            |

## Scripts, not commands

Run from their folder (your copy, the checkout's, or the image's `/opt/glacier/...`):

| where                | scripts                                                                                                                                                                                                                                                                |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `production/prod_*/` | the drivers (`run_prod.py`, `run_prod_jet.py`, `run_prod_jet_single.py`, `run_prod_wake_2d.py`, `run_prod_vacuum.py`, `run_prod_oo_isr.py`: [The run commands](https://glacier-hic.github.io/glacier/run/commands/#1-one-job-a-driver)) and `run_jobs.sh`              |
| `production/common/` | `run_hadronize.py`, `hadronize.py`, `rehadronize_*.py`, `negative_hadrons.py`, `add_initiators.py`: the scripts behind the commands, with the same arguments ([Where the scripts are](https://glacier-hic.github.io/glacier/run/hadronization/#where-the-scripts-are)) |
| `tools/`             | `prodwizard.py`, `jobmon.py`, `h5_inspect.py`, `check_deposition.py`, `launch_2gpu.sh`, `slurm_prod_array.sh`, `slurm_hadronize.sh`, `remote_transfer/`, ... ([Tools](https://glacier-hic.github.io/glacier/reference/tools/index.md))                                 |
