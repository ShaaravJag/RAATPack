"""New in version 4: the example mixes, and the mark on every mix with example data in it (SPEC A-5 and section 8, plan task 50).

The mark is never stored. It follows from what is in a mix: a machine file with the fingerprint of an example file, or a sample with the
weights of an example sample. So it is also on a mix that someone made to practice with, it stays when a mix is renamed, copied or opened on
another computer, and it goes away when the example data is taken out.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from .. import config
from ..engine.io.templates import TemplateLibrary
from ..paste import table
from . import catalog, dm, example_plan, files, mixfile, runs, samples
from .errors import LibraryError
from .labels import TABS, same
from .store import Library

SHORT = "Example data"                      # where there is no room for the whole sentence
BY = "Example data"                         # who did everything in the history of an example mix, before it was added
# Always the same, so an example mix is recognised when it is already there.
IDS = {"A": "e8a3b1c25d7f4e0a9b6c1d2e3f405a01", "B": "e8a3b1c25d7f4e0a9b6c1d2e3f405b02"}


# ---- the mark ----

@lru_cache(maxsize=1)
def _known_files() -> FrozenSet[str]:
    """The fingerprint of every example file there ever was. It is a list of its own, so files of an earlier version stay known."""
    return frozenset(line.split()[0] for line in config.EXAMPLE_FILES.read_text(encoding="utf-8").splitlines() if line.strip())


@lru_cache(maxsize=1)
def _known_weights() -> FrozenSet[Tuple[float, float, float]]:
    return frozenset((r.dry_g, r.in_water_g, r.surface_dry_g) for name in example_plan.MIXES for tab in TABS for r in example_plan.weighed(name, tab))


def is_file(data: bytes) -> bool:
    return files.fingerprint(data) in _known_files()


def about(library: Library, mix_id: Optional[str] = None) -> Dict[str, str]:
    """What to say about each mix with example data in it, for all of them or for one. Files that were taken out do not count."""
    found: Dict[str, Tuple[List[bool], List[bool]]] = {}
    here, which = ("AND mix_id = ?", [mix_id]) if mix_id else ("", [])
    with library.open() as db:
        for r in db.execute(f"SELECT mix_id, file_sha256, CASE file_sha256 WHEN '' THEN (SELECT inputs FROM result WHERE run_id = test_run.id ORDER BY id DESC LIMIT 1) END AS inputs "
                            f"FROM test_run WHERE removed_at IS NULL {here}", which):
            found.setdefault(r["mix_id"], ([], []))[0].extend(sha256 in _known_files() for sha256 in _files(r))
        for s in db.execute(f"SELECT mix_id, dry_g, in_water_g, surface_dry_g FROM sample WHERE 1 {here}", which):
            found.setdefault(s["mix_id"], ([], []))[1].append((s["dry_g"], s["in_water_g"], s["surface_dry_g"]) in _known_weights())
    return {mix: _said(*parts) for mix, parts in found.items() if any(map(any, parts))}


def of(library: Library, mix_id: str) -> str:
    """What to say about this mix, or nothing."""
    return about(library, mix_id).get(mix_id, "")


def _files(run: Any) -> List[str]:
    """The machine files behind a test. Those of Dynamic Modulus are in its inputs."""
    if run["file_sha256"]:
        return [run["file_sha256"]]
    inputs = json.loads(run["inputs"] or "{}")
    return [f["sha256"] for f in (*inputs.get("files", ()), *filter(None, [inputs.get("hirsch")]))]


def _said(of_files: List[bool], of_samples: List[bool]) -> str:
    if all(of_files) and all(of_samples):
        return f"{SHORT}. Everything in this mix is made up. None of it was measured."
    parts = [f"{'all ' if all(each) else ''}{sum(each)} {'' if all(each) else f'of the {len(each)} '}{name}{'' if len(each) == 1 else 's'}" for each, name in ((of_files, "machine file"), (of_samples, "sample")) if any(each)]
    one = sum(of_files) + sum(of_samples) == 1
    said = " and ".join(parts)
    return f"{SHORT}. {said[0].upper()}{said[1:]} in this mix {'is' if one else 'are'} made up, and {'was' if one else 'were'} not measured."


# ---- the mixes ----

def listed(library: Library) -> List[Dict[str, Any]]:
    """The example mixes, and whether each one is on this computer."""
    here = {m["id"]: m["name"] for m in library.mixes()}
    return [{"id": IDS[name], "name": here.get(IDS[name], details["name"]), "here": IDS[name] in here} for name, details in example_plan.MIXES.items()]


def add(library: Library, person: str) -> List[Dict[str, Any]]:
    """Add the example mixes that are not here yet. Each one is made in a library of its own, by the same steps an engineer takes, and calculated
    by this program. Only when all of them are finished are they opened here, as a mix file is, so nothing is ever half there."""
    missing = [name for name, m in zip(example_plan.MIXES, listed(library)) if not m["here"]]
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        apart = Library(Path(folder) / "library")
        templates = TemplateLibrary(config.TEMPLATES, Path(folder) / "templates")       # the ones that come with the program, whatever was changed in them here
        made = {name: _made(apart, templates, name) for name in missing}
    for name, data in made.items():
        mixfile.unpack(library, person, f"{example_plan.MIXES[name]['name']}.{mixfile.ENDING}", data)
    return listed(library)


def practice_files(data_folder: Path) -> Path:
    """A copy of the example files where people can find them, to practice pasting and loading. The program needs its own ones as they are, and they
    are deep inside its folder. A file that is already there is left alone, also when someone changed it."""
    folder, about = data_folder / "practice files", Path("README.md")
    try:
        for path in (*(e.path for e in example_plan.FILES), example_plan.BINDER, *map(example_plan.table_path, example_plan.MIXES), about):
            here = folder / ("About these files.txt" if path == about else path)
            if not here.exists():
                here.parent.mkdir(parents=True, exist_ok=True)
                files.write_whole(here, _read(path).split(b"\n## For whoever")[0] if path == about else _read(path))
    except OSError as e:
        raise LibraryError(f"The practice files could not be put in {folder}: {e.strerror}.") from None
    return folder


def _made(library: Library, templates: TemplateLibrary, name: str) -> bytes:
    mix_id = library.create_mix(BY, example_plan.MIXES[name], IDS[name])["id"]
    for tab, rows in example_plan.sheets(name):
        text = example_plan.copied(rows)
        samples.save_paste(library, mix_id, BY, text, {k["type"]: k["kind"] for k in samples.suggested_kinds(table.read(text))}, tab=tab)
    found = samples.samples(library, mix_id)
    samples.link(library, mix_id, BY, {s["id"]: s["cut_from_suggested"] for s in found if s["cut_from_suggested"]})
    ids = {(s["tab"], same(s["type"], s["number"])): s["id"] for s in found}
    of = [e for e in example_plan.FILES if e.mix == name]
    for test in dict.fromkeys(e.test for e in of):
        _load(library, mix_id, templates, test, [e for e in of if e.test == test], ids)
    return mixfile.pack(library, mix_id, BY)


def _load(library: Library, mix_id: str, templates: TemplateLibrary, test: str, of: List[example_plan.Example], ids: Dict[Tuple[str, str], str]) -> None:
    loaded = [(e.name, _read(e.path)) for e in of]
    tested = [[ids[example_plan.SAMPLES[test][0], same(example_plan.tested(e), str(n))] for n in e.samples] for e in of]
    if test != catalog.DYNAMIC:
        entered = [{**({"samples": s} if catalog.has_several(test) else {"sample": s[0]}), "dimensions": example_plan.SIZES[test], "conditions": example_plan.CONDITIONS[test]} for s in tested]
        runs.load(library, mix_id, BY, test, templates.get(example_plan.TEMPLATES[test]) if test in example_plan.TEMPLATES else None, loaded, entered)
        return
    specimens = list(dict.fromkeys(s for [s] in tested))
    one = dm.change(library, mix_id, None, BY, {"samples": specimens, **example_plan.DYNAMIC})["id"]
    dm.add_files(library, mix_id, one, BY, loaded)
    dm.set_hirsch(library, mix_id, one, BY, example_plan.BINDER.name, _read(example_plan.BINDER), False)
    dm.change(library, mix_id, one, BY, {"curves": list(dm.CURVES), "files": [{"sha256": files.fingerprint(data), "specimen": specimens.index(s) + 1, "temp_c": e.temp_c} for e, (_, data), [s] in zip(of, loaded, tested)]})


def _read(path: Path) -> bytes:
    try:
        return (config.EXAMPLES / path).read_bytes()
    except OSError:
        raise LibraryError(f"The example files that come with RAAT-Pack are missing, so this cannot be done. Install RAAT-Pack 4 again. The first missing one is {path.name}.") from None
