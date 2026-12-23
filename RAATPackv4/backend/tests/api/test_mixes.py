"""The requests the mix screens make."""
import pytest
from fastapi.testclient import TestClient

from raatpack4.api.app import create_app


def program(folder):
    return TestClient(create_app(folder), base_url="http://localhost")


@pytest.fixture
def page(tmp_path):
    with program(tmp_path) as p:
        yield p


def test_create_close_and_reopen(tmp_path):
    with program(tmp_path) as page:
        assert page.get("/api/person").json() == {"name": ""}
        refused = page.post("/api/mixes", json={"name": "One"})
        assert refused.status_code == 400 and "Enter your name" in refused.json()["detail"]
        page.put("/api/person", json={"name": "A. Person"})
        made = page.post("/api/mixes", json={"name": "One", "gmm": 2.5}).json()
    with program(tmp_path) as page:
        assert page.get("/api/person").json() == {"name": "A. Person"}
        assert [m["name"] for m in page.get("/api/mixes").json()] == ["One"]
        assert page.get(f"/api/mixes/{made['id']}").json() == made


def test_only_what_is_sent_changes(page):
    page.put("/api/person", json={"name": "A"})
    made = page.post("/api/mixes", json={"name": "One", "gmm": 2.5, "client": "X"}).json()
    assert page.patch(f"/api/mixes/{made['id']}", json={"binder": "PG 64-22"}).json() == {**made, "binder": "PG 64-22"}
    assert page.patch(f"/api/mixes/{made['id']}", json={"gmm": None}).json()["gmm"] is None


def test_a_missing_mix_says_so(page):
    answer = page.get("/api/mixes/nothing")
    assert answer.status_code == 404 and "not on this computer" in answer.json()["detail"]
