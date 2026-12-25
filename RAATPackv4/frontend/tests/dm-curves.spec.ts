import type { Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { basename } from "node:path";
import { demo, ready, sample } from "./demo";
import { expect, test } from "./program";

const FILES = demo("Dynamic Modulus/Winslow"), HIRSCH = demo("Dynamic Modulus").find(f => f.includes("Hirsch"))!;
const NAMES = ["AMPT (EA Shifting)", "VTS Shifting", "No Constraints Shifting", "Witczak Prediction Equation", "Hirsch Model VT Shifting", "Hirsch Model EA Shifting"];
const step = (page: Page, name: string) => page.getByRole("region", { name });
const facts = (page: Page, label: string): Promise<Record<string, string>> => page.getByLabel(label, { exact: true }).locator("div").evaluateAll(all => Object.fromEntries(all.map(d => [...d.children].map(c => c.textContent!))));
const lines = (page: Page, at: number) => step(page, "Master curves").locator(".chartbox").nth(at).evaluate((el: any) => el.data?.map((t: any) => t.name));

test("all six master curves, from an empty test to a restart", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus`);
  const [one, two, three, four, five, six] = ["Samples and volumetrics", "Binder", "AMPT files", "Witczak prediction", "Hirsch prediction", "Master curves"].map(n => step(page, n));
  for (const n of NAMES) await six.getByRole("checkbox", { name: n }).check();
  await six.getByRole("button", { name: "Save and fit the curves" }).click();                   // each one says what it still needs
  await expect(six.getByText("Needs the AMPT files, the volumetrics, the binder and the gradation.")).toBeVisible();

  for (const [name, value] of [["Gmm", "2.473"], ["Gsb", "2.7"], ["Air voids (%)", "4"], ["AC by mix weight (%)", "5"]]) await one.getByLabel(name).fill(value);
  await one.getByRole("button", { name: "Save and calculate E*max" }).click();
  await expect(one.getByText("3,294,290")).toBeVisible();
  await two.getByLabel("Binder grade").selectOption("PG 64-22");
  await two.getByRole("button", { name: "Save the binder" }).click();
  await expect(two.getByLabel("Binder results")).toBeVisible();
  await three.locator("input[type=file]").setInputFiles(FILES);
  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  await expect(three.getByRole("table", { name: "E* and phase angle" })).toBeVisible();
  await expect(six.getByText("Needs the gradation.")).toBeVisible();
  for (const [name, value] of [["Gb", "1.03"], ["Passing No. 200 (%)", "5"], ['Retained on 3/4" (%)', "5"], ['Retained on 3/8" (%)', "25"], ["Retained on No. 4 (%)", "45"]]) await four.getByLabel(name).fill(value);
  await four.getByRole("button", { name: "Save and predict E*" }).click();
  await expect(four.getByText("Predicted E* at 19 points")).toBeVisible();
  await five.locator("input[type=file]").setInputFiles(HIRSCH);
  await expect(five.getByRole("link", { name: basename(HIRSCH) })).toBeVisible();

  // As version 3 fits them. The first is also in version 2's printed report.
  const expected = [{ δ: "3.5734", β: "-1.3135", γ: "-0.5380", "EA (J/mol)": "200,000" }, { δ: "3.6055", β: "-1.2394", γ: "0.5663", C: "1.0715" }, { δ: "3.5967", β: "-1.2399", γ: "0.5642", c: "2.2986", cc: "0.0000", ccc: "-2.5476" },
    { δ: "3.7956", β: "-1.0179", γ: "0.4745", C: "1.2036" }, { δ: "3.5774", β: "-0.8766", γ: "0.4162", C: "1.2943" }, { δ: "3.9601", β: "-0.6795", γ: "-0.5339" }];
  for (const [i, name] of NAMES.entries()) {
    await six.getByRole("tab", { name }).click();
    await expect.poll(() => facts(page, "Fit")).toMatchObject(expected[i]);
    await expect.poll(() => lines(page, 0)).toEqual([i < 3 ? "Measured E*" : i === 3 ? "E* from the Witczak equation" : "E* from the Hirsch model", "Master curve"]);
    await expect.poll(() => lines(page, 1)).toEqual(["Phase angle", "5th-order fit"]);
  }
  await expect(six.locator(".needs")).toHaveCount(0);
  await six.getByRole("tab", { name: "All together" }).click();                       // as version 2's summary
  await expect.poll(() => lines(page, 0)).toEqual(NAMES.flatMap(n => [`${n}, points`, n]));

  const before = (await program.ask(`/mixes/${mix.id}/dynamic-modulus`))[0];
  const port = program.url;
  await program.stop();
  await program.start();
  await page.goto(page.url().replace(port, program.url));
  await expect(step(page, "Master curves").getByRole("tab")).toHaveText([...NAMES, "All together"]);
  expect((await program.ask(`/mixes/${mix.id}/dynamic-modulus`))[0]).toEqual(before);
});

test("the reference temperature and the kind of temperature can be chosen", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const test_ = await ready(program, mix, { curves: ["ea"] });
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus?test=${test_.id}`);
  const six = step(page, "Master curves");
  await expect.poll(async () => (await facts(page, "Fit"))["Shift factor at 68 °F (log)"]).toBe("0.0000");
  await six.getByLabel("Reference temperature (°C)").fill("4");
  await expect(six.getByText("Not saved yet")).toBeVisible();
  await six.getByRole("button", { name: "Save and fit the curves" }).click();
  await expect.poll(async () => (await facts(page, "Fit"))["Shift factor at 68 °F (log)"]).not.toBe("0.0000");
  await six.getByLabel("Temperature used for shifting").selectOption({ label: "Measured in the chamber" });
  await six.getByRole("button", { name: "Save and fit the curves" }).click();
  await expect.poll(async () => Object.keys(await facts(page, "Fit")).filter(k => k.startsWith("Shift")).length).toBeGreaterThan(3);          // the chamber is never exactly the same twice
  const saved = (await program.ask(`/mixes/${mix.id}/dynamic-modulus`))[0];
  expect([saved.inputs.ref_temp_c, saved.inputs.temp_source]).toEqual([4, "chamber"]);
  await six.getByLabel("Reference temperature (°C)").fill("warm");
  await six.getByRole("button", { name: "Save and fit the curves" }).click();
  await expect(six.getByRole("alert")).toHaveText("The reference temperature should be a number, in °C.");
});

