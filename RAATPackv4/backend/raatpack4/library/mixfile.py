"""A mix as one file, with its machine files inside, to open on another computer (SPEC M-7, plan task 47).

The file is a zip that can be read without RAAT-Pack. mix.json has every row that the library has about the mix, files/ has each
machine file under its fingerprint, and fingerprint.txt is the one of mix.json. What was removed or corrected is in it too, because the
history would not be complete without it.

Opening one never replaces a mix that is already here. The file is first checked and put into a library of its own, so a file that is
damaged, or that this program cannot show, changes nothing.
"""
from __future__ import annotations

import json
import re
import sqlite3
import zipfile
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, List, Mapping, Tuple

from .. import __version__
from . import compare, dm, files, runs, samples
from .errors import LibraryError
from .store import STEPS, Library, _mix, new_id, now, record

ENDING = "raatmix"
KIND, FORMAT = "RAAT-Pack 4 mix", 1
CONTENTS, SEAL, FOLDER = "mix.json", "fingerprint.txt", "files/"
OPENED = "Opened from a mix file"           # the line in the history of the mix that was opened

OF_RUN = "run_id IN (SELECT id FROM test_run WHERE mix_id = :mix)"
TABLES = {"mix": "id = :mix", "paste": "mix_id = :mix", "sample": "mix_id = :mix", "test_run": "mix_id = :mix", "result": OF_RUN, "left_out": OF_RUN, "history": "mix_id = :mix"}
NUMBERED = ("result", "history")            # their id only gives the order, and the library that they go into has its own numbers
IDS = ("id", "mix_id", "sample_id", "cut_from", "paste_id", "run_id")
MENTIONS = {"result": ("inputs",), "history": ("old",)}         # text in which a sample or a paste can be named by its id
Rows = Dict[str, List[Dict[str, Any]]]


# ---- saving ----

def pack(library: Library, mix_id: str, person: str) -> bytes:
    """A mix as one file. A stored machine file that is missing or damaged is named, and then there is no file, because it could not give the same results."""
    with library.open() as db:
        db.execute("BEGIN")                 # every row as it was at one moment, also when something is saved meanwhile
        _mix(db, mix_id)
        rows = _rows(db, mix_id)
    text = json.dumps({"kind": KIND, "format": FORMAT, "layout": len(STEPS), "program": __version__, "calculations": runs.calculations(),
                       "saved_at": now(), "saved_by": person, "rows": rows}, ensure_ascii=False, allow_nan=False, indent=1).encode("utf-8")
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(CONTENTS, text)
        z.writestr(SEAL, files.fingerprint(text))
        for sha256, name in _files(rows).items():
            z.writestr(FOLDER + sha256, files.read(library.folder, sha256, name))
    return out.getvalue()


def _rows(db: sqlite3.Connection, mix_id: str) -> Rows:
    """Everything the library has about a mix, in the order it was saved."""
    found = {table: [dict(r) for r in db.execute(f"SELECT * FROM {table} WHERE {which} ORDER BY rowid", {"mix": mix_id})] for table, which in TABLES.items()}
    return {table: [{k: v for k, v in r.items() if not (k == "id" and table in NUMBERED)} for r in rows] for table, rows in found.items()}


def _files(rows: Rows) -> Dict[str, str]:
    """The fingerprint and name of every machine file that a result was ever made from. Those of Dynamic Modulus are only in its inputs."""
    out = {r["file_sha256"]: r["file_name"] for r in rows["test_run"] if r["file_sha256"]}
    for r in rows["result"]:
        inputs = json.loads(r["inputs"])
        for f in (*inputs.get("files", ()), *filter(None, [inputs.get("hirsch")])):
            out.setdefault(f["sha256"], f["name"])
    return out


# ---- opening ----

def unpack(library: Library, person: str, name: str, data: bytes, copy: bool = False) -> Dict[str, Any]:
    """Open a mix file. Gives the id of the mix, or what is known about the same mix if that is already here.

    copy: open it beside the mix that is already here, as a mix of its own with another name.
    """
    name = files.plain_name(name)
    about, kept = _read(name, data)
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            rows = _tried(Path(folder), about, kept)
        except Exception as e:              # whatever is wrong with the contents, it is found here and not in the real library
            if _no_room(e):
                raise LibraryError(f"{name} could not be checked, because this computer could not save a temporary copy: {_no_room(e)}. Nothing was changed.") from None
            raise LibraryError(f"{name} is not damaged, but this RAAT-Pack does not understand what is in it, so it was not opened. Nothing was changed.") from None
    try:
        with library.save() as db:
            return _kept(library.folder, db, person, name, about, rows, kept, copy)
    except (OSError, sqlite3.OperationalError) as e:
        raise LibraryError(f"{name} could not be saved on this computer: {_no_room(e) or e}. The mix was not opened.") from None


