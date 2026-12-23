"""The name of the person using the program. It is entered once and stored beside everything they save."""
from __future__ import annotations

import json
from pathlib import Path

from .errors import LibraryError


def read(folder: Path) -> str:
    try:
        return str(json.loads((folder / "person.json").read_text(encoding="utf-8"))["name"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def write(folder: Path, name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise LibraryError("Enter your name.")
    (folder / "person.json").write_text(json.dumps({"name": name}), encoding="utf-8")
    return name
