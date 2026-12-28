# Task list: RAAT-Pack 4

Built from [SPEC.md](../SPEC.md) and explained in [plan.md](plan.md). Work goes top to bottom. Paths are inside `RAATPackv4/` unless noted.

**Every task also has to meet these before it is ticked off:**

- The calculation tests pass: `python -m pytest -q tests/engine`
- If screens changed, `npm run build` succeeds
- Versions 2 and 3 are unchanged
- No client data was added to the project

## Phase 1. Trusted calculations

Version 4 gives version 3's numbers exactly, then version 2's where they differ. No screens yet.

### Task 1: Set up the version 4 project

Create the empty program with exact library versions, so results cannot shift because a library changed.

**Done when**

- [x] Installing from `requirements.lock` gives the exact versions named in the spec
- [x] The empty test suite runs
- [x] Build output and saved data are ignored by git

**Check by**

- [x] `python -m pytest -q` runs
- [x] `git status` shows no build output

**Needs:** None  
**Files:** `backend/pyproject.toml`, `backend/requirements.lock`, `backend/raatpack4/__init__.py`, `backend/tests/conftest.py`, `.gitignore` (repository root)  
**Size:** M  
**Covers:** C-5

### Task 2: Copy version 3's calculation files unchanged

Copy the equations, numerics, file readers, list of tests and 23 built-in templates into `engine/`. Nothing in them is edited.

**Done when**

- [x] Every copied file is identical, byte for byte, to its version 3 original
- [x] The copied files load without needing anything else from version 3

**Check by**

- [x] `python -m pytest -q tests/engine/test_copied_files.py`

**Needs:** Task 1  
**Files:** `backend/raatpack4/engine/equations/*`, `backend/raatpack4/engine/numerics/matlab.py`, `backend/raatpack4/engine/io/*`, `backend/raatpack4/engine/modules/registry.py`, `backend/data/templates/*`, `backend/tests/engine/test_copied_files.py`  
**Size:** M (copying, plus one test)  
**Covers:** C-1

### Task 3: Bring in the stray calculation steps for nine tests

Version 3 keeps some steps, such as trimming and choosing which inputs go where, in its server code. Move them into `engine/`.

**Done when**

- [x] One function takes a machine file, its inputs and any picks, and returns the full result
- [x] It does not depend on any screen or server code
- [x] The trimming step in the report code uses the same function

**Check by**

- [x] `python -m pytest -q tests/engine/test_run.py`

**Needs:** Task 2  
**Files:** `backend/raatpack4/engine/run.py`, `backend/tests/engine/test_run.py`  
**Size:** S  
**Covers:** C-1a

### Task 4: Bring in the stray calculation steps for Dynamic Modulus

The same move for Dynamic Modulus, including the Hirsch frequency conversion and all six master-curve methods.

**Done when**

- [x] All six methods run from one function with no server code
- [x] The rad/s to Hz conversion is inside `engine/`

**Check by**

- [x] `python -m pytest -q tests/engine/test_run_dm.py`

**Needs:** Task 2  
**Files:** `backend/raatpack4/engine/run_dm.py`, `backend/tests/engine/test_run_dm.py`  
**Size:** M  
**Covers:** C-1a

### Task 5: Bring in the lines drawn on charts

Version 3 works out some chart lines, such as fitted slopes and tails, in its server code. Move that into `engine/` so charts and reports always agree with the results.

**Done when**

- [x] Every fitted line, marker and shaded area comes from one place
- [x] Both the screens and the reports can use it

**Check by**

- [x] `python -m pytest -q tests/engine/test_charts.py`

**Needs:** Task 3  
**Files:** `backend/raatpack4/engine/charts.py`, `backend/tests/engine/test_charts.py`  
**Size:** S  
**Covers:** C-1a

### Task 6: Prove version 4 matches version 3 exactly

Run every sample file through both versions on the same computer and compare every number at full precision.

**Done when**

- [x] Every result, chart line, average, standard deviation and COV matches exactly, with no tolerance, for all ten tests
- [x] Manual picks, trims, Cold SCB tail choices and early-stopped Hamburg files are included
- [x] `verify_engine` prints a table a person can read

**Check by**

- [x] `python -m pytest -q tests/engine/test_matches_v3.py`
- [x] `python -m scripts.verify_engine`

**Needs:** Tasks 3, 4, 5  
**Files:** `backend/tests/engine/test_matches_v3.py`, `backend/scripts/verify_engine.py`  
**Size:** M  
**Covers:** C-2

### Task 7: Carry over version 3's calculation tests

Bring across the values printed in the version 2 reports, with the same tolerances, and version 3's other calculation tests.

**Done when**

- [x] Every version 2 value on the list is checked, with none skipped
- [x] Version 3's tests for edge cases pass as well
- [x] No tolerance is wider than in version 3

**Check by**

- [x] `python -m pytest -q tests/engine`

**Needs:** Tasks 3, 4  
**Files:** `backend/tests/engine/test_v2_reports.py`, `backend/tests/engine/v2_values.json`, `backend/tests/engine/test_v2_statistics.py`, `backend/tests/engine/v2_statistics.json`, `backend/tests/engine/test_edge_cases.py`  
**Size:** S  
**Covers:** C-3

### Task 8: Lock the calculation files

Record a fingerprint of each file, start the decision log, and run the checks automatically on GitHub.

**Done when**

- [x] Changing one character in any locked file makes the tests fail and names the file
- [x] The decision log lists D-1 to D-9, F-1 to F-7 and every case matched by reading only
- [x] The checks are set to run on Mac, Windows and Linux (they first run when this is pushed to GitHub; only the Mac has been tried so far)

**Check by**

- [x] Change one character, see the test fail, then restore it
- [x] `python -m pytest -q tests/engine`

**Needs:** Tasks 6, 7  
**Files:** `backend/raatpack4/engine/fingerprints.json`, `backend/tests/engine/test_locked.py`, `backend/scripts/lock_engine.py`, `docs/calculation-decisions.md`, `.github/workflows/tests-v4.yml` (repository root)  
**Size:** M  
**Covers:** C-4, R-3

### Checkpoint A: the copy is exact

- [x] Version 4 equals version 3 on every sample file
- [x] The version 2 report values pass
- [ ] You have looked at the comparison table

