"""The reservation-price invariant. This is the single place the boundary is defined.

Buyer:  accepted_unit_price <= max_buy_price
Seller: accepted_unit_price >= min_sell_price
"""

from __future__ import annotations

from decimal import Decimal

from app.domain.trading.brief import ReservationPrice, Role


def within_reservation(role: Role, reservation: ReservationPrice, unit_price: Decimal) -> bool:
    limit = reservation.reveal_to_policy()
    if role is Role.BUYER:
        return unit_price <= limit
    return unit_price >= limit


def better_for(role: Role, a: Decimal, b: Decimal) -> bool:
    """True if price ``a`` is at least as good as ``b`` for ``role``."""
    return a <= b if role is Role.BUYER else a >= b
