# GLACIER's productions and examples: notes for AI coding assistants

This file sits next to [GLACIER](https://github.com/glacier-hic/glacier)'s production drivers
(`production/`) and examples (`examples/`): GPU-accelerated X-SCAPE heavy-ion simulations driven
from Python (`import pyglacier`; `import jetscape` is the same package, the name up to
js-contrib v1.9). It is either a user's copy made with `glacier-examples DIR` (production
container, Mac wheel: `DIR/production`, `DIR/examples` and this file in `DIR`) or a glacier
checkout (`examples/AGENTS.md`). The user is usually a physicist who wants to run events, a
production, or an analysis of production files, not to develop X-SCAPE.

The full documentation is the website, <https://glacier-hic.github.io/glacier/>. Its index
for language models is <https://glacier-hic.github.io/glacier/llms.txt> (every page as
Markdown, one line each); read the page for a topic before you guess an option or a file layout.

## 1. Find out which installation this is

Ask the user if it is not clear; the commands differ.

| installation | how to recognise it | how a command runs |
|---|---|---|
| **production container** (Linux, NVIDIA GPU) | `docker` or `apptainer` on the host, an image `ghcr.io/glacier-hic/glacier-prod:cuNNN` or a `.sif` file; `import pyglacier` fails on the host | inside the container only, see below |
| **Mac wheel** (Apple Silicon) | `~/.venvs/glacier-VER`, commands `glacier-selftest`, `glacier-run` | `source ~/.venvs/glacier-VER/bin/activate`, then `python script.py` or a `glacier-*` command |
| **source build** | a glacier checkout: `glacier.lock.toml` at its top, X-SCAPE in `external/xscape` | in the environment it was built in (often conda `js_fno`), build in `external/xscape/build_gpu` |
| **analysis only** | no X-SCAPE; the analysis venv of a glacier-analysis clone (`~/.venvs/glacier_analysis`) | reads files; cannot run events or `hadronize.py` |

The **analyses** of the production files are not here: they are in
[glacier-analysis](https://github.com/glacier-hic/glacier-analysis), a separate repository the user clones
(section 6). This file is about running X-SCAPE; glacier-analysis has its own `AGENTS.md` for the
analyses.

**Container.** You run on the host, X-SCAPE runs in the image. Wrap every command. `WORK` is
the host directory that is `/work` inside: if this copy was made with
`glacier-examples /work`, it is the directory that holds this file.

```bash
# Docker: --gpus all for the GPU, --user so that the outputs belong to the user
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$WORK:/work" -w /work/examples/pythonic \
  ghcr.io/glacier-hic/glacier-prod:cu126 python oo_workflow.py --events 1 --outdir /work/out_oo
# Apptainer: --nv for the GPU, --pwd for the working directory
apptainer exec --nv --pwd /work/examples/pythonic --bind "$WORK:/work" glacier_prod.sif \
  python oo_workflow.py --events 1 --outdir /work/out_oo
```

- The image is read-only: GLACIER is `/opt/glacier` (its `production/`, `examples/`, `tools/`),
  X-SCAPE `/opt/X-SCAPE`. Write only below `/work`.
- Without `--gpus all` / `--nv` MUSIC falls back to the CPU: about 10 times slower, and the
  numbers are not the GPU's. Never mix such output into a GPU campaign.
- Use the image tag the user already has (`cu124`, `cu126`, `cu130`); do not pull another one
  unasked.
- pyglacier's commands work inside the image from any folder (`glacier-prod`, `glacier-run-jobs`,
  `glacier-hadronize`, ...: section 4), so `-w`/`--pwd` only matters for scripts.

