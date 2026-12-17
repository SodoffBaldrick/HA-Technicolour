"""Unit tests for the Technicolor integration helpers."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "technicolor"

# The real library is only needed at runtime; stub it for pure parsing tests.
if "technicolorgateway" not in sys.modules:
    stub = types.ModuleType("technicolorgateway")

    class _FakeGateway:  # pragma: no cover - only imported, never used here
        def __init__(self, *args, **kwargs):
            pass

    stub.TechnicolorGateway = _FakeGateway
    sys.modules["technicolorgateway"] = stub


def _load_component_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


client_module = _load_component_module("technicolor_client_under_test", COMPONENT / "client.py")
const_module = _load_component_module("technicolor_const_under_test", COMPONENT / "const.py")

_MAC_RE = client_module._MAC_RE
normalize_mac = client_module.normalize_mac
parse_devices = client_module.parse_devices
EVENT_NEW_DEVICE = const_module.EVENT_NEW_DEVICE
SCAN_INTERVAL = const_module.SCAN_INTERVAL


class NormalizeMacTests(unittest.TestCase):
    def test_accepts_common_formats(self) -> None:
        self.assertEqual(normalize_mac("aa:bb:cc:dd:ee:ff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(normalize_mac("aa-bb-cc-dd-ee-ff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(normalize_mac("aabbccddeeff"), "AA:BB:CC:DD:EE:FF")
        self.assertEqual(normalize_mac(" AA:BB:CC:DD:EE:FF "), "AA:BB:CC:DD:EE:FF")

    def test_rejects_invalid_values(self) -> None:
        for value in (None, "", "not-a-mac", "aa:bb:cc:dd:ee", "gg:bb:cc:dd:ee:ff", 123):
            self.assertIsNone(normalize_mac(value), value)

    def test_mac_regex_matches_normalized_form(self) -> None:
        self.assertRegex("AA:BB:CC:DD:EE:FF", _MAC_RE)


class ParseDevicesTests(unittest.TestCase):
    def test_parses_connected_offline_and_skips_invalid(self) -> None:
        devices = parse_devices(
            [
                {
                    "name": "Pixel-9a",
                    "ip": "192.168.1.178",
                    "mac": "AE:33:93:EE:D5:91",
                },
                {
                    "name": "Unknown-ea:32:a1:4e:45:a3",
                    "ip": "",
                    "mac": "ea:32:a1:4e:45:a3",
                },
                {"name": "No MAC", "ip": "192.168.1.200", "mac": "invalid"},
                {
                    "name": "",
                    "ip": "  192.168.1.129  ",
                    "mac": "b4-10-7a-0f-ba-8c",
                },
            ]
        )

        self.assertEqual(len(devices), 3)

        pixel = devices["AE:33:93:EE:D5:91"]
        self.assertTrue(pixel.connected)
        self.assertEqual(pixel.hostname, "Pixel-9a")
        self.assertEqual(pixel.ip, "192.168.1.178")

        offline = devices["EA:32:A1:4E:45:A3"]
        self.assertFalse(offline.connected)
        self.assertIsNone(offline.ip)

        unknown = devices["B4:10:7A:0F:BA:8C"]
        self.assertTrue(unknown.connected)
        self.assertIsNone(unknown.hostname)
        self.assertEqual(unknown.ip, "192.168.1.129")
        self.assertEqual(unknown.display_name, "Unknown device (B4:10:7A:0F:BA:8C)")

    def test_requires_list(self) -> None:
        with self.assertRaises(Exception):
            parse_devices(None)
        with self.assertRaises(Exception):
            parse_devices({"name": "not a list"})


class ConstantsTests(unittest.TestCase):
    def test_defaults(self) -> None:
        self.assertEqual(SCAN_INTERVAL.total_seconds(), 30)
        self.assertEqual(EVENT_NEW_DEVICE, "technicolor_new_device")


if __name__ == "__main__":
    unittest.main()
