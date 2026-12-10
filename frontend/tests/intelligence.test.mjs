// Unit tests for the pure in-composer ML offer-guard helpers (EN / SN / ND).
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import { extractDraftPriceAndQty, replaceDraftPriceWithUnitPrice } from "../lib/types.ts";

// --- extractDraftPriceAndQty: English, chiShona, isiNdebele ---------------------------------

test("extractDraftPriceAndQty parses English offers with currency and explicit quantities", () => {
  assert.deepEqual(extractDraftPriceAndQty("US$150 for 17 pockets", 10), {
    price: "150",
    quantity: 17,
  });
  assert.deepEqual(extractDraftPriceAndQty("17 pockets at 150", 10), {
    price: "150",
    quantity: 17,
  });
  assert.deepEqual(extractDraftPriceAndQty("For 20 pockets, I can do 8.50", 10), {
    price: "8.50",
    quantity: 20,
  });
  assert.deepEqual(extractDraftPriceAndQty("How about $9.25 each?", 12), {
    price: "9.25",
    quantity: 12,
  });
  assert.deepEqual(extractDraftPriceAndQty("ZiG 225.50 for 8 crates", 10), {
    price: "225.50",
    quantity: 8,
  });
  assert.deepEqual(extractDraftPriceAndQty("1,250 ZiG", 5), {
    price: "1250",
    quantity: 5,
  });
  assert.deepEqual(extractDraftPriceAndQty("US$150 for 17", 10), {
    price: "150",
    quantity: 17,
  });
});

test("extractDraftPriceAndQty ignores unit weight/volume descriptors like 15 kg or 2-litre", () => {
  assert.deepEqual(extractDraftPriceAndQty("10 15 kg pockets at US$9.50", 1), {
    price: "9.50",
    quantity: 10,
  });
  assert.deepEqual(extractDraftPriceAndQty("50 kg bag at $18.00", 6), {
    price: "18.00",
    quantity: 6,
  });
  assert.deepEqual(extractDraftPriceAndQty("12 2-litre bottles at ZiG 105", 1), {
    price: "105",
    quantity: 12,
  });
});

test("extractDraftPriceAndQty parses chiShona drafts accurately", () => {
  assert.deepEqual(extractDraftPriceAndQty("20 pockets pa 8.50 imwe neimwe", 10), {
    price: "8.50",
    quantity: 20,
  });
  assert.deepEqual(extractDraftPriceAndQty("Pa 17, 150", 10), {
    price: "150",
    quantity: 17,
  });
  assert.deepEqual(extractDraftPriceAndQty("Ndinokwanisa 12 masaga pa USD 18.50", 1), {
    price: "18.50",
    quantity: 12,
  });
  assert.deepEqual(extractDraftPriceAndQty("ZiG 210 zve 14", 5), {
    price: "210",
    quantity: 14,
  });
});

test("extractDraftPriceAndQty parses isiNdebele drafts accurately", () => {
  assert.deepEqual(extractDraftPriceAndQty("Nge 17, US$150", 10), {
    price: "150",
    quantity: 17,
  });
  assert.deepEqual(extractDraftPriceAndQty("Ngingenelisa 15 amasaka nge 19.00", 1), {
    price: "19.00",
    quantity: 15,
  });
  assert.deepEqual(extractDraftPriceAndQty("Ngibhadala 220 ZiG ze 10", 4), {
    price: "220",
    quantity: 10,
  });
});

test("extractDraftPriceAndQty ignores greetings, acceptances, walk-aways, and invalid numbers", () => {
  const nonOffers = [
    "",
    "   ",
    "Hello, good morning!",
    "Mhoro, mangwanani",
    "Sawubona, livuke njani?",
    "I accept",
    "Ndinobvuma",
    "Ngiyavuma",
    "No deal, walking away",
    "Hapana dhiri",
    "Alikho idili",
    "0",
    "-5",
    "US$-10",
  ];
  for (const draft of nonOffers) {
    assert.equal(extractDraftPriceAndQty(draft, 10), null, `expected null for: ${JSON.stringify(draft)}`);
  }
});

test("extractDraftPriceAndQty falls back to a safe positive default quantity", () => {
  assert.deepEqual(extractDraftPriceAndQty("10.50", 0), { price: "10.50", quantity: 1 });
  assert.deepEqual(extractDraftPriceAndQty("10.50", Number.NaN), { price: "10.50", quantity: 1 });
  assert.deepEqual(extractDraftPriceAndQty("10.50", 16), { price: "10.50", quantity: 16 });
});

// --- replaceDraftPriceWithUnitPrice ---------------------------------------------------------

test("replaceDraftPriceWithUnitPrice preserves wording, currency, and quantity", () => {
  assert.equal(
    replaceDraftPriceWithUnitPrice("US$150 for 17 pockets", "150", "8.82"),
    "US$8.82 for 17 pockets",
  );
  assert.equal(
    replaceDraftPriceWithUnitPrice("ZiG 3,500 for 15 crates", "3500", "233.33"),
    "ZiG 233.33 for 15 crates",
  );
  assert.equal(
    replaceDraftPriceWithUnitPrice("Pa 17, 150", "150", "8.82"),
    "Pa 17, 8.82",
  );
});
