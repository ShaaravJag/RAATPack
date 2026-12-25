"""Requests about the side by side screen."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..library import compare, exclusions
from .mixes import library, who

router = APIRouter()


class Result(BaseModel):
    """One result: a file, and its wheel in a wheel test."""
    run: str
    wheel: str = ""


class LeftOut(Result):
    reason: str = ""


@router.get("/mixes/{mix_id}/side-by-side")
def side_by_side(request: Request, mix_id: str):
    return compare.side_by_side(library(request), mix_id)


@router.post("/mixes/{mix_id}/side-by-side/leave-out")
def leave_out(request: Request, mix_id: str, body: LeftOut):
    exclusions.leave_out(library(request), mix_id, body.run, body.wheel, who(request), body.reason)
    return compare.side_by_side(library(request), mix_id)


@router.post("/mixes/{mix_id}/side-by-side/put-back")
def put_back(request: Request, mix_id: str, body: Result):
    exclusions.put_back(library(request), mix_id, body.run, body.wheel, who(request))
    return compare.side_by_side(library(request), mix_id)
