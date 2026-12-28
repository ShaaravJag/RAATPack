import { readFileSync } from "node:fs";
import { demo } from "./demo";
import { expect, test } from "./program";

const MTS = "MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond";
const [file] = demo("IDEAL-CT");

test("copy a template, correct it while looking at a file, and use it for a test", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto("/");
  await page.getByRole("link", { name: "File templates" }).click();
  await expect(page.getByRole("button", { name: `Edit ${MTS}` })).toHaveCount(0);        // a built-in one can only be copied
  await page.getByRole("button", { name: `Copy ${MTS}` }).click();
  await page.locator("input[type=file]").setInputFiles(file);
  const read = page.getByRole("table", { name: "What is read" });
  await expect(page.getByText("1,739 readings.")).toBeVisible();
  const largest = read.getByRole("row", { name: /^Load/ }).getByRole("cell").nth(2);
  const right = Number(await largest.textContent());
  await page.getByLabel("Load units").selectOption("N");
  await expect(largest).toHaveText(String(Number((right / 1000).toPrecision(6))));
  await page.getByLabel("Load units").selectOption("kN");
  await page.getByLabel("Load correction").selectOption("No correction");
  await expect(largest).not.toHaveText(String(right));
  await page.getByLabel("Load correction").selectOption("Change sign");
  await page.getByLabel("First row of readings").fill("x");
  await expect(page.getByRole("alert")).toHaveText("The row where the readings start should be a whole number, 1 or more.");
  await page.getByLabel("First row of readings").fill("12");
  await expect(largest).toHaveText(String(right));

  await page.getByLabel("Name").fill(MTS);
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("alert")).toContainText("already a template called");
  await page.getByLabel("Name").fill("Lab copy");
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(page.getByRole("button", { name: "Edit Lab copy" })).toBeVisible();
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  await page.getByLabel("File template").selectOption("Lab copy");
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.getByText("1739 readings")).toBeVisible();
});

test("download a template, bring it back and remove it", async ({ page, program }) => {
  await program.withMix("Example");
  await page.goto("/#/templates");
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: `Download ${MTS}` }).click()]);
  expect(download.suggestedFilename()).toBe(`${MTS}.xlsx`);
  const bring = page.locator("input[type=file]");
  await bring.setInputFiles({ name: "wrong.xlsx", mimeType: "", buffer: readFileSync(file) });
  await expect(page.getByRole("alert").getByText("wrong.xlsx is not a file template.")).toBeVisible();
  await bring.setInputFiles({ name: "Ours.xlsx", mimeType: "", buffer: readFileSync(await download.path()) });
  await page.getByRole("button", { name: "Remove Ours" }).click();
  await page.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByRole("button", { name: "Copy Ours" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: `Copy ${MTS}` })).toBeVisible();
});
