"""Base entity for Sabiana BLE."""
from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SabianaCoordinator


class SabianaEntity(CoordinatorEntity[SabianaCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SabianaCoordinator, key: str) -> None:
        super().__init__(coordinator)
        address = coordinator.device.address
        self._attr_unique_id = f"{address}_{key}"
        status = coordinator.data
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=coordinator.device.name,
            manufacturer="Sabiana",
            model=status.model_name if status else None,
            model_id=status.model if status else None,
            sw_version=f"{status.fw_main} (BLE {status.fw_ble})" if status else None,
        )
