"""pyglacier.prod.options -- the production drivers' shared command-line options, their checks
and how they reach the job XML: the HDF5 output, the energy loss's threads and start, MUSIC's
active region and hydro fixes, the strings on the GPU, the framework's copy of the medium
(--bulk-info), the environment check.  Until js-contrib
v1.9 in example/prod_AuAu_0_10/run_prod.py, which the drivers loaded by its path."""

from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET

from .. import paths as _paths
from ..workdir import pythia_data_problem, seed_args_problems

def add_h5_args(p: argparse.ArgumentParser) -> None:
    """--compression / --keep-bits for the HDF5 writers; see ../../../../docs/README_h5_optim.md."""
    p.add_argument("--compression", default="blosc-zstd", metavar="SPEC",
                   help="HDF5 filter for the evolutions: blosc-zstd (default), blosc-lz4 "
                        "(fastest write), lzf (the old default), gzip[:N], none, or "
                        "blosc-<codec>[:level][+shuffle|+bitshuffle]")
    p.add_argument("--keep-bits", type=int, default=None, metavar="N", dest="keep_bits",
                   help="round the evolutions to N float32 mantissa bits before compressing "
                        "(lossy: relative error <= 2^-(N+1); 12 -> 1.2e-4 and ~2x smaller "
                        "files). Default: bit-exact")


def add_eloss_threads_arg(p: argparse.ArgumentParser, default: int | None = None) -> None:
    """--eloss-threads for the jet drivers (X-SCAPE <Eloss><nThreads>).  default: what the
    driver runs with when neither the option nor the user XML sets it (None: X-SCAPE's 0)."""
    dflt = ("the XML's (0)" if default is None else
            f"{default} in this driver, or the user XML's <nThreads> if it has one (serial, "
            "with a note, on an X-SCAPE without the setting)")
    p.add_argument("--eloss-threads", type=int, default=None, dest="eloss_threads",
                   metavar="N",
                   help="X-SCAPE <Eloss><nThreads>: run the showers of an event (one per "
                        "shower-initiating parton) in parallel with OpenMP. 0: serial; "
                        f"N > 0: N threads; -1: OMP_NUM_THREADS. Default: {dflt}. The "
                        "results do not depend on N, but differ from 0 (every shower has "
                        "its own random streams and colour tags): use one setting for all "
                        "jobs of a campaign. Needs X-SCAPE with <Eloss><nThreads> in its "
                        "main XML (branch eloss_omp)")


def add_active_region_arg(p: argparse.ArgumentParser) -> None:
    """--active-region for the drivers (MUSIC4GPU <Hydro><MUSIC><active_region_eps>)."""
    p.add_argument("--active-region", type=float, default=None, dest="active_region",
                   metavar="EPS",
                   help="MUSIC <active_region_eps> [GeV/fm^3]: the GPU evolves only the "
                        "blocks of 8 x 8 x 4 cells within 3 cells of matter (e > EPS, e.g. "
                        "1e-5) or of a source, and keeps the vacuum frozen (CUDA builds; "
                        "Metal too, not yet validated; the CPU evolves the whole grid). "
                        "0: the whole grid. "
                        "Default: the XML's (0). Differs from 0 at the vacuum level only, "
                        "but use one setting for all jobs of a campaign. Needs X-SCAPE with "
                        "<active_region_eps> in its main XML (branch active_region)")


def apply_active_region(a, music, main_xml: str) -> list:
    """Put --active-region into the job XML's first <Hydro><MUSIC> block (every MUSIC
    instance reads it there); returns problems."""
    if a.active_region is None:
        return []
    if a.active_region < 0:
        return ["--active-region must be >= 0"]
    if ET.parse(main_xml).getroot().find("Hydro/MUSIC/active_region_eps") is None:
        return [f"--active-region is set, but {main_xml} has no <Hydro><MUSIC>"
                "<active_region_eps> (X-SCAPE without the active region, branch "
                "active_region): drop it, or update X-SCAPE"]
    node = music.find("active_region_eps")
    if node is None:
        node = ET.SubElement(music, "active_region_eps")
    node.text = f" {a.active_region:g} "
    return []


