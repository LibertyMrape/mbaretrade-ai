"""Market data, arrival planning and SMS simulator routes (contract amendment "Market, logistics & SMS").

- GET  /api/market/commodities                                  observed catalogue
- GET  /api/market/prices?commodity&market&currency             observed history  (basis "observed")
- GET  /api/market/forecast?commodity&market&currency[&on]      FairPriceBand     (basis "modelled")
- POST /api/logistics/recommend                                 arrival slots     (basis "modelled")
- POST /api/sms/simulate                                        simulated SMS reply, nothing is sent

Auth and CSRF come from the app-wide ``auth_gate`` (fail closed); every route also takes
``CurrentUser`` and is rate limited per user (bucket "market", ``RateLimitConfig.ml_per_min``).
Errors use the standard ``{"error", "detail"}`` body; details are fixed strings and never echo
input. Nothing here reads a brief or a reservation price. Money is a 2 dp string; no currency is
ever converted (ADR-0003).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.advisory.ports import STALE_AFTER_DAYS, MarketDataProvider, SeriesInfo, ServiceProvider
from app.auth.routes import CurrentUser, client_ip
from app.domain.trading.money import Currency
from app.logistics import CongestionProfile, default_profile, recommend_arrival
from app.logistics.arrival import band_note, clean_name
from app.market.contracts import FairPriceBand, MarketDataError
from app.sms import handle as sms_handle

log = logging.getLogger("mbaretrade.api")

MAX_OBSERVATIONS = 240
MAX_SMS_INPUT_CHARS = 1000
MAX_DAYS_AHEAD = 366
MAX_DAYS_BACK = 366 * 30
DISCLAIMER = ("Advisory only. Fair ranges are modelled from public WFP prices, not quotes; "
              "your own negotiation limits always decide.")
LOGISTICS_DISCLAIMER = ("Congestion is a modelled proxy with stated assumptions; no measured traffic data "
                        "exists for Mbare. Plan with care.")
_CURRENCY_CODES = {"USD": Currency.USD, "ZIG": Currency.ZIG, "ZWG": Currency.ZIG}


class MarketApiError(Exception):
    def __init__(self, status: int, code: str, detail: str, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.status, self.code, self.detail, self.retry_after = status, code, detail, retry_after


def _invalid(detail: str = "invalid request") -> MarketApiError:
    return MarketApiError(422, "invalid_request", detail)


def _default_provider_factory() -> Callable[[], MarketDataProvider | None]:
    """Load the recent Zimbabwe market model (Oct 2025–Dec 2026), falling back in-memory if no artifact is on disk."""
    cache: dict[str, MarketDataProvider | None] = {}

    def factory() -> MarketDataProvider | None:
        if "p" not in cache:
            try:
                from app.market import service

                info = service.model_info()
                trained_on = info.get("trained_on")
                latest = trained_on[1] if isinstance(trained_on, tuple) and len(trained_on) == 2 else ""
                if isinstance(latest, str) and latest >= "2025-10-01":
                    cache["p"] = ServiceProvider(service)
                else:
                    raise MarketDataError("persisted market model is older than late-2025 window")
            except (ImportError, MarketDataError, OSError):
                try:
                    from app.advisory.ports import PriceModelProvider
                    from app.market.recent_feed import build_recent_price_model

                    cache["p"] = PriceModelProvider(build_recent_price_model())
                except (ImportError, MarketDataError, OSError):
                    log.warning("market data unavailable")
                    return None
        return cache["p"]

    return factory


@dataclass(frozen=True)
class MarketApiConfig:
    provider_factory: Callable[[], MarketDataProvider | None] = field(default_factory=_default_provider_factory)
    today: Callable[[], date] = date.today
    profile: CongestionProfile | None = None  # None: the documented default proxy


# ---- request bodies --------------------------------------------------------------------------

class LogisticsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commodity: str = Field(min_length=1, max_length=80)
    day: date
    market: str = Field(default="Mbare", min_length=1, max_length=80)  # WFP spelling
    currency: Literal["USD", "ZiG"] | None = None
    top_n: int = Field(default=3, ge=1, le=24)


class SmsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_SMS_INPUT_CHARS)


# ---- helpers ---------------------------------------------------------------------------------

def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _series_json(s: SeriesInfo) -> dict:
    return {"commodity": s.commodity, "market": s.market, "unit": s.unit, "currency": s.currency.value}


def _band_json(band: FairPriceBand) -> dict:
    return {
        "commodity": band.commodity, "market": band.market, "unit": band.unit, "currency": band.currency.value,
        "on": band.on.isoformat(), "low": _money(band.low), "mid": _money(band.mid), "high": _money(band.high),
        "coverage": _money(band.coverage), "model_version": band.model_version, "provenance": band.provenance,
        "basis": "modelled",
    }


def _last_observed(provider: MarketDataProvider, s: SeriesInfo) -> date | None:
    try:
        history = provider.history(s.commodity, s.market, s.currency)
    except MarketDataError:
        return None
    return history[-1].observed_on if history else None


def _currency(raw: str | None) -> Currency:
    if raw is None or len(raw) > 8 or raw.strip().upper() not in _CURRENCY_CODES:
        raise _invalid("invalid fields: currency")
    return _CURRENCY_CODES[raw.strip().upper()]


def _name(raw: str | None, what: str) -> str:
    try:
        return clean_name(raw, what)
    except ValueError:
        raise _invalid(f"invalid fields: {what}") from None


_UNAVAILABLE = ("market_unavailable", "Market data is not available right now.")


def _unavailable() -> MarketApiError:
    return MarketApiError(503, *_UNAVAILABLE)


class _GuardedProvider:
    """Review B3: any provider failure other than MarketDataError (a model/sklearn bug, I/O, arithmetic)
    becomes ``503 market_unavailable``. Only the exception *type* is logged, never its message."""

    def __init__(self, inner: MarketDataProvider) -> None:
        self._inner = inner
        self.provenance = inner.provenance

    def _call(self, name: str, *args):
        try:
            return getattr(self._inner, name)(*args)
        except MarketDataError:
            raise
        except Exception as e:  # noqa: BLE001 - fail closed with a fixed, non-revealing error
            log.error("market provider failure in %s: %s", name, type(e).__name__)
            raise _unavailable() from None

    def catalogue(self):
        return self._call("catalogue")

    def history(self, commodity, market, currency):
        return self._call("history", commodity, market, currency)

    def predict_band(self, commodity, market, on, currency):
        return self._call("predict_band", commodity, market, on, currency)


def _open_provider(factory: Callable[[], MarketDataProvider | None]) -> MarketDataProvider | None:
    """The guarded provider, or None when market data is unavailable (no artifact, factory failure)."""
    try:
        provider = factory()
    except Exception as e:  # noqa: BLE001
        log.error("market provider factory failure: %s", type(e).__name__)
        return None
    return None if provider is None else _GuardedProvider(provider)


def _find(provider: MarketDataProvider, commodity: str, market: str, currency: Currency) -> SeriesInfo | None:
    c, m = commodity.lower(), market.lower()
    for s in provider.catalogue():
        if s.commodity.lower() == c and s.market.lower() == m and s.currency is currency:
            return s
    return None


def install_market_routes(app: FastAPI, config: MarketApiConfig | None = None) -> None:
    """Register the routes and their error handler on ``app``."""
    cfg = config or MarketApiConfig()
    router = APIRouter()

    @app.exception_handler(MarketApiError)
    async def _market_error(_: Request, e: MarketApiError):
        headers = {"Retry-After": str(e.retry_after or 60)} if e.status == 429 else None
        return JSONResponse({"error": e.code, "detail": e.detail}, status_code=e.status, headers=headers)

    def _limit(request: Request, user, route: str) -> None:
        per_min = getattr(request.app.state.rate_limits, "ml_per_min", 120)
        allowed, retry_after = request.app.state.rate_limiter.allow("market", user.user.id, per_min)
        if not allowed:
            auth = request.app.state.auth
            auth.audit("rate_limited", ts=auth.now, ip=client_ip(request), user_id=user.user.id,
                       details={"reason": "market", "route": route})
            raise MarketApiError(429, "rate_limited", "Too many requests; try again later.", retry_after)

    def _provider() -> MarketDataProvider:
        provider = _open_provider(cfg.provider_factory)
        if provider is None:
            raise _unavailable()
        return provider

    def _series(provider: MarketDataProvider, commodity: str | None, market: str | None,
                currency: str | None) -> SeriesInfo:
        c, m, cur = _name(commodity, "commodity"), _name(market, "market"), _currency(currency)
        found = _find(provider, c, m, cur)
        if found is None:
            raise MarketApiError(404, "series_not_found", "No price series for that commodity, market and currency.")
        return found

    @router.get("/api/market/commodities")
    def commodities(request: Request, user: CurrentUser):
        _limit(request, user, "/api/market/commodities")
        provider = _provider()
        return {"basis": "observed", "provenance": provider.provenance,
                "items": [_series_json(s) for s in provider.catalogue()]}

    @router.get("/api/market/prices")
    def prices(request: Request, user: CurrentUser, commodity: str | None = None, market: str | None = None,
               currency: str | None = None):
        _limit(request, user, "/api/market/prices")
        provider = _provider()
        s = _series(provider, commodity, market, currency)
        try:
            history = list(provider.history(s.commodity, s.market, s.currency))[-MAX_OBSERVATIONS:]
        except MarketDataError:
            raise MarketApiError(404, "series_not_found",
                                 "No price series for that commodity, market and currency.") from None
        return {**_series_json(s), "basis": "observed", "provenance": provider.provenance,
                "observations": [{"observed_on": o.observed_on.isoformat(), "price": _money(o.price)}
                                 for o in history]}

    @router.get("/api/market/forecast")
    def forecast(request: Request, user: CurrentUser, commodity: str | None = None, market: str | None = None,
                 currency: str | None = None, on: str | None = None):
        _limit(request, user, "/api/market/forecast")
        today = cfg.today()
        if on is None:
            day = today
        else:
            try:
                day = date.fromisoformat(on) if len(on) == 10 else None
            except ValueError:
                day = None
            earliest, latest = today - timedelta(days=MAX_DAYS_BACK), today + timedelta(days=MAX_DAYS_AHEAD)
            if day is None or not earliest <= day <= latest:
                raise _invalid("invalid fields: on")
        provider = _provider()
        s = _series(provider, commodity, market, currency)
        try:
            band = provider.predict_band(s.commodity, s.market, day, s.currency)
        except MarketDataError:
            raise MarketApiError(422, "forecast_unavailable", "No modelled range is available for that date.") from None
        anchor = _last_observed(provider, s)
        age = (today - anchor).days if anchor else None
        return {**_band_json(band), "anchor_observed_on": anchor.isoformat() if anchor else None,
                "anchor_age_days": age, "stale": age is None or age > STALE_AFTER_DAYS, "disclaimer": DISCLAIMER}

    @router.post("/api/logistics/recommend")
    def logistics(body: LogisticsRequest, request: Request, user: CurrentUser):
        _limit(request, user, "/api/logistics/recommend")
        today = cfg.today()
        if not (today - timedelta(days=1) <= body.day <= today + timedelta(days=MAX_DAYS_AHEAD)):
            raise _invalid("invalid fields: day")
        commodity, market = _name(body.commodity, "commodity"), _name(body.market, "market")
        profile = cfg.profile or default_profile()
        band, anchor = None, None
        if body.currency is not None:
            # Price context is optional: no provider, or any provider failure, just means no band (review B3).
            provider = _open_provider(cfg.provider_factory)
            try:
                s = _find(provider, commodity, market, _CURRENCY_CODES[body.currency.upper()]) if provider else None
                if s is not None:
                    band = provider.predict_band(s.commodity, s.market, body.day, s.currency)
                    anchor = _last_observed(provider, s)
            except (MarketDataError, MarketApiError):
                band, anchor = None, None
        slots = recommend_arrival(commodity, body.day, profile=profile, top_n=body.top_n, band=band,
                                  band_observed_on=anchor)
        return {
            "basis": "modelled",
            "profile_version": profile.version,
            "assumptions": list(profile.assumptions),
            "day": body.day.isoformat(),
            "weekday": body.day.strftime("%A"),
            "perishability": slots[0].perishability,
            "slots": [{"start": x.start, "end": x.end, "congestion_index": _money(x.congestion_index),
                       "score": _money(x.score), "perishability": x.perishability, "reasons": list(x.reasons),
                       "basis": x.basis} for x in slots],
            "price_band": None if band is None else {
                **_band_json(band), "anchor_observed_on": anchor.isoformat() if anchor else None,
                "note": band_note(band, body.day, profile.band_max_age_days, anchor)},
            "disclaimer": LOGISTICS_DISCLAIMER,
        }

    @router.post("/api/sms/simulate")
    def sms(body: SmsRequest, request: Request, user: CurrentUser):
        _limit(request, user, "/api/sms/simulate")
        reply = sms_handle(body.text, _open_provider(cfg.provider_factory), cfg.today())
        return {"reply": reply, "chars": len(reply), "simulated": True}

    app.include_router(router)
