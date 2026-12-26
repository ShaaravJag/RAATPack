"""The requests the mix screens make."""
import re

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


def test_a_mix_goes_to_another_computer_as_one_file(tmp_path):
    with program(tmp_path / "first") as page:
        page.put("/api/person", json={"name": "Sam"})
        mix = page.post("/api/mixes", json={"name": "Mix 25% / trial é", "gmm": 2.512}).json()
        saved = page.post(f"/api/mixes/{mix['id']}/file").json()
        assert re.fullmatch(r"Mix_25%_trial_e_\d{8}-\d{6}\.raatmix", saved["name"]) and saved["folder"] == str(tmp_path / "first" / "exports")
        got = page.get(f"/api/reports/{saved['name']}")
        assert got.headers["content-type"] == "application/octet-stream" and got.content == (tmp_path / "first" / "exports" / saved["name"]).read_bytes()
        assert page.post(f"/api/mixes/{mix['id']}/file").json()["name"] != saved["name"], "an earlier file is never written over"
        assert page.post("/api/mixes/nothing/file").status_code == 404
    with program(tmp_path / "second") as page:
        def opened(name=saved["name"], data=got.content, **more):
            return page.post("/api/mixes/open", files={"file": (name, data)}, data=more)
        assert opened().status_code == 400 and "Enter your name" in opened().json()["detail"] and page.get("/api/mixes").json() == []
        page.put("/api/person", json={"name": "Kim"})
        damaged = opened(data=got.content[:-20])
        assert damaged.status_code == 400 and f"{saved['name']} is damaged or was changed" in damaged.json()["detail"] and page.get("/api/mixes").json() == []
        assert opened(name="report.xlsx").status_code == 400
        assert opened().json() == {"mix": mix["id"], "already": None} and page.get(f"/api/mixes/{mix['id']}").json() == mix
        assert opened().json()["already"] == {"id": mix["id"], "name": mix["name"], "same": True, "later_here": 0, "later_in_file": 0}
        copy = opened(second_copy="true").json()["mix"]
        assert [m["name"] for m in page.get("/api/mixes").json()] == [mix["name"] + " (copy)", mix["name"]] and copy != mix["id"]
        assert page.post("/api/mixes/open", files={"file": ("a.raatmix", b"")}, headers={"origin": "https://example.com"}).status_code == 403


def test_a_mix_is_rechecked(page):
    page.put("/api/person", json={"name": "Sam"})
    mix = page.post("/api/mixes", json={"name": "One"}).json()
    found = page.get(f"/api/mixes/{mix['id']}/recheck").json()
    assert found["results"] == 0 and found["states"] == {"same": 0, "close": 0, "different": 0, "not_run": 0} and found["changed_calculations"] == []
    assert page.get("/api/mixes/nothing/recheck").status_code == 404


def test_the_practice_files_are_made_and_their_folder_is_opened(page, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr("raatpack4.library.exports.show", shown.append)
    folder = page.post("/api/practice-files").json()["folder"]
    assert folder == str(tmp_path / "practice files") and shown == []
    assert page.post("/api/practice-files/open").json() == {"ok": True} and list(map(str, shown)) == [folder]
