import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const apiBasePath = "/api";

const domains = [
  { key: "book", label: "Book", project_label: "Book", claim_label: "Narrative assertion", canon_meaning: "Approved narrative fact for this book", conflict_meaning: "Potential continuity contradiction", reviewer_label: "Author" },
  { key: "academic-thesis", label: "Academic thesis", project_label: "Thesis corpus", claim_label: "Academic claim", canon_meaning: "Claim approved for this thesis project, not scientific truth", conflict_meaning: "Potential incompatibility requiring academic review", reviewer_label: "Researcher" },
  { key: "technical-documentation", label: "Technical documentation", project_label: "Documentation corpus", claim_label: "Documentation assertion", canon_meaning: "Rule approved for this documentation corpus", conflict_meaning: "Potential stale or contradictory rule", reviewer_label: "Documentation owner" },
];

async function mockDomains(page: Page) {
  await page.route(`${apiBasePath}/domains`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ domains }) });
  });
}

test.describe("Book Loop — setup copy by domain", () => {
  test("adapts every wizard step to the academic-thesis domain", async ({ page }) => {
    await mockDomains(page);
    await page.goto("/setup");
    await refuseCookieBanner(page);

    await page.getByRole("radio", { name: "Academic thesis" }).click();

    await expect(page.getByRole("heading", { name: "Parlez-nous de votre recherche" })).toBeVisible();
    await expect(page.getByLabel("Quelle est votre question de recherche ?")).toBeVisible();
    await expect(page.getByText("Quel est votre champ de recherche ?")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sciences", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Fantasy", exact: true })).toHaveCount(0);

    await page.getByLabel("Quelle est votre question de recherche ?").fill("Une question de recherche suffisante pour avancer.");
    await page.getByTestId("next-step-btn").click();

    await expect(page.getByRole("heading", { name: "Que voulez-vous démontrer ou explorer ?" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Comparer deux approches" })).toBeVisible();
    await expect(page.getByText("À quels lecteurs pensez-vous ?")).toHaveCount(0);
    await expect(page.getByText("Quelle tonalité imaginez-vous ?")).toHaveCount(0);

    await page.getByTestId("next-step-btn").click();

    await expect(page.getByRole("heading", { name: "Quels éléments de recherche connaissez-vous déjà ?" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Méthode" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Personnage" })).toHaveCount(0);

    await page.getByRole("button", { name: "Voir la synthèse" }).click();

    await expect(page.getByText("Votre sujet")).toBeVisible();
    await expect(page.getByText("Éléments de recherche")).toBeVisible();
    await expect(page.getByRole("button", { name: /ouvrir mon espace/ })).toBeVisible();
  });

  test("adapts the first step to the technical-documentation domain", async ({ page }) => {
    await mockDomains(page);
    await page.goto("/setup");
    await refuseCookieBanner(page);

    await page.getByRole("radio", { name: "Technical documentation" }).click();

    await expect(page.getByRole("heading", { name: "Parlez-nous de votre documentation" })).toBeVisible();
    await expect(page.getByLabel("Que doit couvrir cette documentation ?")).toBeVisible();
    await expect(page.getByRole("button", { name: "API", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Roman", exact: true })).toHaveCount(0);
  });

  test("keeps the book copy unchanged by default", async ({ page }) => {
    await mockDomains(page);
    await page.goto("/setup");
    await refuseCookieBanner(page);

    await expect(page.getByRole("heading", { name: "Parlez-nous de votre histoire" })).toBeVisible();
    await expect(page.getByLabel("De quoi parle votre histoire ?")).toBeVisible();
    await expect(page.getByRole("button", { name: "Fantasy", exact: true })).toBeVisible();

    await page.getByLabel("De quoi parle votre histoire ?").fill("Une prémisse suffisante pour avancer.");
    await page.getByTestId("next-step-btn").click();

    await expect(page.getByRole("heading", { name: "Qu’avez-vous envie de raconter ?" })).toBeVisible();
    await expect(page.getByText("À quels lecteurs pensez-vous ?")).toBeVisible();
    await expect(page.getByText("Quelle tonalité imaginez-vous ?")).toBeVisible();
  });
});
