"""Binary sensor platform for Midgley Fuel Intelligence."""
from __future__ import annotations

from typing import Any, Dict
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
    BinarySensorDeviceClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_LOCALE, CONF_UNIQUE_ID_LOCALE, VERSION
from .coordinator import MidgleyDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Midgley binary sensor entities."""
    coordinator: MidgleyDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    # Entries migrated from a retired locale (greenville -> charlotte) keep the
    # locale their unique_id was built from, so the entity keeps its ID and history.
    locale = entry.data.get(CONF_UNIQUE_ID_LOCALE) or entry.data[CONF_LOCALE]

    async_add_entities([MidgleyFillAlertBinarySensor(coordinator, entry, locale)])


class MidgleyFillAlertBinarySensor(
    CoordinatorEntity[MidgleyDataUpdateCoordinator], BinarySensorEntity
):
    """Binary sensor that is on when the advisor's action is FILL_UP_NOW.

    That is: today is the cheapest day in the 5-day forecast and waiting would
    cost at least the advisor threshold on a full tank (midgley#91 logic).
    """

    def __init__(
        self,
        coordinator: MidgleyDataUpdateCoordinator,
        entry: ConfigEntry,
        locale: str,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator)
        self._locale = locale
        self._attr_unique_id = f"{DOMAIN}_{locale}_fill_recommendation"
        self._attr_has_entity_name = True
        self.entity_description = BinarySensorEntityDescription(
            key="should_fill",
            name="Fill Tank Advisory Alert",
            device_class=BinarySensorDeviceClass.PROBLEM,
            icon="mdi:gas-station-alert",
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information."""
        locale_info = self.coordinator.data.get("locale", {})
        # When the national feed stands in for an unpublished hub, name the
        # device after the hub that was asked for, not after "national".
        locale_name = self.coordinator.data.get("hub_name") or locale_info.get(
            "name", self._locale.capitalize()
        )
        return DeviceInfo(
            identifiers={(DOMAIN, self._locale)},
            name=f"Midgley Fuel Intelligence ({locale_name})",
            manufacturer="Midgley Forecasting Engine",
            model=self.coordinator.data.get("model_version", "v1.6 Ipatieff"),
            sw_version=VERSION,
        )

    @property
    def is_on(self) -> bool:
        """Return true when the fill-up action is FILL_UP_NOW."""
        return bool(self.coordinator.data.get("should_fill", False))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Return attributes for automation triggers."""
        return {
            "action": self.coordinator.data.get("action"),
            "expected_change_dollars": self.coordinator.data.get("expected_change"),
            "expected_change_percent": self.coordinator.data.get("expected_pct"),
            "projected_direction": self.coordinator.data.get("direction"),
            "potential_savings": self.coordinator.data.get("potential_savings"),
            "optimal_fill_day": self.coordinator.data.get("optimal_fill_day"),
            "optimal_fill_price": self.coordinator.data.get("optimal_fill_price"),
            "cost_of_waiting": self.coordinator.data.get("cost_of_waiting"),
            "data_source_status": self.coordinator.data.get("data_source"),
        }
