"""New in version 4: which averages of several mixes may stand next to each other, and what is said about them (SPEC 5.4d, S-5).

No result is calculated here. Every average is the mix's own, from groups.py, and nothing is worked out between two mixes: no difference, no
order and no verdict. Engineers draw their own conclusions.

Averages stand next to each other only when it is known that their samples were tested in the same way:
  - The ageing of the samples and every condition of the test are equal, as for samples that share an average in one mix.
  - None of them is missing. Within one mix, results without conditions still share an average, with a note. Two mixes were often tested for
    different projects, so there a missing condition is a reason not to compare them.

One note compares a number with a limit from the settings, the same limit as within a group:

    Air voids     max(m(Va)) - min(m(Va)) > limit          m(Va) the average air voids of each mix, in percentage points
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

from .notes import listed, two

# The results of one mix that were tested in the same way: "tested" (equal when they were tested alike) and "why_not" (why its average cannot be compared, or empty).
Group = Mapping[str, Any]


def together(groups: Iterable[Group]) -> Tuple[List[List[Group]], List[Group]]:
    """The groups of different mixes that were tested in the same way, and the ones that nothing can be compared with. Both stay in the order they came."""
    found: Dict[Any, List[Group]] = {}
    alone: List[Group] = []
    for g in groups:
        if g["why_not"]:
            alone.append(g)
        else:
            found.setdefault(g["tested"], []).append(g)
    return [members for members in found.values() if len(members) > 1], [*alone, *(members[0] for members in found.values() if len(members) == 1)]


def notes(members: Sequence[Mapping[str, Any]], air_voids_limit_pct: float) -> List[str]:
    """What to know before comparing these mixes. A member is one mix: its "name", its average "air_voids" (%) or None, and "tails": whether a fitted tail
    is counted in each of its results, for the tests that have one."""
    out: List[str] = []
    unknown = [m["name"] for m in members if m["air_voids"] is None]
    if unknown:
        out.append(f"There are no air voids for {listed(unknown)}, so the program cannot tell whether the mixes had the same.")
    known = sorted((m for m in members if m["air_voids"] is not None), key=lambda m: m["air_voids"])
    if known and round(known[-1]["air_voids"] - known[0]["air_voids"], 9) > air_voids_limit_pct:       # so that exactly 0.5 is not pointed out
        low, high = known[0], known[-1]
        out.append(f"The average air voids go from {two(low['air_voids'])}% for {low['name']} to {two(high['air_voids'])}% for {high['name']}, which is more than {air_voids_limit_pct:g} percentage points apart. "
                   "Part of a difference between these mixes can come from that.")
    if len({frozenset(m["tails"]) for m in members if m["tails"]}) > 1:
        out.append("The fitted tail is not counted in the same way for these mixes, so their fracture energies do not cover the same part of the test.")
    return out
