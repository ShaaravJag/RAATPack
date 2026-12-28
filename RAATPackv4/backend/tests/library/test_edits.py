"""Any field of a saved sample can be corrected, and the record shows what it was, who changed it and when."""
import json

import pytest

from raatpack4.added.air_voids import as_excel_shows
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.samples import add, change, remove, samples, save_paste, types
from raatpack4.library.store import Library

ROW = "{}\t{}\t4500.0\t2650.0\t4650.0\t25.0\t1.000\t2.250\t2.500\t10.0"
TEXT = "\n".join([ROW.format("115", 1) + "\t15.2", ROW.format("115", 2), ROW.format("SCB/DCT", 1)])


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    mix_id = library.create_mix("A", {"name": "One"})["id"]
    save_paste(library, mix_id, "A", TEXT, {"115": "compacted", "SCB/DCT": "cut"}, tab="115")
    return library, mix_id


def ids(mix):
    return [s["id"] for s in samples(*mix)]


@pytest.mark.parametrize("field,new,was,now", [
    ("tab", "62", "115", "62"), ("kind", "cut", "compacted", "cut"), ("type", " LTOA  115 ", "115", "LTOA 115"), ("number", "12A", "1", "12A"),
    ("dry_g", 4501.3, "4500.0", 4501.3), ("in_water_g", 2651.0, "2650.0", 2651.0), ("surface_dry_g", 4650.2, "4650.0", 4650.2),
    ("water_temp_c", 24.0, "25.0", 24.0), ("k", 0.998271, "1.0", 0.998271), ("gmb", 2.251, "2.25", 2.251), ("gmm", 2.512, "2.5", 2.512),
    ("air_voids_pct", 9.7, "10.0", 9.7), ("air_voids_pct", None, "10.0", None)])
def test_every_field_can_be_changed_and_nothing_else_moves(mix, field, new, was, now):
    before = samples(*mix)
    after = change(*mix, before[0]["id"], "B", {field: new})
    assert after[0][field] == now
    same = [k for k in before[0] if k not in (field, "label", "notes", "edits", "cut_from_suggested")]
    assert {k: after[0][k] for k in same} == {k: before[0][k] for k in same}
    # A suggested match is worked out from the names and never stored, so it may differ. Everything stored may not.
    assert [{**s, "cut_from_suggested": None} for s in after[1:]] == [{**s, "cut_from_suggested": None} for s in before[1:]]
    text = None if now is None else str(now)
    assert [(e["person"], e["field"], e["old"], e["new"]) for e in after[0]["edits"]] == [("B", field, was, text)]
    last = mix[0].history(mix[1])[-1]
    assert (last["action"], last["sample_id"], last["old"], last["new"]) == ("Changed a sample", before[0]["id"], was, text) and last["at"]
    assert samples(Library(mix[0].file.parent), mix[1]) == after


def test_a_column_beside_the_table_can_be_changed_but_not_invented(mix):
    first = ids(mix)[0]
    assert change(*mix, first, "B", {"extra": {"Column 11": "15.4", "Other": "1"}})[0]["extra"] == {"Column 11": "15.4"}
    assert [(e["field"], e["old"], e["new"]) for e in samples(*mix)[0]["edits"]] == [("extra:Column 11", "15.2", "15.4")]


def test_renaming_moves_the_sample_to_its_new_type_and_the_averages_follow(mix):
    """By hand: with 115 · 2 at 8.0 the 115 average is 9.0. Once 115 · 1 is an LTOA 115, each type is one sample."""
    first, second, _ = ids(mix)
    found = change(*mix, second, "B", {"air_voids_pct": 8.0})
    assert types(found)[0]["average"] == 9.0
    found = change(*mix, first, "B", {"type": "LTOA 115"})
    assert found[0]["label"] == "LTOA 115 · 1"
    assert [(t["type"], t["average"]) for t in types(found)] == [("LTOA 115", 10.0), ("115", 8.0), ("SCB/DCT", 10.0)]


def test_a_changed_weight_never_changes_the_air_voids_by_itself(mix):
    """By hand: 4400 / 2000 = 2.200, and 100 x (1 - 2.2 / 2.5) = 12.0."""
    found = change(*mix, ids(mix)[0], "B", {"dry_g": 4400.0})[0]
    assert (found["gmb"], found["air_voids_pct"]) == (2.25, 10.0)
    assert found["notes"] == ["The specific gravity is 2.25 in the table, but the weights give 2.2000.",
                              "Air voids are 10% in the table, but the weights give 12.00%."]


@pytest.mark.parametrize("values,says", [
    ({"type": "115", "number": "2"}, "115 · 2 is already in the 115 mm tab"), ({"number": " 2 "}, "already in the 115 mm tab"),
    ({"type": "scb/dct", "kind": "cut"}, "already in the 115 mm tab"), ({"number": " "}, "Enter a sample ID"), ({"type": None}, "Enter a sample type"),
    ({"tab": "150"}, "Choose one of the tabs"), ({"kind": None}, "compacted or cut"), ({"dry_g": float("nan")}, "should be a number"),
    ({"surface_dry_g": 2600.0}, "must be larger than the weight in water"), ({"dry_g": 0.0}, "must be more than zero")])
def test_a_change_that_cannot_be_right_changes_nothing(mix, values, says):
    before, lines = samples(*mix), len(mix[0].history(mix[1]))
    with pytest.raises(LibraryError, match=says):
        change(*mix, before[0]["id"], "B", {"k": 0.999, **values})
    assert samples(*mix) == before and len(mix[0].history(mix[1])) == lines


