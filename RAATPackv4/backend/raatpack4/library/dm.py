"""Dynamic Modulus work in a mix (SPEC F-5, F-6, D-7, M-5 and M-7, plan tasks 32 to 34).

One test is up to three specimens at up to three temperatures, as in versions 2 and 3, with an AMPT file for each. Beside
the files it has volumetrics, a binder, and the master curves to fit. It is kept like any other test: every save adds a new
result that holds all of this, and the earlier ones stay. Everything is calculated from the start on every save, so nothing
on the screen can be left over from earlier inputs.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import asdict
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np

from .. import __version__
from ..engine import charts, run_dm
from ..engine.equations import dynamic_modulus as equations
from ..engine.equations._base import clean
from ..engine.io import ampt
from ..engine.modules import registry
from . import files, links, match, runs
from .catalog import DYNAMIC as TEST
from .catalog import USUALLY
from .errors import LibraryError, NotFound
from .store import Library, _mix, new_id, now, record

NAME = registry.get(TEST).name
MOST = 3                                    # specimens, and temperatures
R2_LIMIT, COV_LIMIT = 0.95, 13.0            # version 2's warnings. Its COV is a percentage but was compared with 0.13 (D-7)
CURVES = equations.CURVE_NAMES
VOLUMETRICS = {"Gmm": "Gmm", "Gsb": "Gsb", "air_voids": "Air voids (%)", "ac_pct": "AC by mix weight (%)"}
GRADATION = {"Gb": "Gb", "passing200": "Passing No. 200 (%)", "retained34": 'Retained on 3/4" (%)', "retained38": 'Retained on 3/8" (%)', "retained4": "Retained on No. 4 (%)"}
# The columns of each kind of binder test, as versions 2 and 3 take them.
BINDER_TESTS = {"dsr": ("DSR", ("Temperature (°C)", "G* (Pa)", "Phase angle (degrees)")), "penetration": ("Penetration", ("Temperature (°F)", "Penetration (0.1 mm)")),
                "rotational": ("Rotational viscometer", ("Temperature (°F)", "Viscosity (cP)"))}
TEMP_SOURCES = {"target": "target", "chamber": "measured in the chamber"}


def about() -> Dict[str, Any]:
    """What can be chosen, for the screen."""
    m = registry.get(TEST)
    return {"id": TEST, "name": m.name, "standard": m.standard, "usually": USUALLY[TEST], "volumetrics": VOLUMETRICS, "gradation": GRADATION, "grades": list(equations.PG_TABLE),
            "binder_tests": {k: {"name": name, "columns": columns} for k, (name, columns) in BINDER_TESTS.items()}, "curves": CURVES, "limits": {"rsq": R2_LIMIT, "cov": COV_LIMIT}}


# ---------------------------------------------------------------------------
# saving
# ---------------------------------------------------------------------------

def _empty() -> Dict[str, Any]:
    """specimens: the sample behind each one, or None. In files, a specimen of None is not decided yet and 0 is left out on purpose."""
    return {"specimens": [None] * MOST, "volumetrics": None, "binder": None, "files": [], "gradation": None, "hirsch": None, "curves": [], "ref_temp_c": 20.0, "temp_source": "target"}


def change(library: Library, mix_id: str, set_id: Optional[str], person: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """Save one or more steps. Only what is given is changed. Without a set_id, a new test is started.

    values: "samples" (an ID or None for each specimen), "volumetrics", "binder", "files" (for each one its "sha256", "specimen" and
    "temp_c"), "remove_files", "gradation", "hirsch" (None takes the file out), "rad_per_s", "curves", "ref_temp_c" and "temp_source".
    """
    return _save(library, mix_id, set_id, person, lambda db, inputs: _apply(db, mix_id, set_id, inputs, values))


def add_files(library: Library, mix_id: str, set_id: Optional[str], person: str, loaded: Sequence[Tuple[str, bytes]]) -> Dict[str, Any]:
    """Keep AMPT summary files. A file that cannot be read is left out, and `problems` says why. Which specimen and temperature each one is for
    is only suggested here: it counts once the engineer has saved it."""
    good, problems = [], []
    for name, data in loaded:
        name = files.plain_name(name)
        try:
            _read_ampt(name, data)
        except LibraryError as e:
            problems.append(str(e))
        else:
            good.append((name, data))
    if not good:
        raise LibraryError(" ".join(problems) or "Choose at least one AMPT summary file.")

    def edit(db, inputs):
        here = {f["sha256"]: f["name"] for f in inputs["files"]}
        for name, data in good:
            sha256 = files.fingerprint(data)
            if sha256 in here:
                problems.append(f"{name} is already in this test, as {here[sha256]}.")
                continue
            here[files.keep(library.folder, data)] = name
            inputs["files"].append({"name": name, "sha256": sha256, "specimen": None, "temp_c": None})
    return {**_save(library, mix_id, set_id, person, edit), "problems": problems}


def set_hirsch(library: Library, mix_id: str, set_id: Optional[str], person: str, name: str, data: bytes, rad_per_s: bool) -> Dict[str, Any]:
    """Keep the binder G* workbook that the Hirsch model needs."""
    name = files.plain_name(name)
    _read_hirsch(name, data)

    def edit(db, inputs):
        inputs["hirsch"] = {"name": name, "sha256": files.keep(library.folder, data), "rad_per_s": bool(rad_per_s)}
    return _save(library, mix_id, set_id, person, edit)


def remove(library: Library, mix_id: str, set_id: str, person: str) -> None:
    """Take a test out of a mix. Its files and results are kept, but no longer shown."""
    name = _named(library, mix_id, set_id)
    with library.save() as db:
        _run(db, mix_id, set_id)
        at = now()
        db.execute("UPDATE test_run SET removed_at = ?, removed_by = ? WHERE id = ?", [at, person, set_id])
        record(db, mix_id, person, "Removed a test", field=NAME, old=name, at=at)


def _save(library: Library, mix_id: str, set_id: Optional[str], person: str, edit: Callable[[sqlite3.Connection, Dict[str, Any]], None]) -> Dict[str, Any]:
    """Change the inputs, calculate everything again and add the result. All of it is saved, or nothing."""
    with library.save() as db:
        _mix(db, mix_id)
        before = _empty() if set_id is None else json.loads(_newest(db, mix_id, set_id)["inputs"])
        inputs = json.loads(json.dumps(before))
        edit(db, inputs)
        changed = _differences(before, inputs)
        if set_id is None or changed:
            done, at = _calculate(library, inputs), now()
            if set_id is None:
                set_id = new_id()
                last = db.execute("SELECT COALESCE(MAX(position), 0) FROM test_run WHERE mix_id = ?", [mix_id]).fetchone()[0]
                # Its files are listed in the inputs, because there can be ten of them.
                db.execute("INSERT INTO test_run (id, mix_id, position, test, file_name, file_sha256, at, person) VALUES (?, ?, ?, ?, '', '', ?, ?)", [set_id, mix_id, last + 1, TEST, at, person])
                record(db, mix_id, person, "Started a test", field=NAME, at=at)
            text = [json.dumps(v, ensure_ascii=False, allow_nan=False) for v in (changed, inputs, done.outcome)]
            db.execute("INSERT INTO result (run_id, at, person, changed, inputs, outcome, error, notes, program, calculations, made_with) VALUES (?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?)",
                       [set_id, at, person, *text, json.dumps(done.warnings, ensure_ascii=False), __version__, runs.calculations(), runs.made_with()])
            for c in changed:
                record(db, mix_id, person, "Changed a test", field=f"{NAME}: {c['field']}", old=c["old"], new=c["new"], at=at)
    return show(library, mix_id, set_id)


def _apply(db: sqlite3.Connection, mix_id: str, set_id: Optional[str], inputs: Dict[str, Any], values: Mapping[str, Any]) -> None:
    if "samples" in values:
        inputs["specimens"] = _specimens(db, mix_id, values["samples"])
    entered = values.get("volumetrics") or ("samples" in values and inputs["volumetrics"])
    if entered:                             # also when only the samples change, so what is said about where a value comes from stays true
        inputs["volumetrics"] = _volumetrics(entered, _known(db, mix_id, [s["id"] for s in inputs["specimens"] if s], set_id))
    if values.get("binder") is not None:
        inputs["binder"] = _binder(values["binder"])
    if values.get("gradation") is not None:
        inputs["gradation"] = _gradation(values["gradation"])
    gone = set(values.get("remove_files") or ())
    inputs["files"] = [f for f in inputs["files"] if f["sha256"] not in gone]
    if values.get("files") is not None:
        _assign(inputs["files"], values["files"])
    if "hirsch" in values and values["hirsch"] is None:
        inputs["hirsch"] = None
    if values.get("rad_per_s") is not None and inputs["hirsch"]:
        inputs["hirsch"]["rad_per_s"] = bool(values["rad_per_s"])
    if values.get("curves") is not None:
        if any(k not in CURVES for k in values["curves"]):
            raise LibraryError("Choose one of the six master curves.")
        inputs["curves"] = [k for k in CURVES if k in values["curves"]]
    if values.get("ref_temp_c") is not None:
        inputs["ref_temp_c"] = _temperature(values["ref_temp_c"], "The reference temperature")
    if values.get("temp_source") is not None:
        if values["temp_source"] not in TEMP_SOURCES:
            raise LibraryError("Choose the target temperature or the one measured in the chamber.")
        inputs["temp_source"] = values["temp_source"]


def _specimens(db: sqlite3.Connection, mix_id: str, ids: Sequence[Optional[str]]) -> List[Optional[Dict[str, Any]]]:
    if len(ids) > MOST:
        raise LibraryError(f"One {NAME} test has up to three specimens.")
    chosen = [i for i in ids if i]
    if len(set(chosen)) < len(chosen):
        raise LibraryError("The same sample is chosen for two specimens.")
    out = [i and runs.as_used(links.row(db, mix_id, i)) for i in ids]
    return [*(s or None for s in out), *[None] * (MOST - len(out))]


def _temperature(value: float, name: str) -> float:
    if not (math.isfinite(value) and -100 < value < 200):
        raise LibraryError(f"{name} should be in °C, such as 20.")
    return float(value)


def _volumetrics(values: Mapping[str, float], known: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    out = {k: _number(values.get(k), VOLUMETRICS[k]) for k in VOLUMETRICS}
    for k in ("Gmm", "Gsb"):
        if not 1 < out[k] < 5:
            raise LibraryError(f"{k} should be a number such as 2.512.")
    if not (0 <= out["air_voids"] < 100 and 0 < out["ac_pct"] < 100):
        raise LibraryError("The air voids and AC should be percentages, such as 7.0 and 5.0.")
    try:
        possible = equations.emax_hirsch(*(out[k] for k in VOLUMETRICS)).EMAX > 0
    except (TypeError, ZeroDivisionError):                               # a power of a negative number
        possible = False
    if not possible:
        raise LibraryError("These values leave no room for binder: the voids in the mineral aggregate (VMA) would be smaller than the air voids. Check Gmm, Gsb and AC.")
    return {**out, "from": {k: known[k]["from"] if k in known and known[k]["value"] == out[k] else "typed" for k in VOLUMETRICS}}


def _binder(values: Mapping[str, Any]) -> Dict[str, Any]:
    method = values.get("method")
    if method == "pg":
        if values.get("grade") not in equations.PG_TABLE:
            raise LibraryError("Choose a binder grade from the list.")
        return {"method": "pg", "grade": values["grade"]}
    if method == "manual":
        return {"method": "manual", **{k: _number(values.get(k), k) for k in ("A", "VTS")}}
    if method not in BINDER_TESTS:
        raise LibraryError("Choose how to enter the binder.")
    name, columns = BINDER_TESTS[method]
    rows = [[_number(v, c) for v, c in zip(row, columns)] for row in values.get("rows") or [] if len(row) == len(columns)]
    if len(rows) != len(values.get("rows") or []) or len({r[0] for r in rows}) < 2:
        raise LibraryError(f"Enter the {name} readings for at least two temperatures.")
    if any(v <= 0 for r in rows for v in r[1:]) or (method == "dsr" and any(not 0 < r[2] <= 90 for r in rows)):
        raise LibraryError(f"The {name} readings should be above zero{', with phase angles up to 90 degrees' if method == 'dsr' else ''}.")
    out = {"method": method, "rows": rows}
    try:
        with np.errstate(all="ignore"):
            b = run_dm.binder_properties(**out)
        possible = math.isfinite(b.A) and math.isfinite(b.VTS)
    except (ValueError, np.linalg.LinAlgError):
        possible = False
    if not possible:
        raise LibraryError(f"These {name} readings do not give an A and VTS. Check their units.")
    return out


def _gradation(values: Mapping[str, float]) -> Dict[str, float]:
    out = {k: _number(values.get(k), GRADATION[k]) for k in GRADATION}
    if not 0.5 < out["Gb"] < 2:
        raise LibraryError("Gb, the specific gravity of the binder, should be a number such as 1.03.")
    if any(not 0 <= out[k] <= 100 for k in GRADATION if k != "Gb"):
        raise LibraryError("The gradation should be in percentages from 0 to 100.")
    return out


def _number(value: Any, name: str) -> float:
    if value is None or not math.isfinite(value):
        raise LibraryError(f"Enter {name}.")
    return float(value)


def _assign(here: List[Dict[str, Any]], given: Sequence[Mapping[str, Any]]) -> None:
    """Say which specimen and temperature each file is for. Files are put together by temperature, never by their order (F-6)."""
    by_file = {f["sha256"]: f for f in here}
    for g in given:
        f = by_file.get(g["sha256"])
        if f is None:
            raise LibraryError("One of these files is no longer in the test. Open it again.")
        specimen, temp = g.get("specimen"), g.get("temp_c")
        if specimen is not None and specimen not in range(MOST + 1):
            raise LibraryError(f"One {NAME} test has up to three specimens.")
        if specimen and temp is None:
            raise LibraryError(f"Enter the target temperature for {f['name']}.")
        f.update(specimen=specimen, temp_c=_temperature(temp, f"The target temperature for {f['name']}") if specimen else None)
    used = [f for f in here if f["specimen"]]
    if len(temps := sorted({f["temp_c"] for f in used})) > MOST:
        raise LibraryError(f"The files are at {len(temps)} target temperatures: {', '.join(f'{t:g}' for t in temps)} °C. One test has up to three. Files that belong together need exactly the same one.")
    seen: Dict[Tuple[int, float], str] = {}
    for f in used:
        place = (f["specimen"], f["temp_c"])
        if place in seen:
            raise LibraryError(f"{seen[place]} and {f['name']} are both for specimen {place[0]} at {place[1]:g} °C.")
        seen[place] = f["name"]


# ---------------------------------------------------------------------------
# what is already known
# ---------------------------------------------------------------------------

def known(library: Library, mix_id: str, sample_ids: Sequence[Optional[str]], set_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Values the mix already has, and where each comes from. They fill in the boxes, and the engineer can change them."""
    with library.open() as db:
        _mix(db, mix_id)
        return _known(db, mix_id, sample_ids, set_id)


