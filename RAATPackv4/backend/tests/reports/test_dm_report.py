"""The Dynamic Modulus report, one for each master curve, against the one version 3 makes (SPEC A-7, plan tasks 43 and 44)."""
import csv
import io
import re
from datetime import datetime

import openpyxl
import pytest

from raatpack.config import samples as v3_samples
from raatpack4.library import dm, samples
from raatpack4.library.errors import LibraryError
from raatpack4.reports import audit, builders, excel, table
from scripts import verify_engine as v
from test_excel import looks_right

SET = v3_samples.get("dynamic_modulus")
PATHS = [SET.file_path(f) for f in SET.specimens()]
HIRSCH = next(SET.file_path(f) for f in SET.files if f.role == v3_samples.HIRSCH_INPUT)
VOLUMETRICS = dict(zip(("Gmm", "Gsb", "air_voids", "ac_pct"), v.DM_VOLUMETRICS[0]))
TYPED = {"date": "24 Dec 2026", "technician": "Sam"}


def saved(mix, ids=(), curves=tuple(dm.CURVES), **more):
    test = dm.add_files(*mix, None, "Sam", [(p.name, p.read_bytes()) for p in PATHS])
    test = dm.set_hirsch(*mix, test["id"], "Sam", HIRSCH.name, HIRSCH.read_bytes(), False)
    return dm.change(*mix, test["id"], "Sam", {"files": [{"sha256": sha, **s} for sha, s in test["suggested"].items()], "volumetrics": VOLUMETRICS, "binder": {"method": "pg", "grade": "PG 64-22"},
                                               "gradation": v.DM_GRADATIONS[0], "curves": list(curves), **({"samples": list(ids)} if ids else {}), **more})


@pytest.fixture(scope="module")
def version_3():
    old = v.v3_dynamic()
    old.send("post", "/volumetrics", json=VOLUMETRICS)
    old.send("post", "/binder/pg", json={"grade": "PG 64-22"})
    old.send("put", "/ampt/assign", json=dict(slots=[old.ids[i:i + 3] for i in (0, 3, 6)], target_temps_c=[[4.0, 20.0, 45.0]] * 3))
    old.state["temp_source"] = "target"
    old.send("post", "/witczak", json=v.DM_GRADATIONS[0])
    old.send("post", "/hirsch/file", data={"rad_per_s": "false"}, files={"file": (HIRSCH.name, HIRSCH.read_bytes())})
    old.send("post", "/run", json=dict(curves=list(dm.CURVES), ref_temp_c=20.0, temp_source="target"))
    old.state["project"] = {"project": "Route 1", "mix_type": "12.5M64", "institution": "Rutgers Asphalt Pavement Laboratory", **TYPED}
    return lambda key: old.client.post("/api/dm/export", json={"curve": key, "format": "xlsx"}).content


def cells(data):
    return {ws.title: {c.coordinate: (c.value, c.number_format) for row in ws.iter_rows() for c in row if c.value is not None} for ws in openpyxl.load_workbook(io.BytesIO(data)).worksheets}


@pytest.mark.parametrize("key", dm.CURVES)
def test_every_cell_is_version_3s(mix, version_3, key):
    test = saved(mix)
    report = builders.of_dm(*mix, test["id"], key, TYPED)
    audit.attach(*mix, report, "Sam", datetime.now().astimezone())
    data = excel.write(report)
    looks_right(report, data)
    assert openpyxl.load_workbook(io.BytesIO(data))["Summary"]._charts[0].x_axis.number_format.formatCode == "0E+00"
    old, new = cells(version_3(key)), cells(data)
    assert new.pop("Audit") and list(old) == list(new) == ["Summary", "Sample Data", "Chart 2 Data"]
    [bottom] = [at for at, (value, _) in old["Summary"].items() if str(value).startswith("This report was developed")]
    del old["Summary"][bottom]
    added = {at: new["Summary"].pop(at)[0] for at in new["Summary"].keys() - old["Summary"].keys()}
    assert old == new and len(old["Summary"]) > 100
    assert {at[0] for at in added} == {"A"} and any(value.startswith("Reference temperature: 20C. Test temperature used for shifting: target.") for value in added.values())

    lines = list(csv.reader(io.StringIO(table.write(report).decode("utf-8-sig"))))
    sheet = new["Summary"]
    assert lines[0] == [sheet[f"{c}6"][0] for c in "ABCDEFG"] and len(lines) == 1 + sum(re.fullmatch(r"A\d+", at) is not None and str(value).isdigit() for at, (value, _) in sheet.items())


def test_the_specimens_and_the_warnings_are_named(mix, put):
    ids = [put("AMPT", str(n), 6.0 + n / 10, tab="170") for n in (1, 2, 3)]
    test = saved(mix, ids, ["ea"])
    samples.change(*mix, ids[0], "Sam", {"number": "9"})
    report = builders.of_dm(*mix, test["id"], "ea", TYPED)
    assert "Specimens: AMPT · 1, 170 mm; AMPT · 2, 170 mm; AMPT · 3, 170 mm." in report.notes
    assert test["warnings"] and all(w in report.notes for w in test["warnings"]) and any("AMPT · 1 (170 mm, cut) is now AMPT · 9" in n for n in report.notes)


def test_what_is_refused(mix, monkeypatch):
    test = saved(mix, curves=["ea"])
    for key, message in (("vts", "has not been fitted yet"), ("no", "Choose one of the master curves")):
        with pytest.raises(LibraryError, match=message):
            builders.of_dm(*mix, test["id"], key, TYPED)
    real = dm.equations.emax_hirsch
    monkeypatch.setattr(dm.equations, "emax_hirsch", lambda gmm, *a: real(gmm * 1.0001, *a))
    with pytest.raises(LibraryError, match="gives different numbers than the saved ones, so no report was made"):
        builders.of_dm(*mix, test["id"], "ea", TYPED)


def test_the_pdf_has_the_same_numbers(mix, read_pdf):
    """The table is on a page of its own, and the two charts are beside each other, as in version 2."""
    from test_pdf import compare
    report = builders.of_dm(*mix, saved(mix, curves=["ea"])["id"], "ea", TYPED)
    first, second = compare(report, read_pdf)
    assert "EA Shifting Master Curve" in [w for *_, w in first] and "Phase angle" in [w for *_, w in first]
    assert "Specimen ID" in [w for *_, w in second] and "Specimen ID" not in [w for *_, w in first]
