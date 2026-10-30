"""Regression test against the register image of a real MHA-V6W/D2N8-B2 + HBT-A100/190CDS90GN8-B2 (6 kW R32 split, protocol V4.1, 0.1 C)."""

from __future__ import annotations

import json
import pathlib

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.climate import (
    ATTR_TEMPERATURE,
    DOMAIN as CLIMATE_DOMAIN,
    SERVICE_SET_TEMPERATURE,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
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
from tools.simulator import MideaSimulator, load_image

PREFIX = "midea_heat_pump"
IMAGE = pathlib.Path(__file__).parent / "fixtures" / "mha_v6w_v41.json"


@pytest.fixture
async def mha_v6w(hass: HomeAssistant, socket_enabled):
    sim = MideaSimulator(unit_id=1, registers=load_image(str(IMAGE)))
    sim.port = await sim.start("127.0.0.1", 0)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Midea Heat Pump",
        unique_id=f"127.0.0.1:{sim.port}:1",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: sim.port,
            CONF_UNIT_ID: 1,
            CONF_PROTOCOL: "tcp",
        },
        options={CONF_SCAN_INTERVAL: 30, CONF_PARAMS_SCAN_INTERVAL: 300, CONF_REQUEST_GAP: 0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    yield entry, sim
    await hass.config_entries.async_unload(entry.entry_id)
    await sim.stop()


def _state(hass: HomeAssistant, entity_id: str):
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} missing"
    return state


async def test_fixture_is_valid() -> None:
    data = json.loads(IMAGE.read_text(encoding="utf-8"))
    assert len(data["registers"]) == 208
    assert "22" not in data["registers"]


async def test_decoding_matches_the_real_controller(hass: HomeAssistant, mha_v6w) -> None:
    entry, _ = mha_v6w
    s = lambda eid: _state(hass, eid)  # noqa: E731

    zone1 = s(f"climate.{PREFIX}_zone_1")
    assert zone1.state == HVACMode.HEAT
    assert zone1.attributes["temperature"] == 26.0  # register 2 low byte 52, x0.5
    assert zone1.attributes["current_temperature"] == 26.5
    assert zone1.attributes["min_temp"] == 25.0  # 204 = 50 -> x0.5
    assert zone1.attributes["max_temp"] == 55.0  # 203 = 110 -> x0.5
    assert zone1.attributes["target_temp_step"] == 0.5
    assert zone1.attributes["climate_curve_target"] == 25.0  # 136 = 250
    assert s(f"sensor.{PREFIX}_climate_curve_target_zone_1").state == "25.0"
    assert s(f"sensor.{PREFIX}_zone_1_heating_setpoint_maximum").state == "55.0"
    assert s(f"sensor.{PREFIX}_zone_1_cooling_setpoint_minimum").state == "5.0"

    dhw = s(f"water_heater.{PREFIX}_domestic_hot_water")
    assert dhw.attributes["temperature"] == 50.0
    assert dhw.attributes["current_temperature"] == 44.1
    assert (dhw.attributes["min_temp"], dhw.attributes["max_temp"]) == (20.0, 60.0)

    assert s(f"sensor.{PREFIX}_outdoor_temperature_t4").state == "9.0"
    assert s(f"sensor.{PREFIX}_water_inlet_temperature_tw_in").state == "23.7"
    assert s(f"sensor.{PREFIX}_total_outlet_water_temperature_t1").state == "26.5"
    assert s(f"sensor.{PREFIX}_condenser_temperature_t3").state == "6.5"
    assert s(f"sensor.{PREFIX}_high_pressure_p1").state == "1780"  # 178 x 10 kPa on V4.1
    assert hass.states.get(f"sensor.{PREFIX}_low_pressure_p2") is None  # no sensor: disabled
    assert hass.states.get(f"sensor.{PREFIX}_outdoor_unit_pipe_temperature_tl") is None
    assert s(f"sensor.{PREFIX}_outdoor_unit_current").state == "1"
    assert s(f"sensor.{PREFIX}_outdoor_unit_power").state == "227.0"
    assert s(f"sensor.{PREFIX}_heating_power_consumption").state == "0.46"
    assert s(f"sensor.{PREFIX}_heating_capacity").state == "2.85"
    assert s(f"sensor.{PREFIX}_heating_cop").state == "6.19"
    assert s(f"sensor.{PREFIX}_total_energy_consumption").state == "19.18"
    assert s(f"sensor.{PREFIX}_total_heat_output").state == "29.35"
    assert s(f"sensor.{PREFIX}_heating_cumulative_efficiency_scop").state == "4.47"
    assert s(f"sensor.{PREFIX}_modbus_protocol_version").state == "4.1"
    assert s(f"sensor.{PREFIX}_hydraulic_module_type").state == "R32-A"
    assert s(f"sensor.{PREFIX}_error").state == "No error"
    assert s(f"number.{PREFIX}_heating_min_outdoor_temperature_t4hmin").state == "-15.0"
    assert s(f"number.{PREFIX}_heating_custom_curve_water_t1_point_1_t1seth1").state == "35.0"

    # Registers this firmware does not implement: remembered, and their
    # entities are created disabled.
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["unavailable_registers"] == [22, 236, 239, 253, 254, 290]
    assert diagnostics["read_plan"]["100-199"] == [[100, 199]]
    assert diagnostics["protocol_version"] == 41
    assert diagnostics["legacy_protocol"] is True
    assert diagnostics["pressure_scale_kpa"] == 10
    registry = er.async_get(hass)
    limit = registry.async_get(f"number.{PREFIX}_high_price_compressor_power_limit")
    assert limit is not None and limit.disabled
    assert entry.runtime_data.device_info["hw_version"] == "Modbus V4.1"


async def test_setpoint_write_uses_half_degree_encoding(hass: HomeAssistant, mha_v6w) -> None:
    _, sim = mha_v6w
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: f"climate.{PREFIX}_zone_1", ATTR_TEMPERATURE: 30.5},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert sim.registers[2] & 0xFF == 61  # 30.5 C -> 61
    assert sim.registers[2] >> 8 == 60  # zone 2 byte untouched
    assert _state(hass, f"climate.{PREFIX}_zone_1").attributes["temperature"] == 30.5
