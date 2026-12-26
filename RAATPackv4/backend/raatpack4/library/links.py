"""Which compacted sample each cut sample came from (SPEC M-2).

In the lab's table the cut piece keeps the number of the sample it was cut from. So a match is suggested
from the number and the ageing, within one tab, and nothing is linked until the engineer confirms it.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Collection, Dict, List, Optional, Set

from . import labels
from .errors import LibraryError, NotFound
from .store import record

LINKED = "Linked a cut sample"              # confirmed by a person, including "none of them"
UNLINKED = "A cut sample lost its link"     # because one of the two was moved, changed or removed


def suggest(found: List[Dict[str, Any]], settled: Collection[str] = ()) -> Dict[str, str]:
    """cut sample -> compacted sample, for cut samples that nobody has settled yet.

    Samples of a test that is run uncut, such as IDEAL-CT, are not offered. If more than one compacted sample
    fits, none is suggested.
    """
    whole: Dict[Any, List[str]] = {}
    for s in found:
        if s["kind"] == "compacted" and not labels.is_whole_test(s["type"]):
            whole.setdefault(_fits(s), []).append(s["id"])
    return {s["id"]: whole[_fits(s)][0] for s in found
            if s["kind"] == "cut" and not s["cut_from"] and s["id"] not in settled and len(whole.get(_fits(s), [])) == 1}


def _fits(s: Dict[str, Any]) -> Any:
    return s["tab"], labels.same("", s["number"]), labels.is_aged(s["type"])


def settled(db: sqlite3.Connection, mix_id: str) -> Set[str]:
    """The cut samples whose link a person has decided. Losing a link opens the question again."""
    last = {r["sample_id"]: r["action"] for r in db.execute(
        "SELECT sample_id, action FROM history WHERE mix_id = ? AND action IN (?, ?) ORDER BY id", [mix_id, LINKED, UNLINKED])}
    return {sample_id for sample_id, action in last.items() if action == LINKED}


def save(db: sqlite3.Connection, mix_id: str, person: str, cut_id: str, compacted_id: Optional[str], at: str) -> None:
    """Link a cut sample, or settle that it came from none of the samples here (None)."""
    cut = row(db, mix_id, cut_id)
    if compacted_id == cut["cut_from"] and (compacted_id or cut_id in settled(db, mix_id)):
        return
    if cut["kind"] != "cut":
        raise LibraryError(f"{_label(cut)} is not a cut sample, so it cannot be linked. Nothing was saved.")
    compacted = row(db, mix_id, compacted_id) if compacted_id else None
    if compacted and (compacted["kind"] != "compacted" or compacted["tab"] != cut["tab"]):
        raise LibraryError(f"{_label(cut)} can only be linked to a compacted sample in its own tab. Nothing was saved.")
    old = row(db, mix_id, cut["cut_from"]) if cut["cut_from"] else None
    db.execute("UPDATE sample SET cut_from = ? WHERE id = ?", [compacted_id, cut_id])
    record(db, mix_id, person, LINKED, sample_id=cut_id, field="cut_from", old=old and _label(old), new=compacted and _label(compacted), at=at)


def drop_broken(db: sqlite3.Connection, mix_id: str, person: str, at: str) -> None:
    """After a change: a link between two tabs, or to a sample that is not a compacted one, no longer means anything."""
    _drop(db, mix_id, person, "(c.tab <> p.tab OR c.kind <> 'cut' OR p.kind <> 'compacted')", [], at)


def drop_from(db: sqlite3.Connection, mix_id: str, person: str, compacted_id: str) -> None:
    """Before a compacted sample is removed."""
    _drop(db, mix_id, person, "p.id = ?", [compacted_id])


def _drop(db: sqlite3.Connection, mix_id: str, person: str, which: str, values: List[str], at: Optional[str] = None) -> None:
    for r in db.execute(f"SELECT c.id, p.type, p.number FROM sample c JOIN sample p ON p.id = c.cut_from WHERE c.mix_id = ? AND {which}",
                        [mix_id, *values]).fetchall():
        db.execute("UPDATE sample SET cut_from = NULL WHERE id = ?", [r["id"]])
        record(db, mix_id, person, UNLINKED, sample_id=r["id"], field="cut_from", old=_label(r), at=at)


def row(db: sqlite3.Connection, mix_id: str, sample_id: str) -> sqlite3.Row:
    found = db.execute("SELECT * FROM sample WHERE id = ? AND mix_id = ?", [sample_id, mix_id]).fetchone()
    if found is None:
        raise NotFound("This sample is not in the mix.")
    return found


def _label(s: Any) -> str:
    return labels.label(s["type"], s["number"])
