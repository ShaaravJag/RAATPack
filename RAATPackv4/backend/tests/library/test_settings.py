"""The settings start as in version 3 and the spec, and a change to one never undoes another (plan task 36)."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from raatpack.config.settings import Settings as Version3
from raatpack4.library import catalog, conditions, files, person, samples, settings
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library

PNG, JPG = b"\x89PNG\r\n\x1a\n" + b"0" * 20, b"\xff\xd8\xff\xe0" + b"0" * 20


def test_the_starting_values(tmp_path):
    start, old = settings.read(tmp_path), Version3()
    assert (start["institution"], start["export_format"], start["theme"], start["cov_pct"]) == (old.institution, old.default_export_format, old.theme, old.cov_warn_pct)
    assert (start["cov_pct"], start["air_voids_apart_pct"], start["weights_allowance_pct"]) == (15, 0.5, 0.1)
    assert start["cov_by_test"] == {} == start["usual"], "the lab has not said what is usual, so nothing is filled in"
    assert list(tmp_path.iterdir()) == [], "reading them writes nothing"


def test_only_what_is_given_changes_and_it_is_still_there_next_time(tmp_path):
    settings.change(tmp_path, {"institution": "  Another   Lab ", "theme": "dark"})
    settings.change(tmp_path, {"cov_pct": 12})
    assert settings.read(tmp_path) == {**settings.DEFAULTS, "institution": "Another Lab", "theme": "dark", "cov_pct": 12}
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"], "no half-written file is left behind"


def test_each_test_can_have_a_cov_limit_of_its_own(tmp_path):
    settings.change(tmp_path, {"cov_by_test": {"scb": 25, "ideal_ct": 20}})
    assert settings.change(tmp_path, {"cov_by_test": {"scb": None, "beam": 30}})["cov_by_test"] == {"ideal_ct": 20, "beam": 30}


def test_the_usual_conditions_and_sizes_of_every_test(tmp_path):
    for test in catalog.READY:
        keys = [*conditions.OF[test], *(f.key for f in catalog.dimensions(test))]
        assert settings.change(tmp_path, {"usual": {test: {k: 50 for k in keys}}})["usual"][test] == {k: 50 for k in keys}
    assert set(settings.read(tmp_path)["usual"]) == set(catalog.READY)
    after = settings.change(tmp_path, {"usual": {"beam": {"temperature_c": None}, "scb": {"temperature_c": 25, "thickness_mm": None}}})["usual"]
    assert "beam" not in after and after["scb"] == {"temperature_c": 25} and after["apa"]["cycles"] == 50


@pytest.mark.parametrize("values, why", [
    ({"cov_pct": 0}, "The COV limit should be a number above 0"), ({"cov_pct": float("nan")}, "above 0"), ({"air_voids_apart_pct": -1}, "The air void limit"), ({"weights_allowance_pct": 101}, "not more than 100"),
    ({"cov_by_test": {"scb": 0}}, "The COV limit for Intermediate Temperature SCB"), ({"cov_by_test": {"nothing": 5}}, "Choose one of the tests"), ({"theme": "pink"}, "Choose one of these: system, light, dark"),
    ({"export_format": "docx"}, "xlsx, pdf, csv"), ({"usual": {"scb": {"passes": 5}}}, "Intermediate Temperature SCB: That is not a condition"), ({"usual": {"scb": {"thickness_mm": 0}}}, "Thickness .* above zero"),
    ({"usual": {"apa": {"temperature_c": 147}}}, "APA: The test temperature should be in °C"), ({"colour": "red"}, "no such setting")])
def test_a_value_that_cannot_be_right_is_refused_and_nothing_is_saved(tmp_path, values, why):
    settings.change(tmp_path, {"cov_pct": 12})
    with pytest.raises(LibraryError, match=why):
        settings.change(tmp_path, {"institution": "Another Lab", **values})
    assert settings.read(tmp_path) == {**settings.DEFAULTS, "cov_pct": 12}


@pytest.mark.parametrize("text", ["", "not json", "[1]", "null", '{"cov_pct": "many", "theme": 5, "usual": {"scb": {"temperature_c": "warm"}}, "cov_by_test": [1], "from": "a newer version"}'])
def test_a_damaged_file_gives_the_starting_values(tmp_path, text):
    (tmp_path / "settings.json").write_text(text)
    assert settings.read(tmp_path) == settings.DEFAULTS


def test_one_damaged_setting_does_not_lose_the_others(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"cov_pct": -5, "institution": "Another Lab", "usual": {"scb": {"temperature_c": 25}}}))
    assert settings.read(tmp_path) == {**settings.DEFAULTS, "institution": "Another Lab", "usual": {"scb": {"temperature_c": 25}}}


def test_saves_at_the_same_moment_are_all_kept(tmp_path):
    with ThreadPoolExecutor(9) as pool:
        list(pool.map(lambda test: settings.change(tmp_path, {"cov_by_test": {test: 20}, "usual": {test: {"temperature_c": 20}}}), catalog.READY))
    assert set(settings.read(tmp_path)["cov_by_test"]) == set(settings.read(tmp_path)["usual"]) == set(catalog.READY)


def test_the_logo_is_a_real_picture_and_there_is_only_one(tmp_path):
    assert settings.logo(tmp_path) is None
    settings.set_logo(tmp_path, PNG)
    assert settings.logo(tmp_path) == (tmp_path / "logo.png", "image/png")
    settings.set_logo(tmp_path, JPG)
    assert settings.logo(tmp_path) == (tmp_path / "logo.jpg", "image/jpeg") and [p.name for p in tmp_path.iterdir()] == ["logo.jpg"]
    for wrong, why in ((b"<svg onload='x'>", "PNG or JPG"), (b"", "PNG or JPG"), (PNG + b"0" * settings.LARGEST_LOGO, "smaller than 5 MB")):
        with pytest.raises(LibraryError, match=why):
            settings.set_logo(tmp_path, wrong)
    assert settings.logo(tmp_path)[0].read_bytes() == JPG
    settings.set_logo(tmp_path, None)
    assert settings.logo(tmp_path) is None


def test_the_allowance_for_pasted_air_voids_is_used(tmp_path):
    """The weights give 10.0%, and the sheet says 10.4%."""
    library = Library(tmp_path)
    mix = library.create_mix("A", {"name": "One"})["id"]
    row = "115\t1\t4500\t2500\t4500\t25\t1\t2.25\t2.5\t10.4"
    notes = lambda: samples.preview(library, mix, row, tab="115").samples[0].notes          # noqa: E731
    assert "but the weights give 10.00%" in notes()[0]
    samples.save_paste(library, mix, "A", row, {"115": "compacted"}, tab="115")
    assert "but the weights give 10.00%" in samples.samples(library, mix)[0]["notes"][0]
    settings.change(tmp_path, {"weights_allowance_pct": 0.5})
    assert notes() == [] == samples.samples(library, mix)[0]["notes"]
    assert samples.samples(library, mix)[0]["air_voids_pct"] == 10.4, "the pasted value is the one that is kept"


# ---- Windows refuses to open or replace a file while something else has it open ----

def busy(monkeypatch, where, name, times):
    """A file that something else is using, the first few times it is asked for."""
    real, asked = getattr(where, name), []

    def ask(*given, **more):
        asked.append(given)
        if len(asked) <= times:
            raise PermissionError(13, "Access is denied")
        return real(*given, **more)
    monkeypatch.setattr(where, name, ask)
    return asked


@pytest.mark.parametrize("where, name", [(files.os, "replace"), (Path, "read_text")], ids=["replacing it", "reading it"])
def test_a_setting_is_saved_although_the_file_is_in_use_for_a_moment(tmp_path, monkeypatch, where, name):
    settings.change(tmp_path, {"cov_pct": 12})
    monkeypatch.setattr(files, "PATIENCE", 3.0)
    asked = busy(monkeypatch, where, name, 4)
    settings.change(tmp_path, {"theme": "dark"})
    assert len(asked) > 4 and settings.read(tmp_path) == {**settings.DEFAULTS, "cov_pct": 12, "theme": "dark"}


@pytest.mark.parametrize("where, name", [(files.os, "replace"), (Path, "read_text")], ids=["replacing it", "reading it"])
def test_settings_that_stay_in_use_are_never_replaced_by_the_starting_values(tmp_path, monkeypatch, where, name):
    settings.change(tmp_path, {"cov_pct": 12, "institution": "Another Lab"})
    before = (tmp_path / "settings.json").read_bytes()
    with monkeypatch.context() as m:
        busy(m, where, name, 10**6)
        with pytest.raises(LibraryError, match="Nothing was changed, because another program is using"):
            settings.change(tmp_path, {"theme": "dark"})
    assert (tmp_path / "settings.json").read_bytes() == before and [p.name for p in tmp_path.iterdir()] == ["settings.json"]


def test_settings_can_be_read_and_saved_at_the_same_moment(tmp_path):
    """On Windows this failed: a save was lost when someone read the settings at that moment."""
    person.write(tmp_path, "Sam")

    def one(i):
        if i % 4 == 0:
            settings.change(tmp_path, {"cov_pct": 1 + i % 90})
        elif i % 4 == 1:
            assert person.write(tmp_path, "Sam") == "Sam"
        else:
            assert settings.read(tmp_path)["institution"] == "Another Lab" and person.read(tmp_path) == "Sam"
    settings.change(tmp_path, {"institution": "Another Lab"})
    with ThreadPoolExecutor(8) as several:
        list(several.map(one, range(400)))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["person.json", "settings.json"]


def test_a_machine_file_that_is_in_use_for_a_moment_is_still_stored_and_read(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "PATIENCE", 3.0)
    asked = busy(monkeypatch, files.os, "replace", 3)
    sha256 = files.keep(tmp_path, b"readings")
    read = busy(monkeypatch, Path, "read_bytes", 3)
    assert files.read(tmp_path, sha256, "a.xlsx") == b"readings" and len(asked) == 4 == len(read)


def test_a_name_that_cannot_be_saved_keeps_the_old_one_and_says_so(tmp_path, monkeypatch):
    person.write(tmp_path, "Sam")
    with monkeypatch.context() as m:
        busy(m, files.os, "replace", 10**6)
        with pytest.raises(LibraryError, match="Your name was not saved"):
            person.write(tmp_path, "Alex")
    assert person.read(tmp_path) == "Sam" and [p.name for p in tmp_path.iterdir()] == ["person.json"]
