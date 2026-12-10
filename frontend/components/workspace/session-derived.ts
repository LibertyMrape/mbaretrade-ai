// Pure helpers that derive display state from a public SessionView. No hidden data exists here.

import type { SessionView, Terms } from "../../lib/types";

/** Last priced terms a side put in the transcript (public data). */
function lastTranscriptTerms(view: SessionView, speaker: "agent" | "opponent"): Terms | null {
  for (let i = view.transcript.length - 1; i >= 0; i--) {
    const e = view.transcript[i];
    if (e.speaker === speaker && e.terms) return e.terms;
  }
  return null;
}

/**
 * Standing offers. While active, current_offers is the authority. Once closed the server may
 * clear it, so fall back to the last priced turn each side actually made.
 */
export function standingOffers(view: SessionView): { agent: Terms | null; you: Terms | null } {
  const active = view.status === "active";
  return {
    agent: view.current_offers.agent ?? (active ? null : lastTranscriptTerms(view, "agent")),
    you: view.current_offers.opponent ?? (active ? null : lastTranscriptTerms(view, "opponent")),
  };
}

// Negations in English, chiShona, and isiNdebele so walk-aways and refusals never trigger the confirmation dialog.
const NEGATED =
  /\b(?:(?:no|not|don'?t|do\s+not|won'?t|can'?t|cannot|never)\s+(?:a\s+)?(?:deal|accept|agree)|handibvumi|hatibvumi|handisati|hatisati|handina|hatina|handisi|haisi|handidi|kwete|aiwa|hapana|hakuna|hazviite|angivumi|asivumi|kangivumi|kasivumi|angivumanga|angifuni|angikabi|asikabi|angitshongo|angishongo|hatshi|hayi|cha|akula|akuladili|alikho|akukho)\b/i;

// Questions and conditional clauses are not binding acceptances.
const QUESTION = /\?|\b(?:here|yini|na|rini|nini)\b/i;
const CONDITIONAL = /\b(?:if|unless|only\s+if|provided|kana|nxa|uma)\b/i;

// Acceptance phrases in English, chiShona, and isiNdebele so the Confirm Deal modal protects users in all three languages.
const ACCEPTS =
  /\b(?:i\s+accept|we\s+accept|accept(?:ed)?|agreed|deal|it'?s\s+a\s+deal|done\s+deal|sold|confirm(?:ed)?|ndinobvuma|ndabvuma|tinobvuma|tabvuma|tabvumirana|dhiri|ndatenga|ndatengesa|tawirirana|ndawirirana|zvaita|ngiyavuma|ngivumile|siyavuma|sivumile|i?dili|ngiyathenga|ngithengile|ngithengisile|sivumelene|ngivumelene)\b/i;

/**
 * Would this message read as accepting the agent's offer? Used only to ask the user to confirm
 * before sending. The backend stays the authority on what binds.
 */
export function looksLikeAcceptance(text: string): boolean {
  const t = text.trim();
  if (!t || NEGATED.test(t) || QUESTION.test(t) || CONDITIONAL.test(t)) return false;
  return ACCEPTS.test(t);
}
