# Spec: RAAT-Pack, Version 4

**Status:** Approved 2026-12-23, then updated the same day with the answers in section 11. Progress is in [tasks/plan.md](tasks/plan.md).
**Built from:** [docs/intent/mix-workflow.md](docs/intent/mix-workflow.md)

## 1. Objective

RAAT-Pack 4 follows one asphalt mix from compaction to conclusions. An engineer pastes in the air void tables, loads the machine files, and sees every sample of that mix side by side, individually and averaged.

Version 3 analyses one test at a time and does not know which mix or sample a file belongs to. Version 4 is a new program organised around mixes and samples. It reuses version 3's calculation code.

**What an engineer should be able to do**

1. Paste the lab's air void table from Excel and have every sample recorded, compacted and cut, with all its weights.
2. See which compacted sample each cut sample came from.
3. Load machine files for any of the ten tests and say which sample each one belongs to.
4. See all samples of a mix side by side, leave one out, and see the average change.
5. Click any result and see exactly how it was produced.
6. Close the mix, reopen it weeks later, and find everything still there.

## 2. Calculations: the rule that outranks everything else

Results go to state DOTs and other clients, so a wrong number is the worst thing this program can produce.

### 2.1 Which version is the authority

The version 2 MATLAB is the authority. Version 3 is a copy of it that reproduces its published demo reports. Where the two differ, version 2 wins.

| ID | Requirement |
|---|---|
| C-1 | Version 3's calculation files are copied over unchanged first: all of `equations/`, `numerics/matlab.py`, and the file readers `io/readers.py`, `io/ipc.py`, `io/ampt.py` and `io/templates.py`. The list of tests (`modules/registry.py`) and the 23 built-in templates are copied the same way. |
| C-1a | A few calculation steps sit outside those files, in `api/analysis.py`, `api/routes_dm.py` and `reports/builders.py`: for example the rad/s to Hz conversion for Hirsch files, the fitted lines drawn on charts, and the order in which trims and fits are applied. These move into the locked folder, so no calculation is left in screen or report code. C-2 proves the move changed nothing. |
| C-2 | Before anything else is built, version 4 gives exactly the same full-precision results as version 3 on every sample file, on the same computer. |
| C-3 | Every number in the version 2 demo reports is reproduced to the tolerances version 3 already uses. |
| C-4 | The calculation files are then locked. A recorded fingerprint of each file is checked by the tests, so any edit, even one character, fails until it is approved and logged. |
| C-5 | Python and the maths libraries are pinned to exact versions. Version 3 accepts any recent version, and fitted results can shift slightly between versions. |
| C-6 | Averages, standard deviations and COV use version 3's existing function, which follows the version 2 report templates: blanks ignored, sample standard deviation, COV = standard deviation ÷ mean × 100. |
| C-7 | Anything calculated that version 2 did not calculate lives in a separate folder, is marked "New in v4" on screen and in reports, and has a written formula, a source and a test worked by hand. |

### 2.2 Corrections that bring version 3 back to version 2

Reviewing the code turned up these differences. Each is fixed on its own, with its own test, after C-2 passes.

| ID | Difference | Effect |
|---|---|---|
| F-1 | Version 2 replaces a Hamburg rut depth outside 0 to 20 mm with the words "Max rut", and the average then reads "Max rut" too. Version 3 prints the numbers. | A test that stopped at 14,000 passes with 18.1 mm measured was exported as 34.47 mm. |
| F-2 | MATLAB rounds halves up; Python rounds them to the nearest even number. | Dynamic Modulus target temperatures such as 2.5 or 12.5 °C land 1 °F apart. |
| F-3 | When the Cold SCB peak load occurs at several points, version 2 uses the last and version 3 the first. | Time at peak can differ. |
| F-4 | Version 2 opened `.dat` files using four fixed layouts: Cold SCB, DCT, SCB, and one shared by IDEAL-CT, HT-IDT and Bond. Version 3 does not open them. | The lab still uses these files, so they must load. There are no samples in the project to test with (section 11). |
| F-5 | Version 2 warned when a Dynamic Modulus fit had R² below 0.95. Version 3 does not. | A missing warning, not a wrong number. |
| F-6 | When a Dynamic Modulus file is missing, version 3 reads its blank temperature as 0 °C and averages it in. Version 2 ignores it. *Found while building phase 1; correction approved 2026-12-23.* | The master curve is fitted to wrong temperatures. In one example E\* came out as 307,208 psi instead of 776,006. |
| F-7 | Version 3's screen draws each APA wheel's line one pass early, and lists wheels that are not there. *Found while building phase 1; correction approved 2026-12-23.* | The picture only. No result changes. |
| F-8 | When only one replicate has a file at a Dynamic Modulus temperature, version 2 prints a standard deviation of 0. Version 3 leaves it blank. *Found while building phase 2. Kept blank on purpose, decided 2026-12-23.* | One printed column. No E\* or master curve changes. |

### 2.3 Where version 2 itself looks wrong

Version 4 never quietly changes a version 2 number. It keeps the number, shows a note beside it, and the lab decides. Each decision is written in `docs/calculation-decisions.md` with a name, a date and a reason.

The right-hand column was approved as the working behaviour on 2026-12-23. The lab has not signed it off yet.

