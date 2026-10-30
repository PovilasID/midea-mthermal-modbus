"""Shared fixtures: a heat pump simulator bound to a free localhost port."""

from __future__ import annotations

from collections.abc import AsyncIterator
import sys

import pytest
import pytest_socket

from tools.simulator import MideaSimulator

pytest_plugins = "pytest_homeassistant_custom_component"


if sys.platform == "win32":
    # The asyncio proactor event loop needs an AF_INET socketpair, which the
    # Home Assistant test plugin's socket guard blocks before any fixture can
    # re-enable it. Every test here only talks to a localhost simulator, so on
    # Windows the guard is turned into a no-op. Linux/macOS keep the guard.
    def _disable_socket(allow_unix_socket: bool = False) -> None:
        pytest_socket.enable_socket()

    pytest_socket.disable_socket = _disable_socket


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let the hass fixture load custom_components."""
    return


@pytest.fixture
async def simulator(socket_enabled) -> AsyncIterator[MideaSimulator]:
    """Modbus TCP simulator with the real register image, slave id 2."""
    sim = MideaSimulator(unit_id=2)
    sim.port = await sim.start("127.0.0.1", 0)
    yield sim
    await sim.stop()


@pytest.fixture
async def rtu_simulator(socket_enabled) -> AsyncIterator[MideaSimulator]:
    """Same image, but speaking Modbus RTU over TCP (EW11 transparent mode)."""
    sim = MideaSimulator(unit_id=2)
    sim.port = await sim.start("127.0.0.1", 0, rtu=True)
    yield sim
    await sim.stop()
