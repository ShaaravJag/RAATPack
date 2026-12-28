import { demo, load, saved, TEMPLATES } from "./demo";
import { expect, test } from "./program";

const [one, two] = demo("HTIDT");
const sizes = { thickness_mm: 150, diameter_mm: 150 };

test("the usual conditions are filled in, and what the file says is shown beside them", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await program.ask("/settings", "PATCH", { usual: { htidt: { temperature_c: 44, diameter_mm: 150 } } });
  await page.goto(`/#/mix/${mix.id}/add-test?test=htidt`);
  await page.getByLabel("File template").selectOption(TEMPLATES.htidt);
  await page.locator("input[type=file]").setInputFiles([one, two]);
  const conditions = page.getByRole("group", { name: /^Test conditions/ });
  await expect(conditions.getByLabel("Test temperature (°C)")).toHaveValue("44");
  await expect(conditions).toContainText("The files say 25 °C");                         // and it is not put in the box
  await conditions.getByLabel("Loading speed (mm/min)").fill("fast");
  const first = page.getByRole("row", { name: /^HTIDT Demo File 1/ }), second = page.getByRole("row", { name: /^HTIDT Demo File 2/ });
  await expect(first.getByLabel(/^Diameter/)).toHaveValue("150");
  await expect(first).toContainText("file says 62.2");
  await expect(second).toContainText("file says 149.9");
  await expect(first).not.toContainText("file says 150");
  await first.getByLabel(/^Thickness/).fill("62.2");
  await expect(first).not.toContainText("file says");
  await second.getByLabel(/^Thickness/).fill("95");

  await page.getByRole("button", { name: "Save 2 files" }).click();
  await expect(page.getByRole("alert")).toHaveText("Loading speed (mm/min) should be a number or blank.");
  await conditions.getByLabel("Loading speed (mm/min)").fill("50");
  await page.getByRole("button", { name: "Save 2 files" }).click();
  const results = page.getByRole("table", { name: "HT-IDT results" });
  await expect(results.getByRole("row", { name: /Demo File 1/ })).toContainText("44 °C (the file says 25 °C), 50 mm/min");
  await expect(results.getByRole("row", { name: /Demo File 2/ })).toContainText("file says 95.3");
  const runs = await saved(program, mix);
  expect(runs.map((r: any) => [r.inputs.conditions, r.inputs.dimensions.thickness_mm])).toEqual([[{ temperature_c: 44, speed_mm_min: 50 }, 62.2], [{ temperature_c: 44, speed_mm_min: 50 }, 95]]);
});

test("a condition can be corrected, and the record keeps the old one", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "htidt", [one], [{ dimensions: sizes }]);                    // as saved before there were conditions
  const [before] = await saved(program, mix);
  await page.goto(`/#/mix/${mix.id}`);
  const row = page.getByRole("table", { name: "HT-IDT results" }).getByRole("row", { name: /Demo File 1/ });
  await expect(row).toContainText("Conditions not entered, the file says 25 °C");
  await row.getByRole("button", { name: /^Edit/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("The file says 62.2 mm");
  await dialog.getByLabel("Test temperature (°C)").fill("44");
  await expect(dialog).toContainText("The file says 25 °C");
  await dialog.getByRole("button", { name: "Save and calculate again" }).click();
  await expect(row).toContainText("44 °C (the file says 25 °C)");
  await row.getByRole("button", { name: /^Edit/ }).click();
  await expect(dialog.getByRole("listitem").nth(1)).toContainText("Test temperature (°C): blank → 44");
  const [after] = await saved(program, mix);
  expect(after.values).toEqual(before.values);
});

test("a wheel test says when it was stopped before the planned passes", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  const [apa] = demo("APA");
  await load(program, mix, "apa", [apa], [{ samples: [], dimensions: {}, conditions: { temperature_c: 64, hose_pressure_psi: 100, wheel_load_lb: 100, cycles: 8000 } }]);
  await load(program, mix, "hamburg", demo("HAM").slice(0, 1), [{ samples: [], dimensions: {}, conditions: { passes: 30000 } }]);
  await page.goto(`/#/mix/${mix.id}`);
  await expect(page.getByRole("table", { name: "APA results" })).toContainText("64 °C, 100 psi, 100 lb, 8,000 cycles");
  await expect(page.getByRole("table", { name: "APA results" })).not.toContainText("the file says");
  await expect(page.getByRole("table", { name: "Hamburg results" })).toContainText("30,000 passes (the file says 19,998 passes)");
});
