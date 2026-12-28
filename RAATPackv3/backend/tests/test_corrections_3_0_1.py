"""The two mistakes corrected in 3.0.1. In both, version 3 did not do what version 2 does.

1. Dynamic Modulus with a file missing: a target temperature left blank was read as 0 °C (32 °F) and
   averaged in, and an empty replicate moved the temperatures of the one after it. Version 2 ties each
   temperature to its own file, and leaves a blank out.
2. Hamburg: version 2 prints "Max rut" when the calculated rut is not between 0 and 20 mm
   (HAMfinder.m, lines 514 to 521). Version 3 printed the number, and its report did not say when a test
   had stopped early and the rut was only an estimate.
"""
import itertools

import numpy as np
import openpyxl
import pytest
from fastapi.testclient import TestClient

from raatpack.api import analysis
from raatpack.api.app import create_app
from raatpack.api.state import LoadedFile
from raatpack.config import samples
from raatpack.equations import hamburg
from raatpack.io import ipc
from raatpack.reports import builders, excel, pdf

# ---------------------------------------------------------------------------
# Dynamic Modulus with a file missing
# ---------------------------------------------------------------------------

TEMPS = (4.0, 20.0, 45.0)
FAHRENHEIT = [39.0, 68.0, 113.0]
FULL = [[True] * 3 for _ in range(3)]


@pytest.fixture(scope="module")
def dm():
    """The sample set, and a function that assigns part of it. A gap is None, or a typed temperature."""
    client = TestClient(create_app())
    st = client.post("/api/dm/samples").json()
    slots = st["assignment"]["slots"]

    def table(layout, typed=False):
        r = client.put("/api/dm/ampt/assign", json=dict(
            slots=[[f if use else None for f, use in zip(files, row)] for files, row in zip(slots, layout)],
            target_temps_c=[[t if use or typed else None for t, use in zip(TEMPS, row)] for row in layout]))
        assert r.status_code == 200, r.text
        return r.json()["avg"]

    def e_star_at_1_hz():
        r = client.post("/api/dm/run", json={"curves": ["ea"], "ref_temp_c": 20.0, "temp_source": "target"}).json()
        c = r["curves"]["ea"]
        return c["grid_y"][int(np.argmin(np.abs(np.log10(c["grid_x"]))))]

    table.e_star_at_1_hz = e_star_at_1_hz
    return table


def without(*gaps):
    return [[(i, j) not in gaps for j in range(3)] for i in range(3)]


def temperatures(avg):
    return sorted({r["target_temp_f"] for r in avg["rows"]})


@pytest.mark.parametrize("gap", list(itertools.product(range(3), range(3))))
def test_a_blank_temperature_is_left_out(dm, gap):
    blank = dm(without(gap))
    assert temperatures(blank) == FAHRENHEIT
    assert blank["rows"] == dm(without(gap), typed=True)["rows"], "typing the temperature must make no difference"


def test_the_master_curve_does_not_move(dm):
    """One 45 °C file missing used to give 307,208 psi with the box blank, and 776,006 with it typed in."""
    layout = without((1, 2), (2, 0), (2, 1), (2, 2))
    dm(layout)
    blank = dm.e_star_at_1_hz()
    dm(layout, typed=True)
    assert blank == dm.e_star_at_1_hz()
    assert blank == pytest.approx(776006, rel=0.02)


@pytest.mark.parametrize("empty", [0, 1, 2])
def test_an_empty_replicate_does_not_move_the_others(dm, empty):
    layout = without((empty, 0), (empty, 1), (empty, 2))
    blank = dm(layout)
    assert temperatures(blank) == FAHRENHEIT
    assert blank["rows"] == dm(layout, typed=True)["rows"]


def test_the_temperature_stays_with_its_file_when_the_first_replicate_is_empty(dm):
    """Replicate 2 keeps its own typed temperatures, also when they are not those of replicate 1."""
    layout = without((0, 0), (0, 1), (0, 2), (1, 2))
    assert temperatures(dm(layout)) == FAHRENHEIT


