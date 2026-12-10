// Decimal-safe money helpers. Money arrives as strings with at most 2 dp ("12.50").
// All arithmetic is done in integer cents; floats are never used for money.

import type { Currency, Language, Terms } from "./types";

const MONEY_RE = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;

/** Parse a 2-dp money string to integer cents. Returns null if malformed. */
export function toCents(value: string): number | null {
  const m = MONEY_RE.exec(value.trim());
  if (!m) return null;
  const [, sign, whole, frac = ""] = m;
  const cents = Number(whole) * 100 + Number(frac.padEnd(2, "0"));
  if (!Number.isSafeInteger(cents)) return null;
  return sign === "-" ? -cents : cents;
}

/** Format integer cents back to a 2-dp string ("1250" -> "12.50"). */
export function fromCents(cents: number): string {
  if (!Number.isSafeInteger(cents)) throw new RangeError("cents must be a safe integer");
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const whole = Math.floor(abs / 100);
  const frac = abs % 100;
  return `${sign}${whole}.${frac.toString().padStart(2, "0")}`;
}

/** Group thousands for display only; input must already be a valid money string. */
export function groupThousands(value: string): string {
  const m = MONEY_RE.exec(value);
  if (!m) return value;
  const [, sign, whole, frac] = m;
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return frac === undefined ? `${sign}${grouped}` : `${sign}${grouped}.${frac}`;
}

export function currencySymbol(currency: Currency): string {
  return currency === "USD" ? "US$" : "ZiG";
}

/** Display a money string as-is (grouped), with its currency, in the agent's own style:
 * "US$13.14" and "ZiG 139.12". */
export function formatMoney(value: string, currency: Currency): string {
  const sep = currency === "USD" ? "" : " ";
  return `${currencySymbol(currency)}${sep}${groupThousands(value)}`;
}

/** "16 × 15 kg pockets", "1 crate". Display only. */
export function formatQuantity(quantity: number, unit: string, lang: Language = "en"): string {
  if (quantity === 1) return `1 ${unit}`;
  return lang === "en" ? `${quantity} × ${unit}s` : `${quantity} × ${unit}`;
}

const TERMS_WORDS: Record<Language, { per: string; inTotal: string }> = {
  en: { per: "per", inTotal: "in total" },
  sn: { per: "pa", inTotal: "pamwe chete" },
  nd: { per: "nge", inTotal: "sekuphelele" },
};

/** "US$11.00 per 15 kg pocket, 40 × 15 kg pockets, US$440.00 in total". Strings shown as the API sent them. */
export function termsSentence(t: Terms, lang: Language = "en"): string {
  const words = TERMS_WORDS[lang] ?? TERMS_WORDS.en;
  return `${formatMoney(t.unit_price, t.currency)} ${words.per} ${t.unit}, ${formatQuantity(t.quantity, t.unit, lang)}, ${formatMoney(t.total, t.currency)} ${words.inTotal}`;
}

export interface OfferGap {
  /** |agent - opponent| per unit, 2-dp string. */
  unitGap: string;
  /** Signed: agent unit price minus opponent unit price, in cents. */
  signedCents: number;
  /** |agent total - opponent total|, 2-dp string. */
  totalGap: string;
  currency: Currency;
  sameQuantity: boolean;
}

/**
 * Gap between the two current offers. Returns null when either side is missing,
 * currencies differ (USD and ZiG are never compared or converted), or a value is malformed.
 */
export function offerGap(agent: Terms | null, opponent: Terms | null): OfferGap | null {
  if (!agent || !opponent) return null;
  if (agent.currency !== opponent.currency) return null;
  const a = toCents(agent.unit_price);
  const o = toCents(opponent.unit_price);
  const at = toCents(agent.total);
  const ot = toCents(opponent.total);
  if (a === null || o === null || at === null || ot === null) return null;
  return {
    unitGap: fromCents(Math.abs(a - o)),
    signedCents: a - o,
    totalGap: fromCents(Math.abs(at - ot)),
    currency: agent.currency,
    sameQuantity: agent.quantity === opponent.quantity,
  };
}

/** unit_price * quantity in integer cents, as a 2-dp string. Used by the mock only. */
export function multiplyMoney(unitPrice: string, quantity: number): string {
  const c = toCents(unitPrice);
  if (c === null || !Number.isSafeInteger(quantity)) throw new RangeError("invalid money or quantity");
  return fromCents(c * quantity);
}
