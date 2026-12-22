"""Config flow for Midgley Fuel Intelligence integration."""
from __future__ import annotations

from collections.abc import Mapping
import voluptuous as vol
from typing import Any, Dict, Optional

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.update_coordinator import UpdateFailed

from .const import (
    DOMAIN,
    API_KEY_TIERS,
    CONF_API_KEY,
    CONF_FEED_TYPE,
    CONF_GATEWAY_TIER,
    CONF_BASE_URL,
    CONF_LOCATION_MODE,
    CONF_LOCALE,
    CONF_ZIP_CODE,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_TANK_CAPACITY,
    DEFAULT_GATEWAY_TIER,
    DEFAULT_LOCATION_MODE,
    DEFAULT_LOCALE,
    DEFAULT_TANK_CAPACITY,
    FEED_TYPE_DYNAMIC,
    FEED_TYPE_STATIC,
    GATEWAY_URLS,
    LOCATION_MODE_HA,
    LOCATION_MODE_ZIP,
    LOCATION_MODE_GPS,
    LOCATION_MODE_METRO,
    SUPPORTED_LOCALES,
    TIER_CUSTOM,
    TIER_DEV_VM,
    TIER_DWARVENBARD,
    TIER_FEED_TYPES,
    TIER_PRODUCTION,
)
from .coordinator import async_fetch_json, build_dynamic_url, build_headers
from .resolver import resolve_coordinates, resolve_zip

_PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


async def async_validate_gateway(
    hass: HomeAssistant, base_url: str, feed_type: str, api_key: Optional[str]
) -> Optional[str]:
    """Probe a dynamic gateway; return an error key, or None when it answers.

    Static CDNs are not probed (they need no key and fall back per locale).
    """
    if feed_type != FEED_TYPE_DYNAMIC:
        return None
    try:
        await async_fetch_json(
            async_get_clientsession(hass),
            build_dynamic_url(base_url),
            feed_type,
            params={"locale": "national"},
            headers=build_headers(feed_type, api_key),
        )
    except ConfigEntryAuthFailed:
        return "invalid_auth"
    except UpdateFailed:
        return "cannot_connect"
    return None


class MidgleyConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Midgley."""

    # 1 = 0.2.x entries; 2 = 0.3.0 (explicit feed_type, new production host).
    VERSION = 2

    _reauth_entry: Optional[config_entries.ConfigEntry] = None

    async def async_step_user(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        """Handle initial step."""
        errors: Dict[str, str] = {}

        if user_input is not None:
            tier = user_input.get(CONF_GATEWAY_TIER, DEFAULT_GATEWAY_TIER)
            entered_url = (user_input.get(CONF_BASE_URL) or "").strip().rstrip("/")
            if tier == TIER_CUSTOM:
                base_url = entered_url
                if not base_url:
                    errors[CONF_BASE_URL] = "empty_url"
                feed_type = user_input.get(CONF_FEED_TYPE, FEED_TYPE_STATIC)
            elif tier == TIER_DEV_VM and entered_url:
                # The dev_vm default is only a default: a self-hosted LAN
                # gateway can be given here.
                base_url = entered_url
                feed_type = TIER_FEED_TYPES[tier]
            else:
                base_url = GATEWAY_URLS.get(tier, GATEWAY_URLS[DEFAULT_GATEWAY_TIER])
                feed_type = TIER_FEED_TYPES.get(tier, FEED_TYPE_STATIC)

            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            if tier not in API_KEY_TIERS or feed_type != FEED_TYPE_DYNAMIC:
                # Static feeds need no key; never store one for them.
                api_key = ""

            mode = user_input.get(CONF_LOCATION_MODE, DEFAULT_LOCATION_MODE)
            lat = user_input.get(CONF_LATITUDE)
            lon = user_input.get(CONF_LONGITUDE)
            zip_code = user_input.get(CONF_ZIP_CODE)
            locale = user_input.get(CONF_LOCALE, DEFAULT_LOCALE)

            # Determine title & unique id
            if mode == LOCATION_MODE_HA:
                lat = self.hass.config.latitude
                lon = self.hass.config.longitude
                resolved = resolve_coordinates(lat, lon)
                locale = resolved.get("locale_code", "national")
                title = f"Midgley ({self.hass.config.location_name or resolved.get('name', 'Home')})"
                unique_id = f"{DOMAIN}_ha_{round(lat, 2)}_{round(lon, 2)}"
            elif mode == LOCATION_MODE_GPS and lat is not None and lon is not None:
                resolved = resolve_coordinates(lat, lon)
                locale = resolved.get("locale_code", "national")
                title = f"Midgley ({resolved.get('name', f'{lat},{lon}')})"
                unique_id = f"{DOMAIN}_gps_{round(lat, 2)}_{round(lon, 2)}"
            elif mode == LOCATION_MODE_ZIP and zip_code:
                resolved = resolve_zip(zip_code)
                locale = resolved.get("locale_code", "national")
                title = f"Midgley (ZIP {zip_code})"
                unique_id = f"{DOMAIN}_zip_{zip_code}"
            else:
                title = f"Midgley ({SUPPORTED_LOCALES.get(locale, locale.capitalize())})"
                unique_id = f"{DOMAIN}_metro_{locale}"

            if not errors:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                error = await async_validate_gateway(self.hass, base_url, feed_type, api_key)
                if error:
                    errors["base"] = error

            if not errors:
                data = {
                    CONF_GATEWAY_TIER: tier,
                    CONF_BASE_URL: base_url,
                    CONF_FEED_TYPE: feed_type,
                    CONF_LOCATION_MODE: mode,
                    CONF_LOCALE: locale,
                    CONF_LATITUDE: lat,
                    CONF_LONGITUDE: lon,
                    CONF_ZIP_CODE: zip_code,
                    CONF_TANK_CAPACITY: user_input.get(CONF_TANK_CAPACITY, DEFAULT_TANK_CAPACITY),
                }
                if api_key:
                    data[CONF_API_KEY] = api_key
                return self.async_create_entry(title=title, data=data)

        # Default coordinates from Home Assistant system configuration
        ha_lat = getattr(self.hass.config, "latitude", 36.1540)
        ha_lon = getattr(self.hass.config, "longitude", -95.9928)

        schema = vol.Schema(
            {
                vol.Required(CONF_LOCATION_MODE, default=LOCATION_MODE_HA): vol.In(
                    {
                        LOCATION_MODE_HA: f"Auto: Use Home Assistant Location ({round(ha_lat, 3)}, {round(ha_lon, 3)})",
                        LOCATION_MODE_ZIP: "Enter 5-Digit US ZIP Code",
                        LOCATION_MODE_GPS: "Custom GPS Coordinates (Latitude, Longitude)",
                        LOCATION_MODE_METRO: "Select Predefined Metro Area",
                    }
                ),
                vol.Optional(CONF_ZIP_CODE, default=""): str,
                vol.Optional(CONF_LATITUDE, default=ha_lat): vol.Coerce(float),
                vol.Optional(CONF_LONGITUDE, default=ha_lon): vol.Coerce(float),
                vol.Optional(CONF_LOCALE, default=DEFAULT_LOCALE): vol.In(SUPPORTED_LOCALES),
                vol.Required(CONF_GATEWAY_TIER, default=DEFAULT_GATEWAY_TIER): vol.In(
                    {
                        TIER_PRODUCTION: "Production static CDN (midgley.starfleetengineers.com, no key needed)",
                        TIER_DWARVENBARD: "Dwarvenbard Cloud Gateway (staging, dynamic API)",
                        TIER_DEV_VM: "Dev VM / self-hosted LAN gateway (dynamic API)",
                        TIER_CUSTOM: "Custom URL",
                    }
                ),
                vol.Optional(CONF_BASE_URL, default=""): str,
                vol.Optional(CONF_FEED_TYPE, default=FEED_TYPE_STATIC): vol.In(
                    {
                        FEED_TYPE_STATIC: "Static CDN feeds (combined_<locale>.json)",
                        FEED_TYPE_DYNAMIC: "Dynamic Midgley API (/api/v1/combined)",
                    }
                ),
                vol.Optional(CONF_API_KEY, default=""): _PASSWORD_SELECTOR,
                vol.Optional(CONF_TANK_CAPACITY, default=DEFAULT_TANK_CAPACITY): vol.Coerce(float),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> FlowResult:
        """Start re-authentication after the gateway rejected the API key."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        """Ask for a new API key and validate it against the gateway."""
        entry = self._reauth_entry
        if entry is None:
            return self.async_abort(reason="reauth_failed")

        errors: Dict[str, str] = {}
        if user_input is not None:
            api_key = (user_input.get(CONF_API_KEY) or "").strip()
            error = await async_validate_gateway(
                self.hass,
                entry.data[CONF_BASE_URL],
                entry.data.get(CONF_FEED_TYPE, FEED_TYPE_STATIC),
                api_key,
            )
            if error:
                errors["base"] = error
            else:
                new_data = {**entry.data, CONF_API_KEY: api_key}
                new_options = dict(entry.options)
                if CONF_API_KEY in new_options:
                    new_options[CONF_API_KEY] = api_key
                self.hass.config_entries.async_update_entry(
                    entry, data=new_data, options=new_options
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _PASSWORD_SELECTOR}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Get options flow handler."""
        return MidgleyOptionsFlowHandler(config_entry)


class MidgleyOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options for Midgley."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        # Kept privately: recent Home Assistant versions manage `config_entry`.
        self._entry = config_entry

    async def async_step_init(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        """Manage the options."""
        current = {**self._entry.data, **self._entry.options}
        is_dynamic = current.get(CONF_FEED_TYPE) == FEED_TYPE_DYNAMIC

        if user_input is not None:
            options = {CONF_TANK_CAPACITY: user_input.get(CONF_TANK_CAPACITY, DEFAULT_TANK_CAPACITY)}
            if is_dynamic:
                # A field left out keeps the stored key; an explicit blank clears it.
                if CONF_API_KEY in user_input:
                    options[CONF_API_KEY] = (user_input.get(CONF_API_KEY) or "").strip()
                elif current.get(CONF_API_KEY):
                    options[CONF_API_KEY] = current[CONF_API_KEY]
            return self.async_create_entry(title="", data=options)

        fields: Dict[Any, Any] = {
            vol.Optional(
                CONF_TANK_CAPACITY,
                default=current.get(CONF_TANK_CAPACITY, DEFAULT_TANK_CAPACITY),
            ): vol.Coerce(float),
        }
        if is_dynamic:
            fields[
                vol.Optional(
                    CONF_API_KEY,
                    description={"suggested_value": current.get(CONF_API_KEY, "")},
                )
            ] = _PASSWORD_SELECTOR

        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
