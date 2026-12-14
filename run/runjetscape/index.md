# Without a driver: `runJetscape` and the XML

GLACIER's X-SCAPE also runs the classic JETSCAPE way: `runJetscape` on a user XML, which runs the task list as the XML writes it, with nothing set from a command line. That is the way to run and inspect one event of the chain, to test a module or an XML setting, or to use a setup the drivers do not cover. **It is not the way to make a production**: the drivers add what the XML alone cannot do (paired legs, background reuse, oversampling, seeds per event, the HDF5 files, stage 2; [the table below](#what-only-the-drivers-give)).

## 1. Running it

| Setup                | Command                                                                                                                                                                                                                                |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| source build         | `cd external/xscape/build_gpu && ./runJetscape ../config/jetscape_user_AuAu_2stage_MUSIC2_hadrons.xml`, or in a directory of its own: `external/xscape/examples/run_in_workdir.sh -d external/xscape/build_gpu -w RUN_DIR -u USER_XML` |
| production container | `/opt/X-SCAPE/examples/run_in_workdir.sh -d /opt/X-SCAPE/build_gpu -w /work/RUN_DIR -u USER_XML` (with `--gpus all` / `--nv`)                                                                                                          |
| Mac wheel            | `glacier-run -w RUN_DIR -u USER_XML` ([Mac: One XML](https://glacier-hic.github.io/glacier/install/mac/#one-xml-glacier-run))                                                                                                          |

`run_in_workdir.sh` (and `glacier-run`, which runs it) gives every run a directory of its own, so several run at once from one build, and stops before running when the user XML has a tag the main XML lacks or names an input file that is not there (`-f` runs anyway). `LBT_TABLE_CACHE=FILE` saves LBT's ~7 s of table parsing per job after the first.

## 2. Start from the right XML

- **X-SCAPE's [`config/jetscape_user_AuAu_2stage_MUSIC2_hadrons.xml`](https://github.com/glacier-hic/X-SCAPE/blob/glacier/config/jetscape_user_AuAu_2stage_MUSIC2_hadrons.xml)** is written for `runJetscape`: one 0–10 % Au+Au event at 200 GeV with a jet, the two hydro legs (MUSIC_1 the background, MUSIC_2 with the liquefier's droplets), iSS on the jet leg and Colorless hadronization, written as ASCII. Its physics settings are those of GLACIER's `AuAu_MCGlauber_MUSIC_0_10_jet.xml`, each explained in the file. One event takes ~15–22 s on a GB10 ([the X-SCAPE notes](https://github.com/glacier-hic/X-SCAPE/blob/glacier/docs/README_MUSIC4GPU.md#example-one-two-stage-auau-event-from-xml)).
- **GLACIER's `production/config/*.xml`** are written for the drivers: their writers are off and they have no hadronization blocks, since the drivers write HDF5 files and make the hadrons from them. `runJetscape` runs their chain but writes nothing to analyse. To use one, add a writer and, for hadrons, a `<SoftParticlization>` (iSS) and a `<JetHadronization>` block, as the X-SCAPE file has them.

## 3. What the drivers set, and you set in the XML

Each driver writes every job's XML itself (`<stem>.xml` next to its files) from the user XML and its options. Without a driver, the XML is all there is: set these yourself.

| What                   | Driver option                                                                                                            | In the XML                                                                                                                                                            |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| events                 | `--events`                                                                                                               | `<nEvents>`                                                                                                                                                           |
| seed                   | `--seed` (one per job, recorded)                                                                                         | `<Random><seed>` (0: drawn)                                                                                                                                           |
| background reuse       | `--reuse`, the pT̂ windows                                                                                                | `<setReuseHydro>`, `<nReuseHydro>`: **keep it off** with iSS in the job (on a reused event iSS is switched off with MUSIC_1, although MUSIC_2 runs again)             |
| one hard process       | the driver keeps the block it runs                                                                                       | `<Hard>` holds **one** block: the automatic task list runs every block present                                                                                        |
| pT̂ range and windows   | `--pthat-min`, `--pthat-max`, `--pthat-bins`                                                                             | `<PythiaGun><pTHatMin>`, `<pTHatMax>`, `<pTHatBins>`: **taken as written** (the drivers drop a template's windows and cuts unless given as options; X-SCAPE does not) |
| parton cuts, trigger   | `--parton-ymax`, `--parton-y-mode`, `--parton-ptmin`, `--trigger`, `--trigger-ymax`, `--lepton-ptmin`, `--lepton-etamax` | `<partonYMax>`, `<partonYMode>`, `<partonPtMin>`, `<trigger>`, `<triggerYMax>`, `<leptonPtMin>`, `<leptonEtaMax>`                                                     |
| extra hard scatterings | `--extra-hard`                                                                                                           | `<PythiaGun><extraHard><on>`                                                                                                                                          |
| the slim medium copy   | `--bulk-info slim` (default)                                                                                             | `<Hydro><MUSIC><slim_bulk_info>1`: set in GLACIER's jet and Z+jet XMLs since 1.2.0; X-SCAPE's default is 0 (the full copy, ~30 instead of ~13 GB for 3D Pb+Pb)        |
| MUSIC's late time step | `--late-dtau`                                                                                                            | `<late_delta_tau>`, `<late_tau_switch>` (0.05 from 3 fm/c in GLACIER's XMLs; 0 in X-SCAPE's main XML)                                                                 |
| the jet leg's hydro    | the driver switches MUSIC_2 in Python                                                                                    | a `MUSIC_2` block: `<dump_hydro_only>`, `<store_evolution>`, `<freeze_out_surface>`, `<skip_surface>`, `<restart_from>MUSIC_1`                                        |
| the liquefier's frame  | `--liquefier-frame`                                                                                                      | `<CausalLiquefier><frame>`                                                                                                                                            |
| parallel showers       | `--eloss-threads`                                                                                                        | `<Eloss><nThreads>` (changes the events: one setting per campaign)                                                                                                    |
| hadrons in the job     | `--hadrons-only`, or stage 2                                                                                             | `<SoftParticlization>` (iSS) with `<hydro_id>` (the leg it samples) and `<number_of_repeated_sampling>`; `<JetHadronization>`                                         |
| output                 | HDF5 files, always                                                                                                       | `<outputFilename>` and a writer: `<JetScapeWriterAscii>`, `<JetScapeWriterHepMC>`, `<JetScapeWriterFinalStateHadronsAscii>`, ...                                      |

No command line overrides anything: what the XML says runs. `<Hydro><MUSIC>` settings of the first block hold for every MUSIC instance; a block with `<name>` changes them for that one.

## What only the drivers give

| To get                                                                    | With `runJetscape`                                                                                  | With the drivers                                                                                                           |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| hadrons of **both legs**, jet leg minus background                        | one `<SoftParticlization>`, one `<hydro_id>`: one leg per run                                       | `bulk_jet` and `bulk_bg` per event ([Hadronization](https://glacier-hic.github.io/glacier/run/hadronization/index.md))     |
| several jets per background                                               | reuse must stay off (above)                                                                         | `--reuse N`, pT̂ windows sharing a background                                                                               |
| oversampling per leg, **correlated sampling** of the two legs             | one `number_of_repeated_sampling` for the run; the writers keep no boundary between samples or legs | `--oversample`, `--n-frag`, `--correlated` (common seeds for both legs), every sample apart in the hadron files            |
| explicit seeds per event and leg, redoing one event                       | `<Random><seed>` for the run                                                                        | a seed per job and leg, recorded; [replay](https://glacier-hic.github.io/glacier/run/auau-jet/#reproducing-a-job)          |
| the **HDF5 files** (pair, particlize, hadron files) with their provenance | none: ASCII, HepMC or ROOT writers                                                                  | always, with the job's XML, options, seeds and versions                                                                    |
| hadrons later on CPUs (stage 2), other hadronizations of the same partons | no C++ reader: the hadrons come from the job that ran the hydro                                     | `glacier-hadronize`, `glacier-rehadronize`                                                                                 |
| campaigns: many jobs, resuming, `campaign.env`, uploads, monitoring       | one job                                                                                             | `run_jobs.sh`, `launch_2gpu.sh`, SLURM, `jobmon` ([Clusters](https://glacier-hic.github.io/glacier/run/clusters/index.md)) |
| Python modules, the FNO hydro                                             | not loadable                                                                                        | `pyglacier`                                                                                                                |

## HepMC3 and Rivet

X-SCAPE's HepMC writer (`<JetScapeWriterHepMC> on`) writes every hadron as final (status 1, the module's status kept as the attribute `js_status`), holes on their own vertices (status 120), the cross section, the event weight and Ncoll, Npart. What it lacks for a full Rivet analysis:

- **no beam particles:** Rivet stops with `Could not identify beam particles` (`rivet --ignore-beams` runs anyway, without the beams' checks);
- **no decay history:** Pythia decays π⁰, η and Σ⁰ in the jet fragments without writing the decays, and iSS leaves them undecayed in the bulk, so the two parts of an event are at different decay levels and π⁰ or decay-photon analyses do not work;
- **one leg per event,** with every oversample in one event record: no jet minus background.

`glacier-to-hepmc3` on a production's hadron files writes all of it: the hadrons decayed to a chosen level with their decay vertices and mother links, the holes, the beams (`--beams`), the weights and one file per pT̂ window ([Rivet and HepMC3](https://glacier-hic.github.io/glacier/rivet/index.md)).

## Next steps

- [The run commands](https://glacier-hic.github.io/glacier/run/commands/index.md): the drivers, `run_jobs.sh`, stage 2.
- [Au+Au jets (two stages)](https://glacier-hic.github.io/glacier/run/auau-jet/index.md): the same chain as a production.
- [Hadronization: every way](https://glacier-hic.github.io/glacier/run/hadronization/index.md): the hadrons in the job or afterwards.
