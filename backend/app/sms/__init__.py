"""Simulated SMS/USSD price lookup. Pure functions: nothing is sent, nothing external is called."""

from .handler import MAX_REPLY_CHARS, handle

__all__ = ["MAX_REPLY_CHARS", "handle"]
