"""Dynamic Modulus through the server, as its screen uses it."""
import pytest
from fastapi.testclient import TestClient

from raatpack.config import samples as v3_samples
from raatpack4.api.app import create_app

SET = v3_samples.get("dynamic_modulus")
FILES = [("files", (p.name, p.read_bytes())) for p in map(SET.file_path, SET.specimens())]
HIRSCH = next(SET.file_path(f) for f in SET.files if f.role == v3_samples.HIRSCH_INPUT)
VOLUMETRICS = {k: SET.dimensions[k] for k in ("Gmm", "Gsb", "air_voids", "ac_pct")}


@pytest.fixture
def ask(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        client.put("/api/person", json={"name": "A"})
        client.at = f"/api/mixes/{client.post('/api/mixes', json={'name': 'One', 'binder': 'PG 64-22'}).json()['id']}/dynamic-modulus"
        yield client


def test_from_the_files_to_a_master_curve_and_back(ask):
    first = ask.post(ask.at + "/new/files", files=FILES).json()
    one = f"{ask.at}/{first['id']}"
    assert first["problems"] == [] and len(first["suggested"]) == 9
    ask.patch(one, json={"files": [{"sha256": k, **s} for k, s in first["suggested"].items()], "volumetrics": VOLUMETRICS, "binder": {"method": "pg", "grade": "PG 64-22"}})
    ask.post(one + "/hirsch", data={"rad_per_s": "true"}, files={"file": (HIRSCH.name, HIRSCH.read_bytes())})
    now = ask.patch(one, json={"curves": ["ea", "hirsch_vts"], "ref_temp_c": 21.1, "temp_source": "chamber"}).json()
    assert list(now["values"]["curves"]) == ["ea", "hirsch_vts"] == list(now["charts"]) and now["inputs"]["hirsch"]["rad_per_s"] is True and now["inputs"]["temp_source"] == "chamber"
    assert ask.get(one).json() == now and [t["id"] for t in ask.get(ask.at).json()] == [first["id"]]
    file = ask.get(f"{one}/files/{now['inputs']['files'][0]['sha256']}")
    assert file.content == FILES[0][1][1] and "%231_" in file.headers["content-disposition"]
    assert ask.patch(one, json={"hirsch": None}).json()["inputs"]["hirsch"] is None
    assert ask.patch(one, json={"curves": None, "samples": None, "ref_temp_c": None}).json()["inputs"]["ref_temp_c"] == 21.1, "a blank is not a change"
    assert ask.post(one + "/remove").json() == [] and ask.get(one).status_code == 404


def test_what_the_mix_knows_and_what_can_be_chosen(ask):
    assert ask.get(ask.at + "/known").json() == {"grade": {"value": "PG 64-22", "from": "mix details"}}
    about = ask.get("/api/tests").json()["dynamic_modulus"]
    assert len(about["grades"]) == 49 and list(about["binder_tests"]) == ["dsr", "penetration", "rotational"] and len(about["curves"]) == 6 and about["limits"] == {"rsq": 0.95, "cov": 13.0}


def test_a_refusal_says_why_and_starts_nothing(ask):
    refused = ask.patch(ask.at + "/new", json={"volumetrics": {**VOLUMETRICS, "Gsb": None}})
    assert refused.status_code == 400 and refused.json()["detail"] == "Enter Gsb."
    assert ask.post(ask.at + "/new/files", files=[("files", ("a.csv", b"x"))]).status_code == 400
    assert ask.get(ask.at).json() == [] and ask.get(ask.at + "/none").status_code == 404 and ask.patch(ask.at + "/none", json={}).status_code == 404
