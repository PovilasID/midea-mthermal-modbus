#!/usr/bin/env python3
"""Midea M-Thermal heat pump simulator (Modbus TCP or RTU over TCP).

Serves the register image captured from a real Midea M-Thermal Arctic R290
10 kW unit (wired controller, protocol V4.6) so the Home Assistant integration
can be developed and tested without hardware. It mimics the quirks of the real
controller:

* registers 0-22 and 100-199 can be read in bulk,
* registers 200-290 reject bulk reads (exception 2) unless --bulk-params,
* --image tests/fixtures/mha_v6w_v41.json serves another register image
  (a JSON file with a "registers" object or a plain {address: value} map),
* --max-count N rejects reads of more than N registers (exception 2), like
  some controllers do; --without 190-199,21 removes registers to mimic a
  controller with a shorter register map,
* registers 236, 239, 253, 254 do not exist,
* registers 100-208 are read only,
* function codes 03, 06 and 16 are supported.

Usage:
    python tools/simulator.py [--host 0.0.0.0] [--port 8899] [--unit 1] [--rtu]

Then add the integration in Home Assistant with the simulator's IP/port.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import struct

_LOGGER = logging.getLogger("midea_simulator")

# fmt: off
DEFAULT_REGISTERS: dict[int, int] = {
    0: 2, 1: 3, 2: 7708, 3: 48, 4: 50, 5: 192, 6: 259, 7: 0,
    8: 0, 9: 0, 10: 0, 11: 28, 12: 30, 13: 24, 14: 0, 15: 0,
    16: 1, 17: 0, 18: 3, 19: 1, 20: 0, 21: 100, 22: 0, 100: 29,
    101: 3, 102: 450, 103: 80, 104: 28, 105: 32, 106: 65535, 107: 4, 108: 52,
    109: 3, 110: 32, 111: 25, 112: 26, 113: 49, 114: 25, 115: 25, 116: 1350,
    117: 430, 118: 3, 119: 223, 120: 255, 121: 255, 122: 338, 123: 10, 124: 0,
    125: 0, 126: 0, 127: 0, 128: 0, 129: 104, 130: 19, 131: 19, 132: 1,
    133: 40, 134: 37, 135: 21, 136: 255, 137: 255, 138: 107, 139: 12, 140: 348,
    141: 255, 142: 0, 143: 0, 144: 31718, 145: 1, 146: 49471, 147: 0, 148: 349,
    149: 289, 150: 87, 151: 401, 152: 1, 153: 49456, 154: 1, 155: 34014, 156: 0,
    157: 31714, 158: 1, 159: 49456, 160: 1, 161: 34014, 162: 0, 163: 31714, 164: 362,
    165: 0, 166: 0, 167: 0, 168: 0, 169: 0, 170: 0, 171: 0, 172: 0,
    173: 0, 174: 0, 175: 0, 176: 0, 177: 0, 178: 0, 179: 0, 180: 0,
    181: 0, 182: 0, 183: 0, 184: 0, 185: 0, 186: 0, 187: 46, 188: 0,
    189: 68, 190: 3, 191: 65535, 192: 150, 193: 0, 194: 0, 195: 0, 196: 0,
    197: 0, 198: 272, 199: 3, 200: 1890, 201: 6425, 202: 1285, 203: 14135, 204: 6425,
    205: 60, 206: 34, 207: 70, 208: 20, 209: 5, 210: 9345, 211: 0, 212: 10,
    213: 10, 214: 5, 215: 46, 216: 65526, 217: 30, 218: 5, 219: 5, 220: 65,
    221: 210, 222: 15, 223: 5, 224: 5, 225: 2, 226: 52, 227: 10, 228: 5,
    229: 6, 230: 2, 231: 25, 232: 65521, 233: 65531, 234: 5, 235: 30, 237: 65531,
    238: 5, 240: 30, 241: 90, 242: 30, 243: 25, 244: 17, 245: 25, 246: 25,
    247: 10, 248: 5, 249: 15, 250: 0, 251: 0, 252: 20, 255: 8, 256: 5,
    257: 5, 258: 45, 259: 72, 260: 25, 261: 10, 262: 16, 263: 35, 264: 25,
    265: 35, 266: 28, 267: 65531, 268: 7, 269: 1, 270: 257, 271: 4, 272: 4352,
    273: 2560, 274: 34, 275: 85, 276: 20, 277: 20510, 278: 2563, 279: 30, 280: 10,
    281: 16, 282: 35, 283: 25, 284: 35, 285: 28, 286: 65531, 287: 7, 288: 0,
    289: 0, 290: 0,
}
# fmt: on

EXC_ILLEGAL_FUNCTION = 1
EXC_ILLEGAL_ADDRESS = 2
EXC_ILLEGAL_VALUE = 3


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def load_image(path: str) -> dict[int, int]:
    """Load a register image from JSON ({"registers": {...}} or {address: value})."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and "registers" in data:
        data = data["registers"]
    return {int(address): int(value) for address, value in data.items()}


