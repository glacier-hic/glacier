"""
pyglacier.wake_model -- the hadrons of a jet's wake from a trained model, instead of the second
hydro run (MUSIC_2) and iSS on it.  ``run_prod_jet.py --wake-model FILE`` uses it.

A model file (made by glacier-hic/glacier-ml-wake) holds the network, from an event's droplets and
the background along their ways (as in :mod:`pyglacier.wake_record`) to the wake's mean hadron
counts per (group, pT, y, phi) bin, plus the settings it was trained with and the hadrons'
composition inside the bins.  Two kinds of file, the same counts to single precision:

* ``.npz`` (``glacierwake.export_numpy``): the weights, for :mod:`pyglacier.wake_network`; needs
  only NumPy.  A few events with the training code's counts are in the file and are repeated when it
  is opened: a file that this GLACIER does not calculate as in the training is refused
* ``.pt`` (``glacierwake.export``): TorchScript, any network; needs PyTorch

    model = WakeModel("wake.pt")
    model.check(provenance)                                  # refuses other physics settings
    counts = model.counts(droplets, medium)                  # (group, pT, y, phi)
    hadrons = model.sample(counts, seed=1, n_samples=1)      # as soft_hadrons_numpy

The counts are a difference, jet leg minus background: some bins are negative.  Hadrons drawn from
those have ``pstat`` -1 and count with weight -1, the others ``pstat`` 11 as iSS's.  They are at the
"base" decay level.  Not in the model: hadrons above the last pT edge or beyond |y| of the last bin,
and positions.
"""

from __future__ import annotations

import io
import json
import re
import time
import zipfile

import numpy as np

__all__ = ["FORMAT", "PSTAT", "PSTAT_NEGATIVE", "WakeModel", "WakeFromModel", "refine",
           "response_settings", "grid_settings"]

FORMAT = "glacier/wake_model"
FORMAT_VERSION = 1
PSTAT, PSTAT_NEGATIVE = 11, -1
#: an .npz file's test events: the largest difference in any bin over the event's largest bin
TOLERANCE = 1e-4
#: sub-bins per bin in y and phi that the hadrons are drawn in
FINE_Y, FINE_PHI = 5, 4
#: the provenance a job must share with the training events
CHECKED = ("system", "eos", "T_fo", "response", "prod_hard")
#: of those, what only limits where the model was tested: --wake-model-untested accepts another.  The
#: same generator with other jets (pTHat, cuts) is only a warning: the model sees the deposits and
#: the medium, and their size hardly depends on pTHat
RANGE = ("system", "prod_hard")
#: what may differ with a warning: the wake hardly depends on the hydro's cells while they are
#: as fine as in the training
WARN = ("grid",)
#: of the response: the liquefier's copy of the hydro's cell sizes, which X-SCAPE only prints
CELLS = ("liquefier/dx", "liquefier/dy", "liquefier/deta")


#: the settings of a job XML that decide how the medium answers to a droplet
_RESPONSE = ("shear", "bulk", "T_dependent", "temperature_dependent", "muB_dependent",
             "Include_", "freezeout_temperature", "use_eps_for_freeze_out", "EOS")


def response_settings(root):
    """The liquefier's and the hydro's settings behind the wake, from a job XML's root -> a JSON
    text, the same for equal settings."""
    out = {}
    causal = root.find("Liquefier/CausalLiquefier")
    for e in [] if causal is None else causal:
        out[f"liquefier/{e.tag}"] = (e.text or "").strip()
    music = root.find("Hydro/MUSIC")
    for e in [] if music is None else music:
        if e.tag.startswith(_RESPONSE):
            out[f"music/{e.tag}"] = (e.text or "").strip()

    def value(text):
        try:
            return float(text)
        except ValueError:
            return text

    return json.dumps({k: value(v) for k, v in out.items()}, sort_keys=True)


