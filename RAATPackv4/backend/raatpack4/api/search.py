"""The list of mixes, and finding a mix or a sample in all of them."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..library import search
from .mixes import library

router = APIRouter()


@router.get("/mixes")
def list_mixes(request: Request):
    return search.mixes(library(request))


@router.get("/search")
def find(request: Request, text: str = ""):
    return search.search(library(request), text)
