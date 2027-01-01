import { test, expect } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";
import { completeMinimalSetup } from "./setupJourney";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";
const password = "BookLoop-Auth-123!";

test.describe("Book Loop — signup to first book", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  test("keeps the signup session when creating the first book", async ({ page }) => {
    const email = `signup-book-e2e-${Date.now()}@bookloop-e2e.com`;

    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByLabel("Nom ou pseudonyme").fill("Signup E2E Author");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);

    const meAfterRegister = await page.request.get("/api/auth/me");
    expect(meAfterRegister.ok()).toBeTruthy();
    expect((await meAfterRegister.json()).user.email).toBe(email);

    const createBookResponsePromise = page.waitForResponse(
      (response) => new URL(response.url()).pathname === "/api/books" && response.request().method() === "POST",
    );
    await completeMinimalSetup(page, `Livre inscription ${Date.now()}`, "Vérifier que la session d'inscription survive à la création du premier livre.");
    const createBookResponse = await createBookResponsePromise;
    expect(createBookResponse.ok(), `POST /api/books returned ${createBookResponse.status()}`).toBeTruthy();
  });
});
