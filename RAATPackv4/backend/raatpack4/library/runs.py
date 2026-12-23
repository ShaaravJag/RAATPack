"""Machine files and their results (SPEC A-1 to A-3, M-3, M-5, M-6).

A run is one machine file loaded for one test. Every calculation is kept as its own result, with everything
that went into it. A result is never changed: correcting an input adds a new one.
"""
from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import platform
import re
import sqlite3
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy
import scipy

from .. import __version__
from ..engine import charts
from ..engine import run as engine
from ..engine.equations._base import clean
from ..engine.io import dat
from ..engine.io.templates import Template
from ..engine.modules import registry
from . import catalog, files, labels, links, match, samples
from .errors import LibraryError, NotFound
from .store import Library, _mix, new_id, now, record

MOST_POINTS = 5000                          # shown on screen at once; the calculation always uses every one
WRONG_TEMPLATE = ("The highest load is the very first reading. In a test, the load starts low and rises to a peak, so the file template is probably reading the wrong columns.")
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
        r = _calculate(test, name, data, _inputs(name, template))
        x, y = engine.main_curve(r) if r.data is not None else ([], [])
        problem = (r.error or "") if not len(x) else _twice(name, already.get(sha256))
        already.setdefault(sha256, f"as {name}, in this list")
        out.append({"name": name, "problem": problem, "notes": r.notes, "warning": _warning(r) if len(x) else "", "points": len(x), "x": clean(x), "y": clean(y),
                    "sample": match.suggest(name, test, found)})
    return out


def _warning(r: engine.Run) -> str:
    """What the wrong template usually looks like. It is only pointed out: the numbers stay, and the file can be saved (SPEC 5.5)."""
    if catalog.get(r.test).reader not in (registry.READER_XY, registry.READER_SCB):
        return ""                           # beam stiffness really is highest at the start
    _, load = engine.main_curve(replace(r, trim_x=None))
    return WRONG_TEMPLATE if load.argmax() == 0 else ""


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

    entered: for each file, "sample" (an ID, or None), "air_voids_pct" (used only without a sample) and "dimensions".
    """
    m = catalog.get(test)
    if not loaded or len(loaded) != len(entered):
        raise LibraryError("Choose at least one machine file.")
    at, ready = now(), []
    for (name, data), values in zip(loaded, entered):
        name = files.plain_name(name)
        with library.open() as db:
            _mix(db, mix_id)
            inputs = _inputs(name, template, _used(db, mix_id, values), _dimensions(test, values.get("dimensions") or {}))
        r = _calculate(test, name, data, inputs)
        if r.data is None or not len(engine.main_curve(r)[0]):
            raise LibraryError(f"{r.error} Nothing was saved.")
        ready.append((name, files.keep(library.folder, data), inputs, r))
    with library.open() as db:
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
    values: "sample", "air_voids_pct", "dimensions", "picks" (a point of None is found automatically again) and "trim_x" (None is no trim).
    """
    run, inputs, changed = _corrected(library, mix_id, run_id, values, template)
    if changed:
        r = _recalculate(library, run, inputs)
        at = now()
        with library.open() as db:
            _save_result(db, run_id, person, at, changed, inputs, r)
            for c in changed:
                record(db, mix_id, person, "Changed a test", field=f"{run['file_name']}: {c['field']}", old=c["old"], new=c["new"], at=at)
    return runs(library, mix_id)


def try_on(library: Library, mix_id: str, run_id: str, values: Mapping[str, Any], template: Optional[Template] = None) -> Dict[str, Any]:
    """What a correction would give. Nothing is saved, so a point can be tried until it is right, as version 2 allowed."""
    run, inputs, _ = _corrected(library, mix_id, run_id, values, template)
    r = _recalculate(library, run, inputs)
    if r.data is None:
        raise LibraryError(r.error or f"{run['file_name']} could not be read.")
    return {"chart": charts.test_chart(r, _label(library, mix_id, run_id)), "values": engine.result_values(r), "error": r.error or ""}


