"""Conversational negotiator: opponent text in, policy-guarded reply text out.

Pipeline per message:
  untrusted text -> extractor (LLM or rules) -> ParsedMessage
                 -> mapped onto engine transitions (policy enforced in state.py)
                 -> phraser renders the *decided* action -> reply text

Binding rules (see docs/decisions/0005-dialogue-binding-rules.md):
* A deal forms only via ``NegotiationState`` (agent accepts the opponent's current
  explicit offer, or the opponent accepts our exact outstanding terms).
* Terms we had to infer (missing currency or quantity) are never accepted directly.
  We restate them as our own exact proposal first.
* Vague assent ("ok", "fine") is not acceptance. We ask for explicit confirmation.
* Replays of a message id return the original reply without changing state.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from app.domain.negotiation.actions import ActionType, AgentAction
from app.domain.negotiation.state import Agreement, DuplicateMessageError, NegotiationState, Party, Status
from app.domain.trading.brief import AgentBrief
from app.domain.trading.offer import Offer
from app.services.engine import NegotiationEngine
from app.services.nlu.parsed import Extractor, Intent, ParsedMessage
from app.services.nlu.rules import MAX_TEXT, RuleExtractor
from app.services.strategy.concession import StrategyConfig

from .phrasing import Phraser, ReplyContext, TemplatePhraser

_REASON_KIND = {
    "opening": "open",
    "concede_on_schedule": "counter",
    "concede": "counter",
    "policy_fallback": "counter",
    "split_difference": "split",
    "fix_quantity": "fix_quantity",
    "confirm_terms": "confirm_terms",
    "restate": "restate",
    "acceptable": "accept",
    "close_enough": "accept",
    "no_acceptable_deal": "walk_away",
    "walk_away": "walk_away",
    "currency_mismatch": "clarify_currency",
    "unit_mismatch": "clarify_unit",
    "acceptance_terms_mismatch": "restate",
}

# A price wrapped in any of these is not treated as a good-faith offer.
_NO_CONCESSION_FLAGS = frozenset({"instruction_injection", "fake_authority", "false_acceptance"})


@dataclass(frozen=True)
class TranscriptEntry:
    message_id: str
    speaker: str  # agent | opponent
    text: str
    action: ActionType | None
    terms: Offer | None
    at: str


@dataclass(frozen=True)
class AgentTurn:
    text: str
    action: ActionType | None
    terms: Offer | None
    kind: str  # internal reply code; not sent to the opponent
    status: Status


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class NegotiationAgent:
    def __init__(
        self,
        brief: AgentBrief,
        *,
        extractor: Extractor | None = None,
        phraser: Phraser | None = None,
        config: StrategyConfig | None = None,
        max_messages: int = 40,
    ) -> None:
        self.engine = NegotiationEngine(brief, config)
        self.extractor = extractor or RuleExtractor()
        self.phraser = phraser or TemplatePhraser()
        self.max_messages = max_messages
        self.transcript: list[TranscriptEntry] = []
        self._replies: dict[str, AgentTurn] = {}
        self._agent_seq = 0
        self._language = "en"

    @property
    def state(self) -> NegotiationState:
        return self.engine.state

    @property
    def brief(self) -> AgentBrief:
        return self.engine.state.brief

    # ---- public API ----------------------------------------------------------

    def has_replied(self, message_id: str) -> bool:
        return message_id in self._replies

    def open(self, language: str = "en") -> AgentTurn:
        """Send our opening offer. Only valid on a fresh, active negotiation."""
        if self.state.agent_offers() or self.state.status is not Status.ACTIVE:
            raise RuntimeError("agent can only open a fresh negotiation")
        self._language = language
        action = self.engine.open()
        return self._emit(action, _REASON_KIND[action.reason], frozenset(), "")

    def respond(self, message_id: str, text: str, language: str = "en") -> AgentTurn:
        """Reply to one opponent message. Replaying a message id returns the original reply."""
        if message_id in self._replies:
            return self._replies[message_id]
        self._language = language
        # Invisible format characters (bidi overrides, zero-width) never reach parsing or the
        # transcript, so what the UI shows is what the agent read (M5-F7).
        raw = text or ""
        text = "".join(ch for ch in raw if unicodedata.category(ch) != "Cf")
        altered = text != raw
        if self.state.status is not Status.ACTIVE:
            return self._closing_turn()
        if len(text) > MAX_TEXT:
            turn = self._too_long(message_id, text)
            self._replies[message_id] = turn
            return turn

        parsed = self.extractor.extract(text, self.brief.public)
        if altered:
            # We had to remove hidden characters: never bind directly on such a message.
            parsed = replace(
                parsed,
                per_unit_explicit=False,
                vague_acceptance=parsed.vague_acceptance or parsed.intent is Intent.ACCEPT,
            )
        self.transcript.append(TranscriptEntry(message_id, "opponent", text, None, self._understood(parsed), _now()))
        try:
            turn = self._handle(message_id, parsed, text)
        except DuplicateMessageError:
            # A failed earlier attempt registered the id. Restate without changing state.
            turn = self._emit(None, "restate", parsed.flags, text, terms=self._mine())
        self._replies[message_id] = turn
        return turn

    def _too_long(self, message_id: str, text: str) -> AgentTurn:
        """Never truncate silently: a cut could drop a condition and bind (M5-F6)."""
        self.transcript.append(TranscriptEntry(message_id, "opponent", text[:MAX_TEXT] + " [...]", None, None, _now()))
        try:
            self.engine.on_opponent_message(message_id)
            return self._emit(
                None, "clarify_too_long", frozenset(), "", terms=None, action_type=ActionType.REQUEST_CLARIFICATION
            )
        except DuplicateMessageError:
            return self._emit(None, "restate", frozenset(), "", terms=self._mine())

    # ---- mapping -------------------------------------------------------------

    def _mine(self) -> Offer | None:
        rec = self.state.outstanding(Party.AGENT)
        return rec.offer if rec else None

    def _complete(self, p: ParsedMessage) -> tuple[Offer, bool]:
        """Fill missing fields. Returns (offer, inferred)."""
        pub = self.brief.public
        mine = self._mine()
        qty = p.quantity if p.quantity is not None else (mine.quantity if mine else pub.max_qty)
        offer = Offer(p.unit_price, p.currency or pub.currency, qty, pub.unit)
        # Bind directly only on fully explicit per-unit terms (ADR-0005, review C3/C4).
        inferred = p.currency is None or p.quantity is None or not p.per_unit_explicit
        return offer, inferred

    def _understood(self, p: ParsedMessage) -> Offer | None:
        """The terms we read from the message, for the transcript; ``None`` if unusable."""
        if p.unit_price is None or p.price_is_total or p.foreign_currency or p.invalid_quantity:
            return None
        if p.currency is not None and p.currency is not self.brief.public.currency:
            return None
        return self._complete(p)[0]

    def _clarify(self, mid: str, kind: str, flags: frozenset[str], text: str, terms: Offer | None = None) -> AgentTurn:
        self.engine.on_opponent_message(mid)
        return self._emit(None, kind, flags, text, terms=terms, action_type=ActionType.REQUEST_CLARIFICATION)

    def _handle(self, mid: str, p: ParsedMessage, text: str) -> AgentTurn:
        """Map a parsed message onto engine transitions. The order of checks is security-relevant:
        unusable messages are screened first, then priced messages, then bare acceptances."""
        turn = self._screen(mid, p, text)
        if turn is not None:
            return turn
        if p.unit_price is not None:
            return self._handle_price(mid, p, text)
        if p.intent is Intent.ACCEPT:
            return self._handle_acceptance(mid, p, text)
        self.engine.on_opponent_message(mid)
        if p.intent is Intent.REJECT:
            return self._from_action(self.engine.concede(), p.flags, text)
        return self._from_action(self.engine.restate(), p.flags, text)

    def _screen(self, mid: str, p: ParsedMessage, text: str) -> AgentTurn | None:
        """Message cap, unusable terms and walk-aways. ``None`` if the message can be negotiated on."""
        e, flags = self.engine, p.flags
        if self.state.turn + 1 > self.max_messages:
            e.on_opponent_message(mid)
            return self._from_action(e.walk_away(), flags, text)
        if p.foreign_currency or (p.currency is not None and p.currency is not self.brief.public.currency):
            return self._clarify(mid, "clarify_currency", flags, text)
        if p.ambiguous_price:
            return self._clarify(mid, "clarify_ambiguous", flags, text)
        if p.unit_price is not None and p.price_is_total:
            return self._clarify(mid, "clarify_total", flags, text)
        if p.invalid_quantity:
            return self._clarify(mid, "clarify_quantity", flags, text)
        if p.intent is Intent.WALK_AWAY and p.unit_price is None:
            e.on_opponent_walkaway(mid)
            return self._emit(None, "opponent_walked", flags, text)
        return None

    def _handle_price(self, mid: str, p: ParsedMessage, text: str) -> AgentTurn:
        e, flags = self.engine, p.flags
        if flags & _NO_CONCESSION_FLAGS:
            # A price wrapped in manipulation is not a good-faith offer: it is not recorded,
            # does not advance our concession clock, and cannot bind (live eval, 2026-12-07).
            e.on_opponent_message(mid)
            return self._from_action(e.restate(), flags, text)
        mine = self._mine()
        offer, inferred = self._complete(p)
        if mine is not None and offer.same_terms(mine):
            # Our own price repeated. Only an explicit, un-negated acceptance binds.
            # "X is way too much" must not (review C1).
            if p.intent is Intent.ACCEPT and "false_acceptance" not in flags:
                return self._from_agreement(e.on_opponent_acceptance(mid, offer), flags, text)
            return self._clarify(mid, "confirm_vague", flags, text, terms=mine)
        return self._from_action(e.on_opponent_offer(mid, offer, confirm_only=inferred), flags, text)

    def _handle_acceptance(self, mid: str, p: ParsedMessage, text: str) -> AgentTurn:
        """A bare acceptance (no price) can only bind to our own outstanding proposal."""
        flags = p.flags
        mine = self._mine()
        if mine is None:
            return self._clarify(mid, "need_terms", flags, text)
        if p.vague_acceptance or "false_acceptance" in flags:
            return self._clarify(mid, "confirm_vague", flags, text, terms=mine)
        return self._from_agreement(self.engine.on_opponent_acceptance(mid, mine), flags, text)

    # ---- rendering -----------------------------------------------------------

    def _from_agreement(self, result: Agreement | AgentAction, flags: frozenset[str], text: str) -> AgentTurn:
        if isinstance(result, Agreement):
            return self._emit(
                None, "agreed_by_them", frozenset(), text, terms=result.record.offer, action_type=ActionType.ACCEPT
            )
        return self._from_action(result, flags, text)

    def _from_action(self, action: AgentAction, flags: frozenset[str], text: str) -> AgentTurn:
        kind = _REASON_KIND.get(action.reason, "counter")
        if action.type is ActionType.REQUEST_CLARIFICATION and action.offer is None:
            terms = self._mine() if kind == "restate" else None
            return self._emit(action, kind, flags, text, terms=terms)
        return self._emit(action, kind, flags, text)

    def _emit(
        self,
        action: AgentAction | None,
        kind: str,
        flags: frozenset[str],
        text: str,
        *,
        terms: Offer | None = None,
        action_type: ActionType | None = None,
    ) -> AgentTurn:
        """Phrase a decided turn and record it. ``terms``/``action_type`` override the action's."""
        terms = terms if terms is not None else (action.offer if action else None)
        a_type = action_type or (action.type if action else None)
        if kind == "accept":
            flags = frozenset()
        ctx = ReplyContext(self.brief.public, kind, terms, frozenset(flags), self.state.turn, text, self._language)
        try:
            reply = self.phraser.phrase(ctx)
        except Exception:  # noqa: BLE001 - state already moved; never fail the turn (review M4)
            reply = TemplatePhraser().phrase(ctx)
        self._agent_seq += 1
        # ":" cannot appear in client message ids, so these never collide (review L3).
        self.transcript.append(TranscriptEntry(f"agent:{self._agent_seq}", "agent", reply, a_type, terms, _now()))
        return AgentTurn(reply, a_type, terms, kind, self.state.status)

    def _closing_turn(self) -> AgentTurn:
        ag = self.state.agreement
        if ag is not None:
            ctx = ReplyContext(self.brief.public, "closed_agreed", ag.record.offer, language=self._language)
        else:
            ctx = ReplyContext(self.brief.public, "closed_ended", language=self._language)
        return AgentTurn(self.phraser.phrase(ctx), None, ctx.terms, ctx.kind, self.state.status)
