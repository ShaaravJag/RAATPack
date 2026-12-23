import { expect, Program, test } from "./program";

/** Made-up rows. B - C is always 2000 g and Gmm 2.500, so 4500 g gives a Gmb of 2.250 and 10.0% air voids. */
const row = (type: string, id: string | number, dry = 4500) =>
  [type, id, dry.toFixed(1), "2650.0", "4650.0", "25.0", "1.000", (dry / 2000).toFixed(3), "2.500", (100 - dry / 50).toFixed(1)].join("\t");

async function mixWith(program: Program, sheets: Record<string, string[]>) {
  const mix = await program.withMix("Example");
  for (const [tab, rows] of Object.entries(sheets)) {
    const types = [...new Set(rows.map(r => r.split("\t")[0]))];
    await program.ask(`/mixes/${mix.id}/samples`, "POST", { text: rows.join("\n"), tab, kinds: Object.fromEntries(types.map(t => [t, /^(LTOA )?\d+$|Beam/.test(t) ? "compacted" : "cut"])) });
  }
  return mix;
}
const saved = async (program: Program, mix: { id: string }) => (await program.ask(`/mixes/${mix.id}/samples`)).samples;

test("each sheet has its own tab, with its own samples and averages", async ({ page, program }) => {
  const mix = await mixWith(program, { "62": [row("62", 1), row("APA", 1)], "115": [row("115", 1), row("115", 2, 4550), row("SCB/DCT", 1)], beams: [row("Beam", 1)] });
  await page.goto(`/#/mix/${mix.id}`);
  const tab = (name: string) => page.getByRole("tab", { name });
  await expect(page.getByRole("tab")).toHaveText(["62 mm 2", "115 mm 3", "170 mm 0", "Beams 1"]);
  await expect(page.getByRole("rowheader")).toHaveText(["62 · 1", "APA · 1"]);

  await tab("115 mm").click();
  await expect(page.getByRole("rowheader")).toHaveText(["115 · 1", "115 · 2", "SCB/DCT · 1"]);
  await expect(page.getByRole("row", { name: /^115: average air voids of 2 samples, standard deviation 0\.71 9\.50$/ })).toBeVisible();
  await page.reload();                                                // the open tab is remembered
  await expect(page.getByRole("rowheader")).toHaveCount(3);

  await page.keyboard.press("Tab");
  await tab("115 mm").focus();
  await page.keyboard.press("ArrowRight");
  await expect(tab("170 mm")).toBeFocused();
  await expect(page.getByText("Nothing in 170 mm yet.")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.getByRole("rowheader")).toHaveText(["Beam · 1"]);
});

test("a table goes into the open tab whatever its sample types say, and a paste can be undone", async ({ page, program }) => {
  const mix = await mixWith(program, { "115": [row("115", 1)] });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("tab", { name: "170 mm" }).click();
  await page.getByRole("button", { name: "Paste samples" }).click();
  await expect(page.getByRole("heading", { name: "Paste into 170 mm" })).toBeVisible();
  await page.getByLabel("Paste the table").fill([row("115", 1), row("SCB/DCT", 1)].join("\n"));
  await page.getByRole("button", { name: "Save 2 samples in 170 mm" }).click();
  await expect(page.getByRole("tab")).toHaveText(["62 mm 0", "115 mm 1", "170 mm 2", "Beams 0"]);
  await expect(page.getByRole("rowheader")).toHaveText(["115 · 1", "SCB/DCT · 1"]);

  await page.getByRole("button", { name: "Undo this paste" }).click();
  await expect(page.getByText("Nothing in 170 mm yet.")).toBeVisible();
  expect((await saved(program, mix)).map((s: { tab: string; label: string }) => [s.tab, s.label])).toEqual([["115", "115 · 1"]]);
});

test("add a sample by hand, then remove it", async ({ page, program }) => {
  const mix = await mixWith(program, { "62": [row("62", 1)] });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Add a sample" }).click();
  const box = page.getByRole("dialog", { name: "Add a sample to 62 mm" });
  await box.getByRole("button", { name: "Add sample" }).click();
  await expect(box.getByRole("alert")).toHaveText("Enter a sample type, such as LTOA 115.");
  for (const [name, value] of Object.entries({ "Sample type": "62", "Sample ID": "2", "Wt in air (g)": "4550", "Wt in water (g)": "2650", "SSD (g)": "4650", "k factor": "1", "Gmm": "2.5" }))
    await box.getByLabel(name, { exact: true }).fill(value);
  await box.getByRole("button", { name: "Use these" }).click();
  await box.getByRole("button", { name: "Add sample" }).click();
  await expect(page.getByRole("row", { name: /^62 · 2 Edit 62 · 2 4550\.0 2650\.0 4650\.0 1\.000000 2\.275 2\.500 9\.0$/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /^62: average air voids of 2 samples, standard deviation 0\.71 9\.50$/ })).toBeVisible();

  const edit = page.getByRole("button", { name: "Edit 62 · 2" });
  await edit.click();
  await page.keyboard.press("Escape");
  await expect(edit).toBeFocused();                                   // back where it was opened
  await edit.click();
  await page.getByRole("button", { name: "Remove sample" }).click();
  await expect(page.getByText("Take 62 · 2 out of this mix? The record keeps its values.")).toBeVisible();
  expect(await saved(program, mix)).toHaveLength(2);
  await page.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByRole("rowheader")).toHaveText(["62 · 1"]);
});