def _corrected(library: Library, mix_id: str, run_id: str, values: Mapping[str, Any], template: Optional[Template]) -> Tuple[sqlite3.Row, Dict[str, Any], List[Dict[str, Any]]]:
    """A run, its inputs after a correction, and what that changes."""
    with library.open() as db:
        run = _run(db, mix_id, run_id)
        before = json.loads(_results(db, run_id)[-1]["inputs"])
        same_sample = {"sample": before["samples"][0]["id"] if before["samples"] else None,
                       "air_voids_pct": before["air_voids"]["pct"] if before["air_voids"]["from"] == "typed" else None}
        inputs = {**before, **_used(db, mix_id, {**same_sample, **{k: values[k] for k in same_sample if k in values}})}
        if "dimensions" in values:
            inputs["dimensions"] = _dimensions(run["test"], {**before["dimensions"], **values["dimensions"]})
        if template and not dat.is_dat(Path(run["file_name"])):
            inputs["template"] = template.to_dict()
            if inputs["template"] != before["template"]:                 # these were chosen on a curve that is now read differently
                inputs.update(picks={}, trim_x=None)
        _choose(run["test"], inputs, values)
    return run, inputs, _differences(run["test"], before, inputs)


def _choose(test: str, inputs: Dict[str, Any], values: Mapping[str, Any]) -> None:
    """Put the points someone chose on the curve into the inputs."""
    m, picks = catalog.get(test), values.get("picks") or {}
    if any(k not in catalog.PICKS.get(test, {}) for k in picks) or (values.get("trim_x") is not None and not m.supports_trim):
        raise LibraryError(f"That point cannot be chosen for {m.name}.")
    if not all(v is None or math.isfinite(v) for v in (*picks.values(), values.get("trim_x"))):
        raise LibraryError("The point should be a number.")
    inputs["picks"] = {k: v for k, v in {**inputs["picks"], **picks}.items() if v is not None}
    if "trim_x" in values:
        inputs["trim_x"] = values["trim_x"]


def _recalculate(library: Library, run: sqlite3.Row, inputs: Dict[str, Any]) -> engine.Run:
    r = _calculate(run["test"], run["file_name"], files.read(library.folder, run["file_sha256"], run["file_name"]), inputs)
    if r.data is not None:
        _check_points(r)
    return r


def _check_points(r: engine.Run) -> None:
    """A point has to be on the part of the curve it is for. Elsewhere the calculation still gives numbers, but they mean nothing."""
    pick = r.picks.get("inflection") if r.test == "scb" else None
    if r.trim_x is None and pick is None:
        return
    x, y = engine.main_curve(replace(r, trim_x=None))
    first, peak, last = float(x.min()) + 0.0, float(x[y.argmax()]), float(x.max())      # + 0.0 so a start of -0.0 reads 0.000
    if r.trim_x is not None and (not first <= r.trim_x <= last or engine.main_curve(r)[1].max() < y.max()):
        raise LibraryError(f"The curve should start before its peak, between {first:.3f} and {peak:.3f} mm. Trimming the peak off would change the maximum load.")
    if pick is not None and not peak <= pick <= last:
        raise LibraryError(f"The inflection point should be after the peak, between {peak:.3f} and {last:.3f} mm.")


def remove(library: Library, mix_id: str, run_id: str, person: str) -> List[Dict[str, Any]]:
    """Take a file out of a mix. The file and its results are kept, but no longer shown."""
    with library.open() as db:
        run, at = _run(db, mix_id, run_id), now()
        db.execute("UPDATE test_run SET removed_at = ?, removed_by = ? WHERE id = ?", [at, person, run_id])
        record(db, mix_id, person, "Removed a machine file", field=catalog.get(run["test"]).name, old=run["file_name"], at=at)
    return runs(library, mix_id)


