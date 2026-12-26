import { existsSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import type { Page } from "@playwright/test";
import { expect, Program, python, test } from "./program";
import { SLOWER } from "./slower";

const GUIDE = readFileSync(resolve("../docs/quick-guide.md"), "utf8").replace(/\r\n/g, "\n");
/** A name that the guide has in bold. A button that gets another name fails here, so the guide never names one that is gone. */
const named = (name: string) => { expect(GUIDE).toContain(`**${name}**`); return name; };
const button = (page: Page, name: string) => page.getByRole("button", { name: named(name), exact: true });

/** What Excel copies after Ctrl+A in a sheet: everything up to the first empty row, each number as it is shown. */
const COPY = `
import sys, openpyxl
sys.stdout.reconfigure(encoding="utf-8")      # Windows would write ° in another way
sheet = openpyxl.load_workbook(sys.argv[1])[sys.argv[2]]
for row in sheet.iter_rows():
    if all(c.value is None for c in row): break
    print("\\t".join("" if c.value is None else f"{c.value:.{len(c.number_format.partition('.')[2])}f}" if c.number_format != "General" else str(c.value) for c in row))
`;

test("someone new follows the quick guide with the practice files, from the air void table to a second computer", async ({ page, context, program }, info) => {
  test.setTimeout(180_000 * SLOWER);
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: program.url });
  const opened: string[] = [];                       // the tests never really open a program
  await page.route(/\/(practice-files|reports\/[^/]+)\/open$/, route => { opened.push(new URL(route.request().url()).pathname); return route.fulfill({ json: { ok: true } }); });

  // The first start, and the practice files.
  await page.goto("/");
  await page.getByLabel("Your name").fill("New Person");
  await page.keyboard.press("Enter");
  await page.getByRole("link", { name: "quick guide", exact: true }).click();
  await expect(page.getByRole("heading", { name: named("Quick guide"), level: 1 })).toBeVisible();
  await expect(page.locator(".guide h2")).toHaveText([...GUIDE.matchAll(/^## (.+)$/gm)].map(m => m[1]));
  await button(page, "Get the practice files").click();
  await expect(page.getByRole("status").filter({ hasText: "The folder is open." })).toBeVisible();
  expect(opened).toEqual(["/api/practice-files/open"]);
  const practice = join(program.folder, "practice files"), mixA = join(practice, named("Example Mix A"));
  expect(readFileSync(join(practice, "About these files.txt"), "utf8")).toContain("Everything in this folder is made up.");

  // 1. Make a mix
  await page.getByRole("link", { name: named("Mixes"), exact: true }).click();
  await button(page, "New mix").first().click();
  await page.getByLabel("Mix name").fill("Practice mix");
  await button(page, "Create mix").click();
  await expect(page.getByRole("heading", { name: "Practice mix", level: 1 })).toBeVisible();

  // 2. Paste the samples
  const table = await python("-c", COPY, join(mixA, `${named("Example A air void table")}.xlsx`), named("62 mm"));
  await page.evaluate(text => navigator.clipboard.writeText(text), table);
  await page.getByRole("tab", { name: "62 mm" }).click();
  await button(page, "Paste samples").click();
  await page.keyboard.press("ControlOrMeta+V");
  const count = Number(/^(\d+) samples read, 3 rows left out\.$/m.exec((await page.getByText(/samples read/).textContent())!)?.[1]);
  expect(count).toBeGreaterThan(30);
  await expect(page.getByRole("table", { name: "How the table was read" }).locator("tr.bad")).toHaveCount(0);
  await page.getByRole("button", { name: `Save ${count} samples in 62 mm` }).click();
  await expect(page.getByRole("status").getByText(`${count} samples saved in 62 mm.`)).toBeVisible();
  const cut = page.getByRole("table", { name: "Cut samples" });
  await page.getByRole("button", { name: /^Link 12 samples$/ }).click();
  await expect(cut.getByRole("row", { name: /^Hamburg · 18 / })).toContainText("from 62 · 18");

  // 3. Load the machine files
  await page.getByRole("link", { name: named("Add a test"), exact: true }).click();
  await page.getByRole("radio", { name: new RegExp(`^${named("IDEAL-CT")}`) }).check();
  await page.getByLabel(named("File template")).selectOption({ label: named("MTS TWSX (stroke mm, load kN) - IDEAL-CT, Bond") });
  const folder = join(mixA, "IDEAL-CT"), files = readdirSync(folder).sort();
  expect(files.length).toBe(6);                       // "the six files"
  await page.locator("input[type=file]").setInputFiles(files.map(f => join(folder, f)));
  const list = page.getByRole("table", { name: "Files to load" });
  for (const [file, label] of [["Example A IDEAL-CT 1.xlsx", "62 · 1"], ["Example A IDEAL-CT 3.xlsx", "62 · 3"], ["Example A LTOA IDEAL-CT 4.xlsx", "LTOA 62 · 4"], ["Example A LTOA IDEAL-CT 6.xlsx", "LTOA 62 · 6"]])
    await expect(list.getByLabel(`Sample for ${file}`).locator("option:checked")).toContainText(label);
  await expect(page.locator(".chartbox .main-svg").first()).toBeVisible();
  await page.getByLabel("Test temperature (°C)").fill("25");
  await page.getByLabel("Loading speed (mm/min)").fill("50");
  await list.getByLabel("Thickness (mm) for Example A IDEAL-CT 1.xlsx").fill("62");
  await list.getByLabel("Diameter (mm) for Example A IDEAL-CT 1.xlsx").fill("150");
  await button(page, "Copy the first row's dimensions to all").click();
  await page.getByRole("button", { name: "Save 6 files" }).click();
  await expect(page.getByRole("heading", { name: "Practice mix", level: 1 })).toBeVisible();

  // 4. Compare: every sample on its own, and the two groups each with an average
  await page.getByRole("link", { name: named("Side by side"), exact: true }).click();
  const compare = page.getByRole("region", { name: /^IDEAL-CT/ });
  for (const n of ["62 · 1", "62 · 2", "62 · 3", "LTOA 62 · 4", "LTOA 62 · 5", "LTOA 62 · 6"]) await expect(compare.getByRole("button", { name: n, exact: true }).first()).toBeVisible();
  await expect(compare.getByRole("row", { name: /^Average/ })).toHaveCount(2);
  await expect(compare.getByRole("columnheader", { name: named("In the average") })).toBeVisible();
  await compare.getByRole("checkbox", { name: "Count 62 · 2 in the average" }).click();
  await page.getByLabel("Why is it left out?").fill("practice");
  await page.getByRole("button", { name: "Leave it out" }).click();
  await expect(compare.getByText("Left out: practice (New Person")).toBeVisible();

  // 5. Make a report
  await page.getByRole("link", { name: named("Reports"), exact: true }).click();
  const whole = page.getByRole("region", { name: named("The whole mix") });
  for (const [kind, start] of [["Excel", "PK"], ["PDF", "%PDF"]]) {
    await button(page, kind).first().click();
    await expect(whole.getByRole("status")).toContainText(new RegExp(`Saved: .*\\.${kind === "PDF" ? "pdf" : "xlsx"}`), { timeout: 60_000 * SLOWER });
    const report = (await whole.getByRole("status").locator("b").textContent())!;
    expect(readFileSync(join(program.folder, "exports", report)).subarray(0, start.length).toString()).toBe(start);
    await whole.getByRole("button", { name: named("Open"), exact: true }).click();
    await expect.poll(() => opened.at(-1)).toBe(`/api/reports/${encodeURIComponent(report)}/open`);
  }

  // 6. Send the mix to someone else, who has none of the files
  await page.getByRole("link", { name: "Back to Practice mix" }).click();
  await button(page, "Save as one file").click();
  await page.getByRole("button", { name: "Save the file" }).click();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download" }).click()]);
  const file = info.outputPath(download.suggestedFilename());
  await download.saveAs(file);
  await page.goto("about:blank");
  await program.stop();                               // the first computer is gone
  const other = new Program();
  await other.start();
  try {
    await other.ask("/person", "PUT", { name: "Second Person" });
    await page.goto(other.url);
    await page.getByLabel(named("Open a mix file")).setInputFiles(file);
    await expect(page.getByRole("heading", { name: "Practice mix", level: 1 })).toBeVisible();
    await button(page, "Recheck").click();
    await expect(page.getByRole("region", { name: "Recheck" }).getByRole("status")).toContainText("All 6 saved results are the same, to the last digit.", { timeout: 60_000 * SLOWER });
    await expect(page.getByRole("note").filter({ hasText: "Example data." })).toBeVisible();
  } finally {
    await other.stop();
    rmSync(other.folder, { recursive: true, force: true });
    await program.start();
  }
  expect(existsSync(mixA)).toBe(true);
});
