"""F-3: when the Cold SCB peak load is reached more than once, time at peak is the last of them.

Version 2, ColdSCBfinder.m lines 7 to 14, splits the curve at the first peak but takes the time of
the last one. Version 3 took both at the first.
"""
import numpy as np
import pytest

from raatpack4.engine.equations import cold_scb, dct


@pytest.fixture
def curve():
    """A load curve that rises to 3.0 kN, and holds it for as many readings as asked."""
    def make(held, apart=False):
        top = [3.0, 2.9] * held if apart else [3.0] * held
        load = np.concatenate([np.linspace(0.1, 2.95, 30), top, 3.0 * np.linspace(0.97, 0.12, 60)])
        time = np.arange(len(load)) * 0.5
        return time, 0.01 * time, load, 0.0005 * time
    return make


def _run(c):
    return cold_scb.analyse(*c, thickness_mm=25.0, radius_mm=75.0, notch_mm=15.0)


def test_a_single_peak_is_unchanged(curve):
    assert _run(curve(1)).time_at_peak_s == 15.0


@pytest.mark.parametrize("held,apart,seconds", [(2, False, 15.5), (5, False, 17.0), (3, True, 17.0)])
def test_the_last_of_several_peaks_is_used(curve, held, apart, seconds):
    c = curve(held, apart)
    assert c[2][c[0] == seconds] == 3.0
    assert _run(c).time_at_peak_s == seconds


def test_the_curve_is_still_split_at_the_first_peak(curve):
    r = _run(curve(5))
    assert r.peak_index == 30 and r.stiffness_line_x[-1] == pytest.approx(0.01 * 15.0 + 1)


def test_dct_still_uses_the_first_peak(curve):
    """Version 2's DCTfinder.m takes the first on purpose: n1=n1(1,:)."""
    assert dct.analyse(*curve(5), thickness_mm=50.0, ligament_mm=83.0).time_at_peak_s == 15.0
