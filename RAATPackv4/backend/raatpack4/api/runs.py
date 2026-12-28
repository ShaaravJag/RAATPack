"""Requests about tests: loading machine files, their results, charts and readings."""
from __future__ import annotations

from typing import Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, TypeAdapter, ValidationError

from ..library import catalog, conditions, dm, examples, runs
from ..library.errors import LibraryError
from .mixes import library, who

router = APIRouter()


class Entered(BaseModel):
    """What the engineer gave for one file. A wheel test has "samples", any other test has one "sample"."""
    sample: Optional[str] = None
    samples: List[str] = []
    air_voids_pct: Optional[float] = None
    dimensions: Dict[str, Optional[float]] = {}
    conditions: Dict[str, Optional[float]] = {}


class Correction(BaseModel):
    """Only what is sent is changed."""
    sample: Optional[str] = None
    samples: Optional[List[str]] = None
    air_voids_pct: Optional[float] = None
    dimensions: Optional[Dict[str, Optional[float]]] = None
    conditions: Optional[Dict[str, Optional[float]]] = None
    template: Optional[str] = None
    picks: Optional[Dict[str, Optional[float]]] = None
    trim_x: Optional[float] = None
    tail: Optional[bool] = None


def _template(request: Request, test: str, template: str):
    return catalog.template(test, template, request.app.state.templates)


def _read(files: List[UploadFile]):
    return [(f.filename or "", f.file.read()) for f in files]


@router.get("/tests")
def tests(request: Request):
    templates = request.app.state.templates
    return {"tests": [{**t, "conditions": conditions.about(t["id"])} for t in catalog.tests(templates)], "templates": [t.to_dict() for t in templates.list()], "dynamic_modulus": dm.about()}


@router.get("/mixes/{mix_id}/tests")
def list_runs(request: Request, mix_id: str):
    return runs.runs(library(request), mix_id)


@router.post("/mixes/{mix_id}/tests/preview")
def preview(request: Request, mix_id: str, files: List[UploadFile] = File(), test: str = Form(), template: str = Form("")):
    loaded = _read(files)
    return [{**p, "example": examples.is_file(data)} for p, (_, data) in zip(runs.preview(library(request), mix_id, test, _template(request, test, template), loaded), loaded)]


@router.post("/mixes/{mix_id}/tests")
def load(request: Request, mix_id: str, files: List[UploadFile] = File(), test: str = Form(), template: str = Form(""), entered: str = Form()):
    try:
        rows = TypeAdapter(List[Entered]).validate_json(entered)
    except ValidationError:
        raise LibraryError("The values for these files could not be read. Nothing was saved.") from None
    return runs.load(library(request), mix_id, who(request), test, _template(request, test, template), _read(files), [r.model_dump() for r in rows])


def _correction(request: Request, mix_id: str, run_id: str, body: Correction):
    values = body.model_dump(exclude_unset=True)
    chosen = values.pop("template", None)
    test = next((r["test"] for r in runs.runs(library(request), mix_id) if r["id"] == run_id), "")
    return values, _template(request, test, chosen) if chosen and test else None


@router.patch("/mixes/{mix_id}/tests/{run_id}")
def change(request: Request, mix_id: str, run_id: str, body: Correction):
    return runs.change(library(request), mix_id, run_id, who(request), *_correction(request, mix_id, run_id, body))


@router.post("/mixes/{mix_id}/tests/{run_id}/try")
def try_on(request: Request, mix_id: str, run_id: str, body: Correction):
    return runs.try_on(library(request), mix_id, run_id, *_correction(request, mix_id, run_id, body))


@router.post("/mixes/{mix_id}/tests/{run_id}/remove")
def remove(request: Request, mix_id: str, run_id: str):
    return runs.remove(library(request), mix_id, run_id, who(request))


@router.get("/mixes/{mix_id}/tests/{run_id}/chart")
def chart(request: Request, mix_id: str, run_id: str):
    return runs.chart(library(request), mix_id, run_id)


@router.get("/mixes/{mix_id}/tests/{run_id}/points")
def points(request: Request, mix_id: str, run_id: str):
    return runs.points(library(request), mix_id, run_id)


@router.get("/mixes/{mix_id}/tests/{run_id}/file")
def original(request: Request, mix_id: str, run_id: str):
    name, data = runs.original(library(request), mix_id, run_id)
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename*=utf-8''{quote(name)}"})
