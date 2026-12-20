# Hadronization: every way to make the hadrons

An event's hadrons come from two places, and each is made its own way:

- **the bulk**: iSS samples MUSIC's freeze-out surface (Cooper-Frye, with the viscous corrections), as often as wanted: oversamples of one surface are samples of one event;
- **the jets**: the final partons of the shower (Matter, LBT; the recoils, and the medium's holes with `pstat -1`) are fragmented by Pythia, through one of three jet hadronizations:

| jet hadronization                                               | what it does                                                                                                                          | where                                                            |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| **Colorless** (X-SCAPE `ColorlessHadronization`, `take_recoil`) | strings without the colour flow; the holes are hadronized separately and written as hadrons with `pstat -1`, to subtract              | the jet drivers in `prod_jet/`, `hadronize.py`                   |
| **iColored** (`iColoredHadronization`), *experimental*          | Lund strings along the partons' colour tags, with the beam remnants of 3dMCGlauber; open colour lines are closed (`--colour-closure`) | `run_prod_oo_isr.py` (default)                                   |
| **Hybrid** (`HybridHadronization`), *experimental*              | recombination, also with thermal partons from the surface, then strings                                                               | `run_prod_oo_isr.py --jet-hadronization hybrid`, in the job only |

iColored and Hybrid are experimental

Colorless is the jet hadronization of the productions in `prod_jet/` (Au+Au, Pb+Pb, Z+jet) and the reference. iColored, the O+O driver's default, and Hybrid are **experimental**: their settings and fixes are still changing, and their results are model studies, not vetted. This holds for every way of running them below: in the job, `glacier-rehadronize icolored`, and `replay` and `negative` of an iColored file.

Either can be made **in the GPU job** or **afterwards, from what the job stored**. What the job stored decides what can be made again later, so choose before the campaign: a decay can always be done later, an iSS sample only from a stored surface.

## What can be made again, from what

| the job stored                                  | bulk hadrons                                        | jet hadrons                                                                                          | made again with                                                                                                            |
| ----------------------------------------------- | --------------------------------------------------- | ---------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| **a particlize file**                           | new samples from the surfaces, any number, any time | Colorless, from its `partons/`                                                                       | `glacier-hadronize` ([below](#from-a-particlize-file-glacier-hadronize))                                                   |
| **a jet file with `partons/`**                  | fixed: the job keeps no surface                     | Colorless, other seeds and settings; iColored only where the partons carry colour tags (vacuum, O+O) | `glacier-rehadronize colorless`, `icolored`, `replay --check` ([below](#from-a-jet-file-glacier-rehadronize))              |
| **an O+O jet file with `hadronization_input/`** | fixed, or from the particlize file                  | iColored exactly as in the job                                                                       | `glacier-rehadronize replay`, `negative` ([below](#oo-the-jobs-own-icolored-again))                                        |
| **hadron files only**                           | fixed                                               | fixed                                                                                                | run the job again                                                                                                          |
| **only the pair file**                          | a study only, no viscous corrections                | from the particlize file, if kept                                                                    | [Hydro and hadrons](https://glacier-hic.github.io/glacier/analysis/hydro-hadrons/#6-hadrons-from-the-stored-hydro-history) |

### The run flags that store it

Decide before the campaign: what a job did not store cannot be made again. The jet drivers in `prod_jet/` store the partons next to every jet file they write, without a flag; O+O needs the flags:

| stored                                                                                                       | how                                                                                                                                                                                                                           | used by                                                 |
| ------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| **the particlize file** (surfaces, partons, initiators)                                                      | `run_prod_jet.py` with `--write-particlize both`; `run_prod_oo_isr.py` by default                                                                                                                                             | `glacier-hadronize`                                     |
| **`partons/`** in the jet file (the final partons, holes included)                                           | no flag needed wherever the job makes the hadrons: `run_prod_jet.py` in `--hadrons-only` mode (also Z+jet), and always `run_prod_jet_single.py`, `run_prod_vacuum.py`, `run_prod_wake_2d.py`; O+O only with `--store-partons` | `glacier-rehadronize` `colorless`, `icolored`, `replay` |
| **`hadronization_input/`** in the jet file (iColored's Pythia input: partons, beam remnants, colour partner) | O+O: `--store-hadronization-input`                                                                                                                                                                                            | `glacier-rehadronize` `replay`, `negative`              |

`run_prod_jet.py` without `--hadrons-only` writes no jet file: its partons go into the particlize file (`--write-particlize both`); without that, only the pair file is written, and its `shower/` group is not read by the rehadronization tools.

- **The particlize file:** `--particlize-only` writes it without the pair file (less disk); `run_prod_oo_isr.py --no-particlize` leaves it out.
- **O+O, to keep every option:** `--store-partons --store-hadronization-input` (`negative` needs both). The particlize file then gives the bulk again, `hadronization_input/` the job's jets, and `partons/` the jets through Colorless or iColored anew.
- **Hybrid** (`--jet-hadronization hybrid`) runs in the job only: it samples thermal partons on the surface, which is not kept, so its jets cannot be made again.
- **Only the pair file:** its history on the output grid has no viscous fields, so hadrons come only through a surface found in it.

The hadron files are the same whichever way made them: one file per tag (`<stem>_hadrons_bulk_jet.h5`, `_bulk_bg.h5`, `_jet_frag.h5`; [files](https://glacier-hic.github.io/glacier/analysis/files/index.md)), each at the decay level chosen where its hadrons were made (`--decay-level base|legacy`, default `base`; [Run](https://glacier-hic.github.io/glacier/run/index.md), the box at the top). With the same settings and seeds, in the job and afterwards give the same hadrons, bit for bit.

## Where the scripts are

The code is in pyglacier; `production/common/` holds the scripts, with the same options and names as before. The folders that use them link to them (until GLACIER 2.0), so the commands below also work from inside the folder:

| command                         | script in `production/common/` | makes                                                                                                    |
| ------------------------------- | ------------------------------ | -------------------------------------------------------------------------------------------------------- |
| `glacier-hadronize`             | `run_hadronize.py`             | a campaign's hadrons from its particlize files (or one file's), `-j P` at a time, skipping complete ones |
| `python -m pyglacier.hadronize` | `hadronize.py`                 | one particlize file's hadrons; its one-file modes (`--check`, ...)                                       |
| `glacier-rehadronize colorless` | `rehadronize_colorless.py`     | Colorless on a jet file's `partons/`                                                                     |
| `glacier-rehadronize icolored`  | `rehadronize_icolored.py`      | iColored (experimental) on a jet file's `partons/`                                                       |
| `glacier-rehadronize replay`    | `rehadronize_jets.py`          | the job's own jet hadronization again: iColored from `hadronization_input/`, Colorless from `partons/`   |
| `glacier-rehadronize negative`  | `negative_hadrons.py`          | O+O, iColored (experimental): the medium's holes as negative hadrons                                     |
|                                 | `add_initiators.py`            | copies the shower initiators into particlize files made before 2026-10                                   |

`prod_jet/` links `run_hadronize.py`, `hadronize.py` and `add_initiators.py`, `prod_isr/` the `rehadronize_*.py` scripts and `negative_hadrons.py`. The code is in the modules `pyglacier.run_hadronize`, `pyglacier.hadronize` and `pyglacier.rehadronize` (`colorless`, `icolored`, `replay`, `negative`).

- **The settings:** `production/config/hadronize.xml` (iSS, and Colorless's `<JetHadronization>`), the file the jobs use too; `--hadronize-xml` takes a copy with other settings. The collision energy for the strings comes from the job's XML the files store, so one `hadronize.xml` serves every system.
- **What they need:** pyglacier's compiled core and an X-SCAPE build with iSS and Pythia (default `$JETSCAPE_BUILD`, else `build_gpu`; `--build`): the [container](https://glacier-hic.github.io/glacier/install/container/index.md), the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) or a [source build](https://glacier-hic.github.io/glacier/install/source/index.md). No GPU. The analysis venv cannot hadronize (it reads, converts and analyses).
- **The commands** come with pyglacier (the Mac wheel, `pip install -e python`, and the images from GLACIER 1.1 on) and run from any directory. The scripts take the same arguments: `glacier-hadronize out ...` is `./run_hadronize.py out ...`, `glacier-rehadronize colorless F ...` is `python rehadronize_colorless.py F ...`.
- **Where the scripts run:** from their folder: Docker starts in `prod_jet/`; with Apptainer `--pwd /opt/glacier/production/prod_jet` (or `prod_isr`); on a Mac in your `~/glacier-work/production/prod_jet`. Each hadronization process takes one core and ~1.6 GB.

## From a particlize file: `glacier-hadronize`

The two-stage way ([Au+Au jets](https://glacier-hic.github.io/glacier/run/auau-jet/#3-stage-2-hadronization-on-cpus)). The particlize file holds both freeze-out surfaces, the final partons and the initiators: everything needed to make the event's hadrons exactly, as often as wanted, with any settings:

```bash
glacier-hadronize out -j 8 --oversample 500 --n-frag 50                    # bulk_jet, bulk_bg, jet_frag
glacier-hadronize out -j 8 --tags bulk_jet,bulk_bg --oversample 500        # the bulk only
glacier-hadronize out/S_particlize.h5 --tags jet_frag --n-frag 50          # one file, the jets only
glacier-hadronize out --dry-run --oversample 500                           # the plan only
python -m pyglacier.hadronize out/S_particlize.h5 --check                  # replay its jet_frag file
```

`glacier-hadronize` is `run_hadronize.py` (in `prod_jet/`: `./run_hadronize.py out -j 8 ...`, the same options and the same hadrons): it runs `hadronize.py`'s code on every complete particlize file, `-j P` at a time, skips files whose hadrons are complete, follows a running campaign with `--follow` and logs each file to `<stem>_hadronize.log`. The one-file modes (`--check`, `--diagnose-colored`, `--add-initiators`) are `hadronize.py`'s own: `python -m pyglacier.hadronize` or `python hadronize.py`. `--n-frag K` is the number of Colorless hadronizations of each event's partons (K samples of the jet, default 10). Its options (`--oversample`, `--oversample-bg`, `--n-frag`, `--correlated`, `--decay-level`, `--keep-bits-*`, `--eta-max`, `--charged`, `--no-x`, `--keep-primaries`) are listed [with stage 2](https://glacier-hic.github.io/glacier/run/auau-jet/#3-stage-2-hadronization-on-cpus).

**How iSS samples.** Since 2026-12 `hadronize.xml` sets `<correlated_sampling>1`: iSS addresses its random numbers by the cell, so the sampling runs on the job's threads and gives the same hadrons at any thread count. The distributions are those of the conventional sampling (one random stream in the order of the draws): over 400 Au+Au events every observable (yields, ⟨pT⟩, spectra, v₂{2}, v₃{2}, the multiplicity fluctuations) agreed within 0.3 %. The draws differ, so a campaign begun before 2026-12 continues with `--uncorrelated-sampling` (every driver that runs iSS has it). The hadron files record the mode (`iss_sampling`). `--correlated` is more: it also gives each event's jet leg its background's seeds, so the two legs are paired sample by sample (the files' `correlated_sampling`, which `HadronFileReader.jet_minus_background` reads for the paired error).

**Another hadronization of the same campaign, next to the first.** Every unit's seed derives from `--seed`, the file and the unit, so `--seed 7` gives other samples of the same events. Put them in a new directory with links to the particlize files, and to the hadron files you keep:

```bash
mkdir out_seed7
ln -s "$PWD"/out/*_particlize.h5 "$PWD"/out/*_hadrons_bulk_*.h5 out_seed7/
glacier-hadronize out_seed7 -j 8 --tags jet_frag --seed 7 --n-frag 50     # new jets, the same bulk
```

`HadronFileReader("out_seed7")` then reads the new jets with the old bulk. The same works for other settings: `--hadronize-xml` with a copy of `hadronize.xml` (other Pythia lines in `<JetHadronization><LinesToRead>`, `<pythia_decays>` off for the primary hadrons), `--decay-level legacy`, more `--oversample` for the bulk. In place, `--force --tags ...` replaces the files.

The jet files `hadronize.py` writes have no `partons/`

Their partons are in the particlize file, so `glacier-rehadronize` cannot read them and says so: make those jets again with `glacier-hadronize --tags jet_frag` as above, and check them with `python -m pyglacier.hadronize S_particlize.h5 --check`.

## From a jet file: `glacier-rehadronize`

Jobs that make their hadrons themselves keep no surface, but most keep the partons the jet hadronization was given (`partons/`, in the jet file). From those the jets can be made again without the production, with Colorless, or with iColored where the partons carry colour tags:

```bash
# the same partons, other fragmentations: 10 per event, seed 7
glacier-rehadronize colorless out/S_hadrons_jet_frag.h5 --out out_seed7/S_hadrons_jet_frag.h5 --seed 7 --n-frag 10
# with another hadronize.xml (Pythia lines, decays), or only |eta| < 1.5
glacier-rehadronize colorless F --out G --hadronize-xml my_hadronize.xml --eta-max 1.5
# the job's own settings and seeds: the job's jets again
glacier-rehadronize colorless F --out G --job
# a vacuum job's partons through iColored's colour flow: the hadronization's own effect
glacier-rehadronize icolored out/vacuum_jet_seed0001_hadrons_jet_frag.h5 --out G --colour-closure fake
# does this build reproduce the job's jets? (needs the job's Pythia version)
glacier-rehadronize replay F --check
```

- **Pairing with the job's bulk.** The new file keeps the job's `source_uuid` and the event → background map. Write it under the job's name in a new directory and link the job's bulk files there, and `HadronFileReader` pairs every new fragmentation with its event's bulk: `ln -s "$PWD"/out/*_hadrons_bulk_*.h5 out_seed7/`.
- **What it writes:** a jet file with `--n-frag` samples per event, the event record, initiators and partons of the source, `rehadronized_from` and `hadronization`; Colorless's hole hadrons with `pstat -1`. No positions unless `--job` (the reader warns about a campaign that mixes files with and without them).
- **iColored needs colour tags.** It builds its strings along the partons' colour tags. Vacuum jobs (`run_prod_vacuum.py`) and O+O jobs have them; the in-medium jet drivers (`run_prod_jet.py --hadrons-only`, `run_prod_jet_single.py`, `run_prod_wake_2d.py`, Z+jet) run LBT without colour tags, so most of their partons have none, iColored makes no strings, and the events come out empty: `icolored` warns about such a file. Use Colorless for those. Without beam remnants (`--beam-ends stored` takes an O+O job's real ones) every open colour line is closed by `--colour-closure`; the holes are not hadronized (`partons/` keeps them for a parton-level subtraction).
- A scratch directory `<out>_work` is left next to the output (`--workdir` puts it elsewhere).

## `replay` or `colorless` / `icolored`?

Both work on a jet file, without the production. They answer different questions:

- **`replay` repeats the job's own jet hadronization**, with the hadronizer, the settings and the seeds the file records. Unchanged, it gives the job's hadrons bit for bit (`--check`); from there it varies one thing at a time: other seeds (`--new-seeds`), other Lund settings (`--line`, iColored), decays off (`--decays off`, iColored), more fragmentations (`--n-frag`). The same event, hadronized as the job did it.
- **`colorless` and `icolored` hadronize the stored final partons anew**, with the hadronizer you name and the settings you give (`hadronize.xml` or `--hadronize-xml` for Colorless; the file's iColored block, the O+O XML or `--hadronization-xml` for iColored), seeded from `--seed`. They can use another hadronizer than the job's: the same partons through Colorless and through iColored show the hadronization's own effect at fixed energy loss.

|                                            | `replay`                                                                                                                               | `colorless` / `icolored`                                                                                                       |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| hadronizer                                 | the job's                                                                                                                              | the one you name                                                                                                               |
| input                                      | iColored: `hadronization_input/` (the partons, beam remnants and colour partner exactly as they went to Pythia); Colorless: `partons/` | `partons/` only: iColored closes the open colour lines anew (`--colour-closure`), beam remnants only with `--beam-ends stored` |
| settings and seeds                         | the job's, recorded in the file                                                                                                        | yours: an XML block, `--seed`, `--n-frag`, `--eta-max`                                                                         |
| `--check` (the job's hadrons, bit for bit) | yes                                                                                                                                    | no; `colorless --job` writes the job's hadrons again (what `replay --check` of a Colorless file compares)                      |
| needs                                      | iColored: `--store-hadronization-input`; Colorless: `partons/`                                                                         | `partons/`                                                                                                                     |

For a Colorless file `replay` is `colorless --job`: Colorless keeps no record of its Pythia input beyond `partons/`, so `--line` and `--decays` are refused there; other Colorless settings go through `colorless --hadronize-xml`.

## O+O: the job's own iColored again

`run_prod_oo_isr.py` hadronizes its jets in the job, with iColored (default) or Hybrid, both experimental (the box at the top). With `--store-hadronization-input` the jet file keeps what iColored handed to Pythia, per event: the final partons, the beam remnants and the colour-balancing parton. `replay` hadronizes exactly that again, with Pythia only (no 3dMCGlauber, no hydro):

**From any folder:**

```bash
glacier-run-jobs --driver isr 20 25 1 out --store-hadronization-input --store-partons
F=out/OO_isr_seed0001_hadrons_jet_frag.h5
glacier-rehadronize replay $F --check                                   # the stored seeds: the job's hadrons
glacier-rehadronize replay $F --new-seeds 7 --out F_seed7.h5            # another fragmentation
glacier-rehadronize replay $F --line "StringFlav:probStoUD = 0.25" --out F_s025.h5   # other Lund settings
glacier-rehadronize replay $F --decays off --out F_nodecay.h5           # the primary hadrons
glacier-rehadronize negative $F                                         # -> out/OO_isr_seed0001_hadrons_jet_neg.h5
glacier-rehadronize colorless $F --out F_colorless.h5                   # the same partons with Colorless
```

**In the production folder:**

```bash
cd production/prod_isr
./run_jobs.sh 20 25 1 out --store-hadronization-input --store-partons
F=out/OO_isr_seed0001_hadrons_jet_frag.h5
glacier-rehadronize replay $F --check                                   # the stored seeds: the job's hadrons
glacier-rehadronize replay $F --new-seeds 7 --out F_seed7.h5            # another fragmentation
glacier-rehadronize replay $F --line "StringFlav:probStoUD = 0.25" --out F_s025.h5   # other Lund settings
glacier-rehadronize replay $F --decays off --out F_nodecay.h5           # the primary hadrons
glacier-rehadronize negative $F                                         # -> out/OO_isr_seed0001_hadrons_jet_neg.h5
glacier-rehadronize colorless $F --out F_colorless.h5                   # the same partons with Colorless
```

- **`negative`** (needs `--store-partons` and `--store-hadronization-input`): iColored drops the holes and adds a colour partner for an open line; `negative` hadronizes the holes plus a copy of each partner in a separate string system and writes them with `pstat -1`, to subtract. Colorless writes its hole hadrons itself, so `negative` refuses Colorless files. Model results, not vetted.
- **The O+O bulk:** in the job with `--bulk-hadrons N`, or afterwards from the particlize file (written by default): `glacier-hadronize out -j 4 --tags bulk_bg --oversample 100`.
- **Hybrid** runs in the job only: it samples thermal partons on the surface, which is not kept. Its jets cannot be made again.

## Checking that a build reproduces a campaign

Every hadron file records its settings and seeds, so a few events show whether a build makes the same hadrons (for the same Pythia version, which the files record as `pythia_version`):

| file                                        | check                                                                                 | compares                                                      |
| ------------------------------------------- | ------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| a two-stage jet file                        | `python -m pyglacier.hadronize S_particlize.h5 --check`                               | pid, pstat, p and x of every fragmentation                    |
| a jet file made in the job, Colorless       | `glacier-rehadronize replay F --check` (or `python -m pyglacier.hadronize F --check`) | the same                                                      |
| an O+O jet file with `hadronization_input/` | `glacier-rehadronize replay F --check` (`--events 0:5` for a few)                     | pid, pstat and p, with the file's own selection and precision |

Exit code 1 on a difference; nothing is written.

## Next steps

- [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md): the production that stores the particlize files, and stage 2 on CPUs
- [Hadron files](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md): `HadronFileReader`, jet − background, the decay levels
- [Hydro and hadrons](https://glacier-hic.github.io/glacier/analysis/hydro-hadrons/index.md): the wake from the fluid to the hadrons
