# Production container

The production image `ghcr.io/glacier-hic/glacier-prod` is the ready-made setup for Linux machines with an NVIDIA GPU: workstations, cloud VMs (Docker) and HPC clusters (Apptainer). It holds X-SCAPE with MUSIC on the GPU (MUSIC4GPU, CUDA), iSS, 3dMCGlauber, Matter, LBT, iColored and Pythia, all compiled, together with pyglacier and its Pythonic layer and the analysis packages (awkward, vector, fastjet, particle, hist, mplhep, matplotlib, scipy, pandas, uproot, JupyterLab). Nothing is compiled on your machine. One image serves three uses:

| use                                                                                                          | GPU                             | you bring                                             |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------- | ----------------------------------------------------- |
| **the production scripts** (`run_prod_jet.py`, `run_prod_oo_isr.py`, `run_jobs.sh`, `run_hadronize.py`, ...) | yes; stage 2 (hadronization) no | an output directory                                   |
| **your own scripts and notebooks** (the O+O workflow, the examples, Python modules of your own)              | yes                             | your scripts, notebooks and XMLs in a directory       |
| **analysis**: the analyses of glacier-analysis, your own (hadron and pair files, FastJet, plots, notebooks)  | no                              | a clone of glacier-analysis; the files, or OSDF paths |

The physics analyses are not in the image: they live in their own repository, [glacier-analysis](https://github.com/glacier-hic/glacier-analysis), which you clone on the host into the directory you mount, so the container sees it at `/work/glacier-analysis` ([§7](#7-the-analyses-glacier-analysis-and-analysis-without-a-gpu)).

On a Mac

Containers on macOS can't reach the GPU: Docker runs them in a Linux VM without Metal. Use the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) there; the scripts, notebooks and outputs are the same.

## 1. Requirements

- **For simulations:** an NVIDIA GPU with a driver recent enough for the image's CUDA version (table below), and either
  - **Docker** with the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) (workstation, cloud VM), or
  - **Apptainer** (or Singularity) on an HPC cluster; it needs no extra toolkit.
- **For analysis and hadronization only:** any Linux machine with Docker or Apptainer; no GPU.
- **Disk:** the full image is about 5.4 GB (5.36 GB for `cu130` on arm64); the `-slim` variant is 0.6 GB smaller.

Pick the tag by the CUDA version your driver supports. `nvidia-smi` on the host prints it in the top right corner ("CUDA Version").

| tag     | CUDA | GPUs                                                               | host driver                         | CPU architectures |
| ------- | ---- | ------------------------------------------------------------------ | ----------------------------------- | ----------------- |
| `cu126` | 12.6 | V100, RTX 20xx–40xx, A100, A40, L4, H100, GH200                    | supports CUDA 12.6 or later (R560+) | amd64, arm64      |
| `cu130` | 13.2 | GH200, B200/GB200, RTX 50xx / RTX PRO Blackwell, GB10; **no V100** | supports CUDA 13.2 or later (R580+) | amd64, arm64      |
| `cu124` | 12.4 | as `cu126`                                                         | older drivers (R550)                | amd64 only        |

Each tag is a multi-architecture manifest: `docker pull` and `apptainer pull` take the image for the machine's CPU (x86_64 or ARM, e.g. GH200 and GB10). There is no performance difference to expect between `cu124` and `cu126`.

For a campaign, pin the image

`cu126` is a **moving** tag: it always points at the latest build. For a production campaign take a fixed tag: a release's, `cu126-v1.3.0` (`cu130-v1.3.0`, `cu124-v1.3.0`; the number is GLACIER's release, the same as the Mac wheel's), a dated one, `cu126-<YYYYMMDD>-<glacier commit>`, or the image digest, and use the same one on every machine. Physics fixes change results, so don't mix images of different builds in one campaign, and record which image you used: the output files don't say. The image's `/opt/X-SCAPE/BUILD_INFO.txt` lists the glacier commit and the components' commits it was built from. js-contrib's images up to v1.9 are `jhputschke/xscape-prod` on Docker Hub (`cu126-v1.9`, ...).

