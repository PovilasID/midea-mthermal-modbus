"""Diagnostics support: dumps every cached register."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import MideaConfigEntry
from .registers import (
    REG_ERROR,
    REG_ERROR2,
    decode_error_code_2,
    error_code,
    error_text,
    to_signed,
)

TO_REDACT = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MideaConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    registers = {
        str(address): {
            "raw": value,
            "signed": to_signed(value),
            "hex": f"0x{value:04X}",
            "low_byte": value & 0xFF,
            "high_byte": value >> 8,
        }
        for address, value in sorted((coordinator.data or {}).items())
    }
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "last_update_success": coordinator.last_update_success,
        "params_bulk_supported": coordinator.params_bulk_supported,
        "param_read_errors": sorted(coordinator.param_errors),
        "unavailable_registers": sorted(coordinator.unavailable),
        "read_plan": coordinator.read_plan,
        "high_res_temperature": coordinator.high_res_temperature,
        "protocol_version": coordinator.protocol_version,
        "legacy_protocol": coordinator.legacy_protocol,
        "pressure_scale_kpa": coordinator.pressure_scale,
        "error": {
            "raw": coordinator.raw(REG_ERROR),
            "code": error_code(coordinator.raw(REG_ERROR)),
            "text": error_text(coordinator.raw(REG_ERROR)),
            "error_code_2_raw": coordinator.raw(REG_ERROR2),
            "error_code_2": decode_error_code_2(coordinator.raw(REG_ERROR2) or 0),
        },
        "features": {
            "dhw": coordinator.has_dhw,
            "zone2": coordinator.has_zone2,
            "cooling": coordinator.cooling_enabled,
            "heating": coordinator.heating_enabled,
            "room_thermostat": coordinator.has_room_thermostat,
            "ibh": coordinator.has_ibh,
            "tbh": coordinator.has_tbh,
            "ahs": coordinator.has_ahs,
            "buffer_tank": coordinator.has_buffer_tank,
            "solar": coordinator.has_solar,
        },
        "registers": registers,
    }
