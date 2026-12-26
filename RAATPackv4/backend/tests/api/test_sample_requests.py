"""The requests the sample screens make."""
import pytest
from fastapi.testclient import TestClient

from raatpack4.api.app import create_app

ROW = "115\t{}\t4500.0\t2650.0\t4650.0\t25.0\t1.000\t2.250\t2.500\t10.0"
KINDS = {"115": "compacted"}


@pytest.fixture
def ask(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        client.put("/api/person", json={"name": "A"})
        client.at = f"/api/mixes/{client.post('/api/mixes', json={'name': 'One'}).json()['id']}/samples"
        yield client


def test_paste_into_a_tab_type_one_correct_it_and_take_it_out(ask):
    assert len(ask.post(ask.at + "/preview", json={"text": ROW.format(1), "tab": "62"}).json()["rows"]) == 1
    saved = ask.post(ask.at, json={"text": ROW.format(1), "tab": "62", "kinds": KINDS}).json()
    assert saved["tabs"] == [{"tab": "62", "name": "62 mm", "samples": 1}, {"tab": "115", "name": "115 mm", "samples": 0},
                             {"tab": "170", "name": "170 mm", "samples": 0}, {"tab": "beams", "name": "Beams", "samples": 0}]
    typed = ask.post(ask.at + "/typed", json={"tab": "beams", "kind": "cut", "type": "Beam", "number": "1"}).json()["samples"][1]
    changed = ask.patch(f"{ask.at}/{typed['id']}", json={"number": "7", "air_voids_pct": 6.5}).json()["samples"][1]
    assert (changed["label"], changed["air_voids_pct"], changed["dry_g"]) == ("Beam · 7", 6.5, None)
    left = ask.post(ask.at + "/remove", json={"samples": [typed["id"]]}).json()
    assert [s["label"] for s in left["samples"]] == ["115 · 1"] and ask.get(ask.at).json() == left


def test_refusals_say_why(ask):
    assert ask.post(ask.at, json={"text": ROW.format(1), "kinds": KINDS}).status_code == 422      # no tab
    sample = ask.post(ask.at, json={"text": ROW.format(1), "tab": "115", "kinds": KINDS}).json()["samples"][0]["id"]
    refused = ask.patch(f"{ask.at}/{sample}", json={"number": ""})
    assert (refused.status_code, refused.json()["detail"]) == (400, "Enter a sample ID.")
    assert ask.patch(f"{ask.at}/x", json={"number": "2"}).status_code == 404
    assert ask.post(f"{ask.at}/remove", json={"samples": ["x"]}).status_code == 404


def test_what_the_weights_give(ask):
    """By hand: 4491 / 2000 = 2.2455 -> 2.246, and 100 x (1 - 2.2455 / 2.5) = 10.18 -> 10.2."""
    weights = {"dry_g": 4491, "in_water_g": 2650, "surface_dry_g": 4650, "k": 1, "gmm": 2.5}
    assert ask.post("/api/weights", json=weights).json() == {"impossible": "", "gmb": 2.246, "air_voids_pct": 10.2}
    assert ask.post("/api/weights", json={**weights, "gmm": None}).json() == {"impossible": "", "gmb": 2.246, "air_voids_pct": None}
    assert ask.post("/api/weights", json={"dry_g": 4491}).json() == {"impossible": "", "gmb": None, "air_voids_pct": None}
    assert "larger than the weight in water" in ask.post("/api/weights", json={**weights, "surface_dry_g": 2000}).json()["impossible"]


def test_a_suggested_match_is_confirmed_or_answered_with_none(ask):
    def put(kind, sample_type, number):
        return ask.post(ask.at + "/typed", json={"tab": "115", "kind": kind, "type": sample_type, "number": number}).json()["samples"][-1]
    whole, cut, other = put("compacted", "115", "1"), put("cut", "SCB/DCT", "1"), put("cut", "OVERLAY", "1")
    assert (cut["cut_from"], cut["cut_from_suggested"]) == (None, whole["id"])
    found = ask.post(ask.at + "/links", json={"links": {cut["id"]: whole["id"]}}).json()["samples"]
    assert [(s["cut_from"], s["cut_from_suggested"]) for s in found] == [(None, None), (whole["id"], None), (None, whole["id"])]
    assert ask.patch(f"{ask.at}/{other['id']}", json={"gmm": 2.5}).json()["samples"][2]["cut_from_suggested"] == whole["id"]     # not answered yet
    assert ask.patch(f"{ask.at}/{other['id']}", json={"cut_from": None}).json()["samples"][2]["cut_from_suggested"] is None
