# Write the files

Store the hadrons of your own runs in the production's file format, and the writers behind the production files. Which file holds what is on [What a production writes](https://glacier-hic.github.io/glacier/analysis/files/index.md).

## Examples

### Hadrons of your own run

`HadronH5Writer` writes one unit per event; the files it makes are read with everything on [Analyse the files](https://glacier-hic.github.io/glacier/python/api/analyse/index.md). Give it an absolute path: `JobDir` changes the directory.

```python
import os
import pyglacier as js
from pyglacier.hadrons_h5 import HadronH5Writer
from pyglacier.records import initiator_rows

out = os.path.abspath("my_hadrons_jet_frag.h5")     # absolute: JobDir changes directory
with js.JobDir("out", "oo_workflow.xml") as job, \
     js.per_event(job.main_xml, job.user_xml, n_events=2) as driver, \
     HadronH5Writer(out, tag="jet_frag", n_samples=1, initiators=True) as w:
    had, mgr = driver.hadronization_manager, driver.energy_loss_manager
    n = 0
    for i in driver.events():
        w.append_unit(had.hadron_array().to_dict(), unit=n, event=i,
                      initiators=initiator_rows(mgr.initiator_array()),
                      seed=had.last_random_seed)
        n += 1
```

- **The bulk hadrons** of iSS go into a second writer with `tag="bulk_bg"` and `n_samples=` the number of oversamples: call `driver.soft_particlization.use_compact_output()` before the loop and append `driver.soft_particlization.hadron_array().to_dict()` per event. The complete version is `pythonic/oo_workflow.py` in the examples.
- **Extra keywords** of `append_unit` (`seed=`, `pthat=`, `n_cells=`, ...) are stored per unit, in the file's `units/` table.
- **Cheap events: `flush_every=N`.** By default every `append_unit` writes its unit at once and flushes the file, so a crashed job loses nothing. For events of a few ms (p+p in vacuum) those small writes cost more than the event. With `HadronH5Writer(..., flush_every=100)` the hadrons, the unit offsets, the `units/` table and the flush are written every 100 units, and the rest at `close()`. The file is the same; after a crash every unit up to the last commit reads back. `run_prod_oo_isr.py --flush-every` sets it (100 with `--vacuum`).

### What the productions write

The drivers use the other writers on this page themselves:

| file                        | written by                              | class                |
| --------------------------- | --------------------------------------- | -------------------- |
| `<stem>_particlize.h5`      | `run_prod_jet.py --write-particlize`    | `ParticlizeH5Writer` |
| `<stem>_hadrons_<tag>.h5`   | `hadronize.py` (per unit: `Hadronizer`) | `HadronH5Writer`     |
| `<stem>.h5`, the hydro pair | `run_prod_jet.py`                       | `PairH5Writer`       |

`SurfaceReplay` is a hydro module that hands a stored freeze-out surface to iSS inside a JETSCAPE run, so iSS samples it as it would the live hydro's. `liquefier_io` reads the jet's droplets out of the liquefier during a run.

## Reference

### `pyglacier.hadrons_h5.HadronH5Writer(path, *, tag, n_samples, attrs=None, compression=DEFAULT_COMPRESSION, force=True, keep_bits=None, initiators=False, eta_max=None, charged_only=False, positions=True, hadronization_input=False, partons=False, x_had='none', hadron_scatter=False, flush_every=1)`

Append units of samples of hadrons (see the module docstring).

`keep_bits` (default None: lossless) rounds `p` and `x` before they are written: an int for both, or a mapping such as `{"p": 12, "x": 8}`. The precision is recorded on each dataset (`hadron_precision`).

`initiators=True` (bulk_jet and jet_frag only) adds the `initiators/` group: every `append_unit` then takes that event's shower initiators, a (K, 11) array in `INITIATOR_COLUMNS` order (None: none).

`eta_max` (default None: all hadrons) keeps only hadrons with |eta| < eta_max (`pseudorapidity` of the stored, i.e. rounded, momenta); `charged_only` only the charged ones (|pid| in CHARGED); the samples stay, with fewer hadrons. `positions=False` writes no `x` (`x` given to `append_unit` is ignored). Recorded as the `eta_max`, `charged_only` and `positions` attributes (`hadron_selection`).

`hadronization_input=True` (jet_frag only) adds the `hadronization_input/` group: every `append_unit` then takes the event's Pythia input, a dict of pid, col, acol, p (K, 4) [E, px, py, pz] and mass (core.hadronization_input_numpy) or a (K, 8) array in `HADRONIZATION_INPUT_COLUMNS` order.

`partons=True` (jet_frag only) adds the `partons/` group: every `append_unit` then takes the event's final partons, a (K, 14) array in `PARTON_COLUMNS` order, so the jets can be hadronized again from this file alone (run_prod_jet.py --hadrons-only). `x_had` is recorded on the group: "none" for the partons' production points only.

`extra_frag` files (the extra hard scatterings) also take `scatterings` (the event's (S, 8) SCATTER_COLUMNS rows, group `scatterings/`) and `initiator_scatter` (each initiator's scattering, `initiators/scatter`) in `append_unit`, and with `hadron_scatter=True` each hadron's scattering (a `scatter` array in every sample, `hadrons/scatter`).

#### `append_unit(samples, initiators=None, hadronization_input=None, partons=None, scatterings=None, initiator_scatter=None, **unit_scalars)`

Append one unit. `samples` is a list of hadron dicts (one per sample, keys pid, pstat, p, x), or one dict with `sample_counts` (as soft_hadrons_numpy returns); `initiators` the event's (K, 11) initiator rows, for a writer made with `initiators=True`; `hadronization_input` the event's Pythia input, for a writer made with `hadronization_input=True`; `partons` the event's final partons, for a writer made with `partons=True`. Returns the unit index.

### `pyglacier.hadrons_h5.add_initiators(path, data, offsets, *, force=False)`

Add `initiators/` to an existing bulk_jet or jet_frag file: unit u gets the rows of event `units/event[u]` from `(data, offsets)` (as `pair_initiators` returns). An existing group is kept unless `force`. Returns False if it was kept.

### `pyglacier.hadrons_h5.particlize_initiators(path, nevents=None)`

`(data, offsets)` of a particlize file's `initiators/` (format version 2, or added with `add_initiators.py`), or None when the file or the group is missing. With `nevents` the file must hold that many events.

### `pyglacier.hadrons_h5.pair_initiators(path, nevents=None)`

`(data, offsets)` of a pair file's `shower/initiators`, or None when the file or the group is missing. With `nevents` the pair file must hold that many events.

### `pyglacier.hadrons_h5.z_record(leptons) -> dict`

The `Z_COLUMNS` of one event from its trigger leptons, a (2, 5) array pid, px, py, pz, E (`pyjetscape_core.pythia_gun_trigger`); NaN (pids 0) without a pair.

### `pyglacier.hadrons_h5.hadronization_input_rows(d)`

A Pythia input (dict of pid, col, acol, p, mass, or a (K, 8) array) -> (K, 8) float64 rows in `HADRONIZATION_INPUT_COLUMNS` order (exact: ids and colour tags are far below 2\*\*53).

### `pyglacier.hadrons_h5.hadronization_input_dict(rows)`

(K, 8) `hadronization_input/data` rows -> the dict core.hadronize_input takes.

### `pyglacier.particlize_h5.ParticlizeH5Writer(out_file_name='particlize.h5', *, legs=('jet', 'bg'), store_partons=True, bg_id='MUSIC_1', jet_id='MUSIC_2', compression=DEFAULT_COMPRESSION, music_input=None, T_fo=None, pair_file=None, extra_attrs=None, force=True, verbose=False, sink=None, extra_hard=False)`

Write each event's surfaces and final partons (see the module docstring).

Parameters:

- **`out_file_name`** (`str`, default: `'particlize.h5'` ) – Output path.
- **`legs`** (`iterable of {"jet", "bg"}`, default: `('jet', 'bg')` ) – Which legs' surfaces to store. Their MUSIC instances must build the surface (\<freeze_out_surface>1) and hand it over (skip_surface off, e.g. PairH5Writer(keep_surface=legs)).
- **`store_partons`** (`bool`, default: `True` ) – Write partons/ and initiators/ (both from the energy-loss manager).
- **`bg_id`** (`str`, default: `'MUSIC_1'` ) – Module ids of the two MUSIC instances.
- **`jet_id`** (`str`, default: `'MUSIC_1'` ) – Module ids of the two MUSIC instances.
- **`compression`** (`str or None`, default: `DEFAULT` ) – pyglacier.h5_compression spec for the surfaces (default Blosc-zstd: the charge and chemical-potential columns are zero here and cost almost nothing). Partons are gzip'ed (small).
- **`music_input`** (`str`, default: `None` ) – Text of the job's music_input (iSS reads its EoS id and flags from it). By default ./music_input is read at attach (the job's working directory).
- **`T_fo`** (`float`, default: `None` ) – MUSIC's freeze-out temperature, recorded.
- **`pair_file`** (`str`, default: `None` ) – The FNO4d pair file written alongside, recorded (basename).
- **`extra_attrs`** (`mapping`, default: `None` ) – More root attributes (run provenance), written verbatim.
- **`force`** (`bool`, default: `True` ) – Overwrite an existing file.
- **`sink`** (`callable`, default: `None` ) – No file: each event's record goes to sink(record) (see the module docstring).
- **`extra_hard`** (`bool`, default: `False` ) – The events have other hard scatterings (PythiaGun's ): store scatterings/ and initiators/scatter (Exec's scatterings and shower_scatter).

