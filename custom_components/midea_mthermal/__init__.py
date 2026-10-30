"""Midea M-Thermal heat pump integration via Modbus (Elfin EW11 gateway)."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TIMEOUT
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr

from .const import (
    ATTR_ADDRESS,
    ATTR_COUNT,
    ATTR_DEVICE_ID,
    ATTR_VALUE,
    CONF_PROTOCOL,
    CONF_REQUEST_GAP,
    CONF_UNIT_ID,
    DEFAULT_PORT,
    DEFAULT_REQUEST_GAP,
    DEFAULT_TIMEOUT,
    DEFAULT_UNIT_ID,
    DOMAIN,
    PLATFORMS,
    PROTOCOL_TCP,
    SERVICE_READ_REGISTER,
    SERVICE_WRITE_REGISTER,
)
from .coordinator import MideaConfigEntry, MideaCoordinator
from .modbus_client import MideaModbusClient, ModbusError

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_WRITE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
        vol.Required(ATTR_VALUE): vol.All(vol.Coerce(int), vol.Range(min=-32768, max=65535)),
    }
)
SERVICE_READ_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_ADDRESS): vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
        vol.Optional(ATTR_COUNT, default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=125)),
    }
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the raw register services once."""

    def _coordinator_for(call: ServiceCall) -> MideaCoordinator:
        entries: list[MideaConfigEntry] = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        device_id = call.data.get(ATTR_DEVICE_ID)
        if device_id:
            device = dr.async_get(hass).async_get(device_id)
            if device is None:
                raise ServiceValidationError(f"Unknown device {device_id}")
            for entry in entries:
                if entry.entry_id in device.config_entries:
                    return entry.runtime_data
            raise ServiceValidationError("Device does not belong to this integration")
        if len(entries) == 1:
            return entries[0].runtime_data
        if not entries:
            raise ServiceValidationError("No Midea heat pump is configured")
        raise ServiceValidationError(
            "Several heat pumps are configured, pass device_id"
        )

    async def handle_write(call: ServiceCall) -> None:
        coordinator = _coordinator_for(call)
        await coordinator.async_write_register(
            call.data[ATTR_ADDRESS], call.data[ATTR_VALUE]
        )

    async def handle_read(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator_for(call)
        address = call.data[ATTR_ADDRESS]
        count = call.data[ATTR_COUNT]
        try:
            values = await coordinator.client.read_holding_registers(address, count)
        except ModbusError as err:
            raise HomeAssistantError(f"Reading register {address} failed: {err}") from err
        return {
            "address": address,
            "registers": values,
            "values": {
                str(address + offset): {
                    "raw": value,
                    "signed": value - 0x10000 if value & 0x8000 else value,
                    "low_byte": value & 0xFF,
                    "high_byte": value >> 8,
                    "hex": f"0x{value:04X}",
                }
                for offset, value in enumerate(values)
            },
        }

    hass.services.async_register(
        DOMAIN, SERVICE_WRITE_REGISTER, handle_write, schema=SERVICE_WRITE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_READ_REGISTER,
        handle_read,
        schema=SERVICE_READ_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MideaConfigEntry) -> bool:
    """Set up a heat pump from a config entry."""
    options = entry.options
    client = MideaModbusClient(
        host=entry.data[CONF_HOST],
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
        unit_id=entry.data.get(CONF_UNIT_ID, DEFAULT_UNIT_ID),
        protocol=options.get(CONF_PROTOCOL, entry.data.get(CONF_PROTOCOL, PROTOCOL_TCP)),
        timeout=float(options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)),
        request_gap=float(options.get(CONF_REQUEST_GAP, DEFAULT_REQUEST_GAP)),
    )
    coordinator = MideaCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.close()
        raise
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MideaConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.client.close()
    return unload_ok
