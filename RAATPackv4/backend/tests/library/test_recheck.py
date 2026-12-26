"""Recheck: every saved result is calculated again, and a changed file or number is found and named (SPEC A-6, plan task 48)."""
import json
import re
import shutil
import sqlite3
from pathlib import Path

import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, dm, mixfile, recheck, runs
from raatpack4.library.errors import NotFound
from raatpack4.library.store import Library
from test_mixfile import full, loader, new_mix, putter, saved_dm, state  # noqa: F401  (full is a fixture)

ELSEWHERE = "Python 3.12.16, NumPy 2.5.4, SciPy 1.18.1, Windows AMD64"


@pytest.fixture
def mix(full, tmp_path):  # noqa: F811
    """A copy of the mix with something of everything, to be damaged."""
    shutil.copytree(full.folder, tmp_path / "copy")
    return Library(tmp_path / "copy"), full.id


def by_hand(mix, sql, values=()):
    """Change the library outside the program, which itself never changes a saved result."""
    with sqlite3.connect(mix[0].folder / "mixes.db") as db:
        [trigger] = db.execute("SELECT sql FROM sqlite_master WHERE name = 'a_result_is_never_changed'").fetchone()
        db.execute("DROP TRIGGER a_result_is_never_changed")
        assert db.execute(sql, values).rowcount >= 1
        db.execute(trigger)


def rewrite(mix, where, change, column="outcome"):
    """Change what is saved in the results that `where` picks. Gives back how many there are."""
    with mix[0].open() as db:
        found = db.execute(f"SELECT result.id, result.{column} AS text FROM result JOIN test_run ON test_run.id = run_id WHERE {where}").fetchall()
    for r in found:
        value = json.loads(r["text"])
        value = change(value) or value
        by_hand(mix, f"UPDATE result SET {column} = ? WHERE id = ?", [json.dumps(value), r["id"]])
    return len(found)


def newest(test, name=""):
    return f"result.id = (SELECT MAX(r.id) FROM result r JOIN test_run t ON t.id = r.run_id WHERE t.test = '{test}' AND t.file_name LIKE '%{name}')"


def checked(mix):
    """Everything that is not the same, as (test, sample or file, which result, what was found)."""
    before, found = state(mix[0]), recheck.recheck(*mix)
    assert state(mix[0]) == before, "a recheck changes nothing"
    return found, [(t["test"], t["label"], n, r) for t in found["tests"] for n, r in enumerate(t["results"]) if r["state"] != recheck.SAME]


# ---- nothing was changed ----

def test_an_untouched_mix_passes(full, mix):  # noqa: F811
    found, wrong = checked(mix)
    assert wrong == [] and found["states"] == {"same": len(full.rows["result"]), "close": 0, "different": 0, "not_run": 0}
    assert found["results"] == len(full.rows["result"]) == 10, "also the earlier results, and those of a file that was removed"
    assert found["files"] == len(list((mix[0].folder / "files").iterdir())), "every stored file is behind at least one result"
    assert found["values"] == sum(recheck._count(json.loads(r["outcome"])) for r in full.rows["result"]) > 2000
    assert [t["label"] for t in found["tests"] if t["removed"]] == ["IDEALCT Demo File 1.xlsx"] and found["bad_files"] == found["changed_calculations"] == []
    assert [t["test"] for t in found["tests"]] == ["IDEAL-CT", "SCB", "SCB", "SCB", "Hamburg", "Dynamic Modulus"]
    assert all(r["same_computer"] and r["same_calculations"] for t in found["tests"] for r in t["results"])


@pytest.mark.parametrize("test", catalog.READY)
def test_every_kind_of_test_passes(test, templates, tmp_path):
    mix = new_mix(tmp_path)
    save = loader(mix, templates)
    for n in range(min(2, len(v3_samples.get(test).specimens()))):
        save(test, n)
    found, wrong = checked(mix)
    assert wrong == [] and found["states"]["same"] == len(found["tests"]) >= 1 and found["values"] > 0


def test_all_the_master_curves_pass(tmp_path):
    mix = new_mix(tmp_path)
    saved_dm(mix)
    found, wrong = checked(mix)
    assert wrong == [] and found["values"] > 2000


