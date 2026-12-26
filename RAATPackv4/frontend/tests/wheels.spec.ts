import type { Page } from "@playwright/test";
import { basename } from "node:path";
import { demo, load, sample, saved, stopped } from "./demo";
import { expect, test } from "./program";

const NONE = [{ samples: [] }];
const HAM = demo("HAM"), APA = demo("APA");
const curves = (page: Page, where = ".testcard .chartbox") => page.locator(where).evaluate((el: any) => (el.data ?? []).map((t: any) => t.name));

/** Click the chart where a slope is chosen, at a pass. */
async function clickAt(page: Page, pass: number) {
  const plot = page.locator(".choosing .chartbox .nsewdrag").first();
  await expect(plot).toBeVisible();
  const x = await page.locator(".choosing .chartbox").evaluate((el: any, at) => el._fullLayout.xaxis.d2p(at), pass);
  await plot.click({ position: { x, y: 12 } });
}

test("Hamburg files are loaded with several samples, and every wheel has its own row", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  for (const [n, voids] of [["1", 6.8], ["2", 7.1], ["3", 7], ["4", 7.4]] as const) await sample(program, mix, "HAM", n, "cut", voids, "62");
  await sample(program, mix, "115", "9", "compacted", 6);
  await page.goto(`/#/mix/${mix.id}/add-test?test=hamburg`);
  await expect(page.getByText("The last two readings of each wheel are left out, as in version 2.")).toBeVisible();
  await expect(page.getByLabel("File template")).toHaveCount(0);                    // the machine always writes the same columns
  await page.locator("input[type=file]").setInputFiles(HAM);
  await expect(page.getByText("left wheel up to 4.10 mm in 19,998 cycles, right wheel up to 3.46 mm in 19,998 cycles")).toBeVisible();
  expect(await curves(page, ".chartbox")).toEqual(HAM.flatMap(f => ["left", "right"].map(w => `${basename(f)}, ${w} wheel`)));

  const first = page.getByLabel("Samples for HAM Demo File 1.xlsx", { exact: true }), second = page.getByLabel("Samples for HAM Demo File 2.xlsx", { exact: true });
  for (const n of [1, 2]) await first.selectOption({ label: `HAM · ${n}` });
  for (const n of [3, 4, 2]) await second.selectOption({ label: `HAM · ${n}` });
  await expect(page.getByText("HAM · 2 is used for more than one Hamburg file.")).toBeVisible();
  await page.getByRole("list", { name: "Samples for HAM Demo File 2.xlsx: chosen" }).getByRole("button", { name: "Take out HAM · 2" }).click();
  await expect(page.getByText("is used for more than one")).toBeHidden();
  await expect(second.getByRole("option", { name: "HAM · 3" })).toHaveCount(0);      // each sample once
  await page.getByRole("button", { name: "Save 2 files" }).click();

  const table = page.getByRole("table", { name: "Hamburg results" });
  await expect(table.getByRole("row")).toHaveCount(1 + 2 * 3);
  const rows = table.getByRole("row");
  await expect(rows.nth(1)).toContainText("HAM · 1, 2");
  await expect(rows.nth(1)).toContainText("6.95average of 2 cut samples: 6.8, 7.1");
  const cells = (n: number, skip: number) => rows.nth(n).getByRole("cell").allTextContents().then(all => all.slice(skip));
  expect(await cells(1, 2)).toEqual(["4.03", "1.08e-4", "1.46e-4", "–ratio below 2", "1.35", "4.10", "19,998"]);
  expect(await cells(2, 0)).toEqual(["3.38", "4.92e-5", "1.02e-4", "16197", "2.07", "3.46", "19,998"]);
  expect(await cells(3, 0)).toEqual(["3.71", "7.84e-5", "1.24e-4", "16197", ""]);            // all of it as in version 2's printed report
  await expect(page.getByText("stimated beyond the test")).toHaveCount(0);

  await expect.poll(() => curves(page)).toEqual(["HAM · 1, 2, left wheel", "HAM · 1, 2, right wheel", "HAM · 3, 4, left wheel", "HAM · 3, 4, right wheel"]);
  await table.getByRole("button", { name: "HAM · 1, 2", exact: true }).click();
  await expect.poll(() => curves(page)).toEqual(expect.arrayContaining(["Left creep slope", "Left stripping slope", "Left SIP", "Right creep slope", "Right stripping slope", "Right SIP"]));
  const axes = await page.locator(".testcard .chartbox").evaluate((el: any) => [el._fullLayout.xaxis.range, el._fullLayout.yaxis.range]);
  expect(axes).toEqual([[0, 20000], [0, expect.closeTo(5.1, 1)]]);
});

