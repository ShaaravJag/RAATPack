import type { Locator, Page } from "@playwright/test";
import { copyFileSync } from "node:fs";
import { basename, join } from "node:path";
import { demo, sample } from "./demo";
import { expect, test, type Program } from "./program";

const FILES = demo("Dynamic Modulus/Winslow"), HIRSCH = demo("Dynamic Modulus").find(f => f.includes("Hirsch"))!;
const step = (page: Page, name: string) => page.getByRole("region", { name });
const dms = (program: Program, mix: { id: string }) => program.ask(`/mixes/${mix.id}/dynamic-modulus`);
/** The results under a step, as [name, value]. */
const facts = (page: Page, label: string) => page.getByLabel(label, { exact: true }).locator("div").evaluateAll(all => all.map(d => [...d.children].map(c => c.textContent)));
const cells = (row: Locator) => row.getByRole("cell").allTextContents();

test("the volumetrics are filled in from the mix and can be changed", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await program.ask(`/mixes/${mix.id}`, "PATCH", { gmm: 2.473, binder: "PG64-22" });
  for (const [n, voids] of [["1", 6.47], ["2", 6.48], ["3", 7]] as const) await sample(program, mix, "AMPT", n, "cut", voids, "170");
  await sample(program, mix, "170", "9", "compacted", 6, "170");
  await page.goto(`/#/mix/${mix.id}/add-test`);
  await page.getByRole("radio", { name: /Dynamic Modulus/ }).check();
  await page.getByRole("link", { name: "Start a Dynamic Modulus test" }).click();

  const one = step(page, "Samples and volumetrics");
  await expect(one.getByLabel("Gmm")).toHaveValue("2.473");
  await expect(one.getByText("From the mix: mix details")).toBeVisible();
  await one.getByLabel("Specimen 1").selectOption({ label: "AMPT · 1" });
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.47");
  await one.getByLabel("Specimen 2").selectOption({ label: "AMPT · 2" });
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.48");                 // the average, 6.475, rounded as Excel shows it
  await expect(one.getByText("From the mix: average of 2 cut samples")).toBeVisible();
  await expect(one.getByLabel("Specimen 3").getByRole("option", { name: "AMPT · 1" })).toHaveCount(0);
  await one.getByLabel("Specimen 3").selectOption({ label: "170 · 9" });
  await expect(one.getByText("Dynamic Modulus is usually run on cut samples. 170 · 9 is compacted.")).toBeVisible();
  await one.getByLabel("Specimen 3").selectOption({ label: "AMPT · 3" });
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.65");

  await one.getByLabel("Air voids (%)").fill("4");                                    // the engineer's own number stays
  await one.getByLabel("Specimen 3").selectOption("");
  await expect(one.getByText("The mix has 6.48 (average of 2 cut samples).")).toBeVisible();
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("4");
  await one.getByRole("button", { name: "Save and calculate E*max" }).click();
  await expect(one.getByRole("alert")).toHaveText("Enter Gsb.");
  expect(await dms(program, mix)).toEqual([]);
  await one.getByLabel("Gsb").fill("2.7");
  await one.getByLabel("AC by mix weight (%)").fill("5");
  await expect(one.getByText("Not saved yet")).toBeVisible();
  await one.getByRole("button", { name: "Save and calculate E*max" }).click();
  await expect.poll(() => facts(page, "Volumetrics results")).toEqual([["Maximum modulus, E*max (psi)", "3,294,290"], ["Gmb", "2.3741"], ["VMA (%)", "16.47"], ["VFA (%)", "75.71"]]);
  await expect(one.getByText("Not saved yet")).toHaveCount(0);

  await page.reload();                                                               // the test is in the address
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dynamic Modulus AMPT · 1, 2");
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("4.0");
  await expect(one.getByLabel("Specimen 2").locator("option:checked")).toHaveText("AMPT · 2");
  await one.getByRole("button", { name: "Use it" }).click();
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.48");
  await one.getByRole("button", { name: "Save and calculate E*max" }).click();
  await expect.poll(async () => (await dms(program, mix))[0].inputs.volumetrics.from).toEqual({ Gmm: "mix details", Gsb: "typed", air_voids: "average of 2 cut samples", ac_pct: "typed" });
});

