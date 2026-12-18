# Using the X-SCAPE container

One image, three uses:

| | use | GPU | you bring |
|---|---|---|---|
| [1](#1-the-production-scripts) | **the production scripts** (`run_prod_jet.py`, `run_prod_oo_isr.py`, `run_jobs.sh`, `hadronize.py`, ...) | yes (stage 2 hadronization: no) | an output directory |
| [2](#2-your-own-scripts-and-notebooks) | **your own scripts and notebooks**, production-like (the O+O workflow, the examples) | yes | your scripts/notebooks/XMLs in a directory |
| [3](#3-analysis-only) | **analysis only**: hadron and pair files, FastJet, plots, notebooks | no | the files (or OSDF paths) |

The image holds X-SCAPE with MUSIC (GPU), iSS, 3dMCGlauber, Matter, LBT, iColored, Pythia,
compiled, with pyglacier and its Pythonic layer
([`PYTHONIC.md`](../../python/PYTHONIC.md)), and the analysis packages (awkward,
vector, fastjet, particle, hist, mplhep, matplotlib, scipy, pandas, uproot, Jupyter). How it is
built: [`BuildContainerProd.md`](BuildContainerProd.md). This page: how to use it.

**On a Mac** containers can't reach the GPU (Metal); there the same scripts, notebooks and
outputs come as a Python wheel instead, installed with uv:
[`README_Mac_Usage.md`](../macos/README.md) (the wheels: [jhputschke/xscape-macos](https://github.com/glacier-hic/glacier/releases)).

Contents: [Get started](#get-started) · [The rules of the container](#the-rules-of-the-container)
· [1 Productions](#1-the-production-scripts) · [2 Own scripts and notebooks](#2-your-own-scripts-and-notebooks)
· [3 Analysis only](#3-analysis-only) · [Jupyter](#jupyter) · [HPC with Apptainer](#hpc-apptainer)
· [Troubleshooting](#troubleshooting) · [Reference](#reference)

---

## Get started

**Prerequisites.** Docker with the NVIDIA Container Toolkit (workstation, cloud VM), or
Apptainer/Singularity (HPC); an NVIDIA GPU and driver for uses 1 and 2. Use 3 runs on any
machine, CPU only.

**Pick the image.** `ghcr.io/glacier-hic/glacier-prod:<tag>` on Docker Hub; each tag holds amd64 and
arm64 (cu124: amd64 only), `docker pull` / `apptainer pull` take the right one.

| tag | CUDA | GPUs | host driver |
|---|---|---|---|
| `cu126` | 12.6 | V100, RTX 20xx-40xx, A100, A40, L4, H100, GH200 | supports CUDA ≥ 12.6 |
| `cu130` | 13.2 | GH200, B200/GB200, RTX 50xx / RTX PRO Blackwell, GB10 | supports CUDA ≥ 13.2 |
| `cu124` | 12.4 | as cu126 | older drivers (R550), amd64 only |

`nvidia-smi` on the host shows the highest CUDA version its driver supports (top right).
Each tag comes as:

- `cu126` — moving: the latest build. For a campaign take a fixed one,
  `cu126-<YYYYMMDD>-<xscape commit>` (e.g. `cu126-20261112-2e6e334`; a release: `cu126-v1.0.0`), so every job runs the
  same code. Don't mix images of different builds in one campaign: physics fixes change the
  results (the image's `/opt/X-SCAPE/BUILD_INFO.txt` lists its commits).
- `cu126-slim` — production only, without the analysis packages and Jupyter (0.6 GB
  smaller: 4.75 GB instead of 5.36 GB for cu130 arm64); fine for use 1.
- `cu126-viz` — with pyvista/vtk for `contribs/Visualization` (off-screen rendering).
- `...-gcs` — with Google Cloud Storage for Python.

The analysis packages, the helpers (`glacier-examples`, `glacier-jupyter`) and `PYTHONPATH` are
in the images built since 2026-10-28 (js-contrib `container_user`); older images only run
the production scripts.

**Pull it and check it:**

```bash
docker pull ghcr.io/glacier-hic/glacier-prod:cu126
docker run --rm --gpus all ghcr.io/glacier-hic/glacier-prod:cu126 nvidia-smi        # the GPU is seen
docker run --rm ghcr.io/glacier-hic/glacier-prod:cu126 \
  python /opt/glacier/packaging/container/image_check.py --analysis

# Apptainer
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126
apptainer exec --nv glacier_prod.sif nvidia-smi
```

`image_check.py` ends with `image_check: all ok` (it also runs when the image is built).

**Your first event, analysed**, line by line: a clone of
[glacier-analysis](https://github.com/glacier-hic/glacier-analysis) (the analyses, not in the image) in
`./work/`, one O+O event through the whole chain (under a minute on a GPU, the hadron files in
`./work/out_oo/`), and its analysis with glacier-analysis's `analysis/tutorials/first_event.py`:

```bash
mkdir -p work
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis   # the analyses (once)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 bash -c \
  'test -d /work/examples || glacier-examples /work; cd /work/examples/pythonic &&
   python oo_workflow.py --events 1 --outdir /work/out_oo'
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work/glacier-analysis \
  ghcr.io/glacier-hic/glacier-prod:cu126 python analysis/tutorials/first_event.py /work/out_oo
```

---

## The rules of the container

Everything below follows from four rules.

1. **The image is read-only; your files live in `/work`.** The X-SCAPE tree is
   `/opt/X-SCAPE` (Apptainer: read-only; Docker: owned by root). Mount a directory of yours
   at `/work` (`-v "$PWD/work:/work"`, Apptainer `--bind "$PWD/work:/work"`) and write every
   output there. A file written anywhere else is gone when the container ends.
2. **Run as yourself.** Docker: `--user "$(id -u):$(id -g)"`, else the outputs belong to root.
   Apptainer runs as you anyway.
3. **GPU access is explicit.** Docker `--gpus all` (or `--gpus device=1`), Apptainer `--nv`.
   Without it MUSIC falls back to its CPU path: ~10× slower, and its numbers are not the GPU's.
4. **Everything finds the tree by itself.** `import pyglacier` works everywhere (`PYTHONPATH`);
   scripts and notebooks find the build through `$XSCAPE=/opt/X-SCAPE`
   (`pyglacier.paths`); each job runs in a private working directory under its output
   directory (`pyglacier.workdir.JobDir`, the production scripts' `OUTDIR/work/`), so jobs never
   share files and nothing writes into the image.

Where things are:

| | path in the container |
|---|---|
| GLACIER | `/opt/glacier` (its `production/`, `examples/`, `tools/`, `python/`) |
| X-SCAPE tree, build | `/opt/X-SCAPE` (= `/opt/glacier/external/xscape`), `/opt/X-SCAPE/build_gpu` |
| glacier-contrib | `/opt/glacier/external/glacier-contrib` |
| the examples and production scripts | `/opt/glacier/production` and `/opt/glacier/examples` (`$EX` below: the production) |
| Docker's start directory | `$EX/prod_jet` (Apptainer: the directory you start it from) |
| your files | `/work` (you mount it) |

```bash
EX=/opt/glacier/production
```

---

## 1 The production scripts

The productions run from the image's scripts, with their outputs in `/work`. Their full
documentation: [`prod_jet/README.md`](../../production/prod_jet/README.md)
(Au+Au with jets), [`prod_isr/README.md`](../../production/prod_isr/README.md)
(O+O with ISR), [`README_2stage.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_2stage.md) (the two stages);
for clusters, SLURM arrays and several GPUs: [`BuildContainerProd.md`](BuildContainerProd.md#running-the-image).

```bash
IMG=ghcr.io/glacier-hic/glacier-prod:cu126
mkdir -p prod

# Au+Au 0-10 % with a jet: 2 events (Docker starts in prod_jet)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  python run_prod_jet.py --events 2 --seed 1 --write-particlize both --outdir /work/out

# a campaign: 20 jobs x 25 events, unique seeds, 4 jobs at a time on the GPU (its own OUTDIR)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  ./run_jobs.sh -j 4 --campaign test 20 25 0 /work/out_test --write-particlize both

# O+O with initial-state radiation (another directory: -w)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" \
  -w /opt/glacier/production/prod_isr $IMG \
  python run_prod_oo_isr.py --events 2 --seed 5 --outdir /work/out_oo

# stage 2 (hadronization) needs no GPU
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  python run_hadronize.py /work/out -j 4 --oversample 500 --n-frag 50
```

- **Put OUTDIR one level inside `/work`** (`/work/out`, not `/work`): every job records its
  seed in `OUTDIR/../seeds_used.tsv`.
- **Your own physics settings:** mount a directory with your user XML and pass it,
  `-v "$PWD/xml:/xml:ro"` and `--user-xml /xml/PbPb_0_10.xml`
  ([details](BuildContainerProd.md#a-different-collision-system-your-own-user-xml)).
- **Long campaigns:** `docker run -d ...` (detached; `docker logs -f <id>` to follow), or the
  launchers [`launch_2gpu.sh`](../../tools/launch_2gpu.sh) / [`launch_2gpu_oo.sh`](../../tools/launch_2gpu_oo.sh)
  for one campaign per GPU ([`README_launch.md`](../../tools/README_launch.md)).
- **Getting the outputs home** (OSDF, Google Cloud Storage):
  [`BuildContainerProd.md`](BuildContainerProd.md#getting-the-outputs-home).

---

## 2 Your own scripts and notebooks

### 2.1 Start from the examples

The examples can't run in the read-only image tree (they write next to themselves). Copy them
into `/work` once and work on the copy:

```bash
mkdir -p work
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 \
  glacier-examples /work
```

`work/production/` now holds the production scripts, their notebooks and the user XMLs
(`config/`), `work/examples/` the Pythonic examples (`pythonic/`) and the toy modules
(`python_modules/`), editable on the host with your own editor. The analyses
are in glacier-analysis, cloned into `work/glacier-analysis` ([§3](#3-analysis-only)). `glacier-examples`
never overwrites: for a fresh copy give a new directory.

Run one, here the O+O workflow as a script ([`oo_workflow.py`](../../examples/pythonic/oo_workflow.py):
3dMCGlauber → Pythia + ISR → MUSIC → Matter (the O+O default; LBT experimental) → iColored + iSS → two hadron files):

```bash
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" \
  -w /work/examples/pythonic ghcr.io/glacier-hic/glacier-prod:cu126 \
  python oo_workflow.py --events 3 --seed 7 --outdir /work/out_oo
```

The notebook version, [`oo_workflow.ipynb`](../../examples/pythonic/oo_workflow.ipynb)
(the same run, then the hadron files read back, awkward arrays, spectra with errors, FastJet),
runs in Jupyter: [Jupyter](#jupyter). Every copied example works too (production scripts,
`per_event_loop.py`, the bulk writers, `python_modules/`, ...): they find the build through
`$XSCAPE` (`pyglacier.paths`), exactly as the image's own, and run in a working directory
of their own.

### 2.2 A script of your own

Put your script and its user XML in `work/` (e.g. start from a copy of
`examples/pythonic/oo_workflow.xml` and `oo_workflow.py`). The skeleton every such script has:

```python
# work/my_job.py
import pyglacier as js                  # on PYTHONPATH in the image
from pyglacier.hadrons_h5 import HadronH5Writer

with js.JobDir("/work/out_mine", "/work/my_job.xml") as job:   # private working directory
    with js.per_event(job.main_xml, job.user_xml) as driver, \
         HadronH5Writer("/work/out_mine/my_job_hadrons.h5", tag="jet_frag", n_samples=1) as out:
        for i in driver.events():                              # one iteration per event
            jets = driver.hadronization_manager.hadron_array()
            out.append_unit(jets.to_dict(), unit=i, event=i)
            print(i, len(jets), "jet hadrons")
```

```bash
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 python my_job.py
```

- `js.JobDir(out_dir, user_xml)` copies your XML to `out_dir/`, makes its `../` paths
  (e.g. iSS's tables) absolute for the image's build, gives the job a private working directory
  `out_dir/work/<name>` (MUSIC and 3dMCGlauber write side files there) and removes it after a
  successful run. Use absolute output paths: inside the `with` the current directory is that
  working directory.
- `driver.events()`, `final_parton_array()`, `hadron_array()`, the hadron files, writing a
  module of your own in Python: [`PYTHONIC.md`](../../python/PYTHONIC.md).
- The physics is in the user XML; X-SCAPE's defaults are in
  `/opt/X-SCAPE/config/jetscape_main.xml`.

### 2.3 Python packages that are not in the image

Install them into `/work`, once, and put that directory on the path:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 \
  pip install --no-deps --target /work/pylib seaborn
P=/opt/glacier/external/glacier-contrib/contribs
docker run ... -e PYTHONPATH=/work/pylib:/opt/glacier/python:$P/FastHydro/python:$P/PyFNOHydro/python ...
```

`--no-deps` installs the package alone: the image has its dependencies (numpy, pandas,
matplotlib), and without it pip copies its own numpy and the rest into `/work/pylib`, in front
of the image's. The `PYTHONPATH` is the image's own with `/work/pylib` in front. Don't upgrade
numpy or h5py this way: `pyjetscape_core` is compiled against the image's numpy.
For a group, a small Dockerfile of your own is cleaner:
`FROM ghcr.io/glacier-hic/glacier-prod:cu126-<date>-<commit>` + `RUN pip install --no-cache-dir seaborn`.

### 2.4 Changing GLACIER's Python code: glacier-overlay

From GLACIER 1.3, `glacier-overlay` runs newer Python code in the image you already have:
your glacier checkout, or a patch release's tree of the image's X.Y (a 1.3.2 tree in a 1.3.0
image). The tree's `python/` comes first on the path. X-SCAPE, MUSIC4GPU, iSS and the compiled
core stay the image's (`GLACIER_CORE_DIR`). A tree of another X.Y is refused, because the
bindings change between minor releases: pull that release's image instead.

```bash
git clone -b v1.3.1 https://github.com/glacier-hic/glacier.git ~/glacier-1.3.1   # or your checkout
docker run --rm --gpus all -v "$HOME/glacier-1.3.1:/overlay:ro" -v "$PWD:/work" IMAGE \
  glacier-overlay /overlay python /overlay/production/prod_jet/run_prod_jet.py ...
apptainer exec --nv --bind "$HOME/glacier-1.3.1:/overlay" glacier_prod.sif \
  glacier-overlay /overlay glacier-run-jobs ...
```

- Run the tree's drivers (`/overlay/production/...`) or the `glacier-*` commands, not
  `/opt/glacier/production`: the image's drivers put the image's `pyglacier` first themselves.
- `--contrib DIR` puts a newer glacier-contrib checkout first too (default: the tree's
  `external/glacier-contrib`, after `tools/glacier fetch`); `--fno DIR` does the same for a
  glacier-ml-fno checkout (in the glacier-ml-fno image).
- `campaign.env` records the overlay with the image's build (`IMAGE_BUILD ... + overlay ...`,
  `INFO_OVERLAY`), so a campaign stops when its overlay changes, as for a new image. The files'
  `glacier_version` is the overlay's.
- Whether a patch release's overlay is enough: `packaging/macos/check_python_only.sh --image
  vX.Y.0 vX.Y.Z`. New conda or pip packages, or changes to the image's own scripts, need new
  images.
- `tools/slurm_prod_array.sh` does not yet wrap its jobs in an overlay.

An image before 1.3 has no `GLACIER_CORE_DIR`: there, put your checkout's `python/` first on
`PYTHONPATH` yourself and copy the image's `pyjetscape_core*.so` into it.

Changes to C++ (X-SCAPE, the bindings) need a build of your own: the development image
([`BuildContainerDev.md`](BuildContainerDev.md)) or a native build.

---

## 3 Analysis only

No GPU and no simulation: the image is the analysis environment. Leave out `--gpus` / `--nv`.

The physics analyses (R_AA, the jet wake, Z+jet, bulk and flow, O+O, Pb+Pb, the ROOT readers,
the Rivet analyses) are not in the image: they live in
[glacier-analysis](https://github.com/glacier-hic/glacier-analysis). Clone it once on the host into the
directory you mount at `/work`, so that it is at `/work/glacier-analysis`, editable on the host, and
the results land in your clone; mount the production files next to it:

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis   # update: git -C work/glacier-analysis pull

# the jet and wake observables of a production directory -> work/glacier-analysis/wake_hadrons.h5
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v "$PWD/prod:/data:ro" \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126 \
  python analysis/wake_hadrons.py /data/out -o wake_hadrons.h5

# check the environment and open every file of a production directory
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v "$PWD/prod:/data:ro" \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126 \
  python env/check_env.py /data/out --no-render

# a script of yours on your files
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 python my_analysis.py /work/data
```

Apptainer: `git clone ... $W/glacier-analysis`, then
`apptainer exec --pwd /work/glacier-analysis --bind $W:/work glacier_prod.sif python analysis/wake_hadrons.py /work/out -o wake_hadrons.h5`.
The image's `pyglacier` points the analyses at the image's drivers, so the scripts that make
their own input files run them (give them `--gpus all`). js-analysis needs the readers of v1.9
or later: any GLACIER image.

Reading the files: `js.HadronArray.from_h5("..._hadrons_jet_frag.h5")`, `.to_awkward()`,
`js.select(...)`, FastJet on the jagged arrays ([`PYTHONIC.md`](../../python/PYTHONIC.md));
the readers for whole campaigns, ROOT files with uproot, the analysis notebooks:
[`README_analysis.md`](https://github.com/glacier-hic/glacier/blob/main/docs/notes/README_analysis.md). Notebooks to start from:

| notebook | where | reads |
|---|---|---|
| `pythonic/oo_analysis.ipynb` | `glacier-examples`' copy | the O+O hadron files **streamed from the OSDF** (public, nothing to download) |
| `pythonic/oo_workflow.ipynb` (sections 4-6) | `glacier-examples`' copy | the hadron files of your own run |
| `examples/analysis/jet_wake.ipynb` | `glacier-examples`' copy | a pair file and its hadron files |
| `examples/analysis/oo_isr_overview.ipynb` | `glacier-examples`' copy | an O+O production |
| `analysis/tutorials/hadron_distributions.ipynb`, `jet_fastjet*.ipynb` | your glacier-analysis clone | a production directory |
| `analysis/wake_hadrons.ipynb`, `analysis/wake_observables.ipynb` | your glacier-analysis clone | the outputs of `wake_hadrons.py`, `wake_observables.py` |

Remote files: pelicanfs reads `osdf://` paths in place (public namespaces need no token; a
protected one: `-e BEARER_TOKEN_FILE=/work/token`); the `-gcs` images read `gs://`.
Without a container, the same packages come as a venv: [glacier-analysis `env/`](https://github.com/glacier-hic/glacier-analysis/blob/main/env/README.md).

---

## Jupyter

`glacier-jupyter [DIR]` starts JupyterLab on port 8888 with `DIR` (default `/work`) as its
root, and prints the URL with its access token.

**On your workstation (Docker):**

```bash
docker run --rm -it --gpus all --user "$(id -u):$(id -g)" -p 8888:8888 \
  -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 glacier-jupyter
```

Open the `http://127.0.0.1:8888/lab?token=...` line it prints. The notebooks in
`work/examples/` (from `glacier-examples`) open with the image's Python ("Python 3
(ipykernel)"); simulations in a notebook use the GPU as scripts do. Stop with Ctrl-C (twice).

- **Another port:** `-p 8890:8888`, then `127.0.0.1:8890`.
- **On a remote machine** (a GPU server): start it there as above, then from your laptop
  `ssh -N -L 8888:localhost:8888 user@server` and open the URL locally.
- **Jupyter's settings and history** live in `$HOME`, which is a temporary directory with
  `--user`; to keep them, `-e HOME=/work/.home`.
- **Analysis only:** the same without `--gpus all`.

**On a cluster (Apptainer):** below.

---

## HPC: Apptainer

Apptainer runs the same image as you, with your home directory mounted and the host's network.
Three differences to Docker: `--nv` for the GPU, `--bind` for `/work`, and it starts in the
current directory (not the image's start directory), so give `--pwd` or full paths.

```bash
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126-<date>-<commit>
W=$SCRATCH/glacier-work; mkdir -p $W
EX=/opt/glacier/production

# 1 productions (more in BuildContainerProd.md: SLURM arrays, several GPUs): stage 1 on the GPU,
#   stage 2 (the hadrons) on the CPU
apptainer exec --nv --pwd $EX/prod_jet --bind $W:/work glacier_prod.sif \
  python run_prod_jet.py --events 2 --seed 1 --write-particlize both --outdir /work/out
apptainer exec --pwd $EX/prod_jet --bind $W:/work glacier_prod.sif \
  python run_hadronize.py /work/out -j 4 --oversample 500 --n-frag 50

# 2 the examples, a script of your own
apptainer exec --bind $W:/work glacier_prod.sif glacier-examples /work
apptainer exec --nv --pwd /work/examples/pythonic --bind $W:/work glacier_prod.sif \
  python oo_workflow.py --events 3 --outdir /work/out_oo

# 3 analysis, no GPU: glacier-analysis cloned into $W, then your own scripts
git clone https://github.com/glacier-hic/glacier-analysis.git $W/glacier-analysis     # once
apptainer exec --pwd /work/glacier-analysis --bind $W:/work glacier_prod.sif \
  python analysis/tutorials/first_event.py /work/out_oo
apptainer exec --pwd /work --bind $W:/work glacier_prod.sif python my_analysis.py
```

In a SLURM batch script these lines run as they are (after `#SBATCH --gpus=1` etc.).

**Jupyter on a compute node:**

```bash
salloc --gpus=1 --time=2:00:00                  # your site's options; you land on a node
apptainer exec --nv --bind $SCRATCH/glacier-work:/work glacier_prod.sif glacier-jupyter
#   -> prints http://127.0.0.1:8888/lab?token=... and the node's name is `hostname`
```

In Apptainer, `glacier-jupyter` listens on 127.0.0.1 only (the node is shared). From your
laptop, tunnel through the login node to the compute node:

```bash
ssh -N -L 8888:localhost:8888 -J user@login.cluster user@<node>   # if nodes accept ssh
ssh -N -L 8888:<node>:8888 user@login.cluster                     # else: JUPYTER_IP=0.0.0.0
```

For the second form start it with `apptainer exec --env JUPYTER_IP=0.0.0.0 ...` (the token
still protects it). Where the centre runs Open OnDemand or JupyterHub, ask how to register a
container kernel; the kernel's command is the image's `python -m ipykernel_launcher`.

- **Mixed clusters:** a `.sif` holds one CPU architecture; on x86 login nodes with arm64 GPU
  nodes (GH200), `apptainer pull --arch arm64`.
- **Home directory:** Apptainer mounts it, but write outputs to `/work` (scratch), not `~`.

---

## Troubleshooting

| symptom | cause, fix |
|---|---|
| `Permission denied` / `Read-only file system` when writing | writing into the image or into `/work` itself where OUTDIR's parent must be writable: write to `/work/<something>`; Docker: `--user` and a directory you own |
| outputs owned by root | Docker without `--user "$(id -u):$(id -g)"`; `sudo chown -R $USER work/` once |
| `No CUDA device found ... falling back to CPU` | no `--gpus all` / `--nv`, or the driver is older than the image's CUDA: `nvidia-smi`, take `cu124` for R550 drivers |
| `docker: could not select device driver "" with capabilities: [[gpu]]` | the NVIDIA Container Toolkit is not installed on the host |
| `python: can't open file 'run_prod_jet.py'` | Apptainer: add `--pwd $EX/prod_jet` or use the full path |
| `glacier-examples: ... exists and is not empty` | it never overwrites: give another directory |
| `JobDir: not found: .../music_input` | `JETSCAPE_BUILD` or `XSCAPE` set to something else; in the image leave them unset |
| `ModuleNotFoundError: awkward` (fastjet, Jupyter, ...) | a `-slim` image, or an image older than 2026-10-28 |
| Jupyter: page does not load | Docker: `-p 8888:8888` missing; Apptainer: tunnel to the node, not the login node |
| Matter warnings `Second instance ... el_vector` for ISR partons | harmless: an ISR parton before t = 0 outside the light cone, no medium there |

---

## Reference

**Helpers** (on `PATH`; sources in [`packaging/container/`](./)):

| command | does |
|---|---|
| `glacier-examples [DEST]` | copies the production and the examples to `DEST/production` and `DEST/examples` (default `DEST` `/work`); never overwrites |
| `glacier-utils [DEST]` | copies GLACIER's tools to `DEST` (default `/work/utils`) |
| `glacier-overlay [--contrib DIR] [--fno DIR] TREE CMD...` | runs CMD with a newer glacier tree's Python code of this image's X.Y (1.3 on; [2.4](#24-changing-glaciers-python-code-glacier-overlay)) |
| `glacier-jupyter [DIR] [options]` | JupyterLab in `DIR` (default `/work`), port `$JUPYTER_PORT` (8888); 0.0.0.0 in Docker, 127.0.0.1 in Apptainer (`$JUPYTER_IP`) |
| `glacier-entry` | the entrypoint: a writable `HOME` for `docker --user`, then your command |
| `glacier-to-root`, `glacier-to-hepmc3` | hadron files → ROOT (a campaign), → HepMC3 (images from GLACIER 1.1 on; before: `python -m pyglacier.h5_to_root`, `python -m pyglacier.hepmc3_out`) |
| `glacier-hadronize INPUTS -j P [options]` | stage 2: a campaign's particlize files → hadron files, as `run_hadronize.py` (from 1.1 on) |
| `glacier-rehadronize MODE` | a jet file's jets again: `colorless`, `icolored`, `replay`, `negative` (from 1.1 on; before: `python rehadronize_*.py` in `prod_OO_isr/`) |
| `glacier-run-jobs` | the campaign runner the productions' `run_jobs.sh` call (from 1.1 on) |
| `python /opt/glacier/packaging/container/image_check.py [--analysis] [--viz]` | checks the image |

**Environment** (set in the image):

| variable | value | used by |
|---|---|---|
| `XSCAPE` | `/opt/X-SCAPE` | `pyglacier.paths`, the production scripts: the tree |
| `JETSCAPE_BUILD` | unset (→ `$XSCAPE/build_gpu`) | `pyglacier.paths`: another build |
| `PYTHONPATH` | `/opt/glacier/python` (glacier-contrib is pip-installed: `import fasthydro`, `pyfnohydro`, `pyfnohydro3d`) | `import pyglacier` |
| `PYTHIA8DATA` | Pythia's xmldoc | Pythia |
| `MUSIC_EOS_TABLE` | MUSIC's EoS 9 table | e → T for pair files (analysis) |
| `MPLBACKEND` | `Agg` | matplotlib without a display (Jupyter shows plots inline anyway) |

**In Python:** `pyglacier.paths.xscape_root()`, `build_dir()`, `main_xml()`, `examples_dir()`;
`js.JobDir(out_dir, user_xml, *, name=None, main_xml=None, build=None, keep=False)`
(`job.main_xml`, `job.user_xml`, `job.path`).