test("the rut is in view, also with many samples of different types and a small window", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const ids = [];
  for (const [type, n, voids] of [["OVERLAY", "5", 6.4], ["SCB/DCT", "12", 6.3], ["SCB/DCT", "13", 6.2], ["LTOA SCB/DCT", "14", 7]] as const) ids.push(await sample(program, mix, type, n, "cut", voids, "115"));
  await load(program, mix, "hamburg", [await stopped(program, HAM[0], 17000)], [{ samples: ids }]);
  await load(program, mix, "apa", [APA[0]], [{ samples: ids }]);
  await page.setViewportSize({ width: 1100, height: 900 });
  await page.goto(`/#/mix/${mix.id}`);
  for (const name of ["Hamburg results", "APA results"]) {
    const table = page.getByRole("table", { name });
    await expect(table).toContainText("OVERLAY · 5 + SCB/DCT · 12, 13 + LTOA SCB/DCT · 14");
    await expect(table).toContainText("6.48average of 4 cut samples: 6.4, 6.3, 6.2, 7.0");        // halfway, as Excel rounds it
    const [box, main] = [await table.locator("..").boundingBox(), await table.locator("td.main").boundingBox()];
    expect(main!.x + main!.width).toBeLessThanOrEqual(box!.x + box!.width);
  }
});

test("a Hamburg test that stopped early never shows its rut without saying so", async ({ page, program }) => {
  const mix = await program.withMix("Example"), file = await stopped(program, HAM[0], 17000);
  await page.goto(`/#/mix/${mix.id}/add-test?test=hamburg`);
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.getByRole("alert")).toContainText("Check stopped at 17000.xlsx. The rut of the left wheel at 20,000 passes is estimated at 1.65 mm, but 3.72 mm was already measured by pass 16,996.");
  await page.getByRole("button", { name: "Save 1 file" }).click();
  const warning = page.locator(".testcard .alert.warn");
  await expect(warning).toHaveText("stopped at 17000.xlsx: The rut of the left wheel at 20,000 passes is estimated at 1.65 mm, but 3.72 mm was already measured by pass 16,996. The rut of the right wheel at 20,000 passes is estimated at 2.49 mm, but 3.18 mm was already measured by pass 16,996. A rut cannot get shallower, so these estimates are too low.");
  const rows = page.getByRole("table", { name: "Hamburg results" }).getByRole("row");
  await expect(rows.nth(1)).toContainText("1.65estimated beyond the test");
  await expect(rows.nth(2)).toContainText("2.49estimated beyond the test");
  await expect(rows.nth(3)).toContainText("2.07estimated beyond the test");
  await expect(rows.nth(1)).toContainText("3.7216,996");                            // more than the estimate was already measured
  await expect(rows.nth(4)).toContainText("Left wheel: Estimated beyond the test: the last reading used is at pass 16,996");
  await expect.poll(() => page.locator(".testcard .chartbox").evaluate((el: any) => [el.layout?.shapes?.map((s: any) => [s.x0, s.x1]), el.layout?.annotations?.map((a: any) => a.text)])).toEqual([[[16996, 20000]], ["beyond the test"]]);

  await page.getByRole("button", { name: "Choose the left stripping slope" }).click();
  const box = page.getByRole("region", { name: "Choose the left stripping slope" });
  await box.getByLabel("Or type the pass").fill("15000");
  await box.getByRole("button", { name: "Show" }).click();
  const rut = box.getByRole("row", { name: /Rutting at 20,000 cycles/ }).getByRole("cell");
  await expect(rut).toHaveText(["1.65estimated beyond the test", "3.72deepest measured, slope chosen by hand"]);
  await box.getByRole("button", { name: "Save" }).click();
  await expect(rows.nth(1)).toContainText("3.72deepest measured, slope chosen by hand");
  await expect(rows.nth(3)).toContainText("3.11estimated beyond the test");          // the right wheel still is
  await expect(warning).toHaveText(/^stopped at 17000.xlsx: The rut of the right wheel .* so this estimate is too low\.$/);
  await page.getByRole("button", { name: "Edit stopped at 17000.xlsx" }).click();
  await expect(page.getByRole("dialog").getByRole("listitem")).toContainText(["Average rutting at 20,000 cycles (mm) 2.07, estimated beyond the test", "Average rutting at 20,000 cycles (mm) 3.11, estimated beyond the test. Left stripping slope: automatic → chosen at pass 15,000"]);
});

