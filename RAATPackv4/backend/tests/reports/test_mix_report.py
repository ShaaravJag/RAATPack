"""One report for a whole mix: every number in it is a saved one, only rounded for display (SPEC A-2, A-4, C-7, M-1, M-4, S-5, S-8, plan task 45)."""
import io
import re
from types import SimpleNamespace

import openpyxl
import pytest
from PIL import Image

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, compare, dm, exclusions, runs, samples
from raatpack4.library.errors import LibraryError
from raatpack4.reports import builders, excel, mix_report, pdf
from scripts.shorten_hamburg import shorten
from report_mix import loader, new_mix, putter
from test_dm_report import saved as saved_dm
from test_pdf import as_excel_shows, inside, squeezed

TYPED = {"date": "24 Dec 2026", "technician": "Sam"}


@pytest.fixture(scope="module")
def full(templates, tmp_path_factory):
    """A mix with something of everything: weights, cut samples, four kinds of test, a sample left out, an estimated rut and samples tested at two temperatures.
    It is made once for this file, and no test changes it."""
    tmp_path = tmp_path_factory.mktemp("full")
    library, mix_id = mix = new_mix(tmp_path / "library")
    load, put = loader(mix, templates), putter(mix)
    library.change_mix(mix_id, "Sam", {"gmm": 2.473, "client": "State", "binder": "PG64-22", "notes": "Second trial"})
    big = samples.add(*mix, "Sam", {"tab": "115", "kind": "compacted", "type": "115", "number": "7", "dry_g": 2310.4, "in_water_g": 1330.2, "surface_dry_g": 2315.9, "gmm": 2.473, "air_voids_pct": 5.21})[-1]["id"]
    with library.save() as db:
        db.execute("UPDATE sample SET extra = ? WHERE id = ?", ['{"Height": "115.2"}', big])           # as from a column beside the pasted table
    ids = [put("SCB", str(n), 6.0 + n / 2, tab="115") for n in range(1, 6)]
    put("SCB", "6", None, tab="115")                                    # its air voids are not known yet
    samples.change(*mix, ids[0], "Sam", {"cut_from": big})
    scb = [load("scb", i, used=[ids[i]], temperature_c=25) for i in range(4)]
    exclusions.leave_out(*mix, scb[3]["id"], "", "Ann", "Cracked while cutting")
    s = v3_samples.get("hamburg")
    ham = [put("HAM", str(n), round(6.9 + n / 10, 1)) for n in range(1, 5)]
    wheels = [load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 17000), used=ham[:2], temperature_c=50), load("hamburg", 1, used=ham[2:], temperature_c=50)]
    dct = [load("dct", 0, temperature_c=-12), load("dct", 1, temperature_c=-18), load("dct", 2, temperature_c=-12)]
    test = saved_dm(mix, [put("AMPT", str(n), 6.5, tab="170") for n in (1, 2, 3)], ["ea", "vts"])
    return SimpleNamespace(mix=mix, scb=scb, wheels=wheels, dct=dct, dm=test, report=mix_report.of_mix(*mix, TYPED))


@pytest.fixture(scope="module")
def books(full):
    data = mix_report.excel_file(full.report)
    return [openpyxl.load_workbook(io.BytesIO(data), data_only=values) for values in (True, False)]


def tables(ws):
    """Every table of a sheet: its headings, and its rows by name."""
    out, rows = [], list(ws.iter_rows())
    for i, row in enumerate(rows):
        if row[0].fill.fgColor.rgb == "00D9E1F2":
            heads = [c.value for c in row if c.fill.fgColor.rgb == "00D9E1F2"]
            body = []
            for r in rows[i + 1:]:
                if not r[0].border.left.style or r[0].fill.fgColor.rgb == "00D9E1F2":
                    break
                body.append(r[:len(heads)])
            out.append((heads, body))
    return out


def named(body):
    return {r[0].value: [c.value for c in r[1:]] for r in body}


