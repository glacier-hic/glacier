"""pyglacier.wake_model, the bulk_wake hadron files and run_prod_jet.py --wake-model: the sampler,
the settings a job must share with the training, the readers with a modelled wake, the options.
No compiled extension; a small TorchScript stands in for the network."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("h5py")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from pyglacier import hadronizer as hz  # noqa: E402
from pyglacier import wake_model as wm  # noqa: E402
from pyglacier.hadrons_h5 import (HadronFileReader, HadronH5Writer, Hadrons,  # noqa: E402
                                  JetEvents, ORIGIN)

PT = [0.0, 0.5, 1.0, 2.0]
Y, PHI = np.arange(-3.75, 4, 0.5), (np.arange(32) + 0.5) * np.pi / 16
XML = """<jetscape><IS><grid_step_x> 0.3 </grid_step_x><grid_step_z>0.2</grid_step_z></IS>
<Hydro><MUSIC><EOS>91</EOS><shear_viscosity_eta_over_s>0.108</shear_viscosity_eta_over_s>
<beastMode>1</beastMode></MUSIC></Hydro>
<Liquefier><CausalLiquefier><tau_delay>1.0</tau_delay></CausalLiquefier></Liquefier></jetscape>"""
SETTINGS = {"system": "Au+Au 200 GeV, b in [0.0, 4.7] fm", "eos": "91", "T_fo": 0.15,
            "prod_hard": "PythiaGun pTHat 50-70 GeV",
            "response": wm.response_settings(ET.fromstring(XML)),
            "grid": wm.grid_settings(ET.fromstring(XML))}


def _counts():
    c = np.zeros((2, 3, 16, 32))
    shape = np.exp(-(Y[:, None] - 0.5) ** 2) * (1 + np.cos(PHI - 1))
    c[0, 1], c[1, 2], c[0, 0] = shape, 0.3 * shape, -0.2 * shape
    return c


@pytest.fixture()
def path(tmp_path):
    torch = pytest.importorskip("torch")

    class Net(torch.nn.Module):
        """The counts times the droplets' energy."""

        def __init__(self):
            super().__init__()
            self.register_buffer("c", torch.as_tensor(_counts(), dtype=torch.float32))

        def forward(self, droplets, tau, path, along, around):
            return self.c * droplets[:, 4].sum()

    share = np.zeros((2, 3, 3, 2))
    share[0, :, 0], share[0, :, 1, 0], share[1, :, 2, 1] = 0.25, 0.5, 1       # pi+, pi-, p
    blob = io.BytesIO()
    np.savez(blob, pid=np.array([211, -211, 2212]), mass=[0.138, 0.138, 0.938], share=share)
    info = dict(format=wm.FORMAT, format_version=1, pt_edges=PT, y=Y.tolist(), phi=PHI.tolist(),
                groups=["pi+-", "p"], trained_on=SETTINGS)
    out = tmp_path / "wake.pt"
    x = [torch.ones(3, 8), torch.ones(4), torch.ones(3, 4, 3), torch.ones(3, 4, 4),
         torch.ones(3, 4, 6, 4)]
    torch.jit.save(torch.jit.trace(Net(), x), str(out),
                   _extra_files={"settings.json": json.dumps(info), "hadrons.npz": blob.getvalue()})
    return out


def test_refine_keeps_every_bin():
    c = _counts()
    fine = wm.refine(c)
    assert fine.shape == (2, 3, 80, 128)
    back = fine.reshape(2, 3, 16, 5, 32, 4).sum((3, 5))
    np.testing.assert_allclose(back, c, atol=1e-12)
    # and follows the density inside the bins
    y = (np.arange(80) + 0.5) / 10 - 4
    phi = (np.arange(128) + 0.5) * np.pi / 64
    want = np.exp(-(y[:, None] - 0.5) ** 2) * (1 + np.cos(phi - 1)) / 20
    assert np.abs(fine[0, 1] - want).max() < 0.07 * want.max()


