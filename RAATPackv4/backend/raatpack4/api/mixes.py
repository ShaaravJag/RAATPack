"""Requests about mixes, and about who is using the program."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from ..library import examples, exports, mixfile, person
from ..library import recheck as check
from ..library.store import Library

router = APIRouter()


def library(request: Request) -> Library:
    return request.app.state.library


def who(request: Request) -> str:
    return person.read(request.app.state.data_folder)


class Name(BaseModel):
    name: str


class MixDetails(BaseModel):
    """Only the details that are sent are changed."""
    name: Optional[str] = None
    project: Optional[str] = None
    client: Optional[str] = None
    mix_type: Optional[str] = None
    binder: Optional[str] = None
    gmm: Optional[float] = None
    notes: Optional[str] = None


@router.get("/person")
def get_person(request: Request):
    return {"name": who(request)}


@router.put("/person")
def put_person(request: Request, body: Name):
    return {"name": person.write(request.app.state.data_folder, body.name)}


def marked(request: Request, mix: Dict[str, Any]) -> Dict[str, Any]:
    """A mix, with what to say about the example data in it."""
    return {**mix, "example": examples.of(library(request), mix["id"])}


@router.post("/mixes")
def create_mix(request: Request, body: MixDetails):
    return marked(request, library(request).create_mix(who(request), body.model_dump(exclude_unset=True)))


@router.get("/examples")
def list_examples(request: Request):
    return examples.listed(library(request))


@router.post("/examples")
def add_examples(request: Request):
    return examples.add(library(request), who(request))


@router.post("/practice-files")
def practice_files(request: Request):
    return {"folder": str(examples.practice_files(request.app.state.data_folder))}


@router.post("/practice-files/open")
def open_practice_files(request: Request):
    exports.show(examples.practice_files(request.app.state.data_folder))
    return {"ok": True}


@router.get("/mixes/{mix_id}")
def get_mix(request: Request, mix_id: str):
    return marked(request, library(request).mix(mix_id))


@router.patch("/mixes/{mix_id}")
def change_mix(request: Request, mix_id: str, body: MixDetails):
    return marked(request, library(request).change_mix(mix_id, who(request), body.model_dump(exclude_unset=True)))


@router.post("/mixes/{mix_id}/file")
def save_as_one_file(request: Request, mix_id: str):
    """The mix with its machine files as one file, in the folder with the reports."""
    from ..reports.spec import file_part
    here, name = request.app.state.data_folder, library(request).mix(mix_id)["name"]
    data = mixfile.pack(library(request), mix_id, who(request))
    saved = exports.save(here, file_part(name, "Mix"), f"{datetime.now():%Y%m%d-%H%M%S}", mixfile.ENDING, data)
    return {"name": saved, "folder": str(exports.folder(here))}


@router.get("/mixes/{mix_id}/recheck")
def recheck(request: Request, mix_id: str):
    return check.recheck(library(request), mix_id)


@router.post("/mixes/open")
def open_a_file(request: Request, file: UploadFile = File(), second_copy: bool = Form(False)):
    return mixfile.unpack(library(request), who(request), file.filename or "", file.file.read(), second_copy)
