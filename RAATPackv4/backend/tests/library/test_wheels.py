"""Hamburg and APA: several samples in one file, a result for each wheel, and slopes chosen by hand (SPEC M-4, D-1 and D-2, plan task 31)."""
import json
from types import SimpleNamespace

import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import runs, samples
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library
from scripts import approved_changes as approved
from scripts import verify_engine as v
from scripts.shorten_hamburg import shorten

HAMBURG, APA = v3_samples.get("hamburg"), v3_samples.get("apa")


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix):
    """load(0) saves the first Hamburg sample file. A path saves that file."""
    def save(which=0, s=HAMBURG, used=()):
        path = s.file_path(s.specimens()[which]) if isinstance(which, int) else which
        return runs.load(*mix, "A", s.module, None, [(path.name, path.read_bytes())], [{"samples": list(used)}])[-1]
    return save


@pytest.fixture(scope="module")
def stopped(tmp_path_factory):
    """stopped(17000) -> the first Hamburg sample file, with nothing after that pass."""
    folder, made = tmp_path_factory.mktemp("stopped"), {}

    def make(passes, which=0):
        if (passes, which) not in made:
            made[passes, which] = shorten(HAMBURG.file_path(HAMBURG.specimens()[which]), folder / f"HAM {which + 1} stopped at {passes}.xlsx", passes)
        return made[passes, which]
    return make


def put(mix, sample_type, number, air_voids, kind="cut", tab="62"):
    return samples.add(*mix, "A", {"tab": tab, "kind": kind, "type": sample_type, "number": number, "air_voids_pct": air_voids})[-1]["id"]


def differences(path, values, picks=None):
    """Between a saved Hamburg result and version 3's for the same file, with the approved changes to its wording (F-1)."""
    s = SimpleNamespace(module="hamburg", template=None, file_path=lambda f: path)
    old = v.run_v3(s, SimpleNamespace(name=path.name, specimen_id=""), {}, picks)
    reported = approved.hamburg_reported(v.v3.result_dict("hamburg", old), old.result, old.data)
    assert reported
    return v.Comparison().check(json.loads(json.dumps(reported)), v._without_notes(values)).differences


# ---- the numbers ----

@pytest.mark.parametrize("which", [0, 1])
def test_slopes_chosen_by_hand_give_version_3s_results_to_the_last_digit(mix, load, which):
    saved, path = load(which), HAMBURG.file_path(HAMBURG.specimens()[which])
    assert differences(path, saved["values"]) == []
    choices = [{"strip_left": 18000.0}, {"strip_left": 18000.0, "creep_left": 9000.0}, {"creep_right": 4000.0}, {"strip_right": 16000.0, "creep_right": 8000.0},
               {"strip_left": 17500.0, "creep_left": 12000.0, "strip_right": 18500.0, "creep_right": 11000.0}]
    empty = dict.fromkeys(["creep_left", "strip_left", "creep_right", "strip_right"])
    for picks in choices:
        (now,) = runs.change(*mix, saved["id"], "A", {"picks": {**empty, **picks}})
        assert now["inputs"]["picks"] == picks and differences(path, now["values"], picks) == []
    (now,) = runs.change(*mix, saved["id"], "A", {"picks": empty})
    assert now["values"] == saved["values"] and len(now["results"]) == len(choices) + 2


def test_a_slope_chosen_by_hand_makes_the_rut_the_deepest_one_measured(mix, load):
    """As in version 2. Only that wheel changes."""
    saved = load()
    (now,) = runs.change(*mix, saved["id"], "A", {"picks": {"strip_left": 18000.0}})
    left = now["values"]["left"]
    assert left["manual"] is True and left["max_rut_mm"] == left["measured_rut_mm"] == saved["values"]["left"]["measured_rut_mm"] != saved["values"]["left"]["max_rut_mm"]
    assert now["values"]["right"] == saved["values"]["right"]


def test_apa_gives_a_rut_for_each_wheel_that_was_used(mix, load):
    found = [load(i, APA)["values"] for i in range(4)]
    ruts = [[f[k] for k in ("left_rut_mm", "center_rut_mm", "right_rut_mm", "average_rut_mm")] for f in found]
    assert [[None if x is None else round(x, 2) for x in r] for r in ruts] == [[2.26, 2.25, None, 2.26], [3.86, None, 3.93, 3.90], [4.06, None, 4.80, 4.43], [None, 4.92, 4.42, 4.67]]


# ---- a test that stopped early ----

