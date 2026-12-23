"""A cut sample is matched to the compacted one it came from by number and ageing, and only linked when a person confirms."""
import pytest

from raatpack4.library.errors import LibraryError, NotFound
from raatpack4.library.samples import add, change, link, remove, samples, save_paste
from raatpack4.library.store import Library

WHOLE = {"115", "LTOA 115", "170", "Beam", "LTOA Beam", "IDEAL-CT"}


@pytest.fixture
def mix(tmp_path):
    library = Library(tmp_path)
    return library, library.create_mix("A", {"name": "One"})["id"]


def put(mix, *names, tab="115"):
    text = "\n".join("\t".join([*name.split(" · "), *[""] * 8]) for name in names)
    return save_paste(*mix, "A", text, {n.split(" · ")[0]: "compacted" if n.split(" · ")[0] in WHOLE else "cut" for n in names}, tab=tab)


def by_name(mix):
    return {s["label"]: s for s in samples(*mix)}


def shown(mix, field):
    """cut sample -> compacted sample, by name."""
    found = samples(*mix)
    names = {s["id"]: s["label"] for s in found}
    return {s["label"]: names[s[field]] for s in found if s[field]}


def suggested(mix):
    return shown(mix, "cut_from_suggested")


def linked(mix):
    return shown(mix, "cut_from")


def confirm(mix, pairs, person="B"):
    names = by_name(mix)
    return link(*mix, person, {names[c]["id"]: names[w]["id"] for c, w in pairs.items()})


def test_the_number_and_the_ageing_decide(mix):
    put(mix, "115 · 14", "LTOA 115 · 14", "115 · 12", "LTOA SCB/DCT · 14", "DCT LTOA · 14", "SCB/DCT · 14", "OVERLAY · 12", "DCT LTOA · 12", "Hamburg · 9")
    assert suggested(mix) == {"LTOA SCB/DCT · 14": "LTOA 115 · 14", "DCT LTOA · 14": "LTOA 115 · 14", "SCB/DCT · 14": "115 · 14", "OVERLAY · 12": "115 · 12"}
    assert linked(mix) == {}                                        # nothing is linked until it is confirmed


@pytest.mark.parametrize("names,expected", [
    (["LTOA 115 · 1", "SCB/DCT · 1"], {}), (["115 · 1", "LTOA SCB/DCT · 1"], {}),       # never across ageing
    (["115 · 12a", "SCB/DCT · 12 A"], {"SCB/DCT · 12 A": "115 · 12a"}), (["115 · 12", "SCB/DCT · 12A"], {}), (["115 · 1", "SCB/DCT · 01"], {}),
    (["115 · 1", "IDEAL-CT · 1", "SCB/DCT · 1"], {"SCB/DCT · 1": "115 · 1"}),           # an IDEAL-CT sample is broken whole
    (["IDEAL-CT · 1", "SCB/DCT · 1"], {}), (["115 · 1", "170 · 1", "SCB/DCT · 1"], {}),     # two could fit, so none is suggested
    (["Beam · 3", "LTOA Beam · 3", "Beam Fatigue · 3"], {"Beam Fatigue · 3": "Beam · 3"})])
def test_what_is_suggested(mix, names, expected):
    put(mix, *names)
    assert suggested(mix) == expected


def test_a_match_is_only_looked_for_in_the_same_tab(mix):
    put(mix, "115 · 1", tab="115")
    put(mix, "SCB/DCT · 1", tab="170")
    assert suggested(mix) == {}


def test_confirming_links_them_and_records_who_did_it(mix):
    put(mix, "115 · 1", "SCB/DCT · 1", "OVERLAY · 1")
    confirm(mix, suggested(mix))
    assert linked(mix) == {"SCB/DCT · 1": "115 · 1", "OVERLAY · 1": "115 · 1"} and suggested(mix) == {}       # one sample, two cut from it
    assert [(h["person"], h["action"], h["sample_id"], h["old"], h["new"]) for h in mix[0].history(mix[1])[-2:]] == [
        ("B", "Linked a cut sample", by_name(mix)[n]["id"], None, "115 · 1") for n in ("SCB/DCT · 1", "OVERLAY · 1")]
    assert all(s["edits"] == [] for s in samples(*mix))             # no pasted value was corrected
    lines = len(mix[0].history(mix[1]))
    confirm(mix, linked(mix))
    assert len(mix[0].history(mix[1])) == lines                     # confirming again changes nothing


