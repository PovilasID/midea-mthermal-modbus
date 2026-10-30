"""Data update coordinator for the Midea M-Thermal (Modbus) integration."""

from __future__ import annotations

from datetime import timedelta
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_PARAMS_SCAN_INTERVAL,
    DEFAULT_PARAMS_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MANUFACTURER,
)
from .modbus_client import (
    EXC_ILLEGAL_ADDRESS,
    EXC_ILLEGAL_VALUE,
    MideaModbusClient,
    ModbusConnectionError,
    ModbusError,
    ModbusExceptionResponse,
)
from .registers import (
    CONTROL_BLOCK,
    HYDRAULIC_SUBMODELS,
    OPERATING_BLOCK,
    PARAM1_BIT_COOLING_ENABLE,
    PARAM1_BIT_DHW_FUNC,
    PARAM1_BIT_HEATING_ENABLE,
    PARAM1_BIT_ROOM_TEMP_FUNC,
    PARAM1_BIT_ROOM_THERMOSTAT,
    PARAM2_BIT_DOUBLE_ZONE,
    PARAM2_BIT_SOLAR_KIT,
    PARAM2_BIT_TBT,
    PARAMS_RANGE,
    REG_HMI_VERSION,
    REG_IDU_VERSION,
    REG_PARAM1,
    REG_PARAM2,
    REG_POWER_ROOM,
    REG_PROTOCOL_VERSION,
    REG_SOLAR,
    REG_STATUS2,
    REG_STATUS3,
    REG_SUBMODEL,
    REG_UNIT_CAPACITY,
    STATUS3_BIT_AHS,
    STATUS3_BIT_IBH,
    STATUS3_BIT_TBH,
    TEMP_INVALID_HIGH_RES,
    TEMP_INVALID_LOW_RES,
    to_signed,
)

_LOGGER = logging.getLogger(__name__)

type MideaConfigEntry = ConfigEntry[MideaCoordinator]


