"""Client and parsing helpers for Technicolor routers."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from technicolorgateway import TechnicolorGateway

_LOGGER = logging.getLogger(__name__)

_MAC_RE = re.compile(r"^[0-9A-F]{2}(?::[0-9A-F]{2}){5}$")


class TechnicolorError(Exception):
    """Base error for the Technicolor client."""


class TechnicolorAuthError(TechnicolorError):
    """Authentication with the router failed."""


class TechnicolorConnectionError(TechnicolorError):
    """The router could not be reached."""


class TechnicolorEmptyResponseError(TechnicolorError):
    """The router returned no usable device list."""


@dataclass(frozen=True, slots=True)
class TechnicolorDevice:
    """A device reported by the Technicolor router."""

    mac: str
    hostname: str | None
    ip: str | None
    connected: bool

    @property
    def display_name(self) -> str:
        """Return a human-readable fallback name."""
        return self.hostname or f"Unknown device ({self.mac})"


def normalize_mac(value: Any) -> str | None:
    """Normalize a MAC address to uppercase colon-separated form."""
    if not isinstance(value, str):
        return None

    cleaned = value.strip().replace("-", ":").upper()
    if len(cleaned) == 12 and ":" not in cleaned:
        cleaned = ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))
    if not _MAC_RE.match(cleaned):
        return None
    return cleaned


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_devices(raw: Any) -> dict[str, TechnicolorDevice]:
    """Parse the raw device modal response into devices keyed by MAC."""
    if not isinstance(raw, (list, tuple)):
        raise TechnicolorEmptyResponseError(
            f"Unexpected device list type: {type(raw).__name__}"
        )

    devices: dict[str, TechnicolorDevice] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue

        mac = normalize_mac(item.get("mac"))
        if mac is None:
            _LOGGER.debug("Ignoring device with invalid MAC: %s", item.get("mac"))
            continue

        hostname = _clean_text(item.get("name"))
        ip_address = _clean_text(item.get("ip"))
        connected = ip_address is not None
        devices[mac] = TechnicolorDevice(
            mac=mac,
            hostname=hostname,
            ip=ip_address if connected else None,
            connected=connected,
        )

    return devices


class TechnicolorClient:
    """Blocking client wrapper around pytechnicolor."""

    def __init__(self, host: str, port: int, username: str, password: str) -> None:
        self._host = host
        self._port = port
        self._gateway = TechnicolorGateway(host, str(port), username, password)

    def authenticate(self) -> None:
        """Authenticate with the router."""
        try:
            self._gateway.authenticate()
        except Exception as err:  # noqa: BLE001 - library raises generic exceptions
            message = str(err)
            lower = message.lower()
            if "authenticate" in lower or "password" in lower:
                raise TechnicolorAuthError(
                    f"Authentication with {self._host} failed: {message}"
                ) from err
            raise TechnicolorConnectionError(
                f"Could not connect to {self._host}:{self._port}: {message}"
            ) from err

    def fetch_devices(self) -> dict[str, TechnicolorDevice]:
        """Fetch the current device list from the router."""
        try:
            raw = self._gateway.get_device_modal()
        except Exception as err:  # noqa: BLE001 - library raises generic exceptions
            raise TechnicolorConnectionError(
                f"Could not read devices from {self._host}: {err}"
            ) from err

        devices = parse_devices(raw)
        if not devices:
            raise TechnicolorEmptyResponseError(
                f"{self._host} returned no devices; authentication may have failed"
            )
        return devices
