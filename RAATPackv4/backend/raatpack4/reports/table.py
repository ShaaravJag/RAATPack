"""The CSV file of one test: version 3's columns, and one more with notes when there is something to say."""
from __future__ import annotations

import csv
from io import StringIO

from .spec import Report, shown


def write(report: Report) -> bytes:
    """The numbers are rounded as in the Excel report. There is no room for a note under the table, so each one is in the row of its result."""
    t, out = report.table, StringIO()
    notes = [[*filter(None, [report.example]), *([f"{r.values['file']}."] if r.values.get("file", r.name) != r.name else []), *r.notes] for r in t.every]     # a row called "Left" also says of which file
    noted = any(notes)
    lines = csv.writer(out)
    lines.writerow([t.first, *(f.label for f in t.columns), *(["Notes"] if noted else [])])
    for r, said in zip(t.every, notes):
        lines.writerow([r.name, *(shown(r.values.get(f.key), f) for f in t.columns), *([" ".join(said)] if noted else [])])
    return out.getvalue().encode("utf-8-sig")       # with a mark at the start, so Excel reads "SCB · 1" and "°C" as they are
