"""Room temperature sensor."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SabianaConfigEntry
from .entity import SabianaEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SabianaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SabianaRoomTemperature(entry.runtime_data)])


class SabianaRoomTemperature(SabianaEntity, SensorEntity):
    _attr_translation_key = "room_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "room_temperature")

    @property
    def native_value(self) -> float:
        return self.coordinator.data.room_temp
