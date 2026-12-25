"""The audit pages: every number of a report can be traced to its file, inputs and calculation version (SPEC A-1, A-3, A-4, A-5, D-3, success criterion 9, plan task 46)."""
import csv
import hashlib
import io
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4 import __version__
from raatpack4.library import catalog, dm, exclusions, runs, samples
from raatpack4.reports import audit, builders, decisions, excel, mix_report, pdf
from scripts.shorten_hamburg import shorten
from scripts.v3_beside_v4 import V4_BACKEND
from test_dm_report import PATHS
from test_dm_report import saved as saved_dm
from test_mix_report import full  # noqa: F401  (a mix with something of everything)
from test_pdf import inside, squeezed

TYPED = {"date": "24 Dec 2026", "technician": "Sam"}
NOW = datetime(2026, 12, 24, 13, 5, 9, tzinfo=timezone(timedelta(hours=-5)))
PATHS_BY_NAME = {p.name: p for p in PATHS}
MADE = r"\d{4}-\d\d-\d\d \d\d:\d\d"


def of(mix, test, *saved, at=NOW, person="Sam", **typed):
    """The report of these results, with its audit pages, as the program makes it."""
    report = builders.of_test(*mix, test, [r["id"] for r in saved], {**TYPED, **typed})
    audit.attach(*mix, report, person, at)
    return report


def of_mix(mix, at=NOW):
    report = mix_report.of_mix(*mix, TYPED)
    audit.attach(*mix, report, "Sam", at)
    return report


def parts(report):
    """The audit pages by heading: every name with its lines, where a line without a name belongs to the one above it."""
    out = {}
    for part in report.audit.parts:
        assert part.heading not in out
        found, name = out.setdefault(part.heading, {}), ""
        for said, line in part.lines:
            name = said or name
            found.setdefault(name, []).append(line)
    return out


def sheet(data):
    """The same, read from the exported Excel file by itself: the lines, the tables, and the first sheet."""
    book = openpyxl.load_workbook(io.BytesIO(data))
    assert book.sheetnames[-1] == "Audit"
    lines, tables, heading, name = {}, {}, "", ""
    for a, b, *more in book["Audit"].iter_rows(values_only=True):
        if a and b is None:
            heading, name = str(a), ""
        elif b is not None and not any(more):
            name = a or name
            lines.setdefault((heading, name), []).append(b)
        if b is not None and any(more):
            tables.setdefault(heading, []).append([a, b, *more])
    return SimpleNamespace(lines=lines, tables=tables, book=book)


# ---- three numbers, traced from an exported report to the machine's file ----

def stored(mix, said):
    """The machine file that a line of the audit names, found by its fingerprint."""
    sha256 = re.search(r"SHA-256 ([0-9a-f]{64})", said)[1]
    path = mix[0].folder / "files" / sha256
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha256
    return path


def test_the_peak_load_of_an_scb_sample(mix, load, put):
    saved = [load("scb", i, used=[put("SCB", str(i + 1), 7.0 + i)], temperature_c=25) for i in range(3)]
    found = sheet(excel.write(of(mix, "scb", *saved)))
    peaks = {}
    for name in ("SCB · 1", "SCB · 2", "SCB · 3"):
        how = found.lines[name, "How it is read"][0]
        column, tab, first = (int(re.search(words, how)[1]) for words in (r"Load in column (\d+), kN, sign changed", r"sheet (\d+)", r"row (\d+) to the end"))
        with open(stored(mix, found.lines[name, "Fingerprint"][0]), "rb") as file:
            load_kN = [-r[column - 1] for r in openpyxl.load_workbook(file, data_only=True).worksheets[tab - 1].iter_rows(min_row=first, values_only=True) if isinstance(r[column - 1], (int, float))]
        peaks[name] = max(load_kN)
        assert f"Max Load (kN) = {max(load_kN)!r};" in found.lines[name, "Saved values"][0]
    summary = found.book["Summary"]
    at = next(c.column for c in summary[excel.TOP] if c.value == "Max Load (kN)")
    assert {summary.cell(row=r, column=1).value: summary.cell(row=r, column=at).value for r in (7, 8, 9)} == peaks
    [average] = [r for r in found.tables["SCB"] if r[0] == "Average"]
    assert float(average[at - 1]) == pytest.approx(sum(peaks.values()) / 3, rel=1e-12)