test("version 2's warnings are shown where they belong", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const test_ = await ready(program, mix);
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus?test=${test_.id}`);
  const three = step(page, "AMPT files");
  await expect(three.getByText("by more than 13% (COV) at 6 of 19 points. The largest is 25.0%, at 113 °F and 0.01 Hz.")).toBeVisible();
  await expect(three.getByRole("table", { name: "E* and phase angle" }).locator("td.warntext")).toHaveCount(6);
  await expect(three.getByText("R² 0.9955")).toHaveClass("muted");
  for (const width of [1360, 1200, 1000]) {                                          // the scatter is in view, not cut off at the edge of the table
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => three.getByRole("table", { name: "E* and phase angle" }).evaluate(t => t.scrollWidth - t.parentElement!.clientWidth)).toBeLessThanOrEqual(0);
  }
  await expect(three.getByText("below 0.95")).toHaveCount(0);
  // Specimen 2 with the phase angles of its 20 °C file turned upside down.
  const text = readFileSync(FILES.find(f => f.includes("#2_20C"))!, "latin1").split("\n").map(line => {
    const c = line.split(",");
    return c[0].trim() === "Phase angle (Degrees)" ? [c[0], ...c.slice(1).map(v => v.trim() ? String(50 - Number(v)) : v)].join(",") : line;
  }).join("\n");
  await three.getByRole("button", { name: "Take Winslow_#2_20C_Sum.csv out" }).click();
  await three.locator("input[type=file]").setInputFiles({ name: "Changed_#2_20C_Sum.csv", mimeType: "text/csv", buffer: Buffer.from(text, "latin1") });
  await expect(three.getByLabel("Specimen for Changed_#2_20C_Sum.csv")).toHaveValue("2");
  await three.getByRole("button", { name: "Save where each file belongs" }).click();
  await expect(three.getByText(/has an R² below 0\.95 for .*specimen 2 \(0\.\d{4}\)/)).toBeVisible();
  await three.getByRole("tab", { name: "Specimen 2" }).click();
  await expect(three.locator("span.warntext", { hasText: "R² 0." })).toBeVisible();
});

test("it says when the stored files no longer give the saved numbers", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const saved = await ready(program, mix);
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus?test=${saved.id}`);
  await expect(step(page, "AMPT files").getByRole("table", { name: "E* and phase angle" })).toBeVisible();
  await expect(page.getByText("Do not report them")).toHaveCount(0);
  await page.route(/dynamic-modulus\/\w+$/, async route => { const answer = await route.fetch(); await route.fulfill({ response: answer, json: { ...await answer.json(), differs: true } }); });
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("Do not report them until the difference is explained.");
});

