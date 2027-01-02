import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const apiBasePath = "/api";

const domains = [
  { key: "book", label: "Book", project_label: "Book", claim_label: "Narrative assertion", canon_meaning: "Approved narrative fact for this book", conflict_meaning: "Potential continuity contradiction", reviewer_label: "Author" },
  { key: "academic-thesis", label: "Academic thesis", project_label: "Thesis corpus", claim_label: "Academic claim", canon_meaning: "Claim approved for this thesis project, not scientific truth", conflict_meaning: "Potential incompatibility requiring academic review", reviewer_label: "Researcher" },
];

function createdBook(id: string, domain: string) {
  return {
    id,
    owner_id: "e2e-user",
    title: "Projet créé E2E",
    theme: "Fantasy",
    author_idea: "Idée de départ",
    domain,
    creative_brief: null,
    lore: "",
    constraints: [],
    grill_personality: "challenger",
    outline: null,
    outline_approved: false,
    chapters: [],
  };
}

async function mockSetup(page: Page, created: { id: string }, captured: { body?: unknown }) {
  await page.route(`${apiBasePath}/auth/me`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ user: { id: "e2e-user", email: "e2e@example.com", name: "E2E", plan: "free" } }) });
  });
  await page.route(`${apiBasePath}/domains`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ domains }) });
  });
  await page.route(`${apiBasePath}/books`, async (route) => {
    if (route.request().method() === "POST") {
      captured.body = route.request().postDataJSON() as unknown;
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(created) });
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([]) });
  });
  await page.route(`${apiBasePath}/books/${created.id}`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(created) });
  });
  for (const suffix of ["assertions", "canonical-facts", "consistency/issues"]) {
    await page.route(`${apiBasePath}/books/${created.id}/${suffix}`, async (route) => {
      const key = suffix === "assertions" ? "assertions" : suffix === "canonical-facts" ? "facts" : "issues";
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ [key]: [] }) });
    });
  }
}

async function completeWizard(page: Page, options: { premiseLabel: string; finalCta: RegExp }) {
  await page.getByLabel("Comment appelez-vous votre projet ?").fill("Projet créé E2E");
  await page.getByLabel(options.premiseLabel).fill("Une prémisse suffisante pour avancer dans le parcours.");
  await page.getByTestId("next-step-btn").click();
  await page.getByTestId("next-step-btn").click();
  await page.getByRole("button", { name: "Voir la synthèse" }).click();
  await page.getByRole("button", { name: options.finalCta }).click();
}

test.describe("Book Loop — domain-aware project creation", () => {
  test("redirects a new academic-thesis project to the thesis workspace", async ({ page }) => {
    const captured: { body?: unknown } = {};
    await mockSetup(page, createdBook("thesis-created-e2e", "academic-thesis"), captured);

    await page.goto("/setup");
    await refuseCookieBanner(page);

    await page.getByRole("radio", { name: "Academic thesis" }).click();
    await completeWizard(page, { premiseLabel: "Quelle est votre question de recherche ?", finalCta: /ouvrir mon espace/ });

    await expect(page).toHaveURL(/\/thesis\?bookId=thesis-created-e2e/);
    await expect(page.getByRole("heading", { name: "Projet créé E2E" })).toBeVisible();
    const body = captured.body as { domain?: string } | undefined;
    expect(body?.domain).toBe("academic-thesis");
  });

  test("keeps the book workspace redirect for default projects", async ({ page }) => {
    const captured: { body?: unknown } = {};
    await mockSetup(page, createdBook("book-created-e2e", "book"), captured);

    await page.goto("/setup");
    await refuseCookieBanner(page);

    await completeWizard(page, { premiseLabel: "De quoi parle votre histoire ?", finalCta: /commencer l’atelier/ });

    await expect(page).toHaveURL(/\/studio\?bookId=book-created-e2e/);
    const body = captured.body as { domain?: string } | undefined;
    expect(body?.domain).toBe("book");
  });
});
