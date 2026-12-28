"""New in version 4: one report for a whole mix, with its samples, their air voids, every test and the averages (SPEC C-7, S-8, plan task 45).

Nothing is calculated here. Every number is a saved result, or an average or trend line that the side by side page shows as well, rounded only for display.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from openpyxl import Workbook
from openpyxl.drawing.image import Image as Picture
from openpyxl.styles import Font

from ..added.notes import too_low
from ..engine.equations._base import Field
from ..engine.equations.hamburg import MAX_RUT, MAX_RUT_AT_PASSES
from ..engine.modules import registry
from ..library import catalog, compare, dm, runs, samples, settings
from ..library.errors import LibraryError
from ..library.labels import TABS
from ..library.store import Library
from . import excel, pdf
from .builders import BELOW, VOIDS, _reason, about_run, curve, dm_charts, listed, logo
from .spec import ESTIMATE, FOOTER, NEW, Audit, Chart, Curve, Row, Table, Trail

# The colours of the side by side page, in the order in which the files were loaded.
COMPARED = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
# The numbers of a sample, with the decimals of the lab's table.
WEIGHTS = [Field("dry_g", "Wt in air (g)", 1), Field("in_water_g", "Wt in water (g)", 1), Field("surface_dry_g", "SSD (g)", 1), Field("water_temp_c", "Water temp (°C)", 1), Field("k", "k factor", 6),
           Field("gmb", "Gmb", 3), Field("gmm", "Gmm", 3), Field("air_voids_pct", "Air voids (%)", 1)]
CHART = 0.31                                # the height of a chart on a page
SEE = "See below"                           # beside an average that has a warning


@dataclass
class Part:
    heading: str = ""
    table: Optional[Table] = None
    notes: List[str] = field(default_factory=list)
    charts: List[Chart] = field(default_factory=list)


@dataclass
class Section:
    """One sheet of the Excel file, and one chapter of the PDF."""
    name: str
    parts: List[Part]


@dataclass
class MixReport:
    title: str
    block: List[Tuple[Tuple[str, str], Tuple[str, str]]]
    sections: List[Section]
    logo: Optional[Path] = None
    footer: str = FOOTER
    example: str = ""
    trail: Trail = field(default_factory=Trail)
    audit: Optional[Audit] = None

    @property
    def notes(self) -> List[str]:
        """The notes on the first page."""
        return self.sections[0].parts[-1].notes


def of_mix(library: Library, mix_id: str, typed: Mapping[str, Any]) -> MixReport:
    """Everything that is saved about a mix. `typed` has the date and who made the report."""
    mix, side, tests = library.mix(mix_id), compare.side_by_side(library, mix_id, reported=True), dm.tests(library, mix_id)
    found = samples.samples(library, mix_id)
    if not found and not side["runs"] and not tests:
        raise LibraryError("This mix has no samples and no tests yet, so there is nothing to report.")
    of_runs = {r["id"]: r for r in side["runs"]}
    again = {i: runs.for_report(library, mix_id, i) for i, r in of_runs.items() if not r["error"]}
    dynamic = [dm.for_report(library, mix_id, t["id"]) for t in tests]
    sections = [Section("Summary", _summary(mix, side["tests"], tests, of_runs, again))]
    if found:
        sections.append(Section("Samples", _samples(found)))
    sections += [Section(catalog.get(t["test"]).short, _test(t, of_runs, again)) for t in side["tests"]]
    sections += [Section("Dynamic Modulus" + (f" {n}" if len(tests) > 1 else ""), _dm(one, done)) for n, (one, done) in enumerate(dynamic, 1)]
    block = [(("Mix:", mix["name"]), ("Institution:", settings.read(library.folder)["institution"])), (("Project Name:", mix["project"]), ("Client:", mix["client"])),
             (("Mix Type:", mix["mix_type"]), ("Date:", typed.get("date") or "")), (("Binder:", mix["binder"]), ("Technician:", typed.get("technician") or ""))]
    trail = Trail([(r, again[i][0] if i in again else None) for i, r in of_runs.items()], [(one, list(one["values"]["curves"])) for one, _ in dynamic],
                  [(f"{s.name}: {p.heading}" if p.heading else s.name, _numbers(p.table)) for s in sections for p in s.parts if p.table], all_samples=True)
    return MixReport(f"Mix report: {mix['name']}", block, sections, logo(library), trail=trail)


def _numbers(t: Table) -> Table:
    """A table for the audit pages, where there are no warnings below it to see."""
    return replace(t, columns=[f for f in t.columns if f.key != "warnings"])


# ---------------------------------------------------------------------------
# what is in it
# ---------------------------------------------------------------------------

def _field(column: Mapping[str, Any]) -> Field:
    return Field(column["key"], column["label"], column["decimals"], fmt=".2E" if column["scientific"] else "")


def _over(test: str, n: int) -> str:
    return f"{n} {'wheel' if catalog.has_several(test) else 'sample'}{'' if n == 1 else 's'}"


def _is_estimate(row: Mapping[str, Any]) -> bool:
    return row["estimated"] and row["values"]["max_rut_mm"] != MAX_RUT


def _summary(mix: Mapping[str, Any], tests: Sequence[Mapping[str, Any]], dms: Sequence[Mapping[str, Any]], of_runs: Mapping[str, Any], again: Mapping[str, Any]) -> List[Part]:
    """The main result of every group that was tested in the same way, and what is doubtful about the results in it (SPEC 5.5)."""
    columns = [Field("tested", "Tested"), Field("result", "Main result"), Field("n", "Average of"), Field("air_voids", "Average air voids (%)", 2), Field("average", "Average", 2), Field("sd", "Std Dev", 2), Field("cov", "COV (%)", 1)]
    rows, notes, warnings = [], [], []
    for t in tests:
        main = _field(t["columns"][0])
        counted: Dict[str, List[str]] = {}                                                      # the wheels of each file that are in an average
        for r in (r for g in t["groups"] for r in g["rows"] if not r["left_out"]):
            counted.setdefault(r["run"], []).append(r["wheel"])
        doubtful = {i: said for i, sides in counted.items() if (said := [*_doubts(of_runs[i], again), *_too_low(of_runs[i], sides)])}
        for one in dict.fromkeys(d for said in doubtful.values() for d in said):               # once, with every sample it is about
            warnings.append(f"{catalog.get(t['test']).short}, {listed([of_runs[i]['label'] for i, said in doubtful.items() if one in said])}: {one}")
        for g in t["groups"]:
            s = g["columns"][main.key]
            estimated = any(_is_estimate(r) for r in g["rows"] if not r["left_out"]) and s["average"] != MAX_RUT
            rows.append(Row(catalog.get(t["test"]).short, {"tested": g["name"], "result": main.label, "n": _over(t["test"], s["n"]) if g["averaged"] else "", "air_voids": g["air_voids"]["average"], **{k: s[k] for k in ("average", "sd", "cov")}, "warnings": SEE if any(r["run"] in doubtful and not r["left_out"] for r in g["rows"]) else None},
                            ("average", "sd") if estimated else (), fields={"average": main, "sd": main}))
            if out := sum(bool(r["left_out"]) for r in g["rows"]):
                notes.append(f"{catalog.get(t['test']).short}, {g['name']}: {_over(t['test'], out)} left out of the average. The reason is with the test.")
            if g["new"]:
                notes.append(f"{catalog.get(t['test']).short}, {g['name']}: {_new_average(g)}")
            if not g["averaged"]:
                notes.append(f"{catalog.get(t['test']).short}, {g['name']}: {g['notes'][0]}")
    for d in dms:
        rows.append(Row("Dynamic Modulus", {"tested": d["label"], "result": f"{n} master curve{'s' * (n > 1)}" if (n := len(d["values"]["curves"])) else "No master curve yet", "warnings": SEE if d["warnings"] or d["since"] else None}))
        warnings += [f"Dynamic Modulus, {d['label']}: {said}" for said in (*d["warnings"], *d["since"])]
    if any(r.estimated for r in rows):
        notes.insert(0, ESTIMATE)
    details = [f"Gmm of the mix: {mix['gmm']}."] if mix["gmm"] is not None else []
    notes = [*notes, *details, *([f"Notes about the mix: {mix['notes']}"] if mix["notes"] else [])] if rows else ["No test has been added yet.", *details]
    if not warnings:
        return [Part("Averages", Table(columns, rows, first="Test") if rows else None, notes)]
    return [Part("Averages", Table([*columns, Field("warnings", "Warnings")], rows, first="Test")), Part("Warnings: check these before you use the averages", None, warnings), Part("", None, notes)]


def _doubts(run: Mapping[str, Any], again: Mapping[str, Any]) -> List[str]:
    """What makes a result doubtful: its file, what was entered for it, or a sample that was changed later. The page of the test says the same."""
    if run["error"]:
        return [f"This file could not be calculated, so it is not in the average: {run['error']}"]
    return [*(["This is only an estimate until a point is chosen on its curve."] if run["needs_pick"] else []), *again[run["id"]][1], *run["since"]]


def _too_low(run: Mapping[str, Any], sides: Sequence[str]) -> List[str]:
    """Estimated ruts that are lower than what was already measured. The page of the test says it with each wheel."""
    return [said] if run["test"] in catalog.WHEELS and (said := too_low({side: run["values"].get(side, {}) for side in sides})) else []


def _new_average(group: Mapping[str, Any]) -> str:
    return f"{NEW}: an average over the wheels of {len({r['run'] for r in group['rows'] if not r['left_out']})} files. Version 2 averaged only the wheels of one file."


def _samples(found: Sequence[Mapping[str, Any]]) -> List[Part]:
    named, out = {s["id"]: s for s in found}, []
    for tab, name in TABS.items():
        here = [s for s in found if s["tab"] == tab]
        if not here:
            continue
        beside = list(dict.fromkeys(k for s in here for k in s["extra"]))
        columns = [Field("kind", "Compacted or cut"), *(f for f in WEIGHTS if any(s[f.key] is not None for s in here)), *([Field("cut_from", "Cut from")] if any(s["cut_from"] for s in here) else []),
                   *(Field(f"extra:{k}", k) for k in beside)]
        rows = [Row(s["label"], {**s, "cut_from": _source(named.get(s["cut_from"])), **{f"extra:{k}": v for k, v in s["extra"].items()}}, notes=s["notes"]) for s in here]
        out.append(Part(f"{name}: {len(here)} sample{'s' * (len(here) > 1)}", Table(columns, rows, first="Sample"), [n for r in rows for n in r.said]))
    types = sorted((t for t in samples.types(list(found)) if t["with_air_voids"]), key=lambda t: list(TABS).index(t["tab"]))
    columns = [Field("tab", "Tab"), Field("kind", "Compacted or cut"), Field("n", "Samples", 0), Field("with", "With air voids", 0), Field("average", "Average air voids (%)", 2), Field("sd", "Std Dev", 2)]
    rows = [Row(t["type"], {"tab": TABS[t["tab"]], "kind": t["kind"], "n": len(t["samples"]), "with": t["with_air_voids"], "average": t["average"], "sd": t["sd"]}) for t in types]
    return out + ([Part(f"Air voids of each sample type ({NEW})", Table(columns, rows, first="Sample type"))] if rows else [])


def _source(sample: Optional[Mapping[str, Any]]) -> Optional[str]:
    return sample and f"{sample['label']}, {TABS[sample['tab']]}"


def _test(t: Mapping[str, Any], of_runs: Mapping[str, Any], again: Mapping[str, Any]) -> List[Part]:
    """One test: a table for each group that was tested in the same way, every curve, and the trend lines."""
    test, m = t["test"], catalog.get(t["test"])
    here = [r for r in of_runs.values() if r["test"] == test]
    out = [_group(test, g, t["columns"], of_runs) for g in t["groups"]]
    about = [f"{r['label']}: {n}" for r in here for n in ([f"This file could not be calculated: {r['error']}"] if r["error"] else about_run(r, again[r["id"]][1]))]
    about += _sizes(test, here)
    if catalog.has_several(test):
        about += [f"{r['label']}: {'; '.join(runs.sample_text(s) for s in r['inputs']['samples'])}." for r in here if r["inputs"]["samples"]]
    voids: Dict[str, List[str]] = {}
    for r in here:
        if r["inputs"]["air_voids"]["pct"] is not None:
            source = r["inputs"]["air_voids"]["from"]
            voids.setdefault(VOIDS.get(source, source), []).append(r["label"])
    if voids:
        about.append("Air voids: " + "; ".join(source + ("" if len(voids) == 1 else f" for {listed(names)}") for source, names in voids.items()) + ".")
    files = [f"{r['label']}: {r['file_name']}" for r in here if r["label"] != r["file_name"]]
    if files:
        about.append(f"Machine files: {'; '.join(files)}.")
    drawn = _curves(test, t["groups"], here, again)
    charts = [Chart(m.chart_title, *(("COD (mm)", "Load (kN)") if catalog.has_tail(test) else (m.x_label, m.y_label)), drawn, x_range=(0, MAX_RUT_AT_PASSES) if test == "hamburg" else None,
                    y_min=0 if catalog.has_several(test) else None, log_x=test == "beam", log_y=test == "beam")] if drawn else []
    out.append(Part("", None, about, charts))
    return out + _trends(t, of_runs)


def _sizes(test: str, here: Sequence[Mapping[str, Any]]) -> List[str]:
    """The sizes that were entered, because most results depend on them. Once, when every sample has the same."""
    named: Dict[str, List[str]] = {}
    for r in here:
        sizes = ", ".join(f"{f.label} {r['inputs']['dimensions'][f.key]:,.10g}" for f in catalog.dimensions(test) if r["inputs"]["dimensions"].get(f.key) is not None)
        if sizes:
            named.setdefault(sizes, []).append(r["label"])
    return ["Sizes: " + "; ".join(sizes + ("" if len(named) == 1 else f" for {listed(names)}") for sizes, names in named.items()) + "."] if named else []


def _named(row: Mapping[str, Any], of_runs: Mapping[str, Any]) -> str:
    run = of_runs[row["run"]]
    return f"{run['label']}, {catalog.WHEEL_NAMES[row['wheel']].lower()} wheel" if row["wheel"] else run["label"]


def _group(test: str, g: Mapping[str, Any], columns: Sequence[Mapping[str, Any]], of_runs: Mapping[str, Any]) -> Part:
    several, voids = catalog.has_several(test), g["air_voids"]
    fields = [Field("air_voids", "Air voids (%)", 2 if several else 1), *map(_field, columns)]
    rows, left_out = [], []
    for r in g["rows"]:
        wheel = of_runs[r["run"]]["values"].get(r["wheel"]) if test in catalog.WHEELS and r["wheel"] else None
        notes = [*([f"Left out of the average: {_reason(r['left_out'])}"] if r["left_out"] else []), *(wheel["notes"] if wheel else []), *([BELOW] if r["below_measured"] else [])]
        (left_out if r["left_out"] else rows).append(Row(_named(r, of_runs), {"air_voids": r["air_voids"], **r["values"]}, ("max_rut_mm",) if _is_estimate(r) else (), notes))
    statistics = None
    if g["averaged"] and rows and len(g["rows"]) > 1:
        statistics = {k: (s["average"], s["sd"], s["cov"]) for k, s in (("air_voids", voids), *g["columns"].items())}
    # The air voids belong to a file. With two wheels in a file they are in two rows, and still count once.
    t = Table(fields, rows, statistics, left_out, "Sample" if not several else "Wheel", plain=("air_voids",) if several else ())
    average = f": average of {_over(test, g['counted'])}" if statistics else ""
    notes = [*([ESTIMATE] if any(r.estimated for r in t.every) else []), *([_new_average(g)] if g["new"] else []), *g["notes"], *(n for r in t.every for n in r.said)]
    return Part(g["name"] + average, t, notes)


def _curves(test: str, groups: Sequence[Mapping[str, Any]], here: Sequence[Mapping[str, Any]], again: Mapping[str, Any]) -> List[Curve]:
    """Every curve of a test, each with the colour it has on the side by side page."""
    of_runs, rows, out = {r["id"]: r for r in here}, [r for g in groups for r in g["rows"]], []
    for at, r in enumerate(row for run in here for row in rows if row["run"] == run["id"]):
        if r["failed"]:
            continue
        run = again[r["run"]][0]
        if r["wheel"]:
            found = next(s for s in runs._wheels(run) if s["name"] == f"{catalog.WHEEL_NAMES[r['wheel']]} wheel")
            x, y = found["x"], found["y"]
        else:
            x, y = (run.data.cod, run.data.load) if catalog.has_tail(test) else runs.engine.main_curve(run)
        out.append(curve(_named(r, of_runs) + (" (left out)" if r["left_out"] else ""), x, y, "dashed" if at // len(COMPARED) % 2 else "line", COMPARED[at % len(COMPARED)]))
    return out


def _digits(value: float) -> Field:
    """Five digits that count, as on the screen, so a slope of -0.0000123 is not shown as zero."""
    size = abs(value)
    if size and not 1e-3 <= size < 1e5:
        return Field("", "", fmt=".4E")
    return Field("", "", dp=max(0, 4 - math.floor(math.log10(size))) if size else 0)


def _trends(t: Mapping[str, Any], of_runs: Mapping[str, Any]) -> List[Part]:
    """The straight lines against air voids, where there are enough samples for one."""
    columns = [*([Field("tested", "Tested")] if len(t["groups"]) > 1 else []), Field("intercept", "Intercept a"), Field("slope", "Slope b"), Field("r2", "R²", 3), Field("lowest", "From air voids (%)", 2), Field("highest", "To air voids (%)", 2),
               Field("samples", "Different air voids", 0)]
    rows, charts, main = [], [], t["columns"][0]
    for g in t["groups"]:
        for c in t["columns"]:
            line = g["trends"][c["key"]]
            if line["why_not"]:
                continue
            rows.append(Row(c["label"], {"tested": g["name"], **line}, fields={k: _digits(line[k]) for k in ("intercept", "slope")},
                            notes=[f"{_over(t['test'], line['without_air_voids'])} without air voids {'is' if line['without_air_voids'] == 1 else 'are'} not in this line."] if line["without_air_voids"] and c is main else []))
            if c is main:
                points = line["points"]
                charts.append(Chart(f"{main['label']}: {g['name']}" if len(t["groups"]) > 1 else main["label"], "Air voids (%)", main["label"],
                                    [Curve("Results", [p["air_voids"] for p in points], [p["value"] for p in points], "marker", COMPARED[0]), Curve("Straight line", line["line"]["x"], line["line"]["y"], "line", "#444444")]))
    if not rows:
        return []
    return [Part(f"Results against air voids ({NEW})", Table(columns, rows, first="Result"), ["Result = a + b × air voids (%), a straight line by least squares. R² says how close the results are to the line, not that air voids are the cause.",
                                                                                          *(n for r in rows for n in r.said)], charts)]


def _dm(one: Mapping[str, Any], done: dm.Calculated) -> List[Part]:
    """One Dynamic Modulus test: what was entered, the averages that every curve starts from, and the master curves."""
    said, inputs, values = dm._shown(one["inputs"]), one["inputs"], one["values"]

    def entered(name: str, keys: Sequence[str]) -> List[str]:
        parts = [f"{said[k][0]} {said[k][1]}" for k in keys if said[k][1] is not None]
        return [f"{name}: {'; '.join(parts)}."] if parts else []
    notes = [*entered("Specimens", [f"specimen {n}" for n, _ in enumerate(inputs["specimens"], 1)]), *entered("Volumetrics", list(dm.VOLUMETRICS)), *entered("Entered", ["binder", "hirsch"]), *entered("Gradation", list(dm.GRADATION)),
             *entered("Files", [f["sha256"] for f in inputs["files"]]), *entered("Shifting", ["ref_temp_c", "temp_source"]), *one["warnings"], *one["since"]]
    out = []
    if values["table"]:
        columns = [Field("frequency", "Frequency (Hz)", 2), Field("chamber_temp_f", "Chamber temperature (°F)", 1), Field("E_psi", "Average E* (psi)", 0), Field("stdev_E", "Std Dev E* (psi)", 0), Field("cov_E", "COV E* (%)", 1),
                   Field("phase", "Average phase angle (°)", 1), Field("stdev_phase", "Std Dev phase angle (°)", 1), Field("cov_phase", "COV phase angle (%)", 1)]
        n = len(values["table"]["specimens"])
        out.append(Part(f"{one['label']}: averages of {n} specimen{'s' * (n > 1)}", Table(columns, [Row(f"{r['target_temp_f']:g}", r) for r in values["table"]["average"]], first="Target temperature (°F)")))
    out.append(Part("" if out else one["label"], None, notes))
    if values["curves"]:
        names = list(dict.fromkeys(k for c in values["curves"].values() for k in c["params"]))
        rows = [Row(dm.CURVES[key], {**c["params"], "sse": c["sse"], "phase_rsq": c["phase_rsq"]}, fields={k: _digits(v) for k, v in (*c["params"].items(), ("sse", c["sse"]))}) for key, c in values["curves"].items()]
        out.append(Part("Master curves", Table([*(Field(k, k) for k in names), Field("sse", "SSE"), Field("phase_rsq", "R² of the phase angle", 4)], rows, first="Master curve"), charts=[c for key in done.curves for c in dm_charts(done, key)[:1]]))
    failed = [f"{dm.CURVES[k]}: {why}" for k, why in values["errors"].items() if k in dm.CURVES]
    return out + ([Part("", None, failed)] if failed else [])


# ---------------------------------------------------------------------------
# the Excel file
# ---------------------------------------------------------------------------

def excel_file(report: MixReport) -> bytes:
    """One sheet for each test. The averages are live formulas and the charts are pictures."""
    book, worked = Workbook(), {}
    book.remove(book.active)
    for n, section in enumerate(report.sections):
        ws = book.create_sheet(section.name)
        for column in "ABCDEFGHIJ":
            ws.column_dimensions[column].width = 16 if column == "A" else 14
        first = n == 0
        excel.text(ws, 1, 5 if first else 1, report.title if first else f"{section.name}: {report.block[0][0][1]}").font = Font(bold=True, size=12)
        if first:
            excel.block(ws, 2, report.block, 6)
            excel.logo(ws, report)
        r = 8 if first else 3
        for part in section.parts:
            r = _part(ws, part, r, worked)
        excel.text(ws, r, 1, report.footer).font = Font(italic=True, size=8, color="666666")
        excel.on_paper(ws)
    if report.audit:
        excel.audit(book, report.audit, report.footer, worked)
    excel.mark(book, report.example, {s.name: "A2" if n else "A7" for n, s in enumerate(report.sections)})
    return excel.finished(book, worked)


def _part(ws: Any, part: Part, r: int, worked: excel.Worked) -> int:
    wide = max(8, len(part.table.columns) + 1 if part.table else 0)
    if part.heading:
        excel.text(ws, r, 1, part.heading).font = excel.BOLD
        r += 1
    if part.table:
        r = excel.table(ws, part.table, r, worked) + 2
    for n in part.notes:
        excel.note(ws, r, n, wide)
        r += 1
    for k in range(0, len(part.charts), 2):
        for chart, column in zip(part.charts[k:k + 2], "AG"):
            picture = Picture(BytesIO(pdf.picture([chart])))
            picture.width, picture.height = 560, 350
            ws.add_image(picture, f"{column}{r + 1}")
        r += 20
    return r + 1


# ---------------------------------------------------------------------------
# the PDF
# ---------------------------------------------------------------------------

def pdf_file(report: MixReport) -> bytes:
    def heading(page: pdf.Pages) -> float:
        if len(page.figures) > 1:
            return pdf.short_heading(report.title)(page)
        pdf.logo(page, report.logo)
        pdf.title(page, report.title)
        pdf.project(page, report.block)
        return 0.75
    with pdf.ONE_AT_A_TIME:
        page = pdf.Pages(report.title, heading, report.footer, report.example)
        for n, section in enumerate(report.sections):
            page.need(0.40)                      # a test does not start at the bottom of a page
            if n:
                page.y -= 0.015
            page.words(section.name, 11, bold=True, italic=False, color="black", after=0.008)
            for part in section.parts:
                if part.heading:
                    page.need(0.10)
                    page.words(part.heading, 8.5, bold=True, italic=False, color="#1f4e79", after=0.004)
                if part.table:
                    page.table(part.table)
                for note in part.notes:
                    page.words(note)
                page.charts(part.charts, CHART)
                page.y -= 0.012
        if report.audit:
            pdf.audit(page, report.audit)
        pdf.numbered(page, report.audit)
        return page.finished()
