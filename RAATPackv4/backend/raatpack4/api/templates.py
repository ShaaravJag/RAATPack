"""Requests about file templates."""
from __future__ import annotations

import json
from typing import Dict, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel

from ..library import examples, templates
from ..library.errors import LibraryError

router = APIRouter()


class Values(BaseModel):
    id: Optional[str] = None
    name: str
    kind: str
    columns: Dict[str, Optional[float]]
    data_start: Optional[float] = None
    data_end: Optional[float] = None
    delimiter: str = ","
    sheet: Optional[float] = 1
    transforms: Dict[str, Dict[str, int]] = {}
    units: Dict[str, str] = {}


def _listed(request: Request):
    return {"kinds": {k: {key: v[key] for key in ("name", "tests", "columns", "corrections", "units")} for k, v in templates.KINDS.items()},
            "templates": [t.to_dict() for t in request.app.state.templates.list()]}


@router.get("/templates")
def list_templates(request: Request):
    return _listed(request)


@router.post("/templates")
def save(request: Request, body: Values):
    templates.save(request.app.state.templates, body.model_dump())
    return _listed(request)


@router.post("/templates/preview")
def preview(template: str = Form(), file: UploadFile = File()):
    try:
        values = Values(**json.loads(template)).model_dump()
    except (ValueError, TypeError):
        raise LibraryError("The template could not be read.") from None
    data = file.file.read()
    return {**templates.try_on(values, file.filename or "", data), "example": examples.is_file(data)}


@router.post("/templates/import")
def bring_in(request: Request, file: UploadFile = File()):
    added = templates.bring_in(request.app.state.templates, file.filename or "", file.file.read())
    return {**_listed(request), "added": added.id}


@router.post("/templates/{template_id}/remove")
def remove(request: Request, template_id: str):
    templates.remove(request.app.state.templates, template_id)
    return _listed(request)


@router.get("/templates/{template_id}/file")
def workbook(request: Request, template_id: str):
    name, data = templates.workbook(request.app.state.templates, template_id)
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename*=utf-8''{quote(name)}"})
