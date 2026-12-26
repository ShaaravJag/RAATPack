"""Every export of a mix with example data says so, on every page and sheet, and no other export does (plan task 50)."""
import csv
import io

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from raatpack.config import samples as v3_samples
from raatpack4 import config
from raatpack4.api.app import create_app
from raatpack4.engine.modules import registry
from raatpack4.library import catalog, example_plan, exports, runs

MADE_UP = "Example data. Everything in this mix is made up. None of it was measured."


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """The program with both example mixes, and one of the lab's own files in a mix beside them."""
    with TestClient(create_app(tmp_path_factory.mktemp("examples")), base_url="http://127.0.0.1") as c:
        c.put("/api/person", json={"name": "Sam"})
        assert [m["here"] for m in c.get("/api/examples").json()] == [False, False]
        c.examples = {m["name"][-1]: m["id"] for m in c.post("/api/examples").json()}
        c.real = c.post("/api/mixes", json={"name": "Real"}).json()["id"]
        s = v3_samples.get("scb")
        path = s.file_path(s.specimens()[0])
        runs.load(c.app.state.library, c.real, "Sam", "scb", c.app.state.templates.get(s.template), [(path.name, path.read_bytes())], [{"dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}}])
        yield c


@pytest.fixture(scope="module")
def export(client):
    def ask(mix_id, kind, **body):
        answer = client.post(f"/api/mixes/{mix_id}/reports/{kind}", json=body)
        assert answer.status_code == 200, answer.text
        return exports.find(client.app.state.data_folder, answer.json()["name"]).read_bytes()
    return ask


def of_a_test(client, mix_id, test, form):
    of = [r["id"] for r in client.get(f"/api/mixes/{mix_id}/tests").json() if r["test"] == test]
    return {"kind": "test", "test": test, "runs": of[-1:] if registry.get(test).single_export else of, "format": form}


def reports(client, form):
    """Each kind of report of example mix A in this format: (a name, what to ask for)."""
    a = client.examples["A"]
    yield from ((test, of_a_test(client, a, test, form)) for test in catalog.READY)
    yield "dynamic modulus", {"kind": "dynamic-modulus", "test": client.get(f"/api/mixes/{a}/dynamic-modulus").json()[0]["id"], "curve": "ea", "format": form}
    if form in ("xlsx", "pdf"):
        yield "whole mix", {"kind": "mix", "format": form}


def test_every_sheet_of_every_excel_report(client, export):
    for name, body in reports(client, "xlsx"):
        book = openpyxl.load_workbook(io.BytesIO(export(client.examples["A"], **body)))
        assert "Audit" in book.sheetnames and len(book.sheetnames) > 1
        for ws in book.worksheets:
            assert [c.value for row in ws.iter_rows(max_row=8) for c in row].count(MADE_UP) == 1, (name, ws.title)
            assert ws.oddHeader.center.text == MADE_UP, (name, ws.title)


def test_every_page_of_every_pdf_report(client, export, read_pdf):
    for name, body in reports(client, "pdf"):
        pages = read_pdf(export(client.examples["A"], **body))
        assert len(pages) > 1
        for n, page in enumerate(pages, 1):
            [(x, y, _, _)] = [w for w in page if w[3] == MADE_UP]
            assert y > max(other[1] for other in page if other[3] != MADE_UP), (name, n)             # above everything else, and on no other words


def test_every_row_of_every_csv_file(client, export):
    for name, body in reports(client, "csv"):
        head, *rows = csv.reader(io.StringIO(export(client.examples["A"], **body).decode("utf-8-sig")))
        assert head[-1] == "Notes" and rows and all(r[-1].startswith(MADE_UP) for r in rows), name


def test_every_picture(client, export):
    for name, body in reports(client, "png"):
        picture = Image.open(io.BytesIO(export(client.examples["A"], **body))).convert("RGB")
        top = picture.crop((0, 0, picture.width, picture.height // 20))
        assert any(r > 150 and g < 60 and b < 60 for _, (r, g, b) in top.getcolors(1 << 24)), name    # the words are the only red ones up there


def test_no_cell_of_an_excel_report_moves_because_of_the_mark(client, export, monkeypatch):
    a = client.examples["A"]
    for body in of_a_test(client, a, "scb", "xlsx"), {"kind": "mix", "format": "xlsx"}:
        marked = openpyxl.load_workbook(io.BytesIO(export(a, **body)))
        with monkeypatch.context() as m:
            m.setattr("raatpack4.library.examples.of", lambda *_: "")
            plain = openpyxl.load_workbook(io.BytesIO(export(a, **body)))
        for ws in plain.worksheets:
            if ws.title == "Audit":                          # it says when the report was made
                continue
            other = {c.coordinate: c.value for row in marked[ws.title].iter_rows() for c in row if c.value not in (None, MADE_UP)}
            mine = {c.coordinate: c.value for row in ws.iter_rows() for c in row if c.value is not None}
            assert mine.keys() == other.keys() and {k for k in mine if mine[k] != other[k] and "Report ID" not in str(mine[k])} == set()


def test_a_report_of_the_labs_own_files_says_nothing(client, export, read_pdf):
    for form in "xlsx", "pdf", "csv":
        data = export(client.real, **of_a_test(client, client.real, "scb", form))
        if form == "xlsx":
            said = [c.value for ws in openpyxl.load_workbook(io.BytesIO(data)).worksheets for row in ws.iter_rows() for c in row]
        else:
            said = [w[3] for page in read_pdf(data) for w in page] if form == "pdf" else [data.decode("utf-8-sig")]
        assert said and not any("example" in str(w).lower() for w in said), form


def test_the_screens_are_told_too(client):
    a, b = client.examples["A"], client.examples["B"]
    assert {m["id"]: m["example"] for m in client.get("/api/mixes").json()} == {a: MADE_UP, b: MADE_UP, client.real: ""}
    assert (client.get(f"/api/mixes/{a}").json()["example"], client.get(f"/api/mixes/{client.real}").json()["example"]) == (MADE_UP, "")
    assert {s["example"] for s in client.get("/api/search", params={"text": "SCB/DCT 1"}).json()["samples"]} == {MADE_UP}
    e = next(e for e in example_plan.FILES if e.test == "htidt")
    files = [("files", (e.name, (config.EXAMPLES / e.path).read_bytes())), ("files", ("x.csv", b"1,2"))]
    assert [p["example"] for p in client.post(f"/api/mixes/{client.real}/tests/preview", files=files, data={"test": "htidt", "template": example_plan.TEMPLATES["htidt"]}).json()] == [True, False]
