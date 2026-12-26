"""Every result of a mix next to each other, in groups that were tested in the same way, each with its average (SPEC 5.4), and the averages of several mixes (5.4d)."""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence, Set, Tuple

from ..added import groups, mix_compare, notes, trend
from ..engine import run as engine
from . import catalog, conditions, dm, exclusions, files, labels, runs, settings
from .errors import LibraryError
from .store import Library

# The ageing of the samples in one file.
UNAGED, AGE_UNKNOWN, AGED_AND_NOT, AGED = range(4)
AGEING = ["not aged", "no sample chosen, so its ageing is not known", "aged and unaged samples in one file", "aged (LTOA)"]
# How a condition is known. What was entered counts, and otherwise what the file itself says. The two are never taken to be the same.
ENTERED, FILE, UNKNOWN = range(3)


def side_by_side(library: Library, mix_id: str, reported: bool = False) -> Dict[str, Any]:
    """`reported`: only the results that a report has, for the averages, the notes and the trend lines."""
    found, tests = _compared(library, mix_id, reported)
    return {"runs": found, "tests": [{**t, "groups": [{k: v for k, v in g.items() if k != "tested"} for g in t["groups"]]} for t in tests]}


def _compared(library: Library, mix_id: str, reported: bool = False) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The files of a mix, and for each test its groups with how they were tested."""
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
    return found, tests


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
            amount, reached = f"{value:,.10g} {c['unit']}", _is_reached(test, c)
            if how == ENTERED:
                parts.append(amount)
            elif how == FILE:
                parts.append(f"last reading at {amount}" if reached else f"the file says {amount}")
            elif any(other[i][0] != UNKNOWN for other in all_tested) and (entered or reached):
                parts.append("last reading not known" if reached else f"{_plain(c)} not entered")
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
        out.append({"name": name, "tested": members[0]["tested"], "averaged": bool(averaged), "counted": sum(not r["left_out"] for r in averaged), "columns": statistics, "air_voids": voids,
                    "rows": [{**{k: v for k, v in r.items() if k not in ("tested", "name", "missing")}, "air_voids_apart": None if r["left_out"] else notes.apart(r["air_voids"], voids["average"], apart_limit)} for r in members],
                    # Version 2 averaged the wheels of one file, and never those of several.
                    "new": catalog.has_several(test) and len({r["run"] for r in averaged if not r["left_out"]}) > 1,
                    "wide": notes.wide_scatter(statistics, cov_limit), "trends": {c["key"]: trend.of_group(members, c["key"], averaged=bool(averaged)) for c in columns},
                    "notes": notes.of_group(members, averaged=bool(averaged), conditions_entered=any(how == ENTERED for how, _ in under), ageing_known=age != AGE_UNKNOWN, columns=columns, statistics=statistics,
                                            average_air_voids_pct=voids["average"], cov_limit_pct=cov_limit, air_voids_limit_pct=apart_limit)})
    return out


# ---- several mixes ----

def mixes(library: Library, mix_ids: Sequence[str]) -> Dict[str, Any]:
    """The averages of several mixes next to each other, as each mix has them side by side. `alone` has the ones that cannot be compared, and why."""
    chosen = [library.mix(i) for i in dict.fromkeys(mix_ids)]
    if len(chosen) < 2:
        raise LibraryError("Choose at least two mixes to compare.")
    names, limit = _told_apart(chosen), settings.read(library.folder)["air_voids_apart_pct"]
    every: Dict[str, List[Dict[str, Any]]] = {test: [] for test in catalog.READY}
    columns = {}
    for m in chosen:
        files_of, of_mix = _compared(library, m["id"])
        label = {r["id"]: r["label"] for r in files_of}
        for t in of_mix:
            columns[t["test"]] = t["columns"]
            every[t["test"]] += [{**g, "mix": m["id"], "why_not": _why_not(t["test"], g), "rows": [{**r, "name": label[r["run"]]} for r in g["rows"]]} for g in t["groups"]]
    tests, alone = [], []
    for test in filter(every.get, every):
        kinds = sorted({g["tested"] for g in every[test]})
        called = dict(zip(kinds, _names(test, kinds)))                      # over all of the mixes, so the same conditions have the same name in each
        together, apart = mix_compare.together(every[test])
        if together:
            tests.append({"test": test, "columns": columns[test], "groups": [
                {"name": called[members[0]["tested"]], "mixes": [_of_mix(g) for g in members],
                 "notes": mix_compare.notes([{"name": names[g["mix"]], "air_voids": g["air_voids"]["average"], "tails": _tails(g)} for g in members], limit)}
                for members in sorted(together, key=lambda members: members[0]["tested"])]})
        alone += [{"test": test, "mix": g["mix"], "name": called[g["tested"]], "why": g["why_not"] or "None of the other mixes has results from the same conditions."} for g in apart]
    alone += [{"test": catalog.DYNAMIC, "mix": m["id"], "name": d["label"], "why": "Dynamic Modulus tests of different mixes are not compared here yet."} for m in chosen for d in dm.tests(library, m["id"])]
    return {"mixes": [{"id": m["id"], "name": names[m["id"]]} for m in chosen], "tests": tests, "alone": alone}


def _tails(group: Mapping[str, Any]) -> Set[bool]:
    """Whether a fitted tail is counted, for the results in the average that can have one."""
    return {r["tail"] for r in group["rows"] if r["tail"] is not None and not r["left_out"] and not r["failed"]}


def _of_mix(group: Mapping[str, Any]) -> Dict[str, Any]:
    return {k: group[k] for k in ("mix", "rows", "counted", "columns", "air_voids", "new", "wide", "notes")}


def _told_apart(chosen: List[Dict[str, Any]]) -> Dict[str, str]:
    """The names of the mixes. Two with the same name, such as a second copy, get a number."""
    every, out = [m["name"] for m in chosen], {}
    for i, m in enumerate(chosen):
        out[m["id"]] = m["name"] if every.count(m["name"]) == 1 else f"{m['name']} ({every[:i].count(m['name']) + 1})"
    return out


def _why_not(test: str, group: Mapping[str, Any]) -> str:
    """Why the average of a group cannot stand next to that of another mix, or nothing."""
    age, *under = group["tested"]
    if age == AGED_AND_NOT:
        return "Its files have aged and unaged samples together, so it has no average."
    if not group["counted"]:
        return "Every result is left out of the average."
    if all(r["failed"] for r in group["rows"] if not r["left_out"]):
        return "None of its files could be calculated."
    if age == AGE_UNKNOWN:
        return "No sample was chosen for these files, so it is not known whether the samples were aged."
    missing = [_plain(c) for c, (how, _) in zip(conditions.about(test), under) if how != ENTERED and not _is_reached(test, c)]
    if missing:
        return f"The {notes.listed(missing)} {'was' if len(missing) == 1 else 'were'} not entered, so it is not known whether these results were tested like the others."
    return "" if all(how != UNKNOWN for how, _ in under) else "The file cannot be read, so it is not known how far the test went."


def _plain(condition: Mapping[str, str]) -> str:
    """"Loading speed (mm/min)" as "loading speed"."""
    return condition["label"].split(" (")[0].split(",")[0].lower()


def _is_reached(test: str, condition: Mapping[str, str]) -> bool:
    """How far an APA test went always comes from its file."""
    return test == "apa" and condition["key"] == "cycles"


def doubts(library: Library, mix_ids: Sequence[str]) -> List[Dict[str, Any]]:
    """What makes the averages that mixes() compares doubtful, from reading the stored files again. This takes a moment, so it is asked for apart.

    The same is said with each result side by side and in a report (SPEC 5.5): a wrong template, sizes or conditions that the file says otherwise, a sample
    that was changed later, or other numbers than the saved ones. Each is said once for a mix, with every file it is about."""
    out = []
    of_runs = {i: {r["id"]: r for r in runs.runs(library, i)} for i in dict.fromkeys(mix_ids)}
    for t in mixes(library, mix_ids)["tests"]:
        for g in t["groups"]:
            for m in g["mixes"]:
                said: Dict[str, List[str]] = {}
                for run_id in dict.fromkeys(r["run"] for r in m["rows"] if not r["left_out"] and not r["failed"]):
                    run = of_runs[m["mix"]][run_id]
                    for one in runs.doubts(library, m["mix"], run):
                        said.setdefault(one, []).append(run["label"])
                if said:
                    out.append({"test": t["test"], "name": g["name"], "mix": m["mix"], "notes": [f"{notes.listed(files_)}: {one}" for one, files_ in said.items()]})
    return out
