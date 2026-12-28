"""Excel reports with version 3's layout: the title, the project, the results with their average, the chart, and every curve on a sheet of its own.

The averages are live formulas, as in versions 2 and 3, over the full numbers in the cells above them. Excel works them out when it opens the file.
The value from the locked calculations is stored beside each formula, so a preview, a phone or another program shows the average too.
"""
from __future__ import annotations

import logging
import math
import re
import textwrap
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.data_source import StrRef
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.image import Image as Picture
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..engine.equations._base import Field
from .spec import ESTIMATED, STATISTICS, Audit, Chart, Report, Row, Table

LOG = logging.getLogger(__name__)
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL, STAT_FILL = PatternFill("solid", fgColor="D9E1F2"), PatternFill("solid", fgColor="F2F2F2")
BOLD, NOTE = Font(bold=True), Font(italic=True, color="666666")
MARK = "C00000"                             # the colour of the words on example data
GRID = "D9D9D9"                             # the colour of the lines behind a chart
TOP = 6                                     # the row of the column headings, as in version 3
LINE = 15                                   # points, the height of one line of text
WIDTH = 14                                  # characters, the width of a column with results
EXACT = 21                                  # characters, the width of a column with every digit of a number
TALLEST = 409                               # points, the highest row that Excel has
CHART_ROWS = 22                             # the rows a chart covers
CROWDED = 200                               # points. Excel draws them over every line, so more of them would hide the trendline
Worked = Dict[Tuple[str, str], Any]         # sheet and cell of a formula -> its value


def text(ws: Worksheet, row: int, column: int, value: Any):
    """Words in a cell, always as words: a name that starts with "=" would otherwise become a formula."""
    cell = ws.cell(row=row, column=column)
    if value not in (None, ""):
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", str(value))
        cell.data_type = "s"
    return cell


def number_format(f: Field, estimated: bool = False) -> str:
    """The number itself is never rounded. An estimate has a sign after it, which is only shown and does not change the number."""
    decimals = int(f.fmt[1:-1]) if f.fmt.upper().endswith("E") else f.dp            # ".2E" is version 3's 0.00E+00
    plain = ("0." + "0" * decimals if decimals else "0") + ("E+00" if f.fmt else "")
    return plain + (f'"{ESTIMATED}"' if estimated else "")


def number(ws: Worksheet, row: int, column: int, value: Any, form: str):
    cell = text(ws, row, column, value) if isinstance(value, str) else ws.cell(row=row, column=column, value=None if value is None else float(value))
    cell.number_format, cell.alignment, cell.border = form, Alignment(horizontal="center", vertical="center"), BORDER
    return cell


def lines(value: str, wide: float) -> int:
    """How many lines words take in a cell. Excel does not make a row higher by itself once it has a height, and cuts off what does not fit."""
    return len(textwrap.wrap(value, int(wide)))


def note(ws: Worksheet, row: int, value: str, last: int, font: Font = NOTE) -> None:
    """A note across the table. Excel does not make merged cells higher by itself, so the height is worked out here."""
    cell = text(ws, row, 1, value)
    cell.font, cell.alignment = font, Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last)
    wide = sum(ws.column_dimensions[get_column_letter(c)].width for c in range(1, last + 1))
    ws.row_dimensions[row].height = LINE * math.ceil(len(value) / wide)


# ---------------------------------------------------------------------------
# a table and its average
# ---------------------------------------------------------------------------

