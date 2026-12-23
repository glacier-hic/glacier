# Data on the OSDF

Productions are shared on the **OSDF**, the Open Science Data Federation of the OSG: a national network of data origins and caches, reached through the Pelican platform. Data sit on an *origin* under a *namespace*; clients ask a *director* for the closest cache and read from it with plain HTTP. For us that means: one place where a production made on a cluster, a workstation or a Mac can go, from which anyone can download it, or read just the part of a file they need without downloading it, from any machine and without an account. GLACIER's namespace is **`osdf:///fno4hic`**. Reading it is public; writing needs a login.

What is there

Today the namespace holds example and test productions. In the future, besides the example files, training data sets (for the ML/FNO surrogates) and physics simulation productions will be made available there.

The test data named in this documentation:

| path                                    | content                                                                                                                                                                                                                                                                                                                      |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test/AuAu_0_10_jet_pth10-40_eta06_c1/` | the ROOT files of an Au+Au jet campaign (pT̂ 10–40 GeV, 68 files, 2.1 GB), with its campaign file                                                                                                                                                                                                                             |
| `test/h5_read_test/`                    | a small Au+Au hadron file, to try reading in place                                                                                                                                                                                                                                                                           |
| `test/OO_test/`                         | the hadron files of an O+O `oo_workflow` run, read in place by the notebook `pythonic/oo_analysis.ipynb`                                                                                                                                                                                                                     |
| `LHC/zjet_viz/`                         | two Pb+Pb Z+jet events with their full hydro evolution (pair file, 0.93 GB), hadron files and movies: the example for [3D visualization](https://glacier-hic.github.io/glacier/contribs/visualization/#example-data-a-pbpb-zjet-event-on-the-osdf) of the medium and the jet wake                                            |
| `RHIC/AuAu_dijet_viz/`                  | one Au+Au 0–10 % dijet event (p̂T 30–40 GeV) with its full hydro evolution (pair file, 233 MB), hadron files and four movies: the example for [`full_event_pyvista.py`](https://glacier-hic.github.io/glacier/contribs/visualization/#example-data-an-auau-dijet-event-on-the-osdf), from the colliding nuclei to the hadrons |

## The transfer tool: `js_osdf.py`

[`tools/remote_transfer/js_osdf.py`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/js_osdf.py) lists, downloads, uploads and removes whole productions, single files or patterns, and picks the files by kind. It runs from a glacier checkout (or a copy of the tools: `glacier-utils`) and makes its own Python environment on its first run (in `~/.cache/js_osdf/venv`; a `python3` ≥ 3.9 with `venv` and access to PyPI, a few seconds), so it needs no conda env or venv of yours:

```bash
git clone https://github.com/glacier-hic/glacier.git
cd glacier/tools/remote_transfer
./js_osdf.py ls                     # the namespace: one folder per production
```

Keep it next to `transfer_core.py`, which it imports. Every command takes remote names as `NAME`, `osdf:///fno4hic/NAME` or `/fno4hic/NAME`.

### On a Mac

The [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) (0.2.0 or later) has the tool as a command, `glacier-osdf`, with the same commands and options, and `upload_follow.py` as `glacier-upload-follow`. They run in the wheel's environment, which has pelicanfs and google-crc32c: no checkout, no environment in `~/.cache/js_osdf`, nothing to install.

```bash
source ~/.venvs/glacier-1.4.0/bin/activate
glacier-osdf ls test                                    # as ./js_osdf.py ls test below
glacier-osdf download AuAu_c1 --what h5 --to ~/data
glacier-osdf login                                      # once, for uploads
glacier-upload-follow ~/glacier-work/production/prod_jet/out AuAu_c1 --follow
```

In the examples below, `glacier-osdf` stands for `./js_osdf.py` on the Mac.

## Browsing

```bash
./js_osdf.py ls                                  # the top level
./js_osdf.py ls test                             # a folder
./js_osdf.py ls test -r                          # every file below it
./js_osdf.py ls AuAu_c1 --what h5                # a production's files of one kind, with sizes
./js_osdf.py du                                  # space per top-level folder, and the total
./js_osdf.py du AuAu_c1 -d 2 --sort size         # below a folder, two levels, largest first
```

