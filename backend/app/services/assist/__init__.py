"""Help assistant (M7). Public data only: it never sees a brief, a limit, a story or a kind,
and it cannot change a negotiation. See ``service.py`` for the security model."""

from .guide import FULL_GUIDE, GUIDE, GUIDES, full_guide
from .rules import build_draft, detect_intents, is_safe_draft, rule_answer
from .service import AssistResult, AssistService, AssistTurnIn, build_messages, guard_allowed, validate_answer

__all__ = [
    "FULL_GUIDE", "GUIDE", "GUIDES", "AssistResult", "AssistService", "AssistTurnIn", "build_draft", "build_messages",
    "detect_intents", "full_guide", "guard_allowed", "is_safe_draft", "rule_answer", "validate_answer",
]
