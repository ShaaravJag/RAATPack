"""Machine files are kept as they were, each result can be repeated, and none is ever changed (SPEC A-1 to A-3)."""
import json
import math
import sqlite3

import pytest

from raatpack.config import samples as v3_samples
from raatpack4 import __version__
from raatpack4.engine import run as engine
from raatpack4.library import catalog, files, runs, samples
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.store import STEPS, Library
from scripts import approved_changes as approved
from scripts import verify_engine as v


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def demo(templates):
    """demo("ideal_ct") -> the test, its template, its sample files and their dimensions."""
    def pick(test, *which):
        s = v3_samples.get(test)
        chosen = [s.specimens()[i] for i in which or range(len(s.specimens()))]
        return test, s.template and templates.get(s.template), [(f.name, s.file_path(f).read_bytes()) for f in chosen], dict(s.dimensions)
    return pick


def load(mix, demo, sample=None, **more):
    test, template, loaded, dimensions = demo
    return runs.load(*mix, "A", test, template, loaded, [{"sample": sample, "dimensions": dimensions, **more} for _ in loaded])


def put(mix, tab, kind, sample_type, number, air_voids=7.0):
    return samples.add(*mix, "A", {"tab": tab, "kind": kind, "type": sample_type, "number": number, "air_voids_pct": air_voids})[-1]["id"]


# ---- the numbers ----

@pytest.mark.parametrize("test", catalog.READY)
def test_saved_results_are_version_3s_to_the_last_digit(mix, demo, test):
    """From the machine file to the library and back again, with no tolerance."""
    load(mix, demo(test))
    s = v3_samples.get(test)
    for saved, f in zip(runs.runs(*mix), s.specimens(), strict=True):
        file = v.run_v3(s, f, dict(s.dimensions))
        old = v.v3.result_dict(test, file)
        if test == "hamburg":
            old = approved.hamburg_reported(old, file.result, file.data)            # F-1 adds what was measured beside each rut
        assert saved["error"] == "" and old
        assert v.Comparison().check(json.loads(json.dumps(old)), v._without_notes(saved["values"])).differences == []


def test_the_main_result_of_each_test_comes_first(templates):
    assert [t["results"][0]["label"] for t in catalog.tests(templates)] == ["CT Index", "Flexibility Index (FI)", "Fracture Energy (J/m2)", "Fracture Energy (J/m2)", "IDT Strength (kPa)", "Bond Strength (psi)",
                                                                           "Average Rut Depth (mm)", "Rutting at 20,000 cycles (mm)", "AASHTO nf,50"]
    for t in catalog.tests(templates):
        assert {f["key"] for f in t["results"]} == {f.key for f in catalog.get(t["id"]).result_fields}


def test_templates_named_for_a_test_are_known(templates):
    named = {t["id"]: [templates.get(i).name for i in t["templates"]] for t in catalog.tests(templates)}
    assert "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond" in named["ideal_ct"] and "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond" in named["bond"]
    assert named["htidt"] == ["Default - HT-IDT"] and named["beam"] == ["Default - Beam"] and "New MTS" not in named["ideal_ct"]


def test_the_wrong_template_can_look_right(mix, demo, templates):
    """Why no template is ever chosen for the engineer. The preview shows the largest readings, so this one is seen: 59.6 kN, not 21.5."""
    test, right, loaded, dimensions = demo("ideal_ct", 0)
    found = {}
    for t in (right, templates.get("Default_-_IDEAL-CT")):
        (p,) = runs.preview(*mix, test, t, loaded)
        assert p["problem"] == ""
        found[t.name] = round(max(p["y"]), 1), round(engine.result_values(runs._calculate(test, *loaded[0], runs._inputs(test, loaded[0][0], t, None, dimensions)))["CT_index"], 1)
    assert found == {"MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond": (21.5, 116.5), "Default - IDEAL-CT": (59.6, 20001.4)}