### Task 9: Correct F-1: Hamburg "Max rut"

Restore version 2's wording for ruts outside 0 to 20 mm. The measured rut and last pass are returned alongside it.

**Done when**

- [x] A wheel follows version 2's rule, including its left-wheel check (D-1)
- [x] The average reads "Max rut" when either wheel does (D-9)
- [x] A result estimated past the end of the test is marked, with the measured rut beside it (D-2)

**Check by**

- [x] The new test fails first, then passes
- [x] Only Hamburg results change in `verify_engine`

**Needs:** Task 8  
**Files:** `backend/raatpack4/engine/equations/hamburg.py`, `backend/tests/engine/test_f1_max_rut.py`, `docs/calculation-decisions.md`, `backend/raatpack4/engine/fingerprints.json`  
**Size:** M  
**Covers:** F-1, D-1, D-2, D-9

### Task 10: Correct F-2: rounding of target temperatures

Use MATLAB's rounding for Dynamic Modulus target temperatures. Version 3 already contains that function and just does not use it here.

**Done when**

- [x] 2.5, 12.5 and 22.5 °C give 37, 55 and 73 °F
- [x] No sample file result changes

**Check by**

- [x] The new test fails first, then passes

**Needs:** Task 8  
**Files:** `backend/raatpack4/engine/equations/dynamic_modulus.py`, `backend/tests/engine/test_f2_rounding.py`, `docs/calculation-decisions.md`, `backend/raatpack4/engine/fingerprints.json`  
**Size:** S  
**Covers:** F-2

### Task 11: Correct F-3: Cold SCB time at peak

Use the last point when the peak load occurs more than once, as version 2 does.

**Done when**

- [x] A curve with a repeated peak returns the last time
- [x] Any sample result that changes is listed in the log

**Check by**

- [x] The new test fails first, then passes

**Needs:** Task 8  
**Files:** `backend/raatpack4/engine/equations/cold_scb.py`, `backend/tests/engine/test_f3_peak.py`, `docs/calculation-decisions.md`, `backend/raatpack4/engine/fingerprints.json`  
**Size:** S  
**Covers:** F-3

### Task 12: Correct F-4: open `.dat` files

Add version 2's four fixed `.dat` layouts to a new reader inside `engine/`.

**Done when**

- [x] Each layout applies version 2's signs, offsets and units
- [x] A file that does not fit gives a clear message instead of a wrong curve
- [x] Marked as untested against real files until samples arrive

**Check by**

- [x] `python -m pytest -q tests/engine/test_f4_dat.py`
- [ ] Later: the lab's own `.dat` files

**Needs:** Task 8  
**Files:** `backend/raatpack4/engine/io/dat.py`, `backend/tests/engine/test_f4_dat.py`, `docs/calculation-decisions.md`  
**Size:** M  
**Covers:** F-4

### Tasks 12a and 12b: Correct F-6 and F-7 (approved 2026-12-23)

Found while copying the calculations. Both are explained in the [decision log](../docs/calculation-decisions.md).

**Done when**

- [x] F-6: a blank Dynamic Modulus temperature is ignored, as in version 2, and a full set of files gives the same result as before
- [x] F-7: APA wheel lines are drawn against their own cycles, and an absent wheel has no line

**Check by**

- [x] Each new test fails first, then passes

**Needs:** Task 8, and your approval  
**Files:** `backend/raatpack4/engine/equations/dynamic_modulus.py`, `backend/raatpack4/engine/run_dm.py`, `backend/raatpack4/engine/charts.py`, `backend/tests/engine/test_f6_missing_file.py`, `backend/tests/engine/test_f7_apa_lines.py`, `docs/calculation-decisions.md`, `backend/raatpack4/engine/fingerprints.json`  
**Size:** S  
**Covers:** F-6, F-7

### Checkpoint B: corrections

- [x] Each correction has its own test and log entry
- [x] Nothing changed except what the corrections describe

### Task 13: Package the original MATLAB calculations for nine tests

Prepare a folder that runs the original, unedited calculation files on the sample files and saves the results. **You then run it** in MATLAB Online.

**Done when**

- [x] The original files are identical to those in `RAATPack_v2`
- [ ] One command runs everything and writes one results file (written, not yet run in MATLAB)
- [x] Instructions fit on one page and assume no MATLAB knowledge

**Check by**

- [ ] You run it and send back the results file

**Needs:** Task 6  
**Files:** `matlab-check/run_nine_tests.m`, `matlab-check/make_inputs.py`, `matlab-check/README.md`  
**Size:** M  
**Covers:** R-1

### Task 14: Package the original Dynamic Modulus calculation

Lift the calculation out of version 2's screen code and run it the same way.

**Done when**

- [x] The README lists exactly which lines were taken
- [ ] All six methods write their results (written, not yet run in MATLAB)

**Check by**

- [ ] You run it and send back the results file

**Needs:** Task 13  
**Files:** `matlab-check/run_dynamic_modulus.m`, `matlab-check/README.md`  
**Size:** M  
**Covers:** R-2

### Task 15: Turn the MATLAB results into permanent tests

Compare version 4 with the real MATLAB output, and with any old version 2 reports the lab sends, and record every difference.

**Done when**

- [ ] Every case MATLAB ran, and every old report with its raw file, is a permanent test
- [ ] Differences are logged and shown to you, never adjusted away
- [ ] Checked cases lose their "reading only" mark

**Check by**

- [ ] `python -m pytest -q tests/engine/test_matches_matlab.py`

**Needs:** Tasks 13, 14, plus your MATLAB results  
**Files:** `backend/tests/engine/test_matches_matlab.py`, `backend/tests/engine/matlab_results.json`, `docs/calculation-decisions.md`  
**Size:** S  
**Covers:** R-1, R-3, D-3, D-4, D-5, D-6, D-8

### Checkpoint C: the calculations are settled

- [ ] You have reviewed the decision log
- [ ] Any MATLAB difference has been discussed. If the results are not back yet, building continues and this stays open

## Phase 2. A mix and its samples

An engineer can create a mix, paste the lab's table and find it all again later.

### Task 16: Set up the screens

Start the version 4 screens from version 3's look, charts, messages and file drop area, and add the tools that test screens.