def _known(db: sqlite3.Connection, mix_id: str, sample_ids: Sequence[Optional[str]], set_id: Optional[str]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    found, mix = [links.row(db, mix_id, i) for i in sample_ids if i], _mix(db, mix_id)
    if len(found) == 1 and found[0]["air_voids_pct"] is not None:
        out["air_voids"] = {"value": found[0]["air_voids_pct"], "from": f"{found[0]['kind']} sample"}
    elif len(found) > 1 and (voids := runs.average_voids(found))["pct"] is not None:
        out["air_voids"] = {"value": runs.to_two(voids["pct"]), "from": voids["from"]}      # rounded, because the number in the box is the one that is used
    gmm = {s["gmm"] for s in found}
    if len(gmm) == 1 and None not in gmm:
        out["Gmm"] = {"value": gmm.pop(), "from": "sample" if len(found) == 1 else "samples"}
    elif mix["gmm"] is not None:
        out["Gmm"] = {"value": mix["gmm"], "from": "mix details"}
    grade = next((g for g in equations.PG_TABLE if _plain(g) == _plain(mix["binder"])), None)
    if grade:
        out["grade"] = {"value": grade, "from": "mix details"}
    for other in db.execute("SELECT id FROM test_run WHERE mix_id = ? AND test = ? AND removed_at IS NULL ORDER BY position DESC", [mix_id, TEST]):
        earlier = other["id"] != set_id and json.loads(_newest(db, mix_id, other["id"])["inputs"])["volumetrics"]
        if earlier:
            out.update({k: {"value": earlier[k], "from": "another Dynamic Modulus test of this mix"} for k in ("Gsb", "ac_pct")})
            break
    return out


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold()).removeprefix("pg")


