"""The example mixes are whole, marked wherever they go, and never mixed up with real ones (plan task 50)."""
import io
import re
import zipfile

import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4 import config
from raatpack4.library import catalog, dm, example_plan, examples, files, labels, links, mixfile, recheck, runs, samples
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library
from raatpack4.paste import table
from scripts import make_example_data

A, B = (examples.IDS[m] for m in "AB")
ALL_MADE_UP = "Example data. Everything in this mix is made up. None of it was measured."


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    """A computer on which the example mixes were added."""
    made = Library(tmp_path_factory.mktemp("examples"))
    assert [(m["name"], m["here"]) for m in examples.listed(made)] == [("Example Mix A", False), ("Example Mix B", False)]
    assert [(m["id"], m["here"]) for m in examples.add(made, "Sam")] == [(A, True), (B, True)]
    return made


@pytest.fixture
def mix(tmp_path):
    """An empty mix on another computer: what its library and its id are."""
    other = Library(tmp_path / "other")
    return other, other.create_mix("Sam", {"name": "Mix A"})["id"]


def example_file(mix_name, test, which=0):
    e = [e for e in example_plan.FILES if (e.mix, e.test) == (mix_name, test)][which]
    return e.name, (config.EXAMPLES / e.path).read_bytes()


def load(mix, test, templates, *loaded):
    template = templates.get(example_plan.TEMPLATES[test]) if test in example_plan.TEMPLATES else None
    return runs.load(*mix, "Sam", test, template, loaded, [{"dimensions": example_plan.SIZES[test]}] * len(loaded))


def pasted(mix, name, tab, text=None):
    text = text or example_plan.copied(example_plan.sheet(name, tab))
    return samples.save_paste(*mix, "Sam", text, {k["type"]: k["kind"] for k in samples.suggested_kinds(table.read(text))}, tab=tab)


# ---- they are whole ----

def test_both_mixes_have_their_tests_samples_and_details(library):
    for mix_id, name in (A, "A"), (B, "B"):
        of = [e for e in example_plan.FILES if e.mix == name]
        saved = runs.runs(library, mix_id)
        assert {k: library.mix(mix_id)[k] for k in example_plan.MIXES[name]} == example_plan.MIXES[name]
        assert sorted(r["file_name"] for r in saved) == sorted(e.name for e in of if e.test != "dynamic_modulus")
        assert [r["error"] for r in saved] == [""] * len(saved) and not any(r["since"] for r in saved)
        assert len(samples.samples(library, mix_id)) == sum(len(example_plan.weighed(name, tab)) for tab in labels.TABS)
    assert {r["test"] for r in runs.runs(library, A)} == set(catalog.READY)
    assert len(dm.tests(library, A)) == 1 and dm.tests(library, B) == []


def test_every_result_belongs_to_the_sample_of_its_file(library):
    by_name = {e.name: e for e in example_plan.FILES}
    for r in [*runs.runs(library, A), *runs.runs(library, B)]:
        e = by_name[r["file_name"]]
        assert [(s["label"], s["tab"]) for s in r["inputs"]["samples"]] == [(f"{example_plan.tested(e)} · {n}", example_plan.SAMPLES[e.test][0]) for n in e.samples]
        assert r["inputs"]["air_voids"]["pct"] == pytest.approx(sum(e.air_voids) / len(e.air_voids))
        assert {k: v for k, v in r["inputs"]["conditions"].items()} == {k: v for k, v in example_plan.CONDITIONS[e.test].items() if v is not None}


def test_every_cut_sample_is_linked_to_the_one_it_was_cut_from(library):
    for mix_id in A, B:
        found = {s["id"]: s for s in samples.samples(library, mix_id)}
        cut = [s for s in found.values() if s["kind"] == "cut"]
        assert cut and not any(s["notes"] for s in found.values())
        for s in cut:
            whole = found[s["cut_from"]]
            assert (whole["kind"], whole["number"], whole["tab"], labels.is_aged(whole["type"])) == ("compacted", s["number"], s["tab"], labels.is_aged(s["type"]))
            assert whole["air_voids_pct"] > s["air_voids_pct"] and whole["dry_g"] > s["dry_g"]


