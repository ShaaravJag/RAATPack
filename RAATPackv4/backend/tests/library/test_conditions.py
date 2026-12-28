"""The conditions of a test are saved with each result, never change a number, and stand beside what the machine file says (SPEC 5.3, plan task 35)."""
import json

import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, conditions, runs
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix, templates):
    """load("beam", 1, temperature_c=20) saves the second beam sample file with that condition."""
    def save(test, which=0, text=None, **under):
        s = v3_samples.get(test)
        f = s.specimens()[which]
        data = s.file_path(f).read_bytes() if text is None else text
        return runs.load(*mix, "A", test, s.template and templates.get(s.template), [(f.name, data)], [{"dimensions": dict(s.dimensions), "conditions": under}])[-1]
    return save


def text(test, which=0):
    s = v3_samples.get(test)
    return s.file_path(s.specimens()[which]).read_bytes()


EXAMPLE = {"temperature_c": -12, "speed_mm_min": 0.03, "frequency_hz": 10, "strain": 800, "hose_pressure_psi": 100, "wheel_load_lb": 158, "cycles": 8000, "passes": 20000}


@pytest.mark.parametrize("test", catalog.READY)
def test_every_test_keeps_its_conditions_and_no_number_changes(mix, load, test):
    under = {key: EXAMPLE[key] for key in conditions.OF[test]}
    without = load(test)
    runs.remove(*mix, without["id"], "A")
    with_them = load(test, **under)
    assert with_them["inputs"]["conditions"] == under and without["inputs"]["conditions"] == {}
    assert with_them["values"] == without["values"] and with_them["error"] == without["error"] == "", "conditions go with a result, they never change it"


def test_apa_has_what_version_3_prints_in_its_report():
    assert [c["label"] for c in conditions.about("apa")][:3] == ["Test temperature (°C)", "Hose pressure (psi)", "Wheel load (lb)"]


def test_a_correction_is_a_new_result_that_says_what_changed(mix, load):
    run = load("ideal_ct", temperature_c=25, speed_mm_min=50)
    (now,) = runs.change(*mix, run["id"], "B", {"conditions": {"temperature_c": 40}})
    assert now["inputs"]["conditions"] == {"temperature_c": 40, "speed_mm_min": 50} and now["values"] == run["values"]
    assert [(r["person"], r["changed"]) for r in now["results"]] == [("A", []), ("B", [{"field": "Test temperature (°C)", "old": 25, "new": 40}])]
    (now,) = runs.change(*mix, run["id"], "B", {"conditions": {"speed_mm_min": None}})
    assert now["inputs"]["conditions"] == {"temperature_c": 40} and now["results"][-1]["changed"] == [{"field": "Loading speed (mm/min)", "old": 50, "new": None}]
    assert len(runs.change(*mix, run["id"], "B", {"conditions": {"temperature_c": 40, "speed_mm_min": None}})[0]["results"]) == 3, "nothing changed, so nothing is added"
    assert "IDEALCT Demo File 1.xlsx: Test temperature (°C)" in [h["field"] for h in mix[0].history(mix[1])]


def test_results_saved_before_there_were_conditions_still_open_and_can_be_given_them(mix, load, monkeypatch):
    real = runs._inputs
    monkeypatch.setattr(runs, "_inputs", lambda *a, **k: {key: v for key, v in real(*a, **k).items() if key != "conditions"})
    old = load("htidt")
    monkeypatch.undo()
    with mix[0].open() as db:
        assert "conditions" not in json.loads(db.execute("SELECT inputs FROM result").fetchone()[0])
    assert old["inputs"]["conditions"] == {}
    (same,) = runs.change(*mix, old["id"], "A", {})
    assert len(same["results"]) == 1
    assert not runs.chart(*mix, old["id"])["differs"]
    (now,) = runs.change(*mix, old["id"], "A", {"conditions": {"temperature_c": 44}})
    assert now["results"][-1]["changed"] == [{"field": "Test temperature (°C)", "old": None, "new": 44}] and now["values"] == old["values"]


@pytest.mark.parametrize("under, why", [({"temperature_c": 1250}, "between -60 and 100"), ({"temperature_c": float("nan")}, "between -60 and 100"), ({"speed_mm_min": 0}, "above zero"),
                                        ({"speed_mm_min": float("inf")}, "above zero"), ({"wheel_load_lb": 158}, "not a condition of IDEAL-CT")])
def test_a_value_that_cannot_be_right_is_refused(mix, load, under, why):
    with pytest.raises(LibraryError, match=why):
        load("ideal_ct", **under)
    assert runs.runs(*mix) == []


# ---- what the machine file says ----

def says(mix, load, *which, **more):
    return runs.chart(*mix, load(*which, **more)["id"])["recorded"]


def test_what_each_kind_of_file_says(mix, load):
    assert says(mix, load, "htidt") == {"temperature_c": 25, "thickness_mm": 62.2, "diameter_mm": 150}, "though the lab's report on it says 44 °C and 150 mm"
    assert says(mix, load, "htidt", 1) == {"temperature_c": 25, "thickness_mm": 95.3, "diameter_mm": 149.9}
    assert says(mix, load, "beam") == {"width_mm": 62, "height_mm": 49.41, "length_mm": 380, "frequency_hz": 10, "strain": 1500}, "the average of the points it was measured at"
    assert says(mix, load, "beam", 2) == {"width_mm": 61.27, "height_mm": 48.92, "length_mm": 380, "frequency_hz": 10, "strain": 1500}
    assert says(mix, load, "apa") == {"cycles": 8000} and says(mix, load, "hamburg") == {"passes": 19998}, "the last ones used"
    for test in ("ideal_ct", "scb", "cold_scb", "dct", "bond"):
        assert says(mix, load, test) == {}


def test_a_blank_or_a_word_is_not_a_value(mix, load):
    blank = text("htidt").replace(b"Temperature:,25,", b"Temperature:,,").replace(b"Thickness:,62.2,", b"Thickness:,0,").replace(b"Diameter:,150,", b"Diameter:,unknown,")
    assert says(mix, load, "htidt", text=blank) == {}
    assert says(mix, load, "htidt", text=text("htidt").replace(b"Temperature:,25,", b"Temperature:,0,"))["temperature_c"] == 0, "0 °C is a temperature"


def test_the_file_is_shown_before_saving_and_never_used_in_place_of_what_was_entered(mix, load, templates):
    s = v3_samples.get("htidt")
    (before,) = runs.preview(*mix, "htidt", templates.get(s.template), [("a.csv", text("htidt"))])
    assert before["recorded"] == {"temperature_c": 25, "thickness_mm": 62.2, "diameter_mm": 150}
    saved = load("htidt", temperature_c=44)
    assert saved["inputs"]["conditions"] == {"temperature_c": 44} and saved["inputs"]["dimensions"]["thickness_mm"] == 150
    assert load("htidt", 1)["inputs"]["conditions"] == {}, "a blank stays blank"


def test_a_file_that_cannot_be_read_says_nothing(mix, templates):
    (broken,) = runs.preview(*mix, "beam", templates.get("Default_-_Beam"), [("a.csv", b"\xff\xfe nothing")])
    assert broken["problem"] and broken["recorded"] == {}