def _used(db: sqlite3.Connection, mix_id: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """The sample a file tested, and the air voids that go with its result: always the sample's own, cut or compacted (SPEC M-5)."""
    if values.get("sample"):
        s = links.row(db, mix_id, values["sample"])
        return {"samples": [{"id": s["id"], "label": labels.label(s["type"], s["number"]), "tab": s["tab"], "kind": s["kind"]}],
                "air_voids": {"pct": s["air_voids_pct"], "from": s["kind"]}}
    typed = values.get("air_voids_pct")
    if typed is not None and not 0 <= typed < 100:
        raise LibraryError("Air voids should be a percentage, such as 7.0.")
    return {"samples": [], "air_voids": {"pct": typed, "from": "" if typed is None else "typed"}}


def _inputs(name: str, template: Optional[Template], used: Optional[Dict[str, Any]] = None, dimensions: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Everything a calculation depends on besides the file itself. A .dat file has a fixed layout, so it uses no template."""
    return {"samples": [], "air_voids": {"pct": None, "from": ""}, **(used or {}), "dimensions": dimensions or {},
            "template": template.to_dict() if template and not dat.is_dat(Path(name)) else None, "picks": {}, "trim_x": None}


def _dimensions(test: str, values: Mapping[str, Any]) -> Dict[str, Optional[float]]:
    out = {}
    for f in catalog.dimensions(test):
        value = values.get(f.key)
        if value is not None and not (math.isfinite(value) and value > 0):
            raise LibraryError(f"{f.label} should be a number above zero.")
        out[f.key] = value
    return out


def _points(test: str, inputs: Mapping[str, Any]) -> Dict[str, Tuple[Optional[float], str]]:
    """Every point that can be chosen for a test: its exact value, and how the record puts it."""
    out = {}
    if catalog.get(test).supports_trim:
        x = inputs["trim_x"]
        out["Start of the curve"] = x, "not trimmed" if x is None else f"trimmed at {x:.3f} mm"
    for key, label in catalog.PICKS.get(test, {}).items():
        x = inputs["picks"].get(key)
        out[label] = x, "automatic" if x is None else f"chosen at {x:.3f} mm"
    return out


def _differences(test: str, before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    def shown(inputs):
        s, t = (inputs["samples"] or [None])[0], inputs["template"]
        return {"Sample": s and f"{s['label']}, {labels.TABS[s['tab']]}, {s['kind']}", "Air voids (%)": inputs["air_voids"]["pct"], "File template": t and t["name"],
                **{f.label: inputs["dimensions"].get(f.key) for f in catalog.dimensions(test)}}
    old, new = shown(before), shown(after)
    out = [{"field": k, "old": old[k], "new": new[k]} for k in new if old[k] != new[k]]
    if before["template"] != after["template"] and old["File template"] == new["File template"]:
        out.append({"field": "File template", "old": old["File template"], "new": f"{new['File template']} (edited)"})
    was, now_is = _points(test, before), _points(test, after)
    out += [{"field": k, "old": was[k][1], "new": now_is[k][1]} for k in was if was[k][0] != now_is[k][0]]
    if not out and before != after:                                      # the same name and values, but another sample
        out.append({"field": "Sample", "old": old["Sample"], "new": new["Sample"]})
    return out


def _save_result(db: sqlite3.Connection, run_id: str, person: str, at: str, changed: List[Dict[str, Any]], inputs: Dict[str, Any], r: engine.Run) -> None:
    text = [json.dumps(v, ensure_ascii=False, allow_nan=False) for v in (changed, inputs, engine.result_values(r))]
    db.execute("INSERT INTO result (run_id, at, person, changed, inputs, outcome, error, notes, program, calculations, made_with) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               [run_id, at, person, *text, r.error or "", json.dumps(r.notes, ensure_ascii=False), __version__, calculations(), _made_with()])


# ---------------------------------------------------------------------------
# calculating
# ---------------------------------------------------------------------------

def _calculate(test: str, name: str, data: bytes, inputs: Mapping[str, Any]) -> engine.Run:
    """Give the engine the file under its own name, because it reads the ending and uses the name in its messages."""
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / re.sub(r'[<>:"|?*]', "_", name)
        path.write_bytes(data)
        r = engine.run_file(test, path, inputs["template"] and Template.from_dict(inputs["template"]),
                            {**inputs["dimensions"], "air_voids": inputs["air_voids"]["pct"]}, inputs["picks"], inputs["trim_x"])
        if os.name == "nt":
            gc.collect()                    # Windows cannot delete the copy while the Excel reader still holds it
    return r


@lru_cache(maxsize=1)
def calculations() -> str:
    """The locked calculations this program has: the last approved change, and a short fingerprint of all of them together."""
    text = (Path(engine.__file__).parent / "fingerprints.json").read_text(encoding="utf-8")
    locked = json.loads(text)
    return f"{locked['locked_for']} {hashlib.sha256(json.dumps(locked['files'], sort_keys=True).encode()).hexdigest()[:12]}"


def _made_with() -> str:
    return f"Python {platform.python_version()}, NumPy {numpy.__version__}, SciPy {scipy.__version__}, {platform.system()} {platform.machine()}"


# ---------------------------------------------------------------------------
# showing
# ---------------------------------------------------------------------------

def runs(library: Library, mix_id: str) -> List[Dict[str, Any]]:
    """Every machine file of a mix with its newest result, in the order they were loaded."""
    with library.open() as db:
        _mix(db, mix_id)
        mix_samples = {s["id"]: s for s in db.execute("SELECT * FROM sample WHERE mix_id = ?", [mix_id])}
        out = []
        for run in db.execute("SELECT * FROM test_run WHERE mix_id = ? AND removed_at IS NULL ORDER BY position", [mix_id]).fetchall():
            every = _results(db, run["id"])
            newest, main = every[-1], catalog.MAIN[run["test"]]
            inputs = json.loads(newest["inputs"])
            out.append({**{k: run[k] for k in ("id", "test", "file_name", "file_sha256")}, "inputs": inputs, "values": json.loads(newest["outcome"]),
                        "needs_pick": bool(json.loads(newest["outcome"]).get("needs_pick")), "error": newest["error"], "notes": json.loads(newest["notes"]), "since": _since(inputs, mix_samples),
                        **{k: newest[k] for k in ("at", "person", "program", "calculations", "made_with")},
                        "results": [{"at": r["at"], "person": r["person"], "changed": json.loads(r["changed"]), "main": json.loads(r["outcome"]).get(main)} for r in every]})
    for test in {r["test"] for r in out}:
        _name([r for r in out if r["test"] == test])
    return out


def _name(group: List[Dict[str, Any]]) -> None:
    """Each run is called by its sample. The tab is added when they come from different ones, and the file when a name repeats (SPEC M-1)."""
    several = len({s["tab"] for r in group for s in r["inputs"]["samples"]}) > 1
    for r in group:
        r["label"] = " + ".join(s["label"] + (f" ({labels.TABS[s['tab']]})" if several else "") for s in r["inputs"]["samples"]) or r["file_name"]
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
        if s_now["air_voids_pct"] != inputs["air_voids"]["pct"]:
            old, new = ("blank" if v is None else f"{v}%" for v in (inputs["air_voids"]["pct"], s_now["air_voids_pct"]))
            out.append(f"The air voids of {name} are now {new}. This result was saved with {old}.")
    return out


def chart(library: Library, mix_id: str, run_id: str) -> Dict[str, Any]:
    """The chart of a run, drawn again from the stored file. `differs` says if that no longer gives the saved numbers."""
    r, name, newest = _again(library, mix_id, run_id)
    return {**charts.test_chart(r, name), "warning": _warning(r), "differs": not _same(json.loads(newest["outcome"]), json.loads(json.dumps(engine.result_values(r))))}


def points(library: Library, mix_id: str, run_id: str) -> Dict[str, Any]:
    """The readings the calculation used, after the template was applied."""
    r, _, _ = _again(library, mix_id, run_id)
    m, d = catalog.get(r.test), r.data
    if r.test == "beam":
        columns = {"Cycles": d.cycles, "Flexural stiffness (MPa)": d.stiffness, "Elastic modulus (MPa)": d.modulus, "Normalized modulus × cycles": d.normalized_modulus}
    else:
        columns = dict(zip((m.x_label, m.y_label), engine.main_curve(r)))
    total = max(len(c) for c in columns.values())
    step = math.ceil(total / MOST_POINTS)
    return {"columns": list(columns), "total": total, "step": step, "rows": [[i + 1, *(clean(c[i]) for c in columns.values())] for i in range(0, total, step)]}


def original(library: Library, mix_id: str, run_id: str) -> Tuple[str, bytes]:
    """The machine file exactly as it was loaded."""
    with library.open() as db:
        run = _run(db, mix_id, run_id)
    return run["file_name"], files.read(library.folder, run["file_sha256"], run["file_name"])


def _label(library: Library, mix_id: str, run_id: str) -> str:
    return next((r["label"] for r in runs(library, mix_id) if r["id"] == run_id), "")


def _again(library: Library, mix_id: str, run_id: str) -> Tuple[engine.Run, str, sqlite3.Row]:
    name = _label(library, mix_id, run_id)
    with library.open() as db:
        run = _run(db, mix_id, run_id)
        newest = _results(db, run_id)[-1]
    data = files.read(library.folder, run["file_sha256"], run["file_name"])
    r = _calculate(run["test"], run["file_name"], data, json.loads(newest["inputs"]))
    if r.data is None:
        raise LibraryError(r.error or f"{run['file_name']} could not be read.")
    return r, name, newest


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(_same, a, b))
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=SAME_WITHIN)
    return a == b


def _run(db: sqlite3.Connection, mix_id: str, run_id: str) -> sqlite3.Row:
    run = db.execute("SELECT * FROM test_run WHERE id = ? AND mix_id = ? AND removed_at IS NULL", [run_id, mix_id]).fetchone()
    if run is None:
        raise NotFound("This machine file is not in the mix.")
    return run


def _results(db: sqlite3.Connection, run_id: str) -> List[sqlite3.Row]:
    return db.execute("SELECT * FROM result WHERE run_id = ? ORDER BY id", [run_id]).fetchall()