**Done when**

- [x] An empty home page opens and talks to the version 4 server
- [x] Versions 3 and 4 can run at the same time
- [x] One screen test runs in a real browser

**Check by**

- [x] `npm run build`
- [x] `npm test`
- [x] `npm run test:e2e`

**Needs:** Task 1  
**Files:** `frontend/` (project files copied from version 3), `frontend/src/App.tsx`, `frontend/src/components/` (Chart, Toast, ErrorBoundary, FileDrop), `backend/raatpack4/api/app.py`, `frontend/tests/smoke.spec.ts`  
**Size:** M (mostly copying)  
**Covers:** C-5

### Task 17: Create, list and reopen a mix

The storage for mixes, with the first screens around it, using version 3's look.

**Done when**

- [x] A new mix appears in the list and survives closing the program
- [x] Data is kept apart from version 3's
- [x] The person using the program enters their name once

**Check by**

- [x] `python -m pytest -q tests/library`
- [x] Create a mix, restart, reopen it

**Needs:** Tasks 8, 16  
**Files:** `backend/raatpack4/library/store.py`, `backend/raatpack4/api/mixes.py`, `frontend/src/pages/Mixes.tsx`, `frontend/src/pages/MixPage.tsx`, `backend/tests/library/test_store.py`  
**Size:** M  
**Covers:** M-6

### Task 18: Read the pasted table

Turn copied Excel cells into rows, following the ten-column layout.

**Done when**

- [x] Works with no headings, one heading row, or headings split over two lines
- [x] Blank sample types take the type above; empty and summary rows are listed as left out
- [x] Text in a number column, a missing number or a repeated sample is marked with a reason

**Check by**

- [x] `python -m pytest -q tests/paste` with made-up tables of 1 to 50 rows

**Needs:** Task 1  
**Files:** `backend/raatpack4/paste/table.py`, `backend/tests/paste/test_table.py`  
**Size:** M  
**Covers:** P-1, P-4, P-5, P-8

### Task 19: Check air voids against the weights

The specific gravity and air void check, including the k factor.

**Done when**

- [x] Worked examples by hand, with and without a k of 1
- [x] A mismatch above 0.1 points is flagged and the pasted value is kept
- [x] Impossible weights give a clear message

**Check by**

- [x] `python -m pytest -q tests/added/test_air_voids.py`

**Needs:** Task 1  
**Files:** `backend/raatpack4/added/air_voids.py`, `backend/tests/added/test_air_voids.py`  
**Size:** S  
**Covers:** P-7, C-7

### Task 20: Paste, preview and save samples

The paste screen, from Excel to saved samples.

**Done when**

- [x] The preview shows how every row was read, which rows were left out and why
- [x] Compacted or cut is suggested and can be changed
- [x] Nothing is saved until the engineer confirms

**Check by**

- [x] Screen test: paste 10 rows and save
- [x] Time it: under one minute (done by the screen test; time it by hand with a real table at checkpoint D)

**Needs:** Tasks 17, 18, 19  
**Files:** `backend/raatpack4/library/samples.py`, `backend/raatpack4/api/samples.py`, `frontend/src/components/PasteTable.tsx`, `frontend/src/components/SampleTable.tsx`, `backend/tests/library/test_samples.py`  
**Size:** M  
**Covers:** P-2, P-3, M-1

### Checkpoint D: your table goes in

- [x] You paste a real table on your own computer and every value is right (confirmed 2026-12-23)
- [x] Real client data stays out of the repository

### Task 21: Type and edit samples by hand

Add or correct a row without Excel, keeping a record of each change.

**Done when**

- [x] Every edit records the old value, new value, person and time
- [x] A correction to a pasted value is visible on the sample
- [x] Any field can be edited, including the sample's name
- [x] A row can be added without Excel
- [x] A sample can be removed, and the record keeps its values

**Check by**

- [x] `python -m pytest -q tests/library/test_edits.py`

**Needs:** Task 20  
**Files:** `backend/raatpack4/library/samples.py`, `backend/raatpack4/api/samples.py`, `frontend/src/components/SampleTable.tsx`, `frontend/src/components/EditSample.tsx`, `backend/tests/library/test_edits.py`  
**Size:** M  
**Covers:** P-6, A-3

### Task 21a: A tab for each compaction sheet

Asked for on 2026-12-23. The lab keeps one sheet for each compaction size, and nobody looks at every size at once.

**Done when**

- [x] 62 mm, 115 mm, 170 mm and Beams each have a tab, with compacted and cut samples
- [x] A pasted table goes into the open tab, and the Sample Type stays plain text
- [x] A paste into the wrong tab can be undone, and a sample can be moved to another tab
- [x] Mixes saved before this keep every value, and are copied before they are changed
- [x] The version in daily use is updated

**Check by**

- [x] `python -m pytest -q tests/library/test_tabs.py`
- [x] `npx playwright test samples` in `frontend`

**Needs:** Task 20  
**Files:** `backend/raatpack4/library/store.py`, `labels.py`, `samples.py`, `frontend/src/components/SheetTabs.tsx`, `frontend/src/pages/MixPage.tsx`

### Task 22: Link cut samples to their compacted samples

Suggest the parent from the number and ageing, and let the engineer confirm or change it.

**Done when**

- [x] LTOA SCB/DCT 14 suggests LTOA 115 14, never the unaged 115 14
- [x] No match leaves the link empty, with no error
- [x] One compacted sample can have several cut samples

**Check by**

- [x] `python -m pytest -q tests/library/test_links.py`

**Needs:** Task 20  
**Files:** `backend/raatpack4/library/links.py`, `backend/raatpack4/api/samples.py`, `frontend/src/components/SampleLinks.tsx`, `EditSample.tsx`, `backend/tests/library/test_links.py`, `frontend/tests/links.spec.ts`  
**Size:** M  
**Covers:** M-2

## Phase 3. Running tests

Machine files for all ten tests load, link to samples and keep a full record.

### Task 23: Store machine files and results with their full record

Keep the original file and everything needed to repeat the calculation.

**Done when**

- [x] Every item in A-1 is stored with each result
- [x] Numbers are stored at full precision
- [x] Changing an input adds a new result and keeps the old one

**Check by**

