// Seam 6: user-observable behaviour of the Market Intelligence, Logistics and SMS screens.
// Pure view-model/formatting functions and the market client's request/response parsing.
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import { formatMarketMoney } from "../lib/market-view.ts";

test("formatMarketMoney shows the server's value in its own currency, never converted", () => {
  assert.equal(formatMarketMoney("0.45", "USD"), "US$0.45");
  assert.equal(formatMarketMoney("1234.5", "USD"), "US$1,234.50");
  assert.equal(formatMarketMoney("139.12", "ZiG"), "ZiG 139.12");
  assert.equal(formatMarketMoney("12", "ZiG"), "ZiG 12.00");
});

import { describeBand, describeFreshness, formatCoverage, MODEL_DISCLAIMER } from "../lib/market-view.ts";

// Shapes from docs/api-contracts.md, Amendment "Market, logistics & SMS".
const BAND = {
  commodity: "Maize (white)",
  market: "Mbare",
  unit: "KG",
  currency: "USD",
  on: "2026-12-10",
  low: "0.40",
  mid: "0.47",
  high: "0.55",
  coverage: "0.80",
  model_version: "band-v1",
  provenance: "WFP VAM Zimbabwe food prices (HDX, CC BY-IGO)",
  basis: "modelled",
  anchor_observed_on: "2026-11-15",
  anchor_age_days: 23,
  stale: false,
  disclaimer: "Advisory only. Fair ranges are modelled from public WFP prices, not quotes.",
};
const STALE_BAND = { ...BAND, anchor_observed_on: "2017-07-15", anchor_age_days: 3433, stale: true };

test("formatCoverage turns a nominal coverage fraction into a percentage", () => {
  assert.equal(formatCoverage("0.80"), "80%");
  assert.equal(formatCoverage("0.8"), "80%");
  assert.equal(formatCoverage("0.875"), "87.5%");
  assert.equal(formatCoverage("1.5"), "—");
  assert.equal(formatCoverage("abc"), "—");
});

test("describeBand gives the range, middle, coverage, anchor date and an always-present 'not advice' label", () => {
  const d = describeBand(BAND);
  assert.equal(d.range, "US$0.40 – US$0.55 per KG");
  assert.equal(d.mid, "US$0.47 per KG");
  assert.equal(d.coverage, "80%");
  assert.equal(d.anchor, "Based on prices recorded up to 15 Nov 2026");
  assert.equal(d.sentence, "Fair price range US$0.40 – US$0.55 per KG (80% range), middle US$0.47, for Mbare on 10 Dec 2026. Based on prices recorded up to 15 Nov 2026.");
  assert.equal(d.caption, MODEL_DISCLAIMER);
  assert.match(MODEL_DISCLAIMER, /model estimate, not advice/i);
  assert.equal(d.provenance, "Source: WFP VAM Zimbabwe food prices (HDX, CC BY-IGO) · model band-v1");
});

test("describeBand keeps a ZiG band in ZiG", () => {
  const d = describeBand({ ...BAND, currency: "ZiG", low: "10", mid: "12.5", high: "1500" });
  assert.equal(d.range, "ZiG 10.00 – ZiG 1,500.00 per KG");
  assert.doesNotMatch(d.sentence, /US\$/);
});

test("describeBand says when no observation anchors the band", () => {
  assert.equal(describeBand({ ...BAND, anchor_observed_on: null, anchor_age_days: null, stale: true }).anchor, "No recorded price anchors this range");
});

test("describeFreshness warns clearly when the band rests on old data", () => {
  assert.equal(describeFreshness(BAND), null);
  assert.deepEqual(describeFreshness(STALE_BAND), {
    title: "Old data: last recorded price is from Jul 2017",
    body: "This range rests on prices about 9 years old (3,433 days). Treat it as history, not today's market, and check current prices before you trade.",
  });
  assert.deepEqual(describeFreshness({ ...BAND, anchor_observed_on: "2026-09-01", anchor_age_days: 98, stale: true }), {
    title: "Old data: last recorded price is from Sep 2026",
    body: "This range rests on prices about 3 months old (98 days). Treat it as history, not today's market, and check current prices before you trade.",
  });
  assert.deepEqual(describeFreshness({ ...BAND, anchor_observed_on: null, anchor_age_days: null, stale: true }), {
    title: "No recorded prices behind this range",
    body: "The model has no observation to anchor this range. Check current prices before you trade.",
  });
});

import { smsCounter, SMS_LIMIT } from "../lib/market-view.ts";

