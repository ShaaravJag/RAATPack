import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { demo, load, sample, saved, stopped } from "./demo";
import { expect, test } from "./program";
import { SLOWER } from "./slower";

const SCB = { dimensions: { thickness_mm: 50, ligament_mm: 59 } };
const panel = (page: Page, name: string) => page.getByRole("region", { name: new RegExp(`^${name}`) });
/** What is really on the chart: each curve's name, colour, dash, width and whether it is in front. */
const curves = (page: Page, name: string) => panel(page, name).locator(".chartbox").evaluate((el: any) => (el.data ?? []).map((t: any) => ({ name: t.name, color: t.line.color, dash: t.line.dash, width: t.line.width, front: t.zorder, points: t.x.length, last: t.y[t.y.length - 1] })));
const open = async (page: Page, mix: { id: string }) => { await page.goto(`/#/mix/${mix.id}/side-by-side`); await expect(page.getByRole("heading", { name: "Side by side" })).toBeVisible(); };
/** The average, standard deviation and COV worked out here, apart from the program. */
function statistics(values: number[]) {
  const mean = values.reduce((a, b) => a + b, 0) / values.length, sd = Math.sqrt(values.reduce((a, v) => a + (v - mean) ** 2, 0) / (values.length - 1));
  return { mean, sd, cov: 100 * sd / mean };
}
const statRow = (page: Page, name: string, which: string) => panel(page, name).getByRole("row", { name: new RegExp(`^${which}`) });

test("three Hamburg and four APA files are on one page, each wheel alone and all averaged", async ({ page, program }) => {
  const mix = await program.withMix("Wheels"), ham: string[] = [];
  for (const n of ["1", "2", "3", "4", "5", "6"]) ham.push(await sample(program, mix, "HAM", n, "cut", 6 + Number(n) / 10, "62"));
  const files = demo("HAM"), at = { conditions: { temperature_c: 50 } };
  await load(program, mix, "hamburg", [files[0], files[1], await stopped(program, files[0], 17000)], [0, 2, 4].map(i => ({ ...at, samples: ham.slice(i, i + 2) })));
  await load(program, mix, "apa", demo("APA"), demo("APA").map(() => ({ conditions: { temperature_c: 64 } })));
  const runs = await saved(program, mix);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("link", { name: "Side by side" }).click();

  const hamburg = panel(page, "Hamburg").getByRole("table"), apa = panel(page, "APA").getByRole("table");
  await expect(hamburg.getByRole("checkbox")).toHaveCount(6, { timeout: 15000 * SLOWER });                    // straight from the mix, all seven files are still being read
  await expect(apa.getByRole("checkbox")).toHaveCount(8);
  const ruts = runs.filter((r: any) => r.test === "hamburg").flatMap((r: any) => [r.values.left.max_rut_mm, r.values.right.max_rut_mm]);
  await expect(hamburg.locator("td.main")).toHaveText([...ruts.map((v: number) => new RegExp(`^${v.toFixed(2)}`)), ...Object.values(statistics(ruts)).map((v, i) => new RegExp(`^${v.toFixed(i === 2 ? 1 : 2)}`))]);
  await expect(hamburg.getByText("estimated beyond the test")).toHaveCount(2);
  await expect(hamburg.getByText(/^3\.\d\d measured by pass 1\d,\d{3}$/)).toHaveCount(2);                 // what was measured stands beside an estimate
  await expect(hamburg.getByText("2 estimated ruts are lower than the ruts that were already measured, so they are too low.")).toBeVisible();
  await expect(hamburg.getByText("2 of these ruts are estimated beyond the end of their tests.")).toBeVisible();
  await expect(statRow(page, "Hamburg", "Average")).toContainText("6 wheels, over every file");
  await expect(statRow(page, "Hamburg", "Average")).toContainText("New in v4");
  await expect(statRow(page, "Hamburg", "Average").locator("td").first()).toHaveText("6.35");                                 // 6.15, 6.35 and 6.55: each file once

  const wheels = runs.filter((r: any) => r.test === "apa").flatMap((r: any) => ["left", "center", "right"].map(w => r.values[`${w}_rut_mm`]).filter(v => v !== null));
  await expect(apa.locator("td.main")).toHaveText([...wheels.map((v: number) => v.toFixed(2)), ...Object.values(statistics(wheels)).map((v, i) => v.toFixed(i === 2 ? 1 : 2))]);
  await expect(apa.getByRole("rowgroup").nth(1)).toContainText("64 °C, last reading at 8,000 cycles");

  // Fourteen curves, each with its own name, colour and dash.
  await expect.poll(async () => (await curves(page, "Hamburg")).length).toBe(6);
  await expect.poll(async () => (await curves(page, "APA")).length).toBe(8);
  expect((await curves(page, "Hamburg")).map((c: any) => c.name)).toEqual(["HAM · 1, 2", "HAM · 3, 4", "HAM · 5, 6"].flatMap(n => [`${n}, left wheel`, `${n}, right wheel`]));
  expect(new Set((await curves(page, "APA")).map((c: any) => c.color + c.dash)).size).toBe(8);
  expect((await curves(page, "APA")).map((c: any) => c.last)).toEqual(wheels);                          // an APA rut is the last reading, so each curve belongs to its row
  const deepest = runs.filter((r: any) => r.test === "hamburg").flatMap((r: any) => [r.values.left.measured_rut_mm, r.values.right.measured_rut_mm]);
  (await curves(page, "Hamburg")).forEach((c: any, i: number) => expect(Math.abs(c.last - deepest[i])).toBeLessThan(.2));
});