- [x] `python -m pytest -q tests/library/test_runs.py`

**Needs:** Tasks 3, 17  
**Files:** `backend/raatpack4/library/store.py`, `backend/raatpack4/library/runs.py`, `backend/raatpack4/library/files.py`, `backend/raatpack4/library/catalog.py`, `backend/tests/library/test_runs.py`  
**Size:** M  
**Covers:** A-1, A-2, A-3, M-3

### Task 24: Bring in the file templates

Templates tell the program where the data sits in a machine's file. Most tests need one, so they come before the tests.

**Done when**

- [x] Version 3's 23 templates are available, and a copy can be edited, previewed on a file, imported and downloaded
- [x] The four-channel correction rows are labelled by what they really affect

**Check by**

- [x] `python -m pytest -q tests/library/test_templates.py`

**Needs:** Tasks 2, 17  
**Files:** `backend/raatpack4/library/templates.py`, `backend/raatpack4/api/templates.py`, `frontend/src/pages/Templates.tsx`, `frontend/src/components/EditTemplate.tsx`, `backend/tests/library/test_templates.py`, `frontend/tests/templates.spec.ts`  
**Size:** M  
**Covers:** D-5

### Task 25: Load machine files and match them to samples

Drop in files for a test and say which samples they tested.

**Done when**

- [x] Matches are suggested from file names and confirmed by the engineer
- [x] Cut or uncut air voids are used as set for the test, and labelled
- [x] A file that cannot be read stays listed, with the reason in plain words

**Check by**

- [x] Screen test with good, damaged and unmatched files

**Needs:** Tasks 22, 23, 24  
**Files:** `backend/raatpack4/library/match.py`, `backend/raatpack4/api/runs.py`, `frontend/src/pages/AddTest.tsx`, `frontend/src/components/MatchFiles.tsx`, `frontend/tests/load-files.spec.ts`  
**Size:** M  
**Covers:** M-3, M-5, M-6

### Task 26: Show IDEAL-CT results

The first complete test in the new screens. It sets the pattern for the others.

**Done when**

- [x] Dimensions, results and curves appear for several files at once
- [x] A missing dimension is named on the screen
- [x] A file with no sample still runs

**Check by**

- [x] Screen test with the sample files
- [x] Results equal the engine's

**Needs:** Tasks 5, 25  
**Files:** `backend/raatpack4/api/runs.py`, `frontend/src/components/TestCard.tsx`, `frontend/src/components/Results.tsx`, `frontend/src/lib/tests.ts`, `frontend/src/components/EditTest.tsx`, `frontend/tests/results.spec.ts`  
**Size:** M  
**Covers:** M-5, M-6

### Task 27: Add HT-IDT, Bond Strength and Beam Fatigue

These need only their own inputs and charts.

**Done when**

- [x] All three run from start to finish
- [x] Their charts show the same lines as version 3

**Check by**

- [x] Screen tests with the sample files

**Needs:** Task 26  
**Files:** `frontend/src/lib/tests.ts`, `frontend/src/components/TestCard.tsx`, `frontend/tests/results.spec.ts`  
**Size:** S  
**Covers:** M-3

### Task 28: Look at the raw data behind a curve

Version 3 can show the data points it read. Keep that, since it helps people trust a result.

**Done when**

- [x] The points used in the calculation can be viewed for any file
- [x] The original file can be saved back out, unchanged

**Check by**

- [x] Screen test that opens the data for one file

**Needs:** Task 26  
**Files:** `backend/raatpack4/api/runs.py`, `frontend/src/components/RawData.tsx`, `frontend/tests/results.spec.ts`  
**Size:** S  
**Covers:** A-1

### Checkpoint E: first tests working

- [x] You load a real IDEAL-CT file and compare it with version 3

### Task 29: Add SCB with trimming and manual picks

The inflection point can be picked on the chart, as in version 3.

**Done when**

- [x] Trimming and picks give version 3's results
- [x] The pick is stored in the record
- [x] A curve that needs a pick says so

**Check by**

- [x] Screen test that picks a point

**Needs:** Task 26  
**Files:** `backend/raatpack4/library/runs.py`, `backend/raatpack4/library/catalog.py`, `backend/raatpack4/api/runs.py`, `backend/tests/library/test_points.py`, `frontend/src/components/PickPoint.tsx`, `frontend/src/components/TestCard.tsx`, `frontend/tests/scb.spec.ts`  
**Size:** M  
**Covers:** M-3, D-6

### Task 30: Add Cold SCB and DCT

The two tests that read four channels.

**Done when**

- [x] Both run with version 3's templates
- [x] The fitted Cold SCB tail can be included for all, some or no samples, as in version 3
- [x] That choice is stored with the result, because it changes the fracture energy

**Check by**

- [x] Screen tests with the sample files

**Needs:** Task 26  
**Files:** `frontend/src/lib/tests.ts`, `frontend/src/components/TailChoice.tsx`, `backend/raatpack4/library/runs.py`, `frontend/tests/four-channel.spec.ts`, `backend/raatpack4/library/catalog.py`, `backend/tests/library/test_tails.py`, `frontend/src/components/Chart.tsx`  
**Size:** M  
**Covers:** M-3, D-4, A-1

### Task 31: Add Hamburg and APA

The wheel tests. Each run lists its samples, and each wheel has its own result.

**Done when**

- [x] Results appear for each wheel, with the samples used and their average air void
- [x] "Max rut" and "estimated beyond the test" are clearly labelled
- [x] Hamburg slopes can be picked by hand

**Check by**

- [x] Screen tests, including a Hamburg file that stops early

**Needs:** Tasks 9, 26, 29  
**Files:** `backend/raatpack4/library/runs.py`, `backend/raatpack4/library/catalog.py`, `backend/scripts/shorten_hamburg.py`, `backend/tests/library/test_wheels.py`, `frontend/src/components/WheelResults.tsx`, `frontend/src/components/SampleList.tsx`, `frontend/src/components/PickPoint.tsx`, `frontend/src/lib/tests.ts`, `frontend/tests/wheels.spec.ts`  
**Size:** M  
**Covers:** M-4, D-1, D-2

### Checkpoint F: nine tests working

