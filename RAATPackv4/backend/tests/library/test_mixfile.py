"""A mix as one file: it opens on another computer with everything it had, a damaged file changes nothing, and it never replaces a mix (SPEC M-7, plan task 47)."""
import io
import json
import re
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reports"))        # the mixes that the report tests make

from raatpack4.library import compare, dm, exclusions, files, mixfile, runs, samples, store, templates  # noqa: E402
from raatpack4.library.errors import LibraryError, NotFound  # noqa: E402
from raatpack4.library.store import Library  # noqa: E402
from report_mix import loader, new_mix, putter  # noqa: E402
from test_dm_report import saved as saved_dm  # noqa: E402

NAME = "Mix_A_20261224-181500.raatmix"
PASTED = "115\t1\t2310.4\t1330.2\t2315.9\t25\t\t2.344\t2.473\t5.2\nSCB\t1\t1100.5\t630.25\t1103.1\t25\t\t2.327\t2.473\t5.9\nSCB\t9\t1100.5\t630.25\t1103.1\t25\t\t2.327\t2.473\t5.9"


@pytest.fixture(scope="module")
def full(templates, tmp_path_factory):
    """A mix with something of everything, also what was corrected, left out and removed. It is made once, and no test changes it."""
    folder = tmp_path_factory.mktemp("first computer")
    library, mix_id = mix = new_mix(folder)
    load, put = loader(mix, templates), putter(mix)
    library.change_mix(mix_id, "Sam", {"gmm": 2.473, "client": "Someone", "notes": "é, °C, “quoted”\nsecond line"})
    big, cut, gone = (s["id"] for s in samples.save_paste(library, mix_id, "Ann", PASTED, {"115": "compacted", "SCB": "cut"}, tab="115"))
    samples.change(*mix, cut, "Ann", {"cut_from": big, "gmm": 2.48})
    early = put("SCB", "20", 6.2)                                       # saved before the sample that it was cut from
    samples.change(*mix, early, "Ann", {"cut_from": put("115", "20", 5.0, kind="compacted")})
    scb = [load("scb", 0, used=[cut], temperature_c=25), load("scb", 1, used=[gone], temperature_c=25), load("scb", 2, voids=7.1)]
    runs.change(*mix, scb[0]["id"], "Lee", {"picks": {"inflection": 2.8123456789012}, "dimensions": {**scb[0]["inputs"]["dimensions"], "thickness_mm": 50.1}})
    samples.remove(*mix, [gone], "Lee")                                 # its result stays, and names a sample that is gone
    exclusions.leave_out(*mix, scb[1]["id"], "", "Ann", "Cracked while cutting")
    load("hamburg", 1, used=[put("HAM", str(n), 6.9 + n / 10) for n in (1, 2)], temperature_c=50)
    runs.remove(*mix, load("ideal_ct", 0)["id"], "Sam")                 # removed, but still in the history
    test = saved_dm(mix, [put("AMPT", str(n), 6.5, tab="170") for n in (1, 2, 3)], ["ea"])
    dm.change(*mix, test["id"], "Sam", {"ref_temp_c": 21.0, "remove_files": [test["inputs"]["files"][-1]["sha256"]]})
    return SimpleNamespace(mix=mix, library=library, id=mix_id, folder=folder, data=mixfile.pack(library, mix_id, "Sam"), shown=shown(library, mix_id), rows=rows(library, mix_id))


@pytest.fixture
def other(tmp_path):
    """Another computer, with a mix of its own."""
    library = Library(tmp_path / "other computer")
    library.create_mix("Kim", {"name": "Another mix"})
    return library


def rows(library, mix_id):
    with library.open() as db:
        return mixfile._rows(db, mix_id)