def _kept(folder: Path, db: sqlite3.Connection, person: str, name: str, about: Mapping[str, Any], rows: Rows, kept: Mapping[str, bytes], copy: bool) -> Dict[str, Any]:
    """Put the mix into the real library, unless it is already there."""
    [mix], at = rows["mix"], now()
    here = db.execute("SELECT * FROM mix WHERE id = ?", [mix["id"]]).fetchone()
    if here and not copy:
        return {"mix": None, "already": {"id": here["id"], "name": here["name"], **_apart(_rows(db, here["id"]), rows)}}
    called = mix["name"]
    if here:
        rows = _renamed(rows)
        [mix], taken = rows["mix"], {r["name"] for r in db.execute("SELECT name FROM mix")}
        mix["name"] = next(n for n in (f"{called} (copy{f' {k}' if k > 1 else ''})" for k in range(1, len(taken) + 2)) if n not in taken)
    _put(db, rows)
    record(db, mix["id"], person, OPENED, old=name, new=f"saved {about['saved_at']} by {about['saved_by'] or 'someone who did not enter a name'}", at=at)
    if mix["name"] != called:
        record(db, mix["id"], person, "Changed a mix detail", field="name", old=called, new=mix["name"], at=at)
    for one in kept.values():
        files.keep(folder, one)
    return {"mix": mix["id"], "already": None}


def _read(name: str, data: bytes) -> Tuple[Dict[str, Any], Dict[str, bytes]]:
    """What is in the file, with every part checked against its fingerprint."""
    if not name.casefold().endswith(f".{ENDING}"):
        raise LibraryError(f"{name} is not a mix file. A mix file is made with “Save as one file” on the page of a mix, and its name ends with .{ENDING}.")
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            text = z.read(CONTENTS)
            about = json.loads(text)
            whole = z.read(SEAL).decode("ascii") == files.fingerprint(text) and about["kind"] == KIND
            if whole and (about["format"] > FORMAT or about["layout"] > len(STEPS)):
                raise LibraryError(f"{name} was saved by a newer RAAT-Pack 4. Install the newer version to open it. Nothing was changed.")
            needed = [FOLDER + sha256 for sha256 in _files(about["rows"])]
            whole = whole and sorted(z.namelist()) == sorted([CONTENTS, SEAL, *needed])
            kept = {part.removeprefix(FOLDER): z.read(part) for part in needed}
    except LibraryError:
        raise
    except Exception:                       # a damaged zip can fail in many ways
        whole = False
    if not whole or any(files.fingerprint(one) != sha256 for sha256, one in kept.items()):
        raise LibraryError(f"{name} is damaged or was changed, so it was not opened. Nothing was changed on this computer. Copy the file again from where it came from, "
                           "or save the mix as one file again on the other computer.")
    return about, kept


def _tried(folder: Path, about: Mapping[str, Any], kept: Mapping[str, bytes]) -> Rows:
    """The rows after they were in a library of their own, which this program could bring up to date and show."""
    rows, layout = about["rows"], about["layout"]
    [mix] = rows["mix"]
    if not 1 <= layout <= len(STEPS) or not all(re.fullmatch(r"[0-9a-f]{32}", i) for i in _ids(rows)) or any(files.plain_name(n) != n for n in _files(rows).values()):
        raise ValueError
    with Library(folder, layout).save() as db:
        _put(db, rows)
    for one in kept.values():
        files.keep(folder, one)
    library = Library(folder)
    samples.samples(library, mix["id"]), compare.side_by_side(library, mix["id"]), dm.tests(library, mix["id"])
    with library.open() as db:
        return _rows(db, mix["id"])


def _no_room(e: Exception) -> str:
    """What is wrong with the disk, if that is what went wrong."""
    return e.strerror or str(e) if isinstance(e, OSError) else str(e) if getattr(e, "sqlite_errorcode", None) in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN) else ""


def _put(db: sqlite3.Connection, rows: Rows) -> None:
    db.execute("PRAGMA defer_foreign_keys = ON")                # a cut sample can come before the one it was cut from
    for table in TABLES:
        columns = [c["name"] for c in db.execute(f"PRAGMA table_info({table})") if not (c["name"] == "id" and table in NUMBERED)]
        for row in rows[table]:
            if row.keys() != set(columns):
                raise ValueError(table)
            db.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", [row[c] for c in columns])


def _ids(rows: Rows) -> List[str]:
    return [r[k] for every in rows.values() for r in every for k in IDS if r.get(k) is not None]


def _renamed(rows: Rows) -> Rows:
    """The same rows with new ids throughout, for a mix beside the one it was copied from. No other part of a saved result changes."""
    new: Dict[str, str] = defaultdict(new_id)
    out = {table: [{k: new[v] if k in IDS and v is not None else v for k, v in r.items()} for r in every] for table, every in rows.items()}
    for table, columns in MENTIONS.items():
        for r in out[table]:
            for k in columns:
                r[k] = r[k] and re.sub(r'"([0-9a-f]{32})"', lambda m: f'"{new[m[1]]}"' if m[1] in new else m[0], r[k])
    return out


def _apart(here: Rows, there: Rows) -> Dict[str, Any]:
    """How the mix that is here differs from the one in the file: how many lines each history has after the last one that they share."""
    here, there = ({**r, "history": [h for h in r["history"] if h["action"] != OPENED]} for r in (here, there))
    a, b = here["history"], there["history"]
    shared = next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return {"same": here == there, "later_here": len(a) - shared, "later_in_file": len(b) - shared}
