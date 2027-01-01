import { test, expect } from "@playwright/test";
import { RealApiClient } from "../src/services/realApiClient";

test("checkout retries keep their key until success", async () => {
  const originalFetch = globalThis.fetch;
  const keys: string[] = [];
  let failNextRequest = true;
  globalThis.fetch = async (_input, init) => {
    keys.push(new Headers(init?.headers).get("Idempotency-Key") ?? "");
    if (failNextRequest) {
      failNextRequest = false;
      throw new TypeError("network lost");
    }
    return new Response(JSON.stringify({ url: "https://checkout.stripe.com/session" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    const client = new RealApiClient();
    await expect(client.createCheckout("pro", "monthly")).rejects.toThrow("Impossible de joindre l'API");
    await client.createCheckout("pro", "monthly");
    await client.createCheckout("pro", "monthly");

    expect(keys).toHaveLength(3);
    expect(keys[0]).not.toBe("");
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[0]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("portal retries keep their key until success", async () => {
  const originalFetch = globalThis.fetch;
  const keys: string[] = [];
  let failNextRequest = true;
  globalThis.fetch = async (_input, init) => {
    keys.push(new Headers(init?.headers).get("Idempotency-Key") ?? "");
    if (failNextRequest) {
      failNextRequest = false;
      throw new TypeError("network lost");
    }
    return new Response(JSON.stringify({ url: "https://billing.stripe.com/session" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    const client = new RealApiClient();
    await expect(client.createBillingPortal()).rejects.toThrow("Impossible de joindre l'API");
    await client.createBillingPortal();
    await client.createBillingPortal();

    expect(keys).toHaveLength(3);
    expect(keys[0]).not.toBe("");
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[0]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
