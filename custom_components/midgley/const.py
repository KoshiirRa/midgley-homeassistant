"""Constants for the Midgley Fuel Intelligence integration."""
from datetime import timedelta

DOMAIN = "midgley"
VERSION = "0.3.0"

CONF_GATEWAY_TIER = "gateway_tier"
CONF_BASE_URL = "base_url"
CONF_FEED_TYPE = "feed_type"
CONF_API_KEY = "api_key"
CONF_LOCATION_MODE = "location_mode"
CONF_LOCALE = "locale"
CONF_ZIP_CODE = "zip_code"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_TANK_CAPACITY = "tank_capacity"
# Locale string the binary_sensor unique_id was originally built from. Set by the
# config-entry migration when a locale is folded into another hub (greenville ->
# charlotte), so the existing entity keeps its unique_id, entity_id and history.
CONF_UNIQUE_ID_LOCALE = "unique_id_locale"

LOCATION_MODE_HA = "home_assistant"
LOCATION_MODE_ZIP = "zip_code"
LOCATION_MODE_GPS = "gps_coordinates"
LOCATION_MODE_METRO = "predefined_metro"

TIER_PRODUCTION = "production"
TIER_DWARVENBARD = "dwarvenbard"
TIER_DEV_VM = "dev_vm"
TIER_CUSTOM = "custom"

# Static CDN: pre-rendered `combined_<locale>.json` feeds, resolved client-side.
# Dynamic API: Midgley FastAPI gateway, `/api/v1/combined?lat=&lon=|zip_code=|locale=`.
FEED_TYPE_STATIC = "static"
FEED_TYPE_DYNAMIC = "dynamic"

PRODUCTION_URL = "https://midgley.starfleetengineers.com"

GATEWAY_URLS = {
    TIER_PRODUCTION: PRODUCTION_URL,
    TIER_DWARVENBARD: "https://local-dev.dwarvenbard.com",
    TIER_DEV_VM: "http://10.42.42.54:8000",
}

# Explicit feed type per built-in tier (replaces host sniffing). The custom tier
# stores whichever feed type the user declared during setup.
TIER_FEED_TYPES = {
    TIER_PRODUCTION: FEED_TYPE_STATIC,
    TIER_DWARVENBARD: FEED_TYPE_DYNAMIC,
    TIER_DEV_VM: FEED_TYPE_DYNAMIC,
}

# Tiers that may carry an optional API key (sent as X-API-Key).
API_KEY_TIERS = (TIER_DWARVENBARD, TIER_DEV_VM, TIER_CUSTOM)

# Former production CDN host; it now serves a "Midgley Has Moved" page.
LEGACY_PRODUCTION_URLS = ("https://koshiirra.github.io/midgley",)
LEGACY_PRODUCTION_HOST_MARKER = "koshiirra.github.io/midgley"

# Locales retired upstream and the hub that replaced them (midgley 0.8.6).
LEGACY_LOCALE_ALIASES = {
    "greenville": "charlotte",
}

DEFAULT_GATEWAY_TIER = TIER_PRODUCTION
DEFAULT_LOCATION_MODE = LOCATION_MODE_HA
DEFAULT_LOCALE = "national"
DEFAULT_TANK_CAPACITY = 15.0
DEFAULT_SCAN_INTERVAL = timedelta(hours=1)

# Labels follow midgley's src/zip_geocoding.py / src/locations registry.
SUPPORTED_LOCALES = {
    "national": "National Wholesale / US Average",
    "tulsa": "Tulsa Metro Area, OK",
    "oakland": "Oakland / East Bay, CA",
    "newark": "Newark Metro Area, NJ / NY Harbor",
    "cincinnati": "Cincinnati Tri-State Hub, OH/KY/IN",
    "charlotte": "Charlotte Metro & Carolinas Hub, NC (incl. former Greenville hub)",
    "port_st_lucie": "Port St. Lucie / Treasure Coast, FL",
    "bayarea": "San Francisco Bay Area, CA",
    "chicago": "Greater Chicago Metro Hub, IL/IN",
    "houston": "Houston & USGC Refining Hub, TX",
    "los_angeles": "Los Angeles Basin & South Coast Hub, CA",
    "denver": "Denver Metro & Rocky Mountain Hub, CO",
    "new_york": "New York Metro & State Hub, NY",
}

DIRECTION_UP = "UP"
DIRECTION_DOWN = "DOWN"
DIRECTION_FLAT = "FLAT"

ACTION_FILL_NOW = "FILL_UP_NOW"
ACTION_WAIT_TO_FILL = "WAIT_TO_FILL"
ACTION_NEUTRAL = "NEUTRAL"

# Smallest per-tank dollar difference the advisor acts on. Matches the $0.10
# cut-off used by midgley's Fill-Up Timing & Savings Advisor (midgley#91).
ADVISOR_MIN_SAVINGS_DOLLARS = 0.10

# Data-source status reported by the diagnostic sensor.
DATA_STATUS_LIVE = "live"
DATA_STATUS_FALLBACK = "fallback"
DATA_STATUS_STALE = "stale"
DATA_STATUS_OPTIONS = [DATA_STATUS_LIVE, DATA_STATUS_FALLBACK, DATA_STATUS_STALE]

# A feed whose own timestamp is older than this is reported as stale.
STALE_FEED_AGE_HOURS = 48.0
