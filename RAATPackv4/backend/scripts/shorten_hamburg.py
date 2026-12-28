"""Make a Hamburg file that stops early from a complete one, for the tests. The readings that are kept have 16 digits.

    python -m scripts.shorten_hamburg "HAM Demo File 1.xlsx" stopped.xlsx 14000
"""
from __future__ import annotations

import sys
from pathlib import Path

import openpyxl

LEFT, RIGHT = 2, 14                         # the stroke count of each wheel, as the reader finds them (1-based)


def shorten(source: Path, target: Path, passes: float) -> Path:
    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
    out = openpyxl.Workbook()
    out.active.title = "RutChart"
    sheet = out.create_sheet("RawData")
    for row in book.worksheets[1].iter_rows(values_only=True):
        counts = [v for v in (row[LEFT - 1], row[RIGHT - 1]) if isinstance(v, (int, float))]
        if not counts or max(counts) <= passes:
            sheet.append(row)
    book.close()
    out.save(target)
    return Path(target)


if __name__ == "__main__":
    shorten(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]))
