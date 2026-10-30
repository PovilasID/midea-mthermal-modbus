"""End-to-end tests: load the integration in Home Assistant against the simulator."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.climate import (
    ATTR_HVAC_ACTION,
    ATTR_HVAC_MODE,
    DOMAIN as CLIMATE_DOMAIN,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.midea_mthermal.const import (
    CONF_PARAMS_SCAN_INTERVAL,
    CONF_PROTOCOL,
    CONF_REQUEST_GAP,
    CONF_UNIT_ID,
    DOMAIN,
)
from custom_components.midea_mthermal.diagnostics import (
    async_get_config_entry_diagnostics,
)

PREFIX = "midea_heat_pump"


@pytest.fixture
async def entry(hass: HomeAssistant, simulator) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Midea Heat Pump",
        unique_id=f"127.0.0.1:{simulator.port}:2",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: simulator.port,
            CONF_UNIT_ID: 2,
            CONF_PROTOCOL: "tcp",
        },
        options={
            CONF_SCAN_INTERVAL: 30,
            CONF_PARAMS_SCAN_INTERVAL: 300,
            CONF_REQUEST_GAP: 0,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _state(hass: HomeAssistant, entity_id: str):
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} missing"
    return state


async def test_sensors_decode_real_register_image(hass: HomeAssistant, entry) -> None:
    s = lambda eid: _state(hass, eid)  # noqa: E731
    assert s(f"sensor.{PREFIX}_outdoor_temperature_t4").state == "4.0"
    assert s(f"sensor.{PREFIX}_water_inlet_temperature_tw_in").state == "28.0"
    assert s(f"sensor.{PREFIX}_total_outlet_water_temperature_t1").state == "32.0"
    assert s(f"sensor.{PREFIX}_water_delta_t").state == "4.0"
    # 65535 on T3 means "sensor not fitted", not -1 C
    assert s(f"sensor.{PREFIX}_condenser_temperature_t3").state == STATE_UNKNOWN
    assert s(f"sensor.{PREFIX}_compressor_frequency").state == "29"
    assert s(f"sensor.{PREFIX}_high_pressure_p1").state == "1350"
    assert s(f"sensor.{PREFIX}_low_pressure_p2").state == "430"  # V4.6: kPa, sensor fitted
    assert s(f"sensor.{PREFIX}_outdoor_unit_current").state == "3"
    assert s(f"sensor.{PREFIX}_outdoor_unit_power").state == "669.0"  # 3 A x 223 V
    assert s(f"sensor.{PREFIX}_water_flow").state == "1.07"
    assert s(f"sensor.{PREFIX}_heating_power_consumption").state == "0.87"
    assert s(f"sensor.{PREFIX}_heating_cop").state == "4.01"
    assert s(f"sensor.{PREFIX}_heating_cop_filtered").state == "4.01"
    assert s(f"sensor.{PREFIX}_total_energy_consumption").state == "317.18"
    assert s(f"sensor.{PREFIX}_total_heat_output").state == "1150.07"
    assert s(f"sensor.{PREFIX}_heating_cumulative_efficiency_scop").state == "3.62"
    assert hass.states.get(f"sensor.{PREFIX}_dc_bus_voltage") is None  # disabled by default
    assert s(f"sensor.{PREFIX}_operation_mode").state == "heating"
    assert s(f"sensor.{PREFIX}_operating_state").state == "heating"
    assert s(f"sensor.{PREFIX}_error").state == "No error"
    assert s(f"sensor.{PREFIX}_error").attributes["code"] == "OK"
    assert s(f"sensor.{PREFIX}_hydraulic_module_type").state == "R290-A"
    assert s(f"sensor.{PREFIX}_modbus_protocol_version").state == "4.6"
    assert s(f"sensor.{PREFIX}_compressor_operating_time").state == "338"
    assert s(f"sensor.{PREFIX}_zone_1_heating_setpoint_maximum").state == "55.0"
    assert s(f"sensor.{PREFIX}_zone_1_heating_setpoint_minimum").state == "25.0"
    assert s(f"sensor.{PREFIX}_circulation_pump_pwm").state == "15.0"

    assert s(f"binary_sensor.{PREFIX}_compressor").state == STATE_ON
    assert s(f"binary_sensor.{PREFIX}_fault").state == STATE_OFF
    assert s(f"binary_sensor.{PREFIX}_defrosting").state == STATE_OFF
    # load output 104 = 0b0110_1000 -> pump_i, SV2, pump_o
    assert s(f"binary_sensor.{PREFIX}_internal_circulation_pump").state == STATE_ON
    assert s(f"binary_sensor.{PREFIX}_external_circulation_pump").state == STATE_ON
    assert s(f"binary_sensor.{PREFIX}_crankcase_heater").state == STATE_OFF
    assert s(f"binary_sensor.{PREFIX}_heating_operation").state == STATE_ON
    assert s(f"binary_sensor.{PREFIX}_energy_metering_enabled").state == STATE_ON


async def test_controls_reflect_registers(hass: HomeAssistant, entry) -> None:
    climate = _state(hass, f"climate.{PREFIX}_zone_1")
    assert climate.state == HVACMode.HEAT
    assert climate.attributes[ATTR_TEMPERATURE] == 28
    assert climate.attributes["current_temperature"] == 32
    assert climate.attributes["min_temp"] == 25
    assert climate.attributes["max_temp"] == 55
    assert climate.attributes[ATTR_HVAC_ACTION] == "heating"
    # cooling is disabled in this register image (210 bit 9 clear) -> no COOL/AUTO
    assert climate.attributes["hvac_modes"] == [HVACMode.OFF, HVACMode.HEAT]

    assert _state(hass, f"select.{PREFIX}_mode").state == "heating"
    assert _state(hass, f"select.{PREFIX}_silent_mode_level").state == "level_1"
    assert _state(hass, f"select.{PREFIX}_climate_curve_zone_1").state == "3"
    assert _state(hass, f"select.{PREFIX}_zone_1_heating_emitter").state == "underfloor"
    assert _state(hass, f"switch.{PREFIX}_zone_1_power").state == STATE_ON
    # register 5 = 192 = 0b1100_0000 -> silent mode on (bit 6), level 2 (bit 7)
    assert _state(hass, f"switch.{PREFIX}_silent_mode").state == STATE_ON
    assert _state(hass, f"switch.{PREFIX}_eco_mode").state == STATE_OFF
    assert _state(hass, f"switch.{PREFIX}_climate_curve_zone_1").state == STATE_OFF
    assert _state(hass, f"switch.{PREFIX}_heating_function").state == STATE_ON
    assert _state(hass, f"switch.{PREFIX}_cooling_function").state == STATE_OFF
    assert _state(hass, f"number.{PREFIX}_heating_min_outdoor_temperature_t4hmin").state == "-15.0"
    assert _state(hass, f"number.{PREFIX}_heating_custom_curve_outdoor_t4_point_1_t4h1").state == "-5.0"
    assert _state(hass, f"number.{PREFIX}_heating_custom_curve_water_t1_point_1_t1seth1").state == "35.0"
    assert _state(hass, f"number.{PREFIX}_power_input_limitation_level").state == "1.0"

    # DHW is not enabled on this unit -> water heater registered but disabled
    registry = er.async_get(hass)
    dhw = registry.async_get(f"water_heater.{PREFIX}_domestic_hot_water")
    assert dhw is not None and dhw.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    zone2 = registry.async_get(f"climate.{PREFIX}_zone_2")
    assert zone2 is not None and zone2.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(f"climate.{PREFIX}_zone_2") is None


async def test_climate_writes(hass: HomeAssistant, entry, simulator) -> None:
    eid = f"climate.{PREFIX}_zone_1"
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: eid, ATTR_TEMPERATURE: 35},
        blocking=True,
    )
    # zone 2 byte (30) preserved, zone 1 byte -> 35
    assert simulator.registers[2] == (30 << 8) | 35
    assert _state(hass, eid).attributes[ATTR_TEMPERATURE] == 35

    # out of range -> Home Assistant rejects it using the limits read from 203/204
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            CLIMATE_DOMAIN,
            SERVICE_SET_TEMPERATURE,
            {ATTR_ENTITY_ID: eid, ATTR_TEMPERATURE: 80},
            blocking=True,
        )
    assert simulator.registers[2] & 0xFF == 35

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: eid, ATTR_HVAC_MODE: HVACMode.OFF},
        blocking=True,
    )
    assert simulator.registers[0] & 0b0010 == 0
    assert _state(hass, eid).state == HVACMode.OFF
    assert _state(hass, f"switch.{PREFIX}_zone_1_power").state == STATE_OFF

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: eid, ATTR_HVAC_MODE: HVACMode.HEAT},
        blocking=True,
    )
    assert simulator.registers[0] & 0b0010
    assert simulator.registers[1] == 3
    assert _state(hass, eid).state == HVACMode.HEAT


async def test_switch_select_number_writes(hass: HomeAssistant, entry, simulator) -> None:
    await hass.services.async_call(
        "switch", SERVICE_TURN_ON, {ATTR_ENTITY_ID: f"switch.{PREFIX}_eco_mode"}, blocking=True
    )
    assert simulator.registers[5] & (1 << 10)
    assert _state(hass, f"switch.{PREFIX}_eco_mode").state == STATE_ON
    await hass.services.async_call(
        "switch", SERVICE_TURN_OFF, {ATTR_ENTITY_ID: f"switch.{PREFIX}_eco_mode"}, blocking=True
    )
    assert not simulator.registers[5] & (1 << 10)
    assert simulator.registers[5] == 192  # other bits untouched

    # enabling the cooling function (210 bit 9) unlocks COOL/AUTO on the climate entity
    await hass.services.async_call(
        "switch", SERVICE_TURN_ON, {ATTR_ENTITY_ID: f"switch.{PREFIX}_cooling_function"}, blocking=True
    )
    assert simulator.registers[210] == 9345 | (1 << 9)
    assert _state(hass, f"climate.{PREFIX}_zone_1").attributes["hvac_modes"] == [
        HVACMode.OFF,
        HVACMode.HEAT,
        HVACMode.COOL,
        HVACMode.AUTO,
    ]

    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: f"select.{PREFIX}_mode", "option": "auto"},
        blocking=True,
    )
    assert simulator.registers[1] == 1
    assert _state(hass, f"climate.{PREFIX}_zone_1").state == HVACMode.AUTO

    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: f"select.{PREFIX}_zone_1_heating_emitter", "option": "radiator"},
        blocking=True,
    )
    assert simulator.registers[272] == (4352 & ~0xF) | 2

    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: f"number.{PREFIX}_heating_min_outdoor_temperature_t4hmin", "value": -20},
        blocking=True,
    )
    assert simulator.registers[232] == 65516
    assert _state(hass, f"number.{PREFIX}_heating_min_outdoor_temperature_t4hmin").state == "-20.0"

    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: f"number.{PREFIX}_power_input_limitation_level", "value": 3},
        blocking=True,
    )
    assert simulator.registers[269] == 3


async def test_water_heater_when_dhw_enabled(hass: HomeAssistant, simulator) -> None:
    simulator.registers[210] |= 1 << 15  # DHW function enabled
    simulator.registers[0] |= 1 << 2  # DHW power on
    simulator.registers[115] = 47
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Midea Heat Pump",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: simulator.port, CONF_UNIT_ID: 2},
        options={CONF_REQUEST_GAP: 0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    eid = f"water_heater.{PREFIX}_domestic_hot_water"
    state = _state(hass, eid)
    assert state.state == "heat_pump"
    assert state.attributes["current_temperature"] == 47
    assert state.attributes[ATTR_TEMPERATURE] == 50
    assert state.attributes["min_temp"] == 20 and state.attributes["max_temp"] == 70

    await hass.services.async_call(
        "water_heater", "set_temperature", {ATTR_ENTITY_ID: eid, ATTR_TEMPERATURE: 55}, blocking=True
    )
    assert simulator.registers[4] == 55
    await hass.services.async_call(
        "water_heater", "set_operation_mode", {ATTR_ENTITY_ID: eid, "operation_mode": "performance"}, blocking=True
    )
    assert simulator.registers[7] == 1
    assert _state(hass, eid).state == "performance"
    await hass.services.async_call(
        "water_heater", "set_operation_mode", {ATTR_ENTITY_ID: eid, "operation_mode": "off"}, blocking=True
    )
    assert simulator.registers[7] == 0 and not simulator.registers[0] & 0b100
    assert _state(hass, eid).state == STATE_OFF
    assert _state(hass, f"sensor.{PREFIX}_dhw_tank_temperature_t5").state == "47.0"


async def test_raw_register_services_and_diagnostics(hass: HomeAssistant, entry, simulator) -> None:
    response = await hass.services.async_call(
        DOMAIN, "read_register", {"address": 100, "count": 3}, blocking=True, return_response=True
    )
    assert response["registers"] == [29, 3, 450]
    assert response["values"]["100"]["raw"] == 29

    await hass.services.async_call(
        DOMAIN, "write_register", {"address": 269, "value": 2}, blocking=True
    )
    assert simulator.registers[269] == 2
    await hass.async_block_till_done()
    assert _state(hass, f"number.{PREFIX}_power_input_limitation_level").state == "2.0"

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["registers"]["232"]["signed"] == -15
    assert diagnostics["params_bulk_supported"] is False
    assert diagnostics["param_read_errors"] == [236, 239, 253, 254]
    assert diagnostics["features"]["dhw"] is False
    assert diagnostics["entry"]["data"][CONF_HOST] == "**REDACTED**"


async def test_unload(hass: HomeAssistant, entry) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.states.get(f"climate.{PREFIX}_zone_1").state == STATE_UNAVAILABLE


async def test_partial_register_map_and_short_reads(hass: HomeAssistant, socket_enabled) -> None:
    """A controller without registers 21-22 / 190-199 and max 40 registers per read."""
    from tools.simulator import DEFAULT_REGISTERS, MideaSimulator

    registers = {
        a: v for a, v in DEFAULT_REGISTERS.items() if a not in (21, 22) and not 190 <= a <= 199
    }
    sim = MideaSimulator(unit_id=2, registers=registers, max_read_count=40)
    sim.port = await sim.start("127.0.0.1", 0)
    try:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Midea Heat Pump",
            unique_id=f"127.0.0.1:{sim.port}:2",
            data={
                CONF_HOST: "127.0.0.1",
                CONF_PORT: sim.port,
                CONF_UNIT_ID: 2,
                CONF_PROTOCOL: "tcp",
            },
            options={CONF_SCAN_INTERVAL: 30, CONF_PARAMS_SCAN_INTERVAL: 300, CONF_REQUEST_GAP: 0},
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED

        assert _state(hass, f"sensor.{PREFIX}_outdoor_temperature_t4").state == "4.0"
        assert _state(hass, f"sensor.{PREFIX}_modbus_protocol_version").state == "4.6"
        # register 190 is missing on this controller: its entity is created disabled
        assert hass.states.get(f"sensor.{PREFIX}_hydraulic_module_type") is None
        registry = er.async_get(hass)
        module_type = registry.async_get(f"sensor.{PREFIX}_hydraulic_module_type")
        assert module_type is not None and module_type.disabled
        assert _state(hass, f"climate.{PREFIX}_zone_1").state == HVACMode.HEAT

        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert diagnostics["unavailable_registers"] == [21, 22, *range(190, 200), 236, 239, 253, 254]
        plan = diagnostics["read_plan"]
        assert plan["0-22"] == [[0, 10], [11, 16], [17, 19], [20, 20]]
        assert plan["100-199"][0] == [100, 124]
        assert all(end - start < 40 for start, end in plan["100-199"])
        assert len(plan["200-290"]) == 87

        # The learned plan is reused: a second poll issues no failing requests.
        sim.reads.clear()
        coordinator = entry.runtime_data
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert coordinator.last_update_success
        assert all(
            count <= 40 and all(a in registers for a in range(address, address + count))
            for address, count in sim.reads
        )
        assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        await sim.stop()


async def test_last_error_is_remembered_and_restored(hass: HomeAssistant, entry, simulator) -> None:
    last = f"sensor.{PREFIX}_last_error"
    assert _state(hass, last).state == "No error"
    assert _state(hass, f"sensor.{PREFIX}_error").state == "No error"

    simulator.registers[124] = 9  # E8 water flow failure
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, f"sensor.{PREFIX}_error").state == "E8: Water flow failure"
    assert _state(hass, f"binary_sensor.{PREFIX}_fault").state == STATE_ON
    state = _state(hass, last)
    assert state.state == "E8: Water flow failure"
    assert state.attributes["code"] == "E8"
    assert state.attributes["active"] is True
    assert state.attributes["since"] is not None

    simulator.registers[124] = 0
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, f"sensor.{PREFIX}_error").state == "No error"
    state = _state(hass, last)
    assert state.state == "E8: Water flow failure"
    assert state.attributes["active"] is False
    assert state.attributes["cleared"] is not None

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["error"] == {
        "raw": 0,
        "code": "OK",
        "text": "No error",
        "error_code_2_raw": 0,
        "error_code_2": None,
    }

    # Survives a reload of the integration (restore state).
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    state = _state(hass, last)
    assert state.state == "E8: Water flow failure"
    assert state.attributes["code"] == "E8"


async def test_brand_icon_is_served_locally(hass: HomeAssistant, entry, hass_client) -> None:
    """HA >= 2026.3 serves custom_components/<domain>/brand/icon.png itself."""
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "brands", {})
    client = await hass_client()
    for image in ("icon.png", "icon@2x.png", "logo.png"):
        response = await client.get(f"/api/brands/integration/{DOMAIN}/{image}")
        assert response.status == 200, image
        assert (await response.read())[:8] == b"\x89PNG\r\n\x1a\n"
