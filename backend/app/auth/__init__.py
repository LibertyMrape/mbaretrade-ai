"""First-party authentication (ADR-0007, docs/api-contracts.md "Authentication (v1.1)")."""

from .config import COOKIE_NAME, CSRF_HEADER, AuthSettings
from .passwords import PasswordHasher
from .service import AuthContext, AuthError, AuthService

__all__ = ["COOKIE_NAME", "CSRF_HEADER", "AuthContext", "AuthError", "AuthService", "AuthSettings",
           "PasswordHasher"]