def test_the_deepest_rut_of_a_hamburg_wheel(mix, load):
    found = sheet(excel.write(of(mix, "hamburg", load("hamburg", 1, temperature_c=50))))
    name = "Hamburg: HAM Demo File 2.xlsx"
    how = re.search(r"passes in columns (\d+) \(left\) and (\d+) \(right\), and the average depth in columns (\d+) \(left\) and (\d+) \(right\)", found.lines[name, "How it is read"][0])
    assert "D-3" in found.lines[name, "Decisions"][0] and "last two readings of each wheel are not used" in found.lines["Calculation decisions behind these results", "D-3"][0]
    with open(stored(mix, found.lines[name, "Fingerprint"][0]), "rb") as file:
        rows = list(openpyxl.load_workbook(file, data_only=True).worksheets[1].iter_rows(values_only=True))
    for side, passes, depth in (("Left", 1, 3), ("Right", 2, 4)):
        readings = [(r[int(how[passes]) - 1], r[int(how[depth]) - 1]) for r in rows if isinstance(r[int(how[passes]) - 1], (int, float))]
        last = max(range(len(readings)), key=lambda n: readings[n][0])                  # the counter stands still after the end of the test
        used = readings[:last + 1][:-2]
        [said] = [line for line in found.lines[name, "Saved values"] if line.startswith(f"{side} wheel: ")]
        assert f"deepest measured rut (mm) = {max(d for _, d in used)!r};" in said and f"last pass used = {float(used[-1][0])!r};" in said


def test_an_average_modulus(mix, put):
    test = saved_dm(mix, [put("AMPT", str(n), 6.0 + n / 2, tab="170") for n in (1, 2, 3)], ["ea"])
    report = builders.of_dm(*mix, test["id"], "ea", TYPED)
    audit.attach(*mix, report, "Sam", NOW)
    found = sheet(excel.write(report))
    name, measured, psi = "Dynamic Modulus: AMPT · 1, 2, 3", {}, None
    for line in found.lines[name, "Machine files"]:
        specimen, celsius = map(int, re.search(r"specimen (\d) at (\d+) °C", line).groups())
        rows = list(csv.reader(io.StringIO(stored(mix, line).read_text(encoding="latin-1"))))
        hz = next(n for n, r in enumerate(rows) if r and r[0].strip() == "Test results summary") + 1
        for start in (r for r in range(hz, len(rows)) if any(c.strip().endswith("Hz") for c in rows[r])):
            for frequency, modulus in zip(rows[start][1:], rows[start + 1][1:]):
                if frequency.strip().endswith("Hz") and modulus.strip():
                    measured[specimen, celsius, float(frequency.split()[0])] = float(modulus)
    [heading] = [h for h in found.tables if h.startswith("What each specimen measured")]
    psi = float(re.search(r"1 MPa is ([\d.]+) psi", heading)[1])
    rows = {(r[0], float(r[1])): r for r in found.tables[heading] if r[0] != "Temperature (°F)"}
    for n, column in ((1, 2), (2, 4), (3, 6)):
        assert float(rows["39", 25.0][column]) == pytest.approx(measured[n, 4, 25.0] * psi, rel=1e-12)
    average = sum(measured[n, 4, 25.0] for n in (1, 2, 3)) / 3 * psi
    numbers = [c.value for c in found.book["Summary"]["C"] if isinstance(c.value, (int, float))]
    assert any(v == pytest.approx(average, rel=1e-12) for v in numbers), "the average of the three files is in the report"
    assert any(float(r[2] or 0) == pytest.approx(average, rel=1e-12) for r in found.tables["AMPT (EA Shifting)"][1:])


