// Unit tests for trilingual dictionaries (en, sn, nd), template interpolation,
// and multilingual acceptance detection.
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  DICTIONARIES,
  formatTemplate,
  getDictionary,
  LANGUAGE_META,
  LANGUAGES,
} from "../lib/i18n/dictionaries.ts";
import { termsSentence } from "../lib/money.ts";
import { looksLikeAcceptance } from "../components/workspace/session-derived.ts";

function flattenStrings(obj, prefix = "") {
  const out = new Map();
  if (typeof obj === "string") {
    out.set(prefix, obj);
    return out;
  }
  if (Array.isArray(obj)) {
    obj.forEach((item, i) => {
      for (const [k, v] of flattenStrings(item, `${prefix}[${i}]`)) {
        out.set(k, v);
      }
    });
    return out;
  }
  if (obj && typeof obj === "object") {
    for (const key of Object.keys(obj)) {
      const next = prefix ? `${prefix}.${key}` : key;
      for (const [k, v] of flattenStrings(obj[key], next)) {
        out.set(k, v);
      }
    }
  }
  return out;
}

function extractPlaceholders(text) {
  return [...text.matchAll(/\{([a-zA-Z0-9_]+)\}/g)].map((m) => m[1]).sort();
}

test("all three languages are registered with expected metadata and fallback chains", () => {
  assert.deepEqual([...LANGUAGES], ["en", "sn", "nd"]);
  assert.equal(LANGUAGE_META.en.shortLabel, "EN");
  assert.equal(LANGUAGE_META.en.label, "English");
  assert.deepEqual([...LANGUAGE_META.en.sttLangs], ["en-ZA", "en-US"]);

  assert.equal(LANGUAGE_META.sn.shortLabel, "SN");
  assert.equal(LANGUAGE_META.sn.label, "chiShona");
  assert.deepEqual([...LANGUAGE_META.sn.sttLangs], ["sn-ZW", "en-ZA", "en-US"]);

  assert.equal(LANGUAGE_META.nd.shortLabel, "ND");
  assert.equal(LANGUAGE_META.nd.label, "isiNdebele");
  assert.deepEqual([...LANGUAGE_META.nd.sttLangs], ["nd-ZW", "zu-ZA", "en-ZA", "en-US"]);
});

test("en, sn, and nd dictionaries have identical keys, non-empty leaves, and matching placeholders", () => {
  const base = flattenStrings(DICTIONARIES.en);
  assert.ok(base.size > 150, `expected comprehensive dictionary, got ${base.size} keys`);

  for (const lang of LANGUAGES) {
    const dict = getDictionary(lang);
    const flat = flattenStrings(dict);
    assert.deepEqual(
      [...flat.keys()].sort(),
      [...base.keys()].sort(),
      `dictionary keys mismatch for ${lang}`,
    );

    for (const [key, value] of flat.entries()) {
      // bindingFinalBefore is intentionally empty string in all languages; check non-empty for all other keys
      if (key !== "termsColumn.bindingFinalBefore") {
        assert.ok(value.trim().length > 0, `empty translation at ${lang}.${key}`);
      }
      const expectedVars = extractPlaceholders(base.get(key));
      const actualVars = extractPlaceholders(value);
      assert.deepEqual(
        actualVars,
        expectedVars,
        `placeholder mismatch at ${lang}.${key}: expected ${expectedVars.join(",")}, got ${actualVars.join(",")}`,
      );
    }
  }
});

test("Guide starters include 4 beginner questions in every language", () => {
  for (const lang of LANGUAGES) {
    assert.equal(DICTIONARIES[lang].helper.starters.length, 4);
    assert.equal(DICTIONARIES[lang].onboarding.steps.length, 3);
  }
});

