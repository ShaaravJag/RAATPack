"""The package that runs version 2's original calculations in MATLAB (matlab-check/).

MATLAB is not available here, so these tests check what can be checked without it: that version 2's
code goes in unchanged, that nothing it looks for on its screen is missing, and that its inputs are
exactly version 4's.
"""
import importlib.util
import re
import sys

import numpy as np
import pytest
from scipy.io import loadmat

from conftest import V4_BACKEND
from raatpack4.engine import run
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io.templates import parse_template_workbook

FOLDER = V4_BACKEND.parent / "matlab-check"
spec = importlib.util.spec_from_file_location("make_inputs", FOLDER / "make_inputs.py")
make_inputs = sys.modules["make_inputs"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_inputs)


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    return make_inputs.build(tmp_path_factory.mktemp("matlab"))


@pytest.fixture(scope="module")
def checks(tmp_path_factory):
    return list(make_inputs.nine_test_checks(tmp_path_factory.mktemp("work")))


def _cases(package, name):
    return loadmat(package / "inputs" / name, simplify_cells=True, chars_as_strings=True)


def test_the_original_files_are_unchanged(package):
    assert len(list((package / "original").iterdir())) == len(make_inputs.ORIGINALS)
    for name in make_inputs.ORIGINALS:
        source = make_inputs.V2 / name
        assert (package / "original" / source.name).read_bytes() == source.read_bytes(), name


@pytest.mark.parametrize("name", make_inputs.LIFTED)
def test_the_dynamic_modulus_lines_are_copied_word_for_word(package, name):
    first, last, _ = make_inputs.LIFTED[name]
    written = (package / "lifted" / f"{name}.m").read_bytes().split(b"\n")
    start, end = (written.index(mark.encode()) for mark in (make_inputs.START, make_inputs.END))
    source = make_inputs.SCREEN_CODE.read_bytes().split(b"\n")
    assert written[start + 1:end] == source[first - 1:last]
    # A whole step: from the top of a button's code to where version 2 stores the result.
    before = first - 1
    while source[before - 1].strip().startswith(b"%") or not source[before - 1].strip():
        before -= 1
    assert re.match(rb"function (pushbutton|popupmenu)\d+_Callback", source[before - 1])
    assert re.match(rb"guidata\(hObject, ?handles\);", source[last - 1].strip())


def test_nothing_the_copied_lines_use_is_missing(package):
    lifted = {n: "\n".join(make_inputs.version_2_lines(*make_inputs.LIFTED[n][:2])) for n in make_inputs.LIFTED}
    code = re.sub(r"%.*|'[^'\n]*'", "", "\n".join(lifted.values()))
    used = set(re.findall(r"handles\.(\w+)", code))
    stored = set(re.findall(r"handles\.(\w+)(?:\([^)]*\))?\s*=[^=]", code))
    runner = (package / "run_dynamic_modulus.m").read_text()
    given = set(re.findall(r"^screen\.(\w+)", (package / "lifted" / "blank_screen.m").read_text(), re.M))
    given |= set(re.findall(r"screen\.(\w+)\s*=", runner))
    assert used - stored - given == set()
    # Every function they call is part of MATLAB, copied too, or replaced because it draws on the screen.
    called = set(re.findall(r"(?<![\w.])([A-Za-z]\w*)\s*\(", code))
    variables = set(re.findall(r"(?<![\w.])([A-Za-z]\w*)\s*(?:\([^=\n]*\))?\s*=[^=]", code))
    variables |= {v for group in re.findall(r"\[([\w,\s]+)\]\s*=", code) for v in re.split(r"[,\s]+", group)}
    matlab = set("""NaN abs any cell2mat cell2table cellfun contains erase exp find fmincon fullfile intersect isnan
        length log log10 max nanmean nanstd ones polyfit polyval round setdiff sin size sprintf str2double str2num
        strcmpi sum table2array var xlsread if elseif while""".split())
    copied = {p.stem for p in (package / "original").glob("sseval*.m")}
    assert called - variables - matlab - copied - set(make_inputs.SCREEN) == set()
    for name, text in lifted.items():
        written = (package / "lifted" / f"{name}.m").read_text(encoding="latin-1").split(make_inputs.START)[0]
        for f in make_inputs.SCREEN:
            assert (re.search(rf"\b{f}\b\s*[(;]", text) is not None) == (f"\n{f} = @" in written), (name, f)


