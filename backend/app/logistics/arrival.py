"""``recommend_arrival``: rank hourly arrival slots by a modelled congestion proxy plus perishability.

    congestion(h) = min(1, hourly[h] * day_factor[weekday])
    freshness(h)  = perish_weight * (h - first_slot) / (last_slot - first_slot)   (later = staler)
    score(h)      = weight_congestion * congestion(h) + weight_freshness * freshness(h)   (lower is better)
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from app.market.contracts import FairPriceBand

TWO_DP = Decimal("0.01")
BASIS = "modelled"
DEFAULT_PROFILE_PATH = Path(__file__).with_name("congestion_profile.json")
MAX_TOP_N = 24
MAX_NAME_CHARS = 80
# Commodity names are untrusted input: letters, digits, spaces and a little punctuation only.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ()\-,./']*")


def clean_name(raw: object, field: str = "commodity") -> str:
    """Validate an untrusted commodity/market name. Raises ValueError; never echoes the input."""
    if not isinstance(raw, str):
        raise ValueError(f"{field} must be text")
    name = re.sub(" +", " ", raw).strip()
    if not name or len(name) > MAX_NAME_CHARS or not _NAME.fullmatch(name):
        raise ValueError(f"{field} is not a valid name")
    return name


@dataclass(frozen=True)
class CongestionProfile:
    version: str
    assumptions: tuple[str, ...]
    open_hour: int
    close_hour: int
    hourly: Mapping[int, Decimal]
    day_factor: Mapping[int, Decimal]  # 0 = Monday ... 6 = Sunday; missing days = 1
    weight_congestion: Decimal
    weight_freshness: Decimal
    perishability_weight: Mapping[str, Decimal]
    commodity_perishability: Mapping[str, str]  # keyword -> class
    default_perishability: str
    band_max_age_days: int

    def perishability_of(self, commodity: str) -> str:
        name = commodity.lower()
        for keyword in sorted(self.commodity_perishability, key=lambda k: (-len(k), k)):
            if keyword in name:
                return self.commodity_perishability[keyword]
        return self.default_perishability


def _dec(raw: object, what: str, lo: Decimal | None = Decimal(0), hi: Decimal | None = None) -> Decimal:
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{what} must be a decimal string")
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        raise ValueError(f"{what} is not a number") from None
    if not value.is_finite() or (lo is not None and value < lo) or (hi is not None and value > hi):
        raise ValueError(f"{what} is out of range")
    return value


def load_profile(path: str | Path) -> CongestionProfile:
    """Load and validate a congestion proxy config. Raises ValueError on anything malformed."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"), parse_float=str)
    try:
        if raw.get("basis") != BASIS:
            raise ValueError("a congestion profile must declare basis 'modelled'")
        assumptions = tuple(str(a) for a in raw["assumptions"])
        if not assumptions:
            raise ValueError("assumptions must be stated")
        open_h, close_h = int(raw["open_hour"]), int(raw["close_hour"])
        if not 0 <= open_h < close_h <= 24:
            raise ValueError("need 0 <= open_hour < close_hour <= 24")
        hourly = {int(h): _dec(v, "hourly", Decimal(0), Decimal(1)) for h, v in raw["hourly"].items()}
        if not set(range(open_h, close_h)) <= set(hourly):
            raise ValueError("hourly must cover every open hour")
        day_factor = {int(d): _dec(v, "day_factor", Decimal(0), Decimal(3)) for d, v in raw["day_factor"].items()}
        if set(day_factor) != set(range(7)):
            raise ValueError("day_factor must cover days 0-6")
        perish_w = {str(k): _dec(v, "perishability_weight", Decimal(0), Decimal(1))
                    for k, v in raw["perishability_weight"].items()}
        commodity_p = {str(k).lower(): str(v) for k, v in raw["commodity_perishability"].items()}
        default_p = str(raw["default_perishability"])
        if default_p not in perish_w or any(v not in perish_w for v in commodity_p.values()):
            raise ValueError("unknown perishability class")
        max_age = int(raw["band_max_age_days"])
        if max_age < 1:
            raise ValueError("band_max_age_days must be positive")
        return CongestionProfile(
            version=str(raw["version"]), assumptions=assumptions, open_hour=open_h, close_hour=close_h,
            hourly=hourly, day_factor=day_factor,
            weight_congestion=_dec(raw["weights"]["congestion"], "weights"),
            weight_freshness=_dec(raw["weights"]["freshness"], "weights"),
            perishability_weight=perish_w, commodity_perishability=commodity_p,
            default_perishability=default_p, band_max_age_days=max_age,
        )
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"malformed congestion profile ({type(e).__name__})") from None


