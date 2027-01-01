import { expect, type Page } from "@playwright/test";

export async function completeMinimalSetup(page: Page, title: string, premise: string): Promise<void> {
  await page.getByLabel("Comment appelez-vous votre projet ?").fill(title);
  await page.getByLabel("De quoi parle votre histoire ?").fill(premise);
  await page.getByTestId("next-step-btn").click();
  await page.getByTestId("next-step-btn").click();
  await page.getByRole("button", { name: "Voir la synthèse" }).click();
  await page.getByRole("button", { name: /C’est bien ça — commencer l’atelier/ }).click();
  await expect(page).toHaveURL(/\/studio\?bookId=/);
}
