"""Make the example machine files: made-up tests in the machines' own formats, for the demo and for practice.

    python -m scripts.make_example_data [folder]          the folder is ../example-data if none is given

Nothing here was measured. Every curve is a formula with a little scatter, and no reading, name or date comes from a real test. The scatter
starts from SEED and the name of the file, so the same settings always make the same files. Only the layout follows the real machines.

Which files there are, and which samples they tested, is in raatpack4/library/example_plan.py.
"""
from __future__ import annotations

import io
import re
import sys
import zipfile
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from raatpack4 import config
from raatpack4.library import example_plan
from raatpack4.library.example_plan import BINDER, CONDITIONS, FILES, MADE_UP, NAMES, SIZES, TEMPLATES, Example  # noqa: F401  (the tests take some of them from here)
from raatpack4.library.files import fingerprint
from raatpack4.library.labels import TABS

SEED = 49                                   # never change it: people may have the files already
FOLDER = config.EXAMPLES
FIRST_DAY = datetime(2026, 1, 12, 9, 0, 0)

# How the two mixes behave, at 7 % air voids. An aged sample is stronger and more brittle.
MIX = {"A": {"strength": 1.0, "brittle": 1.0, "rut": 1.0, "strips_at": 0}, "B": {"strength": 1.3, "brittle": 1.75, "rut": 1.05, "strips_at": 9000}}
AGED = {"strength": 1.2, "brittle": 1.55}


class Made:
    """The made-up properties of one file: its mix, its ageing and its air voids, with scatter that is always the same for the same name."""

    def __init__(self, e: Example):
        self.e, self.random = e, np.random.default_rng([SEED, zlib.crc32(e.name.encode())])
        voids, aged = sum(e.air_voids) / len(e.air_voids) - 7, AGED if e.aged else {}
        self.strength = MIX[e.mix]["strength"] * aged.get("strength", 1) * np.exp(-0.06 * voids) * self.about(1, 0.03)
        self.brittle = MIX[e.mix]["brittle"] * aged.get("brittle", 1) * np.exp(-0.06 * voids) * self.about(1, 0.05)
        self.day = FIRST_DAY + timedelta(days=int(self.random.integers(0, 40)), minutes=int(self.random.integers(0, 400)))

    def about(self, value: float, part: float) -> float:
        """The value with scatter: usually within `part` of it, and never more than twice that."""
        return value * (1 + part * float(np.clip(self.random.standard_normal(), -2, 2)))

    def noise(self, n: int, size: float) -> np.ndarray:
        return size * self.random.standard_normal(n)


def _hump(d: np.ndarray, at: float, before: float, after: float) -> np.ndarray:
    """A load from 0 to 1 at the displacement `at` and back towards 0. A larger `after` falls faster."""
    u = np.maximum(d, 0) / at
    return (u * np.exp(1 - u)) ** np.where(u < 1, before, after)


def _until(y: np.ndarray, load: float) -> int:
    """How many readings there are when the machine stops: the first one under this load after the peak."""
    top = int(np.argmax(y))
    under = np.flatnonzero(y[top:] < load)
    return top + int(under[0]) + 1 if len(under) else len(y)


# ---------------------------------------------------------------------------
# the press with a TWSX controller: IDEAL-CT, SCB, Cold SCB, DCT and Bond
# ---------------------------------------------------------------------------

def ideal_ct(m: Made) -> bytes:
    t = np.arange(0, 40, 0.01)
    d = t * 50 / 60
    load = 17.5 * m.strength * _hump(d, 3.8 * m.brittle ** -0.25, 1.0, 3.3 * m.brittle ** 0.9)
    n = _until(load, 0.06)
    return _twsx(m, ["STROKE", "LOAD"], ["mm", "kN"], t[:n] + 8.2, [58.4 - d[:n] + m.noise(n, 0.002), -0.3 - load[:n] + m.noise(n, 0.012)])