test("smsCounter counts against the 160-character SMS limit", () => {
  assert.equal(SMS_LIMIT, 160);
  assert.deepEqual(smsCounter(""), { chars: 0, limit: 160, remaining: 160, over: false, unicode: false, label: "0/160" });
  const price = smsCounter("PRICE TOMATOES MBARE");
  assert.equal(price.chars, 20);
  assert.equal(price.label, "20/160");
  assert.equal(smsCounter("a".repeat(160)).over, false);
  assert.equal(smsCounter("a".repeat(160)).remaining, 0);
  const tooLong = smsCounter("a".repeat(161));
  assert.equal(tooLong.over, true);
  assert.equal(tooLong.remaining, -1);
});

test("smsCounter drops to the 70-character limit when the text needs Unicode (e.g. emoji)", () => {
  const c = smsCounter("PRICE 🍅");
  assert.equal(c.unicode, true);
  assert.equal(c.chars, 7); // the emoji is one character, not two UTF-16 units
  assert.equal(c.limit, 70);
  assert.equal(c.label, "7/70");
});

import { describeSlot, MODELLED_LABEL } from "../lib/market-view.ts";

const SLOT = {
  start: "05:00",
  end: "06:00",
  congestion_index: "0.25",
  score: "0.18",
  perishability: "high",
  reasons: ["Low modelled congestion", "Early arrival keeps tomatoes fresh"],
  basis: "modelled",
};

test("describeSlot always labels arrival slots as modelled, not measured", () => {
  assert.equal(MODELLED_LABEL, "Modelled, not measured");
  const d = describeSlot(SLOT, 0);
  assert.equal(d.time, "05:00–06:00");
  assert.equal(d.level, "low");
  assert.equal(d.congestion, "Light congestion (index 0.25, modelled)");
  assert.equal(d.badge, "Modelled, not measured");
  assert.equal(d.rank, "Best");
  assert.equal(d.ariaLabel, "Option 1, best: 05:00–06:00, light congestion (index 0.25, modelled). Modelled, not measured.");
  const mid = describeSlot({ ...SLOT, congestion_index: "0.50" }, 1);
  assert.equal(mid.level, "medium");
  assert.equal(mid.rank, "Option 2");
  assert.equal(mid.ariaLabel, "Option 2: 05:00–06:00, moderate congestion (index 0.50, modelled). Modelled, not measured.");
  assert.equal(describeSlot({ ...SLOT, congestion_index: "0.67" }, 2).congestion, "Heavy congestion (index 0.67, modelled)");
  assert.equal(describeSlot({ ...SLOT, congestion_index: "1.00" }, 2).level, "high");
});

// --- market client: request building + response parsing -------------------------------------

import { createMarketClient, parseBand, MarketClientError, marketErrorMessage } from "../lib/market-client.ts";

/** Records requests and replays canned bodies, like the real transport (which throws ApiError on HTTP errors). */
function fakeTransport(reply) {
  const calls = [];
  return {
    calls,
    get: async (path) => {
      calls.push({ method: "GET", path });
      return typeof reply === "function" ? reply(path) : reply;
    },
    post: async (path, body) => {
      calls.push({ method: "POST", path, body });
      return typeof reply === "function" ? reply(path, body) : reply;
    },
  };
}
const isBad = (e) => e instanceof MarketClientError && e.code === "bad_response" && e.status === 0;

test("commodities: parses the observed catalogue of series", async () => {
  const t = fakeTransport({
    basis: "observed",
    provenance: "WFP VAM Zimbabwe food prices",
    items: [
      { commodity: "Maize (white)", market: "Mbare", unit: "KG", currency: "USD", extra: 1 },
      { commodity: "Maize (white)", market: "Bulawayo", unit: "KG", currency: "USD" },
    ],
  });
  const cat = await createMarketClient(t).commodities();
  assert.deepEqual(t.calls, [{ method: "GET", path: "/api/market/commodities" }]);
  assert.deepEqual(cat, {
    basis: "observed",
    provenance: "WFP VAM Zimbabwe food prices",
    items: [
      { commodity: "Maize (white)", market: "Mbare", unit: "KG", currency: "USD" },
      { commodity: "Maize (white)", market: "Bulawayo", unit: "KG", currency: "USD" },
    ],
  });
  for (const body of [
    ["Maize"],
    { basis: "observed", provenance: "x", items: [{ commodity: "Maize", market: "Mbare", unit: "KG", currency: "ZWL" }] },
    { basis: "modelled", provenance: "x", items: [] },
    { basis: "observed", items: [] },
  ]) {
    await assert.rejects(createMarketClient(fakeTransport(body)).commodities(), isBad);
  }
});