def table(ws: Worksheet, t: Table, top: int, worked: Worked, width: int = WIDTH) -> int:
    """Write a table with its headings at `top`. Gives the last row that was used."""
    head = [text(ws, top, 1, t.first), *(text(ws, top, c, f.label) for c, f in enumerate(t.columns, 2))]
    for cell in head:
        cell.font, cell.fill, cell.border, cell.alignment = BOLD, HEAD_FILL, BORDER, Alignment(vertical="center")
    for cell in head[1:]:
        cell.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    ws.row_dimensions[top].height = max(44, *(LINE * lines(f.label, width) for f in t.columns))
    first, last = top + 1, top + len(t.rows)
    for r, row in enumerate(t.rows, first):
        _row(ws, r, row, t, row.name, width)
    if t.statistics is not None:
        for c, f in enumerate(t.columns, 2):
            _statistics(ws, t, f, c, first, last, worked)
        for k, name in enumerate(STATISTICS, last + 1):
            cell = text(ws, k, 1, name)
            cell.font, cell.fill, cell.border = BOLD, STAT_FILL, BORDER
        last += len(STATISTICS)
    for r, row in enumerate(t.left_out, last + 1):
        _row(ws, r, row, t, f"{row.name} (left out)", width)
    ws.column_dimensions["A"].width = max(16, ws.column_dimensions["A"].width if "A" in ws.column_dimensions else 0, *(min(45, len(row.name) + (14 if row in t.left_out else 2)) for row in t.every))
    for c in range(2, len(t.columns) + 2):
        ws.column_dimensions[get_column_letter(c)].width = width
    return last + len(t.left_out)


def _row(ws: Worksheet, r: int, row: Row, t: Table, name: str, width: int) -> None:
    cell = text(ws, r, 1, name)
    cell.border, cell.alignment = BORDER, Alignment(vertical="center")
    high = 1
    for c, f in enumerate(t.columns, 2):
        value = row.values.get(f.key)
        cell = number(ws, r, c, value, number_format(t.field(row, f), f.key in row.estimated))
        if isinstance(value, str) and len(value) > width:                  # words that do not fit go on in the next line
            cell.alignment, high = Alignment(horizontal="center", vertical="center", wrap_text=True), max(high, math.ceil(1.2 * len(value) / width))
    if high > 1:
        ws.row_dimensions[r].height = LINE * high


def _statistics(ws: Worksheet, t: Table, f: Field, c: int, first: int, last: int, worked: Worked) -> None:
    """The average, standard deviation and COV of one column. An average that is words, "Max rut", is written as words: Excel's AVERAGE would
    pass over them and give the average of only the better wheels (S-8)."""
    column, values = get_column_letter(c), t.statistics[f.key]
    cells = f"{column}{first}:{column}{last}"
    formulas = (f'=IFERROR(AVERAGE({cells}),"")', f'=IFERROR(STDEV({cells}),"")', f'=IFERROR({column}{last + 2}/{column}{last + 1}*100,"")')
    for k, (formula, value) in enumerate(zip(formulas, values)):
        form = "0.0" if k == 2 else number_format(f, t.estimated(f.key))
        if isinstance(values[0], str) or f.key in t.plain:
            number(ws, last + 1 + k, c, value, form)
        else:
            cell = number(ws, last + 1 + k, c, None, form)
            cell.value = formula
            worked[ws.title, cell.coordinate] = value
        ws.cell(row=last + 1 + k, column=c).fill = STAT_FILL


def finished(book: Workbook, worked: Worked) -> bytes:
    """The file, with the value of each formula stored beside it."""
    plain, out = BytesIO(), BytesIO()
    book.save(plain)
    places = {f"xl/worksheets/sheet{n}.xml": {ref: v for (sheet, ref), v in worked.items() if sheet == ws.title} for n, ws in enumerate(book.worksheets, 1)}
    with ZipFile(plain) as before, ZipFile(out, "w", ZIP_DEFLATED) as after:
        for item in before.infolist():
            data = before.read(item)
            if values := places.get(item.filename):
                data = _with_values(data.decode("utf-8"), values).encode("utf-8")
            after.writestr(item, data)
    return out.getvalue()


def _with_values(xml: str, values: Dict[str, Any]) -> str:
    def fill(found: "re.Match[str]") -> str:
        ref, rest, formula = found.groups()
        kind, value = (' t="str"', "") if values[ref] is None else ("", repr(float(values[ref])))
        return f'<c r="{ref}"{rest}{kind}>{formula}<v>{value}</v></c>'
    done, n = re.subn(r'<c r="([A-Z]+\d+)"([^>]*)>(<f>[^<]*</f>)<v\s*(?:/>|></v>)</c>', fill, xml)
    if n != len(values):
        raise RuntimeError(f"{n} of the {len(values)} formulas were found in the report")          # openpyxl writes them in another way
    return done


# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------

