# Your first event

Before a campaign, run one event through the whole chain and look at what comes out. This page does that twice: first one central Au+Au event at 200 GeV with a jet in the [one-stage chain](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md) (3D MC-Glauber, Pythia, 3+1D MUSIC on the GPU, MATTER + LBT with recoils and holes, Colorless and iSS: seconds on a GPU), then two Au+Au jet events with the production driver of the [two-stage production](https://glacier-hic.github.io/glacier/run/auau-jet/index.md), which adds the medium's response to the jet. You need the [production container](https://glacier-hic.github.io/glacier/install/container/index.md), the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) on a Mac, or a [source build](https://glacier-hic.github.io/glacier/install/source/index.md).

## 1. One Au+Au event (one stage)

`run_prod_jet_single.py` runs Au+Au collisions at 0–10 % with a jet in one MUSIC run per medium; with `config/AuAu_JS_tune_AA22_3d.xml` it has JETSCAPE's AA22 energy loss on the RHIC bulk tune, the settings of the [RAA validation](https://glacier-hic.github.io/glacier/analysis/auau-rhic/index.md). It hadronizes in the job and writes the jet's and the medium's hadrons to two hadron files. `glacier-prod jet` runs it from any folder, the same command in every setup (`jet` is the driver's name; all of them: [The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md)). The files go to `--outdir`, and `../config/X.xml` is the production's config folder. In a copy of the examples (`glacier-examples DEST`), `python run_prod_jet_single.py ...` in `DEST/production/prod_jet` is the same. Each block goes on to analyse the event with [glacier-analysis](https://github.com/glacier-hic/glacier-analysis)'s `analysis/tutorials/first_event.py`, from a clone of it (the analyses are not part of the image or the wheel).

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