test("a sample is left out with a reason, stays in sight, and is put back", async ({ page, program }) => {
  const mix = await program.withMix("Leaving out"), ids: string[] = [];
  for (const n of ["1", "2", "3"]) ids.push(await sample(program, mix, "SCB", n, "cut", 7));
  await load(program, mix, "scb", demo("SCB").slice(0, 3), ids.map(id => ({ ...SCB, sample: id, conditions: { temperature_c: 25 } })));
  const before = await saved(program, mix), index = before.map((r: any) => r.values.flexibility_index as number);
  await open(page, mix);
  const average = statRow(page, "Intermediate Temperature SCB", "Average"), main = average.locator("td.main");
  await expect(main).toHaveText(statistics(index).mean.toFixed(2));
  await expect(average).toContainText("3 samples");

  // Without a reason nothing happens, and Escape leaves everything as it was.
  const tick = page.getByRole("checkbox", { name: "Count SCB · 2 in the average" });
  await tick.click();
  const box = page.getByRole("dialog", { name: "Leave SCB · 2 out of the average" });
  await box.getByRole("button", { name: "Leave it out" }).click();
  await expect(box.getByRole("alert")).toHaveText("Give a short reason first.");
  await box.getByLabel("Why is it left out?").fill("   ");
  await box.getByRole("button", { name: "Leave it out" }).click();
  await expect(box.getByRole("alert")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(box).toBeHidden();
  await expect(tick).toBeChecked();
  await expect(tick).toBeFocused();
  await expect(main).toHaveText(statistics(index).mean.toFixed(2));

  await tick.click();
  await box.getByLabel("Why is it left out?").fill("Cracked while it was cut");
  await page.keyboard.press("Enter");
  await expect(main).toHaveText(((index[0] + index[2]) / 2).toFixed(2));
  await expect(average).toContainText("2 of 3 samples");
  await expect(tick).not.toBeChecked();
  const row = page.getByRole("row", { name: /SCB · 2/ });
  await expect(row).toContainText("Left out: Cracked while it was cut (Test Person");
  await expect(row.locator("td.main")).toHaveText(index[1].toFixed(2));
  await expect(page.getByRole("button", { name: "SCB · 2 (left out)" })).toBeVisible();
  await page.reload();
  await expect(row).toContainText("Left out: Cracked while it was cut");

  await page.getByRole("button", { name: "Change the reason for SCB · 2" }).click();
  const change = page.getByRole("dialog", { name: "Change the reason" });
  await expect(change.getByLabel("Why is it left out?")).toHaveValue("Cracked while it was cut");
  await change.getByLabel("Why is it left out?").fill("Cracked in the saw");
  await change.getByRole("button", { name: "Save the reason" }).click();
  await expect(row).toContainText("Left out: Cracked in the saw");

  await tick.click();
  await expect(tick).toBeChecked();
  await expect(main).toHaveText(statistics(index).mean.toFixed(2));
  await expect(page.getByText(/Left out:/)).toHaveCount(0);
  expect(await saved(program, mix)).toEqual(before);
});

test("choosing a row brings its curve forward, and any curve can be hidden", async ({ page, program }) => {
  const mix = await program.withMix("Curves");
  await load(program, mix, "scb", demo("SCB"), demo("SCB").map(() => ({ ...SCB, conditions: { temperature_c: 25 } })));
  await open(page, mix);
  const name = "Intermediate Temperature SCB", now = () => curves(page, name);
  await expect.poll(async () => (await now()).length).toBe(4);
  const plain = await now();
  expect(plain.every((c: any) => c.width === 2 && !c.front && c.color.length === 7)).toBe(true);

  const second = page.getByRole("button", { name: "SCB Demo File 2.xlsx", exact: true }).first();
  await second.click();
  await expect(second).toHaveAttribute("aria-pressed", "true");
  await expect.poll(async () => (await now()).map((c: any) => c.width)).toEqual([2, 3.5, 2, 2]);
  expect((await now()).map((c: any) => [c.front, c.color])).toEqual(plain.map((c: any, i: number) => i === 1 ? [1, c.color] : [0, c.color + "38"]));
  await second.click();
  await expect.poll(now).toEqual(plain);
  await panel(page, name).locator("tbody td.main").nth(2).click();                                                             // anywhere in a row
  await expect.poll(async () => (await now()).map((c: any) => c.width)).toEqual([2, 2, 3.5, 2]);

  const keys = page.getByRole("group", { name: `Curves of ${name}` });
  await keys.getByRole("button", { name: "SCB Demo File 1.xlsx" }).click();
  await expect.poll(async () => (await now()).map((c: any) => c.name)).toEqual(plain.slice(1).map((c: any) => c.name));
  await expect(keys.getByRole("button", { name: "SCB Demo File 1.xlsx" })).toHaveAttribute("aria-pressed", "false");
  await page.getByRole("button", { name: "SCB Demo File 1.xlsx", exact: true }).first().click();                               // a chosen curve can always be seen
  await expect.poll(async () => (await now()).length).toBe(4);
  await keys.getByRole("button", { name: "Hide every curve" }).click();
  await expect.poll(async () => (await now()).length).toBe(0);
  await keys.getByRole("button", { name: "Show every curve" }).click();
  await expect.poll(async () => (await now()).length).toBe(4);
});

test("a zoom is kept while curves are chosen and hidden", async ({ page, program }) => {
  const mix = await program.withMix("Zoom");
  await load(program, mix, "scb", demo("SCB").slice(0, 3), [SCB, SCB, SCB]);
  await open(page, mix);
  const chart = page.locator(".chartbox"), range = () => chart.evaluate((el: any) => el._fullLayout?.xaxis.range.map((v: number) => v.toFixed(3)));
  await expect(chart.locator(".nsewdrag")).toBeVisible();
  const all = await range();
  await chart.scrollIntoViewIfNeeded();
  const area = (await chart.locator(".nsewdrag").boundingBox())!;
  await page.mouse.move(area.x + area.width * .2, area.y + area.height * .5);
  await page.mouse.down();
  await page.mouse.move(area.x + area.width * .6, area.y + area.height * .5, { steps: 5 });
  await page.mouse.up();
  await expect.poll(range).not.toEqual(all);
  const zoomed = await range();
  await page.getByRole("button", { name: "SCB Demo File 2.xlsx", exact: true }).first().click();
  await expect.poll(async () => (await curves(page, "Intermediate")).map((c: any) => c.width)).toEqual([2, 3.5, 2]);
  expect(await range()).toEqual(zoomed);
  await page.getByRole("group", { name: /^Curves of/ }).getByRole("button", { name: /File 3/ }).click();
  await expect.poll(async () => (await curves(page, "Intermediate")).length).toBe(2);
  expect(await range()).toEqual(zoomed);
});

test("samples tested differently have their own averages, and none has both", async ({ page, program }) => {
  const mix = await program.withMix("Groups"), ids: string[] = [];
  for (const type of ["SCB", "SCB", "LTOA SCB", "LTOA SCB"]) ids.push(await sample(program, mix, type, String(ids.length + 1), "cut", 7));
  await load(program, mix, "scb", demo("SCB"), ids.map(id => ({ ...SCB, sample: id, conditions: { temperature_c: 25 } })));
  const index = (await saved(program, mix)).map((r: any) => r.values.flexibility_index as number);
  await open(page, mix);
  const groups = page.getByRole("table").locator("tbody");
  await expect(groups).toHaveCount(2);
  await expect(groups.nth(0).getByRole("row").first()).toHaveText("25 °C, not aged");
  await expect(groups.nth(1).getByRole("row").first()).toHaveText("25 °C, aged (LTOA)");
  for (const [i, pair] of [index.slice(0, 2), index.slice(2)].entries())
    await expect(groups.nth(i).getByRole("row", { name: /^Average/ }).locator("td.main")).toHaveText(statistics(pair).mean.toFixed(2));
  // The main result is the first one after the air voids.
  await expect(page.getByRole("columnheader")).toContainText(["In the average", "Sample", "Air voids (%)", "Flexibility Index (FI)"]);
});

test("ten or more curves can still be told apart", async ({ page, program }) => {
  const mix = await program.withMix("Many");
  // Four copies of the three sample files, each a little different, because the same file is only taken once.
  const copies = [1, 2, 3, 4].flatMap(n => demo("HTIDT").map((f, i) => { const copy = join(program.folder, `HTIDT ${n}${i}.csv`); writeFileSync(copy, readFileSync(f, "latin1") + "\n".repeat(n), "latin1"); return copy; }));
  await load(program, mix, "htidt", copies, copies.map(() => ({ dimensions: { thickness_mm: 95, diameter_mm: 150 } })));
  await open(page, mix);
  await expect.poll(async () => (await curves(page, "HT-IDT")).length).toBe(12);
  await expect(page.getByText("Thickness (mm): 95.0, the file says 62.2")).toHaveCount(4);                // the first sample file, four times
  const now = await curves(page, "HT-IDT");
  expect(new Set(now.map((c: any) => c.color + c.dash)).size).toBe(12);
  expect(new Set(now.map((c: any) => c.color)).size).toBe(8);                   // no ninth colour: the ninth curve is the first colour in dashes
  expect(now[8]).toMatchObject({ color: now[0].color, dash: "dash" });
});

test("a mix without tests says what to do, and Dynamic Modulus has its own page", async ({ page, program }) => {
  const mix = await program.withMix("Empty");
  await open(page, mix);
  await expect(page.getByText("There is nothing to compare yet.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Add a test" })).toBeVisible();
  await program.ask(`/mixes/${mix.id}/dynamic-modulus/new`, "PATCH", { ref_temp_c: 21 });
  await page.reload();
  await expect(panel(page, "Dynamic Modulus").getByRole("link")).toHaveCount(1);
  await expect(page.getByText("There is nothing to compare yet.")).toHaveCount(0);
});

