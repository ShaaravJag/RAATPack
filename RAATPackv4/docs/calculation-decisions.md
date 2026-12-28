# Calculation decisions

Every place where version 4's calculations differ from version 3's or version 2's, or could be questioned, with who decided and why. The calculation files are locked: a change fails the tests until it has an entry here and `python -m scripts.lock_engine <ID>` has been run for it.

Version 2, the MATLAB program, is the authority. "The user" is the person leading version 4. **No entry has been signed off by the lab yet.**

The audit pages of a report name the entries behind each result, with one sentence about each. Those sentences are in `raatpack4/reports/decisions.py`. A new entry here fails a test until it is added there too.

| ID | Subject | State |
|---|---|---|
| BASE | Version 3's calculations copied into version 4 | Locked 2026-12-23 |
| F-1, F-2, F-3, F-6, F-7 | Version 3 differed from version 2 | Corrected in version 4 2026-12-23. F-1 and F-6 also in version 3.0.1, 2026-12-28 |
| F-4 | Version 2's `.dat` layouts | Added 2026-12-23, not tested against a real file |
| F-5 | Missing warning | Added to the Dynamic Modulus screen 2026-12-23 |
| F-8 | Standard deviation with one replicate: blank, where version 2 prints 0 | Kept different from version 2, decided 2026-12-23 |
| D-1 to D-9 | Version 2 itself looks wrong | Working behaviour approved by the user, waiting for the lab |
| D-10 | Version 2 itself looks wrong: time in minutes is not converted | Follows version 2, not yet put to the lab |
| D-11 | Version 2 itself looks wrong: SCB strength is not in MPa | Follows version 2, not yet put to the lab |
| N-1 to N-10 | Things to know when comparing with old reports | For information |

## The starting point

### BASE

**2026-12-23.** Version 3's equations, numerics, file readers, list of tests and 23 built-in templates were copied byte for byte. The steps version 3 kept in its server, report and screen code were moved into `run.py`, `run_dm.py` and `charts.py`.

Evidence that nothing changed:

- `python -m scripts.verify_engine` runs both versions side by side and compares every bit of every number. There were no differences. Many of the numbers are curve points and readings, not results. The table is below.
- Every value printed in version 2's demo reports is checked, to the allowances version 3 used.
- The averages, standard deviations and COVs printed in those reports, the full Dynamic Modulus table and the Beam ASTM trendline are checked to the last printed digit. For SCB, that needs a hand-picked point on sample 1A (N-1). Version 3's own list left these out, except for APA and the first Dynamic Modulus row.

Comparison on 2026-12-23, on a Mac:

| Test | Runs compared | Numbers compared | Different |
|---|---:|---:|---:|
| APA | 24 | 1,984,407 | 0 |
| Beam Fatigue | 19 | 316,573 | 0 |
| Bond Strength | 25 | 199,784 | 0 |
| Cold Temperature SCB | 49 | 2,174,788 | 0 |
| DCT | 33 | 1,895,320 | 0 |
| Hamburg | 26 | 1,729,679 | 0 |
| HT-IDT | 25 | 190,396 | 0 |
| IDEAL-CT | 25 | 307,444 | 0 |
| Intermediate Temperature SCB | 57 | 279,022 | 0 |
| Dynamic Modulus | 17 | 57,825 | 0 |
| Total | 300 | 9,135,238 | 0 |

This table is from before any correction. The one below is from after them.

### After corrections F-1 to F-4, F-6 and F-7

**2026-12-23.** The same comparison, with more cases added for the corrections. Version 3's numbers are first changed the way the entries below describe, in code written separately from version 4's (`scripts/approved_changes.py`), and version 4 has to match exactly.