def test_readings_of_specimens_that_are_not_complete(mix, tmp_path):
    """One file is missing, and one was not measured at 5 Hz. Every other reading still has to be beside its own temperature and frequency."""
    test = saved_dm(mix, curves=["ea"])
    here = {(f["specimen"], f["temp_c"]): f for f in test["inputs"]["files"]}
    lines = PATHS_BY_NAME[here[1, 4.0]["name"]].read_text(encoding="latin-1").splitlines()
    start = next(n for n, line in enumerate(lines) if line.startswith("Test results summary"))
    short = [line if n <= start or line.count(",") < 6 else ",".join(c for k, c in enumerate(line.split(",")) if k != 3) for n, line in enumerate(lines)]
    assert ",25 Hz,10 Hz,1 Hz" in short[start + 1]
    test = dm.add_files(*mix, test["id"], "Sam", [("short.csv", "\n".join(short).encode("latin-1"))])
    [new] = [f for f in test["inputs"]["files"] if f["name"] == "short.csv"]
    dm.change(*mix, test["id"], "Sam", {"remove_files": [here[2, 20.0]["sha256"], here[1, 4.0]["sha256"]]})
    test = dm.change(*mix, test["id"], "Sam", {"files": [{"sha256": f["sha256"], "specimen": 1 if f["sha256"] == new["sha256"] else f["specimen"], "temp_c": 4.0 if f["sha256"] == new["sha256"] else f["temp_c"]}
                                                          for f in dm.tests(*mix)[0]["inputs"]["files"]]})
    report = builders.of_dm(*mix, test["id"], "ea", TYPED)
    audit.attach(*mix, report, "Sam", NOW)
    found, measured = sheet(excel.write(report)), {}
    for f in test["inputs"]["files"]:
        rows = list(csv.reader(io.StringIO((mix[0].folder / "files" / f["sha256"]).read_text(encoding="latin-1"))))
        hz = next(n for n, r in enumerate(rows) if r and r[0].strip() == "Test results summary") + 1
        for at in (r for r in range(hz, len(rows)) if any(c.strip().endswith("Hz") for c in rows[r])):
            measured.update({(f["specimen"], f["temp_c"], float(c.split()[0])): float(e) for c, e in zip(rows[at][1:], rows[at + 1][1:]) if c.strip().endswith("Hz") and e.strip()})
    [heading] = [h for h in found.tables if h.startswith("What each specimen measured")]
    psi, celsius = float(re.search(r"1 MPa is ([\d.]+) psi", heading)[1]), {"39": 4.0, "68": 20.0, "113": 45.0}
    rows = [r for r in found.tables[heading] if r[0] != "Temperature (°F)"]
    blank = set()
    for r in rows:
        for n, column in ((1, 2), (2, 4), (3, 6)):
            at = celsius[r[0]], round(float(r[1]), 6)
            if r[column] is None:
                blank.add((n, at[0], at[1] if n == 1 else 0))
                assert (n, *at) not in measured
            else:
                assert float(r[column]) == pytest.approx(measured[(n, *at)] * psi, rel=1e-12)
    assert blank == {(2, 20.0, 0), (1, 4.0, 5.0)} and len(rows) == 19
    of_mix(mix)


# ---- everything of A-1 is there, for every test ----

@pytest.mark.parametrize("test", catalog.READY)
def test_everything_a_result_was_made_from(mix, load, put, test):
    several = catalog.has_several(test)
    used = [put("X", str(n), 6.5 + n / 10) for n in ((1, 2, 3, 4) if several else (1,))]
    r = load(test, 0, used=used, temperature_c=25)
    everything = parts(of(mix, test, r))
    [name] = [k for k in everything if k.endswith(r["label"])]
    said = {k: "\n".join(v) for k, v in everything[name].items()}
    set_of, i = v3_samples.get(test), r["inputs"]
    assert re.fullmatch(re.escape(r["file_name"]) + f", loaded {MADE} by Sam", said["Machine file"])
    assert said["Fingerprint"] == f"SHA-256 {hashlib.sha256(set_of.file_path(set_of.specimens()[0]).read_bytes()).hexdigest()}"
    if i["template"]:
        t = i["template"]
        assert said["How it is read"].startswith(f"File template {t['name']} (built in): ") and f"row {t['data_start']} " in said["How it is read"]
        assert all(re.search(rf" in column {column}\b", said["How it is read"]) for column in t["columns"].values()) and all(u in said["How it is read"] for u in t["units"].values())
    else:
        assert said["How it is read"].startswith("The second sheet: ")
    assert all(f"X · {n}, 62 mm, cut" in said["Samples" if several else "Sample"] for n in range(1, len(used) + 1))
    assert re.match(r"6\.75%, average of 4 cut samples\. The samples were typed in" if several else r"6\.6%, of the cut sample\. The sample was typed in", said["Air voids"])
    assert all(f"{f.label} {i['dimensions'][f.key]:,.15g}" in said["Sizes"] for f in catalog.dimensions(test))
    assert "Test temperature (°C) 25" in said["Conditions"]
    assert said["Chosen by hand"] == ("; ".join(f"{what} {text}" for what, (_, text) in runs._choices(test, i).items()) or "nothing can be chosen for this test")
    assert re.match(rf"{MADE} by Sam, with RAAT-Pack {re.escape(__version__)}, calculation files as approved with F-4, fingerprint [0-9a-f]{{12}}\. Python 3", said["Calculated"]) and r["calculations"].split()[1] in said["Calculated"]
    assert said["Changes"] == "none since it was first calculated"
    flat = [v for v in r["values"].values() if not isinstance(v, dict)] + [x for w in r["values"].values() if isinstance(w, dict) for x in w.values()]
    exact = [repr(v) for v in flat if isinstance(v, float) and v != r["values"].get("strength_MPa")]
    assert len(exact) >= 2 and all(v in said["Saved values"] for v in exact)
    about = everything[audit.TITLE]
    assert "2026-12-24 13:05:09 (UTC-0500) by Sam." in about["Made"][0] and __version__ in about["Program"][0] and "Mix A, project Route 1" in about["Mix"]


