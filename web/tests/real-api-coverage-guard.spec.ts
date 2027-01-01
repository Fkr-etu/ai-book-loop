import { test, expect } from "@playwright/test";

test.describe("Book Loop — real API coverage guard", () => {
  test("the real-API job executes real-API specs instead of skipping them", () => {
    test.skip(process.env.EXPECT_REAL_API_E2E !== "true", "Only runs in the real-API CI job");
    expect(process.env.NEXT_PUBLIC_USE_REAL_API).toBe("true");
  });
});