The hadron files land in `./work/out_auau/`, next to the glacier-analysis clone. `--gpus all` gives the container the GPU and `--user` makes the files yours. Other CUDA versions (`cu130` for Blackwell and GH200, `cu124` for older drivers): [Production container](https://glacier-hic.github.io/glacier/install/container/index.md).

**Apptainer:**

```bash
apptainer pull glacier_prod.sif docker://ghcr.io/glacier-hic/glacier-prod:cu126
W=$SCRATCH/glacier-work; mkdir -p $W
git clone https://github.com/glacier-hic/glacier-analysis.git $W/glacier-analysis     # the analyses (once)
apptainer exec --bind $W:/work glacier_prod.sif glacier-examples /work   # drivers + XMLs -> $W/production (once)
apptainer exec --nv --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-prod jet --events 1 --seed 1 --user-xml /work/production/config/AuAu_JS_tune_AA22_3d.xml \
    --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir /work/out_auau
apptainer exec --pwd /work/glacier-analysis --bind $W:/work glacier_prod.sif \
  python analysis/tutorials/first_event.py /work/out_auau
```

Apptainer needs `--nv` for the GPU and `--pwd` for the working directory: it ignores the image's own and starts where you launched it. On a cluster run this on a GPU node (in a batch script, or after `salloc`).

**Mac:**

```bash
source ~/.venvs/glacier-1.2.0/bin/activate
glacier-examples ~/glacier-work
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-work/glacier-analysis
glacier-prod jet --events 1 --seed 1 --user-xml ~/glacier-work/production/config/AuAu_JS_tune_AA22_3d.xml --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
cd ~/glacier-work/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

The first line activates the environment of the [installation](https://glacier-hic.github.io/glacier/install/mac/index.md); `glacier-examples` copies the production drivers and their XMLs out of the wheel into `~/glacier-work/production` (once; it never overwrites), and the event runs from the XML in that copy; the clone is needed once. No comments in these lines: zsh, the Mac's shell, hands a pasted `# ...` on to the command ([pasting commands](https://glacier-hic.github.io/glacier/install/mac/#pasting-commands-into-the-terminal-zsh)). MUSIC runs on the Mac's GPU (Metal) without any setting. LBT needs its tables (`glacier-fetch-data lbt`, part of the [installation](https://glacier-hic.github.io/glacier/install/mac/index.md)).

**Source build:**

```bash
cd glacier
git clone https://github.com/glacier-hic/glacier-analysis.git ~/glacier-analysis
glacier-prod jet --events 1 --seed 1 --user-xml production/config/AuAu_JS_tune_AA22_3d.xml \
  --pthat-min 30 --pthat-max 40 --parton-ymax 1 --outdir ~/glacier-work/out_auau
source ~/glacier-analysis/env/use_tree.sh "$PWD"
cd ~/glacier-analysis && python analysis/tutorials/first_event.py ~/glacier-work/out_auau
```

In your built glacier checkout; the clone is needed once, and `use_tree.sh` points glacier-analysis at this checkout. In the environment it was built in, with the `pyglacier` package importable ([Source build](https://glacier-hic.github.io/glacier/install/source/index.md)); `glacier-prod` runs the checkout's driver. The driver finds the checkout it sits in and runs its build `external/xscape/build_gpu`, or the one `$JETSCAPE_BUILD` names (`--build DIR` overrides both).

Without a copy from glacier-examples

The installation alone is complete: the production drivers and their XMLs are inside it, and `glacier-examples` only makes a copy you can edit. Without it, name the XML in the installation, either by the driver's relative path or by its absolute one:

|              | relative, as from the driver's folder           | absolute                                                                                                                                                      |
| ------------ | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| container    | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | `/opt/glacier/production/config/AuAu_JS_tune_AA22_3d.xml`                                                                                                     |
| Mac wheel    | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | in the environment's `site-packages/pyglacier/_tree/production/config/`; `glacier-prod --list` shows where the drivers are, `config/` is beside their folders |
| source build | `--user-xml ../config/AuAu_JS_tune_AA22_3d.xml` | the checkout's `production/config/`                                                                                                                           |

`glacier-prod` takes a `../X` that does not exist from the current folder as relative to the driver's folder and says so (`../config/AuAu_JS_tune_AA22_3d.xml: not found here, the driver's: …`); a `../config/` next to your current folder would come first. These XMLs are read-only in the container and part of the installation on the Mac: read them, but change a setting in a copy. Either way the job writes the XML it ran next to its output.

The options used here (all of them: [Au+Au jets (one stage)](https://glacier-hic.github.io/glacier/run/auau-one-stage/#options)):

| option                                                    |                                                                                                                                                                                                                                                                                                                                                                                     |
| --------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--events 1`                                              | one jet event, one MUSIC event (`--reuse N` lets N jet events share a medium)                                                                                                                                                                                                                                                                                                       |
| `--seed 1`                                                | the framework seed; it also names the files (`single_jet_seed0001`) and is recorded in `seeds_used.tsv` in the output directory's parent                                                                                                                                                                                                                                            |
| `--user-xml …/production/config/AuAu_JS_tune_AA22_3d.xml` | the physics: the RHIC bulk tune and JETSCAPE's AA22 energy loss ([the settings](https://glacier-hic.github.io/glacier/run/auau-one-stage/#the-settings-configauau_js_tune_aa22_3dxml)), in your copy of the production (`glacier-examples`; a source build's `production/config/`), so you can read and change it. Inside a production folder `../config/X.xml` names the same XMLs |
| `--pthat-min 30 --pthat-max 40`                           | the p̂T window of Pythia's hard process                                                                                                                                                                                                                                                                                                                                              |
| `--parton-ymax 1`                                         | the hard process is regenerated until its leading parton is at                                                                                                                                                                                                                                                                                                                      |
| `--outdir DIR`                                            | the output directory; put it one level inside a directory of yours (`seeds_used.tsv` goes into its parent)                                                                                                                                                                                                                                                                          |

### What it prints and writes

Between the modules' own log lines (3dMCGlauber, MUSIC, iSS, Matter, LBT), the driver prints its plan, one line per event and a JSON summary. One event on the GB10 (container `cu130-v1.9`, 2026-12-08), 6 s for the event and 16 s in all:

```text
prod_single: 1 jet event(s), 1 hydro event(s) (reuse 1), seed 1, Au+Au 200 GeV, b in [0.0, 4.7] fm, PythiaGun pTHat 30.0-40.0 GeV, partons |y| < 1 (leading)
  ...
prod_single: event 1/1 done in 6.11 s (hydro 0), 2 showers, 156 final partons (63 holes), 195.0 particles/fragmentation, pTHat 30.3 GeV (window 0), 6836 bulk hadrons
prod_single: {"out": "/…/out_auau/single_jet_seed0001_hadrons_jet_frag.h5", "seed": 1, ...}
```

In `out_auau/`:

| file                                      | content                                                                                                                                                                                                         |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `single_jet_seed0001.xml`, `.json`        | the job's XML as run and the summary (settings, seeds, cross section of the p̂T window, timing)                                                                                                                  |
| `single_jet_seed0001_hadrons_jet_frag.h5` | the jet's hadrons from Colorless, recoils included; the hadrons of the medium's holes with `pstat` −1, to be subtracted; the event record (p̂T, the Glauber numbers, seeds) per unit, the partons with the holes |
| `single_jet_seed0001_hadrons_bulk_bg.h5`  | the medium's hadrons: iSS on MUSIC's freeze-out surface, full acceptance; the medium does not respond to the jet here                                                                                           |

`first_event.py` then prints (same event):

```text
HadronArray(9131 hadrons in 1 samples) | HadronArray(267 hadrons in 1 samples)
event 0: pT-hat 30.3 GeV, b 4.23 fm, N_part 284, N_coll 852
medium: dN_ch/deta at |eta| < 0.5 = 566.0 (one sample)
medium: <pT> of those = 0.578 GeV
jet hadrons, sample 0: 3 anti-kT R=0.4 jets above 5 GeV, leading pT 20.5 GeV, 19.7 GeV after subtracting the holes' hadrons (76 in the event) at eta 1.10
```

The hadron counts are after the decays applied when reading (the files are stored at the base decay level: π⁰, η, Σ⁰, K⁰ undecayed); the driver's 6836 bulk hadrons are the stored ones. Another GPU gives slightly different numbers.

### A look at the hadrons

The files are in the pyglacier.hadrons_h5 format of all productions. In the same environment (or the [analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md), which needs no X-SCAPE):

```python
import awkward as ak
import pyglacier as js

jet = js.HadronArray.from_h5("out_auau/single_jet_seed0001_hadrons_jet_frag.h5")
bulk = js.HadronArray.from_h5("out_auau/single_jet_seed0001_hadrons_bulk_bg.h5")
print(jet, "|", bulk)          # HadronArray(267 hadrons in 1 samples) | HadronArray(9131 hadrons in 1 samples)
print(jet.info["units"]["pthat"])                 # the event record: pT-hat, Glauber numbers, seeds
print((jet.pstat < 0).sum())                      # the holes' hadrons: count them with weight -1

b = bulk.to_awkward(by_unit=True)                 # events x samples x hadrons
ch = b[js.select(b, "charged")]
print(ak.mean(ak.num(ch[abs(ch.eta) < 0.5], axis=2)))   # dN_ch/deta at |eta| < 0.5
```

Every observable of the jet's hadrons counts the holes' hadrons negative: spectra with weight −1, jets clustered from the positive hadrons with the holes' hadrons in the cone subtracted ([Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/#jets-with-the-holes-subtracted)). The interface is described in [The Pythonic interface](https://glacier-hic.github.io/glacier/python/pythonic/index.md); readers for whole productions (several files, p̂T windows, errors) in [Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md).

Make it yours

From one event to a sample: more events per medium with `--reuse`, several p̂T windows with `--pthat-bins`, several fragmentations with `--n-frag`, campaigns through `run_jobs.sh`, and the whole RAA validation as one launcher in glacier-analysis: [Au+Au jets (one stage)](https://glacier-hic.github.io/glacier/run/auau-one-stage/#commands).

## 2. Two Au+Au jet events

Now the main production's driver, `run_prod_jet.py`: two 0–10 % Au+Au events at 200 GeV, each a background and a jet leg (two MUSIC runs), with the freeze-out surfaces and the partons stored for hadronization (`--write-particlize both`). Then stage 2 turns them into hadrons on the CPU. `glacier-prod jet-wake` and `glacier-hadronize` run from any folder; in a copy of the examples, `python run_prod_jet.py ...` and `python run_hadronize.py ...` in `prod_jet/` are the same.

**Docker:**

```bash
IMG=ghcr.io/glacier-hic/glacier-prod:cu126
mkdir -p prod
# stage 1
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir /work/out
# stage 2: no GPU
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/prod:/work" $IMG \
  glacier-hadronize /work/out -j 4 --oversample 500 --n-frag 50
```

**Apptainer:**

```bash
W=$SCRATCH/glacier-work; mkdir -p $W
# stage 1
apptainer exec --nv --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir /work/out
# stage 2: no GPU, no --nv
apptainer exec --pwd /work --bind $W:/work glacier_prod.sif \
  glacier-hadronize /work/out -j 4 --oversample 500 --n-frag 50
```

**Mac:**

```bash
# stage 1: about 40 s on an M3 Max
glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir ~/glacier-work/prod/out
# stage 2, on the CPU
glacier-hadronize ~/glacier-work/prod/out -j 4 --oversample 500 --n-frag 50
```

**Source build:**

```bash
glacier-prod jet-wake --events 2 --seed 1 --write-particlize both --outdir ~/glacier-work/prod/out
glacier-hadronize ~/glacier-work/prod/out -j 4 --oversample 500 --n-frag 50
```

Put the output one level inside your directory

Every job records its seed in `seeds_used.tsv` in the **parent** of its output directory. So write to `/work/out` (or `~/glacier-work/prod/out`), not to `/work` itself, whose parent is inside the read-only image.

With an explicit `--seed 1` the stem is `AuAu_0_10_jet_seed0001`. Stage 1 writes `AuAu_0_10_jet_seed0001.h5` (the hydro pair: the jet leg `arr` and the background `arr_bg`), `AuAu_0_10_jet_seed0001_particlize.h5` (both freeze-out surfaces and the final partons), the job's `.xml` and `.json`. Stage 2 writes next to the particlize file:

| file                         | hadrons                                                    |
| ---------------------------- | ---------------------------------------------------------- |
| `<stem>_hadrons_bulk_jet.h5` | iSS on the jet leg's surface: the bulk with the jet's wake |
| `<stem>_hadrons_bulk_bg.h5`  | iSS on the background's surface                            |
| `<stem>_hadrons_jet_frag.h5` | the jet partons, fragmented by Pythia                      |

The difference between the first two is the medium's response to the jet, at hadron level. Read the three together with HadronFileReader: [Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md).

**Analyse them** with the analyses of [glacier-analysis](https://github.com/glacier-hic/glacier-analysis), from your clone of it (where it goes in each setup: [Choose your setup](https://glacier-hic.github.io/glacier/install/index.md)). The jet and wake observables of the two events, in the clone:

```bash
python analysis/wake_hadrons.py OUTDIR -o wake_hadrons.h5     # OUTDIR: ~/glacier-work/prod/out on a Mac or a source build, ...
```

In the container, run it as in [Production container](https://glacier-hic.github.io/glacier/install/container/#7-the-analyses-glacier-analysis-and-analysis-without-a-gpu), with `./prod` mounted at `/data`: OUTDIR is then `/data/out`.

A first look at the hydro pair

`arr - arr_bg` is the jet's effect on the medium and nothing else: both legs start from the same initial condition and are bit-identical until the first droplet deposits. With h5py: `f["arr"][0] - f["arr_bg"][0]` for event 0 (after `import hdf5plugin`: the files are Blosc-compressed) (channels energy density, vx, vy, vz). More in [Hydro and hadrons together](https://glacier-hic.github.io/glacier/analysis/hydro-hadrons/index.md).

## Next steps

- [The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md): every command of a production, from one job to a campaign, its hadrons and its ROOT or HepMC3 files, with the pages that show them in depth.
- [Au+Au jets (one stage)](https://glacier-hic.github.io/glacier/run/auau-one-stage/index.md): from the first event to a sample, and the [RAA validation](https://glacier-hic.github.io/glacier/analysis/auau-rhic/index.md) at RHIC.
- [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md): from these two events to a campaign.
- [Notebooks](https://glacier-hic.github.io/glacier/analysis/notebooks/index.md): the analysis notebooks to run on these files.
- [Writing an analysis](https://glacier-hic.github.io/glacier/analysis/writing/index.md): your own analysis on the readers' building blocks.
