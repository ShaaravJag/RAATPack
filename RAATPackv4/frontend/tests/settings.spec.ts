import { demo, TEMPLATES } from "./demo";
import { expect, test } from "./program";

const PICTURE = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");

test("version 3's settings, the limits and the usual conditions are saved", async ({ page, program }) => {
  await program.withMix("Example");
  await page.goto("/");
  await page.getByRole("link", { name: "Settings" }).click();
  const limits = page.getByRole("region", { name: "Limits for notes" }), usual = page.getByRole("region", { name: "Usual test conditions" }), reports = page.getByRole("region", { name: "Reports" });
  await expect(limits.getByLabel(/^Scatter/)).toHaveValue("15");
  await expect(limits.getByLabel(/^Air voids further/)).toHaveValue("0.5");
  await expect(limits.getByLabel(/^Pasted air voids/)).toHaveValue("0.1");
  await expect(usual.getByLabel("Test temperature (°C)").first()).toHaveValue("");       // nothing is assumed
  await expect(reports.getByLabel("Institution")).toHaveValue("Rutgers Asphalt Pavement Laboratory");

  await limits.getByLabel(/^Scatter/).fill("0");
  await limits.getByLabel("Beam Fatigue").fill("30");
  await limits.getByRole("button", { name: "Save limits for notes" }).click();
  await expect(limits.getByRole("alert")).toHaveText("The COV limit should be a number above 0, and not more than 100.");
  await limits.getByLabel(/^Scatter/).fill("12.5");
  await limits.getByRole("button", { name: "Save limits for notes" }).click();
  await expect(limits.getByRole("alert")).toHaveCount(0);

  const ideal = usual.getByRole("group", { name: "IDEAL-CT" });
  await ideal.getByLabel("Test temperature (°C)").fill("25");
  await ideal.getByLabel("Diameter (mm)").fill("wide");
  await usual.getByRole("button", { name: "Save usual test conditions" }).click();
  await expect(usual.getByRole("alert")).toHaveText("IDEAL-CT: Diameter (mm) should be a number or blank.");
  await ideal.getByLabel("Diameter (mm)").fill("150");
  await usual.getByRole("button", { name: "Save usual test conditions" }).click();
  await expect(usual.getByRole("alert")).toHaveCount(0);

  await reports.getByLabel("Institution").fill("Another Lab");
  await reports.getByLabel("Format that is offered first").selectOption("PDF");
  await reports.getByRole("button", { name: "Save reports" }).click();
  await expect.poll(async () => (await program.ask("/settings")).institution).toBe("Another Lab");
  expect(await program.ask("/settings")).toMatchObject({ cov_pct: 12.5, cov_by_test: { beam: 30 }, usual: { ideal_ct: { temperature_c: 25, diameter_mm: 150 } }, export_format: "pdf" });

  await page.reload();
  await expect(limits.getByLabel("Beam Fatigue")).toHaveValue("30");
  await expect(ideal.getByLabel("Diameter (mm)")).toHaveValue("150");
  await ideal.getByLabel("Test temperature (°C)").fill("");                              // a value can be taken away again
  await usual.getByRole("button", { name: "Save usual test conditions" }).click();
  await expect.poll(async () => (await program.ask("/settings")).usual).toEqual({ ideal_ct: { diameter_mm: 150 } });
  await ideal.getByLabel("Diameter (mm)").fill("");                                      // the last one of a test too
  await usual.getByRole("button", { name: "Save usual test conditions" }).click();
  await expect.poll(async () => (await program.ask("/settings")).usual).toEqual({});
});

test("light or dark is used at once and after opening the program again", async ({ page, program }) => {
  await program.withMix("Example");
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/#/settings");
  const ground = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await expect(page.getByLabel("Light or dark")).toHaveValue("system");
  const light = await ground();
  await page.getByLabel("Light or dark").selectOption("Dark");
  await expect.poll(ground).not.toBe(light);
  const dark = await ground();
  await page.goto("/#/");
  await page.reload();
  await expect.poll(ground).toBe(dark);
  await page.goto("/#/settings");
  await page.getByLabel("Light or dark").selectOption("As this computer is set");
  await expect.poll(ground).toBe(light);
});

test("a logo is chosen, shown and removed, and only a picture is accepted", async ({ page, program }) => {
  await program.withMix("Example");
  await page.goto("/#/settings");
  const reports = page.getByRole("region", { name: "Reports" }), logo = reports.getByRole("img", { name: "The logo for reports" });
  await reports.locator("input[type=file]").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: Buffer.from("<svg/>") });
  await expect(reports.getByRole("alert")).toHaveText("The logo should be a PNG or JPG picture.");
  await reports.locator("input[type=file]").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: PICTURE });
  await expect(logo).toBeVisible();
  await expect.poll(() => logo.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBe(1);
  await expect(reports.getByRole("alert")).toHaveCount(0);
  await reports.getByRole("button", { name: "Remove the logo" }).click();
  await expect(logo).toHaveCount(0);
});

test("sizes that are filled in can be changed for one file, and the next file starts with them again", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await program.ask("/settings", "PATCH", { usual: { ideal_ct: { diameter_mm: 150 } } });
  const [one, two] = demo("IDEAL-CT");
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  await page.getByLabel("File template").selectOption(TEMPLATES.ideal_ct);
  await page.locator("input[type=file]").setInputFiles(one);
  await page.getByLabel("Diameter (mm) for IDEALCT Demo File 1.xlsx").fill("149.5");
  await page.locator("input[type=file]").setInputFiles(two);
  await expect(page.getByLabel("Diameter (mm) for IDEALCT Demo File 2.xlsx")).toHaveValue("150");
  await expect(page.getByLabel("Diameter (mm) for IDEALCT Demo File 1.xlsx")).toHaveValue("149.5");
  await expect(page.getByLabel("Thickness (mm) for IDEALCT Demo File 2.xlsx")).toHaveValue("");
});

test("saving one part keeps what is typed in another", async ({ page, program }) => {
  await program.withMix("Example");
  await page.goto("/#/settings");
  const limits = page.getByRole("region", { name: "Limits for notes" });
  await page.getByLabel("Institution").fill("Not saved yet");
  await limits.getByLabel(/^Scatter/).fill("20");
  await limits.getByRole("button", { name: "Save limits for notes" }).click();
  await page.getByLabel("Light or dark").selectOption("Light");
  await expect.poll(async () => { const s = await program.ask("/settings"); return [s.cov_pct, s.theme, s.institution]; }).toEqual([20, "light", "Rutgers Asphalt Pavement Laboratory"]);
  await expect(page.getByLabel("Light or dark")).toHaveValue("light");
  await expect(page.getByLabel("Institution")).toHaveValue("Not saved yet");
});

test("another test starts with its own usual conditions", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await program.ask("/settings", "PATCH", { usual: { ideal_ct: { temperature_c: 25 }, htidt: { temperature_c: 44 } } });
  await page.goto(`/#/mix/${mix.id}/add-test?test=ideal_ct`);
  await page.getByLabel("File template").selectOption(TEMPLATES.ideal_ct);
  await page.locator("input[type=file]").setInputFiles(demo("IDEAL-CT")[0]);
  await expect(page.getByLabel("Test temperature (°C)")).toHaveValue("25");
  await page.getByLabel("Test temperature (°C)").fill("30");
  await page.getByRole("radio", { name: /HT-IDT/ }).check();
  await page.getByLabel("File template").selectOption(TEMPLATES.htidt);
  await page.locator("input[type=file]").setInputFiles(demo("HTIDT")[0]);
  await expect(page.getByLabel("Test temperature (°C)")).toHaveValue("44");
});
