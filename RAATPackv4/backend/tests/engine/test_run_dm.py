"""Dynamic Modulus runs from one function, with no server code (SPEC C-1a).

Whether the numbers equal version 3's is proved in test_matches_v3.py.
"""
import subprocess
import sys

import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.engine import run_dm
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt

SET = v3_samples.get("dynamic_modulus")
HIRSCH_FILE = next(SET.file_path(f) for f in SET.files if f.role == v3_samples.HIRSCH_INPUT)
GRADATION = dict(Gb=1.03, passing200=5.0, retained34=5.0, retained38=25.0, retained4=45.0)


@pytest.fixture(scope="module")
def ready():
    """Everything the six methods need, from the sample files."""
    replicates = {}
    for f in SET.specimens():
        name = f.name.rsplit("/", 1)[-1]
        replicates.setdefault(f.specimen_id, []).append(
            run_dm.AmptFile(ampt.read_ampt_summary(SET.file_path(f)), None, name))
    table = run_dm.average_table(list(replicates.values()))
    volumetrics = dm.emax_hirsch(*(SET.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")))
    binder = run_dm.binder_properties("pg", grade="PG 64-22")
    return run_dm.DMInputs(table=table, volumetrics=volumetrics, binder=binder,
                           witczak=run_dm.witczak(table, volumetrics, binder, GRADATION, "target"),
                           hirsch=run_dm.hirsch(HIRSCH_FILE, volumetrics))


def test_all_six_methods_run(ready):
    curves, errors = run_dm.master_curves(ready, list(dm.CURVE_NAMES), ref_temp_c=20.0)
    assert errors == {}
    assert set(curves) == {"ea", "vts", "free", "witczak", "hirsch_ea", "hirsch_vts"}


def test_the_engine_needs_no_server_code():
    code = ("import sys, raatpack4.engine.run_dm; "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('fastapi', 'starlette', 'raatpack')]; "
            "sys.exit(str(bad) if bad else 0)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_rad_per_second_is_converted_to_hz(ready):
    hz = run_dm.hirsch(HIRSCH_FILE, ready.volumetrics)
    rad = run_dm.hirsch(HIRSCH_FILE, ready.volumetrics, rad_per_s=True)
    assert np.array_equal(rad.frequency, hz.frequency / (2 * np.pi))
    assert np.array_equal(rad.E_psi, hz.E_psi), "the conversion only affects the frequency"


def test_target_temperature_comes_from_the_file_name_unless_entered():
    f = SET.specimens()[0]
    name = f.name.rsplit("/", 1)[-1]
    summary = ampt.read_ampt_summary(SET.file_path(f))
    guessed = run_dm.average_table([[run_dm.AmptFile(summary, None, name)]])
    entered = run_dm.average_table([[run_dm.AmptFile(summary, 10.0, name)]])
    assert set(guessed.target_temp_f) == {39.0} and set(entered.target_temp_f) == {50.0}


def test_an_empty_replicate_does_not_shift_the_temperatures():
    """Version 3 drops the empty replicate but not its temperatures, so the next replicate is
    averaged at the wrong ones. Version 2 keeps each file with its own temperature (F-6)."""
    files = [run_dm.AmptFile(ampt.read_ampt_summary(SET.file_path(f)), None, f.name.rsplit("/", 1)[-1])
             for f in SET.specimens()[:6]]
    first, second = files[:3], files[3:]
    together = run_dm.average_table([first, second])
    for layout in ([first, [None] * 3, second], [[None] * 3, first, second]):
        table = run_dm.average_table(layout)
        assert np.array_equal(table.target_temp_f, together.target_temp_f)
        assert np.array_equal(table.E_psi, together.E_psi)


def test_a_file_with_no_known_temperature_is_refused():
    summary = ampt.read_ampt_summary(SET.file_path(SET.specimens()[0]))
    with pytest.raises(ValueError, match="target temperature for mystery.csv"):
        run_dm.average_table([[run_dm.AmptFile(summary, None, "mystery.csv")]])


def test_a_method_missing_its_inputs_says_so_and_the_others_still_run(ready):
    bare = run_dm.DMInputs(table=ready.table, volumetrics=ready.volumetrics)
    curves, errors = run_dm.master_curves(bare, ["ea", "vts", "witczak", "hirsch_ea"], ref_temp_c=20.0)
    assert list(curves) == ["ea"]
    assert "binder" in errors["vts"] and "Witczak" in errors["witczak"] and "Hirsch" in errors["hirsch_ea"]


@pytest.mark.parametrize("method,entries", [
    ("dsr", dict(rows=[[52, 4000, 80], [58, 1900, 83], [64, 900, 85]])),
    ("penetration", dict(rows=[[59, 25], [77, 70], [86, 120]])),
    ("rotational", dict(rows=[[250, 1200], [275, 500], [300, 250]])),
    ("pg", dict(grade="PG 64-22")),
    ("manual", dict(A=10.98, VTS=-3.68)),
])
def test_every_way_of_entering_the_binder(method, entries):
    b = run_dm.binder_properties(method, **entries)
    assert b.A > 0 > b.VTS


def test_the_report_table_is_in_order_of_frequency(ready):
    curves, _ = run_dm.master_curves(ready, ["ea", "vts"], ref_temp_c=20.0)
    for mc in curves.values():
        rows = run_dm.report_rows(mc, ready.table.stdev_E)
        measured = [r["frequency"] for r in rows if "frequency" in r]
        predicted = [r["red"] for r in rows if "red" in r]
        assert measured == sorted(measured) and len(measured) == len(mc.E_measured)
        assert predicted == sorted(predicted) and len(predicted) == 18