#### `attach(jetscape=None, *, bg=None, jet=None, manager=None)`

Find the MUSIC legs and the energy-loss manager; open the file.

Call after `JetScape.Init()` (and after `PairH5Writer.attach`, which sets the legs' `skip_surface` flags). A stored leg found with `skip_surface` on is switched off here, with a warning.

#### `Exec(i=None, *, bg_id=None, bg_key=None, scatterings=None, shower_scatter=None, **diag)`

Store this event. Returns its index.

`i` is the event's index in the pair file (default: the running count; the two must agree -- events skipped by the pair writer must be skipped here too). `bg_id` names the background: the first event that used it (the pair writer's `diag/bg_id`). A new value stores the background surface; a repeated one (an event reusing its background) only records the reference. Without a pair writer pass `bg_id=i`. Extra keywords go to `events/`. With `extra_hard`: `scatterings` the event's (S, 8) rows (SCATTER_COLUMNS) and `shower_scatter` the hard scattering of each shower (indexed by the shower index; extra_hard_info's parton_scatter).

#### `write_events(i, **scalars)`

Add per-event scalars after `Exec` (e.g. seeds, wall time).

#### `Finish(complete=None)`

Close the file. Idempotent.

### `pyglacier.particlize_h5.add_initiators_from_pair(path, pair=None, *, force=False)`

Copy the pair file's `shower/initiators` into the particlize file `path`, so it no longer needs the pair file. `pair` defaults to the file's `pair_file`, next to it.

Returns True if added, False if the file already had `initiators/` (kept unless `force`). Raises if the pair file is missing, holds no initiators, or has another number of events.

### `pyglacier.hadronizer`

python/pyglacier/hadronizer.py

Hadronizer -- the per-unit work of hadronizing a two-stage hydro event: iSS on a leg's freeze-out cells, ColorlessHadronization on the event's final partons, their seeds, and the hadron files (pyglacier.hadrons_h5). One code path for the two places it runs:

```text
production/prod_jet/hadronize.py      afterwards, from a particlize file
production/prod_jet/run_prod_jet.py --hadrons-only
                                             in the production job, from the particlize
                                             writer's memory sink
```

so the job's hadrons are, by construction, what hadronize.py makes of the same cells, partons and seeds (docs/Plans/PLAN_AuAu_hadrons_only.md).

```text
h = Hadronizer(core, iss=iss, colorless=colorless, base_seed=1, prod=production_key)
h.open("bulk_jet", path, n_samples=1, attrs=common, primary_path=ppath)
h.bulk("bulk_jet", e, cells, h.bulk_jet_seed(e, bg_unit), n_samples=1, event=e,
       initiators=ini)
h.fragments(e, partons, [h.seed("jet_frag", e, s) for s in range(n_frag)],
            initiators=ini)
h.extra_fragments(e, extra_partons, n_frag, initiators=extra_ini,
                  initiator_scatter=scat, scatterings=rows)   # extra hard scatterings
h.close(complete=True)
```

With extra hard scatterings (PythiaGun's , docs/Plans/PLAN_multi_hard.md) an event's final partons are split by their shower's scattering (`pyglacier.particlize_h5.split_by_scatter`): the trigger's go to `jet_frag` exactly as without extras (same partons, same seeds), the extras' to `extra_frag`, with seeds of their own tag: all together in one Colorless call (mode `groups`) or one call per scattering (`per_scattering`, each hadron's scattering kept).

iSS runs on given cells through `core.soft_sample_cells` (X-SCAPE's `SoftParticlization::SampleCells`): no framework event, so it also works inside a production process whose own event loop must not run again. The iSS and Colorless modules only need `Init()` (after the JETSCAPE instance's `Init` has read the XML).

#### `Hadronizer(core, *, iss=None, colorless=None, base_seed=1, prod=None, common_seeds=False)`

iSS on cells, Colorless on partons, into hadron files (see the module docstring).

Parameters:

- **`core`** (`module`) – pyglacier.pyjetscape_core.
- **`iss`** (`module objects or None`, default: `None` ) – Initialised iSS and ColorlessHadronization modules (core.create_module(...), .Init()), for the bulk and the jet tags.
- **`colorless`** (`module objects or None`, default: `None` ) – Initialised iSS and ColorlessHadronization modules (core.create_module(...), .Init()), for the bulk and the jet tags.
- **`base_seed`** (`int`, default: `1` ) – The base of every unit's seed (unit_seed).
- **`prod`** (`int or None`, default: `None` ) – The production file's seed key (uuid_key of its file_uuid); None: the legacy seeds.
- **`common_seeds`** (`bool`, default: `False` ) – bulk_jet of an event gets its background's bulk_bg seed (bulk_jet_seed; hadronize.py --common-seeds / --correlated).

##### `bulk_jet_seed(event, bg_unit)`

`bulk_jet`'s seed: its own, or with `common_seeds` its background's.

##### `open(tag, path, *, n_samples, attrs, primary_tag=None, primary_path=None, keep_primaries=0, **writer_kw)`

A writer for `tag` (and, with `primary_path`, for its undecayed hadrons, `primary_tag`: full precision, positions, no selection, the first `keep_primaries` samples; `KEEP_ALL_PRIMARIES` or more: all). `writer_kw` go to HadronH5Writer (keep_bits, eta_max, charged_only, positions, initiators, hadronization_input, partons).

##### `set_attrs(attrs)`

Add root attributes to every open file (e.g. what is known at the end of a job).

##### `close(complete=True)`

Close every writer (`complete` False leaves readable, incomplete files).

##### `sample(cells, seed, n_samples, *, keep_primaries=0)`

iSS on `cells` -> (hadrons, seed used, primaries or None); (None, seed, None) for no cells.

##### `bulk(tag, unit, cells, seed, n_samples, *, event, initiators=None, keep_primaries=0, **scalars)`

iSS on one surface into `tag`'s file (and its primary file) -> (hadrons or None, seed used).

##### `fragments(unit, partons, seeds, *, event=None, initiators=None, tag='jet_frag', **scalars)`

Colorless on `partons` once per seed into `tag` (default `jet_frag`; and the partons into its `partons/`, if the writer has one) -> the fragmentations.

##### `extra_seeds(unit, n_frag, scatters=None)`

The extras' Colorless seeds of one event: per fragmentation one (`scatters` None, mode groups), or per fragmentation a list, one per scattering in `scatters` (per_scattering).

##### `extra_fragments(unit, partons, n_frag, *, initiators, initiator_scatter, scatterings=None, mode='groups', event=None, **scalars)`

Colorless on the extras' final partons into `extra_frag`, `n_frag` times: all together (`mode` groups) or one call per scattering (per_scattering; every hadron then carries its `scatter`). `partons`/`initiators` are the extras' only (`pyglacier.particlize_h5.split_by_scatter`), `initiator_scatter` their scatterings, `scatterings` the event's SCATTER_COLUMNS rows -> the fragmentations.

#### `unit_seed(base, tag, unit, sample=0, prod=None)`

Independent, reproducible 31-bit seed per (base, production file, tag, unit, sample).

`prod` is the production file's key (`uuid_key` of its `file_uuid`); None gives the legacy seeds, the same for every production file.

#### `uuid_key(text)`

A `file_uuid` as the integer seed key (ValueError if it is not a UUID).

#### `samples_per_background(oversample, spec, uses, cap)`

iSS samples for one background -> (n, capped).

`spec` None: `oversample`; a number: that; 'auto' / 'per-pthat-bin': `oversample` x `uses`, the number of events using the background (in the file, or in one pTHat window), at most `cap`.

#### `iss_commit(xscape)`

