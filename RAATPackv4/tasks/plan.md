# Build plan: RAAT-Pack 4

Source spec: [SPEC.md](../SPEC.md)
**Status:** Approved 2026-12-23, including decision D-9. Work stops at each checkpoint for review.

## Overview

54 tasks in seven phases. The calculations come first and are locked before any mix or test screen is built. After that, each phase adds something an engineer can use, so there is always a working program to look at. Full details are in [todo.md](todo.md).

## Order

```
Trusted calculations (1-15)
   └─ A mix and its samples (16-22)
      └─ Running tests (23-36)
         └─ Side by side (37-42)
            └─ Reports and proof (43-48)
               └─ The demo (49-53)
                  └─ After the demo (54)
```

## Main decisions

- **Copy first, correct second.** Version 3's calculation files are copied byte for byte and proven equal before anything is corrected. If a number changes later, the cause is always a named correction.
- **Compare live, not from notes.** The tests run version 3 and version 4 side by side on the same computer, so nothing hides behind rounding.
- **The original MATLAB is the final check.** The version 2 program no longer runs, but its calculation files should run in MathWorks' free online version. Old version 2 reports from the lab, with their raw files, are a second check. This does not hold up the rest of the build.
- **The lab's existing reports stay the same.** The report for each test is compared with version 3's, cell by cell. The report for a whole mix is new and separate.
- **IDEAL-CT is the pattern.** It is one of the simplest tests, so the full path from file to result is settled there before the harder ones.
- **New calculations stay apart.** The air void check, the trend line and the grouping rules live in `added/`, never in `engine/`.
- **Room is left for wheels.** Saved runs can later record which sample was under which wheel without changing old mixes.
- **Recheck across computers.** Different processors can differ in the last few digits of a fitted result. On the same computer a recheck must match exactly. On another, it shows the size of any difference and flags anything above one part in a million.

## Nothing from version 3 gets lost

| Version 3 feature | Task |
|---|---|
| All ten calculations, trims and manual picks | 2, 3, 4, 29, 31 |
| File templates: use, edit, preview, import | 24 |
| Charts with fitted lines, curves hidden or shown | 5, 39 |
| Viewing the raw data points | 28 |
| Average, standard deviation, COV and the scatter warning | 37, 40 |
| Cold SCB tail choice | 30 |
| Dynamic Modulus: five binder entries, six curves, Witczak, Hirsch | 33, 34 |
| Excel, CSV, PDF and image export for each test | 43, 44 |
| Logo, institution, default format, theme | 36 |
| Clear messages for damaged or unreadable files | 25 |
| Mac and Windows programs | 51, 52 |
| Saving and loading sessions | Replaced by saved mixes (17, 47) |
| Loading sample data | Replaced by example mixes (49, 50) |

## Task index

**Phase 1. Trusted calculations**

- [x] 1. Set up the version 4 project
- [x] 2. Copy version 3's calculation files unchanged
- [x] 3. Bring in the stray calculation steps for nine tests
- [x] 4. Bring in the stray calculation steps for Dynamic Modulus
- [x] 5. Bring in the lines drawn on charts
- [x] 6. Prove version 4 matches version 3 exactly
- [x] 7. Carry over version 3's calculation tests
- [x] 8. Lock the calculation files
- *Checkpoint A: the copy is exact*
- [x] 9. Correct F-1: Hamburg "Max rut"
- [x] 10. Correct F-2: rounding of target temperatures
- [x] 11. Correct F-3: Cold SCB time at peak
- [x] 12. Correct F-4: open `.dat` files
- [x] 12a and 12b. Correct F-6 and F-7: blank Dynamic Modulus temperatures and APA chart lines
- *Checkpoint B: corrections*
- [ ] 13. Package the original MATLAB calculations for nine tests (built, waiting to be run in MATLAB)
- [ ] 14. Package the original Dynamic Modulus calculation (built, waiting to be run in MATLAB)
- [ ] 15. Turn the MATLAB results into permanent tests
- *Checkpoint C: the calculations are settled*

**Phase 2. A mix and its samples**

- [x] 16. Set up the screens
- [x] 17. Create, list and reopen a mix
- [x] 18. Read the pasted table
- [x] 19. Check air voids against the weights
- [x] 20. Paste, preview and save samples
- *Checkpoint D: your table goes in*
- [x] 21. Type and edit samples by hand
- [x] 21a. A tab for each compaction sheet
- [x] 22. Link cut samples to their compacted samples

**Phase 3. Running tests**

- [x] 23. Store machine files and results with their full record
- [x] 24. Bring in the file templates
- [x] 25. Load machine files and match them to samples
- [x] 26. Show IDEAL-CT results
- [x] 27. Add HT-IDT, Bond Strength and Beam Fatigue
- [x] 28. Look at the raw data behind a curve
- *Checkpoint E: first tests working*
- [x] 29. Add SCB with trimming and manual picks
- [x] 30. Add Cold SCB and DCT
- [x] 31. Add Hamburg and APA
- *Checkpoint F: nine tests working*
- [x] 32. Save Dynamic Modulus work in the mix
- [x] 33. Dynamic Modulus: enter the inputs
- [x] 34. Dynamic Modulus: build the master curves
- [x] 35. Standard test conditions
- [x] 36. Settings
- *Checkpoint G: all ten tests working*

**Phase 4. Side by side**

- [x] 37. Compare samples in one table
- [x] 38. Leave a sample out
- [x] 39. Show all curves on one chart
- *Checkpoint H: the main screen*
- [x] 40. Notes and warnings
- [x] 41. Sample page and search
- [x] 42. Air void trend

