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