def test_a_load_that_is_highest_at_the_first_reading_is_pointed_out(mix, demo, templates):
    """It is what the wrong columns look like. The file can still be saved, and the warning stays beside the result until the template is corrected.
    These files also have headings, which say it first."""
    pointed_out = ("The file's own headings do not match the file template. Column 1 is “Time”, but it is read as the displacement. Column 2 is “STROKE”, but it is read as the load. "
                   "By its headings, the displacement is in column 2 and the load is in column 3. " + runs.WRONG_TEMPLATE)
    for test in ("ideal_ct", "bond"):
        _, right, loaded, dimensions = demo(test, 0)
        wrong = next(t for t in templates.list(right.kind) if t.name == {"ideal_ct": "Default - IDEAL-CT", "bond": "Default - Bond Strength"}[test])
        assert [runs.preview(*mix, test, t, loaded)[0]["warning"] for t in (wrong, right)] == [pointed_out, ""]
        saved = runs.load(*mix, "A", test, wrong, loaded, [{"dimensions": dimensions}])[-1]
        assert saved["error"] == "" and runs.chart(*mix, saved["id"])["warning"] == pointed_out
        assert runs.for_report(*mix, saved["id"])[1] == [pointed_out]
        runs.change(*mix, saved["id"], "A", {}, right)
        assert runs.chart(*mix, saved["id"])["warning"] == "" and runs.for_report(*mix, saved["id"])[1] == []


def test_a_file_without_headings_still_shows_that_its_load_is_highest_at_the_start(mix, demo, templates):
    readings = "\n".join(f"{x},{y}" for x, y in ((0, 9), (1, 7), (2, 4), (3, 1), (4, 0.5), (5, 0.2)))
    (p,) = runs.preview(*mix, "ideal_ct", templates.get("Default_-_IDEAL-CT"), [("a.csv", readings.encode())])
    assert p["warning"] == runs.WRONG_TEMPLATE


def test_the_warning_about_headings_changes_no_number(mix, demo, monkeypatch, templates):
    """The same result is saved with and without it."""
    test, _, loaded, dimensions = demo("ideal_ct", 0)
    wrong = templates.get("Default_-_IDEAL-CT")
    first = runs.load(*mix, "A", test, wrong, loaded, [{"dimensions": dimensions}])[-1]
    monkeypatch.setattr(runs.headings, "otherwise", lambda *a: "")
    runs.remove(*mix, first["id"], "A")
    second = runs.load(*mix, "A", test, wrong, loaded, [{"dimensions": dimensions}])[-1]
    assert first["values"] == second["values"] and first["notes"] == second["notes"] == [] and first["error"] == second["error"] == ""


@pytest.mark.parametrize("test", catalog.READY)
def test_no_sample_file_read_with_its_own_template_is_warned_about(mix, demo, test):
    """Beam stiffness really does start at its highest, so that test is left out of the check."""
    test, template, loaded, _ = demo(test)
    assert {p["warning"] for p in runs.preview(*mix, test, template, loaded)} == {""}


def test_a_file_that_cannot_be_read_has_a_problem_and_no_warning(mix, demo):
    test, template, _, _ = demo("ideal_ct", 0)
    (p,) = runs.preview(*mix, test, template, [("bad.csv", b"a,b\nc,d\n")])
    assert p["problem"] and p["warning"] == ""


# ---- the record ----

def test_everything_needed_to_repeat_a_result_is_kept(mix, demo, templates):
    sample = put(mix, "115", "compacted", "115", "1", 7.3)
    test, template, loaded, dimensions = demo("ideal_ct", 0)
    (saved,) = load(mix, demo("ideal_ct", 0), sample)
    assert (saved["file_name"], saved["file_sha256"]) == (loaded[0][0], files.fingerprint(loaded[0][1]))
    assert saved["inputs"] == {"samples": [{"id": sample, "label": "115 · 1", "tab": "115", "kind": "compacted"}], "air_voids": {"pct": 7.3, "from": "compacted"},
                               "dimensions": dimensions, "conditions": {}, "template": template.to_dict(), "picks": {}, "trim_x": None}
    assert saved["person"] == "A" and saved["at"].endswith("+00:00") and saved["program"] == __version__
    assert saved["calculations"].startswith("F-4 ") and "NumPy 2.5.4, SciPy 1.18.1" in saved["made_with"]
    assert runs.original(*mix, saved["id"]) == loaded[0]
    # From the record alone, on its own, the same numbers come out.
    again = runs._calculate(saved["test"], saved["file_name"], runs.original(*mix, saved["id"])[1], json.loads(json.dumps(saved["inputs"])))
    assert engine.result_values(again) == saved["values"]


