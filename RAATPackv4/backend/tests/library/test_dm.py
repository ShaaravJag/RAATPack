"""Dynamic Modulus work saved in a mix: its inputs, files and master curves (SPEC F-5, F-6, D-7, M-5, M-7, plan tasks 32 to 34)."""
import itertools
import json
import re
from dataclasses import asdict, replace

import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import dm, runs, samples
from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.store import Library
from scripts import verify_engine as v

SET = v3_samples.get("dynamic_modulus")
PATHS = {(int(f.specimen_id[-1]), t): p for f in SET.specimens() for p in [SET.file_path(f)] for t in [float(re.search(r"_(\d+)C_", p.name)[1])]}
HIRSCH = next(SET.file_path(f) for f in SET.files if f.role == v3_samples.HIRSCH_INPUT)
VOLUMETRICS = dict(zip(("Gmm", "Gsb", "air_voids", "ac_pct"), v.DM_VOLUMETRICS[0]))
GRADATION, PG = v.DM_GRADATIONS[0], {"method": "pg", "grade": "PG 64-22"}
ALL = list(dm.CURVES)


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One", "gmm": 2.473, "binder": "PG64-22"})["id"]


def put(mix, number, air_voids, **more):
    return samples.add(*mix, "A", {"tab": "170", "kind": "cut", "type": "AMPT", "number": number, "air_voids_pct": air_voids, **more})[-1]["id"]


def files(which=PATHS):
    return [(PATHS[w].name, PATHS[w].read_bytes()) for w in which]


def places(test):
    """The suggestions as the screen would save them."""
    return [{"sha256": sha256, **s} for sha256, s in test["suggested"].items()]


def start(mix, which=PATHS, hirsch=True, **values):
    """A test with these files, each at the specimen and temperature that are suggested for it."""
    test = dm.add_files(*mix, None, "A", files(which))
    if hirsch:
        test = dm.set_hirsch(*mix, test["id"], "A", HIRSCH.name, HIRSCH.read_bytes(), values.pop("rad_per_s", False))
    return dm.change(*mix, test["id"], "A", {"files": places(test), "volumetrics": VOLUMETRICS, "binder": PG, "gradation": GRADATION, "curves": ALL, **values})


def changed(path, tmp_path, name, change):
    """A sample file with another row of readings: change(label, numbers) gives the new numbers."""
    def line(text):
        cells = text.split(",")
        numbers = [float(c) for c in cells[1:] if c.strip()] if cells[0].strip() in ("Dynamic modulus (MPa)", "Phase angle (Degrees)") else None
        return text if numbers is None else ",".join([cells[0], *map(repr, change(cells[0].strip(), numbers)), ""])
    text = path.read_text(errors="replace")
    (tmp_path / name).write_text("\n".join(map(line, text.splitlines())))
    return name, (tmp_path / name).read_bytes()


# ---- the numbers ----

def version_3(volumetrics, gradation, binder, temp_source, ref_temp_c, rad_per_s):
    """What version 3 gives for the nine files, driven as its own screen does."""
    old = v.v3_dynamic()
    old.send("post", "/volumetrics", json=volumetrics)
    old.send("post", f"/binder/{binder['method']}", json={k: x for k, x in binder.items() if k != "method"})
    old.send("put", "/ampt/assign", json=dict(slots=[old.ids[i:i + 3] for i in (0, 3, 6)], target_temps_c=[[4.0, 20.0, 45.0]] * 3))
    old.state["temp_source"] = temp_source                                # so its Witczak step uses the same temperature as its curves
    old.send("post", "/witczak", json=gradation)
    old.send("post", "/hirsch/file", data={"rad_per_s": str(rad_per_s).lower()}, files={"file": (HIRSCH.name, HIRSCH.read_bytes())})
    old.send("post", "/run", json=dict(curves=ALL, ref_temp_c=ref_temp_c, temp_source=temp_source))
    return old.state


def plain(x):
    return json.loads(json.dumps(dm.clean(x)))


USUAL = dict(volumetrics=VOLUMETRICS, gradation=GRADATION, binder=PG, temp_source="target", ref_temp_c=20.0, rad_per_s=False)
CASES = {"as tested": {}, "chamber temperature": {"temp_source": "chamber"}, "reference 4": {"ref_temp_c": 4.0}, "reference 21.1, chamber": {"ref_temp_c": 21.1, "temp_source": "chamber"},
         "rad/s": {"rad_per_s": True}, "other mix": {"volumetrics": dict(zip(VOLUMETRICS, v.DM_VOLUMETRICS[1])), "gradation": v.DM_GRADATIONS[1]},
         **{f"binder by {method}": {"binder": {"method": method, **values}} for method, values in v.DM_BINDERS}}