def same(value):
    return pytest.approx(value, rel=1e-15, abs=0) if isinstance(value, float) else value


# ---- every number ----

def test_every_result_and_average_is_the_saved_one(full, books):
    """Against what is stored in the library, for every row of every test."""
    side, seen = compare.side_by_side(*full.mix), 0
    for t in side["tests"]:
        found = tables(books[0][catalog.get(t["test"]).short])
        fields = {c["label"]: c["key"] for c in catalog.compared(t["test"])}
        assert len(found) >= len(t["groups"])
        for g, (heads, body) in zip(t["groups"], found):
            keys, rows = [fields[h] for h in heads[2:]], named(body)
            for r in g["rows"]:
                run = next(x for x in side["runs"] if x["id"] == r["run"])
                name = run["label"] + (f", {r['wheel']} wheel" if r["wheel"] else "") + (" (left out)" if r["left_out"] else "")
                stored = run["values"][r["wheel"]] if r["wheel"] else run["values"]
                assert rows.pop(name) == [same(run["inputs"]["air_voids"]["pct"]), *(same(stored[k]) for k in keys)]
                seen += len(keys)
            if len(g["rows"]) > 1:
                for name, which in (("Average", "average"), ("Std Dev", "sd"), ("COV (%)", "cov")):
                    assert rows.pop(name) == [same(g["air_voids"][which]), *(same(g["columns"][k][which]) for k in keys)]
            assert not rows
    assert seen > 40


def test_the_formulas_are_over_the_rows_that_count(full, books):
    [(heads, body), *_] = tables(books[1]["SCB"])
    column = heads.index("Flexibility Index (FI)")
    first, average = body[0][column], named(body)["Average"][column - 1]
    assert average == f'=IFERROR(AVERAGE({first.column_letter}{first.row}:{first.column_letter}{first.row + 2}),"")'
    # A wheel test has the same air voids in two rows, and they count once. No formula over the rows gives that standard deviation.
    group = compare.side_by_side(*full.mix)["tests"][-1]["groups"][0]
    [(heads, body), *_] = tables(books[1]["Hamburg"])
    assert [named(body)[k][0] for k in ("Average", "Std Dev", "COV (%)")] == [same(group["air_voids"][k]) for k in ("average", "sd", "cov")] and str(named(body)["Average"][1]).startswith("=")


def test_every_sample_with_its_weights_and_where_it_was_cut_from(full, books):
    found = {t[1][0][0].value: t for t in tables(books[0]["Samples"])}
    stored = {(s["tab"], s["label"]): s for s in samples.samples(*full.mix)}
    heads, body = found["115 · 7"]
    assert heads == ["Sample", "Compacted or cut", "Wt in air (g)", "Wt in water (g)", "SSD (g)", "Gmm", "Air voids (%)", "Cut from", "Height"]
    rows = named(body)
    assert rows["115 · 7"] == ["compacted", 2310.4, 1330.2, 2315.9, 2.473, 5.21, None, "115.2"] and rows["SCB · 1"] == ["cut", None, None, None, None, 6.5, "115 · 7, 115 mm", None]
    listed = [r[0].value for _, body in list(found.values())[:-1] for r in body]
    assert sorted(listed) == sorted(label for _, label in stored) and len(listed) == 14
    heads, body = found["HAM"]
    assert heads[0] == "Sample type" and [r[0].value for r in body] == ["HAM", "115", "SCB", "AMPT"]
    for r in body:
        t = next(t for t in samples.types(list(stored.values())) if t["type"] == r[0].value)
        assert [c.value for c in r[3:]] == [len(t["samples"]), t["with_air_voids"], same(t["average"]), same(t["sd"])]


