"""Averages over several samples, worked out by hand (SPEC S-1, S-5, S-6, S-8 and C-6)."""
from math import sqrt

import pytest

from raatpack4.added import groups


def row(value, run="a", tested="25 °C", air_voids=7.0, left_out=None):
    return {"tested": tested, "run": run, "values": {"x": value}, "air_voids": air_voids, "left_out": left_out}


def test_average_standard_deviation_and_cov():
    # 90, 100 and 125: the sum is 315, so the average is 105. The differences are -15, -5 and 20, whose squares add up to 225 + 25 + 400 = 650.
    # The standard deviation is the square root of 650 / 2 = 325, which is 18.0278, and the COV is 100 * 18.0278 / 105 = 17.1693 %.
    found = groups.average([row(90, "a"), row(100, "b"), row(125, "c")], "x")
    assert found["average"] == 105 and found["n"] == 3
    assert found["sd"] == pytest.approx(18.0278, abs=5e-5) and found["cov"] == pytest.approx(17.1693, abs=5e-5)


def test_every_wheel_counts_once_however_many_its_file_has():
    # One file has two wheels, 2 and 4. The other has three, 3, 6 and 9. Over all five: 24 / 5 = 4.8. The average of the files' averages, 3 and 6, would be 4.5.
    # The differences are -2.8, -0.8, -1.8, 1.2 and 4.2, whose squares add up to 7.84 + 0.64 + 3.24 + 1.44 + 17.64 = 30.8.
    rows = [row(2, "a"), row(4, "a"), row(3, "b"), row(6, "b"), row(9, "b")]
    found = groups.average(rows, "x")
    assert found["average"] == pytest.approx(4.8) and found["n"] == 5
    assert found["sd"] == pytest.approx(sqrt(30.8 / 4)) and found["cov"] == pytest.approx(100 * sqrt(7.7) / 4.8)


def test_air_voids_count_once_for_each_file():
    rows = [row(2, "a", air_voids=6.0), row(4, "a", air_voids=6.0), row(3, "b", air_voids=7.5)]
    assert groups.average_air_voids(rows) == {"average": 6.75, "sd": pytest.approx(1.06066, abs=5e-6), "cov": pytest.approx(15.7135, abs=5e-5), "n": 2}
    # A file is only gone from the air voids when none of its wheels count.
    rows[0]["left_out"] = {"reason": "x"}
    assert groups.average_air_voids(rows)["average"] == 6.75
    rows[1]["left_out"] = {"reason": "x"}
    assert groups.average_air_voids(rows) == {"average": 7.5, "sd": None, "cov": None, "n": 1}


def test_results_tested_differently_are_never_averaged_together():
    rows = [row(1, "a", "25 °C"), row(2, "b", "44 °C"), row(3, "c", "25 °C"), row(4, "d", "25 °C, aged")]
    assert [[r["values"]["x"] for r in g] for g in groups.together(rows)] == [[1, 3], [2], [4]]


def test_a_result_that_is_left_out_does_not_count():
    rows = [row(90, "a"), row(100, "b"), row(500, "c", left_out={"reason": "The sample broke"})]
    assert groups.average(rows, "x") == {"average": 95, "sd": pytest.approx(sqrt(50)), "cov": pytest.approx(100 * sqrt(50) / 95), "n": 2}


def test_one_max_rut_makes_the_average_max_rut():
    assert groups.average([row(4.0), row("Max rut"), row(5.0)], "x") == {"average": "Max rut", "sd": None, "cov": None, "n": 3}
    assert groups.average([row(4.0), row("Max rut", left_out={"reason": "x"}), row(5.0)], "x")["average"] == 4.5


def test_blanks_and_small_groups():
    assert groups.average([row(4.0), row(None), row(6.0)], "x")["average"] == 5 and groups.average([row(4.0), row(None), row(6.0)], "x")["n"] == 2
    assert groups.average([row(4.0)], "x") == {"average": 4.0, "sd": None, "cov": None, "n": 1}
    assert groups.average([row(None)], "x") == groups.average([], "x") == {"average": None, "sd": None, "cov": None, "n": 0}
