"""Sabiana fancoils with a CB-Touch panel, over Bluetooth LE."""
from __future__ import annotations

from homeassistant.const import CONF_ADDRESS, CONF_NAME, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_KEY
from .coordinator import SabianaConfigEntry, SabianaCoordinator
from .device import SabianaDevice

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CLIMATE, Platform.SENSOR, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: SabianaConfigEntry) -> bool:
    device = SabianaDevice(
        hass,
        entry.data[CONF_ADDRESS],
        bytes.fromhex(entry.data[CONF_KEY]),
        entry.data.get(CONF_NAME, entry.title),
    )
    coordinator = SabianaCoordinator(hass, entry, device)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SabianaConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.device.disconnect()
    return unloaded