def add_active_region_jet_arg(p: argparse.ArgumentParser) -> None:
    """--active-region-jet for run_prod_jet.py (the active region of MUSIC_2 alone)."""
    p.add_argument("--active-region-jet", default=None, dest="active_region_jet",
                   metavar="EPS[,HALO]",
                   help="the jet leg's own active region: MUSIC_2 evolves only the blocks "
                        "within HALO cells (default 4) of a cell with e > EPS [GeV/fm^3] or "
                        "of a source, e.g. 0.1 (0.4 of the freeze-out energy density), "
                        "about half of its blocks; it still starts from MUSIC_1's "
                        "checkpoint. Only its freeze-out surface is used, so EPS can be far "
                        "above --active-region's vacuum level; the background is not "
                        "touched (its evolution is the medium the showers and the liquefier "
                        "read). Needs --hadrons-only or --particlize-only (outside its "
                        "region the jet leg's stored evolution is frozen), EPS below the "
                        "freeze-out energy density, and X-SCAPE and music4gpu with the "
                        "active region per MUSIC instance (CUDA and Metal). Wake within "
                        "0.03 %% per event at 0.1,4; one setting for all jobs of a "
                        "campaign. With --active-region for the background too, its halo "
                        "must not be below this one (default 3: use EPS,3)")


def parse_active_region_jet(text: str) -> tuple:
    """'EPS' or 'EPS,HALO' -> (eps [GeV/fm^3], halo [cells]); ValueError with the reason."""
    parts = [t.strip() for t in str(text).split(",")]
    if len(parts) not in (1, 2) or not all(parts):
        raise ValueError(f"expected EPS or EPS,HALO, got {text!r}")
    try:
        eps = float(parts[0])
        halo = int(parts[1]) if len(parts) == 2 else 4
    except ValueError:
        raise ValueError(f"expected a number and a whole number of cells, got {text!r}") from None
    if not eps > 0:
        raise ValueError("EPS must be > 0 (leave the option out for the whole grid)")
    if halo < 1:
        raise ValueError("HALO must be at least 1 cell")
    return eps, halo


