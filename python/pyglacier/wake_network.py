"""
pyglacier.wake_network -- the network of a wake model (:mod:`pyglacier.wake_model`) in plain array
code: NumPy is all it needs.  It is the prediction only; glacier-hic/glacier-ml-wake trains the
model (``glacierwake.model``, PyTorch), describes it and writes its weights to a file.

    net = Network(weights, config, tau_delay)
    counts = net(droplets, tau, path, along, around)         # (group, pT, y, phi)

The calculation exists twice, here and in the training code.  So that they cannot part unnoticed, a
model's file holds a few events with the training code's counts, which pyglacier.wake_model repeats
when it opens the file, and settings or weights that are not known here are refused.

The same sums as in the training code, in another order: the networks of a model share their
shapes and run together, and the mirror images and the droplets' four-momenta go in before the
large weights and not after, which leaves few and small matrix products.
"""

from __future__ import annotations

import math

import numpy as np

__all__ = ["FEATURES", "droplet_features", "Network"]

#: the freeze-out energy density [GeV/fm^3] (T = 150 MeV)
E_FREEZE = 0.2431
#: where along a droplet's way the medium is read: fractions of the time from the deposit until
#: the fluid element freezes out
FRACTIONS = (0.0, 0.25, 0.5, 0.75, 1.0)
#: what the network knows of a droplet, in this order (glacierwake.data.FEATURES)
FEATURES = (("tau_dep", "r0", "tau_left", "cold")
            + tuple(f"{n}@{f:g}" for f in FRACTIONS
                    for n in ("log_e", "v_r", "v_t", "v_eta", "r", "dphi", "deta",
                              "grad_r", "grad_t", "grad_eta", "div_perp")))
#: the settings of glacierwake.model.WakeModel that this code knows (dropout: the training only)
SETTINGS = {"n_out", "channels", "pair_channels", "hidden", "latent", "n_m", "n_b", "width",
            "dropout", "second_order", "context", "context_channels", "extra", "pair_m"}
#: and its weights
WEIGHTS = {"y", "phi", "mean", "std", "scale_out", "flip_phi", "flip_eta", "out", "out2", "level",
           "kernel4.weight"} | {f"{name}.{kind}" for kind in ("weight", "bias") for name in (
               "medium.0", "medium.3", "kernel", "kernel2", "message.0", "message.2", "changed.0",
               "changed.2")}
#: the mirror images: (in phi, in eta)
MIRRORS = ((1, 1), (-1, 1), (1, -1), (-1, -1))


def droplet_features(droplets, tau_delay, tau, path, along, around):
    """(M, len(FEATURES)): the medium along the droplets' ways, relative to their own angles.
    ``droplets`` (M, 8), the others as pyglacier.wake_record.medium's."""
    d, tau, path, along, around = (np.asarray(a, float)
                                   for a in (droplets, tau, path, along, around))
    n, k = len(d), np.arange(len(d))
    deposit = d[:, 0] + tau_delay
    hot = (along[..., 0] > E_FREEZE) & (tau[None] >= deposit[:, None])
    last = np.where(hot.any(1), tau[len(tau) - 1 - hot[:, ::-1].argmax(1)], deposit)
    left = np.maximum(last - deposit, 0)
    phi0 = np.arctan2(d[:, 2], d[:, 1])
    c, s = np.cos(phi0), np.sin(phi0)
    out = [deposit, np.hypot(d[:, 1], d[:, 2]), left, ~hot.any(1)]
    for f in FRACTIONS:
        x = np.clip((deposit + f * left - tau[0]) / (tau[1] - tau[0]), 0, len(tau) - 1.001)
        i = x.astype(int)
        w = x - i

        def at(a):
            u = w.reshape((n,) + (1,) * (a.ndim - 2))
            return (1 - u) * a[k, i] + u * a[k, i + 1]

        X, m, near = at(path), at(along), at(around)
        L = np.log(np.maximum(near[..., 0], 0.01))
        gx, gy, ge = ((L[:, a] - L[:, a + 1]) / 2 for a in (0, 2, 4))
        out += [np.log(np.maximum(m[:, 0], 0.01)), m[:, 1] * c + m[:, 2] * s,
                -m[:, 1] * s + m[:, 2] * c, m[:, 3], np.hypot(X[:, 0], X[:, 1]),
                (np.arctan2(X[:, 1], X[:, 0]) - phi0 + np.pi) % (2 * np.pi) - np.pi,
                X[:, 2] - d[:, 3], gx * c + gy * s, -gx * s + gy * c, ge,
                (near[:, 0, 1] - near[:, 1, 1] + near[:, 2, 2] - near[:, 3, 2]) / 2]
    return np.stack(out, 1)


