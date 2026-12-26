"""Requests about the samples of a mix."""
from __future__ import annotations

from dataclasses import asdict
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..added import air_voids
from ..library import samples
from ..paste.table import COLUMNS
from .mixes import library, who

router = APIRouter()


class Pasted(BaseModel):
    text: str
    leave_out: List[int] = []
    tab: str


class Confirmed(Pasted):
    kinds: Dict[str, str]


class Weights(BaseModel):
    dry_g: Optional[float] = None
    in_water_g: Optional[float] = None
    surface_dry_g: Optional[float] = None
    k: Optional[float] = None
    gmm: Optional[float] = None


class Values(Weights):
    """Any field of a sample. When one is corrected, only the values that are sent are changed."""
    tab: Optional[str] = None
    kind: Optional[Literal["compacted", "cut"]] = None
    type: Optional[str] = None
    number: Optional[str] = None
    water_temp_c: Optional[float] = None
    gmb: Optional[float] = None
    air_voids_pct: Optional[float] = None
    extra: Optional[Dict[str, str]] = None
    cut_from: Optional[str] = None


@router.get("/mixes/{mix_id}/samples")
def list_samples(request: Request, mix_id: str):
    return _with_types(samples.samples(library(request), mix_id))


@router.post("/mixes/{mix_id}/samples/preview")
def preview(request: Request, mix_id: str, body: Pasted):
    table = samples.preview(library(request), mix_id, body.text, body.leave_out, tab=body.tab)
    return {**asdict(table), "types": samples.suggested_kinds(table),
            "columns": [{"field": name, "heading": heading} for name, heading, _ in COLUMNS]}


@router.post("/mixes/{mix_id}/samples")
def save(request: Request, mix_id: str, body: Confirmed):
    return _with_types(samples.save_paste(library(request), mix_id, who(request), body.text, body.kinds, body.leave_out, tab=body.tab))


@router.post("/mixes/{mix_id}/samples/typed")
def add(request: Request, mix_id: str, body: Values):
    return _with_types(samples.add(library(request), mix_id, who(request), body.model_dump()))


class Chosen(BaseModel):
    samples: List[str]


@router.post("/mixes/{mix_id}/samples/remove")
def remove(request: Request, mix_id: str, body: Chosen):
    return _with_types(samples.remove(library(request), mix_id, body.samples, who(request)))


@router.patch("/mixes/{mix_id}/samples/{sample_id}")
def change(request: Request, mix_id: str, sample_id: str, body: Values):
    return _with_types(samples.change(library(request), mix_id, sample_id, who(request), body.model_dump(exclude_unset=True)))


class Links(BaseModel):
    links: Dict[str, str]           # cut sample -> compacted sample, exactly as they were shown


@router.post("/mixes/{mix_id}/samples/links")
def link(request: Request, mix_id: str, body: Links):
    return _with_types(samples.link(library(request), mix_id, who(request), body.links))


@router.post("/weights")
def from_weights(body: Weights):
    """The specific gravity and air voids the weights give, rounded as the lab's sheet shows them. Nothing is saved."""
    found = air_voids.check(**body.model_dump(), gmb=None, pasted_air_voids_pct=None)
    return {"impossible": found.impossible,
            "gmb": None if found.gmb is None else air_voids.as_excel_shows(found.gmb, 3),
            "air_voids_pct": None if found.air_voids_pct is None else air_voids.as_excel_shows(found.air_voids_pct, 1)}


def _with_types(found):
    return {"samples": found, "types": samples.types(found), "tabs": samples.tabs(found)}
