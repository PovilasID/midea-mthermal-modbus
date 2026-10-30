"""Config flow for the Midea M-Thermal (Modbus) integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_TIMEOUT,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_PARAMS_SCAN_INTERVAL,
    CONF_PROTOCOL,
    CONF_REQUEST_GAP,
    CONF_UNIT_ID,
    DEFAULT_NAME,
    DEFAULT_PARAMS_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_REQUEST_GAP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_UNIT_ID,
    DOMAIN,
    MIN_PARAMS_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    PROTOCOL_TCP,
    PROTOCOLS,
)
from .modbus_client import (
    MideaModbusClient,
    ModbusConnectionError,
    ModbusError,
    ModbusExceptionResponse,
)
from .registers import REG_PROTOCOL_VERSION, REG_UNIT_CAPACITY

_LOGGER = logging.getLogger(__name__)

PROTOCOL_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=PROTOCOLS,
        mode=SelectSelectorMode.DROPDOWN,
        translation_key=CONF_PROTOCOL,
    )
)


def _user_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(
                CONF_UNIT_ID, default=defaults.get(CONF_UNIT_ID, DEFAULT_UNIT_ID)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=247)),
            vol.Required(
                CONF_PROTOCOL, default=defaults.get(CONF_PROTOCOL, PROTOCOL_TCP)
            ): PROTOCOL_SELECTOR,
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=3600,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _options_schema(options: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=3600,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_PARAMS_SCAN_INTERVAL,
                default=options.get(
                    CONF_PARAMS_SCAN_INTERVAL, DEFAULT_PARAMS_SCAN_INTERVAL
                ),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_PARAMS_SCAN_INTERVAL,
                    max=86400,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_PROTOCOL, default=options.get(CONF_PROTOCOL, PROTOCOL_TCP)
            ): PROTOCOL_SELECTOR,
            vol.Required(
                CONF_TIMEOUT, default=options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
            ): NumberSelector(
                NumberSelectorConfig(
                    min=1, max=30, step=0.5, unit_of_measurement="s", mode=NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_REQUEST_GAP,
                default=options.get(CONF_REQUEST_GAP, DEFAULT_REQUEST_GAP),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=0, max=2, step=0.01, unit_of_measurement="s", mode=NumberSelectorMode.BOX
                )
            ),
        }
    )


async def validate_connection(data: dict[str, Any]) -> dict[str, Any]:
    """Connect to the gateway and read two identification registers."""
    client = MideaModbusClient(
        host=data[CONF_HOST],
        port=data[CONF_PORT],
        unit_id=data[CONF_UNIT_ID],
        protocol=data.get(CONF_PROTOCOL, PROTOCOL_TCP),
        timeout=DEFAULT_TIMEOUT,
    )
    try:
        version = (await client.read_holding_registers(REG_PROTOCOL_VERSION, 1))[0]
        capacity = (await client.read_holding_registers(REG_UNIT_CAPACITY, 1))[0]
    finally:
        await client.close()
    return {"protocol_version": version, "capacity": capacity}


class MideaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the UI setup."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the gateway address and test the connection."""
        errors: dict[str, str] = {}
        if user_input is not None:
            unique_id = (
                f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}:{user_input[CONF_UNIT_ID]}"
            )
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            try:
                info = await validate_connection(user_input)
            except ModbusConnectionError:
                errors["base"] = "cannot_connect"
            except ModbusExceptionResponse:
                errors["base"] = "modbus_exception"
            except ModbusError:
                errors["base"] = "invalid_response"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error while validating the connection")
                errors["base"] = "unknown"
            else:
                _LOGGER.debug("Heat pump found: %s", info)
                data = {
                    CONF_HOST: user_input[CONF_HOST],
                    CONF_PORT: user_input[CONF_PORT],
                    CONF_UNIT_ID: user_input[CONF_UNIT_ID],
                    CONF_PROTOCOL: user_input[CONF_PROTOCOL],
                }
                options = {
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_PARAMS_SCAN_INTERVAL: DEFAULT_PARAMS_SCAN_INTERVAL,
                    CONF_PROTOCOL: user_input[CONF_PROTOCOL],
                }
                return self.async_create_entry(
                    title=user_input[CONF_NAME], data=data, options=options
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MideaOptionsFlow:
        """Return the options flow."""
        return MideaOptionsFlow()


class MideaOptionsFlow(OptionsFlowWithReload):
    """Polling and protocol options; the entry reloads automatically on save."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and store the options."""
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            user_input[CONF_PARAMS_SCAN_INTERVAL] = int(
                user_input[CONF_PARAMS_SCAN_INTERVAL]
            )
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init", data_schema=_options_schema(dict(self.config_entry.options))
        )
