"""DataUpdateCoordinator for Midgley Fuel Intelligence."""
from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any, Dict, Optional, Tuple
from datetime import datetime, timezone

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .advisor import compute_fill_advice
from .const import (
    DOMAIN,
    DEFAULT_SCAN_INTERVAL,
    DIRECTION_FLAT,
    ACTION_FILL_NOW,
    DATA_STATUS_FALLBACK,
    DATA_STATUS_LIVE,
    DATA_STATUS_STALE,
    FEED_TYPE_DYNAMIC,
    FEED_TYPE_STATIC,
    LOCATION_MODE_HA,
    LOCATION_MODE_ZIP,
    LOCATION_MODE_GPS,
    STALE_FEED_AGE_HOURS,
    SUPPORTED_LOCALES,
)
from .payload import (
    as_dict,
    extract_driver_summary,
    extract_key_drivers,
    extract_model_confidence,
    extract_provenance,
    feed_age_hours,
)
from .resolver import normalize_locale, resolve_coordinates, resolve_zip

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)


class FeedNotFound(UpdateFailed):
    """The requested feed does not exist (HTTP 404)."""


def build_static_url(base_url: str, locale: str) -> str:
    """URL of a pre-rendered static CDN feed."""
    return f"{base_url.rstrip('/')}/api/v1/combined_{locale}.json"


def build_dynamic_url(base_url: str) -> str:
    """URL of the dynamic gateway's combined endpoint."""
    return f"{base_url.rstrip('/')}/api/v1/combined"


def build_headers(feed_type: str, api_key: Optional[str]) -> Dict[str, str]:
    """Request headers. The API key only goes to dynamic gateways."""
    headers = {"Accept": "application/json"}
    if feed_type == FEED_TYPE_DYNAMIC and api_key:
        headers["X-API-Key"] = api_key
    return headers


async def async_fetch_json(
    session: aiohttp.ClientSession,
    url: str,
    feed_type: str,
    params: Optional[Dict[str, str]] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """GET a Midgley payload.

    Raises ConfigEntryAuthFailed on 401/403 from a dynamic gateway, FeedNotFound
    on 404 and UpdateFailed on any other failure. Error messages carry the URL
    but never the request headers, so the API key can't reach the log.
    """
    try:
        async with session.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT) as resp:
            status = resp.status
            if status in (401, 403) and feed_type == FEED_TYPE_DYNAMIC:
                raise ConfigEntryAuthFailed(
                    f"Midgley gateway rejected the request with HTTP {status}: the API key "
                    "is missing, invalid or lacks access. Re-authenticate the integration "
                    "with a valid key."
                )
            if status == 404:
                raise FeedNotFound(f"Midgley feed not found (HTTP 404) at {url}")
            if status != 200:
                raise UpdateFailed(f"Midgley endpoint returned HTTP {status} for {url}")
            try:
                data = await resp.json(content_type=None)
            except (ValueError, aiohttp.ContentTypeError) as err:
                raise UpdateFailed(f"Midgley endpoint returned invalid JSON for {url}") from err
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise UpdateFailed(f"Error communicating with Midgley at {url}: {err!r}") from err

    if not isinstance(data, dict):
        raise UpdateFailed(f"Midgley endpoint returned an unexpected payload for {url}")
    return data


