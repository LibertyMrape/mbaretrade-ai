// Redirect helpers for the sign-in flow. Pure functions (no React, no `@/` imports) so they
// run under `node --test`.
//
// `?next=` is attacker-controllable (anyone can send a link to /signin?next=...). It is only
// ever honoured as a same-origin, relative path; anything else falls back to "/".

export const DEFAULT_AFTER_SIGNIN = "/";

/** Pages that must never be a post-sign-in destination (would loop or make no sense). */
const AUTH_PAGES = ["/signin", "/signup"];

/** Why the user landed on /signin. Mapped to fixed copy; never echoed from the URL. */
export type SigninReason = "expired" | "signed_out" | "signed_out_all" | "password_changed" | "deleted";

export const SIGNIN_REASON_TEXT: Record<SigninReason, string> = {
  expired: "Your session expired, please sign in again.",
  signed_out: "You have signed out.",
  signed_out_all: "You have been signed out on all devices.",
  password_changed: "Your password was changed. Please sign in again.",
  deleted: "Your account and its data were deleted.",
};

const DUMMY_ORIGIN = "https://same-origin.invalid";

/**
 * Return `raw` only if it is a same-origin relative path such as `/account?tab=1#x`.
 * Rejects absolute URLs, protocol-relative `//host`, backslash tricks (`/\\host`), any
 * scheme (`javascript:`), control characters and the auth pages themselves.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (typeof raw !== "string" || raw.length === 0 || raw.length > 2048) return DEFAULT_AFTER_SIGNIN;
  // Must start with exactly one "/" followed by something that is not "/" or "\".
  if (raw[0] !== "/" || raw[1] === "/" || raw[1] === "\\") return DEFAULT_AFTER_SIGNIN;
  // Browsers treat "\" as "/" in URLs, and strip tabs/newlines: refuse them outright.
  if (/[\\\u0000-\u001f\u007f]/.test(raw)) return DEFAULT_AFTER_SIGNIN;
  let url: URL;
  try {
    url = new URL(raw, DUMMY_ORIGIN);
  } catch {
    return DEFAULT_AFTER_SIGNIN;
  }
  if (url.origin !== DUMMY_ORIGIN) return DEFAULT_AFTER_SIGNIN;
  if (AUTH_PAGES.some((p) => url.pathname === p || url.pathname.startsWith(`${p}/`))) return DEFAULT_AFTER_SIGNIN;
  return `${url.pathname}${url.search}${url.hash}`;
}

export function parseSigninReason(raw: string | null | undefined): SigninReason | null {
  return raw && Object.prototype.hasOwnProperty.call(SIGNIN_REASON_TEXT, raw) ? (raw as SigninReason) : null;
}

/** Build `/signin?next=...&reason=...`. `next` is validated here too, so callers cannot leak a bad one. */
export function signinHref(next?: string | null, reason?: SigninReason | null): string {
  const params = new URLSearchParams();
  const safe = safeNextPath(next);
  if (safe !== DEFAULT_AFTER_SIGNIN) params.set("next", safe);
  if (reason) params.set("reason", reason);
  const q = params.toString();
  return q ? `/signin?${q}` : "/signin";
}