def _points(book: Workbook, chart: Chart, name: str) -> Worksheet:
    """Every curve in three columns, as version 2 wrote them, so sheets that read "Sample Data" keep working."""
    ws = book.create_sheet(name)
    for k, c in enumerate(chart.curves):
        at = 1 + 3 * k
        text(ws, 1, at, f"#{k + 1}")
        text(ws, 2, at, chart.x_label)
        text(ws, 2, at + 1, chart.y_label)
        for column, label in ((at, chart.x_label), (at + 1, chart.y_label)):
            ws.column_dimensions[get_column_letter(column)].width = max(WIDTH, len(label) + 2)
        for i, point in enumerate(zip(c.x, c.y), 3):
            for column, value in enumerate(point, at):
                if value is not None:
                    ws.cell(row=i, column=column, value=float(value))
    return ws


def _drawn(chart: Chart, ws: Worksheet, names: List[Optional[str]]) -> ScatterChart:
    """The chart. `names` has the cell with the name of a curve, for the curves that have a row in the table."""
    out = ScatterChart()
    out.title, out.style, out.width, out.height = chart.title, 2, 18, 10
    out.x_axis.title, out.y_axis.title = chart.x_label, chart.y_label
    out.x_axis.majorGridlines, out.y_axis.majorGridlines = None, ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill=GRID)))
    out.x_axis.delete = out.y_axis.delete = False           # without this, newer versions of Excel draw no axes
    out.legend.position, out.legend.overlay, out.title.overlay, out.roundedCorners = "b", False, False, False
    out.x_axis.title.overlay = out.y_axis.title.overlay = False         # without this, Excel writes them over the numbers of the axis
    out.varyColors = False                                  # without this, a single curve gets a line in the legend for each of its readings
    for k, (c, name, color) in enumerate(zip(chart.curves, names, chart.colors)):
        color = color.lstrip("#")
        at, end = 1 + 3 * k, 2 + len(c.x)
        s = Series(Reference(ws, min_col=at + 1, min_row=3, max_row=end), Reference(ws, min_col=at, min_row=3, max_row=end))
        s.title = SeriesLabel(strRef=StrRef(name)) if name else SeriesLabel(v=ILLEGAL_CHARACTERS_RE.sub("", c.name))
        s.smooth = True
        if c.style == "marker" and len(c.x) <= CROWDED:
            s.marker.symbol, s.marker.size, s.marker.graphicalProperties = "circle", 5, GraphicalProperties(solidFill=color, ln=LineProperties(solidFill=color))
            s.graphicalProperties.line.noFill = True
        else:
            s.marker.symbol = "none"
            s.graphicalProperties.line.width, s.graphicalProperties.line.solidFill = 20000, color
            if c.style == "dashed":
                s.graphicalProperties.line.dashStyle = "dash"
        out.series.append(s)
    if chart.log_x:
        out.x_axis.scaling.logBase = 10
        if min((x for c in chart.curves for x in c.x if x), default=1) < 0.001:
            out.x_axis.number_format = "0E+00"              # 0.0000001 and 0.00001 would run into each other
    if chart.log_y:
        out.y_axis.scaling.logBase = 10
    if chart.x_range:
        out.x_axis.scaling.min, out.x_axis.scaling.max = chart.x_range
    if chart.y_min is not None:
        out.y_axis.scaling.min = chart.y_min
    if chart.log_x or chart.log_y:                          # the other axis stays at the edge, also where a value is below 1
        out.x_axis.crosses = out.y_axis.crosses = "min"
    return out


# ---------------------------------------------------------------------------
# the report of one test
# ---------------------------------------------------------------------------

