"""Config flow for the Technicolor integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .client import (
    TechnicolorAuthError,
    TechnicolorClient,
    TechnicolorEmptyResponseError,
    TechnicolorError,
)
from .const import CONF_PORT, DEFAULT_PORT, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


async def _async_validate_input(
    hass: HomeAssistant,
    host: str,
    port: int,
    username: str,
    password: str,
) -> None:
    """Validate the connection to the router."""
    client = TechnicolorClient(host, port, username, password)
    await hass.async_add_executor_job(client.authenticate)
    await hass.async_add_executor_job(client.fetch_devices)


class TechnicolorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Technicolor."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial configuration step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            username = str(user_input[CONF_USERNAME])
            password = str(user_input[CONF_PASSWORD])

            for existing in self._async_current_entries():
                if (
                    existing.data.get(CONF_HOST) == host
                    and int(existing.data.get(CONF_PORT, DEFAULT_PORT)) == port
                ):
                    return self.async_abort(reason="already_configured")

            try:
                await _async_validate_input(
                    self.hass, host, port, username, password
                )
            except (TechnicolorAuthError, TechnicolorEmptyResponseError):
                errors["base"] = "invalid_auth"
            except TechnicolorError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error while connecting to Technicolor")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(f"{host.lower()}:{port}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=host,
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                )

        user_input = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )
