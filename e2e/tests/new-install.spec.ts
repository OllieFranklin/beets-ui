import { expect, test } from "@playwright/test";

// e2e-app-new-narrow and e2e-app-new-wide run the production image with new,
// empty config and music volumes: a new install, with no library. Each width
// has its own instance, because creating the library changes its state.
const newInstallURLs: Partial<Record<string, string>> = {
  narrow: process.env["E2E_NEW_INSTALL_NARROW_URL"],
  wide: process.env["E2E_NEW_INSTALL_WIDE_URL"],
};

function newInstallURL(project: string): string {
  const url = newInstallURLs[project];
  if (url === undefined || url === "") {
    throw new Error(`No new-install instance for the ${project} project: set its E2E URL`);
  }
  return url;
}

test("on a new install, the library page creates a library that is still there after a reload", async ({
  page,
}, testInfo) => {
  await page.goto(new URL("/", newInstallURL(testInfo.project.name)).href);

  await expect(page.getByText("No library was found in the config folder.")).toBeVisible();
  const create = page.getByRole("button", { name: "Create a library" });
  await create.click();

  await expect(page.getByText("The library is empty.")).toBeVisible();
  await expect(create).toBeHidden();
  await expect(page.getByRole("alert")).toBeHidden();

  await page.reload();
  await expect(page.getByText("The library is empty.")).toBeVisible();
  await expect(page.getByText("No library was found in the config folder.")).toBeHidden();
});
