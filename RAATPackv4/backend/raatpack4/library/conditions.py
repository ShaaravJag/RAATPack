"""The conditions a test was run under, and what its machine file says about them (SPEC 5.3, S-5).

They never change a number. The usual ones come from the settings, and are only filled in for the engineer to check. What a file
says is shown beside what was entered and never used in its place: the lab's HT-IDT sample files say 25 °C, and the report made from them 44 °C.
"""
from __future__ import annotations

import csv
import math
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..engine import run as engine
from ..engine.equations._base import clean
from . import catalog, files
from .errors import LibraryError

# What each one is called, and its unit.
LABELS = {"temperature_c": ("Test temperature (°C)", "°C"), "speed_mm_min": ("Loading speed (mm/min)", "mm/min"), "frequency_hz": ("Loading frequency (Hz)", "Hz"),
          "strain": ("Strain level, peak to peak (microstrain)", "microstrain"), "hose_pressure_psi": ("Hose pressure (psi)", "psi"), "wheel_load_lb": ("Wheel load (lb)", "lb"),
          "cycles": ("Planned cycles", "cycles"), "passes": ("Planned passes", "passes")}
PULLED = ("temperature_c", "speed_mm_min")
OF = {"ideal_ct": PULLED, "scb": PULLED, "cold_scb": PULLED, "dct": PULLED, "htidt": PULLED, "bond": PULLED, "beam": ("temperature_c", "frequency_hz", "strain"),
      "apa": ("temperature_c", "hose_pressure_psi", "wheel_load_lb", "cycles"), "hamburg": ("temperature_c", "wheel_load_lb", "passes")}
COLDEST, HOTTEST = -60, 100
# How the machines that write them name the conditions and the size of the sample, at the top of their files.
IN_FILE = {"htidt": {"temperature": "temperature_c", "thickness": "thickness_mm", "diameter": "diameter_mm"},
           "beam": {"width (mm)": "width_mm", "height (mm)": "height_mm", "length (mm)": "length_mm", "loading frequency (hz)": "frequency_hz", "peak to peak tensile strain": "strain"}}
TOP = 60                                    # the readings start before this line
# What each file said, by test, fingerprint and name, while the program is open. Reading a wheel test takes half a second, and a changed file has another fingerprint.
SAID: Dict[Tuple[str, str, str], Dict[str, float]] = {}


def about(test: str) -> List[Dict[str, str]]:
    return [{"key": key, "label": LABELS[key][0], "unit": LABELS[key][1]} for key in OF[test]]


def checked(test: str, values: Mapping[str, Optional[float]]) -> Dict[str, float]:
    """The conditions as they will be stored. One that was left blank is not among them."""
    if any(key not in OF[test] for key in values):
        raise LibraryError(f"That is not a condition of {catalog.get(test).name}.")
    out = {key: values[key] for key in OF[test] if values.get(key) is not None}
    for key, value in out.items():
        if key == "temperature_c":
            if not COLDEST <= value <= HOTTEST:
                raise LibraryError(f"The test temperature should be in °C, between {COLDEST} and {HOTTEST}.")
        elif not (math.isfinite(value) and value > 0):
            raise LibraryError(f"{LABELS[key][0]} should be a number above zero.")
    return out


def recorded(r: engine.Run, name: str, data: bytes) -> Dict[str, float]:
    """What the machine file itself says about the conditions and the size of the sample, and the last pass of a wheel test."""
    if r.data is None:
        return {}
    out = SAID[r.test, files.fingerprint(data), name] = _last_pass(r) if catalog.has_several(r.test) else written(r.test, name, data)
    return out


def said_otherwise(test: str, inputs: Mapping[str, Any], said: Mapping[str, float]) -> List[str]:
    """Where a machine file says something else than what was entered, for a report. The screens show the same beside each value."""
    def near(key: str, value: float) -> float:
        return round(value / 100) if key in ("passes", "cycles") else value         # a wheel test never stops at exactly 20,000
    out = [f"{f.label}: {'blank' if (value := inputs['dimensions'].get(f.key)) is None else format(value, ',.10g')}, the file says {said[f.key]:,.10g}."
           for f in catalog.dimensions(test) if f.key in said and said[f.key] != inputs["dimensions"].get(f.key)]
    # A condition that was not entered is in the name of the group, with what the file says.
    return out + [f"{LABELS[key][0]}: {value:,.10g}, the file says {said[key]:,.10g}." for key, value in inputs["conditions"].items() if key in said and near(key, value) != near(key, said[key])]


def _last_pass(r: engine.Run) -> Dict[str, float]:
    last = max((float(getattr(r.data, f"cycles_{side}")[-1]) for side in ("left", "center", "right") if len(getattr(r.data, f"cycles_{side}", ()))), default=0)
    return {OF[r.test][-1]: clean(last)} if last else {}


def written(test: str, name: str, data: bytes) -> Dict[str, float]:
    """The conditions and sizes at the top of a file, for the tests whose machines write them there."""
    headings, out = IN_FILE.get(test, {}), {}
    if not headings or Path(name).suffix.lower() != ".csv":
        return {}
    average = 1
    for row in csv.reader(StringIO("\n".join(data.decode("latin-1").splitlines()[:TOP]))):
        if not row:
            continue
        said = row[0].strip().rstrip(":").casefold()
        if said == "dimensions" and "Average" in row:
            average = row.index("Average")          # a beam is measured at several points
        key = next((k for h, k in headings.items() if said.startswith(h)), None)
        value = _number(row, average if key and key.endswith("_mm") else 1)
        if key and value is not None and (value > 0 or key == "temperature_c"):
            out.setdefault(key, value)
    return out


def _number(row: List[str], at: int) -> Optional[float]:
    try:
        value = float(row[at])
    except (IndexError, ValueError):
        return None                                 # blank, or a word such as "Sensor"
    return value if math.isfinite(value) else None
