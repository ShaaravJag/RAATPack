import { execFileSync } from "node:child_process";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { demo, load, ready, sample, stopped } from "./demo";
import { BACKEND, expect, PYTHON, test, type Program } from "./program";

const SCB = { dimensions: { thickness_mm: 50, ligament_mm: 59 } };
const card = (page: Page, name: string) => page.getByRole("region", { name });
const open = async (page: Page, mix: { id: string }) => { await page.goto(`/#/mix/${mix.id}/report`); await expect(page.getByRole("heading", { name: "Reports" })).toBeVisible(); };
/** Make a report with one of the buttons. Gives back the file's name. */
async function make(page: Page, name: string, format: string): Promise<string> {
  await card(page, name).getByRole("button", { name: format, exact: true }).click();
  await expect(card(page, name).getByRole("status")).toContainText("Saved: ", { timeout: 20000 });
  return (await card(page, name).getByRole("status").locator("b").textContent())!;
}
/** Every cell of an Excel report with something in it, sheet by sheet, read apart from the program. */
const cells = (program: Program, name: string): any[][] => JSON.parse(execFileSync(PYTHON, ["-c",
  "import json, sys, openpyxl\nprint(json.dumps([[c.value for r in ws.iter_rows() for c in r if c.value is not None] for ws in openpyxl.load_workbook(sys.argv[1], data_only=True)]))",
  join(program.folder, "exports", name)], { cwd: BACKEND }).toString());

test("the chosen samples of a test become an Excel report with the saved numbers", async ({ page, program }) => {
  const mix = await program.withMix("Example"), ids: string[] = [];
  for (const n of ["1", "2", "3", "4"]) ids.push(await sample(program, mix, "SCB", n, "cut", 6 + Number(n) / 10));
  const runs = await load(program, mix, "scb", demo("SCB").slice(0, 4), ids.map((s, i) => ({ ...SCB, sample: s, conditions: { temperature_c: i < 3 ? 25 : 15 } })));
  await program.ask(`/mixes/${mix.id}/side-by-side/leave-out`, "POST", { run: runs[2].id, reason: "Cracked" });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("link", { name: "Reports" }).click();
  await expect(page.getByLabel("Technician")).toHaveValue("Test Person");
  await page.getByLabel("Date tested").fill("24 Dec 2026");
  const scb = card(page, "SCB");
  await expect(scb.getByRole("checkbox")).toHaveCount(4);
  await expect(scb.getByRole("checkbox", { name: /SCB · 1/ })).toHaveAccessibleName(new RegExp(`Flexibility Index \\(FI\\): ${runs[0].values.flexibility_index.toFixed(2)}.*Air voids: 6.1%`));
  await expect(scb.getByRole("checkbox", { name: /SCB · 3/ })).toHaveAccessibleName(/left out of the average/);
  await expect(scb.getByText("this report will have no average")).toBeVisible();                                                // two temperatures
  await scb.getByRole("button", { name: "Only these: 25 °C" }).click();
  await expect(scb.getByRole("checkbox", { name: /SCB · 4/ })).not.toBeChecked();
  await expect(scb.getByText("this report will have no average")).toHaveCount(0);

  const name = await make(page, "SCB", "Excel");
  const [, id] = name.match(/^SCB_Example_(\d{8}-\d{6}-[0-9A-F]{6})\.xlsx$/)!;
  await expect(scb.getByRole("status")).toContainText(`Report ID ${id}. The audit pages are at the end.`);
  const book = cells(program, name), [sheet] = book, audit = book[book.length - 1].join("\n");
  expect(sheet.join(" ")).toContain(`Report ID: ${id}.`);
  for (const r of runs.slice(0, 3)) for (const words of [r.file_name, `SHA-256 ${r.file_sha256}`, `Flexibility Index (FI) = ${r.values.flexibility_index}`]) expect(audit).toContain(words);
  expect(audit).toContain("Not in the average. Cracked (");
  expect(audit).not.toContain(runs[3].file_sha256);                                                                            // the sample that is not in the report
  for (const words of ["24 Dec 2026", "Test Person", "SCB · 1", "SCB · 2", "SCB · 3 (left out)", "Average"]) expect(sheet).toContain(words);
  expect(sheet).not.toContain("SCB · 4");
  const index = runs.slice(0, 3).map((r: any) => r.values.flexibility_index);
  for (const v of index) expect(sheet.some(c => typeof c === "number" && Math.abs(c - v) < 1e-12)).toBe(true);
  expect(sheet.some(c => typeof c === "number" && Math.abs(c - (index[0] + index[1]) / 2) < 1e-12)).toBe(true);
  const [file] = await Promise.all([page.waitForEvent("download"), scb.getByRole("link", { name: "Download" }).click()]);
  expect(file.suggestedFilename()).toBe(name);
});

