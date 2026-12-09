"""
pyglacier.pair_file -- read the hydro pair files: one job's (PairFile) or a campaign's
(PairFileReader).  Also importable from pyglacier.pair_h5, whose PairH5Writer writes them.

A pair file holds every event twice: the jet leg (``arr``, the medium with the jet's
droplets) and the background leg (``arr_bg``, the same initial condition without them), so
``arr - arr_bg`` is the jet's effect on the medium.  MUSIC pairs (run_prod_jet.py) and
FastHydro pairs have the same layout; the reader handles what differs between them (the
freeze-out convention, where the EoS lives).

    from pyglacier.pair_h5 import PairFile

    with PairFile("out/AuAu_0_10_jet_seed0001.h5") as p:
        x, y, eta, tau = p.grid()            # cell centres [fm], proper times [fm/c]
        k = p.live(0) - 1                    # the last frame where both legs live
        de = p.diff(0, k)                    # e(jet) - e(bg) [GeV/fm^3], (nx, ny, neta)
        jet = p.frame(0, k)                  # (4, nx, ny, neta): e, vx, vy, vz
        bg = p.frame(0, k, leg="bg")
        T = p.temperature(jet[0])            # e -> T [GeV] with the file's EoS
        d = p.droplets(0)                    # (M, 8): tau, x, y, eta, E, px, py, pz
        p.deposited_energy(0)                # = d[:, 4].sum()

    from pyglacier.pair_h5 import PairFileReader

    with PairFileReader("/path/to/campaign") as r:     # every pair file in there
        for g in r.events():                           # global event numbers
            p, i = r.pair(g)                           # its PairFile and its event in it
            ...

From the hadron side, ``HadronFileReader.event_info(g).pair()`` gives the PairFile of the
event's job (the particlize file records its name); ``info.local_event`` is the event in it.

What a PairFile answers:

  grid(), x, y, eta, tau     the output grid (cell centres) and the frames' proper times
  frame(i, k, leg, channel)  one frame of one leg ("jet" = arr, "bg" = arr_bg), read alone
  diff(i, k, channel)        jet - bg in float64 (channel 0 = e; 1..3 = vx, vy, vz)
  live(i), live_leg(i, leg)  frames with fluid: both legs (where the difference is a wake), or
                             one; after a leg froze out its frames are zero
  tau_freezeout(i, leg)      a leg's freeze-out time [fm/c]
  droplets(i)                the liquefier's droplets (source/droplets), columns
                             ``droplet_columns``; deposited_energy(i) their energy [GeV]
  diag(name)                 a diag/ dataset, all events (E_droplets, pthat, n_coll, ...)
  showers(i)                 (partons, vertices, initiators) of shower/, see pyglacier.showers
  temperature(e), eos_table()  e -> T with the file's EoS: MUSIC's hotQCD table for the
                             ``eos`` attribute (9 or 91), or a FastHydro file's own eos/ group

The MUSIC hotQCD tables are found as glacier-analysis finds them: ``eos_table=`` (a table or
its directory), $MUSIC_EOS_TABLE (a table or a directory; the table of the file's EOS is
taken from its directory), the production's build (``prod_build``), then this install's build
(pyglacier.paths.build_dir()).

Frames are read one at a time (a frame is one chunk, ~2 MB on the production grid); the
datasets stay open with a chunk cache, so stepping through frames does not re-open them.
Needs h5py (and hdf5plugin for Blosc-compressed files).
"""

from __future__ import annotations

import glob
import os
import re

import numpy as np

__all__ = ["PairFile", "PairFileReader", "EOS_TABLES", "find_eos_table", "file_eos",
           "LEGS"]

#: MUSIC's hotQCD tables per <EOS> (music/src/eos_hotQCD.cpp): columns e, P, s, T
EOS_TABLES = {"9": "hrg_hotqcd_eos_binary.dat", "91": "hrg_hotqcd_eos_SMASH_binary.dat"}
#: the two legs and their datasets
LEGS = {"jet": ("arr", "ntau_freezeout", "tau_freezeout"),
        "bg": ("arr_bg", "ntau_freezeout_bg", "tau_freezeout_bg")}


def _str(v):
    return v.decode() if isinstance(v, bytes) else str(v)


