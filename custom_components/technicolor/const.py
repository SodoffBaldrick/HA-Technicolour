"""Constants for the Technicolor router presence integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "technicolor"

CONF_PORT = "port"
DEFAULT_PORT = 80
DEFAULT_SCAN_INTERVAL = 30
SCAN_INTERVAL = timedelta(seconds=DEFAULT_SCAN_INTERVAL)

STORAGE_VERSION = 1

EVENT_NEW_DEVICE = "technicolor_new_device"
