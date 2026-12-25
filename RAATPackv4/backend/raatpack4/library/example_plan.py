"""What the two example mixes are made of (plan tasks 49 and 50): their machine files, the samples behind them, and what an engineer enters for each.

Everything here is made up. `scripts/make_example_data.py` makes the files in `example-data` from this list, and `examples.py` makes the mixes.

Mix A has every test, an aged group (LTOA) and APA runs at four air voids. Mix B is stiffer, more brittle and loses its bond with water:
its Hamburg runs strip, and one of them stops early.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Dict, Iterator, List, NamedTuple, Tuple

from ..added.air_voids import air_voids_pct, as_excel_shows, bulk_specific_gravity
from .labels import TABS

MIXES: Dict[str, Dict[str, Any]] = {
    "A": {"name": "Example Mix A", "project": "Example data", "mix_type": "9.5 mm surface course", "binder": "PG 64-22", "gmm": 2.473,
          "notes": "Made up, for the demo and for practice. It has every test, an aged group and APA runs at four air voids."},
    "B": {"name": "Example Mix B", "project": "Example data", "mix_type": "9.5 mm surface course", "binder": "PG 76-22", "gmm": 2.495,
          "notes": "Made up, for the demo and for practice. It is stiffer and more brittle than Example Mix A, and one of its Hamburg runs stopped early."}}
MADE_UP = "Example data, made up"            # inside every file

# ---------------------------------------------------------------------------
# the machine files
# ---------------------------------------------------------------------------
NAMES = {"ideal_ct": "IDEAL-CT", "htidt": "HT-IDT", "apa": "APA", "hamburg": "Hamburg", "scb": "SCB", "cold_scb": "Cold SCB", "dct": "DCT", "bond": "Bond", "beam": "Beam", "dynamic_modulus": "Dynamic Modulus"}
# What to choose and enter when a file is loaded. The sizes are the ones the files themselves name.
TEMPLATES = {"ideal_ct": "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", "bond": "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond", "scb": "MTS_TWSX_stroke_m_load_kN_-_SCB", "htidt": "SmartJIG_to_RAAT", "beam": "Default_-_Beam",
             "cold_scb": "MTS_TWSX_4-channel_stroke_m_load_N_-_Cold_SCB", "dct": "MTS_TWSX_4-channel_stroke_mm_load_kN_-_DCT"}
SIZES: Dict[str, Dict[str, float]] = {
    "ideal_ct": {"thickness_mm": 62, "diameter_mm": 150}, "htidt": {"thickness_mm": 62, "diameter_mm": 150}, "scb": {"thickness_mm": 50, "ligament_mm": 59},
    "cold_scb": {"thickness_mm": 25, "radius_mm": 75, "notch_mm": 15}, "dct": {"diameter_mm": 150, "thickness_mm": 50, "ligament_mm": 83}, "bond": {"diameter_mm": 150, "length_mm": 50},
    "beam": {"width_mm": 63, "height_mm": 50, "length_mm": 380}, "apa": {}, "hamburg": {}}
CONDITIONS: Dict[str, Dict[str, float]] = {
    "ideal_ct": {"temperature_c": 25, "speed_mm_min": 50}, "htidt": {"temperature_c": 44, "speed_mm_min": 50}, "scb": {"temperature_c": 25, "speed_mm_min": 50}, "cold_scb": {"temperature_c": -12},
    "dct": {"temperature_c": -12}, "bond": {"temperature_c": 25, "speed_mm_min": 50}, "beam": {"temperature_c": 20, "frequency_hz": 10, "strain": 600},
    "apa": {"temperature_c": 64, "hose_pressure_psi": 100, "wheel_load_lb": 100, "cycles": 8000}, "hamburg": {"temperature_c": 50, "wheel_load_lb": 158, "passes": 20000}}


@dataclass(frozen=True)
class Example:
    """One machine file, the numbers of the samples it tested and their air voids (%)."""
    mix: str
    test: str
    samples: Tuple[int, ...]
    air_voids: Tuple[float, ...]
    aged: bool = False
    run: int = 0                            # a wheel test, which holds several samples
    last_pass: int = 0                      # where a Hamburg run ends. Much before 17,400, version 2's estimate at 20,000 passes is of no use (D-2)
    temp_c: int = 0                         # of a Dynamic Modulus file

    @property
    def name(self) -> str:
        n = self.samples[0]
        if self.test == "dynamic_modulus":
            return f"Example {self.mix}_#{n}_{self.temp_c}C_Sum.csv"
        which = f"run {self.run}" if self.run else str(n)
        return f"Example {self.mix} {'LTOA ' if self.aged else ''}{NAMES[self.test]} {which}.{'csv' if self.test in ('htidt', 'beam') else 'xlsx'}"

    @property
    def path(self) -> Path:
        return Path(f"Example Mix {self.mix}") / NAMES[self.test] / self.name


def _each(mix: str, test: str, first: int, *air_voids: float, **more: Any) -> List[Example]:
    return [Example(mix, test, (first + i,), (va,), **more) for i, va in enumerate(air_voids)]


FILES: List[Example] = [
    *_each("A", "ideal_ct", 1, 6.5, 7.0, 7.7), *_each("A", "ideal_ct", 4, 6.6, 7.1, 7.6, aged=True), *_each("A", "htidt", 7, 6.8, 7.1, 7.5),
    *(Example("A", "apa", (8 + 2 * i, 9 + 2 * i), va, run=i) for i, va in enumerate([(4.1, 4.3), (5.4, 5.6), (7.0, 7.2), (8.3, 8.5)], 1)),
    *(Example("A", "hamburg", tuple(range(14 + 4 * i, 18 + 4 * i)), va, run=i, last_pass=20000) for i, va in enumerate([(6.6, 6.8, 6.9, 6.7), (7.0, 7.1, 6.9, 7.2), (7.3, 7.1, 7.4, 7.2)], 1)),
    *_each("A", "scb", 1, 6.3, 6.6, 7.0, 7.4), *_each("A", "scb", 5, 6.4, 6.7, 6.9, 7.3, aged=True), *_each("A", "cold_scb", 9, 6.5, 6.9, 7.2), *_each("A", "dct", 12, 6.4, 6.8, 7.3),
    *_each("A", "bond", 15, 6.7, 6.9, 7.2), *_each("A", "beam", 1, 6.6, 7.0, 7.4),
    *(Example("A", "dynamic_modulus", (n,), (va,), temp_c=t) for n, va in ((1, 6.7), (2, 7.0), (3, 7.2)) for t in (4, 20, 45)),
    *_each("B", "ideal_ct", 1, 6.6, 7.0, 7.5), *_each("B", "htidt", 4, 6.7, 7.0, 7.3),
    Example("B", "hamburg", (7, 8, 9, 10), (6.8, 7.0, 7.1, 6.9), run=1, last_pass=20000), Example("B", "hamburg", (11, 12, 13, 14), (7.2, 7.4, 7.3, 7.1), run=2, last_pass=17400),
    *_each("B", "scb", 1, 6.5, 6.8, 7.1, 7.3)]
BINDER = Path("Example Mix A") / NAMES["dynamic_modulus"] / "Example A binder G-star.xlsx"

# What an engineer enters for the Dynamic Modulus test, besides its files.
DYNAMIC: Dict[str, Any] = {"volumetrics": {"Gmm": 2.473, "Gsb": 2.7, "air_voids": 7.0, "ac_pct": 5.0}, "binder": {"method": "pg", "grade": "PG 64-22"},
                           "gradation": {"Gb": 1.03, "passing200": 5.0, "retained34": 0.0, "retained38": 12.0, "retained4": 40.0}}

# ---------------------------------------------------------------------------
# the samples, as the lab's table lists them
# ---------------------------------------------------------------------------
# For each test: the tab, the compacted sample and its volume (cm³), and the piece that is cut from it with its volume. APA, IDEAL-CT and HT-IDT samples are not cut.
SAMPLES: Dict[str, Tuple[str, str, float, str, float]] = {
    "ideal_ct": ("62", "62", 1096, "", 0), "htidt": ("62", "62", 1096, "", 0), "apa": ("62", "APA", 1325, "", 0), "hamburg": ("62", "62", 1096, "Hamburg", 1040),
    "scb": ("115", "115", 2032, "SCB/DCT", 442), "cold_scb": ("115", "115", 2032, "SCB/DCT", 221), "dct": ("115", "115", 2032, "SCB/DCT", 850), "bond": ("115", "115", 2032, "BOND", 884),
    "beam": ("beams", "Beam", 5060, "Beam Fatigue", 1197), "dynamic_modulus": ("170", "170", 3004, "AMPT", 1178)}
HEADINGS = [["Sample", "Sample", "Wt in Air", "Wt in Water", "SSD Water", "Water Temp", "Correction (k)", "Specific Gravity", "Specific Gravity", "Air Voids"],
            ["Type", "ID", "(grams)", "(grams)", "(grams)", "(°C)", "Factor", "(bulk, Gmb)", "(maximum, Gmm)", "(%)"]]
DECIMALS = (0, 0, 1, 1, 1, 1, 6, 3, 3, 1)               # of each column, as the lab's table shows them


class Weighed(NamedTuple):
    """One row of the table."""
    type: str
    number: int
    dry_g: float
    in_water_g: float
    surface_dry_g: float
    water_temp_c: float
    k: float
    gmb: float
    gmm: float
    air_voids_pct: float


def tested(e: Example) -> str:
    """The type of the samples that a file tested: "LTOA SCB/DCT"."""
    _, whole, _, piece, _ = SAMPLES[e.test]
    return "LTOA " * e.aged + (piece or whole)


def weighed(mix: str, tab: str) -> List[Weighed]:
    """The samples on one sheet of a mix: the compacted ones, and then those that were cut from them."""
    whole, cut = {}, {}
    for e in FILES:
        place, compacted, volume, piece, smaller = SAMPLES[e.test]
        if (e.mix, place) != (mix, tab):
            continue
        for number, voids in zip(e.samples, e.air_voids, strict=True):
            if piece:                       # the outside, which has the most air voids, is cut off
                cut[number] = _weigh(mix, tab, tested(e), number, smaller, voids)
                voids = round(voids + random.Random(f"{mix} {tab} {number}").choice((0.5, 0.6, 0.7, 0.8)), 1)
            whole[number] = _weigh(mix, tab, "LTOA " * e.aged + compacted, number, volume, voids)
    return [*whole.values(), *cut.values()]


def _weigh(mix: str, tab: str, name: str, number: int, volume: float, voids: float) -> Weighed:
    """Weights, to 0.1 g, that give these air voids. The scatter is always the same for the same sample.

    Never change these for samples that people may already have: an example sample is recognised by its weights (examples.py).
    """
    some, gmm = random.Random(f"{mix} {tab} {name} {number}"), MIXES[mix]["gmm"]
    gmb = gmm * (1 - voids / 100)
    dry = round(volume * some.uniform(0.99, 1.01) * gmb, 1)
    surface_dry = round(dry + volume * voids * some.uniform(0.0003, 0.0008), 1)
    in_water = round(surface_dry - dry / gmb, 1)
    real = bulk_specific_gravity(dry, surface_dry, in_water, 1.0)
    return Weighed(name, number, dry, in_water, surface_dry, 25.0, 1.0, as_excel_shows(real, 3), gmm, as_excel_shows(air_voids_pct(real, gmm), 1))


def sheet(mix: str, tab: str) -> List[List[Any]]:
    """One sheet as the lab writes it: a title, the headings, a type only where it changes, and the average of everything at the end."""
    rows, above, out = weighed(mix, tab), "", []
    if not rows:
        return []
    for r in rows:
        out.append(["" if r.type == above else r.type, *r[1:]])
        above = r.type
    end = [[name, *[""] * 6, *(as_excel_shows(of([r[c] for r in rows]), DECIMALS[c]) for c in (7, 8, 9))] for name, of in (("Average", mean), ("Std Dev", stdev))]
    return [[f"{MIXES[mix]['name']}, {TABS[tab]}. {MADE_UP}"], *HEADINGS, *out, [], *end]


def sheets(mix: str) -> Iterator[Tuple[str, List[List[Any]]]]:
    """The tabs that a mix has samples in, each with its sheet."""
    return ((tab, rows) for tab in TABS if (rows := sheet(mix, tab)))


def table_path(mix: str) -> Path:
    """Where the table is that has these sheets, to practise pasting with."""
    return Path(f"Example Mix {mix}") / f"Example {mix} air void table.xlsx"


def copied(rows: List[List[Any]]) -> str:
    """What Excel puts on the clipboard for a sheet: every number as it is shown."""
    def shown(value: Any, decimals: int) -> str:
        return f"{value:.{decimals}f}" if isinstance(value, float) else str(value)
    return "".join("\t".join(shown(v, d) for v, d in zip([*row, *[""] * (len(DECIMALS) - len(row))], DECIMALS)) + "\n" for row in rows)
