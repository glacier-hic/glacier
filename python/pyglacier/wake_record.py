"""
pyglacier.wake_record -- a compact record of each jet event's wake: what a model of the wake is
trained on (glacier-hic/glacier-ml-wake).  ``run_prod_jet.py --wake-record`` writes it.

Per jet event the droplets MUSIC_2 got, the background fluid along each droplet's way, and the
wake's hadrons: the mean of iSS's samples on the jet leg's surface minus the background's, signed,
without sampling noise (``pyfnohydro3d.smooth_iss`` of glacier-contrib).  For some events the jet
leg is repeated with all droplets' four-momenta scaled, on the same background: the response to a
smaller and to a larger deposit.  A few 100 KB per event; the surfaces are not stored.

The file (HDF5), ``<stem>_wake.h5``::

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

``jet_hit_boundary`` = 1 (attribute of an event's group, and of a ``scaled/xS`` for that rerun):
MUSIC stopped this run at the edge of its grid, a part of the medium is missing and the wake is
wrong: leave it out (likewise ``bg_hit_boundary`` of an event, for all its runs).

An event's group is complete when it has the attribute ``written``.  The medium columns are the
energy density [GeV/fm^3] and the velocity relative to the Bjorken flow at that eta, (u^x, u^y,
tau u^eta) / u^tau: the same at every rapidity, and smooth between the cells, which the lab
velocity in ``fluid`` is not.  All zero outside MUSIC's grid.
"""

from __future__ import annotations

import time

import numpy as np

from .bulk_sources import framework_frames
from .liquefier_io import DROPLET_COLUMNS, FLUID_COLUMNS, droplet_fluid, droplets
from .pair_h5 import _hit_grid_boundary
from .showers import INITIATOR_COLUMNS

__all__ = ["FORMAT", "MEDIUM_COLUMNS", "AROUND", "MAP_STEP", "medium", "background_map", "surface_momentum", "smooth_class",
           "smooth_hadrons", "WakeRecordWriter"]

FORMAT = "glacier/wake_record"
#: 2: twice as many rapidity bins; the medium at twice as many places around, the six of
#: version 1 first
FORMAT_VERSION = 2
MEDIUM_COLUMNS = ("e", "vx", "vy", "veta")
#: (x, y, eta) steps from the fluid element where the medium is recorded too [fm, fm, 1]
AROUND = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 0.5], [0, 0, -0.5]])
AROUND = np.concatenate([AROUND, AROUND / 2])
#: the wake's rapidity bins: narrower than a jet core; and the points per bin that they need
Y_BIN, Y_POINTS = 0.25, 2
#: spacing of the recorded times [fm/c]
TAU_STEP = 0.2
#: about the cells of the background map: tau [fm/c], x and y [fm], eta; whole cells of the grid
MAP_STEP = (0.4, 1.0, 0.5)


def _at(frame, grid, points):
    """MEDIUM_COLUMNS at points (..., 3) from a frame (nx, ny, neta, 4) of (e, lab velocity),
    trilinear; zero outside the grid."""
    n = np.array(frame.shape[:3])
    low = np.array([grid.x_min, grid.y_min, grid.eta_min])
    step = np.array([grid.dx, grid.dy, grid.deta])
    f = (points - low) / step
    inside = ((f >= 0) & (f <= n - 1)).all(-1)
    i = np.clip(np.floor(f).astype(int), 0, n - 2)
    w = f - i
    out = np.zeros(points.shape[:-1] + (4,))
    for corner in np.ndindex(2, 2, 2):
        c = np.array(corner)
        j = i + c
        e, vx, vy, vz = np.moveaxis(frame[j[..., 0], j[..., 1], j[..., 2]].astype(float), -1, 0)
        eta = grid.eta_min + j[..., 2] * grid.deta
        ch, sh = np.cosh(eta), np.sinh(eta)
        boost = np.where(e > 0, 1 / (ch - vz * sh), 0)                    # u^t / u^tau
        cell = np.stack([e, vx * boost, vy * boost, (vz * ch - sh) * boost], -1)
        out += np.where(c, w, 1 - w).prod(-1)[..., None] * cell
    return np.where(inside[..., None], out, 0.0)


