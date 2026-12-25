"""Config-entry migration tests (0.2.x version 1 -> 0.3.0 version 2)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.midgley import migrate_v1_entry_data
from custom_components.midgley.const import DOMAIN

from .conftest import PROD, load_feed, static_url

OLD_URL = "https://koshiirra.github.io/midgley"


def v1_data(**overrides):
    data = {
        "gateway_tier": "production",
        "base_url": OLD_URL,
        "location_mode": "predefined_metro",
        "locale": "tulsa",
        "latitude": None,
        "longitude": None,
        "zip_code": None,
        "tank_capacity": 15.0,
    }
    data.update(overrides)
    return data


def test_migrate_production_entry():
    new = migrate_v1_entry_data(v1_data())
    assert new["base_url"] == PROD
    assert new["gateway_tier"] == "production"
    assert new["feed_type"] == "static"
    assert new["locale"] == "tulsa"
    assert "unique_id_locale" not in new


def test_migrate_old_url_on_custom_tier():
    new = migrate_v1_entry_data(v1_data(gateway_tier="custom", base_url=f"{OLD_URL}/"))
    assert new["base_url"] == PROD
    assert new["gateway_tier"] == "production"
    assert new["feed_type"] == "static"


def test_migrate_production_tier_with_other_url():
    new = migrate_v1_entry_data(v1_data(base_url="https://example.invalid"))
    assert new["base_url"] == PROD


def test_migrate_dynamic_tiers_keep_url():
    new = migrate_v1_entry_data(v1_data(gateway_tier="dev_vm", base_url="http://10.0.0.5:8000"))
    assert new["base_url"] == "http://10.0.0.5:8000"
    assert new["feed_type"] == "dynamic"
    new = migrate_v1_entry_data(v1_data(gateway_tier="dwarvenbard", base_url="https://local-dev.dwarvenbard.com"))
    assert new["feed_type"] == "dynamic"


def test_migrate_custom_tier_keeps_sniffed_feed_type():
    static = migrate_v1_entry_data(v1_data(gateway_tier="custom", base_url="https://someone.github.io/feeds"))
    assert static["feed_type"] == "static"
    assert static["base_url"] == "https://someone.github.io/feeds"
    dynamic = migrate_v1_entry_data(v1_data(gateway_tier="custom", base_url="https://api.example.invalid"))
    assert dynamic["feed_type"] == "dynamic"


def test_migrate_greenville_to_charlotte():
    new = migrate_v1_entry_data(v1_data(locale="greenville"))
    assert new["locale"] == "charlotte"
    assert new["unique_id_locale"] == "greenville"


async def test_v1_greenville_entry_migrates_and_keeps_entities(hass, aioclient_mock):
    """An 0.2.0 entry on the old URL with locale greenville comes up with no reconfiguration."""
    aioclient_mock.get(static_url("charlotte"), json=load_feed("combined_charlotte"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id="midgley_metro_greenville",
        title="Midgley (Greenville-Spartanburg, SC (Colonial Pipeline))",
        data=v1_data(locale="greenville"),
    )
    entry.add_to_hass(hass)

    # Entities as 0.2.0 registered them.
    registry = er.async_get(hass)
    binary = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        "midgley_greenville_fill_recommendation",
        config_entry=entry,
        suggested_object_id="midgley_greenville_fill_tank_advisory_alert",
    )
    price = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"midgley_{entry.entry_id}_current_price",
        config_entry=entry,
        suggested_object_id="midgley_current_retail_gas_price",
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.unique_id == "midgley_metro_greenville"
    assert entry.data["base_url"] == PROD
    assert entry.data["locale"] == "charlotte"
    assert entry.data["unique_id_locale"] == "greenville"
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [static_url("charlotte")]

    # Same entity IDs as before, and no duplicate binary sensor.
    assert registry.async_get_entity_id(
        "binary_sensor", DOMAIN, "midgley_greenville_fill_recommendation"
    ) == binary.entity_id == "binary_sensor.midgley_greenville_fill_tank_advisory_alert"
    assert registry.async_get_entity_id(
        "binary_sensor", DOMAIN, "midgley_charlotte_fill_recommendation"
    ) is None
    assert price.entity_id == "sensor.midgley_current_retail_gas_price"
    assert hass.states.get(price.entity_id) is not None
    assert hass.states.get(binary.entity_id) is not None

    entries = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(entries) == 10  # 9 sensors (incl. the new diagnostic one) + 1 binary sensor


async def test_v1_home_assistant_entry_migrates(hass, aioclient_mock):
    aioclient_mock.get(static_url("tulsa"), json=load_feed("combined_tulsa"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id="midgley_ha_36.15_-95.99",
        data=v1_data(location_mode="home_assistant", latitude=36.154, longitude=-95.9928),
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.unique_id == "midgley_ha_36.15_-95.99"
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [static_url("tulsa")]


async def test_v1_greenville_coordinates_fetch_charlotte(hass, aioclient_mock):
    aioclient_mock.get(static_url("charlotte"), json=load_feed("combined_charlotte"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id="midgley_gps_35.61_-77.37",
        data=v1_data(location_mode="gps_coordinates", latitude=35.6127, longitude=-77.3664, locale="greenville"),
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [static_url("charlotte")]


async def test_future_version_is_refused(hass):
    entry = MockConfigEntry(domain=DOMAIN, version=3, data=v1_data())
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.MIGRATION_ERROR
