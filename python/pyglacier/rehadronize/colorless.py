"""
pyglacier.rehadronize.colorless (until 1.0.0 production/prod_OO_isr/rehadronize_colorless.py, now a thin
script with the same options in production/common/; also ``glacier-rehadronize colorless``)

Hadronize the jets of a jet_frag file again with COLORLESS (JETSCAPE's string fragmentation without
colour flow), from the final partons the file stored (partons/: Matter/LBT's output with the recoils,
pstat 1, and the holes, pstat -1).  The companion of rehadronize_jets.py, which repeats iColored from
hadronization_input/.  With both, the same partons can be hadronized either way: the hadronization's
own effect on R_AA, at fixed energy loss.

    python rehadronize_colorless.py IN_hadrons_jet_frag.h5 --out OUT_hadrons_jet_frag.h5
    python rehadronize_colorless.py IN.h5 --out OUT.h5 --hadronize-xml <glacier-analysis>/analysis/AuAu-RHIC/refs/hadronize_pp19_icdecays.xml
    python rehadronize_colorless.py IN.h5 --out OUT.h5 --n-frag 10 --eta-max 1.5     # 10 fragmentations, |eta| < 1.5

Colorless (X-SCAPE ColorlessHadronization) takes the <JetHadronization> block of --hadronize-xml
(default ../config/hadronize.xml; eCMforHadronization from the source job's XML, or --ecm-hadronization).  With take_recoil it
hadronizes the positive partons (pstat 0, 1; the O+O chain's status 1000, PythiaIsrGun's hard partons and
their Matter daughters, is relabelled 0 first, else Colorless drops them) and, separately, the holes into
hadrons with pstat -1
(stored with E > 0): an analysis subtracts those (analysis/AuAu-RHIC/auau_raa.py does).  The beam
remnants and the colour-balancing partons of iColored (hadronization_input/) are not used.

Output: a jet_frag file (pyglacier.hadrons_h5) with --n-frag samples (fragmentations) per event, at full
acceptance or, with --eta-max, only the hadrons at |eta| < ETA_MAX (as the jobs' --eta-max), the source's units/ event
record (pthat, window, weights, the hard partons' rapidities, Glauber values), initiators/ and partons/,
the source's cross sections and parton cut (attributes), and rehadronized_from / hadronization =
colorless.  The job's source_uuid and the event -> bulk map (units/bg_unit) are carried over too: put
the new file next to the job's <stem>_hadrons_bulk_bg.h5 (same stem) and HadronFileReader pairs every
fragmentation of an event with that event's bulk sample(s).  Seeds: pyglacier.hadronizer's per-unit scheme from --seed and the source's file name.
"""

from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET

import numpy as np

from .. import prod as jsprod, workdir as jswd  # noqa: F401
from ..prod import (bulk as jsbulk, hadronization as jshad, hard as jshard,  # noqa: F401
                    options as jsopt, xmledit as jsxml)
from ._common import config_dir, no_partons_message

#: the productions' config/ (user XMLs, hadronize.xml, grid YAMLs): production/config of the
#: checkout or the installed tree; the scripts in production/common pass their own
CONFIG = config_dir()

#: event-record columns carried over (when the source has them); bg_unit (the event's bulk unit),
#: n_cells_bg and n_showers as run_prod_jet_single.py writes them, so that HadronFileReader pairs the new
#: jet file with the job's bulk file (<stem>_hadrons_bulk_bg.h5 in the same folder)
UNIT_KEYS = ("jet_hit_boundary", "bg_hit_boundary",          # MUSIC cut the event off
             "pthat", "pthat_bin", "event_weight", "parton_pt_lead", "parton_pt_sub", "parton_y_lead",
             "parton_y_sub", "glauber_b", "glauber_ncoll", "glauber_npart", "has_medium", "tau0_music",
             "sigma_gen", "sigma_err", "hydro_event", "hydro_ran", "reuse_index", "bg_unit", "n_cells_bg",
             "n_showers")
#: file attributes carried over
ATTR_KEYS = ("pthat_bins", "pthat_bin_sigma_gen", "pthat_bin_sigma_err", "pthat_bin_n_accepted",
             "pthat_bin_sigma_gen_raw", "pthat_bin_sigma_err_raw", "pthat_bin_acceptance", "pthat_bin_n_tried",
             "pthat_bin_n_kept", "pthat_bin_seeds", "parton_ymax", "parton_y_mode", "parton_ptmin", "prod_user_xml",
             "prod_hard", "system", "eloss", "prod_seed", "subtract_hard_momentum", "hard_pair_string_veto",
             "reuse",
             # the production job's identity: HadronFileReader checks that every hadron file of a stem
             # has the same source_uuid, so the new jet file pairs with the job's bulk file, not another's
             "source_uuid", "bulk_bg", "prod_index", "prod_campaign")