def _suggested(inputs: Mapping[str, Any], read: Mapping[str, Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """The specimen and temperature of each file that has none yet. The temperature is in the file's name, or else in the file itself. The specimen
    is the sample whose number is in the name. Without samples it is the number after #, as in version 3."""
    numbers = {n: s["label"].rpartition(" · ")[2] for n, s in enumerate(inputs["specimens"], start=1) if s}
    after_hash = {f["sha256"]: int(m.group(1)) for f in inputs["files"] if (m := re.search(r"#\s*(\d+)", f["name"]))}
    order = sorted(set(after_hash.values()))
    if order and (order[0] < 1 or order[-1] > MOST):                     # 4, 5 and 6 are specimens 1, 2 and 3
        after_hash = {sha256: order.index(n) + 1 for sha256, n in after_hash.items()} if len(order) <= MOST else {}
    out = {}
    for f in inputs["files"]:
        if f["specimen"] is None:
            fits = [n for n, number in numbers.items() if match.has_number(re.sub(r"\.[^.]*$", "", f["name"]).casefold(), number)]
            temp = ampt.guess_temperature_from_name(f["name"])
            out[f["sha256"]] = {"specimen": (fits[0] if len(fits) == 1 else None) if numbers else after_hash.get(f["sha256"]),
                                "temp_c": read[f["sha256"]]["file_temp_c"] if temp is None else temp}
    return out


# ---------------------------------------------------------------------------
# calculating
# ---------------------------------------------------------------------------

class Calculated(NamedTuple):
    outcome: Dict[str, Any]                 # every number, at full precision, as it is saved
    warnings: List[str]
    table: Optional[equations.AverageTable]
    curves: Dict[str, equations.MasterCurve]


def _read_ampt(name: str, data: bytes) -> ampt.AMPTSummary:
    try:
        s = files.on_disk(name, data, ampt.read_ampt_summary)
    except Exception:
        raise LibraryError(f"{name} is not an AMPT summary file. It has no row of dynamic modulus readings.") from None
    if not len(s.frequencies_hz) or not (np.all(s.modulus_mpa > 0) and np.all(s.frequencies_hz > 0)):
        raise LibraryError(f"{name} has no dynamic modulus readings that can be used.")
    return s


def _read_hirsch(name: str, data: bytes) -> ampt.HirschInput:
    try:
        h = files.on_disk(name, data, ampt.read_hirsch_input)
    except Exception:
        raise LibraryError(f"{name} could not be opened as an Excel workbook.") from None
    if not len(h.frequency) or not (np.all(h.frequency > 0) and np.all(h.g_star_psi > 0)):
        raise LibraryError(f"{name} should have the temperature (°F), frequency and G* (psi) in the first three columns of its first sheet, all in numbers above zero.")
    return h


def _calculate(library: Library, inputs: Mapping[str, Any]) -> Calculated:
    """Everything the inputs give so far. A step whose inputs are not there yet is None."""
    read = {f["sha256"]: _read_ampt(f["name"], files.read(library.folder, f["sha256"], f["name"])) for f in inputs["files"]}
    v = inputs["volumetrics"] and equations.emax_hirsch(*(inputs["volumetrics"][k] for k in VOLUMETRICS))
    b = inputs["binder"] and run_dm.binder_properties(**inputs["binder"])
    table, specimens, temps = _table(inputs["files"], read)
    w = run_dm.witczak(table, v, b, inputs["gradation"], inputs["temp_source"]) if inputs["gradation"] and v and b and table else None
    h = None
    if inputs["hirsch"] and v:
        name = inputs["hirsch"]["name"]
        data = files.read(library.folder, inputs["hirsch"]["sha256"], name)
        h = files.on_disk(name, data, lambda path: run_dm.hirsch(path, v, inputs["hirsch"]["rad_per_s"]))
    errors = {k: f"Needs {missing}." for k in inputs["curves"] if (missing := _missing(k, inputs, table))}
    curves, failed = run_dm.master_curves(run_dm.DMInputs(table, v, b, w, h), [k for k in inputs["curves"] if k not in errors], inputs["ref_temp_c"], inputs["temp_source"])
    errors.update({k: "Needs files at three temperatures, more than 5 °F apart." if k == "free" else f"Could not be fitted to these inputs ({e})." for k, e in failed.items()})
    fits = charts.black_space(table) if table else []
    outcome = {
        "files": {sha: {"identification": s.identification, "frequencies": clean(s.frequencies_hz), "file_temp_c": s.target_temp_c_file,
                        "measured_c": [float(s.avg_temp_c.min()), float(s.avg_temp_c.max())]} for sha, s in read.items()},
        "volumetrics": v and clean(asdict(v)), "binder": b and clean(asdict(b)),
        "table": table and _rows(table, specimens, temps), "black_space": [{"specimen": n, "rsq": f["rsq"], "poly": f["poly"]} for n, f in zip([None, *specimens], fits)],
        "witczak": w and clean(asdict(w)), "hirsch": h and clean(asdict(h)),
        "curves": {k: clean(asdict(c)) for k, c in curves.items()}, "errors": errors,
    }
    return Calculated(json.loads(json.dumps(outcome, allow_nan=False)), _warnings(inputs, read, table, specimens, fits), table, curves)


def _table(used: Sequence[Mapping[str, Any]], read: Mapping[str, ampt.AMPTSummary]) -> Tuple[Optional[equations.AverageTable], List[int], List[float]]:
    """The average of the specimens. Every specimen has a place for every temperature, so a missing file leaves its own place empty (F-6)."""
    at = {(f["specimen"], f["temp_c"]): f for f in used if f["specimen"]}
    if not at:
        return None, [], []
    specimens, temps = sorted({s for s, _ in at}), sorted({t for _, t in at})
    layout = [[run_dm.AmptFile(read[at[s, t]["sha256"]] if (s, t) in at else None, t) for t in temps] for s in specimens]
    return run_dm.average_table(layout), specimens, temps


def _rows(t: equations.AverageTable, specimens: List[int], temps: List[float]) -> Dict[str, Any]:
    six = ("target_temp_f", "chamber_temp_f", "frequency", "E_psi", "phase", "logE")
    every = (*six, "stdev_E", "cov_E", "stdev_phase", "cov_phase")
    return {"temps_c": temps, "different_frequencies": bool(t.warn_unequal_freqs), "average": [dict(zip(every, clean(row))) for row in zip(*(getattr(t, k).tolist() for k in every))],
            "specimens": [{"specimen": n, "rows": [dict(zip(six, clean(row))) for row in s.tolist()]} for n, s in zip(specimens, t.samples)]}


def _missing(key: str, inputs: Mapping[str, Any], table: Optional[equations.AverageTable]) -> str:
    """What still has to be entered before this curve can be fitted, in words."""
    needs = {"the AMPT files": table, "the volumetrics": inputs["volumetrics"]}
    if key in ("vts", "witczak", "hirsch_vts"):
        needs["the binder"] = inputs["binder"]
    if key == "witczak":
        needs["the gradation"] = inputs["gradation"]
    if key in ("hirsch_ea", "hirsch_vts"):
        needs["the binder G* file"] = inputs["hirsch"]
    return _listed([name for name, value in needs.items() if not value])


def _listed(words: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(words[:-1]), *words[-1:]]))