The iSS checkout an X-SCAPE tree uses (best effort; '' if nothing can tell): git in the tree's external_packages/iSS, else the `external_packages/iSS <sha> ...` line of the tree's BUILD_INFO.txt (written by the production image and the Mac wheel).

#### `iss_decay_attrs(core, eos, xml_root, xscape=None)`

Hadron-file attributes saying which hadron list iSS sampled and how it decayed it.

#### `collision_ecm(job_xml)`

The collision energy sqrt(s_NN) [GeV] of a production job's XML (its text, as the files' `prod_user_xml`, or a parsed root): , else ; None without either (or without the XML).

#### `set_hadronization_ecm(root, ecm)`

Colorless's in a parsed hadronize.xml (`root`) set to `ecm`, the collision's energy, in place: a beam remnant that closes a string carries 1/6 of it, so one hadronize.xml serves every collision system. -> the value the file had (None if it had none). ValueError without .

#### `iss_sampling_mode(iss) -> str`

How an block samples: "correlated" (random numbers addressed by the cell: 1, hadronize.xml's default since 2026-12) or "conventional" (one random stream in the order of the draws: 0 or absent, X-SCAPE's default). The two give the same distributions; only correlated sampling uses a job's threads and gives the same hadrons at any thread count.

#### `set_uncorrelated_sampling(iss) -> None`

--uncorrelated-sampling: iSS's conventional sampling ( 0), the default before 2026-12; to continue a campaign begun with it.

#### `configure_hadronize_xml(root, *, xscape, seed, n_events, oversample, keep_primaries, correlated=False, correlated_block=None, uncorrelated=False)`

A parsed hadronize.xml (`root`) with a run's settings, in place: the event count, the seed, iSS's paths (absolute, into `xscape`'s external_packages/iSS, or into `xscape` itself for an installed tree, which keeps iSS_parameters.dat and iSS_tables in its data folder; its working directory ".", where the run's music_input is), the oversample count, and the correlated sampling (`correlated`: the legs paired, which needs it; `correlated_block` "DTAU,DX,DETA"; ValueError if malformed). `uncorrelated`: iSS's conventional sampling instead of hadronize.xml's correlated one (ValueError with `correlated`).

#### `set_base_level(root)`

A parsed hadronization XML at the base level, in place: BASE_LEVEL_LINES added to (lines already there are kept, none twice). `root` is the document or the element itself. The strong decays must still happen, so Pythia's decays must be on (\_decays_on), and Hybrid must hand its recombination hadrons to Pythia ( 1 where the block sets it). -> the lines added. ValueError without or with decays off.

#### `apply_decay_level(root, decay_level)`

set_base_level for "base"; nothing for "legacy" / None. -> the lines added.

#### `add_decay_level_option(parser, default='base', help=None)`

--decay-level legacy|base on a production driver's parser (dest decay_level).

#### `check_decay_level_args(prog, decay_level, *, charged=False, eta_max=None)`

A driver's guards for --decay-level base (sys.exit / a note on stderr): every hadron must be stored (no --charged: the neutral parents of charged daughters would be lost); with --eta-max, parents just outside the cut lose daughters that would fall inside.

#### `decay_level_attrs(tag, decay_level, decay_attrs=None)`

The decay-level attributes of a hadron file: none for "legacy" (the files as before), for "base" `decay_level` (and for the jet tags `may_decay_off`, the Pythia lines). A bulk file is at the base level only when iSS decayed the SMASH list (EOS 91; the UrQMD list of EOS 9 decays eta and Sigma0): ValueError otherwise.

#### `tag_attrs(tag, core, decay_attrs, *, common_seeds=False, correlated=False, decay_level='legacy', iss_sampling=None)`

The tag-specific attributes of a hadron file (the generator, decayed, and for the bulk tags the hadron list, its decays and how the two legs were sampled relative to each other; for jet_frag the Pythia version; with decay_level "base" the decay level, decay_level_attrs). `correlated_sampling` records the legs paired (--correlated); `iss_sampling` (iss_sampling_mode, when given) how iSS sampled, paired or not.

### The hadronization and the converters

The second stage and the converters of the productions: `hadronize.py` (in `production/common/`), the commands `glacier-to-root` and `glacier-to-hepmc3`, and `python -m pyglacier.root_out` for one hadron file (until 2.0 also the scripts `run_h5toROOT.py`, `hadrons_to_hepmc3.py` and `root_export/hadrons_to_root.py` in `prod_jet`, with the same options).

### `pyglacier.hadronize`

pyglacier.hadronize (until js-contrib v1.9 example/prod_AuAu_0_10_jet/hadronize.py, which stays as a thin script with the same options; run_hadronize.py runs that script per file)

Hadronize what run_prod_jet.py --write-particlize stored: iSS on each leg's freeze-out surface, X-SCAPE's ColorlessHadronization on the final partons (PLAN_particlize_h5.md). No GPU, no MUSIC: only the stored inputs, the iSS tables and Pythia.

```text
conda activate js_fno
python hadronize.py out/AuAu_0_10_jet_seed0001_particlize.h5           # all three tags
python hadronize.py P.h5 --tags bulk_jet,bulk_bg --oversample 200
python hadronize.py P.h5 --oversample 200 --oversample-bg auto   # reused bg: N x 200
python hadronize.py P.h5 --oversample 200 --oversample-bg per-pthat-bin
                                    # --pthat-bins file: M x 200, M jets per window per bg
python hadronize.py P.h5 --tags jet_frag --n-frag 50
python hadronize.py P.h5 --use-stored-seeds         # replay a --validate-inline job
python hadronize.py P.h5 --check        # re-make the jet_frag file's jets, compare
python hadronize.py S_hadrons_jet_frag.h5 --check   # a run_prod_jet.py --hadrons-only
                                    # job's jets, from its jet file's partons/
python hadronize.py P.h5 --diagnose-colored         # colour-flow diagnostic only
python hadronize.py P.h5 --skip-complete            # campaigns: only what is missing
python hadronize.py P.h5 --keep-bits-p 12 --keep-bits-x 8   # rounded p, x: 58% of the bytes
python hadronize.py P.h5 --eta-max 2        # only hadrons at |eta| < 2: ~60% of the bytes
python hadronize.py P.h5 --charged --no-x   # charged hadrons, no positions
python hadronize.py P.h5 --add-initiators           # older outputs: add initiators/ only
python hadronize.py P.h5 --keep-primaries 20  # + undecayed hadrons of 20 oversamples
```

Output, next to the input (or in --out-dir), one file per tag (pyglacier.hadrons_h5):

```text
<stem>_hadrons_bulk_jet.h5   iSS on surface/jet     bulk + wake        unit = event
<stem>_hadrons_bulk_bg.h5    iSS on surface/bg      bulk               unit = background
<stem>_hadrons_jet_frag.h5   Colorless on partons/  jet fragments      unit = event
<stem>_hadrons_extra_frag.h5 Colorless on the other hard scatterings' showers
                             (run_prod_jet.py --extra-hard)      unit = event
```

With extra hard scatterings the partons are split by their shower's scattering (initiators/scatter): jet_frag gets the trigger's, with the seeds it has without extras, extra_frag the extras' (--extra-hadronize: together or one call per scattering). A minimum-bias file (run_prod_jet.py --hard none) has no jet_frag.

and with --keep-primaries N, for SMASH later (pyglacier.hadrons_h5, PRIMARY_TAGS):

```text
<stem>_hadrons_bulk_jet_primary.h5   bulk_jet's first N oversamples, undecayed
<stem>_hadrons_bulk_bg_primary.h5    bulk_bg's first N oversamples, undecayed
```

A jet event is bulk_jet + jet_frag; its background is bulk_bg unit `events/bg_unit` of the particlize file (units/event in the bulk_bg file is the first event that used it). Oversamples of one event are samples of that event, not new events: average over them.

pTHat windows. A run_prod_jet.py --pthat-bins file is a --reuse K*M file (K windows, M jets per window per background) with events/pthat_bin; everything above applies unchanged, one background unit per K*M events. Only the background's oversampling can take the windows into account: --oversample-bg auto gives it K\*M x --oversample (right for averages over all windows), --oversample-bg per-pthat-bin M x --oversample (right for each window on its own).

Initiators. bulk_jet and jet_frag also get `initiators/`: each event's shower-initiating partons, from the particlize file's own `initiators/` (format version 2: the file is self-contained). For an older particlize file they come from the pair file's `shower/initiators` (its `pair_file`, looked up next to it); without either the outputs are written without them, with a warning. Jet-relative analyses (HadronFileReader's `info.initiators()`) then need only the particlize and hadron files, not the pair file with the hydro. --add-initiators adds the group to existing outputs without hadronizing again; `add_initiators.py` adds it to an old particlize file.

