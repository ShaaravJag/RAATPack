import { readFileSync } from "node:fs";
import type { Page } from "@playwright/test";
import { demo, load, sample, saved } from "./demo";
import { expect, type Program, test } from "./program";
import { SLOWER } from "./slower";

const AT = { temperature_c: 25, speed_mm_min: 50 }, SIZES = { thickness_mm: 50, ligament_mm: 59 };
const panel = (page: Page, name: string) => page.getByRole("region", { name: new RegExp(`^${name}`) });
const points = (page: Page, name: string) => panel(page, name).locator(".chartbox").first().evaluate((el: any) => (el.data ?? []).map((t: any) => ({ name: t.name, x: t.x[0], y: t.y[0], color: t.marker.color, symbol: t.marker.symbol })));
/** The average, standard deviation and COV worked out here, apart from the program. */
function statistics(values: number[]) {
  const mean = values.reduce((a, b) => a + b, 0) / values.length, sd = Math.sqrt(values.reduce((a, v) => a + (v - mean) ** 2, 0) / (values.length - 1));
  return { mean, sd, cov: 100 * sd / mean };
}
/** A mix with an SCB file for each of these air voids. */
async function withScb(program: Program, name: string, files: string[], voids: (number | null)[], conditions: object = AT) {
  const mix = await program.withMix(name), ids: string[] = [];
  for (const [i, v] of voids.entries()) ids.push(await sample(program, mix, "SCB", String(i + 1), "cut", v));
  await load(program, mix, "scb", files, ids.map(id => ({ dimensions: SIZES, sample: id, conditions })));
  return mix;
}

