"""New in version 4: checks a pasted air void against the weights beside it (SPEC P-7).

The pasted values are the ones that are kept and used. This only points out a mismatch.

    Bulk specific gravity   Gmb = k * A / (B - C)            AASHTO T 166
    Air voids (%)           Va  = 100 * (1 - Gmb / Gmm)      AASHTO T 269

A is the dry weight, B the surface-dry weight, C the weight in water, k the correction for water
temperature and Gmm the maximum specific gravity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional

# Excel pastes numbers as they are shown, not with their hidden decimals, so small differences are expected.
ALLOWANCE_PCT = 0.1


class SampleDataError(ValueError):
    """The weights cannot be right. The message says why."""


def bulk_specific_gravity(dry_g: float, surface_dry_g: float, in_water_g: float, k: float) -> float:
    """Gmb = k * A / (B - C). AASHTO T 166; k corrects for water temperature."""
    if dry_g <= 0 or in_water_g <= 0 or k <= 0:
        raise SampleDataError("The weights and the k factor must be more than zero.")
    displaced_g = surface_dry_g - in_water_g
    if displaced_g <= 0:
        raise SampleDataError("The surface-dry weight must be larger than the weight in water.")
    return k * dry_g / displaced_g


def air_voids_pct(gmb: float, gmm: float) -> float:
    """Va = 100 * (1 - Gmb / Gmm). AASHTO T 269."""
    if gmm <= 0:
        raise SampleDataError("The maximum specific gravity must be more than zero.")
    return 100 * (1 - gmb / gmm)


def as_excel_shows(value: float, decimals: int) -> float:
    """Rounded the way Excel displays a number: 15 significant digits, then halves away from zero."""
    return float(Decimal(f"{value:.15g}").quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP))


@dataclass
class Check:
    gmb: Optional[float] = None                 # from the weights
    air_voids_pct: Optional[float] = None       # from the weights
    impossible: str = ""                        # the weights cannot be right
    notes: List[str] = field(default_factory=list)


def check(dry_g: Optional[float], in_water_g: Optional[float], surface_dry_g: Optional[float], k: Optional[float],
          gmb: Optional[float], gmm: Optional[float], pasted_air_voids_pct: Optional[float],
          allowance_pct: float = ALLOWANCE_PCT) -> Check:
    """Recalculate from the weights and compare. A blank is never filled in or assumed."""
    out = Check()
    if None in (dry_g, in_water_g, surface_dry_g, k):
        return out
    try:
        out.gmb = bulk_specific_gravity(dry_g, surface_dry_g, in_water_g, k)
        if gmm is not None:
            out.air_voids_pct = air_voids_pct(out.gmb, gmm)
    except SampleDataError as error:
        return Check(impossible=str(error))

    if surface_dry_g < dry_g:
        out.notes.append("The surface-dry weight is smaller than the dry weight.")
    # Both comparisons use the same allowance: the specific gravity is turned into air void points first.
    if gmb is not None and gmm is not None and _apart(100 * gmb / gmm, 100 * out.gmb / gmm, allowance_pct):
        out.notes.append(f"The specific gravity is {gmb:g} in the table, but the weights give {out.gmb:.4f}.")
    if out.air_voids_pct is not None:
        if pasted_air_voids_pct is None:
            out.notes.append(f"Air Voids is blank. The weights give {out.air_voids_pct:.2f}%, which has not been filled in.")
        elif _apart(pasted_air_voids_pct, out.air_voids_pct, allowance_pct):
            out.notes.append(f"Air voids are {pasted_air_voids_pct:g}% in the table, but the weights give {out.air_voids_pct:.2f}%.")
    return out


def _apart(a: float, b: float, allowance: float) -> bool:
    return round(abs(a - b), 9) > allowance     # so that a difference of exactly 0.1 is not flagged
