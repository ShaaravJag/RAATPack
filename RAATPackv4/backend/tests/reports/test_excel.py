"""The Excel and CSV report of each test, against the ones version 3 makes (SPEC A-7, A-4, D-2, plan task 43)."""
import csv
import io
import re
import statistics
import textwrap
from datetime import datetime

import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, conditions, exclusions, runs
from raatpack4.library.errors import LibraryError
from raatpack4.reports import audit, builders, excel, table
from scripts.shorten_hamburg import shorten

VOIDS = (7.1, 6.84, 7.4, 6.9, 7.26, 7.04)      # typed in, because the sample files come without
TYPED = {"date": "24 Dec 2026", "technician": "Sam"}
PROJECT = {"project": "Route 1", "mix_type": "12.5M64", "institution": "Rutgers Asphalt Pavement Laboratory", **TYPED}
UNDER = {"apa": {"temperature_c": 64, "hose_pressure_psi": 100, "wheel_load_lb": 100}, "beam": {"temperature_c": 15}}
# Version 2 made one report for each file of these tests, and so do versions 3 and 4.
ONE_FILE = [(t, (i,)) for t in ("apa", "hamburg", "beam") for i in range(len(v3_samples.get(t).specimens()))]
CASES = [(t, tuple(range(len(v3_samples.get(t).specimens())))) for t in catalog.READY if t not in ("apa", "hamburg", "beam")] + ONE_FILE


def cells(data, values=False):
    """Everything in a workbook: the value and the format of each cell that is not empty."""
    book = openpyxl.load_workbook(io.BytesIO(data), data_only=values)
    return {ws.title: {c.coordinate: (c.value, c.number_format) for row in ws.iter_rows() for c in row if c.value is not None} for ws in book.worksheets}


def row_of(place):
    return int(place.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))


def same(value):
    """openpyxl writes 16 digits of a number, where the library keeps all 17."""
    return pytest.approx(value, rel=1e-15, abs=0)


def words(sheet):
    return [v for v, _ in sheet.values() if isinstance(v, str)]


def made(mix, test, chosen, **typed):
    return excel.write(builders.of_test(*mix, test, [r["id"] for r in chosen], {**TYPED, **typed}))


# ---- against version 3 ----

@pytest.mark.parametrize("test, which", CASES, ids=[f"{t} {'-'.join(str(i + 1) for i in w)}" for t, w in CASES])
def test_every_cell_is_version_3s(mix, load, version_3, test, which):
    under = UNDER.get(test, {"temperature_c": 25})
    saved = [load(test, i, voids=VOIDS[i], **under) for i in which]
    project = {**PROJECT, "test_temp": f"{under['temperature_c']}" + ("C" if test != "apa" else "")}       # version 3 adds the C itself in the line under an APA table
    excel_3, csv_3 = version_3(test, {i: (r["label"], VOIDS[i]) for i, r in zip(which, saved)}, project, {"hose_pressure": "100", "wheel_load": "100"} if test == "apa" else {})
    report = builders.of_test(*mix, test, [r["id"] for r in saved], TYPED)
    audit.attach(*mix, report, "Sam", datetime.now().astimezone())

    old, new = cells(excel_3), cells(excel.write(report))
    assert new.pop("Audit") and list(old) == list(new) and old.keys() - {"Summary"} and all(old[k] == new[k] for k in old if k != "Summary")
    old, new = old["Summary"], new["Summary"]
    if test == "apa":
        assert old.pop("C4")[0] == "64" and new.pop("C4")[0] == "64C"
    # Version 3 shows the COV of a slope as 5.27E+01. Version 2's reports and version 3's own PDF say 52.7.
    slopes = [at for at, (v, form) in old.items() if str(v).endswith('*100,"")') and form == "0.00E+00"]
    assert len(slopes) == {"cold_scb": 1, "hamburg": 2}.get(test, 0)
    old.update({at: (old[at][0], "0.0") for at in slopes})
    # Version 4's notes come right after the table and version 3's notes, and only push the line at the bottom down.
    bottom = max(old, key=row_of)
    line = old.pop(bottom)
    added = {row_of(at): v for at, (v, _) in new.items() if at not in old}
    assert {at: v for at, v in new.items() if at in old} == old
    assert added.pop(row_of(bottom) + len(added) - 1) == line[0] and all(isinstance(v, str) for v in added.values())
    table_ends = excel.TOP + len(which) + 3 * (test not in ("apa", "beam")) + (test == "hamburg")
    first = max(table_ends + 2, max(map(row_of, old)) + 1)
    assert sorted(added) == list(range(first, first + len(added)))

    old, new = (list(csv.reader(io.StringIO(data.decode("utf-8-sig")))) for data in (csv_3, table.write(report)))
    assert [row[:len(old[0])] for row in new] == old and new[0][len(old[0]):] in ([], ["Notes"])


