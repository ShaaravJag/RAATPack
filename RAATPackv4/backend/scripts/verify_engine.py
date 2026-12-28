"""Compare version 4's calculations with version 3's, number by number, with no tolerance.

Where a correction has been approved, version 3's number is first changed the way the decision log
says (scripts/approved_changes.py), and version 4 has to match that exactly. Those changes are
counted in their own column.

    python -m scripts.verify_engine              # every test
    python -m scripts.verify_engine scb hamburg  # just these
    python -m scripts.verify_engine --values     # also list each reported value from both versions

Both versions read the same machine files and run on this computer. Two numbers only count as equal
when every bit is the same. Exits with an error if anything differs, so GitHub can run it.
tests/engine/test_matches_v3.py runs the same comparisons one by one.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import functools
import struct
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional

from scripts.v3_beside_v4 import V4_BACKEND  # must come before raatpack
from scripts import approved_changes as approved

import numpy as np
from raatpack.api import analysis as v3
from raatpack.api.state import LoadedFile, Workspace
from raatpack.config import samples
from raatpack.config.settings import BUILTIN_TEMPLATES_DIR, DATA_DIR
from raatpack.io.templates import TemplateLibrary as V3Templates
from raatpack.modules import registry as v3_registry
from raatpack.numerics.matlab import excel_stats as v3_stats
from raatpack.reports import builders as v3_reports

from raatpack4.engine import charts, run, run_dm
from raatpack4.engine.equations import dynamic_modulus as dm
from raatpack4.engine.io import ampt
from raatpack4.engine.io.templates import TemplateLibrary

NINE = [s.module for s in samples.SAMPLE_SETS if s.module != "dynamic_modulus"]
V3_TEMPLATES = V3Templates(BUILTIN_TEMPLATES_DIR, DATA_DIR / "templates")
V4_TEMPLATES = TemplateLibrary(V4_BACKEND / "data" / "templates", DATA_DIR / "templates-v4")


# ---------------------------------------------------------------------------
# exact comparison
# ---------------------------------------------------------------------------

@dataclass
class Comparison:
    """Counts the numbers compared and lists the ones that differ."""
    numbers: int = 0
    differences: List[str] = field(default_factory=list)
    approved: Dict[str, int] = field(default_factory=dict)      # decision -> values it changed
    values_only: bool = False                                   # ignore fields only one side has

    def differs(self, where: str, a: Any, b: Any) -> None:
        self.differences.append(f"{where}: version 3 gives {a!r:.80}, version 4 gives {b!r:.80}")

    def check(self, a: Any, b: Any, where: str = "") -> "Comparison":
        """a is version 3's value and b is version 4's."""
        if dataclasses.is_dataclass(a) and dataclasses.is_dataclass(b) and type(a).__name__ != type(b).__name__:
            self.differs(where, type(a).__name__, type(b).__name__)
            return self
        a, b = _fields(a), _fields(b)
        if isinstance(a, dict) and isinstance(b, dict):
            if a.keys() != b.keys() and not self.values_only:
                self.differs(where, sorted(map(str, a)), sorted(map(str, b)))
            for k in a.keys() & b.keys():
                self.check(a[k], b[k], f"{where}.{k}" if where else str(k))
        elif isinstance(a, np.ndarray) and isinstance(b, np.ndarray):
            self.numbers += a.size
            if a.shape != b.shape or a.dtype != b.dtype or a.tobytes() != b.tobytes():
                self.differs(where, a, b)
        elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            if len(a) != len(b):
                self.differs(where, f"{len(a)} values", f"{len(b)} values")
            for i, (x, y) in enumerate(zip(a, b)):
                self.check(x, y, f"{where}[{i}]")
        elif isinstance(a, float) and isinstance(b, float):
            self.numbers += 1
            if struct.pack("d", a) != struct.pack("d", b):
                self.differs(where, a, b)
        elif type(a) is not type(b) or a != b:
            self.differs(where, a, b)
        elif isinstance(a, int) and not isinstance(a, bool):
            self.numbers += 1
        return self

    def check_corrected(self, decision: str, old: Any, expected: Any, new: Any, where: str) -> None:
        """`expected` is version 3's `old` after an approved correction."""
        self.check(expected, new, where)
        changed = len(Comparison(values_only=True).check(old, expected).differences)
        if changed:
            self.approved[decision] = self.approved.get(decision, 0) + changed


