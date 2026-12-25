"""
python/pyglacier/hepmc3_out.py

HepMC3 files from the hadron files (decay-history plan, step 4b; branch decay_hist_hepmc3),
in the layout X-SCAPE's HepMC3 writers use (src/framework/JetScapeHepMCConventions.h), so
Rivet runs on campaign data:

    from pyglacier.hepmc3_out import convert
    convert("out/AuAu_0_10_jet_seed0001", "AuAu_seed0001.hepmc")      # decay_to="standard"

    glacier-to-hepmc3 out/ --out campaign.hepmc        # the command (python -m pyglacier.hepmc3_out)

One GenEvent per physical event: the jet leg's bulk (bulk_jet, sample 0; in a campaign
without a jet leg's bulk the background the event used, bulk_bg) plus the jet hadrons
(jet_frag and extra_frag, sample 0), read through pyglacier.hadrons_h5.JetEvents with
``decay_to`` (default "standard"), so the decays and their seeds are exactly the readers'.
Sample 0 of the bulk and sample 0 of the fragments are the event's proper pair: one
experiment-like event.  Oversampling (bulk oversamples, --n-frag fragmentations) is not
written and will not be: an oversample is not an event, and Rivet would treat it as one
(statistical errors too small).  Analyses that use the oversamples stay with the h5 files
and the readers of pyglacier.hadrons_h5, which average them per event.

    beams (status 4, with their nucleus mass)  ->  collision vertex
        -> one hadronization vertex per source: bulk, jet, extra, holes (an incoming
           placeholder with status 0, as in X-SCAPE's writers)
        -> primary hadrons (status 1, or 2 when they decayed)
    decayed hadron  ->  its decay vertex (x_decay)  ->  its daughters

Hadrons: status 1 final, 2 decayed; hole hadrons (pstat < 0) 120 final, 121 decayed, under
the holes vertex; hole partons (jet_frag's partons/, pstat -1) status 3 without an end vertex
when the event has no hole hadrons (their holes were not hadronized: iColored), as JEWEL
writes the thermal momenta its Rivet projection SubtractedJewelEvent subtracts.  A hadron's
stored status, when it is neither 0 nor its HepMC3 status, is the attribute "js_status".
Positions in mm (fm x 1e-12).  Weights: the event's units/event_weight (else 1), and the cross
section of its pTHat window [pb]; a campaign with several windows gives one file per window,
named by the window (<out>_pthat7-9.hepmc; Rivet takes one cross section per run).  An output name ending in .gz (bz2, xz) is written
compressed (pyhepmc); Rivet and pyhepmc read it as it is (Au+Au with bulk: 2.6x smaller).
Beams from the files' ``system`` attribute ("Au+Au 200 GeV, ...", "p+p 200 GeV ...") or
``beams=("Au", "Au", 200.0)``.

Heavy-ion record (GenHeavyIon, for Rivet's centrality options): what the files store per
event -- impact_parameter [fm] (units/glauber_b: O+O ISR jobs), Ncoll (the event record's
n_coll, else units/glauber_ncoll); the total N_part (units/glauber_npart) is the event
attribute "js_npart", since GenHeavyIon only has the projectile/target split.  Fields not
stored stay -1.  ``centrality`` [%] writes one value into every event (a label for the
campaign's class, e.g. 5 for 0-10 %, for Rivet's cent=RAW; not a per-event measurement).
"""

from __future__ import annotations

import os
import re
import warnings

import numpy as np

__all__ = ["convert", "event_to_hepmc", "beam_particles", "NUCLEI", "FM_TO_MM"]

FM_TO_MM = 1e-12
STATUS_FINAL, STATUS_DECAYED, STATUS_HOLE_PARTON = 1, 2, 3
STATUS_HOLE, STATUS_HOLE_DECAYED, STATUS_BEAM = 120, 121, 4
#: (Z, A) of the beams the productions use; p is the proton
NUCLEI = {"p": (1, 1), "n": (0, 1), "d": (1, 2), "O": (8, 16), "Ne": (10, 20), "Cu": (29, 63),
          "Zr": (40, 96), "Ru": (44, 96), "Xe": (54, 129), "Au": (79, 197), "Pb": (82, 208),
          "U": (92, 238)}
_U = 0.931494     # atomic mass unit [GeV]: the nucleus mass is taken as A u
_MP = 0.938272    # proton mass [GeV]
#: source -> origin code of JetEvents.jet_event (hadrons_h5.ORIGIN)
_SOURCES = (("bulk", 0), ("jet", 1), ("extra", 2))