test("air voids far from the average and a wide scatter are marked and explained, by the limits in the settings", async ({ page, program }) => {
  const mix = await program.withMix("Notes"), voids = [6.4, 7, 7.6], used: string[] = [];
  for (const [i, v] of voids.entries()) used.push(await sample(program, mix, "SCB", String(i + 1), "cut", v));
  await load(program, mix, "scb", demo("SCB").slice(0, 3), used.map(s => ({ ...SCB, conditions: { temperature_c: 25 }, sample: s })));
  const runs = await saved(program, mix), cov = statistics(runs.map((r: any) => r.values.flexibility_index)).cov;
  await open(page, mix);
  const table = panel(page, "Intermediate Temperature SCB").getByRole("table");
  await expect(table.getByText("The air voids of SCB · 1 (6.4%) and SCB · 3 (7.6%) are more than 0.5 percentage points from the group's average of 7%.")).toBeVisible();
  await expect(table.locator("tbody tr:not(.stat) td.marked")).toHaveText(["6.4", "7.6"]);
  const wide = () => statRow(page, "Intermediate Temperature SCB", "COV").locator("td.main");
  await program.ask("/settings", "PATCH", { cov_by_test: { scb: Math.floor(cov) } });
  await page.reload();
  await expect(wide()).toHaveClass(/marked/);
  await expect(table.getByText(new RegExp(`The scatter \\(COV\\) is above ${Math.floor(cov)}% for .*Flexibility Index \\(FI\\): ${cov.toFixed(1)}%`))).toBeVisible();
  await program.ask("/settings", "PATCH", { cov_by_test: { scb: 100 }, air_voids_apart_pct: 0.6 });
  await page.reload();
  await expect(wide()).toHaveText(cov.toFixed(1));
  await expect(table.locator("td.marked")).toHaveCount(0);
  await expect(table.getByText("Note:")).toHaveCount(0);
});

