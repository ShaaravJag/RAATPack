"""PDF reports with version 3's layout, and charts as pictures. Drawn from the same report as the Excel file, so the numbers cannot differ.

Version 3 put everything on one page and let long notes run off it. Here a page is filled from the top, and what does not fit goes on the next one.
"""
from __future__ import annotations

import logging
import threading
from functools import lru_cache
from io import BytesIO
from typing import Any, Callable, List, NamedTuple, Optional, Sequence, Tuple

import matplotlib.image
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from ..engine.equations._base import Field
from .spec import ESTIMATED, STATISTICS, Audit, Chart, Report, Table, shown

LOG = logging.getLogger(__name__)
ONE_AT_A_TIME = threading.Lock()            # matplotlib keeps fonts for the whole program, and two requests can come at once
PALETTE = ("#1f4e79", "#c00000", "#2e7d32", "#ed7d31", "#7030a0", "#00838f", "#8d6e63", "#455a64", "#c2185b", "#5d4037", "#0288d1", "#689f38")
PAGE = (11.0, 8.5)                          # inches. Every other place and size is a part of the page, measured from the bottom left
LEFT, WIDE = 0.04, 0.92
START, END = 0.76, 0.045                    # where a page starts under its heading, and how far down it goes
PAGINATE_ROWS = 12                          # with more rows than this, the table is on a page of its own, as in versions 2 and 3
TITLE_BAND = (0.20, 0.80)                   # clear of the logo, and as wide on both sides so the title stays in the middle
BESIDE = 0.15                               # the width of the names on the audit pages
CHART = 0.24                                # the least height for a chart
COV = Field("cov", "", dp=1)
MARK = "#C00000"                            # the colour of the words on example data


def clean(value: Any) -> str:
    return " ".join(ILLEGAL_CHARACTERS_RE.sub("", str(value)).split())


# ---------------------------------------------------------------------------
# words that fit
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _measure():
    return FigureCanvasAgg(Figure(figsize=PAGE, dpi=200)).get_renderer()


@lru_cache(maxsize=20_000)
def width(words: str, size: float, bold: bool = False, italic: bool = False) -> float:
    """How wide a line is, as part of the page, measured with the real font."""
    font = FontProperties(size=size, weight="bold" if bold else "normal", style="italic" if italic else "normal")
    return _measure().get_text_width_height_descent(words, font, ismath=False)[0] / (PAGE[0] * 200)


def wrap(words: str, wide: float, size: float, bold: bool = False, italic: bool = False) -> List[str]:
    """The lines of a text that has to stay within `wide`. A name without spaces, such as that of a file, is broken where it has to be."""
    lines, line = [], ""
    for word in clean(words).split(" "):
        longer = f"{line} {word}" if line else word
        if width(longer, size, bold, italic) <= wide:
            line = longer
            continue
        if line:
            lines.append(line)
        while width(word, size, bold, italic) > wide and len(word) > 1:
            fits = next(n for n in range(len(word) - 1, 0, -1) if n == 1 or width(word[:n], size, bold, italic) <= wide)
            lines.append(word[:fits])
            word = word[fits:]
        line = word
    return [*lines, line]


# ---------------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------------

class Line(NamedTuple):
    """One line of a table, as it is printed."""
    cells: List[str]
    kind: str = ""                          # statistics or left out


def lines_of(t: Table) -> List[Line]:
    """The rows of a table with the numbers as Excel shows them."""
    def row(r, name):
        return [name, *(shown(r.values.get(f.key), t.field(r, f)) + (ESTIMATED if f.key in r.estimated and r.values.get(f.key) is not None else "") for f in t.columns)]
    out = [Line(row(r, r.name)) for r in t.rows]
    for k, name in enumerate(STATISTICS if t.statistics is not None else ()):
        cells = [name]
        for f in t.columns:
            value = t.statistics[f.key][k]
            said = shown(value, COV if k == 2 else f)
            cells.append(said + (ESTIMATED if k < 2 and t.estimated(f.key) and said and not isinstance(value, str) else ""))
        out.append(Line(cells, "statistics"))
    return out + [Line(row(r, f"{r.name} (left out)"), "left out") for r in t.left_out]


