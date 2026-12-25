"""New in version 4: the notes beside an average (SPEC 5.5). They point something out for the engineer to judge.

A note never says whether a result is good enough, and never changes a number. Two of them compare a number with a limit from the settings:

    Scatter       |COV| > limit                 COV = 100 * s / m of a result, as in groups.py. Version 3 pointed it out above 15 %.
    Air voids     |Va - m(Va)| > limit          Va of a file, and m(Va) the average of its group, in percentage points

Results that are left out of the average are not looked at.

One is about a single wheel of a Hamburg test that stopped early (D-2), and is also shown with the file itself:

    Too low       rut < measured                the rut that version 2's fitted curve gives at 20,000 passes, and the deepest one the machine measured, in mm
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from ..engine.equations.hamburg import MAX_RUT, MAX_RUT_AT_PASSES
from .air_voids import as_excel_shows

NO_AVERAGE = "There is no average, because these files have aged and unaged samples, and which one was under which wheel is not recorded."
MOST_NAMES = 6


def wide_scatter(statistics: Mapping[str, Mapping[str, Any]], limit_pct: float) -> List[str]:
    """The columns whose COV is above the limit. The COV of a negative result, such as a slope, is negative, so its size is what counts."""
    return [key for key, s in statistics.items() if s["cov"] is not None and round(abs(s["cov"]), 9) > limit_pct]


def apart(air_voids_pct: Optional[float], average_pct: Optional[float], limit_pct: float) -> Optional[float]:
    """How far the air voids are above (+) or below (-) the average of the group, when that is more than the limit."""
    if air_voids_pct is None or average_pct is None:
        return None
    difference = round(air_voids_pct - average_pct, 9)          # so that a difference of exactly 0.5 is not pointed out
    return difference if abs(difference) > limit_pct else None


def below_measured(wheel: Mapping[str, Any]) -> bool:
    """Whether an estimated rut is lower than one that was already measured. A rut cannot get shallower, but the fitted curve can turn back after the last reading.
    The rut of a whole test is read from the same curve where there are readings, so it is not looked at."""
    rut = wheel.get("max_rut_mm")
    return bool(wheel.get("estimated")) and isinstance(rut, (int, float)) and rut < wheel["measured_rut_mm"]


def too_low(wheels: Mapping[str, Mapping[str, Any]]) -> str:
    """Which wheels of a file have such a rut, with both numbers. Empty when none has."""
    said = []
    for side, w in wheels.items():
        if below_measured(w):
            estimate, measured = _apart(w["max_rut_mm"], w["measured_rut_mm"])
            said.append(f"The rut of the {side} wheel at {MAX_RUT_AT_PASSES:,.0f} passes is estimated at {estimate} mm, but {measured} mm was already measured by pass {w['last_pass']:,.0f}.")
    return " ".join([*said, f"A rut cannot get shallower, so {'this estimate is' if len(said) == 1 else 'these estimates are'} too low."]) if said else ""


def of_group(rows: Sequence[Mapping[str, Any]], *, averaged: bool, conditions_entered: bool, ageing_known: bool, columns: Iterable[Mapping[str, Any]],
             statistics: Mapping[str, Mapping[str, Any]], average_air_voids_pct: Optional[float], cov_limit_pct: float, air_voids_limit_pct: float) -> List[str]:
    """What to know about a group before using its average.

    A row is one result: "name" and "run" of its file, "values", "air_voids", "missing" (the samples without air voids), "left_out",
    "failed", "estimated", "below_measured", "needs_pick", "no_tail" and "tail" (whether a fitted tail is counted).
    """
    out: List[str] = []
    missing = list(dict.fromkeys(name for r in rows if not r["left_out"] for name in r["missing"]))
    if not averaged:
        return [NO_AVERAGE, *_missing(missing)]
    counted = [r for r in rows if not r["left_out"]]

    def some(which: str, one: str, more: str) -> None:
        n = sum(bool(r[which]) for r in counted)
        if n:
            out.append(one if n == 1 else more.format(n))
    if len(counted) > 1 and not conditions_entered:
        out.append("No conditions were entered for these results, so the program cannot tell whether they were all tested in the same way.")
    if len(counted) > 1 and not ageing_known:
        out.append("No sample was chosen for these files, so the program cannot tell whether any of the samples were aged.")
    some("failed", "One file could not be calculated, so it is not in the average.", "{} files could not be calculated, so they are not in the average.")
    if any(v == MAX_RUT for r in counted for v in r["values"].values()):
        out.append("The average reads “Max rut” because at least one wheel does. It is never taken over only the better wheels.")
    some("estimated", "One of these ruts is estimated beyond the end of its test.", "{} of these ruts are estimated beyond the end of their tests.")
    some("below_measured", "One estimated rut is lower than the rut that was already measured, so it is too low.",
         "{} estimated ruts are lower than the ruts that were already measured, so they are too low.")
    some("needs_pick", "One of these results is only an estimate until a point is chosen on its curve.", "{} of these results are only estimates until a point is chosen on their curves.")
    some("no_tail", "No tail could be fitted for one of these samples, so its fracture energy is without one.", "No tail could be fitted for {} of these samples, so their fracture energies are without one.")
    if len({r["tail"] for r in counted if not r["failed"]}) > 1:
        out.append("The fitted tail is counted for some of these samples and not for others, so their fracture energies do not cover the same part of the test.")
    out += _missing(missing)
    far: Dict[str, str] = {r["run"]: f"{r['name']} ({_two(r['air_voids'])}%)" for r in counted if apart(r["air_voids"], average_air_voids_pct, air_voids_limit_pct) is not None}
    if far:
        out.append(f"The air voids of {_listed(list(far.values()))} are more than {air_voids_limit_pct:g} percentage points from the group's average of {_two(average_air_voids_pct)}%.")
    wide = wide_scatter(statistics, cov_limit_pct)
    if wide:
        each = [f"{c['label']}: {_above(abs(statistics[c['key']]['cov']), cov_limit_pct)}%" for c in columns if c["key"] in wide]
        rest = f"; and {len(each) - MOST_NAMES + 1} more, marked in the table" if len(each) > MOST_NAMES else ""
        out.append(f"The scatter (COV) is above {cov_limit_pct:g}% for {'; '.join(each[:MOST_NAMES - 1] if rest else each)}{rest}.")
    return out


def _missing(names: List[str]) -> List[str]:
    return [f"Air voids are missing for {_listed(names)}."] if names else []


def _listed(names: List[str]) -> str:
    if len(names) > MOST_NAMES:
        names = [*names[:MOST_NAMES - 1], f"{len(names) - MOST_NAMES + 1} more"]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _two(pct: float) -> str:
    """Two decimals as Excel shows them, without zeros at the end: 7.1, 6.48."""
    return f"{as_excel_shows(pct, 2):g}"


def _apart(a: float, b: float) -> List[str]:
    """Two decimals, or as many as it takes to see that the two are not the same."""
    return next((both for d in range(2, 10) if (both := [f"{a:.{d}f}", f"{b:.{d}f}"])[0] != both[1]), [repr(a), repr(b)])


def _above(value: float, limit: float) -> str:
    """One decimal, or as many as it takes to see that the value is above the limit."""
    return next((f"{v:.{d}f}" for d in range(1, 10) if (v := as_excel_shows(value, d)) > limit), f"{value:g}")
