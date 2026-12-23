"""Build the zip that runs version 2's original calculations in MATLAB.

    cd RAATPackv4/backend
    .venv/bin/python ../matlab-check/make_inputs.py

It writes matlab-check/raatpack-matlab-check.zip. Version 2's files go in unchanged. Dynamic Modulus
has no calculation file, so its lines are copied, unchanged, out of version 2's screen code (LIFTED).
Every check comes from version 4's own run of the same thing, so the two can be compared later.
"""
from __future__ import annotations

import csv
import hashlib
import re
import shutil
import sys
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import numpy as np
import openpyxl
from scipy.io import savemat

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
V2 = REPO / "RAATPack_v2"
sys.path.insert(0, str(HERE.parent / "backend"))

from scripts import verify_engine as verify  # noqa: E402  (also makes version 3's sample list importable)
from raatpack4.engine import run, run_dm  # noqa: E402
from raatpack4.engine.equations import dynamic_modulus as dm  # noqa: E402
from raatpack4.engine.io import ampt  # noqa: E402
from raatpack4.engine.io.templates import parse_template_workbook  # noqa: E402

NAME = "raatpack-matlab-check"

ORIGINALS = (
    "APA/APAfinder.m", "APA/APAopen.m", "BEAM/Beamfinder.m", "BEAM/beam_opener.m",
    "Bond Strength/BondStrfinder.m", "Cold SCB/ColdSCBfinder.m", "Cold SCB/ColdSCBopen.m",
    "Common Files/file_opener.m", "DCT/DCTfinder.m", "DCT/DCTopen.m", "HAM/HAMfinder.m", "HAM/HAMopen.m",
    "HTIDT/IDTStrfinder.m", "IDEAL-CT/CTIndexfinder.m", "SCB/FIfinder.m", "SCB/SCBopen.m",
    "Dynamic Modulus/sseval.m", "Dynamic Modulus/sseval_exp.m", "Dynamic Modulus/sseval_Hirsch_EA.m",
    "Dynamic Modulus/sseval_Hirsch_VTS.m", "Dynamic Modulus/sseval_VTS.m", "Dynamic Modulus/sseval_Witczak.m",
)

# ---------------------------------------------------------------------------
# Dynamic Modulus: the lines copied out of version 2's screen code
# ---------------------------------------------------------------------------

SCREEN_CODE = V2 / "Dynamic Modulus" / "DynamicModulus.m"
HIRSCH_FILE = "Hirsch Input File.xlsx"

# function to write -> first line, last line, and which of its variables to save as well
LIFTED: Dict[str, Tuple[int, int, Tuple[str, ...]]] = {
    "dm_volumetrics": (793, 814, ("Gmb", "Pc", "PI", "PII")),
    "dm_binder_dsr": (1270, 1301, ("viscosity_DSR", "rsq")),
    "dm_binder_grade": (1337, 1411, ("A", "VTS")),
    "dm_binder_penetration": (1436, 1465, ("viscosity_penn", "rsq")),
    "dm_binder_rotational": (1483, 1511, ("viscosity_rotational", "rsq")),
    "dm_average": (4554, 5231, ("basefreq", "cov_E", "rsq_sample1", "rsq_sample2", "rsq_sample3",
                                "fit_sample1", "fit_sample2", "fit_sample3")),
    "dm_master_curves": (5449, 6370, ("p", "fit_sample1", "rsq_sample1")),     # the phase-angle fit
    "dm_hirsch": (6804, 6828, ()),
}

# What stands in for each screen function the lines call.
SCREEN = {
    "get": "@screen_value",
    "guidata": "@save_screen",
    "uigetfile": f"@(varargin) deal('{HIRSCH_FILE}', handles.PathName)",
    **{name: "@(varargin) []" for name in ("set", "plot", "scatter", "xlabel", "ylabel", "title", "legend",
                                           "loglog", "axis", "hold", "cla", "findall", "waitbar", "close")},
}
START, END = "% ---- version 2 starts here", "% ---- version 2 ends here"


def version_2_lines(first: int, last: int) -> List[str]:
    return SCREEN_CODE.read_text(encoding="latin-1").split("\n")[first - 1:last]


