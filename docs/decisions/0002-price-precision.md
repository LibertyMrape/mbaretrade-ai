# ADR-0002: Prices are Decimal with at most 2 dp; finer precision is rejected

- Date: 2026-12-07. Owner: Backend & Domain. Status: accepted.

**Decision.** Parse prices with `to_price`: str, int or Decimal only (floats rejected), finite, > 0, ≤ 2 dp after normalisation, quantised to cents. A value like 13.445 is rejected, which leads to a clarification. It is never rounded.

**Why.** Rounding 13.445 to 13.44 would let a buyer with limit 13.44 "accept" an offer that is actually above the limit. Rejecting cannot cross the boundary.

**Consequences.** If an integration partner defines a rounding convention, revisit this ADR and the `test_to_price_rejects` cases.
