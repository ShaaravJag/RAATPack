"""New in version 4: averages over several samples, kept apart by how they were tested (SPEC S-1, S-5, S-6 and S-8).

    Average              m   = sum(x) / n
    Standard deviation   s   = sqrt(sum((x - m)^2) / (n - 1))
    COV (%)              COV = 100 * s / m

These are Excel's AVERAGE and STDEV, as in version 2's report templates, and come from the same locked function as every other average
(C-6). A blank is left out. If any rut reads "Max rut", so does the average, as in version 2.

What is new is only which results share an average:
  - Results share one when they were tested in the same way. Different temperatures, or aged and unaged samples, never do.
  - In a wheel test, each wheel is one result, and the average is over every wheel of every file. Version 2 averaged only within one file.
    average() is the one place to change if the lab would rather average each file first.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

from ..engine.run import column_statistics

# A result to be averaged: "tested" (equal for results that may share an average), "run" (its file), "values" (by column), "air_voids" (of its file) and "left_out".
Row = Mapping[str, Any]


def together(rows: Iterable[Row]) -> List[List[Row]]:
    """The results that were tested in the same way, in the order they came."""
    groups: Dict[Any, List[Row]] = {}
    for row in rows:
        groups.setdefault(row["tested"], []).append(row)
    return list(groups.values())


def average(rows: Iterable[Row], column: str) -> Dict[str, Any]:
    """One column of a group. Every result that is not left out counts once."""
    return _statistics([r["values"].get(column) for r in rows if not r["left_out"]])


def average_air_voids(rows: Iterable[Row]) -> Dict[str, Any]:
    """The air voids of a group. They belong to a file, not to a wheel, so each file with a result in the average counts once."""
    return _statistics(list({r["run"]: r["air_voids"] for r in rows if not r["left_out"]}.values()))


def _statistics(values: List[Any]) -> Dict[str, Any]:
    mean, sd, cov = column_statistics(values)
    return {"average": mean, "sd": sd, "cov": cov, "n": sum(v is not None for v in values)}
