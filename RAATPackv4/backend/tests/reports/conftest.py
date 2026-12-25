"""Shared by the report tests: a mix with version 3's sample files in it, version 3's own reports of the same files, and a reader for PDF files."""
import re
import zlib

import pytest
from fastapi.testclient import TestClient

from raatpack.api.app import create_app
from report_mix import loader, new_mix, putter


@pytest.fixture
def mix(tmp_path):
    return new_mix(tmp_path / "library")


@pytest.fixture
def load(mix, templates):
    """load("scb", 0, temperature_c=25) saves the first SCB sample file, tested at 25 °C."""
    return loader(mix, templates)


@pytest.fixture
def put(mix):
    return putter(mix)


@pytest.fixture(scope="session")
def version_3():
    """version_3("scb", {0: ("SCB · 1", 7.1)}, project, options) are the Excel and CSV files version 3 makes for these sample files, with these names and air voids."""
    with TestClient(create_app()) as client:
        def ask(how, path, **more):
            answer = getattr(client, how)(f"/api/ws/{path}", **more)
            assert answer.status_code == 200, answer.text
            return answer

        def report(test, files, project, options=None):
            loaded = ask("post", f"{test}/samples").json()
            ids = [f["id"] for f in loaded.get("state", loaded)["files"]]
            for which, (name, voids) in files.items():
                ask("put", f"{test}/files/{ids[which]}", json={"specimen_id": name, "inputs": {"air_voids": voids}})
            ask("put", f"{test}/project", json={"project": project, "options": options or {}})
            ask("post", f"{test}/run")
            return [ask("post", f"{test}/export", json={"format": form, "file_ids": [ids[which] for which in files]}).content for form in ("xlsx", "csv")]
        yield report


def _pdf(data):
    """The words on each page of a PDF file, as (from the left, from the bottom, size, words), in the order they were written. Read from the file itself."""
    parts = {int(n): body for n, body in re.findall(rb"(\d+) 0 obj\n(.*?)\nendobj", data, re.S)}

    def number(body, name):
        return int(re.search(name + rb"\s+(\d+) 0 R", body)[1])

    def stream(n):
        return zlib.decompressobj().decompress(parts[n].split(b"stream", 1)[1].lstrip(b"\r\n"))
    fonts = {}
    for name, n in re.findall(rb"/(F\d[\w-]*)\s+(\d+) 0 R", next(b for b in parts.values() if re.match(rb"<<\s*/F\d[\w-]*\s+\d+ 0 R", b))):
        found = re.findall(rb"^<(\w+)> <\w+> \[(.*?)\]", stream(number(parts[int(n)], b"/ToUnicode")), re.M)
        fonts[name] = {int(first, 16) + k: bytes.fromhex(c.decode()).decode("utf-16-be") for first, codes in found for k, c in enumerate(re.findall(rb"<(\w+)>", codes))}

    def plain(text):
        text = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), text)
        return re.sub(rb"\\(.)", lambda m: {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}.get(m[1], m[1]), text, flags=re.S)
    pages = []
    for body in parts.values():
        if re.match(rb"<<\s*/Type\s*/Page\s", body):
            words = []
            for x, y, block in re.findall(rb"1 0 -?0 1 (\S+) (\S+) cm\nBT\n(.*?)\nET", stream(number(body, b"/Contents")), re.S):
                said = "".join(fonts[font][c] for font, line in re.findall(rb"/(F[\w-]+) \S+ Tf(.*?)(?=/F[\w-]+ \S+ Tf|$)", block, re.S)
                               for piece in re.findall(rb"\(((?:\\.|[^\\)])*)\)", line, re.S) for c in plain(piece))
                words.append((float(x), float(y), float(re.search(rb"/F\d[\w-]* (\S+) Tf", block)[1]), said))
            pages.append(words)
    return pages


@pytest.fixture(scope="session")
def read_pdf():
    return _pdf
