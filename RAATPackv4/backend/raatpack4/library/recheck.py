"""Calculate every saved result of a mix again from its stored files, and compare each number with the one on record (SPEC A-6, plan task 48).

Every result is checked: the newest one of each file, the earlier ones from before a correction, and those of files that were removed.
Nothing is saved or changed.

On the same kind of computer the numbers have to be the same to the last digit. Another processor can differ in the last few digits of
a fitted result, so a difference is always shown with its size, and one of more than SAME_WITHIN is called a different number.

What was typed or pasted, such as weights, sizes and air voids, cannot be checked this way, because no file has it.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Sequence, Tuple

from .. import __version__
from ..engine import run as engine
from . import catalog, dm, files, runs
from .errors import LibraryError
from .store import Library, now

SAME, CLOSE, DIFFERENT, NOT_RUN = "same", "close", "different", "not_run"
MOST = 50                                   # differences that are named for one result. A Dynamic Modulus result has about 2,000 numbers
NOT_ON_RECORD, NOT_NOW = "not on record", "not calculated any more"
Where = Tuple[Any, ...]                     # where a number is in a result, such as ("left", "creep_slope")


def recheck(library: Library, mix_id: str) -> Dict[str, Any]:
    with library.open() as db:
        db.execute("BEGIN")                 # every result as it was at one moment
        found = db.execute("SELECT * FROM test_run WHERE mix_id = ? ORDER BY position", [mix_id]).fetchall()
        results = {run["id"]: runs._results(db, run["id"]) for run in found}
    called = {r["id"]: r["label"] for r in (*runs.runs(library, mix_id), *dm.tests(library, mix_id))}
    order, stored = [*catalog.READY, catalog.DYNAMIC], {}
    tests = [{"id": run["id"], "test": catalog.short(run["test"]), "label": called.get(run["id"]) or run["file_name"] or "A test", "file_name": run["file_name"], "removed": run["removed_at"] is not None,
              "results": [_result(library, run, r, stored) for r in results[run["id"]]]} for run in sorted(found, key=lambda run: order.index(run["test"]))]
    every = [r for t in tests for r in t["results"]]
    return {"at": now(), "program": __version__, "calculations": runs.calculations(), "made_with": runs.made_with(), "same_within": runs.SAME_WITHIN, "changed_calculations": changed_calculations(),
            "files": len(stored), "bad_files": sorted(filter(None, stored.values())), "results": len(every), "values": sum(r["values"] for r in every),
            "states": {state: sum(r["state"] == state for r in every) for state in (SAME, CLOSE, DIFFERENT, NOT_RUN)}, "tests": tests}


def changed_calculations(backend: Path = Path(engine.__file__).parents[2]) -> List[str]:
    """The calculation files of this program that are not the approved ones. If there are any, the same numbers prove nothing."""
    approved = json.loads((backend / "raatpack4" / "engine" / "fingerprints.json").read_text(encoding="utf-8"))["files"]
    return [name for name, sha256 in approved.items() if not (backend / name).is_file() or files.fingerprint((backend / name).read_bytes()) != sha256]


def _result(library: Library, run: sqlite3.Row, row: sqlite3.Row, stored: Dict[str, str]) -> Dict[str, Any]:
    """One saved result, calculated again. stored: what is wrong with each stored file that was looked at, or nothing."""
    out = {"at": row["at"], "person": row["person"], "state": NOT_RUN, "problems": [], "values": 0, "differences": [], "apart": 0, "largest": None, "error": row["error"],
           "calculations": row["calculations"], "made_with": row["made_with"], "same_calculations": row["calculations"] == runs.calculations(), "same_computer": row["made_with"] == runs.made_with()}
    try:
        inputs, saved = runs._inputs_of(row), json.loads(row["outcome"])
        used = _files(run, inputs)
        for sha256, name in used:
            if sha256 not in stored:
                stored[sha256] = _problem(library, sha256, name)
        problems = [stored[sha256] for sha256, _ in used if stored[sha256]]
        if problems:
            return {**out, "problems": problems}
        again, error = _calculate(library, run, inputs)
        if bool(error) != bool(row["error"]):
            apart = [("Whether it can be calculated", row["error"] or "yes", error or "yes")]
        else:                               # named by what was calculated now, because the record can be damaged in any way
            apart = [(_name(run["test"], inputs, again, path), a, b) for path, a, b in _apart(saved, again)]
            apart += _averaged(run["test"], inputs)
    except Exception as e:                  # one result that cannot be checked does not keep the others from being checked
        return {**out, "problems": [str(e) if isinstance(e, LibraryError) else f"This result could not be calculated again ({type(e).__name__}: {e})."]}
    sizes = [_size(a, b) for _, a, b in apart]
    differences = sorted(({"name": name, "saved": _text(a), "now": _text(b), "size": size} for (name, a, b), size in zip(apart, sizes)), key=lambda d: (d["size"] is not None, -(d["size"] or 0)))
    return {**out, "state": SAME if not apart else CLOSE if all(_size(a, b) is not None and runs._same(a, b) for _, a, b in apart) else DIFFERENT, "values": _count(saved),
            "differences": differences[:MOST], "apart": len(apart), "largest": max((s for s in sizes if s is not None), default=None)}


def _files(run: Mapping[str, Any], inputs: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """The fingerprint and the name of every machine file behind a result."""
    if run["test"] != catalog.DYNAMIC:
        return [(run["file_sha256"], run["file_name"])]
    return [(f["sha256"], f["name"]) for f in (*inputs["files"], *filter(None, [inputs["hirsch"]]))]


def _problem(library: Library, sha256: str, name: str) -> str:
    try:
        files.read(library.folder, sha256, name)
        return ""
    except LibraryError as e:
        return str(e).removesuffix(" Its saved results are not affected.")
    except OSError as e:
        return f"The stored copy of {name} could not be opened: {e.strerror}."


def _calculate(library: Library, run: Mapping[str, Any], inputs: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    """The numbers as they would be saved now, and why there are none."""
    if run["test"] == catalog.DYNAMIC:
        return dm._calculate(library, inputs).outcome, ""
    r = runs._calculate(run["test"], run["file_name"], files.read(library.folder, run["file_sha256"], run["file_name"]), inputs)
    return json.loads(json.dumps(runs._values(r, inputs), allow_nan=False)), r.error or ""


def _averaged(test: str, inputs: Mapping[str, Any]) -> List[Tuple[str, Any, Any]]:
    """The average air voids of the samples in a wheel test, which the program worked out itself."""
    if test == catalog.DYNAMIC or not catalog.has_several(test) or not inputs["samples"]:
        return []
    saved, again = inputs["air_voids"]["pct"], runs.average_voids(inputs["samples"])["pct"]
    return [] if saved == again else [("Average air voids of the samples (%)", saved, again)]


# ---- comparing ----

def _apart(saved: Any, again: Any, path: Where = ()) -> Iterator[Tuple[Where, Any, Any]]:
    """Every place where two results are not exactly the same."""
    if isinstance(saved, dict) and isinstance(again, dict):
        for k in {**saved, **again}:
            yield from [(path + (k,), saved.get(k, NOT_ON_RECORD), again.get(k, NOT_NOW))] if k not in saved or k not in again else _apart(saved[k], again[k], path + (k,))
    elif isinstance(saved, list) and isinstance(again, list) and len(saved) == len(again):
        for n, (a, b) in enumerate(zip(saved, again)):
            yield from _apart(a, b, path + (n,))
    elif saved != again:
        yield path, saved, again


def _size(a: Any, b: Any) -> Any:
    """How far apart two numbers are, as a part of the larger one. None if they are not both numbers."""
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (a, b)):
        return None
    return abs(a - b) / max(abs(a), abs(b)) if a != b else 0.0


def _count(value: Any) -> int:
    return sum(map(_count, value.values() if isinstance(value, dict) else value)) if isinstance(value, (dict, list)) else 1


def _text(value: Any) -> str:
    """A value with every digit."""
    if isinstance(value, (dict, list)):
        n = _count(value)
        return f"{n:,} value{'s' * (n != 1)}"
    return "blank" if value is None else ("yes" if value else "no") if isinstance(value, bool) else value if isinstance(value, str) else repr(value)


# ---- what a number is called ----

SECTIONS = {"volumetrics": "Volumetrics", "binder": "Binder", "witczak": "Witczak model", "hirsch": "Hirsch model", "table": "Averages", "errors": "Curve that could not be fitted", "curves": "Master curves",
            "files": "Files", "black_space": "Phase angle against log E*"}
WORDS = {"E_psi": "E* (psi)", "E_measured": "E* (psi)", "phase": "phase angle (°)", "phase_fit": "fitted phase angle (°)", "logE": "log E*", "logE_measured": "log E* of the data", "logE_predicted": "log E* of the curve",
         "stdev_E": "standard deviation of E* (psi)", "cov_E": "COV of E* (%)", "stdev_phase": "standard deviation of the phase angle (°)", "cov_phase": "COV of the phase angle (%)",
         "chamber_temp_f": "chamber temperature (°F)", "target_temp_f": "target temperature (°F)", "temperature_f": "temperature (°F)", "temps_f": "temperature (°F)", "temps_c": "temperature (°C)",
         "frequency": "frequency (Hz)", "frequencies": "frequency (Hz)", "reduced": "log of the reduced frequency", "reduced_frequency": "reduced frequency (Hz)", "grid_x": "reduced frequency of the line (Hz)", "grid_y": "E* of the line (psi)",
         "phase_rsq": "R² of the phase angle", "rsq": "R²", "sse": "SSE", "poly": "coefficient", "shift_factors": "shift factor", "g_star_psi": "G* (psi)", "file_temp_c": "temperature in the file (°C)", "measured_c": "measured temperature (°C)",
         "air_voids": "air voids (%)", "ac_pct": "AC by mix weight (%)", "HMA_AV": "HMA air voids (%)", "rows": "readings", "different_frequencies": "different frequencies"}


def _name(test: str, inputs: Mapping[str, Any], result: Mapping[str, Any], path: Where) -> str:
    """What the screens call a number in a result, such as "Left wheel: Creep Slope"."""
    if test == catalog.DYNAMIC:
        return _name_in_dm(inputs, result, path)
    names, start = {**catalog.ALSO, **{c["key"]: c["label"] for c in catalog.results(test)}}, ""
    if test in catalog.WHEELS and len(path) > 1:
        start, path = "Average: " if path[0] == "average" else f"{catalog.WHEEL_NAMES[path[0]]} wheel: ", path[1:]
    return start + ", ".join(f"number {p + 1}" if isinstance(p, int) else names.get(p, p) for p in path)


def _name_in_dm(inputs: Mapping[str, Any], result: Mapping[str, Any], path: Where) -> str:
    def at(row: Mapping[str, Any]) -> str:
        return f"at {row['target_temp_f']:g} °F and {row['frequency']:g} Hz"
    first, rest = path[0], path[1:]
    start = SECTIONS.get(first, first)
    if first == "files" and rest:
        start, rest = next((f["name"] for f in inputs["files"] if f["sha256"] == rest[0]), rest[0]), rest[1:]
    elif first == "curves" and rest:
        start, rest = dm.CURVES.get(rest[0], rest[0]), tuple(p for p in rest[1:] if p != "params")
    elif first == "table" and rest[:1] == ("average",):
        start, rest = f"Average {at(result['table']['average'][rest[1]])}" if len(rest) > 1 else start, rest[2:]
    elif first == "table" and rest[:1] == ("specimens",) and len(rest) > 1:
        specimen = result["table"]["specimens"][rest[1]]
        start, rest = f"Specimen {specimen['specimen']}", rest[2:]
        if len(rest) > 1:
            start, rest = f"{start} {at(specimen['rows'][rest[1]])}", rest[2:]
    elif first == "black_space" and rest:
        n = result["black_space"][rest[0]]["specimen"]
        start, rest = f"{start}, {'average' if n is None else f'specimen {n}'}", rest[1:]
    words = [f"number {p + 1}" if isinstance(p, int) else f"at {p} °F" if before == "shift_factors" else WORDS.get(p, p) for before, p in zip((None, *rest), rest)]
    return f"{start}: {', '.join(words)}" if words else start
