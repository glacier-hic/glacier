# Changelog

GLACIER's releases. The physics changes of the components are listed where they are made:
X-SCAPE's in its [`RELEASE_NOTES.md`](https://github.com/JETSCAPE/X-SCAPE/blob/contrib/RELEASE_NOTES.md)
(also the site's [Changes](https://glacier-hic.github.io/glacier/reference/changes/) page),
MUSIC4GPU's in [glacier-hic/MUSIC4GPU](https://github.com/glacier-hic/MUSIC4GPU). Up to v1.9 the
stack was js-contrib's: its release notes are in
[`docs/notes/RELEASE_v1.9.md`](docs/notes/RELEASE_v1.9.md).

## Unreleased

### Changed

- The start-up banner is GLACIER's (X-SCAPE `glacier`
  [#1](https://github.com/glacier-hic/X-SCAPE/pull/1)): the GLACIER logo (colored on a terminal),
  `GLACIER version = X.Y.Z`, and `based on X-SCAPE 3.0 RC (includes JETSCAPE 4.0.2)` with the
  JETSCAPE citation. Output files are unchanged.

## 1.0.0 (2026-12-09)

The first GLACIER release: js-contrib v1.9's stack under one name, one manifest and one Python
API. GLACIER starts its own numbering here; js-contrib's releases up to v1.9 (never published)
are its history. **No physics change:** every production file of v1.9 is reproduced byte for byte (CUDA on a
GB10, Metal on an M3 Max), the analyses give identical results, the Mac wheel and the image the
same files as v1.9's.

### Where things went

| up to js-contrib v1.9 | GLACIER 1.0.0 |
|---|---|
| X-SCAPE `contrib` with `get_js_contrib.sh` | glacier's manifest `glacier.lock.toml`; `tools/glacier fetch`, `tools/glacier build --preset cuda\|metal\|cpu` |
| `contribs/PyJetscape/python/jetscape` (`import jetscape`) | `python/pyglacier` (`import pyglacier`; `import jetscape` is the same package, with a DeprecationWarning; it goes in 2.0) |
| `contribs/PyJetscape/example/prod_*`, `example/config` | `production/` |
| the rest of `contribs/PyJetscape/example` | `examples/` |
| `contribs/PyJetscape/tests` | `tests/pyglacier` |
| `utils/` | `tools/`; the container files in `packaging/container/` |
| `website/` (the site) and `docs/` | `docs/site/` and `docs/notes/` |
| `tutorials/` | `tutorials/` |
| `jetscape.fno_hydro`, the FNO's tensor helpers in `jetscape.utils` | glacier-contrib's `pyfnohydro` (`pip install -e ".[fno]"` in a glacier-contrib clone); the old names forward with a DeprecationWarning |
| `jetscape.jets`' prescriptions (`subtract_negatives`, `has_leading_track`, ...) | glacier-analysis's `analysis/common/jets.py`; `pyglacier.jets` keeps `antikt` |
| the validation studies `liquefier_frame_test`, `liquefier_in_2d`, `hydro_hist_vs_surface` | glacier-analysis's `validation/` |
| js-contrib (FastHydro, FnoHydro, Visualization) | glacier-contrib (js-contrib's repository, branch `glacier`), one distribution `glacier-contrib` |
| the images `jhputschke/xscape-prod:cuNNN-v1.9` (Docker Hub) | `ghcr.io/glacier-hic/glacier-prod:cuNNN-v1.0.0`, built from the manifest |
| the Mac wheels on jhputschke/xscape-macos (`xscape`, `pyjetscape`), the venv `~/.venvs/xscape-VER` | the glacier releases (`glacier-macos`, `pyglacier`), the venv `~/.venvs/glacier-VER`; `install.sh` in `packaging/macos/` |
| `xscape-examples ~/xscape/examples` (one folder) | `glacier-examples ~/glacier-work`: `~/glacier-work/production` and `~/glacier-work/examples` |
| the commands `xscape-examples`, `xscape-run`, `xscape-selftest`, `xscape-fetch-data`, `xscape-osdf`, ... (wheel and image) | `glacier-examples`, `glacier-run`, `glacier-selftest`, `glacier-fetch-data`, `glacier-osdf`, ...; the old names print a note and run the new command until 2.0 |
| the analyses' clone `js-analysis`, the Apptainer image `xscape_prod.sif` | `glacier-analysis`, `glacier_prod.sif` |

### Output

- The files name GLACIER: `producer` (e.g. `GLACIER (pyglacier.hadrons_h5)`), `xscape_writer`
  (`pyglacier.pair_h5.PairH5Writer`, ...) and the showers' `initiators@source`, where v1.9 wrote
  js-contrib and `jetscape.*`; every file records `glacier_version`, the version of the code that
  wrote it. The data are unchanged: the short productions are identical to v1.9's apart from these
  attributes.

### New

- `tools/gate.py`: the regression gate every change passes (the package's and the contribs'
  tests, short productions byte-identical to a reference, the analyses on fixed inputs).
- glacier-analysis's `env/setup_analysis_env.sh` installs the readers from a glacier checkout
  (`--glacier DIR`, or a clone). glacier-analysis's main imports `pyglacier`; with js-contrib v1.9
  use its tag `v1.9`.
- `pyglacier.paths.production_dir()`; `glacier-utils` copies the tools without glacier's own.

### Deprecated

- The package name `jetscape`: `import jetscape` still gives `pyglacier` (the same module
  objects), but warns once per process (DeprecationWarning, at the importing line; shown by
  default in scripts and notebooks). The production drivers, the examples, the tools,
  glacier-contrib and glacier-analysis import `pyglacier`. The old name goes in GLACIER 2.0.
- `pyglacier.fno_hydro` and the FNO's tensor helpers in `pyglacier.utils`: glacier-contrib's
  `pyfnohydro`.
