"""The example machine files are made up, load like real ones, and are the same every time (plan task 49)."""
import functools
import io
import re
import zipfile

import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, conditions, dm, runs, samples
from raatpack4.library.store import Library
from scripts import make_example_data as example
from scripts import verify_engine as v

GROUPS = sorted({(e.mix, e.test) for e in example.FILES if e.test != "dynamic_modulus"})


@pytest.fixture(scope="module")
def made():
    """made(example) -> its file, which is made once."""
    return functools.cache(example.make)


@pytest.fixture(scope="module")
def loaded(made, templates, tmp_path_factory):
    """loaded("A", "scb") -> the examples of one test, their samples, the previews and what was saved, all as the screens do it."""
    @functools.cache
    def load(mix, test):
        library, of = Library(tmp_path_factory.mktemp("example")), [e for e in example.FILES if (e.mix, e.test) == (mix, test)]
        mix_id = library.create_mix("A", {"name": f"Example Mix {mix}"})["id"]
        ids = {}
        for e in of:
            for number, air_voids in zip(e.samples, e.air_voids, strict=True):
                row = {"tab": "beams" if test == "beam" else "115", "kind": catalog.USUALLY[test], "type": example.NAMES[test] + " LTOA" * e.aged, "number": str(number), "air_voids_pct": air_voids}
                ids[number] = samples.add(library, mix_id, "A", row)[-1]["id"]
        template = templates.get(example.TEMPLATES[test]) if test in example.TEMPLATES else None
        contents = [(e.name, made(e)) for e in of]
        previews = runs.preview(library, mix_id, test, template, contents)
        tested = [{"samples": [ids[n] for n in e.samples]} if catalog.has_several(test) else {"sample": ids[e.samples[0]]} for e in of]
        saved = runs.load(library, mix_id, "A", test, template, contents, [{**t, "dimensions": example.SIZES[test], "conditions": example.CONDITIONS[test]} for t in tested])
        return of, tested, previews, saved
    return load


def results(loaded, mix, test, key, aged=False):
    of, _, _, saved = loaded(mix, test)
    return [s["values"][key] for e, s in zip(of, saved, strict=True) if e.aged == aged]


# ---- they load like real files ----

@pytest.mark.parametrize("mix, test", GROUPS)
def test_every_file_loads_without_a_problem_or_a_warning(loaded, mix, test):
    of, tested, previews, saved = loaded(mix, test)
    assert [(p["name"], p["problem"], p["warning"], p["notes"]) for p in previews] == [(e.name, "", "", []) for e in of]
    assert [s["error"] for s in saved] == [""] * len(of)
    assert not any(s["values"].get("needs_pick") for s in saved)
    assert [p["sample"] for p in previews] == [t.get("sample") for t in tested]              # the program finds the sample by the name of the file


@pytest.mark.parametrize("mix, test", GROUPS)
def test_a_file_says_the_same_sizes_and_conditions_as_the_plan(loaded, mix, test):
    of, _, previews, _ = loaded(mix, test)
    other = [conditions.said_otherwise(test, {"dimensions": example.SIZES[test], "conditions": example.CONDITIONS[test]}, p["recorded"]) for p in previews]
    assert other == [["Planned passes: 20,000, the file says 17,398."] if 0 < e.last_pass < 20000 else [] for e in of]


def test_dynamic_modulus_gives_every_curve(made, tmp_path):
    library, of = Library(tmp_path), [e for e in example.FILES if e.test == "dynamic_modulus"]
    mix = library, library.create_mix("A", {"name": "Example Mix A"})["id"]
    for number, air_voids in {e.samples[0]: e.air_voids[0] for e in of}.items():
        samples.add(*mix, "A", {"tab": "170", "kind": "cut", "type": "AMPT", "number": str(number), "air_voids_pct": air_voids})
    test = dm.add_files(*mix, None, "A", [(e.name, made(e)) for e in of])
    assert [(s["specimen"], s["temp_c"]) for s in test["suggested"].values()] == [(e.samples[0], e.temp_c) for e in of]
    test = dm.set_hirsch(*mix, test["id"], "A", example.BINDER.name, example.binder(), False)
    test = dm.change(*mix, test["id"], "A", {
        "files": [{"sha256": sha256, **s} for sha256, s in test["suggested"].items()], "volumetrics": {"Gmm": 2.473, "Gsb": 2.7, "air_voids": 7.0, "ac_pct": 5.0},
        "binder": {"method": "pg", "grade": "PG 64-22"}, "gradation": v.DM_GRADATIONS[0], "curves": list(dm.CURVES)})
    assert (test["warnings"], test["values"]["errors"], set(test["values"]["curves"])) == ([], {}, set(dm.CURVES))
    assert all(row["cov_E"] < 15 for row in test["values"]["table"]["average"])               # three specimens of one mix


