"""The samples of a mix: read from a pasted table, checked, and saved (SPEC sections 4 and 6)."""
from __future__ import annotations

import json
import math
from typing import Any, Collection, Dict, List, Mapping, Tuple

from .. import __version__
from ..added import air_voids
from ..engine.run import column_statistics
from ..paste import table as paste
from . import labels, links, settings
from .errors import LibraryError
from .store import Library, _mix, new_id, now, record, same_as

KINDS = ("compacted", "cut")
WEIGHED = ("dry_g", "in_water_g", "surface_dry_g", "k", "gmb", "gmm")
NAMES = ("tab", "kind", "type", "number")
FIELDS = (*NAMES, *paste.NUMBERS)
CHANGED, TYPED = "Changed a sample", "Typed a sample"


def samples(library: Library, mix_id: str) -> List[Dict[str, Any]]:
    """Every sample of a mix, in the order they were added."""
    with library.open() as db:
        _mix(db, mix_id)
        edits: Dict[str, List[Dict[str, Any]]] = {}
        for h in db.execute("SELECT * FROM history WHERE mix_id = ? AND action = ? ORDER BY id", [mix_id, CHANGED]):
            edits.setdefault(h["sample_id"], []).append({k: h[k] for k in ("at", "person", "field", "old", "new")})
        allowance = settings.read(library.folder)["weights_allowance_pct"]
        found = [_shown(r, edits.get(r["id"], []), allowance) for r in db.execute("SELECT * FROM sample WHERE mix_id = ? ORDER BY position", [mix_id])]
        suggested = links.suggest(found, links.settled(db, mix_id))
        return [{**s, "cut_from_suggested": suggested.get(s["id"])} for s in found]


def entered(library: Library, mix_id: str) -> Dict[str, Dict[str, Any]]:
    """How each sample of a mix was first entered: when, by whom, and on which line of a pasted table (None when it was typed)."""
    with library.open() as db:
        _mix(db, mix_id)
        pasted = {s["id"]: {"at": s["at"], "person": s["person"], "line": s["paste_line"]} for s in db.execute("SELECT sample.id, paste_line, at, person FROM sample JOIN paste ON paste.id = paste_id WHERE sample.mix_id = ?", [mix_id])}
        typed = {h["sample_id"]: {"at": h["at"], "person": h["person"], "line": None} for h in db.execute("SELECT sample_id, at, person FROM history WHERE mix_id = ? AND action = ?", [mix_id, TYPED])}
        return {**typed, **pasted}


def tabs(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"tab": tab, "name": name, "samples": sum(s["tab"] == tab for s in found)} for tab, name in labels.TABS.items()]


