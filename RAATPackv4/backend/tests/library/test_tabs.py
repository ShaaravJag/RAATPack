"""A sample belongs to the tab it was put in, and a library saved before there were tabs is brought up to date safely."""
import sqlite3

import pytest

from raatpack4.library import labels, store
from raatpack4.library.errors import LibraryError
from raatpack4.library.samples import change, preview, samples, save_paste, tabs, types
from raatpack4.library.store import STEPS, Library

COPY = "mixes before update from layout 1.db"
COLUMNS = ("id, mix_id, position, kind, type, number, same_as, dry_g, in_water_g, surface_dry_g, water_temp_c, k, gmb, gmm, "
           "air_voids_pct, extra, cut_from, paste_id, paste_line")
KEPT = COLUMNS.replace("same_as, ", "")


@pytest.fixture
def old(tmp_path):
    """A library exactly as the first version saved it."""
    db = sqlite3.connect(tmp_path / "mixes.db")
    db.executescript(STEPS[0])
    db.execute("INSERT INTO mix (id, name, created_at, created_by) VALUES ('m', 'One', 't', 'A')")
    db.execute("INSERT INTO paste VALUES ('p', 'm', 'text', '[]', 't', 'A', '4')")
    for n, kind in enumerate(["115", "115", "LTOA 115", "SCB/DCT"], 1):
        db.execute(f"INSERT INTO sample ({COLUMNS}) VALUES (?{', ?' * 18})",
                   [f"s{n}", "m", n, "cut" if n == 4 else "compacted", kind, str(n), labels.same(kind, str(n)),
                    4500.123456789 + n, 2650.0, 4650.1, 25.0, 0.998271, 2.25, 2.5, 10.0 + n / 7, '{"VMA": "15.2"}', None, "p", n])
    db.execute("PRAGMA user_version = 1")
    db.commit()
    before = db.execute(f"SELECT {KEPT} FROM sample ORDER BY position").fetchall()
    db.close()
    return tmp_path, before


def test_earlier_samples_go_to_the_115_tab_and_no_value_changes(old):
    folder, before = old
    library = Library(folder)
    with library.open() as db:
        assert [tuple(r) for r in db.execute(f"SELECT {KEPT} FROM sample ORDER BY position")] == before
    assert [(t["name"], t["samples"]) for t in tabs(samples(library, "m"))] == [("62 mm", 0), ("115 mm", 4), ("170 mm", 0), ("Beams", 0)]
    assert [(h["person"], h["action"], h["new"]) for h in library.history("m")] == [("RAAT-Pack 4", "Put the earlier samples in a tab", "115 mm")]
    assert library.history("m")[0]["at"][10] == "T" and library.history("m")[0]["at"].endswith("+00:00")


def test_the_older_library_is_copied_first(old):
    folder, _ = old
    as_it_was = sqlite3.connect(folder / "mixes.db").execute("SELECT * FROM sample").fetchall()
    Library(folder)
    kept = sqlite3.connect(folder / COPY)
    assert kept.execute("SELECT * FROM sample").fetchall() == as_it_was and kept.execute("PRAGMA user_version").fetchone() == (1,)
    kept.close()
    Library(folder)                                                 # opening it again makes no more copies
    assert sorted(p.name for p in folder.iterdir()) == [COPY, "mixes.db"]


def test_an_older_library_put_back_later_gets_its_own_copy(old):
    """Someone restores an older library, or an update was cut short: the first copy must survive the second update."""
    folder, _ = old
    older = (folder / "mixes.db").read_bytes()
    Library(folder)
    kept = (folder / COPY).read_bytes()
    (folder / "mixes.db").write_bytes(older)
    db = sqlite3.connect(folder / "mixes.db")
    db.execute("UPDATE sample SET number = '99' WHERE id = 's1'")
    db.commit()
    db.close()
    Library(folder)
    second = sqlite3.connect(folder / COPY.replace(".db", " (2).db"))
    assert (folder / COPY).read_bytes() == kept and second.execute("SELECT number FROM sample WHERE id = 's1'").fetchone() == ("99",)
    second.close()