def test_there_is_an_aged_group_and_a_hamburg_test_that_stopped_early(library):
    assert {labels.is_aged(r["label"]) for r in runs.runs(library, A) if r["test"] == "ideal_ct"} == {True, False}
    hamburg = [r for r in runs.runs(library, B) if r["test"] == "hamburg"]
    assert [r["values"]["left"]["estimated"] for r in hamburg] == [False, True]
    assert not any(r["too_low"] for r in hamburg)


def test_the_dynamic_modulus_test_has_every_curve_and_no_warning(library):
    [one] = dm.tests(library, A)
    assert set(one["values"]["curves"]) == set(dm.CURVES) and one["warnings"] == [] and one["values"]["errors"] == {}
    assert [s["label"] for s in one["inputs"]["specimens"]] == ["AMPT · 1", "AMPT · 2", "AMPT · 3"]


def test_every_result_can_be_calculated_again(library):
    for mix_id in A, B:
        found = recheck.recheck(library, mix_id)
        assert found["states"]["same"] == found["results"] > 0 and found["bad_files"] == []


# ---- adding them ----

def test_adding_them_again_changes_nothing(library):
    before = {m: (library.history(m), library.mix(m)) for m in (A, B)}
    assert [m["here"] for m in examples.add(library, "Alex")] == [True, True]
    assert {m: (library.history(m), library.mix(m)) for m in (A, B)} == before and len(library.mixes()) == 2


def test_the_history_says_where_they_came_from(library):
    lines = library.history(A)
    assert {h["person"] for h in lines[:-1]} == {examples.BY} and lines[0]["action"] == "Created the mix"
    assert (lines[-1]["person"], lines[-1]["action"]) == ("Sam", mixfile.OPENED)


def test_nothing_is_saved_when_one_of_them_cannot_be_made(tmp_path, monkeypatch):
    library = Library(tmp_path)
    monkeypatch.setattr(config, "EXAMPLES", tmp_path / "not here")
    with pytest.raises(LibraryError, match="example files .* missing"):
        examples.add(library, "Sam")
    assert library.mixes() == [] and not (tmp_path / "files").exists()


# ---- the mark ----

def test_the_example_mixes_are_marked_and_so_is_a_copy_on_another_computer(library, mix):
    assert examples.about(library) == {A: ALL_MADE_UP, B: ALL_MADE_UP}
    other, own = mix
    there = mixfile.unpack(other, "Alex", "x.raatmix", mixfile.pack(library, B, "Sam"))["mix"]
    copy = mixfile.unpack(other, "Alex", "x.raatmix", mixfile.pack(library, B, "Sam"), copy=True)["mix"]
    other.change_mix(copy, "Alex", {"name": "Route 1", "project": "", "notes": ""})
    assert examples.about(other) == {there: ALL_MADE_UP, copy: ALL_MADE_UP}
    assert (examples.of(other, copy), examples.of(other, own)) == (ALL_MADE_UP, "")


def test_an_example_file_in_another_mix_marks_it_until_the_file_is_taken_out(mix, templates):
    s = v3_samples.get("htidt")
    real = s.file_path(s.specimens()[0])
    load(mix, "htidt", templates, (real.name, real.read_bytes()))
    assert examples.of(*mix) == ""
    run = load(mix, "htidt", templates, example_file("A", "htidt"))[-1]
    assert examples.of(*mix) == "Example data. 1 of the 2 machine files in this mix is made up, and was not measured."
    runs.remove(*mix, run["id"], "Sam")
    assert examples.of(*mix) == ""


def test_another_name_does_not_hide_an_example_file(mix, templates):
    load(mix, "htidt", templates, ("Route 1.csv", example_file("B", "htidt")[1]))
    assert examples.of(*mix) == ALL_MADE_UP