def test_the_summary_has_the_main_result_of_every_group(full, books):
    [(heads, body)] = tables(books[0]["Summary"])
    assert heads.pop() == "Warnings" and [row[-1].value for row in body] == ["See below" if row[0].value in ("Hamburg", "Dynamic Modulus") else None for row in body], "the Hamburg file that stopped early, and the Dynamic Modulus test"
    body = [row[:-1] for row in body]
    side = compare.side_by_side(*full.mix)
    groups = [(t, g) for t in side["tests"] for g in t["groups"]]
    assert len(body) == len(groups) + 1 and body[-1][0].value == "Dynamic Modulus" and body[-1][2].value == "2 master curves"
    for r, (t, g) in zip(body, groups):
        main = g["columns"][catalog.MAIN[t["test"]]]
        assert [c.value for c in r] == [catalog.get(t["test"]).short, g["name"], t["columns"][0]["label"], f"{main['n']} {'wheel' if t['test'] == 'hamburg' else 'sample'}{'s' * (main['n'] != 1)}", same(g["air_voids"]["average"]),
                                        *(same(main[k]) for k in ("average", "sd", "cov"))]
    assert [r[1].value for r in body if r[0].value == "DCT"] == ["-18 °C", "-12 °C"], "different temperatures never share an average"


def test_the_dynamic_modulus_numbers(full, books):
    averages, curves = tables(books[0]["Dynamic Modulus"])
    [one] = dm.tests(*full.mix)
    keys = ("frequency", "chamber_temp_f", "E_psi", "stdev_E", "cov_E", "phase", "stdev_phase", "cov_phase")
    assert [[c.value for c in r[1:]] for r in averages[1]] == [[same(row[k]) for k in keys] for row in one["values"]["table"]["average"]]
    heads, body = curves
    for r, (key, c) in zip(body, one["values"]["curves"].items()):
        assert r[0].value == dm.CURVES[key]
        assert dict(zip(heads[1:], (x.value for x in r[1:]))) == {**{h: None for h in heads[1:]}, **{k: same(v) for k, v in c["params"].items()}, "SSE": same(c["sse"]), "R² of the phase angle": same(c["phase_rsq"])}


def test_the_trend_lines_are_those_of_the_screen(full, books):
    (heads, body) = tables(books[0]["SCB"])[-1]
    [group] = next(t for t in compare.side_by_side(*full.mix)["tests"] if t["test"] == "scb")["groups"]
    labels = {c["label"]: c["key"] for c in catalog.compared("scb")}
    assert heads == ["Result", "Intercept a", "Slope b", "R²", "From air voids (%)", "To air voids (%)", "Different air voids"] and len(body) == 4
    for r in body:
        line = group["trends"][labels[r[0].value]]
        assert [c.value for c in r[1:]] == [same(line[k]) for k in ("intercept", "slope", "r2", "lowest", "highest", "samples")]


# ---- what has to be said ----

def test_estimates_reasons_and_what_is_new_are_named(full, books):
    said = {ws.title: [str(r[0].value) for r in ws.iter_rows() if r[0].value] for ws in books[0].worksheets}
    assert any(re.fullmatch(r"SCB · 4: Left out of the average: Cracked while cutting \(Ann, 20\d\d-\d\d-\d\d\)", w) for w in said["SCB"])
    assert "† Estimated beyond the end of the test." in said["Hamburg"] and "† Estimated beyond the end of the test." in said["Summary"]
    assert any(w.startswith("HAM · 1, 2, left wheel: Estimated beyond the test: ") and "Deepest measured rut: " in w for w in said["Hamburg"])
    assert "New in v4: an average over the wheels of 2 files. Version 2 averaged only the wheels of one file." in said["Hamburg"]
    assert "Results against air voids (New in v4)" in said["SCB"] and "Air voids of each sample type (New in v4)" in said["Samples"]
    assert "HAM · 1, 2: HAM · 1, 62 mm, cut, 7.0%; HAM · 2, 62 mm, cut, 7.1%." in said["Hamburg"], "a wheel test lists its samples with their own air voids"
    assert "Machine files: HAM · 1, 2: stopped.xlsx; HAM · 3, 4: HAM Demo File 2.xlsx." in said["Hamburg"] and "Air voids: of the cut samples." in said["SCB"]
    assert "Sizes: Thickness (mm) 50, Ligament Length (mm) 58." in said["SCB"], "the sizes that the results depend on"
    assert any(w.startswith("SCB, 25 °C: 1 sample left out of the average.") for w in said["Summary"])