| Test | Runs compared | Numbers compared | Different | Changed on purpose |
|---|---:|---:|---:|---|
| APA | 24 | 1,984,423 | 0 | 158,439 chart points, F-7 |
| Beam Fatigue | 19 | 316,573 | 0 | |
| Bond Strength | 25 | 199,784 | 0 | |
| Cold Temperature SCB | 55 | 2,543,232 | 0 | 12, F-3 |
| DCT | 33 | 1,895,320 | 0 | |
| Hamburg | 26 | 1,729,902 | 0 | 77, F-1 |
| HT-IDT | 25 | 190,396 | 0 | |
| IDEAL-CT | 25 | 307,444 | 0 | |
| Intermediate Temperature SCB | 57 | 279,022 | 0 | |
| Dynamic Modulus | 18 | 70,084 | 0 | 4, F-2; 1, F-6 |
| Total | 307 | 9,516,180 | 0 | |

No reported result of a sample file changed. The changes come from altered copies of the files, made to reach each correction, and from the APA chart lines.

### Version 3.0.1

**2026-12-28. Asked for by the user,** because the lab uses version 3 for its reports today. Version 3.0.1 corrects F-1 and F-6 in version 3 itself. In the entries below, "version 3" means 3.0.0. F-2, F-3, F-5 and F-7 are still in version 3.0.1.

- Everything version 3 gives for its sample files was recorded before and after: results, charts, and the Excel, CSV and PDF reports, 1,267,091 values and texts. Only the wrong "extrapolated" mark on complete Hamburg tests changed.
- That comparison was with the code just before the correction. The sample files were also run through 3.0.0 as it was tagged on GitHub, which is older: 56,566 numbers, and only the same mark differs.
- `scripts/verify_engine.py` compares with version 3.0.1. Hamburg: 26 runs, 0 different. The ruts version 3 reports are now the words version 4 reports, and 41 numbers are left that differ on purpose, because version 3 keeps the calculated rut inside its result. Dynamic Modulus: 18 runs, 0 different, 4 by F-2 and none by F-6.
- A copy of version 3.0.0 that is already installed keeps both mistakes until 3.0.1 is installed over it.

## Corrections that bring version 3 back to version 2

### F-1

**Hamburg "Max rut". Corrected 2026-12-23. Approved by the user in the spec.**

Version 2 replaces a rut depth outside 0 to 20 mm with the words "Max rut" (`HAMfinder.m` lines 514 to 521). Version 3 prints the number. Version 4 now prints the words, following D-1 and D-9, and D-2 for tests that stopped early.

- The calculated number, the deepest measured rut and the last pass used are kept beside the words, with a sentence that explains them.
- An average that includes "Max rut" reads "Max rut", with no standard deviation or COV.
- Version 3 marked every complete test as "extrapolated", because the last two readings are dropped (D-3) and the data ends at pass 19,998. Version 4 allows for those two readings, so only tests that really stopped early are marked. A rut from hand-picked slopes is measured, so it is not marked either.

Effect on the sample files: none of the reported numbers change. Tests cut short at 14,000, 9,000 and 4,000 passes change from numbers such as −22.45 mm to "Max rut".

### F-2

**Rounding of Dynamic Modulus target temperatures. Corrected 2026-12-23. Approved by the user in the spec.**

MATLAB rounds halves away from zero and Python rounds them to the nearest even number, so 2.5, 12.5 and 22.5 °C came out 1 °F too low. Version 4 gives 37, 55 and 73 °F, as version 2 does.

Effect on the sample files: none. They were tested at 4, 20 and 45 °C.

### F-3

**Cold SCB time at peak. Corrected 2026-12-23. Approved by the user in the spec.**

When the peak load is reached more than once, version 2 splits the curve at the first peak but reports the time of the last one. Version 3 reported the time of the first. Version 4 follows version 2. DCT is not affected, because version 2 uses the first peak there.

Effect on the sample files: none. Each reaches its peak once.

### F-4

**`.dat` files. Added 2026-12-23. Approved by the user in the spec. NOT TESTED AGAINST A REAL FILE.**

Version 2 opened the testing machine's `.dat` files with columns, signs and units written into its code, and ignored the template. Version 3 has no such layouts. Version 4 repeats version 2's:

