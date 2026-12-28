"""Mixes are saved, found again, and every change is on record."""
import sqlite3

import pytest

from raatpack4.library import person
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.store import STEPS, Library


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path)


def test_a_mix_is_still_there_after_closing(tmp_path):
    made = Library(tmp_path).create_mix("A. Person", {"name": " Example 9.5 mm ", "project": "Demo", "gmm": 2.512, "notes": "é, °C"})
    again = Library(tmp_path)
    assert again.mix(made["id"]) == made
    assert (made["name"], made["project"], made["gmm"], made["notes"]) == ("Example 9.5 mm", "Demo", 2.512, "é, °C")
    assert made["created_by"] == "A. Person" and made["created_at"].endswith("+00:00")


def test_the_mix_changed_last_is_listed_first(library):
    first, second = (library.create_mix("A", {"name": n}) for n in ("One", "Two"))
    assert [m["name"] for m in library.mixes()] == ["Two", "One"]
    library.change_mix(first["id"], "A", {"binder": "PG 64-22"})
    assert [m["name"] for m in library.mixes()] == ["One", "Two"]


def test_each_change_records_old_new_person_and_time(library):
    mix = library.create_mix("A", {"name": "One", "gmm": 2.5})
    library.change_mix(mix["id"], "B", {"name": "One", "gmm": 2.512, "client": "Example client"})
    lines = [(h["person"], h["action"], h["field"], h["old"], h["new"]) for h in library.history(mix["id"])]
    assert lines == [("A", "Created the mix", None, None, None),
                     ("B", "Changed a mix detail", "client", "", "Example client"),
                     ("B", "Changed a mix detail", "gmm", "2.5", "2.512")]
    assert all(h["at"] for h in library.history(mix["id"]))


@pytest.mark.parametrize("details", [{"name": "  "}, {}, {"name": "One", "gmm": 25.1}, {"name": "One", "gmm": float("nan")}])
def test_a_bad_mix_is_refused_and_nothing_is_saved(library, details):
    with pytest.raises(LibraryError):
        library.create_mix("A", details)
    assert library.mixes() == []


def test_nothing_is_saved_without_a_name(library):
    with pytest.raises(LibraryError, match="Enter your name"):
        library.create_mix("", {"name": "One"})
    assert library.mixes() == []


def test_a_change_that_fails_halfway_leaves_nothing_behind(library):
    mix = library.create_mix("A", {"name": "One"})
    with pytest.raises(LibraryError):
        library.change_mix(mix["id"], "", {"name": "Two", "client": "X"})
    assert library.mix(mix["id"]) == mix and len(library.history(mix["id"])) == 1


def test_a_missing_mix_says_so(library):
    for ask in (library.mix, library.history):
        with pytest.raises(NotFound, match="not on this computer"):
            ask("nothing")


def test_a_library_from_a_newer_version_is_left_alone(tmp_path):
    Library(tmp_path)
    db = sqlite3.connect(tmp_path / "mixes.db")
    db.execute(f"PRAGMA user_version = {len(STEPS) + 1}")
    db.close()
    with pytest.raises(LibraryError, match="newer"):
        Library(tmp_path)


def test_the_name_is_entered_once(tmp_path):
    assert person.read(tmp_path) == ""
    assert person.write(tmp_path, "  Ana   Müller ") == "Ana Müller"
    assert person.read(tmp_path) == "Ana Müller"
    with pytest.raises(LibraryError):
        person.write(tmp_path, " ")
    assert person.read(tmp_path) == "Ana Müller"
    (tmp_path / "person.json").write_text("not json")
    assert person.read(tmp_path) == ""
