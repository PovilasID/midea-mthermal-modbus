"""Config flow tests."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.midea_mthermal.const import CONF_PROTOCOL, CONF_UNIT_ID, DOMAIN


def _input(port: int, unit: int = 2) -> dict:
    return {
        CONF_NAME: "Heat pump",
        CONF_HOST: "127.0.0.1",
        CONF_PORT: port,
        CONF_UNIT_ID: unit,
        CONF_PROTOCOL: "tcp",
        CONF_SCAN_INTERVAL: 30,
    }


async def test_user_flow_creates_entry(hass: HomeAssistant, simulator) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _input(simulator.port)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Heat pump"
    assert result["data"][CONF_UNIT_ID] == 2
    assert result["options"][CONF_SCAN_INTERVAL] == 30
    await hass.async_block_till_done()

    # same gateway / address again -> abort
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _input(simulator.port)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_wrong_unit_id(hass: HomeAssistant, simulator) -> None:
    """The simulator ignores frames for other slave ids, like a real RS-485 bus."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _input(simulator.port, unit=7)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_connect"


async def test_user_flow_cannot_connect(hass: HomeAssistant, socket_enabled) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _input(1))
    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "cannot_connect"
