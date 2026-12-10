import assert from "node:assert/strict";
import test from "node:test";
import {
  buildDealReceiptSvg,
  buildReceiptBarcodeBars,
  escapeSvgText,
  RECEIPT_HEIGHT,
  RECEIPT_WIDTH,
  receiptFilename,
  receiptRefCode,
} from "../lib/receipt-image.ts";

const SAMPLE_DATA = {
  theme: "dark",
  item: "Onions",
  sideLabel: "You buy",
  scenarioId: "MB06",
  sessionId: "fa02ad9098a2bf4d661167ea6309e4fb",
  currencySymbol: "US$",
  unitPriceGrouped: "150.00",
  unit: "10 kg pocket",
  quantity: 17,
  totalFormatted: "US$2,550.00",
  currency: "USD",
  marketRangeFormatted: "US$6.00 – US$10.00",
  agreedAtFormatted: "Dec 08, 2026, 06:30 PM",
  labels: {
    appName: "MbareTrade AI",
    subtitle: "Mbare Musika Trade Receipt · Harare",
    verifiedStamp: "DEAL AGREED",
    unitPrice: "Unit price",
    perUnitLine: "per 10 kg pocket",
    quantity: "Quantity",
    total: "Total",
    currency: "Currency",
    marketGuide: "Market guide",
    agreedAt: "Agreed at",
    reference: "Reference",
    bindingFooter: "Binding terms recorded by MbareTrade AI · USD & ZiG never mixed",
  },
};

test("receiptRefCode and receiptFilename sanitize and format cleanly", () => {
  assert.equal(receiptRefCode("fa02ad9098a2bf4d661167ea6309e4fb"), "MBT-FA02AD90");
  assert.equal(receiptFilename("MB06", "fa02ad9098a2bf4d661167ea6309e4fb"), "mbaretrade-receipt-MB06-fa02ad90.png");
  assert.equal(receiptFilename("../bad", "!!"), "mbaretrade-receipt-bad-receipt.png");
});

test("buildReceiptBarcodeBars is deterministic and fits within maxWidth", () => {
  const a = buildReceiptBarcodeBars("fa02ad9098a2bf4d661167ea6309e4fb", 820);
  const b = buildReceiptBarcodeBars("fa02ad9098a2bf4d661167ea6309e4fb", 820);
  assert.deepEqual(a, b);
  assert.ok(a.length > 30);
  for (const bar of a) {
    assert.ok(bar.x + bar.w <= 820);
  }
});

test("buildDealReceiptSvg renders valid SVG with exact deal terms in light and dark themes", () => {
  for (const theme of ["dark", "light"]) {
    const svg = buildDealReceiptSvg({ ...SAMPLE_DATA, theme });
    assert.ok(svg.startsWith('<?xml version="1.0" encoding="UTF-8"?>'));
    assert.ok(svg.includes(`width="${RECEIPT_WIDTH}" height="${RECEIPT_HEIGHT}"`));
    assert.ok(svg.includes("Onions"));
    assert.ok(svg.includes("US$150.00"));
    assert.ok(svg.includes("17 × 10 kg pocket"));
    assert.ok(svg.includes("US$2,550.00"));
    assert.ok(svg.includes("MBT-FA02AD90"));
    assert.ok(svg.includes("DEAL AGREED"));
  }
});

test("buildDealReceiptSvg escapes XML special characters without double-escaping", () => {
  assert.equal(escapeSvgText(`<script>"A & B"</script>`), "&lt;script&gt;&quot;A &amp; B&quot;&lt;/script&gt;");
  const svg = buildDealReceiptSvg({
    ...SAMPLE_DATA,
    item: `Beans & Peas <script>`,
    unit: `10 kg & bag`,
  });
  assert.ok(!svg.includes("<script>"));
  assert.ok(svg.includes("Beans &amp; Peas &lt;script&gt;"));
  assert.ok(svg.includes("17 × 10 kg &amp; bag"));
  assert.ok(!svg.includes("&amp;amp;"));
});
