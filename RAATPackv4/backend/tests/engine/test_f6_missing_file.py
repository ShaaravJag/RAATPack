"""F-6: a missing Dynamic Modulus file with a blank temperature is ignored, as in version 2.

Version 3 read the blank as 0 °C, which is 32 °F, and averaged it in. In version 2 a blank box
becomes NaN, and nanmean leaves it out.
"""
import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.engine import run_dm
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt

SET = v3_samples.get("dynamic_modulus")
TEMPS = (4.0, 20.0, 45.0)


@pytest.fixture(scope="module")
def replicates():
    files = [run_dm.AmptFile(ampt.read_ampt_summary(SET.file_path(f)), TEMPS[i % 3], f.name)
             for i, f in enumerate(SET.specimens())]
    return [files[0:3], files[3:6], files[6:9]]


def _without(replicates, replicate, slot, gap):
    out = [list(r) for r in replicates]
    out[replicate][slot] = gap
    return out


def _curve(table):
    v = dm.emax_hirsch(*(SET.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")))
    curves, errors = run_dm.master_curves(run_dm.DMInputs(table, v), ["ea"], ref_temp_c=20.0)
    assert not errors
    return curves["ea"]


@pytest.mark.parametrize("replicate", [0, 1, 2])
@pytest.mark.parametrize("slot", [0, 1, 2])
def test_a_blank_gives_the_same_table_as_typing_the_temperature(replicates, replicate, slot):
    typed = run_dm.average_table(_without(replicates, replicate, slot, run_dm.AmptFile(None, TEMPS[slot])))
    for gap in (None, run_dm.AmptFile(None, None)):
        blank = run_dm.average_table(_without(replicates, replicate, slot, gap))
        assert sorted(set(blank.target_temp_f)) == [39.0, 68.0, 113.0]
        for name in ("target_temp_f", "chamber_temp_f", "frequency", "E_psi", "phase", "logE", "stdev_E"):
            assert np.array_equal(getattr(blank, name), getattr(typed, name), equal_nan=True), name


def test_the_master_curve_no_longer_moves(replicates):
    """The example in the decision log: 776,006 psi with the temperature typed, 307,208 psi blank."""
    typed = _curve(run_dm.average_table(_without(replicates[:2], 1, 2, run_dm.AmptFile(None, 45.0))))
    blank = _curve(run_dm.average_table(_without(replicates[:2], 1, 2, None)))
    at_1_hz = int(np.argmin(np.abs(np.log10(blank.grid_x))))
    assert blank.grid_y[at_1_hz] == typed.grid_y[at_1_hz]
    assert blank.grid_y[at_1_hz] == pytest.approx(776006, rel=0.02)


def test_a_temperature_no_replicate_has_is_left_out(replicates):
    table = run_dm.average_table([[*r[:2], None] for r in replicates])
    assert sorted(set(table.target_temp_f)) == [39.0, 68.0]


def test_zero_degrees_is_a_real_temperature(replicates):
    summary = replicates[0][0].summary
    table = run_dm.average_table([[run_dm.AmptFile(summary, 0.0)], [run_dm.AmptFile(summary, 0.0)]])
    assert set(table.target_temp_f) == {32.0}
