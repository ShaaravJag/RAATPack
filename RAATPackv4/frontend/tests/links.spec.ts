import { expect, Program, test } from "./program";

const row = (type: string, id: string | number) => [type, id, "4500.0", "2650.0", "4650.0", "25.0", "1.000", "2.250", "2.500", "10.0"].join("\t");
async function mixWith(program: Program, rows: string[]) {
  const mix = await program.withMix("Example");
  const types = [...new Set(rows.map(r => r.split("\t")[0]))];
  await program.ask(`/mixes/${mix.id}/samples`, "POST", { text: rows.join("\n"), tab: "115", kinds: Object.fromEntries(types.map(t => [t, /^(LTOA )?115$/.test(t) ? "compacted" : "cut"])) });
  return mix;
}
/** cut sample -> the compacted one it is linked to, as saved. */
async function links(program: Program, mix: { id: string }) {
  const samples: { id: string; label: string; cut_from: string | null }[] = (await program.ask(`/mixes/${mix.id}/samples`)).samples;
  return Object.fromEntries(samples.filter(s => s.cut_from).map(s => [s.label, samples.find(o => o.id === s.cut_from)!.label]));
}

test("matches are offered, and only the ticked ones are linked", async ({ page, program }) => {
  const mix = await mixWith(program, [row("115", 12), row("115", 14), row("LTOA 115", 14), row("SCB/DCT", 12), row("LTOA SCB/DCT", 14), row("DCT LTOA", 11), row("OVERLAY", 12)]);
  await page.goto(`/#/mix/${mix.id}`);
  const matches = page.getByRole("region", { name: "Which compacted sample was each one cut from?" });
  await expect(matches.getByRole("listitem")).toHaveText(["SCB/DCT · 12 from 115 · 12", "LTOA SCB/DCT · 14 from LTOA 115 · 14", "OVERLAY · 12 from 115 · 12"]);
  await expect(matches.getByText("Not linked: DCT LTOA · 11.")).toBeVisible();
  expect(await links(program, mix)).toEqual({});

  await matches.getByRole("checkbox", { name: "OVERLAY · 12" }).uncheck();
  await matches.getByRole("button", { name: "Link 2 samples" }).click();
  await expect(page.getByRole("status").getByText("2 samples linked")).toBeVisible();
  await expect(page.getByRole("table", { name: "Cut samples" }).getByRole("rowheader")).toHaveText(
    ["SCB/DCT · 12 from 115 · 12", "LTOA SCB/DCT · 14 from LTOA 115 · 14", "DCT LTOA · 11", "OVERLAY · 12"]);
  expect(await links(program, mix)).toEqual({ "SCB/DCT · 12": "115 · 12", "LTOA SCB/DCT · 14": "LTOA 115 · 14" });
  await expect(matches.getByRole("listitem")).toHaveText(["OVERLAY · 12 from 115 · 12"]);          // still waiting for an answer
});

test("choose another compacted sample, or none", async ({ page, program }) => {
  const mix = await mixWith(program, [row("115", 1), row("115", 2), row("SCB/DCT", 1), row("OVERLAY", 7)]);
  await page.goto(`/#/mix/${mix.id}`);
  const from = page.getByRole("dialog").getByLabel("Cut from"), save = page.getByRole("button", { name: "Save changes" });
  const open = (name: string) => page.getByRole("button", { name: `Edit ${name}` }).click();
  await open("OVERLAY · 7");
  await expect(from.getByRole("option")).toHaveText(["Not linked", "115 · 1", "115 · 2"]);
  await from.selectOption("115 · 2");
  await save.click();
  await expect(page.getByRole("rowheader", { name: "OVERLAY · 7 from 115 · 2" })).toBeVisible();

  await open("SCB/DCT · 1");
  await expect(from.getByRole("option", { selected: true })).toHaveText("Suggested: 115 · 1");
  await from.selectOption("Not linked");
  await save.click();
  await expect(page.getByRole("region", { name: "Which compacted sample was each one cut from?" })).toBeHidden();        // answered, so it is not asked again
  expect(await links(program, mix)).toEqual({ "OVERLAY · 7": "115 · 2" });
  await open("115 · 1");
  await expect(from).toBeHidden();                                    // only a cut sample is cut from another
});

test("it says which links are lost before a sample is moved or removed", async ({ page, program }) => {
  const mix = await mixWith(program, [row("115", 1), row("SCB/DCT", 1), row("OVERLAY", 1)]);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("button", { name: "Link 2 samples" }).click();
  await expect(page.getByRole("rowheader", { name: "SCB/DCT · 1 from 115 · 1" })).toBeVisible();
  await page.getByRole("button", { name: "Edit SCB/DCT · 1" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Tab", { exact: true }).selectOption("170 mm");
  await expect(box.getByText("Its link to 115 · 1 will be removed.")).toBeVisible();
  await box.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Edit 115 · 1" }).click();
  await box.getByLabel("Tab", { exact: true }).selectOption("170 mm");
  await expect(box.getByRole("status")).toHaveText("2 cut samples will no longer be linked to it: SCB/DCT · 1, OVERLAY · 1.");
  await box.getByRole("button", { name: "Remove sample" }).click();
  await expect(box.getByText("The record keeps its values. 2 cut samples will no longer be linked to it")).toBeVisible();
  await box.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByRole("rowheader")).toHaveText(["SCB/DCT · 1", "OVERLAY · 1"]);
  expect(await links(program, mix)).toEqual({});
});
