import { expect, test } from "./program";

test("enter a name once, create a mix, correct it and find it again", async ({ page, program }) => {
  await page.goto("/");
  await page.getByLabel("Your name").fill("Test Person");
  await page.getByRole("button", { name: "Start" }).click();
  await expect(page.getByText("No mixes yet")).toBeVisible();

  await page.getByRole("button", { name: "New mix" }).click();
  await page.getByRole("button", { name: "Create mix" }).click();
  await expect(page.getByRole("alert")).toHaveText("Give the mix a name.");
  await page.getByLabel("Mix name").fill("Example 9.5 mm");
  await page.getByLabel("Maximum specific gravity").fill("2,512");
  await page.getByRole("button", { name: "Create mix" }).click();
  await expect(page.getByRole("alert")).toContainText("should be a number such as 2.512");
  await page.getByLabel("Maximum specific gravity").fill("2.512");
  await page.getByRole("button", { name: "Create mix" }).click();

  await expect(page.getByRole("heading", { name: "Example 9.5 mm" })).toBeVisible();
  await expect(page.getByText("by Test Person")).toBeVisible();
  await page.getByRole("button", { name: "Edit details" }).click();
  await page.getByLabel("Project").fill("Demo project");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(page.getByText("Demo project")).toBeVisible();

  await program.stop();                                      // close RAAT-Pack and open it again
  await program.start();
  await page.goto(program.url);
  await expect(page.getByText("Saving as Test Person")).toBeVisible();
  await expect(page.getByRole("row", { name: /Example 9.5 mm Demo project/ })).toBeVisible();
  await page.getByRole("link", { name: "Example 9.5 mm" }).click();
  await expect(page.getByText("2.512")).toBeVisible();
});

test("the messages of before are in the side bar, where they cover no number", async ({ page, program }) => {
  const mix = await program.withMix("Example");
  await page.goto(`/#/mix/${mix.id}`);
  const messages = page.getByRole("complementary").getByRole("button", { name: /^Messages/ });
  await page.getByRole("button", { name: "Add a sample" }).first().click();
  await expect(messages).toHaveCount(0);                     // nothing was said yet
  await page.keyboard.press("Escape");
  await page.goto("/#/settings");
  await page.getByLabel("Light or dark").selectOption("light");
  await messages.click();
  await expect(page.getByRole("dialog")).toContainText("Settings saved");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByText("Version of RAAT-Pack")).toBeVisible();
});