def test_dynamic_modulus_files_count_too(mix):
    ampt = [example_file("A", "dynamic_modulus", n) for n in (0, 1)]
    one = dm.add_files(*mix, None, "Sam", ampt)
    assert examples.of(*mix) == ALL_MADE_UP
    dm.change(*mix, one["id"], "Sam", {"remove_files": [files.fingerprint(data) for _, data in ampt]})
    assert examples.of(*mix) == ""
    dm.set_hirsch(*mix, one["id"], "Sam", "x.xlsx", (config.EXAMPLES / example_plan.BINDER).read_bytes(), False)
    assert examples.of(*mix) == ALL_MADE_UP


def test_pasted_example_samples_mark_a_mix_also_without_the_title_above_them(mix):
    rows = example_plan.copied(example_plan.sheet("B", "115")).splitlines(True)
    found = pasted(mix, "B", "115", "".join(rows[3:-3]))
    assert len(found) == 8 and examples.of(*mix) == ALL_MADE_UP
    samples.add(*mix, "Sam", {"tab": "115", "kind": "compacted", "type": "115", "number": "9", "dry_g": 4700.0, "in_water_g": 2700.0, "surface_dry_g": 4710.0, "k": 1.0, "air_voids_pct": 7.0})
    assert examples.of(*mix) == "Example data. 8 of the 9 samples in this mix are made up, and were not measured."
    samples.remove(*mix, [s["id"] for s in found], "Sam")
    assert examples.of(*mix) == ""


def test_a_sample_with_only_air_voids_is_not_an_example(mix):
    samples.add(*mix, "Sam", {"tab": "115", "kind": "compacted", "type": "115", "number": "1", "air_voids_pct": 7.2})
    assert examples.of(*mix) == ""


@pytest.mark.parametrize("test", [*example_plan.NAMES])
def test_no_file_of_the_lab_is_taken_for_an_example(test):
    s = v3_samples.get(test)
    assert not any(examples.is_file(s.file_path(f).read_bytes()) for f in s.files)


# ---- the table to practise pasting with ----

@pytest.mark.parametrize("name", ["A", "B"])
def test_the_workbook_shows_what_the_plan_says_and_pastes_without_a_note(mix, name):
    book = openpyxl.load_workbook(config.EXAMPLES / example_plan.table_path(name))
    assert book.sheetnames == [labels.TABS[tab] for tab, _ in example_plan.sheets(name)]
    for (tab, rows), ws in zip(example_plan.sheets(name), book.worksheets):
        shown = "".join("\t".join(_as_shown(c) for c in row) + "\n" for row in ws.iter_rows(max_col=10))
        assert shown == example_plan.copied(rows)
        read = table.read(shown)
        assert read.problem == "" and not any(r.problems or r.notes for r in read.samples)
        assert all(labels.suggest_kind(r.type) == ("cut" if r.type.removeprefix("LTOA ") in {p for *_, p, _ in example_plan.SAMPLES.values() if p} else "compacted") for r in read.samples)
        assert len(pasted(mix, name, tab, shown)) >= len(read.samples)
    assert not any(s["notes"] for s in samples.samples(*mix))
    with mix[0].open() as db:                               # the program suggests the right compacted sample for every cut one
        assert links.settled(db, mix[1]) == set()
    cut = [s for s in samples.samples(*mix) if s["kind"] == "cut"]
    assert all(s["cut_from_suggested"] for s in cut) and cut


def test_the_script_makes_the_same_workbook_again():
    for name in example_plan.MIXES:
        assert inside(make_example_data.air_void_table(name)) == inside((config.EXAMPLES / example_plan.table_path(name)).read_bytes())


def inside(data):
    with zipfile.ZipFile(io.BytesIO(data)) as book:          # another computer may pack the same workbook a little tighter
        return {name: book.read(name) for name in book.namelist()}


def _as_shown(cell):
    """What Excel puts on the clipboard for a cell."""
    if cell.value is None:
        return ""
    if isinstance(cell.value, str):
        return cell.value
    decimals = re.fullmatch(r"0(?:\.(0+))?|General", cell.number_format)[1]
    return f"{cell.value:.{len(decimals or '')}f}"


