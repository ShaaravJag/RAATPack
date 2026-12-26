"""Version 4 gives exactly version 3's numbers, with no tolerance (SPEC C-2), apart from the changes
approved in docs/calculation-decisions.md, which have to be exactly as approved.

The comparisons are defined in scripts/verify_engine.py, which prints the same thing as a table.
"""
import copy
import math

import numpy as np
import pytest

from scripts import verify_engine as v
from scripts.verify_engine import Comparison

CASES = list(v.cases())
CORRECTIONS = {"hamburg": {"F-1"}, "dynamic_modulus": {"F-2", "F-6"}, "cold_scb": {"F-3"},
               "apa": {"F-7"}}       # which decisions may change which test


@pytest.mark.parametrize("case", CASES, ids=str)
def test_identical_to_version_3(case):
    c = case.run()
    assert c.differences == []
    assert set(c.approved) <= CORRECTIONS.get(case.test, set()), "a correction reached another test"
    assert c.numbers > 0 or "left out" in case.what, "nothing was compared"


def test_all_ten_tests_and_every_sample_file_are_covered():
    assert {c.test for c in CASES} == set(v.NINE) | {"dynamic_modulus"} and len(v.NINE) == 9
    for test in v.NINE:
        files = {f.name for f in v.samples.get(test).specimens()}
        assert files <= {c.file for c in CASES if c.test == test}


# --- the comparison itself has to be able to fail ---------------------------------------------

@pytest.mark.parametrize("a,b", [
    (1.0, math.nextafter(1.0, 2.0)),                                    # the smallest possible change
    (0.0, -0.0),
    (None, 0.0),
    (1, 1.0),
    (np.array([1.0, 2.0]), np.array([1.0, math.nextafter(2.0, 3.0)])),
    (np.array([1.0, 2.0]), np.array([1.0, 2.0, 3.0])),
    ([1.0], [1.0, 2.0]),
    ({"a": 1.0}, {"b": 1.0}),
    ("Max rut", "max rut"),
])
def test_the_comparison_notices_any_difference(a, b):
    assert Comparison().check(a, b).differences
    assert not Comparison().check(a, copy.deepcopy(a)).differences


def test_missing_numbers_count_as_equal_only_to_each_other():
    assert not Comparison().check(float("nan"), float("nan")).differences
    assert Comparison().check(float("nan"), 0.0).differences


@pytest.mark.parametrize("module,constant,test", [
    ("hamburg", "MAX_RUT_AT_PASSES", "hamburg"), ("scb", "FI_FACTOR", "scb"), ("cold_scb", "TAIL_EXPONENT", "cold_scb"),
])
def test_a_changed_constant_is_caught(monkeypatch, module, constant, test):
    import importlib
    m = importlib.import_module(f"raatpack4.engine.equations.{module}")
    monkeypatch.setattr(m, constant, getattr(m, constant) * 1.01)
    found = [d for c in v.cases([test]) if c.what == "as tested" for d in c.run().differences]
    assert found, f"changing {constant} by 1 % went unnoticed"


def test_a_correction_that_is_not_as_approved_is_caught(monkeypatch):
    from raatpack4.engine.equations import hamburg
    monkeypatch.setattr(hamburg, "MAX_RUT", "max rut")
    assert [d for c in v.cases(["hamburg"]) if c.what == "stopped at 14000 passes" for d in c.run().differences]


def test_complete_hamburg_tests_keep_every_number():
    """F-1 only changes how an out-of-range or estimated rut is shown."""
    for c in v.cases(["hamburg"]):
        if c.what == "as tested":
            old, new = (go(v.samples.get("hamburg"), f, {}) for go in (v.run_v3, v.run_v4)
                        for f in v.samples.get("hamburg").specimens() if f.name == c.file)
            assert v.run.result_values(new)["average"] == v.v3.result_dict("hamburg", old)["average"]