def apply_active_region_jet(a, music_bg, music_jet, main_xml: str, *, stores_jet_leg: bool,
                            restart: bool) -> list:
    """Put --active-region-jet into MUSIC_2's own <Hydro><MUSIC> block (which overrides
    the first block for that instance) and the jet leg's region into a.hydro; returns
    problems.  A region the user XML gives MUSIC_2 itself is checked in the same way.

    music_bg, music_jet: the job XML's first (MUSIC_1) and second (MUSIC_2) MUSIC blocks.
    stores_jet_leg: the job keeps the jet leg's evolution (a pair file).
    restart: MUSIC_2 starts from MUSIC_1's checkpoint (--music2-restart)."""
    main = ET.parse(main_xml).getroot().find("Hydro/MUSIC")

    def bg_value(tag, default):
        node = music_bg.find(tag)
        if node is None and main is not None:
            node = main.find(tag)
        return float(node.text.strip()) if node is not None else default
    bg_eps, bg_halo = bg_value("active_region_eps", 0.0), bg_value("active_region_halo", 3)

    spec = getattr(a, "active_region_jet", None)
    if spec is not None:
        what = "--active-region-jet"
        try:
            eps, halo = parse_active_region_jet(spec)
        except ValueError as e:
            return [f"--active-region-jet: {e}"]
    else:
        what = "MUSIC_2's own <active_region_eps>"
        node = music_jet.find("active_region_eps")
        if node is None:
            return []                      # the first block's region for both legs
        try:
            eps = float(node.text.strip())
            halo = float((music_jet.findtext("active_region_halo") or str(bg_halo)).strip())
        except ValueError:
            return ["MUSIC_2's own <active_region_eps> / <active_region_halo> are not numbers"]
        if eps <= 0:
            return []                      # the whole grid for the jet leg
    problems = []
    with open(main_xml) as f:
        main_text = f.read()
    if "active_region_per_instance" not in main_text:
        problems.append(f"{what} is set, but {main_xml} does not name "
                        "active_region_per_instance: this X-SCAPE reads the active region "
                        "from the first <Hydro><MUSIC> block only, so MUSIC_2 would evolve "
                        "the background's region (glacier-hic/X-SCAPE#17): drop it, or "
                        "update X-SCAPE")
    if stores_jet_leg:
        problems.append(f"{what} needs --hadrons-only or --particlize-only: outside its "
                        "region the jet leg's cells are frozen, so a pair file's wake "
                        "field would be wrong in the dilute part")
    if not restart:
        problems.append(f"{what} needs the MUSIC_2 restart (it was validated with the jet "
                        "leg starting from MUSIC_1's checkpoint): drop --no-music2-restart")
    if bg_eps > 0 and (eps < bg_eps or halo > bg_halo):
        problems.append(f"{what} ({eps:g}, halo {halo:g}): the background's region "
                        f"(active_region_eps {bg_eps:g}, halo {bg_halo:g}) has to contain "
                        "the jet leg's, or MUSIC_2 cannot start from MUSIC_1's checkpoint: "
                        "a threshold not below the background's and a halo not above it "
                        f"(e.g. --active-region-jet {max(eps, bg_eps):g},{min(int(halo), int(bg_halo))}, "
                        f"or <active_region_halo> {int(halo)} in the first <Hydro><MUSIC> block)")
    if problems:
        return problems
    if spec is not None:
        for tag, value in (("active_region_eps", f"{eps:g}"), ("active_region_halo", str(halo))):
            node = music_jet.find(tag)
            if node is None:
                node = ET.SubElement(music_jet, tag)
            node.text = f" {value} "
    if getattr(a, "hydro", None) is not None:
        a.hydro["active_region_jet"] = [eps, int(halo)]
    return []


def add_face_flux_arg(p: argparse.ArgumentParser) -> None:
    """--face-flux for the drivers (MUSIC4GPU <Hydro><MUSIC><kt_face_flux>)."""
    p.add_argument("--face-flux", action="store_true", dest="face_flux",
                   help="MUSIC <kt_face_flux> 1: the GPU computes the KT flux through every "
                        "face once instead of once in each of the two cells that share it "
                        "(3+1D, CUDA builds: the ideal step about a third faster; on Metal "
                        "it is slower, leave it off; a 2+1D grid keeps the fluxes per "
                        "cell). The same "
                        "scheme, but not the same bits (float rounding: yields within "
                        "2e-7, v2 within 2e-5): use one setting for all jobs of a "
                        "campaign. Needs the conservation fixes (not --no-hydro-fixes) "
                        "and X-SCAPE with <kt_face_flux> in its main XML")


def apply_face_flux(a, music, main_xml: str) -> list:
    """Put --face-flux into the job XML's first <Hydro><MUSIC> block (every MUSIC instance
    reads it there) and the value the job runs with into a.hydro; returns problems.  Call
    it after apply_hydro_fixes (it reads a.hydro); a driver without that record (the
    one-stage driver) gets the tag alone."""
    hydro = getattr(a, "hydro", None)
    if getattr(a, "face_flux", False):
        if ET.parse(main_xml).getroot().find("Hydro/MUSIC/kt_face_flux") is None:
            return [f"--face-flux is set, but {main_xml} has no <Hydro><MUSIC>"
                    "<kt_face_flux> (X-SCAPE before glacier-hic/X-SCAPE#18): drop it, or "
                    "update X-SCAPE"]
        node = music.find("kt_face_flux")
        if node is None:
            node = ET.SubElement(music, "kt_face_flux")
        node.text = " 1 "
    node = music.find("kt_face_flux")
    if node is None:
        main = ET.parse(main_xml).getroot().find("Hydro/MUSIC")
        node = main.find("kt_face_flux") if main is not None else None
    on = int(node.text.strip()) if node is not None else 0
    if hydro is not None:
        hydro["kt_face_flux"] = on
        if on and not hydro.get("symmetric_flux_fallback", 0):
            return ["<kt_face_flux> 1 (--face-flux) needs <symmetric_flux_fallback> 1: the "
                    "faces' fluxes are the symmetric rule's (music4gpu would compute the "
                    "fluxes per cell, with a warning); drop --no-hydro-fixes or --face-flux"]
    return []


