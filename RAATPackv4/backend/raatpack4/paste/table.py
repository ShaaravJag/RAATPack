"""Reads the lab's air void table as it comes from Excel (SPEC section 6).

Nothing is guessed. Every pasted row comes back with how it was read, or why it was left out, or
what is wrong with it. A row with a problem cannot be saved until it is put right or left out.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Collection, Dict, List, Optional, Tuple

from ..added import air_voids
from ..library import labels

# field, heading in the lab's table, and whether a pasted heading fits it (given its words)
Fits = Callable[[set], bool]
COLUMNS: List[Tuple[str, str, Fits]] = [
    ("type", "Sample Type", lambda w: "type" in w),
    ("number", "Sample ID", lambda w: bool(w & {"id", "no", "number", "#", "sample"}) and "type" not in w),
    ("dry_g", "Wt in Air", lambda w: bool(w & {"air", "dry"}) and not w & {"voids", "void", "water"}),
    ("in_water_g", "Wt in Water", lambda w: "water" in w and not w & {"ssd", "surface", "temp", "temperature"}),
    ("surface_dry_g", "SSD Water", lambda w: bool(w & {"ssd", "surface"})),
    ("water_temp_c", "Water Temp", lambda w: bool(w & {"temp", "temperature"})),
    ("k", "Correction (k) Factor", lambda w: bool(w & {"k", "correction", "factor"})),
    ("gmb", "Specific Gravity (bulk, Gmb)", lambda w: bool(w & {"gravity", "gmb", "bulk"})),
    ("gmm", "Specific Gravity (maximum, Gmm)", lambda w: bool(w & {"gravity", "gmm", "max", "maximum"})),
    ("air_voids_pct", "Air Voids", lambda w: bool(w & {"voids", "void", "va"})),
]
NUMBERS = [name for name, _, _ in COLUMNS[2:]]
HEADING = {name: heading for name, heading, _ in COLUMNS}
WEIGHTS = ("dry_g", "in_water_g", "surface_dry_g")

HEADING_WORDS = set("""sample type id no number # wt weight in air water ssd surface dry grams gram g temp temperature c °c
    f °f deg correction k factor bulk specific gravity gmb gmm max maximum theoretical voids void va % vma vfa effective
    asphalt percent height mm of the and""".split())
SUMMARY = set("""ave avg average averages mean stddev stdev std standarddeviation max maximum min minimum range cov
    count median""".split())
BLANK = {"", "-", "–", "—", "n/a", "na"}
MOST_ROWS = 2000


@dataclass
class Row:
    line: int                                       # 1 is the first pasted row
    cells: List[str]                                # the ten cells as pasted
    left_out: str = ""                              # why the row is not a sample
    type: str = ""
    type_from_above: bool = False
    number: str = ""
    values: Dict[str, Optional[float]] = field(default_factory=dict)
    extra: Dict[str, str] = field(default_factory=dict)     # columns to the right of Air Voids
    problems: List[str] = field(default_factory=list)       # must be settled before saving
    notes: List[str] = field(default_factory=list)          # worth a look


@dataclass
class Table:
    rows: List[Row] = field(default_factory=list)
    problem: str = ""                               # the table as a whole cannot be used

    @property
    def samples(self) -> List[Row]:
        return [r for r in self.rows if not r.left_out]


def read(text: str, already: Collection[str] = (), leave_out: Collection[int] = (),
         allowance_pct: float = air_voids.ALLOWANCE_PCT) -> Table:
    """Read a pasted table.

    already: labels.same(...) of the samples the mix has. leave_out: lines the engineer chose to leave out.
    """
    grid = _cells(text)
    if not grid:
        return Table(problem="Nothing was pasted.")
    if len(grid) > MOST_ROWS:
        return Table(problem=f"This has {len(grid):,} rows. Copy only the table, not the whole sheet.")
    if len(grid[0]) < len(COLUMNS):
        return Table(problem=f"This has {_count(len(grid[0]), 'column')}. The lab's table has ten, from Sample Type to "
                             "Air Voids (%). Copy all ten, even if some are blank.")

    table = Table()
    first_heading = next((i for i, cells in enumerate(grid) if _is_heading(cells)), 0)
    above, names, block = "", {}, []
    for i, cells in enumerate(grid):
        row = Row(line=i + 1, cells=cells[:len(COLUMNS)])
        table.rows.append(row)
        if _is_heading(cells):
            row.left_out, above = "Headings", ""
            block.append(cells)
            continue
        if block:
            wrong = _wrong_headings(block)
            if wrong:
                table.problem = table.problem or wrong
            names, block = _extra_names(block), []

        kind, number = _tidy(cells[0]), _tidy(cells[1])
        no_numbers = all(_number(name, cells[c])[0] is None for c, name in enumerate(NUMBERS, start=2))
        if not any(cells):
            row.left_out = "Empty row"
        elif _is_summary(kind) or _is_summary(number) or (not number and any(_is_summary(c) for c in cells[2:10])):
            row.left_out = "Summary row"
        elif i < first_heading and not number and no_numbers:
            row.left_out = "Above the headings"
        elif not kind and not number and all(cells[c] in BLANK for c in (2, 3, 4)):
            row.left_out = "No sample number or weights"
        else:
            row.type, row.type_from_above, row.number = kind or above, not kind and bool(above), number
            above = row.type
            _read_values(row, cells, names, allowance_pct)
            if row.line in leave_out:
                row.left_out = "You left this row out"

    _mark_repeats(table, already)
    if not table.problem and not any(r.type or r.number for r in table.rows):
        table.problem = "No samples were found. Copy the table from Sample Type to Air Voids (%)."
    return table


def _read_values(row: Row, cells: List[str], names: Dict[int, str], allowance_pct: float) -> None:
    if not row.type:
        row.problems.append("There is no sample type, and no row above to take it from.")
    if not row.number:
        row.problems.append("There is no sample number.")
    blank = []
    for c, name in enumerate(NUMBERS, start=2):
        value, wrong = _number(name, cells[c])
        row.values[name] = value
        if wrong:
            row.problems.append(f"{HEADING[name]} {wrong}")
        elif value is None:
            blank.append(HEADING[name])
    if blank:
        row.notes.append(f"Blank: {', '.join(blank)}.")
    if not any(p.startswith(HEADING[n]) for n in NUMBERS for p in row.problems):
        found = air_voids.check(**{n: row.values[n] for n in (*WEIGHTS, "k", "gmb", "gmm")},
                                pasted_air_voids_pct=row.values["air_voids_pct"], allowance_pct=allowance_pct)
        if found.impossible:
            row.problems.append(found.impossible)
        row.notes += found.notes
    for c in range(len(COLUMNS), len(cells)):
        if cells[c] not in BLANK and not cells[c].startswith("#"):
            row.extra[names.get(c) or f"Column {c + 1}"] = cells[c]


def _mark_repeats(table: Table, already: Collection[str]) -> None:
    lines: Dict[str, List[int]] = {}
    for row in table.samples:
        if row.type and row.number:
            lines.setdefault(labels.same(row.type, row.number), []).append(row.line)
    for row in table.samples:
        key = labels.same(row.type, row.number)
        others = [str(n) for n in lines.get(key, []) if n != row.line]
        if others:
            row.problems.append(f"{labels.label(row.type, row.number)} is also on row {' and '.join(others)}.")
        if key in lines and key in already:
            row.problems.append(f"{labels.label(row.type, row.number)} is already in this tab.")


# ---- cells ----

# Excel puts quotes around a cell only when it holds a line break. A tab cannot be inside one, so a stray
# quotation mark can never swallow the cells after it.
_CELL = re.compile(r'(?:"((?:[^"\t]|"")*)"|([^\t\n]*))(\t|\n|\Z)')


def _cells(text: str) -> List[List[str]]:
    """The pasted cells, with empty rows at the ends and empty columns on the left removed."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    rows, row, at = [], [], 0
    while at < len(text):
        m = _CELL.match(text, at)
        row.append(_tidy(m[1].replace('""', '"') if m[1] is not None else m[2]))
        at = m.end()
        if m[3] != "\t":
            rows.append(row)
            row = []
        elif at == len(text):
            rows.append([*row, ""])
    while rows and not any(rows[-1]):
        rows.pop()
    width = max((len(r) for r in rows), default=0)
    rows = [r + [""] * (width - len(r)) for r in rows]
    while width > len(COLUMNS) and not any(r[0] for r in rows):
        rows, width = [r[1:] for r in rows], width - 1
    return rows


