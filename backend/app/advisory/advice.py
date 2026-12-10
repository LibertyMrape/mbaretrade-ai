"""``advise(public_brief, band)``: an opening-anchor suggestion from public data only.

Inputs are the brief's *public* fields and a FairPriceBand. There is no parameter through which a
reservation price could arrive, and this module never imports the policy layer (ADR-0008).

Units. A band is per its own unit (e.g. ``kg``). If the brief trades in a pack of that unit
(``50 kg bag``, ``2-litre bottle``) the band edge is multiplied by the pack size. That is a
quantity scaling, not a currency conversion (ADR-0003 still holds: a band in another currency is
never used). Any other unit pair is incomparable and yields no anchor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from app.domain.trading.brief import PublicBrief, Role
from app.domain.trading.money import CENT
from app.domain.trading.offer import normalise_unit
from app.market.contracts import FairPriceBand

_FAMILIES = {"kg": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg",
             "l": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l"}
_PACK = re.compile(r"^(\d{1,4}(?:\.\d{1,2})?)\s*(?:-\s*)?([a-z]+)\b")


_REASONS = {
    "currency_mismatch": "The band is in {band_cur}, the deal is in {brief_cur}; no conversion is made.",
    "unit_mismatch": "The band unit ({band_unit}) is not comparable with the deal unit ({brief_unit}).",
}


@dataclass(frozen=True, slots=True)
class Advice:
    """A suggestion only. ``suggested_opening`` is None when the band is not usable for this brief."""

    applicable: bool
    suggested_opening: Decimal | None
    reason: str  # band_edge | currency_mismatch | unit_mismatch
    text: str
    provenance: str
    model_version: str
    basis: str = "modelled"


def _pack_factor(brief_unit: str, band_unit: str) -> Decimal | None:
    """How many band units are in one brief unit, or None if they are not comparable."""
    b, u = normalise_unit(brief_unit), normalise_unit(band_unit)
    if b == u:
        return Decimal(1)
    family = _FAMILIES.get(u)
    m = _PACK.match(b)
    if family is None or m is None or _FAMILIES.get(m.group(2)) != family:
        return None
    size = Decimal(m.group(1))
    return size if size > 0 else None


def _summary(band: FairPriceBand) -> str:
    c = band.currency.value
    return (f"Fair price range (modelled, not measured) for {band.commodity} at {band.market} "
            f"on {band.on.isoformat()}: "
            f"{band.low:.2f}-{band.high:.2f} {c} per {band.unit} (mid {band.mid:.2f}). Source: {band.provenance}.")


def _not_applicable(public: PublicBrief, band: FairPriceBand, reason: str) -> Advice:
    why = _REASONS[reason].format(band_cur=band.currency.value, brief_cur=public.currency.value,
                                  band_unit=band.unit, brief_unit=public.unit)
    return Advice(False, None, reason, f"{_summary(band)} {why} No opening suggestion.",
                  band.provenance, band.model_version)


def advise(public: PublicBrief, band: FairPriceBand) -> Advice:
    """Suggest opening at the band edge that favours our role: buyer at ``low``, seller at ``high``."""
    if not isinstance(public, PublicBrief):  # e.g. a private AgentBrief passed by mistake
        raise TypeError("advise() takes the public brief only")
    if not isinstance(band, FairPriceBand):
        raise TypeError("advise() takes a FairPriceBand")
    if band.currency is not public.currency:
        return _not_applicable(public, band, "currency_mismatch")
    factor = _pack_factor(public.unit, band.unit)
    if factor is None:
        return _not_applicable(public, band, "unit_mismatch")
    if public.role is Role.BUYER:
        opening = max(CENT, (band.low * factor).quantize(CENT, rounding=ROUND_FLOOR))
    else:
        opening = (band.high * factor).quantize(CENT, rounding=ROUND_CEILING)
    text = (f"{_summary(band)} Suggested opening: {opening:.2f} {public.currency.value} per {public.unit}. "
            "Advisory only: the agent's own limit check still decides every offer.")
    return Advice(True, opening, "band_edge", text, band.provenance, band.model_version)