def _drift(fluid, tau):
    """d(x, y, eta)/dtau of the fluid element; zero where there is no fluid."""
    return fluid[..., 1:] / [1, 1, tau]


def medium(frames, grid, rows, tau_delay, tau_step=TAU_STEP):
    """The background along each droplet's way -> dict of tau, fixed, path, along, around (see
    the module).  ``frames``: indexable by time, each (nx, ny, neta, 4), read once in order;
    ``grid``: their pyglacier.bulk_sources.Grid; ``rows``: the droplets."""
    start = np.asarray(rows, dtype=float)[:, 1:4]
    deposit = np.asarray(rows, dtype=float)[:, 0] + tau_delay
    every = max(1, int(round(tau_step / grid.dtau)))
    x, slope, before = start.copy(), None, None
    out = {k: [] for k in ("tau", "fixed", "path", "along", "around")}
    for k in range(len(frames)):
        frame, tau = frames[k], grid.tau_min + k * grid.dtau
        if k:                       # Heun's step, from the deposit on; none outside the grid
            dt = np.clip(tau - np.maximum(deposit, before), 0, None)[:, None]
            guess = x + dt * slope
            x = x + dt * (slope + _drift(_at(frame, grid, guess), tau)) / 2
        here = _at(frame, grid, x)
        slope, before = _drift(here, tau), tau
        if k % every == 0:
            out["tau"].append(tau)
            out["fixed"].append(_at(frame, grid, start))
            out["path"].append(x)
            out["along"].append(here)
            out["around"].append(_at(frame, grid, x[:, None] + AROUND))
    return {k: np.asarray(v, dtype=np.float32) if k == "tau" else
            np.stack(v, 1).astype(np.float32) for k, v in out.items()}


def background_map(frames, grid, step=MAP_STEP):
    """The whole background in coarse cells -> dict of map (T, X, Y, ETA, 4), map_tau, map_x,
    map_y, map_eta (the cells' centres).  Of MEDIUM_COLUMNS the energy density is the mean over a
    cell's grid points, the velocity their mean weighted with the energy density.  Half
    precision.  ``frames``, ``grid`` as for :func:`medium`; ``step``: see MAP_STEP."""
    every, *n = (max(1, int(round(s / d))) if d else 1 for s, d in
                 zip((step[0], step[1], step[1], step[2]), (grid.dtau, grid.dx, grid.dy, grid.deta)))
    starts = [np.arange(0, size, k) for size, k in zip((grid.nx, grid.ny, grid.neta), n)]

    def cells(a):
        for axis, at in enumerate(starts):
            a = np.add.reduceat(a, at, axis=axis)
        return a

    points = cells(np.ones((grid.nx, grid.ny, grid.neta)))
    eta = grid.eta_min + np.arange(grid.neta) * grid.deta
    ch, sh = np.cosh(eta), np.sinh(eta)
    times = range(0, len(frames), every)
    out = np.empty((len(times),) + points.shape + (4,), np.float16)
    for t, k in enumerate(times):
        e, vx, vy, vz = np.moveaxis(np.asarray(frames[k], dtype=float), -1, 0)
        boosted = np.where(e > 0, e / (ch - vz * sh), 0)                  # e u^t / u^tau
        total = cells(e)
        some = np.where(total > 0, total, 1)
        out[t] = np.stack([total / points] + [cells(boosted * v) / some for v in
                                              (vx, vy, vz * ch - sh)], -1)
    centre = [low + d * (at + np.minimum(at + k, size) - 1) / 2 for low, d, at, k, size in
              zip((grid.x_min, grid.y_min, grid.eta_min), (grid.dx, grid.dy, grid.deta), starts, n,
                  (grid.nx, grid.ny, grid.neta))]
    return {"map": out, "map_tau": grid.tau_min + grid.dtau * np.array(times),
            **{f"map_{name}": c for name, c in zip(("x", "y", "eta"), centre)}}


