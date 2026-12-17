"""Device tracker platform for the Technicolor integration."""

from __future__ import annotations

import logging

from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import TechnicolorDevice
from .const import DOMAIN, EVENT_NEW_DEVICE
from .coordinator import TechnicolorCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Technicolor tracked devices."""
    coordinator: TechnicolorCoordinator = entry.runtime_data
    tracked: set[str] = set()

    @callback
    def _async_add_or_update_entities() -> None:
        announce_macs = {device.mac for device in coordinator.new_devices}
        coordinator.new_devices = []

        new_entities: list[TechnicolorDeviceTracker] = []
        for mac, device in (coordinator.data or {}).items():
            if mac in tracked:
                continue
            tracked.add(mac)
            new_entities.append(
                TechnicolorDeviceTracker(
                    coordinator,
                    device,
                    announce=mac in announce_macs,
                )
            )

        if new_entities:
            async_add_entities(new_entities)

    _async_add_or_update_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_or_update_entities))


class TechnicolorDeviceTracker(
    ScannerEntity, CoordinatorEntity[TechnicolorCoordinator]
):
    """Representation of a device connected to the Technicolor router."""

    _attr_entity_registry_enabled_default = True

    def __init__(
        self,
        coordinator: TechnicolorCoordinator,
        device: TechnicolorDevice,
        *,
        announce: bool = False,
    ) -> None:
        """Initialize the tracked device."""
        super().__init__(coordinator)
        self._mac = device.mac
        self._last_hostname = device.hostname
        self._announce_new = announce

        name = device.display_name
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            connections={(dr.CONNECTION_NETWORK_MAC, device.mac)},
            name=name,
        )

    @property
    def _current_device(self) -> TechnicolorDevice | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._mac)

    @property
    def unique_id(self) -> str:
        """Return the stable MAC-based unique ID."""
        return self._mac

    @property
    def mac_address(self) -> str:
        """Return the MAC address of the device."""
        return self._mac

    @property
    def hostname(self) -> str | None:
        """Return the last known router hostname of the device."""
        device = self._current_device
        if device and device.hostname:
            return device.hostname
        return self._last_hostname

    @property
    def ip_address(self) -> str | None:
        """Return the current IP address, or None while offline."""
        device = self._current_device
        if device and device.connected:
            return device.ip
        return None

    @property
    def is_connected(self) -> bool:
        """Return True if the router currently reports the device online."""
        device = self._current_device
        return bool(device and device.connected)

    @callback
    def _handle_coordinator_update(self) -> None:
        device = self._current_device
        if device and device.hostname:
            self._last_hostname = device.hostname
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        """Register for updates and announce a newly discovered device."""
        await super().async_added_to_hass()

        if not self._announce_new:
            return

        registry_entry = er.async_get(self.hass).async_get(self.entity_id)
        friendly_name = (
            registry_entry.name
            if registry_entry and registry_entry.name
            else self._attr_name
        ) or self._mac
        device = self._current_device or TechnicolorDevice(
            mac=self._mac, hostname=self._last_hostname, ip=None, connected=False
        )
        config_entry = self.coordinator.config_entry
        self.hass.bus.async_fire(
            EVENT_NEW_DEVICE,
            {
                "entry_id": config_entry.entry_id if config_entry else None,
                "entity_id": self.entity_id,
                "mac": self._mac,
                "ip": device.ip,
                "hostname": device.hostname,
                "friendly_name": friendly_name,
            },
        )
        _LOGGER.debug(
            "Announced new Technicolor device %s (%s)", friendly_name, self._mac
        )
