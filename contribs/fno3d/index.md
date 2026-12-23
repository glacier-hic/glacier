# 3+1D FNO hydro

[`PyFnoHydro3d`](https://github.com/glacier-hic/glacier-contrib/tree/glacier/contribs/PyFnoHydro3d) (glacier-contrib's `pyfnohydro3d`) runs a 3+1D Fourier neural operator (FNO) as the hydro of a GLACIER job. It works like MUSIC in the job: the 3D MC-Glauber strings go in, and out come the medium (the `bulk_info` that MATTER and LBT read) and the freeze-out surface that iSS samples. In between, the module deposits the strings up to τ = 0.5 fm/c and then predicts the whole evolution to τ = 11.6 fm/c in one forward pass on the GPU.

The models come from [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/), which trains them on GLACIER's MUSIC productions. Its site covers the models, the training, the evaluation and the trained runs. This page covers running one of them in a job.

What it is valid for

A model predicts the system it was trained on. The default run, `U800_s2`, was trained on **Au+Au 0–10 % at 200 GeV** (the production `AuAu_0_10_v1`: 3D MC-Glauber with the RHIC bulk tune, MUSIC with the hotQCD EoS); `MX400_s1` on 0–10 % and 30–40 %. A model **interpolates** between the centralities it was trained on but does **not extrapolate**: one 10 % class beyond the trained edge costs 1–4 % in dNch, two or more 9–18 % ([The runs](#the-runs-and-their-range)). Other systems or initial-state settings need a model trained on them. The viscous corrections the FNO does not predict are rebuilt from its evolution by default ([Viscous corrections](#viscous-corrections-the-default)); see [Limits](#limits).

## How it works

```mermaid
flowchart LR
    IS["3D MC-Glauber<br/>(strings)"] --> PE["NullPreDynamics"]
    PE --> F
    subgraph F["CustomModuleFnoHydro3d"]
        direction TB
        M["string stage: MUSIC<br/>InitialProfile 131, τ = 0.4 → 0.7 fm/c"] --> H["the frame at τ = 0.5 fm/c<br/>on the FNO grid"]
        H --> N["FNO: e, vx, vy, vz<br/>τ = 0.5 → 11.6 fm/c"]
    end
    F --> S["SurfaceFinder<br/>T_sw = 150 MeV"]
    S --> ISS["iSS<br/>(bulk hadrons)"]
    HP["PythiaGun"] --> J
    F -- "medium" --> J["MATTER + LBT"]
    J --> C["Colorless<br/>(jet hadrons)"]
```

Per event, `EvolveHydro()` of `FnoHydro3d`:

1. **The string stage.** With 3D MC-Glauber, the strings deposit their energy into the fluid as they decelerate, from τ = 0.4 fm/c on. MUSIC does this deposition itself (`InitialProfile 131`), so the module runs its own MUSIC with the settings of the model's training production, for 0.3 fm/c only. This MUSIC is not a task of the job: you don't add it to the XML, and the jets, iSS and the writers never see it.
1. **The hand-off.** It puts MUSIC's frame at τ = 0.5 fm/c on the FNO grid with the resampling the production writer used for the training files (`pyglacier.bulk_sources.event_array`). With the CPU string fill this input equals the training file's first frame bit for bit.
1. **The prediction.** The FNO predicts e, vx, vy and vz on the grid of the training production (64 × 64 × 32 cells in x, y and ηs, 112 frames, dτ = 0.1 fm/c). The module undoes the training's normalization and crops what the training cropped (glacierfno's `FnoPredictor`).
1. **The medium and its surface.** T, P and s come from the production's EoS (hotQCD, `EOS 91`). The evolution becomes the module's `bulk_info`, and X-SCAPE's SurfaceFinder builds the freeze-out surface at Tsw.

## What you need

- **The glacier-ml-fno container**, which has all of the below but the trained run ([In the container](#in-the-container)), **or a source build** of GLACIER with PyTorch and a GPU: the `js_fno` conda environment ([Source build](https://glacier-hic.github.io/glacier/install/source/index.md)), which has PyTorch, glacierfno and pelicanfs. GLACIER's own container has no PyTorch; the Mac wheel runs the FNO on MLX ([On a Mac](#on-a-mac-the-mac-wheel-from-13)).

- **glacier-contrib** at GLACIER's pin (`glacier.lock.toml`), installed into that environment. `tools/glacier fetch` checks it out in `external/glacier-contrib`, and the `js_fno` install scripts install it editable. For an existing environment:

  ```bash
  tools/glacier fetch
  pip install -e "external/glacier-contrib[fno]"
  ```

- **glacierfno**, the inference code of glacier-ml-fno, with glacier-ml-fno's 4D neuraloperator (PyPI's `neuraloperator` has no 4D models and does not work). The `js_fno` install scripts install both from glacier-ml-fno's release for this GLACIER (`glacier-v0.6.0`). For an existing environment (after pyglacier, which glacierfno requires):

  ```bash
  REF=glacier-v0.6.0; REPO=https://github.com/glacier-hic/glacier-ml-fno.git
  pip install "glacierfno[osdf] @ git+$REPO@$REF#subdirectory=python" \
              "neuraloperator @ git+$REPO@$REF#subdirectory=external/neuraloperator-4d-2.0.0"
  ```

  Without an installed glacierfno, `run_fno_live.py` takes it from a checkout of glacier-ml-fno at `~/Glacier/glacier-ml-fno` (`--glacier-ml-fno DIR` for another place); the 4D neuraloperator must still be installed.

- **A trained run.** The runs are public on the OSDF; reading needs no login. Of a run's checkpoints you need three files (1.2 GB); skip `last_model.pt` (3.6 GB). The default run is `U800_s2` ([The runs](#the-runs-and-their-range)):

  **js_osdf (GLACIER's tool):**

  ```bash
  RUN=U800_s2
  SRC=RHIC/models/AuAu_0_10_v1/larger_check/$RUN/checkpoints
  mkdir -p models/$RUN/checkpoints
  js_osdf download $SRC/config.yaml $SRC/normalizer.npz $SRC/best_model_state_dict.pt \
      --to models/$RUN/checkpoints
  ```

  GLACIER's [transfer tool](https://glacier-hic.github.io/glacier/run/osdf/#the-transfer-tool-js_osdfpy): no login for reading, checksums (CRC32C) and resumes, files already there are skipped. Its name per installation: `js_osdf` or `glacier-osdf` in the glacier-ml-fno image, `glacier-osdf` with the Mac wheel, `/opt/glacier/tools/remote_transfer/js_osdf.py` in GLACIER's image (or `glacier-utils` copies it out), and `tools/remote_transfer/js_osdf.py` in a glacier checkout.

  **pelicanfs (js_fno):**

  ```bash
  python - <<'EOF'
  import fsspec
  run = "U800_s2"
  src = f"osdf:///fno4hic/RHIC/models/AuAu_0_10_v1/larger_check/{run}/checkpoints"
  fs = fsspec.filesystem("osdf")
  for f in ("config.yaml", "normalizer.npz", "best_model_state_dict.pt"):
      fs.get(f"{src}/{f}", f"models/{run}/checkpoints/{f}")
  EOF
  ```

  **pelican (the image):**

  ```bash
  RUN=U800_s2
  SRC=osdf:///fno4hic/RHIC/models/AuAu_0_10_v1/larger_check/$RUN/checkpoints
  mkdir -p models/$RUN/checkpoints
  for f in config.yaml normalizer.npz best_model_state_dict.pt; do
      pelican object get $SRC/$f models/$RUN/checkpoints/
  done
  ```

  **curl (anywhere):**

  ```bash
  RUN=U800_s2
  SRC=https://osdf-director.osg-htc.org/fno4hic/RHIC/models/AuAu_0_10_v1/larger_check/$RUN/checkpoints
  mkdir -p models/$RUN/checkpoints
  for f in config.yaml normalizer.npz best_model_state_dict.pt; do
      curl -fL -o models/$RUN/checkpoints/$f $SRC/$f
  done
  ```

  Streaming the weights instead of downloading them is possible but not worth it: the model is read once per job.

### The runs and their range

| run                         | trained on                                                                         | use it for                                              |
| --------------------------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------- |
| **`U800_s2`** (the default) | Au+Au 0–10 %, 800 events; four-velocity target (ux, uy, τuη), vacuum velocity mask | 0–10 %                                                  |
| `U400_s2`                   | the same on 400 events                                                             | 0–10 % (the comparison with MUSIC below)                |
| `MX400_s1`                  | 0–10 % and 30–40 %, 400 + 400 events (in `models/AuAu_mixed_v1/`)                  | 10–40 %, by interpolation (at 0–10 % its v2 is 6 % low) |
| `U_s2`, `MV_s2`             | 0–10 %, 160 events (`MV_s2`: vz − tanh ηs target, the earlier default)             | earlier checks                                          |

All are in `osdf:///fno4hic/RHIC/models/<training set>/larger_check/<run>/checkpoints/`, with the MLX weights for the Mac. On glacier-ml-fno's 40 test events, `U800_s2` has the best fields; its hadrons agree with MUSIC's within 1–3 % (both with an ideal freeze-out), and the U runs differ from each other by the seed scatter (v2 ±2–3 %).

**Centrality.** A model learns the event sizes it was trained on, not a centrality label. Interpolation between trained centralities is safe: `MX400_s1` stays within about 1 % in dNch up to 50 %. Extrapolation is not: one 10 % class beyond the trained edge costs 1–4 %, two or more 9–18 % (`MX400_s1`: +9 % at 60–70 %); a single-centrality model puts out its training set's energy (`U800`, 0–10 %: 18 % too many charged hadrons at 30–40 %). The figures and the per-event energy scale that was tried are on glacier-ml-fno's [Choosing a model](https://glacier-hic.github.io/glacier-ml-fno/models/choosing/#centrality-interpolation-not-extrapolation).

## Run it

```bash
conda activate js_fno
P3D=<your glacier checkout>/external/glacier-contrib/contribs/PyFnoHydro3d
OMP_NUM_THREADS=5 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
python $P3D/example/run_fno_live.py \
    --run models/U800_s2 --events 5 --seed 7 --string-gpu --oversample 10 --out-dir fno_live
```

It writes `fno_live/AuAu_0_10_fno_live_U800_s2_best_seed7_hadrons_bulk_bg.h5`, a pyglacier hadron file (tag `bulk_bg`) that the [hadron readers](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md) read like a production's. Per event, `units/` holds the time of each stage and the GPU memory. The job's working directory is removed at the end, as in the production drivers (`--keep-workdir` keeps it).

| option                                     | default                         | what                                                                                                                                                                                                 |
| ------------------------------------------ | ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--run DIR`                                |                                 | the glacier-ml-fno run: the folder with `checkpoints/`                                                                                                                                               |
| `--checkpoint`                             | `best`                          | `best` or `last`                                                                                                                                                                                     |
| `--events N`                               | 5                               | events of the job                                                                                                                                                                                    |
| `--seed S`                                 | 1                               | the job's `<Random><seed>`                                                                                                                                                                           |
| `--iss-seed S`                             | 1                               | iSS's base seed (the productions' default)                                                                                                                                                           |
| `--oversample N`                           | 10                              | iSS samples per event                                                                                                                                                                                |
| `--uncorrelated-sampling`                  | off                             | iSS's conventional sampling instead of `hadronize.xml`'s correlated one ([how iSS samples](https://glacier-hic.github.io/glacier/run/hadronization/index.md)); the file records it as `iss_sampling` |
| `--viscous`, `--no-viscous`                | on                              | rebuild πμν and Π on the surface from the predicted evolution, so iSS applies δf ([below](#viscous-corrections-the-default)); `--no-viscous`: an ideal surface                                       |
| `--viscous-gpu`                            | off                             | the rebuild on the GPU (float, 1e-6 of the CPU's)                                                                                                                                                    |
| `--surface-gpu`                            | off                             | the SurfaceFinder's search on the GPU (float, the same cells)                                                                                                                                        |
| `--string-gpu`                             | off                             | the string deposition on the GPU (MUSIC's `string_source_gpu`); much faster, input within 2·10−5 of the CPU fill                                                                                     |
| `--user-xml FILE`                          | `config/AuAu_0_10_fno_live.xml` | the user XML                                                                                                                                                                                         |
| `--grid FILE`                              | `config/grid_AuAu_0_10_v1.yaml` | the training production's grid                                                                                                                                                                       |
| `--task-offset N`                          | 0                               | 1 reproduces the per-task seeds of `run_prod.py` ([below](#reproducing-a-training-event))                                                                                                            |
| `--out-dir`, `--workdir`, `--keep-workdir` | `fno_live`                      | where the output and the working directory go                                                                                                                                                        |

The `ParameterReader::getVal error: JSechoLevel` message that iSS prints is harmless.

### In the container

glacier-ml-fno's image is GLACIER's production image plus PyTorch, glacierfno and glacier-contrib, so it needs no source build: `glacier-fno-live` is `run_fno_live.py` with the same options, and `--jets` stands for the jet user XML ([With jets](#with-jets)). Download the run's three checkpoint files into `models/` as above (the image has `pelican` too), then, in that directory:

```bash
IMAGE=ghcr.io/glacier-hic/glacier-ml-fno:cu130-v0.5.0   # cu126-v0.5.0: A100, H100, GH200
RUN="docker run --rm --gpus all --ipc=host --user $(id -u):$(id -g) -v $PWD:/work
     -e OMP_NUM_THREADS=5 -e PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True $IMAGE"
$RUN glacier-fno-live --run models/U800_s2 --events 5 --seed 7 --string-gpu --oversample 10 \
    --out-dir fno_live
$RUN glacier-fno-live --run models/U800_s2 --jets --pthat 30 40 --events 5 --seed 7 --string-gpu \
    --out-dir fno_jet
```

The output lands in `fno_live/` and `fno_jet/` of the current directory (the container's `/work`). `cu130` is for Blackwell and the GB10, `cu126` for A100, H100 and GH200; Apptainer and the image's other commands are on glacier-ml-fno's [container page](https://glacier-hic.github.io/glacier-ml-fno/start/container/).

The 0.5.0 image is built on `glacier-prod:cu130-v1.3.0` (and `cu126-v1.3.0`), so it has GLACIER 1.3.0's glacier-contrib (`fb089ae`): the isothermal surface cells (iSS about 0.4 s per event) and the `…_hadrons_bulk_bg.h5` file that `HadronFileReader` pairs with the jet file. Checked on the GB10 for MV_s2 and U_s2: given the same hand-off, the FNO's prediction in the image is bit-identical to the source build's, and the cells and energy ratios are the same. (Image tags since 0.5.0 drop the `glacier-` prefix; the 0.4.0 image was `cu130-glacier-v0.4.0`.) The 0.5.0 image predates the viscous rebuild: its surfaces are ideal, as before; the rebuild needs a source build at glacier `main` or the next image.

### On a Mac (the Mac wheel, from 1.3)

The Mac wheel installs the FNO by default: glacierfno (0.6.0 with GLACIER 1.4.0, 0.5.0 with 1.3.0), whose `FnoPredictor` runs the network on MLX on Metal (no PyTorch: `backend='auto'` picks MLX on a Mac), and glacier-contrib's PyFnoHydro3d. The model's weights come as `best_model.safetensors`, converted once from the PyTorch checkpoint and checked against it (`glacierfno-export-mlx`); fetch one, then run glacier-contrib's driver from a clone at its release tag:

```bash
glacier-fetch-data fno U800_s2   # 1.2 GB into ~/Library/Caches/xscape/fno
git clone -b glacier-v1.4.0 https://github.com/glacier-hic/glacier-contrib.git ~/glacier-work/glacier-contrib
cd ~/glacier-work/glacier-contrib/contribs/PyFnoHydro3d/example
python run_fno_live.py --run ~/Library/Caches/xscape/fno/U800_s2 --events 2 --string-gpu --out-dir ~/glacier-work/fno_live
```

`glacier-fetch-data fno` alone lists the runs: `U800_s2` (the default), `U400_s2`, `MX400_s1`, `U_s2` and `MV_s2` with 1.4.0's glacierfno 0.6.0. The 1.3.0 wheel's glacierfno knows only `MV_s2` and `U_s2` by name (a newer run by its OSDF folder, `osdf:///fno4hic/RHIC/models/AuAu_0_10_v1/larger_check/U800_s2`), and its PyFnoHydro3d predates the viscous rebuild, so its surfaces are ideal.

In a **source build on a Mac** (`js_fno`, no wheel), `glacier-fetch-data` isn't there: glacierfno's own `glacierfno-fetch U800_s2 --cache-dir DIR` fetches the same MLX weights into `DIR/U800_s2`, and `run_fno_live.py` from `external/glacier-contrib` takes `--run DIR/U800_s2` (the viscous rebuild on by default).

MUSIC's string stage runs on Metal, the FNO on MLX, the load, the SurfaceFinder and iSS on the CPU: about 2.6 s per Au+Au event on an M3 Max with 5 OpenMP threads, 2.3 s with the SurfaceFinder's search on the GPU (`--surface-gpu`) (the FNO 1.0 s, the load 0.16 s, the SurfaceFinder 0.40 s or 0.17 s, iSS 0.5 s; 100 events, 2026-12-19). Checked against the GB10 on the same input (2026-12-18): the FNO to 3–4e-7 (MV_s2 and U_s2), the surfaces from the same evolutions identical, the hadrons within sampling noise. A Mac job makes other events than a Linux job from the same seed (3dMCGlauber's random numbers), so the comparison is stage by stage. `glacier-selftest` checks the FNO part of the environment.

## The user XML

[`config/AuAu_0_10_fno_live.xml`](https://github.com/glacier-hic/glacier-contrib/blob/glacier/contribs/PyFnoHydro3d/config/AuAu_0_10_fno_live.xml) is the training production's user XML with the hydro replaced. Its `<IS>` and `<Preequilibrium>` blocks are the production's, so the initial states are drawn as in training. The hydro block:

```xml
<Hydro>
  <CustomModuleFnoHydro3d>
    <run></run>                  <!-- the glacier-ml-fno run (run_fno_live.py: --run) -->
    <checkpoint>best</checkpoint>
    <grid></grid>                <!-- the training production's grid YAML -->
    <T_sw>0.15</T_sw>            <!-- switching temperature [GeV] -->
  </CustomModuleFnoHydro3d>
</Hydro>
```

There is no MUSIC block. The string stage's MUSIC settings are the training production's, copied unchanged into [`config/string_stage_AuAu_0_10_v1.xml`](https://github.com/glacier-hic/glacier-contrib/blob/glacier/contribs/PyFnoHydro3d/config/string_stage_AuAu_0_10_v1.xml). `prepare_job` puts them into the job's main XML, writes MUSIC's input file for the 0.3 fm/c and refuses a user XML that has its own `<Hydro><MUSIC>`. In your own driver, call `pyfnohydro3d.framework.register()` before the job's `Init()` and `prepare_job()` for the XMLs.

## With jets

Jets go in as in the other productions: MATTER and LBT read the module's `bulk_info`. [`config/AuAu_0_10_fno_live_jet.xml`](https://github.com/glacier-hic/glacier-contrib/blob/glacier/contribs/PyFnoHydro3d/config/AuAu_0_10_fno_live_jet.xml) is the user XML above plus `<Hard><PythiaGun>` and `<Eloss>` with MATTER + LBT, both taken from the one-leg Au+Au jet validation (`config/AuAu_JS_tune_AA22_3d.xml`, JETSCAPE's AA22 Type 3). It has no liquefier and no second hydro leg. With `<Eloss>` in the user XML, `run_fno_live.py` also hadronizes the final partons with Colorless, as `run_prod_jet_single.py` does, into a second file next to the bulk one:

```bash
OMP_NUM_THREADS=5 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
python $P3D/example/run_fno_live.py \
    --user-xml $P3D/config/AuAu_0_10_fno_live_jet.xml \
    --run models/U800_s2 --pthat 30 40 --events 5 --seed 7 --string-gpu --out-dir fno_jet
# -> fno_jet/AuAu_0_10_fno_live_jet_U800_s2_best_seed7_hadrons_bulk_bg.h5    (bulk_bg)
#    fno_jet/AuAu_0_10_fno_live_jet_U800_s2_best_seed7_hadrons_jet_frag.h5   (jet_frag)
```

The two files are named and paired as `run_prod_jet_single.py`'s, so `HadronFileReader("fno_jet")` reads the job as a `--hadrons-only` one (`hist` on `bulk_bg` and `jet_frag`, `background_event`).

| Option             | Default                                     | What it does                                                  |
| ------------------ | ------------------------------------------- | ------------------------------------------------------------- |
| `--pthat MIN MAX`  | the XML's (50–70)                           | PythiaGun's p̂T window [GeV]                                   |
| `--n-frag`         | 1                                           | Colorless passes per event                                    |
| `--hadronize-seed` | 1                                           | Colorless's base seed (per event and pass, with the job seed) |
| `--hadronize-xml`  | glacier's `production/config/hadronize.xml` | the `<JetHadronization>` block                                |

The jet file is a regular `jet_frag` hadron file (with the initiators and the final partons); its `bulk_bg` attribute names the bulk file of the same events.

In a test with `MV_s2` (2 events, p̂T 30–40 GeV), each event had about 180 final partons, 70 of them holes (recoils), and 220–300 jet hadrons per fragmentation. The same job with MATTER and LBT in vacuum (`in_vac 1`) gave 5–7 final partons and no holes, with the same bulk hadrons, so the energy loss reads the FNO's medium. Jet observables have not yet been compared with the same jets in MUSIC's medium.

## What the log shows

At `Init`, the module says what it runs:

```text
[Info] [PyFno3d] Initialize FnoHydro3d: the 3+1D FNO as the hydro (glacier-contrib PyFnoHydro3d ...)
[Info] [PyFno3d]   run:         .../models/MV_s2
[Info] [PyFno3d]   weights:     .../models/MV_s2/checkpoints/best_model_state_dict.pt (best checkpoint)
[Info] [PyFno3d]   model:       fno, normalization etau75_3d, vz target minus_tanh_eta
[Info] [PyFno3d]   glacierfno:  0.2.0, torch 2.11.0+cu130, device cuda:0
[Info] [PyFno3d]   grid:        x -12.2063 .. 12.2063 fm (64, dx 0.3875), y -12.2063 .. 12.2063 fm (64), eta_s -4.84375 .. 4.84375 (32, deta 0.3125)
[Info] [PyFno3d]                tau 0.5 .. 11.6 fm/c (112 frames, dtau 0.1): the FNO's input is the frame at 0.5 fm/c
[Info] [PyFno3d]   string stage: MUSIC InitialProfile 131, tau_0 0.424 fm/c, runs for 0.3 fm/c, string source on the GPU
[Info] [PyFno3d]   EoS:         91 (.../EOS/hotQCD/hrg_hotqcd_eos_SMASH_binary.dat)
[Info] [PyFno3d]   freeze-out:  T_sw 0.15 GeV, speed limit 0.9 in the local Bjorken frame, surface on
```

and per event:

```text
[Info] [PyFno3d] String stage done: MUSIC 0.400 .. 0.700 fm/c (0.48 s); the frame at 0.5 fm/c on the FNO grid
[Info] [PyFno3d] Predicting Hydro Evolution ... (112 frames to 11.6 fm/c)
[Info] [PyFno3d] Hydro evolution predicted in 4.82 s, GPU peak 10.1 GB; freeze-out surface at T = 0.15 GeV: 547119 cells (1.92 s)
```

The first event's prediction includes the warm-up of the GPU (1.6 s from the second event on). MUSIC's own messages in between report a native store of 2,400,000 cells: the four stored frames from 0.4 to 0.7 fm/c, 600,000 cells each.

## Time and GPU memory

Per event on the GB10 (NVIDIA Grace Blackwell), `MV_s2`, 5 OpenMP threads, GPU string fill, 10 iSS samples (2026-12-19, events 2–8 of 8; jet events, so the rest of the event, MATTER + LBT, Colorless and writing, adds 0.42 s):

| stage                                   | time                                                               |
| --------------------------------------- | ------------------------------------------------------------------ |
| string stage (MUSIC to 0.7 fm/c)        | 0.20–0.30 s (2.0–2.4 s with the CPU fill)                          |
| hand-off to the FNO grid                | 0.10 s                                                             |
| FNO prediction                          | 1.6 s                                                              |
| load: the medium's T, P, s from the EoS | 0.24 s (0.78 s before the compiled load)                           |
| SurfaceFinder                           | 0.54 s; 0.24 s with `--surface-gpu` (1.07 s before its fast reads) |
| iSS, 10 samples                         | 0.44 s                                                             |

The iSS time needs the isothermal surface cells of glacier-contrib's PyFnoHydro3d (from 2026-12-17). Before, the cells carried the energy density interpolated at the surface element, and iSS took about 1.6 s (see [Limits](#limits)).

The first event adds about 3 s for loading the model.

GPU memory for `MV_s2` (an FNO with 16 hidden channels and 32 × 32 × 16 × 16 modes), one event at a time:

|                | default allocator | `expandable_segments:True` |
| -------------- | ----------------- | -------------------------- |
| weights        | 1.45 GB           | 1.45 GB                    |
| peak allocated | 10.1 GB           | 10.1 GB                    |
| peak reserved  | 15.0 GB           | 11.4 GB                    |

MUSIC's string stage needs about 0.8 GB more. On a 24 GB card (RTX 3090, 4090) one job fits with `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` (about 13 GB in all); two jobs on one such card do not. Two events per forward pass (as `predict.py` does) take 18.7 GB allocated, 27.7 GB reserved; the job predicts one at a time. Training does not fit on a 24 GB card.

On an **RTX 3090** (24 GB; source build in `js_fno`, CUDA 12.9 and PyTorch 2.13 on driver R550, 5 OpenMP threads, GPU string fill, 10 iSS samples; 3 events, 2026-12-18): 10.1 GB allocated by the FNO, 11.75 GB in use on the card at the peak. Per event after the first:

| stage           | time                                                               |
| --------------- | ------------------------------------------------------------------ |
| string stage    | 0.4–0.5 s                                                          |
| hand-off        | 0.1 s                                                              |
| FNO prediction  | 1.0 s (4.2–4.6 s for the first event, with loading the model)      |
| load (T, P, s)  | 1.2 s (before the compiled load; not re-measured)                  |
| SurfaceFinder   | 2.1–2.2 s (before the SurfaceFinder's fast reads; not re-measured) |
| iSS, 10 samples | 0.7–0.8 s                                                          |

A machine with two such cards runs two jobs, one per card (`CUDA_VISIBLE_DEVICES`).

### Compared with MUSIC

Jet events (pTHat 30–40 GeV, MATTER + LBT) with 10 bulk samples each, one medium per jet event, 5 OpenMP threads per job, GPU string fill. MUSIC's route is `run_prod_jet_single.py` with `config/AuAu_JS_tune_AA22_3d.xml`, with MUSIC's freeze-out surface on the CPU (the default) or on the GPU (`--surface-gpu`); the FNO route is `run_fno_live.py` with the jet user XML and `MV_s2` (an ideal surface, before the viscous rebuild), with the SurfaceFinder's search on the CPU (the default) or on the GPU (`--surface-gpu`). The same seed gives the same hard scatterings. Measured on the GB10 on 2026-12-19 (means over events 2–8 of 8-event jobs; the machine was not otherwise idle, so treat differences below about 5 % as noise).

MUSIC's rates in these two tables are from before its step-kernel changes

Both tables were measured on 2026-12-19. MUSIC4GPU's step kernels of 2026-12-22 made MUSIC's route much faster: with four jobs it makes 1,535 events per hour by default and 1,765 with `--face-flux`, against the 1,300 of the table below, and is now level with the FNO route (1,630–1,750). One job alone takes 4.9 s per event by default and 4.4 s with `--face-flux` instead of 5.2 s in the same session. The re-measurement, with the FNO route's current default: [With MUSIC4GPU's December 2026 step kernels](#with-music4gpus-december-2026-step-kernels).

**One job alone, per event** (2026-12-19, MUSIC before its step-kernel changes):

| stage                   | MUSIC route                                     | MUSIC route, `--surface-gpu` | FNO route                              | FNO route, `--surface-gpu` |
| ----------------------- | ----------------------------------------------- | ---------------------------- | -------------------------------------- | -------------------------- |
| 3dMCGlauber + Pythia    | 0.02 s                                          | 0.02 s                       | (in the rest)                          | (in the rest)              |
| string deposition       | 0.11 s (inside MUSIC, to τ = 0.44 fm/c)         | 0.11 s                       | 0.26 s (string stage, to τ = 0.7 fm/c) | 0.27 s                     |
| hand-off                | –                                               | –                            | 0.10 s                                 | 0.10 s                     |
| hydro                   | 3.35 s (MUSIC4GPU, with its freeze-out surface) | 2.49 s                       | 1.60 s (FNO)                           | 1.60 s                     |
| medium for MATTER + LBT | 0.22 s (copy to the framework)                  | 0.21 s                       | 0.24 s (the load: EoS, copy)           | 0.25 s                     |
| freeze-out surface      | inside MUSIC: 1.06 s                            | inside MUSIC: 0.20 s         | 0.54 s (SurfaceFinder)                 | 0.24 s                     |
| MATTER + LBT            | 0.26 s                                          | 0.27 s                       | 0.42 s, with Colorless and writing     | 0.42 s                     |
| iSS, 10 samples         | 0.85 s                                          | 0.84 s                       | 0.44 s                                 | 0.46 s                     |
| Colorless + writing     | 0.07 s                                          | 0.06 s                       | (with MATTER + LBT)                    | (with MATTER + LBT)        |
| **per event**           | **4.88 s**                                      | **4.00 s**                   | **3.60 s**                             | **3.33 s**                 |

The hydro stage, from the strings to a medium for the jets and a surface for iSS, takes 3.68 s with MUSIC (2.81 s with `--surface-gpu`) and 2.74 s with the FNO (2.46 s). The FNO route needs the load and the SurfaceFinder after the prediction; MUSIC finds its freeze-out surface on the fly.

**Events per hour on one machine** (2026-12-19, MUSIC before its step-kernel changes): 4 jobs side by side, 5 threads each (all 20 cores, one GPU), 8 jet events per job:

|                                | MUSIC route                | MUSIC route, `--surface-gpu` | FNO route | FNO route, `--surface-gpu` |
| ------------------------------ | -------------------------- | ---------------------------- | --------- | -------------------------- |
| events per hour (steady state) | 1,323 and 1,290 (two sets) | 1,206 and 1,337 (two sets)   | 1,706     | 1,738                      |
| per job, per event             | 10.9–11.2 s                | 10.8–11.9 s                  | 8.4 s     | 8.3 s                      |
| GPU utilization (steady state) | 88–89 %                    | 84–92 %                      | 77 %      | 87 %                       |

Side by side, MUSIC's jobs share the GPU for their hydro, and its GPU surface makes no measurable difference: it shortens a job's events, but the GPU is already the shared resource. The FNO jobs need less GPU time, and the FNO route made about 30 % more events per hour than MUSIC's with the step kernels of that date; with those of 2026-12-22 the two routes are level ([below](#with-music4gpus-december-2026-step-kernels)). The FNO measurements are single runs, after the compiled load of 2026-12-19 (before it: 4.15 s per event alone, 1,519 events per hour, the GPU 74 % busy); differences below about 5 % are noise.

- **The compiled load** (PyFnoHydro3d through pyglacier's `store_fluid_cells_with_eos_3d`, on by default, the same output) took 0.78 → 0.24 s per event and made about 12 % more events per hour.
- **The SurfaceFinder's search on the GPU** (`--surface-gpu`, opt-in, float: the same cells) takes 0.3 s off an event alone, but side by side only ~2 %: the four jobs' predictions and string stages then keep the GPU 87 % busy. As for MUSIC: turn it on with one job per GPU, few CPU cores or on a Mac.

The FNO route is now close to GPU-bound on the GB10. A finer FNO grid makes it slower: the prediction, the load, the surface and iSS grow with the cell count, while MATTER + LBT's lookups do not. Against MUSIC on the CPU (no GPU), the FNO route is far faster.

#### With MUSIC4GPU's December 2026 step kernels

Re-measured on the GB10 on 2026-12-22, in one session, with MUSIC4GPU's two new step kernels ([GPU acceleration](https://glacier-hic.github.io/glacier/about/gpu/#less-work-per-step)): the viscous update as one kernel (on by default, the same output) and the KT fluxes once per face (`--face-flux`, opt-in). The same setting and seeds in every column; the seconds are means over events 2–8 of each job. The FNO route's default now includes the viscous rebuild on the CPU, which the table above did not have.

|                           | MUSIC, the build before | MUSIC, one viscous kernel (default) | MUSIC, `--face-flux` too | FNO (`MV_s2`), viscous rebuild on the CPU (default) | FNO, `--no-viscous` |
| ------------------------- | ----------------------- | ----------------------------------- | ------------------------ | --------------------------------------------------- | ------------------- |
| one job alone, per event  | 5.20 s                  | 4.89 s                              | 4.42 s                   | 3.93 s                                              | 3.54 s              |
| 4 jobs, events per hour   | 1,301                   | 1,535                               | 1,765                    | 1,628                                               | 1,746               |
| 4 jobs, per job and event | 11.1 s                  | 9.4 s                               | 8.2 s                    | 8.9 s                                               | 8.3 s               |
| 4 jobs, GPU utilization   | 90 %                    | 84 %                                | 88 %                     | 72 %                                                | 73 %                |

- **With four jobs sharing the GPU the two routes are now level**, within the ~5 % noise of these runs: MUSIC makes 6 % fewer events per hour than the FNO route by default and 8 % more with `--face-flux`.
- **One job alone, the FNO route is still faster**: 3.9 s per event against 4.9 s (4.4 s with `--face-flux`). A single job keeps the GPU only 32–44 % busy, so less GPU work helps it less.
- The build before reproduces the table above (1,301 against 1,290–1,337 events/h), and the FNO route without the viscous rebuild its 1,706–1,738 (1,746).

### On a Mac, with the viscous rebuild

The same comparison on an M3 Max (2026-12-20): MUSIC4GPU with its hydro on Metal, the FNO (`U400_s2`) on MLX with the viscous rebuild; jet events (pTHat 30–40 GeV) with **100** iSS samples, **2 jobs side by side** (5 threads each, 10 of the 16 cores), 50 events per job, the same events in every configuration. Seconds per event are a job's wall time (start-up included) over its events:

|                                                 | s/event  | events/h (2 jobs) |
| ----------------------------------------------- | -------- | ----------------- |
| MUSIC, `--string-gpu`                           | 5.48     | 1,314             |
| MUSIC, `--string-gpu --surface-gpu`             | 5.12     | 1,406             |
| FNO `--viscous` on the CPU, `--string-gpu`      | 4.95     | 1,452             |
| FNO, `--string-gpu --surface-gpu --viscous-gpu` | **3.96** | **1,818**         |

- **MUSIC's hydro on Metal** is 3.7 s of a 4.7 s event (stages from time-stamped logs); the FNO's prediction replaces it with 2.0–2.2 s with two jobs on the GPU (1.0–1.6 s alone).
- **The viscous rebuild** costs 0.62 s per event on the CPU (13 % of the event) and 0.11 s with `--viscous-gpu`; the SurfaceFinder's GPU search saves another 0.3 s.
- **The ratio is 1.1–1.3×**, smaller than on the GB10 because MUSIC4GPU's hydro is on the GPU too. The Mac slows over its first minutes under load, so the order of the runs matters: warm against warm, the FNO route with its CPU defaults makes 1.23× MUSIC's events.
- **Not a production throughput**: two jobs only. A common benchmark of every speed-up, single job and production, with a CPU-only MUSIC as reference, is still to come.

The same setting on the GB10 (2026-12-22: two jobs side by side, 5 threads each, 100 iSS samples, `U400_s2` on PyTorch, 16 events per job, means over events 2–16), with MUSIC4GPU's December 2026 step kernels, which are CUDA kernels:

| GB10, 2 jobs                                        | s/event | events/h (2 jobs) |
| --------------------------------------------------- | ------- | ----------------- |
| MUSIC, the build before, `--string-gpu`             | 6.98    | 1,031             |
| MUSIC, one viscous kernel (default), `--string-gpu` | 6.16    | 1,169             |
| MUSIC, `--face-flux` too                            | 5.71    | 1,261             |
| MUSIC, `--face-flux --surface-gpu`                  | 4.93    | 1,460             |
| FNO `--viscous` on the CPU, `--string-gpu`          | 5.72    | 1,260             |
| FNO, `--string-gpu --surface-gpu --viscous-gpu`     | 5.12    | 1,407             |

With the same code the M3 Max is the faster machine at two jobs (5.5 against 7.0 s per MUSIC event). Two jobs use half of the GB10's cores and keep its GPU 62–69 % busy; it reaches its rate with four or five. With the new kernels MUSIC on the GB10 is level with the FNO route in this setting too. On the M3 Max the two kernels were tried and give no gain (the Metal port of the fluxes once per face is slower), so the Mac's rows above stand.

The GPU options give the same hadrons and surface cells per event as the CPU. Details: glacier-analysis [`viscous_corr/`](https://github.com/glacier-hic/glacier-analysis/tree/main/validation/hydro_hist_vs_surface/viscous_corr), notebook section 8.6.

## Reproducing a training event

With the training production's seed, the job draws the same collisions as the production's file, provided `--task-offset 1`: `run_prod.py` creates its writer task before the job, which moves every module's seed by one task. Checked on test file 0001 of `AuAu_0_10_v1` (`--seed 657179486 --task-offset 1`, without `--string-gpu`): the FNO's input frame equals the file's first frame bit for bit in all 5 events, and an event predicted on its own gives the same hadrons as the file route. With `--string-gpu` the input differs by a median relative 7·10−7, at most 2·10−5.

## From evolution files

The same surface and hadronization also run on stored evolutions: a MUSIC production file, a prediction file of glacier-ml-fno's `predict.py`, or the FNO predicting live from each event's first stored frame:

```bash
python $P3D/example/hadronize_evolution.py AuAu_0_10_v1_test_0001.h5 AuAu_0_10_v1_test_0001_U800_s2_best.h5 \
    --oversample 100 --out-dir hadrons/
python $P3D/example/hadronize_evolution.py AuAu_0_10_v1_test_0001.h5 --fno-run models/U800_s2 --out-dir hadrons/
```

A MUSIC event and its prediction then go through the same SurfaceFinder, the same iSS settings and the same iSS seed, so their hadrons differ only through the predicted e and v. This is how the models are validated against MUSIC: for `MV_s2` on test file 0001, dNch/dη at |η| < 0.5 is 574 (MUSIC) and 586 (FNO), 1–2 % apart at every |η| up to 4; π+ ⟨pT⟩ 0.495 and 0.491 GeV; v2 within the sampling noise. The validation of all runs is in glacier-ml-fno. This route stays ideal unless `--viscous`: it compares evolutions.

## Viscous corrections (the default)

The FNO predicts e and the flow velocity, not the viscous stress, so its surface would have πμν = Π = 0 and iSS would sample without δf: against MUSIC's own surface the proton yield is then about 28 % low, ⟨pT⟩ 8–13 % high, v2 and v3 12 % and 30 % high. The live route therefore rebuilds both fields from the predicted evolution (since 2026-12-20; `--no-viscous` or the module's `<viscous>0` for an ideal surface): X-SCAPE's `HistoryViscous` integrates MUSIC's relaxation equations through the frames with MUSIC's η/s(T) and ζ/s(T), and sets the result on each surface cell. How it works and how well: [The physics, section 14](https://glacier-hic.github.io/glacier/about/physics/#14-hadrons-from-a-stored-hydro-history). On MUSIC's own evolution stored on the FNO grid it brings the hadrons to within about 1 % of iSS on MUSIC's surface in yields, ⟨pT⟩, v2 and v3.

```bash
python $P3D/example/run_fno_live.py --run models/U800_s2 --events 5 --string-gpu --out-dir fno_live            # viscous
python $P3D/example/run_fno_live.py --run models/U800_s2 --events 5 --string-gpu --no-viscous --out-dir fno_ideal
python $P3D/example/hadronize_evolution.py AuAu_0_10_v1_test_0001_U800_s2_best.h5 --viscous --out-dir hadrons/
```

### Against MUSIC, from the same strings

The whole FNO route against MUSIC's: normal jobs from the same 3D MC-Glauber strings with the same seeds (the same collisions and hard scatterings; the jets' p̂T equal event by event, the multiplicities correlated at 0.99). MUSIC with its own surface and its real πμν, Π (`run_prod_jet_single.py`); the FNO `U400_s2` with the rebuild. Au+Au 0–10 %, jets at p̂T 30–40 GeV (MATTER + LBT, Colorless × 10), 200 events, 100 iSS samples; M3 Max, 2026-12-20:

| FNO / MUSIC                      |                                       |
| -------------------------------- | ------------------------------------- |
| dNch/dη,                         | η                                     |
| dN/dy π, K, p                    | −0.4, −0.4, −0.5 % (± 0.1–0.2)        |
| ⟨pT⟩ π, K, p                     | −0.2, −0.3, −0.5 %                    |
| v2{2}, v3{2}                     | −2.7 ± 0.9 %, −3.3 ± 1.7 %            |
| dN/dη at η = 2, 3, 4             | 0.989, 0.982, 0.966                   |
| jet hadrons 1–4, 4–10, 10–40 GeV | 0.96 ± 0.02, 1.02 ± 0.04, 1.04 ± 0.10 |

- **Within a few percent.** The yields and ⟨pT⟩ agree within 0.5 %. The paired events make the errors small, so some of these offsets are significant; they are of the size of the model's seed scatter (v2 ±2–3 % between training seeds) and of the coarse grid (MUSIC's own history on the FNO grid with the rebuild: v2 −1.0 ± 0.5 %).
- **The vn deficit is at low pT:** below 0.6 GeV, where most hadrons are; above it v2(pT), v3(pT) agree within the errors. v4 is not resolved with 200 events.
- **Forward:** the FNO grid ends at |ηs| = 4.84 (MUSIC's at 6).
- **The jets** lose energy in the FNO's medium as in MUSIC's: their hadrons agree within the errors above 4 GeV, 4 ± 2 % fewer at 1–4 GeV.
- **Validation, not physics:** one model, one centrality. Details and figures: glacier-analysis [`viscous_corr/`](https://github.com/glacier-hic/glacier-analysis/tree/main/validation/hydro_hist_vs_surface/viscous_corr), notebook section 8.

### Settings

- **Transport parameters:** those of the evolution's production. A live job takes them from its `<Hydro><MUSIC>` (the training production's string stage, `config/string_stage_AuAu_0_10_v1.xml`); `hadronize_evolution.py` from the file's `prod_user_xml`, else that string stage, or `--viscous-xml FILE`. Only MUSIC's parametrization 3 is accepted.
- **Cost:** 0.4 s per event on the GB10's CPU (OpenMP), 0.09 s with `--viscous-gpu`; 0.62 s and 0.11 s on an M3 Max (about 0.5 M surface cells).
- **What the files record:** `surface_ideal` (false), `viscous` (JSON: method, parameters, where they came from) and per unit `seconds_viscous`, `viscous_gpu`. The smooth Cooper–Frye pass stays ideal.
- **On by default in the live route** (`run_fno_live.py`, the module, `prepare_job`), **off in `hadronize_evolution.py`**, which compares evolutions. Compare FNO and MUSIC with the same setting.

## Limits

- **Isothermal cells.** By default every surface cell carries the isotherm's e, P and T, as MUSIC writes its own freeze-out cells. X-SCAPE's SurfaceFinder interpolates e at a point of each surface element that is not exactly on the isotherm: 0.236–0.42 GeV/fm³ for esw = 0.243. iSS takes a cell's T from its e, so those cells were sampled hotter, and the yields came out 0.2–3 % high. It also recomputed its thermal integrals cell by cell (1.6 s instead of 0.46 s). `--no-isothermal` (and `<isothermal_surface>0`) keeps the interpolated values.
- **The viscous stress is rebuilt, not predicted.** The FNO predicts e and v only; the live route rebuilds πμν and Π from the predicted evolution ([Viscous corrections](#viscous-corrections-the-default)), which matches MUSIC's own surface within a few percent at 0–10 %. Without the rebuild (`--no-viscous`, `hadronize_evolution.py`) the surface is ideal; compare FNO and MUSIC with the same setting.
- **The grid edges.** The grid ends at |ηs| = 4.84, where MUSIC's ran to 6; matter that reaches the η edges leaves the grid. Hadrons at mid-rapidity come from |ηs| < 4.
- **The resolution is the training grid's.** The FNO predicts on its 64 × 64 × 32 grid (Δx = 0.39 fm). Predicting on a finer grid (`FnoPredictor(refine=...)`) or training more Fourier modes does not add finer structure: the v2 that MUSIC gains on a refined grid does not come back ([glacier-ml-fno: Super-resolution](https://glacier-hic.github.io/glacier-ml-fno/models/choosing/#super-resolution-a-finer-grid-adds-no-structure)).
- **The speed of light.** About 0.1 % of an FNO prediction's hot cells come out at or past c, near the η edges. They are capped at 0.9 in the local Bjorken frame; MUSIC cells are never changed by this.
- **No medium response.** The FNO has no jet source, so the jets' lost energy does not go back into the fluid (no liquefier, no second hydro leg). The medium is the one the model predicts from the initial state alone. Outside the training grid (τ > 11.6 fm/c, |x|, |y| > 12.2 fm, |ηs| > 4.84) MATTER and LBT see vacuum.
- **The system and the centrality.** Only what the model was trained on: Au+Au at 200 GeV, 0–10 % (`U800_s2`) or 0–40 % by interpolation (`MX400_s1`); no extrapolation in event size ([The runs](#the-runs-and-their-range)).

## Next steps

- [glacier-ml-fno](https://glacier-hic.github.io/glacier-ml-fno/): the models, their training and evaluation, and how to train your own.
- [2+1D FNO hydro](https://glacier-hic.github.io/glacier/contribs/fno/index.md): the 2+1D FNO, also live from a training session.
- [Writing modules in Python](https://glacier-hic.github.io/glacier/python/modules/index.md): the module interface `FnoHydro3d` is built on.
- [Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md): reading the hadron files.
