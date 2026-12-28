"""The lab's own file templates: copied from a built-in one, corrected, tried on a file, and shared as version 2 workbooks.

A built-in template is never changed. A result keeps the whole template it was calculated with, so changing or
removing one here never touches a saved result.
"""
from __future__ import annotations

import csv
import io
import re
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, List, Mapping, Tuple

import openpyxl

from ..engine import run as engine
from ..engine.equations._base import clean
from ..engine.io import dat
from ..engine.io.templates import (KIND_BEAM, KIND_FOUR, KIND_XY, ChannelTransform, Template, TemplateLibrary, parse_template_workbook,
                                   write_template_workbook)
from ..engine.modules import registry
from . import files
from .errors import LibraryError, NotFound

# What each kind reads. The corrections are named after the readings they really change: on a four-channel template, version 2
# applies its Time, Stroke, COD and Load rows to COD, Load, Time and Stroke (decision D-5).
KINDS: Dict[str, Dict[str, Any]] = {
    KIND_XY: {"name": "Displacement and load", "tests": "IDEAL-CT, SCB, HT-IDT and Bond Strength", "read_as": "ideal_ct",
              "columns": {"x": "Displacement", "y": "Load"}, "corrections": {"x": "Displacement", "y": "Load"},
              "units": {"x": ["mm", "m", "Inches"], "y": ["kN", "N", "lb", "kip"]}},
    KIND_FOUR: {"name": "Time, stroke, load and COD", "tests": "Cold SCB and DCT", "read_as": "cold_scb",
                "columns": {"time": "Time", "stroke": "Stroke", "load": "Load", "cod": "COD gauge"},
                "corrections": {"row18": "Time", "row21": "Stroke", "row15": "Load", "row12": "COD gauge"},
                "units": {"time": ["sec"], "stroke": ["mm", "m", "in"], "load": ["kN", "N", "lb", "kip"], "cod": ["mm", "m", "in"]}},
    KIND_BEAM: {"name": "Cycles, stiffness and modulus", "tests": "Beam Fatigue", "read_as": "beam",
                "columns": {"cycles": "Cycles", "stiffness": "Flexural stiffness", "modulus": "Elastic modulus"}, "corrections": {},
                "units": {"stiffness": ["MPa"], "modulus": ["MPa"]}},
}
FIRST_ROW = {KIND_XY: "displacement", KIND_FOUR: "time", KIND_BEAM: "cycles"}
ROWS_SHOWN, COLUMNS_SHOWN = 30, 12


def save(templates: TemplateLibrary, values: Mapping[str, Any]) -> Template:
    """Save a new template, or change one of the lab's own when its id is given."""
    t = _checked(values)
    old = next((o for o in templates.list() if o.id == values.get("id") and not o.builtin), None)
    if any(_same(o.name) == _same(t.name) for o in templates.list() if o is not old):
        raise LibraryError(f"There is already a template called {t.name}. Choose another name.")
    t.id, t.source = (old.id, old.source) if old else (_new_id(), "")
    return templates.save(t)


def remove(templates: TemplateLibrary, template_id: str) -> None:
    if get(templates, template_id).builtin:
        raise LibraryError("A built-in template cannot be removed.")
    templates.delete(template_id)


def get(templates: TemplateLibrary, template_id: str) -> Template:
    try:
        return templates.get(template_id)
    except KeyError:
        raise NotFound("This file template is not on this computer.") from None


def workbook(templates: TemplateLibrary, template_id: str) -> Tuple[str, bytes]:
    """The template as a version 2 workbook."""
    t = get(templates, template_id)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "template.xlsx"
        write_template_workbook(t, path)
        return f"{t.name}.xlsx", path.read_bytes()


def bring_in(templates: TemplateLibrary, file_name: str, data: bytes) -> Template:
    """Add a version 2 template workbook."""
    name = files.plain_name(file_name)
    not_one = LibraryError(f"{name} is not a file template. A template workbook starts with Displacement, Time Start or Cycles in its first cell.")
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / "template.xlsx"
        path.write_bytes(data)
        try:
            book = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            labels = [str(row[0]).strip().lower() for row in book.worksheets[0].iter_rows(max_row=40, values_only=True) if row and row[0] is not None]
            t = parse_template_workbook(path, name=re.sub(r"\.xlsx$", "", name, flags=re.I))
        except Exception:
            raise not_one from None
    if len(labels) < 12 or not labels[0].startswith(FIRST_ROW[t.kind]):
        raise not_one
    taken, plain, n = {_same(o.name) for o in templates.list()}, t.name, 1
    while _same(t.name) in taken:
        n += 1
        t.name = f"{plain} ({n})"
    t = _checked(t.to_dict())
    t.id, t.source = _new_id(), name
    return templates.save(t)


