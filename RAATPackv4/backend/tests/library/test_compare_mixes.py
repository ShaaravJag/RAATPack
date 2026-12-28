"""Several mixes next to each other: the averages are those of each mix, and only alike ones are compared (SPEC 5.4d, plan task 54)."""
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, compare, exclusions, files, runs, samples, settings
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path / "library")


@pytest.fixture
def make(library, templates):
    """make("One") makes a mix, and gives back its id and a function that saves a sample file in it: load("scb", 0, 7.0, temperature_c=25, speed_mm_min=50)."""
    def mix(name):
        mix_id = library.create_mix("A", {"name": name})["id"]

        def load(test, which=0, air_voids=7.0, *, aged=False, sample=True, sizes=None, **under):
            s = v3_samples.get(test)
            path = s.file_path(s.specimens()[which])
            used = []
            if sample:
                number = str(len(samples.samples(library, mix_id)) + 1)
                used = [samples.add(library, mix_id, "A", {"tab": "62", "kind": "cut", "type": "LTOA CUT" if aged else "CUT", "number": number, "air_voids_pct": air_voids})[-1]["id"]]
            entered = {"conditions": under, "dimensions": sizes or {k: v for k, v in s.dimensions.items() if k != "air_voids"}, **({"samples": used} if catalog.has_several(test) else {"sample": used[0] if used else None})}
            return runs.load(library, mix_id, "A", test, templates.get(s.template) if s.template else None, [(path.name, path.read_bytes())], [entered])[-1]
        return mix_id, load
    return mix


AT = {"temperature_c": 25, "speed_mm_min": 50}
FULL = {"scb": AT, "ideal_ct": AT, "htidt": AT, "bond": AT, "cold_scb": AT, "dct": AT, "beam": {"temperature_c": 20, "frequency_hz": 10, "strain": 600},
        "apa": {"temperature_c": 64, "hose_pressure_psi": 100, "wheel_load_lb": 100}, "hamburg": {"temperature_c": 50, "wheel_load_lb": 158, "passes": 20000}}


@pytest.mark.parametrize("test", catalog.READY)
def test_every_number_is_the_one_that_the_mix_has_side_by_side(library, make, test):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    load_one(test, 0, 6.8, **FULL[test]), load_one(test, 1, 7.0, **FULL[test]), load_two(test, 1, 7.1, **FULL[test])
    found = compare.mixes(library, [one, two])
    [t] = found["tests"]
    [g] = t["groups"]
    assert found["alone"] == [] and [m["mix"] for m in g["mixes"]] == [one, two]
    for m in g["mixes"]:
        [side] = compare.side_by_side(library, m["mix"])["tests"]
        [own] = side["groups"]
        assert t["columns"] == side["columns"]
        assert {k: m[k] for k in ("counted", "columns", "air_voids", "new", "wide", "notes")} == {k: own[k] for k in ("counted", "columns", "air_voids", "new", "wide", "notes")}
        assert [{k: v for k, v in r.items() if k != "name"} for r in m["rows"]] == own["rows"]
        named = {r["id"]: r["label"] for r in runs.runs(library, m["mix"])}
        assert [r["name"] for r in m["rows"]] == [named[r["run"]] for r in m["rows"]]


