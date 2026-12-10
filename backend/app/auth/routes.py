"""FastAPI wiring for auth: the global gate (CSRF + session), the ``require_user`` dependency,
the /api/auth/* routes (middleware lives in ``middleware.py``).

The gate is installed as an app-wide dependency, so every route is protected unless it is listed
in ``PUBLIC_ROUTES`` (fail closed: a new route is private by default).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from .config import COOKIE_NAME, COOKIE_PATH, CSRF_HEADER, AuthSettings
from .middleware import SecurityHeadersMiddleware  # noqa: F401  (re-export for app wiring)
from .schemas import DeleteAccountBody, MeOut, PasswordChangeBody, SigninBody, SignupBody, UserEnvelope
from .service import AuthContext, AuthError, AuthService, iso, public_user

PUBLIC_ROUTES = frozenset({
    ("GET", "/api/health"),
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/signin"),
    ("POST", "/api/auth/signout"),  # must succeed when already signed out (contract)
    ("POST", "/api/auth/demo"),  # registered only when DEMO_MODE is on (build_router(demo=True))
})
STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})

def client_ip(request: Request) -> str:
    # Direct peer address only. X-Forwarded-For is not trusted (no reverse proxy is configured).
    return request.client.host if request.client else "unknown"


def _service(request: Request) -> AuthService:
    return request.app.state.auth


def _check_csrf(request: Request, origins: Iterable[str]) -> None:
    svc = _service(request)
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if request.headers.get(CSRF_HEADER) != "1":
        svc.audit("csrf_failed", ts=svc.now, ip=client_ip(request),
                  details={"reason": "missing_header", "route": route_path})
        raise AuthError(403, "csrf_failed", "Request blocked: missing or invalid CSRF header.")
    origin = request.headers.get("origin")
    if origin is not None and origin not in origins:
        svc.audit("csrf_failed", ts=svc.now, ip=client_ip(request),
                  details={"reason": "origin_not_allowed", "route": route_path})
        raise AuthError(403, "csrf_failed", "Request blocked: origin not allowed.")


def auth_gate(request: Request) -> AuthContext | None:
    """App-wide dependency: CSRF on state-changing methods, then the session for private routes."""
    if request.method in STATE_CHANGING:
        _check_csrf(request, request.app.state.cors_origins)
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    if (request.method, path) in PUBLIC_ROUTES:
        return None
    svc = _service(request)
    try:
        ctx = svc.authenticate(request.cookies.get(COOKIE_NAME), client_ip(request))
    except AuthError as e:
        if e.code == "unauthenticated":
            svc.audit("access_denied", ts=svc.now, ip=client_ip(request),
                      details={"reason": "unauthenticated", "route": getattr(route, "path", None)})
        raise
    request.state.auth = ctx
    return ctx


def require_user(ctx: Annotated[AuthContext | None, Depends(auth_gate)]) -> AuthContext:
    if ctx is None:  # only reachable if a public route mistakenly asks for a user
        raise AuthError(401, "unauthenticated", "Sign in required.")
    return ctx


CurrentUser = Annotated[AuthContext, Depends(require_user)]


def set_session_cookie(response: Response, token: str, settings: AuthSettings) -> None:
    response.set_cookie(COOKIE_NAME, token, max_age=settings.absolute_timeout_s, path=COOKIE_PATH,
                        secure=settings.cookie_secure, httponly=True, samesite="strict")


def clear_session_cookie(response: Response, settings: AuthSettings) -> None:
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, secure=settings.cookie_secure, httponly=True,
                           samesite="strict")


def build_router(demo: bool = False) -> APIRouter:
    router = APIRouter(prefix="/api/auth")

    if demo:
        @router.post("/demo", response_model=UserEnvelope)
        def demo_signin(request: Request, response: Response):
            """One-click guest account (DEMO_MODE only). CSRF + Origin checks still apply."""
            svc = _service(request)
            user, token = svc.demo_signin(client_ip(request), request.cookies.get(COOKIE_NAME))
            set_session_cookie(response, token, svc.s)
            return {"user": public_user(user)}

    @router.post("/signup", status_code=201, response_model=UserEnvelope)
    def signup(body: SignupBody, request: Request, response: Response):
        svc = _service(request)
        user, token = svc.signup(body.email, body.display_name, body.password, client_ip(request),
                                 request.cookies.get(COOKIE_NAME))
        set_session_cookie(response, token, svc.s)
        return {"user": public_user(user)}

    @router.post("/signin", response_model=UserEnvelope)
    def signin(body: SigninBody, request: Request, response: Response):
        svc = _service(request)
        user, token = svc.signin(body.email, body.password, client_ip(request), request.cookies.get(COOKIE_NAME))
        set_session_cookie(response, token, svc.s)
        return {"user": public_user(user)}

    @router.post("/signout", status_code=204)
    def signout(request: Request):
        svc = _service(request)
        svc.signout(request.cookies.get(COOKIE_NAME), client_ip(request))
        out = Response(status_code=204)
        clear_session_cookie(out, svc.s)
        return out

    @router.post("/signout-all", status_code=204)
    def signout_all(request: Request, ctx: CurrentUser):
        svc = _service(request)
        svc.signout_all(ctx, client_ip(request))
        out = Response(status_code=204)
        clear_session_cookie(out, svc.s)
        return out

    @router.get("/me", response_model=MeOut)
    def me(request: Request, ctx: CurrentUser):
        svc = _service(request)
        return {"user": public_user(ctx.user),
                "session": {"expires_at": iso(svc.expires_at(ctx)), "idle_expires_at": iso(svc.idle_expires_at(ctx))}}

    @router.post("/password", status_code=204)
    def change_password(body: PasswordChangeBody, request: Request, ctx: CurrentUser):
        svc = _service(request)
        token = svc.change_password(ctx, body.current_password, body.new_password, client_ip(request))
        out = Response(status_code=204)
        set_session_cookie(out, token, svc.s)
        return out

    @router.get("/export")
    def export(request: Request, ctx: CurrentUser):
        """Data export (v1.2): the user's profile and their negotiations, public views only."""
        svc = _service(request)
        views = []
        for session in request.app.state.store.owned_by(ctx.user.id):
            with session.lock:
                views.append(session.view().model_dump(mode="json"))
        svc.audit("data_exported", ts=svc.now, ip=client_ip(request), user_id=ctx.user.id)
        body = {"user": public_user(ctx.user), "negotiations": views,
                "exported_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")}
        return JSONResponse(body, headers={"Content-Disposition": 'attachment; filename="mbaretrade-export.json"'})

    @router.post("/delete-account", status_code=204)
    def delete_account(body: DeleteAccountBody, request: Request, ctx: CurrentUser):
        svc = _service(request)
        svc.delete_account(ctx, body.password, client_ip(request))
        request.app.state.store.drop_owner(ctx.user.id)
        out = Response(status_code=204)
        clear_session_cookie(out, svc.s)
        return out

    return router
