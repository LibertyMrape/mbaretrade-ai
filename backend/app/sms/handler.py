"""``handle(text, provider, today) -> reply``: a feature-phone price lookup, simulated.

Grammar (case-insensitive):  PRICE <crop words> [<market words>] <USD|ZIG>   or   HELP

Security. The text is untrusted. It is length-capped, NFKC-normalised and restricted to a small
character set before parsing. A reply never echoes the user's text: it is built only from fixed
strings and catalogue data, so injected instructions or markup cannot be reflected. Every reply
is at most 160 characters (one SMS segment).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from app.advisory.ports import STALE_AFTER_DAYS, MarketDataProvider, SeriesInfo
from app.domain.trading.money import Currency
from app.market.contracts import MarketDataError

MAX_REPLY_CHARS = 160
MAX_INPUT_CHARS = 160
HELP_REPLY = ("Send: PRICE <crop> <market> <USD|ZIG>, e.g. PRICE MAIZE HARARE USD. "
              "Prices are WFP observations; fair ranges are modelled.")
TOO_LONG_REPLY = "Message too long. Send: PRICE MAIZE HARARE USD"
UNSUPPORTED_REPLY = "Unsupported characters. Use letters and numbers only, e.g. PRICE MAIZE HARARE USD"
ASK_CURRENCY_REPLY = "Add a currency: USD or ZIG. Example: PRICE MAIZE HARARE USD"
NO_DATA_REPLY = "No price data for that crop, market and currency."
UNAVAILABLE_REPLY = "Price service unavailable. Try again later."

_CURRENCIES = {"USD": Currency.USD, "ZIG": Currency.ZIG, "ZWG": Currency.ZIG}
# Words people text for a market, mapped to the word in the WFP market name (Mbare Musika is in Harare).
_MARKET_ALIASES = {"HARARE": "MBARE", "MUSIKA": "MBARE"}
_WORD = re.compile(r"[A-Z0-9]+")
_ALLOWED = re.compile(r"[A-Za-z0-9 \t\r\n()\-.,/']*")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.upper())


def _fit(reply: str) -> str:
    return reply if len(reply) <= MAX_REPLY_CHARS else reply[: MAX_REPLY_CHARS - 3].rstrip() + "..."


def _matches(query: list[str], series: SeriesInfo) -> bool:
    crop, market = _words(series.commodity), _words(series.market)
    in_crop = [any(c.startswith(q) for c in crop) for q in query]
    in_market = [any(m.startswith(q) for m in market) for q in query]
    return any(in_crop) and all(c or m for c, m in zip(in_crop, in_market, strict=True))


def _lookup(series: SeriesInfo, provider: MarketDataProvider, today: date) -> str:
    try:
        history = provider.history(series.commodity, series.market, series.currency)
    except MarketDataError:
        return NO_DATA_REPLY
    if not history:
        return NO_DATA_REPLY
    last = history[-1]
    head = (f"{series.commodity.upper()}, {series.market}: {last.price:.2f} {series.currency.value}/{series.unit} "
            f"on {last.observed_on.isoformat()}.")
    age = (today - last.observed_on).days
    if age > STALE_AFTER_DAYS:  # same rule as the planner: do not quote a modelled range as current
        return _fit(f"{head} Old data ({age} days); fair range not quoted.")
    try:
        band = provider.predict_band(series.commodity, series.market, today, series.currency)
    except MarketDataError:
        return _fit(f"{head} Fair range unavailable.")
    return _fit(f"{head} Fair range {band.low:.2f}-{band.high:.2f} (modelled). Src: {band.provenance}")


def _answer(query: list[str], currency: Currency, provider: MarketDataProvider, today: date) -> str:
    catalogue = list(provider.catalogue())
    query = [_MARKET_ALIASES.get(q, q) for q in query]
    found = [s for s in catalogue if s.currency is currency and _matches(query, s)]
    # A crop named in full ("MAIZE") beats longer names that merely start with it ("MAIZE MEAL ...").
    exact = [s for s in found if set(_words(s.commodity)) <= set(query)]
    found = exact or found
    if not found:
        markets = {w for s in catalogue for w in _words(s.market)}
        only_market = all(any(m.startswith(q) for m in markets) for q in query)
        return HELP_REPLY if only_market else NO_DATA_REPLY
    crops = sorted({s.commodity.upper() for s in found})
    if len(crops) > 1:
        return _fit("Be more specific: " + " / ".join(crops))
    if len(found) > 1:
        return _fit("Add a market: " + " / ".join(sorted({s.market for s in found})))
    return _lookup(found[0], provider, today)


BAYS_REPLY = ("Mbare arrival windows (modelled): 04:00-05:30 early low queue, "
              "11:00-13:00 calm. Avoid 06:00-08:30 peak. Advisory only.")


def _list_crops(provider: MarketDataProvider) -> str:
    crops = sorted({s.commodity.title() for s in provider.catalogue()})
    if not crops:
        return NO_DATA_REPLY
    return _fit("Crops: " + ", ".join(crops) + ". Send: PRICE <crop> <market> <USD|ZIG>")


def _list_markets(provider: MarketDataProvider) -> str:
    markets = sorted({s.market for s in provider.catalogue()})
    if not markets:
        return NO_DATA_REPLY
    return _fit("Markets: " + ", ".join(markets) + ". Send: PRICE <crop> <market> <USD|ZIG>")


def handle(text: str, provider: MarketDataProvider | None, today: date) -> str:
    """Reply to one inbound SMS. Total: never raises, never echoes ``text``, always <= 160 chars."""
    if not isinstance(text, str):
        return HELP_REPLY
    text = unicodedata.normalize("NFKC", text)
    if len(text) > MAX_INPUT_CHARS:
        return TOO_LONG_REPLY
    if not _ALLOWED.fullmatch(text):
        return UNSUPPORTED_REPLY
    words = _words(text)
    if not words:
        return HELP_REPLY
    cmd = words[0]
    if cmd in ("CROPS", "LIST") and len(words) == 1:
        if provider is None:
            return UNAVAILABLE_REPLY
        try:
            return _list_crops(provider)
        except Exception:  # noqa: BLE001 - safe fixed reply
            return UNAVAILABLE_REPLY
    if cmd == "MARKETS" and len(words) == 1:
        if provider is None:
            return UNAVAILABLE_REPLY
        try:
            return _list_markets(provider)
        except Exception:  # noqa: BLE001 - safe fixed reply
            return UNAVAILABLE_REPLY
    if cmd in ("BAYS", "ARRIVAL") and len(words) == 1:
        return _fit(BAYS_REPLY)
    if len(words) < 2 or cmd != "PRICE":
        return HELP_REPLY
    if words[-1] not in _CURRENCIES:
        return ASK_CURRENCY_REPLY
    query = words[1:-1]
    if not query:
        return HELP_REPLY
    if provider is None:
        return UNAVAILABLE_REPLY
    try:
        return _answer(query, _CURRENCIES[words[-1]], provider, today)
    except Exception:  # noqa: BLE001 - an SMS gateway must always get a safe, fixed reply
        return UNAVAILABLE_REPLY