test("a rut that version 2 would not print reads Max rut", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "hamburg", [await stopped(program, HAM[0], 16000)], NONE);
  await page.goto(`/#/mix/${mix.id}`);
  const rows = page.getByRole("table", { name: "Hamburg results" }).getByRole("row");
  for (const n of [1, 2, 3]) await expect(rows.nth(n)).toContainText("Max rutestimated beyond the test");
  await expect(rows.nth(4)).toContainText('Right wheel: Reads "Max rut" because the left wheel does. This wheel\'s own calculated rut is 0.38 mm. Deepest measured rut: 3.08 mm.');
});

test("a slope is chosen on the curve of its own wheel, compared, saved and taken back", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const [first] = await load(program, mix, "hamburg", HAM, [...NONE, ...NONE]);
  await page.goto(`/#/mix/${mix.id}`);
  const table = page.getByRole("table", { name: "Hamburg results" }), rows = table.getByRole("row");
  await table.getByRole("button", { name: "HAM Demo File 1.xlsx", exact: true }).click();
  await page.getByRole("button", { name: "Choose the right creep slope" }).click();
  const box = page.getByRole("region", { name: "Choose the right creep slope" }), compare = box.getByRole("table", { name: "Before and after" });
  await expect(box).toContainText("a slope chosen by hand changes the rut of this wheel to the deepest one measured");
  await expect.poll(() => curves(page, ".choosing .chartbox")).toEqual(["HAM Demo File 1.xlsx, right wheel", "Right creep slope", "Right stripping slope", "Right SIP"]);
  await clickAt(page, 15000);
  await expect(compare.getByRole("columnheader").nth(2)).toHaveText(/^Chosen at pass (14,9|15,0)\d\d$/);
  await clickAt(page, 8000);
  await expect(compare.getByRole("columnheader").nth(2)).toHaveText(/^Chosen at pass (7,9|8,0)\d\d$/);
  await expect(compare.getByRole("row", { name: /Rutting/ }).getByRole("cell")).toHaveText(["3.38", "3.46deepest measured, slope chosen by hand"]);
  expect((await saved(program, mix))[0].results).toHaveLength(1);

  await box.getByLabel("Or type the pass").fill("19000");
  await box.getByRole("button", { name: "Show" }).click();
  await expect(box.getByRole("alert")).toContainText("The creep slope should be measured before the stripping slope. On the right wheel, creep would be at pass 19,000 and stripping at pass 18,257.");
  await expect(box.getByRole("button", { name: "Save" })).toBeDisabled();
  await clickAt(page, 8000);
  await expect(compare).toBeVisible();
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toBeHidden();
  const [run] = await saved(program, mix);
  expect(run.inputs.picks.creep_right).toBe(run.values.right.creep_location);
  expect(run.values.left).toEqual(first.values.left);
  await expect(rows.nth(1)).toContainText(`Right creep slope chosen at pass ${run.inputs.picks.creep_right.toLocaleString("en-US")}`);

  await page.getByRole("button", { name: "Use the automatic right creep slope" }).click();
  await expect(rows.nth(2)).toContainText("3.38");
  await expect(rows.nth(1)).not.toContainText("chosen at");
  expect((await saved(program, mix))[0].values).toEqual(first.values);
});

