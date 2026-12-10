# ADR-0003: No currency conversion in binding decisions

- Date: 2026-12-07. Owner: maintainer. Status: accepted.

**Context.** The demo briefs show an illustrative reference rate (USD 1 = ZiG 27), but cross-currency deals are not part of the product.

**Decision.** Every brief trades in exactly its own currency. An offer in the other currency is never accepted or compared against the limit. The agent asks for clarification in the brief currency. The rate may later be used *only* to understand the opponent (for example, to recognise that "USD 7" is roughly ZiG 185), never to authorise a deal.

**Consequences.** Some conversations take one extra turn. Conversion rounding can never cause a violation.
