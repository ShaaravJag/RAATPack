import type { Page } from "@playwright/test";
import { demo, load, saved } from "./demo";
import { expect, test } from "./program";

const SIZE = { thickness_mm: 50, ligament_mm: 58 };

/** Click the chart at a displacement, near the top, where there is no curve. */
async function clickAt(page: Page, mm: number) {
  const plot = page.locator(".choosing .chartbox .nsewdrag").first();
  await expect(plot).toBeVisible();
  const x = await page.locator(".choosing .chartbox").evaluate((el: any, at) => el._fullLayout.xaxis.d2p(at), mm);
  await plot.click({ position: { x, y: 12 } });
}

test("an inflection point is chosen on the curve, compared, saved and taken back", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const [first] = await load(program, mix, "scb", demo("SCB").slice(0, 2), [{ dimensions: SIZE }, { dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  const table = page.getByRole("table", { name: "Intermediate Temperature SCB results" }), row = table.getByRole("row", { name: /Demo File 1/ });
  await expect(table.getByRole("columnheader").nth(3)).toHaveText("Flexibility Index (FI)");
  await expect(row).toContainText("7.29");                                        // the automatic point, as in version 3
  await expect(page.getByRole("button", { name: "Choose the inflection point" })).toBeHidden();       // first say which curve
  await row.getByRole("button", { name: "SCB Demo File 1.xlsx", exact: true }).click();
  await page.getByRole("button", { name: "Choose the inflection point" }).click();

  // The tangent runs far below zero, and the axis stays on the curve. The point that was used is on top of the other candidates.
  const drawn = (where: string) => page.locator(where).evaluate((el: any) => ({ range: el._fullLayout.yaxis.range, last: el.data[el.data.length - 1].name, picks: el.data.filter((t: any) => t.hoverinfo !== "skip").length }));
  await expect.poll(async () => (await drawn(".choosing .chartbox")).last).toBe("Inflection point");
  expect((await drawn(".choosing .chartbox")).range).toEqual([0, expect.closeTo(4.31, 2)]);
  expect((await drawn(".choosing .chartbox")).picks).toBe(1);                      // only the curve itself takes a click

  const box = page.getByRole("region", { name: "Choose the inflection point" }), compare = box.getByRole("table", { name: "Before and after" });
  await expect(box.getByRole("button", { name: "Save" })).toBeDisabled();
  await clickAt(page, 2.6);
  await expect(compare.getByRole("columnheader").nth(2)).toHaveText(/^Chosen at 2\.(59|60|61)\d mm$/);
  await clickAt(page, 2.27);
  await expect(compare.getByRole("columnheader").nth(2)).toHaveText(/^Chosen at 2\.2[67]\d mm$/);
  await expect(compare.getByRole("row", { name: /Flexibility/ }).getByRole("cell").first()).toHaveText("7.29");
  await expect(compare.getByRole("row", { name: /Max Load/ }).getByRole("cell")).toHaveText(["3.31", "3.31"]);
  expect(await saved(program, mix)).toHaveLength(2);
  expect((await saved(program, mix))[0].results).toHaveLength(1);                 // nothing is saved by trying

  const shown = await compare.getByRole("row", { name: /Flexibility/ }).getByRole("cell").nth(1).textContent();
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toBeHidden();
  const [run] = await saved(program, mix);
  expect(run.values.flexibility_index.toFixed(2)).toBe(shown);
  expect((await program.ask(`/mixes/${mix.id}/tests/${run.id}/points`)).rows.map((r: number[]) => r[1])).toContain(run.inputs.picks.inflection);       // a reading of the curve, with every digit
  await expect(row).toContainText(`Inflection point chosen at ${run.inputs.picks.inflection.toFixed(3)} mm`);

  await page.getByRole("button", { name: "Edit SCB Demo File 1.xlsx" }).click();
  const edit = page.getByRole("dialog");
  await expect(edit.getByRole("listitem")).toContainText(["Flexibility Index (FI) 7.29", "Inflection point: automatic → chosen at 2.2"]);
  await edit.getByLabel("File template").selectOption({ label: "Default - SCB" });
  await expect(edit.getByText("what was chosen on it is cleared: Inflection point chosen at")).toBeVisible();
  await edit.getByRole("button", { name: "Cancel" }).click();

  await page.getByRole("button", { name: "Use the automatic inflection point" }).click();
  await expect(row).toContainText("7.29");
  await expect(row).not.toContainText("chosen at");
  const [back] = await saved(program, mix);
  expect(back.values).toEqual(first.values);
  expect(back.results).toHaveLength(3);
});

test("the newest click always counts, however quickly it follows the last one", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "scb", demo("SCB").slice(0, 1), [{ dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Choose the inflection point" }).click();
  await expect(page.locator(".choosing .chartbox .nsewdrag").first()).toBeVisible();
  for (const mm of [2.6, 2.27, 2.9, 2.4, 3.1, 2.2, 2.7]) {
    // The first click and the next one land within a tenth of a second, which Plotly calls a double-click.
    await clickAt(page, mm - 0.1);
    await clickAt(page, mm);
    await expect.poll(async () => Math.abs(parseFloat((await page.locator(".choosing th.n").nth(1).textContent())!.replace(/^\D+/, "")) - mm)).toBeLessThan(0.02);
  }
});

test("a curve without a clear inflection point asks for one, and only takes a point after the peak", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  // The load falls faster and faster, so the curve never bends back.
  const rows = [...Array.from({ length: 100 }, (_, i) => [i / 99, 3 * i / 99]), ...Array.from({ length: 299 }, (_, i) => [1 + 3 * (i + 1) / 299, 3 - 2.95 * ((i + 1) / 299) ** 2])];
  await page.goto(`/#/mix/${mix.id}/add-test?test=scb`);
  await expect(page.getByText("The end of each curve is trimmed at 0.1 kN")).toBeVisible();
  await page.getByLabel("File template").selectOption({ label: "Default - SCB" });
  await page.locator("input[type=file]").setInputFiles({ name: "stopped.csv", mimeType: "text/csv", buffer: Buffer.from(rows.map(r => r.join(",")).join("\n")) });
  await page.getByLabel("Thickness (mm) for stopped.csv").fill("50");
  await page.getByLabel("Ligament Length (mm) for stopped.csv").fill("58");
  await page.getByRole("button", { name: "Save 1 file" }).click();

  const warning = page.getByText("no inflection point could be found after the peak");
  await expect(warning).toBeVisible();
  await expect(page.getByRole("table", { name: "Intermediate Temperature SCB results" })).toContainText("Inflection point needed");
  await page.getByRole("button", { name: "Choose the point" }).click();
  const box = page.getByRole("region", { name: "Choose the inflection point" }), at = box.getByLabel("Or type the displacement (mm)");
  await at.fill("0.5");
  await at.press("Enter");
  await expect(box.getByRole("alert")).toContainText("should be after the peak, between 1.000 and");
  await expect(box.getByRole("button", { name: "Save" })).toBeDisabled();
  await at.fill("3.25");
  await at.press("Enter");
  await expect(box.getByRole("columnheader", { name: "Chosen at 3.250 mm" })).toBeVisible();
  await box.getByRole("button", { name: "Save" }).click();
  await expect(warning).toBeHidden();
  expect((await saved(program, mix))[0].inputs.picks).toEqual({ inflection: 3.25 });
});

test("the start is trimmed, moved on the whole curve, and put back", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const [first] = await load(program, mix, "scb", demo("SCB").slice(0, 1), [{ dimensions: SIZE }]);
  await page.goto(`/#/mix/${mix.id}`);
  const box = page.getByRole("region", { name: "Choose the start of the curve" }), curveStart = () => page.locator(".testcard .chartbox").first().evaluate((el: any) => el.data.find((t: any) => /Demo File/.test(t.name)).x[0]);
  await page.getByRole("button", { name: "Trim the start" }).click();
  await clickAt(page, 0.5);
  await expect(box.getByRole("columnheader", { name: /^Starting at 0\.(49|50)\d mm$/ })).toBeVisible();
  await box.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("table", { name: /SCB results/ })).toContainText(/Start trimmed at 0\.(49|50)\d mm/);
  await expect.poll(curveStart).toBeCloseTo(0.5, 1);

  await page.getByRole("button", { name: "Trim the start" }).click();
  await expect.poll(curveStart).toBeCloseTo(0, 5);                                // the whole curve is back to choose from
  await clickAt(page, 0.2);
  await expect(box.getByRole("columnheader", { name: /^Starting at 0\.(19|20)\d mm$/ })).toBeVisible();
  await box.getByRole("button", { name: "Cancel" }).click();
  await expect.poll(curveStart).toBeCloseTo(0.5, 1);                              // cancelled, so the saved trim stays
  expect((await saved(program, mix))[0].results).toHaveLength(2);

  await page.getByRole("button", { name: "Data of SCB Demo File 1.xlsx" }).click();
  await expect(page.getByRole("dialog").getByText("after the file template was applied and the curve was trimmed")).toBeVisible();
  await page.getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Undo the trim" }).click();
  await expect.poll(async () => (await saved(program, mix))[0].values).toEqual(first.values);
});
