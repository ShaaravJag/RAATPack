"""Every line, marker and shaded area on a chart comes from one place (SPEC C-1a).

Whether they equal version 3's is proved in test_matches_v3.py.
"""
import numpy as np
import pytest

from raatpack4.engine import charts, run
from test_run_dm import ready  # noqa: F401  (the Dynamic Modulus sample inputs)
from raatpack4.engine import run_dm

EXPECTED = {
    "ideal_ct": {"85–65 % slope window", "Slope S", "L (75 % of peak)", "Peak"},
    "scb": {"Post-peak 6th-order fit", "Tangent at inflection", "Inflection point"},
    "cold_scb": {"Pre-peak stiffness", "Extrapolated tail", "Tail fit start (60 %)", "Peak"},
    "dct": {"Peak"}, "htidt": {"Peak"}, "bond": {"Peak"}, "apa": set(),
    "hamburg": {f"{side} {what}" for side in ("Left", "Right")
                for what in ("creep slope", "stripping slope", "SIP")},
    "beam": {"AASHTO exponential fit"},
}


@pytest.mark.parametrize("test", sorted(EXPECTED))
def test_each_test_draws_its_lines(test, sample):
    r = run.run_file(**sample(test, 1 if test == "cold_scb" else 0))
    chart = charts.test_chart(r, "12")
    assert chart["series"]
    assert all(len(s["x"]) == len(s["y"]) for s in chart["series"])
    names = {o["name"] for o in chart["overlays"]}
    assert EXPECTED[test] <= names, f"missing: {EXPECTED[test] - names}"


def test_a_failed_cold_scb_tail_is_not_drawn(sample):
    chart = charts.test_chart(run.run_file(**sample("cold_scb", 0)), "1")
    assert "Extrapolated tail" not in {o["name"] for o in chart["overlays"]}
    assert "shade_tail" not in chart


def test_the_drawn_peak_is_the_reported_peak(sample):
    r = run.run_file(**sample("ideal_ct"))
    peak = next(o for o in charts.test_chart(r, "1")["overlays"] if o["name"] == "Peak")
    assert peak["y"] == [r.result.peak_load_kN]


def test_a_chart_can_be_drawn_before_there_is_a_result(sample):
    args = sample("ideal_ct")
    args["inputs"] = {}
    r = run.run_file(**args)
    assert r.result is None
    chart = charts.test_chart(r, "1")
    assert len(chart["series"][0]["x"]) > 0 and chart["overlays"] == []


def test_an_early_stopped_hamburg_test_is_marked(sample):
    r = run.run_file(**sample("hamburg"))
    full = charts.test_chart(r, "1")["extrapolated_from"]
    keep = r.data.cycles_left <= 14000
    r.data.cycles_left, r.data.left = r.data.cycles_left[keep], r.data.left[keep]
    keep = r.data.cycles_right <= 14000
    r.data.cycles_right, r.data.right = r.data.cycles_right[keep], r.data.right[keep]
    chart = charts.test_chart(run.calculate(r), "1")
    assert chart["extrapolated_from"] == 14000 and chart["x_max"] == 20000
    assert full is None, "the sample file is a complete test (D-2)"


def test_black_space_fit_passes_through_its_own_polynomial(ready):  # noqa: F811
    average, *samples = charts.black_space(ready.table)
    assert len(samples) == 3
    a, b, c = average["poly"]
    x = np.array(average["fit"]["x"])
    assert average["fit"]["x"] == sorted(average["fit"]["x"])
    assert np.allclose(average["fit"]["y"], a * x ** 2 + b * x + c)
    assert 0 < average["rsq"] <= 1


def test_master_curve_chart_has_points_and_a_fit(ready):  # noqa: F811
    curves, _ = run_dm.master_curves(ready, ["ea"])
    chart = charts.master_curve_chart(curves["ea"])
    assert [s["name"] for s in chart["series"]] == ["Measured E*", "Predicted E*"]
    assert [s["name"] for s in chart["secondary"]["series"]] == ["Phase angle", "5th-order fit"]
