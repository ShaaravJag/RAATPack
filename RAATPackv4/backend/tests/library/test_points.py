"""Trimming the start of an SCB curve and choosing its inflection point by hand (SPEC D-6, plan task 29)."""
import json
import math

import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack.equations import scb as v3_scb
from raatpack4.library import runs
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library
from scripts import verify_engine as v

SCB = v3_samples.get("scb")
FILES = SCB.specimens()


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix, templates):
    """load() saves the first SCB sample file. load(2, "ideal_ct") saves another one."""
    def save(which=0, test="scb"):
        s = v3_samples.get(test)
        f = s.specimens()[which]
        return runs.load(*mix, "A", test, templates.get(s.template), [(f.name, s.file_path(f).read_bytes())], [{"dimensions": dict(s.dimensions)}])[-1]
    return save


@pytest.fixture
def stopped(mix, load, templates):
    """A test that was stopped soon after its peak, where version 2 asked for the inflection point."""
    rows = [r[1:] for r in runs.points(*mix, load(3)["id"])["rows"]]
    y = np.array([r[1] for r in rows])
    rows = rows[:int(y.argmax()) + int(np.argmax(y[y.argmax():] < 0.9 * y.max()))]
    data = "\n".join(f"{a!r},{b!r}" for a, b in rows).encode()
    saved = runs.load(*mix, "A", "scb", templates.get("Default_-_SCB"), [("stopped.csv", data)], [{"dimensions": dict(SCB.dimensions)}])[-1]
    return saved, np.array(rows)


# ---- the numbers ----

@pytest.mark.parametrize("which", range(len(FILES)))
def test_trims_and_picks_give_version_3s_results_to_the_last_digit(mix, load, which):
    saved, f = load(which), FILES[which]
    auto = saved["values"]["inflection_x"]
    for pick, trim in [(auto, None), (auto + 0.03, None), (1.3 * auto, None), (None, 0.05), (None, 0.2), (auto, 0.1), (None, None)]:
        (now,) = runs.change(*mix, saved["id"], "A", {"picks": {"inflection": pick}, "trim_x": trim})
        old = v.v3.result_dict("scb", v.run_v3(SCB, f, dict(SCB.dimensions), {} if pick is None else {"inflection": pick}, trim))
        assert old and v.Comparison().check(json.loads(json.dumps(old)), now["values"]).differences == []
    assert now["values"] == saved["values"] and len(now["results"]) == 8                     # both taken back


def test_the_pick_in_version_2s_report_gives_its_printed_numbers(mix, load):
    """N-1: sample 1A was probably picked by hand, 0.03 mm from the automatic point."""
    saved = load(0)
    printed = lambda r: (round(r["values"]["slope_kN_per_mm"], 2), round(r["values"]["flexibility_index"], 2))
    assert printed(saved) == (-3.02, 7.29)
    assert printed(runs.change(*mix, saved["id"], "A", {"picks": {"inflection": 2.266}})[0]) == (-3.01, 7.32)


def test_a_curve_that_needs_a_pick_says_so_until_it_has_one(mix, stopped):
    saved, curve = stopped
    old = v3_scb.analyse(curve[:, 0], curve[:, 1], 50.0, 58.0)
    assert saved["needs_pick"] is True and old.needs_pick and saved["values"]["flexibility_index"] == old.flexibility_index      # version 3's estimate (N-3)
    at = float(curve[-5, 0])
    now = runs.change(*mix, saved["id"], "A", {"picks": {"inflection": at}})[-1]
    old = v3_scb.evaluate_at(curve[:, 0], curve[:, 1], 50.0, 58.0, at)
    assert now["needs_pick"] is False and now["values"]["picked"] is True and now["values"]["flexibility_index"] == old.flexibility_index


def test_other_tests_never_need_a_pick(mix, load):
    assert load(0, "ideal_ct")["needs_pick"] is False


# ---- trying and saving ----

def test_trying_a_point_saves_nothing_and_shows_what_saving_would_give(mix, load):
    saved, lines = load(), mix[0].history(mix[1])
    for values in ({"picks": {"inflection": 2.4}}, {"trim_x": 0.2}, {}):
        tried = runs.try_on(*mix, saved["id"], values)
        assert runs.runs(*mix) == [saved] and mix[0].history(mix[1]) == lines
    assert tried["values"] == saved["values"] and tried["chart"]["series"][0]["name"] == saved["label"]
    tried = runs.try_on(*mix, saved["id"], {"picks": {"inflection": 2.4}, "trim_x": 0.2})
    (now,) = runs.change(*mix, saved["id"], "B", {"picks": {"inflection": 2.4}, "trim_x": 0.2})
    assert now["values"] == tried["values"] != saved["values"]
    chart, points = runs.chart(*mix, saved["id"]), runs.points(*mix, saved["id"])
    assert chart["series"] == tried["chart"]["series"] and chart["differs"] is False
    assert points["rows"][0][1] == chart["series"][0]["x"][0] == pytest.approx(0.2, abs=0.01)       # the readings shown are the ones used


