const connectSrc = [
  "'self'",
  "https://www.google-analytics.com",
  "https://analytics.google.com",
].join(" ");

const commonDirectives = "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' data: https:; font-src 'self' data:;";

export function enforcedContentSecurityPolicy(isDevelopment: boolean): string {
  const evalSource = isDevelopment ? " 'unsafe-eval'" : "";
  return `${commonDirectives} connect-src ${connectSrc}; script-src 'self' 'unsafe-inline'${evalSource} https://www.googletagmanager.com; style-src 'self' 'unsafe-inline';`;
}

export function reportOnlyContentSecurityPolicy(nonce: string, isDevelopment: boolean): string {
  const evalSource = isDevelopment ? " 'unsafe-eval'" : "";
  return `${commonDirectives} connect-src ${connectSrc}; script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${evalSource} https://www.googletagmanager.com; style-src 'self' 'unsafe-inline';`;
}
