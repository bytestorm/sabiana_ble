"""Polls one unit and keeps the last command until the unit reports it."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PENDING_HOLD, UPDATE_INTERVAL
from .device import SabianaDevice, SabianaUnavailable
from .protocol import (
    MODE_COOL,
    MODE_HEAT,
    MODE_OFF,
    ProtocolError,
    Settings,
    Status,
    settings_from_status,
)

_LOGGER = logging.getLogger(__name__)

type SabianaConfigEntry = ConfigEntry[SabianaCoordinator]


def _matches(status: Status, settings: Settings) -> bool:
    return (
        status.on == settings.on
        and (not settings.on or status.mode == settings.mode)
        and status.fan == settings.fan
        and (settings.setpoint is None or status.setpoint_for(settings.mode) == settings.setpoint)
        and status.night == settings.night
        and status.timer == settings.timer
    )


def _overlay(status: Status, settings: Settings) -> Status:
    changes = {
        "on": settings.on,
        "mode": settings.mode,
        "fan": settings.fan,
        "night": settings.night,
        "timer": settings.timer,
    }
    if settings.setpoint is not None:
        if settings.mode == MODE_COOL:
            changes["setpoint_cool"] = settings.setpoint
        elif settings.mode == MODE_HEAT:
            changes["setpoint_heat"] = settings.setpoint
        else:
            changes["setpoint_auto"] = settings.setpoint
    return replace(status, **changes)


class SabianaCoordinator(DataUpdateCoordinator[Status]):
    """Reads the status every 15 s, and right after each command on the same link."""

    def __init__(self, hass: HomeAssistant, entry: SabianaConfigEntry, device: SabianaDevice) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {device.name}",
            update_interval=UPDATE_INTERVAL,
        )
        self.device = device
        self.reported: Status | None = None  # the last status exactly as the unit sent it
        self._pending: Settings | None = None
        self._pending_since: datetime | None = None
        self.last_mode = MODE_HEAT

    async def _async_update_data(self) -> Status:
        try:
            status = await self.device.read_status()
        except (SabianaUnavailable, ProtocolError) as err:
            raise UpdateFailed(str(err)) from err
        return self._merge(status)

    def _merge(self, status: Status) -> Status:
        """Take a fresh status; keep showing the last command while the unit disagrees."""
        self.reported = status
        if status.mode != MODE_OFF:
            self.last_mode = status.mode
        if self._pending is None:
            return status
        if _matches(status, self._pending):
            _LOGGER.debug("%s: unit confirmed the last command", self.device.name)
            self._pending = None
            return status
        age = dt_util.utcnow() - self._pending_since
        if age < PENDING_HOLD:
            _LOGGER.info(
                "%s: status %s does not show the last command yet (%s s); keeping the command",
                self.device.name, status.raw.hex(), int(age.total_seconds()),
            )
            return _overlay(status, self._pending)
        _LOGGER.warning(
            "%s: the unit never reported the last command %s; trusting the status %s",
            self.device.name, self._pending, status.raw.hex(),
        )
        self._pending = None
        return status

    async def async_apply(self, **changes) -> None:
        """Change some settings and send the full settings to the unit."""
        if self.data is None:
            raise HomeAssistantError(f"{self.device.name}: no status from the unit yet")
        settings = replace(settings_from_status(self.data), **changes)
        if settings.mode == MODE_OFF:
            settings = replace(settings, mode=self.last_mode)
        if "setpoint" not in changes:
            # each mode keeps its own setpoint in the unit
            settings = replace(settings, setpoint=self.data.setpoint_for(settings.mode))
        try:
            status = await self.device.write_settings(settings)
        except (SabianaUnavailable, ProtocolError) as err:
            raise HomeAssistantError(f"{self.device.name}: command failed: {err}") from err
        if settings.on:
            self.last_mode = settings.mode
        self._pending = settings
        self._pending_since = dt_util.utcnow()
        if status is None:
            self.async_set_updated_data(_overlay(self.data, settings))
        else:
            self.async_set_updated_data(self._merge(status))
