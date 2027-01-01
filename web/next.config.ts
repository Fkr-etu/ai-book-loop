import type { NextConfig } from "next";
import { enforcedContentSecurityPolicy } from "./src/lib/csp";

const realApiEnabled = process.env.NEXT_PUBLIC_USE_REAL_API !== "false";
const apiUrl = realApiEnabled
  ? process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL
  : undefined;
let apiOrigin = "";

if (apiUrl) {
  try {
    apiOrigin = new URL(apiUrl).origin;
  } catch {
    throw new Error(`Invalid API_INTERNAL_URL/NEXT_PUBLIC_API_URL: ${apiUrl}`);
  }
}

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    if (!apiOrigin) return [];
    return [
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/api/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=(), payment=()",
          },
          {
            key: "Strict-Transport-Security",
            value: "max-age=31536000; includeSubDomains",
          },
          {
            key: "Content-Security-Policy",
            value: enforcedContentSecurityPolicy(process.env.NODE_ENV === "development"),
          },
        ],
      },
    ];
  },
};

export default nextConfig;
