"""The Midgley Fuel Intelligence Home Assistant integration."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    VERSION,
    CONF_API_KEY,
    CONF_BASE_URL,
    CONF_FEED_TYPE,
    CONF_GATEWAY_TIER,
    CONF_LOCATION_MODE,
    CONF_LOCALE,
    CONF_TANK_CAPACITY,
    CONF_UNIQUE_ID_LOCALE,
    CONF_ZIP_CODE,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    DEFAULT_LOCATION_MODE,
    DEFAULT_LOCALE,
    DEFAULT_TANK_CAPACITY,
    FEED_TYPE_DYNAMIC,
    FEED_TYPE_STATIC,
    LEGACY_LOCALE_ALIASES,
    LEGACY_PRODUCTION_HOST_MARKER,
    PRODUCTION_URL,
    TIER_CUSTOM,
    TIER_FEED_TYPES,
    TIER_PRODUCTION,
)
from .coordinator import MidgleyDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

FRONTEND_URL = "/midgley_frontend"
CARD_FILENAME = "midgley-gas-card.js"
CARD_VERSION = VERSION

# Config-entry schema version. 1 = integration 0.2.x, 2 = 0.3.0.
CONFIG_ENTRY_VERSION = 2

# Hosts the 0.2.x coordinator treated as static CDNs when sniffing the base URL.
_LEGACY_STATIC_HOSTS = ("github.io", "github.com", "raw.githubusercontent.com")


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Register the Midgley Lovelace custom card in Home Assistant frontend."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("frontend_registered"):
        return

    frontend_dir = Path(__file__).parent / "frontend"
    card_path = frontend_dir / CARD_FILENAME
    if not card_path.exists():
        _LOGGER.warning("Midgley frontend card file not found at %s", card_path)
        return

    card_url = f"{FRONTEND_URL}/{CARD_FILENAME}?v={CARD_VERSION}"

    # Register static path for serving the JS file
    try:
        from homeassistant.components.http import StaticPathConfig
        await hass.http.async_register_static_paths([
            StaticPathConfig(FRONTEND_URL, str(frontend_dir), cache_headers=False)
        ])
    except (ImportError, AttributeError):
        # Fallback for older Home Assistant versions
        try:
            hass.http.register_static_path(
                FRONTEND_URL,
                str(frontend_dir),
                cache_headers=False,
            )
        except Exception as err:
            _LOGGER.debug("Could not register static path via legacy API: %s", err)

    # Register with frontend so it loads automatically in Lovelace dashboards
    try:
        from homeassistant.components.frontend import add_extra_js_url
        add_extra_js_url(hass, card_url)
        _LOGGER.info("Registered Midgley custom Lovelace card: %s", card_url)
    except Exception as err:
        _LOGGER.warning("Could not automatically register extra JS url with frontend: %s", err)

    domain_data["frontend_registered"] = True


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the Midgley component."""
    await async_register_frontend(hass)
    return True


def migrate_v1_entry_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """Rewrite 0.2.x (version 1) entry data for 0.3.0 (version 2).

    * The old production CDN (koshiirra.github.io/midgley, or tier
      ``production``) moves to the new production host.
    * Host sniffing is replaced by an explicit ``feed_type``. Custom tiers keep
      the kind the old sniffing would have picked.
    * Retired locales (greenville) are folded into their replacement hub. The
      original locale is kept in ``unique_id_locale`` so the binary_sensor keeps
      its unique_id.
    """
    new = dict(data)
    tier = new.get(CONF_GATEWAY_TIER)
    base_url = str(new.get(CONF_BASE_URL) or "").strip()

    if tier == TIER_PRODUCTION or LEGACY_PRODUCTION_HOST_MARKER in base_url.lower():
        new[CONF_GATEWAY_TIER] = TIER_PRODUCTION
        new[CONF_BASE_URL] = PRODUCTION_URL
        tier = TIER_PRODUCTION

    if not new.get(CONF_FEED_TYPE):
        if tier in TIER_FEED_TYPES:
            new[CONF_FEED_TYPE] = TIER_FEED_TYPES[tier]
        else:
            url = str(new.get(CONF_BASE_URL) or "").lower()
            new[CONF_FEED_TYPE] = (
                FEED_TYPE_STATIC
                if any(host in url for host in _LEGACY_STATIC_HOSTS)
                else FEED_TYPE_DYNAMIC
            )
        if not tier:
            new[CONF_GATEWAY_TIER] = TIER_CUSTOM

    locale = str(new.get(CONF_LOCALE) or "").strip().lower()
    if locale in LEGACY_LOCALE_ALIASES:
        new.setdefault(CONF_UNIQUE_ID_LOCALE, locale)
        new[CONF_LOCALE] = LEGACY_LOCALE_ALIASES[locale]

    return new


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate an old config entry in place (keeps entry, unique_id and entities)."""
    if entry.version > CONFIG_ENTRY_VERSION:
        # Downgrade from a future version: refuse rather than guess.
        return False

    if entry.version == 1:
        new_data = migrate_v1_entry_data(dict(entry.data))
        try:
            hass.config_entries.async_update_entry(entry, data=new_data, version=2)
        except TypeError:
            # Home Assistant before 2024.3 has no `version` argument here.
            entry.version = 2
            hass.config_entries.async_update_entry(entry, data=new_data)
        _LOGGER.info(
            "Migrated Midgley config entry %s to version 2 (tier=%s, locale=%s)",
            entry.entry_id,
            new_data.get(CONF_GATEWAY_TIER),
            new_data.get(CONF_LOCALE),
        )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Midgley from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    await async_register_frontend(hass)

    # Options (tank capacity, API key) override the values set at creation.
    settings = {**entry.data, **entry.options}

    coordinator = MidgleyDataUpdateCoordinator(
        hass=hass,
        base_url=entry.data[CONF_BASE_URL],
        location_mode=entry.data.get(CONF_LOCATION_MODE, DEFAULT_LOCATION_MODE),
        locale=entry.data.get(CONF_LOCALE, DEFAULT_LOCALE),
        tank_capacity=settings.get(CONF_TANK_CAPACITY, DEFAULT_TANK_CAPACITY),
        zip_code=entry.data.get(CONF_ZIP_CODE),
        latitude=entry.data.get(CONF_LATITUDE),
        longitude=entry.data.get(CONF_LONGITUDE),
        feed_type=entry.data.get(CONF_FEED_TYPE, FEED_TYPE_STATIC),
        api_key=settings.get(CONF_API_KEY),
        config_entry=entry,
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Midgley config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
