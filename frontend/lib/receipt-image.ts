// Pure SVG generator for high-resolution MbareTrade AI Deal Receipt images (.png via Canvas).
// Strictly public API fields only (SessionView + Terms); never touches private limits.
// Zero browser/React imports so Node unit tests can import directly.

export const RECEIPT_WIDTH = 1080;
export const RECEIPT_HEIGHT = 1360;

export interface ReceiptImageLabels {
  appName: string;
  subtitle: string;
  verifiedStamp: string;
  unitPrice: string;
  perUnitLine: string;
  quantity: string;
  total: string;
  currency: string;
  marketGuide: string;
  agreedAt: string;
  reference: string;
  bindingFooter: string;
}

export interface ReceiptImageData {
  theme: "light" | "dark";
  item: string;
  sideLabel: string;
  scenarioId: string;
  sessionId: string;
  currencySymbol: string;
  unitPriceGrouped: string;
  unit: string;
  quantity: number;
  totalFormatted: string;
  currency: string;
  marketRangeFormatted: string;
  agreedAtFormatted: string;
  labels: ReceiptImageLabels;
}

/** Strict XML text/attribute escaping so no user or scenario text can ever inject markup. */
export function escapeSvgText(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Short human-readable receipt reference derived strictly from the public session ID. */
export function receiptRefCode(sessionId: string): string {
  const clean = sessionId.replace(/[^a-zA-Z0-9]/g, "").slice(0, 8).toUpperCase() || "00000000";
  return `MBT-${clean}`;
}

/** Safe PNG download filename. */
export function receiptFilename(scenarioId: string, sessionId: string): string {
  const sc = scenarioId.replace(/[^a-zA-Z0-9_-]/g, "") || "deal";
  const sid = sessionId.replace(/[^a-zA-Z0-9]/g, "").slice(0, 8) || "receipt";
  return `mbaretrade-receipt-${sc}-${sid}.png`;
}

/** Deterministic visual reference barcode bars derived from sessionId characters. */
export function buildReceiptBarcodeBars(sessionId: string, maxWidth = 852): Array<{ x: number; w: number }> {
  const seed = (sessionId.replace(/[^a-zA-Z0-9]/g, "") || "MBARETRADE").toUpperCase();
  const bars: Array<{ x: number; w: number }> = [];
  let x = 0;
  let i = 0;
  while (x + 12 < maxWidth) {
    const code = seed.charCodeAt(i % seed.length) + i * 17;
    const barW = [3, 6, 4, 8, 3, 5, 7, 4][code % 8];
    const gapW = [4, 6, 5, 8, 4, 7][Math.floor(code / 3) % 6];
    if (x + barW > maxWidth) break;
    bars.push({ x, w: barW });
    x += barW + gapW;
    i += 1;
  }
  return bars;
}

function truncateText(text: string, maxChars: number): string {
  if (text.length <= maxChars) return text;
  return `${text.slice(0, Math.max(1, maxChars - 1))}…`;
}

/**
 * Render a self-contained, studio-grade 1080x1360 SVG receipt in MbareTrade AI's design system.
 * Designed to be rasterized cleanly onto an HTML5 Canvas as a sharp PNG image.
 */
export function buildDealReceiptSvg(data: ReceiptImageData): string {
  const isDark = data.theme === "dark";
  const p = isDark
    ? {
        bgOuter: "#040D26",
        bgGlow: "#14E0A1",
        glowOpacity: "0.14",
        gridStroke: "#FFFFFF",
        gridOpacity: "0.05",
        cardBg: "#0A1A45",
        cardBorder: "#1E2D5A",
        heroBg: "#0C2F3A",
        heroBorder: "#14E0A1",
        heroBorderOpacity: "0.28",
        ink: "#E8EEF9",
        muted: "#A7B3CB",
        divider: "#1E2D5A",
        pillBg: "#14E0A1",
        pillInk: "#04122E",
        roleBg: "#13285F",
        roleInk: "#9DB7FF",
        totalAccent: "#14E0A1",
        barcode: "#9DB7FF",
        barcodeOpacity: "0.42",
        notchBg: "#040D26",
      }
    : {
        bgOuter: "#EEF2F7",
        bgGlow: "#072C88",
        glowOpacity: "0.10",
        gridStroke: "#072C88",
        gridOpacity: "0.05",
        cardBg: "#FFFFFF",
        cardBorder: "#DCE2EC",
        heroBg: "#E3FAF2",
        heroBorder: "#14E0A1",
        heroBorderOpacity: "0.55",
        ink: "#0B1B3F",
        muted: "#4B5876",
        divider: "#DCE2EC",
        pillBg: "#14E0A1",
        pillInk: "#0B1B3F",
        roleBg: "#E8EEF9",
        roleInk: "#072C88",
        totalAccent: "#04694C",
        barcode: "#072C88",
        barcodeOpacity: "0.35",
        notchBg: "#EEF2F7",
      };

  const ref = receiptRefCode(data.sessionId);
  const bars = buildReceiptBarcodeBars(data.sessionId, 820);
  const esc = escapeSvgText;

  const itemTitle = esc(truncateText(data.item, 28));
  const rawSide = truncateText(data.sideLabel, 24);
  const sideBadge = esc(rawSide);
  const stampText = esc(truncateText(data.labels.verifiedStamp, 18));
  const priceText = `${esc(data.currencySymbol)}${esc(data.unitPriceGrouped)}`;
  const priceFontSize = priceText.length > 13 ? 72 : priceText.length > 10 ? 84 : 96;
  const qtyText = `${data.quantity} × ${data.unit}`;

  const rows: Array<{ label: string; value: string; highlight?: boolean; mono?: boolean }> = [
    { label: data.labels.quantity, value: qtyText },
    { label: data.labels.total, value: data.totalFormatted, highlight: true },
    { label: data.labels.currency, value: data.currency },
    { label: data.labels.marketGuide, value: data.marketRangeFormatted },
    { label: data.labels.agreedAt, value: data.agreedAtFormatted },
    { label: data.labels.reference, value: ref, mono: true },
  ];

  const rowsSvg = rows
    .map((row, idx) => {
      const y = 768 + idx * 64;
      const lineSvg =
        idx < rows.length - 1
          ? `<line x1="128" y1="${y + 22}" x2="952" y2="${y + 22}" stroke="${p.divider}" stroke-width="1.5" />`
          : "";
      const valFill = row.highlight ? p.totalAccent : p.ink;
      const valSize = row.highlight ? 32 : 26;
      const valWeight = row.highlight ? 700 : 600;
      const fontFamily = row.mono
        ? "'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace"
        : "Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif";
      return `
        <text x="128" y="${y}" fill="${p.muted}" font-size="24" font-weight="500" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(row.label)}</text>
        <text x="952" y="${y}" text-anchor="end" fill="${valFill}" font-size="${valSize}" font-weight="${valWeight}" font-family="${fontFamily}">${esc(truncateText(row.value, 36))}</text>
        ${lineSvg}
      `;
    })
    .join("");

  const barcodeSvg = bars
    .map(
      (b) =>
        `<rect x="${130 + b.x}" y="1146" width="${b.w}" height="46" rx="1.5" fill="${p.barcode}" fill-opacity="${p.barcodeOpacity}" />`,
    )
    .join("");

  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${RECEIPT_WIDTH}" height="${RECEIPT_HEIGHT}" viewBox="0 0 ${RECEIPT_WIDTH} ${RECEIPT_HEIGHT}">
  <defs>
    <linearGradient id="ribbon" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#072C88" />
      <stop offset="50%" stop-color="#14E0A1" />
      <stop offset="100%" stop-color="#072C88" />
    </linearGradient>
    <radialGradient id="topGlow" cx="50%" cy="0%" r="70%">
      <stop offset="0%" stop-color="${p.bgGlow}" stop-opacity="${p.glowOpacity}" />
      <stop offset="100%" stop-color="${p.bgGlow}" stop-opacity="0" />
    </radialGradient>
    <pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
      <path d="M 48 0 L 0 0 0 48" fill="none" stroke="${p.gridStroke}" stroke-opacity="${p.gridOpacity}" stroke-width="1" />
    </pattern>
    <filter id="cardShadow" x="-5%" y="-5%" width="110%" height="110%">
      <feDropShadow dx="0" dy="18" stdDeviation="24" flood-color="#040D26" flood-opacity="${isDark ? "0.45" : "0.10"}" />
    </filter>
  </defs>

  <!-- Outer canvas background -->
  <rect width="${RECEIPT_WIDTH}" height="${RECEIPT_HEIGHT}" fill="${p.bgOuter}" />
  <rect width="${RECEIPT_WIDTH}" height="${RECEIPT_HEIGHT}" fill="url(#grid)" />
  <rect width="${RECEIPT_WIDTH}" height="680" fill="url(#topGlow)" />

  <!-- Main receipt card -->
  <g filter="url(#cardShadow)">
    <rect x="68" y="64" width="944" height="1232" rx="32" fill="${p.cardBg}" stroke="${p.cardBorder}" stroke-width="2" />
  </g>

  <!-- Top accent ribbon clipped inside card top -->
  <clipPath id="cardClip">
    <rect x="68" y="64" width="944" height="1232" rx="32" />
  </clipPath>
  <rect x="68" y="64" width="944" height="10" fill="url(#ribbon)" clip-path="url(#cardClip)" />

  <!-- Brand Header -->
  <g transform="translate(128, 124)">
    <rect width="58" height="58" rx="14" fill="#072C88" />
    <path d="M14 38 L25 27 L33 33 L44 20" stroke="#14E0A1" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none" />
    <text x="78" y="27" fill="${p.ink}" font-size="30" font-weight="700" letter-spacing="-0.5" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(data.labels.appName)}</text>
    <text x="78" y="54" fill="${p.muted}" font-size="20" font-weight="500" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(truncateText(data.labels.subtitle, 42))}</text>
  </g>

  <!-- Verified Mint Stamp -->
  <g transform="translate(712, 128)">
    <rect width="240" height="50" rx="25" fill="${p.pillBg}" />
    <path d="M24 25 L31 32 L44 18" stroke="${p.pillInk}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" fill="none" />
    <text x="58" y="32" fill="${p.pillInk}" font-size="19" font-weight="800" letter-spacing="1.2" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${stampText}</text>
  </g>

  <!-- Produce Name & Role Pill -->
  <text x="128" y="266" fill="${p.ink}" font-size="44" font-weight="700" letter-spacing="-0.8" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${itemTitle}</text>
  <g transform="translate(128, 286)">
    <rect width="${Math.min(340, Math.max(150, rawSide.length * 14 + 44))}" height="40" rx="20" fill="${p.roleBg}" />
    <text x="22" y="27" fill="${p.roleInk}" font-size="20" font-weight="600" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${sideBadge}</text>
  </g>

  <!-- Hero Unit Price Panel -->
  <rect x="128" y="360" width="824" height="270" rx="24" fill="${p.heroBg}" stroke="${p.heroBorder}" stroke-opacity="${p.heroBorderOpacity}" stroke-width="2" />
  <text x="172" y="420" fill="${p.muted}" font-size="24" font-weight="600" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(data.labels.unitPrice)}</text>
  <text x="172" y="532" fill="${p.ink}" font-size="${priceFontSize}" font-weight="800" letter-spacing="-2" font-family="'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace">${priceText}</text>
  <text x="172" y="590" fill="${p.muted}" font-size="26" font-weight="500" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(truncateText(data.labels.perUnitLine, 44))}</text>

  <!-- Perforated Market-Slip Divider with Left/Right Ticket Notches -->
  <line x1="112" y1="686" x2="968" y2="686" stroke="${p.divider}" stroke-width="2.5" stroke-dasharray="10 10" />
  <circle cx="68" cy="686" r="24" fill="${p.notchBg}" stroke="${p.cardBorder}" stroke-width="2" />
  <circle cx="1012" cy="686" r="24" fill="${p.notchBg}" stroke="${p.cardBorder}" stroke-width="2" />
  <!-- Mask notch outer strokes cleanly -->
  <rect x="40" y="658" width="28" height="56" fill="${p.notchBg}" />
  <rect x="1012" y="658" width="28" height="56" fill="${p.notchBg}" />

  <!-- Ledger Terms Rows -->
  ${rowsSvg}

  <!-- Deterministic Reference Barcode & Binding Footer -->
  ${barcodeSvg}
  <text x="540" y="1224" text-anchor="middle" fill="${p.muted}" font-size="18" font-weight="600" letter-spacing="1.5" font-family="'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace">${esc(data.sessionId)}</text>
  <text x="540" y="1264" text-anchor="middle" fill="${p.muted}" font-size="18" font-weight="500" font-family="Inter, ui-sans-serif, system-ui, 'Segoe UI', sans-serif">${esc(truncateText(data.labels.bindingFooter, 76))}</text>
</svg>`;
}
