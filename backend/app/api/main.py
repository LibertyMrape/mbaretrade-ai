"""FastAPI app implementing docs/api-contracts.md.

Run: ``cd backend && python -m uvicorn app.api.main:app --port 8000``
Mode is mock unless ``LLM_PROVIDER`` selects a live provider (read from env or ../.env).
Error bodies never include opponent text, prompts, stack traces or brief secrets.

Auth (contract v1.1, ADR-0007): every route except health, sign-up, sign-in and sign-out needs a
signed-in user (app-wide ``auth_gate`` dependency, fail closed). State-changing methods need the
``X-MBT-CSRF: 1`` header and, when present, an allowed ``Origin``. Negotiation sessions are owned
by their creator; anyone else gets ``404 session_not_found``.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth import AuthContext, AuthError, AuthService, AuthSettings
from app.auth.audit import ensure_handler, request_id_var
from app.auth.config import CSRF_HEADER
from app.auth.middleware import REQUEST_ID_HEADER, BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.auth.routes import CurrentUser, auth_gate, build_router, client_ip
from app.auth.schemas import AUTH_BODY_FIELDS
from app.domain.negotiation.state import NegotiationState, Status
from app.domain.trading.brief import BriefSet, Role, load_briefs
from app.resources import default_briefs_path
from app.services.assist import AssistService, AssistTurnIn
from app.services.llm import LLMProvider, provider_from_env, read_env_file
from app.services.llm.config import ConfigError
from app.services.ml import get_ml_service

from .market_routes import MarketApiConfig, install_market_routes
from .ratelimit import RateLimitConfig, SlidingWindowLimiter
from .schemas import (
    MAX_ASSIST_QUESTION_CHARS,
    MAX_MESSAGE_CHARS,
    ML_BODY_FIELDS,
    AssistRequest,
    AssistResponse,
    CreateSession,
    Language,
    MLDatasetSampleResponse,
    MLForecastRequest,
    MLForecastResponse,
    MLOfferCheckRequest,
    MLOfferCheckResponse,
    MLOverviewResponse,
    ScenarioPublic,
    SendMessage,
    SessionView,
)
from .sessions import OwnerDeleted, Session, SessionNotFound, SessionStore, TooManySessions, scenario_public

log = logging.getLogger("mbaretrade.api")
REPO_ROOT = Path(__file__).resolve().parents[3]


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str, retry_after: int | None = None) -> None:
        self.status, self.code, self.detail, self.retry_after = status, code, detail, retry_after


def _error(status: int, code: str, detail: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if status == 429 else None
    if headers is not None and retry_after is None:
        headers["Retry-After"] = "60"
    return JSONResponse({"error": code, "detail": detail}, status_code=status, headers=headers)


def _env() -> dict[str, str]:
    return {**read_env_file(REPO_ROOT / ".env"), **os.environ}


def _default_provider_factory() -> Callable[[], LLMProvider | None]:
    """Mock (deterministic, offline) unless a live provider is selected and configured.

    Outside demo mode a half-configured live provider is a startup error (fail closed). In demo mode
    a missing key falls back to the mock so a public demo never needs a secret."""
    env = _env()
    if env.get("LLM_PROVIDER", "mock").strip().lower() == "mock":
        return lambda: None
    try:
        provider = provider_from_env(env)
    except ConfigError:
        if not _flag(env.get("DEMO_MODE")):
            raise
        log.warning("live LLM provider is not configured; demo mode falls back to the mock provider")
        provider = None
    return lambda: provider


def _flag(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"1", "true", "yes", "on"}


def create_app(briefs: BriefSet | None = None, provider_factory: Callable[[], LLMProvider | None] | None = None,
               auth_settings: AuthSettings | None = None, auth_db_path: str | Path | None = None,
               docs_enabled: bool | None = None, rate_limits: RateLimitConfig | None = None,
               market: MarketApiConfig | None = None) -> FastAPI:
    """``auth_settings`` (or just ``auth_db_path``) lets tests use a temporary user store. With
    neither, settings come from ``AUTH_*`` env vars. The store is opened lazily on first use.
    ``docs_enabled`` defaults to ``API_DOCS_ENABLED=1`` (off otherwise; contract v1.2)."""
    env = _env()
    briefs = briefs or load_briefs(env.get("BRIEFS_PATH") or default_briefs_path())
    store = SessionStore(briefs, provider_factory or _default_provider_factory())
    if auth_settings is None:
        auth_settings = AuthSettings.from_env(env)
    if auth_db_path is not None:
        auth_settings.db_path = Path(auth_db_path)
    ensure_handler()
    rl_config = rate_limits if rate_limits is not None else RateLimitConfig.from_env(env)
    limiter = SlidingWindowLimiter(window_s=rl_config.window_s, clock=rl_config.clock)
    docs = docs_enabled if docs_enabled is not None else env.get("API_DOCS_ENABLED", "").strip() == "1"
    app = FastAPI(title="MbareTrade AI", version="0.1.0", docs_url="/api/docs" if docs else None,
                  redoc_url=None, openapi_url="/api/openapi.json" if docs else None,
                  dependencies=[Depends(auth_gate)])
    app.state.store = store
    app.state.auth = AuthService(auth_settings)
    app.state.rate_limits = rl_config
    app.state.rate_limiter = limiter
    # env merged over .env (review L1)
    origins = [o.strip() for o in env.get("CORS_ORIGINS", "http://localhost:3000").split(",")
               if o.strip() and o.strip() != "*"]  # credentials + wildcard is never allowed
    app.state.cors_origins = frozenset(origins)
    # Order: the last added is outermost. Body cap runs inside CORS (so a 413 still carries CORS
    # headers); security headers + request id are outermost (they also cover CORS preflights).
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", CSRF_HEADER, REQUEST_ID_HEADER], allow_credentials=True,
                       expose_headers=["Retry-After", REQUEST_ID_HEADER, "Content-Disposition"])
    app.add_middleware(SecurityHeadersMiddleware)
    app.state.demo_mode = auth_settings.demo_mode
    app.include_router(build_router(demo=auth_settings.demo_mode))
    if auth_settings.demo_mode:
        # Seed on cold start: create the SQLite schema now (e.g. /tmp on Vercel), not on the first click.
        app.state.auth.store.prune_sessions(0)
    install_market_routes(app, market)  # /api/market/*, /api/logistics/*, /api/sms/*

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, e: ApiError):
        return _error(e.status, e.code, e.detail, e.retry_after)

    @app.exception_handler(AuthError)
    async def _auth_error(_: Request, e: AuthError):
        return _error(e.status, e.code, e.detail, e.retry_after)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, e: RequestValidationError):
        # Only names from our own schemas are echoed. Anything else (attacker-chosen keys) is
        # summarised, never reflected (M5-F8).
        known = {"scenario_id", "agent_role", "agent_opens", "message_id", "text", "question", "session_id",
                 "history", "role", "language"} | AUTH_BODY_FIELDS | ML_BODY_FIELDS
        fields, other = set(), False
        for err in e.errors():
            name = str(err["loc"][-1]) if err.get("loc") else ""
            if name in known:
                fields.add(name)
            else:
                other = True
        detail = "invalid fields: " + ", ".join(sorted(fields)) if fields else "invalid request body"
        if other and fields:
            detail += " (and unexpected or malformed content)"
        return JSONResponse({"error": "invalid_request", "detail": detail}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException):
        codes = {404: "not_found", 405: "method_not_allowed", 413: "message_too_long"}
        code = codes.get(e.status_code, "invalid_request" if e.status_code < 500 else "engine_unavailable")
        return _error(e.status_code, code, "Request not supported.")

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, e: Exception):
        log.error("unhandled error: %s", type(e).__name__)  # type only: no message text, no payloads
        return JSONResponse({"error": "engine_unavailable", "detail": "Temporary failure; please retry."},
                            status_code=503)

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "mode": store.mode, **({"demo": True} if app.state.demo_mode else {})}

    @app.get("/api/scenarios", response_model=list[ScenarioPublic])
    def scenarios():
        return [scenario_public(s) for s in briefs.scenarios.values()]

    def _enforce_rate_limit(request: Request, user: AuthContext, bucket: str, limit: int, route: str) -> None:
        allowed, retry_after = limiter.allow(bucket, user.user.id, limit)
        if not allowed:
            app.state.auth.audit(
                "rate_limited",
                ts=app.state.auth.now,
                ip=client_ip(request),
                user_id=user.user.id,
                details={"reason": bucket, "route": route},
            )
            raise ApiError(429, "rate_limited", "Too many requests; try again later.", retry_after)

    def _record_deal_outcome(request: Request, user: AuthContext, session: Session, st: NegotiationState) -> None:
        """Persist durable deal audit record and emit structured JSON audit event.
        Never reads reservation prices or opponent text."""
        ts = app.state.auth.now
        if st.status is Status.AGREED and st.agreement is not None:
            offer = st.agreement.record.offer
            unit_price: str | None = str(offer.unit_price)
            quantity: int | None = offer.quantity
            currency: str | None = offer.currency.value
            total_price: str | None = str(offer.total)
            event = "deal_agreed"
        else:
            unit_price = quantity = currency = total_price = None
            event = "deal_ended"
        inserted = app.state.auth.store.record_deal_audit(
            ts=ts,
            request_id=request_id_var.get(),
            user_id=user.user.id,
            session_id=session.id,
            scenario_id=session.scenario.id,
            agent_role=st.role.value,
            status=st.status.value,
            turn=st.turn,
            unit_price=unit_price,
            quantity=quantity,
            currency=currency,
            total_price=total_price,
        )
        if inserted:
            app.state.auth.audit(
                event,
                ts=ts,
                ip=client_ip(request),
                user_id=user.user.id,
                details={
                    "session_id": session.id,
                    "scenario_id": session.scenario.id,
                    "agent_role": st.role.value,
                    "status": st.status.value,
                    "turn": st.turn,
                    "unit_price": unit_price,
                    "quantity": quantity,
                    "currency": currency,
                    "total_price": total_price,
                },
            )

    @app.post("/api/sessions", response_model=SessionView, status_code=201)
    def create_session(body: CreateSession, request: Request, user: CurrentUser):
        _enforce_rate_limit(request, user, "sessions", rl_config.sessions_per_min, "/api/sessions")
        try:
            session = store.create(body.scenario_id, Role(body.agent_role), user.user.id)
        except KeyError:
            raise ApiError(404, "scenario_not_found", "Unknown scenario.") from None
        except TooManySessions:
            raise ApiError(429, "too_many_sessions", "Too many active sessions; try again later.", 60) from None
        except OwnerDeleted:
            app.state.auth.audit(
                "access_denied",
                ts=app.state.auth.now,
                ip=client_ip(request),
                user_id=user.user.id,
                details={"reason": "unauthenticated", "route": "/api/sessions"},
            )
            raise ApiError(401, "unauthenticated", "Sign in required.") from None
        if body.agent_opens:
            with session.lock:
                session.agent.open(language=body.language)
        return session.view()

    def _session(session_id: str, user: AuthContext, request: Request):
        try:
            return store.get(session_id, user.user.id)
        except SessionNotFound:
            route = request.scope.get("route")
            app.state.auth.audit(
                "access_denied",
                ts=app.state.auth.now,
                ip=client_ip(request),
                user_id=user.user.id,
                details={"reason": "session_not_found", "route": getattr(route, "path", None)},
            )
            raise ApiError(404, "session_not_found", "Unknown session.") from None

    @app.get("/api/sessions/{session_id}", response_model=SessionView)
    def get_session(session_id: str, request: Request, user: CurrentUser):
        session = _session(session_id, user, request)
        with session.lock:  # consistent snapshot while a POST may be running (review L2)
            return session.view()

    @app.post("/api/sessions/{session_id}/messages", response_model=SessionView)
    def send_message(session_id: str, body: SendMessage, request: Request, user: CurrentUser):
        _enforce_rate_limit(request, user, "messages", rl_config.messages_per_min,
                            "/api/sessions/{session_id}/messages")
        session = _session(session_id, user, request)
        if len(body.text) > MAX_MESSAGE_CHARS:
            raise ApiError(413, "message_too_long", f"Messages are limited to {MAX_MESSAGE_CHARS} characters.")
        with session.lock:
            replayed = session.agent.has_replied(body.message_id)
            was_active = session.agent.state.status is Status.ACTIVE
            if not replayed and not was_active:
                raise ApiError(409, "session_closed", "This negotiation has ended.")
            session.agent.respond(body.message_id, body.text, language=body.language)
            st = session.agent.state
            if st.status is not Status.ACTIVE and not session.deal_audited:
                _record_deal_outcome(request, user, session, st)
                session.deal_audited = True
            return session.view()

    @app.post("/api/assist", response_model=AssistResponse)
    def assist(body: AssistRequest, request: Request, user: CurrentUser):
        """Help assistant. Reads the public SessionView only; never writes to a session."""
        _enforce_rate_limit(request, user, "assist", rl_config.assist_per_min, "/api/assist")
        if len(body.question) > MAX_ASSIST_QUESTION_CHARS:
            raise ApiError(413, "message_too_long",
                           f"Questions are limited to {MAX_ASSIST_QUESTION_CHARS} characters.")
        if not body.question.strip():
            raise ApiError(422, "invalid_request", "invalid fields: question")
        view = None
        if body.session_id is not None:
            try:
                session = store.peek(body.session_id, user.user.id)
            except SessionNotFound:
                app.state.auth.audit(
                    "access_denied",
                    ts=app.state.auth.now,
                    ip=client_ip(request),
                    user_id=user.user.id,
                    details={"reason": "session_not_found", "route": "/api/assist"},
                )
                raise ApiError(404, "session_not_found", "Unknown session.") from None
            with session.lock:  # read-only snapshot; the lock is released before any LLM call
                view = session.view()
        scenarios = [scenario_public(s) for s in briefs.scenarios.values()]
        service = AssistService(store.assist_provider if store.mode == "live" else None)
        history = [AssistTurnIn(t.role, t.text) for t in body.history or []]
        r = service.answer(body.question, view, scenarios, history, language=body.language)
        return AssistResponse(answer=r.answer, suggestions=r.suggestions, draft_message=r.draft_message, mode=r.mode)

    @app.get("/api/metrics")
    def metrics(_: CurrentUser) -> dict:
        """Token/latency per purpose (numbers only). Empty in mock mode."""
        return store.meter.summary()

    # ---- Advisory ML, Smart Agriculture & Smart City routes (ADR-0008, Contract v1.5) ------

    @app.get("/api/ml/overview", response_model=MLOverviewResponse)
    def ml_overview(request: Request, user: CurrentUser, language: Language = "en"):
        _enforce_rate_limit(request, user, "ml", rl_config.ml_per_min, "/api/ml/overview")
        return get_ml_service().overview(language=language)

    @app.post("/api/ml/forecast", response_model=MLForecastResponse)
    def ml_forecast(body: MLForecastRequest, request: Request, user: CurrentUser):
        _enforce_rate_limit(request, user, "ml", rl_config.ml_per_min, "/api/ml/forecast")
        try:
            return get_ml_service().forecast(
                scenario_id=body.scenario_id,
                season_month=body.season_month,
                lorry_arrivals=body.lorry_arrivals,
                rainfall_index=body.rainfall_index,
                fuel_index=body.fuel_index,
                spoilage_hours=body.spoilage_hours,
                bay_occupancy_pct=body.bay_occupancy_pct,
                language=body.language,
            )
        except KeyError:
            raise ApiError(404, "scenario_not_found", "Unknown scenario.") from None

    @app.post("/api/ml/check-offer", response_model=MLOfferCheckResponse)
    def ml_check_offer(body: MLOfferCheckRequest, request: Request, user: CurrentUser):
        _enforce_rate_limit(request, user, "ml", rl_config.ml_per_min, "/api/ml/check-offer")
        try:
            proposed = Decimal(body.proposed_unit_price)
        except InvalidOperation:
            raise ApiError(422, "invalid_request", "invalid fields: proposed_unit_price") from None
        if not proposed.is_finite() or proposed <= 0:
            raise ApiError(422, "invalid_request", "invalid fields: proposed_unit_price")
        try:
            return get_ml_service().check_offer(
                scenario_id=body.scenario_id,
                proposed_unit_price=proposed,
                quantity=body.quantity,
                role=body.role,
                turn_number=body.turn_number,
                language=body.language,
            )
        except KeyError:
            raise ApiError(404, "scenario_not_found", "Unknown scenario.") from None

    @app.get("/api/ml/dataset/sample", response_model=MLDatasetSampleResponse)
    def ml_dataset_sample(
        request: Request,
        user: CurrentUser,
        limit: int = Query(default=25, ge=1, le=100),
        scenario_id: str | None = Query(default=None, min_length=1, max_length=16),
    ):
        _enforce_rate_limit(request, user, "ml", rl_config.ml_per_min, "/api/ml/dataset/sample")
        try:
            return get_ml_service().dataset_sample(limit=limit, scenario_id=scenario_id)
        except KeyError:
            raise ApiError(404, "scenario_not_found", "Unknown scenario.") from None

    return app


app = create_app()