def types(found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Air voids of each sample type on its own. The lab's sheet averages every row together (SPEC section 6)."""
    groups: Dict[Any, List[Dict[str, Any]]] = {}
    for s in found:
        groups.setdefault((s["tab"], s["kind"], labels.same(s["type"])), []).append(s)
    out = []
    for (tab, kind, _), members in groups.items():
        average, sd, _ = column_statistics(s["air_voids_pct"] for s in members)
        out.append({"tab": tab, "kind": kind, "type": members[0]["type"], "samples": [s["id"] for s in members],
                    "with_air_voids": sum(s["air_voids_pct"] is not None for s in members), "average": average, "sd": sd})
    return out


def preview(library: Library, mix_id: str, text: str, leave_out: Collection[int] = (), *, tab: str) -> paste.Table:
    """How a pasted table would be read into a tab of this mix. Nothing is saved."""
    with library.open() as db:
        _mix(db, mix_id)
        return _read(library, db, mix_id, text, leave_out, tab)


def suggested_kinds(table: paste.Table) -> List[Dict[str, Any]]:
    """Each sample type in the paste, with compacted or cut suggested for it."""
    found: Dict[str, Dict[str, Any]] = {}
    for row in table.samples:
        if row.type:
            entry = found.setdefault(labels.same(row.type), {"type": row.type, "kind": labels.suggest_kind(row.type), "samples": 0})
            entry["samples"] += 1
    return list(found.values())


def save_paste(library: Library, mix_id: str, person: str, text: str, kinds: Mapping[str, str],
               leave_out: Collection[int] = (), *, tab: str) -> List[Dict[str, Any]]:
    """Save a pasted table. The text is read again here, so what is saved is what Excel gave, not what a screen sent.

    kinds: "compacted" or "cut" for each sample type, as the engineer confirmed it.
    """
    chosen = {labels.same(t): k for t, k in kinds.items()}
    paste_id, at = new_id(), now()
    with library.save() as db:
        _mix(db, mix_id)
        table = _read(library, db, mix_id, text, leave_out, tab)
        if table.problem:
            raise LibraryError(table.problem)
        wrong = [r for r in table.samples if r.problems]
        if wrong:
            raise LibraryError(f"Row {wrong[0].line} still has a problem: {wrong[0].problems[0]} Nothing was saved.")
        if not table.samples:
            raise LibraryError("Every row was left out, so there is nothing to save.")
        db.execute("INSERT INTO paste (id, mix_id, text, left_out, at, person, program) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   [paste_id, mix_id, text, json.dumps(sorted(leave_out)), at, person, __version__])
        last = db.execute("SELECT COALESCE(MAX(position), 0) FROM sample WHERE mix_id = ?", [mix_id]).fetchone()[0]
        for position, row in enumerate(table.samples, start=last + 1):
            kind = chosen.get(labels.same(row.type))
            if kind not in KINDS:
                raise LibraryError(f"Choose compacted or cut for {row.type}. Nothing was saved.")
            sample_id = new_id()
            db.execute(f"INSERT INTO sample (id, mix_id, position, tab, kind, type, number, same_as, {', '.join(paste.NUMBERS)}, "
                       f"extra, paste_id, paste_line) VALUES (?{', ?' * 18})",
                       [sample_id, mix_id, position, tab, kind, row.type, row.number, same_as(row.type, row.number, tab),
                        *(row.values[n] for n in paste.NUMBERS), json.dumps(row.extra, ensure_ascii=False), paste_id, row.line])
            record(db, mix_id, person, "Pasted a sample", sample_id=sample_id, new=labels.label(row.type, row.number), at=at)
    return samples(library, mix_id)


def change(library: Library, mix_id: str, sample_id: str, person: str, values: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Correct any field of a saved sample. Each value that really changes is written in the history, old and new.

    values: any of NAMES and paste.NUMBERS, and "extra" for the columns beside the table. Other values stay as they are,
    so changing a weight never changes the specific gravity or the air voids by itself (SPEC P-7).
    "cut_from" is the compacted sample a cut one came from, or None to say it came from none of them.
    """
    with library.save() as db:
        _mix(db, mix_id)
        row = links.row(db, mix_id, sample_id)
        before = {k: row[k] for k in FIELDS}
        after, key = _checked(db, mix_id, {**before, **{k: v for k, v in values.items() if k in before}}, sample_id)
        extra = json.loads(row["extra"])
        beside = {name: " ".join((text or "").split()) for name, text in (values.get("extra") or {}).items() if name in extra}
        at = now()
        changes = [(name, before[name], after[name]) for name in FIELDS if after[name] != before[name]]
        changes += [(f"extra:{name}", extra[name], text) for name, text in beside.items() if text != extra[name]]
        for name, old, new in changes:
            record(db, mix_id, person, CHANGED, sample_id=sample_id, field=name, old=old, new=new, at=at)
        if changes:
            db.execute(f"UPDATE sample SET {', '.join(f'{name} = ?' for name in FIELDS)}, extra = ?, same_as = ? WHERE id = ?",
                       [*(after[name] for name in FIELDS), json.dumps({**extra, **beside}, ensure_ascii=False), key, sample_id])
        links.drop_broken(db, mix_id, person, at)
        if "cut_from" in values:
            links.save(db, mix_id, person, sample_id, values["cut_from"], at)
    return samples(library, mix_id)


def link(library: Library, mix_id: str, person: str, pairs: Mapping[str, str]) -> List[Dict[str, Any]]:
    """Link cut samples to the compacted ones they came from, all of them or none. pairs: cut sample -> compacted sample."""
    at = now()
    with library.save() as db:
        _mix(db, mix_id)
        for cut, compacted in pairs.items():
            links.save(db, mix_id, person, cut, compacted, at)
    return samples(library, mix_id)


def add(library: Library, mix_id: str, person: str, values: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Save one sample that was typed instead of pasted."""
    with library.save() as db:
        _mix(db, mix_id)
        new, key = _checked(db, mix_id, {name: values.get(name) for name in FIELDS})
        sample_id = new_id()
        position = db.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM sample WHERE mix_id = ?", [mix_id]).fetchone()[0]
        db.execute(f"INSERT INTO sample (id, mix_id, position, same_as, {', '.join(FIELDS)}) VALUES (?, ?, ?, ?{', ?' * len(FIELDS)})",
                   [sample_id, mix_id, position, key, *(new[name] for name in FIELDS)])
        record(db, mix_id, person, TYPED, sample_id=sample_id, new=labels.label(new["type"], new["number"]))
    return samples(library, mix_id)


def remove(library: Library, mix_id: str, sample_ids: Collection[str], person: str) -> List[Dict[str, Any]]:
    """Take samples out of a mix, all of them or none. The history keeps every value each one had."""
    with library.save() as db:
        _mix(db, mix_id)
        for sample_id in sample_ids:
            row = links.row(db, mix_id, sample_id)
            links.drop_from(db, mix_id, person, sample_id)
            had = {**{k: row[k] for k in (*FIELDS, "cut_from", "paste_id", "paste_line")}, "extra": json.loads(row["extra"])}
            record(db, mix_id, person, "Removed a sample", sample_id=sample_id, old=json.dumps(had, ensure_ascii=False))
            db.execute("DELETE FROM sample WHERE id = ?", [sample_id])
    return samples(library, mix_id)


def _checked(db, mix_id: str, values: Dict[str, Any], sample_id: str = "") -> Tuple[Dict[str, Any], str]:
    """The values as they will be stored, held to the same rules as a pasted row, and the key that keeps the sample unique."""
    out = {**values, **{name: " ".join((values[name] or "").split()) for name in ("type", "number")}}
    if not out["type"]:
        raise LibraryError("Enter a sample type, such as LTOA 115.")
    if not out["number"]:
        raise LibraryError("Enter a sample ID.")
    if out["kind"] not in KINDS:
        raise LibraryError("Choose compacted or cut.")
    _tab(out["tab"])
    if any(out[n] is not None and not math.isfinite(out[n]) for n in paste.NUMBERS):
        raise LibraryError("Every value should be a number or blank.")
    found = air_voids.check(**{k: out[k] for k in WEIGHED}, pasted_air_voids_pct=out["air_voids_pct"])
    if found.impossible:
        raise LibraryError(f"{found.impossible} Nothing was saved.")
    key = same_as(out["type"], out["number"], out["tab"])
    if db.execute("SELECT 1 FROM sample WHERE mix_id = ? AND same_as = ? AND id <> ?", [mix_id, key, sample_id]).fetchone():
        raise LibraryError(f"{labels.label(out['type'], out['number'])} is already in the {labels.TABS[out['tab']]} tab. Nothing was saved.")
    return out, key


def _tab(tab: Any) -> None:
    if tab not in labels.TABS:
        raise LibraryError("Choose one of the tabs: " + ", ".join(labels.TABS.values()) + ".")


def _read(library: Library, db, mix_id: str, text: str, leave_out: Collection[int], tab: str) -> paste.Table:
    """The lab uses a number again on another sheet, so only samples in the same tab count as repeats."""
    _tab(tab)
    already = {labels.same(r["type"], r["number"]) for r in db.execute("SELECT type, number FROM sample WHERE mix_id = ? AND tab = ?", [mix_id, tab])}
    return paste.read(text, already, set(leave_out), settings.read(library.folder)["weights_allowance_pct"])


def _shown(row, edits: List[Dict[str, Any]], allowance: float) -> Dict[str, Any]:
    out = {k: row[k] for k in ("id", *FIELDS, "cut_from")}
    found = air_voids.check(**{k: row[k] for k in WEIGHED},
                            pasted_air_voids_pct=row["air_voids_pct"], allowance_pct=allowance)
    return {**out, "label": labels.label(row["type"], row["number"]), "extra": json.loads(row["extra"]), "notes": found.notes, "edits": edits}