def test_the_engineer_can_choose_another_or_none(mix):
    put(mix, "115 · 1", "115 · 2", "SCB/DCT · 1", "OVERLAY · 1")
    names = by_name(mix)
    change(*mix, names["SCB/DCT · 1"]["id"], "B", {"cut_from": names["115 · 2"]["id"]})
    change(*mix, names["OVERLAY · 1"]["id"], "B", {"cut_from": None})
    assert linked(mix) == {"SCB/DCT · 1": "115 · 2"} and suggested(mix) == {}       # "none" is an answer, so it is not asked again
    change(*mix, names["SCB/DCT · 1"]["id"], "B", {"cut_from": None})
    assert linked(mix) == {} and suggested(mix) == {}
    last = mix[0].history(mix[1])[-1]
    assert (last["old"], last["new"]) == ("115 · 2", None)


def test_other_edits_leave_a_link_and_a_suggestion_alone(mix):
    put(mix, "115 · 1", "SCB/DCT · 1", "OVERLAY · 1")
    confirm(mix, {"SCB/DCT · 1": "115 · 1"})
    names = by_name(mix)
    change(*mix, names["SCB/DCT · 1"]["id"], "B", {"gmm": 2.5, "number": "7"})
    change(*mix, names["115 · 1"]["id"], "B", {"type": "115 mm"})
    assert linked(mix) == {"SCB/DCT · 7": "115 mm · 1"} and suggested(mix) == {"OVERLAY · 1": "115 mm · 1"}


@pytest.mark.parametrize("who,values", [("115 · 1", {"tab": "170"}), ("115 · 1", {"kind": "cut"}), ("SCB/DCT · 1", {"tab": "170"}), ("SCB/DCT · 1", {"kind": "compacted"})])
def test_a_link_that_no_longer_makes_sense_is_dropped_and_recorded(mix, who, values):
    put(mix, "115 · 1", "SCB/DCT · 1")
    confirm(mix, suggested(mix))
    change(*mix, by_name(mix)[who]["id"], "C", values)
    assert linked(mix) == {}
    last = mix[0].history(mix[1])[-1]
    assert (last["person"], last["action"], last["sample_id"], last["old"]) == ("C", "A cut sample lost its link", by_name(mix)["SCB/DCT · 1"]["id"], "115 · 1")


def test_after_both_are_moved_the_match_is_suggested_again(mix):
    put(mix, "115 · 1", "SCB/DCT · 1")
    confirm(mix, suggested(mix))
    for name in ("115 · 1", "SCB/DCT · 1"):
        change(*mix, by_name(mix)[name]["id"], "B", {"tab": "170"})
    assert suggested(mix) == {"SCB/DCT · 1": "115 · 1"}


def test_removing_a_compacted_sample_unlinks_what_was_cut_from_it(mix):
    put(mix, "115 · 1", "SCB/DCT · 1")
    confirm(mix, suggested(mix))
    cut = by_name(mix)["SCB/DCT · 1"]["id"]
    remove(*mix, [by_name(mix)["115 · 1"]["id"]], "C")
    assert [(s["label"], s["cut_from"]) for s in samples(*mix)] == [("SCB/DCT · 1", None)]
    assert ("A cut sample lost its link", cut, "115 · 1") in [(h["action"], h["sample_id"], h["old"]) for h in mix[0].history(mix[1])]
    add(*mix, "C", {"tab": "115", "kind": "compacted", "type": "115", "number": "1"})
    assert suggested(mix) == {"SCB/DCT · 1": "115 · 1"}              # put back, so it is offered again


@pytest.mark.parametrize("cut,compacted,says", [
    ("SCB/DCT · 1", "OVERLAY · 1", "only be linked to a compacted sample in its own tab"), ("SCB/DCT · 1", "SCB/DCT · 1", "only be linked to a compacted"),
    ("SCB/DCT · 1", "170 · 1", "in its own tab"), ("115 · 1", "115 · 2", "115 · 1 is not a cut sample")])
def test_a_link_that_cannot_be_right_links_nothing(mix, cut, compacted, says):
    put(mix, "115 · 1", "115 · 2", "SCB/DCT · 1", "OVERLAY · 1")
    put(mix, "170 · 1", tab="170")
    lines = len(mix[0].history(mix[1]))
    with pytest.raises(LibraryError, match=says):
        link(*mix, "B", {by_name(mix)["OVERLAY · 1"]["id"]: by_name(mix)["115 · 1"]["id"], by_name(mix)[cut]["id"]: by_name(mix)[compacted]["id"]})
    assert linked(mix) == {} and len(mix[0].history(mix[1])) == lines


def test_a_sample_of_another_mix_cannot_be_linked(mix):
    put(mix, "115 · 1", "SCB/DCT · 1")
    other = (mix[0], mix[0].create_mix("A", {"name": "Two"})["id"])
    put(other, "115 · 1")
    with pytest.raises(NotFound):
        link(*mix, "B", {by_name(mix)["SCB/DCT · 1"]["id"]: by_name(other)["115 · 1"]["id"]})