def test_a_temperature_that_nobody_tested_is_left_out(dm):
    assert temperatures(dm(without((0, 2), (1, 2), (2, 2)))) == FAHRENHEIT[:2]


def test_a_full_set_is_what_it_was(dm):
    assert dm(FULL)["rows"] == dm(FULL, typed=True)["rows"]
    assert temperatures(dm(FULL)) == FAHRENHEIT


# ---------------------------------------------------------------------------
# Hamburg
# ---------------------------------------------------------------------------

SET = samples.get("hamburg")
FILES = SET.specimens()


def loaded(stop=None, file=0, scale=1.0, right_scale=None, picks=None) -> LoadedFile:
    """A sample file, cut short after pass `stop`, with its ruts made larger or smaller."""
    d = ipc.read_hamburg(SET.file_path(FILES[file]))
    for side, by in (("left", scale), ("right", scale if right_scale is None else right_scale)):
        cycles = np.asarray(getattr(d, f"cycles_{side}"), float)
        used = cycles <= (stop or np.inf)
        setattr(d, f"cycles_{side}", cycles[used])
        setattr(d, side, np.asarray(getattr(d, side), float)[used] * by)
    lf = LoadedFile("f1", FILES[file].name, "", None, d, FILES[file].specimen_id, picks=picks or {})
    analysis.run_file("hamburg", lf, {})
    assert lf.error is None
    return lf


def reported(lf):
    r = analysis.result_dict("hamburg", lf)
    return [r[k]["max_rut_mm"] for k in ("left", "right", "average")]


def calculated(lf):
    return lf.result.left.max_rut_mm, lf.result.right.max_rut_mm


@pytest.mark.parametrize("file", [0, 1])
def test_a_complete_test_is_reported_as_before(file):
    lf = loaded(file=file)
    left, right = calculated(lf)
    assert reported(lf) == [left, right, (left + right) / 2]
    assert not lf.result.left.extrapolated and not lf.result.right.extrapolated, \
        "a complete test ends at pass 19,998, because two readings are left out. It is not an estimate"
    assert analysis.curve_payload("hamburg", lf)["extrapolated_from"] is None
    assert builders.build("hamburg", [lf], {}, {}, None).notes == []


def test_a_rut_below_zero_reads_max_rut():
    lf = loaded(stop=14000)
    assert calculated(lf)[0] < 0
    assert reported(lf)[0] == "Max rut" and reported(lf)[2] == "Max rut"


def test_a_rut_of_20_mm_or_more_reads_max_rut():
    lf = loaded(scale=6)
    assert calculated(lf)[0] > 20
    assert reported(lf) == ["Max rut"] * 3


def test_the_right_wheel_is_checked_as_version_2_does():
    """Version 2 looks at the left wheel for the 20 mm check of the right one. Kept, and said in a note."""
    lf = loaded(right_scale=20)
    left, right = calculated(lf)
    assert right > 20 and reported(lf) == [left, right, (left + right) / 2]
    lf = loaded(right_scale=-1)
    assert reported(lf) == [calculated(lf)[0], "Max rut", "Max rut"]


def test_an_early_stop_is_an_estimate_and_is_marked():
    lf = loaded(stop=18000)
    measured = float(np.max(lf.data.left))
    w = analysis.result_dict("hamburg", lf)
    assert w["left"]["extrapolated"] and w["right"]["extrapolated"]
    assert w["left"]["max_rut_mm"] == calculated(lf)[0], "the number is version 2's, and it stays"
    assert w["left"]["measured_rut_mm"] == measured
    notes = [n for n in builders.build("hamburg", [lf], {}, {}, None).notes if not n.startswith("PROVISIONAL")]
    assert notes == w["notes"] and len(notes) == 2
    assert notes[0].startswith("Left wheel") and "18,000" in notes[0] and f"{measured:.2f} mm" in notes[0]
    assert analysis.curve_payload("hamburg", lf)["extrapolated_from"] == 18000


