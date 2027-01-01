import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { reportOnlyContentSecurityPolicy } from "./lib/csp";

export function proxy(request: NextRequest) {
  const nonce = crypto.randomUUID();
  const policy = reportOnlyContentSecurityPolicy(nonce, process.env.NODE_ENV === "development");
  const requestHeaders = new Headers(request.headers);
  requestHeaders.delete("Content-Security-Policy");
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy-Report-Only", policy);

  const response = NextResponse.next({
    request: {
      headers: requestHeaders,
    },
  });
  response.headers.set("Content-Security-Policy-Report-Only", policy);
  return response;
}

export const config = {
  matcher: "/",
};
