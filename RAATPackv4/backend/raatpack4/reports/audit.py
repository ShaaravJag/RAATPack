"""The audit pages of a report: what every number in it was made from (SPEC A-1, A-5).

Everything here is read from the saved record. Nothing is calculated, and a report without these pages has the same numbers.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict
from datetime import datetime
from typing import Any, Collection, Dict, List, Mapping, Optional, Sequence, Tuple

from .. import __version__
from ..engine.equations._base import Field
from ..engine.io import dat, ipc
from ..engine.io.ampt import MPA_TO_PSI
from ..engine.run import Run, main_curve
from ..library import catalog, compare, conditions, dm, exclusions, runs, samples, templates
from ..library.labels import TABS
from ..library.store import Library
from . import decisions
from .spec import ESTIMATE, ESTIMATED, STATISTICS, Audit, AuditPart, Row, Table, Trail, shown, when

TITLE = "Audit pages"
WHERE = "docs/calculation-decisions.md"
# What version 2 does to the readings of a channel, for each set of marks in a file template. Any other set does nothing.
CORRECTIONS = {(1, 0, 0): "starts at zero", (1, 1, 0): "starts at zero, sign changed", (0, 1, 0): "sign changed", (0, 1, 1): "ends at zero, sign changed", (0, 0, 1): "ends at zero, sign changed"}
# The columns that are read from a wheel test's file. They are always the same, so there is no file template.
WHEEL_FILE = {"apa": f"The second sheet: cycles in column {ipc.APA_COL_CYCLES}, and the rut of the left, middle and right wheel in columns {ipc.APA_COL_LEFT}, {ipc.APA_COL_CENTER} and {ipc.APA_COL_RIGHT}",
              "hamburg": f"The second sheet: passes in columns {ipc.HAM_COL_CYCLES_L} (left) and {ipc.HAM_COL_CYCLES_R} (right), and the average depth in columns {ipc.HAM_COL_DEPTH_L} (left) and {ipc.HAM_COL_DEPTH_R} (right)"}
NOT_SHOWN = {("scb", "strength_MPa")}       # its number does not fit its unit (D-11), so version 2 and 3's reports do not have it either
Lines = List[Tuple[str, str]]


def _called(test: str, label: str) -> str:
    """SCB · 1 says what it is. A file or sample with another name gets the test in front of it."""
    return label if label.casefold().startswith(test.casefold()) else f"{test}: {label}"


def attach(library: Library, mix_id: str, report: Any, person: str, at: datetime) -> Audit:
    """Give a report its ID and audit pages. `report` is one of a test, a master curve or a whole mix, and `person` is who makes it."""
    trail: Trail = report.trail
    entered = Entered(library, mix_id)
    applied: Dict[str, List[str]] = {}
    out, parts = exclusions.of(library, mix_id), []
    for r, run in trail.runs:
        name = _called(catalog.get(r["test"]).short, r["label"])
        found = decisions.of_run(r, run)
        parts.append(AuditPart(name, [*_file(library, r, run, entered, out), ("Decisions", _named(found))]))
        for k in found:
            applied.setdefault(k, []).append(name)
    for one, curves in trail.dynamic:
        name, found = _called("Dynamic Modulus", one["label"]), decisions.of_dm(one, curves)
        parts.append(AuditPart(name, [*_dynamic(one, curves, entered), ("Decisions", _named(found))], _readings(one)))
        for k in found:
            applied.setdefault(k, []).append(name)
    if trail.all_samples and entered.samples:
        parts.append(entered.part())
    exact = [(name, exactly(t)) for name, t in trail.tables]
    parts.append(AuditPart("Every number before rounding", [("What this is", "The numbers in the tables of this report with every digit the program has. The report shows the same ones with fewer decimals."),
                                                            *([("Averages", AVERAGES)] if any(t.statistics is not None for _, t in trail.tables) else []),
                                                            *([(ESTIMATED, ESTIMATE.removeprefix(ESTIMATED).strip())] if any(r.estimated for _, t in trail.tables for r in t.every) else [])], exact))
    if applied:
        parts.append(AuditPart("Calculation decisions behind these results", [*((k, f"{said} For {'; '.join(applied[k])}.") for k, said in decisions.lines(applied).items()),
                                                                              ("More about them", f"Each one is explained under its number in {WHERE}, which comes with the program.")]))
    # The end of the ID is the same for every report of the same results, whatever kind of file it is.
    same = hashlib.sha256(json.dumps([__version__, runs.calculations(), [asdict(p) for p in parts]], sort_keys=True, default=str).encode()).hexdigest()[:6].upper()
    report_id = f"{at:%Y%m%d-%H%M%S}-{same}"
    mix = library.mix(mix_id)
    about = [("Report ID", f"{report_id}. The last six characters stand for everything on these pages below this block, so two reports of the same results have the same ones."),
             ("Mix", mix["name"] + (f", project {mix['project']}" if mix["project"] else "")), ("Made", f"{at:%Y-%m-%d %H:%M:%S} (UTC{at:%z}) by {person or 'someone who did not enter a name'}. Every time on these pages is in the time of the computer that made the report."),
             ("Program", _program(__version__, runs.calculations())), ("Computer", runs.made_with()),
             ("Checked", f"For this report, each result was calculated again from its stored machine file, which still has the fingerprint it was stored with. It gave the saved numbers. A difference of up to {runs.SAME_WITHIN:.4%} would have been accepted, because another kind of computer can differ in the last digits.")]
    report.audit = Audit(report_id, [AuditPart(TITLE, about), *parts])
    report.notes.append(f"Report ID: {report_id}. The audit pages trace every number to its machine file.")
    return report.audit


AVERAGES = ("The average, the standard deviation of a sample (divided by n - 1) and the COV, which is the standard deviation ÷ the average × 100. Blanks and samples that are left out do not count. "
            "The air voids of a wheel test count once for each file.")


# ---------------------------------------------------------------------------
# one machine file
# ---------------------------------------------------------------------------

def _file(library: Library, r: Mapping[str, Any], run: Optional[Run], entered: "Entered", out: Mapping[Tuple[str, str], Mapping[str, str]]) -> Lines:
    """Everything a result was made from (A-1), and what has been changed since the first one (A-3)."""
    test, inputs, first = r["test"], r["inputs"], r["results"][0]
    sizes = [f"{f.label} {_plain(inputs['dimensions'].get(f.key))}" for f in catalog.dimensions(test)]
    under = [f"{label} {_plain(inputs['conditions'].get(key))}" for key, (label, _) in conditions.LABELS.items() if key in conditions.OF[test]]
    chosen = [_choice(what, value, text) for what, (value, text) in runs._choices(test, inputs).items()]
    left_out = [(f"{catalog.WHEEL_NAMES[wheel]} wheel: " if wheel else "") + f"{o['reason']} ({when(o['at'])}, {o['person']})" for (run_id, wheel), o in out.items() if run_id == r["id"]]
    voids, used = inputs["air_voids"], inputs["samples"]
    source = f"{_plain(voids['pct'])}%, {runs_from(voids['from'])}" if voids["pct"] is not None else "not entered"
    return [("Machine file", f"{r['file_name']}, loaded {when(first['at'])} by {first['person']}"),
            ("Fingerprint", f"SHA-256 {r['file_sha256']}"),
            ("How it is read", _layout(test, r["file_name"], inputs["template"])),
            *([("Readings used", _count(test, run))] if run is not None else []),
            ("Samples" if catalog.has_several(test) else "Sample", "; ".join(runs.sample_text(s, catalog.has_several(test)) for s in used) or "none chosen"),
            ("Air voids", source + (f". {entered.say([s['id'] for s in used])}" if used else "")),
            *([("Sizes", "; ".join(sizes))] if sizes else []),
            ("Conditions", "; ".join(under)),
            *([("The file says", said)] if (said := _written(library, r)) else []),
            ("Chosen by hand", "; ".join(chosen) or "nothing can be chosen for this test"),
            *([("Left out", "Not in the average. " + "; ".join(left_out))] if left_out else []),
            ("Calculated", f"{when(r['at'])} by {r['person']}, with {_program(r['program'], r['calculations'])}. {r['made_with']}"),
            *([("Could not be calculated", r["error"])] if r["error"] else _saved(test, r["values"])),
            *_earlier(r["results"], catalog.results(test)[0]["label"], lambda one: _main(test, one))]


def runs_from(source: str) -> str:
    """Where the air voids of a result came from, as the record has it."""
    return {"cut": "of the cut sample", "compacted": "of the compacted sample", "typed": "typed in for this result"}.get(source, source)


def _plain(value: Any) -> str:
    """A number as it was entered, or "blank"."""
    return "blank" if value is None else f"{value:,.15g}" if isinstance(value, (int, float)) else str(value)


def _saved(test: str, values: Mapping[str, Any]) -> Lines:
    """What the calculation gave for a file with every digit, also what is only in a note of the report. A line for each wheel."""
    names = {**catalog.ALSO, **{f.key: f.label for f in catalog.get(test).result_fields}}

    def said(some: Mapping[str, Any]) -> str:
        return "; ".join(f"{names[k]} = {_exact(v)}" for k, v in some.items() if k in names and (test, k) not in NOT_SHOWN and not isinstance(v, dict))
    wheels = [f"{k.capitalize() if k == 'average' else catalog.WHEEL_NAMES[k] + ' wheel'}: {said(v)}" for k, v in values.items() if isinstance(v, dict)]
    return [("Saved values" if n == 0 else "", line) for n, line in enumerate(wheels or [said(values)])]


def _exact(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return " / ".join(map(_exact, value))
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "blank" if value is None else value if isinstance(value, str) else repr(value)


def _choice(what: str, value: Any, text: str) -> str:
    return f"{what} {text}" + (f" (exactly {value!r})" if isinstance(value, float) and f"{value!r}" not in text else "")


def _program(version: str, calculations: str) -> str:
    change, _, fingerprint = calculations.partition(" ")
    return f"RAAT-Pack {version}, calculation files as approved with {change}, fingerprint {fingerprint}"


def _count(test: str, run: Run) -> str:
    if not catalog.has_several(test):
        return f"{len(main_curve(run)[0]):,}"
    return "; ".join(f"{w['name'].lower()} {len(w['x']):,}" for w in runs._wheels(run))


def _layout(test: str, file_name: str, t: Optional[Mapping[str, Any]]) -> str:
    """Which columns were read, in which unit, and what was done to them: every setting of the file template."""
    if t is None:
        return WHEEL_FILE.get(test) or "With the fixed layout that version 2 had for .dat files (decision F-4)"
    kind, marks = templates.KINDS[t["kind"]], t["transforms"]
    row = {name: key for key, name in kind["corrections"].items()}
    columns = []
    for key, name in kind["columns"].items():
        c = marks.get(row.get(name, ""), {})
        done = CORRECTIONS.get(tuple(int(c.get(k, 0)) for k in ("offset_start", "negative", "offset_end")))
        columns.append(", ".join(filter(None, [f"{name} in column {t['columns'][key]}", t["units"].get(key), done])))
    sheet = f"sheet {t['sheet']}, " if file_name.lower().endswith((".xlsx", ".xlsm")) else ""
    end = f"to row {t['data_end']:g}" if t["data_end"] is not None else "to the end"
    between = {",": "a comma", "\t": "a tab", ";": "a semicolon", " ": "a space"}.get(t["delimiter"], f'"{t["delimiter"]}"')
    text = "" if sheet else f", with {between} between the columns"
    return f"File template {t['name']} ({'built in' if t['builtin'] else 'made by the lab'}): {'; '.join(columns)}. Read from {sheet}row {t['data_start']} {end}{text}"


def _written(library: Library, r: Mapping[str, Any]) -> str:
    """What the machine file itself has about the size of the sample and the conditions."""
    names = {**{k: label for k, (label, _) in conditions.LABELS.items()}, "cycles": "Last cycle", "passes": "Last pass", **{f.key: f.label for f in catalog.dimensions(r["test"])}}
    return "; ".join(f"{names[k]} {_plain(v)}" for k, v in compare._said(library, r).items())


def _main(test: str, one: Mapping[str, Any]) -> str:
    """The main result of an earlier calculation."""
    c = catalog.results(test)[0]
    if one["main"] is None:
        return "no result"
    return f"{shown(one['main'], Field(c['key'], '', c['decimals'], fmt='.2E' if c['scientific'] else ''))}{ESTIMATED if one['estimated'] and not isinstance(one['main'], str) else ''}"


def _earlier(results: Sequence[Mapping[str, Any]], name: str = "", main: Any = None) -> Lines:
    """Everything that was changed, with who did it. `name` is the main result and `main` gives it, before and after."""
    if len(results) == 1:
        return [("Changes", "none since it was first calculated")]
    out = []
    for before, now in zip(results, results[1:]):
        what = "; ".join(f"{c['field']} from {_plain(c['old'])} to {_plain(c['new'])}" for c in now["changed"])
        out.append(f"{when(now['at'])}, {now['person']}: {what}" + (f". {name} went from {main(before)} to {main(now)}" if main else ""))
    return [("Changes" if n == 0 else "", line) for n, line in enumerate(out)]


def _named(found: Collection[str]) -> str:
    return ", ".join(found) + ", explained at the end" if found else "none"


# ---------------------------------------------------------------------------
# a Dynamic Modulus test
# ---------------------------------------------------------------------------

def _dynamic(one: Mapping[str, Any], curves: Sequence[str], entered: "Entered") -> Lines:
    said, i = dm._shown(one["inputs"]), one["inputs"]

    def values(keys: Collection[str], source: Mapping[str, str] = {}) -> str:
        return "; ".join(f"{said[k][0]} {said[k][1]}" + (f" ({source[k]})" if k in source else "") for k in keys if said[k][1] is not None) or "not entered"
    used = [s["id"] for s in i["specimens"] if s]
    fits = [f"{dm.CURVES[k]}: " + "; ".join(f"{name} = {_exact(v)}" for name, v in (*c["params"].items(), ("SSE", c["sse"]), ("R² of the phase angle", c["phase_rsq"]))) for k in curves for c in [one["values"]["curves"][k]]]
    files = [(f"Machine file{'s' * (len(i['files']) > 1)}" if n == 0 else "", f"{f['name']}, {said[f['sha256']][1]}. SHA-256 {f['sha256']}") for n, f in enumerate(i["files"])]
    return [*files, *([("Binder G* file", f"{said['hirsch'][1]}. SHA-256 {i['hirsch']['sha256']}")] if i["hirsch"] else []),
            ("Specimens", values([f"specimen {n}" for n in range(1, len(i["specimens"]) + 1)]) + (f". {entered.say(used)}" if used else "")),
            ("Volumetrics", values(list(dm.VOLUMETRICS), i["volumetrics"]["from"] if i["volumetrics"] else {})), ("Binder", said["binder"][1] or "not entered"), ("Gradation", values(list(dm.GRADATION))),
            ("Shifting", values(["ref_temp_c", "temp_source"])),
            ("Added", f"{when(one['results'][0]['at'])} by {one['results'][0]['person']}"),
            ("Calculated", f"{when(one['at'])} by {one['person']}, with {_program(one['program'], one['calculations'])}. {one['made_with']}"),
            *(("Saved values" if n == 0 else "", f) for n, f in enumerate(fits)), *_earlier(one["results"])]


def _readings(one: Mapping[str, Any]) -> List[Tuple[str, Table]]:
    """The reading of every specimen behind each average, so an average can be traced to the files it was taken over."""
    t = one["values"]["table"]
    if not t:
        return []
    columns = [Field("frequency", "Frequency (Hz)"), *(Field(f"{k} {s['specimen']}", f"Specimen {s['specimen']}, {name}") for s in t["specimens"] for k, name in (("E_psi", "E* (psi)"), ("phase", "phase angle (°)")))]

    def of(specimen: Mapping[str, Any], average: Mapping[str, Any]) -> Mapping[str, Any]:
        """Its reading at the temperature and frequency of an average. It has none if its file is missing or was not measured there."""
        return next((r for r in specimen["rows"] if r["target_temp_f"] == average["target_temp_f"] and math.isclose(r["frequency"], average["frequency"], rel_tol=1e-9)), {})
    rows = [Row(f"{average['target_temp_f']:g}", {"frequency": average["frequency"], **{f"{k} {s['specimen']}": of(s, average).get(k) for s in t["specimens"] for k in ("E_psi", "phase")}}) for average in t["average"]]
    return [(f"What each specimen measured, at each target temperature (°F). E* is in MPa in the machine files, and 1 MPa is {MPA_TO_PSI} psi", exactly(Table(columns, rows, first="Temperature (°F)")))]


# ---------------------------------------------------------------------------
# the samples, and the numbers
# ---------------------------------------------------------------------------

class Entered:
    """How the samples of a mix were entered, and what was corrected since."""

    def __init__(self, library: Library, mix_id: str):
        self.samples = {s["id"]: s for s in samples.samples(library, mix_id)}
        self.how = samples.entered(library, mix_id)

    def say(self, ids: Sequence[str]) -> str:
        """In a few words, for the samples behind one result."""
        found: Dict[str, List[str]] = {}
        for i in ids:
            s, how = self.samples.get(i), self.how.get(i)
            if s is None or how is None:
                found.setdefault("no longer in the mix", []).append("a sample" if s is None else s["label"])
            else:
                line = f", line {how['line']} of the table" if how["line"] is not None and len(ids) == 1 else ""
                found.setdefault(f"{'typed in' if how['line'] is None else 'pasted'} {when(how['at'])} by {how['person']}{line}", []).append(s["label"])
        out = [(how if len(found) == 1 else f"{', '.join(names)}: {how}") for how, names in found.items()]
        voids = [self._edit(self.samples[i], e) for i in ids if i in self.samples for e in self.samples[i]["edits"] if e["field"] == "air_voids_pct"]
        text = "; ".join([*out, *voids])
        return f"The sample{'s were' if len(ids) > 1 else ' was'} {text}" if len(found) == 1 else text

    def _edit(self, s: Mapping[str, Any], e: Mapping[str, Any]) -> str:
        name = {"air_voids_pct": "air voids", "dry_g": "weight in air", "in_water_g": "weight in water", "surface_dry_g": "SSD weight", "water_temp_c": "water temperature", "k": "k factor", "gmb": "Gmb", "gmm": "Gmm", "tab": "tab"}.get(
            e["field"], e["field"].removeprefix("extra:"))
        return f"{s['label']}, {TABS[s['tab']]}: {name} from {e['old'] or 'blank'} to {e['new'] or 'blank'}, {when(e['at'])} by {e['person']}"

    def part(self) -> AuditPart:
        """All the samples, for a report that lists them."""
        groups: Dict[str, List[str]] = {}
        for i, s in self.samples.items():
            how = self.how.get(i)
            entered = f"{'Typed in' if how['line'] is None else 'Pasted'} {when(how['at'])} by {how['person']}" if how else "Not recorded"
            groups.setdefault(f"{entered}, {TABS[s['tab']]}", []).append(s["label"] + (f" (line {how['line']})" if how and how["line"] is not None else ""))
        edits = [self._edit(s, e) for s in self.samples.values() for e in s["edits"]]
        return AuditPart("Samples", [("What this is", "The weights, specific gravities and air voids are those of the lab's table. The program checks them and never replaces them."),
                                     *(("Entered" if n == 0 else "", f"{how}: {', '.join(names)}") for n, (how, names) in enumerate(groups.items())),
                                     *(("Corrected" if n == 0 else "", line) for n, line in enumerate(edits))])


def exactly(t: Table) -> Table:
    """The same table with every number as it is stored, written out in full."""
    def text(value: Any, estimated: bool = False) -> Any:
        return value if value is None else _exact(value) + (ESTIMATED if estimated and not isinstance(value, str) else "")
    rows = [Row(r.name, {f.key: text(r.values.get(f.key), f.key in r.estimated) for f in t.columns}) for r in t.rows]
    if t.statistics is not None:
        rows += [Row(name, {f.key: text(t.statistics[f.key][k], k < 2 and t.estimated(f.key)) for f in t.columns}) for k, name in enumerate(STATISTICS)]
    rows += [Row(f"{r.name} (left out)", {f.key: text(r.values.get(f.key), f.key in r.estimated) for f in t.columns}) for r in t.left_out]
    return Table(t.columns, rows, first=t.first)
