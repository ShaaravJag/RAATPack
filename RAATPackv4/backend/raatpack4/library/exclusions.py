"""Results that are left out of the averages, each with a reason (SPEC S-4, A-4). The result itself stays, and leaving it out never changes it."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, Tuple

from . import catalog, runs
from .errors import LibraryError
from .store import Library, _mix, now, record

LONGEST = 200


def of(library: Library, mix_id: str) -> Dict[Tuple[str, str], Dict[str, str]]:
    """What is left out of a mix's averages, by file and wheel. A test without wheels has an empty name for it."""
    with library.open() as db:
        _mix(db, mix_id)
        return {(r["run_id"], r["wheel"]): {k: r[k] for k in ("reason", "person", "at")} for r in db.execute(
            "SELECT left_out.* FROM left_out JOIN test_run ON test_run.id = run_id WHERE mix_id = ?", [mix_id])}


def leave_out(library: Library, mix_id: str, run_id: str, wheel: str, person: str, reason: str) -> None:
    reason = " ".join(reason.split())
    if not reason:
        raise LibraryError("Give a short reason. It is kept in the record and shown in the report.")
    if len(reason) > LONGEST:
        raise LibraryError(f"Keep the reason under {LONGEST} letters.")
    with library.save() as db:
        run, before = _find(db, mix_id, run_id, wheel)
        if runs._results(db, run_id)[-1]["error"]:
            raise LibraryError(f"{run['file_name']} could not be calculated, so it is not in any average.")
        if before != reason:
            at = now()
            db.execute("INSERT INTO left_out (run_id, wheel, reason, at, person) VALUES (?, ?, ?, ?, ?) "
                       "ON CONFLICT (run_id, wheel) DO UPDATE SET reason = excluded.reason, at = excluded.at, person = excluded.person", [run_id, wheel, reason, at, person])
            _record(db, mix_id, run, wheel, person, "Left out of the averages", old=before, new=reason, at=at)


def put_back(library: Library, mix_id: str, run_id: str, wheel: str, person: str) -> None:
    with library.save() as db:
        run, before = _find(db, mix_id, run_id, wheel)
        if before is not None:
            db.execute("DELETE FROM left_out WHERE run_id = ? AND wheel = ?", [run_id, wheel])
            _record(db, mix_id, run, wheel, person, "Put back in the averages", old=before)


def _find(db: sqlite3.Connection, mix_id: str, run_id: str, wheel: str) -> Tuple[sqlite3.Row, Any]:
    """A run, and the reason one of its results is already left out for."""
    run = runs._run(db, mix_id, run_id)
    if wheel not in catalog.wheel_values(run["test"], json.loads(runs._results(db, run_id)[-1]["outcome"])):
        raise LibraryError(f"{run['file_name']} has no such result.")
    found = db.execute("SELECT reason FROM left_out WHERE run_id = ? AND wheel = ?", [run_id, wheel]).fetchone()
    return run, found and found["reason"]


def _record(db: sqlite3.Connection, mix_id: str, run: sqlite3.Row, wheel: str, person: str, action: str, **what: Any) -> None:
    used = json.loads(runs._results(db, run["id"])[-1]["inputs"])["samples"]
    record(db, mix_id, person, action, field=run["file_name"] + (f", {catalog.WHEEL_NAMES[wheel].lower()} wheel" if wheel else ""),
           sample_id=used[0]["id"] if len(used) == 1 else None, **what)