| ID | What version 2 does | What version 4 does until the lab decides |
|---|---|---|
| D-1 | The right wheel's 20 mm check looks at the left wheel's value, which looks like a typing mistake. A right wheel over 20 mm is printed as a number if the left is fine. If the left is not fine, version 2 stops with an error and gives no results. *(Corrected in phase 2: this first said the right wheel reads "Max rut". See the decision log.)* | Follows version 2 in the first case. In the second, both wheels read "Max rut". It warns in both, with the measured rut shown beside it. |
| D-2 | Hamburg rut at 20,000 passes comes from a fitted curve, even if the test stopped earlier. | Keeps it, labels it "estimated beyond the test" on screen and in every export, and shows the deepest measured rut and last pass beside it. |
| D-3 | The last two readings of each Hamburg wheel are dropped. | Keeps it, noted in the audit record. |
| D-4 | The Cold SCB tail exponent is capped at −2 instead of fixed at −2. Fixing it changes fracture energy by 3 to 10%, according to version 3's notes. | Keeps the cap. |
| D-5 | On four-channel templates, the Time, Stroke, COD and Load correction rows are applied to COD, Load, Time and Stroke. | Keeps the behaviour and labels each row by what it really affects. |
| D-6 | The SCB inflection search looks at the whole curve, and the fit is not redone after a manual pick. | Keeps it. |
| D-7 | The Dynamic Modulus COV warning compares a percentage with 0.13, so it appears for almost any data. | Warns when any point is above 13%, which appears to be what was meant. No number changes. *(Added in phase 3: version 2's test is true only when every point is above the limit. See the decision log.)* |
| D-8 | Dynamic Modulus activation energy is held at 200,000 by its limits. | Keeps it. |
| D-9 | If only the right wheel is "Max rut", version 2 averages the letters of the words as if they were numbers and shows a meaningless rut depth. | Shows "Max rut" for the average, as version 2 does when the left wheel is the problem. This is the one place version 4 would not repeat version 2's output. |

### 2.4 Audit record

Every result can be traced back to its source.

| ID | Requirement |
|---|---|
| A-1 | Each result stores the original machine file, its fingerprint (SHA-256), the template and its settings, the sample dimensions, the air voids used and where they came from, any manual pick, trim or Cold SCB tail choice, the program and calculation versions, the date, and the analyst's name. |
| A-2 | Results are stored at full precision. Rounding happens only when they are displayed. |
| A-3 | Changing an input creates a new result. The earlier one stays in the history, along with what changed, who changed it and when. |
| A-4 | Leaving a sample out of an average requires a short reason. The reason appears in the report. |
| A-5 | Every exported report has an ID and an audit page listing all of the above. |
| A-6 | "Recheck" runs a saved mix again from its stored files and confirms that the numbers match those on record. |
| A-7 | The Excel, CSV and PDF report for each test keeps version 3's layout and numbers, apart from the corrections in 2.2 and the notes version 4 adds. The report for a whole mix is new and separate. |

### 2.5 Checking against the real MATLAB

Version 3 has only been compared with version 2's printed reports, which are rounded and do not cover everything. These cases have no version 2 reference:

- Bond Strength, all of it
- Dynamic Modulus: the five master-curve methods other than Arrhenius
- SCB and Hamburg after a manual pick
- Hamburg tests that stop early
- `.dat` files

The version 2 program can no longer be run anywhere. Its original calculation files are still in the project, though, and they can be run without the program around them. The free version of MATLAB Online includes the three toolboxes they need (Curve Fitting, Optimization, and Statistics and Machine Learning) for up to 20 hours a month ([MathWorks](https://www.mathworks.com/products/matlab-online/matlab-online-versions.html)). It needs a free MathWorks account.

| ID | Requirement |
|---|---|
| R-1 | A small package runs the original calculation files, unedited, on the sample files and saves the results at full precision. Those results become permanent tests. |
| R-2 | Nine tests have their own calculation file. Dynamic Modulus is mixed into its screen code, so its calculation has to be lifted out, and the package lists exactly which lines were taken. |
| R-3 | Until a case has been checked this way, or against an old version 2 report and its raw file, it is listed as "matched by reading the code only" in `docs/calculation-decisions.md`. |

## 3. The parts and the order they are built

| Part | What it does | Depends on |
|---|---|---|
| `calc-engine` | The locked calculations and their tests | nothing |
| `mix-library` | Stores mixes, samples, files, results and history | `calc-engine` |
| `paste-import` | Turns a pasted table into sample records | `mix-library` |
| `test-runs` | Loads machine files and links them to samples | `mix-library`, `calc-engine` |
| `side-by-side` | Compares all samples of a mix | `test-runs` |
| `reports-audit` | Reports, audit pages and recheck | `test-runs` |
| `example-data` | Made-up mixes for the demo | `paste-import`, `test-runs` |
| `mix-compare` | Puts two or more mixes next to each other | `side-by-side` |

Build order: `calc-engine`, `mix-library`, `paste-import` and `test-runs`, `side-by-side`, `reports-audit`, `example-data`, `mix-compare`.

`mix-compare` comes last on purpose. The demo works without it.

## 4. How information is organised

```
Mix
 ├─ Compacted sample  (type, number, weights, air voids)
 │    └─ Cut sample   (type, number, weights, air voids)
 └─ Test run          (which test, conditions, machine file or files)
      ├─ Samples used (one or more, each with its air voids)
      └─ Results      (one, or one per wheel)
```

| ID | Requirement |
|---|---|
| M-1 | A sample is identified by its type and number together, such as "115 · 12" and "SCB/DCT · 12", because the lab uses the same number again for different types. The number can also repeat on another sheet, so a sample is unique within its tab, and the tab is named wherever samples from different tabs appear together. That label is shown wherever the sample's data appears: tables, chart legends, tooltips and reports. |
| M-2 | A cut sample links to the compacted sample it came from. In the lab's table the cut piece appears to keep the same number, so the program suggests the match from the number and the ageing, and the engineer confirms it. The link can be left empty. One compacted sample can have several cut samples. A match is only looked for in the same tab. Samples of tests that are run uncut, such as IDEAL-CT, are not suggested, and nothing is suggested when two compacted samples fit. Moving or removing either sample removes the link, and the history records it. |
| M-3 | Any test run can hold several samples, and any mix can hold several runs of the same test. |
| M-4 | A wheel test run lists the samples used and shows their average air void. Results are still calculated for each wheel, as in version 3. **Which sample sat under which wheel is not recorded for now.** It can be added later, and saved mixes leave room for it. |
| M-5 | Tests on cut samples use the cut air voids. Tests on uncut samples use the compaction air voids. The one used is always labelled. |
| M-6 | Compaction and cutting data are optional. An engineer can still analyse a machine file with nothing but a mix name. |
| M-7 | A mix can be saved as one file that contains its machine files, opened on another computer, and give the same results. |
| M-8 | Samples are kept in tabs, one for each compaction sheet in the lab's workbook: 62 mm, 115 mm, 170 mm and Beams. Compacted and cut samples are both in the tab of the size they were compacted at. The open tab decides where a pasted table goes. The size is never read from the Sample Type, which stays plain text, and it is not shown as a column. All four sheets have the same columns, and only the names in Sample Type differ. (Confirmed 2026-12-23) |

**Whether a test uses cut samples** can be changed per run. Starting values, confirmed 2026-12-23:

| Cut | Not cut |
|---|---|
| Hamburg, SCB, Cold SCB, DCT, Beam Fatigue, Dynamic Modulus, Bond Strength (cores) | IDEAL-CT, HT-IDT, APA |

## 5. Screens

### 5.1 Mixes (home)
A searchable list of mixes showing the project, date, tests run and number of samples. Searching a sample number finds its mix.

**One box finds both.** A mix is found by any words of its name, project, client, mix type or binder. A sample is found by its number, or by its type and number together, however the dot, spaces and capitals are typed. Exact matches come first, then numbers and names that start with what was typed. Each sample found shows its mix and opens its own page. Added 2026-12-24 with task 41.

**Two example mixes can be added with one button,** for the demo and for looking around. Everything in them is made up. RAAT-Pack makes them on the spot from the files in `example-data`, by the steps an engineer takes, so every number comes from this program's own calculations. The button goes away once they are there. Added 2026-12-25 with task 50.

**Example data is always marked.** A mix with an example file or an example sample in it says so on every page, in every chart, beside its name in lists, and in every export: each PDF page, each Excel sheet, each row of a CSV file and each picture. If only a part of the mix is made up, it says how much. The mark is worked out from what is in the mix and is not stored. A practice mix therefore has it too, a new name does not take it away, and it is gone when the example data is taken out. In Excel no other cell moves.

### 5.2 Mix page
One page per mix, with these sections in the order the work happens:

1. **Mix details:** name, project, client, mix type, binder, maximum specific gravity (Gmm), notes.
2. **Samples:** paste or type the lab's table. Compacted and cut samples are listed separately, with links between them suggested.
3. **Tests:** one card per test that was run. Tests that were not run are simply absent, never shown as a failure.
4. **Side by side:** described below.
5. **Report and audit.**

### 5.3 Adding a test
Choose the test, drop in the machine files, then match each file to the sample or samples it tested. The program suggests matches from file names, and the engineer confirms them. Standard conditions are pre-filled and can be changed. If the machine file records a condition, both values are shown whenever they differ.

**Conditions are saved with each result and never change a number.** The usual ones for each test are kept in the settings, and stay blank until the lab enters them, because no version of RAAT-Pack has recorded what is usual. HT-IDT files name the temperature and the sample's size, Beam Fatigue files name the frequency, the strain and the size, and wheel tests show the last pass. What a file says is never filled in for the engineer: the lab's HT-IDT sample files say 25 °C and 62 to 95 mm, and the version 2 report made from them says 44 °C and 150 mm. Passes are compared to the nearest hundred, because a test ends a few early or late. The other files either have no such fields or leave them blank. Added 2026-12-23 with task 35.

**The file template is never chosen for the engineer.** Version 3 starts with the "Default" one, and the wrong template can read a file without any error: "Default - IDEAL-CT" gives a CT Index of 20,001 for a demo file whose right answer is 116.5. The engineer chooses it once, and the next load of the same test in that mix starts with the same one. Before anything is saved, the program shows the largest readings and the curve of every file.

**A saved result does not change by itself.** If a sample's name or air voids are corrected later, the test says so and offers to calculate again. A result keeps its whole template, so changing or removing a template does not touch it. Each time a chart is drawn, the program calculates again from the stored file and says so if the numbers are not the saved ones.

Manual picks, SCB trimming, the Cold SCB tail choice, templates, chart views, the raw data view and the Dynamic Modulus steps all carry over from version 3.

**A point is tried before it is saved.** Version 2 asked "Is this Slope ok?" after a pick and "Is this ok?" after a trim. Version 4 shows the new results beside the saved ones, and the engineer can click again, type the displacement, save or cancel. An inflection point has to be after the peak and on the curve, and a trim has to be before the peak. Choosing another file template clears both, and the record says so.

**The Cold SCB tail counts until someone leaves it out.** Version 3 asked when a report was made: all tails, none, or only the chosen samples. Version 4 asks beside the results and saves the answer with each result, because it changes the fracture energy. The fracture energy without and with the tail is shown beside each choice, and every sample says whether its tail is counted. Choosing another file template keeps the choice.

**A wheel test file has several samples.** The engineer adds each one, because a file name does not say which were under the wheels. Each sample is kept with its own air voids, and the result shows their average with every value beside it. If one is blank, the average says how many it is taken over. Averages are rounded as Excel shows them, so 6.475 reads 6.48.

**Hamburg slopes can be chosen by hand, one at a time.** Each is chosen on the curve of its own wheel, tried before it is saved, and has to be inside the test, with creep before stripping. As in version 2, that changes the rut of the wheel to the deepest one measured, and the screen says so before anything is saved.

### 5.4 Side by side

| ID | Requirement |
|---|---|
| S-1 | One row per sample with its number, air voids and results, then the average, standard deviation and COV. |
| S-2 | The main result of each test comes first. In version 3, the CT Index is off the right edge of the table. |
| S-3 | All curves appear on one chart. Selecting a row highlights its curve. |
| S-4 | A sample can be left out with a tick box. The average updates immediately and the sample stays visible, marked as left out. |
| S-5 | Samples tested under different conditions are grouped, and each group has its own average. The program never averages across groups. Ageing counts as a condition, so samples marked LTOA are kept apart from unaged ones. |
| S-6 | For wheel tests, each wheel is one result, and the average is taken over all wheels of all runs. This is new in version 4, because version 2 averaged only within one run. The rule sits in one place so it can be changed if the lab prefers averaging each run first. |
| S-7 | A sample page shows everything about one sample: weights, both sets of air voids, every test and every result. |
| S-8 | If any wheel in an average reads "Max rut", the average rut reads "Max rut" as well, following version 2. It never quietly averages only the better wheels. |

**What counts as tested in the same way.** Two results share an average only when the ageing of their samples and every condition of the test are equal. A condition that was entered counts first. If none was entered, what the machine file says is used to keep results apart, and the group says that it comes from the file. A condition that is missing in one result is never taken to be the same as the one entered in another. Results without any conditions still share an average, with a note that the program cannot tell whether they were tested alike. Ageing goes by the name the sample has now, so a corrected name moves its result at once. Added 2026-12-23 with tasks 37 to 39, as is everything below.

**APA files are grouped by their last reading, not by the planned cycles,** to the nearest hundred, because an APA rut is simply the last reading. A Hamburg rut is always the one at 20,000 passes, so its last pass does not separate results. An estimated one is marked and has the measured rut beside it, and a note says so when the estimate is lower than what was already measured, because that makes the average too low.

**A wheel test file with both aged and unaged samples has no average here.** Which sample was under which wheel is not recorded (M-4), so nobody can say which rut belongs to an aged sample. Its own results stay in the table.

**Leaving out is done for one result:** a sample, or one wheel of a file. The reason is saved with the name and the time, and can be changed. Leaving out, changing the reason and putting back are all in the history. The saved result never changes. A file that could not be calculated is not in the average anyway, and says so. The air voids of a wheel test count once for each file, not once for each wheel.

**The reasons are stored in a table of their own.** An existing library gets that empty table the first time it is opened, after a copy of it is made. Nothing that was saved before is changed.

**Every curve has a colour and, after eight, a dash.** Eight colours that differ for every kind of colour vision are used in a fixed order, and the ninth curve is the first colour in dashes. A curve keeps its colour when it is left out, hidden or moved to another group.

Dynamic Modulus compares its specimens on its own page, at every temperature and frequency, and side by side links to it.

**The sample page** shows a sample with the compacted one it was cut from and everything else that was cut from it, so the air voids before and after cutting are always together. Under that are its tests, with every result, chart and correction, as on the page of the mix. The page of a compacted sample also shows the tests on what was cut from it. For a wheel test it says that the results are of every wheel, because which sample was under which wheel is not recorded (M-4). A sample's name opens its page in the table of samples and in a search. In a table of results, choosing the row shows the link. Added 2026-12-24 with task 41.

### 5.4a Reports

Added 2026-12-24 with tasks 43 to 46. They are made on the Reports page of a mix.

**Each test has version 3's report,** in Excel, PDF, CSV or as a picture of its charts. The samples are chosen first. APA, Hamburg and Beam Fatigue reports are about one file, and a Dynamic Modulus report is about one master curve, as in version 3. If not every sample of a group is chosen, the report says which ones are missing, so its average is not taken for the one over all of them.

**The report of a whole mix is new.** It has a summary with the main result of each group, every sample with its weights and air voids, each test with its averages, curves and trend lines, and each Dynamic Modulus test with all its master curves. Its averages and trend lines are the ones on the side by side page. It is available in Excel and PDF.

**Nothing is calculated for a report.** Values are the saved results, and averages come from the function that is used everywhere (C-6). Each machine file is calculated again to draw its curve. If that no longer gives the saved numbers, there is no report and the program says why. In Excel the averages are formulas over the rows above them, except where Excel would give something else: an average that reads "Max rut", and the air voids of a wheel test, which count once for each file.

**Excel shows every word and curve.** The charts in the Excel report of a test have the colors of the PDF, their titles are beside the numbers of the axes, and a row is as high as its words need. Only the look differs from version 3's, never a cell or a number.

**A finished report is a new file each time,** in the folder `exports` beside the mixes, and is never written over. It can be opened from the program or downloaded. The date and the technician are typed for each report and are not kept.

**Every report has an ID,** such as `20261224-130509-3F9A1C`. It is in the name of the file, in the notes, and at the bottom of every PDF page. The first part is when the report was made. The last six characters are worked out from the results themselves, so every report of the same results ends the same, and a changed result gives a different ending. A CSV file or a picture has no audit pages, but its ID leads to the Excel or PDF report of the same samples.

**Excel and PDF reports end with audit pages,** as one more sheet or as pages after the report. The report in front of them is version 3's, unchanged except for the note with the ID and, in a PDF, the ID and page numbers at the bottom. The audit pages list for each machine file:

- Its name, its fingerprint, who loaded it and when
- How it is read: the template, and the column, unit and sign of each reading
- The samples, the air voids, how those were entered and every correction to them
- The sizes and conditions that were entered, and those that the file itself gives
- What was chosen by hand, and what was left out and why
- Who calculated it, when, and with which program, calculation files and libraries
- Every saved value and average before rounding
- Every change since it was first calculated, with who, when, and the main result before and after
- The calculation decisions behind it, such as D-3. Each is explained once at the end. A test keeps that list complete against `docs/calculation-decisions.md`

SCB strength is saved but is in no report, because its number does not fit its unit (D-11). Making a report is not written in the mix's history.

### 5.4b A mix as one file

Added 2026-12-24 with task 47. "Save as one file" is on the page of a mix, and "Open a mix file" is on the Mixes page.

**The file holds everything the library has about one mix:** its details, samples, results, what was left out and why, the whole history, and every machine file that a result was ever made from. What was corrected or removed is in it too, because the history would not be complete without it. The screen says so, because whoever gets the file can see all of that. Settings, the logo and the lab's own list of templates stay on the computer. Each result already has its own copy of the template it was read with.

**Its name ends with .raatmix.** It is a zip that can be opened without RAAT-Pack: `mix.json` has the data, `files/` has the machine files, and `fingerprint.txt` is the fingerprint of `mix.json`. It is saved in `exports`, beside the reports, and is never written over.

**Every part is checked before anything is saved.** The file has to be whole, every fingerprint has to match, and the mix is first put into a temporary library and shown from there. If anything is wrong, the program says what, and nothing on the computer changes. A file from an older version 4 is brought up to date. A file from a newer one is refused. A mix with a stored machine file that is missing or damaged cannot be saved as one file, because it could not give the same results.

**A mix that is already on the computer is never replaced.** The program says whether the file is the same, newer or older, or whether both were changed. The file can then be opened as a second copy, which is a mix of its own. Taking over only the changes from a newer file is not part of this version.

The fingerprints show damage and careless changes. They do not prove who made the file.

### 5.4c Recheck

Added 2026-12-24 with task 48. "Recheck" is on the page of a mix.

**Every saved result is calculated again** from its stored machine file and its saved inputs, and every number is compared with the one on record. That includes the results from before a correction and those of files that were removed, because the history and the reports refer to them. For a wheel test, the average air voids of its samples are worked out again too.

**Nothing is saved or changed,** not even in the history, so a recheck can be done at any time.

| Answer | When |
|---|---|
| Same | Every number is the same, to the last digit |
| Same, except for the last digits | No number is off by more than one part in a million. The largest difference is shown. This is normal between kinds of computers, and a warning on the same kind |
| Different | A number is off by more than that, is missing or extra, or the result could be calculated then and not now, or the other way round |
| Not checked | A stored machine file is missing or damaged, or the calculation stopped. The file is named, and the other results are still checked |

**Every difference is named,** with the number on record, the number now and the size of the difference. For one result the 50 largest are listed, and the rest are counted.

**The calculation files are checked as well.** If they are not the approved ones, the answer proves nothing, and the screen says so.

What it cannot check is what was typed or pasted, such as weights, sizes and air voids, because no machine file has it. It also compares numbers only, not the wording of notes and warnings.

### 5.4d Comparing mixes

Added 2026-12-26 with task 54. "Compare mixes" is on the Mixes page, and side by side links to it. Any number of mixes can be chosen.

**No number is new.** Every average, standard deviation and COV is the one that the mix has side by side. Nothing is worked out between two mixes: no difference, no percentage, no order and no verdict.

**Averages stand next to each other only when it is known that the samples were tested in the same way.** The ageing and every condition of the test have to be equal, and every condition has to be entered. This is stricter than within one mix, where results without conditions still share an average with a note, because two mixes were often tested for different projects. How far an APA test went comes from its file, as side by side. What a machine file says about another condition is never used in place of what was not entered.

**What cannot be compared is listed below, with the reason:** a condition that was not entered, no sample chosen so that the ageing is not known, aged and unaged samples in one file, every result left out, no file that could be calculated, or no other chosen mix with results from the same conditions. Dynamic Modulus is listed there too, because its tests are not compared yet.

**Air voids are beside every average,** and a note says when the average air voids of the mixes are further apart than the limit for air voids in the settings (0.5 percentage points). It goes by the lowest and the highest, names both, and appears above the limit and not on it. A mix without air voids is named. For Cold SCB, a note says when the fitted tail is counted in one mix and not in another. The notes that each mix has side by side are repeated with its name. The rules are in `added/mix_compare.py`.

**The sample numbers are always there.** Each average names the samples it is over and those that are not in it, and "Show each one" gives the air voids and results of every sample or wheel. A chart has one result of every sample against its air voids. Each mix has its own colour and shape, and keeps them when another mix is taken away. No line is drawn.

**The stored files are checked again,** and "Check ... before using its average" stands above the table with the same doubts as in a mix report: a wrong template, sizes or conditions that the file says otherwise, a sample that was changed later, or other numbers than the saved ones. If that check itself fails, the page says so.

Example mixes are marked in every list, table and chart. There is no report of a comparison yet.

### 5.5 Notes and warnings
Warnings point something out. They never say pass or fail, and never change a number. The limits below are in the settings, except those for Dynamic Modulus, which are version 2's.

- Air voids missing, or more than 0.5 percentage points away from the group's average (can be changed). The same limit is used between the averages of mixes that are compared (5.4d)
- Scatter (COV) above 15% (can be changed for each test)
- A result estimated beyond the end of the test
- A Hamburg rut that is estimated to be lower than the rut that was already measured, with both numbers. Shown before saving, on the page of the mix, side by side and in every report. Only for tests that stopped early. Approved by the user 2026-12-25. See D-2 in the decision log
- An inflection point or slope that needs a manual pick
- A Cold SCB sample whose tail could not be fitted, so its fracture energy is without one
- A file whose highest load is its very first reading, which usually means the wrong file template. Shown before saving and beside a saved result. Approved by the user 2026-12-23. It does not catch wrong units or wrong dimensions
- A file whose own column headings or units say something else than its file template, such as a column called "Time" that is read as the displacement, or a load in N that is read as kN. Shown before saving, beside a saved result and in every report. Approved by the user 2026-12-25. It only works for headings and units it knows, and says nothing about the others. The rules are in `library/headings.py`
- A Hamburg file loaded as APA, or the other way round, going by the headings in the file. A Hamburg file read as APA gives ruts that look right but are not. Shown before saving and beside a saved result. Added 2026-12-23 with task 31
- A Dynamic Modulus fit with R² below 0.95, or COV above 13%
- Dynamic Modulus readings that are not used, because the file with the most frequencies has none at that frequency. Versions 2 and 3 leave them out without a word. Added 2026-12-23 with task 32
- A pasted air void that does not match its weights

The two limits work like this. A note appears when a value is more than the limit, not when it is exactly on it. Air voids are compared with the average of the results that count in their own group. For a result that is negative, such as a slope, the size of the COV counts. A result that is left out is not looked at. The value that is meant is also marked in the table. All of these rules are in `added/notes.py`. Added 2026-12-24 with task 40.

**On the first page of a mix report,** an average has "See below" beside it when one of its results is doubtful, and the reasons are listed under the table: a doubtful template or a wheel file of another test, sizes or conditions that differ from what the file says, a file that could not be calculated, an estimated rut that is lower than what was already measured, a point that still has to be chosen, a sample that was changed after the result was saved, and the Dynamic Modulus warnings. Each is said once, with every sample it is about. Results that are left out are not looked at. A wide scatter is not repeated there, because the COV is already in the table. Approved by the user 2026-12-25.

### 5.6 Estimates at untested conditions
- **Dynamic Modulus:** the existing master curves.
- **Air voids (new in v4):** a straight-line fit through samples of one mix, one test and one set of conditions. It needs at least three samples covering a wide enough range, works only inside the tested range, and shows its equation and R².

**When there is a line** (added 2026-12-24 with task 42; the lab can change the first two numbers, which are at the top of `added/trend.py`):

- At least three samples with *different* air voids. A straight line always fits the averages of two, so it would say nothing.
- At least 1 percentage point between the lowest and highest. Samples made to one target, such as 7.0 ± 0.5 %, can be that far apart by chance. No standard was found that gives this number. It is a choice.
- The groups are those of side by side. Results that are left out, failed or without air voids are not used. If any wheel reads "Max rut", there is no rut line, for the reason in S-8.
- In a wheel test each wheel is one point, at the average air voids of its file.

When one of these is not met, the screen says which instead of drawing a line. The formulas are those of Excel's SLOPE, INTERCEPT and RSQ, so a line can be checked in a sheet. R² says how close the results are to the line, and not that air voids are the cause.

No other estimates are made.

## 6. Pasting the air void table

The lab uses one table for compacted and cut samples. Its ten columns, in order:

| # | Heading in the lab's table | What it holds |
|---|---|---|
| 1 | Sample Type | A height such as 115 for compacted samples, or a test such as SCB/DCT for cut ones. LTOA in front marks aged samples. |
| 2 | Sample ID | The sample number |
| 3 | Wt in Air (grams) | Dry weight, A |
| 4 | Wt in Water (grams) | Weight in water, C |
| 5 | SSD Water (grams) | Surface-dry weight, B. The calculation confirms it is used as the surface-dry weight in air. |
| 6 | Water Temp (°C) | Water temperature |
| 7 | Correction (k) Factor | Correction for water temperature |
| 8 | Specific Gravity (first) | Bulk specific gravity, Gmb |
| 9 | Specific Gravity (second) | Maximum specific gravity, Gmm |
| 10 | Air Voids (%) | Air voids |

| ID | Requirement |
|---|---|
| P-1 | Copying just the table in Excel and pasting it fills the grid. Where the table sat on the sheet does not matter, and it works with or without the heading rows. |
| P-2 | One layout covers compacted and cut samples, together or separately. The program suggests which is which from the sample type, and the engineer confirms. A mix can hold several pasted tables. Each one goes into the open tab, and a paste can be undone right after it is saved. |
| P-3 | A preview shows how each column and row was read. Nothing is saved until the engineer confirms. |
| P-4 | All ten columns are kept. Columns to the right of Air Voids (VMA, VFA, effective asphalt) are kept if they hold values and ignored if they are empty or show `#DIV/0!`. |
| P-5 | Problem rows are marked and explained: no sample number, a sample already in the mix, text where a number belongs. Empty rows and the Ave, Std Dev, Max, Min and Range rows are left out, and the preview says so. The program never guesses or silently skips a row. |
| P-6 | Rows can also be typed by hand, and any field of a saved sample can be edited: its tab, type, number, compacted or cut, every value, and any columns beside the table. Each edit records the old value, new value, person and time, and the pasted text is kept unchanged. Editing a weight never changes the specific gravity or air voids by itself. The screen shows what the weights give, and the engineer can choose to use it. A sample can also be removed, and the record keeps every value it had. |
| P-7 | Specific gravity and air voids are recalculated from the weights, and any mismatch is flagged. The pasted value is still the one used. |
| P-8 | A blank sample type means the same type as the row above, which is how the lab fills in the table. The preview shows the type it filled in. |

**The check in P-7 (new in v4)**

- Bulk specific gravity: Gmb = k × A ÷ (B − C) ([AASHTO T 166, WSDOT edition](https://wsdot.com/publications/manuals/fulltext/M46-01/t166.pdf); k as in the lab's table)
- Air voids: 100 × (1 − Gmb ÷ Gmm). This is the same relationship version 2 uses in Dynamic Modulus, and the lab's sheet cites AASHTO T 269 for it.

This was tried on a real table of 19 samples. Every specific gravity and air void matched the sheet at the precision shown. Leaving out k gave wrong values for 4 of the 19.

Excel normally pastes numbers as displayed, not with their hidden decimals, so small differences are expected. The allowance is a setting that starts at 0.1 percentage points.

**Averages.** The summary under the lab's table combines every row: compacted and cut, aged and unaged. Version 4 averages each sample type separately instead.

## 7. Technical details

### Stack
The same as version 3, so its code carries over:

- **Calculations and server:** Python 3.12, NumPy 2.5.4, SciPy 1.18.1, FastAPI 0.150.0, pydantic 2.14.1, openpyxl 3.1.5, matplotlib 3.11.2, all pinned exactly
- **Storage:** SQLite, which is built into Python, plus a folder of original machine files
- **Screens:** React 18, TypeScript 5, Vite 5, Plotly
- **Desktop app:** PyInstaller 6.22.3 and pywebview 6.2.1 for Windows and Mac
- **New, for testing only:** Vitest and Playwright. Version 3 has no automated tests of its screens.

The program runs entirely on the engineer's computer. Nothing is sent over the internet.

### Commands
These are the commands version 4 will provide.

```bash
# from RAATPackv4/backend
python -m pip install -r requirements.lock && python -m pip install -e . --no-deps
python -m pytest -q                                      # all tests
python -m pytest -q tests/engine                         # calculations only
python -m scripts.verify_engine                          # readable v2 / v3 / v4 comparison table
python -m scripts.lock_engine F-1                         # lock the calculation files again after an approved change
python -m uvicorn raatpack4.api.app:app --port 8766      # version 3 uses 8765, so both can run

# from RAATPackv4/frontend
npm ci
npm run dev
npm run build
npm test                                                 # screen logic
npm run test:e2e                                         # the full workflow in a real browser

# desktop builds
./build/build_mac.sh                                     # makes and checks build/dist/RAATPack4.app
python build/check_app.py PROGRAM                        # does a packaged program calculate the same as the project?
RAATPACK4_APP=PROGRAM npx playwright test                # from frontend: the full workflow in the packaged program
powershell -ExecutionPolicy Bypass -File build\build_windows.ps1     # on Windows: build\dist\RAATPack4-Setup.exe. Needs Inno Setup 6. GitHub does this: release-v4.yml
```

### Folders

```
RAATPackv4/
  SPEC.md
  docs/intent/                    what was agreed
  docs/calculation-decisions.md   every approved calculation decision
  backend/raatpack4/engine/       LOCKED: equations, numerics, readers
  backend/raatpack4/added/        calculations new in version 4
  backend/raatpack4/library/      mixes, samples, history, saving
  backend/raatpack4/paste/        reading pasted tables
  backend/raatpack4/reports/      Excel, PDF, CSV, PNG, audit pages
  backend/raatpack4/api/          connects the screens to the rest
  backend/tests/engine/           comparisons with versions 2 and 3
  matlab-check/                   runs the original MATLAB calculations for comparison
  frontend/src/                   screens
  example-data/                   made-up mixes only
  build/                          Windows and Mac packaging
```

Version 4 keeps its data in its own folder on the computer, so installing it cannot affect version 3.

### The packaged program
Added 2026-12-25 with task 51. Someone opens it with a double click. It has its own window, brings its own Python and libraries, and needs no internet.

- **It calculates with the approved files themselves.** They stay readable files inside the program, and it runs from them. So a recheck compares what really calculates with the approved fingerprints.
- **It has to match the project to the last digit.** `build/check_app.py` calculates every kind of test in both and stops the build if one number differs.
- **It uses the same saved mixes** as version 4 started from the project, in the same folder. A program that is older than the saved mixes leaves them alone and says so.
- **The Mac app is for macOS 14 or newer on Apple processors.** It is not signed by a registered developer. Another Mac blocks it the first time, until someone allows it under System Settings > Privacy & Security > Open Anyway.
- **The Windows program is for Windows 10 and 11, 64-bit** (task 52). People get one file, `RAATPack4-Setup.exe`. It installs for the person who opens it, without an administrator password, and puts RAAT-Pack 4 on the desktop and in the Start menu. A newer one replaces the program and leaves the mixes alone, and so does removing it under Settings > Apps. GitHub makes it, compares it with the project, and installs, opens, updates and removes it on Windows Server 2022, Windows Server 2025 and Windows 11. It is not signed either, so Windows may ask for More info > Run anyway. Its window needs Edge WebView2, which Windows 11 has and nearly every Windows 10. Without it, version 4 opens in the browser. The window opens at 1440 x 920, and fills the screen where that does not fit.
- **Both read files as UTF-8,** so a machine file with unusual letters is read the same on both.
- **Tags for version 4 start with `raatpack4-v`.** Tags that start with `v` publish version 3. A version 4 release is not marked "latest", because that is where the lab finds version 3.

### Code style
Names say what a value is and carry its unit. New formulas cite their source.

```python
def bulk_specific_gravity(dry_g: float, surface_dry_g: float, in_water_g: float, k: float) -> float:
    """Gmb = k * A / (B - C). AASHTO T 166; k corrects for water temperature."""
    displaced_g = surface_dry_g - in_water_g
    if displaced_g <= 0:
        raise SampleDataError("The surface-dry weight must be larger than the weight in water.")
    return k * dry_g / displaced_g
```

Error messages say what is wrong and what to do about it, in words a technician would use.

### Testing

| Level | What it covers |
|---|---|
| Engine | C-2 to C-4: full-precision match with version 3, match with version 2 reports, file fingerprints |
| Corrections | One test per item in 2.2, written before the fix and seen to fail first |
| New calculations | Worked by hand on paper, with the working kept in the test |
| Pasting | Real table layouts, blank rows, repeated numbers, text in number columns, 1 to 50 rows |
| Saving | Save, close, reopen, move to another folder, recheck |
| Screens | The whole workflow in a browser: paste, cut, load, compare, export |
| Reports | Every number in an export equals the stored result, rounded |

All tests run on Windows and Mac before a release.

## 8. Boundaries

**Always**
- Run the engine tests before and after any change
- Show the sample number beside every value
- Label example data as example data on screen and in exports
- Write the test first when fixing a calculation

**Ask first**
- Any change to a locked calculation file
- Changing the version of a maths library
- Adding a new calculation, warning limit or dependency
- Changing how saved mixes are stored once real ones exist

**Never**
- Change a version 2 result without a logged decision
- Weaken, skip or delete an engine test to make it pass
- Add new client names, client data or passwords to the repository. The sample files already there may stay and may be used in tests. The version 2 login is not carried over.
- Edit version 2 or version 3 as part of this work. *One exception, asked for by the user on 2026-12-28: version 3.0.1 corrects F-1 and F-6, because the lab uses version 3 for reports today. F-2, F-3, F-5 and F-7 are still in it.*

## 9. How we know it is done

1. Version 4 matches version 3 at full precision on every sample file, before the corrections in 2.2.
2. Every version 2 report value is reproduced within the existing tolerances, after them.
3. Changing one character in a locked file makes the tests fail.
4. A 10-sample table goes from Excel to saved in under a minute, without typing an air void.
5. From a sample number, an engineer reaches all of that sample's data in two clicks or fewer.
6. Three Hamburg runs and four APA runs of one mix can be seen individually and averaged on one screen.
7. A Hamburg test that stopped early never shows an estimated rut without a label, on screen or in any export.
8. A saved mix opens on a second computer without the original files, and "Recheck" confirms every number.
9. Every number in an exported report can be traced to its file, inputs and calculation version from the audit page.
10. Someone at the lab who has not seen version 4 completes the workflow with the example data, without help.

## 10. Left for later

| Idea | Why it waits |
|---|---|
| Which sample sat under which wheel | Not certain the lab needs it. Saved mixes leave room for it (M-4). |
| Overlay Tester results | The lab's table includes Overlay samples, but versions 2 and 3 have no Overlay calculation. Those samples are recorded without test results. |
| APA and HT-IDT cross-check | The Rutgers trend line is published as a chart without its equation. Needs the lab's data. |
| Reference limits by mix type | Needs the current specifications. Would be shown as reference lines, not verdicts. |
| Shared library for several people at once | Syncing a live database through Dropbox can corrupt it. Mix files can be shared safely meanwhile. |
| Opening version 3 sessions | They store file locations, not data. |
| High water absorption warning | The T 166 limit needs confirming with the lab. |
| Reading conditions from every machine file | The sample files that have these fields often leave them blank. |

## 11. Questions

### Answered on 2026-12-23

| Question | Answer |
|---|---|
| Can version 2 still be run? | No, not anywhere. See 2.5 for the replacement. |
| What does the air void table look like? | One table for compacted and cut samples, now in section 6 |
| Is the cut and not-cut list right? | Yes |
| Should each wheel count equally in averages? | Yes for now; may change |
| Are the working behaviours D-1 to D-8 acceptable? | Yes |
| Are `.dat` files still used? | Yes |
| Should F-6 and F-7 be corrected in version 4? | Yes |
| With one Dynamic Modulus replicate, print a standard deviation of 0 like version 2, or leave it blank (F-8)? | Leave it blank |
| When should notes appear? | 0.5 percentage points of air voids and 15% COV, as assumptions |
| May the lab's sample files stay in the public repository? | Yes |

### Still open

None of these stop the first phase.

| # | Question | Who | What happens until it is answered |
|---|---|---|---|
| 1 | Can you run the MATLAB check in 2.5 with a free MathWorks account? | You | Those cases stay marked "matched by reading the code only" |
| 2 | A real `.dat` file for each test that produces them, and the other files listed under "What we need from the lab team" in the [plan](tasks/plan.md) | You, lab | Built from the version 2 code and marked as untested |
| 3 | Does LTOA mean long-term oven aged, and does a cut piece keep its parent's number? | You, lab | Assumed yes to both; the engineer confirms every link |
| 4 | Who at the lab signs off D-1 to D-11? (D-10 and D-11 were found later and are in `docs/calculation-decisions.md`) | Lab | They are recorded as working behaviour, not as signed off |
