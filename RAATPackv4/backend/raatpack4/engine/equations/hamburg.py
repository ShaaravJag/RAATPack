"""
Hamburg wheel-track — AASHTO T324. Faithful port of HAMfinder.m (verified exact vs. v2 demo
report: max rut to 0.1 %, SIP 16197 to the digit, SIP-suppression rule reproduced).

Manual override (v2's "Are the slopes okay? -> No -> click stripping point, click creep point")
is `analyse_wheel(..., strip_pick=, creep_pick=)`. In that path v2 reports max rut as the
measured maximum, not the polynomial at 20,000 passes — reproduced.

Changed from version 3 (docs/calculation-decisions.md): F-1, with D-1, D-2 and D-9. A rut outside
0 to 20 mm reads "Max rut", and a rut estimated past the end of the test is marked.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import List, Optional, Union

import numpy as np

from ..numerics import matlab as ml
from ._base import Field

# ---- constants --------------------------------------------------------------
POLY_ORDER = 6
SECANT_HALF_WIDTH = 10.0         # slopes are secants over ±10 passes
CREEP_MIN_GAP = 1.0              # creep root must be > 1 pass before the stripping location
SIP_RATIO_MIN = 2.0              # inflection point reported only if stripping/creep >= 2
MAX_RUT_AT_PASSES = 20000.0      # rut reported at exactly 20,000 passes (polynomial, extrapolated if needed)
LINE_EXTENT = 0.25e4             # plotting: line extents around the SIP
MAX_RUT = "Max rut"              # what version 2 prints instead of a rut outside the range
RUT_LIMIT_MM = 20.0              # the range is above 0 and below this
DROPPED_READINGS = 2             # version 2 leaves out the last two readings of each wheel (D-3)

SPECIMEN_INPUTS = [Field("air_voids", "Air Voids (%)", 1)]
REQUIRED_INPUTS: List[str] = []

RESULT_FIELDS: List[Field] = [
    Field("max_rut_mm", "Average Rutting at 20,000 cycles (mm)", 2),
    Field("creep_slope", "Average Creep Slope (mm/cycle)", 6, fmt=".2E"),
    Field("stripping_slope", "Average Stripping Slope (mm/cycle)", 6, fmt=".2E"),
    Field("sip_cycles", "Stripping Inflection Point (cycles)", 0),
]


@dataclass
class WheelResult:
    max_rut_mm: Union[float, str]    # as reported: a number, or "Max rut" once combine() has checked it
    creep_slope: float               # positive (display sign — v2 negates depth then negates back)
    stripping_slope: float
    sip_ratio: float
    sip_cycles: Optional[float]      # None if ratio < 2
    inflection_x: float
    inflection_y: float              # in the negated-depth frame v2 plots in
    strip_location: float
    creep_location: float
    poly: np.ndarray
    creep_line_x: np.ndarray
    creep_line_y: np.ndarray
    strip_line_x: np.ndarray
    strip_line_y: np.ndarray
    calculated_rut_mm: float         # the number behind max_rut_mm, kept even when that reads "Max rut"
    measured_rut_mm: float           # deepest rut in the readings used
    last_pass: float                 # last reading used
    estimated: bool                  # True if the rut comes from the fitted curve past the end of the test
    manual: bool
    needs_pick: bool = False         # True: v2 would have asked the operator to click the slopes
    notes: List[str] = field(default_factory=list)     # to show beside the rut, on screen and in reports


def _secant(poly, x0):
    x1, x2 = x0 - SECANT_HALF_WIDTH, x0 + SECANT_HALF_WIDTH
    y1, y2 = ml.polyval(poly, x1), ml.polyval(poly, x2)
    slope = (y2 - y1) / (x2 - x1)
    intercept = -(x1 * slope) + y1
    return float(slope), float(intercept)


def analyse_wheel(cycles: np.ndarray, depth: np.ndarray,
                  strip_pick: Optional[float] = None, creep_pick: Optional[float] = None) -> WheelResult:
    cycles = np.asarray(cycles, float)
    d = -np.asarray(depth, float)                    # v2: left = -left
    poly = ml.polyfit(cycles, d, POLY_ORDER)
    dp = ml.polyder(poly)
    d2p = ml.polyder(dp)
    N = float(cycles[-1])
    manual = strip_pick is not None or creep_pick is not None

    # stripping location: minimum of the 1st derivative on [N/2, N]
    if strip_pick is None:
        Ns = ml.fminbnd(lambda x: ml.polyval(dp, x), N / 2.0, N)
    else:
        Ns = float(strip_pick)
    Ss, Sint = _secant(poly, Ns)

    # creep location: real root of the 2nd derivative more than 1 pass before Ns with the largest 1st derivative
    needs_pick = False
    if creep_pick is None:
        r = ml.real_roots_matlab(ml.roots(d2p))
        r = r[r != 0]
        r = r[(r - Ns) < -CREEP_MIN_GAP]
        if r.size == 0:
            # v2 put up "Are the slopes okay? -> No" and waited for the operator to click. Raising
            # here instead left the UI with nothing to draw and no way forward, because the chart
            # and the pick buttons only render once a result exists. Mirror what SCB does for its
            # inflection point: answer provisionally and flag it.
            #
            # The automatic rule picks the second-derivative root with the largest first
            # derivative; with no root to choose from, the direct analogue is the maximum of the
            # first derivative over the same interval, which is what the operator is eyeballing.
            hi = max(Ns - CREEP_MIN_GAP, float(cycles[0]) + CREEP_MIN_GAP)
            Nc = ml.fminbnd(lambda x: -ml.polyval(dp, x), float(cycles[0]), hi)
            needs_pick = True
        else:
            Nc = float(r[np.argmax(ml.polyval(dp, r))])
    else:
        Nc = float(creep_pick)
    Cs, Cint = _secant(poly, Nc)

    # ---- reported quantities -------------------------------------------------
    # MATLAB evaluates x/0 to Inf rather than raising, so divide the same way instead of letting
    # Python throw. Parallel creep and stripping secants have no intersection — a perfectly
    # linear rut curve is the simple case — and that is precisely when v2 asked the operator to
    # pick the slopes by hand, so flag it rather than dying with a ZeroDivisionError.
    with np.errstate(divide="ignore", invalid="ignore"):
        sip_x = float(np.divide(Sint - Cint, Cs - Ss))
        ratio = float(np.divide(Ss, Cs))
    sip_y = Ss * sip_x + Sint
    if manual:
        max_rut = float(np.max(-d))                  # v2 manual path: max of measured depth
    else:
        max_rut = float(-ml.polyval(poly, MAX_RUT_AT_PASSES))
    stripping_slope = Ss
    creep_slope = Cs
    degenerate = not (np.isfinite(sip_x) and np.isfinite(ratio))
    sip = sip_x if (not degenerate and ratio >= SIP_RATIO_MIN) else None
    if degenerate:
        needs_pick = True
    # An automatic location is a root of the 6th-order fit's second derivative, which is under no
    # obligation to land inside the test: a near-quadratic curve can put it millions of passes
    # away. The reported numbers stay exactly as v2 computed them — this only asks the operator
    # to confirm a location that cannot be read off the chart.
    lo, hi = float(cycles[0]), N
    if (strip_pick is None and not lo <= Ns <= hi) or (creep_pick is None and not lo <= Nc <= hi):
        needs_pick = True
    # ---------------------------------------------------------------------------

    # Anchor the drawn slope lines on the data when the intersection is not a real point, so the
    # chart still renders something the operator can click on.
    ax, ay = (sip_x, sip_y) if not degenerate else (lo, float(ml.polyval(poly, lo)))
    Sx = np.linspace(ax - LINE_EXTENT, N, 100)
    Sy = Ss * (Sx - ax) + ay
    Cx = np.linspace(0, ax + LINE_EXTENT, 100)
    Cy = Cs * (Cx - ax) + ay

    # A complete test ends just short of 20,000 here, because the last two readings are left out.
    end_of_test = N + DROPPED_READINGS * float(cycles[-1] - cycles[-2])
    estimated = bool(not manual and end_of_test < MAX_RUT_AT_PASSES)
    measured = float(np.max(-d))
    notes = [f"Estimated beyond the test: the last reading used is at pass {N:,.0f}, so the rut at "
             f"{MAX_RUT_AT_PASSES:,.0f} passes comes from the fitted curve. "
             f"Deepest measured rut: {measured:.2f} mm."] if estimated else []
    return WheelResult(max_rut, -creep_slope, -stripping_slope, float(ratio), sip, float(sip_x), float(sip_y),
                       Ns, Nc, poly, Cx, -Cy, Sx, -Sy, max_rut, measured, N, estimated, manual, needs_pick, notes)


@dataclass
class HamburgResult:
    left: WheelResult
    right: WheelResult
    # averages with Excel AVERAGE semantics (blanks ignored) — matches the v2 report sheet
    avg_max_rut_mm: Union[float, str]    # "Max rut" if either wheel is (D-9)
    avg_creep_slope: float
    avg_stripping_slope: float
    avg_sip_cycles: Optional[float]
    needs_pick: bool = False         # either wheel's slopes were guessed and want confirming


def _report_ruts(left: WheelResult, right: WheelResult):
    """Version 2's check on each rut (HAMfinder.m lines 514 to 521), with notes that explain it."""
    left_ok = 0 < left.calculated_rut_mm < RUT_LIMIT_MM
    right_ok = 0 < right.calculated_rut_mm and left_ok       # version 2 checks the left wheel here (D-1)
    out = []
    for w, ok in ((left, left_ok), (right, right_ok)):
        rut = w.calculated_rut_mm
        in_range = 0 < rut < RUT_LIMIT_MM
        note = None
        if not in_range and not ok:
            note = (f'Reads "{MAX_RUT}" because the calculated rut, {rut:.2f} mm, is not between 0 and '
                    f"{RUT_LIMIT_MM:.0f} mm. Deepest measured rut: {w.measured_rut_mm:.2f} mm.")
        elif not in_range:
            note = (f"This rut is over {RUT_LIMIT_MM:.0f} mm. It is still shown as a number, as in version 2, "
                    f"which checks the left wheel here. Deepest measured rut: {w.measured_rut_mm:.2f} mm.")
        elif not ok:
            note = (f'Reads "{MAX_RUT}" because the left wheel does. This wheel\'s own calculated rut is '
                    f"{rut:.2f} mm. Deepest measured rut: {w.measured_rut_mm:.2f} mm.")
        out.append(replace(w, max_rut_mm=rut if ok else MAX_RUT, notes=([note] if note else []) + w.notes))
    return out


def combine(left: WheelResult, right: WheelResult) -> HamburgResult:
    left, right = _report_ruts(left, right)
    ruts = (left.max_rut_mm, right.max_rut_mm)
    sips = [s for s in (left.sip_cycles, right.sip_cycles) if s is not None]
    return HamburgResult(left, right,
                         MAX_RUT if MAX_RUT in ruts else (ruts[0] + ruts[1]) / 2.0,
                         (left.creep_slope + right.creep_slope) / 2.0,
                         (left.stripping_slope + right.stripping_slope) / 2.0,
                         (sum(sips) / len(sips)) if sips else None,
                         bool(left.needs_pick or right.needs_pick))


def analyse(cycles_left, left, cycles_right, right,
            picks_left=None, picks_right=None) -> HamburgResult:
    pl = picks_left or {}
    pr = picks_right or {}
    L = analyse_wheel(cycles_left, left, pl.get("strip"), pl.get("creep"))
    R = analyse_wheel(cycles_right, right, pr.get("strip"), pr.get("creep"))
    return combine(L, R)
