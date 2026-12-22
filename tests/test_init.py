"""Setup, fetching, fallback, auth and payload tests."""
from __future__ import annotations

from typing import Any, Dict

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.midgley.const import DOMAIN

from .conftest import PROD, load_feed, static_url

DEV_URL = "http://gateway.test:8000"
API_KEY = "test-key-0123456789"


def entry_data(**overrides: Any) -> Dict[str, Any]:
    data = {
        "gateway_tier": "production",
        "base_url": PROD,
        "feed_type": "static",
        "location_mode": "predefined_metro",
        "locale": "national",
        "latitude": None,
        "longitude": None,
        "zip_code": None,
        "tank_capacity": 15.0,
    }
    data.update(overrides)
    return data


async def setup_entry(hass: HomeAssistant, data: Dict[str, Any], **kwargs: Any) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, version=2, data=data, unique_id=kwargs.pop("unique_id", "midgley_test"), **kwargs)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def state_of(hass: HomeAssistant, entry: MockConfigEntry, key: str, platform: str = "sensor"):
    unique_id = f"{DOMAIN}_{entry.entry_id}_{key}"
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity_id, f"no entity for {unique_id}"
    return hass.states.get(entity_id)


def binary_state(hass: HomeAssistant, locale: str):
    entity_id = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{DOMAIN}_{locale}_fill_recommendation"
    )
    assert entity_id
    return hass.states.get(entity_id)


async def test_fresh_install_static_national(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national"))
    entry = await setup_entry(hass, entry_data())

    assert entry.state is ConfigEntryState.LOADED
    assert aioclient_mock.call_count == 1
    method, url, _, headers = aioclient_mock.mock_calls[0]
    assert str(url) == f"{PROD}/api/v1/combined_national.json"
    assert "X-API-Key" not in (headers or {})

    assert float(state_of(hass, entry, "current_price").state) == pytest.approx(3.361)
    assert state_of(hass, entry, "data_source").state == "live"


@pytest.mark.parametrize(
    "overrides",
    [
        {"location_mode": "gps_coordinates", "latitude": 36.10, "longitude": -95.90, "locale": "tulsa"},
        {"location_mode": "zip_code", "zip_code": "74103", "locale": "tulsa"},
        {"location_mode": "predefined_metro", "locale": "tulsa"},
    ],
)
async def test_fresh_install_static_resolved_metro(hass, aioclient_mock, overrides):
    aioclient_mock.get(static_url("tulsa"), json=load_feed("combined_tulsa"))
    entry = await setup_entry(hass, entry_data(**overrides))

    assert entry.state is ConfigEntryState.LOADED
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [static_url("tulsa")]
    current = state_of(hass, entry, "current_price")
    assert float(current.state) == pytest.approx(2.595)
    assert current.attributes["served_granularity"] == "METRO"
    assert current.attributes["is_fallback_granularity"] is False
    assert current.attributes["cache_status"] == "HIT_FRESH"


async def test_static_unpublished_feed_falls_back_to_national(hass, aioclient_mock):
    aioclient_mock.get(static_url("chicago"), status=404, text="<html>Not found</html>")
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national"))
    entry = await setup_entry(
        hass,
        entry_data(location_mode="gps_coordinates", latitude=41.95, longitude=-87.75, locale="chicago"),
    )

    assert entry.state is ConfigEntryState.LOADED
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [
        static_url("chicago"),
        static_url("national"),
    ]
    source = state_of(hass, entry, "data_source")
    assert source.state == "fallback"
    assert source.attributes["is_locale_fallback"] is True
    assert source.attributes["requested_locale"] == "chicago"
    assert source.attributes["served_locale"] == "national"
    assert "404" in source.attributes["fallback_reason"]
    assert state_of(hass, entry, "current_price").attributes["data_source_status"] == "fallback"
    assert float(state_of(hass, entry, "current_price").state) == pytest.approx(3.361)
    # Devices are named after the requested hub, not after the national stand-in.
    assert binary_state(hass, "chicago").entity_id == (
        "binary_sensor.midgley_fuel_intelligence_greater_chicago_metro_hub_il_in_fill_tank_advisory_alert"
    )
    assert state_of(hass, entry, "current_price").entity_id.startswith(
        "sensor.midgley_fuel_intelligence_greater_chicago_metro_hub_il_in_"
    )


async def test_static_national_missing_retries_setup(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), status=404, text="Midgley Has Moved")
    entry = await setup_entry(hass, entry_data())
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_dynamic_sends_api_key(hass, aioclient_mock):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_tulsa"))
    entry = await setup_entry(
        hass,
        entry_data(gateway_tier="dev_vm", base_url=DEV_URL, feed_type="dynamic", locale="tulsa", api_key=API_KEY),
    )

    assert entry.state is ConfigEntryState.LOADED
    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert url.path == "/api/v1/combined"
    assert url.query["locale"] == "tulsa"
    assert headers["X-API-Key"] == API_KEY