- [ ] Every sample file gives the engine's numbers on screen
- [ ] You try an early-stopped Hamburg file

### Task 32: Save Dynamic Modulus work in the mix

Version 3 loses this work when it closes. Version 4 stores every step. Every save calculates everything again from the stored files and adds a result, so nothing can be left over from earlier inputs.

Found while testing, and fixed for every test, sample and mix: two saves at the same moment, for example from two open windows, both started from the same values, so the second undid the first. Now one save waits for the other, and a connection that only reads cannot write (`backend/raatpack4/library/store.py`, `backend/tests/library/test_overlapping_saves.py`).

**Done when**

- [x] Inputs, files, assignments and curves survive a restart
- [x] Reopened results equal the originals exactly

**Check by**

- [x] `python -m pytest -q tests/library/test_dm.py`

**Needs:** Tasks 4, 23  
**Files:** `backend/raatpack4/library/dm.py`, `backend/raatpack4/api/dm.py`, `backend/tests/library/test_dm.py`, `backend/tests/api/test_dm_requests.py`  
**Size:** M  
**Covers:** M-7

### Task 33: Dynamic Modulus: enter the inputs

Volumetrics, binder and machine files, following version 3's steps.

**Done when**

- [x] All five ways of entering the binder work: PG grade, DSR, penetration, rotational and by hand
- [x] Files are assigned to samples and temperatures, with suggestions
- [x] Air voids, Gmm and Gsb are filled in from the mix where known, and can be changed
- [x] Files are matched to each other by temperature, not by the order they were added, and a missing file is shown as missing (F-6)

**Check by**

- [x] Screen test through the inputs with the sample files

**Needs:** Tasks 10, 32  
**Files:** `frontend/src/pages/DynamicModulus.tsx`, `frontend/src/components/dm/Volumetrics.tsx`, `frontend/src/components/dm/Binder.tsx`, `frontend/src/components/dm/Files.tsx`, `frontend/src/components/dm/DmCard.tsx`, `frontend/src/lib/dm.ts`, `frontend/tests/dm-inputs.spec.ts`  
**Size:** M  
**Covers:** M-3, M-5

### Task 34: Dynamic Modulus: build the master curves

All six methods, the black-space chart and version 2's warnings.

**Done when**

- [x] All six methods run from the screen, including the Witczak and Hirsch steps
- [x] The reference temperature, and target or chamber temperature, can be chosen
- [x] A warning appears below an R² of 0.95 and above a COV of 13%

**Check by**

- [x] Screen test through all steps with the sample files

**Needs:** Task 33  
**Files:** `frontend/src/pages/DynamicModulus.tsx`, `frontend/src/components/dm/Curves.tsx`, `frontend/src/components/dm/Witczak.tsx`, `frontend/src/components/dm/Hirsch.tsx`, `frontend/tests/dm-curves.spec.ts`  
**Size:** M  
**Covers:** F-5, D-7, D-8

### Task 35: Standard test conditions

Pre-fill the usual conditions for each test and let them be changed.

The lab has not said yet what is usual, so the boxes start empty. The lab enters its usual values once, in Settings.

**Done when**

- [x] Conditions are pre-filled and can be changed for each run
- [x] If the machine file says something different, both values are shown
- [x] APA has its hose pressure and wheel load, which version 3 prints in its report

**Check by**

- [x] `python -m pytest -q tests/library/test_conditions.py`

**Needs:** Task 26  
**Files:** `backend/raatpack4/library/conditions.py`, `frontend/src/components/Conditions.tsx`, `backend/tests/library/test_conditions.py`, `backend/raatpack4/library/runs.py`, `frontend/tests/conditions.spec.ts`, `frontend/tests/every-file.spec.ts`  
**Size:** S  
**Covers:** S-5

### Task 36: Settings

Version 3's settings, plus the new limits for notes.

**Done when**

- [x] Institution, logo, default export format and light or dark theme carry over
- [x] The air void limit starts at 0.5 points and the COV limit at 15%, with a separate COV limit for each test

**Check by**

- [x] `python -m pytest -q tests/library/test_settings.py`

**Needs:** Task 16  
**Files:** `backend/raatpack4/library/settings.py`, `backend/raatpack4/api/settings.py`, `frontend/src/pages/Settings.tsx`, `backend/tests/library/test_settings.py`, `backend/raatpack4/library/samples.py`, `frontend/src/lib/theme.ts`, `frontend/tests/settings.spec.ts`  
**Size:** S  
**Covers:** A-7

### Checkpoint G: all ten tests working

- [x] Every sample file runs from the screens
- [x] `verify_engine` still passes

## Phase 4. Side by side

The main screen: every sample of a mix together, with honest averages.

### Task 37: Compare samples in one table

One row for each sample or wheel, grouped by conditions, with average, standard deviation and COV.

**Done when**

- [x] Different temperatures or ageing are never averaged together
- [x] The main result of each test is the first column
- [x] "Max rut" in a group makes that average read "Max rut"

**Check by**

- [x] `python -m pytest -q tests/added/test_groups.py`
- [x] Three Hamburg and four APA runs on one screen

**Needs:** Tasks 31, 35  
**Files:** `backend/raatpack4/added/groups.py`, `backend/raatpack4/api/compare.py`, `frontend/src/pages/SideBySide.tsx`, `backend/tests/added/test_groups.py`  
**Size:** M  
**Covers:** S-1, S-2, S-5, S-6, S-8, C-6

### Task 38: Leave a sample out

A tick box and a short reason. The average updates at once.

**Done when**

- [x] No reason, no exclusion
- [x] The sample stays visible and marked
- [x] Leaving out and putting back are both in the history

**Check by**

- [x] Screen test that leaves one out and puts it back

**Needs:** Task 37  
**Files:** `backend/raatpack4/library/exclusions.py`, `backend/raatpack4/api/compare.py`, `frontend/src/components/LeaveOut.tsx`, `backend/tests/library/test_exclusions.py`  
**Size:** M  
**Covers:** S-4, A-4

### Task 39: Show all curves on one chart

Selecting a row highlights its curve.

**Done when**

- [x] Every curve carries its sample label and can be hidden or shown
- [x] Colours stay readable with ten or more samples

**Check by**

- [x] Screen test that selects a row

