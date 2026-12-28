# Is version 4 ready to show?

The ten points from section 9 of the [spec](../SPEC.md), checked on 2026-12-26 with the example data and the lab's sample files. **Nine are met. Point 10 needs a person, and nobody at the lab has tried version 4 yet.**

| # | Point | Result | What proves it |
|---|---|---|---|
| 1 | Same as version 3 at full precision on every sample file, before the corrections | Met | 307 comparisons, 9,516,180 numbers, none different. The approved corrections (F-1, F-2, F-3, F-6, F-7) are the only exceptions, and each reaches only its own test. `test_matches_v3.py`, or `python -m scripts.verify_engine` for the table |
| 2 | Every version 2 report value within the tolerances | Met | 287 tests. The numbers come from version 2's own reports, except for Bond Strength, which has none and is compared with version 3. `test_v2_reports.py`, `test_v2_statistics.py` |
| 3 | One changed character in a locked file fails the tests | Met | Tried on each of the 50 calculation files. `test_locked.py` |
| 4 | Ten samples from Excel to saved in under a minute, no air void typed | Met | Timed by the test, without the time a person takes to read. `paste.spec.ts` |
| 5 | All of a sample's data in two clicks or fewer | Met | `sample.spec.ts` |
| 6 | Three Hamburg and four APA runs, individually and averaged, on one screen | Met | Every wheel has its own row and curve. `compare.spec.ts` |
| 7 | An early Hamburg stop never shows an estimated rut without a label | Met | On screen, and in Excel, PDF and CSV. The PNG has only the measured curve and no rut value. `wheels.spec.ts`, `report.spec.ts`, `test_wheels.py`, `test_excel.py`, `test_pdf.py`, `test_mix_report.py` |
| 8 | A saved mix opens on a second computer without its files, and Recheck confirms every number | Met | Two separate copies of the program, with the first one's files gone. On GitHub's Windows computers, the installed program also opened mixes that were calculated outside it, and all 2,919 numbers were the same to the last digit. Not yet done between two real computers of the lab. `mixfile.spec.ts`, `recheck.spec.ts`, `check_app.py` |
| 9 | Every number in a report can be traced from its audit page | Met | For a peak load, a rut and an average modulus, the test follows the audit page back to the readings in the machine file. `test_audit.py` |
| 10 | Someone at the lab who has not seen version 4 completes the workflow without help | **Not yet** | The steps themselves work: `full-workflow.spec.ts` follows the [quick guide](quick-guide.md) word for word with the practice files, also in the packaged program |

All tests on that day: 1,990 calculation, library and report tests passed and one was skipped, because it only runs on Windows. 103 browser tests and 46 tests of the screens passed.

## How to do point 10

1. Give someone the installer and nothing else. Say only: "Open the quick guide and follow it with the practice files."
2. Watch without helping. Write down every place where they stop, ask or choose the wrong thing.
3. It is met when they have made a report and nobody explained a step.

## What these checks do not say

- **The lab has not signed off the calculation decisions** D-1 to D-11 in [calculation-decisions.md](calculation-decisions.md). Until then, results that leave the lab come from RAAT-Pack 3.
- **The reports were opened in Excel for Mac, not in Excel for Windows.** On 2026-12-26 each kind of report of the two example mixes was opened there. Excel worked out all 408 averages, standard deviations and COVs itself, and they were the program's to every digit shown. The charts and cut-off headings that looked wrong were corrected after beta 3.
- **The MATLAB program was not run.** Version 2 is only known from its code and its printed reports.
- **No real `.dat` file, and no file from the Pine or "New MTS" machines,** was available to try.
