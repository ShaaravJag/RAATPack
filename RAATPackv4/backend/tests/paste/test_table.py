"""Pasted tables, all made up. The layouts follow the lab's table; the values do not come from it."""
import pytest

from raatpack4.library import labels
from raatpack4.paste.table import read

HEADINGS_2 = ("Sample\tSample\tWt in Air\tWt in Water\tSSD Water\tWater Temp\tCorrection (k)\tSpecific\tSpecific\tAir Voids\n"
              "Type\tID\t(grams)\t(grams)\t(grams)\t(°C)\tFactor\tGravity\tGravity\t(%)\n")
HEADINGS_1 = ("Sample Type\tSample ID\tWt in Air (grams)\tWt in Water (grams)\tSSD Water (grams)\tWater Temp (°C)\t"
              "Correction (k) Factor\tSpecific Gravity\tSpecific Gravity\tAir Voids (%)\n")
HEADINGS_IN_CELLS = ('"Sample\nType"\t"Sample\nID"\t"Wt in Air\n(grams)"\t"Wt in Water\n(grams)"\t"SSD Water\n(grams)"\t'
                     '"Water Temp\n(°C)"\t"Correction (k)\nFactor"\t"Specific\nGravity"\t"Specific\nGravity"\t"Air Voids\n(%)"\n')


def line(sample_type, number, dry=4500.0, k="1.000", gmb=None, voids=None):
    """A row whose specific gravity and air voids follow from its weights: B - C is always 2000 g, Gmm 2.500."""
    real = float(k) * dry / 2000
    return "\t".join([sample_type, str(number), f"{dry:.1f}", "2650.0", "4650.0", "25.0", k,
                      gmb or f"{real:.3f}", "2.500", voids or f"{100 * (1 - real / 2.5):.1f}"])


TEN = "\n".join([line("115", 12), line("", 13, 4510), line("", 14, 4520), line("LTOA 115", 14, 4530), line("", 15, 4540),
                 line("SCB/DCT", 12, 4550), line("", 13, 4560), line("LTOA SCB/DCT", 14, 4570), line("Hamburg", "1A", 4580),
                 line("", "1B", 4590)]) + "\n"


@pytest.mark.parametrize("headings", ["", HEADINGS_1, HEADINGS_2, HEADINGS_IN_CELLS], ids=["none", "one row", "two rows", "in cells"])
def test_ten_samples_with_any_kind_of_headings(headings):
    table = read(headings + TEN)
    assert table.problem == "" and len(table.samples) == 10
    assert [(r.type, r.number) for r in table.samples] == [
        ("115", "12"), ("115", "13"), ("115", "14"), ("LTOA 115", "14"), ("LTOA 115", "15"), ("SCB/DCT", "12"),
        ("SCB/DCT", "13"), ("LTOA SCB/DCT", "14"), ("Hamburg", "1A"), ("Hamburg", "1B")]
    assert [r.type_from_above for r in table.samples] == [False, True, True, False, True, False, True, False, False, True]
    assert table.samples[0].values == dict(dry_g=4500.0, in_water_g=2650.0, surface_dry_g=4650.0, water_temp_c=25.0, k=1.0,
                                           gmb=2.25, gmm=2.5, air_voids_pct=10.0)
    assert not any(r.problems or r.notes for r in table.samples)
    assert {r.left_out for r in table.rows if r.left_out} <= {"Headings"}


@pytest.mark.parametrize("n", [1, 2, 10, 50])
def test_every_value_of_every_row_is_kept_in_order(n):
    table = read("\n".join(line("115", i, 4400 + i / 10) for i in range(1, n + 1)))
    assert [(r.number, r.values["dry_g"]) for r in table.samples] == [(str(i), pytest.approx(4400 + i / 10)) for i in range(1, n + 1)]


