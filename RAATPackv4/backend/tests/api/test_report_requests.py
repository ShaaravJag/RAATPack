"""Requests about reports: made, downloaded and opened (plan tasks 43 to 45)."""
import io
import re

import openpyxl
import pytest
from fastapi.testclient import TestClient

from raatpack.config import samples as v3_samples
from raatpack4.api import reports
from raatpack4.api.app import create_app
from raatpack4.library import exports, runs
from scripts import verify_engine as v

SCB = v3_samples.get("scb")
NAMES = re.compile(r"\w+_(\d{8}-\d{6}-[0-9A-F]{6})( \(\d+\))?\.(xlsx|pdf|csv|png)")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as c:
        c.put("/api/person", json={"name": "Sam"})
        yield c


@pytest.fixture
def mix(client, tmp_path):
    """A mix with three SCB files, and a function that asks for a report about it."""
    mix_id = client.post("/api/mixes", json={"name": "Mix A", "project": "Route 1 / phase 2"}).json()["id"]
    library, template = client.app.state.library, client.app.state.templates.get(SCB.template)
    paths = [SCB.file_path(f) for f in SCB.specimens()[:3]]
    saved = runs.load(library, mix_id, "Sam", "scb", template, [(p.name, p.read_bytes()) for p in paths], [{"dimensions": {k: x for k, x in SCB.dimensions.items() if k != "air_voids"}}] * 3)

    def ask(kind="test", **body):
        return client.post(f"/api/mixes/{mix_id}/reports/{kind}", json=({"test": "scb", "runs": [r["id"] for r in saved], "format": "xlsx"} if kind == "test" else {"format": "xlsx"}) | body)
    ask.id, ask.runs = mix_id, saved
    return ask


def test_each_kind_of_file(client, mix, tmp_path):
    """Each has an ID in its name. The end of it belongs to the results, so it leads from a CSV file or a picture to a report with audit pages."""
    starts, ends = {"xlsx": b"PK", "pdf": b"%PDF", "csv": b"\xef\xbb\xbfSpecimen ID", "png": b"\x89PNG"}, set()
    for kind, start in starts.items():
        made = mix(format=kind)
        assert made.status_code == 200, made.text
        name = made.json()["name"]
        assert NAMES.fullmatch(name)[1] == made.json()["id"] and name.startswith("SCB_Route_1_phase_2_") and made.json()["folder"] == str(tmp_path / "exports")
        ends.add(made.json()["id"][-6:])
        got = client.get(f"/api/reports/{name}")
        assert got.content.startswith(start) and got.content == (tmp_path / "exports" / name).read_bytes()
        assert name in got.headers["content-disposition"] and got.headers["content-type"].startswith(exports.KINDS[kind].split(";")[0])
    assert len(ends) == 1
    for kind in ("xlsx", "pdf"):
        name = mix("mix", format=kind).json()["name"]
        assert name.startswith("Mix_Mix_A_") and client.get(f"/api/reports/{name}").content.startswith(starts[kind])


def test_only_the_chosen_samples_and_what_was_typed(client, mix):
    name = mix(runs=[mix.runs[1]["id"]], date="24 Dec 2026", technician="Ann").json()["name"]
    ws = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/reports/{name}").content))["Summary"]
    said = [c.value for row in ws.iter_rows() for c in row if c.value is not None]
    assert "SCB Demo File 2.xlsx" in said and "SCB Demo File 1.xlsx" not in said and "24 Dec 2026" in said and "Ann" in said


def test_the_audit_pages_name_who_made_the_report(client, mix):
    """Whoever is using the program, and not the technician who was typed in for the report."""
    client.put("/api/person", json={"name": "Lee"})
    for kind in ("test", "mix"):
        made = mix(kind, technician="Ann").json()
        ws = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/reports/{made['name']}").content))["Audit"]
        said = {r[0].value: r[1].value for r in ws.iter_rows(max_row=8)}
        assert said["Report ID"].startswith(made["id"]) and re.search(r"\(UTC[+-]\d{4}\) by Lee\.", said["Made"])


def test_a_report_is_never_written_over(client, mix, tmp_path, monkeypatch):
    class Same(reports.datetime):
        @classmethod
        def now(cls):
            return cls(2026, 12, 24, 9, 30)
    monkeypatch.setattr(reports, "datetime", Same)
    names = [mix(format="csv").json()["name"] for _ in range(3)]
    first = names[0].removesuffix(".csv")
    assert re.fullmatch(r"SCB_Route_1_phase_2_20261224-093000-[0-9A-F]{6}", first) and names[1:] == [f"{first} (2).csv", f"{first} (3).csv"]
    assert sorted(p.name for p in (tmp_path / "exports").iterdir()) == sorted(names) and client.get(f"/api/reports/{names[1]}").status_code == 200


