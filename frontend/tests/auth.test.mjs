// Unit tests for the pure auth helpers: ?next= validation, Retry-After, idle maths, password policy.
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import { safeNextPath, signinHref, parseSigninReason } from "../lib/auth/redirect.ts";
import { parseRetryAfter, formatCountdown, describeCountdown } from "../lib/auth/retry-after.ts";
import { idleWindowFromMe, nextDeadline, idlePhase, DEFAULT_IDLE_WINDOW_MS, WARN_BEFORE_MS } from "../lib/auth/idle.ts";
import {
  checkPassword,
  passwordMeetsPolicy,
  passwordStrength,
  passwordLength,
  containsEmail,
  isCommonPassword,
  emailShapeError,
  displayNameError,
} from "../lib/auth/password-policy.ts";

// --- safeNextPath: open-redirect prevention -------------------------------------------------

test("safeNextPath keeps same-origin relative paths with query and hash", () => {
  assert.equal(safeNextPath("/"), "/");
  assert.equal(safeNextPath("/account"), "/account");
  assert.equal(safeNextPath("/account?tab=1#pw"), "/account?tab=1#pw");
});

test("safeNextPath rejects absolute, protocol-relative, backslash and scheme URLs", () => {
  for (const bad of [
    "https://evil.example/",
    "http:evil.example",
    "//evil.example",
    "///evil.example",
    "/\\evil.example",
    "\\\\evil.example",
    "/\\/evil.example",
    "javascript:alert(1)",
    "data:text/html,x",
    "evil.example",
    "account",
    "/\tevil",
    "/%0a",
    "",
    null,
    undefined,
  ]) {
    const got = safeNextPath(bad);
    if (bad === "/%0a") {
      // percent-encoded is just a path segment on this origin
      assert.ok(got.startsWith("/") && !got.startsWith("//"), String(bad));
    } else {
      assert.equal(got, "/", `should reject ${JSON.stringify(bad)}`);
    }
  }
});

test("safeNextPath never returns to the auth pages (no loops)", () => {
  assert.equal(safeNextPath("/signin"), "/");
  assert.equal(safeNextPath("/signin?next=/account"), "/");
  assert.equal(safeNextPath("/signup/"), "/");
  assert.equal(safeNextPath("/signing"), "/signing");
});

test("safeNextPath normalises dot segments without leaving the origin", () => {
  assert.equal(safeNextPath("/a/../account"), "/account");
  assert.equal(safeNextPath("/../../etc"), "/etc");
});

test("signinHref validates next and maps reasons", () => {
  assert.equal(signinHref(null, null), "/signin");
  assert.equal(signinHref("/account", "expired"), "/signin?next=%2Faccount&reason=expired");
  assert.equal(signinHref("//evil.example", null), "/signin");
  assert.equal(parseSigninReason("expired"), "expired");
  assert.equal(parseSigninReason("<script>"), null);
  assert.equal(parseSigninReason("toString"), null);
});

// --- Retry-After --------------------------------------------------------------------------------

test("parseRetryAfter reads delta-seconds and HTTP dates, caps and rejects junk", () => {
  const now = Date.parse("2026-12-08T10:00:00Z");
  assert.equal(parseRetryAfter("900", now), 900);
  assert.equal(parseRetryAfter(" 1 ", now), 1);
  assert.equal(parseRetryAfter("0", now), null);
  assert.equal(parseRetryAfter("-5", now), null);
  assert.equal(parseRetryAfter("abc", now), null);
  assert.equal(parseRetryAfter(null, now), null);
  assert.equal(parseRetryAfter("Tue, 08 Dec 2026 10:15:00 GMT", now), 900);
  assert.equal(parseRetryAfter("Tue, 08 Dec 2026 09:00:00 GMT", now), null);
  assert.equal(parseRetryAfter("999999999", now), 86400);
});

test("countdown formatting", () => {
  assert.equal(formatCountdown(0), "0:00");
  assert.equal(formatCountdown(9), "0:09");
  assert.equal(formatCountdown(872), "14:32");
  assert.equal(formatCountdown(3725), "1:02:05");
  assert.equal(describeCountdown(61), "1 minute 1 second");
  assert.equal(describeCountdown(120), "2 minutes");
  assert.equal(describeCountdown(0), "0 seconds");
});

// --- Idle timeout -------------------------------------------------------------------------------

