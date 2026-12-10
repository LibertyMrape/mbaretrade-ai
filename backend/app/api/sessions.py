"""In-memory session store. Session ids are random 128-bit hex, so they can't be
guessed. Each session belongs to the user who created it (``owner_user_id``); a lookup by any
other user behaves exactly like an unknown id. Each session has its own agent, its own lock,
and its own guarded LLM wrapper bound to its own reservation price. Nothing is shared across sessions except the
read-only brief set.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from app.domain.negotiation.state import Party, Status
from app.domain.trading.brief import AgentBrief, BriefSet, Role, Scenario
from app.services.dialogue.agent import NegotiationAgent
from app.services.dialogue.phrasing import LLMPhraser
from app.services.llm import LLMProvider, MeteredProvider, SecretGuardedProvider, UsageMeter
from app.services.nlu.llm_extractor import LLMExtractor

from .schemas import CurrentOffers, ScenarioPublic, SessionView, Terms, TranscriptEntryOut


class SessionNotFound(Exception):
    pass


class TooManySessions(Exception):
    pass


class OwnerDeleted(Exception):
    """The owner's account was deleted while this request was in flight (review M8, L5)."""


MAX_ACTIVE_PER_USER = 5  # contract v1.2: one user can't exhaust the global cap


def scenario_public(s: Scenario) -> ScenarioPublic:
    return ScenarioPublic(id=s.id, item=s.item, unit=s.unit, currency=s.currency.value,
                          market_low=str(s.market_low), market_high=str(s.market_high), market_guide=s.market_guide)


@dataclass
class Session:
    id: str
    scenario: Scenario
    agent: NegotiationAgent
    mode: str
    owner_user_id: str
    lock: threading.Lock = field(default_factory=threading.Lock)
    last_used: float = field(default_factory=time.monotonic)
    deal_audited: bool = False

    def view(self) -> SessionView:
        st = self.agent.state
        agent_rec, opp_rec = st.outstanding(Party.AGENT), st.outstanding(Party.OPPONENT)
        return SessionView(
            session_id=self.id,
            scenario=scenario_public(self.scenario),
            agent_role=st.role.value,
            status=st.status.value,
            turn=st.turn,
            transcript=[
                TranscriptEntryOut(message_id=e.message_id, speaker=e.speaker, text=e.text,
                                   action=e.action.value if e.action else None, terms=Terms.of(e.terms), at=e.at)
                for e in self.agent.transcript
            ],
            current_offers=CurrentOffers(agent=Terms.of(agent_rec.offer if agent_rec else None),
                                         opponent=Terms.of(opp_rec.offer if opp_rec else None)),
            agreement=Terms.of(st.agreement.record.offer) if st.agreement else None,
            mode=self.mode,
        )


class SessionStore:
    def __init__(self, briefs: BriefSet, provider_factory: Callable[[], LLMProvider | None], max_sessions: int = 500,
                 max_active_per_user: int = MAX_ACTIVE_PER_USER):
        self.briefs = briefs
        self._provider_factory = provider_factory
        self._max = max_sessions
        self._max_per_user = max_active_per_user
        self.idle_ttl_s = 30 * 60
        self._sessions: dict[str, Session] = {}
        self._deleted_owners: set[str] = set()  # user ids are random UUIDs and never reused
        self._lock = threading.Lock()
        self.meter = UsageMeter()

    @property
    def mode(self) -> str:
        return "live" if self._provider_factory() is not None else "mock"

    def _build_agent(self, brief: AgentBrief) -> tuple[NegotiationAgent, str]:
        provider = self._provider_factory()
        if provider is None:
            return NegotiationAgent(brief), "mock"
        metered = MeteredProvider(provider, self.meter)
        guarded = SecretGuardedProvider(metered, brief.reservation)
        return (
            NegotiationAgent(brief, extractor=LLMExtractor(guarded), phraser=LLMPhraser(metered, brief.reservation)),
            "live",
        )

    def create(self, scenario_id: str, role: Role, owner_user_id: str) -> Session:
        scenario = self.briefs.scenarios.get(scenario_id)
        if scenario is None:
            raise KeyError(scenario_id)
        agent, mode = self._build_agent(scenario.brief_for(role))
        with self._lock:
            if owner_user_id in self._deleted_owners:
                raise OwnerDeleted()
            active = sum(1 for x in self._sessions.values()
                         if x.owner_user_id == owner_user_id and x.agent.state.status is Status.ACTIVE)
            if active >= self._max_per_user:
                raise TooManySessions()
            if len(self._sessions) >= self._max:
                self._evict()
            if len(self._sessions) >= self._max:
                raise TooManySessions()
            sid = secrets.token_hex(16)
            session = Session(sid, scenario, agent, mode, owner_user_id)
            self._sessions[sid] = session
        return session

    def _evict(self) -> None:
        """Make room (review M3): drop closed sessions first, then sessions idle longer
        than ``idle_ttl_s``, least recently used first. Caller holds ``_lock``."""
        now = time.monotonic()
        closed = [k for k, s in self._sessions.items() if s.agent.state.status is not Status.ACTIVE]
        idle = sorted((s.last_used, k) for k, s in self._sessions.items() if now - s.last_used > self.idle_ttl_s)
        for k in closed + [k for _, k in idle]:
            if len(self._sessions) < self._max:
                break
            self._sessions.pop(k, None)

    def get(self, session_id: str, owner_user_id: str) -> Session:
        with self._lock:
            s = self._sessions.get(session_id)
            if s is not None and secrets.compare_digest(s.owner_user_id, owner_user_id):
                s.last_used = time.monotonic()
            else:
                s = None
        if s is None:
            raise SessionNotFound(session_id)
        return s

    def peek(self, session_id: str, owner_user_id: str) -> Session:
        """Read-only lookup for the help assistant: does not refresh ``last_used``."""
        with self._lock:
            s = self._sessions.get(session_id)
        if s is None or not secrets.compare_digest(s.owner_user_id, owner_user_id):
            raise SessionNotFound(session_id)
        return s

    def owned_by(self, owner_user_id: str) -> list[Session]:
        """Every session of one user, oldest first (data export)."""
        with self._lock:
            return [s for s in self._sessions.values() if s.owner_user_id == owner_user_id]

    def drop_owner(self, owner_user_id: str) -> int:
        """Remove every session of one user (account deletion). A ``create`` for this user that
        is still in flight is refused afterwards, so it cannot leave an orphaned negotiation."""
        with self._lock:
            self._deleted_owners.add(owner_user_id)
            doomed = [k for k, s in self._sessions.items() if s.owner_user_id == owner_user_id]
            for k in doomed:
                del self._sessions[k]
        return len(doomed)

    def assist_provider(self, allowed: frozenset[Decimal]) -> LLMProvider:
        """Live provider for the help assistant, guarded against *every* brief limit (both
        roles of every scenario), not just one session's. ``allowed`` holds only numbers the
        user can already see, so the guard fires only if a non-public value reaches a prompt.
        The assistant itself never touches a brief; this wiring is the only place that does."""
        provider = self._provider_factory()
        if provider is None:
            raise RuntimeError("assist live path used in mock mode")
        guarded: LLMProvider = MeteredProvider(provider, self.meter)
        for scenario in self.briefs.scenarios.values():
            for role in Role:
                guarded = SecretGuardedProvider(guarded, scenario.brief_for(role).reservation, set(allowed))
        return guarded