def beam_particles(system=None, beams=None):
    """The two beams as (pid, (px, py, pz, E)) from ``beams`` = (projectile, target,
    sqrt(s_NN) GeV) or a ``system`` string ("Au+Au 200 GeV, ...", "p+p 5.02 TeV"); None if
    neither gives one.  Nucleus pid 100ZZZAAA0, mass A u (the proton's own), energy A
    sqrt(s_NN) / 2 per beam."""
    if beams is None and system:
        m = re.match(r"\s*([A-Za-z]+)\s*\+\s*([A-Za-z]+)\s+([\d.]+)\s*(GeV|TeV)", str(system))
        if m:
            scale = 1000.0 if m.group(4) == "TeV" else 1.0
            beams = (m.group(1), m.group(2), float(m.group(3)) * scale)
    if beams is None:
        return None
    out = []
    for name, sign in ((beams[0], 1.0), (beams[1], -1.0)):
        if name not in NUCLEI:
            raise ValueError(f"unknown beam {name!r} ({', '.join(NUCLEI)}); pass beams=")
        z, a = NUCLEI[name]
        pid = 2212 if name == "p" else 2112 if name == "n" else 1000000000 + 10000 * z + 10 * a
        mass = _MP if name == "p" else _U * a
        e = a * float(beams[2]) / 2.0
        pz = sign * np.sqrt(max(e * e - mass * mass, 0.0))
        out.append((pid, (0.0, 0.0, float(pz), float(e))))
    return out


def _particle(pyhepmc, p, pid, status):
    e, px, py, pz = (float(v) for v in p)
    return pyhepmc.GenParticle((px, py, pz, e), int(pid), int(status))


def _vertex(pyhepmc, x=None):
    if x is None:
        return pyhepmc.GenVertex()
    t, xx, yy, zz = (float(v) * FM_TO_MM for v in x)
    return pyhepmc.GenVertex((xx, yy, zz, t))