def summary(mix):
    """What the first sheet says: its table, and the lines under it by the heading they are under."""
    ws = openpyxl.load_workbook(io.BytesIO(mix_report.excel_file(mix_report.of_mix(*mix, TYPED))), data_only=True)["Summary"]
    [(heads, body)] = tables(ws)
    lines = [str(r[0].value) for r in ws.iter_rows(min_row=body[-1][0].row + 1) if r[0].value]
    at = lines.index(WARNINGS) if WARNINGS in lines else None
    return heads, named(body), [] if at is None else lines[at + 1:]


WARNINGS = "Warnings: check these before you use the averages"


def test_a_doubtful_result_is_pointed_out_beside_its_average(mix, load, put, templates, read_pdf):
    """The summary is what gets read, so an average there never looks better than its results do (SPEC 5.5)."""
    good = [load("ideal_ct", i, used=[put("CT", str(i + 1), tab="62", kind="compacted")]) for i in range(2)]
    odd = [load("htidt", i, used=[put("HT", str(i + 1), tab="62", kind="compacted")]) for i in range(3)]
    for r in odd:
        runs.change(*mix, r["id"], "Sam", {"dimensions": {"thickness_mm": 62, "diameter_mm": 50}}, templates.get("Default_-_HT-IDT"))
    heads, body, lines = summary(mix)
    assert heads[-1] == "Warnings" and (body["IDEAL-CT"][-1], body["HT-IDT"][-1]) == (None, "See below")
    template = ("The file's own headings do not match the file template. Column 1 is “Time”, but it is read as the displacement. By its headings, the displacement is in column 3. "
                "The strength comes from the load alone, so only the curve is wrong.")
    assert lines[:6] == [f"HT-IDT, HT · 1, HT · 2 and HT · 3: {template}", "HT-IDT, HT · 1: Thickness (mm): 62, the file says 62.2.", "HT-IDT, HT · 1 and HT · 3: Diameter (mm): 50, the file says 150.",
                         "HT-IDT, HT · 2: Thickness (mm): 62, the file says 95.3.", "HT-IDT, HT · 2: Diameter (mm): 50, the file says 149.9.", "HT-IDT, HT · 3: Thickness (mm): 62, the file says 95."]
    assert not any(line.startswith("IDEAL-CT") for line in lines)

    # The PDF says the same on its first page, and the exact numbers of the audit pages have no column that points to nothing.
    report = mix_report.of_mix(*mix, TYPED)
    first = squeezed(w for *_, w in read_pdf(mix_report.pdf_file(report))[0])
    assert all(squeezed(line) in first for line in (WARNINGS, *lines[:6]))
    [exact] = [t for name, t in report.trail.tables if name == "Summary: Averages"]
    assert "Warnings" not in [f.label for f in exact.columns] and len(exact.columns) == len(heads) - 2

    # A result that is left out is not in the average, so it says nothing about it. A sample that was changed later does.
    for r in odd[1:]:
        exclusions.leave_out(*mix, r["id"], "", "Ann", "Wrong size")
    sample = good[0]["inputs"]["samples"][0]["id"]
    samples.change(*mix, sample, "Sam", {"air_voids_pct": 6.1})
    _, body, lines = summary(mix)
    assert body["IDEAL-CT"][-1] == body["HT-IDT"][-1] == "See below"
    assert lines[0] == "IDEAL-CT, CT · 1: The air voids of CT · 1 are now 6.1%. This result was saved with 7.0%." and lines[1] == f"HT-IDT, HT · 1: {template}"
    assert not any("HT · 2: " in line or "HT · 3: " in line for line in lines)