## 2. Pull the image and check it

**Docker:**

```bash
docker pull ghcr.io/glacier-hic/glacier-prod:cu126
docker run --rm --gpus all ghcr.io/glacier-hic/glacier-prod:cu126 nvidia-smi       # the GPU is seen
docker run --rm ghcr.io/glacier-hic/glacier-prod:cu126 \
  python /opt/glacier/packaging/container/image_check.py --analysis
```

**Apptainer:**

```bash
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126
apptainer exec --nv glacier_prod.sif nvidia-smi
apptainer exec glacier_prod.sif \
  python /opt/glacier/packaging/container/image_check.py --analysis
```

`image_check.py` ends with `image_check: all ok`. To confirm that the bindings were built against the GPU MUSIC:

```bash
docker run --rm ghcr.io/glacier-hic/glacier-prod:cu126 \
  python -c "import pyglacier as js; print(js.HAS_CORE, js.pyjetscape_core.MUSIC_BACKEND)"
# -> True music4gpu-cuda
```

## 3. The rules of the container

Everything else on this page follows from four rules.

1. **The image is read-only; your files live in `/work`.** The X-SCAPE tree is `/opt/X-SCAPE` (read-only in Apptainer, owned by root in Docker). Mount a directory of yours at `/work` (Docker `-v "$PWD/work:/work"`, Apptainer `--bind "$PWD/work:/work"`) and write every output there. A file written anywhere else is gone when the container ends.
1. **Run as yourself.** With Docker, pass `--user "$(id -u):$(id -g)"`, or the outputs belong to root. Apptainer runs as you anyway.
1. **GPU access is explicit.** Docker `--gpus all` (or `--gpus device=1`), Apptainer `--nv`. Without it MUSIC falls back to its CPU path: about 10× slower, and its numbers are not the GPU's.
1. **Everything finds the tree by itself.** `import pyglacier` works everywhere; scripts and notebooks find the build through `$XSCAPE=/opt/X-SCAPE` (pyglacier.paths), and each job runs in a private working directory under its output directory, so jobs never share files and nothing writes into the image. Leave `XSCAPE` and `JETSCAPE_BUILD` as the image sets them.

Where things are inside the container:

|                              | path                                                                                                       |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------- |
| GLACIER                      | `/opt/glacier` (its `production/`, `examples/`, `tools/`, `python/`)                                       |
| X-SCAPE tree, build          | `/opt/X-SCAPE` (= `/opt/glacier/external/xscape`), `/opt/X-SCAPE/build_gpu`                                |
| glacier-contrib              | `/opt/glacier/external/glacier-contrib`                                                                    |
| production scripts, examples | `/opt/glacier/production`, `/opt/glacier/examples`                                                         |
| start directory              | Docker: `/opt/glacier/production/prod_jet`; Apptainer: the directory you start it from                     |
| your files                   | `/work` (you mount it)                                                                                     |
| the analyses                 | your clone of glacier-analysis, `/work/glacier-analysis` (cloned on the host into the directory you mount) |
| X-SCAPE's default parameters | `/opt/X-SCAPE/config/jetscape_main.xml`                                                                    |

## 4. Your first event

