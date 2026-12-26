"""Which calculation decisions lie behind a result, for its audit page (SPEC A-5, D-3).

Each one has an entry under the same number in docs/calculation-decisions.md, and a test holds the two lists together. Only decisions that this
result really depends on are named, so a list on an audit page is never the same for everyone.
"""
from __future__ import annotations

from typing import Any, Collection, Dict, List, Mapping, Optional

import numpy as np

from ..engine.equations.dynamic_modulus import target_temp_f
from ..engine.equations.hamburg import MAX_RUT, RUT_LIMIT_MM
from ..engine.io import dat
from ..engine.io.templates import KIND_FOUR, KIND_XY
from ..engine.run import Run
from ..library import catalog

SAID = {
    "F-1": f'A Hamburg rut that is not between 0 and {RUT_LIMIT_MM:.0f} mm reads "{MAX_RUT}", as version 2\'s code has it. Version 3 printed the number.',
    "F-2": "A target temperature that ends in half a degree Fahrenheit is rounded away from zero, as in version 2. Version 3 rounded some of them down.",
    "F-3": "The peak load was reached more than once. The time at peak is that of the last one, as in version 2. Version 3 gave the first one.",
    "F-4": "A .dat file is read with the columns, signs and units that version 2 had for it, not with a file template. This has not been tested on a real .dat file.",
    "F-6": "A specimen without a file at one of the temperatures is left out of that average, as in version 2. Version 3 could average it at the wrong temperature.",
    "F-8": "With one specimen there is no standard deviation or COV, so both are blank. Version 2 prints 0.",
    "D-1": f'The limit of {RUT_LIMIT_MM:.0f} mm for the right wheel is checked on the left wheel, as in version 2. So the right wheel can show a number above the limit, and it reads "{MAX_RUT}" whenever the left wheel does.',
    "D-2": "The rut at 20,000 passes comes from a curve fitted to all the readings, and not from one reading, also when the test stopped earlier. This is as in version 2.",
    "D-3": "The last two readings of each wheel are not used, as in version 2.",
    "D-4": "The exponent of the fitted tail can be -2 or lower. Fixed at -2, the fracture energy would be about 3 to 10% different.",
    "D-5": "Version 2 mixes up the names of the correction rows in this kind of file template. The corrections are applied as version 2 applies them, and named here after the readings they really change.",
    "D-6": "The inflection point is looked for on the whole curve, and choosing it by hand does not fit the curve again. This is as in version 2.",
    "D-8": "The activation energy is held at 200,000 by the limits of the fit, as in version 2.",
    "D-9": f'Only the right wheel reads "{MAX_RUT}", and the average reads the same. Version 2 averages the letters of these words and prints a number without a meaning.',
    "D-10": "The time in this file template is in minutes and is not turned into seconds, as in version 2.",
    "N-2": "This fit is solved in small steps, and MATLAB and Python stop at slightly different points. On the lab's sample files, the difference from version 2's reports is up to 0.03%.",
    "N-3": "The slope or inflection point could not be found automatically, so this is an estimate that nobody has confirmed. Version 2 stopped and asked for a point.",
    "N-5": "Version 2 does not know this spelling of inches and would read the numbers as millimeters. Version 4 turns them into millimeters.",
    "N-8": "Witczak's prediction uses the temperature that is chosen for shifting, as in version 2. In version 3 it could be an earlier choice.",
    "N-9": "The rut comes from the columns with the average depth in the machine's file, as in version 2. The program does not check them against the depth columns beside them.",
}
# These change no number that a report prints, so no result is said to depend on them.
NO_NUMBER = {
    "BASE": "the starting point", "F-5": "a warning", "F-7": "the chart on the screen", "D-7": "a warning", "D-11": "the SCB strength, which is only on the screen", "N-1": "one sample of an old report",
    "N-4": "the order of the rows", "N-6": "a mark on the chart", "N-7": "a warning", "N-10": "how a report looks",
}


def of_run(r: Mapping[str, Any], run: Optional[Run]) -> List[str]:
    """The decisions behind the result of one machine file."""
    test, inputs, values, found = r["test"], r["inputs"], r["values"], set()
    if dat.is_dat(r["file_name"]):
        found.add("F-4")
    found |= _of_template(inputs["template"])
    if values.get("needs_pick"):
        found.add("N-3")
    if test == "scb" and values:
        found.add("D-6")
    if test == "beam" and values:
        found.add("N-2")
    if test == "cold_scb" and values:
        if values["tail_success"] and inputs["tail"]:
            found.add("D-4")
        if run is not None and np.count_nonzero(run.data.load == run.data.load.max()) > 1:
            found.add("F-3")
    if test == "hamburg" and values:
        found |= _of_wheels(*(values[side] for side in catalog.WHEELS[test]))
    return _in_order(found)


def _of_wheels(left: Mapping[str, Any], right: Mapping[str, Any]) -> Collection[str]:
    found = {"D-3", "N-9"}
    if not (left["manual"] and right["manual"]):                # after a slope is chosen by hand, the rut is the deepest one measured
        found.add("D-2")
    if MAX_RUT in (left["max_rut_mm"], right["max_rut_mm"]):
        found.add("F-1")
    if (0 < right["calculated_rut_mm"] < RUT_LIMIT_MM) != (right["max_rut_mm"] != MAX_RUT):
        found.add("D-1")
    if right["max_rut_mm"] == MAX_RUT != left["max_rut_mm"]:
        found.add("D-9")
    return found


def _of_template(t: Optional[Mapping[str, Any]]) -> Collection[str]:
    if not t:
        return set()
    found, known = set(), {KIND_XY: "Inches", KIND_FOUR: "in"}.get(t["kind"])         # the one spelling of inches version 2 knows
    if known and any(u.strip().casefold() in ("in", "inch", "inches") and u.strip() != known for u in t["units"].values()):
        found.add("N-5")
    if t["kind"] == KIND_FOUR:
        if any(any(c.values()) for c in t["transforms"].values()):
            found.add("D-5")
        if t["units"].get("time", "").strip().casefold().startswith("min"):
            found.add("D-10")
    return found


def of_dm(one: Mapping[str, Any], curves: Collection[str]) -> List[str]:
    """The decisions behind a Dynamic Modulus test and these of its master curves."""
    inputs, table, found = one["inputs"], one["values"]["table"], set()
    used = [f for f in inputs["files"] if f["specimen"]]
    if any(round(f["temp_c"] * 9 / 5 + 32) != target_temp_f(f["temp_c"]) for f in used):
        found.add("F-2")
    if len(used) < len({f["specimen"] for f in used}) * len({f["temp_c"] for f in used}):
        found.add("F-6")
    if table and any(row["E_psi"] is not None and row["stdev_E"] is None for row in table["average"]):
        found.add("F-8")
    if curves:
        found.add("N-2")
    if {"ea", "hirsch_ea"} & set(curves):
        found.add("D-8")
    if "witczak" in curves and inputs["temp_source"] == "chamber":
        found.add("N-8")
    return _in_order(found)


def _in_order(found: Collection[str]) -> List[str]:
    return [k for k in SAID if k in found]


def lines(applied: Mapping[str, List[str]]) -> Dict[str, str]:
    """Every decision that was named, once, in the order of the log."""
    return {k: SAID[k] for k in _in_order(applied)}
