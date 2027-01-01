import { test, expect } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";

test.describe("Book Loop — first chapter writing", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  test("makes the first chapter immediately writable and keeps the setup character", async ({ page }) => {
    const email = `writing-${Date.now()}@bookloop-e2e.com`;
    const password = "BookLoop-E2E-123!";
    await page.goto("/register");
    await refuseCookieBanner(page);
    await page.getByLabel("Nom ou pseudonyme").fill("Writing Author");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);
    await page.getByLabel("Comment appelez-vous votre projet ?").fill("Premier chapitre E2E");
    await page.getByLabel("De quoi parle votre histoire ?").fill("Une archiviste découvre un secret dans les souvenirs de sa ville.");
    await page.getByTestId("next-step-btn").click();
    await page.getByTestId("next-step-btn").click();
    await page.getByRole("button", { name: "Personnage" }).click();
    await page.getByPlaceholder("Nom du personnage").fill("Maya");
    await page.getByPlaceholder("Ce que vous savez déjà de cet élément…").fill("Archiviste et protagoniste.");
    await page.getByRole("button", { name: "Ajouter cet élément" }).click();
    await page.getByRole("button", { name: "Voir la synthèse" }).click();
    await page.getByRole("button", { name: /C’est bien ça — commencer l’atelier/ }).click();
    await expect(page).toHaveURL(/\/studio\?bookId=/);

    const bookId = new URL(page.url()).searchParams.get("bookId");
    expect(bookId).toBeTruthy();
    await page.goto(`/studio/outline?bookId=${bookId}`);
    await page.getByRole("button", { name: "Proposer un plan" }).click();
    await expect(page.locator("pre")).toContainText("Chapitre 1", { timeout: 20_000 });
    await page.getByTestId("approve-outline-btn").click();
    await expect(page.getByText("Plan retenu").first()).toBeVisible();
    await page.getByTestId("add-chapter-btn").click();
    await page.getByLabel("Titre", { exact: true }).fill("Premier chapitre");
    await page.getByLabel("Fil conducteur").fill("Poser le conflit initial.");
    const createChapterResponsePromise = page.waitForResponse(
      (response) => response.url().includes("/api/books/") && response.url().endsWith("/chapters") && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Créer le chapitre" }).click();
    const createChapterResponse = await createChapterResponsePromise;
    expect(createChapterResponse.ok(), `POST /chapters returned ${createChapterResponse.status()}`).toBeTruthy();

    await page.goto(`/studio/chapters?bookId=${bookId}`);
    await expect(page.getByRole("button", { name: /Version 1/ })).toBeVisible({ timeout: 10_000 });
    const editor = page.getByRole("textbox", { name: "Contenu du chapitre" });
    const draft = "Maya ouvre le registre et comprend que quelqu'un a réécrit son passé.";
    await editor.fill(draft);
    const saveResponsePromise = page.waitForResponse(
      (response) => response.url().includes("/api/books/") && response.url().endsWith("/versions") && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Enregistrer" }).click();
    const saveResponse = await saveResponsePromise;
    expect(saveResponse.ok(), `POST /versions returned ${saveResponse.status()}`).toBeTruthy();
    expect(saveResponse.request().postDataJSON()).toEqual({ draft });
    await expect(page.getByRole("button", { name: /Version 2/ })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Contenu du chapitre" })).toHaveValue(draft);

    await page.goto(`/studio/characters?bookId=${encodeURIComponent(bookId!)}`);
    await expect(page.getByText("Maya", { exact: true })).toBeVisible();
  });
});