| Test | Version 2 file | Columns | What is done to them |
|---|---|---|---|
| IDEAL-CT, HT-IDT, Bond | `file_opener.m`, lines 81 to 94 | 2 displacement (mm), 3 load (kN) | Displacement measured from the first reading and reversed; load reversed |
| SCB | `SCBopen.m`, lines 79 to 92 | 2 displacement (m), 3 load (kN) | The same, with displacement × 1000, then the usual cut at the end |
| Cold SCB | `ColdSCBopen.m`, lines 123 to 141 | 1 time, 2 stroke (m), 3 load (N), 4 COD (mm) | Time from zero; stroke from the first reading, reversed, × 1000; load reversed, ÷ 1000; COD reversed |
| DCT | `DCTopen.m`, lines 123 to 140 | 1 time, 2 stroke (mm), 3 load (kN), 4 COD (mm) | Time and COD from zero; stroke and load as they are |

Version 2's file pickers for APA, Hamburg and Beam Fatigue also listed `.dat`, but the code behind them could not read one, and Dynamic Modulus never offered it. Version 4 refuses `.dat` files for those tests with a message.

**Stricter than version 2 on purpose.** Version 2 kept any number it found in a column, wherever it was, so a number in the header could move the whole curve without a word. Version 4 refuses the file and says why when the readings are not one unbroken block, when the load never goes above zero, or when the largest load (0.05 to 250 kN) or the movement (0.1 to 500 mm) is not possible. The limits are mine, set wide to catch wrong units, and can be changed. Decimal commas are refused too.

**How it was checked.** The sample files were written out in each layout, opened again, and gave the same results. That shows the signs, columns and units follow version 2's code. It does not show that the lab's files look like this. Every result from a `.dat` file carries a note saying so until real files have been tried.

### F-5

**Dynamic Modulus fit warning. Added 2026-12-23.** Version 2 warned when the R² of phase angle against log E\* was below 0.95, for each sample and for the average. Version 3 does not. Version 4 warns again, and names the samples and their R². No number changes. See N-7 for a slip in version 2's own test.

### F-6

**Dynamic Modulus with a missing file. Corrected 2026-12-23. Found and approved by the user the same day.**

Version 2 ties each target temperature to its own file and ignores a temperature box left blank. Version 3 goes wrong in two ways:

1. **A blank temperature is read as 0 °C, which is 32 °F, and averaged in.** If replicate 2 has no 45 °C file and its temperature is left blank, the 113 °F group is averaged as 72.5 °F.
2. **An empty replicate shifts the temperatures.** With files in replicates 1 and 3 and nothing in 2, the groups come out at 35.5, 50 and 72.5 °F instead of 39, 68 and 113 °F.

The master curve is then fitted to the wrong temperatures. With the sample data and one missing 45 °C file, E\* at the reference temperature and 1 Hz comes out as 307,208 psi. With the temperature typed in, it is 776,006 psi. A full set of files is not affected.

Version 3's "Auto-assign" button leaves the temperature blank when a file is missing, so the first case needs no mistake by the technician. The button also fills the slots in order instead of by temperature, so a replicate without its 4 °C file has its 20 °C file averaged with the others' 4 °C files. Version 4's own screen has to match files by temperature.

**In version 3.0.0:** type all nine target temperatures (for example 4, 20 and 45 for every replicate), even where a file is missing, and check that each file sits in the box for its own temperature. With the sample files, this gave the right temperatures and averages in six arrangements of missing files and empty replicates.

In version 4, each file carries its own temperature, so the second case cannot happen, and a blank temperature is left out of the average, as in version 2. If the temperature is typed in, the result is the same.

Effect on the sample files: none with the full set. With the 45 °C file of replicate 2 missing and its temperature blank, E\* goes from 307,208 to 776,006 psi.

### F-7

**APA wheel lines on the chart. Corrected 2026-12-23. Found and approved by the user the same day.**

Version 3's screen dropped the first rut reading of each wheel but not the first cycle number, so each wheel's line was drawn one pass early, out of about 8,000. An absent wheel also got an empty line in the legend. Version 2 drew the readings in step (`APAGUI.m` line 1492). Version 4 does the same, and leaves out an absent wheel.

Effect: only the picture on screen. No result or report changes.

### F-8

**Dynamic Modulus standard deviation with one replicate. Left blank on purpose. Decided by the user 2026-12-23.**

