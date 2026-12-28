import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import type { Page } from "@playwright/test";
import { demo, load, sample, saved, TEMPLATES } from "./demo";
import { expect, test } from "./program";
import { SLOWER } from "./slower";

const EXAMPLES = resolve("../example-data"), MADE_UP = "Example data. Everything in this mix is made up. None of it was measured.";
const banner = (page: Page) => page.getByRole("note").filter({ hasText: "Example data." });
/** Every chart on the page is drawn, and says that it is example data. */
async function chartsAreMarked(page: Page, least = 1) {
  await expect.poll(() => page.locator(".chartbox").count(), { timeout: 30_000 * SLOWER }).toBeGreaterThanOrEqual(least);
  await expect.poll(async () => (await page.locator(".chartbox").count()) - (await page.locator(".chartbox .annotation", { hasText: "Example data" }).count()), { timeout: 30_000 * SLOWER }).toBe(0);
}

test("the example mixes are added with one button, and every page and chart of them is marked", async ({ page, program }) => {
  test.setTimeout(120_000 * SLOWER);
  await program.ask("/person", "PUT", { name: "Test Person" });
  await page.goto("/");
  await expect(page.getByText("No mixes yet")).toBeVisible();
  await page.getByRole("button", { name: "Add the example mixes" }).click();
  await expect(page.getByText("This takes about ten seconds")).toBeVisible();
  await expect(page.getByRole("row", { name: /^Example Mix A Example data/ })).toBeVisible({ timeout: 60_000 * SLOWER });
  await expect(page.getByRole("row", { name: /^Example Mix B Example data/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add the example mixes" })).toHaveCount(0);
  await expect(banner(page)).toHaveCount(0);                      // the list is not about one mix

  await page.getByLabel("Find a mix or a sample").fill("AMPT 1");
  await expect(page.getByRole("table", { name: "Samples found" }).getByRole("row", { name: /Example Mix A Example data/ })).toBeVisible();

  const mix = (await program.ask("/mixes")).find((m: { name: string }) => m.name === "Example Mix A");
  const { samples } = await program.ask(`/mixes/${mix.id}/samples`), [dm] = await program.ask(`/mixes/${mix.id}/dynamic-modulus`);
  const at = `/#/mix/${mix.id}`, tested = (await saved(program, mix))[0].inputs.samples[0].id;
  expect(samples.length).toBe(87);
  for (const [path, heading, charts] of [["", "Example Mix A", 9], ["/side-by-side", "Side by side", 1], ["/report", "Report", 0], ["/add-test", "Add a test", 0], [`/sample/${tested}`, "62 · 1", 0], [`/dynamic-modulus?test=${dm.id}`, "Dynamic Modulus", 1]] as const) {
    await page.goto(at + path);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(heading);
    await expect(banner(page)).toHaveText(MADE_UP);
    if (charts) await chartsAreMarked(page, charts);
  }
  await page.goto(at);
  await chartsAreMarked(page, 9);                                  // one for each test with a chart on this page
  await page.locator("main.main").evaluate(e => e.scrollTo(0, e.scrollHeight));
  await expect(banner(page)).toBeInViewport();                     // also far down a long page

  await page.getByRole("link", { name: "Reports" }).first().click();
  const scb = page.getByRole("region", { name: "Intermediate Temperature SCB" });
  await scb.getByRole("button", { name: "CSV", exact: true }).click();
  await expect(scb.getByRole("status")).toContainText("Saved: ", { timeout: 20_000 * SLOWER });
  const lines = readFileSync(join(program.folder, "exports", (await scb.getByRole("status").locator("b").textContent())!), "utf8").trim().split("\r\n");
  expect(lines.length).toBeGreaterThan(8);
  expect(lines.slice(1).filter(l => !l.includes(MADE_UP))).toEqual([]);
});

test("a mix is marked as soon as example samples are pasted, and until the last of them is gone", async ({ page, program }) => {
  const mix = await program.withMix("Practice");
  await page.goto(`/#/mix/${mix.id}?tab=115`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Practice");
  await expect(banner(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Paste samples" }).first().click();
  await page.locator("textarea").fill(["Example Mix B, 115 mm. Example data, made up", "Sample Type\tSample ID\tWt in Air (grams)\tWt in Water (grams)\tSSD Water (grams)\tWater Temp (°C)\tCorrection (k) Factor\tSpecific Gravity\tSpecific Gravity\tAir Voids (%)",
    "115\t1\t4746.9\t2703.7\t4753.9\t25.0\t1.000000\t2.315\t2.495\t7.2"].join("\n"));
  await page.getByRole("button", { name: "Save 1 sample in 115 mm" }).click();
  await expect(banner(page)).toHaveText(MADE_UP);

  const own = await sample(program, mix, "115", "2", "compacted", 7);
  await page.reload();
  await expect(banner(page)).toHaveText("Example data. 1 of the 2 samples in this mix is made up, and was not measured.");
  const { samples } = await program.ask(`/mixes/${mix.id}/samples`);
  await page.goto(`/#/mix/${mix.id}/sample/${own}`);
  await program.ask(`/mixes/${mix.id}/samples/remove`, "POST", { samples: samples.filter((s: { id: string }) => s.id !== own).map((s: { id: string }) => s.id) });
  await page.goto(`/#/mix/${mix.id}`);
  await page.reload();
  await expect(page.getByText("115 · 2")).toBeVisible();
  await expect(banner(page)).toHaveCount(0);
});

test("an example file is pointed out before it is saved, and a file of the lab is not", async ({ page, program }) => {
  const mix = await program.withMix("Practice");
  await page.goto(`/#/mix/${mix.id}/add-test`);
  await page.getByRole("radio", { name: /HT-IDT/ }).check();
  await page.getByLabel("File template").selectOption(TEMPLATES.htidt);
  const files = page.locator("input[type=file]");
  await files.setInputFiles(demo("HTIDT")[0]);
  await expect(page.locator(".chartbox .main-svg").first()).toBeVisible();
  await expect(page.getByText("made-up file")).toHaveCount(0);
  await expect(page.locator(".chartbox .annotation", { hasText: "Example data" })).toHaveCount(0);
  await files.setInputFiles(join(EXAMPLES, "Example Mix B/HT-IDT/Example B HT-IDT 4.csv"));
  await expect(page.getByText("Example B HT-IDT 4.csv is a made-up file to practice with.")).toBeVisible();
  await chartsAreMarked(page);
});

test("a mix of the lab has no mark on any page", async ({ page, program }) => {
  const mix = await program.withMix("Route 1"), used = await sample(program, mix, "115", "1", "compacted");
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ dimensions: { diameter_mm: 150, thickness_mm: 62 }, sample: used }]);
  for (const path of ["", "/side-by-side", "/report", "/add-test", `/sample/${used}`]) {
    await page.goto(`/#/mix/${mix.id}${path}`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Example data")).toHaveCount(0);
  }
  expect(readFileSync(join(EXAMPLES, "README.md"), "utf8")).toContain("made up");
});
