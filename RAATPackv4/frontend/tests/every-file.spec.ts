import { basename } from "node:path";
import { demo, load, saved, TEMPLATES } from "./demo";
import { expect, test } from "./program";

/** Every sample file of the nine tests with one file for each result, loaded with the screens. Dynamic Modulus has its own tests. */
const SIZES: Record<string, [string, Record<string, number>]> = {
  ideal_ct: ["IDEAL-CT", { "Thickness (mm)": 62, "Diameter (mm)": 150 }], scb: ["SCB", { "Thickness (mm)": 50, "Ligament Length (mm)": 58 }], cold_scb: ["Cold SCB", { "Thickness (mm)": 25, "Radius (mm)": 75, "Notch Length (mm)": 15 }],
  dct: ["DCT", { "Diameter (mm)": 150, "Thickness (mm)": 50, "Ligament (mm)": 83 }], htidt: ["HTIDT", { "Thickness (mm)": 150, "Diameter (mm)": 150 }], bond: ["Bond Strength", { "Diameter (mm)": 150, "Length (mm)": 50 }],
  beam: ["BEAM", { "Width (mm)": 100, "Height (mm)": 100, "Length (mm)": 100 }], hamburg: ["HAM", {}], apa: ["APA", {}],
};

for (const [kind, [folder, sizes]] of Object.entries(SIZES)) test(`every ${folder} sample file runs from the screens`, async ({ page, program }) => {
  const mix = await program.withMix("Screens"), files = demo(folder);
  await page.goto(`/#/mix/${mix.id}/add-test?test=${kind}`);
  const template = TEMPLATES[kind as keyof typeof TEMPLATES];
  if (template) await page.getByLabel("File template").selectOption(template);
  await page.locator("input[type=file]").setInputFiles(files);
  for (const [label, value] of Object.entries(sizes)) for (const f of files) await page.getByLabel(`${label} for ${basename(f)}`, { exact: true }).fill(String(value));
  await page.getByRole("group", { name: /^Test conditions/ }).getByLabel("Test temperature (°C)").fill("20");
  await page.getByRole("button", { name: `Save ${files.length} files` }).click();
  await expect(page.getByRole("region", { name: "Tests" }).getByRole("table")).toBeVisible();
  const runs = await saved(program, mix);
  expect(runs.map((r: any) => [r.file_name, r.error, r.inputs.conditions])).toEqual(files.map(f => [basename(f), "", { temperature_c: 20 }]));

  // The same files without the screens give the same numbers, so nothing was lost or changed on the way.
  const direct = await program.ask("/mixes", "POST", { name: "Direct" });
  const expected = await load(program, direct, kind as keyof typeof TEMPLATES, files, runs.map((r: any) => ({ dimensions: r.inputs.dimensions })));
  expect(runs.map((r: any) => r.values)).toEqual(expected.map((r: any) => r.values));
  expect(Object.values(runs[0].inputs.dimensions).sort()).toEqual(Object.values(sizes).sort());
});