async def test_dynamic_sends_coordinates(hass, aioclient_mock):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_tulsa"))
    await setup_entry(
        hass,
        entry_data(
            gateway_tier="custom",
            base_url=DEV_URL,
            feed_type="dynamic",
            location_mode="gps_coordinates",
            latitude=41.95,
            longitude=-87.75,
            locale="chicago",
        ),
    )
    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert url.query["lat"] == "41.95"
    assert url.query["lon"] == "-87.75"
    assert "X-API-Key" not in headers


async def test_options_api_key_overrides_entry_data(hass, aioclient_mock):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_tulsa"))
    await setup_entry(
        hass,
        entry_data(gateway_tier="dev_vm", base_url=DEV_URL, feed_type="dynamic", api_key="old-key"),
        options={"api_key": "new-key", "tank_capacity": 15.0},
    )
    assert aioclient_mock.mock_calls[0][3]["X-API-Key"] == "new-key"


async def test_static_never_sends_api_key(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national"))
    await setup_entry(hass, entry_data(api_key=API_KEY))
    assert "X-API-Key" not in aioclient_mock.mock_calls[0][3]


@pytest.mark.parametrize("status", [401, 403])
async def test_dynamic_auth_error_starts_reauth(hass, aioclient_mock, caplog, status):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", status=status, json={"detail": "Invalid API key"})
    entry = await setup_entry(
        hass,
        entry_data(gateway_tier="dev_vm", base_url=DEV_URL, feed_type="dynamic", api_key=API_KEY),
    )

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(flow["context"]["source"] == "reauth" for flow in flows)
    assert API_KEY not in caplog.text


async def test_feed_without_new_fields(hass, aioclient_mock):
    aioclient_mock.get(static_url("tulsa"), json=load_feed("combined_legacy"))
    entry = await setup_entry(hass, entry_data(locale="tulsa"))

    assert entry.state is ConfigEntryState.LOADED
    current = state_of(hass, entry, "current_price")
    assert float(current.state) == pytest.approx(2.899)
    assert current.attributes["source"] == "AAA Metro Daily CSV (Tulsa, OK)"
    assert current.attributes["is_fallback_granularity"] is None
    assert current.attributes["cache_status"] is None

    forecast = state_of(hass, entry, "predicted_price_5d")
    assert float(forecast.state) == pytest.approx(2.95)
    assert forecast.attributes["directional_hit_rate_historical"] is None
    assert forecast.attributes["calibration_method"] is None
    assert forecast.attributes["day_1_price"] is None

    action = state_of(hass, entry, "action")
    assert action.attributes["driver_summary"] is None
    assert action.attributes["key_drivers"] == [
        {"description": "Refinery maintenance season"},
        {"description": "Rising NYMEX RBOB futures"},
    ]
    # Without a daily path the 5-day target stands in for day 5: 2.899 -> 2.95 is a rise.
    assert action.state == "FILL_UP_NOW"
    assert state_of(hass, entry, "data_source").state == "live"


async def test_new_payload_fields_exposed(hass, aioclient_mock):
    aioclient_mock.get(static_url("tulsa"), json=load_feed("combined_tulsa"))
    entry = await setup_entry(hass, entry_data(locale="tulsa"))

    forecast = state_of(hass, entry, "predicted_price_5d")
    assert forecast.attributes["directional_hit_rate_historical"] == pytest.approx(0.4634)
    assert forecast.attributes["historical_mae_dollars"] == pytest.approx(0.2802)
    assert forecast.attributes["calibration_method"] == "conformal"

    action = state_of(hass, entry, "action")
    assert action.attributes["driver_summary"].startswith("Tulsa OK forecast")
    first = action.attributes["key_drivers"][0]
    assert first["impact_dollars"] == pytest.approx(-0.002)
    assert first["share_pct"] == pytest.approx(30.0)
    assert "optimal_fill_day" in action.attributes

    source = state_of(hass, entry, "data_source")
    assert source.attributes["requested_granularity"] == "METRO"
    assert source.attributes["feed_type"] == "static"


async def test_stale_feed_timestamp_reports_stale(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national", fresh=False) | {"timestamp": "2020-01-01T00:00:00"})
    entry = await setup_entry(hass, entry_data())
    assert state_of(hass, entry, "data_source").state == "stale"


async def test_refresh_error_keeps_cached_data_marked_stale(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national"))
    entry = await setup_entry(hass, entry_data())
    coordinator = hass.data[DOMAIN][entry.entry_id]

    aioclient_mock.clear_requests()
    aioclient_mock.get(static_url("national"), status=500)
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert float(state_of(hass, entry, "current_price").state) == pytest.approx(3.361)
    source = state_of(hass, entry, "data_source")
    assert source.state == "stale"
    assert source.attributes["is_stale_cache"] is True


@pytest.mark.parametrize(
    "days,action,binary,optimal_day,savings",
    [
        ([3.40, 3.45, 3.50, 3.55, 3.60], "FILL_UP_NOW", "on", 0, 0.0),
        ([3.30, 3.25, 3.20, 3.15, 3.10], "WAIT_TO_FILL", "off", 5, 3.915),
        ([3.30, 3.20, 3.10, 3.25, 3.35], "WAIT_TO_FILL", "off", 3, 3.915),
        ([3.361, 3.361, 3.361, 3.361, 3.361], "NEUTRAL", "off", 0, 0.0),
    ],
)
async def test_advisor_drives_sensors(hass, aioclient_mock, days, action, binary, optimal_day, savings):
    feed = load_feed("combined_national")
    for day, price in enumerate(days, start=1):
        feed["forecast"][f"day_{day}_price"] = price
    aioclient_mock.get(static_url("national"), json=feed)
    entry = await setup_entry(hass, entry_data())

    action_state = state_of(hass, entry, "action")
    assert action_state.state == action
    assert action_state.attributes["optimal_fill_day"] == optimal_day
    # (3.361 - trough) x 15, rounded to cents
    assert float(state_of(hass, entry, "potential_savings").state) == pytest.approx(savings, abs=0.006)
    alert = binary_state(hass, "national")
    assert alert.state == binary
    assert alert.attributes["optimal_fill_day"] == optimal_day


async def test_options_tank_capacity_used(hass, aioclient_mock):
    feed = load_feed("combined_national")
    for day, price in enumerate([3.30, 3.25, 3.20, 3.15, 3.10], start=1):
        feed["forecast"][f"day_{day}_price"] = price
    aioclient_mock.get(static_url("national"), json=feed)
    entry = await setup_entry(hass, entry_data(), options={"tank_capacity": 30.0})
    # (3.361 - 3.10) x 30
    assert float(state_of(hass, entry, "potential_savings").state) == pytest.approx(7.83)


async def test_documented_entity_ids_match(hass, aioclient_mock):
    """README and API_CONTRACT list the entity IDs a Tulsa metro entry really gets."""
    import re
    from pathlib import Path

    aioclient_mock.get(static_url("tulsa"), json=load_feed("combined_tulsa"))
    entry = await setup_entry(hass, entry_data(locale="tulsa"), unique_id="midgley_metro_tulsa")
    actual = {
        ent.entity_id for ent in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert len(actual) == 10

    root = Path(__file__).parent.parent
    pattern = re.compile(r"(?:binary_sensor|sensor)\.midgley_fuel_intelligence_tulsa_metro_area_ok_[a-z0-9_]+")
    for doc in ("README.md", "docs/API_CONTRACT.md"):
        documented = set(pattern.findall((root / doc).read_text(encoding="utf-8")))
        assert documented <= actual, f"{doc} lists unknown entity IDs: {documented - actual}"
    contract = set(pattern.findall((root / "docs/API_CONTRACT.md").read_text(encoding="utf-8")))
    assert contract == actual
