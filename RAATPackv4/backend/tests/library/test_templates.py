"""A template can be copied, corrected, tried on a file, and exchanged with version 2 (SPEC D-5)."""
import io

import numpy as np
import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4 import config
from raatpack4.engine import run as engine
from raatpack4.engine.io.templates import TemplateLibrary
from raatpack4.library import runs, templates
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.store import Library

MTS = "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond"


@pytest.fixture
def own(tmp_path):
    return TemplateLibrary(config.TEMPLATES, tmp_path / "templates")


def copy(library, template_id=MTS, **changes):
    return {**library.get(template_id).to_dict(), "id": None, "name": "Lab copy", **changes}


def file_of(test):
    s = v3_samples.get(test)
    f = s.specimens()[0]
    return s, f.name, s.file_path(f).read_bytes()


def test_a_copy_is_saved_and_the_built_in_one_is_never_changed(own, tmp_path):
    before = [t.to_dict() for t in own.list()]
    saved = templates.save(own, {**copy(own), "id": MTS, "data_start": 13})           # even when a screen sends the built-in one's id
    assert saved.id != MTS and not saved.builtin
    assert [t.to_dict() for t in own.list() if t.builtin] == before and len(before) == 23
    again = TemplateLibrary(config.TEMPLATES, tmp_path / "templates").get(saved.id)      # still there after closing
    assert again == saved and again.data_start == 13
    changed = templates.save(own, {**saved.to_dict(), "sheet": 2})
    assert changed.id == saved.id and own.get(saved.id).sheet == 2 and len(own.list()) == 24
    templates.remove(own, saved.id)
    assert len(own.list()) == 23
    with pytest.raises(LibraryError, match="built-in"):
        templates.remove(own, MTS)
    with pytest.raises(NotFound):
        templates.get(own, saved.id)


@pytest.mark.parametrize("change,says", [
    ({"name": "  "}, "Give the template a name"), ({"name": "default -  ideal-ct"}, "already a template"), ({"kind": "other"}, "not a kind"),
    ({"columns": {"x": 0, "y": 2}}, "The Displacement column"), ({"columns": {"x": 1}}, "The Load column"), ({"columns": {"x": 1.5, "y": 2}}, "whole number"),
    ({"data_start": None}, "where the readings start"), ({"data_start": 9, "data_end": 8}, "comes before"), ({"sheet": 0}, "The sheet"),
    ({"delimiter": "ab"}, "single character")])
def test_a_template_that_cannot_work_is_refused(own, change, says):
    with pytest.raises(LibraryError, match=says):
        templates.save(own, copy(own, **change))
    assert len(own.list()) == 23


@pytest.mark.parametrize("template_id", [t.id for t in TemplateLibrary(config.TEMPLATES, config.TEMPLATES).list()] if config.TEMPLATES.exists() else [])
def test_every_built_in_template_survives_a_trip_through_a_version_2_workbook(own, template_id):
    old = own.get(template_id)
    name, data = templates.workbook(own, template_id)
    new = templates.bring_in(own, name, data)
    assert new.name == f"{old.name} (2)" and new.source == name
    same = ("kind", "columns", "data_start", "data_end", "delimiter", "sheet", "transforms", "units")
    assert {k: v for k, v in new.to_dict().items() if k in same} == {k: v for k, v in old.to_dict().items() if k in same}


def test_a_workbook_that_is_not_a_template_is_refused(own):
    book = openpyxl.Workbook()
    for i in range(20):
        book.active.append([f"Row {i}", i])
    data = io.BytesIO()
    book.save(data)
    for wrong in (data.getvalue(), b"text", file_of("ideal_ct")[2]):
        with pytest.raises(LibraryError, match="is not a file template"):
            templates.bring_in(own, "wrong.xlsx", wrong)
    assert len(own.list()) == 23


@pytest.mark.parametrize("test,kind", [("cold_scb", "four"), ("ideal_ct", "xy")])
def test_each_correction_is_labelled_by_the_reading_it_changes(own, tmp_path, test, kind):
    """D-5: change one correction at a time and see which reading moves."""
    s, name, data = file_of(test)
    path = tmp_path / name
    path.write_bytes(data)
    about = templates.KINDS[kind]
    plain = own.get(s.template)
    plain = type(plain).from_dict({**plain.to_dict(), "transforms": {}})
    before = engine.read_file(test, path, plain)
    for key, label in about["corrections"].items():
        changed = type(plain).from_dict({**plain.to_dict(), "transforms": {key: {"negative": 1}}})
        after = engine.read_file(test, path, changed)
        moved = [about["columns"][c] for c in about["columns"] if not np.array_equal(getattr(before, c), getattr(after, c))]
        assert moved == [label]


@pytest.mark.parametrize("test", ["ideal_ct", "htidt", "cold_scb", "dct", "beam"])
def test_trying_a_template_shows_what_the_calculation_gets(own, tmp_path, test):
    s, name, data = file_of(test)
    found = templates.try_on(own.get(s.template).to_dict(), name, data)
    path = tmp_path / name
    path.write_bytes(data)
    r = engine.run_file(test, path, own.get(s.template))
    x, y = engine.main_curve(r)
    assert found["problem"] == "" and found["readings"] == len(x)
    if test != "dct":                       # DCT and Cold SCB share a template, and the preview draws it as Cold SCB does
        assert found["x"] == x.tolist() and found["y"] == y.tolist()
    for (key, label), column in zip(templates.KINDS[own.get(s.template).kind]["columns"].items(), found["columns"], strict=True):
        v = getattr(r.data, key)
        assert column == {"name": label, "first": v[0], "smallest": v.min(), "largest": v.max()}
    assert len(found["rows"]) <= 30 and found["columns"][0]["first"] is not None
    assert bool(found["sheets"]) == name.endswith(".xlsx")


def test_trying_the_wrong_template_says_so_and_still_shows_the_file(own):
    _, name, data = file_of("ideal_ct")
    found = templates.try_on(copy(own, columns={"x": 40, "y": 41}), name, data)
    assert "No numeric data found" in found["problem"] and found["rows"]
    assert templates.try_on(copy(own), "bad.xlsx", b"no")["rows"] == []


def test_a_saved_result_keeps_the_template_it_was_calculated_with(own, tmp_path):
    library = Library(tmp_path)
    mix = library.create_mix("A", {"name": "One"})["id"]
    s, name, data = file_of("ideal_ct")
    mine = templates.save(own, copy(own))
    (saved,) = runs.load(library, mix, "A", "ideal_ct", mine, [(name, data)], [{"dimensions": dict(s.dimensions)}])
    changed = templates.save(own, {**mine.to_dict(), "units": {"x": "m", "y": "kN"}})
    assert runs.runs(library, mix) == [saved] and runs.chart(library, mix, saved["id"])["differs"] is False
    (after,) = runs.change(library, mix, saved["id"], "A", {}, changed)
    assert after["results"][1]["changed"] == [{"field": "File template", "old": "Lab copy", "new": "Lab copy (edited)"}]
    templates.remove(own, mine.id)
    assert runs.runs(library, mix) == [after]
