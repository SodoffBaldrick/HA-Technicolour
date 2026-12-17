"""Unit tests for the Technicolor coordinator baseline/new-device logic."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "technicolor"

# --- Minimal Home Assistant stubs for coordinator tests ---------------------

if "technicolorgateway" not in sys.modules:
    tg = types.ModuleType("technicolorgateway")

    class _Gateway:
        def __init__(self, *args, **kwargs):
            pass

    tg.TechnicolorGateway = _Gateway
    sys.modules["technicolorgateway"] = tg


def _module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    sys.modules[name] = mod
    return mod


class _Dummy:
    pass


_store_backing: dict[str, dict] = {}


class _Store:
    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return _store_backing.get(self.key)

    async def async_save(self, data):
        _store_backing[self.key] = data


class _DataUpdateCoordinator:
    @classmethod
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, hass, logger, *, name, config_entry, update_interval):
        self.hass = hass
        self.logger = logger
        self.name = name
        self.config_entry = config_entry
        self.update_interval = update_interval
        self.data = None
        self.new_devices = []


class _UpdateFailed(Exception):
    pass


class _HomeAssistantError(Exception):
    pass


ha = _module("homeassistant")
ha.__path__ = []
_helpers = _module("homeassistant.helpers")
_helpers.__path__ = []
_module("homeassistant.config_entries", ConfigEntry=_Dummy)
_module("homeassistant.core", HomeAssistant=_Dummy)
_module("homeassistant.exceptions", HomeAssistantError=_HomeAssistantError)
_module("homeassistant.helpers.storage", Store=_Store)
_module(
    "homeassistant.helpers.update_coordinator",
    DataUpdateCoordinator=_DataUpdateCoordinator,
    UpdateFailed=_UpdateFailed,
)

# --- Component package -------------------------------------------------------

cc = _module("custom_components")
cc.__path__ = [str(ROOT / "custom_components")]
pkg = _module("custom_components.technicolor")
pkg.__path__ = [str(COMPONENT)]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


const = _load("custom_components.technicolor.const", COMPONENT / "const.py")
client_mod = _load("custom_components.technicolor.client", COMPONENT / "client.py")
coord_mod = _load("custom_components.technicolor.coordinator", COMPONENT / "coordinator.py")

TechnicolorCoordinator = coord_mod.TechnicolorCoordinator
TechnicolorDevice = client_mod.TechnicolorDevice
TechnicolorEmptyResponseError = client_mod.TechnicolorEmptyResponseError


class _FakeHass:
    async def async_add_executor_job(self, func, *args):
        return func(*args)


class _FakeEntry:
    entry_id = "test_entry"


class _FakeClient:
    def __init__(self, devices):
        self.devices = devices
        self.auth_calls = 0
        self.fetch_calls = 0
        self.fail_first_fetch = False

    def authenticate(self):
        self.auth_calls += 1

    def fetch_devices(self):
        self.fetch_calls += 1
        if self.fail_first_fetch:
            self.fail_first_fetch = False
            raise TechnicolorEmptyResponseError("session expired")
        return dict(self.devices)


def _device(mac: str, connected: bool) -> TechnicolorDevice:
    return TechnicolorDevice(
        mac=mac,
        hostname=f"device-{mac[-2:]}",
        ip="192.168.1.50" if connected else None,
        connected=connected,
    )


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        _store_backing.clear()

    def _new_coordinator(self, client):
        return TechnicolorCoordinator(_FakeHass(), _FakeEntry(), client)

    def test_baseline_then_new_connected_devices_only(self):
        a = _device("AA:AA:AA:AA:AA:01", True)
        b = _device("AA:AA:AA:AA:AA:02", False)
        c = _device("AA:AA:AA:AA:AA:03", True)
        d = _device("AA:AA:AA:AA:AA:04", False)

        client = _FakeClient({a.mac: a, b.mac: b})
        coordinator = self._new_coordinator(client)

        data = asyncio.run(coordinator._async_update_data())
        self.assertEqual(set(data), {a.mac, b.mac})
        self.assertEqual(coordinator.new_devices, [])
        self.assertEqual(
            _store_backing["technicolor.test_entry.seen_devices"]["seen_macs"],
            sorted([a.mac, b.mac]),
        )

        client.devices = {a.mac: a, b.mac: b, c.mac: c, d.mac: d}
        data = asyncio.run(coordinator._async_update_data())
        self.assertEqual(set(data), {a.mac, b.mac, c.mac, d.mac})
        self.assertEqual(coordinator.new_devices, [c])
        self.assertEqual(
            _store_backing["technicolor.test_entry.seen_devices"]["seen_macs"],
            sorted([a.mac, b.mac, c.mac, d.mac]),
        )

    def test_known_devices_are_not_announced_after_restart(self):
        a = _device("AA:AA:AA:AA:AA:01", True)
        b = _device("AA:AA:AA:AA:AA:02", True)

        client = _FakeClient({a.mac: a, b.mac: b})
        coordinator = self._new_coordinator(client)
        asyncio.run(coordinator._async_update_data())

        # A second coordinator simulates a Home Assistant restart reading the store.
        restarted = self._new_coordinator(_FakeClient({a.mac: a, b.mac: b}))
        asyncio.run(restarted._async_update_data())
        self.assertEqual(restarted.new_devices, [])

    def test_expired_session_reauths_once(self):
        a = _device("AA:AA:AA:AA:AA:01", True)
        client = _FakeClient({a.mac: a})
        coordinator = self._new_coordinator(client)
        asyncio.run(coordinator._async_update_data())
        self.assertEqual(client.auth_calls, 1)

        client.devices = {a.mac: a, "AA:AA:AA:AA:AA:02": _device("AA:AA:AA:AA:AA:02", True)}
        client.fail_first_fetch = True
        asyncio.run(coordinator._async_update_data())
        self.assertEqual(client.auth_calls, 2)
        self.assertEqual(len(coordinator.new_devices), 1)
        self.assertEqual(coordinator.new_devices[0].mac, "AA:AA:AA:AA:AA:02")


if __name__ == "__main__":
    unittest.main()