def test_a_mix_without_doubtful_results_has_no_warnings(mix, load):
    load("ideal_ct", 0)
    heads, _, lines = summary(mix)
    assert "Warnings" not in heads and lines == []
    assert mix_report.of_mix(*mix, TYPED).notes == []


def test_a_file_that_failed_or_needs_a_point_is_named_in_the_summary(mix, load):
    bad = load("scb", 0)
    load("scb", 1)
    runs.change(*mix, bad["id"], "Sam", {"dimensions": {"thickness_mm": None}})
    _, body, lines = summary(mix)
    assert body["SCB"][-1] == "See below" and lines[0].startswith("SCB, SCB Demo File 1.xlsx: This file could not be calculated, so it is not in the average: ")
    waiting = {"id": "a", "error": "", "needs_pick": True, "since": []}
    assert mix_report._doubts(waiting, {"a": (None, ["Doubt."])}) == ["This is only an estimate until a point is chosen on its curve.", "Doubt."]


def test_an_estimate_below_the_measured_rut_is_named_in_the_summary(mix, load, put, tmp_path):
    s, used = v3_samples.get("hamburg"), [put("HAM", str(n)) for n in (1, 2, 3, 4)]
    short = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "stopped.xlsx", 17000), used=used[:2], temperature_c=50)
    load("hamburg", 1, used=used[2:], temperature_c=50)
    heads, body, lines = summary(mix)
    assert heads[-1] == "Warnings" and body["Hamburg"][-1] == "See below" and lines[0] == f"Hamburg, HAM · 1, 2: {short['too_low']}" and "3.72 mm was already measured" in lines[0]

    # A wheel that is left out is not in the average, so only the other one is still named. Without both, nothing is doubtful.
    exclusions.leave_out(*mix, short["id"], "left", "Ann", "Stopped early")
    assert "left wheel" not in (line := summary(mix)[2][0]) and "right wheel at 20,000 passes is estimated at 2.49 mm" in line
    exclusions.leave_out(*mix, short["id"], "right", "Ann", "Stopped early")
    assert "Warnings" not in summary(mix)[0]


def test_a_doubtful_result_of_version_2_stays_out(full, books):
    """Versions 2 and 3 never print the SCB strength, whose unit is wrong (D-11). It is not in a table, a note or a trend line here either."""
    text = " ".join(str(c.value) for row in books[0]["SCB"].iter_rows() for c in row if c.value)
    assert "Flexibility Index" in text and "Strength" not in text
    assert "Strength (MPa)" in str(compare.side_by_side(*full.mix)["tests"][0]["columns"]), "it is still on the screen, as in version 3"


def test_max_rut_is_never_averaged_away(mix, load, tmp_path):
    s = v3_samples.get("hamburg")
    for i, passes in enumerate((9000, 20000)):
        load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / f"{i}.xlsx", passes), temperature_c=50)
    data = mix_report.excel_file(mix_report.of_mix(*mix, TYPED))
    for values in (True, False):
        book = openpyxl.load_workbook(io.BytesIO(data), data_only=values)
        [(_, body)] = tables(book["Hamburg"])
        assert [named(body)[k][1] for k in ("Average", "Std Dev", "COV (%)")] == ["Max rut", None, None]
        [(_, body)] = tables(book["Summary"])
        assert [c.value for c in body[0][5:]] == ["Max rut", None, None]


def test_a_failed_file_and_aged_samples(mix, load, put):
    bad = load("scb", 0)
    runs.change(*mix, bad["id"], "Sam", {"dimensions": {"thickness_mm": None}})
    load("hamburg", 0, used=[put("HAM", "1"), put("LTOA HAM", "1")], temperature_c=50)
    book = openpyxl.load_workbook(io.BytesIO(mix_report.excel_file(mix_report.of_mix(*mix, TYPED))), data_only=True)
    said = [str(r[0].value) for ws in book.worksheets for r in ws.iter_rows() if r[0].value]
    assert any(w.startswith("SCB Demo File 1.xlsx: This file could not be calculated: ") for w in said)
    assert any("There is no average, because these files have aged and unaged samples" in w for w in said) and "Average" not in [r[0].value for r in book["Hamburg"].iter_rows()]


