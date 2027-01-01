import { test, expect } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";
import { completeMinimalSetup } from "./setupJourney";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";
const password = "BookLoop-Auth-123!";

test.describe("Book Loop — same-origin auth session", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  test("keeps the login session on /me and first book creation", async ({ page }) => {
    const email = `same-origin-login-e2e-${Date.now()}@bookloop-e2e.com`;

    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByLabel("Nom ou pseudonyme").fill("Same Origin E2E Author");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);

    const meAfterRegister = await page.request.get(new URL("/api/auth/me", page.url()).toString());
    expect(meAfterRegister.ok()).toBeTruthy();
    expect((await meAfterRegister.json()).user.email).toBe(email);

    await page.goto("/login");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Se connecter" }).click();
    await expect(page).toHaveURL(/\/studio$/);

    const meAfterLogin = await page.request.get(new URL("/api/auth/me", page.url()).toString());
    expect(meAfterLogin.ok()).toBeTruthy();
    expect((await meAfterLogin.json()).user.email).toBe(email);

    await page.goto("/setup");
    const createBookResponsePromise = page.waitForResponse(
      (response) => response.url().endsWith("/api/books") && response.request().method() === "POST",
    );
    await completeMinimalSetup(page, `Livre session ${Date.now()}`, "Vérifier que la session survive à la création du premier livre.");
    const createBookResponse = await createBookResponsePromise;
    expect(createBookResponse.ok(), `POST /api/books returned ${createBookResponse.status()}`).toBeTruthy();
  });
});
