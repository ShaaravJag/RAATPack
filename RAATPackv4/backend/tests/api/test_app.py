"""The server starts, keeps its data where it should, and answers only this computer."""
import json

import pytest
from fastapi.testclient import TestClient

from raatpack4 import __version__, config
from raatpack4.api.app import create_app


def test_the_server_answers_and_makes_its_folder(tmp_path):
    folder = tmp_path / "data"
    app = create_app(folder)
    assert not folder.exists()
    with TestClient(app, base_url="http://localhost") as page:
        assert page.get("/api/health").json() == {"ok": True, "app": "RAAT-Pack 4", "version": __version__}
    assert folder.is_dir()


def test_other_websites_are_refused(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as page:
        assert page.get("/api/health", headers={"host": "example.com"}).status_code == 400
        answer = page.get("/api/health", headers={"origin": "https://example.com"})
        assert "access-control-allow-origin" not in answer.headers and answer.status_code == 403
        file = {"file": ("x.xlsx", b"x")}
        for origin, status in (("https://example.com", 403), ("null", 403), ("http://localhost.example.com", 403), ("http://localhost:8766", 400)):
            assert page.post("/api/templates/import", files=file, headers={"origin": origin}).status_code == status      # 400: it got through, and is not a template


def test_the_screens_are_served_and_nothing_outside_them(tmp_path):
    screens = tmp_path / "dist"
    screens.mkdir()
    (screens / "index.html").write_text("<p>screens</p>")
    (tmp_path / "private.txt").write_text("private")
    with TestClient(create_app(tmp_path / "data", screens), base_url="http://localhost") as page:
        assert page.get("/").text == "<p>screens</p>"
        for path in ("/../private.txt", "/%2e%2e/private.txt", "/..%2fprivate.txt"):
            assert "private" not in page.get(path).text


def test_without_built_screens_it_says_how_to_build_them(tmp_path):
    with TestClient(create_app(tmp_path, tmp_path / "none"), base_url="http://localhost") as page:
        assert "npm run build" in json.dumps(page.get("/").json())


@pytest.mark.parametrize("system", ["darwin", "win32", "linux"])
def test_version_4_has_its_own_folder(monkeypatch, system):
    from raatpack.config import settings as v3

    monkeypatch.setattr("sys.platform", system)
    monkeypatch.delenv("RAATPACK4_DATA_DIR", raising=False)
    monkeypatch.delenv("RAATPACK_DATA_DIR")
    ours, theirs = config.data_folder(), v3._default_data_dir()
    assert ours.parent == theirs.parent and ours.name == "RAATPack4" and theirs.name == "RAATPack"
