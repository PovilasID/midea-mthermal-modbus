#!/usr/bin/env python3
"""Dump every known register of a Midea M-Thermal heat pump through an Elfin EW11.

Uses the integration's own Modbus client, so no extra packages are needed.

    python tools/scan_registers.py --host 192.168.1.50 [--port 8899] [--unit 1] [--rtu]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "midea_mthermal"))

from modbus_client import MideaModbusClient, ModbusExceptionResponse  # noqa: E402


async def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=8899)
    parser.add_argument("--unit", type=int, default=1)
    parser.add_argument("--rtu", action="store_true", help="Modbus RTU over TCP (EW11 transparent mode)")
    args = parser.parse_args()

    client = MideaModbusClient(args.host, args.port, args.unit, "rtu_over_tcp" if args.rtu else "tcp")
    values: dict[int, int] = {}
    for start, count in ((0, 23), (100, 100)):
        regs = await client.read_holding_registers(start, count)
        values.update({start + i: v for i, v in enumerate(regs)})
    for address in range(200, 291):
        try:
            values[address] = (await client.read_holding_registers(address, 1))[0]
        except ModbusExceptionResponse as err:
            print(f"{address:>4}  -- {err}")
    await client.close()

    print(f"{'addr':>4}  {'raw':>6}  {'signed':>7}  {'hex':>6}  low/high")
    for address, value in sorted(values.items()):
        signed = value - 0x10000 if value & 0x8000 else value
        print(f"{address:>4}  {value:>6}  {signed:>7}  0x{value:04X}  {value & 0xFF}/{value >> 8}")


if __name__ == "__main__":
    asyncio.run(_main())
