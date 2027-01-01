import { test, expect } from "@playwright/test";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";

test.describe("Book Loop — frontend API error states", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  for (const scenario of [
    { status: 401, message: "Votre session a expiré. Reconnectez-vous pour continuer.", action: "Se reconnecter", actionType: "link" as const },
    { status: 403, message: "Vous n’avez pas accès à ce livre.", action: "Réessayer", actionType: "button" as const },
    { status: 404, message: "Ce livre n’existe plus ou n’est plus disponible.", action: "Réessayer", actionType: "button" as const },
  ]) {
    test(`${scenario.status} shows a contextual Studio error`, async ({ page }) => {
      await page.route("/api/auth/me", async (route) => {
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ user: { id: "e2e-user", email: "e2e@example.com", name: "E2E", plan: "free" } }) });
      });
      await page.route("/api/books/**", async (route) => {
        await route.fulfill({
          status: scenario.status,
          contentType: "application/json",
          body: JSON.stringify({ detail: "backend detail should not leak into the contextual UI" }),
        });
      });

      await page.goto(`/studio?bookId=error-state-${scenario.status}`);

      const alert = page.getByRole("alert").filter({ hasText: scenario.message });
      await expect(alert).toBeVisible();
      if (scenario.actionType === "link") {
        await expect(alert.getByRole("link", { name: scenario.action })).toBeVisible();
      } else {
        await expect(alert.getByRole("button", { name: scenario.action })).toBeVisible();
      }
    });
  }
});
