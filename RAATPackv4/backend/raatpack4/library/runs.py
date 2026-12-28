"""Machine files and their results (SPEC A-1 to A-3, M-3, M-5, M-6).

A run is one machine file loaded for one test. Every calculation is kept as its own result, with everything
that went into it. A result is never changed: correcting an input adds a new one.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import sqlite3
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy
import openpyxl
import scipy

from .. import __version__
from ..added import notes
from ..engine import charts
from ..engine import run as engine
from ..engine.equations._base import clean
from ..engine.io import dat
from ..engine.io.templates import Template
from ..engine.modules import registry
from . import catalog, conditions, files, headings, labels, links, match, samples
from .errors import LibraryError, NotFound
from .store import Library, _mix, new_id, now, record

MOST_POINTS = 5000                          # shown on screen at once; the calculation always uses every one
WRONG_TEMPLATE = ("The highest load is the very first reading. In a test, the load starts low and rises to a peak, so the file template is probably reading the wrong columns.")
# A Hamburg file read as APA gives ruts that look right but are not, because both have the same columns except for the center wheel.
OTHER_WHEEL_TEST = {"apa": "Its headings are those of a Hamburg file: it has no center wheel. Load it as Hamburg instead.",
                    "hamburg": "Its headings are those of an APA file: it has a center wheel. Load it as APA instead."}
SAME_WITHIN = 1e-6                          # another kind of computer can differ in the last few digits (plan, "Recheck")


# ---------------------------------------------------------------------------
# before saving
# ---------------------------------------------------------------------------

def preview(library: Library, mix_id: str, test: str, template: Optional[Template], loaded: Sequence[Tuple[str, bytes]]) -> List[Dict[str, Any]]:
    """How each file would be read, and the sample it probably tested. Nothing is saved."""
    catalog.get(test)
    found = samples.samples(library, mix_id)
    with library.open() as db:
        already = _already(db, mix_id, test)
    out = []
    for name, data in loaded:
        name, sha256 = files.plain_name(name), files.fingerprint(data)
        r = _calculate(test, name, data, _inputs(test, name, template))
        x, y = engine.main_curve(r) if r.data is not None else ([], [])
        wheels = _wheels(r) if len(x) and catalog.has_several(test) else []
        problem = (r.error or "") if not len(x) else _twice(name, already.get(sha256))
        already.setdefault(sha256, f"as {name}, in this list")
        out.append({"name": name, "problem": problem, "notes": r.notes, "warning": " ".join(filter(None, [_warning(r, template, name, data), _too_low(test, engine.result_values(r))])) if len(x) else "", "points": len(x),
                    "x": [] if wheels else clean(x), "y": [] if wheels else clean(y), "wheels": wheels, "recorded": conditions.recorded(r, name, data), "sample": None if catalog.has_several(test) else match.suggest(name, test, found)})
    return out


def _warning(r: engine.Run, template: Optional[Template], name: str, data: bytes) -> str:
    """What the wrong template, or a file of another test, usually looks like. It is only pointed out: the numbers stay, and the file can be saved (SPEC 5.5)."""
    if catalog.has_several(r.test):
        machine = ipc_test(data)
        return OTHER_WHEEL_TEST[r.test] if machine and machine != r.test else ""
    said = headings.otherwise(r.test, None if dat.is_dat(Path(name)) else template, name, data)
    if catalog.get(r.test).reader not in (registry.READER_XY, registry.READER_SCB, registry.READER_FOUR):
        return said                         # beam stiffness really is highest at the start
    _, load = engine.main_curve(replace(r, trim_x=None))
    return " ".join(filter(None, [said, WRONG_TEMPLATE if load.argmax() == 0 else ""]))


def ipc_test(data: bytes) -> str:
    """Which wheel test a file is from, by the headings of its readings. Empty when they do not say."""
    book = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        headings = [str(v).casefold() for v in next(book.worksheets[1].iter_rows(max_row=1, values_only=True), ()) if isinstance(v, str)]
    finally:
        book.close()
    if not any(h.startswith("left stroke") for h in headings):
        return ""
    return "apa" if any(h.startswith("center stroke") for h in headings) else "hamburg"


def _wheels(r: engine.Run) -> List[Dict[str, Any]]:
    """The readings of each wheel, as they are drawn. Version 2's reports say "middle" for the wheel its charts call "center"."""
    lines = [s for s in charts.test_chart(replace(r, result=None), "")["series"] if s["name"]]
    return [{**s, "name": s["name"].replace("Center", "Middle")} for s in lines]


