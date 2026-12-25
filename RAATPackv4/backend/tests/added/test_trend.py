"""The air void trend against lines worked out by hand and with numpy, and every reason not to show one (SPEC 5.6, C-7)."""
import numpy as np
import pytest

from raatpack4.added import trend
from raatpack4.engine.equations.hamburg import MAX_RUT


def rows(*points, **more):
    return [{"run": str(i), "wheel": "", "values": {"y": y}, "air_voids": x, "missing": [] if x is not None else [str(i)], "left_out": None, **more} for i, (x, y) in enumerate(points)]


def why(found):
    assert set(found) == {"why_not"}                       # no numbers beside a reason
    return found["why_not"]


# Air voids 5, 6, 7 and 8 with results 11, 9, 8 and 4. The averages are 6.5 and 8.
#   Va - m: -1.5, -0.5, 0.5, 1.5     their squares add up to 2.25 + 0.25 + 0.25 + 2.25 = 5
#   y  - m:  3,    1,   0,  -4       their squares add up to 9 + 1 + 0 + 16 = 26
#   products: -4.5, -0.5, 0, -6      which add up to -11
# So the slope is -11 / 5 = -2.2, the line starts at 8 + 2.2 * 6.5 = 22.3, and R2 is 121 / (5 * 26) = 0.930769.
BY_HAND = ((5, 11), (6, 9), (7, 8), (8, 4))


def test_a_line_worked_out_by_hand():
    found = trend.of_group(rows(*BY_HAND), "y")
    assert (found["slope"], found["intercept"], found["r2"]) == (pytest.approx(-2.2), pytest.approx(22.3), pytest.approx(121 / 130))
    assert (found["lowest"], found["highest"], found["samples"], found["without_air_voids"], found["why_not"]) == (5, 8, 4, 0, "")
    assert [(p["air_voids"], p["value"]) for p in found["points"]] == list(BY_HAND)


def test_the_example_published_for_excel():
    # Cameron, University of California, Davis, "Two-Variable Regression using Excel functions": SLOPE gives 0.4, INTERCEPT 0.8 and RSQ 0.8.
    assert trend.fit([1, 2, 3, 4, 5], [1, 2, 2, 2, 3]) == {"slope": pytest.approx(0.4), "intercept": pytest.approx(0.8), "r2": pytest.approx(0.8)}


def test_it_agrees_with_numpy_for_any_points():
    random = np.random.default_rng(4)
    for n in range(3, 40):
        x, y = random.uniform(2, 12, n), random.uniform(-1, 1, n) * 10.0 ** random.integers(-6, 7)
        found, (slope, intercept) = trend.fit(x.tolist(), y.tolist()), np.polyfit(x, y, 1)
        size = np.abs(y).max()
        assert found["slope"] == pytest.approx(slope, rel=1e-9, abs=1e-9 * size) and found["intercept"] == pytest.approx(intercept, rel=1e-9, abs=1e-9 * size)
        assert found["r2"] == pytest.approx(np.corrcoef(x, y)[0, 1] ** 2, rel=1e-9, abs=1e-12) and 0 <= found["r2"] <= 1 + 1e-12


def test_the_line_never_goes_past_the_tested_range():
    line = trend.of_group(rows((5.13, 11), (6, 9), (7, 8), (7.98, 4)), "y")
    x, y = line["line"]["x"], line["line"]["y"]
    assert x[0] == 5.13 and x[-1] == 7.98 and x == sorted(set(x)) and x[1:-1] == [round(v / 10, 1) for v in range(52, 80)]
    assert y == [pytest.approx(line["intercept"] + line["slope"] * v) for v in x]
    whole = trend.of_group(rows(*BY_HAND), "y")["line"]
    assert whole["x"] == [round(v / 10, 1) for v in range(50, 81)] and whole["y"][0] == pytest.approx(11.3) and whole["y"][-1] == pytest.approx(4.7)


