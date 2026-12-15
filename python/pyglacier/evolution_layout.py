"""
python/pyglacier/evolution_layout.py

The layout of glacier's hydro-evolution HDF5 files (the FNO4d schema), in one place: which
datasets hold which evolution, their freeze-out vectors, the grid attributes, the freeze-out
convention, and the shared-background views. Facts about the files only -- no reading
policy (batches, caches, windows): that belongs to the readers, :class:`pyglacier.pair_h5.PairFile`
here and glacier-ml-fno's ``EvolutionArray``.

The writers (:class:`pyglacier.fno_h5_writer.FnoH5Writer`, ``H5BulkWriter``,
``PairH5Writer``) produce this layout; ``tests/pyglacier/test_evolution_layout.py`` writes a
small file with each and reads it back through this module, so a format change shows up
there first. Pure h5py and numpy.

Evolutions
----------
``arr``     the evolution of a hydro file, or the jet leg of a pair file
``arr_bg``  the background leg of a pair file: the same initial condition, no jet

Both are ``(nevents, 4, nx, ny, neta, ntau)``, channels (e, vx, vy, vz); ``key="both"``
stands for ``("arr_bg", "arr")``, read interleaved event by event. Each has its own
freeze-out vectors (:func:`freezeout_names`).

Shared backgrounds (``bg_layout = "shared"``): with X-SCAPE's setReuseHydro several jet
events share one background. ``arr_bg_store`` then holds each background once, in the row
of its first event, ``arr_bg_rows`` maps every event to its row, and ``arr_bg`` is a virtual
dataset (a *row view*, attributes ``row_view_of`` and ``row_view_rows``) that reads like
the full layout. Read ``arr_bg``, never the store. ``diag/bg_id`` names, per event, the
event that owns its background (:func:`background_ids`, :func:`unique_bg_indices`).

Freeze-out convention (root attribute ``freezeout_convention_id``)
------------------------------------------------------------------
``frames_written``   ``ntau_freezeout`` = the frames that hold fluid (glacier's writers)
``legacy_plus_one``  one more than that (RootBulkWriter, fast_data, the FNO4d data files);
                     also what a file without the attribute is taken to be
:func:`live_frames` gives the frames that hold fluid either way; after them every frame of
the event is zero.
"""

from __future__ import annotations

import numpy as np

from .fno_h5_writer import SCALAR_KEYS

__all__ = ["DEFAULT_KEY", "BOTH_KEYS", "GRID_KEYS", "FREEZEOUT_CONVENTIONS",
           "resolve_keys", "resolve_unique_bg", "key_label", "freezeout_names",
           "freezeout_convention", "freezeout_offset", "live_frames", "grid",
           "evolution_names", "check_evolution", "background_ids", "unique_bg_indices"]

DEFAULT_KEY = "arr"
#: what ``key="both"`` reads: the background leg, then the jet leg of each event
BOTH_KEYS = ("arr_bg", "arr")
#: the root attributes that describe the grid (FNO4d's ``_SCALAR_KEYS``)
GRID_KEYS = tuple(SCALAR_KEYS)
#: freezeout_convention_id -> what ntau_freezeout counts beyond the frames that hold fluid
FREEZEOUT_CONVENTIONS = {"frames_written": 0, "legacy_plus_one": 1}
_REPAD = "python -m pyglacier.repad_h5"


# ────────────────────────────────────────────────────── choosing evolutions
def resolve_keys(key) -> tuple:
    """A key as given in a config -> the tuple of evolutions to read.

    ``"arr"`` -> ``("arr",)``; ``"both"`` -> :data:`BOTH_KEYS`; a list -> as given."""
    if isinstance(key, str):
        return BOTH_KEYS if key == "both" else (key,)
    keys = tuple(str(k) for k in key)
    if not keys:
        raise ValueError("h5_key: no evolution dataset given")
    if "both" in keys:
        raise ValueError("h5_key: 'both' stands for [arr_bg, arr]; do not list it with others")
    if len(set(keys)) != len(keys):
        raise ValueError(f"h5_key: {list(keys)} names a dataset twice")
    return keys


def resolve_unique_bg(keys, unique_bg) -> tuple:
    """One bool per key: keep only the events that own their background.

    None = on for ``arr_bg``, off otherwise; a bool applies to every key; a dict
    ``{key: bool | None}`` sets it per key (keys it leaves out follow the None rule)."""
    def default(k):
        return k == "arr_bg"

    if isinstance(unique_bg, dict):
        unknown = set(unique_bg) - set(keys)
        if unknown:
            raise ValueError(f"unique_bg: {sorted(unknown)} are not among h5_key {list(keys)}")
        return tuple(default(k) if unique_bg.get(k) is None else bool(unique_bg[k])
                     for k in keys)
    if unique_bg is None:
        return tuple(default(k) for k in keys)
    return tuple(bool(unique_bg) for _ in keys)


def key_label(keys) -> str:
    """A readable name of a key tuple: ``"arr_bg"`` or ``"arr_bg+arr"``."""
    return "+".join(keys)