@pytest.mark.parametrize("change", [
    lambda t: t.replace("\n", "\r\n"), lambda t: t.replace("\n", "\r"), lambda t: t.rstrip("\n"), lambda t: "\n\n" + t + "\n\n\n",
    lambda t: "".join("\t\t" + r for r in t.splitlines(True)), lambda t: t.replace("\n", "\t\t\n"),
    lambda t: t.replace("4500.0", " 4,500.0 ").replace("\t10.0\n", "\t10.0%\n"), lambda t: t.replace("LTOA 115", "LTOA\u00a0 115"),
], ids=["windows", "old mac", "no last line break", "empty rows around", "empty columns left", "empty columns right", "commas and %", "odd spaces"])
def test_how_it_was_copied_does_not_matter(change):
    plain, changed = read(TEN), read(change(TEN))
    assert [(r.type, r.number, r.values, r.extra) for r in changed.samples] == [(r.type, r.number, r.values, r.extra) for r in plain.samples]
    assert changed.problem == "" and not any(r.problems for r in changed.samples)


def test_rows_left_out_are_listed_with_the_reason():
    text = ("Air voids for an example\n" + HEADINGS_2 + line("115", 1) + "\n\n" + line("", 2) + "\n"
            + "Ave\t\t\t\t\t\t\t2.250\t2.500\t10.0\n" + "\tStd Dev\t\t\t\t\t\t0.000\t\t0.0\n"
            + "\t\t\t\t\t\t\t\tMax\t10.0\n" + "\t\t\t\t\t\t\t\tMin.\t10.0\n" + "Range:\t\t4500.0\t2550.0\t4550.0\t\t\t0\t\t0.0\n"
            + "\t\t\t\t\t\t\t#DIV/0!\t\t#DIV/0!\n")
    table = read(text)
    assert [(r.line, r.left_out) for r in table.rows if r.left_out] == [
        (1, "Above the headings"), (2, "Headings"), (3, "Headings"), (5, "Empty row"), (7, "Summary row"), (8, "Summary row"),
        (9, "Summary row"), (10, "Summary row"), (11, "Summary row"), (12, "No sample number or weights")]
    assert [labels.label(r.type, r.number) for r in table.samples] == ["115 · 1", "115 · 2"]


def test_two_tables_one_above_the_other():
    table = read(HEADINGS_1 + line("115", 1) + "\n\n" + HEADINGS_2 + line("SCB/DCT", 1) + "\n")
    assert [r.type for r in table.samples] == ["115", "SCB/DCT"] and table.problem == ""


def test_a_type_is_not_carried_past_new_headings():
    table = read(line("115", 1) + "\n" + HEADINGS_1 + line("", 1))
    assert [r.type for r in table.samples] == ["115", ""] and "no sample type" in table.samples[1].problems[0]


@pytest.mark.parametrize("cell,says", [
    ("abc", 'Wt in Air is "abc", which is not a number.'), ("#VALUE!", "Wt in Air shows #VALUE!, which is an Excel error."),
    ("#####", "Wt in Air shows ####. Widen that column"), ("4.5E+03", "not a number"), ("4500.0 g", "not a number"),
    ("45,00.0", "not a number"), ("nan", "not a number"), ("inf", "not a number"), ("٤٥٠٠", "not a number"),
])
def test_a_cell_that_is_not_a_number_is_a_problem(cell, says):
    row = read(line("115", 1).replace("4500.0", cell)).samples[0]
    assert len(row.problems) == 1 and says in row.problems[0] and row.values["dry_g"] is None


def test_a_comma_is_only_a_thousands_mark_in_the_weights():
    row = read(line("115", 1).replace("2.500", "2,500")).samples[0]
    assert row.problems == ['Specific Gravity (maximum, Gmm) is "2,500", which is not a number.']


@pytest.mark.parametrize("blank", ["", "-", "N/A"])
def test_a_missing_number_is_pointed_out_and_stays_blank(blank):
    cells = line("115", 1).split("\t")
    cells[5] = cells[6] = blank
    row = read("\t".join(cells)).samples[0]
    assert row.problems == [] and row.notes == ["Blank: Water Temp, Correction (k) Factor."]
    assert row.values["k"] is None and row.values["air_voids_pct"] == 10.0


def test_missing_type_and_number():
    table = read(line("", 1) + "\n" + line("115", "") + "\n" + line("", 3))
    assert [r.problems for r in table.samples] == [
        ["There is no sample type, and no row above to take it from."], ["There is no sample number."], []]


