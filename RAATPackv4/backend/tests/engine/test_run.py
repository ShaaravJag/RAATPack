"""One function runs any of the nine single-file tests (SPEC C-1a).

Whether the numbers equal version 3's is proved in test_matches_v3.py. These tests cover how the
function behaves.
"""
import subprocess
import sys

import numpy as np
import pytest

from raatpack4.engine import run
from raatpack4.engine.io import readers
from raatpack4.engine.numerics.matlab import excel_stats

NINE = ["ideal_ct", "scb", "cold_scb", "dct", "htidt", "bond", "apa", "hamburg", "beam"]


@pytest.mark.parametrize("test", NINE)
def test_a_machine_file_gives_a_full_result(test, sample):
    r = run.run_file(**sample(test))
    assert r.error is None
    assert r.result is not None
    assert run.result_values(r)


def test_the_engine_needs_no_server_code():
    code = ("import sys, raatpack4.engine.run; "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('fastapi', 'starlette', 'raatpack')]; "
            "sys.exit(str(bad) if bad else 0)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_a_missing_dimension_is_named_as_the_form_names_it(sample):
    args = sample("ideal_ct")
    args["inputs"] = {"thickness_mm": None, "diameter_mm": ""}
    r = run.run_file(**args)
    assert r.result is None
    assert "Thickness (mm)" in r.error and "Diameter (mm)" in r.error
    assert "thickness_mm" not in r.error and not r.error.startswith("ValueError")


def test_an_excel_lock_file_is_refused(tmp_path, sample):
    lock = tmp_path / "~$Book1.xlsx"
    lock.write_bytes(b"not a workbook")
    with pytest.raises(readers.NotADataFile, match="lock file"):
        run.read_file("ideal_ct", lock, sample("ideal_ct")["template"])


def test_an_unreadable_file_gives_a_message_not_a_crash(tmp_path, sample):
    broken = tmp_path / "broken.xlsx"
    broken.write_bytes(b"not a workbook")
    args = sample("ideal_ct")
    args["path"] = broken
    r = run.run_file(**args)
    assert r.result is None and "Excel workbook" in r.error


def test_trimming_changes_the_curve_and_the_result(sample):
    args = sample("scb")
    whole = run.run_file(**args)
    x, _ = run.main_curve(whole)
    trimmed = run.run_file(**args, trim_x=float(x[50]))
    tx, ty = run.main_curve(trimmed)
    assert tx[0] == x[50] and len(tx) == len(ty) == len(x) - 50
    assert trimmed.result.Gf_J_per_m2 != whole.result.Gf_J_per_m2


def test_trimming_only_applies_to_tests_that_allow_it(sample):
    args = sample("ideal_ct")
    whole = run.run_file(**args)
    x, _ = run.main_curve(whole)
    assert len(run.main_curve(run.run_file(**args, trim_x=float(x[50])))[0]) == len(x)


def test_a_manual_scb_pick_is_used(sample):
    args = sample("scb")
    auto = run.run_file(**args).result.inflection_x
    r = run.run_file(**args, picks={"inflection": auto + 0.1})
    x, _ = run.main_curve(r)
    assert r.result.picked
    assert r.result.auto_candidates.tolist() == [auto + 0.1], "the slope is taken at the exact pick"
    nearest = x[np.argmin(np.abs(x - (auto + 0.1)))]
    assert r.result.inflection_x == nearest, "the marker is drawn at the nearest measured point"


def test_manual_hamburg_picks_apply_to_their_own_wheel(sample):
    r = run.run_file(**sample("hamburg"), picks={"strip_left": 15000.0, "creep_left": 5000.0,
                                                 "strip_right": None})
    assert r.result.left.manual and not r.result.right.manual


def test_cold_scb_tail_is_only_counted_when_it_was_fitted(sample):
    failed, fitted = (run.run_file(**sample("cold_scb", i)).result for i in (0, 1))
    assert not failed.tail_success and fitted.tail_success
    assert run.cold_scb_fracture_energy(failed, include_tail=True) == failed.Gf_without_tail
    assert run.cold_scb_fracture_energy(fitted, include_tail=True) == fitted.Gf_with_tail
    assert run.cold_scb_fracture_energy(fitted, include_tail=False) == fitted.Gf_without_tail


def test_statistics_are_excels(sample):
    apa = run.run_file(**sample("apa")).result
    wheels = [apa.left_rut_mm, apa.center_rut_mm, apa.right_rut_mm]
    assert wheels[2] is None, "this sample has no right wheel"
    assert run.wheel_statistics("apa", apa)["rut_mm"] == excel_stats(wheels)
    ham = run.run_file(**sample("hamburg")).result
    mean, std, _ = run.wheel_statistics("hamburg", ham)["max_rut_mm"]
    assert mean == pytest.approx((ham.left.max_rut_mm + ham.right.max_rut_mm) / 2, rel=1e-15)
    assert std == pytest.approx(np.std([ham.left.max_rut_mm, ham.right.max_rut_mm], ddof=1))