def freezeout_names(key) -> tuple:
    """(ntau_freezeout name, tau_freezeout name) of evolution ``key``.

    ``arr`` -> no suffix; ``arr_bg`` -> ``_bg``; any other key K -> ``_K``."""
    if key == "arr":
        suffix = ""
    elif key.startswith("arr_"):
        suffix = key[3:]
    else:
        suffix = "_" + key
    return f"ntau_freezeout{suffix}", f"tau_freezeout{suffix}"


# ────────────────────────────────────────────────────── freeze-out, grid
def _str(v):
    return v.decode() if isinstance(v, bytes) else str(v)


def freezeout_convention(attrs) -> str:
    """The file's freeze-out convention (see the module docstring); ``attrs`` is a file's
    root attributes or a dict of them."""
    cid = _str(attrs.get("freezeout_convention_id", "legacy_plus_one"))
    if cid not in FREEZEOUT_CONVENTIONS:
        raise ValueError(f"unknown freezeout_convention_id {cid!r} "
                         f"(known: {', '.join(FREEZEOUT_CONVENTIONS)})")
    return cid


def freezeout_offset(attrs) -> int:
    """What ``ntau_freezeout`` counts beyond the frames that hold fluid: 0 or 1."""
    return FREEZEOUT_CONVENTIONS[freezeout_convention(attrs)]


def live_frames(f, key=DEFAULT_KEY, events=None):
    """The frames of evolution ``key`` that hold fluid, per event, from its
    ``ntau_freezeout`` and the file's convention, clipped to [0, ntau]; ``events`` selects
    file-local events (default all). None if the file has no freeze-out vector for ``key``
    (then derive it from the data)."""
    n_name, _ = freezeout_names(key)
    if n_name not in f:
        return None
    n = np.asarray(f[n_name][:], dtype=np.int64)
    nev, ntau = f[key].shape[0], f[key].shape[-1]
    if n.shape[0] < nev:                       # vectors shorter than arr: unwritten events
        n = np.concatenate([n, np.zeros(nev - n.shape[0], np.int64)])
    live = np.clip(n[:nev] - freezeout_offset(f.attrs), 0, ntau)
    return live if events is None else live[np.asarray(events, dtype=np.int64)]


def grid(attrs) -> dict:
    """The grid attributes present (:data:`GRID_KEYS`), as plain Python numbers."""
    out = {}
    for k in GRID_KEYS:
        if k in attrs:
            v = attrs[k]
            out[k] = v.item() if isinstance(v, np.generic) else v
    return out


# ────────────────────────────────────────────────────── evolutions present, views
def evolution_names(f) -> list:
    """The 6-D evolutions of an open file that can be read as a key. Leaves out the
    stores behind row views (``arr_bg_store``): read the view."""
    import h5py

    stores = {_str(f[k].attrs["row_view_of"]) for k in f
              if isinstance(f[k], h5py.Dataset) and "row_view_of" in f[k].attrs}
    return [k for k in f if isinstance(f[k], h5py.Dataset) and f[k].ndim == 6
            and k not in stores]


def check_evolution(f, path, key):
    """Raise if ``key`` is not a readable evolution of the open file ``f``.

    KeyError: missing (lists the evolutions present). ValueError: ``key`` is the store
    behind a row view, or a row view out of step with its store (a file whose writer did
    not finish, or a store resized by a tool that does not rebuild views)."""
    if key not in f:
        raise KeyError(f"{path} has no dataset '{key}' (evolutions here: {evolution_names(f)})")
    ds = f[key]
    for k in evolution_names(f):
        if _str(f[k].attrs.get("row_view_of", "")) == key:
            raise ValueError(
                f"{path}: '{key}' is the store behind the row view '{k}' (bg_layout "
                f"= 'shared'); only the rows of first use are written. Read '{k}'.")
    store = ds.attrs.get("row_view_of")
    if store is not None and _str(store) in f:
        st = f[_str(store)]
        if tuple(st.shape[1:]) != tuple(ds.shape[1:]):
            raise ValueError(
                f"{path}: the row view '{key}' {tuple(ds.shape[1:])} does not match its "
                f"store '{_str(store)}' {tuple(st.shape[1:])}. Rebuild it with "
                f"`{_REPAD} FILE` (fno_h5_writer.refresh_row_views).")


def background_ids(f, n):
    """File-local index of the event that owns each event's background, (n,) float64.

    From ``diag/bg_id``; for a shared-layout file without it, from ``arr_bg_rows`` (the
    store row is the owner's index). NaN where neither says (diag not written for that
    event). None if the file records no background sharing (fast_data / FastHydro files,
    glacier files without hydro reuse)."""
    if "diag" in f and "bg_id" in f["diag"]:
        bg = np.asarray(f["diag"]["bg_id"][:n], dtype=np.float64)
    elif "arr_bg_rows" in f:
        bg = np.asarray(f["arr_bg_rows"][:n], dtype=np.float64)
        bg[bg < 0] = np.nan
    else:
        return None
    if bg.shape[0] < n:                        # diag shorter than arr: missing -> NaN
        bg = np.concatenate([bg, np.full(n - bg.shape[0], np.nan)])
    return bg


def unique_bg_indices(f, n):
    """File-local indices of the events that own their background, or None ("keep all":
    the file records no sharing). An event whose bg_id is NaN is kept."""
    bg = background_ids(f, n)
    if bg is None:
        return None
    idx = np.arange(n)
    return idx[np.isnan(bg) | (bg == idx)]