**Mac wheel.** MUSIC runs on the Mac's GPU without a setting. The productions are commands
(`glacier-prod`, `glacier-run-jobs`, `glacier-hadronize`: section 4), and so are the tools:
`glacier-run`, `glacier-prodwizard`, `glacier-jobmon`, `glacier-h5-inspect`, `glacier-osdf`,
`glacier-selftest`, `glacier-fetch-data`; `glacier-utils DIR` copies GLACIER's `tools/`. The
wheel has no ROOT, PyTorch or SMASH. The user's Terminal runs zsh, which hands a pasted
`# comment` on to the command unless `interactivecomments` is on, and then runs nothing of the
pasted block (`zsh: number expected`): give a Mac user commands without comments (a `setopt` as
the block's first line comes too late), or have them add `setopt interactivecomments` to
`~/.zshrc` once.

## 2. First check: one event

Before anything else, see that one event runs (under a minute with a GPU):

```bash
cd examples/pythonic && python oo_workflow.py --events 1 --outdir OUT     # one O+O event, all stages
```

Then, for the Au+Au jet production (a few minutes), from any folder:

```bash
glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir OUT/out   # GPU
glacier-hadronize OUT/out -j 4 --oversample 500 --n-frag 50                         # CPU
```

The same with the scripts, in `production/prod_jet/`: `python run_prod_jet.py ...` and
`python run_hadronize.py ...` with the same arguments.

The first event's analysis, from the user's glacier-analysis clone (section 6):
`python analysis/tutorials/first_event.py OUT` prints its record, dN_ch/deta and the jets.

On the Mac wheel, `glacier-selftest` checks the installation itself.

## 3. What is here

| path | what |
|---|---|
| `examples/pythonic/` | the Pythonic interface (`import pyglacier as js`): `oo_workflow.py`, its XML, notebooks |
| `production/prod_hydro/` | hydro only (default Au+Au 0–10 %), the FNO training data: `run_prod.py` (driver name `hydro`), `run_jobs.sh` |
| `production/prod_jet/` | any system with a jet (Au+Au, Pb+Pb, Z+jet, O+O, Ne+Ne; its `--user-xml`), two hydro legs per event: `run_prod_jet.py` (driver name `jet-wake`), `run_jobs.sh`; one leg without the medium response (hydro reused): `run_prod_jet_single.py` (`jet`); the wake approximated in 2+1D: `run_prod_wake_2d.py` (`jet-wake-2d`); the p+p reference: `run_prod_vacuum.py` (`vacuum`). Files are named by the XML's system (`AuAu_0_10_jet_…`, `PbPb_0_30_jet_…`) |
| `production/prod_isr/` | O+O and p+p with initial-state radiation: `run_prod_oo_isr.py` (driver name `isr`), `run_jobs.sh` |
| `production/common/` | what every production uses: the runner `run_jobs.sh`, stage 2 (`hadronize.py`, `run_hadronize.py`, also `glacier-hadronize`), `add_initiators.py`, the re-hadronization scripts (also `glacier-rehadronize`). The converters are commands: `glacier-to-root`, `glacier-to-hepmc3` |
| `examples/analysis/`, `examples/validation/` | notebooks on one production's output (`jet_wake.ipynb`, `oo_isr_overview.ipynb`, `hydro_check_output.ipynb`) and validation studies |
| old folder names | `prod_AuAu_0_10_jet`, `prod_AuAu_0_10`, `prod_OO_isr` (GLACIER 1.0.0) are links to the new ones until 2.0; GLACIER 1.0.0's images and copies have only the old names |
| `examples/analysis_root/` | a pointer: the analyses of the production files (Python, ROOT/C++, Rivet) are in [glacier-analysis](https://github.com/glacier-hic/glacier-analysis); clone it and run them from the clone |
| (Rivet) | the Rivet analyses (on HepMC3 files made with `glacier-to-hepmc3`) are in glacier-analysis's `rivet_ana/` |
| `examples/python_modules/`, the scripts in `examples/` | X-SCAPE modules written in Python; single features of the bindings |
| `production/config/` | user XMLs |

Every folder has a `README.md`, and every driver prints its options with `--help`. Read both
before you change a command line.

## 4. Running a production

- **One job** is one driver call: one seed, N events. `glacier-prod NAME [options]` runs a driver
  from any folder (`NAME`: `hydro`, `jet-wake`, `jet`, `jet-wake-2d`, `vacuum`, `isr`;
  `glacier-prod --list`), `python run_prod_jet.py ...` in its folder is the same. Inside a
  production copy `glacier-prod` runs that copy's drivers; without `--outdir` it writes to
  `./out`. `--dry-run` checks the XML and the grid and prints the plan without running;
  `glacier-prod NAME --help` lists the driver's options.
- **A campaign** is `./run_jobs.sh [-j P] NJOBS EVENTS_PER_JOB FIRST_SEED [OUTDIR] [driver options]`.
  `FIRST_SEED 0` gives every job a new seed that is never repeated (the usual choice).
  OUTDIR is the argument after FIRST_SEED, not `--outdir`. One campaign per OUTDIR, never the
  test's. Put OUTDIR one level inside a writable directory (`/work/out`, not `/work`): the seed
  registry `seeds_used.tsv` is written to its parent. Finished jobs are skipped when the same
  command runs again. `--dry-run` prints every job's command and runs nothing: show it to the
  user before a campaign. `run_jobs.sh` is a thin wrapper of the package's runner
  `pyglacier.jobs`; from any folder the same runs as `glacier-run-jobs --driver NAME` with the
  same arguments (OUTDIR default `./out` there; `../config/X.xml` is the production's).
  `--driver NAME` also picks another driver of a folder: `prod_jet/run_jobs.sh --driver jet`.
- **Which files a campaign needs** depends on the analysis: the hadron-level analyses (the wake
  in hadrons, R<sub>AA</sub>, jets) need `--write-particlize both` and then stage 2, or
  `--hadrons-only` (hadrons made in the job); without either, a jet job writes only the hydro
  pair file.
- **The other drivers of `prod_jet`** run their campaigns with `--driver`:
  `./run_jobs.sh --driver jet ...` (`run_prod_jet_single.py`, files `single_jet_…`),
  `--driver jet-wake-2d`, `--driver vacuum` (files `pp_vacuum_…`). The form before 1.1,
  `PROD_SCRIPT=$PWD/run_prod_jet_single.py TAG_PREFIX=single_jet_seed ../prod_hydro/run_jobs.sh ...`,
  still works.
- **The physics is in the user XML** the driver names (`--help`, the folder's README). Copy it
  and pass the copy; do not edit `jetscape_main.xml` or files of the installed tree.
- **Centrality comes from the impact parameter.** Inside X-SCAPE, 3dMCGlauber ignores
  `cenMin`/`cenMax`; set `<b_max>` (Au+Au 0–10 % is 4.7 fm, 20 fm is minimum bias).
- **Hadrons are a second stage.** With `--write-particlize` the job stores the freeze-out
  surfaces and partons; `glacier-hadronize OUTDIR -j P --oversample N --n-frag M` (or
  `run_hadronize.py` in the folder) makes the hadron files on CPUs and can be repeated with other
  settings. `glacier-rehadronize MODE F` makes a jet file's jets again from its stored partons.
- **Planning and watching:** `prodwizard.py` writes the launch commands for a machine,
  `jobmon.py OUTDIR` shows jobs, events per hour and failures, `check_deposition.py OUTDIR`
  flags jobs that lost almost no jet energy (GLACIER's `tools/`; on the Mac wheel
  `glacier-prodwizard`, `glacier-jobmon`, `glacier-check-deposition`). A failed job's reason is in
  `OUTDIR/<stem>.log`.

## 5. The files and how to read them

| file | content | reader |
|---|---|---|
| `<stem>.h5` | the hydro pair: `arr` (jet leg), `arr_bg` (background), shape `(events, 4, nx, ny, neta, ntau)` | `h5py` |
| `<stem>_particlize.h5` | freeze-out surfaces, final partons, event table | `pyglacier.particlize_h5.ParticlizeFile` |
| `<stem>_hadrons_{bulk_jet,bulk_bg,jet_frag,extra_frag}.h5` | hadrons: medium + wake, medium alone, jet fragments, fragments of extra hard scatterings | `pyglacier.hadrons_h5.HadronFileReader` |
| `<stem>_hadrons.root`, `<campaign>_campaign.root` | the hadrons as ROOT files (`glacier-to-root`) | uproot, glacier-analysis's `analysis_root/HadronFileReader.h` |
| `<stem>.json`, `.xml`, `.log` | job summary, the exact XML, the log | |

```python
import numpy as np
from pyglacier.hadrons_h5 import HadronFileReader
with HadronFileReader("/path/to/campaign") as r:            # a directory, a file or a glob
    print(r.n_files, r.n_events, r.tags())
    dn, err = r.hist("bulk_bg", "pt", np.linspace(0, 4, 41), mask="charged")   # per event
    wake, werr = r.jet_minus_background("phi", np.linspace(-np.pi, np.pi, 33), mask="charged")
```

- Always `import hdf5plugin` before reading with plain `h5py`: the files are Blosc-compressed
  and every read fails without it (`OSError: Can't synchronously read data`). The readers of
  `pyglacier` import it themselves.
- Look at a file first: `h5_inspect.py FILE`. Compare two files or directories bit by bit:
  `h5_compare.py A B --ignore-stamps`. Both are in GLACIER's `tools/`.
- `HadronFileReader` takes the directory that holds the `_particlize.h5` files with their
  hadron files next to them (or the hadron files of a `--hadrons-only` job, or of
  `pythonic/oo_workflow.py`).
- **Decay levels (after v1.7).** Productions store the hadrons at the base level by default
  (attribute `decay_level = "base"`: π⁰, η, Σ⁰, K⁰ undecayed, in jets and bulk). Every reader
  (`HadronFileReader`, `JetEvents`, `HadronFile`, `Hadrons.from_h5`, `HadronArray.from_h5`)
  takes `decay_to`, default `"auto"`: base-level files are decayed to `"standard"` (cτ > 10 mm
  stable) with mother links, older files read as stored. Scripts take `--decay-to`
  (`pyglacier.hadrons_h5.add_decay_to_option`), notebooks `DECAY_TO`. Code that reads hadron
  files with plain `h5py` gets the stored, undecayed hadrons: use a reader, or decay with
  `pyglacier.hadrons_h5.decay_sample`. Tools that write or re-make files read with
  `decay_to=None`. Productions choose with `--decay-level base|legacy`.
- **HepMC3 for Rivet:** `glacier-to-hepmc3 OUTDIR --out FILE.hepmc.gz
  --beams Au,Au,200`. Always give the campaign's collision with `--beams` (best practice;
  without beams Rivet stops with `Could not identify beam particles`). Without it the converter
  takes the collision from the files (for `hadronize.py`'s hadron files: the particlize or pair
  file next to them) and warns when it finds none. `python -m pyglacier.hepmc3_check FILE` shows
  the beams as status 4.
- The analyses need no X-SCAPE and no GPU; `hadronize.py` needs X-SCAPE, but no GPU.

## 6. Analysing: glacier-analysis

The physics analyses (R<sub>AA</sub>, the jet wake, Z+jet, bulk and flow, O+O, Pb+Pb, the ROOT
readers, the Rivet analyses) and their notebooks are in
[glacier-analysis](https://github.com/glacier-hic/glacier-analysis). The user clones it; it runs in the
same environment as this directory:

| installation | where the clone usually is | how its scripts run |
|---|---|---|
| production container | `$WORK/glacier-analysis` on the host, `/work/glacier-analysis` inside | `docker run --rm --user "$(id -u):$(id -g)" -v "$WORK:/work" -w /work/glacier-analysis IMAGE python ...` (no `--gpus` for analyses) |
| Mac wheel | `~/glacier-work/glacier-analysis`, next to this copy | in the activated wheel environment |
| source build | anywhere, e.g. `~/glacier-analysis` | in the build's environment (`js_fno`, which has the checkout's pyglacier); `source <clone>/env/use_tree.sh <tree>` only for another tree |

If there is no clone, ask before cloning it:
`git clone https://github.com/glacier-hic/glacier-analysis.git` into the place above. For analysis
work, read its `AGENTS.md` (at the clone's top) before anything else. It needs GLACIER (for
js-contrib v1.9: its tag `v1.9`); an older installation fails there with `AttributeError: ... parse_decay_to` or a
message from `analysis/common`.

## 7. Rules

1. **Test small first.** One or two events with a fixed `--seed` and a new output directory
   before any campaign. Do not start a campaign, a long job or a large download without the
   user's explicit go: they take hours of GPU time and many GB of disk.
2. **Never write into the installation**: not into `/opt/glacier` or `/opt/X-SCAPE`, the wheel's
   `site-packages`, or (unless the user develops it) the source tree. Work in this copy and in
   the user's output directories. `glacier-examples` never overwrites; a fresh copy needs a
   new directory.
3. **Do not delete or overwrite production output.** A new setting gets a new OUTDIR.
4. **Oversamples are not events.** The N oversamples of one hadron file unit are N samplings
   of the same hydro event. Average them per event, then average over events; the readers'
   `hist`, `total` and `jet_minus_background` do this. Statistical errors come from the number
   of events.
5. **Know which error you report.** The reader's default error treats every hadron as
   independent (compound Poisson); resonance decays make it about 20 % too small for soft
   multiplicities. Files hadronized with `--correlated` need the paired error, which
   `jet_minus_background` selects by itself.
6. **The analysis scripts are examples, not vetted results.** Say so when you show a physics
   number, and state the cuts, the number of events and the campaign it came from.
7. **Do not invent options, XML tags or dataset names.** Check `--help`, the folder's
   `README.md`, `h5_inspect.py`, or the website.
8. **Report what ran.** Quote the command, where the output is, and the lines of the log that
   show success or failure (`... done in ... s` per event; `No CUDA device found` means the
   run was on the CPU).

## 8. Where to look things up

| topic | page |
|---|---|
| install: container, Mac wheel, analysis venv, source build | <https://glacier-hic.github.io/glacier/install/> |
| first event, the productions, clusters, the OSDF data | <https://glacier-hic.github.io/glacier/run/> |
| every command of a production in order, with the pages in depth | <https://glacier-hic.github.io/glacier/run/commands/> |
| every command and which installation has it | <https://glacier-hic.github.io/glacier/reference/commands/> |
| file layouts, hadrons, jets, the wake, ROOT | <https://glacier-hic.github.io/glacier/analysis/> |
| an analysis of your own on the readers' building blocks | <https://glacier-hic.github.io/glacier/analysis/writing/> |
| HepMC3 and Rivet | <https://glacier-hic.github.io/glacier/rivet/> |
| the Pythonic interface, modules in Python | <https://glacier-hic.github.io/glacier/python/> |
| tools (`prodwizard`, `jobmon`, `h5_inspect`, `h5_compare`, `js_osdf`) | <https://glacier-hic.github.io/glacier/reference/tools/> |
| the whole site in one file | <https://glacier-hic.github.io/glacier/llms-full.txt> |