def test_the_record_says_what_was_chosen(mix, load):
    saved, at = load(), 2.2660000000000005
    runs.change(*mix, saved["id"], "B", {"picks": {"inflection": at}})
    (now,) = runs.change(*mix, saved["id"], "C", {"trim_x": 0.1234567, "picks": {"inflection": None}})
    assert [(r["person"], r["changed"]) for r in now["results"][1:]] == [
        ("B", [{"field": "Inflection point", "old": "automatic", "new": "chosen at 2.266 mm"}]),
        ("C", [{"field": "Start of the curve", "old": "not trimmed", "new": "trimmed at 0.123 mm"}, {"field": "Inflection point", "old": "chosen at 2.266 mm", "new": "automatic"}])]
    assert (now["inputs"]["picks"], now["inputs"]["trim_x"]) == ({}, 0.1234567)
    with mix[0].open() as db:
        exact = [json.loads(r["inputs"])["picks"] for r in db.execute("SELECT inputs FROM result ORDER BY id")]
    assert exact == [{}, {"inflection": at}, {}]                                             # every digit is kept
    last = mix[0].history(mix[1])[-1]
    assert (last["person"], last["field"], last["old"], last["new"]) == ("C", f"{saved['file_name']}: Inflection point", "chosen at 2.266 mm", "automatic")
    assert runs.change(*mix, saved["id"], "C", {"trim_x": 0.1234567}) == [now]               # nothing changed, so nothing is added


def test_points_so_close_that_they_read_the_same_are_still_two_results(mix, load):
    saved = load()
    runs.change(*mix, saved["id"], "A", {"picks": {"inflection": 2.26601}})
    (now,) = runs.change(*mix, saved["id"], "A", {"picks": {"inflection": 2.26602}})
    assert len(now["results"]) == 3 and [c["field"] for c in now["results"][2]["changed"]] == ["Inflection point"]


def test_a_point_stays_when_a_dimension_is_corrected(mix, load):
    saved = load()
    runs.change(*mix, saved["id"], "A", {"picks": {"inflection": 2.4}, "trim_x": 0.1})
    (now,) = runs.change(*mix, saved["id"], "A", {"dimensions": {"thickness_mm": 49.0}})
    assert (now["inputs"]["picks"], now["inputs"]["trim_x"], now["values"]["picked"]) == ({"inflection": 2.4}, 0.1, True)


def test_another_template_clears_the_points_and_says_so(mix, load, templates):
    """They were chosen on a curve that is now read differently."""
    saved = load()
    runs.change(*mix, saved["id"], "A", {"picks": {"inflection": 2.4}, "trim_x": 0.1})
    (same,) = runs.change(*mix, saved["id"], "A", {}, templates.get(SCB.template))
    assert same["inputs"]["trim_x"] == 0.1 and len(same["results"]) == 2
    (now,) = runs.change(*mix, saved["id"], "A", {}, templates.get("MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond"))
    assert (now["inputs"]["picks"], now["inputs"]["trim_x"]) == ({}, None)
    assert [c["field"] for c in now["results"][2]["changed"]] == ["File template", "Start of the curve", "Inflection point"]


def test_trimming_up_to_the_peak_does_not_look_like_a_wrong_template(mix, load):
    saved = load()
    (now,) = runs.change(*mix, saved["id"], "A", {"trim_x": 1.851})
    chart = runs.chart(*mix, saved["id"])
    assert chart["series"][0]["y"][0] == max(chart["series"][0]["y"]) == now["values"]["peak_load_kN"] and chart["warning"] == ""


# ---- points that cannot be right ----

@pytest.mark.parametrize("values,says", [
    ({"picks": {"inflection": 1.0}}, "after the peak, between 1.851 and 4.397 mm"), ({"picks": {"inflection": 9.0}}, "after the peak"),
    ({"trim_x": 3.0}, "before its peak, between 0.000 and 1.851 mm"), ({"trim_x": 9.0}, "before its peak"), ({"trim_x": -1.0}, "before its peak"),
    ({"trim_x": math.nan}, "should be a number"), ({"picks": {"inflection": math.inf}}, "should be a number"), ({"picks": {"slope": 2.0}}, "cannot be chosen")])
def test_a_point_that_cannot_be_right_is_refused(mix, load, values, says):
    saved = load()
    for ask in (lambda: runs.try_on(*mix, saved["id"], values), lambda: runs.change(*mix, saved["id"], "A", values)):
        with pytest.raises(LibraryError, match=says):
            ask()
    assert runs.runs(*mix) == [saved]


@pytest.mark.parametrize("values", [{"trim_x": 1.0}, {"picks": {"inflection": 1.0}}])
def test_only_tests_with_points_take_them(mix, load, values):
    with pytest.raises(LibraryError, match="cannot be chosen for IDEAL-CT"):
        runs.change(*mix, load(0, "ideal_ct")["id"], "A", values)