When only one replicate has a file at a temperature, there is nothing to take a standard deviation of. MATLAB's `nanstd` gives 0 for a single value, so version 2 (`DynamicModulus.m` lines 5156 and 5157) prints 0 for the standard deviation and COV. This comes from the code and MathWorks' pages on [nanstd](https://www.mathworks.com/help/stats/nanstd.html) and [std](https://www.mathworks.com/help/matlab/ref/double.std.html), and was not run in MATLAB. Version 3 leaves both blank, and version 4 keeps the blank, because 0 looks like perfect agreement. No E\*, phase angle or master curve is affected. **This is a deliberate difference from what version 2 prints.** `test_f8_one_replicate.py` keeps it this way.

## Where version 2 itself looks wrong

The working behaviour of D-1 to D-9 was approved by the user on 2026-12-23. The lab has not signed these off.

### D-1

The right Hamburg wheel's 20 mm check looks at the left wheel's value. **Version 4** follows version 2 and warns, with the measured rut shown beside it.

**Correction to the spec, found 2026-12-23.** The spec says that a good right wheel reads "Max rut" when the left wheel does. Read closely, version 2 does not get that far. By then the left value is the words "Max rut", and MATLAB stops with an error when `&&` is given a comparison of several letters. Version 2 catches the error and shows "Error occurred while running analysis", with no result for any of the samples loaded. So there is no version 2 number to match in this case. Version 4 keeps the approved behaviour: both wheels read "Max rut", and the right wheel's own rut is shown beside it. This comes from reading the code and MathWorks' answers to users. Task 13 can confirm it.

### D-2

Hamburg rut at 20,000 passes comes from a fitted curve, even if the test stopped earlier. **Version 4** keeps it, labels it "estimated beyond the test", and shows the deepest measured rut and last pass beside it.

**The estimate can be smaller than the rut that was already measured,** which cannot happen in the machine. Measured on 2026-12-25, with task 49. Both Hamburg sample files were cut short with `scripts/shorten_hamburg.py`. The left wheel of each, in mm:

| Stopped at | File 1: estimate at 20,000 | File 1: measured so far | File 2: estimate at 20,000 | File 2: measured so far |
|---|---|---|---|---|
| 16,000 | −1.66, so "Max rut" | 3.58 | −1.66, so "Max rut" | 1.82 |
| 17,000 | 1.65 | 3.72 | 0.21 | 1.85 |
| 18,000 | 3.05 | 3.83 | 1.23 | 1.86 |
| 19,000 | 3.73 | 3.96 | 1.67 | 1.88 |
| 20,000 (whole test) | 4.03 | 4.10 | 1.84 | 1.89 |

The curve that version 2 fits is only good where there are readings. Numbers between 0 and 20 mm look believable, so F-1 does not catch them.

**Version 4** changes no number. It points out every estimate that is lower than what was measured, with both numbers: before saving, on the page of the mix, side by side and in the reports (approved by the user 2026-12-25, task 49a). A whole test is not looked at. Its rut comes from the same curve, which smooths the readings, so it can be a few hundredths of a mm lower as well. A test that stopped just before 20,000 passes gets the warning for such a small difference too, because there is no limit for how much is too much.

Two questions for the lab: whether an early-stopped test should report this estimate at all, and whether a difference of a few hundredths should be pointed out.

### D-3

The last two readings of each Hamburg wheel are dropped. **Version 4** keeps this and notes it in the audit record.

### D-4

The Cold SCB tail exponent is capped at −2 instead of fixed at −2. Fixing it would change fracture energy by 3 to 10%, according to version 3's notes. **Version 4** keeps the cap.

### D-5

On four-channel templates, the Time, Stroke, COD and Load correction rows are applied to COD, Load, Time and Stroke. **Version 4** keeps this and labels each row by what it really affects.

### D-6

The SCB inflection search looks at the whole curve, and the fit is not redone after a manual pick. **Version 4** keeps this.

### D-7

The Dynamic Modulus COV warning compares a percentage with 0.13, so it appears for almost any data. **Version 4** warns above 13%. No number changes.

Version 2's test (`DynamicModulus.m` line 5245) also looks at the whole list of points at once, which in MATLAB is true only when every point is above the limit. **Version 4** warns when any point is, and says how many, which is the largest and where. With the sample files, 6 of 19 points are above 13%, so version 4 warns. Version 2's test with 13% in it would have stayed silent, because the other 13 points are below. This has not been put to the lab.

### D-8

Dynamic Modulus activation energy is held at 200,000 by its limits. **Version 4** keeps this.

### D-9

If only the right Hamburg wheel is "Max rut", version 2 averages the letters of the words and shows a meaningless rut depth. **Version 4** shows "Max rut" for the average. This and F-8 are the two places where version 4 knowingly prints something other than version 2.

### D-10

Found 2026-12-23. A four-channel template whose time is in minutes is never converted to seconds, because version 2 looks for "min" in the COD units instead (`ColdSCBopen.m` and `DCTopen.m`, line 93). Every built-in template uses seconds. **Version 4** follows version 2. This has not been put to the lab.

### D-11

Found 2026-12-23. The SCB strength is labelled MPa, but the number is about 21,000 times too large for that: 9,533 for the first sample file, where the load and the sample's size give 0.45 MPa. Version 2 multiplies by 21,036,021.444 (`FIfinder.m`, line 136), which is 1000 × 145.038². One 145.038 turns MPa into psi, so the conversion seems to be applied twice. The strength is shown on the screen of versions 2 and 3, but not on their reports, and no other result uses it. **Version 4** shows the same number. This has not been put to the lab.

The strength is in no report of version 4 and not on its audit pages (task 46).

## Things to know when comparing with old reports

### N-1

**SCB sample 1A was probably picked by hand in the demo report.** The report prints a slope of −3.01 and a Flexibility Index of 7.32. Versions 3 and 4 give −3.018 and 7.294 (0.3% and 0.4% apart). The automatic point is where the curve is steepest, so a gentler slope points to a different spot, and version 2 does ask "Is this Slope ok?" and lets the operator choose one. A pick at 2.266 mm, 0.03 mm from the automatic point, gives both printed values and every printed SCB average, standard deviation and COV. The MATLAB check in task 13 will settle it.

### N-2

**Beam fatigue AASHTO Nf,50 differs slightly.** The report prints 248,502 cycles and versions 3 and 4 give 248,572 (0.03% apart). This value comes from a fit that MATLAB and Python solve step by step, and they stop at slightly different points. Dynamic Modulus fits differ in the same way, by less than 0.001%.

### N-3

**Estimated values when a slope or inflection point cannot be found.** Version 2 stopped and asked the operator to click. Versions 3 and 4 show an estimate, mark the sample "pick needed", and include it in the averages until someone confirms it.

### N-4

**The Dynamic Modulus table is in a different order.** Version 2 printed the rows in the order they were tested. Versions 3 and 4 sort them by frequency, so where two temperatures overlap, rows change places. The numbers are the same.

### N-5

**Inches in a template edited by hand.** Version 2 knows only `Inches` in two-channel templates and only `in` in four-channel ones. It reads any other spelling as millimetres, without a message. Versions 3 and 4 convert `in`, `inch` and `Inches` in both. The built-in templates and the choices on screen use the spelling version 2 knows.

### N-6

**The SCB chart marks the chosen inflection point twice.** Version 3 also draws it as one of the "Other candidate roots", because it compares the exact point with the nearest reading. Version 4 has the same marks and draws the chosen one on top. No number changes.

### N-7

**Version 2's R² warning for the average looked at sample 3.** The message says "averaged sample data", but the test before it uses the R² of sample 3 (`DynamicModulus.m` line 5233). A poor average with a good sample 3 gave no warning, and a poor sample 3 gave two. Version 4 uses the average's own R². No number changes.

### N-8

**Witczak predicts at the temperature chosen for shifting.** Version 2 calculates the Witczak E\* again when the master curves are run, at the target or the chamber temperature, whichever is chosen (`DynamicModulus.m` lines 5446 to 5784). In version 3 the prediction is its own step and keeps the temperature that was chosen when it was run, so changing the choice afterwards mixes the two. Version 4 calculates everything again on every save, so it always does what version 2 does. With target temperatures all three are the same.

### N-9

**A Hamburg rut comes from the file's own average columns, not from its depth columns.** Version 2 reads columns 23 and 25 of the raw data sheet, "L Avg" and "R Avg" (`HAMopen.m`), and versions 3 and 4 do the same. In `HAM Demo File 2.xlsx` and all four APA samples, those columns are the average of the depths beside them. In `HAM Demo File 1.xlsx` they are not: the left one differs by up to 2.25 mm and the right one by up to 0.58 mm, in every reading, and its depth columns are the same as those of File 2. Its rut is 4.03 mm on the left, as in version 2's report, and its depth columns alone would give 1.84 mm. The program does not point this out. Found on 2026-12-23, while the averages of side by side were checked by hand.

### N-10

**Where a version 4 report looks different from version 3's.** The numbers are the same, and a test compares the Excel and CSV report of nine tests and all six master curves with version 3's own files, cell by cell. These few things differ on purpose:

- An exact half is rounded as Excel shows it, in every kind of file. Air voids of 6.85 read 6.9. Version 3's CSV and PDF reports said 6.8, while its Excel report said 6.9.
- The COV of a slope reads 52.7, as in version 2's reports and version 3's own PDF. Version 3's Excel report showed it as 5.27E+01.
- The temperature at the top of an APA report reads 64C, like every other test. Version 3 left it as it was typed.
- Version 4 adds notes under version 3's own: samples that were left out and why, estimates beyond the end of a test (marked †), points chosen by hand, a machine file that says something else than what was entered, the conditions, which air voids were used and the machine files. A CSV file has them in one more column.
- There is no average when the samples were not all tested in the same way (S-5). Version 3 averaged whatever was chosen.
- In the PDF, column names show their units in full and long notes stay on the page.
- In Excel, each curve has its own color, the titles of the axes stand beside the numbers and not on top of them, and rows are as high as their words. A curve with more than 200 readings, as in Beam Fatigue, is drawn as a line and not as dots, so its trendline can be seen. Added on 2026-12-26, after the reports were opened in Excel.

The SCB strength (D-11) and the other results that version 3 shows on the screen but not in its reports are not in version 4's reports either. Found and decided on 2026-12-24, with tasks 43 to 45.

## Matched by reading the code only

These cases have never been compared with a number that version 2 produced. Version 4 matches version 3 on them, and version 3 was matched to version 2 by reading its code. Each comes off this list once it is checked against MATLAB (tasks 13 to 15) or against an old report with its raw file.

The package that runs version 2's own code on these cases is ready in `matlab-check/`, and nobody has run it in MATLAB yet. It does not cover two things. Its `.dat` files are made up from the other samples, so real ones are still needed. And it uses every offset, sign and unit setting that version 2 knows, apart from three that the SCB sample cannot show (loads in lb, loads in N, and a load that is only offset from the start), but it does not open a file with each of the 17 templates.

| Test | Not yet checked against version 2's own numbers |
|---|---|
| APA | The 4%, 6% and 8% samples, which use other wheel positions |
| Beam Fatigue | Samples #10 and #24 |
| Bond Strength | Everything. Version 2 left no report, so its test values are version 3's own |
| Cold SCB | Samples 1, 2 and 3; a tail that cannot be fitted (sample 1); fracture energy without the tail |
| DCT | Sample 2 |
| Dynamic Modulus | VTS, free, Witczak and both Hirsch master curves; binder entered by DSR, penetration, rotational viscometer or grade; shifting by chamber temperature; reference temperatures other than 20 °C; fewer than nine files; COVs, black-space and phase-angle fits |
| Hamburg | Sample 2; tests stopped before 20,000 passes; slopes picked by hand; "Max rut" |
| SCB | Trimming the beginning; the widened search for an inflection point; picking by hand, apart from the likely case in N-1 |
| File templates | 17 of the 23 built-in templates. The reports only cover the six that the sample files use |
| `.dat` files | All four layouts. There are no sample files |
