# Content Security Policy

## Current enforcement

`web/src/lib/csp.ts` owns the CSP directives shared by `web/next.config.ts` and `web/src/proxy.ts`.

- Production responses do not allow `unsafe-eval`. Development alone retains it for React's server-error stack reconstruction and debugging.
- The enforced production policy temporarily retains `unsafe-inline` for Next.js bootstrap scripts outside the initial nonce scope. This is an explicit migration exception, not a claim that strict inline-script enforcement is complete.
- Existing restrictions for objects, framing, forms, images, fonts, connections and styles remain unchanged.

## Nonce report-only rollout

The first strict script policy is report-only on `/`:

1. `web/src/proxy.ts` removes any client-supplied enforced CSP header, replaces any client `x-nonce`, generates a fresh `crypto.randomUUID()` nonce for each home request and sets `x-nonce` plus `Content-Security-Policy-Report-Only` on the request and response.
2. The report-only `script-src` uses the nonce and `strict-dynamic`, with the existing Google Tag Manager origin for compatibility. Production does not include `unsafe-eval`.
3. The home reads `x-nonce` through `headers()`, so only `/` becomes dynamic in this stage. Other routes remain statically rendered.
4. Next.js applies the nonce to framework scripts found in the server HTML. The home JSON-LD script receives the same nonce explicitly.
5. A `csp-nonce` meta tag lets `AnalyticsBootstrap` assign the nonce to a GA4 script created after consent. GA4 still requires both consent and a configured measurement ID.

`strict-dynamic` intentionally allows trusted runtime chunks inserted by an already trusted Next.js script without giving every chunk its own nonce. Tests therefore assert nonces in the server HTML rather than requiring every runtime-created chunk to have one.

## Verification

`web/tests/csp.spec.ts` runs in both E2E modes and covers:

- no `unsafe-eval` in production enforced headers on `/`, `/login`, `/studio` and `/guides`;
- a fresh nonce across reloads, matching server HTML scripts, JSON-LD and the GA4 meta tag;
- zero enforced or report-only violations during the normal home journey;
- a network-served inline script without a nonce, proving that report-only records a violation while the temporary enforced `unsafe-inline` exception still allows execution.

Run a production build and then `npx playwright test tests/csp.spec.ts` from `web/`.

## Expansion and rollback

- Expand the proxy matcher one route family at a time only after report-only violations are understood and eliminated. Reading request headers makes a route dynamic, so caching and rendering cost must be reviewed before expanding to public pages.
- Move each proven route from report-only to enforced nonce policy before removing its `unsafe-inline` exception. Do not perform a global flag-day cutover.
- To roll back this report-only stage, disable the proxy policy while retaining the enforced production ban on `unsafe-eval`. Do not restore `unsafe-eval` as a rollback mechanism. The home can return to static rendering only after its nonce requirement is removed.