def _fields(v: Any) -> Any:
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return {f.name: getattr(v, f.name) for f in dataclasses.fields(v)}
    return v


@dataclass
class Case:
    """One thing to run through both versions."""
    test: str
    file: str
    what: str
    compare: Callable[[Comparison], None]

    def __str__(self):
        return f"{self.test}: {self.file}: {self.what}"

    def run(self) -> Comparison:
        c = Comparison()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.compare(c)
        return c


# ---------------------------------------------------------------------------
# the nine tests that use one file per sample
# ---------------------------------------------------------------------------

Change = Optional[Callable[[Any], None]]


# Reading the machine files takes most of the time, so each version reads each file once and every
# later run starts from its own copy of what that version read.

@functools.lru_cache(maxsize=None)
def _read_v3(test: str, path, template: Optional[str]):
    return v3.load_data(test, path, V3_TEMPLATES.get(template) if template else None)


@functools.lru_cache(maxsize=None)
def _read_v4(test: str, path, template: Optional[str]):
    return run.read_file(test, path, V4_TEMPLATES.get(template) if template else None)


def run_v3(s, f, inputs, picks=None, trim_x=None, change: Change = None) -> LoadedFile:
    lf = LoadedFile(f.name, f.name, str(s.file_path(f)), s.template,
                    copy.deepcopy(_read_v3(s.module, s.file_path(f), s.template)), f.specimen_id,
                    dict(inputs), dict(picks or {}), trim_x)
    if change:
        change(lf.data)
    v3.run_file(s.module, lf, {})
    return lf


def run_v4(s, f, inputs, picks=None, trim_x=None, change: Change = None) -> run.Run:
    r = run.Run(s.module, copy.deepcopy(_read_v4(s.module, s.file_path(f), s.template)),
                dict(inputs), dict(picks or {}), trim_x)
    if change:
        change(r.data)
    return run.calculate(r)


def _compare_from_file(s, f):
    """The whole path from the file on disk, through the one function the program calls."""
    def compare(c: Comparison):
        template = V4_TEMPLATES.get(s.template) if s.template else None
        old, new = run_v3(s, f, s.dimensions), run.run_file(s.module, s.file_path(f), template, s.dimensions)
        c.check(old.data, new.data, "data read from the file")
        c.check(old.error, new.error, "message")
        _check_result(c, s.module, old, new)
    return compare


def _without_notes(v: Any) -> Any:
    """Version 4's notes are sentences that version 3 does not have. test_f1_max_rut.py checks them."""
    v = _fields(v)
    return {k: _without_notes(x) for k, x in v.items() if k != "notes"} if isinstance(v, dict) else v


def _check_result(c: Comparison, test: str, old: LoadedFile, new: run.Run) -> None:
    if test == "hamburg":
        c.check_corrected("F-1", old.result, approved.hamburg_result(old.result, old.data),
                          _without_notes(new.result), "result")
    elif test == "cold_scb":
        c.check_corrected("F-3", old.result, approved.cold_scb_time(old.result, old.data), new.result, "result")
    else:
        c.check(old.result, new.result, "result")


def _without_colours(chart: Any) -> Any:
    if isinstance(chart, dict):
        return {k: _without_colours(v) for k, v in chart.items() if k not in ("color", "id")}
    return [_without_colours(v) for v in chart] if isinstance(chart, list) else chart