def test_everything_a_dynamic_modulus_test_was_made_from(mix, put):
    test = saved_dm(mix, [put("AMPT", str(n), 6.0 + n / 2, tab="170") for n in (1, 2, 3)], ["ea", "vts"])
    report = builders.of_dm(*mix, test["id"], "vts", TYPED)
    audit.attach(*mix, report, "Sam", NOW)
    said = {k: "\n".join(v) for k, v in parts(report)["Dynamic Modulus: AMPT · 1, 2, 3"].items()}
    i = test["inputs"]
    assert len(i["files"]) == 9 and all(f"{f['name']}, specimen {f['specimen']} at {f['temp_c']:g} °C. SHA-256 {f['sha256']}" in said["Machine files"] for f in i["files"])
    assert f"{i['hirsch']['name']}, frequency in Hz. SHA-256 {i['hirsch']['sha256']}" == said["Binder G* file"]
    assert "Specimen 2 AMPT · 2, 170 mm, cut, 7.0%" in said["Specimens"] and "typed in" in said["Specimens"]
    assert all(f"{name} {i['volumetrics'][k]!r} ({i['volumetrics']['from'][k]})" in said["Volumetrics"] for k, name in dm.VOLUMETRICS.items())
    assert said["Binder"] == "PG 64-22" and all(repr(i["gradation"][k]) in said["Gradation"] for k in dm.GRADATION) and "Reference temperature (°C) 20" in said["Shifting"]
    fit = test["values"]["curves"]["vts"]
    assert said["Saved values"].startswith("VTS Shifting: ") and all(f"{k} = {v!r}" in said["Saved values"] for k, v in fit["params"].items()) and repr(fit["sse"]) in said["Saved values"]
    assert test["calculations"].split()[1] in said["Calculated"] and "Specimen 1 from blank to AMPT · 1" in said["Changes"]


def test_a_text_file_a_dat_file_and_a_four_channel_template(mix, load, tmp_path):
    """How each one is read is in words, with the correction rows of version 2 under the readings that they really change (D-5)."""
    beam = parts(of(mix, "beam", load("beam", 0)))["Beam_RR_Berger_#7.csv"]
    assert beam["How it is read"][0].endswith("with a comma between the columns") and "sheet" not in beam["How it is read"][0]
    r = load("cold_scb", 0)
    [how] = parts(of(mix, "cold_scb", r))["Cold SCB: " + r["label"] if not r["label"].startswith("Cold SCB") else r["label"]]["How it is read"]
    t = r["inputs"]["template"]
    for row, key, name in (("row12", "cod", "COD"), ("row15", "load", "Load"), ("row18", "time", "Time"), ("row21", "stroke", "Stroke")):
        c = t["transforms"][row]
        done = {(1, 0, 0): "starts at zero", (1, 1, 0): "starts at zero, sign changed", (0, 1, 0): "sign changed", (0, 0, 0): ""}[c["offset_start"], c["negative"], c["offset_end"]]
        [said] = [s for s in how.split(": ", 1)[1].split("; ") if s.split(" in column ")[0].casefold().startswith(name.casefold())]
        assert said.partition(". Read from")[0] == ", ".join(filter(None, [f"{said.split(' in column ')[0]} in column {t['columns'][key]}", t["units"][key], done]))
    d = of(mix, "ideal_ct", load("ideal_ct", 0)).trail.runs[0][1].data
    (tmp_path / "one.dat").write_text("\n".join(f"{n / 10}\t{5 - x!r}\t{-y!r}" for n, (x, y) in enumerate(zip(d.x.tolist(), d.y.tolist()))))
    r = load("ideal_ct", path=tmp_path / "one.dat")
    found = parts(of(mix, "ideal_ct", r))["IDEAL-CT: one.dat"]
    assert not r["error"] and found["How it is read"] == ["With the fixed layout that version 2 had for .dat files (decision F-4)"] and found["Decisions"] == ["F-4, explained at the end"]