def response_differences(have, want):
    """What differs between two :func:`response_settings` -> (settings of the physics, only the
    cell sizes of CELLS), lists of messages."""
    have, want = (json.loads(v) if v else {} for v in (have, want))
    out = [], []
    for k in sorted(set(have) | set(want)):
        if have.get(k) != want.get(k):
            out[k in CELLS].append(f"response: {k} {have.get(k)}, trained with {want.get(k)}")
    return out


def inside(have, want):
    """Whether the system ``have``, "Au+Au 200 GeV, b in [0.0, 4.7] fm", is the one of ``want`` with
    its impact parameters all inside those of ``want``."""
    h, w = (re.fullmatch(r"(.*\bb in \[)([\d.]+), ([\d.]+)(\].*)", str(s)) for s in (have, want))
    if not h or not w or (h[1], h[4]) != (w[1], w[4]):
        return False
    return (float(w[2]) - 1e-6 <= float(h[2]) <= float(h[3]) <= float(w[3]) + 1e-6)


def refine(counts, fine_y=FINE_Y, fine_phi=FINE_PHI):
    """Counts per bin (..., y, phi) -> (..., y * fine_y, phi * fine_phi) of a smooth density that
    has the same content in every bin."""
    n_y, n_phi = counts.shape[-2:]
    # phi: the harmonics of the density from those of its bin contents
    m = np.arange(n_phi // 2 + 1)
    c = np.fft.rfft(counts, axis=-1)
    x = np.pi * m / n_phi
    width = np.sin(x[1:]) / (fine_phi * np.sin(x[1:] / fine_phi))        # bin over sub-bins
    c[..., 1:] /= width * fine_phi
    c[..., 0] /= fine_phi
    out = np.zeros(counts.shape[:-1] + (n_phi * fine_phi // 2 + 1,), complex)
    out[..., m] = c * np.exp(1j * m * np.pi / n_phi * (1 - 1 / fine_phi) * -1)
    if n_phi % 2 == 0:                                                   # split over +-m
        out[..., n_phi // 2] /= 2
    a = np.fft.irfft(out * fine_phi, n_phi * fine_phi, axis=-1)
    # keep the content of every bin exactly
    b = a.reshape(a.shape[:-1] + (n_phi, fine_phi))
    b = b + ((counts - b.sum(-1)) / fine_phi)[..., None]
    a = b.reshape(a.shape)
    # y: a cubic spline through the integral from the lower edge
    from scipy.interpolate import CubicSpline
    total = np.concatenate([np.zeros_like(a[..., :1, :]), np.cumsum(a, -2)], -2)
    s = CubicSpline(np.arange(n_y + 1), total, axis=-2)
    return np.diff(s(np.arange(n_y * fine_y + 1) / fine_y), axis=-2)


def grid_settings(root):
    """The hydro's cell sizes, from a job XML's root -> a JSON text."""
    out = {k: root.findtext(f"IS/grid_step_{k}") for k in "xyz"}
    return json.dumps({k: float(v) for k, v in out.items() if v}, sort_keys=True)


class WakeModel:
    """The model in ``path``; ``device`` for a TorchScript file's network (default: the CPU)."""

    def __init__(self, path, device="cpu"):
        self.path = str(path)
        #: per (group, pT bin): the cumulative share of (species, pT sub-bin)
        self._pid, self._mass, share = (self._open_numpy() if self._is_numpy()
                                        else self._open_torch(device))
        s = self.settings
        self.pt_edges, self.y, self.phi = (np.asarray(s[k], float)
                                           for k in ("pt_edges", "y", "phi"))
        self.shape = (len(s["groups"]), len(self.pt_edges) - 1, len(self.y), len(self.phi))
        if share.shape[:2] != self.shape[:2] or share.shape[2] != len(self._pid):
            raise ValueError(f"{path}: the hadrons' composition does not fit the bins")
        self._sub = share.shape[3]
        flat = np.cumsum(share.reshape(share.shape[:2] + (-1,)), -1)
        if not (flat[..., -1] > 0).all():
            raise ValueError(f"{path}: a bin without hadrons in the composition")
        self._cumulative = flat / flat[..., -1:]

    def _is_numpy(self):
        if not zipfile.is_zipfile(self.path):
            return False
        with zipfile.ZipFile(self.path) as f:
            return "settings.npy" in f.namelist()

    def _read_settings(self, text):
        self.settings = s = json.loads(text)
        if s.get("format") != FORMAT or s.get("format_version", 0) > FORMAT_VERSION:
            raise ValueError(f"{self.path}: format {s.get('format')!r} version "
                             f"{s.get('format_version')}, this GLACIER reads {FORMAT!r} up to "
                             f"version {FORMAT_VERSION}")

    def _open_numpy(self):
        """An .npz: ``settings`` (JSON), ``pid``, ``mass``, ``share``, ``network/<name>`` and the
        test events ``test/<number>/<droplets, tau, path, along, around, counts>``."""
        from .wake_network import Network

        with np.load(self.path, allow_pickle=False) as f:
            self._read_settings(str(f["settings"]))
            weights = {k[len("network/"):]: f[k] for k in f.files if k.startswith("network/")}
            composition = f["pid"], f["mass"], f["share"]
            tests = {}
            for k in f.files:
                if k.startswith("test/"):
                    _, number, name = k.split("/")
                    tests.setdefault(number, {})[name] = f[k]
        first, *others = self.settings["networks"]
        if any(c != first for c in others):
            raise ValueError(f"{self.path}: networks with different settings")
        try:
            self._net = Network(weights, first, self.settings["tau_delay"])
        except ValueError as exc:
            raise ValueError(f"{self.path}: {exc}") from exc
        if not tests:
            raise ValueError(f"{self.path}: no test events in the file")
        #: the largest difference to the training code on the file's test events
        self.test_difference = max(
            float(np.abs(self._net(*(t[k] for k in ("droplets", "tau", "path", "along", "around")))
                         - t["counts"]).max() / np.abs(t["counts"]).max()) for t in tests.values())
        if not self.test_difference < TOLERANCE:                            # also if it is nan
            raise ValueError(
                f"{self.path}: this GLACIER does not calculate the network as in its training: the "
                f"file's test events differ by {self.test_difference:.1e} of the largest bin. Use "
                "the model's .pt file, or a file and a GLACIER that belong together")
        return composition

    def _open_torch(self, device):
        try:
            import torch
        except ImportError as exc:
            raise RuntimeError(f"{self.path} needs PyTorch ({exc}); a model's .npz file does "
                               "not") from exc
        extra = {"settings.json": "", "hadrons.npz": ""}
        net = torch.jit.load(self.path, map_location=device, _extra_files=extra).eval()
        if not extra["settings.json"]:
            raise ValueError(f"{self.path} is not a wake model (glacierwake.export makes them)")
        self._read_settings(extra["settings.json"])

        def run(*arrays):
            with torch.no_grad():
                return net(*(torch.as_tensor(np.asarray(a), dtype=torch.float32, device=device)
                             for a in arrays)).cpu().numpy()

        self._net = run
        blob = extra["hadrons.npz"]
        with np.load(io.BytesIO(blob if isinstance(blob, bytes) else blob.encode("latin-1"))) as f:
            return f["pid"], f["mass"], f["share"]

    def check(self, provenance):
        """What of the job's settings differs from the training's -> (refused, only outside the
        range the model was tested in, only worth a warning), lists of messages.  Any impact
        parameters inside the training's are fine; other jets of the same generator are worth a
        warning."""
        bad, untested, notes = [], [], []
        for key in CHECKED + WARN:
            want = self.settings["trained_on"].get(key)
            if want is None:
                continue
            have = provenance.get(key)
            if key == "response":
                physics, cells = response_differences(have, want)
                bad += physics
                notes += cells
                continue
            same = (np.isclose(float(have), float(want)) if isinstance(want, (int, float))
                    and have is not None else str(have) == str(want)
                    or key == "system" and inside(have, want))
            if not same:
                generator = [(str(v).split() or [""])[0] for v in (have, want)]
                note = key in WARN or key == "prod_hard" and generator[0] == generator[1]
                to = notes if note else untested if key in RANGE else bad
                to.append(f"{key}: {have}, trained with {want}")
        return bad, untested, notes

    def counts(self, droplets, medium):
        """The wake's mean counts per (group, pT, y, phi) bin.  ``droplets``: (M, 8);
        ``medium``: pyglacier.wake_record.medium's dict."""
        if not len(droplets):
            return np.zeros(self.shape)
        out = np.asarray(self._net(droplets, *(medium[k] for k in
                                               ("tau", "path", "along", "around"))), float)
        if out.shape != self.shape or not np.isfinite(out).all():
            raise RuntimeError(f"{self.path}: the network gave {out.shape}, not finite counts of "
                               f"shape {self.shape}")
        return out

    def sample(self, counts, seed, n_samples):
        """Hadrons drawn from the counts: independent (Poisson) in every sample -> dict of pid,
        pstat, p, x and sample_counts."""
        rng = np.random.default_rng(int(seed))
        fine = refine(np.asarray(counts, float))
        n_y, n_phi = fine.shape[-2:]
        size = np.cumsum(np.abs(fine).ravel())
        per = rng.poisson(size[-1], int(n_samples))
        n = int(per.sum())
        cell = np.minimum(np.searchsorted(size, rng.random(n) * size[-1], side="right"),
                          len(size) - 1)
        g, k, i, j = np.unravel_index(cell, fine.shape)
        dy, dphi = (self.y[1] - self.y[0]) * len(self.y) / n_y, 2 * np.pi / n_phi
        y = self.y[0] - (self.y[1] - self.y[0]) / 2 + (i + rng.random(n)) * dy
        phi = self.phi[0] - (self.phi[1] - self.phi[0]) / 2 + (j + rng.random(n)) * dphi
        u, pick = rng.random(n), np.zeros(n, int)
        group = g * self.shape[1] + k
        for b in np.unique(group):                      # species and place inside the pT bin
            at = group == b
            pick[at] = np.searchsorted(self._cumulative[b // self.shape[1], b % self.shape[1]],
                                       u[at], side="right")
        species, sub = np.divmod(np.minimum(pick, self._cumulative.shape[-1] - 1), self._sub)
        lo, width = self.pt_edges[:-1][k], np.diff(self.pt_edges)[k]
        pt = lo + width * (sub + rng.random(n)) / self._sub
        mt = np.hypot(pt, self._mass[species])
        p = np.stack([mt * np.cosh(y), pt * np.cos(phi), pt * np.sin(phi), mt * np.sinh(y)], 1)
        return {"pid": self._pid[species].astype(np.int32),
                "pstat": np.where(fine.ravel()[cell] < 0, PSTAT_NEGATIVE, PSTAT).astype(np.int32),
                "p": p.astype(np.float32), "x": np.zeros((n, 0), np.float32),
                "sample_counts": per.astype(np.int64)}


class WakeFromModel:
    """The driver's side of a wake model: per event the droplets and the background out of the
    live job -> the wake's mean counts."""

    def __init__(self, model, tau_delay):
        self.model, self.tau_delay, self.seconds = model, float(tau_delay), 0.0

    def capture(self, bg, liquefier):
        """The current event's counts; ``bg``: the live background leg.  Before
        ``ClearPerEvent``."""
        from .bulk_sources import framework_frames
        from .liquefier_io import droplets
        from .wake_record import medium

        t0 = time.time()
        rows = droplets(liquefier).copy()
        about = None
        if len(rows):
            frames, grid = framework_frames(bg)
            about = medium(frames, grid, rows, self.tau_delay)
        counts = self.model.counts(rows, about)
        self.seconds += time.time() - t0
        return counts
