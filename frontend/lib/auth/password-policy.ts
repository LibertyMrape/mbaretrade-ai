// Client-side mirror of the server's password policy (NIST SP 800-63B, docs/api-contracts.md).
// It gives live feedback only. The SERVER IS AUTHORITATIVE: its `422 weak_password` detail is
// always shown, even when every check here passes. No composition rules (no "must contain a
// digit"): the strength meter is advice and never blocks submission.
// Pure module (no React, no `@/` imports) so it runs under `node --test`.

export const MIN_PASSWORD_CHARS = 12;
export const MAX_PASSWORD_CHARS = 128;
export const MAX_EMAIL_CHARS = 254;
export const MAX_DISPLAY_NAME_CHARS = 60;

/**
 * A short list of very common passwords that are long enough to pass the length rule.
 * The server's list is larger; this only catches the obvious ones as you type.
 */
const COMMON = new Set(
  [
    "123456789012",
    "1234567890123",
    "12345678901234",
    "123456123456",
    "123123123123",
    "111111111111",
    "000000000000",
    "aaaaaaaaaaaa",
    "abcdefghijkl",
    "abc123abc123",
    "abc123456789",
    "password1234",
    "password12345",
    "password123!",
    "passwordpassword",
    "password1password1",
    "p@ssw0rd1234",
    "qwertyuiopas",
    "qwertyuiop12",
    "qwerty123456",
    "qwertyqwerty",
    "1q2w3e4r5t6y",
    "1qaz2wsx3edc",
    "zaq12wsxcde3",
    "asdfghjkl123",
    "iloveyou1234",
    "iloveyouiloveyou",
    "letmein12345",
    "welcome12345",
    "welcome@1234",
    "changeme1234",
    "administrator",
    "admin1234567",
    "football1234",
    "baseball1234",
    "monkey123456",
    "sunshine1234",
    "princess1234",
    "trustno1trustno1",
    "correcthorsebatterystaple",
    "mbaretrade123",
    "mbaretradeai",
    "zimbabwe1234",
    "harare123456",
  ].map((p) => p.toLowerCase()),
);

export interface PasswordCheck {
  id: "length" | "common" | "email";
  label: string;
  ok: boolean;
  /** False while the field is empty, so an untouched form is not all red. */
  applicable: boolean;
}

/** Length in Unicode code points after NFKC, as the server counts it. */
export function passwordLength(password: string): number {
  return [...password.normalize("NFKC")].length;
}

function emailLocalPart(email: string): string {
  const e = email.trim().toLowerCase();
  const at = e.lastIndexOf("@");
  return at > 0 ? e.slice(0, at) : "";
}

export function isCommonPassword(password: string): boolean {
  return COMMON.has(password.normalize("NFKC").toLowerCase());
}

/**
 * True when the password equals the email or contains the email's local part.
 * Local parts shorter than 3 characters are not checked client-side (too many false
 * positives); the server still applies its own rule.
 */
export function containsEmail(password: string, email: string): boolean {
  const p = password.normalize("NFKC").toLowerCase();
  const e = email.trim().toLowerCase();
  if (!p || !e) return false;
  if (p === e) return true;
  const local = emailLocalPart(e);
  return local.length >= 3 && p.includes(local);
}

export function checkPassword(password: string, email: string): PasswordCheck[] {
  const len = passwordLength(password);
  const has = password.length > 0;
  return [
    {
      id: "length",
      label: `${MIN_PASSWORD_CHARS} to ${MAX_PASSWORD_CHARS} characters`,
      ok: len >= MIN_PASSWORD_CHARS && len <= MAX_PASSWORD_CHARS,
      applicable: has,
    },
    { id: "common", label: "Not a commonly used password", ok: has && !isCommonPassword(password), applicable: has },
    {
      id: "email",
      label: "Does not contain your email",
      ok: has && !containsEmail(password, email),
      applicable: has && email.trim().length > 0,
    },
  ];
}

export function passwordMeetsPolicy(password: string, email: string): boolean {
  return checkPassword(password, email).every((c) => c.ok || !c.applicable) && password.length > 0;
}

export type StrengthLevel = 0 | 1 | 2 | 3 | 4;
export const STRENGTH_LABEL: Record<StrengthLevel, string> = {
  0: "Too short",
  1: "Weak",
  2: "Fair",
  3: "Good",
  4: "Strong",
};

/**
 * A rough, advisory strength estimate: length times character variety, with penalties for
 * repeats and simple runs. Not a policy: it never blocks submission.
 */
export function passwordStrength(password: string, email = ""): StrengthLevel {
  const pw = password.normalize("NFKC");
  const chars = [...pw];
  if (chars.length < MIN_PASSWORD_CHARS) return 0;
  if (isCommonPassword(pw) || containsEmail(pw, email)) return 1;

  let pool = 0;
  if (/[a-z]/.test(pw)) pool += 26;
  if (/[A-Z]/.test(pw)) pool += 26;
  if (/[0-9]/.test(pw)) pool += 10;
  if (/[^A-Za-z0-9\s]/.test(pw)) pool += 33;
  if (/\s/.test(pw)) pool += 1;
  if (/[^\u0000-\u007f]/.test(pw)) pool += 100;

  // Effective length: collapse runs of the same character and simple ascending runs.
  let effective = 0;
  for (let i = 0; i < chars.length; i++) {
    const prev = i > 0 ? chars[i - 1].codePointAt(0)! : -10;
    const cur = chars[i].codePointAt(0)!;
    effective += cur === prev || cur === prev + 1 || cur === prev - 1 ? 0.35 : 1;
  }
  const unique = new Set(chars).size;
  if (unique <= 3) return 1;

  const bits = effective * Math.log2(Math.max(pool, 2));
  if (bits < 45) return 1;
  if (bits < 60) return 2;
  if (bits < 80) return 3;
  return 4;
}

// ---------------------------------------------------------------------------
// Email and display-name shape checks (the server trims, lower-cases and re-validates).
// ---------------------------------------------------------------------------

export function normaliseEmail(email: string): string {
  return email.trim().toLowerCase();
}

/** Basic `local@domain.tld` shape, at most 254 characters. */
export function emailShapeError(email: string): string | null {
  const e = normaliseEmail(email);
  if (!e) return "Enter your email address.";
  if (e.length > MAX_EMAIL_CHARS) return `Email must be at most ${MAX_EMAIL_CHARS} characters.`;
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)) return "Enter an email address like name@example.com.";
  return null;
}

export function displayNameError(name: string): string | null {
  const n = name.trim();
  if (!n) return "Enter the name to show in the app.";
  if ([...n].length > MAX_DISPLAY_NAME_CHARS) return `Name must be at most ${MAX_DISPLAY_NAME_CHARS} characters.`;
  if (/[\u0000-\u001f\u007f-\u009f]/.test(n)) return "Name cannot contain control characters.";
  return null;
}