def surface_momentum(cells):
    """The four-momentum (E, px, py, pz) [GeV] through a surface (N, 32),
    particlize_h5.SURFACE_COLUMNS, shear and bulk stress included."""
    c = np.asarray(cells, dtype=np.float64)
    tau, eta, u, P = c[:, 0], c[:, 3], c[:, 8:12], c[:, 14] + c[:, 31]
    dsigma = c[:, 4:8].copy()
    dsigma[:, 3] /= tau                                              # orthonormal Milne frame
    T = (c[:, 12] + P)[:, None, None] * u[:, :, None] * u[:, None, :]
    T -= P[:, None, None] * np.diag([1.0, -1.0, -1.0, -1.0])
    for k, (a, b) in enumerate((a, b) for a in range(4) for b in range(a, 4)):
        T[:, a, b] += c[:, 21 + k]
        if a != b:
            T[:, b, a] += c[:, 21 + k]
    F = tau[:, None] * np.einsum("na,nab->nb", dsigma, T)
    ch, sh = np.cosh(eta), np.sinh(eta)
    return np.array([(F[:, 0] * ch + F[:, 3] * sh).sum(), F[:, 1].sum(), F[:, 2].sum(),
                     (F[:, 0] * sh + F[:, 3] * ch).sum()])


def smooth_class():
    """glacier-contrib's SmoothHadrons; RuntimeError where it is not installed."""
    try:
        from pyfnohydro3d.smooth_iss import SmoothHadrons
    except ImportError as exc:
        raise RuntimeError("the wake record needs pyfnohydro3d.smooth_iss (glacier-contrib at "
                           f"the commit in glacier.lock.toml): {exc}") from exc
    return SmoothHadrons


def smooth_hadrons(hadronize_xml, music_input):
    """SmoothHadrons with the settings of the job's iSS and the record's rapidity bins."""
    return smooth_class().from_job(hadronize_xml, music_input, dy=Y_BIN, y_points=Y_POINTS)