def lifted_function(name: str) -> str:
    first, last, saved = LIFTED[name]
    lines = version_2_lines(first, last)
    used = [s for s in SCREEN if re.search(rf"\b{s}\b\s*[(;]", "\n".join(lines))]
    return "\n".join([
        f"function [handles, out] = {name}(handles, hObject)",
        f"% Lines {first} to {last} of version 2's DynamicModulus.m, unchanged, between the two marks.",
        "% Written by make_inputs.py. The names just below stand in for version 2's screen.",
        *(f"{s} = {SCREEN[s]};" for s in used),
        START, *lines, END,
        "out = struct();", *(f"out.{v} = {v};" for v in saved),
        "end", ""])


def blank_screen() -> str:
    """Every box, table and button the lifted lines look at, all empty."""
    text = "\n".join("\n".join(version_2_lines(a, b)) for a, b, _ in LIFTED.values())
    items = sorted(set(re.findall(r"handles\.((?:uitable|edit|text|checkbox|radiobutton|popupmenu|axes|uibuttongroup)\d+|\w+panel)", text)))
    return "\n".join([
        "function screen = blank_screen()",
        "% Written by make_inputs.py: the parts of version 2's screen that the lifted lines use, all empty.",
        "item = struct('Data', [], 'String', '', 'Value', 0, 'SelectedObject', struct('Tag', ''));",
        "screen = struct();", *(f"screen.{i} = item;" for i in items), "end", ""])


def binder_grades() -> List[str]:
    """The grades in version 2's own table, in its order."""
    first, last, _ = LIFTED["dm_binder_grade"]
    names = re.findall(r"^\s*\{'([^']+?)\s*'\s*\}\s*\{\[\s*[\d.]", "\n".join(version_2_lines(first, last)), re.M)
    return [n.strip() for n in names]


# ---------------------------------------------------------------------------
# the nine tests that have a calculation file
# ---------------------------------------------------------------------------

@dataclass
class Check:
    """One thing for version 2 to calculate, with version 4's own run of it."""
    id: str
    run: run.Run
    file: Optional[Path] = None             # a machine file for version 2 to open as well
    template: Optional[Path] = None
    first_pick: Optional[float] = None      # picked when version 2 finds no point by itself
    open_only: bool = False
    settings: Dict[int, str] = field(default_factory=dict)      # what the template says, by row

    def __post_init__(self):
        if self.template:
            sheet = openpyxl.load_workbook(self.template).worksheets[0]
            self.settings = {r[1].row: r[1].value for r in sheet.iter_rows()}


def _noise(size: float, seed: int) -> Callable[[Any], None]:
    def change(d):
        d.y = d.y * (1 + size * np.random.default_rng(seed).standard_normal(d.y.shape))
    return change


def _deeper(**times: float) -> Callable[[Any], None]:
    """A Hamburg test with deeper ruts."""
    def change(d):
        for side, factor in times.items():
            setattr(d, side, getattr(d, side) * factor)
    return change


def _dat_file(folder: Path, test: str, d) -> Path:
    """The curve in the layout version 2 expects of a .dat file. Not a real one: there are none here."""
    t = np.arange(len(run_curve(test, d)[0])) * 0.1
    if test == "scb":
        columns = [t, (5.0 - d.x) / 1000, -d.y]
    elif test == "cold_scb":
        columns = [d.time + 7.0, 0.004 - d.stroke / 1000, -d.load * 1000, -d.cod]
    elif test == "dct":
        columns = [d.time + 7.0, d.stroke, d.load, d.cod + 0.3]
    else:
        columns = [t, 5.0 - d.x, -d.y]
    names = ["Time", "Axial Displacement", "Axial Force", "COD"][:len(columns)]
    units = ["Sec", "m" if test in ("scb", "cold_scb") else "mm", "N" if test == "cold_scb" else "kN", "mm"]
    head = ["MTS793|BTW|ENU|1|2|/|.|:|1|0|0|A", "", "Data Acquisition\tTimed", "Station Name:\tBench",
            "\t".join(names), "\t".join(units[:len(columns)])]
    path = folder / f"{test} example.dat"
    path.write_text("\n".join(head + ["\t".join(f"{v:.9g}" for v in row) for row in zip(*columns)]) + "\n", newline="\n")
    return path


