"""Which averages of several mixes may stand next to each other, and what is said about them, worked out by hand (SPEC S-5 and 5.4d, plan task 54)."""
import pytest

from raatpack4.added import mix_compare


def group(mix, tested="25 °C", why_not=""):
    return {"mix": mix, "tested": tested, "why_not": why_not}


def member(name, air_voids=7.0, tails=()):
    return {"name": name, "air_voids": air_voids, "tails": set(tails)}


def test_only_groups_that_were_tested_in_the_same_way_stand_together():
    a, b, c, d, e = group("A"), group("A", "15 °C"), group("B", "15 °C"), group("B", "44 °C"), group("C", "15 °C")
    assert mix_compare.together([a, b, c, d, e]) == ([[b, c, e]], [a, d])


def test_a_group_that_cannot_be_compared_never_stands_with_another():
    a, b, c = group("A", why_not="The test temperature was not entered."), group("B", why_not="The test temperature was not entered."), group("C")
    assert mix_compare.together([a, b, c]) == ([], [a, b, c])
    assert mix_compare.together([]) == ([], [])


@pytest.mark.parametrize("voids, said", [
    ((6.5, 7.0), False),                    # exactly 0.5 apart
    ((6.4, 7.0), True),                     # 0.6 apart
    ((7.1, 6.8, 7.4), True),                # each is within 0.5 of the next one, but 6.8 and 7.4 are 0.6 apart
    ((3.9, 4.4), False)])                   # exactly 0.5 again, although a computer makes 4.4 - 3.9 a little more than that
def test_air_voids_that_differ_are_pointed_out_above_the_limit(voids, said):
    found = mix_compare.notes([member(f"Mix {i}", v) for i, v in enumerate(voids, 1)], 0.5)
    assert bool(found) is said


def test_the_note_names_the_lowest_and_the_highest():
    assert mix_compare.notes([member("Mix A", 7.1), member("Mix B", 6.475), member("Mix C", 7.5)], 0.5) == [
        "The average air voids go from 6.48% for Mix B to 7.5% for Mix C, which is more than 0.5 percentage points apart. Part of a difference between these mixes can come from that."]
    assert mix_compare.notes([member("Mix A", 7.1), member("Mix B", 6.475), member("Mix C", 7.5)], 1.1) == []


def test_mixes_without_air_voids_are_named_and_the_others_still_looked_at():
    found = mix_compare.notes([member("Mix A", None), member("Mix B", 5.0), member("Mix C", 7.0)], 0.5)
    assert found[0] == "There are no air voids for Mix A, so the program cannot tell whether the mixes had the same."
    assert found[1].startswith("The average air voids go from 5% for Mix B to 7% for Mix C")
    assert len(mix_compare.notes([member("Mix A", None), member("Mix B", None)], 0.5)) == 1


def test_a_tail_that_is_counted_in_only_one_mix_is_pointed_out():
    tail = "The fitted tail is not counted in the same way for these mixes, so their fracture energies do not cover the same part of the test."
    assert mix_compare.notes([member("A", tails=[True]), member("B", tails=[False])], 0.5) == [tail]
    assert mix_compare.notes([member("A", tails=[True, False]), member("B", tails=[True])], 0.5) == [tail]
    assert mix_compare.notes([member("A", tails=[True]), member("B", tails=[True])], 0.5) == mix_compare.notes([member("A"), member("B")], 0.5) == []