def test_a_half_is_rounded_as_excel_shows_it(mix, load, version_3):
    """6.85 % has one decimal in a report. Excel shows 6.9. Version 3's CSV and PDF said 6.8, because Python keeps 6.85 a little below the half."""
    saved = load("scb", 0, voids=6.85)
    _, old = version_3("scb", {0: (saved["label"], 6.85)}, PROJECT)
    new = table.write(builders.of_test(*mix, "scb", [saved["id"]], TYPED))
    assert [data.decode("utf-8-sig").splitlines()[1].split(",")[1] for data in (old, new)] == ["6.8", "6.9"]


# ---- how Excel shows it (each of these went wrong in Excel itself) ----

@pytest.mark.parametrize("test, which", [(t, w) for t, w in CASES if w[0] == 0], ids=lambda v: v if isinstance(v, str) else "")
def test_excel_can_show_all_of_it(mix, load, test, which):
    saved = [load(test, i, voids=VOIDS[i], **UNDER.get(test, {"temperature_c": 25})) for i in which]
    report = builders.of_test(*mix, test, [r["id"] for r in saved], TYPED)
    looks_right(report, excel.write(report))


def looks_right(report, data):
    ws = openpyxl.load_workbook(io.BytesIO(data))["Summary"]
    assert len(ws._charts) == len(report.charts) > 0
    for drawn, chart in zip(ws._charts, report.charts):
        assert drawn.title.overlay is drawn.x_axis.title.overlay is drawn.y_axis.title.overlay is drawn.legend.overlay is False      # no words over the numbers of an axis
        assert drawn.varyColors is False                                    # else one curve gets a line in the legend for each of its readings
        colors = [(s.marker.graphicalProperties if s.marker.symbol else s.graphicalProperties.line).solidFill.srgbClr for s in drawn.series]
        assert [f"#{c}".lower() for c in colors] == chart.colors
        assert len({(c, s.style) for c, s in zip(colors, chart.curves) if not s.color}) == sum(not c.color for c in chart.curves)
        if any(c.style == "marker" and len(c.x) > 200 for c in chart.curves):       # Excel draws points over every line, and hundreds of them hide the trendline
            assert not any(s.marker.symbol or s.graphicalProperties.line.noFill for s in drawn.series)
            assert [c.style for c in chart.curves] == ["marker", "dashed"]          # the trendline comes last, so it is on top
    # Excel cuts off what does not fit in a row that has a height.
    [title] = [c for c in ws[1] if c.value]
    assert ws.row_dimensions[1].height >= 16 * len(textwrap.wrap(title.value, 4 * excel.WIDTH))
    assert ws.row_dimensions[excel.TOP].height >= excel.LINE * max(len(textwrap.wrap(c.value, excel.WIDTH)) for c in ws[excel.TOP][1:] if c.value)
    assert ws["B4"].value == "Test Temperature:" and ws.column_dimensions["B"].width >= len(ws["B4"].value)


# ---- the averages ----

def test_the_stored_averages_are_what_excel_works_out(mix, load):
    """A preview shows the stored value and Excel its own. Both have to be the average of the cells above."""
    saved = [load("scb", i, voids=VOIDS[i], temperature_c=25) for i in range(4)]
    data = made(mix, "scb", saved)
    formulas, now = cells(data)["Summary"], cells(data, values=True)["Summary"]
    for column in "BCDEFGH":
        above = [now[f"{column}{r}"][0] for r in range(7, 11)]
        mean, sd = statistics.mean(above), statistics.stdev(above)
        assert [now[f"{column}{r}"][0] for r in (11, 12, 13)] == pytest.approx([mean, sd, 100 * sd / mean], rel=1e-12, abs=1e-12)
        assert [formulas[f"{column}{r}"][0] for r in (11, 12, 13)] == [f'=IFERROR(AVERAGE({column}7:{column}10),"")', f'=IFERROR(STDEV({column}7:{column}10),"")', f'=IFERROR({column}12/{column}11*100,"")']
    assert [now[f"H{r}"][0] for r in range(7, 11)] == same([r["values"]["flexibility_index"] for r in saved])