def test_the_instructions_say_what_the_plan_says(templates):
    """The template, sizes, conditions and samples to enter are the ones that the example mixes were made with."""
    said = (config.EXAMPLES / "README.md").read_text(encoding="utf-8")
    rows = {cells[1]: " | ".join(cells[2:]) for line in said.splitlines() if (cells := [c.strip() for c in line.split("|")]) and len(cells) > 3}
    for test, sizes in example_plan.SIZES.items():
        row, conditions = rows[example_plan.NAMES[test]], example_plan.CONDITIONS[test]
        names = {d.key: d.label.lower().split(" (")[0].removesuffix(" length") for d in catalog.dimensions(test)}
        assert f"`{example_plan.NAMES[test]}`" in row
        assert (templates.get(example_plan.TEMPLATES[test]).name if test in example_plan.TEMPLATES else "none needed") in row
        assert (", ".join(f"{names[k]} {v:g}" for k, v in sizes.items()) or "| none |") in row
        assert re.findall(r"-?\d[\d,]*", row.split(" | ")[3].replace(",000", "000")) == [f"{v:g}" for v in conditions.values()]
        assert row.split(" | ")[4].split(",")[0] == (example_plan.SAMPLES[test][3] or example_plan.SAMPLES[test][1])
    for e in example_plan.FILES:
        if e.test == "hamburg":
            assert re.findall(r"\d+", rows[e.name.removesuffix(".xlsx")]) == [str(n) for n in e.samples]
    assert re.findall(r"\d+", rows["Example A APA run 1, 2, 3 and 4"]) == [str(n) for e in example_plan.FILES if e.test == "apa" for n in e.samples]
    given = [v for k in ("volumetrics", "gradation") for v in example_plan.DYNAMIC[k].values()]
    text = said[said.index("**Dynamic Modulus**"):].split("\n")[0]
    assert all(re.search(rf"(?<![\d.]){v:g}(?:\.0)?(?![\d])", text) for v in given) and example_plan.DYNAMIC["binder"]["grade"] in text


def test_every_file_in_the_folder_is_known(tmp_path):
    known = {line.split()[0] for line in config.EXAMPLE_FILES.read_text(encoding="utf-8").splitlines()}
    here = [p for p in config.EXAMPLES.glob("Example Mix */**/*") if p.is_file() and not p.name.startswith((".", "~$"))]
    assert len(here) == len(example_plan.FILES) + 3 and all(files.fingerprint(p.read_bytes()) in known for p in here)
    make_example_data.remember(here, tmp_path / "list.txt")          # and a new file is only ever added to the list
    before = (tmp_path / "list.txt").read_text(encoding="utf-8")
    (tmp_path / "new.csv").write_bytes(b"new")
    make_example_data.remember([*here[:1], tmp_path / "new.csv"], tmp_path / "list.txt")
    assert (tmp_path / "list.txt").read_text(encoding="utf-8") == f"{before}{files.fingerprint(b'new')}  new.csv\n"


# ---- the files to practice with ----

def test_the_practice_files_are_the_example_files(tmp_path):
    folder = examples.practice_files(tmp_path)
    copied = {str(p.relative_to(folder).as_posix()): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    about = copied.pop("About these files.txt").decode("utf-8")
    assert copied == {str(p.relative_to(config.EXAMPLES).as_posix()): p.read_bytes() for p in config.EXAMPLES.rglob("*") if p.suffix in (".xlsx", ".csv")}
    assert "Everything in this folder is made up." in about and "example_plan" not in about, "nothing about the program's own code"


def test_practice_files_that_are_there_are_left_alone(tmp_path):
    folder = examples.practice_files(tmp_path)
    changed, gone = folder / example_plan.table_path("A"), folder / example_plan.BINDER
    changed.write_bytes(b"typed over")
    gone.unlink()
    examples.practice_files(tmp_path)
    assert changed.read_bytes() == b"typed over" and gone.read_bytes() == (config.EXAMPLES / example_plan.BINDER).read_bytes()


def test_practice_files_that_cannot_be_saved_say_where(tmp_path):
    (tmp_path / "practice files").write_text("a file with the name of the folder")
    with pytest.raises(LibraryError, match="The practice files could not be put in .*practice files"):
        examples.practice_files(tmp_path)