class Network:
    """The mean of n networks of glacierwake.model.WakeModel (its version 4: ``second_order`` and
    ``context``).  ``weights``: their parameters by name, stacked, (n, ...); ``config``: the
    settings they share; ``xp``: the array library, NumPy or one that has the same functions."""

    def __init__(self, weights, config, tau_delay, xp=np):
        if odd := (set(config) ^ SETTINGS) | (set(weights) ^ WEIGHTS):
            raise ValueError("the network's settings or weights are not the ones this code knows: "
                             + ", ".join(sorted(odd)))
        if not (config.get("second_order") and config.get("context")) or config.get("extra"):
            raise ValueError("only networks with second_order and context and without extra "
                             "features")
        self.xp, self.tau_delay = xp, float(tau_delay)
        w = {k: np.asarray(v, np.float32) for k, v in weights.items()}
        self.n = n = len(w["out"])
        self.n_b, self.width = config["n_b"], config["width"]
        self.phi, self.y = w["phi"][0].astype(float), w["y"][0].astype(float)
        if w["mean"].shape[1] != len(FEATURES):
            raise ValueError(f"networks of {w['mean'].shape[1]} features, not {len(FEATURES)}")
        self.n_out, latent = tuple(w["out"].shape[2:]), config["latent"]
        c, c2, n_m = config["channels"], config["pair_channels"], config["n_m"]
        self.sizes = (c, n_m), (c2, config["pair_m"] or n_m)
        self._mean, self._std = w["mean"][:, None], w["std"][:, None]
        self._flips = np.stack([np.ones(len(FEATURES)), w["flip_phi"][0], w["flip_eta"][0],
                                w["flip_phi"][0] * w["flip_eta"][0]]).astype(np.float32)

        def t(name):                                          # (n, in, out), to multiply from left
            return np.swapaxes(w[name], -1, -2)

        def array(a):
            return xp.array(np.ascontiguousarray(a, np.float32))

        self.medium = [array(a) for a in (t("medium.0.weight"), w["medium.0.bias"][:, None, None],
                                          t("medium.3.weight"), w["medium.3.bias"][:, None, None])]
        m = t("message.0.weight")[:, None]
        self.message = [array(a) for a in (
            m[..., :13, :], m[:, :, 13:13 + latent], m[:, :, 13 + latent:],
            w["message.0.bias"][:, None, None, None])]
        # the second layer's output is (E .. p_z, context channel): (n, 64 * 4, channel)
        m = w["message.2.weight"].reshape(n, 4, -1, w["message.2.weight"].shape[-1])
        self.gather = [array(a) for a in (m.transpose(0, 3, 1, 2).reshape(n, 1, -1, m.shape[2]),
                                          w["message.2.bias"].reshape(n, 1, 4, -1))]
        m = t("changed.0.weight")[:, None]
        self.changed = [array(a) for a in (m[:, :, :latent], m[:, :, latent:],
                                           w["changed.0.bias"][:, None, None, None][:, 0],
                                           t("changed.2.weight")[:, None],
                                           w["changed.2.bias"][:, None, None, None][:, 0])]

        def kernel(names, channels, harmonics):
            """The weights from (constant, latent ..) x P to the coefficients, by (sin or cos, odd
            or even Hermite functions): (n, 4, inputs, channels * harmonics * n_b / 2)."""
            W = np.concatenate([a.reshape((n, channels, n_m, 2, self.n_b, 4, -1))[:, :, :harmonics]
                                for a in names], -1)                      # (n, c, m, 2, b, a, z)
            W = np.stack([W[:, :, :, part, odd::2] for part in (0, 1) for odd in (0, 1)], 1)
            W = W.transpose(0, 1, 5, 6, 2, 3, 4)                          # (n, 4, a, z, c, m, b)
            return array(W.reshape(n, 4, -1, channels * harmonics * (self.n_b // 2)))

        if self.n_b % 2:
            raise ValueError("an odd number of Hermite functions")
        self.kernels = (kernel([w["kernel.bias"][..., None], w["kernel.weight"],
                                w["kernel4.weight"]], *self.sizes[0]),
                        kernel([w["kernel2.bias"][..., None], w["kernel2.weight"]],
                               *self.sizes[1]))
        # which mixture of the mirror images goes with (part, parity) and the component of P
        s_phi, s_eta = np.array([1, 1, -1, 1]), np.array([1, 1, 1, -1])
        self._mix = array([[[(1, P, H, P * H)[image] / 4
                             for P, H in zip(s_phi * (1 - 2 * part), s_eta * (1 - 2 * odd))]
                            for image in range(4)] for part in (0, 1) for odd in (0, 1)])
        self.level = array(w["level"][:, :, None] ** 2)
        self._pairs = [xp.array(i) for i in np.triu_indices(c2)]
        scale = w["scale_out"][:, None]
        out = np.concatenate([w["out"] * scale, w["out2"] * scale], 1) / n
        self.out = array(np.swapaxes(out.reshape(n, c + c2 * (c2 + 1) // 2, -1), 1, 2))
        g = np.arange(n_m)[:, None] * self.phi
        self._waves = [array(np.concatenate([np.cos(g[:k]), np.sin(g[:k])]))
                       for _, k in self.sizes]

    def _silu(self, x):
        return x / (1 + self.xp.exp(self.xp.minimum(-x, 80)))       # single precision ends at 88

    def _hermite(self, x):
        """(D, n_b, y), the even functions first."""
        h = [np.exp(-x * x / 2)]
        h.append(math.sqrt(2) * x * h[0])
        for k in range(1, self.n_b - 1):
            h.append(math.sqrt(2 / (k + 1)) * x * h[k] - math.sqrt(k / (k + 1)) * h[k - 1])
        return np.stack(h[::2] + h[1::2], 1)

    @staticmethod
    def _geometry(f, momentum, phi, eta):
        """Where droplet e is, seen from d, and e's four-momentum in d's frame, in the four mirror
        images: (4, d, e, 13), (4, d, e, 4)."""
        at = {k: f[:, FEATURES.index(k)] for k in ("tau_dep", "r0", "r@1", "dphi@1", "deta@1")}
        seen = []
        for r, a, y in ((at["r0"], phi, eta),
                        (at["r@1"], phi + at["dphi@1"], eta + at["deta@1"])):
            rel, own = a - phi[:, None], a - phi
            seen += [(r * np.cos(rel) - (r * np.cos(own))[:, None]) / 3,
                     (r * np.sin(rel) - (r * np.sin(own))[:, None]) / 3, y - y[:, None]]
        seen = np.stack(seen + [(at["tau_dep"] - at["tau_dep"][:, None]) / 3], -1)
        near = np.stack([np.exp(-(seen[..., k:k + 3] ** 2).sum(-1) / (2 * w * w))
                         for k in (0, 3) for w in (0.2, 0.5, 1.2)], -1)
        rel = phi - phi[:, None]
        c, s = np.cos(rel), np.sin(rel)
        E, pr, pt, pz = (np.broadcast_to(a, c.shape) for a in momentum.T)
        P = np.stack([E, c * pr - s * pt, s * pr + c * pt, pz], -1)
        return (np.stack([np.concatenate([seen * [1, a, b, 1, a, b, 1], near], -1)
                          for a, b in MIRRORS]),
                np.stack([P * [1, 1, a, b] for a, b in MIRRORS]))

    def _context(self, z, seen, P):
        """The change of the medium's latent numbers by the droplets around: (n, 4, D, latent)."""
        xp, (n, _, D, _) = self.xp, z.shape
        A, from_d, from_e, b = self.message
        x = (seen.reshape(1, 4, D * D, -1) @ A).reshape(n, 4, D, D, -1) \
            + (z @ from_d)[:, :, :, None] + (z @ from_e)[:, :, None] + b
        # sum over e before the second layer: it is linear
        s = xp.swapaxes(self._silu(x), -1, -2) @ P[None]                  # (n, 4, D, 64, 4)
        W, b = self.gather
        h = s.reshape(n, 4, D, -1) @ W + P.sum(2)[None] @ b
        A, B, b, C, b2 = self.changed
        x = z @ A + b
        return self._silu(self._silu(x + (h / xp.sqrt(1 + h * h)) @ B) @ C + b2) \
            - self._silu(self._silu(x) @ C + b2)

    def _fields(self, which, z, P, hermite, turn):
        """The summed fields (n, channels, y, phi) from the latent numbers of the images."""
        xp, (n, _, D, k), (channels, n_m) = self.xp, z.shape, self.sizes[which]
        # (part and parity, a, image) x (image, D, z) -> times P_a: (n, 4, D, a * z)
        mixed = (xp.swapaxes(self._mix, 1, 2).reshape(1, 16, 4) @ z.reshape(n, 4, D * k)
                 ).reshape(n, 4, 4, D, k)
        mixed = xp.transpose(mixed * P[None, None, :, :, None], (0, 1, 3, 2, 4))
        C = (mixed.reshape(n, 4, D, 4 * k) @ self.kernels[which]
             ).reshape(n, 2, 2, D, channels * n_m, -1)
        a = xp.concatenate([C[:, :, 0], C[:, :, 1]], -1) @ hermite        # (n, 2, D, c * m, y)
        a = a.reshape(n, 2, D, channels, n_m, -1)
        c, s = (t[None, :, None, :n_m, None] for t in turn)
        waves = xp.concatenate([(a[:, 0] * c - a[:, 1] * s).sum(1),
                                (a[:, 0] * s + a[:, 1] * c).sum(1)], 2)   # (n, c, 2 m, y)
        return xp.swapaxes(waves, -1, -2) @ self._waves[which]

    def __call__(self, droplets, tau, path, along, around):
        """The mean counts, float32 of ``xp``.  Arrays as for :func:`droplet_features`."""
        xp, d = self.xp, np.asarray(droplets, float)
        f = droplet_features(d, self.tau_delay, tau, path, along, around)
        phi, eta = np.arctan2(d[:, 2], d[:, 1]), d[:, 3]
        c, s, ch, sh = np.cos(phi), np.sin(phi), np.cosh(eta), np.sinh(eta)
        E, px, py, pz = d[:, 4:8].T
        p = np.stack([E * ch - pz * sh, px * c + py * s, -px * s + py * c, pz * ch - E * sh],
                     1) / 10
        m = np.arange(self.sizes[0][1]) * phi[:, None]

        def array(a):
            return xp.array(np.ascontiguousarray(a, np.float32))

        x = array((f - self._mean)[:, None] / self._std[:, None] * self._flips[:, None])
        A, b, B, b2 = self.medium
        z = self._silu(self._silu(x @ A[:, None] + b) @ B[:, None] + b2)  # (n, 4, D, latent)
        change = self._context(z, *(array(a) for a in self._geometry(f, p, phi, eta)))
        one = xp.ones(z.shape[:-1] + (1,), dtype=z.dtype)
        rest = (array(p.T), array(self._hermite((self.y - eta[:, None]) / self.width)),
                (array(np.cos(m)), array(np.sin(m))))
        K = self._fields(0, xp.concatenate([one, z, change], -1), *rest)
        k = self._fields(1, xp.concatenate([one, z], -1), *rest)
        K, k = (a.reshape(self.n, a.shape[1], -1) for a in (K, k))
        i, j = self._pairs
        size = xp.sqrt(1 + (k * k * self.level).sum(1, keepdims=True))
        K = xp.concatenate([K, xp.take(k, i, axis=1) * xp.take(k, j, axis=1) / size], 1)
        return (self.out @ K).sum(0).reshape(self.n_out + (len(self.y), len(self.phi)))
