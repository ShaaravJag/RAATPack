"""What version 3's output should become under each approved correction.

scripts/verify_engine.py applies these to version 3's own numbers and compares the outcome with
version 4 with no tolerance. So a correction has to change exactly what docs/calculation-decisions.md
says, and nothing else. The rules are written out again here on purpose. Nothing is imported from
version 4's calculations, or a mistake there would be repeated here.
"""
from __future__ import annotations

import dataclasses
import math
from typing import Any, Dict

import numpy as np

SIDES = ("left", "right")


# ---------------------------------------------------------------------------
# F-1: Hamburg "Max rut" (with D-1, D-2 and D-9)
# Version 3.0.1 reads "Max rut" too. Its calculated rut is still in its result, so the words are worked out
# from that here, for both versions.
# ---------------------------------------------------------------------------

def _words(left: float, right: float):
    left_ok = 0 < left < 20
    right_ok = right > 0 and left_ok
    reads = (left if left_ok else "Max rut", right if right_ok else "Max rut")
    return reads, ("Max rut" if "Max rut" in reads else (left + right) / 2.0)


def _estimated(cycles: np.ndarray, manual: bool) -> bool:
    return bool(not manual and cycles[-1] + 2 * (cycles[-1] - cycles[-2]) < 20000)


def _wheel_extras(data, side: str, rut: float, manual: bool) -> Dict[str, Any]:
    cycles = getattr(data, f"cycles_{side}")
    return dict(calculated_rut_mm=rut, measured_rut_mm=float(np.max(getattr(data, side))),
                last_pass=float(cycles[-1]), estimated=_estimated(cycles, manual))


def hamburg_result(old, data):
    """Version 3's whole result, as version 4 should give it."""
    if old is None:
        return None
    reads, average = _words(old.left.max_rut_mm, old.right.max_rut_mm)
    out = {f.name: getattr(old, f.name) for f in dataclasses.fields(old)}
    out["avg_max_rut_mm"] = average
    for side, word in zip(SIDES, reads):
        w = getattr(old, side)
        new = {f.name: getattr(w, f.name) for f in dataclasses.fields(w) if f.name != "extrapolated"}
        new.update(_wheel_extras(data, side, w.max_rut_mm, w.manual), max_rut_mm=word)
        out[side] = new
    return out


def hamburg_words(result):
    """What the left wheel, the right wheel and the average read, in version 3.0.1 and in version 4."""
    reads, average = _words(result.left.max_rut_mm, result.right.max_rut_mm)
    return [*reads, average]


def hamburg_reported(old: Dict[str, Any], result, data) -> Dict[str, Any]:
    """The values given to the screens and reports."""
    if not old:
        return old
    *reads, average = hamburg_words(result)
    out = {**{k: v for k, v in old.items() if k != "notes"}, "average": {**old["average"], "max_rut_mm": average}}
    for side, word in zip(SIDES, reads):
        w = {k: v for k, v in old[side].items() if k != "extrapolated"}
        out[side] = {**w, **_wheel_extras(data, side, getattr(result, side).max_rut_mm, w["manual"]), "max_rut_mm": word}
    return out


def hamburg_chart(old: Dict[str, Any], result, data) -> Dict[str, Any]:
    if result is None:
        return old
    early = [float(getattr(data, f"cycles_{s}")[-1]) for s in SIDES
             if _estimated(getattr(data, f"cycles_{s}"), getattr(result, s).manual)]
    return {**old, "extrapolated_from": max(early) if early else None}


def hamburg_rut_statistics(old, result):
    reads, _ = _words(result.left.max_rut_mm, result.right.max_rut_mm)
    return ("Max rut", None, None) if "Max rut" in reads else old


# ---------------------------------------------------------------------------
# F-2: Dynamic Modulus temperatures rounded as MATLAB rounds them
# F-6: a blank temperature is ignored. Version 3 does the same when the temperature is typed in,
#      so verify_engine.py types it for version 3 and leaves it blank for version 4.
# ---------------------------------------------------------------------------

def rounded_as_matlab(celsius: float) -> float:
    """A temperature version 3 turns into the whole Fahrenheit degree MATLAB would have given."""
    f = celsius * 9 / 5 + 32
    whole = math.copysign(math.floor(abs(f) + 0.5), f)
    return celsius if round(f) == whole else (whole - 32) * 5 / 9


# ---------------------------------------------------------------------------
# F-3: Cold SCB time at peak is the last of several equal peaks
# ---------------------------------------------------------------------------

def cold_scb_time(old, data):
    """Version 3's result, or its reported values, with the time of the last peak."""
    if not old:
        return old
    out = dict(old) if isinstance(old, dict) else {f.name: getattr(old, f.name) for f in dataclasses.fields(old)}
    peak = max(data.load)
    out["time_at_peak_s"] = float(data.time[max(i for i, load in enumerate(data.load) if load == peak)])
    return out


# ---------------------------------------------------------------------------
# F-7: APA wheel lines drawn in step with their cycles, and no line for an absent wheel
# ---------------------------------------------------------------------------

def apa_chart(old: Dict[str, Any], data) -> Dict[str, Any]:
    average, *wheels = old["series"]
    lines = []
    for line in wheels:
        side = line["name"].split()[0].lower()
        ruts = [float(v) for v in getattr(data, side)]
        if ruts != [0.0]:
            lines.append({**line, "y": ruts})
    return {**old, "series": [average, *lines]}