**Needs:** Task 37  
**Files:** `frontend/src/components/CompareChart.tsx`, `frontend/src/pages/SideBySide.tsx`, `frontend/tests/compare.spec.ts`  
**Size:** S  
**Covers:** S-3

### Checkpoint H: the main screen

- [x] You review the layout before it is finished off (approved 2026-12-24)
- [x] Averages checked by hand for one Hamburg and one APA group (2026-12-23, from the raw cells: 3.058836 mm over 4 wheels and 3.812623 mm over 8 wheels, the same as the program)

### Task 40: Notes and warnings

All the notes in section 5.5, with limits that can be changed.

**Done when**

- [x] Each note has a test that makes it appear and one that does not
- [x] No note says pass or fail, and none changes a number

**Check by**

- [x] `python -m pytest -q tests/added/test_notes.py`

**Needs:** Tasks 36, 37  
**Files:** `backend/raatpack4/added/notes.py`, `frontend/src/components/Notes.tsx`, `backend/tests/added/test_notes.py`  
**Size:** M  
**Covers:** C-7

### Task 41: Sample page and search

Everything about one sample on one page, found from its number.

**Done when**

- [x] Weights, both sets of air voids, tests and results are all there
- [x] Reachable in two clicks from its number

**Check by**

- [x] Screen test that counts the clicks

**Needs:** Tasks 22, 37  
**Files:** `backend/raatpack4/api/search.py`, `frontend/src/pages/SamplePage.tsx`, `frontend/src/components/Search.tsx`, `frontend/tests/sample.spec.ts`  
**Size:** M  
**Covers:** S-7, M-1

### Task 42: Air void trend

A straight line through one mix's results against air voids, only where the data supports it.

**Done when**

- [x] Needs three or more samples and a wide enough range, or it explains why it is not shown
- [x] Never extends past the tested range
- [x] Shows its equation and R², and is marked "New in v4"

**Check by**

- [x] `python -m pytest -q tests/added/test_trend.py` against a hand calculation

**Needs:** Task 37  
**Files:** `backend/raatpack4/added/trend.py`, `frontend/src/components/TrendChart.tsx`, `backend/tests/added/test_trend.py`  
**Size:** M  
**Covers:** C-7

## Phase 5. Reports and proof

Everything that leaves the program can be traced and repeated.

### Task 43: Excel and CSV report for each test

The reports the lab already sends out, one for each test, with the same layout and numbers as version 3.

**Done when**

- [x] All ten match version 3's report cell by cell on the sample files, apart from the approved corrections
- [x] Anything version 4 adds, such as "estimated beyond the test" or a sample left out, appears as a clear note
- [x] Samples can be chosen before exporting

**Check by**

- [x] A test exports from both versions and compares every cell

**Needs:** Tasks 30, 31, 34, 38, 40  
**Files:** `backend/raatpack4/reports/spec.py`, `backend/raatpack4/reports/builders.py`, `backend/raatpack4/reports/excel.py`, `backend/raatpack4/reports/table.py`, `backend/raatpack4/library/exports.py`, `backend/raatpack4/api/reports.py`, `backend/tests/reports/test_excel.py`, `backend/tests/reports/test_dm_report.py`, `backend/tests/api/test_report_requests.py`  
**Size:** M  
**Covers:** A-7, A-4, D-2

### Task 44: PDF report and chart images for each test

Version 3's PDF reports, starting from your current copy so your title fix, which is not committed yet, is included.

**Done when**

- [x] The same numbers as the Excel report
- [x] Charts can be saved as images
- [x] Finished files can be opened from the program

**Check by**

- [x] A test compares the PDF's numbers with the Excel report
- [x] Look through each page

**Needs:** Task 43  
**Files:** `backend/raatpack4/reports/pdf.py`, `backend/raatpack4/api/reports.py`, `backend/tests/reports/test_pdf.py`  
**Size:** M  
**Covers:** A-7, A-2

### Task 45: One report for a whole mix

The new report: samples, air voids, every test and the averages together.

**Done when**

- [x] Every number equals the stored result, rounded
- [x] Sample labels, "Max rut", estimates and reasons for leaving samples out all appear
- [x] New calculations are marked "New in v4"

**Check by**

- [x] A test reads the file back and compares every number

**Needs:** Tasks 43, 44  
**Files:** `backend/raatpack4/reports/mix_report.py`, `frontend/src/pages/Report.tsx`, `backend/tests/reports/test_mix_report.py`, `frontend/tests/report.spec.ts`  
**Size:** M  
**Covers:** A-2, A-4, C-7, S-8

### Task 46: Audit pages

A report ID, and pages that trace every number to its source.

**Done when**

- [x] Every item in A-1 is listed for every result
- [x] Calculation decisions that affect a result are named

**Check by**

- [x] Pick three numbers and trace each to its machine file

**Needs:** Tasks 43, 44, 45  
**Files:** `backend/raatpack4/reports/audit.py`, `backend/raatpack4/api/reports.py`, `frontend/src/pages/Report.tsx`, `backend/tests/reports/test_audit.py`  
**Size:** M  
**Covers:** A-5, D-3

### Checkpoint I: reports

- [ ] You read one full report and its audit pages
- [ ] Someone else can trace a number without help

### Task 47: Save a mix as one file

One file that holds the mix and its machine files.

**Done when**

- [x] It opens in a clean copy of the program with the original files gone
- [x] A damaged file gives a clear message and changes nothing

**Check by**

- [x] `python -m pytest -q tests/library/test_mixfile.py`

**Needs:** Tasks 32, 38  
**Files:** `backend/raatpack4/library/mixfile.py`, `backend/raatpack4/api/mixes.py`, `frontend/src/pages/Mixes.tsx`, `frontend/src/components/SaveMixFile.tsx`, `frontend/src/components/useOpenMixFile.tsx`, `backend/tests/library/test_mixfile.py`  
**Size:** M  
**Covers:** M-7

### Task 48: Recheck a saved mix

Run every stored calculation again and compare it with the record.

**Done when**

- [x] An untouched mix passes
- [x] A changed file or number is found and named
- [x] On another computer, differences are shown with their size

**Check by**

- [x] `python -m pytest -q tests/library/test_recheck.py`