def test_a_mix_that_was_opened_from_a_file_passes(full, tmp_path):  # noqa: F811
    other = Library(tmp_path)
    mixfile.unpack(other, "Kim", "a.raatmix", full.data)
    assert checked((other, full.id))[1] == [] and recheck.recheck(other, full.id)["results"] == 10


def test_a_mix_without_tests(tmp_path):
    found, wrong = checked(new_mix(tmp_path))
    assert (found["results"], found["files"], found["tests"], wrong) == (0, 0, [], [])
    with pytest.raises(NotFound):
        recheck.recheck(Library(tmp_path), "0" * 32)


# ---- a number was changed ----

def scaled(*path, by=1 + 1e-5):
    def change(outcome):
        inside = outcome
        for k in path[:-1]:
            inside = inside[k]
        inside[path[-1]] *= by
    return change


@pytest.mark.parametrize("test, path, name", [
    ("scb", ("flexibility_index",), "Flexibility Index (FI)"), ("scb", ("candidates", 0), "inflection points found (mm), number 1"), ("ideal_ct", ("CT_index",), "CT Index"),
    ("hamburg", ("left", "creep_slope"), "Left wheel: Creep Slope (mm/cycle)"), ("hamburg", ("average", "max_rut_mm"), "Average: Rutting at 20,000 cycles (mm)"),
    ("dynamic_modulus", ("volumetrics", "VMA"), "Volumetrics: VMA"), ("dynamic_modulus", ("curves", "ea", "params", "delta"), f"{dm.CURVES['ea']}: delta"),
    ("dynamic_modulus", ("curves", "ea", "shift_factors", "39.0"), f"{dm.CURVES['ea']}: shift factor, at 39.0 °F"),
    ("dynamic_modulus", ("table", "average", 0, "E_psi"), "Average at 39 °F and 25 Hz: E* (psi)"), ("dynamic_modulus", ("table", "specimens", 1, "rows", 0, "phase"), "Specimen 2 at 39 °F and 25 Hz: phase angle (°)")])
def test_a_changed_number_is_found_and_named(mix, test, path, name):
    with mix[0].open() as db:
        [(text,)] = db.execute(f"SELECT outcome FROM result WHERE {newest(test)}")
    right = json.loads(text)
    for k in path:
        right = right[k]
    assert rewrite(mix, newest(test), scaled(*path)) == 1
    found, [(_, _, _, r)] = checked(mix)
    [d] = r["differences"]
    assert (r["state"], r["apart"], d["name"], d["now"], d["saved"]) == ("different", 1, name, repr(right), repr(right * (1 + 1e-5)))
    assert d["size"] == r["largest"] == pytest.approx(1e-5, rel=1e-3) and found["states"] == {"same": 9, "close": 0, "different": 1, "not_run": 0}


def test_an_earlier_result_and_a_removed_one_are_checked_too(mix):
    assert rewrite(mix, "result.id = (SELECT MIN(id) FROM result)", scaled("peak_load_kN")) == 1 and rewrite(mix, "test = 'ideal_ct'", scaled("CT_index")) == 1
    assert [(test, label, n, r["state"]) for test, label, n, r in checked(mix)[1]] == [("IDEAL-CT", "IDEALCT Demo File 1.xlsx", 0, "different"), ("SCB", "SCB · 1", 0, "different")]


def test_the_last_digit(mix):
    """On the same kind of computer even that should be the same, so it is always shown. It is not called another number."""
    assert rewrite(mix, newest("scb"), scaled("flexibility_index", by=1 + 2e-15)) == 1
    [(_, _, _, r)] = checked(mix)[1]
    assert (r["state"], r["same_computer"], r["apart"]) == ("close", True, 1) and 0 < r["largest"] < 1e-14 and r["differences"][0]["saved"] != r["differences"][0]["now"]


def test_a_changed_input_is_found_by_what_it_gives(mix):
    def thicker(inputs):
        inputs["dimensions"]["thickness_mm"] += 1
    assert rewrite(mix, newest("scb", "File 3.xlsx"), thicker, "inputs") == 1
    [(_, label, _, r)] = checked(mix)[1]
    names = [d["name"] for d in r["differences"]]
    assert label == "SCB Demo File 3.xlsx" and r["state"] == "different" and "Flexibility Index (FI)" in names and "Peak Load (kN)" not in names, "only what depends on the thickness"
    assert [d["size"] for d in r["differences"]] == sorted((d["size"] for d in r["differences"]), reverse=True)


