"""Side by side: which results share an average, and what is said about it (SPEC 5.4, plan task 37)."""
import statistics

import numpy
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.added import notes
from raatpack4.library import catalog, compare, conditions, exclusions, files, runs, samples, settings
from raatpack4.library.store import Library
from scripts.shorten_hamburg import shorten


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path / "library")
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix, templates):
    """load("scb", 0, temperature_c=25) saves the first SCB sample file, tested at 25 °C."""
    def save(test, which=0, used=(), path=None, **under):
        s = v3_samples.get(test)
        path = path or s.file_path(s.specimens()[which])
        entered = {"conditions": under, "dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}, **({"samples": list(used)} if catalog.has_several(test) else {"sample": used[0] if used else None})}
        return runs.load(*mix, "A", test, templates.get(s.template) if s.template else None, [(path.name, path.read_bytes())], [entered])[-1]
    return save


@pytest.fixture
def groups_of(mix):
    def found(test):
        return next(t for t in compare.side_by_side(*mix)["tests"] if t["test"] == test)["groups"]
    return found


def put(mix, sample_type, number, air_voids=7.0, kind="cut", tab="62"):
    return samples.add(*mix, "A", {"tab": tab, "kind": kind, "type": sample_type, "number": number, "air_voids_pct": air_voids})[-1]["id"]


def names(groups):
    return [(g["name"], len(g["rows"])) for g in groups]


# ---- the averages ----

@pytest.mark.parametrize("test", [t for t in catalog.READY if not catalog.has_several(t)])
def test_each_column_is_averaged_over_the_saved_results(load, groups_of, test):
    count = min(3, len(v3_samples.get(test).specimens()))
    saved = [load(test, i, temperature_c=20) for i in range(count)]
    [group] = groups_of(test)
    assert [r["values"] for r in group["rows"]] == [{c["key"]: r["values"][c["key"]] for c in catalog.compared(test)} for r in saved]
    for c in catalog.compared(test):
        values = [r["values"][c["key"]] for r in saved if r["values"][c["key"]] is not None]
        found = group["columns"][c["key"]]
        assert found["n"] == len(values) and found["average"] == pytest.approx(statistics.mean(values), rel=1e-12)
        if len(values) > 1:
            assert found["sd"] == pytest.approx(statistics.stdev(values), rel=1e-9, abs=1e-12)
            assert found["cov"] == pytest.approx(100 * statistics.stdev(values) / statistics.mean(values), rel=1e-9, abs=1e-9)
    assert group["counted"] == count and not group["new"]


def test_the_main_result_is_the_first_column(load, mix):
    for test in catalog.READY:
        load(test)
    found = {t["test"]: t["columns"][0]["key"] for t in compare.side_by_side(*mix)["tests"]}
    assert list(found) == list(catalog.READY)
    assert found == {**catalog.MAIN, "apa": "rut_mm"}


def test_three_hamburg_and_four_apa_files_over_every_wheel(load, groups_of, tmp_path):
    s = v3_samples.get("hamburg")
    third = shorten(s.file_path(s.specimens()[0]), tmp_path / "third.xlsx", 17000)
    hamburg = [load("hamburg", 0, temperature_c=50), load("hamburg", 1, temperature_c=50), load("hamburg", path=third, temperature_c=50)]
    apa = [load("apa", i, temperature_c=64) for i in range(4)]

    [group] = groups_of("hamburg")
    ruts = [r["values"][side]["max_rut_mm"] for r in hamburg for side in ("left", "right")]
    assert [(r["wheel"], r["values"]["max_rut_mm"]) for r in group["rows"]] == list(zip(["left", "right"] * 3, ruts))
    assert group["columns"]["max_rut_mm"]["average"] == pytest.approx(sum(ruts) / 6) and group["columns"]["max_rut_mm"]["n"] == 6 and group["new"]
    points = [w for r in hamburg for side in ("left", "right") if (w := r["values"][side]["sip_cycles"]) is not None]
    assert group["columns"]["sip_cycles"]["n"] == len(points) < 6 and group["columns"]["sip_cycles"]["average"] == pytest.approx(statistics.mean(points))
    assert "2 of these ruts are estimated beyond the end of their tests." in group["notes"]
    stopped = [hamburg[2]["values"][side] for side in ("left", "right")]                          # the fitted curve turns back after pass 17,000
    assert all(w["max_rut_mm"] < w["measured_rut_mm"] for w in stopped) and [r["below_measured"] for r in group["rows"]] == [False] * 4 + [True] * 2
    assert "2 estimated ruts are lower than the ruts that were already measured, so they are too low." in group["notes"]

    [group] = groups_of("apa")
    ruts = [r["values"][f"{side}_rut_mm"] for r in apa for side in ("left", "center", "right") if r["values"][f"{side}_rut_mm"] is not None]
    assert [r["values"]["rut_mm"] for r in group["rows"]] == ruts and len(ruts) == 8                # an unused wheel has no row
    assert group["columns"]["rut_mm"] == {"average": pytest.approx(sum(ruts) / 8), "sd": pytest.approx(statistics.stdev(ruts)), "cov": pytest.approx(100 * statistics.stdev(ruts) / statistics.mean(ruts)), "n": 8}


@pytest.mark.parametrize("estimated, rut, too_low", [(True, 3.4, True), (True, 3.6, False), (True, "Max rut", False), (False, 3.4, False)])
def test_only_an_estimate_below_the_measured_rut_is_called_too_low(estimated, rut, too_low):
    assert notes.below_measured({"estimated": estimated, "max_rut_mm": rut, "measured_rut_mm": 3.5}) is too_low


def test_one_wheel_file_alone_is_averaged_as_version_2_did(load, groups_of):
    saved = load("hamburg", 1)
    [group] = groups_of("hamburg")
    assert not group["new"]
    assert {k: v["average"] for k, v in group["columns"].items()} == pytest.approx(saved["values"]["average"])
    saved = load("apa", 0)
    assert groups_of("apa")[0]["columns"]["rut_mm"]["average"] == pytest.approx(saved["values"]["average_rut_mm"])


# ---- what is kept apart ----

def test_different_conditions_are_never_averaged_together(load, groups_of):
    a, b, c = (load("scb", i, temperature_c=t) for i, t in enumerate((25, 15, 25)))
    found = groups_of("scb")
    assert names(found) == [("15 °C", 1), ("25 °C", 2)]
    assert found[0]["columns"]["flexibility_index"]["average"] == b["values"]["flexibility_index"]
    assert found[1]["columns"]["flexibility_index"]["average"] == pytest.approx((a["values"]["flexibility_index"] + c["values"]["flexibility_index"]) / 2)


def test_aged_samples_are_kept_apart(mix, load, groups_of):
    young, old, more = put(mix, "SCB", "1"), put(mix, "LTOA SCB", "1"), put(mix, "LTOA SCB", "2")
    load("scb", 0, [young], temperature_c=25), load("scb", 1, [old], temperature_c=25), load("scb", 2, [more], temperature_c=25), load("scb", 3, temperature_c=25)
    assert names(groups_of("scb")) == [("25 °C, not aged", 1), ("25 °C, no sample chosen, so its ageing is not known", 1), ("25 °C, aged (LTOA)", 2)]


def test_a_corrected_sample_name_moves_its_result_at_once(mix, load, groups_of):
    a, b = put(mix, "SCB", "1"), put(mix, "SCB", "2")
    load("scb", 0, [a]), load("scb", 1, [b])
    assert len(groups_of("scb")) == 1
    samples.change(*mix, b, "A", {"type": "LTOA SCB"})
    assert [len(g["rows"]) for g in groups_of("scb")] == [1, 1]


def test_aged_and_unaged_samples_in_one_wheel_file_have_no_average(mix, load, groups_of):
    young, old = put(mix, "HAM", "1"), put(mix, "LTOA HAM", "2")
    load("hamburg", 0, [young, old], temperature_c=50), load("hamburg", 1, [young], temperature_c=50)
    alone, both = groups_of("hamburg")
    assert alone["name"] == "50 °C, not aged" and alone["counted"] == 2
    assert both["name"] == "50 °C, aged and unaged samples in one file" and len(both["rows"]) == 2 and both["counted"] == 0
    assert all(c["average"] is None for c in both["columns"].values()) and both["air_voids"]["average"] is None and "There is no average" in both["notes"][0]
    assert all("aged and unaged samples" in t["why_not"] for t in both["trends"].values())


def test_a_condition_that_was_not_entered_is_not_taken_to_be_the_same(load, groups_of):
    load("scb", 0, temperature_c=25, speed_mm_min=50), load("scb", 1, temperature_c=25), load("scb", 2)
    assert names(groups_of("scb")) == [("25 °C, 50 mm/min", 1), ("25 °C, loading speed not entered", 1), ("Conditions not entered", 1)]


def test_what_the_file_says_keeps_results_apart_but_is_not_taken_for_what_was_entered(load, groups_of, tmp_path):
    s = v3_samples.get("htidt")
    first = s.file_path(s.specimens()[0])
    said = conditions.written("htidt", first.name, first.read_bytes())["temperature_c"]
    warmer = tmp_path / "warmer.csv"
    text = first.read_bytes().decode("latin-1")
    line = next(l for l in text.splitlines() if l.casefold().startswith("temperature"))
    warmer.write_bytes(text.replace(line, line.replace(f"{said:g}", "44"), 1).encode("latin-1"))
    load("htidt", 0), load("htidt", path=warmer), load("htidt", 1, temperature_c=said)
    assert names(groups_of("htidt")) == [(f"{said:g} °C", 1), (f"Conditions not entered, the file says {said:g} °C", 1), ("Conditions not entered, the file says 44 °C", 1)]


def test_apa_files_are_kept_apart_by_how_far_they_went_and_not_by_the_plan(load, groups_of, monkeypatch):
    load("apa", 0, cycles=8000), load("apa", 2), load("apa", 3)                  # their last readings are 8,000, 8,001 and 8,000
    assert names(groups_of("apa")) == [("Conditions not entered, last reading at 8,000 cycles", 6)]
    monkeypatch.setattr(conditions, "SAID", {k: ({"cycles": 5000.0} if "2%" in k[2] else v) for k, v in conditions.SAID.items()})
    assert [n for n, _ in names(groups_of("apa"))] == ["Conditions not entered, last reading at 5,000 cycles", "Conditions not entered, last reading at 8,000 cycles"]


def test_a_wheel_file_is_read_only_once(mix, load, monkeypatch):
    monkeypatch.setattr(conditions, "SAID", {})
    saved = [load("apa", i) for i in range(2)]
    read = []
    real = compare.engine.run_file
    monkeypatch.setattr(compare.engine, "run_file", lambda *a: read.append(a[0]) or real(*a))
    runs.chart(*mix, saved[0]["id"])
    first = compare.side_by_side(*mix)
    assert len(read) == 2 and compare.side_by_side(*mix) == first and len(read) == 2          # one for the chart, and one for the file that had no chart yet


def test_the_groups_do_not_depend_on_which_charts_were_drawn(mix, load, tmp_path, monkeypatch):
    s = v3_samples.get("hamburg")
    monkeypatch.setattr(conditions, "SAID", {})
    load("hamburg", 0, temperature_c=50), load("hamburg", path=shorten(s.file_path(s.specimens()[1]), tmp_path / "stopped.xlsx", 17000), temperature_c=50), load("htidt", 0), load("scb", 0)
    before = compare.side_by_side(*mix)
    for r in runs.runs(*mix):
        runs.chart(*mix, r["id"])
    assert compare.side_by_side(*mix) == before and names(before["tests"][-1]["groups"]) == [("50 °C", 4)]


def test_no_two_groups_have_the_same_name():
    E, F, U = (compare.ENTERED, 25.0), (compare.FILE, 25.0), (compare.UNKNOWN, 0)
    for test, more in (("htidt", 0), ("beam", 1), ("apa", 2)):
        every = [(age, a, b, *[U] * more) for age in range(4) for a in (E, F, U) for b in (E, F, U)]
        found = compare._names(test, every)
        assert len(set(found)) == len(every), test


# ---- the line through the results against air voids ----

def test_the_trend_goes_through_the_results_that_count(mix, load, groups_of):
    main, voids = catalog.MAIN["cold_scb"], [5.2, 6.1, 7.4, 8.0]
    saved = [load("cold_scb", i, [put(mix, "SCB", str(i), air_voids=v)], temperature_c=-12) for i, v in enumerate(voids)]
    load("cold_scb", 4, temperature_c=-24)
    group, alone = groups_of("cold_scb")                                       # the one without a sample comes last, because its ageing is not known
    assert set(group["trends"]) == set(group["columns"]) and all("different air voids" in t["why_not"] for t in alone["trends"].values())
    for key, found in group["trends"].items():
        used = [(v, r) for v, r in zip(voids, saved) if r["values"][key] is not None]                       # the first sample file has no tail that can be fitted
        slope, intercept = numpy.polyfit([v for v, _ in used], [r["values"][key] for _, r in used], 1)
        assert found["why_not"] == "" and (found["slope"], found["intercept"], found["lowest"], found["highest"]) == (pytest.approx(slope, rel=1e-9), pytest.approx(intercept, rel=1e-9), used[0][0], 8.0)
        assert [(p["run"], p["value"]) for p in found["points"]] == [(r["id"], r["values"][key]) for _, r in used]
    exclusions.leave_out(*mix, saved[0]["id"], "", "A", "Cracked")
    found = groups_of("cold_scb")[0]["trends"][main]
    assert found["samples"] == 3 and found["lowest"] == 6.1 and found["slope"] == pytest.approx(numpy.polyfit(voids[1:], [r["values"][main] for r in saved[1:]], 1)[0], rel=1e-9)


def test_the_trend_of_a_wheel_test_uses_every_wheel_and_needs_three_files(mix, load, groups_of):
    saved = [load("apa", i, [put(mix, "APA", str(i), air_voids=v)], temperature_c=64) for i, v in enumerate((2.0, 4.0, 6.0))]
    [group] = groups_of("apa")
    found, points = group["trends"]["rut_mm"], [(v, r["values"][f"{side}_rut_mm"]) for v, r in zip((2.0, 4.0, 6.0), saved) for side in ("left", "center", "right") if r["values"][f"{side}_rut_mm"] is not None]
    assert [(p["air_voids"], p["value"]) for p in found["points"]] == points and len(points) > 3
    assert found["slope"] == pytest.approx(numpy.polyfit(*zip(*points), 1)[0], rel=1e-9)
    load("hamburg", 0, [put(mix, "HAM", "1", air_voids=5.0), put(mix, "HAM", "2", air_voids=8.0)], temperature_c=50)
    assert "here there is 1" in groups_of("hamburg")[0]["trends"]["max_rut_mm"]["why_not"]


def test_a_wheel_file_with_a_sample_without_air_voids_is_not_on_the_line(mix, load, groups_of):
    for i, v in enumerate((2.0, 4.0, 6.0, 8.0)):
        load("apa", i, [put(mix, "APA", str(i), air_voids=v), *([put(mix, "APA", "9", air_voids=None)] if i == 3 else [])], temperature_c=64)
    [group] = groups_of("apa")
    last = [r["run"] for r in group["rows"]][-1]
    found = group["trends"]["rut_mm"]
    assert found["highest"] == 6.0 and last not in {p["run"] for p in found["points"]} and found["without_air_voids"] == sum(r["run"] == last for r in group["rows"])


# ---- what is said about an average ----

def test_the_limits_in_the_settings_decide_the_notes_and_never_a_number(mix, load, groups_of):
    a, b, c = (put(mix, "SCB", n, air_voids=v) for n, v in (("1", 6.4), ("2", 7.0), ("3", 7.6)))
    for i, s in enumerate((a, b, c)):
        load("scb", i, [s], temperature_c=25)
    [group] = groups_of("scb")
    covs = {k: abs(v["cov"]) for k, v in group["columns"].items()}
    assert group["wide"] == [k for k, v in covs.items() if v > 15] and 0 < len(group["wide"]) < len(covs)
    assert any("above 15% for" in n and f"{covs[group['wide'][0]]:.1f}%" in n for n in group["notes"])
    assert "The air voids of SCB · 1 (6.4%) and SCB · 3 (7.6%) are more than 0.5 percentage points from the group's average of 7%." in group["notes"]
    assert [r["air_voids_apart"] for r in group["rows"]] == [pytest.approx(-0.6), None, pytest.approx(0.6)]

    settings.change(mix[0].folder, {"cov_pct": 1, "cov_by_test": {"scb": 100}, "air_voids_apart_pct": 0.6})
    [after] = groups_of("scb")
    assert after["wide"] == after["notes"] == [] and [r["air_voids_apart"] for r in after["rows"]] == [None] * 3                # the test's own limit counts before the general one
    changed = ("wide", "notes", "rows")
    assert {k: v for k, v in after.items() if k not in changed} == {k: v for k, v in group.items() if k not in changed}
    assert [{**r, "air_voids_apart": None} for r in group["rows"]] == after["rows"]
    settings.change(mix[0].folder, {"air_voids_apart_pct": 0.4})
    exclusions.leave_out(*mix, group["rows"][0]["run"], "", "A", "Cracked")                                                     # 7.0 and 7.6 average 7.3, so nothing that counts is more than 0.4 away
    assert [r["air_voids_apart"] for r in groups_of("scb")[0]["rows"]] == [None] * 3
    settings.change(mix[0].folder, {"cov_by_test": {"scb": None, "dct": 100}})
    assert groups_of("scb")[0]["wide"] == [k for k, v in covs.items() if v > 1]


def test_samples_without_air_voids_are_named_with_their_tab_when_there_are_several(mix, load, groups_of):
    a, b, c = put(mix, "HAM", "1", air_voids=6.0, tab="115"), put(mix, "HAM", "2", air_voids=None, tab="115"), put(mix, "HAM", "2", air_voids=None)
    load("hamburg", 0, [a, b], temperature_c=50)
    assert "Air voids are missing for HAM · 2." in groups_of("hamburg")[0]["notes"]
    load("hamburg", 1, [c], temperature_c=50)
    assert "Air voids are missing for HAM · 2 (115 mm) and HAM · 2 (62 mm)." in groups_of("hamburg")[0]["notes"]


def test_a_sample_without_a_tail_is_counted_only_for_cold_scb(load, groups_of):
    saved = [load("cold_scb", i, temperature_c=-12) for i in (0, 1)]                 # the first sample file has no tail that can be fitted
    assert [bool(r["values"]["tail_success"]) for r in saved] == [False, True]
    assert "No tail could be fitted for one of these samples, so its fracture energy is without one." in groups_of("cold_scb")[0]["notes"]
    load("scb", 0, temperature_c=25)
    assert not any("tail" in n for n in groups_of("scb")[0]["notes"])

def test_a_group_without_conditions_says_so(load, groups_of):
    load("scb", 0)
    assert [n for n in groups_of("scb")[0]["notes"] if "cannot tell" in n] == []         # one result is not an average
    load("scb", 1)
    conditions_note, ageing_note = [n for n in groups_of("scb")[0]["notes"] if "cannot tell" in n]
    assert "No conditions were entered" in conditions_note and "No sample was chosen" in ageing_note


def test_max_rut_in_one_wheel_is_never_averaged_away(mix, load, groups_of, monkeypatch):
    first, second = load("hamburg", 0, temperature_c=50), load("hamburg", 1, temperature_c=50)
    real = runs.runs

    def with_max(*a):
        out = real(*a)
        out[1]["values"]["left"]["max_rut_mm"] = "Max rut"
        return out
    monkeypatch.setattr(compare.runs, "runs", with_max)
    [group] = groups_of("hamburg")
    assert group["columns"]["max_rut_mm"] == {"average": "Max rut", "sd": None, "cov": None, "n": 4} and any("at least one wheel does" in n for n in group["notes"])
    assert isinstance(group["columns"]["creep_slope"]["average"], float)
    exclusions.leave_out(*mix, second["id"], "left", "A", "The wheel was loose")
    [group] = groups_of("hamburg")
    assert group["columns"]["max_rut_mm"]["average"] == pytest.approx(statistics.mean([first["values"][s]["max_rut_mm"] for s in ("left", "right")] + [second["values"]["right"]["max_rut_mm"]]))
    assert not any("Max rut" in n for n in group["notes"])


def test_a_file_that_could_not_be_calculated_is_shown_and_not_counted(mix, load, groups_of):
    load("scb", 0, temperature_c=25)
    runs.change(*mix, load("scb", 1, temperature_c=25)["id"], "A", {"dimensions": {"thickness_mm": None}}, None)
    [group] = groups_of("scb")
    assert [r["failed"] for r in group["rows"]] == [False, True] and group["columns"]["flexibility_index"]["n"] == 1
    assert "One file could not be calculated, so it is not in the average." in group["notes"]


def test_a_tail_that_is_counted_for_only_some_is_said(mix, load, groups_of):
    first = load("cold_scb", 1, temperature_c=-12)                              # the first sample file has no tail that can be fitted
    load("cold_scb", 2, temperature_c=-12)
    tail = "The fitted tail is counted for some"
    before = [n for n in groups_of("cold_scb")[0]["notes"] if tail in n]
    runs.change(*mix, first["id"], "A", {"tail": not first["inputs"]["tail"]}, None)
    after = [n for n in groups_of("cold_scb")[0]["notes"] if tail in n]
    assert (not before) and after


def test_a_missing_or_damaged_file_does_not_hide_the_results(mix, load, groups_of, monkeypatch):
    saved = load("htidt", 0)
    monkeypatch.setattr(conditions, "SAID", {})
    files._path(mix[0].folder, saved["file_sha256"]).write_bytes(b"damaged")
    assert names(groups_of("htidt")) == [("Conditions not entered", 1)]
    assert groups_of("htidt")[0]["rows"][0]["values"]["peak_load_N"] == saved["values"]["peak_load_N"]


def test_looking_changes_nothing(mix, load):
    load("scb", 0), load("hamburg", 0)
    with mix[0].open() as db:
        before = list(db.iterdump())
    compare.side_by_side(*mix)
    with mix[0].open() as db:
        assert list(db.iterdump()) == before
    assert compare.side_by_side(*mix)["runs"] == runs.runs(*mix)
