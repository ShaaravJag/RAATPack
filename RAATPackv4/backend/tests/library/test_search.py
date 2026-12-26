"""Finding a mix by its details and a sample by its number, and the tests listed beside each mix (SPEC 5.1, S-7, plan task 41)."""
import pytest
from fastapi.testclient import TestClient

from raatpack.config import samples as v3_samples
from raatpack4.api.app import create_app
from raatpack4.library import dm, runs, samples, search
from raatpack4.library.store import Library


@pytest.fixture
def library(tmp_path):
    return Library(tmp_path / "library")


def mix(library, name, **details):
    return library.create_mix("A", {"name": name, **details})["id"]


def put(library, mix_id, sample_type, number, tab="115", kind="compacted"):
    return samples.add(library, mix_id, "A", {"tab": tab, "kind": kind, "type": sample_type, "number": number, "air_voids_pct": 7.1})[-1]["id"]


def labels(library, text):
    return [(s["mix"], s["label"]) for s in search.search(library, text)["samples"]]


def names(library, text):
    every = {m["id"]: m["name"] for m in library.mixes()}
    return [every[i] for i in search.search(library, text)["mixes"]]


@pytest.fixture
def two(library):
    first, second = mix(library, "Example 9.5 mm", project="Route 12", client="Client A"), mix(library, "Example 19 mm", binder="PG 64-22")
    for sample_type, number in (("115", "1"), ("115", "12"), ("SCB/DCT", "12"), ("LTOA SCB", "12"), ("115", "120")):
        put(library, first, sample_type, number, kind="compacted" if sample_type == "115" else "cut")
    put(library, second, "IDEAL-CT", "12")
    return first, second


def test_a_number_finds_every_sample_that_has_it_and_its_mix(library, two):
    # The exact number comes first, in the mix that was changed last, and then numbers that start with it.
    assert labels(library, "12") == [("Example 19 mm", "IDEAL-CT · 12"), *[("Example 9.5 mm", n) for n in ("115 · 12", "SCB/DCT · 12", "LTOA SCB · 12", "115 · 120")]]
    found = search.search(library, "12")["samples"][1]
    assert found == {"id": found["id"], "mix_id": two[0], "mix": "Example 9.5 mm", "label": "115 · 12", "tab": "115 mm", "kind": "compacted", "air_voids_pct": 7.1, "example": ""}


@pytest.mark.parametrize("text", ["SCB/DCT 12", "scb/dct · 12", "SCB/DCT·12", " Scb/Dct  12 ", "SCB/DCT #12"])
def test_a_type_and_number_together_find_one_sample_however_they_are_typed(library, two, text):
    assert labels(library, text) == [("Example 9.5 mm", "SCB/DCT · 12")]


def test_the_start_of_a_name_finds_it_but_the_middle_does_not(library, two):
    assert [n for _, n in labels(library, "ltoa")] == ["LTOA SCB · 12"]
    assert [n for _, n in labels(library, "115")] == ["115 · 1", "115 · 12", "115 · 120"]
    assert labels(library, "2") == [] and labels(library, "DCT 12") == []


def test_mixes_are_found_by_every_word_of_their_details(library, two):
    assert names(library, "example") == ["Example 19 mm", "Example 9.5 mm"]
    assert names(library, "client a ROUTE") == ["Example 9.5 mm"] and names(library, "64-22") == ["Example 19 mm"]
    assert names(library, "example route 64-22") == [] and names(library, "12") == ["Example 9.5 mm"]


@pytest.mark.parametrize("text", ["", "   ", "·", "#"])
def test_nothing_is_found_for_nothing(library, two, text):
    assert search.search(library, text) == {"mixes": [], "samples": [], "more": 0}


def test_a_long_list_is_cut_and_says_how_many_are_missing(library, monkeypatch):
    monkeypatch.setattr(search, "MOST", 3)
    one = mix(library, "One")
    for n in (10, 11, 1, 12, 13):
        put(library, one, "115", str(n))
    found = search.search(library, "1")
    assert [s["label"] for s in found["samples"]] == ["115 · 1", "115 · 10", "115 · 11"] and found["more"] == 2


def test_a_corrected_or_removed_sample_is_found_as_it_is_now(library, two):
    s = search.search(library, "SCB/DCT 12")["samples"][0]
    samples.change(library, s["mix_id"], s["id"], "A", {"number": "77"})
    assert labels(library, "SCB/DCT 12") == [] and labels(library, "77") == [("Example 9.5 mm", "SCB/DCT · 77")]
    samples.remove(library, s["mix_id"], [s["id"]], "A")
    assert labels(library, "77") == []


def test_the_list_of_mixes_names_the_tests_that_were_run(library, two, templates):
    assert [m["tests"] for m in search.mixes(library)] == [[], []]
    s = v3_samples.get("scb")
    path = s.file_path(s.specimens()[0])
    entered = {"dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}, "conditions": {}, "sample": None}
    saved = runs.load(library, two[0], "A", "scb", templates.get(s.template), [(path.name, path.read_bytes())], [entered])[-1]
    dm.change(library, two[0], None, "A", {"ref_temp_c": 20})
    found = {m["name"]: m["tests"] for m in search.mixes(library)}
    assert found == {"Example 9.5 mm": ["SCB", "Dynamic Modulus"], "Example 19 mm": []}
    runs.remove(library, two[0], saved["id"], "A")
    assert {m["name"]: m["tests"] for m in search.mixes(library)}["Example 9.5 mm"] == ["Dynamic Modulus"]


def test_the_requests(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1") as page:
        page.put("/api/person", json={"name": "Sam"})
        one = page.post("/api/mixes", json={"name": "One"}).json()["id"]
        page.post(f"/api/mixes/{one}/samples/typed", json={"tab": "62", "kind": "cut", "type": "HAM", "number": "4"})
        assert page.get("/api/search", params={"text": "HAM · 4"}).json()["samples"][0]["mix_id"] == one
        assert page.get("/api/search").json()["samples"] == [] and page.get("/api/mixes").json()[0]["tests"] == []
