import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { demo, load, ready, sample, saved } from "./demo";
import { expect, Program, test } from "./program";

const input = (page: Page) => page.getByLabel("Open a mix file");

test("a mix goes to another computer as one file, with the first computer's files gone", async ({ page, program }, info) => {
  const mix = await program.withMix("Example"), used = await sample(program, mix, "SCB", "1", "cut", 6.1);
  const [run] = await load(program, mix, "scb", demo("SCB").slice(0, 1), [{ dimensions: { thickness_mm: 50, ligament_mm: 59 }, sample: used, conditions: { temperature_c: 25 } }]);
  await ready(program, mix, { curves: ["ea"] });
  const before = await saved(program, mix), side = await program.ask(`/mixes/${mix.id}/side-by-side`), curves = await program.ask(`/mixes/${mix.id}/dynamic-modulus`);

  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Save as one file" }).click();
  const panel = page.getByRole("region", { name: "Save as one file" });
  await panel.getByRole("button", { name: "Save the file" }).click();
  await expect(panel.getByRole("status")).toContainText("Saved: Example_");
  const [download] = await Promise.all([page.waitForEvent("download"), panel.getByRole("link", { name: "Download" }).click()]);
  expect(download.suggestedFilename()).toMatch(/^Example_\d{8}-\d{6}\.raatmix$/);
  const file = info.outputPath(download.suggestedFilename());
  await download.saveAs(file);
  const opened: string[] = [];                       // the tests never really open a program
  await page.route(/\/open$/, route => { opened.push(new URL(route.request().url()).pathname); return route.fulfill({ json: { ok: true } }); });
  await panel.getByRole("button", { name: "Show the folder" }).click();
  await expect.poll(() => opened).toEqual(["/api/reports-folder/open"]);
  await page.unroute(/\/open$/);
  await page.goto("about:blank");
  rmSync(join(program.folder, "files"), { recursive: true });

  const other = new Program();
  await other.start();
  try {
    await other.ask("/person", "PUT", { name: "Second Person" });
    await page.goto(other.url);
    await expect(page.getByText("No mixes yet")).toBeVisible();
    await input(page).setInputFiles(file);
    await expect(page.getByRole("heading", { name: "Example", level: 1 })).toBeVisible();
    await expect(page.getByText("by Test Person")).toBeVisible();
    expect(await saved(other, mix)).toEqual(before);
    expect(await other.ask(`/mixes/${mix.id}/side-by-side`)).toEqual(side);
    expect(await other.ask(`/mixes/${mix.id}/dynamic-modulus`)).toEqual(curves);
    const chart = await other.ask(`/mixes/${mix.id}/tests/${run.id}/chart`);
    expect(chart.differs).toBeFalsy();
    await page.goto(`${other.url}/#/mix/${mix.id}/report`);
    await expect(page.getByRole("checkbox", { name: /SCB · 1/ })).toHaveAccessibleName(new RegExp(run.values.flexibility_index.toFixed(2)));
  } finally {
    await other.stop();
    rmSync(other.folder, { recursive: true, force: true });
  }
});

test("a mix that is already here is never replaced", async ({ page, program }, info) => {
  const mix = await program.withMix("Example"), made = await program.ask(`/mixes/${mix.id}/file`, "POST"), file = info.outputPath("Example.raatmix");
  writeFileSync(file, readFileSync(join(program.folder, "exports", made.name)));
  await page.goto("/");
  await input(page).setInputFiles(file);
  await expect(page.getByRole("alert")).toContainText("Example is already on this computer. The file has the same data. Nothing was changed.");
  await expect(page.getByRole("button", { name: "Open as a second copy" })).toHaveCount(0);
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);

  await program.ask(`/mixes/${mix.id}`, "PATCH", { client: "Changed here" });
  await input(page).setInputFiles(file);
  await expect(page.getByRole("alert")).toContainText("The file is older: the one here has 1 change that is not in the file. Nothing was changed.");
  await page.getByRole("button", { name: "Go to the mix" }).click();
  await expect(page.getByText("Changed here")).toBeVisible();
  await page.goBack();
  await input(page).setInputFiles(file);
  await page.getByRole("button", { name: "Open as a second copy" }).click();
  await expect(page.getByRole("heading", { name: "Example (copy)" })).toBeVisible();
  await expect(page.getByText("Changed here")).toHaveCount(0);
  await page.getByRole("link", { name: "All mixes" }).click();
  await expect(page.getByRole("row", { name: /^Example/ })).toHaveCount(2);
  expect((await program.ask(`/mixes/${mix.id}`)).client).toBe("Changed here");
});

test("a damaged file is explained and changes nothing", async ({ page, program }, info) => {
  const mix = await program.withMix("Example"), made = await program.ask(`/mixes/${mix.id}/file`, "POST");
  const whole = readFileSync(join(program.folder, "exports", made.name)), half = info.outputPath("half.raatmix"), good = info.outputPath("good.raatmix");
  writeFileSync(half, whole.subarray(0, whole.length / 2)); writeFileSync(good, whole);
  await page.goto("/");
  await input(page).setInputFiles(half);
  await expect(page.getByRole("alert")).toContainText("half.raatmix is damaged or was changed, so it was not opened. Nothing was changed on this computer.");
  await expect(page.getByRole("row", { name: /^Example/ })).toHaveCount(1);
  await input(page).setInputFiles(good);                      // the message goes away with the next file
  await expect(page.getByRole("alert")).toHaveText(/already on this computer/);
});