`AuAu_c1` stands for a production folder; `ls` shows what is there.

## Downloading

```bash
./js_osdf.py download AuAu_c1 --what h5 --to /scratch            # -> /scratch/AuAu_c1/
./js_osdf.py download AuAu_c1 --what root --to /scratch          # only the ROOT files
./js_osdf.py download 'AuAu_c1/*_000[1-5]_*' --to /scratch/few   # a pattern (quoted): a few jobs
./js_osdf.py download AuAu_c1 --what h5 --to /scratch --dry-run  # what would come, and how much
```

The kinds go by file name:

| `--what`        | files                                                                              | for                                                                                                                   |
| --------------- | ---------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `h5`            | `<stem>_particlize.h5`, `<stem>_hadrons_*.h5`, the hadronization logs              | the hadron analyses: HadronFileReader needs the particlize files next to the hadron files, and `h5` brings them along |
| `root`          | `<stem>_hadrons.root`, `<campaign>_campaign.root`                                  | ROOT analyses alone: complete on their own                                                                            |
| `pair`          | `<stem>.h5`, the hydro (~0.17–0.29 GB per event), with its `.json`, `.xml`, `.log` | the hydro, the wake observables, FNO training                                                                         |
| `all` (default) | everything in the folder                                                           |                                                                                                                       |

- **Resumable and checked.** Files already there with the same size and CRC32C are skipped, so an interrupted download finishes when the command runs again. Each file is written as `<file>.part` and renamed only when its size and checksum are right.
- **Where they go:** a folder to `--to/<folder>/`, files and patterns to `--to/<file>`.
- `-j N` transfers N files at once (default 4). Measured: ~69 MB/s down from a workstation.
- `--what` takes a comma list (`h5,root`).

## Reading files in place

In the [analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md) (pelicanfs is installed by default), in the production container and in the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) (from 0.2.0), `osdf://` paths can be read without downloading: pelicanfs finds a cache for the path and reads by byte ranges, so only the parts asked for travel. Both examples read public test files and run as they are:

```python
import uproot
c = uproot.open("osdf:///fno4hic/test/AuAu_0_10_jet_pth10-40_eta06_c1/pth10-40_eta06_c1_campaign.root")
sigma = c["windows"].arrays(["sigma_mb"], library="np")["sigma_mb"]   # the pT-hat windows' cross sections

import fsspec, h5py, hdf5plugin                   # hdf5plugin: the Blosc filter of the HDF5 files
fs = fsspec.filesystem("osdf")
with fs.open("/fno4hic/test/h5_read_test/AuAu_0_10_jet_st1_t000_0001_hadrons_bulk_jet.h5", "rb",
             cache_type="blockcache", block_size=2**20) as fo, h5py.File(fo, "r") as f:
    so = f["hadrons/sample_offsets"][:]
    p = f["hadrons/p"][so[3]:so[4]]               # one oversample's momenta (E, px, py, pz)
```