**Phase 5. Reports and proof**

- [x] 43. Excel and CSV report for each test
- [x] 44. PDF report and chart images for each test
- [x] 45. One report for a whole mix
- [x] 46. Audit pages
- *Checkpoint I: reports*
- [x] 47. Save a mix as one file
- [x] 48. Recheck a saved mix
- [x] 48a. Two more warnings: headings against the template, and doubtful results on the first page of a mix report
- [x] 48b. Correct a page that showed an older answer

**Phase 6. The demo**

- [x] 49. Make example machine files
- [x] 49a. Warn when an estimated rut is lower than what was measured
- [x] 50. Build the example mixes
- [x] 51. Package for Mac
- [ ] 52. Package for Windows
- [ ] 53. Full walk-through and quick guide
- *Checkpoint J: ready to send*

**Phase 7. After the demo**

- [ ] 54. Compare two or more mixes

## What we need from the lab team

These are the only things to ask the team for. Everything else is already in the project.

| # | What to ask for | Exactly what | Used in | Until it arrives |
|---|---|---|---|---|
| 1 | **Complete files for 2 or 3 mixes** | For each mix: the air void Excel workbook with all its tabs, the raw machine files for every test run, any RAAT-Pack reports made from them, and which sample numbers go with each machine file. Best if Hamburg or APA was run several times. | Tasks 18, 20, 25, 37 and 53 | Built with made-up data from the photo of one table. The sample files in the project come from different mixes, so the full workflow cannot be checked on a real one. |
| 2 | **`.dat` files** | One raw file from each test that still saves in this format, with the test name | Task 12 | Built from the version 2 code and marked as untested |
| 3 | **Usual test settings** | For each test: temperature, loading speed or frequency, number of passes, sample size | Task 35 | The boxes start empty and the engineer fills them in |
| 4 | **Old reports from the MATLAB version, with their raw files** | Any of these: Bond Strength; Dynamic Modulus using VTS, free shifting, Witczak or Hirsch; Hamburg tests that stopped before 20,000 passes; SCB or Hamburg tests with a point picked by hand | Task 15 | These cases rely on the MATLAB Online check alone |
| 5 | **Two quick answers** | Does LTOA mean long-term oven aged? Does a cut piece keep its sample number? | Tasks 22 and 37 | Assumed yes to both |

Item 1 matters most for the demo. Items 2 and 4 are about proving the calculations. None of them stop phase 1 from starting.

**Real files stay out of the project folder that goes to GitHub**, because that repository is public.

### Draft email

**Subject:** Files needed for the RAAT-Pack demo

Hi all,

To build the RAAT-Pack demo, I need the following from you:

1. Complete files for 2 or 3 mixes. For each mix, please send:
   - the air void Excel workbook, with all its tabs
   - the raw machine files for every test you ran
   - any RAAT-Pack reports you made from them
   - which sample numbers go with each machine file

   Mixes with several Hamburg or APA runs would help the most.

2. One raw .dat file from each test that still saves in that format, with the name of the test.

3. The usual settings for each test: temperature, loading speed or frequency, number of passes, and sample size. A procedure sheet is fine.

4. Old reports from the MATLAB version of RAAT-Pack, along with the raw machine files they came from. I'm looking for any of these:
   - Bond Strength
   - Dynamic Modulus using VTS, free shifting, Witczak or Hirsch
   - Hamburg tests that stopped before 20,000 passes
   - SCB or Hamburg tests where a point was picked by hand

I also have two quick questions:
- Does LTOA mean long-term oven aged?
- When a sample is cut, does the cut piece keep the same sample number?

Thank you,
Shaarav

## What you do

| When | What |
|---|---|
| Checkpoints A to J | Look at the result before work moves on |
| Tasks 13 and 14 | Create a free MathWorks account, run the package and send back the results file |
| Before the build | Send the request above to the lab team |
| Checkpoint D | Paste a real table on your own computer |
| Task 52 | Open the Windows version on a lab computer |
| Task 53 | Find someone at the lab to try it without help |

## Risks

| Risk | Impact | What we do about it |
|---|---|---|
| The MATLAB check is put off (your choice, 2026-12-23) | Medium | Results stay marked "matched by reading the code only" where that applies, until the package is run. It should be done before results go to a client. |
| A MATLAB result differs from version 3 | High | It is logged and shown to you before anything changes. Building the screens can continue. |
| Client data ends up in the public repository | High | Tests use made-up tables. Real ones are only pasted into the program on your computer. |
| MATLAB Online behaves differently from the lab's older MATLAB | Medium | The version 2 report values are run as well. If those match, the setup can be trusted. |
| `.dat` files do not look the way the old code suggests | Medium | They stay marked as untested until real files load correctly |
| The air void table varies more than the one example | Medium | The preview shows every row before saving, and task 20 is checked with your real tables |
| Results differ slightly between Mac and Windows | Medium | Tests run on both, and rechecks show the size of any difference |
| Dynamic Modulus is the largest and most complex part | Medium | Its calculation, storage, inputs and curves are separate tasks |
| Your uncommitted version 3 change to the PDF title is lost | Low | Version 4 starts from your current copy. Committing that change in version 3 would make it safe. |

## Can run at the same time

- Tasks 9 to 12 correct different calculations. They share the decision log and fingerprint file, so they are finished one at a time.
- Tasks 13 and 14 can run alongside phase 2.
- Tasks 18 and 19 do not depend on each other.
- Tasks 27, 29 and 30 all follow the pattern set in task 26, but share a file, so they are finished one at a time.

## Open questions

Listed in section 11 of the [spec](../SPEC.md). None stop phase 1.
