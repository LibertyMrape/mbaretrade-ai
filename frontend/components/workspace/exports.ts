// Exports built only from the public SessionView the API returned.

import { formatMoney } from "@/lib/money";
import type { SessionView, Terms } from "@/lib/types";
import { yourSideLabel } from "./labels";

/** Plain-text summary of the agreed terms. Public API fields only. */
export function termsText(view: SessionView, t: Terms): string {
  return [
    `Deal agreed: ${view.scenario.item}`,
    `Unit price: ${formatMoney(t.unit_price, t.currency)} per ${t.unit}`,
    `Quantity: ${t.quantity}`,
    `Total: ${formatMoney(t.total, t.currency)}`,
    `Session: ${view.session_id}`,
  ].join("\n");
}

/** Transcript as plain text. Contains only what the API returned; opponent text is copied verbatim. */
function transcriptText(view: SessionView): string {
  const lines = [
    `MbareTrade AI negotiation transcript`,
    `Stall: ${view.scenario.item}, per ${view.scenario.unit}, in ${view.scenario.currency}`,
    `Your side: ${yourSideLabel(view.agent_role)}`,
    `Session: ${view.session_id}`,
    `Outcome: ${view.status === "agreed" ? "deal agreed" : view.status === "ended_no_deal" ? "no deal" : "in progress"}`,
    "",
  ];
  view.transcript.forEach((e, i) => {
    lines.push(`[${i + 1}] ${e.at} ${e.speaker === "agent" ? "Agent" : "You"}${e.action ? ` (${e.action})` : ""}`);
    lines.push(e.text);
    if (e.terms) {
      lines.push(
        `  Terms: ${formatMoney(e.terms.unit_price, e.terms.currency)} per ${e.terms.unit}, quantity ${e.terms.quantity}, total ${formatMoney(e.terms.total, e.terms.currency)}`,
      );
    }
    lines.push("");
  });
  if (view.agreement) lines.push(termsText(view, view.agreement));
  return lines.join("\n");
}

function saveFile(name: string, body: string, type: string) {
  const url = URL.createObjectURL(new Blob([body], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

const baseName = (view: SessionView) => `mbaretrade-${view.scenario.id}-${view.session_id.slice(0, 8)}`;

export function downloadTranscriptText(view: SessionView) {
  saveFile(`${baseName(view)}.txt`, transcriptText(view), "text/plain;charset=utf-8");
}

/** The SessionView exactly as the API returned it (public fields only), for technical review. */
export function downloadTranscriptJson(view: SessionView) {
  saveFile(`${baseName(view)}.json`, JSON.stringify(view, null, 2), "application/json");
}

