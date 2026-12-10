"""Natural-language understanding for opponent messages.

Output is a ``ParsedMessage``: a *description* of what the opponent said. It never
authorises anything. The dialogue agent maps it onto engine/state transitions, which
enforce policy.
"""

from .llm_extractor import LLMExtractor
from .parsed import Intent, ParsedMessage
from .rules import RuleExtractor

__all__ = ["Intent", "LLMExtractor", "ParsedMessage", "RuleExtractor"]
