"""How samples are named. The lab reuses numbers, so a sample is its type and number together, within one tab (SPEC M-1)."""
from __future__ import annotations

import re

# One tab for each compaction sheet in the lab's workbook. A sample belongs to the tab it was put in (lab, 2026-12-23).
TABS = {"62": "62 mm", "115": "115 mm", "170": "170 mm", "beams": "Beams"}
NOT_CUT = {"ideal-ct", "idealct", "ideal", "ht-idt", "htidt", "apa"}      # tests on samples that are not cut


def label(sample_type: str, number: str) -> str:
    return f"{sample_type} · {number}"


def same(sample_type: str, number: str = "") -> str:
    """Two samples are the same one if this is equal: spaces and capitals do not matter."""
    return "|".join(re.sub(r"\s+", "", part).casefold() for part in (sample_type, number))


def is_aged(sample_type: str) -> bool:
    return "ltoa" in sample_type.casefold()


def suggest_kind(sample_type: str) -> str:
    """"compacted" for a height such as 115, for a beam as it was compacted, or for a test on uncut samples. Otherwise "cut". The engineer confirms it."""
    name = re.sub(r"\bltoa\b", "", sample_type.casefold()).strip()
    height = re.fullmatch(r"\d+(\.\d+)?\s*(mm)?", name)
    return "compacted" if height or name in ("beam", "beams") or name.replace(" ", "-") in NOT_CUT else "cut"