test("a straight line against air voids is drawn only where the samples support one", async ({ page, program }) => {
  const mix = await program.withMix("Trend"), voids = [5.2, 6.1, 7.4, 8], used: string[] = [];
  for (const [i, v] of voids.entries()) used.push(await sample(program, mix, "SCB", String(i + 1), "cut", v));
  const files = demo("SCB");
  await load(program, mix, "scb", files.slice(0, 4), used.map(s => ({ ...SCB, conditions: { temperature_c: 25 }, sample: s })));
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ dimensions: { thickness_mm: 62, diameter_mm: 150 }, air_voids_pct: 7 }]);
  const values = (await saved(program, mix)).slice(0, 4).map((r: any) => r.values);
  const line = (y: number[], x = voids) => {                                         // worked out here, apart from the program
    const mx = x.reduce((a, b) => a + b) / x.length, my = y.reduce((a, b) => a + b) / y.length;
    const xy = x.reduce((a, v, i) => a + (v - mx) * (y[i] - my), 0), xx = x.reduce((a, v) => a + (v - mx) ** 2, 0), yy = y.reduce((a, v) => a + (v - my) ** 2, 0);
    return { slope: xy / xx, start: my - xy / xx * mx, r2: xy * xy / (xx * yy) };
  };
  await open(page, mix);
  const trend = panel(page, "Intermediate Temperature SCB").getByRole("region", { name: "Results against air voids" });
  const drawn = () => trend.locator(".chartbox").evaluate((el: any) => el.data.map((t: any) => ({ name: t.name, x: [...t.x], y: [...t.y], mode: t.mode })));
  const says = async (label: string, y: number[], x = voids) => {
    const l = line(y, x), five = (v: number) => Math.abs(v).toPrecision(5);
    await expect(trend.locator(".equation")).toHaveText(`${label} = ${l.start < 0 ? "−" : ""}${five(l.start)} ${l.slope < 0 ? "−" : "+"} ${five(l.slope)} × air voids (%)`);
    await expect(trend.getByText(`R² = ${l.r2.toFixed(3)}, from ${x.length} samples between ${x[0].toFixed(1)}% and 8.0% air voids. It says nothing outside that range.`)).toBeVisible();
    const [straight, ...points] = await drawn();
    expect(straight.mode).toBe("lines"); expect(points.every((p: any) => p.mode === "markers")).toBe(true);
    expect([straight.x[0], straight.x[straight.x.length - 1]]).toEqual([x[0], 8]);              // never past the tested range
    straight.x.forEach((v: number, i: number) => expect(straight.y[i]).toBeCloseTo(l.start + l.slope * v, 6));
    expect(points.map((p: any) => [p.x[0], p.y[0]])).toEqual(x.map((v, i) => [v, y[i]]));
  };
  await expect(trend.getByText("New in v4")).toBeVisible();
  const fi = values.map((v: any) => v.flexibility_index);
  await says("Flexibility Index (FI)", fi);
  await expect(trend.locator(".pointkeys span")).toHaveText(["SCB · 1", "SCB · 2", "SCB · 3", "SCB · 4"]);
  await trend.getByRole("combobox").selectOption("Fracture Energy, Gf (J/m2)");
  await says("Fracture Energy, Gf (J/m2)", values.map((v: any) => v.Gf_J_per_m2));
  await trend.getByRole("combobox").selectOption("Flexibility Index (FI)");

  // Leaving a sample out changes the line at once, and with too few there is an explanation instead.
  const leave = async (name: string) => { await panel(page, "Intermediate Temperature SCB").getByRole("checkbox", { name: `Count ${name} in the average` }).click(); await page.getByLabel("Why is it left out?").fill("Cracked"); await page.getByRole("button", { name: "Leave it out" }).click(); };
  await leave("SCB · 1");
  await says("Flexibility Index (FI)", fi.slice(1), voids.slice(1));
  await leave("SCB · 2");
  await expect(trend.getByText("No line is drawn. A line needs at least 3 samples with different air voids, and here there are 2.")).toBeVisible();
  await expect(trend.locator(".chartbox")).toHaveCount(0);
  await expect(panel(page, "IDEAL-CT").getByText("No line is drawn. A line needs at least 3 samples with different air voids, and here there is 1.")).toBeVisible();
});