def add_string_gpu_arg(p: argparse.ArgumentParser) -> None:
    """--string-gpu for the drivers (MUSIC4GPU <Hydro><MUSIC><string_source_gpu>)."""
    p.add_argument("--string-gpu", action="store_true", dest="string_gpu",
                   help="MUSIC <string_source_gpu> 1: the 3dMCGlauber strings' "
                        "energy-momentum source filled on the GPU (Metal or CUDA) instead "
                        "of the CPU's loop over all cells, the main CPU cost of a 3D medium. "
                        "Float, not bit-identical with the CPU fill (1e-6 of the source): use "
                        "one setting for all jobs of a campaign. Only without baryon source "
                        "(Include_Rhob 0) and pre-flow; otherwise MUSIC keeps the CPU fill "
                        "and says why. Needs X-SCAPE with <string_source_gpu> in its main "
                        "XML (X-SCAPE PR #200)")


def add_bulk_info_arg(p: argparse.ArgumentParser) -> None:
    """--bulk-info for the drivers whose MUSIC hands its evolution to the framework (Matter, LBT
    and the liquefier read it): MUSIC's <slim_bulk_info>, slim by default.  run_prod_jet.py and
    run_prod_oo_isr.py have their own (the same choices and default)."""
    p.add_argument("--bulk-info", choices=("slim", "full"), default="slim", dest="bulk_info",
                   help="MUSIC's framework copy of the evolution, which Matter, LBT and the "
                        "liquefier read: 'slim' (default) keeps e, s, T, vx, vy, vz per cell "
                        "(24 instead of 112 bytes; a 3D Pb+Pb 0-10%% job peaks at ~13 GB "
                        "instead of ~30), the same output; 'full' the whole FluidCellInfo, for "
                        "modules that read P, pi^{mu nu}, Pi or the mu's from it, or build a "
                        "surface from it (<Hydro><MUSIC><slim_bulk_info>).  MUSIC's own "
                        "freeze-out surface (iSS, the bulk and particlize files) is complete "
                        "either way.  With a pre-equilibrium history in memory "
                        "(<Preequilibrium><evolutionInMemory> 1, the 2+1D free-streaming "
                        "chains) MUSIC keeps the full copy and says so")


def apply_bulk_info(a, music, xml_set=()) -> list:
    """Put --bulk-info into a <Hydro><MUSIC> block (<slim_bulk_info>); returns problems.  An
    --xml-set of the tag must agree with the option (e.g. slim_bulk_info=1 with the default):
    the option sets it."""
    want = int(a.bulk_info == "slim")
    for s in xml_set:
        path, _, val = s.partition("=")
        if path.strip().rstrip("/").endswith("slim_bulk_info"):
            try:
                ok = int(float(val)) == want
            except ValueError:
                ok = False
            if not ok:
                return [f"--xml-set {s} contradicts --bulk-info {a.bulk_info}: use --bulk-info "
                        "slim|full (slim is the default)"]
    node = music.find("slim_bulk_info")
    if node is None:
        node = ET.SubElement(music, "slim_bulk_info")
    node.text = f" {int(a.bulk_info == 'slim')} "
    return []


