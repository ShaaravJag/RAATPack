"""Requests about the settings."""
from __future__ import annotations

from typing import Dict, Optional

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..library import settings
from ..library.errors import NotFound

router = APIRouter()


class Changes(BaseModel):
    """Only what is sent is changed. A blank value for a test takes its own one away."""
    institution: Optional[str] = None
    export_format: Optional[str] = None
    theme: Optional[str] = None
    cov_pct: Optional[float] = None
    cov_by_test: Optional[Dict[str, Optional[float]]] = None
    air_voids_apart_pct: Optional[float] = None
    weights_allowance_pct: Optional[float] = None
    usual: Optional[Dict[str, Dict[str, Optional[float]]]] = None


def _shown(request: Request):
    folder = request.app.state.data_folder
    return {**settings.read(folder), "has_logo": settings.logo(folder) is not None, "data_folder": str(folder)}


@router.get("/settings")
def get_settings(request: Request):
    return _shown(request)


@router.patch("/settings")
def change(request: Request, body: Changes):
    settings.change(request.app.state.data_folder, {k: getattr(body, k) for k in body.model_fields_set if getattr(body, k) is not None})
    return _shown(request)


@router.get("/settings/logo")
def get_logo(request: Request):
    found = settings.logo(request.app.state.data_folder)
    if found is None:
        raise NotFound("There is no logo.")
    return FileResponse(found[0], media_type=found[1], headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/settings/logo")
def set_logo(request: Request, file: UploadFile = File()):
    settings.set_logo(request.app.state.data_folder, file.file.read())
    return _shown(request)


@router.delete("/settings/logo")
def remove_logo(request: Request):
    settings.set_logo(request.app.state.data_folder, None)
    return _shown(request)