def _warnings(inputs: Mapping[str, Any], read: Mapping[str, ampt.AMPTSummary], table: Optional[equations.AverageTable], specimens: List[int], fits: List[Dict[str, Any]]) -> List[str]:
    """Version 2's warnings, which version 3 dropped (F-5), and readings that are not used. They never change a number."""
    if table is None:
        return []
    out = []
    names = [_name(inputs, n) for n in specimens]
    fitted = list(zip(["the average", *names], fits))[len(specimens) == 1:]                # of one specimen, the average is the specimen itself
    low = [f"{name} ({f['rsq']:.4f})" for name, f in fitted if f["rsq"] is not None and f["rsq"] < R2_LIMIT]
    if low:
        out.append(f"Phase angle against log E* has an R² below {R2_LIMIT} for {_listed(low)}. Check the data for errors during testing.")
    high = np.flatnonzero(np.nan_to_num(table.cov_E, nan=0.0) > COV_LIMIT)
    if len(high):
        worst = high[np.argmax(table.cov_E[high])]
        out.append(f"E* differs between the specimens by more than {COV_LIMIT:g}% (COV) at {len(high)} of {len(table.cov_E)} points. The largest is {table.cov_E[worst]:.1f}%, at {table.target_temp_f[worst]:g} °F and "
                   f"{table.frequency[worst]:g} Hz. Check that the test temperatures were the same, and the alignment of the LVDTs and samples.")
    for f in filter(lambda f: f["specimen"], inputs["files"]):
        averaged = table.frequency[np.isclose(table.target_temp_f, equations.target_temp_f(f["temp_c"]))]
        unused = [f"{hz:g}" for hz in read[f["sha256"]].frequencies_hz if not np.isclose(averaged, hz, rtol=1e-9, atol=0).any()]      # an average of 0.1 can be 0.10000000000000002
        if unused:
            out.append(f"{f['name']} has readings at {_listed(unused)} Hz that are not used, because the file with the most frequencies has none there.")
    return out