def test_a_column_without_numbers_has_no_average(mix, load):
    now = cells(made(mix, "scb", [load("scb", 0)]), values=True)["Summary"]                 # no air voids, and a single sample has no standard deviation
    assert "B8" not in now and now["H8"][0] == now["H7"][0] and "H9" not in now and "H10" not in now


# ---- samples that are chosen or left out ----

def test_only_the_chosen_samples_are_in_it_and_it_says_which_are_not(mix, load, put):
    saved = [load("scb", i, used=[put("SCB", str(i + 1), VOIDS[i])], temperature_c=25) for i in range(3)]
    sheet = cells(made(mix, "scb", [saved[2], saved[0]]), values=True)
    summary = sheet["Summary"]
    assert [summary[f"A{r}"][0] for r in range(7, 12)] == ["SCB · 1", "SCB · 3", "Average", "Std Dev", "COV (%)"]
    assert summary["H9"][0] == pytest.approx((saved[0]["values"]["flexibility_index"] + saved[2]["values"]["flexibility_index"]) / 2)
    assert "This report has 2 of the 3 samples that were tested in this way. Not in it: SCB · 2." in words(summary)
    assert "Air voids: of the cut samples." in words(summary) and "Conditions: 25 °C." in words(summary)
    assert {at[0] for at in sheet["Sample Data"]} == {"A", "B", "D", "E"}
    assert not any("samples that were tested" in w for w in words(cells(made(mix, "scb", saved))["Summary"]))


def test_a_sample_left_out_is_under_the_average_with_its_reason(mix, load):
    saved = [load("scb", i, temperature_c=25) for i in range(3)]
    exclusions.leave_out(*mix, saved[1]["id"], "", "Ann", "Cracked while cutting")
    report = builders.of_test(*mix, "scb", [r["id"] for r in saved], TYPED)
    now = cells(excel.write(report), values=True)["Summary"]
    label = [r["label"] for r in saved]
    assert [now[f"A{r}"][0] for r in range(7, 13)] == [label[0], label[2], "Average", "Std Dev", "COV (%)", f"{label[1]} (left out)"]
    assert now["H9"][0] == pytest.approx(statistics.mean(saved[i]["values"]["flexibility_index"] for i in (0, 2))) and now["H12"][0] == same(saved[1]["values"]["flexibility_index"])
    [reason] = [w for w in words(now) if "Cracked" in w]
    assert reason.startswith(f"{label[1]}: Left out of the average: Cracked while cutting (Ann, 20")
    assert [c.name for c in report.charts[0].curves] == [label[0], label[2], f"{label[1]} (left out)"]
    lines = list(csv.reader(io.StringIO(table.write(report).decode("utf-8-sig"))))
    assert lines[0][-1] == "Notes" and [("Cracked while cutting" in line[-1]) for line in lines[1:]] == [False, False, True]


def test_samples_tested_in_different_ways_have_no_average(mix, load):
    saved = [load("scb", 0, temperature_c=25), load("scb", 1, temperature_c=10), load("scb", 2, temperature_c=25)]
    summary = cells(made(mix, "scb", saved))["Summary"]
    assert "Average" not in words(summary) and "There is no average, because these samples were not all tested in the same way." in words(summary)
    assert summary["C4"][0] == "10C, 25C"
    [conditions] = [w for w in words(summary) if w.startswith("Conditions: ")]
    assert conditions == f"Conditions: {saved[0]['label']} and {saved[2]['label']}: 25 °C; {saved[1]['label']}: 10 °C."
    exclusions.leave_out(*mix, saved[1]["id"], "", "Ann", "Wrong temperature")               # the others can be averaged
    assert "Average" in words(cells(made(mix, "scb", saved))["Summary"])


# ---- wheel tests ----