def run_curve(test: str, d) -> Tuple[np.ndarray, ...]:
    return tuple(v for v in vars(d).values() if isinstance(v, np.ndarray))


# Rows of a template to change: three switches for each channel (offset from the start, turn upside
# down, offset from the end), then the units. With the sample files' own templates, these use every
# setting that version 2's openers know. test_matlab_package.py counts them.
TWO_CHANNEL = {
    "signs only, inches and lb": {**dict(zip(range(8, 14), [0, 1, 0, 0, 1, 0])), 14: "Inches", 15: "lb"},
    "from the end, m and N": {**dict(zip(range(8, 14), [0, 1, 1, 0, 0, 1])), 14: "m", 15: "N"},
    "end only, kip": {**dict(zip(range(8, 14), [0, 0, 1, 0, 1, 1])), 14: "mm", 15: "kip"},
    "start only": {**dict(zip(range(8, 14), [1, 0, 0, 1, 1, 0])), 14: "mm", 15: "kN"},
    "load from the start": {**dict(zip(range(8, 14), [0, 0, 0, 1, 0, 0])), 14: "mm", 15: "kN"},
}
# The SCB sample's load is recorded upside down, and in lb or N it would fall below version 2's
# 0.1 kN cut-off, so those three settings cannot be tried on it.
SCB_CHANNEL = {
    "signs only, inches and kip": {**TWO_CHANNEL["signs only, inches and lb"], 15: "kip"},
    "from the end": {**TWO_CHANNEL["from the end, m and N"], 14: "mm", 15: "kN"},
    "end only": {**TWO_CHANNEL["end only, kip"], 15: "kN"},
    "start only": TWO_CHANNEL["start only"],
}
FOUR_CHANNEL = {
    "signs only, in and lb": {**dict(zip(range(12, 24), [0, 1, 0] * 4)), 24: "sec", 25: "in", 26: "lb", 27: "in"},
    "from the end, COD in m": {**dict(zip(range(12, 24), [0, 1, 1] * 4)), 24: "sec", 25: "mm", 26: "kN", 27: "m"},
    "end only, m and kip": {**dict(zip(range(12, 24), [0, 0, 1] * 4)), 24: "sec", 25: "m", 26: "kip", 27: "mm"},
    "start only, N": {**dict(zip(range(12, 24), [1, 0, 0] * 4)), 24: "sec", 25: "mm", 26: "N", 27: "mm"},
    "start and sign, minutes": {**dict(zip(range(12, 24), [1, 1, 0] * 4)), 24: "min", 25: "mm", 26: "kN", 27: "mm"},
}


def write_template(source: Path, path: Path, changes: Optional[Dict[int, Any]] = None) -> Path:
    """A copy of a settings template with its numbers stored as text. Version 2 read them as text.
    A newer MATLAB only does that when they are stored that way."""
    rows = [(r + (None, None))[:2] for r in
            openpyxl.load_workbook(source, data_only=True).worksheets[0].iter_rows(values_only=True)]
    book = openpyxl.Workbook()
    for i, (label, value) in enumerate(rows, 1):
        value = (changes or {}).get(i, value)
        if label is None and value is None:
            continue
        for column, v in ((1, label), (2, value)):
            v = str(int(v)) if isinstance(v, float) and v.is_integer() else "" if v is None else str(v)
            book.active.cell(i, column, v).number_format = "@"
    book.save(path)
    return path