def _name(inputs: Mapping[str, Any], n: int) -> str:
    s = inputs["specimens"][n - 1]
    return s["label"] if s else f"specimen {n}"


# ---------------------------------------------------------------------------
# showing
# ---------------------------------------------------------------------------

def tests(library: Library, mix_id: str) -> List[Dict[str, Any]]:
    """Every Dynamic Modulus test of a mix with its newest result, exactly as it was saved."""
    with library.open() as db:
        _mix(db, mix_id)
        mix_samples = {s["id"]: s for s in db.execute("SELECT * FROM sample WHERE mix_id = ?", [mix_id])}
        out = []
        for run in db.execute("SELECT id FROM test_run WHERE mix_id = ? AND test = ? AND removed_at IS NULL ORDER BY position", [mix_id, TEST]).fetchall():
            every = runs._results(db, run["id"])
            newest = every[-1]
            inputs = json.loads(newest["inputs"])
            out.append({"id": run["id"], "inputs": inputs, "values": json.loads(newest["outcome"]), "warnings": json.loads(newest["notes"]),
                        "since": _since(db, mix_id, run["id"], inputs, mix_samples), **{k: newest[k] for k in ("at", "person", "program", "calculations", "made_with")},
                        "results": [{"at": r["at"], "person": r["person"], "changed": json.loads(r["changed"])} for r in every]})
    tabs = len({s["tab"] for t in out for s in t["inputs"]["specimens"] if s}) > 1
    for n, t in enumerate(out, start=1):
        t["label"] = runs._together([s for s in t["inputs"]["specimens"] if s], tabs) or f"Test {n}"
    names = [t["label"] for t in out]
    for n, t in enumerate(out, start=1):
        if names.count(t["label"]) > 1:
            t["label"] += f" (test {n})"
    return out


