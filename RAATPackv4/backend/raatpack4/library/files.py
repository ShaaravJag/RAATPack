"""The original machine files, kept exactly as they were loaded (SPEC A-1).

Each one is stored under its fingerprint, so the same file is kept once and a changed copy cannot be
mistaken for the original. Its own name is in the library, beside the test it was loaded for.
"""
from __future__ import annotations

import gc
import hashlib
import os
import re
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

from .errors import LibraryError


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plain_name(name: str) -> str:
    """The file's name without any folders in front of it."""
    return re.sub(r"[\x00-\x1f]", "", re.split(r"[\\/]", name or "")[-1]).strip() or "file"


def keep(folder: Path, data: bytes) -> str:
    """Store a file and give back its fingerprint. A copy that is already there and undamaged is left alone."""
    sha256 = fingerprint(data)
    path = _path(folder, sha256)
    if not (path.exists() and fingerprint(path.read_bytes()) == sha256):
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{sha256}.{uuid.uuid4().hex}.part")       # so a half-written file is never taken for a whole one
        part.write_bytes(data)
        os.replace(part, path)
    return sha256


def read(folder: Path, sha256: str, name: str) -> bytes:
    """The stored file, checked against its fingerprint first."""
    path = _path(folder, sha256)
    if not path.exists():
        raise LibraryError(f"The stored copy of {name} is missing. Its saved results are not affected.")
    data = path.read_bytes()
    if fingerprint(data) != sha256:
        raise LibraryError(f"The stored copy of {name} has been changed or damaged, so it was not used. Its saved results are not affected.")
    return data


def on_disk(name: str, data: bytes, read: Callable[[Path], Any]) -> Any:
    """What `read` gives for a temporary copy of a file. The calculations read a file under its own name, because they use its ending and
    put the name in their messages."""
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / re.sub(r'[<>:"|?*]', "_", name)
        path.write_bytes(data)
        try:
            return read(path)
        finally:
            if os.name == "nt":
                gc.collect()                # Windows cannot delete the copy while the Excel reader still holds it


def _path(folder: Path, sha256: str) -> Path:
    return folder / "files" / sha256
