"""The PDF report and the chart pictures of each test, against the Excel report (SPEC A-7, A-2, D-2, plan task 44)."""
import io
import re
import threading
from decimal import ROUND_HALF_UP, Decimal

import openpyxl
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from PIL import Image

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, exclusions, settings
from raatpack4.reports import builders, excel, pdf, spec
from scripts.shorten_hamburg import shorten

TYPED = {"date": "24 Dec 2026", "technician": "Sam"}
VOIDS = (7.1, 6.85, 7.4, 6.9, 7.25, 7.05)


def as_excel_shows(cell):
    """A cell as it is on the screen of Excel, from its value and its format."""
    if cell.value is None or isinstance(cell.value, str):
        return cell.value or ""
    form, star = re.fullmatch(r'([^"]*)(?:"(†)")?', cell.number_format).groups()
    if form.endswith("E+00"):
        said = f"{Decimal(repr(cell.value)):.{len(form) - 6}E}"
        said = re.sub(r"E([+-])(\d)$", r"E\g<1>0\2", said)
    else:
        said = str(Decimal(repr(cell.value)).quantize(Decimal(form if "." in form else "1"), ROUND_HALF_UP))
    return said + (star or "")


def squeezed(words):
    """Without spaces, because a long heading is on more than one line."""
    return re.sub(r"\s", "", "".join(words))


def compare(report, read_pdf):
    """Everything in the Excel report is in the PDF: the table cell by cell in the same order, the notes and the project."""
    ws = openpyxl.load_workbook(io.BytesIO(excel.write(report)), data_only=True)["Summary"]
    pages = read_pdf(pdf.write(report))
    said = squeezed(w for page in pages for *_, w in page)
    columns, rows = len(report.table.columns) + 1, len(report.table.every) + (3 if report.table.statistics else 0)
    grid = [[as_excel_shows(ws.cell(row=r, column=c)) for c in range(1, columns + 1)] for r in range(6, 7 + rows)]
    assert all(row[0] for row in grid) and squeezed(v for row in grid for v in row) in said
    for r in range(7 + rows, ws.max_row):
        if ws.cell(row=r, column=1).value and not report.criteria:
            assert squeezed(ws.cell(row=r, column=1).value) in said
    for r in (2, 3, 4):
        for c in range(1, columns + 4):
            assert squeezed(str(ws.cell(row=r, column=c).value or "")) in said
    assert squeezed(report.title) in said and all(squeezed(c.title) in said and squeezed(c.x_label) in said for c in report.charts)
    return pages


# ---- the same numbers as the Excel report ----

ONE_FILE = [(t, (i,)) for t in ("apa", "hamburg", "beam") for i in range(len(v3_samples.get(t).specimens()))]
CASES = [(t, tuple(range(len(v3_samples.get(t).specimens())))) for t in catalog.READY if t not in ("apa", "hamburg", "beam")] + ONE_FILE


@pytest.mark.parametrize("test, which", CASES, ids=[f"{t} {'-'.join(str(i + 1) for i in w)}" for t, w in CASES])
def test_the_numbers_are_those_of_the_excel_report(mix, load, read_pdf, test, which):
    saved = [load(test, i, voids=VOIDS[i], temperature_c=25) for i in which]
    pages = compare(builders.of_test(*mix, test, [r["id"] for r in saved], TYPED), read_pdf)
    assert len(pages) == 1, "version 3's reports of these files have one page"


def test_estimates_and_left_out_samples(mix, load, read_pdf, tmp_path):
    s = v3_samples.get("hamburg")
    r = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 17000), temperature_c=50)
    said = squeezed(w for page in compare(builders.of_test(*mix, "hamburg", [r["id"]], TYPED), read_pdf) for *_, w in page)
    assert f"{r['values']['left']['max_rut_mm']:.2f}†" in said and "†Estimatedbeyondtheendofthetest." in said and "Deepestmeasuredrut:" in said
    stopped = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "early.xlsx", 9000), temperature_c=50)
    assert "AverageMaxrut" in squeezed(w for page in compare(builders.of_test(*mix, "hamburg", [stopped["id"]], TYPED), read_pdf) for *_, w in page)
    saved = [load("scb", i, temperature_c=25) for i in range(3)]
    exclusions.leave_out(*mix, saved[1]["id"], "", "Ann", "Cracked while cutting")
    said = squeezed(w for page in compare(builders.of_test(*mix, "scb", [r["id"] for r in saved], TYPED), read_pdf) for *_, w in page)
    assert "SCBDemoFile2.xlsx(leftout)" in said and "Leftoutoftheaverage:Crackedwhilecutting(Ann," in said


def test_the_criteria_of_ideal_ct(mix, load, read_pdf):
    [page] = read_pdf(pdf.write(builders.of_test(*mix, "ideal_ct", [load("ideal_ct", 0)["id"]], {**TYPED, "criteria": 70.0})))
    assert "CT Index criteria: 70" in [w for *_, w in page]


# ---- nothing runs off the page ----

def inside(pages):
    for page in pages:
        for x, y, size, words in page:
            assert x >= 0 and y >= 10 and x / 792 + pdf.width(words, size) <= 1.005, words


