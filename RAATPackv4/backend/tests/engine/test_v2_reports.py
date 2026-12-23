"""Version 4 against the numbers printed in version 2's own reports (SPEC C-3).

v2_values.json holds the values copied from the PDF reports in "Demo Data", and how closely each
must match. The allowance covers the rounding in the printed report. Every number in that file is
its own test, so none can be left out unnoticed.

Bond Strength is the exception: version 2 left no report for it, so its values are version 3's own.
They catch a change, but they do not prove agreement with version 2.
"""
import functools
import json
import tempfile
from pathlib import Path

import pytest

from conftest import V3_BACKEND, V4_BACKEND
from raatpack.config import samples
from raatpack4.engine import run, run_dm
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt
from raatpack4.engine.io.templates import TemplateLibrary

VALUES = json.loads((Path(__file__).parent / "v2_values.json").read_text(encoding="utf-8"))
ALLOWED = VALUES["tolerances"]
TESTS = [k for k, v in VALUES.items() if isinstance(v, dict) and k != "tolerances"]
DESCRIPTIONS = {"file", "id", "folder", "template"}


def numbers(block, path=()):
    """Every number in a block, with the path to it. None means the report leaves it blank."""
    if isinstance(block, dict):
        for k, v in block.items():
            if k == "rows":
                for row in v:
                    yield from numbers(row, path + (row["file"],))
            elif k not in DESCRIPTIONS and k != "_comment":
                yield from numbers(v, path + (k,))
    elif isinstance(block, list):
        for i, v in enumerate(block):
            yield from numbers(v, path + (i,))
    else:
        yield path, block


PRINTED = [(test, path, value) for test in TESTS for path, value in numbers(VALUES[test])]


# ---------------------------------------------------------------------------
# what version 4 gives, laid out like v2_values.json
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _templates():
    return TemplateLibrary(V4_BACKEND / "data" / "templates", Path(tempfile.mkdtemp()))


def _run(test, f, picks=None):
    s = samples.get(test)
    r = run.run_file(test, s.file_path(f), _templates().get(s.template) if s.template else None, s.dimensions, picks)
    assert r.error is None, f"{f.name}: {r.error}"
    return r


@functools.lru_cache(maxsize=None)
def calculated(test):
    s = samples.get(test)
    out = {(k,): v for k, v in s.dimensions.items()}         # the specimen sizes the report was made with
    if test == "dynamic_modulus":
        return {**out, **_dynamic_modulus(s)}
    for f in s.specimens():
        r = _run(test, f)
        got = run.result_values(r)
        if "rows" in VALUES[test]:
            out.update({(s.rel(f), k): v for k, v in got.items()})
        elif s.rel(f) == VALUES[test]["file"]:
            if test == "hamburg":
                out.update({(side, k): v for side in ("left", "right") for k, v in got[side].items()})
                out[("avg_sip_cycles",)] = got["average"]["sip_cycles"]
            else:
                out.update({(k,): v for k, v in got.items()})
            if test == "apa":
                mean, std, cov = run.wheel_statistics("apa", r.result)["rut_mm"]
                assert mean == pytest.approx(out[("average_rut_mm",)], rel=1e-15)
                out.update({("_std",): std, ("_cov",): cov})
    return out


def _dynamic_modulus(s):
    replicates = {}
    for f in s.specimens():
        name = f.name.rsplit("/", 1)[-1]
        replicates.setdefault(f.specimen_id, []).append(
            run_dm.AmptFile(ampt.read_ampt_summary(s.file_path(f)), None, name))
    table = run_dm.average_table(list(replicates.values()))
    g = VALUES["dynamic_modulus"]
    # The master curve is fitted with the printed E*max, as version 3's test does, so this checks
    # the fit on its own. E*max itself is checked separately below.
    mc = dm.fit_ea(table.frequency, table.target_temp_f, table.logE, table.E_psi, table.phase,
                   g["emax_psi"], g["ref_temp_c"])
    first = dict(target_temp_f=table.target_temp_f[0], frequency=table.frequency[0],
                 E_psi=table.E_psi[0], phase=table.phase[0])
    v = dm.emax_hirsch(*(s.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")))
    temps = [ampt.guess_temperature_from_name(f.name) for f in next(iter(replicates.values()))]
    return {("emax_psi",): v.EMAX, ("ref_temp_c",): 20.0,
            **{("target_temps_c", i): t for i, t in enumerate(temps)},
            **{("first_row", k): x for k, x in first.items()},
            **{("shift_log10", k): x for k, x in mc.shift_factors.items()},
            **{("grid_predicted_psi", i): x for i, x in enumerate(mc.grid_y)}}


# ---------------------------------------------------------------------------
# comparing
# ---------------------------------------------------------------------------

DM_ALLOWED = {"shift_log10": "shift", "grid_predicted_psi": "predicted_E"}
EXACT = {("dynamic_modulus", "target_temp_f"), ("dynamic_modulus", "frequency"),
         ("dynamic_modulus", "target_temps_c"), ("dynamic_modulus", "ref_temp_c")}
EMAX_ALLOWED = 0.01     # percent, as in version 3's test


def allowed(test, path):
    """How far a value may be from the printed one: a percent, or {"decimals": n}."""
    key = path[0] if isinstance(path[-1], int) else path[-1]
    if (test, key) in EXACT or key in samples.get(test).dimensions:
        return 0.0
    if key == "emax_psi":
        return EMAX_ALLOWED
    if test == "dynamic_modulus":
        key = DM_ALLOWED.get(path[0], key)
    block = ALLOWED.get(test, {})
    return block.get(key, block.get("_default", ALLOWED["_default"]))


def matches(value, printed, allowance):
    if value is None or printed is None:
        return value is printed
    if isinstance(allowance, dict):
        return abs(round(float(value), allowance["decimals"]) - printed) < 1e-9
    if printed == 0:
        return value == 0
    return abs(value - printed) / abs(printed) * 100 <= allowance


@pytest.mark.parametrize("test,path,printed", PRINTED,
                         ids=[f"{t}: {' '.join(map(str, p))}" for t, p, _ in PRINTED])
def test_matches_the_version_2_report(test, path, printed):
    got = calculated(test)
    assert path in got, f"version 4 does not report {path}"
    allowance = allowed(test, path)
    assert matches(got[path], printed, allowance), \
        f"version 4 gives {got[path]}, the report says {printed} (allowed: {allowance})"


def test_the_values_and_allowances_are_version_3s():
    """Nothing was dropped and no allowance was widened when the list was copied."""
    ours = (Path(__file__).parent / "v2_values.json").read_bytes()
    assert ours == (V3_BACKEND / "tests" / "golden" / "values.json").read_bytes()


def test_every_test_is_on_the_list():
    assert {t for t, _, _ in PRINTED} == {s.module for s in samples.SAMPLE_SETS}
    assert len(PRINTED) > 150


@pytest.mark.parametrize("value,printed,allowance,ok", [
    (100.4, 100.0, 0.5, True), (100.6, 100.0, 0.5, False), (2.258, 2.26, {"decimals": 2}, True),
    (2.254, 2.26, {"decimals": 2}, False), (None, 1.0, 0.5, False), (1.0, None, 0.5, False), (None, None, 0.5, True),
])
def test_the_comparison_can_fail(value, printed, allowance, ok):
    assert matches(value, printed, allowance) is ok
