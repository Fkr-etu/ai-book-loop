import { test, expect } from "@playwright/test";
import { refuseCookieBanner } from "./cookieConsent";

const email = `e2e-${Date.now()}@bookloop-e2e.com`;
const password = "BookLoop-E2E-123!";
const bookTitle = `Le livre E2E ${Date.now()}`;

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API === "true";

test.describe("Book Loop — real API author journey", () => {
  test.skip(!realApiEnabled, "Requires NEXT_PUBLIC_USE_REAL_API=true");

  test("registers, configures, approves the outline, writes a reviewed chapter and evolves Canon through review", async ({ page }) => {
    page.on("response", async (response) => {
      if (response.url().endsWith("/api/auth/register")) console.log(`[real-api] register ${response.status()} ${await response.text()}`);
    });

    await page.goto("/register");
    await refuseCookieBanner(page);

    await page.getByLabel("Nom ou pseudonyme").fill("E2E Author");
    await page.getByLabel("Adresse e-mail").fill(email);
    await page.getByLabel("Mot de passe", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page).toHaveURL(/\/setup$/);

    await page.getByLabel("Comment appelez-vous votre projet ?").fill(bookTitle);
    await page.getByRole("button", { name: "Fantasy" }).click();
    await page.getByLabel("De quoi parle votre histoire ?").fill("Une jeune archiviste découvre que ses souvenirs ont été volontairement modifiés.");
    await page.getByTestId("next-step-btn").click();

    await expect(page.getByRole("heading", { name: "Qu’avez-vous envie de raconter ?" })).toBeVisible();
    await page.getByLabel("Qu'aimeriez-vous faire ressentir, raconter ou explorer ?").fill("Explorer la confiance et le choix de l'auteur face aux propositions de l'IA.");
    await page.getByRole("button", { name: "Créer du suspense" }).click();
    await page.getByRole("radio", { name: /Tendu/ }).click();
    await page.getByPlaceholder("Ajouter une contrainte").fill("Les décisions de l'auteur restent canoniques");
    await page.getByRole("button", { name: "Ajouter une contrainte" }).click();
    await page.getByTestId("next-step-btn").click();

    await expect(page.getByRole("heading", { name: "Quels éléments importants connaissez-vous déjà ?" })).toBeVisible();
    await page.getByRole("button", { name: "Personnage" }).click();
    await page.getByPlaceholder("Nom du personnage").fill("Maya");
    await page.getByPlaceholder("Ce que vous savez déjà de cet élément…").fill("Archiviste, protagoniste de l'histoire.");
    await page.getByRole("button", { name: "Ajouter cet élément" }).click();
    await page.getByRole("button", { name: "Voir la synthèse" }).click();

    await expect(page.getByRole("heading", { name: "Voici ce que nous avons compris" })).toBeVisible();
    await expect(page.getByText(bookTitle, { exact: true })).toBeVisible();
    await expect(page.getByText("Maya", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: /C’est bien ça — commencer l’atelier/ }).click();

    await expect(page).toHaveURL(/\/studio\?bookId=/);
    const bookId = new URL(page.url()).searchParams.get("bookId");
    expect(bookId).toBeTruthy();

    await page.goto(`/studio/outline?bookId=${bookId}`);
    await expect(page.getByRole("heading", { name: "Votre plan", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Proposer un plan" }).click();
    await expect(page.locator("pre")).toContainText("Chapitre 1", { timeout: 20_000 });
    await expect(page.getByTestId("approve-outline-btn")).toBeEnabled();
    const proposedOutline = await page.locator("pre").innerText();
    const firstChapterTitle = proposedOutline.match(/^## Chapitre 1: (.+)$/m)?.[1]?.trim();
    expect(firstChapterTitle).toBeTruthy();
    await page.getByTestId("approve-outline-btn").click();
    await expect(page.getByText("Plan retenu").first()).toBeVisible();

    await page.getByTestId("add-chapter-btn").click();
    await page.getByLabel("Titre", { exact: true }).fill(firstChapterTitle!);
    await page.getByLabel("Fil conducteur").fill("Poser le conflit initial.");
    const createChapterResponsePromise = page.waitForResponse((response) => response.url().includes("/api/books/") && response.url().endsWith("/chapters") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Créer le chapitre" }).click();
    const createChapterResponse = await createChapterResponsePromise;
    expect(createChapterResponse.ok()).toBeTruthy();
    const createdBook = (await createChapterResponse.json()) as { chapters?: Array<{ number: number; title: string }> };
    expect(createdBook.chapters?.at(-1)).toMatchObject({ number: 1, title: firstChapterTitle });
    const bookApiBase = createChapterResponse.url().replace(/\/chapters$/, "");

    await page.goto(`/studio/chapters?bookId=${bookId}`);
    await expect(page.getByRole("heading", { name: "Écrire, relire, décider" })).toBeVisible();
    await page.getByRole("button", { name: "Générer une version" }).click();
    await expect(page.getByRole("textbox", { name: "Contenu du chapitre" })).not.toHaveValue("", { timeout: 30_000 });
    await expect(page.getByText("Canon approuvé").first()).toBeVisible({ timeout: 30_000 });
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Contenu du chapitre" })).not.toHaveValue("");

    await page.goto(`/studio/canon?bookId=${bookId}`);
    await expect(page.getByRole("heading", { name: "Continuité du livre" })).toBeVisible();
    await page.getByPlaceholder("Nom de la source").fill("Source E2E");
    await page.getByPlaceholder("Contenu de la source à analyser…").fill("Maya vit à Aix-en-Provence. Elle garde un secret pour l'auteur.");
    await page.getByRole("button", { name: "Analyser la source" }).click();
    const confirmAssertionButton = page.getByRole("button", { name: "Confirmer" });
    await expect(confirmAssertionButton).toBeVisible({ timeout: 20_000 });
    await confirmAssertionButton.click();
    await expect(page.getByText("Informations confirmées").locator("..")).toContainText("1");

    const factsResponse = await page.request.get(`${bookApiBase}/canonical-facts`);
    expect(factsResponse.ok()).toBeTruthy();
    const facts = (await factsResponse.json()) as { facts: Array<{ id: string; statement: string; version: number; active: boolean }> };
    expect(facts.facts).toHaveLength(1);
    const originalFact = facts.facts[0];
    expect(originalFact.active).toBe(true);
    expect(originalFact.version).toBe(1);

    await page.reload();
    await expect(page.getByText(originalFact.statement).first()).toBeVisible();
    await page.getByLabel("Nouvelle affirmation").fill(`${originalFact.statement} [corrigé]`);
    await page.getByLabel("Nouvel objet").fill("Aix-en-Provence");
    await page.getByLabel("Raison").fill("Correction validée par l'auteur.");
    await page.getByRole("button", { name: "Analyser l'impact" }).click();
    await expect(page.getByText("Analyse d'impact")).toBeVisible();
    const createProposalResponsePromise = page.waitForResponse((response) => response.url().endsWith("/canon-change-proposals") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Créer la proposition" }).click();
    const createProposalResponse = await createProposalResponsePromise;
    expect(createProposalResponse.ok()).toBeTruthy();
  });
});