def event_to_hepmc(ev, *, number=0, beams=None, hole_partons=None, weight=1.0,
                   cross_section=None, heavy_ion=None):
    """One event (a JetEvents.jet_event dict: pid, pstat, p [E, px, py, pz], origin, and with
    decays parent, decayed, decayed_origin) as a pyhepmc.GenEvent in the layout of the
    module docstring.  ``hole_partons``: (n, 4) momenta [E, px, py, pz] written as status 3;
    ``cross_section``: (value, error) [pb]; ``heavy_ion``: dict of GenHeavyIon fields
    (impact_parameter [fm], Ncoll, centrality [%], ...; "Npart": the event attribute
    js_npart)."""
    import pyhepmc

    evt = pyhepmc.GenEvent(pyhepmc.Units.GEV, pyhepmc.Units.MM)
    evt.event_number = int(number)
    evt.weights = [float(weight)]
    pid, pstat = np.asarray(ev["pid"]), np.asarray(ev["pstat"])
    p = np.asarray(ev["p"], dtype=np.float64)
    origin = np.asarray(ev.get("origin", np.zeros(len(pid), np.int8)))
    parent = np.asarray(ev.get("parent", np.full(len(pid), -1)))
    dec = ev.get("decayed") or {"pid": np.zeros(0, int), "pstat": np.zeros(0, int),
                                "p": np.zeros((0, 4)), "x_decay": np.zeros((0, 4)),
                                "parent": np.zeros(0, int)}
    d_origin = np.asarray(ev.get("decayed_origin", np.zeros(len(dec["pid"]), np.int8)))

    vertices, module_status = [], []
    hadronization = {}               # source name -> its vertex (made when first needed)
    top = None
    if beams:
        top = _vertex(pyhepmc)
        for bpid, bp in beams:
            top.add_particle_in(pyhepmc.GenParticle(bp, int(bpid), STATUS_BEAM))
        vertices.append(top)

    def source_vertex(name):
        v = hadronization.get(name)
        if v is None:
            v = _vertex(pyhepmc, (100.0, 0.0, 0.0, 0.0))     # 100 fm, as X-SCAPE's writers
            placeholder = pyhepmc.GenParticle((0.0, 0.0, 0.0, 0.0), 0, 0)
            if top is not None:
                top.add_particle_out(placeholder)
            v.add_particle_in(placeholder)
            vertices.append(v)
            hadronization[name] = v
        return v

    names = dict((code, name) for name, code in _SOURCES)

    def attach(gp, hole, org, par, decay_vertices):
        if par >= 0:
            decay_vertices[par].add_particle_out(gp)
        else:
            source_vertex("holes" if hole else names.get(int(org), "bulk")).add_particle_out(gp)

    # decayed hadrons first: each gets its decay vertex
    d_pid, d_pstat = np.asarray(dec["pid"]), np.asarray(dec["pstat"])
    d_p, d_xd = np.asarray(dec["p"], np.float64), np.asarray(dec["x_decay"], np.float64)
    d_par = np.asarray(dec["parent"])
    d_parts, d_vertices = [], []
    for i in range(len(d_pid)):
        hole = d_pstat[i] < 0
        gp = _particle(pyhepmc, d_p[i], d_pid[i], STATUS_HOLE_DECAYED if hole else STATUS_DECAYED)
        xd = d_xd[i] if np.all(np.isfinite(d_xd[i])) else None
        v = _vertex(pyhepmc, xd)
        v.add_particle_in(gp)
        d_parts.append(gp)
        d_vertices.append(v)
        if d_pstat[i] not in (0, STATUS_DECAYED):
            module_status.append((gp, int(d_pstat[i])))
    for i in range(len(d_pid)):        # mothers before daughters is not needed: attach all
        attach(d_parts[i], d_pstat[i] < 0, d_origin[i], int(d_par[i]), d_vertices)
    vertices += d_vertices
    for j in range(len(pid)):
        hole = pstat[j] < 0
        status = STATUS_HOLE if hole else STATUS_FINAL
        gp = _particle(pyhepmc, p[j], pid[j], status)
        attach(gp, hole, origin[j], int(parent[j]), d_vertices)
        if pstat[j] not in (0, status):
            module_status.append((gp, int(pstat[j])))
    if hole_partons is not None and len(hole_partons):
        v = source_vertex("holes")
        for q in np.asarray(hole_partons, np.float64):
            v.add_particle_out(_particle(pyhepmc, q[1:5], int(q[0]), STATUS_HOLE_PARTON))
    for v in vertices:
        evt.add_vertex(v)
    for gp, st in module_status:       # attributes need the particle inside the event
        gp.attributes["js_status"] = st
    if cross_section is not None:
        cs = pyhepmc.GenCrossSection()
        cs.set_cross_section(float(cross_section[0]), float(cross_section[1]), 1, 1)
        evt.cross_section = cs
    if heavy_ion:
        hi = pyhepmc.GenHeavyIon()
        for k, val in heavy_ion.items():
            if k == "Npart":                   # no total in GenHeavyIon: an event attribute
                evt.attributes["js_npart"] = int(val)
            else:
                setattr(hi, k, val)
        evt.heavy_ion = hi
    return evt


def _hole_partons(je, local, ev):
    """jet_frag's hole partons (pstat -1) of an event without hole hadrons in its jet part:
    rows (pid, E, px, py, pz); None otherwise."""
    from .hadrons_h5 import PARTON_COLUMNS

    hf = je.jet_frag
    if hf is None or not hf.has_partons:
        return None
    jet = np.asarray(ev["origin"]) > 0
    if (np.asarray(ev["pstat"])[jet] < 0).any():
        return None                     # the holes were hadronized: hole hadrons carry them
    par = np.asarray(hf.partons(local))
    if not len(par):
        return None
    col = {c: k for k, c in enumerate(PARTON_COLUMNS)}
    holes = par[par[:, col["pstat"]] == -1]
    return holes[:, [col["pid"], col["E"], col["px"], col["py"], col["pz"]]]


def pthat_tag(window):
    """"pthat7-9" of the window (7, 9); "pthat5.5-7" of (5.5, 7)."""
    lo, hi = (float(x) for x in window)
    return f"pthat{lo:g}-{hi:g}"


def _split_ext(path):
    """("run", ".hepmc.gz") of "run.hepmc.gz": a compression suffix stays with its extension."""
    stem, ext = os.path.splitext(path)
    if ext in (".gz", ".bz2", ".xz", ".zst"):
        stem, inner = os.path.splitext(stem)
        ext = inner + ext
    return stem, ext