Line by line from the image to an analysed event: a clone of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis) (the analyses, not in the image) into your directory, one central Au+Au event at 200 GeV with a jet (`glacier-prod jet`: the image's one-stage driver, from any folder) through the [one-stage chain](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md) (3dMCGlauber, Pythia, 3+1D MUSIC on the GPU, MATTER + LBT with recoils and holes, Colorless + iSS; seconds on a GPU), and its analysis from the clone.

**Docker:**

```bash
mkdir -p work
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis   # the analyses (once)
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" \
  ghcr.io/glacier-hic/glacier-prod:cu126 glacier-examples /work   # drivers + XMLs -> work/production (once)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 \
  glacier-prod jet --events 1 --seed 1 --user-xml /work/production/config/AuAu_JS_tune_AA22_3d.xml \
    --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir /work/out_auau
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work/glacier-analysis \
  ghcr.io/glacier-hic/glacier-prod:cu126 python analysis/tutorials/first_event.py /work/out_auau
```

**Apptainer:**

```bash
W=$SCRATCH/glacier-work; mkdir -p $W
git clone https://github.com/glacier-hic/glacier-analysis.git $W/glacier-analysis     # the analyses (once)
apptainer exec --bind $W:/work glacier_prod.sif glacier-examples /work   # drivers + XMLs -> $W/production (once)
apptainer exec --nv --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-prod jet --events 1 --seed 1 --user-xml /work/production/config/AuAu_JS_tune_AA22_3d.xml \
    --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir /work/out_auau
apptainer exec --pwd /work/glacier-analysis --bind $W:/work glacier_prod.sif \
  python analysis/tutorials/first_event.py /work/out_auau
```

`first_event.py` prints the event's record, the medium's dNch/dη and ⟨pT⟩ and the jets of the jet's hadrons, with the holes subtracted ([the output of one event](https://glacier-hic.github.io/glacier/#from-zero-to-an-analysed-event)).

To read and edit the production scripts, the Pythonic examples (`pythonic/`), the toy Python modules (`python_modules/`), the production notebooks and the user XMLs, copy them out of the read-only image: `glacier-examples /work` puts them in `work/production/` and `work/examples/`, editable on the host with your own editor. Inside `/work/production`, `glacier-prod` runs the copy's drivers, edited ones too. The analyses are not among them: they are in glacier-analysis ([§7](#7-the-analyses-glacier-analysis-and-analysis-without-a-gpu)). `glacier-examples` never overwrites: for a fresh copy, give it a new directory. What the event does and what the files contain: [Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md).

## 5. Running the productions

`glacier-prod` (one job), `glacier-run-jobs` (a campaign) and `glacier-hadronize` run the image's drivers from any folder, with their outputs in `/work` ([The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md)). The scripts themselves run from the image's copy too: Docker starts in `prod_jet`; for another folder, change the directory with `-w`.

```bash
IMG=ghcr.io/glacier-hic/glacier-prod:cu126
mkdir -p prod

# Au+Au 0-10 % with a jet: 2 events
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir /work/out

# stage 2 (hadronization) needs no GPU
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  glacier-hadronize /work/out -j 4 --oversample 500 --n-frag 50
```

Put OUTDIR one level inside `/work`

Use `/work/out`, not `/work`: every job records its seed in `OUTDIR/../seeds_used.tsv`, so the parent of OUTDIR must be writable too.

Your own physics settings go in a user XML that you mount and pass: `-v "$PWD/xml:/xml:ro"` and `--user-xml /xml/PbPb_0_10.xml`. Campaigns, several jobs per GPU, SLURM arrays and the two stages are explained in [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md), [Au+Au jets (one stage)](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md), [Z+jet and other systems](https://glacier-hic.github.io/glacier/run/zjet-other/index.md) and [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md).

## 6. Your own scripts and notebooks

### A script of your own

Put the script and its user XML in `work/` (start from a copy of `examples/pythonic/oo_workflow.py` and `oo_workflow.xml`). Every such script has the same skeleton:

```python
# work/my_job.py
import pyglacier as js
from pyglacier.hadrons_h5 import HadronH5Writer

with js.JobDir("/work/out_mine", "/work/my_job.xml") as job:      # private working directory
    with js.per_event(job.main_xml, job.user_xml) as driver, \
         HadronH5Writer("/work/out_mine/my_job_hadrons.h5", tag="jet_frag", n_samples=1) as out:
        for i in driver.events():                                 # one iteration per event
            jets = driver.hadronization_manager.hadron_array()
            out.append_unit(jets.to_dict(), unit=i, event=i)
            print(i, len(jets), "jet hadrons")
```

```bash
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 python my_job.py
```

`js.JobDir(out_dir, user_xml)` copies your XML to `out_dir/`, makes its relative paths (such as iSS's tables) absolute for the image's build, runs the job in a private directory `out_dir/work/<name>` and removes that directory after a successful run. Inside the `with` block the current directory is that working directory, so use absolute output paths. The interface (`driver.events()`, `hadron_array()`, the hadron files) is described in [The Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md); writing physics modules in Python in [Writing modules in Python](https://glacier-hic.github.io/glacier/python/modules/index.md).

### Python packages that are not in the image

Install them once into `/work` and put that directory in front of the image's own path:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 \
  pip install --no-deps --target /work/pylib seaborn
P=/opt/glacier/external/glacier-contrib/contribs
docker run ... -e PYTHONPATH=/work/pylib:/opt/glacier/python:$P/FastHydro/python:$P/PyFNOHydro/python ...
```

`--no-deps` installs the package alone: the image has its dependencies (numpy, pandas, matplotlib), and without it pip copies its own numpy and the rest into `/work/pylib`, in front of the image's. Don't upgrade numpy or h5py this way: pyjetscape_core is compiled against the image's numpy. The `PYTHONPATH` above is the image's own with `/work/pylib` in front. For a group, a small Dockerfile of your own is cleaner: `FROM ghcr.io/glacier-hic/glacier-prod:cu126-<date>-<commit>` plus `RUN pip install --no-cache-dir seaborn`.

### Changing GLACIER's Python code: glacier-overlay

From GLACIER 1.3, `glacier-overlay` runs newer Python code in the image you already have: your glacier checkout, or a patch release's tree of the image's X.Y (a 1.3.2 tree in a 1.3.0 image). The tree's `python/` comes first on the path. X-SCAPE, MUSIC4GPU, iSS and the compiled core stay the image's (`GLACIER_CORE_DIR`). A tree of another X.Y is refused, because the bindings change between minor releases: pull that release's image instead.

```bash
git clone -b v1.3.1 https://github.com/glacier-hic/glacier.git ~/glacier-1.3.1   # or your checkout
docker run --rm --gpus all -v "$HOME/glacier-1.3.1:/overlay:ro" -v "$PWD:/work" IMAGE \
  glacier-overlay /overlay python /overlay/production/prod_jet/run_prod_jet.py ...
apptainer exec --nv --bind "$HOME/glacier-1.3.1:/overlay" glacier_prod.sif \
  glacier-overlay /overlay glacier-run-jobs ...
```

- Run the tree's drivers (`/overlay/production/...`) or the `glacier-*` commands, not `/opt/glacier/production`: the image's drivers put the image's `pyglacier` first themselves.
- `--contrib DIR` puts a newer glacier-contrib checkout first too (default: the tree's `external/glacier-contrib`, after `tools/glacier fetch`); `--fno DIR` does the same for a glacier-ml-fno checkout (in the glacier-ml-fno image).
- `campaign.env` records the overlay with the image's build (`IMAGE_BUILD ... + overlay ...`, `INFO_OVERLAY`), so a campaign stops when its overlay changes, as for a new image. The files' `glacier_version` is the overlay's.
- Whether a patch release's overlay is enough: `packaging/macos/check_python_only.sh --image vX.Y.0 vX.Y.Z`. New conda or pip packages, or changes to the image's own scripts, need new images.
- `tools/slurm_prod_array.sh` does not yet wrap its jobs in an overlay.

An image before 1.3 has no `GLACIER_CORE_DIR`: there, put your checkout's `python/` first on `PYTHONPATH` yourself and copy the image's `pyjetscape_core*.so` into it.

Changes to C++ need the [source build](https://glacier-hic.github.io/glacier/install/source/index.md).

## 7. The analyses (glacier-analysis), and analysis without a GPU

Without `--gpus` (Docker) or `--nv` (Apptainer) the image is an analysis environment: it has the analysis packages (not the `-slim` tags) and the readers, the `pyglacier` package. It also runs stage 2 (hadronization) on CPU-only nodes, unchanged.

**The analyses** (RAA, the jet wake, Z+jet, bulk and flow, O+O, Pb+Pb, the ROOT readers, the Rivet analyses) are in [glacier-analysis](https://github.com/glacier-hic/glacier-analysis). Clone it once on the host into the directory you mount at `/work`, so that its scripts and notebooks are at `/work/glacier-analysis`, editable on the host, and their results land in your clone:

```bash
git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis   # once; update: git -C work/glacier-analysis pull
```

Then run its scripts from the clone, with the production files mounted next to it (here `./prod`, read-only at `/data`):

```bash
# the jet and wake observables of a production directory -> work/glacier-analysis/wake_hadrons.h5
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v "$PWD/prod:/data:ro" \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126 \
  python analysis/wake_hadrons.py /data/out -o wake_hadrons.h5

# check the environment and open every file of a production directory
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v "$PWD/prod:/data:ro" \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126 \
  python env/check_env.py /data/out --no-render

# a shell in the clone, for several steps
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -v "$PWD/prod:/data:ro" \
  -w /work/glacier-analysis ghcr.io/glacier-hic/glacier-prod:cu126 bash
```

The image's `pyglacier` points the analyses at the image's drivers, so the scripts that make their own input files (`AuAu-RHIC/run_validation.sh`, the `make_data.sh` scripts, `OO-RHIC/oo_bias.py`, ...) run the image's drivers: give those `--gpus all`. glacier-analysis needs GLACIER's readers: any GLACIER image.

**A script of yours** runs the same way, from `/work`:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/work:/work" -w /work \
  ghcr.io/glacier-hic/glacier-prod:cu126 python my_analysis.py /work/data
```

It builds on the readers' building blocks: [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md). pelicanfs reads `osdf://` paths in place; public namespaces need no token, a protected one takes `-e BEARER_TOKEN_FILE=/work/token`. Notebooks to start from:

| notebook                                                              | where                       | reads                                                      |
| --------------------------------------------------------------------- | --------------------------- | ---------------------------------------------------------- |
| `pythonic/oo_analysis.ipynb`                                          | the `glacier-examples` copy | the O+O hadron files, streamed from the OSDF               |
| `pythonic/oo_workflow.ipynb` (sections 4–6)                           | the `glacier-examples` copy | the hadron files of your own run                           |
| `examples/analysis/jet_wake.ipynb`                                    | the `glacier-examples` copy | a pair file and its hadron files                           |
| `analysis/tutorials/hadron_distributions.ipynb`, `jet_fastjet*.ipynb` | your glacier-analysis clone | a production directory                                     |
| `analysis/wake_hadrons.ipynb`, `analysis/wake_observables.ipynb`      | your glacier-analysis clone | the outputs of `wake_hadrons.py` and `wake_observables.py` |

How to read the files: [Analyse](https://glacier-hic.github.io/glacier/analysis/index.md). The image also has what the decays when reading and the [HepMC3 converter](https://glacier-hic.github.io/glacier/rivet/hepmc/index.md) need: the compiled decayer, Pythia's Python module and `pyhepmc`.

## 8. Jupyter

`glacier-jupyter [DIR]` starts JupyterLab on port 8888 with `DIR` (default `/work`) as its root and prints the URL with its access token.

```bash
docker run --rm -it --gpus all --user "$(id -u):$(id -g)" -p 8888:8888 \
  -v "$PWD/work:/work" ghcr.io/glacier-hic/glacier-prod:cu126 glacier-jupyter
```

Open the `http://127.0.0.1:8888/lab?token=...` line it prints. Notebooks run with the image's Python ("Python 3 (ipykernel)"), and simulations in a notebook use the GPU as scripts do. Stop it with Ctrl-C twice.

- **Another port:** `-p 8890:8888`, then open `127.0.0.1:8890`.
- **On a remote GPU server:** start it there as above, then on your laptop run `ssh -N -L 8888:localhost:8888 user@server` and open the URL locally.
- **Keep Jupyter's settings and history:** `$HOME` is a temporary directory with `--user`; add `-e HOME=/work/.home`.
- **Analysis only:** the same command without `--gpus all`.
- **The analyses' notebooks:** with glacier-analysis cloned into `work/` ([§7](#7-the-analyses-glacier-analysis-and-analysis-without-a-gpu)), they are under `glacier-analysis/` in Jupyter's file browser.

## 9. HPC clusters with Apptainer

Apptainer runs the same image as you, with your home directory mounted and the host's network. It differs from Docker in three ways: `--nv` for the GPU, `--bind` for `/work`, and it starts in the current directory, not the image's start directory, so pass `--pwd` or full paths.

```bash
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126-<date>-<commit>
W=$SCRATCH/glacier-work; mkdir -p $W

# a production: stage 1 on the GPU, stage 2 (the hadrons) on the CPU
apptainer exec --nv --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir /work/out
apptainer exec --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-hadronize /work/out -j 4 --oversample 500 --n-frag 50

# a script of your own
apptainer exec --nv --pwd /work/examples/pythonic --bind $W:/work glacier_prod.sif \
  python oo_workflow.py --events 3 --outdir /work/out_oo

# the analyses: glacier-analysis cloned into $W, no GPU
git clone https://github.com/glacier-hic/glacier-analysis.git $W/glacier-analysis
apptainer exec --pwd /work/glacier-analysis --bind $W:/work glacier_prod.sif \
  python analysis/wake_hadrons.py /work/out -o wake_hadrons.h5

# a script of your own, no GPU
apptainer exec --pwd /work --bind $W:/work glacier_prod.sif python my_analysis.py
```

In a SLURM batch script these lines run as they are (after `#SBATCH --gpus=1` or your site's equivalent). Job arrays, several GPUs and the LBT table cache: [Clusters, GPUs and monitoring](https://glacier-hic.github.io/glacier/run/clusters/index.md).

- **Mixed clusters:** a `.sif` file holds one CPU architecture. Where the login nodes are x86 but the GPU nodes are ARM (GH200), pull with `apptainer pull --arch arm64`, or pull on a compute node.
- **Home directory:** Apptainer mounts it, but write outputs to `/work` on scratch, not to `~`.

**Jupyter on a compute node:**

```bash
salloc --gpus=1 --time=2:00:00                  # your site's options; you land on a node
apptainer exec --nv --bind $SCRATCH/glacier-work:/work glacier_prod.sif glacier-jupyter
```

In Apptainer, `glacier-jupyter` listens on 127.0.0.1 only, since the node is shared. Tunnel from your laptop through the login node to the compute node:

```bash
ssh -N -L 8888:localhost:8888 -J user@login.cluster user@<node>   # if nodes accept ssh
ssh -N -L 8888:<node>:8888 user@login.cluster                     # otherwise, with JUPYTER_IP=0.0.0.0
```

For the second form start Jupyter with `apptainer exec --env JUPYTER_IP=0.0.0.0 ...`; the token still protects it.

## 10. Image variants

Each CUDA tag comes in flavours, marked by a suffix; suffixes combine (`cu126-slim-gcs`).

| suffix  | what changes                                                            | for                                                                                       |
| ------- | ----------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| (none)  | the full image: productions, analysis packages, JupyterLab, the helpers | everything on this page                                                                   |
| `-slim` | no analysis packages and no Jupyter; 0.6 GB smaller                     | production runs only                                                                      |
| `-viz`  | adds pyvista/vtk with off-screen rendering                              | [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/index.md) |
| `-gcs`  | adds Google Cloud Storage for Python (`gcsfs`, `google-cloud-storage`)  | reading and writing `gs://`                                                               |

Which variants are published at a given time is visible on [Docker Hub](https://hub.docker.com/r/ghcr.io/glacier-hic/glacier-prod/tags). Every image has Pelican/OSDF support (`pelicanfs` and the `pelican` command-line tool). The images contain neither ROOT nor PyTorch.

Images built before 2026-10-28 (the date is in the dated tag) lack the analysis packages, the helpers (`glacier-examples`, `glacier-jupyter`) and the preset `PYTHONPATH`; they only run the production scripts.

## 11. Troubleshooting

| symptom                                                                                                                                                 | cause and fix                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Permission denied` or `Read-only file system` when writing                                                                                             | writing into the image, or into `/work` itself where OUTDIR's parent must be writable: write to `/work/<something>`; with Docker use `--user` and a directory you own                                                              |
| outputs owned by root                                                                                                                                   | Docker without `--user "$(id -u):$(id -g)"`; fix once with `sudo chown -R $USER work/`                                                                                                                                             |
| `No CUDA device found ... falling back to CPU`                                                                                                          | no `--gpus all` / `--nv`, or the driver is older than the image's CUDA: check `nvidia-smi`; take `cu124` for R550 drivers                                                                                                          |
| `docker: could not select device driver "" with capabilities: [[gpu]]`                                                                                  | the NVIDIA Container Toolkit is not installed on the host                                                                                                                                                                          |
| `no kernel image is available for execution on the device`                                                                                              | the image has no code for this GPU (e.g. V100 with `cu130`): take `cu126` or `cu124`; discard files written by such a run                                                                                                          |
| `python: can't open file 'run_prod_jet.py'`                                                                                                             | Apptainer: add `--pwd /opt/glacier/production/prod_jet`, use the full path, or `glacier-prod jet-wake ...` (any folder)                                                                                                            |
| `glacier-examples: ... exists and is not empty`                                                                                                         | it never overwrites: give another directory                                                                                                                                                                                        |
| `JobDir: not found: .../music_input`                                                                                                                    | `JETSCAPE_BUILD` or `XSCAPE` set to something else; in the image leave them as they are                                                                                                                                            |
| `ModuleNotFoundError: awkward` (fastjet, Jupyter, ...)                                                                                                  | a `-slim` image, or an image built before 2026-10-28                                                                                                                                                                               |
| `ModuleNotFoundError: No module named 'pyglacier'` in a glacier-analysis script, or `AttributeError: module 'jetscape.hadrons_h5' has no attribute ...` | the image is older than the readers glacier-analysis needs: glacier-analysis's main runs on GLACIER (`pyglacier`), so take a GLACIER image; for a js-contrib v1.9 image check out glacier-analysis's tag `v1.9`                    |
| `can't open file '/work/glacier-analysis/...'`                                                                                                          | glacier-analysis is not cloned into the directory mounted at `/work`: `git clone https://github.com/glacier-hic/glacier-analysis.git work/glacier-analysis`                                                                        |
| Jupyter page does not load                                                                                                                              | Docker: `-p 8888:8888` missing; Apptainer: tunnel to the compute node, not the login node                                                                                                                                          |
| the GLACIER logo in a log shows as `<E2><95><B1>…` or boxes                                                                                             | a viewer in a locale that is not UTF-8 (`less` under `LANG=C`); a job whose locale is not UTF-8 writes an ASCII logo, and `GLACIER_BANNER=ascii` or `off` forces it (e.g. `-e GLACIER_BANNER=ascii`, `--env GLACIER_BANNER=ascii`) |
| Matter warnings `Second instance ... el_vector` for ISR partons                                                                                         | harmless: an ISR parton before t = 0 outside the light cone, where there is no medium                                                                                                                                              |

Full reference (helpers, environment variables, the image build): [`packaging/container/README_Container_Usage.md`](https://github.com/glacier-hic/glacier/blob/main/packaging/container/README_Container_Usage.md), [`packaging/container/BuildContainerProd.md`](https://github.com/glacier-hic/glacier/blob/main/packaging/container/BuildContainerProd.md).

## Next: run your first event

You ran one event above; [Your first event](https://glacier-hic.github.io/glacier/run/first-event/index.md) explains what it did, what the output files hold and where to go from there.