def _since(db: sqlite3.Connection, mix_id: str, set_id: str, inputs: Mapping[str, Any], mix_samples: Mapping[str, Any]) -> List[str]:
    """What has changed in the mix since the result was saved. The result itself is left as it was."""
    used, v = [s for s in inputs["specimens"] if s], inputs["volumetrics"]
    out = runs._since({"samples": used, "air_voids": {"pct": None}}, mix_samples)
    gmm = v and v["from"]["Gmm"] != "typed" and _known(db, mix_id, [s["id"] for s in used if s["id"] in mix_samples], set_id).get("Gmm")
    if gmm and gmm["value"] != v["Gmm"]:
        out.append(f"Gmm is now {gmm['value']} ({gmm['from']}). This result was saved with {v['Gmm']}.")
    return out


def show(library: Library, mix_id: str, set_id: str) -> Dict[str, Any]:
    """One test with its charts, drawn again from the stored files. `differs` says if they no longer give the saved numbers."""
    with library.open() as db:
        _run(db, mix_id, set_id)
    one = next(t for t in tests(library, mix_id) if t["id"] == set_id)
    done = _calculate(library, one["inputs"])
    return {**one, "differs": not runs._same(one["values"], done.outcome), "suggested": _suggested(one["inputs"], one["values"]["files"]),
            "charts": {k: charts.master_curve_chart(c) for k, c in done.curves.items()},
            "black_space": charts.black_space(done.table) if done.table else []}