def preeq_in_memory(root, main_xml: str | None = None) -> bool:
    """<Preequilibrium><evolutionInMemory> of the job (user XML, else the main XML, which has 1):
    with it on, MUSIC hands over the full copy whatever <slim_bulk_info> says."""
    for r in (root, *([ET.parse(main_xml).getroot()] if main_xml else [])):
        v = (r.findtext("Preequilibrium/evolutionInMemory") or "").strip()
        if v:
            return v not in ("0", "0.0")
    return False


def check_bulk_info(a, music_task, prog: str, preeq: bool = False) -> str:
    """After Init: the copy MUSIC hands over -> 'slim' or 'full', printed; exits if it is not the
    one asked for, unless a pre-equilibrium history in memory (preeq) explains the full copy."""
    get = getattr(music_task, "get_slim_bulk_info", None) if music_task is not None else None
    if get is None:
        if a.bulk_info == "slim":
            sys.exit(f"{prog}: --bulk-info slim needs X-SCAPE with <Hydro><MUSIC><slim_bulk_info> "
                     "and pyglacier built against it; use --bulk-info full with this build")
        used = "full"
    else:
        used = "slim" if get() else "full"
    why = ""
    if used != a.bulk_info:
        if a.bulk_info == "slim" and preeq:
            why = " (a pre-equilibrium history in memory: MUSIC keeps the full copy)"
        else:
            sys.exit(f"{prog}: MUSIC runs slim_bulk_info = {int(used == 'slim')}, not "
                     f"--bulk-info {a.bulk_info}")
    print(f"  medium   MUSIC -> framework: {used} copy"
          + (" (e, s, T, vx, vy, vz)" if used == "slim" else "") + why)
    return used


def eloss_start_rule(user_xml, main_xml: str | None = None) -> tuple:
    """A job's energy-loss start rule, (<Eloss><tStart>, <Eloss><tStartFromHydro> on), each from
    the user XML (a path or an ElementTree root), else from the main XML, the order X-SCAPE reads
    them in.  tStartFromHydro 0 (the default after js-contrib v1.6): Matter, LBT and
    AdSCFT start at tStart; 1: at the hydro's start time (MUSIC's tau0), X-SCAPE's only rule up to
    v1.6."""
    if main_xml is None:                      # X-SCAPE's main XML (pyglacier.paths)
        main_xml = str(_paths.main_xml())
    roots = [user_xml if not isinstance(user_xml, str) else ET.parse(user_xml).getroot()]
    try:
        roots.append(ET.parse(main_xml).getroot())
    except (OSError, ET.ParseError):
        pass

    def val(path, default):
        for r in roots:
            n = r.find(path) if r is not None else None
            if n is not None and n.text and n.text.strip():
                return n.text.strip()
        return default
    return float(val("Eloss/tStart", 0.0)), int(float(val("Eloss/tStartFromHydro", 0))) != 0


def apply_string_gpu(a, music, main_xml: str) -> list:
    """Put --string-gpu into the job XML's first <Hydro><MUSIC> block (every MUSIC
    instance reads it there); returns problems."""
    if not getattr(a, "string_gpu", False):
        return []
    if ET.parse(main_xml).getroot().find("Hydro/MUSIC/string_source_gpu") is None:
        return [f"--string-gpu is set, but {main_xml} has no <Hydro><MUSIC>"
                "<string_source_gpu> (X-SCAPE without the GPU string source, before "
                "PR #200): drop it, or update X-SCAPE"]
    node = music.find("string_source_gpu")
    if node is None:
        node = ET.SubElement(music, "string_source_gpu")
    node.text = " 1 "
    return []


def add_iss_sampling_arg(p) -> None:
    """--uncorrelated-sampling for the drivers that run iSS (hadronize.xml's <iSS>
    <correlated_sampling>, 1 since 2026-12)."""
    p.add_argument("--uncorrelated-sampling", action="store_true",
                   dest="uncorrelated_sampling",
                   help="iSS's conventional sampling (one random stream in the order of the "
                        "draws, the sampling loop on one thread; <correlated_sampling> 0), the "
                        "default before 2026-12, instead of hadronize.xml's correlated sampling "
                        "(random numbers addressed by the cell: the sampling on the job's "
                        "threads, the same hadrons at any thread count). The same "
                        "distributions, other draws: use it to continue a campaign begun with "
                        "it. The hadron files record the mode (iss_sampling)")


