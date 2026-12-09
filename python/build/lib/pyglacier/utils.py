"""
python/pyglacier/utils.py

Data conversion utilities between JETSCAPE C++ objects and numpy arrays.

Functions
---------
bulk_info_to_numpy(bulk_info, n_features)
    Convert EvolutionHistory.data  →  np.ndarray  shape (ntau, nx, ny, n_features)

numpy_to_bulk_info(arr, hydro, n_features)
    Write  np.ndarray (n_features, nx, ny, ntau) back into hydro.bulk_info.data
    via hydro.store_fluid_cells_from_numpy().

preeq_to_numpy(preeq, ini)
    Pack all pre-equilibrium stress-energy fields into a single numpy array
    shaped (nx_preq * ny_preq, n_preeq_fields).

shower_to_networkx(ps)
    Convert a PartonShower to a networkx.DiGraph where nodes are splitting
    vertices and edges are partons.

The FNO's helpers bulk_info_to_tensor, tensor_to_bulk_info and rebin_preeq_to_fno_grid moved
to glacier-contrib's pyfnohydro (pip install -e ".[fno]" in a glacier-contrib clone) in GLACIER 1.0; the
old names here forward there, with a DeprecationWarning.
"""

from __future__ import annotations

import numpy as np


# ─── EvolutionHistory ↔ numpy ────────────────────────────────────────────────

def bulk_info_to_numpy(bulk_info, n_features: int) -> np.ndarray:
    """
    Convert EvolutionHistory.data to a numpy array.

    Parameters
    ----------
    bulk_info : EvolutionHistory
        The C++ EvolutionHistory object (from FluidDynamics.get_bulk_info()).
    n_features : int
        Number of features per cell to extract.
        Feature mapping (same as FnoHydro C++ convention):
          0: energy_density
          1: temperature
          2: vx
          3: vy

    Returns
    -------
    np.ndarray, shape (ntau, nx, ny, n_features), dtype float32
    """
    return bulk_info.to_numpy(n_features)


def bulk_info_to_numpy_slow(bulk_info, n_features: int) -> np.ndarray:
    """
    Pure-Python fallback: convert EvolutionHistory.data to a numpy array.

    Identical output to bulk_info_to_numpy() but uses a Python-level triple
    loop with per-cell C++ boundary crossings — kept for benchmarking and
    as a reference implementation.

    Returns
    -------
    np.ndarray, shape (ntau, nx, ny, n_features), dtype float32
    """
    ntau = bulk_info.ntau
    nx   = bulk_info.nx
    ny   = bulk_info.ny
    n    = bulk_info.get_data_size()
    if n == 0:
        raise ValueError("bulk_info.data is empty — run EvolveHydro() first.")
    if n != ntau * nx * ny:
        raise ValueError(
            f"bulk_info size {n} does not match ntau*nx*ny = {ntau*nx*ny}. "
            "Make sure the grid metadata matches the stored data."
        )

    arr = np.zeros((ntau, nx, ny, n_features), dtype=np.float32)
    _GETTERS = [
        lambda c: c.energy_density,
        lambda c: c.temperature,
        lambda c: c.vx,
        lambda c: c.vy,
        lambda c: c.entropy_density,
        lambda c: c.pressure,
    ]
    getters = _GETTERS[:n_features]

    for k in range(ntau):
        for i in range(nx):
            for j in range(ny):
                cell = bulk_info.get_fluid_cell(k, i, j, 0)
                for f, g in enumerate(getters):
                    arr[k, i, j, f] = g(cell)
    return arr


def numpy_to_bulk_info(arr: np.ndarray, hydro) -> None:
    """
    Write a numpy array back into hydro.bulk_info.data.

    Parameters
    ----------
    arr : np.ndarray, shape (n_features, nx, ny, ntau), dtype float32
        Feature layout: [energy_density, temperature, vx, vy, …]
        Values must already be in physical units (un-normalised).
    hydro : FluidDynamics (PyFluidDynamics)
        The hydro module whose bulk_info will be populated.
    """
    if arr.dtype != np.float32:
        arr = arr.astype(np.float32)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = np.ascontiguousarray(arr)
    hydro.store_fluid_cells_from_numpy(arr)


