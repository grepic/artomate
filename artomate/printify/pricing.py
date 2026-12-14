"""Retail price from Printify production cost."""

from __future__ import annotations

import math


def retail_price_cents(
    cost_cents: int,
    margin_percent: float = 60.0,
    min_profit_cents: int = 500,
    ending_cents: int = 99,
) -> int:
    """Price = cost plus margin, at least cost plus a minimum profit,
    rounded up so it ends in ``ending_cents`` (for example 24.99).

    >>> retail_price_cents(1200, 60, 500, 99)
    1999
    """
    if cost_cents <= 0:
        raise ValueError("cost must be positive")
    raw = max(cost_cents * (1 + margin_percent / 100.0), cost_cents + min_profit_cents)
    ending = ending_cents % 100
    whole = math.ceil((raw - ending) / 100.0)
    price = whole * 100 + ending
    if price < raw:  # pragma: no cover - guarded by ceil, kept for safety
        price += 100
    return int(price)


def format_cents(cents: int | None, currency: str = "USD") -> str:
    if cents is None:
        return "?"
    symbol = "$" if currency == "USD" else ""
    return f"{symbol}{cents / 100:.2f}" + ("" if symbol else f" {currency}")