def file_eos(attrs) -> str:
    """The MUSIC EOS a pair file was made with: its ``eos`` attribute, else the number in
    ``eos_kind`` (files before the attribute were all EOS 9)."""
    v = _str(attrs.get("eos", "")).strip()
    if v:
        return v
    m = re.search(r"EOS (\d+)", _str(attrs.get("eos_kind", "")))
    return m.group(1) if m else "9"


def find_eos_table(attrs, eos_table=None) -> str:
    """The path of MUSIC's hotQCD table for a pair file's EOS (see the module's docstring for
    where it is looked for); FileNotFoundError if there is none, ValueError if ``eos_table``
    names another EOS's table."""
    eos = file_eos(attrs)
    if eos not in EOS_TABLES:
        raise ValueError(f"the file ran MUSIC EOS {eos}: no hotQCD table for it "
                         f"(known: {sorted(EOS_TABLES)})")
    want = EOS_TABLES[eos]

    def in_dir(p):
        if not p:
            return None
        p = os.path.expanduser(str(p))
        return os.path.join(p if os.path.isdir(p) else os.path.dirname(p), want)

    if eos_table and not os.path.isdir(eos_table):
        if os.path.basename(eos_table) != want:
            raise ValueError(f"{eos_table} is not the table of the file's EOS {eos} ({want})")
        if not os.path.exists(eos_table):
            raise FileNotFoundError(eos_table)
        return str(eos_table)
    cands = [in_dir(eos_table), in_dir(os.environ.get("MUSIC_EOS_TABLE", "")),
             os.path.join(_str(attrs.get("prod_build", "")), "EOS", "hotQCD", want)
             if attrs.get("prod_build") else None]
    try:
        from . import paths
        cands.append(str(paths.build_dir() / "EOS" / "hotQCD" / want))
    except Exception:                                  # no tree, no build: not an error here
        pass
    for c in cands:
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError(f"MUSIC's hotQCD table {want} (EOS {eos}) not found: pass "
                            "eos_table= or set MUSIC_EOS_TABLE (a table or its directory)")


def _open_h5(path, max_cache_bytes):
    import h5py
    try:                                               # Blosc, the productions' default
        import hdf5plugin  # noqa: F401
    except ImportError:
        pass
    kw = {}
    with h5py.File(path, "r") as probe:                # one chunk (one frame) in the cache
        ds = probe["arr"]
        if ds.chunks is not None:
            nb = int(np.prod(ds.chunks)) * ds.dtype.itemsize
            if nb <= max_cache_bytes:
                kw = dict(rdcc_nbytes=int(nb * 2.3), rdcc_nslots=1009)
    return h5py.File(path, "r", **kw)