Seeds. Every unit gets its own seed, derived from (--seed, the production file, tag, unit, sample), and it is recorded in `units/seed`: any unit can be regenerated alone. The production file enters through the particlize file's `file_uuid`, so the files of a campaign (which all get the same --seed) draw independent random numbers; before, event 0 of every file got the same iSS and Pythia seeds, which --correlated turns into correlated events. --legacy-seeds reproduces files made with the old scheme (`seed_scheme` attribute: absent or "legacy"). --use-stored-seeds takes the seeds a --validate-inline job recorded instead (bulk_jet: iSS, jet_frag: Pythia, one fragmentation per event), so the result must equal that job's *inline*\*.h5 exactly. --common-seeds gives each event's bulk_jet the seed of its background (bulk_bg unit), so jet and background draw the same random numbers while their sampling stays aligned; identical surfaces then give identical hadrons (PLAN_iSS_optim.md, Part B). With iSS's conventional sampling that alignment is lost at the first hadron; --correlated (implies --common-seeds) switches iSS to random numbers addressed by the cell, so the legs keep giving the same hadrons wherever their surfaces agree. Sample k of an event's bulk_jet and sample k of its background then belong together: analyse jet - background paired.

Re-hadronizing the jets. The jets are hadronized here, from the particlize file's `partons/`, so a jet_frag file can always be made again: the same command (or the same --seed, --n-frag and hadronize.xml) gives the same hadrons, --seed / --n-frag other fragmentations (a fragmentation's seed does not depend on --n-frag), a copy of hadronize.xml with off the primary hadrons (with --tags jet_frag and --out-dir). --check [JET_FRAG] replays an existing jet_frag file (default: this particlize file's, in --out-dir): it takes the settings the file records (base_seed, seed_scheme, stored_seeds, n_samples, hadronize_xml, precision and selection), hadronizes its events again into a temporary file and compares pid, pstat, p and x of every fragmentation; exit 1 on a difference, nothing is written. It needs the Pythia version the file records (`pythia_version`; files before smash_ready do not record it). The input can also be the `<stem>_hadrons_jet_frag.h5` of a run_prod_jet.py --hadrons-only job (no particlize file): its `partons/` and `units/` stand in for the particlize file's, jet_frag only.

The per-unit work is pyglacier.hadronizer, which run_prod_jet.py --hadrons-only runs in the production job: the same code, settings and seeds. --seed-uuid UUID derives the seeds from that job's uuid (its hadron files' `source_uuid`) instead of the particlize file's, so a particlize run of the same seed reproduces a --hadrons-only job's hadrons exactly.

Precision. p and x are stored as full float32 by default. --keep-bits-p / --keep-bits-x round them to that many mantissa bits (max relative error 2\*\*-(bits+1)); the setting is recorded on the datasets (pyglacier.hadrons_h5.hadron_precision). Choose it once per campaign: --skip-complete keeps complete files whatever precision they have (with a warning), and HadronFileReader warns about a campaign of mixed precision.

Selection. What is stored can be cut down, in all three tags, while iSS and Pythia still sample everything, so every sample and every average inside the selection is unchanged:

```text
--eta-max X   only hadrons with |eta| < X (pyglacier.hadrons_h5.pseudorapidity of the
              stored momenta); X = 2 drops ~46% of a 0-10% Au+Au bulk sample (~40% of
              the bytes)
--charged     only charged hadrons (|pid| in pyglacier.hadrons_h5.CHARGED)
--no-x        no positions t, x, y, z (~40% of the bytes); readers give x as empty
              (N, 0) arrays
```

They are recorded as the files' `eta_max`, `charged_only` and `positions` attributes (pyglacier.hadrons_h5.hadron_selection). Like the precision, choose them once per campaign: --skip-complete warns about complete files with another selection, HadronFileReader about a campaign that mixes them. Observables that need every hadron (the total energy balance of jet - background, neutral hadrons, space-time) need files without them.

Decays and undecayed hadrons. iSS decays the resonances of either hadron list: EOS 9's UrQMD list as always, EOS 91's SMASH list with 1 (hadronize.xml; needs iSS from smash_ready on, core.ISS_DECAYS_SMASH_LIST), where the channels the pole masses close get Breit-Wigner masses for their unstable daughters; eta and Sigma0 stay stable, as in SMASH. The files record `hadron_list` (SMASH / UrQMD), `decayed` and `iss_decays`. --keep-primaries N also writes the hadrons as iSS sampled them, before any decay, for the first N oversamples of every unit: full precision, with positions and without --eta-max / --charged / --no-x, whatever those are for the decayed files (SMASH needs every hadron, its position and its mass). The decayed hadrons are the same with and without it.

Settings come from hadronize.xml (../config/hadronize.xml, the file --validate-inline and --hadrons-only also use); the iSS paths are made absolute and the job's own music_input -- stored in the particlize file -- is written to iSS's working directory, so iSS reads the same EoS id and flags as it would have in the job. Colorless's eCMforHadronization (a beam remnant that closes a string carries 1/6 of it) is the collision's energy, from the job XML the production file stores (prod_user_xml: , else ), so the one hadronize.xml serves every system; --check replays the recorded XML as it is. Empty surfaces (MUSIC stopped at the grid boundary) give a unit with zero samples, which drops out of every sample average.

#### `parse_args(argv=None, config_dir=None)`

#### `main(argv=None, config_dir=None)`

#### `background_samples(pf, oversample, spec, cap)`

-> ({background unit: iSS samples}, [units that hit the cap]).

`spec` None: `oversample`; a number: that; 'auto': `oversample` x the number of events in the file that use the background (`events/bg_unit`); 'per-pthat-bin' (run_prod_jet.py --pthat-bins files): `oversample` x the largest number of events that use it in one pTHat window (`events/pthat_bin`), i.e. --jets-per-bin. At most `cap`.

#### `production_key(pf)`

The production file's seed key: its particlize file's `file_uuid` as an integer.

#### `open_input(path)`

A particlize file, or a --hadrons-only jet file (JetFileInput).

### `pyglacier.h5_to_root`

pyglacier.h5_to_root -- the command `glacier-to-root` (also `python -m pyglacier.h5_to_root`; until js-contrib v1.9 example/prod_AuAu_0_10_jet/run_h5toROOT.py, which stays as a thin script with the same options until GLACIER 2.0)

Convert a hadronized campaign to ROOT: every production file's hadron files (hadronize.py / run_hadronize.py) and the event information of its particlize file go into one ROOT file, P at a time, and a campaign file adds what needs all files (the cross sections). The run_hadronize.py counterpart for the ROOT export (tools/root_export/README.md; the checks: tools/root_export/check_h5_vs_root.py).

```text
glacier-to-root out_had -j 4                       # RNTuple, next to the inputs
glacier-to-root out_had -j 4 --out-dir out_root --no-x --eta-max 1 --charged
glacier-to-root out_had -j 4 --format ttree        # for ROOT < 6.34
glacier-to-root out_had --dry-run                  # the plan only
```

INPUTS are directories (their `*_particlize.h5`), particlize or hadron files, or globs. run_prod_jet.py --hadrons-only jobs have no particlize file: their event record comes from the jet files' `units/` and attributes (`event_file`).

Per production file `<stem>`: `<stem>_hadrons.root` with

```text
bulk_jet, bulk_bg, jet_frag   one entry per sample (oversample): event, unit, sample,
                              bg_unit, pid[n], pstat[n], E/px/py/pz[n], t/x/y/z[n]
                              (pyglacier.root_out)
extra_frag                    the same for the fragments of the event's extra hard
                              scatterings (PythiaGun <extraHard>), when the production
                              file has them (docs/Plans/PLAN_multi_hard.md)
events                        one entry per event: the particlize file's event columns
                              (pthat_bin, pthat, event_weight, bg_unit, the partons'
                              pT and y, droplets, ...; with extras n_extra, extra_mu,
                              extra_E, extra_pt), this file's cross section of the
                              event's window (sigma_file_mb), the samples and seeds of
                              its units, and its shower initiators (ini_*[n_ini]); with
                              extras also the hard scatterings (scat_*[n_scat],
                              particlize_h5.SCATTER_COLUMNS, the trigger's first) and
                              the extras' initiators (xini_*[n_xini], with their
                              scattering xini_scatter)
windows                       one entry per pTHat window: bounds, this file's cross
                              section, acceptance and counts (--pthat-bins runs)
provenance                    TObjString, JSON: every attribute of the particlize and
                              hadron files (settings, seeds, XML, EoS, precision, cut,
                              sampling) and the converter's settings
```

