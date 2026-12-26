"""The name of the person using the program. It is entered once and stored beside everything they save."""
from __future__ import annotations

import json
from pathlib import Path

from . import files
from .errors import LibraryError


def read(folder: Path) -> str:
    try:
        return str(json.loads(files.patiently(lambda: (folder / "person.json").read_text(encoding="utf-8")))["name"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def write(folder: Path, name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise LibraryError("Enter your name.")
    try:
        files.write_whole(folder / "person.json", json.dumps({"name": name}).encode("utf-8"))
    except PermissionError:
        raise LibraryError("Your name was not saved, because another program is using its file. Try again in a moment.") from None
    return name
