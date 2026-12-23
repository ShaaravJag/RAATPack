"""Run the Dynamic Modulus calculations, from the AMPT files to the six master curves.

Version 3 kept these steps in its server code (api/routes_dm.py and reports/builders.py): which
temperature goes with which file, the rad/s to Hz conversion for Hirsch files, and what each
master curve is fitted to. They live here so the screens and the reports share them.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .equations import dynamic_modulus as dm
from .io import ampt


@dataclass
class AmptFile:
    """One AMPT summary file and the temperature it was tested at.

    The two travel together, so a missing file or an empty replicate can never shift a temperature
    onto another file. `summary` is None where a replicate has no file at that temperature.
    """
    summary: Optional[ampt.AMPTSummary]
    target_temp_c: Optional[float] = None      # as entered; None takes it from the file name
    name: str = ""


@dataclass
class HirschData:
    temps_f: np.ndarray
    frequency: np.ndarray                      # Hz
    g_star_psi: np.ndarray
    E_psi: np.ndarray


@dataclass
class DMInputs:
    """What the master curves are fitted to. The binder, Witczak and Hirsch parts are optional."""
    table: dm.AverageTable
    volumetrics: dm.Volumetrics
    binder: Optional[dm.BinderFit] = None
    witczak: Optional[dm.WitczakResult] = None
    hirsch: Optional[HirschData] = None


# ---------------------------------------------------------------------------
# preparing the inputs
# ---------------------------------------------------------------------------

def average_table(replicates: Sequence[Sequence[Optional[AmptFile]]]) -> dm.AverageTable:
    """Average the replicates. Each replicate lists its files from the coldest to the hottest."""
    summaries, temps = [], []
    for replicate in replicates:
        if not any(f is not None and f.summary is not None for f in replicate):
            continue
        rep_summaries, rep_temps = [], []
        for f in replicate:
            f = f or AmptFile(None)
            t = f.target_temp_c
            if f.summary is not None and t is None:
                t = ampt.guess_temperature_from_name(f.name)
                if t is None:
                    raise ValueError(f"Enter the target temperature for {f.name}")
            rep_summaries.append(f.summary)
            rep_temps.append(None if t is None else float(t))
        summaries.append(rep_summaries)
        temps.append(rep_temps)
    return dm.build_average_table(summaries, temps)


def binder_properties(method: str, rows: Optional[Sequence[Sequence[float]]] = None,
                      grade: Optional[str] = None, A: Optional[float] = None,
                      VTS: Optional[float] = None) -> dm.BinderFit:
    """Binder A and VTS, by any of the five ways of entering them.

    rows are [°C, G* (Pa), phase angle] for "dsr", [°F, penetration] for "penetration" and
    [°F, viscosity (cP)] for "rotational".
    """
    if method == "manual":
        return dm.BinderFit(A, VTS, None, "Entered manually")
    if method == "pg":
        if grade not in dm.PG_TABLE:
            raise ValueError(f"{grade} is not in the table of binder grades")
        return dm.a_vts_from_pg(grade)
    a = np.array(rows, float)
    if method == "dsr":
        return dm.a_vts_from_dsr(a[:, 0], a[:, 1], a[:, 2])
    if method == "penetration":
        return dm.a_vts_from_penetration(a[:, 0], a[:, 1])
    if method == "rotational":
        return dm.a_vts_from_rotational(a[:, 0], a[:, 1])
    raise ValueError(f"unknown way of entering the binder: {method}")


def _temperatures(table: dm.AverageTable, temp_source: str) -> np.ndarray:
    return table.target_temp_f if temp_source == "target" else table.chamber_temp_f


def witczak(table: dm.AverageTable, volumetrics: dm.Volumetrics, binder: dm.BinderFit,
            gradation: Dict[str, float], temp_source: str) -> dm.WitczakResult:
    """gradation holds Gb, passing200, retained34, retained38 and retained4."""
    v, g = volumetrics, gradation
    return dm.witczak_prediction(v.Gmm, v.Gsb, v.air_voids, v.ac_pct, g["Gb"], g["passing200"],
                                 g["retained34"], g["retained38"], g["retained4"], binder.A, binder.VTS,
                                 _temperatures(table, temp_source), table.frequency)


def hirsch(path: Path, volumetrics: dm.Volumetrics, rad_per_s: bool = False) -> HirschData:
    """Read a binder G* workbook and predict E* from it."""
    h = ampt.read_hirsch_input(path)
    frequency = h.frequency / (2 * np.pi) if rad_per_s else h.frequency
    return HirschData(h.temps_f, frequency, h.g_star_psi,
                      dm.hirsch_from_gstar(volumetrics.VMA, volumetrics.VFA, h.g_star_psi))


# ---------------------------------------------------------------------------
# master curves
# ---------------------------------------------------------------------------

def _need(value, message: str):
    if value is None:
        raise ValueError(message)
    return value


def _master_curve(key: str, inputs: DMInputs, ref_temp_c: float, temp_source: str) -> dm.MasterCurve:
    a = inputs.table
    temps = _temperatures(a, temp_source)
    emax = inputs.volumetrics.EMAX
    if key == "ea":
        return dm.fit_ea(a.frequency, temps, a.logE, a.E_psi, a.phase, emax, ref_temp_c)
    if key == "free":
        return dm.fit_free(a.frequency, temps, a.logE, a.E_psi, a.phase, emax)
    if key == "vts":
        b = _need(inputs.binder, "VTS shifting needs the binder's A and VTS")
        return dm.fit_vts(a.frequency, temps, a.logE, a.E_psi, a.phase, emax, ref_temp_c, b.A, b.VTS)
    if key == "witczak":
        w = _need(inputs.witczak, "Run the Witczak prediction first")
        b = _need(inputs.binder, "Witczak needs the binder's A and VTS")
        E = np.asarray(w.E_psi, float)
        return dm.fit_vts(a.frequency, temps, np.log10(E), E, a.phase, emax, ref_temp_c, b.A, b.VTS,
                          key="witczak", setup=dm.FIT_WITCZAK)
    if key in ("hirsch_ea", "hirsch_vts"):
        h = _need(inputs.hirsch, "Load the Hirsch G* file first")
        E = np.asarray(h.E_psi, float)
        phase = a.phase[: len(E)] if len(a.phase) >= len(E) else np.full(len(E), np.nan)
        if key == "hirsch_ea":
            return dm.fit_ea(h.frequency, h.temps_f, np.log10(E), E, phase, emax, ref_temp_c,
                             key="hirsch_ea", setup=dm.FIT_HIRSCH_EA)
        b = _need(inputs.binder, "Hirsch VTS shifting needs the binder's A and VTS")
        return dm.fit_vts(h.frequency, h.temps_f, np.log10(E), E, phase, emax, ref_temp_c, b.A, b.VTS,
                          key="hirsch_vts")
    raise ValueError(f"unknown master curve {key}")


def master_curves(inputs: DMInputs, keys: Sequence[str], ref_temp_c: float = 20.0,
                  temp_source: str = "target") -> Tuple[Dict[str, dm.MasterCurve], Dict[str, str]]:
    """Fit the chosen master curves. Returns (curves, errors); one that fails does not stop the rest."""
    curves, errors = {}, {}
    for key in keys:
        try:
            curves[key] = _master_curve(key, inputs, ref_temp_c, temp_source)
        except ValueError as e:
            errors[key] = str(e)
        except Exception as e:
            errors[key] = f"{type(e).__name__}: {e}"
    return curves, errors


def report_rows(mc: dm.MasterCurve, stdev_E: Optional[np.ndarray] = None) -> List[Dict[str, Any]]:
    """The master-curve report table: measured points and the fitted curve, each by rising frequency."""
    measured = np.argsort(mc.reduced_frequency)
    fitted = np.argsort(mc.grid_x)
    rows = []
    for i in range(max(len(measured), len(fitted))):
        row: Dict[str, Any] = {"specimen_id": str(i + 1)}
        if i < len(measured):
            k = measured[i]
            row.update(frequency=float(mc.reduced_frequency[k]), E=float(mc.E_measured[k]),
                       std=(float(stdev_E[k]) if stdev_E is not None and k < len(stdev_E) else None),
                       phase=float(mc.phase[k]))
        if i < len(fitted):
            row.update(red=float(mc.grid_x[fitted[i]]), pred=float(mc.grid_y[fitted[i]]))
        rows.append(row)
    return rows
