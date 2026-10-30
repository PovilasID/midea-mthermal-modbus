"""Climate entities (zone water setpoints, room thermostat) for Midea M-Thermal."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityDescription,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry, MideaCoordinator
from .entity import MideaEntity
from .registers import (
    DEFAULT_T1S_COOL,
    DEFAULT_T1S_HEAT,
    DEFAULT_TAS,
    MODE_AUTO,
    MODE_COOLING,
    MODE_HEATING,
    POWER_BIT_ROOM,
    POWER_BIT_ZONE1,
    POWER_BIT_ZONE2,
    REG_COMPRESSOR_FREQ,
    REG_FUNCTION,
    REG_MODE,
    REG_OPERATING_STATE,
    REG_OPERATION_MODE,
    REG_POWER,
    REG_STATUS1,
    REG_T1_OUTLET,
    REG_T1S_PACKED,
    REG_T1S_COOL_MAX,
    REG_T1S_COOL_MIN,
    REG_T1S_HEAT_MAX,
    REG_T1S_HEAT_MIN,
    REG_T1S_ZONE1,
    REG_T1S_ZONE2,
    REG_TA_ROOM,
    REG_TAS,
    REG_TAS_MAX,
    REG_TAS_MIN,
    REG_TW2,
)

HVAC_MODE_TO_REG = {
    HVACMode.AUTO: MODE_AUTO,
    HVACMode.COOL: MODE_COOLING,
    HVACMode.HEAT: MODE_HEATING,
}
REG_TO_HVAC_MODE = {v: k for k, v in HVAC_MODE_TO_REG.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create zone 1, zone 2 and room thermostat climate entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            MideaZoneClimate(coordinator, 1),
            MideaZoneClimate(coordinator, 2),
            MideaRoomClimate(coordinator),
        ]
    )


class MideaBaseClimate(MideaEntity, ClimateEntity):
    """Shared mode / action logic. The operating mode (register 1) is global."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    power_bit: int

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.raw(REG_POWER) is not None

    @property
    def hvac_modes(self) -> list[HVACMode]:
        c = self.coordinator
        modes = [HVACMode.OFF]
        heating = c.heating_enabled or c.raw(210) is None
        cooling = c.cooling_enabled
        if heating:
            modes.append(HVACMode.HEAT)
        if cooling:
            modes.append(HVACMode.COOL)
        if heating and cooling:
            modes.append(HVACMode.AUTO)
        current = REG_TO_HVAC_MODE.get(c.raw(REG_MODE) or 0)
        if current is not None and current not in modes:
            modes.append(current)
        return modes

    @property
    def is_powered(self) -> bool:
        return bool(self.coordinator.bit(REG_POWER, self.power_bit))

    @property
    def hvac_mode(self) -> HVACMode | None:
        if not self.is_powered:
            return HVACMode.OFF
        return REG_TO_HVAC_MODE.get(self.coordinator.raw(REG_MODE) or 0)

    @property
    def hvac_action(self) -> HVACAction | None:
        c = self.coordinator
        if not self.is_powered:
            return HVACAction.OFF
        if c.bit(REG_STATUS1, 1):
            return HVACAction.DEFROSTING
        state = c.raw(REG_OPERATING_STATE)
        running = (c.raw(REG_COMPRESSOR_FREQ) or 0) > 0
        if state == MODE_HEATING and running:
            return HVACAction.HEATING
        if state == MODE_COOLING and running:
            return HVACAction.COOLING
        return HVACAction.IDLE

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        c = self.coordinator
        if hvac_mode == HVACMode.OFF:
            await c.async_write_bit(REG_POWER, self.power_bit, False)
            return
        target = HVAC_MODE_TO_REG[hvac_mode]
        if c.raw(REG_MODE) != target:
            await c.async_write_register(REG_MODE, target)
        if not self.is_powered:
            await c.async_write_bit(REG_POWER, self.power_bit, True)

    async def async_turn_on(self) -> None:
        await self.coordinator.async_write_bit(REG_POWER, self.power_bit, True)

    async def async_turn_off(self) -> None:
        await self.coordinator.async_write_bit(REG_POWER, self.power_bit, False)