def _compare_runs(s, f, inputs, picks=None, trim_x=None, change: Change = None):
    def compare(c: Comparison):
        old, new = (go(s, f, inputs, picks, trim_x, change) for go in (run_v3, run_v4))
        c.check(old.data, new.data, "data read from the file")
        c.check(old.error, new.error, "message")
        _check_result(c, s.module, old, new)
        reported, values = v3.result_dict(s.module, old), run.result_values(new)
        drawn, chart = _without_colours(v3.curve_payload(s.module, old)), charts.test_chart(new, f.specimen_id)
        if s.module == "hamburg":
            c.check_corrected("F-1", reported, approved.hamburg_reported(reported, old.result, old.data),
                              _without_notes(values), "reported")
            if old.result is not None:
                c.check([reported[k]["max_rut_mm"] for k in ("left", "right", "average")],
                        approved.hamburg_words(old.result), "the ruts as version 3 reports them")
            c.check_corrected("F-1", drawn, approved.hamburg_chart(drawn, old.result, old.data), chart, "chart")
        elif s.module == "cold_scb":
            c.check_corrected("F-3", reported, approved.cold_scb_time(reported, old.data), values, "reported")
            c.check(drawn, chart, "chart")
        elif s.module == "apa":
            c.check(reported, values, "reported")
            c.check_corrected("F-7", drawn, approved.apa_chart(drawn, old.data), chart, "chart")
        else:
            c.check(reported, values, "reported")
            c.check(drawn, chart, "chart")
        if old.result is None:
            return
        report = v3_reports.build(s.module, [old], {}, {}, None)
        if s.module not in ("cold_scb", "hamburg", "beam"):     # these three draw other curves, compared above
            x, y = run.main_curve(new)
            c.check([report.curves[0].x, report.curves[0].y], [list(map(float, x)), list(map(float, y))], "report curve")
        if s.module == "apa":
            row = report.rows[0]
            c.check((row["avg"], row["std"], row["cov"]), run.wheel_statistics("apa", new.result)["rut_mm"], "wheels")
        if s.module == "hamburg":
            for key, stats in run.wheel_statistics("hamburg", new.result).items():
                before = v3_stats([getattr(w, key) for w in (old.result.left, old.result.right)])
                after = approved.hamburg_rut_statistics(before, old.result) if key == "max_rut_mm" else before
                c.check_corrected("F-1", before, after, stats, f"wheels.{key}")
        if s.module == "cold_scb":
            for tails, ids, include in (("all", [], True), ("none", [], False),
                                        ("select", [old.id], True), ("select", [], False)):
                chosen = v3_reports.build(s.module, [old], {}, {"tails": tails, "tail_ids": ids}, None)
                c.check(chosen.rows[0]["Gf_J_per_m2"], run.cold_scb_fracture_energy(new.result, include),
                        f"fracture energy, tails: {tails}")
    return compare


def _compare_statistics(s, count: int):
    """Averages, standard deviations and COVs over the first `count` samples."""
    def compare(c: Comparison):
        files = s.specimens()[:count]
        ws = Workspace(s.module, [run_v3(s, f, s.dimensions) for f in files])
        new = [run_v4(s, f, s.dimensions) for f in files]
        table = v3.results_table(s.module, ws)
        for col in table["columns"]:
            key = col["key"]
            values = [r.inputs.get(key) if col["kind"] == "input" else run.result_values(r)[key] for r in new]
            stats = table["stats"][key]
            c.check((stats["mean"], stats["std"], stats["cov"]), run.column_statistics(values), key)
    return compare


def _compare_templates(s, f):
    """Read a file through every built-in template of the right kind, including the wrong ones."""
    def read(load, templates, tid):
        try:
            return load(s.module, s.file_path(f), templates.get(tid))
        except Exception as e:
            return f"{type(e).__name__}: {e}"

    def compare(c: Comparison):
        kind = v3_registry.get(s.module).template_kind
        ids = [t.id for t in V3_TEMPLATES.list(kind)]
        c.check(ids, [t.id for t in V4_TEMPLATES.list(kind)], "templates")
        for tid in ids:
            c.check(read(v3.load_data, V3_TEMPLATES, tid), read(run.read_file, V4_TEMPLATES, tid), tid)
    return compare


