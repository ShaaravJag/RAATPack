"""F-8: with one replicate at a temperature, the spread is left blank.

Version 2 prints 0, because MATLAB gives a single value a standard deviation of 0. The user decided
on 2026-12-23 to keep version 3's blank, since 0 reads as perfect agreement.
"""
import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.engine import run_dm
from raatpack4.engine.io import ampt

SET = v3_samples.get("dynamic_modulus")
SPREAD = ("stdev_E", "cov_E", "stdev_phase", "cov_phase")


@pytest.fixture(scope="module")
def table():
    """Three replicates at 4 and 20 °C, and only the first at 45 °C."""
    files = [run_dm.AmptFile(ampt.read_ampt_summary(SET.file_path(f)), (4.0, 20.0, 45.0)[i % 3], f.name)
             for i, f in enumerate(SET.specimens())]
    return run_dm.average_table([files[0:3], [*files[3:5], None], [*files[6:8], None]])


def test_the_spread_is_blank_for_one_replicate_only(table):
    alone = np.asarray(table.target_temp_f) == 113.0
    assert alone.any() and not alone.all()
    for name in SPREAD:
        values = np.asarray(getattr(table, name))
        assert np.isnan(values[alone]).all(), name
        assert (values[~alone] > 0).all(), name


def test_its_modulus_is_still_reported(table):
    alone = np.asarray(table.target_temp_f) == 113.0
    assert (np.asarray(table.E_psi)[alone] > 0).all()
