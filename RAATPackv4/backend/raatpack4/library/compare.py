"""Every result of a mix next to each other, in groups that were tested in the same way, each with its average (SPEC 5.4)."""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Tuple

from ..added import groups, notes, trend
from ..engine import run as engine
from . import catalog, conditions, exclusions, files, labels, runs, settings
from .errors import LibraryError
from .store import Library

# The ageing of the samples in one file.
UNAGED, AGE_UNKNOWN, AGED_AND_NOT, AGED = range(4)
AGEING = ["not aged", "no sample chosen, so its ageing is not known", "aged and unaged samples in one file", "aged (LTOA)"]
# How a condition is known. What was entered counts, and otherwise what the file itself says. The two are never taken to be the same.
ENTERED, FILE, UNKNOWN = range(3)


def side_by_side(library: Library, mix_id: str, reported: bool = False) -> Dict[str, Any]:
    """`reported`: only the results that a report has, for the averages, the notes and the trend lines."""
    found, out = runs.runs(library, mix_id), exclusions.of(library, mix_id)
    with library.open() as db:
        types = {s["id"]: s["type"] for s in db.execute("SELECT id, type FROM sample WHERE mix_id = ?", [mix_id])}
    limits = settings.read(library.folder)
    tests = []
    for test in catalog.READY:
        of_test = [r for r in found if r["test"] == test]
        tabs = len({s["tab"] for r in of_test for s in r["inputs"]["samples"]}) > 1
        rows = [row for r in of_test for row in _rows(r, _tested(library, r, types), out, tabs)]
        if rows:
            columns = catalog.compared(test, reported)
            tests.append({"test": test, "columns": columns, "groups": _groups(test, rows, limits, columns)})
    return {"runs": found, "tests": tests}


def _rows(run: Mapping[str, Any], tested: Any, out: Mapping[Any, Any], tabs: bool) -> List[Dict[str, Any]]:
    """The results of one file: one, or one for each wheel."""
    tail = "tail" in run["inputs"]
    return [{"run": run["id"], "name": run["label"], "wheel": wheel, "tested": tested, "values": {c["key"]: values.get(c["key"]) for c in catalog.compared(run["test"])}, "air_voids": run["inputs"]["air_voids"]["pct"], 
             "missing": _without_air_voids(run, tabs),             "left_out": out.get((run["id"], wheel)), "failed": bool(run["error"]), "estimated": bool(values.get("estimated")), "below_measured": notes.below_measured(values), "needs_pick": bool(values.get("needs_pick")),
             "tail": bool(run["inputs"]["tail"] and values.get("tail_success")) if tail else None, "no_tail": tail and not run["error"] and not values.get("tail_success")}
            for wheel, values in catalog.wheel_values(run["test"], run["values"]).items()]


def _without_air_voids(run: Mapping[str, Any], tabs: bool) -> List[str]:
    """What has no air voids: the file itself, or samples of a wheel test, with their tab when they come from several."""
    used = run["inputs"]["samples"]
    if catalog.has_several(run["test"]) and used:
        return [s["label"] + f" ({labels.TABS[s['tab']]})" * tabs for s in used if s["air_voids_pct"] is None]
    return [run["label"]] if run["inputs"]["air_voids"]["pct"] is None else []


# ---- which results were tested in the same way ----

def _tested(library: Library, run: Mapping[str, Any], types: Mapping[str, str]) -> Tuple[Any, ...]:
    """Two results share an average only if this is equal: the ageing of their samples, then every condition of the test.

    The ageing goes by what the sample is called now, because a corrected name is a better guide than an old one."""
    aged = [labels.is_aged(types.get(s["id"], s["label"])) for s in run["inputs"]["samples"]]
    age = AGE_UNKNOWN if not aged else AGED if all(aged) else AGED_AND_NOT if any(aged) else UNAGED
    entered, said = run["inputs"]["conditions"], _said(library, run)
    if run["test"] == "apa":                # its rut is its last reading, so what counts is how far it really went and not how far was planned
        entered = {k: v for k, v in entered.items() if k != "cycles"}
        said = {"cycles": round(said["cycles"], -2)} if said else {}               # 7,999 and 8,001 are the same test
    return (age, *((ENTERED, entered[k]) if k in entered else (FILE, said[k]) if k in said else (UNKNOWN, 0) for k in conditions.OF[run["test"]]))