@pytest.mark.parametrize("name", CASES)
def test_a_saved_test_has_version_3s_numbers_to_the_last_digit(mix, name):
    values = {**USUAL, **CASES[name]}
    old, now = version_3(**values), start(mix, **values)["values"]
    assert now["errors"] == {} and list(now["curves"]) == ALL
    assert {k: now["curves"][k] for k in ALL} == {k: plain(asdict(old["curves"][k])) for k in ALL}
    assert now["volumetrics"] == plain(old["volumetrics"]) and now["binder"] == plain(old["binder"])
    assert {k: now["witczak"][k] for k in ("volumetrics", "delta", "alpha", "E_psi", "temperature_f")} == {k: plain(old["witczak"][k]) for k in ("volumetrics", "delta", "alpha", "E_psi", "temperature_f")}
    avg = plain(asdict(old["avg"]))
    rows = now["table"]["average"]
    assert len(rows) == 19 and all([r[k] for r in rows] == avg[k] for k in rows[0])
    assert [[list(r.values()) for r in s["rows"]] for s in now["table"]["specimens"]] == avg["samples"]


def test_the_lab_printed_these_master_curve_values(mix):
    """The sample files' own report from version 2."""
    ea = start(mix, curves=["ea"])["values"]["curves"]["ea"]["params"]
    assert [round(ea[k], 4) for k in ("delta", "beta", "gamma")] == [3.5734, -1.3135, -0.538] and ea["EA"] == 200000


def test_nothing_is_left_over_from_earlier_inputs(mix):
    """In version 3, the curves on the screen stayed as they were after the volumetrics or binder changed."""
    first = start(mix)
    other = dict(zip(VOLUMETRICS, v.DM_VOLUMETRICS[1]))
    now = dm.change(*mix, first["id"], "A", {"volumetrics": other})
    straight = start(mix, volumetrics=other)
    assert now["values"] == straight["values"] and all(now["values"]["curves"][k] != first["values"]["curves"][k] for k in ALL)
    now = dm.change(*mix, first["id"], "A", {"temp_source": "chamber"})
    assert now["values"]["witczak"]["temperature_f"] == [r["chamber_temp_f"] for r in now["values"]["table"]["average"]], "the prediction uses the temperature the curve is fitted at, as in version 2"


# ---- kept in the mix ----

def test_everything_is_still_there_after_a_restart(mix, tmp_path):
    ids = [put(mix, str(n), 6.0 + n / 10) for n in (1, 2, 3)]
    before = start(mix, samples=ids, ref_temp_c=21.1)
    library = Library(tmp_path)                                           # as when the program is opened again
    (listed,), after = dm.tests(library, mix[1]), dm.show(library, mix[1], before["id"])
    before.pop("problems", None)
    assert after == before and after["differs"] is False
    assert listed["values"] == before["values"] and listed["inputs"] == before["inputs"] and len(listed["values"]["curves"]) == 6
    assert [len(after["charts"]), len(after["black_space"])] == [6, 4] and after["suggested"] == {}
    for f in after["inputs"]["files"]:
        assert dm.original(library, mix[1], before["id"], f["sha256"]) == (f["name"], next(p for p in PATHS.values() if p.name == f["name"]).read_bytes())


def test_it_says_when_the_calculation_no_longer_gives_the_saved_numbers(mix, monkeypatch):
    test, real = start(mix, curves=["ea"]), dm.equations.emax_hirsch
    for factor, differs in ((1 + 1e-9, False), (1 + 1e-4, True)):        # the last digits can differ on another computer
        monkeypatch.setattr(dm.equations, "emax_hirsch", lambda *values: replace(real(*values), EMAX=real(*values).EMAX * factor))
        now = dm.show(*mix, test["id"])
        assert now["differs"] is differs and now["values"] == test["values"], "the saved numbers stay as they were"


