# Building the Mac wheel

The recipe for the `glacier-macos` wheel (its Python package is `xscape`): X-SCAPE with MUSIC on the Metal GPU, for Apple Silicon
Macs on macOS 26 or later, Python 3.13, installed with uv. Design and decisions: the
"Packaging X-SCAPE for Metal Macs" doc (2026-10-28). Moved from jhputschke/xscape-macos into
GLACIER's `packaging/macos` (2026-12-07): the sources come from `tools/glacier fetch`, the
component commits from `glacier.lock.toml`; xscape-macos keeps the js-contrib-era wheels.

| file | what |
|---|---|
| `versions.env` | the two versions (glacier-macos's `XSCAPE_VERSION`, GLACIER's release `PYGLACIER_VERSION`), Python and macOS (the component commits are the manifest's: `tools/glacier pin NAME`) |
| `build_wheel.sh` | CMake build, `cmake --install --component xscape_runtime`, staging (Pythia data, `BUILD_INFO.txt`), `wheel pack`, `delocate-wheel`, the pyglacier wheel (`build_pyglacier.sh`), a hashed lock. glacier-macos requires `pyglacier>=X.Y.Z,<X.(Y+1)`, so a Python-only patch release installs on top of it |
| `build_pyglacier.sh` | the pyglacier wheel alone (pure Python, any OS): glacier's `python/` with the production drivers, examples and tools as `pyglacier/_tree` (`../stage_pyglacier_tree.py`, git-tracked files only); `--lock` adds the released glacier-macos `XSCAPE_VERSION` wheel and a lock of the two |
| `check_python_only.sh` | whether a release can be pyglacier alone: exit 1, with the paths, when anything compiled changed since `v$XSCAPE_VERSION` (`glacier.lock.toml`, `data/`, `python/src/`, `python/CMakeLists.txt`, `src/`, `build_wheel.sh`, `fetch_iss_deltaf.sh`, or `versions.env`'s `XSCAPE_VERSION`/`PYTHON_VERSION`/`MACOSX_DEPLOYMENT_TARGET`) |
| `release.sh` | a full release, step 3: a fresh clone of the glacier repository and `tools/glacier fetch` there (every component at its manifest commit, with the EOS, iSS, LHAPDF and LBT data), `tools/glacier status` and `verify-data`, a check that js-contrib's example XMLs use only tags X-SCAPE's main XML has (the two pins move together), `build_wheel.sh`, and with `--upload` a GitHub release with the wheels and a lock that names them by URL |
| `src/xscape/` | the `xscape` package: paths, and the commands `runJetscape`, `glacier-run`, `glacier-fetch-data`, `glacier-selftest` and the `glacier-*` tools that run GLACIER's `tools/` scripts (`cli.py`; the old `xscape-*` names until 2.0); the checks of `glacier-run` and `runJetscape` (`xmlcheck.py`); `lbt.py`: the LBT tables, also used by `release.sh` |
| `test_wheel.sh` | install from the lock into a fresh uv environment, check no Homebrew library loads, run the Au+Au jet production and `hadronize.py`, compare bit for bit with a checkout's run, then `smoke_wheel.sh` |
| `smoke_wheel.sh` | the smoke suite of an installed environment (~15 min): every command, `glacier-examples` / `glacier-utils`, the checks, one event of every X-SCAPE test XML (run or a clear stop) and of every example script, the multi_hard examples through `run_jobs.sh` and `glacier-jobmon`, the two `pythonic` notebooks |
| `release_notes/<version>.md` | what's new, put at the top of the GitHub release's notes by `release.sh` |
| `install.sh` | the one-command install for users, served from `main` (raw.githubusercontent.com): checks the Mac, uv, the environment from a release's lock, the LBT tables, `glacier-selftest`. It takes the latest regular release from GitHub's `releases/latest` redirect, so it needs no change for a release; a pre-release is installed with `--version` |
| `cmp_h5.py` | every HDF5 dataset bit for bit |

## Build (local)

```bash
../../tools/glacier fetch                     # the sources at the manifest's commits, once
python -m venv tools && tools/bin/pip install uv delocate wheel
PYTHON_BIN=<python 3.13 with pybind11 >= 3> TOOLS_BIN=$PWD/tools/bin ./build_wheel.sh
# (XSCAPE_SRC=<another X-SCAPE tree> builds from that tree instead)
# -> dist/glacier_macos-<ver>-cp313-cp313-macosx_26_0_arm64.whl, dist/pyglacier-<ver>-py3-none-any.whl,
#    dist/glacier-<ver>-cp313.lock.txt
```

`XSCAPE_SRC` is an X-SCAPE tree laid out as `tools/glacier fetch` makes it: the components at
the manifest's commits and the external packages fetched. New files in the
examples or `tools/` must be added to git (`git add`) before a build: only tracked files are
shipped. The build tree is
`build/cmake`; the checkout's own build trees and its in-tree PyJetscape core are not touched.

## Release

A full release (X.Y.0, or anything that changes compiled code): both wheels, on a Mac.

```bash
PYTHON_BIN=<python 3.13 with pybind11 >= 3> TOOLS_BIN=$PWD/tools/bin ./release.sh --upload
```

A Python-only patch release (X.Y.Z, from 1.1.1; any OS): set `PYGLACIER_VERSION=X.Y.Z` in
`versions.env` (keep `XSCAPE_VERSION` at the glacier-macos release it reuses), commit, tag
`vX.Y.Z`, then

```bash
./check_python_only.sh                       # exit 1: a full release is needed (it lists why)
TOOLS_BIN=$PWD/tools/bin ./release.sh --pyglacier-only            # dist/: the wheel and a lock
TOOLS_BIN=$PWD/tools/bin ./test_wheel.sh /tmp/t                   # on a Mac, from dist/
TOOLS_BIN=$PWD/tools/bin ./release.sh --pyglacier-only --upload   # release vX.Y.Z
```

`release.sh --pyglacier-only` runs `check_python_only.sh` itself and stops when compiled code
changed. Its GitHub release holds the pyglacier wheel and a lock that names the glacier-macos
wheel of `v$XSCAPE_VERSION` by URL, so `install.sh` and `uv pip sync` work as for a full release.

## Use (from a release)

```bash
uv venv ~/.venvs/glacier-<ver> --python 3.13 && source ~/.venvs/glacier-<ver>/bin/activate
curl -LO https://github.com/glacier-hic/glacier/releases/download/v<ver>/glacier-<ver>-cp313.lock.txt
uv pip sync glacier-<ver>-cp313.lock.txt     # the lock names the wheels by URL, hash-checked
glacier-fetch-data lbt                 # LBT tables into ~/Library/Caches/xscape, linked in
glacier-selftest                       # the environment
glacier-examples ~/glacier-work              # ~/glacier-work/production and ~/glacier-work/examples, editable
cd ~/glacier-work/production/prod_jet
python run_prod_jet.py --events 1 --seed 1 --outdir ~/glacier-work/runs/out
```
