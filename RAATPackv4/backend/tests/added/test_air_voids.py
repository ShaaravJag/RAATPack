"""The weight check, against examples worked by hand.

Example 1, k = 1:       A = 4500.0 g, B = 4550.0 g, C = 2550.0 g, Gmm = 2.500
                        B - C = 2000.0    Gmb = 1 x 4500 / 2000 = 2.250
                        Va = 100 x (1 - 2.250 / 2.500) = 100 x (1 - 0.900) = 10.0 %

Example 2, k = 0.998:   same weights      Gmb = 0.998 x 4500 / 2000 = 4491 / 2000 = 2.2455
                        Va = 100 x (1 - 2.2455 / 2.500) = 100 x (1 - 0.8982) = 10.18 %

Leaving k out of example 2 would give 10.0 %, which is 0.18 points away and is flagged.
"""
import pytest

from raatpack4.added.air_voids import SampleDataError, air_voids_pct, bulk_specific_gravity, check

WEIGHTS = dict(dry_g=4500.0, in_water_g=2550.0, surface_dry_g=4550.0, gmm=2.5)


def test_example_1_without_a_correction():
    gmb = bulk_specific_gravity(4500.0, 4550.0, 2550.0, 1)
    assert gmb == 2.25
    assert air_voids_pct(gmb, 2.5) == pytest.approx(10.0, abs=1e-12)


def test_example_2_with_a_correction():
    gmb = bulk_specific_gravity(4500.0, 4550.0, 2550.0, 0.998)
    assert gmb == pytest.approx(2.2455, abs=1e-12)
    assert air_voids_pct(gmb, 2.5) == pytest.approx(10.18, abs=1e-12)


def test_matching_values_raise_nothing():
    assert check(**WEIGHTS, k=1, gmb=2.25, pasted_air_voids_pct=10.0).notes == []
    assert check(**WEIGHTS, k=0.998, gmb=2.246, pasted_air_voids_pct=10.2).notes == []


def test_a_forgotten_k_is_noticed():
    found = check(**WEIGHTS, k=0.998, gmb=2.25, pasted_air_voids_pct=10.0)
    assert found.notes == ["The specific gravity is 2.25 in the table, but the weights give 2.2455.",
                           "Air voids are 10% in the table, but the weights give 10.18%."]


@pytest.mark.parametrize("pasted,flagged", [(10.0, False), (10.1, False), (9.9, False), (10.11, True), (9.89, True)])
def test_the_allowance_is_a_tenth_of_a_point(pasted, flagged):
    assert bool(check(**WEIGHTS, k=1, gmb=2.25, pasted_air_voids_pct=pasted).notes) is flagged


def test_the_allowance_can_be_changed():
    assert check(**WEIGHTS, k=1, gmb=2.25, pasted_air_voids_pct=10.4, allowance_pct=0.5).notes == []


@pytest.mark.parametrize("change,says", [
    (dict(surface_dry_g=2550.0), "larger than the weight in water"),
    (dict(surface_dry_g=2000.0), "larger than the weight in water"),
    (dict(dry_g=0.0), "more than zero"), (dict(in_water_g=-1.0), "more than zero"),
    (dict(k=0.0), "more than zero"), (dict(gmm=0.0), "maximum specific gravity must be more than zero"),
])
def test_impossible_weights_say_why(change, says):
    found = check(**{**WEIGHTS, "k": 1, "gmb": 2.25, "pasted_air_voids_pct": 10.0, **change})
    assert says in found.impossible and found.gmb is None and found.air_voids_pct is None


def test_weights_that_cannot_be_right_never_give_a_number():
    with pytest.raises(SampleDataError):
        bulk_specific_gravity(4500.0, 2550.0, 2550.0, 1)


@pytest.mark.parametrize("blank", ["dry_g", "in_water_g", "surface_dry_g", "k"])
def test_a_blank_is_not_assumed(blank):
    found = check(**{**WEIGHTS, "k": 1, "gmb": 2.25, "pasted_air_voids_pct": 3.0, blank: None})
    assert found.gmb is None and found.air_voids_pct is None and found.notes == []


def test_blank_air_voids_are_pointed_out_but_not_filled_in():
    assert check(**WEIGHTS, k=1, gmb=2.25, pasted_air_voids_pct=None).notes == [
        "Air Voids is blank. The weights give 10.00%, which has not been filled in."]


def test_surface_dry_below_dry_is_pointed_out():
    found = check(dry_g=4500.0, in_water_g=2500.0, surface_dry_g=4499.0, k=1, gmb=None, gmm=None, pasted_air_voids_pct=None)
    assert found.notes == ["The surface-dry weight is smaller than the dry weight."]