def for_report(library: Library, mix_id: str, set_id: str) -> Tuple[Dict[str, Any], Calculated]:
    """A saved test, and its curves drawn again from the stored files. Their numbers have to be the saved ones, or there is no report."""
    with library.open() as db:
        _run(db, mix_id, set_id)
    one = next(t for t in tests(library, mix_id) if t["id"] == set_id)
    done = _calculate(library, one["inputs"])
    if not runs._same(one["values"], done.outcome):
        raise LibraryError(f"Calculating {one['label']} again from its stored files gives different numbers than the saved ones, so no report was made. Find out why before you report them.")
    return one, done


def original(library: Library, mix_id: str, set_id: str, sha256: str) -> Tuple[str, bytes]:
    """A file of the test exactly as it was loaded, also one that was taken out later."""
    with library.open() as db:
        _run(db, mix_id, set_id)
        every = [json.loads(r["inputs"]) for r in runs._results(db, set_id)]
    name = next((f["name"] for i in every for f in [*i["files"], *([i["hirsch"]] if i["hirsch"] else [])] if f["sha256"] == sha256), None)
    if name is None:
        raise LibraryError("This file is not in the test.")
    return name, files.read(library.folder, sha256, name)


def _run(db: sqlite3.Connection, mix_id: str, set_id: str) -> None:
    if db.execute("SELECT 1 FROM test_run WHERE id = ? AND mix_id = ? AND test = ? AND removed_at IS NULL", [set_id, mix_id, TEST]).fetchone() is None:
        raise NotFound(f"This {NAME} test is not in the mix.")