def _physical_event(je, local, bulk=True):
    """Sample 0 of the event's bulk plus sample 0 of its fragments (jet_frag, extra_frag):
    the jet leg's bulk (bulk_jet), or, in a campaign without one (no medium response:
    run_prod_jet_single.py, matter-only jets), the background the event used (bulk_bg,
    the same hydro event); without either (p+p reference) the fragments alone.  A modelled
    wake (bulk_wake) is that background plus the wake's hadrons, the negative ones as holes."""
    from .hadrons_h5 import FIELDS, ORIGIN, _concat

    parts = []
    if bulk:
        if je.bulk_jet is not None:
            if je.bulk_jet.n_samples(local):
                parts.append((je.bulk_jet.sample_event(local, 0), ORIGIN["bulk"]))
        elif je.modelled_wake:
            if je.n_oversamples(local):
                u, s = je._wake_background_sample(local, 0)
                parts += [(je.bulk_bg.sample_event(u, s), ORIGIN["bulk"]),
                          (je.bulk_wake.sample_event(local, 0), ORIGIN["wake"])]
        elif je.bulk_bg is not None:
            u = je.bg_unit(local)
            if u is not None and je.bulk_bg.n_samples(u):
                parts.append((je.bulk_bg.sample_event(u, 0), ORIGIN["bulk"]))
    for hf, origin in ((je.jet_frag, "frag"), (je.extra_frag, "extra")):
        if hf is not None and hf.n_samples(local):
            ev = hf.sample_event(local, 0)
            parts.append(({f: ev[f] for f in FIELDS + ("parent", "decayed") if f in ev},
                          ORIGIN[origin]))
    if not parts:
        return {"pid": np.zeros(0, int), "pstat": np.zeros(0, int), "p": np.zeros((0, 4)),
                "x": np.zeros((0, 4)), "origin": np.zeros(0, np.int8)}
    return _concat(parts)


def _heavy_ion(info, je, local, centrality=None):
    """The GenHeavyIon fields of one event from what its files store (None: nothing)."""
    hi = {}
    for hf in (je.jet_frag, je.bulk_jet, je.extra_frag):
        if hf is None or not {"glauber_b", "glauber_ncoll", "glauber_npart"} & set(hf.units):
            continue
        u = hf.unit_index(local)
        for key, field, cast in (("glauber_b", "impact_parameter", float),
                                 ("glauber_ncoll", "Ncoll", int),
                                 ("glauber_npart", "Npart", int)):
            if field not in hi and key in hf.units:
                val = cast(hf.units[key][u])
                if val >= 0 and np.isfinite(val):
                    hi[field] = val
    if info.n_coll is not None and int(info.n_coll) >= 0:
        hi["Ncoll"] = int(info.n_coll)
    if centrality is not None:
        hi["centrality"] = float(centrality)
    return hi or None


def parton_y_keep(reader, events, ymax, mode="any"):
    """Per global event whether its hardest partons pass the rapidity cut of the drivers'
    --parton-ymax / --parton-y-mode (the jet file's units/parton_y_lead, parton_y_sub):
    "any" (either), "leading" or "both"."""
    keep = np.zeros(len(events), bool)
    cache = {}
    for n, e in enumerate(events):
        info = reader.event_info(int(e))
        if info.file_index not in cache:
            hf = reader._jet_events(info.file_index).jet_frag
            if hf is None or not {"parton_y_lead", "parton_y_sub"} <= set(hf.units):
                raise ValueError(f"{info.stem}: no parton_y_lead / parton_y_sub in the jet file's "
                                 "units, so the parton rapidity cut cannot be applied")
            cache[info.file_index] = hf
        hf = cache[info.file_index]
        u = hf.unit_index(info.local_event)
        lead = abs(float(hf.units["parton_y_lead"][u])) < ymax
        sub = abs(float(hf.units["parton_y_sub"][u])) < ymax
        keep[n] = {"any": lead or sub, "leading": lead, "both": lead and sub}[mode]
    return keep


def _decay_run_info(decay_to):
    """The run information every event of a file carries (one object per file): which decay
    level was asked for and which decayer and Pythia version ran, as GenRunInfo attributes
    js_decay_to, js_decay_backend, js_decay_pythia_version (decays of different Pythia
    versions are equally good but not hadron for hadron alike)."""
    import pyhepmc

    ri = pyhepmc.GenRunInfo()
    ri.attributes["js_decay_to"] = str(decay_to)
    from .hadrons_h5 import AUTO, _decayer, decay_for

    # a dict per file type reaches the converter only without the bulk: the jets' level counts
    level = decay_for(decay_to, "jet_frag") if isinstance(decay_to, dict) else decay_to
    level = "standard" if level == AUTO else level
    if level is not None and level != "base":
        info = _decayer(level).info()
        ri.attributes["js_decay_backend"] = str(info.get("decay_backend"))
        ri.attributes["js_decay_pythia_version"] = str(info.get("decay_pythia_version"))
    return ri


