"""Open the testing machine's .dat files, in the fixed layouts version 2 used (F-4).

Version 2 ignored the template for a .dat file. Each test had its columns, signs and units written
into the code, and those are repeated here:

    IDEAL-CT, HT-IDT, Bond   file_opener.m    2 displacement (mm)  3 load (kN)              both reversed
    SCB                      SCBopen.m        2 displacement (m)   3 load (kN)              both reversed
    Cold SCB                 ColdSCBopen.m    1 time  2 stroke (m)   3 load (N)   4 COD (mm)  all but time reversed
    DCT                      DCTopen.m        1 time  2 stroke (mm)  3 load (kN)  4 COD (mm)  none reversed

NOT TESTED AGAINST A REAL FILE. There is none in the project, so this follows version 2's code only.

Version 2 kept any number it found in a column, wherever it was, so a number in the header could
move a whole curve without a word. Here the readings must be one unbroken block and the result must
be possible for the test. Otherwise the file is refused, with the reason.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Sequence, Tuple, Union

import numpy as np

from .readers import FourChannel, XYCurve, scb_end_trim

UNTESTED = ("This .dat file was opened with version 2's fixed layout, which has not been tested in "
            "version 4 against a real file. Check the curve before using the result.")

FEWEST_READINGS = 10
PEAK_LOAD_KN = (0.05, 250.0)        # outside this the load is almost certainly in other units
MOVEMENT_MM = (0.1, 500.0)          # the same, for how far the machine moved

_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
_ONLY_NUMBERS = re.compile(r"[\d\s.,;eE+-]*\d[\d\s.,;eE+-]*")


def is_dat(path: Path) -> bool:
    return Path(path).suffix.lower() == ".dat"


def _split(lines: Sequence[str]) -> List[List[str]]:
    """Split every line at the character that separates the numbers in this file."""
    rows = [line for line in lines if _ONLY_NUMBERS.fullmatch(line)]
    sep = next((s for s in "\t;," if sum(s in r for r in rows) > len(rows) / 2), None)
    return [[f.strip() for f in line.split(sep)] for line in lines]


def _columns(path: Path, columns: Sequence[int]) -> np.ndarray:
    """The readings in these columns (counted from 1), one row for each reading."""
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    lines = [(n, line) for n, line in enumerate(text.splitlines(), 1) if line.strip()]
    values, at = [], []             # at: where each reading is, counting only lines that are not blank
    for i, fields in enumerate(_split([line for _, line in lines])):
        wanted = [fields[c - 1] if c <= len(fields) else "" for c in columns]
        if all(_NUMBER.fullmatch(f) for f in wanted):
            values.append([float(f) for f in wanted])
            at.append(i)
    if len(values) < FEWEST_READINGS:
        raise ValueError(f"there is no block of readings with numbers in columns "
                         f"{', '.join(map(str, columns))}, where version 2 looked for them.")
    for a, b in zip(at, at[1:]):
        if b != a + 1:
            raise ValueError(f"the readings are not in one block. Line {lines[a][0]} has numbers in the "
                             f"reading columns, line {lines[a + 1][0]} does not, and they start again on "
                             f"line {lines[b][0]}.")
    return np.array(values)


def _check(what: str, size: float, limits: Tuple[float, float], unit: str) -> None:
    if not limits[0] <= size <= limits[1]:
        shown = f"{size:,.0f}" if size >= 10 else f"{size:.3g}"
        raise ValueError(f"{what} would be {shown} {unit}, which is not possible for this test. The file "
                         f"is probably in different units from the ones version 2 expected.")


def _check_curve(moved: np.ndarray, load: np.ndarray) -> None:
    if load.max() <= 0:
        raise ValueError("the load never goes above zero. The file probably records it with the "
                         "opposite sign from the one version 2 expected.")
    _check("the largest load", float(load.max()), PEAK_LOAD_KN, "kN")
    _check("the distance moved", float(np.ptp(moved)), MOVEMENT_MM, "mm")


def read(test: str, path: Path) -> Union[XYCurve, FourChannel]:
    """Read a .dat file the way version 2 did for this test."""
    if test in ("ideal_ct", "htidt", "bond", "scb"):
        x, y = _columns(path, (2, 3)).T
        if test == "scb":
            x = x * 1000
        x, y = x[0] - x, -y
        _check_curve(x, y)
        return XYCurve(*scb_end_trim(x, y)) if test == "scb" else XYCurve(x, y)
    if test in ("cold_scb", "dct"):
        time, stroke, load, cod = _columns(path, (1, 2, 3, 4)).T
        time = time - time[0]
        if test == "cold_scb":
            stroke, load, cod = (stroke[0] - stroke) * 1000, -load / 1000, -cod
        else:
            cod = cod - cod[0]
        _check_curve(stroke if test == "cold_scb" else cod, load)      # DCT does not use the stroke
        return FourChannel(time, stroke, load, cod)
    raise ValueError("version 2 did not open .dat files for this test, so there is no layout to follow. "
                     "Export it from the machine as an Excel file instead.")