def _newest(db: sqlite3.Connection, mix_id: str, set_id: str) -> sqlite3.Row:
    _run(db, mix_id, set_id)
    return runs._results(db, set_id)[-1]


def _named(library: Library, mix_id: str, set_id: str) -> str:
    return next((t["label"] for t in tests(library, mix_id) if t["id"] == set_id), "")


def _shown(inputs: Mapping[str, Any]) -> Dict[str, Tuple[str, Optional[str]]]:
    """Every input as the record puts it: a key, its name, and its value in words."""
    out = {f"specimen {n}": (f"Specimen {n}", s and runs.sample_text(s)) for n, s in enumerate(inputs["specimens"], start=1)}
    v, g, b, h = inputs["volumetrics"], inputs["gradation"], inputs["binder"], inputs["hirsch"]
    out.update({k: (name, v and repr(v[k])) for k, name in VOLUMETRICS.items()})
    if b is None or b["method"] == "pg":
        binder = b and b["grade"]
    elif b["method"] == "manual":
        binder = f"A {b['A']}, VTS {b['VTS']}"
    else:
        binder = f"{BINDER_TESTS[b['method']][0]}: " + "; ".join(", ".join(f"{x:.10g}" for x in row) for row in b["rows"])
    out["binder"] = ("Binder", binder)
    for f in inputs["files"]:
        used = f"specimen {f['specimen']} at {f['temp_c']:.10g} °C" if f["specimen"] else "left out" if f["specimen"] == 0 else "loaded"
        out[f["sha256"]] = (f["name"], used)
    out.update({k: (name, g and repr(g[k])) for k, name in GRADATION.items()})
    out["hirsch"] = ("Binder G* file", h and f"{h['name']}, frequency in {'rad/s' if h['rad_per_s'] else 'Hz'}")
    out["curves"] = ("Master curves", ", ".join(CURVES[k] for k in inputs["curves"]) or None)
    out["ref_temp_c"] = ("Reference temperature (°C)", f"{inputs['ref_temp_c']:.10g}")
    out["temp_source"] = ("Temperature used for shifting", TEMP_SOURCES[inputs["temp_source"]])
    return out


def _differences(before: Mapping[str, Any], after: Mapping[str, Any]) -> List[Dict[str, Any]]:
    old, new = _shown(before), _shown(after)
    none = ("", None)
    out = [{"field": (new.get(k) or old[k])[0], "old": old.get(k, none)[1], "new": new.get(k, none)[1]} for k in {**old, **new} if old.get(k, none)[1] != new.get(k, none)[1]]
    if not out and before != after:                                      # the same words, but another sample, or a value from another place
        out.append({"field": "Samples, and where the volumetrics come from", "old": None, "new": "updated"})
    return out
