"""The report of one test: version 3's layout and wording, with version 4's notes after it (SPEC A-7, A-4, D-2).

Values are the saved results. Averages come from the locked function for them, and curves from the stored files, which have to give the saved
results again before they are used.
"""
from __future__ import annotations

from typing import Any, Collection, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..added.notes import NO_AVERAGE
from ..engine import run_dm
from ..engine.equations._base import Field, clean
from ..engine.equations.dynamic_modulus import CURVE_NAMES
from ..engine.equations.hamburg import MAX_RUT, MAX_RUT_AT_PASSES
from ..engine.modules import registry
from ..engine.run import Run, column_statistics, main_curve
from ..library import catalog, compare, dm, runs, settings
from ..library.errors import LibraryError
from ..library.labels import TABS
from ..library.store import Library
from .spec import ESTIMATE, Chart, Curve, Report, Row, Table, Trail, averages, when

LEFT_OUT = " (left out)"
VOIDS = {"cut": "of the cut samples", "compacted": "of the compacted samples", "typed": "typed in"}
BELOW = "The estimate is lower than the rut that was already measured, so it is too low."
NO_TAIL = "No tail could be fitted, so its fracture energy is without one."
TAIL_OUT = "Its fitted tail is not counted in its fracture energy."


def curve(name: str, x: Any, y: Any, style: str = "line", color: Optional[str] = None) -> Curve:
    return Curve(name, clean(np.asarray(x, float)), clean(np.asarray(y, float)), style, color)