@lru_cache(maxsize=1)
def default_profile() -> CongestionProfile:
    return load_profile(DEFAULT_PROFILE_PATH)


@dataclass(frozen=True)
class Slot:
    start: str
    end: str
    congestion_index: Decimal
    perishability: str
    score: Decimal
    reasons: tuple[str, ...]
    basis: str = BASIS


def _q(x: Decimal) -> Decimal:
    return x.quantize(TWO_DP, rounding=ROUND_HALF_EVEN)


def _reasons(congestion: Decimal, perish: str, hour_offset: int) -> tuple[str, ...]:
    level = "low" if congestion < Decimal("0.34") else "moderate" if congestion < Decimal("0.67") else "high"
    return (
        f"Modelled congestion {level} ({_q(congestion)} on a 0-1 proxy scale, not measured traffic).",
        f"Perishability {perish}: " + ("earliest slot keeps produce freshest." if hour_offset == 0
                                       else f"{hour_offset} h after opening."),
    )


def band_note(band: FairPriceBand, day: date, max_age_days: int, observed_on: date | None = None) -> str:
    """Price context for the trip. Freshness is judged by ``observed_on``, the last real observation
    the band is anchored on (falls back to ``band.on``). A stale band is flagged, not quoted."""
    anchor = observed_on or band.on
    age = (day - anchor).days
    if age > max_age_days:
        return (f"Price data is {age} days old (last observed {anchor.isoformat()}); "
                "check current prices on arrival.")
    return (f"Fair price range (modelled) {band.low:.2f}-{band.high:.2f} {band.currency.value} per {band.unit}"
            f", last observed {anchor.isoformat()}; source {band.provenance}.")


def recommend_arrival(commodity: str, day: date, *, profile: CongestionProfile | None = None, top_n: int = 3,
                      band: FairPriceBand | None = None, band_observed_on: date | None = None) -> list[Slot]:
    """Best ``top_n`` hourly arrival slots on ``day``, lowest modelled score first.

    ``band`` adds price context to every slot's reasons; it never changes the ranking."""
    commodity = clean_name(commodity)
    if not isinstance(day, date):
        raise TypeError("day must be a date")
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= MAX_TOP_N:
        raise ValueError(f"top_n must be between 1 and {MAX_TOP_N}")
    p = profile if profile is not None else default_profile()
    perish = p.perishability_of(commodity)
    pw = p.perishability_weight[perish]
    factor = p.day_factor.get(day.weekday(), Decimal(1))
    first, last = p.open_hour, p.close_hour - 1
    span = Decimal(max(1, last - first))
    ranked = []
    for h in range(first, p.close_hour):
        congestion = min(Decimal(1), p.hourly[h] * factor)
        fresh = pw * Decimal(h - first) / span
        score = p.weight_congestion * congestion + p.weight_freshness * fresh
        ranked.append((score, h, congestion))
    ranked.sort(key=lambda t: (t[0], t[1]))
    extra = (band_note(band, day, p.band_max_age_days, band_observed_on),) if band is not None else ()
    return [Slot(f"{h:02d}:00", f"{h + 1:02d}:00", _q(c), perish, _q(s), _reasons(c, perish, h - first) + extra)
            for s, h, c in ranked[:top_n]]
