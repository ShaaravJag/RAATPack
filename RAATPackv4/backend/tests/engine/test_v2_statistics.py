"""More numbers printed in version 2's reports: averages, standard deviations and COVs, the full
Dynamic Modulus table and the Beam ASTM trendline (SPEC C-3, C-6).

Version 3's list of report values left these out, except for APA and the first Dynamic Modulus row.
Each has to round to exactly what was printed.

SCB sample 1A was almost certainly picked by hand in the old report (N-1 in
docs/calculation-decisions.md). Its printed slope, -3.01, is gentler than the automatic one, -3.018,
and the automatic point is the steepest on the curve. A pick at 2.266 mm, 0.03 mm further along,
gives the printed slope, so the SCB statistics are checked with that pick.
"""
import functools
import json
from decimal import Decimal
from pathlib import Path

import pytest

from raatpack.config import samples
from raatpack4.engine import run, run_dm
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt
from test_v2_reports import VALUES, _run

PRINTED = json.loads((Path(__file__).parent / "v2_statistics.json").read_text(encoding="utf-8"))
CASES = [(test, key, i, what) for test, block in PRINTED.items() if test != "_comment" and "files" in block
         for key in block if key not in ("files", "picks")
         for i, what in enumerate(("average", "standard deviation", "COV"))]


@functools.lru_cache(maxsize=None)
def results(test, with_picks=True):
    by_name = {f.name: f for f in samples.get(test).specimens()}
    picks = PRINTED[test].get("picks", {}) if with_picks else {}
    return [_run(test, by_name[name], picks.get(name)) for name in PRINTED[test]["files"]]


def rounds_to(value: float, printed: str) -> bool:
    """True if value would be printed this way. Half a unit in the last printed digit.

    Excel rounds what it shows from 15 significant digits, so 32.65 stored as 32.6499999999999986
    is printed as 32.7.
    """
    p = Decimal(printed)
    return abs(Decimal(f"{float(value):.15g}") - p) <= Decimal(5).scaleb(p.as_tuple().exponent - 1)


@pytest.mark.parametrize("test,key,i,what", CASES, ids=[f"{t}: {k}: {w}" for t, k, _, w in CASES])
def test_statistics_match_the_printed_report(test, key, i, what):
    if test == "hamburg":
        value = run.wheel_statistics("hamburg", results(test)[0].result)[key][i]
    else:
        value = run.column_statistics([run.result_values(r)[key] for r in results(test)])[i]
    printed = PRINTED[test][key][i]
    if printed is None:
        assert value is None
    else:
        assert rounds_to(value, printed), f"version 4 gives {value}, the report says {printed}"


@functools.lru_cache(maxsize=None)
def dynamic_modulus_rows():
    s = samples.get("dynamic_modulus")
    replicates = {}
    for f in s.specimens():
        replicates.setdefault(f.specimen_id, []).append(
            run_dm.AmptFile(ampt.read_ampt_summary(s.file_path(f)), None, f.name))
    table = run_dm.average_table(list(replicates.values()))
    g = VALUES["dynamic_modulus"]
    mc = dm.fit_ea(table.frequency, table.target_temp_f, table.logE, table.E_psi, table.phase,
                   g["emax_psi"], g["ref_temp_c"])
    return run_dm.report_rows(mc, table.stdev_E)


# Version 2 printed the rows in the order they were tested. Version 3 sorts them by frequency (N-4).
DM_ROWS = sorted(PRINTED["dynamic_modulus"]["rows"], key=lambda row: float(row[0]))


@pytest.mark.parametrize("i", range(19))
def test_dynamic_modulus_table_matches_the_printed_report(i):
    assert len(dynamic_modulus_rows()) == len(DM_ROWS) == 19
    row = dynamic_modulus_rows()[i]
    for key, printed in zip(PRINTED["dynamic_modulus"]["columns"], DM_ROWS[i]):
        assert rounds_to(row[key], printed), f"{key}: version 4 gives {row[key]}, the report says {printed}"


def test_beam_trendline_matches_the_printed_report():
    f = next(f for f in samples.get("beam").specimens() if f.name == PRINTED["beam"]["file"])
    coefficients = _run("beam", f).result.astm_coeffs
    for got, printed in zip(coefficients, PRINTED["beam"]["astm_coeffs"]):
        assert rounds_to(got, printed), f"version 4 gives {got}, the report says {printed}"


def test_the_pick_also_gives_the_printed_values_for_sample_1a():
    r = results("scb")[0].result
    assert rounds_to(r.slope_kN_per_mm, "-3.01") and rounds_to(r.flexibility_index, "7.32")


def test_without_the_pick_only_the_slope_and_flexibility_index_differ():
    """Keeps the known difference visible. If it ever disappears or spreads, this fails."""
    differs = {(key, i) for key, printed in PRINTED["scb"].items() if key not in ("files", "picks")
               for i, value in enumerate(run.column_statistics(
                   [run.result_values(r)[key] for r in results("scb", with_picks=False)]))
               if not rounds_to(value, printed[i])}
    assert differs == {("slope_kN_per_mm", 0), ("slope_kN_per_mm", 2), ("flexibility_index", 2)}


@pytest.mark.parametrize("value,printed,ok", [
    (22.249, "22.2", True), (22.251, "22.2", False), (3.934e-6, "3.93E-06", True), (3.94e-6, "3.93E-06", False),
    (32.65, "32.7", True), (32.649, "32.7", False)])
def test_the_rounding_check_can_fail(value, printed, ok):
    assert rounds_to(value, printed) is ok