def test_a_correction_adds_a_result_and_keeps_the_old_one(mix, demo):
    (first,) = load(mix, demo("ideal_ct", 0))
    (second,) = runs.change(*mix, first["id"], "B", {"dimensions": {"thickness_mm": 61.0}})
    assert second["values"]["CT_index"] != first["values"]["CT_index"] and second["inputs"]["dimensions"] == {"thickness_mm": 61.0, "diameter_mm": 150.0}
    assert [(r["person"], r["changed"], r["main"]) for r in second["results"]] == [
        ("A", [], first["values"]["CT_index"]), ("B", [{"field": "Thickness (mm)", "old": 62.0, "new": 61.0}], second["values"]["CT_index"])]
    last = mix[0].history(mix[1])[-1]
    assert (last["person"], last["action"], last["field"], last["old"], last["new"]) == ("B", "Changed a test", f"{first['file_name']}: Thickness (mm)", "62.0", "61.0")
    assert runs.change(*mix, first["id"], "B", {"dimensions": {"thickness_mm": 61.0}}) == [second]        # nothing changed, so nothing is added


def test_the_library_refuses_to_change_a_result(mix, demo):
    load(mix, demo("ideal_ct", 0))
    with mix[0].save() as db, pytest.raises(sqlite3.IntegrityError, match="never changed"):
        db.execute("UPDATE result SET outcome = '{}'")


def test_another_template_is_a_new_result(mix, demo, templates):
    (first,) = load(mix, demo("ideal_ct", 0))
    (second,) = runs.change(*mix, first["id"], "B", {}, templates.get("MTS_TWSX_stroke_m_load_kN_-_SCB"))
    assert [c["field"] for c in second["results"][1]["changed"]] == ["File template"]
    assert second["values"]["L_mm"] == pytest.approx(1000 * first["values"]["L_mm"])      # metres instead of millimetres


def test_a_removed_file_is_hidden_and_kept(mix, demo):
    (one,) = load(mix, demo("ideal_ct", 0))
    assert runs.remove(*mix, one["id"], "B") == []
    with mix[0].open() as db:
        assert db.execute("SELECT removed_by FROM test_run").fetchone()[0] == "B" and db.execute("SELECT COUNT(*) FROM result").fetchone()[0] == 1
    assert files.read(mix[0].folder, one["file_sha256"], "x")
    with pytest.raises(NotFound):
        runs.chart(*mix, one["id"])
    assert len(load(mix, demo("ideal_ct", 0))) == 1                      # it can be loaded again


# ---- samples and air voids ----

def test_the_air_voids_are_the_samples_own_and_say_which(mix, demo):
    compacted, cut = put(mix, "115", "compacted", "115", "1", 7.3), put(mix, "115", "cut", "BOND", "1", 6.1)
    (a,) = load(mix, demo("bond", 0), cut, air_voids_pct=9.9)            # a typed value never replaces the sample's own
    assert a["inputs"]["air_voids"] == {"pct": 6.1, "from": "cut"} and a["label"] == "BOND · 1"
    (b,) = runs.change(*mix, a["id"], "A", {"sample": compacted})
    assert b["inputs"]["air_voids"] == {"pct": 7.3, "from": "compacted"} and b["values"] == a["values"]
    assert b["results"][1]["changed"] == [{"field": "Sample", "old": "BOND · 1, 115 mm, cut", "new": "115 · 1, 115 mm, compacted"},
                                          {"field": "Air voids (%)", "old": 6.1, "new": 7.3}]