class MideaZoneClimate(MideaBaseClimate):
    """Water flow temperature control of zone 1 or zone 2."""

    _attr_target_temperature_step = 1
    _attr_translation_key = "zone"

    def __init__(self, coordinator: MideaCoordinator, zone: int) -> None:
        self.zone = zone
        self.power_bit = POWER_BIT_ZONE1 if zone == 1 else POWER_BIT_ZONE2
        self._shift = 0 if zone == 1 else 8
        description = ClimateEntityDescription(
            key=f"zone{zone}",
            name=f"Zone {zone}",
            entity_registry_enabled_default=zone == 1 or coordinator.has_zone2,
        )
        super().__init__(coordinator, description)

    @property
    def current_temperature(self) -> float | None:
        c = self.coordinator
        if self.zone == 1:
            return c.temperature(REG_T1_OUTLET)
        return c.temperature(REG_TW2)

    @property
    def target_temperature(self) -> float | None:
        c = self.coordinator
        raw = c.raw(REG_T1S_PACKED)
        if raw is None:
            return None
        byte = (raw >> self._shift) & 0xFF
        return byte * c.half_res_scale

    @property
    def target_temperature_step(self) -> float:
        return 0.5 if self.coordinator.high_res_temperature else 1

    def _limits(self) -> tuple[float, float]:
        c = self.coordinator
        cooling = c.raw(REG_MODE) == MODE_COOLING
        lo_reg, hi_reg = (
            (REG_T1S_COOL_MIN, REG_T1S_COOL_MAX)
            if cooling
            else (REG_T1S_HEAT_MIN, REG_T1S_HEAT_MAX)
        )
        default = DEFAULT_T1S_COOL if cooling else DEFAULT_T1S_HEAT
        lo = c.raw(lo_reg)
        hi = c.raw(hi_reg)
        if lo is None or hi is None:
            return default
        lo = (lo >> self._shift) & 0xFF
        hi = (hi >> self._shift) & 0xFF
        if lo == 0 or hi == 0 or lo >= hi:
            return default
        # Registers 201-204 share the x2 encoding of register 2 in 0.1 C mode.
        return lo * c.half_res_scale, hi * c.half_res_scale

    @property
    def min_temp(self) -> float:
        return self._limits()[0]

    @property
    def max_temp(self) -> float:
        return self._limits()[1]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        curve_bit = 12 if self.zone == 1 else 13
        setpoint_reg = REG_T1S_ZONE1 if self.zone == 1 else REG_T1S_ZONE2
        curve_reg = 136 if self.zone == 1 else 137
        curve_target = c.raw(curve_reg)
        if curve_target is not None and (
            c.high_res_temperature or curve_target not in (0xFF, 0x7F)
        ):
            curve_target = c.decode_temperature(curve_target, (0xFFFF,))
        else:
            curve_target = None
        return {
            "zone": self.zone,
            "setpoint_register": c.raw(setpoint_reg),
            "climate_curve_active": c.bit(REG_FUNCTION, curve_bit),
            "climate_curve_target": curve_target,
            "operation_mode": c.raw(REG_OPERATION_MODE),
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        lo, hi = self._limits()
        temperature = max(lo, min(hi, float(temperature)))
        raw = int(round(temperature / self.coordinator.half_res_scale)) & 0xFF
        await self.coordinator.async_write_field(REG_T1S_PACKED, self._shift, 0xFF, raw)
        if (mode := kwargs.get("hvac_mode")) is not None:
            await self.async_set_hvac_mode(mode)


class MideaRoomClimate(MideaBaseClimate):
    """Room air temperature control (register 3 / sensor Ta)."""

    _attr_target_temperature_step = 0.5
    _attr_translation_key = "room"
    power_bit = POWER_BIT_ROOM

    def __init__(self, coordinator: MideaCoordinator) -> None:
        description = ClimateEntityDescription(
            key="room",
            name="Room thermostat",
            entity_registry_enabled_default=coordinator.has_room_thermostat,
        )
        super().__init__(coordinator, description)

    @property
    def current_temperature(self) -> float | None:
        return self.coordinator.temperature(REG_TA_ROOM)

    @property
    def target_temperature(self) -> float | None:
        raw = self.coordinator.raw(REG_TAS)
        return None if raw is None else raw * 0.5

    @property
    def min_temp(self) -> float:
        raw = self.coordinator.raw(REG_TAS_MIN)
        return DEFAULT_TAS[0] if not raw else raw * 0.5

    @property
    def max_temp(self) -> float:
        raw = self.coordinator.raw(REG_TAS_MAX)
        return DEFAULT_TAS[1] if not raw else raw * 0.5

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        temperature = max(self.min_temp, min(self.max_temp, float(temperature)))
        await self.coordinator.async_write_register(REG_TAS, int(round(temperature * 2)))
        if (mode := kwargs.get("hvac_mode")) is not None:
            await self.async_set_hvac_mode(mode)
