"""Minimal asynchronous Modbus TCP / Modbus RTU-over-TCP client.

Written for serial gateways such as the Elfin EW11. It has no third-party
dependencies, so the integration never conflicts with the pymodbus version
pinned by Home Assistant core.

Supported function codes: 0x03 (read holding registers), 0x06 (write single
register) and 0x10 (write multiple registers) - everything the Midea wired
controller implements.
"""

from __future__ import annotations

import asyncio
import logging
import struct
import time

_LOGGER = logging.getLogger(__name__)

FC_READ_HOLDING = 0x03
FC_WRITE_SINGLE = 0x06
FC_WRITE_MULTIPLE = 0x10

EXC_ILLEGAL_FUNCTION = 1
EXC_ILLEGAL_ADDRESS = 2
EXC_ILLEGAL_VALUE = 3

EXCEPTION_NAMES = {
    1: "Illegal function",
    2: "Illegal data address",
    3: "Illegal data value",
    4: "Slave device failure",
    5: "Acknowledge",
    6: "Slave device busy",
    8: "Memory parity error",
    10: "Gateway path unavailable",
    11: "Gateway target device failed to respond",
}


class ModbusError(Exception):
    """Base class for Modbus errors."""


class ModbusConnectionError(ModbusError):
    """Raised when the gateway cannot be reached or the link dropped."""


class ModbusExceptionResponse(ModbusError):
    """Raised when the device answered with a Modbus exception frame."""

    def __init__(self, function: int, code: int) -> None:
        self.function = function
        self.code = code
        super().__init__(
            f"Modbus exception {code} ({EXCEPTION_NAMES.get(code, 'unknown')}) "
            f"for function 0x{function:02X}"
        )


