import { test, expect, type Page } from "@playwright/test";

type Violation = Record<string, string | number>;

async function watchViolations(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const violations: Violation[] = [];
    Object.assign(window, { __cspViolations: violations });
    window.addEventListener("securitypolicyviolation", (event) => {
      violations.push({
        disposition: event.disposition,
        blockedURI: event.blockedURI,
        violatedDirective: event.violatedDirective,
        effectiveDirective: event.effectiveDirective,
        sourceFile: event.sourceFile,
        lineNumber: event.lineNumber,
      });
    });
  });
}

async function readViolations(page: Page): Promise<Violation[]> {
  return page.evaluate(() => (window as unknown as { __cspViolations: Violation[] }).__cspViolations);
}

function reportNonce(policy: string): string {
  const nonce = policy.match(/'nonce-([A-Za-z0-9+/_-]+={0,2})'/)?.[1];
  if (!nonce) throw new Error("Report-only CSP did not contain a valid nonce");
  return nonce;
}

function expectHtmlScriptNonces(html: string, nonce: string): void {
  const tags = html.match(/<script\b[^>]*>/g) ?? [];
  expect(tags.length).toBeGreaterThan(0);
  for (const tag of tags) expect(tag).toContain(`nonce="${nonce}"`);
}

test("home applies fresh matching nonces without CSP violations", async ({ page }) => {
  await watchViolations(page);
  await page.setExtraHTTPHeaders({ "Content-Security-Policy": "script-src 'none'", "x-nonce": "client-selected" });
  const response = await page.goto("/");
  if (!response) throw new Error("Home did not return a response");
  expect(response.status()).toBe(200);

  const enforced = response.headers()["content-security-policy"] ?? "";
  const reportOnly = response.headers()["content-security-policy-report-only"] ?? "";
  expect(enforced).toContain("script-src 'self' 'unsafe-inline'");
  expect(enforced).not.toContain("unsafe-eval");
  expect(reportOnly).toContain("'strict-dynamic'");
  expect(reportOnly).not.toContain("unsafe-eval");
  const nonce = reportNonce(reportOnly);
  expect(nonce).not.toBe("client-selected");

  const jsonLdNonce = await page.locator('script[type="application/ld+json"]').evaluate((script: HTMLScriptElement) => script.nonce);
  expect(jsonLdNonce).toBe(nonce);
  await expect(page.locator("meta[name=csp-nonce]")).toHaveAttribute("content", nonce);
  expectHtmlScriptNonces(await response.text(), nonce);
  expect(await readViolations(page)).toEqual([]);

  const reloaded = await page.reload();
  if (!reloaded) throw new Error("Home reload did not return a response");
  const secondPolicy = reloaded.headers()["content-security-policy-report-only"] ?? "";
  const secondNonce = reportNonce(secondPolicy);
  expectHtmlScriptNonces(await reloaded.text(), secondNonce);
  expect(secondNonce).not.toBe(nonce);
  const secondJsonLdNonce = await page.locator('script[type="application/ld+json"]').evaluate((script: HTMLScriptElement) => script.nonce);
  expect(secondJsonLdNonce).toBe(secondNonce);
  expect(await readViolations(page)).toEqual([]);
});

test("production enforced CSP omits unsafe-eval beyond the report-only home scope", async ({ page }) => {
  for (const path of ["/login", "/studio", "/guides"]) {
    const response = await page.request.get(path);
    expect(response.status()).toBe(200);
    const enforced = response.headers()["content-security-policy"] ?? "";
    expect(enforced).not.toContain("unsafe-eval");
    expect(response.headers()["content-security-policy-report-only"]).toBeUndefined();
  }
});

test("report-only policy detects an unnonced inline script while the temporary enforced exception allows it", async ({ page }) => {
  await watchViolations(page);
  const response = await page.goto("/");
  if (!response) throw new Error("Home did not return a response");
  const enforced = response.headers()["content-security-policy"] ?? "";
  const reportOnly = response.headers()["content-security-policy-report-only"] ?? "";

  await page.route("**/csp-probe", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "text/html",
      headers: {
        "Content-Security-Policy": enforced,
        "Content-Security-Policy-Report-Only": reportOnly,
      },
      body: "<html><body><script>window.__cspInlineProbe = 'executed'<\/script></body></html>",
    });
  });
  await page.goto("/csp-probe");

  await expect.poll(() => page.evaluate(() => (window as unknown as { __cspInlineProbe?: string }).__cspInlineProbe)).toBe("executed");
  await expect.poll(async () => (await readViolations(page)).some((violation) => violation.disposition === "report" && String(violation.violatedDirective).includes("script-src"))).toBeTruthy();
  const violations = await readViolations(page);
  expect(violations.some((violation) => violation.disposition === "enforce")).toBeFalsy();
});