def test_results_from_other_conditions_or_ageing_are_never_put_together(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    load_one("scb", 0, **AT), load_one("scb", 1, temperature_c=15, speed_mm_min=50), load_one("scb", 2, aged=True, **AT)
    load_two("scb", 3, **AT), load_two("scb", 0, temperature_c=25, speed_mm_min=5), load_two("dct", 0, temperature_c=-12, speed_mm_min=1)
    found = compare.mixes(library, [one, two])
    [t] = found["tests"]
    assert [(g["name"], [len(m["rows"]) for m in g["mixes"]]) for g in t["groups"]] == [("25 °C, 50 mm/min, not aged", [1, 1])]
    other = "None of the other mixes has results from the same conditions."
    assert {(a["test"], a["mix"], a["name"], a["why"]) for a in found["alone"]} == {
        ("scb", one, "15 °C, 50 mm/min, not aged", other), ("scb", one, "25 °C, 50 mm/min, aged (LTOA)", other),
        ("scb", two, "25 °C, 5 mm/min, not aged", other), ("dct", two, "-12 °C, 1 mm/min", other)}


def test_a_group_has_the_same_name_in_every_mix_and_the_groups_come_in_order(library, make):
    mixes = [make(n) for n in ("One", "Two", "Three")]
    for _, load in mixes:
        load("scb", 0, aged=True, **AT), load("scb", 1, temperature_c=30, speed_mm_min=50)
    for _, load in mixes[1:]:
        load("scb", 2, temperature_c=5, speed_mm_min=50)
    [t] = compare.mixes(library, [i for i, _ in mixes])["tests"]
    assert [(g["name"], len(g["mixes"])) for g in t["groups"]] == [("5 °C, 50 mm/min, not aged", 2), ("30 °C, 50 mm/min, not aged", 3), ("25 °C, 50 mm/min, aged (LTOA)", 3)]


def test_what_is_not_known_is_never_taken_to_be_the_same(library, make):
    # In one mix, two results without conditions share an average. Two mixes are only compared when it is known that they were tested alike.
    (one, load_one), (two, load_two) = make("One"), make("Two")
    for load in (load_one, load_two):
        load("scb", 0), load("ideal_ct", 0, temperature_c=25), load("dct", 0, sample=False, **AT), load("htidt", 0)
        load("apa", 0, temperature_c=64, hose_pressure_psi=100, wheel_load_lb=100)
    found = compare.mixes(library, [one, two])
    assert [t["test"] for t in found["tests"]] == ["apa"] and len(found["alone"]) == 8
    assert "last reading at 8,000 cycles" in found["tests"][0]["groups"][0]["name"]
    why = {a["test"]: a["why"] for a in found["alone"] if a["mix"] == two}
    assert why["scb"] == "The test temperature and loading speed were not entered, so it is not known whether these results were tested like the others."
    assert why["ideal_ct"] == "The loading speed was not entered, so it is not known whether these results were tested like the others."
    assert why["dct"] == "No sample was chosen for these files, so it is not known whether the samples were aged."
    assert "were not entered" in why["htidt"] and "the file says" in next(a["name"] for a in found["alone"] if a["test"] == "htidt")          # what a file says is not taken for what was entered


def test_groups_without_an_average_say_why(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    [load("scb", 0, **AT) for load in (load_one, load_two)]
    out = load_two("cold_scb", 1, **AT)
    load_one("cold_scb", 1, **AT)
    exclusions.leave_out(library, two, out["id"], "", "A", "Cracked")
    runs.change(library, two, load_two("dct", 0, **AT)["id"], "A", {"dimensions": {"thickness_mm": None}}, None)
    load_one("dct", 0, **AT)
    young, old = (samples.add(library, one, "A", {"tab": "62", "kind": "cut", "type": t, "number": "90", "air_voids_pct": 7.0})[-1]["id"] for t in ("HAM", "LTOA HAM"))
    s = v3_samples.get("hamburg")
    path = s.file_path(s.specimens()[0])
    runs.load(library, one, "A", "hamburg", None, [(path.name, path.read_bytes())], [{"samples": [young, old], "conditions": FULL["hamburg"], "dimensions": {}}])
    found = compare.mixes(library, [one, two])
    assert [t["test"] for t in found["tests"]] == ["scb"]
    why = {(a["test"], a["mix"]): a["why"] for a in found["alone"]}
    assert why["cold_scb", two] == "Every result is left out of the average." and why["dct", two] == "None of its files could be calculated."
    assert why["hamburg", one] == "Its files have aged and unaged samples together, so it has no average."
    assert why["cold_scb", one] == why["dct", one] == "None of the other mixes has results from the same conditions."


def test_the_notes_between_mixes_use_the_limit_in_the_settings_and_never_change_a_number(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    load_one("scb", 0, 6.0, **AT), load_one("scb", 1, 6.4, **AT), load_two("scb", 2, 7.0, **AT)
    [g] = compare.mixes(library, [one, two])["tests"][0]["groups"]
    assert g["notes"] == ["The average air voids go from 6.2% for One to 7% for Two, which is more than 0.5 percentage points apart. Part of a difference between these mixes can come from that."]
    settings.change(library.folder, {"air_voids_apart_pct": 0.8})
    [after] = compare.mixes(library, [one, two])["tests"][0]["groups"]
    assert after["notes"] == [] and [m["columns"] for m in after["mixes"]] == [m["columns"] for m in g["mixes"]]


def test_a_tail_that_only_one_mix_counts_is_said(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    a = load_one("cold_scb", 1, **AT)
    load_two("cold_scb", 2, **AT)
    assert compare.mixes(library, [one, two])["tests"][0]["groups"][0]["notes"] == []
    runs.change(library, one, a["id"], "A", {"tail": False}, None)
    [said] = compare.mixes(library, [one, two])["tests"][0]["groups"][0]["notes"]
    assert said.startswith("The fitted tail is not counted in the same way")


def test_which_mixes_can_be_chosen(library, make):
    (one, _), (two, _), (other, _) = make("Same"), make("Other"), make("Same")
    for chosen in ([], [one], [one, one]):
        with pytest.raises(LibraryError, match="at least two"):
            compare.mixes(library, chosen)
    with pytest.raises(LibraryError, match="not on this computer"):
        compare.mixes(library, [one, "gone"])
    assert compare.mixes(library, [one, two, other, one]) == {"mixes": [{"id": one, "name": "Same (1)"}, {"id": two, "name": "Other"}, {"id": other, "name": "Same (2)"}], "tests": [], "alone": []}


def test_what_is_doubtful_is_said_once_with_every_file_and_only_for_what_is_compared(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    s = {**{k: v for k, v in v3_samples.get("htidt").dimensions.items() if k != "air_voids"}, "thickness_mm": 51.0}
    at = {"temperature_c": 44, "speed_mm_min": 50}                              # the lab's files say 25 °C
    a, b = load_one("htidt", 0, sizes=s, **at), load_one("htidt", 1, sizes=s, **at)
    load_one("htidt", 2, **AT), load_two("htidt", 2, **at)
    compared = compare.doubts(library, [one, two])
    assert [(d["test"], d["mix"]) for d in compared] == [("htidt", one), ("htidt", two)]
    assert f"{a['label']} and {b['label']}: Test temperature (°C): 44, the file says 25." in compared[0]["notes"]
    assert f"{a['label']}: Thickness (mm): 51, the file says 62.2." in compared[0]["notes"] and f"{b['label']}: Thickness (mm): 51, the file says 95.3." in compared[0]["notes"]
    exclusions.leave_out(library, one, b["id"], "", "A", "Cracked")
    assert any(n.startswith(f"{a['label']}: Test temperature") for n in compare.doubts(library, [one, two])[0]["notes"])


def test_a_changed_sample_and_a_damaged_file_are_doubtful(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    a, b = load_one("scb", 0, **AT), load_two("scb", 1, **AT)
    assert compare.doubts(library, [one, two]) == []
    samples.change(library, one, a["inputs"]["samples"][0]["id"], "A", {"air_voids_pct": 5.0})
    files._path(library.folder, b["file_sha256"]).write_bytes(b"damaged")
    first, second = compare.doubts(library, [one, two])
    assert "are now 5.0%" in first["notes"][0] and second["mix"] == two and second["notes"][0].startswith(b["label"] + ": ")


def test_other_numbers_than_the_saved_ones_are_said(library, make, monkeypatch):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    load_one("scb", 0, **AT), load_two("scb", 1, **AT)
    monkeypatch.setattr(runs, "_same", lambda a, b: False)
    assert all("gives different numbers than the saved ones" in d["notes"][0] for d in compare.doubts(library, [one, two]))


def test_looking_changes_nothing(library, make):
    (one, load_one), (two, load_two) = make("One"), make("Two")
    load_one("hamburg", 0, **FULL["hamburg"]), load_two("hamburg", 1, **FULL["hamburg"])
    with library.open() as db:
        before = list(db.iterdump())
    compare.mixes(library, [one, two]), compare.doubts(library, [one, two])
    with library.open() as db:
        assert list(db.iterdump()) == before