test("two mixes stand next to each other with the averages each one has on its own", async ({ page, program }) => {
  const files = demo("SCB"), one = await withScb(program, "North", files.slice(0, 3), [6, 6.2, 6.4]), two = await withScb(program, "South", files.slice(1, 3), [7, 7.2]);
  await page.goto("/");
  expect(readFileSync("../docs/quick-guide.md", "utf8")).toContain("**Compare mixes** on the **Mixes** page");      // a button with another name fails here
  await page.getByRole("link", { name: "Compare mixes" }).click();
  await expect(page.getByRole("heading", { name: "Compare mixes", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Mixes", exact: true })).toHaveClass(/active/);
  await page.getByRole("checkbox", { name: /^North/ }).check();
  await expect(page.getByText("Choose at least one more mix.")).toBeVisible();
  await page.getByRole("checkbox", { name: /^South/ }).check();

  const scb = panel(page, "Intermediate Temperature SCB"), table = scb.getByRole("table");
  await expect(scb.getByRole("heading", { level: 3 })).toHaveText("25 °C, 50 mm/min")                      // ageing is only named where it differs;
  const { columns } = (await program.ask(`/compare?mix=${one.id}&mix=${two.id}`)).tests[0], main = columns[0];
  for (const [mix, name, voids] of [[one, "North", 6.2], [two, "South", 7.1]] as const) {
    const values = (await saved(program, mix)).map((r: any) => r.values[main.key]), s = statistics(values), row = table.getByRole("row", { name: new RegExp(`^${name}`) });
    await expect(row.locator("td.main")).toHaveText(new RegExp(`^${s.mean.toFixed(main.decimals)}SD ${s.sd.toFixed(main.decimals)}COV ${s.cov.toFixed(1)}%$`));
    await expect(row.locator("td.n").first()).toHaveText(new RegExp(`^${voids.toFixed(2)}`));
    await expect(row).toContainText(`${values.length} samples`);
    await expect(row).toContainText(values.map((_: number, i: number) => `SCB · ${i + 1}`).join("; "));        // the sample numbers are always there
  }
  await expect(scb.getByText("The average air voids go from 6.2% for North to 7.1% for South, which is more than 0.5 percentage points apart.")).toBeVisible();

  // Every sample behind an average, and the same samples on the chart.
  await table.getByRole("button", { name: /^Show every sample of South/ }).click();
  const south = await saved(program, two);
  for (const [i, r] of south.entries()) await expect(table.getByRole("row", { name: new RegExp(`^SCB · ${i + 1}`) }).locator("td.main")).toHaveText(r.values[main.key].toFixed(main.decimals));
  await expect.poll(async () => (await points(page, "Intermediate")).length).toBe(5);
  const drawn = await points(page, "Intermediate");
  expect(drawn.map((p: any) => p.name)).toEqual(["North, SCB · 1", "North, SCB · 2", "North, SCB · 3", "South, SCB · 1", "South, SCB · 2"]);
  expect(drawn.map((p: any) => p.x)).toEqual([6, 6.2, 6.4, 7, 7.2]);
  expect(drawn.slice(3).map((p: any) => p.y)).toEqual(south.map((r: any) => r.values[main.key]));
  expect([new Set(drawn.map((p: any) => p.color)).size, new Set(drawn.map((p: any) => p.symbol)).size]).toEqual([2, 2]);
  const other = columns[1];
  await scb.getByLabel(/^Result of .* on the chart/).selectOption(other.key);
  await expect.poll(async () => (await points(page, "Intermediate")).slice(3).map((p: any) => p.y)).toEqual(south.map((r: any) => r.values[other.key]));

  // Going back from a mix shows the same comparison, and no word on the page says which mix is better.
  await table.getByRole("link", { name: "South" }).click();
  await expect(page.getByRole("heading", { name: "Side by side" })).toBeVisible();
  await page.goBack();
  await expect(scb.getByRole("table")).toBeVisible();
  expect(await page.locator("main").innerText()).not.toMatch(/better|worse|best|pass|fail\b|significant/i);
});

test("results from other conditions are listed apart, with the reason", async ({ page, program }) => {
  const files = demo("SCB"), one = await withScb(program, "North", files.slice(0, 1), [7]), two = await withScb(program, "South", files.slice(1, 2), [7], { temperature_c: 15, speed_mm_min: 50 });
  const three = await withScb(program, "West", files.slice(2, 3), [7], { temperature_c: 25 });
  await page.goto(`/#/mix/${one.id}/side-by-side`);
  await page.getByRole("link", { name: "Compare with other mixes" }).click();
  await expect(page.getByRole("checkbox", { name: /^North/ })).toBeChecked();
  await page.getByRole("checkbox", { name: /^South/ }).check();
  await page.getByRole("checkbox", { name: /^West/ }).check();
  await expect(page.getByText("These mixes have no results that are known to come from the same conditions.")).toBeVisible();
  const alone = page.getByRole("table", { name: "Not compared" });
  await expect(alone.getByRole("row", { name: /North 25 °C, 50 mm\/min/ })).toContainText("None of the other mixes has results from the same conditions.");
  await expect(alone.getByRole("row", { name: /South 15 °C, 50 mm\/min/ })).toContainText("None of the other mixes has results from the same conditions.");
  await expect(alone.getByRole("row", { name: /West/ })).toContainText("The loading speed was not entered");

  // Once the speed is entered, it is compared with the only mix that was tested in the same way.
  const [run] = await saved(program, three);
  await program.ask(`/mixes/${three.id}/tests/${run.id}`, "PATCH", { conditions: AT });
  await page.reload();
  const table = panel(page, "Intermediate Temperature SCB").getByRole("table");
  await expect(table.getByRole("row", { name: /^(North|West)/ })).toHaveCount(2);
  await expect(table.getByText("South")).toHaveCount(0);
  await expect(alone.getByRole("row")).toHaveCount(2);                                                    // the heading, and South
  await expect(alone.getByRole("row", { name: /South/ })).toBeVisible();
  expect(two.id).toBeTruthy();
});

test("a doubtful file, a left out sample and missing air voids are said where the averages are", async ({ page, program }) => {
  const files = demo("SCB"), one = await withScb(program, "North", files.slice(0, 3), [7, 7, null]), two = await withScb(program, "South", files.slice(0, 1), [7]);
  const runs = await saved(program, one);
  await program.ask(`/mixes/${one.id}/samples/${runs[0].inputs.samples[0].id}`, "PATCH", { air_voids_pct: 5 });
  await page.goto(`/#/compare?mix=${one.id}&mix=${two.id}`);
  const scb = panel(page, "Intermediate Temperature SCB");
  await expect(scb.getByText("Check North before using its average.")).toBeVisible({ timeout: 15_000 * SLOWER });
  await expect(scb.getByText(/^SCB · 1: .*are now 5\.0%/)).toBeVisible();
  await expect(scb.getByText("Check South")).toHaveCount(0);
  await expect(scb.getByText("1 sample without air voids is not on the chart.")).toBeVisible();
  await program.ask(`/mixes/${one.id}/side-by-side/leave-out`, "POST", { run: runs[1].id, reason: "Cracked" });
  await page.reload();
  const row = scb.getByRole("row", { name: /^North/ });
  await expect(row).toContainText("2 of 3 samples");
  await expect(row).toContainText("(not in it: SCB · 2)");
  await scb.getByRole("button", { name: /^Show every sample of North/ }).click();
  await expect(scb.getByRole("row", { name: /^SCB · 2/ })).toContainText("Left out: Cracked (Test Person)");
  await expect.poll(async () => (await points(page, "Intermediate")).map((p: any) => p.name)).toEqual(["North, SCB · 1", "South, SCB · 1"]);
});

test("the example mixes are compared test by test, and are marked as example data", async ({ page, program }) => {
  test.setTimeout(120_000 * SLOWER);
  await program.withMix("Own mix");
  const [a, b] = (await program.ask("/examples", "POST")).map((m: { id: string }) => m.id);
  await page.goto(`/#/compare?mix=${a}&mix=${b}&mix=gone`);
  await expect(page.getByText("A mix in this address is not on this computer.")).toBeVisible();
  await expect(page.locator(".chartbox .main-svg").first()).toBeVisible({ timeout: 30_000 * SLOWER });
  for (const name of ["IDEAL-CT", "Hamburg", "HT-IDT", "Intermediate Temperature SCB"]) {
    await expect(panel(page, name).getByRole("row", { name: /^Example Mix [AB] Example data/ })).toHaveCount(2);
  }
  await expect.poll(async () => (await page.locator(".chartbox").count()) - (await page.locator(".chartbox .annotation", { hasText: "Example data" }).count())).toBe(0);
  await expect(panel(page, "Hamburg").getByRole("table").first()).toContainText("wheels");
  const alone = page.getByRole("table", { name: "Not compared" });
  await expect(alone.getByRole("row", { name: /^Dynamic Modulus/ })).toContainText("Dynamic Modulus tests of different mixes are not compared here yet.");
  await expect(alone.getByRole("row", { name: /^IDEAL-CT .*aged \(LTOA\)/ })).toContainText("None of the other mixes");

  // A mix of the lab keeps its colour, and is not marked.
  await page.getByRole("checkbox", { name: /^Example Mix A/ }).uncheck();
  await expect(page.getByText("Choose at least one more mix.")).toBeVisible();
  await page.getByRole("checkbox", { name: /^Own mix/ }).check();
  await expect(alone.getByRole("row").nth(1)).toBeVisible();
  await expect(alone.getByRole("link", { name: "Own mix" })).toHaveCount(0);
});
