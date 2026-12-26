"""Requests about Dynamic Modulus tests: their inputs, files and master curves."""
from __future__ import annotations

from typing import Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile
from pydantic import BaseModel

from ..library import dm
from .mixes import library, who

router = APIRouter(prefix="/mixes/{mix_id}/dynamic-modulus")
Numbers = Dict[str, Optional[float]]


class Binder(BaseModel):
    method: str
    grade: Optional[str] = None
    rows: List[List[Optional[float]]] = []
    A: Optional[float] = None
    VTS: Optional[float] = None


class Place(BaseModel):
    """Which specimen a file is for (0 leaves it out), and its target temperature."""
    sha256: str
    specimen: Optional[int] = None
    temp_c: Optional[float] = None


class Changes(BaseModel):
    """Only what is sent is changed."""
    samples: Optional[List[Optional[str]]] = None
    volumetrics: Optional[Numbers] = None
    binder: Optional[Binder] = None
    files: Optional[List[Place]] = None
    remove_files: Optional[List[str]] = None
    gradation: Optional[Numbers] = None
    hirsch: None = None                     # sent as null, it takes the binder G* file out
    rad_per_s: Optional[bool] = None
    curves: Optional[List[str]] = None
    ref_temp_c: Optional[float] = None
    temp_source: Optional[str] = None

    def given(self):
        return {k: v for k, v in self.model_dump(exclude_unset=True).items() if v is not None or k == "hirsch"}


def _existing(test_id: str) -> Optional[str]:
    """The first thing saved for the address "new" starts a test."""
    return None if test_id == "new" else test_id


@router.get("")
def tests(request: Request, mix_id: str):
    return dm.tests(library(request), mix_id)


@router.get("/known")
def known(request: Request, mix_id: str, sample: List[str] = Query([]), test: Optional[str] = None):
    return dm.known(library(request), mix_id, sample, test)


@router.get("/{test_id}")
def show(request: Request, mix_id: str, test_id: str):
    return dm.show(library(request), mix_id, test_id)


@router.patch("/{test_id}")
def change(request: Request, mix_id: str, test_id: str, body: Changes):
    return dm.change(library(request), mix_id, _existing(test_id), who(request), body.given())


@router.post("/{test_id}/files")
def add_files(request: Request, mix_id: str, test_id: str, files: List[UploadFile] = File()):
    return dm.add_files(library(request), mix_id, _existing(test_id), who(request), [(f.filename or "", f.file.read()) for f in files])


@router.post("/{test_id}/hirsch")
def set_hirsch(request: Request, mix_id: str, test_id: str, file: UploadFile = File(), rad_per_s: bool = Form(False)):
    return dm.set_hirsch(library(request), mix_id, _existing(test_id), who(request), file.filename or "", file.file.read(), rad_per_s)


@router.post("/{test_id}/remove")
def remove(request: Request, mix_id: str, test_id: str):
    dm.remove(library(request), mix_id, test_id, who(request))
    return dm.tests(library(request), mix_id)


@router.get("/{test_id}/files/{sha256}")
def original(request: Request, mix_id: str, test_id: str, sha256: str):
    name, data = dm.original(library(request), mix_id, test_id, sha256)
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename*=utf-8''{quote(name)}"})
