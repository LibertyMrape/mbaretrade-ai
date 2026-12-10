"""Seam 3 (a): ``advise`` has no way to receive, read or return the reservation price."""

import dataclasses
import inspect
import typing
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import app.advisory as advisory_pkg
from app.advisory import Advice, advise
from app.domain.trading.brief import AgentBrief, PublicBrief, ReservationPrice, Role
from app.domain.trading.money import Currency
from app.market.contracts import FairPriceBand

ADVISORY_DIR = Path(advisory_pkg.__file__).resolve().parent
SECRET_WORDS = ("reservation", "limit", "reveal")


def _public(role=Role.BUYER) -> PublicBrief:
    return PublicBrief("T1", role, "Maize", "kg", Currency.USD, Decimal("0.30"), Decimal("0.60"), "g", 5, "s")


def _band() -> FairPriceBand:
    return FairPriceBand("maize", "Harare (Mbare)", "kg", Currency.USD, date(2026, 11, 1), Decimal("0.40"),
                         Decimal("0.45"), Decimal("0.52"), Decimal("0.80"), "m1", "WFP")


def test_signature_takes_only_a_public_brief_and_a_band():
    params = inspect.signature(advise).parameters
    assert list(params) == ["public", "band"]
    hints = typing.get_type_hints(advise)
    assert hints["public"] is PublicBrief
    assert hints["band"] is FairPriceBand
    assert hints["return"] is Advice


@pytest.mark.parametrize("cls", [PublicBrief, FairPriceBand, Advice])
def test_no_input_or_output_type_has_a_reservation_field(cls):
    hints = typing.get_type_hints(cls)
    for f in dataclasses.fields(cls):
        assert hints[f.name] is not ReservationPrice
        assert not any(w in f.name.lower() for w in SECRET_WORDS), f.name


def test_a_full_agent_brief_is_refused():
    """Passing the private AgentBrief (which carries the reservation) by mistake fails loudly."""
    agent_brief = AgentBrief(public=_public(), reservation=ReservationPrice("0.50"))
    with pytest.raises(TypeError):
        advise(agent_brief, _band())  # type: ignore[arg-type]


def test_advise_never_calls_reveal_to_policy(monkeypatch):
    def tripwire(self):
        raise AssertionError("advisory read the reservation price")

    monkeypatch.setattr(ReservationPrice, "reveal_to_policy", tripwire)
    for role in Role:
        assert advise(_public(role), _band()).applicable


def test_advisory_source_never_touches_the_secret_accessors():
    sources = list(ADVISORY_DIR.rglob("*.py"))
    assert sources
    for path in sources:
        text = path.read_text(encoding="utf-8")
        for banned in ("reveal_to_policy", "ReservationPrice", ".reservation", "app.domain.policies"):
            assert banned not in text, f"{path.name} mentions {banned}"
