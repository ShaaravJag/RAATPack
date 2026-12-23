# What version 4 is for

Agreed in an interview on 2026-12-23. The spec ([SPEC.md](../../SPEC.md)) is built from this page. If the two disagree, this page says what was wanted.

## The agreement

- **Outcome:** One place that holds everything about a mix: compaction data, cut-sample data, weights, air voids and test results. Engineers see every sample side by side, individually and averaged, without searching Dropbox for the right Excel sheet.
- **User:** The lab's engineers, who look at the data and draw their own conclusions. Results also feed reports to state DOTs and other clients.
- **Why now:** A demo goes to the asphalt team first. The meeting is planned around it, and the details are refined with the team's feedback.
- **Success:** The team trusts every number, can always tell which sample it came from, and sees that this is faster than what they do today.
- **Constraint:** Calculations must be exactly those of versions 2 and 3, and auditable. This outranks every feature. The demo uses clearly labelled example data.
- **Out of scope:** Pass/fail verdicts, road-life predictions, estimating one test in place of another, reading whole Excel sheets, connecting to Dropbox, and extra features the team has not asked for.

## How the lab works, as described by the user

1. Someone compacts the samples. Air voids are taken for each one.
2. If the test needs it, the samples are cut to size. Air voids are taken again on the cut samples.
3. The tests are run. Which tests depends on what the client asked for. The same test is often run several times on one mix.
4. Machine files are always in the same format.
5. Air void sheets are not: the table is always the same, but its position on the sheet changes. Engineers should be able to copy only the table and paste it in.
6. Conditions such as temperature are usually the standard ones, but sometimes differ.

## Decisions made along the way

- Version 4 is a new program in its own folder. Version 3 is the starting guide and stays as it is.
- A deep, trustworthy version of one workflow was chosen over a wide one with many features.
- Any test can hold several samples.
- Tests on cut samples use the cut samples' air voids. Both sets stay on record.
- All weights from the T 166 table are kept, not just the air voids.
- Comparing two mixes comes after the single-mix view works well.
