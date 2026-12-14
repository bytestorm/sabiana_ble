"""Night mode and weekly timer switches."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SabianaConfigEntry
from .entity import SabianaEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SabianaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [SabianaSwitch(coordinator, "night"), SabianaSwitch(coordinator, "timer")]
    )


class SabianaSwitch(SabianaEntity, SwitchEntity):
    def __init__(self, coordinator, field: str) -> None:
        super().__init__(coordinator, field)
        self._field = field
        self._attr_translation_key = "night_mode" if field == "night" else "weekly_timer"
        self._attr_icon = "mdi:weather-night" if field == "night" else "mdi:calendar-clock"

    @property
    def is_on(self) -> bool:
        return getattr(self.coordinator.data, self._field)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_apply(**{self._field: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_apply(**{self._field: False})