def test_an_estimated_rut_is_marked_wherever_it_is(mix, load, tmp_path):
    """D-2: an estimate always says so, with the deepest measured rut and the last pass."""
    s = v3_samples.get("hamburg")
    saved = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 17000), temperature_c=50)
    report = builders.of_test(*mix, "hamburg", [saved["id"]], TYPED)
    sheet = cells(excel.write(report), values=True)["Summary"]
    ruts = [saved["values"][side] for side in ("left", "right")]
    assert [sheet[f"B{r}"] for r in (7, 8)] == [(same(w["max_rut_mm"]), '0.00"†"') for w in ruts]
    assert [sheet[f"B{r}"][1] for r in (9, 10, 11)] == ['0.00"†"', '0.00"†"', "0.0"] and sheet["C7"][1] == "0.00E+00"
    said = words(sheet)
    assert said[said.index("† Estimated beyond the end of the test.") + 1].startswith("Left wheel: Estimated beyond the test: the last reading used is at pass 1")
    lines = list(csv.reader(io.StringIO(table.write(report).decode("utf-8-sig"))))
    for side, w, line in zip(("Left", "Right"), ruts, lines[1:]):
        assert f"{w['measured_rut_mm']:.2f} mm" in line[-1] and f"{w['last_pass']:,.0f}" in line[-1] and "Estimated beyond the test" in line[-1]
        assert any(n.startswith(f"{side} wheel: ") and f"{w['measured_rut_mm']:.2f} mm" in n for n in said)
        assert ("too low" in line[-1]) is (w["max_rut_mm"] < w["measured_rut_mm"])


def test_max_rut_is_never_averaged_away(mix, load, tmp_path):
    """Excel's own AVERAGE would skip the words and give the better wheel (F-1, D-9)."""
    s = v3_samples.get("hamburg")
    saved = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 9000), temperature_c=50)
    assert "Max rut" in [saved["values"][side]["max_rut_mm"] for side in ("left", "right")]
    for values in (False, True):
        sheet = cells(made(mix, "hamburg", [saved]), values=values)["Summary"]
        assert sheet["B9"][0] == "Max rut" and "B10" not in sheet and "B11" not in sheet
        assert isinstance(sheet["C9"][0], (float, str)) and sheet["C9"][0] != "Max rut"
    assert any("Deepest measured rut" in w for w in words(sheet))
    assert not any(w.startswith("†") for w in words(sheet)), "there is no number with that sign"


def test_a_wheel_that_is_left_out(mix, load):
    hamburg, apa = load("hamburg", 0, temperature_c=50), load("apa", 0, temperature_c=64)
    exclusions.leave_out(*mix, hamburg["id"], "left", "Ann", "Loose mold")
    exclusions.leave_out(*mix, apa["id"], "center", "Ann", "Hose burst")
    now = cells(made(mix, "hamburg", [hamburg]), values=True)["Summary"]
    assert [now[f"A{r}"][0] for r in range(7, 12)] == ["Right", "Average", "Std Dev", "COV (%)", "Left (left out)"]
    assert now["B8"][0] == same(now["B7"][0]) and now["B7"][0] == same(hamburg["values"]["right"]["max_rut_mm"]) and now["B11"][0] == same(hamburg["values"]["left"]["max_rut_mm"])
    assert any(w.startswith("Left wheel: Left out of the average: Loose mold (Ann, ") for w in words(now))
    now = cells(made(mix, "apa", [apa]), values=True)["Summary"]
    assert [now[f"{c}7"][0] for c in "CDF"] == same([apa["values"][k] for k in ("left_rut_mm", "center_rut_mm", "left_rut_mm")]) and "G7" not in now
    assert any("The middle wheel is left out of the average: Hose burst (Ann, " in w for w in words(now))


def test_the_samples_of_a_wheel_test_are_listed(mix, load, put):
    used = [put("HAM", "1", 6.9), put("HAM", "2", 7.2), put("LTOA HAM", "3", 7.0)]
    said = words(cells(made(mix, "hamburg", [load("hamburg", 0, used=used[:2], temperature_c=50)]))["Summary"])
    assert "Samples: HAM · 1, 62 mm, cut, 6.9%; HAM · 2, 62 mm, cut, 7.2%." in said and "Air voids: 7.05%, average of 2 cut samples." in said
    both = load("hamburg", 1, used=used, temperature_c=50)                 # nobody can say which rut belongs to the aged sample
    said = words(cells(made(mix, "hamburg", [both]))["Summary"])
    assert "Average" not in said and any(w.startswith("There is no average, because these files have aged and unaged samples") for w in said)