- **Pass `cache_type="blockcache", block_size=2**20`** for HDF5: fsspec's default read-ahead re-fetches overlapping ranges when HDF5 jumps back to its metadata. With 1 MB blocks, one oversample of a 100 MB hadron file moved 6.3 MB instead of 31.5 MB.
- **Time:** the first open in a process takes ~1–1.5 s (pelicanfs finds a cache); after that, one oversample ~0.1–0.2 s.
- **When to download instead:** for whole productions and for anything read more than once (in place, every pass goes over the network again). `HadronFileReader`, ParticlizeFile, `glacier-to-root` and the scripts of glacier-analysis take local paths only.
- Inside the production container the `pelican` command line does the same for single files: `pelican object get osdf:///fno4hic/… /work/…`.
- **`AttributeError: 'Client' object has no attribute 'info'`** (or `list_files`): pelicanfs up to 1.5.0 does not work with aiowebdav2 1.x (released 2026-11-02), so environments installed since then cannot open `osdf://` URLs in uproot or list folders. Fix: `pip install "aiowebdav2<1"`. pyglacier's extras pin it.
- A first, hands-on look at pelicanfs (browsing, uproot, h5py, downloading) is [tutorial 01](https://glacier-hic.github.io/glacier/tutorials/pyjetscape/01_check_setup/index.md), section 2.

What the files hold and how to read them: [What a production writes](https://glacier-hic.github.io/glacier/analysis/files/index.md), [Hadrons](https://glacier-hic.github.io/glacier/analysis/hadrons/index.md), [ROOT and C++](https://glacier-hic.github.io/glacier/analysis/root/index.md).

## Uploading

Writing to `/fno4hic` needs write access to the namespace: a browser login, or a bearer token. **Whatever is uploaded can be read by everyone.**

```bash
./js_osdf.py login              # once: prints a link; log in and approve in any browser
./js_osdf.py status             # who, the scopes, the time left of the token and the login
./js_osdf.py upload /data/AuAu_c1 --what h5 --dry-run       # what would go
./js_osdf.py upload /data/AuAu_c1 --what h5                 # -> osdf:///fno4hic/AuAu_c1/
./js_osdf.py upload /data/out --what root --as AuAu_pth10-40_v1   # another folder name
./js_osdf.py rm -r AuAu_c1 --dry-run                         # what would be removed
```

- **The login** lasts until the issuer refuses a renewal; since 2026-12 it doesn't say when. Each renewal hands out a new refresh token, and Pelican's default lifetime is 7 days, so `status` shows that estimate after the last renewal (the origin may set another; before 2026-12 it was 15 days from the login). Log in afresh before a long run, and again if a renewal is refused. It is kept in `~/.config/js_osdf/web/` and used by every later command. Each renewal replaces its refresh token, and the issuer revokes the login if an old one is used again: log in on each machine, don't copy the file. `logout` revokes it. A bearer token works too (`--token-file`, `$BEARER_TOKEN_FILE`, …).
- **Uploads** of a directory go to `osdf:///fno4hic/[PREFIX/]<directory name>/` (`--as NAME` for another name, `--prefix` for a parent folder). Only the files directly in the directory are sent, not its subdirectories: upload `gpu0/`, `gpu1/` or `t000/`, … one by one (with `--as CAMPAIGN/gpu0`) or use `upload_follow.py` below.
- **Unfinished files are left out:** HDF5 files whose `complete` attribute is false (a job still writing) and `*.part` files.
- **Checked:** Pelican reports sizes but no checksums, so after each upload `js_osdf.py` checks the size at the origin and records size and CRC32C in a manifest in the remote folder; downloads are checked against it. Don't run two uploads into the same folder at once.
- **`rm`** asks first (`--yes` doesn't; `--dry-run` lists all). Removed files can't be brought back.

Measured: ~80 MB/s up from a workstation, 4 or 8 files at once alike.

### Uploading while a production runs

A campaign can write faster than a local disk holds. [`tools/upload_follow.py`](https://github.com/glacier-hic/glacier/blob/main/tools/upload_follow.py) uploads each job as soon as its `<stem>.json` says complete and, if asked, deletes the local copies after a verified upload, so the local disk no longer limits the campaign:

```bash
tools/upload_follow.py /data/AuAu_a AuAu_a                      # one pass, upload only
tools/upload_follow.py /data/AuAu_a AuAu_a --follow --delete pair   # while the campaign runs
tools/upload_follow.py /data/PbPb_dj PbPb_dj --follow --delete hadrons --keep-free 100G
                                       # a --hadrons-only campaign on a small disk
touch /data/AuAu_a/.upload_final       # when the campaign is done: a last pass, then it exits
```

| option             |                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--delete KINDS`   | after a verified upload, delete the local files of these kinds, a comma list (default `none`): `pair` (`<stem>.h5`, the hydro), `particlize`, `surfaces`, `hadrons` (every `<stem>_hadrons_*.h5`: `bulk_jet`, `bulk_bg`, `jet_frag`, `extra_frag`, …), `primaries` (`*_primary.h5`), `inline`, `root`, `hepmc`, `other`; the aliases `all` (= `pair,particlize`, as before GLACIER 1.2.0) and `data` (every kind) |
| `--keep-free SIZE` | with `--delete`: delete only while the disk has less than SIZE free, the oldest uploads first                                                                                                                                                                                                                                                                                                                     |
| `--verify-every N` | before deleting, download every Nth file and compare it byte by byte (default 20; 0: never)                                                                                                                                                                                                                                                                                                                       |
| `--follow`         | repeat every `--interval` s (default 60) until `OUTBASE/.upload_final` appears or `--follow-pid` ends                                                                                                                                                                                                                                                                                                             |

- **What goes up:** every file of a finished job, whatever the job wrote: the pair, particlize and hadron files (all of `<stem>_hadrons_*.h5`, the primaries), `<stem>_inline_*.h5`, `<stem>_surfaces.h5`, ROOT and HepMC files named after the stem, the `.json`, `.log`, `.xml`. Files written later next to a finished job (`hadronize.py`'s, `glacier-to-root`'s) go up once they appear; a changed file goes up again. Files of a job that has not finished never go up; files of no job (`run_jobs.campaign`, `<campaign>_campaign.root`, …) in the last pass.
- **Verified** means: the origin holds a file of the local size, the manifest's CRC32C matches the local file, and every Nth file was downloaded and compared. The `.json`, `.log` and `.xml` files are never deleted (`run_jobs.sh` needs the `.json` to skip finished jobs).
- **It runs on the host**, next to Docker or on a node that sees a SLURM campaign's directories, from a glacier checkout (on a Mac with the Mac wheel: `glacier-upload-follow`, no checkout); any directory of `run_jobs.sh` output directories works (`OUTBASE/<sub>/` → `REMOTE/<sub>/`), and so does one `run_jobs.sh` output directory itself (a one-GPU machine: `OUTDIR/` → `REMOTE/`). Its state survives restarts (`OUTBASE/upload_state.json`, log in `OUTBASE/upload.log`).
- **With `launch_2gpu.sh`**, `--upload REMOTE --delete pair` starts it with the campaign ([Clusters](https://glacier-hic.github.io/glacier/run/clusters/#several-gpus-in-one-machine)). `launch_2gpu.sh --upload` refuses to start without a login.
- Hadronization output is uploaded afterwards: `js_osdf.py upload OUTBASE/gpu0 --as REMOTE/gpu0 --what h5,root`.

**What to move where.** The particlize files are self-contained (surfaces, partons, shower initiators), so hadronization on another cluster and the analysis need only `--what h5`; the large pair files (`--what pair`) only go where the hydro is used, e.g. FNO training.

## Google Cloud Storage

[`js_gcs.py`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/js_gcs.py), next to `js_osdf.py`, has the same commands and options for a Google Cloud Storage bucket (default `gs://test_fno`). The bucket is not public: reading and writing need a service-account JSON key (`--key-file`, `$JS_GCS_KEY_FILE` or `$GOOGLE_APPLICATION_CREDENTIALS`). The analysis environment reads `gs://` paths with `--with-gcs`.

```bash
./js_gcs.py upload /data/AuAu_a --what pair -j 8     # -> gs://test_fno/AuAu_a/
./js_gcs.py download AuAu_a --what root --to /scratch
```

On a Mac with the Mac wheel the command is `glacier-gcs`. Unlike `glacier-osdf` it keeps its own environment in `~/.cache/js_gcs` (google-cloud-storage is not in the wheel), made on its first run.

All options, credentials and the tests: [`tools/remote_transfer/README.md`](https://github.com/glacier-hic/glacier/blob/main/tools/remote_transfer/README.md).

## Next steps

- [Analysis environment](https://glacier-hic.github.io/glacier/install/analysis-env/index.md): the venv that reads these files, with pelicanfs; on a Mac the [Mac wheel](https://glacier-hic.github.io/glacier/install/mac/index.md) reads them too.
- [Notebooks](https://glacier-hic.github.io/glacier/analysis/notebooks/index.md): `oo_analysis.ipynb` streams the O+O test files from the OSDF.