@pytest.mark.parametrize("passes, which, left, right, average", [
    (17000, 0, 1.65, 2.49, 2.07),
    (16000, 0, "Max rut", "Max rut", "Max rut"),                          # D-1: the right wheel's own rut is 0.38 mm
    (17000, 1, 0.21, "Max rut", "Max rut")])                              # D-9
def test_an_early_stop_is_never_shown_without_saying_so(mix, load, stopped, passes, which, left, right, average):
    path = stopped(passes, which)
    saved = load(path)
    shown = lambda x: x if isinstance(x, str) else round(x, 2)
    assert [shown(saved["values"][w]["max_rut_mm"]) for w in ("left", "right", "average")] == [left, right, average]
    assert differences(path, saved["values"]) == []
    for side in ("left", "right"):
        w = saved["values"][side]
        assert w["estimated"] is True and w["last_pass"] == passes - 4 and any(f"at pass {passes - 4:,}" in n and f"{w['measured_rut_mm']:.2f} mm" in n for n in w["notes"])
    assert [(shown(r["main"]), r["estimated"]) for r in saved["results"]] == [(average, True)]
    assert runs.chart(*mix, saved["id"])["extrapolated_from"] == passes - 4


def test_the_estimate_can_be_below_what_was_already_measured(load, stopped):
    """Why the deepest measured rut is always shown beside it."""
    left = load(stopped(17000))["values"]["left"]
    assert left["max_rut_mm"] < 1.7 and left["measured_rut_mm"] > 3.7


TOO_LOW = ("The rut of the left wheel at 20,000 passes is estimated at 1.65 mm, but 3.72 mm was already measured by pass 16,996. "
           "The rut of the right wheel at 20,000 passes is estimated at 2.49 mm, but 3.18 mm was already measured by pass 16,996. A rut cannot get shallower, so these estimates are too low.")


def test_an_estimate_below_the_measured_rut_is_a_warning_before_and_after_saving(mix, load, stopped):
    path = stopped(17000)
    (p,) = runs.preview(*mix, "hamburg", None, [(path.name, path.read_bytes())])
    saved = load(path)
    assert p["warning"] == saved["too_low"] == TOO_LOW
    assert differences(path, saved["values"]) == []                       # and no number changes
    # A slope chosen by hand makes the rut a measured one, so only the other wheel is still an estimate.
    (one,) = runs.change(*mix, saved["id"], "A", {"picks": {"strip_left": 15000.0}})
    assert "left wheel" not in one["too_low"] and one["too_low"].endswith("so this estimate is too low.")
    (none,) = runs.change(*mix, saved["id"], "A", {"picks": {"strip_right": 16000.0}})
    assert none["too_low"] == ""


def test_a_whole_test_and_one_that_reads_max_rut_have_no_such_warning(mix, load, stopped):
    """The curve of a whole test ends at its last readings, so a few hundredths between the two only come from the smoothing."""
    whole, short = load(0), load(stopped(16000))
    assert whole["values"]["left"]["max_rut_mm"] < whole["values"]["left"]["measured_rut_mm"] and short["values"]["left"]["max_rut_mm"] == "Max rut"
    assert whole["too_low"] == short["too_low"] == load(0, APA)["too_low"] == ""


def test_only_the_results_that_were_estimated_say_so(mix, load, stopped):
    saved = load(stopped(17000))
    (one,) = runs.change(*mix, saved["id"], "A", {"picks": {"strip_left": 15000.0}})
    (both,) = runs.change(*mix, saved["id"], "A", {"picks": {"strip_right": 16000.0}})
    assert [r["estimated"] for r in both["results"]] == [True, True, False]
    assert load(1)["results"][0]["estimated"] is False
    assert (one["values"]["left"]["estimated"], one["values"]["right"]["estimated"]) == (False, True)


# ---- choosing slopes ----

def test_the_record_says_which_slope_was_chosen_and_where(mix, load):
    saved = load()
    (now,) = runs.change(*mix, saved["id"], "B", {"picks": {"strip_right": 18000.0, "creep_right": 12000.5}})
    assert now["results"][1]["changed"] == [{"field": "Right creep slope", "old": "automatic", "new": "chosen at pass 12,000.5"},
                                            {"field": "Right stripping slope", "old": "automatic", "new": "chosen at pass 18,000"}]
    (back,) = runs.change(*mix, saved["id"], "B", {"picks": {"creep_right": None}})
    assert back["results"][2]["changed"] == [{"field": "Right creep slope", "old": "chosen at pass 12,000.5", "new": "automatic"}]


