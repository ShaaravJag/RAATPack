"""Version 4's calculation files are version 3's, byte for byte (SPEC C-1).

A file that has since been corrected on purpose is listed in CORRECTED with the entry in
docs/calculation-decisions.md that approved it. Every other file must stay identical.
"""
import importlib

import pytest

from conftest import V3_BACKEND, V4_BACKEND

V3 = V3_BACKEND / "raatpack"
V4 = V4_BACKEND / "raatpack4" / "engine"
FOLDERS = ("equations", "numerics", "io", "modules")

# file -> decision id, for example "equations/hamburg.py": "F-1"
# files version 3 does not have, with the decision that added each one
ADDED: dict[str, str] = {"io/dat.py": "F-4"}

CORRECTED: dict[str, str] = {
    "equations/cold_scb.py": "F-3",
    "equations/dynamic_modulus.py": "F-2, F-6",
    "equations/hamburg.py": "F-1",
}

FILES = sorted(p.relative_to(V3).as_posix() for d in FOLDERS for p in (V3 / d).rglob("*.py"))
TEMPLATES = sorted(p.name for p in (V3_BACKEND / "data" / "templates").glob("*.xlsx")
                   if not p.name.startswith("~$"))


def test_there_is_something_to_compare():
    assert len(FILES) >= 20 and len(TEMPLATES) == 23


@pytest.mark.parametrize("name", FILES)
def test_calculation_file_is_identical(name):
    assert (V4 / name).exists(), f"{name} has not been copied"
    if name in CORRECTED:
        assert (V4 / name).read_bytes() != (V3 / name).read_bytes(), f"{name} is on the list but not changed"
        log = (V4_BACKEND.parent / "docs" / "calculation-decisions.md").read_text(encoding="utf-8")
        for decision in CORRECTED[name].split(", "):
            assert f"### {decision}\n" in log, f"{decision} is not in the decision log"
        return
    assert (V4 / name).read_bytes() == (V3 / name).read_bytes(), f"{name} differs from version 3"


@pytest.mark.parametrize("name", TEMPLATES)
def test_template_is_identical(name):
    ours = V4_BACKEND / "data" / "templates" / name
    assert ours.exists(), f"{name} has not been copied"
    assert ours.read_bytes() == (V3_BACKEND / "data" / "templates" / name).read_bytes()


def test_no_calculation_file_is_missing_or_extra():
    ours = sorted(p.relative_to(V4).as_posix() for d in FOLDERS for p in (V4 / d).rglob("*.py"))
    assert ours == sorted([*FILES, *ADDED])


@pytest.mark.parametrize("name", [f for f in FILES if not f.endswith("__init__.py")])
def test_copied_file_loads_without_version_3(name):
    module = importlib.import_module("raatpack4.engine." + name[:-3].replace("/", "."))
    outside = [v.__name__ for v in vars(module).values()
               if getattr(v, "__name__", "").split(".")[0] == "raatpack"]
    assert not outside, f"{name} still uses version 3: {outside}"