def crc16(data: bytes) -> int:
    """Compute the Modbus RTU CRC-16."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


class MideaModbusClient:
    """Serialised Modbus client with automatic reconnect."""

    def __init__(
        self,
        host: str,
        port: int = 8899,
        unit_id: int = 1,
        protocol: str = "tcp",
        timeout: float = 5.0,
        request_gap: float = 0.05,
    ) -> None:
        self.host = host
        self.port = port
        self.unit_id = unit_id
        self.protocol = protocol
        self.timeout = timeout
        self.request_gap = request_gap
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._tid = 0
        self._last_request = 0.0

    @property
    def connected(self) -> bool:
        """Return True while a TCP connection is open."""
        return self._writer is not None and not self._writer.is_closing()

    async def connect(self) -> None:
        """Open the TCP connection if it is not open yet."""
        if self.connected:
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout
            )
        except (OSError, asyncio.TimeoutError) as err:
            self._reader = self._writer = None
            raise ModbusConnectionError(
                f"Cannot connect to {self.host}:{self.port}: {err}"
            ) from err
        _LOGGER.debug("Connected to %s:%s (%s)", self.host, self.port, self.protocol)

    async def close(self) -> None:
        """Close the TCP connection."""
        writer = self._writer
        self._reader = self._writer = None
        if writer is None:
            return
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:  # noqa: BLE001 - closing a broken socket may raise anything
            pass

    async def read_holding_registers(self, address: int, count: int) -> list[int]:
        """Read `count` holding registers starting at `address`."""
        if not 1 <= count <= 125:
            raise ValueError("count must be between 1 and 125")
        pdu = struct.pack(">BHH", FC_READ_HOLDING, address, count)
        resp = await self._transact(pdu)
        if len(resp) < 2:
            raise ModbusError("Short read response")
        byte_count = resp[1]
        if byte_count != count * 2 or len(resp) < 2 + byte_count:
            raise ModbusError(
                f"Unexpected read response length {len(resp)} for {count} registers"
            )
        return list(struct.unpack(f">{count}H", resp[2 : 2 + byte_count]))

    async def write_register(self, address: int, value: int) -> None:
        """Write a single holding register."""
        pdu = struct.pack(">BHH", FC_WRITE_SINGLE, address, value & 0xFFFF)
        resp = await self._transact(pdu)
        if resp[1:5] != pdu[1:5]:
            raise ModbusError("Write single register echo mismatch")

    async def write_registers(self, address: int, values: list[int]) -> None:
        """Write multiple consecutive holding registers."""
        if not 1 <= len(values) <= 123:
            raise ValueError("values must contain 1..123 registers")
        payload = struct.pack(f">{len(values)}H", *[v & 0xFFFF for v in values])
        pdu = (
            struct.pack(">BHHB", FC_WRITE_MULTIPLE, address, len(values), len(payload))
            + payload
        )
        resp = await self._transact(pdu)
        if resp[1:5] != pdu[1:5]:
            raise ModbusError("Write multiple registers echo mismatch")

    async def _transact(self, pdu: bytes) -> bytes:
        """Send a PDU and return the response PDU (function code + data)."""
        async with self._lock:
            gap = self.request_gap - (time.monotonic() - self._last_request)
            if gap > 0:
                await asyncio.sleep(gap)
            try:
                await self.connect()
                try:
                    resp = await asyncio.wait_for(self._send_receive(pdu), self.timeout)
                finally:
                    self._last_request = time.monotonic()
            except ModbusError:
                await self.close()
                raise
            except (OSError, asyncio.TimeoutError, EOFError) as err:
                await self.close()
                raise ModbusConnectionError(f"Modbus request failed: {err}") from err
        if resp[0] & 0x80:
            code = resp[1] if len(resp) > 1 else 0
            raise ModbusExceptionResponse(resp[0] & 0x7F, code)
        return resp

    async def _send_receive(self, pdu: bytes) -> bytes:
        if self.protocol == "rtu_over_tcp":
            return await self._send_receive_rtu(pdu)
        return await self._send_receive_tcp(pdu)

    async def _send_receive_tcp(self, pdu: bytes) -> bytes:
        assert self._reader is not None and self._writer is not None
        self._tid = (self._tid + 1) & 0xFFFF
        tid = self._tid
        frame = struct.pack(">HHHB", tid, 0, len(pdu) + 1, self.unit_id) + pdu
        self._writer.write(frame)
        await self._writer.drain()
        for _ in range(8):
            header = await self._reader.readexactly(7)
            resp_tid, _protocol, length, _unit = struct.unpack(">HHHB", header)
            body = await self._reader.readexactly(max(length - 1, 0))
            if resp_tid == tid:
                if not body:
                    raise ModbusError("Empty Modbus TCP response")
                return body
            _LOGGER.debug("Discarding stale Modbus TCP response (tid=%s)", resp_tid)
        raise ModbusError("No matching Modbus TCP response")

    async def _send_receive_rtu(self, pdu: bytes) -> bytes:
        assert self._reader is not None and self._writer is not None
        frame = bytes([self.unit_id]) + pdu
        frame += struct.pack("<H", crc16(frame))
        self._writer.write(frame)
        await self._writer.drain()
        head = await self._reader.readexactly(2)
        function = head[1]
        if function & 0x80:
            rest = await self._reader.readexactly(1 + 2)
        elif function in (FC_READ_HOLDING, 0x04):
            count = (await self._reader.readexactly(1))[0]
            rest = bytes([count]) + await self._reader.readexactly(count + 2)
        elif function in (FC_WRITE_SINGLE, FC_WRITE_MULTIPLE):
            rest = await self._reader.readexactly(4 + 2)
        else:
            raise ModbusError(f"Unexpected RTU function code 0x{function:02X}")
        frame_in = head + rest
        if crc16(frame_in[:-2]) != struct.unpack("<H", frame_in[-2:])[0]:
            raise ModbusError("RTU CRC mismatch")
        if head[0] != self.unit_id:
            raise ModbusError(f"RTU unit id mismatch ({head[0]} != {self.unit_id})")
        return frame_in[1:-2]