def nine_test_checks(work: Path) -> Iterator[Check]:
    """`work` is a folder for the templates and the example .dat files."""
    for test in verify.NINE:
        s = verify.samples.get(test)
        dims = dict(s.dimensions)
        source = verify.V4_TEMPLATES.get(s.template).source if s.template else None
        template = work / source if source else None
        if template and not template.exists():
            write_template(verify.V4_BACKEND / "data" / "templates" / source, template)

        def check(f, what, inputs=dims, raw=False, **kwargs):
            first_pick = kwargs.pop("first_pick", None)
            r = verify.run_v4(s, f, inputs, **kwargs)
            return Check(f"{test} | {f.name} | {what}", r, s.file_path(f) if raw else None,
                         template if raw else None, first_pick)

        files = s.specimens()
        for f in files:
            yield check(f, "as tested", raw=True)
            yield check(f, "with noise added", change=verify._noise(1))
        if dims:
            yield check(files[0], "other dimensions", {k: v * 0.93 for k, v in dims.items()})
        if test == "scb":
            for f in files[:2]:
                auto = verify.run_v4(s, f, dims).result.inflection_x
                yield check(f, "inflection picked early", raw=True, picks={"inflection": 0.8 * auto})
                yield check(f, "inflection picked late", raw=True, picks={"inflection": 1.3 * auto})
                yield check(f, "beginning trimmed", raw=True, trim_x=0.2)
                yield check(f, "trimmed and picked", raw=True, trim_x=0.1, picks={"inflection": auto})
            yield check(files[0], "inflection picked at 2.266 mm", raw=True, picks={"inflection": 2.266})    # N-1
            yield check(files[0], "search widened to the end", change=_noise(0.01, 10))
            yield check(files[0], "no inflection found", change=_noise(0.05, 2))
            yield check(files[0], "no inflection found, then picked", change=_noise(0.05, 2),
                        picks={"inflection": 2.5}, first_pick=2.5)
        if test == "cold_scb":
            yield check(files[0], "peak load held for five readings", change=verify._hold_peak)
        if test == "hamburg":
            left = {"strip_left": 15000.0, "creep_left": 5000.0}
            right = {"strip_right": 16000.0, "creep_right": 6000.0}
            for f in files:
                yield check(f, "left slopes picked", raw=True, picks=left)
                yield check(f, "right slopes picked", raw=True, picks=right)
                yield check(f, "both slopes picked", raw=True, picks={**left, **right})
                for passes in (14000, 9000, 4000):
                    yield check(f, f"stopped at {passes} passes", change=verify._stop_at(passes))
            yield check(files[0], "stopped at 14000 passes, slopes picked", change=verify._stop_at(14000),
                        picks={"strip_left": 11000.0, "creep_left": 4000.0})
            yield check(files[0], "left wheel past 20 mm", change=_deeper(left=8.0))
            yield check(files[0], "right wheel past 20 mm", change=_deeper(right=8.0))
            yield check(files[0], "both wheels past 20 mm", change=_deeper(left=8.0, right=8.0))
        if test in ("ideal_ct", "scb", "cold_scb", "dct"):
            path = _dat_file(work, test, verify.run_v4(s, files[0], dims).data)
            yield Check(f"{test} | {path.name} | .dat layout", run.run_file(test, path, None, dims), path)
            settings = {"ideal_ct": TWO_CHANNEL, "scb": SCB_CHANNEL}.get(test, FOUR_CHANNEL)
            for what, changes in settings.items():
                path = write_template(verify.V4_BACKEND / "data" / "templates" / source,
                                      work / f"{test}, {what}.xlsx", changes)
                raw = s.file_path(files[0])
                data = run.read_file(test, raw, parse_template_workbook(path))
                yield Check(f"{test} | {files[0].name} | template: {what}", run.Run(test, data, dims), raw, path,
                            open_only=True)


def _column(v: np.ndarray) -> np.ndarray:
    return np.asarray(v, float).reshape(-1, 1)


def _picks(picks: Dict[str, Optional[float]], *names: str) -> np.ndarray:
    """What the operator clicks, in the order version 2 asks for it."""
    values = [picks.get(n) for n in names]
    return np.array([[v for v in values if v is not None]], float) if any(v is not None for v in values) else np.zeros((0, 0))


def _for_matlab(c: Check) -> Dict[str, Any]:
    r = c.run
    if r.test in ("ideal_ct", "htidt", "bond", "scb"):
        curve = dict(zip("xy", run.main_curve(r)))          # after any trim
    else:
        curve = {k: v for k, v in vars(r.data).items() if isinstance(v, np.ndarray)}
    trim = np.zeros((0, 0)) if r.trim_x is None else np.array([[r.trim_x]])
    return dict(
        id=c.id, test=r.test, file=c.file.name if c.file else "", template=c.template.name if c.template else "",
        curve={k: _column(v) for k, v in curve.items()}, open_only=c.open_only,
        trim=trim, slope=np.zeros((0, 0)) if c.first_pick else _picks(r.picks, "inflection"),
        left_slopes=_picks(r.picks, "strip_left", "creep_left"),
        right_slopes=_picks(r.picks, "strip_right", "creep_right"),
        first_pick=np.zeros((0, 0)) if c.first_pick is None else np.array([[c.first_pick]]),
        **{k: float(v) for k, v in r.inputs.items()})


