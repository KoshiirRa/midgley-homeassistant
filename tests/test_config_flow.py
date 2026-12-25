"""Config, reauth and options flow tests."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.midgley.const import DOMAIN, GATEWAY_URLS

from .conftest import PROD, load_feed, static_url

DEV_URL = GATEWAY_URLS["dev_vm"]


@pytest.fixture
def no_setup():
    """Don't set up the entry the flow creates (it would fetch the feed)."""
    with patch("custom_components.midgley.async_setup_entry", return_value=True) as mock:
        yield mock


async def start(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] == FlowResultType.FORM
    return result


async def test_production_tier_creates_static_entry_without_key(hass, aioclient_mock, no_setup):
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "location_mode": "predefined_metro",
            "locale": "tulsa",
            "gateway_tier": "production",
            "api_key": "should-not-be-stored",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["base_url"] == PROD
    assert result["data"]["feed_type"] == "static"
    assert "api_key" not in result["data"]
    assert result["result"].version == 2
    # Static feeds are not probed during setup.
    assert aioclient_mock.call_count == 0


async def test_dynamic_tier_invalid_key_then_valid(hass, aioclient_mock, no_setup):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", status=401)
    result = await start(hass)
    user_input = {
        "location_mode": "predefined_metro",
        "locale": "national",
        "gateway_tier": "dev_vm",
        "api_key": "bad-key",
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert aioclient_mock.mock_calls[-1][3]["X-API-Key"] == "bad-key"

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_national"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**user_input, "api_key": "good-key"})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["feed_type"] == "dynamic"
    assert result["data"]["api_key"] == "good-key"
    assert result["data"]["base_url"] == DEV_URL


async def test_dynamic_tier_unreachable(hass, aioclient_mock, no_setup):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", status=502)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"location_mode": "predefined_metro", "locale": "national", "gateway_tier": "dev_vm"},
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_custom_tier_requires_url_and_stores_feed_type(hass, aioclient_mock, no_setup):
    result = await start(hass)
    base = {"location_mode": "predefined_metro", "locale": "national", "gateway_tier": "custom"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**base, "base_url": ""})
    assert result["errors"] == {"base_url": "empty_url"}

    aioclient_mock.get("https://midgley.example.invalid/api/v1/combined", json=load_feed("combined_national"))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**base, "base_url": "https://midgley.example.invalid/", "feed_type": "dynamic", "api_key": "k"},
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["base_url"] == "https://midgley.example.invalid"
    assert result["data"]["feed_type"] == "dynamic"
    assert result["data"]["api_key"] == "k"


async def test_reauth_updates_key(hass, aioclient_mock, no_setup):
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="midgley_metro_national",
        data={
            "gateway_tier": "dev_vm",
            "base_url": DEV_URL,
            "feed_type": "dynamic",
            "location_mode": "predefined_metro",
            "locale": "national",
            "tank_capacity": 15.0,
            "api_key": "expired",
        },
    )
    entry.add_to_hass(hass)
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_national"))

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "fresh"})
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["api_key"] == "fresh"


async def test_options_flow_keeps_key_when_omitted(hass, aioclient_mock):
    aioclient_mock.get(f"{DEV_URL}/api/v1/combined", json=load_feed("combined_national"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="midgley_metro_national",
        data={
            "gateway_tier": "dev_vm",
            "base_url": DEV_URL,
            "feed_type": "dynamic",
            "location_mode": "predefined_metro",
            "locale": "national",
            "tank_capacity": 15.0,
            "api_key": "keep-me",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    assert "api_key" in result["data_schema"].schema

    result = await hass.config_entries.options.async_configure(result["flow_id"], {"tank_capacity": 20.0})
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.options == {"tank_capacity": 20.0, "api_key": "keep-me"}


async def test_options_flow_static_has_no_key_field(hass, aioclient_mock):
    aioclient_mock.get(static_url("national"), json=load_feed("combined_national"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="midgley_metro_national",
        data={
            "gateway_tier": "production",
            "base_url": PROD,
            "feed_type": "static",
            "location_mode": "predefined_metro",
            "locale": "national",
            "tank_capacity": 15.0,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "api_key" not in result["data_schema"].schema