def add_surface_gpu_arg(p: argparse.ArgumentParser) -> None:
    """--surface-gpu for the drivers (MUSIC4GPU <Hydro><MUSIC><freeze_out_surface_gpu> 1)."""
    p.add_argument("--surface-gpu", action="store_true", dest="surface_gpu",
                   help="MUSIC <freeze_out_surface_gpu> 1 (opt-in, like --string-gpu): MUSIC's "
                        "freeze-out surface found on the GPU where the run allows it (one e_fo, "
                        "no charges, no vorticity output, surface in memory, 3+1D), instead of "
                        "on the CPU (the default). It agrees with the CPU's at the 1e-6 level "
                        "(Cornelius in float), not bit for bit: use one setting for all jobs of "
                        "a campaign. It shortens a job's events (GB10, one job: 4.9 -> 4.0 s); "
                        "with several jobs sharing one GPU it gave no more events per hour. The "
                        "job's .json records it (freeze_out_surface_gpu)")


def surface_gpu_setting(music, main_xml: str) -> int:
    """MUSIC's <freeze_out_surface_gpu> a job runs with: the job XML's, else the main XML's;
    0 (the CPU) if neither has it."""
    node = music.find("freeze_out_surface_gpu")
    if node is None:
        node = ET.parse(main_xml).getroot().find("Hydro/MUSIC/freeze_out_surface_gpu")
    return int(float(node.text.strip())) if node is not None and node.text else 0


def apply_surface_gpu(a, music, main_xml: str) -> list:
    """--surface-gpu into the job XML's first <Hydro><MUSIC> block (every MUSIC instance
    reads it there); a.freeze_out_surface_gpu is the setting the job runs with.  Returns
    problems."""
    if getattr(a, "surface_gpu", False):
        if ET.parse(main_xml).getroot().find("Hydro/MUSIC/freeze_out_surface_gpu") is None:
            return [f"--surface-gpu is set, but {main_xml} has no <Hydro><MUSIC>"
                    "<freeze_out_surface_gpu> (X-SCAPE without the GPU freeze-out surface, "
                    "before glacier-hic/X-SCAPE#9): drop it, or update X-SCAPE"]
        node = music.find("freeze_out_surface_gpu")
        if node is None:
            node = ET.SubElement(music, "freeze_out_surface_gpu")
        node.text = " 1 "
    a.freeze_out_surface_gpu = surface_gpu_setting(music, main_xml)
    return []


#: MUSIC4GPU's conservation fixes, on by default in X-SCAPE since 2026-11-17 (contrib #194)
HYDRO_FIXES = ("symmetric_flux_fallback", "quest_revert_as_cpu")


def add_hydro_fixes_arg(p: argparse.ArgumentParser) -> None:
    """--no-hydro-fixes for the drivers (MUSIC4GPU's two conservation fixes off)."""
    p.add_argument("--no-hydro-fixes", action="store_true", dest="no_hydro_fixes",
                   help="MUSIC <symmetric_flux_fallback> and <quest_revert_as_cpu> 0: the "
                        "old KT flux fallback (not conserving) and the old GPU shear "
                        "regulator, the X-SCAPE defaults before 2026-11-17. Only to continue "
                        "a campaign begun with them; new campaigns keep the fixes (the "
                        "default). The job's .json records the setting (\"hydro\")")


