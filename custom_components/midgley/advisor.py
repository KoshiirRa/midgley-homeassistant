"""Fill-up timing advisor (midgley#91 trough / optimal-day logic)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from .const import (
    ACTION_FILL_NOW,
    ACTION_NEUTRAL,
    ACTION_WAIT_TO_FILL,
    ADVISOR_MIN_SAVINGS_DOLLARS,
)


def _to_price(value: Any) -> Optional[float]:
    """Return a positive float price, or None for missing/invalid values."""
    if value is None or isinstance(value, bool):
        return None
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    if price <= 0 or price != price:  # reject non-positive and NaN
        return None
    return price


def compute_fill_advice(
    current_price: Any,
    day_prices: Sequence[Any],
    tank_capacity: Any,
    min_savings: float = ADVISOR_MIN_SAVINGS_DOLLARS,
) -> Dict[str, Any]:
    """Pick the cheapest day to fill up over today plus the 5-day forecast.

    Day 0 is today at ``current_price``; days 1-5 come from ``day_N_price``.
    The optimal fill day is the day with the lowest price (the earliest one on
    a tie).

    * Optimal day is today and waiting would cost at least ``min_savings`` on
      a full tank: ``FILL_UP_NOW``.
    * Optimal day is later and waiting saves at least ``min_savings`` on a
      full tank: ``WAIT_TO_FILL``.
    * Otherwise (flat series, or the difference is below the threshold):
      ``NEUTRAL``.

    ``potential_savings`` is (price now - trough price) x tank size, so it is
    0 when today is the trough. ``cost_of_waiting`` is (highest forecast price
    - price now) x tank size: what you would lose by putting off the fill.
    """
    try:
        tank = max(float(tank_capacity), 0.0)
    except (TypeError, ValueError):
        tank = 0.0

    now = _to_price(current_price)
    series: List[Optional[float]] = [now] + [_to_price(p) for p in list(day_prices)[:5]]
    known = [(day, price) for day, price in enumerate(series) if price is not None]

    result: Dict[str, Any] = {
        "action": ACTION_NEUTRAL,
        "optimal_fill_day": None,
        "optimal_fill_price": None,
        "potential_savings": 0.0,
        "savings_per_gallon": 0.0,
        "cost_of_waiting": 0.0,
    }

    # Without today's price there is nothing to compare against.
    if now is None or len(known) < 2:
        if now is not None:
            result["optimal_fill_day"] = 0
            result["optimal_fill_price"] = round(now, 3)
        return result

    optimal_day, trough = min(known, key=lambda item: (item[1], item[0]))
    future_peak = max(price for day, price in known if day > 0)

    savings_per_gal = max(now - trough, 0.0)
    potential_savings = savings_per_gal * tank
    cost_of_waiting = max(future_peak - now, 0.0) * tank

    # Compare rounded cents so float noise (e.g. 2.59 - 2.49) can't flip the action.
    if optimal_day == 0:
        action = ACTION_FILL_NOW if round(cost_of_waiting, 2) >= min_savings else ACTION_NEUTRAL
    elif round(potential_savings, 2) >= min_savings:
        action = ACTION_WAIT_TO_FILL
    else:
        action = ACTION_NEUTRAL

    result.update(
        {
            "action": action,
            "optimal_fill_day": optimal_day,
            "optimal_fill_price": round(trough, 3),
            "potential_savings": round(potential_savings, 2),
            "savings_per_gallon": round(savings_per_gal, 3),
            "cost_of_waiting": round(cost_of_waiting, 2),
        }
    )
    return result
