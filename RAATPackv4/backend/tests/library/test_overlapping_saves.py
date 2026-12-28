"""Two saves at the same moment, for example from two open windows, never undo each other. Found while testing Dynamic Modulus (plan task 32)."""
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import dm, runs, samples, store
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library

AMPT = [(p.name, p.read_bytes()) for s in [v3_samples.get("dynamic_modulus")] for p in map(s.file_path, s.specimens())]


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


def together(*saves):
    with ThreadPoolExecutor(len(saves)) as pool:
        return [job.result() for job in [pool.submit(save) for save in saves]]


def slow(monkeypatch, module, name):
    """Make the moment between reading and saving long enough for the other save to come in."""
    real = getattr(module, name)

    def slowly(*args, **more):
        out = real(*args, **more)
        time.sleep(0.15)
        return out
    monkeypatch.setattr(module, name, slowly)


def test_steps_of_a_dynamic_modulus_test(mix):
    test = dm.add_files(*mix, None, "A", AMPT[:2])["id"]
    first = dm.show(*mix, test)["inputs"]["files"][0]
    together(lambda: dm.change(*mix, test, "A", {"remove_files": [first["sha256"]]}), lambda: dm.add_files(*mix, test, "A", AMPT[2:3]), lambda: dm.change(*mix, test, "A", {"ref_temp_c": 4}),
             lambda: dm.change(*mix, test, "A", {"binder": {"method": "pg", "grade": "PG 64-22"}}))
    now = dm.show(*mix, test)
    assert {f["name"] for f in now["inputs"]["files"]} == {AMPT[1][0], AMPT[2][0]}, "the file that was taken out stays out"
    assert now["inputs"]["ref_temp_c"] == 4 and now["values"]["binder"]["A"] == 10.98 and len(now["results"]) == 5


def test_corrections_of_a_result(mix, templates, monkeypatch):
    s = v3_samples.get("ideal_ct")
    f = s.specimens()[0]
    (run,) = runs.load(*mix, "A", "ideal_ct", templates.get(s.template), [(f.name, s.file_path(f).read_bytes())], [{"dimensions": dict(s.dimensions)}])
    thickness = next(k for k in run["inputs"]["dimensions"] if k.startswith("thickness"))
    slow(monkeypatch, runs, "_differences")
    together(lambda: runs.change(*mix, run["id"], "A", {"dimensions": {thickness: 61.0}}), lambda: runs.change(*mix, run["id"], "A", {"air_voids_pct": 6.8}))
    (now,) = runs.runs(*mix)
    assert (now["inputs"]["dimensions"][thickness], now["inputs"]["air_voids"]["pct"]) == (61.0, 6.8) and len(now["results"]) == 3


def test_corrections_of_a_sample(mix, monkeypatch):
    (sample,) = samples.add(*mix, "A", {"tab": "115", "kind": "compacted", "type": "115", "number": "1", "air_voids_pct": 7.0, "gmm": 2.5})
    slow(monkeypatch, samples, "_checked")
    together(lambda: samples.change(*mix, sample["id"], "A", {"air_voids_pct": 6.5}), lambda: samples.change(*mix, sample["id"], "A", {"gmm": 2.6}))
    (now,) = samples.samples(*mix)
    assert (now["air_voids_pct"], now["gmm"]) == (6.5, 2.6)


def test_corrections_of_the_mix_details_keep_a_true_history(mix, monkeypatch):
    library, mix_id = mix
    slow(monkeypatch, store, "_mix")
    together(*(lambda gmm=gmm: library.change_mix(mix_id, "A", {"gmm": gmm}) for gmm in (2.5, 2.6)))
    first, second = [h for h in library.history(mix_id) if h["field"] == "gmm"]
    assert first["old"] is None and second["old"] == first["new"] and float(second["new"]) == library.mix(mix_id)["gmm"], "each line says what was really there before"


def test_two_samples_added_together_keep_their_own_place(mix, monkeypatch):
    slow(monkeypatch, samples, "new_id")
    together(*(lambda n=n: samples.add(*mix, "A", {"tab": "115", "kind": "compacted", "type": "115", "number": n}) for n in "123"))
    with mix[0].open() as db:
        assert [r["position"] for r in db.execute("SELECT position FROM sample ORDER BY position")] == [1, 2, 3]


def test_nothing_is_saved_without_waiting_its_turn(mix, monkeypatch):
    with pytest.raises(sqlite3.OperationalError, match="readonly"), mix[0].open() as db:
        store.record(db, mix[1], "A", "Something")
    monkeypatch.setattr(store, "WAIT", 0.1)
    with mix[0].save(), pytest.raises(LibraryError, match="still being saved"):
        mix[0].create_mix("A", {"name": "Two"})
    assert [m["name"] for m in mix[0].mixes()] == ["One"]