def test_the_average_air_voids_of_a_wheel_test(mix):
    [right] = [r["inputs"]["air_voids"]["pct"] for r in runs.runs(*mix) if r["test"] == "hamburg"]

    def other(inputs):
        inputs["air_voids"]["pct"] += 0.1
    assert rewrite(mix, newest("hamburg"), other, "inputs") == 1
    [(_, _, _, r)] = checked(mix)[1]
    assert r["state"] == "different" and [(d["name"], d["now"]) for d in r["differences"]] == [("Average air voids of the samples (%)", repr(right))]


@pytest.mark.parametrize("change, saved, now", [(lambda o: o.pop("CT_index") and None, "not on record", None), (lambda o: o.update(more=1.5), "1.5", "not calculated any more"), (lambda o: o.update(CT_index=None), "blank", None),
                                                (lambda o: o.update(CT_index="Max"), "Max", None), (lambda o: o.update(CT_index=[1, 2]), "2 values", None), (lambda o: o.update(CT_index=0), "0", None)])
def test_what_is_not_a_number(mix, change, saved, now):
    assert rewrite(mix, newest("ideal_ct"), change) == 1
    [(_, _, _, r)] = checked(mix)[1]
    [d] = r["differences"]
    assert r["state"] == "different" and d["saved"] == saved and (d["now"] == now if now else float(d["now"]) > 0) and d["size"] == (1 if saved == "0" else None)


def test_whether_it_could_be_calculated(mix):
    by_hand(mix, f"UPDATE result SET error = 'No peak', outcome = '{{}}' WHERE {newest('ideal_ct')}")
    [(_, _, _, r)] = checked(mix)[1]
    assert r["state"] == "different" and r["differences"] == [{"name": "Whether it can be calculated", "saved": "No peak", "now": "yes", "size": None}]


def test_a_result_that_could_not_be_calculated_then_and_cannot_now(templates, tmp_path):
    mix = new_mix(tmp_path)
    r = loader(mix, templates)("ideal_ct", 0)
    runs.change(*mix, r["id"], "Sam", {"dimensions": {**r["inputs"]["dimensions"], "thickness_mm": None}})
    found, wrong = checked(mix)
    [first, second] = found["tests"][0]["results"]
    assert wrong == [] and first["error"] == "" and second["error"] and second["values"] == 0


def test_only_the_largest_differences_are_named(mix):
    """A Dynamic Modulus result can have a thousand. All of them are counted."""
    def other(inputs):
        inputs["volumetrics"]["Gsb"] += 0.01
        inputs["ref_temp_c"] = 21.5
    assert rewrite(mix, newest("dynamic_modulus"), other, "inputs") == 1
    [(_, _, n, r)] = checked(mix)[1]
    assert n == 3 and len(r["differences"]) == recheck.MOST < r["apart"] and r["differences"][0]["size"] == r["largest"]


# ---- on another computer ----

def test_on_another_computer_differences_are_shown_with_their_size(mix):
    """The last digits of a fitted curve can differ there. What is not a fitted number stays the same."""
    def last_digits(outcome):
        outcome["curves"]["ea"]["params"]["delta"] *= 1 + 3e-12
        outcome["curves"]["ea"]["sse"] *= 1 - 4e-9
    assert rewrite(mix, newest("dynamic_modulus"), last_digits) == 1
    by_hand(mix, "UPDATE result SET made_with = ?", [ELSEWHERE])
    found, [(test, _, _, r)] = checked(mix)
    assert found["states"] == {"same": 9, "close": 1, "different": 0, "not_run": 0} and test == "Dynamic Modulus" and r["made_with"] == ELSEWHERE and not r["same_computer"]
    assert [(d["name"], d["size"]) for d in r["differences"]] == [(f"{dm.CURVES['ea']}: SSE", pytest.approx(4e-9, rel=1e-3)), (f"{dm.CURVES['ea']}: delta", pytest.approx(3e-12, rel=1e-3))]
    assert r["largest"] == r["differences"][0]["size"]


