"""F-4: version 2's four fixed .dat layouts.

There is no real .dat file in the project, so these tests write the sample files out in the layout
version 2's code expects and check that the results come back the same. They show the signs, units
and columns follow that code. They cannot show that the lab's own files look like this.
"""
import numpy as np
import pytest

from raatpack.config import samples
from raatpack4.engine import run
from raatpack4.engine.io import dat, readers

HEADER = ["MTS793|BTW|ENU|1|2|/|.|:|1|0|0|A", "", "Data Header:\tTime\t0.1\tSec", "Station Name:\tBench 2",
          "Test File Name:\tSpecimen", "", "Axial\tCount", "Ch 1\tCh 2\tCh 3\tCh 4", "Sec\tmm\tkN\tmm", ""]
FOOTER = ["", "End of test\tOperator stop", "", "Notes:\tnone", "", "", "", ""]


def _write(path, columns, sep="\t", header=HEADER, footer=FOOTER):
    rows = [sep.join(repr(float(v)) for v in row) for row in zip(*columns)]
    path.write_text("\n".join([*header, *rows, *footer]) + "\n", encoding="utf-8")
    return path


def _as_the_machine_saves_it(test, d):
    """The inverse of what version 2 does to each column when it opens the file."""
    if test == "scb":                                       # SCBopen.m: m to mm, both upside down
        return [np.arange(len(d.x)) * 0.1, (5.0 - d.x) / 1000, -d.y]
    if test in ("ideal_ct", "htidt", "bond"):               # file_opener.m: both upside down
        return [np.arange(len(d.x)) * 0.1, 5.0 - d.x, -d.y]
    if test == "cold_scb":                                  # ColdSCBopen.m: m to mm, N to kN
        return [d.time + 7.0, 0.004 - d.stroke / 1000, -d.load * 1000, -d.cod]
    if test == "dct":                                       # DCTopen.m: only time and COD are moved
        return [d.time + 7.0, d.stroke, d.load, d.cod + 0.3]


TESTS = ["ideal_ct", "htidt", "bond", "scb", "cold_scb", "dct"]


@pytest.mark.parametrize("sep", ["\t", ",", ";", "  "], ids=["tab", "comma", "semicolon", "spaces"])
@pytest.mark.parametrize("test", TESTS)
def test_each_layout_gives_the_results_of_the_original_file(sample, tmp_path, test, sep):
    args = sample(test, 3 if test == "cold_scb" else 0)
    original = run.run_file(**args)
    # curves that already start at zero, as every .dat curve does once it has been opened
    d = original.data
    if test == "scb":           # the whole curve: opening an SCB file cuts its end, and must do so only once
        d = original.data = readers.read_xy(args["path"], args["template"])
    for name in ("x", "time") if test != "dct" else ("time", "cod"):
        if hasattr(d, name):
            setattr(d, name, getattr(d, name) - getattr(d, name)[0])
    if test == "cold_scb":
        d.stroke = d.stroke - d.stroke[0]
    raw = _as_the_machine_saves_it(test, d)
    if test == "scb":
        original.data = readers.XYCurve(*readers.scb_end_trim(d.x, d.y))
    expected = run.result_values(run.calculate(original))
    header = [h.replace("\t", sep) for h in HEADER]
    path = _write(tmp_path / "specimen.dat", raw, sep, header)
    got = run.run_file(test, path, None, args["inputs"])
    assert got.error is None
    for key, value in run.result_values(got).items():
        if isinstance(value, float):
            assert value == pytest.approx(expected[key], rel=1e-6, abs=1e-9), key
        elif not isinstance(value, list):
            assert value == expected[key], key


LINE = np.linspace(0, 1, 50)
CURVE = np.sin(np.pi * LINE) * 3 + 0.01