# ---- Cold SCB, points chosen by hand and doubtful files ----

def test_a_report_names_its_machine_files(mix, load, put):
    """The rows of a Hamburg report are called after the wheels, so without this nothing says which file it is about (M-1)."""
    one, two = load("hamburg", 0), load("hamburg", 1, used=[put("HAM", "1"), put("HAM", "2")])
    for run, name, note in ((one, "HAM Demo File 1.xlsx", "Machine file: HAM Demo File 1.xlsx."), (two, "HAM · 1, 2", "Machine file: HAM · 1, 2: HAM Demo File 2.xlsx.")):
        report = builders.of_test(*mix, "hamburg", [run["id"]], TYPED)
        assert note in words(cells(excel.write(report))["Summary"])
        lines = list(csv.reader(io.StringIO(table.write(report).decode("utf-8-sig"))))
        assert lines[0][-1] == "Notes" and [line[0] for line in lines[1:]] == ["Left", "Right"] and all(line[-1].startswith(name + ".") for line in lines[1:])
    scb = [load("scb", 0, used=[put("SCB", "1")]), load("scb", 1, used=[put("SCB", "2")])]
    assert "Machine files: SCB · 1: SCB Demo File 1.xlsx; SCB · 2: SCB Demo File 2.xlsx." in words(cells(made(mix, "scb", scb))["Summary"])


def test_a_tail_that_is_not_counted_is_named(mix, load):
    a, b = load("cold_scb", 1), load("cold_scb", 2)
    [a, _] = runs.change(*mix, a["id"], "Sam", {"tail": False})
    sheet = cells(made(mix, "cold_scb", [a, b]), values=True)["Summary"]
    said = words(sheet)
    assert "Fracture energy includes the extrapolated tail where the tail fit succeeded." in said and f"{a['label']}: Its fitted tail is not counted in its fracture energy." in said
    assert [sheet[f"K{r}"][0] for r in (7, 8)] == same([a["values"]["Gf_without_tail"], b["values"]["Gf_with_tail"]])
    [_, b] = runs.change(*mix, b["id"], "Sam", {"tail": False})
    assert "Fracture energy reported without the extrapolated tail." in words(cells(made(mix, "cold_scb", [a, b]))["Summary"])


def test_a_point_chosen_by_hand_and_an_old_air_void(mix, load, put):
    from raatpack4.library import samples
    sample = put("SCB", "1", 7.1)
    r = load("scb", 0, used=[sample])
    runs.change(*mix, r["id"], "Sam", {"picks": {"inflection": 2.266}, "trim_x": 0.05})
    samples.change(*mix, sample, "Sam", {"air_voids_pct": 7.3})
    said = words(cells(made(mix, "scb", [r]))["Summary"])
    assert "SCB · 1: Inflection point chosen at 2.266 mm." in said and "SCB · 1: Start of the curve trimmed at 0.050 mm." in said
    assert "SCB · 1: The air voids of SCB · 1 are now 7.3%. This result was saved with 7.1%." in said


def test_a_doubtful_file_says_so(mix, templates):
    """The wrong template can give numbers that look real."""
    s = v3_samples.get("ideal_ct")
    path = s.file_path(s.specimens()[0])
    wrong = templates.get("Default_-_IDEAL-CT")
    [r] = runs.load(*mix, "Sam", "ideal_ct", wrong, [(path.name, path.read_bytes())], [{"dimensions": {"thickness_mm": 62, "diameter_mm": 150}}])
    assert any("the file template is probably reading the wrong columns" in w for w in words(cells(made(mix, "ideal_ct", [r]))["Summary"]))


# ---- what is refused, and words that Excel would take for something else ----