import { catalogueChoices } from "../lib/market-view.ts";

test("catalogueChoices offers only commodity/market/currency combinations that have a series", () => {
  const items = [
    { commodity: "Maize (white)", market: "Mbare", unit: "KG", currency: "USD" },
    { commodity: "Maize (white)", market: "Bulawayo", unit: "KG", currency: "USD" },
    { commodity: "Beans", market: "Mbare", unit: "KG", currency: "USD" },
    { commodity: "Beans", market: "Mbare", unit: "KG", currency: "ZiG" },
  ];
  assert.deepEqual(catalogueChoices(items, { commodity: "Maize (white)", market: "Bulawayo", currency: "ZiG" }), {
    commodities: ["Beans", "Maize (white)"],
    markets: ["Bulawayo", "Mbare"],
    currencies: [
      { currency: "USD", available: true },
      { currency: "ZiG", available: false },
    ],
    selection: { commodity: "Maize (white)", market: "Bulawayo", currency: "USD", unit: "KG" },
  });
  assert.deepEqual(catalogueChoices(items, { commodity: "Kale", market: "", currency: "ZiG" }).selection, {
    commodity: "Beans", market: "Mbare", currency: "ZiG", unit: "KG",
  });
  assert.equal(catalogueChoices([], { commodity: "", market: "", currency: "USD" }).selection, null);
});

test("prices: builds the query and parses observed prices", async () => {
  const t = fakeTransport({
    commodity: "Maize (white)",
    market: "Mbare",
    unit: "KG",
    currency: "USD",
    basis: "observed",
    provenance: "WFP VAM Zimbabwe food prices",
    observations: [
      { observed_on: "2017-06-15", price: "0.40" },
      { observed_on: "2017-07-15", price: "0.42", note: "x" },
    ],
  });
  const h = await createMarketClient(t).prices({ commodity: "Maize (white)", market: "Mbare", currency: "USD" });
  assert.deepEqual(t.calls, [{ method: "GET", path: "/api/market/prices?commodity=Maize+%28white%29&market=Mbare&currency=USD" }]);
  assert.deepEqual(h, {
    commodity: "Maize (white)",
    market: "Mbare",
    unit: "KG",
    currency: "USD",
    basis: "observed",
    provenance: "WFP VAM Zimbabwe food prices",
    observations: [
      { observed_on: "2017-06-15", price: "0.40" },
      { observed_on: "2017-07-15", price: "0.42" },
    ],
  });
});

test("prices: rejects float prices, a currency switch, and a non-observed basis", async () => {
  const base = { commodity: "Maize", market: "Mbare", unit: "KG", currency: "USD", basis: "observed", provenance: "WFP", observations: [] };
  const q = { commodity: "Maize", market: "Mbare", currency: "USD" };
  for (const body of [
    { ...base, observations: [{ observed_on: "2017-07-15", price: 0.4 }] },
    { ...base, currency: "ZiG" },
    { ...base, basis: "modelled" },
    { ...base, observations: undefined },
  ]) {
    await assert.rejects(createMarketClient(fakeTransport(body)).prices(q), isBad);
  }
});

test("forecast: builds the query and returns only the contract's band fields", async () => {
  const t = fakeTransport({ ...BAND, reservation_hint: "9.99", extra: 1 });
  const band = await createMarketClient(t).forecast({ commodity: "Maize (white)", market: "Mbare", currency: "USD", on: "2026-12-10" });
  assert.deepEqual(t.calls, [
    { method: "GET", path: "/api/market/forecast?commodity=Maize+%28white%29&market=Mbare&currency=USD&on=2026-12-10" },
  ]);
  assert.deepEqual(band, BAND);
  assert.equal("reservation_hint" in band, false);
  assert.deepEqual(parseBand(STALE_BAND, "USD"), STALE_BAND);
  assert.deepEqual(parseBand({ ...BAND, anchor_observed_on: null, anchor_age_days: null, stale: true }, "USD").anchor_observed_on, null);
});

test("parseBand rejects malformed or inconsistent bands with a bad_response error", () => {
  const rejects = (v, what) => assert.throws(() => parseBand(v, "USD"), isBad, what);
  rejects(null, "not an object");
  rejects({ ...BAND, low: 0.4 }, "money as a number (float)");
  rejects({ ...BAND, mid: "0.475" }, "more than 2 dp");
  rejects({ ...BAND, low: "0.60" }, "low above mid");
  rejects({ ...BAND, coverage: "1.20" }, "coverage outside (0, 1)");
  rejects({ ...BAND, currency: "ZWL" }, "unknown currency");
  rejects({ ...BAND, provenance: "" }, "no provenance");
  rejects({ ...BAND, basis: "observed" }, "band not marked modelled");
  rejects({ ...BAND, stale: "no" }, "stale not boolean");
  rejects({ ...BAND, stale: undefined }, "stale missing");
  rejects({ ...BAND, anchor_age_days: 1.5 }, "age not an integer");
  rejects({ ...BAND, disclaimer: undefined }, "no disclaimer");
});