test("the binder can be entered in all five ways", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await program.ask(`/mixes/${mix.id}`, "PATCH", { binder: "PG 64-22" });
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);
  const two = step(page, "Binder"), save = two.getByRole("button", { name: "Save the binder" });
  await expect(two.getByLabel("Binder grade")).toHaveValue("PG 64-22");
  await expect(two.getByText("From the mix details")).toBeVisible();
  await save.click();
  await expect.poll(() => facts(page, "Binder results")).toEqual([["A", "10.9800"], ["VTS", "-3.6800"], ["Source", "PG 64-22, NCHRP 1-37A"]]);
  for (const [name, rows, expected] of [
    ["DSR", [["52", "4000", "80"], ["58", "1900", "83"], ["64", "900", "85"]], "From DSR Testing"],
    ["Penetration", [["59", "25"], ["77", "70"], ["86", "120"]], "From Penetration Testing"],
    ["Rotational viscometer", [["250", "1200"], ["275", "500"], ["300", "250"]], "From Rotational Viscometer Testing"]] as const) {
    await two.getByRole("radio", { name }).check();
    const table = two.getByRole("table", { name: `${name} readings` });
    await expect(table.getByRole("row")).toHaveCount(4);
    for (const [i, row] of rows.entries()) for (const [j, value] of row.entries()) await table.getByRole("row").nth(i + 1).getByRole("textbox").nth(j).fill(value);
    await two.getByRole("button", { name: "Add a row" }).click();                     // a blank row is not a reading
    await save.click();
    await expect.poll(async () => (await facts(page, "Binder results")).at(-1)).toEqual(["Source", expected]);
    expect((await facts(page, "Binder results"))[2][0]).toBe("R²");
    expect((await dms(program, mix))[0].inputs.binder.rows).toEqual(rows.map(r => r.map(Number)));
    await expect.poll(() => two.locator(".chartbox").evaluate((el: any) => el.data?.map((t: any) => [t.name, t.x.length]))).toEqual([["Readings", 3], ["Fit", 3]]);
  }
  await two.getByRole("radio", { name: "A and VTS by hand" }).check();
  await two.getByLabel("A", { exact: true }).fill("10.98");
  await two.getByLabel("VTS", { exact: true }).fill("3,68");
  await save.click();
  await expect(two.getByRole("alert")).toHaveText("The binder values should be numbers.");
  await two.getByLabel("VTS", { exact: true }).fill("-3.68");
  await save.click();
  await expect.poll(() => facts(page, "Binder results")).toEqual([["A", "10.9800"], ["VTS", "-3.6800"], ["Source", "Entered manually"]]);
  expect((await dms(program, mix))[0].results).toHaveLength(5);
});

test("files go to their specimen and temperature, and a missing one is shown as missing", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);
  const three = step(page, "AMPT files");
  const nine = [...FILES].reverse(), gone = nine.find(f => f.includes("#2_20C"))!;
  await three.locator("input[type=file]").setInputFiles(nine.filter(f => f !== gone));    // in the wrong order, and one short
  const grid = three.getByRole("table", { name: "Files by specimen and temperature" });
  await expect(grid.getByRole("columnheader")).toHaveText(["Specimen", "4 °C", "20 °C", "45 °C"]);
  const names = (n: number, temps = [4, 20, 45]) => temps.map(t => `Winslow_#${n}_${t}C_Sum.csv`);
  expect(await cells(grid.getByRole("row").nth(1))).toEqual(names(1));
  expect(await cells(grid.getByRole("row").nth(2))).toEqual([names(2)[0], "Missing", names(2)[2]]);
  expect(await cells(grid.getByRole("row").nth(3))).toEqual(names(3));
  await expect(three.getByText("Not saved yet")).toBeVisible();
  await expect(three.getByRole("table", { name: "E* and phase angle" })).toHaveCount(0);           // a suggestion is not a result

  // The sample files for 45 °C say 35 °C inside. Both are shown.
  const warm = three.getByRole("table", { name: "AMPT files", exact: true }).getByRole("row", { name: /#1_45C/ });
  await expect(warm).toContainText("Target 35 °C, not what is entered");
  await expect(warm).toContainText("Measured 44.4 to 45.0 °C");
  await expect(warm.getByRole("link")).toHaveAttribute("download", "");

  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  const readings = three.getByRole("table", { name: "E* and phase angle" });
  await expect(readings.getByRole("row")).toHaveCount(20);
  await three.getByRole("tab", { name: "Specimen 2" }).click();
  await expect(readings.getByRole("row")).toHaveCount(14);                            // 6 at 4 °C and 7 at 45 °C
  await expect(three.getByText("Black space, Specimen 2")).toBeVisible();

  await three.locator("input[type=file]").setInputFiles(gone);
  await expect(grid).not.toContainText("Missing");
  await three.getByLabel("Specimen for Winslow_#2_20C_Sum.csv").selectOption({ label: "Specimen 1" });
  await expect(grid).toContainText("Winslow_#1_20C_Sum.csv and Winslow_#2_20C_Sum.csv");
  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  await expect(three.getByRole("alert")).toContainText("are both for specimen 1 at 20 °C");
  await three.getByLabel("Specimen for Winslow_#2_20C_Sum.csv").selectOption({ label: "Specimen 2" });
  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  await expect(three.getByText("Not saved yet")).toHaveCount(0);
  await three.getByRole("tab", { name: "Average" }).click();
  await expect(readings.getByRole("row").nth(1)).toContainText("39");
  await three.getByLabel("Specimen for Winslow_#3_4C_Sum.csv").selectOption({ label: "Leave this file out" });
  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  await expect(grid.getByRole("row").nth(3)).toContainText("Missing");
  await three.getByRole("button", { name: "Take Winslow_#3_4C_Sum.csv out" }).click();
  await expect(three.getByRole("table", { name: "AMPT files", exact: true }).getByRole("row")).toHaveCount(9);
});

