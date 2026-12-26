import { demo, load, sample } from "./demo";
import { expect, test } from "./program";
import { SLOWER } from "./slower";

const SIZES = { dimensions: { diameter_mm: 150, thickness_mm: 62 } };

test("the tests stay on the page when an older answer arrives after a newer one", async ({ page, program }) => {
  // The mix page asks for the tests when it opens, and again when it knows the samples. Here the first answer comes last.
  const mix = await program.withMix("Example"), used = await sample(program, mix, "115", "1", "compacted");
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ ...SIZES, sample: used }]);
  let asked = 0, late = 0;
  await page.route(`**/api/mixes/${mix.id}/samples`, async route => { await new Promise(done => setTimeout(done, 300)); await route.continue(); });
  for (const what of ["tests", "dynamic-modulus"]) await page.route(`**/api/mixes/${mix.id}/${what}`, async (route, request) => {
    if (request.method() !== "GET" || asked++ > 1) return route.continue();
    const answer = await route.fetch();
    await new Promise(done => setTimeout(done, 1200));
    await route.fulfill({ response: answer });
    late++;
  });
  await page.goto(`/#/mix/${mix.id}`);
  const results = page.getByRole("table", { name: "IDEAL-CT results" });
  await expect(results).toContainText("116.5");
  await expect.poll(() => late).toBe(2);
  await page.waitForTimeout(300);
  await expect(results).toContainText("116.5");
  expect(asked).toBeGreaterThan(2);
});

test("two quick changes to samples both stay when the answer to the first comes last", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  for (const n of ["1", "2"]) await sample(program, mix, "115", n, "compacted", 7);
  await page.goto(`/#/mix/${mix.id}`);
  const row = (n: string) => page.getByRole("row", { name: new RegExp(`^115 · ${n} `) });
  await expect(row("2")).toContainText("7.0");
  let asked = 0, late = false;
  await page.route(`**/api/mixes/${mix.id}/samples`, async (route, request) => {
    if (request.method() !== "GET" || asked++) return route.continue();
    const answer = await route.fetch();                       // the list as it is after the first change
    await new Promise(done => setTimeout(done, 3000));
    await route.fulfill({ response: answer });
    late = true;
  });
  for (const [n, voids] of [["1", "6.1"], ["2", "6.4"]]) {
    await row(n).getByRole("button", { name: /Edit/ }).click();
    await page.getByRole("dialog").getByLabel("Air voids (%)").fill(voids);
    await page.getByRole("dialog").getByRole("button", { name: /^Save/ }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
  }
  await expect(row("2")).toContainText("6.4");
  await expect.poll(() => late, { timeout: 8000 * SLOWER }).toBe(true);
  await page.waitForTimeout(300);
  await expect(row("1")).toContainText("6.1");
  await expect(row("2")).toContainText("6.4");
});

test("a chart that takes long keeps its place, and says so", async ({ page, program }) => {
  const mix = await program.withMix("Example"), used = await sample(program, mix, "115", "1", "compacted");
  await load(program, mix, "ideal_ct", demo("IDEAL-CT").slice(0, 1), [{ ...SIZES, sample: used }]);
  let draw = () => {};
  const wait = new Promise<void>(done => { draw = done; });
  await page.route("**/chart", async route => { await wait; await route.continue(); });
  for (const where of ["", "/side-by-side"]) {
    await page.goto(`/#/mix/${mix.id}${where}`);
    const place = page.getByText("Drawing the curves…");
    await expect(place).toBeVisible();
    await expect(page.locator(".chartbox")).toHaveCount(0);
    if (!where) continue;
    draw();
    await expect(page.locator(".chartbox .plot-container")).toHaveCount(1);
    await expect(place).toHaveCount(0);
  }
});