test("APA shows the rut of each wheel that was used, and the wheels of a chosen file", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "apa", APA.slice(0, 2), [...NONE, ...NONE]);
  await page.goto(`/#/mix/${mix.id}`);
  const table = page.getByRole("table", { name: "APA results" }), rows = table.getByRole("row"), name = (i: number) => basename(APA[i]);
  await expect(table.getByRole("columnheader")).toContainText(["Samples", "", "Air voids (%)", "Average Rut Depth (mm)", "Left Rut Depth (mm)", "Middle Rut Depth (mm)", "Right Rut Depth (mm)"]);
  await expect(rows.nth(1).getByRole("cell")).toHaveText([/Edit/, "–not entered", "2.26", "2.26", "2.25", "–"]);
  await expect(rows.nth(2).getByRole("cell")).toHaveText([/Edit/, "–not entered", "3.90", "3.86", "–", "3.93"]);
  await expect.poll(() => curves(page)).toEqual([`${name(0)}, average`, `${name(1)}, average`]);
  await table.getByRole("button", { name: name(0), exact: true }).click();
  await expect.poll(() => curves(page)).toEqual([`${name(0)}, average`, `${name(0)}, left wheel`, `${name(0)}, middle wheel`, `${name(1)}, average`]);
  await expect(page.getByRole("button", { name: /^Choose the/ })).toHaveCount(0);

  await page.getByRole("button", { name: `Data of ${name(0)}` }).click();
  await expect(page.getByRole("dialog").getByRole("columnheader")).toHaveText(["Reading", "Left wheel, cycles", "Left wheel, rut (mm)", "Middle wheel, cycles", "Middle wheel, rut (mm)"]);
  await expect(page.getByRole("dialog")).not.toContainText("file template");
});

test("a file of the other wheel test is pointed out before and after saving", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/add-test?test=apa`);
  await page.locator("input[type=file]").setInputFiles(HAM[0]);
  const warning = "Its headings are those of a Hamburg file: it has no center wheel. Load it as Hamburg instead.";
  await expect(page.getByRole("alert")).toHaveText(`Check HAM Demo File 1.xlsx. ${warning}`);
  await page.getByRole("button", { name: "Save 1 file" }).click();
  await expect(page.getByText(`Check HAM Demo File 1.xlsx. ${warning}`)).toBeVisible();
});

test("the samples of a wheel test can be corrected", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const ids = [await sample(program, mix, "HAM", "1", "cut", 6.8, "62"), await sample(program, mix, "HAM", "2", "cut", 7.2, "62"), await sample(program, mix, "HAM", "3", "cut", null, "62")];
  await load(program, mix, "hamburg", [HAM[0]], [{ samples: ids.slice(0, 2) }]);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Edit HAM · 1, 2" }).click();
  const edit = page.getByRole("dialog");
  await expect(edit.getByRole("definition").filter({ hasText: "The last two readings of each wheel, as in version 2" })).toBeVisible();
  await edit.getByRole("button", { name: "Take out HAM · 1" }).click();
  await edit.getByLabel("Samples tested", { exact: true }).selectOption({ label: "HAM · 3" });
  await edit.getByRole("button", { name: "Save and calculate again" }).click();
  const row = page.getByRole("table", { name: "Hamburg results" }).getByRole("row").nth(1);
  await expect(row).toContainText("HAM · 2, 3");
  await expect(row).toContainText("7.20average of 1 of 2 cut samples: 7.2, blank");
  const [run] = await saved(program, mix);
  expect(run.results[1].changed.map((c: any) => c.field)).toEqual(["Samples", "Air voids (%)"]);
  expect(run.results[1].main).toBe(run.results[0].main);

  await program.ask(`/mixes/${mix.id}/samples/${ids[1]}`, "PATCH", { air_voids_pct: 7.5 });
  await page.reload();
  await expect(page.getByText("The air voids of HAM · 2 are now 7.5%. This result was saved with 7.2%.")).toBeVisible();
  await page.getByRole("button", { name: "Calculate again" }).click();
  await expect(row).toContainText("7.50average of 1 of 2 cut samples: 7.5, blank");
});