test("idle window comes from /me and falls back when implausible", () => {
  const now = Date.parse("2026-12-08T10:00:00Z");
  assert.equal(idleWindowFromMe("2026-12-08T10:15:00Z", now), 15 * 60 * 1000);
  assert.equal(idleWindowFromMe("2026-12-08T09:59:00Z", now), DEFAULT_IDLE_WINDOW_MS); // past (skew)
  assert.equal(idleWindowFromMe("2026-12-08T10:00:30Z", now), DEFAULT_IDLE_WINDOW_MS); // < 60 s
  assert.equal(idleWindowFromMe("not a date", now), DEFAULT_IDLE_WINDOW_MS);
});

test("deadline never passes the absolute expiry", () => {
  const now = Date.parse("2026-12-08T10:00:00Z");
  const w = 15 * 60 * 1000;
  assert.equal(nextDeadline(now, w, null), now + w);
  assert.equal(nextDeadline(now, w, "2026-12-08T10:05:00Z"), now + 5 * 60 * 1000);
  assert.equal(nextDeadline(now, w, "2026-12-08T18:00:00Z"), now + w);
});

test("idle phase boundaries: warning starts exactly 2 minutes before, expires at zero", () => {
  const d = 1_000_000;
  assert.equal(idlePhase(d, d - WARN_BEFORE_MS - 1), "active"); // just outside
  assert.equal(idlePhase(d, d - WARN_BEFORE_MS), "warning"); // exact
  assert.equal(idlePhase(d, d - 1), "warning"); // just inside
  assert.equal(idlePhase(d, d), "expired");
  assert.equal(idlePhase(d, d + 1), "expired");
});

// --- Password policy (mirror of the server's; server stays authoritative) -----------------------

test("length boundaries 12..128 in code points after NFKC", () => {
  const email = "tendai@example.com";
  assert.equal(passwordMeetsPolicy("x7#Kq!m2Lp9", email), false); // 11
  assert.equal(passwordMeetsPolicy("x7#Kq!m2Lp9z", email), true); // 12
  assert.equal(passwordMeetsPolicy("a".repeat(64) + "b".repeat(64), email), true); // 128
  assert.equal(passwordMeetsPolicy("a".repeat(64) + "b".repeat(65), email), false); // 129
  assert.equal(passwordLength("😀".repeat(12)), 12); // astral chars count once
  assert.equal(passwordLength("ｆｕｌｌｗｉｄｔｈ"), 9); // NFKC
});

test("common passwords and email are rejected (case-insensitive)", () => {
  assert.equal(isCommonPassword("Password1234"), true);
  assert.equal(passwordMeetsPolicy("password1234", "a@b.co"), false);
  assert.equal(containsEmail("tendai@example.com", "Tendai@Example.com"), true);
  assert.equal(containsEmail("my-TENDAI-secret-99", "tendai@example.com"), true);
  assert.equal(containsEmail("jo-likes-long-phrases", "jo@example.com"), false); // short local part not checked client-side
  assert.equal(passwordMeetsPolicy("my-tendai-secret-99", "tendai@example.com"), false);
});

test("checklist is neutral while empty and has no composition rules", () => {
  const empty = checkPassword("", "");
  assert.ok(empty.every((c) => !c.applicable));
  // All lower-case passphrase passes policy: no "must contain a digit/symbol" rules.
  assert.equal(passwordMeetsPolicy("correct horse battery mango", "x@y.zw"), true);
});

test("strength meter is advisory and ordered", () => {
  assert.equal(passwordStrength("short"), 0);
  assert.equal(passwordStrength("password1234"), 1);
  assert.equal(passwordStrength("aaaaaaaaaaaaaaaa"), 1);
  assert.ok(passwordStrength("Tz8#qL!v2Rm@9Wp$kX4") >= 3);
  assert.ok(passwordStrength("Tz8#qL!v2Rm@9Wp$kX4") >= passwordStrength("abcdefghijklmn"));
});

test("email and display-name shape checks", () => {
  assert.equal(emailShapeError(" Tendai@Example.com "), null);
  assert.ok(emailShapeError("tendai@example"));
  assert.ok(emailShapeError(""));
  assert.ok(emailShapeError(`${"a".repeat(250)}@b.co`));
  assert.equal(displayNameError("Tendai Moyo"), null);
  assert.ok(displayNameError("   "));
  assert.ok(displayNameError("a".repeat(61)));
  assert.equal(displayNameError("a".repeat(60)), null);
  assert.ok(displayNameError("bad\u0007name"));
});