# ---- what was changed, left out or could not be calculated ----

def test_every_change_has_a_name_and_the_result_before_and_after(mix, load, put):
    sample = put("SCB", "1", 7.0)
    r = load("scb", 0, used=[sample], temperature_c=25)
    first = r["values"]["flexibility_index"]
    samples.change(*mix, sample, "Ann", {"air_voids_pct": 7.4})
    runs.change(*mix, r["id"], "Ann", {"dimensions": {**r["inputs"]["dimensions"], "thickness_mm": 51.0}})
    [r] = runs.runs(*mix)
    second = r["values"]["flexibility_index"]
    runs.change(*mix, r["id"], "Lee", {"picks": {"inflection": 2.8123456}})
    [r] = runs.runs(*mix)
    exclusions.leave_out(*mix, r["id"], "", "Ann", "Cracked while cutting")
    other = load("scb", 1, used=[put("SCB", "2", 7.0)], temperature_c=25)
    said = parts(of(mix, "scb", r, other))["SCB · 1"]
    one, two = said["Changes"]
    assert re.fullmatch(rf"{MADE}, Ann: Air voids \(%\) from 7(\.0)? to 7\.4; Thickness \(mm\) from 50 to 51\. Flexibility Index \(FI\) went from {first:.2f} to {second:.2f}", one)
    assert re.fullmatch(rf"{MADE}, Lee: Inflection point from automatic to chosen at 2\.812 mm\. Flexibility Index \(FI\) went from {second:.2f} to {r['values']['flexibility_index']:.2f}", two)
    assert "Inflection point chosen at 2.812 mm (exactly 2.8123456)" in said["Chosen by hand"][0]
    assert re.fullmatch(rf"Not in the average\. Cracked while cutting \({MADE}, Ann\)", said["Left out"][0])
    assert re.search(rf"7\.4%, of the cut sample\. The sample was typed in {MADE} by Sam; SCB · 1, 62 mm: air voids from 7\.0 to 7\.4, {MADE} by Ann", said["Air voids"][0])
    assert re.fullmatch(rf"SCB Demo File 1\.xlsx, loaded {MADE} by Sam", said["Machine file"][0]) and " by Lee, with " in said["Calculated"][0] and f"Flexibility Index (FI) = {r['values']['flexibility_index']!r}" in said["Saved values"][0]


def test_a_file_that_could_not_be_calculated_is_there_too(mix, load):
    good, bad = load("scb", 0), load("scb", 1)
    runs.change(*mix, bad["id"], "Ann", {"dimensions": {"thickness_mm": None}})
    [_, now] = runs.runs(*mix)
    said = parts(of(mix, "scb", good, bad))["SCB Demo File 2.xlsx"]
    assert now["error"] and said["Could not be calculated"] == [now["error"]] and "Saved values" not in said and "Readings used" not in said
    assert said["Fingerprint"] == [f"SHA-256 {bad['file_sha256']}"] and said["Decisions"] == ["none"] and said["Sizes"][0].startswith("Thickness (mm) blank")
    assert said["Changes"][0].endswith(f"Flexibility Index (FI) went from {bad['values']['flexibility_index']:.2f} to no result")


def test_a_wheel_that_is_left_out_and_a_sample_that_is_gone(mix, load, put):
    ids = [put("HAM", str(n), 7.0) for n in (1, 2)]
    r = load("hamburg", 1, used=ids, temperature_c=50)
    exclusions.leave_out(*mix, r["id"], "left", "Ann", "The wheel jumped")
    samples.remove(*mix, [ids[1]], "Ann")
    said = parts(of(mix, "hamburg", r))["Hamburg: " + r["label"]]
    assert "Left wheel: The wheel jumped (" in said["Left out"][0] and "a sample: no longer in the mix" in said["Air voids"][0]


# ---- the decisions ----

def names(report, heading):
    return parts(report)[heading]["Decisions"][0].removesuffix(", explained at the end").split(", ")


