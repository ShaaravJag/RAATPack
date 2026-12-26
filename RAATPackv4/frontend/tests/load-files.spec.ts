import { demo, sample, saved, TEMPLATES } from "./demo";
import { expect, test } from "./program";

const [one, two] = demo("IDEAL-CT");

test("files are matched to samples, checked and saved together", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await sample(program, mix, "115", "1", "compacted", 7.3);
  await sample(program, mix, "115", "2", "compacted", 6.9);
  await sample(program, mix, "SCB/DCT", "2", "cut", 5.5);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("region", { name: "Tests" }).getByRole("link", { name: "Add a test" }).click();
  await page.getByRole("radio", { name: /IDEAL-CT/ }).check();
  await expect(page.getByRole("button", { name: "Choose a template first, then drop machine files here" })).toBeDisabled();     // none is chosen for you
  await page.getByLabel("File template").selectOption("Default - IDEAL-CT");
  await page.locator("input[type=file]").setInputFiles([one, two]);
  await expect(page.getByRole("row", { name: /Demo File 1/ })).toContainText("and 59.62 kN");       // it reads the wrong columns without an error
  await page.getByLabel("File template").selectOption(TEMPLATES.ideal_ct);
  await expect(page.getByRole("row", { name: /Demo File 1/ })).toContainText("and 21.54 kN");

  const row = (n: number) => page.getByRole("row", { name: new RegExp(`Demo File ${n}`) });
  await expect(row(1).getByRole("combobox").getByRole("option", { selected: true })).toHaveText("115 · 1");
  await expect(row(1)).toContainText("1739 readings, up to ");
  await expect(row(1)).toContainText("Suggested from the file name");
  await expect(row(1)).toContainText("7.3compacted");
  await expect(row(2).getByRole("combobox").getByRole("option", { selected: true })).toHaveText("115 · 2");
  await expect(row(2).getByRole("combobox").locator("optgroup").first()).toHaveAttribute("label", "115 mm, compacted");

  const save = page.getByRole("button", { name: "Save 2 files" });
  await save.click();
  await expect(page.getByRole("alert")).toHaveText("Enter Thickness (mm) for IDEALCT Demo File 1.xlsx.");
  await row(1).getByLabel(/Thickness/).fill("62");
  await row(1).getByLabel(/Diameter/).fill("150");
  await page.getByRole("button", { name: "Copy the first row's dimensions to all" }).click();
  await expect(row(2).getByLabel(/Diameter/)).toHaveValue("150");
  expect(await saved(program, mix)).toEqual([]);                      // nothing is saved before Save
  await save.click();
  await expect(page.getByRole("table", { name: "IDEAL-CT results" })).toBeVisible();
  const runs = await saved(program, mix);
  expect(runs.map((r: any) => [r.label, r.inputs.air_voids])).toEqual([["115 · 1", { pct: 7.3, from: "compacted" }], ["115 · 2", { pct: 6.9, from: "compacted" }]]);
  expect(runs[0].inputs.dimensions).toEqual({ thickness_mm: 62, diameter_mm: 150 });

  // The next load of the same test starts with the template this mix used.
  await page.getByRole("link", { name: "Load more files" }).click();
  await expect(page.getByLabel("File template")).toHaveValue(TEMPLATES.ideal_ct);
});

test("a file that cannot be loaded stays in the list and says why", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  await page.getByLabel("File template").selectOption(TEMPLATES.ideal_ct);
  await page.locator("input[type=file]").setInputFiles([
    { name: "broken.xlsx", mimeType: "", buffer: Buffer.from("not a workbook") }, { name: "~$open.xlsx", mimeType: "", buffer: Buffer.from("x") }]);
  await expect(page.getByText("broken.xlsx is not a readable Excel workbook")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "~$open.xlsx" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save 1 file" })).toBeDisabled();
  await page.locator("input[type=file]").setInputFiles(one);
  await expect(page.getByText("1739 readings")).toBeVisible();
  await page.locator("input[type=file]").setInputFiles(one);
  await expect(page.getByText("already loaded for this test, as IDEALCT Demo File 1.xlsx, in this list")).toBeVisible();
  await page.getByRole("button", { name: "Take broken.xlsx out of the list" }).click();
  await expect(page.getByRole("alert")).toHaveText(/^IDEALCT Demo File 1.xlsx cannot be loaded/);
});