def scb(m: Made) -> bytes:
    t = np.arange(0, 20, 0.01)
    d = t * 50 / 60
    load = 2.9 * m.strength * (0.985 * _hump(d, 1.75 * m.brittle ** -0.25, 1.9, 7 * m.brittle ** 1.2) + 0.015 * _hump(d, 2.6, 2, 1))
    n = min(_until(load, 0.03), 900)
    return _twsx(m, ["STROKE", "LOAD"], ["m", "kN"], t[:n] + 7.5, [-(6.4 + d[:n] + m.noise(n, 0.001)) / 1000, -0.13 - load[:n] + m.noise(n, 0.003)])


def bond(m: Made) -> bytes:
    t = np.arange(0, 14.6, 0.01)
    d = t * 50 / 60
    top, rest = 17.5 * m.strength, m.about(0.6, 0.04)
    load = top * np.where(d < 2.3, _hump(d, 2.3, 1.0, 1), rest + (1 - rest) * _hump(d, 2.3, 1, 3.2))
    n = len(t)
    return _twsx(m, ["STROKE", "LOAD"], ["mm", "kN"], t + 10.6, [-5.6 - d + m.noise(n, 0.002), -0.5 - load + m.noise(n, 0.02)])


def cold_scb(m: Made) -> bytes:
    t = np.arange(0, 3000, 0.5)
    d, peak_at = t * 0.0006, m.about(0.3, 0.04)
    load = 3000 * m.strength * np.where(d < peak_at, _hump(d, peak_at, 1.25, 1), np.exp(-(d - peak_at) / m.about(0.135, 0.05)))
    n = _until(load, 330)
    return _twsx(m, ["STROKE", "LOAD", "cod gage"], ["m", "N", "mm"], t[:n] + 66.4,
                 [(83.03 - d[:n] + m.noise(n, 0.0004)) / 1000, -290 - load[:n] + m.noise(n, 6), -0.0034 - t[:n] * 0.0005 + m.noise(n, 0.0002)], again=n // 3)


def dct(m: Made) -> bytes:
    t = np.arange(0, 400, 0.04)
    opening, peak_at = t * 0.017, m.about(0.13, 0.05)
    load = 2.7 * m.strength * np.where(opening < peak_at, _hump(opening, peak_at, 1.1, 1), 0.72 * np.exp(-(opening - peak_at) / m.about(0.5, 0.05)) + 0.28 * np.exp(-(opening - peak_at) / 1.6))
    n = _until(load, 0.12)
    stroke = 52.3 + 1.4 * (1 - np.exp(-t[:n] / 6)) + 0.0116 * t[:n]
    return _twsx(m, ["STROKE", "LOAD", "cod gage"], ["mm", "kN", "mm"], t[:n] + 97, [stroke + m.noise(n, 0.003), 0.05 + load[:n] + m.noise(n, 0.004), -0.132 + opening[:n] + m.noise(n, 0.0006)])


def _twsx(m: Made, channels: Sequence[str], units: Sequence[str], time: np.ndarray, columns: Sequence[np.ndarray], again: int = 0) -> bytes:
    """The controller's file, saved as a workbook. With `again`, its headings are repeated after so many readings, as in the Cold SCB files."""
    test = NAMES[m.e.test]
    ends = m.day + timedelta(seconds=int(time[-1]) + 1)
    heads = lambda: [["DRP Process Data", None, None, None, None, None, "Time:", _digits(time[-1] + 0.1)], ["Time", *channels], ["Sec", *units]]      # noqa: E731
    readings = [[_digits(v) for v in row] for row in zip(time, *columns)]
    closing = [r for how, at in (("Stopped", 0.1), ("Reset", 6.4)) for r in (
        [], [], ["Test Control", None, None, how, None, None, "Time:", _digits(time[-1] + at)], [None, "Calendar Time:", None, ends + timedelta(seconds=int(at))], [None, "Total Counters:"], [None, None, "Axial", None, 0])]
    rows = [["TWSX|.|/|:|1|0|0|E|2|A"], ["Test Control", None, None, "Started", None, None, "Time:", 0.0117], [None, "Calendar Time:", None, m.day], [None, "File Name:", None, f"C:\\TS2\\twsx\\Example\\{test}.000"],
            [None, "Procedure Name:", None, MADE_UP], [None, "Operator:", None, "Example"], [None, "Teststar Config:", None, f"C:\\TS2\\config\\Example\\{test}.tcc"], [], *heads(),
            *(readings[:again] + [[], [], *heads()] + readings[again:] if again else readings), *closing]
    return _workbook([(Path(m.e.name).stem, rows)])


# ---------------------------------------------------------------------------
# HT-IDT: the Smart Jig's own file
# ---------------------------------------------------------------------------

def htidt(m: Made) -> bytes:
    size, t = SIZES["htidt"], np.arange(0, 40, 0.01)
    rate = t * 50 / 60
    d = np.maximum(rate * 1.05 + 0.02 * np.sin(rate), 0)
    top = 185 * m.strength ** 1.4 * np.pi * size["diameter_mm"] * size["thickness_mm"] / 2e6         # kN, from a strength in kPa
    load = 0.2 + (top - 0.2) * _hump(d, 3.0, 1.0, 1.0)
    load[np.argmax(load):] = top * _hump(d, 3.0, 1.0, 2.2 * m.brittle ** 0.5)[np.argmax(load):]
    n = _until(load, 0.1)
    load = np.round(load + m.noise(len(t), 0.004), 2)
    single = lambda v: format(float(np.float32(v)), ".15g")              # noqa: E731   the jig writes numbers of single precision
    head = ["InstroTek®,Smart Loader©,EXAMPLE,", ",,,", f"Project ID:,{MADE_UP.replace(',', '')},,", f"Sample ID:,{m.e.samples[0]},,", "Technician:,Example,,", f"Date:,'{_us(m.day)},,", "Max Specific Gravity:,,,", "Voids:,,,", "AC:,,,",
            f"Temperature:,{CONDITIONS['htidt']['temperature_c']},,", "Frequency:,,,", "Rate:,Sensor,,", "Start Load:,0.200,,", "Stop Reduction:,0.1 kN,,", f"Thickness:,{size['thickness_mm']},,", f"Diameter:,{size['diameter_mm']},,", ",,,",
            "Time (Seconds),Load (kN),Displacement (mm),Constant Rate (mm)"]
    rows = [f"{t[i]:.3f},{single(load[i])},{single(d[i])},{single(rate[i])}" for i in range(n)]
    return "\n".join([*head, *rows, "EXAMPLE,,,", ""]).encode()


# ---------------------------------------------------------------------------
# Beam Fatigue: the UTS015 program
# ---------------------------------------------------------------------------

def beam(m: Made) -> bytes:
    size, strain = SIZES["beam"], CONDITIONS["beam"]["strain"]
    cycles = [10]
    while cycles[-1] < 1_000_000:
        cycles.append(cycles[-1] + max(10, 10 * round(cycles[-1] * 0.0004)))
    N = np.array(cycles, float)
    life = m.about(190_000, 0.08) * m.brittle ** -1.5
    S = 5200 * m.strength * (0.8 + 0.2 * np.exp(-(N / 2500) ** 0.45)) * np.exp(-0.42 * N / life) / (1 + (N / life / 1.25) ** 7)
    S = S * (1 + m.noise(len(N), 0.003))
    n = int(np.flatnonzero(S < 0.3 * S[4])[0]) + 1
    N, S = N[:n], S[:n]
    eps = strain + m.noise(n, 0.4)
    stress = S * eps / 1000                                                  # kPa
    phase = 24 + 9 * N / N[-1] + m.noise(n, 0.15)
    energy = np.pi * stress * eps * 1e-6 * np.sin(np.radians(phase))
    total = np.cumsum(energy * np.diff(N, prepend=0)) / 1000
    force = stress * size["width_mm"] * size["height_mm"] ** 2 / 355.5e6     # kN, with the supports 355.5 mm apart
    warm = 20 + 0.1 * np.round(m.noise(n, 0.6))
    rows = [f"{N[i]:.0f},{stress[i]:.2f},{eps[i]:.2f},{S[i]:.2f},{S[i] * 1.0635:.2f},{phase[i]:.2f},{energy[i]:.5f},{total[i]:.5f},{warm[i]:.1f},{warm[i]:.1f},{force[i]:.6f},{0.52 * force[i]:.6f},{-0.48 * force[i]:.6f},"
            f"{eps[i] * 5.447e-4 * 49.41 / size['height_mm']:.6f},{eps[i] * 1.2245e-4:.6f},{-eps[i] * 1.5e-4:.6f}" for i in range(n)]
    seconds = int(N[-1] / 10)
    average = lambda v: ",".join([f"{v:g}"] * 5 + ["", f"{v:g}", "0"])       # noqa: E731
    w, h, length = size["width_mm"], size["height_mm"], size["length_mm"]
    top = ["UTS015 2.04 Beam Fatigue Test", f"Archive File,C:\\IPCglobal UTS\\015 Beam Fatigue Test\\Data\\Example\\{Path(m.e.name).stem}.D015", "Test method,AASHTO Designation: T 321-03 Determining the Fatigue Life of Compacted Hot-Mix Asphalt (HMA) Subjected to Repeated Flexural Bending",
           "Project,Example", "Operator,Example", f"Comments,{MADE_UP}", "", "Specimen Information", "*" * 20, f"Identification,{Path(m.e.name).stem}", "", " Dimensions,Point 1,Point 2,Point 3,Point 4,Point 5,Point 6,Average,Std Dev.",
           f" Width (mm),{average(w)}", f" Height (mm),{average(h)}", f" Length (mm),{length},,,,,,{length},0", "", f"Cross-sectional area (mm²),{w * h:.1f}", f"Volume (mm³),{w * h * length:.0f}", "", "Conditioning time,", "", f"Comments/Properties,{m.e.air_voids[0]}% A.V.",
           "", "", "", "TEST PARAMETERS", "Control mode,Strain (On-specimen LVDT)", "Waveshape,Sinusoidal", "Loading pulse width (msec),100", f"Loading frequency (Hz),{CONDITIONS['beam']['frequency_hz']}", f"Peak to peak tensile strain (µ\x80),{strain}",
           "Initial stiffness calculated at cycle number,50", "Default Poisson ratio,0.4", "Termination stiffness (% of Initial Stiffness),30", "Maximum number of test cycles,100000000", "", "TEST DATA", f"Start date and time,{_long(m.day)}",
           f"Loading time (hh:mm:ss),{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}", f"Cycle count,{N[-1]:.0f}", "",
           "Cycle,Maximum Tensile stress,Maximum tensile strain,Flexural stiffness,Modulus of elasticity,Phase angle,Dissipated energy,Cumulative dissipated energy,Core temperature,Surface temperature,Applied load,Maximum load,Minimum load,Beam deflection,Maximum LVDT,Minimum LVDT",
           ",(kPa),(µ\x80),(MPa),(MPa),(deg),(kPa),(MPa),(°C),(°C),(kN),(kN),(kN),(mm),(mm),(mm)"]
    return _lines([*top, *rows], 16)


# ---------------------------------------------------------------------------
# Dynamic Modulus: the AMPT's summary files and a binder workbook
# ---------------------------------------------------------------------------

def dynamic_modulus(m: Made) -> bytes:
    temp = m.e.temp_c
    f = np.array([25, 10, 5, 1, 0.5, 0.1] + ([0.01] if temp == 45 else []))
    reduced = np.log10(f) + 10430 * (1 / (temp + 273.15) - 1 / 293.15)       # moved to 20 °C
    x = np.exp(-1.1 - 0.55 * reduced)
    # The scatter of a specimen is the same at every temperature, so that its master curve is smooth.
    specimen = np.random.default_rng([SEED, m.e.samples[0]]).normal(0, 0.06) - 0.05 * (m.e.air_voids[0] - 7)
    modulus = 10 ** (1.6 + 2.8 / (1 + x)) * np.exp(specimen) * (1 + m.noise(len(f), 0.02))
    phase = 90 * 2.8 * 0.55 * x / (1 + x) ** 2 + m.noise(len(f), 0.15)
    pad = lambda cells: ",".join([*cells, *[""] * (8 - len(cells))])         # noqa: E731
    line = lambda name, v, d: f" {name}," + pad([f"{a:.{d}f}" for a in v])   # noqa: E731
    who = Path(m.e.name).stem.removesuffix("_Sum")
    rows = ["Test Information", "*" * 16, "Project name,Example", "Operator name,Example", f"Target test temperature,{temp}", "Target confining stress,0", "Average dynamic strain range from 85 to 115 micro-strain", "Contact stress,5", f"Initial modulus,{round(modulus[1], -2):.0f}",
            "Axial gauge length,70", f"Comments,{temp}C", f",{MADE_UP.split(',')[0]}", ",Made up", ",", f",SAMPLE #{m.e.samples[0]}", f",{m.e.air_voids[0]}% AV", "", " Specimen information ", "*" * 20, f"Identification,{who}", "",
            " Dimensions,Point 1,Point 2,Point 3,Point 4,Point 5,Point 6,Average,Std Dev.", " Diameter (mm),100,,,,,,100,", " Height (mm),150,,,,,,150,", "", "Cross-sectional area (mm²),7854.0", "", "Conditioning time,0", "", f"Properties/Comments,{temp}C", "", ",HMA", ",",
            f",SAMPLE #{m.e.samples[0]}", ",", "", "*" * 9, f"Test date and time,{m.day:%a}, {m.day:%b} {m.day.day},{m.day.year}, {m.day:%I:%M %p}", "Test results summary", "," + pad([f"{v:g} Hz" for v in f]),
            line("Dynamic modulus (MPa)", modulus, 4), line("Phase angle (Degrees)", phase, 2), line("Average temperature  (°C)", temp + np.round(m.noise(len(f), 0.05), 1), 1), line("Average confining pressure  (kPa)", np.full(len(f), 0.2), 1),
            line("Average micro-strain", 98 + np.round(m.noise(len(f), 2)), 0), line("Load drift (%)", m.noise(len(f), 0.3), 1), line("Load standard error (%)", 1 + 0.4 * np.log10(f) / 1.4, 1), line("Average deformation drift (%)", -20 + m.noise(len(f), 4), 1),
            line("Average deformation standard error (%)", 3 + 0.5 * np.log10(f), 1), line("Deformation uniformity (%)", 18 + m.noise(len(f), 0.4), 1), line("Phase uniformity (Degrees)", np.full(len(f), 0.5), 1), "," + pad([f"{v * 6.89476:.4f}" for v in modulus])]
    return _lines(rows, 9)


def binder() -> bytes:
    """The stiffness of the binder at the three test temperatures, for the Hirsch curves: temperature (°F), frequency (Hz) and G* (psi)."""
    rows: List[List[Any]] = [["Target Temp", "Freq", "G* "], ["F", "(hz)", "(psi)"]]
    for temp_f in (39, 68, 113):
        c = (temp_f - 68) / 1.8
        for f in (25, 10, 5, 1, 0.5, 0.1):
            reduced = f * 10 ** (-19 * c / (145 + c))
            rows.append([temp_f, f, _digits(145038 * (1 + (40 / reduced) ** 0.158) ** (-1 / 0.158))])
    return _workbook([("Hirsch", rows)])


# ---------------------------------------------------------------------------
# the wheel testers: APA and Hamburg
# ---------------------------------------------------------------------------
STEP = 0.01464                              # mm between two readings of the depth gauges
POINTS = ("1", "2", "3", "4", "5")


def apa(m: Made) -> bytes:
    """Two samples, one under the left and one under the right wheel. The middle wheel is not used."""
    n = np.arange(1, 8001, dtype=float)
    wheels = [_points(m, 3.1 * MIX[m.e.mix]["rut"] * np.exp(0.13 * (va - 7)) * m.about(1, 0.03) * (n / 8000) ** m.about(0.42, 0.03), (0, 1, 3, 4)) for va in m.e.air_voids]
    return _wheel_file(m, n, {"Left": wheels[0], "Right": wheels[1]}, center=True)


def hamburg(m: Made) -> bytes:
    """Two samples under each wheel. A mix that strips loses its bond after so many passes, and the rut then grows faster and faster."""
    n, strips_at = np.arange(2, m.e.last_pass + 1, 2, dtype=float), MIX[m.e.mix]["strips_at"]
    wheels = []
    for va in (m.e.air_voids[:2], m.e.air_voids[2:]):
        size = MIX[m.e.mix]["rut"] * np.exp(0.13 * (sum(va) / 2 - 7)) * m.about(1, 0.05)
        rut = 0.148 * size * n ** 0.33
        if strips_at:
            rut = rut + 0.17 * size ** 2 * (np.maximum(n - m.about(strips_at, 0.04), 0) / 1000) ** 1.45
        wheels.append(_points(m, rut, (1, 2, 3)))
    return _wheel_file(m, n, {"Left": wheels[0], "Right": wheels[1]}, center=False)


def _points(m: Made, rut: np.ndarray, used: Sequence[int]) -> np.ndarray:
    """The depth at the five places along the wheel's path that the machine reads. The ones over no sample stay at zero."""
    out = np.zeros((len(rut), 5))
    for k in used:
        out[:, k] = np.maximum(np.round((rut * m.about(1, 0.03) + m.noise(len(rut), 0.006)) / STEP) * STEP, 0)
    return out


def _wheel_file(m: Made, n: np.ndarray, wheels: Dict[str, np.ndarray], center: bool) -> bytes:
    sides = ("Left", "Center", "Right") if center else ("Left", "Right")
    at = {"Left": 1, "Center": 7, "Right": 13}                               # the column of each stroke count, from 0
    average = {"Left": 22, "Center": 23, "Right": 24}
    step, warm = int(n[1] - n[0]), CONDITIONS[m.e.test]["temperature_c"]
    blank: List[Any] = [None] * 25
    head = blank.copy()
    head[0], head[19:22] = 1, ["Cabin Temp", "Water Temp", "Add Stroke"]
    for side in sides:
        gap = "" if side == "Center" else " "
        head[at[side]:at[side] + 6] = [f"{side} Stroke Count", f"{side} Depth Value {gap}1", *(f"{side} Depth Value {p}" for p in POINTS[1:])]
        head[average[side]] = f"{side[0]} Avg"

    def row(count: float, depths: Dict[str, Sequence[float]], cabin: float, water: float) -> List[Any]:
        r = blank.copy()
        r[0], r[19:22] = 0, [cabin, water, int(count)]
        for side in sides:
            depth = [round(float(v), 5) for v in depths.get(side, (0,) * 5)]
            on = [v for v in depth if v]
            r[at[side]:at[side] + 6] = [int(count) if side in depths or not depths else 0, *depth]
            r[average[side]] = round(sum(on) / len(on), 6) if on else 0
        return r
    cabin, water = (np.round(warm - drop + 0.4 * np.sin(n / 300 + drop), 1).tolist() for drop in ((0, 18) if center else (12, 0)))
    raw = [head, row(0, {}, cabin[0], water[0]), row(0, {}, cabin[0], water[0])]
    raw += [row(n[i], {s: w[i] for s, w in wheels.items()}, cabin[i], water[i]) for i in range(len(n))]
    raw += [row(n[-1] + step, {s: (0,) * 5 for s in wheels}, cabin[-1], water[-1]), row(0, {}, cabin[-1], water[-1])]
    speed = "RUTTING TEST DATA SHEET (60 Cycles Per Minute)" if center else "MOISTURE DAMAGE TEST DATA SHEET (Hamburg Type Wheels @ 50 Passes Per Minute)"
    sheet = [[None, speed], [], [None, "Project No.", "Example", None, "Test No.", m.e.run, None, None, "Temperature", warm], [None, "Mix ID No.", f"Example Mix {m.e.mix}", None, "Test Date", m.day], [None, "Mix Type", MADE_UP, None, "Data File", Path(m.e.name).stem],
             [None, "Mold Type", None, None, "Operator", "Example"], [None, "Sample IDs", ", ".join(map(str, m.e.samples)), None, None, None, None, "% Air Void", ", ".join(map(str, m.e.air_voids))]]
    return _workbook([("RutChart", [[None] * 8 + ["Rut Chart"], [None, MADE_UP]]), ("RawData", raw), ("DataSheet", sheet)])


# ---------------------------------------------------------------------------
# writing
# ---------------------------------------------------------------------------

def _digits(v: float) -> float:
    """Six digits, as the machines write them. It also hides the last bits, in which two kinds of computers can differ."""
    return float(f"{v:.6g}")


def _us(day: datetime) -> str:
    return f"{day.month}/{day.day}/{day.year} {day.hour % 12 or 12}:{day:%M:%S %p}"


def _long(day: datetime) -> str:
    return f"{day:%A}, {day:%B} {day.day},{day.year}, at  {day.hour % 12 or 12}:{day:%M:%S %p}"


def _lines(rows: Iterable[str], columns: int) -> bytes:
    """A file of the IPC programs: every line has the same number of commas, and signs such as ° are one byte."""
    return "".join(r + "," * (columns - 1 - r.count(",")) + "\r\n" for r in rows).encode("latin-1")


def _workbook(sheets: Sequence[Tuple[str, Iterable[Sequence[Any]]]]) -> bytes:
    """An Excel file without the time it was made, so that it is the same every time."""
    book = openpyxl.Workbook(write_only=True)
    book.properties.creator, book.properties.created = MADE_UP, FIRST_DAY
    for title, rows in sheets:
        ws = book.create_sheet(title[:31])
        for r in rows:
            ws.append(r)
    return _packed(book)


def _packed(book: openpyxl.Workbook) -> bytes:
    made, out = io.BytesIO(), io.BytesIO()
    book.save(made)
    with zipfile.ZipFile(made) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>" + FIRST_DAY.strftime("%Y-%m-%dT%H:%M:%SZ").encode(), data)
            new.writestr(zipfile.ZipInfo(name, (2026, 1, 12, 9, 0, 0)), data, zipfile.ZIP_DEFLATED, 9)
    return out.getvalue()


MAKE = {"ideal_ct": ideal_ct, "scb": scb, "bond": bond, "cold_scb": cold_scb, "dct": dct, "htidt": htidt, "beam": beam, "dynamic_modulus": dynamic_modulus, "apa": apa, "hamburg": hamburg}


def make(e: Example) -> bytes:
    return MAKE[e.test](Made(e))


def everything() -> Iterable[Tuple[Path, bytes]]:
    for e in FILES:
        yield e.path, make(e)
    yield BINDER, binder()
    for mix in example_plan.MIXES:
        yield example_plan.table_path(mix), air_void_table(mix)


def air_void_table(mix: str) -> bytes:
    """The samples of a mix in the lab's own table, one sheet for each size, to practise pasting with."""
    book = openpyxl.Workbook()
    book.remove(book.active)
    book.properties.creator, book.properties.created = MADE_UP, FIRST_DAY
    for tab, rows in example_plan.sheets(mix):
        ws = book.create_sheet(TABS[tab])
        for r, row in enumerate(rows, 1):
            for c, value in enumerate(row, 1):
                if value != "":
                    cell = ws.cell(row=r, column=c, value=value)
                    cell.font = Font(name="Arial", size=10, bold=r <= 3 or c == 1)
                    if r > 1:
                        cell.alignment = Alignment(horizontal="center", wrap_text=r <= 3)
                    if isinstance(value, float):
                        cell.number_format = "0." + "0" * example_plan.DECIMALS[c - 1]
        for c, wide in enumerate((16, 9, 11, 12, 11, 12, 14, 15, 17, 10), 1):
            ws.column_dimensions[get_column_letter(c)].width = wide
        ws.freeze_panes = "A4"
    return _packed(book)


def remember(paths: Iterable[Path], known: Path = config.EXAMPLE_FILES) -> None:
    """Add the fingerprints of new example files to the list that the program recognises them by. An old line is never taken out."""
    old = known.read_text(encoding="utf-8").splitlines() if known.exists() else []
    here = {line.split()[0] for line in old}
    new = [f"{sha256}  {p.name}" for p in paths if (sha256 := fingerprint(p.read_bytes())) not in here]
    known.write_text("\n".join([*old, *new]) + "\n", encoding="utf-8", newline="\n")


def write(folder: Path) -> List[Path]:
    out = []
    for path, data in everything():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
        out.append(folder / path)
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER
    made = write(target)
    if target == FOLDER:
        remember(made)
    print(f"{len(made)} files in {target}, {sum(p.stat().st_size for p in made) / 1e6:.1f} MB")