def test_every_save_adds_a_result_and_says_what_changed(mix):
    first = start(mix)
    now = dm.change(*mix, first["id"], "B", {"ref_temp_c": 25.0, "curves": ["vts", "ea"], "binder": {"method": "dsr", "rows": [[52, 4000, 80], [58, 1900.5, 83]]}})
    assert len(now["results"]) == len(first["results"]) + 1 and now["results"][-1]["person"] == "B"
    assert now["results"][-1]["changed"] == [{"field": "Binder", "old": "PG 64-22", "new": "DSR: 52, 4000, 80; 58, 1900.5, 83"},
                                             {"field": "Master curves", "old": ", ".join(dm.CURVES.values()), "new": "AMPT (EA Shifting), VTS Shifting"},
                                             {"field": "Reference temperature (°C)", "old": "20", "new": "25"}]
    assert [(h["person"], h["action"], h["field"], h["new"]) for h in mix[0].history(mix[1])][-1] == ("B", "Changed a test", "Dynamic Modulus: Reference temperature (°C)", "25")
    again = dm.change(*mix, first["id"], "B", {"ref_temp_c": 25.0})
    assert len(again["results"]) == len(now["results"]), "saving the same thing again adds nothing"
    with mix[0].open() as db:
        kept = [json.loads(r["outcome"]) for r in runs._results(db, first["id"])]
    assert kept[len(first["results"]) - 1] == first["values"], "the earlier result is untouched"


def test_only_what_is_sent_is_changed(mix):
    first = start(mix)
    now = dm.change(*mix, first["id"], "A", {"rad_per_s": True})
    assert now["inputs"] == {**first["inputs"], "hirsch": {**first["inputs"]["hirsch"], "rad_per_s": True}}
    now = dm.change(*mix, first["id"], "A", {"hirsch": None})
    assert now["inputs"]["hirsch"] is None and now["values"]["errors"] == {"hirsch_vts": "Needs the binder G* file.", "hirsch_ea": "Needs the binder G* file."}


def test_a_save_that_fails_changes_nothing(mix):
    first = start(mix)
    with pytest.raises(LibraryError):
        dm.change(*mix, first["id"], "A", {"ref_temp_c": 30.0, "gradation": {**GRADATION, "Gb": 9.0}})
    assert dm.show(*mix, first["id"]) == first
    with pytest.raises(LibraryError, match="Enter your name"):
        dm.change(*mix, first["id"], "", {"ref_temp_c": 30.0})
    assert dm.show(*mix, first["id"]) == first


def test_a_mix_can_have_several_tests_beside_its_other_ones(mix):
    one, two = start(mix, curves=["ea"], hirsch=False), start(mix, [(1, 4.0)], curves=[], hirsch=False)
    assert [t["label"] for t in dm.tests(*mix)] == ["Test 1", "Test 2"] and runs.runs(*mix) == []
    dm.change(*mix, two["id"], "A", {"samples": [put(mix, "7", 6.5)]})
    assert [t["label"] for t in dm.tests(*mix)] == ["Test 1", "AMPT · 7"]
    with pytest.raises(NotFound):
        runs.change(*mix, one["id"], "A", {})
    dm.remove(*mix, one["id"], "A")
    assert [t["id"] for t in dm.tests(*mix)] == [two["id"]] and mix[0].history(mix[1])[-1]["old"] == "Test 1"
    with pytest.raises(NotFound):
        dm.show(*mix, one["id"])
    other = mix[0].create_mix("A", {"name": "Two"})["id"]
    with pytest.raises(NotFound):
        dm.show(mix[0], other, two["id"])


# ---- files ----

def test_the_order_the_files_are_added_in_does_not_matter(mix):
    first = start(mix)["values"]
    for order in (list(PATHS)[::-1], sorted(PATHS, key=lambda w: (w[0] * 7 + w[1]) % 5)):
        now = start(mix, order)["values"]
        assert {**now, "files": None} == {**first, "files": None}


@pytest.mark.parametrize("gone", [(2, 45.0), (1, 4.0), (3, 20.0)])
def test_a_missing_file_leaves_only_its_own_place_empty(mix, gone):
    """F-6: each file keeps its own temperature, so nothing moves to another one."""
    full, now = start(mix), start(mix, [w for w in PATHS if w != gone])
    table = now["values"]["table"]
    assert table["temps_c"] == [4.0, 20.0, 45.0] and [r["target_temp_f"] for r in table["average"]] == [r["target_temp_f"] for r in full["values"]["table"]["average"]]
    for old, new in zip(full["values"]["table"]["specimens"], table["specimens"]):
        left = [r for r in old["rows"] if (old["specimen"], {39.0: 4.0, 68.0: 20.0, 113.0: 45.0}[r["target_temp_f"]]) != gone]
        assert new["rows"] == left
    assert set(now["values"]["curves"]) == set(ALL)


