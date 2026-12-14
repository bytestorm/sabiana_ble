"""BLE link to one Sabiana unit."""
from __future__ import annotations

import asyncio
import logging
import time

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import REPLY_DELAY
from .protocol import (
    CHAR_UUID,
    CMD_READ_STATUS,
    KEY_LENGTH,
    PAIR_REQUEST,
    ProtocolError,
    Settings,
    Status,
    check_write_reply,
    decode_status,
    encode_settings,
    status_from_reply,
    wrap,
)

_LOGGER = logging.getLogger(__name__)


class SabianaUnavailable(Exception):
    """No connectable Bluetooth adapter or proxy can reach the unit."""


class SabianaDevice:
    """Talks to one unit. All calls are serialized by a lock."""

    def __init__(self, hass: HomeAssistant, address: str, key: bytes | None, name: str) -> None:
        self.hass = hass
        self.address = address
        self.key = key
        self.name = name
        self._client: BleakClientWithServiceCache | None = None
        self._lock = asyncio.Lock()

    def _ble_device(self) -> BLEDevice:
        device = bluetooth.async_ble_device_from_address(self.hass, self.address, connectable=True)
        if device is None:
            raise SabianaUnavailable(
                f"{self.address} is not seen by any connectable Bluetooth adapter or proxy"
            )
        return device

    async def _ensure_connected(self) -> BleakClientWithServiceCache:
        if self._client is not None and self._client.is_connected:
            return self._client
        device = self._ble_device()
        _LOGGER.debug("%s: connecting", self.name)
        started = time.monotonic()
        self._client = await establish_connection(
            BleakClientWithServiceCache,
            device,
            self.name,
            disconnected_callback=self._on_disconnect,
            max_attempts=3,
            ble_device_callback=self._ble_device,
        )
        _LOGGER.debug(
            "%s: connected in %.2f s, MTU %s",
            self.name, time.monotonic() - started, getattr(self._client, "mtu_size", "?"),
        )
        return self._client

    def _on_disconnect(self, _client) -> None:
        _LOGGER.debug("%s: disconnected", self.name)
        self._client = None

    async def disconnect(self) -> None:
        client, self._client = self._client, None
        if client is not None and client.is_connected:
            try:
                await client.disconnect()
            except BleakError as err:
                _LOGGER.debug("%s: disconnect failed: %s", self.name, err)

    async def _exchange(self, client: BleakClientWithServiceCache, value: bytes) -> bytes:
        """Write a value with response, wait like the app, read the reply."""
        await client.write_gatt_char(CHAR_UUID, value, response=True)
        await asyncio.sleep(REPLY_DELAY)
        reply = bytes(await client.read_gatt_char(CHAR_UUID))
        _LOGGER.debug("%s: wrote %s, read %s", self.name, value.hex(), reply.hex())
        return reply

    async def _transact(self, value: bytes) -> bytes:
        """Connect, do one exchange, disconnect."""
        async with self._lock:
            started = time.monotonic()
            try:
                client = await self._ensure_connected()
                reply = await self._exchange(client, value)
            except (BleakError, TimeoutError) as err:
                raise SabianaUnavailable(f"{self.name}: BLE error: {err}") from err
            finally:
                # Nothing needs the link after the reply: free the proxy slot at once.
                await self.disconnect()
        _LOGGER.debug("%s: link used for %.2f s", self.name, time.monotonic() - started)
        return reply

    async def pair(self) -> bytes:
        """Get the unit key. The unit must be in pairing mode."""
        reply = await self._transact(PAIR_REQUEST)
        if len(reply) != KEY_LENGTH:
            raise ProtocolError(f"unexpected pairing reply {reply.hex()}")
        self.key = reply
        return reply

    async def read_status(self) -> Status:
        assert self.key is not None
        reply = await self._transact(wrap(CMD_READ_STATUS, self.key))
        return decode_status(status_from_reply(reply))

    async def write_settings(self, settings: Settings) -> Status | None:
        """Send the settings, then read the status on the same link.

        Returns the new status, or None if the command went through but the
        status read after it failed (the next poll reads it then).
        """
        assert self.key is not None
        frame = encode_settings(settings, dt_util.now())
        async with self._lock:
            started = time.monotonic()
            try:
                try:
                    client = await self._ensure_connected()
                    check_write_reply(await self._exchange(client, wrap(frame, self.key)))
                except (BleakError, TimeoutError) as err:
                    raise SabianaUnavailable(f"{self.name}: BLE error: {err}") from err
                try:
                    reply = await self._exchange(client, wrap(CMD_READ_STATUS, self.key))
                    status = decode_status(status_from_reply(reply))
                except (BleakError, TimeoutError, ProtocolError) as err:
                    _LOGGER.debug("%s: status read after the command failed: %s", self.name, err)
                    status = None
            finally:
                await self.disconnect()
        _LOGGER.debug("%s: link used for %.2f s", self.name, time.monotonic() - started)
        return status