test("the air voids are in view on a small window", async ({ page, program }) => {
  const mix = await mixWith(program, { "115": [row("LTOA SCB/DCT", 14), row("LTOA SCB/DCT", 15)] });
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto(`/#/mix/${mix.id}`);
  await expect(page.getByRole("tabpanel", { name: "115 mm" })).toBeVisible();
  const table = page.getByRole("table", { name: "Cut samples" });
  expect(await table.evaluate(t => t.parentElement!.scrollWidth - t.parentElement!.clientWidth)).toBe(0);
});

test("rename a sample and correct a weight, and see what it was", async ({ page, program }) => {
  const mix = await mixWith(program, { "115": [row("115", 1), row("115", 2)] });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Edit 115 · 1" }).click();
  const edit = page.getByRole("dialog", { name: "Edit 115 · 1" });
  await expect(edit.getByText("The weights give Gmb 2.250 and air voids 10.0%. This matches the boxes above.")).toBeVisible();
  await edit.getByLabel("Sample type").fill("LTOA 115");
  await edit.getByLabel("Sample ID").fill("12");
  await edit.getByLabel("Wt in air (g)").fill("4400.0");
  await expect(edit.getByText("The weights give Gmb 2.200 and air voids 12.0%. The boxes above are different.")).toBeVisible();
  await expect(edit.getByLabel("Air voids (%)")).toHaveValue("10.0");                 // nothing changes by itself
  await edit.getByRole("button", { name: "Use these" }).click();
  await expect(edit.getByLabel("Air voids (%)")).toHaveValue("12.0");
  await edit.getByRole("button", { name: "Save changes" }).click();

  await expect(edit).toBeHidden();
  const changed = page.getByRole("row", { name: /^LTOA 115 · 12/ });
  await expect(changed).toContainText("Edited4400.02650.04650.025.01.0000002.2002.50012.0");
  await expect(changed.getByText("4400.0")).toHaveAttribute("title", /^Was 4500\.0\. Changed by Test Person, \d+ \w+ \d{4}, \d\d:\d\d$/);
  await page.getByRole("button", { name: "Edit LTOA 115 · 12" }).click();
  await expect(page.getByRole("dialog").getByRole("listitem")).toContainText(
    ["Sample type: 115 → LTOA 115 Test Person", "Sample ID: 1 → 12", "Wt in air: 4500.0 → 4400.0", "Gmb: 2.25 → 2.2", "Air voids: 10.0 → 12.0"]);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  expect((await saved(program, mix))[1]).toMatchObject({ label: "115 · 2", dry_g: 4500, edits: [] });
});

test("every box can be edited, and a sample can be moved to another tab", async ({ page, program }) => {
  const mix = await mixWith(program, { "115": [row("115", 1) + "\t15.2", row("115", 2)] });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Edit 115 · 1" }).click();
  const edit = page.getByRole("dialog");
  await edit.getByLabel("Tab", { exact: true }).selectOption("Beams");
  await edit.getByLabel("Compacted or cut").selectOption("Cut");
  for (const [name, value] of Object.entries({ "Sample type": "Beam", "Sample ID": "3B", "Wt in air (g)": "4501.5", "Wt in water (g)": "2651.5", "SSD (g)": "4652.5",
    "Water temp (°C)": "24.0", "k factor": "0.998271", "Gmb": "2.247", "Gmm": "2.512", "Air voids (%)": "", "Column 11": "15.9" }))
    await edit.getByLabel(name, { exact: true }).fill(value);
  await edit.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status").getByText("Beam · 3B moved to Beams")).toBeVisible();
  await expect(page.getByRole("rowheader")).toHaveText(["115 · 2"]);
  await page.getByRole("tab", { name: "Beams" }).click();
  await expect(page.getByRole("table", { name: "Cut samples" }).getByRole("rowheader")).toHaveText(["Beam · 3B"]);
  expect((await saved(program, mix))[0]).toMatchObject({ tab: "beams", kind: "cut", type: "Beam", number: "3B", dry_g: 4501.5, in_water_g: 2651.5, surface_dry_g: 4652.5,
    water_temp_c: 24, k: 0.998271, gmb: 2.247, gmm: 2.512, air_voids_pct: null, extra: { "Column 11": "15.9" } });
});

test("a change that cannot be right is refused, and what was typed is still there", async ({ page, program }) => {
  const mix = await mixWith(program, { "115": [row("115", 1), row("115", 2)] });
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Edit 115 · 1" }).click();
  const edit = page.getByRole("dialog"), save = edit.getByRole("button", { name: "Save changes" });
  await edit.getByLabel("Sample ID").fill("2");
  await save.click();
  await expect(edit.getByRole("alert")).toHaveText("115 · 2 is already in the 115 mm tab. Nothing was saved.");
  await edit.getByLabel("Gmm").fill("2.5x");
  await save.click();
  await expect(edit.getByRole("alert")).toHaveText("Gmm should be a number or blank.");
  await expect(edit.getByLabel("Sample ID")).toHaveValue("2");
  await edit.getByRole("button", { name: "Cancel" }).click();
  expect((await saved(program, mix)).map((s: { label: string; edits: [] }) => [s.label, s.edits.length])).toEqual([["115 · 1", 0], ["115 · 2", 0]]);
});