def test_a_whole_specimen_can_be_missing(mix):
    now = start(mix, [w for w in PATHS if w[0] != 2])
    assert [s["specimen"] for s in now["values"]["table"]["specimens"]] == [1, 3] and [b["specimen"] for b in now["values"]["black_space"]] == [None, 1, 3]


def test_a_file_can_be_left_out_and_taken_out(mix):
    first = start(mix)
    sha256 = next(f["sha256"] for f in first["inputs"]["files"] if f["specimen"] == 3 and f["temp_c"] == 45)
    left_out = dm.change(*mix, first["id"], "A", {"files": [{"sha256": sha256, "specimen": 0, "temp_c": None}]})
    assert left_out["results"][-1]["changed"] == [{"field": PATHS[3, 45.0].name, "old": "specimen 3 at 45 °C", "new": "left out"}] and left_out["suggested"] == {}
    gone = dm.change(*mix, first["id"], "A", {"remove_files": [sha256]})
    assert len(gone["inputs"]["files"]) == 8 and gone["values"]["table"] == left_out["values"]["table"]
    assert dm.original(*mix, first["id"], sha256)[0] == PATHS[3, 45.0].name, "an earlier result still used it"
    with pytest.raises(LibraryError, match="not in the test"):
        dm.original(*mix, first["id"], "0" * 64)


def test_files_that_cannot_be_used_are_named_and_the_others_are_kept(mix):
    now = dm.add_files(*mix, None, "A", [*files([(1, 4.0), (1, 4.0)]), ("notes.csv", b"a,b\n1,2\n"), ("empty.csv", b"")])
    assert [f["name"] for f in now["inputs"]["files"]] == [PATHS[1, 4.0].name] and len(now["problems"]) == 3
    assert "notes.csv is not an AMPT summary file" in now["problems"][0] and "is already in this test" in now["problems"][2]
    with pytest.raises(LibraryError, match="notes.csv is not an AMPT summary file"):
        dm.add_files(*mix, now["id"], "A", [("notes.csv", b"a,b\n1,2\n")])
    with pytest.raises(LibraryError, match="could not be opened"):
        dm.set_hirsch(*mix, now["id"], "A", "notes.xlsx", b"no", False)
    assert len(dm.show(*mix, now["id"])["results"]) == 1


def test_specimens_and_temperatures_are_suggested_and_count_only_once_saved(mix):
    now = dm.add_files(*mix, None, "A", files())
    by_name = {f["name"]: now["suggested"][f["sha256"]] for f in now["inputs"]["files"]}
    assert by_name == {p.name: {"specimen": n, "temp_c": t} for (n, t), p in PATHS.items()}
    assert now["values"]["table"] is None and all(f["specimen"] is None for f in now["inputs"]["files"])
    facts = now["values"]["files"]
    warm = next(facts[f["sha256"]] for f in now["inputs"]["files"] if f["name"] == PATHS[1, 45.0].name)
    assert warm["file_temp_c"] == 35 and warm["measured_c"] == [44.4, 45.0], "the file itself says another target, so both can be shown"


@pytest.mark.parametrize("numbers, names, expected", [
    (["1", "2", "3"], ["W_#1_4C.csv", "W_#3_4C.csv"], [1, 3]),
    (["3", "1"], ["W_#1_4C.csv", "W_#3_4C.csv"], [2, 1]),                 # the sample's own number, wherever it was put
    (["4", "5"], ["W_#1_4C.csv", "W_#5_4C.csv"], [None, 2]),              # nothing is guessed
    ([], ["W_#4_4C.csv", "W_#6_4C.csv", "W_#9_4C.csv"], [1, 2, 3]),
    ([], ["W_#2_4C.csv", "W_#3_4C.csv"], [2, 3]),
    ([], ["W_4C.csv", "W_#1_4C.csv"], [None, 1])])
def test_which_specimen_a_file_is_for(mix, numbers, names, expected):
    test = dm.change(*mix, None, "A", {"samples": [put(mix, n, 7.0) for n in numbers]})
    data = [d for _, d in files()]
    now = dm.add_files(*mix, test["id"], "A", list(zip(names, data)))
    assert [now["suggested"][f["sha256"]]["specimen"] for f in now["inputs"]["files"]] == expected


