"""Every note beside an average has a case that makes it appear and one, as close as possible, that does not (SPEC 5.5)."""
import re
from copy import deepcopy

import pytest

from raatpack4.added import groups, notes
from raatpack4.engine.equations.hamburg import MAX_RUT

COLUMNS = [{"key": "x", "label": "Peak Load (kN)"}, {"key": "slope", "label": "Slope (kN/mm)"}]
WORDS = r"\b(pass|passes|passed|fail|fails|failed|accept\w*|reject\w*|good|bad|poor|ok|okay|meets?|invalid)\b"


def row(name, x=100.0, air_voids=7.0, **more):
    return {"name": name, "run": name, "values": {"x": x, "slope": None}, "air_voids": air_voids, "missing": [] if air_voids is not None else [name], "left_out": None, "failed": False,
            "estimated": False, "below_measured": False, "needs_pick": False, "no_tail": False, "tail": None, **more}


def said(*rows, cov=15.0, apart=0.5, averaged=True, conditions=True, ageing=True):
    rows = list(rows)
    before = deepcopy(rows)
    counted = rows if averaged else []
    out = notes.of_group(rows, averaged=averaged, conditions_entered=conditions, ageing_known=ageing, columns=COLUMNS, statistics={c["key"]: groups.average(counted, c["key"]) for c in COLUMNS},
                         average_air_voids_pct=groups.average_air_voids(counted)["average"], cov_limit_pct=cov, air_voids_limit_pct=apart)
    assert rows == before                                                        # a note never changes a number
    assert not any(re.search(WORDS, n, re.IGNORECASE) for n in out), out          # and never judges a result
    return out


LEFT_OUT = {"left_out": {"reason": "x"}}
NOTED = {
    # what it says: the rows, and what is said
    "conditions": (dict(conditions=False), {}, ["No conditions were entered for these results, so the program cannot tell whether they were all tested in the same way."]),
    "ageing": (dict(ageing=False), {}, ["No sample was chosen for these files, so the program cannot tell whether any of the samples were aged."]),
    "failed": ({}, dict(x=None, failed=True), ["One file could not be calculated, so it is not in the average."]),
    "estimated": ({}, dict(estimated=True), ["One of these ruts is estimated beyond the end of its test."]),
    "below measured": ({}, dict(below_measured=True), ["One estimated rut is lower than the rut that was already measured, so it is too low."]),
    "needs a pick": ({}, dict(needs_pick=True), ["One of these results is only an estimate until a point is chosen on its curve."]),
    "no tail": ({}, dict(no_tail=True), ["No tail could be fitted for one of these samples, so its fracture energy is without one."]),
    "some tails": ({}, dict(tail=True), ["The fitted tail is counted for some of these samples and not for others, so their fracture energies do not cover the same part of the test."]),
    "max rut": ({}, dict(x=MAX_RUT), ["The average reads “Max rut” because at least one wheel does. It is never taken over only the better wheels."]),
    "no air voids": ({}, dict(air_voids=None), ["Air voids are missing for B."]),
}


def test_an_ordinary_group_has_no_notes():
    assert said(row("A"), row("B"), row("C")) == []


@pytest.mark.parametrize("about, second, expected", NOTED.values(), ids=NOTED)
def test_each_note_appears_when_it_should_and_not_for_what_is_left_out(about, second, expected):
    assert said(row("A"), row("B", **second), **about) == expected
    assert said(row("A"), row("B", **second, **LEFT_OUT), **about) == []


def test_several_at_once_are_counted_or_named():
    many = [row(n, estimated=True, needs_pick=True, no_tail=True, below_measured=True, air_voids=None) for n in "BCD"]
    assert said(row("A"), *many) == ["3 of these ruts are estimated beyond the end of their tests.", "3 estimated ruts are lower than the ruts that were already measured, so they are too low.",
                                     "3 of these results are only estimates until a point is chosen on their curves.", "No tail could be fitted for 3 of these samples, so their fracture energies are without one.",
                                     "Air voids are missing for B, C and D."]
    assert said(*[row(f"S{i}", air_voids=None) for i in range(1, 9)]) == ["Air voids are missing for S1, S2, S3, S4, S5 and 3 more."]
    assert said(*[row(f"S{i}", air_voids=None) for i in range(1, 7)]) == ["Air voids are missing for S1, S2, S3, S4, S5 and S6."]


# ---- air voids away from the average ----

def test_air_voids_more_than_the_limit_from_the_average_are_named():
    # 6.4, 7.0 and 7.6 average 7.0. Two of them are 0.6 away, one below and one above.
    rows = [row("A", air_voids=6.4), row("B", air_voids=7.0), row("C", air_voids=7.6)]
    assert said(*rows) == ["The air voids of A (6.4%) and C (7.6%) are more than 0.5 percentage points from the group's average of 7%."]
    assert said(*rows, apart=0.6) == []                                            # exactly on the limit
    assert said(*rows, apart=0.59) == ["The air voids of A (6.4%) and C (7.6%) are more than 0.59 percentage points from the group's average of 7%."]


def test_a_difference_of_exactly_the_limit_is_not_pointed_out():
    # Computers store 8.3 and 7.8 a little off, so 8.3 - 7.8 is a hair more than 0.5.
    assert 8.3 - 7.8 > 0.5 and notes.apart(8.3, 7.8, 0.5) is None and notes.apart(7.8, 8.3, 0.5) is None
    assert said(row("A", air_voids=6.6), row("B", air_voids=7.6)) == []
    assert notes.apart(7.6, 7.1, 0.5) is None and notes.apart(7.61, 7.1, 0.5) == pytest.approx(0.51) and notes.apart(6.59, 7.1, 0.5) == pytest.approx(-0.51)
    assert notes.apart(None, 7.1, 0.5) is None and notes.apart(7.6, None, 0.5) is None