def test_counts_and_samples(path):
    model = wm.WakeModel(path)
    d = np.ones((5, 8))
    medium = dict(tau=np.ones(4), path=np.ones((5, 4, 3)), along=np.ones((5, 4, 4)),
                  around=np.ones((5, 4, 6, 4)))
    c = model.counts(d, medium)
    np.testing.assert_allclose(c, 5 * _counts(), rtol=1e-6)
    assert not model.counts(np.zeros((0, 8)), None).any()
    n = 400
    h = model.sample(c, seed=3, n_samples=n)
    again = model.sample(c, seed=3, n_samples=n)
    assert all(np.array_equal(h[k], again[k]) for k in h)
    assert len(h["sample_counts"]) == n and h["sample_counts"].sum() == len(h["pid"])
    p = h["p"].astype(float)
    pt, phi = np.hypot(p[:, 1], p[:, 2]), np.arctan2(p[:, 2], p[:, 1]) % (2 * np.pi)
    y = np.arctanh(p[:, 3] / p[:, 0])
    m = np.sqrt(p[:, 0] ** 2 - (p[:, 1:] ** 2).sum(1))
    proton = h["pid"] == 2212
    np.testing.assert_allclose(m, np.where(proton, 0.938, 0.138), atol=2e-3)
    negative = h["pstat"] == wm.PSTAT_NEGATIVE
    assert set(h["pstat"]) == {wm.PSTAT, wm.PSTAT_NEGATIVE}
    assert (pt[negative] < 0.5).mean() > 0.99             # apart from the refinement's ripples
    assert (pt[proton] > 1.5).all()                         # its share: the upper half of the bin
    sign = np.where(negative, -1, 1)
    # the bins' contents, within the Poisson errors
    for g, at in ((0, ~proton), (1, proton)):
        got = np.histogramdd((pt[at], y[at], phi[at]), (PT, np.arange(-4, 4.1, 0.5),
                                                        np.arange(33) * np.pi / 16),
                             weights=sign[at])[0] / n
        pull = (got - c[g]) / np.sqrt(np.abs(c[g]) / n + 1e-3 / n)
        assert np.abs(pull[np.abs(c[g]) * n > 20]).max() < 5
        assert got.sum() == pytest.approx(c[g].sum(), abs=5 * np.sqrt(np.abs(c[g]).sum() / n))
    plus, minus = ((h["pid"] == s * 211) & (pt > 0.5) for s in (1, -1))
    assert plus.sum() / minus.sum() == pytest.approx(1, abs=0.1)


def test_check_refuses_other_settings(path):
    model = wm.WakeModel(path)
    assert model.check(dict(SETTINGS, more=1)) == ([], [], [])
    other = XML.replace("0.108", "0.2")
    finer = wm.grid_settings(ET.fromstring(XML.replace("0.3 <", "0.15 <")))
    bad, untested, notes = model.check(dict(SETTINGS, eos="9", system="Pb+Pb", grid=finer,
                                            response=wm.response_settings(
                                                ET.fromstring(other))))
    assert [b.split(":")[0] for b in bad] == ["eos", "response"]
    assert [b.split(":")[0] for b in untested] == ["system"]
    assert [b.split(":")[0] for b in notes] == ["grid"]
    # a model file without the grid is not compared
    del model.settings["trained_on"]["grid"]
    assert model.check(dict(SETTINGS, grid=finer)) == ([], [], [])
    # numbers compare as numbers, how MUSIC runs does not matter
    same = XML.replace("1.0<", "1<").replace("<beastMode>1", "<beastMode>0")
    assert wm.response_settings(ET.fromstring(same)) == SETTINGS["response"]
    # a job without the settings is refused
    assert model.check({k: v for k, v in SETTINGS.items() if k != "response"})[0]