def test_every_decision_of_the_log_is_known():
    log = re.findall(r"^### (BASE|[FDN]-\d+)$", (V4_BACKEND.parent / "docs" / "calculation-decisions.md").read_text(encoding="utf-8"), re.M)
    assert len(log) == len(set(log)) and sorted(log) == sorted([*decisions.SAID, *decisions.NO_NUMBER])


def test_the_decisions_behind_hamburg(mix, load, tmp_path):
    s = v3_samples.get("hamburg")
    whole = load("hamburg", 1, temperature_c=50)
    assert names(of(mix, "hamburg", whole), "Hamburg: HAM Demo File 2.xlsx") == ["D-2", "D-3", "N-9"]
    short = load("hamburg", path=shorten(s.file_path(s.specimens()[0]), tmp_path / "early.xlsx", 9000), temperature_c=50)
    report = of(mix, "hamburg", short)
    assert {"F-1", "D-2", "D-3", "N-9"} <= set(names(report, "Hamburg: early.xlsx"))
    assert "For Hamburg: early.xlsx." in parts(report)["Calculation decisions behind these results"]["D-3"][0]


WHEEL = {"manual": False, "max_rut_mm": 5.0, "calculated_rut_mm": 5.0}
BAD = {**WHEEL, "max_rut_mm": "Max rut", "calculated_rut_mm": 31.0}


@pytest.mark.parametrize("left, right, expected", [
    (WHEEL, WHEEL, {"D-2"}), ({**WHEEL, "manual": True}, WHEEL, {"D-2"}), ({**WHEEL, "manual": True}, {**WHEEL, "manual": True}, set()),
    (BAD, {**WHEEL, "max_rut_mm": "Max rut"}, {"D-2", "F-1", "D-1"}),                   # a good right wheel reads as the left one does
    (WHEEL, {**WHEEL, "max_rut_mm": 31.0, "calculated_rut_mm": 31.0}, {"D-2", "D-1"}),  # a right wheel over the limit is still a number
    (WHEEL, {**BAD, "calculated_rut_mm": -2.0}, {"D-2", "F-1", "D-9"}), (BAD, BAD, {"D-2", "F-1"})])
def test_the_checks_on_a_rut(left, right, expected):
    assert set(decisions._of_wheels(left, right)) == expected | {"D-3", "N-9"}


def test_the_decisions_behind_the_other_tests(mix, load, monkeypatch):
    assert names(of(mix, "scb", load("scb", 0)), "SCB Demo File 1.xlsx") == ["D-6"]
    assert names(of(mix, "ideal_ct", r := load("ideal_ct", 0)), r["label"] if r["label"].startswith("IDEAL-CT") else f"IDEAL-CT: {r['label']}") == ["none"]
    none = load("cold_scb", 0)
    assert not none["values"]["tail_success"] and names(of(mix, "cold_scb", none), none["label"]) == ["D-5"]
    cold = next(r for i in range(1, 6) if (r := load("cold_scb", i))["values"]["tail_success"])
    report = of(mix, "cold_scb", cold)
    [heading] = [h for h in parts(report) if h.endswith(cold["label"])]
    assert names(report, heading) == ["D-4", "D-5"]
    runs.change(*mix, cold["id"], "Sam", {"tail": False})
    assert names(of(mix, "cold_scb", cold), heading) == ["D-5"]
    # The peak load reached twice, a slope that could not be found, minutes, and inches with another spelling
    r, again = next(x for x in runs.runs(*mix) if x["id"] == cold["id"]), builders.of_test(*mix, "cold_scb", [cold["id"]], TYPED).trail.runs[0][1]
    at = int(again.data.load.argmax())
    again.data.load[at + 1] = again.data.load[at]
    t = {**r["inputs"]["template"], "units": {**r["inputs"]["template"]["units"], "time": "min", "cod": "Inches"}}
    assert decisions.of_run({**r, "inputs": {**r["inputs"], "template": t}, "values": {**r["values"], "needs_pick": True}}, again) == ["F-3", "D-5", "D-10", "N-3", "N-5"]
    flat = {**t, "units": {"time": "sec", "stroke": "mm", "load": "kN", "cod": "in"}, "transforms": {k: dict.fromkeys(v, 0) for k, v in t["transforms"].items()}}
    assert decisions._of_template(flat) == set() == decisions._of_template(None)


