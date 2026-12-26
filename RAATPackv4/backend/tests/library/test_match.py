"""A sample is suggested from the file's name only when exactly one fits. The engineer confirms it."""
import pytest

from raatpack4.library.match import suggest


def sample(name, kind):
    sample_type, number = name.split(" · ")
    return {"id": name, "type": sample_type, "number": number, "kind": kind}


SAMPLES = [sample(n, "compacted") for n in ("115 · 1", "115 · 12", "115 · 14", "LTOA 115 · 14", "IDEAL-CT · 3", "115 · 3", "HT-IDT · 5", "115 · 7A")] + [
    sample(n, "cut") for n in ("BOND · 1", "BOND · 2", "LTOA BOND · 2", "SCB/DCT · 12", "Beam Fatigue · 7", "OVERLAY · 3")]


@pytest.mark.parametrize("file_name,test,expected", [
    ("IDEALCT Demo File 1.xlsx", "ideal_ct", "115 · 1"), ("mix_12.csv", "ideal_ct", "115 · 12"), ("CT-7a.csv", "ideal_ct", "115 · 7A"),
    ("LTOA 14.xlsx", "ideal_ct", "LTOA 115 · 14"), ("sample 14.xlsx", "ideal_ct", "115 · 14"),
    ("CT 3.xlsx", "ideal_ct", "IDEAL-CT · 3"),                          # the sample named after the test comes before a plain 115
    ("CT 3.xlsx", "htidt", "115 · 3"), ("CT 5.xlsx", "ideal_ct", None),  # HT-IDT · 5 was made for another test
    ("bond 2.dat", "bond", "BOND · 2"), ("bond 2 ltoa.dat", "bond", "LTOA BOND · 2"), ("bond 12.csv", "bond", None), ("bond 3.csv", "bond", None),
    ("Beam_#7.csv", "beam", "Beam Fatigue · 7"),
    ("1 and 12.csv", "ideal_ct", None),                                  # two fit, so it does not choose
    ("112.csv", "ideal_ct", None), ("v1.12.csv", "ideal_ct", None), ("12B.csv", "ideal_ct", None), ("D12.csv", "ideal_ct", None), ("no number.csv", "ideal_ct", None)])
def test_what_is_suggested(file_name, test, expected):
    assert suggest(file_name, test, SAMPLES) == expected


def test_the_same_number_in_two_tabs_is_not_guessed():
    assert suggest("CT 1.csv", "ideal_ct", [sample("115 · 1", "compacted"), sample("62 · 1", "compacted")]) is None