def shown(library, mix_id):
    """Everything that the screens show about a mix, with every curve calculated again from its stored file."""
    every, tests = runs.runs(library, mix_id), dm.tests(library, mix_id)
    return json.loads(json.dumps({
        "mix": library.mix(mix_id), "samples": samples.samples(library, mix_id), "entered": samples.entered(library, mix_id), "side": compare.side_by_side(library, mix_id), "dm": tests,
        "charts": [runs.chart(library, mix_id, r["id"]) for r in every], "points": [runs.points(library, mix_id, r["id"]) for r in every], "curves": [dm.show(library, mix_id, t["id"]) for t in tests],
        "files": [files.fingerprint(runs.original(library, mix_id, r["id"])[1]) for r in every] + [files.fingerprint(dm.original(library, mix_id, t["id"], f["sha256"])[1]) for t in tests for f in t["inputs"]["files"]]}))


def state(library):
    """Everything saved on a computer."""
    with library.open() as db:
        tables = {t: [tuple(r) for r in db.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in mixfile.TABLES}
    return tables, {p.name: p.read_bytes() for p in (library.folder / "files").glob("*")}


# ---- on another computer ----

def test_it_opens_in_a_clean_copy_with_the_original_files_gone(full, templates, tmp_path):
    first = tmp_path / "first"
    shutil.copytree(full.folder, first)
    data = mixfile.pack(Library(first), full.id, "Sam")
    shutil.rmtree(first)
    clean = Library(tmp_path / "clean")
    assert mixfile.unpack(clean, "Kim", NAME, data) == {"mix": full.id, "already": None}
    assert shown(clean, full.id) == full.shown and not any(c["differs"] for c in full.shown["charts"])
    assert [m["name"] for m in clean.mixes()] == ["Mix A"] and {p.name for p in (clean.folder / "files").iterdir()} == {p.name for p in (full.folder / "files").iterdir()}


def test_every_row_and_every_digit_is_the_same(full, other):
    mixfile.unpack(other, "Kim", NAME, full.data)
    now = rows(other, full.id)
    last = now["history"].pop()
    assert now == full.rows and all(len(r) for r in full.rows.values()), "there is something in every table"
    assert (last["person"], last["action"], last["old"]) == ("Kim", "Opened from a mix file", NAME) and re.fullmatch(r"saved 20\d\d-\d\d-\d\dT[\d:]+\+00:00 by Sam", last["new"])
    assert [m["name"] for m in other.mixes()] == ["Mix A", "Another mix"]


def test_a_report_of_it_has_the_same_id_ending(full, other):
    """The last six characters of the ID stand for every result, input and file behind it (test_audit.py)."""
    from datetime import datetime
    from raatpack4.reports import audit, mix_report
    mixfile.unpack(other, "Kim", NAME, full.data)
    reports = [mix_report.of_mix(library, full.id, {"date": "", "technician": ""}) for library in (full.library, other)]
    for library, report in zip((full.library, other), reports):
        audit.attach(library, full.id, report, "Sam", datetime.now().astimezone())
    assert reports[0].audit.id[-6:] == reports[1].audit.id[-6:]


def test_work_goes_on_with_it(full, other):
    """Another computer does not have the lab's own templates. A result keeps its own copy, so it can be corrected there."""
    mixfile.unpack(other, "Kim", NAME, full.data)
    r = runs.runs(other, full.id)[2]
    [now] = [x for x in runs.change(other, full.id, r["id"], "Kim", {"air_voids_pct": 7.3}) if x["id"] == r["id"]]
    assert now["values"] == r["values"] and now["inputs"]["air_voids"]["pct"] == 7.3 and [x["person"] for x in now["results"]] == ["Sam", "Kim"]
    assert rows(full.library, full.id) == full.rows


def test_a_mix_with_only_a_name(tmp_path, other):
    library = Library(tmp_path / "empty")
    mix = library.create_mix("Sam", {"name": "Only a name"})
    assert other.mix(mixfile.unpack(other, "Kim", NAME, mixfile.pack(library, mix["id"], ""))["mix"]) == mix
    assert other.history(mix["id"])[-1]["new"].endswith("by someone who did not enter a name")


def test_the_file_can_be_read_without_the_program(full):
    with zipfile.ZipFile(io.BytesIO(full.data)) as z:
        assert z.testzip() is None
        text = z.read("mix.json").decode("utf-8")
        named = {r["file_name"]: r["file_sha256"] for r in json.loads(text)["rows"]["test_run"]}
        assert z.read(f"files/{named['SCB Demo File 1.xlsx']}").startswith(b"PK") and "“quoted”" in text and "IDEALCT Demo File 1.xlsx" in named
        assert len(z.namelist()) == 2 + len(list((full.folder / "files").iterdir()))
    assert str(full.folder) not in text and str(Path.home()) not in text and "Another mix" not in text


def test_only_the_mix_itself_is_in_its_file(full, tmp_path):
    folder = tmp_path / "two"
    shutil.copytree(full.folder, folder)
    library = Library(folder)
    second = library.create_mix("Sam", {"name": "Private to this computer"})
    samples.add(library, second["id"], "Sam", {"tab": "62", "kind": "cut", "type": "HAM", "number": "77", "air_voids_pct": 7})
    assert json.loads(zipfile.ZipFile(io.BytesIO(mixfile.pack(library, full.id, "Sam"))).read("mix.json"))["rows"] == full.rows


# ---- a mix that is already here ----

def test_a_mix_that_is_already_here_is_never_replaced(full, other):
    mixfile.unpack(other, "Kim", NAME, full.data)
    before = state(other)
    assert mixfile.unpack(other, "Kim", NAME, full.data) == {"mix": None, "already": {"id": full.id, "name": "Mix A", "same": True, "later_here": 0, "later_in_file": 0}}
    assert state(other) == before
    other.change_mix(full.id, "Kim", {"binder": "PG 64-22", "client": "Else"})
    newer = mixfile.pack(other, full.id, "Kim")
    already = mixfile.unpack(other, "Kim", NAME, full.data)["already"]
    assert (already["same"], already["later_here"], already["later_in_file"]) == (False, 2, 0), "the file is an earlier version"
    first = Library(other.folder.parent / "first")
    mixfile.unpack(first, "Sam", NAME, full.data)
    assert mixfile.unpack(first, "Sam", NAME, newer)["already"] == {"id": full.id, "name": "Mix A", "same": False, "later_here": 0, "later_in_file": 2}
    first.change_mix(full.id, "Sam", {"notes": "Changed on both"})
    already = mixfile.unpack(first, "Sam", NAME, newer)["already"]
    assert (already["later_here"], already["later_in_file"]) == (1, 2)
    with first.save() as db:
        db.execute("UPDATE sample SET air_voids_pct = 9.9 WHERE type = 'HAM' AND number = '1'")         # by hand, outside the program
        db.execute("UPDATE mix SET notes = ? WHERE id = ?", [full.shown["mix"]["notes"], full.id])
        db.execute("DELETE FROM history WHERE field = 'notes' AND new = 'Changed on both'")
    already = mixfile.unpack(first, "Sam", NAME, full.data)["already"]
    assert (already["same"], already["later_here"], already["later_in_file"]) == (False, 0, 0)


def test_a_second_copy_is_a_mix_of_its_own(full, other):
    mixfile.unpack(other, "Kim", NAME, full.data)
    ids = [full.id, *(mixfile.unpack(other, "Kim", NAME, full.data, copy=True)["mix"] for _ in range(2))]
    assert [other.mix(i)["name"] for i in ids] == ["Mix A", "Mix A (copy)", "Mix A (copy 2)"]
    every = [mixfile._ids(rows(other, i)) for i in ids]
    assert not set(every[0]) & set(every[1]) and not set(every[1]) & set(every[2]) and len(set(every[0])) == len(set(every[1]))

    def without_ids(value):
        """Each id is replaced by its place in the order in which the ids appear, so the same links give the same text."""
        seen = {}
        return re.sub(r"\b[0-9a-f]{32}\b", lambda m: str(seen.setdefault(m[0], len(seen))), json.dumps(value))
    one, two = shown(other, ids[0]), shown(other, ids[1])
    assert (one["mix"].pop("name"), two["mix"].pop("name")) == ("Mix A", "Mix A (copy)")
    same = without_ids(one) == without_ids(two)             # not in the assert itself, because pytest takes minutes to explain how such long texts differ
    assert same
    a, b = rows(other, ids[0]), rows(other, ids[1])
    assert not set(re.findall(r"\b[0-9a-f]{32}\b", json.dumps(b))) & set(re.findall(r"\b[0-9a-f]{32}\b", json.dumps(a))), "no text still names a sample of the other mix"
    assert [(h["action"], h["field"], h["old"], h["new"]) for h in b["history"][-1:]] == [("Changed a mix detail", "name", "Mix A", "Mix A (copy)")] and b["history"][-2]["action"] == mixfile.OPENED
    samples.change(other, ids[1], next(s["id"] for s in samples.samples(other, ids[1]) if s["label"] == "HAM · 1"), "Kim", {"air_voids_pct": 3.3})
    assert rows(other, ids[0]) == a


def test_a_copy_of_a_mix_that_is_not_here_is_the_mix_itself(full, other):
    assert mixfile.unpack(other, "Kim", NAME, full.data, copy=True) == {"mix": full.id, "already": None} and other.mix(full.id)["name"] == "Mix A"


# ---- a damaged file ----

def refused(library, data, words, name=NAME, person="Kim"):
    before = state(library)
    with pytest.raises(LibraryError, match=words) as said:
        mixfile.unpack(library, person, name, data)
    assert state(library) == before, "nothing was changed"
    return str(said.value)


def again(data, change=lambda about: None, seal=True, **parts):
    """The file with something changed in it. seal: as if RAAT-Pack itself had saved it that way."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        inside = {n: z.read(n) for n in z.namelist()}
    about = json.loads(inside["mix.json"])
    change(about)
    inside["mix.json"] = json.dumps(about).encode()
    if seal:
        inside["fingerprint.txt"] = files.fingerprint(inside["mix.json"]).encode()
    inside.update({k.replace("__", "/"): v for k, v in parts.items()})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, one in inside.items():
            if one is not None:
                z.writestr(n, one)
    return out.getvalue()


DAMAGED = "is damaged or was changed, so it was not opened. Nothing was changed on this computer"


@pytest.fixture(scope="module")
def small(templates, tmp_path_factory):
    """The file of a mix with one small machine file, to be damaged many times."""
    library, mix_id = mix = new_mix(tmp_path_factory.mktemp("small"))
    path = tmp_path_factory.mktemp("made up") / "one.csv"
    path.write_text("\n".join(f"{n / 10},{max(0.0, 5 - abs(n - 30) / 10):.3f}" for n in range(90)))
    template = next(t for t in templates.list() if t.id == "Default_-_HT-IDT")
    runs.load(library, mix_id, "Sam", "htidt", template, [("one.csv", path.read_bytes())], [{"dimensions": {"thickness_mm": 62, "diameter_mm": 150}}])
    return SimpleNamespace(id=mix_id, data=mixfile.pack(library, mix_id, "Sam"), rows=rows(library, mix_id), library=library)


def test_a_file_that_is_not_whole(small, other):
    assert not refused(other, b"", DAMAGED).startswith("/")
    for size in range(1, len(small.data), max(1, len(small.data) // 150)):
        refused(other, small.data[:size], DAMAGED)


def test_a_file_with_one_wrong_byte(small, tmp_path):
    """It is either refused, or the byte is one that the contents do not depend on, such as a date in the zip."""
    opened = 0
    for at in range(0, len(small.data), max(1, len(small.data) // 400)):
        data = bytearray(small.data)
        data[at] ^= 0x55
        try:
            about, kept = mixfile._read(NAME, bytes(data))
        except LibraryError as e:
            assert "Nothing was changed" in str(e)
            continue
        opened += 1
        assert about["rows"] == small.rows and all(files.fingerprint(one) == sha256 for sha256, one in kept.items())
    assert opened < 100, "most of the file matters"


def test_a_number_that_was_changed_by_hand(small, other):
    def change(about):
        r = about["rows"]["result"][0]
        r["outcome"] = r["outcome"].replace("5.0", "6.0")
    refused(other, again(small.data, change, seal=False), DAMAGED)


def test_a_machine_file_that_is_missing_changed_or_added(small, other):
    sha256 = small.rows["test_run"][0]["file_sha256"]
    for parts in ({f"files__{sha256}": None}, {f"files__{sha256}": b"1,2"}, {"files__" + "0" * 64: b"1,2"}, {"else.txt": b""}, {"fingerprint.txt": None}, {"mix.json": None}, {"mix.json": b"{"}):
        refused(other, again(small.data, **parts), DAMAGED)


def test_another_kind_of_file(small, other, full):
    workbook = files.read(full.folder, next(r["file_sha256"] for r in full.rows["test_run"] if r["file_name"].endswith(".xlsx")), "")
    assert refused(other, workbook, "is not a mix file. A mix file is made with", name="C:\\Tests\\SCB Demo File 1.xlsx").startswith("SCB Demo File 1.xlsx is not")
    refused(other, workbook, DAMAGED, name="renamed.raatmix")
    refused(other, again(small.data, lambda about: about.update(kind="Something else")), DAMAGED)


def test_a_file_from_a_newer_program(small, other):
    for newer in ({"layout": len(store.STEPS) + 1}, {"format": mixfile.FORMAT + 1}):
        refused(other, again(small.data, lambda about: about.update(newer)), "was saved by a newer RAAT-Pack 4. Install the newer version")


def test_contents_that_the_program_cannot_show(small, other):
    """The fingerprints are right, so it is not damaged, but nothing like it was ever saved by the program."""
    def row(table, **values):
        return lambda about: about["rows"][table][0].update(values)

    def named(name):
        return row("test_run", file_name=name)
    for change in (named("../outside.csv"), named("/etc/passwd"), named("..\\outside.csv"), row("mix", id="../x"), row("mix", id="F" * 32), row("mix", more=1), row("result", outcome="{"), row("result", outcome="[]"),
                   row("result", inputs="{}"), row("result", run_id="0" * 32), row("test_run", test="nothing"), row("test_run", position=None), lambda about: about["rows"]["mix"].append(about["rows"]["mix"][0]),
                   lambda about: about["rows"]["mix"].clear(), lambda about: about["rows"]["result"].clear(), lambda about: about.update(layout=0), lambda about: about.update(layout=-1),
                   lambda about: about["rows"]["mix"][0].pop("notes"), lambda about: about["rows"]["mix"][0].update({"name) VALUES (1); --": 1})):
        refused(other, again(small.data, change), "does not understand what is in it, so it was not opened. Nothing was changed")
    assert not list(other.folder.parent.glob("**/outside.csv"))

    def other_id(about):
        about["rows"] = json.loads(json.dumps(about["rows"]).replace(small.id, "not-an-id"))            # the same everywhere, so the rows still fit together
    refused(other, again(small.data, other_id), "does not understand what is in it")


@pytest.mark.parametrize("here, words", [(True, "could not be saved on this computer: No space left on device. The mix was not opened"),
                                         (False, "could not be checked, because this computer could not save a temporary copy: No space left on device. Nothing was changed")])
def test_the_disk_is_full(small, other, monkeypatch, here, words):
    """In the real library, or already in the temporary one. It is never said to be the fault of the file."""
    def full_disk(*_):
        raise OSError(28, "No space left on device")
    real = files.keep
    monkeypatch.setattr(files, "keep", lambda folder, data: full_disk() if (folder == other.folder) == here else real(folder, data))
    refused(other, small.data, words)


@pytest.mark.parametrize("here, words", [(True, "could not be saved on this computer: database or disk is full. The mix was not opened"),
                                         (False, "could not save a temporary copy: database or disk is full. Nothing was changed")])
def test_the_disk_is_full_for_the_rows(full, other, monkeypatch, here, words):
    real = mixfile._put

    def put(db, rows):
        if (Path(db.execute("PRAGMA database_list").fetchone()["file"]).parent.name == other.folder.name) == here:
            db.execute(f"PRAGMA max_page_count = {db.execute('PRAGMA page_count').fetchone()[0]}")          # no room for another page
        real(db, rows)
    monkeypatch.setattr(mixfile, "_put", put)
    refused(other, full.data, words)


def test_the_disk_is_full_at_the_very_end(full, other, monkeypatch):
    """Not all rows are written before the end of a save."""
    monkeypatch.setattr(mixfile, "_kept", lambda folder, db, *_: db.execute(f"PRAGMA max_page_count = {db.execute('PRAGMA page_count').fetchone()[0]}").fetchall() and db.execute("CREATE TABLE more (x)"))
    refused(other, full.data, "could not be saved on this computer: database or disk is full. The mix was not opened")


def test_someone_has_to_be_named(small, other):
    refused(other, small.data, "Enter your name first", person="")


# ---- saving ----

def test_a_stored_file_that_is_lost_or_damaged_is_named(full, tmp_path):
    """A mix file that cannot give the same results is worse than none."""
    folder = tmp_path / "damaged"
    shutil.copytree(full.folder, folder)
    library, by_name = Library(folder), {r["file_name"]: r["file_sha256"] for r in full.rows["test_run"]}
    (folder / "files" / by_name["SCB Demo File 1.xlsx"]).write_bytes(b"something else")
    with pytest.raises(LibraryError, match="The stored copy of SCB Demo File 1.xlsx has been changed or damaged"):
        mixfile.pack(library, full.id, "Sam")
    (folder / "files" / by_name["SCB Demo File 1.xlsx"]).unlink()
    with pytest.raises(LibraryError, match="The stored copy of SCB Demo File 1.xlsx is missing"):
        mixfile.pack(library, full.id, "Sam")
    with pytest.raises(NotFound):
        mixfile.pack(library, "0" * 32, "Sam")


def test_saving_one_changes_nothing(full):
    before = state(full.library)
    mixfile.pack(full.library, full.id, "Sam")
    assert state(full.library) == before


def test_a_change_at_the_same_moment_is_in_it_completely_or_not_at_all(small, tmp_path, monkeypatch):
    folder, real, found = tmp_path / "busy", mixfile._mix, []
    shutil.copytree(small.library.folder, folder)

    def busy(db, mix_id):
        def during(sql):
            if "FROM history" in sql:                                   # the last thing that is read
                with sqlite3.connect(folder / "mixes.db", timeout=0) as another:
                    try:
                        another.execute("UPDATE mix SET notes = 'meanwhile'")
                        another.commit()
                        found.append("saved in between")
                    except sqlite3.OperationalError as e:
                        found.append(str(e))
        db.set_trace_callback(during)
        return real(db, mix_id)
    monkeypatch.setattr(mixfile, "_mix", busy)
    mixfile.pack(Library(folder), small.id, "Sam")
    assert found == ["database is locked"]


# ---- later versions of the program ----

def test_every_table_and_every_link_goes_along(tmp_path):
    """A table that is added to the library later has to be added to the mix file too."""
    library = Library(tmp_path)
    with library.open() as db:
        tables = {n for n, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
        links = {k["from"] for t in tables for k in db.execute(f"PRAGMA foreign_key_list({t})")}
    assert tables == set(mixfile.TABLES) and links <= set(mixfile.IDS)


def test_a_file_from_an_older_version_is_brought_up_to_date(small, other, monkeypatch, tmp_path):
    monkeypatch.setattr(store, "STEPS", [*store.STEPS, "ALTER TABLE mix ADD COLUMN plant TEXT NOT NULL DEFAULT 'not known';"])
    monkeypatch.setattr(mixfile, "STEPS", store.STEPS)
    newer = Library(tmp_path / "newer")
    mixfile.unpack(newer, "Kim", NAME, small.data)
    assert newer.mix(small.id)["plant"] == "not known"
    now = rows(newer, small.id)
    now["mix"][0].pop("plant"), now["history"].pop()
    assert now == small.rows