def test_a_file_without_a_temperature_in_its_name_uses_the_one_inside(mix):
    now = dm.add_files(*mix, None, "A", [("first.csv", PATHS[1, 45.0].read_bytes())])
    assert list(now["suggested"].values()) == [{"specimen": None, "temp_c": 35.0}]


# ---- values the mix already has ----

def test_air_voids_gmm_and_binder_come_from_the_mix(mix):
    a, b, c = put(mix, "1", 6.47), put(mix, "2", 6.48), put(mix, "3", None)
    assert dm.known(*mix, []) == {"Gmm": {"value": 2.473, "from": "mix details"}, "grade": {"value": "PG 64-22", "from": "mix details"}}
    assert dm.known(*mix, [a])["air_voids"] == {"value": 6.47, "from": "cut sample"}
    assert dm.known(*mix, [a, b])["air_voids"] == {"value": 6.48, "from": "average of 2 cut samples"}, "6.475, rounded as Excel shows it"
    assert dm.known(*mix, [a, None, c])["air_voids"] == {"value": 6.47, "from": "average of 1 of 2 cut samples"} and "air_voids" not in dm.known(*mix, [c])
    d, e = put(mix, "4", 7.0, gmm=2.5), put(mix, "5", 7.0, gmm=2.5)
    assert dm.known(*mix, [d, e])["Gmm"] == {"value": 2.5, "from": "samples"} and dm.known(*mix, [a, d])["Gmm"] == {"value": 2.473, "from": "mix details"}
    start(mix, [(1, 4.0)], hirsch=False)
    assert dm.known(*mix, [])["Gsb"] == {"value": 2.7, "from": "another Dynamic Modulus test of this mix"} and dm.known(*mix, [])["ac_pct"]["value"] == 5.0


def test_the_record_says_where_each_value_came_from(mix):
    ids = [put(mix, "1", 6.4), put(mix, "2", 6.6)]
    now = dm.change(*mix, None, "A", {"samples": ids, "volumetrics": {"Gmm": 2.473, "Gsb": 2.7, "air_voids": 6.5, "ac_pct": 5.0}})
    assert now["inputs"]["volumetrics"]["from"] == {"Gmm": "mix details", "Gsb": "typed", "air_voids": "average of 2 cut samples", "ac_pct": "typed"}
    now = dm.change(*mix, now["id"], "A", {"samples": ids[:1]})
    assert now["inputs"]["volumetrics"]["from"]["air_voids"] == "typed", "6.5 is no longer the value of the sample that is chosen"
    now = dm.change(*mix, now["id"], "A", {"volumetrics": {"Gmm": 2.473, "Gsb": 2.7, "air_voids": 6.4, "ac_pct": 5.0}})
    assert now["inputs"]["volumetrics"]["from"]["air_voids"] == "cut sample"


def test_a_later_correction_in_the_mix_is_pointed_out_and_changes_nothing(mix):
    ids = [put(mix, "1", 6.4), put(mix, "2", 6.6)]
    first = start(mix, [(1, 4.0), (2, 4.0)], hirsch=False, samples=ids, volumetrics={**VOLUMETRICS, "air_voids": 6.5}, curves=["ea"])
    assert first["since"] == []
    samples.change(*mix, ids[1], "A", {"air_voids_pct": 6.9})
    mix[0].change_mix(mix[1], "A", {"gmm": 2.5})
    now = dm.show(*mix, first["id"])
    assert now["since"] == ["The air voids of AMPT · 2 are now 6.9%. This result was saved with 6.6%.", "Gmm is now 2.5 (mix details). This result was saved with 2.473."]
    assert now["values"] == first["values"]


# ---- warnings ----