def test_half_a_report_is_not_kept(tmp_path, monkeypatch):
    class Full(io.FileIO):
        def write(self, data):
            super().write(data[:3])
            raise OSError(28, "No space left on device")
    monkeypatch.setattr("builtins.open", lambda path, how: Full(path, "x"))
    with pytest.raises(exports.LibraryError, match="could not be written to .*No space left"):
        exports.save(tmp_path, "SCB", "20261224-093000-3F9A1C", "xlsx", b"12345")
    assert list((tmp_path / "exports").iterdir()) == []


def test_what_is_refused(client, mix):
    for body, status, words in (({"runs": []}, 400, "Choose at least one"), ({"runs": ["no"]}, 400, "no longer"), ({"format": "docx"}, 422, ""), ({"test": "no"}, 400, "Choose one of the tests"), ({"criteria": "x"}, 422, "")):
        answer = mix(**body)
        assert answer.status_code == status and words in str(answer.json()["detail"])
    assert mix("mix", format="csv").status_code == 422
    assert client.post("/api/mixes/no/reports/mix", json={"format": "pdf"}).status_code == 404
    assert client.post(f"/api/mixes/{mix.id}/reports/dynamic-modulus", json={"test": "no", "curve": "ea", "format": "pdf"}).status_code == 404


def test_opening_a_report(client, mix, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(exports, "_start", opened.append)
    name = mix(format="csv").json()["name"]
    assert client.post(f"/api/reports/{name}/open").json() == {"ok": True} and client.post("/api/reports-folder/open").json() == {"ok": True}
    assert opened == [tmp_path / "exports" / name, tmp_path / "exports"]

    def fails(path):
        raise OSError(2, "No such program")
    monkeypatch.setattr(exports, "_start", fails)
    answer = client.post(f"/api/reports/{name}/open")
    assert answer.status_code == 400 and f"It is saved in {tmp_path / 'exports'}" in answer.json()["detail"]


def test_only_reports_can_be_opened_or_downloaded(client, mix, tmp_path, monkeypatch):
    """A name from a request never leads to another file or program on the computer."""
    opened = []
    monkeypatch.setattr(exports, "_start", opened.append)
    mix(format="csv")
    (tmp_path / "exports" / "run.command").write_text("rm")
    (tmp_path / "secret.csv").write_text("x")
    for name in ("run.command", "no.pdf", "..%2Fsecret.csv", "..%5Csecret.csv", "%2Fetc%2Fhosts", "exports", ".csv%00"):
        assert client.get(f"/api/reports/{name}").status_code in (404, 405) and client.post(f"/api/reports/{name}/open").status_code in (404, 405), name
    with pytest.raises(exports.NotFound):
        exports.find(tmp_path, "../secret.csv")
    with pytest.raises(exports.NotFound):
        exports.find(tmp_path, str(tmp_path / "secret.csv"))
    assert client.post("/api/reports-folder/open", headers={"origin": "https://example.com"}).status_code == 403
    assert opened == []


def test_a_master_curve(client, mix):
    paths = [v.DM_SET.file_path(f) for f in v.DM_SET.specimens()]
    from raatpack4.library import dm
    library = client.app.state.library
    test = dm.add_files(library, mix.id, None, "Sam", [(p.name, p.read_bytes()) for p in paths])
    test = dm.change(library, mix.id, test["id"], "Sam", {"files": [{"sha256": sha, **s} for sha, s in test["suggested"].items()], "volumetrics": dict(zip(("Gmm", "Gsb", "air_voids", "ac_pct"), v.DM_VOLUMETRICS[0])), "curves": ["ea"]})
    for kind in ("xlsx", "pdf", "csv", "png"):
        name = mix("dynamic-modulus", test=test["id"], curve="ea", format=kind).json()["name"]
        assert name.startswith("E-star_Route_1_phase_2_")


def test_the_program_starts_without_the_drawing_library():
    """It takes long to load, so it is only loaded when a report is made."""
    import subprocess
    import sys
    code = "import sys, raatpack4.api.app; sys.exit('matplotlib' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
