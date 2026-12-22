# Midgley Home Assistant API Contract

This document specifies the contract between the `midgley-homeassistant` integration (0.3.0) and the Midgley data providers: the static JSON CDN and the dynamic FastAPI gateway. Upstream reference: [midgley `API.md`](https://github.com/KoshiirRa/midgley/blob/main/API.md).

---

## 🌐 Gateway tiers

Each tier declares its feed type explicitly; the integration no longer guesses from the host name.

| Tier (`gateway_tier`) | Default base URL | Feed type (`feed_type`) | Auth |
| :--- | :--- | :--- | :--- |
| `production` (default) | `https://midgley.starfleetengineers.com` | `static` | None |
| `dwarvenbard` | `https://local-dev.dwarvenbard.com` | `dynamic` | Optional API key |
| `dev_vm` | A LAN gateway on port 8000 (configurable default; the *Gateway Base URL* field overrides it) | `dynamic` | Optional API key |
| `custom` | User supplied | User declares `static` or `dynamic` | Optional API key (dynamic only) |

The former production host `https://koshiirra.github.io/midgley` now serves a "Midgley Has Moved" page and returns `404` for the feed JSON. Entries that used it are migrated (see [Config entry migration](#-config-entry-migration)).

---

## 📡 Endpoints consumed

### 1. Static combined feed (`feed_type: static`)

- **Method:** `GET`
- **URL:** `{base_url}/api/v1/combined_{locale}.json`
- **Auth:** none. The integration never sends an API key to a static feed.
- **Locale selection:** resolved client-side from the entry's coordinates or ZIP code (see [Location resolution](#-location-resolution)); `predefined_metro` entries use their stored locale.
- **Unpublished feeds:** if the locale's feed returns `404`, the integration fetches `combined_national.json` instead, and reports `is_locale_fallback: true`, `requested_locale`, `served_locale: national` and `fallback_reason` on the *Data Source* sensor, whose state becomes `fallback`. The update does not fail. If `combined_national.json` itself fails, the update fails (setup retries; a running entry keeps its cached data and reports `stale`).

Feed availability on the production CDN when 0.3.0 was written (2026-12-21):

| Published (`200`) | Not yet published (`404`, served from `national`) |
| :--- | :--- |
| `national`, `tulsa`, `oakland`, `newark`, `cincinnati`, `charlotte`, `port_st_lucie`, `bayarea` | `chicago`, `houston`, `los_angeles`, `denver`, `new_york` |

`combined_greenville.json` is still published upstream but is no longer read: Greenville is folded into Charlotte.

### 2. Dynamic combined endpoint (`feed_type: dynamic`)

- **Method:** `GET`
- **URL:** `{base_url}/api/v1/combined`
- **Query parameters** (one set, in this order of preference):
  - `lat`, `lon` (float) for `home_assistant` and `gps_coordinates` entries;
  - `zip_code` (string) for `zip_code` entries;
  - `locale` (string) for `predefined_metro` entries.
- **Auth:** header `X-API-Key: <key>` when a key is configured. Midgley's gateway also accepts `Authorization: Bearer` and `?api_key=`, which the integration does not use. The key is never written to logs or error messages.
- **Errors:**
  - `401` / `403`: the entry fails with an authentication error and Home Assistant opens a re-authentication prompt for a new key.
  - Any other non-`200`, a timeout or invalid JSON: the update fails. A running entry keeps its cached data and the *Data Source* sensor reports `stale`.

The dynamic gateway serves every locale below, including the hubs that have no static feed yet.

### Supported locales

`national`, `tulsa`, `oakland`, `newark`, `cincinnati`, `charlotte`, `port_st_lucie`, `bayarea`, `chicago`, `houston`, `los_angeles`, `denver`, `new_york`

This is midgley `API.md`'s locale list with `greenville` removed (midgley 0.8.6 folded it into `charlotte`).

---

## 📦 Payload fields read

All fields are read defensively. A missing field, or one with an unexpected type, gives `None` (or an empty list) rather than an error, so feeds from before these fields existed still work.

| Payload path | Required | Used for |
| :--- | :--- | :--- |
| `timestamp` | no | `feed_timestamp`, `feed_age_hours`; older than 48 h ⇒ data status `stale` |
| `locale.name`, `locale.code` | no | Device display name; served locale on dynamic gateways |
| `live_lookup.current_price_per_gal` | yes¹ | Current Retail Gas Price; advisor day 0 |
| `live_lookup.source` | no | `source` attribute (when `provenance` is absent) |
| `live_lookup.provenance.{source, requested_granularity, served_granularity, is_fallback_granularity, cache_status, timestamp}` | no | Provenance attributes; `is_fallback_granularity: true` ⇒ data status `fallback` |
| `forecast.predicted_price_per_gal` | no | 5-Day Forecast Gas Price (falls back to the current price) |
| `forecast.expected_change_dollars`, `forecast.expected_change_percent` | no | Expected Price Delta; binary sensor attributes |
| `forecast.projected_direction` | no | Forecast Trend Direction (default `FLAT`) |
| `forecast.prediction_lower_95ci`, `forecast.prediction_upper_95ci` | no | 95% CI sensors |
| `forecast.day_1_price` … `forecast.day_5_price` | no | Advisor price path. Without them, `predicted_price_per_gal` stands in for day 5 |
| `forecast.target_date`, `forecast.model_version` | no | Attributes |
| `forecast.directional_hit_rate_historical`, `forecast.historical_mae_dollars`, `forecast.calibration_method` | no | Model-confidence attributes |
| `driver_breakdown.summary_text` (top level, else `forecast.driver_breakdown.summary_text`) | no | `driver_summary` attribute; shown on the card |
| `key_drivers[]` (top level, else `forecast.driver_breakdown.key_drivers`) | no | `key_drivers` attribute: objects with `category`, `description`, `impact_dollars`, `share_pct`, `direction`. Legacy string entries become `{"description": ...}` |
| `location_resolution` / `zip_code_resolution` | no | Merged into `resolved_location` (dynamic gateways) |

¹ Falls back to `forecast.current_base_price`; without either, price sensors are `unknown` and the advisor is `NEUTRAL`.

---

## 📍 Location resolution

Static feeds are resolved client-side by `custom_components/midgley/resolver.py`. Coordinates, regions, radii and ZIP prefixes are copied from midgley's `src/zip_geocoding.py` (`CALIBRATION_HUBS`, `ZIP_METRO_PREFIX_MAP`); hub coordinates match `src/locations/specs.py`.

- **Coordinates:** the nearest hub by great-circle distance. `is_metro_cluster_hit` is true within the hub's radius; the nearest hub is used either way.
- **ZIP code:** the first three digits are looked up in the prefix map; unmapped prefixes use `national`.

| Locale | region_id | Lat, Lon | Radius (mi) | ZIP prefixes |
| :--- | :--- | :--- | :--- | :--- |
| `tulsa` | `Tulsa_OK` | 36.1540, -95.9928 | 150 | 740–743 |
| `cincinnati` | `Cincinnati_OH` | 39.1031, -84.5120 | 150 | 450–452 |
| `newark` | `Newark_DE` | 39.5743, -75.5908 | 150 | 197–199 |
| `oakland` | `Oakland_CA` | 37.8044, -122.2712 | 75 | 945–946 |
| `bayarea` | `BayArea_CA` | 37.7749, -122.4194 | 100 | 940–944 |
| `charlotte` | `Charlotte_NC` | 35.2271, -80.8431 | 120 | 278–282 (278/279 were Greenville) |
| `port_st_lucie` | `Port_St_Lucie_FL` | 27.2730, -80.3582 | 120 | 349 |
| `chicago` | `Chicago_IL` | 41.8781, -87.6298 | 100 | 463–464, 600–608 |
| `houston` | `Houston_TX` | 29.7604, -95.3698 | 120 | 770, 772–777 |
| `los_angeles` | `Los_Angeles_CA` | 34.0522, -118.2437 | 100 | 900–908, 910–918, 926–928 |
| `denver` | `Denver_CO` | 39.7392, -104.9903 | 120 | 800–806 |
| `new_york` | `New_York_NY` | 40.7128, -74.0060 | 120 | 100–149 |

**Greenville fold:** the old Greenville hub centroid (35.6127, -77.3664, radius 120 mi) is kept as an alias. Coordinates nearest to it resolve to `charlotte` (`legacy_hub: greenville` in `resolved_location`), as do ZIP prefixes 278/279.

---

## 🧮 Fill-up advisor

Implements the trough / optimal-day logic of [midgley#91](https://github.com/KoshiirRa/midgley/issues/91) over day 0 (current price) and `day_1_price` … `day_5_price`:

1. **Optimal fill day** = the day with the lowest price; the earliest wins a tie. Exposed as `optimal_fill_day` (`0` = today) and `optimal_fill_price`.
2. `potential_savings` = (price now − trough price) × tank capacity; `savings_per_gallon` = price now − trough price.
3. `cost_of_waiting` = (highest forecast price − price now) × tank capacity, floored at 0.
4. Action, with a threshold of **$0.10 per tank** (the cut-off midgley's savings page uses):
   - `FILL_UP_NOW` if the optimal day is today and `cost_of_waiting` ≥ $0.10;
   - `WAIT_TO_FILL` if the optimal day is later and `potential_savings` ≥ $0.10;
   - `NEUTRAL` otherwise (flat path, differences below the threshold, or missing prices).
5. The *Fill Tank Advisory Alert* binary sensor is `on` exactly when the action is `FILL_UP_NOW`.

Tank capacity comes from the entry's options (**Configure**), falling back to the value set at creation (default 15 gal).

---

## 🏷️ Entity & sensor output contract

Entities use `has_entity_name`, so Home Assistant builds each entity ID from the device name plus the entity name when the entity is first registered. Sensors belong to the device `Midgley Fuel Intelligence (<display name>)`, where the display name is the hub name, plus `(<n> mi away)` for coordinate-based entries. The binary sensor belongs to the device `Midgley Fuel Intelligence (<feed locale name>)`. The entity IDs below are for a `predefined_metro` entry with locale `tulsa`; `<entry_id>` is the config entry ID. unique_ids are unchanged from 0.2.x except for the new diagnostic sensor.

| Entity name | Platform | unique_id | Example entity ID | State |
| :--- | :--- | :--- | :--- | :--- |
| Current Retail Gas Price | sensor | `midgley_<entry_id>_current_price` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_current_retail_gas_price` | $/gal |
| 5-Day Forecast Gas Price | sensor | `midgley_<entry_id>_predicted_price_5d` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_5_day_forecast_gas_price` | $/gal |
| Expected Price Delta | sensor | `midgley_<entry_id>_expected_change` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_expected_price_delta` | $/gal |
| Forecast Trend Direction | sensor | `midgley_<entry_id>_direction` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_forecast_trend_direction` | `UP`, `DOWN`, `FLAT` |
| Fill-Up Recommendation | sensor | `midgley_<entry_id>_action` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_up_recommendation` | `FILL_UP_NOW`, `WAIT_TO_FILL`, `NEUTRAL` |
| Potential Fill-Up Savings | sensor | `midgley_<entry_id>_potential_savings` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_potential_fill_up_savings` | $ |
| Prediction Lower 95% CI | sensor | `midgley_<entry_id>_lower_95ci` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_prediction_lower_95_ci` | $/gal |
| Prediction Upper 95% CI | sensor | `midgley_<entry_id>_upper_95ci` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_prediction_upper_95_ci` | $/gal |
| Data Source (diagnostic) | sensor | `midgley_<entry_id>_data_source` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_data_source` | `live`, `fallback`, `stale` |
| Fill Tank Advisory Alert | binary_sensor | `midgley_<locale>_fill_recommendation`² | `binary_sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_tank_advisory_alert` | `on` when action is `FILL_UP_NOW` |

² Built from the entry's `unique_id_locale` when present (entries migrated from `greenville` keep `midgley_greenville_fill_recommendation`), otherwise from `locale`.

### Attributes

| Entity | Attributes |
| :--- | :--- |
| All sensors | `locale`, `target_date`, `model_version`, `resolved_location`, `data_source_status` |
| Current Retail Gas Price | `source`, `requested_granularity`, `served_granularity`, `is_fallback_granularity`, `cache_status`, `provenance_timestamp` |
| 5-Day Forecast Gas Price | `day_1_price` … `day_5_price`, `directional_hit_rate_historical`, `historical_mae_dollars`, `calibration_method` |
| Prediction Lower/Upper 95% CI | `directional_hit_rate_historical`, `historical_mae_dollars`, `calibration_method` |
| Fill-Up Recommendation | `optimal_fill_day`, `optimal_fill_price`, `savings_per_gallon`, `cost_of_waiting`, `driver_summary`, `key_drivers` |
| Potential Fill-Up Savings | `optimal_fill_day`, `optimal_fill_price`, `savings_per_gallon`, `cost_of_waiting` |
| Data Source | `feed_type`, `endpoint`, `requested_locale`, `served_locale`, `is_locale_fallback`, `fallback_reason`, `source`, `is_fallback_granularity`, `cache_status`, `feed_timestamp`, `feed_age_hours`, `is_stale_cache`, plus the provenance attributes |
| Fill Tank Advisory Alert | `action`, `expected_change_dollars`, `expected_change_percent`, `projected_direction`, `potential_savings`, `optimal_fill_day`, `optimal_fill_price`, `cost_of_waiting`, `data_source_status` |

### Data Source status

| State | Meaning |
| :--- | :--- |
| `live` | The requested hub's feed was served at its own granularity. |
| `fallback` | The static feed for the hub is unpublished and `national` was served, or the provider reported `is_fallback_granularity: true`. |
| `stale` | The last refresh failed and cached data is shown (`is_stale_cache: true`), or the feed's own timestamp is more than 48 hours old. |

---

## 🔁 Config entry migration

Config entries are version **2** in 0.3.0. Version 1 entries (0.2.x) are migrated on startup by `async_migrate_entry`, keeping the entry, its `unique_id` and its entities:

- `gateway_tier: production`, or a `base_url` containing `koshiirra.github.io/midgley`, becomes `gateway_tier: production`, `base_url: https://midgley.starfleetengineers.com`.
- `feed_type` is added: from the tier, or for custom tiers from the 0.2.x host check (`github.io`, `github.com` or `raw.githubusercontent.com` ⇒ `static`, otherwise `dynamic`).
- `locale: greenville` becomes `locale: charlotte`, with `unique_id_locale: greenville` stored so the binary sensor keeps its unique_id.

Version 2 entry data: `gateway_tier`, `base_url`, `feed_type`, `location_mode`, `locale`, `latitude`, `longitude`, `zip_code`, `tank_capacity`, optional `api_key`, optional `unique_id_locale`. Options: `tank_capacity`, and `api_key` for dynamic gateways.