class WakeRecordWriter:
    """Writes ``path``.  ``smooth``: surface cells -> mean hadron counts (:func:`smooth_hadrons`);
    ``attrs``: the production's root attributes; ``scales``: factors on the droplets' momenta,
    applied to every ``scale_every``-th event; ``background_map``: also store
    :func:`background_map` of each background."""

    def __init__(self, path, smooth, *, tau_delay, attrs=None, scales=(), scale_every=1,
                 tau_step=TAU_STEP, background_map=False):
        import h5py

        self.path, self.smooth, self.tau_delay = str(path), smooth, float(tau_delay)
        self.scales, self.scale_every = tuple(float(s) for s in scales), int(scale_every)
        self.tau_step, self.seconds, self.n_events = float(tau_step), 0.0, 0
        if self.scale_every < 1:
            raise ValueError("scale_every must be >= 1")
        if any(s <= 0 for s in self.scales):
            raise ValueError(f"scales must be > 0, got {self.scales}")
        self._bg, self._bg_unit, self._checked = None, None, False
        self.background_map = bool(background_map)
        #: scaled reruns MUSIC stopped at the edge of its grid
        self.n_reruns_cut_off = 0
        self.f = h5py.File(self.path, "w")
        self.f.attrs.update(dict(attrs or {}, format=FORMAT, format_version=FORMAT_VERSION,
                                 complete=False, tau_delay=self.tau_delay,
                                 pt_edges=smooth.pt_edges, y=smooth.y, phi=smooth.phi,
                                 groups=list(smooth.groups),
                                 droplet_columns=list(DROPLET_COLUMNS),
                                 fluid_columns=list(FLUID_COLUMNS),
                                 initiator_columns=list(INITIATOR_COLUMNS),
                                 medium_columns=list(MEDIUM_COLUMNS), around_offsets=AROUND,
                                 scales=self.scales, scale_every=self.scale_every))
        if self.background_map:
            self.f.attrs["background_map_step"] = MAP_STEP
        self.f.create_group("events")
        self.f.create_group("backgrounds")

    @staticmethod
    def _put(group, **arrays):
        for name, a in arrays.items():
            a = np.asarray(a)
            packed = {"compression": "gzip", "shuffle": True} if a.size > 100 else {}
            group.create_dataset(name, data=a, **packed)

    def capture(self, record, bg, jet):
        """Record the current event -> a log line.  ``record``: the particlize writer's memory
        record (pyglacier.particlize_h5); ``bg``, ``jet``: the two live MUSIC legs.  Between
        the particlize writer's ``Exec`` and ``ClearPerEvent``: with scaled droplets it runs
        the jet leg again, so nothing may read that leg afterwards."""
        t0 = time.time()
        e, unit = int(record["event"]), int(record["bg_unit"])
        if record["bg"] is not None:
            self._bg = (self.smooth(record["bg"]), surface_momentum(record["bg"]))
            self._bg_unit = unit
            self._put(self.f.create_group(f"backgrounds/{unit:06d}"),
                      hadrons=self._bg[0].astype(np.float32), momentum=self._bg[1],
                      **(background_map(*framework_frames(bg)) if self.background_map else {}))
        if unit != self._bg_unit:
            raise RuntimeError(f"event {e} uses background {unit}, not {self._bg_unit}")
        liquefier = jet.get_liquefier()
        rows, fluid = droplets(liquefier).copy(), droplet_fluid(liquefier)
        if fluid is None:
            raise RuntimeError("the wake record needs droplets that carry the background fluid")
        fluid = fluid.copy()
        g = self.f.create_group(f"events/{e:06d}")
        g.attrs.update(record["row"])
        frames, grid = framework_frames(bg)
        self._put(g, droplets=rows, fluid=fluid, initiators=record["initiators"],
                  **medium(frames, grid, rows, self.tau_delay, self.tau_step))
        self._wake(g, record["jet"])
        cut = []
        scaled = bool(self.scales) and len(rows) > 0 and e % self.scale_every == 0
        if scaled:
            sources = np.c_[rows, fluid]
            if not self._checked:              # once per job: the rerun is the job's jet leg
                if not np.array_equal(self._rerun(jet, sources, 1.0), record["jet"]):
                    raise RuntimeError(f"event {e}: the jet leg repeated with the same droplets "
                                       "gives another surface")
                self._checked = True
            for s in self.scales:
                run = g.create_group(f"scaled/x{s:g}")
                self._wake(run, self._rerun(jet, sources, s))
                hit = _hit_grid_boundary(jet)
                if hit is not None:
                    run.attrs["jet_hit_boundary"] = int(hit)
                if hit:
                    cut.append(s)
            self.n_reruns_cut_off += len(cut)
        g.attrs["written"] = True
        self.n_events += 1
        self.f.flush()
        dt = time.time() - t0
        self.seconds += dt
        return (f"{len(rows)} droplets, deposit {rows[:, 4].sum():.1f} GeV, wake "
                f"{g['momentum'][0]:.1f} GeV" + (f", scaled {self.scales}" if scaled else "")
                + (f", cut off at the grid's edge (flagged): x{', x'.join(f'{s:g}' for s in cut)}"
                   if cut else "")
                + f", in {dt:.1f} s")

    def _wake(self, group, cells):
        self._put(group, wake=(self.smooth(cells) - self._bg[0]).astype(np.float32),
                  momentum=surface_momentum(cells) - self._bg[1])

    @staticmethod
    def _rerun(jet, sources, scale):
        """The jet leg's surface on the same background with the scaled droplets."""
        x = sources.copy()
        x[:, 4:8] *= scale
        liquefier = jet.get_liquefier()
        jet.Clear()
        liquefier.add_droplets_numpy(x)
        if liquefier.get_dropletlist_size() != len(x):
            raise RuntimeError(f"{liquefier.get_dropletlist_size()} droplets in the liquefier, "
                               f"{len(x)} given")
        jet.Exec()
        return np.array(jet.surface_to_numpy(), dtype=np.float32)

    def close(self, complete, attrs=None):
        """Close the file; ``attrs``: more root attributes."""
        if self.f:
            self.f.attrs.update(dict(attrs or {}, complete=bool(complete),
                                     nevents=self.n_events, wake_s_total=self.seconds))
            self.f.close()
