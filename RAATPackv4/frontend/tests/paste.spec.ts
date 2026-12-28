import { expect, test } from "./program";

const HEADINGS = "Sample\tSample\tWt in Air\tWt in Water\tSSD Water\tWater Temp\tCorrection (k)\tSpecific\tSpecific\tAir Voids\n"
  + "Type\tID\t(grams)\t(grams)\t(grams)\t(°C)\tFactor\tGravity\tGravity\t(%)\n";
/** Made-up rows. B - C is always 2000 g and Gmm 2.500, so 4500 g gives a Gmb of 2.250 and 10.0% air voids. */
const row = (type: string, id: string | number, dry = 4500) =>
  [type, id, dry.toFixed(1), "2650.0", "4650.0", "25.0", "1.000", (dry / 2000).toFixed(3), "2.500", (100 - dry / 50).toFixed(1)].join("\t");
const TEN = [row("115", 1, 4500), row("", 2, 4510), row("", 3, 4520), row("LTOA 115", 1, 4530), row("", 2, 4540),
  row("SCB/DCT", 1, 4550), row("", 2, 4560), row("LTOA SCB/DCT", 1, 4570), row("Hamburg", 1, 4580), row("", 2, 4590)].join("\n") + "\n";

test("copy ten samples from Excel, check them and save, in under a minute", async ({ page, context, program }) => {
  const mix = await program.withMix("Example");
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: program.url });
  await page.goto(`/#/mix/${mix.id}?tab=115`);
  await page.evaluate(text => navigator.clipboard.writeText(text), HEADINGS + TEN + "Ave\t\t\t\t\t\t\t2.272\t2.500\t9.1\n");
  const start = Date.now();

  await page.getByRole("button", { name: "Paste samples" }).click();
  await page.keyboard.press("ControlOrMeta+V");                       // the paste box is already selected
  await expect(page.getByText("10 samples read, 3 rows left out.")).toBeVisible();
  const read = page.getByRole("table", { name: "How the table was read" });
  await expect(read.getByRole("row", { name: "13 Summary row Ave · 2.272 · 2.500 · 9.1" })).toBeVisible();
  await expect(page.getByRole("radiogroup", { name: "LTOA 115" }).getByLabel("Compacted")).toBeChecked();
  await expect(page.getByRole("radiogroup", { name: "Hamburg" }).getByLabel("Cut")).toBeChecked();
  expect((await program.ask(`/mixes/${mix.id}/samples`)).samples).toEqual([]);      // nothing saved yet

  await page.getByRole("button", { name: "Save 10 samples in 115 mm" }).click();
  await expect(page.getByRole("status").getByText("10 samples saved in 115 mm.")).toBeVisible();
  expect(Date.now() - start).toBeLessThan(60_000);

  const compacted = page.getByRole("table", { name: "Compacted samples" }), cut = page.getByRole("table", { name: "Cut samples" });
  await expect(compacted.getByRole("row", { name: "115 · 2 Edit 115 · 2 4510.0 2650.0 4650.0 25.0 1.000000 2.255 2.500 9.8", exact: true })).toBeVisible();
  await expect(compacted.getByRole("row", { name: /^115: average air voids of 3 samples, standard deviation 0.20 9.80$/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: "115 mm" })).toHaveAttribute("aria-selected", "true");
  await expect(cut.getByRole("rowheader")).toHaveText(["SCB/DCT · 1", "SCB/DCT · 2", "LTOA SCB/DCT · 1", "Hamburg · 1", "Hamburg · 2"]);

  await program.stop();                                               // still there after closing the program
  await program.start();
  await page.goto(`${program.url}/#/mix/${mix.id}`);
  await expect(page.getByRole("rowheader")).toHaveCount(10);
});

test("a row with a problem stops the save until it is left out, and a note does not", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Paste samples" }).click();
  const bad = [row("115", 1), row("", 2).replace("4500.0", "45oo"), row("", 3).replace(/10\.0$/, "6.5")].join("\n");
  await page.getByLabel("Paste the table").fill(bad);

  await expect(page.getByText('Wt in Air is "45oo", which is not a number.')).toBeVisible();
  await expect(page.getByText("Air voids are 6.5% in the table, but the weights give 10.00%.")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Row 2 (115 · 2) has a problem.");
  await expect(page.getByRole("button", { name: "Save 3 samples" })).toBeDisabled();
  await page.getByLabel("Keep row 2").uncheck();
  await expect(page.getByText("You left this row out")).toBeVisible();
  await page.getByRole("radiogroup", { name: "115" }).getByLabel("Cut").check();
  await page.getByRole("button", { name: "Save 2 samples" }).click();

  await expect(page.getByRole("table", { name: "Cut samples" }).getByRole("rowheader")).toHaveText(["115 · 1", "115 · 3"]);
  await expect(page.getByRole("row", { name: /115 · 3 .* 6\.5$/ })).toBeVisible();      // the pasted value is the one kept
  await expect(page.getByText("Air voids are 6.5% in the table, but the weights give 10.00%.")).toBeVisible();      // and still noted
});

test("something that is not the table says what to copy, and pasting again works", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Paste samples" }).click();
  await page.getByLabel("Paste the table").fill("115\t12\t4500.0");
  await expect(page.getByRole("alert")).toContainText("This has 3 columns. The lab's table has ten");
  await page.getByLabel("Paste the table").fill(row("115", 1));
  await expect(page.getByRole("button", { name: "Save 1 sample" })).toBeEnabled();
  await page.getByRole("button", { name: "Cancel" }).click();
  expect((await program.ask(`/mixes/${mix.id}/samples`)).samples).toEqual([]);
});
