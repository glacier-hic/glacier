"""
python/pyglacier/rechunk_h5.py

Rewrite evolution HDF5 files with one tau frame per chunk, ``(1, 4, nx, ny, neta, 1)``, the
layout glacier's writers produce. A reader that asks for a few frames, a crop or one channel
then decompresses only those. Files that store a whole event per chunk (the FNO4d data
files, fast_data and FastHydro output, files converted from ROOT) decompress the whole event
for any read.

    python -m pyglacier.rechunk_h5 data/dAu_25ev_mb.h5 -o data/rechunked/
    python -m pyglacier.rechunk_h5 run*/*.h5 --in-place
    python -m pyglacier.rechunk_h5 FILE --compression lzf --dry-run

Every stored 6-D evolution (``arr``, ``arr_bg``, ``arr_bg_store``) is rewritten event by event
(memory: one event) with ``--compression`` (default: the writers' default, Blosc-zstd with
byte shuffle); frames after an event's last non-zero frame are left unwritten (they read as
0, as in the writers' files). The datasets keep their attributes; ``compression`` names the
new filter, ``tau_axis`` is set. Row views (``arr_bg`` over ``arr_bg_store``) are rebuilt over
the rechunked store. Everything else -- root attributes, freeze-out vectors, ``diag/``,
``source/``, ``shower/`` -- is copied unchanged. ``--in-place`` writes ``<file>.rechunk.part``
and replaces the file at the end. Files whose evolutions are already one frame per chunk are
skipped unless ``--force``.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

from .fno_h5_writer import write_row_view
from .h5_compression import DEFAULT, h5_filter_kwargs, tag_dataset

__all__ = ["frame_chunked", "rechunk", "main"]

_TAU_AXIS = 5


def _evolutions(f):
    """(stored 6-D datasets, row views) of an open file."""
    import h5py

    stored, views = [], []
    for name, obj in f.items():
        if isinstance(obj, h5py.Dataset) and obj.ndim == 6:
            (views if obj.is_virtual else stored).append(name)
    return stored, views


def frame_chunked(f) -> bool:
    """True if every stored evolution of the open file is one tau frame per chunk."""
    stored, _ = _evolutions(f)
    return all(f[n].chunks is not None and f[n].chunks[0] == 1 and f[n].chunks[-1] == 1
               for n in stored)


def _copy_evolution(src, dst_file, name, kw, label):
    n, nf, nx, ny, ne, nt = src.shape
    d = dst_file.create_dataset(name, src.shape, dtype=src.dtype,
                                maxshape=(None, nf, nx, ny, ne, None),
                                chunks=(1, nf, nx, ny, ne, 1), fillvalue=0, **kw)
    for k, v in src.attrs.items():
        d.attrs[k] = v
    tag_dataset(d, label)
    d.attrs["tau_axis"] = _TAU_AXIS
    for e in range(n):
        ev = src[e]
        live = np.flatnonzero(np.abs(ev).reshape(-1, nt).max(axis=0) > 0)
        if live.size:
            last = int(live[-1]) + 1
            d[e, ..., :last] = ev[..., :last]
    return d


def rechunk(src, dst, *, compression=DEFAULT, force=False, verbose=True) -> bool:
    """Write ``src`` to ``dst`` with frame chunks; False (nothing written) if ``src`` is
    already frame-chunked and not ``force``. ``dst`` may equal ``src`` (in place)."""
    import h5py

    try:
        import hdf5plugin  # noqa: F401  (Blosc, to read and to write)
    except ImportError:
        pass
    src, dst = Path(src), Path(dst)
    with h5py.File(src, "r") as fi:
        if frame_chunked(fi) and not force:
            if verbose:
                print(f"  skip     {src} (already one frame per chunk)")
            return False
        part = dst.with_name(dst.name + ".rechunk.part")
        t0 = time.perf_counter()
        kw, label = h5_filter_kwargs(compression)
        stored, views = _evolutions(fi)
        with h5py.File(part, "w") as fo:
            for k, v in fi.attrs.items():
                fo.attrs[k] = v
            for name, obj in fi.items():
                if name in stored:
                    _copy_evolution(obj, fo, name, kw, label)
                elif name not in views:
                    fi.copy(obj, fo, name=name)
            for name in views:
                v = fi[name]
                store, rows = str(v.attrs["row_view_of"]), str(v.attrs["row_view_rows"])
                nv = write_row_view(fo, name, store, rows)
                for k, val in v.attrs.items():
                    if k not in nv.attrs:
                        nv.attrs[k] = val
    os.replace(part, dst)
    if verbose:
        print(f"  rechunk  {src} -> {dst}  ({src.stat().st_size / 2**20:.0f} -> "
              f"{dst.stat().st_size / 2**20:.0f} MiB, {label}, "
              f"{time.perf_counter() - t0:.1f} s)")
    return True


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m pyglacier.rechunk_h5",
                                description="Rewrite evolution HDF5 files with one tau frame "
                                            "per chunk.")
    p.add_argument("paths", nargs="+", help="HDF5 files")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("-o", "--outdir", help="write the rechunked files here (same names)")
    g.add_argument("--in-place", action="store_true", help="replace each file")
    p.add_argument("--compression", default=DEFAULT,
                   help=f"filter spec for the evolutions (default {DEFAULT}; lzf, gzip:4, none)")
    p.add_argument("--force", action="store_true", help="also files already frame-chunked")
    p.add_argument("--dry-run", action="store_true", help="say what would be done")
    a = p.parse_args(argv)
    import h5py

    for s in a.paths:
        s = Path(s)
        d = s if a.in_place else Path(a.outdir) / s.name
        if a.dry_run:
            with h5py.File(s, "r") as f:
                todo = a.force or not frame_chunked(f)
                stored, views = _evolutions(f)
                chunks = {n: f[n].chunks for n in stored}
            print(f"  {'rechunk' if todo else 'skip   '}  {s} -> {d}  {chunks}"
                  + (f", views {views}" if views else ""))
            continue
        if not a.in_place:
            d.parent.mkdir(parents=True, exist_ok=True)
            if d.resolve() == s.resolve():
                sys.exit(f"{s}: -o points at the file itself; use --in-place")
        rechunk(s, d, compression=a.compression, force=a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