def _tidy(cell: str) -> str:
    return " ".join(cell.split())       # also turns line breaks and non-breaking spaces into plain spaces


def _number(name: str, cell: str) -> Tuple[Optional[float], str]:
    """(value, what is wrong). A blank cell is (None, "")."""
    if cell.casefold() in BLANK:
        return None, ""
    if set(cell) == {"#"}:
        return None, "shows ####. Widen that column in Excel and copy the table again."
    if cell.startswith("#"):
        return None, f"shows {cell}, which is an Excel error."
    plain = cell
    if name in WEIGHTS and re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d*)?", cell):
        plain = cell.replace(",", "")
    if name == "air_voids_pct":
        plain = plain.removesuffix("%").strip()
    if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", plain, re.ASCII):
        return float(plain), ""
    return None, f'is "{cell}", which is not a number.'


# ---- headings and summary rows ----

def _words(cell: str) -> List[str]:
    return re.findall(r"[^\W\d_]+|°[a-z]|[#%]", cell.casefold())


def _is_heading(cells: List[str]) -> bool:
    filled = [c for c in cells if c]
    fits = [c for c in filled if _words(c) and all(w in HEADING_WORDS for w in _words(c))]
    return (len(fits) >= 2 and 2 * len(fits) > len(filled)
            and all(_number(name, cells[c])[0] is None for c, name in enumerate(NUMBERS, start=2)))


def _is_summary(cell: str) -> bool:
    return re.sub(r"[^a-z]", "", cell.casefold()) in SUMMARY


def _wrong_headings(block: List[List[str]]) -> str:
    for c, (_, heading, fits) in enumerate(COLUMNS):
        shown = " ".join(cells[c] for cells in block if cells[c])
        if shown and not fits(set(_words(shown))):
            return (f'Column {c + 1} is headed "{shown}", but the lab\'s table has {heading} there. Copy the ten columns from '
                    "Sample Type to Air Voids (%). If they are in the usual order under other names, copy the rows without the headings.")
    return ""


def _extra_names(block: List[List[str]]) -> Dict[int, str]:
    names: Dict[int, str] = {}
    for c in range(len(COLUMNS), len(block[0])):
        name = " ".join(cells[c] for cells in block if cells[c])
        if name:
            names[c] = f"{name} (column {c + 1})" if name in names.values() else name
    return names


def _count(n: int, thing: str) -> str:
    return f"{n} {thing}" + ("" if n == 1 else "s")