**Needs:** Task 47  
**Files:** `backend/raatpack4/library/recheck.py`, `backend/raatpack4/api/mixes.py`, `frontend/src/components/Recheck.tsx`, `backend/tests/library/test_recheck.py`  
**Size:** M  
**Covers:** A-6

### Task 48a: Two more warnings

Added 2026-12-25, after three IDEAL-CT results of a real mix turned out to be read from the wrong columns while the first page of its report showed nothing.

**Done when**

- [x] Every built-in template that reads other columns or units of a sample file is pointed out, and none that reads the right ones
- [x] The first page of a mix report shows which averages have doubtful results, and why
- [x] No number changes, and no file is refused

**Check by**

- [x] `python -m pytest -q tests/library/test_headings.py tests/reports/test_mix_report.py`

**Needs:** Tasks 25, 45  
**Files:** `backend/raatpack4/library/headings.py`, `backend/raatpack4/library/runs.py`, `backend/raatpack4/reports/mix_report.py`, `frontend/src/components/RunWarnings.tsx`, `frontend/src/pages/AddTest.tsx`, `backend/tests/library/test_headings.py`  
**Size:** M  
**Covers:** section 5.5 of the specification

### Task 48b: Correct a page that showed an older answer

Found 2026-12-25 while checking an update. When two answers arrived in the wrong order, the older one replaced the newer one: the Tests section of a mix could open empty, and a sample that was just changed could show its old values until the page was opened again. What was saved was always right.

**Done when**

- [x] An answer that arrives late never replaces a newer one, on any page

**Check by**

- [x] `npx playwright test late-answers` fails without the correction and passes with it

**Needs:** Task 17  
**Files:** `frontend/src/lib/useLoad.ts`, `frontend/tests/late-answers.spec.ts`  
**Size:** S  
**Covers:** a correction

## Phase 6. The demo

A version the asphalt team can open and try.

### Task 49: Make example machine files

Generate made-up files in the machines' own formats.

**Done when**

- [x] They load through the normal screens
- [x] No real project, client or operator appears
- [x] The same settings always make the same files

**Check by**

- [x] `python -m pytest -q tests/test_example_data.py`

**Needs:** Tasks 30, 31  
**Files:** `backend/scripts/make_example_data.py`, `example-data/`, `backend/tests/test_example_data.py`  
**Size:** M  
**Covers:** C-7

**Built:** 58 files, 8.1 MB, by `python -m scripts.make_example_data`. Mix A has all ten tests, an aged group and APA runs at four air voids. Mix B is more brittle and strips in the Hamburg, and one of its two runs stops at 17,400 passes. The numbers and air voids of the samples are in `FILES` of the script, for task 50. `example-data/.gitattributes` keeps git from changing the line endings. While choosing where the run stops, a doubt about version 2's estimate was found, see D-2 in `docs/calculation-decisions.md`.

### Task 49a: Warn when an estimated rut is lower than what was measured

Asked for by the user on 2026-12-25, after task 49. The side by side page and the reports of one test already said it. The page of the mix, the page where files are loaded and the first page of a mix report did not.

**Done when**

- [x] It shows before saving, on the page of the mix and on the first page of a mix report, with both numbers
- [x] It goes away when the slope is chosen by hand, because the rut is then a measured one
- [x] A whole test, "Max rut" and a wheel that is left out of the average have no such warning
- [x] No number changes

**Check by**

- [x] `python -m pytest -q tests/added/test_notes.py tests/library/test_wheels.py tests/reports/test_mix_report.py`, and `npm run test:e2e -- wheels report`

**Files:** `backend/raatpack4/added/notes.py`, `library/runs.py`, `library/compare.py`, `reports/mix_report.py`, `frontend/src/components/TestCard.tsx`, `pages/Report.tsx`  
**Size:** S

### Task 50: Build the example mixes

Complete mixes to explore, including an early-stopped Hamburg test and an aged group.

**Done when**

- [x] "Example data" shows on every screen and export
- [x] An example air void table is included for people to practise pasting

**Check by**

- [x] Open the example and export a report
- [x] `python -m pytest -q tests/library/test_examples.py tests/reports/test_example_mark.py`, and `npm run test:e2e -- examples`

**Needs:** Tasks 46, 49  
**Files:** `backend/raatpack4/library/examples.py`, `frontend/src/components/ExampleBanner.tsx`, `example-data/README.md`, `backend/tests/library/test_examples.py`  
**Size:** M  
**Covers:** A-5

**Built:** **Add the example mixes** on the Mixes page makes both in about ten seconds: 117 samples with weights, 48 machine files with a result each, and a Dynamic Modulus test with all six master curves. They are made in a library of their own and only then opened, so nothing is ever half there. The list of files moved from the script to `library/example_plan.py`, with the samples behind them. Each mix has a workbook to practise pasting with, and `example-data/README.md` says what to enter for each test.

The mark follows from the contents of a mix (`library/examples.py`), so the layout of the library did not change. Files are recognised by `backend/data/example_files.txt`, to which fingerprints are only ever added. An example file that was saved again in Excel is a new file and is not recognised. The example mixes cannot be taken out again, because no mix can.

### Task 51: Package for Mac

An installable version that sits beside version 3, using its launcher.

**Done when**

- [x] It opens without Python installed
- [x] Version 3's launcher tests pass
- [x] Version 3 and its data are untouched

**Check by**

- [x] `./build/build_mac.sh`, then open it

**Needs:** Tasks 48, 50  
**Files:** `backend/raatpack4/desktop.py`, `backend/tests/test_desktop_launcher.py`, `build/raatpack4.spec`, `build/build_mac.sh`  
**Do not forget:** `example-data/` and `backend/data/example_files.txt` go into the package (`EXAMPLES` and `EXAMPLE_FILES` in `config.py`)  
**Size:** M  
**Covers:** M-7

**Built:** `build/dist/RAATPack4.app`, 117 MB, for macOS 14 or newer on Apple processors. `build_mac.sh` makes it in under two minutes and stops if the calculations differ from version 3, if a part needs a newer macOS, or if the app does not calculate the same as the project. It was also tried as a copy in another folder, with macOS keeping it away from every Python on the Mac and from the project.

