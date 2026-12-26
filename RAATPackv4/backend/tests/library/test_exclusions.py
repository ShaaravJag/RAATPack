"""Leaving a result out of the averages, with a reason (SPEC S-4, A-4, plan task 38)."""
import sqlite3

import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import compare, exclusions, runs, samples
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.store import STEPS, Library


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix, templates):
    def save(test, which=0, used=None):
        s = v3_samples.get(test)
        path = s.file_path(s.specimens()[which])
        return runs.load(*mix, "A", test, templates.get(s.template) if s.template else None, [(path.name, path.read_bytes())],
                         [{"dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}, "conditions": {"temperature_c": 25}, "sample": used}])[-1]
    return save


def group(mix):
    [test] = compare.side_by_side(*mix)["tests"]
    [found] = test["groups"]
    return found


def history(mix):
    with mix[0].open() as db:
        return [tuple(h) for h in db.execute("SELECT person, action, field, old, new, sample_id FROM history WHERE mix_id = ? ORDER BY id", [mix[1]]) if "average" in h["action"]]


def test_the_average_changes_and_the_result_stays(mix, load):
    a, b, c = (load("scb", i) for i in range(3))
    index = [r["values"]["flexibility_index"] for r in (a, b, c)]
    assert group(mix)["columns"]["flexibility_index"]["average"] == pytest.approx(sum(index) / 3)
    exclusions.leave_out(*mix, b["id"], "", "Sam", "  Cracked while it   was cut ")
    found = group(mix)
    assert found["columns"]["flexibility_index"]["average"] == pytest.approx((index[0] + index[2]) / 2) and found["counted"] == 2
    left = found["rows"][1]
    assert len(found["rows"]) == 3 and left["values"]["flexibility_index"] == index[1]
    assert left["left_out"]["reason"] == "Cracked while it was cut" and left["left_out"]["person"] == "Sam" and left["left_out"]["at"]
    assert runs.runs(*mix) == [{**r, "label": now["label"]} for r, now in zip((a, b, c), runs.runs(*mix))]                # the saved results are exactly as they were
    exclusions.put_back(*mix, b["id"], "", "Lee")
    found = group(mix)
    assert found["columns"]["flexibility_index"]["average"] == pytest.approx(sum(index) / 3) and found["rows"][1]["left_out"] is None


@pytest.mark.parametrize("reason", ["", "   ", "\n\t"])
def test_no_reason_no_exclusion(mix, load, reason):
    a = load("scb")
    with pytest.raises(LibraryError, match="reason"):
        exclusions.leave_out(*mix, a["id"], "", "A", reason)
    assert group(mix)["rows"][0]["left_out"] is None and not history(mix)
    with pytest.raises(sqlite3.IntegrityError), mix[0].save() as db:              # the library itself refuses it too
        db.execute("INSERT INTO left_out VALUES (?, '', ' ', 'now', 'A')", [a["id"]])


def test_a_long_reason_is_refused(mix, load):
    a = load("scb")
    with pytest.raises(LibraryError, match="200"):
        exclusions.leave_out(*mix, a["id"], "", "A", "x" * 201)
    exclusions.leave_out(*mix, a["id"], "", "A", "x" * 200)


def test_leaving_out_changing_the_reason_and_putting_back_are_all_in_the_history(mix, load):
    s = samples.add(*mix, "A", {"tab": "62", "kind": "cut", "type": "SCB", "number": "4", "air_voids_pct": 7})[-1]["id"]
    a = load("scb", used=s)
    name = a["file_name"]
    exclusions.leave_out(*mix, a["id"], "", "Sam", "Cracked")
    exclusions.leave_out(*mix, a["id"], "", "Sam", "Cracked")                       # nothing changed, so nothing is added
    exclusions.leave_out(*mix, a["id"], "", "Lee", "Cracked in the saw")
    exclusions.put_back(*mix, a["id"], "", "Sam")
    exclusions.put_back(*mix, a["id"], "", "Sam")
    assert history(mix) == [("Sam", "Left out of the averages", name, None, "Cracked", s), ("Lee", "Left out of the averages", name, "Cracked", "Cracked in the saw", s),
                            ("Sam", "Put back in the averages", name, "Cracked in the saw", None, s)]


def test_one_wheel_can_be_left_out(mix, load):
    a = load("apa", 0)
    left, middle = a["values"]["left_rut_mm"], a["values"]["center_rut_mm"]
    exclusions.leave_out(*mix, a["id"], "center", "A", "Hose slipped")
    assert group(mix)["columns"]["rut_mm"] == {"average": left, "sd": None, "cov": None, "n": 1}
    assert [(r["wheel"], bool(r["left_out"]), r["values"]["rut_mm"]) for r in group(mix)["rows"]] == [("left", False, left), ("center", True, middle)]
    assert history(mix)[0][2] == f"{a['file_name']}, middle wheel"


def test_only_a_result_that_exists_can_be_left_out(mix, load, tmp_path):
    a = load("apa", 0)                                                               # its right wheel was not used
    for wheel in ("right", "", "top"):
        with pytest.raises(LibraryError, match="no such result"):
            exclusions.leave_out(*mix, a["id"], wheel, "A", "x")
    b = load("scb")
    with pytest.raises(LibraryError, match="no such result"):
        exclusions.leave_out(*mix, b["id"], "left", "A", "x")
    other = mix[0].create_mix("A", {"name": "Two"})["id"]
    with pytest.raises(NotFound):
        exclusions.leave_out(mix[0], other, b["id"], "", "A", "x")
    runs.remove(*mix, b["id"], "A")
    with pytest.raises(NotFound):
        exclusions.leave_out(*mix, b["id"], "", "A", "x")


def test_a_file_that_could_not_be_calculated_cannot_be_left_out(mix, templates):
    s = v3_samples.get("scb")
    path = s.file_path(s.specimens()[0])
    [bad] = runs.load(*mix, "A", "scb", templates.get(s.template), [(path.name, path.read_bytes())], [{"dimensions": {}}])          # without its thickness
    assert bad["error"]
    with pytest.raises(LibraryError, match="not in any average"):
        exclusions.leave_out(*mix, bad["id"], "", "A", "x")


def test_a_correction_keeps_the_result_left_out(mix, load):
    a = load("scb", 0)
    exclusions.leave_out(*mix, a["id"], "", "A", "Cracked")
    runs.change(*mix, a["id"], "A", {"dimensions": {**a["inputs"]["dimensions"], "thickness_mm": 40}}, None)
    assert group(mix)["rows"][0]["left_out"]["reason"] == "Cracked" and group(mix)["counted"] == 0
    assert group(mix)["columns"]["flexibility_index"]["average"] is None


def test_a_library_from_before_gets_the_new_table_and_nothing_else(tmp_path, templates):
    old = Library(tmp_path)
    m = old, old.create_mix("A", {"name": "One"})["id"]
    s = v3_samples.get("scb")
    path = s.file_path(s.specimens()[0])
    runs.load(*m, "A", "scb", templates.get(s.template), [(path.name, path.read_bytes())], [{"dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}}])
    db = sqlite3.connect(old.file)
    db.executescript(f"DROP TABLE left_out; PRAGMA user_version = {len(STEPS) - 1}")
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    before = {t: db.execute(f"SELECT * FROM {t}").fetchall() for t in tables}
    db.close()
    new = Library(tmp_path)
    with new.open() as db:
        after = {t: [tuple(r) for r in db.execute(f"SELECT * FROM {t}")] for t in tables}
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(STEPS)
    assert after == before and len(before["result"]) == 1 and new.create_mix("A", {"name": "Two"})
    assert (tmp_path / f"mixes before update from layout {len(STEPS) - 1}.db").exists()
