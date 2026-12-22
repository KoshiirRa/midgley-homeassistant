"""Fill-up advisor tests (midgley#91 trough / optimal-day logic)."""
from __future__ import annotations

import pytest

from custom_components.midgley.advisor import compute_fill_advice
from custom_components.midgley.const import (
    ACTION_FILL_NOW,
    ACTION_NEUTRAL,
    ACTION_WAIT_TO_FILL,
)

TANK = 15.0


@pytest.mark.parametrize(
    "name,now,days,action,optimal_day,savings,cost_of_waiting",
    [
        # Rising: today is the trough, waiting costs (3.12 - 3.00) x 15 = 1.80.
        ("rising", 3.00, [3.02, 3.05, 3.08, 3.10, 3.12], ACTION_FILL_NOW, 0, 0.0, 1.80),
        # Falling: trough on day 5, savings (3.20 - 2.95) x 15 = 3.75.
        ("falling", 3.20, [3.15, 3.10, 3.05, 3.00, 2.95], ACTION_WAIT_TO_FILL, 5, 3.75, 0.0),
        # Trough in the middle: day 3, savings (3.00 - 2.85) x 15 = 2.25.
        ("trough_mid", 3.00, [2.95, 2.90, 2.85, 2.92, 2.98], ACTION_WAIT_TO_FILL, 3, 2.25, 0.0),
        # Flat: nothing to gain or lose.
        ("flat", 3.00, [3.00, 3.00, 3.00, 3.00, 3.00], ACTION_NEUTRAL, 0, 0.0, 0.0),
    ],
)
def test_price_series(name, now, days, action, optimal_day, savings, cost_of_waiting):
    advice = compute_fill_advice(now, days, TANK)
    assert advice["action"] == action, name
    assert advice["optimal_fill_day"] == optimal_day, name
    assert advice["potential_savings"] == pytest.approx(savings), name
    assert advice["cost_of_waiting"] == pytest.approx(cost_of_waiting), name


def test_trough_price_and_per_gallon():
    advice = compute_fill_advice(3.00, [2.95, 2.90, 2.85, 2.92, 2.98], TANK)
    assert advice["optimal_fill_price"] == 2.85
    assert advice["savings_per_gallon"] == pytest.approx(0.15)


def test_later_trough_below_threshold_is_neutral():
    # (3.000 - 2.995) x 15 = 0.075 < 0.10
    advice = compute_fill_advice(3.000, [2.999, 2.995, 2.998, 3.0, 3.0], TANK)
    assert advice["action"] == ACTION_NEUTRAL
    assert advice["optimal_fill_day"] == 2
    assert 0 < advice["potential_savings"] < 0.10


def test_small_rise_below_threshold_is_neutral():
    # (3.005 - 3.000) x 15 = 0.075 < 0.10
    advice = compute_fill_advice(3.000, [3.001, 3.002, 3.003, 3.004, 3.005], TANK)
    assert advice["action"] == ACTION_NEUTRAL
    assert advice["optimal_fill_day"] == 0


def test_savings_scale_with_tank_size():
    advice = compute_fill_advice(3.20, [3.15, 3.10, 3.05, 3.00, 2.95], 24.0)
    assert advice["potential_savings"] == pytest.approx(6.00)


def test_tie_picks_earliest_day():
    advice = compute_fill_advice(3.10, [3.00, 3.05, 3.00, 3.08, 3.09], TANK)
    assert advice["optimal_fill_day"] == 1
    assert advice["action"] == ACTION_WAIT_TO_FILL


def test_missing_days_are_skipped():
    advice = compute_fill_advice(3.10, [None, "3.00", None, "bad", None], TANK)
    assert advice["optimal_fill_day"] == 2
    assert advice["action"] == ACTION_WAIT_TO_FILL
    assert advice["potential_savings"] == pytest.approx(1.50)


@pytest.mark.parametrize(
    "now,days",
    [(None, [3.0, 3.1, 3.2, 3.3, 3.4]), (3.0, [None] * 5), (3.0, []), (0, [1, 2, 3, 4, 5])],
)
def test_insufficient_data_is_neutral(now, days):
    advice = compute_fill_advice(now, days, TANK)
    assert advice["action"] == ACTION_NEUTRAL
    assert advice["potential_savings"] == 0.0


def test_bad_tank_capacity_gives_zero_savings():
    advice = compute_fill_advice(3.20, [3.15, 3.10, 3.05, 3.00, 2.95], "oops")
    assert advice["potential_savings"] == 0.0
    assert advice["optimal_fill_day"] == 5
