import { expect, test } from "./program";

test("it says so when the program stops answering", async ({ page }) => {
  await page.route("**/api/**", route => route.abort());
  await page.goto("/");
  await expect(page).toHaveTitle("RAAT-Pack 4");
  await expect(page.getByRole("alert")).toContainText("RAAT-Pack is not responding");
  await page.unroute("**/api/**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