def test_the_decisions_behind_dynamic_modulus():
    def one(files, stdev=1.0, source="target"):
        return {"inputs": {"files": [{"specimen": n, "temp_c": t} for n, t in files], "temp_source": source}, "values": {"table": {"average": [{"E_psi": 5.0, "stdev_E": stdev}]}}}
    whole = [(n, t) for n in (1, 2, 3) for t in (4.0, 20.0, 45.0)]
    assert decisions.of_dm(one(whole), ["ea"]) == ["D-8", "N-2"] and decisions.of_dm(one(whole), ["vts"]) == ["N-2"] and decisions.of_dm(one(whole), []) == []
    assert decisions.of_dm(one(whole[:-1]), []) == ["F-6"] and decisions.of_dm(one([*whole[:-1], (None, 45.0), (0, 30.0)]), []) == ["F-6"]
    assert decisions.of_dm(one([(1, 2.5), (1, 20.0)]), []) == ["F-2"] and decisions.of_dm(one([(1, 4.0)], None), []) == ["F-8"]
    assert decisions.of_dm(one(whole, source="chamber"), ["witczak"]) == ["N-2", "N-8"] and decisions.of_dm(one(whole), ["witczak", "hirsch_ea"]) == ["D-8", "N-2"]


# ---- the ID ----

def test_the_id_belongs_to_the_results(mix, load):
    saved = [load("scb", i, temperature_c=25) for i in range(2)]
    first = of(mix, "scb", *saved)
    assert re.fullmatch(r"20261224-130509-[0-9A-F]{6}", first.audit.id) and first.notes[-1] == f"Report ID: {first.audit.id}. The audit pages trace every number to its machine file."
    later = of(mix, "scb", *saved, at=NOW + timedelta(days=3), person="Ann", technician="Ann")
    assert later.audit.id == "20261227-130509-" + first.audit.id[-6:], "the same results"
    assert of(mix, "scb", saved[0]).audit.id[-6:] != first.audit.id[-6:]
    runs.change(*mix, saved[0]["id"], "Ann", {"dimensions": {**saved[0]["inputs"]["dimensions"], "thickness_mm": 50.001}})
    assert of(mix, "scb", *saved).audit.id[-6:] != first.audit.id[-6:]
    assert "by someone who did not enter a name." in parts(of(mix, "scb", *saved, person=""))[audit.TITLE]["Made"][0]


# ---- the pages do not change the report ----

def test_the_report_is_the_same_with_and_without_them(mix, load, read_pdf):
    saved = [load("scb", i, temperature_c=25) for i in range(3)]
    plain, with_pages = builders.of_test(*mix, "scb", [r["id"] for r in saved], TYPED), of(mix, "scb", *saved)
    before, after = (openpyxl.load_workbook(io.BytesIO(excel.write(r))) for r in (plain, with_pages))
    assert after.sheetnames == [*before.sheetnames, "Audit"]
    for name in before.sheetnames[1:]:
        assert [[c.value for c in row] for row in before[name].iter_rows()] == [[c.value for c in row] for row in after[name].iter_rows()]
    a, b = ([c.value for row in book["Summary"].iter_rows() for c in row if c.value is not None] for book in (before, after))
    assert [v for v in b if v not in a] == [with_pages.notes[-1]]
    first, later = read_pdf(pdf.write(plain)), read_pdf(pdf.write(with_pages))
    said = [{w for *_, w in page} for page in (first[0], later[0])]
    assert len(first) == 1 and said[1] - said[0] == {with_pages.notes[-1], f"Report ID: {with_pages.audit.id}", f"Page 1 of {len(later)}"} and said[0] <= said[1]


def everything(report):
    """Each piece of text on the audit pages."""
    for part in report.audit.parts:
        yield part.heading
        for name, said in part.lines:
            yield from filter(None, (name, said))
        for name, t in part.tables:
            yield name
            yield from (f.label for f in t.columns)
            yield from (str(v) for r in t.rows for v in (r.name, *r.values.values()) if v is not None)


def broken_numbers(report, pages):
    """A number that goes on in a second line is easily misread."""
    whole = {w for page in pages for *_, w in page}
    numbers = [str(v) for part in report.audit.parts for _, t in part.tables for r in t.rows for v in r.values.values() if v is not None and re.fullmatch(r"[-\d.e†]+", str(v))]
    assert len(numbers) > 20
    return [v for v in numbers if v not in whole]


