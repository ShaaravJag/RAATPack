import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { demo, load, sample, saved } from "./demo";
import { expect, test } from "./program";

const SIZE = { thickness_mm: 62, diameter_mm: 150 };

test("several files side by side, with the numbers of version 2's report", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const one = await sample(program, mix, "115", "1", "compacted", 7.3);
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 3), [{ sample: one, dimensions: SIZE }, { dimensions: SIZE, air_voids_pct: 7 }, { dimensions: { diameter_mm: 150 } }]);
  await page.goto(`/#/mix/${mix.id}`);
  const table = page.getByRole("table", { name: "IDEAL-CT results" });
  await expect(table.getByRole("columnheader").nth(3)).toHaveText("CT Index");
  const row = (n: number) => table.getByRole("row", { name: new RegExp(`Demo File ${n}`) }).first();
  await expect(row(1)).toContainText("7.3compacted116.5");
  await expect(row(2)).toContainText("7.0typed109.0");
  await expect(table.getByText(/Not calculated: .*Thickness \(mm\)/)).toBeVisible();       // the missing one is named

  const legend = page.locator(".testcard .chartbox .legendtext");
  await expect(legend).toHaveText(["115 · 1", "IDEALCT Demo File 2.xlsx", "IDEALCT Demo File 3.xlsx"]);
  await table.getByRole("button", { name: "115 · 1", exact: true }).click();
  await expect(legend).toHaveText(["Work (Gf)", "115 · 1", "IDEALCT Demo File 2.xlsx", "IDEALCT Demo File 3.xlsx", "85–65 % slope window", "Slope S", "L (75 % of peak)", "Peak"]);
});

test("a correction adds a result, and the earlier one stays in the record", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  const edit = page.getByRole("button", { name: "Edit IDEALCT Demo File 1.xlsx" }), box = page.getByRole("dialog");
  await edit.click();
  await box.getByLabel("Thickness (mm)").fill("");
  await box.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(box.getByRole("alert")).toHaveText("Enter Thickness (mm).");
  await box.getByLabel("Thickness (mm)").fill("61");
  await box.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(box).toBeHidden();
  const [run] = await saved(program, mix);
  expect(run.results.map((r: any) => r.changed)).toEqual([[], [{ field: "Thickness (mm)", old: 62, new: 61 }]]);
  await expect(page.getByRole("table", { name: "IDEAL-CT results" })).toContainText(run.values.CT_index.toFixed(1));

  await edit.click();
  await expect(box.getByRole("listitem")).toContainText(["CT Index 116.5", "Thickness (mm): 62 → 61"]);
  await expect(box.getByText(run.file_sha256)).toBeVisible();
  await box.getByRole("button", { name: "Remove file" }).click();
  await box.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByText("No tests yet.")).toBeVisible();
});

test("a sample corrected later is pointed out, and only a person updates the result", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const one = await sample(program, mix, "115", "1", "compacted", 7.3);
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ sample: one, dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("region", { name: "Samples" }).getByRole("button", { name: "Edit 115 · 1" }).click();
  await page.getByRole("dialog").getByLabel("Air voids (%)").fill("7.4");
  await page.getByRole("button", { name: "Save changes" }).click();
  const note = page.getByText("The air voids of 115 · 1 are now 7.4%. This result was saved with 7.3%.");
  await expect(note).toBeVisible();
  expect((await saved(program, mix))[0].inputs.air_voids.pct).toBe(7.3);
  await page.getByRole("button", { name: "Calculate again" }).click();
  await expect(note).toBeHidden();
  expect((await saved(program, mix))[0].inputs.air_voids.pct).toBe(7.4);
});

test("HT-IDT, Bond Strength and Beam Fatigue run, with version 3's lines on the chart", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "htidt", demo("HTIDT").slice(0, 1), [{ dimensions: { thickness_mm: 150, diameter_mm: 150 } }]);
  await load(program, mix, "bond", demo("Bond Strength").slice(0, 1), [{ dimensions: { length_mm: 50, diameter_mm: 150 } }]);
  await load(program, mix, "beam", demo("BEAM").filter(f => f.includes("#7")), [{ dimensions: {} }]);
  await page.goto(`/#/mix/${mix.id}`);
  const expected: [string, string, string[]][] = [["HT-IDT", "IDT Strength (kPa)", ["Peak"]], ["Bond Strength", "Bond Strength (psi)", ["Peak"]],
    ["Beam Fatigue", "AASHTO nf,50", ["AASHTO exponential fit", "NM × N", "6th-order fit", "nf,50 (ASTM)"]]];
  for (const [name, main, lines] of expected) {
    const card = page.locator(".testcard").filter({ has: page.getByRole("heading", { name }) });
    await expect(card.getByRole("columnheader").nth(3)).toHaveText(main);
    await expect(card.locator(".legendtext").filter({ hasNotText: /csv|xlsx/ })).toHaveText(lines);
  }
  await expect(page.getByRole("table", { name: "Beam Fatigue results" })).toContainText("1.33e+3");      // written as version 3 writes it
});

test("the readings can be looked at, and the original file comes back unchanged", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const [file] = demo("IDEAL-CT");
  await load(program, mix, "ideal_ct", [file], [{ dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Data of IDEALCT Demo File 1.xlsx" }).click();
  const box = page.getByRole("dialog");
  await expect(box.getByText("1,739 readings from IDEALCT Demo File 1.xlsx")).toBeVisible();
  await expect(box.getByRole("columnheader")).toHaveText(["Reading", "Displacement (mm)", "Force (kN)"]);
  await expect(box.getByRole("row")).toHaveCount(1740);
  const [download] = await Promise.all([page.waitForEvent("download"), box.getByRole("link", { name: "Save the original file" }).click()]);
  expect(download.suggestedFilename()).toBe(basename(file));
  expect(readFileSync(await download.path()).equals(readFileSync(file))).toBe(true);
});