def _write_events(source, decay_to, path, evs, beam, sigma, bulk, centrality, progress):
    """Write the global events ``evs`` of ``source`` to the HepMC3 file ``path`` (its own
    reader, so it runs in a worker process) -> (path, number of events)."""
    import pyhepmc

    from .hadrons_h5 import HadronFileReader

    reader = HadronFileReader(source, decay_to=decay_to)
    run_info = _decay_run_info(decay_to)
    try:
        with pyhepmc.open(path, "w") as w:
            for n, e in enumerate(evs):
                e = int(e)
                info = reader.event_info(e)
                je = reader._jet_events(info.file_index)
                ev = _physical_event(je, info.local_event, bulk)
                weight = 1.0
                hfj = je.jet_frag or je.bulk_jet
                if hfj is not None and "event_weight" in hfj.units:
                    u = hfj.unit_index(info.local_event)
                    weight = float(hfj.units["event_weight"][u])
                xs = None
                if info.pthat_bin is not None and info.pthat_bin in sigma:
                    s, err = sigma[info.pthat_bin]
                    xs = (s * 1e9, err * 1e9)          # mb -> pb
                hi = _heavy_ion(info, je, info.local_event, centrality)
                evt = event_to_hepmc(ev, number=e, beams=beam,
                                     hole_partons=_hole_partons(je, info.local_event, ev),
                                     weight=weight, cross_section=xs, heavy_ion=hi)
                evt.run_info = run_info
                w.write(evt)
                if progress and (n + 1) % progress == 0:
                    print(f"  {path}: {n + 1}/{len(evs)} events", flush=True)
    finally:
        reader.close()
    return path, len(evs)


def _collision_system(stem):
    """The ``system`` attribute of a production file of ``stem`` ("Au+Au 200 GeV, ..."), or None:
    its hadron files first; then the particlize file and the hydro pair file, which a two-stage
    job writes in stage 1 and whose stage-2 hadron files (hadronize.py) do not name the system."""
    import h5py

    for path in ([f"{stem}_hadrons_{tag}.h5" for tag in ("jet_frag", "bulk_jet", "bulk_bg")]
                 + [f"{stem}_particlize.h5", f"{stem}.h5"]):
        if os.path.exists(path):
            with h5py.File(path, "r") as f:
                system = f.attrs.get("system")
            if system:
                return system.decode() if isinstance(system, bytes) else str(system)
    return None