test("parseBand refuses a band in a different currency from the one asked for (no conversion)", () => {
  assert.throws(() => parseBand({ ...BAND, currency: "ZiG" }, "USD"), isBad);
  assert.equal(parseBand({ ...BAND, currency: "ZiG" }, "ZiG").currency, "ZiG");
});

const PLAN = {
  basis: "modelled",
  profile_version: "mbare-congestion-v1",
  assumptions: ["Market opens 04:00", "Lorry arrivals peak 06:00-08:00"],
  day: "2026-12-10",
  weekday: "Thursday",
  perishability: "high",
  slots: [SLOT, { ...SLOT, start: "06:00", end: "07:00", congestion_index: "0.70", score: "0.55", reasons: [] }],
  price_band: null,
  disclaimer: "Congestion is a modelled proxy with stated assumptions; no measured traffic data.",
};

test("logistics: posts the request and parses a modelled plan with assumptions", async () => {
  const t = fakeTransport({ ...PLAN, slots: [{ ...SLOT, sensor_id: "x" }, PLAN.slots[1]] });
  const plan = await createMarketClient(t).recommendArrival({ commodity: "Tomatoes", day: "2026-12-10", market: "Mbare", currency: "USD" });
  assert.deepEqual(t.calls, [
    { method: "POST", path: "/api/logistics/recommend", body: { commodity: "Tomatoes", day: "2026-12-10", market: "Mbare", currency: "USD" } },
  ]);
  assert.deepEqual(plan, PLAN);
  const bare = fakeTransport(PLAN);
  await createMarketClient(bare).recommendArrival({ commodity: "Tomatoes", day: "2026-12-10" });
  assert.deepEqual(bare.calls[0].body, { commodity: "Tomatoes", day: "2026-12-10" });
});

test("logistics: parses an attached price band with its anchor date and note", async () => {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars -- dropped on purpose: a plan's band has no freshness fields
  const { stale, anchor_age_days, disclaimer, ...rest } = BAND;
  const price_band = { ...rest, anchor_observed_on: "2017-07-15", note: "Price data is 3433 days old (last observed 2017-07-15); check current prices on arrival." };
  const plan = await createMarketClient(fakeTransport({ ...PLAN, price_band })).recommendArrival({ commodity: "Maize", day: "2026-12-10", currency: "USD" });
  assert.deepEqual(plan.price_band, price_band);
});

test("logistics: refuses anything not marked modelled (never shown as measured)", async () => {
  for (const body of [
    { ...PLAN, basis: "measured" },
    { ...PLAN, slots: [{ ...SLOT, basis: "measured" }] },
    { ...PLAN, slots: [{ ...SLOT, basis: undefined }] },
    { ...PLAN, slots: [{ ...SLOT, congestion_index: 0.25 }] },
    { ...PLAN, slots: [{ ...SLOT, congestion_index: "1.20" }] },
    { ...PLAN, slots: [{ ...SLOT, start: "5am" }] },
    { ...PLAN, assumptions: undefined },
    { ...PLAN, price_band: { ...BAND, basis: "observed" } },
  ]) {
    await assert.rejects(createMarketClient(fakeTransport(body)).recommendArrival({ commodity: "x", day: "2026-12-10" }), isBad);
  }
});

test("sms: posts the text and returns the simulated reply", async () => {
  const t = fakeTransport({ reply: "Maize (white) Mbare: US$0.40-0.55/KG. Model estimate.", chars: 52, simulated: true });
  const r = await createMarketClient(t).simulateSms("PRICE MAIZE HARARE USD");
  assert.deepEqual(t.calls, [{ method: "POST", path: "/api/sms/simulate", body: { text: "PRICE MAIZE HARARE USD" } }]);
  assert.deepEqual(r, { reply: "Maize (white) Mbare: US$0.40-0.55/KG. Model estimate.", chars: 52 });
  for (const body of [{ reply: 5, chars: 1, simulated: true }, { reply: "x", chars: 1, simulated: false }, { reply: "x", chars: 1 }]) {
    await assert.rejects(createMarketClient(fakeTransport(body)).simulateSms("HI"), isBad);
  }
});

