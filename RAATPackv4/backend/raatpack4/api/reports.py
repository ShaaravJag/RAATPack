"""Requests about reports: one for a test, one for a master curve, and one for a whole mix, each with its ID and audit pages (SPEC A-5, A-7)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..library import examples, exports
from .mixes import library, who

router = APIRouter()


class Typed(BaseModel):
    """What is typed in for a report and is not kept with a result."""
    date: str = Field("", max_length=100)
    technician: str = Field("", max_length=100)


class TestReport(Typed):
    test: str
    runs: List[str]
    format: Literal["xlsx", "pdf", "csv", "png"]
    criteria: Optional[float] = Field(None, allow_inf_nan=False)


class CurveReport(Typed):
    test: str                                   # which Dynamic Modulus test of the mix
    curve: str
    format: Literal["xlsx", "pdf", "csv", "png"]


class MixReport(Typed):
    format: Literal["xlsx", "pdf"]


# The report code is only loaded when a report is made, because the drawing library makes the program start more slowly.

def _saved(request: Request, mix_id: str, report, name: str, kind: str, write):
    from ..reports import audit
    report.example = examples.of(library(request), mix_id)
    here, found = request.app.state.data_folder, audit.attach(library(request), mix_id, report, who(request), datetime.now().astimezone())
    return exports.about(here, exports.save(here, name, found.id, kind, write(report)), found.id)


def _of_one(request: Request, mix_id: str, report, kind: str):
    from ..reports import excel, pdf, table
    from ..reports.spec import file_part
    write = {"xlsx": excel.write, "pdf": pdf.write, "csv": table.write, "png": lambda r: pdf.picture(r.charts, r.example)}[kind]
    return _saved(request, mix_id, report, f"{file_part(report.name, 'Report')}_{file_part(report.project['project'], 'report')}", kind, write)


@router.post("/mixes/{mix_id}/reports/test")
def test_report(request: Request, mix_id: str, body: TestReport):
    from ..reports import builders
    return _of_one(request, mix_id, builders.of_test(library(request), mix_id, body.test, body.runs, body.model_dump()), body.format)


@router.post("/mixes/{mix_id}/reports/dynamic-modulus")
def curve_report(request: Request, mix_id: str, body: CurveReport):
    from ..reports import builders
    return _of_one(request, mix_id, builders.of_dm(library(request), mix_id, body.test, body.curve, body.model_dump()), body.format)


@router.post("/mixes/{mix_id}/reports/mix")
def mix_report(request: Request, mix_id: str, body: MixReport):
    from ..reports import mix_report as whole
    from ..reports.spec import file_part
    report = whole.of_mix(library(request), mix_id, body.model_dump())
    return _saved(request, mix_id, report, f"Mix_{file_part(library(request).mix(mix_id)['name'], 'report')}", body.format, whole.excel_file if body.format == "xlsx" else whole.pdf_file)


@router.get("/reports/{name}")
def download(request: Request, name: str):
    path = exports.find(request.app.state.data_folder, name)
    return FileResponse(path, filename=path.name, media_type=exports.KINDS[path.suffix[1:]])


@router.post("/reports/{name}/open")
def open_report(request: Request, name: str):
    exports.show(exports.find(request.app.state.data_folder, name))
    return {"ok": True}


@router.post("/reports-folder/open")
def open_folder(request: Request):
    here = exports.folder(request.app.state.data_folder)
    here.mkdir(parents=True, exist_ok=True)
    exports.show(here)
    return {"ok": True}