def test_version_2s_warnings_are_back(mix, tmp_path):
    now = start(mix, curves=[])
    rows = now["values"]["table"]["average"]
    above = [r for r in rows if r["cov_E"] > 13]
    worst = max(above, key=lambda r: r["cov_E"])
    (warning,) = now["warnings"]
    assert len(above) > 1 and f"more than 13% (COV) at {len(above)} of 19 points. The largest is {worst['cov_E']:.1f}%, at {worst['target_temp_f']:g} °F and {worst['frequency']:g} Hz" in warning
    # One specimen whose phase angles jump about: only it, and the average if that is below 0.95 too, are named.
    bad = [changed(PATHS[2, t], tmp_path, f"W_#2_{t:g}C.csv", lambda label, n: [x + 9 * (-1) ** i for i, x in enumerate(n)] if label.startswith("Phase") else n) for t in (4.0, 20.0, 45.0)]
    test = dm.add_files(*mix, None, "A", files([w for w in PATHS if w[0] != 2]) + bad)
    now = dm.change(*mix, test["id"], "A", {"files": places(test), "samples": [None, put(mix, "8", 7.0), None]})
    rsq = {b["specimen"]: b["rsq"] for b in now["values"]["black_space"]}
    assert rsq[2] < 0.95 < min(rsq[1], rsq[3])
    named = now["warnings"][0]
    assert f"AMPT · 8 ({rsq[2]:.4f})" in named and ("the average (" in named) == (rsq[None] < 0.95) and "specimen 1" not in named and "specimen 3" not in named


def test_the_average_is_judged_by_its_own_fit(mix, tmp_path):
    """Version 2 looks at sample 3 where its message says the average."""
    up, down = ([changed(PATHS[1, t], tmp_path, f"W_#{n}_{t:g}C.csv", lambda label, x: [y + s * 9 * (-1) ** i for i, y in enumerate(x)] if label.startswith("Phase") else x) for t in (4.0, 20.0, 45.0)] for n, s in ((2, 1), (3, -1)))
    test = dm.add_files(*mix, None, "A", files([w for w in PATHS if w[0] == 1]) + up + down)
    now = dm.change(*mix, test["id"], "A", {"files": places(test)})
    rsq = {b["specimen"]: b["rsq"] for b in now["values"]["black_space"]}
    assert rsq[None] > 0.95 > max(rsq[2], rsq[3])
    assert "specimen 2 (" in now["warnings"][0] and "specimen 3 (" in now["warnings"][0] and "average" not in now["warnings"][0]


def test_one_specimen_has_no_scatter_and_is_named_once(mix, tmp_path):
    """F-8: the standard deviation and COV of one specimen are blank."""
    bad = [changed(PATHS[1, t], tmp_path, f"W_#1_{t:g}C.csv", lambda label, n: [x + 9 * (-1) ** i for i, x in enumerate(n)] if label.startswith("Phase") else n) for t in (4.0, 20.0, 45.0)]
    test = dm.add_files(*mix, None, "A", bad)
    now = dm.change(*mix, test["id"], "A", {"files": places(test)})
    assert all(r["cov_E"] is None and r["stdev_E"] is None for r in now["values"]["table"]["average"])
    assert len(now["warnings"]) == 1 and now["warnings"][0].count("(0.") == 1 and "for specimen 1 (" in now["warnings"][0]


def test_readings_that_are_not_used_are_pointed_out(mix, tmp_path):
    """The averages are taken at the frequencies of the file that has the most, as in versions 2 and 3."""
    text = PATHS[2, 4.0].read_text(errors="replace")
    assert text.count(",0.1 Hz") == 1
    other = ("W_#2_4C.csv", text.replace(",0.1 Hz", ",0.2 Hz").encode())
    test = dm.add_files(*mix, None, "A", files([w for w in PATHS if w != (2, 4.0)]) + [other])
    now = dm.change(*mix, test["id"], "A", {"files": places(test)})
    assert now["warnings"][-1] == "W_#2_4C.csv has readings at 0.2 Hz that are not used, because the file with the most frequencies has none there."
    assert now["values"]["table"]["different_frequencies"] is True


# ---- what cannot be calculated ----

def test_each_curve_says_what_it_still_needs(mix):
    test = dm.change(*mix, None, "A", {"curves": ALL})
    assert test["values"]["errors"]["witczak"] == "Needs the AMPT files, the volumetrics, the binder and the gradation."
    test = start(mix, hirsch=False, binder=None, gradation=None)
    assert test["values"]["errors"] == {"vts": "Needs the binder.", "witczak": "Needs the binder and the gradation.", "hirsch_vts": "Needs the binder and the binder G* file.", "hirsch_ea": "Needs the binder G* file."}
    assert list(test["values"]["curves"]) == ["ea", "free"]
    two = start(mix, [w for w in PATHS if w[1] != 20.0], curves=["ea", "free"])
    assert two["values"]["errors"] == {"free": "Needs files at three temperatures, more than 5 °F apart."} and list(two["values"]["curves"]) == ["ea"]


