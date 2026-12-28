"""Samples are saved exactly as pasted, and only once the engineer has confirmed them."""
from functools import partial

import pytest

from raatpack4.library import labels
from raatpack4.library import samples as library_samples
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.samples import samples, suggested_kinds, types
from raatpack4.library.store import Library

ROW = "{}\t{}\t4500.{}\t2650.0\t4650.0\t25.0\t1.000\t2.250\t2.500\t10.0"
TEXT = "\n".join([ROW.format("115", 1, 1), ROW.format("", 2, 2), ROW.format("SCB/DCT", 1, 3), "Ave\t\t\t\t\t\t\t\t\t10.0"])
KINDS = {"115": "compacted", "SCB/DCT": "cut"}
save_paste = partial(library_samples.save_paste, tab="115")
preview = partial(library_samples.preview, tab="115")


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path)


@pytest.fixture
def mix(library):
    return library.create_mix("A", {"name": "One"})["id"]


def test_a_preview_saves_nothing(library, mix):
    table = preview(library, mix, TEXT)
    assert len(table.samples) == 3 and samples(library, mix) == []
    assert suggested_kinds(table) == [{"type": "115", "kind": "compacted", "samples": 2}, {"type": "SCB/DCT", "kind": "cut", "samples": 1}]


def test_every_value_is_saved_and_found_after_reopening(tmp_path, library, mix):
    saved = save_paste(library, mix, "A", TEXT + "\n", KINDS)
    assert samples(Library(tmp_path), mix) == saved
    assert [(s["label"], s["kind"], s["dry_g"]) for s in saved] == [
        ("115 · 1", "compacted", 4500.1), ("115 · 2", "compacted", 4500.2), ("SCB/DCT · 1", "cut", 4500.3)]
    assert {k: saved[0][k] for k in ("in_water_g", "surface_dry_g", "water_temp_c", "k", "gmb", "gmm", "air_voids_pct")} == dict(
        in_water_g=2650.0, surface_dry_g=4650.0, water_temp_c=25.0, k=1.0, gmb=2.25, gmm=2.5, air_voids_pct=10.0)
    assert library.mixes()[0]["samples"] == 3


def test_the_pasted_text_is_kept_word_for_word_and_each_sample_points_to_its_row(library, mix):
    save_paste(library, mix, "B", TEXT, {"115": "compacted"}, leave_out=[3])
    with library.open() as db:
        kept = db.execute("SELECT * FROM paste").fetchall()
        lines = [(r["paste_id"], r["paste_line"]) for r in db.execute("SELECT * FROM sample ORDER BY position")]
    assert [(k["text"], k["left_out"], k["person"]) for k in kept] == [(TEXT, "[3]", "B")]
    assert lines == [(kept[0]["id"], 1), (kept[0]["id"], 2)]
    assert [(h["person"], h["action"], h["new"]) for h in library.history(mix)[1:]] == [
        ("B", "Pasted a sample", "115 · 1"), ("B", "Pasted a sample", "115 · 2")]


def test_what_the_engineer_chose_wins_over_the_suggestion(library, mix):
    assert {s["kind"] for s in save_paste(library, mix, "A", ROW.format("Cores", 1, 1), {"cores": "compacted"})} == {"compacted"}


@pytest.mark.parametrize("text,kinds,leave_out,says", [
    (TEXT.replace("4500.2", "abc"), KINDS, [], 'Row 2 still has a problem: Wt in Air is "abc"'),
    (TEXT, {"115": "compacted"}, [], "Choose compacted or cut for SCB/DCT"), (TEXT, {**KINDS, "115": "maybe"}, [], "Choose compacted or cut for 115"),
    (TEXT, KINDS, [1, 2, 3], "nothing to save"), ("115\t1", KINDS, [], "This has 2 columns"),
])
def test_if_one_row_is_refused_nothing_at_all_is_saved(library, mix, text, kinds, leave_out, says):
    with pytest.raises(LibraryError, match=says):
        save_paste(library, mix, "A", text, kinds, leave_out)
    with library.open() as db:
        assert [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("sample", "paste")] == [0, 0]
    assert len(library.history(mix)) == 1


def test_nothing_is_saved_without_a_name(library, mix):
    with pytest.raises(LibraryError, match="Enter your name"):
        save_paste(library, mix, "", TEXT, KINDS)
    assert samples(library, mix) == []


def test_pasting_the_same_table_twice_adds_nothing(library, mix):
    first = save_paste(library, mix, "A", TEXT, KINDS)
    assert [r.problems for r in preview(library, mix, TEXT).samples] == [
        ["115 · 1 is already in this tab."], ["115 · 2 is already in this tab."], ["SCB/DCT · 1 is already in this tab."]]
    with pytest.raises(LibraryError, match="already in this tab"):
        save_paste(library, mix, "A", TEXT, KINDS)
    assert samples(library, mix) == first


def test_a_second_table_is_added_after_the_first(library, mix):
    save_paste(library, mix, "A", TEXT, KINDS)
    save_paste(library, mix, "A", ROW.format("Hamburg", 1, 9), {"Hamburg": "cut"})
    assert [s["label"] for s in samples(library, mix)] == ["115 · 1", "115 · 2", "SCB/DCT · 1", "Hamburg · 1"]


def test_another_mix_may_use_the_same_numbers(library, mix):
    save_paste(library, mix, "A", TEXT, KINDS)
    other = library.create_mix("A", {"name": "Two"})["id"]
    assert len(save_paste(library, other, "A", TEXT, KINDS)) == 3
    assert len(samples(library, mix)) == 3


def test_a_mismatch_is_still_pointed_out_after_saving(library, mix):
    """By hand: 100 x (1 - 4500.1 / 2000 / 2.5) = 9.998, shown as 10.00."""
    saved = save_paste(library, mix, "A", TEXT.replace("2.500\t10.0", "2.500\t6.5", 1), KINDS)
    assert [s["notes"] for s in saved] == [["Air voids are 6.5% in the table, but the weights give 10.00%."], [], []]
    assert saved[0]["air_voids_pct"] == 6.5


def test_columns_beside_the_table_are_kept(library, mix):
    text = ROW.format("115", 1, 1) + "\t15.2"
    assert save_paste(library, mix, "A", text, KINDS)[0]["extra"] == {"Column 11": "15.2"}


def test_a_missing_mix_says_so(library):
    for ask in (lambda: samples(library, "x"), lambda: preview(library, "x", TEXT), lambda: save_paste(library, "x", "A", TEXT, KINDS)):
        with pytest.raises(NotFound):
            ask()


def test_labels():
    assert labels.label("115", "12") == "115 · 12"
    assert labels.is_aged("LTOA 115") and not labels.is_aged("115")


def test_each_type_is_averaged_on_its_own(library, mix):
    """By hand. 115: 6, 7, 8 -> average 7, standard deviation 1. LTOA 115: 9 and a blank -> average 9, no deviation."""
    def row(sample_type, number, voids):
        return "\t".join([sample_type, str(number), *[""] * 7, voids])
    text = "\n".join([row("115", 1, "6"), row("LTOA 115", 1, "9"), row("115", 2, "7"), row("ltoa 115", 2, ""), row("115", 3, "8")])
    found = types(save_paste(library, mix, "A", text, {"115": "compacted", "LTOA 115": "compacted"}))
    assert [(t["type"], len(t["samples"]), t["with_air_voids"], t["average"], t["sd"]) for t in found] == [
        ("115", 3, 3, 7.0, 1.0), ("LTOA 115", 2, 1, 9.0, None)]
