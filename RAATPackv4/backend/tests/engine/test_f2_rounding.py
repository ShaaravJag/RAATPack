"""F-2: Dynamic Modulus target temperatures are rounded as MATLAB rounds them.

Version 2: round(T*9/5+32), and MATLAB rounds halves away from zero. Python's round() goes to the
nearest even number, so a target of 12.5 °C (54.5 °F) came out as 54 instead of 55.
"""
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.engine import run_dm
from raatpack4.engine.io import ampt

SET = v3_samples.get("dynamic_modulus")


@pytest.fixture(scope="module")
def summary():
    return ampt.read_ampt_summary(SET.file_path(SET.specimens()[0]))


@pytest.mark.parametrize("celsius,fahrenheit", [
    (2.5, 37.0), (12.5, 55.0), (22.5, 73.0), (-17.5, 1.0),     # exact halves, which version 3 rounded down
    (7.5, 46.0), (17.5, 64.0),                                 # exact halves that were already right
    (4.0, 39.0), (20.0, 68.0), (45.0, 113.0), (21.1, 70.0), (-20.0, -4.0),
])
def test_target_temperature_in_fahrenheit(summary, celsius, fahrenheit):
    table = run_dm.average_table([[run_dm.AmptFile(summary, celsius)]])
    assert set(table.target_temp_f) == {fahrenheit}


def test_a_missing_file_with_its_temperature_typed_is_rounded_the_same_way(summary):
    """The same temperature is used twice in the calculation: for the file, and for its gap."""
    whole = run_dm.AmptFile(summary, 12.5)
    table = run_dm.average_table([[whole, run_dm.AmptFile(summary, 20.0)],
                                  [run_dm.AmptFile(None, 12.5), run_dm.AmptFile(summary, 20.0)]])
    assert set(table.target_temp_f) == {55.0, 68.0}
