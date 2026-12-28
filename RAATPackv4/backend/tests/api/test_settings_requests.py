"""The settings through the server, as the screens use them."""
import pytest
from fastapi.testclient import TestClient

from raatpack4.api.app import create_app

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.fixture
def ask(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        yield client


def test_change_them_and_take_a_value_away(ask, tmp_path):
    start = ask.get("/api/settings").json()
    assert start["institution"].startswith("Rutgers") and start["has_logo"] is False and start["data_folder"] == str(tmp_path)
    after = ask.patch("/api/settings", json={"theme": "dark", "cov_by_test": {"scb": 25}, "usual": {"scb": {"temperature_c": 25, "speed_mm_min": 50}}}).json()
    assert after == {**start, "theme": "dark", "cov_by_test": {"scb": 25}, "usual": {"scb": {"temperature_c": 25, "speed_mm_min": 50}}} == ask.get("/api/settings").json()
    after = ask.patch("/api/settings", json={"cov_by_test": {"scb": None}, "usual": {"scb": {"temperature_c": None, "speed_mm_min": 50}}}).json()
    assert after == {**start, "theme": "dark", "usual": {"scb": {"speed_mm_min": 50}}}
    assert ask.patch("/api/settings", json={"cov_pct": 0}).json()["detail"] == "The COV limit should be a number above 0, and not more than 100."


def test_the_logo(ask):
    assert ask.get("/api/settings/logo").status_code == 404
    assert ask.post("/api/settings/logo", files={"file": ("logo.svg", PNG)}).json()["has_logo"] is True, "what is inside counts, not the name"
    logo = ask.get("/api/settings/logo")
    assert logo.content == PNG and logo.headers["content-type"] == "image/png"
    assert ask.post("/api/settings/logo", files={"file": ("logo.png", b"<svg/>")}).status_code == 400 and ask.get("/api/settings/logo").content == PNG
    assert ask.delete("/api/settings/logo").json()["has_logo"] is False


def test_the_tests_say_which_conditions_they_have(ask):
    tests = {t["id"]: [c["key"] for c in t["conditions"]] for t in ask.get("/api/tests").json()["tests"]}
    assert tests["apa"] == ["temperature_c", "hose_pressure_psi", "wheel_load_lb", "cycles"] and len(tests) == 9 and all(keys[0] == "temperature_c" for keys in tests.values())
