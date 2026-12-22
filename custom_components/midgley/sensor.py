"""Sensor platform for Midgley Fuel Intelligence."""
from __future__ import annotations

from typing import Any, Dict
from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_LOCALE, DATA_STATUS_OPTIONS, VERSION
from .coordinator import MidgleyDataUpdateCoordinator

SENSOR_TYPES: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="current_price",
        name="Current Retail Gas Price",
        native_unit_of_measurement="$/gal",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gas-station",
    ),
    SensorEntityDescription(
        key="predicted_price_5d",
        name="5-Day Forecast Gas Price",
        native_unit_of_measurement="$/gal",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:chart-line",
    ),
    SensorEntityDescription(
        key="expected_change",
        name="Expected Price Delta",
        native_unit_of_measurement="$/gal",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:delta",
    ),
    SensorEntityDescription(
        key="direction",
        name="Forecast Trend Direction",
        icon="mdi:trending-neutral",
    ),
    SensorEntityDescription(
        key="action",
        name="Fill-Up Recommendation",
        icon="mdi:car-clock",
    ),
    SensorEntityDescription(
        key="potential_savings",
        name="Potential Fill-Up Savings",
        native_unit_of_measurement="$",
        device_class=SensorDeviceClass.MONETARY,
        icon="mdi:cash-multiple",
    ),
    SensorEntityDescription(
        key="lower_95ci",
        name="Prediction Lower 95% CI",
        native_unit_of_measurement="$/gal",
        device_class=SensorDeviceClass.MONETARY,
        icon="mdi:arrow-down-bold",
    ),
    SensorEntityDescription(
        key="upper_95ci",
        name="Prediction Upper 95% CI",
        native_unit_of_measurement="$/gal",
        device_class=SensorDeviceClass.MONETARY,
        icon="mdi:arrow-up-bold",
    ),
    SensorEntityDescription(
        key="data_source",
        name="Data Source",
        device_class=SensorDeviceClass.ENUM,
        options=DATA_STATUS_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:database-check",
    ),
)

ADVISOR_KEYS = ("action", "potential_savings")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Midgley sensor entities."""
    coordinator: MidgleyDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    locale = entry.data.get(CONF_LOCALE, "national")

    entities = [
        MidgleySensor(coordinator, entry, description, locale)
        for description in SENSOR_TYPES
    ]

    async_add_entities(entities)


class MidgleySensor(CoordinatorEntity[MidgleyDataUpdateCoordinator], SensorEntity):
    """Representation of a Midgley sensor."""

    def __init__(
        self,
        coordinator: MidgleyDataUpdateCoordinator,
        entry: ConfigEntry,
        description: SensorEntityDescription,
        locale: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._locale = locale
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{description.key}"
        self._attr_has_entity_name = True

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information."""
        disp_name = self.coordinator.data.get("display_name", self._locale.capitalize())
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.config_entry.entry_id if hasattr(self.coordinator, 'config_entry') and self.coordinator.config_entry else self._locale)},
            name=f"Midgley Fuel Intelligence ({disp_name})",
            manufacturer="Midgley Forecasting Engine",
            model=self.coordinator.data.get("model_version", "v1.6 Ipatieff"),
            sw_version=VERSION,
        )

    @property
    def native_value(self) -> Any:
        """Return state of sensor."""
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Return extra state attributes."""
        data = self.coordinator.data
        key = self.entity_description.key
        attrs: Dict[str, Any] = {
            "locale": self._locale,
            "target_date": data.get("target_date"),
            "model_version": data.get("model_version"),
            "resolved_location": data.get("resolved_meta"),
            "data_source_status": data.get("data_source"),
        }
        if key == "current_price":
            attrs.update(data.get("provenance") or {})
        elif key == "predicted_price_5d":
            for day in range(1, 6):
                attrs[f"day_{day}_price"] = data.get(f"day_{day}_price")
            attrs.update(data.get("model_confidence") or {})
        elif key in ("lower_95ci", "upper_95ci"):
            attrs.update(data.get("model_confidence") or {})
        elif key == "data_source":
            attrs.update(data.get("source_info") or {})
            attrs.update(data.get("provenance") or {})
        if key in ADVISOR_KEYS:
            attrs["optimal_fill_day"] = data.get("optimal_fill_day")
            attrs["optimal_fill_price"] = data.get("optimal_fill_price")
            attrs["savings_per_gallon"] = data.get("savings_per_gallon")
            attrs["cost_of_waiting"] = data.get("cost_of_waiting")
        if key == "action":
            attrs["driver_summary"] = data.get("driver_summary")
            attrs["key_drivers"] = data.get("key_drivers")
        return attrs