def convert(source, out, *, decay_to="standard", events=None, bulk=True, beams=None,
            per_pthat_bin=True, centrality=None, parton_ymax=None, parton_y_mode="any",
            jobs=1, parts=1, progress=None):
    """Write the events of ``source`` (anything HadronFileReader takes: a stem, a directory,
    a glob or a list) to HepMC3 file(s) ``out`` -> the paths written.  ``decay_to`` as for
    the readers ("standard" by default; None or "base" writes the stored hadrons);
    ``events``: global events (None: all); ``bulk``: include the jet leg's bulk hadrons;
    ``beams``: (projectile, target, sqrt(s_NN) GeV), default from the files' ``system`` (the
    hadron files', else the particlize or pair file's: :func:`_collision_system`; a warning
    when none has it);
    ``per_pthat_bin``: with several pTHat windows one file per window, named by the window
    (<out>_pthat7-9.hepmc for 7 < pTHat < 9 GeV), so the files of campaigns with different
    window sets that share a window carry the same name;
    ``centrality``: a fixed centrality [%] written into every event (the campaign's class);
    ``parton_ymax``, ``parton_y_mode``: write only the events whose hardest partons pass the
    drivers' rapidity cut (--parton-ymax / --parton-y-mode; for files made without it, such as
    the p+p reference) and scale each window's cross section by its acceptance, kept / all,
    as the jobs that apply the cut do, so cross section / sum of weights stays sigma / N;
    ``jobs``: worker processes, one output file each at a time (the files are independent);
    ``parts``: split every output file into this many files of consecutive events
    (<out>_pthat7-9_part0.hepmc, ...), e.g. to spread one window over several workers.  Each
    part carries the window's full cross section: in Rivet they are equivalent runs of one
    window (rivet-merge -e; merge_pthat_windows.py does it by the window in the name)."""
    from .hadrons_h5 import HadronFileReader

    reader = HadronFileReader(source, decay_to=decay_to)
    try:
        if isinstance(decay_to, dict):
            levels = reader.decay_levels()
            used = {repr(v) for t, v in levels.items() if bulk or t not in ("bulk_jet", "bulk_bg")}
            if len(used) > 1:
                raise ValueError(f"convert: one decay level for every file type, not {levels}: a "
                                 "HepMC3 event is one final state (per-type levels are a reader "
                                 "option for analyses on the h5 files)")
        g = reader.events(events)
        g_all = g
        if parton_ymax is not None:
            g = g[parton_y_keep(reader, g, float(parton_ymax), parton_y_mode)]
        bins = reader.pthat_bins
        groups = {None: g}
        if bins is not None and len(bins) > 1 and per_pthat_bin:
            groups = {k: np.intersect1d(g, reader.pthat_bin_events(k)) for k in range(len(bins))}
        sigma = ({k: reader.pthat_bin_sigma(k) for k in range(len(bins))}
                 if bins is not None else {})
        if parton_ymax is not None and bins is not None:     # the cut's acceptance per window
            for k in sigma:
                n_all = len(np.intersect1d(g_all, reader.pthat_bin_events(k)))
                n_kept = len(np.intersect1d(g, reader.pthat_bin_events(k)))
                acc = n_kept / n_all if n_all else 0.0
                sigma[k] = (sigma[k][0] * acc, sigma[k][1] * acc)
        first = reader.stems[0]
        system = _collision_system(first) if beams is None else None
        beam = beam_particles(system, beams)
        if beam is None:
            warnings.warn(f"convert: no collision system in the files of {first} (hadron, "
                          "particlize or pair file): the HepMC3 events get no beams, and Rivet "
                          "refuses them ('Could not identify beam particles'); pass beams "
                          "(--beams PROJ,TARG,SQRTS, e.g. Au,Au,200)", stacklevel=2)
    finally:
        reader.close()
    stem, ext = _split_ext(out)
    ext = ext or ".hepmc"
    if os.path.dirname(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
    tasks = []                                   # (path, events), in the order written
    for k, evs in groups.items():
        base = stem if k is None else f"{stem}_{pthat_tag(bins[k])}"
        if parts > 1:
            for p, chunk in enumerate(np.array_split(np.asarray(evs), parts)):
                tasks.append((f"{base}_part{p}{ext}", chunk))
        else:
            tasks.append((out if k is None else f"{base}{ext}", evs))
    args = [(source, decay_to, path, [int(e) for e in evs], beam, sigma, bulk, centrality,
             progress) for path, evs in tasks]
    if jobs > 1 and len(tasks) > 1:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        # spawn: each worker opens its own HDF5 files (no handles inherited through fork)
        with ProcessPoolExecutor(max_workers=min(jobs, len(tasks)),
                                 mp_context=mp.get_context("spawn")) as ex:
            done = list(ex.map(_write_events, *zip(*args)))
    else:
        done = [_write_events(*a) for a in args]
    return [path for path, _ in done]


# ── the command: glacier-to-hepmc3 ─────────────────────────────────────────────────────

_CLI_DOC = """glacier-to-hepmc3 (python -m pyglacier.hepmc3_out; until 1.0.0
production/prod_jet/hadrons_to_hepmc3.py) -- HepMC3 files from a production's hadron files, for Rivet (pyglacier.hepmc3_out; the layout of
X-SCAPE's HepMC3 writers, decay-history plan step 4b):

    glacier-to-hepmc3 out/AuAu_0_10_jet_seed0001 --out seed0001.hepmc
    glacier-to-hepmc3 out/ --out campaign.hepmc               # a whole campaign
    glacier-to-hepmc3 out/ --out campaign.hepmc.gz -j 8       # windows in parallel, gzipped
    glacier-to-hepmc3 out/ --out c.hepmc.gz -j 8 --parts 4    # 4 files per window
    glacier-to-hepmc3 out/ --out campaign.hepmc --decay-to pi0_stable --events 0:100
    glacier-to-hepmc3 out/vacuum_jet_seed0003 --out pp.hepmc   # no bulk: jets only

One event per physical event: the jet leg's bulk (sample 0) and the jet hadrons (sample 0),
decayed to --decay-to (default standard: stable at c*tau > 10 mm) with mother links, as the
readers decay them.  Sample 0 of the bulk and of the fragments is the event's proper pair, one
experiment-like event; the other oversamples / fragmentations are not written (they are not
events: analyses that use them stay with the h5 files and pyglacier.hadrons_h5).  Statuses: 1 final, 2 decayed, 4 beams, 120 / 121 hole hadrons, 3 hole
partons.  With several pTHat windows one file per window, named by it (<out>_pthat7-9.hepmc).  Needs pyhepmc.
"""


def parse_args(argv=None, prog="glacier-to-hepmc3"):
    import argparse

    p = argparse.ArgumentParser(prog=prog, description=_CLI_DOC,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", help="a production stem, a directory or a glob of hadron files")
    p.add_argument("--out", required=True,
                   help="the HepMC3 file to write (.hepmc; .hepmc.gz writes it gzipped, which "
                        "Rivet reads as it is)")
    p.add_argument("--decay-to", default="standard", dest="decay_to",
                   help="decay level: standard (default), base (as stored), pi0_stable, "
                        "alice_primary, weak (also Lambda, Sigma+-, Xi, Omega, K0S decayed, with "
                        "their decay vertices; not validated), or a comma-separated list of pids "
                        "kept stable")
    p.add_argument("--events", default=None, help="global events a:b (default all)")
    p.add_argument("--no-bulk", action="store_true", dest="no_bulk",
                   help="the jet hadrons only (no bulk_jet hadrons)")
    p.add_argument("--beams", default=None, metavar="PROJ,TARG,SQRTS",
                   help="e.g. Au,Au,200 (default: from the files' system attribute)")
    p.add_argument("--centrality", type=float, default=None, metavar="PERCENT",
                   help="a centrality [%%] written into every event's heavy-ion record, the "
                        "campaign's class (e.g. 5 for 0-10 %%), for Rivet's cent=RAW; "
                        "impact parameter, N_coll and N_part are taken from the files")
    p.add_argument("--parton-ymax", type=float, default=None, dest="parton_ymax", metavar="Y",
                   help="write only events whose hardest partons pass |y| < Y (as the drivers' "
                        "--parton-ymax), each window's cross section scaled by the acceptance: for "
                        "files made without the cut, e.g. the p+p reference of the Au+Au validation")
    p.add_argument("--parton-y-mode", default="any", choices=("any", "leading", "both"),
                   dest="parton_y_mode", help="with --parton-ymax: which partons (default any)")
    p.add_argument("-j", "--jobs", type=int, default=1,
                   help="worker processes: the output files (one per pTHat window, or per part) "
                        "are written in parallel (default 1)")
    p.add_argument("--parts", type=int, default=1,
                   help="split every output file into N files of consecutive events "
                        "(<out>_pthat7-9_partK...), to spread a window, or a campaign with one "
                        "window, over -j workers; in Rivet they are equivalent runs of the "
                        "window (merge_pthat_windows.py merges them with -e)")
    p.add_argument("--one-file", action="store_true", dest="one_file",
                   help="all pTHat windows in one file (Rivet then sees one cross section)")
    return p.parse_args(argv)


def main(argv=None, prog="glacier-to-hepmc3"):
    a = parse_args(argv, prog)

    decay_to = a.decay_to
    if decay_to and "," in decay_to or decay_to.lstrip("-").isdigit():
        decay_to = [int(q) for q in decay_to.split(",") if q.strip()]
    events = None
    if a.events:
        lo, _, hi = a.events.partition(":")
        events = slice(int(lo) if lo else None, int(hi) if hi else None)
    beams = None
    if a.beams:
        proj, targ, sqrts = a.beams.split(",")
        beams = (proj.strip(), targ.strip(), float(sqrts))
    paths = convert(a.source, a.out, decay_to=decay_to, events=events, bulk=not a.no_bulk,
                    beams=beams, per_pthat_bin=not a.one_file, centrality=a.centrality,
                    parton_ymax=a.parton_ymax, parton_y_mode=a.parton_y_mode,
                    jobs=a.jobs, parts=a.parts, progress=1000)
    for p in paths:
        print(f"{prog}: -> {p}")
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
