"""Climate entity for a Sabiana fancoil."""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SabianaConfigEntry
from .entity import SabianaEntity
from .protocol import (
    FAN_LINEAR_MAX,
    FAN_LINEAR_MIN,
    FAN_LINEAR_STEP,
    MODE_AUTO,
    MODE_COOL,
    MODE_FAN_ONLY,
    MODE_HEAT,
    fan_to_level,
    level_to_fan,
)

MODE_TO_HVAC = {
    MODE_COOL: HVACMode.COOL,
    MODE_HEAT: HVACMode.HEAT,
    MODE_AUTO: HVACMode.HEAT_COOL,
    MODE_FAN_ONLY: HVACMode.FAN_ONLY,
}
HVAC_TO_MODE = {v: k for k, v in MODE_TO_HVAC.items()}

FAN_AUTO_NAME = "auto"
FAN_MODES = [FAN_AUTO_NAME] + [
    f"{(fan - 10) / 10:g}" for fan in range(FAN_LINEAR_MIN, FAN_LINEAR_MAX + 1, FAN_LINEAR_STEP)
]


async def async_setup_entry(
    hass: HomeAssistant, entry: SabianaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SabianaClimate(entry.runtime_data)])


class SabianaClimate(SabianaEntity, ClimateEntity):
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_precision = 0.1
    _attr_fan_modes = FAN_MODES
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "climate")

    @property
    def _status(self):
        return self.coordinator.data

    @property
    def hvac_modes(self) -> list[HVACMode]:
        modes = [HVACMode.OFF, HVACMode.COOL, HVACMode.HEAT, HVACMode.FAN_ONLY]
        if self._status.auto_available:
            modes.insert(3, HVACMode.HEAT_COOL)
        return modes

    @property
    def hvac_mode(self) -> HVACMode:
        if not self._status.on:
            return HVACMode.OFF
        return MODE_TO_HVAC.get(self._status.mode, HVACMode.HEAT)

    @property
    def hvac_action(self) -> HVACAction:
        s = self._status
        if not s.on:
            return HVACAction.OFF
        if s.mode == MODE_FAN_ONLY:
            return HVACAction.FAN
        if not s.thermo_request:
            return HVACAction.IDLE
        if s.mode == MODE_COOL:
            return HVACAction.COOLING
        if s.mode == MODE_HEAT:
            return HVACAction.HEATING
        return HVACAction.COOLING if s.room_temp > s.setpoint_auto else HVACAction.HEATING

    @property
    def native_current_temperature(self) -> float:
        return self._status.room_temp

    def _shown_mode(self) -> int:
        s = self._status
        return s.mode if s.on and s.mode in MODE_TO_HVAC else self.coordinator.last_mode

    @property
    def native_target_temperature(self) -> float | None:
        return self._status.setpoint_for(self._shown_mode())

    @property
    def min_temp(self) -> float:
        s = self._status
        return (s.range_cool if self._shown_mode() == MODE_COOL else s.range_heat)[0]

    @property
    def max_temp(self) -> float:
        s = self._status
        return (s.range_cool if self._shown_mode() == MODE_COOL else s.range_heat)[1]

    @property
    def fan_mode(self) -> str:
        level = fan_to_level(self._status.fan)
        return FAN_AUTO_NAME if level is None else f"{level:g}"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self._status
        return {
            "night_mode": s.night,
            "timer": s.timer,
            "alarms": s.alarms,
            "unit_clock": "{}/{:02d}:{:02d}".format(*s.clock),
        }

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.coordinator.async_apply(on=False)
        else:
            await self.coordinator.async_apply(on=True, mode=HVAC_TO_MODE[hvac_mode])

    async def async_turn_on(self) -> None:
        await self.coordinator.async_apply(on=True)

    async def async_turn_off(self) -> None:
        await self.coordinator.async_apply(on=False)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        changes: dict[str, Any] = {}
        hvac_mode = kwargs.get("hvac_mode")
        if hvac_mode is not None:
            if hvac_mode == HVACMode.OFF:
                changes["on"] = False
            else:
                changes["on"] = True
                changes["mode"] = HVAC_TO_MODE[hvac_mode]
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            changes["setpoint"] = round(float(temp) * 2) / 2
            changes.setdefault("mode", self._shown_mode())
        await self.coordinator.async_apply(**changes)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        level = None if fan_mode == FAN_AUTO_NAME else float(fan_mode)
        await self.coordinator.async_apply(fan=level_to_fan(level))
