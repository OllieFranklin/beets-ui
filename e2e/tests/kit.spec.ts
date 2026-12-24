import { expect, test } from "@playwright/test";

// Any visual change to the kit fails here until its new screenshots are
// accepted: `just update-screenshots`, then review the images in the PR.
test("the kit page looks as accepted", async ({ page }) => {
  await page.goto("/kit");
  await expect(page.getByRole("heading", { level: 1, name: "Kit" })).toBeVisible();

  await expect(page).toHaveScreenshot("kit.png", { fullPage: true });
});

test("the kit's confirm dialog looks as accepted", async ({ page }) => {
  await page.goto("/kit");
  await page.getByRole("button", { name: "Open the confirm dialog" }).click();
  const dialog = page.getByRole("alertdialog", { name: "Delete the sample?" });
  await expect(dialog).toBeVisible();
  // It starts on Cancel, the safe answer.
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();

  await expect(page).toHaveScreenshot("kit-confirm-dialog.png");
});