and `<campaign>_campaign.root` (--campaign-file) with

```text
windows                       per pTHat window over all converted files: sigma_mb and
                              its error (HadronFileReader.pthat_bin_sigma), acceptance,
                              n_events (with jet-leg hadrons; n_events_produced: all
                              but those cut off, below)
                              and weight_mb = sigma_mb / n_events, the weight of one
                              event of that window in a cross-section-weighted sum
                              over windows
files                         one entry per production file, in HadronFileReader's
                              order: file_index, n_events, event_offset (global event =
                              event_offset + event), prod_seed, n_backgrounds
provenance                    TObjString, JSON: the files (stems, ROOT files, uuids), the
                              campaign's |eta| cut, precision and sampling, the settings
```

- **Only complete inputs.** A production file is converted once its particlize file and the hadron files of every --tags tag it has are complete; the others are reported and skipped. extra_frag belongs to the production files with extra hard scatterings (their `extra_hard` attribute), jet_frag to all but the minimum-bias ones (run_prod_jet.py --hard none: `extra_no_trigger`); the default tags add extra_frag when any input has it.
- **Restarting.** Outputs are written to `.part` and renamed when complete; existing outputs are kept (with a warning if they were made with other settings) unless --force. Re-running the same command finishes an interrupted pass.
- **Writer.** --writer auto (default) uses ROOT (PyROOT) for the hadron ntuples when it imports, uproot otherwise; the small tables are always written by uproot. See tools/root_export/README.md for sizes and speeds.
- **Events MUSIC cut off.** An event that MUSIC stopped at the edge of its grid (jet_hit_boundary, bg_hit_boundary) keeps its row in `events`, with no samples (n_samples_jet ... 0), like an event with an empty surface: its hadrons are not exported.
- **Memory.** ~80 B per hadron of the largest tag while it is converted: ~3.5 GB for a 15-event file at 400 oversamples.
- **Statistics.** Oversamples of one event, and the events of one background, are not independent: see tools/root_export/README.md.

#### `main(argv=None)`

#### `find_stems(inputs)`

-> sorted production-file stems (paths without `_particlize.h5`).

#### `convert_stem(stem, out, settings)`

Write `out` for one production file. -> summary dict.

#### `write_campaign(path, stems, outs, settings)`

Campaign-level tables over the converted production files.

### `pyglacier.root_out`

pyglacier.root_out (until js-contrib v1.9 example/prod_AuAu_0_10_jet/root_export/hadrons_to_root.py, which stays as a thin script with the same options until GLACIER 2.0; a whole campaign: glacier-to-root)

One hadron file of hadronize.py (`<stem>_hadrons_<tag>.h5`) -> a ROOT file, for analyses in ROOT. Prototype of the converter compared in bench_formats.py (tools/root_export/bench_formats.py, tools/root_export/README.md).

```text
python -m pyglacier.root_out RUN_hadrons_bulk_jet.h5 -o RUN_bulk_jet.root           # RNTuple
python -m pyglacier.root_out RUN_hadrons_bulk_jet.h5 -o RUN_bulk_jet.root --format ttree
                                                    # for ROOT < 6.34
python -m pyglacier.root_out RUN_hadrons_bulk_jet.h5 -o out.root --no-x \
       --eta-max 1 --charged                        # a small analysis export
python -m pyglacier.root_out RUN_hadrons_bulk_jet.h5 -o out.root --writer uproot  # no ROOT
```

One entry per sample (oversample), named after the tag (`bulk_jet`, `bulk_bg`, `jet_frag`, `extra_frag`):

```text
event, unit, sample, bg_unit     int       event (first event using the unit), unit,
                                           sample k within the unit, the event's
                                           background unit (bulk_bg: the unit itself)
n                                int       hadrons in the sample (TTree counter)
pid, pstat                       int[n]
E, px, py, pz                    float[n]  GeV
t, x, y, z                       float[n]  fm, unless --no-x
```

Oversamples of one event share one fluid, and the events of a background share it: they are not independent events. Errors have to be taken per event (`event`) or, for --correlated hadron files, per sample pair (`bg_unit`, `sample`).

Writers (--writer): `root` through PyROOT (root_writers.h; TTree or RNTuple, optionally with truncated floats: Float16_t / Real32Trunc), or `uproot` (TTree or RNTuple, float32; no ROOT needed). `auto` (default) takes ROOT when PyROOT imports and uproot otherwise: the files are the same for every reader, but uproot's RNTuple is 16-24% larger (its floats are not byte-split) and ~1.2x slower to read in ROOT than ROOT's (see README.md).

#### `load_columns(path, *, with_x=True, eta_max=None, charged=False, particlize=None, decay_to='auto')`

A hadron file as flat columns: per sample (`soff`, `event`, `unit`, `sample`, `bg_unit`) and per hadron (`pid`, `pstat`, `E` ... `pz`, `t` ... `z`). `decay_to`: the readers' decay level (pyglacier.hadrons_h5; default "auto": base-level files decayed to "standard", others as stored), applied before the cuts with the readers' seeds, so the exported hadrons are the readers' final hadrons; the decay history itself is not exported (the HepMC3 converter keeps it); `cols["decay_level"]` says what was done. `eta_max` / `charged` drop hadrons; every sample keeps its entry. `bg_unit` comes from the file's own `units/bg_unit` (run_prod_jet.py --hadrons-only), else from `particlize` (default: the file the hadron file names as its `source`, next to it). Events that MUSIC cut off at the edge of its grid (hadrons_h5.cut_off) get no entries, with a warning.

#### `write_root(out, cols, *, fmt='ttree', bits_p=0, bits_x=0, compression=505, update=False)`

Write with ROOT (root_writers.h); `update`: add to the existing file `out`. -> seconds spent in ROOT.

#### `write_uproot(out, cols, *, fmt='ttree', level=5, chunk_samples=None)`

Write a TTree or an RNTuple with uproot (ZSTD `level`; one TTree basket or RNTuple cluster per `chunk_samples` samples, default UPROOT_CHUNK). -> seconds.

#### `have_pyroot()`

True if PyROOT imports and can compile the writers.

#### `export_level(path, decay_to='auto')`

The decay level load_columns applies to a hadron file (pyglacier.hadrons_h5.check_decay_to): None (as stored) or a level; with "auto" base-level files go to "standard".

#### `main(argv=None)`

### `pyglacier.pair_h5`

python/pyglacier/pair_h5.py

PairH5Writer -- write an X-SCAPE two-stage MUSIC run as one FNO4d-schema HDF5 file in FastHydro's pair layout: the jet leg (with the CausalLiquefier deposition) as `arr`, the background leg as `arr_bg`, the droplets MUSIC was given as `source/droplets`, and the parton showers as `shower/`.

```text
IS -> Hard -> NullPreDynamics -> MUSIC_1 (background)
   -> JetEnergyLossManager (Matter + LBT, CausalLiquefier)
   -> MUSIC_2 (same IC + the liquefier source)          -> PairH5Writer
```

Where each leg is read from

- **Background (MUSIC_1)** from the framework copy, `bulk_info`. Matter and LBT query the first hydro through `bulk_info`, so it must be filled, and filling it releases MUSIC's native store (`MusicWrapper.cc` `PassHydroEvolutionHistoryToFramework`). The copy is cell for cell the native store: both go through `get_fluid_cell_with_index` and a float copy, so nothing is lost.
- **Jet leg (MUSIC_2)** from its native store, which `attach()` keeps with `set_dump_hydro_only(True)` on that instance only. Every MUSIC instance reads the first `<Hydro><MUSIC>` XML block, so this cannot be set per leg in the XML.

Both legs then go through the same `pyglacier.bulk_sources.resample` onto one output grid, so `arr - arr_bg` is the jet's effect and nothing else: before the first droplet deposits the two legs are bit-identical, which `diag/frames_identical` records per event.

Layout (on top of `pyglacier.fno_h5_writer.FnoH5Writer`)