def _stop_at(passes: float) -> Change:
    """A Hamburg test that was stopped early."""
    def change(d):
        for side in ("left", "right"):
            keep = getattr(d, f"cycles_{side}") <= passes
            for name in (f"cycles_{side}", side):
                setattr(d, name, getattr(d, name)[keep])
    return change


def _hold_peak(d) -> None:
    """A load that stays at its peak for five readings."""
    n = int(np.argmax(d.load))
    d.load[n:n + 5] = d.load[n]


def _noise(seed: int) -> Change:
    """Repeatable 1 % noise on every measured channel, to test curves that are not in the samples."""
    def change(d):
        rng = np.random.default_rng(seed)
        for name in ("y", "load", "cod", "left", "right", "center", "stiffness", "normalized_modulus"):
            if isinstance(getattr(d, name, None), np.ndarray):
                v = np.asarray(getattr(d, name), float)
                setattr(d, name, v * (1 + 0.01 * rng.standard_normal(v.shape)))
    return change


def nine_test_cases(test: str) -> Iterator[Case]:
    s = samples.get(test)
    spec = v3_registry.get(test)
    dims = dict(s.dimensions)

    def case(f, what, *args, **kwargs):
        return Case(test, f.name, what, _compare_runs(s, f, *args, **kwargs))

    for f in s.specimens():
        yield Case(test, f.name, "read and run in one step", _compare_from_file(s, f))
        yield case(f, "as tested", dims)
        for seed in (1, 2, 3):
            yield case(f, f"with noise added ({seed})", dims, change=_noise(seed))
        if spec.required_inputs:
            yield case(f, "other dimensions", {k: v * 0.93 for k, v in dims.items()})
            yield case(f, "a dimension left out", {k: v for k, v in dims.items() if k != spec.required_inputs[0]})
        if test == "scb":
            auto = run_v3(s, f, dims).result.inflection_x
            for pick in (0.8 * auto, auto, 1.3 * auto):
                yield case(f, f"inflection picked at {pick:.3f} mm", dims, picks={"inflection": pick})
            for trim in (0.05, 0.2):
                yield case(f, f"beginning trimmed at {trim} mm", dims, trim_x=trim)
            yield case(f, "trimmed and picked", dims, picks={"inflection": auto}, trim_x=0.1)
        if test == "cold_scb":
            yield case(f, "peak load held for five readings", dims, change=_hold_peak)
        if test == "hamburg":
            left = {"strip_left": 15000.0, "creep_left": 5000.0}
            right = {"strip_right": 16000.0, "creep_right": 6000.0}
            for what, picks in (("left", left), ("right", right), ("both", {**left, **right}),
                                ("one slope of the left", {"strip_left": 15000.0, "creep_left": None})):
                yield case(f, f"slopes picked: {what}", dims, picks=picks)
            for passes in (14000, 9000, 4000):
                yield case(f, f"stopped at {passes} passes", dims, change=_stop_at(passes))
            yield case(f, "stopped at 14000 passes, slopes picked", dims,
                       picks={"strip_left": 11000.0, "creep_left": 4000.0}, change=_stop_at(14000))
    if spec.template_kind:
        yield Case(test, s.specimens()[0].name, "read with every template", _compare_templates(s, s.specimens()[0]))
    if test != "hamburg":       # version 3 averages Hamburg across its two wheels, compared above
        for count in range(1, len(s.specimens()) + 1):
            yield Case(test, f"{count} sample{'s' * (count > 1)}", "average, standard deviation and COV",
                       _compare_statistics(s, count))


# ---------------------------------------------------------------------------
# Dynamic Modulus: version 3 is driven through its own server, as its screen does
# ---------------------------------------------------------------------------

