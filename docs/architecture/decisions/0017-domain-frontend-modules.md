# ADR 0017 — Domain-dedicated frontend modules inside the shared app

- Status: Accepted
- Date: 2027-01-02
- Extends: [ADR 0015](./0015-domain-persistence-and-api.md), [ADR 0016](./0016-domain-aware-extraction.md)

## Context

ADR 0015 made domains selectable and ADR 0016 made extraction domain-aware, but the only workspace remained the book-centric Studio. Two options were debated: adapt the Studio vocabulary per domain, or build dedicated frontends per domain. Dedicated apps were rejected for now: they multiply deployments, auth/billing integrations and E2E surfaces before any Phase 3A evidence of repeated use or willingness to pay, and they fragment validation of the shared Canon core. Simply relabeling the book Studio was also insufficient: academic and documentation workflows are not chapter workflows.

The chosen middle path is a domain-dedicated module inside the same Next.js app, demonstrated by the thesis workspace at `/thesis`.

## Decision

1. Each non-book domain may get its own route tree (for example `web/src/app/thesis/`) with its own components, its own E2E spec file and its own vocabulary sourced from the domain profile exposed by `GET /api/domains`.
2. Isolation rules for such modules:
   - no imports from book workspace pages, book components or `useProjectStore`;
   - data fetching goes through `realApiClient` directly, not the book-centric store;
   - an explicit domain guard rejects projects whose `BookState.domain` does not match the module, without loading their knowledge;
   - transverse components only (`AuthGuard`, `Navbar`, API client, types) may be shared.
3. The dashboard routes each project to its module based on `book.domain`; `robots.ts` disallows the new private routes.
4. UI duplication with book panels is accepted deliberately as the price of isolation. If several modules repeat the same panel, extract a shared transverse component at that point rather than coupling modules to book pages.
5. Each module gets a dedicated Playwright spec (for example `web/tests/thesis-workspace.spec.ts`) using mocked API routes so it runs deterministically in both E2E jobs, plus an npm script for targeted local runs (`npm run test:e2e:thesis`).

## Scope boundary

This ADR does not validate any non-book domain commercially. Phase 3A gates remain authoritative: if a domain demonstrates repeated use, trust and willingness to pay, a dedicated deployment may be justified by a new ADR. This ADR also does not change CI gating; test selection strategy is documented in `docs/development/testing.md`.

## Consequences

### Positive

- Domain workflows can diverge (corpus → claims → review) without touching book pages, limiting unintentional side effects.
- Validation evidence for Phase 3A can be gathered at near-zero infrastructure cost.
- Module isolation is enforced by reviewable rules and a domain guard, not by conventions alone.

### Negative / trade-offs

- Some presentational logic is duplicated between modules until a shared transverse component is warranted.
- More route trees means more E2E specs; the test selection strategy must keep the full-suite merge gate affordable.
- The dashboard still displays book-centric metrics for every project; per-domain dashboard cards remain future work.

## Validation

`web/tests/thesis-workspace.spec.ts` covers profile vocabulary rendering, claim review with rationale, the domain guard (no knowledge loaded for other domains), consistency analysis with evidence-backed issues and corpus ingestion. The full zero-cost E2E suite passes with the module included.

## Amendment (2027-01-02)

The dashboard limitation listed in the trade-offs is addressed: project cards and metrics now adapt to each domain (book chapters versus corpus documents/claims/Canon counters), backed by the owner-scoped `GET /api/knowledge-summaries` endpoint and `GetKnowledgeSummaries`.

## Amendment (2027-01-02, follow-up)

The dashboard header and empty state are domain-neutral ("Votre espace", "Nouveau projet"), and project creation redirects to the domain's workspace through the shared `web/src/lib/workspace.ts` helper (`workspaceHref` / `workspaceLabel`), used by both the dashboard and the setup wizard.

## Amendment (2027-01-02, wizard copy)

The setup wizard's internal copy is now driven by `web/src/app/setup/domainCopy.ts`: the book wording is unchanged (regression-anchored by E2E), while `academic-thesis` and `technical-documentation` get their own vocabulary (research question, field pills, corpus element types, adapted calls to action) and hide the narrative-only audience/tone steps. Unknown domains fall back to the book copy.