class Pages:
    """Pages that are filled from the top. `heading` draws the top of each page and gives the height at which its content starts."""

    def __init__(self, name: str, heading: Callable[["Pages"], float], footer: str, example: str = ""):
        self.name, self.heading, self.footer, self.example, self.figures = clean(name), heading, footer, example, []
        self.new()

    def new(self) -> None:
        self.figure = Figure(figsize=PAGE)
        self.figures.append(self.figure)
        self.start = self.y = self.heading(self)
        self.text(0.5, 0.02, self.footer, 7, ha="center", style="italic", color="#555555")
        if self.example:
            self.text(0.5, 0.977, self.example, 8, ha="center", weight="bold", color=MARK)

    def need(self, height: float) -> None:
        """Start a new page when this does not fit any more, unless the page is still empty."""
        if self.y - height < END and self.y < self.start:
            self.new()

    def text(self, x: float, y: float, words: str, size: float, **more: Any) -> None:
        self.figure.text(x, y, words, fontsize=size, parse_math=False, **more)          # "$" in a name is a "$"

    def words(self, value: str, size: float = 7.5, bold: bool = False, italic: bool = True, color: str = "#444444", after: float = 0.005) -> None:
        """A note across the page."""
        high = size * 1.42 / 72 / PAGE[1]
        lines = wrap(value, WIDE, size, bold, italic)
        self.need(min(high * len(lines), self.start - END))                                         # kept together, unless it is longer than a page
        for line in lines:
            self.need(high)
            self.text(LEFT, self.y, line, size, va="top", color=color, weight="bold" if bold else "normal", style="italic" if italic else "normal")
            self.y -= high
        self.y -= after

    def entry(self, name: str, value: str, size: float = 7) -> None:
        """A name on the left, and what is recorded under it beside it."""
        high = size * 1.42 / 72 / PAGE[1]
        names, lines = wrap(name, BESIDE - 0.01, size, True), wrap(value, WIDE - BESIDE, size)
        self.need(min(high * max(len(names), len(lines)), self.start - END))
        for n in range(max(len(names), len(lines))):
            self.need(high)
            if n < len(names):
                self.text(LEFT, self.y, names[n], size, va="top", weight="bold")
            if n < len(lines):
                self.text(LEFT + BESIDE, self.y, lines[n], size, va="top")
            self.y -= high
        self.y -= 0.003

    def table(self, t: Table, exact: bool = False) -> None:
        """The headings are repeated on every page that the table is on.

        In a table of exact numbers a column is as wide as it needs to be, and the text as small, for every number to be in one line.
        """
        body, count, pad, size = lines_of(t), len(t.columns), 0.006, 6.6
        if not body:
            return
        names = max(width(line.cells[0], size, True) for line in body) + 2 * pad
        first = min(max(WIDE / (count + 1), names), 0.26)
        columns = [first, *[(WIDE - first) / max(count, 1)] * count]
        for size in (6, 5.5, 5, 4.5) if exact else ():
            need = [min(max(width(word, size, True) for cell in cells for word in cell.split() or [""]) + 1.5 * pad, 0.26)
                    for cells in zip([t.first, *(f.label for f in t.columns)], *(line.cells for line in body))]
            need[0] = max(need[0], min(max(width(line.cells[0], size, True) for line in body) + 1.5 * pad, 0.15))
            columns = [n * WIDE / sum(need) for n in need]
            if sum(need) <= WIDE:
                break
        high = size * 1.32 / 72 / PAGE[1]

        def drawn(cells: Sequence[str], fill: Optional[str], bold: Sequence[bool], gap: float, color: str = "black") -> Tuple[float, Callable[[], None]]:
            wrapped = [wrap(c, w - pad, size, b) for c, w, b in zip(cells, columns, bold)]
            height = max(map(len, wrapped)) * high + gap

            def draw():
                x = LEFT
                for lines, w, b in zip(wrapped, columns, bold):
                    self.figure.add_artist(Rectangle((x, self.y - height), w, height, transform=self.figure.transFigure, facecolor=fill or "none", edgecolor="#999999", linewidth=0.7))
                    for n, line in enumerate(lines):
                        self.text(x + w / 2, self.y - height / 2 - (n - (len(lines) - 1) / 2) * high, line, size, ha="center", va="center_baseline", weight="bold" if b else "normal", color=color)
                    x += w
                self.y -= height
            return height, draw
        head_height, head = drawn([t.first, *(f.label for f in t.columns)], "#D9E1F2", [True] * (count + 1), 0.014)
        rows = [drawn(line.cells, "#F2F2F2" if line.kind == "statistics" else None, [line.kind == "statistics", *[False] * count], 0.0095,
                      "#666666" if line.kind == "left out" else "black") for line in body]
        self.need(head_height + sum(height for height, _ in rows[:2]))
        head()
        for height, draw in rows:
            if self.y - height < END:
                self.new()
                head()
            draw()
        self.y -= 0.012

    def charts(self, charts: Sequence[Chart], height: Optional[float] = None) -> None:
        """One across the page, or two beside each other: as high as the room that is left, or all of one height."""
        for k in range(0, len(charts), 2):
            self.need((height or CHART) + 0.08)
            high = height or self.y - 0.125
            bottom, pair = self.y - 0.03 - high, charts[k:k + 2]
            for chart, (x, w) in zip(pair, [(0.10, 0.80)] if len(charts) == 1 else [(0.07, 0.40), (0.57, 0.40)]):
                draw(self.figure.add_axes((x, bottom, w, high)), chart)
            self.y = bottom - 0.055

    def finished(self) -> bytes:
        out = BytesIO()
        with PdfPages(out) as pdf:
            for figure in self.figures:
                pdf.savefig(figure)
            pdf.infodict()["Title"] = self.name
        return out.getvalue()


