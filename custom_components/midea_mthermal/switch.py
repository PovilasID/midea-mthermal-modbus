"""Switch entities (power and function bits) for the Midea M-Thermal integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry
from .entity import MideaDescriptionMixin, MideaEntity
from .registers import (
    POWER_BIT_DHW,
    POWER_BIT_ROOM,
    POWER_BIT_ZONE1,
    POWER_BIT_ZONE2,
    REG_FUNCTION,
    REG_PARAM1,
    REG_PARAM2,
    REG_POWER,
    REG_SPECIAL_FUNCTION,
)


@dataclass(frozen=True, kw_only=True)
class MideaSwitchDescription(MideaDescriptionMixin, SwitchEntityDescription):
    """A bit of a register, or a whole 0/1 register when bit is None."""

    bit: int | None = None
    on_value: int = 1
    off_value: int = 0


CONFIG = EntityCategory.CONFIG


def _sw(
    key: str,
    name: str,
    address: int,
    bit: int | None,
    *,
    icon: str | None = None,
    enabled: bool = True,
    enabled_fn=None,
    category: EntityCategory | None = None,
) -> MideaSwitchDescription:
    return MideaSwitchDescription(
        key=key,
        name=name,
        address=address,
        bit=bit,
        icon=icon,
        entity_registry_enabled_default=enabled,
        enabled_fn=enabled_fn,
        entity_category=category,
    )


SWITCHES: tuple[MideaSwitchDescription, ...] = (
    # --- register 0: power -----------------------------------------------------------
    _sw("power_zone1", "Zone 1 power", REG_POWER, POWER_BIT_ZONE1, icon="mdi:power"),
    _sw("power_zone2", "Zone 2 power", REG_POWER, POWER_BIT_ZONE2, icon="mdi:power", enabled_fn=lambda c: c.has_zone2),
    _sw("power_dhw", "DHW power", REG_POWER, POWER_BIT_DHW, icon="mdi:water-boiler", enabled_fn=lambda c: c.has_dhw),
    _sw("power_room_thermostat", "Room temperature control", REG_POWER, POWER_BIT_ROOM, icon="mdi:home-thermometer", enabled_fn=lambda c: c.has_room_thermostat),
    # --- register 5: function setting -------------------------------------------------
    _sw("silent_mode", "Silent mode", REG_FUNCTION, 6, icon="mdi:volume-off"),
    _sw("eco_mode", "ECO mode", REG_FUNCTION, 10, icon="mdi:leaf"),
    _sw("climate_curve_zone1", "Climate curve zone 1", REG_FUNCTION, 12, icon="mdi:chart-line"),
    _sw("climate_curve_zone2", "Climate curve zone 2", REG_FUNCTION, 13, icon="mdi:chart-line", enabled_fn=lambda c: c.has_zone2),
    _sw("dhw_circulation_pump", "DHW circulation pump", REG_FUNCTION, 11, icon="mdi:pump", enabled_fn=lambda c: c.has_dhw),
    _sw("disinfection_timer", "Disinfection timer", REG_FUNCTION, 4, icon="mdi:bacteria", enabled_fn=lambda c: c.has_dhw, category=CONFIG),
    _sw("refrigerant_leak_detection", "Refrigerant leak detection", REG_FUNCTION, 0, icon="mdi:leak", category=CONFIG),
    _sw("c2_fault_restore", "C2 fault restore", REG_FUNCTION, 14, icon="mdi:restore-alert", enabled=False, category=CONFIG),
    # --- register 10: smart grid inputs ------------------------------------------------
    _sw("sg1_signal", "Third party SG1 signal", REG_SPECIAL_FUNCTION, 1, icon="mdi:transmission-tower", enabled=False, category=CONFIG),
    _sw("sg2_evu_signal", "Third party SG2 (EVU) signal", REG_SPECIAL_FUNCTION, 2, icon="mdi:transmission-tower", enabled=False, category=CONFIG),
    # --- register 210: parameter setting 1 -----------------------------------------------
    _sw("heating_function", "Heating function", REG_PARAM1, 7, icon="mdi:fire", category=CONFIG),
    _sw("cooling_function", "Cooling function", REG_PARAM1, 9, icon="mdi:snowflake", category=CONFIG),
    _sw("dhw_function", "DHW function", REG_PARAM1, 15, icon="mdi:water-boiler", category=CONFIG),
    _sw("dhw_priority", "DHW priority", REG_PARAM1, 0, icon="mdi:priority-high", enabled_fn=lambda c: c.has_dhw, category=CONFIG),
    _sw("dhw_priority_function", "DHW priority function", REG_PARAM1, 11, icon="mdi:priority-high", enabled=False, category=CONFIG),
    _sw("disinfect_function", "Disinfection function", REG_PARAM1, 13, icon="mdi:bacteria", enabled_fn=lambda c: c.has_dhw, category=CONFIG),
    _sw("pump_d_function", "Pump_d function", REG_PARAM1, 12, icon="mdi:pump", enabled=False, category=CONFIG),
    _sw("pump_d_disinfect", "Pump_d during disinfection", REG_PARAM1, 10, icon="mdi:pump", enabled=False, category=CONFIG),
    _sw("pump_i_silent", "Pump_i silent mode", REG_PARAM1, 5, icon="mdi:pump", category=CONFIG),
    _sw("room_temp_function", "Room temperature function", REG_PARAM1, 4, icon="mdi:home-thermometer", category=CONFIG),
    _sw("room_thermostat_function", "Room thermostat function", REG_PARAM1, 3, icon="mdi:thermostat", category=CONFIG),
    _sw("room_thermostat_mode_set", "Room thermostat mode set", REG_PARAM1, 2, icon="mdi:thermostat", enabled=False, category=CONFIG),
    _sw("room_thermostat_double_zone", "Room thermostat double zone", REG_PARAM1, 1, icon="mdi:thermostat", enabled=False, category=CONFIG),
    # --- register 211: parameter setting 2 -----------------------------------------------
    _sw("double_zone", "Double zone", REG_PARAM2, 3, icon="mdi:numeric-2-box-multiple", category=CONFIG),
    _sw("buffer_tank_function", "Buffer tank (Tbt) function", REG_PARAM2, 1, icon="mdi:storage-tank", enabled=False, category=CONFIG),
    _sw("buffer_tank_top_function", "Buffer tank top sensor (Tbt1) function", REG_PARAM2, 12, icon="mdi:storage-tank", enabled=False, category=CONFIG),
    _sw("smart_grid", "Smart grid", REG_PARAM2, 7, icon="mdi:transmission-tower", enabled=False, category=CONFIG),
    _sw("m1m2_tbh", "M1M2 controls TBH (off = remote on/off)", REG_PARAM2, 8, icon="mdi:electric-switch", enabled=False, category=CONFIG),
    _sw("m1m2_ahs", "M1M2 AHS on/off", REG_PARAM2, 14, icon="mdi:electric-switch", enabled=False, category=CONFIG),
    _sw("solar_kit", "Solar kit", REG_PARAM2, 9, icon="mdi:solar-power", enabled=False, category=CONFIG),
    _sw("solar_control", "Solar control input", REG_PARAM2, 10, icon="mdi:solar-power", enabled=False, category=CONFIG),
    _sw("f_pipe_length_long", "Refrigerant pipe >= 10 m", REG_PARAM2, 11, icon="mdi:pipe", enabled=False, category=CONFIG),
    _sw("t1t2_setting", "T1T2 setting (RT/Ta_PCB)", REG_PARAM2, 13, icon="mdi:thermometer", enabled=False, category=CONFIG),
    # --- others --------------------------------------------------------------------------
    _sw("en_switch_pdc", "Power demand control (PDC)", 274, 0, icon="mdi:transmission-tower", enabled=False, category=CONFIG),
    _sw("tbh_enable", "TBH enable", 289, None, icon="mdi:water-boiler", enabled=False, category=CONFIG),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the switches."""
    coordinator = entry.runtime_data
    async_add_entities(MideaSwitch(coordinator, desc) for desc in SWITCHES)


class MideaSwitch(MideaEntity, SwitchEntity):
    """A writable bit or 0/1 register."""

    entity_description: MideaSwitchDescription

    @property
    def is_on(self) -> bool | None:
        desc = self.entity_description
        assert desc.address is not None
        if desc.bit is None:
            raw = self.coordinator.raw(desc.address)
            return None if raw is None else raw == desc.on_value
        return self.coordinator.bit(desc.address, desc.bit)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(False)

    async def _write(self, on: bool) -> None:
        desc = self.entity_description
        assert desc.address is not None
        if desc.bit is None:
            await self.coordinator.async_write_register(
                desc.address, desc.on_value if on else desc.off_value
            )
        else:
            await self.coordinator.async_write_bit(desc.address, desc.bit, on)