def _said(library: Library, run: Mapping[str, Any]) -> Dict[str, float]:
    """What a machine file says about its conditions. A file that is missing or damaged says nothing, and its saved result is still shown."""
    key = test, sha256, name = run["test"], run["file_sha256"], run["file_name"]
    if test != "apa" and test not in conditions.IN_FILE:         # a Hamburg rut is always the one at 20,000 passes, so its last pass is not a condition
        return {}
    if key in conditions.SAID:
        return conditions.SAID[key]
    try:
        data = files.read(library.folder, sha256, name)
    except LibraryError:
        return {}
    return conditions.recorded(files.on_disk(name, data, lambda path: engine.run_file(test, path, None, {}, {}, None)), name, data) if test == "apa" else conditions.written(test, name, data)


def _names(test: str, all_tested: List[Tuple[Any, ...]]) -> List[str]:
    """What each group is called. A condition that only some of the groups have is mentioned in all of them, so no two are called the same."""
    ages, out = {age for age, *_ in all_tested}, []
    for age, *under in all_tested:
        entered = any(how == ENTERED for how, _ in under)
        parts = [] if entered else ["Conditions not entered"]
        for i, (c, (how, value)) in enumerate(zip(conditions.about(test), under), 1):
            amount, reached = f"{value:,.10g} {c['unit']}", test == "apa" and c["key"] == "cycles"
            if how == ENTERED:
                parts.append(amount)
            elif how == FILE:
                parts.append(f"last reading at {amount}" if reached else f"the file says {amount}")
            elif any(other[i][0] != UNKNOWN for other in all_tested) and (entered or reached):
                parts.append("last reading not known" if reached else f"{c['label'].split(' (')[0].split(',')[0].lower()} not entered")
        if len(ages) > 1 or age in (AGED, AGED_AND_NOT):
            parts.append(AGEING[age])
        out.append(", ".join(parts))
    return out


# ---- the groups ----

def _groups(test: str, rows: List[Dict[str, Any]], limits: Mapping[str, Any], columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    found = sorted(groups.together(rows), key=lambda g: g[0]["tested"])
    cov_limit, apart_limit, out = limits["cov_by_test"].get(test, limits["cov_pct"]), limits["air_voids_apart_pct"], []
    for name, members in zip(_names(test, [g[0]["tested"] for g in found]), found):
        age, *under = members[0]["tested"]
        # Which sample was under which wheel is not recorded (M-4), so in a file with both kinds nobody can say which rut belongs to an aged one.
        averaged = [] if age == AGED_AND_NOT else members
        statistics, voids = {c["key"]: groups.average(averaged, c["key"]) for c in columns}, groups.average_air_voids(averaged)
        out.append({"name": name, "averaged": bool(averaged), "counted": sum(not r["left_out"] for r in averaged), "columns": statistics, "air_voids": voids,
                    "rows": [{**{k: v for k, v in r.items() if k not in ("tested", "name", "missing")}, "air_voids_apart": None if r["left_out"] else notes.apart(r["air_voids"], voids["average"], apart_limit)} for r in members],
                    # Version 2 averaged the wheels of one file, and never those of several.
                    "new": catalog.has_several(test) and len({r["run"] for r in averaged if not r["left_out"]}) > 1,
                    "wide": notes.wide_scatter(statistics, cov_limit), "trends": {c["key"]: trend.of_group(members, c["key"], averaged=bool(averaged)) for c in columns},
                    "notes": notes.of_group(members, averaged=bool(averaged), conditions_entered=any(how == ENTERED for how, _ in under), ageing_known=age != AGE_UNKNOWN, columns=columns, statistics=statistics,
                                            average_air_voids_pct=voids["average"], cov_limit_pct=cov_limit, air_voids_limit_pct=apart_limit)})
    return out