def apply_hydro_fixes(a, music, main_xml: str) -> list:
    """--no-hydro-fixes into the job XML's first <Hydro><MUSIC> block, and the MUSIC
    settings a job runs with into a.hydro (for the .json): the job XML's value, else the
    main XML's; a switch neither has is 0 (an X-SCAPE from before the switch).  Returns
    problems."""
    main = ET.parse(main_xml).getroot().find("Hydro/MUSIC")
    if a.no_hydro_fixes:
        for tag in HYDRO_FIXES:
            node = music.find(tag)
            if node is None:
                node = ET.SubElement(music, tag)
            node.text = " 0 "
    hydro = {}
    for tag, cast in ((t, int) for t in HYDRO_FIXES):
        node = music.find(tag)
        if node is None and main is not None:
            node = main.find(tag)
        hydro[tag] = cast(node.text.strip()) if node is not None else 0
    node = music.find("active_region_eps")
    if node is None and main is not None:
        node = main.find("active_region_eps")
    hydro["active_region_eps"] = float(node.text.strip()) if node is not None else 0.0
    hydro["freeze_out_surface_gpu"] = surface_gpu_setting(music, main_xml)
    a.hydro = hydro
    return []


def apply_eloss_threads(a, root, main_xml: str, default: int | None = None) -> list:
    """Put --eloss-threads into the job XML's <Eloss><nThreads> and set a.eloss_threads to
    the value the job runs with; returns problems (an X-SCAPE without the setting).

    default: the driver's own default (see add_eloss_threads_arg), used when neither the
    option nor the user XML sets it.  It is not a request: on an X-SCAPE without the
    setting the job runs serially, with a note."""
    eloss = root.find("Eloss")
    node = None if eloss is None else eloss.find("nThreads")
    asked = a.eloss_threads
    if asked is None and node is None and default is not None and eloss is not None:
        if ET.parse(main_xml).getroot().find("Eloss/nThreads") is None:
            print(f"NOTE: the showers run serially: {main_xml} has no <Eloss><nThreads> "
                  "(X-SCAPE without parallel showers, branch eloss_omp)", file=sys.stderr)
            a.eloss_threads = 0
            return []
        asked = default
    if asked is not None and eloss is not None and (node is not None or asked != 0):
        if node is None:
            node = ET.Element("nThreads")
            node.tail = eloss.text          # the block's indentation
            eloss.insert(0, node)
        node.text = f" {asked} "
    value = int(node.text) if node is not None and (node.text or "").strip() else 0
    a.eloss_threads = value
    problems = []
    if node is not None:
        main = ET.parse(main_xml).getroot()
        if main.find("Eloss/nThreads") is None:
            problems.append(f"<Eloss><nThreads> is set, but {main_xml} has no default for it "
                            "(X-SCAPE without parallel showers, branch eloss_omp): drop it, "
                            "or update X-SCAPE")
    if value < 0 and not os.environ.get("OMP_NUM_THREADS"):
        print("WARNING: <Eloss><nThreads> -1 with OMP_NUM_THREADS unset: every job takes "
              "all cores for its showers; set OMP_NUM_THREADS (~ cores / jobs at a time)",
              file=sys.stderr)
    return problems


def check_env(a) -> None:
    problems = []
    pythia = pythia_data_problem()
    if pythia:
        problems.append(pythia)
    for f in ("music_input", "mcglauber.input"):
        if not os.path.exists(os.path.join(a.build, f)):
            problems.append(f"{f} not found in the build tree {a.build}")
    problems += seed_args_problems(a)
    problems += h5_args_problems(a)
    if problems:
        sys.exit("run_prod.py: cannot start:\n  " + "\n  ".join(problems))


def h5_args_problems(a) -> list:
    """Check --compression / --keep-bits before any event runs (the writer opens late)."""
    from pyglacier.h5_compression import h5_filter_kwargs
    problems = []
    if a.keep_bits is not None and not 1 <= a.keep_bits <= 23:
        problems.append(f"--keep-bits must be in [1, 23] (got {a.keep_bits})")
    try:
        h5_filter_kwargs(a.compression, a.keep_bits)   # warns if Blosc falls back to lzf
    except ValueError as exc:
        problems.append(f"--compression: {exc}")
    return problems
