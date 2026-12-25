import { execFileSync } from "node:child_process";
import { readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { demo, load, ready, sample } from "./demo";
import { expect, PYTHON, test, type Program } from "./program";

const SCB = { dimensions: { thickness_mm: 50, ligament_mm: 59 } };
/** Change a saved result outside the program, which itself never does that. */
const byHand = (program: Program, change: string, column = "outcome", which = "test = 'scb'") => execFileSync(PYTHON, ["-c", `
import json, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
[trigger] = db.execute("SELECT sql FROM sqlite_master WHERE name = 'a_result_is_never_changed'").fetchone()
db.execute("DROP TRIGGER a_result_is_never_changed")
[(id, text)] = db.execute("SELECT result.id, ${column} FROM result JOIN test_run ON test_run.id = run_id WHERE ${which} ORDER BY result.id LIMIT 1").fetchall()
v = json.loads(text) if text[0] in "{[" else text
${change}
db.execute("UPDATE result SET ${column} = ? WHERE id = ?", [v if isinstance(v, str) else json.dumps(v), id])
db.execute(trigger); db.commit()`, join(program.folder, "mixes.db")]);
const open = async (page: Page, mix: { id: string }) => { await page.goto(`/#/mix/${mix.id}`); await page.getByRole("button", { name: "Recheck", exact: true }).click(); return page.getByRole("region", { name: "Recheck", exact: true }); };

test("an untouched mix passes, with every result listed", async ({ page, program }) => {
  const mix = await program.withMix("Example"), used = await sample(program, mix, "SCB", "1", "cut", 6.1);
  const [run] = await load(program, mix, "scb", demo("SCB").slice(0, 2), [{ ...SCB, sample: used }, SCB]);
  await program.ask(`/mixes/${mix.id}/tests/${run.id}`, "PATCH", { dimensions: { thickness_mm: 51, ligament_mm: 59 } });
  await ready(program, mix, { curves: ["ea"] });
  const before = await program.ask(`/mixes/${mix.id}/side-by-side`);
  const panel = await open(page, mix);
  await expect(panel.getByRole("status")).toContainText("All 5 saved results are the same, to the last digit.");             // two of the first file, one of the second, two of Dynamic Modulus
  await expect(panel.getByRole("status")).toContainText("11 machine files");
  await expect(panel.getByRole("alert")).toHaveCount(0);
  await panel.getByText("Every result that was checked").click();
  await expect(panel.getByRole("row")).toHaveCount(6);
  await expect(panel.getByRole("row", { name: /SCB SCB · 1 Earlier result, 1 of 2 .* Same$/ })).toBeVisible();
  await expect(panel.getByText("This cannot check what was typed or pasted")).toBeVisible();
  expect(await program.ask(`/mixes/${mix.id}/side-by-side`)).toEqual(before);
  await panel.getByRole("button", { name: "Close" }).click();
  await expect(panel).toHaveCount(0);
});

test("a changed number is named, with both numbers and the size of the difference", async ({ page, program }) => {
  const mix = await program.withMix("Example"), [run] = await load(program, mix, "scb", demo("SCB").slice(0, 2), [SCB, SCB]);
  byHand(program, "v['flexibility_index'] *= 1.005");
  const panel = await open(page, mix), index = run.values.flexibility_index;
  await expect(panel.getByRole("alert")).toContainText("Of 2 saved results, 1 no longer gives the saved numbers.");
  const row = panel.getByRole("row", { name: /^Flexibility Index \(FI\)/ });
  await expect(row).toHaveCount(1);
  await expect(row.getByRole("cell")).toHaveText(["Flexibility Index (FI)", String(index * 1.005), String(index), "0.5%"]);
  await expect(panel.getByText("was probably changed outside RAAT-Pack.")).toBeVisible();
});

test("small differences from another computer are shown and are not an error", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await load(program, mix, "scb", demo("SCB").slice(0, 2), [SCB, SCB]);
  byHand(program, "v['flexibility_index'] *= 1 + 3e-12");
  byHand(program, "v = 'Python 3.12, NumPy 2, SciPy 1, Windows AMD64'", "made_with");
  const panel = await open(page, mix);
  await expect(panel.getByRole("status")).toContainText("Of 2 saved results, 1 is the same to the last digit. The other one differs only in the last digits, by at most 3 × 10⁻¹⁰ %.");
  await expect(panel.getByRole("alert")).toHaveCount(0);
  await expect(panel.getByRole("cell", { name: "3 × 10⁻¹⁰ %" })).toBeVisible();
  await expect(panel.getByText("It was saved on another kind of computer (Python 3.12, NumPy 2, SciPy 1, Windows AMD64)")).toBeVisible();
});

test("a changed machine file is named, and can be checked again", async ({ page, program }) => {
  const mix = await program.withMix("Example"), runs = await load(program, mix, "scb", demo("SCB").slice(0, 2), [SCB, SCB]);
  expect(readdirSync(join(program.folder, "files"))).toContain(runs[1].file_sha256);
  writeFileSync(join(program.folder, "files", runs[1].file_sha256), "something else");
  const panel = await open(page, mix);
  await expect(panel.getByRole("alert")).toContainText("Of 2 saved results, 1 could not be checked.");
  await expect(panel.getByText(`The stored copy of ${runs[1].file_name} has been changed or damaged, so it was not used.`)).toBeVisible();
  await load(program, await program.ask("/mixes", "POST", { name: "Another" }), "scb", demo("SCB").slice(1, 2), [SCB]);           // loading the same file again puts a good copy back
  await panel.getByRole("button", { name: "Check again" }).click();
  await expect(panel.getByRole("status")).toContainText("All 2 saved results are the same, to the last digit.");
});

test("a mix without results, and changed calculation files", async ({ page, program }) => {
  const mix = await program.withMix("Example"), panel = await open(page, mix);
  await expect(panel.getByRole("status")).toContainText("This mix has no test results to check yet.");
  const found = await program.ask(`/mixes/${mix.id}/recheck`);
  await page.route(/\/recheck$/, route => route.fulfill({ json: { ...found, changed_calculations: ["raatpack4/engine/run.py"] } }));
  await panel.getByRole("button", { name: "Check again" }).click();
  await expect(panel.getByRole("alert")).toContainText("The calculation files of this program are not the approved ones, so the answer below proves nothing.");
  await expect(panel.getByRole("alert")).toContainText("raatpack4/engine/run.py");
});