class PairFile:
    """One pair file (see the module's docstring): a path, or an open h5py.File (e.g. one
    streamed over HTTPS), which the PairFile then closes with itself.  ``eos_table``: MUSIC's
    hotQCD table or its directory, for :meth:`temperature`."""

    def __init__(self, path, *, eos_table=None, max_cache_bytes=1 << 30):
        if hasattr(path, "attrs") and hasattr(path, "id"):          # an open h5py.File
            self._f, self.path = path, str(path.filename)
        else:
            self.path = str(path)
            self._f = _open_h5(self.path, max_cache_bytes)
        f = self._f
        if "arr" not in f or "arr_bg" not in f:
            self._f.close()
            raise KeyError(f"{self.path} has no 'arr' and 'arr_bg': not a pair file")
        self.attrs = dict(f.attrs)
        a = self.attrs
        self._ds = {leg: f[d] for leg, (d, _, _) in LEGS.items()}
        self.nevents = int(f["arr"].shape[0])
        self.ntau = int(f["arr"].shape[-1])
        self.nx, self.ny, self.neta = int(a["nx"]), int(a["ny"]), int(a["neta"])
        self.x = float(a["x_min"]) + float(a["dx"]) * np.arange(self.nx)
        self.y = float(a["y_min"]) + float(a["dy"]) * np.arange(self.ny)
        self.eta = float(a["eta_min"]) + float(a["deta"]) * np.arange(self.neta)
        self.tau = float(a["tau_min"]) + float(a["dtau"]) * np.arange(self.ntau)
        self._ntau_fo = {leg: f[n][:] for leg, (_, n, _) in LEGS.items() if n in f}
        self._tau_fo = {leg: f[t][:] for leg, (_, _, t) in LEGS.items() if t in f}
        # MUSIC pairs count the frames written; fast_data / FastHydro files one more
        cid = _str(a.get("freezeout_convention_id", "legacy_plus_one"))
        self._fo_offset = 0 if cid == "frames_written" else 1
        self._eos_table = eos_table
        self._eos = None
        self._drop_off = None

    # ── the grid ──────────────────────────────────────────────────────────────────
    def grid(self):
        """(x, y, eta, tau): the cell centres [fm, fm, -] and the frames' proper times [fm/c]."""
        return self.x, self.y, self.eta, self.tau

    # ── frames ────────────────────────────────────────────────────────────────────
    def _leg(self, leg):
        if leg not in LEGS:
            raise ValueError(f"leg is 'jet' or 'bg', not {leg!r}")
        return self._ds[leg]

    def frame(self, event, itau, leg="jet", channel=None):
        """One frame of one leg: (4, nx, ny, neta) (e [GeV/fm^3], vx, vy, vz), or one channel
        of it (nx, ny, neta).  Only that frame is read."""
        ds = self._leg(leg)
        if channel is None:
            return ds[event, :, :, :, :, itau]
        return ds[event, channel, :, :, :, itau]

    def diff(self, event, itau, channel=0):
        """jet - bg for one channel of one frame (default e), in float64.  A wake only below
        :meth:`live`: after the background froze out it is the jet leg's whole medium."""
        return (self.frame(event, itau, "jet", channel).astype(np.float64)
                - self.frame(event, itau, "bg", channel).astype(np.float64))

    def live_leg(self, event, leg="jet"):
        """The frames of one leg that hold fluid (after them the leg's frames are zero)."""
        self._leg(leg)
        n = self._ntau_fo.get(leg)
        if n is None:
            return self.ntau
        return max(int(n[event]) - self._fo_offset, 0)

    def live(self, event):
        """The frames where BOTH legs hold fluid: the range where :meth:`diff` is the wake."""
        return min(self.live_leg(event, "jet"), self.live_leg(event, "bg"))

    def tau_freezeout(self, event, leg="jet"):
        """A leg's freeze-out time [fm/c]."""
        self._leg(leg)
        return float(self._tau_fo[leg][event])

    # ── source/, diag/, shower/ ───────────────────────────────────────────────────
    @property
    def droplet_columns(self):
        from .liquefier_io import DROPLET_COLUMNS
        if "source/droplets" in self._f:
            cols = self._f["source"].attrs.get("droplet_columns")
            if cols is not None:
                return tuple(_str(c) for c in cols)
        return tuple(DROPLET_COLUMNS)

    def droplets(self, event):
        """The droplets the jet leg received in event ``event``: (M, 8), columns
        :attr:`droplet_columns` (tau, x, y, eta, E, px, py, pz); (0, 8) without any."""
        if "source/droplets" not in self._f:
            return np.zeros((0, 8))
        if self._drop_off is None:
            self._drop_off = self._f["source/offsets"][:]
        o = self._drop_off
        return self._f["source/droplets"][o[event]:o[event + 1]]

    def deposited_energy(self, event):
        """The droplets' energy [GeV] (diag/E_droplets in MUSIC pairs)."""
        d = self.droplets(event)
        return float(d[:, self.droplet_columns.index("E")].sum()) if len(d) else 0.0

    def diag(self, name):
        """A diag/ dataset over all events, e.g. ``diag("E_droplets")[i]``."""
        if f"diag/{name}" not in self._f:
            have = sorted(self._f["diag"].keys()) if "diag" in self._f else []
            raise KeyError(f"{self.path}: no diag/{name} (has {have})")
        return self._f[f"diag/{name}"][:]

    @property
    def has_shower(self):
        return "shower/partons" in self._f

    def showers(self, event):
        """(partons, vertices, initiators) of the event's showers (shower/; columns in the
        group's attributes, as :mod:`pyglacier.showers` uses them), or None without them."""
        if not self.has_shower:
            return None
        g = self._f["shower"]
        out = []
        for name in ("partons", "vertices", "initiators"):
            off_name = {"partons": "parton_offsets", "vertices": "vertex_offsets",
                        "initiators": "initiator_offsets"}[name]
            if name not in g or off_name not in g:
                out.append(None)
                continue
            o = g[off_name]
            out.append(g[name][int(o[event]):int(o[event + 1])])
        return tuple(out)

    # ── the EoS ───────────────────────────────────────────────────────────────────
    def eos_table(self):
        """(e, P, s, T) arrays of the file's EoS (P or s None where the file stores none),
        sorted in e: a FastHydro file's eos/ group, else MUSIC's hotQCD table."""
        if self._eos is None:
            f = self._f
            if "eos/e_tab" in f and "eos/T_tab" in f:
                e, T = f["eos/e_tab"][:], f["eos/T_tab"][:]
                P = f["eos/p_tab"][:] if "eos/p_tab" in f else None
                o = np.argsort(e)
                self._eos = (e[o], None if P is None else P[o], None, T[o])
            else:
                kind = _str(self.attrs.get("eos_kind", "hotqcd")).lower()
                if "hotqcd" not in kind:
                    raise ValueError(f"{self.path}: EoS {kind!r} and no eos/ table in the file")
                path = find_eos_table(self.attrs, self._eos_table)
                t = np.fromfile(path, dtype="<f8").reshape(-1, 4)
                t = t[np.argsort(t[:, 0])]
                self._eos = tuple(t.T)
        return self._eos

    def temperature(self, e):
        """T [GeV] at energy density ``e`` [GeV/fm^3] (an array or a number), linear in the
        table; e = 0 (outside the fluid) gives the table's lowest T."""
        tab_e, _, _, tab_T = self.eos_table()
        return np.interp(np.asarray(e, dtype=np.float64), tab_e, tab_T)

    # ──────────────────────────────────────────────────────────────────────────────
    def __repr__(self):
        return (f"<PairFile {self.path}: {self.nevents} event(s), "
                f"{self.nx}x{self.ny}x{self.neta}, {self.ntau} frames>")

    def close(self):
        if self._f is not None and self._f.id.valid:
            self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _is_pair(path):
    import h5py
    try:
        with h5py.File(path, "r") as f:
            return "arr" in f and "arr_bg" in f
    except (OSError, KeyError):
        return False