def test_saving_without_a_change_writes_nothing(mix):
    lines = len(mix[0].history(mix[1]))
    change(*mix, ids(mix)[0], "B", {"type": "115", "number": "1", "dry_g": 4500, "extra": {"Column 11": "15.2"}})
    assert len(mix[0].history(mix[1])) == lines


def test_two_samples_can_trade_numbers_through_a_spare_one(mix):
    first, second, _ = ids(mix)
    for sample, number in ((first, "x"), (second, "1"), (first, "2")):
        change(*mix, sample, "B", {"number": number})
    assert [s["label"] for s in samples(*mix)] == ["115 · 2", "115 · 1", "SCB/DCT · 1"]
    assert [(e["old"], e["new"]) for e in samples(*mix)[0]["edits"]] == [("1", "x"), ("x", "2")]


def test_the_pasted_text_stays_as_it_was(mix):
    change(*mix, ids(mix)[0], "B", {"dry_g": 4400.0, "type": "LTOA 115"})
    with mix[0].open() as db:
        assert [r["text"] for r in db.execute("SELECT text FROM paste")] == [TEXT]


def test_a_change_needs_a_name_and_a_sample_that_is_there(mix):
    other = mix[0].create_mix("A", {"name": "Two"})["id"]
    with pytest.raises(LibraryError, match="Enter your name"):
        change(*mix, ids(mix)[0], "", {"number": "9"})
    assert samples(*mix)[0]["number"] == "1"
    for where, sample in ((mix[1], "x"), (other, ids(mix)[0])):
        with pytest.raises(NotFound, match="not in the mix"):
            change(mix[0], where, sample, "B", {"number": "9"})


@pytest.mark.parametrize("value,decimals,shown", [(2.2455, 3, 2.246), (2.2454999, 3, 2.245), (1.005, 2, 1.01), (6.85, 1, 6.9), (-0.25, 1, -0.3), (10.0, 1, 10.0)])
def test_rounding_is_the_same_as_excels(value, decimals, shown):
    assert as_excel_shows(value, decimals) == shown


# ---- typing a sample, and taking samples out ----

TYPED = dict(tab="115", kind="compacted", type=" LTOA  115", number="7", dry_g=4500.0, in_water_g=2650.0, surface_dry_g=4650.0,
             water_temp_c=25.0, k=1.0, gmb=2.25, gmm=2.5, air_voids_pct=10.0)


def test_a_typed_sample_is_saved_after_the_pasted_ones(mix):
    after = add(*mix, "B", TYPED)
    assert {k: after[-1][k] for k in TYPED} == {**TYPED, "type": "LTOA 115"} and len(after) == 4
    last = mix[0].history(mix[1])[-1]
    assert (last["person"], last["action"], last["sample_id"], last["new"]) == ("B", "Typed a sample", after[-1]["id"], "LTOA 115 · 7")


def test_only_a_type_and_a_number_are_needed(mix):
    found = add(*mix, "B", {"tab": "beams", "kind": "cut", "type": "Beam", "number": "1"})[-1]
    assert (found["tab"], found["air_voids_pct"], found["notes"]) == ("beams", None, [])


@pytest.mark.parametrize("values,says", [
    ({"type": "115", "number": "1"}, "115 · 1 is already in the 115 mm tab"), ({"number": ""}, "Enter a sample ID"), ({"tab": None}, "Choose one of the tabs"),
    ({"kind": None}, "compacted or cut"), ({"in_water_g": 4650.0}, "must be larger than the weight in water")])
def test_a_typed_sample_meets_the_same_rules(mix, values, says):
    with pytest.raises(LibraryError, match=says):
        add(*mix, "B", {**TYPED, **values})
    assert len(samples(*mix)) == 3


def test_a_removed_sample_leaves_the_averages_and_the_record_keeps_every_value(mix):
    """By hand: 115 · 1 is 8.0 and 115 · 2 is 10.0, so the average goes from 9.0 to 10.0."""
    first = ids(mix)[0]
    assert types(change(*mix, first, "B", {"air_voids_pct": 8.0}))[0]["average"] == 9.0
    after = remove(*mix, [first], "B")
    assert [s["label"] for s in after] == ["115 · 2", "SCB/DCT · 1"] and types(after)[0]["average"] == 10.0
    last = mix[0].history(mix[1])[-1]
    kept = json.loads(last["old"])
    assert (last["person"], last["action"], last["sample_id"]) == ("B", "Removed a sample", first)
    assert (kept["type"], kept["number"], kept["dry_g"], kept["air_voids_pct"], kept["extra"], kept["paste_line"]) == ("115", "1", 4500.0, 8.0, {"Column 11": "15.2"}, 1)
    assert len(save_paste(*mix, "A", ROW.format("115", 1), {"115": "compacted"}, tab="115")) == 3       # its number is free again


def test_samples_are_removed_together_or_not_at_all(mix):
    before, lines = samples(*mix), len(mix[0].history(mix[1]))
    with pytest.raises(NotFound):
        remove(*mix, [before[0]["id"], "x"], "B")
    with pytest.raises(LibraryError, match="Enter your name"):
        remove(*mix, [before[0]["id"]], "")
    assert samples(*mix) == before and len(mix[0].history(mix[1])) == lines
    assert remove(*mix, [s["id"] for s in before], "B") == []
