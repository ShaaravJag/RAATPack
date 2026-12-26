import type { Page } from "@playwright/test";
import { demo, load, sample, saved } from "./demo";
import { expect, test } from "./program";

const SCB = { dimensions: { thickness_mm: 50, ligament_mm: 59 }, conditions: { temperature_c: 25 } };
/** Counts every real click, also over a change of page. */
const countClicks = (page: Page) => page.addInitScript(() => addEventListener("click", e => { if (e.isTrusted && e.detail) sessionStorage.setItem("clicks", String(Number(sessionStorage.getItem("clicks")) + 1)); }, true));
const clicks = (page: Page) => page.evaluate(() => { const n = Number(sessionStorage.getItem("clicks")); sessionStorage.removeItem("clicks"); return n; });
const fact = (page: Page, name: string) => page.locator(".facts > div", { has: page.getByText(name, { exact: true }) }).locator("dd");

test("everything about one sample is on its page, at most two clicks from its number", async ({ page, program }) => {
  await countClicks(page);
  const mix = await program.withMix("Example mix"), other = await program.withMix("Other mix");
  const weights = { dry_g: 4000, in_water_g: 2300, surface_dry_g: 4010, k: 1, gmm: 2.5, gmb: 2.339 };
  const typed = async (values: object) => { const after = await program.ask(`/mixes/${mix.id}/samples/typed`, "POST", values); return after.samples[after.samples.length - 1].id as string; };
  const whole = await typed({ tab: "115", kind: "compacted", type: "115", number: "12", air_voids_pct: 6.4, ...weights });
  const cut = await typed({ tab: "115", kind: "cut", type: "SCB", number: "12", air_voids_pct: 5.3 }), second = await typed({ tab: "115", kind: "cut", type: "HAM", number: "12", air_voids_pct: 5.8 });
  const stranger = await sample(program, mix, "SCB", "3", "cut", 7.7);
  await sample(program, other, "115", "12", "compacted");
  await program.ask(`/mixes/${mix.id}/samples/links`, "POST", { links: { [cut]: whole, [second]: whole } });
  await program.ask(`/mixes/${mix.id}/samples/${cut}`, "PATCH", { air_voids_pct: 5.5 });
  await load(program, mix, "scb", demo("SCB").slice(0, 2), [{ ...SCB, sample: cut }, { ...SCB, sample: stranger }]);
  await load(program, mix, "hamburg", [demo("HAM")[0]], [{ conditions: { temperature_c: 50 }, samples: [second, stranger] }]);
  const dm = await program.ask(`/mixes/${mix.id}/dynamic-modulus/new`, "PATCH", { samples: [cut, null, null] });
  expect(dm.inputs.specimens[0].id).toBe(cut);
  const [own, , wheels] = await saved(program, mix);

  // From the list of mixes: type the number, and open the sample. One click, or two with the one into the box.
  await page.goto("/");
  await page.getByLabel("Find a mix or a sample").click();
  await page.keyboard.type("12");
  const hits = page.getByRole("table", { name: "Samples found" });
  await expect(hits.getByRole("row")).toHaveCount(5);
  await expect(hits.getByRole("row", { name: /115 · 12 Other mix/ })).toBeVisible();
  await hits.getByRole("row", { name: /SCB · 12 Example mix/ }).getByRole("link", { name: "SCB · 12" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "SCB · 12" })).toBeVisible();
  expect(await clicks(page)).toBe(2);

  // Both sets of air voids, the weights, the correction, and only its own tests with every result.
  await expect(fact(page, "Air voids as compacted")).toHaveText("6.4% 115 · 12");
  await expect(fact(page, "Air voids after cutting")).toHaveText("5.5% SCB · 125.8% HAM · 12");
  await expect(page.getByRole("table", { name: "Compacted samples" }).getByRole("row", { name: /^115 · 12/ })).toContainText("4000.02300.04010.0");
  await expect(page.getByRole("table", { name: "Cut samples" }).getByRole("row", { name: /^SCB · 12 from 115 · 12/ })).toContainText("5.5");
  await expect(page.getByText("Air voids: 5.3 → 5.5")).toBeVisible();
  const scb = page.getByRole("table", { name: "Intermediate Temperature SCB results" });
  await expect(scb.locator("tbody tr")).toHaveCount(1);
  await expect(scb.locator("td.main")).toHaveText(own.values.flexibility_index.toFixed(2));
  for (const value of [own.values.Gf_J_per_m2.toFixed(1), "50.0", "59.0", "25 °C"]) await expect(scb).toContainText(value);
  await expect(page.locator(".chartbox .nsewdrag").first()).toBeVisible();
  await expect(page.getByRole("table", { name: "Dynamic Modulus tests" }).getByRole("row", { name: /SCB · 12/ })).toBeVisible();
  await expect(page.getByRole("table", { name: "Hamburg results" })).toHaveCount(0);
  await expect(page.getByText("SCB · 3")).toHaveCount(0);

  // The compacted sample shows the tests on everything that was cut from it.
  await page.getByRole("table", { name: "Compacted samples" }).getByRole("link", { name: "115 · 12" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "115 · 12" })).toBeVisible();
  await expect(scb.locator("tbody tr")).toHaveCount(1);
  const hamburg = page.getByRole("table", { name: "Hamburg results" });
  for (const side of ["left", "right"]) await expect(hamburg).toContainText(wheels.values[side].max_rut_mm.toFixed(2));
  await expect(page.getByText("Which sample was under which wheel is not recorded")).toBeVisible();
  await expect(fact(page, "Air voids after cutting")).toContainText("5.8% HAM · 12");

  // From the page of the mix, one click. From a result and from side by side, two.
  await clicks(page);
  await page.goto(`/#/mix/${mix.id}`);
  await page.getByRole("table", { name: "Cut samples" }).getByRole("link", { name: "HAM · 12" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "HAM · 12" })).toBeVisible();
  expect(await clicks(page)).toBe(1);
  await page.goto(`/#/mix/${mix.id}`);
  await scb.getByRole("button", { name: "SCB · 3", exact: true }).click();
  await scb.getByRole("link", { name: "Everything about SCB · 3" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "SCB · 3" })).toBeVisible();
  expect(await clicks(page)).toBe(2);
  await expect(fact(page, "Air voids as compacted")).toHaveText("Not linked to a compacted sample. Choose one with Edit.");
  await page.goto(`/#/mix/${mix.id}/side-by-side`);
  await page.getByRole("table", { name: "Intermediate Temperature SCB side by side" }).getByRole("button", { name: "SCB · 12", exact: true }).click();
  await page.getByRole("link", { name: "Everything about SCB · 12" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "SCB · 12" })).toBeVisible();
  expect(await clicks(page)).toBe(2);
});

