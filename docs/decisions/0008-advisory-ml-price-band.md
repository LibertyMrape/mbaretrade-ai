# ADR-0008 (proposed): ML fair-price band as an advisory input; the reservation guard stays final

- Date: 2026-12-08. Author: Backend. Owner: maintainer. **Status: Proposed.**
- **Needs independent review** (AGENTS.md: a change that touches how prices reach a negotiation).
- Numbering clash: `0008-ml-advisory-smart-agriculture-and-smart-city.md` (Status: Accepted, `/api/ml/*`) already exists. It was not written by Backend. The Orchestrator should renumber one of the two.
- Related: ADR-0001 (deterministic core), ADR-0002 (price precision), ADR-0003 (no currency conversion), `backend/app/market/contracts.py` (frozen).

## Context
The Data/ML layer (`app/market/`) turns public WFP Zimbabwe retail prices into a `FairPriceBand` (low/mid/high, nominal coverage, model version, provenance). We want three things from it:
- use it in negotiation as an opening-anchor hint;
- show it to farmers through the web UI and a simulated SMS channel;
- use it as price context in a smart-city arrival planner.

The risk is that a model output, which can be wrong or stale, moves a binding price across the reservation limit, or that the advisory path leaks the limit.

## Decision
1. **Advice from public inputs only.** `app.advisory.advise(public: PublicBrief, band: FairPriceBand) -> Advice`.
   - No parameter can carry the reservation price.
   - It refuses a private `AgentBrief` (`TypeError`).
   - No file under `app/advisory/` mentions `reveal_to_policy`, `ReservationPrice`, `.reservation` or `app.domain.policies`. A test enforces this.
2. **Anchor rule.** A buyer is advised to open at `band.low` and a seller at `band.high`.
   - The value is scaled when the brief unit is a pack of the band unit (`50 kg bag` vs `kg`, `2-litre bottle` vs `L`). This scales quantity only; it is not a currency conversion.
   - Rounding goes to the cent in our favour (buyer floor, seller ceiling), with a minimum of 0.01.
   - A band in another currency or an incomparable unit gives no anchor (`applicable = false`). There is no conversion (ADR-0003).
3. **Suggestion only, ambition only.** `app.advisory.negotiation.AdvisedEngine` changes only the opening offer.
   - Advice is used only when it is **more ambitious** than the strategy's own anchor (lower for a buyer, higher for a seller). It can never weaken the opening toward the limit.
   - The advised offer still goes through `NegotiationEngine._apply` → `record_agent_offer` → `validate_terms`. If policy refuses it, the engine's own safe fallback applies.
   - Concessions and acceptances are the unchanged strategy and policy.
   - `domain/policies/**` and `negotiation/state.py` are **not modified**.
4. **Labelling.** Every advisory or band output carries `basis: "modelled"`, the model version and the provenance.
   - Observed prices carry `basis: "observed"`.
   - The logistics congestion proxy is `basis: "modelled"`, with its assumptions listed in `backend/app/logistics/congestion_profile.json`. It is never presented as measured.
5. **Freshness.** A band is anchored on the series' last observation, and some WFP series end years ago (USD at Mbare ends in July 2017).
   - The API exposes `anchor_observed_on`, `anchor_age_days` and `stale` (more than 45 days).
   - The arrival planner flags stale data instead of quoting it.

## Evidence (tests)
- `tests/unit/advisory/test_no_reservation_input.py`:
  - signature and type hints;
  - no reservation-like field on inputs or outputs;
  - `AgentBrief` refused;
  - `reveal_to_policy` tripwire;
  - static source scan.
- `tests/unit/advisory/test_advised_negotiation_guard.py` runs end to end through the real engine, state machine and policy for buyer and seller.
  - Bands: far below, normal, on the limit, one cent either side, far above.
  - Opponent prices: just inside, exact, and just outside the limit.
  - Results:
    - Every agent proposal stays inside the limit.
    - Just-inside and exact offers bind at that price.
    - Just-outside offers never bind.
    - Accepting our advised opening binds only inside the limit.
    - A forged acceptance of an out-of-limit price is refused.

## Alternatives considered
- **Let the band set the concession target.** Rejected: it brings model error into how close we go to the limit.
- **Clamp the advice against the limit inside advisory.** Rejected: advisory would have to read the limit. Today the "ambition only" comparison uses only the strategy's public opening price.
- **Convert a USD band for a ZiG brief.** Rejected by ADR-0003.

## Consequences
- The guard cannot be weakened by any band, because advice only ever moves the anchor away from the limit and policy still validates.
- A mis-calibrated or adversarial band can make the opening extreme (for example a buyer opening at 0.01). That is safe, but it may lower the agreement rate. It needs evaluation before `AdvisedEngine` is wired into live sessions (`api/sessions.py` and the dialogue agent are not changed by this ADR).
- Stale WFP series (2017 for USD at Mbare) make the band weak evidence for today's prices. The UI must show `anchor_observed_on`.
