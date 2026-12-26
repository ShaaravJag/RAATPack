"""The side by side requests (plan tasks 37 and 38)."""
import json

import pytest
from fastapi.testclient import TestClient

from raatpack.config import samples as v3_samples
from raatpack4.api.app import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as c:
        c.put("/api/person", json={"name": "Sam"})
        yield c


@pytest.fixture
def mix(client):
    return "/api/mixes/" + client.post("/api/mixes", json={"name": "One"}).json()["id"]


def load(client, mix, test, which):
    s = v3_samples.get(test)
    path = s.file_path(s.specimens()[which])
    entered = {"dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}, "conditions": {"temperature_c": 25}}
    r = client.post(f"{mix}/tests", files=[("files", (path.name, path.read_bytes()))], data={"test": test, "template": s.template or "", "entered": json.dumps([entered])})
    assert r.status_code == 200, r.text
    return r.json()[-1]


def test_leaving_out_and_putting_back(client, mix):
    a, b = load(client, mix, "scb", 0), load(client, mix, "scb", 1)
    first, second = (r["values"]["flexibility_index"] for r in (a, b))

    def average(answer):
        assert answer.status_code == 200, answer.text
        return answer.json()["tests"][0]["groups"][0]["columns"]["flexibility_index"]["average"]
    assert average(client.get(f"{mix}/side-by-side")) == pytest.approx((first + second) / 2)
    assert average(client.post(f"{mix}/side-by-side/leave-out", json={"run": b["id"], "reason": "Cracked"})) == first
    row = client.get(f"{mix}/side-by-side").json()["tests"][0]["groups"][0]["rows"][1]
    assert row["left_out"]["reason"] == "Cracked" and row["left_out"]["person"] == "Sam"
    assert average(client.post(f"{mix}/side-by-side/put-back", json={"run": b["id"]})) == pytest.approx((first + second) / 2)


def test_what_is_refused(client, mix):
    a = load(client, mix, "apa", 0)
    for body in ({"run": a["id"], "wheel": "left"}, {"run": a["id"], "wheel": "left", "reason": "  "}):
        r = client.post(f"{mix}/side-by-side/leave-out", json=body)
        assert r.status_code == 400 and "reason" in r.json()["detail"]
    assert client.post(f"{mix}/side-by-side/leave-out", json={"run": a["id"], "wheel": "right", "reason": "x"}).status_code == 400
    assert client.post(f"{mix}/side-by-side/leave-out", json={"run": "no", "reason": "x"}).status_code == 404
    assert client.get("/api/mixes/no/side-by-side").status_code == 404
    assert client.get(f"{mix}/side-by-side").json()["tests"][0]["groups"][0]["counted"] == 2


def test_a_mix_without_tests(client, mix):
    assert client.get(f"{mix}/side-by-side").json() == {"runs": [], "tests": []}


def test_comparing_mixes(client, mix):
    other = "/api/mixes/" + client.post("/api/mixes", json={"name": "Two"}).json()["id"]
    a, b = load(client, mix, "beam", 0), load(client, other, "beam", 1)
    ids = [m.rsplit("/", 1)[1] for m in (mix, other)]
    asked = "&".join(f"mix={i}" for i in ids)
    found = client.get(f"/api/compare?{asked}").json()
    assert found["mixes"] == [{"id": ids[0], "name": "One", "example": ""}, {"id": ids[1], "name": "Two", "example": ""}]
    assert found["tests"] == [] and [x["mix"] for x in found["alone"]] == ids                       # only the temperature is known, and no sample was chosen
    for m, r in ((mix, a), (other, b)):
        sample = client.post(f"{m}/samples/typed", json={"tab": "beams", "kind": "cut", "type": "Beam", "number": "1", "air_voids_pct": 7}).json()["samples"][0]["id"]
        assert client.patch(f"{m}/tests/{r['id']}", json={"sample": sample, "conditions": {"temperature_c": 20, "frequency_hz": 10, "strain": 400}}).status_code == 200
    [t] = client.get(f"/api/compare?{asked}").json()["tests"]
    assert [m["columns"]["nf50_AASHTO"]["average"] for m in t["groups"][0]["mixes"]] == [r["values"]["nf50_AASHTO"] for r in (a, b)]
    assert {d["mix"] for d in client.get(f"/api/compare/doubts?{asked}").json()} <= set(ids)
    for wrong, code in (("", 400), (f"?mix={ids[0]}", 400), (f"?mix={ids[0]}&mix=no", 404)):
        assert client.get(f"/api/compare{wrong}").status_code == client.get(f"/api/compare/doubts{wrong}").status_code == code


def test_example_data_is_named_in_a_comparison(client, mix):
    row = "115\t1\t4746.9\t2703.7\t4753.9\t25.0\t1.000000\t2.315\t2.495\t7.2"
    assert client.post(f"{mix}/samples", json={"text": row, "tab": "115", "kinds": {"115": "compacted"}}).status_code == 200
    other = client.post("/api/mixes", json={"name": "Two"}).json()["id"]
    first, second = client.get(f"/api/compare?mix={mix.rsplit('/', 1)[1]}&mix={other}").json()["mixes"]
    assert first["example"].startswith("Example data.") and second["example"] == ""
