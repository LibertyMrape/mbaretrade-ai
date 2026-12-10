import type { NextConfig } from "next";

// ---------------------------------------------------------------------------
// Security headers for every page (docs/decisions/0007-authentication.md).
//
// Why 'unsafe-inline' for scripts and styles instead of nonces:
//   - Nonces need every page to be dynamically rendered per request. This app uses
//     `cacheComponents` (Partial Prerendering), whose static shell cannot carry a per-request
//     nonce: the Next.js CSP guide lists PPR as incompatible with nonce-based CSP.
//   - Next's App Router streams its RSC payload in inline <script> tags, and next-themes
//     injects an inline script to set the theme before paint (no flash).
//   - Radix UI and the app set inline `style` attributes (positioning, progress widths).
// The mitigations that remain strong: `default-src 'self'`, no third-party script origins,
// `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`,
// and `connect-src` limited to this origin and the API. React escapes all rendered text, and
// the app never uses dangerouslySetInnerHTML with server or opponent data.
// ---------------------------------------------------------------------------

const isDev = process.env.NODE_ENV !== "production";
const apiBase = (process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000").replace(/\/+$/, "");
// Server-side only. When set, /api/* is proxied to the FastAPI backend so the browser talks to one
// origin (pair it with NEXT_PUBLIC_API_BASE=/). Needed on *.vercel.app: it is a public suffix, so two
// projects there are cross-site and a SameSite=Strict session cookie would never reach the API.
const backendUrl = (process.env.BACKEND_URL ?? "").trim().replace(/\/+$/, "");

function apiOrigin(): string {
  if (apiBase === "") return "'self'"; // same origin (proxied)
  try {
    return new URL(apiBase).origin;
  } catch {
    return "http://localhost:8000";
  }
}

const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  // Dev adds the HMR websocket.
  `connect-src 'self' ${apiOrigin()}${isDev ? " ws://localhost:* ws://127.0.0.1:*" : ""}`,
  "media-src 'self'",
  "worker-src 'self' blob:",
  "manifest-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-src 'none'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Microphone for voice input on this origin only; everything else that the app never uses is off.
  {
    key: "Permissions-Policy",
    value:
      "microphone=(self), camera=(), geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), hid=(), midi=(), magnetometer=(), gyroscope=(), accelerometer=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ...(isDev ? [] : [{ key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" }]),
];

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async rewrites() {
    if (!/^https?:\/\//.test(backendUrl)) return [];
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