test("steps saved right after each other are all kept, and leaving the page never pulls you back", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.route(/dynamic-modulus\/\w+\/(files|hirsch)$/, async route => { await new Promise(r => setTimeout(r, route.request().url().endsWith("/files") ? 700 : 0)); await route.continue(); });
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);
  // The slow one first. Both are the first save of this test, and there is still only one test.
  await step(page, "AMPT files").locator("input[type=file]").setInputFiles(FILES.slice(0, 2));
  await step(page, "Hirsch prediction").locator("input[type=file]").setInputFiles(HIRSCH);
  await expect(step(page, "Hirsch prediction").getByRole("link", { name: basename(HIRSCH) })).toBeVisible();
  await expect(step(page, "AMPT files").getByRole("link", { name: basename(FILES[0]) })).toBeVisible();
  expect(await dms(program, mix)).toHaveLength(1);

  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);                               // a second test, left while its first step is being saved
  await expect(page.getByText("Nothing is saved yet.")).toBeVisible();
  await expect(step(page, "AMPT files").getByRole("table")).toHaveCount(0);
  await step(page, "AMPT files").locator("input[type=file]").setInputFiles(FILES.slice(0, 1));
  await page.getByRole("link", { name: "Example" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Example");
  await expect.poll(async () => (await dms(program, mix)).length).toBe(2);             // it is saved all the same
  await page.waitForTimeout(500);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Example");
  expect(page.url()).not.toContain("dynamic-modulus");
});

test("a file that cannot be read is named, and what was typed in other steps stays", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);
  await step(page, "Samples and volumetrics").getByLabel("Gsb").fill("2.655");
  await step(page, "Witczak prediction").getByLabel("Gb").fill("1.03");
  const wrong = join(program.folder, "notes.csv"), three = step(page, "AMPT files");
  copyFileSync(demo("IDEAL-CT")[0], wrong);
  await three.locator("input[type=file]").setInputFiles(wrong);
  await expect(three.getByRole("alert")).toHaveText("notes.csv is not an AMPT summary file. It has no row of dynamic modulus readings.");
  expect(await dms(program, mix)).toEqual([]);
  await three.locator("input[type=file]").setInputFiles([wrong, FILES[0]]);
  await expect(three.getByRole("link", { name: basename(FILES[0]) })).toBeVisible();
  await expect(three.getByRole("alert")).toContainText("notes.csv is not an AMPT summary file");
  await expect(page).toHaveURL(/test=/);
  await expect(step(page, "Samples and volumetrics").getByLabel("Gsb")).toHaveValue("2.655");
  await expect(step(page, "Witczak prediction").getByLabel("Gb")).toHaveValue("1.03");
  await expect(step(page, "Witczak prediction").getByText("Not saved yet")).toBeVisible();
});