# ---- and show what the demo is to show ----

def test_the_aged_group_and_mix_b_are_more_brittle(loaded):
    for test, key in ("ideal_ct", "CT_index"), ("scb", "flexibility_index"):
        lowest = min(results(loaded, "A", test, key))
        assert max(results(loaded, "A", test, key, aged=True)) < lowest and max(results(loaded, "B", test, key)) < lowest
    assert min(results(loaded, "B", "htidt", "idt_strength_kPa")) > max(results(loaded, "A", "htidt", "idt_strength_kPa"))


def test_the_apa_rut_grows_with_air_voids(loaded):
    ruts = results(loaded, "A", "apa", "average_rut_mm")
    assert ruts == sorted(ruts) and ruts[-1] > 1.5 * ruts[0]


def test_only_mix_b_strips_and_one_of_its_hamburg_runs_stops_early(loaded):
    wheels = {mix: [s["values"][side] for s in loaded(mix, "hamburg")[3] for side in ("left", "right")] for mix in "AB"}
    assert [w["sip_cycles"] for w in wheels["A"]] == [None] * 6
    assert all(8000 < w["sip_cycles"] < 15000 for w in wheels["B"])
    assert [w["estimated"] for w in wheels["A"] + wheels["B"]] == [False] * 8 + [True] * 2
    # The estimate at 20,000 passes is a number, and not below what the machine had already measured.
    assert all(w["measured_rut_mm"] < w["max_rut_mm"] < 20 for w in wheels["B"][2:])


def test_the_cold_scb_tail_can_be_fitted(loaded):
    assert results(loaded, "A", "cold_scb", "tail_success") == [True] * 3


# ---- they are made up ----

def in_the_folder():
    """The files that the demo uses: where each one is, and its contents."""
    return {p.relative_to(example.FOLDER): p.read_bytes() for p in example.FOLDER.glob("Example Mix */*/*") if not p.name.startswith((".", "~$"))}


# Words that both the lab's sample files and the examples need: the names of tests, programs and fields.
OF_THE_FORMAT = set("air beam cold config data date dct default fatigue freq gravity ideal idt ipcglobal life load ltoa procedure scb tcc temperature test twsx uts void".split())
WHO_AND_WHAT = re.compile(r"project|operator|technician|comment|identification|file name|procedure|config|sample id|mix id|archive|target", re.I)


def top_of(name, data):
    """The text cells above the readings, on every sheet."""
    if name.lower().endswith(".csv"):
        return [line.split(",") for line in data.decode("latin-1").splitlines()[:60]]
    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        return [[c if isinstance(c, str) else "" for c in row] for ws in book.worksheets for row in ws.iter_rows(max_row=60, values_only=True)]
    finally:
        book.close()


def words(cells):
    return {w.casefold() for text in cells for w in re.findall(r"[A-Za-z]{3,}", text)}


def test_no_project_client_or_operator_of_a_real_file_appears():
    real = set()
    for test in example.NAMES:
        for f in v3_samples.get(test).files:
            path = v3_samples.get(test).file_path(f)
            for row in top_of(path.name, path.read_bytes()):
                real |= words(c for i, field in enumerate(row) if WHO_AND_WHAT.search(field) for c in row[i + 1:])
    names = real - OF_THE_FORMAT
    assert len(names) > 20                                   # they were found
    for path, data in in_the_folder().items():
        assert not words([*path.parts, *(c for row in top_of(path.name, data) for c in row)]) & names, path


def test_every_file_says_that_it_is_made_up():
    for path, data in in_the_folder().items():
        assert path.name.startswith("Example ")
        text = zipfile.ZipFile(io.BytesIO(data)).read("docProps/core.xml") if path.suffix == ".xlsx" else data
        assert b"made up" in text.lower(), path


# ---- and always the same ----

def inside(data):
    """What is in a file. Another computer may pack the same workbook a little tighter."""
    if data[:2] != b"PK":
        return data
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        return {name: book.read(name) for name in book.namelist()}


@pytest.mark.parametrize("test", example.MAKE)
def test_the_same_settings_make_the_same_files(made, test):
    of = [e for e in example.FILES if e.test == test]
    assert example.make(of[-1]) == made(of[-1])
    kept = in_the_folder()
    assert [e.name for e in of if inside(kept[e.path]) != inside(made(e))] == [], "python -m scripts.make_example_data makes them again"


def test_the_folder_holds_these_files_and_no_others():
    kept = in_the_folder()
    assert set(kept) == {e.path for e in example.FILES} | {example.BINDER}
    assert example.binder() == example.binder() and inside(kept[example.BINDER]) == inside(example.binder())