def test_repeats_in_the_paste_and_in_the_mix():
    text = "\n".join([line("SCB/DCT", 1), line("scb / dct", 1), line("115", 1), line("", 2)])
    table = read(text, already={labels.same("115", "2")})
    assert [r.problems for r in table.samples] == [
        ["SCB/DCT · 1 is also on row 2."], ["scb / dct · 1 is also on row 1."], [], ["115 · 2 is already in this tab."]]
    settled = read(text, already={labels.same("115", "2")}, leave_out={2, 4})
    assert [r.problems for r in settled.samples] == [[], []]
    assert [r.left_out for r in settled.rows] == ["", "You left this row out", "", "You left this row out"]


def test_values_that_do_not_match_the_weights_are_flagged_and_kept():
    row = read(line("115", 1, voids="6.5")).samples[0]
    assert row.values["air_voids_pct"] == 6.5 and row.problems == []
    assert row.notes == ["Air voids are 6.5% in the table, but the weights give 10.00%."]


def test_impossible_weights_are_a_problem():
    row = read(line("115", 1).replace("4650.0", "2500.0")).samples[0]
    assert row.problems == ["The surface-dry weight must be larger than the weight in water."]


def test_columns_right_of_air_voids():
    top = HEADINGS_1.rstrip("\n") + "\tVMA\tVFA\tEffective Asphalt\n"
    table = read(top + line("115", 1) + "\t15.2\t#DIV/0!\t\n" + line("", 2) + "\t15.4\t\t\n")
    assert [r.extra for r in table.samples] == [{"VMA": "15.2"}, {"VMA": "15.4"}] and table.problem == ""
    assert read(line("115", 1) + "\t15.2").samples[0].extra == {"Column 11": "15.2"}


@pytest.mark.parametrize("text,says", [
    ("", "Nothing was pasted"), (" \n\t\n", "Nothing was pasted"), ("115\t12\t4500.0", "This has 3 columns"), ("hello", "This has 1 column."),
    ("\n".join(["115" + "\t1" * 9] * 2001), "2,001 rows"), (HEADINGS_1, "No samples were found"),
    (HEADINGS_1.replace("Wt in Air (grams)", "Height (mm)") + line("115", 1), 'Column 3 is headed "Height (mm)", but the lab\'s table has Wt in Air there'),
], ids=lambda text: repr(text)[:40])       # Windows refuses very long test names
def test_a_table_that_cannot_be_used_says_why(text, says):
    assert says in read(text).problem


def test_swapped_weight_columns_are_caught_by_their_headings():
    swapped = "\n".join("\t".join([c[0], c[1], c[3], c[2], *c[4:]]) for c in (r.split("\t") for r in (HEADINGS_1 + line("115", 1)).split("\n")))
    assert "Column 3 is headed" in read(swapped).problem


def test_a_blank_first_column_never_shifts_the_values():
    rows = "\n".join(line("", i) + "\t15.0" for i in range(1, 4))      # no type anywhere, and one extra column
    assert all(r.problems for r in read(rows).samples)


def test_a_stray_quotation_mark_swallows_nothing():
    table = read(line('"115', 1) + "\n" + line('SCB 6"', 2) + "\n" + line("115", 3))
    assert [r.type for r in table.samples] == ['"115', 'SCB 6"', "115"]


@pytest.mark.parametrize("sample_type,kind", [
    ("115", "compacted"), ("LTOA 115", "compacted"), ("170 mm", "compacted"), ("IDEAL-CT", "compacted"), ("HT-IDT", "compacted"),
    ("APA", "compacted"), ("ltoa Ideal CT", "compacted"), ("SCB/DCT", "cut"), ("LTOA SCB/DCT", "cut"), ("Hamburg", "cut"),
    ("Overlay", "cut"), ("Beam Fatigue", "cut"), ("E*", "cut")])
def test_compacted_or_cut_is_suggested(sample_type, kind):
    assert labels.suggest_kind(sample_type) == kind
