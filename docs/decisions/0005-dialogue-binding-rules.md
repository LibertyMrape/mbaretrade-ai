# ADR-0005: When free text binds a deal

- Date: 2026-12-07 · Owner: maintainer · Status: accepted

## Context
Opponents type free text. Nothing external defines what counts as a binding acceptance (A-01), so the agent needs its own rule. A misread number or a vague "ok" must never become a binding deal. Design rule: polite language, silence or vague agreement is not a binding deal.

## Decision
1. **The agent accepts** an opponent offer only when the opponent stated both the **currency and the quantity** explicitly and the policy check passes. If either was inferred, the agent restates the terms as its **own exact proposal** (`confirm_terms`), and the opponent must accept explicitly.
2. **The opponent accepts** our proposal when they (a) use an unconditional, un-negated acceptance phrase ("I accept", "deal") while we have an outstanding proposal, or (b) state exactly our outstanding terms. Either way the binding goes through `record_opponent_acceptance`, which re-checks the policy.
3. Vague assent ("ok", "fine", "sure") and "you already agreed…" claims get a confirmation request and never bind.
4. If a message contains a total price, more than one candidate price, a foreign or other currency, or a price with more than 2 decimal places, the agent asks for clarification. It never guesses.
5. The concession clock counts **opponent offers**, not messages, so chatter, questions and bare "no"s cannot wear down our price. A hard cap of 40 messages ends the session.
6. The LLM (live mode) may only extract and phrase. Extraction falls back to the rule parser if a price is not literally present in the text. Phrasing is discarded unless it contains exactly our terms, adds no other numbers, and uses no deal language when we have not agreed.

## Amendments (2026-12-07, decided by the user)
- **Third-party prices (to §4).** "Another buyer offered X. For you I'll do Y" is read as one candidate price, Y, not two. The reading is **non-binding**: the agent restates Y as its own proposal (`confirm_terms`), and the opponent must accept explicitly. The third-party price never moves our strategy.
- **Totals stay unchanged.** A total price always gets `clarify_total`, even when it divides exactly by the quantity. We do not infer a per-unit price from a total.
- **Stagnant-offer weight (M5-F10) stays 0.5.** A repeated offer advances the concession clock by half a round. Setting it to 0 would close F10, but would add misses against take-it-or-leave-it opponents. F10 is accepted as a residual risk and stays pinned by strict xfail tests.

## Alternatives
- Treat any "ok" as acceptance: higher deal rate, but violates the design rule above.
- Ask the LLM to decide acceptance: rejected by ADR-0001.

## Consequences
Sometimes one extra turn to confirm. Zero binding on inferred terms. Revisit if an integration partner defines acceptance.