def test_an_update_that_fails_changes_nothing(old, monkeypatch):
    folder, _ = old
    was = sqlite3.connect(folder / "mixes.db").execute("SELECT * FROM sample").fetchall()
    monkeypatch.setattr(store, "STEPS", [STEPS[0], STEPS[1] + "INSERT INTO nowhere VALUES (1);"])
    with pytest.raises(sqlite3.OperationalError):
        Library(folder)
    db = sqlite3.connect(folder / "mixes.db")
    assert db.execute("SELECT * FROM sample").fetchall() == was and db.execute("PRAGMA user_version").fetchone() == (1,)
    db.close()
    monkeypatch.undo()
    assert len(samples(Library(folder), "m")) == 4


def test_repeats_are_still_refused_among_samples_saved_before_tabs(old):
    library = Library(old[0])
    with pytest.raises(LibraryError, match="115 · 2 is already in the 115 mm tab"):
        change(library, "m", "s1", "A", {"number": "2"})
    with library.open() as db, pytest.raises(sqlite3.IntegrityError):          # the library itself refuses it too
        db.execute("UPDATE sample SET same_as = ? WHERE id = 's1'", [store.same_as("115", "2", "115")])


def test_a_new_library_makes_no_copy(tmp_path):
    Library(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["mixes.db"]


# ---- pasting into a tab ----

KINDS = {"115": "compacted", "SCB/DCT": "cut"}


def sheet(*rows):
    return "\n".join(f"{t}\t{n}\t4500.0\t2650.0\t4650.0\t25.0\t1.000\t2.250\t2.500\t{voids}" for t, n, voids in rows)


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.mark.parametrize("tab", labels.TABS)
def test_the_tab_decides_and_the_sample_type_is_only_text(mix, tab):
    found = save_paste(*mix, "A", sheet(("115", 1, "10.0"), ("SCB/DCT", 1, "10.0")), KINDS, tab=tab)
    assert [(s["tab"], s["type"]) for s in found] == [(tab, "115"), (tab, "SCB/DCT")]


def test_the_same_number_may_be_used_in_two_tabs_and_they_are_averaged_apart(mix):
    """By hand: SCB/DCT is one sample of 10.0 in the first tab. In the second it is 9.9 and 10.1: average 10.0, deviation 0.1414."""
    save_paste(*mix, "A", sheet(("SCB/DCT", 1, "10.0")), KINDS, tab="115")
    found = types(save_paste(*mix, "A", sheet(("SCB/DCT", 1, "9.9"), ("SCB/DCT", 2, "10.1")), KINDS, tab="170"))
    assert [(t["tab"], len(t["samples"]), t["average"]) for t in found] == [("115", 1, 10.0), ("170", 2, 10.0)]
    assert found[0]["sd"] is None and found[1]["sd"] == pytest.approx(0.141421356)


def test_a_repeat_in_the_same_tab_is_still_refused(mix):
    text = sheet(("115", 1, "10.0"))
    save_paste(*mix, "A", text, KINDS, tab="115")
    assert preview(*mix, text, tab="115").samples[0].problems == ["115 · 1 is already in this tab."]
    assert preview(*mix, text, tab="62").samples[0].problems == []
    with pytest.raises(LibraryError, match="already in this tab"):
        save_paste(*mix, "A", text, KINDS, tab="115")


def test_a_tab_that_does_not_exist_is_refused(mix):
    with pytest.raises(LibraryError, match="Choose one of the tabs: 62 mm, 115 mm, 170 mm, Beams"):
        save_paste(*mix, "A", sheet(("115", 1, "10.0")), KINDS, tab="150")
    assert samples(*mix) == []


@pytest.mark.parametrize("sample_type,kind", [
    ("62", "compacted"), ("115 mm", "compacted"), ("LTOA 170", "compacted"), ("Beam", "compacted"), ("LTOA Beam", "compacted"), ("BEAMS", "compacted"),
    ("Beam Fatigue", "cut"), ("SCB/DCT", "cut"), ("DCT LTOA", "cut"), ("OVERLAY", "cut"), ("IDEAL-CT", "compacted")])
def test_compacted_or_cut_is_suggested_from_the_sample_type(sample_type, kind):
    """On each sheet the compacted samples are named after the sheet: 62, 115, 170 or Beam (lab, 2026-12-23)."""
    assert labels.suggest_kind(sample_type) == kind