def test_a_result_from_before_there_were_conditions(mix, load, monkeypatch):
    """The lab's first results were saved without any. They have to be in every kind of report."""
    real = runs._inputs
    monkeypatch.setattr(runs, "_inputs", lambda *a, **k: {key: v for key, v in real(*a, **k).items() if key != "conditions"})
    run = load("htidt", 0)
    monkeypatch.undo()
    for report in (excel.write(builders.of_test(*mix, "htidt", [run["id"]], TYPED)), mix_report.excel_file(mix_report.of_mix(*mix, TYPED))):
        said = [str(r[0].value) for ws in openpyxl.load_workbook(io.BytesIO(report)).worksheets for r in ws.iter_rows() if r[0].value]
        assert any("the file says 25 °C" in w for w in said)


def test_what_is_refused(mix, load, monkeypatch):
    with pytest.raises(LibraryError, match="no samples and no tests yet"):
        mix_report.of_mix(*mix, TYPED)
    load("scb", 0)
    real = runs._values
    monkeypatch.setattr(runs, "_values", lambda *a: {**real(*a), "flexibility_index": 1.0})
    with pytest.raises(LibraryError, match="gives different numbers than the saved ones, so no report was made"):
        mix_report.of_mix(*mix, TYPED)


def test_a_mix_with_only_samples(mix, put):
    put("SCB", "1")
    report = mix_report.of_mix(*mix, TYPED)
    book = openpyxl.load_workbook(io.BytesIO(mix_report.excel_file(report)))
    assert book.sheetnames == ["Summary", "Samples"] and any(r[0].value == "No test has been added yet." for r in book["Summary"].iter_rows()) and mix_report.pdf_file(report).startswith(b"%PDF")


# ---- the two files ----

def test_the_pdf_has_everything_of_the_excel_file(full, books, read_pdf):
    pages = read_pdf(mix_report.pdf_file(full.report))
    inside(pages)
    said = squeezed(w for page in pages for *_, w in page)
    for ws in books[0].worksheets:
        for heads, body in tables(ws):
            assert squeezed(heads) in said
            assert all(squeezed(as_excel_shows(c) for c in r) in said for r in body)
        for r in ws.iter_rows(min_row=3 if ws.title != "Summary" else 1):
            if isinstance(r[0].value, str):
                assert squeezed(r[0].value) in said, r[0].value
    assert [page[-1][-1] for page in pages] == [f"Page {n} of {len(pages)}" for n in range(1, len(pages) + 1)]
    for words in ("Mix report: Mix A", "Route 1", "State", "PG64-22", "24 Dec 2026", "Sam", "Rutgers Asphalt Pavement Laboratory"):
        assert words in [w for *_, w in pages[0]]


def test_the_curves_keep_the_colours_of_the_side_by_side_page(full):
    [chart] = [c for s in full.report.sections if s.name == "Hamburg" for p in s.parts for c in p.charts][:1]
    assert [(c.name, c.color) for c in chart.curves] == list(zip(["HAM · 1, 2, left wheel", "HAM · 1, 2, right wheel", "HAM · 3, 4, left wheel", "HAM · 3, 4, right wheel"], mix_report.COMPARED))
    assert chart.x_range == (0, 20000) and all(max(filter(None, c.x)) > 16000 for c in chart.curves)
    data = Image.open(io.BytesIO(pdf.picture([chart]))).convert("RGB")
    assert {tuple(bytes.fromhex(c[1:])) for c in mix_report.COMPARED[:4]} <= {c for n, c in data.getcolors(1 << 24) if n > 300}