# ---------------------------------------------------------------------------
# Dynamic Modulus
# ---------------------------------------------------------------------------

@dataclass
class DynamicCheck:
    """One set of Dynamic Modulus entries, with version 4's averages and Hirsch values."""
    id: str
    layout: Tuple[Tuple[int, ...], ...]
    temps: Tuple[float, ...]
    typed: bool                             # whether a missing file's temperature was still typed in
    volumetrics: Tuple[float, ...]
    gradation: Dict[str, float]
    binder: Tuple[str, Dict[str, Any]]
    temp_source: str
    ref_temp_c: float
    rad_per_s: bool
    inputs: run_dm.DMInputs = field(init=False)

    def __post_init__(self):
        table = run_dm.average_table([
            [run_dm.AmptFile(ampt.read_ampt_summary(ampt_files()[3 * i + j]), t) if used
             else run_dm.AmptFile(None, t if self.typed else None)
             for j, (t, used) in enumerate(zip(self.temps, row))] for i, row in enumerate(self.layout)])
        v = dm.emax_hirsch(*self.volumetrics)
        b = run_dm.binder_properties(self.binder[0], **self.binder[1])
        self.inputs = run_dm.DMInputs(table, v, b, run_dm.witczak(table, v, b, self.gradation, self.temp_source),
                                      run_dm.hirsch(hirsch_file(), v, self.rad_per_s))


def ampt_files() -> List[Path]:
    return [verify.DM_SET.file_path(f) for f in verify.DM_SET.specimens()]


def hirsch_file() -> Path:
    return next(verify.DM_SET.file_path(f) for f in verify.DM_SET.files if f.role == verify.samples.HIRSCH_INPUT)


def dynamic_checks() -> Iterator[DynamicCheck]:
    layouts = verify.DM_LAYOUTS
    usual = dict(layout=layouts["three replicates"], temps=(4.0, 20.0, 45.0), typed=True,
                 volumetrics=verify.DM_VOLUMETRICS[0], gradation=verify.DM_GRADATIONS[0],
                 binder=("pg", dict(grade="PG 64-22")), temp_source="target", ref_temp_c=20.0, rad_per_s=False)

    def check(what, **changes):
        return DynamicCheck(f"dynamic_modulus | nine files | {what}", **{**usual, **changes})

    yield check("as tested")
    for name in ("two replicates", "one replicate", "a file missing"):
        yield check(name, layout=layouts[name])
    yield check("a file missing, its temperature left blank", layout=layouts["a file missing"], typed=False)
    yield check("temperatures that end in half a degree Fahrenheit", temps=(2.5, 22.5, 45.0))
    yield check("measured chamber temperature", temp_source="chamber")
    yield check("Hirsch frequency in rad/s", rad_per_s=True)
    for ref in (4.0, 21.1, 40.0):
        yield check(f"reference temperature {ref:g} C", ref_temp_c=ref)
    yield check("other volumetrics and gradation", volumetrics=verify.DM_VOLUMETRICS[1],
                gradation=verify.DM_GRADATIONS[1])
    for binder in verify.DM_BINDERS:
        if binder[0] != "manual":
            yield check(f"binder entered by {binder[0]}", binder=binder)


def _cells(values) -> np.ndarray:
    """A MATLAB cell array."""
    out = np.empty((1, len(values)), dtype=object)
    for i, v in enumerate(values):
        out[0, i] = v
    return out


