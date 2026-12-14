"""Setup dialog: pick a unit, pair it with the panel buttons (or paste a known key)."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from .const import CONF_KEY, DOMAIN
from .device import SabianaDevice, SabianaUnavailable
from .protocol import KEY_LENGTH, ProtocolError

_LOGGER = logging.getLogger(__name__)

NAMES = ("SVEV", "SVET", "SVBT", "SVBA")


class SabianaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._address: str | None = None
        self._found: dict[str, str] = {}

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._address = discovery_info.address
        self.context["title_placeholders"] = {"address": discovery_info.address}
        return await self.async_step_pair()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(self._address)
            self._abort_if_unique_id_configured()
            return await self.async_step_pair()
        configured = self._async_current_ids(include_ignore=False)
        for info in async_discovered_service_info(self.hass, connectable=False):
            if info.name in NAMES and info.address not in configured:
                self._found[info.address] = f"{info.name} {info.address} ({info.rssi} dBm)"
        if not self._found:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(self._found)}),
        )

    async def async_step_pair(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        assert self._address is not None
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            key_hex = user_input.get(CONF_KEY, "").strip().replace(" ", "").lower()
            device = SabianaDevice(self.hass, self._address, None, name)
            try:
                if key_hex:
                    key = bytes.fromhex(key_hex)
                    if len(key) != KEY_LENGTH:
                        raise ValueError
                    device.key = key
                else:
                    key = await device.pair()
                status = await device.read_status()
            except ValueError:
                errors[CONF_KEY] = "invalid_key"
            except SabianaUnavailable as err:
                _LOGGER.warning("Pairing %s failed: %s", self._address, err)
                errors["base"] = "cannot_connect"
            except ProtocolError as err:
                _LOGGER.warning("Pairing %s failed: %s", self._address, err)
                errors["base"] = "pairing_failed"
            else:
                _LOGGER.info("Paired %s: %s, room %.1f °C", self._address, status.model_name, status.room_temp)
                return self.async_create_entry(
                    title=name,
                    data={CONF_ADDRESS: self._address, CONF_NAME: name, CONF_KEY: key.hex()},
                )
            finally:
                await device.disconnect()
        return self.async_show_form(
            step_id="pair",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, "")): str,
                    vol.Optional(CONF_KEY, default=""): str,
                }
            ),
            description_placeholders={"address": self._address},
            errors=errors,
        )
