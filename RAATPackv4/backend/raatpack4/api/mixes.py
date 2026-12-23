"""Requests about mixes, and about who is using the program."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..library import person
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


@router.get("/mixes")
def list_mixes(request: Request):
    return library(request).mixes()


@router.post("/mixes")
def create_mix(request: Request, body: MixDetails):
    return library(request).create_mix(who(request), body.model_dump(exclude_unset=True))


@router.get("/mixes/{mix_id}")
def get_mix(request: Request, mix_id: str):
    return library(request).mix(mix_id)


@router.patch("/mixes/{mix_id}")
def change_mix(request: Request, mix_id: str, body: MixDetails):
    return library(request).change_mix(mix_id, who(request), body.model_dump(exclude_unset=True))