def test_the_wheels_of_one_file_are_named_once_and_missing_air_voids_are_not_far():
    wheels = [row("A", air_voids=6.0, wheel=w) for w in ("left", "right")]
    assert said(*wheels, row("B", air_voids=8.0), row("C", air_voids=None)) == ["Air voids are missing for C.", "The air voids of A (6%) and B (8%) are more than 0.5 percentage points from the group's average of 7%."]


def test_without_an_average_only_missing_air_voids_are_pointed_out():
    assert said(row("A", air_voids=4.0, estimated=True), row("B", air_voids=None), averaged=False) == [notes.NO_AVERAGE, "Air voids are missing for B."]
    assert said(row("A"), averaged=False) == [notes.NO_AVERAGE]


# ---- scatter ----

def test_scatter_above_the_limit_names_the_result():
    # 80, 100 and 120 average 100, with a standard deviation of 20: a COV of 20 %.
    rows = [row("A", 80.0), row("B", 100.0), row("C", 120.0)]
    assert said(*rows) == ["The scatter (COV) is above 15% for Peak Load (kN): 20.0%."]
    assert said(*rows, cov=20.0) == []                                             # exactly on the limit
    assert said(*rows, cov=19.99) == ["The scatter (COV) is above 19.99% for Peak Load (kN): 20.0%."]
    # Without the first, 100 and 120 average 110 with a standard deviation of 14.1421: 12.9 %. One result alone has no scatter.
    assert said({**rows[0], **LEFT_OUT}, rows[1], rows[2]) == [] and said(rows[0]) == []


def test_a_negative_result_scatters_too_and_every_wide_one_is_named():
    # Slopes of -1, -2 and -3 average -2 with a standard deviation of 1, so the COV is -50 %.
    rows = [{**row(n, x), "values": {"x": x, "slope": s}} for n, x, s in (("A", 80.0, -1.0), ("B", 100.0, -2.0), ("C", 120.0, -3.0))]
    assert notes.wide_scatter({"slope": groups.average(rows, "slope")}, 15) == ["slope"]
    assert said(*rows) == ["The scatter (COV) is above 15% for Peak Load (kN): 20.0%; Slope (kN/mm): 50.0%."]


def test_a_long_list_of_wide_scatters_is_cut_short():
    def note(n):
        columns = [{"key": f"c{i}", "label": f"C{i}"} for i in range(1, n + 1)]
        members = [{**row(name), "values": {c["key"]: x for c in columns}} for name, x in (("A", 80.0), ("B", 100.0), ("C", 120.0))]
        return notes.of_group(members, averaged=True, conditions_entered=True, ageing_known=True, columns=columns, statistics={c["key"]: groups.average(members, c["key"]) for c in columns},
                              average_air_voids_pct=7.0, cov_limit_pct=15, air_voids_limit_pct=0.5)
    assert note(6) == ["The scatter (COV) is above 15% for C1: 20.0%; C2: 20.0%; C3: 20.0%; C4: 20.0%; C5: 20.0%; C6: 20.0%."]
    assert note(8) == ["The scatter (COV) is above 15% for C1: 20.0%; C2: 20.0%; C3: 20.0%; C4: 20.0%; C5: 20.0%; and 3 more, marked in the table."]


def test_a_scatter_just_above_the_limit_never_reads_as_the_limit():
    assert notes._above(15.04, 15) == "15.04" and notes._above(15.06, 15) == "15.1" and notes._above(15.0000004, 15) == "15.0000004"
    assert notes.wide_scatter({"x": {"cov": 15.0000000000001}}, 15) == [] and notes.wide_scatter({"x": {"cov": None}}, 15) == []


# ---- a rut that is estimated below what was already measured ----

def wheel(rut, measured=3.72, estimated=True, last_pass=16996.0):
    return {"max_rut_mm": rut, "measured_rut_mm": measured, "estimated": estimated, "last_pass": last_pass}


@pytest.mark.parametrize("rut, estimated, below", [(3.71, True, True), (3.72, True, False), (3.73, True, False), (MAX_RUT, True, False), (3.71, False, False), (None, True, False)])
def test_only_an_estimate_below_the_measured_rut_is_too_low(rut, estimated, below):
    assert notes.below_measured(wheel(rut, estimated=estimated)) is below
    assert bool(notes.too_low({"left": wheel(rut, estimated=estimated)})) is below
    assert notes.below_measured({}) is False and notes.too_low({}) == ""


def test_the_warning_names_each_wheel_with_both_ruts():
    left = "The rut of the left wheel at 20,000 passes is estimated at 1.65 mm, but 3.72 mm was already measured by pass 16,996."
    assert notes.too_low({"left": wheel(1.65), "right": wheel(3.8)}) == left + " A rut cannot get shallower, so this estimate is too low."
    assert notes.too_low({"left": wheel(1.65), "right": wheel(2.49, 3.18)}) == (
        left + " The rut of the right wheel at 20,000 passes is estimated at 2.49 mm, but 3.18 mm was already measured by pass 16,996. A rut cannot get shallower, so these estimates are too low.")


def test_two_ruts_that_round_to_the_same_number_get_more_decimals():
    assert "estimated at 3.720 mm, but 3.721 mm was already measured" in notes.too_low({"left": wheel(3.72031, 3.72062)})
