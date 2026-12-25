"""Cold SCB with and without its fitted tail, and the four channels it shares with DCT (SPEC D-4 and A-1, plan task 30)."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from raatpack.config import samples as v3_samples
from raatpack.modules import registry as v3_registry
from raatpack.reports import builders as v3_builders
from raatpack4.library import runs
from raatpack4.library.errors import LibraryError
from raatpack4.library.store import Library
from scripts import verify_engine as v

COLD, DCT = v3_samples.get("cold_scb"), v3_samples.get("dct")
GF = "Gf_J_per_m2"


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


@pytest.fixture
def load(mix, templates):
    """load(3, 4) saves the fourth and fifth Cold SCB sample files. load() saves all six."""
    def save(*which, s=COLD, template=None):
        files = [s.specimens()[i] for i in which or range(len(s.specimens()))]
        return runs.load(*mix, "A", s.module, templates.get(template or s.template), [(f.name, s.file_path(f).read_bytes()) for f in files], [{"dimensions": dict(s.dimensions)}] * len(files))
    return save


def as_reported_by_version_3(options):
    """The fracture energies version 3 puts in its report for one of its three choices."""
    m = v3_registry.get("cold_scb")
    files = []
    for i, f in enumerate(COLD.specimens()):
        old = v.run_v3(COLD, f, dict(COLD.dimensions))
        files.append(SimpleNamespace(id=str(i), name=f.name, specimen_id=f.name, inputs=dict(COLD.dimensions), data=old.data, result=old.result, error=None, trim_x=None, picks={}, options={}))
    spec = v3_builders._build_table(m, files, {}, options)
    return [r[GF] for r in spec.rows]


@pytest.mark.parametrize("choice, counted", [({"tails": "all"}, {0, 1, 2, 3, 4, 5}), ({"tails": "none"}, set()), ({"tails": "select", "tail_ids": ["0", "2", "5"]}, {0, 2, 5})])
def test_tails_for_all_some_or_no_samples_give_version_3s_reported_numbers(mix, load, choice, counted):
    """With no tolerance. Sample 1 has no tail that can be fitted, so choosing it changes nothing."""
    for i, saved in enumerate(load()):
        runs.change(*mix, saved["id"], "A", {"tail": i in counted})
    now = runs.runs(*mix)
    assert [r["values"][GF] for r in now] == as_reported_by_version_3(choice)
    assert [r["values"]["tail_success"] for r in now] == [False, True, True, True, True, True]
    assert all(runs.chart(*mix, r["id"])["differs"] is False for r in now)


def test_a_tail_counts_until_it_is_left_out(mix, load):
    saved, line = load(3)[0], mix[0].history(mix[1])
    assert saved["inputs"]["tail"] is True and saved["values"][GF] == saved["values"]["Gf_with_tail"] and round(saved["values"][GF]) == 1586
    (now,) = runs.change(*mix, saved["id"], "B", {"tail": False})
    assert now["values"][GF] == saved["values"]["Gf_without_tail"] and round(now["values"][GF]) == 1440
    assert {**now["values"], GF: None} == {**saved["values"], GF: None}                       # nothing else depends on it
    assert [r["main"] for r in now["results"]] == [saved["values"][GF], now["values"][GF]]
    assert now["results"][1]["changed"] == [{"field": "Fitted tail", "old": "counted", "new": "left out"}] and now["results"][1]["person"] == "B"
    assert len(mix[0].history(mix[1])) == len(line) + 1
    (back,) = runs.change(*mix, saved["id"], "A", {"tail": True})
    assert back["values"] == saved["values"] and back["inputs"] == saved["inputs"] and len(back["results"]) == 3


def test_the_same_choice_again_saves_nothing(mix, load):
    saved = load(3)[0]
    for values in ({"tail": True}, {"tail": None}, {}):
        assert len(runs.change(*mix, saved["id"], "A", values)[0]["results"]) == 1


def test_trying_a_choice_saves_nothing(mix, load):
    saved = load(3)[0]
    assert runs.try_on(*mix, saved["id"], {"tail": False})["values"][GF] == saved["values"]["Gf_without_tail"]
    assert runs.runs(*mix) == [saved]


def test_the_choice_stays_when_something_else_is_corrected(mix, load, templates):
    saved = load(3)[0]
    runs.change(*mix, saved["id"], "A", {"tail": False})
    (now,) = runs.change(*mix, saved["id"], "A", {"dimensions": {"thickness_mm": 50.0}})
    assert now["inputs"]["tail"] is False and now["values"][GF] == now["values"]["Gf_without_tail"] == pytest.approx(saved["values"]["Gf_without_tail"] / 2)
    (now,) = runs.change(*mix, saved["id"], "A", {}, templates.get("Default_-_Cold_SCB"))
    assert now["inputs"]["tail"] is False


def test_only_the_area_that_counts_is_coloured(mix, load):
    saved = load(3)[0]
    chart = runs.chart(*mix, saved["id"])
    area = float(np.trapezoid(chart["shade"]["y"], chart["shade"]["x"]) + np.trapezoid(chart["shade_tail"]["y"], chart["shade_tail"]["x"]))
    ligament = (75.0 - 15.0) * 25.0
    assert area / ligament * 1e6 == pytest.approx(saved["values"][GF])
    runs.change(*mix, saved["id"], "A", {"tail": False})
    without = runs.chart(*mix, saved["id"])
    assert "shade_tail" not in without and "Extrapolated tail" in [o["name"] for o in without["overlays"]]


def test_the_choice_is_stored_only_for_cold_scb(mix, load, templates):
    saved = load(0, s=DCT)[0]
    assert "tail" not in saved["inputs"]
    with pytest.raises(LibraryError, match="DCT has no fitted tail"):
        runs.change(*mix, saved["id"], "A", {"tail": False})
    assert len(runs.runs(*mix)[0]["results"]) == 1


def test_every_channel_is_listed(mix, load):
    assert runs.points(*mix, load(3)[0]["id"])["columns"] == ["Time (s)", "Stroke (mm)", "Load (kN)", "COD (mm)"]
    assert runs.points(*mix, load(0, s=DCT)[-1]["id"])["columns"] == ["Time (s)", "Stroke (mm)", "Load (kN)", "COD (mm)", "Fitted CMOD (mm)"]


def test_the_wrong_four_channel_template_is_pointed_out(mix, templates):
    """The Cold SCB template turns the load around, so a DCT file read with it seems to start at its highest load."""
    f = DCT.specimens()[0]
    look = lambda t: runs.preview(*mix, "dct", templates.get(t), [(f.name, DCT.file_path(f).read_bytes())])[0]["warning"]
    units = "The file's own units do not match the file template. Column 2 (“STROKE”) is in mm, but it is read as m. Column 3 (“LOAD”) is in kN, but it is read as N. "
    assert (look(COLD.template), look(DCT.template)) == (units + runs.WRONG_TEMPLATE, "")