test("formatTemplate interpolates placeholders safely as plain text", () => {
  assert.equal(
    formatTemplate("Step {current} of {total}", { current: 2, total: 3 }),
    "Step 2 of 3",
  );
  assert.equal(
    formatTemplate("Price: {price} {unknown}", { price: "US$8.50" }),
    "Price: US$8.50 {unknown}",
  );
});

test("looksLikeAcceptance matches English, chiShona, and isiNdebele acceptances", () => {
  const acceptances = [
    "I accept",
    "It's a deal",
    "Agreed, let's close",
    "Ndinobvuma",
    "Ndabvuma mutengo iwoyo",
    "Tabvumirana",
    "Tabvuma",
    "Tinobvuma",
    "Dhiri",
    "Tawirirana",
    "Ngiyavuma",
    "Ngivumile",
    "Sivumile",
    "Siyavuma",
    "Idili",
    "Dili",
    "Sivumelene",
  ];
  for (const phrase of acceptances) {
    assert.equal(looksLikeAcceptance(phrase), true, `expected acceptance for: ${phrase}`);
  }
});

test("looksLikeAcceptance ignores negations, questions, conditionals, and counter-offers in all three languages", () => {
  const nonAcceptances = [
    "",
    "   ",
    "No deal. I am walking away.",
    "I don't accept that price",
    "Deal?",
    "I accept if you lower the price",
    "For 20 pockets, I can do USD 8.50",
    "Handibvumi mutengo iwoyo",
    "Handisati ndabvuma",
    "Ndinobvuma here",
    "Kana ukadzikisa ndinobvuma",
    "Hapana dhiri. Ndiri kuenda.",
    "Kwete dhiri",
    "Pa 16, ndinokwanisa USD 10.00",
    "Angivumi intengo leyo",
    "Kangivumi",
    "Alikho idili. Ngiyahamba.",
    "Akula dili, sengihamba",
    "Hatshi idili",
    "Ngiyavuma yini",
    "Nxa ungahlisa ngiyavuma",
    "Nge 16, ngingenelisa USD 10.00",
  ];
  for (const phrase of nonAcceptances) {
    assert.equal(looksLikeAcceptance(phrase), false, `expected non-acceptance for: ${phrase}`);
  }
});

test("counter prefills use clean spaces and agent labels stay role-neutral", () => {
  assert.equal(DICTIONARIES.en.composer.counterPrefillQty, "For {quantity}, I can do {currency} ");
  assert.equal(DICTIONARIES.sn.composer.counterPrefillQty, "Pa {quantity}, ndinokwanisa {currency} ");
  assert.equal(DICTIONARIES.nd.composer.counterPrefillQty, "Nge {quantity}, ngingenelisa {currency} ");

  assert.equal(DICTIONARIES.sn.common.agent, "AI");
  assert.equal(DICTIONARIES.nd.common.agent, "I-AI");
  assert.doesNotMatch(DICTIONARIES.sn.setup.heading, /mutengesi/i);
  assert.doesNotMatch(DICTIONARIES.nd.setup.heading, /umthengisi|omthengisi/i);
  assert.doesNotMatch(DICTIONARIES.sn.helper.description, /mutengesi/i);
  assert.doesNotMatch(DICTIONARIES.nd.helper.description, /umthengisi|omthengisi/i);
});

test("termsSentence localizes per and in total for en, sn, and nd", () => {
  const sample = {
    unit_price: "11.00",
    currency: "USD",
    quantity: 40,
    unit: "15 kg pocket",
    total: "440.00",
  };
  assert.equal(
    termsSentence(sample, "en"),
    "US$11.00 per 15 kg pocket, 40 × 15 kg pockets, US$440.00 in total",
  );
  assert.equal(
    termsSentence(sample, "sn"),
    "US$11.00 pa 15 kg pocket, 40 × 15 kg pocket, US$440.00 pamwe chete",
  );
  assert.equal(
    termsSentence(sample, "nd"),
    "US$11.00 nge 15 kg pocket, 40 × 15 kg pocket, US$440.00 sekuphelele",
  );
});
