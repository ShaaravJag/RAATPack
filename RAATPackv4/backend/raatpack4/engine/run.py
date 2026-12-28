"""Run one machine file through the calculations, for the nine tests that use one file per sample.

Version 3 kept these steps in its server code (api/analysis.py and reports/builders.py): which
inputs go to which equation, where a trim is applied, how manual picks are passed on, and which
values are averaged. They decide the numbers as much as the equations do, so they live here, and
the screens and the reports both use them. Dynamic Modulus is in run_dm.py.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

import numpy as np

from .equations import apa, beam, bond, cold_scb, dct, hamburg, htidt, ideal_ct, scb
from .equations._base import clean
from .io import dat, ipc, readers
from .io.templates import Template
from .modules import registry
from .numerics.matlab import excel_stats

# Files that spreadsheet programs and computers leave behind. They are never test data.
NOT_DATA = ("~$*", ".~lock.*", ".DS_Store", "Thumbs.db")

Stats = Tuple[Union[float, str, None], Optional[float], Optional[float]]      # mean, standard deviation, COV %


@dataclass
class Run:
    """One machine file, what was entered for it, and what came out."""
    test: str
    data: Any = None
    inputs: Dict[str, Optional[float]] = field(default_factory=dict)
    picks: Dict[str, Optional[float]] = field(default_factory=dict)
    trim_x: Optional[float] = None
    result: Any = None
    error: Optional[str] = None
    notes: List[str] = field(default_factory=list)      # what the technician should know about the file


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def is_not_data(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in NOT_DATA)


def read_file(test: str, path: Path, template: Optional[Template]):
    """Read a machine file with the reader its test needs."""
    m = registry.get(test)
    name = Path(path).name
    if is_not_data(name):
        raise readers.NotADataFile(
            f"{name} is not test data. It is a temporary file, such as the lock file Excel creates "
            f"while a workbook is open. Add the workbook itself instead.")
    if dat.is_dat(path):            # version 2 had one fixed layout for each test and no template (F-4)
        return dat.read(test, path)
    if m.reader == registry.READER_XY:
        return readers.read_xy(path, template)
    if m.reader == registry.READER_SCB:
        return readers.read_scb_xy(path, template)
    if m.reader == registry.READER_FOUR:
        return readers.read_four_channel(path, template)
    if m.reader == registry.READER_BEAM:
        return readers.read_beam(path, template)
    if m.reader == registry.READER_APA:
        return ipc.read_apa(path)
    if m.reader == registry.READER_HAM:
        return ipc.read_hamburg(path)
    raise ValueError(f"{m.name} does not use one file per sample.")


# ---------------------------------------------------------------------------
# calculating
# ---------------------------------------------------------------------------

def main_curve(run: Run) -> Tuple[np.ndarray, np.ndarray]:
    """The curve a test is judged by. The only place a trim is applied."""
    m = registry.get(run.test)
    d = run.data
    if m.reader in (registry.READER_XY, registry.READER_SCB):
        x, y = np.asarray(d.x), np.asarray(d.y)
        if run.trim_x is not None and m.supports_trim:
            x, y = readers.scb_begin_trim(x, y, run.trim_x)
        return x, y
    if run.test == "cold_scb":
        return d.stroke, d.load
    if run.test == "dct":
        return (d.cod if run.result is None else run.result.fitted_cod), d.load
    if run.test == "apa":
        return d.cycles_avg, d.avg
    if run.test == "hamburg":
        return d.cycles_left, d.left
    if run.test == "beam":
        return d.cycles, d.stiffness
    raise ValueError(f"{m.name} does not use one file per sample.")


def _check_inputs(run: Run) -> Dict[str, float]:
    m = registry.get(run.test)
    labels = {f.key: f.label for f in m.specimen_inputs}
    missing = [labels.get(k, k) for k in m.required_inputs if run.inputs.get(k) in (None, "")]
    if missing:
        plural = "s" if len(missing) > 1 else ""
        raise ValueError(f"Enter {' and '.join(missing)} for this specimen "
                         f"({len(missing)} required value{plural} missing).")
    return {k: float(v) for k, v in run.inputs.items() if v not in (None, "")}


def _calculate(run: Run):
    i = _check_inputs(run)
    d = run.data
    if run.test == "ideal_ct":
        return ideal_ct.analyse(*main_curve(run), i["thickness_mm"], i["diameter_mm"])
    if run.test == "htidt":
        return htidt.analyse(*main_curve(run), i["thickness_mm"], i["diameter_mm"])
    if run.test == "bond":
        return bond.analyse(*main_curve(run), i["diameter_mm"], i["length_mm"])
    if run.test == "scb":
        pick = run.picks.get("inflection")
        if pick is not None:
            return scb.evaluate_at(*main_curve(run), i["thickness_mm"], i["ligament_mm"], float(pick))
        return scb.analyse(*main_curve(run), i["thickness_mm"], i["ligament_mm"])
    if run.test == "cold_scb":
        return cold_scb.analyse(d.time, d.stroke, d.load, d.cod,
                                i["thickness_mm"], i["radius_mm"], i["notch_mm"])
    if run.test == "dct":
        return dct.analyse(d.time, d.stroke, d.load, d.cod, i["thickness_mm"], i["ligament_mm"])
    if run.test == "apa":
        return apa.analyse(d)
    if run.test == "hamburg":
        # "strip_left" and "creep_left" go to the left wheel as "strip" and "creep".
        def wheel(side):
            end = "_" + side
            return {k[:-len(end)]: v for k, v in run.picks.items() if k.endswith(end) and v is not None}
        return hamburg.analyse(d.cycles_left, d.left, d.cycles_right, d.right,
                               wheel("left") or None, wheel("right") or None)
    if run.test == "beam":
        return beam.analyse(d.cycles, d.stiffness, d.modulus, d.normalized_modulus)
    raise ValueError(f"unknown test {run.test}")


def calculate(run: Run) -> Run:
    """Fill in run.result, or run.error with what the technician needs to do."""
    run.result, run.error = None, None
    try:
        run.result = _calculate(run)
    except ValueError as e:         # the equations raise ValueError to say something to the technician
        run.error = str(e)
    except Exception as e:          # anything else is a fault, so its type is kept for whoever looks into it
        run.error = f"{type(e).__name__}: {e}"
    return run


def run_file(test: str, path: Path, template: Optional[Template] = None,
             inputs: Optional[Dict[str, Optional[float]]] = None,
             picks: Optional[Dict[str, Optional[float]]] = None,
             trim_x: Optional[float] = None) -> Run:
    """Read one machine file and calculate its results."""
    run = Run(test, None, dict(inputs or {}), dict(picks or {}), trim_x)
    try:
        run.data = read_file(test, path, template)
        if dat.is_dat(path):
            run.notes.append(dat.UNTESTED)
        if len(main_curve(run)[0]) == 0:
            run.error = "No numeric data found. Check the template's columns and data-start row."
            return run
    except Exception as e:
        run.error = readers.describe_read_failure(Path(path).name, e)
        return run
    return calculate(run)


# ---------------------------------------------------------------------------
# results
# ---------------------------------------------------------------------------

def result_values(run: Run) -> Dict[str, Any]:
    """Every reported value as plain numbers. A value that is not a number becomes None."""
    m = registry.get(run.test)
    r = run.result
    if r is None:
        return {}
    out: Dict[str, Any] = {}
    if run.test == "hamburg":
        for side in ("left", "right"):
            w = getattr(r, side)
            out[side] = {f.key: clean(getattr(w, f.key)) for f in m.result_fields}
            out[side].update(calculated_rut_mm=clean(w.calculated_rut_mm), measured_rut_mm=clean(w.measured_rut_mm),
                             last_pass=clean(w.last_pass), estimated=w.estimated, notes=list(w.notes),
                             sip_ratio=clean(w.sip_ratio), manual=w.manual,
                             needs_pick=bool(w.needs_pick), strip_location=clean(w.strip_location),
                             creep_location=clean(w.creep_location))
        out["average"] = dict(max_rut_mm=clean(r.avg_max_rut_mm), creep_slope=clean(r.avg_creep_slope),
                              stripping_slope=clean(r.avg_stripping_slope), sip_cycles=clean(r.avg_sip_cycles))
        out["needs_pick"] = bool(r.needs_pick)
        return out
    for f in m.result_fields:
        out[f.key] = clean(getattr(r, f.key, None))
    if run.test == "scb":
        out.update(needs_pick=bool(r.needs_pick), picked=bool(r.picked), inflection_x=clean(r.inflection_x),
                   inflection_y=clean(r.inflection_y), candidates=clean(r.auto_candidates))
    if run.test == "cold_scb":
        out.update(tail_success=bool(r.tail_success), tail_A=clean(r.tail_A), tail_B=clean(r.tail_B))
    if run.test == "beam":
        out.update(astm_coeffs=clean(r.astm_coeffs))
    if run.test == "apa":
        out.update(wheels=r.wheels)
    return out


def cold_scb_fracture_energy(result: cold_scb.ColdSCBResult, include_tail: bool) -> float:
    """Fracture energy with or without the extrapolated tail. A tail that could not be fitted is
    never counted."""
    return result.Gf_with_tail if include_tail and result.tail_success else result.Gf_without_tail


def column_statistics(values: Iterable[Any]) -> Stats:
    """Average, standard deviation and COV (%) of one column, as Excel works them out.

    Blanks and words are left out, as AVERAGE and STDEV leave them out of a range. The exception is
    "Max rut": the average then reads "Max rut" too, so it is never taken over only the better
    wheels (F-1, D-9).
    """
    values = list(values)
    if any(isinstance(v, str) and v == hamburg.MAX_RUT for v in values):
        return hamburg.MAX_RUT, None, None
    return excel_stats([v for v in values if isinstance(v, (int, float))])


def wheel_statistics(test: str, result) -> Dict[str, Stats]:
    """Statistics across the wheels of one APA or Hamburg test, as printed on its report."""
    if test == "apa":
        return {"rut_mm": excel_stats([result.left_rut_mm, result.center_rut_mm, result.right_rut_mm])}
    if test == "hamburg":
        return {f.key: column_statistics([getattr(result.left, f.key), getattr(result.right, f.key)])
                for f in registry.get(test).result_fields}
    raise ValueError(f"{test} does not have wheels")