- `arr` / `arr_bg` with `ntau_freezeout[_bg]`, `tau_freezeout[_bg]`. The tau axis grows to the longer leg (the jet leg usually outlives the background); the shorter one is exactly zero after its own freeze-out. `arr_bg.shape == arr.shape` always.
- With a reused background (`bg_layout="shared"`, the default for `reuse > 1`) each background is stored once: in `arr_bg_store`, in the row of the first event that used it (the other rows are never written and take no space), with `arr_bg_rows` giving every event's row. `arr_bg` is then a virtual dataset over the store (a row view, `pyglacier.fno_h5_writer.write_row_view`): it reads exactly like the full layout, event by event, and root attribute `bg_layout` is `"shared"`. Without reuse the file is written as before (no `bg_layout` attribute).
- A reused background is recognised by a fingerprint of its raw frames and then neither read nor resampled again: its frame hashes and edge maxima are those of the event that first used it (`verify_bg_reuse` checks this). Only `bg_layout="full"` with a file still reads it every event, to store it in every row.
- `source/droplets` `(M, 8)` + `source/offsets`, columns `droplet_columns`. There is no `source/S`: MUSIC evaluates the liquefier kernel per cell and step and never keeps a gridded source, and a re-deposit on the output grid would not be what MUSIC applied. `has_source` is therefore false. With an X-SCAPE whose droplets carry the background fluid where they were made, also `source/fluid` `(M, 4)`, columns `fluid_columns` (vx, vy, vz, e: lab velocity, energy density; e < 0: not looked up), which `<CausalLiquefier><frame>fluid</frame>` uses; older files have no `source/fluid`.
- `shower/` exactly as FastHydro writes it (`pyglacier.showers`).
- `diag/`: droplet counts and energies (and how much deposits after the jet leg froze out, which MUSIC never applies), shower counts, MUSIC tau0, per-leg frame counts, `bg_id` (the first event that used this background -- repeats under `setReuseHydro`), `frames_identical`, and per leg the largest energy density on the faces of the output grid (`{bg,jet}_edge_e_max` on the x and y faces, `..._eta` on the eta faces) with, given `edge_e_threshold`, the flag `{bg,jet}_hit_edge`.
- Provenance attributes as in FastHydro's `PairedH5Writer` (`pairing`, `arr_is`, `arr_bg_is`, `source_model`, `liquefier_*` ...), so `fasthydro.browse.PairBrowser`, the wake notebook and `wake_pyvista.py` read the file unchanged.

Reading them: `PairFile` (one file) and `PairFileReader` (a campaign), from `pyglacier.pair_file` (GLACIER 1.1.0), re-exported here.

With `store_evolution=False` no file is written at all: both legs are still read, resampled and hashed exactly as above (a reused background once), so `last_event_diag`, `last_bg_key` and the event count are what a full run gives, for a `pyglacier.particlize_h5.ParticlizeH5Writer` that is then the job's only output (`run_prod_jet.py --particlize-only`). `source/` and `shower/` are not kept either. `read_jet=False` on top skips the jet leg's evolution altogether (nothing downstream of a particlize file uses it): its frame count and times then come from MUSIC's grid metadata (`ntau_jet_music`, MUSIC's own steps, instead of `ntau_jet` on the output grid), and `frames_identical` with the two checks built on it (same initial condition, droplets applied) is gone, as are the jet leg's `jet_edge_e_max`, `jet_edge_e_max_eta` and `jet_hit_edge` (`n_hit_edge["jet"]` is None). The background is still read once per run: its hash recognises a reused one. MUSIC_2 then does not store its evolution at all (`set_store_evolution(False)`, music4gpu): its frame count and grid stay in its metadata.

Usage (see production/prod_jet/run_prod_jet.py)

```text
jetscape = js.JetScapePerEvent(); ...; jetscape.Init()
writer = PairH5Writer("pair.h5", grid_mode="grid", out_grid=grid)
writer.attach(jetscape)                 # AFTER Init(): sets dump_hydro_only on MUSIC_2
jetscape.ExecInit()
for i in range(n):
    jetscape.ExecPerEvent()
    idx = writer.Exec()                 # both evolutions are live here
    jetscape.ClearPerEvent()
writer.Finish()
```

The writer is not a framework task: it has to be attached after `Init()` and called between `ExecPerEvent()` and `ClearPerEvent()`, the same pattern run_prod.py uses for `H5BulkWriter`. It needs no compiled extension itself, so it is testable with stubs.

#### `PairFile(path, *, eos_table=None, max_cache_bytes=1 << 30)`

