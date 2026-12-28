import { demo, load, saved } from "./demo";
import { expect, test } from "./program";

const COLD = { thickness_mm: 25, radius_mm: 75, notch_mm: 15 }, DCT = { diameter_mm: 150, thickness_mm: 50, ligament_mm: 83 };
const NAME = "Cold Temperature SCB results";

test("Cold SCB files are loaded, and the fitted tail is counted for all, some or no samples", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=cold_scb`);
  await expect(page.getByText("you can leave the tail out for any sample")).toBeVisible();
  await page.getByLabel("File template").selectOption({ label: "MTS TWSX 4-channel (stroke m, load N) - Cold SCB" });
  const files = demo("Cold SCB").filter(f => /File [145]\./.test(f));
  await page.locator("input[type=file]").setInputFiles(files);
  for (const n of [1, 4, 5]) for (const [label, value] of [["Thickness (mm)", 25], ["Radius (mm)", 75], ["Notch Length (mm)", 15]])
    await page.getByLabel(`${label} for Cold SCB Demo File ${n}.xlsx`).fill(String(value));
  await page.getByRole("button", { name: "Save 3 files" }).click();

  const table = page.getByRole("table", { name: NAME }), row = (n: number) => table.getByRole("row", { name: new RegExp(`Demo File ${n}`) }), main = (n: number) => row(n).locator("td.main");
  await expect(table.getByRole("columnheader").nth(3)).toHaveText("Fracture Energy (J/m2)");
  await expect(main(4)).toHaveText("1586");                                        // the numbers in version 2's report
  await expect(main(5)).toHaveText("1355");
  await expect(row(1)).toContainText("No tail could be fitted");
  await expect(page.getByText("Cold SCB Demo File 1.xlsx: no tail could be fitted, so the fracture energy is without one")).toBeVisible();
  const tails = page.getByRole("form", { name: "Fitted tails" }), box = (n: number) => tails.getByRole("checkbox", { name: `Cold SCB Demo File ${n}.xlsx` });
  await expect(tails.getByRole("checkbox")).toHaveCount(2);                        // not for the one without a tail
  await expect(box(4)).toBeChecked();
  await expect(tails).toContainText("Cold SCB Demo File 4.xlsx 1440 → 1586");
  const first = await saved(program, mix);

  await box(4).uncheck();                                                          // some
  await expect(main(4)).toHaveText("1586");
  expect((await saved(program, mix)).map((r: any) => r.results.length)).toEqual([1, 1, 1]);        // nothing is saved yet
  await tails.getByRole("button", { name: "Cancel" }).click();
  await expect(box(4)).toBeChecked();
  await box(4).uncheck();
  await tails.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(main(4)).toHaveText("1440");
  await expect(row(4)).toContainText("Fitted tail left out");
  await expect(row(5)).toContainText("Fitted tail counted");
  expect((await saved(program, mix)).map((r: any) => r.results.length)).toEqual([1, 2, 1]);        // only the one that changed

  await page.getByRole("button", { name: "Edit Cold SCB Demo File 4.xlsx" }).click();
  const edit = page.getByRole("dialog");
  await expect(edit.getByRole("listitem")).toContainText(["Fracture Energy (J/m2) 1586", "Fracture Energy (J/m2) 1440. Fitted tail: counted → left out"]);
  await expect(edit.getByRole("definition").filter({ hasText: "Fitted tail left out" })).toBeVisible();
  await edit.getByRole("button", { name: "Cancel" }).click();

  await tails.getByRole("button", { name: "None" }).click();
  await tails.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(main(5)).toHaveText("1318");
  await expect(main(4)).toHaveText("1440");
  await tails.getByRole("button", { name: "All" }).click();
  await tails.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(main(4)).toHaveText("1586");
  await expect(main(5)).toHaveText("1355");
  expect((await saved(program, mix)).map((r: any) => r.values)).toEqual(first.map((r: any) => r.values));
});

test("the Cold SCB chart stays on the curve and colours only what counts", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "cold_scb", demo("Cold SCB").slice(3, 4), [{ dimensions: COLD }]);
  await page.goto(`/#/mix/${mix.id}`);
  const drawn = () => page.locator(".testcard .chartbox").first().evaluate((el: any) => ({ names: el.data.map((t: any) => t.name), x: el._fullLayout.xaxis.range, y: el._fullLayout.yaxis.range }));
  await expect.poll(async () => (await drawn()).names).toEqual(["W", "W_tail", "Cold SCB Demo File 4.xlsx", "Pre-peak stiffness", "Extrapolated tail", "Tail fit start (60 %)", "Peak"]);
  expect((await drawn()).x).toEqual([0, expect.closeTo(2.466, 2)]);
  expect((await drawn()).y).toEqual([0, expect.closeTo(3.441, 2)]);
  await expect(page.getByText("COD gauge vs time")).toBeVisible();
  await page.getByRole("checkbox", { name: "Cold SCB Demo File 4.xlsx" }).uncheck();
  await page.getByRole("button", { name: "Save and calculate again" }).click();
  await expect.poll(async () => (await drawn()).names).toEqual(["W", "Cold SCB Demo File 4.xlsx", "Pre-peak stiffness", "Extrapolated tail", "Tail fit start (60 %)", "Peak"]);
});

test("DCT files give version 2's numbers, with every channel in the data view", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=dct`);
  const template = page.getByLabel("File template"), warning = page.getByText("The highest load is the very first reading.");
  await template.selectOption({ label: "MTS TWSX 4-channel (stroke m, load N) - Cold SCB" });
  await page.locator("input[type=file]").setInputFiles(demo("DCT")[0]);
  await expect(warning).toBeVisible();                                             // the load is read the wrong way round
  await template.selectOption({ label: "MTS TWSX 4-channel (stroke mm, load kN) - DCT" });
  await expect(warning).toBeHidden();
  for (const [label, value] of [["Diameter (mm)", 150], ["Thickness (mm)", 50], ["Ligament (mm)", 83]]) await page.getByLabel(`${label} for DCT Demo File 1.xlsx`).fill(String(value));
  await page.getByRole("button", { name: "Save 1 file" }).click();
  const row = page.getByRole("table", { name: "DCT results" }).getByRole("row", { name: /Demo File 1/ });
  await expect(row.locator("td.main")).toHaveText("601.1");
  await expect(page.getByText("CMOD vs time (rate check)")).toBeVisible();
  await expect(page.getByRole("form", { name: "Fitted tails" })).toBeHidden();
  await expect(page.getByRole("button", { name: "Trim the start" })).toBeHidden();
  await page.getByRole("button", { name: "Data of DCT Demo File 1.xlsx" }).click();
  await expect(page.getByRole("table", { name: "Readings" }).getByRole("columnheader")).toHaveText(["Reading", "Time (s)", "Stroke (mm)", "Load (kN)", "COD (mm)", "Fitted CMOD (mm)"]);
  expect((await saved(program, mix))[0].inputs.dimensions).toEqual(DCT);
});