def test_the_widest_table_has_every_number_in_one_line(mix, load, put, read_pdf):
    report = of(mix, "ideal_ct", *(load("ideal_ct", i, used=[put("CT", str(i + 1), 6.9 + i / 3)]) for i in range(3)))
    pages = read_pdf(pdf.write(report))
    assert broken_numbers(report, pages) == []
    inside(pages)


def test_the_pdf_and_the_excel_file_have_all_of_it(full, read_pdf):  # noqa: F811
    report = of_mix(full.mix)
    pages = read_pdf(mix_report.pdf_file(report))
    said, texts = squeezed(w for page in pages for *_, w in page), list(everything(report))
    lost = [t for t in texts if squeezed(t) not in said and not re.search(r"\s", t)]
    assert len(texts) > 500 and lost == []
    # A long text can go on after the end of a page, with the lines at the bottom and top of the pages in between.
    broken = [t for t in texts if squeezed(t) not in said]
    assert len(broken) <= len(pages) and all(squeezed(word) in said for t in broken for word in t.split())
    inside(pages)
    assert len(broken_numbers(report, pages)) == 0
    assert all(f"Report ID: {report.audit.id}" in [w for *_, w in page] and f"Page {n} of {len(pages)}" in [w for *_, w in page] for n, page in enumerate(pages, 1))
    ws = openpyxl.load_workbook(io.BytesIO(mix_report.excel_file(report)))["Audit"]
    cells = {str(c.value) for row in ws.iter_rows() for c in row if c.value is not None}
    assert [t for t in texts if t not in cells] == [] and not any(c.data_type == "f" for row in ws.iter_rows() for c in row)


# ---- the whole mix ----

def test_the_whole_mix(full):  # noqa: F811
    report = of_mix(full.mix)
    found = parts(report)
    said = "\n".join(line for part in found.values() for lines in part.values() for line in lines)
    every = [*full.scb, *full.wheels, *full.dct]
    assert all(f"SHA-256 {r['file_sha256']}" in said for r in every) and all(f"SHA-256 {f['sha256']}" in said for f in full.dm["inputs"]["files"])
    assert len(found) == 1 + len(every) + 1 + 1 + 2, "the first block, each file, Dynamic Modulus, the samples, the numbers and the decisions"
    entered = "\n".join(found["Samples"]["Entered"])
    assert all(s["label"] in entered for s in samples.samples(*full.mix)) and entered.count("Typed in") == 3
    tables = {name: t for part in report.audit.parts for name, t in part.tables}
    shown = {f"{s.name}: {p.heading}" if p.heading else s.name: p.table for s in report.sections for p in s.parts if p.table}
    assert len(shown) > 8 and shown.keys() <= tables.keys()
    for name, t in shown.items():
        count = 0
        for exact, row in zip(tables[name].rows, t.rows):
            for f in t.columns:
                v = row.values.get(f.key)
                if isinstance(v, float):
                    assert float(exact.values[f.key].removesuffix("†")) == v
                    count += 1
        assert count or name.startswith("Summary") or not any(isinstance(v, float) for r in t.rows for v in r.values.values())


def test_a_pasted_sample_has_its_line(mix):
    library, mix_id = mix
    text = "SCB\t1\t2310.4\t1330.2\t2315.9\t25\t\t2.344\t2.473\t5.2"
    table = samples.preview(library, mix_id, text, tab="115")
    if table.problem or any(r.problems for r in table.samples):
        pytest.fail(f"{table.problem} {[r.problems for r in table.samples]}")
    [s] = samples.save_paste(library, mix_id, "Ann", text, {"SCB": "cut"}, tab="115")
    samples.change(library, mix_id, s["id"], "Lee", {"gmm": 2.48})
    [entered], [corrected] = (parts(of_mix(mix))["Samples"][k] for k in ("Entered", "Corrected"))
    assert re.fullmatch(rf"Pasted {MADE} by Ann, 115 mm: SCB · 1 \(line 1\)", entered) and re.fullmatch(rf"SCB · 1, 115 mm: Gmm from 2\.473 to 2\.48, {MADE} by Lee", corrected)


def test_the_strength_with_a_doubtful_unit_is_not_in_a_report(mix, load):
    r = load("scb", 0)
    found = sheet(excel.write(of(mix, "scb", r)))
    said = " ".join(str(c.value) for ws in found.book for row in ws.iter_rows() for c in row if c.value is not None)
    assert r["values"]["strength_MPa"] > 9000 and "Strength" not in said and repr(r["values"]["strength_MPa"]) not in said