@pytest.mark.parametrize("picks, why", [
    ({"strip_left": 20001.0}, "left wheel was measured from pass 0 to pass 19,998"),
    ({"creep_right": -1.0}, "right wheel was measured from pass 0 to pass 19,998"),
    ({"creep_left": 18000.0}, "On the left wheel, creep would be at pass 18,000 and stripping at pass 17,450"),
    ({"creep_right": 15000.0, "strip_right": 14000.0}, "On the right wheel, creep would be at pass 15,000 and stripping at pass 14,000"),
    ({"creep_left": float("nan")}, "should be a number"), ({"inflection": 5.0}, "cannot be chosen for Hamburg")])
def test_a_slope_that_would_mean_nothing_is_refused(mix, load, picks, why):
    saved = load()
    for ask in (lambda: runs.change(*mix, saved["id"], "A", {"picks": picks}), lambda: runs.try_on(*mix, saved["id"], {"picks": picks})):
        with pytest.raises(LibraryError, match=why):
            ask()
    assert runs.runs(*mix) == [saved]


def test_apa_has_nothing_to_choose(mix, load):
    saved = load(0, APA)
    for values in ({"picks": {"creep_left": 100.0}}, {"trim_x": 10.0}):
        with pytest.raises(LibraryError, match="cannot be chosen for APA"):
            runs.change(*mix, saved["id"], "A", values)


# ---- the samples of a run ----

def test_a_run_keeps_every_sample_and_averages_their_air_voids(mix, load):
    ids = [put(mix, "HAM", str(n), voids) for n, voids in enumerate((6.8, 7.1, 7.0, 7.4), start=1)]
    saved = load(used=ids)
    assert saved["label"] == "HAM · 1, 2, 3, 4"
    assert [(s["id"], s["label"], s["air_voids_pct"]) for s in saved["inputs"]["samples"]] == [(i, f"HAM · {n}", a) for i, n, a in zip(ids, "1234", (6.8, 7.1, 7.0, 7.4))]
    assert saved["inputs"]["air_voids"] == {"pct": pytest.approx(7.075), "from": "average of 4 cut samples"}
    assert saved["since"] == [] and saved["inputs"]["template"] is None


@pytest.mark.parametrize("voids, pct, source", [((7.0,), 7.0, "cut"), ((None,), None, "cut"), ((7.0, None, 6.0), 6.5, "average of 2 of 3 cut samples"), ((None, None), None, "2 cut samples")])
def test_a_sample_without_air_voids_is_left_out_of_the_average(mix, load, voids, pct, source):
    saved = load(used=[put(mix, "HAM", str(n), a) for n, a in enumerate(voids)])
    assert saved["inputs"]["air_voids"] == {"pct": pct, "from": source}


def test_samples_of_different_kinds_and_tabs_are_named_in_full(mix, load):
    used = [put(mix, "HAM", "1", 7.0), put(mix, "115", "2", 6.0, "compacted", "115"), put(mix, "HAM", "3", 8.0)]
    saved = load(used=used)
    assert saved["label"] == "HAM · 1, 3 (62 mm) + 115 · 2 (115 mm)" and saved["inputs"]["air_voids"]["from"] == "average of 3 cut and compacted samples"


def test_a_sample_counts_once(mix, load):
    one = put(mix, "HAM", "1", 7.0)
    assert len(load(used=[one, one])["inputs"]["samples"]) == 1


def test_a_corrected_sample_is_pointed_out_and_the_result_stays(mix, load):
    ids = [put(mix, "HAM", str(n), 7.0) for n in (1, 2)]
    saved = load(used=ids)
    samples.change(*mix, ids[1], "A", {"air_voids_pct": 8.0})
    (now,) = runs.runs(*mix)
    assert now["since"] == ["The air voids of HAM · 2 are now 8.0%. This result was saved with 7.0%."] and now["inputs"] == saved["inputs"]
    (again,) = runs.change(*mix, saved["id"], "A", {})
    assert again["since"] == [] and again["inputs"]["air_voids"]["pct"] == 7.5 and again["values"] == saved["values"]
    assert {"field": "Air voids (%)", "old": 7.0, "new": 7.5} in again["results"][1]["changed"]


