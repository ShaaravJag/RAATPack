"""Finding a mix by its details, and a sample by its number, in every saved mix (SPEC 5.1, S-7)."""
from __future__ import annotations

import re
from typing import Any, Dict, List

from . import catalog, examples, labels
from .store import Library

DETAILS = ("name", "project", "client", "mix_type", "binder")
MOST = 50                                   # samples in one answer


def mixes(library: Library) -> List[Dict[str, Any]]:
    """Every mix, the most recently changed first, with the names of the tests that were run on it."""
    with library.open() as db:
        run = {(r["mix_id"], r["test"]) for r in db.execute("SELECT DISTINCT mix_id, test FROM test_run WHERE removed_at IS NULL")}
    example = examples.about(library)
    return [{**m, "example": example.get(m["id"], ""), "tests": [catalog.short(t) for t in (*catalog.READY, catalog.DYNAMIC) if (m["id"], t) in run]} for m in library.mixes()]


def search(library: Library, text: str) -> Dict[str, Any]:
    """The mixes whose details have every word, and the samples whose number or name this is, or starts with it.

    A sample is found by its number ("12"), or by its type and number together ("SCB/DCT 12", "115 · 12"). Exact matches come first. `more` is how many are not listed.
    """
    words, wanted = text.casefold().split(), _plain(text)
    if not wanted:
        return {"mixes": [], "samples": [], "more": 0}
    every, example = library.mixes(), examples.about(library)
    order = {m["id"]: i for i, m in enumerate(every)}
    with library.open() as db:
        found = [(rank, dict(s)) for s in db.execute("SELECT id, mix_id, position, tab, kind, type, number, air_voids_pct FROM sample") if (rank := _rank(s["type"], s["number"], wanted)) is not None]
    found.sort(key=lambda f: (f[0], order[f[1]["mix_id"]], f[1]["position"]))
    return {"mixes": [m["id"] for m in every if all(w in " ".join(m[d] for d in DETAILS).casefold() for w in words)],
            "samples": [{"id": s["id"], "mix_id": s["mix_id"], "mix": every[order[s["mix_id"]]]["name"], "example": example.get(s["mix_id"], ""), "label": labels.label(s["type"], s["number"]), "tab": labels.TABS[s["tab"]], "kind": s["kind"],
                         "air_voids_pct": s["air_voids_pct"]} for _, s in found[:MOST]],
            "more": max(0, len(found) - MOST)}


def _plain(text: str) -> str:
    return re.sub(r"[\s·#|]", "", text).casefold()


def _rank(sample_type: str, number: str, wanted: str) -> int | None:
    """0 for exactly this number or name, 1 for one that starts with it, and nothing for any other."""
    names = (_plain(number), _plain(sample_type + number))
    return 0 if wanted in names else 1 if any(n.startswith(wanted) for n in names) else None
