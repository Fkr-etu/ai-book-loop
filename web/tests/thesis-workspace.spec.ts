import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const apiBasePath = "/api";
const bookId = "thesis-e2e";

const thesisBook = {
  id: bookId,
  owner_id: "e2e-user",
  title: "Thèse E2E",
  theme: "Research",
  author_idea: "Étudier la cohérence des corpus académiques.",
  domain: "academic-thesis",
  creative_brief: null,
  lore: "",
  constraints: [],
  grill_personality: "editor",
  outline: null,
  outline_approved: false,
  chapters: [],
};

const domains = [
  { key: "book", label: "Book", project_label: "Book", claim_label: "Narrative assertion", canon_meaning: "Approved narrative fact for this book", conflict_meaning: "Potential continuity contradiction", reviewer_label: "Author" },
  { key: "academic-thesis", label: "Academic thesis", project_label: "Thesis corpus", claim_label: "Academic claim", canon_meaning: "Claim approved for this thesis project, not scientific truth", conflict_meaning: "Potential incompatibility requiring academic review", reviewer_label: "Researcher" },
  { key: "technical-documentation", label: "Technical documentation", project_label: "Documentation corpus", claim_label: "Documentation assertion", canon_meaning: "Rule approved for this documentation corpus", conflict_meaning: "Potential stale or contradictory rule", reviewer_label: "Documentation owner" },
];

const proposedClaim = {
  id: "claim-1",
  source_document_id: "source-1",
  chunk_id: "chunk-1",
  statement: "The study reports a significant effect.",
  subject: "study-1",
  predicate: "has_outcome",
  object: "significant effect",
  confidence: 0.95,
  status: "proposed",
  evidence_id: "evidence-1",
};

const acceptedClaim = {
  ...proposedClaim,
  id: "claim-2",
  statement: "The trial includes 120 participants.",
  predicate: "has_population",
  object: "120 participants",
  status: "accepted",
};

const canonicalFact = {
  id: "fact-1",
  book_id: bookId,
  assertion_id: "claim-2",
  statement: "The trial includes 120 participants.",
  subject: "study-1",
  predicate: "has_population",
  object: "120 participants",
  decision_id: "decision-1",
  version: 1,
  active: true,
  previous_fact_id: null,
};

const queuedJob = {
  job_id: "job-thesis-e2e",
  book_id: bookId,
  analysis_type: "consistency",
  status: "queued",
  progress: 0,
  current_step: null,
  attempt: 0,
  created_at: "2027-01-02T10:00:00Z",
  started_at: null,
  completed_at: null,
  failed_at: null,
  error_code: null,
  error_message: null,
  result: null,
};

function mockSession(page: Page) {
  return page.route(`${apiBasePath}/auth/me`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ user: { id: "e2e-user", email: "e2e@example.com", name: "E2E", plan: "free" } }) });
  });
}

function mockDomains(page: Page) {
  return page.route(`${apiBasePath}/domains`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ domains }) });
  });
}

function mockBook(page: Page, book: unknown) {
  return page.route(`${apiBasePath}/books/${bookId}`, async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(book) });
  });
}

