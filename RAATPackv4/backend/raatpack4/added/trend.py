"""New in version 4: a straight line through the results of one group against air voids (SPEC 5.6).

    Line     y = a + b * Va                     Va in %, y one result
    Slope    b  = sum((Va - m(Va)) * (y - m(y))) / sum((Va - m(Va))^2)
    Start    a  = m(y) - b * m(Va)
    Fit      R2 = sum((Va - m(Va)) * (y - m(y)))^2 / (sum((Va - m(Va))^2) * sum((y - m(y))^2))

m() is the average. These are ordinary least squares, and the same as Excel's SLOPE, INTERCEPT and RSQ, so any line can be checked in a sheet
(Microsoft, "LINEST function", support.microsoft.com). R2 says how close the points are to the line. It does not say that air voids are the cause.

When there is a line:
  - One mix, one test and one group that was tested in the same way. Results that are left out, failed or blank do not count, as in the average.
  - At least three samples with different air voids. A line always goes through the averages of two, so it would say nothing.
  - At least SMALLEST_RANGE between the lowest and the highest. Samples made to one target, such as 7.0 +/- 0.5 %, are up to that far apart by chance.
  - No "Max rut". A line through only the better wheels would mislead, as their average would (SPEC S-8).

The line stops at the lowest and highest air voids that were tested. In a wheel test each wheel is one point, at the air voids of its file, because
every wheel counts once (S-6) and which sample was under which wheel is not recorded (M-4).
"""
from __future__ import annotations

from math import fsum
from typing import Any, Dict, List, Mapping, Sequence

from ..engine.equations.hamburg import MAX_RUT
from ..engine.run import column_statistics

FEWEST = 3                                  # samples with different air voids
SMALLEST_RANGE = 1.0                        # percentage points
STEP = 0.1                                  # between the places where the line can be read, because the lab writes air voids with one decimal


def of_group(rows: Sequence[Mapping[str, Any]], column: str, *, averaged: bool = True) -> Dict[str, Any]:
    """The line of one result of a group, or `why_not`: the reason that there is none.

    A row is one result: "run" of its file, "wheel", "values", "air_voids" (%), "missing" (the samples without air voids) and "left_out".
    """
    if not averaged:
        return {"why_not": "These files have aged and unaged samples, and which one was under which wheel is not recorded."}
    counted = [r for r in rows if not r["left_out"] and r["values"].get(column) is not None]
    if any(r["values"][column] == MAX_RUT for r in counted):
        return {"why_not": f"At least one wheel reads “{MAX_RUT}”, which is not a number. A line through only the better wheels would mislead."}
    used = [r for r in counted if r["air_voids"] is not None and not r["missing"]]
    different = sorted({round(r["air_voids"], 9) for r in used})
    if len(different) < FEWEST:
        return {"why_not": f"A line needs at least {FEWEST} samples with different air voids, and here there {'is' if len(different) == 1 else 'are'} {len(different) or 'none'}."}
    lowest, highest = different[0], different[-1]
    if round(highest - lowest, 9) < SMALLEST_RANGE:
        return {"why_not": f"A line needs air voids that are at least {SMALLEST_RANGE:g} percentage point apart, and here they only go from {lowest:.4g}% to {highest:.4g}%."}
    line = fit([r["air_voids"] for r in used], [r["values"][column] for r in used])
    places = [lowest, *(v for i in range(1, int((highest - lowest) / STEP) + 2) if lowest < (v := round((int(lowest / STEP) + i) * STEP, 1)) < highest), highest]
    return {"why_not": "", **line, "lowest": lowest, "highest": highest, "samples": len(different), "without_air_voids": len(counted) - len(used),
            "points": [{"run": r["run"], "wheel": r["wheel"], "air_voids": r["air_voids"], "value": r["values"][column]} for r in used],
            "line": {"x": places, "y": [line["intercept"] + line["slope"] * v for v in places]}}


def fit(x: List[float], y: List[float]) -> Dict[str, Any]:
    """Least squares. R2 is blank when every y is the same, as in Excel, where RSQ gives #DIV/0!."""
    mean_x, mean_y = column_statistics(x)[0], column_statistics(y)[0]
    dx, dy = [v - mean_x for v in x], [v - mean_y for v in y]
    sxx, sxy, syy = fsum(a * a for a in dx), fsum(a * b for a, b in zip(dx, dy)), fsum(b * b for b in dy)
    slope = sxy / sxx
    return {"slope": slope, "intercept": mean_y - slope * mean_x, "r2": sxy * sxy / (sxx * syy) if len(set(y)) > 1 else None}