def test_a_size_or_temperature_that_the_file_contradicts(mix, load):
    """The screens show both, so a report has to as well. HT-IDT files say 25 °C and how large the sample was."""
    wrong, right = load("htidt", 0, temperature_c=44), load("htidt", 1, temperature_c=25)
    said = conditions.written("htidt", "x.csv", (v3_samples.get("htidt").file_path(v3_samples.get("htidt").specimens()[0])).read_bytes())
    runs.change(*mix, wrong["id"], "Sam", {"dimensions": {"thickness_mm": said["thickness_mm"], "diameter_mm": 50}})
    notes = words(cells(made(mix, "htidt", [wrong]))["Summary"])
    assert f"{wrong['label']}: Diameter (mm): 50, the file says {said['diameter_mm']:.10g}." in notes and f"{wrong['label']}: Test temperature (°C): 44, the file says 25." in notes
    assert not any("Thickness" in n and "the file says" in n for n in notes), "nothing is said about a size that agrees"
    assert not any("Test temperature" in n for n in words(cells(made(mix, "htidt", [right]))["Summary"]) if n.startswith(right["label"]))


def test_a_wheel_test_that_ran_almost_to_the_end_agrees(mix, load, tmp_path):
    s = v3_samples.get("hamburg")
    whole, short = load("hamburg", 1, passes=20000), load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 17000), passes=20000)
    def about(run):
        return [n for n in words(cells(excel.write(builders.of_test(*mix, "hamburg", [run["id"]], TYPED)))["Summary"]) if "Planned passes" in n]
    assert about(whole) == [] and len(about(short)) == 1 and re.fullmatch(r".*Planned passes: 20,000, the file says 16,9\d\d\.", about(short)[0])


def test_a_report_never_has_other_numbers_than_the_saved_ones(mix, load, monkeypatch):
    r, real = load("scb", 0), runs._values
    monkeypatch.setattr(runs, "_values", lambda *a: {**real(*a), "flexibility_index": 1.0})
    with pytest.raises(LibraryError, match="gives different numbers than the saved ones, so no report was made"):
        made(mix, "scb", [r])


def test_what_is_refused(mix, load):
    a, b = load("hamburg", 0), load("hamburg", 1)
    for ids, message in (([], "Choose at least one"), ([a["id"], b["id"]], "is about one file"), (["no"], "no longer")):
        with pytest.raises(LibraryError, match=message):
            builders.of_test(*mix, "hamburg", ids, TYPED)


def test_a_file_that_could_not_be_calculated(mix, load):
    good, bad = load("scb", 0), load("scb", 1)
    runs.change(*mix, bad["id"], "Sam", {"dimensions": {"thickness_mm": None}})
    said = words(cells(made(mix, "scb", [good, bad]))["Summary"])
    assert f"Not included — these specimens could not be analysed: {bad['label']}." in said and bad["label"] not in said
    with pytest.raises(LibraryError, match="could not be calculated, so there is nothing to report"):
        made(mix, "scb", [bad])


def test_an_unconfirmed_result_says_so_in_version_3s_words(mix, load, monkeypatch):
    r = load("scb", 0)
    real = runs._values
    monkeypatch.setattr(runs, "_values", lambda *a: {**real(*a), "needs_pick": True})
    runs.change(*mix, r["id"], "Sam", {"dimensions": {"thickness_mm": 51}})
    [said] = [w for w in words(cells(made(mix, "scb", [r]))["Summary"]) if w.startswith("PROVISIONAL")]
    assert said == (f"PROVISIONAL: the automatic construction could not be determined for {r['label']}. The values shown for these specimens come from an automatic estimate that has "
                    "not been confirmed by the operator, and they are included in the statistics.")


def test_names_are_never_read_as_formulas(mix, load):
    library, mix_id = mix
    library.change_mix(mix_id, "Sam", {"project": "=1+1", "mix_type": "a\x07b"})
    sheet = cells(made(mix, "scb", [load("scb", 0)], technician="=HYPERLINK(1)"))["Summary"]
    book = openpyxl.load_workbook(io.BytesIO(made(mix, "scb", runs.runs(*mix))))
    assert sheet["C2"][0] == "=1+1" and book["Summary"]["C2"].data_type == "s" and sheet["C3"][0] == "ab"


def test_the_criteria_of_ideal_ct(mix, load):
    r = load("ideal_ct", 0)
    sheet = cells(made(mix, "ideal_ct", [r], criteria=70.0))["Summary"]
    assert (sheet["A12"][0], sheet["B12"][0]) == ("CT Index criteria", 70)
    assert "CT Index criteria" not in words(cells(made(mix, "ideal_ct", [r]))["Summary"])