def test_the_curves_are_exactly_version_4s(package, checks):
    cases = _cases(package, "nine_tests.mat")["cases"]
    assert [c["id"] for c in cases] == [c.id for c in checks]
    assert len({c.id for c in checks}) == len(checks)
    assert {c.run.test for c in checks} == set(make_inputs.verify.NINE)
    for given, c in zip(cases, checks):
        expected = dict(zip("xy", run.main_curve(c.run))) if "x" in given["curve"] else vars(c.run.data)
        for name, values in given["curve"].items():
            assert np.array_equal(np.atleast_1d(values), np.asarray(expected[name], float), equal_nan=True), (c.id, name)
        for name, value in c.run.inputs.items():
            assert given[name] == value
        for name, folder in (("file", "data"), ("template", "templates")):
            assert not len(given[name]) or (package / folder / given[name]).is_file()


def test_the_dynamic_modulus_inputs_are_version_4s(package):
    given = _cases(package, "dynamic_modulus.mat")
    checks = list(make_inputs.dynamic_checks())
    assert [c["id"] for c in given["cases"]] == [c.id for c in checks]
    for case, c in zip(given["cases"], checks):
        t = c.inputs.table
        assert np.array_equal(case["table"], np.column_stack(
            [t.target_temp_f, t.chamber_temp_f, t.frequency, t.E_psi, t.phase, t.logE]))
        for name in case["files"]:
            for p in (name, name.replace(".csv", ".xlsx")):
                assert name == "select file" or (package / "data" / p).is_file()


def test_the_binder_grades_are_in_version_2s_order(package):
    grades = make_inputs.binder_grades()
    assert set(grades) == {g for g in dm.PG_TABLE}
    assert list(_cases(package, "dynamic_modulus.mat")["grades"]) == grades
    first = make_inputs.LIFTED["dm_binder_grade"][0]
    assert f"'{grades[0]}'" in make_inputs.version_2_lines(first + 2, first + 2)[0].replace(" ", "").replace("PG", "PG ")


def test_the_settings_say_the_same_when_stored_as_text(package):
    for t in make_inputs.verify.V4_TEMPLATES.list():
        copy = package / "templates" / t.source
        if copy.exists():
            again = parse_template_workbook(copy, t.id, t.name, t.builtin)
            assert again == t


def test_every_template_setting_version_2_knows_is_used(checks):
    switches = {(1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)}
    load = {"kN", "lb", "kip", "N"}
    layouts = {"file_opener": ((8, 11), {14: {"mm", "m", "Inches"}, 15: load}),
               "SCBopen": ((8, 11), {14: {"mm", "m", "Inches"}, 15: load}),
               "ColdSCBopen": ((12, 15, 18, 21), {24: {"sec", "min"}, 25: {"mm", "m", "in"}, 26: load, 27: {"mm", "m", "in"}}),
               "DCTopen": ((12, 15, 18, 21), {24: {"sec", "min"}, 25: {"mm", "m", "in"}, 26: load, 27: {"mm", "m", "in"}})}
    openers = {"ideal_ct": "file_opener", "htidt": "file_opener", "bond": "file_opener", "scb": "SCBopen",
               "cold_scb": "ColdSCBopen", "dct": "DCTopen"}
    used = {name: {} for name in layouts}
    for c in checks:
        if c.run.test in openers and c.file and c.file.suffix != ".dat":
            name, template = openers[c.run.test], c.settings
            for row in layouts[name][0]:
                used[name].setdefault(row, set()).add(tuple(int(template[row + k]) for k in range(3)))
            for row in layouts[name][1]:
                used[name].setdefault(row, set()).add(template[row])
    missing = {(name, row): need - used[name][row] for name, (rows, units) in layouts.items()
               for row, need in [*((r, switches) for r in rows), *units.items()] if need - used[name][row]}
    assert missing == {("SCBopen", 11): {(1, 0, 0)}, ("SCBopen", 15): {"lb", "N"}}


def test_the_instructions_list_what_was_copied_and_fit_a_page():
    text = (FOLDER / "README.md").read_text(encoding="utf-8")
    assert set(re.findall(r"^\| (\d+)–(\d+) \|", text, re.M)) == {
        (str(a), str(b)) for a, b, _ in make_inputs.LIFTED.values()}
    assert len(text.split()) < 500


def test_no_password_goes_in_the_package(package):
    for p in package.rglob("*.m"):
        assert not re.search(r"passw|user_?name", p.read_text(encoding="latin-1"), re.I), p.name
