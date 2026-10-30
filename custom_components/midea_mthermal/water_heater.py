"""Domestic hot water entity for the Midea M-Thermal integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import (
    STATE_HEAT_PUMP,
    STATE_PERFORMANCE,
    WaterHeaterEntity,
    WaterHeaterEntityDescription,
    WaterHeaterEntityFeature,
)
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry, MideaCoordinator
from .entity import MideaEntity
from .registers import (
    DEFAULT_T5S,
    POWER_BIT_DHW,
    REG_FORCED_DHW,
    REG_FUNCTION_INQUIRY,
    REG_LOAD_OUTPUT,
    REG_OPERATION_MODE,
    REG_POWER,
    REG_STATUS3,
    REG_T5_DHW,
    REG_T5S,
    REG_T5S_MAX,
    REG_T5S_MIN,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the DHW entity."""
    async_add_entities([MideaWaterHeater(entry.runtime_data)])


class MideaWaterHeater(MideaEntity, WaterHeaterEntity):
    """DHW tank: setpoint T5s, sensor T5, power bit 2, forced DHW register 7."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.ON_OFF
    )
    _attr_operation_list = [STATE_OFF, STATE_HEAT_PUMP, STATE_PERFORMANCE]
    _attr_translation_key = "dhw"

    def __init__(self, coordinator: MideaCoordinator) -> None:
        description = WaterHeaterEntityDescription(
            key="dhw",
            name="Domestic hot water",
            entity_registry_enabled_default=coordinator.has_dhw,
        )
        super().__init__(coordinator, description)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.raw(REG_POWER) is not None

    @property
    def is_powered(self) -> bool:
        return bool(self.coordinator.bit(REG_POWER, POWER_BIT_DHW))

    @property
    def current_operation(self) -> str | None:
        if not self.is_powered:
            return STATE_OFF
        if self.coordinator.raw(REG_FORCED_DHW) == 1:
            return STATE_PERFORMANCE
        return STATE_HEAT_PUMP

    @property
    def current_temperature(self) -> float | None:
        return self.coordinator.temperature(REG_T5_DHW)

    @property
    def target_temperature(self) -> float | None:
        return self.coordinator.temperature(REG_T5S)

    @property
    def target_temperature_step(self) -> float:
        return 0.5 if self.coordinator.high_res_temperature else 1

    @property
    def min_temp(self) -> float:
        value = self.coordinator.temperature(REG_T5S_MIN)
        return DEFAULT_T5S[0] if not value else value

    @property
    def max_temp(self) -> float:
        value = self.coordinator.temperature(REG_T5S_MAX)
        return DEFAULT_T5S[1] if not value else value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "heating": c.raw(REG_OPERATION_MODE) == 5 or c.bit(REG_STATUS3, 5),
            "tank_booster_heater": c.bit(REG_LOAD_OUTPUT, 2),
            "disinfection_running": c.bit(REG_FUNCTION_INQUIRY, 4),
            "forced_dhw": c.raw(REG_FORCED_DHW),
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        temperature = max(self.min_temp, min(self.max_temp, float(temperature)))
        await self.coordinator.async_write_register(
            REG_T5S, self.coordinator.encode_temperature(temperature)
        )

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        c = self.coordinator
        if operation_mode == STATE_OFF:
            if c.raw(REG_FORCED_DHW) == 1:
                await c.async_write_register(REG_FORCED_DHW, 0)
            await c.async_write_bit(REG_POWER, POWER_BIT_DHW, False)
            return
        if not self.is_powered:
            await c.async_write_bit(REG_POWER, POWER_BIT_DHW, True)
        forced = 1 if operation_mode == STATE_PERFORMANCE else 0
        if (c.raw(REG_FORCED_DHW) or 0) != forced:
            await c.async_write_register(REG_FORCED_DHW, forced)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_bit(REG_POWER, POWER_BIT_DHW, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_bit(REG_POWER, POWER_BIT_DHW, False)