def listed(names: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


class Everything:
    """What is saved about the mix, read once, and the runs that were chosen from it."""

    def __init__(self, library: Library, mix_id: str, test: str, run_ids: Collection[str]):
        self.mix, self.module = library.mix(mix_id), catalog.get(test)
        side = compare.side_by_side(library, mix_id)
        self.here = [r for r in side["runs"] if r["test"] == test]
        self.runs = [r for r in self.here if r["id"] in run_ids]
        if not run_ids:
            raise LibraryError("Choose at least one sample.")
        if len(self.runs) < len(set(run_ids)):
            raise LibraryError(f"One of these files is no longer a {self.module.name} test of this mix. Open the page again.")
        if self.module.single_export and len(self.runs) > 1:
            raise LibraryError(f"A report of {self.module.name} is about one file, as in versions 2 and 3. Choose one.")
        self.failed, self.done = [r for r in self.runs if r["error"]], [r for r in self.runs if not r["error"]]
        if not self.done:
            raise LibraryError(f"{listed([r['label'] for r in self.failed])} could not be calculated, so there is nothing to report.")
        self.groups = next(t["groups"] for t in side["tests"] if t["test"] == test)
        self.places = {(row["run"], row["wheel"]): (g, row) for g in self.groups for row in g["rows"]}
        self.again: Dict[str, Tuple[Run, List[str]]] = {r["id"]: runs.for_report(library, mix_id, r["id"]) for r in self.done}

    def place(self, run: Mapping[str, Any], wheel: str = "") -> Tuple[Dict[str, Any], Dict[str, Any]]:
        return self.places[run["id"], wheel]


def of_test(library: Library, mix_id: str, test: str, run_ids: Collection[str], typed: Mapping[str, Any]) -> Report:
    """The report of the chosen files of one test. `typed` has the date, the technician and the criteria, which no result keeps."""
    e = Everything(library, mix_id, test, run_ids)
    build = {"apa": _apa, "hamburg": _hamburg, "beam": _beam}.get(test, _samples)
    table, charts, notes = build(e)
    in_average = [r for r in table.rows if r.values.get("needs_pick")]
    if in_average:
        notes.append("PROVISIONAL: the automatic construction could not be determined for " + ", ".join(dict.fromkeys(r.values["file"] for r in in_average))
                     + ". The values shown for these specimens come from an automatic estimate that has not been confirmed by the operator, and they are included in the statistics.")
    if e.failed:
        notes.append("Not included — these specimens could not be analysed: " + ", ".join(r["label"] for r in e.failed) + ".")
    criteria = typed.get("criteria")
    return Report(name=e.module.short, title=e.module.report_title, project=project(library, e.mix, typed, _temperatures(e.done)), table=table, charts=charts,
                  notes=[*notes, *_added(e, table)], criteria=None if criteria is None or "passfail_label" not in e.module.extra else (e.module.extra["passfail_label"], criteria),
                  logo=logo(library), trail=Trail(runs=[(r, e.again[r["id"]][0] if r["id"] in e.again else None) for r in e.runs], tables=[(e.module.short, table)]))


def project(library: Library, mix: Mapping[str, Any], typed: Mapping[str, Any], temperature: str = "") -> Dict[str, str]:
    return {"project": mix["project"] or mix["name"], "mix_type": mix["mix_type"], "test_temp": temperature, "institution": settings.read(library.folder)["institution"],
            "date": typed.get("date") or "", "technician": typed.get("technician") or ""}


def logo(library: Library):
    found = settings.logo(library.folder)
    return found and found[0]


def _temperatures(done: Sequence[Mapping[str, Any]]) -> str:
    """As version 2's reports write it: 25C."""
    return ", ".join(f"{t:g}C" for t in sorted({r["inputs"]["conditions"]["temperature_c"] for r in done if "temperature_c" in r["inputs"]["conditions"]}))


# ---------------------------------------------------------------------------
# version 3's layouts
# ---------------------------------------------------------------------------

def _values(run: Mapping[str, Any]) -> Dict[str, Any]:
    return {"air_voids": run["inputs"]["air_voids"]["pct"], **run["inputs"]["dimensions"], **run["values"], "file": run["label"]}


def _samples(e: Everything) -> Tuple[Table, List[Chart], List[str]]:
    """One row for each sample, then their average."""
    m = e.module
    columns = [*m.specimen_inputs, *(f for f in m.result_fields if f.report)]
    rows = [Row(r["label"], _values(r), notes=_about(e, r)) for r in e.done]
    counted, left_out = ([row for row, r in zip(rows, e.done) if bool(e.place(r)[1]["left_out"]) is out] for out in (False, True))
    same = len({id(e.place(r)[0]) for r in e.done if not e.place(r)[1]["left_out"]}) == 1
    x_label, y_label, notes = m.x_label, m.y_label, []
    if catalog.has_tail(m.id):
        x_label, y_label = "COD (mm)", "Load (kN)"          # version 2 exports it this way
        notes.append("Fracture energy includes the extrapolated tail where the tail fit succeeded." if any(r["inputs"]["tail"] for r in e.done) else "Fracture energy reported without the extrapolated tail.")
    curves = []
    for r, row in zip(e.done, rows):
        run = e.again[r["id"]][0]
        x, y = (run.data.cod, run.data.load) if catalog.has_tail(m.id) else main_curve(run)
        curves.append(curve(row.name + LEFT_OUT, x, y, "dashed") if row in left_out else curve(row.name, x, y))
    curves.sort(key=lambda c: c.style == "dashed")          # in the order of the table
    return Table(columns, counted, averages(columns, counted) if same else None, left_out), [Chart(m.chart_title, x_label, y_label, curves)], notes


def _apa(e: Everything) -> Tuple[Table, List[Chart], List[str]]:
    """One file, with the average of its wheels in the same row."""
    m, [r] = e.module, e.done
    columns = [Field("air_voids", "Air Voids (%)", 2), *(f for f in m.result_fields if f.report), Field("avg", "Average Rut Depth (mm)", 2), Field("std", "Standard Deviation", 2), Field("cov", "COV (%)", 2)]
    wheels = catalog.wheel_values(m.id, r["values"])
    averaged = e.place(r, next(iter(wheels)))[0]["averaged"]
    mean, sd, cov = column_statistics(w["rut_mm"] for side, w in wheels.items() if averaged and not e.place(r, side)[1]["left_out"])
    said = [f"The {catalog.WHEEL_NAMES[side].lower()} wheel is left out of the average: {_reason(out)}" for side in wheels if (out := e.place(r, side)[1]["left_out"])]
    if said:
        said.append("The chart is the average of every wheel, as the machine recorded it.")
    row = Row(r["label"], {**_values(r), "avg": mean, "std": sd, "cov": cov}, notes=[*said, *_about(e, r)])
    under, d = r["inputs"]["conditions"], e.again[r["id"]][0].data
    known = [f"{under[k]:g}{text}" for k, text in (("temperature_c", "C Test Temp."), ("hose_pressure_psi", " psi Hose Pressure"), ("wheel_load_lb", " lb Load")) if k in under]
    notes = ["APA Intermediate Course (PG64-22) Criteria ≤ 7 mm Rutting", "APA Surface Course (PG76-22) Criteria ≤ 4 mm Rutting", *(["; ".join(known)] if known else [])]
    return Table(columns, [row]), [Chart(m.chart_title, m.x_label, m.y_label, [curve(r["label"], d.cycles_avg, d.avg)], y_min=0)], notes


def _hamburg(e: Everything) -> Tuple[Table, List[Chart], List[str]]:
    """One file: a row for each wheel, then their average."""
    m, [r] = e.module, e.done
    rows, left_out, averaged = [], [], True
    for side in catalog.WHEELS[m.id]:
        group, place = e.place(r, side)
        averaged = group["averaged"]
        w, name = r["values"][side], catalog.WHEEL_NAMES[side]
        notes = [*w["notes"], *([BELOW] if place["below_measured"] else []), *([f"Left out of the average: {_reason(place['left_out'])}"] if place["left_out"] else [])]
        (left_out if place["left_out"] else rows).append(Row(name, {**w, "needs_pick": r["needs_pick"], "file": r["label"]}, ("max_rut_mm",) if w["estimated"] and w["max_rut_mm"] != MAX_RUT else (), notes, f"{name} wheel"))
    run = e.again[r["id"]][0]
    d, res = run.data, run.result
    curves = [curve("Left Wheel", d.cycles_left, d.left), curve("Right Wheel", d.cycles_right, d.right)]
    for side, w in (("Left", res.left), ("Right", res.right)):
        curves += [curve(f"{side} creep slope", w.creep_line_x, w.creep_line_y, "dashed", "#2e7d32"), curve(f"{side} stripping slope", w.strip_line_x, w.strip_line_y, "dashed", "#c00000")]
    table = Table(m.result_fields, rows, averages(m.result_fields, rows) if averaged and rows else None, left_out)
    return table, [Chart(r["label"], m.x_label, m.y_label, curves, x_range=(0, MAX_RUT_AT_PASSES), y_min=0)], []


def _beam(e: Everything) -> Tuple[Table, List[Chart], List[str]]:
    """One file, with the trendlines of both methods."""
    m, [r] = e.module, e.done
    v, run = r["values"], e.again[r["id"]][0]
    d, res = run.data, run.result
    columns = [*m.specimen_inputs, *(f for f in m.result_fields if f.key in ("nf50_AASHTO", "nf50_ASTM"))]
    out = e.place(r)[1]["left_out"]
    charts = [Chart("AASHTO Method", "Loading cycles (n)", "Flexural Stiffness (MPa)", [curve("Flexural stiffness", d.cycles, d.stiffness, "marker"), curve("AASHTO trendline", d.cycles, res.fit_AASHTO, "dashed")], log_x=True, log_y=True),
              Chart("ASTM Method", "Cycles (N)", "Normalized Modulus x Cycles", [curve("Normalized modulus × cycles", d.cycles, d.normalized_modulus, "marker"), curve("ASTM trendline", d.cycles, res.fit_ASTM, "dashed")])]
    notes = [f"AASHTO trendline: A = {v['A']:.2E}, b = {v['b']:.2E}; stiffness at nf,50 = {v['stiffness_N50']:.0f} MPa; E at nf,50 = {v['E_N50']:.0f} MPa",
             "ASTM trendline: " + "  ".join(f"x{6 - i}: {c:.2E}" for i, c in enumerate(v["astm_coeffs"])) + f";  n at max = {v['x_at_max']:.0f}"]
    return Table(columns, [Row(r["label"], _values(r), notes=[*([f"Left out of the averages of this mix: {_reason(out)}"] if out else []), *_about(e, r, left_out=False)])]), charts, notes


# ---------------------------------------------------------------------------
# version 4's notes
# ---------------------------------------------------------------------------

def _reason(out: Mapping[str, str]) -> str:
    return f"{out['reason']} ({out['person']}, {when(out['at'])[:10]})"


def _about(e: Everything, r: Mapping[str, Any], left_out: bool = True) -> List[str]:
    """What has to be known about the result of one file."""
    out = e.place(r)[1]["left_out"] if left_out and (r["id"], "") in e.places else None
    return [*([f"Left out of the average: {_reason(out)}"] if out else []), *about_run(r, e.again[r["id"]][1])]


def about_run(r: Mapping[str, Any], doubts: Sequence[str]) -> List[str]:
    """What was chosen by hand for a file, what is unusual or doubtful about it, and what has changed since."""
    test, inputs, out = r["test"], r["inputs"], []
    chosen = [f"{what} {text}." for what, (value, text) in runs._choices(test, inputs).items() if what != "Fitted tail" and value is not None]
    if "tail" in inputs and not r["error"]:
        out += [NO_TAIL] if not r["values"]["tail_success"] else [TAIL_OUT] if not inputs["tail"] else []
    return [*chosen, *out, *r["notes"], *doubts, *r["since"]]


def _added(e: Everything, table: Table) -> List[str]:
    """Version 4's notes, after version 3's own."""
    out = [n for row in table.every for n in row.said]
    if any(row.estimated for row in table.every):
        out.insert(0, ESTIMATE)
    if e.module.id == "hamburg":                         # what is about the file and not about one wheel
        [r] = e.done
        out += [f"{r['label']}: {n}" for n in about_run(r, e.again[r["id"]][1])]
    groups = list({id(g): g for r in e.done for g in e.groups if any(row["run"] == r["id"] for row in g["rows"])}.values())
    names = {r["id"]: r["label"] for r in e.here}

    def members(group: Mapping[str, Any], of: Collection[str]) -> List[str]:
        return [names[i] for i in dict.fromkeys(row["run"] for row in group["rows"]) if i in of]
    chosen, done = {r["id"] for r in e.runs}, {r["id"] for r in e.done}
    if table.statistics is None and e.module.id not in ("apa", "beam") and len(groups) > 1:
        out.append("There is no average, because these samples were not all tested in the same way.")
    if any(not g["averaged"] for g in groups):
        out.append(NO_AVERAGE)
    if e.module.single_export is False:
        for g in groups:
            rest = members(g, set(names) - chosen)
            if rest:                                     # so nobody takes this average for the one over every sample
                n = len(rest) + len(members(g, chosen))
                out.append(f"This report has {n - len(rest)} of the {n} samples that were tested in this way. Not in it: {listed(rest)}.")
    said = [("" if len(groups) == 1 else f"{listed(members(g, done))}: ") + g["name"] for g in groups]
    out.append(said[0] + "." if said[0].startswith("Conditions not") else f"Conditions: {'; '.join(said)}.")
    out += _voids(e.done)
    files = [f"{r['label']}: {r['file_name']}" for r in e.done if r["label"] != r["file_name"]]
    if files:
        out.append(f"Machine file{'s' * (len(files) > 1)}: {'; '.join(files)}.")
    elif e.module.id == "hamburg":                       # its rows are called after the wheels, so nothing else in the report names the file
        out.append(f"Machine file: {e.done[0]['file_name']}.")
    if e.mix["project"] and e.mix["project"] != e.mix["name"]:
        out.append(f"Mix: {e.mix['name']}.")
    return out


def _voids(done: Sequence[Mapping[str, Any]]) -> List[str]:
    """Which air voids these are: cut, compacted or typed in (M-5). A wheel test also lists its samples (M-4)."""
    if catalog.has_several(done[0]["test"]):
        used, voids = done[0]["inputs"]["samples"], done[0]["inputs"]["air_voids"]
        out = [f"Samples: {'; '.join(runs.sample_text(s) for s in used)}."] if used else []
        return out if voids["pct"] is None else [*out, f"Air voids: {runs.to_two(voids['pct']) if len(used) > 1 else voids['pct']}%, {VOIDS.get(voids['from'], voids['from'])}."]
    found: Dict[str, List[str]] = {}
    for r in done:
        if r["inputs"]["air_voids"]["pct"] is not None:
            found.setdefault(r["inputs"]["air_voids"]["from"], []).append(r["label"])
    if not found:
        return []
    whole = len(found) == 1
    return ["Air voids: " + "; ".join(VOIDS[source] + ("" if whole else f" for {listed(names)}") for source, names in found.items()) + "."]


# ---------------------------------------------------------------------------
# Dynamic Modulus
# ---------------------------------------------------------------------------

DM_COLUMNS = [Field("frequency", "Loading Frequency (Hz)", 3, fmt=".2E"), Field("E", "Dynamic Modulus E (psi)", 0), Field("std", "Standard Deviation (psi)", 0),
              Field("phase", "Phase Angle (degrees)", 1), Field("red", "Reduced Frequency (Hz)", 3, fmt=".2E"), Field("pred", "Predicted E (psi)", 0)]
MEASURED = ("ea", "vts", "free")            # the curves that are fitted to the measured E*, which has a standard deviation


def of_dm(library: Library, mix_id: str, set_id: str, key: str, typed: Mapping[str, Any]) -> Report:
    """The report of one master curve."""
    mix = library.mix(mix_id)
    one, done = dm.for_report(library, mix_id, set_id)
    if key not in CURVE_NAMES:
        raise LibraryError("Choose one of the master curves.")
    if key not in done.curves:
        raise LibraryError(f"{CURVE_NAMES[key]}: {done.outcome['errors'].get(key, 'this master curve has not been fitted yet.')}")
    table = dm_table(done, key)
    return Report(name="E-star", title=registry.get(dm.TEST).report_title, project=project(library, mix, typed), table=table, charts=dm_charts(done, key),
                  notes=[f"Fit: {', '.join(f'{k} = {v:.4g}' for k, v in done.curves[key].params.items())};  SSE = {done.curves[key].sse:.4g}", *dm_notes(one),
                         *([f"Mix: {mix['name']}."] if mix["project"] and mix["project"] != mix["name"] else [])], logo=logo(library), trail=Trail(dynamic=[(one, [key])], tables=[(CURVE_NAMES[key], table)]))


def dm_table(done: dm.Calculated, key: str) -> Table:
    sd = done.table.stdev_E if done.table is not None and key in MEASURED else None
    return Table(DM_COLUMNS, [Row(v.pop("specimen_id"), clean(v)) for v in run_dm.report_rows(done.curves[key], sd)])


def dm_charts(done: dm.Calculated, key: str) -> List[Chart]:
    rows = dm_table(done, key).rows
    measured, fitted = [r.values for r in rows if "frequency" in r.values], [r.values for r in rows if "red" in r.values]
    x = [v["frequency"] for v in measured]
    return [Chart(done.curves[key].title, "Loading Frequency (Hz)", "Dynamic Modulus (psi)", [Curve("Dynamic Modulus E (psi)", x, [v["E"] for v in measured], "marker"), Curve("Predicted E (psi)", [v["red"] for v in fitted], [v["pred"] for v in fitted])], log_x=True, log_y=True),
            Chart("Phase angle", "Reduced frequency (Hz)", "Phase Angle (Degrees)", [Curve("Phase Angle (degrees)", x, [v["phase"] for v in measured], "marker")], log_x=True)]


def dm_notes(one: Mapping[str, Any]) -> List[str]:
    """The specimens, how the curve was shifted, version 2's warnings, and what has changed since."""
    i = one["inputs"]
    used = [f"{s['label']}, {TABS[s['tab']]}" if s else f"specimen {n} (no sample chosen)" for n, s in enumerate(i["specimens"], 1) if any(f["specimen"] == n for f in i["files"])]
    return [*([f"Specimens: {'; '.join(used)}."] if used else []), f"Reference temperature: {i['ref_temp_c']:g}C. Test temperature used for shifting: {dm.TEMP_SOURCES[i['temp_source']]}.", *one["warnings"], *one["since"]]