test("a sample is corrected and removed on its own page", async ({ page, program }) => {
  const mix = await program.withMix("Example mix");
  const whole = await sample(program, mix, "170", "3", "compacted", 7, "170"), cut = await sample(program, mix, "DCT", "3", "cut", 6, "170");
  await page.goto(`/#/mix/${mix.id}/sample/${cut}`);
  await expect(fact(page, "Air voids as compacted")).toHaveText("Not linked yet. It may be cut from 170 · 3: choose that with Edit.");
  await expect(page.getByText("No tests on DCT · 3 yet.")).toBeVisible();
  await page.locator(".pagehead").getByRole("button", { name: "Edit DCT · 3" }).click();
  await page.getByLabel("Cut from").selectOption(whole);
  await page.getByLabel("Air voids (%)").fill("6.2");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(fact(page, "Air voids as compacted")).toHaveText("7.0% 170 · 3");
  await expect(fact(page, "Air voids after cutting")).toHaveText("6.2% DCT · 3");
  await page.locator(".pagehead").getByRole("button", { name: "Edit DCT · 3" }).click();
  await page.getByRole("button", { name: "Remove sample" }).click();
  await page.getByRole("button", { name: "Yes, remove it" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Example mix" })).toBeVisible();
  await expect(page.getByRole("tab", { name: /170 mm/ })).toHaveAttribute("aria-selected", "true");
  await page.goto(`/#/mix/${mix.id}/sample/${cut}`);
  await expect(page.getByText("This sample is no longer in the mix.")).toBeVisible();
});

test("the list of mixes is searched, shows the tests run, and a search is still there after going back", async ({ page, program }) => {
  const mix = await program.withMix("Example 9.5 mm"), other = await program.withMix("Example 19 mm");
  await program.ask(`/mixes/${other.id}`, "PATCH", { client: "Client B" });
  const s = await sample(program, mix, "SCB", "7", "cut");
  await load(program, mix, "scb", [demo("SCB")[0]], [{ ...SCB, sample: s }]);
  await load(program, mix, "apa", [demo("APA")[0]], [{}]);
  await page.goto("/");
  const list = page.getByRole("table").last(), search = page.getByRole("searchbox");
  await expect(list.getByRole("row", { name: /^Example 9.5 mm.* 1 SCB, APA/ })).toBeVisible();
  await expect(list.getByRole("row", { name: /^Example 19 mm Client B 0 None yet/ })).toBeVisible();
  await search.fill("client b");
  await expect(page.getByRole("link", { name: "Example 9.5 mm" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Example 19 mm" })).toBeVisible();
  await search.fill("nothing like it");
  await expect(page.getByText("No mix or sample was found.")).toBeVisible();
  await search.fill("scb 7");
  await expect(page.getByText("No mix has this in its name, project, client, mix type or binder.")).toBeVisible();
  await page.getByRole("link", { name: "SCB · 7" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "SCB · 7" })).toBeVisible();
  await page.goBack();
  await expect(search).toHaveValue("scb 7");
  await expect(page.getByRole("link", { name: "SCB · 7" })).toBeVisible();
  await search.fill("");
  await expect(page.getByRole("link", { name: "Example 9.5 mm" })).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(1);
});
