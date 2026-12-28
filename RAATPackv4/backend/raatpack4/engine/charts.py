"""Every line, marker and shaded area drawn on a chart.

Version 3 worked these out in its server code (api/analysis.py) and, for the black-space fit, in
the browser. They come from the same results as the reported numbers, so a chart can never disagree
with its table. Colours belong to the screens and the reports, not here.
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from .equations import dynamic_modulus as dm
from .equations import hamburg
from .equations._base import clean
from .modules import registry
from .run import Run, main_curve


def _line(name: str, x, y, style: str = "line") -> Dict[str, Any]:
    """style is line, dashed, marker or band."""
    return dict(name=name, x=clean(np.asarray(x, float)), y=clean(np.asarray(y, float)), style=style)


def _area(name: str, x, y) -> Dict[str, Any]:
    return dict(name=name, x=clean(x), y=clean(y))


def test_chart(run: Run, label: str) -> Dict[str, Any]:
    """The chart for one machine file: its curve, and how each reported value was found on it."""
    m = registry.get(run.test)
    d, r = run.data, run.result
    x, y = main_curve(run)
    chart: Dict[str, Any] = dict(name=label, x_label=m.x_label, y_label=m.y_label, series=[_line(label, x, y)],
                                 overlays=[], secondary=None, log_x=False, log_y=False)
    if run.test == "hamburg":
        chart["series"] = [_line("Left wheel", d.cycles_left, d.left), _line("Right wheel", d.cycles_right, d.right)]
    if run.test == "apa":
        # Each rut against its own cycle, as version 2 plots them (F-7). The reader puts a zero in front
        # of the ruts, so where a file has no reading at pass 0 that zero has no cycle and is left out.
        chart["series"] += [_line(f"{name} wheel", cycles, rut[len(rut) - len(cycles):])
                            for name, cycles, rut in (("Left", d.cycles_left, d.left),
                                                      ("Center", d.cycles_center, d.center),
                                                      ("Right", d.cycles_right, d.right)) if np.any(rut)]
    if r is None:
        return chart

    add = chart["overlays"].append
    if run.test == "ideal_ct":
        window = slice(r.window_start_index, r.window_end_index + 1)
        add(_line("85–65 % slope window", x[window], y[window], "band"))
        add(_line("Slope S", r.slope_line_x, r.slope_line_y, "dashed"))
        add(_line("L (75 % of peak)", [r.L_point[0]], [r.L_point[1]], "marker"))
        add(_line("Peak", [x[r.peak_index]], [y[r.peak_index]], "marker"))
        chart["shade"] = _area("Work (Gf)", x, y)
    elif run.test in ("htidt", "bond"):
        add(_line("Peak", [x[r.peak_index]], [y[r.peak_index]], "marker"))
    elif run.test == "scb":
        add(_line("Post-peak 6th-order fit", r.fit.window_x, r.fit.fitted, "dashed"))
        add(_line("Tangent at inflection", r.line_x, r.line_y, "dashed"))
        add(_line("Inflection point", [r.inflection_x], [r.inflection_y], "marker"))
        others = [c for c in r.auto_candidates if c != r.inflection_x]
        if others:
            add(_line("Other candidate roots", others, np.interp(others, x, y), "marker"))
        chart["shade"] = _area("Work (Gf)", x, y)
        chart["needs_pick"] = bool(r.needs_pick)
    elif run.test == "cold_scb":
        add(_line("Pre-peak stiffness", r.stiffness_line_x, r.stiffness_line_y, "dashed"))
        if r.tail_success:
            add(_line("Extrapolated tail", r.tail_x, r.tail_y, "dashed"))
            chart["shade_tail"] = _area("W_tail", r.tail_x, r.tail_y)
        add(_line("Tail fit start (60 %)", [x[r.tail_start_index]], [y[r.tail_start_index]], "marker"))
        add(_line("Peak", [x[r.peak_index]], [y[r.peak_index]], "marker"))
        chart["shade"] = _area("W", x, y)
        chart["secondary"] = dict(
            title="COD gauge vs time", x_label="Time (s)", y_label="COD (mm)",
            series=[_line("COD", d.time, d.cod),
                    _line("OLS fit", d.time, r.cmod_slope_mm_per_s * d.time + r.cmod_intercept, "dashed")])
    elif run.test == "dct":
        add(_line("Peak", [x[r.peak_index]], [y[r.peak_index]], "marker"))
        chart["shade"] = _area("Work (Gf)", x, y)
        chart["secondary"] = dict(
            title="CMOD vs time (rate check)", x_label="Time (s)", y_label="CMOD (mm)",
            series=[_line("Measured COD", d.time, d.cod),
                    _line("Fitted CMOD (through origin)", d.time, r.fitted_cod, "dashed")])
    elif run.test == "hamburg":
        for side, w in (("Left", r.left), ("Right", r.right)):
            add(_line(f"{side} creep slope", w.creep_line_x, w.creep_line_y, "dashed"))
            add(_line(f"{side} stripping slope", w.strip_line_x, w.strip_line_y, "dashed"))
            add(_line(f"{side} SIP", [w.inflection_x], [-w.inflection_y], "marker"))
        early = [w.last_pass for w in (r.left, r.right) if w.estimated]
        chart["extrapolated_from"] = max(early) if early else None          # D-2
        chart["x_max"] = hamburg.MAX_RUT_AT_PASSES
    elif run.test == "beam":
        chart["log_x"] = chart["log_y"] = True
        add(_line("AASHTO exponential fit", d.cycles, r.fit_AASHTO, "dashed"))
        at_nf50 = float(np.interp(r.nf50_ASTM, d.cycles, r.fit_ASTM))
        chart["secondary"] = dict(
            title="ASTM method", x_label="Cycles (N)", y_label="Normalized modulus × cycles",
            series=[_line("NM × N", d.cycles, d.normalized_modulus),
                    _line("6th-order fit", d.cycles, r.fit_ASTM, "dashed"),
                    _line("nf,50 (ASTM)", [r.nf50_ASTM], [at_nf50], "marker")])
    return chart


# ---------------------------------------------------------------------------
# Dynamic Modulus
# ---------------------------------------------------------------------------

def _black_space(logE: np.ndarray, phase: np.ndarray) -> Dict[str, Any]:
    out: Dict[str, Any] = dict(points=_line("data", logE, phase, "marker"), poly=None, rsq=None, fit=None)
    if len(logE) > 2:
        p, rsq = dm.blackspace_fit(logE, phase)
        x = np.sort(logE)
        out.update(poly=clean(p), rsq=clean(rsq), fit=_line("2nd-order fit", x, p[0] * x * x + p[1] * x + p[2]))
    return out


def black_space(table: dm.AverageTable) -> List[Dict[str, Any]]:
    """Phase angle against log E*: the average first, then each replicate."""
    return [_black_space(table.logE, table.phase)] + [_black_space(t[:, 5], t[:, 4]) for t in table.samples]


def master_curve_chart(mc: dm.MasterCurve) -> Dict[str, Any]:
    return dict(
        name=mc.title, x_label="Reduced frequency (Hz)", y_label="Dynamic modulus (psi)", log_x=True, log_y=True,
        series=[_line("Measured E*", mc.reduced_frequency, mc.E_measured, "marker"),
                _line("Predicted E*", mc.grid_x, mc.grid_y)],
        overlays=[],
        secondary=dict(title="Phase angle", x_label="Reduced frequency (log)", y_label="Phase angle (°)",
                       series=[_line("Phase angle", mc.reduced, mc.phase, "marker"),
                               _line("5th-order fit", mc.reduced, mc.phase_fit, "dashed")]))