def test_a_rut_from_picked_slopes_is_measured_and_not_marked():
    lf = loaded(stop=18000, picks={"strip_left": 15000.0, "creep_left": 5000.0})
    assert lf.result.left.manual and not lf.result.left.extrapolated
    assert lf.result.right.extrapolated
    assert reported(lf)[0] == float(np.max(lf.data.left))


def summary(path):
    ws = openpyxl.load_workbook(path)["Summary"]
    return {row[0]: list(row[1:5]) for row in ws.iter_rows(min_row=6, values_only=True) if row[0]}


def test_the_reports_say_max_rut_and_why(tmp_path):
    lf = loaded(stop=14000)
    spec = builders.build("hamburg", [lf], {}, {}, None)
    assert [r["max_rut_mm"] for r in spec.rows] == reported(lf)[:2]
    rows = summary(excel.write_report(spec, tmp_path / "r.xlsx"))
    assert rows["Left"][0] == rows["Average"][0] == "Max rut"
    assert rows["Std Dev"][0] is None and rows["COV (%)"][0] is None
    assert rows["Average"][1].startswith("=IFERROR(AVERAGE("), "the other columns keep their averages"
    assert all(note in rows for note in spec.notes)
    head, body = pdf._table_rows(spec)
    by_name = {b[0]: b[1:] for b in body}
    assert by_name["Average"][0] == "Max rut" and by_name["Std Dev"][0] == by_name["COV (%)"][0] == ""
    assert by_name["Average"][1] != ""


def test_the_notes_stay_on_the_page(tmp_path):
    """Measured as the PDF file sets them: the letters on the screen are narrower."""
    from matplotlib.backends.backend_pdf import PdfFile, RendererPdf
    spec = builders.build("hamburg", [loaded(stop=14000)], {}, {}, None)
    fig = pdf.plt.figure(figsize=(11, 8.5))
    pdf._notes(fig, spec, 0.5)
    page = PdfFile(str(tmp_path / "r.pdf"))
    page.newPage(11 * 72, 8.5 * 72)
    renderer = RendererPdf(page, 72, 8.5, 11)
    ends = [0.04 * 11 * 72 + renderer.get_text_width_height_descent(t.get_text(), t.get_fontproperties(), False)[0]
            for t in fig.texts]
    page.close()
    assert len(ends) == 4 and max(ends) <= 0.96 * 11 * 72
    assert " ".join(t.get_text() for t in fig.texts) == " ".join(spec.notes), "nothing is lost"
    pdf.plt.close(fig)


def test_one_max_rut_is_enough_for_the_average(tmp_path):
    """The other wheel's number alone must not pass for the average of both."""
    spec = builders.build("hamburg", [loaded(right_scale=-1)], {}, {}, None)
    assert summary(excel.write_report(spec, tmp_path / "r.xlsx"))["Average"][0] == "Max rut"
    assert [b for b in pdf._table_rows(spec)[1] if b[0] == "Average"][0][1] == "Max rut"


@pytest.mark.parametrize("file", [0, 1])
def test_the_report_of_a_complete_test_has_its_averages(tmp_path, file):
    spec = builders.build("hamburg", [loaded(file=file)], {}, {}, None)
    rows = summary(excel.write_report(spec, tmp_path / "r.xlsx"))
    assert rows["Average"][0].startswith("=IFERROR(AVERAGE(") and rows["Std Dev"][0].startswith("=IFERROR(STDEV(")


def test_the_words_reach_the_screen():
    from raatpack.api.state import Workspace
    row = analysis.results_table("hamburg", Workspace("hamburg", [loaded(stop=14000)]))["rows"][0]
    assert row["left"]["max_rut_mm"] == "Max rut" and row["notes"]