- **The Python inside is not Homebrew's.** Homebrew makes Python only for the macOS it is installed on, and an app with it opens on no older Mac. The script looks for one that fits and says so if there is none.
- **The calculation files stay readable files inside the app**, and it runs from them. Packed the usual way, a recheck could not compare them with the approved fingerprints.
- **The list of fonts is made as soon as the app opens.** macOS takes about ten seconds to name its fonts, and the first report on a new computer waited for that.
- **macOS does not slow it down behind other windows.** A calculation took several times longer there.
- The app and a version 4 started from the project can be open at the same time on the same mixes. 120 samples saved by both at once were all kept.
- `build/check_app.py` and the browser tests (`RAATPACK4_APP`) also work for the Windows program of task 52.

### Task 52: Package for Windows

The same program for the lab's Windows computers.

**Done when**

- [x] It opens on Windows 10 or 11 without Python installed (Windows 11, on a computer of GitHub)
- [x] GitHub builds it, so no Windows computer is needed to make it

**Check by**

- [x] All tests pass on Windows (1,957, and one that is only for the Mac)
- [ ] Open it on a lab computer

**Needs:** Task 51  
**Files:** `build/raatpack4.spec`, `build/build_windows.ps1`, `build/windows/`, `build/check_app.py`, `.github/workflows/release-v4.yml` (repository root)  
**Size:** M  
**Covers:** M-7

**First built by GitHub on 2026-12-25,** as a zip file. On a second Windows computer it calculated all 2,919 saved numbers of the example mixes the same as the project, made 40 reports, used no other Python, opened its window and closed tidily. All 100 browser tests passed in it. It was to be one file that is easy to share, so the zip was replaced by an installer.

- **One recipe for Windows and the Mac** (`raatpack4.spec`), so a part cannot be forgotten on one of them.
- **`RAATPack4-Setup.exe` is the one file to share** (`build/windows/setup.iss`, made with Inno Setup). Two clicks, no administrator password. It first removes the parts of an older version, so none of its calculation files can stay beside the new ones. The mixes are in another folder and are never touched.
- **`release-v4.yml` runs with every change to the pull request.** It makes the program, compares its results and runs the browser tests in it. Then `check_setup.py` uses the installer as a person does, on Windows Server 2022, Windows Server 2025 and Windows 11: install, open, compare, install again over the open program, remove. It keeps pictures of the screen. It only publishes a release with a tag `raatpack4-v...` or when asked by hand, and only after all tests passed on Windows, Mac and Linux.
- **The window fits the screen.** It asked for 1440 x 920 on every screen, which is more than most laptops have.
- **This version is called 4.0.0b1,** beta 1, because it is the first one that others try. Settings shows it, and every result records it.
- **The first screens were tidied for people who see it for the first time:** a welcome, the example mixes where an empty list was, white boxes to type in, and a chart that is still being drawn says so. The button for past messages covered numbers in the tables, so it moved to the side bar.
- **On Windows, a setting could be lost.** Windows refuses to replace a file that is being read, even by the program itself. Saving now waits a moment and tries again (`files.py`), and if the settings cannot be read, nothing is saved over them.
- **Windows marks downloaded files, and .NET then refuses to load them,** so there would be no window. The installer leaves no such marks. `RAATPack4.exe.config` beside the program also allows it, for when someone passes on the folder itself.
- **Without Edge WebView2 it opens in the browser.** The window library would use Internet Explorer, where the screens stay empty.

### Task 53: Full walk-through and quick guide

Test the whole workflow in the finished program and write a one-page guide.

**Done when**

- [x] All ten points in section 9 of the spec are checked and recorded
- [x] The guide covers paste, load, compare and export

**Check by**

- [x] `npm run test:e2e` (103, and the walk-through also in the packaged program)
- [ ] Someone at the lab completes it without help

**Needs:** Tasks 51, 52  
**Files:** `frontend/tests/full-workflow.spec.ts`, `docs/quick-guide.md`, `docs/release-check.md`  
**Size:** M  
**Covers:** C-2, C-3

- **The guide is also a page in the program** (`Guide.tsx`), made from the same text as `docs/quick-guide.md`. Someone who only has the installer has no other way to read it.
- **"Get the practice files" puts a copy of the example files in a folder and opens it.** Before, they were hidden inside the program's folder, so nobody could practice pasting and loading. A file that is already there is left alone.
- **The walk-through takes every name from the guide.** If a button gets another name, or the guide names one that is not there, the test fails.
- **This is in version 4.0.0b2,** beta 2. Beta 1 has no guide and no practice files.
- **Nine of the ten points are met.** The tenth needs a person at the lab (`docs/release-check.md` says how).

### Checkpoint J: ready to send

- [x] All ten success points pass, or are listed as not yet met
- [ ] You decide when to send it to the team

## Phase 7. After the demo

Useful, but the demo does not wait for it.

### Task 54: Compare two or more mixes

Put the averages of several mixes next to each other.

**Done when**

- [x] Only results from matching conditions are compared
- [x] Air voids are shown beside each result, with a note when they differ

**Check by**

- [x] `python -m pytest -q tests/added/test_mix_compare.py`

**Needs:** Tasks 37, 40  
**Files:** `backend/raatpack4/added/mix_compare.py`, `frontend/src/pages/CompareMixes.tsx`, `backend/tests/added/test_mix_compare.py`  
**Size:** M  
**Covers:** S-5

**Decided while building**

- **No number is new.** The averages are the ones each mix has side by side, and nothing is worked out between two mixes: no difference, no order, no verdict. The tests compare both screens number by number.
- **Stricter than within one mix.** Every condition has to be entered and equal, and the ageing has to be known. What cannot be compared is listed below with the reason, so nothing is missing without a word.
- **The limit for air voids is the one that was already in the settings** (0.5 percentage points). It is now also used between the averages of mixes. No new limit was added.
- **Dynamic Modulus is not compared yet,** and there is no report of a comparison. The page says the first.
- **`library/compare.py`, `library/runs.py` and `api/compare.py` were changed as well,** so both screens share one calculation of the averages.
- **This is in version 4.0.0b3,** beta 3.
- **Version 4.0.0b4, beta 4,** has the same functions. Its Excel reports have readable charts and headings that are not cut off (N-10 in `docs/calculation-decisions.md`).
