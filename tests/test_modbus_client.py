"""Client-level tests against the simulator (no Home Assistant involved)."""

from __future__ import annotations

import pytest

from custom_components.midea_mthermal.modbus_client import (
    MideaModbusClient,
    ModbusConnectionError,
    ModbusExceptionResponse,
    crc16,
)


def test_crc16_reference_vector() -> None:
    # Classic Modbus example: 01 03 00 00 00 0A -> CRC C5 CD (low byte first)
    assert crc16(bytes.fromhex("01030000000A")) == 0xCDC5


async def test_tcp_read_and_write(simulator) -> None:
    client = MideaModbusClient("127.0.0.1", simulator.port, unit_id=2, request_gap=0)
    regs = await client.read_holding_registers(0, 23)
    assert regs[0] == 2 and regs[1] == 3 and regs[2] == 7708
    regs = await client.read_holding_registers(100, 100)
    assert regs[7] == 4  # T4 outdoor
    assert regs[99] == 3  # register 199

    await client.write_register(1, 2)
    assert simulator.registers[1] == 2
    await client.write_registers(11, [30])
    assert simulator.registers[11] == 30 and simulator.registers[2] & 0xFF == 30

    with pytest.raises(ModbusExceptionResponse) as err:
        await client.read_holding_registers(200, 10)
    assert err.value.code == 2
    with pytest.raises(ModbusExceptionResponse):
        await client.read_holding_registers(236, 1)
    with pytest.raises(ModbusExceptionResponse):
        await client.write_register(105, 1)  # read only

    assert client.connected
    await client.close()
    assert not client.connected


async def test_rtu_over_tcp(rtu_simulator) -> None:
    client = MideaModbusClient(
        "127.0.0.1", rtu_simulator.port, unit_id=2, protocol="rtu_over_tcp", request_gap=0
    )
    regs = await client.read_holding_registers(100, 5)
    assert regs == [29, 3, 450, 80, 28]
    await client.write_register(20, 1)
    assert rtu_simulator.registers[20] == 1
    with pytest.raises(ModbusExceptionResponse):
        await client.read_holding_registers(999, 1)
    await client.close()


async def test_connection_refused(socket_enabled) -> None:
    client = MideaModbusClient("127.0.0.1", 1, unit_id=1, timeout=1, request_gap=0)
    with pytest.raises(ModbusConnectionError):
        await client.read_holding_registers(0, 1)


async def test_reconnect_after_server_restart(simulator) -> None:
    client = MideaModbusClient("127.0.0.1", simulator.port, unit_id=2, timeout=1, request_gap=0)
    assert (await client.read_holding_registers(187, 1)) == [46]
    await simulator.stop()
    with pytest.raises(ModbusConnectionError):
        await client.read_holding_registers(187, 1)
    await simulator.start("127.0.0.1", simulator.port)
    assert (await client.read_holding_registers(187, 1)) == [46]
    await client.close()