class MideaSimulator:
    """In-memory register image with Midea-like access rules."""

    def __init__(
        self,
        unit_id: int = 1,
        registers: dict[int, int] | None = None,
        bulk_params: bool = False,
        max_read_count: int = 125,
    ) -> None:
        self.unit_id = unit_id
        self.registers = dict(DEFAULT_REGISTERS if registers is None else registers)
        self.bulk_params = bulk_params
        self.max_read_count = max_read_count
        self.reads: list[tuple[int, int]] = []
        self.writes: list[tuple[int, int]] = []
        self.server: asyncio.AbstractServer | None = None
        self._clients: set[asyncio.StreamWriter] = set()

    # ----------------------------------------------------------------- protocol
    def handle_pdu(self, pdu: bytes) -> bytes:
        function = pdu[0]
        try:
            if function == 0x03:
                return self._read(pdu)
            if function == 0x06:
                return self._write_single(pdu)
            if function == 0x10:
                return self._write_multiple(pdu)
            return self._exception(function, EXC_ILLEGAL_FUNCTION)
        except struct.error:
            return self._exception(function, EXC_ILLEGAL_VALUE)

    @staticmethod
    def _exception(function: int, code: int) -> bytes:
        return bytes([function | 0x80, code])

    def _read(self, pdu: bytes) -> bytes:
        _, address, count = struct.unpack(">BHH", pdu[:5])
        self.reads.append((address, count))
        if count < 1 or count > 125:
            return self._exception(0x03, EXC_ILLEGAL_VALUE)
        if count > self.max_read_count:
            return self._exception(0x03, EXC_ILLEGAL_ADDRESS)
        if address >= 200 and count > 1 and not self.bulk_params:
            return self._exception(0x03, EXC_ILLEGAL_ADDRESS)
        values = []
        for addr in range(address, address + count):
            if addr not in self.registers:
                return self._exception(0x03, EXC_ILLEGAL_ADDRESS)
            values.append(self.registers[addr])
        return bytes([0x03, count * 2]) + struct.pack(f">{count}H", *values)

    def _writable(self, address: int) -> bool:
        return address in self.registers and (address <= 22 or address >= 209)

    def _write_single(self, pdu: bytes) -> bytes:
        _, address, value = struct.unpack(">BHH", pdu[:5])
        if not self._writable(address):
            return self._exception(0x06, EXC_ILLEGAL_ADDRESS)
        self._apply(address, value)
        return pdu[:5]

    def _write_multiple(self, pdu: bytes) -> bytes:
        _, address, count, byte_count = struct.unpack(">BHHB", pdu[:6])
        if byte_count != count * 2:
            return self._exception(0x10, EXC_ILLEGAL_VALUE)
        values = struct.unpack(f">{count}H", pdu[6 : 6 + byte_count])
        for offset in range(count):
            if not self._writable(address + offset):
                return self._exception(0x10, EXC_ILLEGAL_ADDRESS)
        for offset, value in enumerate(values):
            self._apply(address + offset, value)
        return pdu[:5]

    def _apply(self, address: int, value: int) -> None:
        self.registers[address] = value
        self.writes.append((address, value))
        _LOGGER.info("write register %s = %s (0x%04X)", address, value, value)
        # Keep the mirrored registers coherent like the real controller does.
        if address == 2:
            self.registers[11] = value & 0xFF
            self.registers[12] = value >> 8
        elif address == 11:
            self.registers[2] = (self.registers[2] & 0xFF00) | (value & 0xFF)
        elif address == 12:
            self.registers[2] = (self.registers[2] & 0x00FF) | ((value & 0xFF) << 8)
        elif address == 0:
            self.registers[17] = value & 1
            self.registers[16] = (value >> 1) & 1
            self.registers[15] = (value >> 2) & 1
            self.registers[14] = (value >> 3) & 1
        elif address in (14, 15, 16, 17):
            bit = {17: 0, 16: 1, 15: 2, 14: 3}[address]
            if value:
                self.registers[0] |= 1 << bit
            else:
                self.registers[0] &= ~(1 << bit) & 0xFFFF
        elif address == 1:
            self.registers[199] = value if value in (2, 3) else 3
            self.registers[101] = self.registers[199]

    # ----------------------------------------------------------------- transport
    async def _serve_tcp(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peer = writer.get_extra_info("peername")
        _LOGGER.debug("client connected: %s", peer)
        self._clients.add(writer)
        try:
            while True:
                header = await reader.readexactly(7)
                tid, proto, length, unit = struct.unpack(">HHHB", header)
                pdu = await reader.readexactly(length - 1)
                if unit not in (self.unit_id, 0):
                    continue  # not for us, the real gateway would not answer
                response = self.handle_pdu(pdu)
                writer.write(struct.pack(">HHHB", tid, proto, len(response) + 1, unit) + response)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
            _LOGGER.debug("client disconnected: %s", peer)

    async def _serve_rtu(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._clients.add(writer)
        try:
            while True:
                head = await reader.readexactly(2)
                unit, function = head
                if function in (0x03, 0x06):
                    rest = await reader.readexactly(4 + 2)
                elif function == 0x10:
                    fixed = await reader.readexactly(5)
                    rest = fixed + await reader.readexactly(fixed[4] + 2)
                else:
                    writer.close()
                    return
                frame = head + rest
                if crc16(frame[:-2]) != struct.unpack("<H", frame[-2:])[0]:
                    continue
                if unit != self.unit_id:
                    continue
                response = bytes([unit]) + self.handle_pdu(frame[1:-2])
                response += struct.pack("<H", crc16(response))
                writer.write(response)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()

    async def start(self, host: str = "127.0.0.1", port: int = 0, rtu: bool = False) -> int:
        """Start listening; returns the bound port."""
        handler = self._serve_rtu if rtu else self._serve_tcp
        self.server = await asyncio.start_server(handler, host, port)
        bound = self.server.sockets[0].getsockname()[1]
        _LOGGER.info("Midea simulator listening on %s:%s (%s)", host, bound, "RTU over TCP" if rtu else "Modbus TCP")
        return bound

    async def stop(self) -> None:
        """Stop listening and drop every client (wait_closed waits for them)."""
        if self.server is None:
            return
        self.server.close()
        for writer in list(self._clients):
            writer.close()
        self._clients.clear()
        await self.server.wait_closed()
        self.server = None


async def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8899)
    parser.add_argument("--unit", type=int, default=1, help="Modbus slave address")
    parser.add_argument("--rtu", action="store_true", help="speak Modbus RTU over TCP instead of Modbus TCP")
    parser.add_argument("--bulk-params", action="store_true", help="allow bulk reads of registers 200-290")
    parser.add_argument("--image", help="JSON file with a register image to serve instead of the built-in one")
    parser.add_argument("--max-count", type=int, default=125, help="max registers per read request")
    parser.add_argument("--without", default="", help="registers to remove, e.g. 190-199,21")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")
    registers = load_image(args.image) if args.image else dict(DEFAULT_REGISTERS)
    for part in filter(None, args.without.split(",")):
        first, _, last = part.partition("-")
        for address in range(int(first), int(last or first) + 1):
            registers.pop(address, None)
    sim = MideaSimulator(
        unit_id=args.unit,
        registers=registers,
        bulk_params=args.bulk_params,
        max_read_count=args.max_count,
    )
    await sim.start(args.host, args.port, rtu=args.rtu)
    assert sim.server is not None
    async with sim.server:
        await sim.server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass
