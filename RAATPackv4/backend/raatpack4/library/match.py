"""Which sample a machine file probably tested, from the file's name (SPEC 5.3). The engineer confirms it."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from . import labels
from .catalog import USUALLY

# How the lab writes each test in Sample Type, without spaces or signs.
WRITTEN = {"ideal_ct": ("ideal",), "htidt": ("idt",), "bond": ("bond",), "beam": ("beam",), "scb": ("scb",), "cold_scb": ("scb",), "dct": ("dct",),
           "hamburg": ("ham",), "apa": ("apa",), "dynamic_modulus": ("dynamic", "ampt")}


def suggest(file_name: str, test: str, samples: List[Dict[str, Any]]) -> Optional[str]:
    """The one sample that fits, or None. It never picks between two."""
    name = re.sub(r"\.[^.]*$", "", file_name).casefold()
    fits = [s for s in samples if s["kind"] == USUALLY[test] and labels.is_aged(name) == labels.is_aged(s["type"]) and has_number(name, s["number"])]
    named = [s for s in fits if _names(s["type"], test)]
    if not named and USUALLY[test] == "compacted":                       # 115 · 3 may have been used for any uncut test
        named = [s for s in fits if not any(_names(s["type"], t) for t in WRITTEN)]
    return named[0]["id"] if len(named) == 1 else None


def has_number(name: str, number: str) -> bool:
    """The sample number stands on its own in the name: 12 is not in 112, 12A or 1.12."""
    return re.search(rf"(?<![a-z0-9])(?<!\d\.){re.escape(number.casefold())}(?![a-z0-9])(?!\.\d)", name) is not None


def _names(sample_type: str, test: str) -> bool:
    letters = re.sub(r"[^a-z]", "", sample_type.casefold())
    return any(w in letters for w in WRITTEN[test])
