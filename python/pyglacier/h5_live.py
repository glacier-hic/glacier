"""
python/pyglacier/h5_live.py

Opening production files for reading while a job may still write them.

A running job holds its HDF5 files open for writing, and HDF5's file locking then refuses
every other open (``BlockingIOError: ... unable to lock file``).  The hadron and
particlize writers commit each event as they go (the rows first, then the offsets and
``nunits_written`` / ``nevents_written``, then a flush), so the committed events of a
live file are complete and can be read without the lock.

* :func:`open_h5` opens a file for reading.  A file refused for its lock raises
  :class:`FileLockedError`, which says so and how to read it anyway, instead of a bare
  OSError that callers might take for a missing or foreign file.
* A path registered with :func:`register_live` (``HadronFileReader(..., live=True)`` does
  this for the files of its campaign) is opened without locking, wherever it is opened.

Reading without the lock does not disturb the writer.  The reader sees the file as of its
last flush; it must read only what the counters say was committed, which the readers do.
"""
from __future__ import annotations

import os

__all__ = ["FileLockedError", "open_h5", "register_live", "is_live", "is_lock_error"]

_LIVE = set()


class FileLockedError(OSError):
    """An HDF5 file another process holds open for writing (HDF5 file locking)."""


def _key(path):
    return os.path.abspath(os.fspath(path))


def register_live(paths):
    """Open these paths without HDF5 file locking from now on (for reading only)."""
    for p in paths:
        _LIVE.add(_key(p))


def is_live(path):
    return _key(path) in _LIVE


def is_lock_error(exc):
    """True if ``exc`` is HDF5 refusing an open for another process's lock."""
    return isinstance(exc, OSError) and "lock" in str(exc).lower()


def open_h5(path, live=None):
    """``h5py.File(path, "r")``; without file locking if ``live`` (None: if the path was
    registered with :func:`register_live`).  A file locked by a running job raises
    :class:`FileLockedError`."""
    import h5py

    path = os.fspath(path)
    if live is None:
        live = is_live(path)
    if live:
        try:
            return h5py.File(path, "r", locking=False)
        except TypeError as exc:                     # h5py < 3.5 has no locking=
            raise RuntimeError(f"{path}: reading a live file needs h5py >= 3.5 (or set "
                               "HDF5_USE_FILE_LOCKING=FALSE)") from exc
    try:
        return h5py.File(path, "r")
    except OSError as exc:
        if is_lock_error(exc):
            raise FileLockedError(
                f"{path} is locked: a job is still writing it. Read the events it has "
                "committed with HadronFileReader(..., live=True), or set "
                "HDF5_USE_FILE_LOCKING=FALSE in the reader's environment.") from exc
        raise
