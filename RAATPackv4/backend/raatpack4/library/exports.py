"""Reports and mix files that were made: kept in the program's own folder, never written over, and opened with the computer's own programs."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict

from .errors import LibraryError, NotFound

KINDS = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "pdf": "application/pdf", "csv": "text/csv; charset=utf-8", "png": "image/png", "raatmix": "application/octet-stream"}


def folder(data_folder: Path) -> Path:
    return data_folder / "exports"


def save(data_folder: Path, name: str, report_id: str, kind: str, data: bytes) -> str:
    """Write a file under a name that ends with its ID, or with its time, and is not used yet: SCB_Route_1_20261224-101500-3F9A1C.xlsx."""
    here = folder(data_folder)
    here.mkdir(parents=True, exist_ok=True)
    stem = f"{name}_{report_id}"
    for n in range(1, 1000):
        path = here / f"{stem}{f' ({n})' if n > 1 else ''}.{kind}"
        try:
            with open(path, "xb") as out:
                out.write(data)
            return path.name
        except FileExistsError:
            continue
        except OSError as e:
            path.unlink(missing_ok=True)                   # half a file is worse than none
            raise LibraryError(f"The file could not be written to {here}: {e.strerror}. Check that the disk is not full.") from None
    raise LibraryError("The file could not be saved. Try again.")


def find(data_folder: Path, name: str) -> Path:
    """A file by its name. Only one from this folder: a name with a folder in it, or of another kind of file, is refused."""
    path = folder(data_folder) / name
    if not re.fullmatch(r"[\w .()',&+=@!#$%^{}~;\[\]-]+", name) or path.suffix[1:] not in KINDS or path.parent != folder(data_folder) or not path.is_file():
        raise NotFound("This file is no longer in the folder.")
    return path


def show(path: Path) -> None:
    """Open a report, or the folder with all of them, as if someone had double-clicked it."""
    try:
        _start(path)
    except OSError as e:
        raise LibraryError(f"The computer could not open {path.name}: {e.strerror}. It is saved in {path if path.is_dir() else path.parent}.") from None


def _start(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(path))                            # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def about(data_folder: Path, name: str, report_id: str) -> Dict[str, str]:
    return {"name": name, "folder": str(folder(data_folder)), "id": report_id}