def test_the_signs_and_units_are_version_2s(tmp_path):
    t = LINE * 10 + 2
    xy = [t, 5 - LINE * 4, -CURVE]
    d = run.read_file("ideal_ct", _write(tmp_path / "a.dat", xy), None)
    assert d.x == pytest.approx(LINE * 4) and d.y == pytest.approx(CURVE)
    d = dat.read("scb", _write(tmp_path / "b.DAT", [t, (5 - LINE * 4) / 1000, -CURVE]))
    assert d.x == pytest.approx((LINE * 4)[:len(d.x)]) and d.y == pytest.approx(CURVE[:len(d.y)])
    d = dat.read("cold_scb", _write(tmp_path / "c.dat", [t, (5 - LINE * 4) / 1000, -CURVE * 1000, -LINE]))
    assert (d.time[0], d.stroke[-1], d.cod[-1]) == pytest.approx((0, 4, 1)) and d.load == pytest.approx(CURVE)
    d = dat.read("dct", _write(tmp_path / "d.dat", [t, LINE * 4 + 1, CURVE, LINE + 0.3]))
    assert (d.time[0], d.stroke[0], d.cod[0]) == pytest.approx((0, 1, 0)) and d.load == pytest.approx(CURVE)


def test_every_reading_is_kept_and_the_file_is_marked_untested(sample, tmp_path):
    r = run.run_file("ideal_ct", _write(tmp_path / "a.dat", [LINE, 5 - LINE * 4, -CURVE]), None,
                     sample("ideal_ct")["inputs"])
    assert len(r.data.x) == 50 and any("not been tested" in n for n in r.notes)
    assert run.run_file(**sample("ideal_ct")).notes == []


# --- files that do not fit ----------------------------------------------------------------------

def _message(test, path):
    r = run.run_file(test, path, None, dict(samples.get(test).dimensions))
    assert r.result is None and r.data is None
    return r.error


@pytest.mark.parametrize("name,columns,words", [
    ("no numbers", [], "no block of readings"),
    ("too few columns", [LINE, 5 - LINE], "no block of readings"),
    ("load the wrong way up", [LINE, 5 - LINE * 4, CURVE], "load never goes above zero"),
    ("load in newtons", [LINE, 5 - LINE * 4, -CURVE * 1000], "3,008 kN"),
    ("displacement in metres", [LINE, (5 - LINE * 4) / 1000, -CURVE], "0.004 mm"),
])
def test_a_file_that_does_not_fit_is_refused_with_the_reason(tmp_path, name, columns, words):
    message = _message("ideal_ct", _write(tmp_path / "a.dat", columns))
    assert words in message and "a.dat" in message


def test_numbers_in_the_header_are_not_taken_for_readings(tmp_path):
    """Version 2 kept any number in the right column, so a header like this moved the whole curve."""
    header = [*HEADER[:4], "Gauge\t150\t62", *HEADER[4:]]
    message = _message("ideal_ct", _write(tmp_path / "a.dat", [LINE, 5 - LINE * 4, -CURVE], header=header))
    assert "Line 5" in message and "line 12" in message


def test_a_gap_in_one_column_is_refused(tmp_path):
    p = _write(tmp_path / "a.dat", [LINE, 5 - LINE * 4, -CURVE])
    lines = p.read_text().split("\n")
    lines[30] = lines[30].rsplit("\t", 1)[0] + "\t---"
    p.write_text("\n".join(lines))
    assert "line 31" in _message("ideal_ct", p)


def test_a_decimal_comma_is_refused_rather_than_misread(tmp_path):
    p = _write(tmp_path / "a.dat", [LINE, 5 - LINE * 4, -CURVE])
    p.write_text(p.read_text().replace(".", ","))
    assert _message("ideal_ct", p)


@pytest.mark.parametrize("test", ["apa", "hamburg", "beam"])
def test_tests_without_a_dat_layout_say_so(tmp_path, test):
    assert "did not open .dat files for" in _message(test, _write(tmp_path / "a.dat", [LINE, LINE, LINE, LINE]))
