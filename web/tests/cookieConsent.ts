import { expect, type Page } from "@playwright/test";

export async function refuseCookieBanner(page: Page): Promise<void> {
  const banner = page.getByRole("complementary", { name: "Préférences de cookies" });
  await expect(banner).toBeVisible();
  await banner.getByRole("button", { name: "Refuser" }).click();
  await expect(banner).toBeHidden();
}