One pair file (see the module's docstring): a path, or an open h5py.File (e.g. one streamed over HTTPS), which the PairFile then closes with itself. `eos_table`: MUSIC's hotQCD table or its directory, for `temperature`.

##### `grid()`

(x, y, eta, tau): the cell centres [fm, fm, -] and the frames' proper times [fm/c].

##### `frame(event, itau, leg='jet', channel=None)`

One frame of one leg: (4, nx, ny, neta) (e [GeV/fm^3], vx, vy, vz), or one channel of it (nx, ny, neta). Only that frame is read.

##### `diff(event, itau, channel=0)`

jet - bg for one channel of one frame (default e), in float64. A wake only below `live`: after the background froze out it is the jet leg's whole medium.

##### `live_leg(event, leg='jet')`

The frames of one leg that hold fluid (after them the leg's frames are zero).

##### `live(event)`

The frames where BOTH legs hold fluid: the range where `diff` is the wake.

##### `tau_freezeout(event, leg='jet')`

A leg's freeze-out time [fm/c].

##### `droplets(event)`

The droplets the jet leg received in event `event`: (M, 8), columns `droplet_columns` (tau, x, y, eta, E, px, py, pz); (0, 8) without any.

##### `deposited_energy(event)`

The droplets' energy [GeV] (diag/E_droplets in MUSIC pairs).

##### `diag(name)`

A diag/ dataset over all events, e.g. `diag("E_droplets")[i]`.

##### `showers(event)`

(partons, vertices, initiators) of the event's showers (shower/; columns in the group's attributes, as `pyglacier.showers` uses them), or None without them.

##### `eos_table()`

(e, P, s, T) arrays of the file's EoS (P or s None where the file stores none), sorted in e: a FastHydro file's eos/ group, else MUSIC's hotQCD table.

##### `temperature(e)`

T [GeV] at energy density `e` [GeV/fm^3] (an array or a number), linear in the table; e = 0 (outside the fluid) gives the table's lowest T.

#### `PairFileReader(source, *, eos_table=None)`

The pair files of a campaign, with one global event numbering (files in name order, events in file order), as `pyglacier.hadrons_h5.HadronFileReader` numbers its events. `source`: a directory (its `*.h5` that are pair files), a glob pattern, or a list of paths. One file is open at a time.

##### `locate(event)`

global event -> (file index, event in that file).

##### `file(i)`

The PairFile of file `i` (kept open until another one is asked for).

##### `pair(event)`

global event -> (its PairFile, the event in it).

#### `PairH5Writer(out_file_name='pair_evo.h5', *, bg_id='MUSIC_1', jet_id='MUSIC_2', grid_mode='grid', out_grid=None, tau_stride=1, choose_ntau=0, compression=DEFAULT_COMPRESSION, keep_bits=None, store_droplets=True, store_showers=True, keep_surface=(), provenance=None, extra_attrs=None, force=True, verbose=False, bg_layout='auto', reuse=1, store_evolution=True, read_jet=True, run_jet=True, edge_e_threshold=None, verify_bg_reuse=False, extra_hard=False)`

Write the background and jet legs of a two-stage MUSIC run as one pair file.

Parameters:

- **`out_file_name`** (`str`, default: `'pair_evo.h5'` ) – Output path.
- **`bg_id`** (`str`, default: `'MUSIC_1'` ) – Module ids of the two MUSIC instances (<name> in the XML).
- **`jet_id`** (`str`, default: `'MUSIC_1'` ) – Module ids of the two MUSIC instances (<name> in the XML).
- **`grid_mode`** (`('grid', 'native')`, default: `"grid"` ) – grid resamples both legs onto out_grid; native writes MUSIC's own grid.
- **`out_grid`** (`mapping or Grid`, default: `None` ) – grid mode only; as for pyglacier.fast_h5_bulk.H5BulkWriter.
- **`tau_stride`** (`int`, default: `1` ) – Keep every Nth stored MUSIC step, on both legs.
- **`choose_ntau`** (`int`, default: `0` ) – 0 grows the tau axis to the longest leg of any event; N > 0 pins it (longer legs are clipped, with a warning and a count at Finish()).
- **`compression`** (`(str, mapping or None)`, default: `DEFAULT` ) – pyglacier.h5_compression spec for arr and arr_bg (default "blosc-zstd"; "lzf" is the old default). See README_h5_optim.md.
- **`keep_bits`** (`int or None`, default: `None` ) – Round both legs to this many float32 mantissa bits (lossy, relative error \<= 2\*\*-(keep_bits+1)); None (default) is bit-exact. Both legs are rounded the same way, so arr - arr_bg is exactly zero wherever the legs agree.
- **`store_droplets`** (`bool`, default: `True` ) – Write source/droplets and shower/.
- **`store_showers`** (`bool`, default: `True` ) – Write source/droplets and shower/.
- **`keep_surface`** (`iterable of {"jet", "bg"}`, default: `()` ) – Legs whose freeze-out surface MUSIC hands to the framework (skip_surface off), e.g. for pyglacier.particlize_h5.ParticlizeH5Writer. The legs not listed get skip_surface on (the default for both). MUSIC must also build the surface for a kept leg (\<freeze_out_surface>1 for that instance).
- **`provenance`** (`mapping`, default: `None` ) – Overrides for the provenance attributes (hard_vertex, eos_kind, transport_mode, source_mode ...).
- **`extra_attrs`** (`mapping`, default: `None` ) – More root attributes, written verbatim (run provenance).
- **`force`** (`bool`, default: `True` ) – Overwrite an existing file.
- **`bg_layout`** (`('auto', 'full', 'shared')`, default: `"auto"` ) – How arr_bg is stored. full: one copy per event, as always. shared: each background once (arr_bg_store, arr_bg_rows), arr_bg a virtual dataset over it that reads the same. auto (default): shared if reuse 1, else full, so files without reuse do not change.
- **`reuse`** (`int`, default: `1` ) – Events per background (setReuseHydro), for bg_layout="auto". Which events share a background is still decided from the data (diag/bg_id), never from this number.
- **`store_evolution`** (`bool`, default: `True` ) – False: write no file (no evolutions, droplets or showers) but run every per-event step and check, so Exec()'s index, last_event_diag and last_bg_key are unchanged -- the bookkeeping a particlize file needs without the pair file.
- **`read_jet`** (`bool`, default: `True` ) – False (needs store_evolution=False): do not read the jet leg's evolution; see the module docstring for what diag then holds instead.
- **`run_jet`** (`bool`, default: `True` ) – False (needs read_jet=False): the jet leg does not run at all; the framework skips it, and the droplets stay in the liquefier until the caller clears them (run_prod_jet.py --wake-model). Its steps in diag are then the background's.
- **`edge_e_threshold`** (`float`, default: `None` ) – Energy density [GeV/fm^3], normally MUSIC's freeze-out value e(T_fo). Every event records per leg the largest energy density on the transverse faces of the OUTPUT grid (the first and last x and y planes, over all stored frames) as diag/{bg,jet}\_edge_e_max, and on the eta faces as ...\_edge_e_max_eta. With a threshold, diag/{bg,jet}\_hit_edge is 1 when the transverse value exceeds it: fluid above freeze-out reached the edge of the stored box, so the stored evolution misses part of it (MUSIC's own, larger grid does not). None: the maxima only, no flag.
- **`verify_bg_reuse`** (`bool`, default: `False` ) – A reused background is recognised by a fingerprint of its raw frames (grid, frame count and three whole frames), and then neither read nor resampled again: its frame hashes and edge maxima come from the event that first used it. Not with bg_layout="full" and a file, which stores the background in every row. True: read and resample it anyway and raise if the fingerprint matched a different background (a check for tests, at the old cost).
- **`extra_hard`** (`bool`, default: `False` ) – The events have other hard scatterings (PythiaGun's ): store each event's scatterings/ (Exec's scatterings, SCATTER_COLUMNS rows).

##### `last_event_diag`

The `diag/` values of the last written event.

##### `last_bg_key`

Hex digest of the last event's whole background leg (the IC's fingerprint).

##### `n_clipped`

Legs cut at a pinned `choose_ntau` so far.

##### `n_hit_edge`

Events so far whose leg exceeded `edge_e_threshold` on the transverse faces of the output grid, as `{"bg": n, "jet": n}` (a reused background counts once per event). `"jet"` is None with `read_jet=False`: not measured.

##### `n_hit_boundary`

Events so far whose leg MUSIC stopped at the transverse edge of its grid, as `{"bg": n, "jet": n}` (a reused background counts once per event). The readers leave these events out (hadrons_h5.cut_off).

##### `liquefier_tau_delay`

The liquefier's tau_delay [fm/c] (no droplet deposits earlier), or None without a liquefier. Valid after `attach()`.

##### `bg_layout`

`"full"` (one arr_bg row per event) or `"shared"` (each background once).

##### `deposition`

True if the jet leg has the liquefier, False in the null test, None before attach.

##### `attach(jetscape=None, *, bg=None, jet=None, liquefier=None, manager=None)`

Find the two legs, the liquefier and the shower manager; set per-leg flags.

Call after `JetScape.Init()` (which reads the XML flags this overrides) and before the first event. Anything not passed is looked up: the legs by module id in `jetscape.GetTaskList()`, the liquefier on the jet leg (or, with the jet leg's `<AddLiquefier>` off, on the energy-loss manager's template), the manager through the signal manager.

##### `Exec(*, scatterings=None, **diag)`

Write the current event's pair. Returns its index in the file, or None.

Extra keyword arguments are stored under `diag/` for this event; with `extra_hard`, `scatterings` are the event's hard scatterings (S, 8). Must run between `ExecPerEvent()` and `ClearPerEvent()`.

##### `write_diag(i, **scalars)`

Add per-event scalars after `Exec()` (e.g. the driver's wall time).

##### `Finish()`

Close the file. Idempotent.

#### `shower_group_attrs()`

The `shower/` group attributes FastHydro's `PairedH5Writer` writes.

### `pyglacier.wake_record`

pyglacier.wake_record -- a compact record of each jet event's wake: what a model of the wake is trained on (glacier-hic/glacier-ml-wake). `run_prod_jet.py --wake-record` writes it.

Per jet event the droplets MUSIC_2 got, the background fluid along each droplet's way, and the wake's hadrons: the mean of iSS's samples on the jet leg's surface minus the background's, signed, without sampling noise (`pyfnohydro3d.smooth_iss` of glacier-contrib). For some events the jet leg is repeated with all droplets' four-momenta scaled, on the same background: the response to a smaller and to a larger deposit. A few 100 KB per event; the surfaces are not stored.

The file (HDF5), `<stem>_wake.h5`::

```text
attrs             format, format_version, complete, tau_delay, the grids' bins (pt_edges, y,
                  phi, groups), droplet_columns, fluid_columns, medium_columns,
                  around_offsets, scales, the production's provenance
backgrounds/NNNNNN/   one per background (its bg_unit)
    hadrons           (group, pT, y, phi): mean counts per bin
    momentum          (E, px, py, pz) through its surface [GeV]
    map, map_tau, map_x, map_y, map_eta     only with ``background_map``: the whole medium in
                      coarse cells, (time, x, y, eta, 4), and the cells' centres
events/NNNNNN/        one per jet event; attrs: the event record (bg_unit, pthat ...)
    droplets          (M, 8): tau, x, y, eta, E, px, py, pz, as given to MUSIC
    fluid             (M, 4): the background where each was made (fluid_columns)
    initiators        the hard partons (pyglacier.showers.INITIATOR_COLUMNS)
    tau               (T,): the times of the medium [fm/c]
    fixed             (M, T, 4): the background at the droplet's x, y, eta
    path              (M, T, 3): x, y, eta of the fluid element that is at the droplet's
                      place when it deposits (at tau + tau_delay; before that its place)
    along             (M, T, 4): the background there
    around            (M, T, 12, 4): and at around_offsets from it
    wake              (group, pT, y, phi): jet leg - background, mean counts per bin
    momentum          (E, px, py, pz) of the wake: the surfaces' difference [GeV]
    scaled/xS/        wake, momentum with the droplets' four-momenta times S
```

`jet_hit_boundary` = 1 (attribute of an event's group, and of a `scaled/xS` for that rerun): MUSIC stopped this run at the edge of its grid, a part of the medium is missing and the wake is wrong: leave it out (likewise `bg_hit_boundary` of an event, for all its runs).

An event's group is complete when it has the attribute `written`. The medium columns are the energy density [GeV/fm^3] and the velocity relative to the Bjorken flow at that eta, (u^x, u^y, tau u^eta) / u^tau: the same at every rapidity, and smooth between the cells, which the lab velocity in `fluid` is not. All zero outside MUSIC's grid.

#### `WakeRecordWriter(path, smooth, *, tau_delay, attrs=None, scales=(), scale_every=1, tau_step=TAU_STEP, background_map=False)`

Writes `path`. `smooth`: surface cells -> mean hadron counts (`smooth_hadrons`); `attrs`: the production's root attributes; `scales`: factors on the droplets' momenta, applied to every `scale_every`-th event; `background_map`: also store `background_map` of each background.

##### `capture(record, bg, jet)`

Record the current event -> a log line. `record`: the particlize writer's memory record (pyglacier.particlize_h5); `bg`, `jet`: the two live MUSIC legs. Between the particlize writer's `Exec` and `ClearPerEvent`: with scaled droplets it runs the jet leg again, so nothing may read that leg afterwards.

##### `close(complete, attrs=None)`

Close the file; `attrs`: more root attributes.

#### `medium(frames, grid, rows, tau_delay, tau_step=TAU_STEP)`

The background along each droplet's way -> dict of tau, fixed, path, along, around (see the module). `frames`: indexable by time, each (nx, ny, neta, 4), read once in order; `grid`: their pyglacier.bulk_sources.Grid; `rows`: the droplets.

#### `background_map(frames, grid, step=MAP_STEP)`

The whole background in coarse cells -> dict of map (T, X, Y, ETA, 4), map_tau, map_x, map_y, map_eta (the cells' centres). Of MEDIUM_COLUMNS the energy density is the mean over a cell's grid points, the velocity their mean weighted with the energy density. Half precision. `frames`, `grid` as for `medium`; `step`: see MAP_STEP.

#### `surface_momentum(cells)`

The four-momentum (E, px, py, pz) [GeV] through a surface (N, 32), particlize_h5.SURFACE_COLUMNS, shear and bulk stress included.

#### `smooth_class()`

glacier-contrib's SmoothHadrons; RuntimeError where it is not installed.

#### `smooth_hadrons(hadronize_xml, music_input)`

SmoothHadrons with the settings of the job's iSS and the record's rapidity bins.

### `pyglacier.wake_model`

pyglacier.wake_model -- the hadrons of a jet's wake from a trained model, instead of the second hydro run (MUSIC_2) and iSS on it. `run_prod_jet.py --wake-model FILE` uses it.

A model file (made by glacier-hic/glacier-ml-wake) holds the network, from an event's droplets and the background along their ways (as in `pyglacier.wake_record`) to the wake's mean hadron counts per (group, pT, y, phi) bin, plus the settings it was trained with and the hadrons' composition inside the bins. Two kinds of file, the same counts to single precision:

- `.npz` (`glacierwake.export_numpy`): the weights, for `pyglacier.wake_network`; needs only NumPy. A few events with the training code's counts are in the file and are repeated when it is opened: a file that this GLACIER does not calculate as in the training is refused

- `.pt` (`glacierwake.export`): TorchScript, any network; needs PyTorch

  model = WakeModel("wake.pt") model.check(provenance) # refuses other physics settings counts = model.counts(droplets, medium) # (group, pT, y, phi) hadrons = model.sample(counts, seed=1, n_samples=1) # as soft_hadrons_numpy

The counts are a difference, jet leg minus background: some bins are negative. Hadrons drawn from those have `pstat` -1 and count with weight -1, the others `pstat` 11 as iSS's. They are at the "base" decay level. Not in the model: hadrons above the last pT edge or beyond |y| of the last bin, and positions.

#### `WakeModel(path, device='cpu')`

The model in `path`; `device` for a TorchScript file's network (default: the CPU).

##### `check(provenance)`

What of the job's settings differs from the training's -> (refused, only outside the range the model was tested in, only worth a warning), lists of messages. Any impact parameters inside the training's are fine; other jets of the same generator are worth a warning.

##### `counts(droplets, medium)`

The wake's mean counts per (group, pT, y, phi) bin. `droplets`: (M, 8); `medium`: pyglacier.wake_record.medium's dict.

##### `sample(counts, seed, n_samples)`

Hadrons drawn from the counts: independent (Poisson) in every sample -> dict of pid, pstat, p, x and sample_counts.

#### `WakeFromModel(model, tau_delay)`

The driver's side of a wake model: per event the droplets and the background out of the live job -> the wake's mean counts.

##### `capture(bg, liquefier)`

The current event's counts; `bg`: the live background leg. Before `ClearPerEvent`.

#### `response_settings(root)`

The liquefier's and the hydro's settings behind the wake, from a job XML's root -> a JSON text, the same for equal settings.

#### `response_differences(have, want)`

What differs between two `response_settings` -> (settings of the physics, only the cell sizes of CELLS), lists of messages.

#### `inside(have, want)`

Whether the system `have`, "Au+Au 200 GeV, b in [0.0, 4.7] fm", is the one of `want` with its impact parameters all inside those of `want`.

#### `refine(counts, fine_y=FINE_Y, fine_phi=FINE_PHI)`

Counts per bin (..., y, phi) -> (..., y * fine_y, phi * fine_phi) of a smooth density that has the same content in every bin.

#### `grid_settings(root)`

The hydro's cell sizes, from a job XML's root -> a JSON text.

### `pyglacier.surface_replay`

python/pyglacier/surface_replay.py

SurfaceReplay -- a FluidDynamics that hands a stored freeze-out surface to the framework, so iSS samples it exactly as it would have sampled the live hydro's.

```text
replay = SurfaceReplay()
iss = create_module("iSS")
jetscape = JetScapePerEvent(); jetscape.Add(replay); jetscape.Add(iss); jetscape.Init()
jetscape.ExecInit()
for cells in surfaces:                       # (N, 32) float32, SURFACE_CELL_COLUMNS
    replay.load(cells)
    jetscape.ExecPerEvent()                  # iSS: GetHydroHyperSurface -> these cells
    hadrons = soft_hadrons_numpy(iss)
    jetscape.ClearPerEvent()
```

There is no initial state, pre-equilibrium or evolution: `Init` is overridden so `FluidDynamics::Init` does not insist on them, and `bulk_info` stays empty. The cells go in through `FluidDynamics::StoreSurfaceCell` -- the same call MUSIC's wrapper makes -- so iSS takes its normal `GetHydroHyperSurface` path.

#### `SurfaceReplay(module_id='SurfaceReplay')`

Bases: `FluidDynamics`

Replay one stored surface per event (call `load` before each event).

##### `load(cells)`

The surface for the next event: (N, 32) float32, columns SURFACE_CELL_COLUMNS.

### `pyglacier.liquefier_io`

python/pyglacier/liquefier_io.py

Read the droplets and the kernel parameters out of a live C++ `CausalLiquefier`.

The droplets are what the jet deposited into the medium this event: one row per droplet, `(tau, x, y, eta, E, px, py, pz)` -- Milne position, Cartesian momentum in GeV -- exactly as `LiquefierBase::add_hydro_sources` stores them (`LiquefierBase.cc:200-225`). No conversion is applied. A MUSIC jet leg evaluates the same droplets itself, through `HydroSourceJETSCAPE`; these helpers only record them.

Nothing here imports fast_data or torch, so any writer can use it. FastHydro's `liquefier_bridge` wraps the same calls into its own types.

#### `droplets(liq)`

The liquefier's current droplet list as an `(M, 8)` float64 array.

`liq` is a bound `LiquefierBase`/`CausalLiquefier` (`droplets_numpy()`). The list holds this event's droplets until a hydro with the liquefier attached clears it in its `ClearTask`.

#### `droplet_fluid(liq)`

Per droplet, the background fluid where it was made, `(M, 4)` = `(vx, vy, vz, e)`: lab Cartesian velocity and energy density [GeV/fm^3] (`e < 0`: not looked up), or `None` for an X-SCAPE build whose droplets do not carry it (`XSCAPE_DROPLET_FLUID`). `<CausalLiquefier><frame>fluid</frame>` diffuses each droplet in this fluid's rest frame.

#### `liquefier_frame(liq)`

The frame of the causal diffusion: `"bjorken"`, `"lab"` or `"fluid"`. A build with only the two-frame option says it through `bjorken_frame`; one without either is `"lab"`.

#### `droplet_fluxes(liq)`

Per droplet, the sum of its point-sampled kernel on the hydro grid (X-SCAPE `LiquefierBase::get_droplet_flux`), or `None` if this X-SCAPE build does not normalize.

-1 marks a droplet that was never normalized. With `normalize_on_hydro_grid` true, the hydro receives each normalized droplet's four-momentum exactly; without it, `flux` times it.

#### `normalize_on_hydro_grid(liq)`

`<Liquefier><normalize_on_hydro_grid>` of this liquefier, or `None` for an X-SCAPE build without the normalization (every droplet deposits what its sampled kernel sums to).

#### `liquefier_params(liq)`

The causal-diffusion kernel parameters as a dict of floats, keyed by `PARAM_KEYS`.

`liq.params()` gives the five input parameters. The two derived ones come from the object when it exposes them (`CausalLiquefier.c_diff`/`gamma_relax`), otherwise from the C++ formulas `c_diff = sqrt(d_diff/time_relax)` and `gamma_relax = 0.5/time_relax` (`CausalLiquefier.cc:41-42`).
