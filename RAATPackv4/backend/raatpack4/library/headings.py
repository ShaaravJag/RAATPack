"""What the column headings of a machine file say, compared with what the file template takes from each column (SPEC 5.5).

It only points something out and never changes a number. Headings or units that are not known here are passed over: an unusual file is not a wrong one.
"""
from __future__ import annotations

import csv
import math
import re
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import numpy as np
import openpyxl

from ..engine.io import readers
from ..engine.io.templates import KIND_BEAM, KIND_FOUR, KIND_XY, Template

TOP = 60                                    # the headings are above this row
# What a heading is about. The first one that fits counts, so a "load line displacement" is a displacement. The columns of the first line say nothing about a reading.
ABOUT = [(None, r"\b(rate|ratio|count|peak|max|maximum|average|normali[sz]ed|cumulative|flexural modulus)\b"), ("COD", r"\bc[mt]?od\b|\bcrack\b"), ("stroke", r"\b(stroke|crosshead)\b"),
         ("displacement", r"\b(displacement|extension|lld)\b"), ("load", r"\b(load|force)\b"), ("time", r"\btime\b"), ("cycles", r"\bcycles?\b"), ("stiffness", r"\bstiffness\b"), ("modulus", r"\bmodulus\b")]
# For each column of a template: what it is read as, and the headings that fit it. A gauge across the crack is sometimes just called a displacement.
MOVED = ("the displacement", ("stroke", "displacement"))
READ_AS = {KIND_XY: {"x": MOVED, "y": ("the load", ("load",))},
           KIND_FOUR: {"time": ("the time", ("time",)), "stroke": MOVED, "load": ("the load", ("load",)), "cod": ("the COD", ("COD", "displacement"))},
           KIND_BEAM: {"cycles": ("the cycles", ("cycles",)), "stiffness": ("the flexural stiffness", ("stiffness",)), "modulus": ("the modulus", ("modulus",))}}
# How many of the calculation's own unit is one of each: mm, kN, seconds or MPa.
LENGTH = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4}
LOAD = {"kN": 1.0, "N": 0.001, "lb": 0.0044482216, "kip": 4.4482216, "kgf": 0.00980665}
TIME = {"seconds": 1.0, "minutes": 60.0, "ms": 0.001}
STRESS = {"MPa": 1.0, "GPa": 1000.0, "kPa": 0.001, "psi": 0.00689475729, "ksi": 6.89475729}
SPELLED = {"millimeters": "mm", "millimetres": "mm", "meters": "m", "metres": "m", "inch": "in", "inches": "in", "in.": "in", "lbs": "lb", "lbf": "lb", "kips": "kip", "kg": "kgf",
           "s": "seconds", "sec": "seconds", "secs": "seconds", "second": "seconds", "min": "minutes", "mins": "minutes", "minute": "minutes"}


class Heading(NamedTuple):
    text: str                               # as the file has it, without the unit
    about: Optional[str]                    # what it is about, or None when that is not known
    unit: str                               # as the file has it, or empty


def otherwise(test: str, template: Optional[Template], name: str, data: bytes) -> str:
    """Where the headings of a file say something else than its template, in words. Empty when they agree, or when the file has no headings that are known."""
    if template is None or template.kind not in READ_AS:
        return ""
    found = of_file(template, name, data)
    columns, units, places, wrong = [], [], [], []
    for channel, (read_as, fits) in READ_AS[template.kind].items():
        column = template.columns[channel]
        heading = found.get(column)
        if heading is None or heading.about is None:
            continue
        if heading.about in fits:
            if said := _other_unit(template, channel, heading):
                units.append(f"Column {column} (“{heading.text}”) {said}.")
            continue
        wrong.append(channel)
        columns.append(f"Column {column} is “{heading.text}”, but it is read as {read_as}.")
        right = [c for c, h in found.items() if h.about in fits]
        if len(right) == 1:
            places.append(f"{read_as} is in column {right[0]}")
    out = [*(["The file's own headings do not match the file template."] if columns else ["The file's own units do not match the file template."] if units else []), *columns]
    if places:
        out.append(f"By its headings, {' and '.join(places)}.")
    if test == "htidt" and wrong == ["x"] and not units:
        out.append("The strength comes from the load alone, so only the curve is wrong.")
    return " ".join([*out, *units])


def of_file(template: Template, name: str, data: bytes) -> Dict[int, Heading]:
    """The headings above the readings, by column. A row counts as headings when at least two of its cells are known; the last such row is the one nearest to the readings."""
    rows = _top(template, name, data)
    for i in range(len(rows) - 1, -1, -1):
        found = {c: _heading(v, rows[i + 1][c - 1] if i + 1 < len(rows) and c <= len(rows[i + 1]) else None) for c, v in enumerate(rows[i], 1) if isinstance(v, str) and v.strip()}
        if len({h.about for h in found.values() if h.about}) >= 2:
            return found
    return {}


def _top(template: Template, name: str, data: bytes) -> List[List[Any]]:
    """The first rows of the sheet that the template reads, split into columns as the locked reader does."""
    if Path(name).suffix.lower() in (".xlsx", ".xlsm"):
        book = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
        try:
            sheet = book.worksheets[max(0, min(template.sheet - 1, len(book.worksheets) - 1))]
            return [list(r) for r in sheet.iter_rows(max_row=TOP, values_only=True)]
        finally:
            book.close()
    return [row for _, row in zip(range(TOP), csv.reader(StringIO(data.decode("utf-8", "replace")), delimiter=template.delimiter or ","))]


def _heading(cell: str, below: Any) -> Heading:
    """A heading has its unit in brackets, or in the cell under it."""
    text = " ".join(cell.split())
    inside = re.search(r"^(.*?)\s*[(\[]([^()\[\]]*)[)\]]\s*$", text)
    unit = inside[2] if inside else below.strip().strip("()[]") if isinstance(below, str) else ""
    text = inside[1] if inside else text
    words = text.replace("_", " ").casefold()
    return Heading(text, next((about for about, pattern in ABOUT if re.search(pattern, words)), None), unit.strip())


def _other_unit(template: Template, channel: str, heading: Heading) -> str:
    """The unit in the file and the one its numbers are taken to be in, when those differ. The second is found with the locked reader's own conversion."""
    known, read = _conversion(template, channel)
    if not known:
        return ""
    names = {k.casefold(): k for k in known}
    said = heading.unit.casefold()
    unit = names.get(SPELLED.get(said, said).casefold())
    if unit is None or math.isclose(known[unit], read, rel_tol=1e-6):
        return ""
    return f"is in {unit}, but it is read as {next(k for k, size in known.items() if math.isclose(size, read, rel_tol=1e-6))}"


def _conversion(template: Template, channel: str) -> Tuple[Dict[str, float], float]:
    """The units a column can have, and how many mm, kN, seconds or MPa the calculation makes of a 1 in it."""
    one, units = np.ones(1), template.units
    if template.kind == KIND_BEAM:
        return ({}, 1.0) if channel == "cycles" else (STRESS, 1.0)                              # it is never converted
    if channel == "time":
        return TIME, float(readers.convert_time(one, units.get("time", "sec"), units.get("cod", "mm"))[0])
    if channel in ("y", "load"):
        return LOAD, float(readers.convert_load(one, units.get(channel, "kN"))[0])
    return LENGTH, float(readers.convert_length(one, units.get(channel, "mm"))[0])