def try_on(values: Mapping[str, Any], file_name: str, data: bytes) -> Dict[str, Any]:
    """The first rows of a file as they are, and what this template reads from it. Nothing is saved."""
    t, name = _checked({"name": "Preview", **values}), files.plain_name(file_name)
    m = registry.get(KINDS[t.kind]["read_as"])
    out: Dict[str, Any] = {"sheets": [], "rows": [], "problem": "", "readings": 0, "columns": [], "x": [], "y": [], "x_label": m.x_label, "y_label": m.y_label}
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / re.sub(r'[<>:"|?*]', "_", name)
        path.write_bytes(data)
        if dat.is_dat(path):
            raise LibraryError("A .dat file has one fixed layout for each test, so it needs no template.")
        r = engine.run_file(m.id, path, t)
        try:
            out["sheets"], out["rows"] = _first_rows(data, path.suffix.lower(), t)
        except Exception:
            pass                            # the reader's own message below says what is wrong with the file
    if r.data is None or not len(engine.main_curve(r)[0]):
        return {**out, "problem": r.error or "No readings were found."}
    x, y = engine.main_curve(r)
    # As the calculation gets them: corrected, and in mm, kN, seconds or MPa.
    readings = {label: getattr(r.data, key) for key, label in KINDS[t.kind]["columns"].items()}
    return {**out, "readings": len(x), "x": clean(x), "y": clean(y),
            "columns": [{"name": label, "first": clean(v[0]), "smallest": clean(v.min()), "largest": clean(v.max())} for label, v in readings.items()]}


def _first_rows(data: bytes, ending: str, t: Template) -> Tuple[List[str], List[List[str]]]:
    if ending in (".xlsx", ".xlsm"):
        book = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        sheet = book.worksheets[max(0, min(t.sheet - 1, len(book.worksheets) - 1))]
        rows = sheet.iter_rows(max_row=ROWS_SHOWN, max_col=COLUMNS_SHOWN, values_only=True)
        return [s.title for s in book.worksheets], [["" if v is None else str(v) for v in row] for row in rows]
    rows = csv.reader(io.StringIO(data.decode("utf-8", errors="replace")), delimiter=t.delimiter)
    return [], [row[:COLUMNS_SHOWN] for row, _ in zip(rows, range(ROWS_SHOWN))]


def _checked(values: Mapping[str, Any]) -> Template:
    name, kind = " ".join(str(values.get("name") or "").split()), values.get("kind")
    if not name:
        raise LibraryError("Give the template a name.")
    if kind not in KINDS:
        raise LibraryError("This is not a kind of template the program knows.")
    about = KINDS[kind]

    def whole(value: Any, what: str) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value < 1 or value != int(value):
            raise LibraryError(f"{what} should be a whole number, 1 or more.")
        return int(value)

    given = values.get("columns") or {}
    columns = {key: whole(given.get(key), f"The {label} column") for key, label in about["columns"].items()}
    start = whole(values.get("data_start"), "The row where the readings start")
    end = None if values.get("data_end") is None else whole(values["data_end"], "The last row")
    if end is not None and end < start:
        raise LibraryError("The last row comes before the row where the readings start.")
    delimiter = values.get("delimiter") or ","
    if len(delimiter) != 1:
        raise LibraryError("The character between columns should be a single character.")
    corrections = {}
    for key in about["corrections"]:
        flags = (values.get("transforms") or {}).get(key) or {}
        corrections[key] = ChannelTransform(*(int(bool(flags.get(f))) for f in ("offset_start", "negative", "offset_end")))
    units = {key: str((values.get("units") or {}).get(key) or allowed[0]) for key, allowed in about["units"].items()}
    return Template("", name, kind, columns, start, end, delimiter, whole(values.get("sheet"), "The sheet"), corrections, units)


def _new_id() -> str:
    return f"own_{uuid.uuid4().hex[:12]}"


def _same(name: str) -> str:
    return " ".join(name.casefold().split())
