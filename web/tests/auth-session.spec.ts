import { test, expect } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";
const password = "BookLoop-Auth-123!";

test.describe("Book Loop — authentication journey", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  test("registers, restores the session, logs out, rejects bad credentials and logs back in", async ({ page }) => {
    const email = `auth-e2e-${Date.now()}@bookloop-e2e.com`;

    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByLabel("Nom ou pseudonyme").fill("Auth E2E Author");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);

    const meAfterRegister = await page.request.get("/api/auth/me");
    expect(meAfterRegister.ok()).toBeTruthy();
    expect((await meAfterRegister.json()).user.email).toBe(email);

    await page.goto("/account");
    await expect(page.getByRole("heading", { name: "Mon abonnement" })).toBeVisible();
    await expect(page.getByText(email)).toBeVisible();

    await page.getByRole("button", { name: "Se déconnecter" }).click();
    await page.waitForURL(/\/login$/);

    const meAfterLogout = await page.request.get("/api/auth/me");
    expect(meAfterLogout.status()).toBe(401);

    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill("Wrong-Password-123!");
    await page.getByRole("button", { name: "Se connecter", exact: true }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Adresse e-mail ou mot de passe incorrect." })).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);

    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Se connecter", exact: true }).click();
    await expect(page).toHaveURL(/\/studio$/);

    const meAfterLogin = await page.request.get("/api/auth/me");
    expect(meAfterLogin.ok()).toBeTruthy();
    expect((await meAfterLogin.json()).user.email).toBe(email);

    await page.reload();
    await expect(page).toHaveURL(/\/studio$/);
  });

  test("rejects a copied session cookie after logout", async ({ page, browser }) => {
    const email = `auth-replay-e2e-${Date.now()}@bookloop-e2e.com`;
    const register = await page.request.post("/api/auth/register", {
      data: { email, password, name: "Auth Replay E2E Author" },
    });
    expect(register.status()).toBe(201);

    const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === "session_token");
    if (!sessionCookie) throw new Error("Registration did not create a session cookie");

    const copiedContext = await browser.newContext({ baseURL: "http://localhost:3000" });
    try {
      await copiedContext.addCookies([
        {
          name: sessionCookie.name,
          value: sessionCookie.value,
          url: "http://localhost:3000",
          httpOnly: true,
          sameSite: "Lax",
        },
      ]);
      const copiedPage = await copiedContext.newPage();
      expect((await copiedPage.request.get("/api/auth/me")).status()).toBe(200);

      expect((await page.request.post("/api/auth/logout")).status()).toBe(200);
      expect((await page.request.get("/api/auth/me")).status()).toBe(401);
      expect((await copiedPage.request.get("/api/auth/me")).status()).toBe(401);
    } finally {
      await copiedContext.close();
    }
  });

  test("revokes every session after a password change", async ({ page, browser }) => {
    const email = `auth-password-change-e2e-${Date.now()}@bookloop-e2e.com`;
    const newPassword = "BookLoop-New-Auth-456!";
    const register = await page.request.post("/api/auth/register", {
      data: { email, password, name: "Auth Password Change E2E Author" },
    });
    expect(register.status()).toBe(201);

    const otherContext = await browser.newContext({ baseURL: "http://localhost:3000" });
    try {
      const otherPage = await otherContext.newPage();
      const otherLogin = await otherPage.request.post("/api/auth/login", {
        data: { email, password },
      });
      expect(otherLogin.status()).toBe(200);
      expect((await otherPage.request.get("/api/auth/me")).status()).toBe(200);

      const change = await page.request.post("/api/auth/change-password", {
        data: { current_password: password, new_password: newPassword },
      });
      expect(change.status()).toBe(200);
      expect((await page.request.get("/api/auth/me")).status()).toBe(401);
      expect((await otherPage.request.get("/api/auth/me")).status()).toBe(401);

      const oldLogin = await page.request.post("/api/auth/login", {
        data: { email, password },
      });
      expect(oldLogin.status()).toBe(401);
      const newLogin = await page.request.post("/api/auth/login", {
        data: { email, password: newPassword },
      });
      expect(newLogin.status()).toBe(200);
      expect((await page.request.get("/api/auth/me")).status()).toBe(200);
    } finally {
      await otherContext.close();
    }
  });

  test("rejects compromised passwords and accepts a long Unicode passphrase", async ({ page }) => {
    const unicodeEmail = `auth-unicode-e2e-${Date.now()}@bookloop-e2e.com`;
    const unicodePassword = "Lune-passe\u0301phrase-Ω-🙂-unique";
    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByLabel("Nom ou pseudonyme").fill("Unicode E2E Author");
    await page.getByLabel("Adresse e-mail").fill(`auth-compromised-e2e-${Date.now()}@bookloop-e2e.com`);
    await page.getByLabel("Mot de passe", { exact: true }).fill("Password123456!");
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "courant, répétitif ou compromis" })).toBeVisible();
    await expect(page).toHaveURL(/\/register$/);

    await page.getByLabel("Adresse e-mail").fill(unicodeEmail);
    await page.getByLabel("Mot de passe", { exact: true }).fill(unicodePassword);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);

    expect((await page.request.post("/api/auth/logout")).status()).toBe(200);
    await page.goto("/login");
    await page.getByLabel("Adresse e-mail").fill(unicodeEmail);
    await page.getByLabel("Mot de passe", { exact: true }).fill(unicodePassword);
    await page.getByRole("button", { name: "Se connecter", exact: true }).click();
    await expect(page).toHaveURL(/\/studio$/);
  });

  test("exposes working legal destinations from registration", async ({ page }) => {
    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByRole("link", { name: "Conditions d'utilisation" }).click();
    await expect(page).toHaveURL(/\/cgv$/);
    await expect(page.getByRole("heading", { name: "Conditions générales de vente" })).toBeVisible();

    await page.goto("/register");
    await page.getByRole("link", { name: "Politique de confidentialité" }).click();
    await expect(page).toHaveURL(/\/politique-confidentialite$/);
    await expect(page.getByRole("heading", { name: "Politique de confidentialité" })).toBeVisible();
  });
});