def test_a_file_needs_no_sample(mix, demo):
    (a, b) = load(mix, demo("ideal_ct", 0, 1), air_voids_pct=7.0)
    assert a["label"] == a["file_name"] and a["inputs"]["air_voids"] == {"pct": 7.0, "from": "typed"} and a["values"]["CT_index"]
    (c, _) = runs.change(*mix, a["id"], "A", {"air_voids_pct": None})
    assert c["inputs"]["air_voids"] == {"pct": None, "from": ""}


def test_a_sample_corrected_later_is_pointed_out_and_the_result_stays(mix, demo):
    sample = put(mix, "115", "compacted", "115", "1", 7.3)
    (before,) = load(mix, demo("ideal_ct", 0), sample)
    samples.change(*mix, sample, "B", {"air_voids_pct": 7.4, "number": "2"})
    (after,) = runs.runs(*mix)
    assert after["since"] == ["115 · 1 (115 mm, compacted) is now 115 · 2 (115 mm, compacted).",
                              "The air voids of 115 · 2 are now 7.4%. This result was saved with 7.3%."]
    assert {**after, "since": []} == before
    (again,) = runs.change(*mix, before["id"], "B", {})                  # calculated again: it takes the sample as it is now
    assert again["since"] == [] and again["label"] == "115 · 2" and again["inputs"]["air_voids"]["pct"] == 7.4 and len(again["results"]) == 2
    samples.remove(*mix, [sample], "B")
    (gone,) = runs.runs(*mix)
    assert gone["since"] == ["115 · 2 has been removed from this mix."] and gone["values"] == before["values"]


def test_names_say_the_tab_or_the_file_when_they_would_be_the_same(mix, demo):
    a, b = put(mix, "115", "compacted", "115", "1"), put(mix, "62", "compacted", "115", "1")
    test, template, loaded, dimensions = demo("ideal_ct")
    found = runs.load(*mix, "A", test, template, loaded, [{"sample": s, "dimensions": dimensions} for s in (a, b, b)])
    assert [r["label"] for r in found] == ["115 · 1 (115 mm)", "115 · 1 (62 mm) (IDEALCT Demo File 2.xlsx)", "115 · 1 (62 mm) (IDEALCT Demo File 3.xlsx)"]


# ---- files that are not right ----

def test_a_missing_dimension_is_named(mix, demo):
    test, template, loaded, _ = demo("ideal_ct", 0)
    (saved,) = runs.load(*mix, "A", test, template, loaded, [{"dimensions": {"diameter_mm": 150.0}}])
    assert "Thickness (mm)" in saved["error"] and saved["values"] == {}


@pytest.mark.parametrize("value", [0, -5, float("nan"), float("inf")])
def test_a_dimension_that_cannot_be_right_is_refused(mix, demo, value):
    test, template, loaded, _ = demo("ideal_ct", 0)
    with pytest.raises(LibraryError, match=r"Thickness \(mm\) should be a number above zero"):
        runs.load(*mix, "A", test, template, loaded, [{"dimensions": {"thickness_mm": value}}])


def test_one_bad_file_saves_none(mix, demo):
    test, template, loaded, dimensions = demo("ideal_ct", 0)
    with pytest.raises(LibraryError, match="bad.xlsx is not a readable Excel workbook.*Nothing was saved"):
        runs.load(*mix, "A", test, template, [*loaded, ("bad.xlsx", b"no")], [{"dimensions": dimensions}] * 2)
    assert runs.runs(*mix) == []


def test_the_same_file_is_not_counted_twice(mix, demo):
    test, template, loaded, dimensions = demo("ideal_ct", 0)
    twice = [*loaded, ("copy.xlsx", loaded[0][1])]
    assert [bool(p["problem"]) for p in runs.preview(*mix, test, template, twice)] == [False, True]
    with pytest.raises(LibraryError, match="already loaded"):
        runs.load(*mix, "A", test, template, twice, [{"dimensions": dimensions}] * 2)
    assert runs.runs(*mix) == []
    load(mix, demo("ideal_ct", 0))
    assert "as IDEALCT Demo File 1.xlsx" in runs.preview(*mix, test, template, twice)[1]["problem"]