def test_two_corrections_that_leave_the_average_alone_are_still_recorded(mix, load):
    ids = [put(mix, "HAM", str(n), a) for n, a in ((1, 6.0), (2, 8.0))]
    saved = load(used=ids)
    for i, a in zip(ids, (7.0, 7.0)):
        samples.change(*mix, i, "A", {"air_voids_pct": a})
    (now,) = runs.change(*mix, saved["id"], "A", {})
    assert now["results"][1]["changed"] == [{"field": "Samples", "old": "HAM · 1, 62 mm, cut, 6.0%; HAM · 2, 62 mm, cut, 8.0%", "new": "HAM · 1, 62 mm, cut, 7.0%; HAM · 2, 62 mm, cut, 7.0%"}]


def test_the_record_rounds_an_average_as_excel_shows_it(mix, load):
    """Python alone turns 6.475 into 6.47."""
    saved = load(used=[put(mix, "HAM", str(n), a) for n, a in enumerate((6.4, 6.3, 6.2, 7.0))])
    (now,) = runs.change(*mix, saved["id"], "A", {"samples": []})
    assert saved["inputs"]["air_voids"]["pct"] == pytest.approx(6.475, rel=1e-15) and {"field": "Air voids (%)", "old": 6.48, "new": None} in now["results"][1]["changed"]


def test_the_samples_of_a_run_can_be_corrected(mix, load):
    ids = [put(mix, "HAM", str(n), 6.0 + n) for n in (1, 2, 3)]
    saved = load(used=ids[:2])
    (now,) = runs.change(*mix, saved["id"], "A", {"samples": ids[1:]})
    assert now["label"] == "HAM · 2, 3" and now["inputs"]["air_voids"]["pct"] == 8.5 and now["values"] == saved["values"]
    (none,) = runs.change(*mix, saved["id"], "A", {"samples": [], "air_voids_pct": 7.2})
    assert none["label"] == saved["file_name"] and none["inputs"]["samples"] == [] and none["inputs"]["air_voids"] == {"pct": 7.2, "from": "typed"}


def test_one_sample_and_several_are_not_mixed_up(mix, load, templates):
    one = put(mix, "HAM", "1", 7.0)
    path = HAMBURG.file_path(HAMBURG.specimens()[0])
    with pytest.raises(LibraryError, match="One Hamburg file tests several samples"):
        runs.load(*mix, "A", "hamburg", None, [(path.name, path.read_bytes())], [{"sample": one}])
    s = v3_samples.get("ideal_ct")
    path = s.file_path(s.specimens()[0])
    with pytest.raises(LibraryError, match="One IDEAL-CT file tests one sample"):
        runs.load(*mix, "A", "ideal_ct", templates.get(s.template), [(path.name, path.read_bytes())], [{"samples": [one], "dimensions": dict(s.dimensions)}])
    assert runs.runs(*mix) == []


# ---- before saving ----

def test_every_wheel_is_shown_before_saving(mix):
    for s, names in ((HAMBURG, ["Left wheel", "Right wheel"]), (APA, ["Left wheel", "Middle wheel"])):
        path = s.file_path(s.specimens()[0])
        (p,) = runs.preview(*mix, s.module, None, [(path.name, path.read_bytes())])
        assert [w["name"] for w in p["wheels"]] == names and p["problem"] == p["warning"] == "" and p["sample"] is None
        assert all(len(w["x"]) == len(w["y"]) > 8000 for w in p["wheels"]) and p["x"] == []


def test_a_file_of_the_other_wheel_test_is_pointed_out(mix, load):
    """A Hamburg file read as APA gives 3.48 and 2.96 mm without any error, and neither is its rut."""
    for s, other in ((HAMBURG, APA), (APA, HAMBURG)):
        for f in s.specimens():
            (p,) = runs.preview(*mix, other.module, None, [(f.name, s.file_path(f).read_bytes())])
            assert p["problem"] or p["warning"] == runs.OTHER_WHEEL_TEST[other.module]
    saved = load(HAMBURG.file_path(HAMBURG.specimens()[0]), APA)
    assert saved["error"] == "" and runs.chart(*mix, saved["id"])["warning"] == runs.OTHER_WHEEL_TEST["apa"]


def test_a_shortened_file_keeps_its_readings(mix, load, stopped):
    whole, short = (runs.points(*mix, load(x)["id"]) for x in (0, stopped(17000)))
    assert whole["columns"] == short["columns"] == ["Left wheel, cycles", "Left wheel, rut (mm)", "Right wheel, cycles", "Right wheel, rut (mm)"]
    assert short["total"] == 8499
    for a, b in zip(short["rows"], whole["rows"]):
        assert a == pytest.approx(b, rel=1e-15)                           # openpyxl writes 16 digits
