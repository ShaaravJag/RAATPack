"""Version 3's tests for unusual files and curves, carried over (SPEC C-3).

They cover what the headline numbers do not show: a tail that cannot be fitted, a wheel that is not
there, slopes that cannot be found, and files that cannot be read.
"""
import math
import zipfile

import numpy as np
import pytest

from raatpack.config import samples
from raatpack4.engine import run
from raatpack4.engine.equations import cold_scb, hamburg
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt, ipc, readers
from raatpack4.engine.io.templates import (KIND_XY, ChannelTransform, Template, parse_template_workbook,
                                           write_template_workbook)

EXPECTED = [(s.module, i, f) for s in samples.SAMPLE_SETS for i, f in enumerate(s.specimens()) if f.expect]


@pytest.mark.parametrize("test,index,f", EXPECTED, ids=[f"{t}-{f.name}" for t, _, f in EXPECTED])
def test_known_behaviour_of_each_sample_file(test, index, f, sample):
    """A change in either direction fails, so a file that quietly starts working is noticed too."""
    got = run.result_values(run.run_file(**sample(test, index)))
    for key, want in f.expect.items():
        if key == "wheels":
            have = "+".join(w for w in ("left", "center", "right") if got[f"{w}_rut_mm"] is not None)
        elif key in ("left_sip", "right_sip"):
            have = got[key[:-4]]["sip_cycles"] is not None
        else:
            have = got[key]
        assert have == want, key


# --- Cold SCB -----------------------------------------------------------------------------------

def test_cold_scb_tail_exponent_is_capped_not_fixed(sample):
    """Fixing it at -2 instead would move fracture energy by 3 to 10 % (D-4)."""
    assert cold_scb.TAIL_EXPONENT == -2.0
    r = run.run_file(**sample("cold_scb", 3)).result
    assert r.tail_success and r.tail_B < -2.5


def test_cold_scb_still_reports_when_the_tail_fails(sample):
    r = run.run_file(**sample("cold_scb", 0)).result
    assert r.tail_success is False and r.tail_B == pytest.approx(-2.0, abs=1e-6)
    assert np.isfinite(r.Gf_J_per_m2)


# --- Hamburg ------------------------------------------------------------------------------------

CYCLES = np.arange(0, 20001, 2.0)
NO_CLEAR_SLOPES = {
    "a straight line": 0.0002 * CYCLES,
    "no rutting at all": np.zeros_like(CYCLES),
    "a pure curve": 1e-9 * CYCLES ** 2,
}


@pytest.mark.parametrize("shape", NO_CLEAR_SLOPES)
def test_hamburg_without_clear_slopes_asks_for_a_pick(shape):
    w = hamburg.analyse_wheel(CYCLES, NO_CLEAR_SLOPES[shape])
    assert w.needs_pick and np.isfinite(w.max_rut_mm)
    assert w.sip_cycles is None or np.isfinite(w.sip_cycles)
    for line in (w.creep_line_x, w.creep_line_y, w.strip_line_x, w.strip_line_y):
        assert np.all(np.isfinite(line)), "there has to be a chart to pick on"


def test_one_wheel_needing_a_pick_flags_the_sample():
    s = samples.get("hamburg")
    d = ipc.read_hamburg(s.file_path(s.specimens()[0]))
    assert hamburg.analyse(d.cycles_left, d.left, d.cycles_right, d.right).needs_pick is False
    r = hamburg.analyse(CYCLES, NO_CLEAR_SLOPES["a straight line"], d.cycles_right, d.right)
    assert r.needs_pick is True and np.isfinite(r.avg_max_rut_mm)


def test_a_technicians_pick_is_not_questioned():
    w = hamburg.analyse_wheel(CYCLES, 0.03 * np.sqrt(CYCLES), strip_pick=18000.0, creep_pick=-5000.0)
    assert w.manual is True and w.needs_pick is False


def test_hamburg_with_no_stripping_on_either_wheel(sample):
    r = run.run_file(**sample("hamburg", 1)).result
    assert r.left.sip_cycles is None and r.right.sip_cycles is None and r.avg_sip_cycles is None
    assert np.isfinite(r.left.max_rut_mm) and np.isfinite(r.right.max_rut_mm)


# --- Bond Strength ------------------------------------------------------------------------------

def test_bond_strength_formula(sample):
    """Worked out again from the peak load and diameter, as version 2's BondStrfinder.m does."""
    args = sample("bond")
    r = run.run_file(**args).result
    d = args["inputs"]["diameter_mm"]
    assert r.bond_strength_psi == pytest.approx(r.peak_load_kN / (math.pi * d ** 2 / 4) * 145038.0, rel=1e-12)


# --- Dynamic Modulus ----------------------------------------------------------------------------

DM = samples.get("dynamic_modulus")


@pytest.mark.parametrize("f", DM.specimens(), ids=lambda f: f.name)
def test_each_ampt_file_is_read_in_full(f):
    a = ampt.read_ampt_summary(DM.file_path(f))
    assert ampt.guess_temperature_from_name(f.name.rsplit("/", 1)[-1]) in (4.0, 20.0, 45.0)
    assert len(a.frequencies_hz) in (6, 7)
    for values in (a.modulus_mpa, a.phase_deg, a.avg_temp_c):
        assert len(values) == len(a.frequencies_hz) and np.all(np.isfinite(values))
    assert np.all(a.modulus_mpa > 0) and np.all((a.phase_deg >= 0) & (a.phase_deg < 90))


def test_the_binder_workbook_is_read_in_full():
    f = next(x for x in DM.files if x.role == samples.HIRSCH_INPUT)
    h = ampt.read_hirsch_input(DM.file_path(f))
    assert len(h.g_star_psi) == 18 and sorted(set(h.temps_f)) == [39.0, 68.0, 113.0]
    v = dm.emax_hirsch(*(DM.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")))
    assert 10 < v.VMA < 20 and 50 < v.VFA < 90
    E = dm.hirsch_from_gstar(v.VMA, v.VFA, h.g_star_psi)
    assert np.all(np.isfinite(E)) and np.all(E > 0)


# --- files that cannot be read ------------------------------------------------------------------

@pytest.mark.parametrize("name,error,words", [
    ("b.xlsx", zipfile.BadZipFile("File is not a zip file"), "excel workbook"),
    ("b.xlsx", PermissionError(13, "in use"), "close it in excel"),
    ("b.csv", FileNotFoundError(2, "no such file"), "moved, renamed or deleted"),
    ("b.xlsx", IndexError("list index out of range"), "columns this template expects"),
])
def test_a_reading_problem_is_explained_plainly(name, error, words):
    message = readers.describe_read_failure(name, error)
    assert words in message.lower() and type(error).__name__ not in message


def test_a_template_survives_saving_and_opening(tmp_path):
    t = Template("t1", "T1", KIND_XY, {"x": 3, "y": 2}, 5, None, ";", 2,
                 {"x": ChannelTransform(1, 1, 0), "y": ChannelTransform(0, 1, 0)}, {"x": "m", "y": "N"})
    write_template_workbook(t, tmp_path / "t1.xlsx")
    u = parse_template_workbook(tmp_path / "t1.xlsx")
    assert u.kind == KIND_XY and u.columns == t.columns and u.data_start == 5 and u.sheet == 2
    assert u.transforms["x"].as_tuple() == (1, 1, 0) and u.units == t.units
