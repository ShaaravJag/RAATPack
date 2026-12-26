# Example data

**Everything in this folder is made up.** No reading, weight, name or date comes from a real test. The files only have the layout of the lab's machine files, so RAAT-Pack 4 reads them like real ones.

They are here for two things: to look around in finished mixes, and to practice with files that cannot do any harm.

## Look around

On the **Mixes** page, choose **Add the example mixes**. It takes about ten seconds, because RAAT-Pack calculates every result itself.

| Mix | What to look at |
|---|---|
| Example Mix A | All ten tests. IDEAL-CT and SCB also have an aged group (LTOA). The four APA runs have about 4, 6, 8 and 10 % air voids, so the trend can be seen. |
| Example Mix B | IDEAL-CT, HT-IDT, Hamburg and SCB. It is stiffer and more brittle than mix A, and it strips in the Hamburg test. Hamburg run 2 stopped early, at about 17,400 passes, so its rut at 20,000 is an estimate. |

## Practice

Make a mix of your own with **New mix**, and enter it as you would a real one.

**1. Paste the samples.** Open `Example Mix A/Example A air void table.xlsx` (or the one of mix B) in Excel. It has one sheet for each tab in RAAT-Pack: 62 mm, 115 mm, 170 mm and Beams. Copy a whole sheet and paste it in the tab with the same name. Compacted and cut samples are in the same table, as in the lab's own. The title and the averages at the end are left out by themselves.

**2. Link the cut samples.** RAAT-Pack suggests the compacted sample that each one was cut from.

**3. Load the machine files.** Choose the test, then the template, then drop the files. The numbers in a file name are the numbers of its samples.

| Test | Folder | File template | Sizes to enter (mm) | Tested at | Samples |
|---|---|---|---|---|---|
| IDEAL-CT | `IDEAL-CT` | MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond | thickness 62, diameter 150 | 25 °C, 50 mm/min | 62 |
| HT-IDT | `HT-IDT` | SmartJIG to RAAT | thickness 62, diameter 150 | 44 °C, 50 mm/min | 62 |
| APA | `APA` | none needed | none | 64 °C, 100 psi, 100 lb, 8,000 cycles | APA, two in each file |
| Hamburg | `Hamburg` | none needed | none | 50 °C, 158 lb, 20,000 passes | Hamburg, four in each file |
| SCB | `SCB` | MTS TWSX (stroke m, load kN) - SCB | thickness 50, ligament 59 | 25 °C, 50 mm/min | SCB/DCT |
| Cold SCB | `Cold SCB` | MTS TWSX 4-channel (stroke m, load N) - Cold SCB | thickness 25, radius 75, notch 15 | -12 °C | SCB/DCT |
| DCT | `DCT` | MTS TWSX 4-channel (stroke mm, load kN) - DCT | diameter 150, thickness 50, ligament 83 | -12 °C | SCB/DCT |
| Bond | `Bond` | MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond | diameter 150, length 50 | 25 °C, 50 mm/min | BOND |
| Beam | `Beam` | Default - Beam | width 63, height 50, length 380 | 20 °C, 10 Hz, 600 microstrain | Beam Fatigue |

The names of the APA and Hamburg files have a run number instead. Their samples are:

| File | Samples, from the left |
|---|---|
| Example A APA run 1, 2, 3 and 4 | APA 10 and 11, 12 and 13, 14 and 15, 16 and 17 |
| Example A Hamburg run 1 | Hamburg 18, 19, 20 and 21 |
| Example A Hamburg run 2 | Hamburg 22, 23, 24 and 25 |
| Example A Hamburg run 3 | Hamburg 26, 27, 28 and 29 |
| Example B Hamburg run 1 | Hamburg 7, 8, 9 and 10 |
| Example B Hamburg run 2 | Hamburg 11, 12, 13 and 14 |

**Dynamic Modulus** has nine files, for three samples (AMPT 1, 2 and 3) at 4, 20 and 45 °C, and `Example A binder G-star.xlsx` for the Hirsch model. Enter Gmm 2.473, Gsb 2.7, air voids 7.0 and AC 5.0, binder PG 64-22, Gb 1.03, and for the gradation 5 % passing No. 200 and 0, 12 and 40 % retained on 3/4", 3/8" and No. 4. The frequencies in the binder file are in Hz.

**4. Compare and report.** Open the side by side page, then make a report.

## How example data is marked

A mix with any of these files or samples in it says **Example data** on every page, and so does everything that is saved from it: Excel, PDF, CSV, PNG and the pictures of the charts. The mark stays when the mix is renamed, copied or opened on another computer. It goes away when the last example file and sample are taken out.

RAAT-Pack knows the files by their contents, not by their names. A file that was opened and saved again in Excel is a new file, so please keep these as they are.

## For whoever changes this folder

`backend/scripts/make_example_data.py` makes every file, from the list in `backend/raatpack4/library/example_plan.py`. The same settings always make the same files. Only add files: the ones that are here may already be in someone's mixes.