class MideaCoordinator(DataUpdateCoordinator[dict[int, int]]):
    """Poll the heat pump and cache every register as raw 16-bit values."""

    config_entry: MideaConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: MideaConfigEntry, client: MideaModbusClient
    ) -> None:
        """Initialise the coordinator."""
        scan_interval = entry.options.get("scan_interval", DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.params_interval = float(
            entry.options.get(CONF_PARAMS_SCAN_INTERVAL, DEFAULT_PARAMS_SCAN_INTERVAL)
        )
        self._params_read_at: float | None = None
        self.params_bulk_supported: bool | None = None
        # Registers the controller answered with "illegal data address" when read
        # alone. They are skipped on every later poll (until reload).
        self.unavailable: set[int] = set()
        # Learned read plan per block: the spans that succeeded last time.
        self._plans: dict[tuple[int, int], list[tuple[int, int]]] = {}
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model="M-Thermal heat pump",
            configuration_url=f"http://{client.host}",
        )

    # ------------------------------------------------------------------ polling
    async def _async_update_data(self) -> dict[int, int]:
        data: dict[int, int] = dict(self.data) if self.data else {}
        try:
            await self._read_block(data, *CONTROL_BLOCK)
            await self._read_block(data, *OPERATING_BLOCK)
            now = time.monotonic()
            if (
                self._params_read_at is None
                or now - self._params_read_at >= self.params_interval
            ):
                await self._read_params(data)
                self._params_read_at = time.monotonic()
        except ModbusConnectionError as err:
            raise UpdateFailed(f"Connection problem: {err}") from err
        except ModbusError as err:
            raise UpdateFailed(f"Modbus error: {err}") from err
        if not data:
            raise UpdateFailed(
                "The controller rejected every register read (illegal data "
                "address); check the Modbus address and the wiring"
            )
        self._update_device_info(data)
        return data

    @property
    def param_errors(self) -> set[int]:
        """Parameter registers (200-290) this controller does not have."""
        first, last = PARAMS_RANGE
        return {a for a in self.unavailable if first <= a <= last}

    @property
    def read_plan(self) -> dict[str, list[list[int]]]:
        """Learned read spans per block, for diagnostics."""
        return {
            f"{start}-{start + count - 1}": [[s, s + n - 1] for s, n in spans]
            for (start, count), spans in sorted(self._plans.items())
        }

    async def _read_block(self, data: dict[int, int], start: int, count: int) -> None:
        """Read a block, splitting it around registers the controller rejects.

        The first poll tries the whole block. Controllers that do not implement
        every register (or limit the number of registers per request) answer
        with Modbus exception 2/3; the block is then bisected down to single
        registers, missing ones are remembered and the successful spans become
        the plan for the next poll.
        """
        key = (start, count)
        plan = self._plans.get(key) or [(start, count)]
        missing_before = set(self.unavailable)
        new_plan: list[tuple[int, int]] = []
        for span_start, span_count in plan:
            new_plan.extend(await self._read_span(data, span_start, span_count))
        self._plans[key] = new_plan
        newly_missing = self.unavailable - missing_before
        if newly_missing:
            _LOGGER.info(
                "Registers %s are not available on this controller and will be "
                "skipped",
                _format_ranges(newly_missing),
            )

    async def _read_span(
        self, data: dict[int, int], start: int, count: int
    ) -> list[tuple[int, int]]:
        """Read `count` registers; return the spans that could be read."""
        try:
            values = await self.client.read_holding_registers(start, count)
        except ModbusExceptionResponse as err:
            if err.code not in (EXC_ILLEGAL_ADDRESS, EXC_ILLEGAL_VALUE):
                raise
            if count == 1:
                self.unavailable.add(start)
                data.pop(start, None)
                return []
            _LOGGER.debug(
                "Read of registers %s-%s rejected (%s); splitting",
                start,
                start + count - 1,
                err,
            )
            half = count // 2
            spans = await self._read_span(data, start, half)
            spans += await self._read_span(data, start + half, count - half)
            return spans
        for offset, value in enumerate(values):
            data[start + offset] = value
        self.unavailable.difference_update(range(start, start + count))
        return [(start, count)]

    async def _read_params(self, data: dict[int, int]) -> None:
        """Read registers 200-290.

        Most controllers only allow single-register reads here, so after the
        first rejected bulk read the plan switches straight to single reads
        instead of bisecting (which would cost ~90 extra failing requests).
        """
        first, last = PARAMS_RANGE
        key = (first, last - first + 1)
        if self.params_bulk_supported is None:
            try:
                mid = first + (last - first + 1) // 2
                await self._read_span(data, first, mid - first)
                await self._read_span(data, mid, last - mid + 1)
            except ModbusExceptionResponse as err:
                if err.code not in (EXC_ILLEGAL_ADDRESS, EXC_ILLEGAL_VALUE):
                    raise
            self.params_bulk_supported = all(
                a in data for a in range(first, last + 1)
            )
            if self.params_bulk_supported:
                self._plans[key] = [(first, mid - first), (mid, last - mid + 1)]
                return
            _LOGGER.debug(
                "Bulk read of registers %s-%s rejected, reading one by one",
                first,
                last,
            )
            self.unavailable.difference_update(range(first, last + 1))
            self._plans[key] = [(a, 1) for a in range(first, last + 1)]
        await self._read_block(data, first, last - first + 1)

    def _update_device_info(self, data: dict[int, int]) -> None:
        submodel = HYDRAULIC_SUBMODELS.get(data.get(REG_SUBMODEL, -1))
        capacity = data.get(REG_UNIT_CAPACITY)
        model = "M-Thermal"
        if submodel:
            model += f" {submodel}"
        if capacity:
            model += f" {capacity} kW"
        idu = data.get(REG_IDU_VERSION)
        hmi = data.get(REG_HMI_VERSION)
        proto = data.get(REG_PROTOCOL_VERSION)
        self.device_info["model"] = model
        if idu is not None:
            self.device_info["sw_version"] = f"IDU {idu} / HMI {hmi}"
        if proto:
            self.device_info["hw_version"] = f"Modbus V{proto / 10:.1f}"

    # ------------------------------------------------------------------ writing
    async def async_write_register(self, address: int, value: int) -> None:
        """Write a register, read it back and push the new value to entities."""
        value &= 0xFFFF
        try:
            await self.client.write_register(address, value)
            readback = (await self.client.read_holding_registers(address, 1))[0]
        except ModbusExceptionResponse as err:
            raise HomeAssistantError(
                f"Heat pump rejected writing {value} to register {address}: {err}"
            ) from err
        except ModbusError as err:
            raise HomeAssistantError(
                f"Writing register {address} failed: {err}"
            ) from err
        if readback != value:
            _LOGGER.debug(
                "Register %s reads back %s after writing %s", address, readback, value
            )
        data = dict(self.data) if self.data else {}
        data[address] = readback
        self.async_set_updated_data(data)
        await self.async_request_refresh()

    async def async_write_bit(self, address: int, bit: int, on: bool) -> None:
        """Set or clear one bit of a register (read-modify-write)."""
        current = await self._current_for_write(address)
        mask = 1 << bit
        new = (current | mask) if on else (current & ~mask & 0xFFFF)
        if new != current:
            await self.async_write_register(address, new)

    async def async_write_field(
        self, address: int, shift: int, mask: int, value: int
    ) -> None:
        """Write a bit field (e.g. one byte or one nibble) of a register."""
        current = await self._current_for_write(address)
        new = (current & ~(mask << shift) & 0xFFFF) | ((value & mask) << shift)
        if new != current:
            await self.async_write_register(address, new)

    async def _current_for_write(self, address: int) -> int:
        """Fetch a fresh copy of a register before a read-modify-write."""
        try:
            return (await self.client.read_holding_registers(address, 1))[0]
        except ModbusError as err:
            cached = self.raw(address)
            if cached is None:
                raise HomeAssistantError(
                    f"Cannot read register {address} before writing: {err}"
                ) from err
            return cached

    # ------------------------------------------------------------------ decoding
    def raw(self, address: int) -> int | None:
        """Return the raw 16-bit value of a register."""
        if not self.data:
            return None
        return self.data.get(address)

    def signed(self, address: int) -> int | None:
        value = self.raw(address)
        return None if value is None else to_signed(value)

    def bit(self, address: int, bit: int) -> bool | None:
        value = self.raw(address)
        return None if value is None else bool(value & (1 << bit))

    def low_byte(self, address: int) -> int | None:
        value = self.raw(address)
        return None if value is None else value & 0xFF

    def high_byte(self, address: int) -> int | None:
        value = self.raw(address)
        return None if value is None else (value >> 8) & 0xFF

    def u32(self, high_address: int, low_address: int) -> int | None:
        high = self.raw(high_address)
        low = self.raw(low_address)
        if high is None or low is None:
            return None
        return (high << 16) | low

    @property
    def protocol_version(self) -> int | None:
        """Wired-controller Modbus protocol version x10 (register 187), e.g. 41 or 46."""
        return self.raw(REG_PROTOCOL_VERSION)

    @property
    def legacy_protocol(self) -> bool:
        """True for protocol versions before V4.6 (older / smaller units).

        Verified on a 6 kW R32 split (V4.1): pressures are reported in 10 kPa
        units, and the low pressure (P2) and outdoor pipe temperature (TL)
        registers hold constants because the unit has no such sensors.
        """
        proto = self.protocol_version
        return proto is not None and proto < 46

    @property
    def pressure_scale(self) -> int:
        """kPa per register unit for registers 116/117."""
        return 10 if self.legacy_protocol else 1

    @property
    def high_res_temperature(self) -> bool:
        """True when the controller reports temperatures in 0.1 C steps."""
        return bool(self.bit(REG_STATUS2, 8))

    @property
    def temp_scale(self) -> float:
        return 0.1 if self.high_res_temperature else 1.0

    @property
    def half_res_scale(self) -> float:
        """Scale for registers 2 and 277 (x2 in 0.1 C mode)."""
        return 0.5 if self.high_res_temperature else 1.0

    def decode_temperature(
        self, value: int | None, extra_invalid: tuple[int, ...] = ()
    ) -> float | None:
        """Decode a signed temperature register honouring the resolution bit."""
        if value is None or value in extra_invalid:
            return None
        if self.high_res_temperature:
            if value == TEMP_INVALID_HIGH_RES:
                return None
            return round(to_signed(value) * 0.1, 1)
        if value == TEMP_INVALID_LOW_RES:
            return None
        return float(to_signed(value))

    def temperature(
        self, address: int, extra_invalid: tuple[int, ...] = ()
    ) -> float | None:
        return self.decode_temperature(self.raw(address), extra_invalid)

    def encode_temperature(self, value: float) -> int:
        """Encode a temperature for a register that follows the resolution bit."""
        if self.high_res_temperature:
            return to_signed_register(round(value * 10))
        return to_signed_register(round(value))

    # ------------------------------------------------------------------ features
    def has_feature_bit(self, address: int, bit: int) -> bool:
        return bool(self.bit(address, bit))

    @property
    def has_dhw(self) -> bool:
        return self.has_feature_bit(REG_PARAM1, PARAM1_BIT_DHW_FUNC)

    @property
    def has_zone2(self) -> bool:
        return self.has_feature_bit(REG_PARAM2, PARAM2_BIT_DOUBLE_ZONE)

    @property
    def cooling_enabled(self) -> bool:
        return self.has_feature_bit(REG_PARAM1, PARAM1_BIT_COOLING_ENABLE)

    @property
    def heating_enabled(self) -> bool:
        return self.has_feature_bit(REG_PARAM1, PARAM1_BIT_HEATING_ENABLE)

    @property
    def has_room_thermostat(self) -> bool:
        return (
            self.has_feature_bit(REG_PARAM1, PARAM1_BIT_ROOM_TEMP_FUNC)
            or self.has_feature_bit(REG_PARAM1, PARAM1_BIT_ROOM_THERMOSTAT)
            or self.raw(REG_POWER_ROOM) == 1
        )

    @property
    def has_ibh(self) -> bool:
        return self.has_feature_bit(REG_STATUS3, STATUS3_BIT_IBH)

    @property
    def has_tbh(self) -> bool:
        return self.has_feature_bit(REG_STATUS3, STATUS3_BIT_TBH)

    @property
    def has_ahs(self) -> bool:
        return self.has_feature_bit(REG_STATUS3, STATUS3_BIT_AHS)

    @property
    def has_buffer_tank(self) -> bool:
        return self.has_feature_bit(REG_PARAM2, PARAM2_BIT_TBT)

    @property
    def has_solar(self) -> bool:
        solar = self.low_byte(REG_SOLAR)
        return self.has_feature_bit(REG_PARAM2, PARAM2_BIT_SOLAR_KIT) or bool(solar)


def _format_ranges(addresses: set[int]) -> str:
    """Compress {1, 2, 3, 7} into '1-3, 7'."""
    ranges: list[str] = []
    run_start = prev = None
    for address in sorted(addresses):
        if prev is not None and address == prev + 1:
            prev = address
            continue
        if run_start is not None:
            ranges.append(str(run_start) if run_start == prev else f"{run_start}-{prev}")
        run_start = prev = address
    if run_start is not None:
        ranges.append(str(run_start) if run_start == prev else f"{run_start}-{prev}")
    return ", ".join(ranges)


def to_signed_register(value: int) -> int:
    """Clamp and convert a signed integer to a 16-bit register value."""
    value = max(-32768, min(32767, int(value)))
    return value & 0xFFFF
