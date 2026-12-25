# Midgley Fuel Intelligence for Home Assistant (`midgley-homeassistant`)

[![HACS Validation](https://github.com/KoshiirRa/midgley-homeassistant/actions/workflows/validate.yml/badge.svg)](https://github.com/KoshiirRa/midgley-homeassistant/actions/workflows/validate.yml)
[![HACS Default](https://img.shields.io/badge/HACS-Custom_Integration-orange.svg)](https://hacs.xyz)

Home Assistant integration and Lovelace dashboard card for [Midgley](https://github.com/KoshiirRa/midgley) — the multi-agent retail unleaded fuel forecasting framework.

---

## ✨ Features

- **Freeform Location & Auto GPS Resolution:** Uses your Home Assistant home coordinates, custom GPS coordinates or a 5-digit US ZIP code to pick the nearest of 12 Midgley metro hubs (including Chicago, Houston, Los Angeles, Denver and New York), or the national average.
- **5-Day ML Trend Forecasts:** Daily price path (day 1–5), direction (`UP`, `DOWN`, `FLAT`), 95% confidence interval and model-confidence figures (historical directional hit rate, MAE, calibration method).
- **Fill-Up Timing Advisor:** Finds the cheapest day to fill up over today plus the 5-day forecast ([midgley#91](https://github.com/KoshiirRa/midgley/issues/91)) and works out the savings for your tank size.
- **Automations Ready:** The *Fill Tank Advisory Alert* binary sensor turns `on` when today is the cheapest day and waiting would cost you money.
- **Data provenance:** A diagnostic *Data Source* sensor reports whether you are seeing live hub data, a fallback (national feed or coarser granularity) or stale cached data.
- **Bundled Lovelace Custom Card:** `custom:midgley-gas-card` is served and registered by the integration — no manual resource setup. It shows the driver summary and warns when data is a fallback or stale.
- **No key needed by default:** The default production tier reads Midgley's static JSON CDN feeds with client-side location resolution.

---

## 📦 Installation via HACS

1. In Home Assistant, open **HACS** > **Integrations**.
2. Click the three dots (top right) > **Custom repositories**.
3. Add repository URL: `https://github.com/KoshiirRa/midgley-homeassistant` with category **Integration**.
4. Click **Download**, then restart Home Assistant.
5. In **Settings** > **Devices & Services**, click **Add Integration** and search for **Midgley Fuel Intelligence**.
6. The setup flow will automatically detect your Home Assistant coordinates!

### Gateway tiers

| Tier | Default URL | Feed type | API key |
| :--- | :--- | :--- | :--- |
| Production (default) | `https://midgley.starfleetengineers.com` | Static CDN (`/api/v1/combined_<locale>.json`) | Not used |
| Dwarvenbard | `https://local-dev.dwarvenbard.com` | Dynamic API (`/api/v1/combined`) | Optional |
| Dev VM / self-hosted | A LAN gateway on port 8000 (override it in the *Gateway Base URL* field) | Dynamic API | Optional |
| Custom | Your URL | You choose: static CDN or dynamic API | Optional (dynamic only) |

On dynamic gateways the API key is sent as the `X-API-Key` header and is never logged. If the gateway answers `401`/`403`, Home Assistant shows a re-authentication prompt where you can enter a new key; you can also change it later under **Configure**.

On the static CDN not every hub has a published feed yet. When a hub's feed returns `404`, the integration shows the **national** feed instead and the *Data Source* sensor reports `fallback`. The dynamic API serves every hub.

---

## 🏷️ Entities

Each config entry creates the entities below. Home Assistant builds the entity ID from the device name and the entity name when the entity is first registered, so the prefix depends on your location. Look your IDs up under **Settings** > **Devices & services** > **Midgley Fuel Intelligence**.

The examples use a *Predefined Metro* entry for Tulsa, whose device is named `Midgley Fuel Intelligence (Tulsa Metro Area, OK)`. For *Home Assistant location* and *GPS* entries the device name also carries the distance to the hub, for example `(12.3 mi away)`.

| Entity name | unique_id | Example entity ID | State |
| :--- | :--- | :--- | :--- |
| Current Retail Gas Price | `midgley_<entry_id>_current_price` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_current_retail_gas_price` | $/gal |
| 5-Day Forecast Gas Price | `midgley_<entry_id>_predicted_price_5d` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_5_day_forecast_gas_price` | $/gal |
| Expected Price Delta | `midgley_<entry_id>_expected_change` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_expected_price_delta` | $/gal |
| Forecast Trend Direction | `midgley_<entry_id>_direction` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_forecast_trend_direction` | `UP` / `DOWN` / `FLAT` |
| Fill-Up Recommendation | `midgley_<entry_id>_action` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_up_recommendation` | `FILL_UP_NOW` / `WAIT_TO_FILL` / `NEUTRAL` |
| Potential Fill-Up Savings | `midgley_<entry_id>_potential_savings` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_potential_fill_up_savings` | $ |
| Prediction Lower 95% CI | `midgley_<entry_id>_lower_95ci` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_prediction_lower_95_ci` | $/gal |
| Prediction Upper 95% CI | `midgley_<entry_id>_upper_95ci` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_prediction_upper_95_ci` | $/gal |
| Data Source *(diagnostic, new in 0.3.0)* | `midgley_<entry_id>_data_source` | `sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_data_source` | `live` / `fallback` / `stale` |
| Fill Tank Advisory Alert | `midgley_<locale>_fill_recommendation` | `binary_sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_tank_advisory_alert` | `on` when the action is `FILL_UP_NOW` |

See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md) for every attribute.

### Fill-up advisor

The advisor compares today's price (day 0) with `day_1_price` … `day_5_price`:

- **Optimal fill day** = the day with the lowest price (the earliest one on a tie). It is the `optimal_fill_day` attribute (`0` = today).
- `FILL_UP_NOW` — today is the cheapest day and waiting would cost at least $0.10 on a full tank.
- `WAIT_TO_FILL` — a later day is cheapest and waiting saves at least $0.10 on a full tank.
- `NEUTRAL` — prices are flat, or the difference is under $0.10 per tank.
- `potential_savings` = (price now − trough price) × tank size. It is `0` when today is the trough; the `cost_of_waiting` attribute then shows what putting off the fill would cost.

---

## 📊 Dashboard Lovelace Card

The `midgley-gas-card` is **automatically bundled** with the integration and registered in Home Assistant on startup. Once the integration is added, you can immediately use it in your dashboard:

Example Lovelace Card YAML (replace the entity IDs with yours):
```yaml
type: custom:midgley-gas-card
title: Local Gas Advisor
entity_current: sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_current_retail_gas_price
entity_forecast: sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_5_day_forecast_gas_price
entity_action: sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_up_recommendation
```

The card shows the forecast's driver summary (from the Fill-Up Recommendation sensor) and a warning when the data is a fallback or stale.

*(Note: If using manual YAML Lovelace mode or wanting manual resource declaration, the card is served at `/midgley_frontend/midgley-gas-card.js` as a `JavaScript Module`)*.

---

## 🤖 Example Automation

Notify mobile devices when today is the cheapest day to fill up:

```yaml
alias: "Midgley: Fill up today before prices rise"
description: "Alerts drivers when today is the cheapest day in the 5-day forecast."
trigger:
  - platform: state
    entity_id: binary_sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_tank_advisory_alert
    to: "on"
action:
  - service: notify.notify
    data:
      title: "⛽ Fill up today"
      message: >
        Today is the cheapest day to fill up in the next 5 days. Waiting would cost about
        ${{ state_attr('binary_sensor.midgley_fuel_intelligence_tulsa_metro_area_ok_fill_tank_advisory_alert', 'cost_of_waiting') }}
        on a full tank.
```

---

## ⬆️ Upgrading to 0.3.0

0.3.0 migrates existing entries automatically on startup. You don't need to reconfigure anything, and every entity keeps its unique_id, entity ID and history.

- **New production host.** The old default, `https://koshiirra.github.io/midgley`, now serves a "Midgley Has Moved" page. Entries that stored it, or the `production` tier, now use `https://midgley.starfleetengineers.com`.
- **Static vs dynamic is now explicit.** Each tier declares whether it is a static CDN or a dynamic API; custom tiers keep the kind 0.2.x detected from the URL.
- **Greenville is folded into Charlotte**, as in midgley 0.8.6. `greenville` is no longer a locale. Entries set to `greenville` now use `charlotte` (including the Fill Tank Advisory Alert entity, which keeps its old unique_id), ZIP prefixes 278/279 and coordinates near the old Greenville hub resolve to `charlotte`, and the `combined_greenville.json` feed is no longer read.
- **New hubs:** `chicago`, `houston`, `los_angeles`, `denver` and `new_york`. Their static feeds aren't published yet, so on the production tier they show national data with the *Data Source* sensor set to `fallback`. Entries whose coordinates now resolve to one of these hubs move from their previous nearest hub to it.
- **Advisor behaviour change.** The fill-up recommendation now follows the midgley#91 trough logic described above instead of fixed %/$ thresholds. `binary_sensor …_fill_tank_advisory_alert` is `on` exactly when the action is `FILL_UP_NOW`, and `potential_savings` is now (price now − trough) × tank size. Review automations that depend on either.
- **API key.** Dynamic tiers accept an optional API key (`X-API-Key`).
- **New diagnostic sensor:** *Data Source*.
- **Options are applied.** Tank capacity (and the API key) set under **Configure** now take effect; 0.2.x ignored them.
- **`www/midgley-gas-card.js` removed.** The card ships only inside the integration (`/midgley_frontend/midgley-gas-card.js`). If you added a `/local/midgley-gas-card.js` resource by hand, remove it.

---

## 🧪 Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

---

## 🔗 Cross-References

- **Main Forecasting Engine:** [KoshiirRa/midgley](https://github.com/KoshiirRa/midgley)
- **Android Auto Assistant:** [KoshiirRa/midgley-auto](https://github.com/KoshiirRa/midgley-auto)
- **Tracking Issue:** [midgley#20](https://github.com/KoshiirRa/midgley/issues/20)