def _already(db: sqlite3.Connection, mix_id: str, test: str) -> Dict[str, str]:
    return {r["file_sha256"]: f"as {r['file_name']}" for r in db.execute(
        "SELECT file_sha256, file_name FROM test_run WHERE mix_id = ? AND test = ? AND removed_at IS NULL", [mix_id, test])}


def _twice(name: str, where: Optional[str]) -> str:
    return f"This file is already loaded for this test, {where}. Loading it twice would count it twice." if where else ""


# ---------------------------------------------------------------------------
# saving
# ---------------------------------------------------------------------------

def load(library: Library, mix_id: str, person: str, test: str, template: Optional[Template],
         loaded: Sequence[Tuple[str, bytes]], entered: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Save machine files for one test and calculate each one, all of them or none.

    entered: for each file, "sample" (an ID, or None), "air_voids_pct" (used only without a sample), "dimensions" and "conditions".
    A wheel test has "samples" instead, a list of IDs.
    """
    m = catalog.get(test)
    if not loaded or len(loaded) != len(entered):
        raise LibraryError("Choose at least one machine file.")
    at, ready = now(), []
    for (name, data), values in zip(loaded, entered):
        name = files.plain_name(name)
        with library.open() as db:
            _mix(db, mix_id)
            inputs = _inputs(test, name, template, _used(db, mix_id, test, values), _dimensions(test, values.get("dimensions") or {}), conditions.checked(test, values.get("conditions") or {}))
        r = _calculate(test, name, data, inputs)
        if r.data is None or not len(engine.main_curve(r)[0]):
            raise LibraryError(f"{r.error} Nothing was saved.")
        ready.append((name, files.keep(library.folder, data), inputs, r))
    with library.save() as db:
        already = _already(db, mix_id, test)
        last = db.execute("SELECT COALESCE(MAX(position), 0) FROM test_run WHERE mix_id = ?", [mix_id]).fetchone()[0]
        for position, (name, sha256, inputs, r) in enumerate(ready, start=last + 1):
            if sha256 in already:
                raise LibraryError(f"{name}: {_twice(name, already[sha256])} Nothing was saved.")
            already[sha256] = f"as {name}"
            run_id = new_id()
            db.execute("INSERT INTO test_run (id, mix_id, position, test, file_name, file_sha256, at, person) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       [run_id, mix_id, position, test, name, sha256, at, person])
            _save_result(db, run_id, person, at, [], inputs, r)
            record(db, mix_id, person, "Loaded a machine file", field=m.name, new=name, at=at)
    return runs(library, mix_id)


def change(library: Library, mix_id: str, run_id: str, person: str, values: Mapping[str, Any], template: Optional[Template] = None) -> List[Dict[str, Any]]:
    """Calculate a run again with corrected inputs. The earlier result stays, and the new one says what changed.

    Only what is given is changed. The sample's name and air voids are always taken as they are now.
    values: "sample" ("samples" for a wheel test), "air_voids_pct", "dimensions", "conditions", "picks" (a point of None is found automatically again),
    "trim_x" (None is no trim) and "tail" (whether the fitted tail counts).
    """
    with library.save() as db:
        run, inputs, changed = _corrected(db, mix_id, run_id, values, template)
        if changed:
            r, at = _recalculate(library, run, inputs), now()
            _save_result(db, run_id, person, at, changed, inputs, r)
            for c in changed:
                record(db, mix_id, person, "Changed a test", field=f"{run['file_name']}: {c['field']}", old=c["old"], new=c["new"], at=at)
    return runs(library, mix_id)


def try_on(library: Library, mix_id: str, run_id: str, values: Mapping[str, Any], template: Optional[Template] = None) -> Dict[str, Any]:
    """What a correction would give. Nothing is saved, so a point can be tried until it is right, as version 2 allowed."""
    with library.open() as db:
        run, inputs, _ = _corrected(db, mix_id, run_id, values, template)
    r = _recalculate(library, run, inputs)
    if r.data is None:
        raise LibraryError(r.error or f"{run['file_name']} could not be read.")
    return {"chart": _drawing(r, _label(library, mix_id, run_id), inputs), "values": _values(r, inputs), "error": r.error or ""}


def _corrected(db: sqlite3.Connection, mix_id: str, run_id: str, values: Mapping[str, Any], template: Optional[Template]) -> Tuple[sqlite3.Row, Dict[str, Any], List[Dict[str, Any]]]:
    """A run, its inputs after a correction, and what that changes."""
    run = _run(db, mix_id, run_id)
    before = _inputs_of(_results(db, run_id)[-1])
    ids = [s["id"] for s in before["samples"]]
    same_sample = {**({"samples": ids} if catalog.has_several(run["test"]) else {"sample": ids[0] if ids else None}),
                   "air_voids_pct": before["air_voids"]["pct"] if before["air_voids"]["from"] == "typed" else None}
    given = {k: values[k] for k in ("sample", "samples", "air_voids_pct") if k in values}
    inputs = {**before, **_used(db, mix_id, run["test"], {**same_sample, **given})}
    if "dimensions" in values:
        inputs["dimensions"] = _dimensions(run["test"], {**before["dimensions"], **values["dimensions"]})
    if "conditions" in values:
        inputs["conditions"] = conditions.checked(run["test"], {**before["conditions"], **(values["conditions"] or {})})
    if template and not dat.is_dat(Path(run["file_name"])):
        inputs["template"] = template.to_dict()
        if inputs["template"] != before["template"]:                 # these were chosen on a curve that is now read differently
            inputs.update(picks={}, trim_x=None)
    _choose(run["test"], inputs, values)
    return run, inputs, _differences(run["test"], before, inputs)


def _choose(test: str, inputs: Dict[str, Any], values: Mapping[str, Any]) -> None:
    """Put what someone chose on the curve into the inputs."""
    m, picks = catalog.get(test), values.get("picks") or {}
    if any(k not in catalog.PICKS.get(test, {}) for k in picks) or (values.get("trim_x") is not None and not m.supports_trim):
        raise LibraryError(f"That point cannot be chosen for {m.name}.")
    if not all(v is None or math.isfinite(v) for v in (*picks.values(), values.get("trim_x"))):
        raise LibraryError("The point should be a number.")
    inputs["picks"] = {k: v for k, v in {**inputs["picks"], **picks}.items() if v is not None}
    if "trim_x" in values:
        inputs["trim_x"] = values["trim_x"]
    if values.get("tail") is not None:
        if not catalog.has_tail(test):
            raise LibraryError(f"{m.name} has no fitted tail.")
        inputs["tail"] = values["tail"]


def _recalculate(library: Library, run: sqlite3.Row, inputs: Dict[str, Any]) -> engine.Run:
    r = _calculate(run["test"], run["file_name"], files.read(library.folder, run["file_sha256"], run["file_name"]), inputs)
    if r.data is not None:
        _check_points(r)
    return r


def _check_points(r: engine.Run) -> None:
    """A point has to be on the part of the curve it is for. Elsewhere the calculation still gives numbers, but they mean nothing."""
    if r.test in catalog.WHEELS:
        return _check_slopes(r)
    pick = r.picks.get("inflection") if r.test == "scb" else None
    if r.trim_x is None and pick is None:
        return
    x, y = engine.main_curve(replace(r, trim_x=None))
    first, peak, last = float(x.min()) + 0.0, float(x[y.argmax()]), float(x.max())      # + 0.0 so a start of -0.0 reads 0.000
    if r.trim_x is not None and (not first <= r.trim_x <= last or engine.main_curve(r)[1].max() < y.max()):
        raise LibraryError(f"The curve should start before its peak, between {first:.3f} and {peak:.3f} mm. Trimming the peak off would change the maximum load.")
    if pick is not None and not peak <= pick <= last:
        raise LibraryError(f"The inflection point should be after the peak, between {peak:.3f} and {last:.3f} mm.")


def _check_slopes(r: engine.Run) -> None:
    """A slope has to be measured during the test, and creep comes before stripping."""
    for side in catalog.WHEELS[r.test]:
        creep, strip = r.picks.get(f"creep_{side}"), r.picks.get(f"strip_{side}")
        if creep is None and strip is None:
            continue
        cycles, w = getattr(r.data, f"cycles_{side}"), r.result and getattr(r.result, side)
        first, last = float(cycles[0]), float(cycles[-1])
        for x in (creep, strip):
            if x is not None and not first <= x <= last:
                raise LibraryError(f"The {side} wheel was measured from {catalog.at(r.test, first)} to {catalog.at(r.test, last)}. Choose a point between them.")
        if w and not w.creep_location < w.strip_location:
            raise LibraryError(f"The creep slope should be measured before the stripping slope. On the {side} wheel, creep would be at pass {w.creep_location:,.0f} and stripping at pass {w.strip_location:,.0f}.")


def remove(library: Library, mix_id: str, run_id: str, person: str) -> List[Dict[str, Any]]:
    """Take a file out of a mix. The file and its results are kept, but no longer shown."""
    with library.save() as db:
        run, at = _run(db, mix_id, run_id), now()
        db.execute("UPDATE test_run SET removed_at = ?, removed_by = ? WHERE id = ?", [at, person, run_id])
        record(db, mix_id, person, "Removed a machine file", field=catalog.get(run["test"]).name, old=run["file_name"], at=at)
    return runs(library, mix_id)


def _used(db: sqlite3.Connection, mix_id: str, test: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """The sample a file tested, and the air voids that go with its result: always the sample's own, cut or compacted (SPEC M-5).

    A wheel test has several samples. Each is kept with its own air voids, and their average goes with the result (SPEC M-4)."""
    several = catalog.has_several(test)
    if values.get("sample" if several else "samples"):
        raise LibraryError(f"One {catalog.get(test).name} file tests {'several samples' if several else 'one sample'}.")
    if values.get("samples"):
        found = [links.row(db, mix_id, i) for i in dict.fromkeys(values["samples"])]
        return {"samples": [as_used(s) for s in found], "air_voids": average_voids(found)}
    if values.get("sample"):
        s = links.row(db, mix_id, values["sample"])
        return {"samples": [{"id": s["id"], "label": labels.label(s["type"], s["number"]), "tab": s["tab"], "kind": s["kind"]}],
                "air_voids": {"pct": s["air_voids_pct"], "from": s["kind"]}}
    typed = values.get("air_voids_pct")
    if typed is not None and not 0 <= typed < 100:
        raise LibraryError("Air voids should be a percentage, such as 7.0.")
    return {"samples": [], "air_voids": {"pct": typed, "from": "" if typed is None else "typed"}}


def as_used(s: Mapping[str, Any]) -> Dict[str, Any]:
    """A sample as a result keeps it: with the air voids it had at the time."""
    return {"id": s["id"], "label": labels.label(s["type"], s["number"]), "tab": s["tab"], "kind": s["kind"], "air_voids_pct": s["air_voids_pct"]}


def average_voids(found: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The average air voids of several samples, and what it is taken over."""
    known, kinds = [s["air_voids_pct"] for s in found if s["air_voids_pct"] is not None], " and ".join(sorted({s["kind"] for s in found}, reverse=True))
    if len(found) == 1:
        source = kinds
    else:
        source = f"{len(found)} {kinds} samples"
        if known:
            source = "average of " + (f"{len(known)} of " if len(known) < len(found) else "") + source
    return {"pct": engine.column_statistics(known)[0], "from": source}


def sample_text(s: Mapping[str, Any], voids: bool = True) -> str:
    """A sample as the record puts it, with its own air voids where they are kept with it."""
    own = f", {s['air_voids_pct']}%" if s.get("air_voids_pct") is not None else ", no air voids" if voids else ""
    return f"{s['label']}, {labels.TABS[s['tab']]}, {s['kind']}{own}"


def _inputs(test: str, name: str, template: Optional[Template], used: Optional[Dict[str, Any]] = None, dimensions: Optional[Dict[str, Any]] = None,
            under: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """Everything a result depends on besides the file itself. A .dat file has a fixed layout, so it uses no template. A fitted tail
    counts until someone leaves it out, as in version 2."""
    return {"samples": [], "air_voids": {"pct": None, "from": ""}, **(used or {}), "dimensions": dimensions or {}, "conditions": under or {},
            "template": template.to_dict() if template and not dat.is_dat(Path(name)) else None, "picks": {}, "trim_x": None, **({"tail": True} if catalog.has_tail(test) else {})}


def _inputs_of(result: Mapping[str, Any]) -> Dict[str, Any]:
    """What a saved result was made from. Results from before conditions were added have none."""
    return {"conditions": {}, **json.loads(result["inputs"])}


def _template(inputs: Mapping[str, Any]) -> Optional[Template]:
    return Template.from_dict(inputs["template"]) if inputs["template"] else None


def _dimensions(test: str, values: Mapping[str, Any]) -> Dict[str, Optional[float]]:
    out = {}
    for f in catalog.dimensions(test):
        value = values.get(f.key)
        if value is not None and not (math.isfinite(value) and value > 0):
            raise LibraryError(f"{f.label} should be a number above zero.")
        out[f.key] = value
    return out


def _choices(test: str, inputs: Mapping[str, Any]) -> Dict[str, Tuple[Any, str]]:
    """Everything that can be chosen on the curve of a test: its exact value, and how the record puts it."""
    out = {}
    if catalog.get(test).supports_trim:
        x = inputs["trim_x"]
        out["Start of the curve"] = x, "not trimmed" if x is None else f"trimmed at {catalog.at(test, x)}"
    for key, label in catalog.PICKS.get(test, {}).items():
        x = inputs["picks"].get(key)
        out[label] = x, "automatic" if x is None else f"chosen at {catalog.at(test, x)}"
    if catalog.has_tail(test):
        out["Fitted tail"] = inputs["tail"], "counted" if inputs["tail"] else "left out"
    return out


def _differences(test: str, before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    several = catalog.has_several(test)
    sample = "Samples" if several else "Sample"

    def shown(inputs):
        t, voids = inputs["template"], inputs["air_voids"]["pct"]
        return {sample: "; ".join(sample_text(s, several) for s in inputs["samples"]) or None, "Air voids (%)": to_two(voids) if several and voids is not None else voids, "File template": t and t["name"],
                **{f.label: inputs["dimensions"].get(f.key) for f in catalog.dimensions(test)}, **{c["label"]: inputs["conditions"].get(c["key"]) for c in conditions.about(test)}}
    old, new = shown(before), shown(after)
    out = [{"field": k, "old": old[k], "new": new[k]} for k in new if old[k] != new[k]]
    if before["template"] != after["template"] and old["File template"] == new["File template"]:
        out.append({"field": "File template", "old": old["File template"], "new": f"{new['File template']} (edited)"})
    was, now_is = _choices(test, before), _choices(test, after)
    out += [{"field": k, "old": was[k][1], "new": now_is[k][1]} for k in was if was[k][0] != now_is[k][0]]
    if not out and before != after:                                      # the same name and values, but another sample
        out.append({"field": sample, "old": old[sample], "new": new[sample]})
    return out


def to_two(average: float) -> float:
    """An average with two decimals, rounded as Excel shows it, so that 6.475 gives 6.48. The saved input keeps every digit."""
    return float(Decimal(f"{average:.15g}").quantize(Decimal("0.01"), ROUND_HALF_UP))


def _save_result(db: sqlite3.Connection, run_id: str, person: str, at: str, changed: List[Dict[str, Any]], inputs: Dict[str, Any], r: engine.Run) -> None:
    text = [json.dumps(v, ensure_ascii=False, allow_nan=False) for v in (changed, inputs, _values(r, inputs))]
    db.execute("INSERT INTO result (run_id, at, person, changed, inputs, outcome, error, notes, program, calculations, made_with) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               [run_id, at, person, *text, r.error or "", json.dumps(r.notes, ensure_ascii=False), __version__, calculations(), made_with()])


# ---------------------------------------------------------------------------
# calculating
# ---------------------------------------------------------------------------

def _calculate(test: str, name: str, data: bytes, inputs: Mapping[str, Any]) -> engine.Run:
    return files.on_disk(name, data, lambda path: engine.run_file(
        test, path, _template(inputs), {**inputs["dimensions"], "air_voids": inputs["air_voids"]["pct"]}, inputs["picks"], inputs["trim_x"]))


def _values(r: engine.Run, inputs: Mapping[str, Any]) -> Dict[str, Any]:
    """Every result. The fracture energy of Cold SCB is the one with or without the fitted tail, as the engineer chose."""
    out = engine.result_values(r)
    if "tail" in inputs and r.result is not None:
        out["Gf_J_per_m2"] = clean(engine.cold_scb_fracture_energy(r.result, inputs["tail"]))
    return out


@lru_cache(maxsize=1)
def calculations() -> str:
    """The locked calculations this program has: the last approved change, and a short fingerprint of all of them together."""
    text = (Path(engine.__file__).parent / "fingerprints.json").read_text(encoding="utf-8")
    locked = json.loads(text)
    return f"{locked['locked_for']} {hashlib.sha256(json.dumps(locked['files'], sort_keys=True).encode()).hexdigest()[:12]}"


def made_with() -> str:
    return f"Python {platform.python_version()}, NumPy {numpy.__version__}, SciPy {scipy.__version__}, {platform.system()} {platform.machine()}"


# ---------------------------------------------------------------------------
# showing
# ---------------------------------------------------------------------------

def runs(library: Library, mix_id: str) -> List[Dict[str, Any]]:
    """Every machine file of a mix with its newest result, in the order they were loaded. Dynamic Modulus tests have many files each, and are in dm.py."""
    with library.open() as db:
        _mix(db, mix_id)
        mix_samples = {s["id"]: s for s in db.execute("SELECT * FROM sample WHERE mix_id = ?", [mix_id])}
        out = []
        for run in db.execute("SELECT * FROM test_run WHERE mix_id = ? AND test <> ? AND removed_at IS NULL ORDER BY position", [mix_id, catalog.DYNAMIC]).fetchall():
            every = _results(db, run["id"])
            newest = every[-1]
            inputs = _inputs_of(newest)
            out.append({**{k: run[k] for k in ("id", "test", "file_name", "file_sha256")}, "inputs": inputs, "values": json.loads(newest["outcome"]),
                        "needs_pick": bool(json.loads(newest["outcome"]).get("needs_pick")), "error": newest["error"], "notes": json.loads(newest["notes"]), "too_low": _too_low(run["test"], json.loads(newest["outcome"])), "since": _since(inputs, mix_samples),
                        **{k: newest[k] for k in ("at", "person", "program", "calculations", "made_with")},
                        "results": [{"at": r["at"], "person": r["person"], "changed": json.loads(r["changed"]), **_main(run["test"], json.loads(r["outcome"]))} for r in every]})
    for test in {r["test"] for r in out}:
        _name([r for r in out if r["test"] == test])
    return out


def _main(test: str, outcome: Dict[str, Any]) -> Dict[str, Any]:
    """The main result, and whether any of it was estimated past the end of the test. A rut like that is never shown without saying so (SPEC D-2)."""
    wheels = [outcome.get(side, {}) for side in catalog.WHEELS.get(test, ())]
    return {"main": (outcome.get("average", {}) if wheels else outcome).get(catalog.MAIN[test]), "estimated": any(w.get("estimated") for w in wheels)}


def _too_low(test: str, outcome: Mapping[str, Any]) -> str:
    """The wheels whose estimated rut is lower than what was already measured, in words (SPEC 5.5)."""
    return notes.too_low({side: outcome.get(side, {}) for side in catalog.WHEELS.get(test, ())})


def _together(used: List[Dict[str, Any]], tabs: bool) -> str:
    """"HAM · 1", or "HAM · 1, 2, 3" for a wheel test. Samples of another type or tab are added with a plus."""
    names: Dict[Tuple[str, str], List[str]] = {}
    for s in used:
        kind, _, number = s["label"].rpartition(" · ")
        names.setdefault((kind, s["tab"] if tabs else ""), []).append(number)
    return " + ".join(f"{labels.label(kind, ', '.join(numbers))}" + (f" ({labels.TABS[tab]})" if tab else "") for (kind, tab), numbers in names.items())


def _name(group: List[Dict[str, Any]]) -> None:
    """Each run is called by its sample. The tab is added when they come from different ones, and the file when a name repeats (SPEC M-1)."""
    several = len({s["tab"] for r in group for s in r["inputs"]["samples"]}) > 1
    for r in group:
        r["label"] = _together(r["inputs"]["samples"], several) or r["file_name"]
    names = [r["label"] for r in group]
    for r in group:
        if names.count(r["label"]) > 1:
            r["label"] += f" ({r['file_name']})"


def _since(inputs: Dict[str, Any], mix_samples: Mapping[str, Any]) -> List[str]:
    """What has changed about the sample since the result was saved. The result itself is left as it was."""
    out = []
    for s in inputs["samples"]:
        s_now = mix_samples.get(s["id"])
        if s_now is None:
            out.append(f"{s['label']} has been removed from this mix.")
            continue
        name = labels.label(s_now["type"], s_now["number"])
        if (name, s_now["tab"], s_now["kind"]) != (s["label"], s["tab"], s["kind"]):
            out.append(f"{s['label']} ({labels.TABS[s['tab']]}, {s['kind']}) is now {name} ({labels.TABS[s_now['tab']]}, {s_now['kind']}).")
        saved = s.get("air_voids_pct", inputs["air_voids"]["pct"])       # in a wheel test, each sample has its own
        if s_now["air_voids_pct"] != saved:
            old, new = ("blank" if v is None else f"{v}%" for v in (saved, s_now["air_voids_pct"]))
            out.append(f"The air voids of {name} are now {new}. This result was saved with {old}.")
    return out


def chart(library: Library, mix_id: str, run_id: str) -> Dict[str, Any]:
    """The chart of a run, drawn again from the stored file. `differs` says if that no longer gives the saved numbers, and `recorded` is what the file says about the test."""
    r, name, file_name, newest, data = _again(library, mix_id, run_id)
    inputs = json.loads(newest["inputs"])
    return {**_drawing(r, name, inputs), "warning": _warning(r, _template(inputs), file_name, data), "recorded": conditions.recorded(r, file_name, data), "differs": not _same(json.loads(newest["outcome"]), json.loads(json.dumps(_values(r, inputs))))}


def for_report(library: Library, mix_id: str, run_id: str) -> Tuple[engine.Run, List[str]]:
    """A run for the curves of a report, and what is doubtful about its file. Its numbers have to be the saved ones, or there is no report."""
    r, name, file_name, newest, data = _again(library, mix_id, run_id)
    inputs = _inputs_of(newest)
    if not _same(json.loads(newest["outcome"]), json.loads(json.dumps(_values(r, inputs)))):
        raise LibraryError(f"Calculating {name} again from its stored file gives different numbers than the saved ones, so no report was made. Find out why before you report them.")
    return r, _about_file(r, inputs, file_name, data)


def doubts(library: Library, mix_id: str, run: Mapping[str, Any]) -> List[str]:
    """What is doubtful about a saved result: its file, what was entered for it, or a sample that was changed later."""
    try:
        r, _, file_name, newest, data = _again(library, mix_id, run["id"])
    except LibraryError as error:
        return [str(error), *run["since"]]
    inputs = _inputs_of(newest)
    different = not _same(json.loads(newest["outcome"]), json.loads(json.dumps(_values(r, inputs))))
    return [*(["Calculating again from the stored file gives different numbers than the saved ones. Do not report them until the difference is explained."] if different else []), *_about_file(r, inputs, file_name, data), *run["since"]]


def _about_file(r: engine.Run, inputs: Mapping[str, Any], file_name: str, data: bytes) -> List[str]:
    return [*filter(None, [_warning(r, _template(inputs), file_name, data)]), *conditions.said_otherwise(r.test, inputs, conditions.recorded(r, file_name, data))]


def _drawing(r: engine.Run, name: str, inputs: Mapping[str, Any]) -> Dict[str, Any]:
    """Version 3's chart. A tail that is left out keeps its line, but its area is not coloured, because it is not counted."""
    out = charts.test_chart(r, name)
    if catalog.has_several(r.test):
        out["series"] = [s for s in out["series"] if s["name"] == name] + _wheels(r)
    return out if inputs.get("tail", True) else {k: v for k, v in out.items() if k != "shade_tail"}


def points(library: Library, mix_id: str, run_id: str) -> Dict[str, Any]:
    """The readings the calculation used, after the template was applied."""
    r, *_ = _again(library, mix_id, run_id)
    m, d = catalog.get(r.test), r.data
    if r.test == "beam":
        columns = {"Cycles": d.cycles, "Flexural stiffness (MPa)": d.stiffness, "Elastic modulus (MPa)": d.modulus, "Normalized modulus × cycles": d.normalized_modulus}
    elif catalog.has_several(r.test):
        columns = {f"{w['name']}, {what}": w[k] for w in _wheels(r) for k, what in (("x", "cycles"), ("y", "rut (mm)"))}
    elif m.reader == registry.READER_FOUR:
        columns = {"Time (s)": d.time, "Stroke (mm)": d.stroke, "Load (kN)": d.load, "COD (mm)": d.cod}
        if r.test == "dct" and r.result is not None:
            columns["Fitted CMOD (mm)"] = r.result.fitted_cod           # what the fracture energy is worked out from
    else:
        columns = dict(zip((m.x_label, m.y_label), engine.main_curve(r)))
    total = max(len(c) for c in columns.values())
    step = math.ceil(total / MOST_POINTS)
    return {"columns": list(columns), "total": total, "step": step, "rows": [[i + 1, *(clean(c[i]) if i < len(c) else None for c in columns.values())] for i in range(0, total, step)]}


def original(library: Library, mix_id: str, run_id: str) -> Tuple[str, bytes]:
    """The machine file exactly as it was loaded."""
    with library.open() as db:
        run = _run(db, mix_id, run_id)
    return run["file_name"], files.read(library.folder, run["file_sha256"], run["file_name"])


def _label(library: Library, mix_id: str, run_id: str) -> str:
    return next((r["label"] for r in runs(library, mix_id) if r["id"] == run_id), "")


def _again(library: Library, mix_id: str, run_id: str) -> Tuple[engine.Run, str, str, sqlite3.Row, bytes]:
    name = _label(library, mix_id, run_id)
    with library.open() as db:
        run = _run(db, mix_id, run_id)
        newest = _results(db, run_id)[-1]
    data = files.read(library.folder, run["file_sha256"], run["file_name"])
    r = _calculate(run["test"], run["file_name"], data, json.loads(newest["inputs"]))
    if r.data is None:
        raise LibraryError(r.error or f"{run['file_name']} could not be read.")
    return r, name, run["file_name"], newest, data


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(_same, a, b))
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=SAME_WITHIN)
    return a == b


def _run(db: sqlite3.Connection, mix_id: str, run_id: str) -> sqlite3.Row:
    run = db.execute("SELECT * FROM test_run WHERE id = ? AND mix_id = ? AND test <> ? AND removed_at IS NULL", [run_id, mix_id, catalog.DYNAMIC]).fetchone()
    if run is None:
        raise NotFound("This machine file is not in the mix.")
    return run


def _results(db: sqlite3.Connection, run_id: str) -> List[sqlite3.Row]:
    return db.execute("SELECT * FROM result WHERE run_id = ? ORDER BY id", [run_id]).fetchall()