def test_the_preview_reads_the_file_and_saves_nothing(mix, demo, tmp_path):
    put(mix, "115", "compacted", "115", "2")
    test, template, loaded, _ = demo("ideal_ct", 1)
    lines = mix[0].history(mix[1])
    (good, bad, lock) = runs.preview(*mix, test, template, [*loaded, ("C:\\lab\\bad.csv", b"a,b\nc,d\n"), ("~$Book1.xlsx", b"x")])
    assert good["problem"] == "" and good["points"] == len(good["x"]) == len(good["y"]) > 1000 and good["sample"]
    assert bad["name"] == "bad.csv" and "No numeric data found" in bad["problem"] and "lock file" in lock["problem"]
    assert runs.runs(*mix) == [] and mix[0].history(mix[1]) == lines and not (tmp_path / "files").exists()


@pytest.mark.parametrize("damage", [lambda p: p.write_bytes(b"changed"), lambda p: p.unlink()])
def test_a_damaged_original_is_never_used(mix, demo, tmp_path, damage):
    (saved,) = load(mix, demo("ideal_ct", 0))
    damage(tmp_path / "files" / saved["file_sha256"])
    for ask in (runs.chart, runs.points, runs.original):
        with pytest.raises(LibraryError, match="saved results are not affected"):
            ask(*mix, saved["id"])
    assert runs.runs(*mix) == [saved]


# ---- charts and readings ----

@pytest.mark.parametrize("test", catalog.READY)
def test_the_chart_and_the_readings_come_from_the_same_file(mix, demo, test):
    (saved,) = load(mix, demo(test, 0))
    chart, points = runs.chart(*mix, saved["id"]), runs.points(*mix, saved["id"])
    if test in ("apa", "hamburg"):                                       # one line for each wheel, after the average that APA has
        chart["series"] = [s for s in chart["series"] if s["name"] != saved["file_name"]]
        assert [s["name"] for s in chart["series"]] == {"apa": ["Left wheel", "Middle wheel"], "hamburg": ["Left wheel", "Right wheel"]}[test]
    else:
        assert chart["series"][0]["name"] == saved["file_name"]
    assert chart["differs"] is False
    step = 2 if test in ("dct", "apa", "hamburg") else 1                 # these files have more readings than are listed at once
    assert points["step"] == step and points["total"] == len(chart["series"][0]["x"]) and len(points["rows"]) == math.ceil(points["total"] / step)
    x, y = {"cold_scb": (2, 3), "dct": (5, 3)}.get(test, (1, 2))         # these two list every channel
    assert [r[x] for r in points["rows"]] == chart["series"][0]["x"][::step] and [r[y] for r in points["rows"]] == chart["series"][0]["y"][::step]


def test_the_chart_says_when_the_calculation_no_longer_gives_the_saved_numbers(mix, demo, monkeypatch):
    (saved,) = load(mix, demo("ideal_ct", 0))
    values = engine.result_values
    for factor, differs in ((1 + 1e-9, False), (1 + 1e-4, True)):        # the last digits can differ on another computer
        monkeypatch.setattr(engine, "result_values", lambda r: {**values(r), "CT_index": values(r)["CT_index"] * factor})
        assert runs.chart(*mix, saved["id"])["differs"] is differs


# ---- mixes saved before this ----

def test_updating_an_older_library_changes_nothing_in_it(tmp_path, monkeypatch):
    monkeypatch.setattr("raatpack4.library.store.STEPS", STEPS[:2])
    old = Library(tmp_path)
    mix_id = old.create_mix("A", {"name": "One"})["id"]
    samples.add(old, mix_id, "A", {"tab": "62", "kind": "cut", "type": "DCT", "number": "1", "dry_g": 4500.1})

    def everything():
        db = sqlite3.connect(tmp_path / "mixes.db")
        found = {t: (db.execute(f"PRAGMA table_info({t})").fetchall(), db.execute(f"SELECT * FROM {t}").fetchall()) for t in ("mix", "sample", "history", "paste")}
        db.close()
        return found
    before = everything()
    monkeypatch.setattr("raatpack4.library.store.STEPS", STEPS)
    assert runs.runs(Library(tmp_path), mix_id) == []
    assert everything() == before and (tmp_path / "mixes before update from layout 2.db").exists()