@pytest.mark.parametrize("size, state_", [(9e-7, "close"), (1.1e-6, "different")])
def test_one_part_in_a_million_is_the_limit(mix, size, state_):
    assert rewrite(mix, newest("ideal_ct"), scaled("CT_index", by=1 + size)) == 1
    by_hand(mix, "UPDATE result SET made_with = ?", [ELSEWHERE])
    assert [r["state"] for *_, r in checked(mix)[1]] == [state_]


def test_other_calculation_files_are_said(mix):
    by_hand(mix, f"UPDATE result SET calculations = 'F-1 0123456789ab' WHERE {newest('ideal_ct')}")
    found, wrong = checked(mix)
    assert wrong == [] and [r["same_calculations"] for t in found["tests"] for r in t["results"]].count(False) == 1


# ---- a file was changed ----

def stored(mix, name):
    with mix[0].open() as db:
        sha256 = next((r["file_sha256"] for r in db.execute("SELECT * FROM test_run") if r["file_name"] == name), None)
    return mix[0].folder / "files" / (sha256 or next(f["sha256"] for t in dm.tests(*mix) for f in t["inputs"]["files"] if f["name"] == name))


def test_a_changed_or_missing_machine_file_is_named(mix):
    """Every result that was made from it is listed. The others are still checked."""
    changed = stored(mix, "SCB Demo File 1.xlsx")
    changed.write_bytes(changed.read_bytes() + b" ")
    stored(mix, "IDEALCT Demo File 1.xlsx").unlink()
    found, wrong = checked(mix)
    said = {"SCB Demo File 1.xlsx": "The stored copy of SCB Demo File 1.xlsx has been changed or damaged, so it was not used.", "IDEALCT Demo File 1.xlsx": "The stored copy of IDEALCT Demo File 1.xlsx is missing."}
    assert found["bad_files"] == [said["IDEALCT Demo File 1.xlsx"], said["SCB Demo File 1.xlsx"]]
    assert [(label, n, r["state"], r["problems"]) for _, label, n, r in wrong] == [("IDEALCT Demo File 1.xlsx", 0, "not_run", [said["IDEALCT Demo File 1.xlsx"]]), *(("SCB · 1", n, "not_run", [said["SCB Demo File 1.xlsx"]]) for n in (0, 1))]
    assert found["states"] == {"same": 7, "close": 0, "different": 0, "not_run": 3}


def test_every_bad_file_of_a_dynamic_modulus_test_is_named(mix):
    names = [f["name"] for f in dm.tests(*mix)[0]["inputs"]["files"][:2]]
    for name in names:
        stored(mix, name).write_bytes(b"something else")
    found, wrong = checked(mix)
    assert [r["problems"] for *_, r in wrong] == [[f"The stored copy of {n} has been changed or damaged, so it was not used." for n in names]] * 4 and len(found["bad_files"]) == 2


def test_the_file_that_was_taken_out_of_a_test_is_checked_with_the_earlier_results(mix):
    """It is only behind the results from before it was taken out."""
    here = {f["sha256"] for f in dm.tests(*mix)[0]["inputs"]["files"]}
    [gone] = {s for r in mixfile_rows(mix) for s in r} - here
    (mix[0].folder / "files" / gone).unlink()
    assert [(n, r["state"]) for _, _, n, r in checked(mix)[1]] == [(0, "not_run"), (1, "not_run"), (2, "not_run")]


def mixfile_rows(mix):
    with mix[0].open() as db:
        return [[f["sha256"] for f in json.loads(r["inputs"])["files"]] for r in db.execute("SELECT inputs FROM result JOIN test_run ON test_run.id = run_id WHERE test = 'dynamic_modulus'")]


def test_a_result_that_cannot_be_calculated_again_does_not_stop_the_others(mix):
    assert rewrite(mix, newest("ideal_ct"), lambda inputs: inputs.pop("template") and None, "inputs") == 1
    found, [(_, _, _, r)] = checked(mix)
    assert r["state"] == "not_run" and re.fullmatch(r"This result could not be calculated again \(\w+: .+\)\.", r["problems"][0]) and found["states"]["same"] == 9


