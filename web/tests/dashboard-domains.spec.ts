import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const apiBasePath = "/api";

const bookProject = {
  id: "book-e2e",
  owner_id: "e2e-user",
  title: "Roman E2E",
  theme: "Fantasy",
  author_idea: "Un récit de fantasy.",
  domain: "book",
  creative_brief: null,
  lore: "",
  constraints: ["Pas d'anachronismes"],
  grill_personality: "editor",
  outline: null,
  outline_approved: true,
  chapters: [
    { id: "ch-1", number: 1, title: "Départ", objective: "Obj", status: "approved", current_version: 1, reviewed_version: 1, summary: null, versions: [] },
    { id: "ch-2", number: 2, title: "Suite", objective: "Obj", status: "draft", current_version: 0, reviewed_version: null, summary: null, versions: [] },
  ],
};

const thesisProject = {
  ...bookProject,
  id: "thesis-e2e",
  title: "Thèse E2E",
  theme: "Research",
  author_idea: "Un corpus académique.",
  domain: "academic-thesis",
  constraints: [],
  outline_approved: false,
  chapters: [],
};

const domains = [
  { key: "book", label: "Book", project_label: "Book", claim_label: "Narrative assertion", canon_meaning: "Approved narrative fact for this book", conflict_meaning: "Potential continuity contradiction", reviewer_label: "Author" },
  { key: "academic-thesis", label: "Academic thesis", project_label: "Thesis corpus", claim_label: "Academic claim", canon_meaning: "Claim approved for this thesis project, not scientific truth", conflict_meaning: "Potential incompatibility requiring academic review", reviewer_label: "Researcher" },
];

const summaries = [
  { book_id: "book-e2e", source_documents: 0, assertions: 0, proposed_assertions: 0, canonical_facts: 0 },
  { book_id: "thesis-e2e", source_documents: 3, assertions: 5, proposed_assertions: 2, canonical_facts: 4 },
];

async function mockDashboard(page: Page, summaryList: unknown[] = summaries) {
  await page.route(`${apiBasePath}/auth/me`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ user: { id: "e2e-user", email: "e2e@example.com", name: "E2E", plan: "free" } }) });
  });
  await page.route(`${apiBasePath}/books`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([bookProject, thesisProject]) });
  });
  await page.route(`${apiBasePath}/domains`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ domains }) });
  });
  await page.route(`${apiBasePath}/knowledge-summaries`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ summaries: summaryList }) });
  });
}

test.describe("Book Loop — domain-aware dashboard", () => {
  test("adapts stats, cards and metrics to each project domain", async ({ page }) => {
    await mockDashboard(page);

    await page.goto("/dashboard");
    await refuseCookieBanner(page);

    await expect(page.getByRole("heading", { name: "Bibliothèque & Tableau de Bord" })).toBeVisible();
    await expect(page.getByText("Votre espace")).toBeVisible();
    await expect(page.getByText(/Retrouvez vos projets et reprenez votre travail/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Nouveau projet" })).toBeVisible();
    await expect(page.getByText("Vos projets (2)")).toBeVisible();

    await expect(page.getByText("Associés à votre compte").locator("..").getByText("2", { exact: true })).toBeVisible();
    await expect(page.getByText("Dans vos livres").locator("..").getByText("2", { exact: true })).toBeVisible();
    await expect(page.getByText("Dans vos corpus").locator("..").getByText("5", { exact: true })).toBeVisible();

    const bookCard = page.locator("article", { hasText: "Roman E2E" });
    await expect(bookCard.getByText("2 chapitres")).toBeVisible();
    await expect(bookCard.getByText("1 validé")).toBeVisible();
    await expect(bookCard.getByText("1 contrainte")).toBeVisible();
    await expect(bookCard.getByText("PLAN VALIDÉ")).toBeVisible();
    await expect(bookCard.getByText(/document/)).toHaveCount(0);
    await expect(bookCard.getByRole("link", { name: "Ouvrir l'Atelier" })).toHaveAttribute("href", "/studio?bookId=book-e2e");

    const thesisCard = page.locator("article", { hasText: "Thèse E2E" });
    await expect(thesisCard.getByText("Academic thesis")).toBeVisible();
    await expect(thesisCard.getByText("3 documents")).toBeVisible();
    await expect(thesisCard.getByText("5 affirmations")).toBeVisible();
    await expect(thesisCard.getByText("2 à vérifier")).toBeVisible();
    await expect(thesisCard.getByText("4 au canon")).toBeVisible();
    await expect(thesisCard.getByText("PLAN VALIDÉ")).toHaveCount(0);
    await expect(thesisCard.getByText(/chapitre/)).toHaveCount(0);
    await expect(thesisCard.getByRole("link", { name: /espace recherche/ })).toHaveAttribute("href", "/thesis?bookId=thesis-e2e");
  });

  test("keeps knowledge cards readable when summaries are unavailable", async ({ page }) => {
    await mockDashboard(page, []);

    await page.goto("/dashboard");
    await refuseCookieBanner(page);

    const thesisCard = page.locator("article", { hasText: "Thèse E2E" });
    await expect(thesisCard.getByText("— au canon")).toBeVisible();
    await expect(thesisCard.getByText("— à vérifier")).toBeVisible();
    await expect(page.getByText("Votre bibliothèque n'est pas disponible")).toHaveCount(0);
  });
});