test.describe("Book Loop — thesis workspace", () => {
  test("renders the domain profile vocabulary, claims and approved canon", async ({ page }) => {
    await mockSession(page);
    await mockDomains(page);
    await mockBook(page, thesisBook);
    await page.route(`${apiBasePath}/books/${bookId}/assertions`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ assertions: [proposedClaim, acceptedClaim] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/canonical-facts`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ facts: [canonicalFact] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/issues`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ issues: [] }) });
    });

    await page.goto(`/thesis?bookId=${bookId}`);
    await refuseCookieBanner(page);

    await expect(page.getByRole("heading", { name: "Thèse E2E" })).toBeVisible();
    await expect(page.getByText("Thesis corpus")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Academic claims" })).toBeVisible();
    await expect(page.getByText("Claim approved for this thesis project, not scientific truth").first()).toBeVisible();
    await expect(page.getByText("The study reports a significant effect.")).toBeVisible();
    await expect(page.getByText("The trial includes 120 participants.").first()).toBeVisible();
    await expect(page.getByText(/au nom du Researcher/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Canon approuvé" })).toBeVisible();
    await expect(page.getByText("Potential incompatibility requiring academic review")).toBeVisible();
  });

  test("reviews a proposed claim and refreshes its status", async ({ page }) => {
    const claims = [proposedClaim, acceptedClaim];
    const captured: { body?: unknown } = {};

    await mockSession(page);
    await mockDomains(page);
    await mockBook(page, thesisBook);
    await page.route(`${apiBasePath}/books/${bookId}/assertions`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ assertions: claims }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/canonical-facts`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ facts: [canonicalFact] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/issues`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ issues: [] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/assertions/claim-1/review`, async (route) => {
      captured.body = route.request().postDataJSON() as unknown;
      claims[0] = { ...claims[0], status: "accepted" };
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({}) });
    });

    await page.goto(`/thesis?bookId=${bookId}`);
    await refuseCookieBanner(page);

    await expect(page.getByRole("heading", { name: "Academic claims" })).toBeVisible();
    await page.getByLabel("Justification de la revue").fill("Méthode solide, résultat reproductible.");
    await page.getByRole("button", { name: "Accepter" }).click();

    const reviewedClaim = page.locator("li", { hasText: "The study reports a significant effect." });
    await expect(reviewedClaim.getByText("Acceptée")).toBeVisible();
    const body = captured.body as { decision?: string; rationale?: string } | undefined;
    expect(body?.decision).toBe("accept");
    expect(body?.rationale).toBe("Méthode solide, résultat reproductible.");
  });

  test("rejects projects from another domain without loading their knowledge", async ({ page }) => {
    let assertionsCalled = false;

    await mockSession(page);
    await mockDomains(page);
    await mockBook(page, { ...thesisBook, domain: "book" });
    await page.route(`${apiBasePath}/books/${bookId}/assertions`, async (route) => {
      assertionsCalled = true;
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ assertions: [proposedClaim] }) });
    });

    await page.goto(`/thesis?bookId=${bookId}`);
    await refuseCookieBanner(page);

    await expect(page.getByRole("heading", { name: "Ce projet n'appartient pas à l'espace recherche" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Ouvrir l'Atelier" })).toBeVisible();
    expect(assertionsCalled).toBe(false);
  });

  test("runs a consistency analysis and renders evidence-backed issues", async ({ page }) => {
    const succeededJob = {
      ...queuedJob,
      status: "succeeded",
      progress: 100,
      completed_at: "2027-01-02T10:00:05Z",
      result: {
        issues: [{
          id: "issue-1",
          category: "consistency",
          severity: "warning",
          status: "open",
          message: "Two claims describe incompatible outcomes.",
          left_assertion_id: "claim-1",
          right_assertion_id: "claim-3",
          left_statement: "The study reports a significant effect.",
          right_statement: "The study reports no significant effect.",
          left_evidence: "Source A",
          right_evidence: "Source B",
          confidence: 0.92,
          rule_id: "ASSERTION_SUBJECT_PREDICATE_CONFLICT",
          metadata: {},
          resolution_assertion_id: null,
        }],
      },
    };

    await mockSession(page);
    await mockDomains(page);
    await mockBook(page, thesisBook);
    await page.route(`${apiBasePath}/books/${bookId}/assertions`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ assertions: [proposedClaim, acceptedClaim] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/canonical-facts`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ facts: [] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/issues`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ issues: [] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/analyze`, async (route) => {
      expect(route.request().method()).toBe("POST");
      await route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify(queuedJob) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/analyses/job-thesis-e2e`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(succeededJob) });
    });

    await page.goto(`/thesis?bookId=${bookId}`);
    await refuseCookieBanner(page);

    await page.getByRole("button", { name: "Analyser la cohérence" }).click();

    await expect(page.getByText("Two claims describe incompatible outcomes.")).toBeVisible({ timeout: 5_000 });
    await expect(page.getByText("The study reports no significant effect.")).toBeVisible();
  });

  test("ingests a corpus document and reloads the extracted claims", async ({ page }) => {
    const claims = [acceptedClaim];
    const ingestionJob = { ...queuedJob, job_id: "job-ingest-e2e", analysis_type: "ingestion" };
    const succeededIngestion = { ...ingestionJob, status: "succeeded", progress: 100, completed_at: "2027-01-02T10:00:05Z" };

    await mockSession(page);
    await mockDomains(page);
    await mockBook(page, thesisBook);
    await page.route(`${apiBasePath}/books/${bookId}/assertions`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ assertions: claims }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/canonical-facts`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ facts: [] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/consistency/issues`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ issues: [] }) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/documents/ingest`, async (route) => {
      expect(route.request().method()).toBe("POST");
      claims.push(proposedClaim);
      await route.fulfill({ status: 202, contentType: "application/json", body: JSON.stringify(ingestionJob) });
    });
    await page.route(`${apiBasePath}/books/${bookId}/documents/ingest/job-ingest-e2e`, async (route) => {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(succeededIngestion) });
    });

    await page.goto(`/thesis?bookId=${bookId}`);
    await refuseCookieBanner(page);

    await page.getByLabel("Nom du document").fill("article-1.md");
    await page.getByLabel("Contenu du document").fill("The study reports a significant effect.");
    await page.getByRole("button", { name: "Ajouter au corpus" }).click();

    await expect(page.getByText("The study reports a significant effect.")).toBeVisible({ timeout: 5_000 });
  });
});
