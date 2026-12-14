"""
tools/remote_transfer/test/test_upload_follow.py

tools/upload_follow.py without the network, on test_transfer.py's in-memory OSDF stand-in:
which files of which jobs go up (every file a job writes, whatever its suffix; nothing of an
unfinished job; the files of no job in the final pass), and --delete's kinds (hadrons for a
hadrons-only campaign, the aliases, the .json/.log/.xml that always stay, --keep-free, an
upload state written before the kinds were stored).

    pytest tools/remote_transfer/test -q
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))            # test_transfer
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))         # tools/: upload_follow
h5py = pytest.importorskip("h5py")
from test_transfer import MemOsdf  # noqa: E402

import transfer_core as core  # noqa: E402
import upload_follow as uf  # noqa: E402

A = "PbPb_dj_c1_0001"            # a finished hadrons-only job, with everything a job may write
B = "PbPb_dj_c1_0002"            # running: its job XML and a file, no .json yet
C = "PbPb_dj_c1_0003"            # finished, with a pair and a particlize file
FILES_A = {                      # name: kind
    f"{A}.json": "meta", f"{A}.log": "meta", f"{A}.xml": "meta",
    f"{A}_hadrons_bulk_jet.h5": "hadrons", f"{A}_hadrons_bulk_bg.h5": "hadrons",
    f"{A}_hadrons_jet_frag.h5": "hadrons", f"{A}_hadrons_extra_frag.h5": "hadrons",
    f"{A}_hadrons_bulk_jet_primary.h5": "primaries", f"{A}_inline_bulk_jet.h5": "inline",
    f"{A}_hadronize.log": "meta", f"{A}_colored_diagnostic.json": "meta",
    f"{A}_hadrons.root": "root", f"{A}.hepmc": "hepmc", f"{A}_notes.txt": "other",
}
FILES_C = {f"{C}.json": "meta", f"{C}.xml": "meta", f"{C}.log": "meta", f"{C}.h5": "pair",
           f"{C}_particlize.h5": "particlize", f"{C}_surfaces.h5": "surfaces"}
NO_JOB = {"run_jobs.campaign": "other", "run_jobs.finished": "other",
          "dj_c1_campaign.root": "root", "wake_observables.h5": "other"}


def _summary(n, done=True):
    return json.dumps({"events_requested": n, "events_written": n if done else n - 1})


def _write(p):
    if p.suffix == ".h5":
        with h5py.File(p, "w") as f:
            f.attrs["complete"] = True
            f["x"] = [len(p.name)]
    elif p.name.endswith("_colored_diagnostic.json"):
        p.write_text(json.dumps({"n": 1}))              # a .json that is no job summary
    elif p.suffix == ".json":
        p.write_text(_summary(40))
    else:
        p.write_text(p.name * 20)


def _prod(tmp_path):
    base = tmp_path / "out"
    d = base / "gpu0"
    d.mkdir(parents=True)
    for n in [*FILES_A, *FILES_C, *NO_JOB]:
        _write(d / n)
    (d / f"{B}.xml").write_text("job XML")
    _write(d / f"{B}_hadrons_bulk_jet.h5")
    (d / f"{A}_hadrons.root.part").write_text("being written")
    (d / ".hidden").write_text("x")
    (base / "seeds_used.tsv").write_text("seed\n")
    return base, d


def _follower(base, monkeypatch, store, delete="none", keep_free=None, verify_every=0):
    monkeypatch.setattr(uf.js_osdf, "credential", lambda a: "token")
    monkeypatch.setattr(uf.js_osdf, "OsdfStore", lambda *a, **k: store)
    a = SimpleNamespace(outbase=str(base), remote="dj_c1", delete=core.parse_delete(delete),
                        keep_free=keep_free, verify_every=verify_every, settle=0, jobs=2,
                        namespace="/fno4hic", federation="osg-htc.org", token_file=None,
                        follow=False, follow_pid=None, interval=1, warn_free=0)
    return uf.Follower(a)


def test_job_file_kind_and_parse_delete():
    for n, k in {**FILES_A, **FILES_C}.items():
        stem = A if n.startswith(A) else C
        assert core.job_file_kind(n, stem) == k, n
    assert core.job_file_kind("wake_observables.h5", "") == "other"
    assert core.job_file_kind("wake_observables.h5") == "pair"        # the old rule, no stem
    assert core.parse_delete("none") == ()
    assert core.parse_delete("all") == ("pair", "particlize")
    assert core.parse_delete("hadrons,pair") == ("pair", "hadrons")    # in JOB_KINDS' order
    assert core.parse_delete("data") == core.JOB_KINDS
    assert core.parse_delete("none,primaries") == ("primaries",)
    with pytest.raises(argparse.ArgumentTypeError, match="hadrns"):
        core.parse_delete("hadrns")
    with pytest.raises(argparse.ArgumentTypeError):
        core.parse_delete("meta")                                       # never deleted


def test_what_h5_takes_every_hadron_file():
    names = [f"{A}_hadrons_extra_frag.h5", f"{A}_hadrons_bulk_bg_primary.h5",
             f"{A}_inline_jet_frag.h5", f"{C}_surfaces.h5", f"{A}_hadrons_jet_neg.h5"]
    assert set(core.classify(names).values()) == {"h5"}


def test_job_layout(tmp_path, monkeypatch):
    base, d = _prod(tmp_path)
    jobs, owner = uf.Follower.job_layout(d)
    assert jobs == {A: True, B: False, C: True}
    for n in FILES_A:
        assert owner[n] == A, n
    assert owner[f"{B}_hadrons_bulk_jet.h5"] == B
    assert all(owner[n] is None for n in NO_JOB)
    assert f"{A}_hadrons.root.part" not in owner and ".hidden" not in owner
    # the longest stem wins: a job whose stem extends another's
    (d / f"{A}_b.xml").write_text("job XML")
    (d / f"{A}_b.json").write_text(_summary(5, done=False))
    _write(d / f"{A}_b_hadrons_bulk_jet.h5")
    jobs, owner = uf.Follower.job_layout(d)
    assert jobs[f"{A}_b"] is False and owner[f"{A}_b_hadrons_bulk_jet.h5"] == f"{A}_b"
    assert owner[f"{A}_hadrons_bulk_jet.h5"] == A


def test_upload_every_file_of_finished_jobs(tmp_path, monkeypatch):
    base, d = _prod(tmp_path)
    store = MemOsdf()
    f = _follower(base, monkeypatch, store)
    f.one_pass()
    up = {n.split("/", 2)[2] for n in store.uploads}
    assert up == set(FILES_A) | set(FILES_C)              # not B's, not the files of no job
    kinds = {Path(k).name: e["kind"] for k, e in f.state.items()}
    assert kinds == {**FILES_A, **FILES_C}
    # B finishes and writes a hadron file later; then the final pass: the files of no job
    (d / f"{B}.json").write_text(_summary(40))
    _write(d / f"{B}_hadrons_jet_frag.h5")
    f.one_pass(final=True)
    up = {n.split("/", 2)[-1] for n in store.uploads}
    assert {f"{B}.json", f"{B}.xml", f"{B}_hadrons_bulk_jet.h5", f"{B}_hadrons_jet_frag.h5",
            *NO_JOB, "seeds_used.tsv"} <= up
    assert not any(n.endswith((".part", ".hidden")) for n in up)
    assert store.data()[f"dj_c1/gpu0/{A}_hadrons_extra_frag.h5"] == \
        (d / f"{A}_hadrons_extra_frag.h5").read_bytes()


def test_unfinished_job_never_uploaded(tmp_path, monkeypatch):
    base, d = _prod(tmp_path)
    store = MemOsdf()
    _follower(base, monkeypatch, store).one_pass(final=True)
    assert not any(B in n for n in store.uploads)


@pytest.mark.parametrize("delete, gone", [
    ("hadrons", {"hadrons"}),
    ("hadrons,primaries", {"hadrons", "primaries"}),
    ("all", {"pair", "particlize"}),
    ("data", set(core.JOB_KINDS)),
])
def test_delete_kinds(tmp_path, monkeypatch, delete, gone):
    base, d = _prod(tmp_path)
    store = MemOsdf()
    f = _follower(base, monkeypatch, store, delete=delete, verify_every=2)
    f.one_pass()
    for n, k in {**FILES_A, **FILES_C}.items():
        assert (d / n).exists() == (k not in gone), (n, k)
    assert (d / f"{B}_hadrons_bulk_jet.h5").exists()             # unfinished: not uploaded
    assert all((d / n).exists() for n in NO_JOB)                  # not uploaded yet
    assert store.downloads                                        # --verify-every compared
    f.one_pass(final=True)                                        # the final pass: no job's too
    for n, k in NO_JOB.items():
        assert (d / n).exists() == (k not in gone), n
    assert (base / "seeds_used.tsv").exists()


def test_delete_keep_free(tmp_path, monkeypatch):
    base, d = _prod(tmp_path)
    store = MemOsdf()
    f = _follower(base, monkeypatch, store, delete="hadrons", keep_free=100)
    monkeypatch.setattr(uf.Follower, "free", lambda self: 1000)    # enough space: keep all
    f.one_pass()
    assert all((d / n).exists() for n in FILES_A)
    monkeypatch.setattr(uf.Follower, "free", lambda self: 10)      # short of space: delete
    f.one_pass()
    assert not (d / f"{A}_hadrons_bulk_jet.h5").exists()


def test_delete_old_state_without_kinds(tmp_path, monkeypatch):
    """An upload_state.json of an older version has no kinds: by name (other .h5 = pair)."""
    base, d = _prod(tmp_path)
    store = MemOsdf()
    f = _follower(base, monkeypatch, store)
    f.one_pass()
    for e in f.state.values():
        e.pop("kind")
    f._save_state()
    f = _follower(base, monkeypatch, store, delete="pair")
    f.delete()
    assert not (d / f"{C}.h5").exists() and (d / f"{C}_particlize.h5").exists()
    assert (d / f"{A}_hadrons_bulk_jet.h5").exists()


def test_cli_delete_value(capsys):
    with pytest.raises(SystemExit):
        sys.argv = ["upload_follow.py", "/nowhere", "R", "--delete", "hadrns"]
        uf.main()
    assert "hadrns" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        sys.argv = ["upload_follow.py", "/nowhere", "R", "--keep-free", "10G"]
        uf.main()
    assert "--keep-free needs --delete" in capsys.readouterr().err


def test_one_run_jobs_directory(tmp_path, monkeypatch):
    """OUTBASE = one run_jobs.sh directory (a one-GPU machine): its files go to REMOTE/."""
    base, d = _prod(tmp_path)
    (base / "seeds_used.tsv").rename(d / "seeds_used.tsv")
    store = MemOsdf()
    f = _follower(d, monkeypatch, store, delete="hadrons")
    f.one_pass(final=True)
    up = set(store.uploads)
    assert f"dj_c1/{A}_hadrons_extra_frag.h5" in up and "dj_c1/run_jobs.campaign" in up
    assert "dj_c1/seeds_used.tsv" in up
    assert not any("upload_state" in n or "/gpu0/" in n for n in up)
    assert not (d / f"{A}_hadrons_jet_frag.h5").exists() and (d / "seeds_used.tsv").exists()
    assert (d / uf.STATE).exists()