@pytest.mark.parametrize("change, name, saved", [
    (lambda o: o["table"]["average"][0].pop("frequency") and None, "Average at 39 °F and 25 Hz: frequency (Hz)", "not on record"),
    (lambda o: o["table"]["average"][0].update(frequency="fast"), "Average at 39 °F and 25 Hz: frequency (Hz)", "fast"),
    (lambda o: o["table"]["average"].__setitem__(0, 5), "Average at 39 °F and 25 Hz", "5"),
    (lambda o: o["table"]["specimens"][0].pop("specimen") and None, "Specimen 1: specimen", "not on record"),
    (lambda o: o["black_space"].__setitem__(0, None), None, "blank"),
    (lambda o: o["curves"]["ea"]["params"].update(delta=float("nan")), f"{dm.CURVES['ea']}: delta", "nan"),
    (lambda o: o["curves"]["ea"]["params"].update(delta=float("inf")), f"{dm.CURVES['ea']}: delta", "inf")])
def test_a_damaged_record_is_named_and_does_not_stop_the_others(mix, change, name, saved):
    """The first try stopped the whole recheck, because the name of a number was looked up in the damaged record."""
    assert rewrite(mix, newest("dynamic_modulus"), change) == 1
    found, [(_, _, _, r)] = checked(mix)
    [d] = r["differences"]
    assert (r["state"], d["saved"], d["size"], r["largest"]) == ("different", saved, None, None) and (d["name"] == name if name else d["name"].startswith("Phase angle against log E*, "))
    assert found["states"]["same"] == 9 and json.dumps(found, allow_nan=False)


# ---- the calculations themselves ----

def test_a_changed_calculation_file_is_named(mix, tmp_path, monkeypatch):
    """With another formula, the same numbers would prove nothing."""
    real, copy = Path(recheck.engine.__file__).parents[2], tmp_path / "backend"
    for part in ("raatpack4/engine", "data/templates"):
        shutil.copytree(real / part, copy / part)
    shutil.copy(real / "requirements.lock", copy)
    assert recheck.changed_calculations(real) == recheck.changed_calculations(copy) == []
    with (copy / "raatpack4/engine/run.py").open("ab") as f:
        f.write(b"\n")
    (copy / "data/templates/Default - DCT.xlsx").unlink()
    assert sorted(recheck.changed_calculations(copy)) == ["data/templates/Default - DCT.xlsx", "raatpack4/engine/run.py"]
    monkeypatch.setattr(recheck, "changed_calculations", lambda: ["raatpack4/engine/run.py"])
    assert recheck.recheck(*mix)["changed_calculations"] == ["raatpack4/engine/run.py"]


# ---- names ----

def leaves(value, path=()):
    inside = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else None
    if inside is None:
        yield path
    else:
        for k, v in inside:
            yield from leaves(v, path + (k,))


def test_every_number_has_a_name_of_its_own(templates, tmp_path):
    """So a difference is never shown under a name that another number has as well, or under one from the program's own files."""
    mix = new_mix(tmp_path)
    save = loader(mix, templates)
    for test in catalog.READY:
        save(test, 0)
    saved_dm(mix)
    results = [(r["test"], r["inputs"], r["values"]) for r in runs.runs(*mix)] + [(catalog.DYNAMIC, t["inputs"], t["values"]) for t in dm.tests(*mix)]
    assert len(results) == len(catalog.READY) + 1
    for test, inputs, values in results:
        names = {path: recheck._name(test, inputs, values, path) for path in leaves(values)}
        assert len(set(names.values())) == len(names), f"{test}: {[n for n in names.values() if list(names.values()).count(n) > 1][:4]}"
        odd = [n for n in names.values() if "_" in re.sub(r"\S+\.(csv|xlsx)", "", n) and n not in ("W_Tail", "W_Total")]             # version 2's own names
        assert not odd, f"{test}: {odd[:6]}"


def test_a_missing_part_has_a_name_too(mix):
    [t] = dm.tests(*mix)
    for path in (("table",), ("table", "average"), ("table", "specimens"), ("table", "specimens", 0, "rows"), ("curves",), ("curves", "ea"), ("curves", "ea", "params"), ("files",), ("black_space",), ("witczak",), ("volumetrics",)):
        assert recheck._name(catalog.DYNAMIC, t["inputs"], t["values"], path)
    assert rewrite(mix, newest("dynamic_modulus"), lambda o: o["table"]["average"].pop() and None) == 1
    [(_, _, _, r)] = checked(mix)[1]
    assert [(d["name"], d["saved"], d["now"]) for d in r["differences"]] == [("Averages", "180 values", "190 values")]