def _dynamic_for_matlab(c: DynamicCheck) -> Dict[str, Any]:
    names, typed = [], []
    for i in range(3):
        row = c.layout[i] if i < len(c.layout) else (0, 0, 0)
        for j, used in enumerate(row):
            names.append(ampt_files()[3 * i + j].name if used else "select file")
            typed.append(f"{c.temps[j]:g}" if used or (c.typed and i < len(c.layout)) else "")
    method, entered = c.binder
    if method == "pg":
        rows = np.array([[binder_grades().index(entered["grade"]) + 3.0]])      # after the heading and "None"
    else:
        rows = np.array(entered["rows"], float)
    t, h = c.inputs.table, c.inputs.hirsch
    return dict(
        id=c.id, files=_cells(names), temperatures=_cells(typed), volumetrics=_column(c.volumetrics),
        gradation=_column([c.gradation[k] for k in ("Gb", "passing200", "retained34", "retained38", "retained4")]),
        binder=method, binder_rows=rows, ref_temp_c=f"{c.ref_temp_c:g}",
        temperature_button="radiobutton50" if c.temp_source == "target" else "radiobutton49",
        frequency_button="radiobutton43" if c.rad_per_s else "radiobutton42",
        table=np.column_stack([t.target_temp_f, t.chamber_temp_f, t.frequency, t.E_psi, t.phase, t.logE]),
        stdev_E=_column(t.stdev_E), hirsch=np.column_stack([h.temps_f, h.frequency, h.E_psi]))


def _as_workbook(source: Path, path: Path) -> None:
    """The same cells as a .csv file, for a MATLAB whose xlsread cannot open .csv files."""
    book = openpyxl.Workbook()
    for i, row in enumerate(csv.reader(source.read_text(encoding="latin-1").splitlines()), 1):
        for j, text in enumerate(row, 1):
            if text.strip():
                try:
                    book.active.cell(i, j, float(text))
                except ValueError:
                    book.active.cell(i, j, text)
    book.save(path)


# ---------------------------------------------------------------------------
# the zip
# ---------------------------------------------------------------------------

def build(folder: Path) -> Path:
    """Write the package into `folder` and return it."""
    package = folder / NAME
    for name in ("original", "lifted", "stand_ins", "data", "templates", "inputs"):
        (package / name).mkdir(parents=True)
    for p in [*HERE.glob("*.m"), HERE / "README.md"]:
        shutil.copyfile(p, package / p.name)
    for p in (HERE / "stand_ins").glob("*.m"):
        shutil.copyfile(p, package / "stand_ins" / p.name)
    for p in ORIGINALS:
        shutil.copyfile(V2 / p, package / "original" / Path(p).name)
    for name in LIFTED:
        (package / "lifted" / f"{name}.m").write_text(lifted_function(name), encoding="latin-1", newline="\n")
    (package / "lifted" / "blank_screen.m").write_text(blank_screen(), newline="\n")

    with tempfile.TemporaryDirectory() as work:
        checks = list(nine_test_checks(Path(work)))
        for c in checks:
            for p, name in ((c.file, "data"), (c.template, "templates")):
                if p and not (package / name / p.name).exists():
                    shutil.copyfile(p, package / name / p.name)
    for p in [*ampt_files(), hirsch_file()]:
        shutil.copyfile(p, package / "data" / p.name)
    for p in ampt_files():
        _as_workbook(p, package / "data" / f"{p.stem}.xlsx")

    inputs = package / "inputs"
    savemat(inputs / "nine_tests.mat", {"cases": _cells([_for_matlab(c) for c in checks])},
            do_compression=True, long_field_names=True)
    savemat(inputs / "dynamic_modulus.mat",
            {"cases": _cells([_dynamic_for_matlab(c) for c in dynamic_checks()]), "grades": _cells(binder_grades())},
            do_compression=True, long_field_names=True)
    code = hashlib.sha256()
    for p in sorted(package.rglob("*.m")):
        code.update(p.read_bytes())
    (inputs / "package.txt").write_text(code.hexdigest()[:12] + "\n", newline="\n")
    return package


def main() -> None:
    with warnings.catch_warnings(), tempfile.TemporaryDirectory() as folder:
        warnings.simplefilter("ignore")
        package = build(Path(folder))
        files = sum(p.is_file() for p in package.rglob("*"))
        made = shutil.make_archive(str(HERE / NAME), "zip", folder, NAME)
    print(f"Wrote {made}: {files} files, {Path(made).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
