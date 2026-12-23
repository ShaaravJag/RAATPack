"""F-1: a Hamburg rut outside 0 to 20 mm reads "Max rut", as in version 2 (with D-1, D-2 and D-9).

Version 2, HAMfinder.m lines 514 to 521:

    if 0<Max_Rut_left && Max_Rut_left<20      else  Max_Rut_left='Max rut';
    if 0<Max_Rut_right && Max_Rut_left<20     else  Max_Rut_right='Max rut';

The second line checks the left wheel, not the right one (D-1).
"""
import dataclasses

import numpy as np
import pytest

from raatpack4.engine import charts, run
from raatpack4.engine.equations import hamburg

CYCLES = np.arange(0.0, 20000.0, 2.0)               # ends at 19,998, as a complete test does


@pytest.fixture(scope="module")
def wheel():
    """wheel(5.0) -> a wheel whose rut at 20,000 passes was calculated as 5.0 mm."""
    base = hamburg.analyse_wheel(CYCLES, 0.03 * np.sqrt(CYCLES))
    return lambda rut: dataclasses.replace(base, max_rut_mm=rut, calculated_rut_mm=rut, notes=[])


@pytest.mark.parametrize("left,right,left_reads,right_reads,average", [
    (4.0, 6.0, 4.0, 6.0, 5.0),
    (4.0, 34.5, 4.0, 34.5, 19.25),                              # D-1: the right wheel is not caught
    (4.0, -1.0, 4.0, "Max rut", "Max rut"),                     # D-9
    (34.5, 6.0, "Max rut", "Max rut", "Max rut"),               # D-1: a good right wheel is lost
    (-1.0, 6.0, "Max rut", "Max rut", "Max rut"),
    (34.5, 34.5, "Max rut", "Max rut", "Max rut"),
    (20.0, 6.0, "Max rut", "Max rut", "Max rut"),               # 0 and 20 themselves are outside
    (0.0, 6.0, "Max rut", "Max rut", "Max rut"),
    (19.999, 0.001, 19.999, 0.001, 10.0),
])
def test_the_wording_follows_version_2(wheel, left, right, left_reads, right_reads, average):
    r = hamburg.combine(wheel(left), wheel(right))
    assert (r.left.max_rut_mm, r.right.max_rut_mm) == (left_reads, right_reads)
    assert r.avg_max_rut_mm == (average if isinstance(average, str) else pytest.approx(average))
    assert (r.left.calculated_rut_mm, r.right.calculated_rut_mm) == (left, right), "the number is kept beside it"


def test_both_cases_of_d1_are_explained(wheel):
    over = hamburg.combine(wheel(4.0), wheel(34.5))
    assert not over.left.notes and "over 20 mm" in over.right.notes[0]
    lost = hamburg.combine(wheel(34.5), wheel(6.0))
    assert "left wheel" in lost.right.notes[0] and "6.00 mm" in lost.right.notes[0]
    assert "34.50 mm" in lost.left.notes[0]
    assert not hamburg.combine(wheel(4.0), wheel(6.0)).right.notes


# --- D-2: results estimated past the end of the test --------------------------------------------

def _stopped_at(passes, **picks):
    c = CYCLES[CYCLES <= passes]
    return hamburg.analyse_wheel(c, 0.03 * np.sqrt(c), **picks)


def test_a_test_that_stopped_early_is_marked_with_what_was_measured():
    w = _stopped_at(14000)
    assert w.estimated is True and w.last_pass == 14000.0
    assert w.measured_rut_mm == pytest.approx(0.03 * np.sqrt(14000))
    assert any("Estimated beyond the test" in n and "14,000" in n and "3.55 mm" in n for n in w.notes)


def test_a_complete_test_is_not_marked():
    """Version 2 drops the last two readings (D-3), so a complete test ends at 19,998."""
    w = _stopped_at(19998)
    assert w.last_pass == 19998.0 and w.estimated is False and w.notes == []
    assert _stopped_at(19990).estimated is True


def test_a_rut_from_hand_picked_slopes_is_measured_not_estimated():
    w = _stopped_at(14000, strip_pick=11000.0, creep_pick=4000.0)
    assert w.max_rut_mm == w.measured_rut_mm and w.estimated is False


def test_the_sample_files_are_complete_tests(sample):
    for i in (0, 1):
        r = run.run_file(**sample("hamburg", i))
        assert not r.result.left.estimated and not r.result.right.estimated
        assert charts.test_chart(r, "x")["extrapolated_from"] is None


# --- what the screens and reports are given -----------------------------------------------------

def _early(sample, passes):
    r = run.run_file(**sample("hamburg", 1))
    for side in ("left", "right"):
        keep = getattr(r.data, f"cycles_{side}") <= passes
        for name in (f"cycles_{side}", side):
            setattr(r.data, name, getattr(r.data, name)[keep])
    return run.calculate(r)


def test_the_reported_values_carry_the_words_and_the_numbers(sample):
    r = _early(sample, 14000)
    v = run.result_values(r)
    assert v["left"]["max_rut_mm"] == v["right"]["max_rut_mm"] == v["average"]["max_rut_mm"] == "Max rut"
    assert v["left"]["calculated_rut_mm"] == pytest.approx(-12.55, abs=0.01)
    assert v["right"]["calculated_rut_mm"] == pytest.approx(54.64, abs=0.01)
    assert v["left"]["last_pass"] == 14000.0 and 0 < v["left"]["measured_rut_mm"] < 20
    assert v["left"]["estimated"] is True and v["left"]["notes"]
    assert charts.test_chart(r, "x")["extrapolated_from"] == 14000.0


def test_statistics_never_average_only_the_better_wheels(sample):
    r = _early(sample, 14000).result
    assert run.wheel_statistics("hamburg", r)["max_rut_mm"] == ("Max rut", None, None)
    assert run.wheel_statistics("hamburg", r)["creep_slope"][0] is not None
    assert run.column_statistics([3.0, "Max rut", 5.0]) == ("Max rut", None, None)
    assert run.column_statistics([3.0, None, 5.0])[0] == 4.0