def parse_args(argv=None, config=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("jet_frag", help="a <stem>_hadrons_jet_frag.h5 with partons/")
    p.add_argument("--out", required=True, help="the new jet_frag file")
    p.add_argument("--hadronize-xml", default=os.path.join(config or CONFIG, "hadronize.xml"),
                   dest="hadronize_xml", help="its <JetHadronization> (name colorless)")
    p.add_argument("--ecm-hadronization", type=float, default=None, dest="ecm_hadronization",
                   help="Colorless's eCMforHadronization [GeV] (a beam remnant carries 1/6 of it); default: the "
                        "collision's sqrt(s_NN) from the source job's XML.  E.g. 2510 for Pb+Pb 5.02 TeV, as "
                        "JETSCAPE's arXiv:2204.01163 XML")
    p.add_argument("--seed", type=int, default=1, help="base seed of the fragmentation (default 1)")
    p.add_argument("--n-frag", type=int, default=1, dest="n_frag",
                   help="fragmentations per event (oversamples of the same partons; default 1). Sample 0 has "
                        "the seed of a 1-sample run; analyses average the samples per event")
    p.add_argument("--eta-max", type=float, default=None, dest="eta_max",
                   help="store only hadrons with |eta| < ETA_MAX (default: all; the production jobs' "
                        "--eta-max, e.g. 1.5, keeps the files small)")
    from pyglacier import hadronizer as hz
    hz.add_decay_level_option(p)
    p.add_argument("--build", default=jsprod.BUILD)
    p.add_argument("--main-xml", default=jsprod.MAIN_XML, dest="main_xml")
    p.add_argument("--job", action="store_true",
                   help="the job's own Colorless, for a file Colorless made in the job (run_prod_vacuum.py, "
                        "run_prod_jet_single.py, run_prod_jet.py --hadrons-only, hadronize.py): its recorded "
                        "<JetHadronization> (hadronize_xml) as it is, its seeds (base_seed and the source_uuid "
                        "key), fragmentations, selection and precision -- the job's hadrons again (what "
                        "glacier-rehadronize replay --check compares); not with the settings options above")
    p.add_argument("--workdir", default=None, help="scratch directory (default: next to --out)")
    p.add_argument("--force", action="store_true", help="overwrite --out")
    a = p.parse_args(argv)
    if a.job and (any(x in (argv if argv is not None else sys.argv[1:]) for x in
                      ("--hadronize-xml", "--ecm-hadronization", "--seed", "--n-frag", "--eta-max",
                       "--decay-level"))):
        p.error("--job replays the job's settings: not with --hadronize-xml, --ecm-hadronization, "
                "--seed, --n-frag, --eta-max or --decay-level")
    return a


def job_settings(h):
    """--job: what the open jet_frag file ``h`` was made with -> dict(had (the <JetHadronization>
    element), seed, key, n_frag, eta_max, keep_bits, charged_only, positions, decay_level)."""
    from pyglacier import hadronizer as hz
    from pyglacier.hadrons_h5 import hadron_precision, hadron_selection

    text = str(h.attrs.get("hadronize_xml", ""))
    if not text:
        sys.exit(f"rehadronize_colorless.py: --job: {h.filename} records no hadronize_xml")
    root = ET.fromstring(text)
    had = root if root.tag == "JetHadronization" else root.find("JetHadronization")
    if had is None or (had.findtext("name") or "").strip().lower() != "colorless":
        sys.exit(f"rehadronize_colorless.py: --job: {h.filename} was not made by Colorless")
    uuid = str(h.attrs.get("source_uuid", "") or h.attrs.get("file_uuid", ""))
    sel, prec = hadron_selection(h.filename), hadron_precision(h.filename)
    return {"had": had, "seed": int(h.attrs.get("base_seed", 1)),
            "key": hz.uuid_key(uuid) if uuid else None, "n_frag": int(h.attrs["n_samples"]),
            "eta_max": sel["eta_max"], "charged_only": sel["charged_only"],
            "positions": sel["positions"], "keep_bits": prec,
            "decay_level": str(h.attrs.get("decay_level", "legacy"))}


def main(argv=None, config=None) -> int:
    a = parse_args(argv, config)
    import h5py
    import hdf5plugin  # noqa: F401
    from pyglacier import hadronizer as hz
    from pyglacier import pyjetscape_core as core

    src, out = os.path.abspath(a.jet_frag), os.path.abspath(a.out)
    if os.path.exists(out) and not a.force:
        sys.exit(f"rehadronize_colorless.py: {out} exists (--force to overwrite)")
    with h5py.File(src) as h:
        if "partons/data" not in h:
            sys.exit(no_partons_message("rehadronize_colorless.py", src))
        n = int(h.attrs["nunits_written"])
        po = h["partons/offsets"][: n + 1]
        par = h["partons/data"][: po[-1]].astype(np.float64)
        io = h["initiators/offsets"][: n + 1] if "initiators/offsets" in h else None
        ini = h["initiators/data"][: io[-1]].astype(np.float64) if io is not None else None
        units = {k: h[f"units/{k}"][:n] for k in UNIT_KEYS if f"units/{k}" in h}
        attrs = {k: h.attrs[k] for k in ATTR_KEYS if k in h.attrs}
        ecm = hz.collision_ecm(str(h.attrs.get("prod_user_xml", "")))
        job = job_settings(h) if a.job else None
        unit_ids = h["units/unit"][:n] if "units/unit" in h else np.arange(n)
    if a.ecm_hadronization is not None:
        ecm = a.ecm_hadronization

    if job:                                    # the recorded block as it is: eCM and decays included
        had = job["had"]
        a.seed, a.n_frag, a.eta_max, a.decay_level = (job["seed"], job["n_frag"], job["eta_max"],
                                                      job["decay_level"])
        writer_kw = {"keep_bits": job["keep_bits"], "charged_only": job["charged_only"],
                     "positions": job["positions"]}
    else:
        root = ET.parse(a.hadronize_xml).getroot()
        had = root.find("JetHadronization")
        if had is None or (had.findtext("name") or "").strip().lower() != "colorless":
            sys.exit(f"rehadronize_colorless.py: {a.hadronize_xml}: need <JetHadronization><name>colorless")
        if ecm:
            hz.set_hadronization_ecm(root, ecm)
        hz.check_decay_level_args("rehadronize_colorless.py", a.decay_level, eta_max=a.eta_max)
        try:
            hz.apply_decay_level(had, a.decay_level)
        except ValueError as err:
            sys.exit(f"rehadronize_colorless.py: {err}")
        writer_kw = {"keep_bits": {"p": None, "x": None}, "charged_only": False, "positions": False}
    had_text = ET.tostring(had, encoding="unicode")

    workdir = os.path.abspath(a.workdir or (os.path.splitext(out)[0] + "_work"))
    os.makedirs(workdir, exist_ok=True)
    job_xml = os.path.join(workdir, "rehad_job.xml")
    with open(job_xml, "w") as f:
        f.write("<jetscape><nEvents>1</nEvents><debug>off</debug><remark>off</remark><vlevel>0</vlevel>"
                "<Random><seed>1</seed></Random>" + had_text + "</jetscape>")
    main_xml = os.path.join(workdir, "jetscape_main.xml")
    jswd._absolute_parent_paths(a.main_xml, main_xml, a.build)
    cwd = os.getcwd()
    os.chdir(workdir)
    try:
        jetscape = core.JetScapePerEvent()           # reads the XML only; Colorless runs on given partons
        jetscape.SetXMLMainFileName(main_xml)
        jetscape.SetXMLUserFileName(job_xml)
        jetscape.Init()
        colorless = core.create_module("ColorlessHadronization")
        colorless.Init()
        import uuid
        key = (job["key"] if job else                                # the job's seeds, or new ones
               hz.uuid_key(str(uuid.uuid5(uuid.NAMESPACE_URL, os.path.basename(src)))))   # reproducible per source
        h = hz.Hadronizer(core, colorless=colorless, base_seed=a.seed, prod=key)
        meta = {**attrs, "source": os.path.basename(src), "rehadronized_from": src, "hadronization": "colorless",
                "hadronize_xml": had_text, "base_seed": a.seed, "seed_scheme": "production_file",
                "hadrons_only": True, "legs": ["jet"], "music_input": "", "x_had": "none", "n_frag": a.n_frag,
                **hz.tag_attrs("jet_frag", core, {}, decay_level=a.decay_level)}
        if job:
            meta["replays_job"] = True
        h.open("jet_frag", out, n_samples=a.n_frag, attrs=meta, eta_max=a.eta_max,
               initiators=ini is not None, partons=True, **writer_kw)
        n_neg = n_pos = 0
        try:
            for i in range(n):
                p_i = par[po[i]: po[i + 1]].copy()
                # PythiaIsrGun marks the hard partons 1000 and Matter's daughters keep it; Colorless takes
                # only 0, 1, 22, -1 and would drop them (README "Not working yet: Matter + LBT with
                # ColorlessHadronization", problem 1): hadronize them as shower partons
                if not job:                            # --job: the partons as the job's Colorless got them
                    p_i[p_i[:, 2] == 1000, 2] = 0
                ini_i = ini[io[i]: io[i + 1]] if ini is not None else None
                sc = {k: (v[i].item() if hasattr(v[i], "item") else v[i]) for k, v in units.items()}
                u = int(unit_ids[i])
                frags = h.fragments(u, p_i, [h.seed("jet_frag", u, k) for k in range(a.n_frag)],
                                    initiators=ini_i, **sc)
                for fr in frags:
                    ps = np.asarray(fr["pstat"]) if len(fr["pid"]) else np.zeros(0)
                    n_neg += int((ps == -1).sum()); n_pos += int((ps != -1).sum())
            h.set_attrs({"nevents": n, "complete_job": True})
        finally:
            h.close(complete=True)
    finally:
        os.chdir(cwd)
    print(f"rehadronize_colorless.py: {os.path.basename(src)} -> {out}: {n} events, "
          f"{n_pos / max(n * a.n_frag, 1):.1f} hadrons and {n_neg / max(n * a.n_frag, 1):.1f} hole hadrons (pstat -1) "
          f"per event and fragmentation, {a.n_frag} fragmentation(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
