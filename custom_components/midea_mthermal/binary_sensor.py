"""Binary sensors (status bits) for the Midea M-Thermal (Modbus) integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry, MideaCoordinator
from .entity import MideaDescriptionMixin, MideaEntity
from .registers import (
    REG_COMPRESSOR_FREQ,
    REG_ERROR,
    REG_ERROR2,
    REG_FUNCTION,
    REG_FUNCTION_INQUIRY,
    REG_LOAD_OUTPUT,
    REG_PARAM2,
    REG_STATUS1,
    REG_STATUS2,
    REG_STATUS3,
)


@dataclass(frozen=True, kw_only=True)
class MideaBinarySensorDescription(MideaDescriptionMixin, BinarySensorEntityDescription):
    """One bit of a status register."""

    bit: int | None = None
    value_fn: Callable[[MideaCoordinator], bool | None] | None = None


def _bit(
    key: str,
    name: str,
    address: int,
    bit: int,
    *,
    device_class: BinarySensorDeviceClass | None = None,
    icon: str | None = None,
    enabled: bool = True,
    enabled_fn=None,
    category: EntityCategory | None = None,
) -> MideaBinarySensorDescription:
    return MideaBinarySensorDescription(
        key=key,
        name=name,
        address=address,
        bit=bit,
        device_class=device_class,
        icon=icon,
        entity_registry_enabled_default=enabled,
        enabled_fn=enabled_fn,
        entity_category=category,
    )


RUNNING = BinarySensorDeviceClass.RUNNING
DIAG = EntityCategory.DIAGNOSTIC

BINARY_SENSORS: tuple[MideaBinarySensorDescription, ...] = (
    MideaBinarySensorDescription(
        key="compressor_running",
        name="Compressor",
        address=REG_COMPRESSOR_FREQ,
        value_fn=lambda c: None if c.raw(REG_COMPRESSOR_FREQ) is None else c.raw(REG_COMPRESSOR_FREQ) > 0,
        device_class=RUNNING,
        icon="mdi:engine",
    ),
    MideaBinarySensorDescription(
        key="fault",
        name="Fault",
        address=REG_ERROR,
        value_fn=lambda c: None
        if c.raw(REG_ERROR) is None
        else bool(c.raw(REG_ERROR)) or bool((c.raw(REG_ERROR2) or 0) & 0xFF),
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    # --- register 128: status bit 1 ---------------------------------------------
    _bit("defrosting", "Defrosting", REG_STATUS1, 1, icon="mdi:snowflake-melt"),
    _bit("anti_freeze", "Anti-freeze protection", REG_STATUS1, 2, icon="mdi:snowflake-alert"),
    _bit("oil_return", "Oil return", REG_STATUS1, 3, icon="mdi:oil", enabled=False),
    _bit("remote_on_off", "Remote on/off signal", REG_STATUS1, 4, icon="mdi:remote", enabled=False, category=DIAG),
    _bit("room_thermostat_heating", "Room thermostat heating demand", REG_STATUS1, 6, device_class=BinarySensorDeviceClass.HEAT, enabled_fn=lambda c: c.has_room_thermostat),
    _bit("room_thermostat_cooling", "Room thermostat cooling demand", REG_STATUS1, 7, device_class=BinarySensorDeviceClass.COLD, enabled_fn=lambda c: c.has_room_thermostat),
    _bit("solar_signal", "Solar thermal signal", REG_STATUS1, 8, icon="mdi:solar-power", enabled_fn=lambda c: c.has_solar),
    _bit("dhw_anti_freeze", "DHW anti-freeze", REG_STATUS1, 9, icon="mdi:snowflake-alert", enabled_fn=lambda c: c.has_dhw),
    _bit("smart_grid_status", "Smart grid (SG) status", REG_STATUS1, 10, icon="mdi:transmission-tower", enabled=False, category=DIAG),
    _bit("evu_status", "EVU status", REG_STATUS1, 11, icon="mdi:transmission-tower", enabled=False, category=DIAG),
    # --- register 129: load outputs ----------------------------------------------
    _bit("ibh1", "Backup heater IBH1", REG_LOAD_OUTPUT, 0, device_class=RUNNING, icon="mdi:radiator", enabled_fn=lambda c: c.has_ibh),
    _bit("ibh2", "Backup heater IBH2", REG_LOAD_OUTPUT, 1, device_class=RUNNING, icon="mdi:radiator", enabled_fn=lambda c: c.has_ibh),
    _bit("tbh", "Tank booster heater TBH", REG_LOAD_OUTPUT, 2, device_class=RUNNING, icon="mdi:water-boiler", enabled_fn=lambda c: c.has_tbh),
    _bit("pump_i", "Internal circulation pump", REG_LOAD_OUTPUT, 3, device_class=RUNNING, icon="mdi:pump"),
    _bit("sv1", "Valve SV1 (DHW)", REG_LOAD_OUTPUT, 4, icon="mdi:valve", enabled_fn=lambda c: c.has_dhw),
    _bit("sv2", "Valve SV2 (zone 2)", REG_LOAD_OUTPUT, 5, icon="mdi:valve", enabled_fn=lambda c: c.has_zone2),
    _bit("pump_o", "External circulation pump", REG_LOAD_OUTPUT, 6, device_class=RUNNING, icon="mdi:pump"),
    _bit("pump_d", "DHW circulation pump", REG_LOAD_OUTPUT, 7, device_class=RUNNING, icon="mdi:pump", enabled_fn=lambda c: c.has_dhw),
    _bit("pump_c", "Mixed water loop pump (zone 2)", REG_LOAD_OUTPUT, 8, device_class=RUNNING, icon="mdi:pump", enabled_fn=lambda c: c.has_zone2),
    _bit("sv3", "Valve SV3", REG_LOAD_OUTPUT, 9, icon="mdi:valve", enabled=False),
    _bit("crankcase_heater", "Crankcase heater", REG_LOAD_OUTPUT, 10, device_class=RUNNING, icon="mdi:heating-coil"),
    _bit("pump_s", "Solar loop pump", REG_LOAD_OUTPUT, 11, device_class=RUNNING, icon="mdi:pump", enabled_fn=lambda c: c.has_solar),
    _bit("alarm_output", "Alarm output", REG_LOAD_OUTPUT, 12, device_class=BinarySensorDeviceClass.PROBLEM),
    _bit("ahs", "Auxiliary heat source", REG_LOAD_OUTPUT, 14, device_class=RUNNING, icon="mdi:fire", enabled_fn=lambda c: c.has_ahs),
    # --- register 198: status bit 3 -----------------------------------------------
    _bit("cooling_active", "Cooling operation", REG_STATUS3, 3, device_class=BinarySensorDeviceClass.COLD),
    _bit("heating_active", "Heating operation", REG_STATUS3, 4, device_class=BinarySensorDeviceClass.HEAT),
    _bit("dhw_active", "DHW operation", REG_STATUS3, 5, icon="mdi:water-boiler", enabled_fn=lambda c: c.has_dhw),
    _bit("energy_metering_enabled", "Energy metering enabled", REG_STATUS3, 8, icon="mdi:meter-electric", category=DIAG),
    _bit("t1_enabled", "T1 sensor enabled", REG_STATUS3, 9, icon="mdi:thermometer-check", category=DIAG, enabled=False),
    _bit("ibh_enabled", "IBH enabled", REG_STATUS3, 10, icon="mdi:radiator", category=DIAG),
    _bit("ahs_mode_heating_dhw", "AHS mode heating + DHW", REG_STATUS3, 11, icon="mdi:fire", category=DIAG, enabled=False),
    _bit("t1b_enabled", "T1B sensor enabled", REG_STATUS3, 13, icon="mdi:thermometer-check", category=DIAG, enabled=False),
    _bit("ahs_enabled", "AHS enabled", REG_STATUS3, 14, icon="mdi:fire", category=DIAG),
    _bit("tbh_enabled", "TBH enabled", REG_STATUS3, 15, icon="mdi:water-boiler", category=DIAG),
    # --- misc ---------------------------------------------------------------------
    _bit("disinfection_running", "Disinfection running", REG_FUNCTION_INQUIRY, 4, icon="mdi:bacteria", enabled_fn=lambda c: c.has_dhw),
    _bit("holiday_away", "Holiday away mode", REG_FUNCTION, 5, icon="mdi:bag-suitcase", enabled=False),
    _bit("holiday_home", "Holiday home mode", REG_FUNCTION, 8, icon="mdi:home", enabled=False),
    _bit("three_phase", "Three phase supply", REG_STATUS2, 7, icon="mdi:sine-wave", category=DIAG, enabled=False),
    _bit("high_res_temperature", "0.1 C temperature resolution", REG_STATUS2, 8, icon="mdi:thermometer-lines", category=DIAG, enabled=False),
    _bit("acs_status", "ACS function status", REG_PARAM2, 15, icon="mdi:check-circle-outline", category=DIAG, enabled=False),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(MideaBinarySensor(coordinator, desc) for desc in BINARY_SENSORS)


class MideaBinarySensor(MideaEntity, BinarySensorEntity):
    """A single status bit."""

    entity_description: MideaBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        desc = self.entity_description
        if desc.value_fn is not None:
            return desc.value_fn(self.coordinator)
        if desc.address is None or desc.bit is None:
            return None
        return self.coordinator.bit(desc.address, desc.bit)
