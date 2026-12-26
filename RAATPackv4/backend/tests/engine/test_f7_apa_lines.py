"""F-7: each APA wheel is drawn against its own cycles, and a wheel that is not there is not drawn.

Version 2 plots cyclesL against left, reading for reading (APAGUI.m line 1492). Version 3's screen
dropped the first rut but not the first cycle, so every point was one pass early.
"""
from types import SimpleNamespace

import numpy as np
import pytest

from raatpack.config import samples
from raatpack4.engine import charts, run

FILES = range(len(samples.get("apa").specimens()))


def _wheels(r):
    return {s["name"].split()[0].lower(): s for s in charts.test_chart(r, "x")["series"][1:]}


@pytest.mark.parametrize("index", FILES)
def test_every_reading_is_drawn_at_its_own_pass(sample, index):
    r = run.run_file(**sample("apa", index))
    for name, line in _wheels(r).items():
        assert line["x"] == list(getattr(r.data, f"cycles_{name}"))
        assert line["y"] == list(getattr(r.data, name))


@pytest.mark.parametrize("index", FILES)
def test_each_line_ends_at_the_reported_rut(sample, index):
    r = run.run_file(**sample("apa", index))
    values = run.result_values(r)
    drawn = _wheels(r)
    assert set(drawn) == {w for w in ("left", "center", "right") if values[f"{w}_rut_mm"] is not None}
    assert len(drawn) == 2
    for name, line in drawn.items():
        assert line["y"][-1] == values[f"{name}_rut_mm"]


def test_a_file_without_a_starting_row_is_still_drawn_in_step():
    """The reader adds a zero to the ruts. If the file has no reading at pass 0, it has no cycle."""
    wheel = dict(cycles_left=np.array([1.0, 2.0, 3.0]), left=np.array([0.0, 0.1, 0.2, 0.3]))
    none = dict(cycles_center=np.array([0.0]), center=np.array([0.0]), cycles_right=np.array([]), right=np.array([0.0]))
    data = SimpleNamespace(cycles_avg=np.array([1.0, 2.0, 3.0]), avg=np.array([0.1, 0.2, 0.3]), **wheel, **none)
    series = charts.test_chart(run.Run("apa", data), "x")["series"]
    assert [s["name"] for s in series] == ["x", "Left wheel"]
    assert (series[1]["x"], series[1]["y"]) == ([1.0, 2.0, 3.0], [0.1, 0.2, 0.3])
