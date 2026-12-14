"""
tests/pyglacier/test_hadron_live.py

Reading a production while its job still writes it (pyglacier.h5_live,
HadronFileReader(live=True)): a locked file says so, and live=True reads the events every
hadron file has committed.  The writer runs in a child process, so HDF5's file locking
is the real one.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import h5py
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from pyglacier.h5_live import FileLockedError, open_h5  # noqa: E402
from pyglacier.hadrons_h5 import HadronFile, HadronFileReader  # noqa: E402

pytestmark = pytest.mark.skipif(
    tuple(int(x) for x in h5py.__version__.split(".")[:2]) < (3, 5),
    reason="h5py < 3.5 has no locking=")

#: a --hadrons-only job of three events (event 1 reuses background 0) that stops after
#: bulk_jet's 3 events, jet_frag's first 2 and background 0, waits, then finishes
WRITER = textwrap.dedent("""
    import sys
    import numpy as np
    sys.path.insert(0, {python!r})
    from pyglacier.hadrons_h5 import HadronH5Writer

    def had(n, e):
        return {{"pid": np.full(n, 211, np.int32), "pstat": np.zeros(n, np.int32),
                 "p": np.tile(np.array([e, 0.1, 0.0, 0.0], np.float32), (n, 1)),
                 "x": np.zeros((n, 4), np.float32)}}

    stem = {stem!r}
    attrs = {{"hadrons_only": True, "source_uuid": "u-1", "prod_seed": 1}}
    record = [{{"bg_unit": 0, "pthat_bin": 0, "pthat": 25.0}},
              {{"bg_unit": 0, "pthat_bin": 0, "pthat": 45.0}},
              {{"bg_unit": 1, "pthat_bin": 0, "pthat": 30.0}}]
    ini = np.zeros((1, 11))
    jet = HadronH5Writer(f"{{stem}}_hadrons_bulk_jet.h5", tag="bulk_jet", n_samples=2,
                         attrs=attrs, initiators=True)
    frag = HadronH5Writer(f"{{stem}}_hadrons_jet_frag.h5", tag="jet_frag", n_samples=1,
                          attrs=attrs, initiators=True)
    bg = HadronH5Writer(f"{{stem}}_hadrons_bulk_bg.h5", tag="bulk_bg", n_samples=0,
                        attrs=attrs)
    for e, row in enumerate(record):
        jet.append_unit([had(2, 10 * e + k) for k in range(2)], ini, unit=e, event=e,
                        seed=e, **row)
    for e in range(2):
        frag.append_unit([had(1, 100 + e)], ini, unit=e, event=e, seed=e, **record[e])
    bg.append_unit([had(3, 50) for _ in range(4)], unit=0, event=0, seed=0)
    print("committed", flush=True)
    sys.stdin.readline()
    frag.append_unit([had(1, 102)], ini, unit=2, event=2, seed=2, **record[2])
    bg.append_unit([had(3, 51) for _ in range(4)], unit=1, event=2, seed=1)
    for w in (jet, frag, bg):
        w.close()
    print("closed", flush=True)
""")


@pytest.fixture
def running_job(tmp_path):
    stem = tmp_path / "AuAu_seed0001"
    proc = subprocess.Popen([sys.executable, "-c",
                             WRITER.format(python=str(ROOT / "python"), stem=str(stem))],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "committed"

    def finish():
        proc.stdin.write("\n")
        proc.stdin.flush()
        assert proc.stdout.readline().strip() == "closed"
        proc.wait(timeout=60)

    yield stem, finish
    if proc.poll() is None:
        proc.kill()


def test_locked_file_says_so(running_job):
    stem, finish = running_job
    with pytest.raises(FileLockedError, match="live=True"):
        open_h5(f"{stem}_hadrons_bulk_jet.h5")
    # the reader names the lock, not a missing particlize file
    with pytest.raises(FileLockedError, match="HDF5_USE_FILE_LOCKING"):
        HadronFileReader(str(stem.parent))
    finish()


def test_live_reader_reads_the_committed_events(running_job):
    stem, finish = running_job
    with pytest.warns(RuntimeWarning, match="still being written"):
        r = HadronFileReader(str(stem.parent), live=True)
    # bulk_jet has 3 events, jet_frag 2, bulk_bg background 0 only: events 0 and 1
    assert r.n_events == 2 and r.incomplete() == [str(stem)]
    assert [r.event_info(e).bg_unit for e in range(2)] == [0, 0]
    assert np.all(r.jet_event(1, 1)["p"][:2, 0] == 11)
    assert np.all(r.background_event(1, 3)["p"][:, 0] == 50)
    n, _ = r.total("bulk_bg")
    assert n == pytest.approx(3.0)
    r.close()
    finish()
    # the job has finished: the files open normally, with all three events
    with HadronFileReader(str(stem.parent)) as r:
        assert r.n_events == 3 and r.incomplete() == []
        assert np.all(r.background_event(2, 0)["p"][:, 0] == 51)


def test_hadron_file_reads_only_committed_units(tmp_path):
    """A file whose offsets run past nunits_written (a job that died between writing the
    offsets and the counter) reads as its committed units."""
    from pyglacier.hadrons_h5 import HadronH5Writer

    path = tmp_path / "x_hadrons_jet_frag.h5"
    with HadronH5Writer(str(path), tag="jet_frag", n_samples=1) as w:
        for e in range(3):
            w.append_unit([{"pid": np.full(1, 211, np.int32), "pstat": np.zeros(1, np.int32),
                            "p": np.ones((1, 4), np.float32),
                            "x": np.zeros((1, 4), np.float32)}], unit=e, event=e, seed=e)
    with h5py.File(path, "r+") as f:
        f.attrs["nunits_written"] = 2
    with HadronFile(str(path)) as hf:
        assert hf.n_units == 2 and len(hf.units["seed"]) == 2