DM_SET = samples.get("dynamic_modulus")
DM_VOLUMETRICS = [tuple(DM_SET.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")),
                  (2.512, 2.655, 6.8, 5.4)]
DM_GRADATIONS = [dict(Gb=1.03, passing200=5.0, retained34=5.0, retained38=25.0, retained4=45.0),
                 dict(Gb=1.028, passing200=6.7, retained34=0.0, retained38=11.5, retained4=38.2)]
DM_BINDERS = [("dsr", dict(rows=[[52, 4000, 80], [58, 1900, 83], [64, 900, 85]])),
              ("penetration", dict(rows=[[59, 25], [77, 70], [86, 120]])),
              ("rotational", dict(rows=[[250, 1200], [275, 500], [300, 250]])),
              ("manual", dict(A=10.98, VTS=-3.68))]
# Which of the nine files are used, and whether a missing file's temperature was still typed in.
DM_LAYOUTS = {"three replicates": ((1, 1, 1), (1, 1, 1), (1, 1, 1)),
              "two replicates": ((1, 1, 1), (1, 1, 1)),
              "one replicate": ((1, 1, 1),),
              "a file missing": ((1, 1, 1), (1, 1, 0), (1, 1, 1))}


class V3Dynamic:
    """Version 3's Dynamic Modulus workflow."""

    def __init__(self):
        from fastapi.testclient import TestClient
        from raatpack.api.app import create_app
        self.app = create_app()
        self.client = TestClient(self.app)
        self.files = [DM_SET.file_path(f) for f in DM_SET.specimens()]
        self.hirsch_file = next(DM_SET.file_path(f) for f in DM_SET.files if f.role == samples.HIRSCH_INPUT)
        self.send("post", "/reset")
        for p in self.files:
            self.send("post", "/ampt/files", files=[("files", (p.name, p.read_bytes()))])
        self.ids = list(self.state["files"])

    def send(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        r = getattr(self.client, method)("/api/dm" + path, **kwargs)
        r.raise_for_status()
        return r.json()

    @property
    def state(self) -> Dict[str, Any]:
        return self.app.state.store.dm


_v3_dynamic: List[V3Dynamic] = []


def v3_dynamic() -> V3Dynamic:
    if not _v3_dynamic:
        _v3_dynamic.append(V3Dynamic())
    return _v3_dynamic[0]


def _compare_dynamic(layout, volumetrics, gradation, binder, temp_source, ref_temp_c, rad_per_s, typed=True,
                     temps=(4.0, 20.0, 45.0)):
    def compare(c: Comparison):
        old = v3_dynamic()

        def assign(degrees, blank_gaps):
            old.send("put", "/ampt/assign", json=dict(
                slots=[[old.ids[3 * i + j] if use else None for j, use in enumerate(row)]
                       for i, row in enumerate(layout)],
                target_temps_c=[[t if use or not blank_gaps else None for t, use in zip(degrees, row)]
                                for row in layout]))
            return copy.deepcopy(old.state["avg"])
        # version 3
        old.send("post", "/volumetrics", json=dict(zip(("Gmm", "Gsb", "air_voids", "ac_pct"), volumetrics)))
        old.send("post", f"/binder/{binder[0]}", json=binder[1])
        # As the technician enters it, then as each approved correction makes version 3 read it.
        as_entered = assign(temps, not typed)
        blanks_ignored = assign(temps, False)
        assign([approved.rounded_as_matlab(t) for t in temps], False)
        old.state["temp_source"] = temp_source
        old.send("post", "/witczak", json=gradation)
        old.send("post", "/hirsch/file", data={"rad_per_s": str(rad_per_s).lower()},
                 files={"file": (old.hirsch_file.name, old.hirsch_file.read_bytes())})
        answer = old.send("post", "/run", json=dict(curves=list(dm.CURVE_NAMES), ref_temp_c=ref_temp_c,
                                                    temp_source=temp_source))
        st = old.state
        # version 4
        table = run_dm.average_table(
            [[run_dm.AmptFile(ampt.read_ampt_summary(old.files[3 * i + j]), t) if use
              else run_dm.AmptFile(None, t if typed else None) for j, (t, use) in enumerate(zip(temps, row))]
             for i, row in enumerate(layout)])
        v = dm.emax_hirsch(*volumetrics)
        b = run_dm.binder_properties(binder[0], **binder[1])
        w = run_dm.witczak(table, v, b, gradation, temp_source)
        h = run_dm.hirsch(old.hirsch_file, v, rad_per_s)
        curves, errors = run_dm.master_curves(run_dm.DMInputs(table, v, b, w, h), list(dm.CURVE_NAMES),
                                              ref_temp_c, temp_source)
        clean = v3.clean
        c.check_corrected("F-6", as_entered, blanks_ignored, blanks_ignored, "a blank temperature")
        c.check_corrected("F-2", blanks_ignored, st["avg"], table, "average table")
        c.check(st["volumetrics"], clean(vars(v)), "volumetrics")
        c.check(st["binder"], clean(vars(b)), "binder")
        c.check({k: st["witczak"][k] for k in ("volumetrics", "delta", "alpha", "E_psi", "temperature_f", "frequency")},
                clean(vars(w)), "Witczak")
        for a, d in (("temps_f", "temps_f"), ("frequency", "frequency"), ("g_star", "g_star_psi"), ("E", "E_psi")):
            c.check(st["hirsch"][a], getattr(h, d), f"Hirsch {a}")
        c.check(answer["errors"], errors, "messages")
        c.check(st["curves"], curves, "master curve")
        for key, mc in st["curves"].items():
            stdev = st["avg"].stdev_E if key in ("ea", "vts", "free") else None      # as version 3's export
            c.check(v3_reports.build_dm(mc, {}, stdev, None).rows,
                    run_dm.report_rows(curves[key], table.stdev_E if stdev is not None else None), f"report {key}")
            chart = charts.master_curve_chart(curves[key])
            drawn = answer["curves"][key]
            c.check([drawn[k] for k in ("reduced_frequency", "E_measured", "grid_x", "grid_y")],
                    [axis for line in chart["series"] for axis in (line["x"], line["y"])], f"chart {key}")
            c.check([drawn[k] for k in ("reduced", "phase", "reduced", "phase_fit")],
                    [axis for line in chart["secondary"]["series"] for axis in (line["x"], line["y"])], f"phase {key}")
        for i, (o, n) in enumerate(zip([answer["avg"]] + answer["avg"]["samples"], charts.black_space(table))):
            p = o["blackspace_poly"]
            x = sorted(r["logE"] for r in o["rows"])
            c.check([p, o["blackspace_rsq"], x, [p[0] * q * q + p[1] * q + p[2] for q in x]],      # as its screen draws it
                    [n["poly"], n["rsq"], n["fit"]["x"], n["fit"]["y"]], f"black space {i}")
    return compare


def dynamic_modulus_cases() -> Iterator[Case]:
    pg = ("pg", dict(grade="PG 64-22"))
    usual = dict(layout=DM_LAYOUTS["three replicates"], volumetrics=DM_VOLUMETRICS[0], gradation=DM_GRADATIONS[0],
                 binder=pg, temp_source="target", ref_temp_c=20.0, rad_per_s=False)

    def case(what, **changes):
        return Case("dynamic_modulus", "nine AMPT files", what, _compare_dynamic(**{**usual, **changes}))

    yield case("as tested")
    for name, layout in DM_LAYOUTS.items():
        yield case(name, layout=layout)
    yield case("a file missing, its temperature left blank", layout=DM_LAYOUTS["a file missing"], typed=False)
    yield case("target temperatures that end in half a degree Fahrenheit", temps=(2.5, 22.5, 45.0))
    yield case("measured chamber temperature", temp_source="chamber")
    yield case("Hirsch frequency in rad/s", rad_per_s=True)
    for ref in (4.0, 21.1, 40.0):
        yield case(f"reference temperature {ref} °C", ref_temp_c=ref)
    yield case("other volumetrics and gradation", volumetrics=DM_VOLUMETRICS[1], gradation=DM_GRADATIONS[1])
    for binder in DM_BINDERS:
        yield case(f"binder entered by {binder[0]}", binder=binder)

    def every_grade(c: Comparison):
        from raatpack.equations import dynamic_modulus as v3_dm
        c.check(v3_dm.PG_TABLE, dm.PG_TABLE, "grade")
    yield Case("dynamic_modulus", "binder table", "every binder grade", every_grade)


def cases(tests: Optional[List[str]] = None) -> Iterator[Case]:
    for test in tests or NINE + ["dynamic_modulus"]:
        yield from dynamic_modulus_cases() if test == "dynamic_modulus" else nine_test_cases(test)


# ---------------------------------------------------------------------------
# the table
# ---------------------------------------------------------------------------

def _show(v: Any) -> str:
    return "none" if v is None else repr(v) if isinstance(v, float) else str(v)


def print_values(test: str) -> None:
    s = samples.get(test)
    fields = v3_registry.get(test).result_fields
    print(f"\n{v3_registry.get(test).name}")
    for f in s.specimens():
        old, new = run_v3(s, f, s.dimensions), run_v4(s, f, s.dimensions)
        a, b = v3.result_dict(test, old), run.result_values(new)
        sides = ("left", "right", "average") if test == "hamburg" else (None,)
        print(f"  {f.name}")
        for side in sides:
            for fld in fields:
                x, y = (d[side][fld.key] if side else d[fld.key] for d in (a, b))
                label = f"{side}: {fld.label}" if side else fld.label
                print(f"    {label:<52}{_show(x):>25}{_show(y):>25}  {'same' if _show(x) == _show(y) else 'DIFFERS'}")


def compare_test(test: str):
    """(runs, numbers compared, differences, values changed by each decision) for one test."""
    runs, numbers, differences, changed = 0, 0, [], {}
    for case in cases([test]):
        c = case.run()
        runs += 1
        numbers += c.numbers
        differences += [f"{case.file}: {case.what}: {d}" for d in c.differences]
        for decision, count in c.approved.items():
            changed[decision] = changed.get(decision, 0) + count
    return runs, numbers, differences, changed


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("tests", nargs="*", metavar="test", help="which tests (default: all)")
    p.add_argument("--values", action="store_true", help="list each reported value from both versions")
    args = p.parse_args(argv)
    known = NINE + ["dynamic_modulus"]
    unknown = [t for t in args.tests if t not in known]
    if unknown:
        p.error(f"unknown test: {', '.join(unknown)}. Choose from: {', '.join(known)}")
    tests = args.tests or known

    print("Version 4 against version 3, every bit of every number\n")
    print(f"{'Test':<30}{'Runs compared':>14}{'Numbers compared':>19}{'Different':>12}  Changed on purpose")
    totals = [0, 0, 0]
    with ProcessPoolExecutor(max_workers=min(4, len(tests))) as pool:
        for test, (runs, numbers, differences, changed) in zip(tests, pool.map(compare_test, tests)):
            row = (runs, numbers, len(differences))
            totals = [a + b for a, b in zip(totals, row)]
            why = ", ".join(f"{count:,} by {decision}" for decision, count in sorted(changed.items()))
            print(f"{v3_registry.get(test).name:<30}{row[0]:>14,}{row[1]:>19,}{row[2]:>12,}  {why or '-'}")
            for line in differences[:10]:
                print("    " + line)
    print(f"{'Total':<30}{totals[0]:>14,}{totals[1]:>19,}{totals[2]:>12,}")
    if args.values:
        print("\nReported values at full precision: version 3, then version 4")
        for test in tests:
            if test != "dynamic_modulus":
                print_values(test)
    print("\nIdentical, apart from the changes approved in docs/calculation-decisions.md." if not totals[2] else f"\n{totals[2]} differences found.")
    return 1 if totals[2] else 0


if __name__ == "__main__":
    sys.exit(main())
