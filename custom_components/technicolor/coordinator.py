"""Data update coordinator for the Technicolor integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import (
    TechnicolorAuthError,
    TechnicolorClient,
    TechnicolorConnectionError,
    TechnicolorDevice,
    TechnicolorEmptyResponseError,
    TechnicolorError,
)
from .const import DOMAIN, SCAN_INTERVAL, STORAGE_VERSION

_LOGGER = logging.getLogger(__name__)


class TechnicolorCoordinator(DataUpdateCoordinator[dict[str, TechnicolorDevice]]):
    """Poll the router and remember devices seen before."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: TechnicolorClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self._store: Store[dict[str, list[str]]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.seen_devices"
        )
        self._seen_macs: set[str] = set()
        self._store_loaded = False
        self._baseline_initialized = False
        self._authenticated = False
        # Newly seen, connected devices from the most recent refresh.
        self.new_devices: list[TechnicolorDevice] = []

    async def _async_load_store(self) -> None:
        """Load the set of MAC addresses previously seen."""
        if self._store_loaded:
            return
        self._store_loaded = True

        data = await self._store.async_load()
        if not isinstance(data, dict):
            return

        seen = data.get("seen_macs")
        if not isinstance(seen, list):
            return

        self._seen_macs = {mac for mac in seen if isinstance(mac, str)}
        self._baseline_initialized = True

    async def _async_save_store(self) -> None:
        """Persist the seen MAC addresses."""
        try:
            await self._store.async_save({"seen_macs": sorted(self._seen_macs)})
        except (HomeAssistantError, OSError) as err:
            _LOGGER.warning("Could not save seen Technicolor devices: %s", err)

    async def _async_update_data(self) -> dict[str, TechnicolorDevice]:
        """Authenticate as needed and fetch the current device list."""
        await self._async_load_store()

        try:
            if not self._authenticated:
                await self.hass.async_add_executor_job(self.client.authenticate)
                self._authenticated = True

            try:
                devices = await self.hass.async_add_executor_job(
                    self.client.fetch_devices
                )
            except (TechnicolorAuthError, TechnicolorEmptyResponseError):
                # Sessions on these routers can expire. Try one fresh login.
                self._authenticated = False
                await self.hass.async_add_executor_job(self.client.authenticate)
                self._authenticated = True
                devices = await self.hass.async_add_executor_job(
                    self.client.fetch_devices
                )
        except TechnicolorConnectionError as err:
            self._authenticated = False
            raise UpdateFailed(f"Unable to update Technicolor router: {err}") from err
        except TechnicolorError as err:
            self._authenticated = False
            raise UpdateFailed(f"Unable to update Technicolor router: {err}") from err

        if not self._baseline_initialized:
            # First run: record existing devices without announcing them.
            self._seen_macs.update(devices)
            self._baseline_initialized = True
            await self._async_save_store()
            self.new_devices = []
            return devices

        unseen = [device for mac, device in devices.items() if mac not in self._seen_macs]
        if unseen:
            self._seen_macs.update(device.mac for device in unseen)
            await self._async_save_store()

        self.new_devices = [device for device in unseen if device.connected]
        return devices