def _as_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class MidgleyDataUpdateCoordinator(DataUpdateCoordinator[Dict[str, Any]]):
    """Class to manage fetching Midgley fuel forecast data."""

    def __init__(
        self,
        hass: HomeAssistant,
        base_url: str,
        location_mode: str,
        locale: str,
        tank_capacity: float,
        zip_code: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        feed_type: str = FEED_TYPE_STATIC,
        api_key: Optional[str] = None,
        config_entry: Optional[ConfigEntry] = None,
    ) -> None:
        """Initialize the coordinator."""
        self.location_mode = location_mode
        self.base_url = base_url.rstrip("/")
        self.feed_type = feed_type if feed_type in (FEED_TYPE_STATIC, FEED_TYPE_DYNAMIC) else FEED_TYPE_STATIC
        self.locale = normalize_locale(locale)
        self.tank_capacity = tank_capacity
        self.zip_code = zip_code
        self.latitude = latitude
        self.longitude = longitude
        self._api_key = api_key or None
        self._session = async_get_clientsession(hass)

        kwargs: Dict[str, Any] = {}
        # Pass the entry explicitly on Home Assistant versions that accept it.
        if config_entry is not None and "config_entry" in inspect.signature(
            DataUpdateCoordinator.__init__
        ).parameters:
            kwargs["config_entry"] = config_entry

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.locale}",
            update_interval=DEFAULT_SCAN_INTERVAL,
            **kwargs,
        )

    @property
    def is_static_cdn(self) -> bool:
        """True when the configured gateway serves static CDN feeds."""
        return self.feed_type == FEED_TYPE_STATIC

    def _has_coordinates(self) -> bool:
        return (
            self.location_mode in (LOCATION_MODE_HA, LOCATION_MODE_GPS)
            and self.latitude is not None
            and self.longitude is not None
        )

    def _resolve_location(self) -> Tuple[Dict[str, Any], str]:
        """Resolve the configured location client-side; return (meta, locale)."""
        if self._has_coordinates():
            meta = resolve_coordinates(self.latitude, self.longitude)
            return meta, normalize_locale(meta.get("locale_code"))
        if self.location_mode == LOCATION_MODE_ZIP and self.zip_code:
            meta = resolve_zip(self.zip_code)
            return meta, normalize_locale(meta.get("locale_code"))
        return {}, self.locale

    async def _async_fetch(self, target_locale: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Fetch the payload; return (payload, source info)."""
        headers = build_headers(self.feed_type, self._api_key)
        source: Dict[str, Any] = {
            "feed_type": self.feed_type,
            "requested_locale": target_locale,
            "served_locale": target_locale,
            "is_locale_fallback": False,
            "fallback_reason": None,
        }

        if self.is_static_cdn:
            url = build_static_url(self.base_url, target_locale)
            try:
                data = await async_fetch_json(self._session, url, self.feed_type, headers=headers)
            except FeedNotFound:
                if target_locale == "national":
                    raise
                # Not every hub has a published static feed; serve the national
                # feed and report the fallback instead of failing the update.
                _LOGGER.info(
                    "No static Midgley feed for locale %s; falling back to national",
                    target_locale,
                )
                url = build_static_url(self.base_url, "national")
                data = await async_fetch_json(self._session, url, self.feed_type, headers=headers)
                source.update(
                    {
                        "served_locale": "national",
                        "is_locale_fallback": True,
                        "fallback_reason": f"static feed for '{target_locale}' is not published (HTTP 404)",
                    }
                )
            source["endpoint"] = url
            return data, source

        url = build_dynamic_url(self.base_url)
        params: Dict[str, str] = {}
        if self._has_coordinates():
            params["lat"] = str(self.latitude)
            params["lon"] = str(self.longitude)
        elif self.location_mode == LOCATION_MODE_ZIP and self.zip_code:
            params["zip_code"] = str(self.zip_code)
        else:
            params["locale"] = target_locale
        data = await async_fetch_json(self._session, url, self.feed_type, params=params, headers=headers)
        source["endpoint"] = url
        served = as_dict(data.get("locale")).get("code")
        if isinstance(served, str) and served:
            source["served_locale"] = normalize_locale(served)
        return data, source

    async def _async_update_data(self) -> Dict[str, Any]:
        """Fetch data from the Midgley static CDN or dynamic API."""
        resolved_meta, target_locale = self._resolve_location()

        try:
            data, source = await self._async_fetch(target_locale)
        except ConfigEntryAuthFailed:
            raise
        except UpdateFailed as err:
            if self.data:
                _LOGGER.warning("Error fetching Midgley data (%s); preserving cached state", err)
                stale = dict(self.data)
                stale["data_source"] = DATA_STATUS_STALE
                stale["source_info"] = {**as_dict(self.data.get("source_info")), "is_stale_cache": True}
                return stale
            raise

        return self._process_payload(data, source, resolved_meta, target_locale)

    def _process_payload(
        self,
        data: Dict[str, Any],
        source: Dict[str, Any],
        resolved_meta: Dict[str, Any],
        target_locale: str,
    ) -> Dict[str, Any]:
        """Turn a combined payload into coordinator data."""
        live = as_dict(data.get("live_lookup"))
        forecast = as_dict(data.get("forecast"))
        locale_meta = as_dict(data.get("locale"))
        server_res = data.get("location_resolution") or data.get("zip_code_resolution")

        resolved_meta = dict(resolved_meta)
        if isinstance(server_res, dict):
            resolved_meta.update(server_res)

        current_price = _as_float(live.get("current_price_per_gal"))
        if current_price is None:
            current_price = _as_float(forecast.get("current_base_price"))
        predicted_price = _as_float(forecast.get("predicted_price_per_gal"), current_price)
        expected_change = _as_float(forecast.get("expected_change_dollars"), 0.0)
        expected_pct = _as_float(forecast.get("expected_change_percent"), 0.0)
        direction = forecast.get("projected_direction") or DIRECTION_FLAT

        day_prices = [_as_float(forecast.get(f"day_{day}_price")) for day in range(1, 6)]
        advice_prices = list(day_prices)
        if all(price is None for price in advice_prices) and predicted_price is not None:
            # Older payloads without a daily path: treat the 5-day target as day 5.
            advice_prices[4] = predicted_price

        advice = compute_fill_advice(current_price, advice_prices, self.tank_capacity)
        action = advice["action"]

        provenance = extract_provenance(live)
        age_hours = feed_age_hours(data.get("timestamp"))
        is_stale_feed = age_hours is not None and age_hours > STALE_FEED_AGE_HOURS

        source_info = {
            **source,
            "source": provenance.get("source"),
            "is_fallback_granularity": provenance.get("is_fallback_granularity"),
            "cache_status": provenance.get("cache_status"),
            "feed_timestamp": data.get("timestamp"),
            "feed_age_hours": age_hours,
            "is_stale_cache": False,
        }
        if is_stale_feed:
            data_source = DATA_STATUS_STALE
        elif source.get("is_locale_fallback") or provenance.get("is_fallback_granularity"):
            data_source = DATA_STATUS_FALLBACK
        else:
            data_source = DATA_STATUS_LIVE

        # Friendly display name: the hub that was asked for, even when the
        # national feed stands in for it.
        if source.get("is_locale_fallback"):
            hub_name = resolved_meta.get("name") or SUPPORTED_LOCALES.get(
                target_locale, target_locale.replace("_", " ").title()
            )
        else:
            hub_name = locale_meta.get("name") or target_locale.replace("_", " ").title()
        display_name = hub_name
        if resolved_meta.get("distance_miles") is not None:
            dist = resolved_meta["distance_miles"]
            display_name = f"{display_name} ({dist} mi away)"

        return {
            "raw": data,
            "locale": locale_meta,
            "resolved_meta": resolved_meta,
            "display_name": display_name,
            "hub_name": hub_name if source.get("is_locale_fallback") else None,
            "current_price": current_price,
            "predicted_price_5d": predicted_price,
            "expected_change": round(expected_change, 3),
            "expected_pct": round(expected_pct, 2),
            "direction": direction,
            "action": action,
            "should_fill": action == ACTION_FILL_NOW,
            "potential_savings": advice["potential_savings"],
            "optimal_fill_day": advice["optimal_fill_day"],
            "optimal_fill_price": advice["optimal_fill_price"],
            "savings_per_gallon": advice["savings_per_gallon"],
            "cost_of_waiting": advice["cost_of_waiting"],
            "lower_95ci": forecast.get("prediction_lower_95ci"),
            "upper_95ci": forecast.get("prediction_upper_95ci"),
            "target_date": forecast.get("target_date"),
            "model_version": forecast.get("model_version", "v1.6 Ipatieff"),
            "day_1_price": day_prices[0],
            "day_2_price": day_prices[1],
            "day_3_price": day_prices[2],
            "day_4_price": day_prices[3],
            "day_5_price": day_prices[4],
            "key_drivers": extract_key_drivers(data),
            "driver_summary": extract_driver_summary(data),
            "provenance": provenance,
            "model_confidence": extract_model_confidence(forecast),
            "data_source": data_source,
            "source_info": source_info,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
