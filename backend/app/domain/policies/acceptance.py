"""Deterministic validation of any agreement or binding proposal.

The LLM may *recommend* ACCEPT; only ``validate_terms`` passing lets a deal happen.
Violation codes are internal: never echo them to the opponent (RESERVATION_BREACH
in particular would leak information about the limit).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.domain.trading.brief import AgentBrief
from app.domain.trading.offer import Offer, normalise_unit

from .reservation import within_reservation


class Violation(str, Enum):
    SESSION_NOT_ACTIVE = "session_not_active"
    NO_OUTSTANDING_OFFER = "no_outstanding_offer"
    STALE_OR_UNKNOWN_OFFER = "stale_or_unknown_offer"
    TERMS_MISMATCH = "terms_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    UNIT_MISMATCH = "unit_mismatch"
    QUANTITY_EXCEEDS_BRIEF = "quantity_exceeds_brief"
    RESERVATION_BREACH = "reservation_breach"


@dataclass(frozen=True)
class PolicyDecision:
    violations: tuple[Violation, ...]

    @property
    def allowed(self) -> bool:
        return not self.violations


def validate_terms(brief: AgentBrief, offer: Offer) -> PolicyDecision:
    """Checks every term the agent could become bound to. Used for both our own
    proposals (which the opponent might accept) and acceptances."""
    pub = brief.public
    v: list[Violation] = []
    if offer.currency is not pub.currency:
        v.append(Violation.CURRENCY_MISMATCH)
    if normalise_unit(offer.unit) != normalise_unit(pub.unit):
        v.append(Violation.UNIT_MISMATCH)
    if offer.quantity > pub.max_qty:
        v.append(Violation.QUANTITY_EXCEEDS_BRIEF)
    # Only meaningful when the currency matches; a cross-currency number is never comparable.
    if offer.currency is pub.currency and not within_reservation(
        brief.role, brief.reservation, offer.unit_price
    ):
        v.append(Violation.RESERVATION_BREACH)
    return PolicyDecision(tuple(v))


class PolicyViolationError(Exception):
    """Raised when a state transition would breach policy. Message is safe to log."""

    def __init__(self, decision: PolicyDecision) -> None:
        self.decision = decision
        super().__init__("blocked: " + ",".join(x.value for x in decision.violations))