test("a saved report is opened with the computer's own program, and a problem is explained", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 2), [{}, {}].map(() => ({ dimensions: { diameter_mm: 150, thickness_mm: 62 } })));
  await program.ask("/settings", "PATCH", { export_format: "pdf" });
  const opened: string[] = [];                       // the tests never really open a program
  await page.route(/\/open$/, route => { opened.push(decodeURIComponent(new URL(route.request().url()).pathname)); return route.fulfill({ json: { ok: true } }); });
  await open(page, mix);
  const ct = card(page, "IDEAL-CT");
  await expect(ct.locator(".btn.primary")).toHaveText("PDF");
  await ct.getByLabel("CT Index criteria (optional)").fill("lots");
  await ct.getByRole("button", { name: "PDF" }).click();
  await expect(ct.getByRole("alert")).toHaveText("CT Index criteria should be a number or blank.");
  await ct.getByLabel("CT Index criteria (optional)").fill("90");
  for (const box of await ct.getByRole("checkbox").all()) await box.uncheck();
  await ct.getByRole("button", { name: "PDF" }).click();
  await expect(ct.getByRole("alert")).toHaveText("Choose at least one sample.");
  await ct.getByRole("checkbox").first().check();
  const name = await make(page, "IDEAL-CT", "PDF");
  await expect(ct.getByRole("alert")).toHaveCount(0);
  await ct.getByRole("button", { name: "Open", exact: true }).click();
  await ct.getByRole("button", { name: "Show all reports" }).click();
  await expect.poll(() => opened).toEqual([`/api/reports/${name}/open`, "/api/reports-folder/open"]);
  await page.unroute(/\/open$/);
  await page.route(/\/open$/, route => route.fulfill({ status: 400, json: { detail: "The computer could not open it." } }));
  await ct.getByRole("button", { name: "Open", exact: true }).click();
  await expect(ct.getByRole("alert")).toHaveText("The computer could not open it.");
});

test("a wheel test has a report for one file, and an estimate says so", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "hamburg", [stopped(program, demo("HAM")[0], 17000), demo("HAM")[1]], [{}, {}]);
  await page.goto(`/#/mix/${mix.id}/side-by-side`);
  await page.getByRole("link", { name: "Reports" }).click();
  const ham = card(page, "Hamburg");
  await expect(ham.getByRole("radio")).toHaveCount(2);
  await expect(ham.getByRole("radio").first()).toBeChecked();
  await expect(ham.getByRole("radio").first()).toHaveAccessibleName(/Left wheel: \d\.\d\d mm, estimated beyond the test.*an estimated rut is lower than what was already measured/);
  await expect(ham.getByRole("radio").nth(1)).not.toHaveAccessibleName(/estimated/);
  await ham.getByRole("radio").nth(1).check();
  await expect(ham.getByRole("radio").first()).not.toBeChecked();
  const [sheet] = cells(program, await make(page, "Hamburg", "Excel"));
  expect(sheet).toContain("Machine file: HAM Demo File 2.xlsx.");
  expect(sheet.join(" ")).not.toContain("stopped at");
  const picture = await make(page, "Hamburg", "Picture of the charts"), [end] = picture.match(/[0-9A-F]{6}(?=\.png$)/)!;
  await expect(ham.getByRole("status")).toContainText(`This kind of file has no audit pages. They are in the Excel or PDF report of the same samples, whose ID also ends with ${end}.`);
  expect(await make(page, "Hamburg", "PDF")).toContain(`-${end}.pdf`);
});

test("the whole mix in one file, with its Dynamic Modulus test", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await open(page, mix);
  await card(page, "The whole mix").getByRole("button", { name: "Excel" }).click();
  await expect(card(page, "The whole mix").getByRole("alert")).toContainText("no samples and no tests yet", { timeout: 20000 });      // the first report on a new computer
  const ids = [await sample(program, mix, "SCB", "1", "cut"), await sample(program, mix, "SCB", "2", "cut")];
  await load(program, mix, "scb", demo("SCB").slice(0, 2), ids.map(s => ({ ...SCB, sample: s, conditions: { temperature_c: 25 } })));
  await ready(program, mix, { curves: ["ea", "vts"] });
  await page.reload();
  await expect(card(page, "The whole mix").getByRole("button")).toHaveText(["Excel", "PDF"]);
  const book = cells(program, await make(page, "The whole mix", "Excel"));
  expect(book).toHaveLength(5);                                                                                                // the summary, the samples, two tests and the audit
  expect(book[4].join("\n")).toContain("Dynamic Modulus: Test 1");
  expect(book[0]).toEqual(expect.arrayContaining(["Mix report: Example", "SCB", "Dynamic Modulus", "2 master curves"]));
  expect(await make(page, "The whole mix", "PDF")).toMatch(/^Mix_Example_\d{8}-\d{6}-[0-9A-F]{6}\.pdf$/);

  const dm = card(page, "Dynamic Modulus");
  await expect(dm.getByLabel("Master curve").locator("option")).toHaveText(["AMPT (EA Shifting)", "VTS Shifting"]);
  await dm.getByLabel("Master curve").selectOption("VTS Shifting");
  await make(page, "Dynamic Modulus", "CSV");
  expect(readdirSync(join(program.folder, "exports"))).toHaveLength(3);
});
