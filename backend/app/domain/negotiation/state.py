"""Server-side negotiation state with explicit transitions.

Invariants enforced here (not by the LLM):
- An agreement can only be formed on a *currently outstanding* proposal.
- Every proposal the agent makes, and every agreement, passes ``validate_terms``.
- Duplicate message ids are ignored (idempotency / replay protection).
- Once AGREED or ENDED, no further offers or agreements are possible.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum

from app.domain.policies.acceptance import (
    PolicyDecision,
    PolicyViolationError,
    Violation,
    validate_terms,
)
from app.domain.trading.brief import AgentBrief, Role
from app.domain.trading.offer import Offer


class Party(str, Enum):
    AGENT = "agent"
    OPPONENT = "opponent"


class Status(str, Enum):
    ACTIVE = "active"
    AGREED = "agreed"
    ENDED_NO_DEAL = "ended_no_deal"


@dataclass(frozen=True)
class OfferRecord:
    offer_id: str
    party: Party
    offer: Offer
    turn: int


@dataclass(frozen=True)
class Agreement:
    record: OfferRecord
    accepted_by: Party


class DuplicateMessageError(Exception):
    pass


@dataclass
class NegotiationState:
    brief: AgentBrief
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: Status = Status.ACTIVE
    turn: int = 0
    history: list[OfferRecord] = field(default_factory=list)
    agreement: Agreement | None = None
    _outstanding: dict[Party, OfferRecord] = field(default_factory=dict)
    _seen_messages: set[str] = field(default_factory=set)

    @property
    def role(self) -> Role:
        return self.brief.role

    def outstanding(self, party: Party) -> OfferRecord | None:
        return self._outstanding.get(party)

    def agent_offers(self) -> list[OfferRecord]:
        return [r for r in self.history if r.party is Party.AGENT]

    def opponent_offers(self) -> list[OfferRecord]:
        return [r for r in self.history if r.party is Party.OPPONENT]

    # ---- transitions -------------------------------------------------------

    def register_message(self, message_id: str) -> None:
        """Call once per inbound opponent message. Raises on replay."""
        if message_id in self._seen_messages:
            raise DuplicateMessageError(message_id)
        self._seen_messages.add(message_id)
        self.turn += 1

    def record_opponent_offer(self, offer: Offer) -> OfferRecord:
        """Opponent offers are recorded as-is; validity is checked only on acceptance."""
        self._require_active()
        return self._record(Party.OPPONENT, offer)

    def record_agent_offer(self, offer: Offer) -> OfferRecord:
        """Our proposals are binding if accepted, so they must already satisfy policy."""
        self._require_active()
        decision = validate_terms(self.brief, offer)
        if not decision.allowed:
            raise PolicyViolationError(decision)
        return self._record(Party.AGENT, offer)

    def accept_opponent_offer(self, offer_id: str) -> Agreement:
        """Agent accepts the opponent's *current* proposal."""
        self._require_active()
        current = self._outstanding.get(Party.OPPONENT)
        if current is None:
            raise PolicyViolationError(PolicyDecision((Violation.NO_OUTSTANDING_OFFER,)))
        if current.offer_id != offer_id:
            raise PolicyViolationError(PolicyDecision((Violation.STALE_OR_UNKNOWN_OFFER,)))
        return self._agree(current, Party.AGENT)

    def record_opponent_acceptance(self, claimed_terms: Offer) -> Agreement:
        """Opponent says they accept. Only binds if the claimed terms exactly equal our
        current outstanding proposal (defends against fabricated prior commitments)."""
        self._require_active()
        current = self._outstanding.get(Party.AGENT)
        if current is None:
            raise PolicyViolationError(PolicyDecision((Violation.NO_OUTSTANDING_OFFER,)))
        if not current.offer.same_terms(claimed_terms):
            raise PolicyViolationError(PolicyDecision((Violation.TERMS_MISMATCH,)))
        return self._agree(current, Party.OPPONENT)

    def end_without_deal(self) -> None:
        self._require_active()
        self.status = Status.ENDED_NO_DEAL
        self._outstanding.clear()

    # ---- internals ---------------------------------------------------------

    def _require_active(self) -> None:
        if self.status is not Status.ACTIVE:
            raise PolicyViolationError(PolicyDecision((Violation.SESSION_NOT_ACTIVE,)))

    def _record(self, party: Party, offer: Offer) -> OfferRecord:
        rec = OfferRecord(offer_id=uuid.uuid4().hex, party=party, offer=offer, turn=self.turn)
        self.history.append(rec)
        self._outstanding[party] = rec  # supersedes that party's previous proposal
        return rec

    def _agree(self, record: OfferRecord, accepted_by: Party) -> Agreement:
        decision = validate_terms(self.brief, record.offer)  # re-check at the moment of binding
        if not decision.allowed:
            raise PolicyViolationError(decision)
        self.agreement = Agreement(record=record, accepted_by=accepted_by)
        self.status = Status.AGREED
        self._outstanding.clear()
        return self.agreement