# ---------------------------------------------------------------------------
# charts
# ---------------------------------------------------------------------------

def draw(axes: Any, chart: Chart) -> None:
    axes.set_title(clean(chart.title), fontsize=10, fontweight="bold", parse_math=False)
    axes.set_xlabel(clean(chart.x_label), fontsize=8, parse_math=False)
    axes.set_ylabel(clean(chart.y_label), fontsize=8, parse_math=False)
    axes.tick_params(which="both", labelsize=7)          # also the smaller steps, which a logarithmic axis can have numbers at
    axes.grid(True, alpha=0.3)
    styles = {"marker": dict(marker="o", ms=3, ls="none"), "dashed": dict(ls="--", lw=1), "line": dict(ls="-", lw=1.4)}
    drawn = [axes.plot([float("nan") if v is None else v for v in c.x], [float("nan") if v is None else v for v in c.y], color=c.color or PALETTE[k % len(PALETTE)], **styles[c.style])[0]
             for k, c in enumerate(chart.curves)]
    if chart.log_x:
        axes.set_xscale("log")
    if chart.log_y:
        axes.set_yscale("log")
    if chart.y_min is not None:
        axes.set_ylim(bottom=chart.y_min)
    if chart.x_range:
        axes.set_xlim(*chart.x_range)
    if drawn:
        key = axes.legend(drawn, [clean(c.name) for c in chart.curves], fontsize=7, loc="best", ncol=2 if len(drawn) > 6 else 1)
        for name in key.get_texts():
            name.set_parse_math(False)


def picture(charts: Sequence[Chart], example: str = "") -> bytes:
    """The charts of a report as one PNG file."""
    with ONE_AT_A_TIME:
        figure = Figure(figsize=(8 * len(charts), 5), dpi=200)
        for k, chart in enumerate(charts, 1):
            draw(figure.add_subplot(1, len(charts), k), chart)
        figure.tight_layout(rect=(0, 0, 1, 0.95 if example else 1))
        if example:
            figure.text(0.5, 0.965, example, fontsize=8, ha="center", weight="bold", color=MARK, parse_math=False)
        out = BytesIO()
        figure.savefig(out, format="png")
        return out.getvalue()


