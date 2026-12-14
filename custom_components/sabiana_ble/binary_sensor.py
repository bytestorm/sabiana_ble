"""Alarm and heat/cool demand."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SabianaConfigEntry
from .entity import SabianaEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SabianaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([SabianaAlarm(coordinator), SabianaDemand(coordinator)])


class SabianaAlarm(SabianaEntity, BinarySensorEntity):
    _attr_translation_key = "alarm"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "alarm")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.alarms)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"alarms": self.coordinator.data.alarms}


class SabianaDemand(SabianaEntity, BinarySensorEntity):
    """The unit's own thermostat asks for heating or cooling."""

    _attr_translation_key = "demand"
    _attr_icon = "mdi:thermostat"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "demand")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.thermo_request