class PairFileReader:
    """The pair files of a campaign, with one global event numbering (files in name order,
    events in file order), as :class:`pyglacier.hadrons_h5.HadronFileReader` numbers its
    events.  ``source``: a directory (its ``*.h5`` that are pair files), a glob pattern, or a
    list of paths.  One file is open at a time."""

    def __init__(self, source, *, eos_table=None):
        if isinstance(source, (list, tuple)):
            paths = [str(p) for p in source]
        elif os.path.isdir(str(source)):
            paths = sorted(glob.glob(os.path.join(str(source), "*.h5")))
        else:
            paths = sorted(glob.glob(str(source)))
        self.paths = [p for p in paths if _is_pair(p)]
        if not self.paths:
            raise FileNotFoundError(f"no pair files (arr and arr_bg) in {source!r}")
        import h5py
        self._n = []
        for p in self.paths:
            with h5py.File(p, "r") as f:
                self._n.append(int(f["arr"].shape[0]))
        self._first = np.concatenate([[0], np.cumsum(self._n)]).astype(np.int64)
        self._eos_table = eos_table
        self._open = (None, None)

    @property
    def n_events(self):
        return int(self._first[-1])

    def __len__(self):
        return self.n_events

    def events(self):
        return range(self.n_events)

    def locate(self, event):
        """global event -> (file index, event in that file)."""
        if not 0 <= event < self.n_events:
            raise IndexError(f"event {event} not in 0..{self.n_events - 1}")
        i = int(np.searchsorted(self._first, event, side="right") - 1)
        return i, int(event - self._first[i])

    def file(self, i):
        """The PairFile of file ``i`` (kept open until another one is asked for)."""
        if self._open[0] != i:
            if self._open[1] is not None:
                self._open[1].close()
            self._open = (i, PairFile(self.paths[i], eos_table=self._eos_table))
        return self._open[1]

    def pair(self, event):
        """global event -> (its PairFile, the event in it)."""
        i, local = self.locate(event)
        return self.file(i), local

    def close(self):
        if self._open[1] is not None:
            self._open[1].close()
        self._open = (None, None)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __repr__(self):
        return f"<PairFileReader {len(self.paths)} file(s), {self.n_events} event(s)>"


def pair_path_of(stem, pair_file=None):
    """The pair file of a production file: the particlize file's ``pair_file`` attribute
    (a name next to it), else ``<stem>.h5``."""
    if pair_file:
        return os.path.join(os.path.dirname(str(stem)), _str(pair_file))
    return f"{stem}.h5"

