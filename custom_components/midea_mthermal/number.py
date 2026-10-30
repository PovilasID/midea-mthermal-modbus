"""Number entities (installer parameters) for the Midea M-Thermal integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry, to_signed_register
from .entity import MideaDescriptionMixin, MideaEntity
from .registers import REG_T_ANTILOCK, REG_TAS, to_signed


@dataclass(frozen=True, kw_only=True)
class MideaNumberDescription(MideaDescriptionMixin, NumberEntityDescription):
    """A numeric register (or byte of a register)."""

    signed: bool = False
    scale: float = 1.0  # native value = raw * scale
    temp: bool = False  # temperature parameter following the resolution bit
    half_res: bool = False  # x2 when the resolution bit is set (registers 2, 277)
    byte: str | None = None  # "low" / "high"


CONFIG = EntityCategory.CONFIG
C = UnitOfTemperature.CELSIUS
MIN = UnitOfTime.MINUTES


def _num(
    key: str,
    name: str,
    address: int,
    lo: float,
    hi: float,
    *,
    unit: str | None = None,
    step: float = 1,
    scale: float = 1.0,
    temp: bool = False,
    signed: bool = False,
    half_res: bool = False,
    byte: str | None = None,
    icon: str | None = None,
    enabled: bool = True,
    enabled_fn=None,
    category: EntityCategory | None = CONFIG,
) -> MideaNumberDescription:
    device_class = NumberDeviceClass.TEMPERATURE if unit == C else None
    return MideaNumberDescription(
        key=key,
        name=name,
        address=address,
        native_min_value=lo,
        native_max_value=hi,
        native_step=step,
        native_unit_of_measurement=unit,
        device_class=device_class,
        scale=scale,
        temp=temp,
        signed=signed or temp,
        half_res=half_res,
        byte=byte,
        icon=icon,
        mode=NumberMode.BOX,
        entity_registry_enabled_default=enabled,
        enabled_fn=enabled_fn,
        entity_category=category,
    )


def _t(key, name, address, lo, hi, **kw) -> MideaNumberDescription:
    """Temperature parameter in C that follows the resolution bit."""
    return _num(key, name, address, lo, hi, unit=C, temp=True, **kw)


def _m(key, name, address, lo, hi, **kw) -> MideaNumberDescription:
    return _num(key, name, address, lo, hi, unit=MIN, icon="mdi:timer-outline", **kw)


NUMBERS: tuple[MideaNumberDescription, ...] = (
    # --- control registers ----------------------------------------------------------
    _num("room_setpoint", "Room temperature setpoint", REG_TAS, 10, 35, unit=C, step=0.5, scale=0.5, enabled=False, category=None, icon="mdi:home-thermometer"),
    _num("antilock_time", "Valve anti-lock action time", REG_T_ANTILOCK, 0, 60, unit=UnitOfTime.SECONDS, enabled=False, icon="mdi:valve"),
    # --- DHW ---------------------------------------------------------------------------
    _m("pump_d_run_time", "DHW pump run time", 209, 5, 120, enabled_fn=lambda c: c.has_dhw),
    _t("dt5_on", "DHW start differential (dT5_On)", 212, 1, 30, enabled_fn=lambda c: c.has_dhw),
    _t("dt1s5", "DHW / zone differential (dT1S5)", 213, 1, 40, enabled_fn=lambda c: c.has_dhw),
    _t("t4dhwmax", "DHW max outdoor temperature (T4DHWmax)", 215, 20, 50, enabled_fn=lambda c: c.has_dhw),
    _t("t4dhwmin", "DHW min outdoor temperature (T4DHWmin)", 216, -30, 30, enabled_fn=lambda c: c.has_dhw),
    _t("t5s_di", "Disinfection temperature (T5s_DI)", 220, 55, 75, enabled_fn=lambda c: c.has_dhw),
    _m("t_di_max", "Disinfection max duration", 221, 60, 300, enabled_fn=lambda c: c.has_dhw),
    _m("t_di_hightemp", "Disinfection hold time", 222, 5, 60, enabled_fn=lambda c: c.has_dhw),
    _m("t_dhwhp_max", "DHW heat pump max run time", 241, 10, 600, enabled_fn=lambda c: c.has_dhw),
    _m("t_dhwhp_restrict", "DHW heat pump restrict time", 242, 10, 600, enabled_fn=lambda c: c.has_dhw),
    _t("holiday_dhw_setpoint", "Holiday DHW setpoint (T5S_H.A_DHW)", 246, 20, 60, enabled_fn=lambda c: c.has_dhw),
    # --- TBH / IBH / AHS -------------------------------------------------------------------
    _m("t_tbh_delay", "TBH delay", 217, 0, 240, enabled_fn=lambda c: c.has_tbh),
    _t("dt5_tbh_off", "TBH off differential (dT5_TBH_off)", 218, 0, 10, enabled_fn=lambda c: c.has_tbh),
    _t("t4_tbh_on", "TBH enable outdoor temperature (T4_TBH_on)", 219, -15, 50, enabled_fn=lambda c: c.has_tbh),
    _t("t4_ibh_on", "IBH enable outdoor temperature (T4_IBH_on)", 233, -25, 30, enabled_fn=lambda c: c.has_ibh),
    _t("dt1_ibh_on", "IBH differential (dT1_IBH_on)", 234, 2, 10, enabled_fn=lambda c: c.has_ibh),
    _m("t_ibh_delay", "IBH delay", 235, 15, 120, enabled_fn=lambda c: c.has_ibh),
    _t("t4_ahs_on", "AHS enable outdoor temperature (T4_AHS_on)", 237, -25, 30, enabled_fn=lambda c: c.has_ahs),
    _t("dt1_ahs_on", "AHS differential (dT1_AHS_on)", 238, 2, 10, enabled_fn=lambda c: c.has_ahs),
    _m("t_ahs_delay", "AHS delay", 240, 5, 120, enabled_fn=lambda c: c.has_ahs),
    _num("ibh1_power", "IBH1 heater power", 250, 0, 10000, unit=UnitOfPower.WATT, step=100, scale=100, enabled_fn=lambda c: c.has_ibh, icon="mdi:radiator"),
    _num("ibh2_power", "IBH2 heater power", 251, 0, 10000, unit=UnitOfPower.WATT, step=100, scale=100, enabled_fn=lambda c: c.has_ibh, icon="mdi:radiator"),
    _num("tbh_power", "TBH heater power", 252, 0, 10000, unit=UnitOfPower.WATT, step=100, scale=100, enabled_fn=lambda c: c.has_tbh, icon="mdi:water-boiler"),
    # --- cooling ------------------------------------------------------------------------------
    _t("dt1sc", "Cooling curve differential (dT1SC)", 224, 1, 10, enabled_fn=lambda c: c.cooling_enabled),
    _t("dtsc", "Cooling setback (dTSC)", 225, 1, 10, enabled_fn=lambda c: c.cooling_enabled),
    _t("t4cmax", "Cooling max outdoor temperature (T4cmax)", 226, 20, 55, enabled_fn=lambda c: c.cooling_enabled),
    _t("t4cmin", "Cooling min outdoor temperature (T4cmin)", 227, -10, 30, enabled_fn=lambda c: c.cooling_enabled),
    _t("cool_curve_t1_point1", "Cooling custom curve water T1 point 1 (T1SetC1)", 261, 5, 25, enabled_fn=lambda c: c.cooling_enabled),
    _t("cool_curve_t1_point2", "Cooling custom curve water T1 point 2 (T1SetC2)", 262, 5, 25, enabled_fn=lambda c: c.cooling_enabled),
    _t("cool_curve_t4_point1", "Cooling custom curve outdoor T4 point 1 (T4C1)", 263, -5, 50, enabled_fn=lambda c: c.cooling_enabled),
    _t("cool_curve_t4_point2", "Cooling custom curve outdoor T4 point 2 (T4C2)", 264, -5, 50, enabled_fn=lambda c: c.cooling_enabled),
    # --- heating ------------------------------------------------------------------------------
    _t("dt1sh", "Heating curve differential (dT1SH)", 229, 1, 10),
    _t("dtsh", "Heating setback (dTSH)", 230, 1, 10),
    _t("t4hmax", "Heating max outdoor temperature (T4hmax)", 231, 10, 35),
    _t("t4hmin", "Heating min outdoor temperature (T4hmin)", 232, -30, 10),
    _t("heat_curve_t1_point1", "Heating custom curve water T1 point 1 (T1SetH1)", 265, 20, 70),
    _t("heat_curve_t1_point2", "Heating custom curve water T1 point 2 (T1SetH2)", 266, 20, 70),
    _t("heat_curve_t4_point1", "Heating custom curve outdoor T4 point 1 (T4H1)", 267, -30, 35),
    _t("heat_curve_t4_point2", "Heating custom curve outdoor T4 point 2 (T4H2)", 268, -30, 35),
    _t("holiday_heating_setpoint", "Holiday heating setpoint (T1S_H.A_H)", 245, 20, 60),
    _t("t4autocmin", "Auto mode cooling min outdoor temperature (T4autocmin)", 243, 10, 40),
    _t("t4autohmax", "Auto mode heating max outdoor temperature (T4autohmax)", 244, 5, 35),
    # --- zone 2 custom curves ---------------------------------------------------------------------
    _t("zone2_cool_curve_t1_point1", "Zone 2 cooling curve water T1 point 1", 280, 5, 25, enabled_fn=lambda c: c.has_zone2 and c.cooling_enabled),
    _t("zone2_cool_curve_t1_point2", "Zone 2 cooling curve water T1 point 2", 281, 5, 25, enabled_fn=lambda c: c.has_zone2 and c.cooling_enabled),
    _t("zone2_cool_curve_t4_point1", "Zone 2 cooling curve outdoor T4 point 1", 282, -5, 50, enabled_fn=lambda c: c.has_zone2 and c.cooling_enabled),
    _t("zone2_cool_curve_t4_point2", "Zone 2 cooling curve outdoor T4 point 2", 283, -5, 50, enabled_fn=lambda c: c.has_zone2 and c.cooling_enabled),
    _t("zone2_heat_curve_t1_point1", "Zone 2 heating curve water T1 point 1", 284, 20, 70, enabled_fn=lambda c: c.has_zone2),
    _t("zone2_heat_curve_t1_point2", "Zone 2 heating curve water T1 point 2", 285, 20, 70, enabled_fn=lambda c: c.has_zone2),
    _t("zone2_heat_curve_t4_point1", "Zone 2 heating curve outdoor T4 point 1", 286, -30, 35, enabled_fn=lambda c: c.has_zone2),
    _t("zone2_heat_curve_t4_point2", "Zone 2 heating curve outdoor T4 point 2", 287, -30, 35, enabled_fn=lambda c: c.has_zone2),
    # --- floor drying / misc --------------------------------------------------------------------------
    _num("t_dryup", "Floor drying ramp-up days", 255, 1, 30, unit=UnitOfTime.DAYS, enabled=False, icon="mdi:heating-coil"),
    _num("t_highpeak", "Floor drying peak days", 256, 1, 30, unit=UnitOfTime.DAYS, enabled=False, icon="mdi:heating-coil"),
    _num("t_drydown", "Floor drying ramp-down days", 257, 1, 30, unit=UnitOfTime.DAYS, enabled=False, icon="mdi:heating-coil"),
    _t("t_drypeak", "Floor drying peak temperature", 258, 25, 60, enabled=False),
    _num("t_arsth", "Anti-freeze reset time", 259, 0, 200, unit=UnitOfTime.HOURS, enabled=False, icon="mdi:timer-outline"),
    _t("t1s_preheating", "Floor preheating temperature", 260, 20, 50, enabled=False),
    _num("power_input_limitation", "Power input limitation level", 269, 0, 8, icon="mdi:speedometer-slow"),
    _num("t4_fresh_cooling", "Fresh air threshold cooling (T4_Fresh_C)", 270, -20, 60, unit=C, byte="high", enabled=False, icon="mdi:weather-windy"),
    _num("t4_fresh_heating", "Fresh air threshold heating (T4_Fresh_H)", 270, -20, 60, unit=C, byte="low", enabled=False, icon="mdi:weather-windy"),
    _m("t_delay_pump", "Pump delay after compressor stop", 271, 0, 30),
    _num("deltatsol", "Solar differential (Deltatsol)", 273, 0, 30, unit=C, byte="high", temp=True, enabled_fn=lambda c: c.has_solar, icon="mdi:solar-power"),
    _num("gas_cost", "Gas price", 275, 0, 20, step=0.01, scale=0.01, enabled=False, icon="mdi:cash"),
    _num("electricity_cost", "Electricity price", 276, 0, 20, step=0.01, scale=0.01, enabled=False, icon="mdi:cash"),
    _num("setheater_max", "External heater max setpoint", 277, 0, 100, unit=C, byte="high", half_res=True, enabled=False, icon="mdi:fire"),
    _num("setheater_min", "External heater min setpoint", 277, 0, 100, unit=C, byte="low", half_res=True, enabled=False, icon="mdi:fire"),
    _num("sigheater_max", "External heater signal max", 278, 0, 10, unit=UnitOfElectricPotential.VOLT, byte="high", enabled=False, icon="mdi:fire"),
    _num("sigheater_min", "External heater signal min", 278, 0, 10, unit=UnitOfElectricPotential.VOLT, byte="low", enabled=False, icon="mdi:fire"),
    _num("t2_antilock_sv_run", "Valve anti-lock run time", 279, 0, 120, unit=UnitOfTime.SECONDS, enabled=False, icon="mdi:valve"),
    _t("ta_adj", "Room sensor calibration (Ta_adj)", 288, -10, 10, enabled_fn=lambda c: c.has_room_thermostat),
    _num("high_price_compressor_limit", "High price compressor power limit", 290, 0, 4.2, unit=UnitOfPower.KILO_WATT, step=0.1, scale=0.1, enabled=False, icon="mdi:transmission-tower"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the numbers."""
    coordinator = entry.runtime_data
    async_add_entities(MideaNumber(coordinator, desc) for desc in NUMBERS)