@pytest.mark.parametrize("lowest, highest", [(0.0, 3.0), (6.1, 7.1), (6.9, 9.3), (11.7, 13.2), (3.05, 4.05)])
def test_the_line_can_be_read_at_every_tenth_inside_the_range_and_nowhere_else(lowest, highest):
    x = trend.of_group(rows((lowest, 1), ((lowest + highest) / 2, 3), (highest, 2)), "y")["line"]["x"]
    assert x == sorted({lowest, highest, *(v / 10 for v in range(200) if lowest < v / 10 < highest)})


# ---- when there is no line ----

def test_it_needs_three_samples_with_different_air_voids():
    assert why(trend.of_group(rows((5, 1), (8, 2)), "y")) == "A line needs at least 3 samples with different air voids, and here there are 2."
    assert why(trend.of_group(rows((5, 1), (8, 2), (5, 3), (8, 4)), "y")).endswith("here there are 2.")
    assert why(trend.of_group(rows((5, 1)), "y")).endswith("here there is 1.") and why(trend.of_group([], "y")).endswith("here there are none.")
    assert trend.of_group(rows((5, 1), (8, 2), (6, 3)), "y")["why_not"] == ""


def test_it_needs_a_wide_enough_range():
    assert why(trend.of_group(rows((6.6, 1), (7.0, 2), (7.5, 3)), "y")) == "A line needs air voids that are at least 1 percentage point apart, and here they only go from 6.6% to 7.5%."
    # Exactly 1 is enough, although computers store 4.1 - 3.1 as a hair less.
    assert 4.1 - 3.1 < 1 and trend.of_group(rows((3.1, 1), (3.6, 2), (4.1, 3)), "y")["why_not"] == ""


def test_max_rut_and_files_with_aged_and_unaged_samples_have_no_line():
    assert "Max rut" in why(trend.of_group(rows(*BY_HAND, (6, MAX_RUT)), "y"))
    assert trend.of_group([*rows(*BY_HAND), *rows((6, MAX_RUT), left_out={"reason": "x"})], "y")["why_not"] == ""
    assert "aged and unaged" in why(trend.of_group(rows(*BY_HAND), "y", averaged=False))


def test_only_results_that_count_and_have_air_voids_are_used():
    clean = trend.of_group(rows(*BY_HAND), "y")
    out, blank = rows((2, 100), left_out={"reason": "x"}), rows((9, None))
    assert trend.of_group([*rows(*BY_HAND), *out, *blank], "y") == clean
    unknown, half = rows((None, 50)), rows((9, 50), missing=["HAM · 2"])             # the air voids of one of its samples are missing, so their average is not known
    assert trend.of_group([*rows(*BY_HAND), *unknown, *half], "y") == {**clean, "without_air_voids": 2}


# ---- special cases ----

def test_every_wheel_is_one_point_at_the_air_voids_of_its_file():
    wheels = [r for i, (x, left, right) in enumerate(((5, 10, 12), (6, 8, 10), (8, 4, 4))) for r in ({**row, "run": str(i), "wheel": w} for row, w in zip(rows((x, left), (x, right)), ("left", "right")))]
    found = trend.of_group(wheels, "y")
    slope, intercept = np.polyfit([5, 5, 6, 6, 8, 8], [10, 12, 8, 10, 4, 4], 1)
    assert found["samples"] == 3 and len(found["points"]) == 6 and (found["slope"], found["intercept"]) == (pytest.approx(slope), pytest.approx(intercept))


def test_results_that_are_all_the_same_have_a_flat_line_and_no_r2():
    found = trend.of_group(rows((5, 0.1), (6, 0.1), (8, 0.1)), "y")
    assert found["slope"] == pytest.approx(0, abs=1e-15) and found["intercept"] == pytest.approx(0.1) and found["r2"] is None


def test_the_rows_are_left_as_they_were():
    before = rows(*BY_HAND)
    trend.of_group(before, "y")
    assert before == rows(*BY_HAND)