def _header(ws: Worksheet, report: Report, wide: int) -> None:
    at = max(5, wide - 3)
    cell = text(ws, 1, at, report.title)
    cell.font, cell.alignment = Font(bold=True, size=12), Alignment(wrap_text=True, vertical="center")
    ws.merge_cells(start_row=1, start_column=at, end_row=1, end_column=max(at + 3, wide))
    ws.row_dimensions[1].height = max(42, 17 * lines(report.title, 4 * WIDTH))
    block(ws, 2, report.block, max(5, wide // 2 + 1))
    logo(ws, report)


def block(ws: Worksheet, top: int, rows: Any, right: int) -> None:
    for row, pair in enumerate(rows, top):
        for column, (label, value) in zip((2, right), pair):
            text(ws, row, column, label).font = BOLD
            text(ws, row, column + 1, value)


def logo(ws: Worksheet, report: Any) -> None:
    if report.logo is None:
        return
    try:
        picture = Picture(str(report.logo))
        smaller = min(1.0, 96.0 / max(picture.height, 1))
        picture.width, picture.height = picture.width * smaller, picture.height * smaller
        ws.add_image(picture, "A1")
    except Exception as e:                  # the report is right without it
        LOG.warning("the logo could not be placed in the report: %s", e)


def audit(book: Workbook, a: Audit, footer: str, worked: Worked) -> None:
    """The audit pages, on a sheet of their own after every other one, so no cell of the report moves."""
    ws = book.create_sheet("Audit")
    ws.column_dimensions["A"].width = 26
    wide = max(8, *(len(t.columns) + 1 for part in a.parts for _, t in part.tables))
    for c in range(2, wide + 1):
        ws.column_dimensions[get_column_letter(c)].width = EXACT
    r = 1
    for part in a.parts:
        text(ws, r, 1, part.heading).font = Font(bold=True, size=12)
        r += 1
        for name, said in part.lines:
            text(ws, r, 1, name).font, ws.cell(row=r, column=1).alignment = BOLD, Alignment(vertical="top")
            text(ws, r, 2, said).alignment = Alignment(wrap_text=True, vertical="top")
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=wide)
            ws.row_dimensions[r].height = min(TALLEST, LINE * math.ceil(1.1 * len(said) / (EXACT * (wide - 1))))
            r += 1
        for name, t in part.tables:
            text(ws, r + 1, 1, name).font = BOLD
            r = table(ws, t, r + 2, worked, EXACT) + 1
        r += 1
    text(ws, r, 1, footer).font = Font(italic=True, size=8, color="666666")
    on_paper(ws)


def on_paper(ws: Worksheet) -> None:
    """Print on its side, as wide as the page."""
    ws.page_setup.orientation, ws.page_setup.fitToHeight, ws.sheet_properties.pageSetUpPr.fitToPage = "landscape", 0, True


def mark(book: Workbook, example: str, free: Dict[str, str]) -> None:
    """Say on every sheet, and on every page printed from it, that there is example data in the mix.

    No other cell moves, because the lab's own sheets read some of them: `free` has the empty cell for it on a sheet. Any other sheet has it in C1, which is empty between two curves.
    """
    if not example:
        return
    for ws in book.worksheets:
        at = ws[free.get(ws.title, "C1")]
        if at.value is not None:
            raise RuntimeError(f"{at.coordinate} of {ws.title} is not empty")
        text(ws, at.row, at.column, example).font = Font(bold=True, color=MARK)
        ws.oddHeader.center.text, ws.oddHeader.center.color, ws.sheet_properties.tabColor = example.replace("&", "&&"), MARK, MARK


def write(report: Report) -> bytes:
    book, worked = Workbook(), {}
    ws = book.active
    ws.title = "Summary"
    wide = len(report.table.columns) + 1
    _header(ws, report, wide)
    r = table(ws, report.table, TOP, worked) + 2
    ws.column_dimensions["B"].width = 18                    # "Test Temperature:" has to fit in it
    if report.criteria:
        text(ws, r, 1, report.criteria[0]).font = BOLD
        ws.cell(row=r, column=2, value=report.criteria[1])
        r += 1
    for n in report.notes:
        note(ws, r, n, max(8, wide))
        r += 1
    for chart, sheet, column in zip(report.charts, ("Sample Data", "Chart 2 Data"), "AL"):
        points = _points(book, chart, sheet)
        rows = len(report.table.rows) if column == "A" else 0
        names = [f"'Summary'!$A${TOP + 1 + k}" if k < rows and c.name == report.table.rows[k].name else None for k, c in enumerate(chart.curves)]
        ws.add_chart(_drawn(chart, points, names), f"{column}{r + 1}")
    text(ws, r + CHART_ROWS + 1, 1, report.footer).font = Font(italic=True, size=8, color="666666")
    on_paper(ws)
    if report.audit:
        audit(book, report.audit, report.footer, worked)
    mark(book, report.example, {"Summary": "A5"})
    return finished(book, worked)