class MideaNumber(MideaEntity, NumberEntity):
    """A writable numeric parameter."""

    entity_description: MideaNumberDescription

    @property
    def native_step(self) -> float:
        desc = self.entity_description
        if desc.temp and self.coordinator.high_res_temperature:
            return 0.1
        return desc.native_step or 1

    @property
    def native_value(self) -> float | None:
        desc = self.entity_description
        assert desc.address is not None
        raw = self.coordinator.raw(desc.address)
        if raw is None:
            return None
        if desc.byte is not None:
            byte = (raw >> 8) & 0xFF if desc.byte == "high" else raw & 0xFF
            return float(byte) * desc.scale * self._byte_scale
        if desc.temp:
            return self.coordinator.decode_temperature(raw)
        if desc.half_res:
            return raw * self.coordinator.half_res_scale * desc.scale
        if desc.signed:
            raw = to_signed(raw)
        return raw * desc.scale

    @property
    def _byte_scale(self) -> float:
        """Resolution-dependent factor for byte-sized parameters."""
        desc = self.entity_description
        if desc.half_res:
            return self.coordinator.half_res_scale
        if desc.temp:
            return self.coordinator.temp_scale
        return 1.0

    async def async_set_native_value(self, value: float) -> None:
        desc = self.entity_description
        assert desc.address is not None
        if desc.byte is not None:
            raw = int(round(value / desc.scale / self._byte_scale)) & 0xFF
            await self.coordinator.async_write_field(
                desc.address, 8 if desc.byte == "high" else 0, 0xFF, raw
            )
            return
        if desc.temp:
            raw = self.coordinator.encode_temperature(value)
        elif desc.half_res:
            raw = int(round(value / desc.scale / self.coordinator.half_res_scale))
        else:
            raw = int(round(value / desc.scale))
            raw = to_signed_register(raw) if desc.signed else raw & 0xFFFF
        await self.coordinator.async_write_register(desc.address, raw)