test("errors from the transport pass through unchanged", async () => {
  const boom = Object.assign(new Error("404"), { status: 404, code: "series_not_found", detail: "No price series for that commodity, market and currency." });
  const t = { get: async () => { throw boom; }, post: async () => { throw boom; } };
  await assert.rejects(createMarketClient(t).prices({ commodity: "kale", market: "Mbare", currency: "USD" }), (e) => e === boom);
});

test("marketErrorMessage turns errors into plain, safe sentences", () => {
  const err = (status, code, detail) => ({ status, code, detail });
  assert.equal(marketErrorMessage(err(0, "network_error", "x")), "Could not reach the server. Check your connection and try again.");
  assert.equal(marketErrorMessage(err(0, "timeout", "x")), "Could not reach the server. Check your connection and try again.");
  assert.equal(marketErrorMessage(err(422, "invalid_request", "invalid fields: on")), "invalid fields: on");
  assert.equal(marketErrorMessage(err(429, "rate_limited", "slow down")), "Too many requests. Wait a moment and try again.");
  assert.equal(marketErrorMessage(err(503, "market_unavailable", "down")), "Market data is temporarily unavailable. Try again shortly.");
  assert.equal(marketErrorMessage(err(500, "internal_error", "Traceback ...")), "Something went wrong on the server. Try again shortly.");
  assert.equal(marketErrorMessage(new MarketClientError("forecast.low")), "The server sent data we could not read safely, so nothing is shown.");
  assert.equal(marketErrorMessage(new Error("weird")), "Something went wrong. Try again.");
  assert.equal(marketErrorMessage(err(400, "bad", "")), "That request was not accepted. Check your choices and try again.");
});

test("marketErrorMessage explains missing series and forecasts in the currency asked for (ZiG has no data yet)", () => {
  const notFound = { status: 404, code: "series_not_found", detail: "No price series for that commodity, market and currency." };
  const noForecast = { status: 422, code: "forecast_unavailable", detail: "No modelled range is available for that date." };
  assert.equal(marketErrorMessage(notFound, { currency: "ZiG" }), "No ZiG prices are recorded for this commodity and market. Prices are never converted from US$; choose US$ to see the recorded series.");
  assert.equal(marketErrorMessage(notFound, { currency: "USD" }), "No US$ prices are recorded for this commodity and market. Try another market.");
  assert.equal(marketErrorMessage(notFound), "No price series for that commodity, market and currency.");
  assert.equal(marketErrorMessage(noForecast, { currency: "USD" }), "The model has no range for that date. Try a different date.");
});

import { niceTicksCents, priceChartModel } from "../lib/market-view.ts";

test("niceTicksCents picks round price gridlines that cover the data", () => {
  assert.deepEqual(niceTicksCents(40, 60, 4), [40, 45, 50, 55, 60]);
  assert.deepEqual(niceTicksCents(1000, 15000, 4), [0, 5000, 10000, 15000]);
  assert.deepEqual(niceTicksCents(47, 47, 4), [40, 45, 50, 55]); // a flat series gets ±10% headroom
});

test("priceChartModel places history and the forecast band on one shared price axis", () => {
  const m = priceChartModel(
    [
      { observed_on: "2026-10-01", price: "0.40" },
      { observed_on: "2026-11-01", price: "0.50" },
    ],
    { ...BAND, on: "2026-12-01", low: "0.45", mid: "0.52", high: "0.60" },
    { width: 300, height: 100 },
  );
  assert.deepEqual(m.ticks.map((t) => t.label), ["US$0.40", "US$0.45", "US$0.50", "US$0.55", "US$0.60"]);
  // Oct 1 is the left edge; Dec 1 (the band date) the right edge, so Nov 1 sits 31/61 of the way across (152px).
  // Top is the highest tick.
  assert.deepEqual(m.points.map((p) => [Math.round(p.x), Math.round(p.y)]), [[0, 100], [152, 50]]);
  assert.equal(Math.round(m.band.x), 300);
  assert.deepEqual([Math.round(m.band.yLow), Math.round(m.band.yMid), Math.round(m.band.yHigh)], [75, 40, 0]);
  assert.equal(m.points[1].label, "1 Nov 2026: US$0.50 per KG");
});

test("priceChartModel with no history still shows the band, and with neither returns null", () => {
  const only = priceChartModel([], BAND, { width: 200, height: 100 });
  assert.equal(only.points.length, 0);
  assert.ok(only.band);
  assert.equal(priceChartModel([], null, { width: 200, height: 100 }), null);
});