def test_long_notes_and_names_go_on(mix, load, read_pdf):
    """Version 3 let a long note run off the side of the page, and many notes off the bottom."""
    library, mix_id = mix
    library.change_mix(mix_id, "Sam", {"project": "A very long project name " * 8, "name": "N" * 200})
    r = load("scb", 0)
    report = builders.of_test(*mix, "scb", [r["id"]], TYPED)
    report.notes += [f"Note {n}: " + "every word of it has to be there, " * (n % 7 + 1) for n in range(60)]
    report.table.rows[0].name = "A_file_name_without_any_space_" * 6 + ".xlsx"
    pages = compare(report, read_pdf)
    inside(pages)
    assert len(pages) > 2 and all("This report was developed using" in page[-1][-1] or any("This report was developed using" in w for *_, w in page) for page in pages)


def test_a_long_table_goes_on_with_its_headings(mix, load, read_pdf):
    report = builders.of_test(*mix, "scb", [load("scb", 0)["id"]], TYPED)
    [row], report.charts[0].curves[0].name = report.table.rows, "SCB · 1"
    report.table.rows = [builders.Row(f"SCB · {n}", row.values) for n in range(1, 81)]
    pages = read_pdf(pdf.write(report))
    inside(pages)
    on = [[w for *_, w in page if re.fullmatch(r"SCB · \d+", w)] for page in pages]
    assert on[0] == ["SCB · 1"], "the chart is first, as in version 2, with the sample in its legend"
    assert sum(on[1:], []) == [f"SCB · {n}" for n in range(1, 81)] and len(pages) == 4
    assert all(sum(w == "Specimen ID" for *_, w in page) == 1 for page in pages[1:])


def test_the_title_stays_clear_of_the_logo(mix, load, read_pdf, tmp_path):
    """The correction in the lab's copy of version 3: a long title is wrapped, measured with the real font."""
    library, _ = mix
    data = io.BytesIO()
    Image.new("RGB", (400, 100), "#cc0033").save(data, "PNG")
    settings.set_logo(library.folder, data.getvalue())
    report = builders.of_test(*mix, "scb", [load("scb", 0)["id"]], TYPED)
    made = pdf.write(report)
    assert report.logo and b"/Subtype /Image" in made
    [page] = read_pdf(made)
    lines = [(x, w) for x, y, _, w in page if y > 612 * 0.9]
    assert len(lines) >= 2 and " ".join(w for _, w in lines) == report.title and all(x >= 0.2 * 792 for x, _ in lines)


# ---- words are words ----

def test_signs_in_names_stay_as_they_are(mix, load, read_pdf):
    """matplotlib reads "$x$" as a formula, and leaves a name that starts with "_" out of the legend."""
    report = builders.of_test(*mix, "scb", [load("scb", 0)["id"]], {**TYPED, "technician": "Sam $x$ \\frac_{1}"})
    report.table.rows[0].name = report.charts[0].curves[0].name = "_mix $5$ ≤ 7 °C"
    [page] = read_pdf(pdf.write(report))
    said = [w for *_, w in page]
    assert "Sam $x$ \\frac_{1}" in said and said.count("_mix $5$ ≤ 7 °C") == 2
    assert pdf.picture(report.charts).startswith(b"\x89PNG")


# ---- charts as pictures ----

def test_the_picture_of_a_chart(mix, load):
    report = builders.of_test(*mix, "scb", [load("scb", i)["id"] for i in range(2)], TYPED)
    picture = Image.open(io.BytesIO(pdf.picture(report.charts))).convert("RGB")
    assert picture.size == (1600, 1000)
    seen = {c for n, c in picture.getcolors(1 << 24) if n > 300}
    assert {tuple(bytes.fromhex(c[1:])) for c in spec.PALETTE[:2]} <= seen


@pytest.mark.parametrize("test", ["beam", "hamburg", "apa"])
def test_nothing_of_a_chart_is_off_the_page(mix, load, test):
    """The numbers on a logarithmic axis were larger than the others and pushed the axis label off the page."""
    page = pdf.Pages("Report", lambda _: 0.76, "")
    page.charts(builders.of_test(*mix, test, [load(test, 0)["id"]], TYPED).charts)
    drawn = FigureCanvasAgg(page.figure).get_renderer()
    for axes in page.figure.axes:
        box = axes.get_tightbbox(drawn)
        edge = 0.01 * page.figure.bbox.x1               # a printer cuts off what is right at the edge
        assert box.x0 >= edge and box.y0 >= edge and box.x1 <= page.figure.bbox.x1 - edge and box.y1 <= page.figure.bbox.y1 - edge
    left, *right = page.figure.axes
    assert not right or left.get_tightbbox(drawn).x1 <= right[0].get_tightbbox(drawn).x0


def test_two_reports_at_the_same_time(mix, load, read_pdf):
    reports = [builders.of_test(*mix, t, [load(t, 0)["id"]], TYPED) for t in ("scb", "dct", "bond", "htidt")]
    alone, made = [read_pdf(pdf.write(r)) for r in reports], {}
    threads = [threading.Thread(target=lambda k=k, r=r: made.__setitem__(k, pdf.write(r))) for k, r in enumerate(reports)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert [read_pdf(made[k]) for k in range(4)] == alone