test("an answer is kept when more files are added, and unusual choices are pointed out", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await sample(program, mix, "115", "1", "compacted");
  await sample(program, mix, "SCB/DCT", "4", "cut");
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  await page.getByLabel("File template").selectOption(TEMPLATES.ideal_ct);
  await page.locator("input[type=file]").setInputFiles(one);
  const first = page.getByLabel("Sample for IDEALCT Demo File 1.xlsx"), second = page.getByLabel("Sample for IDEALCT Demo File 2.xlsx");
  await expect(first.getByRole("option", { selected: true })).toHaveText("115 · 1");
  await first.selectOption("No sample");
  await page.getByLabel("Air voids for IDEALCT Demo File 1.xlsx").fill("7.1");
  await page.locator("input[type=file]").setInputFiles(two);
  await expect(second).toBeVisible();
  await expect(page.getByText("Reading…")).toHaveCount(0);
  await expect(first.getByRole("option", { selected: true })).toHaveText("No sample");
  await expect(page.getByLabel("Air voids for IDEALCT Demo File 1.xlsx")).toHaveValue("7.1");
  await first.selectOption("SCB/DCT · 4");
  await expect(page.getByText("IDEAL-CT is usually run on compacted samples. SCB/DCT · 4 is cut.")).toBeVisible();
  await second.selectOption("SCB/DCT · 4");
  await expect(page.getByText("SCB/DCT · 4 is used for more than one IDEAL-CT file.")).toBeVisible();
});

test("every different warning about the headings is shown, before saving and after", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=htidt`);
  await page.getByLabel("File template").selectOption({ label: "Default - HT-IDT" });
  await page.locator("input[type=file]").setInputFiles([...demo("HTIDT").slice(0, 2), demo("IDEAL-CT")[0]]);
  const alerts = page.getByRole("alert");
  await expect(alerts).toHaveCount(2);
  await expect(alerts.nth(0)).toContainText("Check the file template for HTIDT Demo File 1.csv, HTIDT Demo File 2.csv. The file's own headings do not match the file template. Column 1 is “Time”, but it is read as the displacement. By its headings, the displacement is in column 3. The strength comes from the load alone, so only the curve is wrong.");
  await expect(alerts.nth(1)).toContainText("Check the file template for IDEALCT Demo File 1.xlsx. The file's own headings do not match the file template.");
  for (const file of ["HTIDT Demo File 1.csv", "HTIDT Demo File 2.csv", "IDEALCT Demo File 1.xlsx"]) for (const size of ["Thickness (mm)", "Diameter (mm)"]) await page.getByLabel(`${size} for ${file}`).fill("150");
  await page.getByRole("button", { name: "Save 3 files" }).click();
  await expect(page.getByText("Check the file template of HTIDT Demo File 1.csv, HTIDT Demo File 2.csv.")).toBeVisible();
  await expect(page.getByText("Check the file template of IDEALCT Demo File 1.xlsx.")).toBeVisible();
});

test("the wrong template is pointed out before saving and after, and never blocks", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  const template = page.getByLabel("File template"), warning = page.getByText("The highest load is the very first reading.");
  await template.selectOption({ label: "Default - IDEAL-CT" });
  await page.locator("input[type=file]").setInputFiles(demo("IDEAL-CT")[0]);
  await expect(warning).toBeVisible();
  await expect(page.getByText("Check the file template for IDEALCT Demo File 1.xlsx.")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Column 1 is “Time”, but it is read as the displacement. Column 2 is “STROKE”, but it is read as the load.");
  await template.selectOption({ label: "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond" });
  await expect(page.getByText("up to 14.49 mm and 21.54 kN")).toBeVisible();
  await expect(warning).toBeHidden();
  await template.selectOption({ label: "Default - IDEAL-CT" });
  await expect(warning).toBeVisible();
  await page.getByLabel("Thickness (mm) for IDEALCT Demo File 1.xlsx").fill("62");
  await page.getByLabel("Diameter (mm) for IDEALCT Demo File 1.xlsx").fill("150");
  await page.getByRole("button", { name: "Save 1 file" }).click();

  await expect(page.getByText("Check the file template of IDEALCT Demo File 1.xlsx.")).toBeVisible();       // beside the saved result too
  await page.getByRole("button", { name: "Edit IDEALCT Demo File 1.xlsx" }).click();
  await page.getByRole("dialog").getByLabel("File template").selectOption({ label: "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond" });
  await page.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(warning).toBeHidden();
  await expect(page.getByRole("table", { name: "IDEAL-CT results" })).toContainText("116.5");
});
