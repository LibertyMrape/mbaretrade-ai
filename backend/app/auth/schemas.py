"""Request/response bodies for /api/auth/* (contract v1.1). Length caps here only bound the work
per request; the real rules (and their error codes) live in ``policy.py``."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

# Generous outer bounds: policy.py applies the contract limits with their own error codes.
_EMAIL_MAX = 320
_NAME_MAX = 200
_PASSWORD_MAX = 1024

AUTH_BODY_FIELDS = frozenset({"email", "display_name", "password", "current_password", "new_password"})


class SignupBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=_EMAIL_MAX)
    display_name: str = Field(min_length=1, max_length=_NAME_MAX)
    password: str = Field(min_length=1, max_length=_PASSWORD_MAX)


class SigninBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=_EMAIL_MAX)
    password: str = Field(min_length=1, max_length=_PASSWORD_MAX)


class PasswordChangeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=_PASSWORD_MAX)
    new_password: str = Field(min_length=1, max_length=_PASSWORD_MAX)


class DeleteAccountBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=_PASSWORD_MAX)


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    created_at: str


class UserEnvelope(BaseModel):
    user: UserOut


class SessionInfo(BaseModel):
    expires_at: str
    idle_expires_at: str


class MeOut(BaseModel):
    user: UserOut
    session: SessionInfo