test("the mix page lists each test, and says when a sample was corrected later", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const ids = [await sample(program, mix, "AMPT", "1", "cut", 6.4, "170"), await sample(program, mix, "AMPT", "2", "cut", 6.6, "170")];
  const test_ = await ready(program, mix, { samples: ids, volumetrics: { Gmm: 2.473, Gsb: 2.7, air_voids: 6.5, ac_pct: 5 }, curves: ["ea", "witczak"] });
  await page.goto(`/#/mix/${mix.id}`);
  const row = page.getByRole("table", { name: "Dynamic Modulus tests" }).getByRole("row").nth(1);
  await expect(row).toContainText("AMPT · 1, 2");
  await expect(row).toContainText("6.5average of 2 cut samples");
  await expect(row).toContainText("PG 64-22A 10.980, VTS -3.680");
  await expect(row).toContainText("9 used1 warning");
  await expect(row).toContainText("AMPT (EA Shifting)at 20 °C, target temperatures1 not fitted");
  await program.ask(`/mixes/${mix.id}/samples/${ids[1]}`, "PATCH", { air_voids_pct: 6.9 });
  await page.reload();
  await expect(page.getByText("The air voids of AMPT · 2 are now 6.9%. This result was saved with 6.6%.")).toBeVisible();
  await row.getByRole("link", { name: "Open AMPT · 1, 2" }).click();

  const one = step(page, "Samples and volumetrics");
  await expect(page.getByText("This result was saved with 6.6%.")).toBeVisible();
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.5");                    // a saved result does not change by itself
  await one.getByRole("button", { name: "Use it" }).click();
  await one.getByRole("button", { name: "Save and calculate E*max" }).click();
  await expect(page.getByText("This result was saved with")).toHaveCount(0);
  await expect(one.getByLabel("Air voids (%)")).toHaveValue("6.65");
  expect((await program.ask(`/mixes/${mix.id}/dynamic-modulus`))[0].values.curves.ea.params).not.toEqual(test_.values.curves.ea.params);

  await page.getByText(/^Every save so far/).click();
  await expect(page.getByText("Specimen 2: AMPT · 2, 170 mm, cut, 6.6% → AMPT · 2, 170 mm, cut, 6.9%. Air voids (%): 6.5 → 6.65")).toBeVisible();
  await page.getByRole("button", { name: "Remove this test" }).click();
  await page.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByText("No tests yet.")).toBeVisible();
  await page.goto(`/#/mix/${mix.id}/dynamic-modulus?test=${test_.id}`);
  await expect(page.getByRole("alert")).toContainText("This Dynamic Modulus test is not in the mix.");
});