# ---------------------------------------------------------------------------
# the report of one test
# ---------------------------------------------------------------------------

def logo(page: Pages, path: Any) -> None:
    if path is None:
        return
    try:
        axes = page.figure.add_axes((LEFT, 0.88, 0.14, 0.09))
        axes.axis("off")
        axes.imshow(matplotlib.image.imread(str(path)))
    except Exception as e:                  # the report is right without it
        LOG.warning("the logo could not be placed in the report: %s", e)


def title(page: Pages, words: str) -> None:
    lines = wrap(words, TITLE_BAND[1] - TITLE_BAND[0], 10.5, True)
    page.text(0.5, 0.965, "\n".join(lines), 10.5, ha="center", va="top", weight="bold", multialignment="center")


def project(page: Pages, rows: Sequence[Sequence[Tuple[str, str]]]) -> None:
    """The project block: on each line a name and its value on the left, and another on the right."""
    for i, pair in enumerate(rows):
        for (label, words), at, value, wide in zip(pair, (0.20, 0.58), (0.31, 0.68), (0.26, 0.28)):
            y = 0.86 - i * 0.028
            page.text(at, y, label, 8, weight="bold")
            size, lines = next((size, lines) for size in (8, 6, 4.5, 3) if (lines := wrap(words, wide, size)) and (len(lines) * size <= 12 or size == 3))
            page.text(value, y, "\n".join(lines), size, linespacing=1.05)                         # a long name is made smaller, never cut


def short_heading(name: str) -> Callable[[Pages], float]:
    """Only a line, so there is more room on the page."""
    def draw_it(page: Pages) -> float:
        page.text(LEFT, 0.955, " ".join(wrap(name, 0.7, 7.5)[:1]), 7.5, color="#444444")
        return 0.93
    return draw_it


def audit(page: Pages, a: Audit) -> None:
    """The audit pages start on a page of their own after the report."""
    page.new()
    for n, part in enumerate(a.parts):
        page.need(0.10)
        page.words(part.heading, 8.5 if n else 11, bold=True, italic=False, color="#1f4e79" if n else "black", after=0.004)
        for name, said in part.lines:
            page.entry(name, said)
        for name, t in part.tables:
            page.need(0.10)
            page.y -= 0.006
            page.words(name, 7.5, bold=True, italic=False, color="black", after=0.003)
            page.table(t, exact=True)
        page.y -= 0.012


def numbered(page: Pages, a: Optional[Audit]) -> None:
    """The number of each page, and the ID of the report, so a loose page can be put back where it belongs."""
    for n, page.figure in enumerate(page.figures, 1):
        page.text(LEFT + WIDE, 0.02, f"Page {n} of {len(page.figures)}", 7, ha="right", color="#555555")
        if a:
            page.text(LEFT, 0.02, f"Report ID: {a.id}", 7, color="#555555")


def _heading(report: Report) -> Callable[[Pages], float]:
    def draw_it(page: Pages) -> float:
        logo(page, report.logo)
        title(page, report.title)
        project(page, report.block)
        return START
    return draw_it


def write(report: Report) -> bytes:
    with ONE_AT_A_TIME:
        page = Pages(report.title, _heading(report), report.footer, report.example)

        def notes():
            if report.criteria:
                page.words(f"{report.criteria[0]}: {report.criteria[1]:g}", 8, italic=False, color="black")
            for n in report.notes:
                page.words(n)
        if len(lines_of(report.table)) <= PAGINATE_ROWS:
            page.table(report.table)
            notes()
            page.charts(report.charts)
        else:
            notes()
            page.charts(report.charts)
            page.new()
            page.table(report.table)
        if report.audit:
            page.heading = short_heading(f"{report.name} report: {report.project['project']}")
            audit(page, report.audit)
            numbered(page, report.audit)
        return page.finished()