DSR = [[52, 4000, 80], [58, 1900, 83]]


@pytest.mark.parametrize("values, why", [
    ({"volumetrics": {**VOLUMETRICS, "Gmm": None}}, "Enter Gmm"), ({"volumetrics": {**VOLUMETRICS, "Gsb": 27.0}}, "Gsb should be a number such as"),
    ({"volumetrics": {**VOLUMETRICS, "ac_pct": 0.0}}, "should be percentages"), ({"volumetrics": {**VOLUMETRICS, "air_voids": float("nan")}}, "Enter Air voids"),
    ({"volumetrics": {**VOLUMETRICS, "Gsb": 2.2}}, "leave no room for binder"),
    ({"binder": {"method": "pg", "grade": "PG 1-1"}}, "Choose a binder grade"), ({"binder": {"method": "guess"}}, "how to enter the binder"),
    ({"binder": {"method": "manual", "A": 10.98, "VTS": None}}, "Enter VTS"), ({"binder": {"method": "dsr", "rows": DSR[:1]}}, "at least two temperatures"),
    ({"binder": {"method": "dsr", "rows": [DSR[0], DSR[0]]}}, "at least two temperatures"), ({"binder": {"method": "dsr", "rows": [DSR[0], [58, 1900]]}}, "at least two temperatures"),
    ({"binder": {"method": "dsr", "rows": [DSR[0], [58, 1900, None]]}}, "Enter Phase angle"), ({"binder": {"method": "dsr", "rows": [DSR[0], [58, 1900, 95]]}}, "up to 90 degrees"),
    ({"binder": {"method": "rotational", "rows": [[250, 0.5], [275, 0.4]]}}, "do not give an A and VTS"), ({"binder": {"method": "penetration", "rows": [[59, 0], [77, 70]]}}, "above zero"),
    ({"gradation": {**GRADATION, "retained4": 101.0}}, "from 0 to 100"), ({"gradation": {**GRADATION, "passing200": None}}, "Enter Passing No. 200"),
    ({"curves": ["ea", "best"]}, "one of the six"), ({"ref_temp_c": float("inf")}, "should be in °C"), ({"temp_source": "guess"}, "target temperature or the one measured"),
    ({"samples": [None] * 4}, "up to three specimens"), ({"files": [{"sha256": "0" * 64, "specimen": 1, "temp_c": 4.0}]}, "no longer in the test")])
def test_values_that_would_mean_nothing_are_refused(mix, values, why):
    with pytest.raises(LibraryError, match=re.escape(why)):
        dm.change(*mix, None, "A", values)
    assert dm.tests(*mix) == []


def test_a_place_is_for_one_file_and_a_specimen_for_one_sample(mix):
    test = dm.add_files(*mix, None, "A", files())
    given = places(test)
    for change, why in [({"specimen": 2}, f"{PATHS[1, 4.0].name} and {PATHS[2, 4.0].name} are both for specimen 2 at 4 °C"), ({"temp_c": 5.0}, "4 target temperatures: 4, 5, 20, 45 °C"),
                        ({"temp_c": None}, "Enter the target temperature"), ({"specimen": 4}, "up to three specimens"), ({"temp_c": 500.0}, "should be in °C")]:
        with pytest.raises(LibraryError, match=re.escape(why)):
            dm.change(*mix, test["id"], "A", {"files": [{**given[0], **change}, *given[1:]]})
    one = put(mix, "1", 7.0)
    with pytest.raises(LibraryError, match="same sample is chosen for two"):
        dm.change(*mix, test["id"], "A", {"samples": [one, one]})


def test_all_combinations_of_curves_can_be_asked_for(mix):
    """One curve never depends on which others are chosen."""
    test = start(mix)
    for chosen in itertools.combinations(ALL, 2):
        now = dm.change(*mix, test["id"], "A", {"curves": list(chosen)})
        assert now["values"]["curves"] == {k: test["values"]["curves"][k] for k in chosen}


def test_the_e_max_is_version_3s_for_the_sample_files(mix):
    e = start(mix, [(1, 4.0)], hirsch=False, curves=[])["values"]["volumetrics"]
    assert (round(e["EMAX"], 2), round(e["VMA"], 2), round(e["VFA"], 2)) == (3294289.56, 16.47, 75.71) and np.isclose(e["Gmb"], 2.473 * 0.96)
