"""
tests/test_pthat_bins.py

run_prod_jet.py --pthat-bins: parsing the windows and checking them against the other
options (which also sets --reuse).  Nothing here needs the compiled extension or a build.

    pytest tests/test_pthat_bins.py -q
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "production"


def _run_prod_jet():
    spec = importlib.util.spec_from_file_location(
        "_run_prod_jet_t", EXAMPLE / "prod_jet" / "run_prod_jet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rpj = _run_prod_jet()


def _args(**kw):
    a = dict(pthat_bins=None, jets_per_bin=1, hard="pythia", pthat_min=None, pthat_max=None,
             reuse=1, events=6, parton_ymax=None, parton_y_mode="leading")
    a.update(kw)
    return SimpleNamespace(**a)


def test_parse_pthat_bins():
    assert rpj.parse_pthat_bins("20-40,50-70") == [(20.0, 40.0), (50.0, 70.0)]
    assert rpj.parse_pthat_bins(" 0-10 , 10.5-20 ,") == [(0.0, 10.0), (10.5, 20.0)]
    for bad in ("", "20", "40-20", "20-40-60", "a-b", "20.25-40", "-5-10"):
        with pytest.raises(ValueError):
            rpj.parse_pthat_bins(bad)
    assert rpj.pthat_bins_text([(20.0, 40.0), (50.5, 70.0)]) == "20 40 50.5 70"


def test_check_pthat_bins_sets_reuse():
    a = _args(pthat_bins="20-40,50-70,70-90", jets_per_bin=2, events=12)
    rpj.check_pthat_bins(a)
    assert a.reuse == 6 and a.pthat_windows == [(20, 40), (50, 70), (70, 90)]
    b = _args()
    rpj.check_pthat_bins(b)                          # no windows: nothing changes
    assert b.reuse == 1 and b.pthat_windows is None


@pytest.mark.parametrize("kw", [
    dict(jets_per_bin=2),                                        # without --pthat-bins
    dict(pthat_bins="20-40,50-70", hard="pgun"),
    dict(pthat_bins="20-40,50-70", pthat_min=10.0),
    dict(pthat_bins="20-40,50-70", reuse=2),                     # --reuse is set from it
    dict(pthat_bins="20-40,50-70", jets_per_bin=0),
    dict(pthat_bins="20-40,50-70", events=5),                    # not a multiple of 2
])
def test_check_pthat_bins_refuses(kw):
    with pytest.raises(ValueError):
        rpj.check_pthat_bins(_args(**kw))


def test_check_parton_ycut():
    rpj.check_parton_ycut(_args())                                   # no cut
    rpj.check_parton_ycut(_args(parton_ymax=0.6, parton_y_mode="both"))
    rpj.check_parton_ycut(_args(parton_ymax=0.6, pthat_bins="10-20,20-30"))


@pytest.mark.parametrize("kw", [
    dict(parton_y_mode="both"),                                  # a mode without a cut
    dict(parton_ymax=0.6, hard="pgun"),
    dict(parton_ymax=0.0),
    dict(parton_ymax=-1.0),
])
def test_check_parton_ycut_refuses(kw):
    with pytest.raises(ValueError):
        rpj.check_parton_ycut(_args(**kw))


def test_check_parton_ptcut():
    rpj.check_parton_ycut(_args(parton_ptmin=115.0))                 # via check_parton_ycut
    rpj.check_parton_ycut(_args(parton_ptmin=115.0, parton_ymax=1.0, parton_y_mode="both",
                                pthat_bins="60-105,105-125"))
    rpj.check_parton_ycut(_args())                                   # a driver without it


@pytest.mark.parametrize("kw", [
    dict(parton_ptmin=115.0, hard="pgun"),
    dict(parton_ptmin=0.0),
    dict(parton_ptmin=-5.0),
])
def test_check_parton_ptcut_refuses(kw):
    with pytest.raises(ValueError):
        rpj.check_parton_ycut(_args(**kw))


def test_parton_cut_desc_and_attrs():
    a = _args(parton_ptmin=115.0, parton_ymax=1.0, parton_y_mode="both")
    assert rpj.parton_cut_desc(a) == ", partons |y| < 1 (both), hardest parton pT > 115 GeV"
    assert rpj.parton_cut_attrs(a) == {"parton_ymax": 1.0, "parton_y_mode": "both",
                                       "parton_ptmin": 115.0}
    assert rpj.parton_cut_desc(_args()) == "" and rpj.parton_cut_attrs(_args()) == {}


def test_configure_pythia_gun_parton_ptmin():
    import xml.etree.ElementTree as ET

    def gun(xml="<PythiaGun><pTHatMin>10</pTHatMin><pTHatMax>20</pTHatMax></PythiaGun>"):
        return ET.fromstring(xml)

    base = dict(trigger=None, trigger_ymax=None, lepton_ptmin=None, lepton_etamax=None,
                pthat_windows=[(60.0, 105.0), (105.0, 125.0)])
    pg = gun()
    assert rpj.configure_pythia_gun(_args(parton_ptmin=115.0, **base), pg) == []
    assert pg.findtext("partonPtMin").strip() == "115"
    # a template's cut goes without the option
    pg = gun("<PythiaGun><partonPtMin>90</partonPtMin></PythiaGun>")
    assert rpj.configure_pythia_gun(_args(**base), pg) == []
    assert pg.find("partonPtMin") is None