def test_check_only_warns_about_the_liquefiers_cell_sizes(path):
    """X-SCAPE only prints them; its time step and its physics are refused."""
    def response(**settings):
        tags = "".join(f"<{k}> {v} </{k}>" for k, v in settings.items())
        return wm.response_settings(ET.fromstring(XML.replace("<tau_delay>", tags + "<tau_delay>")))

    model, trained = wm.WakeModel(path), dict(dtau=0.02, dx=0.3, dy=0.3, deta=0.2)
    model.settings["trained_on"]["response"] = response(**trained)
    for change, n_bad, n_notes in ((dict(), 0, 0), (dict(dx=0.2, dy=0.2, deta=0.1), 0, 3),
                                   (dict(dtau=0.01), 1, 0), (dict(d_diff=0.04), 1, 0),
                                   (dict(dx=0.2, dtau=0.01), 1, 1)):
        bad, untested, notes = model.check(dict(SETTINGS, response=response(**{**trained,
                                                                               **change})))
        assert (len(bad), untested, len(notes)) == (n_bad, [], n_notes), change
    assert bad == ["response: liquefier/dtau 0.01, trained with 0.02"]
    assert notes == ["response: liquefier/dx 0.2, trained with 0.3"]


@pytest.mark.parametrize("system, fine", [
    ("Au+Au 200 GeV, b in [0.0, 13.29] fm", True), ("Au+Au 200 GeV, b in [0.0, 4.7] fm", True),
    ("Au+Au 200 GeV, b in [0, 4.70] fm", True), ("Au+Au 200 GeV, b in [9.40, 13.290] fm", True),
    ("Au+Au 200 GeV, b in [9.4, 14.86] fm", False), ("Au+Au 200 GeV, b in [13.3, 14.0] fm", False),
    ("Pb+Pb 5020 GeV, b in [0.0, 4.7] fm", False), ("Au+Au 62.4 GeV, b in [0.0, 4.7] fm", False),
    ("Au+Au 200 GeV", False), (None, False)])
def test_impact_parameters_inside_the_training(system, fine):
    assert wm.inside(system, "Au+Au 200 GeV, b in [0.0, 13.29] fm") is fine


def test_check_accepts_a_centrality_inside(path):
    model = wm.WakeModel(path)
    assert model.check(dict(SETTINGS, system="Au+Au 200 GeV, b in [2.0, 4.0] fm")) == ([], [], [])
    _, untested, _ = model.check(dict(SETTINGS, system="Au+Au 200 GeV, b in [4.7, 6.6] fm"))
    assert len(untested) == 1


@pytest.mark.parametrize("hard, where", [
    ("PythiaGun pTHat 10-20 GeV", 2), ("PythiaGun pTHat 50-70 GeV, leading parton |y| < 0.6", 2),
    ("PGun pT 50 GeV", 1), (None, 1)])
def test_other_jets(path, hard, where):
    """a warning for the same generator, the option for another one"""
    model = wm.WakeModel(path)
    model.settings["trained_on"]["prod_hard"] = "PythiaGun pTHat 50-70 GeV"
    found = model.check(dict(SETTINGS, prod_hard=hard))
    assert [len(f) for f in found] == [int(i == where) for i in range(3)]


def test_not_a_wake_model(tmp_path):
    torch = pytest.importorskip("torch")
    f = tmp_path / "x.pt"
    torch.jit.save(torch.jit.script(torch.nn.Linear(1, 1)), str(f))
    with pytest.raises(ValueError, match="not a wake model"):
        wm.WakeModel(f)


# ── the files and their readers ─────────────────────────────────────────────────────
def _had(pt, pid=211, pstat=11):
    pt = np.atleast_1d(np.asarray(pt, float))
    p = np.stack([np.hypot(pt, 0.14), pt, 0 * pt, 0 * pt], 1)
    return {"pid": np.full(len(pt), pid, np.int32), "p": p.astype(np.float32),
            "pstat": np.broadcast_to(np.asarray(pstat, np.int32), len(pt)).copy(),
            "x": np.zeros((len(pt), 4), np.float32)}


