"""Machine files go in and their results come out through the server, as the screens use it."""
import json

import pytest
from fastapi.testclient import TestClient

from raatpack.config import samples as v3_samples
from raatpack4.api.app import create_app

MTS = "MTS_TWSX_stroke_mm_load_kN_-_IDEAL-CT_Bond"


@pytest.fixture
def ask(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        client.put("/api/person", json={"name": "A"})
        client.at = f"/api/mixes/{client.post('/api/mixes', json={'name': 'One'}).json()['id']}/tests"
        yield client


def upload(*which):
    s = v3_samples.get("ideal_ct")
    return [("files", (s.specimens()[i].name, s.file_path(s.specimens()[i]).read_bytes())) for i in which]


def test_load_correct_and_get_the_file_back(ask):
    form = {"test": "ideal_ct", "template": MTS}
    assert [p["problem"] for p in ask.post(ask.at + "/preview", data=form, files=upload(0, 1)).json()] == ["", ""]
    entered = [{"dimensions": {"thickness_mm": 62, "diameter_mm": 150}}, {"dimensions": {"thickness_mm": 62, "diameter_mm": 150}, "air_voids_pct": 7}]
    saved = ask.post(ask.at, data={**form, "entered": json.dumps(entered)}, files=upload(0, 1)).json()
    assert [round(r["values"]["CT_index"], 1) for r in saved] == [116.5, 109.0]            # as printed in version 2's report
    one = f"{ask.at}/{saved[0]['id']}"
    file = ask.get(one + "/file")
    assert file.content == upload(0)[0][1][1] and "IDEALCT%20Demo%20File%201.xlsx" in file.headers["content-disposition"]
    assert ask.get(one + "/chart").json()["overlays"] and ask.get(one + "/points").json()["total"] > 1000
    assert len(ask.patch(one, json={"dimensions": {"thickness_mm": 61}}).json()[0]["results"]) == 2
    assert len(ask.patch(one, json={"template": "Default_-_IDEAL-CT"}).json()[0]["results"]) == 3
    assert [r["file_name"] for r in ask.post(one + "/remove").json()] == ["IDEALCT Demo File 2.xlsx"] == [r["file_name"] for r in ask.get(ask.at).json()]


def test_a_point_is_tried_then_saved_then_taken_back(ask):
    s = v3_samples.get("scb")
    f = s.specimens()[0]
    form = {"test": "scb", "template": s.template, "entered": json.dumps([{"dimensions": s.dimensions}])}
    (first,) = ask.post(ask.at, data=form, files=[("files", (f.name, s.file_path(f).read_bytes()))]).json()
    one = f"{ask.at}/{first['id']}"
    tried = ask.post(one + "/try", json={"picks": {"inflection": 2.266}}).json()
    assert round(tried["values"]["flexibility_index"], 2) == 7.32 and tried["chart"]["overlays"] and ask.get(ask.at).json() == [first]
    (saved,) = ask.patch(one, json={"picks": {"inflection": 2.266}}).json()
    assert saved["values"] == tried["values"] and saved["inputs"]["picks"] == {"inflection": 2.266}
    (trimmed,) = ask.patch(one, json={"trim_x": 0.2}).json()
    assert trimmed["inputs"]["trim_x"] == 0.2 and trimmed["inputs"]["picks"] == {"inflection": 2.266}          # only what is sent is changed
    (back,) = ask.patch(one, json={"trim_x": None, "picks": {"inflection": None}}).json()
    assert back["values"] == first["values"] and back["inputs"] == first["inputs"] and len(back["results"]) == 4
    refused = ask.post(one + "/try", json={"trim_x": 3})
    assert refused.status_code == 400 and "before its peak" in refused.json()["detail"]


@pytest.mark.parametrize("change,says", [
    ({"test": "dynamic_modulus"}, "Choose one of the tests"), ({"test": "nothing"}, "Choose one of the tests"), ({"template": "nothing"}, "Choose a file template"),
    ({"template": "Default_-_Beam"}, "is not for IDEAL-CT files"), ({"entered": "nonsense"}, "Nothing was saved"), ({"entered": "[]"}, "at least one machine file")])
def test_a_request_that_cannot_be_right_is_explained(ask, change, says):
    answer = ask.post(ask.at, data={"test": "ideal_ct", "template": MTS, "entered": "[{}]", **change}, files=upload(0))
    assert answer.status_code == 400 and says in answer.json()["detail"]
    assert ask.get(ask.at).json() == []


def test_the_tests_and_templates_are_listed(ask):
    found = ask.get("/api/tests").json()
    assert [t["id"] for t in found["tests"]] == ["ideal_ct", "scb", "cold_scb", "dct", "htidt", "bond", "apa", "hamburg", "beam"] and len(found["templates"]) == 23
    assert [t["id"] for t in found["tests"] if t["one_file"]] == ["apa", "hamburg", "beam"] and [t["criteria"] for t in found["tests"] if t["criteria"]] == ["CT Index criteria"]