# ─── Pre-equilibrium helpers ──────────────────────────────────────────────────

_PREEQ_FIELD_NAMES = [
    "e", "P", "utau", "ux", "uy", "ueta",
    "pi00", "pi01", "pi02", "pi03",
    "pi11", "pi12", "pi13",
    "pi22", "pi23",
    "pi33",
    "bulk_Pi",
]


def preeq_to_numpy(preeq, field_names: list[str] | None = None) -> np.ndarray:
    """
    Pack pre-equilibrium fields into a 2D numpy array.

    Parameters
    ----------
    preeq : PreequilibriumDynamics
        The C++ pre-equilibrium module (from FluidDynamics.get_preeq_pointer()).
    field_names : list of str, optional
        Subset of fields to pack.  Defaults to all 17 fields in
        _PREEQ_FIELD_NAMES.  Each name must correspond to a
        get_{name}_numpy() method on PreequilibriumDynamics.

    Returns
    -------
    np.ndarray, shape (n_cells, n_fields), dtype float64
        n_cells = nx_preq * ny_preq (flattened).
    """
    if field_names is None:
        field_names = _PREEQ_FIELD_NAMES
    cols = [getattr(preeq, f"get_{name}_numpy")() for name in field_names]
    return np.column_stack(cols).astype(np.float64)


# ─── Parton shower → NetworkX ─────────────────────────────────────────────────

def shower_to_networkx(ps):
    """
    Convert a PartonShower to a networkx.DiGraph.

    Each **node** is a splitting vertex; each **edge** is a parton propagating
    between two vertices.  Node and edge integer IDs match the GTL node IDs
    returned by vertices_to_numpy() and to_numpy() so the graph topology is
    preserved exactly.

    Node attributes
    ---------------
    x, y, z : float  [fm]
        Space position of the splitting vertex.
    t : float  [fm/c]
        Time of the splitting vertex.

    Edge attributes
    ---------------
    pid : int
        PDG particle ID.
    pstat : int
        Particle status code.
    px, py, pz : float  [GeV]
        3-momentum components.
    E : float  [GeV]
        Energy.
    x, y, z : float  [fm]
        Production position (= source vertex position).
    t : float  [fm/c]
        Production time (= source vertex time).

    Parameters
    ----------
    ps : PartonShower
        A C++ PartonShower object, e.g. from
        ``JetEnergyLossManager.get_showers()``.

    Returns
    -------
    networkx.DiGraph

    Examples
    --------
    >>> from pyglacier.utils import shower_to_networkx
    >>> sm = JetScapeSignalManager.Instance()
    >>> jm = sm.GetJetEnergyLossManagerPointer()
    >>> for ps in jm.get_showers():
    ...     G = shower_to_networkx(ps)
    ...     print(G.number_of_nodes(), G.number_of_edges())
    ...     final = [n for n, d in G.out_degree() if d == 0]
    ...     print("final-state partons:", len(final))
    """
    import networkx as nx

    verts = ps.vertices_to_numpy()   # (n_vertices, 5): [node_id, x, y, z, t]
    edges = ps.to_numpy()            # (n_partons, 12): [src, tgt, pid, pstat, px, py, pz, E, x, y, z, t]

    G = nx.DiGraph()

    for row in verts:
        nid = int(row[0])
        G.add_node(nid, x=float(row[1]), y=float(row[2]),
                        z=float(row[3]), t=float(row[4]))

    for row in edges:
        src = int(row[0])
        tgt = int(row[1])
        G.add_edge(src, tgt,
                   pid=int(row[2]),   pstat=int(row[3]),
                   px=float(row[4]),  py=float(row[5]),
                   pz=float(row[6]),  E=float(row[7]),
                   x=float(row[8]),   y=float(row[9]),
                   z=float(row[10]),  t=float(row[11]))

    return G


#: moved to glacier-contrib's pyfnohydro.tensors (GLACIER 1.0)
_MOVED = frozenset({"bulk_info_to_tensor", "tensor_to_bulk_info", "rebin_preeq_to_fno_grid"})


def __getattr__(name):
    if name in _MOVED:
        from ._moved import forward
        return forward(__name__, name, "tensors")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