@pytest.fixture()
def stem(tmp_path):
    """Two events of one background with four samples; two samples of the wake each."""
    s = str(tmp_path / "job")
    attrs = dict(hadrons_only=True, source_uuid="u", decay_level="base")
    with HadronH5Writer(f"{s}_hadrons_bulk_bg.h5", tag="bulk_bg", n_samples=4, attrs=attrs) as w:
        w.append_unit([_had([1.0 + k, 1.1 + k]) for k in range(4)], unit=0, event=0, seed=1)
    with HadronH5Writer(f"{s}_hadrons_bulk_wake.h5", tag="bulk_wake", n_samples=2,
                        positions=False, initiators=True,
                        attrs=dict(attrs, **hz.tag_attrs("bulk_wake", None, None,
                                                         decay_level="base"))) as w:
        for e in range(2):
            w.append_unit([_had([0.5, 0.6, 0.7], pstat=[11, 11, -1]), _had([0.5])],
                          np.ones((1, 11)), unit=e, event=e, seed=e, bg_unit=0)
    with HadronH5Writer(f"{s}_hadrons_jet_frag.h5", tag="jet_frag", n_samples=1, attrs=attrs) as w:
        for e in range(2):
            w.append_unit([_had([20.0])], unit=e, event=e, seed=e, bg_unit=0)
    return s


def test_reader_counts_negative_hadrons(stem):
    r = HadronFileReader([stem], decay_to=None)
    assert set(r.tags()) == {"bulk_bg", "bulk_wake", "jet_frag"} and r.n_oversamples(1) == 2
    n, err = r.total("bulk_wake")
    assert n == pytest.approx((2 - 1 + 1) / 2)                   # +2 -1 and +1, two samples
    assert err == pytest.approx(np.sqrt(2 * 4 / 4) / 2)
    h, _ = r.hist("bulk_wake", "pt", [0.45, 0.65, 0.8])
    np.testing.assert_allclose(h, [1.5, -0.5])
    h, _ = r.hist("bulk_wake", lambda ev, info: ev.pt, [0.45, 0.65, 0.8],
                  weights=lambda ev, info: 2 * ev.charged)
    np.testing.assert_allclose(h, [3, -1])
    d, _ = r.jet_minus_background("pt", [0, 5, 50])
    np.testing.assert_allclose(d, [1, 0])
    d, _ = r.jet_minus_background("pt", [0, 5, 50], fragments=True)
    np.testing.assert_allclose(d, [1, 1])
    assert r.total("bulk_bg")[0] == 2
    with pytest.raises(ValueError, match="no second leg"):
        r.jet_minus_background("pt", [0, 5], paired=True)
    mem = Hadrons.from_h5(f"{stem}_hadrons_bulk_wake.h5", decay_to=None)
    assert mem.total()[0] == pytest.approx(1)
    r.close()


def test_events_are_background_plus_wake(stem):
    with JetEvents.from_stem(stem, decay_to=None) as je:
        assert je.modelled_wake and je.n_oversamples(0) == 2
        first = []
        for e in range(2):
            for k in range(2):
                ev = je.jet_event(e, k)
                o = ev["origin"]
                assert (o == ORIGIN["frag"]).sum() == 1
                assert (o == ORIGIN["wake"]).sum() == (3 if k == 0 else 1)
                assert (np.isnan(ev["x"]).any(1) == (o == ORIGIN["wake"])).all()
                assert (ev["pstat"] < 0).sum() == (1 if k == 0 else 0)
                first.append(ev["p"][o == ORIGIN["bulk"]][0, 1])
        assert first == [1, 2, 3, 4]                # each its own background sample


