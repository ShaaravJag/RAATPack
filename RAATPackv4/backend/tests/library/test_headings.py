"""The column headings of a machine file are compared with what its template reads. It is only pointed out, and never changes a number (SPEC 5.5)."""
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.engine import run as engine
from raatpack4.engine.io.templates import KIND_FOUR, KIND_XY, Template
from raatpack4.library import catalog, headings, runs

WITH_TEMPLATE = [t for t in catalog.READY if not catalog.has_several(t)]
COLUMNS, UNITS = "The file's own headings do not match the file template. ", "The file's own units do not match the file template. "


def two(x=1, y=2, **more):
    return Template("t", "T", KIND_XY, {"x": x, "y": y}, **more)


def four(**more):
    return Template("t", "T", KIND_FOUR, {"time": 1, "stroke": 2, "load": 3, "cod": 4}, **more)


def said(template, *lines, test="ideal_ct"):
    return headings.otherwise(test, template, "file.csv", "\n".join(lines).encode())


# ---- the lab's own files ----

@pytest.mark.parametrize("test", WITH_TEMPLATE)
def test_every_built_in_template_that_reads_something_else_is_pointed_out(templates, test):
    """Every sample file with every built-in template of its kind. The columns and units of the right one are the lab's own."""
    s, tried = v3_samples.get(test), 0
    right = templates.get(s.template)
    reads = lambda t: {c: (column, t.units.get(c, "").casefold()) for c, column in t.columns.items()}          # noqa: E731
    for f in s.specimens():
        path = s.file_path(f)
        for t in templates.list(right.kind):
            r = runs._calculate(test, path.name, path.read_bytes(), runs._inputs(test, path.name, t))
            if r.data is None or not len(engine.main_curve(r)[0]):
                continue                                                 # it cannot be loaded at all, and says so
            found = headings.otherwise(test, t, path.name, path.read_bytes())
            assert bool(found) is (reads(t) != reads(right)), f"{f.name} with {t.name}: {found!r}"
            tried += 1
    assert tried >= len(s.specimens())


def test_what_it_says_about_the_labs_files(templates):
    def about(test, name):
        s = v3_samples.get(test)
        path = s.file_path(s.specimens()[0])
        return headings.otherwise(test, next(t for t in templates.list() if t.name == name), path.name, path.read_bytes())
    assert about("ideal_ct", "Default - IDEAL-CT") == COLUMNS + ("Column 1 is “Time”, but it is read as the displacement. Column 2 is “STROKE”, but it is read as the load. "
                                                                 "By its headings, the displacement is in column 2 and the load is in column 3.")
    assert about("htidt", "Default - HT-IDT") == COLUMNS + ("Column 1 is “Time”, but it is read as the displacement. By its headings, the displacement is in column 3. "
                                                            "The strength comes from the load alone, so only the curve is wrong.")
    assert about("scb", "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond") == UNITS + "Column 2 (“STROKE”) is in m, but it is read as mm."
    assert about("cold_scb", "Default - Cold SCB") == UNITS + "Column 2 (“STROKE”) is in m, but it is read as mm. Column 3 (“LOAD”) is in N, but it is read as kN."
    assert "only the curve is wrong" not in about("htidt", "Pine-IDEAL-RT-Marshall"), "its load is in the wrong unit as well"


# ---- other files ----

@pytest.mark.parametrize("lines", [
    ["Displacement (mm),Load (kN)", "0,1"], ["Stroke,Force", "mm,kN", "0,1"], ["Load Line Displacement [mm],Axial Force [kN]", "0,1"], ["Axial_Displacement,Axial_Load", "(MM),(KN)", "0,1"],
    ["LLD,Load", "0,1"],                                                 # no unit is not another unit
    ["Displacement (furlongs),Load (kN)", "0,1"],                        # nor is one that is not known
    ["Position,Channel 2", "s,V", "0,1"], ["Time,Channel 2", "0,1"],     # headings that are not known, or only one that is
    ["0,1", "1,2"], ["Sample,7", "Start Load:,0.2", "0,1"],              # no headings
    ["Peak Load (kN),Average displacement (mm)", "21,4", "0,1"],         # a summary, not the readings
])
def test_nothing_is_said_without_a_reason(lines):
    assert said(two(), *lines) == ""


def test_the_headings_nearest_to_the_readings_count():
    lines = ["Load (kN),Displacement (mm)", "21.5,3.7", "", "Displacement (mm),Load (kN)", "0,1"]
    assert said(two(), *lines) == "" and said(two(2, 1), *lines).startswith(COLUMNS)


@pytest.mark.parametrize("unit, known", [("cm", "cm"), ("Inches", "in"), ("M", "m"), ("in.", "in")])
def test_a_length_in_another_unit(unit, known):
    lines = [f"Stroke ({unit}),Load (kN)", "0,1"]
    assert said(two(), *lines) == UNITS + f"Column 1 (“Stroke”) is in {known}, but it is read as mm."
    if known != "cm":                                                    # the locked reader does not know cm, and reads it as mm
        assert said(two(units={"x": known, "y": "kN"}), *lines) == ""
    else:
        assert said(two(units={"x": "cm", "y": "kN"}), *lines) == UNITS + "Column 1 (“Stroke”) is in cm, but it is read as mm."


@pytest.mark.parametrize("unit, known", [("lbs", "lb"), ("lbf", "lb"), ("N", "N"), ("kip", "kip")])
def test_a_load_in_another_unit(unit, known):
    lines = [f"Stroke (mm),Load ({unit})", "0,1"]
    assert said(two(), *lines) == UNITS + f"Column 2 (“Load”) is in {known}, but it is read as kN."
    assert said(two(units={"x": "mm", "y": known}), *lines) == ""


def test_four_channels():
    heads = "Time (sec),Stroke (mm),Load (kN),{} (mm)"
    assert [said(four(), heads.format(h), "0,0,0,0", test="dct") for h in ("CMOD", "cod gage", "Displacement")] == ["", "", ""]
    assert said(four(), heads.format("Stroke"), "0,0,0,0", test="dct") == COLUMNS + "Column 4 is “Stroke”, but it is read as the COD."
    # Version 2 never converts a time in minutes, whatever the template says. The locked reader is asked, so this is noticed too.
    minutes = ["Time (min),Stroke (mm),Load (kN),COD (mm)", "0,0,0,0"]
    assert [said(four(units={"time": u}), *minutes, test="dct") for u in ("sec", "min")] == [UNITS + "Column 1 (“Time”) is in minutes, but it is read as seconds."] * 2


def test_the_sheet_and_the_separator_of_the_template_are_used():
    assert said(two(delimiter=";"), "Load (kN);Displacement (mm)", "0;1").startswith(COLUMNS) and said(two(), "Load (kN);Displacement (mm)", "0;1") == ""


def test_a_file_without_a_template_has_nothing_to_compare():
    assert headings.otherwise("hamburg", None, "a.xlsx", b"") == ""
