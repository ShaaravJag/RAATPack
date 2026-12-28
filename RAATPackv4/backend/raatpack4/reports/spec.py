"""What a report holds, for the Excel, PDF and CSV writers. The layout is version 3's (SPEC A-7)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Collection, Dict, List, Optional, Tuple

from ..engine.equations._base import Field
from ..engine.run import Run, Stats, column_statistics

FOOTER = "This report was developed using the Rutgers Asphalt Analysis Tool-Pack (RAAT-Pack)"
ESTIMATED = "†"                             # after every value that is estimated beyond the end of its test (D-2). A "*" is lost in the previews of a Mac
ESTIMATE = f"{ESTIMATED} Estimated beyond the end of the test."
STATISTICS = ("Average", "Std Dev", "COV (%)")
PALETTE = ("#1f4e79", "#c00000", "#2e7d32", "#ed7d31", "#7030a0", "#00838f", "#8d6e63", "#455a64", "#c2185b", "#5d4037", "#0288d1", "#689f38")      # of the curves in a chart, in this order
NEW = "New in v4"                           # beside everything version 2 did not calculate (C-7)


@dataclass
class Curve:
    name: str
    x: List[Optional[float]]
    y: List[Optional[float]]
    style: str = "line"                     # line, dashed or marker
    color: Optional[str] = None


@dataclass
class Chart:
    title: str
    x_label: str
    y_label: str
    curves: List[Curve]
    log_x: bool = False
    log_y: bool = False
    x_range: Optional[Tuple[float, float]] = None
    y_min: Optional[float] = None

    @property
    def colors(self) -> List[str]:
        """The color of each curve, the same in Excel and in a PDF."""
        return [c.color or PALETTE[k % len(PALETTE)] for k, c in enumerate(self.curves)]


@dataclass
class Row:
    name: str
    values: Dict[str, Any]
    estimated: Collection[str] = ()         # the columns that are estimated beyond the end of the test
    notes: List[str] = field(default_factory=list)      # what has to be known about this result
    called: str = ""                        # its name in a note, when that is not the name in the table
    fields: Dict[str, Field] = field(default_factory=dict)      # how a value is shown, where that differs from the rest of its column

    @property
    def said(self) -> List[str]:
        return [f"{self.called or self.name}: {n}" for n in self.notes]


@dataclass
class Table:
    columns: List[Field]
    rows: List[Row]                         # everything that counts in the average
    statistics: Optional[Dict[str, Stats]] = None       # average, standard deviation and COV of each column, or None for no average
    left_out: List[Row] = field(default_factory=list)   # shown under the average, because they are not in it
    first: str = "Specimen ID"
    plain: Collection[str] = ()             # the columns whose average is not simply that of the cells above it, so it is no formula in Excel

    @property
    def every(self) -> List[Row]:
        return [*self.rows, *self.left_out]

    def estimated(self, key: str) -> bool:
        """Whether an average includes an estimate."""
        return any(key in r.estimated for r in self.rows)

    def field(self, row: Row, f: Field) -> Field:
        return row.fields.get(f.key, f)


@dataclass
class Trail:
    """What the numbers of a report were made from, for its audit pages."""
    runs: List[Tuple[Dict[str, Any], Optional[Run]]] = field(default_factory=list)      # each machine file with its saved result, and that result calculated again (None when it could not be calculated)
    dynamic: List[Tuple[Dict[str, Any], List[str]]] = field(default_factory=list)       # each Dynamic Modulus test, and the master curves that are in the report
    tables: List[Tuple[str, Table]] = field(default_factory=list)                       # every table with numbers
    all_samples: bool = False                                                           # whether the report lists every sample of the mix


@dataclass
class AuditPart:
    heading: str
    lines: List[Tuple[str, str]] = field(default_factory=list)                          # a name, and what is recorded under it
    tables: List[Tuple[str, Table]] = field(default_factory=list)


@dataclass
class Audit:
    """The pages at the end of a report that trace every number in it (SPEC A-5)."""
    id: str
    parts: List[AuditPart]


@dataclass
class Report:
    name: str                               # starts the name of the file
    title: str
    project: Dict[str, str]                 # project, mix_type, test_temp, institution, date and technician
    table: Table
    charts: List[Chart]
    notes: List[str] = field(default_factory=list)
    criteria: Optional[Tuple[str, float]] = None
    logo: Optional[Path] = None
    footer: str = FOOTER
    example: str = ""                       # what to say on every page and sheet when the mix has example data in it
    trail: Trail = field(default_factory=Trail)
    audit: Optional[Audit] = None

    @property
    def block(self) -> List[Tuple[Tuple[str, str], Tuple[str, str]]]:
        """The project block of version 3's reports: three lines, with two names and values on each."""
        p = self.project
        return [(("Project Name:", p["project"]), ("Institution:", p["institution"])), (("Mix Type:", p["mix_type"]), ("Date Tested:", p["date"])),
                (("Test Temperature:", p["test_temp"]), ("Technician:", p["technician"]))]


def averages(columns: List[Field], rows: List[Row]) -> Dict[str, Stats]:
    """The same locked function as every other average (C-6). It gives "Max rut" when any of them reads that (S-8)."""
    return {f.key: column_statistics(r.values.get(f.key) for r in rows) for f in columns}


def when(at: str) -> str:
    """A saved time, in the time of this computer: 2026-12-24 13:05."""
    return f"{datetime.fromisoformat(at).astimezone():%Y-%m-%d %H:%M}"


def shown(value: Any, f: Field) -> str:
    """A value as a report prints it. Excel's own rounding, so the PDF and the CSV file never differ from the Excel report in the last digit."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if f.fmt:
        return format(value, f.fmt)
    return f"{Decimal(f'{value:.15g}').quantize(Decimal(1).scaleb(-f.dp), ROUND_HALF_UP):f}"


# Windows refuses these as file names, whatever comes after them.
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def file_part(text: str, fallback: str, limit: int = 60) -> str:
    """Something a person typed, as a safe part of a file name on Windows and Mac. Version 3's rules."""
    t = unicodedata.normalize("NFKD", text or "")
    for fancy, plain in (("\u2013", "-"), ("\u2014", "-"), ("\u2018", "'"), ("\u2019", "'")):
        t = t.replace(fancy, plain)
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "", t.encode("ascii", "ignore").decode("ascii"))
    t = re.sub(r"[._]+$", "", re.sub(r"\s+", "_", t.strip()))[:limit].strip("_")
    return fallback if not t or t.upper().split(".")[0] in _RESERVED else t