def test_converters(stem, tmp_path):
    from pyglacier import h5_to_root, hepmc3_out
    assert h5_to_root.stem_tags(stem, ["bulk_jet", "bulk_bg", "jet_frag"]) \
        == ["bulk_wake", "bulk_bg", "jet_frag"]
    with JetEvents.from_stem(stem, decay_to=None) as je:
        ev = hepmc3_out._physical_event(je, 1)
        assert np.bincount(ev["origin"]).tolist() == [2, 1, 0, 3]
        pytest.importorskip("pyhepmc")
        g = hepmc3_out.event_to_hepmc(ev)
    status = [p.status for p in g.particles]
    assert status.count(120) == 1 and status.count(1) == 5
    assert all(np.isfinite([v.position.x, v.position.t]).all() for v in g.vertices)


def test_base_level_decays_keep_the_sign(tmp_path):
    f = tmp_path / "a_hadrons_bulk_wake.h5"
    with HadronH5Writer(f, tag="bulk_wake", n_samples=1, positions=False,
                        attrs=hz.tag_attrs("bulk_wake", None, None, decay_level="base")) as w:
        w.append_unit([_had([1.0], pid=111, pstat=-1)], unit=0, event=0, seed=5)
    h = Hadrons.from_h5(f)
    assert len(h.pid) == 2 and (h.pid == 22).all() and (h.pstat < 0).all()
    assert h.total()[0] == -2


