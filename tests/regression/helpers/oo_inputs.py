#!/usr/bin/env python3
"""Small O+O physics-run samples for the analysis regression (analysis_inputs.toml, oo_phys):
the analyses' own sample driver, OO-RHIC/oo_bias.py (its commands, seeds and output layout),
with one short job per sample instead of 500-event jobs.

    python oo_inputs.py ANALYSIS_ROOT OUT [-j N] NAME[:EVENTS] ...
"""
import argparse
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("analysis", help="the analyses' root (with OO-RHIC/oo_bias.py)")
ap.add_argument("out")
ap.add_argument("-j", type=int, default=4)
ap.add_argument("--no-xml-check", action="store_true",
                help="run p+p samples although config/pp200_isr_rhictune.xml is not the O+O XML with "
                     "p+p nuclei (at the glacier-transition pin it differs in <Eloss><tStart>: 0.5 "
                     "against 0.6 since d7cc163); fine for fixed inputs, not for physics")
ap.add_argument("names", nargs="+", help="oo_bias.py samples, NAME:EVENTS (one job of EVENTS)")
a = ap.parse_args()
sys.path.insert(0, str(Path(a.analysis) / "OO-RHIC"))
import oo_bias as B  # noqa: E402

if a.no_xml_check:
    import rhictune_xml  # noqa: E402
    rhictune_xml.check = lambda quiet=False: 0

B.OUT = Path(a.out)
names = []
for item in a.names:
    name, _, ev = item.partition(":")
    total, _per_job, windows, extra, with_jet = B.SAMPLES[name]
    n = int(ev or 40)
    B.SAMPLES[name] = (n, n, windows, extra, with_jet)
    names.append(name)
sys.exit(B.run(names, a.j, False, 2))