# ── the driver's options ────────────────────────────────────────────────────────────
def _driver():
    sys.path.insert(0, str(ROOT / "production" / "prod_jet"))
    spec = importlib.util.spec_from_file_location(
        "rpj_wake_model", ROOT / "production" / "prod_jet" / "run_prod_jet.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_options(path):
    rpj = _driver()

    def args(**kw):
        return SimpleNamespace(**dict(
            wake_model=str(path), wake_model_untested=False, hadrons_only=True, no_deposit=False,
            hard="pythia", wake_record=False, correlated=False, extra_hard=False, surface="none",
            decay_level="base", write_particlize="both", music2_restart=True) | kw)

    a = args()
    rpj.check_wake_model(a)
    assert rpj.surface_legs(a) == {"bg"} == set(rpj.particlize_legs(a)) and not a.music2_restart
    assert rpj.hadron_tags(a) == ("bulk_wake", "bulk_bg", "jet_frag")
    for bad in (dict(hadrons_only=False), dict(no_deposit=True), dict(hard="none"),
                dict(wake_record=True), dict(correlated=True), dict(extra_hard=True),
                dict(surface="both"), dict(decay_level="legacy"), dict(wake_model="/no/file")):
        with pytest.raises(SystemExit, match="wake-model"):
            rpj.check_wake_model(args(**bad))
    with pytest.raises(SystemExit, match="needs --wake-model"):
        rpj.check_wake_model(args(wake_model=None, wake_model_untested=True))
    a, root = args(), ET.fromstring(XML)
    assert rpj.open_wake_model(a, SETTINGS, root).settings["trained_on"] == SETTINGS
    with pytest.raises(SystemExit, match="not trained for this job.*Pb"):
        rpj.open_wake_model(a, dict(SETTINGS, system="Pb+Pb"), root)
    assert rpj.open_wake_model(a, SETTINGS, root).outside == []
    model = rpj.open_wake_model(args(wake_model_untested=True), dict(SETTINGS, system="Pb+Pb"), root)
    assert len(model.outside) == 1 and "Pb+Pb" in model.outside[0]
    with pytest.raises(SystemExit, match="other settings.*T_fo"):
        rpj.open_wake_model(args(wake_model_untested=True), dict(SETTINGS, T_fo=0.14), root)


# --- the network without PyTorch (its counts against the training code's: glacier-ml-wake) ---

CONFIG = dict(n_out=[2, 3], channels=3, pair_channels=2, hidden=8, latent=6, n_m=5, n_b=4,
              width=0.75, dropout=0.1, second_order=True, context=True, context_channels=4,
              extra=0, pair_m=4)


def _weights(n=2, seed=0):
    from pyglacier.wake_network import FEATURES
    rng, f = np.random.default_rng(seed), len(FEATURES)
    kernel = 5 * 2 * 4 * 4
    shapes = {"out": (3, 2, 3), "out2": (3, 2, 3), "level": (2,), "medium.0.weight": (8, f),
              "medium.0.bias": (8,), "medium.3.weight": (6, 8), "medium.3.bias": (6,),
              "kernel.weight": (3 * kernel, 6), "kernel.bias": (3 * kernel,),
              "kernel2.weight": (2 * kernel, 6), "kernel2.bias": (2 * kernel,),
              "kernel4.weight": (3 * kernel, 6), "message.0.weight": (8, 13 + 12),
              "message.0.bias": (8,), "message.2.weight": (16, 8), "message.2.bias": (16,),
              "changed.0.weight": (8, 10), "changed.0.bias": (8,), "changed.2.weight": (6, 8),
              "changed.2.bias": (6,)}
    w = {k: rng.normal(size=(n,) + s) * 0.3 for k, s in shapes.items()}
    odd = [np.array([k.split("@")[0] in names for k in FEATURES]) for names in
           (("v_t", "dphi", "grad_t"), ("v_eta", "deta", "grad_eta"))]
    fixed = {"y": Y, "phi": PHI, "mean": np.zeros(f), "std": np.full(f, 2.0),
             "scale_out": np.ones((2, 3)), "flip_phi": np.where(odd[0], -1, 1),
             "flip_eta": np.where(odd[1], -1, 1)}
    return w | {k: np.repeat(np.asarray(v, float)[None], n, 0) for k, v in fixed.items()}


def _event(M=5, T=30):
    rng = np.random.default_rng(4)
    tau = 0.4 + 0.2 * np.arange(T)
    d = rng.normal(size=(M, 8)) + [2, 0, 0, 0, 3, 0, 0, 0]
    along = rng.uniform(-0.5, 0.5, (M, T, 4))
    along[..., 0] = np.exp(2 - 0.5 * tau + rng.normal(size=(M, 1)))
    around = np.repeat(along[:, :, None], 6, 2) * rng.uniform(0.8, 1.2, (M, T, 6, 4))
    return d, tau, rng.normal(size=(M, T, 3)), along, around


def _turned(event, angle):
    c, s = np.cos(angle), np.sin(angle)
    out = [a.copy() for a in event]
    for a, i in ((out[0], 1), (out[0], 5), (out[2], 0), (out[3], 1), (out[4], 1)):
        x, y = a[..., i].copy(), a[..., i + 1].copy()
        a[..., i], a[..., i + 1] = c * x - s * y, s * x + c * y
    # the gradients are along x and y: by a quarter turn the neighbours change places
    out[4] = out[4][:, :, [3, 2, 0, 1, 4, 5]]
    return out


def test_network_without_torch():
    from pyglacier.wake_network import Network
    net, event = Network(_weights(), CONFIG, 1.0), _event()
    a = net(*event)
    assert a.shape == (2, 3, 16, 32) and np.isfinite(a).all() and np.abs(a).max() > 0
    close = dict(atol=2e-5 * np.abs(a).max(), rtol=0)
    # the mean of the networks, in any order of the droplets
    single = [Network({k: v[i:i + 1] for k, v in _weights().items()}, CONFIG, 1.0)(*event)
              for i in range(2)]
    np.testing.assert_allclose(a, (single[0] + single[1]) / 2, **close)
    np.testing.assert_allclose(net(*(x if x.ndim == 1 else x[::-1] for x in event)), a, **close)
    # a quarter turn about the beam, and the mirror in rapidity
    np.testing.assert_allclose(net(*_turned(event, np.pi / 2)), np.roll(a, 8, -1), **close)
    d, tau, path, along, around = (x.copy() for x in event)
    for x, i in ((d, 3), (d, 7), (path, 2), (along, 3), (around, 3)):
        x[..., i] *= -1
    around = around[:, :, [0, 1, 2, 3, 5, 4]]
    np.testing.assert_allclose(net(d, tau, path, along, around), a[:, :, ::-1], **close)
    # cutting a droplet in two changes nothing
    half = event[0].copy()
    half[0, 4:] /= 2
    two = [np.concatenate([x[:1], x]) if x.ndim > 1 else x for x in (half, *event[1:])]
    two[0][1] = half[0]
    np.testing.assert_allclose(net(*two), a, **close)


def test_silu_far_below_zero():
    from pyglacier.wake_network import Network
    with np.errstate(over="raise", invalid="raise"):
        out = Network(_weights(), CONFIG, 1.0)._silu(np.array([-500, -100, -1, 0, 100], np.float32))
    np.testing.assert_allclose(out, [0, 0, -1 / (1 + np.e), 0, 100], atol=1e-30, rtol=1e-6)


def test_model_file_without_torch(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", None)                 # an import would fail
    share = np.zeros((2, 3, 3, 2))
    share[0, :, 0], share[0, :, 1, 0], share[1, :, 2, 1] = 0.25, 0.5, 1
    info = dict(format=wm.FORMAT, format_version=1, pt_edges=PT, y=Y.tolist(), phi=PHI.tolist(),
                groups=["pi+-", "p"], trained_on=SETTINGS, tau_delay=1.0, networks=[CONFIG] * 2)
    from pyglacier import wake_network
    out, test = tmp_path / "wake.npz", _event()
    names = ("droplets", "tau", "path", "along", "around")
    test = dict(zip(names, test), counts=wake_network.Network(_weights(), CONFIG, 1.0)(*test))

    def write(info, test=test, **more):
        np.savez(out, settings=np.array(json.dumps(info)), pid=np.array([211, -211, 2212]),
                 mass=[0.138, 0.138, 0.938], share=share,
                 **{f"network/{k}": v for k, v in _weights().items()},
                 **{f"test/0/{k}": v for k, v in test.items()}, **more)

    write(info)
    model, (d, *rest) = wm.WakeModel(out), _event()
    assert model.check(SETTINGS) == ([], [], [])
    c = model.counts(d, dict(zip(("tau", "path", "along", "around"), rest)))
    assert c.shape == model.shape and np.abs(c).max() > 0
    h = model.sample(c, seed=1, n_samples=2)
    assert len(h["pid"]) == h["sample_counts"].sum()
    write(info | {"format_version": 99})
    with pytest.raises(ValueError, match="version"):
        wm.WakeModel(out)
    # what this code would calculate in another way than the training, or leave out
    write(info, test=dict(test, counts=test["counts"] * 1.001))
    with pytest.raises(ValueError, match="does not calculate"):
        wm.WakeModel(out)
    write(info, test={})
    with pytest.raises(ValueError, match="no test events"):
        wm.WakeModel(out)
    write(info | {"networks": [CONFIG | {"third_order": True}] * 2})
    with pytest.raises(ValueError, match="third_order"):
        wm.WakeModel(out)
    write(info, **{"network/out3": np.zeros((2, 1))})
    with pytest.raises(ValueError, match="out3"):
        wm.WakeModel(out)
    write(info)
    assert wm.WakeModel(out).test_difference < 1e-6
    for name, value in (("E_FREEZE", 0.5), ("FRACTIONS", (0.0, 0.2, 0.5, 0.75, 1.0))):
        with monkeypatch.context() as patch:
            patch.setattr(wake_network, name, value)
            with pytest.raises(ValueError, match="does not calculate"):
                wm.WakeModel(out)
    (tmp_path / "wake.pt").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="needs PyTorch"):
        wm.WakeModel(tmp_path / "wake.pt")
